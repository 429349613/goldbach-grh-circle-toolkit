#!/usr/bin/env python3
"""Regression tests for the text transforms of ``scripts/minify_lean.py`` (no Lean needed).

Run from the repository root:
  python -m unittest discover -s tests -p test_minify_lean.py -v
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from minify_lean import alias_outside, minify, strip_comments  # noqa: E402

SRC = """import Mathlib

/-! module doc -/
namespace T

/-- helper doc -/
theorem helper_bound (n : ℕ) : Finset.sum (Finset.range n) (fun _ => 0) = 0 := by
  simp -- trailing comment

theorem uses_helper (n : ℕ) : Finset.sum (Finset.range n) (fun _ => 0) = 0 :=
  helper_bound n

/-- frozen -/
theorem main (n : ℕ) : Finset.sum (Finset.range n) (fun _ => 0) = 0 := uses_helper n

end T
"""
LINES = SRC.split("\n")


def span(prefix: str, last: str) -> list[int]:
    a = next(i for i, ln in enumerate(LINES) if ln.startswith(prefix)) + 1
    b = next(i for i, ln in enumerate(LINES) if ln.startswith(last)) + 1
    return [a, 0, b, len(LINES[b - 1])]


RECS = [
    {"n": "T.helper_bound", "r": span("/-- helper", "  simp"), "d": ["Finset.sum", "Finset.range"], "t": []},
    {"n": "T.uses_helper", "r": span("theorem uses_helper", "  helper_bound n"), "d": ["T.helper_bound", "Finset.sum", "Finset.range"], "t": []},
    {"n": "T.main", "r": span("/-- frozen", "theorem main"), "d": ["T.uses_helper", "Finset.sum", "Finset.range"], "t": []},
]


class MinifyTest(unittest.TestCase):
    def test_strip_comments(self):
        out = strip_comments(SRC)
        for gone in ("module doc", "helper doc", "trailing comment", "\n\n"):
            self.assertNotIn(gone, out)

    def test_root_block_is_byte_identical_and_rest_shrinks(self):
        out = minify(SRC, RECS, ["T.main"])
        root = "/-- frozen -/\ntheorem main (n : ℕ) : Finset.sum (Finset.range n) (fun _ => 0) = 0 := uses_helper n"
        self.assertIn(root, out)
        self.assertNotIn("helper_bound", out)  # own name renamed outside the root
        self.assertIn("uses_helper", out)  # named in the root, so kept
        self.assertIn("open Finset renaming", out)
        self.assertLess(len(out), len(SRC))

    def test_parent_projection_of_prop_structure_is_not_renamed(self):
        # `structure S : Prop extends P` makes the theorem `S.toParentProp` with the block's range
        src = ("structure S : Prop extends ParentProp where\n  extra : True\n\n"
               "theorem use (h : S) : ParentProp := h.toParentProp\n\ntheorem main : True := trivial\n")
        blk = [1, 0, 2, 14]
        recs = [
            {"n": "S", "r": blk, "d": [], "t": [], "k": "other"},
            {"n": "S.toParentProp", "r": blk, "d": [], "t": [], "k": "thm"},
            {"n": "S.extra", "r": [2, 2, 2, 7], "d": [], "t": [], "k": "thm"},
            {"n": "use", "r": [4, 0, 4, 51], "d": ["S.toParentProp"], "t": [], "k": "thm"},
            {"n": "main", "r": [6, 0, 6, 30], "d": [], "t": [], "k": "thm"},
        ]
        out = minify(src, recs, ["main"])
        self.assertIn("h.toParentProp", out)

    def test_alias_skips_commands_longer_names_and_keywords(self):
        body = "import Mathlib\nopen scoped Nat.Prime\n" + "example (p : ℕ) (h : Nat.Prime p) : 2 ≤ p := Nat.Prime.two_le h\n" * 3
        recs = [{"n": "X.x", "r": None, "d": ["Nat.Prime", "Nat.Prime.two_le", "Foo.if"], "t": []}]
        out = alias_outside(body, recs)
        self.assertIn("open scoped Nat.Prime\n", out)  # command line untouched
        self.assertNotIn("Nat.Prime.two_le", out.split("renaming", 1)[-1].split("\n", 1)[-1])  # aliased as a whole
        self.assertNotIn("if->", out)  # keyword never becomes an alias source
        self.assertNotIn(".two_le h", out.replace("Nat.Prime.two_le", ""))  # no `alias.two_le`


if __name__ == "__main__":
    unittest.main()
