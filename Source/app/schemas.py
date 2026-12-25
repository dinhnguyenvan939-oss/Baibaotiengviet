import math
from typing import Any

from pydantic import BaseModel, Field, HttpUrl, field_validator


class DocumentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    authors: str | None = Field(default=None, max_length=1000)
    publication_year: int | None = Field(default=None, ge=1000, le=2200)
    source_url: HttpUrl | None = None
    doi: str | None = Field(default=None, max_length=255)
    file_name: str | None = Field(default=None, max_length=255)


class DocumentEdit(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    authors: str | None = Field(default=None, max_length=1000)
    publication_year: int | None = Field(default=None, ge=1000, le=2200)
    source_url: HttpUrl | None = None
    doi: str | None = Field(default=None, max_length=255)


class ChunkCreate(BaseModel):
    chunk_index: int = Field(ge=0)
    page_number: int | None = Field(default=None, ge=1)
    text: str = Field(min_length=1)
    embedding: list[float] | None = None


class ChunkBatch(BaseModel):
    chunks: list[ChunkCreate] = Field(min_length=1, max_length=2000)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    embedding: list[float] = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)

    @field_validator("embedding")
    @classmethod
    def finite_embedding(cls, values: list[float]) -> list[float]:
        if not all(math.isfinite(value) for value in values):
            raise ValueError("Embedding chỉ được chứa số hữu hạn")
        return values


class AnalysisCreate(BaseModel):
    model_name: str = Field(min_length=1, max_length=200)
    result: dict[str, Any]

class TextSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    # None returns every matching paper; a limit remains available to API clients.
    top_k: int | None = Field(default=None, ge=1, le=10000)
