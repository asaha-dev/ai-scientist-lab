# Home AI Lab

Local inference, routing and model benchmarking using Ollama, LM Studio and LiteLLM. The console binds to loopback; do not expose it to the network.

Run from this directory in an isolated environment (Python 3.12):

```bash
uv run --no-project --with 'litellm[proxy]' litellm --config gateway/config.yaml --host 127.0.0.1 --port 4000
uv run --project ../.. python gateway/llm_router.py 'Summarize this synthetic report'
uv run --project ../.. python benchmarks/run.py --models qwen2.5:1.5b --limit 10
uv run --project ../.. python benchmarks/lmstudio.py --model gemma-3-4b-it --limit 10
uv run --project ../.. --with fastapi --with uvicorn --with jinja2 uvicorn dashboard.app:app --host 127.0.0.1 --port 8765
```

Set `LITELLM_MASTER_KEY` in the local environment for the gateway and its clients; never commit it. Start the model providers separately. Set `LAB_DATA_ROOT` to an absolute external storage root. Benchmark CSVs live in `results/inference-benchmarks/` and console metadata in `state/home-ai-lab/` under that root. The shared `lab_storage` package resolves both paths. The standalone benchmark dashboard (`python dashboard/server.py`) is an alternative to the FastAPI console, not a concurrent service.

The imported implementation has not yet been runtime-validated in this repository. Dependencies in the commands above are not pinned; a locked environment and integration tests remain to be established.
