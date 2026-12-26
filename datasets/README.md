# Dataset registry

`registry.json` pins every acquired source release (URL, version, licence, size, SHA-256, citation and redistribution terms) and declares the shared data products built from them, with the conventions they share for identifiers, provenance, timestamps, versions and licensing. `catalog.json` lists candidate datasets and their readiness; `project-dependencies.json` maps workstreams to catalogued datasets.

Dataset contents live outside Git under `LAB_DATA_ROOT`, keyed by data product rather than by the project that uses them. Raw files go in `raw/{source}/{release}/`, normalised records in `processed/{product}/`. Do not duplicate downloads per experiment. See [docs/shared-data.md](../docs/shared-data.md).
