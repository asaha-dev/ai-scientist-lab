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

## What real releases revealed

Running each pinned release through the original adapters showed that the synthetic tests had hidden their assumptions:

- SIGNOR failed on its first record. Chemicals arrive as database `ChEBI` with id `CHEBI:17747`, and the identifier normaliser rejected the doubled namespace.
- CIViC stopped after 3,436 of 5,030 evidence items. Functional evidence has no disease by design, and the adapter treated a disease as mandatory.
- OmniPath parsed every row but turned 53,646 complex endpoints (`COMPLEX:…`) into UniProt accessions.

HGNC and SIGNOR are now normalised and profiled (`quality_report.py`):

- **HGNC (2026-10-06).** 45,233 approved loci give 20,377 gene to protein links. No accession is malformed, but 71 UniProt entries are shared by several genes, including readthrough loci and paralogues with identical products (not yet counted by cause). A further 1,012 pseudogene, lncRNA, immunoglobulin and T-cell receptor loci carry UniProt ids. The graph keeps every link, records the locus type on it, and never resolves a protein to a single gene.
- **SIGNOR (Oct2026).** 43,711 of 43,727 records become assertions. The 16 rejects are 10 PubChem substance ids filed under ChEBI and 6 records with an empty required field. 77% of assertions are human, 13% carry no species, and the rest come from mouse, rat and primate cell lines; species, BTO cell and tissue context, mechanism, residue, directness and PubMed ids are queryable on every assertion. 98% cite PubMed; the remainder cite NCBI Bookshelf or nothing more specific than "Other". All but 60 of the 8,290 proteins map to an HGNC gene; the exceptions I have looked at (accessions such as P03186) look like viral proteins, which I have not yet checked systematically.

The first EGFR-centred queries already show why contradictions must be kept. SIGNOR has 308 assertions on EGFR (P00533), 178 activating and 122 inhibitory, and 263 entity pairs across the release carry opposite signs. For USP8 → EGFR the records separate cleanly by mechanism: deubiquitination stabilises the receptor, while a distinct destabilisation record runs the other way. For PTPRG → EGFR both signs share the same mechanism and lack species annotation, so resolving them needs the papers rather than the graph.

## Running

```bash
uv run python scripts/fetch_sources.py hgnc signor civic omnipath   # verify or fetch pinned files
uv run python projects/clinical-knowledge-graph/validate_sources.py # adapter report per source
uv run python projects/clinical-knowledge-graph/export_assertions.py hgnc 2026-10-06 hgnc_complete_set_2026-10-06.tsv
uv run python projects/clinical-knowledge-graph/quality_report.py hgnc
uv run python projects/clinical-knowledge-graph/load_graph.py processed/hgnc/2026-10-06/assertions.jsonl \
  --entities processed/hgnc/2026-10-06/entities.jsonl --replace
```

Neo4j setup and the integration tests are described in `infra/README.md`. The queries in `queries/` cover an entity's immediate neighbourhood, conflicting signs and a source-restricted export; `explorer/` is a static Cytoscape viewer that currently shows a synthetic example.

## Limitations

HGNC and SIGNOR load end to end into a local Neo4j; CIViC and OmniPath still wait on their adapter fixes, so there is no clinical layer yet. `--replace` deletes a release's assertions before reloading it and is not atomic with the reload. Entity labels are descriptive only, so a protein may show SIGNOR's label while its gene shows HGNC's symbol. Patient-level data is out of scope; synthetic patient trajectories will be modelled separately. Nothing here is clinical guidance.
