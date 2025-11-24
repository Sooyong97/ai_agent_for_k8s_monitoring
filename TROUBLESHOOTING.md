# 트러블슈팅 가이드

이 문서는 RAG Agent 프로젝트 개발 중 발생한 주요 문제와 해결 방법을 정리한 것입니다.

---

## 1. 메트릭 입력 형식 변경

### 문제
기존 메트릭 형식에서 새로운 Prometheus 메트릭 형식으로 변경 필요

### 기존 형식
```json
{
  "metric_name": "cpu_usage",
  "job": "node-exporter",
  "pod": "pod-name",
  "value": 95.23
}
```

### 새로운 형식
```json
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
```

### 해결 방법
- `main.py`: `MetricEntry` 모델을 새로운 형식에 맞게 수정
  - `MetricInfo` 클래스 추가
  - `value` 필드를 `List[Any]` 형식으로 변경
  - `anomaly_detected`, `severity`, `message`, `detection_timestamp` 필드 추가
- `agent_graph.py`: 메트릭 파싱 로직 수정
  - `metric.get("metric", {})`로 메트릭 정보 추출
  - `metric_info.get("job")` 또는 `metric_info.get("namespace")`로 식별자 찾기

### 지원 메트릭 타입
- **CPU**: `cpu_usage_percent`
- **Memory**: `memory_usage_percent`
- **Disk I/O**: `disk_read_iops`, `disk_write_iops`, `disk_read_bytes`, `disk_write_bytes`
- **Network**: `net_rx_bytes`, `net_tx_bytes`, `net_rx_errors`, `net_tx_errors`, `net_dropped`
- **시스템 에러 지표**: `context_switches`, `packet_drops`, `tcp_retransmits`

---

## 2. Vector DB 구조 변경 (카테고리별 분리)

### 문제
모든 메트릭이 하나의 Vector DB(`chroma_db_node_exporter`)에 저장되어 검색 정확도가 낮음

### 해결 방법
메트릭 카테고리별로 별도의 Vector DB 생성

### 변경 사항
- **이전**: 모든 메트릭 → `chroma_db_node_exporter`
- **이후**: 카테고리별 Vector DB
  - `chroma_db_cpu` - CPU 관련
  - `chroma_db_memory` - Memory 관련
  - `chroma_db_disk_io` - Disk I/O 관련
  - `chroma_db_network` - Network 관련
  - `chroma_db_system_errors` - System Errors 관련

### 구현
- `process_pdf_metrics.py`: 카테고리별로 Vector DB에 저장
- `agent_graph.py`: 메트릭 카테고리를 감지하여 해당 Vector DB 사용
- `category_to_db_name()` 함수로 카테고리 이름을 DB 이름으로 변환

---

## 3. 서비스 타입 결정 로직 변경

### 문제
메트릭 카테고리를 서비스 타입으로 직접 사용하고 싶음

### 해결 방법
메트릭 이름 → 카테고리 → 서비스 타입으로 직접 매핑

### 변경 사항
1. **RDBMS에 카테고리 매핑 추가**
   - `CPU` → `cpu`
   - `Memory` → `memory`
   - `Disk I/O` → `disk_io`
   - `Network` → `network`
   - `System Errors` → `system_errors`

2. **서비스 타입 결정 우선순위 변경**
   - 우선순위 1: 메트릭 이름 → 카테고리 → 카테고리를 `identifier_key`로 사용
   - 우선순위 2: job/namespace (카테고리를 찾지 못한 경우)

### 동작 흐름
```
memory_usage_percent 
  → Memory (카테고리)
  → identifier_key = "Memory"
  → RDBMS 조회: Memory → memory (service_type)
  → Vector DB: chroma_db_memory
```

---

## 4. 단일 메트릭 객체 처리

### 문제
백엔드에서 단일 메트릭 객체를 보내는데, API는 배열 형식을 기대함

### 기대 형식
```json
{
  "metrics": [{...}]
}
```

### 실제 전송 형식
```json
{
  "metric": {...},
  "metric_name": "cpu_usage_percent",
  ...
}
```

### 해결 방법
`main.py`의 `/analyze` 엔드포인트에서 단일 객체도 처리하도록 수정
- Request body를 직접 읽어서 파싱
- 단일 메트릭 객체 감지 시 자동으로 배열로 변환
- 단일 로그 객체도 처리 가능

---

## 5. identifier_key 우선순위 문제

### 문제
`job`이 먼저 감지되었지만, 이후 `namespace`가 덮어씌워짐

### 해결 방법
`elif`를 사용하여 `job`을 우선적으로 사용하도록 수정
```python
if metric_info.get("job"):
    identifier_key = metric_info["job"]
elif metric_info.get("namespace"):
    identifier_key = metric_info["namespace"]
```

---

## 6. 메뉴얼 전용 RAG 채팅 기능 추가

### 요구사항
메뉴얼에 대해서만 채팅할 수 있는 별도의 RAG/KB 대화방

### 구현
1. **`chat_manual.py` 생성**
   - 메뉴얼 전용 RAG 체인 구현
   - `chroma_db_manual` Vector DB 사용
   - 대화 히스토리 유지

2. **`/chatm` 엔드포인트 추가**
   - 메뉴얼 전용 채팅 엔드포인트
   - Vector DB에서 문서 검색 후 답변 생성

3. **`update_manual_kb.py` 생성**
   - `docs/manual` 폴더의 문서를 Vector DB에 저장
   - PDF, TXT, DOCX 형식 지원

### 사용 방법
```bash
# 메뉴얼 문서를 docs/manual에 추가 후
python setting/update_manual_kb.py
```

---

## 7. PDF 문서 항목별 분류 및 저장

### 요구사항
PDF 파일을 읽어서 메트릭 항목별로 분류하여 KB에 저장

### 구현
`process_pdf_metrics.py` 스크립트 생성
- PDF 텍스트 추출
- LLM을 사용하여 항목별 분류 (CPU, Memory, Disk I/O, Network, System Errors)
- 각 카테고리별로 Vector DB에 저장

### 특징
- 한 PDF에서 여러 카테고리 내용 분리 저장
- 중복 제거
- 문맥 유지를 위한 충분한 길이로 추출

---

## 8. Loki Error 로그 KB 추가

### 요구사항
Loki의 error 로그에 대한 예시 KB 생성

### 생성된 문서
`docs/logs/` 폴더에 5개 문서 추가:
1. `loki_error_guide.txt` - 일반적인 error 로그 대응
2. `loki_error_connection_timeout.txt` - 연결 타임아웃
3. `loki_error_out_of_memory.txt` - 메모리 부족
4. `loki_error_database_connection.txt` - DB 연결 오류
5. `loki_error_crashloopbackoff.txt` - CrashLoopBackOff

### 저장 위치
각 서비스 타입(`api_server`, `web_server`, `db_server`)의 Vector DB에 추가

---

## 9. Python 경로 문제

### 문제
`setting/` 폴더의 스크립트 실행 시 모듈을 찾을 수 없음

### 해결 방법
모든 스크립트에 프로젝트 루트 경로 추가
```python
import sys
from pathlib import Path

# 프로젝트 루트를 Python 경로에 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
```

### 수정된 파일
- `setting/run_db_setup.py`
- `setting/run_db_drop_table.py`
- `setting/process_pdf_metrics.py`
- `setting/update_manual_kb.py`
- `setting/run_kb_update.py`

---

## 10. Vector DB 중복 ID 오류

### 문제
같은 파일이 두 번 처리되어 중복 ID 오류 발생

### 해결 방법
`update_manual_kb.py`에서 중복 파일 제거
```python
seen_files = set()
for file in found_files:
    if file_str not in seen_files:
        seen_files.add(file_str)
        manual_files.append(file)
```

---

## 11. 메뉴얼 RAG 답변 개선

### 문제
메뉴얼 내용이 질문과 완전히 일치하지 않으면 활용하지 않음

### 해결 방법
프롬프트 수정하여 유사한 내용도 활용하도록 개선
- 메뉴얼 내용이 질문과 **어느 정도 비슷하거나 관련이 있다면** 반드시 활용
- 부분적으로 관련되거나 유사한 맥락이면 메뉴얼 내용을 참고하여 질문에 맞게 재구성

---

## 주요 파일 변경 이력

### 수정된 파일
1. `main.py`
   - `MetricEntry` 모델 수정 (새로운 메트릭 형식)
   - `/analyze` 엔드포인트에서 단일 객체 처리
   - `/chatm` 엔드포인트 추가

2. `agent_graph.py`
   - 메트릭 카테고리 매핑 추가
   - 카테고리를 서비스 타입으로 사용
   - 카테고리별 Vector DB 경로 결정
   - 디버깅 로그 추가

3. `db_agent/postgres_manager.py`
   - 카테고리 매핑 데이터 추가

4. `chat_manual.py` (신규)
   - 메뉴얼 전용 RAG 체인

5. `setting/process_pdf_metrics.py` (신규)
   - PDF 항목별 분류 및 저장

6. `setting/update_manual_kb.py` (신규)
   - 메뉴얼 KB 업데이트

### 생성된 문서
- `docs/metrics/` - 메트릭 가이드 문서
- `docs/logs/` - Loki error 로그 가이드 문서
- `docs/manual/` - 메뉴얼 문서

### Vector DB 구조
```
vector_stores/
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

---

## 실행 순서

### 초기 설정
```bash
# 1. DB 테이블 생성 및 데이터 삽입
python setting/run_db_setup.py

# 2. KB 문서 업데이트
python setting/run_kb_update.py

# 3. PDF 메트릭 문서 처리 (선택)
python setting/process_pdf_metrics.py

# 4. 메뉴얼 KB 업데이트 (선택)
python setting/update_manual_kb.py
```

### 서버 실행
```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

---

## API 엔드포인트

1. **POST `/analyze`** - 로그/메트릭 분석 및 백엔드 리포트
2. **POST `/chat`** - 컨텍스트 기반 대화
3. **POST `/chatm`** - 메뉴얼 전용 RAG 채팅

---

## 주의사항

1. **메트릭 형식**: 백엔드에서 단일 메트릭 객체를 보내도 처리되지만, 표준 형식(배열) 사용 권장
2. **Vector DB 경로**: 카테고리별 Vector DB는 자동으로 생성되지만, 메뉴얼 Vector DB는 수동으로 업데이트 필요
3. **DB 매핑**: 새로운 job/namespace나 카테고리를 추가하려면 `postgres_manager.py`의 `insert_sample_data()` 수정 후 `run_db_setup.py` 실행

---

## 향후 개선 사항

1. 메트릭 카테고리 자동 감지 개선 (더 많은 메트릭 타입 지원)
2. 로그 레벨별 KB 분리 (ERROR, WARNING, INFO 등)
3. 메뉴얼 문서 자동 업데이트 (파일 변경 감지)
4. 검색 결과 유사도 임계값 설정

