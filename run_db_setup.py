# setup_database.py
import db_agent.postgres_manager as postgres_manager
import sys

def initialize_postgresql():
    """PostgreSQL DB에 'service_map' 테이블을 생성하고 초기 데이터를 삽입"""

    try:
        postgres_manager.create_service_table()
        postgres_manager.insert_sample_data()
        print("\nPostgreSQL DB 테이블 생성 및 초기 데이터 삽입 완료")

    except Exception as e:
        print(f"DB 설정 중 오류가 발생: {e}")
        sys.exit(1)

if __name__ == "__main__":
    initialize_postgresql()