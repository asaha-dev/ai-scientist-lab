from pathlib import Path

# src/bio_rl/paths.py -> parents[2] is the repo root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
LOCKED_DIR = DATA_DIR / "locked"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
