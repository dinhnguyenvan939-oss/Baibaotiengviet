from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from sqlalchemy import func, select

SOURCE = Path(__file__).resolve().parents[1]
ROOT = Path(r"D:\Download\BaiBao_CNTT_Them_1000_JCC")
sys.path.insert(0, str(SOURCE))
from app.db.session import SessionLocal
from app.models import Analysis, Chunk, Document

CORPUS = ROOT / "corpus_import.json"
PLACEHOLDERS = ("chỉ mục metadata (pdf scan", "see full text", "see full paper", "see  text")


def article_is_unreadable(article: dict) -> bool:
    text = " ".join(chunk.get("text", "") for chunk in article.get("chunks", []))
    folded = text.casefold()
    return (
        article.get("page_count", 0) == 0
        or len(text.strip()) < 500
        or any(marker in folded for marker in PLACEHOLDERS)
    )


def json_default(value):
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def main() -> None:
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    bad_articles = [a for a in corpus["articles"] if article_is_unreadable(a)]
    bad_names = {a["metadata"]["file_name"] for a in bad_articles}
    good_articles = [a for a in corpus["articles"] if a["metadata"]["file_name"] not in bad_names]
    backup_path = ROOT / "removed_unreadable_articles_backup.json"
    clean_path = ROOT / "corpus_import_cleaned.json"
    report_path = ROOT / "removed_unreadable_articles.csv"

    if SessionLocal is None:
        raise RuntimeError("DATABASE_URL chưa cấu hình trong .env")
    with SessionLocal() as db:
        docs = db.scalars(select(Document).where(Document.file_name.in_(bad_names))).all()
        found = {doc.file_name for doc in docs}
        if found != bad_names:
            missing = sorted(bad_names - found)
            raise RuntimeError(f"Dừng để tránh xóa nhầm: không khớp {len(missing)} file_name trong SQL Server.")

        backup = []
        for doc in docs:
            backup.append({
                "id": doc.id, "title": doc.title, "authors": doc.authors,
                "publication_year": doc.publication_year, "source_url": doc.source_url,
                "doi": doc.doi, "file_name": doc.file_name, "created_at": doc.created_at,
                "chunks": [{"id": c.id, "chunk_index": c.chunk_index,
                            "page_number": c.page_number, "text": c.text,
                            "embedding_json": c.embedding_json} for c in doc.chunks],
                "analyses": [{"id": a.id, "model_name": a.model_name,
                              "result_json": a.result_json, "created_at": a.created_at}
                             for a in doc.analyses],
            })

        backup_path.write_text(json.dumps(backup, ensure_ascii=False, default=json_default), encoding="utf-8")
        cleaned = dict(corpus)
        cleaned["articles"] = good_articles
        clean_path.write_text(json.dumps(cleaned, ensure_ascii=False), encoding="utf-8")
        with report_path.open("w", encoding="utf-8-sig", newline="") as f:
            import csv
            writer = csv.writer(f)
            writer.writerow(["file_name", "article_id", "title", "reason"])
            for a in bad_articles:
                text = " ".join(c.get("text", "") for c in a.get("chunks", []))
                reasons = []
                if a.get("page_count", 0) == 0:
                    reasons.append("PDF không có trang đọc được")
                if len(text.strip()) < 500:
                    reasons.append(f"chỉ {len(text.strip())} ký tự trích xuất")
                if any(marker in text.casefold() for marker in PLACEHOLDERS):
                    reasons.append("chỉ có placeholder/không có văn bản PDF")
                writer.writerow([a["metadata"]["file_name"], a["metadata"].get("article_id"),
                                 a["metadata"].get("title", ""), "; ".join(reasons)])

        # The complete metadata/chunk backup and filtered corpus are durable before deletion.
        for doc in docs:
            db.delete(doc)
        db.commit()
        remaining = db.scalar(select(func.count(Document.id))) or 0
        print(f"Đã loại {len(docs)} bài không đọc được khỏi SQL Server; còn {remaining} bài trong kho.")
        print(f"Corpus dùng để nhập lại nếu cần: {clean_path}")
        print(f"Bản sao khôi phục: {backup_path}")
        print(f"Danh sách đã loại: {report_path}")


if __name__ == "__main__":
    main()
