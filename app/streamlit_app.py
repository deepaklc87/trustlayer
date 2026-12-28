"""
TrustLayer demo app.
Run locally with:  streamlit run app/streamlit_app.py
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

st.set_page_config(page_title="TrustLayer", page_icon="🛡️", layout="wide")

DOMAIN_NAMES = {"retail": "Retail shop", "saas": "SaaS subscriptions", "marketing": "Marketing campaigns"}
ERROR_NAMES = {
    "E1": "Join fan-out / double counting", "E2": "Missing filter", "E3": "Wrong denominator",
    "E4": "Wrong definition", "E5": "Date boundary", "E6": "Currency mix",
    "E7": "Simpson's paradox", "E8": "Tiny sample",
}


@st.cache_resource
def ensure_data():
    """The databases are not stored on GitHub, so build them the first time the app runs."""
    for name in ["retail", "saas", "marketing"]:
        if not (ROOT / "data" / f"{name}.duckdb").exists():
            subprocess.run([sys.executable, str(ROOT / "data" / f"make_{name}.py")], check=True, cwd=ROOT)
    return True


@st.cache_data
def load_tests():
    return pd.read_csv(ROOT / "eval" / "test_set.csv", dtype=str).fillna("")


@st.cache_data
def load_results(version):
    path = ROOT / "eval" / f"results_{version}.csv"
    if not path.exists():
        return None
    return pd.read_csv(path, dtype=str).fillna("")


def scores(df):
    wrong = df[df["kind"] == "wrong"]
    correct = df[df["kind"] == "correct"]
    caught = wrong[wrong["flagged"] == "True"]
    diagnosed = caught[caught.apply(lambda r: r["error_code"] in r["problem_codes"].split("|"), axis=1)]
    return {
        "catch": 100 * len(caught) / len(wrong),
        "false_alarm": 100 * (correct["flagged"] == "True").sum() / len(correct),
        "diagnosis": 100 * len(diagnosed) / max(len(caught), 1),
        "caught": len(caught), "wrong": len(wrong),
        "alarms": int((correct["flagged"] == "True").sum()), "correct": len(correct),
    }


def fmt(value):
    """Show 5686982.93 as 5,686,982.93 so big numbers are easy to read."""
    try:
        x = float(value)
    except (TypeError, ValueError):
        return value
    return f"{x:,.0f}" if x.is_integer() else f"{x:,.2f}"


def show_verdict(score, badge, problems, auditor_answer):
    score = int(score)
    if badge == "green":
        st.success(f"✅ Trusted. Trust score {score}/100")
    elif badge == "amber":
        st.warning(f"⚠️ Check before using. Trust score {score}/100")
    else:
        st.error(f"⛔ Do not trust. Trust score {score}/100")
    st.write(f"**TrustLayer worked the number out itself:** {fmt(auditor_answer)}")
    if problems:
        st.write("**Problems found:**")
        for p in problems:
            code = p.get("code", "?")
            st.write(f"- **{code} {ERROR_NAMES.get(code, '')}:** {p.get('explanation', '')}")
    else:
        st.write("**Problems found:** none")


def has_key():
    if "NVIDIA_API_KEY" in os.environ:
        return True
    try:
        return "NVIDIA_API_KEY" in st.secrets
    except Exception:
        return False


ensure_data()
tests = load_tests()
v2, v3 = load_results("v2"), load_results("v3")

st.title("🛡️ TrustLayer")
st.write("AI data agents answer business questions fast, and often get the numbers wrong without anyone "
         "noticing. TrustLayer checks each answer before a manager sees it: it works the number out again "
         "using the company's business rules, reviews the SQL, and gives a trust score.")

tab_check, tab_ask, tab_results, tab_how = st.tabs(
    ["Check an answer", "Ask your own question", "Results", "How it works"])

# ---------------- Check an answer ----------------
with tab_check:
    st.write("Pick a question from the test set. Each one has a correct answer, and most also have a wrong "
             "answer with one planted mistake. See whether TrustLayer can tell them apart.")
    col1, col2 = st.columns([1, 3])
    domain = col1.selectbox("Business", list(DOMAIN_NAMES), format_func=DOMAIN_NAMES.get)
    options = tests[tests["domain"] == domain]
    labels = {r["id"]: f"{r['id']}: {r['question']}" for _, r in options.iterrows()}
    qid = col2.selectbox("Question", list(labels), format_func=labels.get)
    row = tests[tests["id"] == qid].iloc[0]

    choices = ["The correct answer"]
    if row["wrong_sql"]:
        choices.append("A wrong answer with a planted mistake")
    pick = st.radio("Which answer should TrustLayer check?", choices, horizontal=True)
    is_wrong = pick != "The correct answer"
    sql = row["wrong_sql"] if is_wrong else row["correct_sql"]
    answer = row["wrong_answer"] if is_wrong else row["correct_answer"]

    left, right = st.columns(2)
    with left:
        st.subheader("The answer being checked")
        st.metric("Answer", fmt(answer))
        st.code(sql, language="sql", wrap_lines=True)
        if is_wrong:
            with st.expander("Show the planted mistake"):
                st.write(f"**{row['error_code']} {ERROR_NAMES.get(row['error_code'], '')}**. "
                         f"The correct answer is {fmt(row['correct_answer'])}.")
    with right:
        st.subheader("TrustLayer's verdict")
        case_id = f"{qid}-{'wrong' if is_wrong else 'correct'}"
        saved = v3[v3["case_id"] == case_id] if v3 is not None else pd.DataFrame()
        if len(saved):
            s = saved.iloc[0]
            show_verdict(s["trust_score"], s["badge"], json.loads(s["problems"] or "[]"), s["auditor_answer"])
            st.caption("Saved result from the v3 evaluation run.")
        else:
            st.info("No saved result for this case yet.")

        if st.button("Run TrustLayer live (about 45 seconds)", key="live_check"):
            if not has_key():
                st.warning("Live checks need an NVIDIA API key. The saved result above is from a real run.")
            else:
                from agents.auditor import audit
                with st.spinner("TrustLayer is recomputing and reviewing..."):
                    result = audit(row["question"], domain, sql, answer)
                st.write("**Live result:**")
                show_verdict(result["trust_score"], result["badge"], result["problems"], result["auditor_answer"])

# ---------------- Ask your own question ----------------
with tab_ask:
    st.write("Type a business question. Agent A, an AI data agent that does NOT know the business rules, "
             "answers it. Then TrustLayer checks the answer. This takes one to two minutes.")
    domain2 = st.selectbox("Business", list(DOMAIN_NAMES), format_func=DOMAIN_NAMES.get, key="ask_domain")
    question = st.text_input("Your question", placeholder="e.g. What was revenue from the Cardiff store in 2025?")
    if st.button("Ask and check", key="ask"):
        if not question.strip():
            st.warning("Type a question first.")
        elif not has_key():
            st.warning("This needs an NVIDIA API key, so it only works in the live version.")
        else:
            from agents.auditor import audit
            from agents.data_agent import answer as agent_answer
            with st.spinner("Agent A is writing SQL..."):
                agent = agent_answer(question, domain2)
            st.subheader("Agent A's answer")
            st.metric("Answer", fmt(agent["answer"]) or "error")
            st.code(agent["sql"], language="sql", wrap_lines=True)
            with st.spinner("TrustLayer is checking it..."):
                result = audit(question, domain2, agent["sql"], agent["answer"])
            st.subheader("TrustLayer's verdict")
            show_verdict(result["trust_score"], result["badge"], result["problems"], result["auditor_answer"])

# ---------------- Results ----------------
with tab_results:
    if v3 is None:
        st.info("Run eval/run_eval.py to create results.")
    else:
        s3 = scores(v3)
        s2 = scores(v2) if v2 is not None else None
        st.write(f"TrustLayer was tested on {len(v3)} cases: {s3['correct']} correct answers and "
                 f"{s3['wrong']} wrong answers, each with one planted analysis mistake.")
        c1, c2, c3 = st.columns(3)
        c1.metric("Catch rate", f"{s3['catch']:.0f}%",
                  f"{s3['catch'] - s2['catch']:+.0f} pts vs v2" if s2 else None,
                  help="Wrong answers that TrustLayer flagged")
        c2.metric("False alarm rate", f"{s3['false_alarm']:.0f}%",
                  f"{s3['false_alarm'] - s2['false_alarm']:+.0f} pts vs v2" if s2 else None,
                  delta_color="inverse", help="Correct answers that TrustLayer wrongly flagged")
        c3.metric("Correct diagnosis", f"{s3['diagnosis']:.0f}%",
                  f"{s3['diagnosis'] - s2['diagnosis']:+.0f} pts vs v2" if s2 else None,
                  help="Caught mistakes named with the right error type")

        if s2:
            st.subheader("v2 compared with v3")
            chart_df = pd.DataFrame([
                {"measure": m, "version": v, "percent": round(s[k], 1)}
                for v, s in [("v2", s2), ("v3", s3)]
                for m, k in [("Catch rate", "catch"), ("False alarm rate", "false_alarm"),
                             ("Correct diagnosis", "diagnosis")]
            ])
            chart = alt.Chart(chart_df).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
                x=alt.X("measure:N", title=None, sort=["Catch rate", "False alarm rate", "Correct diagnosis"],
                        axis=alt.Axis(labelAngle=0)),
                xOffset=alt.XOffset("version:N"),
                y=alt.Y("percent:Q", title="Percent", scale=alt.Scale(domain=[0, 100])),
                color=alt.Color("version:N", scale=alt.Scale(domain=["v2", "v3"], range=["#257de0", "#f47230"]),
                                legend=alt.Legend(title="Version", orient="top")),
                tooltip=["version", "measure", alt.Tooltip("percent:Q", format=".0f")],
            ).properties(height=320)
            st.altair_chart(chart, width="stretch")
            st.caption("v3 fixed how answers are compared (18.2% and 0.182 are the same number), asked the "
                       "auditor for bare answers, and added one fact to the marketing glossary.")

        st.subheader("Catch rate by mistake type (v3)")
        wrong = v3[v3["kind"] == "wrong"].copy()
        wrong["caught"] = wrong["flagged"] == "True"
        by_code = wrong.groupby("error_code").agg(planted=("caught", "size"), caught=("caught", "sum")).reset_index()
        by_code["mistake"] = by_code["error_code"].map(lambda c: f"{c} {ERROR_NAMES.get(c, '')}")
        by_code["catch rate"] = (100 * by_code["caught"] / by_code["planted"]).round(0).astype(int).astype(str) + "%"
        st.dataframe(by_code[["mistake", "planted", "caught", "catch rate"]], hide_index=True, width="stretch")

        missed = wrong[~wrong["caught"]]["case_id"].tolist()
        if missed:
            st.write(f"**Missed:** {', '.join(missed)}. These mistakes are real but small: they change the "
                     "answer by less than 1%, so TrustLayer's own recompute agreed with them.")
        with st.expander("All v3 results"):
            st.dataframe(v3.drop(columns=["problems", "auditor_sql"], errors="ignore"),
                         hide_index=True, width="stretch")

# ---------------- How it works ----------------
with tab_how:
    st.markdown("""
**The problem.** Companies let AI agents answer data questions such as *"What was Q3 revenue?"*.
The SQL they write usually runs and looks sensible, but it can still be wrong: a join that counts
orders twice, a missing filter, the wrong definition of a metric.

**The setup.**
- Three synthetic company databases (retail, SaaS, marketing) with traps built in on purpose.
- A test set of 60 business questions with known correct answers, 40 of them paired with a wrong
  answer containing one planted mistake.
- **Agent A**, an AI data agent that writes SQL without knowing the business rules.
- **TrustLayer**, the auditor, which knows the rules through a business glossary.

**How TrustLayer checks an answer.**
1. **Recompute:** it writes its own SQL from scratch, following the glossary, and runs it.
2. **Compare:** it checks whether its number agrees with the answer (within 1%).
3. **Review:** it reads the original SQL against the rules and names each problem with an error code.
4. **Score:** it combines both into a trust score from 0 to 100, shown as green, amber or red.

**Honest limits.**
- The glossary describes the business rules, including the ones the traps break. Real companies
  write these rules down too, but TrustLayer does not discover them by itself.
- Mistakes that change the answer by less than 1% are hard to catch.
- The AI model gives slightly different answers each run, so results vary a little.

**Built with** Python, DuckDB, NVIDIA Nemotron (free API), and Streamlit.
""")
