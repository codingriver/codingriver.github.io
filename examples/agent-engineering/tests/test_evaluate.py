import unittest
from contextlib import redirect_stdout
from io import StringIO
from labs.evaluate import score


class Rating(unittest.TestCase):
    def test_pair(self):
        with redirect_stdout(StringIO()):
            a = score("baseline")
            b = score("expanded")
            c = score("focused")
        self.assertEqual([list(r.values()).count("pass") for r in (a,b,c)], [11,13,14])
        self.assertEqual(b["C1"], "fail")
        self.assertEqual(c["K1"], "unknown")
