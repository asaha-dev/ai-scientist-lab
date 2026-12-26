# Causal treatment effects

A synthetic observational cohort with known conditional treatment effects, for testing CATE estimators against ground truth. `simulate.py` draws patients (age, stage, biomarker status, comorbidities), assigns treatment with confounding, and writes two files:

- `patients.csv`: what an analyst would observe (covariates, treatment, progression).
- `oracle.csv`: per patient, the potential-outcome probabilities `p0`, `p1`, sampled potential outcomes `y0`, `y1`, the true CATE and the true propensity.

All data is simulated; no real patient data is used.

## Running

From the repository root:

```bash
uv run --all-packages python experiments/causal-treatment-effects/simulate.py
```

The seed (42) and cohort size (10,000) are fixed in `simulate.py`. Outputs go to `results/causal-treatment-effects/` under the shared data root (`LAB_DATA_ROOT`).

## Status

Simulation only; no estimators yet.
