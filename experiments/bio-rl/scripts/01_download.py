"""Download the raw QA datasets into the shared data root, under raw/bio-rl.

Sources already on disk with matching checksums are skipped (see bio_rl.data.download).
"""

import argparse

from bio_rl.data.download import download_all
from bio_rl.paths import RAW_DIR


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--force", action="store_true", help="re-download existing splits"
    )
    args = parser.parse_args()
    print(f"wrote {download_all(RAW_DIR, args.force)}")


if __name__ == "__main__":
    main()
