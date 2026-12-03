# Local determinant densities with a non-coprime shift

Given integers $S>0$ and $H$, the tool counts $(u,v,C,D)$ modulo $S$ with
$uD-vC\equiv-H\pmod S$, $\gcd(u,v,S)=1$ and $\gcd(u,\gcd(H,S))=\gcd(v,\gcd(H,S))=1$.
The last two conditions are the local restrictions on the row at primes dividing both $H$ and $S$.

At $q=p^k$ exactly $q/p$ residues are nonunits. When $p\nmid H$, at least one of $u,v$ must be a unit, giving $q^2-(q/p)^2$ possible rows. When $p\mid H$, both must be units, giving $(q-q/p)^2$ rows. Each row maps $(C,D)$ onto all residues by the determinant map, with precisely $q$ choices in each fiber. Multiply the prime-power counts by the Chinese remainder theorem to obtain $A(S,H)$. At $S=1$ there is a single class.

Every admissible class modulo $p^k$ lifts to $p^3$ classes modulo $p^{k+1}$ for fixed $H$: the two row entries have $p^2$ lifts, and the remaining one linear condition on the two new digits has a unit coefficient and $p$ solutions. At a new prime, all admissible classes are available by CRT. Thus an admissible class modulo $S$ has exactly $A(M,H)/A(S,H)$ lifts whenever $S\mid M$. Its share **among admissible local classes** is $1/A(S,H)$. This counting identity supplies no error estimate for the number of integer points in a bounded box.

```sh
python scripts/determinant_residue_fibers.py 3 3 --cell 1 1 0 0 --lift-to 9
```

Here the prescribed class has share $1/12$ and 27 lifts. For $S=3$, $H=1$ there are 24 admissible classes. The computation uses integer trial division of the modulus and does not enumerate quadruples.

@429349613 generalized the local count in [the public reply to kenny245's question](https://github.com/CGandGameEngineLearner/goldbach-proofs/discussions/7862#discussioncomment-20105126) into a reusable offline tool. The formula uses elementary congruence counting. The implementation, proof and exhaustive tests were prepared with OpenAI GPT-6 in Codex. Apache-2.0.
