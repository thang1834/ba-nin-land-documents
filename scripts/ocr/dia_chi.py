"""
Địa chỉ thửa đất 2 cấp (chốt 23/10/2026): "<Thôn/xứ đồng>, <TDP>, <thị trấn/xã/phường>, <huyện/thị xã>, tỉnh Bắc Giang"
trên GCN → "<Thôn/xứ đồng>, <TDP sau sáp nhập>, <Phường sau sáp nhập>, TP. Bắc Ninh"; mã ĐVHC cấp xã (cột B) lấy theo phường.

Bảng tra ở data/templates/reference (config.TDP_MERGED_XLSX, ADDRESS_2_LEVEL_XLSX):
- "TDP trước sáp nhập 2026.xlsx": cột A "TDP <tên> (<xã cũ> cũ)" → cột B "TDP <tên mới>". Tên TDP trùng nhau ở hai xã cũ
  (TDP Trung) phân biệt bằng phần trong ngoặc, nên tra TDP cần biết xã/thị trấn cũ.
- "Địa chỉ 2 cấp TX. Việt Yên.xlsx": cột A mã xã (text, giữ số 0 đầu), cột B/C/D tên xã–thị trấn–phường các mốc
  1996/2003/2024, cột E phường sau sáp nhập 2025. Tên cũ có ở nhiều mốc đều tra được; một tên cũ ứng với hai phường
  mới (Quảng Minh) thì không đoán, để người kiểm.
Phần thôn/xứ đồng (trước TDP) giữ nguyên văn. Không chuyển được (thiếu TDP/xã, tên không có trong bảng) → giữ địa chỉ
đã bỏ nhãn, báo lý do. Địa chỉ đã ở dạng 2 cấp chuẩn hóa lại không đổi.
Từ 05/11/2026 (cachnhap.txt) cột X giữ địa chỉ như GCN (goc); chuan_hoa / hai_cap dùng cho cột Q và mã xã cột B (ma_xa).
"""

import re
import unicodedata
from functools import lru_cache

import openpyxl

import config
import loi_rust
from ocr.extract import fold

TINH_MOI = 'TP. Bắc Ninh'
PREFIX_TDP = re.compile(r'^(?:tdp|to dan pho|to|thon|khu pho|khu|xom|lang|ap)\s+')
PREFIX_XA = re.compile(r'^(?:xa|thi tran|tt|phuong|p)\s*\.?\s+')
PREFIX_BO = re.compile(r'^(?:mot phan\s+)')
NGOAC_RE = re.compile(r'\s*\([^)]*\)\s*')


@loi_rust.choose('khoa_dia_chi')
def _f(s):
    """Khóa tra: NFC trước khi fold (fold giữ độ dài nên dấu rời còn nguyên, không khớp bảng tra), bỏ dấu, gộp khoảng trắng."""
    return re.sub(r'\s+', ' ', fold(unicodedata.normalize('NFC', str(s or '')))).strip(' .')


@lru_cache(maxsize=1)
def bang_tra():
    """→ (tdp, phuong). tdp: tên TDP cũ (đã bỏ dấu/tiền tố) → [(xã cũ hoặc None, 'TDP <mới>')]; phuong: tên xã/thị trấn/phường
    cũ hoặc mới → {('Phường <mới>', mã)}. Tên mới cũng là khóa (để chuẩn hóa lại địa chỉ đã 2 cấp không đổi)."""
    tdp, phuong = {}, {}
    ws = openpyxl.load_workbook(config.TDP_MERGED_XLSX, read_only=True, data_only=True).worksheets[0]
    for cu, moi in ws.iter_rows(min_row=2, values_only=True):
        if not cu or not moi:
            continue
        m = re.search(r'\(([^)]*)\)', str(cu))
        xa_cu = _f(re.sub(r'\bcu$', '', _f(m.group(1)))) if m else None
        ten = PREFIX_TDP.sub('', _f(NGOAC_RE.sub(' ', str(cu))))
        moi = str(moi).strip()
        tdp.setdefault(ten, []).append((xa_cu, moi))
        tdp.setdefault(PREFIX_TDP.sub('', _f(moi)), []).append((None, moi))
    ws = openpyxl.load_workbook(config.ADDRESS_2_LEVEL_XLSX, read_only=True, data_only=True).worksheets[0]
    for row in ws.iter_rows(min_row=2, values_only=True):
        ma, *cu_list, moi = (list(row) + [None] * 5)[:5]
        if ma is None or not re.fullmatch(r'\d+', str(ma).strip()) or not moi:
            continue
        ma, moi = str(ma).strip(), str(moi).strip()
        for ten in list(cu_list) + [moi]:
            if not ten:
                continue
            ten = PREFIX_XA.sub('', PREFIX_BO.sub('', _f(str(ten).split('—')[0].split('-')[0])))
            if ten:
                phuong.setdefault(ten, set()).add((moi, ma))
    return tdp, phuong


@loi_rust.choose('bo_nhan')
def _bo_nhan(s):
    """Bỏ nhãn đầu ("Địa chỉ thửa đất:", "thường trú:"), ghi chú trong ngoặc ("(Nay là TT Bích Động)"), dấu chấm cuối."""
    s = str(s or '').strip()
    m = re.match(r'^([^:]{0,40}):\s*', s)
    if m and ('dia chi' in _f(m.group(1)) or 'thuong tru' in _f(m.group(1))):
        s = s[m.end():]
    s = NGOAC_RE.sub(' ', s)
    return re.sub(r'\s+', ' ', s).strip(' .,;')


def chuan_hoa(dia_chi):
    """→ {'X': địa chỉ 2 cấp (hoặc địa chỉ đã bỏ nhãn nếu không chuyển được), 'ma_xa': mã ĐVHC hoặc '', 'ok': bool, 'ly_do': str}."""
    goc = _bo_nhan(dia_chi)
    if not goc:
        return {'X': '', 'ma_xa': '', 'ok': False, 'ly_do': 'Không có địa chỉ thửa đất'}
    tdp_map, phuong_map = bang_tra()
    parts = [p.strip() for p in goc.split(',') if p.strip()]
    # Bỏ tỉnh / thành phố và huyện / thị xã ở cuối
    while parts and (re.search(r'bac giang|bac ninh', _f(parts[-1])) or re.match(r'^(tinh|tp|thanh pho)\b', _f(parts[-1]))):
        parts.pop()
    while parts and (re.match(r'^(huyen|thi xa|tx|quan)\b', _f(parts[-1])) or _f(parts[-1]) == 'viet yen' and len(parts) > 1
                     and PREFIX_XA.sub('', _f(parts[-2])) in phuong_map):
        parts.pop()
    phuong = ma_xa = xa_cu = None
    if parts:
        ten = PREFIX_XA.sub('', _f(parts[-1]))
        hits = phuong_map.get(ten)
        if hits and len(hits) == 1:
            (phuong, ma_xa), = hits
            xa_cu = ten
            parts.pop()
        elif hits:
            return {'X': goc, 'ma_xa': '', 'ok': False,
                    'ly_do': f'"{parts[-1]}" ứng với nhiều phường sau sáp nhập ({", ".join(sorted(p for p, _ in hits))}): chọn tay'}
    if phuong is None:
        return {'X': goc, 'ma_xa': '', 'ok': False, 'ly_do': 'Không nhận ra xã/thị trấn/phường trong địa chỉ'}
    tdp_moi = None
    for i in range(len(parts) - 1, -1, -1):
        ten = PREFIX_TDP.sub('', _f(parts[i]))
        cands = tdp_map.get(ten) or []
        khop = [m for q, m in cands if q is None or q == xa_cu] or ([m for _, m in cands] if len({m for _, m in cands}) == 1 else [])
        if khop:
            tdp_moi = khop[0]
            thon = parts[:i]
            break
    if tdp_moi is None:
        return {'X': goc, 'ma_xa': ma_xa, 'ok': False,
                'ly_do': 'Không nhận ra tổ dân phố trong địa chỉ' if parts else 'Địa chỉ không có tổ dân phố'}
    return {'X': ', '.join(thon + [tdp_moi, phuong, TINH_MOI]), 'ma_xa': ma_xa, 'ok': True, 'ly_do': ''}


# ----------------------------------------------------------------------------
# Quy định nhập cachnhap.txt (05/11/2026): X giữ địa chỉ như GCN; Q (địa chỉ người sử dụng hiện tại) ghi theo 2 cấp mới; B theo địa bàn
# ----------------------------------------------------------------------------
TACH_PHAN_RE = re.compile(r'\s*(?:,|\s-\s|\s–\s)\s*')
PREFIX_THON = re.compile(r'^(?:thon|xom|lang|khu|tdp|to dan pho)\s*[:.]?\s*')


@loi_rust.choose('dia_chi_goc')
def goc(dia_chi):
    """Địa chỉ như GCN: bỏ nhãn đầu ("Địa chỉ thửa đất:"), gộp khoảng trắng, bỏ dấu câu cuối — không đổi cấp hành chính."""
    s = str(dia_chi or '').strip()
    m = re.match(r'^([^:]{0,40}):\s*', s)
    if m and ('dia chi' in _f(m.group(1)) or 'thuong tru' in _f(m.group(1))):
        s = s[m.end():]
    return re.sub(r'\s+', ' ', s).strip(' .,;')


def _cau_hinh():
    """Cấu hình địa chỉ 2 cấp của địa bàn đang chọn (config.two_level_address: dia_ban.json → config.ADDRESS_2_LEVEL) hoặc None."""
    return config.two_level_address()


def ma_xa(dia_chi):
    """Mã ĐVHC cấp xã (cột B): địa bàn đã khai mã (data/<tỉnh>/<xã>/dia_ban.json, nút ✎ Mã xã ở thanh bên; dự phòng
    config.ADDRESS_2_LEVEL — config.read_commune_code, ví dụ Cẩm Lý 07519) → mã đó; không thì tra theo phường trong địa chỉ (chuan_hoa — bảng
    2 cấp Việt Yên); không tra được → ''."""
    try:
        ma = config.read_commune_code()
    except Exception:  # noqa: BLE001 — chưa chọn địa bàn (test, dòng lệnh)
        ma = ''
    if ma:
        return ma
    try:
        return chuan_hoa(dia_chi)['ma_xa']
    except (OSError, KeyError, ValueError):
        return ''


def _thon_dia_ban():
    try:
        return list(config.read_villages())
    except Exception:  # noqa: BLE001 — chưa chọn địa bàn (test, dòng lệnh)
        return []


def _thon_cu_dia_ban():
    """Thôn cũ → [thôn mới] theo khóa "old_village" của thon.json (config.read_old_villages: Mỹ Sơn → Liên Phong, Trại Giữa → Trung Tâm…); thôn
    cũ ghi "(một phần)" ở nhiều thôn mới → danh sách nhiều thôn (không tự đổi). Chưa chọn địa bàn / không có khóa → {}."""
    try:
        goc = config.read_old_villages()
    except Exception:  # noqa: BLE001 — chưa chọn địa bàn (test, dòng lệnh)
        return {}
    out = {}
    for moi, cac_cu in goc.items():
        for cu in cac_cu:
            ten = re.sub(r'\(\s*một\s*phần\s*\)', '', str(cu), flags=re.IGNORECASE).strip()
            if ten and moi not in out.setdefault(_f(ten), []):
                out[_f(ten)].append(moi)
    return out


def hai_cap(dia_chi):
    """Địa chỉ thường trú → 2 cấp mới (cột Q) → {'X', 'ok', 'ly_do'}. Địa bàn có cấu hình (config.ADDRESS_2_LEVEL, Cẩm Lý): địa chỉ thuộc
    một xã cũ trong 'xa_cu' → "Thôn <thôn mới>, <xã mới>, <tỉnh mới>"; thôn mới = 'thon_doi' (Triệu, Bưởi → An Đức) hoặc tên thôn trùng
    danh sách thôn của địa bàn (thon.json); 'thon_doi' ghi nhiều thôn mới cho một thôn cũ (thôn cũ tách) → không đổi, lý do nêu các thôn
    mới. Thôn cũ đã gộp (khóa "old_village" của thon.json — Mỹ Sơn → Liên Phong, 14/11/2026) đổi như 'thon_doi'. Còn lại thử bảng 2 cấp
    Việt Yên (chuan_hoa). Không chuyển được → địa chỉ như cũ + lý do.
    Chỉ dò phần xã và thôn; phần sau xã (huyện, tỉnh) bỏ qua — địa chỉ kiểu cũ "…, Xã Cẩm Lý, Tỉnh Bắc Ninh" / "… Bắc Giang" ra cùng
    chuỗi mới theo 'tinh_moi' hiện tại ("Thành phố Bắc Ninh" từ 11/11/2026)."""
    g = goc(dia_chi)
    if not g:
        return {'X': '', 'ok': False, 'ly_do': 'Không có địa chỉ thường trú'}
    cfg = _cau_hinh()
    if cfg:
        parts = [p for p in TACH_PHAN_RE.split(g) if p.strip()]
        xa = {_f(x) for x in [*cfg.get('xa_cu', []), PREFIX_XA.sub('', _f(cfg.get('xa_moi', '')))]}
        vt = next((i for i, p in enumerate(parts) if PREFIX_XA.sub('', _f(p)) in xa), None)
        if vt is not None:
            truoc = parts[:vt]
            thon = next((p for p in truoc if PREFIX_THON.match(_f(p))), truoc[-1] if truoc else '')
            ten = re.sub(r'^\s*(?:thôn|thon|xóm|xom|làng|lang|khu|tdp|tổ dân phố)\s*[:.]?\s*', '', thon.strip(), flags=re.IGNORECASE).strip()
            doi = {_f(k): v for k, v in (cfg.get('thon_doi') or {}).items()}
            ds = {_f(x): x for x in _thon_dia_ban()}
            moi = doi.get(_f(ten)) or _thon_cu_dia_ban().get(_f(ten)) or ds.get(_f(ten))
            cac = moi if isinstance(moi, list) else [moi] if moi else []
            if len(cac) == 1:
                return {'X': f'Thôn {cac[0]}, {cfg["xa_moi"]}, {cfg["tinh_moi"]}', 'ok': True, 'ly_do': ''}
            if cac:                             # thôn cũ tách về nhiều thôn mới: địa chỉ không nói phần nào → người kiểm chọn
                return {'X': g, 'ok': False, 'ly_do': f'thôn "{ten}" cũ đã tách về {", ".join(cac)} — chọn thôn mới bằng tay'}
            return {'X': g, 'ok': False,
                    'ly_do': (f'thôn "{ten}" chưa có trong bảng đổi thôn hay danh sách thôn của địa bàn'
                              if ten else 'địa chỉ không ghi thôn')}
    try:
        kq = chuan_hoa(g)
    except (OSError, KeyError, ValueError):
        kq = {'ok': False, 'ly_do': 'không đọc được bảng tra địa chỉ 2 cấp'}
    if kq['ok']:
        return {'X': kq['X'], 'ok': True, 'ly_do': ''}
    return {'X': g, 'ok': False, 'ly_do': f'{kq["ly_do"]} — sửa tay theo 2 cấp mới (Thôn, Xã, Tỉnh)'}
