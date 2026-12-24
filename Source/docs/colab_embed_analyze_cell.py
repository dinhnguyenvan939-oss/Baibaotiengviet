# Copy this entire file into one Google Colab code cell.
# Create Colab Secrets named NGROK_AUTHTOKEN and BGE_API_TOKEN first.

import hmac
import json
import socket
import threading
import time
import urllib.request

import torch
import uvicorn
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from google.colab import userdata
from pyngrok import conf, ngrok
from FlagEmbedding import BGEM3FlagModel
from transformers import AutoModelForCausalLM, AutoTokenizer

NGROK_AUTHTOKEN = userdata.get("NGROK_AUTHTOKEN")
BGE_API_TOKEN = userdata.get("BGE_API_TOKEN")
if not NGROK_AUTHTOKEN or not BGE_API_TOKEN:
    raise RuntimeError("Add NGROK_AUTHTOKEN and BGE_API_TOKEN in Colab Secrets and allow notebook access.")

# Use a dedicated config path to avoid an older default ngrok configuration.
ngrok_config = conf.PyngrokConfig(config_path="/tmp/papertrail-ngrok.yml")
ngrok.set_auth_token(NGROK_AUTHTOKEN, pyngrok_config=ngrok_config)

device = "cuda" if torch.cuda.is_available() else "cpu"
print("Loading BGE-M3 and Qwen on", device)
bge_model = BGEM3FlagModel("BAAI/bge-m3", use_fp16=(device == "cuda"))
qwen_name = "Qwen/Qwen2.5-3B-Instruct" if device == "cuda" else "Qwen/Qwen2.5-0.5B-Instruct"
qwen_tokenizer = AutoTokenizer.from_pretrained(qwen_name)
qwen_model = AutoModelForCausalLM.from_pretrained(
    qwen_name,
    torch_dtype=torch.float16 if device == "cuda" else torch.float32,
    device_map="auto",
)

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

class EmbedRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)

class AnalyzeRequest(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    chunks: list[dict] = Field(min_length=1, max_length=40)

def require_token(authorization: str | None) -> None:
    if not authorization or not hmac.compare_digest(authorization, f"Bearer {BGE_API_TOKEN}"):
        raise HTTPException(status_code=401, detail="Unauthorized")

@app.get("/health")
def health():
    return {"status": "ok", "embed": True, "analyze": True, "device": device, "qwen_model": qwen_name}

@app.post("/embed")
def embed(payload: EmbedRequest, authorization: str | None = Header(default=None)):
    require_token(authorization)
    encoded = bge_model.encode(
        [payload.query], batch_size=1, max_length=512,
        return_dense=True, return_sparse=False, return_colbert_vecs=False,
    )
    return {"embedding": encoded["dense_vecs"][0].tolist()}

@app.post("/analyze")
def analyze(payload: AnalyzeRequest, authorization: str | None = Header(default=None)):
    require_token(authorization)
    source = "\n\n".join(
        f"[chunk_index={chunk['chunk_index']} page={chunk.get('page_number')}] {chunk['text'][:1000]}"
        for chunk in payload.chunks
    )
    messages = [
        {
            "role": "system",
            "content": (
                "Phân tích bài báo bằng tiếng Việt, chỉ dựa trên nguồn được cung cấp. "
                "Trả về JSON hợp lệ gồm summary, research_problem, method, data_or_subject, "
                "key_findings (mảng chuỗi), limitations (mảng chuỗi), relevance_to_idea, "
                "evidence (mảng object claim, quote, chunk_index, page_number). "
                "Mỗi dẫn chứng phải trích ngắn, đúng nguyên văn và đúng trang/chunk. "
                "Nếu không có thông tin, ghi Không tìm thấy trong bài."
            ),
        },
        {"role": "user", "content": f"Tiêu đề: {payload.title}\nNguồn theo trang:\n{source}"},
    ]
    prompt = qwen_tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = qwen_tokenizer(prompt, return_tensors="pt").to(qwen_model.device)
    with torch.inference_mode():
        output = qwen_model.generate(**inputs, max_new_tokens=400, do_sample=False)
    generated = output[0, inputs["input_ids"].shape[1]:]
    raw = qwen_tokenizer.decode(generated, skip_special_tokens=True)
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end <= start:
        raise HTTPException(status_code=502, detail="Qwen did not return valid JSON.")
    try:
        return json.loads(raw[start:end + 1])
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail="Could not parse Qwen JSON.") from exc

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
    raise RuntimeError("Colab FastAPI service did not start.")

tunnel = ngrok.connect(port, "http", pyngrok_config=ngrok_config)
BGE_COLAB_URL = tunnel.public_url.replace("http://", "https://", 1)
print("Service ready:", BGE_COLAB_URL)
print("Device:", device, "| Qwen:", qwen_name)
