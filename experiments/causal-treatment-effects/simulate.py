import numpy as np
import pandas as pd
from lab_storage import LocalStorage

SEED = 42
N_PATIENTS = 10_000

OUTPUT_DIR = LocalStorage().results("causal-treatment-effects")


def sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def generate_patients(
    n: int = N_PATIENTS,
    seed: int = SEED,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate observational data with known conditional treatment effects."""
    rng = np.random.default_rng(seed)

    age = rng.integers(35, 86, size=n)
    advanced_stage = rng.binomial(1, 0.35, size=n)
    biomarker_positive = rng.binomial(1, 0.40, size=n)
    comorbidity = rng.poisson(1.0, size=n)

    # Progression risk under standard care.
    logit_risk = (
        -1.2
        + 0.025 * (age - 60)
        + 0.9 * advanced_stage
        + 0.3 * comorbidity
        + 0.2 * biomarker_positive
    )
    p0 = sigmoid(logit_risk)

    # Treatment effect varies by patient characteristics.
    # Negative effects represent reduced progression risk.
    intended_effect = -0.03 - 0.12 * biomarker_positive - 0.04 * advanced_stage

    p1 = np.clip(p0 + intended_effect, 0.01, 0.99)

    # Ground-truth conditional treatment effect.
    true_cate = p1 - p0

    # Treatment assignment depends on patient characteristics.
    # This introduces measured confounding.
    treatment_logit = (
        -0.5
        + 1.0 * advanced_stage
        + 0.35 * comorbidity
        + 0.3 * biomarker_positive
        + 0.015 * (age - 60)
    )
    propensity = sigmoid(treatment_logit)
    treatment = rng.binomial(1, propensity)

    # Generate both potential outcomes for the simulation.
    y0 = rng.binomial(1, p0)
    y1 = rng.binomial(1, p1)

    # In actual patient records, only one outcome is observed.
    progression = np.where(treatment == 1, y1, y0)

    observed = pd.DataFrame(
        {
            "age": age,
            "advanced_stage": advanced_stage,
            "biomarker_positive": biomarker_positive,
            "comorbidity": comorbidity,
            "treatment": treatment,
            "progression": progression,
        }
    )

    oracle = pd.DataFrame(
        {
            "patient_id": np.arange(n),
            "p0": p0,
            "p1": p1,
            "true_cate": true_cate,
            "true_propensity": propensity,
            "y0": y0,
            "y1": y1,
        }
    )

    return observed, oracle


def main() -> None:
    observed, oracle = generate_patients()

    assert len(observed) == N_PATIENTS
    assert observed.isna().sum().sum() == 0
    assert np.allclose(
        oracle["true_cate"],
        oracle["p1"] - oracle["p0"],
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    observed.to_csv(OUTPUT_DIR / "patients.csv", index=False)
    oracle.to_csv(OUTPUT_DIR / "oracle.csv", index=False)

    print("Patients:", len(observed))
    print("Treatment rate:", observed["treatment"].mean())
    print("Observed progression:", observed["progression"].mean())
    print("True average treatment effect:", oracle["true_cate"].mean())

    print("\nObserved progression by treatment:")
    print(observed.groupby("treatment")["progression"].mean())

    print("\nTrue treatment effects by biomarker:")
    print(
        oracle.assign(biomarker_positive=observed["biomarker_positive"])
        .groupby("biomarker_positive")["true_cate"]
        .mean()
    )


if __name__ == "__main__":
    main()
