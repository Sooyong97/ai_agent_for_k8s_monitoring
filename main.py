from db_agent.db_manager import create_service_table
from db_agent.db_manager import insert_sample_data
from db_agent.db_manager import get_service_type


if __name__ == "__main__":
    print("===== RDBMS 테이블 초기화 및 테스트 시작 =====")
    
    # 1. 테이블 생성
    create_service_table()
    
    # 2. 샘플 데이터 삽입
    insert_sample_data()
    
    # 3. 데이터 조회 테스트
    test_ip = '192.168.1.20'
    service = get_service_type(test_ip)
    print(f"\n[조회 테스트] IP: {test_ip} -> Service Type: {service}")
    
    test_ip_fail = '1.1.1.1'
    service_fail = get_service_type(test_ip_fail)
    print(f"[조회 테스트] IP: {test_ip_fail} -> Service Type: {service_fail}")
    
    print("\n===== RDBMS 테스트 완료 =====")