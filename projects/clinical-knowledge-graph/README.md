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
| Drug crosswalk | NCIt and Wikidata snapshot 2026-12-24 | CC BY 4.0 (NCIt), CC0 (Wikidata) | CIViC therapy to SIGNOR drug identity links |

Release URLs, file sizes and SHA-256 checksums are pinned in `datasets/registry.json`. `scripts/fetch_sources.py` downloads into the shared data root and verifies against them. OmniPath carries over the licence of each resource it integrates, and some of those are non-commercial. Its web service's licence filter returned identical output for the academic and commercial settings, so OmniPath data stays local until each contributing resource is checked.

## What real releases revealed

Running each pinned release through the original adapters showed that the synthetic tests had hidden their assumptions:

- SIGNOR failed on its first record. Chemicals arrive as database `ChEBI` with id `CHEBI:17747`, and the identifier normaliser rejected the doubled namespace.
- CIViC stopped after 3,436 of 5,030 evidence items. Functional evidence has no disease by design, and the adapter treated a disease as mandatory.
- OmniPath parsed every row but turned 53,646 complex endpoints (`COMPLEX:…`) into UniProt accessions.

HGNC and SIGNOR are now normalised and profiled (`quality_report.py`):

- **HGNC (2026-10-06).** 45,233 approved loci give 20,377 gene to protein links. No accession is malformed, but 71 UniProt entries are shared by several genes, including readthrough loci and paralogues with identical products (not yet counted by cause). A further 1,012 pseudogene, lncRNA, immunoglobulin and T-cell receptor loci carry UniProt ids. The graph keeps every link, records the locus type on it, and never resolves a protein to a single gene.
- **SIGNOR (Oct2026).** 43,711 of 43,727 records become assertions. The 16 rejects are 10 PubChem substance ids filed under ChEBI and 6 records with an empty required field. 77% of assertions are human, 13% carry no species, and the rest come from mouse, rat and primate cell lines; species, BTO cell and tissue context, mechanism, residue, directness and PubMed ids are queryable on every assertion. 98% cite PubMed; the remainder cite NCBI Bookshelf or nothing more specific than "Other". All but 60 of the 8,290 proteins map to an HGNC gene; the exceptions I have looked at (accessions such as P03186) look like viral proteins, which I have not yet checked systematically.

- **CIViC (01-Dec-2026).** Each of the 5,030 accepted evidence items becomes its own node, linked to its molecular profile (`HAS_PROFILE`), disease (`IN_DISEASE`, 4,720 with a Disease Ontology id) and therapies (`WITH_THERAPY`). Every link carries the item's type, direction, significance, level and citation, so a drug combination stays one claim and disease context is never dropped. Profiles link to variants and variants to HGNC genes from the same release: all 1,776 gene variants and 464 fusion partners map. Therapy identifiers come from a dated API snapshot joined by evidence id, because three therapy names contain commas and the release joins names with commas. Profile names are parsed for logic: in "CD274 Expression AND NOT EGFR Mutation" the EGFR variant is recorded as excluded, so PD-L1 evidence is not attached to EGFR mutations. One evidence item is rejected because its therapy changed after the release.

The first EGFR-centred queries already show why contradictions must be kept. SIGNOR has 308 assertions on EGFR (P00533), 178 activating and 122 inhibitory, and 263 entity pairs across the release carry opposite signs. For USP8 → EGFR the records separate cleanly by mechanism: deubiquitination stabilises the receptor, while a distinct destabilisation record runs the other way. For PTPRG → EGFR both records share the mechanism (dephosphorylation) and the paper (PMID 25624455) but name different residues: dephosphorylating Tyr1172 is recorded as activating and Tyr1069 as inhibitory. The residue attribute resolves what a gene-level edge would have presented as a contradiction.

For algorithms and views that need simple edges, `queries/clinical_projection.cypher` (and `lab_biomedical.subgraph.clinical_layer` in Python) projects evidence nodes to profile → therapy edges under an explicit rule (evidence types, levels). On level A–B predictive evidence it reproduces the expected EGFR picture: L858R and exon 19 deletions with sensitivity to gefitinib, erlotinib and afatinib; T790M with resistance to gefitinib and response to osimertinib. Eleven profile–therapy–disease groups across CIViC carry both sensitivity and resistance; three involve EGFR, including T790M with afatinib and with dacomitinib in non-small cell lung cancer.

CIViC and SIGNOR identify drugs in different namespaces (NCIt codes against ChEBI, PubChem and DrugBank ids), so without a link the two layers meet only at genes. `fetch_drug_crosswalk.py` snapshots two published identifier routes (NCIt's own ChEBI property, and NCIt → FDA UNII → Wikidata → ChEBI, DrugBank or PubChem), and `lab_biomedical.drug_crosswalk` turns them into `SAME_AS` assertions: no name comparison, links only to entities already in the graph, and a therapy reaching two graph entities is rejected. The 2026-12-24 snapshot links 146 of the 365 NCIt-coded therapies with no rejects; 60 links are reached by both routes, which agree. `queries/mechanism_to_clinic.cypher` then joins SIGNOR inhibition to CIViC evidence: for EGFR at levels A–B it returns gefitinib, erlotinib, afatinib, lapatinib, cetuximab and panitumumab across 69 evidence items, each row carrying the SIGNOR records and the CIViC evidence behind it. Details and known misses are in `docs/clinical-crosswalks.md`.

## Running

The full build, in dependency order (about 45 MB of downloads). The two API snapshots are produced by scripts rather than downloaded; `fetch_sources.py` verifies them when present and otherwise names the script, and a new snapshot gets its own date and checksum.

```bash
K=projects/clinical-knowledge-graph
uv sync --all-packages
uv run python scripts/fetch_sources.py hgnc signor civic drug-crosswalk  # fetch + verify sha256
uv run python $K/fetch_civic_therapies.py                    # only if the CIViC snapshot is absent
uv run python $K/export_assertions.py hgnc 2026-10-06 hgnc_complete_set_2026-10-06.tsv
uv run python $K/export_assertions.py signor Oct2026 Oct2026_release.txt
uv run python $K/export_assertions.py civic 01-Dec-2026 \
  --therapies raw/civic/api-2026-12-19/evidence-therapies.json
uv run python $K/fetch_drug_crosswalk.py --civic processed/civic/01-Dec-2026  # only if absent
uv run python $K/export_assertions.py drug-crosswalk 2026-12-24 \
  --civic processed/civic/01-Dec-2026 --targets processed/signor/Oct2026
uv run python $K/quality_report.py signor                     # optional profiles per source

# Neo4j (infra/README.md): NEO4J_URI and NEO4J_PASSWORD in the environment
for s in hgnc/2026-10-06 signor/Oct2026 civic/01-Dec-2026; do
  uv run --all-packages python $K/load_graph.py processed/$s/assertions.jsonl \
    --entities processed/$s/entities.jsonl --replace
done
uv run --all-packages python $K/load_graph.py processed/drug-crosswalk/2026-12-24/assertions.jsonl --replace
```

The loaded graph has 160,859 nodes and 247,761 relationships (78,268 entities, 82,587 assertions, 4 sources); reloading any release leaves the counts unchanged.

`graph_shape.py` reports the entity graph's structure from the processed files (degree distribution, components, sampled shortest paths, reach from a focus entity): `uv run python $K/graph_shape.py processed/hgnc/2026-10-06 processed/signor/Oct2026 processed/civic/01-Dec-2026 processed/drug-crosswalk/2026-12-24 --focus UniProt:P00533`.

Neo4j setup and the integration tests are described in `infra/README.md`. The queries in `queries/` cover an entity's immediate neighbourhood, conflicting signs and a source-restricted export; `explorer/` is a static Cytoscape viewer; `export_explorer.py` writes a licence-checked neighbourhood for it (see `explorer/README.md`). The EGFR export has a molecular layer (309 SIGNOR and HGNC assertions; it makes the USP8–EGFR feedback visible: EGFR activates USP8 while USP8 both stabilises and down-regulates EGFR) and a clinical layer (EGFR's CIViC variants and profiles, with 210 projected profile → therapy edges that each summarise their evidence items).

## Limitations

HGNC, SIGNOR, CIViC and the drug crosswalk load end to end into a local Neo4j; the crosswalk covers 146 of 447 CIViC therapies, and drugs absent from SIGNOR (osimertinib among them) stay clinical-only; OmniPath still waits on its adapter fix and per-resource licence filter. CIViC profile logic is read from profile names, which covers AND, OR, NOT and brackets in this release but is not a full parser. EGFR fusions reach the gene through `FUSION_PARTNER` and are not yet in the explorer's clinical layer. `--replace` deletes a release's assertions before reloading it and is not atomic with the reload. Entity labels are descriptive only, so a protein may show SIGNOR's label while its gene shows HGNC's symbol. Patient-level data is out of scope; synthetic patient trajectories will be modelled separately. Nothing here is clinical guidance.
