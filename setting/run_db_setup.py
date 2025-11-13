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
    """[노드 1] RDBMS를 조회하여 service_type과 DB 경로를 결정합니다."""
    print("--- [노드 1] 서비스 타입 조회 ---")
    data_payload = state['data_payload']
    
    identifier_key = "unknown"
    try:
        data_json = json.loads(data_payload)
        
        # --- ⬇️ (핵심 수정) 더 안정적인 파싱 로직으로 변경 ⬇️ ---
        
        # 1순위: 'metrics' 리스트를 순회하며 'job' 찾기
        if data_json.get("metrics"):
            for metric in data_json["metrics"]:
                if metric.get("job"):
                    identifier_key = metric["job"]
                    break # 찾았으면 중단
        
        # 2순위: (metrics에서 못 찾았을 경우) 'logs' 리스트를 순회하며 'job' 찾기
        if identifier_key == "unknown" and data_json.get("logs"):
            for log_entry in data_json["logs"]:
                if log_entry.get("job"):
                    identifier_key = log_entry["job"]
                    break # 찾았으면 중단
        
        # 3순위: (job을 못 찾았을 경우) 'logs' 리스트를 순회하며 'namespace' 찾기
        if identifier_key == "unknown" and data_json.get("logs"):
             for log_entry in data_json["logs"]:
                if log_entry.get("namespace"):
                    identifier_key = log_entry["namespace"]
                    break # 찾았으면 중단
        # --- ⬆️ (수정 완료) ⬆️ ---

    except Exception as e:
        print(f"-> 파싱 경고: {e}")

    print(f"-> 파싱. 식별자: {identifier_key}")
    service_type = get_service_type(identifier_key)
    
    if service_type is None:
        print(f"-> RDBMS 조회 실패.")
        return {
            "error_message": f"오류: RDBMS에 식별자 없음. 식별자: '{identifier_key}'. run_db_setup.py 확인."
        }
    else:
        print(f"-> 조회. 타입: {service_type}")
        return {
            "service_type": service_type,
            "db_directory": f"vector_stores/chroma_db_{service_type}"
        }

def generate_search_query(state: GraphState) -> GraphState:
    """[노드 2] LLM (1단계)을 호출하여 RAG 검색어를 생성합니다."""
    print("--- [노드 2] 검색어 생성 ---")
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
    """[노드 3] Vector DB(Chroma)에서 문서를 검색(MMR)합니다."""
    print("--- [노드 3] 문서 검색 ---")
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
    """[노드 4] LLM (2단계 - RAG)을 호출하여 최종 답변을 생성합니다."""
    print("--- [노드 4] RAG 답변 생성 ---")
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
    """[노드 5] LLM (2단계 - 폴백)을 호출하여 최종 답변을 생성합니다."""
    print("--- [노드 5] 폴백 답변 생성 ---")
    prompt_fallback = ChatPromptTemplate.from_template("""
    당신은 '쿠버네티스(K8s) 환경 장애 대응 전문가'입니다.
    주어진 [Problem Data] (Prometheus metric 또는 Loki log)를 분석해주세요.
    내부 지식베이스에 관련 자료가 없습니다.
    당신의 일반 K8s SRE 지식을 총동원하여 문제의 원인과 해결 방안을 상세히 답변해주세요.
    [Problem Data]
    {question}
    """)
    chain_fallback = prompt_fallback | llm | output_parser
    
    answer = chain_fallback.invoke({"question": state['data_payload']})
    return {"final_answer": answer}

def handle_error(state: GraphState) -> GraphState:
    """[노드 6] RDBMS 조회 실패 시 에러 메시지를 반환합니다."""
    print("--- [노드 6] RDBMS 조회 실패 ---")
    return {"final_answer": state['error_message']}

# --- 5. LangGraph 엣지(Edge) 정의 (라우터) ---

def decide_service_type_path(state: GraphState) -> str:
    """RDBMS 조회 결과에 따라 다음 노드를 결정합니다."""
    if state.get("error_message"):
        return "handle_error"
    else:
        return "generate_search_query"

def decide_rag_path(state: GraphState) -> str:
    """문서 검색 결과에 따라 RAG 또는 폴백 노드를 결정합니다."""
    if state.get("documents"):
        return "generate_rag_answer"
    else:
        return "generate_fallback_answer"

# --- 6. 그래프 구성 및 컴파일 ---
workflow = StateGraph(GraphState)

# 노드 추가
workflow.add_node("determine_service_type", determine_service_type)
workflow.add_node("generate_search_query", generate_search_query)
workflow.add_node("retrieve_documents", retrieve_documents)
workflow.add_node("generate_rag_answer", generate_rag_answer)
workflow.add_node("generate_fallback_answer", generate_fallback_answer)
workflow.add_node("handle_error", handle_error)

# 진입점 설정
workflow.set_entry_point("determine_service_type")

# 엣지 연결
workflow.add_conditional_edges(
    "determine_service_type",
    decide_service_type_path,
    {
        "generate_search_query": "generate_search_query",
        "handle_error": "handle_error"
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

# 종료점 설정
workflow.add_edge("generate_rag_answer", END)
workflow.add_edge("generate_fallback_answer", END)
workflow.add_edge("handle_error", END)

# 그래프 컴파일
app = workflow.compile()

# --- 7. 실행 ---
if __name__ == "__main__":
    
    # --- 테스트 1: RAG 성공 (Loki 로그 예시) ---
    print("===== 테스트 1 (RAG) =====")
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
        # LangGraph 실행: 'inputs'는 GraphState의 'data_payload' 키에 매핑됨
        final_state = app.invoke({"data_payload": loki_log_data})
        print("\n\n" + "="*30)
        print("--- 테스트 1 결과 ---")
        print(final_state['final_answer'])
        print("="*30)
    except Exception as e:
        print(f"오류: {e}")

    print("\n\n")

    # --- 테스트 2: 폴백 (K8s와 관련 있지만 DB에는 없는 질문) ---
    print("===== 테스트 2 (폴백) =====")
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