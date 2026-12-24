import json
import math
import os
import re
import unicodedata
import urllib.request
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Chunk, Document

load_dotenv(Path(__file__).resolve().parents[2] / '.env')

def search_chunks(db: Session, query_vector: list[float], top_k: int) -> list[tuple[float, Chunk, Document]]:
    rows = db.execute(select(Chunk, Document).join(Document).where(Chunk.embedding_json.is_not(None))).all()
    query_norm = math.sqrt(sum(value * value for value in query_vector))
    ranked = []
    for chunk, document in rows:
        vector = json.loads(chunk.embedding_json)
        if len(vector) != len(query_vector):
            continue
        denom = math.sqrt(sum(value * value for value in vector)) * query_norm
        score = sum(a * b for a, b in zip(vector, query_vector)) / denom if denom else 0.0
        ranked.append((score, chunk, document))
    # The UI presents papers, so return the best matching passage per paper.
    best_by_document: dict[int, tuple[float, Chunk, Document]] = {}
    for item in ranked:
        document_id = item[2].id
        if document_id not in best_by_document or item[0] > best_by_document[document_id][0]:
            best_by_document[document_id] = item
    return sorted(best_by_document.values(), key=lambda item: item[0], reverse=True)[:top_k]


def _search_terms(value: str) -> set[str]:
    value = unicodedata.normalize("NFKD", value.casefold())
    value = "".join(char for char in value if not unicodedata.combining(char))
    return set(re.findall(r"[a-z0-9]+", value))


_TERM_EXPANSIONS = {
    "thuat": {"algorithm", "algorithms", "method", "methods", "approach"},
    "toan": {"algorithm", "algorithms", "method", "methods", "approach"},
    "algorithm": {"algorithms"},
    "algorithms": {"algorithm"},
    "may": {"computer", "computing", "software", "hardware"},
    "tinh": {"computer", "computing", "software", "hardware"},
    "tri": {"artificial", "intelligence", "machine", "learning"},
}


def search_text_chunks(db: Session, query: str, top_k: int) -> list[tuple[float, Chunk, Document]]:
    """Search every stored passage when only some passages have embeddings."""
    rows = db.execute(select(Chunk, Document).join(Document)).all()
    query_terms = _search_terms(query)
    expanded_terms = set(query_terms)
    for term in query_terms:
        expanded_terms.update(_TERM_EXPANSIONS.get(term, set()))
    # Keep Vietnamese concept phrases useful after accent normalization.
    normalized_query = "".join(
        char for char in unicodedata.normalize("NFKD", query.casefold())
        if not unicodedata.combining(char)
    )
    if "thuat toan" in normalized_query:
        expanded_terms.update({"algorithm", "algorithms", "method", "methods", "approach"})
    if "du lieu" in normalized_query:
        expanded_terms.update({"data", "dataset", "database"})
    if "tri tue nhan tao" in normalized_query:
        expanded_terms.update({"artificial", "intelligence", "machine", "learning", "ai"})
    if "may tinh" in normalized_query or "cong nghe thong tin" in normalized_query:
        expanded_terms.update({"computer", "computing", "information", "technology", "software", "hardware"})
    if not expanded_terms or not rows:
        return []

    documents = []
    document_frequency: dict[str, int] = {}
    for chunk, paper in rows:
        title_terms = _search_terms(paper.title)
        text_terms = _search_terms(chunk.text)
        terms = title_terms | text_terms
        normalized_text = unicodedata.normalize("NFKD", chunk.text.casefold())
        normalized_text = "".join(char for char in normalized_text if not unicodedata.combining(char))
        frequencies: dict[str, int] = {}
        for term in re.findall(r"[a-z0-9]+", normalized_text):
            frequencies[term] = frequencies.get(term, 0) + 1
        documents.append((chunk, paper, title_terms, text_terms, terms, frequencies))
        for term in expanded_terms & terms:
            document_frequency[term] = document_frequency.get(term, 0) + 1

    count = len(documents)
    ranked = []
    for chunk, paper, title_terms, text_terms, terms, frequencies in documents:
        score = 0.0
        for term in expanded_terms & terms:
            idf = math.log(1 + (count - document_frequency.get(term, 0) + 0.5) /
                           (document_frequency.get(term, 0) + 0.5))
            title_boost = 2.5 if term in title_terms else 1.0
            frequency = frequencies.get(term, 0)
            score += idf * title_boost * (1.0 + math.log(max(1, frequency)))
        if score > 0:
            ranked.append((score, chunk, paper))

    best_by_document: dict[int, tuple[float, Chunk, Document]] = {}
    for item in ranked:
        if item[2].id not in best_by_document or item[0] > best_by_document[item[2].id][0]:
            best_by_document[item[2].id] = item
    return sorted(best_by_document.values(), key=lambda item: item[0], reverse=True)[:top_k]

def embed_query(query: str) -> list[float]:
    base_url = os.getenv("BGE_COLAB_URL", "").strip().rstrip("/")
    token = os.getenv("BGE_COLAB_TOKEN", "").strip()
    if not base_url or not token:
        raise RuntimeError("Thiếu BGE_COLAB_URL hoặc BGE_COLAB_TOKEN trong .env.")
    if not base_url.startswith("https://"):
        raise RuntimeError("BGE_COLAB_URL phải là URL HTTPS của tunnel Colab.")
    request = urllib.request.Request(f"{base_url}/embed", data=json.dumps({"query": query}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}", "ngrok-skip-browser-warning": "true"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        if "ERR_NGROK_3200" in body or "is offline" in body:
            raise RuntimeError("Tunnel Colab đang offline. Chạy lại cell Colab và cập nhật BGE_COLAB_URL mới trong .env.") from exc
        if exc.code == 401:
            raise RuntimeError("BGE_COLAB_TOKEN trong .env không khớp với BGE_API_TOKEN trong Colab.") from exc
        if exc.code == 404:
            raise RuntimeError("Colab đang chạy nhưng không có endpoint /embed. Chạy cell dịch vụ BGE-M3 đầy đủ.") from exc
        raise RuntimeError(f"Endpoint BGE-M3 trả HTTP {exc.code}.") from exc
    except Exception as exc:
        raise RuntimeError("Không gọi được BGE-M3 trên Colab. Kiểm tra runtime, tunnel và token.") from exc
    embedding = payload.get("embedding")
    if not isinstance(embedding, list) or not embedding:
        raise RuntimeError("Dịch vụ Colab không trả về vector embedding hợp lệ.")
    try:
        vector = [float(value) for value in embedding]
    except (TypeError, ValueError) as exc:
        raise RuntimeError("Vector embedding từ Colab có định dạng không hợp lệ.") from exc
    if not all(math.isfinite(value) for value in vector):
        raise RuntimeError("Vector embedding từ Colab chứa giá trị không hữu hạn.")
    return vector


def analyze_with_qwen(title: str, chunks: list[dict]) -> dict:
    """Ask the Colab service for a grounded article analysis with chunk citations."""
    base_url = os.getenv("BGE_COLAB_URL", "").strip().rstrip("/")
    token = os.getenv("BGE_COLAB_TOKEN", "").strip()
    if not base_url or not token:
        raise RuntimeError("Thiếu BGE_COLAB_URL hoặc BGE_COLAB_TOKEN trong .env.")
    body = json.dumps({"title": title, "chunks": chunks}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/analyze",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}",
                 "ngrok-skip-browser-warning": "true"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        if "ERR_NGROK_3200" in body or "is offline" in body:
            detail = "Tunnel Colab đang offline. Chạy lại cell Colab đầy đủ, rồi cập nhật BGE_COLAB_URL mới trong .env."
        elif exc.code == 404:
            detail = "Tunnel còn hoạt động nhưng Colab chưa có endpoint /analyze. Chạy cell Colab có tải Qwen và khai báo endpoint này."
        elif exc.code == 401:
            detail = "BGE_COLAB_TOKEN trong .env không khớp với BGE_API_TOKEN trong Colab."
        else:
            detail = f"Endpoint Qwen trên Colab trả HTTP {exc.code}."
        raise RuntimeError(detail) from exc
    except Exception as exc:
        raise RuntimeError("Không kết nối được endpoint Qwen trên Colab. Kiểm tra runtime và URL tunnel còn hoạt động.") from exc
    if not isinstance(result, dict) or not result.get("summary"):
        raise RuntimeError("Qwen không trả về bản phân tích hợp lệ.")
    return result
