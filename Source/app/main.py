from contextlib import asynccontextmanager
from pathlib import Path
import os
from sqlalchemy import inspect, text

from fastapi import FastAPI, Depends
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.api.auth import auth, current_user
from app.api.admin import admin
from app.api.uploads import uploads
from app.models.user import User, LoginSession
from app.db.base import Base
from app.db.session import engine
from app.models import Analysis, Chunk, Document, SearchQuery, SearchResult  # noqa: F401


@asynccontextmanager
async def lifespan(_: FastAPI):
    if engine is not None:
        if inspect(engine).has_table('documents'):
            columns = {c['name'] for c in inspect(engine).get_columns('documents')}
            with engine.begin() as conn:
                if 'review_status' not in columns:
                    conn.execute(text("ALTER TABLE documents ADD review_status NVARCHAR(20) NOT NULL CONSTRAINT DF_documents_review_status DEFAULT 'approved'"))
                if 'uploaded_by' not in columns:
                    conn.execute(text("ALTER TABLE documents ADD uploaded_by INT NULL"))
                conn.execute(text("UPDATE documents SET review_status = 'approved' WHERE review_status = 'pending'"))
        if inspect(engine).has_table('users') and 'role' not in {c['name'] for c in inspect(engine).get_columns('users')}:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE users ADD role VARCHAR(20) NOT NULL CONSTRAINT DF_users_role DEFAULT 'user'"))
        Base.metadata.create_all(engine)  # Local MVP bootstrap; production deployments should use migrations.
        email = os.getenv('ADMIN_EMAIL', '').strip().lower()
        if email:
            with engine.begin() as conn:
                conn.execute(text("UPDATE users SET role = 'admin' WHERE email = :email"), {'email': email})
    yield


app = FastAPI(title="Baibaotiengviet API", version="0.3.0", lifespan=lifespan)
app.include_router(auth)
app.include_router(admin)
app.include_router(uploads)
app.include_router(router, dependencies=[Depends(current_user)])
app.mount("/ui", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="ui")
