#!/usr/bin/env python3
"""Inline the community imports of a Lean file into one Mathlib-only file.

Desk submissions may import at most 16 community modules (transitive closure). When a
proof needs more, people inline module sources by hand. This tool does it mechanically:

* it follows every non-kept `import` of the input recursively inside `--src` (the `lean/`
  directory of goldbach-proofs) and emits the module bodies in dependency order;
* each body is wrapped in `section` / `end`, so its `open`, `variable` and `set_option`
  commands stay local; sections left open at the end of a module (for example a leading
  `noncomputable section`) are closed;
* `private` declarations whose short name occurs in several inlined modules are renamed
  per module, because after inlining they share one file;
* kept imports (default `Mathlib`) are hoisted to the header.

Run `scripts/prune_decls.py` on the result to drop what the root theorem does not use.

Usage:
  python scripts/inline_imports.py Delivery.lean --src <goldbach-proofs>/lean -o Flat.lean
  python scripts/inline_imports.py Delivery.lean --src <goldbach-proofs>/lean --keep Mathlib --keep Main -o Flat.lean

Independently authored for goldbach-grh-circle-toolkit.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

IMPORT = re.compile(r"^import\s+(\S+)\s*$")
OPENER = re.compile(r"^(?:noncomputable\s+)?(?:section|namespace|mutual)\b")
CLOSER = re.compile(r"^end\b")
PRIVATE = re.compile(r"\bprivate\s+(?:noncomputable\s+)?(?:theorem|lemma|def|abbrev|instance|structure|inductive)\s+([^\s(:{\[]+)")


def split_header(text: str) -> tuple[list[str], str]:
    """Return (imported modules, body) — the header is everything up to the last `import` line."""
    lines = text.replace("\r\n", "\n").split("\n")
    last = max((i for i, ln in enumerate(lines) if IMPORT.match(ln)), default=-1)
    mods = [IMPORT.match(ln).group(1) for ln in lines[: last + 1] if IMPORT.match(ln)]
    return mods, "\n".join(lines[last + 1:])


def open_scopes(body: str) -> int:
    """Number of `section`/`namespace`/`mutual` scopes still open at the end of `body`."""
    depth = 0
    for ln in body.split("\n"):
        if OPENER.match(ln):
            depth += 1
        elif CLOSER.match(ln) and depth:
            depth -= 1
    return depth


def kept(mod: str, keep: list[str]) -> bool:
    return any(mod == k or mod.startswith(k + ".") for k in keep)


def collect(roots: list[str], src: Path, keep: list[str]) -> tuple[list[str], dict[str, str], set[str]]:
    """Dependency-ordered inlined modules, their bodies, and the kept imports they need."""
    order: list[str] = []
    bodies: dict[str, str] = {}
    hoisted: set[str] = set()
    state: dict[str, int] = {}

    def visit(mod: str) -> None:
        if kept(mod, keep):
            hoisted.add(mod)
            return
        if state.get(mod) == 2:
            return
        if state.get(mod) == 1:
            raise SystemExit(f"import cycle through {mod}")
        path = src / (mod.replace(".", "/") + ".lean")
        if not path.exists():
            raise SystemExit(f"module source not found: {path} (add its prefix with --keep?)")
        state[mod] = 1
        deps, body = split_header(path.read_text(encoding="utf-8"))
        for d in deps:
            visit(d)
        state[mod] = 2
        order.append(mod)
        bodies[mod] = body

    for r in roots:
        visit(r)
    return order, bodies, hoisted


def rename_shared_privates(order: list[str], bodies: dict[str, str]) -> int:
    owners: dict[str, list[str]] = {}
    for m in order:
        for name in set(PRIVATE.findall(bodies[m])):
            owners.setdefault(name.rsplit(".", 1)[-1], []).append(m)
    renamed = 0
    for short, mods in owners.items():
        if len(mods) < 2:
            continue
        for k, m in enumerate(mods):
            # ponytail: word-boundary rename inside the module; the recompile catches a clash with a same-named local
            bodies[m] = re.sub(rf"(?<![\w.']){re.escape(short)}(?![\w'])", f"{short}_m{k}", bodies[m])
            renamed += 1
    return renamed


def flatten(text: str, src: Path, keep: list[str]) -> str:
    roots, main_body = split_header(text)
    order, bodies, hoisted = collect(roots, src, keep)
    rename_shared_privates(order, bodies)
    parts = [f"import {m}" for m in sorted(hoisted)]
    for m in order:
        body = bodies[m].strip("\n")
        tail = ["end"] * open_scopes(body)
        parts.append("\n".join([f"\n-- inlined module {m}", "section", body, *tail, "end"]))
    parts.append(main_body.strip("\n") + "\n")
    return "\n".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser(description="Inline community imports into one Mathlib-only Lean file")
    ap.add_argument("file", type=Path)
    ap.add_argument("--src", type=Path, required=True, help="source root of the modules, e.g. <goldbach-proofs>/lean")
    ap.add_argument("--keep", action="append", default=None, help="module prefix left as an import (default Mathlib)")
    ap.add_argument("-o", "--out", type=Path, required=True)
    args = ap.parse_args()
    keep = args.keep or ["Mathlib"]
    text = args.file.read_text(encoding="utf-8")
    out = flatten(text, args.src.resolve(), keep)
    args.out.write_text(out, encoding="utf-8", newline="\n")
    roots, _ = split_header(text)
    order, _, hoisted = collect(roots, args.src.resolve(), keep)
    print(f"inlined {len(order)} modules; imports left: {sorted(hoisted)}; bytes {len(out.encode())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
