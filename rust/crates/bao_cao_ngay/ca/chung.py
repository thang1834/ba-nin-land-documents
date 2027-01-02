"""Phần dùng chung của bộ ca báo cáo ngày (sinh_ca.py, so_ngau_nhien.py): mã hóa giá trị, chụp workbook openpyxl thành JSON, gọi ĐÚNG hàm
của scripts/bao_cao_ngay.py theo tên ca. Bản Python là chuẩn — ở đây không sửa gì của script, chỉ gọi.

Mã hóa giá trị (như crates/loi/ca): dict → {"$d": [[khóa, giá trị]…]} (giữ thứ tự), tuple → {"$t": […]}, set → {"$s": […] đã xếp},
datetime → {"$gio": isoformat}, date → {"$ngay": iso}, float không hữu hạn → {"$thuc": repr}, kiểu khác (time, timedelta) →
{"$khac": [str, bool]}. Lỗi của hàm → {"$loi": [tên ngoại lệ, câu]} (câu chỉ giữ khi là ValueError; ngoại lệ khác bản Rust trả "nhường").

Chụp workbook (chup): {"sheet": [{"ten", "o": [[dòng, cột, giá trị, số kiểu | null, (1 nếu là MergedCell)]], "gop": [vùng], "cao": [[dòng,
cao]], "cot": [[chữ cột, rộng, ẩn]], "khung", "in": [hướng, vừa trang, rộng, cao]}], "kieu": [kiểu], "mac_dinh": kiểu, "mo", "recalculate"};
kiểu = [[phông: tên, cỡ, đậm, màu], [nền: loại, màu], dạng số, [canh: ngang, dọc, xuống dòng], [viền trái, phải, trên, dưới],
[khóa, ẩn]]. Ô có trong "o" khi có giá trị, có kiểu khác mặc định của sổ, hoặc là ô bị gộp; kiểu đánh số theo lần gặp đầu.
"""

import io
import json
import math
import sys
from datetime import date, datetime
from pathlib import Path

GOC = Path(__file__).resolve().parents[4]
if str(GOC / 'scripts') not in sys.path:
    sys.path.insert(0, str(GOC / 'scripts'))

import openpyxl  # noqa: E402
from openpyxl.cell.cell import MergedCell  # noqa: E402
from openpyxl.utils import column_index_from_string  # noqa: E402

import bao_cao_ngay as B  # noqa: E402
import config  # noqa: E402


# ---------------------------------------------------------------- giá trị
def ma_hoa(v):
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, float):
        return v if math.isfinite(v) else {'$thuc': repr(v)}
    if isinstance(v, datetime):
        return {'$gio': v.isoformat()}
    if isinstance(v, date):
        return {'$ngay': v.isoformat()}
    if isinstance(v, dict):
        return {'$d': [[ma_hoa(k), ma_hoa(x)] for k, x in v.items()]}
    if isinstance(v, tuple):
        return {'$t': [ma_hoa(x) for x in v]}
    if isinstance(v, (set, frozenset)):
        return {'$s': sorted(ma_hoa(x) for x in v)}
    if isinstance(v, list):
        return [ma_hoa(x) for x in v]
    return {'$khac': [str(v), bool(v)]}


def giai_ma(v):
    """Ngược của ma_hoa (để dựng lại tham số Python từ ca đã lưu)."""
    if isinstance(v, list):
        return [giai_ma(x) for x in v]
    if not isinstance(v, dict):
        return v
    (k, x), = v.items()
    if k == '$d':
        return {giai_ma(a): giai_ma(b) for a, b in x}
    if k == '$t':
        return tuple(giai_ma(a) for a in x)
    if k == '$s':
        return {giai_ma(a) for a in x}
    if k == '$gio':
        return datetime.fromisoformat(x)
    if k == '$ngay':
        return date.fromisoformat(x)
    if k == '$thuc':
        return float(x)
    raise ValueError(f'không giải mã được {k}')


def loi(e):
    return {'$loi': [type(e).__name__, str(e) if type(e) is ValueError else '']}


# ---------------------------------------------------------------- chụp workbook
def _mau(c):
    rgb = getattr(c, 'rgb', None) if c is not None else None
    return rgb if isinstance(rgb, str) else None


def _kieu(font, fill, so, canh, vien, bao_ve):
    def side(s):
        return s.style if s is not None else None
    return [[font.name, font.sz, font.b, _mau(font.color)],
            [getattr(fill, 'patternType', None), _mau(getattr(fill, 'fgColor', None))],
            so, [canh.horizontal, canh.vertical, canh.wrap_text],
            [side(vien.left), side(vien.right), side(vien.top), side(vien.bottom)],
            [bao_ve.locked, bao_ve.hidden]]


def mac_dinh(wb):
    return _kieu(wb._fonts[0], wb._fills[0], 'General', wb._alignments[0], wb._borders[0], wb._protections[0])


def chup(wb):
    md = mac_dinh(wb)
    kieu, so_kieu, sheet = [], {}, []
    for ws in wb.worksheets:
        o = []
        for (r, c), cell in sorted(ws._cells.items()):
            gop = isinstance(cell, MergedCell)
            v = None if gop else cell.value
            k = _kieu(cell.font, cell.fill, cell.number_format, cell.alignment, cell.border, cell.protection) if cell.has_style else None
            if k == md:
                k = None
            if v is None and k is None and not gop:
                continue
            i = None
            if k is not None:
                khoa = json.dumps(k, ensure_ascii=False)
                if khoa not in so_kieu:
                    so_kieu[khoa] = len(kieu)
                    kieu.append(k)
                i = so_kieu[khoa]
            o.append([r, c, ma_hoa(v), i] + ([1] if gop else []))
        gop = sorted(ws.merged_cells.ranges, key=lambda v: (v.min_row, v.min_col, v.max_row, v.max_col))
        pr = ws.sheet_properties.pageSetUpPr
        sheet.append({
            'ten': ws.title, 'o': o, 'gop': [v.coord for v in gop],
            'cao': [[r, d.height] for r, d in sorted(ws.row_dimensions.items()) if d.height is not None],
            'cot': [[k, d.width, d.hidden] for k, d in sorted(ws.column_dimensions.items(), key=lambda x: column_index_from_string(x[0]))],
            'khung': ws.freeze_panes,
            'in': [ws.page_setup.orientation, pr.fitToPage if pr is not None else None, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight],
        })
    return {'sheet': sheet, 'kieu': kieu, 'mac_dinh': md, 'mo': wb._active_sheet_index, 'tinh_lai': wb.calculation.fullCalcOnLoad}


def luu_mo(wb, **kw):
    """Ghi workbook ra byte rồi mở lại như lượt chạy thật (bao_cao_ngay._open_report)."""
    buf = io.BytesIO()
    wb.save(buf)
    return openpyxl.load_workbook(io.BytesIO(buf.getvalue()), **kw)


# ---------------------------------------------------------------- nguồn giả (MachineSource / DatabaseSource)
def nguon(d):
    """Nguồn giả từ dict d: sheet_village, old_village, parcel_step1, ho_so, thon, nhat_ky_loi; 'handover_count' / 'convert_sheet' có khóa thì nguồn có
    hàm đó (hasattr) — handover_count là {"$loi": câu} thì hàm ném ValueError câu đó."""
    ham = {
        'sheet_village': lambda self: d['to_thon'],
        'old_village': lambda self: d['thon_cu'],
        'parcel_step1': lambda self, nhat_ky: d['thua_buoc1'],
        'dossier_review': lambda self: d['ho_so'],
        'list_village': lambda self: d['thon'],
    }

    def doc_nhat_ky(self):
        if d.get('nhat_ky_loi'):
            raise ValueError(d['nhat_ky_loi'])
        return {}
    ham['read_journal'] = doc_nhat_ky
    if 'so_ban_giao' in d:
        def so_ban_giao(self):
            v = d['so_ban_giao']
            if isinstance(v, dict):
                raise ValueError(v['$loi'])
            return None if v is None else set(v)
        ham['handover_count'] = so_ban_giao
    if 'quy_doi_to' in d:
        ham['convert_sheet'] = lambda self: d['quy_doi_to']
    return type('NguonGia', (), ham)()


def ma_hoa_nguon(d):
    out = {k: ma_hoa(v) for k, v in d.items() if k != 'so_ban_giao'}
    if 'so_ban_giao' in d:
        v = d['so_ban_giao']
        out['so_ban_giao'] = v if isinstance(v, dict) or v is None else sorted(v)
    return out


# ---------------------------------------------------------------- gọi hàm Python theo tên ca
HAM_THUAN = {
    'khoa_tdp': lambda a: B.tdp_key(a['ten']),
    'khop_sheet_tdp': lambda a: B.match_tdp_sheet(a['ten_sheet']),
    'ten_sheet': lambda a: B.sheet_name(a['ten']),
    'chu_thon': lambda a: B.village_owner(a['cap_xa']),
    'so_viet': lambda a: B._written_number(a['n']),
    'cau_phan_khai': lambda a: B.declaration_sentence(a['tk'], a.get('cap_xa', '')),
    'to_cua': lambda a: B._sheet_of(a['ma']),
    'loai_cua': lambda a: B.kind_of(a['b']),
    'khoang_quy_doi': lambda a: B.conversion_range(a['bang']),
    'to_don_quy_doi': lambda a: B.converted_form_sheet(a['ma'], a['khoang'], a['b1'], a['k']),
    'gop_ho_so': lambda a: B.merge_dossiers(a['cac_dong']),
    'nhom_thon_cu': lambda a: B.old_village_group(a['thon'], a['to_thon'], a['thon_cu'], a['quy_doi']),
    'nhom_quy_doi': lambda a: B.conversion_group(a['quy_doi']),
    'nhom_luu_y': lambda a: B.note_group(a['tk'], a['bo_qua'], a.get('cap_xa', '')),
    'so': lambda a: B._number(a['v']),
    'so_tay': lambda a: B._manual_number(a['v']),
    'ngay': lambda a: B._date(a['v']),
}


def _so_lieu_thon(a):
    tk = {}
    out, cb = B.village_figures(nguon(a['nguon']), a['thon'], tk)
    return out, cb, tk


HAM_NGUON = {
    'so_lieu_thon': _so_lieu_thon,
    'so_lieu_hien_tai': lambda a: B.current_figures(nguon(a['nguon']), a['cac_sheet']),
}


def _dien_sheet_thon(wb, a):
    tu_dem = {}
    doi = B.fill_village_sheet(wb[a['sheet']], a['ngay'], a['so_lieu'], a['tu_dem_cu'], tu_dem)
    return doi, tu_dem


def _luot(wb, a):
    """Phần ghi của một lượt chay(): điền, dựng lại hai sheet tờ bản đồ, sheet LƯU Ý (cùng thứ tự, cùng workbook)."""
    kq = B.fill_report(wb, a['ngay'], a['so_lieu'], a['tu_dem_cu'], a['thong_ke'], a.get('cap_xa', ''))
    B.use_locality_sheet(wb, a['thon'], a['to_thon'], a['thon_cu'], a['quy_doi'])
    B.use_note_sheet(wb, a['ngay'], a['thong_ke'], a['bo_qua'], a.get('cap_xa', ''))
    return kq


HAM_SO = {                                            # nhận workbook a['so'] (sửa tại chỗ)
    'dien_sheet_thon': _dien_sheet_thon,
    'cap_nhat_khung': lambda wb, a: B.update_frame(wb, a['thong_ke'], a.get('cap_xa', '')),
    'dien_ky_tu_dong': lambda wb, a: B.fill_auto_sign(wb, a['ngay']),
    'dien_bao_cao': lambda wb, a: B.fill_report(wb, a['ngay'], a['so_lieu'], a['tu_dem_cu'], a['thong_ke'], a.get('cap_xa', '')),
    'dung_sheet_dia_ban': lambda wb, a: B.use_locality_sheet(wb, a['thon'], a['to_thon'], a['thon_cu'], a['quy_doi']),
    'dung_sheet_luu_y': lambda wb, a: B.use_note_sheet(wb, a['ngay'], a['thong_ke'], a['bo_qua'], a.get('cap_xa', '')),
    'ghi_nhap_tay': lambda wb, a: B.write_manual_entry(wb, a['thon'], a['phan_khai'], a['ban_giao'], a['ngay']),
    'ghi_ky': lambda wb, a: B.write_sign(wb, a['ky']),
    'dong_tong_hop': lambda wb, a: B.row_total_box(B._sheet_total(wb)),
    'luot': _luot,
}


class _ChuyenLibreOffice:
    """check_recalculation: thay LibreOffice bằng file đã "tính" sẵn (giá trị ở chỗ công thức) — phần đọc kết quả vẫn là của script."""

    def __init__(self, nd):
        self.nd = nd

    def __enter__(self):
        self.cu = (config.find_libreoffice, B.excel_io.convert_with_libreoffice)
        config.find_libreoffice = lambda *a, **k: 'soffice'
        B.excel_io.convert_with_libreoffice = lambda src, ra: io.BytesIO(self.nd)

    def __exit__(self, *a):
        config.find_libreoffice, B.excel_io.convert_with_libreoffice = self.cu


def goi(ham, a):
    """Chạy hàm Python của ca `ham` với tham số a (đối tượng Python; workbook ở a['so'], read_content / check_recalculation nhận byte ở
    a['nd']). → (vào đã mã hóa, ra đã mã hóa). Bật / tắt config.RELEASE theo a['ban_phat_hanh']."""
    vao = {k: (ma_hoa_nguon(v) if k == 'nguon' else ma_hoa(v)) for k, v in a.items() if k not in ('so', 'nd')}
    cu = config.RELEASE
    config.RELEASE = bool(a.get('ban_phat_hanh'))
    try:
        if ham in HAM_THUAN or ham in HAM_NGUON:
            try:
                return vao, ma_hoa((HAM_THUAN.get(ham) or HAM_NGUON[ham])(a))
            except Exception as e:  # noqa: BLE001 — lỗi cũng là kết quả cần so
                return vao, loi(e)
        if ham == 'tao_mau':
            try:
                wb = B.create_template(a['ten_dia_ban'], a['thon'], a['cap_xa'], a['ky'])
            except Exception as e:  # noqa: BLE001
                return vao, loi(e)
            return vao, {'so': chup(wb), 'kq': None}
        if ham == 'doc_noi_dung':
            vao['so'] = chup(openpyxl.load_workbook(io.BytesIO(a['nd'])))
            try:
                return vao, {'kq': ma_hoa(B.read_content(a['nd']))}
            except Exception as e:  # noqa: BLE001
                return vao, loi(e)
        if ham == 'kiem_tinh_lai':
            vao['so'] = chup(openpyxl.load_workbook(io.BytesIO(a['nd']), data_only=True))
            try:
                with _ChuyenLibreOffice(a['nd']):
                    return vao, {'kq': ma_hoa(B.check_recalculation(b'', {'tdp': dict.fromkeys(a['tdp'])}))}
            except Exception as e:  # noqa: BLE001
                return vao, loi(e)
        wb = a['so']
        vao['so'] = chup(wb)
        try:
            kq = HAM_SO[ham](wb, a)
        except Exception as e:  # noqa: BLE001
            return vao, loi(e)
        return vao, {'so': chup(wb), 'kq': ma_hoa(kq)}
    finally:
        config.RELEASE = cu
