import sys
from pathlib import Path

# 프로젝트 루트를 Python 경로에 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from db_agent import postgres_manager

def initialize_postgresql():
    """
    K8s 환경에 맞게 수정된 PostgreSQL DB 테이블을 생성하고,
    샘플 식별자(K8s 레이블) 데이터를 삽입합니다. (1회성 실행)
    """
    print("--- K8s용 PostgreSQL DB 초기 설정을 시작합니다 ---")
    
    try:
        # 1. 'service_identifier' 컬럼을 가진 테이블 생성
        print("[1/2] 'service_map' 테이블 생성 시도...")
        postgres_manager.create_service_table()
        
        # 2. K8s 레이블 기준의 샘플 데이터 삽입
        print("[2/2] K8s용 샘플 식별자 데이터 삽입 시도...")
        postgres_manager.insert_sample_data()
        
        print("\n[성공] PostgreSQL DB 테이블 생성 및 초기 데이터 삽입이 완료되었습니다.")

    except Exception as e:
        print(f"\n[오류] DB 설정 중 오류가 발생했습니다: {e}")
        print("DB 연결 정보(.env)가 올바른지, PostgreSQL 서버가 실행 중인지 확인해주세요.")
        sys.exit(1) # 오류 발생 시 스크립트 종료

if __name__ == "__main__":
    initialize_postgresql()