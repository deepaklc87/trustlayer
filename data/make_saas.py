"""
Builds a synthetic SaaS subscriptions database for TrustLayer.
Output: data/saas.duckdb

Traps built in on purpose (TrustLayer must learn to catch these):
- Annual plans are invoiced once a year, so summing one month's invoices gives the wrong MRR
  (too high in renewal months, too low in the others). MRR for annual = invoice / 12
- Some invoices are void and should not count as revenue
- About 1% of accounts are test accounts that should be excluded
- Accounts that upgrade or downgrade get a NEW subscription row,
  so counting subscription rows overcounts customers
- Trial subscriptions cost £0 and are not paying customers
- An "active" account means a subscription with no end_date (or ending after the date asked about)
"""
from datetime import date
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from faker import Faker

SEED = 7
rng = np.random.default_rng(SEED)
Faker.seed(SEED)
fake = Faker("en_GB")

N_ACCOUNTS = 5000
DATA_START = date(2023, 1, 1)
DATA_END = date(2025, 12, 31)
OUT = Path(__file__).parent / "saas.duckdb"

# ---------- plans (price is per seat per month, in GBP) ----------
plans = pd.DataFrame({
    "plan_id": [0, 1, 2, 3, 4],
    "plan_name": ["Trial", "Starter", "Growth", "Business", "Enterprise"],
    "price_per_seat_gbp": [0.0, 12.0, 25.0, 45.0, 80.0],
})
PRICE = dict(zip(plans["plan_id"], plans["price_per_seat_gbp"]))
SEATS = {0: (1, 5), 1: (1, 3), 2: (3, 10), 3: (10, 40), 4: (40, 200)}
CHURN = {1: 0.030, 2: 0.020, 3: 0.015, 4: 0.008}


def add_months(d, n):
    m = d.month - 1 + n
    y = d.year + m // 12
    m = m % 12 + 1
    day = min(d.day, 28)
    return date(y, m, day)


# ---------- accounts ----------
industries = ["Retail", "Finance", "Healthcare", "Education", "Logistics", "Media", "Manufacturing", "Charity"]
countries = ["United Kingdom", "Ireland", "Germany", "France", "Netherlands", "United States"]
created_offsets = rng.integers(0, (DATA_END - DATA_START).days - 30, N_ACCOUNTS)
is_test = rng.random(N_ACCOUNTS) < 0.01
accounts = pd.DataFrame({
    "account_id": range(1, N_ACCOUNTS + 1),
    "company_name": [("TEST " if t else "") + fake.company() for t in is_test],
    "industry": rng.choice(industries, N_ACCOUNTS),
    "country": rng.choice(countries, N_ACCOUNTS, p=[0.55, 0.10, 0.10, 0.08, 0.07, 0.10]),
    "created_date": [DATA_START + pd.Timedelta(days=int(o)) for o in created_offsets],
    "is_test_account": is_test,
})
accounts["created_date"] = pd.to_datetime(accounts["created_date"]).dt.date

# ---------- simulate each account month by month ----------
subs, invoices, changes, churns = [], [], [], []
sub_id = inv_id = chg_id = 0


def new_sub(acc, plan, start, cycle):
    global sub_id
    sub_id += 1
    lo, hi = SEATS[plan]
    seats = int(rng.integers(lo, hi + 1))
    return {"subscription_id": sub_id, "account_id": acc, "plan_id": plan, "billing_cycle": cycle,
            "seats": seats, "start_date": start, "end_date": None}


def bill(sub, when):
    global inv_id
    monthly = PRICE[sub["plan_id"]] * sub["seats"]
    if sub["billing_cycle"] == "annual":
        amount = round(monthly * 12 * 0.85, 2)   # annual plans get 15% off, paid up front
    else:
        amount = round(monthly, 2)
    inv_id += 1
    status = rng.choice(["paid", "unpaid", "void"], p=[0.95, 0.03, 0.02])
    invoices.append({"invoice_id": inv_id, "account_id": sub["account_id"],
                     "subscription_id": sub["subscription_id"], "invoice_date": when,
                     "amount_gbp": amount, "status": status})


for acc, created in zip(accounts["account_id"], accounts["created_date"]):
    cycle = "annual" if rng.random() < 0.25 else "monthly"
    start_plan = 0 if rng.random() < 0.35 else int(rng.choice([1, 2, 3, 4], p=[0.45, 0.35, 0.15, 0.05]))
    sub = new_sub(acc, start_plan, created, "monthly" if start_plan == 0 else cycle)
    month = 0
    while True:
        when = add_months(created, month)
        if when > DATA_END:
            subs.append(sub)
            break
        plan = sub["plan_id"]
        if plan == 0:
            # trial lasts one month, then converts or leaves
            if month >= 1:
                sub["end_date"] = when
                subs.append(sub)
                if rng.random() < 0.55:
                    new_plan = int(rng.choice([1, 2, 3], p=[0.6, 0.3, 0.1]))
                    chg_id += 1
                    changes.append({"change_id": chg_id, "account_id": acc, "change_date": when,
                                    "from_plan_id": 0, "to_plan_id": new_plan, "change_type": "trial conversion"})
                    sub = new_sub(acc, new_plan, when, cycle)
                    bill(sub, when)
                else:
                    churns.append({"account_id": acc, "churn_date": when, "reason": "trial not converted"})
                    break
            month += 1
            continue

        months_in = (when.year - sub["start_date"].year) * 12 + (when.month - sub["start_date"].month)
        if sub["billing_cycle"] == "monthly" and months_in > 0:
            bill(sub, when)
        elif sub["billing_cycle"] == "annual" and months_in > 0 and months_in % 12 == 0:
            bill(sub, when)
        elif months_in == 0 and not any(i["subscription_id"] == sub["subscription_id"] for i in invoices[-1:]):
            bill(sub, when)

        # annual customers can only leave or change plan at renewal
        new_plan = None
        can_move = sub["billing_cycle"] == "monthly" or (months_in > 0 and months_in % 12 == 11)
        r = rng.random()
        if can_move and r < CHURN[plan] * (12 if sub["billing_cycle"] == "annual" else 1):
            end = add_months(created, month + 1)
            if end <= DATA_END:
                sub["end_date"] = end
                subs.append(sub)
                churns.append({"account_id": acc, "churn_date": end,
                               "reason": rng.choice(["price", "missing features", "switched to competitor",
                                                     "company closed", "no longer needed"])})
                break
        elif can_move and r < 0.05 and plan < 4:
            new_plan = plan + 1
        elif can_move and r < 0.06 and plan > 1:
            new_plan = plan - 1
        if new_plan is not None:
            end = add_months(created, month + 1)
            if end <= DATA_END:
                sub["end_date"] = end
                subs.append(sub)
                chg_id += 1
                changes.append({"change_id": chg_id, "account_id": acc, "change_date": end,
                                "from_plan_id": plan, "to_plan_id": new_plan,
                                "change_type": "upgrade" if new_plan > plan else "downgrade"})
                sub = new_sub(acc, new_plan, end, sub["billing_cycle"])
                bill(sub, end)
                month += 1
                continue
        month += 1

subscriptions = pd.DataFrame(subs)
subscriptions["status"] = np.where(subscriptions["end_date"].isna(), "active", "ended")
subscriptions = subscriptions.sort_values("subscription_id").reset_index(drop=True)
subscriptions["start_date"] = pd.to_datetime(subscriptions["start_date"])
subscriptions["end_date"] = pd.to_datetime(subscriptions["end_date"])
invoices_df = pd.DataFrame(invoices).sort_values(["invoice_date", "invoice_id"]).reset_index(drop=True)
invoices_df["invoice_date"] = pd.to_datetime(invoices_df["invoice_date"])
plan_changes = pd.DataFrame(changes)
plan_changes["change_date"] = pd.to_datetime(plan_changes["change_date"])
churn_events = pd.DataFrame(churns)
churn_events["churn_date"] = pd.to_datetime(churn_events["churn_date"])
churn_events.insert(0, "churn_id", range(1, len(churn_events) + 1))
accounts["created_date"] = pd.to_datetime(accounts["created_date"])

# store all dates as plain dates, not timestamps
for df, cols in [(accounts, ["created_date"]), (subscriptions, ["start_date", "end_date"]),
                 (invoices_df, ["invoice_date"]), (plan_changes, ["change_date"]),
                 (churn_events, ["churn_date"])]:
    for col in cols:
        df[col] = df[col].dt.date

# ---------- write to DuckDB ----------
if OUT.exists():
    OUT.unlink()
con = duckdb.connect(str(OUT))
for name, df in [("plans", plans), ("accounts", accounts), ("subscriptions", subscriptions),
                 ("invoices", invoices_df), ("plan_changes", plan_changes), ("churn_events", churn_events)]:
    con.register("tmp_df", df)
    con.execute(f"CREATE TABLE {name} AS SELECT * FROM tmp_df").fetchall()
    con.unregister("tmp_df")
    count = con.execute(f"SELECT COUNT(*) FROM {name}").fetchall()[0][0]
    print(f"{name:14s} {count:>7,} rows")
con.close()
print(f"\nSaved to {OUT}")