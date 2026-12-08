"""
analyze.py — run every analysis query and export CSVs.

Run:  python src/build.py   (once)
      python src/analyze.py

Writes data/processed/*.csv and the Power BI extracts under
powerbi/Quick-Commerce-Assortment/data/ (see export_powerbi below;
powerbi/build_dashboard.py then rebuilds the report definition from them).
"""
from __future__ import annotations

import pathlib

import duckdb
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
SQL = ROOT / "sql"
DB = ROOT / "data" / "instacart.duckdb"
OUT = ROOT / "data" / "processed"
PBI_DATA = ROOT / "powerbi" / "Quick-Commerce-Assortment" / "data"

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

def export_powerbi(results: dict[str, pd.DataFrame],
                   top_reorder: pd.DataFrame,
                   bottom_reorder: pd.DataFrame,
                   out_dir: pathlib.Path = PBI_DATA) -> None:
    """Write the CSV extracts consumed by the Power BI report.

    Column names/order match powerbi/Quick-Commerce-Assortment/data/*.csv
    (the semantic model's partitions read them by header). Derived columns
    (LoyaltyBand, PairShort, DayOrder, Slot, SlotOrder) are computed here so
    the extracts are complete without powerbi/build_dashboard.py, which
    recomputes the same values idempotently when rebuilding the report.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    k = results["kpis"].iloc[0]
    pareto = results["pareto_summary"].iloc[0]

    pd.DataFrame([{
        "Orders": int(k["orders"]),
        "Customers": int(k["customers"]),
        "OrderLines": int(k["order_lines"]),
        "AvgBasket": float(k["avg_basket_size"]),
        "ReorderPct": float(k["reorder_line_pct"]),
        "Products": int(pareto["products"]),
        "ProductsFor80": int(pareto["products_for_80pct"]),
    }]).to_csv(out_dir / "KPIs.csv", index=False)

    basket = results["basket"].rename(columns={
        "pct_orders": "PctOrders"})
    basket[["basket_size", "orders", "PctOrders"]] \
        .rename(columns={"basket_size": "Items in basket"}) \
        .rename(columns={"orders": "Orders"}) \
        .to_csv(out_dir / "Basket.csv", index=False)

    departments = results["departments"].copy()
    departments["LoyaltyBand"] = [
        "Anchor · reorder ≥ 50%" if v >= 50 else "Traffic · reorder < 50%"
        for v in departments["reorder_pct"]
    ]
    departments = departments.rename(columns={
        "distinct_products": "DistinctProducts",
        "penetration_pct": "PenetrationPct",
        "reorder_pct": "ReorderPct",
        "items_per_basket": "ItemsPerBasket",
    })
    departments[["department", "lines", "DistinctProducts", "orders",
                 "PenetrationPct", "ReorderPct", "ItemsPerBasket",
                 "LoyaltyBand"]] \
        .rename(columns={"department": "Department", "lines": "Lines",
                         "orders": "Orders"}) \
        .to_csv(out_dir / "Departments.csv", index=False)

    results["pareto_curve"][["pct_products", "pct_volume"]] \
        .rename(columns={"pct_products": "% of products",
                         "pct_volume": "Cumulative demand %"}) \
        .to_csv(out_dir / "ParetoCurve.csv", index=False)

    pd.DataFrame([
        {"Segment": "Core SKUs (80% of demand)",
         "Products": int(pareto["products_for_80pct"])},
        {"Segment": "Long tail", "Products": int(pareto["long_tail_products"])},
    ]).to_csv(out_dir / "Concentration.csv", index=False)

    affinity = results["affinity"].head(8).copy()
    affinity["Rank"] = range(1, len(affinity) + 1)
    affinity["PairName"] = [
        a + " + " + b
        for a, b in zip(affinity["product_a"], affinity["product_b"])
    ]
    affinity["PairShort"] = [
        " ".join(a.split()[:2]) + " + " + " ".join(b.split()[:2])
        for a, b in zip(affinity["product_a"], affinity["product_b"])
    ]
    affinity.rename(columns={
        "product_a": "Product A", "product_b": "Product B",
        "department": "Department", "pair_orders": "Baskets together",
        "support_pct": "SupportPct", "lift": "Lift",
    })[["Rank", "Product A", "Product B", "Department", "Baskets together",
        "SupportPct", "Lift", "PairShort", "PairName"]] \
        .to_csv(out_dir / "Affinity.csv", index=False)

    lifecycle = results["lifecycle"].rename(columns={
        "sort_key": "SortKey", "avg_basket_size": "AvgBasket",
        "reorder_pct": "ReorderPct"})
    lifecycle[["tenure", "SortKey", "orders", "customers", "AvgBasket",
               "ReorderPct"]] \
        .rename(columns={"tenure": "Tenure", "orders": "Orders",
                         "customers": "Customers"}) \
        .to_csv(out_dir / "Lifecycle.csv", index=False)

    hours = results["hours"].copy()
    # Labels stay numeric (Day 0..6): the weekday encoding is not documented
    # in the files used, so no weekday names are asserted here.
    hours["Day"] = "Day " + hours["order_dow"].astype(int).astype(str)
    hours["DayOrder"] = hours["order_dow"].astype(int) + 1
    hours["Slot"] = [
        f"Day{int(d)} {int(h):02d}:00"
        for d, h in zip(hours["order_dow"], hours["order_hour_of_day"])
    ]
    hours["SlotOrder"] = (hours["DayOrder"] - 1) * 24 + hours["order_hour_of_day"]
    hours = hours.sort_values("SlotOrder")
    hours.rename(columns={"order_dow": "DayNum",
                          "order_hour_of_day": "Hour",
                          "orders": "Orders"})[
        ["Day", "DayNum", "Hour", "Orders", "DayOrder", "Slot", "SlotOrder"]
    ].to_csv(out_dir / "Hours.csv", index=False)

    hour_totals = (
        results["hours"]
        .groupby("order_hour_of_day", as_index=False)["orders"].sum()
        .rename(columns={"order_hour_of_day": "Hour", "orders": "Orders"})
        .sort_values("Hour")
    )
    hour_totals.to_csv(out_dir / "HourTotals.csv", index=False)

    def product_table(df: pd.DataFrame) -> pd.DataFrame:
        return df.rename(columns={
            "product_name": "Product", "reorder_pct": "Reorder %"})[
            ["department", "Product", "lines", "Reorder %"]] \
            .rename(columns={"department": "Department", "lines": "Order lines"})

    product_table(top_reorder.head(6)).to_csv(out_dir / "KeepList.csv", index=False)
    # Power BI list is worst-first.
    bottom_asc = bottom_reorder.sort_values("reorder_pct", ascending=True)
    product_table(bottom_asc.head(6)).to_csv(out_dir / "ListCandidates.csv", index=False)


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
    reorder = results["reorder"]

    # reorder leaders / laggards (top and bottom 10)
    reorder_sorted = reorder.sort_values("reorder_pct", ascending=False)
    top_reorder = reorder_sorted.head(10)
    bottom_reorder = reorder_sorted[reorder_sorted["lines"] >= 10000].tail(10)

    export_powerbi(results, top_reorder, bottom_reorder)

    print()
    print(f"orders            {kpis['orders']:,}")
    print(f"customers         {kpis['customers']:,}")
    print(f"order lines       {kpis['order_lines']:,}")
    print(f"avg basket        {kpis['avg_basket_size']}")
    print(f"reorder line %    {kpis['reorder_line_pct']}")
    print(f"products for 80%  {pareto['products_for_80pct']:,} "
          f"({pareto['pct_products_for_80pct']}% of assortment)")
    print(f"power bi extracts -> {PBI_DATA}")


if __name__ == "__main__":
    main()
