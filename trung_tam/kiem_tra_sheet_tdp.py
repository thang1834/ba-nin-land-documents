"""Kiểm tra khô (dry-run) file sheet TDP Việt Yên trước import / trước ánh xạ Drive (#1079, 20/12/2026).

Chỉ ĐỌC file .xlsx tại máy: không ghi DB, không ghi sheet, không gọi Drive. Mục đích là bắt lỗi khuôn
trước khi import thật hoặc trước khi đưa TDP vào ánh xạ `FILE_TDP_MAC_DINH` (trung_tam/sheet_tdp.py) —
lỗi thật đã thấy ở file TDP Thiết Sơn chuẩn hoá 15/12/2026 (227 thửa tờ 328–331): Chi tiết thiếu 1 thửa
so với Đất NN, 7 thửa lệch Thông tin chủ Chi tiết ↔ Đất NN, Danh mục thiếu 'đất đấu thầu', autoFilter
kéo thừa xa quá dòng dữ liệu cuối. Báo cáo chỉ chứa mã tờ-thửa + tên cột + số đếm, không chứa tên chủ
hay dữ liệu cá nhân nào khác, nên dán vào issue/PR được.

Khuôn kỳ vọng (như 5 TDP đã import): sheet Tổng hợp / Chi tiết / Đất ở / Đất NN / Danh mục (Đất khác
tùy chọn), tiêu đề ở dòng 2, dữ liệu từ dòng 3 (dòng ngăn mục "TDP CŨ: …" không có tờ/thửa thì bỏ qua),
cột dò theo tiêu đề dòng 2 chứ không ghim chữ cái — riêng 'Số tờ bản đồ'/'Số thứ tự thửa đất' xuất hiện
hai lần: cặp đầu là 2 cấp (mã tờ-thửa), cặp sau là 3 cấp. Chi tiết là lookup từ sheet tách: cột
Trạng thái / Ghi chú / In lại (và Tờ thửa) phải là công thức, ô gõ trực tiếp là lỗi (trừ ngoại lệ đã
chốt riêng từng TDP như Mỏ Thổ 20/12/2026 — TDP đó không chạy kiểm này cho các cột đã thành giá trị tĩnh).
"""

import hashlib
import unicodedata
from collections import Counter
from pathlib import Path

import openpyxl

from trung_tam.dong_bo_tdp import IN_LAI, TRANG_THAI_DON, chuan
from trung_tam.sheet_tdp import FILE_TDP_MAC_DINH

SHEET_BAT_BUOC = ('Tổng hợp', 'Chi tiết', 'Đất ở', 'Đất NN', 'Danh mục')
SHEET_NGUON = ('Đất ở', 'Đất NN', 'Đất khác')
# Tiêu đề dòng 2 → khóa nội bộ; hai tiêu đề trùng tên lấy theo thứ tự xuất hiện (2 cấp trước, 3 cấp sau).
TIEU_DE = {'Tờ thửa': 'ma', 'Trạng thái': 'trang_thai', 'Xã 2 cấp': 'xa_2', 'Xã 3 cấp': 'xa_3',
           'Thông tin chủ': 'chu', 'Địa chỉ thửa đất chi tiết': 'dia_chi', 'Diện tích (m²)': 'dien_tich',
           'Mã loại đất': 'ma_loai_dat', 'Mã GCN': 'ma_gcn', 'TDP cũ': 'tdp_cu', 'Ghi chú': 'ghi_chu',
           'In lại': 'in_lai'}
TIEU_DE_CAP = {'Số tờ bản đồ': ('to_2', 'to_3'), 'Số thứ tự thửa đất': ('thua_2', 'thua_3')}
COT_LOOKUP_CHI_TIET = ('ma', 'trang_thai', 'ghi_chu', 'in_lai')     # phải là công thức ở Chi tiết
COT_SO_CHI_TIET = ('xa_2', 'xa_3', 'to_3', 'thua_3', 'chu', 'dia_chi', 'dien_tich', 'ma_loai_dat', 'ma_gcn')
TEN_COT = {v: k for k, v in TIEU_DE.items()} | {'to_3': 'Số tờ bản đồ (3 cấp)', 'thua_3': 'Số thứ tự thửa đất (3 cấp)'}
GIOI_HAN_LIET_KE = 100          # mã liệt kê tối đa mỗi mục lỗi; phần còn chỉ đếm


def _so(v):
    """Ô số → float; chữ số có dấu phẩy thập phân cũng nhận; không phải số → None."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).strip().replace(',', '.'))
    except ValueError:
        return None


def _ma(to, thua):
    to, thua = _so(to), _so(thua)
    if to is None or thua is None or not to.is_integer() or not thua.is_integer():
        return ''
    return f'{int(to)}_{int(thua)}'


def _cot(ws):
    """{khóa nội bộ: chỉ số cột 0-based} dò theo tiêu đề dòng 2 của sheet."""
    dem, cot = Counter(), {}
    for i, o in enumerate(ws[2]):
        ten = chuan(o.value)
        if ten in TIEU_DE_CAP:
            cap = TIEU_DE_CAP[ten]
            if dem[ten] < len(cap):
                cot[cap[dem[ten]]] = i
            dem[ten] += 1
        elif ten in TIEU_DE:
            cot.setdefault(TIEU_DE[ten], i)
    return cot


def _doc_sheet(ws):
    """(cot, {mã: {khóa: ô}}, [mã trùng]) — dòng dữ liệu là dòng có đủ tờ + thửa 2 cấp dạng số nguyên."""
    cot = _cot(ws)
    dong, trung = {}, []
    if 'to_2' not in cot or 'thua_2' not in cot:
        return cot, dong, trung
    for r in ws.iter_rows(min_row=3):
        ma = _ma(r[cot['to_2']].value, r[cot['thua_2']].value)
        if not ma:
            continue
        if ma in dong:
            trung.append(ma)
            continue
        dong[ma] = {k: r[i] for k, i in cot.items()}
    return cot, dong, trung


def _liet_ke(ds):
    ds = sorted(ds)
    return ds[:GIOI_HAN_LIET_KE]


def kiem_tra(duong_dan, tdp='', tong_ky_vong=None, ky_vong_to=None):
    """Kiểm tra khô một file sheet TDP → báo cáo dict {ok, loi, canh_bao, thong_ke} (JSON được).

    `tong_ky_vong`: tổng thửa kỳ vọng ở sheet nguồn; `ky_vong_to`: {tờ 2 cấp: số thửa kỳ vọng}.
    Lỗi (ok=False, chặn import/ánh xạ): thiếu sheet/cột, mã trùng, Chi tiết ↔ nguồn lệch tập thửa hay
    lệch giá trị cột tĩnh, ô lookup Chi tiết gõ trực tiếp, trạng thái/in lại ngoài danh mục, Danh mục
    thiếu giá trị, diện tích không phải số dương, tổng/từng tờ lệch kỳ vọng. Cảnh báo (không chặn):
    TDP chưa ánh xạ Drive, chủ trống, Mã GCN trống, autoFilter kéo quá dòng dữ liệu, Tổng hợp lệch.
    """
    p = Path(duong_dan)
    loi, canh_bao = [], []
    wb = openpyxl.load_workbook(p, data_only=False)
    thong_ke = {'tep': p.name, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'tdp': tdp,
                'sheet': list(wb.sheetnames)}

    thieu_sheet = [s for s in SHEET_BAT_BUOC if s not in wb.sheetnames]
    if thieu_sheet:
        loi.append({'loai': 'thieu_sheet', 'sheet': thieu_sheet})
    nguon, chi_tiet = {}, {}
    for ten in (*SHEET_NGUON, 'Chi tiết'):
        if ten not in wb.sheetnames:
            continue
        cot, dong, trung = _doc_sheet(wb[ten])
        thieu_cot = [TEN_COT.get(k, k) for k in (*TIEU_DE.values(), 'to_2', 'thua_2', 'to_3', 'thua_3')
                     if k not in cot and not (k == 'tdp_cu' and ten in SHEET_NGUON)]
        if thieu_cot:
            loi.append({'loai': 'thieu_cot', 'sheet': ten, 'cot': thieu_cot})
        if trung:
            loi.append({'loai': 'ma_trung', 'sheet': ten, 'so': len(trung), 'ma': _liet_ke(trung)})
        if ten == 'Chi tiết':
            chi_tiet = dong
        else:
            for ma in dong:
                if ma in nguon:
                    loi.append({'loai': 'ma_trung_giua_sheet_nguon', 'ma': [ma], 'sheet': ten})
                nguon.setdefault(ma, (ten, dong[ma]))

    thong_ke['thua_nguon'] = len(nguon)
    thong_ke['thua_chi_tiet'] = len(chi_tiet)
    thong_ke['theo_to'] = dict(sorted(Counter(ma.split('_')[0] for ma in nguon).items(), key=lambda x: int(x[0])))
    thong_ke['theo_sheet_nguon'] = dict(Counter(s for s, _ in nguon.values()))
    thong_ke['tdp_cu'] = dict(Counter(chuan(d['tdp_cu'].value) for d in chi_tiet.values() if 'tdp_cu' in d))
    thong_ke['ma_loai_dat'] = dict(Counter(chuan(d['ma_loai_dat'].value) for _, d in nguon.values()
                                           if 'ma_loai_dat' in d))
    thong_ke['chu_trong_nguon'] = sum(1 for _, d in nguon.values() if 'chu' in d and not chuan(d['chu'].value))
    thong_ke['ma_gcn_trong_nguon'] = sum(1 for _, d in nguon.values() if 'ma_gcn' in d and not chuan(d['ma_gcn'].value))

    thieu_o_chi_tiet, thua_o_chi_tiet = set(nguon) - set(chi_tiet), set(chi_tiet) - set(nguon)
    if thieu_o_chi_tiet:
        loi.append({'loai': 'thieu_o_chi_tiet', 'so': len(thieu_o_chi_tiet), 'ma': _liet_ke(thieu_o_chi_tiet)})
    if thua_o_chi_tiet:
        loi.append({'loai': 'thua_o_chi_tiet', 'so': len(thua_o_chi_tiet), 'ma': _liet_ke(thua_o_chi_tiet)})

    # Cột tĩnh Chi tiết phải khớp sheet nguồn từng thửa; cột lookup phải là công thức, không gõ trực tiếp.
    lech, go_truc_tiep = {}, {}
    for ma in set(chi_tiet) & set(nguon):
        _, goc = nguon[ma]
        for k in COT_SO_CHI_TIET:
            if k in chi_tiet[ma] and k in goc and chuan(chi_tiet[ma][k].value) != chuan(goc[k].value):
                lech.setdefault(k, []).append(ma)
    for ma, d in chi_tiet.items():
        for k in COT_LOOKUP_CHI_TIET:
            v = d[k].value if k in d else None
            if v is not None and not (isinstance(v, str) and v.startswith('=')):
                go_truc_tiep.setdefault(k, []).append(ma)
    for k, ds in sorted(lech.items()):
        loi.append({'loai': 'lech_chi_tiet_nguon', 'cot': TEN_COT.get(k, k), 'so': len(ds), 'ma': _liet_ke(ds)})
    for k, ds in sorted(go_truc_tiep.items()):
        loi.append({'loai': 'chi_tiet_go_truc_tiep', 'cot': TEN_COT.get(k, k), 'so': len(ds), 'ma': _liet_ke(ds)})

    # Giá trị nguồn: trạng thái/in lại trong danh mục, diện tích số dương, mã loại đất không trống.
    ngoai_dm, dien_tich_hong, thieu_loai_dat = {}, [], []
    tong_dien_tich = 0.0
    for ma, (_, d) in nguon.items():
        for k, dm in (('trang_thai', TRANG_THAI_DON), ('in_lai', IN_LAI)):
            if k in d and chuan(d[k].value) not in dm:
                ngoai_dm.setdefault(k, []).append(ma)
        dt = _so(d['dien_tich'].value) if 'dien_tich' in d else None
        if dt is None or dt <= 0:
            dien_tich_hong.append(ma)
        else:
            tong_dien_tich += dt
        if 'ma_loai_dat' in d and not chuan(d['ma_loai_dat'].value):
            thieu_loai_dat.append(ma)
    thong_ke['tong_dien_tich_nguon'] = round(tong_dien_tich, 1)
    for k, ds in sorted(ngoai_dm.items()):
        loi.append({'loai': 'ngoai_danh_muc', 'cot': TEN_COT.get(k, k), 'so': len(ds), 'ma': _liet_ke(ds)})
    if dien_tich_hong:
        loi.append({'loai': 'dien_tich_hong', 'so': len(dien_tich_hong), 'ma': _liet_ke(dien_tich_hong)})
    if thieu_loai_dat:
        loi.append({'loai': 'thieu_ma_loai_dat', 'so': len(thieu_loai_dat), 'ma': _liet_ke(thieu_loai_dat)})

    if 'Danh mục' in wb.sheetnames:
        dm = [chuan(c.value) for c in wb['Danh mục']['A'] if chuan(c.value)]
        thong_ke['danh_muc'] = dm
        thieu_dm = [v for v in (*TRANG_THAI_DON[1:], *IN_LAI[1:]) if v not in dm]
        if thieu_dm:
            loi.append({'loai': 'danh_muc_thieu', 'gia_tri': thieu_dm})

    if tong_ky_vong is not None and len(nguon) != tong_ky_vong:
        loi.append({'loai': 'tong_lech_ky_vong', 'ky_vong': tong_ky_vong, 'thuc_te': len(nguon)})
    for to, ky_vong in sorted((ky_vong_to or {}).items(), key=lambda x: int(x[0])):
        thuc_te = thong_ke['theo_to'].get(str(to), 0)
        if thuc_te != ky_vong:
            loi.append({'loai': 'to_lech_ky_vong', 'to': str(to), 'ky_vong': ky_vong, 'thuc_te': thuc_te})

    # Tổng hợp: dòng "Cộng" cột Tổng thửa (dò theo tiêu đề dòng 3) phải khớp số thửa nguồn.
    if 'Tổng hợp' in wb.sheetnames:
        ws = wb['Tổng hợp']
        cot_tong = next((i for i, o in enumerate(ws[3]) if chuan(o.value) == 'Tổng thửa'), None)
        if cot_tong is not None:
            for r in ws.iter_rows(min_row=4, values_only=True):
                if chuan(r[0]) == 'Cộng' and _so(r[cot_tong]) is not None and int(_so(r[cot_tong])) != len(nguon):
                    canh_bao.append({'loai': 'tong_hop_lech', 'tong_hop': int(_so(r[cot_tong])),
                                     'thua_nguon': len(nguon)})

    # autoFilter Chi tiết kéo quá dòng dữ liệu cuối: dấu hiệu file dựng dở / vùng lọc thừa (openpyxl
    # sửa file cũng hay làm hỏng filter — sửa xong phải khôi phục nguyên văn rồi kiểm lại bằng lệnh này).
    if 'Chi tiết' in wb.sheetnames and chi_tiet:
        ws = wb['Chi tiết']
        dong_cuoi = max(d['to_2'].row for d in chi_tiet.values())
        ref = ws.auto_filter.ref or ''
        cuoi_ref = ref.rsplit(':', 1)[-1]
        so_ref = ''.join(c for c in cuoi_ref if c.isdigit())
        if so_ref and int(so_ref) > dong_cuoi:
            canh_bao.append({'loai': 'filter_thua', 'filter': ref, 'dong_du_lieu_cuoi': dong_cuoi})

    if thong_ke['chu_trong_nguon']:
        canh_bao.append({'loai': 'chu_trong', 'so': thong_ke['chu_trong_nguon'],
                         'ghi_chu': 'chủ trống giữ trống khi import, không suy chủ'})
    if tdp:
        anh_xa = FILE_TDP_MAC_DINH.get(unicodedata.normalize('NFC', tdp.strip()))
        thong_ke['anh_xa_drive'] = anh_xa['ten_file'] if anh_xa else None
        if not anh_xa:
            canh_bao.append({'loai': 'chua_anh_xa_drive', 'tdp': tdp,
                             'ghi_chu': 'chưa có file Drive chính thức trong FILE_TDP_MAC_DINH — '
                                        'không đoán sang file TDP khác; có file rồi mới thêm ánh xạ (PR riêng)'})
    return {'ok': not loi, 'loi': loi, 'canh_bao': canh_bao, 'thong_ke': thong_ke}
