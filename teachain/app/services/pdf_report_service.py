"""Comprehensive PDF farm business report using fpdf2.

All data is fetched fresh from the database on every call - the PDF always
reflects the current state of your records (deliveries, payments, expenses,
bonuses, inventory).  Nothing is cached or pre-stored.
"""
from datetime import date
from uuid import UUID
from typing import Optional
import io
import numpy as np
from scipy import stats as scipy_stats

from fpdf import FPDF, XPos, YPos
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, text

from app.models.delivery import Delivery, DeliveryAllocation
from app.models.payment import Payment, PaymentDeduction
from app.models.expense import Expense
from app.models.field import Field
from app.models.factory import Factory
from app.models.inventory import Inventory, InputAllocation
from app.models.bonus import BonusPayment

from app.services.report_service import harvest_summary, income_expense_report
from app.services.financial_report_service import (
    income_statement, cash_flow_statement, field_performance,
    factory_comparison, efficiency_ratios, credit_summary,
)

MONTH_NAMES = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]


# ── Formatting helpers ────────────────────────────────────────────────────────

def _kes(v) -> str:
    if v is None: return "-"
    return f"KES {float(v):,.0f}"

def _kg(v) -> str:
    if v is None: return "-"
    f = float(v)
    return f"{f:,.0f} kg" if f >= 100 else f"{f:,.1f} kg"

def _pct(v) -> str:
    if v is None: return "-"
    return f"{float(v):.1f}%"

def _num(v, dp=2) -> str:
    if v is None: return "-"
    return f"{float(v):,.{dp}f}"

def _safe(v, default=0.0) -> float:
    try: return float(v)
    except: return default


# ── PDF class ─────────────────────────────────────────────────────────────────

class FarmReport(FPDF):
    BRAND      = (27, 94, 32)
    LIGHT_GRN  = (200, 230, 201)
    ALT_ROW    = (245, 250, 245)
    AMBER      = (255, 160, 0)
    LIGHT_BLUE = (227, 242, 253)

    def __init__(self, farmer_name: str, report_date: str):
        super().__init__()
        self.farmer_name = farmer_name
        self.report_date = report_date
        self.set_margins(15, 18, 15)
        self.set_auto_page_break(auto=True, margin=22)

    def header(self):
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(*self.BRAND)
        self.cell(0, 7, "TeaChain - Farm Business Intelligence", align="L",
                  new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_font("Helvetica", "", 7)
        self.set_text_color(120, 120, 120)
        self.cell(0, 4, f"{self.farmer_name}  |  Generated: {self.report_date}  |  Live data - reflects all current records",
                  align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(*self.BRAND)
        self.set_line_width(0.4)
        self.line(15, self.get_y() + 1, 195, self.get_y() + 1)
        self.ln(4)

    def footer(self):
        self.set_y(-14)
        self.set_font("Helvetica", "I", 7)
        self.set_text_color(160, 160, 160)
        self.cell(0, 6, f"Page {self.page_no()} | TeaChain Farm Report | Data refreshed on every download", align="C")

    def section_title(self, title: str, new_page: bool = False):
        if new_page:
            self.add_page()
        self.ln(2)
        self.set_font("Helvetica", "B", 11)
        self.set_fill_color(*self.BRAND)
        self.set_text_color(255, 255, 255)
        self.cell(0, 7, f"  {title}", fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_text_color(0, 0, 0)
        self.ln(2)

    def sub_title(self, title: str):
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(*self.BRAND)
        self.cell(0, 5, title, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_text_color(0, 0, 0)
        self.ln(1)

    def kpi_row(self, items: list):
        col_w = (self.w - 30) / max(len(items), 1)
        y = self.get_y()
        for i, (label, value, *extra) in enumerate(items):
            x = 15 + i * col_w
            color = extra[0] if extra else self.LIGHT_GRN
            self.set_fill_color(*color)
            self.rect(x, y, col_w - 2, 14, style="F")
            self.set_xy(x + 1, y + 1)
            self.set_font("Helvetica", "", 6)
            self.set_text_color(80, 80, 80)
            self.cell(col_w - 4, 3.5, label)
            self.set_xy(x + 1, y + 5)
            self.set_font("Helvetica", "B", 8)
            self.set_text_color(*self.BRAND)
            self.cell(col_w - 4, 6, str(value))
        self.set_y(y + 16)
        self.set_text_color(0, 0, 0)
        self.ln(1)

    def data_table(self, headers, rows, col_widths=None, small: bool = False):
        if not rows:
            self.set_font("Helvetica", "I", 8)
            self.set_text_color(150, 150, 150)
            self.cell(0, 5, "  No data available for this period.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            self.set_text_color(0, 0, 0); self.ln(1); return

        n = len(headers)
        avail = self.w - 30
        widths = col_widths or [avail / n] * n
        row_h = 4.5 if small else 5.5
        hdr_h = 5.0

        self.set_fill_color(*self.BRAND)
        self.set_text_color(255, 255, 255)
        self.set_font("Helvetica", "B", 7 if small else 8)
        for h, w in zip(headers, widths):
            self.cell(w, hdr_h, f" {h}", border=1, fill=True)
        self.ln()

        self.set_font("Helvetica", "", 7 if small else 8)
        self.set_text_color(30, 30, 30)
        for ri, row in enumerate(rows):
            if self.get_y() > self.h - 30:
                self.add_page()
            self.set_fill_color(*self.ALT_ROW if ri % 2 == 0 else (255, 255, 255))
            for val, w in zip(row, widths):
                self.cell(w, row_h, f" {str(val)}", border=1, fill=True)
            self.ln()
        self.ln(2)

    def signal_badge(self, signal: str) -> str:
        return {"green": "Good", "amber": "Watch", "red": "Alert"}.get(signal, "-")

    def text_block(self, text: str):
        self.set_font("Helvetica", "", 8)
        self.set_text_color(50, 50, 50)
        self.multi_cell(0, 4.5, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(1)

    def observation(self, bullet: str, text: str):
        self.set_font("Helvetica", "B", 8)
        self.set_text_color(*self.BRAND)
        self.cell(5, 5, bullet)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(40, 40, 40)
        self.multi_cell(0, 5, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)


# ── Statistics helpers ────────────────────────────────────────────────────────

def _corr_label(r: float) -> str:
    r = abs(r)
    if r >= 0.7: return "strong"
    if r >= 0.4: return "moderate"
    if r >= 0.2: return "weak"
    return "negligible"

async def _fetch_statistics(db, farmer_id, start_date, end_date):
    """Fetch all statistical analysis data."""
    conds = [Delivery.farmer_id == farmer_id, Delivery.is_active == True,
             Delivery.date >= start_date, Delivery.date <= end_date]

    # Monthly yield
    kg_rows = (await db.execute(
        select(func.date_trunc(text("'month'"), Delivery.date).label("m"),
               func.sum(Delivery.total_kilos).label("kg"))
        .where(and_(*conds)).group_by(text("1")).order_by(text("1"))
    )).all()
    monthly_yield = [{"month": str(r.m)[:7], "kilos": float(r.kg)} for r in kg_rows]

    # Yearly totals
    yr_rows = (await db.execute(
        select(func.extract("year", Delivery.date).label("yr"),
               func.sum(Delivery.total_kilos).label("kg"))
        .where(and_(*conds)).group_by(text("1")).order_by(text("1"))
    )).all()
    yearly = [{"year": int(r.yr), "kilos": float(r.kg)} for r in yr_rows]

    # Seasonal avg
    seas_rows = (await db.execute(
        select(func.extract("month", Delivery.date).label("mon"),
               func.avg(Delivery.total_kilos).label("avg_kg"),
               func.sum(Delivery.total_kilos).label("total_kg"))
        .where(and_(*conds)).group_by(text("1")).order_by(text("1"))
    )).all()
    seasonal = [{"month_num": int(r.mon), "month_name": MONTH_NAMES[int(r.mon)-1],
                 "avg_kilos": round(float(r.avg_kg), 1),
                 "total_kilos": round(float(r.total_kg), 1)} for r in seas_rows]

    # Monthly income
    inc_rows = (await db.execute(
        select(func.date_trunc(text("'month'"), Payment.month).label("m"),
               func.sum(Payment.net_pay).label("inc"))
        .where(Payment.farmer_id == farmer_id, Payment.is_active == True,
               Payment.status == "confirmed",
               Payment.month >= start_date, Payment.month <= end_date)
        .group_by(text("1")).order_by(text("1"))
    )).all()
    income_by_month = {str(r.m)[:7]: float(r.inc) for r in inc_rows}

    # Trend + correlation
    trend = None
    correlation = None
    if len(monthly_yield) >= 3:
        kg_vals = np.array([m["kilos"] for m in monthly_yield])
        x = np.arange(len(kg_vals), dtype=float)
        slope, intercept, r_val, p_val, _ = scipy_stats.linregress(x, kg_vals)
        trend = {
            "slope_kg_per_month": round(float(slope), 2),
            "r_squared": round(float(r_val**2), 3),
            "direction": "Increasing" if slope > 0.1 else "Decreasing" if slope < -0.1 else "Stable",
            "significant": bool(p_val < 0.05),
        }
        common = sorted(set(m["month"] for m in monthly_yield) & set(income_by_month))
        if len(common) >= 3:
            y_kg  = np.array([next(m["kilos"] for m in monthly_yield if m["month"] == mo) for mo in common])
            y_inc = np.array([income_by_month[mo] for mo in common])
            r_yi, p_yi = scipy_stats.pearsonr(y_kg, y_inc)
            correlation = {"r": round(float(r_yi), 3), "significant": bool(p_yi < 0.05),
                           "strength": _corr_label(float(abs(r_yi)))}

    # Factory share
    fac_rows = (await db.execute(
        select(Factory.name, func.sum(Delivery.total_kilos).label("kg"))
        .join(Factory, Delivery.factory_id == Factory.id)
        .where(and_(*conds)).group_by(Factory.name).order_by(text("2 desc"))
    )).all()
    total_fac = sum(float(r.kg) for r in fac_rows) or 1
    factory_share = [{"factory": r.name, "kilos": round(float(r.kg), 1),
                      "pct": round(float(r.kg)/total_fac*100, 1)} for r in fac_rows]

    # Field share
    fld_rows = (await db.execute(
        select(Field.name, func.sum(DeliveryAllocation.kilos).label("kg"))
        .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
        .join(Field, DeliveryAllocation.field_id == Field.id)
        .where(Delivery.farmer_id == farmer_id, Delivery.is_active == True,
               Delivery.date >= start_date, Delivery.date <= end_date)
        .group_by(Field.name).order_by(text("2 desc"))
    )).all()
    total_fld = sum(float(r.kg) for r in fld_rows) or 1
    field_share = [{"field": r.name, "kilos": round(float(r.kg), 1),
                    "pct": round(float(r.kg)/total_fld*100, 1)} for r in fld_rows]

    # Bonus data
    bonus_rows = (await db.execute(
        select(BonusPayment, Factory.name.label("fac_name"))
        .join(Factory, BonusPayment.factory_id == Factory.id)
        .where(BonusPayment.farmer_id == farmer_id, BonusPayment.is_active == True,
               BonusPayment.period_start >= start_date, BonusPayment.period_end <= end_date)
        .order_by(BonusPayment.period_start.desc())
    )).all()
    bonuses = [{"factory": r.fac_name, "period": f"{r.BonusPayment.period_start} to {r.BonusPayment.period_end}",
                "price_per_kg": float(r.BonusPayment.bonus_price_per_kg),
                "kilos": float(r.BonusPayment.total_kilos),
                "total_bonus": float(r.BonusPayment.total_bonus),
                "status": r.BonusPayment.status} for r in bonus_rows]

    return {
        "monthly_yield": monthly_yield,
        "yearly": yearly,
        "seasonal": seasonal,
        "trend": trend,
        "correlation": correlation,
        "factory_share": factory_share,
        "field_share": field_share,
        "bonuses": bonuses,
    }


# ── Main generator ────────────────────────────────────────────────────────────

def _show(report_type: str, *sections: str) -> bool:
    """Return True when this section belongs in the requested report type."""
    return report_type == "full" or report_type in sections


async def generate_farm_report(
    db: AsyncSession,
    farmer_id: UUID,
    farmer_name: str,
    farmer_phone: str,
    start_date: date,
    end_date: date,
    field_id: Optional[UUID] = None,
    report_type: str = "full",
) -> bytes:
    """Generate a scoped or full PDF farm report.

    report_type: "full" | "production" | "financial" | "credit"
    Always computed from live data — never cached.
    """

    # Fetch only the data sources needed for this report type
    need_production = _show(report_type, "production")
    need_financial  = _show(report_type, "financial")
    need_credit     = _show(report_type, "credit")

    harvest   = await harvest_summary(db, farmer_id, start_date, end_date, field_id) \
                if need_production else {}
    inc_exp   = await income_expense_report(db, farmer_id, start_date, end_date) \
                if need_financial else {}
    inc_stmt  = await income_statement(db, farmer_id, start_date, end_date) \
                if need_financial else {}
    cash_flow = await cash_flow_statement(db, farmer_id, start_date, end_date) \
                if need_financial else {}
    fld_perf  = await field_performance(db, farmer_id, start_date, end_date, field_id) \
                if need_production else {}
    fac_cmp   = await factory_comparison(db, farmer_id, start_date, end_date) \
                if need_financial else {}
    eff       = await efficiency_ratios(db, farmer_id, start_date, end_date) \
                if (need_financial or need_credit) else {}
    credit    = await credit_summary(db, farmer_id, 12) \
                if need_credit else {}
    stats_    = await _fetch_statistics(db, farmer_id, start_date, end_date) \
                if need_production else {"monthly_yield": [], "yearly": [], "seasonal": [],
                                         "trend": None, "correlation": None,
                                         "factory_share": [], "field_share": [], "bonuses": []}

    period_str = f"{start_date.strftime('%d %b %Y')} to {end_date.strftime('%d %b %Y')}"
    today_str  = date.today().strftime("%d %b %Y")

    pdf = FarmReport(farmer_name=farmer_name, report_date=today_str)
    pdf.add_page()

    # Null-pdf: discards all calls — used to skip sections not in scope
    class _Null:
        def __getattr__(self, name):
            return lambda *a, **kw: self
    _null = _Null()
    _pdf_real = pdf   # reference to the real PDF; restored after each section group

    # ══════════════════════════════════════════════════════════════════════════
    # COVER
    # ══════════════════════════════════════════════════════════════════════════
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 20)
    pdf.set_text_color(*FarmReport.BRAND)
    _REPORT_LABELS = {
        "full":       "Comprehensive Farm Business Report",
        "production": "Production Report",
        "financial":  "Financial Report",
        "credit":     "Farm Financial Summary - For Lender Review",
    }
    pdf.cell(0, 14, _REPORT_LABELS.get(report_type, "Farm Business Report"),
             align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 12)
    pdf.set_text_color(60, 60, 60)
    pdf.cell(0, 8, farmer_name, align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(120, 120, 120)
    pdf.cell(0, 6, f"Phone: {farmer_phone}  |  Period: {period_str}", align="C",
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "I", 8)
    pdf.cell(0, 5, "This report is computed live from your TeaChain records every time it is downloaded.",
             align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(4)

    # Table of contents — scoped per report type
    _TOC = {
        "production": [
            "1. Production Overview   |   2. Year-over-Year Analysis   |   3. Seasonal Patterns",
            "4. Field Performance     |   5. Statistical Analysis",
        ],
        "financial": [
            "1. Income Statement      |   2. Cash Flow Analysis",
            "3. Factory Comparison    |   4. Efficiency Ratios   |   5. Bonus Payments",
        ],
        "credit": [
            "1. Credit Summary        |   2. Efficiency Ratios",
            "3. Key Observations",
        ],
        "full": [
            "1. Production Overview   |   2. Year-over-Year Analysis   |   3. Seasonal Patterns",
            "4. Income Statement      |   5. Cash Flow Analysis         |   6. Factory Comparison",
            "7. Field Performance     |   8. Efficiency Ratios          |   9. Bonus Payments",
            "10. Statistical Analysis |   11. Credit Summary            |   12. Key Observations",
        ],
    }
    toc_lines = _TOC.get(report_type, _TOC["full"])
    box_h = len(toc_lines) * 7 + 10
    pdf.set_fill_color(*FarmReport.LIGHT_GRN)
    pdf.rect(15, pdf.get_y(), 180, box_h, style="F")
    pdf.set_xy(18, pdf.get_y() + 3)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(*FarmReport.BRAND)
    pdf.cell(0, 5, "Report Contents", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_xy(18, pdf.get_y())
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(40, 40, 40)
    sections = toc_lines
    for s in sections:
        pdf.set_xy(18, pdf.get_y())
        pdf.cell(0, 5, s, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(8)

    # ══════════════════════════════════════════════════════════════════════════
    # 1. PRODUCTION OVERVIEW
    # ══════════════════════════════════════════════════════════════════════════
    # ── Production sections gate (1, 2, 3) ──────────────────────────────────
    pdf = _pdf_real if _show(report_type, "production") else _null
    pdf.section_title("1. Production Overview")

    total_kg    = _safe(harvest.get("total_kg", 0))
    total_gross = _safe(inc_exp.get("income", {}).get("gross", 0))
    total_net   = _safe(inc_exp.get("income", {}).get("net", 0))
    total_exp   = _safe(inc_exp.get("expenses", {}).get("total", 0))
    net_pos     = _safe(inc_exp.get("net_position", 0))
    total_kilos_stmt = _safe(inc_stmt.get("bottom_line", {}).get("total_kilos", 0))
    net_price   = _safe(inc_stmt.get("bottom_line", {}).get("net_price_per_kg", 0))

    pdf.kpi_row([
        ("Total Harvest", _kg(total_kg)),
        ("Gross Income", _kes(total_gross)),
        ("Net Income", _kes(total_net)),
        ("Total Expenses", _kes(total_exp)),
        ("Net Position", _kes(net_pos), (200,245,200) if net_pos >= 0 else (255,220,220)),
        ("Net Price/kg", f"KES {net_price:.2f}"),
    ])

    pdf.sub_title("Harvest Summary by Period")
    all_monthly = stats_["monthly_yield"]
    if all_monthly:
        today_ = date.today()
        cutoff_year = today_.year - 2  # years strictly before this -> yearly summary

        # Split: old (>2 years ago) vs recent (last 2 years)
        old_months    = [m for m in all_monthly if int(m["month"][:4]) < cutoff_year]
        recent_months = [m for m in all_monthly if int(m["month"][:4]) >= cutoff_year]

        # Aggregate old months into yearly totals
        yr_agg: dict = {}
        for m in old_months:
            yr = m["month"][:4]
            yr_agg[yr] = yr_agg.get(yr, 0.0) + m["kilos"]
        yearly_rows = [[yr, _kg(kg)] for yr, kg in sorted(yr_agg.items())]

        # Aggregate recent months into quarterly totals
        q_agg: dict = {}
        for m in recent_months:
            yr = int(m["month"][:4])
            mo = int(m["month"][5:7])
            q  = (mo - 1) // 3 + 1
            key = f"{yr} Q{q}"
            q_agg[key] = q_agg.get(key, 0.0) + m["kilos"]
        quarterly_rows = [[k, _kg(v)] for k, v in sorted(q_agg.items())]

        def _two_col_table(heading1, rows_data):
            """Render rows in a compact 2-column side-by-side layout."""
            mid = (len(rows_data) + 1) // 2
            left, right = rows_data[:mid], rows_data[mid:]
            pdf.set_font("Helvetica", "B", 8)
            pdf.set_fill_color(*FarmReport.BRAND)
            pdf.set_text_color(255, 255, 255)
            for _ in range(2):
                pdf.cell(35, 5, f" {heading1}", border=1, fill=True)
                pdf.cell(40, 5, " Harvest", border=1, fill=True)
            pdf.ln()
            pdf.set_font("Helvetica", "", 8)
            pdf.set_text_color(30, 30, 30)
            for ri in range(len(left)):
                lv = left[ri]
                rv = right[ri] if ri < len(right) else ["", ""]
                pdf.set_fill_color(*(FarmReport.ALT_ROW if ri % 2 == 0 else (255, 255, 255)))
                pdf.cell(35, 5, f" {lv[0]}", border=1, fill=True)
                pdf.cell(40, 5, f" {lv[1]}", border=1, fill=True)
                pdf.cell(35, 5, f" {rv[0]}", border=1, fill=True)
                pdf.cell(40, 5, f" {rv[1]}", border=1, fill=True)
                pdf.ln()
            pdf.ln(2)

        if yearly_rows:
            pdf.set_font("Helvetica", "I", 8)
            pdf.set_text_color(80, 80, 80)
            pdf.cell(0, 5, f"  Annual totals (older than {cutoff_year})", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            _two_col_table("Year", yearly_rows)

        if quarterly_rows:
            pdf.set_font("Helvetica", "I", 8)
            pdf.set_text_color(80, 80, 80)
            pdf.cell(0, 5, f"  Quarterly breakdown ({cutoff_year} onwards)", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            _two_col_table("Quarter", quarterly_rows)

    pdf.sub_title("Harvest by Field")
    per_field = harvest.get("per_field", [])
    pdf.data_table(
        ["Field", "Total kg", "Share %"],
        [[r["field_name"], _kg(r["total_kg"]),
          _pct(r["total_kg"]/total_kg*100 if total_kg else 0)]
         for r in per_field if r["total_kg"] > 0],
        col_widths=[80, 55, 45],
    )

    pdf.sub_title("Harvest by Factory")
    per_fac = harvest.get("per_factory", [])
    pdf.data_table(
        ["Factory", "Total kg", "Share %"],
        [[r["factory_name"], _kg(r["total_kg"]),
          _pct(r["total_kg"]/total_kg*100 if total_kg else 0)]
         for r in per_fac if r["total_kg"] > 0],
        col_widths=[95, 50, 35],
    )

    # ══════════════════════════════════════════════════════════════════════════
    # 2. YEAR-OVER-YEAR ANALYSIS
    # ══════════════════════════════════════════════════════════════════════════
    pdf.section_title("2. Year-over-Year Analysis", new_page=True)
    yearly = stats_["yearly"]
    if len(yearly) >= 2:
        rows = []
        for i, yr in enumerate(yearly):
            prev = yearly[i-1]["kilos"] if i > 0 else None
            chg = ((yr["kilos"] - prev) / prev * 100) if prev else None
            rows.append([str(yr["year"]), _kg(yr["kilos"]),
                         (f"+{chg:.1f}%" if chg and chg >= 0 else f"{chg:.1f}%") if chg is not None else "Baseline"])
        pdf.data_table(["Year", "Total Harvest", "YoY Change"], rows, col_widths=[40, 80, 60])

        best = max(yearly, key=lambda y: y["kilos"])
        worst = min(yearly, key=lambda y: y["kilos"])
        pdf.text_block(
            f"Best year: {best['year']} ({_kg(best['kilos'])})   |   "
            f"Lowest year: {worst['year']} ({_kg(worst['kilos'])})   |   "
            f"Years on record: {len(yearly)}"
        )
    else:
        pdf.text_block("Insufficient years of data for year-over-year comparison.")

    trend = stats_["trend"]
    if trend:
        pdf.sub_title("Yield Trend Analysis")
        pdf.kpi_row([
            ("Direction", trend["direction"]),
            ("Rate", f"{trend['slope_kg_per_month']:+.2f} kg/month"),
            ("R-Squared", f"{trend['r_squared']:.3f}"),
            ("Statistically Significant", "Yes" if trend["significant"] else "No"),
        ])
        if trend["significant"]:
            direction = trend["direction"].lower()
            rate = abs(trend["slope_kg_per_month"])
            pdf.text_block(
                f"Your yield is showing a statistically significant {direction} trend at "
                f"{rate:.2f} kg/month. "
                + ("Consider reviewing input and pruning schedules to maintain this growth." if direction == "increasing"
                   else "Investigate field conditions, pruning cycles, and input levels to reverse this trend.")
            )
        else:
            pdf.text_block(
                "The yield trend is not statistically significant - yield is relatively stable "
                "with normal seasonal variation."
            )

    # ══════════════════════════════════════════════════════════════════════════
    # 3. SEASONAL PATTERNS
    # ══════════════════════════════════════════════════════════════════════════
    pdf.section_title("3. Seasonal Patterns")
    seasonal = stats_["seasonal"]
    if seasonal:
        pdf.data_table(
            ["Month", "Avg kg/Delivery", "Total kg in Period"],
            [[s["month_name"], _num(s["avg_kilos"], 1), _kg(s["total_kilos"])] for s in seasonal],
            col_widths=[50, 70, 60],
        )
        peak = max(seasonal, key=lambda s: s["avg_kilos"])
        lean = min(seasonal, key=lambda s: s["avg_kilos"])
        pdf.text_block(
            f"Peak month: {peak['month_name']} (avg {peak['avg_kilos']:.1f} kg/delivery)   |   "
            f"Leanest month: {lean['month_name']} (avg {lean['avg_kilos']:.1f} kg/delivery)   |   "
            f"Seasonal ratio: {peak['avg_kilos']/lean['avg_kilos']:.1f}x"
            if lean["avg_kilos"] > 0 else
            f"Peak month: {peak['month_name']} ({peak['avg_kilos']:.1f} kg avg)"
        )

    # ══════════════════════════════════════════════════════════════════════════
    # 4. INCOME STATEMENT
    # ══════════════════════════════════════════════════════════════════════════
    # ── Financial sections gate (4, 5, 6) ───────────────────────────────────
    pdf = _pdf_real if _show(report_type, "financial") else _null
    pdf.section_title("4. Income Statement (Farm P&L)", new_page=True)

    if inc_stmt and not inc_stmt.get("error"):
        rev = inc_stmt.get("revenue", {})
        exp_s = inc_stmt.get("expenses", {})
        bot = inc_stmt.get("bottom_line", {})
        ratios_s = inc_stmt.get("ratios", {})

        # Revenue per factory
        pdf.sub_title("Revenue by Factory")
        fac_inc = rev.get("factories", [])
        if fac_inc:
            pdf.data_table(
                ["Factory", "Gross", "Deductions", "Net Pay", "Bonus", "Total", "Net/kg", "Ded%"],
                [[f["factory"], _kes(f["gross_pay"]), _kes(f["total_deductions"]),
                  _kes(f["net_pay"]), _kes(f.get("bonus", 0)),
                  _kes(f.get("total_income_incl_bonus", f["net_pay"])),
                  f"KES {f['net_price_per_kg']:.2f}", _pct(f["deduction_ratio"])]
                 for f in fac_inc],
                col_widths=[38, 24, 24, 22, 22, 22, 20, 18],
                small=True,
            )

        # Summary P&L
        pdf.sub_title("P&L Summary")
        total_bonus = _safe(rev.get("total_bonus", 0))
        net_incl_bonus = _safe(rev.get("total_net_incl_bonus", total_net))
        total_exp_s = _safe(exp_s.get("total", 0))
        net_farm = _safe(bot.get("net_farm_income", net_pos))

        pdf.data_table(
            ["Item", "Amount (KES)", "Notes"],
            [
                ["Gross Revenue",         _kes(rev.get("total_gross")),          ""],
                ["  Factory Deductions",  f"- {_kes(rev.get('total_deductions'))}", ""],
                ["Net Revenue",           _kes(rev.get("total_net")),            ""],
                ["  Auction Bonuses",     _kes(total_bonus),                     "Confirmed only"],
                ["Total Revenue incl Bonus", _kes(net_incl_bonus),              ""],
                ["  Wages & Labour",      f"- {_kes(exp_s.get('by_category', {}).get('wages', 0))}",  ""],
                ["  Pruning Costs",       f"- {_kes(exp_s.get('by_category', {}).get('pruning', 0))}", ""],
                ["  Input Costs",         f"- {_kes(exp_s.get('by_category', {}).get('inputs', 0))}", ""],
                ["  Other Expenses",      f"- {_kes(total_exp_s - _safe(exp_s.get('by_category', {}).get('wages', 0)) - _safe(exp_s.get('by_category', {}).get('pruning', 0)) - _safe(exp_s.get('by_category', {}).get('inputs', 0)))}", ""],
                ["TOTAL EXPENSES",        _kes(total_exp_s),                    ""],
                ["NET FARM INCOME",       _kes(net_farm),                       "Profit or Loss"],
            ],
            col_widths=[75, 60, 45],
        )

        # Key ratios
        pdf.sub_title("Financial Ratios")
        pdf.kpi_row([
            ("Gross Margin", _pct(ratios_s.get("gross_profit_margin", {}).get("value"))),
            ("Net Margin", _pct(ratios_s.get("net_profit_margin", {}).get("value"))),
            ("Deduction Rate", _pct(ratios_s.get("deduction_ratio", {}).get("value"))),
            ("Expense Rate", _pct(ratios_s.get("operating_expense_ratio", {}).get("value"))),
            ("Cost/kg", f"KES {bot.get('cost_per_kg', 0):.2f}"),
            ("Bonus/kg", f"KES {bot.get('bonus_per_kg', 0):.4f}"),
        ])

    # ══════════════════════════════════════════════════════════════════════════
    # 5. CASH FLOW ANALYSIS
    # ══════════════════════════════════════════════════════════════════════════
    pdf.section_title("5. Cash Flow Analysis", new_page=True)

    cf_summary = cash_flow.get("summary", {})
    pdf.kpi_row([
        ("Total Inflows", _kes(cf_summary.get("total_inflows"))),
        ("Total Outflows", _kes(cf_summary.get("total_outflows"))),
        ("Net Position", _kes(cf_summary.get("net_position")),
         (200,245,200) if _safe(cf_summary.get("net_position", 0)) >= 0 else (255,220,220)),
        ("Avg Monthly Net", _kes(cf_summary.get("avg_monthly_net"))),
    ])

    tight = cf_summary.get("tight_months", [])
    if tight:
        pdf.text_block(f"Months with negative cash flow: {', '.join(tight)} ({len(tight)} months)")

    pdf.sub_title("Monthly Cash Flow")
    cf_monthly = cash_flow.get("monthly", [])
    pdf.data_table(
        ["Month", "Inflows", "Op Expenses", "Input Purchases", "Net Cash Flow", "Running Balance"],
        [[m["month"], _kes(m["inflows"]), _kes(m["operational_expenses"]),
          _kes(m["input_purchases"]), _kes(m["net_cash_flow"]),
          _kes(m["running_balance"])]
         for m in cf_monthly],
        col_widths=[22, 32, 30, 30, 30, 36],
        small=True,
    )

    pdf.sub_title("Seasonal Cash Flow Pattern")
    seasonal_cf = cash_flow.get("seasonal_pattern", [])
    pdf.data_table(
        ["Month", "Avg Net Cash Flow"],
        [[s["month_name"], _kes(s["avg_net_cash_flow"])] for s in seasonal_cf],
        col_widths=[60, 120],
    )

    # ══════════════════════════════════════════════════════════════════════════
    # 6. FACTORY COMPARISON
    # ══════════════════════════════════════════════════════════════════════════
    pdf.section_title("6. Factory Comparison", new_page=True)

    facs = fac_cmp.get("factories", [])
    if facs:
        pdf.data_table(
            ["Factory", "Total kg", "Gross", "Net Income", "Deductions", "Ded %", "Net/kg", "Volume Share", "Ded Trend"],
            [[f["factory"], _kg(f["kilos"]), _kes(f["total_gross"]), _kes(f["total_net"]),
              _kes(f["total_deductions"]), _pct(f["deduction_ratio"]),
              f"KES {f['net_price_per_kg']:.2f}", _pct(f["volume_share"]),
              f.get("deduction_trend_label", "-")]
             for f in facs],
            col_widths=[40, 20, 24, 24, 22, 16, 20, 18, 16],
            small=True,
        )

        # Per-factory deduction breakdown
        for fac in facs:
            ded_bkd = fac.get("deduction_breakdown", {})
            if ded_bkd:
                pdf.sub_title(f"  {fac['factory']} - Deduction Breakdown")
                pdf.data_table(
                    ["Deduction Type", "Total Amount"],
                    [[name, _kes(amt)] for name, amt in ded_bkd.items()],
                    col_widths=[120, 60],
                    small=True,
                )

        # Factory share visualization (text bar)
        pdf.sub_title("Volume Share")
        pdf.set_font("Helvetica", "", 8)
        for fac in facs:
            pct = fac["volume_share"]
            bar_len = int(pct * 1.4)
            pdf.set_text_color(80, 80, 80)
            pdf.cell(50, 5, f" {fac['factory']}")
            pdf.set_fill_color(*FarmReport.BRAND)
            pdf.rect(65, pdf.get_y() + 1, bar_len, 3, style="F")
            pdf.set_text_color(*FarmReport.BRAND)
            pdf.set_xy(65 + bar_len + 2, pdf.get_y())
            pdf.cell(30, 5, f"{pct:.1f}%")
            pdf.ln(5)
        pdf.ln(2)

    # ══════════════════════════════════════════════════════════════════════════
    # 7. FIELD PERFORMANCE
    # ══════════════════════════════════════════════════════════════════════════
    # ── Production section gate (7) ──────────────────────────────────────────
    pdf = _pdf_real if _show(report_type, "production") else _null
    pdf.section_title("7. Field Performance", new_page=True)

    fields_data = fld_perf.get("fields", [])
    if fields_data:
        pdf.data_table(
            ["Rank", "Field", "Acreage", "Total kg", "kg/Acre", "Trend", "Input kg/Ac", "Input Cost", "Last Activity"],
            [[str(f["rank"]), f["field_name"], f"{f['acreage']:.2f} ac",
              _kg(f["total_kilos"]), _num(f["yield_per_acre"], 1),
              f["trend_direction"],
              _num(f["input_intensity_kg_per_acre"], 1),
              _kes(f["input_cost"]),
              f"{f['activity_gap_days']}d ago" if f["activity_gap_days"] is not None else "-"]
             for f in fields_data],
            col_widths=[12, 32, 18, 20, 18, 18, 18, 24, 20],
            small=True,
        )

        top = fields_data[0]
        bottom = fields_data[-1] if len(fields_data) > 1 else None
        pdf.text_block(
            f"Top performing field: {top['field_name']} ({top['yield_per_acre']:.1f} kg/acre)"
            + (f"   |   Lowest: {bottom['field_name']} ({bottom['yield_per_acre']:.1f} kg/acre)" if bottom else "")
        )

        # Monthly series per field (compact)
        for fld in fields_data:
            if fld["monthly_series"]:
                pdf.sub_title(f"  {fld['field_name']} - Monthly Yield")
                pdf.data_table(
                    ["Month", "kg"],
                    [[m["month"], _kg(m["kilos"])] for m in fld["monthly_series"]],
                    col_widths=[60, 120],
                    small=True,
                )

    # ══════════════════════════════════════════════════════════════════════════
    # 8. EFFICIENCY RATIOS
    # ══════════════════════════════════════════════════════════════════════════
    # ── Financial + Credit section gate (8) ─────────────────────────────────
    pdf = _pdf_real if _show(report_type, "financial", "credit") else _null
    pdf.section_title("8. Efficiency Ratios", new_page=True)

    eff_inputs = eff.get("inputs", {})
    eff_ratios = eff.get("ratios", {})

    pdf.kpi_row([
        ("Gross Income", _kes(eff_inputs.get("gross_income"))),
        ("Net Income", _kes(eff_inputs.get("net_income"))),
        ("Total Operating", _kes(eff_inputs.get("total_operating"))),
        ("Net Farm Income", _kes(eff_inputs.get("net_farm_income")),
         (200,245,200) if _safe(eff_inputs.get("net_farm_income", 0)) >= 0 else (255,220,220)),
        ("Inventory Value", _kes(eff_inputs.get("inventory_value"))),
    ])

    ratio_rows = []
    for key, label, benchmark in [
        ("operating_expense_ratio", "Operating Expense Ratio", "< 60% strong, > 80% weak"),
        ("labour_expense_ratio",    "Labour Expense Ratio",    "< 30% strong, > 45% weak"),
        ("input_expense_ratio",     "Input Expense Ratio",     "< 15% strong, > 25% investigate"),
        ("deduction_expense_ratio", "Deduction Ratio",         "< 20% normal"),
        ("net_income_ratio",        "Net Income Ratio",        "> 20% strong, < 5% weak"),
        ("asset_turnover_ratio",    "Asset Turnover",          "Higher = more efficient"),
    ]:
        r = eff_ratios.get(key, {})
        if r.get("value") is not None:
            ratio_rows.append([label, f"{float(r['value']):.2f}%",
                               pdf.signal_badge(r.get("signal", "")), benchmark])
    pdf.data_table(
        ["Ratio", "Value", "Signal", "Benchmark"],
        ratio_rows,
        col_widths=[65, 25, 20, 70],
    )

    # Expense breakdown
    pdf.sub_title("Expense Breakdown")
    exp_items = [
        ("Wages & Labour",  eff_inputs.get("wage_costs", 0)),
        ("Input Costs",     eff_inputs.get("input_costs", 0)),
        ("Pruning Costs",   eff_inputs.get("pruning_costs", 0)),
        ("Other Costs",     eff_inputs.get("other_costs", 0)),
        ("Factory Deductions", eff_inputs.get("total_deductions", 0)),
    ]
    pdf.data_table(
        ["Category", "Amount", "Share of Gross Income"],
        [[name, _kes(val), _pct(val / _safe(eff_inputs.get("gross_income", 1)) * 100)]
         for name, val in exp_items if _safe(val) > 0],
        col_widths=[80, 55, 45],
    )

    # ══════════════════════════════════════════════════════════════════════════
    # 9. BONUS PAYMENTS
    # ══════════════════════════════════════════════════════════════════════════
    # ── Financial section gate (9) ───────────────────────────────────────────
    pdf = _pdf_real if _show(report_type, "financial") else _null
    pdf.section_title("9. Auction Bonus Payments", new_page=True)

    bonuses = stats_["bonuses"]
    pdf.text_block(
        "Factory auction bonuses are paid when the auction price exceeds the standard price. "
        "Bonus = total kg delivered in period x bonus price/kg declared by factory. "
        "Only confirmed bonuses are included in income totals."
    )

    if bonuses:
        total_confirmed_bonus = sum(b["total_bonus"] for b in bonuses if b["status"] == "confirmed")
        total_pending_bonus   = sum(b["total_bonus"] for b in bonuses if b["status"] == "pending")
        pdf.kpi_row([
            ("Confirmed Bonuses", _kes(total_confirmed_bonus)),
            ("Pending Bonuses", _kes(total_pending_bonus)),
            ("Total Bonus Records", str(len(bonuses))),
        ])
        pdf.data_table(
            ["Factory", "Period", "Price/kg", "Total kg", "Bonus Amount", "Status"],
            [[b["factory"], b["period"], f"KES {b['price_per_kg']:.4f}",
              _kg(b["kilos"]), _kes(b["total_bonus"]), b["status"].upper()]
             for b in bonuses],
            col_widths=[40, 55, 22, 20, 30, 23],
        )
    else:
        pdf.text_block("No bonus payment records found for this period.")

    # ══════════════════════════════════════════════════════════════════════════
    # 10. STATISTICAL ANALYSIS
    # ══════════════════════════════════════════════════════════════════════════
    # ── Production section gate (10) ─────────────────────────────────────────
    pdf = _pdf_real if _show(report_type, "production") else _null
    pdf.section_title("10. Statistical Analysis", new_page=True)

    # Factory and field contribution
    pdf.sub_title("Factory Contribution (Delivery Volume)")
    pdf.data_table(
        ["Factory", "Total kg", "Share"],
        [[f["factory"], _kg(f["kilos"]), _pct(f["pct"])] for f in stats_["factory_share"]],
        col_widths=[95, 55, 30],
    )

    pdf.sub_title("Field Contribution (Delivery Allocation)")
    pdf.data_table(
        ["Field", "Total kg Allocated", "Share"],
        [[f["field"], _kg(f["kilos"]), _pct(f["pct"])] for f in stats_["field_share"]],
        col_widths=[95, 55, 30],
    )

    # Correlation
    corr = stats_["correlation"]
    if corr:
        pdf.sub_title("Yield-Income Correlation")
        pdf.kpi_row([
            ("Pearson r", f"{corr['r']:.3f}"),
            ("Strength", corr["strength"].capitalize()),
            ("Significant", "Yes" if corr["significant"] else "No"),
        ])
        pdf.text_block(
            f"The correlation between monthly yield (kg) and monthly income (KES) is "
            f"{corr['strength']} (r = {corr['r']:.3f}). "
            + ("This is statistically significant - yield is a reliable predictor of income in this period."
               if corr["significant"] else
               "This is not statistically significant - other factors (price changes, deductions) affect income independently of yield.")
        )

    # ══════════════════════════════════════════════════════════════════════════
    # 11. CREDIT SUMMARY (SACCO/MFI READY)
    # ══════════════════════════════════════════════════════════════════════════
    # ── Credit section gate (11) ─────────────────────────────────────────────
    pdf = _pdf_real if _show(report_type, "credit") else _null
    pdf.section_title("11. Credit Summary (Last 12 Months)", new_page=True)

    pdf.text_block(
        "This section provides a lender-ready snapshot of farm financial health "
        "for SACCO, MFI, or bank evaluation purposes."
    )

    farm_info = credit.get("farm", {})
    inc_sum = credit.get("income_summary", {})
    exp_sum = credit.get("expense_summary", {})
    profit  = credit.get("profitability", {})
    stab    = credit.get("stability", {})
    assets  = credit.get("assets", {})
    scorecard = credit.get("scorecard", {})

    pdf.kpi_row([
        ("Fields", str(farm_info.get("num_fields", 0))),
        ("Total Acreage", f"{farm_info.get('total_acreage', 0):.2f} ac"),
        ("Factories", str(farm_info.get("num_factories", 0))),
        ("Largest Factory Share", _pct(farm_info.get("largest_factory_share"))),
    ])
    pdf.kpi_row([
        ("Total Gross (12mo)", _kes(inc_sum.get("total_gross"))),
        ("Total Net (12mo)", _kes(inc_sum.get("total_net"))),
        ("Total Expenses (12mo)", _kes(exp_sum.get("total_expenses"))),
        ("Net Farm Income (12mo)", _kes(profit.get("total_net_farm_income")),
         (200,245,200) if _safe(profit.get("total_net_farm_income", 0)) >= 0 else (255,220,220)),
        ("Avg Monthly Income", _kes(inc_sum.get("avg_monthly_income"))),
        ("Avg Monthly Surplus", _kes(profit.get("avg_monthly_surplus"))),
    ])

    pdf.sub_title("Financial Scorecard")
    sc_rows = []
    for key, label in [
        ("net_profit_margin",       "Net Profit Margin"),
        ("operating_expense_ratio", "Operating Expense Ratio"),
        ("income_stability_cv",     "Income Stability (CV - lower is better)"),
        ("production_stability_cv", "Production Stability (CV - lower is better)"),
        ("deduction_ratio",         "Factory Deduction Ratio"),
        ("factory_diversification", "Factory Diversification (# factories)"),
        ("data_coverage_months",    "Data Coverage (months)"),
        ("income_trend",            "Income Trend (KES/month)"),
    ]:
        entry = scorecard.get(key, {})
        val = entry.get("value")
        sig = entry.get("signal", "-")
        sc_rows.append([label, _num(val, 1) if val is not None else "-",
                        pdf.signal_badge(sig)])
    pdf.data_table(["Metric", "Value", "Signal"], sc_rows, col_widths=[120, 30, 30])

    pdf.sub_title("Stability Metrics")
    pdf.data_table(
        ["Metric", "Value"],
        [
            ["Income Coefficient of Variation", f"{stab.get('income_cv', 0):.1f}% (lower = more stable)"],
            ["Production CV", f"{stab.get('production_cv', 0):.1f}%"],
            ["Income Trend", f"KES {stab.get('income_trend_per_month', 0):+.0f}/month"],
            ["Inventory Asset Value", _kes(assets.get("inventory_value"))],
        ],
        col_widths=[110, 70],
    )

    # ══════════════════════════════════════════════════════════════════════════
    # 12. KEY OBSERVATIONS & RECOMMENDATIONS
    # ══════════════════════════════════════════════════════════════════════════
    # ── Observations always use real pdf ─────────────────────────────────────
    pdf = _pdf_real
    pdf.section_title("12. Key Observations & Recommendations", new_page=True)

    observations = []

    # Production
    if total_kg > 0:
        if all_monthly:
            best_month = max(all_monthly, key=lambda r: r["kilos"])
            observations.append(("Production", f"Best month: {best_month['month']} ({_kg(best_month['kilos'])}). "
                                 f"Total harvest for period: {_kg(total_kg)}."))

    # YoY
    if len(yearly) >= 2:
        last = yearly[-1]; prev = yearly[-2]
        chg = (last["kilos"] - prev["kilos"]) / prev["kilos"] * 100 if prev["kilos"] else 0
        observations.append(("Year-on-Year", f"{last['year']} vs {prev['year']}: "
                              f"{'up' if chg >= 0 else 'down'} {abs(chg):.1f}% "
                              f"({_kg(prev['kilos'])} -> {_kg(last['kilos'])})."))

    # Trend
    if trend and trend["significant"]:
        observations.append(("Yield Trend", f"Yield is {trend['direction'].lower()} at "
                              f"{abs(trend['slope_kg_per_month']):.2f} kg/month (statistically significant). "
                              + ("Positive trajectory - maintain current practices." if trend["direction"] == "Increasing"
                                 else "Action needed - review inputs, pruning schedule, and field conditions.")))

    # Profitability
    if net_pos > 0:
        margin = net_pos / total_gross * 100 if total_gross else 0
        observations.append(("Profitability", f"Farm is profitable: {_kes(net_pos)} net position ({margin:.1f}% margin)."))
    elif net_pos < 0:
        observations.append(("Profitability", f"Farm is operating at a loss: {_kes(abs(net_pos))} deficit. "
                              "Review and reduce highest expense category first."))

    # Factory comparison
    if len(facs) > 1:
        top_fac = facs[0]
        observations.append(("Factory", f"Best net price: {top_fac['factory']} at KES {top_fac['net_price_per_kg']:.2f}/kg. "
                              f"Consider directing more volume to highest-paying factory."))
        worst_ded = max(facs, key=lambda f: f["deduction_ratio"])
        observations.append(("Deductions", f"Highest deduction rate: {worst_ded['factory']} at {worst_ded['deduction_ratio']:.1f}%. "
                              "Verify these deductions match your factory statements."))

    # Cash flow
    if tight:
        observations.append(("Cash Flow", f"{len(tight)} months with negative cash flow: {', '.join(tight[:3])}. "
                              "Plan input purchases and expenses outside these months where possible."))

    # Bonuses
    confirmed_b = [b for b in bonuses if b["status"] == "confirmed"]
    if confirmed_b:
        tb = sum(b["total_bonus"] for b in confirmed_b)
        observations.append(("Bonuses", f"Confirmed auction bonuses total {_kes(tb)} from {len(confirmed_b)} period(s). "
                              "These are included in your income totals."))
    pending_b = [b for b in bonuses if b["status"] == "pending"]
    if pending_b:
        pb = sum(b["total_bonus"] for b in pending_b)
        observations.append(("Bonuses Pending", f"{len(pending_b)} bonus record(s) worth {_kes(pb)} still pending confirmation. "
                              "Review and confirm in the Payments tab."))

    # Field performance
    if fields_data:
        top = fields_data[0]
        if len(fields_data) > 1:
            bot = fields_data[-1]
            gap = top["yield_per_acre"] - bot["yield_per_acre"]
            if gap > 10:
                observations.append(("Fields", f"Yield gap between best ({top['field_name']}: "
                                     f"{top['yield_per_acre']:.1f} kg/ac) and lowest "
                                     f"({bot['field_name']}: {bot['yield_per_acre']:.1f} kg/ac) "
                                     f"is {gap:.1f} kg/acre. Investigate inputs and conditions on {bot['field_name']}."))

    # Stability
    inc_cv = _safe(stab.get("income_cv"))
    if inc_cv > 50:
        observations.append(("Income Stability", f"Income variability is high (CV = {inc_cv:.1f}%). "
                              "Consider delivering to multiple factories to reduce dependence on one buyer."))
    elif inc_cv < 25:
        observations.append(("Income Stability", f"Income is stable (CV = {inc_cv:.1f}%). "
                              "Good basis for loan applications."))

    if not observations:
        observations.append(("Data", "Insufficient data to generate specific observations. "
                              "Add more delivery and payment records for better insights."))

    pdf.set_font("Helvetica", "", 9)
    for topic, obs in observations:
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(*FarmReport.BRAND)
        pdf.cell(40, 6, f"  {topic}:")
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(40, 40, 40)
        pdf.multi_cell(0, 6, obs, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(1)

    # Disclaimer
    pdf.ln(4)
    pdf.set_draw_color(*FarmReport.BRAND)
    pdf.set_line_width(0.3)
    pdf.line(15, pdf.get_y(), 195, pdf.get_y())
    pdf.ln(3)
    pdf.set_font("Helvetica", "I", 7)
    pdf.set_text_color(140, 140, 140)
    pdf.multi_cell(0, 4,
        "DISCLAIMER: This report is generated automatically from your TeaChain records and reflects "
        "confirmed deliveries and payments only. Pending items are excluded from income and expense totals. "
        "Figures are for farm management purposes - consult your factory statements for official records. "
        "Report generated fresh from live database every time it is downloaded.",
        new_x=XPos.LMARGIN, new_y=YPos.NEXT,
    )

    return bytes(pdf.output())
