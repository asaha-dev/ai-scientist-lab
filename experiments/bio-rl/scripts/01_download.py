"""Download the raw QA datasets into the shared data root, under raw/<dataset>/<revision>.

Sources already on disk with matching checksums are skipped (see bio_rl.data.download).
"""

import argparse

from bio_rl.data.download import download_all
from bio_rl.paths import raw_dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--force", action="store_true", help="re-download existing splits"
    )
    args = parser.parse_args()
    for manifest in download_all(raw_dir, args.force):
        print(f"wrote {manifest}")


if __name__ == "__main__":
    main()
