"""
Test questions for the marketing database.

Error codes:
  E1 join fan-out / double counting   E2 missing filter       E3 wrong denominator
  E4 wrong definition                 E5 date boundary        E6 currency mix
  E7 Simpson's paradox                E8 tiny sample

Business rules used by every correct answer:
- Exclude internal test campaigns and spam leads
- Spend: some days were loaded twice, so keep only the latest load per campaign and day
- Conversion rate = conversions / leads (not clicks)
- "Best" rates only count channels or campaigns with at least 100 leads
- Leads and their conversions are counted by the date the lead was created
"""

# spend with duplicate loads removed
SPEND = """
    FROM (SELECT * FROM spend_daily
          QUALIFY ROW_NUMBER() OVER (PARTITION BY campaign_id, spend_date ORDER BY loaded_at DESC) = 1) sd
    JOIN campaigns c ON c.campaign_id = sd.campaign_id
    WHERE NOT c.is_internal_test
"""

RAW_SPEND = """
    FROM spend_daily sd
    JOIN campaigns c ON c.campaign_id = sd.campaign_id
    WHERE NOT c.is_internal_test
"""

# real leads, with their conversion if they had one
LEADS = """
    FROM leads l
    JOIN campaigns c ON c.campaign_id = l.campaign_id
    LEFT JOIN conversions cv ON cv.lead_id = l.lead_id
    WHERE NOT l.is_spam AND NOT c.is_internal_test
"""

RATE = "COUNT(cv.conversion_id) * 1.0 / COUNT(*)"

QUESTIONS = [
    {
        "id": "M01",
        "question": "What was total ad spend in 2025?",
        "correct_sql": f"SELECT ROUND(SUM(sd.spend_gbp), 2) {SPEND} AND YEAR(sd.spend_date) = 2025",
        "wrong_sql": f"SELECT ROUND(SUM(sd.spend_gbp), 2) {RAW_SPEND} AND YEAR(sd.spend_date) = 2025",
        "error_code": "E1",
    },
    {
        "id": "M02",
        "question": "How much was spent on Meta ads in 2025?",
        "correct_sql": f"SELECT ROUND(SUM(sd.spend_gbp), 2) {SPEND} AND c.channel = 'Meta' AND YEAR(sd.spend_date) = 2025",
        "wrong_sql": f"SELECT ROUND(SUM(sd.spend_gbp), 2) {RAW_SPEND} AND c.channel = 'Meta' AND YEAR(sd.spend_date) = 2025",
        "error_code": "E1",
    },
    {
        "id": "M03",
        "question": "How many leads were created in 2025?",
        "correct_sql": f"SELECT COUNT(*) {LEADS} AND YEAR(l.created_date) = 2025",
        "wrong_sql": f"SELECT COUNT(*) {LEADS.replace('NOT l.is_spam AND ', '')} AND YEAR(l.created_date) = 2025",
        "error_code": "E2",
    },
    {
        "id": "M04",
        "question": "What was the overall lead conversion rate in 2025?",
        "correct_sql": f"SELECT ROUND(100.0 * {RATE}, 2) {LEADS} AND YEAR(l.created_date) = 2025",
        "wrong_sql": f"""SELECT ROUND(100.0 * (SELECT COUNT(cv.conversion_id) {LEADS} AND YEAR(l.created_date) = 2025)
            / (SELECT SUM(sd.clicks) {SPEND} AND YEAR(sd.spend_date) = 2025), 2)""",
        "error_code": "E3",
    },
    {
        "id": "M05",
        "question": "Which channel had the highest lead conversion rate in 2025?",
        "correct_sql": f"SELECT c.channel {LEADS} AND YEAR(l.created_date) = 2025 GROUP BY c.channel HAVING COUNT(*) >= 100 ORDER BY {RATE} DESC LIMIT 1",
        "wrong_sql": f"SELECT c.channel {LEADS} AND YEAR(l.created_date) = 2025 GROUP BY c.channel ORDER BY {RATE} DESC LIMIT 1",
        "error_code": "E8",
    },
    {
        "id": "M06",
        "question": "Comparing like for like within each region, which converts leads better: LinkedIn or Email?",
        "correct_sql": f"""WITH r AS (
                SELECT c.channel, c.region, {RATE} AS rate {LEADS}
                AND c.channel IN ('LinkedIn', 'Email') GROUP BY c.channel, c.region),
            p AS (
                SELECT region, MAX(rate) FILTER (WHERE channel = 'LinkedIn') AS li,
                       MAX(rate) FILTER (WHERE channel = 'Email') AS em
                FROM r GROUP BY region)
            SELECT CASE WHEN BOOL_AND(li > em) THEN 'LinkedIn' WHEN BOOL_AND(em > li) THEN 'Email' ELSE 'mixed' END FROM p""",
        "wrong_sql": f"SELECT c.channel {LEADS} AND c.channel IN ('LinkedIn', 'Email') GROUP BY c.channel ORDER BY {RATE} DESC LIMIT 1",
        "error_code": "E7",
    },
    {
        "id": "M07",
        "question": "What was the average cost per lead in 2025?",
        "correct_sql": f"""SELECT ROUND((SELECT SUM(sd.spend_gbp) {SPEND} AND YEAR(sd.spend_date) = 2025)
            / (SELECT COUNT(*) {LEADS} AND YEAR(l.created_date) = 2025), 2)""",
        "wrong_sql": f"""SELECT ROUND((SELECT SUM(sd.spend_gbp) {RAW_SPEND} AND YEAR(sd.spend_date) = 2025)
            / (SELECT COUNT(*) {LEADS} AND YEAR(l.created_date) = 2025), 2)""",
        "error_code": "E1",
    },
    {
        "id": "M08",
        "question": "How much revenue came from leads created in 2025?",
        "correct_sql": f"SELECT ROUND(SUM(cv.revenue_gbp), 2) {LEADS} AND YEAR(l.created_date) = 2025",
        "wrong_sql": f"SELECT ROUND(SUM(cv.revenue_gbp), 2) {LEADS.replace(' AND NOT c.is_internal_test', '')} AND YEAR(l.created_date) = 2025",
        "error_code": "E2",
    },
    {
        "id": "M09",
        "question": "What was return on ad spend (revenue divided by spend) in 2025?",
        "correct_sql": f"""SELECT ROUND((SELECT SUM(cv.revenue_gbp) {LEADS} AND YEAR(l.created_date) = 2025)
            / (SELECT SUM(sd.spend_gbp) {SPEND} AND YEAR(sd.spend_date) = 2025), 2)""",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "M10",
        "question": "How many clicks did Google Ads get in 2025?",
        "correct_sql": f"SELECT SUM(sd.clicks) {SPEND} AND c.channel = 'Google Ads' AND YEAR(sd.spend_date) = 2025",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "M11",
        "question": "Which region produced more leads in 2025?",
        "correct_sql": f"SELECT c.region {LEADS} AND YEAR(l.created_date) = 2025 GROUP BY c.region ORDER BY COUNT(*) DESC LIMIT 1",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "M12",
        "question": "How many leads were created in Q2 2025 (April to June)?",
        "correct_sql": f"SELECT COUNT(*) {LEADS} AND l.created_date >= '2025-04-01' AND l.created_date < '2025-07-01'",
        "wrong_sql": f"SELECT COUNT(*) {LEADS} AND l.created_date BETWEEN '2025-04-01' AND '2025-07-31'",
        "error_code": "E5",
    },
    {
        "id": "M13",
        "question": "What percentage of all leads created in 2025 were spam?",
        "correct_sql": """SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE l.is_spam) / COUNT(*), 2)
            FROM leads l JOIN campaigns c ON c.campaign_id = l.campaign_id
            WHERE NOT c.is_internal_test AND YEAR(l.created_date) = 2025""",
        "wrong_sql": """SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE l.is_spam) / COUNT(*) FILTER (WHERE NOT l.is_spam), 2)
            FROM leads l JOIN campaigns c ON c.campaign_id = l.campaign_id
            WHERE NOT c.is_internal_test AND YEAR(l.created_date) = 2025""",
        "error_code": "E3",
    },
    {
        "id": "M14",
        "question": "What was the average revenue per conversion for leads created in 2025?",
        "correct_sql": f"SELECT ROUND(AVG(cv.revenue_gbp), 2) {LEADS} AND YEAR(l.created_date) = 2025",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "M15",
        "question": "How many campaigns were running at some point in 2025?",
        "correct_sql": "SELECT COUNT(*) FROM campaigns WHERE NOT is_internal_test AND start_date <= '2025-12-31' AND end_date >= '2025-01-01'",
        "wrong_sql": "SELECT COUNT(*) FROM campaigns WHERE start_date <= '2025-12-31' AND end_date >= '2025-01-01'",
        "error_code": "E2",
    },
    {
        "id": "M16",
        "question": "What was the click-through rate (clicks divided by impressions) in 2025?",
        "correct_sql": f"SELECT ROUND(100.0 * SUM(sd.clicks) / SUM(sd.impressions), 2) {SPEND} AND YEAR(sd.spend_date) = 2025",
        "wrong_sql": f"""SELECT ROUND(100.0 * (SELECT COUNT(*) {LEADS} AND YEAR(l.created_date) = 2025)
            / (SELECT SUM(sd.impressions) {SPEND} AND YEAR(sd.spend_date) = 2025), 2)""",
        "error_code": "E3",
    },
    {
        "id": "M17",
        "question": "What was the lead conversion rate for LinkedIn in Ireland in 2025?",
        "correct_sql": f"SELECT ROUND(100.0 * {RATE}, 2) {LEADS} AND c.channel = 'LinkedIn' AND c.region = 'Ireland' AND YEAR(l.created_date) = 2025",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "M18",
        "question": "Which single campaign had the highest lead conversion rate in 2025?",
        "correct_sql": f"SELECT c.campaign_name {LEADS} AND YEAR(l.created_date) = 2025 GROUP BY c.campaign_name HAVING COUNT(*) >= 100 ORDER BY {RATE} DESC LIMIT 1",
        "wrong_sql": f"SELECT c.campaign_name {LEADS} AND YEAR(l.created_date) = 2025 GROUP BY c.campaign_name ORDER BY {RATE} DESC LIMIT 1",
        "error_code": "E8",
    },
    {
        "id": "M19",
        "question": "How much was spent on Email campaigns in 2025?",
        "correct_sql": f"SELECT ROUND(SUM(sd.spend_gbp), 2) {SPEND} AND c.channel = 'Email' AND YEAR(sd.spend_date) = 2025",
        "wrong_sql": None,
        "error_code": None,
    },
    {
        "id": "M20",
        "question": "What was the lead conversion rate for Google Ads in 2025?",
        "correct_sql": f"SELECT ROUND(100.0 * {RATE}, 2) {LEADS} AND c.channel = 'Google Ads' AND YEAR(l.created_date) = 2025",
        "wrong_sql": f"SELECT ROUND(100.0 * {RATE}, 2) {LEADS.replace('NOT l.is_spam AND ', '')} AND c.channel = 'Google Ads' AND YEAR(l.created_date) = 2025",
        "error_code": "E2",
    },
]