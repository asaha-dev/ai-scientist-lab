"""The committed curated data must always load: this is the check a scheduled run's
pull request has to pass before anything reaches the page."""

from lab_industry.dataset import DATA_DIR, load_dataset

CURATED = DATA_DIR


def test_committed_curated_data_loads() -> None:
    dataset = load_dataset(CURATED)
    assert dataset.orgs and dataset.deals and dataset.segments
