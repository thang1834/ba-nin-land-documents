"""Quét nhãn giao diện mới trong ui/web/src (file .vue / .ts) cho tests/test_tai_lieu_khop_ma.py — nhãn tài liệu nêu phải có thật trong
mã giao diện (CLAUDE.md "nhãn tài liệu phải khớp nhãn nút thật"). Giao diện Streamlit lấy nhãn bằng AST của ui/**/*.py; trang Vue thì
nhãn nằm ở:
  - chữ giữa thẻ trong <template> (`<UButton>▶ Cập nhật hôm nay</UButton>`, `<p>…</p>`);
  - thuộc tính chữ: label / title / placeholder / aria-label / description / text và prop chữ của thành phần chung (nhan-nut,
    xac-nhan, canh-bao…, cau, tieu-de…) = "…" (không tính :label="biểu thức");
  - chuỗi ngắn trong <script> và file .ts ('…', "…", `…` không có ${}) — nhãn đặt qua biến / bảng;
  - chuỗi mẫu `… ${…} …` (cả :label="`Đọc ${n} file cần đọc`" trong template): phần ${…} thành '\x00' = phần tính lúc chạy, như
    f-string của giao diện Streamlit cũ (test_tai_lieu_khop_ma._co_nhan so theo mẫu);
  - chữ giữa thẻ có nội suy {{ điều kiện ? 'a' : 'b' }}: mỗi lựa chọn một nhãn, cắt ở nội suy khác đầu tiên (`File bản đồ (.dgn)
    {{ KHO ? 'trên kho' : 'của địa bàn' }} — {{ n }} bộ` → 'File bản đồ (.dgn) trên kho', '… của địa bàn').
Không chạy Node: regex trên mã nguồn, đủ cho nhãn tĩnh. Nhãn ghép lúc chạy (biểu thức khác) thì đặt nhãn đầy đủ thành hằng chuỗi.
"""

import re
import unicodedata
from pathlib import Path

_THE = re.compile(r'>([^<>{}\n]{1,80})<')
_THUOC_TINH = re.compile(r'(?<![:@\w-])(?:label|title|placeholder|aria-label|description|text|'
                         r'[a-z-]*(?:nhan|cau|tieu-de|canh-bao|mo-ta|o-tich|trong)[a-z-]*)\s*=\s*"([^"]{1,200})"')
_THE_NOI_SUY = re.compile(r'>([^<>\n]{1,200})<')
_BA_NGOI = re.compile(r"\{\{[^{}?]+\?\s*'([^'{}]*)'\s*:\s*'([^'{}]*)'\s*\}\}")
_MAU_CHUOI = re.compile(r'`([^`\n\\]{1,120})`')         # chuỗi mẫu có ${…}: phần tính lúc chạy thành '\x00' (như f-string ở test)
# tới 200 ký tự: tooltip nút biểu tượng đặt qua hằng "Tên — mô tả dài" (nhap_don/don.ts NUT_MOI, NUT_LUU)
_CHUOI = re.compile(r"'([^'\n\\]{1,200})'|\"([^\"\n\\]{1,200})\"|`([^`$\n\\]{1,200})`")


def _sach(s):
    return unicodedata.normalize('NFC', ' '.join(s.split()))


def _noi_suy(chu):
    """Chữ giữa thẻ có {{ đk ? 'a' : 'b' }} → các nhãn ứng với từng lựa chọn (cắt ở nội suy khác đầu tiên)."""
    m = _BA_NGOI.search(chu)
    if not m:
        return set()
    out = set()
    for chon in m.groups():
        x = chu[:m.start()] + chon + chu[m.end():]
        x = _sach(x.split('{{')[0]).rstrip(' —·:-')
        if len(x) >= 3:
            out.add(x)
    return out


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
    for m in _THE_NOI_SUY.finditer(tpl):
        out |= _noi_suy(m.group(1))
    for m in _THUOC_TINH.finditer(tpl):
        out.add(_sach(m.group(1)))
    for m in _MAU_CHUOI.finditer(nd):
        if '${' in m.group(1) and not m.group(1).lstrip().startswith('${'):     # mở đầu bằng ${…}: quá lỏng, bỏ
            out.add(_sach(re.sub(r'\$\{[^}]*\}', '\x00', m.group(1))))
    for m in _CHUOI.finditer(scr):
        # chuỗi i18n ngon-ngu.ts dùng {ten} làm chỗ điền lúc chạy (chu('cs.tieu_de', {thon})):
        # như ${…} của chuỗi mẫu, thành '\x00' để test so theo mẫu
        out.add(_sach(re.sub(r'\{[a-z_]+\}', '\x00', next(g for g in m.groups() if g is not None))))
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
