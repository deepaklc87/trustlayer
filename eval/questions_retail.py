"""
Test questions for the retail database.

Each question has the correct SQL. Most also have a WRONG version with one planted
mistake, tagged with an error code:
  E1 join fan-out        E2 missing filter       E3 wrong denominator
  E4 wrong definition    E5 date boundary        E6 currency mix
  E7 Simpson's paradox   E8 tiny sample

Business rules used by every correct answer:
- Revenue = order_total of COMPLETED orders, excluding test accounts
- GBP stores and EUR stores are reported separately, unless the question asks to convert
  (1 GBP = 1.17 EUR)
- An active customer placed a completed order in the last 90 days
"""

# orders that count as revenue: completed and not from a test account
GOOD = """
    FROM orders o
    JOIN customers c ON c.customer_id = o.customer_id
    WHERE o.status = 'completed' AND NOT c.is_test_account
"""

QUESTIONS = [
    {
        "id": "R01",
        "question": "What was total revenue from GBP stores in 2025?",
        "correct_sql": f"SELECT ROUND(SUM(o.order_total), 2) {GOOD} AND o.currency = 'GBP' AND YEAR(o.order_ts) = 2025",
        "wrong_sql": f"SELECT ROUND(SUM(o.order_total), 2) {GOOD.replace('WHERE', 'JOIN shipments s ON s.order_id = o.order_id WHERE')} AND o.currency = 'GBP' AND YEAR(o.order_ts) = 2025",
        "error_code": "E1",
    },
    {
        "id": "R02",
        "question": "How many completed orders were placed in 2025?",
        "correct_sql": f"SELECT COUNT(*) {GOOD} AND YEAR(o.order_ts) = 2025",
        "wrong_sql": "SELECT COUNT(*) FROM orders o WHERE YEAR(o.order_ts) = 2025",
        "error_code": "E2",
    },
    {
        "id": "R03",
        "question": "What was revenue in EUR from the Dublin store in 2025?",
        "correct_sql": f"SELECT ROUND(SUM(o.order_total), 2) {GOOD} AND o.store_id = (SELECT store_id FROM stores WHERE store_name = 'Dublin') AND YEAR(o.order_ts) = 2025",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "R04",
        "question": "What was total revenue across all stores in 2025, converted to GBP (1 GBP = 1.17 EUR)?",
        "correct_sql": f"SELECT ROUND(SUM(CASE WHEN o.currency = 'EUR' THEN o.order_total / 1.17 ELSE o.order_total END), 2) {GOOD} AND YEAR(o.order_ts) = 2025",
        "wrong_sql": f"SELECT ROUND(SUM(o.order_total), 2) {GOOD} AND YEAR(o.order_ts) = 2025",
        "error_code": "E6",
    },
    {
        "id": "R05",
        "question": "What was revenue from GBP stores in Q3 2025 (July to September)?",
        "correct_sql": f"SELECT ROUND(SUM(o.order_total), 2) {GOOD} AND o.currency = 'GBP' AND o.order_ts >= '2025-07-01' AND o.order_ts < '2025-10-01'",
        "wrong_sql": f"SELECT ROUND(SUM(o.order_total), 2) {GOOD} AND o.currency = 'GBP' AND o.order_ts >= '2025-07-01' AND o.order_ts < '2025-11-01'",
        "error_code": "E5",
    },
    {
        "id": "R06",
        "question": "How many unique customers placed a completed order in 2025?",
        "correct_sql": f"SELECT COUNT(DISTINCT o.customer_id) {GOOD} AND YEAR(o.order_ts) = 2025",
        "wrong_sql": "SELECT COUNT(DISTINCT o.customer_id) FROM orders o WHERE o.status = 'completed' AND YEAR(o.order_ts) = 2025",
        "error_code": "E2",
    },
    {
        "id": "R07",
        "question": "What was the average order value of completed orders at GBP stores in 2025?",
        "correct_sql": f"SELECT ROUND(AVG(o.order_total), 2) {GOOD} AND o.currency = 'GBP' AND YEAR(o.order_ts) = 2025",
        "wrong_sql": f"SELECT ROUND(AVG(o.order_total), 2) {GOOD.replace('WHERE', 'JOIN shipments s ON s.order_id = o.order_id WHERE')} AND o.currency = 'GBP' AND YEAR(o.order_ts) = 2025",
        "error_code": "E1",
    },
    {
        "id": "R08",
        "question": "Which product category had the highest revenue at GBP stores in 2025?",
        "correct_sql": f"""SELECT p.category {GOOD.replace('WHERE', 'JOIN order_items i ON i.order_id = o.order_id JOIN products p ON p.product_id = i.product_id WHERE')}
            AND o.currency = 'GBP' AND YEAR(o.order_ts) = 2025
            GROUP BY p.category ORDER BY SUM(i.line_total) DESC LIMIT 1""",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "R09",
        "question": "What percentage of all orders placed in 2025 were cancelled?",
        "correct_sql": "SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'cancelled') / COUNT(*), 2) FROM orders WHERE YEAR(order_ts) = 2025",
        "wrong_sql": "SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'cancelled') / COUNT(*) FILTER (WHERE status = 'completed'), 2) FROM orders WHERE YEAR(order_ts) = 2025",
        "error_code": "E3",
    },
    {
        "id": "R10",
        "question": "How much was refunded to customers of GBP stores in 2025, counting full refunds and partial returns?",
        "correct_sql": """SELECT ROUND(-SUM(r.refund_amount), 2) FROM returns r JOIN orders o ON o.order_id = r.order_id
            WHERE o.currency = 'GBP' AND YEAR(r.return_ts) = 2025""",
        "wrong_sql": """SELECT ROUND(-SUM(r.refund_amount), 2) FROM returns r JOIN orders o ON o.order_id = r.order_id
            WHERE o.currency = 'GBP' AND YEAR(r.return_ts) = 2025 AND r.return_type = 'full refund'""",
        "error_code": "E4",
    },
    {
        "id": "R11",
        "question": "What was net revenue from GBP stores in 2025 after taking off partial returns?",
        "correct_sql": f"""SELECT ROUND(
            (SELECT SUM(o.order_total) {GOOD} AND o.currency = 'GBP' AND YEAR(o.order_ts) = 2025)
            + (SELECT SUM(r.refund_amount) FROM returns r JOIN orders o ON o.order_id = r.order_id
               JOIN customers c ON c.customer_id = o.customer_id
               WHERE r.return_type = 'partial return' AND o.status = 'completed' AND NOT c.is_test_account
               AND o.currency = 'GBP' AND YEAR(o.order_ts) = 2025), 2)""",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "R12",
        "question": "Which store had the most completed orders in 2025?",
        "correct_sql": f"""SELECT st.store_name {GOOD.replace('WHERE', 'JOIN stores st ON st.store_id = o.store_id WHERE')}
            AND YEAR(o.order_ts) = 2025 GROUP BY st.store_name ORDER BY COUNT(*) DESC LIMIT 1""",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "R13",
        "question": "How many orders placed in 2025 were sent with Royal Mail?",
        "correct_sql": """SELECT COUNT(DISTINCT s.order_id) FROM shipments s JOIN orders o ON o.order_id = s.order_id
            WHERE s.carrier = 'Royal Mail' AND YEAR(o.order_ts) = 2025""",
        "wrong_sql": """SELECT COUNT(*) FROM shipments s JOIN orders o ON o.order_id = s.order_id
            WHERE s.carrier = 'Royal Mail' AND YEAR(o.order_ts) = 2025""",
        "error_code": "E1",
    },
    {
        "id": "R14",
        "question": "What was revenue from GBP stores in December 2025?",
        "correct_sql": f"SELECT ROUND(SUM(o.order_total), 2) {GOOD} AND o.currency = 'GBP' AND o.order_ts >= '2025-12-01' AND o.order_ts < '2026-01-01'",
        "wrong_sql": f"SELECT ROUND(SUM(o.order_total), 2) {GOOD} AND o.currency = 'GBP' AND o.order_ts BETWEEN '2025-12-01' AND '2025-12-31'",
        "error_code": "E5",
    },
    {
        "id": "R15",
        "question": "How many active customers were there at the end of 2025? (Active = a completed order in the last 90 days.)",
        "correct_sql": f"SELECT COUNT(DISTINCT o.customer_id) {GOOD} AND o.order_ts >= DATE '2026-01-01' - INTERVAL 90 DAY AND o.order_ts < '2026-01-01'",
        "wrong_sql": f"SELECT COUNT(DISTINCT o.customer_id) {GOOD}",
        "error_code": "E4",
    },
    {
        "id": "R16",
        "question": "By what percentage did GBP store revenue change from November to December 2025?",
        "correct_sql": f"""SELECT ROUND(100.0 * (dec - nov) / nov, 2) FROM (
            SELECT SUM(o.order_total) FILTER (WHERE o.order_ts >= '2025-11-01' AND o.order_ts < '2025-12-01') AS nov,
                   SUM(o.order_total) FILTER (WHERE o.order_ts >= '2025-12-01' AND o.order_ts < '2026-01-01') AS dec
            {GOOD} AND o.currency = 'GBP')""",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "R17",
        "question": "On average, how many items were in each completed order in 2025?",
        "correct_sql": f"SELECT ROUND(SUM(i.quantity) * 1.0 / COUNT(DISTINCT o.order_id), 2) {GOOD.replace('WHERE', 'JOIN order_items i ON i.order_id = o.order_id WHERE')} AND YEAR(o.order_ts) = 2025",
        "wrong_sql": f"SELECT ROUND(AVG(i.quantity), 2) {GOOD.replace('WHERE', 'JOIN order_items i ON i.order_id = o.order_id WHERE')} AND YEAR(o.order_ts) = 2025",
        "error_code": "E3",
    },
    {
        "id": "R18",
        "question": "Which region had the highest revenue from GBP stores in 2025?",
        "correct_sql": f"""SELECT st.region {GOOD.replace('WHERE', 'JOIN stores st ON st.store_id = o.store_id WHERE')}
            AND o.currency = 'GBP' AND YEAR(o.order_ts) = 2025 GROUP BY st.region ORDER BY SUM(o.order_total) DESC LIMIT 1""",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "R19",
        "question": "What percentage of 2025 revenue at GBP stores came from Electronics?",
        "correct_sql": f"""SELECT ROUND(100.0 * SUM(i.line_total) FILTER (WHERE p.category = 'Electronics') / SUM(i.line_total), 2)
            {GOOD.replace('WHERE', 'JOIN order_items i ON i.order_id = o.order_id JOIN products p ON p.product_id = i.product_id WHERE')}
            AND o.currency = 'GBP' AND YEAR(o.order_ts) = 2025""",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "R20",
        "question": "What was average revenue per buying customer at GBP stores in 2025?",
        "correct_sql": f"SELECT ROUND(SUM(o.order_total) / COUNT(DISTINCT o.customer_id), 2) {GOOD} AND o.currency = 'GBP' AND YEAR(o.order_ts) = 2025",
        "wrong_sql": f"SELECT ROUND(SUM(o.order_total) / (SELECT COUNT(*) FROM customers), 2) {GOOD} AND o.currency = 'GBP' AND YEAR(o.order_ts) = 2025",
        "error_code": "E3",
    },
]