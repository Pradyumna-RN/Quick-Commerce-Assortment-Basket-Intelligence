-- ============================================================
-- 08_reorder_leaders.sql — keep vs. list candidates
--
-- A product that sells a lot but is almost never reordered is
-- either a genuine one-off (fine) or a product that disappoints
-- (a listing problem). Rank both ends, with a volume floor so a
-- product bought 30 times cannot top the delist list.
-- ============================================================
WITH product_stats AS (
    SELECT
        ol.product_id,
        COUNT(*)                                              AS lines,
        COUNT(DISTINCT ol.order_id)                            AS orders,
        COUNT(DISTINCT ol.user_id)                             AS customers,
        SUM(CASE WHEN ol.reordered = 1 THEN 1 ELSE 0 END)      AS reordered_lines
    FROM order_lines ol
    GROUP BY ol.product_id
    HAVING COUNT(*) >= 5000
)
SELECT
    d.department,
    d.product_name,
    s.lines,
    s.orders,
    s.customers,
    ROUND(100.0 * s.reordered_lines / s.lines, 2)              AS reorder_pct,
    ROUND(s.lines * 1.0 / s.orders, 2)                         AS lines_per_order
FROM product_stats s
JOIN product_dim d ON d.product_id = s.product_id
ORDER BY reorder_pct DESC, lines DESC;
