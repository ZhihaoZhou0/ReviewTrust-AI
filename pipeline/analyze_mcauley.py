"""Compute B1/B2 for sufficiently reviewed McAuley products.

Run from repository root:
    python -m pipeline.analyze_mcauley --min-reviews 10

Reads the already-loaded PostgreSQL records read-only. Never rewrites the
existing DataHive analysis CSVs or the database. Writes separate McAuley
analysis outputs consumed by dashboard.analysis_access.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import psycopg

from nlp.similarity import compute_review_similarity
from nlp.weighted_rating import compute_product_ratings, compute_review_weights
from nlp.pros_cons import (
    build_product_cards,
    extract_aspect_mentions,
    prepare_reviews,
    summarize_pros_cons,
)
from nlp.pros_cons.sentiment import get_sentiment_scorer

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "processed"
B1_OUTPUT = OUTPUT / "mcauley_product_rating_comparison.csv"
B2_OUTPUT = OUTPUT / "mcauley_product_pros_cons_cards.csv"
REPORT = ROOT / "docs" / "mcauley-analysis-report.json"
SOURCE = "mcauley_all_beauty_2023"


def select_eligible_reviews(connection: psycopg.Connection, min_reviews: int = 10) -> pd.DataFrame:
    """All reviews for eligible source-only products; stable order and IDs.

    Mixed-source ASINs are excluded to avoid producing partial product-level
    scores from only one source while the catalog aggregates both sources.
    """
    if min_reviews < 2:
        raise ValueError("min_reviews must be >= 2")
    sql = """
        WITH eligible AS (
            SELECT r.asin
            FROM reviewtrust.reviews AS r
            WHERE r.source_dataset = %(source)s
            GROUP BY r.asin
            HAVING COUNT(*) >= %(min_reviews)s
               AND NOT EXISTS (
                   SELECT 1 FROM reviewtrust.reviews AS other
                   WHERE other.asin = r.asin
                     AND other.source_dataset <> %(source)s
               )
        )
        SELECT r.source_row_number, r.source_row_hash, r.source_review_id,
               r.asin, r.body, r.stars, r.found_helpful,
               r.verified_purchase, r.review_date, r.loaded_at
        FROM reviewtrust.reviews AS r
        JOIN eligible AS e ON e.asin = r.asin
        WHERE r.source_dataset = %(source)s
        ORDER BY r.asin, r.source_row_number
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, {"source": SOURCE, "min_reviews": min_reviews})
        columns = [col.name for col in cursor.description]
        records = cursor.fetchall()
    return pd.DataFrame.from_records(records, columns=columns)


def analyze_reviews(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Reuse existing B1/B2 methods, with a common source-specific review view."""
    if frame.empty:
        raise ValueError("No eligible McAuley reviews found; nothing has been written")
    if frame["source_row_number"].duplicated().any():
        raise ValueError("Duplicate source_row_number in input")
    if frame["asin"].isna().any():
        raise ValueError("Missing ASIN in input")

    source = frame.copy()
    source["body"] = source["body"].fillna("").astype(str)
    source["stars"] = pd.to_numeric(source["stars"], errors="raise")
    source["found_helpful"] = pd.to_numeric(source["found_helpful"], errors="coerce").fillna(0).astype(int)

    # B1 reliability is a duplicate-text heuristic, NOT a fraud probability.
    similar = compute_review_similarity(source, threshold=0.85)
    weighted = compute_review_weights(similar)
    b1 = compute_product_ratings(weighted, min_reviews=2)

    # B2 retains original review evidence; use B1 text reliability weights.
    b2_input = source.copy()
    b2_input["review_weight"] = weighted["text_weight"].to_numpy()
    normalized = prepare_reviews(b2_input, id_column="source_row_number")
    if normalized.empty:
        raise ValueError("Eligible products have no usable review text")
    mentions = extract_aspect_mentions(normalized, scorer=get_sentiment_scorer("lexicon"))
    summary = summarize_pros_cons(mentions, normalized, top_k=5, min_reviews=3, min_share=0.03)
    b2 = build_product_cards(summary, normalized)

    stats = {
        "selected_products": int(frame["asin"].nunique()),
        "selected_reviews": int(len(frame)),
        "b1_products": int(len(b1)),
        "b2_products": int(len(b2)),
        "b2_aspect_mentions": int(len(mentions)),
        "b2_ranked_aspects": int(len(summary)),
    }
    return b1, b2, stats


def db_connect() -> psycopg.Connection:
    return psycopg.connect(
        host=os.getenv("PGHOST", "127.0.0.1"),
        port=int(os.getenv("PGPORT", os.getenv("POSTGRES_PORT", "5433"))),
        dbname=os.getenv("PGDATABASE", os.getenv("POSTGRES_DB", "reviewtrust")),
        user=os.getenv("PGUSER", os.getenv("POSTGRES_USER", "reviewtrust")),
        password=os.getenv("PGPASSWORD", os.getenv("POSTGRES_PASSWORD", "reviewtrust_dev")),
        connect_timeout=10,
        options="-c default_transaction_read_only=on",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-reviews", type=int, default=10)
    parser.add_argument("--if-changed", action="store_true")
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    if args.min_reviews < 2:
        parser.error("--min-reviews must be >= 2")

    with db_connect() as connection:
        frame = select_eligible_reviews(connection, min_reviews=args.min_reviews)
    print(f"Selected {frame['asin'].nunique() if not frame.empty else 0} products and {len(frame)} reviews")
    # Include each row's load/update timestamp and identity so that a
    # membership change also invalidates the checkpoint.
    snapshot = frame[["source_row_number", "source_row_hash", "loaded_at"]]
    version = hashlib.sha256(snapshot.to_csv(index=False).encode()).hexdigest()
    if args.if_changed and all(path.is_file() for path in (args.report, B1_OUTPUT, B2_OUTPUT)):
        previous = json.loads(args.report.read_text(encoding="utf-8"))
        if previous.get("input_version") == version and previous.get("min_reviews_per_product") == args.min_reviews:
            print("McAuley analytics inputs unchanged; keeping B1/B2 outputs")
            return

    b1, b2, stats = analyze_reviews(frame)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)

    # Write atomic files so a failed run cannot erase previous results.
    for data, path in [(b1, B1_OUTPUT), (b2, B2_OUTPUT)]:
        temp = path.with_name(path.name + ".tmp")
        try:
            data.to_csv(temp, index=False)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)

    report = {
        "dataset": SOURCE,
        "input_version": version,
        "min_reviews_per_product": args.min_reviews,
        "selection": "source-only products; mixed-source ASINs excluded",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "b1_method": "existing TF-IDF similarity + review-weighting functions",
        "b2_method": "existing lexicon ABSA",
        **stats,
        "files": [str(B1_OUTPUT.relative_to(ROOT)), str(B2_OUTPUT.relative_to(ROOT))],
        "limitations": "This is a selected subset; results do not represent every McAuley product.",
    }
    checkpoint = args.report.with_suffix(".tmp")
    try:
        checkpoint.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        checkpoint.replace(args.report)
    finally:
        checkpoint.unlink(missing_ok=True)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
