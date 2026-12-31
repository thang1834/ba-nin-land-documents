"""Cấu hình địa bàn bằng Rust (rust/crates/cau_hinh) trùng scripts/config.py, da_lam.py, ban_giao.py, tinh_trang.py và phần tên file của
ocr/ingest.py: cùng lời gọi trên cùng cây dữ liệu giả ra cùng kết quả, cùng câu lỗi, cùng byte mọi file ghi ra. Dữ liệu giả.

Gọi bản Rust qua ví dụ `goi` (`cargo build --release -p cau_hinh --examples` trong rust/); chưa dựng thì bỏ qua. Ví dụ `goi` của
bao_cao_ngay cùng tên, cùng thư mục dựng nên dựng crate sau ghi đè bản của crate trước: đặt BANIN_CAU_HINH_GOI trỏ tới bản của cau_hinh
đã chép ra riêng (như BANIN_BAO_CAO_NGAY_GOI của test_bao_cao_ngay) thì test dùng đúng binary dù thư mục dựng đang giữ bản kia."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import openpyxl
import pytest

import ban_giao
import config
import da_lam
import tinh_trang
from ocr import ingest

GIO = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d|\d\d/\d\d/\d{4} \d\d:\d\d')
GOC = Path(__file__).resolve().parents[1]
DB = 'bac_ninh/cam_ly'
TEN = 'goi.exe' if os.name == 'nt' else 'goi'


def tep_goi():
    """Ví dụ `goi` của cau_hinh đã dựng: biến BANIN_CAU_HINH_GOI trỏ tới bản đã chép ra riêng trước (CI chép ở kiem.yml), rồi mới
    tới thư mục dựng của cargo — ở đó chỉ có một tệp goi.exe nên bản dựng sau cùng (cau_hinh hay bao_cao_ngay) thắng."""
    if (p := os.environ.get('BANIN_CAU_HINH_GOI')) and Path(p).is_file():
        return Path(p)
    ung = [Path(g) / k / 'examples' / TEN for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g for k in ('release', 'debug')]
    ung = [u for u in ung if u.is_file()]
    return max(ung, key=lambda u: u.stat().st_mtime, default=None)


def _d(p):
    """Đường dẫn / danh sách đường dẫn → chữ."""
    if isinstance(p, dict):
        return {k: _d(v) for k, v in p.items()}
    if isinstance(p, (list, tuple)):
        return [_d(x) for x in p]
    return str(p) if isinstance(p, Path) else p


def _khai(f):
    return da_lam.read_declare_report(Path(f)) and list(da_lam.read_declare_report(Path(f)).values())


def _da_lam(f, inp):
    d = da_lam.read(Path(f), Path(inp))
    return d and {'ten': d.name, 'sheet': d.sheet, 'ma': d.code, 'to_thua': d.sheet_parcel, 'so_dong': d.row_count,
                  'so_dong_co_khoa': d.row_count_has_key, 'tom_tat': d.summary()}


def _json_lai(vao, ra, thut):
    v = json.loads(Path(vao).read_text(encoding='utf-8'))
    if thut is None:
        Path(ra).write_text(json.dumps(v, ensure_ascii=False), encoding='utf-8')
    else:
        config.write_json(Path(ra), v, indent=thut)


def _ban_giao_dau(ds):
    cot = [f'c{i}' for i in range(len(ds[0]) - 3)]
    cu, ban_giao.DATA_COLUMNS = ban_giao.DATA_COLUMNS, cot
    try:
        return ban_giao.content_fingerprints([{'_ma_ho_so': ma, '_id': o[0], '_trang_thai': o[1], **dict(zip(cot, o[2:]))} for ma, *o in ds])
    finally:
        ban_giao.DATA_COLUMNS = cu


def _thu_muc_dot_gon(ma, d):
    return config.batch_folder(ma, Path(d))


def _ddk(don_vi, db):
    """dkdd_status của địa bàn db (hàm gốc lấy địa bàn đang chọn)."""
    config.set_locality(db, root=config.DATA_ROOT, root_template=config.TEMPLATE_ROOT)
    return config.dkdd_status(don_vi)


def _don_vi(don_vi, db):
    config.set_locality(db, root=config.DATA_ROOT, root_template=config.TEMPLATE_ROOT)
    return config.unit_status(don_vi)


def _o(v):
    """Ô openpyxl → 'loại chữ' như ví dụ goi (số nguyên / số thực theo chữ trong XML như openpyxl)."""
    loai = {bool: 'b', int: 'i', float: 'f', str: 's', datetime: 'd'}.get(type(v), '?')
    return f'{loai} {v}'


def _xlsx(f, chi_tiet=0):
    import excel_io
    wb = openpyxl.load_workbook(f, data_only=True)
    ra = {}
    for ws in wb.worksheets:
        o = [(k, ws._cells[k].value) for k in sorted(ws._cells) if ws._cells[k].value is not None]
        chu = [f'{r},{c} {_o(v)}' for (r, c), v in o]
        bam = hashlib.sha1(json.dumps([chu], ensure_ascii=False).encode('utf-8')).hexdigest()[:16]
        ra[ws.title] = [len(chu), bam, chu if chi_tiet else None]
    ra[''] = excel_io._uncached_formulas(f)
    return ra


def _hang():
    (p,) = config.LLM_PROVIDERS
    assert config.OCR_ENGINE == 'llm' and not config.TESSERACT_ENABLED       # banin buoc-0 viết cho cách chạy này
    return {'UBND_KEYWORDS': config.UBND_KEYWORDS, 'LOCALITY_REGISTRY': config.LOCALITY_REGISTRY, 'TESSDATA_DIR': config.TESSDATA_DIR, 'COMMUNE_LEVEL': config.COMMUNE_LEVEL,
            'PROVINCE_LEVEL': config.PROVINCE_LEVEL, 'LLM': [p['name'], p['base_url'], *p['key_env'], p['model']], 'LLM_DIA_CHI': p['base_url'].split('/')[2]}


R = lambda: config.DATA_ROOT      # noqa: E731
HAM = {
    'duong_dan': lambda db: {k: v for k, v in config.paths(R(), db, root_template=config.TEMPLATE_ROOT).items() if k != 'LOCALITY'},
    'can_dia_ban': lambda: {k: v for k, v in config.require_locality().items() if k != 'LOCALITY'},
    'dat_dia_ban': lambda db: config.set_locality(db, root=R(), root_template=config.TEMPLATE_ROOT) and None,
    'liet_ke_dia_ban': lambda: config.list_localities(R()),
    'chon_dia_ban': lambda: config.choose_locality(R()),
    'chon_tdp': lambda db: config.choose_tdp(db, R()),
    'luu_tdp': lambda db, t: config.save_tdp(db, t, R()),
    'luu_dia_ban': lambda db: config.save_locality(db, R()),
    'luu_ten_dia_ban': lambda db, t, p: config.save_locality_name(db, t, p, R()),
    'thu_muc_dot': _thu_muc_dot_gon,
    'ket_qua_ocr_cu': lambda ma, d: config.old_ocr_result(config.batch_folder(ma, Path(d))),
    'cac_bang_ra_soat': config.review_tables,
    'ten_bang_ra_soat': config.review_table_name,
    'ten_phien': config.session_name,
    'la_bang_chinh': config.is_main_table,
    'la_bang_ra_soat': config.is_review_table,
    'khoa_bang': config.table_key,
    'don_vi_phien': config.session_unit,
    'file_bao_cao': lambda d: sorted(config.report_file(d)),
    'thu_muc_ngay': config.date_folder,
    'doc_thon': config.read_villages,
    'doc_to_thon': config.read_sheet_villages,
    'doc_thon_cu': config.read_old_villages,
    'luu_thon': config.save_villages,
    'doc_ma_xa': lambda f, db: config.read_commune_code(f, db),
    'luu_ma_xa': config.save_commune_code,
    'quy_doi_to': config.convert_sheet,
    'dia_chi_2_cap': config.two_level_address,
    'chuan_quy_doi_to': config.normalize_sheet_conversion,
    'chuan_dia_chi_2_cap': config.normalize_two_level_address,
    'luu_quy_doi_to': config.save_sheet_conversion,
    'luu_dia_chi_2_cap': config.save_two_level_address,
    'luu_ten': config.save_name,
    'don_vi_ocr': lambda t, db, ds: config.ocr_unit(t, db, ds),
    'phien_ocr_cua': config.ocr_session_of,
    'phien_ddk_cua': config.dkdd_session_of,
    'don_vi_khac_cua_phien': lambda f, dv: config.other_unit_of_session({'MANIFEST': Path(f)}, dv),
    'thu_muc_nguon': config.ocr_source_folder,
    'ho_so_da_ocr': lambda chi, d: config.ocr_done_dossier(chi, Path(d)),
    'tinh_trang_don_vi': _don_vi,
    'tinh_trang_ddk': _ddk,
    'thu_muc_bo_ban_do': config.map_set_folder,
    'doc_bo_ban_do': config.read_map_set,
    'bo_ban_do_tu': config.map_set_from,
    'bo_ban_do_mac_dinh': lambda db: config.default_map_set(db, R()),
    'sua_bo_ban_do': lambda d, ma: config.edit_map_set(lambda cfg: cfg.__setitem__('chinh', ma), d)[0],
    'ten_dia_ban': lambda: config.locality_name(R()),
    'ten_co_dau': lambda db: config.accented_name(db, root=R()),
    'cap_xa': config.commune_level_name,
    'cap_tinh': config.province_level_name,
    'cau_hinh_app': lambda db: config.app_config(db, R()),
    'cau_hinh_app_tat_ca': lambda db: config.all_app_config(R(), db),
    'tao_dia_ban': lambda t, p, ma, mt: config.create_locality(t, p, R(), ma, mt),
    'nap_cau_hinh_goi': lambda g: config.load_package_config(g, R()),
    'cau_khai_dia_ban': config.declared_locality_sentence,
    'loi_kho_drive_da_go': config.removed_drive_store_error,
    'parse_name': ingest.parse_name,
    'ten_day_du': ingest.full_name,
    'ten_dich': ingest.destination_name,
    'is_ho_so_folder_name': ingest.is_dossier_folder_name,
    'ma_loai_anh': ingest.image_type_code,
    'ke_hoach_ghep_anh': lambda ds: (lambda n, s: [[[*k, v] for k, v in n.items()], s])(*ingest.image_merge_plan(ds)),
    'phan_tich_nguon': ingest.analyze_source,
    'sap_xep_cay': ingest.sort_tree,
    'inspect_pdf': ingest.inspect_pdf,
    'tim_json_ho_so': ingest.find_dossier_json,
    'safe_stem': ingest.safe_stem,
    'json_lai': _json_lai,
    'da_lam': _da_lam,
    'da_lam_hay_none': lambda f, i: da_lam.hay_none(Path(f), Path(i))[1],
    'da_lam_khai_bao': _khai,
    'da_lam_luu': da_lam.save_declare_report,
    'da_lam_khoa_ma': da_lam.key_code,
    'ban_giao_doc': ban_giao.read_entries,
    'ban_giao_theo_ma': lambda f: ban_giao.latest_by_record(ban_giao.read_entries(f)),
    'ban_giao_bao_cao': lambda f: ban_giao.report_summaries(ban_giao.read_entries(f)),
    'ban_giao_dau': _ban_giao_dau,
    'ban_giao_them': lambda f, bc, hs, ngay, gc: ban_giao.add_report_entries(ban_giao.read_entries(f), bc, hs, datetime.fromisoformat(ngay).date(), gc),
    'ban_giao_ho_so': lambda f, kiem, _s, _n: ban_giao.report_records(f, kiem),
    'tinh_trang': lambda db: tinh_trang.build(R(), db or None),
    'don_sao_luu': lambda d, giu, ngay: config.clean_backups(d, giu, date=ngay),
    'don_thu_muc_tam_sot': config.clean_leftover_temp_folders,
    'hang': _hang,
    'xlsx': _xlsx,
    'find_libreoffice': config.find_libreoffice,
}


def goi_py(ds):
    ra = []
    for ham, *ts in ds:
        try:
            kq = {'kq': HAM[ham](*ts)}
        except (ValueError, OSError, RuntimeError, SystemExit) as e:
            kq = {'loi': [type(e).__name__, str(e)]}
        ra.append(json.loads(json.dumps(kq, default=str)))
    return ra


def goi_rust(ds, root, bien=None, goc=GOC):
    tep = tep_goi()
    if tep is None:
        pytest.skip('chưa dựng ví dụ goi của cau_hinh (cargo build --release -p cau_hinh --examples trong rust/; nếu goi.exe đang là bản của bao_cao_ngay thì dựng lại cau_hinh hoặc đặt BANIN_CAU_HINH_GOI)')
    bo = {config.DATA_ROOT_ENV, 'GTDD_DIA_BAN', 'GTDD_TDP', 'KHO_BACKEND', 'BANIN_GOC', 'NINE_ROUTER_API_KEY'}
    env = {**{k: v for k, v in os.environ.items() if k not in bo}, 'BANIN_GOC': str(goc), config.DATA_ROOT_ENV: str(root), **(bien or {})}
    p = subprocess.run([str(tep)], input='\n'.join(json.dumps(x, ensure_ascii=False) for x in ds) + '\n', capture_output=True, text=True,
                       encoding='utf-8', env=env, timeout=600)
    assert p.returncode == 0, p.stderr
    return [json.loads(d) for d in p.stdout.splitlines()]


def _cay(goc):
    return {p.relative_to(goc).as_posix(): p.read_bytes() if p.is_file() else None for p in sorted(goc.rglob('*'))}


@pytest.fixture
def so(tmp_path, monkeypatch):
    """so(dung_cay, lời gọi): chạy Python trên cây dung_cay(root), dựng lại đúng cây đó rồi chạy Rust; so kết quả từng lời gọi và mọi byte
    của cây sau khi chạy."""
    tep_goi() or pytest.skip('chưa dựng ví dụ goi của cau_hinh (cargo build --release -p cau_hinh --examples trong rust/; nếu goi.exe đang là bản của bao_cao_ngay thì dựng lại cau_hinh hoặc đặt BANIN_CAU_HINH_GOI)')
    for b in ('GTDD_DIA_BAN', 'GTDD_TDP', 'KHO_BACKEND'):
        monkeypatch.delenv(b, raising=False)
    giu = {k: v for k, v in vars(config).items() if k.isupper()}
    root = tmp_path / 'Gốc dữ liệu'

    def chay(dung, ds, bien=None):
        for k, v in (bien or {}).items():
            monkeypatch.setenv(k, v)
        ket = []
        mau = tmp_path / '_cay_mau'
        for ban in ('py', 'rs'):
            shutil.rmtree(root, ignore_errors=True)
            if ban == 'py':     # dựng cây một lần rồi chép: dựng lại thì file openpyxl mang giờ lưu (docProps/core.xml) khác giây
                root.mkdir()
                dung(root)
                shutil.rmtree(mau, ignore_errors=True)
                shutil.copytree(root, mau)
            else:
                shutil.copytree(mau, root)
            da_lam._CACHE.clear()
            config._SMALL_UNIT.clear()
            if ban == 'py':
                config.set_locality(None, root=root, root_template=GOC)
                config.set_locality(config.choose_locality(root), root=root, root_template=GOC)
                kq = goi_py(ds)
            else:
                kq = goi_rust(ds, root, bien)
            ket.append((kq, _cay(root)))
        (py, cay_py), (rs, cay_rs) = ket
        assert len(py) == len(rs) == len(ds)
        for loi_goi, a, b in zip(ds, py, rs):
            a, b = (GIO.sub('GIỜ', json.dumps(x, ensure_ascii=False)) for x in (a, b))     # cả thứ tự khóa, int / float; hai bản chạy lệch giờ
            assert a == b, loi_goi
        assert sorted(cay_py) == sorted(cay_rs)
        for k, v in cay_py.items():
            assert v == cay_rs[k], k
        return py
    yield chay
    vars(config).update(giu)


# ---------------------------------------------------------------- cây giả
def ghi(p, v):
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(v, bytes):
        p.write_bytes(v)
    else:
        p.write_text(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, indent=1), encoding='utf-8')


THON = {'thon': ['An Đức', ' Chợ  Sa ', 'chợ sa', 'CON', 'a/b', '', 5, 'Tứ Sơn'],
        'to_ban_do': {'AN ĐỨC': ['232', 234, '0235', '12.0', 7.0, None, ''], 'Chợ Sa': '1-3', 'Không có': [1], 'Tứ Sơn': [1, 1, '1']},
        'thon_cu': {'An Đức': {'Triệu': ['1', 2], ' Bưởi ': 'x', '': [1]}, 'Chợ Sa': []}}
DIA_BAN = {'ma_xa': '07519', 'ten': ['Bắc Ninh', 'Cẩm Lý mới'], 'da_lam': {'file': 'Bieu 1.xlsx', 'sheet': ' BIEU  01 '},
           'quy_doi_to': {'xa_moi': 'Cẩm Lý', 'xa_cu': [{'ten': 'Vũ Xá', 'to_tu': 1, 'to_den': 47, 'cong': 129, 'to_doi_thua': [130]}]},
           'dia_chi_2_cap': {'xa_moi': 'Phường Cẩm Lý', 'tinh_moi': 'Tỉnh Bắc Ninh', 'xa_cu': ['A', 1, ' '], 'thon_doi': {'T': ['a', 'b'], 'U': 'c'}}}


def cay_day_du(root):
    data = root / 'data'
    ghi(data / 'cau_hinh.json', {'dia_ban': f' {DB} ', 'tdp': {DB: 'An Đức', 'x': 5},
                                 'ten_dia_ban': {'a/b': ['A', 'B'], 'c/d': ['x'], 'bac_ninh/viet_yen': ['BN', 'VY']}, 'khac': [1.5, 1e30]})
    for x in (DB, 'bac_ninh/viet_yen', 'lang_son/z', '_bo/x', 'templates/x', 'chuan/y'):
        (data / x / 'dau_vao').mkdir(parents=True)
    (data / 'bac_ninh' / 'khong_dau_vao' / 'dot').mkdir(parents=True)
    xa = data / DB
    ghi(xa / 'thon.json', THON)
    ghi(xa / 'dia_ban.json', DIA_BAN)
    ghi(data / 'lang_son/z/dia_ban.json', {'ma_xa': '12', 'quy_doi_to': {}, 'dia_chi_2_cap': [], 'ten': ['x']})
    ghi(xa / 'ban_do/bo_ban_do.json', {'chinh': 'mat', 'bo': {'cam_ly': {'ten': '', 'mau': None, 'xa_cu': 'Vũ Xá'}, '2': {'ten': 'Hai'}}})
    for f in ('vu_xa/1.json', 'raw/1.json', '_x/1.json', 'sao_luu/a.json', 'trong/a.txt'):
        ghi(xa / 'ban_do' / f, '{}')
    for ma, dv in (('ocr_an_duc', 'An Đức'), ('ddk_an_duc', 'An Đức'), ('ocr_cu', ''), ('phien 1', 'Chợ/Sa . ')):
        d = xa / 'dot' / ma
        ghi(d / 'manifest.json', {'don_vi': dv, 'files': [{'trang_thai': 'ok'}, {'trang_thai': 'loi'}]})
        ghi(d / 'ra_soat_moi_101010.xlsx', b'x')
        for m in ('AA 00123456', 'bb 1'):
            ghi(d / 'ho_so' / m / f'{m}.json', {'x': 1})
            ghi(d / 'ho_so' / m / f'{m} - GCN.pdf', b'123')
            ghi(d / 'ho_so' / m / '_xong.json', '{}')
        ghi(d / 'ho_so' / '_cu_1' / 'a.json', '{}')
        ghi(d / 'ho_so' / 'khong_json' / 'a.pdf', b'')
        ghi(d / 'tong_ket.json', {'ho_so_chua_xong': {'aa 00123456': 2}})
    ghi(xa / 'dot/ocr_an_duc/Rà soát An Đức.xlsx', b'')
    ghi(xa / 'dot/ocr_cu/ra_soat.xlsx', b'')
    (xa / 'dot/khong_co_gi').mkdir()
    nguon = xa / 'dau_vao/ho_so_quet/An Đức'
    for f in ('AA 00123456/AA 00123456 - GCN.pdf', 'AA 00123456/GT.pdf', 'CC 12345/GCN 1.jpg', 'CC 12345/gt_2.PNG', 'bb 1 - GT.pdf', 'x.zip',
              'sai.pdf', 'a.docx', 'README.md', '~$a.pdf', '.a.pdf', '_bo_qua/a - GCN.pdf', 'DD 999 - DDK.pdf', 'anh.jpg', 'EE 777/IMG.tif'):
        ghi(nguon / f, b'')
    ddk = xa / 'dau_vao/bieu_mau_da_ky/An Đức'
    for f in ('roi.pdf', '.an.pdf', 'CHUACOGIAY_07519_1_2/don.pdf', 'CHUACOGIAY_07519_1_2/cccd.jpg', 'Ông A/_goc/x.pdf', 'Ông B/sub/y.PDF', '_bo/x.pdf'):
        ghi(ddk / f, b'')
    (ddk / 'trống').mkdir()
    ghi(xa / 'dot/ddk_an_duc/ho_so/CHUACOGIAY_07519_1_2/a.json', '{}')
    ghi(xa / 'bao_cao_ocr/18-11-2026/a.xlsx', b'')
    ghi(xa / 'bao_cao_ocr/2026-11-19/d.xlsx', b'')   # thư mục ngày ISO mới (#1041), cũ vẫn đọc
    ghi(xa / 'bao_cao_ocr/1-11-2026/b.xlsx', b'')
    ghi(xa / 'bao_cao_ocr/c.xlsx', b'')


CAC_DB = [DB, 'bac_ninh/viet_yen', 'lang_son/z', 'khong/co']


def test_doc_cau_hinh(so, tmp_path):
    xa = tmp_path / 'Gốc dữ liệu' / 'data' / DB
    ds = [['liet_ke_dia_ban'], ['chon_dia_ban'], ['can_dia_ban'], ['ten_dia_ban'], ['cau_hinh_app_tat_ca', DB], ['loi_kho_drive_da_go']]
    for db in CAC_DB:
        ds += [[h, db] for h in ('duong_dan', 'chon_tdp', 'quy_doi_to', 'dia_chi_2_cap', 'ten_co_dau', 'cap_xa', 'cap_tinh', 'cau_hinh_app',
                                 'bo_ban_do_mac_dinh')]
        ds += [['doc_ma_xa', None, db], ['doc_ma_xa', str(tmp_path / 'Gốc dữ liệu' / 'data' / db / 'dia_ban.json'), db]]
        ds += [['dat_dia_ban', db], ['quy_doi_to'], ['dia_chi_2_cap'], ['doc_ma_xa', None, None], ['can_dia_ban']]
    ds += [['dat_dia_ban', None], ['can_dia_ban'], ['duong_dan', 'Bắc/x'], ['duong_dan', 'a'], ['duong_dan', 'a\\b'], ['dat_dia_ban', "a'b/c"]]
    ds += [[h, str(xa / 'thon.json')] for h in ('doc_thon', 'doc_to_thon', 'doc_thon_cu')] + [['doc_bo_ban_do', str(xa / 'ban_do')]]
    for ma in ('ocr_an_duc', 'ddk_an_duc', 'ocr_cu', 'phien 1', 'khong_co', '..', '', 'a/b', 'x.'):
        ds += [['thu_muc_dot', ma, str(xa / 'dot')], ['ket_qua_ocr_cu', ma, str(xa / 'dot')], ['cac_bang_ra_soat', str(xa / 'dot' / ma)],
               ['don_vi_phien', str(xa / 'dot' / ma)], ['don_vi_khac_cua_phien', str(xa / 'dot' / ma / 'manifest.json'), 'AN  ĐỨC'],
               ['tim_json_ho_so', str(xa / 'dot' / ma)]]
    ds += [['ho_so_da_ocr', chi, str(xa / 'dot')] for chi in (None, ['AA  00123456', 'x'], [])] + [['ho_so_da_ocr', None, str(xa / 'x')]]
    for dv in ('An Đức', 'Không có', 'CON'):
        ds += [['tinh_trang_don_vi', dv, DB], ['tinh_trang_ddk', dv, DB]]
    ds += [['thu_muc_bo_ban_do', 'cam_ly', str(xa / 'a'), str(xa / 'b')], ['file_bao_cao', str(xa / 'bao_cao_ocr')], ['file_bao_cao', str(xa / 'x')],
           ['thu_muc_ngay', str(xa)], ['da_lam_khai_bao', str(xa / 'dia_ban.json')], ['da_lam_hay_none', str(xa / 'dia_ban.json'), str(xa / 'dau_vao/excel')],
           ['find_libreoffice']]
    so(cay_day_du, ds)


def test_bang_trong_ma(so):
    """Bảng chép từ config.py sang Rust: sửa một bên mà quên bên kia thì đỏ ở đây."""
    ds = [['hang']] + [['ten_co_dau', f'{t}/x'] for t in config.STANDARD_PROVINCE_NAME] + [['ten_co_dau', x] for x in config.STANDARD_COMMUNE_NAME]
    for db in {*config.SHEET_CONVERSION, *config.ADDRESS_2_LEVEL, 'a/b'}:
        ds += [[h, db] for h in ('quy_doi_to', 'dia_chi_2_cap', 'cap_xa', 'cap_tinh', 'cau_hinh_app')] + [['doc_ma_xa', None, db]]
    so(lambda r: None, ds)


def test_ten_phien_va_don_vi(so):
    ten = ['', 'An Đức', ' An   Đức. ', 'a/b:c', 'Tổ 1', '...', 'An Đức', 'CON', 'con.txt', '!!!', 'x' * 60, 'Đỗ\u00a0Xá', 'Bích\tĐộng']
    ds = []
    for t in ten:
        ds += [['ten_bang_ra_soat', ma, t] for ma in ('ocr_x', 'ddk_x', '')] + [['ten_phien', 'ddk_x', t]]
        ds += [[h, t] for h in ('phien_ocr_cua', 'phien_ddk_cua')] + [['thu_muc_nguon', t, 'C:/a/./b//c']]
        ds += [['don_vi_ocr', t, DB, []], ['don_vi_ocr', t, None, []], ['don_vi_ocr', t, 'a\\cam_ly/', ['Cẩm  Lý', 'x']]]
    for t in ('ra_soat.xlsx', 'Rà soát An Đức.xlsx', 'Đơn ĐKĐĐ .xlsx', 'Đơn ĐKĐĐ a.xlsx', 'Rà soát a/b.xlsx', 'ra_soat_moi_1.xlsx', 'RA_SOAT_MOI_.XLSX',
              'ra_soat_moi.xlsx', 'Rà soát x.xlsx', 'Rà soát x.xlsx.xlsx'):
        ds += [[h, t] for h in ('la_bang_chinh', 'la_bang_ra_soat', 'khoa_bang')]
    ds += [['cau_khai_dia_ban', m] for m in ('thon', 'to', 'thon_cu', 'ma_xa', 'dia_ban')]
    so(lambda r: None, ds)


TEN_FILE = ['AA 00100007-GCN.pdf', 'aa 00100007 - gt.PDF', 'CV 300012_GCN thửa 221_1.pdf', 'GCN.pdf', 'GT 2.pdf', 'GCN1.pdf', 'GTN.pdf', 'GT_.pdf',
            '-GCN.pdf', 'x-DDK.pdf', 'x TBXN y.pdf', 'GCN-GT.pdf', 'a-GCN-GT.pdf', 'a - GCN - Nháp Thử.pdf', 'a  b -  GCN  .pdf', 'a.pdf', 'GCN',
            'a-GCN.pdf.pdf', 'GCNÁ.pdf', 'GCN²x.pdf', 'GT x.pdf', 'a\u00a0-\u00a0GT.pdf', 'GCNfile.pdf', 'GCN (2).pdf', 'GCN.x.pdf', 'GT', 'IMG_1.jpg',
            'Đơn-GCN.pdf', 'CV1-GCN.pdf', 'GCN.PDF', 'gcn 3.pdf', 'GT-1-2.pdf', 'An Đức-GT.pdf']
THU_MUC = ['', 'CV 300012', 'cv300012', 'Bích Động', 'COM1', 'x1.', '_a1', 'AB 12', 'ABCD 1234', 'Bộ 1/CV 300012', 'CV 300012/AA 111']


def test_ten_file_quet(so):
    ds = []
    for t in TEN_FILE:
        ds.append(['parse_name', t])
        for tm in THU_MUC:
            rel = f'{tm}/{t}'.lstrip('/')
            ds += [['ten_day_du', t, tm], ['ten_dich', rel], ['ma_loai_anh', rel.replace('.pdf', '.jpg')]]
    ds += [['is_ho_so_folder_name', t] for t in [*THU_MUC, 'A 123', 'abc\u00a0123456789', 'ab 1234567890', 'a  123', ' a123 ', 'a١٢٣']]
    tat_ca = [f'{tm}/{t}'.lstrip('/') for tm in THU_MUC for t in [*TEN_FILE, 'x.zip', 'README.txt', 'a.tmp', 'b.part', '~$c.pdf', '.d.jpg', 'CV 1 - GT 1.png']]
    tat_ca += [x.replace('.pdf', '.jpg') for x in tat_ca] + ['_bo_qua/a - GCN.pdf', 'a/_anh_da_ghep/CV 1 - GT.jpg', 'a\\CV 2\\GCN.pdf']
    ds += [['phan_tich_nguon', tat_ca], ['ke_hoach_ghep_anh', tat_ca], ['phan_tich_nguon', []]]
    ds += [['safe_stem', t] for t in ('AA 00100007', '', '  ', 'a_ b', '/a/', 'a::b', '__', 'Đ 1')]
    ds += [['da_lam_khoa_ma', t] for t in ('CV 300012', ' cv  300012 ', 'UBND xã', '', 'a²', 'x:1')]
    so(lambda r: None, ds)


def test_sap_xep_cay(so, tmp_path):
    def dung(root):
        for f, v in {'AA 111-GCN.pdf': b'1', 'bo/AA 111-GT.pdf': b'2', 'AA 111/AA 111-GCN.pdf': b'1', 'BB 222/AA 333-GT.pdf': b'3', 'CC 444/GCN.pdf': b'4',
                     'CC 444/GT 2.pdf': b'5', 'sai.pdf': b'', 'x-DDK.pdf': b'', 'DD 555 - GT.pdf': b'a', 'DD 555/dd 555 - gt.pdf': b'b',
                     '_bo_qua/EE 1-GT.pdf': b'', 'a.txt': b''}.items():
            ghi(root / 'quet' / f, v)
    so(dung, [['sap_xep_cay', str(tmp_path / 'Gốc dữ liệu' / 'quet')], ['sap_xep_cay', str(tmp_path / 'khong_co')]])


def test_ghi_cau_hinh(so, tmp_path):
    r = tmp_path / 'Gốc dữ liệu'
    xa = r / 'data' / DB
    f_db, f_thon, hs = str(xa / 'dia_ban.json'), str(xa / 'thon.json'), str(xa / 'dau_vao/ho_so_quet')
    xa_cu = [{'ten': ' Vũ  Xá ', 'to_tu': '1', 'to_den': 47, 'cong': '129', 'to_doi_thua': '130-133, 5A'}, {'ten': 'Đan Hội', 'to_tu': 1, 'to_den': '74'}]
    bang = [None, {}, [], {'mac_dinh': [{'to_tu': 1, 'to_den': 2, 'cong': -3}, {'to_tu': ' 55 ', 'to_den': '9_999', 'cong': None}]},
            {'mac_dinh': [1]}, {'mac_dinh': [{'to_tu': 0, 'to_den': 1}]}, {'mac_dinh': [{'to_tu': 5, 'to_den': 1}]}, {'mac_dinh': [{'to_tu': 'x', 'to_den': 1}]},
            {'mac_dinh': [{'to_tu': 1.0, 'to_den': 1}]}, {'mac_dinh': [{'to_den': 1}]}, {'mac_dinh': 5}, {'mac_dinh': [1], 'xa_cu': [1]},
            {'xa_cu': xa_cu, 'xa_moi': ' Cẩm  Lý ', 'thon_xa_cu': {' An  Đức ': 'đan hội', '': 'x', 'y': ''}}, {'xa_cu': xa_cu, 'thon_xa_cu': {'a': 'không'}},
            {'xa_cu': [xa_cu[0], xa_cu[0]]}, {'xa_cu': [{}]}, {'xa_cu': ['x']}, {'xa_cu': [{'ten': 'a', 'to_tu': 1, 'to_den': 2, 'to_doi_thua': 'x!'}]},
            {'xa_cu': xa_cu, 'thon_xa_cu': [1]}, {'xa_cu': [{'ten': 'a', 'to_tu': True, 'to_den': 2}]},
            {'xa_cu': [{'ten': 'a', 'to_tu': 1, 'to_den': 2, 'to_doi_thua': [1, '3-4', 'x']}]},
            {'xa_cu': [{'ten': 'Minh Đức', 'to_tu': 1, 'to_den': 95, 'cong': 230}, {'ten': 'Minh Đức', 'to_tu': 101, 'to_den': 106, 'cong': 225},
                       {'ten': 'Minh Đức', 'to_tu': 97, 'to_den': 97, 'cong': 0}], 'xa_moi': 'Việt Yên'},   # một xã cũ nhiều khoảng không giao nhau
            {'xa_cu': [{'ten': 'A', 'to_tu': 1, 'to_den': 10}, {'ten': 'A', 'to_tu': 10, 'to_den': 20}]},    # cùng tên, khoảng giao nhau → lỗi
            {'xa_cu': [{'ten': 'A', 'to_tu': 1, 'to_den': 95}, {'ten': 'A', 'to_tu': 96, 'to_den': 100}]}]  # cùng tên, khoảng kề nhau → được
    cfg = [{'xa_moi': ' xã  Cẩm Lý', 'tinh_moi': 'tỉnh BN', 'xa_cu': ['A', ' a ', 'B', 1, ''], 'thon_doi': {' T ': ['x', 'X ', 'y'], 'U': 'z', 'V': [], 'W': 5, '': 'q'}},
           {}, [], {'xa_moi': 'Cẩm Lý', 'tinh_moi': 'Tỉnh x'}, {'xa_moi': 'Xã a', 'tinh_moi': 'x'}, {'xa_moi': 'Xã a', 'tinh_moi': 'Tỉnh b', 'xa_cu': 'x'},
           {'xa_moi': 'Xã a', 'tinh_moi': 'Tỉnh b', 'thon_doi': [1]}, {'xa_moi': 'Đặc khu a', 'tinh_moi': 'Thành phố b'}]
    ds = [['chuan_quy_doi_to', b] for b in bang] + [['chuan_dia_chi_2_cap', c] for c in cfg]
    ds += [['luu_quy_doi_to', b, f_db] for b in (bang[3], bang[12], bang[4], {}, None, bang[-3])]
    ds += [['luu_dia_chi_2_cap', c, f_db] for c in (cfg[0], cfg[3], None, cfg[7])]
    ds += [['luu_ma_xa', m, f_db] for m in ('07519', ' 12345 ', '', '1', 'abcde', '٠٧٥١٩')]
    ds += [['luu_ten', a, b, f_db] for a, b in ((' Bắc  Ninh', 'Cẩm Lý'), ('', 'x'))]
    ds += [['da_lam_luu', f, s, f_db] for f, s in (('a.xlsx', ' BIEU  01'), (' ', ''), ('b.xlsx', ''))]
    ds += [['luu_thon', ['An Đức', ' Chợ  Sa', 'an đức', ''], f_thon, hs, None, None], ['luu_thon', ['a/b'], f_thon, hs, None, None],
           ['luu_thon', ['An Đức', 'Mới'], f_thon, hs, {'an  đức': '232, 234-236; 240', 'Mới': [1, '02', None], 'Lạ': [1]}, None],
           ['luu_thon', ['An Đức', 'Mới'], f_thon, hs, None, {'MỚI': {'Cũ 1': '1-3', ' ': [1], 'Cũ 2': [4, 4]}, 'An Đức': 5}],
           ['luu_thon', ['An Đức'], f_thon, hs, {'An Đức': 'x!'}, None], ['luu_thon', ['An Đức'], f_thon, hs, None, {'An Đức': {'a': '9-1'}}],
           ['luu_thon', [], f_thon, hs, None, None]]
    ds += [['luu_tdp', DB, 'An Đức'], ['luu_dia_ban', 'bac_ninh/viet_yen'], ['luu_ten_dia_ban', 'x/y', 'X', 'Y'], ['luu_tdp', 'a/b', '']]
    ds += [['sua_bo_ban_do', str(xa / 'ban_do'), 'vu_xa'], ['doc_bo_ban_do', str(xa / 'ban_do')]]
    ds += [['bo_ban_do_tu', d, co] for d in ({}, None, [], {'bo': {'a': 1}}, {'bo': [1]}, {'chinh': 'b', 'bo': {'a': {}, 'b': {'xa_cu': ''}}})
           for co in ([], ['c', 'raw', '_d', 'a', 'e', 'f', 'g', 'h', 'i'])]
    ds += [['tao_dia_ban', *x] for x in (('Lạng Sơn', 'Cao Lộc', '00123', None), ('lang_son', 'x', '', None), ('Tên khác', 'Y', '', 'lang_son'), ('!', 'x', '', None),
                                        ('a', 'b', '12', None), ('Lạng Sơn', 'Cao Lộc', '', None))]
    so(cay_day_du, ds)


def test_json_hong(so, tmp_path):
    """File JSON hỏng: đọc như không có, sửa thì JsonHong và giữ nguyên file. BOM cũng là hỏng, như bản Python."""
    xa = tmp_path / 'Gốc dữ liệu' / 'data' / DB
    f_db, f_thon = str(xa / 'dia_ban.json'), str(xa / 'thon.json')
    ds = [['doc_thon', f_thon], ['doc_to_thon', f_thon], ['doc_thon_cu', f_thon], ['doc_ma_xa', f_db, DB], ['quy_doi_to', DB], ['luu_ma_xa', '07519', f_db],
          ['luu_thon', ['a'], f_thon, str(xa / 'hs'), None, None], ['luu_thon', ['a'], f_thon, str(xa / 'hs'), {}, None], ['da_lam_luu', 'a.xlsx', '', f_db],
          ['sua_bo_ban_do', str(xa / 'ban_do'), 'a'], ['doc_bo_ban_do', str(xa / 'ban_do')], ['chon_dia_ban'], ['ten_dia_ban'], ['chon_tdp', DB],
          ['luu_tdp', DB, 'x'], ['cau_hinh_app', DB], ['tinh_trang_don_vi', 'An Đức', DB], ['don_vi_phien', str(xa / 'dot/ocr_an_duc')]]
    for nd in (b'', b'{', b'\xef\xbb\xbf{"thon": ["a"], "ma_xa": "11111"}', b'\xff\xfe', b'{"thon": ["a",]}', b'{"a": 1} x', b"{'a': 1}"):
        def dung(root):
            for f in ('thon.json', 'dia_ban.json', 'ban_do/bo_ban_do.json', 'dot/ocr_an_duc/manifest.json', 'dot/ocr_an_duc/tong_ket.json'):
                ghi(root / 'data' / DB / f, nd)
            ghi(root / 'data/cau_hinh.json', nd)
            ghi(root / 'data' / DB / 'dau_vao/ho_so_quet/An Đức/AA 111 - GCN.pdf', b'')
        so(dung, [x for x in ds if nd != b'\xff\xfe' or x[0] not in ('luu_ma_xa', 'luu_thon', 'da_lam_luu', 'sua_bo_ban_do')])


def test_json_trung_byte(so, tmp_path):
    r = tmp_path / 'Gốc dữ liệu'
    v = {'số': [0, -1, 1.0, 1e16, 1.5e-7, 0.1 + 0.2, 2**70, -0.0, float('inf'), float('nan')], 'chữ': 'Đ\u0007\t\n\r"\\/😀\u007f\u2028', 'rỗng': [[], {}, '', None],
         'đúng': [True, False], 'lồng': {'a': {'b': [{'c': []}]}}}

    def dung(root):
        ghi(root / 'a.json', json.dumps(v, ensure_ascii=True))
        ghi(root / 'b.json', '{"a": 1, "b": 2, "a": {"x": 1E5, "y": -0, "z": 12345678901234567890}}')
    so(dung, [['json_lai', str(r / f'{f}.json'), str(r / f'{f}_{t}.json'), t] for f in 'ab' for t in (None, 1, 2)])


def test_bien_moi_truong(so):
    ds = [['chon_dia_ban'], ['chon_tdp', DB], ['can_dia_ban'], ['loi_kho_drive_da_go'], ['quy_doi_to']]
    so(cay_day_du, ds, {'GTDD_DIA_BAN': ' bac_ninh/viet_yen ', 'GTDD_TDP': ' Tổ  1 ', 'KHO_BACKEND': ' Drive'})


def test_kho_drive_trong_cau_hinh(so):
    so(lambda r: ghi(r / 'data/cau_hinh.json', {'kho': ' DRIVE '}), [['loi_kho_drive_da_go'], ['can_dia_ban']])


def test_khoa_api_va_ban_dong_goi(tmp_path):
    """.secrets/khoa_api.env bổ sung biến còn thiếu; PHIEN_BAN.txt cho biết loại gói."""
    goc = tmp_path / 'goc'
    (goc / 'data/templates').mkdir(parents=True)
    ghi(goc / '.secrets/khoa_api.env', '# x\n\nNINE_ROUTER_API_KEY = "a=b"\nGTDD_DIA_BAN=bac_ninh/cam_ly\nNINE_ROUTER_API_KEY=sau\nKHONG\n')
    ghi(goc / 'PHIEN_BAN.txt', f'1\n{config.NO_OCR_ATTACHMENT_MARKER}\n')
    kq = goi_rust([['nap'], ['cau_khai_dia_ban', 'thon'], ['cau_khai_dia_ban', 'dia_ban']], tmp_path / 'du_lieu', goc=goc)
    nap = kq[0]['kq']
    assert nap['NINE_ROUTER_API_KEY'] == 'a=b' and nap['LOCALITY'] == DB and nap['PROJECT_ROOT'] == str(goc)
    assert [nap[k] for k in ('RELEASE', 'REVIEW_ONLY', 'RENAME_ONLY', 'NO_OCR_ATTACHMENT', 'NO_OCR')] == [True, False, False, True, True]
    assert 'nhờ quản trị viên khai danh sách thôn' in kq[1]['kq'] and 'bản cài có kèm địa bàn' in kq[2]['kq']
    assert goi_rust([['nap']], tmp_path, {'NINE_ROUTER_API_KEY': 'co'}, goc)[0]['kq']['NINE_ROUTER_API_KEY'] == 'co'


def test_nap_cau_hinh_goi(so, tmp_path):
    r = tmp_path / 'Gốc dữ liệu'

    def dung(root):
        for f in ('dia_ban.json', 'thon.json'):
            ghi(root / 'goi/cau_hinh_dia_ban/bac_ninh/cam_ly' / f, {'ma_xa': '07519', 'thon': ['An Đức']})
        ghi(root / 'goi/cau_hinh_dia_ban/Tên Sai/x/thon.json', {})
        ghi(root / 'data' / DB / 'thon.json', {'thon': ['Máy đã sửa']})
    so(dung, [['nap_cau_hinh_goi', str(r / 'goi')], ['luu_ma_xa', '11111', str(r / 'data' / DB / 'dia_ban.json')], ['nap_cau_hinh_goi', str(r / 'goi')],
              ['nap_cau_hinh_goi', str(r / 'khong_co')]])


# ---------------------------------------------------------------- đã làm, bàn giao, tình trạng
def bieu_1(p, dong_tieu_de=2, so_thu_tu=True, sheet='BIEU 01'):
    """Biểu 1 giả: B..W, tiêu đề ở dòng dong_tieu_de; V, W là tờ / thửa BĐĐC."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    td = {3: 'Số phát hành  GCN', 8: 'Họ và tên chủ sử dụng/ Họ tên người đại diện', 19: 'Địa chỉ thửa đất', 22: 'Số hiệu tờ trên bản đồ\nđịa chính',
          23: 'Số thứ tự thửa trên bản đồ địa chính'}
    for c, t in td.items():
        ws.cell(dong_tieu_de, c, t)
    r = dong_tieu_de + 2
    if so_thu_tu:
        for c in range(2, 24):
            ws.cell(r, c, c - 1)
        r += 1
    hang = [('CV 300012', 'Nguyễn Văn A', 'Thôn Triệu', '047', 12), (' cv  300012 ', None, None, 47.0, '12.0'), ('UBND xã', 'UBND', '', 5, 6),
            (None, None, None, '', 7), ('AA 00123456', 'Nguyễn B', 12.5, 'x1', None), (123456, True, datetime(2020, 1, 2), 1, 2), td.values()]
    for ma, chu, dc, to, thua in hang:
        for c, v in ((3, ma), (8, chu), (19, dc), (22, to), (23, thua)):
            ws.cell(r, c, v)
        r += 1
    p.parent.mkdir(parents=True, exist_ok=True)
    wb.save(p)


def test_da_lam(so, tmp_path, monkeypatch):
    xa = tmp_path / 'Gốc dữ liệu' / 'data' / DB
    f, inp = str(xa / 'dia_ban.json'), str(xa / 'dau_vao/excel')
    monkeypatch.setattr(da_lam, '_cache_file', lambda p: None)         # file đệm mang giờ sửa của file: so riêng ở test dưới

    for kieu, sheet in (((2, True), 'BIEU 01'), ((1, False), 'biểu  x'), ((5, True), '')):
        def dung(root):
            ghi(xa / 'dia_ban.json', {'da_lam': {'file': 'Bieu 1.xlsx', 'sheet': sheet}})
            bieu_1(xa / 'dau_vao/excel/Bieu 1.xlsx', *kieu, sheet or 'BIEU 01')
        kq = goi_hai(so, dung, [['da_lam', f, inp], ['da_lam_hay_none', f, inp]], xa)
        assert kq[0]['kq']['so_dong'] >= 5

    def thieu(root):
        ghi(xa / 'dia_ban.json', {'da_lam': {'file': 'a.xlsx', 'sheet': 'S'}})
        wb = openpyxl.Workbook()
        wb.active['A1'] = da_lam.MAP_SHEET_COLUMN
        wb.save(root / 'a.xlsx')
        (xa / 'dau_vao/excel').mkdir(parents=True)
        shutil.copy(root / 'a.xlsx', xa / 'dau_vao/excel/a.xlsx')
        wb.active.title = 'S'
        wb.save(xa / 'dau_vao/excel/b.xlsx')
    goi_hai(so, thieu, [['da_lam', f, inp], ['da_lam_hay_none', f, inp], ['da_lam_luu', 'b.xlsx', 'S', f], ['da_lam', f, inp],
                        ['da_lam_luu', 'khong_co.xlsx', 'S', f], ['da_lam', f, inp], ['da_lam_luu', '', '', f], ['da_lam', f, inp]], xa)


def goi_hai(so, dung, ds, xa):
    """so() mà bỏ file đệm đã làm (bản Rust ghi, bản Python bị tắt) khỏi phần so cây."""
    import importlib
    m = importlib.import_module(__name__)
    goc = m._cay
    m._cay = lambda g: {k: v for k, v in goc(g).items() if '_he_thong' not in k and not k.endswith('.xlsx')}
    try:
        return so(dung, ds)
    finally:
        m._cay = goc


def test_da_lam_dung_chung_file_dem(tmp_path, monkeypatch):
    """File đệm data/_he_thong/da_lam/ của hai bản trùng byte: bản này ghi, bản kia đọc được."""
    if tep_goi() is None:
        pytest.skip('chưa dựng ví dụ goi của cau_hinh (cargo build --release -p cau_hinh --examples trong rust/; nếu goi.exe đang là bản của bao_cao_ngay thì dựng lại cau_hinh hoặc đặt BANIN_CAU_HINH_GOI)')
    xa = tmp_path / 'data' / DB
    ghi(xa / 'dia_ban.json', {'da_lam': {'file': 'Bieu 1.xlsx', 'sheet': 'BIEU 01'}})
    bieu_1(xa / 'dau_vao/excel/Bieu 1.xlsx')
    wb = openpyxl.load_workbook(xa / 'dau_vao/excel/Bieu 1.xlsx')
    for r in wb['BIEU 01'].iter_rows():
        for c in r:
            if isinstance(c.value, datetime):
                c.value = 'x'
    wb.save(xa / 'dau_vao/excel/Bieu 1.xlsx')
    ds = [['da_lam', str(xa / 'dia_ban.json'), str(xa / 'dau_vao/excel')]]
    rs = goi_rust(ds, tmp_path)
    dem = list((tmp_path / 'data/_he_thong/da_lam').glob('*.json'))
    byte_rs = dem[0].read_bytes()
    dem[0].unlink()
    monkeypatch.setattr(config, 'DATA_ROOT', tmp_path)
    da_lam._CACHE.clear()
    py = goi_py(ds)
    assert py == rs and dem[0].read_bytes() == byte_rs
    assert goi_rust(ds, tmp_path) == py
    dem[0].write_text(dem[0].read_text(encoding='utf-8').replace('Nguyễn Văn A', 'Lấy từ đệm'), encoding='utf-8')
    assert 'Lấy từ đệm' in json.dumps(goi_rust(ds, tmp_path), ensure_ascii=False)


def test_ban_giao(so, tmp_path, monkeypatch):
    monkeypatch.setenv('GTDD_MAY', 'MAY-1')
    r = tmp_path / 'Gốc dữ liệu'
    dong = [{'ma': 'CV 1', 'phien': 'ocr_a', 'thon': 'A', 'bao_cao': 'b1', 'ngay': '2026-11-14', 'ghi_chu': '', 'dong': 2, 'dau': 'x', 'luc': '2026-11-14T10:00:00', 'may': 'm'},
            {'ma': ' cv  1', 'bao_cao': 'b2', 'luc': '2026-11-15T10:00:00', 'ngay': '2026-11-15'}, {'ma': 'AA 2', 'bao_cao': 'b1', 'luc': ''}]
    so_tep = r / 'so.xlsx'

    def dung(root):
        so_tep.write_bytes(ban_giao.ledger_bytes(dong))
        (root / 'hong.xlsx').write_bytes(b'khong phai xlsx')
        wb = openpyxl.Workbook()
        wb.active.append(['Mã hồ sơ'])
        wb.save(root / 'thieu.xlsx')
        wb.active.title = ban_giao.SHEET_NAME
        wb.save(root / 'thieu_cot.xlsx')
        wb = openpyxl.Workbook()
        ws = wb.active
        from ocr import excel_report
        ws.title = excel_report.COMPARE_SHEET
        for i in range(excel_report.COMPARE_FIRST_ROW - 1):
            ws.cell(i + 1, 1, 'x')
        for i, (stt, ma, gc) in enumerate([(1, 'CV 1', 'Thôn: An Đức | x'), (2, 'CV 1', ''), (None, 'CV 2', ''), ('x', 'CV 3', ''), (3, 'CV 4', 'khác'), (4, None, '')]):
            ws.cell(excel_report.COMPARE_FIRST_ROW + i, 1, stt)
            ws.cell(excel_report.COMPARE_FIRST_ROW + i, 2, ma)
            ws.cell(excel_report.COMPARE_FIRST_ROW + i, 13, gc)
        wb.save(root / 'bao_cao.xlsx')
    from ocr import excel_report
    dc = [excel_report.COMPARE_SHEET, excel_report.COMPARE_FIRST_ROW]
    f = [str(r / t) for t in ('so.xlsx', 'khong_co.xlsx', 'hong.xlsx', 'thieu.xlsx', 'thieu_cot.xlsx')]
    ds = [[h, x] for x in f for h in ('ban_giao_doc', 'ban_giao_theo_ma', 'ban_giao_bao_cao')]
    ds += [['ban_giao_dau', [['CV 1', '2', 'Đã kiểm', 'b', 'Đ"'], ['CV 1', '1', '', 'a', ''], ['', 'x', '', '', ''], ['AA 2', '9', 'x', '', '']]],
           ['ban_giao_ho_so', str(r / 'bao_cao.xlsx'), {'batch_id': 'p1'}, *dc], ['ban_giao_ho_so', str(r / 'bao_cao.xlsx'), {'batch_id': 'a,b'}, *dc],
           ['ban_giao_ho_so', str(r / 'bao_cao.xlsx'), {'ho_so': {'x': {'dong': 1, 'khac': None}}}, *dc], ['ban_giao_ho_so', str(r / 'thieu.xlsx'), {}, *dc]]
    goi_hai(so, dung, ds, r)
    kq = goi_hai(so, dung, [['ban_giao_them', f[0], 'b1', {'zz': {'phien': 'p', 'dong': 3, 'dau': 'd'}, 'Áa': {}}, '2026-11-20', ' a   b ']], r)
    assert kq[0]['kq'][1] == 2


def _so_theo_doi(p):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'THEO DÕI'
    ws.append(['Mã', 'Xác minh chủ', 'Tình trạng cấp GCN', 'Chủ sử dụng xác minh'])
    for h in (['1', 'Đã xác minh', 'Chưa cấp', 'Ông A'], ['2', 'Chưa xác minh', None, ' '], ['3', None, 'Đã cấp', 'B'], [None, None, None, None], ['4', 'Đã xác minh', 'Chưa cấp', 0]):
        ws.append(h)
    wb.create_sheet('Xung đột nguồn').append(['a'])
    wb['Xung đột nguồn'].append(['x'])
    p.parent.mkdir(parents=True, exist_ok=True)
    wb.save(p)


def _ra_soat(p, tt):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Rà soát'
    ws.append(['Trạng thái rà soát', 'C · Số phát hành', 'D · Ngày cấp', 'I · CCCD', None, 'AA · Diện tích'])
    for i, t in enumerate(tt):
        ws.append([t, f'CV {i}' if i % 2 else None, datetime(2020, 1, 1), ' ' if i else 'x', 1, 12.5])
    p.parent.mkdir(parents=True, exist_ok=True)
    wb.save(p)


def test_tinh_trang(so, tmp_path):
    xa = tmp_path / 'Gốc dữ liệu' / 'data' / DB

    def dung(root):
        cay_day_du(root)
        for f in list((xa / 'dot').rglob('*.xlsx')):
            f.unlink()
        ghi(xa / 'dau_vao/excel/TDP b.xlsx', b'')
        ghi(xa / 'dau_vao/excel/TDP a.xls', b'')
        _so_theo_doi(xa / 'theo_doi/THEO_DOI_GCN.xlsx')
        ghi(xa / 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx', b'')
        ghi(xa / 'dot/p2/phan_loai/PHAN_LOAI_DAT.xlsx', b'')
        ghi(xa / 'dot/p2/phan_loai/phan_loai.json', {'buoc': {'gop': {'sau_gop': 5}, 'phan_loai': {'Đất ở': {'tong': 3, 'co_chu': 1}}, 'ubnd': {'tach': None}},
                                                  'ket_qua': {'tong_hop': 4.5, 'can_ra_soat': 0}})
        _ra_soat(xa / 'dot/ocr_an_duc/Rà soát An Đức.xlsx', ['Đã kiểm', None, 'Loại bỏ', 'Chưa kiểm'])
        ghi(xa / 'dot/ocr_an_duc/tong_ket.json', {'ho_so': 3, 'trang_ok': 9, 'trang_chua_ocr': 2, 'trang_tesseract': 1, 'dong_sau_tach': 4, 'du_CDIJ': 1})
        ghi(xa / 'dot/ocr_an_duc/danh_gia/ocr_an_duc.md', 'x **Đúng 12/15 ô = 80,0%** y')
        _ra_soat(xa / 'dot/ddk_an_duc/ra_soat_moi_1.xlsx', ['Đã kiểm'])
        ghi(xa / 'dot/ddk_an_duc/bao_cao/bc.xlsx', b'')
        ghi(xa / 'dot/ddk_an_duc/log/bc_kiem.json', {'kiem_cong_thuc': {'dat': False, 'loi': ['a' * 130, 'b']}})
        _ra_soat(xa / 'dot/ocr_cu/ra_soat.xlsx', ['Đã kiểm'])
        ghi(xa / 'dot/ocr_cu/bao_cao/bc.xlsx', b'')
        ghi(xa / 'dot/ocr_cu/log/kiem_bao_cao.json', {'kiem_cong_thuc': {'dat': True}})
        (xa / 'dot/phien 1/tong_ket.json').unlink()
        ghi(xa / 'dot/ocr_cu/danh_gia/ocr_cu.md', 'không có điểm')
        _ra_soat(xa / 'dot/p3/ra_soat_moi_2.xlsx', [None])
        ghi(xa / 'dot/p3/manifest.json', {})
        ghi(xa / 'dot/p3/tong_ket.json', {})
    kq = goi_hai(so, dung, [['tinh_trang', ''], ['tinh_trang', 'bac_ninh/viet_yen'], ['tinh_trang', 'x/y'], ['tinh_trang', 'sai']], xa)
    assert 'chấm theo bộ chuẩn: 12/15 ô (80,0%)' in kq[0]['kq'] and '**CHƯA ĐẠT**' in kq[0]['kq']
    so(lambda r: None, [['tinh_trang', '']])
    so(lambda r: (r / 'data/a/b/dau_vao').mkdir(parents=True), [['tinh_trang', ''], ['tinh_trang', 'a/b']])


def test_doc_xlsx(so, tmp_path):
    """Từng ô như openpyxl data_only: chữ nội tuyến / dùng chung, số, ngày, đúng sai, lỗi, công thức có và chưa có giá trị."""
    import pandas as pd

    def dung(root):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(['a', None, 1, 1.5, True, datetime(2020, 2, 29, 13, 5), ' có  cách ', 'xuống\ndòng', '#N/A', '=1+1', 1e20, -0.25, '<&>"', 'Đ'])
        ws['A100'] = 'cuối'
        ws['C3'].font = openpyxl.styles.Font(bold=True)
        ws.merge_cells('A5:B6')
        ws['A5'] = 'gộp'
        wb.create_sheet('Trống')
        wb.save(root / 'a.xlsx')
        wb.save(root / 'a.xlsm')
        pd.DataFrame({'Cột': ['x', None, 'ý'], 'Số': [1, 2.5, None]}).to_excel(root / 'b.xlsx')
        import zipfile as Z
        with Z.ZipFile(root / 'a.xlsx') as z, Z.ZipFile(root / 'c.xlsx', 'w') as ra:      # công thức đã có giá trị: số, chữ rỗng, lỗi
            for n in z.namelist():
                b = z.read(n)
                if n == 'xl/worksheets/sheet1.xml':
                    b = re.sub(rb'(<c r="J1"[^>]*><f>1\+1</f>)<v ?/?>(</v>)?</c>', rb'\1<v>2</v></c>', b)
                    b = b.replace(b'</row>', b'<c r="P1" t="str"><f>A1</f><v></v></c><c r="Q1" t="e"><f>1/0</f><v>#DIV/0!</v></c>'
                                             b'<c r="R1" t="str"><f>A1</f><v>chu &amp; so</v></c></row>', 1)
                ra.writestr(n, b)
    r = tmp_path / 'Gốc dữ liệu'
    kq = goi_hai(so, dung, [['xlsx', str(r / f), 1] for f in ('a.xlsx', 'a.xlsm', 'b.xlsx', 'c.xlsx')], r)
    assert kq[0]['kq'][''] == 1 and kq[3]['kq'][''] == 1 and any('chu & so' in x for x in kq[3]['kq']['Sheet'][2])


# ---------------------------------------------------------------- PDF, dọn file
def _pdf(p, trang=2, mat_khau=None, chu=None):
    from pypdf import PdfWriter
    w = PdfWriter()
    for _ in range(trang):
        w.add_blank_page(width=100, height=100)
    if mat_khau is not None:
        w.encrypt(user_password=mat_khau, owner_password='chu', algorithm=chu or 'AES-256')
    p.parent.mkdir(parents=True, exist_ok=True)
    w.write(p)


def test_inspect_pdf(so, tmp_path):
    r = tmp_path / 'Gốc dữ liệu'

    def dung(root):
        _pdf(root / 'tot.pdf', 3)
        for i, a in enumerate(('RC4-40', 'RC4-128', 'AES-128', 'AES-256-R5', 'AES-256')):
            _pdf(root / f'khoa{i}.pdf', 1, 'x', a)
            _pdf(root / f'mo{i}.pdf', 2, '', a)
        (root / 'rong.pdf').write_bytes(b'')
        (root / 'chu.pdf').write_bytes(b'khong phai pdf')
        (root / 'cut.pdf').write_bytes((root / 'tot.pdf').read_bytes()[:200])
        (root / 'dau.pdf').write_bytes(b'x' * 2000 + (root / 'tot.pdf').read_bytes())
        (root / 'duoi.pdf').write_bytes((root / 'tot.pdf').read_bytes() + b'\0' * 50 + b'\n\n')
        with zipfile.ZipFile(root / 'zip.pdf', 'w') as z:
            z.writestr('a', 'b')
    ds = [['inspect_pdf', str(r / f'{t}.pdf')] for t in ('tot', 'rong', 'chu', 'cut', 'zip', 'khong_co', 'duoi')]
    ds += [['inspect_pdf', str(r / f'{t}{i}.pdf')] for t in ('khoa', 'mo') for i in range(5)]
    # cây PDF mã hóa ngẫu nhiên mỗi lần dựng: chỉ so kết quả
    import importlib
    m = importlib.import_module(__name__)
    goc, m._cay = m._cay, lambda g: {}
    try:
        kq = so(dung, ds)
    finally:
        m._cay = goc
    assert kq[0]['kq'] == [3, ''] and kq[7]['kq'] == [0, 'PDF có mật khẩu'] and kq[12]['kq'] == [2, '']
    for ban in (goi_py, lambda x: goi_rust(x, r)):             # rác trước %PDF: cùng kết luận, câu trong ngoặc khác nhau
        n, loi = ban([['inspect_pdf', str(r / 'dau.pdf')]])[0]['kq']
        assert n == 0 and loi.startswith('PDF lỗi')


def test_inspect_pdf_cay_trang_va_duoi_file(so, tmp_path):
    """Số trang đếm theo cây như pypdf (không tin /Count), /Count 0 mà có trang vẫn mở được (pdfium), thiếu startxref, %%EOF lặp."""
    r = tmp_path / 'Gốc dữ liệu'

    def dung(root):
        _pdf(root / 'tot.pdf', 3)
        b = (root / 'tot.pdf').read_bytes()
        assert b.count(b'/Count 3') == 1
        for ten, cu, moi in (('count_lon', b'/Count 3', b'/Count 4294967295'), ('count_it', b'/Count 3', b'/Count 1'),
                             ('count_0', b'/Count 3', b'/Count 0'), ('mat_startxref', b'startxref', b'startxreX')):
            (root / f'{ten}.pdf').write_bytes(b.replace(cu, moi))
        (root / 'eof_lap.pdf').write_bytes(b + b'%%EOF\n%%EOF\r\n')
        (root / 'html.pdf').write_bytes(b'<html>%PDF-1.4 %%EOF</html>\n%%EOF\n')
    ten = ('tot', 'count_lon', 'count_it', 'count_0', 'mat_startxref', 'eof_lap', 'html')
    kq = so(dung, [['inspect_pdf', str(r / f'{t}.pdf')] for t in ten])
    assert [k['kq'][0] for k in kq] == [3, 3, 3, 3, 0, 3, 0] and kq[4]['kq'][1] == 'PDF lỗi: PdfReadError: startxref not found'


def test_don_file(so, tmp_path):
    r = tmp_path / 'Gốc dữ liệu'

    def dung(root):
        for ngay in range(20):
            for lan in range(3):
                f = root / 'sl' / f'{ngay:02}_{lan}.xlsx'
                ghi(f, b'')
                t = datetime(2026, 11, 1 + ngay, 8 + lan).timestamp()
                os.utime(f, (t, t))
        ghi(root / 'sl/a.txt', b'')
        for ten, cu in (('gtdd_anh_1', 1), ('gtdd_don_2', 1), ('gtdd_anh_moi', 0), ('khac', 1)):
            ghi(root / 'tam' / ten / 'x', b'')
            if cu:
                os.utime(root / 'tam' / ten, (1e9, 1e9))
        ghi(root / 'tam/gtdd_anh_file', b'')
        os.utime(root / 'tam/gtdd_anh_file', (1e9, 1e9))
    so(dung, [['don_sao_luu', str(r / 'sl'), 0, 14], ['don_sao_luu', str(r / 'khong'), 5, 14], ['don_sao_luu', str(r / 'sl'), 5, 4], ['don_sao_luu', str(r / 'sl'), 2, 0],
              ['don_thu_muc_tam_sot', str(r / 'tam')]])


@pytest.mark.skipif(sys.platform != 'win32', reason='khóa file của Windows')
def test_file_bi_khoa(tmp_path):
    """File đang bị chương trình khác giữ: PermissionError cùng câu."""
    import ctypes
    f = tmp_path / 'Sổ khóa.xlsx'
    openpyxl.Workbook().save(f)
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateFileW.restype = ctypes.c_void_p
    h = k32.CreateFileW(str(f), 0x80000000, 0, None, 3, 0, None)
    try:
        ds = [['ban_giao_doc', str(f)], ['inspect_pdf', str(f)]]
        assert goi_py(ds) == goi_rust(ds, tmp_path)
    finally:
        k32.CloseHandle(ctypes.c_void_p(h))
