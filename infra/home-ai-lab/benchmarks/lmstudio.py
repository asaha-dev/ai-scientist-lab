"""Run the existing routing cases against LM Studio only."""

import argparse
import csv
import statistics
import time

import run
from lab_storage import LocalStorage


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--limit", type=int, default=100)
    args = p.parse_args()
    run.BASE = "http://127.0.0.1:1234"
    rows = []
    for i, (expected, task) in enumerate(list(run.cases())[: args.limit]):
        prompt = (
            "Classify into one category: "
            + ", ".join(run.TASKS)
            + ". Return only the category name. Task: "
            + task
        )
        start = time.perf_counter()
        result = run.api(
            "/v1/chat/completions",
            {
                "model": args.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
                "seed": 42,
                "max_tokens": 32,
                "stream": False,
            },
        )
        elapsed = time.perf_counter() - start
        answer = (result["choices"][0]["message"].get("content") or "").strip()
        count = result.get("usage", {}).get("completion_tokens", 0)
        rows.append(
            {
                "model": "LM Studio / " + args.model,
                "case": i,
                "expected": expected,
                "correct": answer == expected,
                "cold": False,
                "wall_ms": round(elapsed * 1000, 2),
                "load_ms": "",
                "prompt_ms": "",
                "tokens": count,
                "tokens_per_second": 0,
                "memory_bytes": "",
                "vram_bytes": "",
            }
        )
        if (i + 1) % 10 == 0:
            print(f"{i + 1} tests completed", flush=True)
    if rows:
        output = LocalStorage().path("results/inference-benchmarks")
        output.mkdir(parents=True, exist_ok=True)
        path = output / f"routing-{time.time_ns()}.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(
            "Accuracy:",
            statistics.mean(r["correct"] for r in rows),
            "median ms:",
            statistics.median(r["wall_ms"] for r in rows),
        )
        print(path)


if __name__ == "__main__":
    main()
