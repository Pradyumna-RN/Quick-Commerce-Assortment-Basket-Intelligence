"""
analyze.py — run every analysis query, export CSVs and dashboard data.

Run:  python src/build.py   (once)
      python src/analyze.py
"""
from __future__ import annotations

import json
import pathlib

import duckdb
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
SQL = ROOT / "sql"
DB = ROOT / "data" / "instacart.duckdb"
OUT = ROOT / "data" / "processed"
DASH = ROOT / "dashboard" / "data.js"

QUERIES = {
    "kpis": "01_kpis.sql",
    "basket": "02_basket_distribution.sql",
    "departments": "03_departments.sql",
    "pareto_summary": "04_pareto_summary.sql",
    "pareto_curve": "04_pareto_curve.sql",
    "affinity": "05_affinity.sql",
    "lifecycle": "06_lifecycle.sql",
    "hours": "07_hours.sql",
    "reorder": "08_reorder_leaders.sql",
}

DAYS = ["Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]


def to_records(df: pd.DataFrame) -> list[dict]:
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].dt.strftime("%Y-%m-%d")
    out = out.astype(object).where(pd.notna(out), None)
    return json.loads(out.to_json(orient="records", date_format="iso"))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    results: dict[str, pd.DataFrame] = {}
    for name, fname in QUERIES.items():
        df = con.execute((SQL / fname).read_text(encoding="utf-8")).df()
        results[name] = df
        df.to_csv(OUT / f"{name}.csv", index=False)
        print(f"{name:<16} {len(df):>7,} rows")

    kpis = results["kpis"].iloc[0].to_dict()
    pareto = results["pareto_summary"].iloc[0].to_dict()
    departments = results["departments"]
    lifecycle = results["lifecycle"]
    reorder = results["reorder"]
    hours = results["hours"]
    affinity = results["affinity"]

    # day x hour heatmap matrix
    day_labels = {i: DAYS[i] for i in range(7)}
    hours["day"] = hours["order_dow"].map(day_labels)
    heat = (
        hours.pivot_table(index="day", columns="order_hour_of_day",
                          values="orders", aggfunc="sum")
        .reindex(DAYS)
        .fillna(0)
        .astype(int)
    )
    heat_cells = [
        {"day": d, "hour": int(h), "orders": int(heat.loc[d, h])}
        for d in DAYS for h in heat.columns
    ]

    # reorder leaders / laggards (top and bottom 10)
    reorder_sorted = reorder.sort_values("reorder_pct", ascending=False)
    top_reorder = reorder_sorted.head(10)
    bottom_reorder = reorder_sorted[reorder_sorted["lines"] >= 10000].tail(10)

    payload = {
        "generated_at": pd.Timestamp.now().strftime("%Y-%m-%d"),
        "source": "Instacart Online Grocery Basket Analysis (public mirror)",
        "kpis": {k: (None if pd.isna(v) else (v.item() if hasattr(v, "item") else v))
                 for k, v in kpis.items()},
        "pareto": {k: (None if pd.isna(v) else (v.item() if hasattr(v, "item") else v))
                   for k, v in pareto.items()},
        "basket": to_records(results["basket"]),
        "departments": to_records(departments),
        "pareto_curve": to_records(results["pareto_curve"]),
        "affinity": to_records(affinity),
        "lifecycle": to_records(lifecycle),
        "heat": heat_cells,
        "hours": [DAYS[i] for i in range(7)],
        "top_reorder": to_records(top_reorder),
        "bottom_reorder": to_records(bottom_reorder),
    }
    DASH.parent.mkdir(parents=True, exist_ok=True)
    DASH.write_text("window.DATA = " + json.dumps(payload, indent=2) + ";\n", encoding="utf-8")

    print()
    print(f"orders            {kpis['orders']:,}")
    print(f"customers         {kpis['customers']:,}")
    print(f"order lines       {kpis['order_lines']:,}")
    print(f"avg basket        {kpis['avg_basket_size']}")
    print(f"reorder line %    {kpis['reorder_line_pct']}")
    print(f"products for 80%  {pareto['products_for_80pct']:,} "
          f"({pareto['pct_products_for_80pct']}% of assortment)")
    print(f"\ndashboard data -> {DASH}")


if __name__ == "__main__":
    main()
