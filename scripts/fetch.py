#!/usr/bin/env python3
"""The only sanctioned way to retrieve evidence. Gated by audit/access_manifest.json,
saves raw bytes, records sha256 in audit/ledger/sources.csv, counts bytes against the budget.

  python scripts/fetch.py --source usaspending --url https://api.usaspending.gov/api/v2/... \
      [--post-json body.json] [--header Authorization:ENV_VAR] [--query-key api_key:SAM_API_KEY] [--probe]

access_manifest.json (human-maintained):
  {"sources": {"usaspending": {"public": true, "confirmed": true, "hosts": ["api.usaspending.gov"]}, ...}}
--probe: allowed for public sources not yet confirmed (Phase 0 only); caps download at 1 MB.
Prints one JSON line: {"path", "sha256", "bytes"}.
"""
import argparse, csv, hashlib, json, os, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
AUDIT = ROOT / "audit"
SECRET_PARAMS = {"api_key", "apikey", "key", "token", "access_token"}


def die(msg):
    sys.stderr.write(f"fetch.py: {msg}\n")
    sys.exit(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--post-json")
    ap.add_argument("--header", action="append", default=[], help="Name:ENV_VAR")
    ap.add_argument("--query-key", action="append", default=[], help="param:ENV_VAR")
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--timeout", type=int, default=120)
    a = ap.parse_args()

    mpath = AUDIT / "access_manifest.json"
    if not mpath.exists():
        die("audit/access_manifest.json does not exist. Stop: the human installs it (phase0 skill).")
    man = json.loads(mpath.read_text(encoding="utf-8"))["sources"]
    src = man.get(a.source) or die(f"source '{a.source}' not in access_manifest.json")
    host = urllib.parse.urlparse(a.url).hostname
    if host not in src.get("hosts", []):
        die(f"host {host} is not listed for source '{a.source}'")
    if not src.get("confirmed"):
        if not (a.probe and src.get("public")):
            die(f"source '{a.source}' is not confirmed; only --probe of public sources is allowed")
    if not src.get("public") and not src.get("dua_confirmed"):
        die(f"non-public source '{a.source}' requires dua_confirmed=true in the manifest (human)")

    bpath = AUDIT / "budget.json"
    if bpath.exists():
        sys.path.insert(0, str(ROOT / "scripts"))
        import budget
        over = budget.over_threshold(bpath)
        if over:
            die(f"budget at or above 80% ({over}). Stop and report.")

    url = a.url
    for qk in a.query_key:
        param, env = qk.split(":", 1)
        val = os.environ.get(env) or die(f"env var {env} not set")
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode({param: val})
    headers = {"User-Agent": "spending-integrity-audit/1.0"}
    for h in a.header:
        name, env = h.split(":", 1)
        headers[name] = os.environ.get(env) or die(f"env var {env} not set")
    body = None
    if a.post_json:
        body = Path(a.post_json).read_bytes()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method="POST" if body else "GET")
    limit = 1_000_000 if a.probe else None
    hosts = set(src.get("hosts", []))

    class SameHosts(urllib.request.HTTPRedirectHandler):
        """Follow redirects only to hosts listed for this source."""
        def redirect_request(self, req, fp, code, msg, hdrs, newurl):
            target = urllib.parse.urlparse(newurl).hostname
            if target not in hosts:
                raise urllib.error.URLError(f"redirect to unlisted host {target}")
            return super().redirect_request(req, fp, code, msg, hdrs, newurl)

    try:
        with urllib.request.build_opener(SameHosts).open(req, timeout=a.timeout) as resp:
            data = resp.read(limit) if limit else resp.read()
            ctype = resp.headers.get("Content-Type", "")
    except (urllib.error.URLError, OSError) as e:
        gaps = AUDIT / "gaps"
        gaps.mkdir(parents=True, exist_ok=True)
        with (gaps / "fetch-failures.md").open("a", encoding="utf-8") as f:
            f.write(f"- {datetime.now(timezone.utc).isoformat()} {a.source} {host}: {type(e).__name__}: {e}\n")
        die(f"fetch failed ({type(e).__name__}: {e}); logged to audit/gaps/fetch-failures.md")

    sha = hashlib.sha256(data).hexdigest()
    ext = ".json" if "json" in ctype else ".csv" if "csv" in ctype else ".zip" if "zip" in ctype else ".bin"
    base = AUDIT / ("ledger/raw" if src.get("public") else "restricted/raw") / a.source
    base.mkdir(parents=True, exist_ok=True)
    out = base / f"{sha[:16]}{ext}"
    out.write_bytes(data)
    if a.post_json:
        (base / f"{sha[:16]}.request.json").write_bytes(body)

    safe = urllib.parse.urlparse(a.url)
    q = [(k, v) for k, v in urllib.parse.parse_qsl(safe.query) if k.lower() not in SECRET_PARAMS]
    safe_url = urllib.parse.urlunparse(safe._replace(query=urllib.parse.urlencode(q)))
    led = AUDIT / "ledger" / "sources.csv"
    led.parent.mkdir(parents=True, exist_ok=True)
    new = not led.exists()
    with led.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["source", "url", "method", "sha256", "retrieved_at", "bytes", "path", "probe"])
        w.writerow([a.source, safe_url, "POST" if body else "GET", sha, datetime.now(timezone.utc).isoformat(),
                    len(data), out.relative_to(ROOT).as_posix(), int(a.probe)])
    bpath = AUDIT / "budget.json"
    if bpath.exists():
        sys.path.insert(0, str(ROOT / "scripts"))
        import budget
        budget.add_bytes(bpath, len(data))
    print(json.dumps({"path": out.relative_to(ROOT).as_posix(), "sha256": sha, "bytes": len(data)}))


if __name__ == "__main__":
    main()
