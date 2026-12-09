# Power BI dashboard

![Page 1 — What drives demand?](../assets/dashboard-powerbi-1.png)

![Page 2 — How do customers buy?](../assets/dashboard-powerbi-2.png)

![Page 3 — What should operations do?](../assets/dashboard-powerbi-3.png)

Three-page Power BI report.

- **What drives demand?** KPI cards, Pareto curve, penetration vs loyalty by department.
- **How do customers buy?** Basket-size distribution, basket/repeat share by tenure, strongest bundle pairs (top 120 products).
- **What should operations do?** Keep/protect and review-before-delisting tables (top 6 each), orders by coded day (Day 0–6) × hour. Weekday names are not asserted (see the main README's Caveats).

## Open it

1. In `Quick-Commerce-Assortment.SemanticModel/definition/expressions.tmdl`, replace the `DataFolder` placeholder (`C:\path\to\data`) with the absolute path to the `powerbi/Quick-Commerce-Assortment/data` folder on your machine.
2. Open `Quick-Commerce-Assortment.pbip` in Power BI Desktop.
3. Refresh once (Home → Refresh), then save if you want to keep the refreshed cache locally.

## Refresh the data

```bash
python src/analyze.py                # processed CSVs + Power BI extracts
```

Keep visual folder names short: this project lives under a deep path, and long names exceed Windows' 260-character path limit in Power BI's reader.
