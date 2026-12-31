"""Danh sách hồ sơ đã làm (Biểu 1 — scripts/da_lam.py, 07/11/2026): đọc BIEU 01 theo mẫu hiện hành (tiêu đề dòng 2, dòng 4 số thứ tự
cột) và mẫu cũ, khai trong dia_ban.json "da_lam", Bước 4 không OCR / Bước 5 không xuất hồ sơ có mã trong đó, trang Rà soát báo, Bước 0/1
--da-xu-ly đọc được mẫu mới. Dữ liệu bịa, OCR giả (test_ocr_theo_don_vi), không gọi LibreOffice."""

import json
import sys
from pathlib import Path

import openpyxl
import pytest

import config
import da_lam
from conftest import load_script
from ocr import ingest, review
from test_ocr_theo_don_vi import DV, PHIEN, P, _bang, _chay, _chuan_bi

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'ui'))          # core.ra_soat, core.commands

TIEU_DE = {3: 'Số phát hành GCN', 8: 'Họ và tên chủ sử dụng/', 20: 'Số tờ bản đồ ghi trên GCN', 21: 'Số thứ tự thửa đất ghi trên GCN',
           22: da_lam.MAP_SHEET_COLUMN, 23: da_lam.PARCEL_COLUMN, 24: 'Địa chỉ thửa đất'}


def bieu1_moi(path, dong, ubnd=(), sheet='BIEU 01', so_tt_bang_cot=False):
    """File theo mẫu BIEU 01 hiện hành: dòng 1 nhóm cột, dòng 2 tiêu đề, dòng 3 tiêu đề con, dòng 4 số thứ tự cột (B = 1, C = 2…; hoặc
    đúng số cột khi so_tt_bang_cot), dữ liệu từ dòng 5; dong = [(mã, T, U, V, W, chủ, địa chỉ)], ubnd = [(V, W)] ghi "UBND xã" ở C như
    Biểu 1 Cẩm Lý; cuối file một dòng tiêu đề lặp."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(['Số TT', 'Mã ĐVHC cấp xã', 'Thông tin về giấy chứng nhận'])
    for c, t in TIEU_DE.items():
        ws.cell(2, c).value = t
    ws.cell(3, 8).value = 'Họ tên người đại diện tổ chức'
    for c in range(2, 25):
        ws.cell(4, c).value = float(c if so_tt_bang_cot else c - 1)
    for i, (ma, t, u, v, w, chu, dc) in enumerate(dong, 1):
        r = [None] * 24
        r[0], r[1], r[2], r[7], r[19], r[20], r[21], r[22], r[23] = i, '07519', ma, chu, t, u, v, w, dc
        ws.append(r)
    for v, w in ubnd:
        r = [None] * 24
        r[2], r[21], r[22] = 'UBND xã', v, w
        ws.append(r)
    r = [None] * 24
    for c, t in TIEU_DE.items():
        r[c - 1] = t
    ws.append(r)
    wb.save(path)
    return path


DONG = [('AA 000001', '7', '302', '136', '302', 'Nguyễn Văn A', 'Thôn X, xã Cẩm Lý'),
        ('aa  000001', '7', '303', '136', 303.0, 'Nguyễn Văn A', 'Thôn X, xã Cẩm Lý'),
        ('S 071087', '01', '5', 5.0, '005', 'Trần B', 'Thôn Y'),
        (None, '12', '3', '12', '3', 'Lê C', 'Thôn Y')]                         # trống mã (AX = 0 trong file thật): chỉ khóa tờ/thửa


def test_doc_file_mau_moi(tmp_path):
    for so_tt_bang_cot in (False, True):
        p = bieu1_moi(tmp_path / f'b{so_tt_bang_cot}.xlsx', DONG, ubnd=[(234.0, 133.0), ('234', '298')], so_tt_bang_cot=so_tt_bang_cot)
        dl = da_lam.read_file(p)
        assert len(dl) == 2 and dl.row_count == 6 and dl.row_count_has_key == 6, (dl.code, dl.sheet_parcel)
        assert '21_22' not in dl.sheet_parcel and '22_23' not in dl.sheet_parcel                      # dòng số thứ tự cột không thành thửa
        assert not any(d['ma'].startswith('Số') for ds in dl.code.values() for d in ds)        # tiêu đề lặp cuối file bị bỏ
        assert dl.has_code('AA 000001') and dl.has_code('aa 000001') and dl.has_code(' AA   000001 ') and not dl.has_code('UBND xã')
        assert not dl.has_code('') and not dl.has_code(None) and not dl.has_code('AA 000002')
        assert [d['dong'] for d in dl.row_of_code('AA 000001')] == [5, 6] and dl.row_of_code('AA 000001')[0]['to_thua'] == '136_302'
        assert dl.row_of_code('S 071087') == [{'dong': 7, 'ma': 'S 071087', 'to_thua': '5_5', 'chu': 'Trần B', 'dia_chi': 'Thôn Y'}]
        assert dl.by_sheet_parcel('05', 5)[0]['ma'] == 'S 071087' and dl.by_sheet_parcel('136', '303.0')[0]['dong'] == 6
        assert dl.by_sheet_parcel(234, '133')[0] == {'dong': 9, 'ma': '', 'to_thua': '234_133', 'chu': None, 'dia_chi': None}
        assert dl.by_sheet_parcel('12', '3')[0]['chu'] == 'Lê C' and dl.by_sheet_parcel('', '3') == [] and dl.by_sheet_parcel('1', '1') == []
        assert dl.name == p.name and dl.sheet == 'BIEU 01' and 'b' in dl.summary() and '2 hồ sơ GCN' in dl.summary()


def test_doc_file_mau_cu_va_loi(tmp_path):
    """Mẫu cũ (tiêu đề dòng 1, dữ liệu từ dòng 4 — test_stage1.make_processed) vẫn đọc; tên sheet so NFC; không có sheet / thiếu cột →
    lỗi riêng; file mất → DaLamLoi."""
    import unicodedata
    p = tmp_path / 'cu.xlsx'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = unicodedata.normalize('NFD', 'BIỂU 01')
    ws.append(['Số TT', da_lam.MAP_SHEET_COLUMN, da_lam.PARCEL_COLUMN, 'Địa chỉ thửa đất'])
    ws.append([None] * 4)
    ws.append([None] * 4)
    ws.append([1, 47, '05', 'TDP Đông Lương'])
    ws.append([2, '047', 5.0, 'TDP Đông Lương'])
    wb.save(p)
    dl = da_lam.read_file(p, 'BIỂU 01')
    assert len(dl) == 0 and list(dl.sheet_parcel) == ['47_5'] and len(dl.sheet_parcel['47_5']) == 2 and dl.sheet_parcel['47_5'][0]['dia_chi'] == 'TDP Đông Lương'
    with pytest.raises(da_lam.MissingSheet, match='không có sheet "BIEU 01"'):
        da_lam.read_file(p, 'BIEU 01')
    q = tmp_path / 'thieu.xlsx'
    wb = openpyxl.Workbook()
    wb.active.title = 'BIEU 01'
    wb.active.append(['Số TT', da_lam.MAP_SHEET_COLUMN, 'x'])
    wb.save(q)
    with pytest.raises(da_lam.MissingColumn, match=f'thiếu cột "{da_lam.PARCEL_COLUMN}"'):
        da_lam.read_file(q)
    with pytest.raises(da_lam.DoneListError, match='Không thấy file'):
        da_lam.read_file(tmp_path / 'khong_co.xlsx')


def test_dem_trong_tien_trinh_va_file_dem(dia_ban_tam, monkeypatch):
    """Lần đọc sau lấy từ đệm (tiến trình, rồi file data/_he_thong/da_lam/); file đổi (mtime / cỡ) thì đọc lại."""
    import excel_io
    p = bieu1_moi(dia_ban_tam.INPUT_EXCEL / 'b1.xlsx', DONG[:1])
    dl = da_lam.read_file(p)
    dem = da_lam._cache_file(p)
    assert dem.is_file() and dem.parent == dia_ban_tam.DATA_ROOT / 'data' / '_he_thong' / 'da_lam'
    assert da_lam._cache_file(dia_ban_tam.DATA_ROOT / 'ngoai.xlsx') is None          # file ngoài data/ (file tạm của test) không ghi đệm
    da_lam._CACHE.clear()
    monkeypatch.setattr(excel_io, 'load_values', lambda *a, **k: (_ for _ in ()).throw(AssertionError('không được đọc lại Excel')))
    dl2 = da_lam.read_file(p)
    assert dl2 is not dl and dl2.code == dl.code and dl2.sheet_parcel == dl.sheet_parcel and dl2.row_count == 1 and dl2.name == 'b1.xlsx'
    monkeypatch.undo()
    bieu1_moi(p, DONG[:3])                                                        # file đổi → đọc lại, đệm ghi lại
    assert len(da_lam.read_file(p)) == 2 and json.loads(dem.read_text(encoding='utf-8'))['so_dong'] == 3


def test_khai_bao_trong_dia_ban_json(dia_ban_tam):
    cfg = dia_ban_tam
    assert da_lam.read_declare_report() is None and da_lam.read() is None and da_lam.hay_none() == (None, '')
    cfg.save_commune_code('07519')
    assert da_lam.save_declare_report('b1.xlsx') == {'file': 'b1.xlsx', 'sheet': 'BIEU 01'}
    d = json.loads(cfg.LOCALITY_PATH.read_text(encoding='utf-8'))
    assert d == {'ma_xa': '07519', 'da_lam': {'file': 'b1.xlsx', 'sheet': 'BIEU 01'}}         # giữ khóa ma_xa
    assert da_lam.read_declare_report() == {'file': 'b1.xlsx', 'sheet': 'BIEU 01'}
    assert da_lam.paths(da_lam.read_declare_report()) == cfg.INPUT_EXCEL / 'b1.xlsx'
    with pytest.raises(da_lam.DoneListError):                                           # khai mà chưa có file
        da_lam.read()
    dl, canh = da_lam.hay_none()
    assert dl is None and 'không đọc được' in canh and 'KHÔNG bỏ qua' in canh
    bieu1_moi(cfg.INPUT_EXCEL / 'b1.xlsx', DONG[:1])
    assert da_lam.read().has_code('AA 000001') and da_lam.hay_none()[1] == ''
    assert da_lam.save_declare_report('', 'x') is None and da_lam.read_declare_report() is None   # bỏ khai báo
    assert json.loads(cfg.LOCALITY_PATH.read_text(encoding='utf-8')) == {'ma_xa': '07519'} and cfg.read_commune_code() == '07519'
    tuyet_doi = bieu1_moi(cfg.DATA_ROOT / 'ngoai.xlsx', DONG[:3])
    da_lam.save_declare_report(str(tuyet_doi), 'BIEU  01')
    assert da_lam.read_declare_report()['sheet'] == 'BIEU 01' and len(da_lam.read()) == 2 and da_lam.split_by_code(da_lam.read(), ['x', 'S 071087'])\
        == {'S 071087': da_lam.read().row_of_code('S 071087')}
    assert da_lam.sentence_row([{'dong': 5}, {'dong': 6}, {'dong': 7}, {'dong': 8}]) == 'dòng 5, 6, 7 …'


def test_buoc1_va_buoc0_doc_mau_moi(tmp_path):
    """--da-xu-ly với file theo mẫu BIEU 01 hiện hành (tiêu đề dòng 2, dòng 4 số thứ tự cột): trước 07/11/2026 báo thiếu cột."""
    stage1 = load_script('1_process_land_data.py')
    p = bieu1_moi(tmp_path / 'dxl.xlsx', DONG, ubnd=[(234.0, 133.0)])
    log = {}
    keys = stage1.read_processed_keys(p, log)
    assert set(keys) == {'136_302', '136_303', '5_5', '12_3', '234_133'} and keys['136_302'] == [{'dong': 5, 'dia_chi': 'Thôn X, xã Cẩm Lý'}]
    assert log['da_xu_ly']['so_dong_co_khoa'] == 5 and log['da_xu_ly']['so_khoa'] == 5
    with pytest.raises(SystemExit, match='không có sheet "KHAC".*--da-xu-ly-sheet'):
        stage1.read_processed_keys(p, {}, 'KHAC')
    kt, bao = load_script('0_kiem_tra.py'), []
    kt.check_excel(lambda muc, m: bao.append((muc, m)), 'Đã xử lý', p, required_sheet='BIEU 01')
    assert bao[-1][0] == kt.OK and '5 dòng có tờ/thửa' in bao[-1][1] and '2 mã GCN' in bao[-1][1], bao
    q = tmp_path / 'thieu.xlsx'
    wb = openpyxl.Workbook()
    wb.active.title = 'BIEU 01'
    wb.active.append(['Số TT', da_lam.MAP_SHEET_COLUMN])
    wb.save(q)
    bao.clear()
    kt.check_excel(lambda muc, m: bao.append((muc, m)), 'Đã xử lý', q, required_sheet='BIEU 01')
    assert bao[-1][0] == kt.ERR and 'thiếu cột' in bao[-1][1]


def _khai_bieu1(cfg, dong, ten='b1.xlsx'):
    p = bieu1_moi(cfg.INPUT_EXCEL / ten, dong)
    da_lam.save_declare_report(ten)
    return p


def test_buoc4_khong_ocr_ho_so_da_lam(b4, dia_ban_tam, monkeypatch, capsys):
    """Hồ sơ của nguồn có mã trong Biểu 1 không OCR (kể cả Ép chạy lại), log kể tên + dòng, tong_ket 'da_lam_bo_qua'; --ke-ca-da-lam OCR cả."""
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    nguon = dia_ban_tam.ocr_source_folder(DV)
    ingest.save_upload([('HS1 - GCN.pdf', P('1g')), ('HS2 - GCN.pdf', P('2g')), ('hs3 - GCN.pdf', P('3g'))], nguon)
    _khai_bieu1(dia_ban_tam, [('HS2', '1', '1', '1', '1', 'A', 'x'), ('HS 3', '1', '2', '1', '2', 'B', 'x'), ('HS3', '1', '3', '1', '3', 'B', 'x')])
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == ['HS1'], (goi, out)
    assert '2 hồ sơ đã có trong b1.xlsx (đã làm) — không OCR: HS2 (dòng 5), hs3 (dòng 7); muốn OCR: --ke-ca-da-lam' in out, out
    td = dia_ban_tam.batch_folder(PHIEN)
    tk = json.loads(td['SUMMARY'].read_text(encoding='utf-8'))
    assert tk['da_lam_bo_qua'] == {'file': 'b1.xlsx', 'ho_so': {'HS2': [5], 'hs3': [7]}}
    assert set(_bang(td['REVIEW'])) == {'HS1#1'}
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)                        # chạy lại: vẫn báo, vẫn không OCR
    assert goi == [] and '2 hồ sơ đã có trong b1.xlsx (đã làm) — không OCR' in out and '0 hồ sơ chưa OCR' in out, out
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV, '--ghi-de')            # Ép chạy lại vẫn không OCR hồ sơ đã làm
    assert sorted(goi) == ['HS1'] and '(trừ hồ sơ đã làm)' in out, out
    goi.clear()
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV, '--ke-ca-da-lam')
    assert sorted(goi) == ['HS2', 'hs3'] and '(đã làm) — không OCR' not in out, out
    assert set(_bang(td['REVIEW'])) == {'HS1#1', 'HS2#1', 'hs3#1'}
    assert 'da_lam_bo_qua' not in json.loads(td['SUMMARY'].read_text(encoding='utf-8'))


def test_buoc4_chi_toan_ho_so_da_lam_ket_som(b4, dia_ban_tam, monkeypatch, capsys):
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    ingest.save_upload([('HS2 - GCN.pdf', P('2g'))], dia_ban_tam.ocr_source_folder(DV))
    _khai_bieu1(dia_ban_tam, [('HS2', '1', '1', '1', '1', 'A', 'x')])
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == [] and 'KHÔNG CÓ HỒ SƠ MỚI CẦN OCR' in out and '1 hồ sơ đã làm (b1.xlsx) không OCR' in out, out
    assert not dia_ban_tam.batch_folder(PHIEN)['BATCH'].exists()                  # không tạo phiên chỉ để ghi 0 hồ sơ


def test_buoc4_khai_ma_file_mat_chi_canh_bao(b4, dia_ban_tam, monkeypatch, capsys):
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    ingest.save_upload([('HS1 - GCN.pdf', P('1g'))], dia_ban_tam.ocr_source_folder(DV))
    da_lam.save_declare_report('mat.xlsx')
    out = _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    assert goi == ['HS1'] and '⚠ Danh sách đã làm (dia_ban.json "da_lam") không đọc được' in out and 'KHÔNG bỏ qua hồ sơ đã làm' in out, out


def test_buoc5_khong_xuat_ho_so_da_lam_va_bao_to_thua(b4, dia_ban_tam, monkeypatch, capsys):
    """Hồ sơ đã OCR trước khi có Biểu 1 (157 hồ sơ Cẩm Lý): Bước 5 bỏ dòng có C / mã trong Biểu 1 (DoiChieu "Bỏ qua / lỗi"), dòng có V/W
    trùng Biểu 1 dưới mã khác chỉ ghi chú, vẫn xuất; _kiem.json khóa 'da_lam'."""
    _chuan_bi(b4, monkeypatch, [])
    nguon = dia_ban_tam.ocr_source_folder(DV)
    ingest.save_upload([('HS1 - GCN.pdf', P('1g')), ('HS2 - GCN.pdf', P('2g')), ('HS4 - GCN.pdf', P('4g'))], nguon)
    _chay(b4, monkeypatch, capsys, '--don-vi', DV)
    td = dia_ban_tam.batch_folder(PHIEN)
    bang = _bang(td['REVIEW'])
    assert set(bang) == {'HS1#1', 'HS2#1', 'HS4#1'}
    review.update_review(td['REVIEW'], {'HS1#1': {'_trang_thai': review.STATUS_DONE, 'V': '105', 'W': '12'},
                                         'HS2#1': {'_trang_thai': review.STATUS_DONE},
                                         'HS4#1': {'_trang_thai': review.STATUS_DONE, 'C': 'AB 000004'}})   # C sửa tay trùng Biểu 1
    _khai_bieu1(dia_ban_tam, [('HS2', '1', '1', '1', '1', 'A', 'x'), ('ZZ 1', '5', '12', '105', '12', 'Chủ cũ', 'x'),
                              ('AB 000004', '2', '2', '2', '2', 'B', 'x')])
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dia-ban', 't/p', '--dot', PHIEN, '--khong-cap-nhat-so',
                                      '--out-dir', str(td['BATCH'] / 'bc')])
    capsys.readouterr()
    load_script('5_export_ocr_report.py').main()
    out = capsys.readouterr().out
    assert '2 hồ sơ đã có trong b1.xlsx (đã làm) — không xuất, không đánh dấu sổ' in out and '↳ HS2 (dòng 5)' in out\
        and '↳ HS4 (dòng 7)' in out, out
    assert '1 dòng có tờ/thửa V/W trùng b1.xlsx dưới mã khác' in out and '↳ HS1#1: thửa 105_12 — ZZ 1 (dòng 6)' in out, out
    bc = next((td['BATCH'] / 'bc').glob('*.xlsx'))
    wb = openpyxl.load_workbook(bc)
    ws = wb['BIEU 01']
    ma_xuat = [ws.cell(r, 3).value for r in range(5, ws.max_row + 1) if ws.cell(r, 3).value]
    assert ma_xuat == ['AB 000001'], ma_xuat                                     # chỉ HS1 (C = AB 000001 của OCR giả)
    dc = wb['DoiChieu']
    bo = [(dc.cell(r, 2).value, dc.cell(r, 13).value) for r in range(1, dc.max_row + 1) if dc.cell(r, 12).value == 'Bỏ qua / lỗi']
    assert len(bo) == 2 and all('Đã có trong b1.xlsx (đã làm, dòng' in ly for _, ly in bo) and {m for m, _ in bo} == {'HS2', 'HS4'}, bo
    ghi_chu = ' '.join(str(dc.cell(r, c).value or '') for r in range(1, dc.max_row + 1) for c in range(1, dc.max_column + 1))
    assert 'Thửa 105_12 đã có trong b1.xlsx (đã làm) dưới mã ZZ 1 (dòng 6)' in ghi_chu
    kiem = json.loads(next(td['LOG'].glob('*_kiem.json')).read_text(encoding='utf-8'))
    assert kiem['da_lam'] == {'file': 'b1.xlsx', 'khong_xuat': {'HS2': [5], 'HS4': [7]},
                              'to_thua_trung': [{'id': 'HS1#1', 'to_thua': '105_12', 'ma': 'ZZ 1', 'dong': 6}]}
    assert kiem['dong'] == 1 and kiem['loai_bo_khi_ra_soat'] == 0


def test_ra_soat_da_lam_cua_phien(dia_ban_tam):
    from core import ra_soat
    rows = [{'_id': 'HS1#1', '_ma_ho_so': 'HS1', '_trang_thai': review.STATUS_PENDING, 'C': 'AB 1', 'V': '105', 'W': '12'},
            {'_id': 'HS2#1', '_ma_ho_so': 'HS2', '_trang_thai': review.STATUS_DONE, 'C': '', 'V': '', 'W': ''},
            {'_id': 'HS2#2', '_ma_ho_so': 'HS2', '_trang_thai': review.STATUS_DONE, 'C': 'HS2', 'V': '', 'W': ''},
            {'_id': 'HS5#1', '_ma_ho_so': 'HS5', '_trang_thai': review.STATUS_REJECTED, 'C': 'HS2', 'V': '', 'W': ''},    # Loại bỏ: không xét
            {'_id': 'HS6#1', '_ma_ho_so': 'HS6', '_trang_thai': review.STATUS_DONE, 'C': 'X 1', 'V': '234', 'W': '133'}]  # thửa UBND: không báo
    assert ra_soat.done_list_for_session(rows) == {'ten': '', 'canh_bao': '', 'ma': {}, 'to_thua': []}
    _khai_bieu1(dia_ban_tam, [('HS2', '1', '1', '1', '1', 'A', 'x'), ('ZZ 1', '5', '12', '105', '12', 'Chủ cũ', 'x')])
    bieu1_moi(dia_ban_tam.INPUT_EXCEL / 'b1.xlsx', [('HS2', '1', '1', '1', '1', 'A', 'x'), ('ZZ 1', '5', '12', '105', '12', 'Chủ cũ', 'x')],
              ubnd=[('234', '133')])
    kq = ra_soat.done_list_for_session(rows)
    assert kq == {'ten': 'b1.xlsx', 'canh_bao': '', 'ma': {'HS2': [5]}, 'to_thua': [('HS1#1', '105_12', 'ZZ 1', 6)]}
    da_lam.save_declare_report('mat.xlsx')
    kq = ra_soat.done_list_for_session(rows)
    assert kq['ma'] == {} and 'không đọc được' in kq['canh_bao']


def test_build_argv_ke_ca_da_lam():
    from core import commands
    _, a, _ = commands.build_argv(4, {'don_vi': 'Bích Động', 'ke_ca_da_lam': True})
    assert '--ke-ca-da-lam' in a
    _, a, _ = commands.build_argv(4, {'don_vi': 'Bích Động'})
    assert '--ke-ca-da-lam' not in a


@pytest.fixture
def b4():
    return load_script('4_ocr_processor.py')
