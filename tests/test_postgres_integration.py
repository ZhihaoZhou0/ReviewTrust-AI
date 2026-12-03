"""Run the production loaders and analytics against a disposable PostgreSQL database."""

import csv
import json
import os
import subprocess
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from pipeline import incremental
from pipeline import mcauley_multisource as mcauley
from pipeline.clean_dataset import PRODUCT_OUTPUT, REVIEW_OUTPUT

pytestmark = pytest.mark.postgres

DATABASE_SQL = Path(__file__).resolve().parents[1] / "database"
SHARED_ASIN = "B000000001"
BEAUTY_ASIN = "B000000002"


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def run_psql(dsn, cwd, *arguments):
    result = subprocess.run(
        [
            "psql",
            "-X",
            "-w",
            "-q",
            "-v",
            "ON_ERROR_STOP=1",
            "--dbname",
            dsn,
            *arguments,
        ],
        check=False,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def product_metadata(asin, title):
    return {
        "parent_asin": asin,
        "title": title,
        "average_rating": 4.5,
        "rating_number": 10,
    }


def source_review(asin, **overrides):
    return {
        "parent_asin": asin,
        "rating": 5,
        "text": "Fixture review",
        "timestamp": 1609459200000,
        "user_id": "fixture-user",
        **overrides,
    }


def datahive_review(position, date, digest=None):
    raw = source_review(SHARED_ASIN)
    row = mcauley.clean_review(raw, position, json.dumps(raw))
    return {
        **row,
        "source_row_number": position,
        "source_review_id": f"fixture-{position}",
        "review_date": date,
        "source_row_hash": digest or f"{position:064x}",
    }


@pytest.fixture
def postgres_dsn(tmp_path):
    server_dsn = os.getenv("REVIEWTRUST_TEST_DB_DSN")
    if not server_dsn:
        pytest.skip("Set REVIEWTRUST_TEST_DB_DSN to run PostgreSQL integration tests")

    database_name = f"reviewtrust_test_{uuid4().hex}"
    name = sql.Identifier(database_name)
    dsn = make_conninfo(server_dsn, dbname=database_name, connect_timeout=5)
    with psycopg.connect(server_dsn, autocommit=True, connect_timeout=5) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(name))
        try:
            processed = tmp_path / "data" / "processed"
            processed.mkdir(parents=True)
            product = mcauley.metadata_product(
                product_metadata(SHARED_ASIN, "DataHive catalog"), 1
            )
            write_csv(
                processed / "products_clean.csv",
                PRODUCT_OUTPUT,
                [{**product, "source_row_number": 1}],
            )
            run_psql(
                dsn,
                tmp_path,
                "--single-transaction",
                "-f",
                str(DATABASE_SQL / "schema.sql"),
                "-f",
                str(DATABASE_SQL / "etl_batches.sql"),
                "-f",
                str(DATABASE_SQL / "migrate_multisource.sql"),
                "-f",
                str(DATABASE_SQL / "load_datahive_products.sql"),
            )
            yield dsn
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(name))


def test_incremental_replay_and_conflict_are_atomic(
    postgres_dsn, tmp_path, monkeypatch
):
    reviews_path = tmp_path / "reviews_clean.csv"
    first = datahive_review(1, "2020-02-01")
    repeated = {**first, "source_row_number": 2}
    write_csv(reviews_path, REVIEW_OUTPUT, [first, repeated])
    monkeypatch.setattr(incremental, "REVIEWS_CSV", reviews_path)
    monkeypatch.setattr(
        incremental,
        "get_connection",
        lambda: psycopg.connect(postgres_dsn, autocommit=True),
    )

    incremental.run_incremental(batch_size=10)
    with psycopg.connect(postgres_dsn, autocommit=True) as conn:
        reviews = "SELECT review_pk, source_row_number, loaded_at FROM reviewtrust.reviews ORDER BY source_row_number"
        checkpoint = "SELECT status, inserted_rows, completed_at FROM reviewtrust.etl_batches ORDER BY status"
        stored = conn.execute(reviews).fetchall()
        batch = conn.execute(checkpoint).fetchall()
        assert [row[1] for row in stored] == [1, 2]
        assert [row[:2] for row in batch] == [("completed", 2)]

        incremental.run_incremental(batch_size=10)
        assert conn.execute(reviews).fetchall() == stored
        assert conn.execute(checkpoint).fetchall() == batch

        new_row = datahive_review(3, "2020-03-01")
        changed = {**first, "source_row_hash": "a" * 64}
        write_csv(reviews_path, REVIEW_OUTPUT, [new_row, changed])
        with pytest.raises(
            ValueError, match="Source row positions do not match stored reviews"
        ):
            incremental.run_incremental(batch_size=10)
        assert conn.execute(reviews).fetchall() == stored
        assert conn.execute(
            "SELECT status FROM reviewtrust.etl_batches ORDER BY status"
        ).fetchall() == [
            ("completed",),
            ("failed",),
        ]


@pytest.fixture
def prepared_sample(postgres_dsn, tmp_path, monkeypatch):
    reviews = tmp_path / "reviews.jsonl"
    metadata = tmp_path / "metadata.jsonl"
    reviews.write_text(
        "".join(
            json.dumps(row) + "\n"
            for row in [source_review(SHARED_ASIN), source_review(BEAUTY_ASIN)]
        ),
        encoding="utf-8",
    )
    metadata.write_text(
        "".join(
            json.dumps(product_metadata(asin, "McAuley catalog")) + "\n"
            for asin in [SHARED_ASIN, BEAUTY_ASIN]
        ),
        encoding="utf-8",
    )
    mcauley.prepare(
        reviews,
        metadata,
        limit=2,
        seed=706,
        candidate_limit=2,
        output_dir=tmp_path,
        report_path=tmp_path / "report.json",
    )
    sample = tmp_path / mcauley.REVIEW_CSV.name
    monkeypatch.setattr(mcauley, "REVIEW_CSV", sample)
    monkeypatch.setattr(
        mcauley, "get_connection", lambda: psycopg.connect(postgres_dsn)
    )
    return sample


def test_mcauley_replay_verification_and_guarded_update(postgres_dsn, prepared_sample):
    mcauley.load(output_dir=prepared_sample.parent)
    mcauley.verify(expected_sample_size=2)
    with psycopg.connect(postgres_dsn, autocommit=True) as conn:
        review_query = (
            "SELECT review_pk, source_row_hash, body, loaded_at FROM reviewtrust.reviews "
            "WHERE asin = %s AND source_dataset = %s"
        )
        identity = (SHARED_ASIN, mcauley.DATASET)
        original = conn.execute(review_query, identity).fetchone()
        product = conn.execute(
            "SELECT title, source_dataset FROM reviewtrust.products WHERE asin = %s",
            (SHARED_ASIN,),
        ).fetchone()
        assert product == ("DataHive catalog", "datahive")

        mcauley.load(output_dir=prepared_sample.parent)
        assert conn.execute(review_query, identity).fetchone() == original
        assert conn.execute("SELECT count(*) FROM reviewtrust.reviews").fetchone() == (
            2,
        )

        rows = mcauley.csv_rows(prepared_sample, REVIEW_OUTPUT)
        changed = next(row for row in rows if row["asin"] == SHARED_ASIN)
        changed.update(body="Edited fixture review", source_row_hash="b" * 64)
        write_csv(prepared_sample, REVIEW_OUTPUT, rows)

        with pytest.raises(ValueError, match="missing or differ"):
            mcauley.verify(expected_sample_size=2)
        with pytest.raises(ValueError, match="Review source-position collision"):
            mcauley.load(output_dir=prepared_sample.parent)
        assert conn.execute(review_query, identity).fetchone() == original

        mcauley.load(output_dir=prepared_sample.parent, allow_review_updates=True)
        updated = conn.execute(review_query, identity).fetchone()
        assert updated[:3] == (original[0], "b" * 64, "Edited fixture review")
        assert updated[3] > original[3]
        mcauley.verify(expected_sample_size=2)

        changed.update(user_id="different-user", source_row_hash="c" * 64)
        write_csv(prepared_sample, REVIEW_OUTPUT, rows)
        with pytest.raises(ValueError, match="Review source-position collision"):
            mcauley.load(output_dir=prepared_sample.parent, allow_review_updates=True)
        assert conn.execute(review_query, identity).fetchone() == updated


def test_sql_exports_reconcile_sources_and_calendar(
    postgres_dsn, prepared_sample, tmp_path
):
    rows = [
        datahive_review(1, "2020-01-15"),
        datahive_review(2, "2020-02-02"),
        datahive_review(3, "2020-02-02", digest=f"{2:064x}"),
        datahive_review(4, "2021-02-03"),
        datahive_review(5, "2021-03-10"),
    ]
    rows[0]["body"] = "\t  "
    with psycopg.connect(postgres_dsn, autocommit=True) as conn:
        batch_id = incremental.make_batch_id(rows, 1)
        assert incremental.load_batch(conn, rows, batch_id, 1) == 5
    mcauley.load(output_dir=prepared_sample.parent)
    run_psql(
        postgres_dsn,
        tmp_path,
        "-v",
        "export_csv=true",
        "-f",
        str(DATABASE_SQL / "data_quality.sql"),
    )

    def output(filename):
        with (tmp_path / filename).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    coverage = output("01_source_coverage.csv")
    assert [
        (
            row["catalog_products"],
            row["reviewed_products"],
            row["shared_reviewed_products"],
            row["reviews"],
        )
        for row in coverage
    ] == [("1", "1", "1", "5"), ("1", "2", "1", "2")]
    ratings = output("02_rating_distribution.csv")
    assert len(ratings) == 10
    assert [(row["stars"], row["reviews"]) for row in ratings[:5]] == [
        ("1", "0"),
        ("2", "0"),
        ("3", "0"),
        ("4", "0"),
        ("5", "5"),
    ]
    missing = {
        (row["source_dataset"], row["field"]): row["missing_count"]
        for row in output("03_missingness.csv")
    }
    assert missing["datahive", "body"] == "1"
    assert missing[mcauley.DATASET, "review_url"] == "2"
    repeated = {
        row["check_name"]: row["excess_rows"]
        for row in output("04_duplicate_checks.csv")
        if row["source_dataset"] == "datahive"
    }
    assert repeated == {
        "source_review_id": "0",
        "source_row_hash": "1",
        "source_row_number": "0",
    }
    integrity = output("05_integrity_checks.csv")
    assert [
        (row["orphan_reviews"], row["out_of_range_review_ratings"]) for row in integrity
    ] == [
        ("0", "0"),
        ("0", "0"),
    ]
    months = {
        row["month"]: row
        for row in output("06_monthly_trends.csv")
        if row["source_dataset"] == "datahive"
    }
    assert months["2020-03-01"]["reviews"] == "0"
    assert months["2021-01-01"]["yoy_change_pct"] == ""  # Prior-year boundary.
    assert months["2021-02-01"]["yoy_change_pct"] == "-50.00"
    assert months["2021-03-01"]["yoy_change_pct"] == ""  # Current boundary.


def test_product_evidence_separates_rating_gap_from_duplicate_effect(postgres_dsn, tmp_path):
    previous = [(position, "2020-04-01", 1 if position <= 3 else 4)
                for position in range(1, 26)]
    latest = [(position, "2020-04-02", 3) for position in range(26, 50)]
    latest.append((50, "2020-06-30", 3))
    unique = [
        {**datahive_review(position, review_date), "stars": stars}
        for position, review_date, stars in previous + latest
    ]
    repeated = [
        {**unique[0], "source_row_number": position} for position in range(51, 71)
    ]
    rows = unique + repeated
    with psycopg.connect(postgres_dsn, autocommit=True) as conn:
        batch_id = incremental.make_batch_id(rows, 1)
        assert incremental.load_batch(conn, rows, batch_id, 1) == 70

    (summary,) = csv.DictReader(
        run_psql(
            postgres_dsn,
            tmp_path,
            "--csv",
            "-f",
            str(DATABASE_SQL / "product_review_evidence.sql"),
        ).splitlines()
    )
    assert summary["at_least_50"] == "1"
    assert summary["products_with_repeats"] == "1"
    assert summary["repeat_shift_at_least_point_one"] == "1"
    assert summary["median_absolute_listing_gap_stars"] == "1.180"
    assert summary["below_at_least_half_star"] == "1"
    assert summary["within_quarter_star"] == "0"
    assert summary["high_listing_products"] == "1"
    assert summary["high_listing_with_five_pct_low"] == "1"
    assert summary["high_listing_with_ten_pct_low"] == "0"
    assert summary["high_sample_products"] == "0"
    assert summary["snapshot_end"] == "2020-06-30"
    assert summary["comparable_window_products"] == "1"
    assert summary["latest_lower_by_half_star"] == "1"
    assert summary["latest_higher_by_half_star"] == "0"
    assert summary["median_absolute_window_gap_stars"] == "0.640"
