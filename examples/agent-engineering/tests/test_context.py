import unittest
from contextlib import redirect_stdout
from io import StringIO
from labs import context, observe


class Context(unittest.TestCase):
    def test_lookup(self):
        self.assertEqual(context.bind("legacy", "legacy")["value"], 20)
        self.assertEqual(context.bind("main", "main")["value"], 30)
        with self.assertRaises(ValueError):
            context.bind("unknown", "unknown")

    def test_dispatch(self):
        log = []
        with self.assertRaises(ValueError):
            context.dispatch("legacy", "main", {"read"}, ["read"], log)
        self.assertFalse(log)
        with redirect_stdout(StringIO()):
            context.dispatch("main", "main", {"read"}, ["edit", "read"], log)
        self.assertEqual(log, [("main", "read")])

    def test_preview(self):
        self.assertEqual(observe.observe("upgrade"), {"stock": 25, "preview": 25})
        self.assertEqual(observe.observe("stale"), {"stock": 25, "preview": 20})
