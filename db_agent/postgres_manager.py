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
    """PostgreSQL DB 연결. 반환: connection."""
    return psycopg2.connect(**DB_SETTINGS)

def create_service_table():
    """서비스 매핑 테이블 생성."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        # (수정) 'ip_address'를 'service_identifier'로 변경. K8s 레이블 저장.
        cur.execute("""
            CREATE TABLE IF NOT EXISTS service_map (
                service_identifier VARCHAR(255) PRIMARY KEY,
                service_type VARCHAR(100) NOT NULL,
                description TEXT
            );
        """)
        conn.commit()
        print("테이블 'service_map' 생성/확인 완료.")
    except Exception as e:
        print(f"테이블 생성 오류: {e}")
        conn.rollback()
    finally:
        cur.close()
        conn.close()

def insert_sample_data():
    """샘플 식별자-타입 매핑 데이터 삽입."""
    conn = get_db_connection()
    cur = conn.cursor()
    
    # (수정) K8s 환경에 맞는 식별자(레이블)로 샘플 데이터 변경.
    # 'job' 또는 'namespace'를 키로 사용
    sample_mappings = [
        ('api-server', 'api_server', 'API 서버 (Job/Pod label)'),
        ('web-server', 'web_server', 'Web/Nginx 서버 (Job/Pod label)'),
        ('postgres-db', 'db_server', 'PostgreSQL DB (Job/Pod label)'),
        ('node-exporter', 'node_exporter', 'Prometheus node exporter (Job)'),
        ('monitoring', 'node_exporter', 'Monitoring namespace (Prometheus metrics)'),
        ('kube-system', 'kube_system', 'K8s system namespace (Namespace)'),
        # 메트릭 카테고리 매핑 추가
        ('CPU', 'cpu', 'CPU 메트릭 카테고리'),
        ('Memory', 'memory', 'Memory 메트릭 카테고리'),
        ('Disk I/O', 'disk_io', 'Disk I/O 메트릭 카테고리'),
        ('Network', 'network', 'Network 메트릭 카테고리'),
        ('System Errors', 'system_errors', 'System Errors 메트릭 카테고리')
    ]
    
    # (수정) 'service_identifier' 컬럼에 삽입.
    query = """
        INSERT INTO service_map (service_identifier, service_type, description) 
        VALUES (%s, %s, %s)
        ON CONFLICT (service_identifier) DO NOTHING;
    """
    try:
        cur.executemany(query, sample_mappings)
        conn.commit()
        print(f"샘플 데이터 {len(sample_mappings)}건 삽입/무시 완료.")
    except Exception as e:
        print(f"샘플 데이터 삽입 오류: {e}")
        conn.rollback()
    finally:
        cur.close()
        conn.close()

def get_service_type(identifier_key):
    """식별자(Key)를 받아 매핑된 service_type 반환."""
    conn = get_db_connection()
    cur = conn.cursor()
    
    # (수정) 'service_identifier' 컬럼에서 조회.
    query = "SELECT service_type FROM service_map WHERE service_identifier = %s;"
    
    try:
        cur.execute(query, (identifier_key,))
        result = cur.fetchone()
        
        if result:
            return result[0]
        else:
            return None # 매핑된 식별자 없음.
            
    except Exception as e:
        print(f"식별자 조회 오류: {e}")
        return None
    finally:
        cur.close()
        conn.close()

def drop_service_table():
    """'service_map' 테이블을 삭제합니다."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("DROP TABLE IF EXISTS service_map;")
        conn.commit()
        print("테이블 'service_map' 삭제 완료.")
    except Exception as e:
        print(f"테이블 삭제 오류: {e}")
        conn.rollback()
    finally:
        cur.close()
        conn.close()