-- Load and verify the cleaned DataHive product catalog in the caller transaction.
CREATE TEMP TABLE stage_products AS
SELECT asin, title, product_url, main_image_url, alt_images,
       category_breadcrumbs, description, characteristics,
       source_rating, source_rating_count, source_row_number, source_row_hash
FROM reviewtrust.products WITH NO DATA;

\copy stage_products FROM 'data/processed/products_clean.csv' WITH (FORMAT csv, HEADER true, NULL '')

INSERT INTO reviewtrust.products (
    asin, title, product_url, main_image_url, alt_images,
    category_breadcrumbs, description, characteristics,
    source_rating, source_rating_count, source_row_number, source_row_hash, source_dataset
)
SELECT asin, title, product_url, main_image_url, alt_images,
       category_breadcrumbs, description, characteristics,
       source_rating, source_rating_count, source_row_number, source_row_hash, 'datahive'
FROM stage_products
ON CONFLICT (asin) DO UPDATE SET
    title = EXCLUDED.title,
    product_url = EXCLUDED.product_url,
    main_image_url = EXCLUDED.main_image_url,
    alt_images = EXCLUDED.alt_images,
    category_breadcrumbs = EXCLUDED.category_breadcrumbs,
    description = EXCLUDED.description,
    characteristics = EXCLUDED.characteristics,
    source_rating = EXCLUDED.source_rating,
    source_rating_count = EXCLUDED.source_rating_count,
    source_row_number = EXCLUDED.source_row_number,
    source_row_hash = EXCLUDED.source_row_hash,
    source_dataset = EXCLUDED.source_dataset
WHERE (
    reviewtrust.products.title, reviewtrust.products.product_url,
    reviewtrust.products.main_image_url, reviewtrust.products.alt_images,
    reviewtrust.products.category_breadcrumbs, reviewtrust.products.description,
    reviewtrust.products.characteristics, reviewtrust.products.source_rating,
    reviewtrust.products.source_rating_count, reviewtrust.products.source_row_number,
    reviewtrust.products.source_row_hash, reviewtrust.products.source_dataset
) IS DISTINCT FROM (
    EXCLUDED.title, EXCLUDED.product_url, EXCLUDED.main_image_url,
    EXCLUDED.alt_images, EXCLUDED.category_breadcrumbs, EXCLUDED.description,
    EXCLUDED.characteristics, EXCLUDED.source_rating,
    EXCLUDED.source_rating_count, EXCLUDED.source_row_number,
    EXCLUDED.source_row_hash, EXCLUDED.source_dataset
);

DO $$
BEGIN
    IF (SELECT count(*) FROM stage_products) !=
       (SELECT count(*) FROM stage_products AS s
        JOIN reviewtrust.products AS p ON p.asin = s.asin AND p.source_row_hash = s.source_row_hash)
    THEN
        RAISE EXCEPTION 'Product staging rows do not match loaded products';
    END IF;
END $$;
