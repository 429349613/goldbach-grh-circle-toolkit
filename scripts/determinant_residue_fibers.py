#!/usr/bin/env python3
"""Count primitive determinant classes modulo S and lifts of a prescribed class."""
from __future__ import annotations

import argparse
from fractions import Fraction
import json
from math import gcd


def prime_powers(n: int):
    """Yield (p, p**k) for each prime dividing n; uses trial division."""
    p = 2
    while p * p <= n:
        power = 1
        while n % p == 0:
            power *= p
            n //= p
        if power > 1:
            yield p, power
        p = 3 if p == 2 else p + 2
    if n > 1:
        yield n, n


def class_count(s: int, h: int) -> int:
    """Number of admissible quadruples in (Z/sZ)^4."""
    if s < 1:
        raise ValueError("the modulus must be positive")
    count = 1
    for p, power in prime_powers(s):
        nonunits = power // p
        if h % p == 0:
            rows = (power - nonunits) ** 2
        else:
            rows = power ** 2 - nonunits ** 2
        count *= rows * power
    return count


def admissible(s: int, h: int, cell: tuple[int, int, int, int]) -> bool:
    u, v, c, d = cell
    common = gcd(s, h)
    return ((u*d - v*c + h) % s == 0 and gcd(u, v, s) == 1
            and gcd(u, common) == 1 and gcd(v, common) == 1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modulus", type=int, help="positive S (factored by trial division)")
    parser.add_argument("h", type=int, help="signed H in uD-vC = -H modulo S")
    parser.add_argument("--cell", nargs=4, type=int, metavar=("U", "V", "C", "D"))
    parser.add_argument("--lift-to", type=int, metavar="M", help="count lifts of --cell to a positive multiple of S")
    args = parser.parse_args()
    s, h, target = args.modulus, args.h, args.lift_to
    if s < 1:
        parser.error("the modulus must be positive")
    if target is not None and (args.cell is None or target < 1 or target % s):
        parser.error("--lift-to needs --cell and a positive multiple of the modulus")
    count = class_count(s, h)
    result = {"modulus": s, "h": h, "admissible_classes": count}
    if args.cell is not None:
        ok = admissible(s, h, tuple(args.cell))
        result["cell_admissible"] = ok
        result["share_among_admissible_classes"] = str(Fraction(int(ok), count))
        if target is not None:
            result["lifts_to_modulus"] = target
            result["admissible_lifts"] = class_count(target, h) // count if ok else 0
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
