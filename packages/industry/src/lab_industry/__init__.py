"""Organisations and industry data product.

Hand-reviewed records in ``data/`` (CC BY 4.0): organisation profiles, market
segments, deals, compute clusters, AI-derived clinical assets and regulatory
events. Every record carries its source links, a verification status and a
last-checked date, and is validated against the models in ``schemas``.
"""

from lab_industry.dataset import DATA_DIR, DataError, Dataset, Problem, load_dataset

__all__ = ["DATA_DIR", "DataError", "Dataset", "Problem", "load_dataset"]
