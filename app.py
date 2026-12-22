"""
NetApp-Style Sales Operations & Revenue Intelligence Suite
Interactive Multi-Page Executive Dashboard (Streamlit + Plotly + SQLite)
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.report_generator import build_executive_summary_text, generate_excel_report

# ============================================================================
# Configuration & Corporate Theme Palette (Deep Navy & Cloud Blue)
# ============================================================================
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "sales_ops.db"

NAVY = "#003B73"
CLOUD_BLUE = "#0067C5"
SKY_BLUE = "#3D9BE9"
TEAL = "#008B8B"
SLATE = "#64748B"
AMBER = "#D97706"
CRIMSON = "#DC2626"
EMERALD = "#059669"

PARTNER_COLORS = {
    "AWS": "#F59E0B",
    "Azure": "#0067C5",
    "Google Cloud": "#10B981",
    "On-Prem / Hybrid": "#003B73",
}

REGION_COLORS = {
    "Americas": "#003B73",
    "EMEA": "#0067C5",
    "APAC": "#00A3E0",
}

TIER_COLORS = {
    "Super-Accelerator (1.50x)": EMERALD,
    "Accelerator (1.25x)": CLOUD_BLUE,
    "On-Target (1.00x)": AMBER,
    "Ramp / Below Target (0.75x)": CRIMSON,
}

PRODUCT_TO_PARTNER = {
    "Enterprise Storage": "On-Prem / Hybrid",
    "AI Data Pipeline": "On-Prem / Hybrid",
    "Cloud Storage (AWS)": "AWS",
    "Cloud Storage (Azure)": "Azure",
    "Cloud Storage (Google Cloud)": "Google Cloud",
    "Data Security & Resilience": "On-Prem / Hybrid",
}

st.set_page_config(
    page_title="Sales Ops & Revenue Intelligence Suite",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    f"""
    <style>
        .main .block-container {{
            padding-top: 1.4rem;
            padding-bottom: 2.5rem;
        }}
        .hero-banner {{
            background: linear-gradient(120deg, {NAVY} 0%, {CLOUD_BLUE} 100%);
            padding: 1.35rem 1.75rem;
            border-radius: 12px;
            color: #FFFFFF;
            margin-bottom: 1.15rem;
            box-shadow: 0 4px 16px rgba(0, 59, 115, 0.14);
        }}
        .hero-banner h1 {{
            margin: 0;
            font-size: 1.65rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            color: #FFFFFF;
        }}
        .hero-banner p {{
            margin: 0.3rem 0 0 0;
            font-size: 0.92rem;
            color: #DCEBFF;
        }}
        .kpi-card {{
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-top: 4px solid {CLOUD_BLUE};
            border-radius: 10px;
            padding: 1rem 1.15rem;
            box-shadow: 0 1px 4px rgba(15, 30, 46, 0.05);
            height: 100%;
        }}
        .kpi-card.navy {{ border-top-color: {NAVY}; }}
        .kpi-card.emerald {{ border-top-color: {EMERALD}; }}
        .kpi-card.amber {{ border-top-color: {AMBER}; }}
        .kpi-card.crimson {{ border-top-color: {CRIMSON}; }}
        .kpi-label {{
            font-size: 0.74rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: {SLATE};
            margin-bottom: 0.25rem;
        }}
        .kpi-value {{
            font-size: 1.72rem;
            font-weight: 700;
            color: #0F1E2E;
            line-height: 1.15;
        }}
        .kpi-sub {{
            font-size: 0.80rem;
            color: {SLATE};
            margin-top: 0.35rem;
        }}
        .kpi-pos {{ color: {EMERALD}; font-weight: 600; }}
        .kpi-neg {{ color: {CRIMSON}; font-weight: 600; }}
        .section-title {{
            font-size: 1.05rem;
            font-weight: 700;
            color: {NAVY};
            margin: 0.9rem 0 0.45rem 0;
            padding-bottom: 0.25rem;
            border-bottom: 2px solid #E2E8F0;
        }}
        [data-testid="stSidebar"] {{
            background-color: #FFFFFF;
            border-right: 1px solid #E2E8F0;
        }}
    </style>
    """,
    unsafe_allow_html=True,
)


# ============================================================================
# Data Access Layer (Cached reads; invalidated on DB writes)
# ============================================================================
def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@st.cache_data(ttl=60, show_spinner=False)
def load_all_tables() -> dict[str, pd.DataFrame]:
    with _get_conn() as conn:
        return {
            "accounts": pd.read_sql("SELECT * FROM accounts ORDER BY account_id", conn),
            "sales_reps": pd.read_sql("SELECT * FROM sales_reps ORDER BY rep_id", conn),
            "contacts": pd.read_sql("SELECT * FROM contacts ORDER BY contact_id", conn),
            "orders": pd.read_sql("SELECT * FROM orders ORDER BY order_date DESC, order_id DESC", conn),
            "expenses": pd.read_sql("SELECT * FROM expenses_and_labor ORDER BY month_date, region", conn),
            "inquiries": pd.read_sql("SELECT * FROM customer_inquiries ORDER BY created_at DESC", conn),
            "appointments": pd.read_sql("SELECT * FROM schedules_appointments ORDER BY scheduled_date DESC", conn),
            "audit_log": pd.read_sql("SELECT * FROM etl_audit_log ORDER BY audit_id ASC", conn),
        }


def compute_crm_audit(accounts: pd.DataFrame, contacts: pd.DataFrame, orders: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """Compute live CRM data quality checks & composite 0-100 health score."""
    valid_accts = set(accounts["account_id"].tolist())
    n_cnt = max(len(contacts), 1)
    n_ord = max(len(orders), 1)
    n_acc = max(len(accounts), 1)

    missing_email = int((contacts["email"].isna() | (contacts["email"].astype(str).str.strip() == "")).sum())
    missing_phone = int((contacts["phone"].isna() | (contacts["phone"].astype(str).str.strip() == "")).sum())
    orphan_cnt = int((contacts["account_id"].isna() | (~contacts["account_id"].isin(valid_accts))).sum())

    order_dt = pd.to_datetime(orders["order_date"], errors="coerce")
    stale_ord = int(((orders["order_status"] == "Stale") | ((orders["order_status"] == "Pending") & ((pd.Timestamp("2026-12-31") - order_dt).dt.days > 90))).sum())
    high_disc = int((orders["discount_pct"] > 0.30).sum())

    primary_accts = set(contacts.loc[(contacts["is_primary"] == 1) & (contacts["account_id"].notna()), "account_id"].tolist())
    active_no_primary = int(((accounts["account_status"] == "Active") & (~accounts["account_id"].isin(primary_accts))).sum())

    rows = [
        ("Contacts — Orphan Account ID", "contacts", len(contacts), orphan_cnt, "Critical"),
        ("Orders — Stale Pipeline (>90d)", "orders", len(orders), stale_ord, "Critical"),
        ("Contacts — Missing Email", "contacts", len(contacts), missing_email, "Warning"),
        ("Contacts — Missing Phone", "contacts", len(contacts), missing_phone, "Warning"),
        ("Orders — Discount > 30%", "orders", len(orders), high_disc, "Warning"),
        ("Accounts — No Primary Contact", "accounts", len(accounts), active_no_primary, "Info"),
    ]
    df = pd.DataFrame(rows, columns=["Audit Check", "Table", "Total Records", "Issues", "Severity"])
    df["Issue Rate (%)"] = (df["Issues"] / df["Total Records"].replace(0, 1) * 100.0).round(2)
    df["Pass Rate (%)"] = (100.0 - df["Issue Rate (%)"]).round(2)

    # Weighted composite health score (Critical checks carry higher weight)
    weights = {"Critical": 2.0, "Warning": 1.0, "Info": 0.6}
    weighted_pass = sum(r["Pass Rate (%)"] * weights[r["Severity"]] for _, r in df.iterrows())
    total_w = sum(weights[r["Severity"]] for _, r in df.iterrows())
    score = round(weighted_pass / total_w, 1)
    return df, score


def compute_commission_table(
    reps: pd.DataFrame,
    won_orders: pd.DataFrame,
    period_months: int,
    selected_regions: list[str],
) -> pd.DataFrame:
    """Apply tiered accelerator commission formula dynamically for filtered range."""
    scale = max(period_months, 1) / 12.0
    scoped_reps = reps[reps["region"].isin(selected_regions)].copy()
    if scoped_reps.empty:
        return pd.DataFrame()

    bookings = (
        won_orders.groupby("rep_id", as_index=False)
        .agg(Deals=("order_id", "count"), Bookings=("order_amount_usd", "sum"), AvgDiscount=("discount_pct", "mean"))
    )
    df = scoped_reps.merge(bookings, on="rep_id", how="left").fillna({"Deals": 0, "Bookings": 0.0, "AvgDiscount": 0.0})
    df["Deals"] = df["Deals"].astype(int)
    df["ProratedQuota"] = (df["annual_quota_usd"] * scale).round(2)
    df["AttainmentRatio"] = np.where(df["ProratedQuota"] > 0, df["Bookings"] / df["ProratedQuota"], 0.0)
    df["Attainment (%)"] = (df["AttainmentRatio"] * 100.0).round(1)

    def _calc_comm(row: pd.Series) -> tuple[float, str]:
        q = row["ProratedQuota"]
        b = row["Bookings"]
        r = row["commission_tier_rate"]
        ratio = row["AttainmentRatio"]
        if ratio < 0.80:
            return b * r * 0.75, "Ramp / Below Target (0.75x)"
        if ratio <= 1.00:
            return b * r, "On-Target (1.00x)"
        if ratio <= 1.20:
            return (q * r) + ((b - q) * r * 1.25), "Accelerator (1.25x)"
        return (q * r) + (0.20 * q * r * 1.25) + ((b - 1.20 * q) * r * 1.50), "Super-Accelerator (1.50x)"

    comm_res = df.apply(_calc_comm, axis=1)
    df["Commission ($)"] = [round(x[0], 2) for x in comm_res]
    df["Commission Tier"] = [x[1] for x in comm_res]
    df["Base Salary ($)"] = (df["base_salary_usd"] * scale).round(2)
    df["Total Earnings ($)"] = (df["Base Salary ($)"] + df["Commission ($)"]).round(2)

    df = df.sort_values("Bookings", ascending=False).reset_index(drop=True)
    df["Rank"] = df.index + 1
    out = df[
        [
            "Rank", "rep_id", "rep_name", "region", "hub_city", "role_title", "Deals",
            "ProratedQuota", "Bookings", "Attainment (%)", "Commission Tier",
            "Base Salary ($)", "Commission ($)", "Total Earnings ($)",
        ]
    ].rename(
        columns={
            "rep_id": "Rep ID",
            "rep_name": "Sales Rep",
            "region": "Region",
            "hub_city": "Hub",
            "role_title": "Role",
            "ProratedQuota": "Quota ($)",
            "Bookings": "Bookings ($)",
        }
    )
    return out


def render_kpi_card(title: str, value: str, sub: str, accent: str = "") -> None:
    st.markdown(
        f"""
        <div class="kpi-card {accent}">
            <div class="kpi-label">{title}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-sub">{sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def format_usd(val: float) -> str:
    if abs(val) >= 1_000_000:
        return f"${val / 1_000_000:,.2f}M"
    if abs(val) >= 1_000:
        return f"${val / 1_000:,.1f}K"
    return f"${val:,.0f}"


def style_plotly(fig: go.Figure, height: int = 350, legend_h: bool = True) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=18, r=18, t=54, b=58 if legend_h else 32),
        font=dict(family="Segoe UI, Inter, sans-serif", color="#1E293B", size=12),
        title=dict(font=dict(size=14, color=NAVY), x=0.01, xanchor="left", y=0.96, yanchor="top"),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        hovermode="x unified" if fig.layout.barmode != "group" else "closest",
    )
    if legend_h:
        # Place legend cleanly BELOW the chart so multi-item legends never collide with titles
        fig.update_layout(
            legend=dict(
                orientation="h",
                yanchor="top",
                y=-0.20,
                xanchor="center",
                x=0.5,
                title=None,
                font=dict(size=11),
            )
        )
    fig.update_xaxes(showgrid=False, linecolor="#CBD5E1")
    fig.update_yaxes(gridcolor="#EEF2F6", zerolinecolor="#CBD5E1")
    return fig


# ============================================================================
# Guard: auto-bootstrap database if missing (helpful on Streamlit Cloud!)
# ============================================================================
if not DB_PATH.exists():
    with st.spinner("Initializing SQLite Sales Ops database for first launch..."):
        from src.etl_pipeline import run_etl
        from src.generate_data import main as generate_raw_data

        if not (BASE_DIR / "data" / "raw" / "orders.csv").exists():
            generate_raw_data()
        run_etl()

data = load_all_tables()
accounts_df = data["accounts"]
reps_df = data["sales_reps"]
contacts_df = data["contacts"]
orders_df = data["orders"]
expenses_df = data["expenses"]
inquiries_df = data["inquiries"]
appointments_df = data["appointments"]
audit_log_df = data["audit_log"]

# ============================================================================
# Sidebar Navigation & Global Filters
# ============================================================================
with st.sidebar:
    st.markdown(
        f"""
        <div style="padding:0.4rem 0 0.7rem 0; border-bottom:2px solid {CLOUD_BLUE}; margin-bottom:0.8rem;">
            <div style="font-size:1.05rem; font-weight:800; color:{NAVY}; letter-spacing:-0.01em;">
                DATA INFRA OPS SUITE
            </div>
            <div style="font-size:0.74rem; color:{SLATE}; font-weight:600;">
                Revenue Intelligence &amp; CRM Control
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    page = st.radio(
        "Workspace",
        [
            "Executive Sales & Market",
            "Expenses, Labor & Earnings",
            "Customer Service & SLA",
            "CRM Database & Manager",
        ],
        label_visibility="collapsed",
    )

    st.markdown("---")
    st.markdown("**Global Filters**")

    date_preset = st.selectbox(
        "Fiscal Window",
        ["FY 2026 (Default)", "FY 2025 – FY 2026 (YoY View)", "Custom Range"],
        index=0,
    )
    if date_preset == "FY 2026 (Default)":
        start_date, end_date = date(2026, 1, 1), date(2026, 12, 31)
    elif date_preset == "FY 2025 – FY 2026 (YoY View)":
        start_date, end_date = date(2025, 1, 1), date(2026, 12, 31)
    else:
        picked = st.date_input(
            "Date Range",
            value=(date(2026, 1, 1), date(2026, 12, 31)),
            min_value=date(2025, 1, 1),
            max_value=date(2026, 12, 31),
        )
        if isinstance(picked, tuple) and len(picked) == 2:
            start_date, end_date = picked
        else:
            start_date, end_date = date(2026, 1, 1), date(2026, 12, 31)

    all_regions = ["Americas", "EMEA", "APAC"]
    selected_regions = st.multiselect("Region", all_regions, default=all_regions)
    if not selected_regions:
        selected_regions = all_regions

    all_products = sorted(orders_df["product_line"].unique().tolist())
    selected_products = st.multiselect("Product Line", all_products, default=all_products)
    if not selected_products:
        selected_products = all_products

# Apply global filters
start_str, end_str = start_date.isoformat(), end_date.isoformat()
period_months = max(1, (end_date.year - start_date.year) * 12 + (end_date.month - start_date.month) + 1)

orders_filt = orders_df[
    (orders_df["order_date"] >= start_str)
    & (orders_df["order_date"] <= end_str)
    & (orders_df["region"].isin(selected_regions))
    & (orders_df["product_line"].isin(selected_products))
].copy()
won_orders = orders_filt[orders_filt["order_status"].isin(["Closed Won", "In Fulfillment"])].copy()

# Prior-year revenue comparison (if matching FY2025 window exists)
yoy_start = date(start_date.year - 1, start_date.month, min(start_date.day, 28)).isoformat()
yoy_end = date(end_date.year - 1, end_date.month, min(end_date.day, 28)).isoformat()
prior_won = orders_df[
    (orders_df["order_date"] >= yoy_start)
    & (orders_df["order_date"] <= yoy_end)
    & (orders_df["region"].isin(selected_regions))
    & (orders_df["product_line"].isin(selected_products))
    & (orders_df["order_status"].isin(["Closed Won", "In Fulfillment"]))
]
prior_rev = float(prior_won["order_amount_usd"].sum())

expenses_filt = expenses_df[
    (expenses_df["month_date"] >= start_str[:7] + "-01")
    & (expenses_df["month_date"] <= end_str[:7] + "-01")
    & (expenses_df["region"].isin(selected_regions))
].copy()

inquiries_filt = inquiries_df[
    (inquiries_df["created_at"].str[:10] >= start_str)
    & (inquiries_df["created_at"].str[:10] <= end_str)
    & (inquiries_df["product_line"].isin(selected_products))
    & (inquiries_df["account_id"].isin(accounts_df.loc[accounts_df["region"].isin(selected_regions), "account_id"]))
].copy()

appts_filt = appointments_df[
    (appointments_df["scheduled_date"] >= start_str)
    & (appointments_df["scheduled_date"] <= end_str)
    & (appointments_df["region"].isin(selected_regions))
].copy()

# Core KPI calculations
total_revenue = float(won_orders["order_amount_usd"].sum())
total_gross_margin = float(won_orders["gross_margin_usd"].sum())
gross_margin_pct = (total_gross_margin / total_revenue * 100.0) if total_revenue else 0.0
active_accounts = int(won_orders["account_id"].nunique())

scoped_annual_quota = float(reps_df.loc[reps_df["region"].isin(selected_regions), "annual_quota_usd"].sum())
prorated_quota = scoped_annual_quota * (period_months / 12.0)
quota_attainment_pct = (total_revenue / prorated_quota * 100.0) if prorated_quota else 0.0

total_budget = float(expenses_filt["budget_usd"].sum())
total_opex = float(expenses_filt["actual_usd"].sum())
opex_variance = total_opex - total_budget
labor_cost = float(expenses_filt.loc[expenses_filt["category"] == "Base Labor & Benefits", "actual_usd"].sum())

# Align Net Margin & Labor % to months covered by expense logs (FY2026)
exp_months = set(expenses_filt["month_date"].str[:7].unique())
won_for_margin = won_orders[won_orders["order_date"].str[:7].isin(exp_months)]
rev_for_margin = float(won_for_margin["order_amount_usd"].sum())
gm_for_margin = float(won_for_margin["gross_margin_usd"].sum())
net_margin_usd = gm_for_margin - total_opex
net_margin_pct = (net_margin_usd / rev_for_margin * 100.0) if rev_for_margin else 0.0
labor_pct_rev = (labor_cost / rev_for_margin * 100.0) if rev_for_margin else 0.0

yoy_growth_pct = ((total_revenue - prior_rev) / prior_rev * 100.0) if prior_rev > 0 else None

total_inq = len(inquiries_filt)
sla_breach_pct = (inquiries_filt["sla_breached"].mean() * 100.0) if total_inq else 0.0
sla_compliance_pct = 100.0 - sla_breach_pct
open_inquiries = inquiries_filt[inquiries_filt["status"].isin(["Open", "In Progress", "Escalated"])].copy()
open_high_priority = int(open_inquiries["priority"].isin(["Critical", "High"]).sum())

live_audit_df, crm_health_score = compute_crm_audit(accounts_df, contacts_df, orders_df)

# Pre-build summary tables reused by charts and Excel export
regional_summary = (
    won_orders.groupby("region", as_index=False)
    .agg(
        **{
            "Revenue ($)": ("order_amount_usd", "sum"),
            "Gross Margin ($)": ("gross_margin_usd", "sum"),
            "Won Deals": ("order_id", "count"),
            "Active Accounts": ("account_id", "nunique"),
            "Avg Deal Size ($)": ("order_amount_usd", "mean"),
        }
    )
    .rename(columns={"region": "Region"})
    .sort_values("Revenue ($)", ascending=False)
)
if not regional_summary.empty and total_revenue:
    regional_summary["Share (%)"] = (regional_summary["Revenue ($)"] / total_revenue * 100.0).round(1)
    regional_summary["Gross Margin (%)"] = (
        regional_summary["Gross Margin ($)"] / regional_summary["Revenue ($)"] * 100.0
    ).round(1)

won_orders_m = won_orders.copy()
won_orders_m["Month"] = won_orders_m["order_date"].str[:7]
monthly_summary = (
    won_orders_m.groupby("Month", as_index=False)
    .agg(
        **{
            "Revenue ($)": ("order_amount_usd", "sum"),
            "Gross Margin ($)": ("gross_margin_usd", "sum"),
            "Deals": ("order_id", "count"),
            "Active Accounts": ("account_id", "nunique"),
        }
    )
    .sort_values("Month")
)
if not monthly_summary.empty:
    monthly_summary["Quota ($)"] = round(scoped_annual_quota / 12.0, 2)
    monthly_summary["Quota Attainment (%)"] = (
        monthly_summary["Revenue ($)"] / monthly_summary["Quota ($)"] * 100.0
    ).round(1)
    monthly_summary["MoM Growth (%)"] = (monthly_summary["Revenue ($)"].pct_change() * 100.0).round(1)
    monthly_summary["YTD Revenue ($)"] = monthly_summary.groupby(monthly_summary["Month"].str[:4])["Revenue ($)"].cumsum().round(2)

exp_cat_summary = (
    expenses_filt.groupby("category", as_index=False)
    .agg(
        **{
            "Budget ($)": ("budget_usd", "sum"),
            "Actual ($)": ("actual_usd", "sum"),
            "Variance ($)": ("variance_usd", "sum"),
            "Headcount": ("headcount", "max"),
        }
    )
    .rename(columns={"category": "Category"})
)
if not exp_cat_summary.empty:
    exp_cat_summary["Variance (%)"] = (exp_cat_summary["Variance ($)"] / exp_cat_summary["Budget ($)"] * 100.0).round(1)

rep_earnings_df = compute_commission_table(reps_df, won_orders, period_months, selected_regions)

sla_prod_summary = (
    inquiries_filt.groupby("product_line", as_index=False)
    .agg(
        **{
            "Total Tickets": ("inquiry_id", "count"),
            "Open Backlog": ("status", lambda s: int(s.isin(["Open", "In Progress", "Escalated"]).sum())),
            "Breaches": ("sla_breached", "sum"),
            "Avg Res (hrs)": ("resolution_hours", "mean"),
            "Avg Target (hrs)": ("sla_target_hours", "mean"),
            "Avg CSAT": ("csat_score", "mean"),
        }
    )
    .rename(columns={"product_line": "Product Line"})
)
if not sla_prod_summary.empty:
    sla_prod_summary["SLA Breach %"] = (sla_prod_summary["Breaches"] / sla_prod_summary["Total Tickets"] * 100.0).round(1)
    sla_prod_summary["SLA Compliance %"] = (100.0 - sla_prod_summary["SLA Breach %"]).round(1)
    sla_prod_summary["Avg Res (hrs)"] = sla_prod_summary["Avg Res (hrs)"].round(1)
    sla_prod_summary["Avg Target (hrs)"] = sla_prod_summary["Avg Target (hrs)"].round(1)
    sla_prod_summary["Avg CSAT"] = sla_prod_summary["Avg CSAT"].round(2)

filters_label = (
    f"{start_str} to {end_str} | Regions: {', '.join(selected_regions)} | "
    f"Products: {len(selected_products)}/{len(all_products)}"
)
kpis_payload = {
    "total_revenue": total_revenue,
    "quota_attainment_pct": round(quota_attainment_pct, 1),
    "gross_margin_pct": round(gross_margin_pct, 1),
    "total_opex": total_opex,
    "net_margin_pct": round(net_margin_pct, 1),
    "labor_pct_rev": round(labor_pct_rev, 1),
    "active_accounts": active_accounts,
    "sla_compliance_pct": round(sla_compliance_pct, 1),
    "crm_health_score": crm_health_score,
    "open_high_priority": open_high_priority,
}

# Sidebar One-Click Report Export
with st.sidebar:
    st.markdown("---")
    st.markdown("**One-Click Executive Exports**")
    open_hi_export = open_inquiries[open_inquiries["priority"].isin(["Critical", "High"])][
        ["inquiry_id", "account_id", "product_line", "priority", "status", "resolution_hours", "sla_target_hours", "assigned_team"]
    ]
    excel_bytes = generate_excel_report(
        kpis_payload,
        filters_label,
        monthly_summary,
        regional_summary,
        exp_cat_summary,
        rep_earnings_df.drop(columns=["Rep ID", "Hub"]) if not rep_earnings_df.empty else pd.DataFrame(),
        sla_prod_summary,
        open_hi_export,
        audit_log_df,
    )
    st.download_button(
        label="📥 Download Excel Report (.xlsx)",
        data=excel_bytes,
        file_name=f"Sales_Ops_Report_{end_str}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    summary_txt = build_executive_summary_text(kpis_payload, filters_label, regional_summary, sla_prod_summary)
    st.download_button(
        label="📄 Download Briefing Memo (.txt)",
        data=summary_txt.encode("utf-8"),
        file_name=f"Executive_Briefing_{end_str}.txt",
        mime="text/plain",
        width="stretch",
    )
    st.caption(f"Live SQLite DB • {len(orders_df):,} orders • CRM Health {crm_health_score:.1f}/100")


# ============================================================================
# PAGE 1: Executive Sales & Market Overview
# ============================================================================
if page == "Executive Sales & Market":
    st.markdown(
        f"""
        <div class="hero-banner">
            <h1>Executive Sales &amp; Market Overview</h1>
            <p>Unified Storage, AI Data Pipelines &amp; Multicloud Partner Performance (AWS · Azure · Google Cloud) &nbsp;|&nbsp; {start_str} → {end_str}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    yoy_sub = (
        f'<span class="{"kpi-pos" if yoy_growth_pct >= 0 else "kpi-neg"}">'
        f'{"▲" if yoy_growth_pct >= 0 else "▼"} {abs(yoy_growth_pct):.1f}% YoY</span> vs prior period'
        if yoy_growth_pct is not None
        else f"{len(won_orders):,} won &amp; in-fulfillment deals"
    )
    att_accent = "emerald" if quota_attainment_pct >= 100 else ("amber" if quota_attainment_pct >= 85 else "crimson")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Total Booked Revenue", format_usd(total_revenue), yoy_sub, "navy")
    with c2:
        render_kpi_card(
            "Quota Attainment",
            f"{quota_attainment_pct:.1f}%",
            f"Target: {format_usd(prorated_quota)} ({len(selected_regions)} regions)",
            att_accent,
        )
    with c3:
        render_kpi_card(
            "Net Operating Margin",
            f"{net_margin_pct:.1f}%",
            f"After OpEx ({format_usd(total_opex)}) · Gross {gross_margin_pct:.1f}%",
            "emerald" if net_margin_pct >= 25 else "amber",
        )
    with c4:
        render_kpi_card(
            "Active Accounts",
            f"{active_accounts:,}",
            f"Avg Deal: {format_usd(won_orders['order_amount_usd'].mean() if not won_orders.empty else 0)} · Cycle: {won_orders['sales_cycle_days'].mean() if not won_orders.empty else 0:.0f}d",
        )

    # Row 1 Charts: Revenue vs Quota & Cloud Partner Trend
    col_l, col_r = st.columns([1.15, 1])
    with col_l:
        if not monthly_summary.empty:
            fig_rev = go.Figure()
            fig_rev.add_trace(
                go.Bar(
                    x=monthly_summary["Month"],
                    y=monthly_summary["Revenue ($)"],
                    name="Booked Revenue",
                    marker_color=CLOUD_BLUE,
                    hovertemplate="<b>%{x}</b><br>Revenue: $%{y:,.0f}<extra></extra>",
                )
            )
            fig_rev.add_trace(
                go.Scatter(
                    x=monthly_summary["Month"],
                    y=monthly_summary["Quota ($)"],
                    name="Monthly Quota",
                    mode="lines+markers",
                    line=dict(color=CRIMSON, width=2.2, dash="dash"),
                    hovertemplate="Quota: $%{y:,.0f}<extra></extra>",
                )
            )
            fig_rev.update_layout(title="Monthly Booked Revenue vs. Quota", yaxis_title="USD ($)")
            st.plotly_chart(style_plotly(fig_rev, height=360), width="stretch")
        else:
            st.info("No revenue data for selected filters.")

    with col_r:
        if not won_orders.empty:
            cp_df = (
                won_orders.assign(Month=won_orders["order_date"].str[:7])
                .groupby(["Month", "cloud_partner"], as_index=False)["order_amount_usd"]
                .sum()
            )
            fig_cp = px.area(
                cp_df,
                x="Month",
                y="order_amount_usd",
                color="cloud_partner",
                color_discrete_map=PARTNER_COLORS,
                title="Revenue Trend by Cloud Partner Ecosystem",
                labels={"order_amount_usd": "Revenue ($)", "cloud_partner": "Partner"},
            )
            st.plotly_chart(style_plotly(fig_cp, height=360), width="stretch")

    # Row 2 Charts: Regional Market Breakdown & Product/Segment Mix
    col_b1, col_b2 = st.columns(2)
    with col_b1:
        if not regional_summary.empty:
            fig_reg = px.bar(
                regional_summary,
                x="Region",
                y="Revenue ($)",
                color="Region",
                color_discrete_map=REGION_COLORS,
                text="Share (%)",
                title="Regional Market Breakdown (Americas, EMEA, APAC)",
            )
            fig_reg.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
            fig_reg.update_layout(showlegend=False, yaxis_title="USD ($)")
            st.plotly_chart(style_plotly(fig_reg, height=340, legend_h=False), width="stretch")
            st.caption("APAC growth anchored by enterprise hubs in **Hyderabad**, **Bengaluru**, **Singapore**, and **Tokyo**.")

    with col_b2:
        if not won_orders.empty:
            seg_df = (
                won_orders.groupby("segment", as_index=False)
                .agg(Revenue=("order_amount_usd", "sum"), GrossMargin=("gross_margin_usd", "sum"), CycleDays=("sales_cycle_days", "mean"))
            )
            seg_df["GM%"] = (seg_df["GrossMargin"] / seg_df["Revenue"] * 100.0).round(1)
            fig_seg = px.bar(
                seg_df.sort_values("Revenue", ascending=True),
                y="segment",
                x="Revenue",
                orientation="h",
                color="segment",
                color_discrete_sequence=[NAVY, CLOUD_BLUE, SKY_BLUE],
                text="GM%",
                title="Market Segment Performance (with Gross Margin %)",
                labels={"segment": "", "Revenue": "Revenue ($)"},
            )
            fig_seg.update_traces(texttemplate="GM %{text:.1f}%", textposition="inside")
            fig_seg.update_layout(showlegend=False)
            st.plotly_chart(style_plotly(fig_seg, height=340, legend_h=False), width="stretch")

    # Row 3: Product Line Revenue + Sales Scheduling Velocity
    st.markdown('<div class="section-title">Product Line Revenue &amp; Sales Scheduling Activity</div>', unsafe_allow_html=True)
    p1, p2 = st.columns([1.2, 1])
    with p1:
        if not won_orders.empty:
            pl_df = (
                won_orders.groupby("product_line", as_index=False)
                .agg(Revenue=("order_amount_usd", "sum"), Deals=("order_id", "count"), AvgDiscount=("discount_pct", "mean"))
                .sort_values("Revenue", ascending=True)
            )
            fig_pl = px.bar(
                pl_df,
                y="product_line",
                x="Revenue",
                orientation="h",
                color_discrete_sequence=[CLOUD_BLUE],
                title="Booked Revenue by Product Line",
                labels={"product_line": "", "Revenue": "Revenue ($)"},
            )
            st.plotly_chart(style_plotly(fig_pl, height=310, legend_h=False), width="stretch")
    with p2:
        if not appts_filt.empty:
            apt_df = appts_filt.groupby(["meeting_type", "status"], as_index=False).size()
            fig_apt = px.bar(
                apt_df,
                x="meeting_type",
                y="size",
                color="status",
                title="Sales Scheduling & Customer Briefing Execution",
                labels={"meeting_type": "", "size": "Appointments", "status": "Status"},
                color_discrete_map={
                    "Completed": EMERALD,
                    "Scheduled": CLOUD_BLUE,
                    "Rescheduled": AMBER,
                    "No-Show": CRIMSON,
                    "Cancelled": "#94A3B8",
                },
            )
            fig_apt.update_xaxes(tickangle=-18)
            st.plotly_chart(style_plotly(fig_apt, height=310), width="stretch")


# ============================================================================
# PAGE 2: Expense Control, Labor Costs & Team Earnings
# ============================================================================
elif page == "Expenses, Labor & Earnings":
    st.markdown(
        f"""
        <div class="hero-banner">
            <h1>Expense Control, Labor Costs &amp; Team Earnings</h1>
            <p>Budget Variance Monitoring, Workforce Cost Ratios &amp; Tiered Commission Leaderboard &nbsp;|&nbsp; {start_str} → {end_str}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    var_pct = (opex_variance / total_budget * 100.0) if total_budget else 0.0
    total_hc = int(expenses_filt.groupby(["region", "category"])["headcount"].max().sum()) if not expenses_filt.empty else 0
    total_comm_pool = float(rep_earnings_df["Commission ($)"].sum()) if not rep_earnings_df.empty else 0.0

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        v_cls = "kpi-neg" if opex_variance > 0 else "kpi-pos"
        render_kpi_card(
            "Actual OpEx vs. Budget",
            format_usd(total_opex),
            f'Budget {format_usd(total_budget)} · <span class="{v_cls}">{var_pct:+.1f}% var</span>',
            "amber" if opex_variance > 0 else "emerald",
        )
    with k2:
        render_kpi_card(
            "Labor Cost % of Revenue",
            f"{labor_pct_rev:.1f}%",
            f"Base Labor: {format_usd(labor_cost)} (FY2026 logs)",
            "navy",
        )
    with k3:
        render_kpi_card(
            "Tracked Headcount",
            f"{total_hc}",
            f"Across {len(selected_regions)} global region(s)",
        )
    with k4:
        render_kpi_card(
            "Commission Payout Pool",
            format_usd(total_comm_pool),
            f"Avg Attainment: {rep_earnings_df['Attainment (%)'].mean() if not rep_earnings_df.empty else 0:.1f}%",
            "emerald",
        )

    if exp_cat_summary.empty:
        st.warning("No labor/expense logs exist for the selected dates. Expense logs cover FY2026 (Jan–Dec 2026).")
    else:
        e1, e2 = st.columns(2)
        with e1:
            fig_exp = go.Figure()
            fig_exp.add_trace(
                go.Bar(name="Planned Budget", x=exp_cat_summary["Category"], y=exp_cat_summary["Budget ($)"], marker_color="#94A3B8")
            )
            fig_exp.add_trace(
                go.Bar(name="Actual Spend", x=exp_cat_summary["Category"], y=exp_cat_summary["Actual ($)"], marker_color=NAVY)
            )
            fig_exp.update_layout(title="Planned vs. Actual Operating Spend by Category", barmode="group", yaxis_title="USD ($)")
            fig_exp.update_xaxes(tickangle=-18)
            st.plotly_chart(style_plotly(fig_exp, height=350), width="stretch")

        with e2:
            m_exp = expenses_filt.groupby("month_date", as_index=False).agg(
                Actual=("actual_usd", "sum"),
                Budget=("budget_usd", "sum"),
                Labor=("actual_usd", lambda s: s[expenses_filt.loc[s.index, "category"] == "Base Labor & Benefits"].sum()),
            )
            m_exp["Month"] = m_exp["month_date"].str[:7]
            m_rev = won_orders.assign(Month=won_orders["order_date"].str[:7]).groupby("Month", as_index=False)["order_amount_usd"].sum()
            m_join = m_exp.merge(m_rev, on="Month", how="left").fillna({"order_amount_usd": 0.0})
            m_join["LaborPctRev"] = np.where(m_join["order_amount_usd"] > 0, m_join["Labor"] / m_join["order_amount_usd"] * 100.0, np.nan)
            m_join["OpexPctRev"] = np.where(m_join["order_amount_usd"] > 0, m_join["Actual"] / m_join["order_amount_usd"] * 100.0, np.nan)

            fig_lr = go.Figure()
            fig_lr.add_trace(
                go.Scatter(x=m_join["Month"], y=m_join["OpexPctRev"], name="Total OpEx % of Rev", mode="lines+markers", line=dict(color=CLOUD_BLUE, width=2.5))
            )
            fig_lr.add_trace(
                go.Scatter(x=m_join["Month"], y=m_join["LaborPctRev"], name="Labor Cost % of Rev", mode="lines+markers", line=dict(color=NAVY, width=2.5))
            )
            fig_lr.update_layout(title="Monthly Labor & OpEx Efficiency (% of Revenue)", yaxis_title="% of Revenue")
            st.plotly_chart(style_plotly(fig_lr, height=350), width="stretch")

    st.markdown('<div class="section-title">Sales Rep Leaderboard &amp; Tiered Commission Earnings</div>', unsafe_allow_html=True)
    st.caption("Commission Plan: `<80%` quota → `0.75x` base rate | `80–100%` → `1.00x` | `100–120%` → `1.25x` accelerator | `>120%` → `1.50x` super-accelerator")

    if not rep_earnings_df.empty:
        r_sorted = rep_earnings_df.sort_values("Bookings ($)", ascending=True)
        fig_rep = px.bar(
            r_sorted,
            y="Sales Rep",
            x="Bookings ($)",
            color="Commission Tier",
            orientation="h",
            color_discrete_map=TIER_COLORS,
            text="Attainment (%)",
            title="Rep Quota Attainment & Commission Tier Distribution",
            labels={"Sales Rep": ""},
        )
        fig_rep.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
        st.plotly_chart(style_plotly(fig_rep, height=430), width="stretch")

        st.dataframe(
            rep_earnings_df.style.format(
                {
                    "Quota ($)": "${:,.0f}",
                    "Bookings ($)": "${:,.0f}",
                    "Attainment (%)": "{:.1f}%",
                    "Base Salary ($)": "${:,.0f}",
                    "Commission ($)": "${:,.0f}",
                    "Total Earnings ($)": "${:,.0f}",
                }
            ),
            width="stretch",
            hide_index=True,
        )


# ============================================================================
# PAGE 3: Customer Service & Inquiry Analytics
# ============================================================================
elif page == "Customer Service & SLA":
    st.markdown(
        f"""
        <div class="hero-banner">
            <h1>Customer Service &amp; Inquiry SLA Analytics</h1>
            <p>Support Backlog Monitoring, SLA Compliance Tracking &amp; CSAT Impact Analysis &nbsp;|&nbsp; {start_str} → {end_str}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    avg_res = float(inquiries_filt["resolution_hours"].mean()) if total_inq else 0.0
    avg_csat = float(inquiries_filt["csat_score"].mean()) if not inquiries_filt["csat_score"].dropna().empty else 0.0

    s1, s2, s3, s4 = st.columns(4)
    with s1:
        render_kpi_card("Total Inquiries", f"{total_inq:,}", f"Open Backlog: {len(open_inquiries)} tickets", "navy")
    with s2:
        render_kpi_card(
            "SLA Compliance Rate",
            f"{sla_compliance_pct:.1f}%",
            f"Breach Rate: {sla_breach_pct:.1f}% ({int(inquiries_filt['sla_breached'].sum()) if total_inq else 0} tickets)",
            "emerald" if sla_compliance_pct >= 85 else "amber",
        )
    with s3:
        render_kpi_card("Avg Resolution Time", f"{avg_res:.1f} hrs", f"Avg CSAT: {avg_csat:.2f} / 5.00")
    with s4:
        render_kpi_card(
            "Open High / Critical",
            f"{open_high_priority}",
            "Requires immediate pod escalation",
            "crimson" if open_high_priority >= 5 else "amber",
        )

    if not inquiries_filt.empty:
        ic1, ic2 = st.columns(2)
        with ic1:
            cat_df = inquiries_filt.groupby(["category", "priority"], as_index=False).size()
            fig_cat = px.bar(
                cat_df,
                x="category",
                y="size",
                color="priority",
                title="Inquiry Volume by Category & Priority",
                labels={"category": "", "size": "Tickets", "priority": "Priority"},
                color_discrete_map={"Critical": CRIMSON, "High": AMBER, "Medium": CLOUD_BLUE, "Low": "#94A3B8"},
            )
            fig_cat.update_xaxes(tickangle=-18)
            st.plotly_chart(style_plotly(fig_cat, height=350), width="stretch")

        with ic2:
            fig_sla = go.Figure()
            fig_sla.add_trace(
                go.Bar(
                    name="SLA Breach Rate (%)",
                    x=sla_prod_summary["Product Line"],
                    y=sla_prod_summary["SLA Breach %"],
                    marker_color=CRIMSON,
                    text=sla_prod_summary["SLA Breach %"],
                    texttemplate="%{text:.1f}%",
                    textposition="outside",
                )
            )
            fig_sla.add_trace(
                go.Scatter(
                    name="Avg Resolution (hrs)",
                    x=sla_prod_summary["Product Line"],
                    y=sla_prod_summary["Avg Res (hrs)"],
                    yaxis="y2",
                    mode="lines+markers",
                    line=dict(color=NAVY, width=2.5),
                )
            )
            fig_sla.update_layout(
                title="SLA Breach Rate & Avg Resolution by Product Line",
                yaxis=dict(title="Breach Rate (%)"),
                yaxis2=dict(title="Hours", overlaying="y", side="right", showgrid=False),
            )
            fig_sla.update_xaxes(tickangle=-18)
            st.plotly_chart(style_plotly(fig_sla, height=350), width="stretch")

        # CSAT Impact & Product SLA Table
        st.markdown('<div class="section-title">Product Support Scorecard &amp; Open Escalation Tracker</div>', unsafe_allow_html=True)
        cs1, cs2 = st.columns([0.85, 1.45])
        with cs1:
            resolved = inquiries_filt.dropna(subset=["csat_score"]).copy()
            resolved["SLA Outcome"] = np.where(resolved["sla_breached"] == 1, "SLA Breached", "SLA Met")
            csat_grp = resolved.groupby("SLA Outcome", as_index=False)["csat_score"].mean()
            fig_csat = px.bar(
                csat_grp,
                x="SLA Outcome",
                y="csat_score",
                color="SLA Outcome",
                color_discrete_map={"SLA Met": EMERALD, "SLA Breached": CRIMSON},
                text="csat_score",
                title="CSAT Impact: SLA Met vs. Breached",
                labels={"csat_score": "Avg CSAT (1–5)", "SLA Outcome": ""},
            )
            fig_csat.update_traces(texttemplate="%{text:.2f}", textposition="outside")
            fig_csat.update_yaxes(range=[0, 5.4])
            fig_csat.update_layout(showlegend=False)
            st.plotly_chart(style_plotly(fig_csat, height=300, legend_h=False), width="stretch")

        with cs2:
            st.markdown("**SLA Performance by Product Line**")
            st.dataframe(
                sla_prod_summary.style.format(
                    {
                        "SLA Breach %": "{:.1f}%",
                        "SLA Compliance %": "{:.1f}%",
                        "Avg Res (hrs)": "{:.1f}",
                        "Avg Target (hrs)": "{:.1f}",
                        "Avg CSAT": "{:.2f}",
                    }
                ),
                width="stretch",
                hide_index=True,
            )

        st.markdown("**Open High & Critical Priority Ticket Queue**")
        prio_filter = st.multiselect(
            "Filter Queue Priority",
            ["Critical", "High", "Medium", "Low"],
            default=["Critical", "High"],
        )
        queue_df = open_inquiries[open_inquiries["priority"].isin(prio_filter)].copy()
        if not queue_df.empty:
            acct_name_map = dict(zip(accounts_df["account_id"], accounts_df["account_name"]))
            queue_df["Account"] = queue_df["account_id"].map(acct_name_map).fillna(queue_df["account_id"])
            queue_df["SLA Status"] = np.where(queue_df["sla_breached"] == 1, "⚠ OVERDUE", "Within SLA")
            show_cols = [
                "inquiry_id", "Account", "product_line", "category", "priority",
                "status", "SLA Status", "resolution_hours", "sla_target_hours", "assigned_team",
            ]
            st.dataframe(
                queue_df[show_cols].sort_values(["priority", "resolution_hours"], ascending=[True, False]),
                width="stretch",
                hide_index=True,
            )
        else:
            st.success("Zero open tickets match the selected priority filter.")


# ============================================================================
# PAGE 4: CRM Database & Order Manager (Interactive SQLite CRUD!)
# ============================================================================
else:
    st.markdown(
        f"""
        <div class="hero-banner">
            <h1>CRM Database &amp; Order Manager</h1>
            <p>Live Data Hygiene Audit, Searchable CRM Explorer &amp; Direct SQLite Write-Back Console</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Top Row: CRM Health Gauge + ETL Hygiene Summary
    g1, g2 = st.columns([0.95, 1.55])
    with g1:
        gauge_color = EMERALD if crm_health_score >= 92 else (AMBER if crm_health_score >= 82 else CRIMSON)
        fig_gauge = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=crm_health_score,
                number={"suffix": " / 100", "font": {"size": 30, "color": NAVY}},
                title={"text": "<b>CRM Health Score (Live)</b>", "font": {"size": 15, "color": NAVY}},
                gauge={
                    "axis": {"range": [0, 100], "tickwidth": 1},
                    "bar": {"color": gauge_color},
                    "steps": [
                        {"range": [0, 75], "color": "#FEE2E2"},
                        {"range": [75, 90], "color": "#FEF3C7"},
                        {"range": [90, 100], "color": "#D1FAE5"},
                    ],
                },
            )
        )
        fig_gauge.update_layout(height=280, margin=dict(l=20, r=20, t=48, b=12), paper_bgcolor="#FFFFFF")
        st.plotly_chart(fig_gauge, width="stretch")

    with g2:
        st.markdown("**Live CRM Data Quality Audit (SQL Hygiene Checks)**")
        st.dataframe(
            live_audit_df.style.format({"Issue Rate (%)": "{:.2f}%", "Pass Rate (%)": "{:.2f}%"}),
            width="stretch",
            hide_index=True,
        )

    with st.expander("View Automated ETL Pipeline Audit Log (Last Cleaning Run)", expanded=False):
        st.dataframe(audit_log_df.drop(columns=["audit_id"]), width="stretch", hide_index=True)

    tab_explore, tab_contact_crud, tab_order_crud = st.tabs(
        ["🔍 Search & Explore CRM", "👤 Add / Update Contact", "🧾 Add / Update Order"]
    )

    # ---- Tab 1: Search & Filter Explorer ----
    with tab_explore:
        entity = st.radio("Select CRM Table", ["Contacts", "Accounts", "Orders"], horizontal=True)
        search_q = st.text_input("Search by ID, Name, Email, Region, or Product", placeholder="e.g. Hyderabad, Marcus, AI Data, Needs Review, Stale...")

        if entity == "Contacts":
            view_df = contacts_df.copy()
            only_flagged = st.checkbox("Show only flagged / incomplete contacts (Needs Review, Imputed, Missing Phone)")
            if only_flagged:
                view_df = view_df[view_df["data_quality_flag"] != "Valid"]
        elif entity == "Accounts":
            view_df = accounts_df.copy()
        else:
            view_df = orders_df.copy()
            only_stale = st.checkbox("Show only Stale / Pending / High-Discount orders")
            if only_stale:
                view_df = view_df[view_df["order_status"].isin(["Stale", "Pending"]) | (view_df["discount_pct"] > 0.30)]

        if search_q.strip():
            mask = view_df.astype(str).apply(lambda col: col.str.contains(search_q.strip(), case=False, na=False)).any(axis=1)
            view_df = view_df[mask]

        st.caption(f"Showing **{len(view_df):,}** record(s)")
        st.dataframe(view_df, width="stretch", hide_index=True)

    # ---- Tab 2: Add / Update Contact (direct SQLite write) ----
    with tab_contact_crud:
        c_left, c_right = st.columns(2)

        with c_left:
            st.markdown("#### ➕ Add New Contact")
            with st.form("add_contact_form", clear_on_submit=True):
                acct_options = accounts_df["account_id"] + " — " + accounts_df["account_name"]
                new_acct_sel = st.selectbox("Account", acct_options.tolist())
                new_name = st.text_input("Full Name *", placeholder="Priya Sharma")
                new_title = st.text_input("Job Title", value="Director of Cloud Infrastructure")
                new_email = st.text_input("Email *", placeholder="priya.sharma@enterprise.com")
                new_phone = st.text_input("Phone", placeholder="+91-98765-43210")
                new_region = st.selectbox("Region", ["Americas", "EMEA", "APAC"], index=2)
                new_primary = st.checkbox("Primary Account Contact")
                submitted_add = st.form_submit_button("Save New Contact to SQLite", width="stretch", type="primary")

                if submitted_add:
                    if not new_name.strip() or not new_email.strip():
                        st.error("Full Name and Email are required.")
                    else:
                        next_num = int(contacts_df["contact_id"].str.replace("CNT-", "", regex=False).astype(int).max()) + 1
                        new_cid = f"CNT-{next_num}"
                        acct_id_val = new_acct_sel.split(" — ")[0]
                        now_ts = datetime.now().isoformat(timespec="seconds")
                        with _get_conn() as conn:
                            conn.execute(
                                """
                                INSERT INTO contacts
                                (contact_id, account_id, full_name, job_title, email, phone, is_primary, region, data_quality_flag, updated_at)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Valid', ?)
                                """,
                                (
                                    new_cid, acct_id_val, new_name.strip().title(), new_title.strip(),
                                    new_email.strip().lower(), new_phone.strip() or None,
                                    1 if new_primary else 0, new_region, now_ts,
                                ),
                            )
                            conn.commit()
                        st.cache_data.clear()
                        st.success(f"Added **{new_cid}** ({new_name.strip().title()}) to SQLite!")
                        st.rerun()

        with c_right:
            st.markdown("#### ✏️ Update / Remediate Contact")
            # Prioritize flagged/orphan contacts at the top of dropdown
            sorted_cnt = contacts_df.assign(_flag=contacts_df["data_quality_flag"] != "Valid").sort_values(["_flag", "contact_id"], ascending=[False, True])
            cnt_labels = [
                f"{r.contact_id} | {r.full_name} ({r.data_quality_flag})"
                for r in sorted_cnt.itertuples(index=False)
            ]
            chosen_lbl = st.selectbox("Select Contact to Edit", cnt_labels)
            chosen_cid = chosen_lbl.split(" | ")[0]
            curr_row = contacts_df.loc[contacts_df["contact_id"] == chosen_cid].iloc[0]

            acct_ids_list = accounts_df["account_id"].tolist()
            default_acct_idx = acct_ids_list.index(curr_row["account_id"]) if curr_row["account_id"] in acct_ids_list else 0

            with st.form("edit_contact_form"):
                upd_acct = st.selectbox("Link Account ID", acct_ids_list, index=default_acct_idx)
                upd_email = st.text_input("Email", value="" if pd.isna(curr_row["email"]) else str(curr_row["email"]))
                upd_phone = st.text_input("Phone", value="" if pd.isna(curr_row["phone"]) else str(curr_row["phone"]))
                upd_flag = st.selectbox(
                    "Data Quality Flag",
                    ["Valid", "Imputed Email", "Needs Review (Orphan Account)", "Missing Phone"],
                    index=0,
                )
                upd_primary = st.checkbox("Set as Primary Contact", value=bool(curr_row["is_primary"]))
                submitted_upd = st.form_submit_button("Update Contact in SQLite", width="stretch")

                if submitted_upd:
                    with _get_conn() as conn:
                        conn.execute(
                            """
                            UPDATE contacts
                            SET account_id = ?, email = ?, phone = ?, is_primary = ?, data_quality_flag = ?, updated_at = ?
                            WHERE contact_id = ?
                            """,
                            (
                                upd_acct, upd_email.strip().lower() or None, upd_phone.strip() or None,
                                1 if upd_primary else 0, upd_flag, datetime.now().isoformat(timespec="seconds"), chosen_cid,
                            ),
                        )
                        conn.commit()
                    st.cache_data.clear()
                    st.success(f"Updated **{chosen_cid}** in SQLite — CRM Health Score refreshed!")
                    st.rerun()

    # ---- Tab 3: Add / Update Order (direct SQLite write) ----
    with tab_order_crud:
        o_left, o_right = st.columns(2)

        with o_left:
            st.markdown("#### ➕ Book New Order")
            with st.form("add_order_form", clear_on_submit=True):
                o_acct_sel = st.selectbox("Account", (accounts_df["account_id"] + " — " + accounts_df["account_name"]).tolist(), key="ord_acct")
                o_rep_sel = st.selectbox("Sales Rep", (reps_df["rep_id"] + " — " + reps_df["rep_name"]).tolist(), key="ord_rep")
                o_prod = st.selectbox("Product Line", all_products)
                o_deal = st.selectbox("Deal Type", ["New Logo", "Expansion", "Renewal"])
                o_status = st.selectbox("Order Status", ["Closed Won", "In Fulfillment", "Pending"])
                o_qty = st.number_input("Quantity", min_value=1, max_value=100, value=1)
                o_price = st.number_input("Unit Price ($)", min_value=1000.0, max_value=500000.0, value=65000.0, step=1000.0)
                o_disc = st.slider("Discount (%)", min_value=0, max_value=50, value=10)
                submitted_ord = st.form_submit_button("Insert Order into SQLite", width="stretch", type="primary")

                if submitted_ord:
                    aid = o_acct_sel.split(" — ")[0]
                    rid = o_rep_sel.split(" — ")[0]
                    acct_meta = accounts_df.loc[accounts_df["account_id"] == aid].iloc[0]
                    disc_ratio = o_disc / 100.0
                    amt = round(o_qty * o_price * (1.0 - disc_ratio), 2)
                    cogs = round(amt * 0.30, 2)
                    gm = round(amt - cogs, 2)
                    existing_nums = orders_df["order_id"].str.extract(r"(\d+)$")[0].dropna().astype(int)
                    new_oid = f"ORD-2026-{int(existing_nums.max()) + 1:04d}"
                    today_s = date.today().isoformat()
                    with _get_conn() as conn:
                        conn.execute(
                            """
                            INSERT INTO orders (
                                order_id, account_id, rep_id, order_date, close_date, product_line, cloud_partner,
                                deal_type, segment, region, quantity, unit_price_usd, discount_pct,
                                order_amount_usd, cost_of_goods_usd, gross_margin_usd, order_status, sales_cycle_days, updated_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                new_oid, aid, rid, today_s, today_s if o_status != "Pending" else None,
                                o_prod, PRODUCT_TO_PARTNER.get(o_prod, "On-Prem / Hybrid"),
                                o_deal, acct_meta["segment"], acct_meta["region"], int(o_qty), float(o_price),
                                disc_ratio, amt, cogs, gm, o_status, 42, datetime.now().isoformat(timespec="seconds"),
                            ),
                        )
                        conn.commit()
                    st.cache_data.clear()
                    st.success(f"Inserted **{new_oid}** (${amt:,.0f}) into SQLite!")
                    st.rerun()

        with o_right:
            st.markdown("#### 🔄 Update Order Status / Discount")
            sorted_ord = orders_df.assign(_pri=orders_df["order_status"].isin(["Stale", "Pending"])).sort_values(["_pri", "order_date"], ascending=[False, False])
            ord_labels = [
                f"{r.order_id} | {r.order_status} | ${r.order_amount_usd:,.0f}"
                for r in sorted_ord.itertuples(index=False)
            ]
            chosen_olbl = st.selectbox("Select Order", ord_labels)
            chosen_oid = chosen_olbl.split(" | ")[0]
            curr_ord = orders_df.loc[orders_df["order_id"] == chosen_oid].iloc[0]

            with st.form("edit_order_form"):
                statuses = ["Closed Won", "In Fulfillment", "Pending", "Stale", "Cancelled"]
                s_idx = statuses.index(curr_ord["order_status"]) if curr_ord["order_status"] in statuses else 0
                upd_status = st.selectbox("Order Status", statuses, index=s_idx)
                upd_disc = st.slider("Discount (%)", min_value=0, max_value=50, value=int(round(curr_ord["discount_pct"] * 100)))
                submitted_oupd = st.form_submit_button("Update Order in SQLite", width="stretch")

                if submitted_oupd:
                    new_disc_r = upd_disc / 100.0
                    new_amt = round(curr_ord["quantity"] * curr_ord["unit_price_usd"] * (1.0 - new_disc_r), 2)
                    old_ratio = (curr_ord["cost_of_goods_usd"] / curr_ord["order_amount_usd"]) if curr_ord["order_amount_usd"] else 0.30
                    new_cogs = round(new_amt * old_ratio, 2)
                    new_gm = round(new_amt - new_cogs, 2)
                    with _get_conn() as conn:
                        conn.execute(
                            """
                            UPDATE orders
                            SET order_status = ?, discount_pct = ?, order_amount_usd = ?, cost_of_goods_usd = ?, gross_margin_usd = ?, updated_at = ?
                            WHERE order_id = ?
                            """,
                            (
                                upd_status, new_disc_r, new_amt, new_cogs, new_gm,
                                datetime.now().isoformat(timespec="seconds"), chosen_oid,
                            ),
                        )
                        conn.commit()
                    st.cache_data.clear()
                    st.success(f"Updated **{chosen_oid}** to `{upd_status}` (${new_amt:,.0f})!")
                    st.rerun()
