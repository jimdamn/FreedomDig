"""Unit tests for scripts/: budget, coverage, fetch, gate, hmac_token, stats, suppress, validate."""
import csv
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from helpers import TempProject, hypothesis, sha, verification
import budget
import coverage
import fetch
import gate
import hmac_token
import stats
import suppress
import validate

ALL_PASS = {t: "PASS" for t in gate.TESTS}


class BudgetTest(unittest.TestCase):
    def make(self, p, launches=0, hours_ago=0.0, gb=0):
        started = (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).isoformat()
        path = p.root / "audit/budget.json"
        budget.save(path, {"sprint": "S1", "started": started, "caps": dict(budget.DEFAULT_CAPS),
                           "used": {"agent_launches": launches, "bytes": gb * 10 ** 9}})
        return path

    def test_launch_counted_when_under(self):
        with TempProject() as p:
            path = self.make(p, launches=10)
            self.assertEqual(budget.over_threshold(path, launching=True), "")
            self.assertEqual(budget.load(path)["used"]["agent_launches"], 11)

    def test_launch_refused_at_80pct_not_counted(self):
        with TempProject() as p:
            path = self.make(p, launches=47)  # 48/60 = 80%
            self.assertIn("agent_launches", budget.over_threshold(path, launching=True))
            self.assertEqual(budget.load(path)["used"]["agent_launches"], 47)

    def test_hours_and_bytes(self):
        with TempProject() as p:
            path = self.make(p, hours_ago=33)
            self.assertIn("hours", budget.over_threshold(path))
            path = self.make(p)
            u = budget.add_bytes(path, 400 * 10 ** 9)
            self.assertAlmostEqual(u["gb"], 0.8)


class CoverageTest(unittest.TestCase):
    CSV = ("account_id,agency,outlays,high_risk,ip_rate,classified\n"
           "A1,HHS,5000000000,1,0.07,0\n"
           "A2,HHS,-2000000000,0,,0\n"
           "A3,DOD,100000,0,,0\n"
           "C1,ODNI,9e10,0,,1\n")

    def cov(self, p):
        p.write("accounts.csv", self.CSV)
        return coverage.build(p.root / "accounts.csv")

    def test_build_and_duplicate(self):
        with TempProject() as p:
            c = self.cov(p)
            self.assertEqual(c["accounts"]["C1"]["status"], "EXEMPT-CLASSIFIED")
            p.write("dup.csv", self.CSV + "A1,HHS,1,0,,0\n")
            with self.assertRaises(ValueError):
                coverage.build(p.root / "dup.csv")

    def test_ev_and_prioritize(self):
        with TempProject() as p:
            c = self.cov(p)
            self.assertAlmostEqual(coverage.ev(c["accounts"]["A1"]), 5e9 * 0.07)
            self.assertAlmostEqual(coverage.ev(c["accounts"]["A2"]), 2e9 * 0.01)
            self.assertEqual(coverage.ev(c["accounts"]["C1"]), 0)
            out = coverage.prioritize(c, 2, 0.0, 1)
            picked = [a["account_id"] for g in out for a in g["accounts"]]
            self.assertEqual(sorted(picked), ["A1", "A2"])
            self.assertEqual(coverage.prioritize(c, 2, 0.5, 7), coverage.prioritize(c, 2, 0.5, 7))

    def test_report_completion_rules(self):
        with TempProject() as p:
            c = self.cov(p)
            r = coverage.report(c)
            self.assertFalse(r["complete"])
            self.assertEqual(r["accounts"], 3)
            for a in ("A1", "A2"):
                coverage.set_status(c, a, "TRIAGED")
            coverage.set_status(c, "A3", "DATA-GAP")
            self.assertFalse(coverage.report(c)["complete"])  # DATA-GAP without note
            coverage.set_status(c, "A3", "DATA-GAP", gap_note="no award data")
            self.assertTrue(coverage.report(c)["complete"])
            with self.assertRaises(ValueError):
                coverage.set_status(c, "A3", "DONE")
            with self.assertRaises(KeyError):
                coverage.set_status(c, "ZZ", "SCREENED")

    def test_cli_refuses_overwrite(self):
        with TempProject() as p:
            p.write("accounts.csv", self.CSV)
            out = str(p.root / "cov.json")
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(coverage.main(["build", "--accounts", str(p.root / "accounts.csv"), "--out", out]), 0)
                self.assertEqual(coverage.main(["build", "--accounts", str(p.root / "accounts.csv"), "--out", out]), 2)


class FetchTest(unittest.TestCase):
    MAN = {"sources": {
        "pub": {"public": True, "confirmed": True, "hosts": ["api.example.gov"]},
        "unconf": {"public": True, "confirmed": False, "hosts": ["api.example.gov"]},
        "priv": {"public": False, "confirmed": True, "hosts": ["enclave.example.gov"]}}}

    def call(self, p, *args, manifest=True, error=None):
        if manifest:
            p.write("audit/access_manifest.json", self.MAN)
        argv = ["fetch.py", *args]
        resp = mock.MagicMock()
        resp.read.return_value = b'{"ok": 1}'
        resp.headers = {"Content-Type": "application/json"}
        resp.__enter__.return_value = resp
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(fetch, "ROOT", p.root), mock.patch.object(fetch, "AUDIT", p.root / "audit"), \
                mock.patch.object(sys, "argv", argv), \
                mock.patch.object(fetch.urllib.request, "build_opener") as bo, \
                mock.patch.dict(os.environ, {"MY_KEY": "sekrit"}), redirect_stdout(out), redirect_stderr(err):
            uo = bo.return_value.open
            if error:
                uo.side_effect = error
            else:
                uo.return_value = resp
            try:
                fetch.main()
                code = 0
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue(), uo

    def test_budget_stop_and_missing_manifest(self):
        with TempProject() as p:
            p.write("audit/budget.json", {"sprint": "S1", "started": datetime.now(timezone.utc).isoformat(),
                                          "caps": {"agent_launches": 60, "hours": 40, "gb": 1},
                                          "used": {"agent_launches": 0, "bytes": 9 * 10 ** 8}})
            self.assertEqual(self.call(p, "--source", "pub", "--url", "https://api.example.gov/x")[0], 2)
        with TempProject() as p:
            code, _, err, _ = self.call(p, "--source", "pub", "--url", "https://api.example.gov/x", manifest=False)
            self.assertEqual(code, 2)
            self.assertIn("human installs", err)

    def test_failure_logged_to_gaps(self):
        with TempProject() as p:
            e = fetch.urllib.error.URLError("redirect to unlisted host evil.example.com")
            self.assertEqual(self.call(p, "--source", "pub", "--url", "https://api.example.gov/x", error=e)[0], 2)
            log = (p.root / "audit/gaps/fetch-failures.md").read_text(encoding="utf-8")
            self.assertIn("evil.example.com", log)

    def test_redirect_handler_rejects_unlisted_host(self):
        with TempProject() as p:
            self.call(p, "--source", "pub", "--url", "https://api.example.gov/x")
            with mock.patch.object(fetch, "ROOT", p.root), mock.patch.object(fetch, "AUDIT", p.root / "audit"), \
                    mock.patch.object(sys, "argv", ["fetch.py", "--source", "pub", "--url", "https://api.example.gov/x"]), \
                    mock.patch.object(fetch.urllib.request, "build_opener") as bo, redirect_stdout(io.StringIO()), \
                    redirect_stderr(io.StringIO()):
                bo.return_value.open.side_effect = SystemExit(0)
                with self.assertRaises(SystemExit):
                    fetch.main()
                handler_cls = bo.call_args[0][0]
            h = handler_cls()
            req = fetch.urllib.request.Request("https://api.example.gov/x")
            with self.assertRaises(fetch.urllib.error.URLError):
                h.redirect_request(req, None, 302, "Found", {}, "https://evil.example.com/y")
            self.assertIsNotNone(h.redirect_request(req, None, 302, "Found", {}, "https://api.example.gov/z"))

    def test_gates(self):
        with TempProject() as p:
            self.assertEqual(self.call(p, "--source", "nope", "--url", "https://api.example.gov/x")[0], 2)
            self.assertEqual(self.call(p, "--source", "pub", "--url", "https://evil.example.com/x")[0], 2)
            self.assertEqual(self.call(p, "--source", "unconf", "--url", "https://api.example.gov/x")[0], 2)
            self.assertEqual(self.call(p, "--source", "priv", "--url", "https://enclave.example.gov/x")[0], 2)

    def test_probe_of_unconfirmed_public_is_allowed_and_capped(self):
        with TempProject() as p:
            code, out, _, uo = self.call(p, "--source", "unconf", "--url", "https://api.example.gov/x", "--probe")
            self.assertEqual(code, 0)
            uo.return_value.read.assert_called_with(1_000_000)

    def test_success_hashes_logs_and_hides_key(self):
        with TempProject() as p:
            code, out, _, uo = self.call(p, "--source", "pub", "--url", "https://api.example.gov/x?a=1",
                                         "--query-key", "api_key:MY_KEY")
            self.assertEqual(code, 0)
            rec = json.loads(out)
            self.assertEqual(rec["sha256"], sha('{"ok": 1}'))
            self.assertTrue((p.root / rec["path"]).exists())
            self.assertIn("api_key=sekrit", uo.call_args[0][0].full_url)
            ledger = (p.root / "audit/ledger/sources.csv").read_text(encoding="utf-8")
            self.assertIn(rec["sha256"], ledger)
            self.assertNotIn("sekrit", ledger)

    def test_missing_env_var(self):
        with TempProject() as p:
            code = self.call(p, "--source", "pub", "--url", "https://api.example.gov/x", "--header", "X:NOPE_VAR")[0]
            self.assertEqual(code, 2)


class GateTest(unittest.TestCase):
    def test_rules(self):
        self.assertEqual(gate.evaluate(ALL_PASS, "FRAUD INDICATOR"), ("CONFIRMED", "FRAUD INDICATOR"))
        self.assertEqual(gate.evaluate(dict(ALL_PASS, business="FAIL"), "WASTE"), ("REJECTED", None))
        self.assertEqual(gate.evaluate(dict(ALL_PASS, data="UNRESOLVED"), "WASTE"), (gate.OPEN, None))
        self.assertEqual(gate.evaluate(dict(ALL_PASS, statute="UNRESOLVED"), "WASTE"), ("CONFIRMED", "WASTE"))
        self.assertEqual(gate.evaluate(dict(ALL_PASS, statute="UNRESOLVED"), "FRAUD INDICATOR"), (gate.OPEN, None))

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            gate.evaluate({"data": "PASS"}, "WASTE")
        with self.assertRaises(ValueError):
            gate.evaluate(dict(ALL_PASS, data="MAYBE"), "WASTE")
        with self.assertRaises(ValueError):
            gate.evaluate(ALL_PASS, "CRIME")

    def test_cli_exit_codes(self):
        with TempProject() as p:
            f = p.write("v.json", verification("H-A2-0001", category="WASTE"))
            with redirect_stdout(io.StringIO()):
                self.assertEqual(gate.main([str(f), "WASTE"]), 0)
                g = p.write("w.json", verification("H-A2-0001", status="REJECTED"))
                self.assertEqual(gate.main([str(g), "WASTE"]), 3)
                self.assertEqual(gate.main([str(p.root / "missing.json"), "WASTE"]), 2)


class HmacTest(unittest.TestCase):
    KEY = "k" * 32

    def test_token_deterministic_and_validates_schema_pattern(self):
        t = hmac_token.token(" 1234567890 ", self.KEY.encode())
        self.assertEqual(t, hmac_token.token("1234567890", self.KEY.encode()))
        self.assertRegex(t, r"^TOK:[a-f0-9]{32}$")

    def test_key_required(self):
        with mock.patch.dict(os.environ, {hmac_token.ENV: "short"}):
            with self.assertRaises(RuntimeError):
                hmac_token.token("x")
        env = {k: v for k, v in os.environ.items() if k != hmac_token.ENV}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(RuntimeError):
                hmac_token.token("x")

    def test_tokenize_csv_and_crosswalk(self):
        with TempProject() as p, mock.patch.dict(os.environ, {hmac_token.ENV: self.KEY}):
            p.write("in.csv", "npi,amt\n111,5\n222,6\n111,7\n,8\n")
            cw = p.root / "audit/restricted/crosswalk.csv"
            out = p.root / "out.csv"
            self.assertEqual(hmac_token.tokenize_csv(p.root / "in.csv", "npi", out, cw), 4)
            with out.open(encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(rows[0]["npi"], rows[2]["npi"])
            self.assertEqual(rows[3]["npi"], "")
            hmac_token.tokenize_csv(p.root / "in.csv", "npi", out, cw)  # rerun adds no duplicates
            with cw.open(encoding="utf-8") as f:
                self.assertEqual(len(list(csv.DictReader(f))), 2)
            with self.assertRaises(ValueError):
                hmac_token.tokenize_csv(p.root / "in.csv", "npi", out, p.root / "cw.csv")
            with self.assertRaises(ValueError):
                hmac_token.tokenize_csv(p.root / "in.csv", "npi", p.root / "audit/restricted/o.csv", cw)


class StatsTest(unittest.TestCase):
    def test_robust_z(self):
        z = stats.robust_z([1, 2, 4, 8, 16, None, -1])
        self.assertAlmostEqual(z[2], 0.0)
        self.assertIsNone(z[5])
        self.assertIsNone(z[6])
        self.assertEqual(stats.robust_z([5, 5, 5]), [None] * 3)

    def test_bh(self):
        self.assertEqual(stats.bh([0.01, 0.03, 0.02, 0.2], 0.05), [True, True, True, False])
        self.assertEqual(stats.bh([0.01, 0.04, 0.03, 0.2], 0.05), [True, False, False, False])
        self.assertEqual(stats.bh([0.01, None, 0.9], 0.05), [True, False, False])
        self.assertEqual(stats.bh([0.02, 0.03], 0.05), [True, True])

    def test_stratified_ratio_exact_when_y_proportional(self):
        strata = [{"N_h": 10, "X_h": 100.0, "sample": [[2, 10], [4, 20], [6, 30]]},
                  {"N_h": 5, "X_h": 50.0, "sample": [[1, 5], [3, 15]]}]
        r = stats.stratified_ratio(strata)
        self.assertAlmostEqual(r["point"], 30.0)
        self.assertAlmostEqual(r["se"], 0.0)
        with self.assertRaises(ValueError):
            stats.stratified_ratio([{"N_h": 1, "X_h": 1, "sample": [[1, 1]]}])

    def test_sample_reproducible(self):
        with TempProject() as p:
            rows = "id,s\n" + "".join(f"{i},{'a' if i % 2 else 'b'}\n" for i in range(50))
            p.write("f.csv", rows)
            f1 = stats.draw_sample(p.root / "f.csv", "s", 42, p.root / "o1.csv", p.root / "fr1.json", n_per_stratum=5)
            f2 = stats.draw_sample(p.root / "f.csv", "s", 42, p.root / "o2.csv", p.root / "fr2.json", n_per_stratum=5)
            self.assertEqual(f1["sample_sha256"], f2["sample_sha256"])
            self.assertEqual(f1["sample_counts"], {"a": 5, "b": 5})
            with self.assertRaises(ValueError):
                stats.draw_sample(p.root / "f.csv", "s", 1, p.root / "o.csv", p.root / "x.json")


class SuppressTest(unittest.TestCase):
    def test_primary_and_complementary(self):
        out = suppress.suppress({"r1": {"a": 5, "b": 100, "c": 200}, "r2": {"a": 50, "b": 60, "c": 70}})
        self.assertEqual(out["r1"]["a"], "*")
        stars = [(r, c) for r in out for c in out[r] if out[r][c] == "*"]
        for r in out:  # no row or column has exactly one suppressed cell
            self.assertNotEqual(sum(out[r][c] == "*" for c in out[r]), 1)
        for c in out["r1"]:
            self.assertNotEqual(sum(out[r][c] == "*" for r in out), 1)
        self.assertGreaterEqual(len(stars), 4)

    def test_zero_shown_and_negative_rejected(self):
        self.assertEqual(suppress.suppress({"r": {"a": 0, "b": 50}}, False, False), {"r": {"a": 0, "b": 50}})
        with self.assertRaises(ValueError):
            suppress.suppress({"r": {"a": -1}})


class ValidateTest(unittest.TestCase):
    def finding(self, **kw):
        doc = {"id": "F-0001", "source_hypotheses": ["H-A2-0001"], "category": "WASTE", "title": "t",
               "agency_program": "HHS > CMS > X (075-0512)", "lineage": ["075-0512", None, None, None, None],
               "lineage_gaps": "subaward null: DATA GAP",
               "exposure": {"annual_usd": 2e6, "lower_bound_usd": 2e6, "label": "VERIFIED",
                            "method": "sum of duplicate payments query", "ci_90": None, "multi_year_projection": None},
               "evidence": [{"source": "usaspending", "record_ids": ["1"], "sha256": "a" * 64,
                             "retrieved_at": "2026-01-01", "query_file": "detectors/x.sql"}],
               "verification": {"record": "verification/V-H-A2-0001", "confidence": 70},
               "previously_identified": "none", "recommended_action": "x", "referral_target": "HHS-OIG",
               "names_entity": False, "clearance": "n/a", "public_safe": False}
        doc.update(kw)
        return doc

    def test_hypothesis_schema(self):
        with TempProject() as p:
            self.assertEqual(validate.check("audit/hypotheses/H-A2-0001.json", hypothesis(1), p.root), [])
            bad = dict(hypothesis(1), entity_keys=["123-45-6789"])
            self.assertTrue(validate.check("audit/hypotheses/H-A2-0001.json", bad, p.root))

    def test_finding_cross_checks(self):
        with TempProject() as p:
            p.ledger("a" * 64)
            p.write("audit/verification/V-H-A2-0001.json", verification("H-A2-0001", category="WASTE"))
            self.assertEqual(validate.check("audit/findings/F-0001.json", self.finding(), p.root), [])
            errs = validate.check("audit/findings/F-0001.json", self.finding(category="ABUSE"), p.root)
            self.assertTrue(any("final_category" in e for e in errs))
            ev = [dict(self.finding()["evidence"][0], sha256="b" * 64)]
            self.assertTrue(any("sources.csv" in e for e in validate.check("audit/findings/F-0001.json",
                                                                           self.finding(evidence=ev), p.root)))

    def test_rule8_entity_naming_must_be_restricted(self):
        with TempProject() as p:
            p.ledger("a" * 64)
            p.write("audit/verification/V-H-A2-0001.json", verification("H-A2-0001"))
            f = self.finding(category="IMPROPER PAYMENT", names_entity=True, clearance="pending",
                             lineage=["075-0512", "AW1", "ABCDEFGHJKLM", None, None])
            self.assertTrue(any("hard rule 8" in e for e in validate.check("audit/findings/F-0001.json", f, p.root)))
            self.assertEqual(validate.check("audit/restricted/findings/F-0001.json", f, p.root), [])
            f2 = dict(f, public_safe=True)
            self.assertTrue(any("clearance" in e for e in validate.check("audit/restricted/findings/F-0001.json", f2, p.root)))

    def test_names_entity_is_computed_from_lineage(self):
        with TempProject() as p:
            p.ledger("a" * 64)
            p.write("audit/verification/V-H-A2-0001.json", verification("H-A2-0001", category="WASTE"))
            f = self.finding(lineage=["075-0512", "AW1", None, None, None])
            self.assertTrue(any("names_entity must be true" in e for e in validate.check("audit/findings/F-0001.json", f, p.root)))
            f = self.finding(lineage=["075-0512", None, None, None, "TOK:" + "a" * 32])
            self.assertEqual(validate.check("audit/findings/F-0001.json", f, p.root), [])

    def test_clearance_needs_human_approval_file(self):
        with TempProject() as p:
            p.ledger("a" * 64)
            p.write("audit/verification/V-H-A2-0001.json", verification("H-A2-0001"))
            f = self.finding(category="IMPROPER PAYMENT", names_entity=True, clearance="cleared", public_safe=True,
                             lineage=["075-0512", "AW1", None, None, None])
            path = "audit/restricted/findings/F-0001.json"
            self.assertTrue(any("clearances.json" in e for e in validate.check(path, f, p.root)))
            p.write("audit/approvals/clearances.json", {"F-0001": {"referral_sent": "2026-01-02", "oig_clearance": "2026-02-01",
                                                                   "legal_review": "2026-02-03", "comment_offered": "2026-02-04"}})
            self.assertEqual(validate.check(path, f, p.root), [])

    def test_materiality(self):
        with TempProject() as p:
            p.ledger("a" * 64)
            p.write("audit/verification/V-H-A2-0001.json", verification("H-A2-0001", category="WASTE"))
            exp = dict(self.finding()["exposure"], annual_usd=500_000, lower_bound_usd=500_000)
            self.assertTrue(any("materiality" in e for e in validate.check("audit/findings/F-0001.json",
                                                                          self.finding(exposure=exp), p.root)))
            f = self.finding(exposure=exp, program_outlays_usd=10_000_000)  # 5% of outlays
            self.assertEqual(validate.check("audit/findings/F-0001.json", f, p.root), [])

    def test_ledger_row_needs_file_of_recorded_size(self):
        with TempProject() as p:
            p.ledger("a" * 64)
            (p.root / "audit/ledger/raw/f0.bin").write_text("longer", encoding="utf-8")
            p.write("audit/verification/V-H-A2-0001.json", verification("H-A2-0001", category="WASTE"))
            self.assertTrue(validate.check("audit/findings/F-0001.json", self.finding(), p.root))

    def test_estimated_needs_ci(self):
        with TempProject() as p:
            p.ledger("a" * 64)
            p.write("audit/verification/V-H-A2-0001.json", verification("H-A2-0001", category="WASTE"))
            exp = dict(self.finding()["exposure"], label="ESTIMATED")
            self.assertTrue(validate.check("audit/findings/F-0001.json", self.finding(exposure=exp), p.root))

    def test_verification_gate_consistency(self):
        with TempProject() as p:
            v = verification("H-A2-0001", tests=dict(ALL_PASS, business="FAIL"), category="WASTE")
            self.assertTrue(any("gate.py" in e for e in validate.check("audit/verification/V-H-A2-0001.json", v, p.root)))
            v = verification("H-A2-0001", tests=dict(ALL_PASS, data="UNRESOLVED"), status="OPEN – NEEDS DATA")
            p.write("audit/hypotheses/H-A2-0001.json", hypothesis(1))
            errs = validate.check("audit/verification/V-H-A2-0001.json", v, p.root)
            self.assertTrue(any("data_needed" in e for e in errs))
            v["data_needed"] = "claims extract"
            self.assertEqual(validate.check("audit/verification/V-H-A2-0001.json", v, p.root), [])

    def test_task_card(self):
        with TempProject() as p:
            card = {"task_id": "T-0001", "agent": "detect", "goal": "g", "inputs": [], "outputs": [],
                    "budget": {"max_turns": 30}, "stop_when": "done"}
            self.assertEqual(validate.check("audit/tasks/T-0001.json", card, p.root), [])
            self.assertTrue(validate.check("audit/tasks/T-0001.json", dict(card, agent="hacker"), p.root))


if __name__ == "__main__":
    unittest.main()
