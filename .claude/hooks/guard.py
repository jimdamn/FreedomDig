#!/usr/bin/env python3
"""PreToolUse guard. Enforces hard rules deterministically.

Usage (from hooks):  python .claude/hooks/guard.py global
                     python .claude/hooks/guard.py agent <name>
Exit 2 + stderr = block (reason is shown to the model). Exit 0 = allow.
Fails closed: any internal error also exits 2. Needs jsonschema (requirements.txt).

Limit: Bash checks are pattern-based. They stop accidental and casual misuse, not a
determined adversary. Scripts re-validate files (triage.py, validate.py) as a second line.
"""
import fnmatch
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
AUDIT = ROOT / "audit"
sys.path.insert(0, str(ROOT / "scripts"))

# Per-agent write allowlists (paths relative to project root, fnmatch globs; * also matches /).
ALLOW = {
    "ingest":    ["audit/ledger/*", "audit/restricted/raw/*", "audit/gaps/*", "audit/work/ingest/*"],
    "detect":    ["audit/hypotheses/H-A2-*", "audit/work/detect/*", "audit/gaps/*"],
    "entity":    ["audit/entities/*", "audit/restricted/entities/*", "audit/work/entity/*", "audit/gaps/*"],
    "benchmark": ["audit/hypotheses/H-A4-*", "audit/work/benchmark/*", "audit/gaps/*"],
    "verify":    ["audit/verification/V-*", "audit/findings/F-*", "audit/restricted/findings/F-*", "audit/work/verify/*"],
    "report":    ["audit/staging/*", "audit/restricted/referrals/*", "audit/findings/F-*", "audit/restricted/findings/F-*",
                  "audit/work/report/*"],
}
# Paths no agent (including the lead) may write. Humans edit these; scripts write the ledger and budget.
PROTECTED = ["audit/public/*", ".claude/*", "CLAUDE.md", "schemas/*", "scripts/*", "tests/*",
             "audit/access_manifest.json", "audit/approvals/*", "audit/budget.json", "audit/ledger/sources.csv"]
PROTECTED_RE = re.compile(r"(?i)(audit[\\/]+public|\.claude[\\/]|CLAUDE\.md|schemas[\\/]|scripts[\\/]|tests[\\/]|"
                          r"access_manifest\.json|approvals[\\/]|budget\.json|sources\.csv)")
# Verifier stays blind to detector, rationale and prior: it reads only stripped triage batches.
BLIND = {"verify": ["audit/hypotheses/*", "audit/hypotheses.md", "audit/work/detect/*",
                    "audit/work/benchmark/*", "audit/triage/status.json", "audit/detectors/*"]}

PII = [
    (r"\b(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b", "SSN-like number"),
    (r"\b[1-9][AC-HJKMNP-RT-Y][AC-HJKMNP-RT-Y0-9]\d[AC-HJKMNP-RT-Y][AC-HJKMNP-RT-Y0-9]\d[AC-HJKMNP-RT-Y]{2}\d{2}\b",
     "Medicare Beneficiary Identifier"),
    (r"(?i)\b(npi|ssn|dob|date of birth|hicn|mbi|beneficiary[ _-]?id)\b\W{0,3}[:=]?\s*\"?\d",
     "raw individual identifier (tokenize with scripts/hmac_token.py)"),
]
VERDICT = re.compile(r"(?i)\b(committed (?:fraud|a crime)|is corrupt|stole|embezzl\w*|fraudster|guilty of|"
                     r"kickbacks? (?:were|was) paid)\b")
SECRET = re.compile(r"(?i)(echo|printenv|print|cat|type|Write-Output)\b[^|;&]*\$\{?\w*(KEY|TOKEN|SECRET|PASSWORD)\w*"
                    r"|(^|[;&|(]\s*)(env|printenv|set|export\s+-p)\s*($|[;&|>])|os\.environ|getenv|\$env:|"
                    r"Get-ChildItem\s+env:|\b(gci|dir|ls)\s+env:")
ENV_IN_CODE = re.compile(r"os\.environ|getenv|Sys\.getenv|process\.env")
NET = re.compile(r"(?i)\b(curl|wget|Invoke-WebRequest|iwr|Invoke-RestMethod|irm|httpie|aria2c|Net\.WebClient|"
                 r"certutil|bitsadmin|Start-BitsTransfer|importlib|__import__|ftplib|smtplib|websocket)\b")
NET_CODE = re.compile(r"(?i)(import\s+(urllib|requests|httpx|socket|http\.client)|from\s+(urllib|requests|httpx|http)\b)")
WRITE_VERB = re.compile(r"(?i)(\bsed\s+-i|\b(cp|mv|rm|del|copy|move|tee|touch|truncate|Out-File|Set-Content|"
                        r"Add-Content|Remove-Item|Copy-Item|Move-Item|New-Item)\b)")
REDIRECT = re.compile(r"(?:^|[^0-9&>])>>?\s*([^\s;&|>]+)|\b1>>?\s*([^\s;&|>]+)")
INLINE_CODE = re.compile(r"(?i)\b(python3?|py|node|Rscript|perl|ruby)(\.exe)?\s+(-\S*\s+)*(-c|-e|-)(\s|$)|<<|"
                         r"\|\s*(python3?|py|sh|bash|pwsh|powershell)\b")
CODE_EXT = (".py", ".sql", ".sh", ".ps1", ".r", ".js")


def block(msg):
    sys.stderr.write(f"BLOCKED by audit guard: {msg}\n")
    sys.exit(2)


def rel(p):
    try:
        path = Path(p)
        if not path.is_absolute():
            path = ROOT / path
        return path.resolve().relative_to(ROOT).as_posix()
    except Exception:
        return None


def match(r, globs):
    return any(fnmatch.fnmatch(r, g) for g in globs)


def blind_ref(text, agent):
    """Return the blind glob whose path text appears in `text`, if any."""
    t = text.replace("\\", "/")
    for g in BLIND.get(agent, []):
        frag = g.rstrip("*").rstrip("/")[len("audit/"):]
        if frag and frag in t:
            return g
    return None


def new_content(tool, ti, r):
    """Return the full file content as it would be after the write/edit."""
    if tool == "Write":
        return ti.get("content", "")
    path = ROOT / r
    old = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    if tool == "NotebookEdit":  # check the existing notebook plus the new cell source
        return old + "\n" + str(ti.get("new_source", ""))
    edits = ti.get("edits") or [{"old_string": ti.get("old_string", ""), "new_string": ti.get("new_string", ""),
                                 "replace_all": ti.get("replace_all", False)}]
    for e in edits:
        o, n = e.get("old_string", ""), e.get("new_string", "")
        old = old.replace(o, n) if e.get("replace_all") else old.replace(o, n, 1)
    return old


def check_write(tool, ti, agent):
    r = rel(ti.get("file_path") or ti.get("notebook_path") or "")
    if r is None:
        block("writes outside the project directory are not allowed.")
    if match(r, PROTECTED):
        block(f"{r} is protected. Only the human edits it (rules, schemas, scripts, manifest, approvals, budget, "
              "ledger index, public/).")
    if agent and not match(r, ALLOW.get(agent, [])):
        block(f"agent '{agent}' may only write {ALLOW.get(agent)}; got {r}. Return results to the lead instead.")
    content = new_content(tool, ti, r)
    is_code = r.lower().endswith(CODE_EXT)
    if NET_CODE.search(content) or (is_code and NET.search(content)):
        block("network code in agent-written files is not allowed; scripts/fetch.py is the only retrieval path.")
    if agent and is_code:
        if ENV_IN_CODE.search(content):
            block("agent code may not read environment variables; fetch.py and hmac_token.py handle credentials.")
        m = PROTECTED_RE.search(re.sub(r"scripts[\\/]", "", content))  # importing scripts/ helpers is fine
        if m:
            block(f"agent code may not reference protected path '{m.group(0)}'.")
        b = blind_ref(content, agent)
        if b:
            block(f"agent '{agent}' code may not reference {b}.")
    if not r.startswith("audit/restricted/"):
        for pat, label in PII:
            if re.search(pat, content):
                block(f"{label} detected in {r}. Restricted values stay in audit/restricted/; "
                      "reference them by path/record id or token.")
    if r.startswith(("audit/staging/", "audit/findings/", "audit/restricted/findings/")):
        m = VERDICT.search(content)
        if m:
            block(f"verdict language '{m.group(0)}' in {r}. Describe what records show and the pattern matched.")
    if r.endswith(".json") and re.match(r"audit/(hypotheses|verification|findings|restricted/findings|tasks)/", r):
        try:
            doc = json.loads(content)
        except json.JSONDecodeError as e:
            block(f"{r} is not valid JSON: {e}")
        import validate  # scripts/validate.py
        errs = validate.check(r, doc, ROOT)
        if errs:
            block(f"{r} fails validation: " + "; ".join(errs[:5]))
        if agent != "report" and isinstance(doc, dict) and doc.get("public_safe") is True and agent:
            block("only the report agent may set public_safe=true.")


def write_targets(cmd):
    """Redirect targets in a shell command (ignores 2>&1, /dev/null, $null, nul)."""
    out = []
    for a, b in REDIRECT.findall(cmd):
        t = (a or b).strip("'\"")
        if t and not t.startswith("&") and t.lower() not in ("/dev/null", "$null", "nul"):
            out.append(t)
    return out


def check_bash(ti, agent):
    cmd = ti.get("command", "")
    for pat, label in PII:
        if re.search(pat, cmd):
            block(f"{label} in a shell command. Commands are logged; reference restricted values by path and record id.")
    if NET.search(cmd):
        block("network retrieval must go through `python scripts/fetch.py` so it is gated, hashed and logged.")
    if re.search(r"(?i)(urllib|requests\.|httpx|http\.client|socket\.|pip3? install|npm i)", cmd):
        block("inline network code and package installs are not allowed; use scripts/fetch.py, ask the human for packages.")
    if SECRET.search(cmd):
        block("printing or reading credentials / environment variables is not allowed.")
    for t in write_targets(cmd):
        r = rel(t)
        if r is None or match(r, PROTECTED) or (agent and not match(r, ALLOW.get(agent, []))):
            block(f"redirect to {t} is not allowed (protected, outside the project, or outside your write area).")
    if WRITE_VERB.search(cmd) and PROTECTED_RE.search(cmd):
        block("rules, schemas, scripts, tests, ledger index, budget, access manifest, approvals and public/ "
              "are human-edited only.")
    if re.search(r"\brm\s+-[rf]+\s+.*audit\b|\bgit\s+push\b|\bgit\s+reset\s+--hard\b", cmd):
        block("destructive or outward-facing command.")
    if agent:
        if INLINE_CODE.search(cmd):
            block("agents run code from files: write the script under audit/work/<agent>/ and run `python <path>`.")
        b = blind_ref(cmd, agent)
        if b:
            block(f"agent '{agent}' must not touch {b}; verify from the triage batch and source records only.")


def check_agent_launch(ti):
    prompt = ti.get("prompt", "")
    m = re.search(r"audit/tasks/(T-\d{4,})\.json", prompt)
    if not m or not (AUDIT / "tasks" / f"{m.group(1)}.json").exists():
        block("every sub-agent launch must cite an existing task card: audit/tasks/T-XXXX.json (schemas/task_card.json).")
    bpath = AUDIT / "budget.json"
    if bpath.exists():
        import budget
        over = budget.over_threshold(bpath, launching=True)
        if over:
            block(f"budget at or above 80% ({over}). Stop and report to the human.")


def check_read(ti, agent=None, search=False):
    r = rel(ti.get("file_path", "") or ti.get("path", "") or ".")
    blind = BLIND.get(agent, [])
    if r is not None and blind:
        # A search rooted at a blind path, or at any ancestor of one, could surface blind files.
        hit = match(r, blind) or match(r + "/", blind) or (
            search and any(g.startswith("" if r == "." else r + "/") for g in blind))
        if hit:
            block(f"agent '{agent}' must not read or search {r}; verify from the triage batch and source "
                  "records only (search a specific subdirectory such as audit/triage/<run_id>/).")
    if r and r.startswith(("audit/ledger/", "audit/restricted/")):
        p = ROOT / r
        if p.is_file() and p.stat().st_size > 2_000_000:
            block(f"{r} is over 2 MB. Query it with python/sqlite instead of reading it into context.")


def main():
    if importlib.util.find_spec("jsonschema") is None:
        block("jsonschema is not installed, so validation cannot run. Ask the human: pip install -r requirements.txt")
    mode = sys.argv[1] if len(sys.argv) > 1 else "global"
    agent = sys.argv[2] if mode == "agent" and len(sys.argv) > 2 else None
    data = json.load(sys.stdin)
    tool, ti = data.get("tool_name", ""), data.get("tool_input", {}) or {}
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        check_write(tool, ti, agent)
    elif tool in ("Bash", "PowerShell"):
        check_bash(ti, agent)
    elif tool in ("Agent", "Task") and mode == "global":
        check_agent_launch(ti)
    elif tool in ("Read", "Grep", "Glob"):
        check_read(ti, agent, search=tool != "Read")
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # fail closed: any exit code other than 2 would let the tool run
        sys.stderr.write(f"BLOCKED by audit guard (internal error, failing closed): {type(e).__name__}: {e}\n")
        sys.exit(2)
