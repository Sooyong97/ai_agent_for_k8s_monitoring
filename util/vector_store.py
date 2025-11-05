import os

from util.chunker import chunk_document
from util.embedder_api import initialize_embedding_model

from langchain_chroma import Chroma
from langchain_core.documents import Document

def create_vector_store(files_to_process, db_directory):
    """
    파일 경로 리스트를 받아,
    DB가 없으면 생성 있으면 기존 DB 업데이트
    """
    
    # 1. OpenAI 임베딩 모델 초기화
    print("임베딩 모델을 초기화 중")
    embedding_model = initialize_embedding_model()
    print("-> 모델 초기화 완료")

    # 2. 처리할 파일들에서 텍스트 청크를 추출합니다.
    all_new_chunks = []
    chunk_metadata = [] # 각 청크가 어느 파일에서 왔는지 출처를 기록
    
    for file_path in files_to_process:
        if not os.path.exists(file_path):
            print(f"Error '{file_path}' 파일을 찾을 수 없습니다. Skip")
            continue
            
        print(f"'{file_path}' 파일 처리 중")
        chunks = chunk_document(file_path)
        
        for chunk in chunks:
            all_new_chunks.append(chunk)
            # metadata를 추가하여 나중에 출처를 알 수 있게 함
            chunk_metadata.append({"source": file_path})
            
        print(f"-> {len(chunks)}개의 청크 추출 완료.")

    if not all_new_chunks:
        print("Error: 새로 추가할 텍스트 청크가 없습니다. 작업을 종료합니다.")
        return

    # 3. 텍스트 청크를 'Document' 객체로 변환 (메타데이터 포함)
    new_documents = []
    for i, chunk in enumerate(all_new_chunks):
        new_documents.append(
            Document(page_content=chunk, metadata=chunk_metadata[i])
        )

    # 4. DB 폴더 존재 여부 확인
    if os.path.exists(db_directory):
        # 4a. DB가 존재하면 기존 DB 로드
        print(f"\n기존 DB '{db_directory}'를 로드")
        db = Chroma(
            persist_directory=db_directory,
            embedding_function=embedding_model
        )
        
        # 5a. 로드된 DB에 새 문서들을 추가
        # 동일한 파일을 다시 처리하면 중복 데이터가 저장될 수 있음
        print(f"총 {len(new_documents)}개의 새 청크를 기존 DB에 추가합니다.")
        db.add_documents(new_documents)
        print(f"기존 Vector DB가 업데이트 되었습니다")

    else:
        # 4b. DB가 존재하지 않으면, 새로 생성합니다.
        print(f"\n새 DB '{db_directory}'를 생성합니다.")
        db = Chroma.from_documents(
            documents=new_documents,
            embedding=embedding_model,
            persist_directory=db_directory
        )
        print(f"Vector DB가 '{db_directory}' 폴더에 저장되었습니다")