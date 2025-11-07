# run_query_agent.py

import sys
import os
from dotenv import load_dotenv

from db_agent.postgres_manager import get_service_type

from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough

def execute_rag_query(query_text, db_directory):
    """지정된 DB 폴더 경로를 사용하여 RAG 쿼리를 실행합니다."""
    load_dotenv()
    if not os.getenv("OPENAI_API_KEY"):
        raise ValueError("OPENAI_API_KEY가 설정되지 않았습니다.")
        
    if not os.path.exists(db_directory):
        # [수정됨] 에러 메시지를 좀 더 명확하게 변경 (run_kb_update.py로)
        return f"[오류] '{db_directory}'에 해당하는 지식베이스(Vector DB)가 없습니다. `run_kb_update.py`를 먼저 실행해주세요."

    embedding_model = OpenAIEmbeddings(model="text-embedding-3-small")
    
    print(f"-> RAG: '{db_directory}' DB 로드 중...")
    db = Chroma(persist_directory=db_directory, embedding_function=embedding_model)

    retriever = db.as_retriever(search_kwargs={"k": 3})
    llm = ChatOpenAI(model="gpt-4o-mini")

    prompt_template = """
    당신은 'HTTP 로그 분석 전문 AI 에이전트'입니다. 
    주어진 [참고 자료]를 바탕으로 사용자의 [질문]에 대해 상세하고 명확하게 답변해주세요.
    만약 [참고 자료]에 관련 내용이 없다면, "관련 정보를 찾을 수 없습니다."라고 답변하세요.

    [참고 자료]
    {context}

    [질문]
    {question}
    """
    prompt = ChatPromptTemplate.from_template(prompt_template)

    rag_chain = (
        {"context": retriever, "question": RunnablePassthrough()}
        | prompt
        | llm
        | StrOutputParser()
    )

    print("-> RAG: AI 에이전트가 답변 생성 중...")
    return rag_chain.invoke(query_text)

def process_log_query(log_ip, log_message):
    """IP와 로그 메시지를 받아, 전체 분석 파이프라인을 실행합니다."""
    print(f"--- 새 쿼리 접수 ---\nIP: {log_ip}\n로그: {log_message}\n")
    
    print(f"[1/3] RDBMS에서 IP ({log_ip})를 조회합니다...")
    service_type = get_service_type(log_ip)
    
    if service_type is None:
        return (f"[분석 중단] 오류: IP 주소 '{log_ip}'가 RDBMS에 등록되어 있지 않습니다. "
                # [수정됨] 파일명을 최신화 (setup_database.py -> run_db_setup.py)
                "`run_db_setup.py`를 실행했는지, `postgres_manager.py`에 IP가 등록되었는지 확인하세요.")

    print(f"-> 조회 결과: Service Type = '{service_type}'")

    # --- ⬇️ 여기가 핵심 수정 사항입니다 ⬇️ ---
    # 리팩토링된 폴더 구조를 반영하여 'vector_stores/' 경로를 추가합니다.
    
    # [기존 코드]
    # vector_db_path = f"chroma_db_{service_type}"
    
    # [수정된 코드]
    vector_db_path = f"vector_stores/chroma_db_{service_type}"
    # --- ⬆️ 수정 완료 ⬆️ ---

    print(f"\n[2/3] '{service_type}'에 해당하는 Vector DB ('{vector_db_path}')를 타겟합니다.")

    print(f"\n[3/3] RAG 에이전트를 호출하여 로그 분석을 시작합니다...")
    final_answer = execute_rag_query(log_message, vector_db_path)
    return final_answer

if __name__ == "__main__":
    # --- 테스트할 IP와 로그 메시지 ---
    test_ip = "192.168.1.20" # 'api_server'
    test_log = "404 Not Found 에러가 발생했는데 원인이 뭔가요?"
    
    # test_ip = "192.168.1.10" # 'web_server'
    # test_log = "500 에러가 떴어요."
    
    print("===== 마스터 쿼리 에이전트 (개별 DB) 시작 =====")
    
    try:
        answer = process_log_query(test_ip, test_log)
        print("\n\n" + "="*30)
        print("--- 🔧 AI 에이전트 최종 분석 결과 🔧 ---")
        print(answer)
        print("="*30)
    except Exception as e:
        print(f"에이전트 실행 중 예외가 발생했습니다: {e}")