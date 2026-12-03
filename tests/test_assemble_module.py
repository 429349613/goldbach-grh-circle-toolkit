#!/usr/bin/env python3
"""Regression tests for scripts/assemble_module.py (Issue #43).

The assembler used to strip only a leading run of blank/import lines, so real
layer files with a UTF-8 BOM or a copyright comment block kept their imports in
the middle of the merged output (invalid Lean). These tests pin the header
scanner, import hoisting and the CLI contract.

Run from the repository root:
  python -m unittest discover -s tests -p test_assemble_module.py -v
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "assemble_module.py"

sys.path.insert(0, str(SCRIPT.parent))
from assemble_module import (  # noqa: E402
    _scan_header,
    assemble,
    module_name_from_path,
    strip_leading_imports,
)


class HeaderScannerTest(unittest.TestCase):
    """Unit tests for the leading header scanner."""

    def test_bom_comments_and_imports_are_consumed(self) -> None:
        text = (
            "\ufeff/-\nCopyright (c) 2026 Example\n-/\n\n"
            "import Mathlib\nimport Foo.Bar\n\n"
            "namespace Demo\ndef x : Nat := 1\nend Demo\n"
        )
        imports, body_start = _scan_header(text)
        self.assertEqual(imports, ["import Mathlib", "import Foo.Bar"])
        self.assertEqual(text.lstrip("\ufeff").splitlines()[body_start], "namespace Demo")

    def test_nested_block_comments_are_consumed(self) -> None:
        text = "/- outer /- inner -/ still outer -/\nimport Mathlib\n\ndef y : Nat := 2\n"
        imports, body_start = _scan_header(text)
        self.assertEqual(imports, ["import Mathlib"])
        self.assertEqual(text.splitlines()[body_start], "def y : Nat := 2")

    def test_strip_leading_imports_drops_header_only(self) -> None:
        text = "/- header -/\nimport Mathlib\n\nlemma z : True := trivial\n"
        self.assertEqual(strip_leading_imports(text), "lemma z : True := trivial")


class AssembleTest(unittest.TestCase):
    """Assembly behaviour for realistic layer headers."""

    def test_layer_imports_are_hoisted_to_the_base_header(self) -> None:
        base = "import Mathlib\n\ndef baseDef : Nat := 1\n"
        layer = (
            "\ufeff/-\nCopyright (c) 2026 Example. All rights reserved.\n-/\n\n"
            "import Mathlib\nimport Foo.Bar\n\ndef layerDef : Nat := 2\n"
        )
        merged = assemble(base, [layer])
        self.assertNotIn("\ufeff", merged)
        self.assertNotIn("Copyright (c) 2026 Example", merged)
        self.assertEqual([line for line in merged.splitlines() if line.startswith("import ")], [
            "import Mathlib",
            "import Foo.Bar",
        ])
        self.assertIn("def baseDef : Nat := 1", merged)
        self.assertIn("def layerDef : Nat := 2", merged)

    def test_imports_from_several_layers_are_deduped_in_first_seen_order(self) -> None:
        base = "import Mathlib\n\ndef b : Nat := 0\n"
        one = "import Mathlib\nimport A\n\ndef one : Nat := 1\n"
        two = "import B\nimport A\n\ndef two : Nat := 2\n"
        merged = assemble(base, [one, two])
        self.assertEqual([line for line in merged.splitlines() if line.startswith("import ")], [
            "import Mathlib",
            "import A",
            "import B",
        ])

    def test_imports_of_inlined_modules_are_not_hoisted(self) -> None:
        """A layer that imports an inlined sibling must not import it again."""
        base_path = REPO_ROOT / "lean" / "GoldbachCircleToolkit" / "FareySobolevKit.lean"
        layer_path = REPO_ROOT / "lean" / "GoldbachCircleToolkit" / "FejerSamplingKit.lean"
        merged = assemble(
            base_path.read_text(encoding="utf-8"),
            [layer_path.read_text(encoding="utf-8")],
            local_modules={
                module_name_from_path(base_path),
                module_name_from_path(layer_path),
            },
        )
        self.assertNotIn("import GoldbachCircleToolkit.FareySobolevKit", merged)
        self.assertEqual(merged.count("import Mathlib"), 1)

    def test_layer_without_a_header_is_kept_verbatim(self) -> None:
        base = "import Mathlib\n\ndef baseDef : Nat := 0\n"
        layer = "def plainDef : Nat := 3\n"
        merged = assemble(base, [layer])
        self.assertIn("def plainDef : Nat := 3", merged)
        self.assertEqual(merged.count("import Mathlib"), 1)

    def test_every_import_precedes_the_base_header_comments(self) -> None:
        """Upstream local_check_proof ends the import header at the first non-import line."""
        base = ("/-\nCopyright (c) 2026 Example\n-/\n\nimport Mathlib\n\n/-! # Base kit\nHelpers. -/\n\n"
                "theorem base_fact : (1 : Nat) = 1 := rfl\n")
        layer = "import Mathlib.Tactic.Ring\n\ntheorem top_fact (a b : Nat) : a + b = b + a := by ring\n"
        lines = assemble(base, [layer]).splitlines()
        self.assertEqual(lines[:2], ["import Mathlib", "import Mathlib.Tactic.Ring"])
        self.assertFalse([ln for ln in lines[2:] if ln.startswith("import")])
        for kept in ("Copyright (c) 2026 Example", "/-! # Base kit", "theorem base_fact : (1 : Nat) = 1 := rfl"):
            self.assertIn(kept, lines)

    def test_inlined_module_is_recognised_from_absolute_and_relative_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "lean" / "work"
            work.mkdir(parents=True)
            (work / "MyBase.lean").write_text("import Mathlib\n\ndef baseDef : Nat := 0\n", encoding="utf-8")
            (work / "MyProof.lean").write_text("import MyBase\n\ndef top : Nat := baseDef\n", encoding="utf-8")
            for cwd, base, layer in ((work, "MyBase.lean", "MyProof.lean"),
                                     (REPO_ROOT, str(work / "MyBase.lean"), str(work / "MyProof.lean"))):
                out = Path(tmp) / "out.lean"
                subprocess.run([sys.executable, str(SCRIPT), "--base", base, "--layers", layer, "--out", str(out)],
                               cwd=cwd, check=True, capture_output=True)
                self.assertNotIn("import MyBase", out.read_text(encoding="utf-8"))

    def test_real_repository_modules_keep_every_import_at_the_top(self) -> None:
        base_path = REPO_ROOT / "lean" / "GoldbachCircleToolkit" / "GreedyHittingSet.lean"
        layer_path = REPO_ROOT / "lean" / "GoldbachCircleToolkit" / "AnalyticTricksKit.lean"
        merged = assemble(
            base_path.read_text(encoding="utf-8"),
            [layer_path.read_text(encoding="utf-8")],
            local_modules={
                module_name_from_path(base_path),
                module_name_from_path(layer_path),
            },
        )
        imports, body_start = _scan_header(merged)
        body_lines = merged.splitlines()[body_start:]
        self.assertGreater(len(imports), 0)
        self.assertFalse(
            [line for line in body_lines if line.strip().startswith("import ")],
            "no import may appear after the first body token",
        )
        self.assertNotIn("\r", merged)
        self.assertNotIn("\ufeff", merged)
        self.assertGreater(len(merged.splitlines()), len(base_path.read_text(encoding="utf-8").splitlines()))


class CliTest(unittest.TestCase):
    """Black-box CLI checks: strict LF output and optional footer."""

    def run_cli(self, *args: str, cwd: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )

    def test_cli_normalizes_crlf_and_appends_footer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Base.lean").write_bytes(b"import Mathlib\r\n\r\ndef baseDef : Nat := 0\r\n")
            (root / "Layer.lean").write_bytes(b"\xef\xbb\xbf/- header -/\r\nimport Mathlib\r\nimport Foo\r\n\r\ndef layerDef : Nat := 1\r\n")
            (root / "Footer.lean").write_text("theorem done : True := trivial\n", encoding="utf-8")
            out = root / "out" / "Final.lean"
            proc = self.run_cli(
                "--base", str(root / "Base.lean"),
                "--layers", str(root / "Layer.lean"),
                "--footer", str(root / "Footer.lean"),
                "--out", str(out),
                cwd=root,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            raw = out.read_bytes()
            self.assertNotIn(b"\r", raw)
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
            text = raw.decode("utf-8")
            self.assertEqual(text.count("import Mathlib"), 1)
            self.assertIn("import Foo", text)
            self.assertTrue(text.rstrip().endswith("theorem done : True := trivial"))

    def test_cli_rejects_an_unpaired_statement_hash_option(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / "Base.lean"
            base.write_text("theorem demo : True := trivial\n", encoding="utf-8")
            out = root / "Final.lean"
            for flag, value in (("--check-stmt-file", str(base)), ("--expected-sha256", "0" * 64)):
                with self.subTest(flag=flag):
                    proc = self.run_cli("--base", str(base), "--out", str(out), flag, value, cwd=root)
                    self.assertEqual(proc.returncode, 2, proc.stderr)
                    self.assertIn("--check-stmt-file and --expected-sha256 must be used together", proc.stderr)
                    self.assertFalse(out.exists())

    def test_cli_verifies_statement_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Base.lean").write_text("import Mathlib\ndef b : Nat := 0\n", encoding="utf-8")
            stmt = root / "stmt.txt"
            stmt.write_bytes(b"theorem target : True := trivial\n")
            digest = hashlib.sha256(stmt.read_bytes()).hexdigest()
            out = root / "Final.lean"
            ok = self.run_cli(
                "--base", str(root / "Base.lean"),
                "--check-stmt-file", str(stmt),
                "--expected-sha256", digest,
                "--out", str(out),
                cwd=root,
            )
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertIn("Statement SHA-256 verified", ok.stdout)
            self.assertIn("reference file only", ok.stdout)
            self.assertIn("checklemma", ok.stdout)
            self.assertNotIn("theorem target", out.read_text(encoding="utf-8"))
            bad = self.run_cli(
                "--base", str(root / "Base.lean"),
                "--check-stmt-file", str(stmt),
                "--expected-sha256", "0" * 64,
                "--out", str(out),
                cwd=root,
            )
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("mismatch", bad.stderr.lower())


if __name__ == "__main__":
    unittest.main()
