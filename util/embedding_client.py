import os
from dotenv import load_dotenv

from langchain_openai import OpenAIEmbeddings

def initialize_embedding_model():
    """
    OpenAI 임베딩 모델 초기화, 환경 변수에서 API 키를 로드
    """
    # .env 파일에 저장된 환경 변수
    load_dotenv()
    
    # OPENAI_API_KEY 설정 확인
    if not os.getenv("OPENAI_API_KEY"):
        raise ValueError("OPENAI_API_KEY가 설정되지 않았습니다. .env 파일을 확인해주세요.")

    # text-embedding-3-small 모델 사용
    model = OpenAIEmbeddings(model="text-embedding-3-small")
    return model

def embed_chunks(chunks, embedding_model):
    """
    텍스트 청크 리스트와 초기화된 임베딩 모델로 각 청크를 벡터로 변환한 리스트를 반환
    """
    embeddings = embedding_model.embed_documents(chunks)
    return embeddings