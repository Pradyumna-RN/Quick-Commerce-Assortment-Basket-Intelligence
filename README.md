# Quick-Commerce Assortment & Basket Analytics

![Dashboard preview](assets/dashboard.png)

**Business question:** a dark store has finite shelf space and finite picker capacity. Which products carry demand, which listings look popular but disappoint, what sells together, and when does demand land? In short — **what should a quick-commerce operator stock, delist and bundle?**

[Open the dashboard](dashboard/index.html) · 3.21M orders · 206k customers · 32.4M order lines · 49,677 products

---

## The five findings

1. **Demand is extremely concentrated.** **4,538 of 49,677 products (9.1%) generate 80% of all order lines.** The other 45,139 SKUs share the remaining 20%. That is the core range argument: the long tail is not free — it consumes shelf space, picker time and shrinkage.
2. **Baskets do not grow with loyalty — repeat share does.** Average basket size is **10.08 items on the first order and 10.15 by order 21+**, essentially flat. What climbs is the repeat share: **34.7% at order 2–3 → 55.8% at 4–9 → 69.8% at 10–20 → 79.2% at 21+**. Growth comes from habit, not larger trips.
3. **Produce and dairy are the anchors; pantry is traffic without loyalty.** Produce appears in **74.9%** of baskets and dairy in **67.7%**; dairy has the highest reorder rate of any department at **67.0%**. Pantry has 34.8% penetration but only a **34.7% reorder rate** — people buy ingredients occasionally, not habitually.
4. **The strongest bundles are use-case bundles, not random pairs.** Blueberries + strawberries co-occur at **23.1× lift**; the sparkling-water family clusters at 18.0×, 13.3× and 12.1×; jalapeño + cilantro (9.6×) and bell peppers (7.7×) are recipe bundles. These are complete use-cases, which is why they lift basket size without discounting.
5. **Low reorder is not always a one-off.** Banana is the highest-volume product with a **84.4% reorder rate** (472k lines), and organic milk variants sit at 85–86%. At the other end, **aluminium foil reorders only 21.7%** of the time — suspicious for a product that should be replenished. Ketchup (32.1%) and light brown sugar (27.6%) are similar. Those are listing problems to investigate, not automatic delists.

## KPI snapshot

| Metric | Value |
|---|---|
| Orders analysed (prior split) | 3,214,874 |
| Customers | 206,209 |
| Order lines | 32,434,489 |
| Average basket | 10.09 items |
| Repeat share of lines | 58.97% |
| Avg days between orders | 11.1 |
| Products for 80% of demand | 4,538 (9.14%) |
| Busiest slot | Sunday 10:00 — 52,999 orders |
| Busiest day | Saturday–Sunday, ~557k orders each |

## Recommendations (and the trade-off in each)

| # | Recommendation | Evidence | Trade-off / next step |
|---|---|---|---|
| 1 | **Protect the anchors.** Guarantee availability of produce and dairy before anything else. | 74.9% / 67.7% penetration; dairy 67.0% reorder | Stockouts here cost the whole basket, but these are also the lowest-margin, highest-shrink categories — track waste, not just availability. |
| 2 | **Rationalise the tail in waves, not at once.** Rank the 45k tail SKUs by local demand and test delisting in cohorts. | 9.1% of SKUs → 80% of demand | Some tail SKUs are the only option for a niche customer; blind cuts trade margin for churn. Measure repeat rate of affected customers. |
| 3 | **Invest in habit, not bigger baskets.** Reorder shortcuts, replenishment reminders, subscribe-and-save. | Basket flat 10.08 → 10.15; repeat share 34.7% → 79.2% | The first three orders are the window; discounting a mature customer buys nothing. |
| 4 | **Launch use-case bundles from the affinity list.** Sparkling-water multipacks, salad/recipe kits, berry packs. | 23.1×, 18.0×, 13.3× lift pairs | Affinity is correlation. Run a bundled-price test and measure incremental baskets, not attachment. |
| 5 | **Audit the low-reorder listings before delisting.** Check pack size and quality signals. | Foil 21.7%, ketchup 32.1%, brown sugar 27.6% | A 21.7% reorder rate on foil is more likely a pack-size problem than a demand problem. |
| 6 | **Staff and replenish to the weekend curve.** Peak is Sunday 10:00; Saturday and Sunday each carry ~17% of weekly orders. | 52,999 orders in the single peak slot | A flat schedule under-serves the weekend peak; shift picker capacity, not total headcount. |

## Method

The raw CSVs (~700 MB) load into a persistent DuckDB warehouse. A **32.4M-row `order_lines` table** joins orders, products, aisles and departments, so each analysis query runs in seconds instead of re-parsing CSV.

| Analysis | Definition |
|---|---|
| Penetration | Share of baskets containing at least one line from the department |
| Reorder rate | Share of lines that are repeat purchases of a product the customer bought before |
| Pareto | Window-function running total of lines, ranked by product volume |
| Affinity | Co-occurrence lift among the top 120 products, pairs in 1,000+ baskets |
| Lifecycle | Buckets on each customer's `order_number` |
| Demand timing | Orders (baskets) by day and hour; Instacart encodes day 0 as Saturday, remapped in the export |

## Structure

```
02-quick-commerce-assortment/
├── dashboard/            # interactive report (open index.html)
├── powerbi/              # Power BI mirror of the dashboard, 2 pages (see powerbi/README.md)
├── data/
│   ├── raw/              # downloaded CSVs (not committed)
│   ├── instacart.duckdb  # local warehouse (not committed)
│   └── processed/        # exported analysis CSVs
├── sql/
│   ├── 00_build.sql
│   ├── 01_kpis.sql … 08_reorder_leaders.sql
└── src/
    ├── download_data.py
    ├── build.py          # CSV -> DuckDB
    └── analyze.py        # queries -> CSVs + dashboard data
```

## Reproduce

```bash
pip install -r requirements.txt
python src/download_data.py   # ~700 MB, once
python src/build.py           # ~10 s
python src/analyze.py
# open dashboard/index.html
```

## Caveats

- **US grocery data, not Indian quick commerce.** The *structure* — concentration, repeat behaviour, affinity — transfers; the exact shares do not. State this explicitly when presenting.
- **No prices.** Every recommendation is in baskets, units and lines, not revenue. A real deployment must weight by margin and basket profitability.
- **Prior split only.** The dataset splits orders into prior/train/test; this analysis uses the prior split (3.21M orders). It is a sample, and the public mirror may differ slightly from the Kaggle release.
- **Reorder rate is line-level** and mechanically starts at 0% on a first order, which is why the tenure curve rises even if individual behaviour is stable.
- **Affinity is correlation.** Lift does not prove a bundle will cause incremental spend; it is a hypothesis to test.
- **Department reorder rates mix products** (e.g. pantry contains both staples and occasional ingredients), so use the product-level keep/delist table for decisions.

## Skills demonstrated

DuckDB SQL · multi-table joins on 32M rows · window functions · market-basket affinity (support / lift) · Pareto/ABC analysis · lifecycle segmentation · operations scheduling · dashboard design · explicit trade-off framing and limitations
