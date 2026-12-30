"""
Chọn bản Python hay bản Rust (module `banin_loi`: rust/crates/loi buoc4 + toa_do) cho phần trước / sau gọi LLM của Bước 4 — docs/ke-hoach-rust.md
GĐ5:
  - đọc trường một hồ sơ từ chữ đã OCR (`4_ocr_processor._read_dossier`: thẻ GT từng trang, ghép người, GCN từng file, dòng người–thửa, phân
    loại, ID dòng) — một lời gọi Rust mỗi hồ sơ ở lượt OCR; --phan-tich-lai giữ bản Python (dòng dùng chung dict nguồn với GCN, xem wrap_read);
  - khớp giá trị ô với khung dòng RapidOCR (`toa_do._assign_cells`, phần dòng của gan_khung: Bước 4, --toa-do, --phan-tich-lai, trang Rà soát tính
    lười) — Rust tìm hộp, ghi vào dòng theo các bước sửa tại chỗ của bản Python (_ap_gan_o).
RapidOCR (khung_dong) theo công tắc riêng BANIN_OCR_RUST (scripts/ocr_rust.py), lời gọi LLM theo BANIN_LLM_RUST (scripts/llm_rust.py); dựng ảnh
trang (pypdfium2), ghi JSON / bảng rà soát ở lại Python.

Biến môi trường BANIN_BUOC4_RUST, đọc một lần lúc nạp (module tìm như scripts/loi_rust.py — BANIN_LOI_RUST_TEP):
  0 / không đặt   bản Python (mặc định; hàm không bị bọc, không nạp gì)
  1               bản Rust; không có module / kiểu lạ (TypeError) / KhongChac / panic → bản Python
  so              chạy cả hai, trả bản Python, chỉ đếm lệch (DIFFS): hồ sơ lệch, ô dòng lệch theo cột, dòng có _fields_src lệch — không ghi
                  giá trị (họ tên, CCCD)
"""

import copy
import logging
import os
from collections import Counter
from functools import wraps

import loi_rust

ENV_NAME = 'BANIN_BUOC4_RUST'
MODE = os.environ.get(ENV_NAME, '').strip().lower()
DIFFS = Counter()          # chế độ so: 'ho_so' (hồ sơ có phần lệch), 'o:<cột>' (ô dòng lệch), 'nguoi' / 'gcn' / 'van_de', 'khung' (dòng lệch), 'loi'
_log = logging.getLogger('loi_rust')


def _load(mode):
    if mode not in ('1', 'so'):
        return None
    m = loi_rust.load()
    if m is None or not hasattr(m, 'buoc4_doc_ho_so'):
        if m is not None:
            _log.warning('module banin_loi bản cũ, chưa có Bước 4: dùng bản Python')
        return None
    return m


def _fallback_errors(m):
    return (TypeError, UnicodeEncodeError, m.KhongChac, m.PanicException)


def _warn_diff(key):
    if DIFFS['ho_so'] in (1, 10, 100, 1000):
        _log.warning('Bước 4 bản Rust lệch bản Python (%s): %d hồ sơ', key, DIFFS['ho_so'])


def _json(x):
    from ocr import extract
    return extract.to_jsonable(x)


def diff_record(py, rs):
    """Đếm lệch giữa hai kết quả (người, thẻ lẻ, GCN, dòng, vấn đề) của _doc_ho_so → Counter khóa không mang giá trị."""
    py, rs = _json(list(py)), _json(list(rs))
    diff = Counter()
    for name, i in (('nguoi', 0), ('le', 1), ('gcn', 2), ('van_de', 4)):
        if py[i] != rs[i]:
            diff[name] += 1
    a, b = py[3], rs[3]
    if len(a) != len(b):
        diff['dong'] += abs(len(a) - len(b))
    for x, y in zip(a, b):
        for k in set(x) | set(y):
            if x.get(k) != y.get(k):
                diff[f'o:{k}'] += 1
    return diff


def wrap_read(f, m=None, mode=None):
    """Bọc `_doc_ho_so(ma, tai_lieu, files, id_dau=1, bao_gop=True)` của Bước 4."""
    mode = mode or MODE
    if mode not in ('1', 'so'):
        return f
    m = m or _load(mode)
    if m is None:
        return f
    fallback = _fallback_errors(m)

    def rust(code, document, files, id_first=1, report_merge=True):
        from ocr import dia_chi, validate
        p, margin, c, rows, issues = m.buoc4_doc_ho_so(code, [tuple(t) for t in document], files, id_first, report_merge, dia_chi.commune_code,
                                                   dia_chi.two_levels, validate.sheet_conversion_table(), os.environ.get(validate.UNIT_ENV))
        return p, margin, c, rows, issues

    @wraps(f)
    def run(code, document, files, id_first=1, report_merge=True):
        if not report_merge:
            # --phan-tich-lai (reparse_batch, bao_gop=False): dòng đi thẳng vào toa_do.assign_frames trong cùng tiến trình, mà dòng của bản
            # Python dùng chung dict nguồn (_fields_src H / C / D / E / T / U / AA) giữa các dòng và với GCN — gan_khung ghi 'bbox' lên
            # chính dict đó (dòng sau đè hộp dòng trước, GCN nhận hộp). Bản Rust trả dict riêng → hộp H của chủ nhiều dòng và hộp trong
            # 'certificate' khác bản Python (kiểm chéo 24/11/2026: 1.191 / 1.258 JSON 4 phiên thật). Lượt OCR ghi JSON rồi mới nạp lại
            # tính hộp nên không dính.
            return f(code, document, files, id_first, report_merge)
        try:
            return rust(code, document, files, id_first, report_merge)
        except fallback:
            return f(code, document, files, id_first, report_merge)

    @wraps(f)
    def compare(code, document, files, id_first=1, report_merge=True):
        result = f(code, document, files, id_first, report_merge)
        try:
            rs = rust(code, document, files, id_first, report_merge)
        except fallback:
            return result
        except Exception as e:  # noqa: BLE001 — bản Rust lỗi khác (ValueError của hàm địa chỉ…): chỉ đếm
            DIFFS['loi'] += 1
            _log.warning('Bước 4 bản Rust lỗi: %s', type(e).__name__)
            return result
        diff = diff_record(result, rs)
        if diff:
            DIFFS['ho_so'] += 1
            DIFFS.update(diff)
            _warn_diff('đọc trường')
        return result
    return run if mode == '1' else compare


def _apply_assign(rows, page, column_set, fresh):
    """Ghi kết quả bản Rust (moi: _fields_src mới từng dòng, tính từ dòng gốc) vào `rows` theo đúng các bước sửa tại chỗ của `_assign_cells` bản
    Python: ô có trang nguồn → đặt 'bbox' lên CHÍNH dict nguồn — dict có thể dùng chung giữa các dòng
    (một chủ nhiều thửa) và với GCN khi --phan-tich-lai, bản Python để dòng sau đè hộp dòng trước; ô tìm ở trang khác → dict mới / bỏ.
    Chỉ lấy của Rust phần tốn thời gian (tim_khung); điều kiện xét trên dict hiện tại như bản Python."""
    from ocr import toa_do
    valid_box, find_frame, no_search = toa_do._valid, toa_do.find_frame, toa_do.NOT_FOUND_OTHER_PAGE
    for r, m in zip(rows, fresh):
        src = r.get('_fields_src')
        if not isinstance(src, dict):
            src = r['_fields_src'] = {}
        for c, v in sorted(r.items(), key=lambda area: area[0] != 'I'):
            if c.startswith('_') or c in column_set or v in ('', None):
                continue
            s = src.get(c)
            if isinstance(s, dict) and s.get('hop') == 'llm' and valid_box(s.get('bbox')):
                continue
            if isinstance(s, dict) and s.get('file') and s.get('page') and not s.get('tu_khung'):
                k = (s['file'], s['page'])
                if k not in page:
                    s['bbox'] = s.get('bbox') if valid_box(s.get('bbox')) else None
                elif s.get('hop') != 'llm' and isinstance(m.get(c), dict):      # Rust cũng đi nhánh này (điều kiện chỉ khác qua 'hop')
                    s['bbox'] = m[c].get('bbox')
                else:
                    s['bbox'] = find_frame(c, v, page[k][1])
                continue
            if c in no_search:
                continue
            n = m.get(c)
            if isinstance(n, dict) and n.get('tu_khung'):                         # tìm thấy ở trang khác
                src[c] = n
            elif c not in m:                                                      # không thấy, bỏ hộp tự tìm cũ
                src.pop(c, None)


def wrap_assign_cells(f, m=None, mode=None):
    """Bọc `toa_do._assign_cells(rows, trang, cot_bo)` (sửa _fields_src của từng dòng tại chỗ)."""
    mode = mode or MODE
    if mode not in ('1', 'so'):
        return f
    m = m or _load(mode)
    if m is None:
        return f
    fallback = _fallback_errors(m)

    def rust(rows, page, column_set):
        if len({id(r.get('_fields_src')) for r in rows if isinstance(r.get('_fields_src'), dict)}) \
                < sum(1 for r in rows if isinstance(r.get('_fields_src'), dict)):
            raise m.KhongChac('hai dòng chung một _fields_src')
        fresh = m.buoc4_gan_o(rows, list(page.items()), sorted(column_set))
        return lambda rr: _apply_assign(rr, page, column_set, fresh)

    @wraps(f)
    def run(rows, page, column_set):
        try:
            apply_fn = rust(rows, page, column_set)
        except fallback:
            return f(rows, page, column_set)
        apply_fn(rows)
        return None

    @wraps(f)
    def compare(rows, page, column_set):
        try:
            apply_fn = rust(rows, page, column_set)
        except fallback:
            apply_fn = None
        rs = copy.deepcopy(rows)                  # giữ cả dict nguồn dùng chung giữa các dòng như bản gốc
        f(rows, page, column_set)
        if apply_fn is None:
            return None
        apply_fn(rs)
        n = sum(1 for r, x in zip(rows, rs) if _json(r.get('_fields_src')) != _json(x.get('_fields_src')))
        if n:
            DIFFS['ho_so'] += 1
            DIFFS['khung'] += n
            _warn_diff('khớp ô')
        return None
    return run if mode == '1' else compare
