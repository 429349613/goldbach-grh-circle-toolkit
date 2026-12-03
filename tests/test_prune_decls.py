#!/usr/bin/env python3
"""Regression tests for the pure-Python part of ``scripts/prune_decls.py``.

The Lean dump is replaced by synthetic records, so no toolchain is needed.
Run from the repository root:
  python -m unittest discover -s tests -p test_prune_decls.py -v
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from prune_decls import cut, owner_map, reachable_blocks  # noqa: E402

SRC = """import Mathlib

namespace T

/-- unused helper -/
theorem junk : True := trivial

def f (n : ℕ) : ℕ := n + 1

set_option maxHeartbeats 400000 in
theorem dead : f 0 = 1 := rfl

section S
theorem only_dead : True := trivial
end S

theorem main : f 0 = 1 := rfl

end T
"""


LINES = SRC.split("\n")


def span(first: str, last: str, lines: list[str] = LINES) -> tuple:
    """1-based line range from the line starting with `first` to the one starting with `last`."""
    a = next(i for i, ln in enumerate(lines) if ln.startswith(first)) + 1
    b = next(i for i, ln in enumerate(lines) if ln.startswith(last)) + 1
    return (a, 0, b, len(lines[b - 1]))


def rec(name, rng, deps=()):
    return {"n": name, "r": list(rng) if rng else None, "h": 0, "ax": [], "d": list(deps)}


RECS = [
    rec("T.junk", span("/-- unused", "theorem junk")),
    rec("T.f", span("def f", "def f")),
    rec("T.f.eq_1", None, ["T.f"]),
    rec("T.dead", span("theorem dead", "theorem dead"), ["T.f"]),
    rec("T.only_dead", span("theorem only_dead", "theorem only_dead")),
    rec("T.main", span("theorem main", "theorem main"), ["T.f", "T.f.eq_1"]),
]


class PruneTest(unittest.TestCase):
    def test_aux_constant_inherits_parent_block(self):
        owner, blocks = owner_map(RECS)
        self.assertEqual(owner["T.f.eq_1"], owner["T.f"])
        self.assertEqual(len(blocks), 5)

    def test_reachability_and_cut(self):
        owner, blocks = owner_map(RECS)
        keep = reachable_blocks(RECS, ["T.main"])
        self.assertEqual(keep, {owner["T.main"], owner["T.f"]})
        out = cut(SRC, [b for b in blocks if b not in keep])
        self.assertIn("def f", out)
        self.assertIn("theorem main", out)
        for gone in ("junk", "unused helper", "theorem dead", "maxHeartbeats", "section S", "only_dead"):
            self.assertNotIn(gone, out)
        self.assertTrue(out.rstrip().endswith("end T"))

    def test_unknown_root_is_an_error(self):
        with self.assertRaises(SystemExit):
            reachable_blocks(RECS, ["T.nope"])

    def test_text_mentions_and_simp_lemmas_are_kept(self):
        src = SRC.replace("theorem main : f 0 = 1 := rfl", "theorem main : f 0 = 1 := by simp [junk]")
        src = src.replace("theorem only_dead", "@[simp] theorem only_dead")
        ln = src.split(chr(10))
        recs = [dict(r) for r in RECS]
        recs[-1]["r"] = list(span("theorem main", "theorem main", ln))
        recs[4]["r"] = list(span("@[simp] theorem only_dead", "@[simp] theorem only_dead", ln))
        owner, _ = owner_map(recs)
        keep = reachable_blocks(recs, ["T.main"], src)
        self.assertIn(owner["T.junk"], keep)  # named in `simp [junk]`, absent from the term
        self.assertIn(owner["T.only_dead"], keep)  # @[simp] block
        self.assertNotIn(owner["T.dead"], keep)


if __name__ == "__main__":
    unittest.main()
