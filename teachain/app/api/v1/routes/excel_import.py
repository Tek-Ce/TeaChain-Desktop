"""Excel import — historical deliveries and payments from a standardised template."""
import io
from datetime import date
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.models.factory import Factory
from app.models.field import Field
from app.models.delivery import Delivery, DeliveryAllocation
from app.models.payment import Payment
from app.models.expense import Expense
from app.api.v1.routes.settings import get_effective_rate

router = APIRouter()

LABOUR_RATE = Decimal("9.00")  # KES per KG — default fallback
MONTH_NAMES = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
               "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]

# Styles
_H_FILL = PatternFill("solid", fgColor="1B5E20")   # dark green header
_F_FILL = PatternFill("solid", fgColor="2E7D32")   # medium green factory row
_M_FILL = PatternFill("solid", fgColor="F1F8E9")   # light green month rows
_H_FONT = Font(color="FFFFFF", bold=True, size=10)
_B_FONT = Font(bold=True, size=10)
_THIN   = Border(
    left=Side(style="thin", color="BDBDBD"),
    right=Side(style="thin", color="BDBDBD"),
    top=Side(style="thin", color="BDBDBD"),
    bottom=Side(style="thin", color="BDBDBD"),
)
_CENTER = Alignment(horizontal="center", vertical="center")
_RIGHT  = Alignment(horizontal="right", vertical="center")


def _hdr(ws, row, col, value, fill=None, font=None, align=None):
    c = ws.cell(row=row, column=col, value=value)
    if fill:  c.fill  = fill
    if font:  c.font  = font
    if align: c.alignment = align
    c.border = _THIN
    return c

def _data(ws, row, col, value="", fmt=None):
    c = ws.cell(row=row, column=col, value=value)
    c.border = _THIN
    c.alignment = _RIGHT
    if fmt: c.number_format = fmt
    return c


# ---------------------------------------------------------------------------
# Template download
# ---------------------------------------------------------------------------

@router.get("/template")
async def download_template(
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    """Return a pre-filled Excel template with the farmer's factories and fields."""
    factories_res = await db.execute(
        select(Factory).where(Factory.farmer_id == farmer.id, Factory.is_active == True)
    )
    factories = factories_res.scalars().all()

    fields_res = await db.execute(
        select(Field).where(Field.farmer_id == farmer.id, Field.is_active == True)
    )
    fields = fields_res.scalars().all()

    wb = _build_template(factories, fields)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=teachain_import_template.xlsx"},
    )


def _build_template(factories, fields):
    """
    Layout — Deliveries sheet (matrix):

        A1 = "YEAR"  B1 = 2025
        Row 2 = factory headers (merged across their fields)
        Row 3 = "Month" | field1 | field2 | ... | field1 | field2 | ...
        Rows 4-15 = JAN-DEC data rows

    Layout — Payments sheet (simple table):

        A1 = "YEAR"  B1 = 2025
        Row 2 = "Month" | factory1 | factory2 | ...
        Rows 3-14 = JAN-DEC data rows
    """
    wb = openpyxl.Workbook()
    nf = len(fields)
    nfac = len(factories)

    # ── Deliveries sheet ──────────────────────────────────────────────────
    ws = wb.active
    ws.title = "Deliveries"
    ws.freeze_panes = "B4"

    # Row 1 — year
    ws["A1"] = "YEAR"
    ws["A1"].font = _B_FONT
    ws["B1"] = 2025
    ws["B1"].font = Font(bold=True, color="1B5E20", size=12)
    ws["C1"] = "← Enter the year for this data"
    ws["C1"].font = Font(italic=True, color="9E9E9E", size=9)
    ws.row_dimensions[1].height = 18

    # Row 2 — factory headers (each spans nf columns)
    ws.cell(row=2, column=1, value="").border = _THIN  # month label corner
    col = 2
    for factory in factories:
        end_col = col + nf - 1
        _hdr(ws, 2, col, factory.name, fill=_F_FILL, font=_H_FONT, align=_CENTER)
        if nf > 1:
            ws.merge_cells(start_row=2, start_column=col, end_row=2, end_column=end_col)
            # border cells covered by merge
            for c in range(col + 1, end_col + 1):
                ws.cell(row=2, column=c).border = _THIN
        col += nf
    ws.row_dimensions[2].height = 20

    # Row 3 — field sub-headers
    _hdr(ws, 3, 1, "Month", fill=_H_FILL, font=_H_FONT, align=_CENTER)
    col = 2
    for _ in factories:
        for field in fields:
            _hdr(ws, 3, col, field.name, fill=_H_FILL, font=_H_FONT, align=_CENTER)
            col += 1
    ws.row_dimensions[3].height = 18

    # Rows 4-15 — months
    for i, month_name in enumerate(MONTH_NAMES):
        r = 4 + i
        _hdr(ws, r, 1, month_name, fill=_M_FILL, font=_B_FONT, align=_CENTER)
        for col in range(2, 2 + nfac * nf):
            _data(ws, r, col, 0, fmt="0.00")
        ws.row_dimensions[r].height = 16

    # Column widths
    ws.column_dimensions["A"].width = 8
    total_data_cols = nfac * nf
    for col in range(2, 2 + total_data_cols):
        from openpyxl.utils import get_column_letter
        ws.column_dimensions[get_column_letter(col)].width = 11

    # ── Payments sheet ────────────────────────────────────────────────────
    wp = wb.create_sheet("Payments")
    wp.freeze_panes = "B3"

    wp["A1"] = "YEAR"
    wp["A1"].font = _B_FONT
    wp["B1"] = "=Deliveries!B1"
    wp["B1"].font = Font(bold=True, color="1B5E20", size=12)
    wp["C1"] = "← Unit price (KES per KG) each factory paid that month"
    wp["C1"].font = Font(italic=True, color="9E9E9E", size=9)
    wp.row_dimensions[1].height = 18

    # Row 2 — headers
    _hdr(wp, 2, 1, "Month", fill=_H_FILL, font=_H_FONT, align=_CENTER)
    for i, factory in enumerate(factories):
        _hdr(wp, 2, 2 + i, factory.name, fill=_H_FILL, font=_H_FONT, align=_CENTER)
    wp.row_dimensions[2].height = 20

    # Rows 3-14 — months
    for i, month_name in enumerate(MONTH_NAMES):
        r = 3 + i
        _hdr(wp, r, 1, month_name, fill=_M_FILL, font=_B_FONT, align=_CENTER)
        for j in range(nfac):
            _data(wp, r, 2 + j, 0, fmt="0.00")
        wp.row_dimensions[r].height = 16

    wp.column_dimensions["A"].width = 8
    for i in range(nfac):
        from openpyxl.utils import get_column_letter
        wp.column_dimensions[get_column_letter(2 + i)].width = max(20, len(factories[i].name) + 4)

    return wb


# ---------------------------------------------------------------------------
# Upload & parse
# ---------------------------------------------------------------------------

@router.post("/excel")
async def import_excel(
    file: UploadFile = File(...),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    """Parse and import an Excel file using the TeaChain template format."""
    if not file.filename.endswith((".xlsx", ".xlsm")):
        raise HTTPException(status_code=400, detail="Only .xlsx files are supported")

    effective_labour_rate = await get_effective_rate(db, farmer.id)

    contents = await file.read()
    try:
        wb = openpyxl.load_workbook(io.BytesIO(contents), data_only=True)
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read Excel file. Ensure it is a valid .xlsx file.")

    if "Deliveries" not in wb.sheetnames:
        raise HTTPException(status_code=400, detail="Sheet 'Deliveries' not found. Use the TeaChain template.")
    if "Payments" not in wb.sheetnames:
        raise HTTPException(status_code=400, detail="Sheet 'Payments' not found. Use the TeaChain template.")

    # ── Load farmer's factories and fields ────────────────────────────────
    fac_res = await db.execute(
        select(Factory).where(Factory.farmer_id == farmer.id, Factory.is_active == True)
    )
    factory_map = {f.name.strip().upper(): f for f in fac_res.scalars().all()}

    field_res = await db.execute(
        select(Field).where(Field.farmer_id == farmer.id, Field.is_active == True)
    )
    field_map = {f.name.strip().upper(): f for f in field_res.scalars().all()}

    ws_d = wb["Deliveries"]
    ws_p = wb["Payments"]

    # ── Read year ─────────────────────────────────────────────────────────
    year_val = ws_d["B1"].value
    try:
        year = int(year_val)
        if year < 2000 or year > 2100:
            raise ValueError
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"Invalid year value '{year_val}' in cell B1 of Deliveries sheet.")

    # ── Build column map from matrix headers ──────────────────────────────
    # Row 2: factory names (merged — read first cell of each group)
    # Row 3: col 1 = "Month", col 2+ = field names cycling per factory
    # We build: col_index -> (factory_obj, field_obj)

    # Read all merged cell ranges to resolve factory name per column
    merged_ranges = {r.min_col: r for r in ws_d.merged_cells.ranges}

    factory_by_col: dict[int, object] = {}
    for col in range(2, ws_d.max_column + 1):
        raw = ws_d.cell(row=2, column=col).value
        if raw:
            name = str(raw).strip().upper()
            fac = factory_map.get(name)
            factory_by_col[col] = fac
        elif col - 1 in factory_by_col:
            factory_by_col[col] = factory_by_col[col - 1]

    col_map: dict[int, tuple] = {}  # col -> (factory, field)
    for col in range(2, ws_d.max_column + 1):
        field_name = ws_d.cell(row=3, column=col).value
        if not field_name:
            continue
        field = field_map.get(str(field_name).strip().upper())
        factory = factory_by_col.get(col)
        if factory and field:
            col_map[col] = (factory, field)

    # ── Parse Deliveries (matrix rows 4-15) ──────────────────────────────
    month_factory_kg: dict[tuple, Decimal] = {}
    month_total_kg: dict[int, Decimal] = {}
    deliveries_created = 0
    delivery_warnings = []

    for row_idx in range(4, 16):  # rows 4-15 = JAN-DEC
        month_val = ws_d.cell(row=row_idx, column=1).value
        if not month_val:
            continue
        month_str = str(month_val).strip().upper()
        if month_str in MONTH_NAMES:
            month = MONTH_NAMES.index(month_str) + 1
        else:
            try:
                month = int(month_val)
            except (TypeError, ValueError):
                continue
        if not 1 <= month <= 12:
            continue

        for col, (factory, field) in col_map.items():
            kg = _to_decimal(ws_d.cell(row=row_idx, column=col).value)
            if not kg:
                continue

            delivery_date = date(year, month, 15)
            delivery = Delivery(
                farmer_id=farmer.id,
                factory_id=factory.id,
                date=delivery_date,
                total_kilos=kg,
                source="import",
                is_allocated=True,
            )
            db.add(delivery)
            await db.flush()

            db.add(DeliveryAllocation(delivery_id=delivery.id, field_id=field.id, kilos=kg))

            key = (month, factory.id)
            month_factory_kg[key] = month_factory_kg.get(key, Decimal("0")) + kg
            month_total_kg[month] = month_total_kg.get(month, Decimal("0")) + kg
            deliveries_created += 1

    # ── Parse Payments (matrix: row 2 = factory headers, rows 3-14 = months)
    payments_created = 0
    payment_warnings = []

    # Build payments column map: col -> factory
    pay_col_map: dict[int, object] = {}
    for col in range(2, ws_p.max_column + 1):
        raw = ws_p.cell(row=2, column=col).value
        if raw:
            fac = factory_map.get(str(raw).strip().upper())
            if fac:
                pay_col_map[col] = fac

    for row_idx in range(3, 15):  # rows 3-14 = JAN-DEC
        month_val = ws_p.cell(row=row_idx, column=1).value
        if not month_val:
            continue
        month_str = str(month_val).strip().upper()
        if month_str in MONTH_NAMES:
            month = MONTH_NAMES.index(month_str) + 1
        else:
            try:
                month = int(month_val)
            except (TypeError, ValueError):
                continue
        if not 1 <= month <= 12:
            continue

        for col, factory in pay_col_map.items():
            unit_price = _to_decimal(ws_p.cell(row=row_idx, column=col).value)
            if not unit_price:
                continue

            total_kg = month_factory_kg.get((month, factory.id), Decimal("0"))
            if total_kg <= 0:
                payment_warnings.append(
                    f"{MONTH_NAMES[month-1]} {year} — {factory.name}: no deliveries found, payment skipped"
                )
                continue

            gross = (total_kg * unit_price).quantize(Decimal("0.01"))
            db.add(Payment(
                farmer_id=farmer.id,
                factory_id=factory.id,
                month=date(year, month, 1),
                gross_pay=gross,
                net_pay=gross,
                source="import",
                status="pending",
            ))
            payments_created += 1

    # ── Auto-create labour expenses ───────────────────────────────────────
    expenses_created = 0
    for month, total_kg in month_total_kg.items():
        labour_amount = (total_kg * effective_labour_rate).quantize(Decimal("0.01"))
        expense_date = date(year, month, 15)
        expense = Expense(
            farmer_id=farmer.id,
            category="wages",
            subcategory="labour",
            amount=labour_amount,
            description=f"Labour wages — {MONTH_NAMES[month-1]} {year} ({total_kg} KG × KES {effective_labour_rate}/KG)",
            date=expense_date,
            is_activity_linked=False,
        )
        db.add(expense)
        expenses_created += 1

    await db.commit()

    return {
        "status": "success",
        "data": {
            "year": year,
            "deliveries_created": deliveries_created,
            "payments_created": payments_created,
            "labour_expenses_created": expenses_created,
            "warnings": delivery_warnings + payment_warnings,
        },
        "message": (
            f"Imported {deliveries_created} deliveries, {payments_created} payments, "
            f"{expenses_created} labour expense records for {year}."
        ),
    }


def _to_decimal(val) -> Decimal | None:
    if val is None:
        return None
    try:
        d = Decimal(str(val))
        return d if d > 0 else None
    except InvalidOperation:
        return None
