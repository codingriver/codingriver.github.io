import unittest
from labs.shop import connect, sell, receipt, snapshot


class Shop(unittest.TestCase):
    def setUp(self):
        self.db = connect()
        self.addCleanup(self.db.close)

    def test_credit_mutant(self):
        sell(self.db, "T7", fault="skip-credit")
        self.assertEqual(receipt(self.db, "T7"), (3, 4, 12))
        self.assertNotEqual(snapshot(self.db), (7, 112, 1))

    def test_lost(self):
        with self.assertRaises(TimeoutError):
            sell(self.db, "T7", fault="lost")
        self.assertEqual(receipt(self.db, "T7"), (3, 4, 12))
        self.assertEqual(sell(self.db, "T7"), (3, 4, 12))
        self.assertEqual(snapshot(self.db), (7, 112, 1))
        with self.assertRaises(ValueError):
            sell(self.db, "T7", qty=4)
        self.assertEqual(snapshot(self.db), (7, 112, 1))

    def test_before(self):
        with self.assertRaises(TimeoutError):
            sell(self.db, "T7", fault="before")
        self.assertIsNone(receipt(self.db, "T7"))
        sell(self.db, "T7")
        self.assertEqual(snapshot(self.db), (7, 112, 1))

    def test_rollback(self):
        with self.assertRaises(RuntimeError):
            sell(self.db, "T7", fault="abort")
        for qty in (0, -1, 11):
            with self.assertRaises(ValueError):
                sell(self.db, "T7", qty)
        self.assertEqual(snapshot(self.db), (10, 100, 0))

    def test_two_distinct_sales(self):
        for key in ("T7", "T8"):
            sell(self.db, key)
        self.assertEqual(snapshot(self.db), (4, 124, 2))
