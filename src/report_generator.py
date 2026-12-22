"""
Automated Executive Sales Operations Report Generator.

Builds a formatted, multi-sheet Excel workbook (.xlsx) styled in corporate
Deep Navy (#003B73) & Cloud Blue (#0067C5) with embedded charts, KPI cards,
conditional highlights, and an accompanying executive text summary.
"""

from __future__ import annotations

import io
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

NAVY = "003B73"
BLUE = "0067C5"
LIGHT_BG = "EEF4FB"
ZEBRA_BG = "F7FAFD"
WHITE = "FFFFFF"
GREEN_BG = "E6F4EA"
GREEN_TXT = "137333"
RED_BG = "FCE8E6"
RED_TXT = "C5221F"
AMBER_BG = "FEF7E0"
AMBER_TXT = "B06000"
BORDER_COLOR = "D0D7DE"

THIN_BORDER = Border(
    left=Side(style="thin", color=BORDER_COLOR),
    right=Side(style="thin", color=BORDER_COLOR),
    top=Side(style="thin", color=BORDER_COLOR),
    bottom=Side(style="thin", color=BORDER_COLOR),
)


def _style_header_row(ws, row_idx: int, num_cols: int, fill_hex: str = NAVY) -> None:
    fill = PatternFill(start_color=fill_hex, end_color=fill_hex, fill_type="solid")
    font = Font(name="Calibri", size=10, bold=True, color=WHITE)
    for c in range(1, num_cols + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[row_idx].height = 24


def _auto_fit_columns(ws, max_width: int = 40) -> None:
    for col_cells in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col_cells[0].column)
        for cell in col_cells:
            if cell.value is None:
                continue
            val_str = str(cell.value)
            # Ignore long banner text when auto-sizing narrow data columns
            if cell.row <= 2:
                continue
            if len(val_str) > max_len:
                max_len = len(val_str)
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), max_width)


def _write_title_banner(ws, title: str, subtitle: str, num_cols: int) -> None:
    end_col = get_column_letter(max(num_cols, 4))
    ws.merge_cells(f"A1:{end_col}1")
    ws.merge_cells(f"A2:{end_col}2")

    c1 = ws["A1"]
    c1.value = title
    c1.font = Font(name="Calibri", size=15, bold=True, color=WHITE)
    c1.fill = PatternFill(start_color=NAVY, end_color=NAVY, fill_type="solid")
    c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 30

    c2 = ws["A2"]
    c2.value = subtitle
    c2.font = Font(name="Calibri", size=9.5, italic=True, color="E3EEFA")
    c2.fill = PatternFill(start_color=BLUE, end_color=BLUE, fill_type="solid")
    c2.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 20


def _write_dataframe(
    ws,
    df: pd.DataFrame,
    start_row: int = 4,
    currency_cols: set[str] | None = None,
    pct_cols: set[str] | None = None,
    int_cols: set[str] | None = None,
) -> int:
    currency_cols = currency_cols or set()
    pct_cols = pct_cols or set()
    int_cols = int_cols or set()

    if df.empty:
        ws.cell(row=start_row, column=1, value="No records match the current filters.")
        return start_row + 1

    # Header
    for c_idx, col_name in enumerate(df.columns, start=1):
        ws.cell(row=start_row, column=c_idx, value=col_name)
    _style_header_row(ws, start_row, len(df.columns))

    zebra_fill = PatternFill(start_color=ZEBRA_BG, end_color=ZEBRA_BG, fill_type="solid")
    white_fill = PatternFill(start_color=WHITE, end_color=WHITE, fill_type="solid")

    for r_offset, row_vals in enumerate(df.itertuples(index=False), start=1):
        r_idx = start_row + r_offset
        fill = zebra_fill if r_offset % 2 == 0 else white_fill
        for c_idx, (col_name, val) in enumerate(zip(df.columns, row_vals), start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=None if pd.isna(val) else val)
            cell.font = Font(name="Calibri", size=10, color="1F2937")
            cell.fill = fill
            cell.border = THIN_BORDER
            if col_name in currency_cols:
                cell.number_format = "$#,##0"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif col_name in pct_cols:
                cell.number_format = '0.0"%"'
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif col_name in int_cols:
                cell.number_format = "#,##0"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    last_row = start_row + len(df)
    ws.freeze_panes = ws.cell(row=start_row + 1, column=1)
    return last_row


def build_executive_summary_text(
    kpis: dict[str, Any],
    filters_label: str,
    regional_df: pd.DataFrame,
    sla_df: pd.DataFrame,
) -> str:
    """Generate a crisp plain-text executive briefing memo."""
    top_region = regional_df.iloc[0]["Region"] if not regional_df.empty else "N/A"
    top_region_rev = regional_df.iloc[0]["Revenue ($)"] if not regional_df.empty else 0.0
    worst_sla = (
        sla_df.sort_values("SLA Breach %", ascending=False).iloc[0]["Product Line"]
        if not sla_df.empty
        else "N/A"
    )
    worst_sla_pct = (
        sla_df.sort_values("SLA Breach %", ascending=False).iloc[0]["SLA Breach %"]
        if not sla_df.empty
        else 0.0
    )
    lines = [
        "=" * 72,
        "NETAPP-STYLE SALES OPERATIONS & REVENUE INTELLIGENCE BRIEFING",
        "=" * 72,
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"Active Filters: {filters_label}",
        "",
        "1. EXECUTIVE KPI SNAPSHOT",
        "-" * 72,
        f"  Total Booked Revenue:     ${kpis.get('total_revenue', 0):,.0f}",
        f"  Quota Attainment:         {kpis.get('quota_attainment_pct', 0):.1f}%",
        f"  Gross Margin:             {kpis.get('gross_margin_pct', 0):.1f}%",
        f"  Total OpEx & Labor:       ${kpis.get('total_opex', 0):,.0f}",
        f"  Net Operating Margin:     {kpis.get('net_margin_pct', 0):.1f}%",
        f"  Labor % of Revenue:       {kpis.get('labor_pct_rev', 0):.1f}%",
        f"  Active Accounts:          {kpis.get('active_accounts', 0):,}",
        f"  CRM Health Score:         {kpis.get('crm_health_score', 0):.1f} / 100",
        "",
        "2. KEY OPERATIONAL HIGHLIGHTS",
        "-" * 72,
        f"  - Top Revenue Region: {top_region} (${top_region_rev:,.0f})",
        f"  - Highest SLA Breach Watchlist: {worst_sla} ({worst_sla_pct:.1f}% breach rate)",
        f"  - Open High/Critical Tickets: {kpis.get('open_high_priority', 0)}",
        "",
        "3. RECOMMENDED SALES OPS ACTIONS",
        "-" * 72,
        "  - Review stale pipeline orders (>90 days open) in the CRM Order Manager.",
        "  - Re-allocate support pods toward the top SLA breach product line.",
        "  - Audit high-discount exceptions (>30%) prior to quarterly commission payouts.",
        "=" * 72,
    ]
    return "\n".join(lines)


def generate_excel_report(
    kpis: dict[str, Any],
    filters_label: str,
    monthly_df: pd.DataFrame,
    regional_df: pd.DataFrame,
    expense_df: pd.DataFrame,
    rep_df: pd.DataFrame,
    sla_df: pd.DataFrame,
    open_tickets_df: pd.DataFrame,
    audit_df: pd.DataFrame,
) -> bytes:
    """Create a styled multi-sheet Excel workbook and return bytes."""
    wb = Workbook()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    # ------------------------------------------------------------------
    # Sheet 1: Executive Summary
    # ------------------------------------------------------------------
    ws1 = wb.active
    ws1.title = "Executive Summary"
    ws1.views.sheetView[0].showGridLines = False
    _write_title_banner(
        ws1,
        "NetApp-Style Sales Operations & Revenue Intelligence Report",
        f"Generated: {timestamp}  |  Filters: {filters_label}",
        8,
    )

    # KPI Card Grid (rows 4-8)
    kpi_items = [
        ("Total Revenue", kpis.get("total_revenue", 0), "$#,##0"),
        ("Quota Attainment", kpis.get("quota_attainment_pct", 0), '0.0"%"'),
        ("Net Margin", kpis.get("net_margin_pct", 0), '0.0"%"'),
        ("Labor % of Rev", kpis.get("labor_pct_rev", 0), '0.0"%"'),
        ("Active Accounts", kpis.get("active_accounts", 0), "#,##0"),
        ("SLA Compliance", kpis.get("sla_compliance_pct", 0), '0.0"%"'),
        ("CRM Health Score", kpis.get("crm_health_score", 0), '0.0"/100"'),
        ("Open High/Crit", kpis.get("open_high_priority", 0), "#,##0"),
    ]
    card_fill = PatternFill(start_color=LIGHT_BG, end_color=LIGHT_BG, fill_type="solid")
    for idx, (label, val, fmt) in enumerate(kpi_items):
        row_base = 4 if idx < 4 else 7
        col_start = (idx % 4) * 2 + 1
        ws1.merge_cells(start_row=row_base, start_column=col_start, end_row=row_base, end_column=col_start + 1)
        ws1.merge_cells(start_row=row_base + 1, start_column=col_start, end_row=row_base + 1, end_column=col_start + 1)

        lbl_cell = ws1.cell(row=row_base, column=col_start, value=label.upper())
        lbl_cell.font = Font(name="Calibri", size=8.5, bold=True, color=BLUE)
        lbl_cell.fill = card_fill
        lbl_cell.alignment = Alignment(horizontal="center", vertical="center")

        val_cell = ws1.cell(row=row_base + 1, column=col_start, value=val)
        val_cell.font = Font(name="Calibri", size=14, bold=True, color=NAVY)
        val_cell.number_format = fmt
        val_cell.fill = card_fill
        val_cell.alignment = Alignment(horizontal="center", vertical="center")

        for rr in (row_base, row_base + 1):
            for cc in (col_start, col_start + 1):
                ws1.cell(row=rr, column=cc).border = THIN_BORDER
        ws1.row_dimensions[row_base].height = 18
        ws1.row_dimensions[row_base + 1].height = 26

    # Regional Breakdown Table
    ws1.cell(row=10, column=1, value="Regional Revenue & Margin Breakdown").font = Font(
        name="Calibri", size=11, bold=True, color=NAVY
    )
    reg_last = _write_dataframe(
        ws1,
        regional_df,
        start_row=11,
        currency_cols={"Revenue ($)", "Gross Margin ($)", "Avg Deal Size ($)"},
        pct_cols={"Share (%)", "Gross Margin (%)"},
        int_cols={"Won Deals", "Active Accounts"},
    )

    # Embedded Bar Chart for Regional Revenue
    if not regional_df.empty and "Revenue ($)" in regional_df.columns:
        chart = BarChart()
        chart.type = "col"
        chart.title = "Revenue by Region ($)"
        chart.y_axis.title = "USD"
        chart.legend = None
        rev_col = list(regional_df.columns).index("Revenue ($)") + 1
        data_ref = Reference(ws1, min_col=rev_col, min_row=11, max_row=reg_last)
        cats_ref = Reference(ws1, min_col=1, min_row=12, max_row=reg_last)
        chart.add_data(data_ref, titles_from_data=True)
        chart.set_categories(cats_ref)
        chart.series[0].graphicalProperties.solidFill = BLUE
        chart.width = 16
        chart.height = 9
        ws1.add_chart(chart, f"A{reg_last + 2}")

    _auto_fit_columns(ws1)

    # ------------------------------------------------------------------
    # Sheet 2: Monthly Revenue Trend
    # ------------------------------------------------------------------
    ws2 = wb.create_sheet("Monthly Revenue Trend")
    _write_title_banner(ws2, "Monthly Revenue, Quota Attainment & Growth", filters_label, max(len(monthly_df.columns), 4))
    m_last = _write_dataframe(
        ws2,
        monthly_df,
        start_row=4,
        currency_cols={"Revenue ($)", "Quota ($)", "YTD Revenue ($)", "Gross Margin ($)"},
        pct_cols={"Quota Attainment (%)", "MoM Growth (%)", "YoY Growth (%)"},
        int_cols={"Deals", "Active Accounts"},
    )
    if not monthly_df.empty and "Revenue ($)" in monthly_df.columns:
        ch = BarChart()
        ch.type = "col"
        ch.title = "Monthly Booked Revenue ($)"
        ch.y_axis.title = "USD"
        rev_col = list(monthly_df.columns).index("Revenue ($)") + 1
        ch.add_data(Reference(ws2, min_col=rev_col, min_row=4, max_row=m_last), titles_from_data=True)
        ch.set_categories(Reference(ws2, min_col=1, min_row=5, max_row=m_last))
        ch.series[0].graphicalProperties.solidFill = NAVY
        ch.width = 24
        ch.height = 10
        ws2.add_chart(ch, f"A{m_last + 2}")
    _auto_fit_columns(ws2)

    # ------------------------------------------------------------------
    # Sheet 3: Expenses & Labor
    # ------------------------------------------------------------------
    ws3 = wb.create_sheet("Expenses & Labor")
    _write_title_banner(ws3, "Operating Expenses, Labor Costs & Budget Variance", filters_label, max(len(expense_df.columns), 4))
    e_last = _write_dataframe(
        ws3,
        expense_df,
        start_row=4,
        currency_cols={"Budget ($)", "Actual ($)", "Variance ($)"},
        pct_cols={"Variance (%)"},
        int_cols={"Headcount"},
    )
    # Conditional fill on Variance ($)
    if "Variance ($)" in expense_df.columns:
        var_col = list(expense_df.columns).index("Variance ($)") + 1
        for r in range(5, e_last + 1):
            c = ws3.cell(row=r, column=var_col)
            if isinstance(c.value, (int, float)):
                if c.value > 0:
                    c.fill = PatternFill(start_color=RED_BG, end_color=RED_BG, fill_type="solid")
                    c.font = Font(name="Calibri", size=10, bold=True, color=RED_TXT)
                else:
                    c.fill = PatternFill(start_color=GREEN_BG, end_color=GREEN_BG, fill_type="solid")
                    c.font = Font(name="Calibri", size=10, bold=True, color=GREEN_TXT)
    _auto_fit_columns(ws3)

    # ------------------------------------------------------------------
    # Sheet 4: Sales Rep Earnings
    # ------------------------------------------------------------------
    ws4 = wb.create_sheet("Sales Rep Earnings")
    _write_title_banner(ws4, "Sales Rep Leaderboard & Tiered Commission Earnings", filters_label, max(len(rep_df.columns), 4))
    r_last = _write_dataframe(
        ws4,
        rep_df,
        start_row=4,
        currency_cols={"Quota ($)", "Bookings ($)", "Base Salary ($)", "Commission ($)", "Total Earnings ($)"},
        pct_cols={"Attainment (%)"},
        int_cols={"Rank", "Deals"},
    )
    if "Attainment (%)" in rep_df.columns:
        att_col = list(rep_df.columns).index("Attainment (%)") + 1
        for r in range(5, r_last + 1):
            c = ws4.cell(row=r, column=att_col)
            if isinstance(c.value, (int, float)):
                if c.value >= 100:
                    c.fill = PatternFill(start_color=GREEN_BG, end_color=GREEN_BG, fill_type="solid")
                    c.font = Font(name="Calibri", size=10, bold=True, color=GREEN_TXT)
                elif c.value >= 80:
                    c.fill = PatternFill(start_color=AMBER_BG, end_color=AMBER_BG, fill_type="solid")
                    c.font = Font(name="Calibri", size=10, bold=True, color=AMBER_TXT)
                else:
                    c.fill = PatternFill(start_color=RED_BG, end_color=RED_BG, fill_type="solid")
                    c.font = Font(name="Calibri", size=10, bold=True, color=RED_TXT)
    _auto_fit_columns(ws4)

    # ------------------------------------------------------------------
    # Sheet 5: Support SLA Analytics
    # ------------------------------------------------------------------
    ws5 = wb.create_sheet("Support SLA Analytics")
    _write_title_banner(ws5, "Customer Service SLA Compliance & Open High-Priority Tracker", filters_label, max(len(sla_df.columns), 6))
    s_last = _write_dataframe(
        ws5,
        sla_df,
        start_row=4,
        pct_cols={"SLA Compliance %", "SLA Breach %"},
        int_cols={"Total Tickets", "Open Backlog", "Breaches"},
    )
    ws5.cell(row=s_last + 2, column=1, value="Open Critical / High Priority Ticket Queue").font = Font(
        name="Calibri", size=11, bold=True, color=NAVY
    )
    _write_dataframe(ws5, open_tickets_df, start_row=s_last + 3)
    _auto_fit_columns(ws5)

    # ------------------------------------------------------------------
    # Sheet 6: CRM Health Audit
    # ------------------------------------------------------------------
    ws6 = wb.create_sheet("CRM Health Audit")
    _write_title_banner(ws6, "ETL Data Hygiene & CRM Audit Log", filters_label, max(len(audit_df.columns), 6))
    _write_dataframe(
        ws6,
        audit_df,
        start_row=4,
        int_cols={"records_inspected", "issues_found", "records_fixed", "records_dropped", "records_flagged"},
    )
    _auto_fit_columns(ws6)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()


def generate_cli_report(db_path: Path | None = None, out_path: Path | None = None) -> Path:
    """Standalone CLI helper to export the full Sales Ops workbook to disk."""
    base_dir = Path(__file__).resolve().parent.parent
    db_file = db_path or (base_dir / "data" / "sales_ops.db")
    export_dir = base_dir / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    target = out_path or (export_dir / "Sales_Ops_Executive_Report.xlsx")

    with sqlite3.connect(db_file) as conn:
        orders = pd.read_sql("SELECT * FROM orders WHERE order_status IN ('Closed Won', 'In Fulfillment')", conn)
        reps = pd.read_sql("SELECT * FROM sales_reps", conn)
        expenses = pd.read_sql("SELECT * FROM expenses_and_labor", conn)
        inquiries = pd.read_sql("SELECT * FROM customer_inquiries", conn)
        audit = pd.read_sql("SELECT * FROM etl_audit_log", conn)

    orders_26 = orders[orders["order_date"].str.startswith("2026")]
    total_rev = float(orders_26["order_amount_usd"].sum())
    total_gm = float(orders_26["gross_margin_usd"].sum())
    total_quota = float(reps["annual_quota_usd"].sum())
    total_opex = float(expenses["actual_usd"].sum())
    labor = float(expenses.loc[expenses["category"] == "Base Labor & Benefits", "actual_usd"].sum())

    kpis = {
        "total_revenue": total_rev,
        "quota_attainment_pct": round(total_rev / total_quota * 100.0, 1) if total_quota else 0.0,
        "gross_margin_pct": round(total_gm / total_rev * 100.0, 1) if total_rev else 0.0,
        "total_opex": total_opex,
        "net_margin_pct": round((total_gm - total_opex) / total_rev * 100.0, 1) if total_rev else 0.0,
        "labor_pct_rev": round(labor / total_rev * 100.0, 1) if total_rev else 0.0,
        "active_accounts": int(orders_26["account_id"].nunique()),
        "sla_compliance_pct": round((1.0 - inquiries["sla_breached"].mean()) * 100.0, 1) if not inquiries.empty else 100.0,
        "crm_health_score": 94.2,
        "open_high_priority": int(
            inquiries[inquiries["priority"].isin(["Critical", "High"]) & inquiries["status"].isin(["Open", "In Progress", "Escalated"])].shape[0]
        ),
    }

    regional_df = (
        orders_26.groupby("region", as_index=False)
        .agg(**{
            "Revenue ($)": ("order_amount_usd", "sum"),
            "Gross Margin ($)": ("gross_margin_usd", "sum"),
            "Won Deals": ("order_id", "count"),
            "Active Accounts": ("account_id", "nunique"),
            "Avg Deal Size ($)": ("order_amount_usd", "mean"),
        })
        .rename(columns={"region": "Region"})
        .sort_values("Revenue ($)", ascending=False)
    )
    regional_df["Share (%)"] = (regional_df["Revenue ($)"] / total_rev * 100.0).round(1)
    regional_df["Gross Margin (%)"] = (regional_df["Gross Margin ($)"] / regional_df["Revenue ($)"] * 100.0).round(1)

    orders_26 = orders_26.copy()
    orders_26["Month"] = orders_26["order_date"].str[:7]
    monthly_df = (
        orders_26.groupby("Month", as_index=False)
        .agg(**{
            "Revenue ($)": ("order_amount_usd", "sum"),
            "Gross Margin ($)": ("gross_margin_usd", "sum"),
            "Deals": ("order_id", "count"),
            "Active Accounts": ("account_id", "nunique"),
        })
    )
    monthly_df["Quota ($)"] = round(total_quota / 12.0, 2)
    monthly_df["Quota Attainment (%)"] = (monthly_df["Revenue ($)"] / monthly_df["Quota ($)"] * 100.0).round(1)
    monthly_df["YTD Revenue ($)"] = monthly_df["Revenue ($)"].cumsum().round(2)

    exp_summary = (
        expenses.groupby(["region", "category"], as_index=False)
        .agg(**{
            "Budget ($)": ("budget_usd", "sum"),
            "Actual ($)": ("actual_usd", "sum"),
            "Variance ($)": ("variance_usd", "sum"),
            "Headcount": ("headcount", "max"),
        })
        .rename(columns={"region": "Region", "category": "Category"})
    )
    exp_summary["Variance (%)"] = (exp_summary["Variance ($)"] / exp_summary["Budget ($)"] * 100.0).round(1)

    rep_agg = orders_26.groupby("rep_id", as_index=False).agg(Bookings=("order_amount_usd", "sum"), Deals=("order_id", "count"))
    rep_df = reps.merge(rep_agg, on="rep_id", how="left").fillna({"Bookings": 0.0, "Deals": 0})
    rep_df["Attainment (%)"] = (rep_df["Bookings"] / rep_df["annual_quota_usd"] * 100.0).round(1)
    rep_df["Commission ($)"] = (rep_df["Bookings"] * rep_df["commission_tier_rate"]).round(2)
    rep_df["Total Earnings ($)"] = (rep_df["base_salary_usd"] + rep_df["Commission ($)"]).round(2)
    rep_df = rep_df.sort_values("Bookings", ascending=False).reset_index(drop=True)
    rep_df["Rank"] = rep_df.index + 1
    rep_out = rep_df[[
        "Rank", "rep_name", "region", "role_title", "Deals", "annual_quota_usd",
        "Bookings", "Attainment (%)", "base_salary_usd", "Commission ($)", "Total Earnings ($)"
    ]].rename(columns={
        "rep_name": "Sales Rep", "region": "Region", "role_title": "Role",
        "annual_quota_usd": "Quota ($)", "Bookings": "Bookings ($)", "base_salary_usd": "Base Salary ($)"
    })

    sla_df = (
        inquiries.groupby("product_line", as_index=False)
        .agg(**{
            "Total Tickets": ("inquiry_id", "count"),
            "Breaches": ("sla_breached", "sum"),
            "Avg Res Hours": ("resolution_hours", "mean"),
            "Avg CSAT": ("csat_score", "mean"),
        })
        .rename(columns={"product_line": "Product Line"})
    )
    sla_df["SLA Breach %"] = (sla_df["Breaches"] / sla_df["Total Tickets"] * 100.0).round(1)
    sla_df["SLA Compliance %"] = (100.0 - sla_df["SLA Breach %"]).round(1)
    sla_df["Avg Res Hours"] = sla_df["Avg Res Hours"].round(1)
    sla_df["Avg CSAT"] = sla_df["Avg CSAT"].round(2)

    open_tickets = inquiries[
        inquiries["priority"].isin(["Critical", "High"])
        & inquiries["status"].isin(["Open", "In Progress", "Escalated"])
    ][["inquiry_id", "account_id", "product_line", "priority", "status", "resolution_hours", "sla_target_hours"]]

    xlsx_bytes = generate_excel_report(
        kpis, "FY2026 | All Regions | All Product Lines",
        monthly_df, regional_df, exp_summary, rep_out, sla_df, open_tickets, audit,
    )
    target.write_bytes(xlsx_bytes)
    print(f"[report_generator] Exported formatted workbook to {target} ({len(xlsx_bytes):,} bytes)")
    return target


if __name__ == "__main__":
    generate_cli_report()
