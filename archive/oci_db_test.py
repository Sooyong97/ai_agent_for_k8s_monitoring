import os
from dotenv import load_dotenv
from sshtunnel import SSHTunnelForwarder
import psycopg2
from psycopg2 import sql
from psycopg2.extensions import cursor as PgCursor
from tabulate import tabulate

load_dotenv()

DB_SETTINGS = {
    "dbname": os.getenv("OCI_DBNAME"),
    "user": os.getenv("OCI_USER"),
    "password": os.getenv("OCI_PASSWORD")
}

BASTION_HOST = os.getenv("BASTION_HOST")
BASTION_USER = os.getenv("BASTION_USER", "opc")
BASTION_KEY = os.path.expanduser(os.getenv("BASTION_KEY"))
DB_HOST = os.getenv("DB_HOST2")
DB_PORT = int(os.getenv("DB_PORT2", 5432))

def execute_meta_command(line: str, cur: PgCursor) -> bool:
    """
    psql 스타일 메타 명령어를 처리합니다.
    명령어를 처리했으면 True, 아니면 False를 반환합니다.
    """
    cmd = line.strip()
    
    if cmd == "\\d" or cmd.startswith("\\d "):
        try:
            parts = cmd.split()
            if len(parts) < 2:
                print("❌ Error: \\d requires a table name. (e.g. \\d my_table)")
                return True 

            table_name = parts[1]
            schema_name = None
            
            if '.' in table_name:
                schema_name, table_name = table_name.split('.', 1)

            query = """
                SELECT column_name, data_type, is_nullable, column_default
                FROM information_schema.columns
                WHERE table_name = %s
            """
            params = [table_name]
            
            if schema_name:
                query += " AND table_schema = %s"
                params.append(schema_name)
            
            query += " ORDER BY ordinal_position;"
            
            cur.execute(query, tuple(params))
            rows = cur.fetchall()
            if not rows:
                print(f"❌ Error: table '{table_name}' does not exist.")
                return True
                
            headers = ["column_name", "data_type", "is_nullable", "column_default"]
            print(tabulate(rows, headers=headers, tablefmt="psql"))
            
        except Exception as e:
            print(f"❌ Error executing \\d: {e}")
        return True 
    
    elif cmd == "\\dt":
        try:
            cur.execute("""
                SELECT table_schema, table_name
                FROM information_schema.tables
                WHERE table_type='BASE TABLE' AND table_schema NOT IN ('pg_catalog','information_schema')
                ORDER BY table_schema, table_name;
            """)
            rows = cur.fetchall()
            headers = ["table_schema", "table_name"]
            print(tabulate(rows, headers=headers, tablefmt="psql"))

        except Exception as e:
            print(f"❌ Error executing \\dt: {e}")
        return True 

    return False

def main():
    print("🔗 Setting up SSH tunnel to Bastion...")
    try:
        with SSHTunnelForwarder(
            (BASTION_HOST, 22),
            ssh_username=BASTION_USER,
            ssh_pkey=BASTION_KEY,
            remote_bind_address=(DB_HOST, DB_PORT)
        ) as tunnel:

            print(f"✅ SSH tunnel established! Local port: {tunnel.local_bind_port}")
            
            conn_params = {
                "host": "127.0.0.1",
                "port": tunnel.local_bind_port,
                **DB_SETTINGS
            }
            
            with psycopg2.connect(**conn_params) as conn:
                print("✅ Database connected! Type SQL commands (type 'exit', 'quit', or '\\q' to leave).")
                print("   Use psql-style commands: \\dt, \\d table_name")

                with conn.cursor() as cur:
                    buffer = "" 

                    while True:
                        try:
                            prompt = "postgres=> " if not buffer else "postgres-> "
                            line = input(prompt)
                            line_stripped = line.strip()

                            if not line_stripped:
                                continue

                            if line_stripped.lower() in ('exit', 'quit', '\\q'):
                                print("Bye!")
                                break

                            if line_stripped.startswith("\\"):
                                if execute_meta_command(line_stripped, cur):
                                    continue 
                                else:
                                    print(f"❌ Error: Unknown meta-command: {line_stripped}")
                                    print("   (Buffer cleared.)")
                                    buffer = "" 
                                    continue 

                            buffer += line + " "
                            
                            if buffer.strip().endswith(";"):
                                sql_cmd = buffer.strip()
                                buffer = "" 

                                cur.execute(sql.SQL(sql_cmd))
                                
                                if cur.description:
                                    headers = [desc[0] for desc in cur.description]
                                    rows = cur.fetchall()
                                    print(tabulate(rows, headers=headers, tablefmt="psql"))
                                else:
                                    print(f"✅ {cur.rowcount} rows affected.")

                        except (KeyboardInterrupt, EOFError):
                            print("\nBye!")
                            break
                        except Exception as e:
                            print(f"❌ SQL Error: {e}")
                            
                            # --- 💡 여기가 수정된 부분입니다! ---
                            print("   (Transaction rolling back...)")
                            # 실제 롤백을 호출하여 DB 세션의 'aborted' 상태를 리셋
                            conn.rollback() 
                            # ---------------------------------
                            
                            buffer = "" 

    except Exception as e:
        print(f"❌ Fatal Error (Connection/Tunnel failed): {e}")

if __name__ == "__main__":
    main()