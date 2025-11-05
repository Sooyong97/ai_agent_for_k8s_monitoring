import os
from dotenv import load_dotenv

from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough


def run_query_agent(query_text, db_directory):
    """
    사용자의 질문과 DB 경로를 받아 RAG 체인을 실행하고 답변을 반환합니다.
    """

    # 1. API 키 로드
    load_dotenv()
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY가 설정되지 않았습니다. .env 파일을 확인해주세요.")

    # 2. 임베딩 모델 초기화
    embedding_model = OpenAIEmbeddings(
        model="text-embedding-3-small",
        api_key=api_key
    )

    # 3. 벡터 DB 로드
    if not os.path.exists(db_directory):
        raise FileNotFoundError(f"'{db_directory}' 폴더를 찾을 수 없습니다. 먼저 DB를 생성하세요.")

    print(f"\n[INFO] Vector DB 로드 중... ({db_directory})")
    db = Chroma(
        persist_directory=db_directory,
        embedding_function=embedding_model
    )

    # 4. Retriever 생성
    retriever = db.as_retriever(search_kwargs={"k": 3})

    # 5. LLM 초기화
    llm = ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.3,
        api_key=api_key
    )

    # 6. 프롬프트 템플릿 정의
    prompt_template = """\
당신은 'HTTP 로그 분석 전문 AI 에이전트'입니다. 
아래 [참고 자료]를 바탕으로 사용자의 [질문]에 대해 상세하고 명확하게 답변해주세요.
반드시 [참고 자료]에 근거하여 오류의 원인과 구체적인 해결 방안을 제시해야 합니다.
만약 관련 내용이 없다면 "관련 정보를 찾을 수 없습니다."라고 답변하세요.

[참고 자료]
{context}

[질문]
{question}
"""
    prompt = ChatPromptTemplate.from_template(prompt_template)

    # 7. RAG 체인 구성
    rag_chain = (
        {"context": retriever, "question": RunnablePassthrough()}
        | prompt
        | llm
        | StrOutputParser()
    )

    # 8. 체인 실행
    print("\n[INFO] AI 에이전트가 답변을 생성 중입니다...\n")
    answer = rag_chain.invoke(query_text)

    return answer


# --- 독립 실행 (테스트용) ---
if __name__ == "__main__":
    DB_SAVE_PATH = "chroma_db"
    query = "http 500 internal server error가 발생했어. 로그를 분석하고 해결책을 알려줘."

    print("\n====== RAG 쿼리 에이전트 테스트 시작 ======\n")
    print(f"[사용자 질문] {query}\n")

    try:
        final_answer = run_query_agent(query, DB_SAVE_PATH)

        print("\n" + "=" * 60)
        print("AI 에이전트 최종 답변")
        print("=" * 60)
        print(final_answer.strip())  # 불필요한 공백 제거
        print("=" * 60 + "\n")

    except Exception as e:
        print(f"\n[ERROR] 에이전트 실행 중 오류 발생: {e}\n")

    print("====== 테스트 완료 ======\n")