"""The committed curated data must always load: this is the check a scheduled run's
pull request has to pass before anything reaches the page."""

from pathlib import Path

from biotech_landscape.dataset import load_dataset

CURATED = Path(__file__).resolve().parents[1] / "data" / "curated"


def test_committed_curated_data_loads() -> None:
    dataset = load_dataset(CURATED)
    assert dataset.orgs and dataset.deals and dataset.segments
