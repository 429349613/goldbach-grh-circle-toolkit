# Exact alphabet covers with prescribed marginals

Given nonnegative integer weights $w_i$ totalling $kL$, construct a multiset of $L$ alphabets, each containing $k$ distinct labels, in which label $i$ occurs exactly $w_i$ times. Feasibility is equivalent to $w_i\le L$ for all labels. For $L>0$ the uniform distribution on these alphabets includes label $i$ with probability $w_i/L$. The zero-total input gives an empty multiset.

```sh
python scripts/alphabet_cover.py 3 1 2
```

The pair $\{0,1\}$ occurs once and $\{0,2\}$ twice. Use `--size` to construct alphabets of another positive size.

### Why the construction works

Partition the integers in $[0,kL)$ into consecutive half-open intervals of lengths $w_i$. For each integer $0\le u<L$, read the labels at $u,u+L,\ldots,u+(k-1)L$. Their spacing is $L$, so an interval of length at most $L$ cannot own two sampled positions. As $u$ runs over its range every integer in the whole partition is hit once, giving the requested counts.

Only residues of interval endpoints modulo $L$ can change an alphabet. The algorithm sorts these breakpoints and emits one alphabet per run, with its length as the multiplicity. At most one run per input label is needed, including when the weights have a very large common factor. With $n$ labels the arithmetic operation count is $O(n\log n+nk\log n)$ and does not grow with the value of $L$; bit costs still depend on the sizes of the weights.

### Application to digit boxes

Choose such an alphabet independently at each of $d$ digit positions. For a fixed pattern $(i_1,\ldots,i_d)$ the probability of inclusion in the box is exactly $\prod_j w_{i_j}/L$. With position-dependent covers use their respective marginals. Thus a uniform upper bound for the number of exceptional patterns in each box also bounds the sum of these inclusion probabilities over exceptional patterns, by taking the expectation. No independence is assumed between labels within a single alphabet.

Adapted by @429349613 from the equally spaced construction in the team's sparse digital layer notes. The executable generalizes the pair construction to any fixed alphabet size and compresses repeated output. For context, the separately accepted [digital interior sparse layers proof](https://github.com/CGandGameEngineLearner/goldbach-proofs/commit/6192d44c53aaf6abdb67ac2c12821c7ef235292f) is credited upstream to @qmhou. This contribution concerns the elementary combinatorial construction. Prepared using OpenAI GPT-6 in Codex; Apache-2.0.
