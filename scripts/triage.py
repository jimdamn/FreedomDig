"""Triage: merge, deduplicate, rank and batch hypotheses for the verify agent.

  python scripts/triage.py [--root .] [--top 40] [--batch 10]
  python scripts/triage.py --update audit/verification [--root .]

Run mode
  1. Reads audit/hypotheses/*.json. Files that fail schema validation are listed as
     INVALID in hypotheses.md and take no further part.
  2. Deduplicates with union-find. Two hypotheses join when they share a transaction_id.
     A hypothesis with no transaction_ids joins others by the key (sorted entity_keys,
     sorted award_ids, sorted tas, period): with every other no-transaction hypothesis
     of that key, and with the transaction-bearing hypotheses of that key only if they
     all sit in one group (so it never bridges two distinct transaction groups). The key
     is not used when both entity_keys and award_ids are empty.
  3. The survivor of each group has the highest dollars; ties go to the lowest id.
     Dollars are never summed across a group (hard rule 11).
  4. EV = dollars x rate. rate = measured precision for the detector from
     audit/detectors/precision.json ({"detector": rate}) when present, else prior_hit_rate.
  5. A group is eligible unless a member is already SENT TO VERIFY or has a verification
     result; its other members are then marked DUPLICATE of that held member. The top N by (-EV, id) go to audit/triage/<run_id>/batch-NN/ with
     detector, rationale, prior_hit_rate and prior_hit_rate_source removed. The rest
     are marked "DEFERRED – BELOW TRIAGE".
  6. run_id = first 12 hex of sha256 over the sorted (filename, file sha256) pairs, the
     precision.json bytes, --top and --batch. If audit/triage/<run_id>/ already exists
     the run is not repeated: only hypotheses.md is rebuilt (idempotent; batch dirs that
     verify task cards point to are never rewritten or deleted). Statuses that are SENT
     or final are never overwritten by a run.
  7. Statuses live in audit/triage/status.json; audit/hypotheses.md is rebuilt each run.

Update mode
  Copies status (CONFIRMED / REJECTED / OPEN – NEEDS DATA) from each V-<id>.json in the
  directory into status.json, then rebuilds hypotheses.md.

Prints one JSON summary line. Exit 0 ok, 2 bad input.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

STRIP = ("detector", "rationale", "prior_hit_rate", "prior_hit_rate_source")
DEFERRED = "DEFERRED – BELOW TRIAGE"  # en dash
SENT = "SENT TO VERIFY"
DUPLICATE = "DUPLICATE"
INVALID = "INVALID"
FINAL = ("CONFIRMED", "REJECTED", "OPEN – NEEDS DATA")


class UnionFind:
    def __init__(self, items):
        self.parent = {i: i for i in items}

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def dedup_key(h):
    """Fallback key, or None when there is nothing entity- or award-specific to match on."""
    if not h["entity_keys"] and not h["award_ids"]:
        return None
    return (tuple(sorted(h["entity_keys"])), tuple(sorted(h["award_ids"])), tuple(sorted(h["tas"])), h["period"])


def group(hyps):
    """Return {survivor_id: [member ids]} for a dict id -> hypothesis."""
    ids = sorted(hyps)
    uf = UnionFind(ids)
    by_txn = {}
    for i in ids:
        for t in hyps[i]["transaction_ids"]:
            if t in by_txn:
                uf.union(by_txn[t], i)
            else:
                by_txn[t] = i
    bare, with_txn = {}, {}
    for i in ids:
        k = dedup_key(hyps[i])
        if k is not None:
            (with_txn if hyps[i]["transaction_ids"] else bare).setdefault(k, []).append(i)
    for k, members in bare.items():
        for i in members[1:]:
            uf.union(members[0], i)
        comps = {uf.find(i) for i in with_txn.get(k, [])}
        if len(comps) == 1:  # attach only when it cannot bridge two transaction groups
            uf.union(members[0], comps.pop())
    groups = {}
    for i in ids:
        groups.setdefault(uf.find(i), []).append(i)
    out = {}
    for members in groups.values():
        surv = min(members, key=lambda i: (-hyps[i]["dollars"], i))
        out[surv] = sorted(members)
    return out


def expected_values(hyps, groups, precision):
    """EV per survivor: dollars x (measured detector precision, else prior_hit_rate)."""
    return {s: hyps[s]["dollars"] * float(precision.get(hyps[s]["detector"], hyps[s]["prior_hit_rate"]))
            for s in groups}


def _load_json(p, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def _save_json(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def run_id_for(file_digest, precision_bytes, top, batch):
    h = hashlib.sha256(file_digest.encode())
    h.update(b"\0" + precision_bytes + f"\0{top}\0{batch}".encode())
    return h.hexdigest()[:12]


def load_hypotheses(root):
    """Return (valid {id: doc}, invalid {filename: reason}, run_id)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import validate
    hdir = root / "audit" / "hypotheses"
    files = sorted(hdir.glob("*.json")) if hdir.exists() else []
    valid, invalid, h = {}, {}, hashlib.sha256()
    for f in files:
        raw = f.read_bytes()
        h.update(f.name.encode() + b"\0" + hashlib.sha256(raw).hexdigest().encode() + b"\n")
        try:
            doc = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            invalid[f.name] = f"not JSON: {e}"
            continue
        errs = validate.check(f"audit/hypotheses/{f.name}", doc, root)
        if not errs and doc["id"] != f.stem:
            errs = [f"id {doc['id']} does not match filename"]
        if errs:
            invalid[f.name] = "; ".join(errs[:3])
        else:
            valid[doc["id"]] = doc
    return valid, invalid, h.hexdigest()


def render_md(hyps, groups, invalid, status, ev, run_id):
    member_of = {m: s for s, ms in groups.items() for m in ms}
    lines = ["# hypotheses.md (generated by scripts/triage.py; do not edit by hand)", "",
             f"Last run: `{run_id}`. Hypotheses: {len(hyps)} valid, {len(invalid)} invalid; "
             f"{len(groups)} after deduplication.", "",
             "| id | dedup key | survivor | EV | status | run |",
             "|---|---|---|---|---|---|"]
    for i in sorted(hyps):
        s = member_of[i]
        h = hyps[i]
        key = (",".join(sorted(h["transaction_ids"]))[:40] or
               "|".join([";".join(sorted(h["entity_keys"])), ";".join(sorted(h["award_ids"])), h["period"]])[:60])
        st = status.get(i, {})
        lines.append(f"| {i} | {key} | {s} | {ev[s]:.0f} | {st.get('status', '')} | {st.get('run_id', '')} |")
    for name in sorted(invalid):
        lines.append(f"| {name} | | | | {INVALID}: {invalid[name].replace('|', '/')} | {run_id} |")
    return "\n".join(lines) + "\n"


def run(root, top=40, batch=10):
    root = Path(root).resolve()
    audit = root / "audit"
    hyps, invalid, digest = load_hypotheses(root)
    ppath = audit / "detectors" / "precision.json"
    precision = _load_json(ppath, {})
    run_id = run_id_for(digest, ppath.read_bytes() if ppath.exists() else b"", top, batch)
    spath = audit / "triage" / "status.json"
    status = _load_json(spath, {})
    groups = group(hyps)
    ev = expected_values(hyps, groups, precision)
    rdir = audit / "triage" / run_id
    manifest = rdir / "manifest.json"
    if manifest.exists():  # same inputs and parameters: never redo or rewrite a run
        m = _load_json(manifest, {})
        (audit / "hypotheses.md").write_text(render_md(hyps, groups, invalid, status, ev, run_id), encoding="utf-8")
        return {"run_id": run_id, "repeat": True, "valid": len(hyps), "invalid": len(invalid),
                "groups": len(groups), "sent": m.get("sent", 0), "deferred": m.get("deferred", 0),
                "batches": [b["dir"] for b in m.get("batches", [])]}

    locked = (SENT,) + FINAL

    def held(i):
        return status.get(i, {}).get("status") in locked

    eligible = []
    for s, members in groups.items():
        holders = [m for m in members if held(m)]
        anchor = holders[0] if holders else s
        for m in members:
            if m != anchor and not held(m):
                status[m] = {"status": DUPLICATE, "survivor": anchor, "run_id": run_id}
        if not holders:
            eligible.append(s)
    ranked = sorted(eligible, key=lambda s: (-ev[s], s))
    chosen, rest = ranked[:top], ranked[top:]

    batches = []
    for n in range(0, len(chosen), batch):
        bdir = rdir / f"batch-{n // batch + 1:02d}"
        ids = chosen[n:n + batch]
        for i in ids:
            _save_json(bdir / f"{i}.json", {k: v for k, v in hyps[i].items() if k not in STRIP})
        batches.append({"dir": bdir.relative_to(root).as_posix(), "ids": ids})
    for i in chosen:
        status[i] = {"status": SENT, "run_id": run_id}
    for i in rest:
        status[i] = {"status": DEFERRED, "run_id": run_id}
    _save_json(manifest, {"run_id": run_id, "batches": batches, "sent": len(chosen), "deferred": len(rest),
                          "top": top, "batch": batch, "stripped_fields": list(STRIP)})
    _save_json(spath, status)
    (audit / "hypotheses.md").write_text(render_md(hyps, groups, invalid, status, ev, run_id), encoding="utf-8")
    return {"run_id": run_id, "repeat": False, "valid": len(hyps), "invalid": len(invalid), "groups": len(groups),
            "sent": len(chosen), "deferred": len(rest), "batches": [b["dir"] for b in batches]}


def update(root, vdir):
    root = Path(root).resolve()
    audit = root / "audit"
    spath = audit / "triage" / "status.json"
    status = _load_json(spath, {})
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import validate
    n = 0
    for f in sorted(Path(vdir).glob("V-*.json")):
        v = json.loads(f.read_text(encoding="utf-8"))
        errs = validate.check(f"audit/verification/{f.name}", v, root)
        if errs:  # second line of defence: files written around the guard are re-checked here
            raise ValueError(f"{f.name} fails validation: {'; '.join(errs[:3])}")
        hid, st = v.get("hypothesis_id"), v.get("status")
        if st not in FINAL or not hid:
            raise ValueError(f"{f.name}: bad hypothesis_id/status")
        prev = status.get(hid, {})
        status[hid] = {"status": st, "run_id": prev.get("run_id", ""), "record": f"verification/{f.name}"}
        n += 1
    _save_json(spath, status)
    hyps, invalid, _ = load_hypotheses(root)
    run_id = "update"
    groups = group(hyps)
    ev = expected_values(hyps, groups, _load_json(audit / "detectors" / "precision.json", {}))
    (audit / "hypotheses.md").write_text(render_md(hyps, groups, invalid, status, ev, run_id), encoding="utf-8")
    return {"updated": n}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Merge, deduplicate, rank and batch hypotheses")
    ap.add_argument("--root", default=".")
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--batch", type=int, default=10)
    ap.add_argument("--update", metavar="VERIFICATION_DIR")
    a = ap.parse_args(argv)
    try:
        if a.top < 0 or a.batch < 1:
            raise ValueError("need --top >= 0 and --batch >= 1")
        out = update(a.root, a.update) if a.update else run(a.root, a.top, a.batch)
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
