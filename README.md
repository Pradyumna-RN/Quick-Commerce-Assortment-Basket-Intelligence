# Quick-Commerce Assortment & Basket Analytics

![Power BI page 1 — demand and loyalty](assets/dashboard-powerbi-1.png)

> **Dataset:** the public **Instacart Online Grocery Shopping** dataset (US grocery orders), used as a proxy for quick-commerce assortment decisions. It has no prices, dark-store or delivery data, so everything below is measured in orders, lines and baskets. See [Caveats](#caveats).

**Business question:** a dark store has finite shelf space and finite picker capacity. Which products carry demand, which listings look popular but disappoint, what sells together, and when does demand land? In short: **what should a quick-commerce operator stock, delist and bundle?**

Power BI report: `powerbi/Quick-Commerce-Assortment/Quick-Commerce-Assortment.pbip` · **3.21M orders · 206k customers · 32.4M order lines · 49,677 products**

**Stack:** DuckDB SQL · Python · Power BI

---

## TL;DR: the five findings

1. **Demand is extremely concentrated:** **9.1% of products (4,538 of 49,677) generate 80% of order lines.**
2. **Loyalty makes trips more repeat-heavy, not bigger:** basket size is flat (**10.08 → 10.15** items), while repeat share climbs **34.7% → 79.2%** (partly mechanical; tenure groups are different customers).
3. **Produce and dairy anchor the basket:** produce is in **74.9%** of baskets and dairy in **67.7%** (dairy reorders at **67.0%**). Pantry has **34.8%** penetration but only **34.7%** reorder.
4. **The best bundles are use-cases, not random pairs:** blueberries + strawberries at **23.1× lift**, sparkling-water family at **18.0×**, plus recipe pairs like jalapeño + cilantro (**9.6×**).
5. **Low reorder is not automatically a delist signal:** aluminium foil reorders only **21.7%**, but it may just be a long replenishment cycle. Investigate before cutting.

Recommendations for each, with their trade-offs, are [below](#recommendations-and-the-trade-off-in-each).

---

## Dashboards

| Page 2: customer behaviour and bundles | Page 3: operations |
|---|---|
| ![Power BI page 2](assets/dashboard-powerbi-2.png) | ![Power BI page 3](assets/dashboard-powerbi-3.png) |

The report is available as a [Power BI project](powerbi/README.md) — see that README for how to open it (notebook analysis included).

---

## The findings in detail

### 1. Demand is extremely concentrated
**4,538 of 49,677 products (9.1%) generate 80% of all order lines.** The other 45,139 SKUs share the remaining 20%. That is the core range argument: the long tail is not free, because it consumes shelf space and picker time.

### 2. Baskets do not grow with loyalty; repeat share does
Average basket size is **10.08 items on the first order and 10.15 by order 21+**, essentially flat. What climbs is the repeat share: **34.7% at order 2–3 → 55.8% at 4–9 → 69.8% at 10–20 → 79.2% at 21+**.

Two cautions apply. Part of the repeat-share rise is mechanical (more history means more chances to repeat). And the tenure groups contain different numbers of customers (206k at the first order vs. 48k at order 21+), so the flat basket line compares different populations, not the same customers over time. Treat this as descriptive, not as proof that habit programmes work.

### 3. Produce and dairy are the anchors; pantry is traffic without loyalty
Produce appears in **74.9%** of baskets and dairy in **67.7%**; dairy has the highest reorder rate of any department at **67.0%**. Pantry has 34.8% penetration but only a **34.7% reorder rate**: people buy ingredients occasionally, not habitually.

### 4. The strongest bundles are use-case bundles
Blueberries + strawberries co-occur at **23.1× lift**; the sparkling-water family clusters at 18.0×, 13.3× and 12.1×; jalapeño + cilantro (9.6×) and bell peppers (7.7×) are recipe bundles. Affinity covers only the top 120 products by volume (pairs seen in 1,000+ baskets), so other bundles are out of scope. Lift measures co-occurrence, not incrementality: whether bundling lifts basket size without discounting is untested.

### 5. Low reorder is not always a one-off
Banana is the highest-volume product, with an **84.4% reorder rate** (472k lines), and organic milk variants sit at 85–86%. At the other end, **aluminium foil reorders only 21.7%** of the time, low for a household staple, though foil may simply have a long replenishment cycle. This data cannot tell that apart from a listing problem (pack size, price or quality). Ketchup (32.1%) and light brown sugar (27.6%) are similar.

---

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
| Peak demand days | Two days (coded 0 and 1) carry ~17.3% of weekly orders each; labelled Saturday and Sunday under the dashboard's assumption (see Caveats) |
| Busiest single slot | Day 1 at 10:00, 52,999 orders (labelled Sunday 10:00 under the same assumption) |

## Recommendations (and the trade-off in each)

| # | Recommendation | Evidence | Trade-off / next step |
|---|---|---|---|
| 1 | **Protect the anchors.** Guarantee availability of produce and dairy before anything else. | 74.9% / 67.7% penetration; dairy 67.0% reorder | Stockouts here cost the whole basket, but this dataset has no margin or waste data, so availability must be weighed against margin and shrinkage once those are measured. |
| 2 | **Rationalise the tail in waves, not at once.** Rank the ~45k tail SKUs by local demand and test delisting in cohorts. | 9.1% of SKUs → 80% of demand | Some tail SKUs are the only option for a niche customer; blind cuts trade margin for churn. Measure the repeat rate of affected customers. |
| 3 | **Test habit plays, not bigger baskets.** Reorder shortcuts, replenishment reminders, subscribe-and-save. | Basket flat 10.08 → 10.15; repeat share 34.7% → 79.2% | A hypothesis, not a conclusion: test against a control (e.g. roll out reorder shortcuts to new cohorts), since the tenure curve rises mechanically and compares different customer groups. |
| 4 | **Launch use-case bundles from the affinity list.** Sparkling-water multipacks, salad/recipe kits, berry packs. | 23.1×, 18.0×, 13.3× lift pairs (top-120 products only) | Affinity is correlation. Run a bundled-price test and measure incremental baskets, not attachment. |
| 5 | **Audit low-reorder listings before delisting.** Check replenishment cycle, pack size, price and quality signals. | Foil 21.7%, ketchup 32.1%, brown sugar 27.6% | Foil's 21.7% may reflect a long purchase cycle, a pack-size/price issue, or quality; this data cannot separate them. |
| 6 | **Staff and replenish to the weekend curve.** Demand peaks on two adjacent days at ~17% of weekly orders each, with a 10:00 peak slot. | 52,999 orders in the single peak slot | A flat schedule under-serves the peak; shift picker capacity, not total headcount. Verify the day encoding before staffing to specific weekdays. |

---

## Method

The raw CSVs (~700 MB) load into a persistent DuckDB warehouse. A **32.4M-row `order_lines` table** joins orders, products, aisles and departments, so each analysis query runs in seconds instead of re-parsing CSV.

| Analysis | Definition |
|---|---|
| Penetration | Share of baskets containing at least one line from the department |
| Reorder rate | Share of lines that are repeat purchases of a product the customer bought before |
| Pareto / ABC | Window-function running total of lines, ranked by product volume |
| Affinity | Co-occurrence support and lift among the top 120 products, for pairs seen in 1,000+ baskets |
| Lifecycle | Buckets on each customer's `order_number` (1st, 2–3, 4–9, 10–20, 21+) |
| Demand timing | Orders (baskets) by day and hour; day labels assume Instacart `order_dow` 0 = Saturday (see Caveats) |

## Repository structure

```
Quick-Commerce-Assortment-Basket-Intelligence/
├── powerbi/              # Power BI report, 3 pages (see powerbi/README.md)
├── assets/               # dashboard screenshots
├── notebooks/            # ABC-XYZ + cohort retention analysis (pandas)
├── data/
│   ├── raw/              # downloaded CSVs (not committed)
│   ├── instacart.duckdb  # local warehouse (not committed)
│   └── processed/        # exported analysis CSVs
├── sql/
│   ├── 00_build.sql
│   └── 01_kpis.sql … 08_reorder_leaders.sql
└── src/
    ├── download_data.py
    ├── build.py          # CSV -> DuckDB
    └── analyze.py        # queries -> processed CSVs, Power BI extracts
```

## Reproduce

```bash
pip install -r requirements.txt
python src/download_data.py          # ~700 MB, once
python src/build.py                  # ~10 s
python src/analyze.py                # also writes the CSV extracts under powerbi/Quick-Commerce-Assortment/data/
python powerbi/build_dashboard.py    # optional: rebuild the Power BI report definition
# optional: open notebooks/01_abc_xyz_cohort.ipynb (ABC-XYZ + cohort retention)
# open powerbi/Quick-Commerce-Assortment/Quick-Commerce-Assortment.pbip in Power BI Desktop (see powerbi/README.md)
```

---

## Caveats

- **US grocery data, not Indian quick commerce.** The *structure* (concentration, repeat behaviour, affinity) transfers; the exact shares do not.
- **No prices.** Every recommendation is in baskets, units and lines, not revenue. A real deployment must weight by margin and basket profitability.
- **Prior split only.** The dataset splits orders into prior/train/test; this analysis uses the prior split (3.21M orders). It is a sample, and the public mirror may differ slightly from the Kaggle release.
- **Reorder rate is line-level** and mechanically starts at 0% on a first order, which is why the tenure curve rises even if individual behaviour is stable.
- **Tenure groups are different customers.** Later tenure buckets contain fewer, likely heavier users, so the flat basket-size line is not a same-customer comparison. A cohort view would be the stronger test.
- **Affinity is correlation**, computed only among the top 120 products by volume. Lift does not prove a bundle will cause incremental spend.
- **Day-of-week labels are an assumption.** Day names assume `order_dow` 0 = Saturday. The files used do not document the encoding. If 0 = Sunday instead, every label shifts by one (the two peak days become Sunday and Monday). The peak *shape* (two adjacent high days, a late-morning peak hour) holds either way; verify before staffing to specific weekdays.
- **Department reorder rates mix products** (e.g. pantry contains both staples and occasional ingredients), so use the product-level reorder table for decisions.

## Possible extensions

- Add price and margin data (real or simulated, clearly labelled) to move from lines to revenue and profit.
- Track the same customers across orders to separate loyalty effects from customer mix.
- Design an A/B test for the bundle and reorder-shortcut recommendations, with the metric (incremental baskets) and sample size.
- Extend affinity beyond the top 120 products.

## Skills demonstrated

DuckDB SQL · multi-table joins on 32M rows · window functions · market-basket affinity (support / lift) · Pareto/ABC analysis · lifecycle segmentation · Power BI dashboard design · explicit trade-off framing and limitations
