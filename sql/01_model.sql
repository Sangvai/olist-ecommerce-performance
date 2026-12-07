-- Source tables are loaded with native keys by build.py. Monetary columns are integer BRL cents.
CREATE INDEX customer_stable_idx ON customers(customer_unique_id);
CREATE INDEX review_order_idx ON reviews(order_id);
CREATE INDEX order_customer_idx ON orders(customer_id);

CREATE TABLE order_fact AS
WITH item_totals AS (
  SELECT order_id, COUNT(*) AS item_count, COUNT(DISTINCT seller_id) AS seller_count,
         SUM(price) AS sales_cents, SUM(freight_value) AS freight_cents
  FROM items GROUP BY order_id
), payment_totals AS (
  SELECT order_id, COUNT(*) AS payment_count, SUM(payment_value) AS payment_cents
  FROM payments GROUP BY order_id
), review_rank AS (
  SELECT order_id, review_score,
         ROW_NUMBER() OVER (
           PARTITION BY order_id
           ORDER BY review_answer_timestamp DESC, review_creation_date DESC,
                    review_id DESC, review_score DESC
         ) AS seq
  FROM reviews WHERE review_score BETWEEN 1 AND 5
)
SELECT o.order_id, c.customer_unique_id, COALESCE(c.customer_state,'Unknown') AS customer_state,
       o.order_status, DATE(o.order_purchase_timestamp) AS purchase_date,
       o.order_purchase_timestamp AS purchase_ts,
       DATE(o.order_delivered_customer_date) AS actual_date,
       DATE(o.order_estimated_delivery_date) AS promised_date,
       COALESCE(i.item_count,0) AS item_count, COALESCE(i.seller_count,0) AS seller_count,
       COALESCE(i.sales_cents,0) AS sales_cents, COALESCE(i.freight_cents,0) AS freight_cents,
       COALESCE(p.payment_count,0) AS payment_count, p.payment_cents, r.review_score,
       CASE WHEN o.order_status = 'delivered'
             AND DATE(o.order_delivered_customer_date) >= DATE(o.order_purchase_timestamp)
             AND DATE(o.order_estimated_delivery_date) >= DATE(o.order_purchase_timestamp)
         THEN CAST(JULIANDAY(DATE(o.order_delivered_customer_date)) -
                   JULIANDAY(DATE(o.order_estimated_delivery_date)) AS INTEGER)
       END AS delay_days
FROM orders o
LEFT JOIN customers c USING (customer_id)
LEFT JOIN item_totals i USING (order_id)
LEFT JOIN payment_totals p USING (order_id)
LEFT JOIN review_rank r ON r.order_id = o.order_id AND r.seq = 1;
CREATE UNIQUE INDEX order_fact_id ON order_fact(order_id);
CREATE INDEX order_fact_customer ON order_fact(customer_unique_id,purchase_ts,order_id);
CREATE INDEX order_fact_purchase_date ON order_fact(purchase_date);

CREATE TABLE dim_date AS
WITH RECURSIVE days(day) AS (
 SELECT DATE(start_date,'start of year') FROM settings
 UNION ALL
 SELECT DATE(day,'+1 day') FROM days, settings
 WHERE day < DATE(end_date,'start of year','+1 year','-1 day')
)
SELECT day AS purchase_date, DATE(day,'start of month') AS month_start,
       STRFTIME('%Y-%m',day) AS year_month,
       CAST(STRFTIME('%Y',day) AS INTEGER) AS year,
       CAST(STRFTIME('%m',day) AS INTEGER) AS month_number,
       CASE WHEN day >= start_date AND day < end_date THEN 1 ELSE 0 END AS in_scope
FROM days CROSS JOIN settings;

CREATE VIEW delivered_scope AS
SELECT o.*,
       CASE WHEN delay_days IS NULL THEN 'Unknown'
            WHEN delay_days > 0 THEN 'Late' ELSE 'On time or early' END AS delivery_group
FROM order_fact o CROSS JOIN settings s
WHERE o.order_status = 'delivered' AND o.purchase_date >= s.start_date AND o.purchase_date < s.end_date;

CREATE VIEW bi_orders AS
SELECT order_id, purchase_date, customer_state, sales_cents, freight_cents, payment_cents,
       payment_count, review_score, delay_days, delivery_group, seller_count
FROM delivered_scope;

CREATE VIEW bi_items AS
SELECT i.order_id, i.order_item_id, o.purchase_date, o.customer_state,
       i.seller_id, COALESCE(s.seller_state,'Unknown') AS seller_state,
       COALESCE(t.product_category_name_english,p.product_category_name,'Unknown') AS category,
       i.price AS sales_cents, i.freight_value AS freight_cents
FROM items i JOIN delivered_scope o USING (order_id)
LEFT JOIN products p USING (product_id)
LEFT JOIN translation t USING (product_category_name)
LEFT JOIN sellers s USING (seller_id);

-- A multi-seller delivery contributes to state and marketplace metrics only.
CREATE VIEW bi_routes AS
SELECT i.purchase_date, i.customer_state, i.seller_state, i.seller_id,
       i.seller_state || ' -> ' || i.customer_state AS route, i.order_id,
       o.delay_days, o.review_score, o.delivery_group
FROM (SELECT DISTINCT order_id, purchase_date, customer_state, seller_state, seller_id FROM bi_items) i
JOIN delivered_scope o USING (order_id)
WHERE o.seller_count = 1 AND o.delay_days IS NOT NULL;

CREATE VIEW dim_state AS SELECT DISTINCT customer_state FROM bi_orders;
CREATE VIEW dim_seller AS
SELECT DISTINCT seller_id, seller_state FROM bi_items;

CREATE TABLE customer_first AS
WITH ranked AS (
  SELECT customer_unique_id, purchase_date, purchase_ts, order_id,
         ROW_NUMBER() OVER (PARTITION BY customer_unique_id ORDER BY purchase_ts,order_id) AS seq
  FROM order_fact
  WHERE order_status = 'delivered' AND purchase_date IS NOT NULL AND customer_unique_id IS NOT NULL
)
SELECT customer_unique_id, purchase_date AS first_purchase_date, purchase_ts AS first_purchase_ts,
       order_id AS first_order_id, DATE(purchase_date,'start of month') AS cohort_month
FROM ranked CROSS JOIN settings WHERE seq = 1 AND purchase_date >= start_date AND purchase_date < end_date;
CREATE UNIQUE INDEX first_customer_id ON customer_first(customer_unique_id);

CREATE TABLE bi_repeat AS
SELECT f.customer_unique_id, f.cohort_month,
       CASE WHEN DATE(f.first_purchase_date,'+90 days') < s.end_date THEN 1 ELSE 0 END AS eligible_90d,
       CASE WHEN DATE(f.first_purchase_date,'+90 days') < s.end_date THEN
         MAX(CASE WHEN o.order_id <> f.first_order_id
                   AND o.purchase_date <= DATE(f.first_purchase_date,'+90 days')
                  THEN 1 ELSE 0 END)
       END AS repeated_90d
FROM customer_first f JOIN order_fact o USING (customer_unique_id) CROSS JOIN settings s
WHERE o.order_status = 'delivered' AND o.purchase_date >= f.first_purchase_date AND o.purchase_date < s.end_date
GROUP BY f.customer_unique_id, f.cohort_month, f.first_purchase_date, f.first_order_id, s.end_date;

CREATE TABLE bi_cohorts AS
WITH RECURSIVE offsets(n) AS (
  SELECT 0 UNION ALL SELECT n+1 FROM offsets WHERE n<12
), sizes AS (
  SELECT cohort_month, COUNT(*) AS cohort_size FROM customer_first GROUP BY cohort_month
), activity AS (
  SELECT f.cohort_month, DATE(o.purchase_date,'start of month') AS activity_month,
         COUNT(DISTINCT f.customer_unique_id) AS active_customers
  FROM customer_first f JOIN delivered_scope o USING (customer_unique_id)
  GROUP BY f.cohort_month, DATE(o.purchase_date,'start of month')
), grid AS (
  SELECT c.*, n AS month_offset, DATE(cohort_month,'+' || n || ' months') AS activity_month
  FROM sizes c CROSS JOIN offsets
)
SELECT g.*, CASE WHEN DATE(g.activity_month,'+1 month') <= s.end_date THEN 1 ELSE 0 END AS observed,
       CASE WHEN DATE(g.activity_month,'+1 month') <= s.end_date
            THEN COALESCE(a.active_customers,0) END AS active_customers
FROM grid g LEFT JOIN activity a USING (cohort_month,activity_month) CROSS JOIN settings s;

CREATE VIEW dim_cohort AS SELECT DISTINCT cohort_month FROM bi_cohorts;
