import importlib.util
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "alphabet_cover.py"
spec = importlib.util.spec_from_file_location("alphabet_cover_cli", SCRIPT)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class AlphabetCover(unittest.TestCase):
    def verify(self, weights, k):
        total, runs = tool.alphabet_cover(weights, k)
        self.assertEqual(sum(weights), total*k)
        self.assertEqual(total, sum(count for _, count in runs))
        self.assertLessEqual(len(runs), len(weights))
        hits = [0]*len(weights)
        for row, count in runs:
            self.assertGreater(count, 0)
            self.assertEqual(len(row), k)
            self.assertEqual(sorted(set(row)), row)
            for i in row:
                self.assertIn(i, range(len(weights)))
                hits[i] += count
        self.assertEqual(hits, list(weights))

    def test_all_small_marginals(self):
        for weights in product(range(5), repeat=4):
            for k in range(1, 6):
                if sum(weights) % k or max(weights) > sum(weights)//k:
                    with self.assertRaises(ValueError):
                        tool.alphabet_cover(weights, k)
                else:
                    self.verify(weights, k)

    def test_large_denominator_with_zeros_and_ties(self):
        m = 10**70
        self.verify([0, m, 3*m, 2*m, 0, 3*m], 3)

    def test_command_line(self):
        def run(*args):
            return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)
        p = run("3", "1", "2")
        self.assertEqual(p.returncode, 0)
        self.assertEqual(json.loads(p.stdout), {"boxes": 3, "size": 2, "runs": [
            {"labels": [0,1], "multiplicity": 1}, {"labels": [0,2], "multiplicity": 2}]})
        for args in [("--size","0","1"), ("2","0"), ("1","2"), ("-1","3")]:
            self.assertEqual(run(*args).returncode, 2)
