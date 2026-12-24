import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path


def request_json(url: str, method: str = "GET", payload: dict | None = None):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"API trả HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Không kết nối được API tại {url}: {exc.reason}") from exc


def main():
    parser = argparse.ArgumentParser(description="Nạp chunks và BGE-M3 vectors vào API Baibaotiengviet.")
    parser.add_argument("json_file", nargs="?", default=r"D:\Download\paper_with_vectors.json")
    parser.add_argument("--document-id", type=int, default=5)
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--batch-size", type=int, default=10)
    args = parser.parse_args()

    path = Path(args.json_file)
    if not path.is_file():
        raise RuntimeError(f"Không tìm thấy file: {path}")
    if not 1 <= args.batch_size <= 100:
        raise RuntimeError("batch-size phải trong khoảng 1–100")

    with path.open(encoding="utf-8") as file:
        data = json.load(file)
    chunks = data.get("chunks")
    if not isinstance(chunks, list) or not chunks:
        raise RuntimeError("JSON không có danh sách chunks")

    dimensions = {len(chunk.get("embedding", [])) for chunk in chunks}
    if len(dimensions) != 1 or 0 in dimensions:
        raise RuntimeError("Vector thiếu hoặc không cùng kích thước")
    if any(not chunk.get("text") or chunk.get("page_number") is None for chunk in chunks):
        raise RuntimeError("Có chunk thiếu text hoặc page_number")

    base = args.api.rstrip("/")
    status, doc = request_json(f"{base}/documents/{args.document_id}")
    if status != 200:
        raise RuntimeError(f"Không đọc được document {args.document_id}")
    if doc.get("chunks"):
        raise RuntimeError(
            f"Document {args.document_id} đã có {len(doc['chunks'])} chunks; dừng để tránh nạp trùng."
        )

    print(f"Bài: {doc['title']}")
    print(f"Chunks: {len(chunks)} | vector: {next(iter(dimensions))} chiều")
    print(f"Nạp theo batch {args.batch_size} vào document_id={args.document_id}...")

    for start in range(0, len(chunks), args.batch_size):
        batch = chunks[start:start + args.batch_size]
        payload = {"chunks": [
            {
                "chunk_index": item["chunk_index"],
                "page_number": item["page_number"],
                "text": item["text"],
                "embedding": item["embedding"],
            }
            for item in batch
        ]}
        _, result = request_json(
            f"{base}/documents/{args.document_id}/chunks",
            method="POST",
            payload=payload,
        )
        print(f"Đã nạp {min(start + len(batch), len(chunks))}/{len(chunks)} chunks")

    _, saved = request_json(f"{base}/documents/{args.document_id}")
    if len(saved.get("chunks", [])) != len(chunks):
        raise RuntimeError(
            f"Đối chiếu sau nạp không khớp: API có {len(saved.get('chunks', []))}, file có {len(chunks)}"
        )
    print(f"Hoàn tất. API xác nhận {len(saved['chunks'])} chunks cho document {args.document_id}.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Lỗi: {error}", file=sys.stderr)
        sys.exit(1)
