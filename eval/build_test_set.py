"""
Runs every test question against its database and saves the results to eval/test_set.csv.
The answers are worked out by running the SQL, so they always match the data.
"""
import csv
import importlib
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))

DOMAINS = {
    "retail": ("questions_retail", ROOT / "data" / "retail.duckdb"),
    "saas": ("questions_saas", ROOT / "data" / "saas.duckdb"),
    "marketing": ("questions_marketing", ROOT / "data" / "marketing.duckdb"),
}


def answer(con, sql):
    rows = con.execute(sql).fetchall()
    value = rows[0][0] if rows else None
    return "" if value is None else str(value)


out_rows = []
for domain, (module_name, db_path) in DOMAINS.items():
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError:
        print(f"{domain:10s} skipped (no {module_name}.py yet)")
        continue
    con = duckdb.connect(str(db_path), read_only=True)
    wrong_count = 0
    for q in module.QUESTIONS:
        correct = answer(con, q["correct_sql"])
        wrong = answer(con, q["wrong_sql"]) if q["wrong_sql"] else ""
        if q["wrong_sql"]:
            wrong_count += 1
            if wrong == correct:
                print(f"WARNING {q['id']}: the planted mistake gives the same answer")
        out_rows.append({
            "id": q["id"], "domain": domain, "question": q["question"],
            "correct_sql": " ".join(q["correct_sql"].split()), "correct_answer": correct,
            "wrong_sql": " ".join(q["wrong_sql"].split()) if q["wrong_sql"] else "",
            "wrong_answer": wrong, "error_code": q["error_code"] or "",
        })
    con.close()
    print(f"{domain:10s} {len(module.QUESTIONS)} questions, {wrong_count} with a planted mistake")

out_path = ROOT / "eval" / "test_set.csv"
with open(out_path, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
    writer.writeheader()
    writer.writerows(out_rows)
print(f"\nSaved {len(out_rows)} questions to {out_path}")