#!/usr/bin/env python3
"""PostToolUse logger: appends one line per action to audit/log.md (and audit/restricted/access.log
when a restricted path is touched). Never logs file contents. Always exits 0."""
import hashlib, json, os, re, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
AUDIT = ROOT / "audit"


def main():
    if not AUDIT.exists():
        return
    d = json.load(sys.stdin)
    tool, ti = d.get("tool_name", ""), d.get("tool_input", {}) or {}
    who = d.get("agent_type") or d.get("agent_id") or "orchestrator"
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    target, digest = "", ""
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit", "Read", "Grep", "Glob"):
        target = ti.get("file_path") or ti.get("notebook_path") or ti.get("path") or ""
        if tool in ("Grep", "Glob"):
            tool = "Read"  # searches are reads: logged only when they touch restricted/
        p = Path(target)
        if tool != "Read" and p.exists() and p.is_file():
            digest = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
        try:
            target = p.resolve().relative_to(ROOT).as_posix()
        except Exception:
            pass
    elif tool in ("Bash", "PowerShell"):
        target = re.sub(r"\s+", " ", ti.get("command", ""))[:160]
    elif tool in ("Agent", "Task"):
        m = re.search(r"audit/tasks/T-\d+\.json", ti.get("prompt", ""))
        target = f"{ti.get('subagent_type', '?')} {m.group(0) if m else ''}"
    else:
        target = tool
    if tool == "Read" and not target.startswith("audit/restricted/"):
        return  # reads of non-restricted files are not logged
    line = f"| {ts} | {who} | {tool} | {target.replace('|', '/')} | {digest} |\n"
    if "restricted" in target:
        with (AUDIT / "restricted").joinpath("access.log").open("a", encoding="utf-8") as f:
            f.write(line)
        line = f"| {ts} | {who} | {tool} | [restricted path] | {digest} |\n"
    with (AUDIT / "log.md").open("a", encoding="utf-8") as f:
        f.write(line)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # logging must never break the session
        sys.stderr.write(f"log hook error: {e}\n")
    sys.exit(0)
