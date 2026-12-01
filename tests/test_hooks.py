"""Feed sample hook JSON on stdin to the hooks and check exit codes / side effects."""
import json
import os
import subprocess
import sys
import unittest
from datetime import datetime, timezone

from helpers import HOOKS, TempProject, hypothesis, run_hook


def guard(p, tool, ti, *mode):
    return run_hook("guard.py", {"tool_name": tool, "tool_input": ti}, p.root, *(mode or ("global",)))


def write(path, content):
    return ("Write", {"file_path": path, "content": content})


class GuardWriteTest(unittest.TestCase):
    def assertBlocked(self, r, text=""):
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn(text, r.stderr)

    def assertAllowed(self, r):
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_protected_paths(self):
        with TempProject() as p:
            for path in ("audit/public/REPORT.md", ".claude/settings.json", "CLAUDE.md", "schemas/x.json",
                         "scripts/x.py", "tests/x.py", "audit/access_manifest.json", "audit/approvals/a.md"):
                self.assertBlocked(guard(p, *write(path, "x")), "protected")

    def test_outside_project(self):
        with TempProject() as p:
            self.assertBlocked(guard(p, *write(str(p.root.parent / "elsewhere.txt"), "x")), "outside")

    def test_orchestrator_may_write_state(self):
        with TempProject() as p:
            self.assertAllowed(guard(p, *write("audit/STATE.md", "phase 0")))

    def test_agent_allowlist(self):
        with TempProject() as p:
            self.assertAllowed(guard(p, *write("audit/work/detect/notes.md", "ok"), "agent", "detect"))
            self.assertBlocked(guard(p, *write("audit/STATE.md", "x"), "agent", "detect"), "may only write")
            self.assertBlocked(guard(p, *write("audit/hypotheses/H-A4-0001.json", "{}"), "agent", "detect"))
            self.assertAllowed(guard(p, *write("audit/restricted/raw/x.csv", "ssn 123-45-6789"), "agent", "ingest"))

    def test_pii_blocked_outside_restricted(self):
        with TempProject() as p:
            self.assertBlocked(guard(p, *write("audit/work/detect/a.md", "id 123-45-6789")), "SSN")
            self.assertBlocked(guard(p, *write("audit/work/detect/a.md", "MBI 1EG4TE5MK73")), "Medicare")
            self.assertBlocked(guard(p, *write("audit/work/detect/a.md", "npi: 1234567890")), "identifier")
            self.assertAllowed(guard(p, *write("audit/restricted/x.md", "id 123-45-6789")))

    def test_verdict_language(self):
        with TempProject() as p:
            self.assertBlocked(guard(p, *write("audit/staging/REPORT.md", "Vendor X committed fraud.")), "verdict")
            self.assertAllowed(guard(p, *write("audit/staging/REPORT.md", "Records show X. Referred for review.")))

    def test_network_code_in_file(self):
        with TempProject() as p:
            self.assertBlocked(guard(p, *write("audit/work/detect/q.py", "import requests\n")), "network")

    def test_schema_validation_on_write(self):
        with TempProject() as p:
            h = hypothesis(1)
            self.assertAllowed(guard(p, *write("audit/hypotheses/H-A2-0001.json", json.dumps(h)), "agent", "detect"))
            del h["claim"]
            self.assertBlocked(guard(p, *write("audit/hypotheses/H-A2-0001.json", json.dumps(h))), "validation")
            self.assertBlocked(guard(p, *write("audit/hypotheses/H-A2-0002.json", "{bad")), "not valid JSON")

    def test_edit_is_checked_on_resulting_content(self):
        with TempProject() as p:
            p.write("audit/work/detect/a.md", "amount: 5")
            ti = {"file_path": "audit/work/detect/a.md", "old_string": "amount: 5", "new_string": "ssn: 123-45-6789"}
            self.assertBlocked(guard(p, "Edit", ti), "SSN")

    def test_verify_cannot_set_public_safe(self):
        with TempProject() as p:
            doc = {"public_safe": True}
            r = guard(p, *write("audit/findings/F-0001.json", json.dumps(doc)), "agent", "verify")
            self.assertEqual(r.returncode, 2)


class GuardBashTest(unittest.TestCase):
    def bash(self, p, cmd, *mode):
        return guard(p, "Bash", {"command": cmd}, *mode)

    def test_blocked_commands(self):
        with TempProject() as p:
            for cmd in ("curl https://x.gov", "wget x", "python -c 'import urllib.request'", "pip install foo",
                        "echo $SAM_API_KEY", "cp a.md audit/public/", "sed -i s/a/b/ scripts/gate.py",
                        "rm -rf audit", "git push origin main", "Invoke-WebRequest x"):
                self.assertEqual(self.bash(p, cmd).returncode, 2, cmd)

    def test_allowed_commands(self):
        with TempProject() as p:
            for cmd in ("python scripts/fetch.py --source usaspending --url https://api.usaspending.gov/x",
                        "python scripts/triage.py", "python -m unittest discover -s tests", "ls audit"):
                self.assertEqual(self.bash(p, cmd).returncode, 0, cmd)

    def test_powershell_is_checked_too(self):
        with TempProject() as p:
            self.assertEqual(guard(p, "PowerShell", {"command": "iwr https://x"}).returncode, 2)


class GuardPass5Test(unittest.TestCase):
    """Bypasses found in the Pass 5 review."""

    def bash(self, p, cmd, *mode):
        return guard(p, "Bash", {"command": cmd}, *mode).returncode

    def test_agent_bash_bypasses_blocked(self):
        with TempProject() as p:
            self.assertEqual(self.bash(p, "cat audit/hypotheses/H-A2-0001.json", "agent", "verify"), 2)
            self.assertEqual(self.bash(p, r"type audit\hypotheses.md", "agent", "verify"), 2)
            self.assertEqual(self.bash(p, "python -c \"open('CLAUDE.md','w')\"", "agent", "detect"), 2)
            self.assertEqual(self.bash(p, "python - <<EOF\nprint(1)\nEOF", "agent", "detect"), 2)
            self.assertEqual(self.bash(p, "echo {} > audit/findings/F-0001.json", "agent", "detect"), 2)
            self.assertEqual(self.bash(p, "python audit/work/detect/T0001/dup.py", "agent", "detect"), 0)

    def test_agent_code_files_checked(self):
        with TempProject() as p:
            self.assertEqual(guard(p, *write("audit/work/detect/x.py", "open('CLAUDE.md','w')"), "agent", "detect").returncode, 2)
            self.assertEqual(guard(p, *write("audit/work/verify/x.py", "open('audit/hypotheses/H.json')"), "agent", "verify").returncode, 2)
            self.assertEqual(guard(p, *write("audit/work/detect/x.py", "import os\nos.environ['K']"), "agent", "detect").returncode, 2)
            ok = "import sys\nsys.path.insert(0, 'scripts')\nimport stats\n"
            self.assertEqual(guard(p, *write("audit/work/detect/x.py", ok), "agent", "detect").returncode, 0)

    def test_redirects_parsed_not_pattern_matched(self):
        with TempProject() as p:
            self.assertEqual(self.bash(p, "python scripts/fetch.py --source a --url https://x.gov/y 2>&1"), 0)
            self.assertEqual(self.bash(p, "python scripts/stats.py bh --csv a --p-col p --out b > audit/work/x.txt"), 0)
            self.assertEqual(self.bash(p, "python scripts/x.py > scripts/gate.py"), 2)
            self.assertEqual(self.bash(p, "echo x >> audit/ledger/sources.csv"), 2)

    def test_secrets_and_env(self):
        with TempProject() as p:
            for cmd in ("env | grep KEY", "printenv", "python -c \"import os;print(os.environ)\"",
                        "Get-ChildItem env:", "echo $env:SAM_API_KEY"):
                self.assertEqual(self.bash(p, cmd), 2, cmd)

    def test_pii_in_command(self):
        with TempProject() as p:
            self.assertEqual(self.bash(p, "grep 123-45-6789 audit/restricted/raw/x.csv"), 2)

    def test_ledger_index_and_budget_protected(self):
        with TempProject() as p:
            self.assertEqual(guard(p, *write("audit/ledger/sources.csv", "x"), "agent", "ingest").returncode, 2)
            self.assertEqual(guard(p, *write("audit/budget.json", "{}")).returncode, 2)

    def test_fails_closed(self):
        with TempProject() as p:
            r = subprocess.run([sys.executable, str(HOOKS / "guard.py"), "global"], input="not json",
                               capture_output=True, text=True, env=dict(os.environ, CLAUDE_PROJECT_DIR=str(p.root)))
            self.assertEqual(r.returncode, 2)

    def test_notebook_new_source_checked(self):
        with TempProject() as p:
            p.write("audit/work/n.ipynb", "{}")
            ti = {"notebook_path": "audit/work/n.ipynb", "new_source": "ssn 123-45-6789"}
            self.assertEqual(guard(p, "NotebookEdit", ti).returncode, 2)

    def test_only_report_sets_public_safe(self):
        with TempProject() as p:
            r = guard(p, *write("audit/findings/F-0001.json", json.dumps({"public_safe": True})), "agent", "verify")
            self.assertEqual(r.returncode, 2)


class GuardAgentLaunchTest(unittest.TestCase):
    def test_requires_task_card(self):
        with TempProject() as p:
            r = guard(p, "Agent", {"prompt": "go detect stuff", "subagent_type": "detect"})
            self.assertEqual(r.returncode, 2)
            p.write("audit/tasks/T-0001.json", {})
            r = guard(p, "Agent", {"prompt": "Task card: audit/tasks/T-0001.json", "subagent_type": "detect"})
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_budget_blocks_at_80pct(self):
        with TempProject() as p:
            p.write("audit/tasks/T-0001.json", {})
            p.write("audit/budget.json", {"sprint": "S1", "started": datetime.now(timezone.utc).isoformat(),
                                          "caps": {"agent_launches": 10, "hours": 40, "gb": 500},
                                          "used": {"agent_launches": 7, "bytes": 0}})
            r = guard(p, "Agent", {"prompt": "audit/tasks/T-0001.json"})
            self.assertEqual(r.returncode, 2)
            self.assertIn("budget", r.stderr)

    def test_agent_mode_does_not_gate_launches(self):
        with TempProject() as p:
            self.assertEqual(guard(p, "Agent", {"prompt": "x"}, "agent", "detect").returncode, 0)


class GuardReadTest(unittest.TestCase):
    def test_large_ledger_read_blocked(self):
        with TempProject() as p:
            big = p.root / "audit/ledger/raw/big.json"
            big.parent.mkdir(parents=True)
            big.write_bytes(b"0" * 2_000_001)
            self.assertEqual(guard(p, "Read", {"file_path": str(big)}).returncode, 2)
            small = p.write("audit/ledger/raw/small.json", "{}")
            self.assertEqual(guard(p, "Read", {"file_path": str(small)}).returncode, 0)


class GuardBlindVerifierTest(unittest.TestCase):
    def test_verify_cannot_read_detector_side(self):
        with TempProject() as p:
            h = p.write("audit/hypotheses/H-A2-0001.json", "{}")
            self.assertEqual(guard(p, "Read", {"file_path": str(h)}, "agent", "verify").returncode, 2)
            self.assertEqual(guard(p, "Grep", {"pattern": "x", "path": "audit/hypotheses"}, "agent", "verify").returncode, 2)
            self.assertEqual(guard(p, "Grep", {"pattern": "x"}, "agent", "verify").returncode, 2)
            self.assertEqual(guard(p, "Glob", {"pattern": "**/*.json", "path": "audit"}, "agent", "verify").returncode, 2)
            self.assertEqual(guard(p, "Glob", {"pattern": "*.json", "path": "audit/triage/abc"}, "agent", "verify").returncode, 0)
            self.assertEqual(guard(p, "Read", {"file_path": str(h)}, "agent", "report").returncode, 0)
            b = p.write("audit/triage/abc/batch-01/H-A2-0001.json", "{}")
            self.assertEqual(guard(p, "Read", {"file_path": str(b)}, "agent", "verify").returncode, 0)


class LogAndRecoverTest(unittest.TestCase):
    def test_log_writes_line_and_hides_restricted(self):
        with TempProject() as p:
            f = p.write("audit/work/a.md", "x")
            r = run_hook("log.py", {"tool_name": "Write", "tool_input": {"file_path": str(f)}}, p.root)
            self.assertEqual(r.returncode, 0)
            self.assertIn("audit/work/a.md", (p.root / "audit/log.md").read_text(encoding="utf-8"))
            (p.root / "audit/restricted").mkdir()
            g = p.write("audit/restricted/raw.csv", "x")
            run_hook("log.py", {"tool_name": "Read", "tool_input": {"file_path": str(g)}}, p.root)
            log = (p.root / "audit/log.md").read_text(encoding="utf-8")
            self.assertIn("[restricted path]", log)
            self.assertNotIn("raw.csv", log)
            self.assertIn("raw.csv", (p.root / "audit/restricted/access.log").read_text(encoding="utf-8"))

    def test_log_never_fails(self):
        with TempProject() as p:
            r = run_hook("log.py", {"tool_name": "Write", "tool_input": None}, p.root)
            self.assertEqual(r.returncode, 0)

    def test_recover_outputs_state(self):
        with TempProject() as p:
            p.write("audit/STATE.md", "Phase: 1\nNext step: triage")
            r = run_hook("recover.py", {}, p.root)
            self.assertIn("Next step: triage", r.stdout)
        with TempProject() as p:
            (p.root / "audit").rmdir()
            self.assertIn("phase0", run_hook("recover.py", {}, p.root).stdout)


if __name__ == "__main__":
    unittest.main()
