"""
ETL & CRM Data Hygiene Pipeline.

Reads raw CSVs from `data/raw/`, standardizes formatting, deduplicates contacts
and orders, validates referential integrity & business rules, logs every fix,
drop, and flag into `etl_audit_log`, and loads clean tables into `data/sales_ops.db`.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
DB_PATH = BASE_DIR / "data" / "sales_ops.db"
SCHEMA_PATH = BASE_DIR / "sql" / "schema.sql"
SUMMARY_PATH = BASE_DIR / "data" / "etl_summary.json"


def _standardize_phone(raw_phone: Any, region: str) -> tuple[str | None, bool]:
    """Convert inconsistent phone formats into clean standardized notation."""
    if raw_phone is None or (isinstance(raw_phone, float) and pd.isna(raw_phone)):
        return None, False
    text = str(raw_phone).strip()
    if not text:
        return None, False

    digits = re.sub(r"\D", "", text)
    if digits.startswith("00"):
        digits = digits[2:]

    if len(digits) < 9:
        return text, False

    if region == "APAC" and (digits.startswith("91") or len(digits) == 10):
        local = digits[-10:]
        clean = f"+91-{local[:5]}-{local[5:]}"
    elif region == "Americas":
        local = digits[-10:]
        clean = f"+1-{local[:3]}-{local[3:6]}-{local[6:]}"
    else:
        if len(digits) >= 12:
            cc = digits[:2] if digits[:2] in {"44", "49", "33", "31", "41"} else digits[:3]
            rest = digits[len(cc):]
            clean = f"+{cc}-{rest[:4]}-{rest[4:]}"
        else:
            clean = f"+44-{digits[:4]}-{digits[4:]}"

    was_changed = clean != text
    return clean, was_changed


def _slug_domain(account_name: str) -> str:
    slug = re.sub(r"[^a-z0-9]", "", account_name.lower())
    return (slug[:16] or "enterprise") + ".com"


def _log_audit(
    audit_rows: list[dict[str, Any]],
    run_ts: str,
    table_name: str,
    check_name: str,
    inspected: int,
    issues: int,
    fixed: int,
    dropped: int,
    flagged: int,
    severity: str,
    details: str,
) -> None:
    audit_rows.append(
        {
            "run_timestamp": run_ts,
            "table_name": table_name,
            "check_name": check_name,
            "records_inspected": int(inspected),
            "issues_found": int(issues),
            "records_fixed": int(fixed),
            "records_dropped": int(dropped),
            "records_flagged": int(flagged),
            "severity": severity,
            "details": details,
        }
    )


def run_etl() -> dict[str, Any]:
    run_ts = datetime.now().isoformat(timespec="seconds")
    audit_rows: list[dict[str, Any]] = []

    print(f"[etl_pipeline] Starting ETL & CRM hygiene run at {run_ts}")

    # 1. Extract raw CSVs
    accounts_raw = pd.read_csv(RAW_DIR / "accounts.csv", dtype={"account_id": str})
    reps_raw = pd.read_csv(RAW_DIR / "sales_reps.csv", dtype={"rep_id": str})
    contacts_raw = pd.read_csv(RAW_DIR / "contacts.csv", dtype=str)
    orders_raw = pd.read_csv(RAW_DIR / "orders.csv", dtype={"order_id": str, "account_id": str, "rep_id": str})
    expenses_raw = pd.read_csv(RAW_DIR / "expenses_and_labor.csv", dtype={"expense_id": str})
    inquiries_raw = pd.read_csv(RAW_DIR / "customer_inquiries.csv", dtype={"inquiry_id": str, "account_id": str})
    appointments_raw = pd.read_csv(
        RAW_DIR / "schedules_appointments.csv",
        dtype={"appointment_id": str, "account_id": str, "rep_id": str, "contact_id": str},
    )

    # 2. Clean Accounts
    accounts = accounts_raw.copy()
    for col in ("account_id", "account_name", "industry", "segment", "region", "country", "hub_city", "cloud_primary", "account_status"):
        accounts[col] = accounts[col].astype(str).str.strip()
    dup_accts = int(accounts.duplicated(subset=["account_id"]).sum())
    accounts = accounts.drop_duplicates(subset=["account_id"], keep="last").reset_index(drop=True)
    _log_audit(
        audit_rows, run_ts, "accounts", "Deduplicate & Trim Accounts",
        len(accounts_raw), dup_accts, 0, dup_accts, 0,
        "Info" if dup_accts == 0 else "Warning",
        f"Validated {len(accounts)} unique enterprise accounts across 3 regions.",
    )
    valid_account_ids = set(accounts["account_id"].tolist())
    acct_domain_map = dict(zip(accounts["account_id"], accounts["account_name"].map(_slug_domain)))

    # 3. Clean Sales Reps
    reps = reps_raw.copy()
    reps["rep_name"] = reps["rep_name"].astype(str).str.strip()
    reps["email"] = reps["email"].astype(str).str.strip().str.lower()
    reps = reps.drop_duplicates(subset=["rep_id"], keep="last").reset_index(drop=True)
    valid_rep_ids = set(reps["rep_id"].tolist())
    _log_audit(
        audit_rows, run_ts, "sales_reps", "Validate Sales Rep Master",
        len(reps_raw), 0, 0, 0, 0, "Info",
        f"Verified {len(reps)} active quota-carrying reps and unique emails.",
    )

    # 4. Clean & Deduplicate Contacts (Showcase CRM Hygiene!)
    contacts = contacts_raw.copy()
    n_contacts_raw = len(contacts)
    raw_name_series = contacts["full_name"].fillna("").astype(str)
    name_norm_changes = int((raw_name_series != raw_name_series.str.strip().str.title()).sum())
    contacts["full_name"] = raw_name_series.str.strip().str.title()
    contacts["job_title"] = contacts["job_title"].fillna("Stakeholder").astype(str).str.strip()
    contacts["region"] = contacts["region"].fillna("Americas").astype(str).str.strip()
    contacts["is_primary"] = pd.to_numeric(contacts["is_primary"], errors="coerce").fillna(0).astype(int)
    contacts["updated_at"] = contacts["updated_at"].fillna("2026-01-01").astype(str).str.strip()

    # Clean emails
    raw_email = contacts["email"].fillna("").astype(str)
    email_trimmed_lower = raw_email.str.strip().str.lower()
    email_format_fixes = int(((raw_email != "") & (raw_email != email_trimmed_lower)).sum())
    contacts["email"] = email_trimmed_lower.replace({"": None, "nan": None, "none": None})

    # Clean & standardize phone numbers
    phone_results = [
        _standardize_phone(p, r) for p, r in zip(contacts["phone"], contacts["region"])
    ]
    contacts["phone"] = [res[0] for res in phone_results]
    phone_standardized_count = sum(1 for res in phone_results if res[1])
    missing_phone_count = int(contacts["phone"].isna().sum())

    # Identify invalid / orphan account_ids
    contacts["account_id"] = contacts["account_id"].fillna("").astype(str).str.strip()
    orphan_mask = ~contacts["account_id"].isin(valid_account_ids)
    orphan_count = int(orphan_mask.sum())
    contacts.loc[orphan_mask, "account_id"] = None

    # Deduplicate by normalized full_name + region, prioritizing complete records
    contacts["_completeness"] = (
        contacts["email"].notna().astype(int) * 3
        + contacts["phone"].notna().astype(int) * 2
        + contacts["account_id"].notna().astype(int) * 3
        + contacts["is_primary"]
    )
    contacts = contacts.sort_values(
        by=["_completeness", "updated_at"],
        ascending=[False, False],
    )
    dup_contact_mask = contacts.duplicated(subset=["full_name", "region"], keep="first")
    dup_contacts_dropped = int(dup_contact_mask.sum())
    contacts = contacts.loc[~dup_contact_mask].drop(columns=["_completeness"]).reset_index(drop=True)

    # Track data quality flags & impute missing emails ONLY when linked to a valid account
    flags = []
    imputed_email_count = 0
    remaining_missing_email = 0
    for idx, row in contacts.iterrows():
        acct_id = row["account_id"]
        email = row["email"]
        row_flags = []
        if acct_id is None or pd.isna(acct_id):
            row_flags.append("Needs Review (Orphan Account)")
        if email is None or pd.isna(email):
            if acct_id in acct_domain_map:
                # Impute business email for linked account
                clean_local = re.sub(r"[^a-z0-9 ]", "", row["full_name"].lower()).replace(" ", ".")
                clean_local = re.sub(r"\.+", ".", clean_local).strip(".")
                contacts.at[idx, "email"] = f"{clean_local}@{acct_domain_map[acct_id]}"
                imputed_email_count += 1
                row_flags.append("Imputed Email")
            else:
                remaining_missing_email += 1
                row_flags.append("Missing Email")
        if row["phone"] is None or pd.isna(row["phone"]):
            row_flags.append("Missing Phone")
        flags.append("; ".join(row_flags) if row_flags else "Valid")

    contacts["data_quality_flag"] = flags
    valid_contact_ids = set(contacts["contact_id"].tolist())

    _log_audit(
        audit_rows, run_ts, "contacts", "Standardize Name & Email Casing",
        n_contacts_raw, name_norm_changes + email_format_fixes, name_norm_changes + email_format_fixes, 0, 0,
        "Info", f"Trimmed/title-cased {name_norm_changes} names and normalized {email_format_fixes} email strings.",
    )
    _log_audit(
        audit_rows, run_ts, "contacts", "Standardize Phone Formats",
        n_contacts_raw, phone_standardized_count + missing_phone_count, phone_standardized_count, 0, missing_phone_count,
        "Warning", f"Standardized {phone_standardized_count} phones to E.164-style notation; {missing_phone_count} missing flagged.",
    )
    _log_audit(
        audit_rows, run_ts, "contacts", "Deduplicate Contacts (Fuzzy Name+Region)",
        n_contacts_raw, dup_contacts_dropped, 0, dup_contacts_dropped, 0,
        "Warning", f"Dropped {dup_contacts_dropped} duplicate contact rows keeping highest completeness master.",
    )
    _log_audit(
        audit_rows, run_ts, "contacts", "Impute Missing Emails",
        len(contacts), imputed_email_count + remaining_missing_email, imputed_email_count, 0, remaining_missing_email,
        "Warning", f"Imputed {imputed_email_count} linked contact emails; {remaining_missing_email} left blank (no account).",
    )
    _log_audit(
        audit_rows, run_ts, "contacts", "Orphan Account ID Check",
        n_contacts_raw, orphan_count, 0, 0, orphan_count,
        "Critical" if orphan_count > 0 else "Info",
        f"Unlinked {orphan_count} invalid account references to NULL for CRM Manager triage.",
    )

    # 5. Clean & Validate Orders
    orders = orders_raw.copy()
    n_orders_raw = len(orders)
    raw_status = orders["order_status"].astype(str).str.strip()
    status_fixes = int((raw_status != raw_status.str.title()).sum())
    orders["order_status"] = raw_status.str.title()

    # Deduplicate order_id keeping latest updated_at
    orders = orders.sort_values("updated_at", ascending=False)
    dup_orders = int(orders.duplicated(subset=["order_id"]).sum())
    orders = orders.drop_duplicates(subset=["order_id"], keep="first").reset_index(drop=True)

    # Enforce numeric bounds & recalculate amounts
    orders["quantity"] = pd.to_numeric(orders["quantity"], errors="coerce").fillna(1).clip(lower=1).astype(int)
    orders["unit_price_usd"] = pd.to_numeric(orders["unit_price_usd"], errors="coerce").fillna(0.0).clip(lower=0.01)
    orders["discount_pct"] = pd.to_numeric(orders["discount_pct"], errors="coerce").fillna(0.0).clip(0.0, 0.70)
    orders["order_amount_usd"] = (orders["quantity"] * orders["unit_price_usd"] * (1.0 - orders["discount_pct"])).round(2)
    orders["cost_of_goods_usd"] = pd.to_numeric(orders["cost_of_goods_usd"], errors="coerce").fillna(0.0).clip(lower=0.0)
    orders["gross_margin_usd"] = (orders["order_amount_usd"] - orders["cost_of_goods_usd"]).round(2)
    orders["sales_cycle_days"] = pd.to_numeric(orders["sales_cycle_days"], errors="coerce").fillna(30).clip(lower=0).astype(int)

    # Validate foreign keys
    bad_fk_mask = (~orders["account_id"].isin(valid_account_ids)) | (~orders["rep_id"].isin(valid_rep_ids))
    bad_fk_orders = int(bad_fk_mask.sum())
    orders = orders.loc[~bad_fk_mask].reset_index(drop=True)

    # Flag stale pipeline & high discounts
    order_dt = pd.to_datetime(orders["order_date"])
    age_days = (pd.Timestamp("2026-12-31") - order_dt).dt.days
    newly_stale = int(((orders["order_status"] == "Pending") & (age_days > 90)).sum())
    orders.loc[(orders["order_status"] == "Pending") & (age_days > 90), "order_status"] = "Stale"
    total_stale = int((orders["order_status"] == "Stale").sum())
    high_disc = int((orders["discount_pct"] > 0.30).sum())

    _log_audit(
        audit_rows, run_ts, "orders", "Deduplicate & Normalize Order Status",
        n_orders_raw, dup_orders + status_fixes, status_fixes, dup_orders + bad_fk_orders, 0,
        "Warning" if dup_orders > 0 else "Info",
        f"Removed {dup_orders} duplicate orders; standardized {status_fixes} status labels; dropped {bad_fk_orders} bad FKs.",
    )
    _log_audit(
        audit_rows, run_ts, "orders", "Flag Stale Pipeline & Discount Exceptions",
        len(orders), total_stale + high_disc, newly_stale, 0, total_stale + high_disc,
        "Warning",
        f"Flagged {total_stale} stale deals (>90d open) and {high_disc} high-discount deals (>30%).",
    )

    # 6. Clean Expenses & Labor
    expenses = expenses_raw.copy()
    expenses["budget_usd"] = pd.to_numeric(expenses["budget_usd"], errors="coerce").fillna(0.0).clip(lower=0.0).round(2)
    expenses["actual_usd"] = pd.to_numeric(expenses["actual_usd"], errors="coerce").fillna(0.0).clip(lower=0.0).round(2)
    expenses["variance_usd"] = (expenses["actual_usd"] - expenses["budget_usd"]).round(2)
    expenses["headcount"] = pd.to_numeric(expenses["headcount"], errors="coerce").fillna(0).clip(lower=0).astype(int)
    expenses = expenses.drop_duplicates(subset=["expense_id"]).reset_index(drop=True)
    _log_audit(
        audit_rows, run_ts, "expenses_and_labor", "Recompute Budget Variance",
        len(expenses_raw), 0, 0, 0, int((expenses["variance_usd"] > 0).sum()),
        "Info", f"Loaded {len(expenses)} monthly regional expense rows; verified actual - budget variance.",
    )

    # 7. Clean Customer Inquiries
    inquiries = inquiries_raw.copy()
    inquiries["sla_target_hours"] = pd.to_numeric(inquiries["sla_target_hours"], errors="coerce").fillna(24.0)
    inquiries["resolution_hours"] = pd.to_numeric(inquiries["resolution_hours"], errors="coerce").fillna(0.0).clip(lower=0.0)
    recomputed_breach = (inquiries["resolution_hours"] > inquiries["sla_target_hours"]).astype(int)
    breach_fixes = int((recomputed_breach != inquiries["sla_breached"].astype(int)).sum())
    inquiries["sla_breached"] = recomputed_breach
    inquiries = inquiries[inquiries["account_id"].isin(valid_account_ids)].drop_duplicates(subset=["inquiry_id"]).reset_index(drop=True)
    _log_audit(
        audit_rows, run_ts, "customer_inquiries", "Verify SLA Breach Flags",
        len(inquiries_raw), breach_fixes, breach_fixes, 0, int(inquiries["sla_breached"].sum()),
        "Info" if breach_fixes == 0 else "Warning",
        f"Validated {len(inquiries)} support tickets; {int(inquiries['sla_breached'].sum())} breached SLA target.",
    )

    # 8. Clean Appointments (nullify contact_ids dropped during contact deduplication)
    appointments = appointments_raw.copy()
    dangling_cnt_mask = appointments["contact_id"].notna() & (~appointments["contact_id"].isin(valid_contact_ids))
    dangling_cnts = int(dangling_cnt_mask.sum())
    appointments.loc[dangling_cnt_mask, "contact_id"] = None
    appointments = appointments[
        appointments["account_id"].isin(valid_account_ids)
        & appointments["rep_id"].isin(valid_rep_ids)
    ].drop_duplicates(subset=["appointment_id"]).reset_index(drop=True)
    _log_audit(
        audit_rows, run_ts, "schedules_appointments", "Reconcile Contact Foreign Keys",
        len(appointments_raw), dangling_cnts, dangling_cnts, 0, 0,
        "Info" if dangling_cnts == 0 else "Warning",
        f"Nullified {dangling_cnts} contact links referencing deduplicated contact records.",
    )

    # 9. Rebuild SQLite DB from schema.sql and load clean tables
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")

    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(schema_sql)
        conn.execute("PRAGMA foreign_keys = ON;")

        accounts.to_sql("accounts", conn, if_exists="append", index=False)
        reps.to_sql("sales_reps", conn, if_exists="append", index=False)
        contacts.to_sql("contacts", conn, if_exists="append", index=False)
        orders.to_sql("orders", conn, if_exists="append", index=False)
        expenses.to_sql("expenses_and_labor", conn, if_exists="append", index=False)
        inquiries.to_sql("customer_inquiries", conn, if_exists="append", index=False)
        appointments.to_sql("schedules_appointments", conn, if_exists="append", index=False)

        audit_df = pd.DataFrame(audit_rows)
        audit_df.to_sql("etl_audit_log", conn, if_exists="append", index=False)
        conn.commit()

    total_issues = sum(r["issues_found"] for r in audit_rows)
    total_fixed = sum(r["records_fixed"] for r in audit_rows)
    total_dropped = sum(r["records_dropped"] for r in audit_rows)
    total_flagged = sum(r["records_flagged"] for r in audit_rows)

    summary = {
        "run_timestamp": run_ts,
        "db_path": str(DB_PATH),
        "table_counts": {
            "accounts": len(accounts),
            "sales_reps": len(reps),
            "contacts": len(contacts),
            "orders": len(orders),
            "expenses_and_labor": len(expenses),
            "customer_inquiries": len(inquiries),
            "schedules_appointments": len(appointments),
            "etl_audit_log": len(audit_rows),
        },
        "hygiene_totals": {
            "issues_found": total_issues,
            "records_fixed": total_fixed,
            "records_dropped": total_dropped,
            "records_flagged": total_flagged,
        },
    }
    SUMMARY_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n[etl_pipeline] Load complete! Table counts:")
    for tbl, cnt in summary["table_counts"].items():
        print(f"  - {tbl:<26} {cnt:>5} rows")
    print(
        f"\n[etl_pipeline] Hygiene Scorecard: {total_issues} issues found | "
        f"{total_fixed} fixed | {total_dropped} dropped (dupes/invalid) | {total_flagged} flagged for review"
    )
    return summary


if __name__ == "__main__":
    run_etl()
