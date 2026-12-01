"""Account coverage ledger and sprint prioritization.

  build      --accounts accounts.csv --out audit/coverage.json [--force]
  prioritize --coverage audit/coverage.json --budget-accounts N --explore 0.1 --seed S
  set        --coverage audit/coverage.json --account X --status S [--gap-note TEXT]
  report     --coverage audit/coverage.json

Dollar figures use abs(outlays) (some accounts have negative net outlays).
Status order: UNSCANNED < SCREENED < TRIAGED < VERIFIED. DATA-GAP counts as reaching
every level only when gap_note is set. Classified accounts are excluded from shares
and completion.
"""
import argparse
import csv
import json
import random
import sys
from pathlib import Path

STATUSES = ("UNSCANNED", "SCREENED", "TRIAGED", "VERIFIED", "EXEMPT-CLASSIFIED", "DATA-GAP")
LEVEL = {"UNSCANNED": 0, "SCREENED": 1, "TRIAGED": 2, "VERIFIED": 3}
BIG = 1e9


def build(accounts_csv):
    out = {}
    with open(accounts_csv, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            aid = r["account_id"].strip()
            if aid in out:
                raise ValueError(f"duplicate account_id {aid}")
            ip = r.get("ip_rate", "").strip()
            classified = r["classified"].strip() == "1"
            out[aid] = {"agency": r["agency"].strip(), "outlays": float(r["outlays"]),
                        "high_risk": r["high_risk"].strip() == "1",
                        "ip_rate": float(ip) if ip else None, "classified": classified,
                        "status": "EXEMPT-CLASSIFIED" if classified else "UNSCANNED",
                        "gap_note": None}
    return {"accounts": out}


def ev(acct):
    rate = max(acct["ip_rate"] or 0, 0.05 if acct["high_risk"] else 0, 0.01)
    mult = {"UNSCANNED": 1, "SCREENED": 0.25}.get(acct["status"], 0)
    return abs(acct["outlays"]) * rate * mult


def prioritize(cov, budget, explore, seed):
    """Top round((1-explore)*budget) by EV (>0), then seeded random UNSCANNED from the rest."""
    accts = cov["accounts"]
    n_explore = round(explore * budget)
    ranked = sorted((a for a in accts if ev(accts[a]) > 0), key=lambda a: (-ev(accts[a]), a))
    exploit = ranked[:budget - n_explore]
    rest = sorted(a for a in accts if accts[a]["status"] == "UNSCANNED" and a not in set(exploit))
    explored = random.Random(seed).sample(rest, min(n_explore, len(rest)))
    groups = {}
    for a, pick in [(a, "exploit") for a in exploit] + [(a, "explore") for a in sorted(explored)]:
        groups.setdefault(accts[a]["agency"], []).append(
            {"account_id": a, "ev": ev(accts[a]), "status": accts[a]["status"], "pick": pick})
    return [{"agency": g, "accounts": groups[g]} for g in sorted(groups)]


def set_status(cov, account, status, gap_note=None):
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    if account not in cov["accounts"]:
        raise KeyError(f"unknown account {account}")
    cov["accounts"][account]["status"] = status
    if gap_note is not None:
        cov["accounts"][account]["gap_note"] = gap_note


def _reaches(acct, level):
    if acct["status"] == "DATA-GAP":
        return bool(acct.get("gap_note"))
    return LEVEL.get(acct["status"], -1) >= level


def report(cov):
    live = {a: v for a, v in cov["accounts"].items()
            if not v["classified"] and v["status"] != "EXEMPT-CLASSIFIED"}
    dollars = sum(abs(v["outlays"]) for v in live.values())
    out = {"accounts": len(live), "outlays": dollars}
    for name, lvl in (("screened", 1), ("triaged", 2)):
        hit = [v for v in live.values() if _reaches(v, lvl)]
        out[f"count_share_{name}"] = len(hit) / len(live) if live else 1.0
        out[f"dollar_share_{name}"] = sum(abs(v["outlays"]) for v in hit) / dollars if dollars else 1.0
    need_screen = sorted(a for a, v in live.items() if not _reaches(v, 1))
    need_triage = sorted(a for a, v in live.items()
                         if (abs(v["outlays"]) >= BIG or v["high_risk"]) and not _reaches(v, 2))
    out.update(complete=not need_screen and not need_triage,
               blocking_screen=len(need_screen), blocking_triage=len(need_triage),
               blocking_examples=(need_screen + need_triage)[:20])
    return out


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _save(path, cov):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(cov, indent=2, sort_keys=True), encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Coverage ledger")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("build")
    p.add_argument("--accounts", required=True); p.add_argument("--out", required=True)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("prioritize")
    p.add_argument("--coverage", required=True)
    p.add_argument("--budget-accounts", type=int, required=True)
    p.add_argument("--explore", type=float, default=0.1); p.add_argument("--seed", type=int, required=True)
    p = sub.add_parser("set")
    p.add_argument("--coverage", required=True); p.add_argument("--account", required=True)
    p.add_argument("--status", required=True); p.add_argument("--gap-note")
    p = sub.add_parser("report")
    p.add_argument("--coverage", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "build":
            if Path(a.out).exists() and not a.force:
                raise ValueError(f"{a.out} exists; use --force to overwrite")
            cov = build(a.accounts)
            _save(a.out, cov)
            print(f"{len(cov['accounts'])} accounts -> {a.out}")
        elif a.cmd == "prioritize":
            if not 0 <= a.explore <= 1 or a.budget_accounts < 0:
                raise ValueError("need 0 <= explore <= 1 and budget >= 0")
            print(json.dumps(prioritize(_load(a.coverage), a.budget_accounts, a.explore, a.seed), indent=2))
        elif a.cmd == "set":
            cov = _load(a.coverage)
            set_status(cov, a.account, a.status, a.gap_note)
            _save(a.coverage, cov)
        else:
            print(json.dumps(report(_load(a.coverage)), indent=2))
    except (ValueError, KeyError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
