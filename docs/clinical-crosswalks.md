# Clinical crosswalks

The clinical interchange adapter groups biomarker, disease and therapy links by evidence item. It preserves evidence type, direction, significance, review status and combination context; it does not infer treatment efficacy or split a combination into independent efficacy claims.

The mapping adapter accepts explicit source-backed profile-to-variant, variant-to-gene, therapy-component and identity mappings. SAME_AS must only be supplied for verified equivalent entities. It is stored as an assertion, not used to collapse nodes automatically.

Both inputs are normalized TSV contracts, not verified upstream export formats. Actual CIViC, disease ontology and drug mapping extraction remains to be implemented after releases are pinned. Synthetic test IDs are not clinical facts.
