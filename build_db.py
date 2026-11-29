#!/usr/bin/env python3
"""Build the bundled SQLite store (data/us-warn.db) from the bundled
CSV snapshot (data/us-warn.csv).

The CSV is the US WARN layoff dataset assembled by Second Desk from
state-published WARN notice lists (see README.md "Source"). Rows are
company-level only, exactly as the dataset holds them; this script
only changes the container (CSV -> SQLite) and normalizes
workers_affected to a number where the source value parses as one.

Run:  python3 build_db.py
"""

import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CSV_PATH = ROOT / "data" / "us-warn.csv"
DB_PATH = ROOT / "data" / "us-warn.db"

COLUMNS = [
    "employer", "site_city", "site_state", "county", "workers_affected",
    "notice_date", "effective_date", "notice_type", "notice_type_raw",
    "industry_raw", "locations_raw", "workers_note", "short_notice",
    "source_url", "source_state",
]


def _workers(value):
    """'80.0' -> 80, '' -> None. The source publishes whole people;
    a value that does not parse stays NULL rather than invented."""
    v = (value or "").strip()
    if not v:
        return None
    try:
        f = float(v)
    except ValueError:
        return None
    return int(f) if f == int(f) else f


def main():
    if DB_PATH.exists():
        DB_PATH.unlink()
    conn = sqlite3.connect(DB_PATH)
    try:
        cols_sql = ", ".join(
            f"{c} {'NUMERIC' if c == 'workers_affected' else 'TEXT'}"
            for c in COLUMNS)
        conn.execute(f"CREATE TABLE layoffs ({cols_sql})")
        with open(CSV_PATH, newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            missing = [c for c in COLUMNS if c not in reader.fieldnames]
            if missing:
                raise SystemExit(f"CSV is missing columns: {missing}")
            rows = []
            for raw in reader:
                row = {c: (raw.get(c) or "").strip() for c in COLUMNS}
                row["workers_affected"] = _workers(raw.get("workers_affected"))
                rows.append(tuple(row[c] for c in COLUMNS))
        marks = ", ".join("?" * len(COLUMNS))
        conn.executemany(
            f"INSERT INTO layoffs ({', '.join(COLUMNS)}) VALUES ({marks})",
            rows)
        conn.execute("CREATE INDEX idx_layoffs_state ON layoffs (site_state)")
        conn.execute("CREATE INDEX idx_layoffs_notice ON layoffs (notice_date)")
        conn.execute("CREATE INDEX idx_layoffs_employer ON layoffs (employer)")
        conn.commit()
        count = conn.execute("SELECT COUNT(*) FROM layoffs").fetchone()[0]
        anchor = conn.execute(
            "SELECT MAX(notice_date) FROM layoffs").fetchone()[0]
    finally:
        conn.close()
    print(f"Built {DB_PATH}: {count} records, newest notice_date {anchor}")


if __name__ == "__main__":
    main()
