from __future__ import annotations

import csv
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pymupdf

SOURCE = Path(__file__).resolve().parents[1]
ROOT = Path(r"D:\Download\BaiBao_CNTT_Them_1000_JCC")
TESSDATA = ROOT / "ocr_tessdata"
sys.path.insert(0, str(SOURCE))
from scripts.extract_pdf_chunks import make_chunks

INPUT = ROOT / "corpus_import.json"
OUTPUT = ROOT / "corpus_import_repaired.json"
REPORT = ROOT / "repair_report.csv"
PLACEHOLDERS = ("chỉ mục metadata (pdf scan", "see full text", "see full paper", "see  text")


def needs_ocr(article: dict) -> bool:
    text = " ".join(chunk.get("text", "") for chunk in article.get("chunks", []))
    folded = text.casefold()
    return (
        article.get("page_count", 0) == 0
        or len(text.strip()) < 500
        or any(marker in folded for marker in PLACEHOLDERS)
    )


def ocr_article(article: dict) -> tuple[dict, str, str]:
    metadata = article["metadata"]
    name = metadata["file_name"]
    path = ROOT / name
    try:
        with pymupdf.open(path) as pdf:
            if not len(pdf):
                return article, "drop", "PDF không có trang đọc được kể cả sau khi tải lại từ nguồn."
            pages: list[tuple[int, list[str]]] = []
            references_started = False
            for page_number, page in enumerate(pdf, start=1):
                textpage = page.get_textpage_ocr(
                    language="vie+eng", dpi=160, full=True, tessdata=str(TESSDATA)
                )
                text = page.get_text("text", textpage=textpage)
                lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
                lines = [line for line in lines if line]
                if any(re.fullmatch(r"(?:references|bibliography|works cited|tài liệu tham khảo)", line, re.I) for line in lines):
                    references_started = True
                if references_started:
                    break
                lines = [line for line in lines if not re.fullmatch(r"\d{1,4}", line)]
                if lines:
                    pages.append((page_number, lines))
            chunks = make_chunks(pages, 320)
            ocr_text = " ".join(chunk["text"] for chunk in chunks)
            alpha_words = re.findall(r"[A-Za-zÀ-ỹ]{2,}", ocr_text)
            old_text = " ".join(chunk.get("text", "") for chunk in article.get("chunks", []))
            old_count = len(re.findall(r"[A-Za-zÀ-ỹ]{2,}", old_text))
            good_enough = len(ocr_text) >= 500 and len(alpha_words) >= 60
            improves = len(alpha_words) >= max(60, old_count * 2)
            if good_enough and improves:
                repaired = dict(article)
                repaired["chunks"] = chunks
                repaired["ocr_repaired"] = True
                return repaired, "repaired", f"{len(old_text)} -> {len(ocr_text)} chars; {len(chunks)} chunks"
            return article, "drop", f"OCR vẫn quá ít/không rõ: {len(ocr_text)} chars, {len(alpha_words)} từ"
    except Exception as exc:
        return article, "drop", f"OCR lỗi {type(exc).__name__}: {str(exc)[:160]}"


def main() -> None:
    corpus = json.loads(INPUT.read_text(encoding="utf-8"))
    articles = corpus["articles"]
    targets = [article for article in articles if needs_ocr(article)]
    print(f"Rà soát OCR {len(targets)} bài có nội dung trống/ngắn/placeholder...", flush=True)
    results: dict[str, tuple[dict, str, str]] = {}
    with ProcessPoolExecutor(max_workers=2) as pool:
        futures = {pool.submit(ocr_article, article): article["metadata"]["file_name"] for article in targets}
        for done, future in enumerate(as_completed(futures), 1):
            article, status, note = future.result()
            results[article["metadata"]["file_name"]] = (article, status, note)
            if done % 10 == 0 or done == len(futures):
                repaired = sum(status == "repaired" for _, status, _ in results.values())
                print(f"OCR {done}/{len(futures)} | phục hồi được {repaired}", flush=True)

    final_articles = []
    rows = []
    for article in articles:
        name = article["metadata"]["file_name"]
        if name not in results:
            final_articles.append(article)
            continue
        changed, status, note = results[name]
        rows.append({"file_name": name, "article_id": article["metadata"].get("article_id"),
                     "title": article["metadata"].get("title", ""), "action": status, "details": note})
        if status == "repaired":
            final_articles.append(changed)

    repaired_corpus = dict(corpus)
    repaired_corpus["articles"] = final_articles
    OUTPUT.write_text(json.dumps(repaired_corpus, ensure_ascii=False), encoding="utf-8")
    with REPORT.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["file_name", "article_id", "title", "action", "details"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Kết quả: OCR sửa được {sum(r['action']=='repaired' for r in rows)}; loại {sum(r['action']=='drop' for r in rows)} bài kém; còn {len(final_articles)} bài.")
    print(f"Corpus: {OUTPUT}\nBáo cáo: {REPORT}")


if __name__ == "__main__":
    main()
