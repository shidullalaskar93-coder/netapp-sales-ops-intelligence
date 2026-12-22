# NetApp-Style Sales Operations & Revenue Intelligence Suite

[![Live Streamlit App](https://img.shields.io/badge/Live%20Demo-Streamlit%20Cloud-0067C5?style=for-the-badge&logo=streamlit&logoColor=white)](https://netapp-sales-ops-intelligence-i8q2newaury2ndkux3tdge.streamlit.app)
[![GitHub Repo](https://img.shields.io/badge/Source-GitHub-003B73?style=for-the-badge&logo=github&logoColor=white)](https://github.com/shidullalaskar93-coder/netapp-sales-ops-intelligence)

**Live Dashboard:** https://netapp-sales-ops-intelligence-i8q2newaury2ndkux3tdge.streamlit.app

An end-to-end, production-ready **Sales Operations, Revenue Analytics & CRM Hygiene** platform built for an enterprise Intelligent Data Infrastructure & Multicloud organization covering **Unified Storage, AI Data Pipelines, AWS, Azure, Google Cloud, and Data Security**.

This suite automates the core responsibilities of a **Sales Support & Operations Analyst**:
- **Executive Sales & Market Reporting** — Automated revenue, quota attainment, MoM/YoY growth, cloud partner ecosystem trends, and regional hub analytics (Americas, EMEA, APAC including Hyderabad & Bengaluru).
- **Expense Control, Labor Costs & Team Earnings** — Planned vs. actual OpEx variance, Labor % of Revenue tracking, and dynamic tiered commission calculations (`0.75x` / `1.00x` / `1.25x` / `1.50x`).
- **Customer Inquiry SLA & Support Analytics** — Resolution time vs. SLA targets, breach rate by product line, CSAT impact comparison, and live high/critical escalation queue.
- **CRM Database Maintenance & Hygiene** — Automated deduplication, E.164 phone standardization, email imputation, orphan account flagging, live **CRM Health Score** gauge, and an interactive **SQLite write-back console** to add/update contacts and orders directly.
- **One-Click Executive Reporting** — Styled multi-sheet Excel workbook (`.xlsx` via `openpyxl` with embedded charts and conditional highlights) and plain-text Executive Briefing Memo (`.txt`) generated dynamically from active dashboard filters.

---

## System Architecture

```mermaid
flowchart LR
    subgraph GEN["1. Data Simulation"]
        A["src/generate_data.py<br/>(Faker + NumPy Seeded)"] --> B["data/raw/*.csv<br/>7 CSVs + Injected Dirty CRM Data"]
    end

    subgraph ETL["2. ETL & CRM Hygiene"]
        B --> C["src/etl_pipeline.py<br/>(Dedup · Phone/Email Cleanup · FK Validation)"]
        C --> D[("data/sales_ops.db<br/>SQLite 3 Normalized Schema")]
        C --> E["etl_audit_log Table<br/>(Fixes, Drops & Flags)"]
    end

    subgraph SQL["3. Analytical Layer"]
        D --> F["sql/schema.sql<br/>(8 Tables · 11 Indexes · 3 Views)"]
        D --> G["sql/analytics_queries.sql<br/>(6 CTE + Window Function Queries)"]
    end

    subgraph APP["4. Presentation & Reporting"]
        D --> H["app.py<br/>Multi-Page Streamlit Executive Dashboard"]
        H <-->|"Live CRUD Write-Back"| D
        H --> I["src/report_generator.py<br/>Formatted Multi-Sheet Excel (.xlsx) & Briefing (.txt)"]
    end
```

---

## Project Structure

```text
netapp-sales-ops-intelligence/
├── .streamlit/
│   └── config.toml                 # Corporate Deep Navy (#003B73) & Cloud Blue (#0067C5) theme
├── data/
│   ├── raw/                        # Auto-generated synthetic CSVs (with dirty CRM test cases)
│   ├── etl_summary.json            # Latest ETL hygiene scorecard snapshot
│   └── sales_ops.db                # Normalized SQLite 3 database
├── exports/
│   └── Sales_Ops_Executive_Report.xlsx
├── sql/
│   ├── schema.sql                  # Normalized DDL schema, indexes & analytical views
│   └── analytics_queries.sql       # 6 business-critical CTE + Window Function queries
├── src/
│   ├── generate_data.py            # Synthetic enterprise cloud/storage data generator
│   ├── etl_pipeline.py             # CRM cleaning, deduplication, validation & SQLite load
│   └── report_generator.py         # openpyxl multi-sheet executive workbook generator
├── app.py                          # 4-page interactive Streamlit executive dashboard
├── requirements.txt
└── README.md
```

---

## Key SQL & Data Engineering Techniques

| # | Analytical Query (`sql/analytics_queries.sql`) | Core SQL Techniques |
|---|---|---|
| 1 | **Monthly Revenue vs. Quota & Growth** | Multi-CTEs, `SUM() OVER` running YTD, `LAG(..., 1)` MoM & `LAG(..., 12)` YoY |
| 2 | **Labor Cost & Expense Control Ratio** | Conditional `SUM()`, cross-table margin join, 3-month rolling `AVG() OVER` |
| 3 | **Team Earnings & Tiered Commissions** | Tiered `CASE` accelerator math, `RANK()` global/regional, `PERCENT_RANK()` |
| 4 | **Customer Inquiry SLA Compliance** | Conditional aggregations, share-of-volume `SUM() OVER ()`, `DENSE_RANK()` |
| 5 | **Market Segment Performance** | `LEFT JOIN`, revenue share window, margin & sales cycle velocity |
| 6 | **CRM Data Quality Audit** | `UNION ALL` audit framework, orphan FK checks, stale deal detection (`julianday`) |

### Deliberate Dirty CRM Data Handled by ETL
`src/generate_data.py` injects realistic CRM defects so `src/etl_pipeline.py` demonstrates genuine operational hygiene:
- **~6% missing contact emails** → imputed deterministically for linked accounts; flagged when unlinked.
- **Duplicate contact & order rows** → fuzzy-normalized deduplication keeping the highest-completeness / latest master record.
- **Inconsistent phone formats & casing** → standardized to clean E.164-style notation (`+1-XXX-XXX-XXXX`, `+91-XXXXX-XXXXX`, etc.).
- **Invalid / orphan `account_id` links** → safely nulled and surfaced as `Critical` flags for triage inside the interactive CRM Manager.
- **Stale pipeline (>90 days open) & >30% discount exceptions** → flagged automatically for governance review.

---

## KPI Definitions

- **Quota Attainment %** = `(Closed Won + In Fulfillment Bookings) / Prorated Team Quota × 100`
- **Net Operating Margin %** = `(Gross Margin − Actual OpEx & Labor) / Revenue × 100`
- **Labor Cost % of Revenue** = `Base Labor & Benefits Actual / Revenue × 100`
- **SLA Compliance %** = `(1 − Breached Inquiries / Total Inquiries) × 100`
- **CRM Health Score (0–100)** = Severity-weighted pass rate across 6 live SQL completeness & hygiene checks (`Critical`: 2.0×, `Warning`: 1.0×, `Info`: 0.6×).

### Tiered Commission Structure
| Quota Attainment | Multiplier | Tier Label |
|---|---|---|
| `< 80%` | `0.75×` base rate | Ramp / Below Target |
| `80% – 100%` | `1.00×` base rate | On-Target |
| `100% – 120%` | `1.25×` on over-attainment | Accelerator |
| `> 120%` | `1.50×` on revenue >120% | Super-Accelerator |

---

## Quickstart (Run in 3 Commands)

```bash
pip install -r requirements.txt
python src/generate_data.py && python src/etl_pipeline.py && python src/report_generator.py
streamlit run app.py
```

*(On Windows PowerShell 5.1, replace `&&` with `;`.)*

---

## Business Impact Summary

- **Eliminates manual spreadsheet consolidation** across regional sales, finance, and support teams — cutting weekly executive reporting prep from hours to **one click**.
- **Improves CRM data trustworthiness** via automated deduplication, contact standardization, and real-time hygiene scoring backed by SQLite audit logging.
- **Protects margins & SLA targets** by exposing budget variances, high-discount exceptions, stale deals, and overdue high-priority support tickets in a single pane of glass.
- **Empowers direct database stewardship** through validated in-app CRUD forms that persist immediately to `data/sales_ops.db` and update KPIs live.
