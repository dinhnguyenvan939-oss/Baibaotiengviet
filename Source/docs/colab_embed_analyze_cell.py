# Copy this whole cell into Google Colab. It runs only BGE-M3 for search vectors.
# Article analysis is handled by Gemini in the local Papertrail app.

import hmac
import socket
import threading
import time
import urllib.request
from pathlib import Path

import torch
import uvicorn
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from google.colab import userdata
from pyngrok import conf, ngrok
from FlagEmbedding import BGEM3FlagModel

NGROK_AUTHTOKEN = userdata.get("NGROK_AUTHTOKEN")
BGE_API_TOKEN = userdata.get("BGE_API_TOKEN")
if not NGROK_AUTHTOKEN or not BGE_API_TOKEN:
    raise RuntimeError("Add NGROK_AUTHTOKEN and BGE_API_TOKEN in Colab Secrets and allow notebook access.")

device = "cuda" if torch.cuda.is_available() else "cpu"
print("Loading BGE-M3 on", device)
bge_model = BGEM3FlagModel("BAAI/bge-m3", use_fp16=(device == "cuda"))

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

class EmbedRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)

def require_token(authorization: str | None) -> None:
    expected = f"Bearer {BGE_API_TOKEN}"
    if not authorization or not hmac.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")

@app.get("/health")
def health():
    return {"status": "ok", "embed": True, "device": device}

@app.post("/embed")
def embed(payload: EmbedRequest, authorization: str | None = Header(default=None)):
    require_token(authorization)
    encoded = bge_model.encode(
        [payload.query], batch_size=1, max_length=512,
        return_dense=True, return_sparse=False, return_colbert_vecs=False,
    )
    return {"embedding": encoded["dense_vecs"][0].tolist()}

with socket.socket() as port_socket:
    port_socket.bind(("0.0.0.0", 0))
    port = port_socket.getsockname()[1]

def run_server():
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="warning")

threading.Thread(target=run_server, daemon=True).start()
for _ in range(30):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2):
            break
    except Exception:
        time.sleep(1)
else:
    raise RuntimeError("Colab BGE-M3 service did not start.")

# Use a dedicated ngrok config and replace a stale token only when needed.
ngrok_config_path = Path("/tmp/papertrail-ngrok.yml")
if ngrok_config_path.exists() and NGROK_AUTHTOKEN not in ngrok_config_path.read_text(errors="ignore"):
    ngrok_config_path.unlink()
ngrok_config = conf.PyngrokConfig(config_path=str(ngrok_config_path))
if not ngrok_config_path.exists():
    ngrok.set_auth_token(NGROK_AUTHTOKEN, pyngrok_config=ngrok_config)
ngrok.kill(pyngrok_config=ngrok_config)
tunnel = ngrok.connect(port, "http", pyngrok_config=ngrok_config)
BGE_COLAB_URL = tunnel.public_url.replace("http://", "https://", 1)

print("BGE-M3 search service ready:", BGE_COLAB_URL)
print("Device:", device)
