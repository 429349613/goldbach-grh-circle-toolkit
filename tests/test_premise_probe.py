#!/usr/bin/env python3
"""Regression tests for scripts/premise_probe.py.

The fixture mimics the upstream layout: cut proofs under
``lean/Conjectures/Cuts/`` carrying ``-- child N zh:`` summaries and
parenthesised premise hypotheses, plus a ``tasks`` snapshot with the prose
summaries the desk publishes for claimable tasks.

Run from the repository root:
  python -m unittest discover -s tests -p test_premise_probe.py -v
"""
from __future__ import annotations

import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "premise_probe.py"
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import premise_probe  # noqa: E402

CUT_A = """import Mathlib

-- child 1 zh: 小范围：对每个不超过 1 的 x1，结论成立。
-- child 2 zh: 大范围：存在阈值，使每个更大的 x1 满足结论。

theorem Conjectures.Cuts.CutAAA
    (h₁ : ∀ (x1 : ℕ), x1 ≤ 1 → x1 = 0 ∨ x1 = 1)
    (h₂ : ∀ (x1 : ℕ), 1 < x1 → ∃ x2 : ℕ, x1 < x2) :
    True := by
  trivial
"""

# Same child-1 summary, different premise: the desk summary alone is ambiguous.
CUT_B = """import Mathlib

-- child 1 zh: 小范围：对每个不超过 1 的 x1，结论成立。

theorem Conjectures.Cuts.CutBBB
    (h₁ : ∀ (x1 : ℕ), x1 ≤ 1 → Nat.Prime x1 ∨ x1 = 1) :
    True := by
  trivial
"""

TASKS = {
    "available": 3,
    "tasks": [
        {
            "id": "L-desk-cut-ambiguous",
            "points": 1900,
            "active_claims": 0,
            "pending_verifications": 0,
            "plain_statement": {"zh": "小范围：对每个不超过 1 的 x1，结论成立。"},
        },
        {
            "id": "L-desk-cut-unique",
            "points": 1910,
            "active_claims": 1,
            "pending_verifications": 0,
            "plain_statement": {"zh": "大范围：存在阈值，使每个更大的 x1 满足结论。"},
        },
        {
            "id": "L-desk-cut-orphan",
            "points": 1920,
            "active_claims": 0,
            "pending_verifications": 0,
            "plain_statement": {"zh": "没有对应切题的描述。"},
        },
    ],
}

STUB = """import sys
path = sys.argv[-1]
with open(path, encoding="utf-8") as source:
    lines = [i for i, line in enumerate(source, 1) if line.startswith("  first |")]
if len(lines) > 1:
    print("%s:%d:1: error: unsolved goals" % (path, lines[0]))
    sys.exit(1)
"""


class PremiseProbeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        cuts = self.repo / "lean" / "Conjectures" / "Cuts"
        cuts.mkdir(parents=True)
        (cuts / "CutAAA.lean").write_text(CUT_A, encoding="utf-8")
        (cuts / "CutBBB.lean").write_text(CUT_B, encoding="utf-8")
        self.tasks = self.repo / "tasks.json"
        self.tasks.write_text(json.dumps(TASKS, ensure_ascii=False), encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def stub_compiler(self, source: str) -> str:
        stub = self.repo / "stub_lean.py"
        stub.write_text(source, encoding="utf-8")
        argv = [sys.executable, str(stub)]
        if sys.platform == "win32":
            return subprocess.list2cmdline(argv)
        return shlex.join(argv)

    def test_extract_hypotheses_stops_at_matching_paren(self) -> None:
        text = (self.repo / "lean" / "Conjectures" / "Cuts" / "CutAAA.lean").read_text(encoding="utf-8")
        hyps = premise_probe.extract_hypotheses(text)
        self.assertEqual(hyps["1"], "∀ (x1 : ℕ), x1 ≤ 1 → x1 = 0 ∨ x1 = 1")
        self.assertEqual(hyps["2"], "∀ (x1 : ℕ), 1 < x1 → ∃ x2 : ℕ, x1 < x2")

    def test_resolve_flags_ambiguity_and_orphans(self) -> None:
        by_summary = premise_probe.parse_cuts(self.repo)
        rows = premise_probe.resolve(premise_probe.load_tasks(self.tasks), by_summary)
        by_id = {row["id"]: row for row in rows}
        self.assertTrue(by_id["L-desk-cut-ambiguous"]["ambiguous"])
        self.assertEqual(len(by_id["L-desk-cut-ambiguous"]["candidates"]), 2)
        self.assertNotIn("statement", by_id["L-desk-cut-ambiguous"])

        unique = by_id["L-desk-cut-unique"]
        self.assertTrue(unique["matched"])
        self.assertFalse(unique["ambiguous"])
        self.assertEqual(unique["statement"], "∀ (x1 : ℕ), 1 < x1 → ∃ x2 : ℕ, x1 < x2")

        self.assertFalse(by_id["L-desk-cut-orphan"]["matched"])

    def test_probe_skips_ambiguous_and_reports_closed(self) -> None:
        by_summary = premise_probe.parse_cuts(self.repo)
        rows = premise_probe.resolve(premise_probe.load_tasks(self.tasks), by_summary)
        results = premise_probe.probe(rows, self.repo, self.stub_compiler(STUB), keep=False)
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]["closed"])
        self.assertEqual(results[0]["statement"], "∀ (x1 : ℕ), 1 < x1 → ∃ x2 : ℕ, x1 < x2")

    def test_probe_attributes_multiline_tactic_error_to_its_statement(self) -> None:
        rows = [{"statement": "(\n  False\n  ∧\n  True\n)"}, {"statement": "True"}]
        results = premise_probe.probe(rows, self.repo, self.stub_compiler(STUB), keep=False)
        self.assertEqual([result["closed"] for result in results], [False, True])

    def test_cli_fails_without_json_on_unattributed_compiler_errors(self) -> None:
        diagnostics = {
            "import failure": 'print(f"{sys.argv[-1]}:1:0: error: missing Mathlib")',
            "other file": 'print("Mathlib.lean:4:1: error: invalid dependency")',
            "launcher failure": 'print("error: toolchain is not installed", file=sys.stderr)',
            "silent failure": "",
        }
        for name, diagnostic in diagnostics.items():
            with self.subTest(name=name):
                compiler = self.stub_compiler(f"import sys\n{diagnostic}\nsys.exit(1)\n")
                result = subprocess.run(
                    [sys.executable, str(SCRIPT), "--repo", str(self.repo),
                     "--tasks", str(self.tasks), "--probe", "--lean-cmd", compiler],
                    capture_output=True, encoding="utf-8",
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("Lean probe failed (exit 1)", result.stderr)
                if name == "import failure":
                    self.assertIn("missing Mathlib", result.stderr)

    def test_missing_cuts_dir_is_reported(self) -> None:
        empty = Path(self.tmp.name) / "empty"
        empty.mkdir()
        with self.assertRaises(SystemExit) as ctx:
            premise_probe.parse_cuts(empty)
        self.assertIn("not found", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
