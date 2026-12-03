#!/usr/bin/env python3
"""Check two-column spectral moment certificates with exact rational arithmetic."""
from __future__ import annotations

import argparse
from fractions import Fraction
import json


def rational(text: str) -> Fraction:
    try:
        return Fraction(text)
    except (ValueError, ZeroDivisionError) as error:
        raise argparse.ArgumentTypeError(f"invalid rational: {text}") from error


def entries(size):
    def parse(text):
        parts = text.split(",")
        if len(parts) != size:
            raise argparse.ArgumentTypeError(f"expected {size} comma-separated rational numbers")
        return tuple(rational(part.strip()) for part in parts)
    return parse


def det(a):
    return a[0] * a[2] - a[1] ** 2


def positive(a):
    return a[0] > 0 and det(a) > 0


def semidefinite(a):
    return a[0] >= 0 and a[2] >= 0 and det(a) >= 0


def sandwich(a, h):
    """Entries (00, 01, 11) of A H A for symmetric 2 x 2 inputs."""
    x, y, z = a
    u, v, w = h
    return (u*x*x + 2*v*x*y + w*y*y,
            u*x*y + v*(x*z + y*y) + w*y*z,
            u*y*y + 2*v*y*z + w*z*z)


def completion(q, m, g, s):
    if not positive(q):
        return {"certified": False, "reason": "Q must be positive definite"}
    if not positive(s):
        return {"certified": False, "reason": "this construction needs S positive definite"}
    difference = [x-y for x, y in zip(s, m)]
    if not semidefinite(difference):
        return {"certified": False, "reason": "S-M must be positive semidefinite"}
    inverse = [x/det(q) for x in (q[2], -q[1], q[0])]
    slack = [z-2*(x+y) for z,x,y in zip(g, sandwich(s, inverse), sandwich(difference, inverse))]
    return {"certified": semidefinite(slack), "slack": list(map(str, slack)),
            "slack_determinant": str(det(slack))}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    interval = commands.add_parser("interval", help="certify lambda_min(A) > threshold for an entrywise enclosure")
    for name in ("a", "b", "c"):
        interval.add_argument("--"+name, type=entries(2), required=True, metavar="LO,HI")
    interval.add_argument("--threshold", type=rational, required=True)
    moment = commands.add_parser("completion", help="certify a self-adjoint realization with prescribed positive-part Gram")
    for name in ("q", "m", "g", "s"):
        moment.add_argument("--"+name, type=entries(3), required=True, metavar="A00,A01,A11")
    args = parser.parse_args()
    if args.mode == "interval":
        if any(lo > hi for lo, hi in (args.a, args.b, args.c)):
            parser.error("each interval must satisfy LO <= HI")
        lower_a = args.a[0] - args.threshold
        lower_c = args.c[0] - args.threshold
        # If either diagonal can be nonpositive, strict positivity already fails.
        if lower_a <= 0 or lower_c <= 0:
            result = {"certified": False, "reason": "a shifted diagonal enclosure reaches zero or below"}
        else:
            margin = lower_a * lower_c - max(abs(x) for x in args.b) ** 2
            result = {"certified": margin > 0, "minimum_box_determinant": str(margin)}
    else:
        result = completion(args.q, args.m, args.g, args.s)
    print(json.dumps(result))
    return 0 if result["certified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
