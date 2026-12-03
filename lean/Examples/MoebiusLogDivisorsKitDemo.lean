import GoldbachCircleToolkit.MoebiusLogDivisorsKit

namespace GoldbachCircleToolkitExamples

open GoldbachCircleToolkit
open scoped BigOperators

/-- At `n = 15`, the cutoff `D = 2` is below the least prime factor. -/
theorem moebiusLogDivisorsDemo :
    (∑ d ∈ (15 : ℕ).divisors.filter (fun d ↦ 2 < d), (ArithmeticFunction.moebius d : ℝ) *
      (Real.log 15 - Real.log (d : ℝ))) = ArithmeticFunction.vonMangoldt 15 - Real.log 15 := by
  have htwo := (Nat.minFac_prime (show (15 : ℕ) ≠ 1 by decide)).two_le
  have hne : (15 : ℕ).minFac ≠ 2 := mt (Nat.minFac_eq_two_iff 15).mp (by decide)
  have hcutoff : 2 < (15 : ℕ).minFac := by omega
  exact MoebiusLogDivisors.signed_long_rough (n := 15) (D := 2)
    (by decide) (by decide) hcutoff

end GoldbachCircleToolkitExamples
