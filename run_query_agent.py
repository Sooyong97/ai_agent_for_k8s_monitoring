import sys
import os
import json
from dotenv import load_dotenv
from typing import TypedDict, Optional, List

from langgraph.graph import StateGraph, END
from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.documents import Document

# 로컬 모듈 임포트
from db_agent.postgres_manager import get_service_type

# --- 1. 튜닝 파라미터 ---
RAG_SEARCH_DOC_COUNT = 3
LLM_TEMPERATURE = 0.2
RAG_FETCH_K = 10 

# --- 2. LLM 및 Retriever 전역 설정 ---
load_dotenv()
llm = ChatOpenAI(model="gpt-4o-mini", temperature=LLM_TEMPERATURE)
embedding_model = OpenAIEmbeddings(model="text-embedding-3-small")
output_parser = StrOutputParser()

# --- 3. LangGraph 상태 정의 ---
# 그래프의 모든 노드가 공유하고 수정할 "상태" 객체
class GraphState(TypedDict):
    data_payload: str                     # 원본 입력 데이터 (JSON 문자열)
    service_type: Optional[str]           # RDBMS 조회 결과
    db_directory: Optional[str]           # Vector DB 경로
    search_query: Optional[str]           # 1단계 LLM이 생성한 검색어
    documents: Optional[List[Document]]   # 2단계 RAG 검색 결과
    final_answer: Optional[str]           # 3단계 LLM이 생성한 최종 답변
    error_message: Optional[str]          # RDBMS 조회 실패 시 에러 메시지

# --- 4. LangGraph 노드(함수) 정의 ---

def determine_service_type(state: GraphState) -> GraphState:
    """N.1 RDBMS를 조회하여 service_type과 DB 경로를 결정합니다."""
    print("--- N.1 서비스 타입 조회 ---")
    data_payload = state['data_payload']
    
    identifier_key = "unknown"
    try:
        data_json = json.loads(data_payload)
        
        # 1순위: 'metrics' 리스트를 순회하며 'job' 찾기
        if data_json.get("metrics"):
            for metric in data_json["metrics"]:
                if metric.get("job"):
                    identifier_key = metric["job"]
                    break 
        
        # 2순위: (metrics에서 못 찾았을 경우) 'logs' 리스트 순회
        if identifier_key == "unknown" and data_json.get("logs"):
            for log_entry in data_json["logs"]:
                if log_entry.get("job"):
                    identifier_key = log_entry["job"]
                    break
                if log_entry.get("stream", {}).get("job"):
                    identifier_key = log_entry.get("stream").get("job")
                    break
        
        # 3순위: (job을 못 찾았을 경우) 'logs' 리스트에서 'namespace' 찾기
        if identifier_key == "unknown" and data_json.get("logs"):
             for log_entry in data_json["logs"]:
                if log_entry.get("namespace"):
                    identifier_key = log_entry["namespace"]
                    break
                if log_entry.get("stream", {}).get("namespace"):
                    identifier_key = log_entry.get("stream").get("namespace")
                    break

    except Exception as e:
        print(f"-> 파싱 경고: {e}")

    print(f"-> 파싱. 식별자: {identifier_key}")
    service_type = get_service_type(identifier_key)
    
    if service_type is None:
        print(f"-> RDBMS 조회 실패.")
        return {
            # (수정) 에러 메시지를 기록하지만, 이 상태가 폴백으로 라우팅됨
            "error_message": f"오류: RDBMS에 식별자 없음. 식별자: '{identifier_key}'. run_db_setup.py 확인."
        }
    else:
        print(f"-> 조회. 타입: {service_type}")
        return {
            "service_type": service_type,
            "db_directory": f"vector_stores/chroma_db_{service_type}"
        }

def generate_search_query(state: GraphState) -> GraphState:
    """N.2 LLM (1단계)을 호출하여 RAG 검색어를 생성합니다."""
    print("--- N.2 검색어 생성 ---")
    prompt_summarize = ChatPromptTemplate.from_template("""
    당신은 쿠버네티스(K8s) 환경의 Prometheus, Loki 모니터링 전문가입니다.
    주어진 [Problem Data]와 [Service Type]을 바탕으로,
    Vector DB에서 해결책을 찾기 위한 핵심 검색어(Search Query) 1줄을 생성해주세요.
    검색어는 증상과 서비스 타입을 포함해야 합니다. (예: api_server high cpu usage, K8s pod crashloopbackoff)
    [Service Type]
    {service_type}
    [Problem Data]
    {data}
    """)
    chain_summarize = prompt_summarize | llm | output_parser
    
    query = chain_summarize.invoke({
        "data": state['data_payload'], 
        "service_type": state['service_type']
    })
    print(f"-> 생성된 검색어: {query}")
    return {"search_query": query}

def retrieve_documents(state: GraphState) -> GraphState:
    """N.3 Vector DB(Chroma)에서 문서를 검색(MMR)합니다."""
    print("--- N.3 문서 검색 ---")
    db_directory = state['db_directory']
    if not os.path.exists(db_directory):
        print(f"-> 오류: DB 경로 없음. {db_directory}")
        return {"documents": []} # RAG 실패 -> 폴백 유도

    db = Chroma(persist_directory=db_directory, embedding_function=embedding_model)
    retriever = db.as_retriever(
        search_type="mmr",
        search_kwargs={"k": RAG_SEARCH_DOC_COUNT, "fetch_k": RAG_FETCH_K}
    )
    
    documents = retriever.invoke(state['search_query'])
    print(f"-> {len(documents)}개 문서 찾음.")
    return {"documents": documents}

def generate_rag_answer(state: GraphState) -> GraphState:
    """N.4 LLM (2단계 - RAG)을 호출하여 최종 답변을 생성합니다."""
    print("--- N.4 RAG 답변 생성 ---")
    prompt_rag = ChatPromptTemplate.from_template("""
    당신은 '쿠버네티스(K8s) 환경 장애 대응 전문가'입니다.
    주어진 [Problem Data]를 분석하고, [Knowledge Base]를 참고하여 문제의 원인과 해결 방안을 상세히 답변해주세요.
    * [Knowledge Base]의 내용이 [Problem Data]의 문제를 **직접적으로 설명**한다면, 그 내용을 바탕으로 답변하세요.
    * [Knowledge Bsse]의 내용이 [Problem Data]와 **부분적으로 연관**된다면, 해당 자료를 **참고**하되, 당신의 전문 지식을 함께 활용하여 더 완전한 답변을 생성하세요.
    [Knowledge Base]
    {context}
    [Problem Data]
    {question}
    """)
    chain_rag = prompt_rag | llm | output_parser
    
    answer = chain_rag.invoke({
        "context": state['documents'],
        "question": state['data_payload']
    })
    return {"final_answer": answer}

def generate_fallback_answer(state: GraphState) -> GraphState:
    """N.5 LLM (2단계 - 폴백)을 호출하여 최종 답변을 생성합니다."""
    print("--- N.5 폴백 답변 생성 ---")
    
    # (수정) RDBMS 조회 실패 시, state['error_message']가 있을 수 있음
    if state.get("error_message"):
        print(f"-> RDBMS 조회 실패로 폴백. ({state['error_message']})")
    
    prompt_fallback = ChatPromptTemplate.from_template("""
    당신은 '쿠버네티스(K8s) 환경 장애 대응 전문가'입니다.
    주어진 [Problem Data] (Prometheus metric 또는 Loki log)를 분석해주세요.
    내부 지식베이스에 관련 자료가 없습니다. (참고: RDBMS에 등록되지 않은 서비스일 수 있습니다.)
    당신의 일반 K8s SRE 지식을 총동원하여 문제의 원인과 해결 방안을 상세히 답변해주세요.
    [Problem Data]
    {question}
    """)
    chain_fallback = prompt_fallback | llm | output_parser
    
    answer = chain_fallback.invoke({"question": state['data_payload']})
    return {"final_answer": answer}

# --- (삭제) 'handle_error' 노드(함수) 삭제 ---
# def handle_error(state: GraphState) -> GraphState: ...

# --- 5. LangGraph 엣지(Edge) 정의 (라우터) ---

def decide_service_type_path(state: GraphState) -> str:
    """(수정) RDBMS 조회 결과에 따라 RAG 또는 폴백으로 분기."""
    if state.get("error_message"):
        print(f"-> RDBMS 조회 실패. 폴백으로 이동.")
        return "go_to_fallback" # RAG 건너뛰기
    else:
        print(f"-> RDBMS 조회 성공. RAG 파이프라인으로 이동.")
        return "go_to_rag_pipeline"

def decide_rag_path(state: GraphState) -> str:
    """문서 검색 결과에 따라 RAG 또는 폴백 노드를 결정합니다."""
    if state.get("documents"):
        return "generate_rag_answer"
    else:
        return "generate_fallback_answer"

# --- 6. 그래프 구성 및 컴파일 ---
workflow = StateGraph(GraphState)

# 노드 추가 (수정: handle_error 제거)
workflow.add_node("determine_service_type", determine_service_type)
workflow.add_node("generate_search_query", generate_search_query)
workflow.add_node("retrieve_documents", retrieve_documents)
workflow.add_node("generate_rag_answer", generate_rag_answer)
workflow.add_node("generate_fallback_answer", generate_fallback_answer)
# workflow.add_node("handle_error", handle_error) # (삭제)

# 진입점 설정
workflow.set_entry_point("determine_service_type")

# 엣지 연결 (수정: RDBMS 실패 시 폴백으로)
workflow.add_conditional_edges(
    "determine_service_type",
    decide_service_type_path,
    {
        "go_to_rag_pipeline": "generate_search_query", # RAG 경로
        "go_to_fallback": "generate_fallback_answer"  # 폴백 경로
    }
)
workflow.add_edge("generate_search_query", "retrieve_documents")
workflow.add_conditional_edges(
    "retrieve_documents",
    decide_rag_path,
    {
        "generate_rag_answer": "generate_rag_answer",
        "generate_fallback_answer": "generate_fallback_answer"
    }
)

# 종료점 설정 (수정: handle_error 제거)
workflow.add_edge("generate_rag_answer", END)
workflow.add_edge("generate_fallback_answer", END)
# workflow.add_edge("handle_error", END) # (삭제)

# 그래프 컴파일
app = workflow.compile()

# --- 7. 실행 (수정: 테스트 3 추가) ---
if __name__ == "__main__":
    
    # --- 테스트 1: RAG 성공 (Loki 로그 예시) ---
    print("===== 테스트 1 (RAG 성공) =====")
    loki_log_data = """
    {
      "logs": [
        { "timestamp": "2025-11-12 07:35:00", "namespace": "production", "pod": "api-server-7ddf", "message": "level=error msg=\\"404 Not Found: Endpoint /api/v1/user/123 does not exist\\"", "job": "api-server"}
      ],
      "metrics": [
        { "timestamp": "2025-11-12 07:35:00", "metric_name": "http_requests_4xx", "job": "api-server", "pod": "api-server-7ddf", "value": 150, "unit": "count" }
      ]
    }
    """
    
    try:
        final_state = app.invoke({"data_payload": loki_log_data})
        print("\n\n" + "="*30)
        print("--- 테스트 1 결과 ---")
        print(final_state['final_answer'])
        print("="*30)
    except Exception as e:
        print(f"오류: {e}")

    print("\n\n")

    # --- 테스트 2: RAG (부분 일치) ---
    print("===== 테스트 2 (부분 일치 RAG) =====")
    crashloop_loki_data = """
    {
      "logs": [
        { "timestamp": "2025-11-12 07:30:00", "namespace": "database", "pod": "postgres-db-0", "message": "level=error msg=\\"Pod is in CrashLoopBackOff state\\"", "job": "postgres-db"}
      ],
      "metrics": [
        { "timestamp": "2025-11-12 07:30:00", "metric_name": "kube_pod_container_status_restarts_total", "job": "postgres-db", "pod": "postgres-db-0", "value": 10, "unit": "count" }
      ]
    }
    """
    
    try:
        final_state = app.invoke({"data_payload": crashloop_loki_data})
        print("\n\n" + "="*30)
        print("--- 테스트 2 결과 ---")
        print(final_state['final_answer'])
        print("="*30)
    except Exception as e:
        print(f"오류: {e}")

    print("\n\n")

    # --- (신규) 테스트 3: RAG 실패 (폴백 - RDBMS 조회 실패) ---
    print("===== 테스트 3 (폴백 - RDBMS 조회 실패) =====")
    
    web_error_on_db_server = """
    {
      "logs": [
        {
          "stream": {
            "job": "unknown-service", 
            "namespace": "default"
          },
          "values": [
            [ "1736000000000000", "level=error msg=\\"502 Bad Gateway from nginx\\"" ]
          ]
        }
      ]
    }
    """
    
    try:
        # 'unknown-service'는 RDBMS에 없음 (폴백 유도)
        final_state = app.invoke({"data_payload": web_error_on_db_server})
        print("\n\n" + "="*30)
        print("--- 테스트 3 결과 ---")
        print(final_state['final_answer'])
        print("="*30)
    except Exception as e:
        print(f"오류: {e}")