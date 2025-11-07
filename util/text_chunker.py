# util.chunker.py

from util.document_parser import parse_document

# 텍스트 분할
from langchain_text_splitters import RecursiveCharacterTextSplitter

def chunk_document(file_path):
    """
    텍스트 추출 후 Chunk의 리스트로 분할
    """
    # 1. 문서의 전체 텍스트를 추출
    full_text = parse_document(file_path)

    # 지원하지 않는 형식이거나 오류가 발생한 경우 처리
    if not isinstance(full_text, str) or full_text.startswith("지원하지 않는") or full_text.startswith("파일을 읽는 중"):
        print(f"'{file_path}' 파일 처리 중 문제 발생: {full_text}")
        return []

    # 2. Text Splitter 설정
    # RecursiveCharacterTextSplitter : 문단, 줄바꿈 등을 기준으로 텍스트 나눔
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,  # 각 청크의 최대 크기를 1000자로 설정
        chunk_overlap=100   # 청크 간 중복되는 글자 수를 100자로 설정 _ 문맥 유지에 도움
    )

    # 3. 전체 텍스트를 기준으로 청크들을 생성
    chunks = text_splitter.split_text(full_text)
    
    return chunks