"""Verification gate: turn five test results into a status and final category.

Usage: python scripts/gate.py <verification.json> <proposed_category>
Prints {"status", "final_category", "recorded_status", "recorded_final_category", "match"}.
Exit 0 = file agrees with the computed result, 3 = disagreement, 2 = bad input.
"""
import argparse
import json
import sys
from pathlib import Path

TESTS = ("data", "statute", "business", "prior_work", "math")
RESULTS = ("PASS", "FAIL", "UNRESOLVED")
CATEGORIES = ("FRAUD INDICATOR", "IMPROPER PAYMENT", "WASTE", "ABUSE", "POLICY REVIEW")
OPEN = "OPEN – NEEDS DATA"  # en dash, as in verification.json
SCHEMA = Path(__file__).resolve().parent.parent / "schemas" / "verification.json"


def evaluate(tests, proposed_category):
    """Return (status, final_category) for a dict of the five test results."""
    missing = [t for t in TESTS if t not in tests]
    if missing:
        raise ValueError(f"missing tests: {missing}")
    bad = {t: tests[t] for t in TESTS if tests[t] not in RESULTS}
    if bad:
        raise ValueError(f"invalid test results: {bad}")
    if proposed_category not in CATEGORIES:
        raise ValueError(f"invalid category: {proposed_category!r}")
    if any(tests[t] == "FAIL" for t in TESTS):
        return ("REJECTED", None)
    if tests["data"] != "PASS" or tests["math"] != "PASS":
        return (OPEN, None)
    if proposed_category == "FRAUD INDICATOR" and not all(tests[t] == "PASS" for t in TESTS):
        return (OPEN, None)
    return ("CONFIRMED", proposed_category)


def check_file(path, proposed_category):
    """Validate a verification file and compare its recorded result to the computed one."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    try:
        import jsonschema
        jsonschema.validate(doc, json.loads(SCHEMA.read_text(encoding="utf-8")))
    except ImportError:
        pass
    status, final = evaluate(doc["tests"], proposed_category)
    rec_status, rec_final = doc.get("status"), doc.get("final_category")
    return {"status": status, "final_category": final,
            "recorded_status": rec_status, "recorded_final_category": rec_final,
            "match": status == rec_status and final == rec_final}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("verification")
    ap.add_argument("proposed_category")
    a = ap.parse_args(argv)
    try:
        out = check_file(a.verification, a.proposed_category)
    except Exception as e:  # bad file, schema violation, bad category
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
        return 2
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["match"] else 3


if __name__ == "__main__":
    sys.exit(main())
