import fitz  # PyMuPDF
from docx import Document
import os

def parse_pdf(file_path):
    """PDF -> 텍스트 """
    try:
        doc = fitz.open(file_path)
        # 각 페이지의 텍스트를 하나의 문자열로 합침
        text = "".join(page.get_text() for page in doc)
        doc.close()
        return text
    except Exception as e:
        raise ValueError(f"PDF 파일 읽기 오류: {e}")

def parse_docx(file_path):
    """Word(.docx) -> 텍스트 """
    try:
        doc = Document(file_path)
        # 각 문단을 줄바꿈(\n)으로 연결하여 하나의 문자열로 합침
        text = "\n".join(para.text for para in doc.paragraphs)
        return text
    except Exception as e:
        raise ValueError(f"Word 파일 읽기 오류: {e}")

# TXT 파일 파싱 함수 추가
def parse_txt(file_path):
    """TXT 파일 파싱. 텍스트 반환."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            text = f.read()
        return text
    except Exception as e:
        raise ValueError(f"TXT 파일 읽기 오류: {e}")

def parse_document(file_path):
    """확장자에 파서를 호출하는 함수"""

    filename, extension = os.path.splitext(file_path)
    
    extension = extension.lower()

    if extension == ".pdf":
        return parse_pdf(file_path)
    elif extension == ".docx":
        return parse_docx(file_path)
    # TXT 확장자 처리 추가
    elif extension == ".txt":
        return parse_txt(file_path)
    else:
        raise ValueError(f"지원하지 않는 파일 형식입니다: {extension}")
