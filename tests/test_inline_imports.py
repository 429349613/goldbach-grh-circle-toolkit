#!/usr/bin/env python3
"""Regression tests for ``scripts/inline_imports.py`` (pure text, no Lean needed).

Run from the repository root:
  python -m unittest discover -s tests -p test_inline_imports.py -v
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from inline_imports import flatten, open_scopes  # noqa: E402

MODS = {
    "C/A.lean": "import Mathlib\n\nnoncomputable section\nopen Real\nprivate theorem helper : True := trivial\ntheorem a : True := helper\n",
    "C/B.lean": "import Mathlib\nimport C.A\n\nnamespace B\nprivate theorem helper : True := trivial\ntheorem b : True := helper\nend B\n",
}
MAIN = "import Mathlib\nimport C.B\nimport C.A\n\ntheorem main : True := B.b\n"


class InlineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        for rel, text in MODS.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        self.out = flatten(MAIN, root, ["Mathlib"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_order_header_and_scopes(self):
        out = self.out
        self.assertEqual(out.count("import "), 1)
        self.assertTrue(out.startswith("import Mathlib\n"))
        self.assertLess(out.index("inlined module C.A"), out.index("inlined module C.B"))
        self.assertEqual(out.count("inlined module C.A"), 1)  # imported twice, inlined once
        self.assertEqual(open_scopes(out), 0)
        self.assertTrue(out.rstrip().endswith("theorem main : True := B.b"))

    def test_shared_private_names_are_renamed(self):
        self.assertIn("private theorem helper_m0", self.out)
        self.assertIn("private theorem helper_m1", self.out)
        self.assertIn("theorem b : True := helper_m1", self.out)


if __name__ == "__main__":
    unittest.main()
