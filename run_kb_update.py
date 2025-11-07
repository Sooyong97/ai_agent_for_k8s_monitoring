# run_kb_update.py
from db_agent.vector_store_manager import update_separate_vector_store
import os # 테스트용 샘플 파일 생성을 위해

def create_sample_files():
    """테스트용 샘플 문서를 생성합니다."""
    os.makedirs("docs/api", exist_ok=True)
    os.makedirs("docs/web", exist_ok=True)
    
    with open("docs/api/api_guide.txt", "w") as f:
        f.write("API 서버 404 Not Found 에러는 요청한 리소스가 없을 때 발생합니다. 엔드포인트 URL을 확인하세요.")
        
    with open("docs/web/web_guide.txt", "w") as f:
        f.write("Web 서버 500 Internal Server Error는 서버 내부 로직 문제입니다. 애플리케이션 로그를 확인하세요.")
    print("[정보] 테스트용 샘플 파일 2개 생성 완료.")

def add_new_documents():
    """새로운 지식 문서를 Vector DB에 추가(업데이트)합니다."""
    print("===== Vector DB 지식베이스 업데이트를 시작합니다 =====")
    
    # (실제 운영 시 create_sample_files()는 주석 처리)
    create_sample_files()

    # --- 여기에 새로 추가할 문서와 타입을 정의합니다 ---
    api_docs_to_add = [
        "docs/api/api_guide.txt" # (실제로는 PDF, DOCX 파일 경로)
    ]
    api_service_type = "api_server"
    if api_docs_to_add:
        update_separate_vector_store(api_docs_to_add, api_service_type)

    web_docs_to_add = [
        "docs/web/web_guide.txt" # (실제로는 PDF, DOCX 파일 경로)
    ]
    web_service_type = "web_server"
    if web_docs_to_add:
        update_separate_vector_store(web_docs_to_add, web_service_type)

    print("\n===== 모든 Vector DB 업데이트 작업이 완료되었습니다 =====")

if __name__ == "__main__":
    add_new_documents()