"""
Database tools the agents use: read the schema and run SQL safely (read-only).
"""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
DATABASES = {
    "retail": ROOT / "data" / "retail.duckdb",
    "saas": ROOT / "data" / "saas.duckdb",
    "marketing": ROOT / "data" / "marketing.duckdb",
}


def get_schema(domain):
    """Return every table and its columns as plain text, for the AI to read.
    Text columns with only a few different values also list those values,
    so the AI writes status = 'completed' and not status = 'COMPLETED'."""
    con = duckdb.connect(str(DATABASES[domain]), read_only=True)
    lines = []
    for (table,) in con.execute("SELECT table_name FROM information_schema.tables ORDER BY table_name").fetchall():
        cols = con.execute(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_name = ? ORDER BY ordinal_position", [table]).fetchall()
        parts = []
        for name, dtype in cols:
            text = f"{name} {dtype}"
            if dtype == "VARCHAR":
                values = con.execute(f'SELECT DISTINCT "{name}" FROM "{table}" LIMIT 13').fetchall()
                if len(values) <= 12:
                    text += " [values: " + ", ".join(repr(v[0]) for v in values) + "]"
            parts.append(text)
        lines.append(f"{table}({', '.join(parts)})")
    con.close()
    return "\n".join(lines)


def run_sql(domain, sql, max_rows=50):
    """Run one SQL query read-only. Returns (rows, error). Only one of them is set."""
    con = duckdb.connect(str(DATABASES[domain]), read_only=True)
    try:
        rows = con.execute(sql).fetchmany(max_rows)
        return rows, None
    except Exception as e:
        return None, str(e)
    finally:
        con.close()


def first_value(rows):
    """The answer is the first cell of the first row, as text."""
    if not rows or rows[0][0] is None:
        return ""
    return str(rows[0][0])


if __name__ == "__main__":
    print(get_schema("retail"))
    rows, err = run_sql("retail", "SELECT COUNT(*) FROM orders")
    print("\nTest query:", rows, err)
    rows, err = run_sql("retail", "DROP TABLE orders")
    print("Blocked write:", err[:60] if err else "NOT BLOCKED")