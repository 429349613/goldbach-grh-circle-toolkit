#!/usr/bin/env python3
"""Construct fixed-size alphabets with exact prescribed integer inclusion counts."""
from __future__ import annotations

import argparse
from bisect import bisect_right
from itertools import accumulate
import json


def alphabet_cover(weights: list[int], size: int) -> tuple[int, list[tuple[list[int], int]]]:
    """Return the total number of boxes and the boxes grouped by multiplicity."""
    if size <= 0 or any(w < 0 for w in weights):
        raise ValueError("size must be positive and every inclusion count nonnegative")
    boxes, remainder = divmod(sum(weights), size)
    if remainder or any(w > boxes for w in weights):
        raise ValueError("the total must equal size * L and each count must be at most L")
    if boxes == 0:
        return 0, []
    ends = list(accumulate(weights))
    # Half-open ownership intervals are constant between these breakpoints
    # for every translate offset + j*boxes. This avoids looping over boxes.
    cuts = sorted({end % boxes for end in ends} | {0, boxes})
    runs = []
    for start, stop in zip(cuts, cuts[1:]):
        labels = [bisect_right(ends, start + j*boxes) for j in range(size)]
        runs.append((labels, stop-start))
    return boxes, runs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=int, nargs="+", help="inclusion counts for labels 0, 1, ...")
    parser.add_argument("--size", type=int, default=2, help="distinct labels per alphabet (default: 2)")
    args = parser.parse_args()
    try:
        boxes, runs = alphabet_cover(args.weights, args.size)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps({"boxes": boxes, "size": args.size, "runs": [
        {"labels": labels, "multiplicity": count} for labels, count in runs
    ]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
