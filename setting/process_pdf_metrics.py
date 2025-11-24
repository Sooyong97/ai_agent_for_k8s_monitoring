"""
PDF 파일을 읽어서 메트릭 항목별로 분류하여 KB에 저장하는 스크립트
"""
import os
import sys
import json
import asyncio
from pathlib import Path
from typing import Dict, List

# 프로젝트 루트를 Python 경로에 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv

from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_text_splitters import RecursiveCharacterTextSplitter

from util.document_parser import parse_pdf
from util.embedding_client import initialize_embedding_model
from langchain_chroma import Chroma
from langchain_core.documents import Document
import hashlib

load_dotenv()

# LLM 설정
llm = ChatOpenAI(model="gpt-4o-mini", temperature=0.2)
output_parser = StrOutputParser()

# 메트릭 항목 정의
METRIC_CATEGORIES = {
    "CPU": {
        "keywords": ["cpu_usage_percent", "CPU usage", "CPU utilization", "CPU percent", "cpu 사용률", "CPU 사용량"],
        "description": "CPU 사용률 관련 메트릭 및 문제 해결 가이드"
    },
    "Memory": {
        "keywords": ["memory_usage_percent", "memory usage", "memory utilization", "memory percent", "메모리 사용률", "메모리 사용량"],
        "description": "메모리 사용률 관련 메트릭 및 문제 해결 가이드"
    },
    "Disk I/O": {
        "keywords": ["disk_read_iops", "disk_write_iops", "disk_read_bytes", "disk_write_bytes", 
                    "disk I/O", "disk read", "disk write", "디스크 I/O", "디스크 읽기", "디스크 쓰기"],
        "description": "디스크 I/O 관련 메트릭 및 문제 해결 가이드"
    },
    "Network": {
        "keywords": ["net_rx_bytes", "net_tx_bytes", "net_rx_errors", "net_tx_errors", "net_dropped",
                    "network", "network traffic", "network errors", "네트워크", "네트워크 트래픽", "네트워크 에러"],
        "description": "네트워크 관련 메트릭 및 문제 해결 가이드"
    },
    "System Errors": {
        "keywords": ["context_switches", "packet_drops", "tcp_retransmits",
                    "system errors", "context switch", "packet drop", "TCP retransmit",
                    "시스템 에러", "컨텍스트 스위치", "패킷 드롭"],
        "description": "시스템 에러 지표 관련 메트릭 및 문제 해결 가이드"
    }
}

SERVICE_TYPE = "node_exporter"  # 모든 메트릭은 node_exporter 서비스 타입으로 저장

async def classify_and_extract_content(pdf_text: str, pdf_filename: str) -> Dict[str, List[str]]:
    """
    PDF 텍스트를 LLM을 사용하여 항목별로 분류하고 관련 내용만 추출
    """
    prompt_template = """
당신은 쿠버네티스 모니터링 메트릭 전문가입니다.
주어진 PDF 문서 내용을 다음 5개 카테고리로 분류하고, 각 카테고리와 관련된 내용만 추출해주세요.

카테고리:
1. CPU: CPU 사용률(cpu_usage_percent) 관련 내용
2. Memory: 메모리 사용률(memory_usage_percent) 관련 내용
3. Disk I/O: 디스크 I/O(disk_read_iops, disk_write_iops, disk_read_bytes, disk_write_bytes) 관련 내용
4. Network: 네트워크(net_rx_bytes, net_tx_bytes, net_rx_errors, net_tx_errors, net_dropped) 관련 내용
5. System Errors: 시스템 에러 지표(context_switches, packet_drops, tcp_retransmits) 관련 내용

[PDF 문서 내용]
{pdf_text}

다음 JSON 형식으로 응답해주세요. 각 카테고리와 관련된 내용이 있으면 해당 카테고리의 배열에 포함시키고, 없으면 빈 배열로 두세요.
각 내용은 문맥을 유지할 수 있도록 충분한 길이로 추출해주세요 (최소 200자 이상).

{{
    "CPU": ["관련 내용 1", "관련 내용 2", ...],
    "Memory": ["관련 내용 1", "관련 내용 2", ...],
    "Disk I/O": ["관련 내용 1", "관련 내용 2", ...],
    "Network": ["관련 내용 1", "관련 내용 2", ...],
    "System Errors": ["관련 내용 1", "관련 내용 2", ...]
}}

중요: JSON 형식만 반환하고, 다른 설명은 포함하지 마세요.
"""
    
    prompt = ChatPromptTemplate.from_template(prompt_template)
    chain = prompt | llm | output_parser
    
    try:
        # PDF 텍스트가 너무 길면 청크로 나눠서 처리
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=8000,  # LLM 입력 제한 고려
            chunk_overlap=500
        )
        
        chunks = text_splitter.split_text(pdf_text)
        all_extracted = {
            "CPU": [],
            "Memory": [],
            "Disk I/O": [],
            "Network": [],
            "System Errors": []
        }
        
        print(f"  PDF를 {len(chunks)}개 청크로 분할하여 처리 중...")
        
        for i, chunk in enumerate(chunks):
            print(f"  청크 {i+1}/{len(chunks)} 처리 중...")
            response = await chain.ainvoke({"pdf_text": chunk})
            
            # JSON 파싱
            try:
                # JSON 부분만 추출 (마크다운 코드 블록 제거)
                response = response.strip()
                if response.startswith("```json"):
                    response = response[7:]
                if response.startswith("```"):
                    response = response[3:]
                if response.endswith("```"):
                    response = response[:-3]
                response = response.strip()
                
                extracted = json.loads(response)
                
                # 각 카테고리별로 내용 추가
                for category in all_extracted.keys():
                    if category in extracted and isinstance(extracted[category], list):
                        all_extracted[category].extend(extracted[category])
            except json.JSONDecodeError as e:
                print(f"    경고: 청크 {i+1}의 JSON 파싱 실패: {e}")
                print(f"    응답: {response[:200]}...")
                continue
        
        # 중복 제거 및 정리
        for category in all_extracted.keys():
            # 중복 제거 (간단한 방법)
            seen = set()
            unique_contents = []
            for content in all_extracted[category]:
                content_hash = hashlib.md5(content.encode()).hexdigest()
                if content_hash not in seen:
                    seen.add(content_hash)
                    unique_contents.append(content)
            all_extracted[category] = unique_contents
        
        return all_extracted
        
    except Exception as e:
        print(f"  오류: LLM 분류 실패 - {e}")
        return {
            "CPU": [],
            "Memory": [],
            "Disk I/O": [],
            "Network": [],
            "System Errors": []
        }

def category_to_db_name(category: str) -> str:
    """
    카테고리 이름을 Vector DB 이름으로 변환
    """
    category_map = {
        "CPU": "cpu",
        "Memory": "memory",
        "Disk I/O": "disk_io",
        "Network": "network",
        "System Errors": "system_errors"
    }
    return category_map.get(category, category.lower().replace(" ", "_").replace("/", "_"))

def save_to_vector_store(category: str, contents: List[str], pdf_filename: str, service_type: str):
    """
    추출된 내용을 카테고리별 Vector DB에 저장
    """
    if not contents:
        print(f"  {category}: 저장할 내용 없음")
        return
    
    # 카테고리별로 별도의 Vector DB 생성
    db_name = category_to_db_name(category)
    db_directory = f"vector_stores/chroma_db_{db_name}"
    print(f"  {category}: {len(contents)}개 내용을 Vector DB({db_name})에 저장 중...")
    
    try:
        embedding_model = initialize_embedding_model()
    except Exception as e:
        print(f"  오류: 임베딩 모델 초기화 실패 - {e}")
        return
    
    # 텍스트를 청크로 분할
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=100
    )
    
    all_documents = []
    all_ids = []
    
    for content in contents:
        chunks = text_splitter.split_text(content)
        for i, chunk in enumerate(chunks):
            doc_id = hashlib.md5(f"{pdf_filename}-{category}-{chunk}".encode('utf-8')).hexdigest()
            doc = Document(
                page_content=chunk,
                metadata={
                    "source": pdf_filename,
                    "category": category,
                    "chunk_index": i
                }
            )
            all_documents.append(doc)
            all_ids.append(doc_id)
    
    if not all_documents:
        print(f"  {category}: 저장할 문서 없음")
        return
    
    try:
        if os.path.exists(db_directory):
            db = Chroma(persist_directory=db_directory, embedding_function=embedding_model)
            db.add_documents(documents=all_documents, ids=all_ids)
            print(f"  {category}: {len(all_documents)}개 청크 저장 완료")
        else:
            db = Chroma.from_documents(
                documents=all_documents,
                ids=all_ids,
                embedding=embedding_model,
                persist_directory=db_directory
            )
            print(f"  {category}: {len(all_documents)}개 청크로 새 DB 생성 완료")
    except Exception as e:
        print(f"  {category}: Vector DB 저장 오류 - {e}")

async def process_pdf_file(pdf_path: Path):
    """
    단일 PDF 파일을 처리
    """
    print(f"\n=== PDF 처리 시작: {pdf_path.name} ===")
    
    try:
        # PDF 텍스트 추출
        print("PDF 텍스트 추출 중...")
        pdf_text = parse_pdf(str(pdf_path))
        
        if not pdf_text or len(pdf_text.strip()) < 100:
            print(f"경고: {pdf_path.name}에서 충분한 텍스트를 추출하지 못했습니다.")
            return
        
        print(f"추출된 텍스트 길이: {len(pdf_text)} 문자")
        
        # LLM으로 항목별 분류 및 내용 추출
        print("LLM으로 항목별 분류 및 내용 추출 중...")
        extracted_contents = await classify_and_extract_content(pdf_text, pdf_path.name)
        
        # 각 카테고리별로 Vector DB에 저장
        print("Vector DB에 저장 중...")
        for category, contents in extracted_contents.items():
            if contents:
                save_to_vector_store(category, contents, pdf_path.name, SERVICE_TYPE)
                print(f"  {category}: {len(contents)}개 내용 저장 완료")
            else:
                print(f"  {category}: 관련 내용 없음")
        
        print(f"=== PDF 처리 완료: {pdf_path.name} ===\n")
        
    except Exception as e:
        print(f"오류: {pdf_path.name} 처리 실패 - {e}")
        import traceback
        traceback.print_exc()

async def main():
    """
    docs/metrics 폴더의 모든 PDF 파일을 처리
    """
    metrics_dir = Path("docs/metrics")
    
    if not metrics_dir.exists():
        print(f"오류: {metrics_dir} 폴더가 존재하지 않습니다.")
        return
    
    # PDF 파일 찾기
    pdf_files = list(metrics_dir.glob("*.pdf"))
    
    if not pdf_files:
        print(f"{metrics_dir} 폴더에 PDF 파일이 없습니다.")
        return
    
    print(f"발견된 PDF 파일: {len(pdf_files)}개")
    for pdf_file in pdf_files:
        print(f"  - {pdf_file.name}")
    
    # 각 PDF 파일 처리
    for pdf_file in pdf_files:
        await process_pdf_file(pdf_file)
    
    print("\n===== 모든 PDF 처리 완료 =====")

if __name__ == "__main__":
    asyncio.run(main())

