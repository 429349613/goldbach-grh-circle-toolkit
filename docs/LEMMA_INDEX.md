# Lemma index: search the importable lemmas on goldbach-proofs and in this toolkit

Desk proofs may import accepted community modules (`Conjectures.*`) and the GRH library (`Main`, `New.*`). On main 32893cc96 those hold 120,525 public theorems in 6,830 modules, but nothing makes them searchable. Today an agent finds reusable results through announcement posts, hand-written guides such as `GRH_EXPLICIT_BOUNDS.md`, or `grep`. Grep returns noise: cut assumptions, vacuous statements and narrow-range certificates come first.

The same tool indexes this toolkit, and its [`related`](#related-results-check-the-toolkit-before-you-claim-or-prove) command finds the existing results that a draft restates under another name or formulation.

`scripts/lemma_index.py` (Python standard library only) indexes every public theorem with:
- its full name, module, `import` line and permalink;
- its **kind**:
  - `theorem`: an ordinary result;
  - `refutation`: `¬ …`, a known-false statement;
  - `cut`: the cut theorem of a `Cut*` module, whose premises are assumptions;
  - `vacuous`: an empty quantifier range, rules V1/V2 of [`audit_statements.py`](./JUNK_VALUES.md);
- its **tags**:
  - `RH`/`GRH` when it assumes them (both are proved on main in `Main`, see below);
  - `conditional` when a hypothesis is a whole ∀/∃ statement, i.e. it is a bridge;
  - `junk-value` for a HIGH finding of the auditor;
- the **range** of a finite-range certificate, such as `x1 ∈ [1000000, 2000000]`;
- the **import cost**:
  - the source the verifier must replay (the module plus its community imports);
  - whether the import pulls in the GRH library, which puts a submission in the 75-minute lane instead of the 30-second Fast-Track replay;
  - how many modules already import it;
- the definitions **local to its file** that the statement uses. Two files may define their own `phase` or `ram`, so equal text need not mean the same theorem.

## Usage

Build the index from a goldbach-proofs checkout (about three minutes; the index is a local file of about 65 MB and is not committed):

```bash
python3 scripts/lemma_index.py build /path/to/goldbach-proofs --out lemma-index.json.gz
```

`build` recognizes the checkout and picks the modules to index:
- for goldbach-proofs, the desk's importable roots `Conjectures.*`, `Main` and `New.*`;
- for this toolkit, `GoldbachCircleToolkit.*`, `TwistedPrimeSumGRH.*`, `Examples` and `Examples.*`.

`--include desk`, `--include toolkit` or a comma-separated list of roots (`Foo.` is a prefix, `Bar` an exact module) overrides the choice. `--repo-url` sets the repository used in permalinks.

Find a lemma by the constants its statement uses, by text, or by name:

```bash
python3 scripts/lemma_index.py search lemma-index.json.gz --uses Chebyshev.psi sqrt --text '\|Chebyshev\.psi \S+ - \S+\|'
```

```text
163 matches; showing 10

SchoenfeldRH.schoenfeld_large_of_RH  [theorem; RH]
    import Conjectures.Goldbach.RhSchoenfeldPsi    (replays 742 KB of source, no community imports; imported by 54 modules)
    (hRH : RiemannHypothesis) (x : ℝ) (hx : 30000 ≤ x) : |Chebyshev.psi x - x| < Real.sqrt x * Real.log x ^ 2 / (8 * Real.pi)
    https://github.com/CGandGameEngineLearner/goldbach-proofs/blob/32893cc96…/lean/Conjectures/Goldbach/RhSchoenfeldPsi.lean#L14969
    note: the hypothesis is proved on main (`riemannHypothesis`, `LFunction_eq_zero_re` in `Main`); importing Main puts the proof in the GRH lane
```

A plain text search for the same pattern returns 263 statements, led by vacuous statements and cut assumptions. With those removed, sorting by import cost still puts this result 98th of 163, behind certificates for ranges such as x ∈ [10^6, 1018504].

Options:
- `--uses NAME ...` takes constants that must all appear. A short name matches a qualified one (`psi` matches `Chebyshev.psi`), and notation counts (`√` is `Real.sqrt`).
- `--text REGEX` and `--name REGEX` filter on the statement and the full name.
- `--kinds` defaults to `theorem,refutation`; add `cut` or `vacuous` to see those.
- `--no-grh` and `--max-kb N` limit the import cost.
- `--unbounded` drops finite-range certificates.
- `--private` also lists private lemmas, which cannot be imported.
- `--json` prints machine-readable output.

Results are ranked by these criteria, in order:
1. kind;
2. whether the searched names and text occur in the conclusion rather than only in a hypothesis;
3. not conditional;
4. unbounded rather than finite-range;
5. the name itself (not only its namespace) matches `--name`;
6. the more-imported module, then the cheaper import;
7. later in its file, where main results usually sit.

Before proving something, check whether it already exists:

```bash
python3 scripts/lemma_index.py canonical lemma-index.json.gz --name GoldbachSmoothing.LSeries_twistedCoefficient_eq
```

This lists every copy of the statement (36 copies in 35 modules here), with the cheapest public import first.

`stats` summarizes the index:
- the most-imported modules, which are the de facto shared library;
- the statements proved in several modules;
- the private lemmas re-proved most often. These are candidates to publish once as public lemmas. For example, "the sum of the primitive n-th roots of unity is μ(n)" is proved privately in 30 modules.

## Related results: check the toolkit before you claim or prove

Three of the first four kits claimed from the #175 backlog restated results already on main:
- #182 redefined the Ramanujan sum and reproved Hölder's formula, which `CongruenceVarianceCircleKit` has as `ramanujanSum` and `ramanujanSum_eq_moebius_mul_totient_div`;
- #180's `vonMangoldt_noncoprime_sum_le_omega_mul_log` is `CenteredBilinearReflectionKit.nonunit_mangoldt_sum_le` with `Icc 1 N` in place of `range (n + 1)`;
- #179's `continuous_parseval_int_shift` generalizes `FareySobolevKit.trigPoly_parseval` and `FejerSamplingKit.circlePoly_parseval`.

The backlog's "not in toolkit" filter, `distill_knowledge.py mine-upstream` and the near-duplicate check of `ci_pr_gate.py` (G4) compare statement text, so a reformulation passes all three. `related` compares the concepts the statements use instead.

Index the toolkit once (about a second):

```bash
python3 scripts/lemma_index.py build . --out toolkit-index.json.gz
```

Then give it a draft in one of four forms:

```bash
# every public theorem of a draft kit (and, with --defs, its definitions)
python3 scripts/lemma_index.py related toolkit-index.json.gz --file lean/GoldbachCircleToolkit/MyNewKit.lean --defs
# one statement: binders and type, a bare proposition, or a pasted `theorem … := by`
python3 scripts/lemma_index.py related toolkit-index.json.gz --statement 'ramanujanSum q a * (Nat.totient (q / Nat.gcd a.natAbs q) : ℂ) = (Nat.totient q : ℂ) * (ArithmeticFunction.moebius (q / Nat.gcd a.natAbs q) : ℂ)'
# the neighbours of an indexed theorem
python3 scripts/lemma_index.py related toolkit-index.json.gz --name trigPoly_parseval
# a few key names
python3 scripts/lemma_index.py related toolkit-index.json.gz --keys vonMangoldt primeFactors
```

On the first commit of #180 the output starts:

```text
5 of 8 draft declarations have a related result scoring ≥ 0.45 (index at 5489cb9c0…)

== theorem GoldbachCircleToolkit.VonMangoldtLogSeries.vonMangoldt_noncoprime_sum_le_omega_mul_log (line 200)
  0.72  GoldbachCircleToolkit.nonunit_mangoldt_sum_le  [theorem]
      import GoldbachCircleToolkit.CenteredBilinearReflectionKit
      (q n : ℕ) (hq : 1 ≤ q) (hn : 1 ≤ n) : (∑ k ∈ (Finset.range (n + 1)).filter (fun k => ¬ Nat.Coprime k q), ArithmeticFunction.vonMangoldt k) ≤ (q.primeFactors.card : ℝ) * Real.log n
      shared: primefactors, ~∑≤, vonmangoldt, coprime, filter, log, card, gcd
      https://github.com/goldbach-proofs-resources/goldbach-grh-circle-toolkit/blob/5489cb9c0…/lean/GoldbachCircleToolkit/CenteredBilinearReflectionKit.lean#L337
  0.47  TwistedGRHResidue.nonunit_part_le  [theorem]
      …
```

Each hit gives its score, name, `import` line, statement, the shared constants that weigh most, and a permalink. `~∑≤` is a shape feature (see below). With `--file`, drafts are listed by their best score, 3 hits each, and hits under 0.45 are hidden; `--limit` and `--min-score` change both. A file inside the indexed tree is not compared with its own module. `--exclude REGEX` skips modules by name, `--private` adds private lemmas, and `--json` prints machine-readable output.

### How the score works

1. A statement is reduced to the constants it uses:
   - notation counts as the constant it stands for (`∑`, `∫`, `‖·‖`, `Λ`, `φ`, `μ`, `√`, `(ZMod q)ˣ`);
   - namespaces and dot notation are dropped, so `Nat.Coprime k q` and `k.Coprime q` agree, and `q.primeFactors.card` gives `primefactors` and `card`;
   - bound variables and hypothesis names are dropped.
2. A constant in the conclusion weighs twice as much as one that occurs only in a hypothesis.
3. Each constant is weighted by its rarity in the index (inverse document frequency), so `ramanujanSum` counts far more than `ℝ`.
4. Project definitions are unfolded two levels at half weight per level. A statement about `poly` also mentions `phase`, and then `exp`, `π` and `I`. That is how #179's `eChar`/`trigPoly` meets `phase`/`poly`. Only names written plainly or under a non-Mathlib namespace are unfolded: notation and `Real.log` never are.
5. Mathlib's own definitions are not in the index, so a short table bridges standard reformulations:
   - the character `fourier n` vs `exp (2πi n x)`;
   - `(ZMod q)ˣ` vs a coprimality filter;
   - `Icc`/`Ico` vs `range`;
   - `HasSum` vs `∑'`;
   - ω(q) vs `q.primeFactors.card`.
6. The notation of the conclusion adds shape features: consecutive pairs such as `~∫‖`, `~^2=`, `~=∑`. A Parseval identity then resembles another Parseval identity even when its polynomial is built from other constants.
7. The score is the weighted Jaccard overlap: shared weight divided by total weight. One rare constant in common is not enough; a short lemma that mentions it scores low.
8. Name words add a quarter of the score: the words of the theorem name and of the definitions it uses (`trig`, `poly`, `parseval`).
9. An equal, non-generic short name closes half the gap to 1, since the same name for the same object is itself a duplicate (cf. #162). With `--keys` the score is mostly how much of the named keys a candidate contains.
10. For an unbounded draft, a finite-range certificate scores 0.9 times its overlap, and its range is shown among the tags.

### Measured on main 5489cb9

The first commits of the three pull requests, run with `--file`:

| draft (PR) | main-side result | rank, score | next hit |
|---|---|---|---|
| `ramanujanSum_holder_mul` (#182) | `ramanujanSum_eq_moebius_mul_totient_div` | 1, 0.51 | 0.37 |
| `ramanujanSum_coprime_eq_moebius` (#182) | `ramanujanSum_coprime_eq_moebius` | 1, 0.79 | 0.46 |
| `ramanujanSum` definition (#182, `--defs`) | `ramanujanSum`, then `MajorArcGRH.cq` | 1, 0.69 | 0.42 |
| `vonMangoldt_noncoprime_sum_le_omega_mul_log` (#180) | `nonunit_mangoldt_sum_le` | 1, 0.72 | 0.47 |
| `continuous_parseval_int_shift` (#179) | `trigPoly_parseval`, `circlePoly_parseval` | 1 and 2, 0.71 and 0.60 | 0.43 |

As negative controls, #178 (no toolkit overlap found in review) has 2 of 16 theorems at or above 0.45, and #184 and #185 have 2 of 7 and 1 of 11. Run over main itself, 235 of 1,220 kit theorems have a neighbour at 0.45 or more in another module. The highest are restatements across the GRH bridge, such as `TwistedGRH.ibp_osc` and `oscIntegral_ibp` (0.98). `tests/test_lemma_index.py` checks the three overlaps on fixtures and on the checkout it runs in.

`related` works on a goldbach-proofs index too. On 32893cc96 a query takes about 8 seconds, most of it loading the index. The Schoenfeld bound stated without its hypothesis (`(x : ℝ) (hx : 30000 ≤ x) : |Chebyshev.psi x - x| < …`) returns the `SchoenfeldRH` family first: the conditional version, the RH version, then the certificate for x ∈ [73.2, 30000].

### In the #175 claim workflow

Before claiming a backlog candidate, run `related --statement` on its statement. Before opening the pull request, run `related --file --defs` on the kit. If a hit is the same result, or one the draft generalizes:
- link it in the claim or the pull request;
- import it, or state the new result as a generalization with a bridge lemma (`theorem new_eq_old`) or a corollary that recovers the old statement;
- drop the candidate if nothing new is left.

A score of 0.45 or more means "read this one", not "duplicate". The ranking is a heuristic and the decision stays with the reviewer.

## What it is for

- **Finding lemmas.** It answers "is there an importable result of this shape, and what does importing it cost?". It points to the general result and labels the narrow, conditional and vacuous ones.
- **Not re-proving.** `canonical` shows existing copies before you start. It cannot remove the existing duplication:
  - most of the 25,446 statements proved in several modules use a definition local to each file;
  - 4,341 have an importable public copy outside GRH.
- **Avoiding budget failures.** Importing a module replays its whole import closure. The cost column shows when an import would leave Fast-Track or enter the GRH lane.

## Limits

- `search` and `canonical` match text and constants. `related` matches the concepts statements use, which catches renamed and reformulated results, but it proves nothing: equal concepts are not equal statements. Use `exact?` to confirm.
- `related` sees only indexed modules: a restatement of a Mathlib lemma (such as #180's log series) is out of its reach. Search Mathlib with `exact?`, `apply?` or Loogle.
- Definitions are compared through two levels of unfolding and a short table of Mathlib equivalences. Objects built from unrelated constants (a character written through a Mathlib API missing from the table) can still be missed.
- Statements that use file-local definitions are only comparable when the definitions agree; such results are labeled.
- Import cost is measured in source bytes, not seconds.
- The ranking is a heuristic. Use `--json` and your own filters when it misleads.
- The index reflects one commit; rebuild it as main moves.
