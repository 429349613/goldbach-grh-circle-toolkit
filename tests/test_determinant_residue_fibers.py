import itertools
import json
from math import gcd
from pathlib import Path
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "determinant_residue_fibers.py"


def brute(s, h):
    for u, v, c, d in itertools.product(range(s), repeat=4):
        if (u*d-v*c+h) % s:
            continue
        if gcd(gcd(u, v), s) == gcd(gcd(u, h), s) == gcd(gcd(v, h), s) == 1:
            yield (u, v, c, d)


class DeterminantFibers(unittest.TestCase):
    def cli(self, *args, code=0):
        p = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], text=True, capture_output=True)
        self.assertEqual(p.returncode, code, p.stderr)
        return json.loads(p.stdout) if code == 0 else p.stderr

    def test_exact_totals_by_enumeration(self):
        for s, h in [(1, 0), (3, 1), (3, 3), (6, 6), (8, 2), (9, -3), (12, 4)]:
            with self.subTest(s=s, h=h):
                self.assertEqual(self.cli(s,h)["admissible_classes"], sum(1 for _ in brute(s,h)))

    def test_lifts_with_old_and_new_prime_factors(self):
        for s, target, h, cell in [(3, 9, 3, (1,1,0,0)), (2, 12, 3, (1,0,0,1)),
                                    (1, 6, 0, (0,0,0,0)), (3, 3, 1, (1,0,0,-1))]:
            with self.subTest(s=s, target=target):
                expected = sum(all((a-b) % s == 0 for a,b in zip(lift,cell)) for lift in brute(target,h))
                result = self.cli(s,h,"--cell",*cell,"--lift-to",target)
                self.assertEqual(result["admissible_lifts"], expected)
                self.assertTrue(result["cell_admissible"])

    def test_incompatible_row_and_wrong_determinant(self):
        for h, cell in [(3,(0,1,0,1)), (1,(1,1,0,1))]:
            result = self.cli(3,h,"--cell",*cell,"--lift-to",9)
            self.assertEqual(result["share_among_admissible_classes"], "0")
            self.assertEqual(result["admissible_lifts"], 0)

    def test_conditional_share_and_invalid_inputs(self):
        self.assertEqual(self.cli(3,3,"--cell",1,1,0,0)["share_among_admissible_classes"], "1/12")
        self.cli(0,1,code=2)
        self.cli(3,3,"--lift-to",9,code=2)
        self.cli(3,3,"--cell",1,1,0,0,"--lift-to",8,code=2)
