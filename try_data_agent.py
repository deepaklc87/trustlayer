"""Try Agent A on a few questions from the test set and compare with the correct answers."""
import csv

from agents.data_agent import answer

PICK = ["R01", "R15", "S01", "M06"]


def same(a, b):
    """Numbers match if within 0.5%. Text must match exactly."""
    try:
        x, y = float(a), float(b)
        return abs(x - y) <= 0.005 * max(abs(y), 1e-9)
    except ValueError:
        return a.strip().lower() == b.strip().lower()


with open("eval/test_set.csv", encoding="utf-8") as f:
    tests = {row["id"]: row for row in csv.DictReader(f)}

score = 0
for qid in PICK:
    t = tests[qid]
    print(f"\n{qid}: {t['question']}")
    result = answer(t["question"], t["domain"])
    ok = same(result["answer"], t["correct_answer"])
    score += ok
    print(f"  Agent SQL:      {result['sql']}")
    print(f"  Agent answer:   {result['answer'] or 'ERROR: ' + result['error']}")
    print(f"  Correct answer: {t['correct_answer']}")
    print(f"  Match: {'YES' if ok else 'NO'}")

print(f"\nAgent A got {score} of {len(PICK)} right.")