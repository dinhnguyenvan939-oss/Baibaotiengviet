# Papertrail API

FastAPI MVP for a Vietnamese research-paper workspace. It stores paper metadata, page-aware text chunks, and Gemini analyses in SQL Server; the web UI supports library browsing, related-paper search, and paper details.

## Run locally on Windows

From this directory, create `.venv`, install `requirements.txt`, copy `.env.example` to `.env`, and set `DATABASE_URL` for your SQL Server. Then start:

```powershell
uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000/ui/> for the UI and <http://127.0.0.1:8000/docs> for Swagger. The full setup, Colab service, paper import, and troubleshooting steps are in [`docs/Huong_dan_chay.md`](docs/Huong_dan_chay.md).

## Project layout

- `app/api`: HTTP endpoints.
- `app/models`, `app/db`: SQLAlchemy models and SQL Server setup.
- `app/services`: BGE-M3 search and Gemini analysis integration.
- `app/static`: web UI.
- `database`: SQL schema and migration scripts.
- `scripts`: PDF text extraction and chunk import utilities.
- `docs`: setup and Colab integration instructions.

## Search behavior

When most stored chunks have embeddings, search uses BGE-M3 cosine similarity. Until then, the API falls back to keyword matching over stored titles and chunk text so newly imported papers are still searchable. Colab must stay connected for BGE-M3 query embeddings; Gemini analysis uses the API key configured in `.env`.

Do not commit `.env`, API tokens, private PDFs, or local runtime files.
