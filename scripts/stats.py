"""Deterministic statistics helpers (stdlib only).

Subcommands:
  robust-z --csv f --value-col c --cell-cols a,b --min-cell 30 --out out.csv
  bh       --csv f --p-col p --q 0.05 --out out.csv
  sample   --csv f --strata-col s (--n-per-stratum N | --allocation alloc.json) --seed S
           --out sample.csv --frame-out frame.json
  ratio    --strata strata.json   (JSON list of {N_h, X_h, sample: [[y, x], ...]})
"""
import argparse
import csv
import hashlib
import json
import math
import random
import statistics
import sys
from collections import defaultdict

Z90 = 1.6449


def robust_z(values):
    """Robust z of ln(value): 0.6745*(ln x - median)/MAD.

    Non-positive or missing values get None and are excluded from median/MAD.
    If MAD == 0 (or no positive values) every entry is None.
    """
    logs = [math.log(v) if v is not None and v > 0 else None for v in values]
    good = [l for l in logs if l is not None]
    if not good:
        return [None] * len(values)
    med = statistics.median(good)
    mad = statistics.median(abs(l - med) for l in good)
    if mad == 0:
        return [None] * len(values)
    return [None if l is None else 0.6745 * (l - med) / mad for l in logs]


def p_two_sided(z):
    return math.erfc(abs(z) / math.sqrt(2))


def bh(pvalues, q=0.05):
    """Benjamini-Hochberg step-up. Returns rejection booleans in original order.

    None entries are never rejected and do not count toward m.
    """
    idx = sorted((i for i, p in enumerate(pvalues) if p is not None), key=lambda i: (pvalues[i], i))
    m = len(idx)
    k = 0
    for rank, i in enumerate(idx, 1):
        if pvalues[i] <= rank * q / m:
            k = rank
    reject = [False] * len(pvalues)
    for i in idx[:k]:
        reject[i] = True
    return reject


def stratified_ratio(strata):
    """COMBINED ratio estimator of the population total of y (not the separate estimator).

    strata: list of {"N_h": population count, "X_h": population total of x,
                     "sample": [(y_i, x_i), ...]}  (needs n_h >= 2 per stratum)
    R = sum N_h*ybar_h / sum N_h*xbar_h ;  Y_hat = R * X with X = sum X_h.
    Linearized variance: V = sum N_h^2 * (1 - n_h/N_h) * s2_dh / n_h,
    where d_i = y_i - R*x_i and s2_dh is its sample variance in stratum h
    (finite population correction included). 90% CI uses z = 1.6449.
    Returns {"point","se","lower","upper","n","ratio","method"}.
    """
    num = den = 0.0
    X = 0.0
    for s in strata:
        n_h, N_h = len(s["sample"]), s["N_h"]
        if n_h < 2:
            raise ValueError("each stratum needs at least 2 sampled units")
        if n_h > N_h:
            raise ValueError("sample larger than stratum population")
        num += N_h * statistics.fmean(y for y, _ in s["sample"])
        den += N_h * statistics.fmean(x for _, x in s["sample"])
        X += s["X_h"]
    if den == 0:
        raise ValueError("estimated auxiliary total is zero")
    R = num / den
    var = 0.0
    for s in strata:
        n_h, N_h = len(s["sample"]), s["N_h"]
        d = [y - R * x for y, x in s["sample"]]
        var += N_h ** 2 * (1 - n_h / N_h) * statistics.variance(d) / n_h
    se = math.sqrt(var)
    point = R * X
    n = sum(len(s["sample"]) for s in strata)
    return {"point": point, "se": se, "lower": point - Z90 * se, "upper": point + Z90 * se,
            "n": n, "ratio": R, "method": "combined ratio, linearized variance, fpc, z=1.6449"}


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def draw_sample(csv_path, strata_col, seed, out_csv, frame_json, n_per_stratum=None, allocation=None):
    """Stratified simple random sample without replacement, reproducible from seed.

    Strata are processed in sorted order; within a stratum rows keep file order and
    random.Random(seed).sample picks row positions. If n exceeds N_h the whole stratum
    is taken. Adds columns _N_h, _n_h, _weight (= N_h/n_h). Returns the frame record.
    """
    if (n_per_stratum is None) == (allocation is None):
        raise ValueError("give exactly one of n_per_stratum or allocation")
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        if strata_col not in fields:
            raise ValueError(f"column {strata_col!r} not found")
        groups = defaultdict(list)
        for row in reader:
            groups[row[strata_col]].append(row)
    rng = random.Random(seed)
    out, sizes = [], {}
    for h in sorted(groups):
        rows = groups[h]
        want = n_per_stratum if allocation is None else int(allocation.get(h, 0))
        k = min(want, len(rows))
        picks = sorted(rng.sample(range(len(rows)), k))
        sizes[h] = k
        for i in picks:
            out.append(dict(rows[i], _N_h=len(rows), _n_h=k, _weight=len(rows) / k))
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields + ["_N_h", "_n_h", "_weight"])
        w.writeheader()
        w.writerows(out)
    frame = {"frame_path": str(csv_path), "frame_sha256": _sha256(csv_path),
             "strata_col": strata_col, "strata_counts": {h: len(groups[h]) for h in sorted(groups)},
             "sample_counts": sizes, "n": len(out), "seed": seed,
             "sample_path": str(out_csv), "sample_sha256": _sha256(out_csv)}
    with open(frame_json, "w", encoding="utf-8") as f:
        json.dump(frame, f, indent=2)
    return frame


def _read(path):
    with open(path, newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        return r.fieldnames or [], list(r)


def _write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def _num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def cmd_robust_z(a):
    fields, rows = _read(a.csv)
    cells = defaultdict(list)
    keys = [c for c in a.cell_cols.split(",") if c]
    for i, r in enumerate(rows):
        cells[tuple(r[k] for k in keys)].append(i)
    for idx in cells.values():
        vals = [_num(rows[i][a.value_col]) for i in idx]
        usable = sum(v is not None and v > 0 for v in vals)
        zs = robust_z(vals) if usable >= a.min_cell else [None] * len(idx)
        for i, z in zip(idx, zs):
            rows[i]["robust_z"] = "" if z is None else repr(z)
            rows[i]["p_value"] = "" if z is None else repr(p_two_sided(z))
    _write(a.out, fields + ["robust_z", "p_value"], rows)


def cmd_bh(a):
    fields, rows = _read(a.csv)
    rej = bh([_num(r[a.p_col]) for r in rows], a.q)
    for r, x in zip(rows, rej):
        r["bh_reject"] = "1" if x else "0"
    _write(a.out, fields + ["bh_reject"], rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Deterministic statistics helpers")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("robust-z")
    p.add_argument("--csv", required=True); p.add_argument("--value-col", required=True)
    p.add_argument("--cell-cols", default=""); p.add_argument("--min-cell", type=int, default=30)
    p.add_argument("--out", required=True)
    p = sub.add_parser("bh")
    p.add_argument("--csv", required=True); p.add_argument("--p-col", required=True)
    p.add_argument("--q", type=float, default=0.05); p.add_argument("--out", required=True)
    p = sub.add_parser("sample")
    p.add_argument("--csv", required=True); p.add_argument("--strata-col", required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--n-per-stratum", type=int); g.add_argument("--allocation")
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--out", required=True); p.add_argument("--frame-out", required=True)
    p = sub.add_parser("ratio")
    p.add_argument("--strata", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "robust-z":
            cmd_robust_z(a)
        elif a.cmd == "bh":
            cmd_bh(a)
        elif a.cmd == "sample":
            alloc = json.load(open(a.allocation, encoding="utf-8")) if a.allocation else None
            print(json.dumps(draw_sample(a.csv, a.strata_col, a.seed, a.out, a.frame_out,
                                         a.n_per_stratum, alloc), indent=2))
        else:
            strata = json.load(open(a.strata, encoding="utf-8"))
            print(json.dumps(stratified_ratio(strata), indent=2))
    except (ValueError, KeyError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
