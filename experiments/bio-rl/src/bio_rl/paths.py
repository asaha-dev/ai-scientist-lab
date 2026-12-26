"""Where bio-rl reads and writes data in the shared, Git-ignored data root.

Raw QA datasets are shared data products under raw/<dataset>/<revision>/ (see
bio_rl.data.sources); the normalised question pool and locked splits are the
medical-qa product. Results and checkpoints belong to this experiment.
Resolved through lab_storage, so LAB_DATA_ROOT can move everything elsewhere.
"""

from pathlib import Path

from lab_storage import LocalStorage

from bio_rl.data.sources import Source

_storage = LocalStorage()

PROCESSED_DIR = _storage.processed("medical-qa")
LOCKED_DIR = PROCESSED_DIR / "locked"
OUTPUTS_DIR = _storage.results("bio-rl")
CHECKPOINTS_DIR = _storage.path("checkpoints/bio-rl")


def raw_dir(source: Source) -> Path:
    return _storage.path(source.storage_key)
