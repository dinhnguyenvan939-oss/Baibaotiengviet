# BGE-M3 trên Colab, dùng từ giao diện local

Luồng tìm kiếm: giao diện gửi truy vấn tới FastAPI local → FastAPI gọi /embed trên Colab qua HTTPS tunnel và Bearer token → Colab trả vector → FastAPI xếp hạng cosine với embedding trong SQL Server.

Luồng tìm kiếm: API local gửi câu hỏi tới endpoint `/embed` trên Colab để lấy vector BGE-M3, sau đó xếp hạng chunks trong SQL Server. Phân tích bài báo gọi Gemini trực tiếp từ API local, không đi qua Colab. Tunnel chỉ mở dịch vụ embedding, không mở SQL Server/API local ra Internet.

## Token dùng chung

Trong PowerShell local, tạo token ngẫu nhiên:
    python -c "import secrets; print(secrets.token_urlsafe(32))"

Giữ token riêng. Thêm token vào .env local dưới tên BGE_COLAB_TOKEN; trong Colab → Secrets (biểu tượng chìa khóa), tạo BGE_API_TOKEN cùng giá trị. Thêm NGROK_AUTHTOKEN vào Colab Secrets từ tài khoản ngrok.

## Cài và chạy dịch vụ Colab

Chạy cell cài thư viện:

    %pip install -q FlagEmbedding pyngrok fastapi uvicorn transformers accelerate

Nếu có quota, chọn Runtime → Change runtime type → T4 GPU để tạo embedding nhanh hơn. Cell Colab chỉ tải BGE-M3; Gemini được gọi từ app local bằng `GEMINI_API_KEY` trong `.env`.

Mở [`colab_embed_analyze_cell.py`](colab_embed_analyze_cell.py), sao chép toàn bộ nội dung vào **một cell Colab** rồi chạy. Cell này mở cả `/embed` và `/analyze`, tự chọn cổng trống và dùng cấu hình ngrok riêng để tránh lỗi “Authtoken already set”. Cell embed-only cũ không có `/analyze`, nên sẽ trả HTTP 404 khi bấm phân tích.

Sau khi cell chạy xong, cập nhật `BGE_COLAB_URL` trong `.env` bằng URL vừa in ra, giữ `BGE_COLAB_TOKEN` khớp với secret `BGE_API_TOKEN` trong Colab, rồi khởi động lại Uvicorn. Mở `/ui/` và tải lại trang.

## Làm sạch chunk của PDF trước khi nạp

Để tránh đưa đầu trang/chân trang lặp và mục References vào kết quả tìm kiếm, tạo JSON chunks sạch trên máy local. Lệnh này chỉ tạo file mới, không sửa SQL Server:

    python scripts/extract_pdf_chunks.py "D:\Download\Bài báo\1908.09058v2.pdf"

Mặc định mỗi chunk tối đa 320 từ, giữ số trang và bỏ nội dung từ tiêu đề References/Bibliography trở đi. Mở file `1908.09058v2_clean_chunks.json` để kiểm tra vài chunk đầu và cuối trước khi dùng.

Trong Colab, sau khi BGE-M3 đã tải, tải JSON lên và tạo vector:

    from google.colab import files
    import json
    import numpy as np

    uploaded_clean = files.upload()
    clean_name = next(iter(uploaded_clean))
    clean_data = json.loads(uploaded_clean[clean_name].decode("utf-8"))
    clean_texts = [item["text"] for item in clean_data["chunks"]]
    encoded_clean = bge_model.encode(
        clean_texts,
        batch_size=4,
        max_length=512,
        return_dense=True,
        return_sparse=False,
        return_colbert_vecs=False,
    )
    clean_vectors = encoded_clean["dense_vecs"]
    for item, vector in zip(clean_data["chunks"], clean_vectors):
        item["embedding"] = vector.tolist()
    output_name = "paper_with_vectors_clean.json"
    with open(output_name, "w", encoding="utf-8") as output_file:
        json.dump(clean_data, output_file, ensure_ascii=False)
    files.download(output_name)

Sau đó tạo một bản metadata mới trên giao diện hoặc `POST /documents`, rồi nạp JSON vào document ID mới:

    python scripts/import_chunks.py "D:\Download\paper_with_vectors_clean.json" --document-id ID_MOI

Không nạp vào document đang có chunks: công cụ import sẽ dừng để tránh tạo dữ liệu trùng. Giữ bài cũ để so sánh kết quả trước/sau.

## Cấu hình API local

Trong .env cạnh README.md, thêm URL và token của bạn:
    BGE_COLAB_URL=https://....ngrok-free.app
    BGE_COLAB_TOKEN=token-ngau-nhien-cua-ban

Thay giá trị ví dụ bằng giá trị thật. Khởi động lại FastAPI:
    uvicorn app.main:app --reload

Mở http://127.0.0.1:8000/ui/, nhập truy vấn và chọn Tìm bài liên quan. Thử trong /docs → POST /search/text:
    {"query":"What are the main applications and challenges of blockchain and cloud of things?","top_k":5}

## Lưu ý

- Giữ notebook Colab chạy trong lúc tìm kiếm.
- URL tunnel thường đổi sau runtime mới. Cập nhật BGE_COLAB_URL trong .env và khởi động lại FastAPI.
- Không commit .env. Endpoint Colab yêu cầu Bearer token; tunnel không mở SQL Server hay API local ra Internet.
