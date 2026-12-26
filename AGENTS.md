# Engineering conventions

Use uv, typed Python, Ruff and pytest. Keep functions small and dependencies explicit. Prefer dependency injection at storage, model and compute boundaries. Never commit secrets, private research plans, restricted data or large generated artifacts. Preserve experiment reproducibility and document execution commands. Do not provision paid infrastructure without explicit approval.

Read [STATUS.md](STATUS.md) before starting work and update it when you finish. Every package, project and experiment is a member of the root uv workspace (Python 3.12) with one root lock; Ruff, mypy and pytest are configured once in the root `pyproject.toml`. Run checks from the root.

## Data

Shared data products (publications, technology releases, biological assertions, molecular entities, clinical evidence, industry records, training and evaluation datasets) belong to the packages in `packages/` and are declared in `datasets/registry.json`. Add a source adapter to the owning package, not to a consuming project, and make HTTP calls through `lab_datasets.http` with an injected client. Resolve every path through `lab_storage.LocalStorage`; do not create project-local data directories. Deduplicate records on exact identifiers only. Tests use mocked APIs, never the network.

## Public documentation

Write READMEs in the developer's own research voice: direct, precise, understated, and first person where natural. Avoid promotional language, rhetorical questions, agent-directed instructions, migration commentary, generic assurances and implementation task lists. Describe scientific motivation, actual implementation, methods, findings, limitations and reproducibility. Distinguish proposed experiments from completed work. Preserve original source names, model and dataset identifiers, citations, technical explanations and measured results. Keep the root README focused on vision and enduring architecture, without a project catalog. Keep detailed plans in the private planning workspace and engineering progress in STATUS.md. Never include private plans or employer-specific information in public documentation.
