import sys
from pathlib import Path

# 프로젝트 루트를 Python 경로에 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from db_agent.vector_store_manager import update_separate_vector_store
import os # 샘플 파일 생성용.

def create_sample_files():
    """K8s 장애 대응 샘플 문서 생성 (영문)."""
    os.makedirs("docs/api", exist_ok=True)
    os.makedirs("docs/web", exist_ok=True)
    os.makedirs("docs/db", exist_ok=True)
    os.makedirs("docs/metrics", exist_ok=True)
    
    # API 서버 예시 1 (404)
    with open("docs/api/api_guide_404.txt", "w") as f:
        f.write("Symptom: 404 Not Found error in 'api-server' job logs, often with 'Endpoint ... does not exist'.\n"
                "Cause: This indicates the K8s Ingress or Service is routing traffic correctly, but the application inside the pod does not have a route defined for that specific URL path.\n"
                "Solution: Check the application's internal routing (e.g., Spring Boot @GetMapping, Express app.get()). Also, verify K8s Ingress path and Service port configuration.")
        
    # API 서버 예시 2 (503)
    with open("docs/api/api_guide_503.txt", "w") as f:
        f.write("Symptom: 503 Service Unavailable for 'api-server'. This often means K8s readiness probe is failing, and the pod is 'Not Ready'.\n"
                "Cause: The pod might be in a CrashLoopBackOff state, or the application failed to start correctly.\n"
                "Solution: Use `kubectl describe pod <pod_name>` to check events. Use `kubectl logs <pod_name>` to see application startup errors.")

    # Web 서버 예시 1 (500)
    with open("docs/web/web_guide_500.txt", "w") as f:
        f.write("Symptom: 'web-server' job logs show 500 Internal Server Error.\n"
                "Cause: This is almost always an application-level code bug or unhandled exception within the web server's logic.\n"
                "Solution: Check the application-specific logs (e.g., /var/log/app.log inside the pod) for stack traces or detailed error messages.")

    # Web 서버 예시 2 (502)
    with open("docs/web/web_guide_502.txt", "w") as f:
        f.write("Symptom: 'web-server' (e.g., Nginx) returns 502 Bad Gateway.\n"
                "Cause: The web server (acting as a proxy) cannot connect to its upstream service, which is often the 'api-server'.\n"
                "Solution: Check if the 'api-server' pods are running and healthy. Verify the K8s Service name ('api-service') in the Nginx config is correct and its Endpoints are populated (`kubectl get endpoints api-service`).")

    # DB 서버 예시 1 (Connection Error)
    with open("docs/db/db_guide_connection.txt", "w") as f:
        f.write("Symptom: Database connection errors (Connection Timeout, Auth failed) from 'db_server' type pods (e.g., 'postgres-db' job).\n"
                "Cause: 1. K8s NetworkPolicy is blocking traffic. 2. DB pod is down or restarting (CrashLoopBackOff). 3. DB address or credentials in ConfigMap/Secret are incorrect.\n"
                "Solution: Check NetworkPolicy. Check pod logs. Verify K8s secret values.")

    # 메트릭 가이드 문서들은 이미 생성되어 있으므로 여기서는 생성하지 않음
    # (운영 환경에서는 이 함수를 주석 처리하고 직접 파일을 관리)

    print("정보: 영문 샘플 파일 생성 완료.")

def add_new_documents():
    """Vector DB 지식 추가/업데이트."""
    print("===== Vector DB 업데이트 시작 =====")
    
    # (운영 시 주석 처리)
    create_sample_files()

    # --- 추가할 문서/타입 정의 ---
    api_docs_to_add = [
        "docs/api/api_guide_404.txt",
        "docs/api/api_guide_503.txt"
    ]
    api_service_type = "api_server"
    if api_docs_to_add:
        update_separate_vector_store(api_docs_to_add, api_service_type)

    web_docs_to_add = [
        "docs/web/web_guide_500.txt",
        "docs/web/web_guide_502.txt"
    ]
    web_service_type = "web_server"
    if web_docs_to_add:
        update_separate_vector_store(web_docs_to_add, web_service_type)

    db_docs_to_add = [
        "docs/db/db_guide_connection.txt"
    ]
    db_service_type = "db_server" 
    if db_docs_to_add:
        update_separate_vector_store(db_docs_to_add, db_service_type)

    # 메트릭 문서 추가 (node-exporter job에 해당하는 서비스 타입)
    metrics_docs_to_add = [
        "docs/metrics/metric_guide_cpu_usage.txt",
        "docs/metrics/metric_guide_memory_usage.txt",
        "docs/metrics/metric_guide_disk_io.txt",
        "docs/metrics/metric_guide_network.txt",
        "docs/metrics/metric_guide_system_errors.txt"
    ]
    metrics_service_type = "node_exporter"  # node-exporter job의 서비스 타입 (postgres_manager.py의 샘플 데이터 참고)
    if metrics_docs_to_add:
        update_separate_vector_store(metrics_docs_to_add, metrics_service_type)

    # Loki error 로그 문서 추가 (각 서비스 타입에 공통으로 추가)
    error_log_docs = [
        "docs/logs/loki_error_guide.txt",
        "docs/logs/loki_error_connection_timeout.txt",
        "docs/logs/loki_error_out_of_memory.txt",
        "docs/logs/loki_error_database_connection.txt",
        "docs/logs/loki_error_crashloopbackoff.txt"
    ]
    
    # 각 서비스 타입의 Vector DB에 error 로그 문서 추가
    service_types_with_logs = ["api_server", "web_server", "db_server"]
    for service_type in service_types_with_logs:
        if error_log_docs:
            print(f"\n--- {service_type}에 error 로그 문서 추가 ---")
            update_separate_vector_store(error_log_docs, service_type)

    print("\n===== Vector DB 업데이트 완료 =====")

if __name__ == "__main__":
    add_new_documents()