from util.vector_store import create_vector_store
import os

if __name__ == "__main__":
    
    DB_SAVE_PATH = "chroma_db"

    # --- 테스트를 위해 먼저 기존 DB 폴더를 삭제하고 시작 ---
    if os.path.exists(DB_SAVE_PATH):
        print("===== 테스트 환경 초기화: 기존 DB를 삭제 =====")
        import shutil
        shutil.rmtree(DB_SAVE_PATH)
    
    print("\n" + "="*30 + "\n")

    # --- 1차 테스트: DB 최초 생성 ---
    print("pdf 파일로 DB를 '생성'합니다.")
    files_batch_1 = ["data/HTTP-Status-Codes-Cheat-Sheet.pdf"]
    create_vector_store(files_batch_1, DB_SAVE_PATH)
    
    print(f"\n-> '{DB_SAVE_PATH}' 폴더가 생성되었습니다.")
    
    print("\n" + "="*30 + "\n")
    
    # --- 2차 테스트: DB 업데이트 ---
    print("docx 파일을 기존 DB에 '업데이트(추가)'합니다.")
    files_batch_2 = ["data/Metric queries.docx"] 
    create_vector_store(files_batch_2, DB_SAVE_PATH) 

    print("\n===== 모든 테스트 작업 완료 =====")