-- ============================================================
-- 04_pareto_summary.sql — how concentrated is demand?
-- ============================================================
WITH product_volume AS (
    SELECT product_id, COUNT(*) AS lines
    FROM order_lines
    GROUP BY product_id
),
ranked AS (
    SELECT
        product_id,
        ROW_NUMBER() OVER (ORDER BY lines DESC)                AS rn,
        SUM(lines) OVER ()                                     AS total_lines,
        SUM(lines) OVER (ORDER BY lines DESC ROWS UNBOUNDED PRECEDING) AS cumulative_lines
    FROM product_volume
)
SELECT
    (SELECT COUNT(*) FROM product_volume)                      AS products,
    MIN(rn)                                                    AS products_for_80pct,
    ROUND(100.0 * MIN(rn) / (SELECT COUNT(*) FROM product_volume), 2) AS pct_products_for_80pct,
    (SELECT COUNT(*) FROM product_volume) - MIN(rn)            AS long_tail_products
FROM ranked
WHERE cumulative_lines >= 0.8 * total_lines;
