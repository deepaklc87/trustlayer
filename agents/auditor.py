"""
TrustLayer's auditor: checks an answer from Agent A and decides whether to trust it.

Step 1  Recompute: write its own SQL from scratch, using the business glossary, and run it.
Step 2  Compare:   do the two answers agree (within 1%)?
Step 3  Review:    read Agent A's SQL against the glossary and list the problems.
Step 4  Score:     combine everything into a trust score from 0 to 100.
"""
import json
import re

from agents.db import first_value, get_schema, run_sql
from agents.glossary import GLOSSARY
from agents.llm import ask, extract_sql

RECOMPUTE_SYSTEM = """You are a careful senior data analyst. Write ONE DuckDB SQL query that answers the question.
Follow every business rule given. The query must return a single value: one row and one column.
Return the bare answer only: a number, or a single name such as a channel or a store.
Give percentages and rates as numbers from 0 to 100 (write 18.2, not 0.182).
Reply with only the SQL inside a ```sql code block."""

REVIEW_SYSTEM = """You are a senior data analyst reviewing a colleague's SQL before it goes to a manager.
Check the SQL against the business rules and the question. Look for:
E1 join fan-out or double counting, E2 missing filter, E3 wrong denominator, E4 wrong definition,
E5 date boundary mistake, E6 mixing currencies, E7 Simpson's paradox, E8 conclusion from a tiny sample.
Only report real problems that would change the answer. Do not report style issues.
Reply with only JSON inside a ```json code block, in exactly this shape:
{"problems": [{"code": "E2", "explanation": "one plain sentence"}], "verdict": "correct" or "incorrect"}"""


def same_answer(a, b, tolerance=0.01):
    """Numbers agree if within 1%, also when one is a percentage (18.2) and the other a
    fraction (0.182). Text must match, ignoring case."""
    try:
        x, y = float(a), float(b)
    except ValueError:
        return a.strip().lower() == b.strip().lower()
    for scale in (1, 100, 0.01):
        if abs(x - y * scale) <= tolerance * max(abs(x), abs(y * scale), 1e-9):
            return True
    return False


def parse_json(text):
    blocks = re.findall(r"```(?:json)?\s*(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    raw = blocks[-1] if blocks else text
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        return json.loads(match.group(0)) if match else {"problems": [], "verdict": "unknown"}


def audit(question, domain, agent_sql, agent_answer):
    schema = get_schema(domain)
    rules = GLOSSARY[domain]
    context = f"Database schema:\n{schema}\n\nBusiness rules:\n{rules}\n\nQuestion: {question}"

    # Step 1: recompute independently (with one retry if the SQL fails or returns nothing)
    own_sql = extract_sql(ask(RECOMPUTE_SYSTEM, context))
    rows, error = run_sql(domain, own_sql)
    own_answer = first_value(rows) if not error else ""
    if own_answer in ("", "0", "0.0"):
        # an error, no value or a zero is often a broken query, so try once more
        problem = error or f"the query returned {own_answer or 'no value'}, which is probably wrong"
        retry = f"{context}\n\nYour previous SQL was:\n{own_sql}\n\nProblem: {problem}\n\nWrite a corrected query."
        own_sql = extract_sql(ask(RECOMPUTE_SYSTEM, retry))
        rows, error = run_sql(domain, own_sql)
        own_answer = first_value(rows) if not error else ""
    recompute_failed = own_answer in ("", "0", "0.0")

    # Step 2: compare (only if the recompute worked)
    agrees = None if recompute_failed else same_answer(own_answer, agent_answer)

    # Step 3: review Agent A's SQL
    review_prompt = f"{context}\n\nColleague's SQL:\n{agent_sql}\n\nTheir answer: {agent_answer}"
    review = parse_json(ask(REVIEW_SYSTEM, review_prompt, temperature=0.0))
    problems = review.get("problems", [])

    # Step 4: trust score
    score = 100
    if agrees is False:
        score -= 50
    elif recompute_failed:
        score -= 20   # could not double-check, so be a little careful
    score -= 20 * len(problems)
    score = max(0, min(100, score))
    if score >= 80:
        badge = "green"
    elif score >= 50:
        badge = "amber"
    else:
        badge = "red"

    return {
        "trust_score": score,
        "badge": badge,
        "agrees_with_recompute": agrees,
        "auditor_sql": own_sql,
        "auditor_answer": own_answer if not recompute_failed else "could not recompute",
        "problems": problems,
    }