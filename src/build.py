"""
build.py — load the raw CSVs into a persistent DuckDB warehouse.

The 32M-row order-lines table is materialised once so every analysis
query runs in seconds instead of re-parsing 600 MB of CSV.

Run:  python src/build.py
"""
from __future__ import annotations

import os
import pathlib
import time

import duckdb

ROOT = pathlib.Path(__file__).resolve().parents[1]
SQL = ROOT / "sql" / "00_build.sql"
DB = ROOT / "data" / "instacart.duckdb"


def main() -> None:
    os.chdir(ROOT)  # 00_build.sql uses paths relative to the repo root
    DB.parent.mkdir(parents=True, exist_ok=True)
    DB.unlink(missing_ok=True)
    con = duckdb.connect(str(DB))
    t0 = time.time()
    con.execute(SQL.read_text(encoding="utf-8"))
    for table in ("orders", "order_lines", "products"):
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"{table:<12} {n:>12,}")
    con.close()
    print(f"warehouse -> {DB} ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    main()
