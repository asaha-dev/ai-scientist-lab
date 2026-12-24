# Clinical crosswalks

The clinical interchange adapter groups biomarker, disease and therapy links by evidence item. It preserves evidence type, direction, significance, review status and combination context; it does not infer treatment efficacy or split a combination into independent efficacy claims.

The mapping adapter accepts explicit source-backed profile-to-variant, variant-to-gene, therapy-component and identity mappings. SAME_AS must only be supplied for verified equivalent entities. It is stored as an assertion, not used to collapse nodes automatically.

Both inputs are normalized TSV contracts, not verified upstream export formats. Synthetic test IDs are not clinical facts. CIViC itself has a dedicated adapter (`lab_biomedical.civic`); disease ontology mapping remains to be implemented.

## Drug crosswalk

`lab_biomedical.drug_crosswalk` links CIViC therapies (NCIt codes) to molecular-layer drugs (SIGNOR's ChEBI, PubChem and DrugBank ids) through two published identifier routes, read from one dated snapshot (`projects/biomedical-knowledge-graph/fetch_drug_crosswalk.py`, pinned in `datasets/registry.json`):

```
CIViC.therapy:14 --NCIt C1855--+-- NCIt CHEBI_ID property ------------> CHEBI:49668   route "ncit"
                               +-- FDA UNII -> Wikidata item -> ChEBI -> CHEBI:49668   route "wikidata"
```

Rules: no names are compared; a link is emitted only to an entity already exported by a target source; a therapy whose routes reach two different graph entities is rejected with a reason, not resolved by preference. Links are `SAME_AS` assertions (source `drug-crosswalk`) with `routes`, `ncit`, `unii` and `via` attributes, so a wrong link can be removed without touching either source.

The 2026-12-24 snapshot links 146 of the 365 NCIt-coded CIViC therapies (447 in all) to SIGNOR entities, with no rejects: 60 links reached by both routes (which agree), 85 by Wikidata only and 1 by NCIt only. Known misses are expected under these rules: osimertinib is absent from SIGNOR, and dacomitinib's UNII resolves to a Wikidata item with a different PubChem record from the ChEBI id SIGNOR uses. `queries/mechanism_to_clinic.cypher` uses the links to join SIGNOR inhibition of a protein to CIViC predictive evidence on that gene's profiles.

Licences: NCIt is CC BY 4.0 (attribution required); Wikidata is CC0.

