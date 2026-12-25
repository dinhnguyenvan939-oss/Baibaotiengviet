import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.api.uploads import original_pdf
from app.api.auth import current_user
from app.models.user import User
from app.models import Analysis, Chunk, Document, SearchQuery, SearchResult, ResearchSuggestion
from app.services.research_directions import suggest_directions
from pydantic import BaseModel, Field
from app.schemas import AnalysisCreate, ChunkBatch, DocumentCreate, SearchRequest, TextSearchRequest
from app.services.semantic_search import analyze_with_gemini, embed_query, search_chunks, search_text_chunks

router = APIRouter()


def approved_document(db: Session, document_id: int) -> Document:
    doc = db.get(Document, document_id)
    if doc is None or doc.review_status != 'approved':
        raise HTTPException(404, 'Không tìm thấy bài báo')
    return doc


def serialize_document(doc: Document, chunk_count: int | None = None) -> dict:
    result = {"id": doc.id, "title": doc.title, "authors": doc.authors,
            "publication_year": doc.publication_year, "source_url": doc.source_url,
            "doi": doc.doi, "file_name": doc.file_name, "created_at": doc.created_at}
    if chunk_count is not None:
        result["chunk_count"] = chunk_count
    return result


@router.get("/health")
def health():
    from app.db.session import engine
    return {"status": "ok", "database_configured": engine is not None}


@router.post("/documents", status_code=status.HTTP_201_CREATED)
def create_document(payload: DocumentCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = Document(**payload.model_dump(mode="json"), uploaded_by=user.id)
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return serialize_document(doc)


@router.get("/documents")
def list_documents(db: Session = Depends(get_db)):
    chunk_count = (select(func.count(Chunk.id))
                   .where(Chunk.document_id == Document.id)
                   .correlate(Document)
                   .scalar_subquery())
    rows = db.execute(select(Document, chunk_count).where(Document.review_status == 'approved').order_by(Document.id.desc())).all()
    return [serialize_document(doc, int(count)) for doc, count in rows]


@router.get("/documents/{document_id}")
def get_document(document_id: int, db: Session = Depends(get_db)):
    doc = approved_document(db, document_id)
    return {**serialize_document(doc), "has_original": original_pdf(doc) is not None, "chunks": [
        {"id": chunk.id, "chunk_index": chunk.chunk_index, "page_number": chunk.page_number, "text": chunk.text}
        for chunk in sorted(doc.chunks, key=lambda item: item.chunk_index)
    ]}


@router.post("/documents/{document_id}/chunks", status_code=status.HTTP_201_CREATED)
def add_chunks(document_id: int, payload: ChunkBatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = approved_document(db, document_id)
    if user.role != 'admin' and doc.uploaded_by != user.id:
        raise HTTPException(403, 'Bạn không có quyền sửa tài liệu này')
    vectors = [chunk.embedding for chunk in payload.chunks if chunk.embedding is not None]
    if vectors and (len(vectors) != len(payload.chunks) or len({len(vector) for vector in vectors}) != 1):
        raise HTTPException(status_code=422, detail="Các chunk phải có vector cùng kích thước hoặc đều không có vector")
    rows = [Chunk(document_id=document_id, chunk_index=chunk.chunk_index, page_number=chunk.page_number,
                  text=chunk.text, embedding_json=json.dumps(chunk.embedding) if chunk.embedding is not None else None)
            for chunk in payload.chunks]
    db.add_all(rows)
    db.commit()
    return {"document_id": document_id, "chunks_created": len(rows)}


@router.post("/search/text")
def semantic_search_text(payload: TextSearchRequest, db: Session = Depends(get_db)):
    total_chunks = db.scalar(select(func.count(Chunk.id)).join(Document).where(Document.review_status == 'approved')) or 0
    vector_chunks = db.scalar(
        select(func.count(Chunk.id)).join(Document).where(Document.review_status == 'approved', Chunk.embedding_json.is_not(None))
    ) or 0
    # Include all stored passages when any paper still lacks embeddings.
    use_text_fallback = vector_chunks < total_chunks
    if use_text_fallback:
        ranked = search_text_chunks(db, payload.query, payload.top_k)
    elif total_chunks:
        try:
            vector = embed_query(payload.query)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        ranked = search_chunks(db, vector, payload.top_k)
    else:
        ranked = []
    search = SearchQuery(query_text=payload.query)
    db.add(search)
    db.flush()
    results = []
    for rank, (score, chunk, document) in enumerate(ranked, start=1):
        db.add(SearchResult(search_id=search.id, chunk_id=chunk.id, rank=rank, score=score))
        results.append({"rank": rank, "score": round(score, 6), "document": serialize_document(document),
                        "chunk_id": chunk.id, "chunk_index": chunk.chunk_index,
                        "page_number": chunk.page_number, "text": chunk.text})
    db.commit()
    return {"search_id": search.id, "query": payload.query, "results": results,
            "search_mode": "text_fallback" if use_text_fallback else "semantic",
            "indexed_chunks": vector_chunks, "total_chunks": total_chunks}

@router.post("/search")
def semantic_search(payload: SearchRequest, db: Session = Depends(get_db)):
    ranked = search_chunks(db, payload.embedding, payload.top_k)
    search = SearchQuery(query_text=payload.query)
    db.add(search)
    db.flush()
    results = []
    for rank, (score, chunk, document) in enumerate(ranked, start=1):
        db.add(SearchResult(search_id=search.id, chunk_id=chunk.id, rank=rank, score=score))
        results.append({"rank": rank, "score": round(score, 6), "document": serialize_document(document),
                        "chunk_id": chunk.id, "chunk_index": chunk.chunk_index,
                        "page_number": chunk.page_number, "text": chunk.text})
    db.commit()
    return {"search_id": search.id, "query": payload.query, "results": results}


@router.post("/documents/{document_id}/analyses", status_code=status.HTTP_201_CREATED)
def save_analysis(document_id: int, payload: AnalysisCreate, db: Session = Depends(get_db)):
    approved_document(db, document_id)
    analysis = Analysis(document_id=document_id, model_name=payload.model_name,
                        result_json=json.dumps(payload.result, ensure_ascii=False))
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    return {"id": analysis.id, "document_id": document_id, "model_name": analysis.model_name,
            "result": payload.result, "created_at": analysis.created_at}


@router.get("/documents/{document_id}/analyses")
def list_analyses(document_id: int, db: Session = Depends(get_db)):
    approved_document(db, document_id)
    rows = db.scalars(select(Analysis).where(Analysis.document_id == document_id).order_by(Analysis.id.desc()))
    return [{"id": row.id, "model_name": row.model_name, "result": json.loads(row.result_json),
             "created_at": row.created_at} for row in rows]


@router.post("/documents/{document_id}/analyze", status_code=status.HTTP_201_CREATED)
def analyze_document(document_id: int, db: Session = Depends(get_db)):
    doc = approved_document(db, document_id)
    chunks = sorted(doc.chunks, key=lambda item: item.chunk_index)
    if not chunks:
        raise HTTPException(status_code=409, detail="Bài báo chưa có nội dung chunks để phân tích")
    sample_size = min(8, len(chunks))
    sample_indices = sorted({
        round(position * (len(chunks) - 1) / max(sample_size - 1, 1))
        for position in range(sample_size)
    })
    source = [{"chunk_index": chunks[index].chunk_index,
               "page_number": chunks[index].page_number,
               "text": chunks[index].text[:1000]}
              for index in sample_indices]
    try:
        result = analyze_with_gemini(doc.title, source)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    analysis = Analysis(document_id=doc.id, model_name="Gemini", result_json=json.dumps(result, ensure_ascii=False))
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    return {"id": analysis.id, "document_id": doc.id, "model_name": analysis.model_name,
            "result": result, "created_at": analysis.created_at}


class ResearchRequest(BaseModel):
    focus: str = Field(default='', max_length=500)
    refresh: bool = False


def serialize_suggestion(row: ResearchSuggestion) -> dict:
    return {'id': row.id, 'focus': row.focus, 'result': json.loads(row.result_json),
            'created_at': row.created_at}


@router.get('/documents/{document_id}/research-directions')
def get_research_directions(document_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    approved_document(db, document_id)
    row = db.scalar(select(ResearchSuggestion).where(
        ResearchSuggestion.document_id == document_id, ResearchSuggestion.user_id == user.id
    ).order_by(ResearchSuggestion.id.desc()).limit(1))
    return serialize_suggestion(row) if row else None


@router.post('/documents/{document_id}/research-directions')
def create_research_directions(document_id: int, payload: ResearchRequest,
                               user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = approved_document(db, document_id)
    focus = payload.focus.strip()
    if not payload.refresh:
        saved = db.scalar(select(ResearchSuggestion).where(
            ResearchSuggestion.document_id == document_id, ResearchSuggestion.user_id == user.id,
            ResearchSuggestion.focus == focus
        ).order_by(ResearchSuggestion.id.desc()).limit(1))
        if saved:
            return serialize_suggestion(saved)
    try:
        result = suggest_directions(db, doc, focus)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    row = ResearchSuggestion(document_id=document_id, user_id=user.id, focus=focus,
                             result_json=json.dumps(result, ensure_ascii=False))
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_suggestion(row)
