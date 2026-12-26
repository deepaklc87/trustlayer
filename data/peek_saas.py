"""Quick look at the SaaS database, and two traps in action."""
import duckdb

con = duckdb.connect("data/saas.duckdb", read_only=True)

print("Plans:")
print(con.sql("SELECT * FROM plans"))

# Trap 1: MRR. Annual plans pay 12 months at once, so one month's invoices are lumpy.
right_mrr = con.sql("""
    SELECT ROUND(SUM(
        CASE WHEN s.billing_cycle = 'annual'
             THEN p.price_per_seat_gbp * s.seats * 12 * 0.85 / 12
             ELSE p.price_per_seat_gbp * s.seats END), 2)
    FROM subscriptions s
    JOIN plans p ON p.plan_id = s.plan_id
    JOIN accounts a ON a.account_id = s.account_id
    WHERE s.end_date IS NULL AND NOT a.is_test_account
""").fetchall()[0][0]

wrong_mrr = con.sql("""
    SELECT ROUND(SUM(amount_gbp), 2)
    FROM invoices
    WHERE invoice_date BETWEEN '2025-12-01' AND '2025-12-31'
""").fetchall()[0][0]

print(f"Correct MRR (Dec 2025):               £{right_mrr:,.2f}")
print(f"Wrong (sum of Dec 2025 invoices):     £{wrong_mrr:,.2f}")

# Trap 2: customers. A plan change creates a new subscription row.
rows = con.sql("""
    SELECT COUNT(*) FROM subscriptions
    WHERE plan_id > 0 AND start_date <= '2025-12-31'
      AND (end_date IS NULL OR end_date >= '2025-01-01')
""").fetchall()[0][0]
customers = con.sql("""
    SELECT COUNT(DISTINCT s.account_id) FROM subscriptions s
    JOIN accounts a ON a.account_id = s.account_id
    WHERE s.plan_id > 0 AND s.start_date <= '2025-12-31'
      AND (s.end_date IS NULL OR s.end_date >= '2025-01-01')
      AND NOT a.is_test_account
""").fetchall()[0][0]

print(f"\nPaying customers in 2025 (correct):   {customers:,}")
print(f"Wrong (counting subscription rows):   {rows:,}")
con.close()