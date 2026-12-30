"""Bộ ca chuẩn của lõi Rust (rust/crates/loi): chạy bản Python, lưu đầu vào và kết quả thành JSON để cargo test và pytest so lại.

Cách dùng (từ gốc dự án):
    python -X utf8 rust/crates/loi/ca/sinh_ca.py            # ca biên + ca ngẫu nhiên → sinh.json (chạy lại khi sửa hàm Python đã chuyển)
    PYTHONPATH=rust/crates/loi/ca python -X utf8 -m pytest tests -q -p ca        # thu mọi lời gọi của bộ test → thu.json, rồi `sinh_ca.py loc`
    BANIN_CA_THU=ui PYTHONPATH=… (như trên)                                      # chỉ thu hàm của ui/core (ca_ui.py) → thu_ui.json
    python -X utf8 rust/crates/loi/ca/ca.py so <file .pyd / .so>                 # chạy lại mọi ca bằng module Rust, không cần thư viện Python nào

Chỉ dữ liệu giả: ca sinh viết trong file này, ca thu lấy từ bộ test (tests/ không dùng hồ sơ thật). Mỗi ca là [vào, ra]; "ra" là giá trị
đã mã hóa, hoặc {"$loi": "ValueError", "cau": "…"}. Mã hóa: tuple {"$t"}, set {"$s"} (đã sắp), dict {"$d": [[khóa, giá trị]…]} (giữ thứ
tự), ngày {"$ngay"}, datetime {"$gio"}, số thực không hữu hạn {"$f"}; kiểu khác không lưu ca.
"""

import importlib
import importlib.machinery
import importlib.util
import json
import math
import os
import sys
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

DAY = Path(__file__).resolve().parent
if str(DAY) not in sys.path:
    sys.path.insert(0, str(DAY))
import ca_ui  # noqa: E402
from ca_ui import HAM_UI  # noqa: E402

GOC = DAY.parents[3]
TOI_DA_MOI_HAM = 400                  # số ca thu từ pytest giữ cho mỗi hàm (chọn đều trong các ca khác nhau)
TOI_DA_TONG = 300_000                 # số ký tự JSON giữ cho mỗi hàm (trang giấy tờ, dòng rà soát dài)
TOI_DA_CO = 6000                      # ca dài hơn từng này ký tự JSON thì bỏ (bản đồ lớn); hàm đọc giấy tờ và dựng dòng: gấp năm

# tên ca → (module, hàm). Tên ca = tên hàm của module Rust `banin_loi`.
HAM = {
    'nfc': ('config', 'nfc'), 'khong_dau': ('config', 'unaccented'), 'chuan_tdp': ('config', 'normalize_tdp'),
    'chuan_hoa_ten': ('config', 'normalize_name'), 'tdp_tu_ten_file': ('config', 'tdp_from_filename'),
    'ten_don_vi': ('config', 'unit_name'), 'loi_ma_phien': ('config', 'session_code_error'), 'loi_don_vi': ('config', 'unit_error'),
    'loi_ma_xa': ('config', 'commune_code_error'), 'chuan_to': ('config', 'normalize_sheet'), 'doc_day_to': ('config', 'read_sheet_range'),
    'chuoi_day_to': ('config', 'sheet_range_string'), 'thon_theo_to': ('config', 'village_by_sheet'),
    'thon_cu_theo_thon_moi': ('config', 'old_village_by_new_village'), 'thon_cua_thua': ('config', 'village_of_parcel'),
    'khoa_ma_ho_so': ('config', 'dossier_code_key'), 'chuan_hoa_ten_cot': ('excel_io', 'normalize_name_column'),
    'strip_accents': ('ocr.extract', 'strip_accents'), 'fold': ('ocr.extract', 'fold'), 'norm_name': ('ocr.extract', 'norm_name'),
    'parse_date': ('ocr.extract', 'parse_date'), 'parse_area': ('ocr.extract', 'parse_area'),
    'clean_upper_name': ('ocr.extract', 'clean_upper_name'), 'khoa_ky_hieu_cu': ('ocr.extract', 'old_symbol_key'),
    'chuan_serial': ('ocr.extract', '_normalize_serial'), 'digits_close': ('ocr.extract', '_digits_close'),
    'khoa_dia_chi': ('ocr.dia_chi', '_f'), 'bo_nhan': ('ocr.dia_chi', '_strip_label'), 'dia_chi_goc': ('ocr.dia_chi', 'root'),
    'dia_chi_chuan_hoa': ('ocr.dia_chi', 'normalize'), 'hai_cap': ('ocr.dia_chi', 'two_levels'),
    'la_cccd': ('ocr.validate', 'is_cccd'), 'la_cmnd': ('ocr.validate', 'is_id_card'), 'ngay': ('ocr.validate', 'to_date'),
    'so_to_thua': ('ocr.validate', 'sheet_parcel_number'), 'chuan_so_vao_so': ('ocr.validate', 'normalize_register_number'),
    'names_close': ('ocr.validate', '_names_close'), 'ten_cut': ('ocr.validate', '_truncated_name'), 'khoa_dia_danh': ('ocr.validate', '_k'),
    'xa_ngoai': ('ocr.validate', '_outside_commune'), 'chon_xa_cu': ('ocr.validate', 'choose_old_commune'),
    'to_thua_bddc': ('ocr.validate', 'sheet_parcel_bddc'), 'la_ma_ddk': ('ocr.don_dkdd', 'is_ddk_code'),
    'tach_ma': ('ocr.don_dkdd', 'split_code'), 'ma_tam': ('ocr.don_dkdd', 'temp_code'), 'c_tu_to_thua': ('ocr.don_dkdd', 'c_from_sheet_parcel'),
    'c_dong': ('ocr.don_dkdd', 'c_row'), 'ma_loai_dat_don': ('ocr.don_dkdd', 'land_type_code'),
    'ten_thu_muc_ho_so': ('ocr.ingest', 'dossier_folder_name'), 'ma_tu_thu_muc': ('ocr.ingest', 'code_from_folder'),
    'nam_sinh': ('ocr.review', 'birth_year'), 'norm_number_text': ('1_process_land_data', 'norm_number_text'),
    'make_key': ('1_process_land_data', 'make_key'), 'primary_land_code': ('1_process_land_data', 'primary_land_code'),
    'get_land_category': ('1_process_land_data', 'get_land_category'), 'khoa_to_thua': ('5_export_ocr_report', 'key_sheet_parcel'),
    'khoa_sap': ('core.tracker_io', 'sort_key'), 'chu_chuan': ('core.doi_chieu_chu', 'normalize_name'),
    'chu_khong_dau': ('core.doi_chieu_chu', 'plain_name'), 'kieu_lech': ('core.doi_chieu_chu', 'mismatch_kind'),
    'khong_dau_gon': ('core.ban_do', 'strip_accents'), 'khoa_sap_to_thua': ('core.ban_do', '_sort_key'),
    'doc_ngay': ('core.ra_soat', 'parse_date'), 'chuan_loai_dat': ('core.ra_soat', 'normalize_land_type'),
    'xa_cu_cua_thon_cu': ('core.tien_do', 'old_commune_for_old_hamlet'),
    'bang_ma': ('ban_do.nhan', 'encoding_name'), 'go_ma_kep': ('ban_do.nhan', 'unwrap_double_encoding'), 'sua_ky_tu_thay': ('ban_do.nhan', 'repair_replacement_chars'),
    'tcvn3_sang_unicode': ('ban_do.nhan', 'tcvn3_to_unicode'), 'giai_ma_texts': ('ban_do.nhan', 'decode_texts'),
    'phan_loai_nhan': ('ban_do.nhan', 'classify'), 'tach_dong': ('ban_do.nhan', 'split_lines'),
    'dien_tich': ('ban_do.hinh_hoc', 'area'), 'tam': ('ban_do.hinh_hoc', 'center'), 'khung_bao': ('ban_do.hinh_hoc', 'bounding_box'),
    'diem_trong_da_giac': ('ban_do.hinh_hoc', 'point_in_polygon'), 'noi_dau_mut': ('ban_do.hinh_hoc', 'join_endpoints'),
    'tach_giao_cat': ('ban_do.hinh_hoc', 'split_intersections'), 'dung_da_giac': ('ban_do.hinh_hoc', 'build_polygons'),
    'la_dong_ddk': ('ocr.don_dkdd', 'is_ddk_row'), 'nguon_goc': ('ocr.validate', 'origin'),
    'ap_dung_nguon_goc': ('ocr.validate', 'apply_origin'), 'cot_giay_to': ('ocr.validate', 'document_column'),
    'cot_bat_buoc': ('ocr.validate', 'required_columns'), 'ly_do_xem_lai': ('ocr.validate', 'review_reason'),
    'classify': ('ocr.validate', 'classify'), 'ap_dung_dia_chi_bddc': ('ocr.validate', 'apply_bddc_address'),
    'parse_gt_page': ('ocr.extract', 'parse_id_doc_page'), 'merge_cards': ('ocr.extract', 'merge_cards'),
    'parse_gcn_pages': ('ocr.extract', 'parse_gcn_pages'), 'loai_trang': ('ocr.don_dkdd', 'page_type'),
    'parse_don_pages': ('ocr.don_dkdd', 'parse_application_pages'), 'ma_tu_don': ('ocr.don_dkdd', 'code_from_application'),
    'build_rows_don': ('ocr.don_dkdd', 'build_application_rows'), 'build_rows': ('ocr.validate', 'build_rows'),
}
HAM.update(HAM_UI)
DOC_TRANG = {'parse_gt_page', 'parse_gcn_pages', 'parse_don_pages'}          # nhận PageRead: ca ghi các trường khác mặc định
TRANG = {'image': '', 'engine': '', 'status': '', 'error': '', 'text': '', 'mean_conf': 0.0, 'text_focus': ''}


class KhongLuu(TypeError):
    pass


def ma_hoa(v):
    if v is None or isinstance(v, (bool, str)) or type(v) is int:
        return v
    if type(v) is float:
        return v if math.isfinite(v) else {'$f': repr(v)}
    if type(v) is datetime:
        return {'$gio': v.isoformat()}
    if type(v) is date:
        return {'$ngay': v.isoformat()}
    if type(v) is list:
        return [ma_hoa(x) for x in v]
    if type(v) is tuple:
        return {'$t': [ma_hoa(x) for x in v]}
    if type(v) in (set, frozenset):
        return {'$s': sorted((ma_hoa(x) for x in v), key=json.dumps)}
    if type(v) is dict:
        return {'$d': [[ma_hoa(k), ma_hoa(x)] for k, x in v.items()]}
    raise KhongLuu(type(v).__name__)


def giai_ma(v):
    if isinstance(v, list):
        return [giai_ma(x) for x in v]
    if isinstance(v, dict):
        (k, x), = v.items()
        return {'$f': float, '$ngay': date.fromisoformat, '$gio': datetime.fromisoformat, '$t': lambda x: tuple(giai_ma(y) for y in x),
                '$s': lambda x: {giai_ma(y) for y in x}, '$d': lambda x: {giai_ma(a): giai_ma(b) for a, b in x}}[k](x)
    return v


def trang_thanh_dict(pr):
    d = {'file': getattr(pr, 'file', ''), 'page': getattr(pr, 'page', 0), 'status': getattr(pr, 'status', 'ok')}
    d.update({k: getattr(pr, k) for k, v in TRANG.items() if getattr(pr, k, v) != v})
    if getattr(pr, 'offsets', None):
        d['words'] = [(w.conf, w.x, w.y, w.w, w.h) for w in pr.words]
        d['offsets'] = list(pr.offsets)
    if getattr(pr, 'alt', None) is not None:
        d['alt'] = trang_thanh_dict(pr.alt)
    return d


def dict_thanh_trang(d):
    """Trang đủ thuộc tính như extract.PageRead (không cần thư viện của dự án)."""
    words = [SimpleNamespace(text='', conf=c, x=x, y=y, w=w, h=h, line=0) for c, x, y, w, h in d.get('words', [])]
    alt = dict_thanh_trang(d['alt']) if 'alt' in d else None
    return SimpleNamespace(**{**TRANG, 'offsets': [], **d, 'words': words, 'alt': alt})


def _nap_duong():
    for d in (GOC / 'ui', GOC / 'scripts'):
        if str(d) not in sys.path:
            sys.path.insert(0, str(d))


def _module(ten):
    if ten.startswith('core.'):
        importlib.import_module('core.paths')
    return importlib.import_module(ten)


def lay_ham(ten):
    """Hàm Python gốc (bỏ vỏ chọn bản của scripts/loi_rust.py)."""
    mod, ham = HAM[ten]
    f = getattr(_module(mod), ham)
    while hasattr(f, '__wrapped__'):
        f = f.__wrapped__
    return f


# ---------------------------------------------------------------- hàm đọc cấu hình ngoài tham số: ca ghi đủ cấu hình đã dùng
def _du_tham_so(ten, a, k):
    """Tham số như bản Rust nhận (cấu hình địa bàn truyền vào thay vì đọc biến toàn cục); None = kiểu gọi không lưu."""
    if ten in HAM_UI:
        return ca_ui.du_tham_so(ten, lay_ham(ten), a, k)
    if ten in ('chon_xa_cu', 'to_thua_bddc'):
        V = sys.modules['ocr.validate']
        ten_so = {'chon_xa_cu': ('dia_chi_goc', 'bang'), 'to_thua_bddc': ('t', 'u', 'dia_chi_goc', 'bang')}[ten]
        du = {'dia_chi_goc': '', 'bang': None, **dict(zip(ten_so, a)), **k}
        a, so = [du[x] for x in ten_so], len(ten_so) - 1
        a[so] = V.sheet_conversion_table() if a[so] is None else a[so]
        return [*a, os.environ.get(V.UNIT_ENV)]
    if ten == 'hai_cap':
        D = sys.modules['ocr.dia_chi']
        return [*a, D._config(), D._locality_villages(), D._locality_old_villages()]
    if ten == 'dung_da_giac':
        return [a[0], bool(k.get('split_cut', False))] if len(a) == 1 and set(k) <= {'split_cut'} else None
    if ten in ('noi_dau_mut', 'tach_giao_cat'):                  # lời gọi bên trong dung_da_giac truyền đủ dung sai mặc định
        return [a[0]] if not k and a[1:] in ((), (0.002,), (0.05, 0.002)) else None
    if ten == 'doc_ngay':
        return [a[0], bool(k.get('nam', a[1] if len(a) > 1 else False))]
    if ten == 'tcvn3_sang_unicode':
        return [a[0], k.get('mac_dinh', a[1] if len(a) > 1 else None)]
    if ten == 'thon_cua_thua':
        return [*a[:4], bool(k.get('theo_cu', a[4] if len(a) > 4 else False))] if len(a) >= 4 else None
    if ten == 'xa_cu_cua_thon_cu':
        return [*a[:2], a[2] if len(a) > 2 else k.get('quy_doi')] if len(a) >= 2 else None
    if ten == 'phan_loai_nhan':
        return [a[0], set(a[1])]
    if ten in DOC_TRANG:
        dau, *con = [*a, *k.values()]
        return [trang_thanh_dict(dau) if ten == 'parse_gt_page' else [trang_thanh_dict(p) for p in dau], *con]
    if ten == 'ap_dung_nguon_goc':
        return [a[0], bool(k.get('keep_in_list', a[1] if len(a) > 1 else False))]
    if ten == 'nguon_goc':
        return [*a[:2], bool(k.get('is_application', a[2] if len(a) > 2 else False))]
    if ten == 'build_rows_don':
        return [*a, k.get('page_number', '')] if len(a) == 6 else list(a) if len(a) == 7 else None
    if ten in ('ap_dung_dia_chi_bddc', 'build_rows'):
        V, D = sys.modules['ocr.validate'], sys.modules['ocr.dia_chi']
        bang, don_vi = V.sheet_conversion_table(), os.environ.get(V.UNIT_ENV)
        if ten == 'ap_dung_dia_chi_bddc':
            goc = a[0].get('_dia_chi_goc', a[0].get('X') or '')
            return [a[0], D.commune_code(D.root(a[0].get('X')) or goc), bang, don_vi]
        dc = {D.root(x['value']) for x in (a[3] or {}).get('dia_chi_thua', [])} | {''}
        tt = {p['thuong_tru']['value'] for p in a[1] if p['thuong_tru']['value']}
        return [*a, {x: D.commune_code(x) for x in sorted(dc)}, {x: D.two_levels(x) for x in sorted(tt)}, bang, don_vi]
    return list(a) if not k else None


def goi_goc(ten, vao):
    """Chạy bản Python với tham số đủ của một ca (đặt tạm cấu hình ngoài tham số cho các hàm đọc nó)."""
    f = lay_ham(ten)
    if ten in HAM_UI:
        return ca_ui.goi_goc(ten, f, vao)
    if ten in ('chon_xa_cu', 'to_thua_bddc'):
        V = sys.modules['ocr.validate']
        *a, don_vi = vao
        cu, cu_bang = V.set_unit(don_vi), V.sheet_conversion_table
        V.sheet_conversion_table = lambda: None
        try:
            return f(*a)
        finally:
            V.set_unit(cu)
            V.sheet_conversion_table = cu_bang
    if ten == 'hai_cap':
        D = sys.modules['ocr.dia_chi']
        dc, cfg, thon, thon_cu = vao
        cu = D._config, D._locality_villages, D._locality_old_villages
        D._config, D._locality_villages, D._locality_old_villages = lambda: cfg, lambda: thon, lambda: thon_cu
        try:
            return f(dc)
        finally:
            D._config, D._locality_villages, D._locality_old_villages = cu
    if ten == 'dung_da_giac':
        return f(vao[0], split_cut=vao[1])
    if ten in DOC_TRANG:
        return f(dict_thanh_trang(vao[0]) if ten == 'parse_gt_page' else [dict_thanh_trang(d) for d in vao[0]], *vao[1:])
    if ten == 'ap_dung_nguon_goc':
        return f(*vao), vao[0]
    if ten in ('ap_dung_dia_chi_bddc', 'build_rows'):
        V, D = sys.modules['ocr.validate'], sys.modules['ocr.dia_chi']
        *a, bang, don_vi = vao
        ma_xa, hai_cap = (a.pop(), None) if ten == 'ap_dung_dia_chi_bddc' else (a.pop(-2), a.pop())
        cu = V.set_unit(don_vi), V.sheet_conversion_table, D.commune_code, D.two_levels
        V.sheet_conversion_table, D.two_levels = lambda: bang, lambda s: hai_cap[s]
        D.commune_code = (lambda s: ma_xa) if hai_cap is None else lambda s: ma_xa.get(s, '')
        try:
            return f(*a)
        finally:
            V.set_unit(cu[0])
            _, V.sheet_conversion_table, D.commune_code, D.two_levels = cu
    return f(*vao)


def _loi(e):
    """ValueError thành {"$loi", "cau"}; FormValueError / FormError (lỗi gắn với ô nhập) thêm "truong"."""
    if hasattr(e, 'field'):
        return {'$loi': 'LoiO', 'cau': str(e), 'truong': e.field}
    return {'$loi': type(e).__name__, 'cau': str(e)}


def ket_qua(ham, *vao):
    """Kết quả đã mã hóa của một lời gọi."""
    try:
        return ma_hoa(ham(*vao))
    except ValueError as e:
        return _loi(e)


def _co_surrogate_le(v):
    """Case có ký tự surrogate lẻ (U+D800..U+DFFF) không ghi được: json.dumps(ensure_ascii=False) + write_text(utf-8) ném
    UnicodeEncodeError, và serde_json cũng từ chối surrogate lẻ trong chuỗi JSON — case đó vốn không parity-test được
    (chuỗi Rust không chứa được surrogate lẻ)."""
    if isinstance(v, str):
        return any(0xD800 <= ord(c) <= 0xDFFF for c in v)
    if isinstance(v, list):
        return any(_co_surrogate_le(x) for x in v)
    if isinstance(v, dict):
        return any(_co_surrogate_le(k) or _co_surrogate_le(x) for k, x in v.items())
    return False


def ghi_ca(tep, theo_ham):
    """Mỗi ca một dòng để git diff đọc được. Bỏ ca chứa surrogate lẻ, kèm dòng in số ca đã bỏ cho từng hàm: ghi
    "\\udc80" dạng escape cũng bị serde_json từ chối, thay ký tự thì làm sai lệch so sánh (ra đã ghi từ vào gốc), nên bỏ là
    cách duy nhất giữ tính đúng đắn của các ca còn lại. Trả về số ca đã ghi."""
    khoi, da_ghi = [], 0
    for ten in HAM:
        if theo_ham.get(ten):
            giu, bo = [], 0
            for c in theo_ham[ten]:
                if _co_surrogate_le(c):
                    bo += 1
                else:
                    giu.append(c)
            if bo:
                print(f'[ca] bỏ {bo} ca chứa ký tự surrogate lẻ ở {ten}')
            if giu:
                dong = (json.dumps(c, ensure_ascii=False, separators=(',', ':')) for c in giu)
                khoi.append(json.dumps(ten) + ': [\n' + ',\n'.join(dong) + '\n]')
                da_ghi += len(giu)
    (DAY / tep).write_text('{\n' + ',\n'.join(khoi) + '\n}\n', encoding='utf-8', newline='\n')
    return da_ghi


# ---------------------------------------------------------------- chạy lại ca bằng module Rust
def doc_ca():
    """(tên hàm, vào đã mã hóa, ra đã mã hóa) của mọi ca."""
    for tep in ('sinh.json', 'thu.json', 'sinh_ui.json', 'thu_ui.json'):
        for ten, ds in json.loads((DAY / tep).read_text(encoding='utf-8')).items():
            for vao, ra in ds:
                yield ten, vao, ra


def ham_rust(m):
    """{tên ca: hàm của module Rust nhận đúng các tham số của ca}."""
    b = json.loads((DAY / 'bang_dia_chi.json').read_text(encoding='utf-8'))
    bang = m.BangDiaChi({k: [tuple(x) for x in v] for k, v in b['tdp']}, {k: {tuple(x) for x in v} for k, v in b['phuong']})
    rieng = {'dia_chi_chuan_hoa': bang.chuan_hoa, 'hai_cap': bang.hai_cap, 'dung_da_giac': lambda doan, tach: m.dung_da_giac(doan, tach_cat=tach),
             'parse_gt_page': lambda d: m.parse_gt_page(dict_thanh_trang(d)),
             'parse_gcn_pages': lambda ds, *a: m.parse_gcn_pages([dict_thanh_trang(d) for d in ds], *a),
             'parse_don_pages': lambda ds: m.parse_don_pages([dict_thanh_trang(d) for d in ds]),
             'ap_dung_nguon_goc': lambda r, giu: (m.ap_dung_nguon_goc(r, giu), r),
             'build_rows': lambda *a: m.build_rows(*a[:5], lambda s: a[5].get(s, ''), a[6].__getitem__, *a[7:])}
    return {ten: rieng.get(ten) or getattr(m, ten) for ten in HAM}


def so_moi_ca(m):
    """Chạy mọi ca qua module Rust → ({hàm: [số ca, nhường bản Python, lệch]}, vài ca lệch)."""
    ham, dem, lech = ham_rust(m), {}, []
    for ten, vao, ra in doc_ca():
        d = dem.setdefault(ten, [0, 0, 0])
        d[0] += 1
        try:
            kq = ket_qua(ham[ten], *giai_ma(vao))
        except (TypeError, m.KhongChac):
            d[1] += 1
            continue
        if kq != ra or ten in HAM_UI and json.dumps(kq) != json.dumps(ra):       # hàm ui/core: so cả kiểu (1 khác 1.0 khác true)
            d[2] += 1
            lech.append((ten, vao, ra, kq))
    return dem, lech[:10]


# ---------------------------------------------------------------- thu từ pytest (-p ca)
_THU, _GOI = {}, {}
_THU_UI = os.environ.get('BANIN_CA_THU') == 'ui'


def _vo(ten, f):
    def goi(*a, **k):
        _GOI[ten] = _GOI.get(ten, 0) + 1
        try:
            vao = _du_tham_so(ten, a, k)
            khoa = json.dumps(ma_hoa(vao), ensure_ascii=True, separators=(',', ':')) if vao is not None else ''
        except (Exception, SystemExit):  # noqa: BLE001 — tham số không lưu được (SystemExit: test chưa chọn địa bàn): chạy như thường
            khoa = ''
        luu = 0 < len(khoa) < TOI_DA_CO * (5 if ten in DOC_TRANG or ten.startswith(('build_rows', 'merge')) else 1)
        try:
            kq = f(*a, **k)
        except ValueError as e:
            if luu:
                _THU.setdefault(ten, {}).setdefault(khoa, _loi(e))
            raise
        if luu:
            try:
                ra = ca_ui.ket_qua(ten, f, a, k, kq) if ten in HAM_UI else (kq, a[0]) if ten == 'ap_dung_nguon_goc' else kq
                _THU.setdefault(ten, {}).setdefault(khoa, ma_hoa(ra))
            except KhongLuu:
                pass
        return kq
    goi.__wrapped__, goi.__name__, goi.__doc__ = f, f.__name__, f.__doc__
    return goi


def pytest_collection_finish(session):
    _nap_duong()
    doi = {}
    for ten, (mod, ham) in HAM.items():
        if (ten in HAM_UI) != _THU_UI:
            continue
        f = getattr(_module(mod), ham)
        doi[id(f)] = (f, _vo(ten, f))
    for m in list(sys.modules.values()):                    # mọi nơi đã `from … import` hàm gốc
        for k, v in list(getattr(m, '__dict__', {}).items()):
            if id(v) in doi and doi[id(v)][0] is v:
                setattr(m, k, doi[id(v)][1])


def pytest_unconfigure(config):
    print('\nSố lời gọi trong bộ test:')
    for ten, n in sorted(_GOI.items(), key=lambda x: -x[1]):
        print(f'  {ten:24} {n:8}  ca khác nhau {len(_THU.get(ten, {}))}')
    ra = {}
    for ten, d in _THU.items():
        ds = sorted(d.items())
        dai = sum(len(k) + len(json.dumps(v)) for k, v in ds)
        ra[ten] = [[json.loads(k), v] for k, v in ds[::max(1, math.ceil(len(ds) / TOI_DA_MOI_HAM), math.ceil(dai / TOI_DA_TONG))]]
    tep = 'thu_ui.json' if _THU_UI else 'thu.json'
    da_ghi = ghi_ca(tep, ra)
    print(f'Đã ghi {da_ghi} ca vào {tep}')


if __name__ == '__main__':
    _spec = importlib.util.spec_from_file_location('banin_loi', sys.argv[2], loader=importlib.machinery.ExtensionFileLoader('banin_loi', sys.argv[2]))
    _m = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_m)
    _dem, _lech = so_moi_ca(_m)
    for _ten, _d in _dem.items():
        print(f'{_ten:24} {_d[0]:6} ca  nhường {_d[1]:4}  lệch {_d[2]:4}')
    for _c in _lech:
        print(*_c)
    sys.exit(1 if _lech else 0)
