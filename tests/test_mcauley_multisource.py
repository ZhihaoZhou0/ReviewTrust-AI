"""Offline fixture tests for McAuley subset validation and deterministic sample."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from pipeline.mcauley_multisource import (
    ROW_OFFSET, clean_review, metadata_product, prepare,
)


def test_clean_review_maps_actual_mcauley_fields():
    record = {
        "parent_asin": "B001234567", "asin": "B009999999",
        "rating": 4.0, "title": "Works", "text": "Really good",
        "timestamp": 1609459200000, "helpful_vote": 2,
        "verified_purchase": True, "user_id": "u1", "images": [],
    }
    cleaned = clean_review(record, 9, json.dumps(record))
    assert cleaned["asin"] == "B001234567"  # metadata parent key
    assert cleaned["review_date"] == "2021-01-01"
    assert cleaned["source_row_number"] == ROW_OFFSET + 9
    assert cleaned["stars"] == 4
    assert cleaned["verified_purchase"] == "true"


def test_invalid_rows_are_excluded():
    base = {"parent_asin": "B001234567", "rating": 5, "text": "Good", "timestamp": 1609459200000}
    assert clean_review({**base, "text": "  "}, 1, "{}") is None
    assert clean_review({**base, "rating": 6}, 1, "{}") is None
    assert clean_review({**base, "timestamp": "oops"}, 1, "{}") is None


def test_product_metadata_contract():
    product = {"parent_asin": "B001234567", "title": "A real product", "average_rating": 4.25, "rating_number": 30}
    cleaned = metadata_product(product, 20)
    assert cleaned["asin"] == "B001234567"
    assert cleaned["source_rating"] == "4.25"
    assert cleaned["source_row_number"] == ROW_OFFSET + 20
    assert metadata_product({**product, "title": ""}, 20) is None


def test_prepare_is_repeatable_and_preserves_only_matching_records(tmp_path: Path):
    review_path = tmp_path / "reviews.jsonl"
    meta_path = tmp_path / "meta.jsonl"
    with review_path.open("w", encoding="utf-8") as f:
        for i in range(15):
            obj = {"parent_asin": "B001234567" if i < 12 else "B009999999", "rating": (i % 5) + 1, "title": f"Review {i}", "text": "Genuine review text", "timestamp": 1609459200000 + 86400000 * i}
            f.write(json.dumps(obj) + "\n")
            if i == 0:
                f.write(json.dumps(obj) + "\n")
    meta_path.write_text(json.dumps({"parent_asin": "B001234567", "title": "Item", "average_rating": 4.4, "rating_number": 40}) + "\n", encoding="utf-8")
    out = tmp_path / "processed"
    report = tmp_path / "report.json"
    first = prepare(review_path, meta_path, limit=12, seed=706, candidate_limit=16, output_dir=out, report_path=report)
    original = (out / "mcauley_reviews_clean.csv").read_bytes()
    second = prepare(review_path, meta_path, limit=12, seed=706, candidate_limit=16, output_dir=out, report_path=report)
    assert original == (out / "mcauley_reviews_clean.csv").read_bytes()
    assert first["prepared_reviews"] == second["prepared_reviews"] == 12
    with (out / "mcauley_reviews_clean.csv").open(newline="") as stream:
        hashes = {row["source_row_hash"] for row in csv.DictReader(stream)}
    assert len(hashes) == 12
    assert first["prepared_products"] == 1


def test_prepare_checkpoint_detects_source_timestamp_and_missing_output(tmp_path, capsys):
    import os

    reviews = tmp_path / "reviews.jsonl"
    metadata = tmp_path / "metadata.jsonl"
    report = tmp_path / "report.json"
    reviews.write_text(json.dumps({
        "parent_asin": "B001234567", "rating": 5, "text": "Genuine review",
        "timestamp": 1609459200000,
    }) + "\n")
    metadata.write_text(json.dumps({
        "parent_asin": "B001234567", "title": "Item",
        "average_rating": 4.4, "rating_number": 40,
    }) + "\n")

    options = dict(limit=1, seed=706, candidate_limit=1, output_dir=tmp_path,
                   report_path=report, if_changed=True)
    first = prepare(reviews, metadata, **options)
    capsys.readouterr()
    assert prepare(reviews, metadata, **options) == first
    assert "source files unchanged" in capsys.readouterr().out

    stat = reviews.stat()
    os.utime(reviews, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    changed = prepare(reviews, metadata, **options)
    assert changed["input_version"] != first["input_version"]

    output = tmp_path / "mcauley_reviews_clean.csv"
    output.unlink()
    prepare(reviews, metadata, **options)
    assert output.is_file()
