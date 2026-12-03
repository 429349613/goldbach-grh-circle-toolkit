#!/usr/bin/env python3
"""Generic multi-file Lean assembler: merges modular local .lean files into a single strict-LF file.

Strips the leading header (copyright comments and imports) from appended layer files,
hoists any imports the base file does not already declare to the top of the assembled
file, normalizes line endings to LF, and optionally checks a reference statement file's SHA-256.

Independently authored.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path


def _scan_header(text: str) -> tuple[list[str], int]:
    """Return (import lines, index of the first body line) for a Lean file header.

    The header may interleave blank lines, line comments starting with two
    dashes, block comments delimited by slash-star and star-slash (including
    nested blocks and doc comments), and import commands. Scanning stops at the
    first other token. A leading UTF-8 BOM is ignored.
    """
    lines = text.lstrip("\ufeff").splitlines()
    imports: list[str] = []
    i = 0
    depth = 0
    while i < len(lines):
        stripped = lines[i].strip()
        if depth > 0:
            depth += stripped.count("/-") - stripped.count("-/")
            if depth < 0:
                depth = 0
            i += 1
            continue
        if not stripped:
            i += 1
            continue
        if stripped.startswith("--"):
            i += 1
            continue
        if stripped.startswith("/-"):
            depth = 1 + stripped[2:].count("/-") - stripped[2:].count("-/")
            if depth < 0:
                depth = 0
            i += 1
            continue
        if stripped == "import" or stripped.startswith("import "):
            imports.append(" ".join(stripped.split()))
            i += 1
            continue
        break
    return imports, i


def strip_leading_imports(text: str) -> str:
    """Drop the BOM, leading comments, blank lines and import block from a layer file."""
    _, body_start = _scan_header(text)
    lines = text.lstrip("\ufeff").splitlines()
    return "\n".join(lines[body_start:]).strip("\n")


def normalize_lf(text: str) -> str:
    """Drop a leading BOM and convert CRLF/CR line endings to LF."""
    return text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def module_name_from_path(path: Path) -> str:
    """Derive the Lean module name from a file path (lean/<Module>.lean style)."""
    parts = list(path.with_suffix("").parts)
    if "lean" in parts:
        start = len(parts) - 1 - parts[::-1].index("lean")
        return ".".join(parts[start + 1 :])
    return path.stem


def local_module_names(paths: list[Path]) -> set[str]:
    """Every name under which the inlined files may be imported.

    The module name depends on the `-R` root the file was compiled with, which the
    path alone does not tell (`lean/work/MyBase.lean` is `MyBase` under
    `compile_fast`'s default root but `work.MyBase` under `lean/`). Every dotted
    suffix of the resolved path counts, so relative and absolute paths agree.
    """
    names = set()
    for path in paths:
        parts = path.resolve().with_suffix("").parts
        names.update(".".join(parts[i:]) for i in range(1, len(parts)))
    return names


def assemble(
    base_text: str,
    layer_texts: list[str],
    footer_text: str | None = None,
    local_modules: set[str] | None = None,
) -> str:
    """Assemble one base file, zero or more layer files and an optional footer.

    The base keeps its own header. All imports come first: the base's, then imports
    declared only by layers, hoisted in first-seen order -- except imports of modules
    that are themselves being inlined (those would duplicate declarations). The base's
    header comments (copyright, module docstring) follow the imports, because upstream
    `local_check_proof` ends the import header at the first non-import line and refuses
    any later `import`. Layer bodies keep their original order.
    """
    inlined = local_modules or set()
    base = normalize_lf(base_text)
    base_lines = base.splitlines()
    base_imports, body_start = _scan_header(base)
    seen = set(base_imports)
    hoisted: list[str] = []

    body_chunks: list[str] = ["\n".join(base_lines[body_start:]).strip("\n")]
    for layer_text in layer_texts:
        layer = normalize_lf(layer_text)
        imports, layer_start = _scan_header(layer)
        for imp in imports:
            module = imp.split(None, 1)[1] if " " in imp else imp
            if imp in seen or module in inlined:
                continue
            seen.add(imp)
            hoisted.append(imp)
        body_chunks.append("\n".join(layer.splitlines()[layer_start:]).strip("\n"))

    # ponytail: a block-comment line spelled exactly like a base import would move up too
    base_import_set = set(base_imports)
    comments = "\n".join(ln for ln in base_lines[:body_start]
                         if " ".join(ln.split()) not in base_import_set).strip("\n")
    chunks = ["\n".join(base_imports + hoisted), comments] + [chunk for chunk in body_chunks if chunk]
    if footer_text is not None:
        chunks.append(normalize_lf(footer_text).strip("\n"))
    return "\n\n".join(chunk for chunk in chunks if chunk) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Assemble layered .lean modules into a single LF-clean file")
    ap.add_argument("--base", required=True, type=Path, help="First .lean file (keeps its imports)")
    ap.add_argument("--layers", nargs="*", type=Path, default=[], help="Additional .lean files (leading imports stripped)")
    ap.add_argument("--footer", type=Path, default=None, help="Optional trailing Lean snippet (e.g., final theorem wrapper)")
    ap.add_argument("--out", required=True, type=Path, help="Output .lean file path")
    ap.add_argument("--check-stmt-file", type=Path,
                    help="Reference statement file to hash with --expected-sha256. "
                         "Use checklemma to verify the assembled module against the target statement.")
    ap.add_argument("--expected-sha256", help="Expected SHA-256 of --check-stmt-file only (UTF-8, LF)")
    args = ap.parse_args()

    if (args.check_stmt_file is None) != (args.expected_sha256 is None):
        ap.error("--check-stmt-file and --expected-sha256 must be used together")
    if args.check_stmt_file is not None:
        stmt_text = args.check_stmt_file.read_text(encoding="utf-8").replace("\r\n", "\n")
        actual = hashlib.sha256(stmt_text.encode("utf-8")).hexdigest()
        if actual != args.expected_sha256.lower():
            raise SystemExit(f"Statement SHA-256 mismatch: expected {args.expected_sha256}, got {actual}")
        print(f"Statement SHA-256 verified: {actual} (reference file only). "
              "Use checklemma to verify the assembled module against the target statement.")

    all_paths = [args.base, *args.layers]
    merged = assemble(
        args.base.read_text(encoding="utf-8"),
        [layer.read_text(encoding="utf-8") for layer in args.layers],
        args.footer.read_text(encoding="utf-8") if args.footer else None,
        local_modules=local_module_names(all_paths),
    )
    raw = merged.encode("utf-8")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(raw)
    print(f"Wrote {args.out} ({len(merged.splitlines()):,d} lines, {len(raw):,d} bytes, strict LF)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
