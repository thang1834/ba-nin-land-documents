"""API trang Sổ theo dõi (giao diện mới) — danh sách kiểm 05 "Bổ sung sau soát" mục D.2 (135–207); tương đương phần trang của
tests/test_rs_so_theo_doi.py (AppTest) ở tầng API. Dữ liệu giả, cây tạm `dia_ban_tam`."""

import unicodedata

import openpyxl
import pytest

import config
from core import paths, tracker_io
from test_giao_dien_kho import kg  # noqa: F401 — fixture chế độ kho (Drive + Sheets giả)
from test_so_theo_doi_kho import nguon

URL = '/api/so-theo-doi'
T = tracker_io.T


def _so(cfg, *ma, sua=None):
    """Sổ xlsx giả ở THEO_DOI_PATH của địa bàn tạm; sua = {mã: {cột: giá trị}} ghi thẳng vào file (như người nhập bằng Excel)."""
    df, cf, _, _ = T.merge(nguon(*[(m, 'X') for m in ma]), None)
    cfg.THEO_DOI_DIR.mkdir(parents=True, exist_ok=True)
    T.write_tracker(df, cf, cfg.THEO_DOI_PATH)
    if sua:
        _ghi_ngoai(cfg, sua)
    return cfg.THEO_DOI_PATH


def _ghi_ngoai(cfg, sua, sheet=None):
    """Excel / máy khác ghi file sổ (đổi mtime)."""
    wb, ws, hm, row_of, dau = T.mo_so(cfg.THEO_DOI_PATH, sheet or T.TRACKER_SHEET)
    for k, d in sua.items():
        for c, v in d.items():
            T.dat_o(ws, hm, row_of[k], c, v)
    wb.save(cfg.THEO_DOI_PATH)


def _o(cfg, ma, cot, sheet=None):
    wb = openpyxl.load_workbook(cfg.THEO_DOI_PATH, read_only=True)
    ws = wb[sheet or T.TRACKER_SHEET]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    hdr = list(rows[0])
    for r in rows[1:]:
        if r[hdr.index('Mã tờ-thửa')] == ma:
            return r[hdr.index(cot)]
    raise KeyError(ma)


def _td(**kw):
    """thay_doi một thửa: _td(**{'1_1': {'Ghi chú': ('', 'x')}})."""
    return {k: {c: {'goc': g, 'moi': m} for c, (g, m) in d.items()} for k, d in kw.items()}


def _luu(may, thay_doi, sheet=''):
    return may.post(f'{URL}/luu', json={'sheet': sheet, 'thay_doi': thay_doi})


@pytest.fixture
def so(dia_ban_tam):
    _so(dia_ban_tam, '1_1', '1_2', '1_3', sua={'1_2': {T.HO_SO_GCN: 'AB 1', T.PHIEN_GCN: 'ocr_x'}, '1_3': {T.DA_THU_CCCD: T.DA_THU_CCCD}})
    return dia_ban_tam


# ------------------------------------------------------------------------------------------------ đọc
def test_chua_co_so(dia_ban_tam, may):
    r = may.get(f'{URL}/dong')
    assert r.status_code == 404 and r.json() == {'loi': 'Chưa có sổ theo dõi. Chạy Bước 1 (Phân loại) ở trang Chạy bước Excel — xong là sổ tự tạo.',
                                                  'ma': 'chua_co_so'}   # D.173


def test_dong_cot_dung_thu_tu_khoa_va_an_san(so, may):
    d = may.get(f'{URL}/dong').json()
    assert [c['ten'] for c in d['cot']] == T.ALL_COLUMNS                                           # D.189 (cột Mở hồ sơ do SPA thêm đầu)
    sua = [c['ten'] for c in d['cot'] if c['sua']]
    assert sua == T.MANUAL_COLUMNS                                                                 # D.177: chỉ 14 cột nhập tay
    assert {c['ten'] for c in d['cot'] if c['an_san']} == {'Loại đất', 'Sheet nguồn', 'Chủ sử dụng xác minh', 'Tình trạng cấp GCN',
                                                           T.PHIEN_GCN, T.PHIEN_DKDD}              # D.190
    assert {c['ten']: c['lua_chon'] for c in d['cot'] if c['lua_chon']} == T.DROPDOWNS            # D.191
    assert [r['Mã tờ-thửa'] for r in d['dong']] == ['1_1', '1_2', '1_3'] and d['cau_dong'] == 'Dòng 1–3 / 3'   # D.188
    assert d['dong'][0]['_mo'] is None and d['dong'][1]['_mo'] == {'ma': 'AB 1', 'phien': 'ocr_x'}  # D.198
    assert d['sheets'] == [{'ma': T.TRACKER_SHEET, 'nhan': 'Thửa phân loại'}] and d['link_sheet'] is None   # D.180: một sheet → không ô Sheet
    assert d['phien_ban'] and d['che_do'] == 'local' and not d['thieu']


def test_loc_nop_tim_khong_dau_canh_bao(so, may):
    def ma(**tham):
        return [r['Mã tờ-thửa'] for r in may.get(f'{URL}/dong', params=tham).json()['dong']]
    assert ma(gcn='Đã nộp') == ['1_2'] and ma(gcn='Chưa nộp') == ['1_1', '1_3']                    # D.181
    assert ma(don='Đã nộp') == ['1_3'] and ma(gcn='Chưa nộp', don='Chưa nộp') == ['1_1']           # D.182
    # ô tích Một trong hai: đã thu ít nhất một loại hồ sơ; một ô (tất cả) thì bỏ qua
    assert ma(gcn='Đã nộp', don='Đã nộp') == [] and ma(gcn='Đã nộp', don='Đã nộp', hoac=True) == ['1_2', '1_3']
    assert ma(gcn='Chưa nộp', don='Chưa nộp', hoac=True) == ['1_1', '1_2', '1_3'] and ma(gcn='Đã nộp', hoac=True) == ['1_2']
    assert ma(tim='nguyen van') == ['1_1', '1_2', '1_3'] and ma(tim='ab 1') == ['1_2']             # D.183 không dấu, hoa thường
    assert ma(tim=unicodedata.normalize('NFD', 'Nguyễn')) == ['1_1', '1_2', '1_3']                  # dấu rời
    assert ma(canh_bao=True) == []                                                                 # D.184
    _ghi_ngoai(so, {'1_1': {'Xác minh chủ': 'Đã xác minh'}})
    assert ma(canh_bao=True) == ['1_1']
    r = may.get(f'{URL}/dong', params={'gcn': 'Lạ'})
    assert r.status_code == 422 and r.json()['truong'] == 'gcn'


def test_phan_trang_va_trang_vuot(so, may, monkeypatch):
    import api.routers.so_theo_doi as S
    monkeypatch.setattr(S, 'TRANG', 2)
    d = may.get(f'{URL}/dong', params={'trang': 2}).json()
    assert d['so_trang'] == 2 and d['trang'] == 2 and [r['Mã tờ-thửa'] for r in d['dong']] == ['1_3'] and d['cau_dong'] == 'Dòng 3–3 / 3'
    d = may.get(f'{URL}/dong', params={'trang': 9, 'gcn': 'Đã nộp'}).json()                       # D.186: vượt → trang cuối
    assert d['trang'] == 1 and d['so_khop'] == 1
    d = may.get(f'{URL}/dong', params={'tim': 'khong co'}).json()
    assert d['dong'] == [] and d['cau_dong'] == 'Không có dòng nào khớp bộ lọc.'
    assert S.nhom_nghin(28631) == '28 631'


def test_sap_xep_theo_cot_tren_ca_so(so, may, monkeypatch):
    """13/11/2026 (bảng dùng chung): bấm tiêu đề cột → sắp ở máy chủ trên cả các dòng đã lọc rồi mới chia trang; ô trống luôn cuối."""
    import api.routers.so_theo_doi as S

    def ma(**tham):
        return [r['Mã tờ-thửa'] for r in may.get(f'{URL}/dong', params=tham).json()['dong']]
    assert ma(sap='Mã tờ-thửa', giam=True) == ['1_3', '1_2', '1_1']
    assert ma(sap=T.HO_SO_GCN) == ['1_2', '1_1', '1_3'] and ma(sap=T.HO_SO_GCN, giam=True) == ['1_2', '1_1', '1_3']
    monkeypatch.setattr(S, 'TRANG', 2)
    d = may.get(f'{URL}/dong', params={'sap': 'Mã tờ-thửa', 'giam': True, 'trang': 2}).json()
    assert [r['Mã tờ-thửa'] for r in d['dong']] == ['1_1'] and d['sap'] == 'Mã tờ-thửa' and d['giam'] is True
    r = may.get(f'{URL}/dong', params={'sap': 'Cột lạ'})
    assert r.status_code == 422 and r.json()['truong'] == 'sap'
    assert sorted(['Tờ 10', 'tờ 2', '', '1,5', '10'], key=lambda v: (S.khoa_sap(v) is None, S.khoa_sap(v) or ())) == ['1,5', '10', 'tờ 2', 'Tờ 10', '']


def test_sheet_ho_so_ocr_xem_va_luu_dung_sheet(so, may):
    wb = openpyxl.load_workbook(so.THEO_DOI_PATH)
    ws = wb.copy_worksheet(wb[T.TRACKER_SHEET])
    ws.title = T.OCR_SHEET
    ws.delete_rows(3, 2)                                                                          # chỉ còn 1_1
    wb.save(so.THEO_DOI_PATH)
    d = may.get(f'{URL}/dong', params={'sheet': T.OCR_SHEET}).json()
    assert [s['nhan'] for s in d['sheets']] == ['Thửa phân loại', 'Hồ sơ OCR'] and d['sheet'] == T.OCR_SHEET
    assert [r['Mã tờ-thửa'] for r in d['dong']] == ['1_1']
    r = _luu(may, _td(**{'1_1': {'Ghi chú': ('', 'ở OCR')}}), sheet=T.OCR_SHEET)
    assert r.status_code == 200, r.json()
    assert _o(so, '1_1', 'Ghi chú', T.OCR_SHEET) == 'ở OCR' and _o(so, '1_1', 'Ghi chú') is None    # D.138
    assert may.get(f'{URL}/dong', params={'sheet': 'Lạ'}).status_code == 422


def test_cau_truc_cu_canh_bao_va_tu_choi_cot_thieu(so, may):
    wb = openpyxl.load_workbook(so.THEO_DOI_PATH)
    ws = wb[T.TRACKER_SHEET]
    hdr = [c.value for c in ws[1]]
    ws.delete_cols(hdr.index(T.PHIEN_DKDD) + 1)
    wb.save(so.THEO_DOI_PATH)
    d = may.get(f'{URL}/dong').json()
    assert d['thieu'] == [T.PHIEN_DKDD] and d['canh_bao_cau_truc'].startswith(
        'Sổ còn cấu trúc cũ, chưa có cột Phiên ĐKĐĐ — chạy Bước 1 (Phân loại) một lần')
    assert next(c for c in d['cot'] if c['ten'] == T.PHIEN_DKDD) == {'ten': T.PHIEN_DKDD, 'sua': False, 'lua_chon': None, 'an_san': True,
                                                                    'thieu': True}           # D.179
    m = so.THEO_DOI_PATH.stat().st_mtime_ns
    r = _luu(may, _td(**{'1_1': {T.PHIEN_DKDD: ('', 'x')}}))
    assert r.status_code == 422 and 'Sổ còn cấu trúc cũ' in r.json()['loi'] and so.THEO_DOI_PATH.stat().st_mtime_ns == m    # D.137


def test_mat_sheet_theo_doi_cau_tieng_viet(so, may):
    wb = openpyxl.load_workbook(so.THEO_DOI_PATH)
    wb[T.TRACKER_SHEET].title = 'Khác'
    wb.save(so.THEO_DOI_PATH)
    r = may.get(f'{URL}/dong')
    assert r.status_code == 422 and r.json()['loi'].startswith('Sổ THEO_DOI_GCN.xlsx không có sheet "THEO DÕI"')    # D.176
    assert 'Traceback' not in r.text


def test_nho_toi_da_hai_ban(so, may, dv):
    for i in range(4):
        _ghi_ngoai(so, {'1_1': {'Ghi chú': f'lần {i}'}})
        assert may.get(f'{URL}/dong').status_code == 200
    assert len([k for k in dv.nho if k[:1] == ('so_bang',)]) <= 2                                # D.206


# ------------------------------------------------------------------------------------------------ lưu (máy)
def test_luu_ghi_ca_dem_nfc_va_sao_luu(so, may):
    sao_luu = so.THEO_DOI_BACKUP
    r = _luu(may, _td(**{'1_1': {'Ghi chú': ('', unicodedata.normalize('NFD', ' Việt '))}, '1_3': {'Đã thu GCN': ('Chưa', 'Đã thu GCN')}}))
    assert r.status_code == 200, r.json()
    assert r.json()['cau'] == 'Đã lưu 2 thửa.'          # D.196
    assert _o(so, '1_1', 'Ghi chú') == 'Việt' and _o(so, '1_3', 'Đã thu GCN') == 'Đã thu GCN'       # D.139, D.149
    assert len(list(sao_luu.glob('THEO_DOI_GCN_*.xlsx'))) == 1                                    # D.144
    r = _luu(may, _td(**{'1_1': {T.HO_SO_GCN: ('', '0123')}}))
    assert r.status_code == 200 and _o(so, '1_1', T.HO_SO_GCN) == '0123'                          # D.150 giữ số 0 đầu
    assert len(list(sao_luu.glob('THEO_DOI_GCN_*.xlsx'))) == 2


def test_luu_o_khac_doi_ngoai_van_luu(so, may):
    _ghi_ngoai(so, {'1_2': {'Ghi chú': 'Excel ghi'}})                                             # ô khác đổi (D.142)
    assert _luu(may, _td(**{'1_1': {'Ghi chú': ('', 'web')}})).status_code == 200
    assert _o(so, '1_1', 'Ghi chú') == 'web' and _o(so, '1_2', 'Ghi chú') == 'Excel ghi'


def test_luu_o_dang_sua_bi_ghi_ngoai_409_khong_ghi(so, may):
    _ghi_ngoai(so, {'1_1': {'Ghi chú': 'Excel ghi'}})
    m = so.THEO_DOI_PATH.stat().st_mtime_ns
    r = _luu(may, _td(**{'1_1': {'Ghi chú': ('', 'web')}}))
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi'
    assert r.json()['loi'] == 'File đã bị sửa ngoài (Excel?) sau khi nạp: 1_1 "Ghi chú" — bấm ↻ Đọc lại rồi sửa lại.'   # D.140
    assert r.json()['doi_ngoai'] == [['1_1', 'Ghi chú']] and so.THEO_DOI_PATH.stat().st_mtime_ns == m


def test_luu_so_goc_trong_khoa_ghi(so, may, monkeypatch):
    """A10 / D.141: tab khác ghi đúng ô đó trong khe giữa lúc kiểm và lúc ghi → phép so trong khóa ghi bắt, không đè."""
    import api.routers.so_theo_doi as S

    def ghi_xen(dv):
        _ghi_ngoai(so, {'1_1': {'Ghi chú': 'tab khác'}})
        return False
    monkeypatch.setattr(S, '_buoc2_dang_chay', ghi_xen)
    r = _luu(may, _td(**{'1_1': {'Ghi chú': ('', 'web')}}))
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi' and _o(so, '1_1', 'Ghi chú') == 'tab khác'
    assert not list(so.THEO_DOI_BACKUP.glob('*.xlsx')) and not list(so.THEO_DOI_DIR.glob('*.tmp'))   # không sao lưu / file tạm thừa


def test_luu_o_so_da_mang_dung_gia_tri_go_khong_xung_dot(so, may, monkeypatch):
    """D.161 / B32: nơi khác (ghi sổ nền, Bước 5) đã ghi ĐÚNG giá trị mình gõ → không 409, vẫn lưu các ô còn lại (cả trong khóa ghi)."""
    import api.routers.so_theo_doi as S
    _ghi_ngoai(so, {'1_1': {T.HO_SO_GCN: 'AB 9'}})                                                # trước khi kiểm
    r = _luu(may, _td(**{'1_1': {T.HO_SO_GCN: ('', 'AB 9'), 'Ghi chú': ('', 'web')}}))
    assert r.status_code == 200, r.json()
    assert _o(so, '1_1', 'Ghi chú') == 'web'

    def ghi_xen(dv):
        _ghi_ngoai(so, {'1_2': {'Ghi chú': 'nền ghi'}})
        return False
    monkeypatch.setattr(S, '_buoc2_dang_chay', ghi_xen)                                           # trong khe giữa kiểm và ghi
    r = _luu(may, _td(**{'1_2': {'Ghi chú': ('', 'nền ghi'), 'Lý do chưa thu': ('', 'x')}}))
    assert r.status_code == 200, r.json()
    assert _o(so, '1_2', 'Lý do chưa thu') == 'x' and sorted(map(tuple, r.json()['ghi'])) == [('1_2', 'Ghi chú'), ('1_2', 'Lý do chưa thu')]


def test_luu_buoc2_dang_chay_423(so, may, dv, monkeypatch):
    monkeypatch.setattr(dv.viec.runner, 'is_running', lambda: True)
    monkeypatch.setattr(dv.viec.runner, 'status', lambda: {'argv': ['python', 'scripts/2_gcn_tracker.py', '--dia-ban', 't/p']})
    m = so.THEO_DOI_PATH.stat().st_mtime_ns
    r = _luu(may, _td(**{'1_1': {'Ghi chú': ('', 'web')}}))
    assert r.status_code == 423 and r.json() == {'loi': 'Bước 2 đang chạy trên sổ này, chờ xong.', 'ma': 'dang_chay_viec'}   # D.166
    assert so.THEO_DOI_PATH.stat().st_mtime_ns == m
    # Bước 1 kèm Bước 2 (--roi-buoc-2, 16/11/2026) cũng chặn; Bước 1 tách theo thôn (không kèm) thì không
    monkeypatch.setattr(dv.viec.runner, 'status', lambda: {'argv': ['1_process_land_data.py', '--moi', 'a.xlsx', '--roi-buoc-2']})
    assert _luu(may, _td(**{'1_1': {'Ghi chú': ('', 'web')}})).status_code == 423 and so.THEO_DOI_PATH.stat().st_mtime_ns == m
    monkeypatch.setattr(dv.viec.runner, 'status', lambda: {'argv': ['1_process_land_data.py', '--tach-theo-thon', '--dot', 'p1']})
    assert _luu(may, _td(**{'1_1': {'Ghi chú': ('', 'web')}})).status_code == 200
    monkeypatch.setattr(dv.viec.runner, 'status', lambda: {'argv': ['python', 'scripts/4_ocr.py']})          # việc khác: vẫn lưu
    assert _luu(may, _td(**{'1_1': {'Ghi chú': ('web', 'web 2')}})).status_code == 200
    monkeypatch.undo()                                                                            # trước khi runner_tam.stop() dọn


def test_luu_dang_khoa_423(so, may, dv, monkeypatch):
    import api.routers.so_theo_doi as S
    monkeypatch.setattr(S, 'CHO_KHOA', 0.05)
    with dv.khoa.giu(f'so_theo_doi:{dv.root}:t/p'):
        r = _luu(may, _td(**{'1_1': {'Ghi chú': ('', 'web')}}))
    assert r.status_code == 423 and r.json()['ma'] == 'dang_khoa' and _o(so, '1_1', 'Ghi chú') is None


@pytest.mark.parametrize('thay_doi, cau', [
    (_td(**{'1_1': {'Mã tờ-thửa': ('1_1', '9_9')}}), '1_1: cột "Mã tờ-thửa" không được sửa trên web'),              # D.135
    (_td(**{'1_1': {'Tình trạng giấy': ('Chưa rõ', 'Có lẽ')}}), '1_1: "Tình trạng giấy" phải là một trong'),         # D.136
    ({}, 'Không có thay đổi nào để lưu.'),
])
def test_luu_422_khong_ghi(so, may, thay_doi, cau):
    m = so.THEO_DOI_PATH.stat().st_mtime_ns
    r = _luu(may, thay_doi)
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai' and cau in r.json()['loi']
    assert so.THEO_DOI_PATH.stat().st_mtime_ns == m


def test_luu_thua_khong_con_ghi_phan_con_lai(so, may):
    r = _luu(may, _td(**{'1_1': {'Ghi chú': ('', 'web')}, '9_9': {'Ghi chú': ('', 'x')}}))
    assert r.status_code == 200 and r.json()['khong_co'] == ['9_9'] and r.json()['ghi_may'] == 1       # D.147
    assert _o(so, '1_1', 'Ghi chú') == 'web'


def test_luu_dong_khoa_trong_422(so, may):
    r = _luu(may, _td(**{'': {'Ghi chú': ('', 'x')}}))
    assert r.status_code == 422 and r.json()['loi'].startswith('Không lưu được: Dòng có Mã tờ-thửa trống trong sổ')   # D.148


@pytest.mark.parametrize('loi, status, ma, dau', [
    (PermissionError(13, 'x'), 423, 'file_dang_mo', 'Không ghi được: file đang mở trong Excel.'),                    # D.170
    (T.SoDaDoi('x'), 409, 'du_lieu_doi', 'Sổ vừa được ghi ở nơi khác'),                                            # D.145
    (OSError(28, 'đầy đĩa'), 500, 'loi_ghi', 'Không ghi được sổ:'),                                                 # D.171
])
def test_luu_loi_ghi_giu_dem(so, may, monkeypatch, loi, status, ma, dau):
    def nem(*a, **k):
        raise loi
    monkeypatch.setattr(T, 'luu_so', nem)
    r = _luu(may, _td(**{'1_1': {'Ghi chú': ('', 'web')}}))
    assert r.status_code == status and r.json()['ma'] == ma and r.json()['loi'].startswith(dau)
    assert _o(so, '1_1', 'Ghi chú') is None and 'Traceback' not in r.text


def test_luu_ngu_canh_lech_409_khong_ghi(so, may, may_khac):
    so.tao_dia_ban('t', 'q', root=so.DATA_ROOT)
    assert may.put('/api/dia-ban/dang-chon', json={'dia_ban': 't/q'}).status_code == 200
    r = _luu(may_khac, _td(**{'1_1': {'Ghi chú': ('', 'web')}}))
    assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi'                               # D.164
    config.dat_dia_ban('t/p', root=so.DATA_ROOT, root_mau=config.PROJECT_ROOT)
    assert _o(so, '1_1', 'Ghi chú') is None
    r = may_khac.c.post(f'{URL}/luu', json={'thay_doi': {}}, headers={'X-GTDD': '1'})               # thiếu header ngữ cảnh → 422
    assert r.status_code == 422


def test_doc_lai(so, may, dv):
    may.get(f'{URL}/dong')
    assert any(k[:1] == ('so_bang',) for k in dv.nho)
    assert may.post(f'{URL}/doc-lai').status_code == 200
    assert not any(k[:1] == ('so_bang',) for k in dv.nho)


# ------------------------------------------------------------------------------------------------ mở hồ sơ (máy)
def test_mo_ho_so(so, may, monkeypatch):
    mo = []
    monkeypatch.setattr(paths, 'mo_thu_muc', mo.append)
    d = so.thu_muc_dot('ocr_x')['HO_SO'] / 'AB 1'
    d.mkdir(parents=True)
    r = may.post(f'{URL}/mo-ho-so', json={'ma': 'AB 1', 'phien': 'ocr_x'})
    assert r.status_code == 200 and mo == [d] and r.json()['cau'].startswith('Đã mở thư mục hồ sơ AB 1 (phiên ocr_x)')    # D.199
    r = may.post(f'{URL}/mo-ho-so', json={'ma': 'AB 1', 'phien': ''})                              # phiên trống → tìm mọi phiên
    assert r.status_code == 200 and mo[-1] == d
    r = may.post(f'{URL}/mo-ho-so', json={'ma': 'CD 2', 'phien': 'ocr_x'})
    assert r.status_code == 404 and r.json()['loi'].startswith('Không thấy thư mục hồ sơ CD 2 trong phiên ocr_x trên máy này')   # D.200
    for sai in ('..', '.', '../ocr_x', 'a/b', 'a\\b', '.an', 'C:', 'C:x'):
        r = may.post(f'{URL}/mo-ho-so', json={'ma': sai, 'phien': 'ocr_x'})
        assert r.status_code == 422, sai                                                          # D.178
    r = may.post(f'{URL}/mo-ho-so', json={'ma': 'AB 1', 'phien': '..'})                           # phiên lạ → tìm mọi phiên, không thoát ho_so/
    assert r.status_code == 200 and mo[-1] == d
    (so.thu_muc_dot('ocr_x')['HO_SO'] / 'Hồ sơ Ý').mkdir()
    r = may.post(f'{URL}/mo-ho-so', json={'ma': unicodedata.normalize('NFD', 'Hồ sơ Ý'), 'phien': 'ocr_x'})   # mã gõ dấu rời
    assert r.status_code == 200 and mo[-1].name == 'Hồ sơ Ý'
    assert len(mo) == 4


def test_mo_ho_so_thua_phu_cua_don_nhieu_thua(so, may, monkeypatch):
    """Đơn nhiều thửa: không có thư mục mang mã của thửa phụ → bảng rà soát của phiên đơn, dòng có ô C = mã → thư mục hồ sơ đơn chung."""
    from ocr import review
    mo = []
    monkeypatch.setattr(paths, 'mo_thu_muc', mo.append)
    td = so.thu_muc_dot('ddk_x')
    d = td['HO_SO'] / 'CHUACOGIAY_1_9_9'
    d.mkdir(parents=True)
    (td['DOT'] / 'ra_soat.xlsx').write_bytes(b'')
    monkeypatch.setattr(review, 'read_review', lambda p, full=False: [
        {'_ma_ho_so': 'CHUACOGIAY_1_9_9', 'C': 'CHUACOGIAY_1_9_9'}, {'_ma_ho_so': 'CHUACOGIAY_1_9_9', 'C': 'CHUACOGIAY_1_9_10'}])
    r = may.post(f'{URL}/mo-ho-so', json={'ma': 'chuacogiay_1_9_10', 'phien': ''})
    assert r.status_code == 200 and mo == [d]
    assert r.json()['cau'] == 'Đã mở thư mục hồ sơ CHUACOGIAY_1_9_9 (phiên ddk_x — đơn chung của thửa chuacogiay_1_9_10) trong Explorer.'
    assert may.post(f'{URL}/mo-ho-so', json={'ma': 'CHUACOGIAY_1_9_11', 'phien': 'ddk_x'}).status_code == 404


# ------------------------------------------------------------------------------------------------ chế độ kho
@pytest.fixture
def so_kho(kg):
    T.chay_tren_kho(nguon(('1_1',), ('1_2',)))
    return kg


def test_kho_doc_luu_xung_dot_va_buoc2_dang_chay(so_kho, may, dv, monkeypatch):
    d = may.get(f'{URL}/dong').json()
    assert d['che_do'] == 'drive' and [r['Mã tờ-thửa'] for r in d['dong']] == ['1_1', '1_2']
    assert d['link_sheet']['url'].startswith('https://docs.google.com/spreadsheets/d/')            # D.202
    assert d['sheets'] == [{'ma': T.TRACKER_SHEET, 'nhan': 'Thửa phân loại'}]
    # người khác sửa Ghi chú của 1_1 trên trình duyệt sau khi mình nạp
    k, b = so_kho.mo()
    t = tracker_io.so_kho(k, 't/p')
    tracker_io.apply_changes_kho(b, t, {'1_1': {'Ghi chú': 'Bình'}}, {'1_1': {'Ghi chú': ''}})
    monkeypatch.setattr(dv.viec.runner, 'is_running', lambda: True)                                # Bước 2 đang chạy: kho vẫn lưu (D.167)
    monkeypatch.setattr(dv.viec.runner, 'status', lambda: {'argv': ['2_gcn_tracker.py']})
    r = _luu(may, _td(**{'1_1': {'Ghi chú': ('', 'An')}, '1_2': {'Ghi chú': ('', 'An 2')}, '9_9': {'Ghi chú': ('', 'x')}}))
    assert r.status_code == 200, r.json()
    j = r.json()
    assert j['ghi'] == [['1_2', 'Ghi chú']] and j['cau'] == 'Đã lưu 1 thửa lên Google Sheet.'      # D.196
    assert [(x['khoa'], x['cot'], x.get('hien_tai')) for x in j['xung_dot']] == [('1_1', 'Ghi chú', 'Bình')]   # D.152
    assert j['khong_co'] == ['9_9']                                                                # D.153
    rows = tracker_io.load_kho(b, tracker_io.so_kho(k, 't/p'))
    assert {r['Mã tờ-thửa']: r['Ghi chú'] for r in rows} == {'1_1': 'Bình', '1_2': 'An 2'}
    monkeypatch.setattr(dv.viec.runner, 'is_running', lambda: False)


def test_kho_loi_doc_cau_khong_traceback(so_kho, may, monkeypatch):
    from kho.loi import KhoMatKetNoi

    def nem(*a, **k):
        raise KhoMatKetNoi('mất mạng')
    monkeypatch.setattr(tracker_io, 'so_kho_nho', nem)
    r = may.get(f'{URL}/dong')
    assert r.status_code == 502 and r.json()['loi'].startswith('Không đọc được sổ trên kho Drive: ')    # D.175
    assert 'Traceback' not in r.text and 'KhoMatKetNoi' not in r.text


def test_kho_chua_co_so(kg, may):
    r = may.get(f'{URL}/dong')
    assert r.status_code == 404 and r.json()['loi'] == ('Chưa có sổ theo dõi trên kho. Chạy Bước 1 (Phân loại) ở '
                                                                  'trang Chạy bước Excel — xong là sổ tự tạo.')   # D.173
    assert may.post(f'{URL}/mo-ho-so', json={'ma': 'AB 1'}).status_code == 409
