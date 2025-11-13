K8s 모니터링 분석 에이전트 (FastAPI + LangGraph)

이 프로젝트는 K8s의 Loki 로그 및 Prometheus 메트릭을 JSON으로 받아, RAG 및 LLM을 통해 장애를 분석하고 해결책을 제시하는 API 서버입니다.

1. 필수 라이브러리 설치

# FastAPI 및 서버
pip install fastapi pydantic uvicorn[standard]

# LangGraph 및 LangChain
pip install langgraph langchain langchain-openai langchain-chroma

# DB 및 유틸
pip install psycopg2-binary python-dotenv sentence-transformers
pip install PyMuPDF python-docx


2. (1회 실행) DB 설정

PostgreSQL DB 정보를 .env 파일에 설정한 후, run_db_setup.py를 실행하여 service_map 테이블을 생성합니다.

python run_db_setup.py


3. (필요시) Vector DB 업데이트

새로운 장애 대응 문서를 docs/ 폴더에 추가한 후, run_kb_update.py를 실행하여 Vector DB를 업데이트합니다.

python run_kb_update.py


4. (메인) API 서버 실행

Uvicorn을 사용하여 FastAPI 서버를 시작합니다.

# --reload 옵션은 개발 중에 코드가 변경될 때마다 서버를 자동 재시작합니다.
uvicorn main:app --reload --host 0.0.0.0 --port 8000


서버가 실행되면, https://www.google.com/search?q=http://127.0.0.1:8000/docs 에서 자동 생성된 API 문서를 확인할 수 있습니다.

5. API 테스트 (curl)

서버가 실행 중인 터미널 외에 새 터미널을 열고, 아래 curl 명령어를 실행하여 /analyze 엔드포인트를 테스트합니다.

curl -X POST "[http://127.0.0.1:8000/analyze](http://127.0.0.1:8000/analyze)" \
-H "Content-Type: application/json" \
-d '{
  "logs": [
    { 
      "timestamp": "2025-11-12 07:35:00", 
      "namespace": "production", 
      "pod": "api-server-7ddf", 
      "message": "level=error msg=\\"404 Not Found: Endpoint /api/v1/user/123 does not exist\\"", 
      "job": "api-server"
    }
  ],
  "metrics": [
    { 
      "timestamp": "2025-11-12 07:35:00", 
      "metric_name": "http_requests_4xx", 
      "job": "api-server", 
      "pod": "api-server-7ddf", 
      "value": 150, 
      "unit": "count" 
    }
  ]
}'


예상 응답 (JSON):

{
  "analysis_result": "주어진 문제 데이터와 지식 기반을 분석한 결과, 다음과 같은 원인과 해결 방안을 도출할 수 있습니다...\n\n### 문제 원인\n로그에서 확인된 \"404 Not Found...\""
}
