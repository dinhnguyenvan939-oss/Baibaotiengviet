# Papertrail — Trợ lý nghiên cứu bài báo khoa học

Papertrail là MVP hỗ trợ lưu metadata và nội dung bài báo, tìm tài liệu liên quan, xem nội dung theo trang và lưu phân tích Qwen. Backend dùng FastAPI, SQLAlchemy và SQL Server; BGE-M3/Qwen chạy trong Google Colab qua HTTPS tunnel.

## Bắt đầu

Hướng dẫn cài đặt đầy đủ cho Windows, SQL Server, Colab và các lỗi thường gặp nằm tại [`Source/docs/Huong_dan_chay.md`](Source/docs/Huong_dan_chay.md).

Tóm tắt chạy local từ thư mục `Source`:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Sau khi cấu hình `.env` và database, mở giao diện tại <http://127.0.0.1:8000/ui/> hoặc Swagger tại <http://127.0.0.1:8000/docs>.

## Thành phần chính

- `Source/app`: API, mô hình dữ liệu, tìm kiếm và giao diện web.
- `Source/database`: schema và migration SQL Server.
- `Source/scripts`: trích xuất chunks PDF và nhập chunks/vector.
- `Source/docs`: hướng dẫn chạy, tích hợp Colab và Qwen.
- `notebooks`: notebook thử nghiệm ViT5 trước đây.

## Bảo vệ dữ liệu

Không commit `.env`, token, PDF hoặc dữ liệu nội bộ. Tìm kiếm chuyển sang khớp từ khóa trên toàn kho khi phần lớn chunks chưa có vector; xem hướng dẫn để biết giới hạn và cách hoàn thiện embeddings.
