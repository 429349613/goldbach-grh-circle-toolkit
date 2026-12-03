#!/usr/bin/env python3
"""Rational integration tools for ordered rough triples and short-divisor moments."""
from __future__ import annotations

import argparse
from fractions import Fraction as F
from math import comb, factorial
import json


def rational(text: str) -> F:
    try:
        return F(text)
    except (ValueError, ZeroDivisionError) as exc:
        raise argparse.ArgumentTypeError(f"invalid rational: {text}") from exc


def triple_bounds(lo: F, hi: F, terms: int) -> tuple[F, F]:
    """Enclose the reciprocal simplex integral for lo <= a <= hi, a <= b <= c."""
    if not (0 < lo <= hi <= F(1, 3)) or terms < 0:
        raise ValueError("need 0 < lo <= hi <= 1/3 and terms >= 0")
    left = (1 - 3*hi) / (1 - hi)
    right = (1 - 3*lo) / (1 - lo)
    total = F(0)
    harmonic = F(0)
    for d in range(1, terms + 1):
        if d % 2:
            harmonic += F(1, d)
        total += 2 * harmonic * (right**(d+1) - left**(d+1)) / (d+1)
    def geometric_tail(v):
        return 2 * v**(terms+2) / (1-v)
    return total, total + geometric_tail(right) - geometric_tail(left)


def positive_power_mean(n: int, k: int, base: F, width: F, degree: int) -> F:
    """Mean of (1 - 2*(base + width*Z))_+^degree on the shifted simplex."""
    if k == 0 or k == n:
        point = base if k == 0 else base + width
        return max(F(0), 1-2*point)**degree
    offset = 1 - 2*base
    endpoint = min(F(1), max(F(0), offset / (2*width)))
    if not endpoint:
        return F(0)
    norm = F(factorial(n-1), factorial(k-1) * factorial(n-k-1))
    integral = F(0)
    for r in range(degree + 1):
        factor = comb(degree, r) * offset**(degree-r) * (-2*width)**r
        for j in range(n-k):
            power = k + r + j
            integral += factor * (-1)**j * comb(n-k-1, j) * endpoint**power / power
    return norm * integral


def divisor_moment(n: int, degree: int, lo: F, hi: F) -> F:
    """Integral on the labelled box slice, in dt_1 ... dt_(n-1) coordinates."""
    if n < 2 or degree < 1 or not 0 <= lo <= hi <= 1:
        raise ValueError("need n >= 2, degree >= 1 and 0 <= lo <= hi <= 1")
    if n*lo >= 1 or n*hi <= 1:
        return F(0)
    integral = F(0)
    for flagged in range(n+1):
        width = 1 - n*lo - flagged*(hi-lo)
        if width <= 0:
            break
        volume = (-1)**flagged * comb(n, flagged) * width**(n-1) / factorial(n-1)
        for k in range(n+1):
            for overlap in range(max(0, k+flagged-n), min(k, flagged)+1):
                multiplicity = comb(flagged, overlap) * comb(n-flagged, k-overlap)
                base = k*lo + overlap*(hi-lo)
                mean = positive_power_mean(n, k, base, width, degree)
                integral += volume * (-1)**k * multiplicity * mean
    return integral


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    choices = parser.add_subparsers(dest="command", required=True)
    triple = choices.add_parser("triple", help="enclose the ordered three-factor reciprocal volume")
    triple.add_argument("lo", type=rational)
    triple.add_argument("--hi", type=rational, default=F(1, 3))
    triple.add_argument("--terms", type=int, default=52)
    moments = choices.add_parser("moments", help="integrate alternating subset kernels on a box slice")
    moments.add_argument("n", type=int, help="number of labelled factors")
    moments.add_argument("lo", type=rational)
    moments.add_argument("hi", type=rational)
    moments.add_argument("degrees", nargs="+", type=int)
    args = parser.parse_args()
    try:
        if args.command == "triple":
            a, b = triple_bounds(args.lo, args.hi, args.terms)
            result = {"lower": str(a), "upper": str(b)}
        else:
            result = {str(d): str(divisor_moment(args.n, d, args.lo, args.hi)) for d in args.degrees}
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
