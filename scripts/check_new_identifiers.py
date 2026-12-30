"""Advisory checker for new identifiers (issue #1045, phases 1-2).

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
    python -X utf8 scripts/check_new_identifiers.py file.rs Component.vue module.ts

Python is parsed with ``ast``. Rust and Vue/TypeScript/JavaScript are
scanned with definition patterns after comments and string literals are
blanked out, so Vietnamese display text and comments never trigger it.
    python -X utf8 scripts/check_new_identifiers.py --strict --allow cac_thua file.py

Exit codes: 0 = nothing flagged (or advisory findings without
``--strict``), 1 = findings under ``--strict``, 2 = a file could not be
checked (missing/unreadable, unsupported suffix, Python syntax error);
the remaining files are still checked and reported.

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
# Domain abbreviations with no short English equivalent stay as-is in new
# identifiers by convention (docs/quy-uoc-ten-tieng-anh.md): GCN (land-use
# certificate), CCCD (citizen ID card), DKDD (land registration) and
# VBDLIS (the land database) -- e.g. ``gcn_number``, ``vbdlis_batch_id``.
# They are deliberately absent from the token set so ``--strict`` runs over
# already-renamed areas do not drown in false positives (82 flagged names
# in scripts/ + ui/core/ on 31/12/2026, 72 of them only these four).
VIETNAMESE_TOKENS = frozenset({
    "thua", "thon", "phuong", "huyen", "dia", "chinh",
    "xuat", "nhap", "kiem", "duyet", "lieu", "danh", "sach",
    "nguoi", "khau", "dang", "dai", "quyen", "huu",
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
    ("trang", "thai"),  # status = status
    ("cap", "nhat"),    # cap_nhat = update
    ("xu", "ly"),       # process = process
    ("sap", "xep"),     # sort = sort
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


SUPPORTED_SUFFIXES = frozenset({".py", ".rs", ".vue", ".ts", ".js", ".mts", ".mjs", ".tsx", ".jsx"})

_IDENT = r"[A-Za-z_\u0080-\uffff][A-Za-z0-9_\u0080-\uffff]*"

# Definition patterns for the regex-scanned languages. Only names being
# defined are collected (fn/struct/let, function/const/class ...), never
# usages, property accesses or template text.
_RUST_PATTERNS = (
    re.compile(rf"\bfn\s+({_IDENT})"),
    re.compile(rf"\b(?:struct|enum|trait|union|mod)\s+({_IDENT})"),
    re.compile(rf"\btype\s+({_IDENT})\s*[=<]"),
    re.compile(rf"\b(?:const|static)\s+(?:mut\s+)?({_IDENT})\s*:"),
    re.compile(rf"\blet\s+(?:mut\s+)?({_IDENT})\b"),
)
_TS_PATTERNS = (
    re.compile(rf"\bfunction\s*\*?\s*({_IDENT})"),
    re.compile(rf"\bclass\s+({_IDENT})"),
    re.compile(rf"\b(?:const|let|var)\s+({_IDENT})\b"),
    re.compile(rf"\b(?:interface|enum|namespace)\s+({_IDENT})"),
    re.compile(rf"\btype\s+({_IDENT})\s*[=<]"),
)


def _blank_comments_and_strings(source: str) -> str:
    """Replace comments/string literals with spaces (newlines kept).

    Covers //, /* */, '...', "..." and template literals. Rust lifetimes
    ('a) are not string starts: a single-quoted span only counts when it
    closes on the same line with at most a few characters inside.
    """
    out: list[str] = []
    i, n = 0, len(source)
    while i < n:
        pair = source[i:i + 2]
        if pair == "//":
            end = source.find("\n", i)
            end = n if end < 0 else end
            out.append(" " * (end - i)); i = end
        elif pair == "/*":
            end = source.find("*/", i + 2)
            end = n if end < 0 else end + 2
            out.append("".join("\n" if c == "\n" else " " for c in source[i:end])); i = end
        elif source[i] in "\"`" or (source[i] == "'" and re.match(r"'(?:\\.|[^'\\\n]){1,4}'", source[i:])):
            quote = source[i]
            j = i + 1
            while j < n:
                if source[j] == "\\":
                    j += 2; continue
                if source[j] == quote:
                    j += 1; break
                if source[j] == "\n" and quote != "`":
                    break
                j += 1
            out.append("".join("\n" if c == "\n" else " " for c in source[i:j])); i = j
        else:
            out.append(source[i]); i += 1
    return "".join(out)


def _regex_defined(source: str, patterns: tuple[re.Pattern, ...]) -> set[str]:
    cleaned = _blank_comments_and_strings(source)
    names: set[str] = set()
    for pattern in patterns:
        names.update(pattern.findall(cleaned))
    return names


def defined_identifiers(source: str, suffix: str = ".py") -> set[str]:
    """Names defined in Python source: defs, classes, params, assignments.

    String literals and comments are ignored by construction (AST), so
    Vietnamese user-facing text never triggers the checker. Rust (.rs)
    and Vue/TypeScript/JavaScript (.vue/.ts/.js/.mts/.mjs) use definition
    patterns over comment/string-blanked source; for .vue only <script>
    blocks are scanned.
    """
    suffix = suffix.lower()
    if suffix == ".rs":
        return _regex_defined(source, _RUST_PATTERNS)
    if suffix in (".ts", ".js", ".mts", ".mjs", ".tsx", ".jsx"):
        return _regex_defined(source, _TS_PATTERNS)
    if suffix == ".vue":
        blocks = re.findall(r"<script[^>]*>(.*?)</script>", source, re.S | re.I)
        return _regex_defined("\n".join(blocks), _TS_PATTERNS)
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


def check_source(source: str, allow: frozenset[str] = frozenset(),
                 suffix: str = ".py") -> list[tuple[str, str]]:
    """Return sorted (name, reason) pairs for flagged identifiers."""
    flagged = []
    for name in sorted(defined_identifiers(source, suffix)):
        if name in allow:
            continue
        reason = flag_reason(name)
        if reason:
            flagged.append((name, reason))
    return flagged


def check_new_identifiers(old_source: str, new_source: str,
                          allow: frozenset[str] = frozenset(),
                          suffix: str = ".py") -> list[tuple[str, str]]:
    """Flag only identifiers introduced between two revisions of a file."""
    introduced = (defined_identifiers(new_source, suffix)
                  - defined_identifiers(old_source, suffix))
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
    parser.add_argument("paths", nargs="+", type=Path,
                        help="files to check (.py, .rs, .vue, .ts, .js)")
    parser.add_argument("--base", metavar="GIT_REF",
                        help="only check identifiers new since this revision")
    parser.add_argument("--allow", action="append", default=[], metavar="NAME",
                        help="identifier to allow (repeatable), e.g. a pinned API name")
    parser.add_argument("--strict", action="store_true",
                        help="exit 1 when anything is flagged (default: advisory, exit 0)")
    args = parser.parse_args(argv)
    allow = frozenset(args.allow)
    total = 0
    errors = 0
    for path in args.paths:
        # A missing/unreadable file, an unsupported suffix or a Python syntax
        # error is an input error (exit 2), not a traceback -- and it must not
        # hide the findings of the remaining files in the same run (#1045).
        if path.suffix.lower() not in SUPPORTED_SUFFIXES:
            print(f"{path}: unsupported file type {path.suffix or '(none)'!r} "
                  f"(supported: {', '.join(sorted(SUPPORTED_SUFFIXES))})", file=sys.stderr)
            errors += 1
            continue
        try:
            source = path.read_text(encoding="utf-8")
            if args.base:
                old = _source_at_ref(args.base, path)
                flagged = (check_new_identifiers(old, source, allow, path.suffix)
                           if old is not None else check_source(source, allow, path.suffix))
            else:
                flagged = check_source(source, allow, path.suffix)
        except OSError as error:
            print(f"{path}: cannot read file: {error.strerror or error}", file=sys.stderr)
            errors += 1
            continue
        except SyntaxError as error:
            print(f"{path}: Python syntax error at line {error.lineno}: {error.msg}", file=sys.stderr)
            errors += 1
            continue
        for name, reason in flagged:
            print(f"{path}: {name}: {reason} -- rename to English or --allow {name}")
            total += 1
    if total:
        print(f"{total} identifier(s) flagged; see docs/quy-uoc-ten-tieng-anh.md")
    if errors:
        print(f"{errors} file(s) could not be checked", file=sys.stderr)
        return 2
    if total:
        return 1 if args.strict else 0
    print("no Vietnamese-looking identifiers found")
    return 0


if __name__ == "__main__":
    sys.exit(main())
