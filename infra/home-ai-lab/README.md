# Home AI Lab

Local inference, routing and model benchmarking using Ollama, LM Studio and LiteLLM. The console binds to loopback; do not expose it to the network.

Run from this directory (Python 3.12). LiteLLM runs through `uvx`, in its own environment, because its dependencies conflict with the workspace's:

```bash
uvx --python 3.12 --from 'litellm[proxy]' litellm --config gateway/config.yaml --host 127.0.0.1 --port 4000
uv run --project ../.. python gateway/llm_router.py 'Summarize this synthetic report'
uv run --project ../.. python benchmarks/run.py --models qwen2.5:1.5b --limit 10
uv run --project ../.. python benchmarks/lmstudio.py --model gemma-3-4b-it --limit 10
uv run --project ../.. uvicorn dashboard.app:app --host 127.0.0.1 --port 8765
```

Set `LITELLM_MASTER_KEY` in the local environment for the gateway and its clients; never commit it. Start the model providers separately. Set `LAB_DATA_ROOT` to an absolute external storage root. Benchmark CSVs live in `results/inference-benchmarks/` and console metadata in `state/home-ai-lab/` under that root. The shared `lab_storage` package resolves both paths. The standalone benchmark dashboard (`python dashboard/server.py`) is an alternative to the FastAPI console, not a concurrent service.

`tests/test_home_ai_lab.py` covers routing policy, classifier fallback, console request checks and persistence with faked providers. On 2026-12-26 the gateway, router, both benchmark runners and every console page also ran against local Ollama and LM Studio. If the classifier fails or returns invalid output, the router falls back to `local-gemma-ollama`; if a provider is down, the console records a failed run. The LiteLLM version is not pinned.
