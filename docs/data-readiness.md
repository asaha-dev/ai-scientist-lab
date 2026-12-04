# Dataset readiness

Catalog entries are candidates, not approved downloads. D0 identified; D1 release, terms and access verified; D2 downloaded and checksummed; D3 normalized and validated; D4 quality and split checks; D5 downstream experiment validated. Adapter implementation alone does not advance readiness.

Use python scripts/data_catalog.py --priority P0 or --project oncology-foundation-model. The existing registry.json is reserved for pinned, verified downloadable artifacts. Controlled-access datasets must stay in approved environments; never mirror UK Biobank, All of Us or MIMIC data into unrestricted shared storage. Access classifications in the catalog are provisional.

Start with open processed TCGA molecular and clinical data, then GTEx, DepMap and perturbation datasets. No raw sequencing, paid access or cloud provisioning by default.
