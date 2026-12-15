"""Advisory checker for new identifiers (issue #1045, phase 1).

New variables, functions, classes and parameters should use professional
English names. Existing Vietnamese identifiers are not renamed in bulk:
that migration happens in small, reviewed batches because names can be
pinned by Python/Rust parity tests, golden files, API/JSON keys and the
database schema (see docs/quy-uoc-ten-tieng-anh.md).

This tool only reports; it never rewrites code. By default it exits 0
even when it finds something (advisory mode for legacy files). Pass
``--strict`` in a batch that is supposed to be fully English.

Usage:
    python -X utf8 scripts/check_new_identifiers.py path/to/file.py [...]
    python -X utf8 scripts/check_new_identifiers.py --base HEAD~1 file.py
    python -X utf8 scripts/check_new_identifiers.py --strict --allow vbdlis_id file.py

With ``--base <git-ref>`` only identifiers that did not exist in that
revision of each file are checked, so touching a legacy file does not
re-report every old name. User-facing strings and comments are not
identifiers and are never flagged here; Vietnamese display text stays
Vietnamese.
"""
from __future__ import annotations

import argparse
import ast
import re
import subprocess
import sys
from pathlib import Path

# Unaccented Vietnamese domain tokens that are not ordinary English words.
# Ambiguous short tokens (``ban``, ``so``, ``to``, ``do`` ...) are only
# matched as phrases below, to avoid flagging plain English names.
VIETNAMESE_TOKENS = frozenset({
    "thua", "thon", "phuong", "huyen", "dia", "chinh", "dkdd",
    "vbdlis", "xuat", "nhap", "kiem", "duyet", "lieu", "danh", "sach",
    "nguoi", "khau", "dang", "dai", "quyen", "huu", "gcn", "cccd",
    "thue", "bien", "nhan", "giao", "xoa", "sua", "nhat",
})

# Multi-token phrases whose parts are ambiguous on their own.
VIETNAMESE_PHRASES = (
    ("ban", "do"),      # ban_do = map
    ("ho", "so"),       # ho_so = dossier / record
    ("tai", "lieu"),    # tai_lieu = document
    ("chu", "so"),      # chu_so_huu = owner
    ("mat", "khau"),    # mat_khau = password
    ("dang", "ky"),     # dang_ky = register
    ("dat", "dai"),     # dat_dai = land
    ("to", "thua"),     # to_thua = sheet/parcel
    ("dia", "ban"),     # dia_ban = locality
    ("dia", "chinh"),   # dia_chinh = cadastral
    ("trang", "thai"),  # trang_thai = status
    ("cap", "nhat"),    # cap_nhat = update
    ("xu", "ly"),       # xu_ly = process
    ("sap", "xep"),     # sap_xep = sort
    ("tim", "kiem"),    # tim_kiem = search
)

_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def split_identifier(name: str) -> list[str]:
    """Split a snake_case / PascalCase / camelCase name into lower tokens."""
    tokens: list[str] = []
    for part in name.strip("_").split("_"):
        if part:
            tokens.extend(t.lower() for t in _CAMEL.split(part) if t)
    return tokens


def flag_reason(name: str) -> str | None:
    """Return why ``name`` looks Vietnamese, or None if it looks English."""
    if not name.isascii():
        return "identifier contains non-ASCII (diacritic) characters"
    tokens = split_identifier(name)
    for token in tokens:
        if token in VIETNAMESE_TOKENS:
            return f"Vietnamese token {token!r}"
    for phrase in VIETNAMESE_PHRASES:
        width = len(phrase)
        if any(tuple(tokens[i:i + width]) == phrase
               for i in range(len(tokens) - width + 1)):
            return f"Vietnamese phrase {'_'.join(phrase)!r}"
    return None


def defined_identifiers(source: str) -> set[str]:
    """Names defined in Python source: defs, classes, params, assignments.

    String literals and comments are ignored by construction (AST), so
    Vietnamese user-facing text never triggers the checker.
    """
    names: set[str] = set()
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, ast.alias) and node.asname:
            names.add(node.asname)
    return names


def check_source(source: str, allow: frozenset[str] = frozenset()) -> list[tuple[str, str]]:
    """Return sorted (name, reason) pairs for flagged identifiers."""
    flagged = []
    for name in sorted(defined_identifiers(source)):
        if name in allow:
            continue
        reason = flag_reason(name)
        if reason:
            flagged.append((name, reason))
    return flagged


def check_new_identifiers(old_source: str, new_source: str,
                          allow: frozenset[str] = frozenset()) -> list[tuple[str, str]]:
    """Flag only identifiers introduced between two revisions of a file."""
    introduced = defined_identifiers(new_source) - defined_identifiers(old_source)
    flagged = []
    for name in sorted(introduced):
        if name in allow:
            continue
        reason = flag_reason(name)
        if reason:
            flagged.append((name, reason))
    return flagged


def _source_at_ref(ref: str, path: Path) -> str | None:
    result = subprocess.run(
        ["git", "show", f"{ref}:{path.as_posix()}"],
        capture_output=True, text=True, encoding="utf-8")
    return result.stdout if result.returncode == 0 else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Report new identifiers that look Vietnamese (#1045 phase 1).")
    parser.add_argument("paths", nargs="+", type=Path, help="Python files to check")
    parser.add_argument("--base", metavar="GIT_REF",
                        help="only check identifiers new since this revision")
    parser.add_argument("--allow", action="append", default=[], metavar="NAME",
                        help="identifier to allow (repeatable), e.g. a pinned API name")
    parser.add_argument("--strict", action="store_true",
                        help="exit 1 when anything is flagged (default: advisory, exit 0)")
    args = parser.parse_args(argv)
    allow = frozenset(args.allow)
    total = 0
    for path in args.paths:
        source = path.read_text(encoding="utf-8")
        if args.base:
            old = _source_at_ref(args.base, path)
            flagged = (check_new_identifiers(old, source, allow)
                       if old is not None else check_source(source, allow))
        else:
            flagged = check_source(source, allow)
        for name, reason in flagged:
            print(f"{path}: {name}: {reason} -- rename to English or --allow {name}")
            total += 1
    if total:
        print(f"{total} identifier(s) flagged; see docs/quy-uoc-ten-tieng-anh.md")
        return 1 if args.strict else 0
    print("no Vietnamese-looking identifiers found")
    return 0


if __name__ == "__main__":
    sys.exit(main())
