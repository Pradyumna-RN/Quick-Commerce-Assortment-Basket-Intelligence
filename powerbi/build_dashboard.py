"""
Rebuild the Quick-Commerce-Assortment PBIP report so it mirrors dashboard/index.html
(and dashboard/data.js), in a modern 'popping' design, across two pages.

Page 1 (Overview): KPIs, Pareto + concentration, department penetration-vs-loyalty
scatter, with the JS insights.  Page 2 (Actions): basket distribution + lifecycle
combo, affinity lift chart + pair table, keep/delist tables, day x hour heatmap
matrix, and the method/caveat footer.

Run:  python powerbi/build_dashboard.py
Then open Quick-Commerce-Assortment.pbip in Power BI Desktop and Refresh once
(the model ships without a data cache).  Idempotent: safe to re-run.
"""
import csv
import json
import re
import shutil
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PBI = ROOT / "powerbi" / "Quick-Commerce-Assortment"
DATA = PBI / "data"
SM_TABLES = PBI / "Quick-Commerce-Assortment.SemanticModel" / "definition" / "tables"
REPORT = PBI / "Quick-Commerce-Assortment.Report"
PAGES = REPORT / "definition" / "pages"

VC_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.10.0/schema.json"

# --- design tokens (lifted from dashboard/index.html, popped) ---
INK = "#12211A"
MUTED = "#5B6B62"
EMERALD = "#0E9F6E"
EMERALD_DEEP = "#0B3D2E"
TEAL = "#0FA3A3"
ORANGE = "#FF6B35"
ORANGE_DEEP = "#EA580C"
GREEN_TINT = "#E7F4EE"
ORANGE_TINT = "#FDEEE3"
WHITE = "#FFFFFF"
MINT_TEXT = "#BFE8D6"
MINT_BRIGHT = "#7BE3B0"


# --------------------------------------------------------------------------
# PBIR helpers (schemas copied from the shapes already in this report)
# --------------------------------------------------------------------------
def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def lit_str(s):
    return lit(f"'{s}'")


def lit_bool(b):
    return lit("true" if b else "false")


def lit_d(n):
    return lit(f"{n}D")


def solid(hex_color):
    return {"solid": {"color": lit_str(hex_color)}}


def col(entity, prop, native=None, active=False):
    p = {
        "field": {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}},
        "queryRef": f"{entity}.{prop}",
        "nativeQueryRef": native or prop,
    }
    if active:
        p["active"] = True
    return p


def meas(entity, prop, native=None, display=None):
    p = {
        "field": {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}},
        "queryRef": f"{entity}.{prop}",
        "nativeQueryRef": native or prop,
    }
    if display:
        p["displayName"] = display
    return p


def sort_def(projection_field, direction="Ascending"):
    return {"sort": [{"field": projection_field, "direction": direction}], "isDefaultSort": True}


def field_of(p):
    return p["field"]


def title_props(text, size=12, color=INK):
    return {
        "show": lit_bool(True),
        "text": lit_str(text),
        "fontSize": lit_d(size),
        "bold": lit_bool(True),
        "fontColor": solid(color),
    }


def bg_props(hex_color):
    # visualContainerObjects/background properties in PBIR 2.10 are
    # 'color' + 'transparency' (Desktop rejects 'fill'/'fillTransparency').
    return {"color": solid(hex_color), "transparency": lit_d(0)}


def axis_props(size=9):
    return {"labelFontSize": lit_d(size), "labelFontColor": solid(MUTED)}


def chart_objects(fill=None, labels=None, label_size=9, axis_size=9, legend=False, extra=None):
    objs = {}
    if fill:
        objs["dataPoint"] = [{"properties": {"fill": solid(fill)}}]
    if labels is not None:
        objs["labels"] = [{"properties": {
            "show": lit_bool(labels), "fontSize": lit_d(label_size), "color": solid(MUTED)}}]
    objs["categoryAxis"] = [{"properties": axis_props(axis_size)}]
    objs["valueAxis"] = [{"properties": axis_props(axis_size)}]
    if legend:
        objs["legend"] = [{"properties": {
            "show": lit_bool(True), "position": lit_str("Bottom"), "fontSize": lit_d(9)}}]
    if extra:
        objs.update(extra)
    return objs


def vc(name, x, y, w, h, vtype, query_state=None, sort=None, objects=None,
       title=None, title_size=12, bg=None, extra_vco=None):
    visual = {"visualType": vtype}
    if query_state is not None:
        visual["query"] = {"queryState": query_state}
        if sort is not None:
            visual["query"]["sortDefinition"] = sort
    if objects is not None:
        visual["objects"] = objects
    vco = {"title": [{"properties": title_props(title, title_size) if title
                      else {"show": lit_bool(False)}}]}
    if bg:
        vco["background"] = [{"properties": bg_props(bg)}]
    if extra_vco:
        vco.update(extra_vco)
    visual["visualContainerObjects"] = vco
    visual["drillFilterOtherVisuals"] = True
    return {
        "$schema": VC_SCHEMA,
        "name": name,
        "position": {"x": x, "y": y, "z": 0, "height": h, "width": w, "tabOrder": 0},
        "visual": visual,
    }


def run(text, size="10pt", bold=False, color=None):
    style = {"fontSize": size}
    if bold:
        style["fontWeight"] = "bold"
    if color:
        style["color"] = color
    return {"value": text, "textStyle": style}


def textbox(name, x, y, w, h, paragraphs, bg=None):
    """paragraphs: list of lists of runs."""
    objs = {"general": [{"properties": {"paragraphs": [{"textRuns": list(runs)} for runs in paragraphs]}}]}
    return vc(name, x, y, w, h, "textbox", objects=objs, bg=bg)


def insight(name, x, y, w, h, lead, rest, tint=None):
    # NOTE: Desktop does not render visualContainerObjects/background on
    # textbox visuals (verified live), so insights are plain text with a
    # bold lead-in instead of a tinted strip.
    return textbox(name, x, y, w, h,
                   [[run(lead, bold=True, color=INK), run(rest, color="#24352C")]])


def header_band(page_tag, sub):
    # Light header (no textbox background - see insight()); dark text reads
    # reliably on the mint page the custom theme provides.
    return textbox(
        "hdr", 16, 10, 1248, 54,
        [
            [run("QUICK-COMMERCE ASSORTMENT   ", size="9pt", bold=True, color="#0B7A55"),
             run(page_tag, size="9pt", color=MUTED)],
            [run(sub, size="17pt", bold=True, color=INK)],
        ],
    )


def card(name, x, measure, title, color, fmt_size=18):
    proj = meas("KPIs", measure)
    objs = {
        "labels": [{"properties": {"color": solid(color), "fontSize": lit_d(fmt_size)}}],
        "categoryLabels": [{"properties": {"show": lit_bool(False)}}],
    }
    return vc(name, x, 72, 240, 86, "card",
              query_state={"Values": {"projections": [proj]}},
              sort={"isDefaultSort": True}, objects=objs, title=title, title_size=11, bg=WHITE)


# --------------------------------------------------------------------------
# 1) Enrich powerbi data CSVs from the processed exports (JS parity)
# --------------------------------------------------------------------------
def enrich_csvs():
    # Affinity: top 10 pairs with department / baskets / support (JS pair cards)
    src = ROOT / "data" / "processed" / "affinity.csv"
    rows = list(csv.DictReader(src.open(newline="", encoding="utf-8")))[:10]
    out = DATA / "Affinity.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Rank", "ProductA", "ProductB", "Department", "PairOrders",
                    "SupportPct", "Lift", "PairShort"])
        for i, r in enumerate(rows, 1):
            a, b = r["product_a"], r["product_b"]
            short = " ".join(a.split()[:2]) + " + " + " ".join(b.split()[:2])
            w.writerow([i, a, b, r["department"], r["pair_orders"], r["support_pct"], r["lift"], short])

    # Departments: add LoyaltyBand at the JS colour threshold (reorder >= 50%)
    dep = DATA / "Departments.csv"
    rows = list(csv.DictReader(dep.open(newline="", encoding="utf-8")))
    fields = list(rows[0].keys())
    if "LoyaltyBand" not in fields:
        fields.append("LoyaltyBand")
    with dep.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            r["LoyaltyBand"] = ("Anchor · reorder ≥ 50%" if float(r["ReorderPct"]) >= 50
                                else "Traffic · reorder < 50%")
            w.writerow(r)

    # Hours: add Mon=1..Sun=7 order so the matrix reads Monday-first (JS order)
    day_order = {d: i + 1 for i, d in enumerate(
        ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])}
    hrs = DATA / "Hours.csv"
    rows = list(csv.DictReader(hrs.open(newline="", encoding="utf-8")))
    fields = list(rows[0].keys())
    if "DayOrder" not in fields:
        fields.append("DayOrder")
    if "Slot" not in fields:
        fields.append("Slot")
    if "SlotOrder" not in fields:
        fields.append("SlotOrder")
    with hrs.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            r["DayOrder"] = day_order[r["Day"]]
            r["Slot"] = f"{r['Day'][:3]} {int(r['Hour']):02d}:00"
            r["SlotOrder"] = (int(r["DayOrder"]) - 1) * 24 + int(r["Hour"])
            w.writerow(r)


# --------------------------------------------------------------------------
# 2) Patch semantic-model TMDLs for the enriched columns / measures
# --------------------------------------------------------------------------
def patch_tmdl(fname, fn):
    p = SM_TABLES / fname
    txt = p.read_text(encoding="utf-8")
    new = fn(txt)
    if new != txt:
        p.write_text(new, encoding="utf-8")
        print(f"patched {fname}")
    return new


def add_column(txt, table, colname, block):
    if f"column {colname}" in txt:
        return txt
    anchor = f"\n\tpartition {table} = m"
    assert anchor in txt, f"{table}: partition anchor missing"
    return txt.replace(anchor, f"\n{block}{anchor}", 1)


def col_block(name, datatype, fmt=None, summarize="none", source=None, sort_by=None):
    lines = [f"\tcolumn {name}", f"\t\tdataType: {datatype}", f"\t\tlineageTag: {uuid.uuid4()}"]
    if fmt:
        lines.append(f"\t\tformatString: {fmt}")
    lines.append(f"\t\tsummarizeBy: {summarize}")
    if sort_by:
        lines.append(f"\t\tsortByColumn: {sort_by}")
    lines.append(f"\t\tsourceColumn: {source or name}")
    lines.append("")
    return "\n".join(lines) + "\n"


def patch_tmdls():
    def kpis(txt):
        if "Total Order Lines" not in txt:
            anchor = "\tmeasure 'Avg Basket'"
            assert anchor in txt
            block = (f"\tmeasure 'Total Order Lines' = MAX(KPIs[OrderLines]) / 1000000\n"
                     f"\t\tformatString: 0.0\"M\"\n"
                     f"\t\tlineageTag: {uuid.uuid4()}\n\n")
            txt = txt.replace(anchor, block + anchor, 1)
        # compact KPI display: 3.2M / 32.4M instead of full integers
        txt = txt.replace("measure 'Total Orders' = MAX(KPIs[Orders])\n\t\tformatString: #,0",
                          "measure 'Total Orders' = MAX(KPIs[Orders]) / 1000000\n\t\tformatString: 0.0\"M\"", 1)
        # already-patched files: fix the earlier 0.0,,"M" form (renders literally)
        txt = txt.replace("measure 'Total Orders' = MAX(KPIs[Orders])\n\t\tformatString: 0.0,,\"M\"",
                          "measure 'Total Orders' = MAX(KPIs[Orders]) / 1000000\n\t\tformatString: 0.0\"M\"", 1)
        txt = txt.replace("measure 'Total Order Lines' = MAX(KPIs[OrderLines])\n\t\tformatString: 0.0,,\"M\"",
                          "measure 'Total Order Lines' = MAX(KPIs[OrderLines]) / 1000000\n\t\tformatString: 0.0\"M\"", 1)
        return txt

    def affinity(txt):
        if "Lift Value" not in txt:
            anchor = "\tcolumn Rank"
            assert anchor in txt
            block = (f"\tmeasure 'Lift Value' = MAX(Affinity[Lift])\n"
                     f"\t\tformatString: 0.00\n"
                     f"\t\tlineageTag: {uuid.uuid4()}\n\n")
            txt = txt.replace(anchor, block + anchor, 1)
        txt = add_column(txt, "Affinity", "Department",
                         col_block("Department", "string"))
        txt = add_column(txt, "Affinity", "PairOrders",
                         col_block("PairOrders", "int64", fmt="#,0"))
        txt = add_column(txt, "Affinity", "SupportPct",
                         col_block("SupportPct", "double", fmt="0.000"))
        txt = add_column(txt, "Affinity", "PairShort",
                         col_block("PairShort", "string"))
        if '"Department", type text' not in txt:
            txt = txt.replace('{"Lift", type number}}',
                              '{"Lift", type number}, {"Department", type text}, '
                              '{"PairOrders", Int64.Type}, {"SupportPct", type number}, '
                              '{"PairShort", type text}}', 1)
        return txt

    def departments(txt):
        txt = txt.replace("measure 'Dept Orders' = SUM(Departments[Orders])\n\t\tformatString: 0.00,,\"M\"",
                          "measure 'Dept Orders' = SUM(Departments[Orders]) / 1000000\n\t\tformatString: 0.0\"M\"", 1)
        txt = add_column(txt, "Departments", "LoyaltyBand",
                         col_block("LoyaltyBand", "string"))
        if '"LoyaltyBand", type text' not in txt:
            txt = txt.replace('{"ItemsPerBasket", type number}}',
                              '{"ItemsPerBasket", type number}, {"LoyaltyBand", type text}}', 1)
        return txt

    def hours(txt):
        if "Orders Sum" not in txt:
            anchor = "\tcolumn Day"
            assert anchor in txt
            block = (f"\tmeasure 'Orders Sum' = SUM(Hours[Orders])\n"
                     f"\t\tformatString: #,0\n"
                     f"\t\tlineageTag: {uuid.uuid4()}\n\n")
            txt = txt.replace(anchor, block + anchor, 1)
        txt = add_column(txt, "Hours", "Slot",
                         col_block("Slot", "string"))
        txt = add_column(txt, "Hours", "SlotOrder",
                         col_block("SlotOrder", "int64", fmt="#,0"))
        if '"SlotOrder", Int64.Type' not in txt:
            txt = txt.replace('{"Slot", type text}}',
                              '{"Slot", type text}, {"SlotOrder", Int64.Type}}', 1)
        if '"Slot", type text' not in txt:
            txt = txt.replace('{"DayOrder", Int64.Type}}',
                              '{"DayOrder", Int64.Type}, {"Slot", type text}}', 1)
        if "sortByColumn: DayOrder" not in txt:
            txt, n = re.subn(r"(column Day\n(?:\t\t.*\n)*?\t\tsummarizeBy: none\n)",
                             r"\1\t\tsortByColumn: DayOrder\n", txt, count=1)
            assert n == 1, "Hours Day sortByColumn insert failed"
        txt = add_column(txt, "Hours", "DayOrder",
                         col_block("DayOrder", "int64", fmt="#,0"))
        if '"DayOrder", Int64.Type' not in txt:
            txt = txt.replace('{"Orders", Int64.Type}}',
                              '{"Orders", Int64.Type}, {"DayOrder", Int64.Type}}', 1)
        return txt

    def reorder_fmt(txt):  # KeepList / ListCandidates: 86.02 not 86.0
        return re.sub(r"(column ReorderPct\n(?:\t\t.*\n)*?\t\tformatString: )0\.0\n",
                      r"\g<1>0.00\n", txt, count=1)

    patch_tmdl("KPIs.tmdl", kpis)
    patch_tmdl("Affinity.tmdl", affinity)
    patch_tmdl("Departments.tmdl", departments)
    patch_tmdl("Hours.tmdl", hours)
    patch_tmdl("KeepList.tmdl", reorder_fmt)
    patch_tmdl("ListCandidates.tmdl", reorder_fmt)


# --------------------------------------------------------------------------
# 3) Custom popping theme (derived from the bundled Fluent2 theme)
# --------------------------------------------------------------------------
def build_theme():
    # Template lives outside the deep Report tree on purpose: this path is
    # ~243 chars deep, so a long-named theme file there breaks Desktop's
    # reader (MAX_PATH). Keep only the short QCpop.json in BaseThemes.
    src = ROOT / "powerbi" / "_theme_template_Fluent2.json"
    t = json.loads(src.read_text(encoding="utf-8"))
    t["name"] = "QCpop"
    t["dataColors"] = [
        "#0E9F6E", "#FF6B35", "#0FA3A3", "#F59E0B", "#6366F1", "#EC4899",
        "#84CC16", "#06B6D4", "#F97316", "#10B981", "#EAB308", "#8B5CF6",
        "#14B8A6", "#FB7185", "#22C55E", "#F43F5E",
    ]
    t["foreground"] = INK
    t["foregroundNeutralSecondary"] = MUTED
    t["foregroundNeutralLight"] = "#87968C"
    t["background"] = "#F2F7F3"
    t["backgroundLight"] = "#E7F4EE"
    t["backgroundNeutral"] = "#D9E7DD"
    t["backgroundDark"] = "#E7F4EE"
    t["tableAccent"] = EMERALD
    t["shapeStroke"] = "#D9E7DD"
    t["good"] = "#7BC8A4"
    t["bad"] = "#F3A6A6"
    t["maximum"] = EMERALD
    t["center"] = "#DFF3E9"
    t["minimum"] = "#FFFFFF"
    t["hyperlink"] = EMERALD_DEEP
    t["textClasses"] = {
        "callout": {"fontSize": 21, "fontFace": "Segoe UI Semibold", "color": INK},
        "title": {"fontSize": 12, "fontFace": "Segoe UI Semibold", "color": INK},
        "header": {"fontSize": 12, "fontFace": "Segoe UI Semibold", "color": INK},
        "label": {"fontSize": 10.5, "fontFace": "Segoe UI", "color": INK},
    }
    star = t["visualStyles"]["*"]["*"]
    for entry in star.get("border", []):
        entry["color"] = {"solid": {"color": "#D9E7DD"}}
        entry["radius"] = 8
    for entry in star.get("dropShadow", []):
        entry.update({"show": True, "angle": 90, "shadowDistance": 2,
                      "shadowBlur": 8, "shadowSpread": 0, "transparency": 88})
    for axis in ("categoryAxis", "valueAxis"):
        for entry in star.get(axis, []):
            entry["gridlineColor"] = {"solid": {"color": "#E3EDE6"}}
            entry["labelColor"] = {"solid": {"color": MUTED}}

    dst = (REPORT / "StaticResources" / "SharedResources" / "BaseThemes"
           / "QCpop.json")
    assert len(str(dst)) < 256, f"theme path too long: {dst}"
    dst.write_text(json.dumps(t, indent=2), encoding="utf-8")

    rj = REPORT / "definition" / "report.json"
    rep = json.loads(rj.read_text(encoding="utf-8"))
    rep["themeCollection"]["baseTheme"]["name"] = "QCpop"
    items = rep["resourcePackages"][0]["items"]
    # drop any stale entry from earlier runs (renamed theme)
    items[:] = [i for i in items if i.get("name") not in ("QuickCommercePop", "Fluent2-CY26SU10")]
    if not any(i.get("name") == "QCpop" for i in items):
        items.append({"name": "QCpop",
                      "path": "BaseThemes/QCpop.json", "type": "BaseTheme"})
    rj.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print("theme QCpop written + registered")


# --------------------------------------------------------------------------
# 4) Pages
# --------------------------------------------------------------------------
def page_overview():
    V = []
    V.append(header_band(
        "INSTACART · PRIOR SPLIT · 49,677 PRODUCTS",
        "What to stock, what to delist — and what to bundle"))
    # KPI cards (JS order: Orders, Order lines, Avg basket, Reorder share, SKUs for 80%)
    V.append(card("kpi1", 16, "Total Orders", "ORDERS · 206K CUSTOMERS", INK))
    V.append(card("kpi2", 268, "Total Order Lines", "ORDER LINES · ALL BASKETS", EMERALD))
    V.append(card("kpi3", 520, "Avg Basket", "AVG BASKET · ITEMS / ORDER", "#0B7A55"))
    V.append(card("kpi4", 772, "Reorder Share", "REORDER SHARE · OF LINES", TEAL))
    V.append(card("kpi5", 1024, "Products for 80%", "SKUS FOR 80% · 9.1%", ORANGE_DEEP))

    # Pareto curve
    cat = col("ParetoCurve", "PctProducts", active=True)
    V.append(vc("pareto", 16, 168, 712, 220, "lineChart",
                query_state={"Category": {"projections": [cat]},
                             "Y": {"projections": [meas("ParetoCurve", "Demand Share")]}},
                sort=sort_def(field_of(cat), "Ascending"),
                objects=chart_objects(fill=EMERALD, labels=False),
                title="The Pareto curve — share of products (best first) → share of demand", bg=WHITE))
    # Concentration (horizontal bar, as in JS)
    cat2 = col("Concentration", "Segment", active=True)
    y2 = meas("Concentration", "Product Count", native="Products")
    V.append(vc("conc", 740, 168, 524, 220, "barChart",
                query_state={"Category": {"projections": [cat2]}, "Y": {"projections": [y2]}},
                sort=sort_def(field_of(y2), "Descending"),
                objects=chart_objects(fill=EMERALD, labels=True, label_size=10),
                title="Assortment concentration — SKUs to reach 80% of demand", bg=WHITE))
    V.append(insight("insD", 16, 396, 1248, 38,
                     "4,538 of 49,677 products (9.1%) generate 80% of demand. ",
                     "The other 45,139 SKUs share the last fifth — that is where range rationalisation "
                     "pays, but delist in waves: some tail SKUs are a niche customer’s only option."))
    # Department penetration vs loyalty scatter (JS colours: anchor vs traffic)
    V.append(vc("dept", 16, 442, 876, 232, "scatterChart",
                query_state={
                    "Category": {"projections": [col("Departments", "Department", active=True)]},
                    "X": {"projections": [meas("Departments", "Penetration")]},
                    "Y": {"projections": [meas("Departments", "Repeat Rate", native="Repeat Rate")]},
                    "Size": {"projections": [meas("Departments", "Dept Orders")]},
                    "Legend": {"projections": [col("Departments", "LoyaltyBand")]},
                },
                objects=chart_objects(labels=True, label_size=9, legend=True),
                title="Penetration vs loyalty by department — bubble = orders in department", bg=WHITE))
    V.append(textbox("dside", 904, 442, 360, 232, [
        [run("HOW TO READ IT", size="10pt", bold=True, color=EMERALD)],
        [run("Top-right = anchor — protect availability at all costs.", size="10pt", color=INK)],
        [run("Produce", size="10pt", bold=True, color=INK),
         run("  74.9% of baskets · 65.0% reorder", size="10pt", color=INK)],
        [run("Dairy eggs", size="10pt", bold=True, color=INK),
         run("  67.7% · 67.0% — highest loyalty", size="10pt", color=INK)],
        [run("Traffic, little loyalty: ", size="10pt", bold=True, color=ORANGE_DEEP),
         run("pantry hits 34.8% of baskets but reorders at only 34.7% — judge it on basket attachment.", size="10pt", color=INK)],
        [run("Bubble size = orders touching the department. Hover for exact values.", size="9pt", color=MUTED)],
    ]))
    V.append(insight("insDt", 16, 682, 1248, 38,
                     "Anchors carry the store; traffic departments ride along. ",
                     "Departments in the top-right are worth protecting from stockouts. High-penetration, "
                     "low-reorder departments earn their keep through the rest of the basket — not their own repeat rate."))
    V.append(textbox("nav", 16, 728, 1248, 28, [
        [run("Page 2 →  baskets & lifecycle · bundle pairs · keep vs delist · when demand lands",
             size="10pt", bold=True, color=EMERALD_DEEP)],
    ]))
    return V


def page_actions():
    V = []
    V.append(header_band(
        "BASKETS · BUNDLES · LISTINGS · TIMING",
        "Baskets, bundles, listings & timing — what to do Monday morning"))

    # Basket distribution
    cat = col("Basket", "BasketSize", active=True)
    V.append(vc("basket", 16, 72, 620, 170, "clusteredBarChart",
                query_state={"Category": {"projections": [cat]},
                             "Y": {"projections": [meas("Basket", "Share of Orders", native="% of orders")]}},
                sort=sort_def(field_of(cat), "Ascending"),
                objects=chart_objects(fill=TEAL, labels=False, axis_size=8),
                title="Items per basket — % of orders (40+ grouped) · 31% of orders have ≤5 items", bg=WHITE))
    # Lifecycle combo: bars = avg basket, line = repeat share (JS chartLife)
    catl = col("Lifecycle", "Tenure", active=True)
    V.append(vc("lifeC", 648, 72, 616, 170, "lineClusteredColumnComboChart",
                query_state={
                    "Category": {"projections": [catl]},
                    "Y": {"projections": [meas("Lifecycle", "Basket by Tenure", native="Avg basket", display="Avg basket (items)")]},
                    "Y2": {"projections": [meas("Lifecycle", "Repeat Share", native="Repeat share", display="Repeat share")]},
                },
                sort=sort_def(field_of(catl), "Ascending"),
                objects=chart_objects(fill=EMERALD, labels=False, legend=True),
                title="By tenure: basket flat vs repeat share steep — bars items/order · line % reordered", bg=WHITE))
    V.append(insight("bnote", 16, 250, 1248, 34,
                     "Basket size is flat: 10.08 items on order 1 → 10.15 by order 21+. ",
                     "Repeat share climbs 0% → 79.2% (already 34.7% at orders 2–3). Loyal customers buy the "
                     "same items again — habit plays (reorder shortcuts, reminders) are a hypothesis to test (part of the repeat-share rise is mechanical), not bigger baskets."))

    # Affinity: lift bar chart + pair table (JS pair cards)
    catp = col("Affinity", "PairShort", active=True)
    lift_meas = meas("Affinity", "Lift Value", native="Lift", display="Lift")
    V.append(vc("affBar", 16, 292, 612, 205, "barChart",
                query_state={"Category": {"projections": [catp]},
                             "Y": {"projections": [lift_meas]}},
                sort=sort_def(field_of(lift_meas), "Descending"),
                objects=chart_objects(fill=EMERALD, labels=True, label_size=9, axis_size=8),
                title="Strongest bundle candidates — lift vs chance (top 10)", bg=WHITE))
    V.append(vc("affTab", 640, 292, 624, 205, "tableEx",
                query_state={"Values": {"projections": [
                    col("Affinity", "ProductA", native="Product A"),
                    col("Affinity", "ProductB", native="Product B"),
                    col("Affinity", "Department", native="Dept"),
                    col("Affinity", "PairOrders", native="Baskets together"),
                    col("Affinity", "Lift", native="Lift ×"),
                ]}},
                sort=sort_def(field_of(lift_meas), "Descending"),
                objects={"grid": [{"properties": {"gridVertical": lit_bool(False), "rowPadding": lit_d(2)}}],
                         "values": [{"properties": {"fontSize": lit_d(9)}}]},
                title="Bundle pairs — lift = together vs chance (1.0× = independent)", bg=WHITE))
    V.append(insight("anote", 16, 505, 1248, 32,
                     "Berries at 23.1× lift; sparkling water clusters at 18.0×, 13.3×, 12.1×. ",
                     "These are complete use-cases, not random pairs — bundle them to grow baskets without "
                     "discounting is untested (lift is correlation among the top 120 products only, not causation) — measure incremental baskets."))

    # Keep vs delist tables (JS: product, department, reorder %, lines)
    def product_table(name, x, entity, title, direction):
        reorder = col(entity, "ReorderPct", native="Reorder %")
        return vc(name, x, 545, 618, 165, "tableEx",
                  query_state={"Values": {"projections": [
                      col(entity, "ProductName", native="Product"),
                      col(entity, "Department", native="Dept"),
                      reorder,
                      col(entity, "Lines", native="Lines"),
                  ]}},
                  sort=sort_def(field_of(reorder), direction),
                  objects={"grid": [{"properties": {"gridVertical": lit_bool(False), "rowPadding": lit_d(2)}}],
                           "values": [{"properties": {"fontSize": lit_d(9)}}]},
                  title=title, bg=WHITE)

    V.append(product_table("keep", 16, "KeepList",
                           "Sticky products — keep / protect", "Descending"))
    V.append(product_table("list", 646, "ListCandidates",
                           "Disappointing listings — review / delist", "Ascending"))
    V.append(insight("lnote", 16, 718, 1248, 32,
                     "Audit before delisting: ",
                     "aluminum foil was bought 10,774 times yet reorders only 21.7% — long purchase cycle, pack size or quality, this data cannot separate them — (light brown sugar 27.6%, "
                     "tomato ketchup 32.1%) — a pack-size / quality problem first, a delist second. "
                     "At the top end, banana (84.4% · 472K lines) and organic milks (85–86%) must never stock out.",
                     tint=ORANGE_TINT))

    # Day x hour grid (JS heatmap): pivotTable with a MEASURE in Values.
    # Column-in-Values flattened this matrix in Desktop (verified live);
    # the same column-vs-measure issue emptied the lift chart before its fix.
    # No visual sortDefinition: row order comes from the model's
    # Day sortByColumn: DayOrder (Mon first). Fallback if this still
    # flattens: ranked bars over Slot (verified rendering, peak first).
    V.append(vc("heat", 16, 758, 1248, 140, "pivotTable",
                query_state={
                    "Rows": {"projections": [col("Hours", "Day", active=True)]},
                    "Columns": {"projections": [col("Hours", "Hour", native="Hour")]},
                    "Values": {"projections": [meas("Hours", "Orders Sum", native="Orders")]},
                },
                # NOTE: cell conditional formatting still TODO - Desktop rejects
                # it in visualContainerObjects and silently ignores it under
                # objects (both verified live). Apply via GUI once, save, then
                # copy Desktop's exact schema back in here.
                objects={"grid": [{"properties": {"gridVertical": lit_bool(False),
                                                   "gridHorizontal": lit_bool(False)}}]},
                title="Orders by day × hour — baskets per slot · peak Sun 10:00 (52,999)",
                bg=WHITE))
    V.append(insight("onote", 16, 906, 1248, 32,
                     "Staff to the weekend curve: ",
                     "Sunday 10:00 peaks at 52,999 orders (assuming dow 0 = Saturday; verify before rostering to it) and 10:00 is the busiest hour overall (271,885/week). "
                     "Sat–Sun carry ~557K orders each — shift picker capacity to 08:00–16:00 weekends, not flat rosters."))
    V.append(textbox("foot", 16, 944, 1248, 24, [
        [run("Method & caveats:  ", size="9pt", bold=True, color=INK),
         run("DuckDB · 32.4M-row order_lines · penetration = % baskets containing dept · reorder = % lines re-bought · "
             "affinity = top-120 products in 1,000+ baskets. US Instacart data, no prices/margins — weight by margin before delisting.",
             size="9pt", color=MUTED)],
    ]))
    return V


def write_page(folder, display_name, width, height, visuals):
    pdir = PAGES / folder
    vdir = pdir / "visuals"
    if vdir.exists():
        shutil.rmtree(vdir)
    vdir.mkdir(parents=True)
    for v in visuals:
        # Windows MAX_PATH: Power BI's reader fails at >=260 chars, and this
        # scratch path is already ~232 chars deep - keep visual names short.
        assert len(str(vdir / v["name"] / "visual.json")) < 256, \
            f"visual path too long: {vdir / v['name'] / 'visual.json'}"
        d = vdir / v["name"]
        d.mkdir()
        (d / "visual.json").write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding="utf-8")
    page = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json",
        "name": folder,
        "displayName": display_name,
        "displayOption": "FitToPage",
        "height": height,
        "width": width,
    }
    (pdir / "page.json").write_text(json.dumps(page, indent=2), encoding="utf-8")
    print(f"page {folder}: {len(visuals)} visuals, {width}x{height}")


def main():
    enrich_csvs()
    print("CSVs enriched: Affinity (+Dept/PairOrders/Support/PairShort), "
          "Departments (+LoyaltyBand), Hours (+DayOrder)")
    patch_tmdls()
    build_theme()
    write_page("Overview", "1 · Demand & loyalty", 1280, 768, page_overview())
    write_page("Actions", "2 · Bundles, listings & timing", 1280, 970, page_actions())
    pages_json = PAGES / "pages.json"
    pj = json.loads(pages_json.read_text(encoding="utf-8"))
    pj["activePageName"] = "Overview"
    pages_json.write_text(json.dumps(pj, indent=2), encoding="utf-8")
    print("done — open the .pbip in Power BI Desktop and press Refresh once.")


if __name__ == "__main__":
    main()
