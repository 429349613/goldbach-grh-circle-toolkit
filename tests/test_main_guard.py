#!/usr/bin/env python3
"""Black-box regression tests for ``.github/scripts/main_guard.py``.

The guard locates its repository root with ``Path(__file__).resolve().parents[2]``,
so every fixture here recreates the ``<root>/.github/scripts/main_guard.py``
layout and copies the *real* guard into it. Each case then runs the guard as a
subprocess against that throwaway tree and asserts on exit code plus messages.

Guarded tokens are assembled at runtime (``"so" + "rry"``) so this test file
never contains a literal that the repository guard itself would flag.

Run from the repository root:
  python -m unittest discover -s tests -p test_main_guard.py -v
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Mapping

REPO_ROOT = Path(__file__).resolve().parents[1]
GUARD_PATH = REPO_ROOT / ".github" / "scripts" / "main_guard.py"
GUARD_REL = Path(".github") / "scripts" / "main_guard.py"

# Guarded Lean tokens, assembled piecewise so the literal never appears here.
SORRY = "so" + "rry"
ADMIT = "ad" + "mit"
NATIVE_DECIDE = "native_" + "decide"
AXIOM = "ax" + "iom"
UNSAFE = "uns" + "afe"
IMPLEMENTED_BY = "implemented_" + "by"
EXTERN = "ex" + "tern"
NATIVE = "nat" + "ive"
BV_DECIDE = "bv_" + "decide"

# A lowercase 40-hex ref, i.e. the only form the guard accepts as pinned.
PINNED_SHA = "11d5960a326750d5838078e36cf38b85af677262"

# A tree that satisfies every rule the guard implements.
CLEAN_FIXTURE: dict[str, str | bytes] = {
    "README.md": "# fixture repository\n\nNothing to see here.\n",
    "scripts/ok.py": "print('ok')\n",
    "docs/data.json": '{"ok": true}\n',
    "lean/GoldbachCircleToolkit/Clean.lean": (
        "import Mathlib\n"
        "\n"
        "open Nat\n"
        "\n"
        "theorem two_add_two : (2 : Nat) + 2 = 4 := rfl\n"
    ),
    ".github/workflows/ci.yml": (
        "name: ci\n"
        "on: [push]\n"
        "jobs:\n"
        "  build:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - name: Checkout\n"
        f"        uses: actions/checkout@{PINNED_SHA} # v4\n"
        "      - name: Local action\n"
        "        uses: ./.github/actions/local\n"
        "      - run: echo ok\n"
    ),
}


def install_guard(root: Path) -> Path:
    """Place the real guard at ``<root>/.github/scripts/main_guard.py``."""
    dest = root / GUARD_REL
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(GUARD_PATH, dest)
    return dest


def run_guard_at(root: Path) -> subprocess.CompletedProcess[str]:
    """Execute the guard copied into ``root`` with ``root`` as its cwd."""
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, str(root / GUARD_REL)],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=180,
        check=False,
    )


def run_guard(files: Mapping[str, str | bytes]) -> subprocess.CompletedProcess[str]:
    """Run the real guard against a fresh fixture tree containing ``files``."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        install_guard(root)
        for rel, payload in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(payload, bytes):
                path.write_bytes(payload)
            else:
                path.write_text(payload, encoding="utf-8", newline="\n")
        return run_guard_at(root)


class GuardTestCase(unittest.TestCase):
    """Shared assertions for guard subprocess runs."""

    def scan(self, files: Mapping[str, str | bytes]) -> subprocess.CompletedProcess[str]:
        return run_guard(files)

    def assert_guard_passes(self, result: subprocess.CompletedProcess[str]) -> None:
        detail = f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        self.assertEqual(result.returncode, 0, f"expected PASS, got exit {result.returncode}\n{detail}")
        self.assertIn("PASS: all static security and integrity checks succeeded.", result.stdout)
        self.assertIn("main-guard scanned", result.stdout)

    def assert_guard_fails(
        self,
        result: subprocess.CompletedProcess[str],
        *needles: str,
        issues: int | None = None,
    ) -> None:
        detail = f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        self.assertEqual(result.returncode, 1, f"expected exit 1, got {result.returncode}\n{detail}")
        self.assertIn("FAILED with", result.stderr, detail)
        self.assertIn("main-guard scanned", result.stdout, detail)
        if issues is not None:
            self.assertIn(f"FAILED with {issues} issue(s):", result.stderr, detail)
        for needle in needles:
            self.assertIn(needle, result.stderr, detail)


class FixtureLayoutTest(GuardTestCase):
    def test_real_guard_is_copied_into_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard = install_guard(root)
            self.assertTrue(guard.is_file())
            self.assertEqual(guard.read_bytes(), GUARD_PATH.read_bytes())

    def test_reported_paths_are_relative_to_fixture_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = root / "docs" / "bad.json"
            bad.parent.mkdir(parents=True)
            bad.write_text('{"missing": }\n', encoding="utf-8", newline="\n")
            install_guard(root)
            result = run_guard_at(root)
            self.assert_guard_fails(result, "[INVALID JSON] docs/bad.json", issues=1)
            self.assertNotIn(str(root), result.stdout + result.stderr)


class CleanTreeTest(GuardTestCase):
    def test_clean_fixture_passes(self) -> None:
        self.assert_guard_passes(self.scan(CLEAN_FIXTURE))


class LeanSoundnessTest(GuardTestCase):
    def test_sorry_in_verified_package_fails(self) -> None:
        rel = "lean/GoldbachCircleToolkit/Bad.lean"
        result = self.scan({rel: f"theorem bad : True := by\n  {SORRY}\n"})
        self.assert_guard_fails(
            result,
            "[LEAN SOUNDNESS]",
            rel,
            "contains forbidden token",
            f"'{SORRY}'",
            issues=1,
        )

    def test_every_forbidden_token_is_reported(self) -> None:
        cases = [
            (SORRY, f"theorem t : True := by\n  {SORRY}\n"),
            (ADMIT, f"theorem t : True := by\n  {ADMIT}\n"),
            (NATIVE_DECIDE, f"theorem t : True := {NATIVE_DECIDE}\n"),
            (AXIOM, f"{AXIOM} bogus : False\n"),
            (UNSAFE, f"{UNSAFE} def f : Nat := 0\n"),
            (EXTERN, f"{EXTERN} def g : Nat\n"),
            (IMPLEMENTED_BY, f"@[{IMPLEMENTED_BY} foo] theorem t : True := trivial\n"),
            (NATIVE, f"theorem t : 10 + 10 = 20 := by decide +{NATIVE}\n"),
            (BV_DECIDE, f"theorem t : True := by {BV_DECIDE}\n"),
        ]
        for token, source in cases:
            rel = "lean/GoldbachCircleToolkit/Tok.lean"
            with self.subTest(token=token):
                result = self.scan({rel: source})
                self.assert_guard_fails(
                    result,
                    "[LEAN SOUNDNESS]",
                    rel,
                    "contains forbidden token",
                    token,
                    issues=1,
                )

    def test_tokens_in_comments_and_strings_are_ignored(self) -> None:
        rel = "lean/GoldbachCircleToolkit/Comments.lean"
        source = (
            "import Mathlib\n"
            "\n"
            f"-- {SORRY} only in a line comment\n"
            "/-\n"
            f"block comment mentioning {SORRY} and {ADMIT}\n"
            "-/\n"
            f'def msg : String := "{SORRY} inside a string literal"\n'
            "theorem fine : True := trivial\n"
        )
        self.assert_guard_passes(self.scan({rel: source}))

    def test_verified_lean_paths_are_scanned(self) -> None:
        for rel in (
            "lean/GoldbachCircleToolkit/Nested/Deep.lean",
            "lean/TwistedPrimeSumGRH/Alt.lean",
            "lean/Examples.lean",
        ):
            with self.subTest(rel=rel):
                result = self.scan({rel: f"theorem t : True := by\n  {SORRY}\n"})
                self.assert_guard_fails(result, "[LEAN SOUNDNESS]", rel, issues=1)

    def test_unverified_lean_paths_are_not_scanned(self) -> None:
        for rel in ("lean/Other/Module.lean", "docs/notes.lean", "examples/demo.lean"):
            with self.subTest(rel=rel):
                result = self.scan({rel: f"theorem t : True := by\n  {SORRY}\n"})
                self.assert_guard_passes(result)


class LineEndingTest(GuardTestCase):
    def test_crlf_in_guarded_extensions_fails(self) -> None:
        bodies = {
            "lean/GoldbachCircleToolkit/Crlf.lean": "theorem t : True := trivial\r\n",
            "scripts/crlf.py": "print('x')\r\n",
            "scripts/crlf.sh": "#!/bin/sh\r\necho x\r\n",
            ".github/workflows/crlf.yml": "name: crlf\r\non: [push]\r\n",
        }
        for rel, body in bodies.items():
            with self.subTest(rel=rel):
                result = self.scan({rel: body.encode("utf-8")})
                self.assert_guard_fails(result, "[CRLF LINE ENDINGS]", rel, issues=1)

    def test_crlf_outside_guarded_extensions_passes(self) -> None:
        files = {
            "README.md": "line one\r\nline two\r\n",
            "docs/data.json": '{"ok": true}\r\n',
        }
        self.assert_guard_passes(self.scan(files))


class ForbiddenPathTest(GuardTestCase):
    def test_forbidden_extensions_fail(self) -> None:
        for rel in (
            "lean/build/Cache.olean",
            "lean/build/Cache.ilean",
            "bin/tool.exe",
            "lib/native.so",
            "keys/signing.pem",
        ):
            with self.subTest(rel=rel):
                result = self.scan({rel: b""})
                self.assert_guard_fails(result, "[FORBIDDEN EXT]", rel, issues=1)

    def test_forbidden_filenames_fail(self) -> None:
        files = {
            ".env": "PLACEHOLDER=1\n",
            "secrets/credentials.json": '{"placeholder": true}\n',
            "ssh/id_rsa": "placeholder body\n",
        }
        for rel, payload in files.items():
            with self.subTest(rel=rel):
                result = self.scan({rel: payload})
                self.assert_guard_fails(result, "[FORBIDDEN FILE]", rel, issues=1)

    def test_oversized_file_fails(self) -> None:
        payload = b"a" * (10 * 1024 * 1024 + 1)
        result = self.scan({"docs/huge.txt": payload})
        self.assert_guard_fails(
            result,
            "[OVERSIZED FILE]",
            "docs/huge.txt",
            "10,485,761 bytes > 10,485,760",
            issues=1,
        )


class SecretScanTest(GuardTestCase):
    def test_private_key_header_is_detected(self) -> None:
        rel = "docs/leak.pem.txt"
        header = "-----BEGIN " + "RSA " + "PRIVATE " + "KEY-----"
        result = self.scan({rel: f"{header}\nplaceholder body\n{header}\n"})
        self.assert_guard_fails(
            result,
            f"[POTENTIAL SECRET: Private Key Header] {rel}",
            issues=1,
        )

    def test_token_patterns_detect_credentials(self) -> None:
        """Every configured token pattern must be detected.

        Regression test for the backspace bug: the trailing ``\b`` was
        written inside a non-raw fragment, so it compiled to ``\x08`` and
        the pattern could never match. ``main_guard.py`` now keeps every
        segment raw, so these patterns work again.
        """
        cases = {
            "GitHub Classic PAT": "gh" + "p_" + "A" * 24,
            "GitHub Fine-Grained PAT": "github_" + "pat_" + "A" * 24,
            "GitHub OAuth Token": "gh" + "o_" + "A" * 24,
            "GitHub App Token": "gh" + "s_" + "A" * 24,
            "OpenAI/API Secret Key": "sk" + "-" + "A" * 24,
        }
        files = {
            f"docs/token-{index}.md": f"value = {value}\n"
            for index, value in enumerate(cases.values())
        }
        result = self.scan(files)
        self.assert_guard_fails(result, f"FAILED with {len(cases)} issue(s):")
        for index, label in enumerate(cases):
            self.assertIn(f"[POTENTIAL SECRET: {label}] docs/token-{index}.md", result.stderr)

    def test_short_secret_lookalikes_are_ignored(self) -> None:
        files = {
            "docs/notes.md": "prefixes only: ghp_short gho_short sk-short github_pat_short\n",
            "scripts/prefixes.py": "TOKEN_PREFIX = 'ghp_' + 'placeholder'\n",
        }
        self.assert_guard_passes(self.scan(files))


class WorkflowPinningTest(GuardTestCase):
    def test_unpinned_action_refs_fail(self) -> None:
        for ref in (
            "actions/checkout@v4",
            "actions/checkout@main",
            "actions/checkout@11d5960",
            "actions/checkout@11D5960A326750D5838078E36CF38B85AF677262",
        ):
            rel = ".github/workflows/ci.yml"
            text = f"jobs:\n  build:\n    steps:\n      - uses: {ref}\n"
            with self.subTest(ref=ref):
                result = self.scan({rel: text})
                self.assert_guard_fails(
                    result,
                    "[WORKFLOW PINNING]",
                    rel,
                    f"`{ref}`",
                    "must be pinned to a full 40-char commit SHA",
                    issues=1,
                )

    def test_action_without_at_fails(self) -> None:
        """A `uses:` line with no ref at all used to bypass the pinning rule."""
        for target in (
            "actions/checkout",
            "actions/setup-python",
            "owner/repo/.github/workflows/ci.yml",
        ):
            rel = ".github/workflows/ci.yml"
            text = f"jobs:\n  build:\n    steps:\n      - uses: {target}\n"
            with self.subTest(target=target):
                result = self.scan({rel: text})
                self.assert_guard_fails(
                    result,
                    "[WORKFLOW PINNING]",
                    rel,
                    f"`{target}`",
                    "missing a SHA pin",
                    issues=1,
                )

    def test_local_action_without_at_passes(self) -> None:
        text = (
            "jobs:\n"
            "  build:\n"
            "    steps:\n"
            "      - uses: ./local/action\n"
        )
        self.assert_guard_passes(self.scan({".github/workflows/ci.yml": text}))

    def test_pinned_and_local_actions_pass(self) -> None:
        text = (
            "jobs:\n"
            "  build:\n"
            "    steps:\n"
            f"      - uses: actions/checkout@{PINNED_SHA}\n"
            "      - uses: ./.github/actions/local\n"
        )
        self.assert_guard_passes(self.scan({".github/workflows/ci.yml": text}))

    def test_pull_request_target_trigger_fails(self) -> None:
        trigger = "pull_request_" + "target"
        text = f"on:\n  {trigger}:\n    branches: [main]\n"
        result = self.scan({".github/workflows/ci.yml": text})
        self.assert_guard_fails(
            result,
            "[WORKFLOW SECURITY]",
            ".github/workflows/ci.yml",
            trigger,
            issues=1,
        )


class SyntaxChecksTest(GuardTestCase):
    def test_python_syntax_error_fails(self) -> None:
        result = self.scan({"scripts/broken.py": "def broken(:\n    pass\n"})
        self.assert_guard_fails(result, "[PYTHON SYNTAX]", "scripts/broken.py", issues=1)

    def test_invalid_json_fails(self) -> None:
        result = self.scan({"docs/bad.json": '{"missing": }\n'})
        self.assert_guard_fails(result, "[INVALID JSON]", "docs/bad.json", issues=1)


class ScanScopeTest(GuardTestCase):
    def test_git_directory_is_skipped(self) -> None:
        files = {"README.md": "# ok\n", ".git/objects/pack/blob.olean": b""}
        result = self.scan(files)
        self.assert_guard_passes(result)
        # the copied guard plus README.md; the .git/ blob is never counted
        self.assertIn("main-guard scanned 2 files", result.stdout)

    def test_binary_blob_skips_text_checks(self) -> None:
        payload = b"\x00\x01" + ("gh" + "p_" + "A" * 24).encode("utf-8")
        self.assert_guard_passes(self.scan({"assets/blob.bin": payload}))


if __name__ == "__main__":
    unittest.main()
