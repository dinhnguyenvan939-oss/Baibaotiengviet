from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.db.base import Base
from app.db.session import engine
from app.models import Analysis, Chunk, Document, SearchQuery, SearchResult  # noqa: F401


@asynccontextmanager
async def lifespan(_: FastAPI):
    if engine is not None:
        Base.metadata.create_all(engine)  # Local MVP bootstrap; production deployments should use migrations.
    yield


app = FastAPI(title="Baibaotiengviet API", version="0.3.0", lifespan=lifespan)
app.include_router(router)
app.mount("/ui", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="ui")
