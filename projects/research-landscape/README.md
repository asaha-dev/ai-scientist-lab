# Research Landscape

A refreshable map of how large pharmaceutical companies and AI-native biotechs are using AI: which partnerships they sign and on what terms, what compute and data they have access to, which modalities and disease areas they target, what they publish, how far their AI-derived molecules have progressed, and how regulators are responding.

It is an independent, general-purpose study built only from publicly available information. It is not affiliated with, commissioned by or written from the perspective of any company it covers, and it carries no employer data, criteria or recommendations.

The output is a single self-contained HTML page with an industry overview, one tab per organisation, a sortable deal ledger and cross-cutting views (deal structures, compute, value-chain focus, publications, clinical progress, FDA).

## How it works

The application owns its configuration and review state. Publications, technology releases and the curated industry records are shared data products in `packages/`, so other workstreams can read them without depending on this project.

```
 Europe PMC  OpenAlex  PubMed  arXiv  Semantic Scholar       GitHub  RSS
      └────────┴─────────┴──────┴────────┘                      └──┬──┘
                         │ lab_publications.sources          lab_releases.sources
                         ▼                                         ▼
           databases/publications.sqlite          databases/technology-releases.sqlite
           (deduplicated on DOI, PMID, PMCID,     (GitHub repositories, blog and
            arXiv, OpenAlex and S2 ids)             essay posts)
                         │                                         │
                         └──────────────┬──────────────────────────┘
 packages/industry/data/*.yaml          │  research_landscape
 (curated deals, profiles, assets) ─────┤  publications: organisation affiliation search
                                        │  monitoring: axes in profiles.yaml → candidates
                                        ▼
                     state/research-landscape/landscape.sqlite
                     (organisation links, fetch watermarks, tags, review history)
                                        │  report
                                        ▼
                     results/research-landscape/index.html
```

Paths are relative to `LAB_DATA_ROOT`.

- **Curated facts** change only through review. Each record is validated against a schema, so a malformed edit fails loudly instead of breaking the page.
- **Publications** are refreshed per organisation from Europe PMC and OpenAlex. Each run starts 14 days before the previous run's end, so late-indexed papers are still caught. A paper found by several sources is stored once, with each source's record kept as provenance.
- **Monitoring** runs the axes in `src/research_landscape/monitoring/profiles.yaml`. Every fetched item is stored in its data product; items that pass an axis's keyword filter become review candidates, and every fetched id is marked seen so it is not proposed twice. A source that fails is logged and skipped; the rest of the run continues.
- **The page** is rendered from the curated records and the stored publications by `research_landscape.report`, a pure function over a Jinja template. It loads nothing from the network and shows every section when JavaScript is off.

## Running

From the repository root, with optional API settings loaded from `$LAB_DATA_ROOT/secrets/research-landscape.env` (see `.env.example`):

```bash
uv sync --all-packages
uv run research-landscape validate                    # check the curated data
uv run research-landscape publications --org insilico --since 2024-11-01
uv run research-landscape monitor                     # literature and release monitoring
uv run research-landscape build                       # render the HTML page
uv run streamlit run projects/research-landscape/src/research_landscape/monitoring/review.py
```

If a source is down, `publications` stops with a message and exit code 1; finished windows are kept and the failed one resumes on the next run. `monitor` skips failing sources and returns 1 only when nothing was fetched. Feeds return their whole archive, not a recent window, so the first run against a new feed queues its back catalogue for review.

## Reuse it for your own purposes

This project is meant to be forked and adapted. You can:

- swap in your own organisations, competitors or therapeutic areas in `packages/industry/data/`;
- change the publication window, search terms or tagging rules;
- add sources (for example ClinicalTrials.gov or your own deal database);
- use the deal ledger and structures as a starting point for your own analysis.

Treat it as a starting point rather than an authority. Facts are marked *verified* (press release, filing or two independent reports), *unverified* (single secondary source) or *memory* (not yet re-checked), and deal values are usually headline "up to" figures rather than cash paid. Check anything you plan to rely on.

## Curated data

`packages/industry/data/` holds one YAML list per record type (`segments.yaml`, `deals.yaml`, `compute.yaml`, `assets.yaml`, `regulatory.yaml`) and one file per organisation profile (`orgs/<id>.yaml`, where the filename must match the `id` inside). The loader validates every record against the Pydantic models in `lab_industry.schemas`, then checks the references between records: unique ids, known organisations and segments, and a segment in the organisation's own group. Every problem across all files is reported at once, with the file, record and field.

Money is always in millions of the stated currency (`millions: 115` is $115M). Partial dates are `2026-03` or `2022`. A `partner` or `developer` written as an id (`insilico`) must match a profile; organisations without one are written by name (`Acme Bio`).

JSON Schemas generated from the same models live in `packages/industry/schemas/`, and `packages/industry/.vscode/settings.json` maps them to the YAML files, so VS Code with the [YAML extension](https://marketplace.visualstudio.com/items?itemName=redhat.vscode-yaml) flags mistakes as you type. After changing a model, regenerate them; a test fails if they drift:

```bash
uv run python -m lab_industry.schema_export
```

## Development

From the repository root:

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy projects/research-landscape/src
uv run --all-packages pytest -q projects/research-landscape/tests
```

## Licence

- Code: [MIT](LICENSE).
- Curated data and page content (`packages/industry/data/`, generated pages): [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Reuse and adapt freely with attribution.

Publication and release metadata comes from [Europe PMC](https://europepmc.org/), [OpenAlex](https://openalex.org/), [PubMed](https://pubmed.ncbi.nlm.nih.gov/), [arXiv](https://arxiv.org/), [Semantic Scholar](https://www.semanticscholar.org/), GitHub and the publishers' feeds, and remains subject to their terms.

