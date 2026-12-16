import unittest
import json
import tempfile
from pathlib import Path
from labs import govern as g
from record import export


class Governance(unittest.TestCase):
    def test_scope(self):
        self.assertEqual(g.classify(True, True, True), "fix")
        self.assertEqual(g.classify(False, True, False), "todo")
        self.assertEqual(g.classify(True, False, True), "blocked")

    def test_chain(self):
        old, proposed = g.lookup(g.LOG, "main", "slot")
        self.assertEqual([row["value"] for row in old], [30, 20])
        self.assertEqual([row["value"] for row in proposed], [50])
        with self.assertRaises(ValueError):
            g.build_index([*reversed(old), dict(old[0], id="late")])

    def test_review(self):
        record = dict(type="rule", gap="scope", evidence="D")
        self.assertEqual(g.review([record, record]), [("rule", "scope", ["D"])])
        self.assertFalse(g.review([record], origin="review"))
        self.assertFalse(g.review([record], enabled=False))

    def test_export(self):
        event = json.loads((g.ROOT / "memory/what-if.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder, "trial.jsonl")
            with self.assertRaises(ValueError):
                export(g.LOG, dict(event, value=40), target)
            self.assertFalse(target.exists())
            self.assertEqual(export(g.LOG, event, target), "D5")
            with self.assertRaises(FileExistsError):
                export(g.LOG, event, target)
            rows, pending = g.lookup(target, "main", "slot")
            self.assertEqual([r["id"] for r in rows], ["D5", "D2", "D1"])
            self.assertFalse(pending)
            self.assertEqual(g.lookup(target, "legacy", "slot")[0][0]["id"], "L1")
