from pathlib import Path

import pymupdf
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
import os
from dotenv import dotenv_values
from sqlalchemy.orm import Session
from app.api.auth import current_user
from app.models.user import User
from sqlalchemy import select
from app.db.session import get_db
from app.models import Document, Chunk, Analysis, SearchResult, ResearchSuggestion
from app.schemas import DocumentEdit
from pydantic import BaseModel, Field
from scripts.extract_pdf_chunks import extract_page_lines, make_chunks

uploads = APIRouter(dependencies=[Depends(current_user)])
UPLOAD_DIR = Path(__file__).resolve().parents[2] / 'uploads'
MAX_BYTES = 30 * 1024 * 1024


def original_pdf(doc: Document) -> Path | None:
    # Uploaded files are stored by document ID. Imported PDFs stay in configured libraries.
    candidates = [UPLOAD_DIR / f'document-{doc.id}.pdf']
    name = doc.file_name or ''
    if name and '/' not in name and '\\' not in name and name.lower().endswith('.pdf'):
        configured = dotenv_values(UPLOAD_DIR.parent / '.env').get('PDF_LIBRARY_DIRS', '')
        for root in (os.getenv('PDF_LIBRARY_DIRS') or configured or '').split(';'):
            if root.strip():
                candidates.append(Path(root.strip()) / name)
    return next((path for path in candidates if path.is_file()), None)


@uploads.get('/documents/{document_id}/original')
def download_original(document_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(404, 'Không tìm thấy bài báo')
    if doc.review_status != 'approved' and user.role != 'admin' and doc.uploaded_by != user.id:
        raise HTTPException(404, 'Không tìm thấy bài báo')
    path = original_pdf(doc)
    if not path:
        raise HTTPException(404, 'Chưa lưu PDF gốc cho bài báo này')
    return FileResponse(path, media_type='application/pdf', filename=doc.file_name or f'paper-{doc.id}.pdf')


@uploads.get('/uploads/mine')
def my_uploads(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Document).where(Document.uploaded_by == user.id).order_by(Document.id.desc()))
    return [{'id': d.id, 'title': d.title, 'authors': d.authors, 'file_name': d.file_name}
            for d in rows.all()]


def owned_document(db: Session, document_id: int, user: User) -> Document:
    doc = db.get(Document, document_id)
    if not doc or doc.uploaded_by != user.id:
        raise HTTPException(404, 'Không tìm thấy tài liệu của bạn')
    return doc


def clear_derived(db: Session, document_id: int) -> None:
    chunk_ids = select(Chunk.id).where(Chunk.document_id == document_id)
    db.query(SearchResult).filter(SearchResult.chunk_id.in_(chunk_ids)).delete(synchronize_session=False)
    db.query(Analysis).filter(Analysis.document_id == document_id).delete(synchronize_session=False)
    db.query(ResearchSuggestion).filter(ResearchSuggestion.document_id == document_id).delete(synchronize_session=False)


@uploads.get('/uploads/mine/{document_id}')
def my_document(document_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = owned_document(db, document_id, user)
    return {'id': doc.id, 'title': doc.title, 'authors': doc.authors,
            'publication_year': doc.publication_year, 'source_url': doc.source_url,
            'doi': doc.doi, 'file_name': doc.file_name,
            'chunks': [{'id': c.id, 'page_number': c.page_number, 'chunk_index': c.chunk_index,
                        'text': c.text} for c in sorted(doc.chunks, key=lambda c: c.chunk_index)]}


@uploads.patch('/uploads/mine/{document_id}')
def edit_my_document(document_id: int, data: DocumentEdit, user: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    doc = owned_document(db, document_id, user)
    changes = data.model_dump(exclude_unset=True, mode='json')
    if 'title' in changes:
        if not changes['title'] or not changes['title'].strip():
            raise HTTPException(422, 'Tiêu đề không được để trống')
        changes['title'] = changes['title'].strip()
    for key, value in changes.items():
        setattr(doc, key, value)
    db.commit()
    return {'id': doc.id, 'title': doc.title}


class ChunkEdit(BaseModel):
    text: str = Field(min_length=1, max_length=100000)


@uploads.patch('/uploads/mine/{document_id}/chunks/{chunk_id}')
def edit_my_chunk(document_id: int, chunk_id: int, data: ChunkEdit,
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned_document(db, document_id, user)
    chunk = db.get(Chunk, chunk_id)
    if not chunk or chunk.document_id != document_id:
        raise HTTPException(404, 'Không tìm thấy đoạn văn')
    if not data.text.strip():
        raise HTTPException(422, 'Nội dung không được để trống')
    if chunk.text != data.text.strip():
        clear_derived(db, document_id)
        chunk.text = data.text.strip()
        chunk.embedding_json = None
        db.commit()
    return {'id': chunk.id}


@uploads.delete('/uploads/mine/{document_id}')
def delete_my_document(document_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = owned_document(db, document_id, user)
    clear_derived(db, doc.id)
    managed_path = UPLOAD_DIR / f'document-{doc.id}.pdf'
    db.delete(doc)
    db.commit()
    managed_path.unlink(missing_ok=True)
    return {'ok': True}


async def read_pdf(request: Request):
    data = bytearray()
    async for part in request.stream():
        data.extend(part)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, 'PDF vượt giới hạn 30 MB')
    if not data.startswith(b'%PDF-'):
        raise HTTPException(422, 'Vui lòng chọn file PDF hợp lệ')
    try:
        with pymupdf.open(stream=bytes(data), filetype='pdf') as pdf:
            if pdf.needs_pass:
                raise ValueError('PDF có mật khẩu')
            chunks = make_chunks(extract_page_lines(pdf), 320)
    except Exception as exc:
        raise HTTPException(422, 'Không đọc được PDF') from exc
    if not chunks:
        raise HTTPException(422, 'PDF chưa có lớp văn bản. Hãy dùng PDF có thể chọn và sao chép chữ.')
    return bytes(data), chunks


@uploads.put('/uploads/mine/{document_id}/pdf')
async def replace_my_pdf(document_id: int, request: Request, file_name: str,
                         user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = owned_document(db, document_id, user)
    data, chunks = await read_pdf(request)
    name = Path(file_name.replace('\\', '/')).name[:255]
    if not name.lower().endswith('.pdf'):
        raise HTTPException(422, 'Tên file phải có đuôi PDF')
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    path = UPLOAD_DIR / f'document-{doc.id}.pdf'
    previous = path.read_bytes() if path.exists() else None
    try:
        clear_derived(db, doc.id)
        db.query(Chunk).filter(Chunk.document_id == doc.id).delete(synchronize_session=False)
        db.add_all(Chunk(document_id=doc.id, chunk_index=c['chunk_index'],
                         page_number=c['page_number'], text=c['text']) for c in chunks)
        doc.file_name = name
        path.write_bytes(data)
        db.commit()
    except Exception:
        db.rollback()
        if previous is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(previous)
        raise
    return {'id': doc.id, 'chunks_created': len(chunks)}


@uploads.post('/documents/upload', status_code=201)
async def upload_pdf(request: Request, file_name: str, title: str = '', authors: str = '',
                     publication_year: int | None = None, source_url: str | None = None,
                     user: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    data, chunks = await read_pdf(request)
    name = Path(file_name.replace('\\', '/')).name[:255]
    title = title.strip() or Path(name).stem
    if not title or len(title) > 500 or len(authors) > 1000:
        raise HTTPException(422, 'Tiêu đề hoặc tác giả quá dài')
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    path = None
    try:
        doc = Document(title=title, authors=authors or None, file_name=name,
                       publication_year=publication_year, source_url=source_url,
                       uploaded_by=user.id, review_status='approved')
        db.add(doc)
        db.flush()
        path = UPLOAD_DIR / f'document-{doc.id}.pdf'
        path.write_bytes(data)
        db.add_all(Chunk(document_id=doc.id, chunk_index=c['chunk_index'],
                         page_number=c['page_number'], text=c['text']) for c in chunks)
        db.commit()
    except Exception:
        db.rollback()
        if path is not None:
            path.unlink(missing_ok=True)
        raise
    return {'id': doc.id, 'chunks_created': len(chunks), 'review_status': doc.review_status}
