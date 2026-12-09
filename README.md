# AI Scientist Lab

A personal research monorepo for exploring AI systems, foundation models and computational biology through reproducible experiments and scientific applications. Everything here is built from public data, public models and published literature; it contains no employer data, methods or assessments.

## Goals

- Understand model architectures, training, inference and evaluation through implementation.
- Explore knowledge representation, retrieval, biological modeling and scientific reasoning.
- Build reusable data and compute infrastructure for reproducible research.
- Keep scientific implementations portable across local machines and cloud environments.

## What is here

| Path | What it is |
| --- | --- |
| [experiments/tokenization](experiments/tokenization/) | How BPE tokenizers split biomedical terms (notebooks) |
| [experiments/model-serving](experiments/model-serving/) | Running and serving small open-weight models locally |
| [experiments/bio-rl](experiments/bio-rl/) | SFT and GRPO post-training of a small model on public medical multiple-choice QA |
| [experiments/causal-treatment-effects](experiments/causal-treatment-effects/) | Synthetic cohort with known treatment effects, for testing CATE estimators |
| [projects/biotech-landscape](projects/biotech-landscape/) | Independent study of publicly reported AI activity in biomedical research and industry: publications, partnerships, compute and regulation, each fact cited |
| [projects/clinical-knowledge-graph](projects/clinical-knowledge-graph/) | Evidence-backed molecular and clinical assertions in Neo4j, with a static explorer |
| [projects/research-radar](projects/research-radar/) | Weekly literature and release monitor with a review app |
| [packages/](packages/) | Shared libraries: `lab_storage` (data root), `lab_datasets` (GDC/TCGA), `lab_biomedical` (SIGNOR, OmniPath, CIViC, HGNC adapters) |
| [datasets/](datasets/) | Dataset catalog, pinned registry, sources and project dependencies |
| `data/` | Shared local datasets, databases, results and checkpoints (Git-ignored) |
| [infra/](infra/), [configs/](configs/), [scripts/](scripts/), [docs/](docs/) | Local infrastructure, configuration examples, bootstrap and ingestion scripts, documentation |

## How it fits together

```text
              datasets/catalog.json ── registry.json (pinned revisions + sha256)
                         │
experiments/* ─┐         ▼
projects/*  ───┼──► lab_storage ──► data/  raw/ processed/ databases/ results/ checkpoints/
packages/*  ───┘   (LAB_DATA_ROOT overrides the location)
```

Environments: the root uv workspace (Python 3.12, one `uv.lock`) holds the shared packages and `biotech-landscape`. Experiments whose dependencies would conflict keep their own `pyproject.toml` and `uv.lock` (`experiments/bio-rl`, `projects/research-radar`); bio-rl still uses `lab_storage` as a path dependency so its data lands in the shared root.

## Design principles

Local-first, cloud-ready. Keep datasets, weights and checkpoints in the shared repository-root `data/` directory, outside Git version control; identify them by version and checksum. Resolve paths relative to the repository root; optionally override with `LAB_DATA_ROOT`. Separate scientific logic from storage, model serving and compute through explicit interfaces. Use independently reproducible environments when dependencies conflict. Prefer open tools and appropriately licensed data.

## Running the checks

```bash
uv sync --all-packages
uv run --all-packages pytest tests projects/biotech-landscape/tests
uv run ruff check packages tests projects/biotech-landscape

(cd experiments/bio-rl && uv sync && uv run pytest -q && uv run ruff check . && uv run mypy src)
(cd projects/research-radar && uv sync && uv run pytest -q && uv run ruff check .)
```

CI runs the same commands with `--locked`, then starts Neo4j from `infra/local/compose.yaml` and checks connectivity. Current state, verification results and next steps are in [STATUS.md](STATUS.md).

## Licence

Code is under the [MIT licence](LICENSE). Curated data and generated pages in `projects/biotech-landscape` are under CC BY 4.0 (see that project's README). Third-party datasets are not redistributed here; they are downloaded into `data/` under their own licences, recorded in `datasets/catalog.json` and `datasets/registry.json`.
