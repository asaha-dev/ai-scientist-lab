# Engineering conventions

Use uv, typed Python, Ruff and pytest. Keep functions small and dependencies explicit. Prefer dependency injection at storage, model and compute boundaries. Never commit secrets, private research plans, restricted data or large generated artifacts. Preserve experiment reproducibility and document execution commands. Do not provision paid infrastructure without explicit approval.

Read [STATUS.md](STATUS.md) before starting work and update it when you finish. Shared packages and `projects/biotech-landscape` form the root uv workspace (Python 3.12); experiments or projects with conflicting dependencies (currently `experiments/bio-rl` and `projects/research-radar`) are excluded from it and keep their own environments.

## Public documentation

Write READMEs in the developer's own research voice: direct, precise, understated, and first person where natural. Avoid promotional language, rhetorical questions, agent-directed instructions, migration commentary, generic assurances and implementation task lists. Describe scientific motivation, actual implementation, methods, findings, limitations and reproducibility. Distinguish proposed experiments from completed work. Preserve original source names, model and dataset identifiers, citations, technical explanations and measured results. Keep the root README focused on vision and enduring architecture, without a project catalog. Keep detailed plans in the private planning workspace and engineering progress in STATUS.md. Never include private plans or employer-specific information in public documentation.
