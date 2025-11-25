# K8s 모니터링 분석 AI 에이전트

본 프로젝트는 쿠버네티스(K8s) 환경에서 수집된 Prometheus 메트릭 및 Loki 로그 데이터를 분석하여, 장애 원인과 해결 방안을 제시하는 비동기 FastAPI 기반 AI 에이전트입니다.  
라우터(Router) 기반 RAG(Retrieval-Augmented Generation) 파이프라인을 활용하며, PostgreSQL과 ChromaDB를 연동합니다.

---

## 1. 핵심 아키텍처

### 전체 흐름
1. **입력**: 모니터링 시스템에서 `/analyze` 엔드포인트로 로그(`logs`) 또는 메트릭(`metrics`) JSON 페이로드 전송
2. **라우팅 (N.1)**: LangGraph의 `determine_service_type` 노드 실행
   - JSON 페이로드에서 K8s 식별자(`job`, `namespace`) 파싱
   - PostgreSQL의 `service_map` 테이블 조회 → `service_type` 확인
3. **분기**
   - 조회 성공 → RAG 파이프라인
   - 조회 실패 → Fallback 파이프라인
4. **검색어 생성 (N.2)**: LLM이 원본 데이터 + service_type 기반으로 Vector DB 검색어 생성
5. **문서 검색 (N.3)**
   - MMR(Minimal Marginal Relevance) 방식으로 service_type별 Vector DB 조회
   - 문서 존재 → RAG 답변 (N.4)
   - 문서 없음 → Fallback 답변 (N.5)
6. **응답**: 최종 분석 결과를 JSON 형태로 반환

### RAG vs Fallback
- **RAG**: `[원본 데이터] + [검색된 KB 문서] + [전문가 프롬프트]` 조합
- **Fallback**: `[원본 데이터] + [일반 지식 프롬프트]` 조합, KB 문서가 없는 경우 사용

---

## 2. 주요 기능

- **라우터 기반 RAG**: PostgreSQL을 라우터로 사용, 서비스 유형별 전문가(Vector DB)에게 작업 분배
- **다중 Vector DB**: 서비스 유형별 및 메트릭 카테고리별 ChromaDB 사용으로 검색 정확도 향상
- **메트릭 카테고리별 분리**: CPU, Memory, Disk I/O, Network, System Errors별 독립 Vector DB
- **2단계 LLM 분석**: 검색어 생성 → 답변 생성
- **유연한 폴백 로직**: RDBMS 또는 Vector DB 실패 시 일반 지식 기반 대응
- **비동기 API**: FastAPI + LangGraph async/await 처리
- **중복 방지 Upsert**: hashlib 기반 문서 중복 저장 방지
- **메뉴얼 전용 채팅**: `/chatm` 엔드포인트로 메뉴얼 기반 RAG 채팅 지원
- **PDF 자동 분류**: PDF 문서를 메트릭 항목별로 자동 분류하여 KB에 저장

---

## 3. 기술 스택

- **서버**: FastAPI, Uvicorn
- **AI Core**: LangGraph, LangChain (LCEL)
- **LLM**: OpenAI GPT-4o-mini
- **라우터 DB**: PostgreSQL (`psycopg2-binary`)
- **Vector DB**: ChromaDB (`langchain-chroma`)
- **문서 처리**: PyMuPDF, python-docx, langchain-text-splitters
- **유틸**: Pydantic, python-dotenv, sentence-transformers

---

## 4. 설치 및 설정

### 4.1. 저장소 복제 및 가상환경 설정
```bash
git clone <your-repo-url>
cd <your-repo-folder>
python -m venv .venv
source .venv/bin/activate
```

### 4.2. 환경 변수 (.env) 설정
 - 프로젝트 루트에 `.env` 파일을 생성하고 아래 내용을 입력합니다.

```bash
# OpenAI
OPENAI_API_KEY="sk-YourSecretOpenAI_Key"

# PostgreSQL 접속 정보
DB_NAME="log_agent_db"
DB_USER="your_postgres_user"
DB_PASSWORD="your_postgres_password"
DB_HOST="localhost"
DB_PORT="5432"
```

---

## 5. 실행 방법

### 5.1. RDBMS 설정 (최초 1회)
```bash
cd /home/opc/RAG_agent
source .venv/bin/activate
python setting/run_db_setup.py
```

### 5.2. Vector DB 지식 업데이트
```bash
python setting/run_kb_update.py
```

### 5.3. PDF 메트릭 문서 처리 (선택)
```bash
python setting/process_pdf_metrics.py
```

### 5.4. 메뉴얼 KB 업데이트 (선택)
```bash
# docs/manual 폴더에 메뉴얼 문서 추가 후
python setting/update_manual_kb.py
```

### 5.5. FastAPI 서버 실행
```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```
 - 브라우저에서 http://127.0.0.1:8000/docs 접속 → API 문서 확인

---

## 6. API 테스트

### 6.1. 페이로드 구조
```json
{
  "logs": [
    { 
      "timestamp": "...", 
      "namespace": "...", 
      "pod": "...", 
      "message": "...", 
      "job": "..." 
    }
  ],
  "metrics": [
    {
      "metric": {
        "container": "node-exporter",
        "endpoint": "http-metrics",
        "instance": "10.0.2.131:9100",
        "job": "node-exporter",
        "namespace": "monitoring",
        "pod": "prometheus-prometheus-node-exporter-gfqfv",
        "service": "prometheus-prometheus-node-exporter"
      },
      "value": [1763940574.735, "95.23"],
      "metric_name": "cpu_usage_percent",
      "anomaly_detected": true,
      "severity": "CRITICAL",
      "message": "CPU 사용률이 90%로 Critical 임계값(90.00%)을 초과했습니다.",
      "detection_timestamp": 1763940574
    }
  ]
}
```

**지원되는 메트릭 타입:**
- **CPU**: `cpu_usage_percent`
- **Memory**: `memory_usage_percent`
- **Disk I/O**: `disk_read_iops`, `disk_write_iops`, `disk_read_bytes`, `disk_write_bytes`
- **Network**: `net_rx_bytes`, `net_tx_bytes`, `net_rx_errors`, `net_tx_errors`, `net_dropped`
- **시스템 에러 지표**: `context_switches`, `packet_drops`, `tcp_retransmits`

### 6.2. 테스트
```json
curl -X POST "http://127.0.0.1:8000/analyze" \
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
      "metric": {
        "container": "node-exporter",
        "endpoint": "http-metrics",
        "instance": "10.0.2.131:9100",
        "job": "node-exporter",
        "namespace": "monitoring",
        "pod": "prometheus-prometheus-node-exporter-gfqfv",
        "service": "prometheus-prometheus-node-exporter"
      },
      "value": [1763940574.735, "95.23"],
      "metric_name": "cpu_usage_percent",
      "anomaly_detected": true,
      "severity": "CRITICAL",
      "message": "CPU 사용률이 95.23%로 Critical 임계값(90.00%)을 초과했습니다.",
      "detection_timestamp": 1763940574
    }
  ]
}'
```

### 6.3. 메뉴얼 채팅 API
```json
curl -X POST "http://127.0.0.1:8000/chatm" \
-H "Content-Type: application/json" \
-d '{
  "initial_context": "메뉴얼 채팅",
  "history": [],
  "user_message": "시스템 설치 방법을 알려주세요"
}'
```

### 6.4. 예상 답변
```json
{
  "analysis_result": "주어진 문제 데이터와 지식 기반을 분석한 결과, 다음과 같은 원인과 해결 방안을 도출할 수 있습니다...\n\n### 문제 원인\n로그에서 확인된 \"404 Not Found...\""
}
```

---

## 7. 트러블슈팅

프로젝트 개발 중 발생한 주요 문제와 해결 방법은 [트러블슈팅 가이드](docs/TROUBLESHOOTING.md)를 참고하세요.

주요 내용:
- 메트릭 입력 형식 변경
- Vector DB 구조 변경 (카테고리별 분리)
- 서비스 타입 결정 로직 변경
- 단일 메트릭 객체 처리
- 메뉴얼 전용 RAG 채팅 기능
- PDF 문서 항목별 분류
- Loki Error 로그 KB 추가

---

## 8. 프로젝트 구조

```
RAG_agent/
├── main.py                    # FastAPI 메인 애플리케이션
├── agent_graph.py             # LangGraph RAG 파이프라인
├── chat_llm.py                # 일반 채팅 체인
├── chat_manual.py             # 메뉴얼 전용 RAG 채팅 체인
├── db_agent/
│   ├── postgres_manager.py    # PostgreSQL 관리
│   └── vector_store_manager.py # Vector DB 관리
├── util/
│   ├── document_parser.py     # 문서 파싱 (PDF, DOCX, TXT)
│   ├── text_chunker.py        # 텍스트 청킹
│   └── embedding_client.py    # 임베딩 모델 초기화
├── setting/
│   ├── run_db_setup.py        # DB 초기 설정
│   ├── run_db_drop_table.py   # DB 테이블 삭제
│   ├── run_kb_update.py       # KB 문서 업데이트
│   ├── process_pdf_metrics.py # PDF 메트릭 문서 처리
│   └── update_manual_kb.py    # 메뉴얼 KB 업데이트
├── docs/
│   ├── api/                   # API 서버 가이드
│   ├── web/                   # Web 서버 가이드
│   ├── db/                    # DB 서버 가이드
│   ├── metrics/               # 메트릭 가이드
│   ├── logs/                  # 로그 가이드
│   ├── manual/                # 메뉴얼 문서
│   └── TROUBLESHOOTING.md     # 트러블슈팅 가이드
└── vector_stores/
    ├── chroma_db_api_server/
    ├── chroma_db_web_server/
    ├── chroma_db_db_server/
    ├── chroma_db_cpu/
    ├── chroma_db_memory/
    ├── chroma_db_disk_io/
    ├── chroma_db_network/
    ├── chroma_db_system_errors/
    └── chroma_db_manual/
```
