# Verification

Run `python verify_fixture.py` from the project folder. The synthetic ZIP covers split payments, repeated reviews, multiple sellers, pre-window purchase history, an excluded status, an unknown delivery date and right-censored cohort cells. The test also checks the exact expected cent totals, late-review score, repeat count and monthly coverage. Synthetic numbers are for software verification.

For the original Olist run, inspect `outputs/validation.json` for the source row counts, observed dates, issue counts and reconciliation results. Use `outputs/kpi_reconciliation.csv` for SQL reference values and compare in Power BI using the procedure in [Power BI setup](powerbi/README.md). Review the generated `outputs/decision_memo.md` after that run.

## Original Olist run

All 12 SQL reconciliations passed on the original archive. Raw order purchases span September 4, 2016 through October 17, 2018. The analysis uses delivered orders purchased from January 2017 through August 2018.

| Check | Verified result |
|---|---:|
| Source orders and order facts | 99,441 each |
| Delivered orders in scope and monthly total | 96,211 each |
| Source-to-model in-scope line items | 109,880 each |
| Item sales across item, order, month, seller and category totals | BRL 13,181,027.13 |
| Customer payments across transaction, order and month totals | BRL 15,375,875.44 |
| First-time customers and cohort month-zero total | 93,094 each |
| Delivery-eligible single-seller orders and route rows | 94,931 each |

There were zero unmatched keys in the six audited joins. The analysis found 643 orders without a valid review, eight with unknown delivery timing, and 1,272 with multiple sellers. The synthetic fixture also passed. Power BI Desktop displayed matching item sales, payments, order counts at display precision, average order value, repeat rate, late order count and rate, and average delivery review scores. The saved report reopened with its imported data. The public project source uses a configurable output folder.
