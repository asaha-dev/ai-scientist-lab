# Research radar

A weekly literature and release monitor. It pulls new items from arXiv, PubMed, Semantic Scholar, GitHub organisations and RSS feeds, groups them into research axes defined in `config.yaml`, drops anything already seen, filters by keyword, and appends the survivors to `store/candidates.json` for review in a small Streamlit app.

```text
config.yaml ──► run.py ──► fetchers/* ──► pipeline/dedup ──► pipeline/filter ──► store/candidates.json
                                                                                     │
                                                              review.py (Streamlit) ◄┘
```

## Running

It keeps its own locked environment (`pyproject.toml` + `uv.lock`; it is not a member of the root uv workspace):

```bash
cd projects/research-radar
uv sync
uv run python run.py              # fetch and append candidates
uv run streamlit run review.py    # review by axis
uv run pytest -q && uv run ruff check .
```

Optional environment variables, read from the environment only: `GITHUB_TOKEN` raises the GitHub API rate limit, and `PUBMED_EMAIL` is the contact address NCBI asks E-utilities clients to send.

## Data

`store/candidates.json` and `store/seen.json` are generated and Git-ignored. Delete them to start fresh.

## Status and limitations

Migrated into the monorepo with a locked environment, lint fixes and a contact address read from the environment instead of the code. Tests cover the pure pipeline (deduplication, keyword filtering); the fetchers call live APIs and are not yet tested, which would need the HTTP boundary mocked. Candidates could later move to the shared `data/` root via `lab_storage`.
