# Exact integrals for rough-factor exponent regions

The two commands use Python integer and rational arithmetic. They evaluate continuous model integrals. A separate distribution estimate is needed to use either value for a count of primes or almost-primes.

## Ordered triples

For $a+b+c=1$, $a\le b\le c$ and $0<l\le a\le h\le1/3$, the measure is $da\,db/(abc)$. Integrating $b$ from $a$ to $(1-a)/2$ gives $\log((1-2a)/a)/(a(1-a))$. Substituting $v=(1-3a)/(1-a)$ turns the remaining integral into the integral of $2\operatorname{atanh}(v)/(1-v)$ from $v(h)$ to $v(l)$. The coefficient of $v^d$, for $d\ge1$, is twice the sum of $1/j$ over odd $j\le d$. Keeping degrees through $D$ gives a lower bound. Since this sum is at most $d$, the integrated remainder is at most $g(v(l))-g(v(h))$ with $g(v)=2v^{D+2}/(1-v)$.

```sh
python scripts/rough_factor_simplex.py triple 1/5 --terms 52
```

This gives an enclosure of width $2^{-52}$ strictly inside $(0.40609163349502,0.40609163349503)$. For a band, supply e.g. `--hi 1/4`. Ordering is already included.

## Labelled factors and signed short-divisor moments

Put $D=\{l\le t_i\le h,\ \sum_{i=1}^n t_i=1\}$. For each requested positive integer $j$ the tool returns the integral of

$$K_j(t)=\sum_{A\subseteq\{1,\ldots,n\}}(-1)^{|A|}\big(1-2\sum_{i\in A}t_i\big)_+^j$$

with respect to $dt_1\cdots dt_{n-1}$ on $D$. This is the **signed** integral. The coordinate measure on the full unit simplex has mass $1/(n-1)!$. Divide by $n!$ for the ordered region since both domain and integrand are symmetric.

Use inclusion–exclusion on the upper cutoffs. When $f$ coordinates have been shifted to $h$ and the others start at $l$, the simplex has width $w=1-nl-f(h-l)$ and volume $w^{n-1}/(n-1)!$ when $w>0$. A subset of size $k$ meeting the shifted positions in $s$ indices contributes a subset sum $kl+s(h-l)+wZ$. Slicing the uniform unit simplex at that subset sum gives $Z$ the beta density proportional to $z^{k-1}(1-z)^{n-k-1}$, with point masses at 0 or 1 when $k=0$ or $k=n$. Integrating the two binomial expansions up to the positive-part cutoff gives an exact rational. The multiplicities are $\binom nf\binom fs\binom{n-f}{k-s}$, with sign $(-1)^{f+k}$.

```sh
python scripts/rough_factor_simplex.py moments 6 1/20 1/3 1 3 5
```

The test suite compares this box with three exact reference values and checks the two-factor case independently using $K_j(t,1-t)=1-|1-2t|^j$.

## A six-factor obstruction for a three-moment model

The short-divisor moments also give an exact exclusion certificate for a class of weights. Write $F=A K_1+B K_3+C K_5$. On the six-factor box $1/20\le t_i\le1/3$, define the positive contribution

$$W=\int_D \frac{\max(F(t),0)}{6!\prod_i t_i}\,dt.$$

Consider the linear budget $S=A+(33/25)B+(173/125)C$. Suppose the input coefficients satisfy the three constraints

$$P=A+B+C\le3,\qquad H=(8/9)B+(80/81)C\le-7,\qquad H'=(96/125)B+(576/625)C\le-7.$$

These are explicit hypotheses on the model. Under them $W-S>0.01273$ for **every** real choice of the three coefficients. In particular, counting just this positive contribution already exceeds the budget. The result concerns a model that charges positive contributions separately; it does not bound signed cancellation among arithmetic factor layers.

To verify it, run the six-factor example above and multiply each moment by $6^6/6!$ to obtain $J_1,J_3,J_5$. By AM–GM, $\prod t_i\le6^{-6}$, hence $W\ge J_1 A+J_3 B+J_5 C$ even if $F$ takes both signs. The linear difference has the exact certificate

$$J_1 A+J_3 B+J_5 C-S=m+u(3-P)+v(-7-H)+w(-7-H'),$$

where

```text
m = 7603650994405651 / 597196800000000000
u = 4219943863 / 4320000000
v = 7782350390393197 / 38707200000000000
w = 7337639421562403 / 33443020800000000
```

The test checks all four affine coefficients against the computed integrals. Positivity of the three multipliers and $m>1273/100000$ complete the argument.

Adapted by @429349613 from the team's rough-triple work on ordered reciprocal volumes and six-factor short-divisor weights. This contribution parameterizes the cutoffs, number of factors and moment degrees. The series expansion and simplex slicing are classical. Implementation and documentation prepared using OpenAI GPT-6 in Codex; Apache-2.0.
