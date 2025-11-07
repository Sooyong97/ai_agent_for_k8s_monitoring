# util/parser.py

import fitz  # PyMuPDF
from docx import Document
import os

def parse_pdf(file_path):
    """PDF -> 텍스트 """
    try:
        doc = fitz.open(file_path)
        # 각 페이지의 텍스트를 하나의 문자열로 합칩니다.
        text = "".join(page.get_text() for page in doc)
        doc.close()
        return text
    except Exception as e:
        return f"PDF 파일을 읽는 중 오류가 발생했습니다: {e}"

def parse_docx(file_path):
    """Word(.docx) -> 텍스트 """
    try:
        doc = Document(file_path)
        # 각 문단을 줄바꿈(\n)으로 연결하여 하나의 문자열로 합칩니다.
        text = "\n".join(para.text for para in doc.paragraphs)
        return text
    except Exception as e:
        return f"Word 파일을 읽는 중 오류가 '발생했습니다: {e}"

def parse_document(file_path):
    """확장자에 파서를 호출하는 함수"""

    filename, extension = os.path.splitext(file_path)
    
    extension = extension.lower()

    if extension == ".pdf":
        print(f"-> PDF 파서를 사용합니다.")
        return parse_pdf(file_path)
    elif extension == ".docx":
        print(f"-> Word 파서를 사용합니다.")
        return parse_docx(file_path)
    else:
        return f"지원하지 않는 파일 형식입니다: {extension}"
