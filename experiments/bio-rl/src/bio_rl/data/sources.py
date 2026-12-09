from dataclasses import dataclass


@dataclass(frozen=True)
class Source:
    name: str  # folder under raw/bio-rl in the shared data root
    hf_id: str
    config: str | None
    # Pinned Hub commit: re-runs fetch exactly the same rows, so the locked
    # test can't change underneath us if the dataset is edited upstream.
    revision: str


SOURCES = [
    Source(
        "medmcqa",
        "openlifescienceai/medmcqa",
        None,
        "91c6572c454088bf71b679ad90aa8dffcd0d5868",
    ),
    Source(
        "medqa_usmle4",
        "GBaker/MedQA-USMLE-4-options",
        None,
        "0fb93dd23a7339b6dcd27e241cb9b5eca62d4d18",
    ),
    Source(
        "pubmedqa_labeled",
        "qiaojin/PubMedQA",
        "pqa_labeled",
        "9001f2853fb87cab8d220904e0de81ac6973b318",
    ),
]
