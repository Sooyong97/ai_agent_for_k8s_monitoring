import sys
from pathlib import Path

# 프로젝트 루트를 Python 경로에 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from db_agent import postgres_manager

def drop_table():
    """
    PostgreSQL DB의 'service_map' 테이블을 삭제합니다. (데이터 영구 삭제)
    """
    print("--- PostgreSQL 'service_map' 테이블 삭제 ---")
    print("경고: 이 작업은 테이블과 모든 데이터를 영구적으로 삭제합니다.")
    
    # 3초 대기. (실수 방지)
    import time
    time.sleep(3)
    
    try:
        print("테이블 삭제 실행...")
        postgres_manager.drop_service_table()
        print("\n'service_map' 테이블이 삭제되었습니다.")
        
    except Exception as e:
        print(f"\n테이블 삭제 중 오류 발생: {e}")
        sys.exit(1)

if __name__ == "__main__":
    drop_table()
