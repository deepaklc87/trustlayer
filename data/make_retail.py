"""
Builds a synthetic retail database for TrustLayer.
Output: data/retail.duckdb

Traps built in on purpose (TrustLayer must learn to catch these):
- Some orders have 2 or 3 shipments, so joining orders to shipments double counts revenue
- About 1% of customers are test accounts that should be excluded
- Some orders are cancelled or refunded
- Irish stores sell in EUR, UK stores sell in GBP
- Refunds are stored as NEGATIVE amounts in the returns table
- All timestamps are stored in UTC, not UK local time
"""
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from faker import Faker

SEED = 42
rng = np.random.default_rng(SEED)
Faker.seed(SEED)
fake = Faker("en_GB")

N_CUSTOMERS = 8000
N_ORDERS = 50000
START = pd.Timestamp("2024-01-01")
END = pd.Timestamp("2025-12-31")
OUT = Path(__file__).parent / "retail.duckdb"

# ---------- stores ----------
stores = pd.DataFrame({
    "store_id": range(1, 11),
    "store_name": ["Cardiff Central", "Newport", "Swansea", "Bristol", "London Oxford St",
                   "Manchester", "Birmingham", "Glasgow", "Dublin", "Cork"],
    "region": ["Wales", "Wales", "Wales", "England", "England",
               "England", "England", "Scotland", "Ireland", "Ireland"],
})
stores["currency"] = np.where(stores["region"] == "Ireland", "EUR", "GBP")
store_weights = np.array([12, 6, 7, 9, 16, 11, 10, 9, 12, 8], dtype=float)
store_weights /= store_weights.sum()

# ---------- products ----------
catalogue = {
    "Electronics": (["Headphones", "Speaker", "Charger", "Keyboard", "Mouse", "Webcam", "Monitor", "Tablet"], 15, 400),
    "Home": (["Lamp", "Kettle", "Mug Set", "Cushion", "Blanket", "Toaster", "Clock", "Vase"], 5, 120),
    "Clothing": (["T-Shirt", "Hoodie", "Jeans", "Jacket", "Socks", "Scarf", "Trainers", "Hat"], 6, 110),
    "Beauty": (["Shampoo", "Face Cream", "Perfume", "Lip Balm", "Soap", "Serum", "Razor", "Toner"], 3, 70),
    "Sports": (["Yoga Mat", "Dumbbells", "Water Bottle", "Football", "Bike Light", "Gym Bag", "Racket", "Skipping Rope"], 6, 180),
    "Toys": (["Puzzle", "Board Game", "Teddy Bear", "Building Blocks", "Toy Car", "Kite", "Doll", "Card Game"], 4, 60),
}
styles = ["Classic", "Pro", "Mini", "Eco", "Deluxe"]
rows = []
pid = 1
for category, (items, lo, hi) in catalogue.items():
    for item in items:
        for style in rng.choice(styles, size=2, replace=False):
            price = round(float(rng.uniform(lo, hi)), 2)
            rows.append((pid, f"{style} {item}", category, price))
            pid += 1
products = pd.DataFrame(rows, columns=["product_id", "product_name", "category", "price_gbp"])

# ---------- customers ----------
signup = START - pd.Timedelta(days=365) + pd.to_timedelta(
    rng.integers(0, (END - START).days + 365, N_CUSTOMERS), unit="D")
is_test = rng.random(N_CUSTOMERS) < 0.01
first = [fake.first_name() for _ in range(N_CUSTOMERS)]
last = [fake.last_name() for _ in range(N_CUSTOMERS)]
emails = [
    f"test_{i}@example.com" if t else f"{f.lower()}.{l.lower()}{i}@{fake.free_email_domain()}"
    for i, (f, l, t) in enumerate(zip(first, last, is_test), start=1)
]
customers = pd.DataFrame({
    "customer_id": range(1, N_CUSTOMERS + 1),
    "first_name": first,
    "last_name": last,
    "email": emails,
    "city": [fake.city() for _ in range(N_CUSTOMERS)],
    "signup_date": signup.date,
    "is_test_account": is_test,
})

# ---------- orders ----------
days = pd.date_range(START, END, freq="D")
day_w = 1.0 + 0.8 * days.month.isin([11, 12]).astype(float) + 0.25 * (days.dayofweek >= 5).astype(float)
day_w = np.asarray(day_w, dtype=float)
day_w /= day_w.sum()
order_days = rng.choice(days, size=N_ORDERS, p=day_w)
order_ts = pd.to_datetime(order_days) + pd.to_timedelta(rng.integers(0, 86400, N_ORDERS), unit="s")

cust_w = rng.gamma(0.8, 1.0, N_CUSTOMERS)
cust_w /= cust_w.sum()
orders = pd.DataFrame({
    "order_id": range(1, N_ORDERS + 1),
    "customer_id": rng.choice(customers["customer_id"], size=N_ORDERS, p=cust_w),
    "store_id": rng.choice(stores["store_id"], size=N_ORDERS, p=store_weights),
    "order_ts": order_ts,
    "status": rng.choice(["completed", "cancelled", "refunded"], size=N_ORDERS, p=[0.90, 0.06, 0.04]),
})
orders = orders.sort_values("order_ts").reset_index(drop=True)
orders["order_id"] = range(1, N_ORDERS + 1)
orders = orders.merge(stores[["store_id", "currency"]], on="store_id", how="left")

# ---------- order items ----------
n_items = rng.poisson(1.2, N_ORDERS) + 1
item_order = np.repeat(orders["order_id"].to_numpy(), n_items)
item_product = rng.choice(products["product_id"], size=len(item_order))
order_items = pd.DataFrame({"order_id": item_order, "product_id": item_product})
order_items["quantity"] = rng.choice([1, 1, 1, 2, 2, 3], size=len(order_items))
order_items = order_items.merge(products[["product_id", "price_gbp"]], on="product_id")
order_items = order_items.merge(orders[["order_id", "currency"]], on="order_id")
# EUR stores charge in euros (about 1.17 EUR per GBP)
order_items["unit_price"] = np.where(order_items["currency"] == "EUR",
                                     (order_items["price_gbp"] * 1.17).round(2),
                                     order_items["price_gbp"])
order_items["line_total"] = (order_items["unit_price"] * order_items["quantity"]).round(2)
order_items = order_items.sort_values(["order_id", "product_id"]).reset_index(drop=True)
order_items.insert(0, "order_item_id", range(1, len(order_items) + 1))
order_items = order_items[["order_item_id", "order_id", "product_id", "quantity", "unit_price", "line_total"]]

totals = order_items.groupby("order_id")["line_total"].sum().round(2).rename("order_total")
orders = orders.merge(totals, on="order_id")
orders = orders[["order_id", "customer_id", "store_id", "order_ts", "status", "currency", "order_total"]]

# ---------- shipments (some orders ship in 2 or 3 parcels) ----------
shipped = orders[orders["status"] != "cancelled"]
n_ship = rng.choice([1, 2, 3], size=len(shipped), p=[0.85, 0.12, 0.03])
ship_order = np.repeat(shipped["order_id"].to_numpy(), n_ship)
ship_base = np.repeat(shipped["order_ts"].to_numpy(), n_ship)
shipments = pd.DataFrame({
    "shipment_id": range(1, len(ship_order) + 1),
    "order_id": ship_order,
    "shipped_ts": pd.to_datetime(ship_base) + pd.to_timedelta(rng.integers(1, 5, len(ship_order)), unit="D"),
    "carrier": rng.choice(["Royal Mail", "DPD", "Evri", "An Post"], size=len(ship_order), p=[0.4, 0.3, 0.2, 0.1]),
})

# ---------- returns (refunds stored as NEGATIVE amounts) ----------
ret_rows = []
refunded = orders[orders["status"] == "refunded"]
for r in refunded.itertuples():
    ret_rows.append((r.order_id, r.order_ts, -r.order_total, "full refund"))
completed = orders[orders["status"] == "completed"]
partial = completed.sample(frac=0.03, random_state=SEED)
first_lines = order_items.drop_duplicates("order_id").set_index("order_id")["line_total"]
for r in partial.itertuples():
    ret_rows.append((r.order_id, r.order_ts, -float(first_lines[r.order_id]), "partial return"))
returns = pd.DataFrame(ret_rows, columns=["order_id", "order_ts", "refund_amount", "return_type"])
returns["return_ts"] = pd.to_datetime(returns["order_ts"]) + pd.to_timedelta(
    rng.integers(3, 30, len(returns)), unit="D")
returns = returns.sort_values("return_ts").reset_index(drop=True)
returns.insert(0, "return_id", range(1, len(returns) + 1))
returns = returns[["return_id", "order_id", "return_ts", "refund_amount", "return_type"]]

# ---------- write to DuckDB ----------
if OUT.exists():
    OUT.unlink()
con = duckdb.connect(str(OUT))
for name, df in [("stores", stores), ("products", products), ("customers", customers),
                 ("orders", orders), ("order_items", order_items),
                 ("shipments", shipments), ("returns", returns)]:
    con.register("tmp_df", df)
    con.execute(f"CREATE TABLE {name} AS SELECT * FROM tmp_df").fetchall()
    con.unregister("tmp_df")
    count = con.execute(f"SELECT COUNT(*) FROM {name}").fetchall()[0][0]
    print(f"{name:12s} {count:>7,} rows")
con.close()
print(f"\nSaved to {OUT}")