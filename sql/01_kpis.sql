-- ============================================================
-- 01_kpis.sql — one-row scorecard
-- ============================================================
WITH base AS (SELECT * FROM order_lines)
SELECT
    COUNT(DISTINCT order_id)                                  AS orders,
    COUNT(DISTINCT user_id)                                   AS customers,
    COUNT(*)                                                  AS order_lines,
    ROUND(COUNT(*) * 1.0 / COUNT(DISTINCT order_id), 2)       AS avg_basket_size,
    ROUND(AVG(CASE WHEN reordered = 1 THEN 1.0 ELSE 0 END) * 100, 2) AS reorder_line_pct,
    ROUND(AVG(days_since_prior_order), 1)                     AS avg_days_between_orders
FROM base;
