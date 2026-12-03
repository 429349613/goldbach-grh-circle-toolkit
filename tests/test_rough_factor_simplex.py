from fractions import Fraction as F
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "rough_factor_simplex.py"


class SimplexCertificates(unittest.TestCase):
    def cli(self, *args, code=0):
        p = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)
        self.assertEqual(p.returncode, code, p.stderr)
        if code == 0:
            return {key: F(value) for key, value in json.loads(p.stdout).items()}

    def test_triple_enclosure(self):
        b = self.cli("triple", "1/5")
        self.assertGreater(b["lower"], F("0.40609163349502"))
        self.assertLess(b["upper"], F("0.40609163349503"))
        self.assertEqual(b["upper"]-b["lower"], F(1, 2**52))

    def test_triple_adjacent_bands(self):
        all_bands = self.cli("triple", "1/6")
        left = self.cli("triple", "1/6", "--hi", "1/4")
        right = self.cli("triple", "1/4")
        for key in all_bands:
            self.assertEqual(left[key]+right[key], all_bands[key])
        self.assertEqual(self.cli("triple", "1/4", "--hi", "1/4"), {"upper": 0, "lower": 0})
        initial = self.cli("triple", "1/5", "--terms", 0)
        self.assertEqual(initial["lower"], 0)
        self.assertGreaterEqual(initial["upper"], self.cli("triple", "1/5")["upper"])

    def test_two_factor_antiderivative(self):
        for lo, hi in [(F(0), F(1)), (F(1, 6), F(2, 3)), (F(1, 4), F(1, 2))]:
            width = 1-2*max(lo, 1-hi)
            got = self.cli("moments", 2, lo, hi, 1, 2, 3, 5)
            for j in (1, 2, 3, 5):
                self.assertEqual(got[str(j)], width-width**(j+1)/(j+1))

    def test_six_factor_capped_box(self):
        values = self.cli("moments", 6, "1/20", "1/3", 1, 3, 5)
        scale = F(6**6, math.factorial(6))
        self.assertEqual([values[str(j)]*scale for j in (1,3,5)],
                         [F(100056137,4320000000), F(-147359959163,36288000000000),
                          F(3125845864792597,489888000000000000)])

    def test_invalid_cutoffs_and_empty_slices(self):
        self.cli("triple", "0", code=2)
        self.cli("triple", "1/5", "--terms", -1, code=2)
        self.cli("triple", "1/5", "--hi", "1/6", code=2)
        self.cli("moments", 2, "1/4", 1, 0, code=2)
        self.assertEqual(self.cli("moments", 3, "1/3", 1, 3), {"3": 0})
        self.assertEqual(self.cli("moments", 3, 0, "1/4", 3), {"3": 0})
