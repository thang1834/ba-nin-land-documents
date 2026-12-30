"""Phần `ui/core` của bộ ca lõi Rust: tên ca → hàm Python, tham số của ca ↔ tham số của hàm (cách mã hóa, cách chạy: ca.py).

Ca nhận dữ liệu thay cho hàm, lớp hay cấu hình mà hàm Python dùng: đối tượng pydantic / DaLam → dict, hàm tra mã → bảng {"<tờ>|<thửa>": mã},
thon.json → danh sách. Hàm ghi thêm vào tham số thì "ra" gồm cả tham số sau khi gọi.
"""

import importlib
import inspect
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from types import SimpleNamespace

HOM_NAY = date(2026, 11, 23)          # "hôm nay" của ca chuan_bi_don

RS, TT, CG = 'core.ra_soat', 'core.tracker_io', 'core.chia_gop_ra_soat'
DC, LO, BD, TD, NF = 'core.doi_chieu_chu', 'core.loc_thong_tin', 'core.ban_do', 'core.tien_do', 'core.nhap_don_form'
_CUNG_TEN = {                         # tên ca = tên hàm
    RS: ('ngay_sinh_tu_o', 'ngay_cho_lich', 'ngay_tu_lich', 'chuoi_dien_tich', 'dien_tich_tu_o', 'gia_tri_widget', 'o_ngay_D', 'gia_tri_D',
         'tinh_thay_doi', 'hang_cho_canh_bao', 'muc_canh_bao', 'ly_do_khong_xoa', 'file_anh', 'dong_chep', 'hang_form', 'c_dong_don',
         'gia_tri_form', 'dong_json', 'dem_loai_dat', 'lua_chon_loai_dat', 'lua_chon', 'dia_chi_cac_thon', 'dia_chi_cua_thon',
         'lua_chon_dia_chi', 'dia_chi_cua_phien', 'vi_tri_gioi_tinh', 'da_lam_cua_phien', 'khop_gia_tri', 'vi_tri_o'),
    TT: ('khoa_tim', 'da_nop_gcn', 'da_nop_don', 'khop_loc_nop', 'ma_mo_ho_so', 'sap_xep', 'cot_thieu', 'check_rules'),
    BD: ('ma_bo_tu_ten', 'xa_cu_cua_bo', 'to_hai_cap', 'to_doi_thua', 'ma_to_thua', 'gop_gd1_theo_tdp', 'ngoai_pham_vi', 'phu_nhat_ky',
         'cap_nhat_tu_nhat_ky', 'cap_nhat_may', 'danh_sach_quy_chu', 'tim_theo_chu', 'ghep_hai_bo', 'geojson', 'geojson_gon', 'ten_bo',
         'so_to_json', 'to_2_cap', 'nhan_to', 'nhan_to_hai_cap', 'khung_bao_wgs84', 'tien_do_doc', 'viec_doc', 'trang_thai_doc',
         'ket_qua_doc', 'tom_tat_ket_qua', 'log_gon'),
    TD: ('dem_dong_so', 'dong_phan_loai', 'dem_phan_loai_dong', 'gop_phan_loai', 'theo_to_thon', 'chuoi_to3', 'chuoi_thon_cu',
         'them_to3_thon_cu', 'theo_to_dia_ban', 'phien_trong', 'dien_ocr', 'viec_tiep_theo', 'theo_thon_tu', 'tong_hop', 'su_kien', 'dau_ky',
         'nhan_ky', 'cac_ky', 'noi_dung_moc', 'chuoi_moc'),
    NF: ('sach', 'canh_bao_anh', 'trang_thai_phien', 'dien_tich_don', 'ket_qua_thua', 'la_don_dien_thoai', 'form_dien_thoai'),
}
HAM_UI = {ten: (mod, ten) for mod, ds in _CUNG_TEN.items() for ten in ds}
HAM_UI.update({
    'gon_ocr': (RS, '_gon'), 'ngay_o': (RS, '_date_parts'), 'so_diff': (TT, 'diff'), 'so_validate': (TT, 'validate'),
    'cg_gia_tri': (CG, 'cell_value'), 'cg_bang_nhau': (CG, 'cells_equal'), 'cg_chu_hien': (CG, 'display_text'), 'kiem_giao': (CG, '_validate_assignments'),
    'ho_so_cua_bang': (CG, 'table_records'), 'lan_chia_json': (CG, 'split_json'), 'gio_hien': (CG, 'display_time'), 'rut_gon': (CG, 'summarize_list'),
    'so_sanh': (CG, 'compare_tables'), 'ket_qua_json': (CG, 'result_json'), 'chua_chon': (CG, 'unresolved_choices'), 'ke_hoach_ghi': (CG, 'write_plan'),
    'chu_gon': (DC, 'compact_text'), 'co_ten': (DC, 'has_name'), 'khoa_giu': (DC, 'keep_key'), 'lap_bang': (DC, 'build_table'), 'dem_lech': (DC, 'count_mismatches'), 'dong_ghi': (DC, 'journal_rows'), 'cau_chuoi': ('core.thong_bao', 'message_from_text'), 'tinh_dien_chu': ('core.don_chu', 'plan_owner_fill'), 'kd': (LO, 'fold_upper'), 'loc_thong_tin': (LO, 'filter_info'), 'trang_thai_thua': (BD, 'parcel_status'),
    'ghep_thua': (BD, 'merge_parcels'), 'khac_nhau': (BD, '_differs'), 'so_ngan': (BD, '_short_number'), 'ma_bo_tu_ten': (BD, 'set_code_from_name'), 'xa_cu_cua_bo': (BD, 'old_commune_of_set'), 'to_hai_cap': (BD, 'two_level_sheets'), 'to_doi_thua': (BD, 'sheet_parcel_pairs'), 'ma_to_thua': (BD, 'parcel_key'), 'gop_gd1_theo_tdp': (BD, 'merge_step1_by_tdp'), 'ngoai_pham_vi': (BD, 'out_of_scope'), 'phu_nhat_ky': (BD, 'overlay_journal'), 'cap_nhat_tu_nhat_ky': (BD, 'updates_from_journal'), 'cap_nhat_may': (BD, 'machine_updates'), 'danh_sach_quy_chu': (BD, 'owner_assignment_list'), 'tim_theo_chu': (BD, 'search_by_owner'), 'ghep_hai_bo': (BD, 'merge_two_sets'), 'geojson_gon': (BD, 'geojson_compact'), 'ten_bo': (BD, 'set_name'), 'so_to_json': (BD, 'sheet_number_from_json'), 'to_2_cap': (BD, 'two_level_sheet'), 'nhan_to': (BD, 'sheet_label'), 'nhan_to_hai_cap': (BD, 'two_level_sheet_label'), 'khung_bao_wgs84': (BD, 'bounds_wgs84'), 'tien_do_doc': (BD, 'read_progress'), 'viec_doc': (BD, 'read_job'), 'trang_thai_doc': (BD, 'read_status'), 'ket_qua_doc': (BD, 'read_result'), 'tom_tat_ket_qua': (BD, 'result_summary'), 'log_gon': (BD, 'compact_log'), 'gio_tu_chu': (TD, '_time'),
    'ten_xa_cu': (TD, 'xa_cu'), 'thua_buoc1': (TD, '_step1_parcels'), 'gom_su_kien': (TD, 'gom'), 'chuan_bi_don': (NF, 'chuan_bi'),
    'chuan_bi_thong_bao': (NF, 'thong_bao'), 'gon_dien_thoai': (NF, '_tidy'), 'loai_dien_thoai': (NF, '_loai'),
})


def _khong_path(x):
    """Đường dẫn file báo cáo (chỉ chuyển qua, không đọc) → tên file."""
    if isinstance(x, Path):
        return x.name
    if type(x) in (list, tuple):
        return type(x)(_khong_path(y) for y in x)
    if type(x) is dict:
        return {k: _khong_path(v) for k, v in x.items()}
    return x


def _paths():
    return importlib.import_module('core.paths')


# ---------------------------------------------------------------- lời gọi thật → tham số của ca (thu từ pytest)
def du_tham_so(ten, f, a, k):
    """None = kiểu gọi không lưu (đọc cấu hình máy, giờ hiện tại…)."""
    b = inspect.signature(f).bind(*a, **k)
    b.apply_defaults()
    t = b.arguments
    ds = list(t.values())
    if ten in ('c_dong_don', 'gia_tri_form') and t['ma_xa'] is None and t.get('la_don', True):
        return None
    if ten == 'lua_chon_dia_chi' and t['theo_thon'] is None or ten in ('gom_su_kien', 'noi_dung_moc') and ds[-1] is None:
        return None
    if ten == 'lua_chon_loai_dat':
        ds[2] = dict(t['dem'] or {})
    if ten == 'dia_chi_cua_thon':
        R = importlib.import_module(RS)
        return [t['thon'], list(_paths().config.read_villages()), R.dia_chi_thon() if t['ds'] is None else t['ds']]
    if ten == 'da_lam_cua_phien':
        if t['nguon'] is None:
            return None
        dl, canh = t['nguon']
        return [t['rows'], None if dl is None else {'ten': dl.ten, 'ma': dl.ma, 'to_thua': dl.sheet_parcel}, canh]
    if ten == 'lap_bang':
        thua = [(x.get('to') or '', x.get('thua') or '') for _, r in t['don_ds'] for x in r.get('thua') or []]
        ds[2] = {f'{a}|{b}': t['ma_cua'](a, b) for a, b in thua}
    if ten in ('dem_dong_so', 'dem_phan_loai_dong'):
        if t['thua'] != {}:
            return None
        return [t['cac_dong'], t['luc']] if ten == 'dem_dong_so' else [t['theo_sheet']]
    if ten == 'dien_ocr':
        ds[4] = t['dem_ho_so']()
    if ten == 'chuan_bi_don':
        return None if t['than'].du_lieu.thoi_diem_ngay[:4] >= '2026' else [t['than'].model_dump(), HOM_NAY]
    if ten == 'chuan_bi_thong_bao':
        return [t['than'].model_dump()]
    if ten == 'ket_qua_thua':
        ds[2] = [{'to': x.to, 'thua': x.thua} for x in t['ds']]
    return _khong_path(ds)


def ket_qua(ten, f, a, k, kq):
    """Kết quả của ca: thêm tham số bị ghi vào."""
    t = inspect.signature(f).bind(*a, **k).arguments
    if ten == 'dem_loai_dat':
        return dict(kq)
    if ten in ('dem_dong_so', 'dem_phan_loai_dong'):
        kq = (kq, t['thua'])
    if ten == 'dien_ocr':
        kq = t['p']
    if ten == 'ghep_hai_bo':
        kq = (t['thua_chinh'], t['thua_phu'], kq)
    return _khong_path(kq)


# ---------------------------------------------------------------- tham số của ca → gọi hàm Python
@contextmanager
def _thay(doi_tuong, ten, gia):
    cu = getattr(doi_tuong, ten)
    setattr(doi_tuong, ten, gia)
    try:
        yield
    finally:
        setattr(doi_tuong, ten, cu)


class _DaLam:
    """da_lam.DoneList từ dict của ca."""

    def __init__(self, d):
        DL = importlib.import_module('da_lam')
        self.name = d['ten']
        self.row_of_code = lambda ma: d['ma'].get(DL.key_code(ma), [])
        self.by_sheet_parcel = lambda to, thua: d['to_thua'].get(DL.parcel_key(to, thua), [])


def goi_goc(ten, f, vao):
    if ten == 'dia_chi_cua_thon':
        with _thay(_paths().config, 'read_villages', lambda: vao[1]):
            return f(vao[0], vao[2])
    if ten == 'da_lam_cua_phien':
        rows, dl, canh = vao
        return f(rows, (None if dl is None else _DaLam(dl), canh))
    if ten == 'lap_bang':
        don_ds, gd1, bang, giu = vao
        return f(don_ds, gd1, lambda to, thua: bang.get(f'{to}|{thua}', ''), giu)
    if ten in ('dem_dong_so', 'dem_phan_loai_dong'):
        thua = {}
        return f(vao[0], thua, *vao[1:]), thua
    if ten == 'dien_ocr':
        p, tk, m, co, n, luc = vao
        f(p, tk, m, co, lambda: n, luc)
        return p
    if ten == 'ghep_hai_bo':
        con = f(*vao)
        return vao[0], vao[1], con
    if ten == 'dem_loai_dat':
        return dict(f(*vao))
    if ten in ('chuan_bi_don', 'chuan_bi_thong_bao'):
        return f(importlib.import_module(NF).DonForm.model_validate(vao[0]))
    if ten == 'ket_qua_thua':
        return f(vao[0], vao[1], [SimpleNamespace(**t) for t in vao[2]])
    return f(*vao)
