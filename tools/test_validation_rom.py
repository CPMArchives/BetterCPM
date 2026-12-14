"""Negative controls for the protected returning-suite ledger."""
import unittest

from run_validation_rom import parse


class ReturningRows(unittest.TestCase):
    catalog = {f"{i:04d}": {"classification": kind, "executable": "CPUTEST.COM"}
               for i, kind in enumerate(("REQUIRED", "REQUIRED", "NOT GUARANTEED",
                                         "OUTSIDE SCOPE", "OUTSIDE SCOPE"), 1)}
    sample = """0001  P  R  first
0002  P  R  second
0003  O  N  observation
0004  -  S  excluded
0005  -  S  excluded
Summary: 2 pass, 0 fail, 0 error, 1 observed, 2 not-run
"""

    def test_observations_and_skips_are_distinct(self):
        rows = parse(self.sample, "CPUTEST", self.catalog)
        self.assertEqual([status for status, _ in rows.values()], list("PPO--"))

    def test_invalid_capture(self):
        for old, new in (("0001", "0002"), ("0001", "9999"), ("O  N", "O  R"),
                         ("2 pass", "3 pass"), ("1 observed", "0 observed"),
                         ("2 not-run", "0 not-run"), ("Summary:", "Truncated:"),
                         ("0004  -  S  excluded", "")):
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                parse(self.sample.replace(old, new), "CPUTEST", self.catalog)


if __name__ == "__main__":
    unittest.main()
