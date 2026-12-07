# Resume and interview notes

Use these bullets for the completed SQL analysis and Power BI dashboard.

- Built a Python and SQLite pipeline for nine Olist tables, modeled 99,441 orders, and passed 12 checks reconciling counts and amounts across item, payment, and order grains.
- Used CTEs and window functions to analyze BRL 13.18M in item sales across 96,211 delivered orders and measure a 2.28% 90-day repeat rate among 75,439 eligible customers.
- Built a three-page Power BI dashboard with DAX, cohort and fulfillment metrics, and SQL KPI targets. Identified average review scores of 2.27 for late deliveries and 4.29 for on-time or early deliveries.

## Interview explanation

“I built an analysis of an e-commerce marketplace around three questions. How did sales evolve? How often did customers buy again? And where should we investigate late delivery? One order can have several items, payments and reviews. Joining those files directly can multiply rows. I aggregate items and payments separately, choose one review per order and then join to the order table. I use a stable customer ID for retention and only include people with a fully observed 90-day window in the repeat-rate denominator. I compare review scores for late and on-time orders and include the number of reviews in both groups. For seller routes, I restrict delivery attribution to single-seller orders.”

The decision memo and metrics come from the original Olist run. The Power BI report was checked against the SQL KPI results.
