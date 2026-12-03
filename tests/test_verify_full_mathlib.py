"""Regression tests for selecting Lean's answer to the verifier's axiom query."""
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from verify_full_mathlib import read_audit_output, stub_axioms


class AxiomReportTest(unittest.TestCase):
    def reports(self, *messages):
        source = Path("_verify_Example.lean")
        output = "\n".join(json.dumps({
            "fileName": filename, "pos": {"line": line, "column": 0},
            "severity": "information", "data": data,
        }) for filename, line, data in messages)
        with redirect_stdout(io.StringIO()):
            return read_audit_output(output, source, 10)

    def test_earlier_axioms_do_not_belong_to_an_axiom_free_target(self):
        self.assertEqual(self.reports(
            ("_verify_Example.lean", 3, "'helper' depends on axioms: [propext]"),
            ("_verify_Example.lean", 10, "'target' does not depend on any axioms"),
        ), [("target", set())])

    def test_target_uses_its_own_multiline_report(self):
        self.assertEqual(self.reports(
            ("_verify_Example.lean", 2, "'helper' depends on axioms: [propext]"),
            ("Other.lean", 10, "'other' does not depend on any axioms"),
            ("_verify_Example.lean", 10, "'A.target' depends on axioms: [propext,\n Classical.choice]"),
        ), [("A.target", {"propext", "Classical.choice"})])

    def test_missing_target_report(self):
        self.assertEqual(self.reports(
            ("_verify_Example.lean", 4, "'helper' does not depend on any axioms"),
        ), [])


class StubAxiomsTest(unittest.TestCase):
    def test_stub_axioms_are_the_names_the_stub_declares(self):
        names = stub_axioms()
        for expected in ("riemannHypothesis", "LFunction_eq_zero_re", "New.grh", "New.zeros_on_line"):
            self.assertIn(expected, names)
        self.assertNotIn("grh", names)  # declared inside `namespace New`
        self.assertNotIn("propext", names)

