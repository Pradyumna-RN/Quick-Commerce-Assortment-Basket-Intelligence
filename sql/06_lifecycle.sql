-- ============================================================
-- 06_lifecycle.sql — how baskets change with customer tenure
-- order_number is the customer's nth order in the dataset.
-- ============================================================
WITH per_order AS (
    SELECT
        order_id,
        user_id,
        order_number,
        COUNT(*)                                              AS items,
        AVG(CASE WHEN reordered = 1 THEN 1.0 ELSE 0 END)      AS reorder_rate
    FROM order_lines
    GROUP BY order_id, user_id, order_number
)
SELECT
    CASE
        WHEN order_number = 1        THEN '1st order'
        WHEN order_number <= 3       THEN '2-3'
        WHEN order_number <= 9       THEN '4-9'
        WHEN order_number <= 20      THEN '10-20'
        ELSE '21+'
    END                                                       AS tenure,
    MIN(order_number)                                         AS sort_key,
    COUNT(*)                                                  AS orders,
    COUNT(DISTINCT user_id)                                   AS customers,
    ROUND(AVG(items), 2)                                      AS avg_basket_size,
    ROUND(AVG(reorder_rate) * 100, 1)                         AS reorder_pct
FROM per_order
GROUP BY tenure
ORDER BY sort_key;
