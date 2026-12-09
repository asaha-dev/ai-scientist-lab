# Research radar

A weekly literature and release monitor. It pulls new items from arXiv, PubMed, Semantic Scholar, GitHub organisations and RSS feeds, groups them into research axes defined in `config.yaml`, drops anything already seen, filters by keyword, and appends the survivors to `store/candidates.json` for review in a small Streamlit app.

```text
config.yaml ──► run.py ──► fetchers/* ──► pipeline/dedup ──► pipeline/filter ──► store/candidates.json
                                                                                     │
                                                              review.py (Streamlit) ◄┘
```

## Running

It keeps its own environment (it is not a member of the root uv workspace):

```bash
cd projects/research-radar
uv venv && uv pip install -r requirements.txt
uv run python run.py              # fetch and append candidates
uv run streamlit run review.py    # review by axis
```

`GITHUB_TOKEN` is optional and raises the GitHub API rate limit; it is read from the environment only.

## Data

`store/candidates.json` and `store/seen.json` are generated and Git-ignored. Delete them to start fresh.

## Status and limitations

Migrated into the monorepo unchanged. No tests yet; the fetchers call live APIs, so tests should mock the HTTP boundary. Candidates could later move to the shared `data/` root via `lab_storage`.
