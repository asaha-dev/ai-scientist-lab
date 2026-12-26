# Static graph explorer

A read-only Cytoscape view of a bounded export in two layers. Molecular edges are single source assertions, coloured by sign (green activating, red inhibitory with a flat head, grey unsigned). Clinical edges (`--clinical`) are projections of CIViC evidence for each profile and therapy (teal response, orange resistance), reached from the focus gene through dotted variant and profile links; excluded variants (`AND NOT …`) are never followed. Dashed lines mark pairs with opposite sign or significance. Filters cover layer, source release, relationship, sign, species (molecular records only) and conflicts; selecting an edge shows mechanism, residue, species, BTO cell and tissue context, PubMed links and the source record. There are no live Neo4j queries. Cytoscape.js 3.30.4 loads from a CDN, so the page needs network access unless it is vendored.

Export a neighbourhood from processed releases (run `export_assertions.py` first). The exporter only accepts releases pinned in `datasets/registry.json` with redistribution permitted, refuses OmniPath, and embeds each source's licence and citation. With `--crosswalk`, a CIViC therapy and its SAME_AS molecular drug are drawn as one node when both are in the export (the node lists the CIViC therapy under "Same drug in CIViC"); the graph keeps both entities and the link:

```bash
uv run python projects/biomedical-knowledge-graph/export_explorer.py \
  results/biomedical-knowledge-graph/explorer/egfr.json \
  --input processed/signor/Oct2026 --input processed/hgnc/2026-10-06 \
  --clinical processed/civic/01-Dec-2026 \
  --crosswalk processed/drug-crosswalk/2026-12-24 \
  --focus UniProt:P00533 --focus HGNC:3236
```

To view it, link the export folder into the explorer once (the link is Git-ignored) and serve only this folder, bound to localhost:

```bash
ln -sfn "$LAB_DATA_ROOT/results/biomedical-knowledge-graph/explorer" projects/biomedical-knowledge-graph/explorer/local
python3 -m http.server 8000 --bind 127.0.0.1 --directory projects/biomedical-knowledge-graph/explorer
```

Then open `http://localhost:8000/?data=local/egfr.json`. Without `?data=` the page shows the synthetic demo; any JSON can also be opened with the file input. `?data=` accepts only a relative path on the same server.

Imported text is set as text only, and links are built only from identifiers that match strict patterns (PubMed, UniProt, HGNC, ChEBI, CIViC evidence). Selection is by identifier, so complexes that contain the focus entity are not included. Publishing the view (for example on a blog) is a separate, reviewed step: SIGNOR requires attribution under CC BY 4.0, which the page's sources list provides. Never export patient records.
