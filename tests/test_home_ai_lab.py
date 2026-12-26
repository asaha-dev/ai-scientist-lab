"""Offline tests for infra/home-ai-lab; providers and the gateway are faked."""

import importlib
import io
import json
import sqlite3
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

HOME = Path(__file__).resolve().parents[1] / "infra/home-ai-lab"
ORIGIN = "http://127.0.0.1:8765"


@pytest.fixture
def load(monkeypatch, tmp_path):
    monkeypatch.setenv("LAB_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("LITELLM_MASTER_KEY", "test-key")
    monkeypatch.syspath_prepend(str(HOME))
    return importlib.import_module


def reply(content):
    body = {"choices": [{"message": {"content": content}}]}
    return lambda *_a, **_k: io.BytesIO(json.dumps(body).encode())


@pytest.mark.parametrize(
    ("task", "complexity", "model"),
    [
        ("classification", "low", "local-qwen-small"),
        ("classification", "high", "local-gemma-ollama"),
        ("embedding", "low", "local-embedding"),
        ("summarization", "low", "local-gemma-ollama"),
    ],
)
def test_router_policy(load, monkeypatch, task, complexity, model):
    router = load("gateway.llm_router")
    answer = {"task": task, "complexity": complexity, "requires_tools": False}
    monkeypatch.setattr(router, "urlopen", reply(f"```json\n{json.dumps(answer)}\n```"))
    decision = router.classify("text")
    assert decision["model"] == model
    assert not decision["classifier_failed"]


@pytest.mark.parametrize("content", ["not json", "[]", '{"task": "delete"}'])
def test_router_falls_back_on_invalid_output(load, monkeypatch, content):
    router = load("gateway.llm_router")
    monkeypatch.setattr(router, "urlopen", reply(content))
    decision = router.classify("text")
    assert decision["classifier_failed"]
    assert decision["model"] == "local-gemma-ollama"


def test_gateway_is_loopback_only_and_matches_the_console(load):
    config = yaml.safe_load((HOME / "gateway/config.yaml").read_text())
    models = {m["model_name"]: m["litellm_params"] for m in config["model_list"]}
    assert set(models) == set(load("dashboard.app").MODELS)
    assert all(p["api_base"].startswith("http://127.0.0.1:") for p in models.values())


def test_console_records_runs_and_rejects_foreign_requests(load, monkeypatch, tmp_path):
    console = load("dashboard.app")
    monkeypatch.setattr(console, "DATA", tmp_path / "state")

    def answer(url, payload=None, **_kwargs):
        if payload["model"] == "local-qwen-small":
            raise OSError("provider down")
        return {"choices": [{"message": {"content": "OK"}}]}

    monkeypatch.setattr(console, "request_json", answer)
    client = TestClient(console.app, base_url=ORIGIN)
    body = {"prompt": "hi", "models": ["local-gemma-ollama", "local-qwen-small"]}
    results = client.post("/compare", json=body, headers={"Origin": ORIGIN}).json()
    assert [r["success"] for r in results] == [True, False]
    with sqlite3.connect(tmp_path / "state/console.sqlite3") as db:
        rows = db.execute("SELECT model, success FROM executions").fetchall()
    assert rows == [("local-gemma-ollama", 1), ("local-qwen-small", 0)]
    bad_origin = {"Origin": "http://evil.example"}
    assert client.post("/compare", json=body, headers=bad_origin).status_code == 403
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 403


def test_benchmark_history_reads_the_shared_results(load, monkeypatch, tmp_path):
    server = load("dashboard.server")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    assert "No completed benchmark runs yet" in server.page("history")
    (tmp_path / "routing-1.csv").write_text(
        "model,case,expected,correct,cold,wall_ms,tokens_per_second,"
        "memory_bytes,vram_bytes\nqwen,0,CODING,True,False,12,30,,\n"
    )
    assert "qwen" in server.page("history")
