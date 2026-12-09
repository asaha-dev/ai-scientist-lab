# Clinical knowledge graph

I am building a biomedical knowledge graph to find out whether structured, evidence-backed knowledge helps scientific reasoning: not only retrieval, but questions about mechanism, direction of effect and the strength of clinical evidence. The first bounded use case is EGFR signalling and treatment resistance in non-small cell lung cancer. The design is meant to carry over to other areas of biomedicine.

## What the graph represents

Every statement from a source becomes an `Assertion` node rather than a bare edge, so it can carry what an edge cannot: the original record, its source release, direction, sign and context.

```
(:Entity)<-[:SUBJECT]-(:Assertion {predicate, sign, context, source, release, record_id})-[:OBJECT]->(:Entity)
                                   |
                                   +-[:SUPPORTED_BY {record_id}]->(:Source {id: "name:release"})
```

Assertion ids are SHA-256 hashes of the full canonical row. Reloading the same release is therefore a no-op, while the same pair of entities asserted by two sources, or with opposite signs, stays as separate assertions. Contradictions are kept and can be queried, not resolved at load time. Molecular mechanism (SIGNOR, OmniPath) and clinical evidence (CIViC) use different predicates and are never merged. A path through signalling relationships is a hypothesis, not evidence of a treatment effect.

Genes and proteins are distinct entities, linked by HGNC `ENCODES` assertions. Identifiers are normalised conservatively, and nothing is merged on display names.

## Sources

| Source | Release | Licence | Role |
| --- | --- | --- | --- |
| HGNC | quarterly archive 2026-10-06 | CC0 | gene identifiers, gene to UniProt links |
| SIGNOR | Oct2026 | CC BY 4.0 | signed, directed, curated causal interactions |
| CIViC | monthly 01-Dec-2026 | CC0 | clinical evidence for cancer variants |
| OmniPath | web service snapshot 2026-12-09 | per original resource | integrated signalling interactions |

Release URLs, file sizes and SHA-256 checksums are pinned in `datasets/registry.json`. `scripts/fetch_sources.py` downloads into the shared data root and verifies against them. OmniPath carries over the licence of each resource it integrates, and some of those are non-commercial. Its web service's licence filter returned identical output for the academic and commercial settings, so OmniPath data stays local until each contributing resource is checked.

## What the first validation found

I ran each pinned release through the existing adapter (`validate_sources.py`):

- HGNC parsed completely, giving 20,377 gene to protein links.
- SIGNOR failed on its first record. Chemicals are written as database `ChEBI` with id `CHEBI:17747`, and the identifier normaliser rejects the doubled namespace.
- CIViC stopped after 3,436 of 5,030 evidence items. Functional evidence has no disease by design, and the adapter treated a disease as mandatory. A further 310 items have no Disease Ontology id.
- OmniPath parsed every row but mislabelled 53,646 complex endpoints (`COMPLEX:…`) as UniProt accessions, and its human query returned only directed interactions.

None of these are data errors; they are assumptions in the adapters that synthetic tests could not expose. The next step is to fix them with an explicit data-quality report per source, before any real records are loaded.

## Running

```bash
uv run python scripts/fetch_sources.py hgnc signor civic omnipath   # verify or fetch pinned files
uv run python projects/clinical-knowledge-graph/validate_sources.py # adapter report per source
uv run python projects/clinical-knowledge-graph/export_assertions.py hgnc 2026-10-06 hgnc_complete_set_2026-10-06.tsv
uv run python projects/clinical-knowledge-graph/load_graph.py processed/hgnc/2026-10-06/assertions.jsonl
```

Neo4j setup and the integration tests are described in `infra/README.md`. The queries in `queries/` cover an entity's immediate neighbourhood, conflicting signs and a source-restricted export; `explorer/` is a static Cytoscape viewer that currently shows a synthetic example.

## Limitations

So far only HGNC runs end to end on a real release. Its 20,377 assertions load into a local Neo4j as 40,539 entities, and loading the same release again changes nothing. The other three sources wait on the adapter fixes above, so there is no EGFR signalling or clinical subgraph yet. Patient-level data is out of scope; synthetic patient trajectories will be modelled separately. Nothing here is clinical guidance.
