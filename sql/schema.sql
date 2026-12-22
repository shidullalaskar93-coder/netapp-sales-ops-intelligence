-- ============================================================================
-- NetApp-Style Sales Operations & Revenue Intelligence Suite
-- Normalized Relational Schema (SQLite 3)
-- ============================================================================

PRAGMA foreign_keys = ON;

-- Drop existing tables in dependency-safe order for idempotent rebuilds
DROP VIEW IF EXISTS v_crm_health_summary;
DROP VIEW IF EXISTS v_rep_performance;
DROP VIEW IF EXISTS v_monthly_revenue;

DROP TABLE IF EXISTS etl_audit_log;
DROP TABLE IF EXISTS schedules_appointments;
DROP TABLE IF EXISTS customer_inquiries;
DROP TABLE IF EXISTS expenses_and_labor;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS contacts;
DROP TABLE IF EXISTS sales_reps;
DROP TABLE IF EXISTS accounts;

-- ----------------------------------------------------------------------------
-- 1. Accounts (Enterprise, Mid-Market, Public Sector Customers)
-- ----------------------------------------------------------------------------
CREATE TABLE accounts (
    account_id          TEXT PRIMARY KEY,
    account_name        TEXT NOT NULL,
    industry            TEXT NOT NULL,
    segment             TEXT NOT NULL CHECK (segment IN ('Enterprise', 'Mid-Market', 'Public Sector')),
    region              TEXT NOT NULL CHECK (region IN ('Americas', 'EMEA', 'APAC')),
    country             TEXT NOT NULL,
    hub_city            TEXT NOT NULL,
    annual_revenue_usd  REAL CHECK (annual_revenue_usd >= 0),
    cloud_primary       TEXT NOT NULL CHECK (cloud_primary IN ('AWS', 'Azure', 'Google Cloud', 'Hybrid / Multi-Cloud')),
    account_status      TEXT NOT NULL CHECK (account_status IN ('Active', 'Prospect', 'At Risk', 'Churned')),
    created_date        TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);

-- ----------------------------------------------------------------------------
-- 2. Sales Representatives (Quota-Carrying & Specialist Roles)
-- ----------------------------------------------------------------------------
CREATE TABLE sales_reps (
    rep_id                TEXT PRIMARY KEY,
    rep_name              TEXT NOT NULL,
    email                 TEXT UNIQUE NOT NULL,
    region                TEXT NOT NULL CHECK (region IN ('Americas', 'EMEA', 'APAC')),
    hub_city              TEXT NOT NULL,
    role_title            TEXT NOT NULL,
    annual_quota_usd      REAL NOT NULL CHECK (annual_quota_usd > 0),
    base_salary_usd       REAL NOT NULL CHECK (base_salary_usd >= 0),
    commission_tier_rate  REAL NOT NULL CHECK (commission_tier_rate BETWEEN 0 AND 0.50),
    hire_date             TEXT NOT NULL,
    manager_name          TEXT NOT NULL
);

-- ----------------------------------------------------------------------------
-- 3. Contacts (CRM Stakeholders linked to Accounts)
-- ----------------------------------------------------------------------------
CREATE TABLE contacts (
    contact_id          TEXT PRIMARY KEY,
    account_id          TEXT,
    full_name           TEXT NOT NULL,
    job_title           TEXT NOT NULL,
    email               TEXT,
    phone               TEXT,
    is_primary          INTEGER NOT NULL DEFAULT 0 CHECK (is_primary IN (0, 1)),
    region              TEXT NOT NULL CHECK (region IN ('Americas', 'EMEA', 'APAC')),
    data_quality_flag   TEXT NOT NULL DEFAULT 'Valid',
    updated_at          TEXT NOT NULL,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id) ON DELETE SET NULL
);

-- ----------------------------------------------------------------------------
-- 4. Orders (Closed Won, Pipeline, Fulfillment & Stale Deals)
-- ----------------------------------------------------------------------------
CREATE TABLE orders (
    order_id            TEXT PRIMARY KEY,
    account_id          TEXT NOT NULL,
    rep_id              TEXT NOT NULL,
    order_date          TEXT NOT NULL,
    close_date          TEXT,
    product_line        TEXT NOT NULL CHECK (product_line IN (
                            'Enterprise Storage',
                            'AI Data Pipeline',
                            'Cloud Storage (AWS)',
                            'Cloud Storage (Azure)',
                            'Cloud Storage (Google Cloud)',
                            'Data Security & Resilience'
                        )),
    cloud_partner       TEXT NOT NULL CHECK (cloud_partner IN ('AWS', 'Azure', 'Google Cloud', 'On-Prem / Hybrid')),
    deal_type           TEXT NOT NULL CHECK (deal_type IN ('New Logo', 'Expansion', 'Renewal')),
    segment             TEXT NOT NULL CHECK (segment IN ('Enterprise', 'Mid-Market', 'Public Sector')),
    region              TEXT NOT NULL CHECK (region IN ('Americas', 'EMEA', 'APAC')),
    quantity            INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_usd      REAL NOT NULL CHECK (unit_price_usd > 0),
    discount_pct        REAL NOT NULL DEFAULT 0.0 CHECK (discount_pct BETWEEN 0 AND 0.70),
    order_amount_usd    REAL NOT NULL CHECK (order_amount_usd >= 0),
    cost_of_goods_usd   REAL NOT NULL CHECK (cost_of_goods_usd >= 0),
    gross_margin_usd    REAL NOT NULL,
    order_status        TEXT NOT NULL CHECK (order_status IN ('Closed Won', 'Pending', 'In Fulfillment', 'Stale', 'Cancelled')),
    sales_cycle_days    INTEGER CHECK (sales_cycle_days >= 0),
    updated_at          TEXT NOT NULL,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id),
    FOREIGN KEY (rep_id) REFERENCES sales_reps(rep_id)
);

-- ----------------------------------------------------------------------------
-- 5. Expenses & Labor (Monthly Operating Costs vs. Budget)
-- ----------------------------------------------------------------------------
CREATE TABLE expenses_and_labor (
    expense_id          TEXT PRIMARY KEY,
    month_date          TEXT NOT NULL,
    region              TEXT NOT NULL CHECK (region IN ('Americas', 'EMEA', 'APAC')),
    department          TEXT NOT NULL,
    category            TEXT NOT NULL,
    budget_usd          REAL NOT NULL CHECK (budget_usd >= 0),
    actual_usd          REAL NOT NULL CHECK (actual_usd >= 0),
    variance_usd        REAL NOT NULL,
    headcount           INTEGER NOT NULL DEFAULT 0 CHECK (headcount >= 0),
    notes               TEXT
);

-- ----------------------------------------------------------------------------
-- 6. Customer Inquiries (Support Tickets & SLA Tracking)
-- ----------------------------------------------------------------------------
CREATE TABLE customer_inquiries (
    inquiry_id          TEXT PRIMARY KEY,
    account_id          TEXT NOT NULL,
    product_line        TEXT NOT NULL,
    category            TEXT NOT NULL,
    priority            TEXT NOT NULL CHECK (priority IN ('Critical', 'High', 'Medium', 'Low')),
    channel             TEXT NOT NULL CHECK (channel IN ('Portal', 'Email', 'Phone', 'Slack Connect')),
    created_at          TEXT NOT NULL,
    resolved_at         TEXT,
    sla_target_hours    REAL NOT NULL CHECK (sla_target_hours > 0),
    resolution_hours    REAL CHECK (resolution_hours >= 0),
    sla_breached        INTEGER NOT NULL DEFAULT 0 CHECK (sla_breached IN (0, 1)),
    status              TEXT NOT NULL CHECK (status IN ('Resolved', 'Closed', 'Open', 'In Progress', 'Escalated')),
    csat_score          REAL CHECK (csat_score BETWEEN 1.0 AND 5.0),
    assigned_team       TEXT NOT NULL,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id)
);

-- ----------------------------------------------------------------------------
-- 7. Sales Schedules & Appointments (Executive Briefings, QBRs, Demos)
-- ----------------------------------------------------------------------------
CREATE TABLE schedules_appointments (
    appointment_id      TEXT PRIMARY KEY,
    account_id          TEXT NOT NULL,
    rep_id              TEXT NOT NULL,
    contact_id          TEXT,
    meeting_type        TEXT NOT NULL,
    scheduled_date      TEXT NOT NULL,
    duration_minutes    INTEGER NOT NULL CHECK (duration_minutes > 0),
    status              TEXT NOT NULL CHECK (status IN ('Completed', 'Scheduled', 'Rescheduled', 'No-Show', 'Cancelled')),
    region              TEXT NOT NULL CHECK (region IN ('Americas', 'EMEA', 'APAC')),
    outcome_notes       TEXT,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id),
    FOREIGN KEY (rep_id) REFERENCES sales_reps(rep_id),
    FOREIGN KEY (contact_id) REFERENCES contacts(contact_id) ON DELETE SET NULL
);

-- ----------------------------------------------------------------------------
-- 8. ETL Data Hygiene Audit Log
-- ----------------------------------------------------------------------------
CREATE TABLE etl_audit_log (
    audit_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_timestamp       TEXT NOT NULL,
    table_name          TEXT NOT NULL,
    check_name          TEXT NOT NULL,
    records_inspected   INTEGER NOT NULL,
    issues_found        INTEGER NOT NULL,
    records_fixed       INTEGER NOT NULL,
    records_dropped     INTEGER NOT NULL,
    records_flagged     INTEGER NOT NULL,
    severity            TEXT NOT NULL CHECK (severity IN ('Info', 'Warning', 'Critical')),
    details             TEXT
);

-- ----------------------------------------------------------------------------
-- Performance Indexes
-- ----------------------------------------------------------------------------
CREATE INDEX idx_accounts_region_segment ON accounts(region, segment);
CREATE INDEX idx_contacts_account_id ON contacts(account_id);
CREATE INDEX idx_contacts_email ON contacts(email);
CREATE INDEX idx_orders_date ON orders(order_date);
CREATE INDEX idx_orders_region_product ON orders(region, product_line);
CREATE INDEX idx_orders_account_rep ON orders(account_id, rep_id);
CREATE INDEX idx_orders_status ON orders(order_status);
CREATE INDEX idx_expenses_month_region ON expenses_and_labor(month_date, region);
CREATE INDEX idx_inquiries_status_priority ON customer_inquiries(status, priority);
CREATE INDEX idx_inquiries_product_created ON customer_inquiries(product_line, created_at);
CREATE INDEX idx_appointments_date_rep ON schedules_appointments(scheduled_date, rep_id);

-- ----------------------------------------------------------------------------
-- Reusable Analytical Views
-- ----------------------------------------------------------------------------
CREATE VIEW v_monthly_revenue AS
SELECT
    strftime('%Y-%m', o.order_date) AS year_month,
    o.region,
    o.product_line,
    o.cloud_partner,
    o.segment,
    COUNT(o.order_id) AS order_count,
    ROUND(SUM(o.order_amount_usd), 2) AS total_revenue_usd,
    ROUND(SUM(o.gross_margin_usd), 2) AS total_gross_margin_usd,
    ROUND(AVG(o.discount_pct) * 100.0, 2) AS avg_discount_pct,
    ROUND(AVG(o.sales_cycle_days), 1) AS avg_sales_cycle_days
FROM orders o
WHERE o.order_status IN ('Closed Won', 'In Fulfillment')
GROUP BY 1, 2, 3, 4, 5;

CREATE VIEW v_rep_performance AS
WITH rep_orders AS (
    SELECT
        rep_id,
        strftime('%Y', order_date) AS fiscal_year,
        COUNT(*) AS closed_deals,
        SUM(order_amount_usd) AS booked_revenue_usd,
        SUM(gross_margin_usd) AS gross_margin_usd,
        AVG(discount_pct) AS avg_discount_pct
    FROM orders
    WHERE order_status IN ('Closed Won', 'In Fulfillment')
    GROUP BY rep_id, strftime('%Y', order_date)
)
SELECT
    r.rep_id,
    r.rep_name,
    r.region,
    r.hub_city,
    r.role_title,
    COALESCE(ro.fiscal_year, '2026') AS fiscal_year,
    r.annual_quota_usd,
    r.base_salary_usd,
    r.commission_tier_rate,
    COALESCE(ro.closed_deals, 0) AS closed_deals,
    ROUND(COALESCE(ro.booked_revenue_usd, 0), 2) AS booked_revenue_usd,
    ROUND(COALESCE(ro.booked_revenue_usd, 0) / r.annual_quota_usd * 100.0, 1) AS quota_attainment_pct,
    ROUND(COALESCE(ro.avg_discount_pct, 0) * 100.0, 1) AS avg_discount_pct
FROM sales_reps r
LEFT JOIN rep_orders ro ON r.rep_id = ro.rep_id;

CREATE VIEW v_crm_health_summary AS
SELECT
    'contacts' AS entity,
    COUNT(*) AS total_records,
    SUM(CASE WHEN email IS NULL OR TRIM(email) = '' THEN 1 ELSE 0 END) AS missing_email_count,
    SUM(CASE WHEN account_id IS NULL THEN 1 ELSE 0 END) AS orphan_records,
    SUM(CASE WHEN data_quality_flag <> 'Valid' THEN 1 ELSE 0 END) AS flagged_or_remediated_count
FROM contacts
UNION ALL
SELECT
    'orders' AS entity,
    COUNT(*) AS total_records,
    0 AS missing_email_count,
    SUM(CASE WHEN account_id IS NULL OR rep_id IS NULL THEN 1 ELSE 0 END) AS orphan_records,
    SUM(CASE WHEN order_status = 'Stale' THEN 1 ELSE 0 END) AS flagged_or_remediated_count
FROM orders;
