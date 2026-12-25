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

def search_chunks(db: Session, query_vector: list[float], top_k: int | None) -> list[tuple[float, Chunk, Document]]:
    rows = db.execute(select(Chunk, Document).join(Document).where(
        Document.review_status == 'approved', Chunk.embedding_json.is_not(None))).all()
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
    results = sorted(best_by_document.values(), key=lambda item: item[0], reverse=True)
    if top_k is None:
        # A configurable relevance cutoff keeps unrelated papers out of the full list.
        minimum = float(os.getenv('SEARCH_MIN_COSINE', '0.50'))
        return [item for item in results if item[0] >= minimum]
    return results[:top_k]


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


def search_text_chunks(db: Session, query: str, top_k: int | None) -> list[tuple[float, Chunk, Document]]:
    """Search every stored passage when only some passages have embeddings."""
    rows = db.execute(select(Chunk, Document).join(Document).where(Document.review_status == 'approved')).all()
    stop_words = {"the", "a", "an", "of", "and", "in", "for", "on", "to", "is", "what",
                  "va", "cua", "la", "cac", "nhung", "ve", "trong", "cho", "nao", "gi",
                  "bai", "bao", "nghien", "cuu", "lien", "quan", "nhu", "the", "mot"}
    query_terms = _search_terms(query) - stop_words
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


def analyze_with_gemini(title: str, chunks: list[dict]) -> dict:
    """Analyze an article with Gemini using only the supplied passages."""
    source = "\n\n".join(
        f"[chunk_index={chunk['chunk_index']} page={chunk.get('page_number')}] "
        f"{str(chunk.get('text', ''))[:1200]}"
        for chunk in chunks[:8]
    )
    prompt = (
        "Phân tích bài báo khoa học bằng tiếng Việt. Chỉ dựa vào nội dung được cung cấp; "
        "không suy diễn thông tin ngoài bài. Trả về duy nhất JSON hợp lệ, không markdown, "
        "với cấu trúc: summary (chuỗi), research_problem (chuỗi), method (chuỗi), "
        "data_or_subject (chuỗi), key_findings (mảng tối đa 4 chuỗi), limitations "
        "(mảng tối đa 3 chuỗi), relevance_to_idea (chuỗi), evidence (mảng tối đa 3 object; "
        "mỗi object gồm claim, quote, chunk_index, page_number). Trích dẫn phải ngắn, "
        "chép đúng nguyên văn từ đoạn nguồn và ghi đúng trang/chunk. Nếu không thấy thông tin, "
        "ghi 'Không tìm thấy trong bài.'.\n\n"
        f"Tiêu đề: {title}\nNội dung theo trang:\n{source}"
    )
    result = generate_gemini_json(prompt)
    if not result.get("summary"):
        raise RuntimeError("Gemini không trả về bản phân tích hợp lệ.")
    return result


def generate_gemini_json(prompt: str, max_output_tokens: int = 1400) -> dict:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    if not api_key:
        raise RuntimeError("Thiếu GEMINI_API_KEY trong file .env.")
    body = json.dumps({
        "systemInstruction": {"parts": [{"text": "Bạn là trợ lý phân tích tài liệu nghiên cứu."}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": max_output_tokens},
    }, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=body,
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")
        try:
            provider_message = json.loads(error_body).get("error", {}).get("message")
        except (json.JSONDecodeError, AttributeError):
            provider_message = None
        details = f": {provider_message}" if provider_message else "."
        if exc.code in (401, 403):
            hint = " Kiểm tra GEMINI_API_KEY trong .env và quyền API của khóa."
        elif exc.code == 404:
            hint = f" Model {model} không khả dụng cho khóa này; cập nhật GEMINI_MODEL."
        elif exc.code == 429:
            hint = " Gemini đang giới hạn lượt gọi; đợi rồi thử lại."
        else:
            hint = ""
        raise RuntimeError(f"Gemini trả HTTP {exc.code}{details}{hint}") from exc
    except Exception as exc:
        raise RuntimeError(f"Không kết nối được Gemini: {exc}") from exc

    try:
        result_text = payload["candidates"][0]["content"]["parts"][0]["text"]
        result = json.loads(result_text)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise RuntimeError("Gemini không trả về JSON phân tích hợp lệ.") from exc
    if not isinstance(result, dict):
        raise RuntimeError("Gemini không trả về JSON hợp lệ.")
    return result
