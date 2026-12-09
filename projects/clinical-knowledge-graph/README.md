# Clinical knowledge graph

I am exploring how molecular relationships and clinical evidence can be represented in a common knowledge graph without losing the context or provenance of individual assertions.

SIGNOR, OmniPath and CIViC provide complementary views of molecular mechanisms, signaling and clinical variant interpretation. The shared biomedical package contains adapters for these sources and HGNC identifier normalization. The Neo4j schema separates entities, assertions and sources so that individual relationships retain their supporting evidence.

The implementation includes a batch loader, canonical assertion export and a [browser-based explorer](explorer/). The explorer currently uses synthetic example data; a validated source-backed graph is not yet available. Mechanistic relationships do not by themselves establish clinical treatment effects.
