#!/usr/bin/env python3
"""Shrink a single-file Lean delivery without changing what it proves.

Three mechanical steps, then a recompile that checks every root keeps its type hash and
axioms (the check of `prune_decls.py`):

1. strip comments and doc comments, trailing blanks and empty lines;
2. give the file's own theorems short names (`zq0`, `zq1`, ...). A name is renamed only if
   it is a theorem that owns its source block alone, is not a root and is not mentioned in
   a root block or a root's type, is at least 5 characters, is the last component of
   exactly one declaration of the file, and is not the last component of any outside
   constant the file uses (so dot notation on Mathlib names is never touched);
3. for outside constants written fully qualified (`Finset.sum_le_sum`), add one
   `open Finset renaming sum_le_sum->yq0` line per namespace and use the short name,
   when that saves bytes.

Run `prune_decls.py` first; minifying dead code is wasted effort.

Usage:
  python scripts/minify_lean.py IN.lean --root Foo.main --project <goldbach-proofs>/lean -o OUT.lean

Independently authored for goldbach-grh-circle-toolkit.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lean_project import find_exe, lake_lean_path, project_env  # noqa: E402
from prune_decls import block_text, dump, owner_map  # noqa: E402

IMPORT = re.compile(r"^import\s+\S+\s*$")


def strip_comments(src: str) -> str:
    """Drop `--` and (nested) `/- -/` comments outside string literals, then blank lines."""
    out, i, n = [], 0, len(src)
    while i < n:
        if src.startswith('"', i):  # string literal: copy through the closing quote
            j = i + 1
            while j < n and src[j] != '"':
                j += 2 if src[j] == "\\" else 1
            out.append(src[i:j + 1])
            i = j + 1
        elif src.startswith("/-", i):
            depth, i = 1, i + 2
            while i < n and depth:
                if src.startswith("/-", i):
                    depth, i = depth + 1, i + 2
                elif src.startswith("-/", i):
                    depth, i = depth - 1, i + 2
                else:
                    i += 1
        elif src.startswith("--", i):
            while i < n and src[i] != "\n":
                i += 1
        else:
            out.append(src[i])
            i += 1
    lines = [ln.rstrip() for ln in "".join(out).split("\n")]
    return "\n".join(ln for ln in lines if ln) + "\n"


KEYWORDS = set("""at by calc do else end export fun have if in instance let match namespace open
section show suffices then theorem lemma def where with from mutual universe variable structure
class inductive abbrev example deriving private protected noncomputable partial unsafe set_option
attribute import omit include""".split())
COMMAND_LINE = re.compile(r"^\s*(open|namespace|section|end|export|attribute|universe|variable|import)\b")
IDENT = re.compile(r"[A-Za-z_][\w']*")


def token_re(name: str) -> re.Pattern:
    # not inside a longer dotted name on either side: `Nat.Prime` must not match in `Nat.Prime.two_le`
    return re.compile(rf"(?<![\w'.]){re.escape(name)}(?![\w'.])")


def sub_outside_commands(pattern: re.Pattern, repl: str, text: str) -> str:
    """Substitute on every line except `open`/`namespace`/`end`/... command lines."""
    return "\n".join(ln if COMMAND_LINE.match(ln) else pattern.sub(repl, ln) for ln in text.split("\n"))


def short_names(prefix: str, taken: set[str]):
    k = 0
    while True:
        name = f"{prefix}{k:x}"
        k += 1
        if name not in taken:
            yield name


def rename_own(src: str, recs: list[dict], roots: list[str], keep_names: set[str] = frozenset()) -> str:
    """Shorten the file's own theorem names.

    Only theorems that own their block alone: Lean derives names from structures, inductives
    and defs (`toFoo`, `Foo.mk`, `foo.eq_1`, inherited fields), which a text rename cannot
    follow. A `Prop` structure's parent projection `toFoo` is a theorem whose range is the
    whole structure block, hence the "alone".
    """
    module = {r["n"] for r in recs}
    owner, _ = owner_map(recs)
    sharing = Counter(tuple(r["r"]) for r in recs if r["r"])
    own = [r["n"] for r in recs
           if r["r"] and r.get("k", "thm") == "thm" and owner.get(r["n"]) == tuple(r["r"])
           and sharing[tuple(r["r"])] == 1 and not any(m.startswith(r["n"] + ".") for m in module)]
    outside = {d.rsplit(".", 1)[-1] for r in recs for d in r["d"] if d not in module}
    last = Counter(n.rsplit(".", 1)[-1] for n in module)
    # roots keep their names, and so does everything named in a root's type (else its hash changes)
    by_name = {r["n"]: r for r in recs}
    protected = {c for x in roots for c in x.split(".")} | set(keep_names)
    protected |= {c for x in roots for t in by_name.get(x, {}).get("t", []) for c in t.split(".")}
    taken = set(re.findall(r"[\w']+", src))
    fresh = short_names("zq", taken)
    for n in own:
        s = n.rsplit(".", 1)[-1]
        if len(s) < 5 or last[s] != 1 or s in outside or s in protected or s in KEYWORDS or not IDENT.fullmatch(s):
            continue
        src = sub_outside_commands(re.compile(rf"(?<![\w']){re.escape(s)}(?![\w'])"), next(fresh), src)
    return src


def alias_outside(src: str, recs: list[dict]) -> str:
    module = {r["n"] for r in recs}
    used = {d for r in recs for d in r["d"]} - module
    head_end = max((i for i, ln in enumerate(src.split("\n")) if IMPORT.match(ln)), default=-1) + 1
    lines = src.split("\n")
    header, body = lines[:head_end], "\n".join(lines[head_end:])
    taken = set(re.findall(r"[\w']+", src))
    fresh = short_names("yq", taken)
    groups: dict[str, list[str]] = defaultdict(list)
    for full in sorted(used, key=len, reverse=True):
        ns, _, last = full.rpartition(".")
        if not ns or last in KEYWORDS or not all(IDENT.fullmatch(c) and c not in KEYWORDS for c in full.split(".")):
            continue
        pat = token_re(full)
        hits = sum(len(pat.findall(ln)) for ln in body.split("\n") if not COMMAND_LINE.match(ln))
        alias = f"yq{len(groups)}"  # length estimate only
        if hits and hits * (len(full) - len(alias)) > len(last) + len(alias) + 4:
            new = next(fresh)
            body = sub_outside_commands(pat, new, body)
            groups[ns].append(f"{last}->{new}")
    opens = [f"open {ns} renaming {','.join(pairs)}" for ns, pairs in sorted(groups.items())]
    return "\n".join(header + opens + [body])


def minify(src: str, recs: list[dict], roots: list[str]) -> str:
    """All three steps, leaving the root declarations' source byte for byte as it was.

    The desk compares the frozen statement textually, so root blocks are masked out of every
    rewrite, and names they mention are never renamed.
    """
    owner, _ = owner_map(recs)
    lines = src.split("\n")
    starts = [0]
    for ln in lines:
        starts.append(starts[-1] + len(ln) + 1)
    frozen: list[str] = []
    masked = src
    for b in sorted({owner[x] for x in roots}, reverse=True):
        a, e = starts[b[0] - 1] + b[1], starts[b[2] - 1] + b[3]
        frozen.insert(0, block_text(lines, b))
        masked = masked[:a] + "\x00ROOT\x00" + masked[e:]
    keep_names = {t for f in frozen for tok in re.findall(r"[\w'.]+", f) for t in tok.split(".")}
    out = alias_outside(rename_own(strip_comments(masked), recs, roots, keep_names), recs)
    for f in frozen:
        out = out.replace("\x00ROOT\x00", f, 1)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Strip comments and shorten names in a Lean delivery file")
    ap.add_argument("file", type=Path)
    ap.add_argument("--root", action="append", required=True)
    ap.add_argument("--project", type=Path, required=True)
    ap.add_argument("-L", "--lib-dir", type=Path, action="append", default=[])
    ap.add_argument("-o", "--out", type=Path, required=True)
    ap.add_argument("--work", type=Path, default=None)
    ap.add_argument("--elan-home", type=Path, default=Path(os.environ["ELAN_HOME"]) if "ELAN_HOME" in os.environ else None)
    args = ap.parse_args()

    project = args.project.resolve()
    env = project_env(project, args.elan_home)
    base = lake_lean_path(project, env, find_exe("lake", args.elan_home), None)
    lean = find_exe("lean", args.elan_home)
    src = args.file.read_text(encoding="utf-8").replace("\r\n", "\n")

    with tempfile.TemporaryDirectory(prefix="minify_") as tmp:
        work = args.work.resolve() if args.work else Path(tmp)
        work.mkdir(parents=True, exist_ok=True)
        env["LEAN_PATH"] = os.pathsep.join([str(work)] + [str(p.resolve()) for p in args.lib_dir] + [base])
        recs = dump(src, lean, env, work)
        before = {r["n"]: r for r in recs}
        small = minify(src, recs, args.root)
        (work / "minified.lean").write_text(small, encoding="utf-8", newline="\n")
        print(f"bytes {len(src.encode())} -> {len(small.encode())}; recompiling", flush=True)
        after = {r["n"]: r for r in dump(small, lean, env, work)}
        for x in args.root:
            if x not in after or after[x]["h"] != before[x]["h"] or after[x]["ax"] != before[x]["ax"]:
                raise SystemExit(f"check failed for root {x}")

    args.out.write_text(small, encoding="utf-8", newline="\n")
    b0, b1 = len(src.encode()), len(small.encode())
    print(f"bytes {b0} -> {b1} ({100 * b1 / max(b0, 1):.1f}%); roots unchanged: {', '.join(args.root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
