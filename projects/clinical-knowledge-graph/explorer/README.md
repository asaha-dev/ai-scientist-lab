# Static graph explorer

From this directory run python -m http.server 8000 and open http://localhost:8000. The demo is synthetic. Cytoscape.js is pinned to 3.30.4 via CDN, so internet access is required unless vendored. Search and filters operate on the loaded graph only; double-tap a node to reveal its immediate loaded neighborhood. No live Neo4j queries.

From repository root use uv run python projects/clinical-knowledge-graph/export_explorer.py processed/signor/RELEASE/assertions.jsonl results/graph.json --limit 500, then open the JSON using the file input. Only publish reviewed, redistributable public biomedical data. Never export patient records. Blog deployment is separate and not performed here.
