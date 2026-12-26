"""
Agent A: the data agent that TrustLayer checks.
It reads the database schema, writes SQL for a question, runs it and returns the answer.
It does NOT know the business rules, so it makes the same mistakes a real AI assistant would.
"""
from agents.db import first_value, get_schema, run_sql
from agents.llm import ask, extract_sql

SYSTEM = """You are a data analyst. Write ONE DuckDB SQL query that answers the user's question.
Rules:
- Use only the tables and columns in the schema.
- The query must return a single value: one row and one column.
- Reply with only the SQL inside a ```sql code block. No explanation."""


def answer(question, domain):
    schema = get_schema(domain)
    prompt = f"Database schema:\n{schema}\n\nQuestion: {question}"
    sql = extract_sql(ask(SYSTEM, prompt))
    rows, error = run_sql(domain, sql)
    attempts = 1
    if error:
        # one retry: show the model its own error and let it fix the query
        retry = f"{prompt}\n\nYour previous SQL was:\n{sql}\n\nIt failed with this error:\n{error}\n\nWrite a corrected query."
        sql = extract_sql(ask(SYSTEM, retry))
        rows, error = run_sql(domain, sql)
        attempts = 2
    return {
        "question": question,
        "domain": domain,
        "sql": sql,
        "answer": first_value(rows) if not error else "",
        "error": error or "",
        "attempts": attempts,
    }