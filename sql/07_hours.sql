-- ============================================================
-- 07_hours.sql — demand by day of week and hour
-- order_dow follows Instacart's encoding: 0 = Saturday.
-- ============================================================
SELECT
    order_dow,
    order_hour_of_day,
    COUNT(DISTINCT order_id)                                  AS orders,
    ROUND(COUNT(DISTINCT order_id) * 100.0
          / SUM(COUNT(DISTINCT order_id)) OVER (), 2)         AS pct_orders
FROM order_lines
GROUP BY order_dow, order_hour_of_day
ORDER BY order_dow, order_hour_of_day;
