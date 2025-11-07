# db_agent/db_manager.py

import os
from dotenv import load_dotenv
import psycopg2
from psycopg2 import sql

load_dotenv()

DB_SETTINGS = {
    "dbname": os.getenv("DB_NAME"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "host": os.getenv("DB_HOST", "localhost"),
    "port": os.getenv("DB_PORT", "5432")
}
# ----------------------------------------------------

def get_db_connection():
    """PostgreSQL DB 연결 객체를 반환합니다."""
    return psycopg2.connect(**DB_SETTINGS)

def create_service_table():
    """IP와 서비스 타입을 매핑하는 테이블을 생성합니다."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS service_map (
                ip_address VARCHAR(45) PRIMARY KEY,
                service_type VARCHAR(100) NOT NULL,
                description TEXT
            );
        """)
        conn.commit()
        print("테이블 'service_map'이(가) 성공적으로 생성되었거나 이미 존재합니다.")
    except Exception as e:
        print(f"테이블 생성 중 오류 발생: {e}")
        conn.rollback()
    finally:
        cur.close()
        conn.close()

def insert_sample_data():
    """샘플 IP-서비스 매핑 데이터를 삽입합니다."""
    conn = get_db_connection()
    cur = conn.cursor()
    
    # ON CONFLICT (ip_address) DO NOTHING: 
    # 이미 존재하는 IP(Primary Key)를 추가하려 하면 무시합니다.
    sample_mappings = [
        ('192.168.1.10', 'web_server', 'Nginx 프론트엔드 서버'),
        ('192.168.1.20', 'api_server', 'Spring Boot 백엔드 API 서버'),
        ('10.0.0.50', 'db_server', '운영 PostgreSQL DB 서버'),
        ('127.0.0.1', 'local_dev', '로컬 개발 환경')
    ]
    
    query = """
        INSERT INTO service_map (ip_address, service_type, description) 
        VALUES (%s, %s, %s)
        ON CONFLICT (ip_address) DO NOTHING;
    """
    try:
        cur.executemany(query, sample_mappings)
        conn.commit()
        print(f"샘플 데이터 {len(sample_mappings)}건이 성공적으로 삽입/무시되었습니다.")
    except Exception as e:
        print(f"샘플 데이터 삽입 중 오류 발생: {e}")
        conn.rollback()
    finally:
        cur.close()
        conn.close()

def get_service_type(ip_address):
    """IP 주소를 받아 매핑된 service_type을 반환합니다."""
    conn = get_db_connection()
    cur = conn.cursor()
    
    query = "SELECT service_type FROM service_map WHERE ip_address = %s;"
    
    try:
        cur.execute(query, (ip_address,))
        result = cur.fetchone() # ( 'api_server', ) 또는 None
        
        if result:
            return result[0] # 'api_server'
        else:
            return None # 매핑된 IP가 없음
            
    except Exception as e:
        print(f"IP 조회 중 오류 발생: {e}")
        return None
    finally:
        cur.close()
        conn.close()
