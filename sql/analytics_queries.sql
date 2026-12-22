-- ============================================================================
-- NetApp-Style Sales Operations & Revenue Intelligence Suite
-- 6 Business-Critical Analytical SQL Queries (CTEs & Window Functions)
-- ============================================================================

-- ============================================================================
-- QUERY 1: Monthly Revenue vs. Quota, Running YTD Total, MoM & YoY Growth
-- Techniques: CTEs, SUM() OVER, LAG() OVER (1-month & 12-month offsets)
-- ============================================================================
WITH monthly_actuals AS (
    SELECT
        strftime('%Y-%m', order_date) AS year_month,
        strftime('%Y', order_date) AS fiscal_year,
        ROUND(SUM(order_amount_usd), 2) AS actual_revenue_usd,
        ROUND(SUM(gross_margin_usd), 2) AS gross_margin_usd,
        COUNT(DISTINCT order_id) AS deal_count,
        COUNT(DISTINCT account_id) AS active_accounts
    FROM orders
    WHERE order_status IN ('Closed Won', 'In Fulfillment')
    GROUP BY 1, 2
),
monthly_quota AS (
    SELECT ROUND(SUM(annual_quota_usd) / 12.0, 2) AS target_monthly_quota_usd
    FROM sales_reps
),
with_growth AS (
    SELECT
        ma.year_month,
        ma.fiscal_year,
        ma.actual_revenue_usd,
        mq.target_monthly_quota_usd,
        ROUND(ma.actual_revenue_usd / mq.target_monthly_quota_usd * 100.0, 1) AS quota_attainment_pct,
        ROUND(SUM(ma.actual_revenue_usd) OVER (
            PARTITION BY ma.fiscal_year
            ORDER BY ma.year_month
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ), 2) AS ytd_revenue_usd,
        LAG(ma.actual_revenue_usd, 1) OVER (ORDER BY ma.year_month) AS prev_month_revenue_usd,
        LAG(ma.actual_revenue_usd, 12) OVER (ORDER BY ma.year_month) AS prev_year_revenue_usd,
        ma.deal_count,
        ma.active_accounts
    FROM monthly_actuals ma
    CROSS JOIN monthly_quota mq
)
SELECT
    year_month,
    actual_revenue_usd,
    target_monthly_quota_usd,
    quota_attainment_pct,
    ytd_revenue_usd,
    ROUND((actual_revenue_usd - prev_month_revenue_usd) / NULLIF(prev_month_revenue_usd, 0) * 100.0, 2) AS mom_growth_pct,
    ROUND((actual_revenue_usd - prev_year_revenue_usd) / NULLIF(prev_year_revenue_usd, 0) * 100.0, 2) AS yoy_growth_pct,
    deal_count,
    active_accounts
FROM with_growth
ORDER BY year_month;


-- ============================================================================
-- QUERY 2: Labor Cost & Expense Control Ratio (% of Revenue & Budget Variance)
-- Techniques: Multi-CTE Aggregation, Conditional SUM, Rolling 3-Month Ratio
-- ============================================================================
WITH monthly_rev AS (
    SELECT
        strftime('%Y-%m-01', order_date) AS month_date,
        region,
        SUM(order_amount_usd) AS revenue_usd,
        SUM(gross_margin_usd) AS gross_margin_usd
    FROM orders
    WHERE order_status IN ('Closed Won', 'In Fulfillment')
    GROUP BY 1, 2
),
monthly_exp AS (
    SELECT
        month_date,
        region,
        SUM(budget_usd) AS total_budget_usd,
        SUM(actual_usd) AS total_actual_expense_usd,
        SUM(CASE WHEN category = 'Base Labor & Benefits' THEN actual_usd ELSE 0 END) AS labor_cost_usd,
        SUM(CASE WHEN category = 'Commissions & SPIFFs' THEN actual_usd ELSE 0 END) AS commission_cost_usd,
        SUM(variance_usd) AS budget_variance_usd,
        SUM(headcount) AS total_headcount
    FROM expenses_and_labor
    GROUP BY 1, 2
),
combined AS (
    SELECT
        e.month_date,
        e.region,
        ROUND(COALESCE(r.revenue_usd, 0), 2) AS revenue_usd,
        ROUND(e.total_budget_usd, 2) AS total_budget_usd,
        ROUND(e.total_actual_expense_usd, 2) AS total_actual_expense_usd,
        ROUND(e.labor_cost_usd, 2) AS labor_cost_usd,
        ROUND(e.budget_variance_usd, 2) AS budget_variance_usd,
        ROUND(e.budget_variance_usd / NULLIF(e.total_budget_usd, 0) * 100.0, 2) AS variance_pct,
        ROUND(e.labor_cost_usd / NULLIF(r.revenue_usd, 0) * 100.0, 2) AS labor_pct_of_revenue,
        ROUND(e.total_actual_expense_usd / NULLIF(r.revenue_usd, 0) * 100.0, 2) AS opex_pct_of_revenue,
        ROUND(COALESCE(r.gross_margin_usd, 0) - e.total_actual_expense_usd, 2) AS net_contribution_usd
    FROM monthly_exp e
    LEFT JOIN monthly_rev r
        ON e.month_date = r.month_date AND e.region = r.region
)
SELECT
    month_date,
    region,
    revenue_usd,
    total_budget_usd,
    total_actual_expense_usd,
    budget_variance_usd,
    variance_pct,
    labor_cost_usd,
    labor_pct_of_revenue,
    opex_pct_of_revenue,
    net_contribution_usd,
    ROUND(AVG(labor_pct_of_revenue) OVER (
        PARTITION BY region
        ORDER BY month_date
        ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
    ), 2) AS rolling_3m_labor_pct
FROM combined
ORDER BY month_date, region;


-- ============================================================================
-- QUERY 3: Team Earnings & Tiered Commission Payout Calculation (FY2026)
-- Tier Structure:
--   < 80% quota  -> 0.75x base commission rate (Under-Accelerator)
--   80% - 100%   -> 1.00x base commission rate (On-Target)
--   100% - 120%  -> 1.25x accelerator on revenue above 100% quota
--   > 120%       -> 1.50x super-accelerator on revenue above 120% quota
-- Techniques: CTEs, Tiered CASE Math, RANK() / PERCENT_RANK() Window Functions
-- ============================================================================
WITH rep_bookings AS (
    SELECT
        rep_id,
        COUNT(order_id) AS deals_won,
        SUM(order_amount_usd) AS total_bookings_usd,
        AVG(discount_pct) AS avg_discount_pct,
        AVG(sales_cycle_days) AS avg_cycle_days
    FROM orders
    WHERE order_status IN ('Closed Won', 'In Fulfillment')
      AND strftime('%Y', order_date) = '2026'
    GROUP BY rep_id
),
commission_calc AS (
    SELECT
        r.rep_id,
        r.rep_name,
        r.region,
        r.hub_city,
        r.role_title,
        r.annual_quota_usd,
        r.base_salary_usd,
        r.commission_tier_rate,
        COALESCE(b.deals_won, 0) AS deals_won,
        COALESCE(b.total_bookings_usd, 0) AS bookings_usd,
        COALESCE(b.avg_discount_pct, 0) AS avg_discount_pct,
        COALESCE(b.total_bookings_usd, 0) / r.annual_quota_usd AS attainment_ratio,
        CASE
            WHEN COALESCE(b.total_bookings_usd, 0) < 0.80 * r.annual_quota_usd THEN
                COALESCE(b.total_bookings_usd, 0) * r.commission_tier_rate * 0.75
            WHEN COALESCE(b.total_bookings_usd, 0) <= r.annual_quota_usd THEN
                COALESCE(b.total_bookings_usd, 0) * r.commission_tier_rate
            WHEN COALESCE(b.total_bookings_usd, 0) <= 1.20 * r.annual_quota_usd THEN
                (r.annual_quota_usd * r.commission_tier_rate)
                + ((COALESCE(b.total_bookings_usd, 0) - r.annual_quota_usd) * r.commission_tier_rate * 1.25)
            ELSE
                (r.annual_quota_usd * r.commission_tier_rate)
                + (0.20 * r.annual_quota_usd * r.commission_tier_rate * 1.25)
                + ((COALESCE(b.total_bookings_usd, 0) - 1.20 * r.annual_quota_usd) * r.commission_tier_rate * 1.50)
        END AS commission_payout_usd
    FROM sales_reps r
    LEFT JOIN rep_bookings b ON r.rep_id = b.rep_id
)
SELECT
    RANK() OVER (ORDER BY bookings_usd DESC) AS global_rank,
    RANK() OVER (PARTITION BY region ORDER BY bookings_usd DESC) AS regional_rank,
    rep_id,
    rep_name,
    region,
    role_title,
    deals_won,
    ROUND(annual_quota_usd, 2) AS annual_quota_usd,
    ROUND(bookings_usd, 2) AS bookings_usd,
    ROUND(attainment_ratio * 100.0, 1) AS quota_attainment_pct,
    CASE
        WHEN attainment_ratio >= 1.20 THEN 'Super-Accelerator (1.50x)'
        WHEN attainment_ratio >= 1.00 THEN 'Accelerator (1.25x)'
        WHEN attainment_ratio >= 0.80 THEN 'On-Target (1.00x)'
        ELSE 'Ramp / Below Target (0.75x)'
    END AS commission_tier,
    ROUND(base_salary_usd, 2) AS base_salary_usd,
    ROUND(commission_payout_usd, 2) AS commission_payout_usd,
    ROUND(base_salary_usd + commission_payout_usd, 2) AS total_earnings_usd,
    ROUND(PERCENT_RANK() OVER (ORDER BY bookings_usd) * 100.0, 1) AS percentile_rank
FROM commission_calc
ORDER BY bookings_usd DESC;


-- ============================================================================
-- QUERY 4: Customer Inquiry SLA Compliance & Resolution Time by Product Line
-- Techniques: CTEs, Conditional Aggregations, Share-of-Volume Window Function
-- ============================================================================
WITH product_sla AS (
    SELECT
        product_line,
        COUNT(*) AS total_inquiries,
        SUM(CASE WHEN status IN ('Resolved', 'Closed') THEN 1 ELSE 0 END) AS resolved_count,
        SUM(CASE WHEN status IN ('Open', 'In Progress', 'Escalated') THEN 1 ELSE 0 END) AS open_backlog_count,
        SUM(CASE WHEN priority IN ('Critical', 'High') AND status IN ('Open', 'In Progress', 'Escalated') THEN 1 ELSE 0 END) AS open_high_priority,
        SUM(sla_breached) AS sla_breaches,
        AVG(resolution_hours) AS avg_resolution_hrs,
        AVG(sla_target_hours) AS avg_sla_target_hrs,
        AVG(csat_score) AS avg_csat
    FROM customer_inquiries
    GROUP BY product_line
)
SELECT
    product_line,
    total_inquiries,
    ROUND(total_inquiries * 100.0 / SUM(total_inquiries) OVER (), 1) AS pct_of_total_volume,
    resolved_count,
    open_backlog_count,
    open_high_priority,
    sla_breaches,
    ROUND((1.0 - CAST(sla_breaches AS REAL) / NULLIF(total_inquiries, 0)) * 100.0, 1) AS sla_compliance_pct,
    ROUND(CAST(sla_breaches AS REAL) / NULLIF(total_inquiries, 0) * 100.0, 1) AS sla_breach_rate_pct,
    ROUND(avg_resolution_hrs, 1) AS avg_resolution_hours,
    ROUND(avg_sla_target_hrs, 1) AS avg_sla_target_hours,
    ROUND(avg_csat, 2) AS avg_csat_score,
    DENSE_RANK() OVER (ORDER BY (CAST(sla_breaches AS REAL) / NULLIF(total_inquiries, 0)) ASC) AS sla_health_rank
FROM product_sla
ORDER BY sla_compliance_pct DESC;


-- ============================================================================
-- QUERY 5: Market Segment Performance (Enterprise vs. Mid-Market vs. Public Sector)
-- Techniques: CTEs, Revenue Share Window Functions, Gross Margin %, Avg Deal Size
-- ============================================================================
WITH segment_metrics AS (
    SELECT
        a.segment,
        o.region,
        COUNT(DISTINCT a.account_id) AS total_accounts,
        COUNT(DISTINCT CASE WHEN o.order_status IN ('Closed Won', 'In Fulfillment') THEN o.account_id END) AS transacting_accounts,
        COUNT(CASE WHEN o.order_status IN ('Closed Won', 'In Fulfillment') THEN o.order_id END) AS won_deals,
        SUM(CASE WHEN o.order_status IN ('Closed Won', 'In Fulfillment') THEN o.order_amount_usd ELSE 0 END) AS total_revenue_usd,
        SUM(CASE WHEN o.order_status IN ('Closed Won', 'In Fulfillment') THEN o.gross_margin_usd ELSE 0 END) AS total_gross_margin_usd,
        AVG(CASE WHEN o.order_status IN ('Closed Won', 'In Fulfillment') THEN o.order_amount_usd END) AS avg_deal_size_usd,
        AVG(CASE WHEN o.order_status IN ('Closed Won', 'In Fulfillment') THEN o.discount_pct END) AS avg_discount_pct,
        AVG(CASE WHEN o.order_status IN ('Closed Won', 'In Fulfillment') THEN o.sales_cycle_days END) AS avg_cycle_days
    FROM accounts a
    LEFT JOIN orders o ON a.account_id = o.account_id
    GROUP BY a.segment, o.region
)
SELECT
    segment,
    COALESCE(region, 'Unassigned') AS region,
    total_accounts,
    transacting_accounts,
    won_deals,
    ROUND(total_revenue_usd, 2) AS total_revenue_usd,
    ROUND(total_revenue_usd * 100.0 / NULLIF(SUM(total_revenue_usd) OVER (), 0), 1) AS revenue_share_pct,
    ROUND(total_gross_margin_usd / NULLIF(total_revenue_usd, 0) * 100.0, 1) AS gross_margin_pct,
    ROUND(avg_deal_size_usd, 2) AS avg_deal_size_usd,
    ROUND(avg_discount_pct * 100.0, 1) AS avg_discount_pct,
    ROUND(avg_cycle_days, 1) AS avg_sales_cycle_days
FROM segment_metrics
WHERE region IS NOT NULL
ORDER BY total_revenue_usd DESC;


-- ============================================================================
-- QUERY 6: CRM Data Quality Audit (Orphans, Incomplete Contacts, Stale Orders)
-- Techniques: UNION ALL Audit Framework, Correlated Checks, Severity Tagging
-- ============================================================================
WITH audit_checks AS (
    SELECT
        'Contacts — Missing Email' AS audit_check,
        'contacts' AS table_name,
        COUNT(*) AS total_records,
        SUM(CASE WHEN email IS NULL OR TRIM(email) = '' THEN 1 ELSE 0 END) AS issue_count,
        'Warning' AS severity
    FROM contacts

    UNION ALL

    SELECT
        'Contacts — Missing Phone' AS audit_check,
        'contacts' AS table_name,
        COUNT(*) AS total_records,
        SUM(CASE WHEN phone IS NULL OR TRIM(phone) = '' THEN 1 ELSE 0 END) AS issue_count,
        'Warning' AS severity
    FROM contacts

    UNION ALL

    SELECT
        'Contacts — Orphan Account ID' AS audit_check,
        'contacts' AS table_name,
        COUNT(*) AS total_records,
        SUM(CASE WHEN account_id IS NULL
                  OR account_id NOT IN (SELECT account_id FROM accounts)
                 THEN 1 ELSE 0 END) AS issue_count,
        'Critical' AS severity
    FROM contacts

    UNION ALL

    SELECT
        'Orders — Stale Pipeline (>90 Days Open)' AS audit_check,
        'orders' AS table_name,
        COUNT(*) AS total_records,
        SUM(CASE WHEN order_status = 'Stale'
                  OR (order_status = 'Pending' AND julianday('2026-12-31') - julianday(order_date) > 90)
                 THEN 1 ELSE 0 END) AS issue_count,
        'Critical' AS severity
    FROM orders

    UNION ALL

    SELECT
        'Orders — High Discount Exception (>30%)' AS audit_check,
        'orders' AS table_name,
        COUNT(*) AS total_records,
        SUM(CASE WHEN discount_pct > 0.30 THEN 1 ELSE 0 END) AS issue_count,
        'Warning' AS severity
    FROM orders

    UNION ALL

    SELECT
        'Accounts — Active Without Primary Contact' AS audit_check,
        'accounts' AS table_name,
        COUNT(*) AS total_records,
        SUM(CASE WHEN account_status = 'Active'
                  AND account_id NOT IN (SELECT DISTINCT account_id FROM contacts WHERE is_primary = 1 AND account_id IS NOT NULL)
                 THEN 1 ELSE 0 END) AS issue_count,
        'Info' AS severity
    FROM accounts
)
SELECT
    audit_check,
    table_name,
    total_records,
    issue_count,
    ROUND(issue_count * 100.0 / NULLIF(total_records, 0), 2) AS issue_rate_pct,
    ROUND((1.0 - CAST(issue_count AS REAL) / NULLIF(total_records, 0)) * 100.0, 2) AS pass_rate_pct,
    severity
FROM audit_checks
ORDER BY
    CASE severity WHEN 'Critical' THEN 1 WHEN 'Warning' THEN 2 ELSE 3 END,
    issue_rate_pct DESC;
