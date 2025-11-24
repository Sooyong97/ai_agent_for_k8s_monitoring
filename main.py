# main.py

import sys
import os
import traceback
import httpx
from dotenv import load_dotenv
from typing import List, Optional, Any, Dict

# --- FastAPI 및 Pydantic ---
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

# --- LangGraph 및 LLM 체인 ---
from agent_graph import app as agent_rag_app 
from chat_llm import stateful_chain

app = FastAPI(
    title="K8s 모니터링 분석 에이전트 API",
    description="최초 분석(/analyze) 및 지속 대화(/chat) 엔드포인트를 제공합니다.",
    version="1.1.0"
)

# --- 환경변수 로드 ---
load_dotenv()
SPRING_BACKEND_URL = os.getenv("SPRING_BACKEND_URL", "http://127.0.0.1:8080/api/v1/alerts/report")

# --- Pydantic 모델 정의 ---

class LogEntry(BaseModel):
    timestamp: str
    namespace: Optional[str] = None
    pod: Optional[str] = None
    message: Optional[str] = None
    job: Optional[str] = None
    stream: Optional[dict] = None
    values: Optional[list] = None

class MetricInfo(BaseModel):
    container: Optional[str] = None
    endpoint: Optional[str] = None
    instance: Optional[str] = None
    job: Optional[str] = None
    namespace: Optional[str] = None
    pod: Optional[str] = None
    service: Optional[str] = None

class MetricEntry(BaseModel):
    metric: MetricInfo
    value: List[Any]  # [timestamp, value_string]
    metric_name: str
    anomaly_detected: bool
    severity: str  # "CRITICAL" or "WARNING"
    message: str
    detection_timestamp: int

# /analyze 엔드포인트의 전체 Request Body
class AnalysisPayload(BaseModel):
    logs: Optional[List[LogEntry]] = Field(default_factory=list)
    metrics: Optional[List[MetricEntry]] = Field(default_factory=list)

# /analyze 엔드포인트의 Response Body (호출자에게 반환)
class ReportStatus(BaseModel):
    status: str
    detail: str
    reported_to: str

# --- API 엔드포인트 1: /analyze ---

@app.post("/analyze",
          response_model=ReportStatus,
          summary="[최초 분석] 로그/메트릭 분석 및 백엔드 리포트")
async def analyze_payload(payload: AnalysisPayload, request: Request):
    """
    K8s 로그/메트릭 페이로드를 받아, RAG 에이전트로 분석 후,
    그 결과를 Spring Boot 백엔드로 전송(POST)합니다.
    """
    final_state = {}
    payload_to_spring = {}
    
    try:
        payload_str = payload.model_dump_json()
        # LangGraph RAG 앱 실행
        final_state = await agent_rag_app.ainvoke({"data_payload": payload_str})
        
        if not final_state.get("final_answer"):
            raise Exception("Agent (RAG) finished but final_answer was not set.")

        analysis_type = "FALLBACK"
        if final_state.get("documents"):
            analysis_type = "RAG"
        
        payload_to_spring = {
            "status": "success",
            "analysis_type": analysis_type,
            "service_type": final_state.get("service_type", "unknown"),
            "final_answer": final_state["final_answer"],
            "error_message": None
        }

    except Exception as e:
        print(f"[Agent Error] /analyze 실패: {e}")
        traceback.print_exc()
        payload_to_spring = {
            "status": "error", "analysis_type": "NONE",
            "service_type": final_state.get("service_type", "unknown"),
            "final_answer": "AI 에이전트 (RAG) 실행 중 치명적인 오류가 발생했습니다.",
            "error_message": str(e)
        }

    # Spring 백엔드로 /report 전송
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(SPRING_BACKEND_URL, json=payload_to_spring, timeout=10.0)
            response.raise_for_status()
        
        print(f"[Agent Report] 백엔드 전송 성공 (Status: {response.status_code})")
        return ReportStatus(
            status="success",
            detail="Analysis result reported to backend.",
            reported_to=SPRING_BACKEND_URL
        )
    except httpx.RequestError as http_err:
        print(f"[Agent Report Error] 백엔드({SPRING_BACKEND_URL}) 전송 실패: {http_err}")
        raise HTTPException(
            status_code=502,
            detail=f"Agent analysis complete, but failed to report to backend: {http_err}"
        )

# --- API 엔드포인트 2: /chat (지속 대화) ---

# Spring(AiAgentClient)이 보낼 Pydantic 모델
class ChatRequest(BaseModel):
    initial_context: str
    history: List[Dict[str, str]]
    user_message: str

# Spring(AiAgentClient)으로 보낼 Pydantic 모델
class ChatResponse(BaseModel):
    ai_answer: str

@app.post("/chat",
          response_model=ChatResponse,
          summary="채팅방의 컨텍스트 기반 대화")
async def stateful_chat(request: ChatRequest):
    """
    Spring 백엔드로부터 '초기 컨텍스트'와 '대화 내역'을 받아,
    주제에 맞는 대화형 답변을 생성합니다.
    """
    try:
        # chat_llm.py의 stateful_chain 사용
        answer = await stateful_chain.ainvoke({
            "context": request.initial_context,
            "history": request.history,
            "question": request.user_message
        })
        
        return ChatResponse(ai_answer=answer)
        
    except Exception as e:
        print(f"[Agent Error] /chat 실패: {e}")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"LLM 체인 실행 중 오류: {e}")

#루트 경로
@app.get("/")
def read_root():
    return {"status": "K8s Analysis Agent is running", "reporting_to": SPRING_BACKEND_URL}