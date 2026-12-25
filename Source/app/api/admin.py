from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from app.api.auth import current_user
from app.api.uploads import original_pdf
from app.db.session import get_db
from app.models import Document, Analysis, Chunk, SearchResult
import json
from app.models.user import User, LoginSession


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != 'admin':
        raise HTTPException(403, 'Bạn không có quyền quản trị')
    return user


admin = APIRouter(prefix='/admin', dependencies=[Depends(require_admin)])


@admin.get('/stats')
def stats(db: Session = Depends(get_db)):
    counts = {name: db.scalar(select(func.count(model.id))) or 0
              for name, model in [('users', User), ('documents', Document), ('analyses', Analysis)]}
    return counts


@admin.get('/users')
def users(db: Session = Depends(get_db)):
    return [{'id': u.id, 'email': u.email, 'role': u.role} for u in db.scalars(select(User).order_by(User.id))]


class RoleChange(BaseModel):
    role: str


@admin.patch('/users/{user_id}')
def change_role(user_id: int, data: RoleChange, admin_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if data.role not in ('user', 'admin'):
        raise HTTPException(422, 'Vai trò không hợp lệ')
    if user_id == admin_user.id:
        raise HTTPException(409, 'Không thể đổi vai trò của chính mình')
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, 'Không tìm thấy tài khoản')
    user.role = data.role
    db.commit()
    return {'id': user.id, 'role': user.role}


@admin.get('/documents')
def documents(page: int = Query(1, ge=1), q: str = Query('', max_length=200),
              analysis: str = 'all', db: Session = Depends(get_db)):
    if analysis not in ('all', 'saved', 'missing'):
        raise HTTPException(422, 'Bộ lọc không hợp lệ')
    filters = []
    if q.strip():
        term = q.strip()
        filters.append(or_(Document.title.contains(term, autoescape=True),
                           Document.authors.contains(term, autoescape=True),
                           Document.file_name.contains(term, autoescape=True)))
    if analysis == 'saved':
        filters.append(Document.analyses.any())
    elif analysis == 'missing':
        filters.append(~Document.analyses.any())
    rows = db.scalars(select(Document).where(*filters).order_by(Document.id.desc())
                      .offset((page-1)*10).limit(10)).all()
    items = [{'id': d.id, 'title': d.title, 'authors': d.authors,
              'publication_year': d.publication_year, 'source_url': d.source_url,
              'doi': d.doi, 'file_name': d.file_name,
              'review_status': d.review_status, 'uploaded_by': d.uploaded_by,
              'has_original': original_pdf(d) is not None,
              'has_analysis': bool(d.analyses)} for d in rows]
    return {'items': items, 'total': db.scalar(select(func.count(Document.id)).where(*filters)) or 0}


class DocumentChange(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    authors: str | None = Field(default=None, max_length=1000)
    publication_year: int | None = Field(default=None, ge=1000, le=2200)
    source_url: HttpUrl | None = None
    doi: str | None = Field(default=None, max_length=255)


@admin.patch('/documents/{document_id}')
def edit_document(document_id: int, data: DocumentChange, db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(404, 'Không tìm thấy bài báo')
    changes = data.model_dump(exclude_unset=True, mode='json')
    if 'title' in changes:
        if not changes['title'] or not changes['title'].strip():
            raise HTTPException(422, 'Tiêu đề không được để trống')
        changes['title'] = changes['title'].strip()
    for key, value in changes.items():
        setattr(doc, key, value)
    db.commit()
    return {'id': doc.id, 'title': doc.title}


@admin.get('/analyses')
def analyses(page: int = Query(1, ge=1), q: str = Query('', max_length=200),
             db: Session = Depends(get_db)):
    filters = [Document.title.contains(q.strip(), autoescape=True)] if q.strip() else []
    base = select(Analysis, Document).join(Document).where(*filters)
    rows = db.execute(base.order_by(Analysis.id.desc()).offset((page-1)*10).limit(10)).all()
    total = db.scalar(select(func.count(Analysis.id)).join(Document).where(*filters)) or 0
    return {'items': [{'id': a.id, 'document_id': d.id, 'title': d.title,
                       'model_name': a.model_name, 'created_at': a.created_at,
                       'result': json.loads(a.result_json)} for a, d in rows], 'total': total}


@admin.delete('/analyses/{analysis_id}')
def delete_analysis(analysis_id: int, db: Session = Depends(get_db)):
    row = db.get(Analysis, analysis_id)
    if not row:
        raise HTTPException(404, 'Không tìm thấy phân tích')
    db.delete(row)
    db.commit()
    return {'ok': True}


@admin.delete('/documents/{document_id}')
def delete_document(document_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(404, 'Không tìm thấy bài báo')
    chunk_ids = select(Chunk.id).where(Chunk.document_id == document_id)
    db.query(SearchResult).filter(SearchResult.chunk_id.in_(chunk_ids)).delete(synchronize_session=False)
    db.delete(doc)
    db.commit()
    return {'ok': True}
