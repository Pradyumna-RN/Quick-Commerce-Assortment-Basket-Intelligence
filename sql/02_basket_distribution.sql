-- ============================================================
-- 02_basket_distribution.sql — how big is a basket?
-- ============================================================
WITH per_order AS (
    SELECT order_id, COUNT(*) AS items
    FROM order_lines
    GROUP BY order_id
)
SELECT
    LEAST(items, 40)                                          AS basket_size,
    COUNT(*)                                                  AS orders,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)        AS pct_orders
FROM per_order
GROUP BY basket_size
ORDER BY basket_size;
