"""
Chọn bản Python hay bản Rust (module `banin_loi`: rust/crates/loi buoc4 + toa_do) cho phần trước / sau gọi LLM của Bước 4 — docs/ke-hoach-rust.md
GĐ5:
  - đọc trường một hồ sơ từ chữ đã OCR (`4_ocr_processor._doc_ho_so`: thẻ GT từng trang, ghép người, GCN từng file, dòng người–thửa, phân
    loại, ID dòng) — một lời gọi Rust mỗi hồ sơ ở lượt OCR; --phan-tich-lai giữ bản Python (dòng dùng chung dict nguồn với GCN, xem chon_doc);
  - khớp giá trị ô với khung dòng RapidOCR (`toa_do._gan_o`, phần dòng của gan_khung: Bước 4, --toa-do, --phan-tich-lai, trang Rà soát tính
    lười) — Rust tìm hộp, ghi vào dòng theo các bước sửa tại chỗ của bản Python (_ap_gan_o).
RapidOCR (khung_dong) theo công tắc riêng BANIN_OCR_RUST (scripts/ocr_rust.py), lời gọi LLM theo BANIN_LLM_RUST (scripts/llm_rust.py); dựng ảnh
trang (pypdfium2), ghi JSON / bảng rà soát ở lại Python.

Biến môi trường BANIN_BUOC4_RUST, đọc một lần lúc nạp (module tìm như scripts/loi_rust.py — BANIN_LOI_RUST_TEP):
  0 / không đặt   bản Python (mặc định; hàm không bị bọc, không nạp gì)
  1               bản Rust; không có module / kiểu lạ (TypeError) / KhongChac / panic → bản Python
  so              chạy cả hai, trả bản Python, chỉ đếm lệch (LECH): hồ sơ lệch, ô dòng lệch theo cột, dòng có _fields_src lệch — không ghi
                  giá trị (họ tên, CCCD)
"""

import copy
import logging
import os
from collections import Counter
from functools import wraps

import loi_rust

BIEN = 'BANIN_BUOC4_RUST'
CHE_DO = os.environ.get(BIEN, '').strip().lower()
LECH = Counter()          # chế độ so: 'ho_so' (hồ sơ có phần lệch), 'o:<cột>' (ô dòng lệch), 'nguoi' / 'gcn' / 'van_de', 'khung' (dòng lệch), 'loi'
_log = logging.getLogger('loi_rust')


def _nap(che_do):
    if che_do not in ('1', 'so'):
        return None
    m = loi_rust.nap()
    if m is None or not hasattr(m, 'buoc4_doc_ho_so'):
        if m is not None:
            _log.warning('module banin_loi bản cũ, chưa có Bước 4: dùng bản Python')
        return None
    return m


def _nhuong(m):
    return (TypeError, UnicodeEncodeError, m.KhongChac, m.PanicException)


def _bao(khoa):
    if LECH['ho_so'] in (1, 10, 100, 1000):
        _log.warning('Bước 4 bản Rust lệch bản Python (%s): %d hồ sơ', khoa, LECH['ho_so'])


def _json(x):
    from ocr import extract
    return extract.to_jsonable(x)


def so_ho_so(py, rs):
    """Đếm lệch giữa hai kết quả (người, thẻ lẻ, GCN, dòng, vấn đề) của _doc_ho_so → Counter khóa không mang giá trị."""
    py, rs = _json(list(py)), _json(list(rs))
    lech = Counter()
    for ten, i in (('nguoi', 0), ('le', 1), ('gcn', 2), ('van_de', 4)):
        if py[i] != rs[i]:
            lech[ten] += 1
    a, b = py[3], rs[3]
    if len(a) != len(b):
        lech['dong'] += abs(len(a) - len(b))
    for x, y in zip(a, b):
        for k in set(x) | set(y):
            if x.get(k) != y.get(k):
                lech[f'o:{k}'] += 1
    return lech


def chon_doc(f, m=None, che_do=None):
    """Bọc `_doc_ho_so(ma, tai_lieu, files, id_dau=1, bao_gop=True)` của Bước 4."""
    che_do = che_do or CHE_DO
    if che_do not in ('1', 'so'):
        return f
    m = m or _nap(che_do)
    if m is None:
        return f
    nhuong = _nhuong(m)

    def rust(ma, tai_lieu, files, id_dau=1, bao_gop=True):
        from ocr import dia_chi, validate
        p, le, c, rows, issues = m.buoc4_doc_ho_so(ma, [tuple(t) for t in tai_lieu], files, id_dau, bao_gop, dia_chi.ma_xa,
                                                   dia_chi.hai_cap, validate.bang_quy_doi_to(), os.environ.get(validate.DON_VI_ENV))
        return p, le, c, rows, issues

    @wraps(f)
    def chay(ma, tai_lieu, files, id_dau=1, bao_gop=True):
        if not bao_gop:
            # --phan-tich-lai (reparse_batch, bao_gop=False): dòng đi thẳng vào toa_do.gan_khung trong cùng tiến trình, mà dòng của bản
            # Python dùng chung dict nguồn (_fields_src H / C / D / E / T / U / AA) giữa các dòng và với GCN — gan_khung ghi 'bbox' lên
            # chính dict đó (dòng sau đè hộp dòng trước, GCN nhận hộp). Bản Rust trả dict riêng → hộp H của chủ nhiều dòng và hộp trong
            # 'certificate' khác bản Python (kiểm chéo 24/11/2026: 1.191 / 1.258 JSON 4 phiên thật). Lượt OCR ghi JSON rồi mới nạp lại
            # tính hộp nên không dính.
            return f(ma, tai_lieu, files, id_dau, bao_gop)
        try:
            return rust(ma, tai_lieu, files, id_dau, bao_gop)
        except nhuong:
            return f(ma, tai_lieu, files, id_dau, bao_gop)

    @wraps(f)
    def so(ma, tai_lieu, files, id_dau=1, bao_gop=True):
        kq = f(ma, tai_lieu, files, id_dau, bao_gop)
        try:
            rs = rust(ma, tai_lieu, files, id_dau, bao_gop)
        except nhuong:
            return kq
        except Exception as e:  # noqa: BLE001 — bản Rust lỗi khác (ValueError của hàm địa chỉ…): chỉ đếm
            LECH['loi'] += 1
            _log.warning('Bước 4 bản Rust lỗi: %s', type(e).__name__)
            return kq
        lech = so_ho_so(kq, rs)
        if lech:
            LECH['ho_so'] += 1
            LECH.update(lech)
            _bao('đọc trường')
        return kq
    return chay if che_do == '1' else so


def _ap_gan_o(rows, trang, cot_bo, moi):
    """Ghi kết quả bản Rust (moi: _fields_src mới từng dòng, tính từ dòng gốc) vào `rows` theo đúng các bước sửa tại chỗ của `_gan_o` bản
    Python: ô có trang nguồn → đặt 'bbox' lên CHÍNH dict nguồn — dict có thể dùng chung giữa các dòng
    (một chủ nhiều thửa) và với GCN khi --phan-tich-lai, bản Python để dòng sau đè hộp dòng trước; ô tìm ở trang khác → dict mới / bỏ.
    Chỉ lấy của Rust phần tốn thời gian (tim_khung); điều kiện xét trên dict hiện tại như bản Python."""
    from ocr import toa_do
    hop_le, tim_khung, khong_tim = toa_do._hop_le, toa_do.tim_khung, toa_do.KHONG_TIM_KHAC_TRANG
    for r, m in zip(rows, moi):
        src = r.get('_fields_src')
        if not isinstance(src, dict):
            src = r['_fields_src'] = {}
        for c, v in sorted(r.items(), key=lambda kv: kv[0] != 'I'):
            if c.startswith('_') or c in cot_bo or v in ('', None):
                continue
            s = src.get(c)
            if isinstance(s, dict) and s.get('hop') == 'llm' and hop_le(s.get('bbox')):
                continue
            if isinstance(s, dict) and s.get('file') and s.get('page') and not s.get('tu_khung'):
                k = (s['file'], s['page'])
                if k not in trang:
                    s['bbox'] = s.get('bbox') if hop_le(s.get('bbox')) else None
                elif s.get('hop') != 'llm' and isinstance(m.get(c), dict):      # Rust cũng đi nhánh này (điều kiện chỉ khác qua 'hop')
                    s['bbox'] = m[c].get('bbox')
                else:
                    s['bbox'] = tim_khung(c, v, trang[k][1])
                continue
            if c in khong_tim:
                continue
            n = m.get(c)
            if isinstance(n, dict) and n.get('tu_khung'):                         # tìm thấy ở trang khác
                src[c] = n
            elif c not in m:                                                      # không thấy, bỏ hộp tự tìm cũ
                src.pop(c, None)


def chon_gan_o(f, m=None, che_do=None):
    """Bọc `toa_do._gan_o(rows, trang, cot_bo)` (sửa _fields_src của từng dòng tại chỗ)."""
    che_do = che_do or CHE_DO
    if che_do not in ('1', 'so'):
        return f
    m = m or _nap(che_do)
    if m is None:
        return f
    nhuong = _nhuong(m)

    def rust(rows, trang, cot_bo):
        if len({id(r.get('_fields_src')) for r in rows if isinstance(r.get('_fields_src'), dict)}) \
                < sum(1 for r in rows if isinstance(r.get('_fields_src'), dict)):
            raise m.KhongChac('hai dòng chung một _fields_src')
        moi = m.buoc4_gan_o(rows, list(trang.items()), sorted(cot_bo))
        return lambda rr: _ap_gan_o(rr, trang, cot_bo, moi)

    @wraps(f)
    def chay(rows, trang, cot_bo):
        try:
            ap = rust(rows, trang, cot_bo)
        except nhuong:
            return f(rows, trang, cot_bo)
        ap(rows)
        return None

    @wraps(f)
    def so(rows, trang, cot_bo):
        try:
            ap = rust(rows, trang, cot_bo)
        except nhuong:
            ap = None
        rs = copy.deepcopy(rows)                  # giữ cả dict nguồn dùng chung giữa các dòng như bản gốc
        f(rows, trang, cot_bo)
        if ap is None:
            return None
        ap(rs)
        n = sum(1 for r, x in zip(rows, rs) if _json(r.get('_fields_src')) != _json(x.get('_fields_src')))
        if n:
            LECH['ho_so'] += 1
            LECH['khung'] += n
            _bao('khớp ô')
        return None
    return chay if che_do == '1' else so
