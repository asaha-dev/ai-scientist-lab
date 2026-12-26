"""Local-only Ollama benchmark. Run with Python 3.11+."""

import argparse
import csv
import json
import statistics
import time
from pathlib import Path
from urllib.request import Request, urlopen

from lab_storage import LocalStorage

BASE = "http://127.0.0.1:11434"
TASKS = {
    "SUMMARIZATION": ["Summarize", "Condense", "Write a short overview of", "Recap"],
    "EXTRACTION": [
        "Extract all dates from",
        "List named entities in",
        "Find all email addresses in",
        "Extract numerical values from",
    ],
    "REASONING": [
        "Identify contradictions in",
        "Infer causes from",
        "Compare the evidence in",
        "Evaluate competing hypotheses in",
    ],
    "CODING": [
        "Write Python code to parse",
        "Implement a parser for",
        "Debug a program that reads",
        "Write unit tests for a parser of",
    ],
    "CONVERSATION": [
        "Chat casually about",
        "Tell me a joke about",
        "Have a friendly discussion about",
        "Ask me how I feel about",
    ],
}
TOPICS = [
    "a fictional weather report",
    "a synthetic experiment report",
    "a sample recipe",
    "an invented travel diary",
    "a fictional robot manual",
]


def api(path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = Request(BASE + path, data=data, headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=300) as response:
        return json.load(response)


def cases():
    for label, verbs in TASKS.items():
        for verb in verbs:
            for topic in TOPICS:
                yield label, f"{verb} {topic}."


def generate(model, prompt, cold=False, max_tokens=32):
    if cold:
        api("/api/generate", {"model": model, "keep_alive": 0})
    start = time.perf_counter()
    result = api(
        "/api/generate",
        {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "keep_alive": "10m",
            "options": {
                "temperature": 0,
                "seed": 42,
                "num_ctx": 4096,
                "num_predict": max_tokens,
            },
        },
    )
    elapsed = time.perf_counter() - start
    loaded = next(
        (m for m in api("/api/ps").get("models", []) if m["name"] == model), {}
    )
    count = result.get("eval_count", 0)
    duration = result.get("eval_duration", 0)
    return result["response"].strip(), {
        "wall_ms": round(elapsed * 1000, 2),
        "load_ms": result.get("load_duration", 0) / 1e6,
        "prompt_ms": result.get("prompt_eval_duration", 0) / 1e6,
        "tokens": count,
        "tokens_per_second": count * 1e9 / duration if duration else 0,
        "memory_bytes": loaded.get("size"),
        "vram_bytes": loaded.get("size_vram"),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--models", nargs="+", default=["qwen2.5:1.5b", "gemma3:4b", "qwen3:4b"]
    )
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument(
        "--output",
        type=Path,
        default=LocalStorage().path("results/inference-benchmarks"),
    )
    args = parser.parse_args()
    output = args.output.resolve()
    repo = Path(__file__).resolve().parents[1]
    if output == repo or repo in output.parents:
        parser.error("Output must be outside the repository")
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    for model in args.models:
        for i, (expected, task) in enumerate(list(cases())[: args.limit]):
            prompt = (
                "Classify into one category: "
                + ", ".join(TASKS)
                + ". Return only the category name. Task: "
                + task
            )
            answer, metrics = generate(model, prompt, cold=(i == 0))
            rows.append(
                {
                    "model": model,
                    "case": i,
                    "expected": expected,
                    "correct": answer == expected,
                    "cold": i == 0,
                    **metrics,
                }
            )
        subset = [r for r in rows if r["model"] == model]
        print(
            model,
            "accuracy:",
            statistics.mean(r["correct"] for r in subset),
            "median ms:",
            statistics.median(r["wall_ms"] for r in subset),
        )
    if rows:
        path = output / f"routing-{time.time_ns()}.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(path)


if __name__ == "__main__":
    main()
