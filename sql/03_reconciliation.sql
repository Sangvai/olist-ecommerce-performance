-- Unfiltered Power BI reference values for the full analysis period.
CREATE VIEW kpi_reconciliation AS
WITH orders_kpis AS (
 SELECT COUNT(*) AS delivered_orders, SUM(sales_cents) AS item_sales_cents,
        SUM(payment_cents) AS customer_payment_cents,
        1.0*SUM(sales_cents)/NULLIF(COUNT(*),0) AS aov_cents,
        COUNT(delay_days) AS delivery_eligible,
        COUNT(CASE WHEN delay_days > 0 THEN 1 END) AS late_orders,
        1.0*COUNT(CASE WHEN delay_days > 0 THEN 1 END)/NULLIF(COUNT(delay_days),0) AS late_rate,
        AVG(CASE WHEN delivery_group = 'Late' THEN review_score END) AS late_avg_review,
        AVG(CASE WHEN delivery_group = 'On time or early' THEN review_score END) AS on_time_avg_review
 FROM bi_orders
), repeat_kpis AS (
 SELECT SUM(eligible_90d) AS repeat_eligible, SUM(repeated_90d) AS repeat_customers,
        1.0*SUM(repeated_90d)/NULLIF(SUM(eligible_90d),0) AS repeat_rate_90d
 FROM bi_repeat
)
SELECT * FROM orders_kpis CROSS JOIN repeat_kpis;
