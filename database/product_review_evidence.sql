-- Run with psql -X -v ON_ERROR_STOP=1 -f database/product_review_evidence.sql.
-- Add --csv on the psql command line to export exactly one aggregate row.
\set ON_ERROR_STOP on

BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;

-- Keep the inference unit at one product. Exact repeats remain in storage.
-- The per-hash mean also avoids choosing an arbitrary row from a hash group.
WITH hash_groups AS (
    SELECT asin, source_row_hash, count(*) AS copies, sum(stars) AS star_sum,
           count(*) FILTER (WHERE stars <= 2) AS low_star_rows,
           min(review_date) AS review_date
    FROM reviewtrust.reviews
    WHERE source_dataset = 'datahive'
    GROUP BY asin, source_row_hash
), snapshot AS (
    -- Anchor the two adjacent 90-day windows to the loaded snapshot.
    SELECT max(review_date) AS snapshot_end FROM hash_groups
), dated_records AS (
    SELECT h.*, h.star_sum::numeric / h.copies AS record_stars,
           CASE
               WHEN h.review_date >= s.snapshot_end - 89 THEN 'latest'
               WHEN h.review_date >= s.snapshot_end - 179 THEN 'previous'
           END AS review_window
    FROM hash_groups h CROSS JOIN snapshot s
), product_evidence AS (
    SELECT asin, sum(copies) AS review_rows, count(*) AS unique_records,
           sum(star_sum) / sum(copies) AS raw_mean,
           avg(record_stars) AS unique_mean,
           avg(low_star_rows::numeric / copies) AS low_star_share,
           count(*) FILTER (WHERE review_window = 'latest') AS latest_records,
           count(*) FILTER (WHERE review_window = 'previous') AS previous_records,
           avg(record_stars) FILTER (WHERE review_window = 'latest') AS latest_mean,
           avg(record_stars) FILTER (WHERE review_window = 'previous') AS previous_mean
    FROM dated_records
    GROUP BY asin
), coverage AS (
    SELECT count(*) AS catalog_products, count(e.asin) AS reviewed_products,
           count(*) FILTER (WHERE e.unique_records < 10) AS fewer_than_10,
           count(*) FILTER (WHERE e.unique_records BETWEEN 10 AND 49) AS from_10_to_49,
           count(*) FILTER (WHERE e.unique_records >= 50) AS at_least_50
    FROM reviewtrust.products p
    LEFT JOIN product_evidence e USING (asin)
    WHERE p.source_dataset = 'datahive'
), differences AS (
    SELECT e.review_rows - e.unique_records AS excess_repeat_rows,
           e.unique_mean - p.source_rating AS listing_gap,
           abs(e.raw_mean - e.unique_mean) AS duplicate_effect,
           p.source_rating AS listing_rating, e.unique_mean,
           e.low_star_share, e.latest_records, e.previous_records,
           e.latest_mean - e.previous_mean AS window_gap
    FROM product_evidence e
    JOIN reviewtrust.products p USING (asin)
    WHERE p.source_dataset = 'datahive' AND e.unique_records >= 50
), rating_summary AS (
    SELECT count(*) FILTER (WHERE excess_repeat_rows > 0) AS products_with_repeats,
           count(*) FILTER (WHERE duplicate_effect >= 0.10) AS repeat_shift_at_least_point_one,
           round((percentile_cont(0.95) WITHIN GROUP (ORDER BY duplicate_effect))::numeric, 3)
               AS repeat_shift_p95_stars,
           round((percentile_cont(0.50) WITHIN GROUP (ORDER BY abs(listing_gap)))::numeric, 3)
               AS median_absolute_listing_gap_stars,
           count(*) FILTER (WHERE listing_gap <= -0.50) AS below_at_least_half_star,
           count(*) FILTER (WHERE listing_gap > -0.50 AND listing_gap <= -0.25) AS below_quarter_to_half,
           count(*) FILTER (WHERE listing_gap > -0.25 AND listing_gap < 0.25) AS within_quarter_star,
           count(*) FILTER (WHERE listing_gap >= 0.25 AND listing_gap < 0.50) AS above_quarter_to_half,
           count(*) FILTER (WHERE listing_gap >= 0.50) AS above_at_least_half_star
    FROM differences
), risk_summary AS (
    SELECT count(*) FILTER (WHERE listing_rating >= 4.50) AS high_listing_products,
           count(*) FILTER (WHERE listing_rating >= 4.50 AND low_star_share >= 0.05)
               AS high_listing_with_five_pct_low,
           count(*) FILTER (WHERE listing_rating >= 4.50 AND low_star_share >= 0.10)
               AS high_listing_with_ten_pct_low,
           count(*) FILTER (WHERE unique_mean >= 4.50) AS high_sample_products,
           count(*) FILTER (WHERE unique_mean >= 4.50 AND low_star_share >= 0.05)
               AS high_sample_with_five_pct_low,
           count(*) FILTER (WHERE unique_mean >= 4.50 AND low_star_share >= 0.10)
               AS high_sample_with_ten_pct_low
    FROM differences
), window_summary AS (
    SELECT count(*) AS comparable_window_products,
           count(*) FILTER (WHERE window_gap <= -0.50) AS latest_lower_by_half_star,
           count(*) FILTER (WHERE window_gap >= 0.50) AS latest_higher_by_half_star,
           round((percentile_cont(0.50) WITHIN GROUP (ORDER BY abs(window_gap)))::numeric, 3)
               AS median_absolute_window_gap_stars
    FROM differences
    WHERE latest_records >= 20 AND previous_records >= 20
)
SELECT c.*, s.*, r.*, t.snapshot_end, w.*
FROM coverage c CROSS JOIN rating_summary s CROSS JOIN risk_summary r
CROSS JOIN snapshot t CROSS JOIN window_summary w;

COMMIT;
