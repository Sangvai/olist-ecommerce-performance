# Olist E-commerce Performance Analysis

SQLite analysis and a Power BI build package for marketplace performance, repeat buying, and delivery. The Python build uses the standard library.

## Run on Windows

1. Use the supplied `archive.zip` in the project folder, or download the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce).
2. From this folder, run one of the following commands in PowerShell.

```powershell
python build.py --raw archive.zip
# Or, after extracting all nine CSVs into data\raw
python build.py
```

The build writes a SQLite database, CSVs, a validation report and decision memo to `outputs/`. Use `--output` for a separate run folder. A missing or invalid source stops the build before it exports results. The nine source files are excluded from Git. Credit the original Olist dataset and review its license before redistributing the data.

## Data model

| Source | Grain or key | Use |
|---|---|---|
| Orders | One row per `order_id` | Status, purchase and delivery dates |
| Customers | One row per `customer_id` | Order-to-customer join. Repeat buying uses `customer_unique_id` |
| Items | `order_id, order_item_id` | Item sales, freight, category and seller |
| Payments | `order_id, payment_sequential` | Customer payment amount |
| Reviews | Review submission, with possible duplicate IDs | Latest valid score per order, using answer time, creation time, review ID and score as tie-breakers |
| Products | `product_id` | Product category |
| Sellers | `seller_id` | Seller state |
| Translation | Portuguese category name | English label when available |
| Geolocation | Coordinate record. ZIP prefixes can repeat | Loaded for source profiling. State fields are used for route reporting |

`sql/01_model.sql` sums items and payments independently, ranks reviews and then joins those results at order grain. `sql/02_analysis.sql` builds month, cohort, state, route, category and seller summaries. `sql/03_reconciliation.sql` exports the unfiltered dashboard KPI targets.

## Metric definitions

- **Scope** — Delivered orders purchased from January 2017 through August 2018. The period excludes startup months and the trailing edge of the snapshot. Inspect `month_coverage.csv` for raw activity by month. Repeat-cohort entry considers delivered order history before the window so prior observed buyers do not enter as new customers.
- **Item sales and AOV** — Sum of item prices in BRL, excluding freight. AOV divides that sum by delivered orders. Payment totals use payment records, may include freight and can differ from item sales. These are marketplace transaction measures.
- **Monthly growth** — Compares complete calendar months in scope. The first month and a prior value of zero yield a blank growth rate.
- **90-day repeat rate** — Among customers whose first observed delivered order falls in scope and whose 90th day is observed, count those with a second delivered order by that day. A distinct second order on the same day qualifies.
- **Monthly cohort retention** — Customers with a delivered order in the activity month divided by first-order cohort size. Month 0 is cohort entry. Future cells are blank and fully observed months with no returned customers show zero. The snapshot may miss earlier purchases and cannot reveal why a customer did or did not return.
- **Late delivery** — Actual calendar date after promised date, among delivered orders with both dates present and on or after purchase. Missing or invalid dates are classified as Unknown. Review comparisons use latest valid scores within known delivery groups and show review denominators. They measure association.
- **Seller and route performance** — Sales are attributed by line item. Order-level delay and review are attributed to seller-state routes only for single-seller orders with known delivery status. Marketplace and customer-state metrics include multi-seller orders. Orders counted by category or seller can occur in multiple groups.

`outputs/validation.json` records source row counts, observed dates, nullable/missing join checks, multi-review and multi-seller counts, and ledger-to-fact reconciliations. The join-key constraints reject duplicated primary keys. Missing reviews, unknown delivery dates and missing payments are profiled separately.

## Power BI and portfolio materials

- [Power BI setup and reconciliation](powerbi/README.md)
- [DAX measures](powerbi/measures.dax)
- [Resume and interview notes](PORTFOLIO.md)
- [Validation results](VALIDATION.md)
- [Business decision memo](DECISION_MEMO.md)

## Verified results

The Olist run loaded all nine CSVs, including 99,441 orders. The January 2017 to August 2018 analysis included 96,211 delivered orders, BRL 13,181,027.13 in item sales, and BRL 137.00 average order value. Among 75,439 first-time customers with a complete 90-day follow-up, 1,718 placed a second delivered order (2.28%). Reviewed late deliveries averaged 2.27 stars, compared with 4.29 for on-time or early deliveries.

The three-page Power BI report was refreshed and verified in Power BI Desktop. The repository contains the editable Power BI project source. Follow the [Power BI setup](powerbi/README.md) to connect a new checkout to its generated CSVs.
