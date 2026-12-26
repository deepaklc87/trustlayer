"""
Builds a synthetic marketing database for TrustLayer.
Output: data/marketing.duckdb

Traps built in on purpose (TrustLayer must learn to catch these):
- Some days of Meta spend were loaded twice, so summing spend_daily double counts them.
  Keep only the latest load per campaign and day.
- Conversion rate means conversions / leads, not conversions / clicks
- About 4% of leads are spam and should be excluded
- Internal test campaigns should be excluded
- Simpson's paradox: LinkedIn converts better than Email in BOTH the UK and Ireland,
  but looks worse overall because most LinkedIn leads are in the UK, where rates are lower
- One TikTok campaign has only a handful of leads, so its high conversion rate means very little
"""
from datetime import date, timedelta
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

SEED = 11
rng = np.random.default_rng(SEED)

DATA_START = date(2024, 1, 1)
DATA_END = date(2025, 12, 31)
OUT = Path(__file__).parent / "marketing.duckdb"

# channel settings: how many campaigns, share in the UK, cost per click, click-to-lead rate
CHANNELS = {
    "Google Ads": {"n": 60, "uk_share": 0.6, "cpc": 1.40, "lead_rate": 0.060},
    "Meta":       {"n": 50, "uk_share": 0.6, "cpc": 0.70, "lead_rate": 0.030},
    "LinkedIn":   {"n": 40, "uk_share": 0.9, "cpc": 4.50, "lead_rate": 0.080},
    "Email":      {"n": 40, "uk_share": 0.1, "cpc": 0.05, "lead_rate": 0.050},
}
# chance that a lead becomes a customer, by channel and region
CONV = {
    ("Google Ads", "UK"): 0.15, ("Google Ads", "Ireland"): 0.17,
    ("Meta", "UK"): 0.08, ("Meta", "Ireland"): 0.09,
    ("LinkedIn", "UK"): 0.12, ("LinkedIn", "Ireland"): 0.32,
    ("Email", "UK"): 0.10, ("Email", "Ireland"): 0.30,
}

# ---------- campaigns ----------
rows = []
cid = 0
for channel, cfg in CHANNELS.items():
    for i in range(cfg["n"]):
        cid += 1
        region = "UK" if rng.random() < cfg["uk_share"] else "Ireland"
        start = DATA_START + timedelta(days=int(rng.integers(0, 640)))
        length = int(rng.integers(21, 90))
        end = min(start + timedelta(days=length), DATA_END)
        rows.append((cid, f"{channel} {region} {i + 1:02d}", channel, region, start, end, False))
# one tiny TikTok test campaign (small sample trap)
cid += 1
rows.append((cid, "TikTok UK pilot", "TikTok", "UK", date(2025, 6, 1), date(2025, 6, 14), False))
# internal test campaigns that should be excluded
for j in range(3):
    cid += 1
    rows.append((cid, f"INTERNAL TEST {j + 1}", "Google Ads", "UK", date(2025, 3, 1), date(2025, 3, 10), True))
campaigns = pd.DataFrame(rows, columns=["campaign_id", "campaign_name", "channel", "region",
                                        "start_date", "end_date", "is_internal_test"])

# ---------- daily spend ----------
spend_rows, lead_rows = [], []
lead_id = 0
for c in campaigns.itertuples():
    cfg = CHANNELS.get(c.channel, {"cpc": 0.9, "lead_rate": 0.02})
    days = (c.end_date - c.start_date).days + 1
    daily_impr = int(rng.integers(2000, 20000)) if c.channel != "TikTok" else 800
    for d in range(days):
        day = c.start_date + timedelta(days=d)
        impressions = max(0, int(rng.normal(daily_impr, daily_impr * 0.2)))
        clicks = int(rng.binomial(impressions, 0.02 if c.channel != "Email" else 0.05))
        spend = round(clicks * cfg["cpc"] * float(rng.uniform(0.8, 1.2)), 2)
        loaded_at = pd.Timestamp(day) + pd.Timedelta(days=1, hours=6)
        spend_rows.append((c.campaign_id, day, impressions, clicks, spend, loaded_at))
        # Meta spend was sometimes loaded twice (a re-run of the import)
        if c.channel == "Meta" and rng.random() < 0.15:
            spend_rows.append((c.campaign_id, day, impressions, clicks, spend, loaded_at + pd.Timedelta(hours=3)))
        if c.channel == "TikTok":
            n_leads = 1 if d < 5 else 0
        else:
            n_leads = int(rng.binomial(clicks, cfg["lead_rate"]))
        for _ in range(n_leads):
            lead_id += 1
            lead_rows.append((lead_id, c.campaign_id, day, bool(rng.random() < 0.04)))

spend_daily = pd.DataFrame(spend_rows, columns=["campaign_id", "spend_date", "impressions", "clicks",
                                                "spend_gbp", "loaded_at"])
leads = pd.DataFrame(lead_rows, columns=["lead_id", "campaign_id", "created_date", "is_spam"])

# ---------- conversions ----------
lead_info = leads.merge(campaigns[["campaign_id", "channel", "region"]], on="campaign_id")
conv_rows = []
conv_id = 0
for l in lead_info.itertuples():
    if l.is_spam:
        continue
    p = 0.8 if l.channel == "TikTok" else CONV[(l.channel, l.region)]
    if rng.random() < p:
        conv_id += 1
        when = l.created_date + timedelta(days=int(rng.integers(1, 30)))
        revenue = round(float(rng.gamma(2.0, 150.0)), 2)
        conv_rows.append((conv_id, l.lead_id, when, revenue))
conversions = pd.DataFrame(conv_rows, columns=["conversion_id", "lead_id", "converted_date", "revenue_gbp"])

# ---------- write to DuckDB ----------
if OUT.exists():
    OUT.unlink()
con = duckdb.connect(str(OUT))
for name, df in [("campaigns", campaigns), ("spend_daily", spend_daily),
                 ("leads", leads), ("conversions", conversions)]:
    con.register("tmp_df", df)
    con.execute(f"CREATE TABLE {name} AS SELECT * FROM tmp_df").fetchall()
    con.unregister("tmp_df")
    count = con.execute(f"SELECT COUNT(*) FROM {name}").fetchall()[0][0]
    print(f"{name:12s} {count:>7,} rows")
con.close()
print(f"\nSaved to {OUT}")