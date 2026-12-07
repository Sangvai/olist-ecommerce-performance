"""End-to-end verification on synthetic data. Run from the project folder."""
from pathlib import Path
import csv
import json
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import subprocess
import sys
import build

with TemporaryDirectory() as temp:
    folder = Path(temp)
    raw = folder / "raw"
    raw.mkdir()
    tables = {
        "orders": [
            ("pre","c0","delivered","2016-12-28 09:00:00","2017-01-02","2017-01-03"),
            ("one","c1","delivered","2017-01-01 09:00:00","2017-01-05","2017-01-04"),
            ("two","c2","delivered","2017-01-20","2017-01-22","2017-01-22"),
            ("multi","c3","delivered","2017-02-01","2017-02-05","2017-02-06"),
            ("latecohort","c4","delivered","2018-08-31","","2018-09-04"),
            ("out","c5","delivered","2018-09-01","2018-09-05","2018-09-06"),
            ("cancel","c6","canceled","2017-01-20","","2017-01-31"),
        ],
        "customers": [("c0","existing","SP"),("c1","repeat","RJ"),("c2","repeat","RJ"),
                      ("c3","existing","SP"),("c4","new","SP"),("c5","new","SP"),("c6","other","SP")],
        "items": [("one",1,"p","s","10.01","2.50"),("one",2,"p","s","5.99","0.50"),
                  ("two",1,"p","s","9.00","0"),("multi",1,"p","s","3.00","0"),("multi",2,"p","z","4.00","0")],
        "payments": [("one",1,"12.00"),("one",2,"7.00"),("two",1,"9.00")],
        "reviews": [("r","one",1,"2017-01-05","2017-01-06"),("r","one",2,"2017-01-05","2017-01-08"),
                    ("x","two",5,"2017-01-22","2017-01-23"),("z","multi",4,"2017-02-06","2017-02-07")],
        "products": [("p","produto")], "sellers": [("s","SP"),("z","RJ")],
        "translation": [("produto","product")], "geolocation": [("01000","-1","-2"),("01000","-1","-2")],
    }
    archive = folder / "archive.zip"
    with ZipFile(archive, "w") as zipped:
        for table, rows in tables.items():
            path = raw / build.source_name(table)
            with path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(build.SOURCES[table][0].split())
                writer.writerows(rows)
            zipped.write(path, f"original/{path.name}")
    output = folder / "output"
    subprocess.run([sys.executable, "build.py", "--raw", str(archive), "--output", str(output)], check=True)
    report = json.loads((output / "validation.json").read_text())
    assert report["quality_profile"]["in_scope_multi_seller"] == 1
    assert report["quality_profile"]["raw_orders_with_multiple_reviews"] == 1
    with (output / "kpi_reconciliation.csv").open(newline="") as handle:
        kpi = next(csv.DictReader(handle))
    expected = {"delivered_orders": "4", "item_sales_cents": "3200", "customer_payment_cents": "2800",
                "late_orders": "1", "late_avg_review": "2.0", "repeat_eligible": "1", "repeat_customers": "1"}
    assert all(kpi[key] == value for key, value in expected.items()), kpi
    with (output / "bi_cohorts.csv").open(newline="") as handle:
        cohort = list(csv.DictReader(handle))
    assert next(row for row in cohort if row["cohort_month"] == "2018-08-01" and row["month_offset"] == "1")["active_customers"] == ""
    assert (output / "decision_memo.md").exists()
    with (output / "month_coverage.csv").open(newline="") as handle:
        months = {row["month_start"]: row for row in csv.DictReader(handle)}
    assert months["2016-12-01"]["in_scope"] == "0"
    assert months["2018-09-01"]["in_scope"] == "0"
    assert all(check["passed"] for check in report["reconciliations"].values())
    print("Fixture assertions passed. These values are synthetic.")
