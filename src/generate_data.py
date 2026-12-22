"""
Synthetic Enterprise Cloud & Intelligent Data Infrastructure Data Generator.

Generates realistic, reproducible raw CSV datasets under `data/raw/`:
  - accounts.csv               (150 enterprise/mid-market/public sector accounts)
  - sales_reps.csv             (15 quota-carrying reps across Americas, EMEA, APAC)
  - contacts.csv               (~266 raw rows with ~5-6% injected dirty CRM defects)
  - orders.csv                 (~730 raw rows across Jan 2025 - Dec 2026 + dupes/dirty flags)
  - expenses_and_labor.csv     (216 rows: 12 months FY2026 x 3 regions x 6 cost categories)
  - customer_inquiries.csv     (440 support & SLA tickets across all 6 product lines)
  - schedules_appointments.csv (320 executive briefings, architecture reviews, QBRs, demos)
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from faker import Faker

# Deterministic seeds for reproducibility
SEED = 42
random.seed(SEED)
np.random.seed(SEED)
fake = Faker()
Faker.seed(SEED)

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"

REGIONS_CONFIG: dict[str, dict[str, Any]] = {
    "Americas": {
        "weight": 0.44,
        "countries": [
            ("United States", "San Jose"),
            ("United States", "New York"),
            ("United States", "Austin"),
            ("United States", "Seattle"),
            ("United States", "Chicago"),
            ("United States", "Washington D.C."),
            ("Canada", "Toronto"),
            ("Brazil", "Sao Paulo"),
        ],
        "phone_cc": "+1",
    },
    "EMEA": {
        "weight": 0.30,
        "countries": [
            ("United Kingdom", "London"),
            ("Germany", "Munich"),
            ("France", "Paris"),
            ("Netherlands", "Amsterdam"),
            ("Switzerland", "Zurich"),
            ("UAE", "Dubai"),
        ],
        "phone_cc": "+44",
    },
    "APAC": {
        "weight": 0.26,
        "countries": [
            ("India", "Hyderabad"),
            ("India", "Bengaluru"),
            ("India", "Hyderabad"),
            ("India", "Bengaluru"),
            ("India", "Mumbai"),
            ("Singapore", "Singapore"),
            ("Japan", "Tokyo"),
            ("Australia", "Sydney"),
        ],
        "phone_cc": "+91",
    },
}

PRODUCT_LINES = [
    ("Enterprise Storage", "On-Prem / Hybrid", 48000, 145000, 0.36, 0.21),
    ("AI Data Pipeline", "On-Prem / Hybrid", 62000, 185000, 0.30, 0.16),
    ("Cloud Storage (AWS)", "AWS", 26000, 92000, 0.28, 0.20),
    ("Cloud Storage (Azure)", "Azure", 25000, 88000, 0.29, 0.18),
    ("Cloud Storage (Google Cloud)", "Google Cloud", 28000, 96000, 0.27, 0.13),
    ("Data Security & Resilience", "On-Prem / Hybrid", 22000, 74000, 0.24, 0.12),
]

INDUSTRIES = [
    "Financial Services",
    "Cloud & SaaS",
    "Healthcare & Life Sciences",
    "Telecommunications",
    "Manufacturing & Auto",
    "Retail & E-Commerce",
    "Semiconductors & AI",
    "Government & Defense",
    "Energy & Utilities",
]

CLOUD_PRIMARIES = ["AWS", "Azure", "Google Cloud", "Hybrid / Multi-Cloud"]
SEGMENTS = ["Enterprise", "Mid-Market", "Public Sector"]
SEGMENT_WEIGHTS = [0.52, 0.32, 0.16]

INQUIRY_CATEGORIES = [
    "Technical Support",
    "Cloud Migration",
    "Performance Tuning",
    "Billing & Licensing",
    "Security & Compliance",
    "Renewal Inquiry",
]

SLA_TARGETS = {
    "Critical": 4.0,
    "High": 8.0,
    "Medium": 24.0,
    "Low": 48.0,
}

ASSIGNED_TEAMS = {
    "Enterprise Storage": "Core Infrastructure Support",
    "AI Data Pipeline": "AI & GPU Solutions Desk",
    "Cloud Storage (AWS)": "Cloud Ops — AWS Pod",
    "Cloud Storage (Azure)": "Cloud Ops — Azure Pod",
    "Cloud Storage (Google Cloud)": "Cloud Ops — GCP Pod",
    "Data Security & Resilience": "Cyber Resilience Escalation",
}

EXPENSE_CATEGORIES = [
    ("Base Labor & Benefits", "Field Sales", 0.56),
    ("Commissions & SPIFFs", "Field Sales", 0.18),
    ("Travel & Entertainment", "Field Sales", 0.06),
    ("Cloud Demo Infrastructure", "Cloud Engineering", 0.09),
    ("Events & Summits", "Marketing & Events", 0.07),
    ("CRM & Analytics Tools", "Sales Ops", 0.04),
]

MEETING_TYPES = [
    "Executive Briefing",
    "Cloud Architecture Review",
    "QBR",
    "Renewal Review",
    "AI Workload Discovery",
    "Product Demo",
]


def _pick_region() -> str:
    regions = list(REGIONS_CONFIG.keys())
    weights = [REGIONS_CONFIG[r]["weight"] for r in regions]
    return random.choices(regions, weights=weights, k=1)[0]


def _random_date(start: date, end: date) -> date:
    delta = (end - start).days
    return start + timedelta(days=random.randint(0, delta))


def _dirty_phone(country: str) -> str:
    """Return deliberately inconsistent raw phone formats for ETL standardization."""
    digits = "".join(str(random.randint(0, 9)) for _ in range(10))
    if country == "India":
        local = f"9{digits[1:]}"
        formats = [
            f"+91-{local[:5]}-{local[5:]}",
            f"0091 {local}",
            f"+91 ({local[:3]}) {local[3:6]}-{local[6:]}",
            f"91.{local[:5]}.{local[5:]}",
            local,
        ]
    elif country in ("United Kingdom", "Germany", "France", "Netherlands", "Switzerland", "UAE"):
        cc_map = {
            "United Kingdom": "44",
            "Germany": "49",
            "France": "33",
            "Netherlands": "31",
            "Switzerland": "41",
            "UAE": "971",
        }
        cc = cc_map[country]
        formats = [
            f"+{cc} {digits[:4]} {digits[4:]}",
            f"00{cc}-{digits[:3]}-{digits[3:6]}-{digits[6:]}",
            f"+{cc}.{digits[:4]}.{digits[4:]}",
            f"({cc}) {digits[:3]} {digits[3:]}",
        ]
    else:
        formats = [
            f"+1-{digits[:3]}-{digits[3:6]}-{digits[6:]}",
            f"({digits[:3]}) {digits[3:6]}-{digits[6:]}",
            f"{digits[:3]}.{digits[3:6]}.{digits[6:]}",
            f"1 {digits[:3]} {digits[3:6]} {digits[6:]}",
            digits,
        ]
    return random.choice(formats)


def generate_accounts(n: int = 150) -> pd.DataFrame:
    suffixes = [
        "Systems", "Technologies", "Financial Group", "Health", "Cloud Corp",
        "Holdings", "Digital", "Networks", "BioLabs", "Analytics", "Global",
    ]
    rows = []
    used_names = set()
    for i in range(1, n + 1):
        region = _pick_region()
        country, hub_city = random.choice(REGIONS_CONFIG[region]["countries"])
        segment = random.choices(SEGMENTS, weights=SEGMENT_WEIGHTS, k=1)[0]

        if segment == "Public Sector":
            industry = "Government & Defense"
            name = f"{hub_city} {random.choice(['Civic Data', 'Public Cloud', 'Federal Health', 'Transit', 'Defense'])} Agency"
        else:
            industry = random.choice([ind for ind in INDUSTRIES if ind != "Government & Defense"])
            name = f"{fake.company().split(',')[0]} {random.choice(suffixes)}"
        while name in used_names:
            name = f"{fake.last_name()} {random.choice(suffixes)}"
        used_names.add(name)

        rev_range = {
            "Enterprise": (800_000_000, 45_000_000_000),
            "Mid-Market": (50_000_000, 750_000_000),
            "Public Sector": (120_000_000, 6_000_000_000),
        }[segment]
        created = _random_date(date(2021, 1, 1), date(2025, 9, 30))
        status = random.choices(
            ["Active", "Prospect", "At Risk", "Churned"],
            weights=[0.78, 0.10, 0.08, 0.04],
            k=1,
        )[0]
        rows.append(
            {
                "account_id": f"ACC-{1000 + i}",
                "account_name": name,
                "industry": industry,
                "segment": segment,
                "region": region,
                "country": country,
                "hub_city": hub_city,
                "annual_revenue_usd": round(random.uniform(*rev_range), -4),
                "cloud_primary": random.choices(CLOUD_PRIMARIES, weights=[0.31, 0.27, 0.20, 0.22], k=1)[0],
                "account_status": status,
                "created_date": created.isoformat(),
                "updated_at": datetime(2026, 12, random.randint(1, 20), 9, 30).isoformat(),
            }
        )
    return pd.DataFrame(rows)


def generate_sales_reps() -> pd.DataFrame:
    roster = [
        # Americas (6)
        ("REP-01", "Elena Martinez", "Americas", "San Jose", "Enterprise AE", 2_600_000, 145_000, 0.090, "David Park"),
        ("REP-02", "Marcus Chen", "Americas", "San Jose", "AI Solutions Specialist", 2_400_000, 140_000, 0.095, "David Park"),
        ("REP-03", "Hannah Brooks", "Americas", "New York", "Enterprise AE", 2_500_000, 142_000, 0.090, "David Park"),
        ("REP-04", "Carlos Rivera", "Americas", "Austin", "Cloud Solutions AE", 1_900_000, 122_000, 0.085, "David Park"),
        ("REP-05", "Rachel Kim", "Americas", "Seattle", "Cloud Solutions AE", 2_000_000, 125_000, 0.085, "David Park"),
        ("REP-06", "Jordan Ellis", "Americas", "Washington D.C.", "Public Sector AE", 2_200_000, 130_000, 0.080, "David Park"),
        # EMEA (5)
        ("REP-07", "Oliver Bennett", "EMEA", "London", "Enterprise AE", 2_300_000, 132_000, 0.090, "Sofia Lindqvist"),
        ("REP-08", "Lukas Weber", "EMEA", "Munich", "AI Solutions Specialist", 2_100_000, 126_000, 0.095, "Sofia Lindqvist"),
        ("REP-09", "Camille Laurent", "EMEA", "Paris", "Cloud Solutions AE", 1_800_000, 118_000, 0.085, "Sofia Lindqvist"),
        ("REP-10", "Noor Al-Mansoor", "EMEA", "Dubai", "Enterprise AE", 1_950_000, 120_000, 0.085, "Sofia Lindqvist"),
        ("REP-11", "Sander De Vries", "EMEA", "Amsterdam", "Public Sector AE", 1_750_000, 115_000, 0.080, "Sofia Lindqvist"),
        # APAC (4 - featuring Hyderabad & Bengaluru hubs)
        ("REP-12", "Ananya Reddy", "APAC", "Hyderabad", "Enterprise AE", 2_000_000, 108_000, 0.090, "Kenji Sato"),
        ("REP-13", "Vikram Nair", "APAC", "Bengaluru", "AI Solutions Specialist", 2_150_000, 112_000, 0.095, "Kenji Sato"),
        ("REP-14", "Mei-Ling Tan", "APAC", "Singapore", "Cloud Solutions AE", 1_850_000, 116_000, 0.085, "Kenji Sato"),
        ("REP-15", "Rohan Kulkarni", "APAC", "Hyderabad", "Mid-Market AE", 1_550_000, 96_000, 0.080, "Kenji Sato"),
    ]
    rows = []
    for rep_id, name, region, hub, role, quota, salary, rate, mgr in roster:
        email = name.lower().replace(" ", ".").replace("-", "") + "@cloudinfra-corp.com"
        rows.append(
            {
                "rep_id": rep_id,
                "rep_name": name,
                "email": email,
                "region": region,
                "hub_city": hub,
                "role_title": role,
                "annual_quota_usd": quota,
                "base_salary_usd": salary,
                "commission_tier_rate": rate,
                "hire_date": _random_date(date(2019, 3, 1), date(2025, 2, 15)).isoformat(),
                "manager_name": mgr,
            }
        )
    return pd.DataFrame(rows)


def generate_contacts(accounts_df: pd.DataFrame, target_clean: int = 250) -> pd.DataFrame:
    """Generate ~250 base contacts + deliberately injected dirty CRM anomalies."""
    titles = [
        "VP of Cloud Infrastructure",
        "Chief Data Officer",
        "Director of Enterprise Storage",
        "Head of AI Platform Engineering",
        "IT Procurement Manager",
        "Cloud Architect",
        "VP of Information Security",
        "Director of FinOps",
    ]
    rows = []
    acct_records = accounts_df.to_dict("records")

    # Guarantee most accounts get a primary contact
    cnt_idx = 1
    for acct in acct_records[:142]:
        full_name = fake.name()
        domain = acct["account_name"].lower().replace(" ", "").replace("&", "").replace(".", "")[:16] + ".com"
        email = f"{full_name.lower().replace(' ', '.').replace(',', '')}@{domain}"
        rows.append(
            {
                "contact_id": f"CNT-{10000 + cnt_idx}",
                "account_id": acct["account_id"],
                "full_name": full_name,
                "job_title": random.choice(titles),
                "email": email,
                "phone": _dirty_phone(acct["country"]),
                "is_primary": 1,
                "region": acct["region"],
                "updated_at": _random_date(date(2026, 1, 1), date(2026, 12, 18)).isoformat(),
            }
        )
        cnt_idx += 1

    # Add secondary contacts up to target_clean
    while len(rows) < target_clean:
        acct = random.choice(acct_records)
        full_name = fake.name()
        domain = acct["account_name"].lower().replace(" ", "").replace("&", "").replace(".", "")[:16] + ".com"
        email = f"{full_name.lower().replace(' ', '.').replace(',', '')}@{domain}"
        rows.append(
            {
                "contact_id": f"CNT-{10000 + cnt_idx}",
                "account_id": acct["account_id"],
                "full_name": full_name,
                "job_title": random.choice(titles),
                "email": email,
                "phone": _dirty_phone(acct["country"]),
                "is_primary": 0,
                "region": acct["region"],
                "updated_at": _random_date(date(2026, 1, 1), date(2026, 12, 18)).isoformat(),
            }
        )
        cnt_idx += 1

    # Inject dirty CRM data:
    # 1. ~6% missing emails (15 contacts)
    for idx in random.sample(range(len(rows)), k=15):
        rows[idx]["email"] = "" if random.random() < 0.6 else None

    # 2. ~4% invalid / unlinked account IDs (10 contacts)
    for idx in random.sample(range(len(rows)), k=10):
        rows[idx]["account_id"] = random.choice(["ACC-9999", "ACC-0000", "UNKNOWN", ""])

    # 3. Inconsistent email/name whitespace & casing (~12% of records)
    for idx in random.sample(range(len(rows)), k=30):
        if rows[idx]["email"]:
            rows[idx]["email"] = f"  {rows[idx]['email'].upper()} "
        rows[idx]["full_name"] = f"  {rows[idx]['full_name'].upper()} "

    # 4. ~4% missing phones (9 contacts)
    for idx in random.sample(range(len(rows)), k=9):
        rows[idx]["phone"] = ""

    # 5. Inject 16 duplicate contacts with slight formatting noise
    for dup_src in random.sample(rows, k=16):
        dup = dict(dup_src)
        dup["contact_id"] = f"CNT-{10000 + cnt_idx}"
        dup["full_name"] = f" {dup_src['full_name'].strip().lower()} "
        dup["email"] = ""  # deliberately less complete so ETL keeps the cleaner master
        dup["is_primary"] = 0
        dup["updated_at"] = "2026-01-12"
        rows.append(dup)
        cnt_idx += 1

    random.shuffle(rows)
    return pd.DataFrame(rows)


def generate_orders(
    accounts_df: pd.DataFrame,
    reps_df: pd.DataFrame,
    n_2025: int = 300,
    n_2026: int = 415,
) -> pd.DataFrame:
    """Generate ~715 clean orders across FY2025-FY2026 + duplicate & dirty hygiene cases."""
    accts_by_region = {
        r: accounts_df[accounts_df["region"] == r].to_dict("records")
        for r in REGIONS_CONFIG
    }
    reps_by_region = {
        r: reps_df[reps_df["region"] == r].to_dict("records")
        for r in REGIONS_CONFIG
    }

    # Slight performance multipliers per rep so commission leaderboard spans all 4 tiers!
    rep_perf_weights = {
        "REP-01": 1.35, "REP-02": 1.25, "REP-03": 1.05, "REP-04": 0.92, "REP-05": 1.15, "REP-06": 0.78,
        "REP-07": 1.22, "REP-08": 1.08, "REP-09": 0.72, "REP-10": 0.98, "REP-11": 0.85,
        "REP-12": 1.42, "REP-13": 1.28, "REP-14": 1.02, "REP-15": 0.68,
    }

    prod_names = [p[0] for p in PRODUCT_LINES]
    prod_weights = [p[5] for p in PRODUCT_LINES]
    prod_lookup = {p[0]: p for p in PRODUCT_LINES}

    # Monthly seasonality weights (Q4 enterprise budget surge)
    month_weights = [0.68, 0.72, 0.96, 0.76, 0.82, 1.05, 0.78, 0.80, 1.08, 0.92, 1.15, 1.36]

    rows = []
    ord_counter = 1

    for year, count, growth_mult in [(2025, n_2025, 0.88), (2026, n_2026, 1.06)]:
        for _ in range(count):
            region = _pick_region()
            rep_pool = reps_by_region[region]
            rep = random.choices(
                rep_pool,
                weights=[rep_perf_weights[r["rep_id"]] for r in rep_pool],
                k=1,
            )[0]
            acct = random.choice(accts_by_region[region])
            month = random.choices(range(1, 13), weights=month_weights, k=1)[0]
            day = random.randint(1, 28)
            order_date = date(year, month, day)

            prod_name = random.choices(prod_names, weights=prod_weights, k=1)[0]
            _, cloud_partner, min_p, max_p, cogs_ratio, _ = prod_lookup[prod_name]

            # Boost AI Data Pipeline & GCP share in FY2026 for compelling YoY story
            if year == 2026 and prod_name in ("AI Data Pipeline", "Cloud Storage (Google Cloud)"):
                price_boost = 1.14
            else:
                price_boost = 1.0

            seg_mult = {"Enterprise": 1.18, "Mid-Market": 0.65, "Public Sector": 0.95}[acct["segment"]]
            qty = random.choices([1, 2, 3, 4], weights=[0.52, 0.28, 0.14, 0.06], k=1)[0]
            unit_price = round(random.uniform(min_p, max_p) * seg_mult * growth_mult * price_boost / max(1, qty * 0.68), -2)

            deal_type = random.choices(["New Logo", "Expansion", "Renewal"], weights=[0.30, 0.36, 0.34], k=1)[0]
            discount_pct = round(max(0.0, min(0.28, np.random.normal(0.11, 0.055))), 3)
            # Inject rare high-discount exceptions for governance audit
            if random.random() < 0.025:
                discount_pct = round(random.uniform(0.31, 0.42), 3)

            gross_list = unit_price * qty
            order_amount = round(gross_list * (1.0 - discount_pct), 2)
            cogs = round(order_amount * (cogs_ratio + random.uniform(-0.04, 0.05)), 2)
            gross_margin = round(order_amount - cogs, 2)

            # Status distribution (recent months can be Pending / In Fulfillment)
            if year == 2025:
                status = random.choices(["Closed Won", "Cancelled"], weights=[0.94, 0.06], k=1)[0]
            elif month <= 8:
                status = random.choices(["Closed Won", "Stale", "Cancelled"], weights=[0.88, 0.07, 0.05], k=1)[0]
            elif month <= 10:
                status = random.choices(["Closed Won", "In Fulfillment", "Pending", "Stale", "Cancelled"], weights=[0.74, 0.10, 0.06, 0.06, 0.04], k=1)[0]
            else:
                status = random.choices(["Closed Won", "In Fulfillment", "Pending", "Cancelled"], weights=[0.64, 0.18, 0.14, 0.04], k=1)[0]

            cycle_days = int(max(14, np.random.normal({"Enterprise": 68, "Mid-Market": 36, "Public Sector": 84}[acct["segment"]], 16)))
            close_date = (order_date + timedelta(days=random.randint(1, 14))).isoformat() if status in ("Closed Won", "In Fulfillment") else None

            # Inject dirty casing on ~3% of rows
            raw_status = status.lower() if random.random() < 0.03 else status

            rows.append(
                {
                    "order_id": f"ORD-{year}-{ord_counter:04d}",
                    "account_id": acct["account_id"],
                    "rep_id": rep["rep_id"],
                    "order_date": order_date.isoformat(),
                    "close_date": close_date,
                    "product_line": prod_name,
                    "cloud_partner": cloud_partner,
                    "deal_type": deal_type,
                    "segment": acct["segment"],
                    "region": region,
                    "quantity": qty,
                    "unit_price_usd": unit_price,
                    "discount_pct": discount_pct,
                    "order_amount_usd": order_amount,
                    "cost_of_goods_usd": cogs,
                    "gross_margin_usd": gross_margin,
                    "order_status": raw_status,
                    "sales_cycle_days": cycle_days,
                    "updated_at": datetime(2026, 12, random.randint(1, 22), random.randint(8, 18), 0).isoformat(),
                }
            )
            ord_counter += 1

    # Inject 10 duplicate order rows for ETL deduplication showcase
    for dup_src in random.sample(rows, k=10):
        dup = dict(dup_src)
        dup["updated_at"] = "2026-01-05T08:00:00"  # older timestamp
        rows.append(dup)

    random.shuffle(rows)
    return pd.DataFrame(rows)


def generate_expenses_and_labor(orders_df: pd.DataFrame) -> pd.DataFrame:
    """Generate 12 months (FY2026) of regional departmental expense & labor logs."""
    # Anchor budget realistically to ~34% of FY2026 closed-won revenue (~$12.5M-$15M OpEx)
    won_2026 = orders_df[
        (orders_df["order_date"].str.startswith("2026"))
        & (orders_df["order_status"].str.title().isin(["Closed Won", "In Fulfillment"]))
    ]
    annual_rev_by_region = won_2026.groupby("region")["order_amount_usd"].sum().to_dict()

    regional_hc = {"Americas": 38, "EMEA": 26, "APAC": 24}
    rows = []
    exp_idx = 1

    notes_pool = {
        "Base Labor & Benefits": [
            "Core payroll & statutory benefits",
            "Annual merit adjustments applied",
            "AI specialist hiring ramp (Hyderabad/San Jose)",
        ],
        "Commissions & SPIFFs": [
            "Monthly variable compensation accrual",
            "AI Pipeline SPIFF accelerator payout",
            "Q-end quota attainment bonus true-up",
        ],
        "Travel & Entertainment": [
            "Customer executive briefings & QBR travel",
            "Partner co-sell field visits",
            "Controlled virtual-first cadence",
        ],
        "Cloud Demo Infrastructure": [
            "AWS/Azure/GCP sandbox clusters",
            "GPU benchmark lab utilization spike",
            "Reserved instance optimization savings",
        ],
        "Events & Summits": [
            "INSIGHT-style customer user summit",
            "AWS re:Invent & Google Cloud Next sponsorship",
            "Regional AI roundtable dinners",
        ],
        "CRM & Analytics Tools": [
            "CRM seats, BI licenses & ETL tooling",
            "Data enrichment & hygiene automation license",
            "Standard recurring SaaS billing",
        ],
    }

    for month in range(1, 13):
        month_date = f"2026-{month:02d}-01"
        season_mult = 1.18 if month in (3, 6, 9, 11, 12) else 0.94

        for region in REGIONS_CONFIG:
            reg_rev = annual_rev_by_region.get(region, 8_000_000)
            monthly_budget_pool = (reg_rev * 0.36) / 12.0

            for category, dept, share in EXPENSE_CATEGORIES:
                budget = round(monthly_budget_pool * share * (1.12 if month in (6, 11, 12) and "Events" in category else 1.0), 2)
                # Realistic variance: slight overspend on Events/Cloud Demo, controlled labor
                if category == "Cloud Demo Infrastructure":
                    var_factor = np.random.normal(1.06, 0.08)
                elif category == "Events & Summits":
                    var_factor = np.random.normal(1.03, 0.11) * (1.15 if month in (5, 11) else 0.95)
                elif category == "Base Labor & Benefits":
                    var_factor = np.random.normal(0.99, 0.025)
                elif category == "Commissions & SPIFFs":
                    var_factor = np.random.normal(1.02 * season_mult, 0.09)
                else:
                    var_factor = np.random.normal(0.97, 0.06)

                actual = round(max(1000.0, budget * var_factor), 2)
                variance = round(actual - budget, 2)
                hc = regional_hc[region] if category == "Base Labor & Benefits" else (4 if category == "CRM & Analytics Tools" else 0)

                rows.append(
                    {
                        "expense_id": f"EXP-{exp_idx:04d}",
                        "month_date": month_date,
                        "region": region,
                        "department": dept,
                        "category": category,
                        "budget_usd": budget,
                        "actual_usd": actual,
                        "variance_usd": variance,
                        "headcount": hc,
                        "notes": random.choice(notes_pool[category]),
                    }
                )
                exp_idx += 1

    return pd.DataFrame(rows)


def generate_customer_inquiries(accounts_df: pd.DataFrame, n: int = 440) -> pd.DataFrame:
    acct_ids = accounts_df["account_id"].tolist()
    prod_names = [p[0] for p in PRODUCT_LINES]
    prod_weights = [p[5] for p in PRODUCT_LINES]

    rows = []
    for i in range(1, n + 1):
        prod = random.choices(prod_names, weights=prod_weights, k=1)[0]
        priority = random.choices(["Critical", "High", "Medium", "Low"], weights=[0.11, 0.25, 0.42, 0.22], k=1)[0]
        target_hrs = SLA_TARGETS[priority]
        created_day = _random_date(date(2026, 1, 1), date(2026, 12, 20))
        created_dt = datetime(created_day.year, created_day.month, created_day.day, random.randint(0, 23), random.randint(0, 59))

        # Slightly higher breach tendency for AI Data Pipeline & Critical tickets
        base_breach_prob = 0.14
        if prod == "AI Data Pipeline":
            base_breach_prob += 0.08
        if priority == "Critical":
            base_breach_prob += 0.10
        elif priority == "Low":
            base_breach_prob -= 0.07

        is_open = created_day >= date(2026, 11, 1) and random.random() < 0.52
        if is_open:
            status = random.choices(["Open", "In Progress", "Escalated"], weights=[0.38, 0.37, 0.25], k=1)[0]
            resolved_at = None
            res_hours = round(max(1.5, target_hrs * random.uniform(0.35, 1.85)), 1)
            breached = 1 if res_hours > target_hrs else 0
            csat = None
        else:
            status = random.choices(["Resolved", "Closed"], weights=[0.48, 0.52], k=1)[0]
            breached = 1 if random.random() < base_breach_prob else 0
            if breached:
                res_hours = round(target_hrs * random.uniform(1.12, 2.35), 1)
                csat = round(max(1.0, min(5.0, np.random.normal(3.15, 0.75))), 1)
            else:
                res_hours = round(target_hrs * random.uniform(0.18, 0.92), 1)
                csat = round(max(1.0, min(5.0, np.random.normal(4.45, 0.42))), 1)
            resolved_at = (created_dt + timedelta(hours=res_hours)).isoformat(timespec="minutes")

        rows.append(
            {
                "inquiry_id": f"INQ-{10000 + i}",
                "account_id": random.choice(acct_ids),
                "product_line": prod,
                "category": random.choice(INQUIRY_CATEGORIES),
                "priority": priority,
                "channel": random.choices(["Portal", "Email", "Phone", "Slack Connect"], weights=[0.42, 0.25, 0.18, 0.15], k=1)[0],
                "created_at": created_dt.isoformat(timespec="minutes"),
                "resolved_at": resolved_at,
                "sla_target_hours": target_hrs,
                "resolution_hours": res_hours,
                "sla_breached": breached,
                "status": status,
                "csat_score": csat,
                "assigned_team": ASSIGNED_TEAMS[prod],
            }
        )
    return pd.DataFrame(rows)


def generate_appointments(
    accounts_df: pd.DataFrame,
    reps_df: pd.DataFrame,
    contacts_df: pd.DataFrame,
    n: int = 320,
) -> pd.DataFrame:
    accts_by_region = {r: accounts_df[accounts_df["region"] == r].to_dict("records") for r in REGIONS_CONFIG}
    reps_by_region = {r: reps_df[reps_df["region"] == r].to_dict("records") for r in REGIONS_CONFIG}
    valid_contacts = contacts_df[contacts_df["account_id"].isin(accounts_df["account_id"])]
    contacts_by_acct = valid_contacts.groupby("account_id")["contact_id"].apply(list).to_dict()

    outcomes = {
        "Completed": [
            "Progressed to technical POC",
            "Confirmed FY2027 budget expansion",
            "Aligned on multicloud migration roadmap",
            "Executive sponsor approved security review",
        ],
        "Scheduled": ["Agenda distributed; awaiting architecture diagram"],
        "Rescheduled": ["Stakeholder conflict; moved to next sprint"],
        "No-Show": ["Follow-up outreach scheduled via Sales Ops"],
        "Cancelled": ["Consolidated into QBR review"],
    }

    rows = []
    for i in range(1, n + 1):
        region = _pick_region()
        acct = random.choice(accts_by_region[region])
        rep = random.choice(reps_by_region[region])
        c_list = contacts_by_acct.get(acct["account_id"], [])
        contact_id = random.choice(c_list) if c_list else None
        sched_date = _random_date(date(2026, 1, 1), date(2026, 12, 31))
        if sched_date > date(2026, 12, 22):
            status = "Scheduled"
        else:
            status = random.choices(["Completed", "Rescheduled", "No-Show", "Cancelled"], weights=[0.74, 0.12, 0.06, 0.08], k=1)[0]

        rows.append(
            {
                "appointment_id": f"APT-{i:04d}",
                "account_id": acct["account_id"],
                "rep_id": rep["rep_id"],
                "contact_id": contact_id,
                "meeting_type": random.choice(MEETING_TYPES),
                "scheduled_date": sched_date.isoformat(),
                "duration_minutes": random.choice([30, 45, 60, 90]),
                "status": status,
                "region": region,
                "outcome_notes": random.choice(outcomes[status]),
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[generate_data] Writing synthetic enterprise datasets to {RAW_DIR} ...")

    accounts_df = generate_accounts(150)
    reps_df = generate_sales_reps()
    contacts_df = generate_contacts(accounts_df, target_clean=250)
    orders_df = generate_orders(accounts_df, reps_df, n_2025=300, n_2026=415)
    expenses_df = generate_expenses_and_labor(orders_df)
    inquiries_df = generate_customer_inquiries(accounts_df, n=440)
    appointments_df = generate_appointments(accounts_df, reps_df, contacts_df, n=320)

    datasets = {
        "accounts.csv": accounts_df,
        "sales_reps.csv": reps_df,
        "contacts.csv": contacts_df,
        "orders.csv": orders_df,
        "expenses_and_labor.csv": expenses_df,
        "customer_inquiries.csv": inquiries_df,
        "schedules_appointments.csv": appointments_df,
    }
    for filename, df in datasets.items():
        path = RAW_DIR / filename
        df.to_csv(path, index=False)
        print(f"  -> {filename:<28} {len(df):>5} rows")

    print("[generate_data] Done! Injected CRM anomalies ready for ETL hygiene cleaning.")


if __name__ == "__main__":
    main()
