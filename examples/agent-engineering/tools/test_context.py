import unittest

from context import order


class OrderTests(unittest.TestCase):
    def test_diamond(self):
        graph = {"base": [], "a": ["base"], "b": ["base"], "other": []}
        self.assertEqual(order(graph, ["a", "b", "a"]), ["base", "a", "b"])

    def test_missing(self):
        with self.assertRaisesRegex(ValueError, "missing rule: y"):
            order({"x": ["y"]}, ["x"])

    def test_cycle(self):
        with self.assertRaisesRegex(ValueError, "x -> y -> x"):
            order({"x": ["y"], "y": ["x"]}, ["x"])
