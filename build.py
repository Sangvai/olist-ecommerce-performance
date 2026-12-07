"""Build an SQLite model and export CSVs for Power BI using Python's standard library."""
import argparse
import csv
import json
import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parent
SOURCES = {
    "orders": ("order_id customer_id order_status order_purchase_timestamp order_delivered_customer_date "
               "order_estimated_delivery_date", "order_id"),
    "customers": ("customer_id customer_unique_id customer_state", "customer_id"),
    "items": ("order_id order_item_id product_id seller_id price freight_value", "order_id order_item_id"),
    "payments": ("order_id payment_sequential payment_value", "order_id payment_sequential"),
    "reviews": ("review_id order_id review_score review_creation_date review_answer_timestamp", ""),
    "products": ("product_id product_category_name", "product_id"),
    "sellers": ("seller_id seller_state", "seller_id"),
    "translation": ("product_category_name product_category_name_english", "product_category_name"),
    "geolocation": ("geolocation_zip_code_prefix geolocation_lat geolocation_lng", ""),
}
ALIASES = {"items": "order_items", "payments": "order_payments", "reviews": "order_reviews"}
MONEY = {"price", "freight_value", "payment_value"}
INTEGER = MONEY | {"order_item_id", "payment_sequential", "review_score"}
EXPORTS = (
    "dim_date", "dim_state", "dim_seller", "dim_cohort", "bi_orders", "bi_items", "bi_routes",
    "bi_repeat", "bi_cohorts", "month_coverage", "monthly_performance", "repeat_90d",
    "cohort_retention", "delivery_states", "delivery_routes", "delivery_review",
    "category_performance", "seller_performance", "kpi_reconciliation",
)
START = "2017-01-01"
END = "2018-09-01"


def source_name(table):
    if table == "translation":
        return "product_category_name_translation.csv"
    return f"olist_{ALIASES.get(table, table)}_dataset.csv"


def value_for(column, value):
    if value is None or not value.strip():
        return None
    if column in MONEY:
        cents = Decimal(value) * 100
        if cents != cents.to_integral_value():
            raise ValueError(f"{column} contains a fractional cent")
        return int(cents)
    return int(value) if column in INTEGER else value


def load_sources(db, folder):
    paths = {table: folder / source_name(table) for table in SOURCES}
    missing = [path.name for path in paths.values() if not path.is_file()]
    if missing:
        raise ValueError(f"Missing files in {folder}: {', '.join(missing)}")

    counts = {}
    for table, (fields, keys) in SOURCES.items():
        columns = fields.split()
        key_columns = keys.split()
        declarations = [f"{column} {'INTEGER' if column in INTEGER else 'TEXT'}"
                        + (" NOT NULL" if column in key_columns else "") for column in columns]
        if key_columns:
            declarations.append(f"PRIMARY KEY ({', '.join(key_columns)})")
        db.execute(f"CREATE TABLE {table} ({', '.join(declarations)})")
        with paths[table].open(encoding="utf-8-sig", newline="") as handle:
            rows = csv.DictReader(handle)
            absent = set(columns) - set(rows.fieldnames or ())
            if absent:
                raise ValueError(f"{paths[table].name} is missing columns: {', '.join(sorted(absent))}")
            placeholders = ", ".join("?" for _ in columns)
            try:
                db.executemany(
                    f"INSERT INTO {table} VALUES ({placeholders})",
                    (tuple(value_for(column, row[column]) for column in columns) for row in rows),
                )
            except (ValueError, ArithmeticError, sqlite3.IntegrityError) as exc:
                raise ValueError(f"{paths[table].name}, line {rows.line_num}: {exc}") from exc
        counts[table] = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    return counts


def validate(db, counts):
    pairs = {
        "orders_to_order_fact": ("COUNT(*) FROM orders", "COUNT(*) FROM order_fact"),
        "orders_to_months": ("COUNT(*) FROM bi_orders", "SUM(delivered_orders) FROM monthly_performance"),
        "raw_items_to_bi_items": ("COUNT(*) FROM items JOIN bi_orders USING (order_id)",
                                  "COUNT(*) FROM bi_items"),
        "item_sales_to_orders": ("SUM(sales_cents) FROM bi_items", "SUM(sales_cents) FROM bi_orders"),
        "item_freight_to_orders": ("SUM(freight_cents) FROM bi_items", "SUM(freight_cents) FROM bi_orders"),
        "item_sales_to_months": ("SUM(sales_cents) FROM bi_items", "SUM(item_sales_cents) FROM monthly_performance"),
        "item_sales_to_categories": ("SUM(sales_cents) FROM bi_items", "SUM(item_sales_cents) FROM category_performance"),
        "item_sales_to_sellers": ("SUM(sales_cents) FROM bi_items", "SUM(item_sales_cents) FROM seller_performance"),
        "payments_to_orders": ("SUM(p.payment_value) FROM payments p JOIN bi_orders USING (order_id)",
                               "SUM(payment_cents) FROM bi_orders"),
        "payments_to_months": ("SUM(payment_cents) FROM bi_orders", "SUM(customer_payment_cents) FROM monthly_performance"),
        "customer_cohort_month_zero": ("COUNT(*) FROM customer_first",
                                      "SUM(active_customers) FROM bi_cohorts WHERE month_offset = 0"),
        "eligible_single_seller_routes": ("COUNT(*) FROM bi_orders WHERE delay_days IS NOT NULL AND seller_count = 1",
                                         "COUNT(*) FROM bi_routes"),
    }
    results = {}
    for label, queries in pairs.items():
        left, right = (db.execute(f"SELECT {query}").fetchone()[0] for query in queries)
        results[label] = {"source": left, "model": right, "passed": (left or 0) == (right or 0)}
    checks = {
        "orders_without_customer": "SELECT COUNT(*) FROM orders LEFT JOIN customers USING (customer_id) WHERE customer_unique_id IS NULL",
        "items_without_order": "SELECT COUNT(*) FROM items LEFT JOIN orders USING (order_id) WHERE orders.order_id IS NULL",
        "items_without_product": "SELECT COUNT(*) FROM items LEFT JOIN products USING (product_id) WHERE products.product_id IS NULL",
        "items_without_seller": "SELECT COUNT(*) FROM items LEFT JOIN sellers USING (seller_id) WHERE sellers.seller_id IS NULL",
        "payments_without_order": "SELECT COUNT(*) FROM payments LEFT JOIN orders USING (order_id) WHERE orders.order_id IS NULL",
        "reviews_without_order": "SELECT COUNT(*) FROM reviews LEFT JOIN orders USING (order_id) WHERE orders.order_id IS NULL",
        "orders_without_purchase_date": "SELECT COUNT(*) FROM order_fact WHERE purchase_date IS NULL",
        "in_scope_without_payment": "SELECT COUNT(*) FROM bi_orders WHERE payment_count = 0",
        "in_scope_without_review": "SELECT COUNT(*) FROM bi_orders WHERE review_score IS NULL",
        "in_scope_unknown_delivery": "SELECT COUNT(*) FROM bi_orders WHERE delay_days IS NULL",
        "in_scope_multi_seller": "SELECT COUNT(*) FROM bi_orders WHERE seller_count > 1",
        "raw_orders_with_multiple_reviews": "SELECT COUNT(*) FROM (SELECT order_id FROM reviews GROUP BY order_id HAVING COUNT(*) > 1)",
        "cohort_exceeds_size": "SELECT COUNT(*) FROM bi_cohorts WHERE active_customers > cohort_size",
        "censored_cohort_with_value": "SELECT COUNT(*) FROM bi_cohorts WHERE observed = 0 AND active_customers IS NOT NULL",
        "censored_repeat_with_value": "SELECT COUNT(*) FROM bi_repeat WHERE eligible_90d = 0 AND repeated_90d IS NOT NULL",
    }
    profile = {key: db.execute(sql).fetchone()[0] for key, sql in checks.items()}
    if not all(check["passed"] for check in results.values()) or any(
        profile[key] for key in ("cohort_exceeds_size", "censored_cohort_with_value", "censored_repeat_with_value")
    ):
        raise ValueError(f"Model reconciliation failed: {results}; {profile}")
    coverage = db.execute("SELECT MIN(purchase_date), MAX(purchase_date) FROM order_fact").fetchone()
    return {
        "source_row_counts": counts,
        "purchase_date_min": coverage[0], "purchase_date_max": coverage[1],
        "analysis_start_inclusive": START, "analysis_end_exclusive": END,
        "source_order_status_counts": dict(db.execute("SELECT order_status, COUNT(*) FROM orders GROUP BY order_status")),
        "reconciliations": results, "quality_profile": profile,
    }


def export(db, folder):
    for name in EXPORTS:
        rows = db.execute(f"SELECT * FROM {name}")
        with (folder / f"{name}.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(column[0] for column in rows.description)
            writer.writerows(rows)


def write_memo(db, path):
    db.row_factory = sqlite3.Row
    kpi = db.execute("SELECT * FROM kpi_reconciliation").fetchone()
    peak = db.execute(
        "SELECT * FROM monthly_performance WHERE delivered_orders > 0 "
        "ORDER BY item_sales_cents DESC, month_start LIMIT 1"
    ).fetchone()
    groups = {row["delivery_group"]: row for row in db.execute("SELECT * FROM delivery_review")}
    late = groups.get("Late")
    on_time = groups.get("On time or early")
    state = db.execute(
        "SELECT * FROM delivery_states WHERE late_orders > 0 "
        "ORDER BY late_orders DESC, eligible_orders DESC, customer_state LIMIT 1"
    ).fetchone()
    db.row_factory = None

    lines = ["# Olist decision memo", "", f"Delivered orders purchased from {START} through August 2018.", ""]
    if peak:
        lines += [
            f"1. **Marketplace performance.** The highest-sales month was {peak['month_start'][:7]} "
            f"with BRL {peak['item_sales_cents']/100:,.2f} in item sales and "
            f"{peak['delivered_orders']:,} delivered orders. Compare volume and basket size in this month "
            "when setting capacity targets. Item sales exclude freight and measure transaction value.", "",
        ]
    else:
        lines += ["1. **Marketplace performance.** No delivered orders in the analysis window.", ""]
    if kpi["repeat_rate_90d"] is not None:
        lines += [
            f"2. **Repeat buying.** {kpi['repeat_customers']:,} of {kpi['repeat_eligible']:,} eligible first-time "
            f"customers reordered within 90 days ({kpi['repeat_rate_90d']:.2%}). Test a post-delivery "
            "follow-up with a holdout and track 90-day repeat rate. Purchase history cannot explain "
            "why a customer did not reorder.", "",
        ]
    else:
        lines += ["2. **Repeat buying.** No first-time customers had a complete 90-day follow-up.", ""]
    if late and on_time and late["reviewed_orders"] and on_time["reviewed_orders"]:
        lines += [
            f"3. **Delivery and reviews.** Reviewed late orders averaged {late['avg_review']:.2f}/5 "
            f"({late['reviewed_orders']:,} reviewed) and reviewed on-time or early orders averaged "
            f"{on_time['avg_review']:.2f}/5 ({on_time['reviewed_orders']:,} reviewed). "
            f"Investigate {state['customer_state']} first by late-order volume "
            f"({state['late_orders']:,} of {state['eligible_orders']:,} eligible orders), then inspect its "
            "single-seller routes. Missing scores may bias this observed association.", "",
        ]
    else:
        lines += ["3. **Delivery and reviews.** Both groups need reviewed orders for a score comparison.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def build(raw, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temp:
        staging = Path(temp)
        with closing(sqlite3.connect(staging / "olist.sqlite")) as db:
            counts = load_sources(db, raw)
            db.execute("CREATE TABLE settings (start_date TEXT NOT NULL, end_date TEXT NOT NULL)")
            db.execute("INSERT INTO settings VALUES (?, ?)", (START, END))
            for script in sorted((ROOT / "sql").glob("*.sql")):
                db.executescript(script.read_text(encoding="utf-8"))
            report = validate(db, counts)
            export(db, staging)
            write_memo(db, staging / "decision_memo.md")
            db.commit()
        (staging / "validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        destination.mkdir(parents=True, exist_ok=True)
        for path in staging.iterdir():
            path.replace(destination / path.name)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=ROOT / "data" / "raw",
                        help="Directory of original Olist CSVs, or the original Kaggle ZIP")
    parser.add_argument("--output", type=Path, default=ROOT / "outputs")
    args = parser.parse_args()
    try:
        if args.raw.is_file() and args.raw.suffix.lower() == ".zip":
            with TemporaryDirectory() as temp, ZipFile(args.raw) as archive:
                folder = Path(temp)
                filenames = {source_name(table) for table in SOURCES}
                for entry in archive.infolist():
                    name = Path(entry.filename).name
                    if not entry.is_dir() and name in filenames:
                        with archive.open(entry) as source, (folder / name).open("xb") as target:
                            copyfileobj(source, target)
                report = build(folder, args.output)
        else:
            report = build(args.raw, args.output)
    except (BadZipFile, ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f"Build failed. {exc}\n")
    print(f"Imported {sum(report['source_row_counts'].values()):,} source rows.")
    print(f"Passed {len(report['reconciliations'])} SQL reconciliations. Outputs: {args.output.resolve()}")


if __name__ == "__main__":
    main()
