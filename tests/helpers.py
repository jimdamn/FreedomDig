"""Shared test helpers: a throwaway project root with copies of scripts/ and schemas/."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
HOOKS = REPO / ".claude" / "hooks"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


class TempProject:
    """Context manager: temp dir with scripts/, schemas/ and an empty audit/."""

    def __enter__(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name).resolve()
        shutil.copytree(SCRIPTS, self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(REPO / "schemas", self.root / "schemas")
        (self.root / "audit").mkdir()
        return self

    def __exit__(self, *exc):
        self._td.cleanup()

    def write(self, rel, obj):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        return p

    def ledger(self, *shas):
        rows = ["source,url,method,sha256,retrieved_at,bytes,path,probe"]
        for i, h in enumerate(shas):  # raw files exist with the recorded size (1 byte)
            self.write(f"audit/ledger/raw/f{i}.bin", "x")
            rows.append(f"s,http://x,GET,{h},2026-01-01,1,audit/ledger/raw/f{i}.bin,0")
        self.write("audit/ledger/sources.csv", "\n".join(rows) + "\n")


def run_hook(name, payload, root, *args):
    env = dict(os.environ, CLAUDE_PROJECT_DIR=str(root))
    return subprocess.run([sys.executable, str(HOOKS / name), *args], input=json.dumps(payload),
                          capture_output=True, text=True, env=env, encoding="utf-8")


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def hypothesis(i, dollars=1000.0, txns=(), entity=("UEI:ABCDEFGHJKLM",), awards=("AW1",),
               period="FY2025", rate=0.5, detector="duplicate-payments", agent="A2", tas=("075-0512",)):
    return {"id": f"H-{agent}-{i:04d}", "detector": detector, "rationale": "r",
            "claim": {"anomaly": "a", "proposed_category": "IMPROPER PAYMENT", "scheme_ref": "s"},
            "entity_keys": list(entity), "transaction_ids": list(txns), "tas": list(tas),
            "award_ids": list(awards), "period": period, "dollars": dollars,
            "evidence_paths": ["audit/ledger/raw/x.json"], "prior_hit_rate": rate,
            "prior_hit_rate_source": "default deterministic"}


def verification(hid, tests=None, status="CONFIRMED", category="IMPROPER PAYMENT", **extra):
    tests = tests or {t: "PASS" for t in ("data", "statute", "business", "prior_work", "math")}
    doc = {"hypothesis_id": hid, "tests": tests,
           "reasoning": {t: "reasoning text long enough here" for t in tests},
           "status": status, "final_category": category if status == "CONFIRMED" else None,
           "confidence": 70}
    doc.update(extra)
    return doc
