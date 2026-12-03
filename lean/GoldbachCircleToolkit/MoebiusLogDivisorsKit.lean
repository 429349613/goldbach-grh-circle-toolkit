import Mathlib

/-!
# Logarithmic Möbius divisor sums

The full sum gives the von Mangoldt function. Splitting at a natural cutoff
expresses the tail as the full sum minus its initial terms. Below the least
prime factor, the initial segment consists only of the divisor 1.

Contributed by @Tsuihanxx under Apache-2.0. The proofs use the Mathlib Möbius
inversion and von Mangoldt identities.
-/

namespace GoldbachCircleToolkit.MoebiusLogDivisors

open scoped BigOperators

/-- The full logarithmically weighted Möbius divisor sum gives the von Mangoldt function. -/
theorem full_moebius_weight {n : ℕ} (hn : 1 < n) :
    (∑ d ∈ n.divisors, (ArithmeticFunction.moebius d : ℝ) *
      (Real.log (n : ℝ) - Real.log (d : ℝ))) = ArithmeticFunction.vonMangoldt n := by
  have hzeroInt : ∑ d ∈ n.divisors, ArithmeticFunction.moebius d = 0 := by
    rw [← ArithmeticFunction.coe_mul_zeta_apply, ArithmeticFunction.moebius_mul_coe_zeta]
    simp [ne_of_gt hn]
  have hzero : ∑ d ∈ n.divisors, (ArithmeticFunction.moebius d : ℝ) = 0 := by
    exact_mod_cast hzeroInt
  have hlog : (∑ d ∈ n.divisors, (ArithmeticFunction.moebius d : ℝ) * Real.log d) =
      -ArithmeticFunction.vonMangoldt n := ArithmeticFunction.sum_moebius_mul_log_eq
  simp_rw [mul_sub]
  rw [Finset.sum_sub_distrib, ← Finset.sum_mul, hzero, zero_mul, hlog]
  ring

/-- The sum over divisors above `D` equals the von Mangoldt value minus the sum up to `D`. -/
theorem long_moebius_eq_full_sub_short (n D : ℕ) (hn : 1 < n) :
    (∑ d ∈ n.divisors.filter (fun d ↦ D < d), (ArithmeticFunction.moebius d : ℝ) *
      (Real.log (n : ℝ) - Real.log (d : ℝ))) = ArithmeticFunction.vonMangoldt n -
    ∑ d ∈ n.divisors.filter (fun d ↦ d ≤ D), (ArithmeticFunction.moebius d : ℝ) *
      (Real.log (n : ℝ) - Real.log (d : ℝ)) := by
  have h := Finset.sum_filter_add_sum_filter_not n.divisors (fun d ↦ d ≤ D)
    (fun d ↦ (ArithmeticFunction.moebius d : ℝ) * (Real.log (n : ℝ) - Real.log (d : ℝ)))
  rw [full_moebius_weight hn] at h
  simp only [not_le] at h
  linarith

/-- If `1 ≤ D` and `D` is below the least prime factor, the omitted sum is `log n`. -/
theorem signed_long_rough {n D : ℕ} (hn : 1 < n) (hD : 0 < D) (hfirst : D < n.minFac) :
    (∑ d ∈ n.divisors.filter (fun d ↦ D < d), (ArithmeticFunction.moebius d : ℝ) *
      (Real.log (n : ℝ) - Real.log (d : ℝ))) =
      ArithmeticFunction.vonMangoldt n - Real.log (n : ℝ) := by
  have hshort : (n.divisors.filter (fun d ↦ d ≤ D)) = {1} := by
    ext d
    simp only [Finset.mem_filter, Nat.mem_divisors, Finset.mem_singleton]
    constructor
    · rintro ⟨⟨hdiv, _⟩, hbound⟩
      have hdpos := Nat.pos_of_dvd_of_pos hdiv (Nat.zero_lt_of_lt hn)
      by_contra hne
      have htwo : 2 ≤ d := by omega
      have hmin := Nat.minFac_le_of_dvd htwo hdiv
      omega
    · rintro rfl
      exact ⟨⟨one_dvd _, Nat.ne_of_gt (Nat.zero_lt_of_lt hn)⟩, hD⟩
  rw [long_moebius_eq_full_sub_short n D hn, hshort, Finset.sum_singleton]
  simp

end GoldbachCircleToolkit.MoebiusLogDivisors
