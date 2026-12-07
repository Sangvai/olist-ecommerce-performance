CREATE VIEW month_coverage AS
WITH RECURSIVE months(month_start) AS (
 SELECT DATE(MIN(purchase_date),'start of month') FROM order_fact
 UNION ALL
 SELECT DATE(month_start,'+1 month') FROM months
 WHERE month_start < DATE((SELECT MAX(purchase_date) FROM order_fact),'start of month')
)
SELECT m.month_start,
       COUNT(DISTINCT o.purchase_date) AS raw_active_days,
       CAST(STRFTIME('%d',DATE(m.month_start,'+1 month','-1 day')) AS INTEGER) AS days_in_month,
       COUNT(o.order_id) AS raw_orders,
       COUNT(CASE WHEN o.order_status='delivered' THEN 1 END) AS raw_delivered_orders,
       CASE WHEN m.month_start >= start_date AND m.month_start < end_date THEN 1 ELSE 0 END AS in_scope
FROM months m LEFT JOIN order_fact o
 ON o.purchase_date >= m.month_start AND o.purchase_date < DATE(m.month_start,'+1 month')
CROSS JOIN settings
WHERE m.month_start IS NOT NULL
GROUP BY m.month_start;

CREATE VIEW monthly_performance AS
WITH monthly AS (
  SELECT d.month_start, COUNT(o.order_id) AS delivered_orders,
         COALESCE(SUM(o.sales_cents),0) AS item_sales_cents,
         SUM(o.payment_cents) AS customer_payment_cents,
         COUNT(o.payment_cents) AS orders_with_payment
  FROM dim_date d LEFT JOIN bi_orders o USING (purchase_date)
  WHERE d.in_scope = 1 GROUP BY d.month_start
), lagged AS (
  SELECT m.*, 1.0*item_sales_cents/NULLIF(delivered_orders,0) AS aov_cents,
      LAG(item_sales_cents) OVER (ORDER BY month_start) AS prior_sales,
      LAG(delivered_orders) OVER (ORDER BY month_start) AS prior_orders,
      LAG(1.0*item_sales_cents/NULLIF(delivered_orders,0)) OVER (ORDER BY month_start) AS prior_aov
  FROM monthly m
)
SELECT month_start, delivered_orders, item_sales_cents, customer_payment_cents, orders_with_payment, aov_cents,
       1.0*(item_sales_cents-prior_sales)/NULLIF(prior_sales,0) AS sales_mom,
       1.0*(delivered_orders-prior_orders)/NULLIF(prior_orders,0) AS orders_mom,
       (aov_cents-prior_aov)/NULLIF(prior_aov,0) AS aov_mom
FROM lagged;

CREATE VIEW repeat_90d AS
SELECT cohort_month, COUNT(*) AS customers, SUM(eligible_90d) AS eligible_customers,
       SUM(repeated_90d) AS repeat_customers,
       1.0*SUM(repeated_90d)/NULLIF(SUM(eligible_90d),0) AS repeat_rate_90d
FROM bi_repeat GROUP BY cohort_month;

CREATE VIEW cohort_retention AS
SELECT *, 1.0*active_customers/cohort_size AS retention_rate FROM bi_cohorts;

CREATE VIEW delivery_states AS
WITH agg AS (
 SELECT customer_state, COUNT(*) AS delivered_orders, COUNT(delay_days) AS eligible_orders,
        COUNT(CASE WHEN delay_days>0 THEN 1 END) AS late_orders,
        COUNT(CASE WHEN delay_days IS NOT NULL THEN review_score END) AS reviewed_eligible,
        AVG(CASE WHEN delay_days IS NOT NULL THEN review_score END) AS avg_review
 FROM bi_orders GROUP BY customer_state
)
SELECT *, 1.0*late_orders/NULLIF(eligible_orders,0) AS late_rate,
       DENSE_RANK() OVER (ORDER BY late_orders DESC) AS late_volume_rank
FROM agg;

CREATE VIEW delivery_routes AS
WITH agg AS (
 SELECT route, seller_state, customer_state, COUNT(*) AS eligible_orders,
        COUNT(CASE WHEN delay_days>0 THEN 1 END) AS late_orders,
        COUNT(review_score) AS reviewed_orders, AVG(review_score) AS avg_review
 FROM bi_routes GROUP BY route,seller_state,customer_state
)
SELECT *, 1.0*late_orders/eligible_orders AS late_rate,
       DENSE_RANK() OVER (ORDER BY late_orders DESC) AS late_volume_rank
FROM agg;

CREATE VIEW delivery_review AS
SELECT delivery_group, COUNT(*) AS orders, COUNT(review_score) AS reviewed_orders,
       AVG(review_score) AS avg_review
FROM bi_orders GROUP BY delivery_group;

CREATE VIEW category_performance AS
WITH agg AS (
 SELECT category, SUM(sales_cents) AS item_sales_cents, COUNT(*) AS units,
        COUNT(DISTINCT order_id) AS orders_with_category
 FROM bi_items GROUP BY category
)
SELECT *, DENSE_RANK() OVER (ORDER BY item_sales_cents DESC) AS sales_rank FROM agg;

CREATE VIEW seller_performance AS
WITH item_agg AS (
 SELECT seller_id, seller_state, SUM(sales_cents) AS item_sales_cents,
        COUNT(*) AS units, COUNT(DISTINCT order_id) AS seller_orders
 FROM bi_items GROUP BY seller_id,seller_state
), route_agg AS (
 SELECT seller_id, COUNT(*) AS eligible_single_seller_orders,
        COUNT(CASE WHEN delay_days>0 THEN 1 END) AS late_single_seller_orders,
        COUNT(review_score) AS reviewed_single_seller_orders, AVG(review_score) AS avg_single_seller_review
 FROM bi_routes GROUP BY seller_id
)
SELECT i.*, COALESCE(r.eligible_single_seller_orders,0) AS eligible_single_seller_orders,
       COALESCE(r.late_single_seller_orders,0) AS late_single_seller_orders,
       COALESCE(r.reviewed_single_seller_orders,0) AS reviewed_single_seller_orders,
       1.0*r.late_single_seller_orders/NULLIF(r.eligible_single_seller_orders,0) AS single_seller_late_rate,
       r.avg_single_seller_review,
       DENSE_RANK() OVER (ORDER BY i.item_sales_cents DESC) AS sales_rank
FROM item_agg i LEFT JOIN route_agg r USING (seller_id);
