from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

import pymupdf

REFERENCE_HEADING = re.compile(
    r"^\s*(references|bibliography|works cited|tài liệu tham khảo)\s*$", re.IGNORECASE
)
def normalized_line(line: str) -> str:
    return re.sub(r"\s+", " ", line).strip().casefold()


def extract_page_lines(pdf: pymupdf.Document) -> list[tuple[int, list[str]]]:
    pages: list[tuple[int, list[str]]] = []
    edge_counts: Counter[str] = Counter()
    edge_occurrences: dict[str, set[int]] = {}

    for page_number, page in enumerate(pdf, start=1):
        lines = [line.strip() for line in page.get_text("text").splitlines() if line.strip()]
        pages.append((page_number, lines))
        for line in lines[:3] + lines[-3:]:
            key = normalized_line(line)
            if 0 < len(key) <= 120:
                edge_counts[key] += 1
                edge_occurrences.setdefault(key, set()).add(page_number)

    page_threshold = max(3, (len(pdf) + 3) // 4)
    repeated_edges = {
        key for key, page_numbers in edge_occurrences.items()
        if len(page_numbers) >= page_threshold
    }

    cleaned: list[tuple[int, list[str]]] = []
    references_started = False
    for page_number, lines in pages:
        kept: list[str] = []
        for index, line in enumerate(lines):
            key = normalized_line(line)
            is_edge = index < 3 or index >= max(0, len(lines) - 3)
            if is_edge and key in repeated_edges:
                continue
            if re.fullmatch(r"\d{1,4}", line):
                continue
            if REFERENCE_HEADING.match(line):
                references_started = True
            if references_started:
                continue
            kept.append(line)
        if page_number == 1:
            for index, line in enumerate(kept[:25]):
                abstract = re.match(r"^\s*(?:abstract|tóm tắt)\s*[-—:：.]?\s*(.*)$", line, re.IGNORECASE)
                if abstract:
                    kept = kept[index:]
                    if abstract.group(1):
                        kept[0] = abstract.group(1).strip()
                    break
        if kept:
            cleaned.append((page_number, kept))
    return cleaned


def page_paragraphs(lines: list[str]) -> list[str]:
    paragraphs: list[str] = []
    current: list[str] = []
    for line in lines:
        if not line:
            if current:
                paragraphs.append(" ".join(current).strip())
                current = []
        else:
            current.append(line)
    if current:
        paragraphs.append(" ".join(current).strip())
    return [p for p in paragraphs if p]


def split_sentences(text: str) -> list[str]:
    # PDF line wrapping is joined first. Split only at likely sentence endings.
    pieces = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ỹ0-9\[(])", text)
    return [piece.strip() for piece in pieces if piece.strip()]


def split_long_sentence(sentence: str, max_words: int) -> list[str]:
    words = sentence.split()
    return [" ".join(words[start:start + max_words]) for start in range(0, len(words), max_words)]


def make_chunks(pages: list[tuple[int, list[str]]], max_words: int) -> list[dict]:
    chunks: list[dict] = []
    current_sentences: list[str] = []
    current_page: int | None = None
    current_words = 0

    def flush() -> None:
        nonlocal current_sentences, current_page, current_words
        if current_sentences and current_page is not None:
            text = " ".join(current_sentences).strip()
            if text:
                chunks.append({
                    "chunk_index": len(chunks),
                    "page_number": current_page,
                    "text": text,
                })
        current_sentences = []
        current_page = None
        current_words = 0

    for page_number, lines in pages:
        for paragraph in page_paragraphs(lines):
            for sentence in split_sentences(paragraph):
                pieces = split_long_sentence(sentence, max_words)
                for piece in pieces:
                    words = len(piece.split())
                    if current_sentences and (current_page != page_number or current_words + words > max_words):
                        flush()
                    if current_page is None:
                        current_page = page_number
                    current_sentences.append(piece)
                    current_words += words
    flush()
    return chunks


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Trích PDF thành chunks theo trang, lọc đầu/chân trang lặp và bỏ References."
    )
    parser.add_argument("pdf", type=Path, help="Đường dẫn file PDF")
    parser.add_argument("--output", type=Path, default=None, help="File JSON đầu ra")
    parser.add_argument("--max-words", type=int, default=320, help="Số từ tối đa mỗi chunk")
    args = parser.parse_args()
    if args.max_words < 80:
        parser.error("--max-words cần tối thiểu 80 để tránh chunk vụn")
    if not args.pdf.is_file():
        raise SystemExit(f"Không tìm thấy PDF: {args.pdf}")

    with pymupdf.open(args.pdf) as pdf:
        extracted = extract_page_lines(pdf)
        chunks = make_chunks(extracted, args.max_words)
        page_count = len(pdf)

    output = args.output or args.pdf.with_name(args.pdf.stem + "_clean_chunks.json")
    payload = {
        "source_pdf": args.pdf.name,
        "page_count": page_count,
        "chunking": {"max_words": args.max_words, "references_removed": True,
                     "repeated_headers_footers_removed": True},
        "chunks": chunks,
    }
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"PDF: {args.pdf.name} | pages: {page_count} | clean chunks: {len(chunks)}")
    print(f"Output JSON: {output}")
    print("Embeddings are not included; create vectors before importing to the API.")


if __name__ == "__main__":
    main()
