"""Offline regression tests for source-specific downstream analysis."""
import json

import pandas as pd

from pipeline.analyze_mcauley import analyze_reviews
from dashboard import analysis_access


def _reviews() -> pd.DataFrame:
    return pd.DataFrame([
        {
            "source_row_number": i + 1,
            "source_row_hash": f"{i+1:064x}",
            "source_review_id": f"mcauley:test:{i+1}",
            "asin": "B000000001",
            "body": f"The packaging looks beautiful and it feels soft on skin, but the price is too high. Review {i}.",
            "stars": 4,
            "found_helpful": 0,
            "verified_purchase": True,
            "review_date": "2023-06-01",
        }
        for i in range(10)
    ])


def test_both_existing_analyses_run_on_new_source():
    b1, b2, counts = analyze_reviews(_reviews())
    assert len(b1) == len(b2) == 1
    assert counts["selected_reviews"] == 10
    assert counts["selected_products"] == 1
    assert b1.iloc[0]["review_count"] == 10
    assert b2.iloc[0]["n_text_reviews"] == 10
    assert isinstance(json.loads(b2.iloc[0]["pros"]), list)


def test_duplicate_source_row_number_rejected():
    source = _reviews()
    source.loc[1, "source_row_number"] = source.loc[0, "source_row_number"]
    try:
        analyze_reviews(source)
    except ValueError as exc:
        assert "Duplicate source_row_number" in str(exc)
    else:
        raise AssertionError("Expected a duplicate identifier error")


def test_existing_b1_is_not_overwritten(tmp_path, monkeypatch):
    old = tmp_path / "original.csv"
    new = tmp_path / "mcauley.csv"
    column_names = [
        "asin", "review_count", "original_rating", "deduplicated_rating",
        "adjusted_rating", "rating_difference", "adjusted_review_count",
        "adjusted_review_percentage",
    ]
    pd.DataFrame([
        ("B000000001", 100, 4.5, 4.5, 4.5, 0, 0, 0)
    ], columns=column_names).to_csv(old, index=False)
    pd.DataFrame([
        ("B000000001", 10, 2, 2, 2, 0, 0, 0),
        ("B000000002", 10, 3, 3, 3, 0, 0, 0),
    ], columns=column_names).to_csv(new, index=False)
    monkeypatch.setattr(analysis_access, "B1_PATH", old)
    monkeypatch.setattr(analysis_access, "MCAULEY_B1_PATH", new)
    results = analysis_access.load_reliability_results()
    assert results["B000000001"].adjusted_rating == 4.5
    assert results["B000000002"].adjusted_rating == 3.0
