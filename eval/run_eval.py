"""
Measures TrustLayer on the test set.

For every question it audits the CORRECT answer and, when there is one, the WRONG answer
with a planted mistake. A good auditor trusts the correct ones and flags the wrong ones.

Results are saved after every audit, so you can stop with Ctrl + C and run again later:
it carries on where it stopped.

Usage:
    python eval/run_eval.py --limit 4      quick try on the first 4 cases
    python eval/run_eval.py                run everything (100 audits)
    python eval/run_eval.py --summary      just print the scores so far
"""
import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agents.auditor import audit  # noqa: E402

FIELDS = ["case_id", "question_id", "domain", "kind", "error_code", "trust_score", "badge",
          "flagged", "auditor_answer", "agrees", "problem_codes", "problems", "seconds", "auditor_sql"]


def load_cases():
    with open(ROOT / "eval" / "test_set.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    cases = []
    for r in rows:
        cases.append({"case_id": f"{r['id']}-correct", "question_id": r["id"], "domain": r["domain"],
                      "question": r["question"], "kind": "correct", "error_code": "",
                      "sql": r["correct_sql"], "answer": r["correct_answer"]})
        if r["wrong_sql"]:
            cases.append({"case_id": f"{r['id']}-wrong", "question_id": r["id"], "domain": r["domain"],
                          "question": r["question"], "kind": "wrong", "error_code": r["error_code"],
                          "sql": r["wrong_sql"], "answer": r["wrong_answer"]})
    return cases


def load_done(path):
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {r["case_id"]: r for r in csv.DictReader(f)}


def summary(path):
    done = list(load_done(path).values())
    if not done:
        print("No results yet.")
        return
    wrong = [r for r in done if r["kind"] == "wrong"]
    correct = [r for r in done if r["kind"] == "correct"]
    caught = [r for r in wrong if r["flagged"] == "True"]
    false_alarms = [r for r in correct if r["flagged"] == "True"]
    diagnosed = [r for r in caught if r["error_code"] in r["problem_codes"].split("|")]
    secs = [float(r["seconds"]) for r in done]

    print(f"\nResults from {path.name}: {len(done)} audits")
    if wrong:
        print(f"  Catch rate:         {len(caught)}/{len(wrong)} wrong answers flagged ({100 * len(caught) / len(wrong):.0f}%)")
    if correct:
        print(f"  False alarm rate:   {len(false_alarms)}/{len(correct)} correct answers flagged ({100 * len(false_alarms) / len(correct):.0f}%)")
    if caught:
        print(f"  Correct diagnosis:  {len(diagnosed)}/{len(caught)} caught mistakes named with the right code ({100 * len(diagnosed) / len(caught):.0f}%)")
    print(f"  Average time:       {sum(secs) / len(secs):.0f} seconds per audit")

    missed = [r["case_id"] for r in wrong if r["flagged"] != "True"]
    if missed:
        print(f"  Missed mistakes:    {', '.join(missed)}")
    if false_alarms:
        print(f"  False alarms:       {', '.join(r['case_id'] for r in false_alarms)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="only run this many cases")
    parser.add_argument("--version", default="v2", help="name for this version of the auditor")
    parser.add_argument("--summary", action="store_true", help="only print the scores so far")
    args = parser.parse_args()

    out_path = ROOT / "eval" / f"results_{args.version}.csv"
    if args.summary:
        summary(out_path)
        return

    cases = load_cases()
    if args.limit:
        cases = cases[:args.limit]
    done = load_done(out_path)
    todo = [c for c in cases if c["case_id"] not in done]
    print(f"{len(cases)} cases, {len(done)} already done, {len(todo)} to run")

    new_file = not out_path.exists()
    with open(out_path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        for i, c in enumerate(todo, start=1):
            start = time.time()
            try:
                result = audit(c["question"], c["domain"], c["sql"], c["answer"])
            except Exception as e:
                print(f"[{i}/{len(todo)}] {c['case_id']}: failed ({e}). Run again later to retry it.")
                continue
            seconds = round(time.time() - start, 1)
            codes = "|".join(p.get("code", "") for p in result["problems"])
            flagged = result["badge"] != "green"
            writer.writerow({
                "case_id": c["case_id"], "question_id": c["question_id"], "domain": c["domain"],
                "kind": c["kind"], "error_code": c["error_code"], "trust_score": result["trust_score"],
                "badge": result["badge"], "flagged": flagged, "auditor_answer": result["auditor_answer"],
                "agrees": result["agrees_with_recompute"], "problem_codes": codes,
                "problems": json.dumps(result["problems"]), "seconds": seconds,
                "auditor_sql": " ".join(result["auditor_sql"].split()),
            })
            f.flush()
            right = flagged == (c["kind"] == "wrong")
            print(f"[{i}/{len(todo)}] {c['case_id']:14s} {result['badge']:5s} score {result['trust_score']:3d}  "
                  f"{'OK' if right else 'MISS'}  ({seconds:.0f}s)")

    summary(out_path)


if __name__ == "__main__":
    main()