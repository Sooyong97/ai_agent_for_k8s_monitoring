#!/bin/bash

# CPU 문제 테스트용 curl 명령어
# AI Agent 서버의 /analyze 엔드포인트로 CPU 이상탐지 메트릭 전송

curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "metric": {
      "instance": "10.0.2.131:9100",
      "job": "node-exporter",
      "namespace": "monitoring",
      "container": "node-exporter",
      "endpoint": "metrics",
      "pod": "node-exporter-abc123",
      "service": "node-exporter"
    },
    "value": [1763940574.735, "92.45"],
    "node": "10.0.2.131",
    "instance": "10.0.2.131:9100",
    "metric_name": "cpu_usage_percent",
    "anomaly_detected": true,
    "severity": "CRITICAL",
    "message": "CPU usage is critical: 92.45%",
    "detection_timestamp": 1763940574,
    "data_type": "metric"
  }'

echo ""
echo "CPU CRITICAL 알림 전송 완료"
