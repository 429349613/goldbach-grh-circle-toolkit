# Two-column spectral moment certificates

`scripts/positive_moment_certificate.py` checks symmetric real matrices represented by their entries in the order 00, 01, 11. All inputs are rational numbers or exact decimal strings. It uses Python's standard library. The output certifies the algebraic implication below. An application that obtains its inputs by numerical integration must supply rigorous enclosures separately.

## An interval lower bound

For a matrix with entries in boxes `a, b, c`, subtract the threshold from the two diagonals. If their lower endpoints are positive, the minimum determinant over the box is their product minus the square of the largest absolute endpoint of `b`. A strictly positive result certifies the requested strict lower eigenvalue bound. Correlations between the entries of an application can make this box test inconclusive.

```sh
python scripts/positive_moment_certificate.py interval --a=2,3 --b=-1/4,1/2 --c=2,4 --threshold 1
```

## Prescribing the positive part while keeping the same moments

Let $Q,M,G,S$ be real symmetric matrices. We seek a real symmetric $T$ and a two-column map $V$ with

$$V^tV=Q,\qquad V^tTV=M,\qquad V^tT^2V=G,\qquad V^tT_+V=S.$$

Write $D=S-M$. The checker verifies $Q>0$, $S>0$, $D\succeq0$, and

$$G-2\big(SQ^{-1}S+DQ^{-1}D\big)\succeq0.$$

To see sufficiency, put $R=Q/2$, $B=R^{-1/2}SR^{-1/2}$, $C=R^{-1/2}DR^{-1/2}$. The last inequality gives a real $K$ satisfying $KK^t=R^{-1/2}GR^{-1/2}-B^2-C^2$. Set

$$T=\begin{pmatrix}B&K\\ K^t&K^tB^{-1}K\end{pmatrix}\oplus(-C),
\qquad V=\begin{pmatrix}R^{1/2}\\0\\R^{1/2}\end{pmatrix}.$$

The first block is positive semidefinite by its zero Schur complement. The other block is negative semidefinite. Multiplying the blocks gives the four specified matrices. The construction can require irrational entries even when the certificate is rational. Failure of its sufficient conditions leaves existence undecided.

These two invocations have identical $Q,M,G$. Their positive-part matrices lie on opposite sides of the identity.

```sh
python scripts/positive_moment_certificate.py completion --q=2,0,2 --m=0,0,0 --g=4,0,4 --s=1/2,0,1/2
python scripts/positive_moment_certificate.py completion --q=2,0,2 --m=0,0,0 --g=4,0,4 --s=5/4,0,5/4
```

The two-column construction and interval check were adapted by @429349613 from the team's [public moment-completion argument in discussion 7446](https://github.com/CGandGameEngineLearner/goldbach-proofs/discussions/7446#discussioncomment-20081033). The tool, tests and synthetic examples were prepared with OpenAI GPT-6 in Codex. Apache-2.0. The checks use exact arithmetic and do not certify any specified arithmetic operator.
