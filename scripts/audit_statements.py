#!/usr/bin/env python3
"""Junk-value audit for Lean statements and proofs (Python standard library only).

Lean and Mathlib give total functions a value where the mathematics leaves them
undefined: a divergent `∑'` is 0, a non-multipliable `∏'` is 1, the integral of a
non-integrable function is 0, `deriv` of a non-differentiable function is 0,
`x / 0 = 0`, `Real.log 0 = 0`, `Real.sqrt (-1) = 0`, `(3 - 5 : ℕ) = 0`, the
`sSup` of an unbounded set of reals is 0, `(⊤ : ℝ≥0∞).toReal = 0`, and
`riemannZeta 1` is a finite constant. A frozen statement that leans on one of
these can be proved or refuted for reasons unrelated to the mathematics it was
meant to encode.

Example: the accepted refutation `Conjectures.Cuts.Refute3b538edaab3251e40f95b467`
of `L-goldbach-li-liu-spectral-norm-region` uses a divergent `∑'` (value 0) and an
L² bound over all `g` with no square-integrability hypothesis (`∫ ‖g‖² = 0` for
g(t) = t^(-1/2) on (0, δ), at every scale).

Rules V1 and V2 catch a related failure: a quantified variable with no admissible
value, e.g. `∃ x1, ∀ x2, x1 ≤ x2 → x2 ≤ 1000 → …` (take x1 = 1001) or
`10^15 ≤ x → x ≤ 10^10 → …`. Such a statement holds vacuously.

Usage:
  audit_statements.py text 'STATEMENT'          scan one statement
  audit_statements.py file PATH.lean [...]      scan theorem statements in files
  audit_statements.py toolkit [ROOT]           scan the toolkit's Lean modules and examples
  audit_statements.py proofs PATH.lean [...]    find junk-value lemmas in proofs
  audit_statements.py repo ROOT [--tasks T.json] [--catalogue C.json] [--details DIR] [--json OUT] [--md OUT]
      audit research/gaps.json and every Cut/Task/Refute file of a goldbach-proofs checkout
  audit_statements.py fetch --tasks T.json --out DIR
      save the public task record (with the frozen statement) of every listed task;
      the only command that uses the network

Exit status: 0, or 1 when `--fail-on high` is given and a HIGH finding exists.
The rules are heuristics: a finding means "check this by hand", not "this is wrong".
"""

import argparse
import ast
import json
import math
import re
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

HIGH, MEDIUM, LOW = "HIGH", "MEDIUM", "LOW"
SEVERITY_RANK = {HIGH: 0, MEDIUM: 1, LOW: 2}

RULES = {
    "J1": "Unguarded `∑'` (tsum): a divergent series has value 0.",
    "J1D": "`∑'` of a Dirichlet-type series in a free exponent: value 0 wherever it diverges.",
    "J2": "Unguarded `∏'` (tprod): a non-multipliable product has value 1.",
    "J2D": "`∏'` of an Euler-type product in a free complex exponent: value 1 wherever it fails to converge.",
    "J3": "Integral norm hypothesis on a quantified function with no integrability guard: "
          "for a non-integrable g the integral is 0, so the hypothesis holds at every scale.",
    "J3B": "Integral of a quantified function with no integrability guard: value 0 if not integrable.",
    "J4": "`deriv`/`fderiv`/`iteratedDeriv`: value 0 where the function is not differentiable.",
    "J4L": "`logDeriv` = f'/f: value 0 at zeros of f and where f is not differentiable.",
    "J5": "Value at a pole: `riemannZeta 1`, `LFunction` at s = 1 and `Gamma` at 0, -1, -2, ... are finite junk constants.",
    "J6": "Cast of a natural-number subtraction: `↑(a - b) = 0` when b > a.",
    "J7": "Cast of a natural-number division: `↑(a / b)` rounds down, and `a / 0 = 0`.",
    "J8": "Division or inverse by a term that can vanish (`x / 0 = 0`, `0⁻¹ = 0`).",
    "J9": "`Real.log`/`Real.sqrt`/real power of an argument that may be nonpositive "
          "(`log 0 = 0`, `log (-x) = log x`, `sqrt (-1) = 0`, negative bases use a cosine factor).",
    "J10": "`sSup`/`sInf`/`⨆`/`⨅`: value 0 on unbounded or empty sets of reals.",
    "J11": "`limUnder`/`lim`/`limsup`/`liminf`: junk value when the limit does not exist.",
    "J12": "`toReal`/`toNNReal`/`toNat`: `(⊤ : ℝ≥0∞).toReal = 0`, `(-3 : ℤ).toNat = 0`.",
    "J13": "`Classical.choose`/`Classical.epsilon` in a statement: the chosen value is unspecified.",
    "V1": "Existential threshold under a fixed cap: in `∃ x1, ∀ x2, x1 ≤ x2 → x2 ≤ C → …` "
          "the witness x1 = C + 1 empties the range, so the statement holds vacuously.",
    "V2": "Contradictory constant bounds on a quantified variable (`10^15 ≤ x → x ≤ 10^10 → …`): "
          "the range is empty, so the statement holds vacuously.",
    "P1": "A proof closes its statement by refuting one of the statement's own premises "
          "(vacuous closure): check whether the contradiction is mathematical or a junk value.",
}

PROOF_LEMMAS = {
    "tsum_eq_zero_of_not_summable": "J1", "tprod_eq_one_of_not_multipliable": "J2",
    "integral_undef": "J3", "intervalIntegral.integral_undef": "J3",
    "integral_non_aestronglyMeasurable": "J3", "setIntegral_undef": "J3",
    "deriv_zero_of_not_differentiableAt": "J4", "fderiv_zero_of_not_differentiableAt": "J4",
    "Real.sSup_of_not_bddAbove": "J10", "Real.iSup_of_not_bddAbove": "J10",
    "Real.sInf_of_not_bddBelow": "J10", "csSup_of_not_bddAbove": "J10",
    "Real.sSup_empty": "J10", "ENNReal.toReal_top": "J12", "riemannZeta_one": "J5",
    "Complex.Gamma_neg_nat_eq_zero": "J5", "Complex.Gamma_zero": "J5",
}

_LEMMA_RE = re.compile(r"(?<![\w.])(%s)(?![\w'])" % "|".join(
    re.escape(k) for k in sorted(PROOF_LEMMAS, key=len, reverse=True)))

GUARD_WORDS = ("Continuous", "Integrable", "IntegrableOn", "MemLp", "Memℒp",
               "IntervalIntegrable", "ContinuousOn", "Differentiable", "ContDiff",
               "ContDiffOn", "HasCompactSupport", "LocallyIntegrable")


_TOK_OUTSIDE = re.compile(r'/-|--|"')
_TOK_INSIDE = re.compile(r"/-|-/")


def strip_comments(src):
    """Remove `--` line comments and nested `/- -/` block comments. String literals
    are kept verbatim, so a `--` inside `"..."` is not a comment; the character
    literal `'"'` does not open a string."""
    out, i, depth, n = [], 0, 0, len(src)
    while i < n:
        m = (_TOK_INSIDE if depth else _TOK_OUTSIDE).search(src, i)
        if m is None:
            if not depth:
                out.append(src[i:])
            break
        if depth:
            depth += 1 if m.group(0) == "/-" else -1
            i = m.end()
            continue
        j = m.start()
        if m.group(0) == '"':
            if src[j - 1:j] == "'" and src[j + 1:j + 2] == "'":
                out.append(src[i:j + 1])
                i = j + 1
                continue
            k = j + 1
            while k < n and src[k] != '"':
                k += 2 if src[k] == "\\" else 1
            out.append(src[i:k + 1])
            i = k + 1
            continue
        out.append(src[i:j])
        if m.group(0) == "/-":
            depth, i = 1, m.end()
        else:
            k = src.find("\n", j)
            i = n if k < 0 else k
    return "".join(out)


def balanced_from(text, start, open_ch="(", close_ch=")"):
    depth = 0
    for j in range(start, len(text)):
        c = text[j]
        if c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return j
    return len(text) - 1


FUNC_BINDER = re.compile(
    r"(?:∀|(?<!fun )(?<!fun)\()\s*\(?\s*((?:[A-Za-z_][\w'₀-₉]*\s+)*[A-Za-z_][\w'₀-₉]*)\s*:\s*([^,()]*?→\s*[ℂℝ])\s*\)?")


def _in_fun_binders(text, i):
    """True if the binder group starting at `i` belongs to a `fun`/`λ` binder list."""
    k = i - 1
    while k >= 0:
        while k >= 0 and text[k] == " ":
            k -= 1
        if k >= 0 and text[k] == ")":
            depth = 0
            while k >= 0:
                if text[k] == ")":
                    depth += 1
                elif text[k] == "(":
                    depth -= 1
                    if depth == 0:
                        break
                k -= 1
            k -= 1
            continue
        return text[max(0, k - 2):k + 1] in ("fun",) or (k >= 0 and text[k] == "λ")
    return False


def function_variables(stmt):
    """Names bound by `∀` or by theorem binders to a type ending in `→ ℂ` or `→ ℝ`
    (binders of `fun` are local definitions and are skipped)."""
    names = set()
    for m in FUNC_BINDER.finditer(stmt):
        if stmt[m.start()] == "(" and _in_fun_binders(stmt, m.start()):
            continue
        if m.group(1).split()[0] in ("have", "let", "show", "fun"):
            continue
        for name in m.group(1).split():
            names.add(name)
    return names


def guarded(stmt, name):
    pat = re.compile(r"\b(?:%s)\b[^,→]{0,40}\b%s\b" % ("|".join(GUARD_WORDS), re.escape(name)))
    return bool(pat.search(stmt))


def integral_spans(stmt):
    """(start, end, body) for each `∫ ...` up to the closing bracket of its group."""
    spans = []
    for m in re.finditer(r"∫", stmt):
        depth, j = 0, m.start()
        while j < len(stmt):
            c = stmt[j]
            if c in "([{":
                depth += 1
            elif c in ")]}":
                if depth == 0:
                    break
                depth -= 1
            elif depth == 0 and c in "≤<=→∧∨" and j > m.start() + 2:
                break
            j += 1
        spans.append((m.start(), j, stmt[m.start():j]))
    return spans


def in_hypothesis(stmt, start, end):
    """Heuristic: the comparison containing this integral is followed by `→`."""
    tail = stmt[end:end + 120]
    m = re.match(r"\s*\)*\s*(≤|<|=)\s*", tail)
    if m:
        k = end + m.end()
        depth = 0
        while k < len(stmt):
            c = stmt[k]
            if c in "([{":
                depth += 1
            elif c in ")]}":
                if depth == 0:
                    break
                depth -= 1
            elif depth == 0 and c in "→,":
                return c == "→"
            k += 1
        return False
    m2 = re.match(r"\s*\)*\s*→", tail)
    return bool(m2)


# Recognize only simple, top-level declaration hypotheses. Quantified premises
# and comparisons in the conclusion are deliberately outside this heuristic.
_SIMPLE_NAME = r"[A-Za-z_][\w']*"
_DECL_PREFIX = re.compile(r"(?:(?:private\s+)?(?:theorem|lemma)\s+[^\s:(\[{]+\s*)?")
_NAMED_BINDER = re.compile(rf"({_SIMPLE_NAME}(?:\s+{_SIMPLE_NAME})*)\s*:\s*(.+)")
_DIRECT_ORDER = re.compile(rf"({_SIMPLE_NAME})\s*(≤|≥)\s*({_SIMPLE_NAME})")
_NAT_DIFFERENCE = re.compile(rf"({_SIMPLE_NAME})\s+-\s+({_SIMPLE_NAME})(?:\s*:\s*ℕ)?")
_LOCAL_BINDING = re.compile(r'\b(?:fun|let|have|match|by|if|do)\b|->|[∀∃λ∑∏∫⨆⨅→|"«]')


def _nat_sub_guards(stmt):
    """Return the conclusion offset and directly guarded (minuend, subtrahend) pairs."""
    start = _DECL_PREFIX.match(stmt).end()
    guards = set()
    naturals = set()
    bound_names = set()
    while start < len(stmt) and stmt[start] in "({[⦃":
        end = _close_of(stmt, start)
        binder = _NAMED_BINDER.fullmatch(stmt[start + 1:end].strip())
        if binder is None:
            return len(stmt), set()
        names, typ = binder.groups()
        names = set(names.split())
        if names & bound_names:
            return len(stmt), set()  # binder shadowing is outside this heuristic
        bound_names.update(names)
        if m := _DIRECT_ORDER.fullmatch(typ):
            left, op, right = m.groups()
            if {left, right} <= naturals:
                guards.add((right, left) if op == "≤" else (left, right))
        if typ in ("ℕ", "Nat"):
            naturals.update(names)
        start = end + 1
        while start < len(stmt) and stmt[start].isspace():
            start += 1
    if guards and stmt[start:start + 1] == ":" and not _LOCAL_BINDING.search(stmt, start + 1):
        return start, guards
    return len(stmt), set()


def scan_statement(stmt):
    """Return a list of findings (rule, severity, excerpt) for one statement."""
    s = strip_comments(stmt)
    flat = " ".join(s.split())
    findings = []

    def add(rule, sev, pos, width=90):
        a = max(0, pos - 20)
        findings.append({"rule": rule, "severity": sev, "excerpt": flat[a:a + width]})

    has_summable = "Summable" in flat or "HasSum" in flat
    for m in re.finditer(r"∑'|\btsum\b", flat):
        window = flat[m.start():m.start() + 160]
        dirichlet = re.search(r"\(\s*[\w↑]+\s*:\s*ℂ\s*\)\s*\^\s*\(?\s*[A-Za-z_]", window) or \
            re.search(r"\^\s*\(?-?\s*\(?[A-Za-z_][\w']*\s*[+\-]?", window) and "ℂ" in window
        if dirichlet and not has_summable:
            add("J1D", HIGH, m.start())
        else:
            add("J1", LOW if has_summable else MEDIUM, m.start())
    has_mult = "Multipliable" in flat or "HasProd" in flat
    for m in re.finditer(r"∏'|\btprod\b", flat):
        window = flat[m.start():m.start() + 200]
        euler = "ℂ" in window and re.search(r"\^\s*\(?\s*-?\s*\(?[A-Za-z_][\w']*", window)
        if euler and not has_mult:
            add("J2D", HIGH, m.start())
        else:
            add("J2", LOW if has_mult else MEDIUM, m.start())

    fvars = function_variables(flat)
    unguarded = {v for v in fvars if not guarded(flat, v)}
    for start, end, body in integral_spans(flat):
        used = {v for v in unguarded if re.search(r"(?<![\w'])%s(?![\w'])" % re.escape(v), body)}
        if not used:
            continue
        normish = "‖" in body or "^ 2" in body or "^ (2" in body or "abs" in body
        if normish and in_hypothesis(flat, start, end):
            add("J3", HIGH, start, 120)
        else:
            add("J3B", MEDIUM, start, 120)

    for m in re.finditer(r"\b(?:deriv|fderiv|iteratedDeriv|derivWithin)\b", flat):
        add("J4", MEDIUM, m.start())
    for m in re.finditer(r"\blogDeriv\b", flat):
        add("J4L", MEDIUM, m.start())
    guard_one = "≠ 1" in flat
    for m in re.finditer(r"\b(riemannZeta|LFunction|Gamma)\b\s*", flat):
        k = m.end()
        if m.group(1) == "LFunction":
            add("J5", LOW, m.start())
            continue
        if k < len(flat) and flat[k] == "(":
            arg = flat[k + 1:balanced_from(flat, k)]
        else:
            arg = re.match(r"[^\s()]*", flat[k:]).group(0)
        if re.fullmatch(r"[0-9./\s:ℂℝ()]*", arg) and arg.strip("() ") not in ("1", "0", "1 : ℂ"):
            continue
        variable = re.search(r"[A-Za-z_]", re.sub(r"Complex\.I|Real\.pi|ℂ|ℝ", "", arg))
        sev = MEDIUM if (m.group(1) == "riemannZeta" and variable and "+" in arg and not guard_one) else LOW
        add("J5", sev, m.start())

    conclusion_start, nat_guards = _nat_sub_guards(flat)

    def guarded_difference(operand, pos):
        return (pos > conclusion_start and
                (difference := _NAT_DIFFERENCE.fullmatch(_unwrap(operand))) is not None and
                difference.groups() in nat_guards)

    for m in re.finditer(r"↑\s*\(", flat):
        j = balanced_from(flat, m.end() - 1)
        inner = flat[m.end():j]
        if re.search(r":\s*[ℝℂℤℚ]", inner):
            continue  # an explicit ℝ/ℂ/ℤ/ℚ term inside: the subtraction is not in ℕ
        if re.search(r"\s-\s", "".join(c if d == 0 else " " for d, c in _depth_map(inner))):
            if not guarded_difference(inner, m.start()):
                add("J6", MEDIUM, m.start())
        elif re.search(r"\s/\s", "".join(c if d == 0 else " " for d, c in _depth_map(inner))):
            add("J7", LOW, m.start())
    for m in re.finditer(r":\s*ℕ\s*\)\s*:\s*[ℝℂℤ]", flat):
        k = m.start() - 1
        while k >= 0 and flat[k].isspace():
            k -= 1
        wrapped = k >= 0 and flat[k] == ")"
        if wrapped:
            k -= 1
        end = k + 1
        while k >= 0 and flat[k] not in "():":
            k -= 1
        if k < 0 or flat[k] != "(" or " - " not in flat[k + 1:end]:
            continue
        operand = flat[k + 1:end]
        if wrapped:
            j = k - 1
            while j >= 0 and flat[j].isspace():
                j -= 1
            if j < 0 or flat[j] != "(":
                continue
            k = j
        if not guarded_difference(operand, k):
            add("J6", MEDIUM, k)

    for m in re.finditer(r"(?:/|⁻¹)", flat):
        if m.group(0) == "/":
            after = flat[m.end():m.end() + 60]
            if re.match(r"\s*\(?\s*(?:Real\.log|\(?[\w↑.]+\s*-\s)", after) or \
                    re.match(r"\s*\(?\s*(?:DirichletCharacter\.)?LFunction", after) or \
                    re.match(r"\s*\(?\s*riemannZeta", after):
                add("J8", LOW, m.start())

    for m in re.finditer(r"\b(?:Real\.log|Real\.sqrt|Real\.logb)\s*\(", flat):
        j = balanced_from(flat, m.end() - 1)
        inner = flat[m.end():j]
        top = "".join(c if d == 0 else " " for d, c in _depth_map(inner))
        if re.search(r"\s-\s", top):
            add("J9", LOW, m.start())
    for m in re.finditer(r"\b(?:sSup|sInf|iSup|iInf)\b|⨆|⨅", flat):
        add("J10", MEDIUM, m.start())
    for m in re.finditer(r"\b(?:limUnder|Filter\.limsup|Filter\.liminf|limsup|liminf)\b|\blim\b", flat):
        add("J11", MEDIUM, m.start())
    for m in re.finditer(r"\.(?:toReal|toNNReal|toNat)\b|\b(?:ENNReal\.toReal|Int\.toNat)\b", flat):
        add("J12", LOW, m.start())
    for m in re.finditer(r"\bClassical\.(?:choose|epsilon)\b", flat):
        add("J13", LOW, m.start())
    findings += scan_ranges(flat)
    return findings


def _depth_map(text):
    depth = 0
    for c in text:
        if c in ")]}":
            depth -= 1
        yield depth, c
        if c in "([{":
            depth += 1


# ---------------------------------------------------------------------------
# Vacuous ranges (V1, V2). These are not junk values, but they do the same harm:
# a quantified variable has no admissible value, so the statement holds (or a
# premise is met) for no mathematical reason.

OPEN, CLOSE = "([{⟨⦃", ")]}⟩⦄"
_IDENT = re.compile(r"(?<![\w'.₀-₉])([A-Za-z_][\w'₀-₉]*)(?![\w'₀-₉.])")
_LET = re.compile(r"\blet\s+([A-Za-z_][\w'₀-₉]*)")
_INTERVAL = {"Icc": ("≤", "≤"), "Ico": ("≤", "<"), "Ioc": ("<", "≤"), "Ioo": ("<", "<"),
             "Ici": ("≤", None), "Ioi": ("<", None), "Iic": (None, "≤"), "Iio": (None, "<")}


def _close_of(s, i):
    depth = 0
    for j in range(i, len(s)):
        if s[j] in OPEN:
            depth += 1
        elif s[j] in CLOSE:
            depth -= 1
            if depth == 0:
                return j
    return len(s) - 1


def _unwrap(t):
    t = t.strip()
    while t[:1] in ("(", "⟨") and _close_of(t, 0) == len(t) - 1:
        t = t[1:-1].strip()
    return t


def _top_split(text, sep):
    """Split at depth-0 occurrences of the one-character separator `sep`."""
    parts, depth, cur = [], 0, 0
    for k, c in enumerate(text):
        if c in OPEN:
            depth += 1
        elif c in CLOSE:
            depth -= 1
        elif c == sep and depth == 0:
            parts.append(text[cur:k])
            cur = k + 1
    parts.append(text[cur:])
    return [p.strip() for p in parts]


def _has_cmp(t):
    return any(c in "≤<≥>∈" and d == 0 for d, c in _depth_map(t))


def const_value(expr, nat=False):
    """Exact value (a Fraction) of a closed numeral expression, or None.

    Casts such as `(10 : ℝ)` and `(15 : ℕ)` are folded first and the whole
    expression is then evaluated, so `(10 : ℝ) ^ (15 : ℕ)` is 10^15 (the `15` is an
    exponent, not a bound) and `(75 : ℝ) * (10 : ℝ) ^ (9 : ℕ)` is 75·10^9. With
    `nat=True`, subtraction truncates and division floors, as in ℕ; `x / 0 = 0`."""
    e = expr.replace("↑", "")
    e = re.sub(r":\s*[ℕℤℚℝ]\s*\)", ")", e)
    e = re.sub(r"(?<=\d)_(?=\d)", "", e)
    e = re.sub(r"(\d+(?:\.\d+)?)e(\d+)", r"(\1*10^\2)", e)
    if not re.fullmatch(r"[\d\s+\-*/().^]+", e) or not re.search(r"\d", e):
        return None
    try:
        return _eval_node(ast.parse(e.replace("^", "**").strip(), mode="eval").body, nat)
    except (SyntaxError, ValueError, OverflowError, ZeroDivisionError, RecursionError):
        return None


def _eval_node(n, nat):
    if isinstance(n, ast.Constant) and type(n.value) in (int, float):
        return Fraction(str(n.value)) if isinstance(n.value, float) else Fraction(n.value)
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
        v = _eval_node(n.operand, nat)
        return None if v is None else (-v if isinstance(n.op, ast.USub) else v)
    if not isinstance(n, ast.BinOp):
        return None
    a, b = _eval_node(n.left, nat), _eval_node(n.right, nat)
    if a is None or b is None:
        return None
    if isinstance(n.op, ast.Add):
        return a + b
    if isinstance(n.op, ast.Sub):
        return max(a - b, Fraction(0)) if nat else a - b
    if isinstance(n.op, ast.Mult):
        return a * b
    if isinstance(n.op, ast.Div):
        if b == 0:
            return Fraction(0)
        return Fraction(a // b) if nat else a / b
    if isinstance(n.op, ast.Pow):
        size = max(abs(a.numerator), a.denominator).bit_length()
        if b.denominator != 1 or abs(b) > 4096 or size * abs(b) > 200000 or (a == 0 and b < 0):
            return None
        return a ** int(b)
    return None


def _binder_at(s, i):
    """The `∀`/`∃` binder whose symbol is at s[i]: its kind, bound variables with
    types, hypothesis atoms carried by the binder itself (`∀ x ≥ a,`,
    `∀ x ∈ Set.Icc a b,`, `(_ : a ≤ x)`), and the span of its body."""
    j = i + 1 + (s[i + 1:i + 2] == "!")
    depth, k = 0, j
    while k < len(s):
        c = s[k]
        if c in OPEN:
            depth += 1
        elif c in CLOSE:
            depth -= 1
            if depth < 0:
                return None
        elif c == "," and depth == 0:
            break
        k += 1
    if k >= len(s):
        return None
    head, vars_, atoms = s[j:k].strip(), {}, []
    if head[:1] in "({⦃[":
        g = 0
        while g < len(head):
            if head[g] in "({⦃[":
                e = _close_of(head, g)
                names, sep, typ = head[g + 1:e].partition(":")
                if sep and _has_cmp(typ):
                    atoms.append(_unwrap(typ))
                elif sep:
                    for nm in names.split():
                        vars_[nm] = typ.strip()
                g = e
            g += 1
    else:
        m = re.match(r"^([\w'₀-₉]+(?:\s+[\w'₀-₉]+)*)\s*(≥|>|≤|<|∈)\s*(.+)$", head)
        if m:
            for nm in m.group(1).split():
                vars_[nm] = ""
                atoms.append(f"{nm} {m.group(2)} {m.group(3)}")
        else:
            names, _, typ = head.partition(":")
            for nm in names.split():
                vars_[nm] = typ.strip()
    depth, e = 0, k + 1
    while e < len(s):
        if s[e] in OPEN:
            depth += 1
        elif s[e] in CLOSE:
            depth -= 1
            if depth < 0:
                break
        e += 1
    return {"kind": s[i], "vars": vars_, "atoms": atoms, "start": i, "body": (k + 1, e)}


def _chain_atoms(s, B):
    """Hypotheses that constrain B's variables: the binder's own atoms, then the
    depth-0 `→` premises of its body (descending through directly nested `∀`)."""
    atoms = list(B["atoms"])
    b0, b1 = B["body"]
    body = s[b0:b1].lstrip()
    if body.startswith("∀"):
        inner = _binder_at(s, b0 + (len(s[b0:b1]) - len(body)))
        return atoms + (_chain_atoms(s, inner) if inner else [])
    parts = _top_split(s[b0:b1], "→")
    for p in parts[:-1]:
        if p.startswith(("∀", "∃", "fun ", "λ")):
            break
        atoms += [_unwrap(a) for a in _top_split(_unwrap(p), "∧")]
    return atoms


def _comparisons(atom):
    """Normalized `(lhs, op, rhs)` triples with op in {≤, <} for one atom."""
    m = re.match(r"^(.+?)\s*∈\s*(?:Set|Finset)\.(I[co][co]|I[co]i|Ii[co])\s+(.+)$", atom)
    if m and m.group(2) in _INTERVAL:
        lo_op, hi_op = _INTERVAL[m.group(2)]
        args = [a for a in _top_split(m.group(3).replace(" ", "\x00"), "\x00") if a]
        args = [a.replace("\x00", " ") for a in args]
        out, x = [], m.group(1)
        if lo_op and args:
            out.append((args[0], lo_op, x))
        if hi_op and args:
            out.append((x, hi_op, args[-1]))
        return out
    ops = [(k, c) for k, (d, c) in enumerate(_depth_map(atom)) if d == 0 and c in "≤<≥>"]
    if len(ops) != 1:
        return []
    k, c = ops[0]
    lhs, rhs = atom[:k].strip(), atom[k + 1:].strip()
    if c in "≥>":
        lhs, rhs, c = rhs, lhs, ("≤" if c == "≥" else "<")
    return [(lhs, c, rhs)]


def _var_name(side):
    t = _unwrap(side.replace("↑", ""))
    t = _unwrap(re.sub(r"\s*:\s*[^():]+$", "", t))
    return t if re.fullmatch(r"[A-Za-z_][\w'₀-₉]*", t) else None


def _bounds(atoms, v):
    lo, hi = [], []
    for a in atoms:
        for lhs, op, rhs in _comparisons(a):
            if _var_name(rhs) == v and _var_name(lhs) != v:
                lo.append((lhs, op == "<"))
            elif _var_name(lhs) == v and _var_name(rhs) != v:
                hi.append((rhs, op == "<"))
    return lo, hi


def _fmt_bound(v):
    """Format a Fraction without hitting Python's int_max_str_digits limit."""
    if max(v.numerator.bit_length(), v.denominator.bit_length()) <= 12000:
        return str(v)
    sign = "-" if v < 0 else ""
    return f"{sign}~2^{v.numerator.bit_length() - v.denominator.bit_length()}"


def _empty_range(lo, hi, typ):
    """True if constant lower and upper bounds leave no value of type `typ`."""
    integer, nat = typ in ("ℕ", "ℤ"), typ == "ℕ"
    L = H = None
    for e, strict in lo:
        v = const_value(e, nat)
        if v is None:
            continue
        key = (Fraction(math.floor(v) + 1 if strict else math.ceil(v)), False) if integer else (v, strict)
        if L is None or key[0] > L[0] or (key[0] == L[0] and key[1]):
            L = key
    for e, strict in hi:
        v = const_value(e, nat)
        if v is None:
            continue
        key = (Fraction(math.ceil(v) - 1 if strict else math.floor(v)), False) if integer else (v, strict)
        if H is None or key[0] < H[0] or (key[0] == H[0] and key[1]):
            H = key
    if L is None or H is None:
        return None
    if L[0] > H[0] or (L[0] == H[0] and (L[1] or H[1])):
        return L[0], H[0]
    return None


def _leading_binders_as_forall(flat):
    """`(x : ℝ) (h : 10 ≤ x) : P x` → `∀ (x : ℝ), 10 ≤ x → P x`, so theorem-level
    hypotheses are read like quantified ones."""
    t, groups, i = flat.strip(), [], 0
    while i < len(t) and t[i] in "({[⦃":
        j = _close_of(t, i)
        groups.append(t[i + 1:j])
        i = j + 1
        while i < len(t) and t[i] == " ":
            i += 1
    if not groups or not t.startswith(":", i) or t.startswith(":=", i):
        return flat
    vars_, hyps = [], []
    for g in groups:
        names, sep, typ = g.partition(":")
        if sep and _has_cmp(typ):
            hyps.append(f"({typ.strip()})")
        elif sep:
            vars_.append(f"({names.strip()} : {typ.strip()})")
    body = " → ".join(hyps + [t[i + 1:].strip()])
    return f"∀ {' '.join(vars_)}, {body}" if vars_ else body


def scan_ranges(flat):
    """V2: a quantified variable whose constant bounds contradict each other.
    V1: `∃ x1, ∀ x2, x1 ≤ x2 → x2 ≤ C → …` with C fixed before x1 is chosen:
    taking x1 > C empties the range."""
    s = _leading_binders_as_forall(flat)
    binders = [b for b in (_binder_at(s, i) for i, c in enumerate(s) if c in "∀∃") if b]
    findings = []

    def add(rule, pos, detail):
        a = max(0, pos - 10)
        findings.append({"rule": rule, "severity": HIGH, "excerpt": s[a:a + 110], "detail": detail})

    def in_scope(X, B):
        return X["body"][0] <= B["start"] < X["body"][1]

    def pure_chain(W, B):
        pos = W["body"][0]
        while pos < B["start"]:
            while pos < len(s) and s[pos] in " (":
                pos += 1
            if pos == B["start"]:
                return True
            if s[pos] not in "∀∃":
                return False
            X = _binder_at(s, pos)
            if X is None:
                return False
            pos = X["body"][0]
        return pos == B["start"]

    for B in binders:
        if B["kind"] != "∀":
            continue
        atoms = _chain_atoms(s, B)
        for v, typ in B["vars"].items():
            lo, hi = _bounds(atoms, v)
            if not lo or not hi:
                continue
            empty = _empty_range(lo, hi, typ.strip())
            if empty:
                add("V2", B["start"],
                    f"{v}: lower bound {_fmt_bound(empty[0])} > upper bound {_fmt_bound(empty[1])}")
                continue
            for e_lo, _ in lo:
                w = _var_name(e_lo)
                Ws = [W for W in binders if W["kind"] == "∃" and w in W["vars"] and in_scope(W, B)]
                if not w or not Ws:
                    continue
                W = max(Ws, key=lambda X: X["start"])
                if not pure_chain(W, B):
                    continue
                # The cap may use only names fixed before x1 is chosen: globals, or
                # variables of binders enclosing x1's binder (or x1's own binder).
                # Names bound later (a nested `∀ y`, a `let`) make the cap move.
                bound_at = {}
                for X in binders:
                    if in_scope(X, B) or X is B:
                        for nm in X["vars"]:
                            bound_at[nm] = max(bound_at.get(nm, -1), X["start"])
                local = {nm for X in binders for nm in X["vars"]} | set(_LET.findall(s))
                for e_hi, _ in hi:
                    ids = set(_IDENT.findall(e_hi))
                    if v in ids or w in ids:
                        continue
                    if const_value(e_hi) is not None or all(
                            x not in local or bound_at.get(x, len(s)) <= W["start"] for x in ids):
                        add("V1", W["start"],
                            f"∃ {w}, ∀ {v}, {w} ≤ {v} → {v} ≤ {' '.join(e_hi.split())[:40]}: "
                            f"taking {w} above the cap empties the range")
                        break
                else:
                    continue
                break
    return findings


# column 0 only (statement_end stops at the next column-0 line); attributes and
# modifiers may share the line: `@[simp] protected theorem foo`
THEOREM_RE = re.compile(r"(?m)^(?:@\[[^\]]*\][ \t]*)*(?:(?:private|protected|nonrec|noncomputable)[ \t]+)*"
                        r"(?:theorem|lemma)[ \t]+([^\s:(]+)")


def statements_in_file(src):
    """(name, statement text) for each theorem/lemma (text up to `:=`)."""
    s = strip_comments(src)
    out = []
    for m in THEOREM_RE.finditer(s):
        j = statement_end(s, m.end())
        if j < 0:
            continue
        out.append((m.group(1), s[m.end():j]))
    return out


def statement_end(s, start):
    """Index of the `:=` that ends a declaration header: the first one at bracket
    depth 0 that is followed by `by` or a line break (a `let ... :=` inside the
    statement is skipped); falls back to the first depth-0 `:=`, and that fallback ends
    the search at the next line starting in column 0 (a term-mode proof such as
    `theorem a : P := rfl` must not run into the next declaration)."""
    depth, first = 0, -1
    k, n = start, len(s)
    while k < n - 1:
        c = s[k]
        if c in "([{⟨":
            depth += 1
        elif c in ")]}⟩":
            depth -= 1
        elif c == "\n" and first >= 0 and not s[k + 1].isspace():
            return first
        elif depth == 0 and s.startswith(":=", k):
            rest = s[k + 2:k + 40].lstrip(" \t")
            if rest.startswith("by") or rest.startswith("\n") or rest == "":
                return k
            if first < 0:
                first = k
        k += 1
    return first


def cut_children(src):
    """For a Cut file: [(k, english plain statement or None, binder statement)]."""
    plain = {}
    for m in re.finditer(r"(?m)^--\s*child\s+(\d+)\s+en:\s*(.*)$", src):
        plain[int(m.group(1))] = m.group(2).strip()
    s = strip_comments(src)
    t = s.find("theorem Conjectures.Cuts.")
    if t < 0:
        return []
    out = []
    for m in re.finditer(r"\(h([₀-₉]+)\s*:", s[t:]):
        k = int(m.group(1).translate(str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")))
        a = t + m.start()
        b = balanced_from(s, a)
        out.append((k, plain.get(k), s[a + len(m.group(0)):b].strip()))
    return out


VACUOUS_NAME = re.compile(r"(premise|frozen|hypothes|assumption)\w*_(false|absurd|contra)|"
                          r"not_?(frozen|premise)|(premise|frozen)\w*_inconsistent", re.I)


def scan_proof(src, refutation=False):
    """Junk-value lemmas used in proofs, with a benign/review classification, plus
    lemmas that close a statement by refuting one of its own premises."""
    lines = strip_comments(src).split("\n")
    hits = []
    if not refutation:
        for i, line in enumerate(lines):
            m = re.match(r"\s*(?:private\s+)?(?:theorem|lemma)\s+([^\s:(]+)", line)
            if m and VACUOUS_NAME.search(m.group(1).split(".")[-1]):
                hits.append({"rule": "P1", "lemma": m.group(1), "line": i + 1, "kind": "review",
                             "excerpt": " ".join(line.split())[:140]})
    for i, line in enumerate(lines):
        for lemma in dict.fromkeys(m.group(1) for m in _LEMMA_RE.finditer(line)):
            ctx = "\n".join(lines[max(0, i - 4):i + 1])
            benign = bool(re.search(r"\bby_contra\b|\bby_cases\b|absurd|\.ne'|ne_of_gt|≠ 0", ctx))
            kind = "review" if refutation or not benign else "benign"
            hits.append({"rule": PROOF_LEMMAS[lemma], "lemma": lemma, "line": i + 1, "kind": kind,
                         "excerpt": " ".join(line.split())[:140]})
    return hits


def summarize(findings):
    c = Counter((f["rule"], f["severity"]) for f in findings)
    return {f"{r}/{s}": n for (r, s), n in sorted(c.items())}


def worst(findings):
    if not findings:
        return None
    return min(findings, key=lambda f: SEVERITY_RANK[f["severity"]])["severity"]


def cmd_text(args):
    stmt = args.statement if args.statement != "-" else sys.stdin.read()
    fs = scan_statement(stmt)
    for f in fs:
        detail = f"\n    {f['detail']}" if f.get("detail") else ""
        print(f"[{f['severity']}] {f['rule']}: {RULES[f['rule']]}\n    … {f['excerpt']}{detail}")
    return fs


def scan_files(paths):
    findings = []
    scanned = 0
    for p in paths:
        src = Path(p).read_text(encoding="utf-8", errors="replace")
        for name, stmt in statements_in_file(src):
            scanned += 1
            for finding in scan_statement(stmt):
                print(f"{p}:{name}: [{finding['severity']}] {finding['rule']} … {finding['excerpt']}")
                findings.append(finding)
    return findings, scanned


def cmd_file(args):
    findings, _ = scan_files(args.paths)
    return findings


def cmd_toolkit(args):
    root = Path(args.root)
    lean = root / "lean"
    examples = lean / "Examples.lean"
    paths = []
    for name in ("GoldbachCircleToolkit", "TwistedPrimeSumGRH"):
        modules = sorted(p for p in (lean / name).glob("*.lean") if p.is_file())
        if not modules:
            raise SystemExit(f"ERROR: toolkit mode needs Lean modules in {lean / name}")
        paths.extend(modules)
    if not examples.is_file():
        raise SystemExit(f"ERROR: toolkit mode needs {examples}")
    paths.append(examples)
    findings, scanned = scan_files(paths)
    if not scanned:
        raise SystemExit(f"ERROR: toolkit mode found no theorem or lemma statements under {lean}")
    print(f"Statements scanned: {scanned} ({len(paths)} files).")
    return findings


def cmd_proofs(args):
    allh = []
    for p in args.paths:
        src = Path(p).read_text(encoding="utf-8", errors="replace")
        for h in scan_proof(src, refutation="Refute" in Path(p).name):
            print(f"{p}:{h['line']}: [{h['kind']}] {h['lemma']} ({h['rule']}) … {h['excerpt']}")
            allh.append(h)
    return allh


DEFAULT_SITE = "https://www.movan.tech/goldbach"
_SAFE_ID = re.compile(r"[A-Za-z0-9._-]+")


def task_list(data):
    """Task entries of a `goldbach.py tasks` listing, given as `{"tasks": [...]}` or
    as a bare list. Entries without a string `id` are dropped."""
    tasks = data.get("tasks", []) if isinstance(data, dict) else data
    if not isinstance(tasks, list):
        return []
    return [t for t in tasks if isinstance(t, dict) and isinstance(t.get("id"), str)]


def safe_task_id(tid):
    """A task id usable as one file name: no path separators, not `.` or `..`."""
    return bool(_SAFE_ID.fullmatch(tid)) and tid not in (".", "..")


def cmd_fetch(args):
    """Save the public `/api/task?lemma=ID` record (frozen statement included) of
    every task in a `goldbach.py tasks` listing. This is the only command that uses
    the network. Files that already exist are kept, so a rerun resumes. Run one
    fetch at a time: it stops at the first HTTP 429 (rate limit)."""
    import time
    import urllib.error
    import urllib.parse
    import urllib.request
    site = args.site.rstrip("/")
    if urllib.parse.urlsplit(site).scheme not in ("http", "https"):
        raise SystemExit(f"--site must be an http(s) URL, got {args.site!r}")
    data = json.loads(Path(args.tasks).read_text(encoding="utf-8"))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    root = out.resolve()
    ids = []
    for t in task_list(data):
        tid = t["id"]
        if not safe_task_id(tid) or not (out / f"{tid}.json").resolve().is_relative_to(root):
            print(f"skipping task id {tid!r}: not a plain file name", file=sys.stderr)
            continue
        ids.append(tid)
    done = 0
    for tid in ids:
        dest = out / f"{tid}.json"
        if dest.exists():
            continue
        url = f"{site}/api/task?lemma={urllib.parse.quote(tid, safe='')}"
        req = urllib.request.Request(url, headers={"User-Agent": "audit_statements"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read()
            json.loads(body)
            dest.write_bytes(body)
            done += 1
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = e.headers.get("Retry-After") or "unknown"
                print(f"rate limited at {tid} (Retry-After: {wait}); stopping. "
                      f"Rerun later to resume.", file=sys.stderr)
                break
            print(f"{tid}: {e}", file=sys.stderr)
        except (OSError, ValueError) as e:
            print(f"{tid}: {e}", file=sys.stderr)
        time.sleep(args.delay)
    missing = sum(not (out / f"{t}.json").exists() for t in ids)
    print(f"fetched {done}; {len(ids) - missing} of {len(ids)} task records are in {out}")
    return []


def cmd_repo(args):
    root = Path(args.root)
    gaps_path = root / "research" / "gaps.json"
    conjectures = root / "lean" / "Conjectures"
    open_ids, plain_to_ids, plain_of = None, defaultdict(list), {}
    if args.tasks:
        data = json.loads(Path(args.tasks).read_text(encoding="utf-8"))
        tasks = task_list(data)
        open_ids = {t["id"] for t in tasks}
        for t in tasks:
            en = (t.get("plain_statement") or {}).get("en")
            if en:
                plain_to_ids[" ".join(en.split())].append(t["id"])
                plain_of[t["id"]] = " ".join(en.split())
    proved = {}
    if args.catalogue:
        cat = json.loads(Path(args.catalogue).read_text(encoding="utf-8"))
        proved = {g["id"]: g.get("proved") for g in cat.get("gaps", [])}
    details = {}
    if args.details:
        for p in sorted(Path(args.details).glob("*.json")):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except ValueError:
                continue
            if isinstance(d, dict) and d.get("id") and isinstance(d.get("statement"), str):
                details[d["id"]] = d["statement"]

    if not (gaps_path.is_file() or conjectures.is_dir() or details):
        raise SystemExit(
            "ERROR: repo mode expects an upstream goldbach-proofs checkout or saved --details records "
            f"(found neither research/gaps.json nor lean/Conjectures/ under {root}).\n"
            f"For goldbach-grh-circle-toolkit, run: python scripts/audit_statements.py toolkit {str(root)!r}"
        )

    records = []
    for tid, stmt in sorted(details.items()):
        records.append({"kind": "open-task", "id": tid, "source": "api/task", "plain": plain_of.get(tid),
                        "open": True, "proved": proved.get(tid), "findings": scan_statement(stmt)})
    if gaps_path.is_file():
        for g in json.loads(gaps_path.read_text(encoding="utf-8")).get("gaps", []):
            fs = scan_statement(g.get("statement", ""))
            # With --details, an open named task is reported once, from its exact record.
            is_open = (g["id"] in open_ids) if open_ids is not None else None
            if g["id"] in details:
                is_open = None
            records.append({"kind": "named", "id": g["id"], "source": "research/gaps.json",
                            "open": is_open,
                            "proved": proved.get(g["id"]), "findings": fs})
    cuts_dir = conjectures / "Cuts"
    proof_hits = []
    children = []
    for p in sorted(cuts_dir.glob("*.lean")):
        if p.name.startswith("Cut"):
            src = p.read_text(encoding="utf-8", errors="replace")
            for k, plain, stmt in cut_children(src):
                children.append((p.relative_to(root).as_posix(), k, plain, stmt))
    # A cut premise is matched to an open task through its English wording only when
    # that wording is unique among premises and among open tasks: generic wordings
    # ("Large range: for every x1 above 1, ...") are reused by many cuts.
    premise_text = Counter(" ".join(pl.split()) for _, _, pl, _ in children if pl)
    for rel, k, plain, stmt in children:
        key = " ".join(plain.split()) if plain else None
        cands = plain_to_ids.get(key, []) if key else []
        tid = cands[0] if len(cands) == 1 and premise_text[key] == 1 else None
        if details:
            is_open = None
        elif open_ids is None:
            is_open = None
        else:
            is_open = True if tid else (None if cands else False)
        records.append({"kind": "child", "id": tid, "source": f"{rel}#h{k}", "plain": plain,
                        "candidates": cands if not tid else [], "open": is_open,
                        "proved": proved.get(tid) if tid else None, "findings": scan_statement(stmt)})
    for p in sorted(cuts_dir.glob("*.lean")):
        if p.name.startswith(("Task", "Refute")):
            src = p.read_text(encoding="utf-8", errors="replace")
            rel = p.relative_to(root).as_posix()
            for name, stmt in statements_in_file(src):
                if name.startswith("Conjectures.Cuts."):
                    records.append({"kind": "refute" if p.name.startswith("Refute") else "task",
                                    "id": name, "source": rel, "open": False,
                                    "proved": True, "findings": scan_statement(stmt)})
            for h in scan_proof(src, refutation=p.name.startswith("Refute")):
                h["source"] = rel
                proof_hits.append(h)
    for p in sorted(conjectures.rglob("*.lean")):
        if p.parent == cuts_dir:
            continue
        src = p.read_text(encoding="utf-8", errors="replace")
        for h in scan_proof(src, refutation="Refute" in p.name):
            h["source"] = p.relative_to(root).as_posix()
            proof_hits.append(h)
    report = build_report(records, proof_hits)
    if args.json:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.md:
        Path(args.md).write_text(render_md(report), encoding="utf-8")
    print(render_md(report)[:4000])
    return [f for r in records for f in r["findings"]]


def build_report(records, proof_hits):
    by_rule = Counter()
    statements_with = Counter()
    for r in records:
        for f in r["findings"]:
            by_rule[(f["rule"], f["severity"])] += 1
        for rule in {f["rule"] for f in r["findings"]}:
            statements_with[rule] += 1
    flagged_open = [r for r in records if r.get("open") and r["findings"]
                    and worst(r["findings"]) in (HIGH, MEDIUM)]
    ambiguous = [r for r in records if r.get("candidates") and r["findings"]
                 and worst(r["findings"]) in (HIGH, MEDIUM)]
    high = [r for r in records if worst(r["findings"]) == HIGH]
    review = [h for h in proof_hits if h["kind"] == "review"]
    return {
        "statements_scanned": len(records),
        "statements_by_kind": dict(Counter(r["kind"] for r in records)),
        "findings_by_rule": {f"{a}/{b}": n for (a, b), n in sorted(by_rule.items())},
        "statements_with_rule": dict(sorted(statements_with.items())),
        "high": high,
        "open_flagged": flagged_open,
        "ambiguous_flagged": ambiguous,
        "proof_hits": proof_hits,
        "proof_review": review,
        "rules": RULES,
    }


def render_md(rep):
    L = ["# Junk-value audit", "",
         f"Statements scanned: {rep['statements_scanned']} ({rep['statements_by_kind']}).", "",
         "| Rule | Meaning | Statements |", "|---|---|---|"]
    for rule, text in RULES.items():
        L.append(f"| {rule} | {text} | {rep['statements_with_rule'].get(rule, 0)} |")
    L += ["", f"## HIGH findings ({len(rep['high'])})", ""]
    for r in rep["high"]:
        hs = [f for f in r["findings"] if f["severity"] == HIGH]
        L.append(f"- `{r['id'] or r['source']}` ({r['kind']}, open={r.get('open')}, "
                 f"proved={r.get('proved')}): " + "; ".join(f"{f['rule']} … `{f['excerpt']}`" for f in hs))
    L += ["", f"## Open tasks with MEDIUM or HIGH findings ({len(rep['open_flagged'])})", ""]
    for r in rep["open_flagged"][:200]:
        rules = sorted({f["rule"] for f in r["findings"] if f["severity"] in (HIGH, MEDIUM)})
        plain = (r.get("plain") or "")[:100].rstrip()
        L.append(f"- `{r['id']}` — {', '.join(rules)}" + (f" — {plain}" if plain else ""))
    amb = rep.get("ambiguous_flagged", [])
    if amb:
        L += ["", f"## Flagged cut premises with shared wording ({len(amb)})", "",
              "Other cut premises or other open tasks use the same English wording, so the "
              "task cannot be identified from it. Run `fetch` and pass `--details` to scan "
              "the exact frozen statements.", ""]
        for r in amb[:200]:
            rules = sorted({f["rule"] for f in r["findings"] if f["severity"] in (HIGH, MEDIUM)})
            L.append(f"- `{r['source']}` — {', '.join(rules)} — wording of {len(r['candidates'])} "
                     f"open task(s): {(r.get('plain') or '')[:80].rstrip()}")
    L += ["", f"## Proofs using junk-value lemmas ({len(rep['proof_hits'])}; "
          f"{len(rep['proof_review'])} need review)", ""]
    for h in rep["proof_review"]:
        L.append(f"- `{h['source']}:{h['line']}` {h['lemma']} ({h['rule']}) … `{h['excerpt']}`")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fail-on", choices=["high", "medium"], default=None)
    # Also accept `--fail-on` after the subcommand; SUPPRESS keeps an absent
    # subcommand option from overwriting the top-level value.
    gate = argparse.ArgumentParser(add_help=False)
    gate.add_argument("--fail-on", choices=["high", "medium"], default=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("text", parents=[gate]); t.add_argument("statement")
    f = sub.add_parser("file", parents=[gate]); f.add_argument("paths", nargs="+")
    k = sub.add_parser("toolkit", parents=[gate]); k.add_argument("root", nargs="?", default=".")
    p = sub.add_parser("proofs"); p.add_argument("paths", nargs="+")
    r = sub.add_parser("repo", parents=[gate]); r.add_argument("root")
    r.add_argument("--tasks"); r.add_argument("--catalogue"); r.add_argument("--json"); r.add_argument("--md")
    r.add_argument("--details", help="directory of task records saved by `fetch`")
    g = sub.add_parser("fetch"); g.add_argument("--tasks", required=True); g.add_argument("--out", required=True)
    g.add_argument("--site", default=DEFAULT_SITE); g.add_argument("--delay", type=float, default=1.0)
    args = ap.parse_args(argv)
    res = {"text": cmd_text, "file": cmd_file, "toolkit": cmd_toolkit,
           "proofs": cmd_proofs, "repo": cmd_repo,
           "fetch": cmd_fetch}[args.cmd](args)
    if args.fail_on and args.cmd != "proofs":
        bad = {HIGH} if args.fail_on == "high" else {HIGH, MEDIUM}
        if any(x.get("severity") in bad for x in res):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
