# Hướng dẫn cài đặt và chạy Papertrail

Tài liệu này hướng dẫn chạy API, giao diện và dịch vụ BGE-M3/Qwen trên máy Windows. Các lệnh PowerShell được chạy từ thư mục `Source` trong repository.

## 1. Chuẩn bị

- Python 3.11 trở lên.
- SQL Server và Microsoft ODBC Driver 18 for SQL Server.
- Google Colab và tài khoản ngrok nếu cần tìm kiếm bằng BGE-M3 hoặc phân tích bằng Qwen.

Tạo database `BaibaoResearch` trong SQL Server. Có thể chạy `database/schema.sql` bằng SQL Server Management Studio; API cũng tạo các bảng còn thiếu khi khởi động.

## 2. Cài API và giao diện local

Mở PowerShell tại `D:\Github-Git\Baibaoal\Source`, rồi chạy:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Mở `.env`, sửa `DATABASE_URL` cho đúng SQL Server. Ví dụ dùng Windows Authentication trên máy local:

```dotenv
DATABASE_URL=mssql+pyodbc://@localhost/BaibaoResearch?driver=ODBC+Driver+18+for+SQL+Server&Trusted_Connection=yes&TrustServerCertificate=yes
BGE_COLAB_URL=
BGE_COLAB_TOKEN=
```

Không đưa `.env` lên GitHub. `.env.example` chỉ chứa mẫu cấu hình.

Khởi động API:

```powershell
uvicorn app.main:app --reload
```

Mở các địa chỉ sau:

- Giao diện: <http://127.0.0.1:8000/ui/>
- Swagger API: <http://127.0.0.1:8000/docs>
- Trạng thái API: <http://127.0.0.1:8000/health>

`/health` trả `database_configured: true` khi ứng dụng đã cấu hình kết nối database. Nếu `false`, kiểm tra `.env`, ODBC Driver 18 và khởi động lại API.

## 3. Bật BGE-M3 và Qwen trên Google Colab

### Tạo secrets

Trong Colab, mở bảng **Secrets** (biểu tượng chìa khóa), tạo:

| Tên | Giá trị |
| --- | --- |
| `NGROK_AUTHTOKEN` | Authtoken lấy từ trang dashboard ngrok |
| `BGE_API_TOKEN` | Chuỗi bí mật tự tạo, dùng để bảo vệ endpoint |

Bật quyền truy cập notebook cho cả hai secrets. Không dán giá trị token vào source code hoặc GitHub.

### Chạy service

1. Kết nối runtime Colab; GPU giúp Qwen chạy nhanh hơn, còn CPU vẫn chạy được nhưng chậm.
2. Chạy lệnh cài thư viện trong một cell:

   ```python
   %pip install -q FlagEmbedding pyngrok fastapi uvicorn transformers accelerate
   ```

3. Mở [`colab_embed_analyze_cell.py`](colab_embed_analyze_cell.py), sao chép toàn bộ cell vào notebook và chạy.
4. Chờ tới khi cell in `Service ready` cùng URL HTTPS. Giữ cell và runtime hoạt động khi dùng tính năng tìm kiếm/phân tích.
5. Trong `.env` local, điền URL vừa in và đặt `BGE_COLAB_TOKEN` bằng đúng giá trị của secret `BGE_API_TOKEN`:

   ```dotenv
   BGE_COLAB_URL=https://your-tunnel.ngrok-free.dev
   BGE_COLAB_TOKEN=your-private-shared-token
   ```

6. Khởi động lại Uvicorn. Nếu URL đổi sau khi khởi động runtime Colab mới, cập nhật `.env` rồi khởi động lại API.

Kiểm tra URL Colab bằng endpoint `/health` do cell cung cấp. Cell phải có cả `/embed` và `/analyze`; cell chỉ chạy BGE-M3 sẽ không hỗ trợ nút phân tích Qwen.

## 4. Thêm bài báo và nội dung

API lưu metadata bài báo và các đoạn văn bản trong SQL Server. `POST /documents` tạo metadata; `POST /documents/{document_id}/chunks` thêm chunks, số trang và vector tùy chọn. Có thể thao tác qua Swagger hoặc giao diện.

Để trích xuất text từ PDF local, chạy:

```powershell
python scripts/extract_pdf_chunks.py "D:\Download\Bai bao.pdf"
```

Script tạo JSON chunks đã giữ số trang và loại một số đầu trang lặp, số trang rời, và phần References. Kiểm tra nội dung JSON trước khi nhập. Tạo metadata trước, tạo embeddings cho chunks bằng BGE-M3, sau đó nhập JSON có vector:

```powershell
python scripts/import_chunks.py "D:\Download\paper_with_vectors.json" --document-id 123
```

Thay `123` bằng ID metadata đã tạo. Script dừng nếu tài liệu đã có chunks để tránh nhập trùng. Chi tiết luồng Colab và JSON xem [`colab_bge_tunnel.md`](colab_bge_tunnel.md).

## 5. Tìm kiếm và phân tích

- Tìm kiếm văn bản gọi BGE-M3 trên Colab rồi xếp hạng các bài có vector.
- Nếu tỷ lệ chunks có vector trong kho còn thấp, API tự chuyển sang tìm theo từ khóa trên văn bản và tiêu đề của toàn kho. Kết quả được ghi nhãn **Điểm khớp từ khóa**.
- Khi vector đã có cho phần lớn chunks, tìm kiếm dùng cosine similarity và giao diện ghi **Độ tương đồng**.
- Trong chi tiết bài báo, nút phân tích gửi nội dung và số trang sang Qwen trên Colab; kết quả được lưu lại trong SQL Server để mở lại không cần phân tích lần nữa.
- Kho tài liệu hiển thị 10 bài mỗi trang.

Tìm kiếm và phân tích cần runtime Colab cùng tunnel còn hoạt động. Đóng runtime sẽ làm hai chức năng này tạm thời không gọi được; API local và dữ liệu SQL Server vẫn nằm trên máy.

## 6. Xử lý lỗi thường gặp

| Hiện tượng | Cách xử lý |
| --- | --- |
| `database_configured: false` hoặc lỗi kết nối SQL Server | Kiểm tra `DATABASE_URL`, database name, ODBC Driver 18 và quyền SQL Server. |
| Thiếu `BGE_COLAB_URL` hoặc `BGE_COLAB_TOKEN` | Điền hai biến trong `.env`; token phải trùng với `BGE_API_TOKEN` của Colab. |
| Tunnel Colab offline | Chạy lại cell dịch vụ, chép URL mới vào `.env`, rồi khởi động lại Uvicorn. |
| HTTP 404 ở `/analyze` | Notebook đang chạy cell không có endpoint Qwen; chạy cell đầy đủ trong `docs/colab_embed_analyze_cell.py`. |
| Trang UI chưa cập nhật sau khi sửa code | Tải lại mạnh bằng `Ctrl+F5`; khi cần, dừng Uvicorn bằng `Ctrl+C` rồi chạy lại lệnh ở mục 2. |
| Tiếng Việt bị lỗi dấu trong dữ liệu cũ | Kiểm tra migration `database/migrations/001_unicode_text.sql` và kiểu cột Unicode trong SQL Server. |

## Lưu ý bảo mật và giới hạn

- Không commit `.env`, token, file PDF có bản quyền hoặc dữ liệu riêng tư.
- Ngrok chỉ mở tunnel tới service Colab; không cấu hình tunnel trỏ vào SQL Server.
- Đây là MVP chạy local. Trước khi triển khai cho người dùng khác cần bổ sung đăng nhập/phân quyền, migration có phiên bản, logging và giám sát.
- Chất lượng trích xuất PDF có thể giảm với trang scan, bảng và biểu đồ; cần đối chiếu nội dung với PDF gốc.
