"""
메뉴얼 전용 RAG 기반 채팅 체인
"""
import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.output_parsers import StrOutputParser
from langchain_chroma import Chroma
from typing import List, Dict, Optional

load_dotenv()

# --- 1. LLM 설정 ---
LLM_TEMPERATURE = 0.2
llm = ChatOpenAI(model="gpt-4o-mini", temperature=LLM_TEMPERATURE)
output_parser = StrOutputParser()
embedding_model = OpenAIEmbeddings(model="text-embedding-3-small")

# --- 2. 메뉴얼 Vector DB 설정 ---
MANUAL_DB_DIRECTORY = "vector_stores/chroma_db_manual"
RAG_SEARCH_DOC_COUNT = 5  # 메뉴얼 검색 시 더 많은 문서 참조
RAG_FETCH_K = 15

# --- 3. 메뉴얼 RAG 프롬프트 템플릿 ---
MANUAL_RAG_PROMPT = """
당신은 '시스템 메뉴얼 전문가'입니다.
사용자의 질문에 대해 [Manual Knowledge Base]에서 검색된 메뉴얼 내용을 바탕으로 정확하고 상세하게 답변해주세요.

[Manual Knowledge Base]:
{context}

[Chat History]:
<MessagesPlaceholder variable_name="history" />

[Current Question]:
{question}

---
[답변 규칙]:
1. [Manual Knowledge Base]의 내용을 최우선으로 활용하여 답변하세요. 메뉴얼 내용이 질문과 **어느 정도 비슷하거나 관련이 있다면**, 반드시 그 내용을 기반으로 답변하세요.
2. 메뉴얼 내용이 질문과 **직접적으로 일치**한다면, 해당 내용을 정확히 인용하여 설명하세요.
3. 메뉴얼 내용이 질문과 **부분적으로 관련**되거나 **유사한 맥락**을 다루고 있다면, 메뉴얼 내용을 참고하여 답변하되, 질문에 맞게 적절히 해석하고 설명하세요. 메뉴얼 내용을 그대로 복사하지 말고, 질문의 맥락에 맞게 재구성하여 답변하세요.
4. 메뉴얼 내용이 질문과 **완전히 무관**하거나 **전혀 관련이 없는 경우에만**, 일반적인 지식을 바탕으로 답변하되 "메뉴얼에 해당 내용이 명시되어 있지 않습니다"라고 명시하세요.
5. 메뉴얼 내용과 질문의 **유사도가 낮더라도**, 메뉴얼에서 참고할 수 있는 부분이 있다면 그것을 활용하여 답변하세요.
6. [Chat History]를 참고하여 대화의 맥락을 유지하세요.
7. 답변은 메뉴얼과 관련된 내용에 한정하세요. 메뉴얼과 무관한 질문에는 "이 채팅방은 메뉴얼 관련 질문만 답변합니다."라고 안내하세요.
"""

def get_manual_retriever():
    """메뉴얼 Vector DB에서 Retriever 생성"""
    if not os.path.exists(MANUAL_DB_DIRECTORY):
        print(f"경고: 메뉴얼 Vector DB 경로가 없습니다: {MANUAL_DB_DIRECTORY}")
        return None
    
    db = Chroma(persist_directory=MANUAL_DB_DIRECTORY, embedding_function=embedding_model)
    retriever = db.as_retriever(
        search_type="mmr",
        search_kwargs={"k": RAG_SEARCH_DOC_COUNT, "fetch_k": RAG_FETCH_K}
    )
    return retriever

async def manual_rag_chain(inputs: Dict):
    """메뉴얼 RAG 기반 채팅 체인 실행"""
    question = inputs["question"]
    history = inputs.get("history", [])
    
    # Vector DB에서 관련 문서 검색
    retriever = get_manual_retriever()
    if retriever:
        try:
            documents = await retriever.ainvoke(question)
            context = "\n\n".join([doc.page_content for doc in documents])
            print(f"[Manual RAG] 검색된 문서 수: {len(documents)}개")
        except Exception as e:
            print(f"[Manual RAG] 문서 검색 오류: {e}")
            context = "메뉴얼 검색 중 오류가 발생했습니다."
    else:
        context = "메뉴얼 Vector DB가 설정되지 않았습니다. docs/manual 폴더에 메뉴얼 문서를 추가하고 setting/update_manual_kb.py를 실행하세요."
    
    # 프롬프트 생성 및 LLM으로 답변 생성
    prompt = ChatPromptTemplate.from_template(MANUAL_RAG_PROMPT)
    chain = prompt | llm | output_parser
    
    answer = await chain.ainvoke({
        "context": context,
        "history": history,
        "question": question
    })
    
    return answer

