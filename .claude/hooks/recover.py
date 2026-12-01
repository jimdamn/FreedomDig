#!/usr/bin/env python3
"""SessionStart hook (startup, resume, compact): re-injects the audit state digest so work
resumes from files, not memory. Output is added to context. Kept under ~400 words."""
import json, os, sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
A = ROOT / "audit"
out = ["[audit state re-injected by hook]"]
if not A.exists():
    out.append("No ./audit workspace yet. Load the `phase0` skill and begin Phase 0.")
else:
    s = A / "STATE.md"
    if s.exists():
        lines = s.read_text(encoding="utf-8").splitlines()[:40]
        out.append("\n".join(lines))
    b = A / "budget.json"
    if b.exists():
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            import budget
            u = budget.usage(budget.load(b))
            out.append("Budget used: " + ", ".join(f"{k} {v:.0%}" for k, v in u.items()))
        except Exception:
            pass
    out.append("Resume from STATE.md 'Next step'. Do not redo tasks marked done in audit/tasks/.")
print("\n".join(out))
