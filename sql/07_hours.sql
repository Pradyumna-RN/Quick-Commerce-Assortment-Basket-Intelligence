-- ============================================================
-- 07_hours.sql — demand by day of week and hour
-- Coded days 0-6 are reported as-is. The weekday encoding is not
-- documented in the files used (some public analyses treat 0 as Sunday),
-- so no weekday names are asserted. See README Caveats.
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
