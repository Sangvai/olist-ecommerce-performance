# Power BI Desktop setup

Run the data build, then open [Olist.pbip](Olist.pbip) in Power BI Desktop. Under **Home → Transform data → Edit parameters**, set **OlistOutputFolder** to the absolute path of the generated outputs folder, with no trailing slash. Apply the change and refresh. You can save the populated report as a Power BI Desktop file. The tables below also support a manual import.

| Tables | Data types |
|---|---|
| dim_date | `purchase_date`, `month_start` Date. `year`, `month_number`, `in_scope` Whole Number. `year_month` Text |
| dim_state, dim_seller, dim_cohort | IDs and states Text. `cohort_month` Date |
| bi_orders, bi_items, bi_routes | `purchase_date` Date. IDs and labels Text. Cents, counts, scores and delay days Whole Number |
| bi_repeat, bi_cohorts | Month fields Date. Counts, offsets and flags Whole Number. Customer ID Text |
| kpi_reconciliation | Disconnected single-row comparison table. Counts and total cents Whole Number. AOV cents, rates and average scores Decimal |

Keep blank CSV values as nulls. Mark `dim_date` as the date table on `purchase_date` and sort `year_month` by `month_start`. Create these active, single-direction, one-to-many relationships from the left tables to the right tables. Remove any auto-detected relationships outside this list. [Microsoft date-table instructions](https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-date-tables)

| Dimension field | Fact table fields with the same name |
|---|---|
| dim_date[purchase_date] | bi_orders, bi_items, bi_routes |
| dim_state[customer_state] | bi_orders, bi_items, bi_routes |
| dim_seller[seller_id] | bi_items, bi_routes |
| dim_cohort[cohort_month] | bi_repeat, bi_cohorts |

Create each measure separately from [measures.dax](measures.dax). Format BRL to two decimals and rates as percentages. Use month and state filters on the overview and delivery pages. Cohort slicers apply to the retention page using `dim_cohort`.

## Executive Overview

- Cards for item sales, customer payments, delivered orders, and AOV.
- Monthly trends using `dim_date[month_start]`, with separate sales and orders charts. Add sales, order and AOV MoM to tooltips. Build a custom hierarchy with `year` and `year_month` for year-to-month drill-down. Limit the visual axis to months in scope, using a visual filter on `month_start`.
- Category sales bar chart sourced from `bi_items`, ranked by category and seller item sales. Show units and distinct item orders in tooltips.

## Customer Retention

- Cards for 90-day eligible customers, repeat customers and repeat rate.
- First-order cohort trend using `dim_cohort[cohort_month]` and 90-day repeat rate. Add eligible count to the tooltip.
- Cohort matrix with `dim_cohort[cohort_month]` rows, `bi_cohorts[month_offset]` columns and the observed retention measure. Use percentage conditional formatting, turn off column subtotals and keep future cells blank.

## Delivery & Seller Performance

- Cards for eligible deliveries, late orders and late rate.
- Review chart using the Late and On time or early groups and average review. Add reviewed orders to tooltips.
- State comparison with customer state, late order volume, eligible deliveries and late rate. Rank by late order volume.
- Route and seller matrix with seller state, customer state and seller ID as drill-down levels. Use route eligible orders, route late orders, route late rate and route average review. Use a separate seller sales bar chart to preserve the item-sales denominator.

## Reconcile before sharing

Clear slicers and page filters for the verification pass. Compare the report’s unfiltered measures against `kpi_reconciliation.csv` using a temporary table visual. Convert sales, payments and AOV from cents to BRL. Compare exact counts and amounts at their displayed precision. Check each month against `monthly_performance.csv`, each cohort against `repeat_90d.csv` and `cohort_retention.csv`, and review means and denominators against `delivery_review.csv`. Record Power BI and SQL values side by side and investigate mismatches. Remove the temporary visual and save locally as `Olist_Ecommerce_Performance.pbix`.
