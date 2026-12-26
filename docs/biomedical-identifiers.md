# Biomedical identifiers

Use HGNC for human genes, UniProt for proteins, DOID for disease identifiers where supplied, and source-specific CIViC molecular profile IDs. Never collapse genes into proteins, protein isoforms into canonical accessions, or clinical profiles into individual variants. Preserve unknown namespaces and unresolved labels. Do not merge on names alone.

HGNC archived complete sets: https://hgnc.genenames.org/download/archive/
Field documentation: https://hgnc.genenames.org/help/statistics-and-downloads/

The HGNC adapter produces evidence-backed ENCODES assertions. Stage a pinned TSV under raw/hgnc/<release>/ in `LAB_DATA_ROOT` and use the common export command. Disease and drug crosswalks and CIViC profile-to-variant mappings require separate verified source tables. No automatic fuzzy matching is performed.
