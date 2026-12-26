# bio-rl

A personal learning project on post-training a small language model with supervised fine-tuning and reinforcement learning.

## Problem definition

### Motivation

Post-training a model for a specialised domain usually means choosing between supervised fine-tuning, which teaches it to copy correct outputs, and reinforcement learning, which rewards it for reaching correct answers by its own reasoning. Supervised fine-tuning on answer labels can make a model imitate the right answers without getting better at reasoning toward them, and it can cause the model to forget what it knew before. Reinforcement learning has its own problem. When a model almost never gets an open-ended answer right, there is almost no reward to learn from. A multiple-choice format gives the model enough correct answers to learn from, and the answer key checks those answers automatically, which makes it a natural place to start.

This project explores that trade-off.

### The question

Can a small open model, around 4B parameters, get measurably better at medical multiple-choice reasoning through reinforcement learning with a verifiable reward? And what do supervised fine-tuning and reinforcement learning each change in the model, both on the task itself and in what it forgets?

### Task

- **Input:** a medical exam-style question with its answer options.
- **Output:** written reasoning, followed by a single answer letter in a fixed, parseable format.
- **Reward:** whether the answer letter is correct, checked automatically against the answer key. A small format term may be added, but it is reported separately so that learning the format can't pass as learning the medicine.

### Data

All datasets are public and downloaded from Hugging Face. Nothing here needs credentialed access.

| Dataset | Hugging Face ID | What it is | Size | License | Role here |
|---|---|---|---|---|---|
| MedMCQA | `openlifescienceai/medmcqa` | Indian medical entrance exam questions (AIIMS / NEET PG), 4 options, 21 subjects, with explanations | 182,822 train · 4,183 validation · 6,150 test | Apache-2.0 | Main training pool. Validation is used for development checks. |
| MedQA (USMLE, 4 options) | `GBaker/MedQA-USMLE-4-options` | US medical licensing exam vignettes, Step 1 and Step 2&3 | 10,178 train · 1,273 test | CC BY 4.0 | Training (train split) and the locked test (drawn from the test split) |
| PubMedQA | `qiaojin/PubMedQA` (`pqa_labeled`) | Research questions answered yes / no / maybe from a PubMed abstract | 1,000 expert-labelled | MIT | Transfer test only, never trained on |
| MedXpertQA, text subset | `TsinghuaC3I/MedXpertQA` | Harder expert-level questions across 17 specialties, 10 options | about 2,450 | check the dataset card | Optional harder test, never trained on |

A few rules for how the data is used:

- **Locked test:** about 500 MedQA test questions are set aside before any training or prompt tuning. They are scored only at fixed checkpoints, never used for choosing settings.
- **Deduplication:** questions that appear in more than one split or dataset are removed from the training pool, matched by exact and near-duplicate text.
- **MedMCQA test answers:** the official test answers aren't public, so that split isn't used for scoring.
- **Subject labels:** MedMCQA's `subject_name` and MedQA's exam step are kept, so accuracy can be broken down by subject.
- **Training subset:** training uses a subset of about 10–20k questions, not the full pool, to keep costs small.

### Comparisons

All of these are scored on the same locked test set and transfer set:

1. The base model, untrained.
2. The base model after supervised fine-tuning on answer labels.
3. The base model after GRPO only.
4. The base model after supervised fine-tuning and then GRPO.
5. A larger reference model, to show how much room the task leaves.
6. The base model after GRPO with a **random** reward: a control that shows how much of any gain comes from the training process itself rather than from the medicine (see experiment 1 below).

### How results are measured

- Accuracy on the locked test set, with a confidence interval. With about 500 questions, a difference of a few points may not be real.
- Accuracy on the transfer set.
- Forgetting: change in performance on questions outside the training distribution.
- Format compliance, reported apart from correctness.
- Accuracy by subject. An overall number can hide a model that gains on some topics and loses on others.
- Reading reasoning traces by hand, looking for lucky guesses, invented reasoning and format gaming.

### Experiments for understanding what RL does

A rising score alone doesn't say much. Recent work shows several ways an RL result can mislead, and each one comes with a cheap test. The experiments below ask *why* a score went up, not only whether it did. The first three are the core of the project. The rest are cheap extras, done if time allows.

**Core**

1. **Random-reward control.** Run GRPO once with a coin-flip reward instead of the answer key. Shao et al. [1] found that on some Qwen models even random rewards improved math scores, which they traced to GRPO amplifying behaviour the model already preferred, while the effect mostly vanished on Llama and OLMo. If the real-reward model doesn't clearly beat the random-reward one, the gain wasn't medical. Where budget allows, repeat one key comparison on a second model family.
2. **Pass@k curves.** For the base and trained models, sample several answers per question (for example, 16) and plot accuracy against k, the number of attempts allowed. Yue et al. [2] found that RL raises single-attempt accuracy, but that the base model catches up or overtakes as k grows. Their reading is that RL mostly makes the model better at choosing answers it could already reach, rather than teaching it new reasoning. This needs inference only and speaks directly to the central question.
3. **Filter the training pool for informative questions.** Score every candidate training question several times with the base model, and drop those it always answers right or always answers wrong. In GRPO those questions give the whole group the same reward, so there is nothing to learn from them. Liu et al. [3] found that the informativeness of the training data was a key driver of RL-only gains on medical multiple choice. Filtering also lowers the GPU cost.

**Extras**

4. **Forgetting as distance from the base model.** Measure the KL divergence between each trained model and the base model on the training task, alongside performance on other tasks. Shenfeld et al. [4] found that online RL forgets less than SFT at matched task accuracy, and that the amount of forgetting tracks this divergence. It offers one concrete explanation for any difference between SFT and RL here.
5. **Option-shuffling check.** Score the locked test a second time with the answer options shuffled. Some studies report large accuracy drops and many changed answers under shuffling for medical models, including MedGemma [5, 6]. Another found almost no effect on larger models [7]. This shows whether training taught content or answer-position habits. Shuffling during training is an equally cheap remedy.
6. **Harder test set.** Score on MedXpertQA's 10-option text subset [8]. This guards against MedQA being too easy for the model, or being partly memorised from pretraining, and makes random guessing much less of a factor.
7. **Two habits during training:** track answer length at every step, because the standard GRPO objective has a known length bias [9]. And score once with the model answering directly, with no reasoning, to see how much the written reasoning contributes [6].


## References

**Papers behind the experiments**

1. Shao et al. *Spurious Rewards: Rethinking Training Signals in RLVR.* 2025. [arXiv:2506.10947](https://arxiv.org/abs/2506.10947) · [code](https://github.com/ruixin31/Spurious_Rewards)
2. Yue et al. *Does Reinforcement Learning Really Incentivize Reasoning Capacity in LLMs Beyond the Base Model?* NeurIPS 2025. [arXiv:2504.13837](https://arxiv.org/abs/2504.13837)
3. Liu et al. *Beyond Distillation: Pushing the Limits of Medical LLM Reasoning with Minimalist Rule-Based RL* (AlphaMed). 2025. [arXiv:2505.17952](https://arxiv.org/abs/2505.17952)
4. Shenfeld, Pari, Agrawal. *RL's Razor: Why Online Reinforcement Learning Forgets Less.* ICLR 2026. [arXiv:2509.04259](https://arxiv.org/abs/2509.04259)
5. *When Chain-of-Thought Backfires: Evaluating Prompt Sensitivity in Medical Language Models.* 2026. [arXiv:2603.25960](https://arxiv.org/abs/2603.25960)
6. *Right Diagnoses, Decorative Reasoning: A Perturbation Audit of Medical Chain-of-Thought.* 2026. [arXiv:2608.24790](https://arxiv.org/abs/2608.24790)
7. *Enhancing Clinical Multiple-Choice Questions Benchmarks with Knowledge Graph Guided Distractor Generation.* 2025. [arXiv:2506.00612](https://arxiv.org/abs/2506.00612)
8. Zuo et al. *MedXpertQA: Benchmarking Expert-Level Medical Reasoning and Understanding.* ICML 2025. [arXiv:2501.18362](https://arxiv.org/abs/2501.18362) · [data](https://github.com/TsinghuaC3I/MedXpertQA)
9. Liu et al. *Understanding R1-Zero-Like Training: A Critical Perspective* (Dr. GRPO). 2025. [arXiv:2503.20783](https://arxiv.org/abs/2503.20783)

**Background on the methods**

- Shao et al. *DeepSeekMath: Pushing the Limits of Mathematical Reasoning in Open Language Models.* 2024. Introduces GRPO. [arXiv:2402.03300](https://arxiv.org/abs/2402.03300)
- DeepSeek-AI. *DeepSeek-R1: Incentivizing Reasoning Capability in LLMs via Reinforcement Learning.* 2025. [arXiv:2501.12948](https://arxiv.org/abs/2501.12948)
- Raschka. *Build a Reasoning Model (From Scratch).* Manning. The book this project follows.

**Datasets**

- Pal et al. *MedMCQA: A Large-scale Multi-Subject Multi-Choice Dataset for Medical Domain Question Answering.* CHIL 2022. [arXiv:2203.14371](https://arxiv.org/abs/2203.14371)
- Jin et al. *What Disease Does This Patient Have? A Large-scale Open Domain Question Answering Dataset from Medical Exams* (MedQA). 2020. [arXiv:2009.13081](https://arxiv.org/abs/2009.13081)
- Jin et al. *PubMedQA: A Dataset for Biomedical Research Question Answering.* EMNLP 2019. [arXiv:1909.06146](https://arxiv.org/abs/1909.06146)

## Layout

```
src/bio_rl/  dataset sources, download and paths
scripts/     data prep, scorer, training
tests/       unit tests (mocked downloads)
notes/       run logs, reflections
```

Data stays outside Git under `LAB_DATA_ROOT`, resolved by `bio_rl.paths`:

```
raw/{dataset}/{revision}/       Hugging Face parquet files and a per-release manifest.json
processed/medical-qa/           formatted questions and the locked test split
results/bio-rl/                 scores and traces
checkpoints/bio-rl/             model checkpoints
```

`uv run --all-packages python experiments/bio-rl/scripts/01_download.py` downloads the pinned revisions in `datasets/registry.json` and skips any release whose files already match their checksums.
