# AI Scientist Lab

A personal research lab for exploring modern AI systems, foundation models, computational biology and scientific discovery.

## Vision

I am interested in how AI systems can move beyond learning patterns from data toward representing knowledge, reasoning about biological mechanisms and causality, and contributing to scientific discovery.

My approach is to understand these systems through implementation, reproduce interesting findings from the literature, and explore questions that emerge along the way.

The broader question is how foundation models, structured knowledge, causal reasoning and agentic systems can come together to support scientific research.

## Architecture

The repository is organized as a research monorepo, with independently reproducible experiments built on shared data, libraries and infrastructure.

### Experiments and evaluation

Experiments explore different aspects of AI, from understanding the mechanics of language models to their applications in biology and medicine. Examples include model architectures, reinforcement learning, biological knowledge representation, causal inference and scientific reasoning.

The emphasis is on understanding why methods work, their underlying assumptions, and where they fail. Where possible, experiments include appropriate baselines, controlled comparisons and reproducible evaluation.

### Shared libraries

Common functionality is separated from individual experiments into reusable libraries. This includes data acquisition, preprocessing, storage, biomedical identifier normalization and knowledge representation.

The intent is to make it easier to explore new research questions without repeatedly building the same infrastructure.

### Shared data layer

Data is managed as a common resource across experiments and projects. Datasets are identified by their source, version, licence and checksum, with raw and processed data maintained separately.

Datasets, databases, knowledge graphs, embeddings, model checkpoints and experimental results are stored outside Git. A configurable data root (`LAB_DATA_ROOT`) allows experiments to access the same resources across different environments.

### Compute and infrastructure

The architecture is local-first and cloud-ready. I prefer to develop and validate experiments locally before scaling to larger compute environments.

Storage, model execution and compute are separated through explicit interfaces. Experiments with different dependency requirements can maintain independent environments while sharing libraries and data.

## Research principles

- **Understand through implementation.** Reproduce methods to understand their assumptions, behavior and limitations.
- **Separate association from causation.** Predictive performance alone does not establish biological mechanisms.
- **Preserve evidence and provenance.** Scientific assertions should remain traceable to their supporting sources.
- **Evaluate systematically.** Use appropriate baselines, controlled experiments and meaningful evaluation metrics.
- **Build for reuse and reproducibility.** Share data and infrastructure, and document experimental methods and results.

## Development

The repository uses Python, uv, Ruff and pytest, with GitHub Actions for automated validation. Dependencies are versioned, and individual experiments document their methods, execution requirements and findings.

## About this work

This is an independent research and learning initiative based on publicly available data, models and scientific literature. The repository evolves as I explore new ideas and questions.

## Licence

Code is available under the [MIT licence](LICENSE). Third-party datasets, models and other resources remain subject to their respective licences.
