from util.chunker import chunk_document
from util.embedder_api import initialize_embedding_model
from util.embedder_api import embed_chunks


if __name__ == "__main__":
    test_file = "data/HTTP-Status-Codes-Cheat-Sheet.pdf"
    print(f"===== OpenAI API를 사용한 '{test_file}' 파일 임베딩 테스트 시작 =====")
    
    document_chunks = chunk_document(test_file)

    if document_chunks:
        print(f"\n[1/3] 문서가 성공적으로 {len(document_chunks)}개의 청크로 분할되었습니다.")

        try:
            print("\n[2/3] OpenAI 임베딩 모델을 초기화합니다...")
            embedding_model = initialize_embedding_model()
            print("-> 모델 초기화 완료!")

            print("\n[3/3] OpenAI API를 호출하여 청크를 벡터로 변환합니다...")
            vector_embeddings = embed_chunks(document_chunks, embedding_model)
            print("-> 벡터 변환 완료!")

            print("\n--- 결과 요약 ---")
            print(f"총 {len(vector_embeddings)}개의 벡터가 생성되었습니다.")
            
            if vector_embeddings:
                print(f"각 벡터의 차원(크기): {len(vector_embeddings[0])}")
                print(f"첫 번째 벡터의 일부: {vector_embeddings[0][:5]}...")

        except ValueError as e:
            print(f"오류 발생: {e}")
        
    else:
        print(f"'{test_file}'에서 텍스트를 추출하지 못했습니다.")
        
    print("\n===== 테스트 완료 =====")