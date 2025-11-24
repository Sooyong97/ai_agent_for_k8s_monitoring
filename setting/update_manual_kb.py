"""
메뉴얼 문서를 Vector DB에 추가/업데이트하는 스크립트
"""
import os
import sys
from pathlib import Path

# 프로젝트 루트를 Python 경로에 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from db_agent.vector_store_manager import update_separate_vector_store

def update_manual_documents():
    """메뉴얼 문서를 Vector DB에 추가/업데이트"""
    print("===== 메뉴얼 Vector DB 업데이트 시작 =====")
    
    # 메뉴얼 문서가 저장된 폴더 경로
    manual_docs_dir = Path("docs/manual")
    
    if not manual_docs_dir.exists():
        print(f"경고: {manual_docs_dir} 폴더가 존재하지 않습니다.")
        print("메뉴얼 문서를 저장할 폴더를 생성합니다...")
        manual_docs_dir.mkdir(parents=True, exist_ok=True)
        print(f"생성 완료: {manual_docs_dir}")
        print("이 폴더에 메뉴얼 문서(PDF, TXT, DOCX)를 추가한 후 다시 실행하세요.")
        return
    
    # 지원하는 파일 형식
    supported_extensions = [".pdf", ".txt", ".docx"]
    
    # 메뉴얼 문서 파일 찾기 (중복 제거)
    manual_files = []
    seen_files = set()
    for ext in supported_extensions:
        # 현재 디렉토리와 하위 디렉토리 모두 검색
        found_files = list(manual_docs_dir.rglob(f"*{ext}"))
        for file in found_files:
            file_str = str(file)
            if file_str not in seen_files:
                seen_files.add(file_str)
                manual_files.append(file)
    
    if not manual_files:
        print(f"경고: {manual_docs_dir} 폴더에 메뉴얼 문서가 없습니다.")
        print("지원 형식: PDF, TXT, DOCX")
        return
    
    print(f"발견된 메뉴얼 문서: {len(manual_files)}개")
    for file in manual_files:
        print(f"  - {file}")
    
    # Vector DB에 추가 (중복 제거된 파일 리스트)
    manual_files_str = [str(f) for f in manual_files]
    service_type = "manual"  # chroma_db_manual에 저장
    
    update_separate_vector_store(manual_files_str, service_type)
    
    print("\n===== 메뉴얼 Vector DB 업데이트 완료 =====")

if __name__ == "__main__":
    update_manual_documents()

