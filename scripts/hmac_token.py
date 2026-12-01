"""HMAC-SHA256 tokenization of identifiers (NPIs, EINs, claim IDs, ...).

token(identifier) -> "TOK:" + first 32 hex chars of HMAC-SHA256(key, identifier).
The key comes from env var AUDIT_HMAC_KEY (>= 32 chars). Identifiers are
stripped of surrounding whitespace before hashing; nothing else is normalized.

CLI: python scripts/hmac_token.py --csv in.csv --col npi --out out.csv \
         --crosswalk restricted/crosswalk.csv
The crosswalk (token, original) is appended to and must live under a path
component named "restricted". Blank identifiers stay blank.
"""
import argparse
import csv
import hashlib
import hmac
import os
import sys
from pathlib import Path

ENV = "AUDIT_HMAC_KEY"
MIN_KEY = 32


def _key():
    key = os.environ.get(ENV)
    if not key:
        raise RuntimeError(f"{ENV} is not set")
    if len(key) < MIN_KEY:
        raise RuntimeError(f"{ENV} must be at least {MIN_KEY} characters")
    return key.encode("utf-8")


def token(identifier, key=None):
    """Return the deterministic token for one identifier."""
    k = key if key is not None else _key()
    digest = hmac.new(k, str(identifier).strip().encode("utf-8"), hashlib.sha256)
    return "TOK:" + digest.hexdigest()[:32]


def is_restricted(path):
    return "restricted" in [p.lower() for p in Path(path).resolve().parts]


def tokenize_csv(src, col, out, crosswalk):
    """Tokenize column `col`; append new (token, original) pairs to crosswalk. Returns count."""
    if not is_restricted(crosswalk):
        raise ValueError("crosswalk path must be inside a 'restricted' directory")
    if is_restricted(out):
        raise ValueError("tokenized output must not be written inside 'restricted'")
    key = _key()
    with open(src, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        if col not in fields:
            raise ValueError(f"column {col!r} not in {fields}")
        rows = list(reader)
    pairs = {}
    for r in rows:
        orig = (r[col] or "").strip()
        if orig:
            r[col] = pairs.setdefault(orig, token(orig, key))
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    cw = Path(crosswalk)
    seen = set()
    if cw.exists():
        with open(cw, newline="", encoding="utf-8") as f:
            seen = {row["token"] for row in csv.DictReader(f)}
    cw.parent.mkdir(parents=True, exist_ok=True)
    new = cw.exists() and cw.stat().st_size > 0
    with open(cw, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if not new:
            w.writerow(["token", "original"])
        for orig, tok in sorted(pairs.items(), key=lambda kv: kv[1]):
            if tok not in seen:
                w.writerow([tok, orig])
    return len(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Tokenize a CSV column with HMAC-SHA256")
    ap.add_argument("--csv", required=True)
    ap.add_argument("--col", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--crosswalk", required=True)
    a = ap.parse_args(argv)
    try:
        n = tokenize_csv(a.csv, a.col, a.out, a.crosswalk)
    except (RuntimeError, ValueError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(f"tokenized {n} rows -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
