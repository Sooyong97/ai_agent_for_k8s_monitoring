import sys
import os
from dotenv import load_dotenv

from db_agent.postgres_manager import get_service_type

from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnableBranch, RunnableLambda, RunnablePassthrough # 분기, 커스텀 함수 모듈.

def execute_rag_query(query_text, db_directory):
    """DB 검색. RAG 또는 폴백 답변. 반환."""
    load_dotenv()
    if not os.getenv("OPENAI_API_KEY"):
        raise ValueError("OPENAI_API_KEY가 설정되지 않았습니다.")
        
    if not os.path.exists(db_directory):
        return f"'{db_directory}'에 해당하는 Vector DB가 없습니다. `run_kb_update.py`를 먼저 실행해주세요."

    embedding_model = OpenAIEmbeddings(model="text-embedding-3-small")
    
    print(f"-> RAG: DB 로드. 경로: {db_directory}")
    db = Chroma(persist_directory=db_directory, embedding_function=embedding_model)

    retriever = db.as_retriever(search_kwargs={"k": 3})
    llm = ChatOpenAI(model="gpt-4o-mini")
    output_parser = StrOutputParser()

    # --- 1. 프롬프트 정의. ---

    # 프롬프트 A. RAG.
    prompt_rag = ChatPromptTemplate.from_template("""
    당신은 'HTTP 로그 분석 전문 AI 에이전트'입니다. 
    반드시 주어진 [참고 자료]에 근거하여 사용자의 [질문]에 답변해야 합니다.

    [참고 자료]
    {context}

    [질문]
    {question}
    """)

    # 프롬프트 B. 폴백.
    prompt_fallback = ChatPromptTemplate.from_template("""
    당신은 'HTTP 로그 분석 전문 AI 에이전트'입니다. 
    내부 지식베이스에서 관련 자료를 찾지 못했습니다. 
    대신, 당신의 지식을 총동원하여 사용자의 [질문]에 대해 최선의 답변을 해주세요.

    [질문]
    {question}
    """)

    # --- 2. 체인 정의. ---

    # 체인 1. RAG.
    rag_chain = (
        prompt_rag
        | llm
        | output_parser
    )
    
    # 체인 2. 폴백.
    fallback_chain = (
        prompt_fallback
        | llm
        | output_parser
    )

    # --- 3. 분기 정의. ---

    def check_docs_exist(inputs: dict) -> bool:
        """RAG 문서 검색 확인. 로그 출력. 반환: bool."""
        if inputs.get("context"):
            print("-> RAG: 문서 찾음. RAG 답변 생성.")
            return True
        else:
            print("-> RAG: 문서 없음. 폴백 답변 생성.")
            return False

    # 분기. (조건, RAG 체인), 폴백 체인.
    branch = RunnableBranch(
        (RunnableLambda(check_docs_exist), rag_chain), 
        fallback_chain                               
    )

    # --- 4. 전체 체인 통합. ---
    
    # 1. 입력 딕셔너리 생성.
    setup_and_retrieval = {
        "context": retriever,           # 입력 -> 리트리버 -> context 생성.
        "question": RunnablePassthrough() # 입력 -> question 생성.
    }

    # 2. 딕셔너리를 분기 체인으로 전달.
    full_chain = setup_and_retrieval | branch

    print("-> RAG: 체인 실행...")
    return full_chain.invoke(query_text)

# -----------------------------------------------------------------
def process_log_query(log_ip, log_message):
    """메인 파이프라인. IP/로그 입력. 답변 반환."""
    print(f"--- 쿼리 접수 ---\nIP: {log_ip}\n로그: {log_message}\n")
    
    print(f"[1/3] RDBMS 조회. IP: {log_ip}")
    service_type = get_service_type(log_ip)
    
    if service_type is None:
        return (f"오류: RDBMS에 IP 없음. IP: '{log_ip}'. run_db_setup.py 확인.")

    print(f"-> 조회. 타입: {service_type}")

    vector_db_path = f"vector_stores/chroma_db_{service_type}"

    print(f"\n[2/3] Vector DB 타겟. 경로: {vector_db_path}")

    print(f"\n[3/3] RAG 에이전트 호출.")
    final_answer = execute_rag_query(log_message, vector_db_path)
    return final_answer

if __name__ == "__main__":
    print("===== 테스트 =====")
    test_ip_1 = "192.168.1.20" # RAG (api_server)
    test_log_1 = "404 Not Found 에러가 발생했는데 원인이 뭔가요?" # RAG (DB에 있음)
    
    try:
        answer_1 = process_log_query(test_ip_1, test_log_1)
        print("\n\n" + "="*30)
        print("--- 테스트 1 결과 ---")
        print(answer_1)
        print("="*30)
    except Exception as e:
        print(f"오류: {e}")

    print("\n\n")