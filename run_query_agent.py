import sys
import os
import json # 데이터 페이로드(JSON) 파싱을 위해 추가
from dotenv import load_dotenv

from db_agent.postgres_manager import get_service_type

from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnableBranch, RunnableLambda, RunnablePassthrough

# --- 튜닝 파라미터 ---
RAG_SEARCH_DOC_COUNT = 3
LLM_TEMPERATURE = 0.2
RAG_FETCH_K = 10 
# ---

def parse_identifier_from_payload(data_json):
    """JSON 페이로드에서 RDBMS 조회용 식별자(job, namespace 등) 파싱."""
    
    # 1순위: 메트릭의 'job' (가장 신뢰 높음)
    if data_json.get("metrics"):
        for metric in data_json["metrics"]:
            if metric.get("job"):
                return metric["job"] # 예: 'node-exporter'
    
    # 2순위: 로그의 'job' (Loki가 'job'을 추가한 경우)
    if data_json.get("logs"):
        for log_entry in data_json["logs"]:
            if log_entry.get("job"):
                return log_entry["job"] # 예: 'api-server'
            
    # 3순위: 로그의 'namespace' (차선책)
    if data_json.get("logs"):
        for log_entry in data_json["logs"]:
            if log_entry.get("namespace"):
                return log_entry["namespace"] # 예: 'kube-system'
    
    return "unknown"


def execute_analysis_chain(data_payload, service_type, db_directory):
    """
    1. 입력 데이터로 검색어 생성.
    2. DB 검색(MMR) 후 RAG 또는 폴백 답변. 반환.
    """
    load_dotenv()
    if not os.getenv("OPENAI_API_KEY"):
        raise ValueError("OPENAI_API_KEY가 설정되지 않았습니다.")
        
    if not os.path.exists(db_directory):
        return f"'{db_directory}'에 해당하는 Vector DB가 없습니다. `run_kb_update.py`를 먼저 실행해주세요."

    embedding_model = OpenAIEmbeddings(model="text-embedding-3-small")
    
    print(f"-> RAG: DB 로드. 경로: {db_directory}")
    db = Chroma(persist_directory=db_directory, embedding_function=embedding_model)

    retriever = db.as_retriever(
        search_type="mmr",
        search_kwargs={"k": RAG_SEARCH_DOC_COUNT, "fetch_k": RAG_FETCH_K}
    )
    
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=LLM_TEMPERATURE)
    output_parser = StrOutputParser()

    # --- 1. 프롬프트 정의. (수정) ---

    # 프롬프트 A. 검색어 생성용.
    prompt_summarize = ChatPromptTemplate.from_template("""
    당신은 쿠버네티스(K8s) 환경의 Prometheus, Loki 모니터링 전문가입니다.
    주어진 [Problem Data] (JSON 형태의 로그와 메트릭)와 [Service Type]을 바탕으로,
    Vector DB에서 해결책을 찾기 위한 핵심 검색어(Search Query) 1줄을 생성해주세요.
    검색어는 증상과 서비스 타입을 포함해야 합니다.

    [Service Type]
    {service_type}

    [Problem Data]
    {data}
    """)

    # 프롬프트 B. RAG용.
    prompt_rag = ChatPromptTemplate.from_template("""
    당신은 '쿠버네티스(K8s) 환경 장애 대응 전문가'입니다.
    주어진 [Problem Data] (JSON 형태의 로그와 메트릭)를 분석하고, [Knowledge Base]를 참고하여 문제의 원인과 해결 방안을 상세히 답변해주세요.
    로그와 메트릭을 연관지어 분석해야 합니다.

    * [Knowledge Base]의 내용이 [Problem Data]의 문제를 **직접적으로 설명**한다면, 그 내용을 바탕으로 답변하세요.
    * [Knowledge Bsse]의 내용이 [Problem Data]와 **부분적으로 연관**된다면, 해당 자료를 **참고**하되, 당신의 전문 지식을 함께 활용하여 더 완전한 답변을 생성하세요.

    [Knowledge Base]
    {context}

    [Problem Data]
    {question}
    """)

    # 프롬프트 C. 폴백용.
    prompt_fallback = ChatPromptTemplate.from_template("""
    당신은 '쿠버네티스(K8s) 환경 장애 대응 전문가'입니다.
    주어진 [Problem Data] (JSON 형태의 로그와 메트릭)를 분석해주세요.
    내부 지식베이스에 관련 자료가 없습니다.
    당신의 일반 K8s SRE 지식을 총동원하여 문제의 원인과 해결 방안을 상세히 답변해주세요.

    [Problem Data]
    {question}
    """)
    
    # --- 2. 체인 정의. ---
    chain_summarize = prompt_summarize | llm | output_parser
    chain_rag = prompt_rag | llm | output_parser 
    chain_fallback = prompt_fallback | llm | output_parser

    # --- 3. 분기 정의. ---
    def check_docs_exist(inputs: dict) -> bool:
        """RAG 문서 검색 확인. 로그 출력. 반환: bool."""
        if inputs.get("context"):
            print(f"-> RAG: (MMR 검색) 문서 {len(inputs['context'])}건 찾음. RAG 답변 생성.")
            return True
        else:
            print("-> RAG: (MMR 검색) 문서 없음. 폴백 답변 생성.")
            return False

    branch = RunnableBranch(
        (RunnableLambda(check_docs_exist), chain_rag), 
        chain_fallback                               
    )

    # --- 4. 전체 체인 통합. ---
    full_chain = RunnablePassthrough.assign(
        search_query=chain_summarize 
    ).assign(
        context=lambda x: retriever.invoke(x["search_query"]) 
    ).assign(
        question=lambda x: x["data"] # (수정) data_payload 원본(JSON 문자열)을 question으로 전달
    ) | branch
    
    print("-> RAG: 1단계 (검색어 생성) 실행...")
    # (수정) 입력 딕셔너리에 data_payload(JSON 문자열) 원본 전달
    input_dict = {"data": data_payload, "service_type": service_type}
    
    return full_chain.invoke(input_dict)

# -----------------------------------------------------------------
def process_log_query(data_payload): 
    """메인 파이프라인. 데이터(Payload) 입력. 답변 반환."""
    print(f"--- 쿼리 접수 ---\nData: {data_payload[:200]}...\n") 
    
    print(f"[1/4] 입력 데이터(Payload)에서 식별자(Label)를 파싱합니다.")
    
    identifier_key = "unknown" 
    try:
        # (수정) 페이로드를 파싱하여 식별자 추출
        data_json = json.loads(data_payload)
        identifier_key = parse_identifier_from_payload(data_json)
    except Exception as e:
        print(f"-> 파싱 경고: JSON 파싱 중 오류. {e}")

    print(f"-> 파싱. 식별자: {identifier_key}")

    print(f"\n[2/4] RDBMS 조회. 식별자: {identifier_key}")
    
    service_type = get_service_type(identifier_key) 
    
    if service_type is None:
        return (f"오류: RDBMS에 식별자 없음. 식별자: '{identifier_key}'. run_db_setup.py 확인.")

    print(f"-> 조회. 타입: {service_type}")

    vector_db_path = f"vector_stores/chroma_db_{service_type}"

    print(f"\n[3/4] Vector DB 타겟. 경로: {vector_db_path}")

    print(f"\n[4/4] RAG 2단계 분석 체인 호출.")
    # (수정) data_payload 원본(JSON 문자열)을 그대로 전달
    final_answer = execute_analysis_chain(data_payload, service_type, vector_db_path)
    return final_answer

if __name__ == "__main__":
    # --- (수정) 테스트 케이스를 새 JSON 구조에 맞게 변경 ---

    # --- 테스트 1: RAG 성공 (Loki 로그 + Metric 예시) ---
    print("===== 테스트 1 (RAG) =====")
    
    # (수정) 'logs'와 'metrics'를 포함하는 JSON 문자열
    # (참고) log의 'pod'가 아닌 metric의 'job'이 식별자로 사용됨
    test_1_payload = """
    {
      "logs": [
        { "timestamp": "2025-11-12 07:35:00", "namespace": "production", "pod": "api-server-7ddf", "message": "level=error msg=\\"404 Not Found: Endpoint /api/v1/user/123 does not exist\\"" }
      ],
      "metrics": [
        { "timestamp": "2025-11-12 07:35:00", "metric_name": "http_requests_total", "job": "api-server", "pod": "api-server-7ddf", "value": 500, "unit": "count" },
        { "timestamp": "2025-11-12 07:35:00", "metric_name": "http_requests_4xx", "job": "api-server", "pod": "api-server-7ddf", "value": 150, "unit": "count" }
      ]
    }
    """
    
    try:
        answer_1 = process_log_query(test_1_payload)
        print("\n\n" + "="*30)
        print("--- 테스트 1 결과 ---")
        print(answer_1)
        print("="*30)
    except Exception as e:
        print(f"오류: {e}")

    print("\n\n")

    # --- 테스트 2: 폴백 (K8s와 관련 있지만 DB에는 없는 질문) ---
    print("===== 테스트 2 (폴백) ====="
    )
    # (수정) 'postgres-db' (job) 식별자 사용
    # (수정) 'CrashLoopBackOff' (로그)와 'restarts_total' (메트릭)
    test_2_payload = """
    {
      "logs": [
        { "timestamp": "2025-11-12 07:30:00", "namespace": "database", "pod": "postgres-db-0", "message": "level=error msg=\\"Pod is in CrashLoopBackOff state\\"" }
      ],
      "metrics": [
        { "timestamp": "2025-11-12 07:30:00", "metric_name": "kube_pod_container_status_restarts_total", "job": "postgres-db", "pod": "postgres-db-0", "value": 10, "unit": "count" }
      ]
    }
    """
    
    try:
        answer_2 = process_log_query(test_2_payload)
        print("\n\n" + "="*30)
        print("--- 테스트 2 결과 ---")
        print(answer_2)
        print("="*30)
    except Exception as e:
        print(f"오류: {e}")