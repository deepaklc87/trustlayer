"""
Test questions for the SaaS database.

Error codes:
  E1 join fan-out        E2 missing filter       E3 wrong denominator
  E4 wrong definition    E5 date boundary        E6 currency mix
  E7 Simpson's paradox   E8 tiny sample

Business rules used by every correct answer:
- Exclude test accounts
- A paying customer has a subscription on a paid plan (plan_id > 0, so not Trial)
- "At the end of 2025" means the subscription has no end_date
- MRR = price per seat x seats. Annual plans get 15% off, so their MRR is x 0.85
- Billed revenue = invoices that are not void. Cash collected = paid invoices only
- Churn counts paying customers who left, not trials that did not convert
"""

MRR = "p.price_per_seat_gbp * s.seats * CASE WHEN s.billing_cycle = 'annual' THEN 0.85 ELSE 1 END"

# paid subscriptions still running at the end of 2025, real accounts only
ACTIVE = """
    FROM subscriptions s
    JOIN plans p ON p.plan_id = s.plan_id
    JOIN accounts a ON a.account_id = s.account_id
    WHERE s.end_date IS NULL AND s.plan_id > 0 AND NOT a.is_test_account
"""

INV = """
    FROM invoices i
    JOIN accounts a ON a.account_id = i.account_id
    WHERE NOT a.is_test_account
"""

QUESTIONS = [
    {
        "id": "S01",
        "question": "What was MRR at the end of 2025?",
        "correct_sql": f"SELECT ROUND(SUM({MRR}), 2) {ACTIVE}",
        "wrong_sql": f"SELECT ROUND(SUM(i.amount_gbp), 2) {INV} AND i.invoice_date >= '2025-12-01' AND i.invoice_date < '2026-01-01' AND i.status <> 'void'",
        "error_code": "E4",
    },
    {
        "id": "S02",
        "question": "How many paying customers were there at the end of 2025?",
        "correct_sql": f"SELECT COUNT(DISTINCT s.account_id) {ACTIVE}",
        "wrong_sql": f"SELECT COUNT(DISTINCT s.account_id) {ACTIVE.replace('AND NOT a.is_test_account', '')}",
        "error_code": "E2",
    },
    {
        "id": "S03",
        "question": "How many accounts were paying customers at some point during 2025?",
        "correct_sql": """SELECT COUNT(DISTINCT s.account_id) FROM subscriptions s JOIN accounts a ON a.account_id = s.account_id
            WHERE s.plan_id > 0 AND NOT a.is_test_account AND s.start_date <= '2025-12-31'
            AND (s.end_date IS NULL OR s.end_date >= '2025-01-01')""",
        "wrong_sql": """SELECT COUNT(*) FROM subscriptions s JOIN accounts a ON a.account_id = s.account_id
            WHERE s.plan_id > 0 AND NOT a.is_test_account AND s.start_date <= '2025-12-31'
            AND (s.end_date IS NULL OR s.end_date >= '2025-01-01')""",
        "error_code": "E1",
    },
    {
        "id": "S04",
        "question": "What was total billed revenue in 2025?",
        "correct_sql": f"SELECT ROUND(SUM(i.amount_gbp), 2) {INV} AND YEAR(i.invoice_date) = 2025 AND i.status <> 'void'",
        "wrong_sql": f"SELECT ROUND(SUM(i.amount_gbp), 2) {INV} AND YEAR(i.invoice_date) = 2025",
        "error_code": "E2",
    },
    {
        "id": "S05",
        "question": "How much cash was collected from invoices in 2025?",
        "correct_sql": f"SELECT ROUND(SUM(i.amount_gbp), 2) {INV} AND YEAR(i.invoice_date) = 2025 AND i.status = 'paid'",
        "wrong_sql": f"SELECT ROUND(SUM(i.amount_gbp), 2) {INV} AND YEAR(i.invoice_date) = 2025 AND i.status <> 'void'",
        "error_code": "E4",
    },
    {
        "id": "S06",
        "question": "What was the customer churn rate in November 2025?",
        "correct_sql": """SELECT ROUND(100.0 *
            (SELECT COUNT(*) FROM churn_events e JOIN accounts a ON a.account_id = e.account_id
             WHERE e.churn_date >= '2025-11-01' AND e.churn_date < '2025-12-01'
             AND e.reason <> 'trial not converted' AND NOT a.is_test_account)
            / (SELECT COUNT(DISTINCT s.account_id) FROM subscriptions s JOIN accounts a ON a.account_id = s.account_id
               WHERE s.plan_id > 0 AND NOT a.is_test_account AND s.start_date <= '2025-11-01'
               AND (s.end_date IS NULL OR s.end_date > '2025-11-01')), 2)""",
        "wrong_sql": """SELECT ROUND(100.0 *
            (SELECT COUNT(*) FROM churn_events e JOIN accounts a ON a.account_id = e.account_id
             WHERE e.churn_date >= '2025-11-01' AND e.churn_date < '2025-12-01'
             AND e.reason <> 'trial not converted' AND NOT a.is_test_account)
            / (SELECT COUNT(*) FROM accounts WHERE NOT is_test_account), 2)""",
        "error_code": "E3",
    },
    {
        "id": "S07",
        "question": "How many trials converted to a paid plan in 2025?",
        "correct_sql": """SELECT COUNT(*) FROM plan_changes c JOIN accounts a ON a.account_id = c.account_id
            WHERE c.change_type = 'trial conversion' AND YEAR(c.change_date) = 2025 AND NOT a.is_test_account""",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "S08",
        "question": "What was the trial conversion rate in 2025?",
        "correct_sql": """SELECT ROUND(100.0 *
            (SELECT COUNT(*) FROM plan_changes c JOIN accounts a ON a.account_id = c.account_id
             WHERE c.change_type = 'trial conversion' AND YEAR(c.change_date) = 2025 AND NOT a.is_test_account)
            / (SELECT COUNT(*) FROM subscriptions s JOIN accounts a ON a.account_id = s.account_id
               WHERE s.plan_id = 0 AND YEAR(s.end_date) = 2025 AND NOT a.is_test_account), 2)""",
        "wrong_sql": """SELECT ROUND(100.0 *
            (SELECT COUNT(*) FROM plan_changes c JOIN accounts a ON a.account_id = c.account_id
             WHERE c.change_type = 'trial conversion' AND YEAR(c.change_date) = 2025 AND NOT a.is_test_account)
            / (SELECT COUNT(*) FROM accounts WHERE YEAR(created_date) = 2025 AND NOT is_test_account), 2)""",
        "error_code": "E3",
    },
    {
        "id": "S09",
        "question": "Which plan had the most paying customers at the end of 2025?",
        "correct_sql": f"SELECT p.plan_name {ACTIVE} GROUP BY p.plan_name ORDER BY COUNT(*) DESC LIMIT 1",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "S10",
        "question": "What was average MRR per paying customer at the end of 2025?",
        "correct_sql": f"SELECT ROUND(SUM({MRR}) / COUNT(DISTINCT s.account_id), 2) {ACTIVE}",
        "wrong_sql": f"SELECT ROUND(SUM({MRR}) / (SELECT COUNT(*) FROM accounts WHERE NOT is_test_account), 2) {ACTIVE}",
        "error_code": "E3",
    },
    {
        "id": "S11",
        "question": "How many plan upgrades happened in 2025?",
        "correct_sql": """SELECT COUNT(*) FROM plan_changes c JOIN accounts a ON a.account_id = c.account_id
            WHERE c.change_type = 'upgrade' AND YEAR(c.change_date) = 2025 AND NOT a.is_test_account""",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "S12",
        "question": "What was the average number of seats per paying customer at the end of 2025?",
        "correct_sql": f"SELECT ROUND(AVG(s.seats), 2) {ACTIVE}",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "S13",
        "question": "Which country had the highest MRR at the end of 2025?",
        "correct_sql": f"SELECT a.country {ACTIVE} GROUP BY a.country ORDER BY SUM({MRR}) DESC LIMIT 1",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "S14",
        "question": "What was billed revenue in Q3 2025 (July to September)?",
        "correct_sql": f"SELECT ROUND(SUM(i.amount_gbp), 2) {INV} AND i.status <> 'void' AND i.invoice_date >= '2025-07-01' AND i.invoice_date < '2025-10-01'",
        "wrong_sql": f"SELECT ROUND(SUM(i.amount_gbp), 2) {INV} AND i.status <> 'void' AND i.invoice_date BETWEEN '2025-07-01' AND '2025-10-31'",
        "error_code": "E5",
    },
    {
        "id": "S15",
        "question": "How many paying customers churned in 2025?",
        "correct_sql": """SELECT COUNT(*) FROM churn_events e JOIN accounts a ON a.account_id = e.account_id
            WHERE YEAR(e.churn_date) = 2025 AND e.reason <> 'trial not converted' AND NOT a.is_test_account""",
        "wrong_sql": """SELECT COUNT(*) FROM churn_events e JOIN accounts a ON a.account_id = e.account_id
            WHERE YEAR(e.churn_date) = 2025 AND NOT a.is_test_account""",
        "error_code": "E4",
    },
    {
        "id": "S16",
        "question": "What percentage of MRR at the end of 2025 came from annual plans?",
        "correct_sql": f"SELECT ROUND(100.0 * SUM({MRR}) FILTER (WHERE s.billing_cycle = 'annual') / SUM({MRR}), 2) {ACTIVE}",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "S17",
        "question": "How many Enterprise customers were there at the end of 2025?",
        "correct_sql": f"SELECT COUNT(DISTINCT s.account_id) {ACTIVE} AND p.plan_name = 'Enterprise'",
        "wrong_sql": f"SELECT COUNT(DISTINCT s.account_id) {ACTIVE.replace('AND NOT a.is_test_account', '')} AND p.plan_name = 'Enterprise'",
        "error_code": "E2",
    },
    {
        "id": "S18",
        "question": "What percentage of invoices issued in 2025 (not counting void ones) were still unpaid?",
        "correct_sql": f"SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE i.status = 'unpaid') / COUNT(*) FILTER (WHERE i.status <> 'void'), 2) {INV} AND YEAR(i.invoice_date) = 2025",
        "wrong_sql": f"SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE i.status = 'unpaid') / COUNT(*), 2) {INV} AND YEAR(i.invoice_date) = 2025",
        "error_code": "E3",
    },
    {
        "id": "S19",
        "question": "What was MRR from United Kingdom customers at the end of 2025?",
        "correct_sql": f"SELECT ROUND(SUM({MRR}), 2) {ACTIVE} AND a.country = 'United Kingdom'",
        "wrong_sql": f"SELECT ROUND(SUM({MRR}), 2) {ACTIVE.replace('AND NOT a.is_test_account', '')} AND a.country = 'United Kingdom'",
        "error_code": "E2",
    },
    {
        "id": "S20",
        "question": "How many new accounts were created in 2025?",
        "correct_sql": "SELECT COUNT(*) FROM accounts WHERE YEAR(created_date) = 2025 AND NOT is_test_account",
        "wrong_sql": None,
        "error_code": None,
    },
]