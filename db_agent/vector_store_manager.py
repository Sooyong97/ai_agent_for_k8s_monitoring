# vector_store_manager.py

# To use pysqlite3 instead of the built-in sqlite3
__import__('pysqlite3')
import sys
sys.modules['sqlite3'] = sys.modules.pop('pysqlite3')
import os
import hashlib
from util.text_chunker import chunk_document
from util.embedding_client import initialize_embedding_model
from langchain_chroma import Chroma
from langchain_core.documents import Document

def update_separate_vector_store(files_to_process, service_type):
    """
    파일 리스트와 '서비스 타입'을 받아, 'chroma_db_[service_type]' 폴더에 벡터를 Upsert.
    """
    db_directory = f"vector_stores/chroma_db_{service_type}"
    print(f"\n--- Vector DB 업데이트. 타입: {service_type} ---")
    print(f"경로: {db_directory}")

    try:
        embedding_model = initialize_embedding_model()
    except Exception as e:
        print(f"오류: {e}")
        return

    all_new_documents = []
    all_new_ids = []
    
    for file_path in files_to_process:
        if not os.path.exists(file_path):
            print(f"경고: 파일 없음. 건너뜀. 경로: {file_path}")
            continue
            
        try:
            print(f"파일 처리. 경로: {file_path}")
            chunks = chunk_document(file_path)
            
            for i, chunk in enumerate(chunks):
                hash_object = hashlib.md5(f"{file_path}-{chunk}".encode('utf-8'))
                doc_id = hash_object.hexdigest()
                new_doc = Document(page_content=chunk, metadata={"source": file_path, "chunk_index": i})
                all_new_documents.append(new_doc)
                all_new_ids.append(doc_id)
            print(f"-> 청크 추출: {len(chunks)}개.")
        except Exception as e:
            print(f"파일 처리 오류: {e}")

    if not all_new_documents:
        print("경고: 추가할 청크 없음. 종료.")
        return

    try:
        if os.path.exists(db_directory):
            print(f"DB 로드. {len(all_new_documents)}개 청크 Upsert. 경로: {db_directory}")
            db = Chroma(persist_directory=db_directory, embedding_function=embedding_model)
            db.add_documents(documents=all_new_documents, ids=all_new_ids)
        else:
            print(f"DB 신규 생성. {len(all_new_documents)}개 청크 저장. 경로: {db_directory}")
            db = Chroma.from_documents(documents=all_new_documents, ids=all_new_ids, embedding=embedding_model, persist_directory=db_directory)
        print(f"성공: {service_type} DB 작업 완료.")
    except Exception as e:
        print(f"오류: {e}")
