-- ============================================================
-- 03_departments.sql — penetration and repeat behaviour
--
-- penetration = share of orders that contain at least one item
-- from the department (a demand measure, not a revenue measure).
-- reorder_pct = share of order lines in the department that are
-- repeat purchases of a product the customer bought before.
-- ============================================================
WITH total_orders AS (
    SELECT COUNT(DISTINCT order_id) AS n FROM order_lines
),
dept_lines AS (
    SELECT
        department,
        COUNT(*)                                              AS lines,
        SUM(CASE WHEN reordered = 1 THEN 1 ELSE 0 END)         AS reordered_lines,
        COUNT(DISTINCT product_id)                             AS distinct_products
    FROM order_lines
    GROUP BY department
),
dept_orders AS (
    SELECT department, COUNT(DISTINCT order_id) AS orders
    FROM order_lines
    GROUP BY department
)
SELECT
    l.department,
    l.lines,
    l.distinct_products,
    o.orders,
    ROUND(100.0 * o.orders / t.n, 2)                          AS penetration_pct,
    ROUND(100.0 * l.reordered_lines / l.lines, 2)             AS reorder_pct,
    ROUND(l.lines * 1.0 / o.orders, 2)                        AS items_per_basket
FROM dept_lines l
JOIN dept_orders o USING (department)
CROSS JOIN total_orders t
ORDER BY l.lines DESC;
