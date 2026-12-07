-- ============================================================
-- 00_build.sql
-- Materialise the Instacart tables in a local DuckDB warehouse.
-- Run once per data refresh; every analysis query then reads the
-- warehouse instead of re-parsing 600 MB of CSV.
-- ============================================================
CREATE OR REPLACE TABLE orders AS
SELECT
    order_id,
    user_id,
    eval_set,
    order_number,
    CAST(order_dow AS INTEGER)          AS order_dow,
    CAST(order_hour_of_day AS INTEGER)  AS order_hour_of_day,
    CAST(days_since_prior_order AS DOUBLE) AS days_since_prior_order
FROM read_csv_auto('data/raw/orders.csv');

CREATE OR REPLACE TABLE products AS
SELECT * FROM read_csv_auto('data/raw/products.csv');

CREATE OR REPLACE TABLE aisles AS
SELECT * FROM read_csv_auto('data/raw/aisles.csv');

CREATE OR REPLACE TABLE departments AS
SELECT * FROM read_csv_auto('data/raw/departments.csv');

-- One row per order line, with only the columns the analysis needs.
-- Dropping product_name here keeps the 32M-row table small.
CREATE OR REPLACE TABLE order_lines AS
SELECT
    op.order_id,
    op.product_id,
    op.add_to_cart_order,
    op.reordered,
    o.user_id,
    o.order_number,
    o.order_dow,
    o.order_hour_of_day,
    o.days_since_prior_order,
    p.aisle_id,
    p.department_id,
    d.department
FROM read_csv_auto('data/raw/order_products__prior.csv') op
JOIN orders      o USING (order_id)
JOIN products    p USING (product_id)
JOIN departments d USING (department_id);

CREATE OR REPLACE VIEW product_dim AS
SELECT
    p.product_id,
    p.product_name,
    p.aisle_id,
    a.aisle,
    p.department_id,
    d.department
FROM products p
JOIN aisles a USING (aisle_id)
JOIN departments d USING (department_id);
