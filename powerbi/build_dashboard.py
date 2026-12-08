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


def chart_objects(fill=None, labels=None, label_size=9, axis_size=9, legend=False, extra=None,
                  cat_title=None, val_title=None, label_type=None):
    objs = {}
    if fill:
        objs["dataPoint"] = [{"properties": {"fill": solid(fill)}}]
    if labels is not None:
        lab = {"show": lit_bool(labels), "fontSize": lit_d(label_size), "color": solid(MUTED)}
        if label_type:
            lab["labelType"] = lit_str(label_type)
        objs["labels"] = [{"properties": lab}]
    cat_axis = axis_props(axis_size)
    val_axis = axis_props(axis_size)
    if cat_title:
        cat_axis["showAxisTitle"] = lit_bool(True)
        cat_axis["axisTitleText"] = lit_str(cat_title)
    if val_title:
        val_axis["showAxisTitle"] = lit_bool(True)
        val_axis["axisTitleText"] = lit_str(val_title)
    objs["categoryAxis"] = [{"properties": cat_axis}]
    objs["valueAxis"] = [{"properties": val_axis}]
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
    # Subtitles are turned off at theme level (visualStyles subTitle show
    # false) - a per-visual vco.subtitle key is rejected in this schema.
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
    rows = list(csv.DictReader(src.open(newline="", encoding="utf-8")))[:8]
    out = DATA / "Affinity.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Rank", "Product A", "Product B", "Department", "Baskets together",
                    "SupportPct", "Lift", "PairShort", "PairName"])
        for i, r in enumerate(rows, 1):
            a, b = r["product_a"], r["product_b"]
            short = " ".join(a.split()[:2]) + " + " + " ".join(b.split()[:2])
            w.writerow([i, a, b, r["department"], r["pair_orders"], r["support_pct"], r["lift"], short,
                        a + " + " + b])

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

    # Hours: numeric day labels (Day 0..6) - weekday names would assert the
    # undocumented dow encoding. DayOrder = DayNum + 1 (matrix row order).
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
            r["Day"] = f"Day {int(r['DayNum'])}"
            r["DayOrder"] = int(r["DayNum"]) + 1
            r["Slot"] = f"Day{int(r['DayNum'])} {int(r['Hour']):02d}:00"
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
        # PairName is a sourced column (CSV), not a DAX calculated column:
        # Desktop rejects the TMDL 'expression' property in this build.
        txt = add_column(txt, "Affinity", "PairName",
                         col_block("PairName", "string"))
        if '"PairName", type text' not in txt:
            txt = txt.replace('{"PairShort", type text}}',
                              '{"PairShort", type text}, {"PairName", type text}}', 1)
        txt = txt.replace("measure 'Lift Value' = MAX(Affinity[Lift])\n\t\tformatString: 0.00",
                          "measure 'Lift Value' = MAX(Affinity[Lift])\n\t\tformatString: 0.0")
        txt = add_column(txt, "Affinity", "Department",
                         col_block("Department", "string"))
        # Renamed to 'Baskets together' by affinity_rename; don't re-add it.
        if "Baskets together" not in txt:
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

    def pareto_fix(txt):
        # SUM over cumulative rows spikes >100% where rounded x values repeat.
        txt = txt.replace("measure 'SKU Share' = SUM(ParetoCurve[PctProducts]) / 100",
                          "measure 'SKU Share' = MAX(ParetoCurve[PctProducts]) / 100")
        txt = txt.replace("measure 'Demand Share' = SUM(ParetoCurve[PctVolume]) / 100",
                          "measure 'Demand Share' = MAX(ParetoCurve[PctVolume]) / 100")
        return txt

    def rename_cols(txt, mapping):
        for old, new in mapping:
            txt = txt.replace(f"column {old}\n", f"column '{new}'\n")
            txt = txt.replace(f"sourceColumn: {old}", f"sourceColumn: '{new}'")
            txt = txt.replace(f'{{"{old}",', f'{{"{new}",')
        return txt

    def affinity_rename(txt):
        return rename_cols(txt, [("ProductA", "Product A"), ("ProductB", "Product B"),
                                 ("PairOrders", "Baskets together")])

    def products_rename(txt):
        return rename_cols(txt, [("ProductName", "Product"), ("ReorderPct", "Reorder %"),
                                 ("Lines", "Order lines")])

    patch_tmdl("Affinity.tmdl", affinity_rename)
    patch_tmdl("KeepList.tmdl", products_rename)
    patch_tmdl("ListCandidates.tmdl", products_rename)
    patch_tmdl("ParetoCurve.tmdl", pareto_fix)

    def field_renames(txt):
        # Axis titles in Desktop come from field names (axisTitleText is
        # ignored), so name fields as their axis titles. A measure and a
        # column in the same table cannot share a name, so the cumulative
        # volume column is 'Cumulative demand %' (not displayed) and the
        # unused SKU Share measure is dropped.
        for old, new in [("PctProducts", "% of products"),
                         ("PctVolume", "Cumulative demand %"),
                         ("BasketSize", "Items in basket")]:
            txt = txt.replace(f"column {old}\n", f"column '{new}'\n")
            txt = txt.replace(f"sourceColumn: {old}", f"sourceColumn: '{new}'")
            txt = txt.replace(f'sourceColumn: \'{old}\'', f"sourceColumn: '{new}'")
            txt = txt.replace(f'{{"{old}",', f'{{"{new}",')
        # Column may already carry the intermediate name from an earlier run.
        txt = txt.replace("column '% of order lines'\n", "column 'Cumulative demand %'\n")
        txt = txt.replace("sourceColumn: '% of order lines'", "sourceColumn: 'Cumulative demand %'")
        txt = txt.replace('{"% of order lines",', '{"Cumulative demand %",')
        txt = txt.replace("ParetoCurve[PctVolume]", "ParetoCurve[Cumulative demand %]")
        txt = txt.replace("ParetoCurve['Cumulative demand %']", "ParetoCurve[Cumulative demand %]")
        txt = txt.replace("measure 'Demand Share' =", "measure '% of order lines' =")
        txt = re.sub(r"\tmeasure '(?:SKU Share|% of products)' = MAX\(ParetoCurve\[PctProducts\]\) / 100\n(?:\t\t[^\n]*\n){2}\n?",
                     "", txt)
        return txt

    patch_tmdl("ParetoCurve.tmdl", field_renames)
    patch_tmdl("Basket.tmdl", field_renames)
    patch_tmdl("KPIs.tmdl", kpis)
    patch_tmdl("Affinity.tmdl", affinity)
    patch_tmdl("Departments.tmdl", departments)
    def hours_shade(txt):
        if "Orders Shade" not in txt:
            anchor = "\tcolumn Day"
            block = (f"\tmeasure 'Orders Shade' = POWER(SUM(Hours[Orders]) / 52999, 0.55) * 100\n"
                     f"\t\tformatString: 0.0\n"
                     f"\t\tlineageTag: {uuid.uuid4()}\n\n")
            assert anchor in txt
            txt = txt.replace(anchor, block + anchor, 1)
        return txt

    patch_tmdl("Hours.tmdl", hours_shade)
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
    for entry in star.get("subTitle", []):
        entry["show"] = False
    for axis in ("categoryAxis", "valueAxis"):
        for entry in star.get(axis, []):
            entry["gridlineColor"] = {"solid": {"color": "#E3EDE6"}}
            entry["labelColor"] = {"solid": {"color": MUTED}}
            # Axis titles come from field names (e.g. "% of products");
            # the Fluent default hides them.
            entry["showAxisTitle"] = True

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
        "DEMAND",
        "What drives demand?"))
    # KPI cards (JS order: Orders, Order lines, Avg basket, Reorder share, SKUs for 80%)
    V.append(card("kpi1", 16, "Total Orders", "ORDERS · 206K CUSTOMERS", INK))
    V.append(card("kpi2", 268, "Total Order Lines", "ORDER LINES · ALL BASKETS", EMERALD))
    V.append(card("kpi3", 520, "Avg Basket", "AVG BASKET · ITEMS / ORDER", "#0B7A55"))
    V.append(card("kpi4", 772, "Reorder Share", "REORDER SHARE · OF LINES", TEAL))
    V.append(card("kpi5", 1024, "Products for 80%", "SKUS FOR 80% · 9.1%", ORANGE_DEEP))

    # Pareto curve
    cat = col("ParetoCurve", "% of products", active=True)
    V.append(vc("pareto", 16, 170, 616, 340, "lineChart",
                query_state={"Category": {"projections": [cat]},
                             "Y": {"projections": [meas("ParetoCurve", "% of order lines")]}},
                sort=sort_def(field_of(cat), "Ascending"),
                objects=chart_objects(fill=EMERALD, labels=False),
                title="The Pareto curve — share of products (best first) → share of demand", bg=WHITE))
    # Department penetration vs loyalty scatter (JS colours: anchor vs traffic)
    V.append(vc("dept", 644, 170, 620, 340, "scatterChart",
                query_state={
                    "Category": {"projections": [col("Departments", "Department", active=True)]},
                    "X": {"projections": [meas("Departments", "Penetration")]},
                    "Y": {"projections": [meas("Departments", "Repeat Rate", native="Repeat Rate")]},
                    "Size": {"projections": [meas("Departments", "Dept Orders")]},
                },
                objects=chart_objects(labels=True, label_size=9, cat_title="Penetration", label_type="Category"),
                title="Penetration vs loyalty by department — bubble = orders in department", bg=WHITE))
    # Callouts label the three anchor/traffic departments (scatter data
    # labels don't render in this Desktop build). Positions are mapped from
    # the plot area: x 0-80% penetration, y 30-70% reorder.
    for nm, cx, cy, txt in [
        ("co1", 1040, 258, "produce · 74.9% / 65.0%"),
        ("co2", 1000, 224, "dairy eggs · 67.7% / 67.0%"),
        ("co3", 952, 408, "pantry · 34.8% / 34.7%"),
    ]:
        V.append(textbox(nm, cx, cy, 175, 18, [
            [run(txt, size="9pt", bold=True, color=EMERALD_DEEP)],
        ]))
    V.append(textbox("take", 16, 522, 1248, 36, [
        [run("9.1% of products account for 80% of order lines.",
             size="13pt", bold=True, color=EMERALD_DEEP)],
    ]))
    return V


def page_actions():
    V = []
    V.append(header_band(
        "CUSTOMER BEHAVIOUR",
        "How do customers buy?"))

    # Basket distribution (column chart)
    cat = col("Basket", "Items in basket", active=True)
    V.append(vc("basket", 16, 72, 616, 260, "clusteredColumnChart",
                query_state={"Category": {"projections": [cat]},
                             "Y": {"projections": [meas("Basket", "Share of Orders", native="% of orders")]}},
                sort=sort_def(field_of(cat), "Ascending"),
                objects=chart_objects(fill=TEAL, labels=False, axis_size=8),
                title="Items per basket — % of orders (40+ grouped)", bg=WHITE))
    # Lifecycle combo: bars = avg basket, line = repeat share (dual axis)
    catl = col("Lifecycle", "Tenure", active=True)
    V.append(vc("lifeC", 644, 72, 620, 260, "lineClusteredColumnComboChart",
                query_state={
                    "Category": {"projections": [catl]},
                    "Y": {"projections": [meas("Lifecycle", "Basket by Tenure", native="Avg basket", display="Avg basket (items)")]},
                    "Y2": {"projections": [meas("Lifecycle", "Repeat Share", native="Repeat share", display="Repeat share")]},
                },
                sort=sort_def(field_of(catl), "Ascending"),
                objects=chart_objects(fill=EMERALD, labels=False, legend=True, extra={"lineStyles": [{"properties": {"smoothing": lit_bool(False), "strokeWidth": lit_d(3)}}]}),
                title="By tenure — bars: items per order · line: repeat share", bg=WHITE))
    # Bundle table (top 8 pairs from the top-120 affinity analysis)
    lift_meas = meas("Affinity", "Lift Value", native="Lift", display="Lift")
    V.append(vc("affTab", 16, 344, 700, 238, "tableEx",
                query_state={"Values": {"projections": [
                    col("Affinity", "Product A", native="Product A"),
                    col("Affinity", "Product B", native="Product B"),
                    col("Affinity", "Baskets together", native="Baskets together"),
                    col("Affinity", "Lift", native="Lift ×"),
                ]}},
                sort=sort_def(field_of(col("Affinity", "Lift")), "Descending"),
                objects={"grid": [{"properties": {"gridVertical": lit_bool(False), "rowPadding": lit_d(2)}}],
                         "values": [{"properties": {"fontSize": lit_d(10)}}]},
                title="Strongest bundle pairs", bg=WHITE))
    V.append(textbox("lcard", 728, 344, 536, 238, [
        [run("How to read lift", size="12pt", bold=True, color=INK)],
        [run("1.0× = bought together as often as chance would predict", size="10.5pt", color=INK)],
        [run("Above 1.0× = bought together more often than chance", size="10.5pt", color=INK)],
        [run("Example: frozen blueberries and strawberries, 23.1×", size="10.5pt", color=INK)],
        [run("Next step: test the bundle and measure whether sales increase", size="10.5pt", bold=True, color=EMERALD_DEEP)],
    ]))
    V.append(textbox("affNote", 16, 590, 1248, 28, [
        [run("Affinity covers the top 120 products only",
             size="10pt", bold=True, color=EMERALD_DEEP)],
    ]))
    return V


def _heat_objects():
    """Matrix formatting exactly as Desktop writes it (extracted from a
    Desktop-saved file): FillRule gradient on values backColor + fontColor
    (font mirrors cell colour so numbers blend in; values remain available
    via the native hover tooltip), fit-to-content columns with per-hour
    widths, and subtotals off."""
    def _fill():
        # Input is the gamma-scaled 'Orders Shade' measure (see Hours.tmdl):
        # linear scaling crushes night-time differences (03:00 ~600 vs
        # 00:00 ~2,500 both land within 4% of the gradient's low end).
        return {"solid": {"color": {"expr": {"FillRule": {
            "Input": {"SelectRef": {"ExpressionName": "Hours.Orders Shade"}},
            "FillRule": {"linearGradient2": {
                "min": {"color": {"Literal": {"Value": "'#9ED3B8'"}}},
                "max": {"color": {"Literal": {"Value": "'#064E3B'"}}},
                "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'asZero'"}}},
            }},
        }}}}}
    _sel = {"data": [{"dataViewWildcard": {"matchingOption": 1}}],
            "metadata": "Hours.Orders Sum"}
    _widths = [40, 40, 34, 34, 34, 34, 40, 40] + [49] * 12 + [40, 40, 40, 40]
    _col_widths = [
        {"properties": {"value": lit_d(w)},
         "selector": {"data": [{"scopeId": {"Comparison": {
             "ComparisonKind": 0,
             "Left": {"Column": {"Expression": {"SourceRef": {"Entity": "Hours"}},
                                 "Property": "Hour"}},
             "Right": {"Literal": {"Value": f"{h}L"}}}}}]}}
        for h, w in enumerate(_widths)
    ]
    _col_widths.append({"properties": {"value": lit_d(60)}, "selector": {"data": [
        {"total": [{"Column": {"Expression": {"SourceRef": {"Entity": "Hours"}},
                               "Property": "Hour"}}]}]}})
    _col_widths.append({"properties": {"value": lit_d(83)},
                        "selector": {"metadata": "Hours.Day"}})
    return {
        "grid": [{"properties": {"gridVertical": lit_bool(False),
                                 "gridHorizontal": lit_bool(False)}}],
        "values": [
            {"properties": {"fontSize": lit_d(8)}},
            {"properties": {"backColor": _fill()}, "selector": _sel},
            {"properties": {"fontColor": _fill()}, "selector": _sel},
        ],
        "columnHeaders": [{"properties": {
            "fontSize": lit_d(8), "autoExpand": lit_bool(False),
            "columnAdjustment": lit_str("fitToContent"),
            "defaultColumnWidth": lit_d(90)}}],
        "columnTotal": [{"properties": {}}],
        "rowTotal": [{"properties": {}}],
        "subTotals": [{"properties": {"columnSubtotals": lit_bool(False),
                                     "rowSubtotals": lit_bool(False)}}],
        "columnWidth": _col_widths,
    }


def page_operations():
    V = []
    V.append(header_band(
        "OPERATIONS",
        "What should operations do?"))

    def product_table(name, x, entity, title, direction):
        reorder = col(entity, "Reorder %", native="Reorder %")
        return vc(name, x, 72, 616, 240, "tableEx",
                  query_state={"Values": {"projections": [
                      col(entity, "Product", native="Product"),
                      col(entity, "Department", native="Dept"),
                      reorder,
                      col(entity, "Order lines", native="Order lines"),
                  ]}},
                  sort=sort_def(field_of(reorder), direction),
                  objects={"grid": [{"properties": {"gridVertical": lit_bool(False), "rowPadding": lit_d(2)}}],
                           "values": [{"properties": {"fontSize": lit_d(10)}}]},
                  title=title, bg=WHITE)

    V.append(product_table("keep", 16, "KeepList",
                           "Sticky products — keep / protect", "Descending"))
    V.append(product_table("list", 644, "ListCandidates",
                           "Review before delisting", "Ascending"))
    # Day x hour grid: pivotTable with a MEASURE in Values (column-in-Values
    # flattened it live in Desktop). No visual sort (model Day sortByColumn).
    # Column and row totals off. Cell colours are added in Desktop; its
    # saved conditional-formatting schema is baked back in here once applied.
    V.append(vc("heat", 16, 324, 1248, 360, "pivotTable",
                query_state={
                    "Rows": {"projections": [col("Hours", "Day", active=True)]},
                    "Columns": {"projections": [col("Hours", "Hour", native="Hour")]},
                    "Values": {"projections": [meas("Hours", "Orders Sum", native="Orders")]},
                    "Tooltips": {"projections": [meas("Hours", "Orders Sum", native="Orders"),
                                                  meas("Hours", "Orders Shade", native="Orders Shade")]},
                },
                objects=_heat_objects(),
                title="Orders by day × hour — baskets per slot · peak day 1, 10:00 (52,999) — darker = more orders",
                bg=WHITE))
    V.append(textbox("dnote", 16, 696, 1248, 28, [
        [run("Days 0–1 are the peaks (17.3% each); names assume 0 = Saturday.", size="10pt", bold=True, color=EMERALD_DEEP)],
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
    write_page("Overview", "What drives demand?", 1280, 640, page_overview())
    write_page("Actions", "How do customers buy?", 1280, 640, page_actions())
    write_page("Operations", "What should operations do?", 1280, 768, page_operations())
    pages_json = PAGES / "pages.json"
    pj = json.loads(pages_json.read_text(encoding="utf-8"))
    pj["pageOrder"] = ["Overview", "Actions", "Operations"]
    pj["activePageName"] = "Overview"
    pages_json.write_text(json.dumps(pj, indent=2), encoding="utf-8")
    print("done — open the .pbip in Power BI Desktop and press Refresh once.")


if __name__ == "__main__":
    main()
