-- Run with psql -X -v ON_ERROR_STOP=1 -f database/data_quality.sql.
-- Set -v export_csv=true to write six CSVs to psql's working directory.
\set ON_ERROR_STOP on
\if :{?export_csv}
\else
    \set export_csv false
\endif
\if :export_csv
    \pset format csv
\endif

BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;

-- 1. Source coverage. Product ownership and product review coverage are distinct.
\if :export_csv
    \o 01_source_coverage.csv
\endif
WITH product_sources AS (
    SELECT source_dataset, count(*) AS catalog_products
    FROM reviewtrust.products
    GROUP BY source_dataset
), review_sources AS (
    SELECT source_dataset, count(*) AS reviews, count(DISTINCT asin) AS reviewed_products
    FROM reviewtrust.reviews
    GROUP BY source_dataset
), shared_asins AS (
    SELECT asin
    FROM reviewtrust.reviews
    GROUP BY asin
    HAVING count(DISTINCT source_dataset) > 1
), shared_coverage AS (
    SELECT r.source_dataset, count(DISTINCT r.asin) AS shared_reviewed_products
    FROM reviewtrust.reviews AS r
    JOIN shared_asins AS s USING (asin)
    GROUP BY r.source_dataset
)
SELECT source_dataset, coalesce(p.catalog_products, 0) AS catalog_products,
       coalesce(r.reviewed_products, 0) AS reviewed_products,
       coalesce(s.shared_reviewed_products, 0) AS shared_reviewed_products,
       coalesce(r.reviews, 0) AS reviews,
       round(r.reviews::numeric / nullif(r.reviewed_products, 0), 2) AS reviews_per_reviewed_product
FROM product_sources AS p
FULL JOIN review_sources AS r USING (source_dataset)
LEFT JOIN shared_coverage AS s USING (source_dataset)
ORDER BY source_dataset;

-- 2. Rating distribution, including zero-count buckets. Shares use source review totals.
\if :export_csv
    \o 02_rating_distribution.csv
\endif
WITH counts AS (
    SELECT source_dataset, stars, count(*) AS reviews
    FROM reviewtrust.reviews
    GROUP BY source_dataset, stars
), totals AS (
    SELECT source_dataset, sum(reviews) AS source_reviews
    FROM counts
    GROUP BY source_dataset
)
SELECT t.source_dataset, rating.stars, coalesce(c.reviews, 0) AS reviews,
       t.source_reviews,
       round(100.0 * coalesce(c.reviews, 0) / t.source_reviews, 3) AS share_pct
FROM totals AS t
CROSS JOIN generate_series(1, 5) AS rating(stars)
LEFT JOIN counts AS c ON c.source_dataset = t.source_dataset AND c.stars = rating.stars
ORDER BY t.source_dataset, rating.stars;

-- 3. Missingness combines null and whitespace-only text. False and zero are observed values.
\if :export_csv
    \o 03_missingness.csv
\endif
WITH completeness AS (
    SELECT source_dataset, count(*) AS reviews,
           count(*) FILTER (WHERE body IS NULL OR body !~ '[^[:space:]]') AS body_missing,
           count(*) FILTER (WHERE review_title IS NULL OR review_title !~ '[^[:space:]]') AS title_missing,
           count(*) FILTER (WHERE user_id IS NULL OR user_id !~ '[^[:space:]]') AS user_missing,
           count(*) FILTER (WHERE review_url IS NULL OR review_url !~ '[^[:space:]]') AS url_missing,
           count(*) FILTER (WHERE variation IS NULL OR variation !~ '[^[:space:]]') AS variation_missing,
           count(*) FILTER (WHERE verified_purchase IS NULL) AS verified_missing,
           count(*) FILTER (WHERE found_helpful IS NULL) AS helpful_missing
    FROM reviewtrust.reviews
    GROUP BY source_dataset
)
SELECT source_dataset, field, reviews, missing_count,
       round(100.0 * missing_count / reviews, 3) AS missing_pct
FROM completeness
CROSS JOIN LATERAL (VALUES
    ('body', body_missing), ('review_title', title_missing), ('user_id', user_missing),
    ('review_url', url_missing), ('variation', variation_missing),
    ('verified_purchase', verified_missing), ('found_helpful', helpful_missing)
) AS metrics(field, missing_count)
ORDER BY source_dataset, field;

-- 4. Within-source repetition by source position, source review ID and source hash.
-- These checks overlap. Excess rows count observations beyond one per repeated key.
\if :export_csv
    \o 04_duplicate_checks.csv
\endif
WITH repeated AS (
    SELECT source_dataset, 'source_row_number' AS check_name, count(*) AS copies
    FROM reviewtrust.reviews
    GROUP BY source_dataset, source_row_number HAVING count(*) > 1
    UNION ALL
    SELECT source_dataset, 'source_review_id', count(*)
    FROM reviewtrust.reviews
    GROUP BY source_dataset, source_review_id HAVING count(*) > 1
    UNION ALL
    SELECT source_dataset, 'source_row_hash', count(*)
    FROM reviewtrust.reviews
    GROUP BY source_dataset, source_row_hash HAVING count(*) > 1
), totals AS (
    SELECT source_dataset, count(*) AS reviews
    FROM reviewtrust.reviews
    GROUP BY source_dataset
)
SELECT t.source_dataset, checks.check_name, t.reviews,
       count(r.copies) AS repeated_keys, coalesce(sum(r.copies), 0) AS rows_in_repeated_keys,
       coalesce(sum(r.copies - 1), 0) AS excess_rows,
       round(100.0 * coalesce(sum(r.copies - 1), 0) / t.reviews, 3) AS excess_pct
FROM totals AS t
CROSS JOIN (VALUES ('source_row_number'), ('source_review_id'), ('source_row_hash')) AS checks(check_name)
LEFT JOIN repeated AS r ON r.source_dataset = t.source_dataset AND r.check_name = checks.check_name
GROUP BY t.source_dataset, checks.check_name, t.reviews
ORDER BY t.source_dataset, checks.check_name;

-- 5. Post-load rating, date and relationship integrity. One row per source.
\if :export_csv
    \o 05_integrity_checks.csv
\endif
WITH reviews AS (
    SELECT r.source_dataset, count(*) AS reviews,
           count(*) FILTER (WHERE r.stars IS NULL) AS missing_review_ratings,
           count(*) FILTER (WHERE r.stars NOT BETWEEN 1 AND 5) AS out_of_range_review_ratings,
           count(*) FILTER (WHERE r.review_date IS NULL) AS missing_review_dates,
           count(*) FILTER (WHERE r.review_date > current_date) AS future_review_dates,
           count(*) FILTER (WHERE p.asin IS NULL) AS orphan_reviews,
           min(r.review_date) AS first_review_date, max(r.review_date) AS last_review_date
    FROM reviewtrust.reviews AS r
    LEFT JOIN reviewtrust.products AS p USING (asin)
    GROUP BY r.source_dataset
), products AS (
    SELECT source_dataset, count(*) AS catalog_products,
           count(*) FILTER (WHERE source_rating IS NULL) AS missing_catalog_ratings,
           count(*) FILTER (WHERE source_rating NOT BETWEEN 1 AND 5) AS out_of_range_catalog_ratings
    FROM reviewtrust.products
    GROUP BY source_dataset
)
SELECT source_dataset, coalesce(r.reviews, 0) AS reviews,
       coalesce(r.missing_review_ratings, 0) AS missing_review_ratings,
       coalesce(r.out_of_range_review_ratings, 0) AS out_of_range_review_ratings,
       coalesce(r.missing_review_dates, 0) AS missing_review_dates,
       coalesce(r.future_review_dates, 0) AS future_review_dates,
       coalesce(r.orphan_reviews, 0) AS orphan_reviews,
       r.first_review_date, r.last_review_date,
       coalesce(p.catalog_products, 0) AS catalog_products,
       coalesce(p.missing_catalog_ratings, 0) AS missing_catalog_ratings,
       coalesce(p.out_of_range_catalog_ratings, 0) AS out_of_range_catalog_ratings
FROM reviews AS r
FULL JOIN products AS p USING (source_dataset)
ORDER BY source_dataset;

-- 6. Review-date trends. Fill internal zero months before applying calendar lags.
\if :export_csv
    \o 06_monthly_trends.csv
\endif
WITH monthly AS (
    SELECT source_dataset, date_trunc('month', review_date::timestamp)::date AS month,
           count(*) AS reviews, round(avg(stars), 3) AS mean_stars
    FROM reviewtrust.reviews
    WHERE review_date IS NOT NULL
    GROUP BY source_dataset, month
), bounds AS (
    SELECT source_dataset, min(month) AS first_month, max(month) AS last_month
    FROM monthly
    GROUP BY source_dataset
), calendar AS (
    SELECT b.source_dataset, b.first_month, b.last_month, series.month::date AS month
    FROM bounds AS b
    CROSS JOIN LATERAL generate_series(
        b.first_month::timestamp, b.last_month::timestamp, interval '1 month'
    ) AS series(month)
), trends AS (
    SELECT c.source_dataset, c.month, coalesce(m.reviews, 0) AS reviews, m.mean_stars,
           c.month IN (c.first_month, c.last_month) AS boundary_month,
           lag(coalesce(m.reviews, 0), 12) OVER source_calendar AS prior_year_reviews,
           lag(c.month IN (c.first_month, c.last_month), 12) OVER source_calendar AS prior_year_boundary
    FROM calendar AS c
    LEFT JOIN monthly AS m USING (source_dataset, month)
    WINDOW source_calendar AS (PARTITION BY c.source_dataset ORDER BY c.month)
)
SELECT source_dataset, month, reviews, mean_stars, boundary_month, prior_year_reviews,
       CASE WHEN NOT boundary_month AND NOT prior_year_boundary
            THEN round(100.0 * (reviews - prior_year_reviews) / nullif(prior_year_reviews, 0), 2)
       END AS yoy_change_pct
FROM trends
ORDER BY source_dataset, month;

\o
COMMIT;
