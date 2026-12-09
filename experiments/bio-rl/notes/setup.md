# Setup log

Machine: ThinkPad, WSL2, 12 cores, 15 GB RAM, no GPU. Fine for data prep, the scorer and small CPU tests. Training needs a rented GPU.

## Environment (uv)

Dependencies are managed with [uv](https://docs.astral.sh/uv/). `pyproject.toml` lists what the project depends on and `uv.lock` pins exact versions; commit both. `.venv/` is created and managed by uv and is gitignored.

```bash
# one time: install uv
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.bashrc

# one time: create the project environment
cd experiments/bio-rl     # from the ai-scientist-lab root
uv init --bare            # creates pyproject.toml only
uv add datasets pandas    # data prep needs only these
```

Daily use:

```bash
uv run python scripts/01_download.py   # run a script inside the project environment
uv run python                          # interactive Python in the same environment
uv add <package>                       # add a dependency (updates pyproject.toml and uv.lock)
uv sync                                # recreate .venv from uv.lock, e.g. on a new machine
```

## Later: PyTorch on CPU (scorer stage)

By default PyTorch on Linux installs with CUDA, which is several GB and useless without a GPU. To get the CPU-only build, add this to `pyproject.toml` before running `uv add torch`:

```toml
[tool.uv.sources]
torch = [{ index = "pytorch-cpu" }]

[[tool.uv.index]]
name = "pytorch-cpu"
url = "https://download.pytorch.org/whl/cpu"
explicit = true
```

Then:

```bash
uv add torch transformers accelerate huggingface_hub numpy scipy
```

On the rented GPU machine, remove those two blocks (or point them at a CUDA index) so the GPU build is installed instead. Training libraries (`peft`, `trl`, `unsloth`, `vllm`) are added only there.

## Hugging Face

Not needed for the datasets below, which are public and ungated. Needed before downloading MedGemma:

```bash
uv run hf auth login     # token from huggingface.co/settings/tokens (read access)
```

Gated model to accept on the website first: `google/medgemma-4b-it`

## Datasets

| Hugging Face ID | Config | License |
|---|---|---|
| `openlifescienceai/medmcqa` | default | Apache-2.0 |
| `GBaker/MedQA-USMLE-4-options` | default | CC BY 4.0 |
| `qiaojin/PubMedQA` | `pqa_labeled` | MIT |
| `TsinghuaC3I/MedXpertQA` (optional) | text subset | check the dataset card |
