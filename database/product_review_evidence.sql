-- Run with psql -X -v ON_ERROR_STOP=1 -f database/product_review_evidence.sql.
-- Add --csv on the psql command line to export exactly one aggregate row.
\set ON_ERROR_STOP on

BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;

-- Keep the inference unit at one product. Exact repeats remain in storage.
-- The per-hash mean also avoids choosing an arbitrary row from a hash group.
WITH hash_groups AS (
    SELECT asin, source_row_hash, count(*) AS copies, sum(stars) AS star_sum
    FROM reviewtrust.reviews
    WHERE source_dataset = 'datahive'
    GROUP BY asin, source_row_hash
), product_evidence AS (
    SELECT asin, sum(copies) AS review_rows, count(*) AS unique_records,
           sum(star_sum) / sum(copies) AS raw_mean,
           avg(star_sum::numeric / copies) AS unique_mean
    FROM hash_groups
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
           abs(e.raw_mean - e.unique_mean) AS duplicate_effect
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
)
SELECT c.*, s.*
FROM coverage c CROSS JOIN rating_summary s;

COMMIT;
