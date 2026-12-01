#!/usr/bin/env python3
"""Validate audit JSON files against schemas/ plus cross-file rules.

CLI:  python scripts/validate.py <file.json> [...]      (exit 1 on any error)
API:  check(relpath, doc, root) -> list[str]
"""
import csv, json, sys
from pathlib import Path

SCHEMA_FOR = {
    "audit/hypotheses/": "hypothesis.json",
    "audit/verification/": "verification.json",
    "audit/findings/": "finding.json",
    "audit/restricted/findings/": "finding.json",
    "audit/tasks/": "task_card.json",
}
NAMING_CATS = {"FRAUD INDICATOR", "IMPROPER PAYMENT"}


def _schema_errors(doc, schema):
    try:
        import jsonschema
    except ImportError:  # fail closed: without jsonschema, enums and patterns go unchecked
        return ["jsonschema is not installed (pip install -r requirements.txt); cannot validate"]
    v = jsonschema.Draft202012Validator(schema)
    return [f"{'/'.join(map(str, e.path)) or '(root)'}: {e.message}" for e in v.iter_errors(doc)]


def _ledger(root):
    """sha256 -> ledger row, keeping only rows whose file exists with the recorded size."""
    p = root / "audit" / "ledger" / "sources.csv"
    if not p.exists():
        return {}
    out = {}
    with p.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            fp = root / (row.get("path") or "")
            try:
                ok = fp.is_file() and fp.stat().st_size == int(row.get("bytes") or -1)
            except ValueError:
                ok = False
            if ok:
                out[row.get("sha256", "")] = row
    return out


def names_entity(doc):
    """True if any lineage hop after the TAS is a real (non-token) identifier: award, UEI, subaward, recipient."""
    return any(v and not str(v).startswith("TOK:") for v in doc.get("lineage", [])[1:])


def cleared(root, fid):
    """Hard rule 8: the human records all three conditions in audit/approvals/clearances.json."""
    p = root / "audit" / "approvals" / "clearances.json"
    if not p.exists():
        return False
    e = json.loads(p.read_text(encoding="utf-8")).get(fid) or {}
    return bool(e.get("referral_sent") and (e.get("oig_clearance") or e.get("hold_date_passed"))
                and e.get("legal_review") and e.get("comment_offered"))


def check(relpath, doc, root):
    root = Path(root)
    name = next((s for prefix, s in SCHEMA_FOR.items() if relpath.startswith(prefix)), None)
    if not name:
        return []
    schema = json.loads((root / "schemas" / name).read_text(encoding="utf-8"))
    errs = _schema_errors(doc, schema)
    if errs or not isinstance(doc, dict):
        return errs
    if name == "finding.json":
        hashes = _ledger(root)
        for ev in doc.get("evidence", []):
            if ev.get("sha256") not in hashes:
                errs.append(f"evidence sha256 {ev.get('sha256', '')[:12]}… not in audit/ledger/sources.csv "
                            "with an existing file of the recorded size")
        if names_entity(doc) and not doc["names_entity"]:
            errs.append("names_entity must be true: the lineage contains an award ID, UEI or recipient (hard rule 8)")
        naming = doc["names_entity"] and doc["category"] in NAMING_CATS
        if naming and not relpath.startswith("audit/restricted/findings/"):
            errs.append("entity-naming FRAUD INDICATOR/IMPROPER PAYMENT findings must be written to audit/restricted/findings/ (hard rule 8)")
        if naming and doc["clearance"] == "cleared" and not cleared(root, doc["id"]):
            errs.append(f"clearance=cleared needs a complete human entry for {doc['id']} in audit/approvals/clearances.json")
        if doc["public_safe"] and naming and doc["clearance"] != "cleared":
            errs.append("public_safe=true requires clearance=cleared for entity-naming findings")
        if doc["category"] != "FRAUD INDICATOR" and doc["exposure"]["annual_usd"] < 1_000_000:
            outlays = doc.get("program_outlays_usd")
            if not outlays or doc["exposure"]["annual_usd"] < 0.01 * outlays:
                errs.append("below materiality: under $1M/yr and under 1% of program_outlays_usd (only FRAUD INDICATOR is exempt)")
        exp = doc["exposure"]
        if exp["label"] == "ESTIMATED" and not exp.get("ci_90"):
            errs.append("ESTIMATED exposure requires ci_90")
        if exp["lower_bound_usd"] > exp["annual_usd"]:
            errs.append("lower_bound_usd exceeds annual_usd")
        vrec = root / "audit" / (doc["verification"]["record"] + ("" if doc["verification"]["record"].endswith(".json") else ".json"))
        if not vrec.exists():
            errs.append(f"verification record {doc['verification']['record']} does not exist")
        else:
            v = json.loads(vrec.read_text(encoding="utf-8"))
            if v.get("status") != "CONFIRMED":
                errs.append("a finding requires a CONFIRMED verification record")
            elif v.get("final_category") != doc["category"]:
                errs.append("finding category must equal the verification final_category")
    if name == "verification.json":
        try:
            import gate
            # A5 may re-categorize (e.g. FRAUD INDICATOR -> ABUSE); the gate is applied to the category it asserts.
            proposed = doc.get("final_category")
            hfile = root / "audit" / "hypotheses" / f"{doc.get('hypothesis_id', '')}.json"
            if not proposed and hfile.exists():
                proposed = json.loads(hfile.read_text(encoding="utf-8"))["claim"]["proposed_category"]
            if proposed:
                status, _ = gate.evaluate(doc["tests"], proposed)
                if status != doc["status"]:
                    errs.append(f"status must be '{status}' for category {proposed} given the test results (scripts/gate.py)")
            if doc["status"] == "CONFIRMED" and not doc.get("final_category"):
                errs.append("CONFIRMED requires final_category")
            if doc["status"] == "OPEN – NEEDS DATA" and not doc.get("data_needed"):
                errs.append("OPEN – NEEDS DATA requires data_needed")
        except ImportError:
            pass
    return errs


if __name__ == "__main__":
    root = Path.cwd()
    bad = 0
    for f in sys.argv[1:]:
        p = Path(f).resolve()
        r = p.relative_to(root).as_posix()
        errs = check(r, json.loads(p.read_text(encoding="utf-8")), root)
        for e in errs:
            print(f"{r}: {e}")
        bad += bool(errs)
    sys.exit(1 if bad else 0)
