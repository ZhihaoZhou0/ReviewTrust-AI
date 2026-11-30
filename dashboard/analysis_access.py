
"""Read precomputed B1 reliability and B2 pros/cons results."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

B1_PATH = PROCESSED_DIR / "product_rating_comparison.csv"
B2_PATH = PROCESSED_DIR / "product_pros_cons_cards.csv"
MCAULEY_B1_PATH = PROCESSED_DIR / "mcauley_product_rating_comparison.csv"
MCAULEY_B2_PATH = PROCESSED_DIR / "mcauley_product_pros_cons_cards.csv"


@dataclass(frozen=True)
class ReliabilityResult:
    asin: str
    review_count: int
    original_rating: float
    deduplicated_rating: float
    adjusted_rating: float
    rating_difference: float
    adjusted_review_count: int
    adjusted_review_percentage: float


@dataclass(frozen=True)
class ProsConsResult:
    asin: str
    n_text_reviews: int
    pros: list[dict[str, Any]]
    cons: list[dict[str, Any]]
    method_version: str


def _parse_aspects(value: Any) -> list[dict[str, Any]]:
    """Parse a JSON array safely, including missing values."""
    if not isinstance(value, str) or not value.strip():
        return []

    try:
        parsed = json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return []

    if not isinstance(parsed, list):
        return []

    return [item for item in parsed if isinstance(item, dict)]


def _available_tables(*paths: Path) -> list[pd.DataFrame]:
    """Read the original output and optional McAuley output without overwriting either."""
    return [pd.read_csv(path, dtype={"asin": str}) for path in paths if path.exists()]


def load_reliability_results() -> dict[str, ReliabilityResult]:
    """Merge independent B1 outputs, preserving original DataHive precedence."""
    results: dict[str, ReliabilityResult] = {}
    for df in _available_tables(B1_PATH, MCAULEY_B1_PATH):
        for row in df.itertuples(index=False):
            if row.asin in results:
                continue  # Do not overwrite precomputed DataHive results.
            results[row.asin] = ReliabilityResult(
                asin=row.asin,
                review_count=int(row.review_count),
                original_rating=float(row.original_rating),
                deduplicated_rating=float(row.deduplicated_rating),
                adjusted_rating=float(row.adjusted_rating),
                rating_difference=float(row.rating_difference),
                adjusted_review_count=int(row.adjusted_review_count),
                adjusted_review_percentage=float(row.adjusted_review_percentage),
            )
    return results


def load_pros_cons_results() -> dict[str, ProsConsResult]:
    """Merge independent B2 outputs, preserving original DataHive precedence."""
    results: dict[str, ProsConsResult] = {}
    for df in _available_tables(B2_PATH, MCAULEY_B2_PATH):
        for row in df.itertuples(index=False):
            if row.asin in results:
                continue
            results[row.asin] = ProsConsResult(
                asin=row.asin,
                n_text_reviews=int(row.n_text_reviews),
                pros=_parse_aspects(row.pros),
                cons=_parse_aspects(row.cons),
                method_version=str(row.method_version),
            )
    return results
