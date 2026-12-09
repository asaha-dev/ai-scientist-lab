# Causal treatment effects

A synthetic observational cohort with known conditional treatment effects, for testing CATE estimators against ground truth. `simulate.py` draws patients (age, stage, biomarker status, comorbidities), assigns treatment with confounding, and writes two files:

- `data/patients.csv`: what an analyst would observe (covariates, treatment, progression).
- `data/oracle.csv`: per patient, the potential-outcome probabilities `p0`, `p1`, sampled potential outcomes `y0`, `y1`, the true CATE and the true propensity.

All data is simulated; no real patient data is used.

## Running

```bash
cd experiments/causal-treatment-effects
uv run --no-project --with numpy --with pandas python simulate.py
```

The seed (42) and cohort size (10,000) are fixed in `simulate.py`. `data/` is generated and Git-ignored.

## Status

Simulation only; no estimators yet.
