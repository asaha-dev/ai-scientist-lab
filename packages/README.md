# Shared packages

Reusable libraries with explicit interfaces and independent tests. Each data product has one owning package; `datasets/registry.json` records the contract (storage, schema, releases, redistribution and consumers).

| Package | Owns |
| --- | --- |
| `lab_storage` | the `LAB_DATA_ROOT` layout and SQLite backups |
| `lab_datasets` | registered file acquisition with checksum verification, and the HTTP client used by every source adapter (timeouts, bounded retries, rate limits) |
| `lab_biomedical` | molecular entities, biological assertions and clinical evidence from HGNC, SIGNOR, CIViC and OmniPath; the knowledge-graph loader and read access |
| `lab_publications` | publications: canonical identifiers, deduplicated store, embeddings index, and Europe PMC, OpenAlex, PubMed, arXiv and Semantic Scholar adapters |
| `lab_releases` | technology releases from GitHub and RSS feeds |
| `lab_industry` | curated organisations, deals, assets, compute and regulatory events |

Publications are deduplicated on exact identifiers only (DOI, PMID, PMCID, arXiv, OpenAlex, Semantic Scholar, Europe PMC). When a record's identifiers point at two existing publications, the store reports a conflict instead of merging them; titles are never used to merge.

Extract shared functionality from working experiments rather than introducing speculative abstractions.
