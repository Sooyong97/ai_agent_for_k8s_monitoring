# agent_graph.py

# To use pysqlite3 instead of the built-in sqlite3
__import__('pysqlite3')
import sys
sys.modules['sqlite3'] = sys.modules.pop('pysqlite3')
import os
import json
import asyncio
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

# --- 3. 메트릭 카테고리 매핑 ---
METRIC_CATEGORY_MAP = {
    "cpu_usage_percent": "CPU",
    "memory_usage_percent": "Memory",
    "disk_read_iops": "Disk I/O",
    "disk_write_iops": "Disk I/O",
    "disk_read_bytes": "Disk I/O",
    "disk_write_bytes": "Disk I/O",
    "net_rx_bytes": "Network",
    "net_tx_bytes": "Network",
    "net_rx_errors": "Network",
    "net_tx_errors": "Network",
    "net_dropped": "Network",
    "context_switches": "System Errors",
    "packet_drops": "System Errors",
    "tcp_retransmits": "System Errors"
}

def category_to_db_name(category: str) -> str:
    """
    카테고리 이름을 Vector DB 이름으로 변환
    """
    category_map = {
        "CPU": "cpu",
        "Memory": "memory",
        "Disk I/O": "disk_io",
        "Network": "network",
        "System Errors": "system_errors"
    }
    return category_map.get(category, category.lower().replace(" ", "_").replace("/", "_"))

# --- 4. LangGraph 상태 정의 ---
class GraphState(TypedDict):
    data_payload: str
    service_type: Optional[str]
    db_directory: Optional[str]
    metric_category: Optional[str]  # CPU, Memory, Disk I/O, Network, System Errors
    search_query: Optional[str]
    documents: Optional[List[Document]]
    final_answer: Optional[str]
    error_message: Optional[str]

# --- 4. LangGraph 노드(함수) 정의 ---

async def determine_service_type(state: GraphState) -> GraphState:
    """N.1 RDBMS를 비동기로 조회하여 service_type과 DB 경로를 결정합니다."""
    data_payload = state['data_payload']
    
    identifier_key = "unknown"
    metric_category = None
    
    try:
        data_json = json.loads(data_payload)
        print(f"[DEBUG] 파싱된 데이터: {json.dumps(data_json, indent=2, ensure_ascii=False)[:500]}...")
        
        # metrics 리스트 처리
        if data_json.get("metrics"):
            metrics_list = data_json["metrics"]
            print(f"[DEBUG] metrics 리스트 발견: {len(metrics_list)}개")
            for metric in metrics_list:
                # 메트릭 이름으로 카테고리 결정 (우선순위 1)
                metric_name = metric.get("metric_name")
                print(f"[DEBUG] metric_name: {metric_name}")
                if metric_name and metric_name in METRIC_CATEGORY_MAP:
                    metric_category = METRIC_CATEGORY_MAP[metric_name]
                    identifier_key = metric_category  # 카테고리를 identifier_key로 사용
                    print(f"[DEBUG] 카테고리 매핑: {metric_name} -> {metric_category} (서비스 타입으로 사용)")
                    break
                
                # 카테고리를 찾지 못한 경우 job/namespace 사용 (우선순위 2)
                metric_info = metric.get("metric", {})
                if metric_info.get("job"):
                    identifier_key = metric_info["job"]
                    print(f"[DEBUG] job 발견: {identifier_key}")
                elif metric_info.get("namespace"):
                    identifier_key = metric_info["namespace"]
                    print(f"[DEBUG] namespace 발견: {identifier_key}")
                
                # job이나 namespace를 찾았으면 루프 종료
                if identifier_key != "unknown":
                    break
        
        # 단일 메트릭 객체 처리 (리스트가 아닌 경우)
        elif data_json.get("metric") or data_json.get("metric_name"):
            print("[DEBUG] 단일 메트릭 객체 발견")
            metric = data_json
            
            # 메트릭 이름으로 카테고리 결정 (우선순위 1)
            metric_name = metric.get("metric_name")
            print(f"[DEBUG] metric_name: {metric_name}")
            if metric_name and metric_name in METRIC_CATEGORY_MAP:
                metric_category = METRIC_CATEGORY_MAP[metric_name]
                identifier_key = metric_category  # 카테고리를 identifier_key로 사용
                print(f"[DEBUG] 카테고리 매핑: {metric_name} -> {metric_category} (서비스 타입으로 사용)")
            else:
                # 카테고리를 찾지 못한 경우 job/namespace 사용 (우선순위 2)
                metric_info = metric.get("metric", {})
                if metric_info.get("job"):
                    identifier_key = metric_info["job"]
                    print(f"[DEBUG] job 발견: {identifier_key}")
                elif metric_info.get("namespace"):
                    identifier_key = metric_info["namespace"]
                    print(f"[DEBUG] namespace 발견: {identifier_key}") 
        
        if identifier_key == "unknown" and data_json.get("logs"):
            for log_entry in data_json["logs"]:
                if log_entry.get("job"):
                    identifier_key = log_entry["job"]
                    break
                if log_entry.get("stream", {}).get("job"):
                    identifier_key = log_entry.get("stream").get("job")
                    break
        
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
        import traceback
        traceback.print_exc()
    
    print(f"[DEBUG] 최종 identifier_key: {identifier_key}, metric_category: {metric_category}")
    
    # 동기 함수인 get_service_type을 비동기 이벤트 루프에서 차단하지 않도록 별도 스레드에서 실행
    service_type = await asyncio.to_thread(get_service_type, identifier_key)
    print(f"[DEBUG] 조회된 service_type: {service_type}")
    
    if service_type is None:
        print(f"[DEBUG] RDBMS 조회 실패 - identifier_key: {identifier_key}")
        return {
            "error_message": f"오류: RDBMS에 식별자 없음. 식별자: '{identifier_key}'. run_db_setup.py 확인."
        }
    else:
        result = {
            "service_type": service_type,
        }
        
        # 메트릭 카테고리가 있으면 카테고리별 Vector DB 사용
        if metric_category:
            db_name = category_to_db_name(metric_category)
            result["db_directory"] = f"vector_stores/chroma_db_{db_name}"
            result["metric_category"] = metric_category
            print(f"[DEBUG] 메트릭 카테고리: {metric_category}, 서비스 타입: {service_type}, Vector DB: chroma_db_{db_name}")
        else:
            # 일반 서비스 타입 Vector DB 사용
            result["db_directory"] = f"vector_stores/chroma_db_{service_type}"
            print(f"[DEBUG] 일반 서비스 타입 Vector DB: chroma_db_{service_type}")
        
        return result

async def generate_search_query(state: GraphState) -> GraphState:
    """N.2 LLM (1단계)을 비동기로 호출하여 RAG 검색어를 생성합니다."""
    metric_category = state.get('metric_category', '')
    category_hint = f" [카테고리: {metric_category}]" if metric_category else ""
    
    prompt_summarize = ChatPromptTemplate.from_template("""
    당신은 쿠버네티스(K8s) 환경의 Prometheus, Loki 모니터링 전문가입니다.
    주어진 [Problem Data]와 [Service Type]{category_hint}을 바탕으로,
    Vector DB에서 해결책을 찾기 위한 핵심 검색어(Search Query) 1줄을 생성해주세요.
    검색어는 증상과 서비스 타입을 포함해야 합니다. (예: CPU usage high, memory usage critical, disk I/O problem)
    [Service Type]
    {service_type}
    [Problem Data]
    {data}
    """)
    chain_summarize = prompt_summarize | llm | output_parser
    
    query = await chain_summarize.ainvoke({
        "data": state['data_payload'], 
        "service_type": state['service_type'],
        "category_hint": category_hint
    })
    print(f"[DEBUG] 생성된 검색어: {query}")
    return {"search_query": query}

async def retrieve_documents(state: GraphState) -> GraphState:
    """N.3 Vector DB(Chroma)에서 문서를 비동기로 검색(MMR)합니다."""
    db_directory = state['db_directory']
    search_query = state.get('search_query', '')
    
    print(f"[DEBUG] Vector DB 검색 시작 - 경로: {db_directory}, 검색어: {search_query}")
    
    if not os.path.exists(db_directory):
        print(f"[DEBUG] 경고: Vector DB 경로 없음: {db_directory}")
        return {"documents": []}

    try:
        db = Chroma(persist_directory=db_directory, embedding_function=embedding_model)
        
        # 카테고리별 Vector DB를 사용하므로 필터링 불필요
        retriever = db.as_retriever(
            search_type="mmr",
            search_kwargs={"k": RAG_SEARCH_DOC_COUNT, "fetch_k": RAG_FETCH_K}
        )
        
        documents = await retriever.ainvoke(search_query)
        print(f"[DEBUG] 검색된 문서 수: {len(documents)}개 (Vector DB: {db_directory})")
        
        if documents:
            print(f"[DEBUG] 첫 번째 문서 미리보기: {documents[0].page_content[:200]}...")
        
        return {"documents": documents}
    except Exception as e:
        print(f"[DEBUG] Vector DB 검색 오류: {e}")
        import traceback
        traceback.print_exc()
        return {"documents": []}

async def generate_rag_answer(state: GraphState) -> GraphState:
    """N.4 LLM (2단계 - RAG)을 비동기로 호출하여 최종 답변을 생성합니다."""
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
    
    answer = await chain_rag.ainvoke({
        "context": state['documents'],
        "question": state['data_payload']
    })
    return {"final_answer": answer}

async def generate_fallback_answer(state: GraphState) -> GraphState:
    """N.5 LLM (2단계 - 폴백)을 비동기로 호출하여 최종 답변을 생성합니다."""
    
    prompt_fallback = ChatPromptTemplate.from_template("""
    당신은 '쿠버네티스(K8s) 환경 장애 대응 전문가'입니다.
    주어진 [Problem Data] (Prometheus metric 또는 Loki log)를 분석해주세요.
    내부 지식베이스에 관련 자료가 없습니다. (참고: RDBMS에 등록되지 않은 서비스일 수 있습니다.)
    당신의 일반 K8s SRE 지식을 총동원하여 문제의 원인과 해결 방안을 상세히 답변해주세요.
    [Problem Data]
    {question}
    """)
    chain_fallback = prompt_fallback | llm | output_parser
    
    answer = await chain_fallback.ainvoke({"question": state['data_payload']})
    return {"final_answer": answer}

# --- 5. LangGraph 엣지(Edge) 정의 (라우터) ---

def decide_service_type_path(state: GraphState) -> str:
    """RDBMS 조회 결과에 따라 RAG 또는 폴백으로 분기."""
    if state.get("error_message"):
        return "go_to_fallback"
    else:
        return "go_to_rag_pipeline"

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

# 진입점 설정
workflow.set_entry_point("determine_service_type")

# 엣지 연결 (수정: RDBMS 실패 시 폴백으로)
workflow.add_conditional_edges(
    "determine_service_type",
    decide_service_type_path,
    {
        "go_to_rag_pipeline": "generate_search_query",
        "go_to_fallback": "generate_fallback_answer"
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

# 그래프 컴파일
app = workflow.compile()