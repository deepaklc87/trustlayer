"""
The business glossary: the company rules that TrustLayer knows and Agent A does not.
Real companies keep documents like this (a "metrics dictionary" or "semantic layer").
"""

GLOSSARY = {
    "retail": """
- Revenue means the order_total of completed orders only (status = 'completed'). Cancelled and refunded orders are not revenue.
- Always exclude test accounts (customers.is_test_account = TRUE).
- GBP stores and EUR stores are reported separately. Never add GBP and EUR together
  unless converting: 1 GBP = 1.17 EUR.
- Refunds are stored as negative numbers in returns.refund_amount.
- Orders can have several shipments. Joining orders to shipments repeats each order,
  so never SUM order_total after joining to shipments. Count orders with COUNT(DISTINCT order_id).
- order_ts is a timestamp. For a date range use order_ts >= start AND order_ts < day after the end.
  "<= '2025-12-31'" misses everything on 31 December after midnight.
- An active customer placed a completed order in the last 90 days before the date asked about.
""",
    "saas": """
- Always exclude test accounts (accounts.is_test_account = TRUE).
- A paying customer has a subscription with plan_id > 0. Plan 0 is a free Trial.
- A subscription is active at the end of 2025 when end_date IS NULL.
- price_per_seat_gbp is a monthly price per seat.
- MRR = price_per_seat_gbp x seats for monthly plans. Annual plans get 15% off,
  so their MRR = price_per_seat_gbp x seats x 0.85. Do not divide by 12.
- Never calculate MRR by adding up one month's invoices: annual plans are invoiced once a year.
- A plan change ends one subscription row and starts a new one, so count customers
  with COUNT(DISTINCT account_id), not COUNT(*) of subscriptions.
- Billed revenue = invoices that are not void. Cash collected = invoices with status 'paid'.
- Churn means a paying customer leaving. Trials that did not convert are not churn.
- Churn rate = customers who churned in the period / paying customers at the start of the period.
""",
    "marketing": """
- Always exclude internal test campaigns (campaigns.is_internal_test = TRUE) and spam leads (leads.is_spam = TRUE).
- Some days in spend_daily were loaded twice. Keep only the latest load per campaign and day
  (the row with the highest loaded_at) before adding up spend or clicks.
- Conversion rate = conversions / leads. Not conversions / clicks.
- When ranking channels or campaigns by a rate, only include those with at least 100 leads.
- To compare two channels fairly, compare them within each region. Overall rates can mislead
  because the channels have different mixes of UK and Ireland leads (Simpson's paradox).
- Leads and their conversions are counted by leads.created_date.
- Each lead has at most one conversion, so LEFT JOIN leads to conversions does NOT double count.
""",
}