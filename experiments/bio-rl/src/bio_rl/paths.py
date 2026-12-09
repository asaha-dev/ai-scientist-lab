"""Where bio-rl reads and writes data: the monorepo's shared, Git-ignored data root.

Resolved through lab_storage, so LAB_DATA_ROOT can move everything elsewhere.
"""

from lab_storage import LocalStorage

_storage = LocalStorage()

RAW_DIR = _storage.path("raw/bio-rl")
PROCESSED_DIR = _storage.path("processed/bio-rl")
LOCKED_DIR = PROCESSED_DIR / "locked"
OUTPUTS_DIR = _storage.path("results/bio-rl")
CHECKPOINTS_DIR = _storage.path("checkpoints/bio-rl")
