"""Local-only console. Run with uvicorn dashboard.app:app."""

import json
import os
import sqlite3
import time
from pathlib import Path
from urllib.request import Request, urlopen

from dashboard.server import page
from fastapi import FastAPI, HTTPException
from fastapi import Request as WebRequest
from fastapi.responses import HTMLResponse
from jinja2 import Environment, FileSystemLoader
from lab_storage import LocalStorage
from pydantic import BaseModel

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
templates = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"), autoescape=True
)
DATA = LocalStorage().state("home-ai-lab")
MODELS = {
    "local-gemma-ollama": ("Ollama", "General"),
    "local-gemma-lmstudio": ("LM Studio", "General"),
    "local-qwen-small": ("Ollama", "Classification"),
    "local-qwen-reasoning": ("Ollama", "Reasoning"),
    "local-embedding": ("LM Studio", "Embeddings"),
}


def request_json(url, payload=None, auth=False, timeout=5):
    headers = {"Content-Type": "application/json"}
    if auth:
        headers["Authorization"] = "Bearer " + os.environ["LITELLM_MASTER_KEY"]
    req = Request(
        url,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers=headers,
    )
    with urlopen(req, timeout=timeout) as response:
        return json.load(response)


@app.middleware("http")
async def local_only(request: WebRequest, call_next):
    if request.headers.get("host") not in {"localhost:8765", "127.0.0.1:8765"}:
        return HTMLResponse("Invalid host", status_code=403)
    if request.method == "POST" and request.headers.get("origin") not in {
        "http://localhost:8765",
        "http://127.0.0.1:8765",
    }:
        return HTMLResponse("Invalid origin", status_code=403)
    return await call_next(request)


def render(name, **kwargs):
    return HTMLResponse(templates.get_template(name).render(**kwargs))


@app.get("/")
def index():
    status = {}
    for name, url, auth in [
        ("Ollama", "http://127.0.0.1:11434/api/tags", False),
        ("LM Studio", "http://127.0.0.1:1234/v1/models", False),
        ("LiteLLM", "http://127.0.0.1:4000/v1/models", True),
    ]:
        try:
            request_json(url, auth=auth)
            status[name] = "Connected"
        except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            status[name] = "Unavailable"
    return render("console.html", view="models", models=MODELS, status=status)


@app.get("/playground")
def playground():
    return render("console.html", view="playground", models=MODELS)


@app.get("/benchmarks")
@app.get("/providers")
@app.get("/history")
def benchmarks(request: WebRequest):
    view = {"/benchmarks": "models", "/providers": "providers", "/history": "history"}[
        request.url.path
    ]
    return HTMLResponse(
        page(view)
        .replace('href="/"', 'href="/benchmarks"')
        .replace("<nav>", '<nav><a href="/">Console</a>')
    )


class Comparison(BaseModel):
    prompt: str
    models: list[str]


@app.post("/compare")
def compare(body: Comparison):
    if (
        not body.prompt.strip()
        or len(body.prompt) > 12000
        or not 1 <= len(body.models) <= 4
    ):
        raise HTTPException(400, "Invalid prompt or model selection")
    if any(m not in MODELS or m == "local-embedding" for m in body.models):
        raise HTTPException(400, "Only configured local chat models are allowed")
    results = []
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    with sqlite3.connect(DATA / "console.sqlite3") as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS executions (created REAL, model TEXT, latency_ms REAL, success INTEGER)"
        )
        for model in dict.fromkeys(body.models):
            start = time.perf_counter()
            try:
                response = request_json(
                    "http://127.0.0.1:4000/v1/chat/completions",
                    {
                        "model": model,
                        "messages": [{"role": "user", "content": body.prompt}],
                        "max_tokens": 256,
                        "temperature": 0,
                    },
                    auth=True,
                    timeout=180,
                )
                answer = response["choices"][0]["message"].get("content") or ""
                success = True
            except (
                OSError,
                ValueError,
                KeyError,
                IndexError,
                TypeError,
                AttributeError,
            ):
                answer = "Inference failed. Check the local gateway and provider logs."
                success = False
            ms = round((time.perf_counter() - start) * 1000)
            db.execute(
                "INSERT INTO executions VALUES (?, ?, ?, ?)",
                (time.time(), model, ms, int(success)),
            )
            results.append(
                {"model": model, "answer": answer, "ms": ms, "success": success}
            )
    return results
