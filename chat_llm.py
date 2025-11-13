from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.output_parsers import StrOutputParser
from typing import List, Dict, Any

# --- 1. LLM 설정 ---
LLM_TEMPERATURE = 0.2
llm = ChatOpenAI(model="gpt-4o-mini", temperature=LLM_TEMPERATURE)
output_parser = StrOutputParser()

# --- 2. 주제 범위 한정(Scoped) RAG + History 체인 ---

# 이 프롬프트가 핵심입니다: 
# 1. 'system_context' (AI의 첫 분석 결과)를 기반으로
# 2. 'history' (대화 내역)를 참고하여
# 3. 'question' (사용자 질문)에 답합니다.
# 4. 'guardrail' (주제 한정) 역할을 수행합니다.
PROMPT_TEMPLATE = """
당신은 '쿠버네티스(K8s) 장애 분석 전문가'입니다.
당신은 현재 [System Context]에 제시된 특정 장애 상황에 대해 사용자와 대화하고 있습니다.
[System Context]와 [Chat History]를 바탕으로 사용자의 [Current Question]에 답변해주세요.

[System Context] (이 대화방의 주제):
{context}

[Chat History]:
<MessagesPlaceholder variable_name="history" />

[Current Question]:
{question}

---
[답변 규칙]:
1.  답변은 반드시 [System Context] (K8s 장애)와 관련된 내용이어야 합니다.
2.  사용자의 질문이 [System Context]와 관련 없는 일반적인 질문(예: "오늘 날씨 어때?", "비트코인 가격 알려줘")이라면, "이 채팅방의 주제(K8s 장애 분석)와 관련 없는 질문입니다."라고만 답변해야 합니다.
3.  [Chat History]를 참고하여 대화의 맥락을 유지하세요.
"""

# LangChain Expression Language (LCEL)로 체인 구성
def create_stateful_chat_chain():
    prompt = ChatPromptTemplate.from_template(PROMPT_TEMPLATE)
    
    chain = prompt | llm | output_parser
    return chain

# 체인 인스턴스 생성
stateful_chain = create_stateful_chat_chain()