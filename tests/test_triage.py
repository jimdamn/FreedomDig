import json
import unittest

from helpers import TempProject, hypothesis, verification
import triage


def put(p, h):
    p.write(f"audit/hypotheses/{h['id']}.json", h)


class GroupTest(unittest.TestCase):
    def hyps(self, *hs):
        return {h["id"]: h for h in hs}

    def test_shared_transaction_merges_transitively(self):
        a = hypothesis(1, 100, txns=["t1"])
        b = hypothesis(2, 300, txns=["t1", "t2"], awards=["X"])
        c = hypothesis(3, 200, txns=["t2"], awards=["Y"])
        d = hypothesis(4, 50, txns=["t9"], awards=["Z"])
        g = triage.group(self.hyps(a, b, c, d))
        self.assertEqual(g, {"H-A2-0002": ["H-A2-0001", "H-A2-0002", "H-A2-0003"], "H-A2-0004": ["H-A2-0004"]})

    def test_tie_goes_to_lowest_id(self):
        g = triage.group(self.hyps(hypothesis(7, 100, txns=["t"]), hypothesis(3, 100, txns=["t"])))
        self.assertEqual(list(g), ["H-A2-0003"])

    def test_key_fallback_only_without_transactions(self):
        a = hypothesis(1, 10)  # no txns, same key as b
        b = hypothesis(2, 20)
        c = hypothesis(3, 30, txns=["t1"], awards=["Q"])
        d = hypothesis(4, 40, txns=["t2"], awards=["Q"])  # same key as c, both have txns: kept apart
        g = triage.group(self.hyps(a, b, c, d))
        self.assertEqual(sorted(g), ["H-A2-0002", "H-A2-0003", "H-A2-0004"])
        self.assertEqual(g["H-A2-0002"], ["H-A2-0001", "H-A2-0002"])

    def test_key_includes_tas_and_needs_entity_or_award(self):
        a = hypothesis(1, 10, tas=["075-0512"])
        b = hypothesis(2, 20, tas=["097-0100"])
        self.assertEqual(len(triage.group(self.hyps(a, b))), 2)
        c = hypothesis(3, 10, entity=[], awards=[])
        d = hypothesis(4, 20, entity=[], awards=[])
        self.assertEqual(len(triage.group(self.hyps(c, d))), 2)

    def test_bare_hypothesis_never_bridges_transaction_groups(self):
        a = hypothesis(1, 10, txns=["t1"])
        b = hypothesis(2, 20, txns=["t2"])
        c = hypothesis(3, 30)  # same key as both, no txns
        g = triage.group(self.hyps(a, b, c))
        self.assertEqual(len(g), 3)
        g = triage.group(self.hyps(a, c))  # only one txn group with that key: attach
        self.assertEqual(len(g), 1)

    def test_key_is_order_insensitive(self):
        a = hypothesis(1, 10, entity=["UEI:AAAAAAAAAAAA", "UEI:BBBBBBBBBBBB"])
        b = hypothesis(2, 20, entity=["UEI:BBBBBBBBBBBB", "UEI:AAAAAAAAAAAA"])
        self.assertEqual(len(triage.group(self.hyps(a, b))), 1)


class RunTest(unittest.TestCase):
    def test_top_n_batches_strip_and_defer(self):
        with TempProject() as p:
            for i in range(1, 46):
                put(p, hypothesis(i, dollars=i * 1000, txns=[f"t{i}"], awards=[f"A{i}"]))
            out = triage.run(p.root)
            self.assertEqual((out["sent"], out["deferred"], len(out["batches"])), (40, 5, 4))
            b1 = sorted((p.root / out["batches"][0]).glob("H-*.json"))
            self.assertEqual(len(b1), 10)
            doc = json.loads(b1[0].read_text(encoding="utf-8"))
            for k in triage.STRIP:
                self.assertNotIn(k, doc)
            self.assertIn("claim", doc)
            status = json.loads((p.root / "audit/triage/status.json").read_text(encoding="utf-8"))
            self.assertEqual(status["H-A2-0001"]["status"], triage.DEFERRED)
            self.assertEqual(status["H-A2-0045"]["status"], triage.SENT)
            md = (p.root / "audit/hypotheses.md").read_text(encoding="utf-8")
            self.assertIn("DEFERRED – BELOW TRIAGE", md)

    def test_ev_uses_rate_and_precision_override(self):
        with TempProject() as p:
            put(p, hypothesis(1, 1000, txns=["a"], rate=0.9, detector="d1"))
            put(p, hypothesis(2, 5000, txns=["b"], awards=["B"], rate=0.1, detector="d2"))
            out = triage.run(p.root, top=1)
            self.assertIn("H-A2-0001.json", [f.name for f in (p.root / out["batches"][0]).iterdir()])
            p.write("audit/detectors/precision.json", {"d2": 0.5})
            (p.root / "audit/triage/status.json").unlink()
            out = triage.run(p.root, top=1)
            self.assertIn("H-A2-0002.json", [f.name for f in (p.root / out["batches"][0]).iterdir()])

    def test_rerun_is_idempotent(self):
        with TempProject() as p:
            for i in range(1, 6):
                put(p, hypothesis(i, i * 10, txns=[f"t{i}"], awards=[f"A{i}"]))
            a = triage.run(p.root, top=2, batch=1)
            a.pop("repeat")
            snap = {f.relative_to(p.root).as_posix(): f.read_bytes()
                    for f in (p.root / "audit").rglob("*") if f.is_file()}
            b = triage.run(p.root, top=2, batch=1)
            self.assertTrue(b.pop("repeat"))
            snap2 = {f.relative_to(p.root).as_posix(): f.read_bytes()
                     for f in (p.root / "audit").rglob("*") if f.is_file()}
            self.assertEqual(a, b)
            self.assertEqual(snap, snap2)

    def test_new_run_skips_already_sent_and_reconsiders_deferred(self):
        with TempProject() as p:
            for i in range(1, 4):
                put(p, hypothesis(i, i * 10, txns=[f"t{i}"], awards=[f"A{i}"]))
            first = triage.run(p.root, top=1)
            put(p, hypothesis(9, 1, txns=["t9"], awards=["A9"]))
            second = triage.run(p.root, top=1)
            self.assertNotEqual(first["run_id"], second["run_id"])
            sent = [f.name for f in (p.root / second["batches"][0]).iterdir()]
            self.assertEqual(sent, ["H-A2-0002.json"])  # 0003 already sent; 0002 was deferred

    def test_group_with_member_already_sent_is_not_resent(self):
        with TempProject() as p:
            put(p, hypothesis(1, 100, txns=["t1"]))
            triage.run(p.root)
            put(p, hypothesis(2, 999, txns=["t1"], awards=["Z"]))  # joins 0001's group, higher dollars
            out = triage.run(p.root)
            self.assertEqual(out["sent"], 0)
            status = json.loads((p.root / "audit/triage/status.json").read_text(encoding="utf-8"))
            self.assertEqual(status["H-A2-0001"]["status"], triage.SENT)
            self.assertEqual(status["H-A2-0002"], {"status": triage.DUPLICATE, "survivor": "H-A2-0001",
                                                   "run_id": out["run_id"]})

    def test_final_status_survives_precision_change(self):
        with TempProject() as p:
            put(p, hypothesis(1, 100, txns=["t1"], detector="d1"))
            put(p, hypothesis(2, 50, txns=["t2"], awards=["B"], detector="d2"))
            first = triage.run(p.root, top=1)
            p.write("audit/verification/V-H-A2-0002.json", verification("H-A2-0002"))
            status = json.loads((p.root / "audit/triage/status.json").read_text(encoding="utf-8"))
            status["H-A2-0002"] = {"status": "CONFIRMED", "run_id": first["run_id"]}
            p.write("audit/triage/status.json", status)
            p.write("audit/detectors/precision.json", {"d1": 0.0})
            second = triage.run(p.root, top=1)
            self.assertNotEqual(first["run_id"], second["run_id"])
            self.assertTrue((p.root / first["batches"][0]).exists())
            status = json.loads((p.root / "audit/triage/status.json").read_text(encoding="utf-8"))
            self.assertEqual(status["H-A2-0002"]["status"], "CONFIRMED")
            self.assertEqual(status["H-A2-0001"]["status"], triage.SENT)

    def test_invalid_files_listed_not_triaged(self):
        with TempProject() as p:
            bad = hypothesis(1)
            del bad["claim"]
            put(p, bad)
            p.write("audit/hypotheses/H-A2-0002.json", "{not json")
            put(p, hypothesis(3, txns=["x"]))
            out = triage.run(p.root)
            self.assertEqual((out["valid"], out["invalid"], out["sent"]), (1, 2, 1))
            self.assertIn("INVALID", (p.root / "audit/hypotheses.md").read_text(encoding="utf-8"))

    def test_update_copies_status(self):
        with TempProject() as p:
            put(p, hypothesis(1, txns=["t"]))
            triage.run(p.root)
            p.write("audit/verification/V-H-A2-0001.json",
                    verification("H-A2-0001", status="REJECTED",
                                 tests={"data": "FAIL", "statute": "PASS", "business": "PASS",
                                        "prior_work": "PASS", "math": "PASS"}))
            self.assertEqual(triage.update(p.root, p.root / "audit/verification"), {"updated": 1})
            status = json.loads((p.root / "audit/triage/status.json").read_text(encoding="utf-8"))
            self.assertEqual(status["H-A2-0001"]["status"], "REJECTED")
            self.assertIn("REJECTED", (p.root / "audit/hypotheses.md").read_text(encoding="utf-8"))

    def test_cli_bad_args(self):
        self.assertEqual(triage.main(["--top", "-1"]), 2)


if __name__ == "__main__":
    unittest.main()
