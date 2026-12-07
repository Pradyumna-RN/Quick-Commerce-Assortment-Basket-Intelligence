-- ============================================================
-- 04_pareto_curve.sql — cumulative demand curve (down-sampled)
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
    rn,
    ROUND(100.0 * rn / (SELECT COUNT(*) FROM product_volume), 2)  AS pct_products,
    ROUND(100.0 * cumulative_lines / total_lines, 2)             AS pct_volume
FROM ranked
WHERE rn <= 100 OR rn % 250 = 0
ORDER BY rn;
