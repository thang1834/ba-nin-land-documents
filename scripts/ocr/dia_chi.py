"""
Địa chỉ thửa đất 2 cấp (chốt 23/10/2026): "<Thôn/xứ đồng>, <TDP>, <thị trấn/xã/phường>, <huyện/thị xã>, tỉnh Bắc Giang"
trên GCN → "<Thôn/xứ đồng>, <TDP sau sáp nhập>, <Phường sau sáp nhập>, TP. Bắc Ninh"; mã ĐVHC cấp xã (cột B) lấy theo phường.

Bảng tra ở data/templates/reference (config.TDP_SAP_NHAP_XLSX, DIA_CHI_2_CAP_XLSX):
- "TDP trước sáp nhập 2026.xlsx": cột A "TDP <tên> (<xã cũ> cũ)" → cột B "TDP <tên mới>". Tên TDP trùng nhau ở hai xã cũ
  (TDP Trung) phân biệt bằng phần trong ngoặc, nên tra TDP cần biết xã/thị trấn cũ.
- "Địa chỉ 2 cấp TX. Việt Yên.xlsx": cột A mã xã (text, giữ số 0 đầu), cột B/C/D tên xã–thị trấn–phường các mốc
  1996/2003/2024, cột E phường sau sáp nhập 2025. Tên cũ có ở nhiều mốc đều tra được; một tên cũ ứng với hai phường
  mới (Quảng Minh) thì không đoán, để người kiểm.
Phần thôn/xứ đồng (trước TDP) giữ nguyên văn. Không chuyển được (thiếu TDP/xã, tên không có trong bảng) → giữ địa chỉ
đã bỏ nhãn, báo lý do để đưa vào "Xem lại thông tin". Địa chỉ đã ở dạng 2 cấp chuẩn hóa lại không đổi.
"""

import re
import unicodedata
from functools import lru_cache

import openpyxl

import config
from ocr.extract import fold

TINH_MOI = 'TP. Bắc Ninh'
PREFIX_TDP = re.compile(r'^(?:tdp|to dan pho|to|thon|khu pho|khu|xom|lang|ap)\s+')
PREFIX_XA = re.compile(r'^(?:xa|thi tran|tt|phuong|p)\s*\.?\s+')
PREFIX_BO = re.compile(r'^(?:mot phan\s+)')
NGOAC_RE = re.compile(r'\s*\([^)]*\)\s*')


def _f(s):
    """Khóa tra: NFC trước khi fold (fold giữ độ dài nên dấu rời còn nguyên, không khớp bảng tra), bỏ dấu, gộp khoảng trắng."""
    return re.sub(r'\s+', ' ', fold(unicodedata.normalize('NFC', str(s or '')))).strip(' .')


@lru_cache(maxsize=1)
def bang_tra():
    """→ (tdp, phuong). tdp: tên TDP cũ (đã bỏ dấu/tiền tố) → [(xã cũ hoặc None, 'TDP <mới>')]; phuong: tên xã/thị trấn/phường
    cũ hoặc mới → {('Phường <mới>', mã)}. Tên mới cũng là khóa (để chuẩn hóa lại địa chỉ đã 2 cấp không đổi)."""
    tdp, phuong = {}, {}
    ws = openpyxl.load_workbook(config.TDP_SAP_NHAP_XLSX, read_only=True, data_only=True).worksheets[0]
    for cu, moi in ws.iter_rows(min_row=2, values_only=True):
        if not cu or not moi:
            continue
        m = re.search(r'\(([^)]*)\)', str(cu))
        xa_cu = _f(re.sub(r'\bcu$', '', _f(m.group(1)))) if m else None
        ten = PREFIX_TDP.sub('', _f(NGOAC_RE.sub(' ', str(cu))))
        moi = str(moi).strip()
        tdp.setdefault(ten, []).append((xa_cu, moi))
        tdp.setdefault(PREFIX_TDP.sub('', _f(moi)), []).append((None, moi))
    ws = openpyxl.load_workbook(config.DIA_CHI_2_CAP_XLSX, read_only=True, data_only=True).worksheets[0]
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
