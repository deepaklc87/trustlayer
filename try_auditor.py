"""Run Agent A on a few test questions, then let TrustLayer audit each answer."""
import csv

from agents.auditor import audit, same_answer
from agents.data_agent import answer

PICK = ["R01", "R15", "S01", "M06"]

with open("eval/test_set.csv", encoding="utf-8") as f:
    tests = {row["id"]: row for row in csv.DictReader(f)}

caught = 0
for qid in PICK:
    t = tests[qid]
    print(f"\n{'=' * 70}\n{qid}: {t['question']}")
    agent = answer(t["question"], t["domain"])
    agent_right = same_answer(agent["answer"], t["correct_answer"], tolerance=0.005)
    result = audit(t["question"], t["domain"], agent["sql"], agent["answer"])

    print(f"  Agent A answer:   {agent['answer']}   (correct: {t['correct_answer']})")
    print(f"  Agent A was:      {'RIGHT' if agent_right else 'WRONG'}")
    print(f"  Auditor answer:   {result['auditor_answer']}")
    print(f"  Trust score:      {result['trust_score']} ({result['badge']})")
    for p in result["problems"]:
        print(f"    - {p.get('code', '?')}: {p.get('explanation', '')}")

    flagged = result["badge"] != "green"
    good_call = flagged != agent_right
    caught += good_call
    print(f"  TrustLayer was {'RIGHT' if good_call else 'WRONG'} to {'flag' if flagged else 'trust'} this answer")

print(f"\nTrustLayer made the right call on {caught} of {len(PICK)} questions.")