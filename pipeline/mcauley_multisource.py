"""Prepare and import a reproducible McAuley All_Beauty subset.

Designed for ReviewTrust-AI at commit c03357d. This module does not alter
DataHive snapshot files or re-run NLP models. Run from the repository root:

  python -m pipeline.mcauley_multisource prepare --limit 20000
  python -m pipeline.mcauley_multisource load
  python -m pipeline.mcauley_multisource verify

The prepare step streams two independent real data files, applies quality
rules, and writes the SAME cleaned CSV column contract as the DataHive A1
pipeline. The load step adds source provenance, then transactionally inserts
only new products and reviews into the existing shared tables.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import heapq
import json
import os
import re
import shutil
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from pipeline.clean_dataset import PRODUCT_OUTPUT, REVIEW_OUTPUT

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "mcauley"
PROCESSED = ROOT / "data" / "processed"
REPORT = ROOT / "docs" / "mcauley-ingestion-report.json"
PRODUCT_CSV = PROCESSED / "mcauley_products_clean.csv"
REVIEW_CSV = PROCESSED / "mcauley_reviews_clean.csv"
DATASET = "mcauley_all_beauty_2023"
PREPARE_VERSION = 1
ASIN_RE = re.compile(r"^[A-Z0-9]{10}$")
# Original DataHive review row numbers are below one million; the reserved
# source-specific range keeps the existing UNIQUE(source_row_number) intact.
ROW_OFFSET = 1_000_000_000
DOWNLOAD_ROOT = "https://hf.co/datasets/McAuley-Lab/Amazon-Reviews-2023/resolve/main/raw"
REVIEW_URL = f"{DOWNLOAD_ROOT}/review_categories/All_Beauty.jsonl?download=true"
META_URL = f"{DOWNLOAD_ROOT}/meta_categories/meta_All_Beauty.jsonl?download=true"


def download_if_missing(url: str, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file() and destination.stat().st_size > 0:
        print(f"Using existing file: {destination}")
        return destination
    part = destination.with_name(destination.name + ".part")
    try:
        print(f"Downloading {url} ...")
        with urlopen(url, timeout=120) as response, part.open("wb") as out:
            if response.status != 200:
                raise ValueError(f"Expected a complete download, received HTTP {response.status}")
            shutil.copyfileobj(response, out, length=1024 * 1024)
        if part.stat().st_size == 0:
            raise ValueError("Downloaded an empty file")
        part.replace(destination)
    except URLError as error:
        raise RuntimeError(f"Unable to download McAuley data. Place the source file at {destination} and retry.") from error
    finally:
        part.unlink(missing_ok=True)
    return destination


@contextmanager
def open_jsonl(path: Path):
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            yield stream
    else:
        with path.open("r", encoding="utf-8") as stream:
            yield stream


def clean_asin(raw: object) -> str | None:
    candidate = str(raw or "").strip().upper()
    return candidate if ASIN_RE.fullmatch(candidate) else None


def clean_review(obj: dict, line_number: int, raw_line: str) -> dict | None:
    # parent_asin is the product-level key used in McAuley's metadata file.
    asin = clean_asin(obj.get("parent_asin"))
    text = obj.get("text")
    if not asin or not isinstance(text, str) or not text.strip():
        return None
    try:
        rating = float(obj["rating"])
        if not rating.is_integer() or not (1 <= rating <= 5):
            return None
        ms = int(obj["timestamp"])
        review_date = datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date().isoformat()
        votes = obj.get("helpful_vote", 0)
        votes = int(votes) if votes is not None else 0
        if votes < 0 or votes > 2**31 - 1:
            return None
    except (KeyError, ValueError, TypeError, OverflowError, OSError):
        return None
    verified = obj.get("verified_purchase")
    if verified is not None and not isinstance(verified, bool):
        return None
    images = obj.get("images")
    if not isinstance(images, list):
        images = []
    title = obj.get("title")
    user_id = obj.get("user_id")
    return {
        "asin": asin,
        "source_review_id": f"mcauley:All_Beauty:{line_number}",
        "review_url": "",
        "review_title": title.strip() if isinstance(title, str) else "",
        "body": text,
        "review_date": review_date,
        "stars": int(rating),
        "user_id": str(user_id) if user_id is not None else "",
        "variation": "",
        "found_helpful": votes,
        "verified_purchase": "" if verified is None else str(verified).lower(),
        "images": json.dumps(images, ensure_ascii=False),
        "videos": "[]",
        "source_row_number": ROW_OFFSET + line_number,
        "source_row_hash": hashlib.sha256(raw_line.rstrip("\r\n").encode("utf-8")).hexdigest(),
    }


def metadata_product(obj: dict, line_number: int) -> dict | None:
    asin = clean_asin(obj.get("parent_asin"))
    if not asin:
        return None
    title = obj.get("title")
    if not isinstance(title, str) or not title.strip():
        return None
    try:
        rating = float(obj["average_rating"])
        count = int(obj["rating_number"])
        if not (1 <= rating <= 5) or count < 0 or count > 2**63 - 1:
            return None
        # Corresponds to PostgreSQL numeric(3,2).
        if not 1 <= round(rating, 2) <= 5:
            return None
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    images = obj.get("images")
    main_image = ""
    alternate = []
    if isinstance(images, list):
        for idx, image in enumerate(images):
            if isinstance(image, dict):
                url = image.get("large") or image.get("hi_res") or image.get("thumb")
            else:
                url = image if isinstance(image, str) else None
            if isinstance(url, str) and url.startswith(("https://", "http://")):
                if idx == 0 and not main_image:
                    main_image = url
                else:
                    alternate.append(url)
    categories = obj.get("categories")
    if isinstance(categories, list):
        breadcrumbs = " > ".join(str(value) for value in categories if value)
    else:
        breadcrumbs = str(obj.get("main_category") or "All_Beauty")
    description = obj.get("description")
    if isinstance(description, list):
        description = " ".join(str(value) for value in description if value)
    elif not isinstance(description, str):
        description = ""
    # Keep the full optional metadata map only if it is a JSON object.
    details = obj.get("details")
    if not isinstance(details, dict):
        details = {}
    digest = hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    return {
        "asin": asin,
        "title": title.strip(),
        "product_url": f"https://www.amazon.com/dp/{asin}",
        "main_image_url": main_image,
        "alt_images": json.dumps(alternate, ensure_ascii=False),
        "category_breadcrumbs": breadcrumbs,
        "description": description,
        "characteristics": json.dumps(details, ensure_ascii=False, default=str),
        "source_rating": f"{rating:.2f}",
        "source_rating_count": count,
        "source_row_number": ROW_OFFSET + line_number,
        "source_row_hash": digest,
    }


def choose_candidates(path: Path, *, seed: int, candidate_limit: int) -> tuple[list[dict], Counter]:
    """Deterministic, order-independent hash-priority sample of valid reviews."""
    heap: list[tuple[int, int, dict]] = []
    stats = Counter()
    with open_jsonl(path) as stream:
        for row_number, raw_line in enumerate(stream, 1):
            stats["source_review_lines"] += 1
            try:
                obj = json.loads(raw_line)
                if not isinstance(obj, dict):
                    raise ValueError("not a record")
            except (ValueError, TypeError):
                stats["rejected_invalid_json"] += 1
                continue
            record = clean_review(obj, row_number, raw_line)
            if record is None:
                stats["rejected_missing_or_invalid_required_fields"] += 1
                continue
            stats["valid_review_rows"] += 1
            priority = int.from_bytes(hashlib.sha256(f"{seed}:{row_number}".encode()).digest()[:8], "big")
            item = (-priority, -row_number, record)
            if len(heap) < candidate_limit:
                heapq.heappush(heap, item)
            elif item > heap[0]:
                heapq.heapreplace(heap, item)
    return [item[2] for item in heap], stats


def matched_metadata(path: Path, requested_asins: set[str]) -> tuple[dict[str, dict], Counter]:
    products = {}
    stats = Counter()
    with open_jsonl(path) as stream:
        for line_number, raw in enumerate(stream, 1):
            stats["source_metadata_lines"] += 1
            try:
                obj = json.loads(raw)
            except ValueError:
                stats["invalid_metadata_json"] += 1
                continue
            if not isinstance(obj, dict):
                continue
            asin = clean_asin(obj.get("parent_asin"))
            if asin not in requested_asins or asin in products:
                continue
            record = metadata_product(obj, line_number)
            if record:
                products[asin] = record
    stats["matched_valid_products"] = len(products)
    return products, stats


def write_csv(path: Path, columns: list[str], rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".csv.tmp")
    try:
        with temporary.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="raise")
            writer.writeheader()
            writer.writerows(rows)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def file_version(path: Path) -> dict:
    stat = path.stat()
    return {"path": str(path.resolve()), "mtime_ns": stat.st_mtime_ns, "bytes": stat.st_size}


def prepare(
    review_path: Path,
    meta_path: Path,
    *,
    limit: int,
    seed: int,
    candidate_limit: int,
    output_dir: Path = PROCESSED,
    report_path: Path = REPORT,
    if_changed: bool = False,
) -> dict:
    if limit <= 0 or candidate_limit < limit:
        raise ValueError("Require --candidate-limit >= --limit > 0")
    input_paths = [review_path, meta_path]
    output_paths = [output_dir / PRODUCT_CSV.name, output_dir / REVIEW_CSV.name]
    input_version = {
        "prepare_version": PREPARE_VERSION,
        "sources": [file_version(path) for path in input_paths],
        "limit": limit,
        "seed": seed,
        "candidate_limit": candidate_limit,
    }
    if if_changed and report_path.is_file() and all(path.is_file() for path in output_paths):
        try:
            previous = json.loads(report_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previous = {}
        if (
            previous.get("input_version") == input_version
            and previous.get("output_versions") == [file_version(path) for path in output_paths]
        ):
            print("McAuley source files unchanged; keeping prepared CSVs")
            return previous

    candidates, review_stats = choose_candidates(review_path, seed=seed, candidate_limit=candidate_limit)
    products, metadata_stats = matched_metadata(meta_path, {r["asin"] for r in candidates})
    qualifying = [r for r in candidates if r["asin"] in products]
    # Prefer reproducible hash-priority order to taking only the first records.
    qualifying.sort(key=lambda row: hashlib.sha256(f"{seed}:{row['source_row_number'] - ROW_OFFSET}".encode()).digest())
    unique_reviews = {}
    for row in qualifying:
        unique_reviews.setdefault(row["source_row_hash"], row)
    selected = list(unique_reviews.values())[:limit]
    if len(selected) < limit:
        raise RuntimeError(f"Only {len(selected)} matched and valid reviews; requested {limit}. Try a larger --candidate-limit or inspect quality exclusions.")
    selected_products = [products[asin] for asin in sorted({r["asin"] for r in selected})]
    # Final type normalization and dataframe-level data-quality validation.
    # Polars is required for the actual IDS 706 ETL run (requirements/pipeline.txt).
    try:
        import polars as pl
    except ImportError:
        # Offline fixture tests can still exercise parsing without installing
        # the full project's heavy stack. The real ETL should use Polars.
        print("WARNING: Polars not installed; falling back to validated Python records. Install requirements/pipeline.txt for production.")
        used_polars = False
    else:
        frame = pl.DataFrame(selected).with_columns(
            pl.col("stars").cast(pl.Int16),
            pl.col("found_helpful").cast(pl.Int32),
            pl.col("source_row_number").cast(pl.Int64),
            pl.col("review_date").str.strptime(pl.Date, "%Y-%m-%d", strict=True),
        )
        if frame.select(pl.col("source_row_number").n_unique()).item() != frame.height:
            raise ValueError("Duplicate review source row positions after Polars normalization")
        if frame.filter(~pl.col("stars").is_between(1, 5)).height:
            raise ValueError("Polars validation rejected unexpected ratings")
        selected = frame.select(REVIEW_OUTPUT).to_dicts()
        product_frame = pl.DataFrame(selected_products).with_columns(
            pl.col("source_rating").cast(pl.Decimal(3, 2)),
            pl.col("source_rating_count").cast(pl.Int64),
        )
        selected_products = product_frame.select(PRODUCT_OUTPUT).to_dicts()
        used_polars = True
    if [file_version(path) for path in input_paths] != input_version["sources"]:
        raise RuntimeError("McAuley source files changed during preparation; retry with a stable snapshot")
    write_csv(output_paths[0], PRODUCT_OUTPUT, selected_products)
    write_csv(output_paths[1], REVIEW_OUTPUT, selected)
    report = {
        "dataset": DATASET,
        "input_version": input_version,
        "output_versions": [file_version(path) for path in output_paths],
        "polars_transformation_applied": used_polars,
        "source_review_file": str(review_path),
        "source_metadata_file": str(meta_path),
        "sampling": {"method": "deterministic_sha256_priority_after_quality_filter", "seed": seed, "candidate_limit": candidate_limit, "selected_reviews": len(selected)},
        "source_review_counts": dict(review_stats),
        "source_metadata_counts": dict(metadata_stats),
        "matched_candidate_reviews": len(qualifying),
        "prepared_products": len(selected_products),
        "prepared_reviews": len(selected),
        "notes": "Only records with valid product metadata are included. Sampling is reproducible, not necessarily representative of the complete category after quality filtering.",
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = report_path.with_name(report_path.name + ".tmp")
    try:
        temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temporary.replace(report_path)
    finally:
        temporary.unlink(missing_ok=True)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return report


def get_connection():
    import psycopg
    return psycopg.connect(
        host=os.getenv("PGHOST", "127.0.0.1"),
        port=os.getenv("PGPORT", "5433"),
        dbname=os.getenv("PGDATABASE", "reviewtrust"),
        user=os.getenv("PGUSER", "reviewtrust"),
        password=os.getenv("PGPASSWORD", "reviewtrust_dev"),
    )


def csv_rows(path: Path, columns: list[str]) -> list[dict]:
    with path.open("r", newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != columns:
            raise ValueError(f"Incorrect cleaned CSV columns in {path}: {reader.fieldnames}")
        return list(reader)


def load(*, output_dir: Path = PROCESSED, allow_review_updates: bool = False):
    """Merge McAuley rows while leaving existing DataHive rows untouched."""
    products = csv_rows(output_dir / PRODUCT_CSV.name, PRODUCT_OUTPUT)
    reviews = csv_rows(output_dir / REVIEW_CSV.name, REVIEW_OUTPUT)
    if not products or not reviews:
        raise ValueError("Missing prepared rows; run 'prepare' first")
    product_asins = {row["asin"] for row in products}
    if len(product_asins) != len(products):
        raise ValueError("Duplicate prepared product ASIN")
    if any(row["asin"] not in product_asins for row in reviews):
        raise ValueError("Orphan review detected before database load")
    numbers = [int(row["source_row_number"]) for row in reviews]
    if len(numbers) != len(set(numbers)) or min(numbers) <= ROW_OFFSET:
        raise ValueError("Invalid or duplicate source row numbers")

    with get_connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                migration = (ROOT / "database" / "migrate_multisource.sql").read_text(encoding="utf-8")
                cur.execute(migration)
                # Stage rows before insertion, enabling content checks and safe reruns.
                # Stage only the columns being imported. Copying the entire
                # target table with LIKE also copies NOT NULL for review_pk,
                # but its GENERATED AS IDENTITY behavior is not copied by
                # INCLUDING DEFAULTS. The COPY then fails before inserting.
                # The real target table still generates review_pk on INSERT.
                cur.execute(
                    "CREATE TEMP TABLE mcauley_stage_products ON COMMIT DROP AS "
                    "SELECT " + ",".join(PRODUCT_OUTPUT) + ",source_dataset "
                    "FROM reviewtrust.products WHERE FALSE"
                )
                cur.execute(
                    "CREATE TEMP TABLE mcauley_stage_reviews ON COMMIT DROP AS "
                    "SELECT " + ",".join(REVIEW_OUTPUT) + ",source_dataset "
                    "FROM reviewtrust.reviews WHERE FALSE"
                )
                with cur.copy(
                    "COPY mcauley_stage_products (" + ",".join(PRODUCT_OUTPUT) + ",source_dataset) FROM STDIN"
                ) as copy:
                    for row in products:
                        copy.write_row([row[name] if row[name] != "" else None for name in PRODUCT_OUTPUT] + [DATASET])
                with cur.copy(
                    "COPY mcauley_stage_reviews (" + ",".join(REVIEW_OUTPUT) + ",source_dataset) FROM STDIN"
                ) as copy:
                    for row in reviews:
                        copy.write_row([row[name] if row[name] != "" else None for name in REVIEW_OUTPUT] + [DATASET])
                # Existing DataHive products are never overwritten. A matching
                # ASIN can be referenced by both sources without adding a
                # second product PK.
                cur.execute("""
                    SELECT COUNT(*) FROM mcauley_stage_products s
                    JOIN reviewtrust.products p ON p.asin=s.asin
                    WHERE p.source_dataset=%s AND p.source_row_hash<>s.source_row_hash
                """, (DATASET,))
                if cur.fetchone()[0]:
                    raise ValueError("Existing McAuley product metadata differs; refusing to overwrite it")
                cur.execute("""
                    INSERT INTO reviewtrust.products (""" + ",".join(PRODUCT_OUTPUT) + ",source_dataset) " +
                    "SELECT " + ",".join(PRODUCT_OUTPUT) + ",source_dataset FROM mcauley_stage_products WHERE TRUE " +
                    "ON CONFLICT (asin) DO NOTHING")
                inserted_products = cur.rowcount
                # An original line number is usable as an update key only for
                # snapshots known to retain their row order and review identity.
                conflict_action = "DO NOTHING"
                if allow_review_updates:
                    assignments = ", ".join(
                        f"{column} = EXCLUDED.{column}"
                        for column in REVIEW_OUTPUT
                        if column != "source_row_number"
                    )
                    conflict_action = f"""
                        DO UPDATE SET {assignments}, loaded_at = clock_timestamp()
                        WHERE target.source_dataset = EXCLUDED.source_dataset
                          AND target.source_review_id = EXCLUDED.source_review_id
                          AND target.asin = EXCLUDED.asin
                          AND target.user_id IS NOT DISTINCT FROM EXCLUDED.user_id
                          AND target.review_date = EXCLUDED.review_date
                          AND target.source_row_hash <> EXCLUDED.source_row_hash
                    """
                cur.execute(
                    "INSERT INTO reviewtrust.reviews AS target ("
                    + ",".join(REVIEW_OUTPUT) + ",source_dataset) "
                    "SELECT " + ",".join(REVIEW_OUTPUT) + ",source_dataset "
                    "FROM mcauley_stage_reviews WHERE TRUE "
                    "ON CONFLICT (source_row_number) " + conflict_action
                )
                written_reviews = cur.rowcount
                cur.execute("""
                    SELECT COUNT(*) FROM mcauley_stage_reviews s
                    JOIN reviewtrust.reviews r ON r.source_row_number=s.source_row_number
                    WHERE r.source_dataset=s.source_dataset AND r.source_row_hash=s.source_row_hash
                """)
                if cur.fetchone()[0] != len(reviews):
                    raise ValueError("Review source-position collision with different content or identity")
    print(f"McAuley load complete: {inserted_products} new products, {written_reviews} inserted or updated reviews. Reruns do not duplicate rows.")


def verify(*, expected_sample_size: int | None = None):
    prepared = None
    if expected_sample_size is not None:
        prepared = csv_rows(REVIEW_CSV, REVIEW_OUTPUT)
        if expected_sample_size <= 0 or len(prepared) != expected_sample_size:
            raise ValueError(f"Expected {expected_sample_size} prepared McAuley reviews, found {len(prepared)}")
        if len({row["source_row_number"] for row in prepared}) != len(prepared):
            raise ValueError("Prepared McAuley sample has duplicate source positions")

    with get_connection() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        with conn.cursor() as cur:
            cur.execute("SELECT source_dataset, COUNT(*) FROM reviewtrust.reviews GROUP BY source_dataset ORDER BY source_dataset")
            print("Reviews by source:", cur.fetchall())
            cur.execute("SELECT source_dataset, COUNT(*) FROM reviewtrust.products GROUP BY source_dataset ORDER BY source_dataset")
            print("Products by source:", cur.fetchall())
            cur.execute("SELECT COUNT(*) FROM reviewtrust.reviews r LEFT JOIN reviewtrust.products p ON p.asin=r.asin WHERE p.asin IS NULL")
            orphans = cur.fetchone()[0]
            print("Orphan reviews:", orphans)
            cur.execute("SELECT COUNT(*) FROM reviewtrust.reviews WHERE source_dataset=%s", (DATASET,))
            if not cur.fetchone()[0] or orphans:
                raise ValueError("McAuley reviews are missing or orphan reviews exist")
            if prepared is not None:
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM unnest(%s::bigint[], %s::char(64)[]) AS sample(row_number, row_hash)
                    JOIN reviewtrust.reviews AS r
                      ON r.source_row_number = sample.row_number
                     AND r.source_row_hash = sample.row_hash
                     AND r.source_dataset = %s
                    """,
                    (
                        [int(row["source_row_number"]) for row in prepared],
                        [row["source_row_hash"] for row in prepared],
                        DATASET,
                    ),
                )
                matched = cur.fetchone()[0]
                print(f"Prepared McAuley sample verified: {matched}/{expected_sample_size} reviews")
                if matched != expected_sample_size:
                    raise ValueError("Prepared McAuley reviews are missing or differ from PostgreSQL")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare", help="Download, validate and sample genuine McAuley rows")
    prep.add_argument("--limit", type=int, default=20000)
    prep.add_argument("--seed", type=int, default=706)
    prep.add_argument("--candidate-limit", type=int, default=80000)
    prep.add_argument("--reviews-path", type=Path)
    prep.add_argument("--meta-path", type=Path)
    prep.add_argument("--report", type=Path, default=REPORT)
    prep.add_argument("--if-changed", action="store_true")
    loader = sub.add_parser("load", help="Transactionally load prepared CSVs into PostgreSQL")
    loader.add_argument(
        "--allow-review-updates", action="store_true",
        help="Apply review edits only from a snapshot with stable source row positions",
    )
    verifier = sub.add_parser("verify", help="Verify database integrity and optionally match the prepared sample")
    verifier.add_argument("--expected-sample-size", type=int)
    args = parser.parse_args()
    if args.command == "prepare":
        review_file = args.reviews_path or download_if_missing(REVIEW_URL, RAW / "All_Beauty.jsonl")
        meta_file = args.meta_path or download_if_missing(META_URL, RAW / "meta_All_Beauty.jsonl")
        prepare(
            review_file, meta_file, limit=args.limit, seed=args.seed,
            candidate_limit=args.candidate_limit, report_path=args.report, if_changed=args.if_changed,
        )
    elif args.command == "load":
        load(allow_review_updates=args.allow_review_updates)
    else:
        verify(expected_sample_size=args.expected_sample_size)


if __name__ == "__main__":
    main()
