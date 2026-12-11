# Quick-Commerce Assortment & Basket Analytics

![Power BI dashboard: demand and loyalty](assets/dashboard-powerbi-1.png)

**Question:** a dark store has limited shelf space and picker capacity. What should an operator **stock, delist and bundle**?

I answer it with DuckDB SQL on 32.4M order lines, Python for the pipeline, and a 3-page Power BI report. Every finding comes with its trade-off and its limits.

| | |
|---|---|
| **Data** | Public [Instacart Online Grocery](https://www.kaggle.com/c/instacart-market-basket-analysis) dataset, used as a proxy (no prices or delivery data, so everything is in orders, lines and baskets) |
| **Scale** | 3.21M orders · 206k customers · 32.4M order lines · 49,677 products |
| **Stack** | DuckDB SQL (joins, window functions) · Python · Power BI (PBIP project) |
| **Techniques** | Pareto analysis · market-basket affinity (support / lift) · lifecycle segmentation · department penetration vs reorder |

---

## Key findings

| # | Finding | Evidence | Caution |
|---|---|---|---|
| 1 | **Demand is extremely concentrated.** | 9.1% of products (4,538 of 49,677) generate 80% of order lines | The tail is not free: it uses shelf space and picker time |
| 2 | **Loyalty makes baskets more repeat-heavy, not bigger.** | Basket size flat (10.08 → 10.15 items); repeat share 34.7% → 79.2% by tenure | Partly mechanical, and tenure groups are different customers (206k vs 48k) |
| 3 | **Produce and dairy anchor the basket.** | Penetration 74.9% / 67.7%; dairy reorders at 67.0%. Pantry: 34.8% penetration, 34.7% reorder | Department rates mix staples and occasional items |
| 4 | **Best bundles are use-cases, not random pairs.** | Blueberries + strawberries 23.1× lift; sparkling-water family 18.0×; jalapeño + cilantro 9.6× | Top 120 products only; lift is co-occurrence, not incrementality |
| 5 | **Low reorder is not automatically a delist signal.** | Aluminium foil reorders 21.7%, ketchup 32.1%, light brown sugar 27.6% | Could be a long replenishment cycle, pack size, price or quality; the data cannot separate them |

## Recommendations (and the trade-off in each)

| # | Recommendation | Trade-off / next step |
|---|---|---|
| 1 | **Protect the anchors:** guarantee produce and dairy availability first | Stockouts cost the whole basket, but there is no margin or waste data to weigh against |
| 2 | **Rationalise the tail in waves**, testing delisting in cohorts | Some tail SKUs serve niche customers; measure repeat rate of affected customers |
| 3 | **Test habit plays, not bigger baskets** (reorder shortcuts, reminders, subscriptions) | A hypothesis: needs a control group, since the tenure curve rises mechanically |
| 4 | **Launch use-case bundles** (sparkling-water multipacks, berry packs, recipe kits) | Run a bundled-price test and measure incremental baskets, not attachment |
| 5 | **Audit low-reorder listings before delisting** | Check replenishment cycle, pack size, price and quality first |
| 6 | **Staff to the demand curve:** coded days 0 and 1 carry ~17.3% of weekly orders each; peak slot is Day 1 at 10:00 (52,999 orders) | Shift picker capacity, not total headcount; verify the day encoding before naming weekdays |

---

## Dashboard

| Page 2: customer behaviour and bundles | Page 3: operations |
|---|---|
| ![Power BI page 2](assets/dashboard-powerbi-2.png) | ![Power BI page 3](assets/dashboard-powerbi-3.png) |

The report is a Power BI project in [`powerbi/`](powerbi/README.md) (opening instructions there).

## Method

Raw CSVs (~700 MB) load into a persistent DuckDB warehouse. A 32.4M-row `order_lines` table joins orders, products, aisles and departments, so each query runs in seconds.

| Analysis | Definition |
|---|---|
| Penetration | Share of baskets with at least one line from the department |
| Reorder rate | Share of lines that repeat a product the customer bought before |
| Pareto | Running total of lines (window function), products ranked by volume |
| Affinity | Support and lift among the top 120 products, pairs seen in 1,000+ baskets |
| Lifecycle | Buckets on each customer's `order_number` (1st, 2–3, 4–9, 10–20, 21+) |
| Demand timing | Orders by coded day (0–6) and hour |

## Run it

```bash
pip install -r requirements.txt
python src/download_data.py   # ~700 MB, once
python src/build.py           # CSV -> DuckDB (~10 s)
python src/analyze.py         # queries -> data/processed/ and Power BI extracts
```

```
├── sql/        00_build.sql, 01_kpis.sql … 08_reorder_leaders.sql
├── src/        download_data.py · build.py · analyze.py
├── data/processed/   exported analysis CSVs (raw data and .duckdb not committed)
├── powerbi/    Power BI project + CSV extracts
└── assets/     dashboard screenshots
```

---

## Caveats

- **US grocery data, not Indian quick commerce.** The structure (concentration, repeat behaviour, affinity) transfers; the exact shares do not.
- **No prices.** Findings are in baskets and lines, not revenue. A real deployment must weight by margin.
- **Prior split only** (3.21M orders of the dataset's prior/train/test split).
- **Reorder rate is line-level** and starts at 0% on a first order, which is why the tenure curve rises even if behaviour is stable.
- **Tenure groups are different customers**, so the flat basket-size line is not a same-customer comparison. A cohort view would be the stronger test.
- **Affinity is correlation**, computed only for the top 120 products.
- **Day-of-week mapping is not asserted.** The files do not document what `order_dow` 0 means. The peak shape (two adjacent high days, a late-morning peak) holds either way.

## Possible extensions

- Add price and margin data (real or clearly labelled simulated) to move from lines to revenue and profit.
- Track the same customers across orders to separate loyalty from customer mix.
- Design an A/B test for the bundle and reorder-shortcut recommendations (metric: incremental baskets).
- Extend affinity beyond the top 120 products.
