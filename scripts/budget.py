#!/usr/bin/env python3
"""Sprint budget counter. audit/budget.json:
{"sprint": "S1", "started": "<iso>", "caps": {"agent_launches": 60, "hours": 40, "gb": 500},
 "used": {"agent_launches": 0, "bytes": 0}}
CLI: python scripts/budget.py status | start <sprint-id>
"""
import json, sys
from datetime import datetime, timezone
from pathlib import Path

THRESHOLD = 0.8
DEFAULT_CAPS = {"agent_launches": 60, "hours": 40, "gb": 500}


def _now():
    return datetime.now(timezone.utc)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, b):
    Path(path).write_text(json.dumps(b, indent=2), encoding="utf-8")


def usage(b):
    hours = (_now() - datetime.fromisoformat(b["started"])).total_seconds() / 3600
    return {"agent_launches": b["used"].get("agent_launches", 0) / b["caps"]["agent_launches"],
            "hours": hours / b["caps"]["hours"],
            "gb": b["used"].get("bytes", 0) / 1e9 / b["caps"]["gb"]}


def over_threshold(path, launching=False):
    """Return a description if any cap is at/over 80% (counting this launch); else ''. Records the launch."""
    b = load(path)
    if launching:
        b["used"]["agent_launches"] = b["used"].get("agent_launches", 0) + 1
    u = usage(b)
    over = {k: round(v, 2) for k, v in u.items() if v >= THRESHOLD}
    if over and launching:
        b["used"]["agent_launches"] -= 1  # launch refused, do not count it
    save(path, b)
    return ", ".join(f"{k}={v:.0%}" for k, v in over.items())


def add_bytes(path, n):
    b = load(path)
    b["used"]["bytes"] = b["used"].get("bytes", 0) + n
    save(path, b)
    return usage(b)


if __name__ == "__main__":
    p = Path("audit/budget.json")
    if sys.argv[1:2] == ["start"]:
        caps = load(p)["caps"] if p.exists() else DEFAULT_CAPS
        save(p, {"sprint": sys.argv[2], "started": _now().isoformat(), "caps": caps, "used": {"agent_launches": 0, "bytes": 0}})
    b = load(p)
    print(json.dumps({"sprint": b["sprint"], "caps": b["caps"], "share_used": {k: round(v, 3) for k, v in usage(b).items()}}))
