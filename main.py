from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional, Any

from agent_graph import app as agent_app

app = FastAPI(
    title="K8s 모니터링 분석 에이전트 API",
    description="",
    version="1.0.0"
)

# 입력 페이로드의 Log 구조
class LogEntry(BaseModel):
    timestamp: str
    namespace: Optional[str] = None
    pod: Optional[str] = None
    message: Optional[str] = None
    job: Optional[str] = None
    stream: Optional[dict] = None
    values: Optional[list] = None

# 입력 페이로드의 Metric 구조
class MetricEntry(BaseModel):
    timestamp: Optional[str] = None
    metric_name: Optional[str] = None
    instance: Optional[str] = None
    job: Optional[str] = None
    namespace: Optional[str] = None
    pod: Optional[str] = None
    value: Any
    unit: Optional[str] = None

# /analyze 엔드포인트의 전체 Request Body
class AnalysisPayload(BaseModel):
    logs: Optional[List[LogEntry]] = Field(default_factory=list)
    metrics: Optional[List[MetricEntry]] = Field(default_factory=list)

# /analyze 엔드포인트의 Response Body
class AnalysisResponse(BaseModel):
    analysis_result: str

# --- API 엔드포인트 정의 ---

@app.get("/", summary="서버 상태 확인")
def read_root():
    return {"status": "K8s Analysis Agent is running"}

@app.post("/analyze", 
          response_model=AnalysisResponse,
          summary="로그/메트릭 페이로드 분석")
async def analyze_payload(payload: AnalysisPayload):
    """
    K8s 로그 및/또는 메트릭이 포함된 JSON 페이로드를 받아
    RAG 에이전트를 통해 분석 결과와 해결 방안을 반환
    """
    try:
        # Pydantic 모델을 다시 JSON 문자열로 변환하여 LangGraph에 전달
        payload_str = payload.model_dump_json()

        final_state = await agent_app.ainvoke({"data_payload": payload_str})
        
        if final_state.get("final_answer"):
            return AnalysisResponse(analysis_result=final_state['final_answer'])
        else:
            raise HTTPException(status_code=500, detail="에이전트가 답변을 생성하지 못했습니다.")
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"서버 내부 오류: {e}")