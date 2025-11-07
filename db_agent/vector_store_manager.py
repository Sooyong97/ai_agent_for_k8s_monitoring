# vector_store_manager.py
import os
import hashlib
from util.text_chunker import chunk_document
from util.embedding_client import initialize_embedding_model
from langchain_chroma import Chroma
from langchain_core.documents import Document

def update_separate_vector_store(files_to_process, service_type):
    """
    파일 리스트와 '서비스 타입'을 받아, 'chroma_db_[service_type]' 폴더에 벡터를 Upsert
    """
    db_directory = f"vector_stores/chroma_db_{service_type}"
    print(f"\n--- '{service_type}' 타입 Vector DB 업데이트 시작 ---")
    print(f"대상 폴더: {db_directory}")

    try:
        embedding_model = initialize_embedding_model()
    except Exception as e:
        print(f"Error: {e}")
        return

    all_new_documents = []
    all_new_ids = []
    
    for file_path in files_to_process:
        if not os.path.exists(file_path):
            print(f"'{file_path}' 파일을 찾을 수 없습니다. 건너뜁니다.")
            continue
            
        try:
            print(f"'{file_path}' 파일 처리 중...")
            chunks = chunk_document(file_path)
            
            for i, chunk in enumerate(chunks):
                hash_object = hashlib.md5(f"{file_path}-{chunk}".encode('utf-8'))
                doc_id = hash_object.hexdigest()
                new_doc = Document(page_content=chunk, metadata={"source": file_path, "chunk_index": i})
                all_new_documents.append(new_doc)
                all_new_ids.append(doc_id)
            print(f"-> {len(chunks)}개의 청크 추출 완료.")
        except Exception as e:
            print(f"'{file_path}' 파일 처리 중 오류 발생: {e}")

    if not all_new_documents:
        print("새로 추가할 청크가 없습니다. 작업을 종료합니다.")
        return

    try:
        if os.path.exists(db_directory):
            print(f"기존 DB '{db_directory}'를 로드하여 {len(all_new_documents)}개 청크 Upsert")
            db = Chroma(persist_directory=db_directory, embedding_function=embedding_model)
            db.add_documents(documents=all_new_documents, ids=all_new_ids)
        else:
            print(f"새 DB '{db_directory}'에 {len(all_new_documents)}개 청크 저장")
            db = Chroma.from_documents(documents=all_new_documents, ids=all_new_ids, embedding=embedding_model, persist_directory=db_directory)
        print(f"'{service_type}' Vector DB 작업 완료")
    except Exception as e:
        print(f"Error: {e}")