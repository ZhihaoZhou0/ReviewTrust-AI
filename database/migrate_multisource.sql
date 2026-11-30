-- Safe additive migration for an existing ReviewTrust-AI PostgreSQL instance.
-- Existing DataHive rows retain their original primary keys and source row numbers.
CREATE SCHEMA IF NOT EXISTS reviewtrust;
ALTER TABLE reviewtrust.products
    ADD COLUMN IF NOT EXISTS source_dataset text NOT NULL DEFAULT 'datahive';
ALTER TABLE reviewtrust.reviews
    ADD COLUMN IF NOT EXISTS source_dataset text NOT NULL DEFAULT 'datahive';
CREATE INDEX IF NOT EXISTS products_source_dataset_idx
    ON reviewtrust.products (source_dataset);
CREATE INDEX IF NOT EXISTS reviews_source_dataset_idx
    ON reviewtrust.reviews (source_dataset);

-- Bring older A1 databases into line with schema.sql.
CREATE UNIQUE INDEX IF NOT EXISTS reviews_source_row_number_uidx
    ON reviewtrust.reviews (source_row_number);
