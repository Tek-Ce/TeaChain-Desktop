"""Excel (.xlsx) export service — one sheet per report section."""
import io
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# ── Palette ───────────────────────────────────────────────────────────────────
_GREEN_DARK  = "1B5E20"
_GREEN_MED   = "2E7D32"
_GREEN_LIGHT = "C8E6C9"
_AMBER       = "FFF8E1"
_WHITE       = "FFFFFF"
_GRAY_ALT    = "F5FAF5"

_HDR_FONT  = Font(bold=True, color=_WHITE, name="Calibri", size=10)
_HDR_FILL  = PatternFill("solid", fgColor=_GREEN_DARK)
_SUB_FONT  = Font(bold=True, color=_WHITE, name="Calibri", size=9)
_SUB_FILL  = PatternFill("solid", fgColor=_GREEN_MED)
_TITLE_FONT = Font(bold=True, color=_GREEN_DARK, name="Calibri", size=12)
_CELL_FONT  = Font(name="Calibri", size=9)
_ALT_FILL   = PatternFill("solid", fgColor=_GRAY_ALT)
_THIN_SIDE  = Side(style="thin", color="CCCCCC")
_THIN_BORDER = Border(left=_THIN_SIDE, right=_THIN_SIDE,
                      top=_THIN_SIDE, bottom=_THIN_SIDE)


def _hdr(ws, row, cols):
    """Write a header row with green background."""
    for ci, label in enumerate(cols, 1):
        c = ws.cell(row=row, column=ci, value=label)
        c.font = _HDR_FONT
        c.fill = _HDR_FILL
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = _THIN_BORDER


def _row(ws, row, values, alt=False):
    """Write a data row."""
    fill = _ALT_FILL if alt else None
    for ci, val in enumerate(values, 1):
        c = ws.cell(row=row, column=ci, value=val)
        c.font = _CELL_FONT
        c.border = _THIN_BORDER
        if fill:
            c.fill = fill
        c.alignment = Alignment(vertical="center")


def _title(ws, row, text, span):
    """Write a section title spanning columns."""
    c = ws.cell(row=row, column=1, value=text)
    c.font = _TITLE_FONT
    if span > 1:
        ws.merge_cells(start_row=row, start_column=1,
                       end_row=row, end_column=span)
    return row + 1


def _autofit(ws, min_w=10, max_w=40):
    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=min_w)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(max_len + 2, min_w), max_w)


# ── Production report ─────────────────────────────────────────────────────────

def build_production_xlsx(data: dict) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)  # remove default sheet

    # ── Sheet 1: Harvest Summary ──────────────────────────────────────────────
    ws = wb.create_sheet("Harvest Summary")
    harvest = data.get("harvest_summary", {})
    r = _title(ws, 1, "Harvest Summary", 4)
    _hdr(ws, r, ["Period", "Total KG", "Deliveries", "Avg KG/Day"])
    r += 1
    _row(ws, r, [
        f"{data.get('period', {}).get('start', '')} to {data.get('period', {}).get('end', '')}",
        harvest.get("total_kg", harvest.get("total_kilos", "")),
        harvest.get("delivery_count", ""),
        harvest.get("avg_daily_kg", ""),
    ])
    r += 2

    # Monthly series
    monthly = harvest.get("monthly_series", [])
    if monthly:
        _title(ws, r, "Monthly Harvest (kg)", 2); r += 1
        _hdr(ws, r, ["Month", "KG"]); r += 1
        for i, m in enumerate(monthly):
            _row(ws, r, [m.get("month", ""), m.get("kg", m.get("total_kilos", ""))], alt=i % 2 == 1)
            r += 1
        r += 1

    # Per-field
    per_field = harvest.get("per_field", [])
    if per_field:
        _title(ws, r, "Per-Field Breakdown", 3); r += 1
        _hdr(ws, r, ["Field", "Total KG", "KG / Acre"]); r += 1
        for i, f in enumerate(per_field):
            _row(ws, r, [f.get("field_name", ""), f.get("total_kg", ""), f.get("yield_per_acre", "")], alt=i % 2 == 1)
            r += 1

    _autofit(ws)

    # ── Sheet 2: Field Performance ────────────────────────────────────────────
    ws2 = wb.create_sheet("Field Performance")
    fp = data.get("field_performance", {})
    fields = fp.get("fields", [])
    r = _title(ws2, 1, "Field Performance Ranking", 7)
    _hdr(ws2, r, ["Rank", "Field", "Acres", "Total KG", "KG/Acre", "Trend", "Days Since Activity"])
    r += 1
    for i, f in enumerate(fields):
        _row(ws2, r, [
            f.get("rank", i + 1),
            f.get("field_name", ""),
            f.get("acreage", ""),
            f.get("total_kilos", ""),
            f.get("yield_per_acre", ""),
            f.get("trend_direction", ""),
            f.get("activity_gap_days", ""),
        ], alt=i % 2 == 1)
        r += 1
    _autofit(ws2)

    # ── Sheet 3: Activity Impact ──────────────────────────────────────────────
    ws3 = wb.create_sheet("Activity Impact")
    activity = data.get("activity_impact", {})
    r = _title(ws3, 1, "Fertilizer Applications", 6)
    _hdr(ws3, r, ["Field", "Input", "Date", "Pre kg/ac", "Post kg/ac", "Change kg/ac"])
    r += 1
    for field_act in activity.get("fields", []):
        for i, e in enumerate(field_act.get("fertilizer", {}).get("events", [])):
            change = round(float(e.get("post_kg", 0) or 0) - float(e.get("pre_kg", 0) or 0), 2)
            _row(ws3, r, [
                field_act.get("field_name", ""),
                e.get("item_name", ""),
                e.get("allocation_date", e.get("date", "")),
                e.get("pre_kg", ""),
                e.get("post_kg", ""),
                f"+{change}" if change >= 0 else str(change),
            ], alt=i % 2 == 1)
            r += 1
    r += 1
    _title(ws3, r, "Pruning Events", 4); r += 1
    _hdr(ws3, r, ["Field", "Pruning Date", "Cost (KES)", "Recovery Points"]); r += 1
    for field_act in activity.get("fields", []):
        for i, ev in enumerate(field_act.get("pruning", {}).get("events", [])):
            _row(ws3, r, [
                field_act.get("field_name", ""),
                ev.get("date", ""),
                ev.get("cost", ""),
                len(ev.get("recovery_curve", [])),
            ], alt=i % 2 == 1)
            r += 1
    _autofit(ws3)

    # ── Sheet 4: Statistics & Trends ─────────────────────────────────────────
    ws4 = wb.create_sheet("Statistics")
    stats = data.get("statistics", {})
    r = 1
    trend = stats.get("trend")
    if trend:
        _title(ws4, r, "Yield Trend", 3); r += 1
        _hdr(ws4, r, ["Metric", "Value", "Significance"]); r += 1
        _row(ws4, r, ["Direction", trend.get("direction", ""), ""]); r += 1
        _row(ws4, r, ["Slope (kg/month)", trend.get("slope_kg_per_month", ""),
                      "Significant" if trend.get("significant") else "Not significant"]); r += 1
        _row(ws4, r, ["R²", trend.get("r_squared", ""), ""]); r += 1
        r += 1

    yearly = stats.get("yearly_totals", [])
    if yearly:
        _title(ws4, r, "Year-over-Year Harvest", 2); r += 1
        _hdr(ws4, r, ["Year", "Total KG"]); r += 1
        for i, y in enumerate(yearly):
            _row(ws4, r, [y.get("year", ""), y.get("kilos", "")], alt=i % 2 == 1); r += 1
        r += 1

    seasonal = stats.get("seasonal_avg", [])
    if seasonal:
        _title(ws4, r, "Seasonal Averages", 3); r += 1
        _hdr(ws4, r, ["Month", "Avg KG", "Total KG"]); r += 1
        for i, s in enumerate(seasonal):
            _row(ws4, r, [s.get("month_name", ""), s.get("avg_kilos", ""), s.get("total_kilos", "")],
                 alt=i % 2 == 1); r += 1
    _autofit(ws4)

    # ── Sheet 5: Weather Correlation ─────────────────────────────────────────
    ws5 = wb.create_sheet("Weather Correlation")
    weather = data.get("weather_correlation", {})
    r = _title(ws5, 1, "Rainfall vs Yield Correlation", 4)
    _hdr(ws5, r, ["Metric", "Value"]); r += 1
    _row(ws5, r, ["Pearson r", weather.get("correlation_coefficient", "")]); r += 1
    _row(ws5, r, ["p-value", weather.get("p_value", "")]); r += 1
    _row(ws5, r, ["Significant (p<0.05)", "Yes" if (weather.get("p_value") or 1) < 0.05 else "No"]); r += 1
    r += 1
    monthly_w = weather.get("monthly_data", [])
    if monthly_w:
        _title(ws5, r, "Monthly Rainfall vs Harvest", 3); r += 1
        _hdr(ws5, r, ["Month", "Rainfall (mm)", "Harvest (kg)"]); r += 1
        for i, m in enumerate(monthly_w):
            _row(ws5, r, [m.get("month", ""), m.get("rainfall_mm", ""), m.get("kg", "")],
                 alt=i % 2 == 1); r += 1
    _autofit(ws5)

    # ── Sheet 6: Forecast ─────────────────────────────────────────────────────
    forecast = data.get("forecast", {})
    if forecast and forecast.get("months"):
        ws6 = wb.create_sheet("Forecast")
        r = _title(ws6, 1, "Income Forecast (Next Quarter)", 5)
        _hdr(ws6, r, ["Month", "Projected KG", "Net KES (lower)", "Net KES (predicted)", "Net KES (upper)"]); r += 1
        for i, m in enumerate(forecast["months"]):
            _row(ws6, r, [
                m.get("month", ""),
                m.get("predicted_kg", ""),
                m.get("lower_net_kes", ""),
                m.get("predicted_net_kes", ""),
                m.get("upper_net_kes", ""),
            ], alt=i % 2 == 1); r += 1
        _autofit(ws6)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ── Financial report ──────────────────────────────────────────────────────────

def build_financial_xlsx(data: dict) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)

    # ── Sheet 1: Income Statement ─────────────────────────────────────────────
    ws = wb.create_sheet("Income Statement")
    inc = data.get("income_statement", {})
    rev = inc.get("revenue", {})
    exp = inc.get("expenses", {})
    bl  = inc.get("bottom_line", {})
    r = _title(ws, 1, "Income Statement", 6)
    _hdr(ws, r, ["Factory", "Gross Pay", "Deductions", "Net Pay", "KES/KG", "Deduction %"]); r += 1
    for i, f in enumerate(rev.get("factories", [])):
        _row(ws, r, [f.get("factory",""), f.get("gross_pay",""), f.get("total_deductions",""),
                     f.get("net_pay",""), f.get("net_price_per_kg",""), f.get("deduction_ratio","")],
             alt=i % 2 == 1); r += 1
    r += 1
    _title(ws, r, "Expenses by Category", 2); r += 1
    _hdr(ws, r, ["Category", "Amount (KES)"]); r += 1
    for i, (k, v) in enumerate(exp.get("by_category", {}).items()):
        _row(ws, r, [k.replace("_", " ").title(), v], alt=i % 2 == 1); r += 1
    _row(ws, r, ["TOTAL", exp.get("total", "")]); r += 2
    _title(ws, r, "Bottom Line", 2); r += 1
    _hdr(ws, r, ["Metric", "Value"]); r += 1
    _row(ws, r, ["Total KG Delivered", bl.get("total_kilos", "")]); r += 1
    _row(ws, r, ["Net Farm Income", bl.get("net_farm_income", "")]); r += 1
    _row(ws, r, ["Cost per KG", bl.get("cost_per_kg", "")]); r += 1
    _row(ws, r, ["Net Price per KG", bl.get("net_price_per_kg", "")]); r += 1
    _autofit(ws)

    # ── Sheet 2: Cash Flow ────────────────────────────────────────────────────
    ws2 = wb.create_sheet("Cash Flow")
    cf = data.get("cash_flow", {})
    monthly_cf = cf.get("monthly", [])
    summary_cf = cf.get("summary", {})
    r = _title(ws2, 1, "Cash Flow Summary", 4)
    _hdr(ws2, r, ["Metric", "Value"]); r += 1
    _row(ws2, r, ["Total Inflows", summary_cf.get("total_inflows", "")]); r += 1
    _row(ws2, r, ["Total Outflows", summary_cf.get("total_outflows", "")]); r += 1
    _row(ws2, r, ["Net Position", summary_cf.get("net_position", "")]); r += 1
    _row(ws2, r, ["Avg Monthly Net", summary_cf.get("avg_monthly_net", "")]); r += 2
    if monthly_cf:
        _title(ws2, r, "Monthly Cash Flow", 5); r += 1
        _hdr(ws2, r, ["Month", "Inflows", "Outflows", "Net", "Running Balance"]); r += 1
        for i, m in enumerate(monthly_cf):
            _row(ws2, r, [m.get("month",""), m.get("inflows",""), m.get("total_outflows",""),
                          m.get("net",""), m.get("running_balance","")], alt=i % 2 == 1); r += 1
    _autofit(ws2)

    # ── Sheet 3: Efficiency Ratios ────────────────────────────────────────────
    ws3 = wb.create_sheet("Efficiency Ratios")
    eff = data.get("efficiency_ratios", {})
    r = _title(ws3, 1, "FFSC Efficiency Ratios", 4)
    _hdr(ws3, r, ["Ratio", "Value", "Benchmark", "Signal"]); r += 1
    for i, (k, v) in enumerate(eff.get("ratios", {}).items()):
        _row(ws3, r, [k.replace("_", " ").title(), f"{v.get('value','')} {v.get('unit','')}".strip(),
                      v.get("benchmark", ""), v.get("signal", "")], alt=i % 2 == 1); r += 1
    _autofit(ws3)

    # ── Sheet 4: Factory Comparison ───────────────────────────────────────────
    ws4 = wb.create_sheet("Factory Comparison")
    fc = data.get("factory_comparison", {})
    r = _title(ws4, 1, "Factory Comparison", 7)
    _hdr(ws4, r, ["Factory", "Total KG", "Gross Pay", "Net Pay", "KES/KG", "Deduction %", "Volume Share %"]); r += 1
    for i, f in enumerate(fc.get("factories", [])):
        _row(ws4, r, [f.get("factory",""), f.get("kilos",""), f.get("total_gross",""),
                      f.get("total_net",""), f.get("net_price_per_kg",""),
                      f.get("deduction_ratio",""), f.get("volume_share","")],
             alt=i % 2 == 1); r += 1
    _autofit(ws4)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ── Credit report ─────────────────────────────────────────────────────────────

def build_credit_xlsx(data: dict) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)

    # ── Sheet 1: Farm Summary ─────────────────────────────────────────────────
    ws = wb.create_sheet("Farm Summary")
    cs = data.get("farm_summary", {})
    farm = cs.get("farm", {})
    inc  = cs.get("income_summary", {})
    exp  = cs.get("expense_summary", {})
    prof = cs.get("profitability", {})
    stab = cs.get("stability", {})
    r = _title(ws, 1, "Farm Financial Summary — Lender Ready", 4)
    _hdr(ws, r, ["Metric", "Value"]); r += 1
    for label, val in [
        ("Period", f"{cs.get('period',{}).get('start','')} to {cs.get('period',{}).get('end','')}"),
        ("Total Acreage", f"{farm.get('total_acreage','')} acres"),
        ("Number of Fields", farm.get("num_fields", "")),
        ("Number of Factories", farm.get("num_factories", "")),
        ("Total Net Income", inc.get("total_net", "")),
        ("Avg Monthly Income", inc.get("avg_monthly_income", "")),
        ("Total Expenses", exp.get("total_expenses", "")),
        ("Net Farm Income", prof.get("total_net_farm_income", "")),
        ("Avg Monthly Surplus", prof.get("avg_monthly_surplus", "")),
        ("Income Trend (KES/mo)", stab.get("income_trend_per_month", "")),
        ("Income CV (stability)", f"{stab.get('income_cv', '')}%"),
    ]:
        _row(ws, r, [label, val]); r += 1
    _autofit(ws)

    # ── Sheet 2: Lender Scorecard ─────────────────────────────────────────────
    ws2 = wb.create_sheet("Lender Scorecard")
    scorecard = cs.get("scorecard", {})
    SCORECARD_LABELS = {
        "net_profit_margin":        ("Net Profit Margin",        "%",          "> 25% strong"),
        "operating_expense_ratio":  ("Operating Expense Ratio",  "%",          "< 60% strong"),
        "income_stability_cv":      ("Income Stability (CV)",    "%",          "< 30% stable"),
        "production_stability_cv":  ("Production Stability (CV)","%",          "< 25% stable"),
        "deduction_ratio":          ("Deduction Ratio",          "%",          "< 20% normal"),
        "factory_diversification":  ("Factory Count",            " factories", "> 1 reduces risk"),
        "data_coverage_months":     ("Data Coverage",            " months",    ">= 12 preferred"),
        "income_trend":             ("Income Trend (KES/month)", "",           "Positive = growing"),
    }
    r = _title(ws2, 1, "Lender Scorecard", 4)
    _hdr(ws2, r, ["Metric", "Value", "Benchmark", "Signal"]); r += 1
    for i, (key, (label, unit, bench)) in enumerate(SCORECARD_LABELS.items()):
        sc = scorecard.get(key, {})
        val = sc.get("value", "")
        signal = sc.get("signal", "")
        _row(ws2, r, [label, f"{val}{unit}" if val != "" else "—", bench, signal.upper()],
             alt=i % 2 == 1); r += 1
    _autofit(ws2)

    # Monthly income series
    monthly_inc = cs.get("monthly_income_series", [])
    if monthly_inc:
        ws3 = wb.create_sheet("Monthly Income")
        r = _title(ws3, 1, "Monthly Net Income (12 months)", 2)
        _hdr(ws3, r, ["Month", "Net Income (KES)"]); r += 1
        for i, m in enumerate(monthly_inc):
            _row(ws3, r, [m.get("month",""), m.get("income","")], alt=i % 2 == 1); r += 1
        _autofit(ws3)

    # ── Sheet: Repayment Capacity ─────────────────────────────────────────────
    ws4 = wb.create_sheet("Repayment Capacity")
    rc = data.get("repayment_capacity", {})
    cap = rc.get("capacity", {})
    r = _title(ws4, 1, "Repayment Capacity", 2)
    _hdr(ws4, r, ["Metric", "Value"]); r += 1
    for label, val in [
        ("Avg Monthly Surplus", cap.get("avg_monthly_surplus", "")),
        ("Lean Quarter Surplus", cap.get("lean_quarter_surplus", "")),
        ("Suggested Max Monthly Repayment", cap.get("suggested_max_monthly_repayment", "")),
        ("Suggested Max Loan", cap.get("suggested_max_loan", "")),
        ("Income Trend", cap.get("trend_label", "")),
        ("Loan Tenure (months)", rc.get("loan_tenure_months", "")),
    ]:
        _row(ws4, r, [label, val]); r += 1
    _autofit(ws4)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
