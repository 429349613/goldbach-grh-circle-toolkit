"""Tests for lemma_index.py on a small fixture checkout (standard library only)."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import lemma_index as L  # noqa: E402

FILES = {
    "lean/lakefile.toml": '[[lean_lib]]\nname = "GRH"\nsrcDir = "grh/src"\nroots = ["Main"]\n',
    "lean/grh/src/Main.lean": "import New.Core\n\ntheorem riemannHypothesis : RiemannHypothesis := New.rh\n",
    "lean/grh/src/New/Core.lean": "namespace New\n\ntheorem rh : RiemannHypothesis := by\n  sorry\n\nend New\n",
    "lean/Conjectures/Goldbach/Bridge.lean": (
        "import Mathlib\n\n"
        "/-! A module comment\nspanning\nseveral lines. -/\n\n"
        "noncomputable section\n\n"
        "namespace Bridge\n\n"
        "/-- Schoenfeld's bound under RH. -/\n"
        "theorem psi_bound (hRH : RiemannHypothesis) (x : ℝ) (hx : 30000 ≤ x) :\n"
        "    |Chebyshev.psi x - x| < Real.sqrt x * Real.log x ^ 2 := by\n  sorry\n\n"
        "private theorem helper (n : ℕ) : n ≤ n + 1 := by omega\n\n"
        "theorem twice_le (n m : ℕ) : n ≤ 2 * n + m * 0 + 0 := by omega\n\n"
        "end Bridge\n\nend\n\n"
        "theorem Bridge.after_section (n : ℕ) : n ≤ n * 1 + 0 := by simp\n"),
    "lean/Conjectures/Cuts/Task1.lean": (
        "import Mathlib\nimport Conjectures.Goldbach.Bridge\n\n"
        "theorem Conjectures.Cuts.Task1 : ∀ (x1 : ℝ), (10 : ℝ) ^ (6 : ℕ) ≤ x1 → x1 ≤ (2000000 : ℝ) → "
        "|Chebyshev.psi x1 - x1| ≤ 0.94 * √x1 := by\n  sorry\n"),
    "lean/Conjectures/Cuts/Task2.lean": (
        "theorem Conjectures.Cuts.Task2 : (∀ x1 ≤ (0 : ℝ), (10 : ℝ) ^ (12 : ℕ) < x1 → "
        "|Chebyshev.psi x1 - x1| ≤ √x1) := by\n  sorry\n"),
    "lean/Conjectures/Cuts/Task3.lean": (
        "theorem Conjectures.Cuts.Task3 : ((∀ (x1 : ℝ), 2 ≤ x1 → |Chebyshev.psi x1 - x1| ≤ √x1) → "
        "∀ (x2 : ℕ), 2 ≤ x2 → (x2 : ℝ) ≤ 2 * x2) := by\n  sorry\n"),
    "lean/Conjectures/Cuts/CutA.lean": (
        "-- child 1 en: Small range.\n"
        "theorem Conjectures.Cuts.CutA\n    (h₁ : ∀ (x1 : ℝ), x1 ≤ 5 → |Chebyshev.psi x1 - x1| ≤ √x1) :\n"
        "    ∀ (x1 : ℝ), x1 ≤ 5 → |Chebyshev.psi x1 - x1| ≤ √x1 := by\n  exact h₁\n"),
    "lean/Conjectures/Cuts/Refute1.lean": (
        "theorem Conjectures.Cuts.Refute1 : ¬ (∀ (x : ℝ), |Chebyshev.psi x - x| ≤ √x / 2) := by\n  sorry\n"),
    "lean/Conjectures/Goldbach/UsesMain.lean": (
        "import Main\n\ntheorem psi_unconditional (x : ℝ) (hx : 30000 ≤ x) : "
        "|Chebyshev.psi x - x| < Real.sqrt x * Real.log x ^ 2 := by\n  sorry\n"),
    "lean/Conjectures/Goldbach/Copy.lean": (
        "namespace Copy\n\ntheorem twice_le (n m : ℕ) : n ≤ 2 * n + m * 0 + 0 := by omega\n\nend Copy\n"),
    "lean/Migrated/Other/Skip.lean": "theorem skipped : True := trivial\n",
    "lean/.lake/packages/Junk.lean": "theorem junk : True := trivial\n",
}
COMMIT = "0123456789abcdef0123456789abcdef01234567"


def make_checkout(d):
    root = Path(d)
    for rel, text in FILES.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    (root / ".git").mkdir()
    (root / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    (root / ".git" / "refs" / "heads").mkdir(parents=True)
    (root / ".git" / "refs" / "heads" / "main").write_text(COMMIT + "\n")
    return root


class LemmaIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = make_checkout(cls.tmp.name)
        cls.index = L.build(cls.root)
        cls.by_name = {d["name"]: d for d in cls.index["decls"]}
        cls.mods = {m["name"]: m for m in cls.index["modules"]}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_modules_follow_the_desk_import_whitelist(self):
        self.assertEqual(sorted(self.mods), sorted([
            "Conjectures.Cuts.CutA", "Conjectures.Cuts.Refute1", "Conjectures.Cuts.Task1",
            "Conjectures.Cuts.Task2", "Conjectures.Cuts.Task3", "Conjectures.Goldbach.Bridge",
            "Conjectures.Goldbach.Copy", "Conjectures.Goldbach.UsesMain", "Main", "New.Core"]))
        self.assertEqual(self.index["commit"], COMMIT)

    def test_names_lines_and_privacy(self):
        d = self.by_name["Bridge.psi_bound"]
        src = (self.root / "lean/Conjectures/Goldbach/Bridge.lean").read_text(encoding="utf-8").split("\n")
        self.assertTrue(src[d["line"] - 1].startswith("theorem psi_bound"))
        self.assertTrue(self.by_name["Bridge.helper"]["private"])
        self.assertIn("Bridge.after_section", self.by_name)
        self.assertIn("New.rh", self.by_name)

    def test_kinds_tags_and_ranges(self):
        self.assertEqual(self.by_name["Bridge.psi_bound"]["kind"], "theorem")
        self.assertIn("RH", self.by_name["Bridge.psi_bound"]["tags"])
        self.assertEqual(self.by_name["Conjectures.Cuts.Task1"]["ranges"], [["x1", "1000000", "2000000"]])
        self.assertEqual(self.by_name["Conjectures.Cuts.Task2"]["kind"], "vacuous")
        self.assertEqual(self.by_name["Conjectures.Cuts.CutA"]["kind"], "cut")
        self.assertEqual(self.by_name["Conjectures.Cuts.Refute1"]["kind"], "refutation")
        self.assertIn("conditional", self.by_name["Conjectures.Cuts.Task3"]["tags"])

    def test_import_cost(self):
        self.assertEqual(self.mods["Conjectures.Goldbach.Bridge"]["importers"], 1)
        self.assertEqual(self.mods["Conjectures.Cuts.Task1"]["closure_modules"], 1)
        self.assertTrue(self.mods["Conjectures.Goldbach.UsesMain"]["grh"])
        self.assertFalse(self.mods["Conjectures.Goldbach.Bridge"]["grh"])

    def test_search_ranking_and_filters(self):
        hits = [d["name"] for d in L.search(self.index, uses=["Chebyshev.psi", "sqrt"])]
        self.assertEqual(hits[0], "Bridge.psi_bound")
        self.assertLess(hits.index("Conjectures.Cuts.Task1"), hits.index("Conjectures.Cuts.Refute1"))
        self.assertNotIn("Conjectures.Cuts.Task2", hits)
        self.assertNotIn("Conjectures.Cuts.CutA", hits)
        self.assertGreater(hits.index("Conjectures.Cuts.Task3"), hits.index("Conjectures.Cuts.Task1"))
        no_grh = [d["name"] for d in L.search(self.index, uses=["Chebyshev.psi"], no_grh=True)]
        self.assertNotIn("psi_unconditional", no_grh)
        unbounded = [d["name"] for d in L.search(self.index, uses=["Chebyshev.psi"], unbounded=True)]
        self.assertNotIn("Conjectures.Cuts.Task1", unbounded)
        vac = [d["name"] for d in L.search(self.index, uses=["Chebyshev.psi"], kinds=("vacuous",))]
        self.assertEqual(vac, ["Conjectures.Cuts.Task2"])

    def test_canonical_lists_every_copy(self):
        copies = L.canonical(self.index, name="Copy.twice_le")
        self.assertEqual(sorted(d["name"] for d in copies), ["Bridge.twice_le", "Copy.twice_le"])

    def test_stats(self):
        st = L.stats(self.index)
        self.assertEqual(st["kinds"]["vacuous"], 1)
        self.assertEqual(st["most_imported"][0][1], 1)
        self.assertGreaterEqual(st["reproved_statements"], 1)

    def test_save_load_and_cli(self):
        out = Path(self.tmp.name) / "idx.json.gz"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(L.main(["build", str(self.root), "--out", str(out)]), 0)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            L.main(["search", str(out), "--uses", "psi", "--limit", "1"])
        self.assertIn("import Conjectures.Goldbach.Bridge", buf.getvalue())
        self.assertIn(f"/blob/{COMMIT}/lean/Conjectures/Goldbach/Bridge.lean#L", buf.getvalue())
        bad = Path(self.tmp.name) / "old.json"
        bad.write_text('{"version": 0}')
        with self.assertRaises(SystemExit):
            L.load(bad)

    def test_fmt_num_handles_huge_bounds(self):
        from fractions import Fraction
        self.assertEqual(L.fmt_num(Fraction(2000000)), "2000000")
        self.assertEqual(L.fmt_num(Fraction(1, 2)), "0.5")
        self.assertEqual(L.fmt_num(Fraction(10) ** 400), "≈10^400")
        self.assertTrue(L.fmt_num(-(Fraction(2) ** 60000)).startswith("-≈10^1806"))

    def test_blank_comments_keeps_lines(self):
        src = 'a /- x\ny\nz -/ b\n-- c\n"s -- t"\nd'
        out = L.blank_comments(src)
        self.assertEqual(out.count("\n"), src.count("\n"))
        self.assertNotIn("y", out)
        self.assertIn('"s -- t"', out)

    def test_mutual_end_keeps_the_namespace(self):
        src = ("namespace Foo\nmutual\ndef ev : Nat → Bool\n  | 0 => true\n  | n + 1 => od n\n"
               "def od : Nat → Bool\n  | 0 => false\n  | n + 1 => ev n\nend\n"
               "theorem after_mutual : ev 0 = true := rfl\nend Foo\n")
        decls, _ = L.scan_module("T", src)
        self.assertEqual([d["name"] for d in decls], ["Foo.after_mutual"])

    def test_desk_profile_is_detected(self):
        self.assertEqual(self.index["profile"], "desk")
        self.assertEqual(self.index["repo_url"], L.DEFAULT_REPO_URL)

    def test_scan_module_keeps_its_two_value_api(self):
        # ci_pr_gate.py (G4) and snapshot_rankings.py unpack exactly two values.
        decls, local_defs = L.scan_module("M", "def foo (n : ℕ) : ℕ := n\ntheorem bar : foo 1 = 1 := rfl\n")
        self.assertEqual([d["name"] for d in decls], ["bar"])
        self.assertEqual(local_defs, {"foo"})


# ---------------------------------------------------------------------------
# A toolkit checkout. The three kits below mirror the main-side results that
# #179, #180 and #182 restated; the rest are distractors that share notation
# (∑, ‖·‖, ∫, log, totient) without being the same result.

TOOLKIT_FILES = {
    "lean/GoldbachCircleToolkit/FareySobolevKit.lean": (
        "import Mathlib\n\nnamespace GoldbachCircleToolkit\n\n"
        "noncomputable def phase (x : ℝ) : ℂ :=\n  Complex.exp (((2 * Real.pi * x : ℝ) : ℂ) * Complex.I)\n\n"
        "theorem phase_add (x y : ℝ) : phase (x + y) = phase x * phase y := by\n  sorry\n\n"
        "theorem norm_phase (x : ℝ) : ‖phase x‖ = 1 := by\n  sorry\n\n"
        "noncomputable def poly (N : ℕ) (a : ℕ → ℂ) (t : ℝ) : ℂ :=\n"
        "  ∑ k ∈ Finset.range N, a k * phase ((k : ℝ) * t)\n\n"
        "theorem integral_phase_int (k : ℤ) :\n"
        "    (∫ t in (0 : ℝ)..1, phase ((k : ℝ) * t)) = if k = 0 then 1 else 0 := by\n  sorry\n\n"
        "theorem poly_norm_le (N : ℕ) (a : ℕ → ℂ) (t : ℝ) :\n"
        "    ‖poly N a t‖ ≤ ∑ k ∈ Finset.range N, ‖a k‖ := by\n  sorry\n\n"
        "theorem trigPoly_parseval (N : ℕ) (a : ℕ → ℂ) :\n"
        "    (∫ t in (0 : ℝ)..1, ‖poly N a t‖ ^ 2) = ∑ k ∈ Finset.range N, ‖a k‖ ^ 2 := by\n  sorry\n\n"
        "end GoldbachCircleToolkit\n"),
    "lean/GoldbachCircleToolkit/FejerSamplingKit.lean": (
        "import Mathlib\n\nnamespace GoldbachCircleToolkit\n\n"
        "noncomputable def circlePoly (M : ℕ) (c : ℕ → ℂ) : C(AddCircle (1 : ℝ), ℂ) :=\n"
        "  ∑ j ∈ Finset.range M, c j • fourier (j : ℤ)\n\n"
        "theorem circlePoly_parseval (M : ℕ) (c : ℕ → ℂ) :\n"
        "    (∫ x in (0 : ℝ)..1, ‖circlePoly M c (x : AddCircle (1 : ℝ))‖ ^ 2) =\n"
        "      ∑ j ∈ Finset.range M, ‖c j‖ ^ 2 := by\n  sorry\n\n"
        "theorem fejer_weight_nonneg (L j : ℕ) (hj : j ≤ L) : 0 ≤ (1 - (j : ℝ) / (L + 1)) := by\n  sorry\n\n"
        "end GoldbachCircleToolkit\n"),
    "lean/GoldbachCircleToolkit/CongruenceVarianceCircleKit.lean": (
        "import Mathlib\nimport GoldbachCircleToolkit.FareySobolevKit\n\nnamespace GoldbachCircleToolkit\n\n"
        "noncomputable def modPhase (D : ℕ) (u : ℤ) (m : ZMod D) : ℂ :=\n"
        "  fourier (u * (m.val : ℤ)) ((1 / D : ℝ) : AddCircle (1 : ℝ))\n\n"
        "/-- Classical Ramanujan sum. -/\n"
        "noncomputable def ramanujanSum (D : ℕ) [NeZero D] (k : ℤ) : ℂ :=\n"
        "  ∑ x : (ZMod D)ˣ, modPhase D k (x : ZMod D)\n\n"
        "theorem ramanujanSum_coprime_eq_moebius :\n"
        "    ∀ d : ℕ, [NeZero d] → ∀ k : ℤ, Nat.Coprime k.natAbs d →\n"
        "      ramanujanSum d k = ((ArithmeticFunction.moebius d : ℤ) : ℂ) := by\n  sorry\n\n"
        "theorem ramanujanSum_eq_moebius_mul_totient_div {D : ℕ} [NeZero D] (k : ℤ) :\n"
        "    (((D / Nat.gcd k.natAbs D).totient : ℕ) : ℂ) * ramanujanSum D k =\n"
        "      (D.totient : ℂ) * ((ArithmeticFunction.moebius (D / Nat.gcd k.natAbs D) : ℤ) : ℂ) := by\n"
        "  sorry\n\n"
        "theorem sum_totient_divisors (n : ℕ) : ∑ d ∈ n.divisors, Nat.totient d = n := by\n  sorry\n\n"
        "theorem moebius_sq_le_one (n : ℕ) : (ArithmeticFunction.moebius n) ^ 2 ≤ 1 := by\n  sorry\n\n"
        "theorem totient_mul_coprime {m n : ℕ} (h : Nat.Coprime m n) :\n"
        "    Nat.totient (m * n) = Nat.totient m * Nat.totient n := by\n  sorry\n\n"
        "end GoldbachCircleToolkit\n"),
    "lean/GoldbachCircleToolkit/CenteredBilinearReflectionKit.lean": (
        "import Mathlib\n\nnamespace GoldbachCircleToolkit\n\n"
        "theorem nonunit_mangoldt_sum_le (q n : ℕ) (hq : 1 ≤ q) (hn : 1 ≤ n) :\n"
        "    (∑ k ∈ (Finset.range (n + 1)).filter (fun k => ¬ Nat.Coprime k q),\n"
        "        ArithmeticFunction.vonMangoldt k) ≤\n"
        "      (q.primeFactors.card : ℝ) * Real.log n := by\n  sorry\n\n"
        "theorem vonMangoldt_le_log (n : ℕ) : ArithmeticFunction.vonMangoldt n ≤ Real.log n := by\n  sorry\n\n"
        "theorem chebyshev_psi_le (n : ℕ) :\n"
        "    ∑ k ∈ Finset.range (n + 1), ArithmeticFunction.vonMangoldt k ≤ 2 * Real.log 2 * n := by\n  sorry\n\n"
        "theorem card_primeFactors_le (q : ℕ) (hq : 1 ≤ q) :\n"
        "    (q.primeFactors.card : ℝ) ≤ Real.log q / Real.log 2 + 1 := by\n  sorry\n\n"
        "end GoldbachCircleToolkit\n"),
    "lean/GoldbachCircleToolkit/AnalyticTricksKit.lean": (
        "import Mathlib\n\nnamespace GoldbachCircleToolkit\n\n"
        "theorem log_le_sub_one_small (x : ℝ) (h1 : 1 ≤ x) (h2 : x ≤ 100) : Real.log x ≤ x - 1 := by\n  sorry\n\n"
        "theorem lipschitz_l4_lower {P : ℝ → ℂ} {L B a : ℝ} (hL : 0 < L) (hB : 0 < B) :\n"
        "    B ^ 5 / (16 * L) ≤ ∫ t in a..(a + B / L), ‖P t‖ ^ 4 := by\n  sorry\n\n"
        "theorem cauchy_schwarz_sum (s : Finset ℕ) (f g : ℕ → ℝ) :\n"
        "    (∑ i ∈ s, f i * g i) ^ 2 ≤ (∑ i ∈ s, f i ^ 2) * ∑ i ∈ s, g i ^ 2 := by\n  sorry\n\n"
        "theorem log_le_sub_one (x : ℝ) (hx : 0 < x) : Real.log x ≤ x - 1 := by\n  sorry\n\n"
        "theorem norm_ofReal_nonneg {x : ℝ} (hx : 0 ≤ x) : ‖(x : ℂ)‖ = x := by\n  sorry\n\n"
        "theorem norm_sum_le_sum_norm (s : Finset ℤ) (w : ℤ → ℂ) :\n"
        "    ‖∑ k ∈ s, w k‖ ≤ ∑ k ∈ s, ‖w k‖ := by\n  sorry\n\n"
        "theorem integral_sq_le (f : ℝ → ℝ) (a : ℝ) :\n"
        "    (∫ t in a..(a + 1), f t) ^ 2 ≤ ∫ t in a..(a + 1), f t ^ 2 := by\n  sorry\n\n"
        "end GoldbachCircleToolkit\n"),
    "lean/TwistedPrimeSumGRH/TwistedPrimeSumGRH.lean": (
        "import Mathlib\n\nnamespace TwistedGRH\n\n"
        "noncomputable def ex (x : ℝ) : ℂ := Complex.exp (2 * Real.pi * Complex.I * x)\n\n"
        "theorem norm_ex (x : ℝ) : ‖ex x‖ = 1 := by\n  sorry\n\n"
        "theorem twisted_sum_bound (N : ℕ) (hRH : DirichletLZerosOnLine) :\n"
        "    ‖∑ n ∈ Finset.range N, (ArithmeticFunction.vonMangoldt n : ℂ) * ex n‖ ≤ N := by\n  sorry\n\n"
        "end TwistedGRH\n"),
    "lean/Examples.lean": (
        "import GoldbachCircleToolkit.FareySobolevKit\n\nnamespace GoldbachCircleToolkitExamples\n\n"
        "theorem phaseDemo : GoldbachCircleToolkit.phase 0 = 1 := by\n  sorry\n\n"
        "end GoldbachCircleToolkitExamples\n"),
    "lean/Examples/FejerSamplingDemo.lean": (
        "import GoldbachCircleToolkit.FejerSamplingKit\n\n"
        "theorem fejerDemo : (0 : ℝ) ≤ 1 - (1 : ℝ) / 3 := by\n  sorry\n"),
    "lean/Scratch/NotIndexed.lean": "theorem scratch : True := trivial\n",
}

# The three drafts, as their pull requests first stated them.
DRAFT_182 = (
    "import Mathlib\n\nnamespace GoldbachCircleToolkit.CoprimeRamanujan\n\n"
    "/-- The Ramanujan sum `c_q(a) = ∑_{(b, q) = 1} e(ab/q)`. -/\n"
    "noncomputable def ramanujanSum (q : ℕ) (a : ℤ) : ℂ :=\n"
    "  ∑ b ∈ (Finset.range q).filter (fun b => Nat.Coprime b q),\n"
    "    Complex.exp (2 * (Real.pi : ℂ) * Complex.I * ((a : ℂ) * (b : ℂ) / (q : ℂ)))\n\n"
    "theorem ramanujanSum_holder_mul (q : ℕ) (hq : 1 ≤ q) (a : ℤ) :\n"
    "    ramanujanSum q a * (Nat.totient (q / Nat.gcd a.natAbs q) : ℂ) =\n"
    "      (Nat.totient q : ℂ) * (ArithmeticFunction.moebius (q / Nat.gcd a.natAbs q) : ℂ) := by\n"
    "  sorry\n\nend GoldbachCircleToolkit.CoprimeRamanujan\n")
DRAFT_180 = (
    "import Mathlib\n\nnamespace GoldbachCircleToolkit.VonMangoldtLogSeries\n\n"
    "theorem vonMangoldt_noncoprime_sum_le_omega_mul_log {N q : ℕ} (hN : 1 ≤ N) (hq : 1 ≤ q) :\n"
    "    (∑ n ∈ (Finset.Icc 1 N).filter (fun n => ¬ Nat.Coprime n q),\n"
    "      ArithmeticFunction.vonMangoldt n) ≤\n"
    "    (q.primeFactors.card : ℝ) * Real.log (N : ℝ) := by\n  sorry\n\n"
    "end GoldbachCircleToolkit.VonMangoldtLogSeries\n")
DRAFT_179 = (
    "import Mathlib\n\nnamespace GoldbachCircleToolkit.ContinuousParseval\n\n"
    "noncomputable def eChar (x : ℝ) : ℂ :=\n  Complex.exp (2 * (Real.pi : ℂ) * Complex.I * (x : ℂ))\n\n"
    "noncomputable def trigPoly (I : Finset ℤ) (w : ℤ → ℂ) (t : ℝ) : ℂ :=\n"
    "  ∑ k ∈ I, w k * eChar ((k : ℝ) * t)\n\n"
    "theorem continuous_parseval_int_shift (a : ℝ) (I : Finset ℤ) (w : ℤ → ℂ) :\n"
    "    (∫ t : ℝ in a..(a + 1), ‖trigPoly I w t‖ ^ 2) = ∑ k ∈ I, ‖w k‖ ^ 2 := by\n  sorry\n\n"
    "end GoldbachCircleToolkit.ContinuousParseval\n")
# (draft, draft theorem, main-side results it restates, modules of the draft once merged)
OVERLAPS = [
    (DRAFT_182, "ramanujanSum_holder_mul", ["GoldbachCircleToolkit.ramanujanSum_eq_moebius_mul_totient_div"],
     "CoprimeRamanujan"),
    (DRAFT_180, "vonMangoldt_noncoprime_sum_le_omega_mul_log", ["GoldbachCircleToolkit.nonunit_mangoldt_sum_le"],
     "VonMangoldtNoncoprime"),
    (DRAFT_179, "continuous_parseval_int_shift",
     ["GoldbachCircleToolkit.trigPoly_parseval", "GoldbachCircleToolkit.circlePoly_parseval"], "ContinuousParseval"),
]


def top_names(groups, theorem, k=3):
    group = next(g for g in groups if g["query"].split(".")[-1] == theorem)
    return [c["name"] for _, c, _ in group["hits"][:k]]


class RelatedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name) / "toolkit"
        for rel, text in TOOLKIT_FILES.items():
            p = cls.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        cls.index = L.build(cls.root, commit=COMMIT)
        cls.drafts = {}
        for i, (src, *_rest) in enumerate(OVERLAPS):
            p = Path(cls.tmp.name) / f"Draft{i}.lean"
            p.write_text(src, encoding="utf-8")
            cls.drafts[i] = p

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_build_detects_the_toolkit_and_its_roots(self):
        self.assertEqual(self.index["profile"], "toolkit")
        names = sorted(m["name"] for m in self.index["modules"])
        self.assertIn("Examples", names)
        self.assertIn("Examples.FejerSamplingDemo", names)
        self.assertIn("TwistedPrimeSumGRH.TwistedPrimeSumGRH", names)
        self.assertNotIn("Scratch.NotIndexed", names)
        m = next(m for m in self.index["modules"] if m["name"].endswith("CongruenceVarianceCircleKit"))
        self.assertTrue(L.permalink(self.index, m, 3).startswith(f"{L.TOOLKIT_REPO_URL}/blob/{COMMIT}/lean/"))
        self.assertIn("GoldbachCircleToolkit.ramanujanSum", {d["name"] for d in self.index["defs"]})

    def test_include_option(self):
        self.assertEqual(L.resolve_include("auto", self.root), ("toolkit", L.TOOLKIT_INCLUDE))
        self.assertEqual(L.resolve_include("desk", self.root)[1], L.DEFAULT_INCLUDE)
        profile, roots = L.resolve_include("TwistedPrimeSumGRH., Examples", self.root)
        self.assertEqual((profile, roots), ("custom", ("TwistedPrimeSumGRH.", "Examples")))
        only = L.build(self.root, include=roots)
        self.assertEqual(sorted(m["name"] for m in only["modules"]),
                         ["Examples", "TwistedPrimeSumGRH.TwistedPrimeSumGRH"])
        with self.assertRaises(SystemExit):
            L.resolve_include(" , ", self.root)

    def test_features_read_notation_and_ignore_variables(self):
        concl, hyps, unfold = L.statement_features(
            "(q n : ℕ) (hq : 1 ≤ q) : (∑ k ∈ (Finset.range (n + 1)).filter (fun k => ¬ k.Coprime q), Λ k) ≤ "
            "(q.primeFactors.card : ℝ) * Real.log n")
        for f in ("sum", "range", "filter", "coprime", "vonmangoldt", "primefactors", "card", "log", "ℝ"):
            self.assertIn(f, concl)
        for v in ("q", "n", "k", "hq"):
            self.assertNotIn(v, concl + hyps)
        self.assertIn("ℕ", hyps)
        # Only names that may be project definitions are unfolded: not notation, not `Real.log`.
        self.assertEqual(unfold, [])
        self.assertEqual(L.statement_features("(N : ℕ) : poly N 0 = GoldbachCircleToolkit.phase 0 ^ 2")[2],
                         ["phase", "poly"])
        # `Nat.Coprime k q` and `k.Coprime q` are the same constant; a bound `μ` is not Möbius.
        self.assertEqual(L.text_features("Nat.Coprime k q"), L.text_features("k.Coprime q", {"k"}))
        self.assertNotIn("moebius", L.statement_features("(μ : MeasureTheory.Measure ℝ) : μ Set.univ = 1")[0])
        self.assertIn("moebius", L.statement_features("(n : ℕ) : μ n ^ 2 ≤ 1")[0])
        self.assertEqual(L.shape_features("(∫ t in a..b, ‖f t‖ ^ 2) = ∑ k ∈ s, ‖w k‖ ^ 2"),
                         {"~∫‖", "~‖‖", "~‖^2", "~^2=", "~=∑", "~∑‖"})

    def test_definitions_are_unfolded(self):
        poly = next(d for d in self.index["defs"] if d["name"] == "GoldbachCircleToolkit.poly")
        self.assertIn("phase", poly["feats"])
        e = L.Related(self.index)
        mi = poly["module"]
        vec, concepts = e.vector(["poly"], [], {"poly"}, e.lookup_in_module(mi))
        self.assertEqual(concepts, {"poly", "phase"})
        self.assertIn("exp", vec)  # poly -> phase -> exp, two levels down
        self.assertLess(vec["exp"], vec["poly"])
        # A tactic body and the lemma names in it are not part of a definition.
        feats, unfold = L.def_features("(n : ℕ) : ℕ := by simp [one_pow, Nat.succ_le_iff]; exact helperDef n",
                                       "f")
        self.assertEqual((feats, unfold), (["ℕ"], []))

    def test_the_three_overlaps_rank_in_the_top_three(self):
        for i, (_, theorem, targets, _) in enumerate(OVERLAPS):
            top = top_names(L.related(self.index, path=self.drafts[i], limit=3, min_score=0), theorem)
            for t in targets:
                self.assertIn(t, top, f"{theorem}: {t} not in top 3 {top}")

    def test_draft_definition_finds_the_existing_definition(self):
        groups = L.related(self.index, path=self.drafts[0], defs=True, limit=3)
        g = next(g for g in groups if g["kind"] == "def" and g["query"].endswith("ramanujanSum"))
        self.assertEqual(g["hits"][0][1]["name"], "GoldbachCircleToolkit.ramanujanSum")
        self.assertIn("same name", g["hits"][0][2])

    def test_statement_keys_and_name_queries(self):
        stmt = ("theorem t {N q : ℕ} (hq : 1 ≤ q) : (∑ n ∈ (Finset.Icc 1 N).filter (fun n => ¬ Nat.Coprime n q), "
                "ArithmeticFunction.vonMangoldt n) ≤ (q.primeFactors.card : ℝ) * Real.log N := by simp")
        hits = L.related(self.index, statement=stmt, limit=3)[0]["hits"]
        self.assertEqual(hits[0][1]["name"], "GoldbachCircleToolkit.nonunit_mangoldt_sum_le")
        self.assertTrue(0 < hits[0][0] <= 1)
        hits = L.related(self.index, keys=["ramanujanSum", "totient", "moebius"], limit=2)[0]["hits"]
        self.assertIn("GoldbachCircleToolkit.ramanujanSum_eq_moebius_mul_totient_div", [c["name"] for _, c, _ in hits])
        hits = L.related(self.index, name="trigPoly_parseval", limit=3)[0]["hits"]
        names = [c["name"] for _, c, _ in hits]
        self.assertNotIn("GoldbachCircleToolkit.trigPoly_parseval", names)
        self.assertEqual(names[0], "GoldbachCircleToolkit.circlePoly_parseval")
        hits = L.related(self.index, name="trigPoly_parseval", exclude="FejerSampling", limit=3)[0]["hits"]
        self.assertNotIn("GoldbachCircleToolkit.circlePoly_parseval", [c["name"] for _, c, _ in hits])
        with self.assertRaises(SystemExit):
            L.related(self.index, name="no_such_theorem")
        # A finite-range certificate ranks below the unbounded result for an unbounded draft.
        hits = L.related(self.index, statement="(y : ℝ) (hy : 0 < y) : Real.log y ≤ y - 1", limit=2)[0]["hits"]
        self.assertEqual([c["name"].split(".")[-1] for _, c, _ in hits], ["log_le_sub_one", "log_le_sub_one_small"])

    def test_an_indexed_file_is_not_its_own_neighbour(self):
        path = self.root / "lean/GoldbachCircleToolkit/FareySobolevKit.lean"
        groups = L.related(self.index, path=path, limit=5, min_score=0)
        mods = {self.index["modules"][c["module"]]["name"] for g in groups for _, c, _ in g["hits"]}
        self.assertNotIn("GoldbachCircleToolkit.FareySobolevKit", mods)
        self.assertEqual(top_names(groups, "trigPoly_parseval", 1), ["GoldbachCircleToolkit.circlePoly_parseval"])

    def test_cli(self):
        out = Path(self.tmp.name) / "tk.json.gz"
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(L.main(["build", str(self.root), "--out", str(out), "--include", "toolkit"]), 0)
        self.assertIn("(toolkit:", buf.getvalue())
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(L.main(["related", str(out), "--file", str(self.drafts[0])]), 0)
        text = buf.getvalue()
        self.assertIn("ramanujanSum_holder_mul", text)
        self.assertIn("import GoldbachCircleToolkit.CongruenceVarianceCircleKit", text)
        self.assertIn("shared: ", text)
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            L.main(["related", str(out), "--keys", "vonMangoldt", "primeFactors", "--json", "--limit", "1"])
        hit = json.loads(buf.getvalue())[0]["hits"][0]
        self.assertEqual(hit["name"], "GoldbachCircleToolkit.nonunit_mangoldt_sum_le")
        self.assertEqual(hit["module"], "GoldbachCircleToolkit.CenteredBilinearReflectionKit")
        old = Path(self.tmp.name) / "v1.json"
        old.write_text('{"version": 1}')
        with self.assertRaises(SystemExit):
            L.load(old)


@unittest.skipUnless((ROOT / "lean" / "GoldbachCircleToolkit").is_dir(), "not a toolkit checkout")
class RelatedOnThisCheckoutTests(unittest.TestCase):
    """The same three drafts against the real toolkit. A target that has been renamed
    or removed is skipped, and the drafts' own kits are excluded once they merge, so
    the check follows main instead of breaking on unrelated changes."""

    def test_the_three_overlaps_rank_in_the_top_three(self):
        index = L.build(ROOT)
        names = {d["name"] for d in index["decls"]}
        with tempfile.TemporaryDirectory() as d:
            for i, (src, theorem, targets, kit) in enumerate(OVERLAPS):
                present = [t for t in targets if t in names]
                if not present:
                    continue
                p = Path(d) / f"Draft{i}.lean"
                p.write_text(src, encoding="utf-8")
                groups = L.related(index, path=p, limit=3, min_score=0, exclude=kit)
                top = top_names(groups, theorem)
                with self.subTest(theorem=theorem):
                    self.assertIn(present[0], top, f"{theorem}: {present[0]} not in top 3 {top}")


if __name__ == "__main__":
    unittest.main()
