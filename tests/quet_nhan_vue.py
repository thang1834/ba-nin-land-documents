"""Quét nhãn giao diện mới trong ui/web/src (file .vue / .ts) cho tests/test_tai_lieu_khop_ma.py — nhãn tài liệu nêu phải có thật trong
mã giao diện (CLAUDE.md "nhãn tài liệu phải khớp nhãn nút thật"). Giao diện Streamlit lấy nhãn bằng AST của ui/**/*.py; trang Vue thì
nhãn nằm ở:
  - chữ giữa thẻ trong <template> (`<UButton>▶ Cập nhật hôm nay</UButton>`, `<p>…</p>`);
  - thuộc tính chữ: label / title / placeholder / aria-label / description / text và prop chữ của thành phần chung (nhan-nut,
    xac-nhan, canh-bao…, cau, tieu-de…) = "…" (không tính :label="biểu thức");
  - chuỗi ngắn trong <script> và file .ts ('…', "…", `…` không có ${}) — nhãn đặt qua biến / bảng.
Không chạy Node: regex trên mã nguồn, đủ cho nhãn tĩnh. Nhãn ghép lúc chạy (biểu thức) thì đặt nhãn đầy đủ thành hằng chuỗi.
"""

import re
import unicodedata
from pathlib import Path

_THE = re.compile(r'>([^<>{}\n]{1,80})<')
_THUOC_TINH = re.compile(r'(?<![:@\w-])(?:label|title|placeholder|aria-label|description|text|'
                         r'[a-z-]*(?:nhan|cau|tieu-de|canh-bao|mo-ta|o-tich|trong)[a-z-]*)\s*=\s*"([^"]{1,200})"')
_CHUOI = re.compile(r"'([^'\n\\]{1,80})'|\"([^\"\n\\]{1,80})\"|`([^`$\n\\]{1,80})`")


def _sach(s):
    return unicodedata.normalize('NFC', ' '.join(s.split()))


def _tach_vue(nd):
    """(template, script) của một file .vue."""
    tpl = re.search(r'<template>(.*)</template>', nd, re.S)
    scr = ''.join(re.findall(r'<script[^>]*>(.*?)</script>', nd, re.S))
    return (tpl.group(1) if tpl else ''), scr


def nhan_tep(nd, duoi):
    """Tập nhãn trong nội dung một file (.vue / .ts)."""
    out = set()
    tpl, scr = _tach_vue(nd) if duoi == '.vue' else ('', nd)
    for m in _THE.finditer(tpl):
        out.add(_sach(m.group(1)))
    for m in _THUOC_TINH.finditer(tpl):
        out.add(_sach(m.group(1)))
    for m in _CHUOI.finditer(scr):
        out.add(_sach(next(g for g in m.groups() if g is not None)))
    return {s for s in out if s}


def nhan_vue(root):
    """Mọi nhãn của ui/web/src (bỏ file .d.ts sinh tự động)."""
    out = set()
    src = Path(root) / 'ui' / 'web' / 'src'
    if not src.is_dir():
        return out
    for f in sorted(src.rglob('*')):
        if f.suffix in ('.vue', '.ts') and not f.name.endswith('.d.ts'):
            out |= nhan_tep(f.read_text(encoding='utf-8'), f.suffix)
    return out
