-- ============================================================
-- 05_affinity.sql — what sells with what?
-- Restricts to the top 120 products by volume to keep the self-join
-- tractable, then ranks pairs by lift among pairs seen in 1,000+
-- orders (so the result is actionable, not statistical noise).
-- ============================================================
WITH top_products AS (
    SELECT product_id, COUNT(*) AS lines
    FROM order_lines
    GROUP BY product_id
    ORDER BY lines DESC
    LIMIT 120
),
filtered AS (
    SELECT ol.order_id, ol.product_id
    FROM order_lines ol
    JOIN top_products tp USING (product_id)
),
product_orders AS (
    SELECT product_id, COUNT(DISTINCT order_id) AS orders
    FROM order_lines
    GROUP BY product_id
),
total AS (
    SELECT COUNT(DISTINCT order_id) AS n FROM order_lines
),
pairs AS (
    SELECT
        a.product_id AS p1,
        b.product_id AS p2,
        COUNT(*)     AS pair_orders
    FROM filtered a
    JOIN filtered b
      ON a.order_id = b.order_id
     AND a.product_id < b.product_id
    GROUP BY p1, p2
    HAVING COUNT(*) >= 1000
)
SELECT
    d1.product_name                                          AS product_a,
    d2.product_name                                          AS product_b,
    d1.department                                            AS department,
    p.pair_orders,
    c1.orders                                                AS orders_a,
    c2.orders                                                AS orders_b,
    ROUND(100.0 * p.pair_orders / t.n, 3)                    AS support_pct,
    ROUND(
        (p.pair_orders * 1.0 / t.n) /
        NULLIF((c1.orders * 1.0 / t.n) * (c2.orders * 1.0 / t.n), 0),
        2
    )                                                        AS lift
FROM pairs p
JOIN product_dim d1 ON d1.product_id = p.p1
JOIN product_dim d2 ON d2.product_id = p.p2
JOIN product_orders c1 ON c1.product_id = p.p1
JOIN product_orders c2 ON c2.product_id = p.p2
CROSS JOIN total t
ORDER BY lift DESC, p.pair_orders DESC
LIMIT 20;
