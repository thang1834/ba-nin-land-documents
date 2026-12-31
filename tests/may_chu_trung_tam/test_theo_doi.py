"""Sổ theo dõi trên máy chủ trung tâm: nhập từ THEO_DOI_GCN.xlsx, đọc có lọc / tìm / phân trang đúng như dòng tracker_io.load, sửa cột
vàng với khóa theo dòng, dựng lại file cho Bước 5 và đưa những ô Bước 5 đổi trở lại CSDL (không đè ô người khác vừa sửa)."""

import json

import pytest
from sqlalchemy import func, select

from trung_tam import bo_chay, lam_viec
from trung_tam import ho_so as HS
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import theo_doi as TD
from trung_tam.kho_tep import FileStore
from trung_tam.quan_tri import main as lenh_quan_tri
from trung_tam.quan_tri import import_tracker

MA_DB = 'tinh_t/xa_p'


def _dong_so(khoa, chu='', nguon='Đất ở - Có chủ', **kw):
    _, T = TD.error()
    to, thua = khoa.split('_')
    d = {'Mã tờ-thửa': khoa, 'Xã 2 cấp': 'Xã P', 'Xã 3 cấp': 'Xã Cũ', 'Số tờ bản đồ': to, 'Số thứ tự thửa đất': thua, 'Loại đất': 'Đất ở',
         'Mã loại đất': 'ONT', 'Diện tích': '86.3', 'Thông tin chủ': chu, 'Sheet nguồn': nguon, **T.DEFAULTS}
    d.update(kw)
    return d


def _ghi_so(duong, dong):
    """File sổ như Bước 2 ghi (write_tracker): dòng Sheet nguồn "Hồ sơ OCR" tự vào sheet HỒ SƠ OCR."""
    import pandas as pd
    _, T = TD.error()
    duong.parent.mkdir(parents=True, exist_ok=True)
    T.write_tracker(pd.DataFrame(dong, columns=TD.value_column()), [], duong)


@pytest.fixture
def goc(tmp_path):
    _, T = TD.error()
    g = tmp_path / 'du_an'
    _ghi_so(g / 'data' / 'tinh_t' / 'xa_p' / 'theo_doi' / 'THEO_DOI_GCN.xlsx', [
        _dong_so('12_34', 'Nguyễn Văn Giả'),
        _dong_so('47_5', 'Trần Thị Giả', **{'Diện tích': '100'}),
        _dong_so('7_8', 'Lê Văn Giả', **{T.COLLECTED_GCN: T.COLLECTED_GCN, T.DOSSIER_GCN: 'AB 000123', T.SESSION_GCN: 'ocr_thon_a'}),
        _dong_so('9_9', '', nguon='NN - Chưa có chủ', **{T.DKDD_FORM: 'CHUACOGIAY_01234_9_9', T.COLLECTED_CCCD: T.COLLECTED_CCCD}),
        _dong_so('99_1', 'Phạm Thị Ocr', nguon=T.SHEET_OCR, **{'Tình trạng cấp GCN': 'Đã cấp', T.DOSSIER_GCN: 'CD 000001'})])
    return g


@pytest.fixture
def dia_ban(phien):
    db = M.Locality(ma=MA_DB, ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234')
    phien.add(db)
    phien.commit()
    return db


@pytest.fixture
def so(phien, dia_ban, goc):
    _, T = TD.error()
    assert import_tracker(phien, MA_DB, goc) == {T.TRACKER_SHEET: 4, T.OCR_SHEET: 1}
    phien.commit()
    return goc / 'data' / 'tinh_t' / 'xa_p' / 'theo_doi' / 'THEO_DOI_GCN.xlsx'


def _doc(kh, h, db_id, **q):
    r = kh.get(f'/api/v1/dia-ban/{db_id}/so-theo-doi', headers=h, params=q)
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------------------------------------------------ nhập + đọc
def test_nhap_roi_doc_ra_dung_dong_cua_trang_so_theo_doi_tren_may(may_khach, vao, dia_ban, so):
    tio, T = TD.error()
    h = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    d = _doc(may_khach, h, dia_ban.id)
    assert d['tab'] == T.TRACKER_SHEET and d['tong'] == 4 and d['cac_tab'] == [
        {'ten': T.TRACKER_SHEET, 'nhan': 'Thửa phân loại', 'tong': 4}, {'ten': T.OCR_SHEET, 'nhan': 'Hồ sơ OCR', 'tong': 1}]
    assert d['cot'] == T.ALL_COLUMNS and d['cot_vang'] == T.MANUAL_COLUMNS and d['lua_chon'] == T.DROPDOWNS and d['loc'] == tio.SUBMISSION_FILTERS
    assert d['an_san'] == list(tio.DEFAULT_HIDDEN_COLUMNS) and set(d['an_san']) <= set(T.ALL_COLUMNS)      # cột ẩn sẵn như trang trên máy
    tu_file, _ = tio.load(so)
    for x, f in zip(d['dong'], tu_file):
        assert {k: v for k, v in x.items() if k not in ('id', 'tab', 'phien_ban', '_mo')} == f and x['phien_ban'] == 1 and x['tab'] == T.TRACKER_SHEET
    # cột Xem hồ sơ: dòng không ghi mã → null; có mã mà máy chủ chưa có hồ sơ → co False (mã + phiên như cột Mở hồ sơ trên máy)
    assert d['cot_mo'] == [T.DOSSIER_GCN, T.SESSION_GCN, T.DKDD_FORM, T.SESSION_DKDD]
    assert [x['_mo'] for x in d['dong']] == [None, None, {'ma': 'AB 000123', 'phien': 'ocr_thon_a', 'co': False},
                                             {'ma': 'CHUACOGIAY_01234_9_9', 'phien': '', 'co': False}]
    assert [x['Mã tờ-thửa'] for x in d['dong']] == ['12_34', '47_5', '7_8', '9_9'] and [x['STT'] for x in d['dong']] == ['1', '2', '3', '4']
    assert d['dong'][0]['Diện tích'] == '86.3' and d['dong'][1]['Diện tích'] == '100' and d['dong'][2][T.DOSSIER_GCN] == 'AB 000123'
    ocr = _doc(may_khach, h, dia_ban.id, tab=T.OCR_SHEET)
    assert ocr['tong'] == 1 and ocr['dong'][0]['Mã tờ-thửa'] == '99_1' and ocr['dong'][0]['Sheet nguồn'] == T.SHEET_OCR
    # tìm (có dấu / không dấu, theo chủ, mã tờ-thửa, mã hồ sơ), lọc đã nộp / chưa nộp, phân trang
    assert [x['Mã tờ-thửa'] for x in _doc(may_khach, h, dia_ban.id, tim='tran thi')['dong']] == ['47_5']
    assert [x['Mã tờ-thửa'] for x in _doc(may_khach, h, dia_ban.id, tim='Trần Thị')['dong']] == ['47_5']
    assert [x['Mã tờ-thửa'] for x in _doc(may_khach, h, dia_ban.id, tim='ab 000123')['dong']] == ['7_8']
    assert [x['Mã tờ-thửa'] for x in _doc(may_khach, h, dia_ban.id, tim='chuacogiay')['dong']] == ['9_9']
    assert _doc(may_khach, h, dia_ban.id, tim='100%')['tong'] == 0                               # ký tự % không thành ký tự đại diện
    assert [x['Mã tờ-thửa'] for x in _doc(may_khach, h, dia_ban.id, gcn='Đã nộp')['dong']] == ['7_8']
    assert _doc(may_khach, h, dia_ban.id, gcn='Chưa nộp')['tong'] == 3 and _doc(may_khach, h, dia_ban.id, don='Đã nộp')['tong'] == 1
    assert _doc(may_khach, h, dia_ban.id, gcn='Chưa nộp', don='Chưa nộp')['tong'] == 2
    assert _doc(may_khach, h, dia_ban.id, gcn='Đã nộp', don='Đã nộp')['tong'] == 0                 # ô tích Một trong hai
    assert _doc(may_khach, h, dia_ban.id, gcn='Đã nộp', don='Đã nộp', hoac=True)['tong'] == 2
    assert _doc(may_khach, h, dia_ban.id, gcn='Đã nộp', hoac=True)['tong'] == 1
    trang = _doc(may_khach, h, dia_ban.id, bo_qua=1, gioi_han=2)
    assert trang['tong'] == 4 and [x['Mã tờ-thửa'] for x in trang['dong']] == ['47_5', '7_8']
    # quyền và tham số sai
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/so-theo-doi', headers=vao('la@gmail.com')).status_code == 403
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/so-theo-doi').status_code == 401
    for q in ({'tab': 'Sheet lạ'}, {'gcn': 'lạ'}, {'gioi_han': 9999}):
        assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/so-theo-doi', headers=h, params=q).status_code == 422, q


def test_nhap_de_chi_sua_thua_khac(phien, dia_ban):
    """Nhập đè so theo (tab, Mã tờ-thửa): thửa không đổi giữ nguyên, thửa khác thì sửa, thêm / xóa phần chênh, thứ tự theo file — sổ cuối
    như nhập mới. Sổ trống nhập lần đầu không ghi từng thửa vào lịch sử."""
    _, T = TD.error()
    db2 = M.Locality(ma='tinh_t/xa_q', ten_tinh='Tỉnh T', ten_xa='Xã Q')
    phien.add(db2)
    phien.commit()
    COT = ('tab', 'ma_to_thua', *TD.COLUMN_WRITE)

    def doc(db_id):
        return phien.execute(select(M.ParcelTracking).where(M.ParcelTracking.dia_ban_id == db_id)
                             .order_by(M.ParcelTracking.tab, M.ParcelTracking.thu_tu).execution_options(populate_existing=True)).scalars().all()

    def lich_su():
        return [(x.viec, x.nhom, x.ma) for x in phien.execute(select(M.History).where(M.History.dia_ban_id == dia_ban.id).order_by(M.History.id)).scalars()]
    cu = {T.TRACKER_SHEET: [_dong_so('1_1', 'A'), _dong_so('1_2', 'B'), _dong_so('1_3', 'C')], T.OCR_SHEET: [_dong_so('1_1', 'A', T.SHEET_OCR)]}
    moi = {T.TRACKER_SHEET: [_dong_so('1_4', 'D'), _dong_so('1_1', 'A'), _dong_so('1_3', 'C khác', **{T.COLLECTED_GCN: T.COLLECTED_GCN})],
           T.OCR_SHEET: [_dong_so('1_1', 'A', T.SHEET_OCR)]}
    TD.import_ledger(phien, dia_ban, cu)
    phien.commit()
    assert lich_su() == []
    truoc = {(b.tab, b.ma_to_thua): (b.id, b.phien_ban, b.sua_luc) for b in doc(dia_ban.id)}
    TD.import_ledger(phien, dia_ban, cu, overwrite=True)                                                 # không đổi gì
    phien.commit()
    assert lich_su() == [] and {(b.tab, b.ma_to_thua): (b.id, b.phien_ban, b.sua_luc) for b in doc(dia_ban.id)} == truoc
    TD.import_ledger(phien, dia_ban, moi, overwrite=True)
    TD.import_ledger(phien, db2, moi)
    phien.commit()
    sau = doc(dia_ban.id)
    assert [[getattr(b, c) for c in COT] for b in sau] == [[getattr(b, c) for c in COT] for b in doc(db2.id)]
    ban = {(b.tab, b.ma_to_thua): b for b in sau}
    for k in ((T.TRACKER_SHEET, '1_1'), (T.TRACKER_SHEET, '1_3'), (T.OCR_SHEET, '1_1')):
        assert ban[k].id == truoc[k][0]
    assert ban[T.TRACKER_SHEET, '1_3'].phien_ban == 2 and ban[T.TRACKER_SHEET, '1_3'].da_nop_gcn and ban[T.OCR_SHEET, '1_1'].phien_ban == 1
    # 1_1 chỉ đổi thứ tự: không vào lịch sử
    assert sorted(lich_su()) == [('sua', T.TRACKER_SHEET, '1_3'), ('them', T.TRACKER_SHEET, '1_4'), ('xoa', T.TRACKER_SHEET, '1_2')]
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'theo_doi', M.AuditLog.dia_ban_id == dia_ban.id).order_by(M.AuditLog.id)).scalars().all()
    assert [{k: n.sau[k] for k in ('them', 'sua', 'xoa')} for n in nk] == [
        {'them': 4, 'sua': 0, 'xoa': 0}, {'them': 0, 'sua': 0, 'xoa': 0}, {'them': 1, 'sua': 2, 'xoa': 1}]


def test_dia_ban_chua_co_so(may_khach, vao, dia_ban):
    d = _doc(may_khach, vao('xem@gmail.com', quyen={dia_ban.id: 'xem'}), dia_ban.id)
    assert d['cac_tab'] == [] and d['dong'] == [] and d['tong'] == 0 and d['cot_vang']


def test_sap_theo_cot_va_chi_dong_co_canh_bao(may_khach, vao, dia_ban, so):
    """Sắp theo cột trên cả các dòng đã lọc (quy tắc của trang trên máy: số trước chữ, bỏ dấu, ô trống luôn cuối) và ô Chỉ dòng có
    cảnh báo — phân trang sau khi sắp."""
    tio, T = TD.error()
    a = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    ma = lambda **q: [x['Mã tờ-thửa'] for x in _doc(may_khach, a, dia_ban.id, **q)['dong']]      # noqa: E731
    assert ma(sap='Thông tin chủ') == ['7_8', '12_34', '47_5', '9_9']                              # Lê < Nguyễn < Trần; ô trống cuối
    assert ma(sap='Thông tin chủ', giam=True) == ['47_5', '12_34', '7_8', '9_9']                   # giảm dần: ô trống vẫn cuối
    assert ma(sap='Diện tích', giam=True)[0] == '47_5' and ma(sap='Số tờ bản đồ') == ['7_8', '9_9', '12_34', '47_5']     # so theo số, không theo chữ
    assert ma(sap='STT', giam=True) == ['9_9', '7_8', '47_5', '12_34']
    d = _doc(may_khach, a, dia_ban.id, sap='Thông tin chủ', giam=True, bo_qua=1, gioi_han=2)
    assert d['tong'] == 4 and [x['Mã tờ-thửa'] for x in d['dong']] == ['12_34', '7_8'] and d['sap'] == 'Thông tin chủ' and d['giam'] is True
    assert ma(sap='Thông tin chủ', gcn='Chưa nộp') == ['12_34', '47_5', '9_9'] and ma(sap='Thông tin chủ', tim='van gia') == ['7_8', '12_34']
    khong_sap = _doc(may_khach, a, dia_ban.id)
    assert khong_sap['sap'] == '' and khong_sap['giam'] is False
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/so-theo-doi', headers=a, params={'sap': 'Cột lạ'}).status_code == 422
    # ba quy tắc của cột Kiểm tra, mỗi dòng một quy tắc
    assert ma(canh_bao=True) == [] and _doc(may_khach, a, dia_ban.id, canh_bao=True)['tong'] == 0
    ds = {x['Mã tờ-thửa']: x for x in khong_sap['dong']}
    for khoa, thay in (('12_34', {'Tình trạng cấp GCN': 'Chưa cấp'}), ('47_5', {'Tình trạng giấy': 'Báo mất'}), ('9_9', {'Xác minh chủ': 'Đã xác minh'})):
        r = may_khach.patch(f'/api/v1/so-theo-doi/{ds[khoa]["id"]}', headers=a, json={'phien_ban': 1, 'thay_doi': thay})
        assert r.status_code == 200 and r.json()['dong'][T.CHECK_COLUMN], r.text
    cb = _doc(may_khach, a, dia_ban.id, canh_bao=True)
    assert cb['tong'] == 3 and [x['Mã tờ-thửa'] for x in cb['dong']] == ['12_34', '47_5', '9_9'] and all(x[T.CHECK_COLUMN] for x in cb['dong'])
    assert ma(canh_bao=True, tim='tran') == ['47_5'] and ma(canh_bao=True, sap='Thông tin chủ', giam=True) == ['47_5', '12_34', '9_9']
    theo_kiem = ma(sap=T.CHECK_COLUMN)                                                             # sắp theo cột tính lại: dòng không cảnh báo cuối
    assert theo_kiem[-1] == '7_8' and set(theo_kiem[:3]) == {'12_34', '47_5', '9_9'}
    # cột mà quy tắc Kiểm tra đọc phải nằm đủ trong CHECK_COLUMNS (máy chủ chỉ lấy các ô này của cả sổ)
    day_du = _doc(may_khach, a, dia_ban.id)['dong']
    assert [tio.check_rules({c: x[c] for c in tio.CHECK_COLUMNS}) for x in day_du] == [x[T.CHECK_COLUMN] for x in day_du]


def test_nhap_khong_de_cau_truc_cu_ma_trung(phien, dia_ban, goc, so, capsys, monkeypatch):
    import openpyxl
    _, T = TD.error()
    with pytest.raises(SystemExit, match='không nhập đè'):
        import_tracker(phien, MA_DB, goc)
    assert import_tracker(phien, MA_DB, goc, overwrite=True) == {T.TRACKER_SHEET: 4, T.OCR_SHEET: 1}
    assert phien.execute(select(func.count()).select_from(M.ParcelTracking)).scalar() == 5
    wb = openpyxl.load_workbook(so)
    ws = wb[T.TRACKER_SHEET]
    ws.cell(3, 2).value = ws.cell(2, 2).value                                                  # hai dòng cùng Mã tờ-thửa
    wb.save(so)
    with pytest.raises(SystemExit, match='Mã tờ-thửa trùng'):
        import_tracker(phien, MA_DB, goc, overwrite=True)
    ws.delete_cols(next(c.column for c in ws[1] if c.value == T.DOSSIER_GCN))                    # sổ cấu trúc cũ: thiếu cột
    wb.save(so)
    with pytest.raises(SystemExit, match='còn cấu trúc cũ'):
        import_tracker(phien, MA_DB, goc, overwrite=True)
    so.unlink()
    with pytest.raises(SystemExit, match='Không thấy sổ theo dõi'):
        import_tracker(phien, MA_DB, goc, overwrite=True)


@pytest.mark.usefixtures('db_url_gia')
def test_lenh_nhap_so_theo_doi(monkeypatch, phien, dia_ban, goc, capsys):
    import trung_tam.quan_tri as QT

    class NhaMay:
        def begin(self):
            return self

        def __enter__(self):
            return phien

        def __exit__(self, *a):
            phien.flush()

    monkeypatch.setattr(QT, 'create_db_engine', lambda url: type('E', (), {'dispose': lambda self: None})())
    monkeypatch.setattr(QT, 'create_factory', lambda e: NhaMay())
    assert lenh_quan_tri(['nhap-so-theo-doi', MA_DB, '--goc', str(goc)]) == 0
    assert 'đã nhập 4 dòng sheet THEO DÕI, 1 dòng sheet HỒ SƠ OCR' in capsys.readouterr().out


# ------------------------------------------------------------------------------------------------------------ sửa cột vàng
def test_sua_cot_vang_khoa_theo_dong(phien, may_khach, vao, dia_ban, so):
    _, T = TD.error()
    a, b = vao('a@gmail.com', quyen={dia_ban.id: 'sua'}), vao('b@gmail.com', quyen={dia_ban.id: 'sua'})
    xem = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    ds = {x['Mã tờ-thửa']: x for x in _doc(may_khach, a, dia_ban.id)['dong']}
    d = ds['12_34']
    duong = f'/api/v1/so-theo-doi/{d["id"]}'
    r = may_khach.patch(duong, headers=a, json={'phien_ban': 1, 'thay_doi': {'Tình trạng cấp GCN': 'Chưa cấp', 'Ghi chú': '  hẹn  mai '}})
    assert r.status_code == 200, r.text
    moi = r.json()['dong']
    assert moi['phien_ban'] == 2 and moi['Tình trạng cấp GCN'] == 'Chưa cấp' and moi['Ghi chú'] == 'hẹn  mai'
    assert moi[T.CHECK_COLUMN] == 'Chưa cấp GCN → Đã thu GCN phải là Không áp dụng'            # cột Kiểm tra tính lại
    # người khác sửa trên bản cũ → 409 kèm bản mới; sửa dòng khác thì không chạm nhau
    rb = may_khach.patch(duong, headers=b, json={'phien_ban': 1, 'thay_doi': {T.COLLECTED_GCN: 'Không áp dụng'}})
    assert rb.status_code == 409 and rb.json()['hien_tai']['Ghi chú'] == 'hẹn  mai' and rb.json()['hien_tai']['phien_ban'] == 2
    assert may_khach.patch(f'/api/v1/so-theo-doi/{ds["47_5"]["id"]}', headers=b, json={'phien_ban': 1, 'thay_doi': {T.COLLECTED_GCN: T.COLLECTED_GCN}}).status_code == 200
    assert may_khach.patch(duong, headers=b, json={'phien_ban': 2, 'thay_doi': {T.COLLECTED_GCN: 'Không áp dụng'}}).json()['dong'][T.CHECK_COLUMN] == ''
    # gửi lại giá trị đang có: không đổi, không tăng phiên bản
    r = may_khach.patch(duong, headers=a, json={'phien_ban': 3, 'thay_doi': {'Ghi chú': 'hẹn  mai'}})
    assert r.json()['khong_doi'] is True and r.json()['dong']['phien_ban'] == 3
    # xóa ô (chuỗi rỗng) + đánh dấu đã nộp → ô lọc của sổ theo ngay
    may_khach.patch(duong, headers=a, json={'phien_ban': 3, 'thay_doi': {'Ghi chú': '', T.DOSSIER_GCN: 'XY 000777'}})
    assert [x['Mã tờ-thửa'] for x in _doc(may_khach, xem, dia_ban.id, gcn='Đã nộp')['dong']] == ['12_34', '47_5', '7_8']
    assert [x['Mã tờ-thửa'] for x in _doc(may_khach, xem, dia_ban.id, tim='xy 000777')['dong']] == ['12_34']
    bg = phien.execute(select(M.ParcelTracking).where(M.ParcelTracking.id == d['id'])).scalar_one()
    phien.refresh(bg)
    assert 'Ghi chú' not in bg.gia_tri and bg.da_nop_gcn is True
    # không sửa được cột nguồn, giá trị ngoài danh sách, thân rỗng; quyền xem không sửa
    for sai in ({'Thông tin chủ': 'x'}, {'Đã thu GCN': 'Rồi'}, {'Cột lạ': 'x'}, {}):
        assert may_khach.patch(duong, headers=a, json={'phien_ban': 4, 'thay_doi': sai}).status_code == 422, sai
    assert may_khach.patch(duong, headers=xem, json={'phien_ban': 4, 'thay_doi': {'Ghi chú': 'x'}}).status_code == 403
    assert may_khach.patch('/api/v1/so-theo-doi/999999', headers=a, json={'phien_ban': 1, 'thay_doi': {'Ghi chú': 'x'}}).status_code == 404
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'theo_doi_thua').order_by(M.AuditLog.id)).scalars().all()
    assert len(nk) == 4 and nk[0].truoc == {'ma_to_thua': '12_34', 'Tình trạng cấp GCN': 'Chưa xác minh', 'Ghi chú': ''}
    assert nk[0].sau == {'Tình trạng cấp GCN': 'Chưa cấp', 'Ghi chú': 'hẹn  mai'}


def test_trang_so_kem_con_tro_su_kien_de_nghe_tiep(may_khach, vao, dia_ban, so):
    """Trang Sổ theo dõi nghe SSE từ `su_kien_id` của lần đọc: lần sửa sau đó tới đúng một sự kiện kèm tab + bản mới của dòng."""
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    trang = _doc(may_khach, h, dia_ban.id)
    d = trang['dong'][0]
    assert may_khach.patch(f'/api/v1/so-theo-doi/{d["id"]}', headers=h, json={'phien_ban': 1, 'thay_doi': {'Ghi chú': 'x'}}).status_code == 200
    sk = []
    for khoi in may_khach.get(f'/api/v1/su-kien?tu={trang["su_kien_id"]}&mot_lan=1', headers=h).text.split('\n\n'):
        dong = dict(x.split(': ', 1) for x in khoi.splitlines() if ': ' in x and not x.startswith(':'))
        if dong:
            sk.append((dong['event'], json.loads(dong['data'])))
    assert [(e, x['doi_tuong'], x['du_lieu']['tab'], x['du_lieu']['dong']['Ghi chú'], x['du_lieu']['dong']['phien_ban']) for e, x in sk] == [
        ('sua', 'theo_doi_thua', 'THEO DÕI', 'x', 2)]
    assert _doc(may_khach, h, dia_ban.id)['su_kien_id'] > trang['su_kien_id']


# ------------------------------------------------------------------------------------------------------------ xem hồ sơ của dòng
def _ho_so(phien, kho, tmp_path, dia_ban, ma_phien, ma, tep):
    """Một hồ sơ đã lên máy chủ: bản ghi ho_so của phiên + file trong kho tệp → {tên file: id ho_so_tep}."""
    po = HS.get_ocr_session(phien, dia_ban.id, ma_phien)
    cac = []
    for ten, noi_dung in tep.items():
        f = tmp_path / 'nguon' / str(dia_ban.id) / ma_phien / ten
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(noi_dung)
        sha256, co, _ = kho.import_file(f)
        cac.append((ten, sha256, co, 2))
    assert HS.apply_dossier(phien, po, None, ma, {'ma_ho_so': ma}, cac) == 'them'
    phien.commit()
    hs = phien.execute(select(M.Dossier).where(M.Dossier.phien_ocr_id == po.id, M.Dossier.ma == ma)).scalar_one()
    return {t.ten: t.id for t in phien.execute(select(M.DossierFile).where(M.DossierFile.ho_so_id == hs.id)).scalars()}


def test_xem_ho_so_cua_dong_theo_quy_tac_cot_mo_ho_so_tren_may(phien, may_khach, app_thu, vao, dia_ban, so, tmp_path, goc_may_chu):
    """Cột Xem hồ sơ: mã ở Hồ sơ GCN/GT (không có thì Đơn ĐKĐĐ), phiên ghi cùng mã trước rồi mới tới phiên đầu tiên theo tên; danh sách
    file PDF + đọc từng file; chỉ file của hồ sơ của chính dòng đó, không sang được địa bàn khác."""
    _, T = TD.error()
    kho = FileStore(goc_may_chu / 'kho_tep')
    app_thu.state.file_store = kho
    # địa bàn P: mã AB 000123 có ở HAI phiên (sổ ghi ocr_thon_a — không phải phiên đầu theo tên); đơn 9_9 không ghi phiên, hồ sơ nằm ở
    # hai phiên đơn, mã trên máy chủ viết thường (thư mục hồ sơ không kể hoa / thường)
    _ho_so(phien, kho, tmp_path, dia_ban, 'a_phien_truoc', 'AB 000123', {'AB 000123 - GCN.pdf': b'%PDF-1.4 phien truoc'})
    tep_a = _ho_so(phien, kho, tmp_path, dia_ban, 'ocr_thon_a', 'AB 000123', {
        'AB 000123 - GT.pdf': b'%PDF-1.4 giay to', 'AB 000123 - GCN.PDF': b'%PDF-1.4 giay chung nhan', 'ghi_chu.txt': b'khong phai pdf'})
    _ho_so(phien, kho, tmp_path, dia_ban, 'ddk_thon_b', 'chuacogiay_01234_9_9', {'don b.pdf': b'%PDF-1.4 don thon b'})
    tep_don = _ho_so(phien, kho, tmp_path, dia_ban, 'ddk_thon_a', 'chuacogiay_01234_9_9', {'don a.pdf': b'%PDF-1.4 don thon a'})
    # địa bàn Q: sổ + hồ sơ CD 000001 — địa bàn P cũng có dòng ghi mã CD 000001 (sheet HỒ SƠ OCR) nhưng KHÔNG có hồ sơ đó
    db_q = M.Locality(ma='tinh_t/xa_q', ten_tinh='Tỉnh T', ten_xa='Xã Q', ma_xa='01235')
    phien.add(db_q)
    phien.flush()
    TD.import_ledger(phien, db_q, {T.TRACKER_SHEET: [_dong_so('1_1', 'Người Xã Q', **{T.DOSSIER_GCN: 'CD 000001'})]})
    tep_q = _ho_so(phien, kho, tmp_path, db_q, 'ocr_xa_q', 'CD 000001', {'CD 000001 - GCN.pdf': b'%PDF-1.4 cua xa q'})
    xem = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    xem_q = vao('q@gmail.com', quyen={db_q.id: 'xem'})

    ds = {x['Mã tờ-thửa']: x for x in _doc(may_khach, xem, dia_ban.id)['dong']}
    assert [ds[k]['_mo'] for k in ('12_34', '7_8', '9_9')] == [None, {'ma': 'AB 000123', 'phien': 'ocr_thon_a', 'co': True},
                                                              {'ma': 'CHUACOGIAY_01234_9_9', 'phien': 'ddk_thon_a', 'co': True}]
    ocr = _doc(may_khach, xem, dia_ban.id, tab=T.OCR_SHEET)['dong'][0]
    assert ocr['_mo'] == {'ma': 'CD 000001', 'phien': '', 'co': False}                          # hồ sơ của xã Q không tính cho xã P
    dong_q = _doc(may_khach, xem_q, db_q.id)['dong'][0]
    assert dong_q['_mo'] == {'ma': 'CD 000001', 'phien': 'ocr_xa_q', 'co': True}

    # danh sách file: chỉ PDF, GCN trước GT; đơn không ghi phiên → phiên đầu tiên theo tên có hồ sơ đó
    duong = f'/api/v1/so-theo-doi/{ds["7_8"]["id"]}/ho-so'
    hs = may_khach.get(duong, headers=xem)
    assert hs.status_code == 200, hs.text
    assert hs.json() == {'ma': 'AB 000123', 'phien': 'ocr_thon_a', 'tep': [
        {'id': tep_a['AB 000123 - GCN.PDF'], 'ten': 'AB 000123 - GCN.PDF', 'so_trang': 2, 'co': len(b'%PDF-1.4 giay chung nhan')},
        {'id': tep_a['AB 000123 - GT.pdf'], 'ten': 'AB 000123 - GT.pdf', 'so_trang': 2, 'co': len(b'%PDF-1.4 giay to')}]}
    don = may_khach.get(f'/api/v1/so-theo-doi/{ds["9_9"]["id"]}/ho-so', headers=xem).json()
    assert [don['phien'], [t['ten'] for t in don['tep']]] == ['ddk_thon_a', ['don a.pdf']]

    # đọc một file: application/pdf, xem ngay trong trình duyệt (inline), đúng nội dung
    r = may_khach.get(f'{duong}/tep/{tep_a["AB 000123 - GCN.PDF"]}', headers=xem)
    assert r.status_code == 200 and r.content == b'%PDF-1.4 giay chung nhan' and r.headers['content-type'] == 'application/pdf'
    assert r.headers['content-disposition'].startswith('inline') and 'GCN.PDF' in r.headers['content-disposition']
    assert may_khach.get(f'/api/v1/so-theo-doi/{dong_q["id"]}/ho-so/tep/{tep_q["CD 000001 - GCN.pdf"]}', headers=xem_q).content == b'%PDF-1.4 cua xa q'

    # quyền: chưa đăng nhập 401; không có quyền ở địa bàn của dòng 403 (cả danh sách lẫn file)
    for d in (duong, f'{duong}/tep/{tep_a["AB 000123 - GT.pdf"]}'):
        assert may_khach.get(d).status_code == 401
        assert may_khach.get(d, headers=xem_q).status_code == 403
        assert may_khach.get(d, headers=vao('la@gmail.com')).status_code == 403
    # file chỉ đọc được qua hồ sơ của CHÍNH dòng đó: file của địa bàn khác, của hồ sơ khác cùng địa bàn, file không phải PDF, id lạ → 404
    for la in (tep_q['CD 000001 - GCN.pdf'], tep_don['don a.pdf'], tep_a['ghi_chu.txt'], 999999):
        r = may_khach.get(f'{duong}/tep/{la}', headers=xem)
        assert r.status_code == 404 and r.json()['ma'] == 'khong_co', la
    # dòng không ghi mã, dòng ghi mã mà máy chủ (địa bàn này) chưa có hồ sơ, dòng không có → 404
    assert may_khach.get(f'/api/v1/so-theo-doi/{ds["12_34"]["id"]}/ho-so', headers=xem).json()['ma'] == 'khong_co'
    for d in (f'/api/v1/so-theo-doi/{ocr["id"]}/ho-so', f'/api/v1/so-theo-doi/{ocr["id"]}/ho-so/tep/{tep_q["CD 000001 - GCN.pdf"]}'):
        r = may_khach.get(d, headers=xem)
        assert r.status_code == 404 and r.json()['ma'] == 'chua_co_ho_so' and 'CD 000001' in r.json()['loi']
    assert may_khach.get('/api/v1/so-theo-doi/999999/ho-so', headers=xem).status_code == 404
    assert may_khach.get('/api/v1/so-theo-doi/999999/ho-so/tep/1', headers=xem).status_code == 404

    # sổ ghi phiên không có hồ sơ đó / mã có ký tự đường dẫn: tìm ở mọi phiên theo tên / không tìm
    sua = vao('sua@gmail.com', quyen={dia_ban.id: 'sua'})
    r = may_khach.patch(f'/api/v1/so-theo-doi/{ds["7_8"]["id"]}', headers=sua, json={'phien_ban': 1, 'thay_doi': {T.SESSION_GCN: 'phien_go_sai'}})
    assert r.status_code == 200, r.text
    assert may_khach.get(duong, headers=xem).json()['phien'] == 'a_phien_truoc'
    may_khach.patch(f'/api/v1/so-theo-doi/{ds["7_8"]["id"]}', headers=sua, json={'phien_ban': 2, 'thay_doi': {T.DOSSIER_GCN: '../AB 000123'}})
    assert _doc(may_khach, xem, dia_ban.id, tim='7_8')['dong'][0]['_mo'] == {'ma': '../AB 000123', 'phien': 'phien_go_sai', 'co': False}
    assert may_khach.get(duong, headers=xem).status_code == 404

    # file không còn trong kho tệp → 404 riêng; máy chủ chưa đặt kho tệp → 503
    kho.path_of(kho.import_file(tmp_path / 'nguon' / str(dia_ban.id) / 'ddk_thon_a' / 'don a.pdf')[0]).unlink()
    r = may_khach.get(f'/api/v1/so-theo-doi/{ds["9_9"]["id"]}/ho-so/tep/{tep_don["don a.pdf"]}', headers=xem)
    assert r.status_code == 404 and r.json()['ma'] == 'chua_co_tep'
    app_thu.state.file_store = None
    assert may_khach.get(f'/api/v1/so-theo-doi/{ds["9_9"]["id"]}/ho-so/tep/{tep_don["don a.pdf"]}', headers=xem).status_code == 503
    # BM-7: chỉ hai lượt đọc được file vào nhật ký `xem_giay_to` (mỗi người + dòng + giờ một dòng); lượt 401 / 403 / 404 / 503 không ghi
    phien.expire_all()
    nk = phien.execute(select(M.AuditLog.email, M.AuditLog.doi_tuong, M.AuditLog.doi_tuong_id, M.AuditLog.dia_ban_id, M.AuditLog.sau)
                       .where(M.AuditLog.hanh_dong == 'xem_giay_to').order_by(M.AuditLog.id)).all()
    assert [tuple(x) for x in nk] == [('xem@gmail.com', 'theo_doi_thua', str(ds['7_8']['id']), dia_ban.id, {'giay': 'PDF hồ sơ', 'ma': 'AB 000123'}),
                                      ('q@gmail.com', 'theo_doi_thua', str(dong_q['id']), db_q.id, {'giay': 'PDF hồ sơ', 'ma': 'CD 000001'})]


def test_xem_ho_so_thua_phu_cua_don_nhieu_thua(phien, may_khach, app_thu, vao, dia_ban, so, tmp_path, goc_may_chu):
    """Đơn nhiều thửa: Bước 5 ghi vào cột Đơn ĐKĐĐ của thửa phụ ô C của dòng rà soát (mã theo chính thửa đó), hồ sơ đơn mang mã thửa
    đầu → Xem hồ sơ tìm qua dòng rà soát có ô C = mã trong sổ, mở hồ sơ đơn chung (21/11/2026). Không dòng rà soát nào → vẫn mờ."""
    _, T = TD.error()
    kho = FileStore(goc_may_chu / 'kho_tep')
    app_thu.state.file_store = kho
    tep = _ho_so(phien, kho, tmp_path, dia_ban, 'ddk_thon_a', 'CHUACOGIAY_01234_9_9', {'don.pdf': b'%PDF-1.4 don chung'})
    po = HS.get_ocr_session(phien, dia_ban.id, 'ddk_thon_a')
    phien.add_all([M.ReviewRow(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong=f'CHUACOGIAY_01234_9_9#{i}', ma_ho_so='CHUACOGIAY_01234_9_9',
                                gia_tri={'C': c}) for i, c in enumerate(('CHUACOGIAY_01234_9_9', 'CHUACOGIAY_01234_47_5'), 1)])
    for ma_to_thua, ma in (('47_5', 'chuacogiay_01234_47_5'), ('12_34', 'CHUACOGIAY_01234_12_34')):
        bg = phien.execute(select(M.ParcelTracking).where(M.ParcelTracking.dia_ban_id == dia_ban.id, M.ParcelTracking.tab == T.TRACKER_SHEET,
                                                       M.ParcelTracking.ma_to_thua == ma_to_thua)).scalar_one()
        bg.gia_tri = {**bg.gia_tri, T.DKDD_FORM: ma, T.SESSION_DKDD: 'ddk_thon_a'}
    phien.commit()
    xem = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    ds = {x['Mã tờ-thửa']: x for x in _doc(may_khach, xem, dia_ban.id)['dong']}
    assert ds['47_5']['_mo'] == {'ma': 'CHUACOGIAY_01234_9_9', 'phien': 'ddk_thon_a', 'co': True}
    assert ds['12_34']['_mo'] == {'ma': 'CHUACOGIAY_01234_12_34', 'phien': 'ddk_thon_a', 'co': False}
    hs = may_khach.get(f'/api/v1/so-theo-doi/{ds["47_5"]["id"]}/ho-so', headers=xem).json()
    assert [hs['ma'], hs['phien'], [t['ten'] for t in hs['tep']]] == ['CHUACOGIAY_01234_9_9', 'ddk_thon_a', ['don.pdf']]
    r = may_khach.get(f'/api/v1/so-theo-doi/{ds["47_5"]["id"]}/ho-so/tep/{tep["don.pdf"]}', headers=xem)
    assert r.status_code == 200 and r.content == b'%PDF-1.4 don chung'
    assert may_khach.get(f'/api/v1/so-theo-doi/{ds["12_34"]["id"]}/ho-so', headers=xem).json()['ma'] == 'chua_co_ho_so'


def test_trang_so_khong_dong_nao_ghi_ma_thi_khong_hoi_ho_so():
    """gan_mo: trang không dòng nào ghi mã hồ sơ thì không đọc bảng ho_so."""
    goi = []
    dong = TD.assign_open(type('P', (), {'execute': lambda self, *a, **k: goi.append(a) or []})(), 1, [{'Mã tờ-thửa': '1_1'}])
    assert goi == [] and dong == [{'Mã tờ-thửa': '1_1', '_mo': None}]


# ------------------------------------------------------------------------------------------------------------ cho Bước 5
def _buoc_5_danh_dau(tep, sao_luu):
    """Như Bước 5 làm trên file sổ: đánh dấu thửa 12_34 đã thu GCN + mã / phiên / tên file, thêm thửa 55_6 (không có trong sổ) vào
    sheet HỒ SƠ OCR."""
    _, T = TD.error()
    return T.mark_collected(tep, {'12_34': ('HS1', 'ocr_thon_a'), '55_6': ('HS5', 'ocr_thon_a')}, sao_luu,
                             parcel={'12_34': {'V': '12', 'W': '34', 'T': '12', 'U': '34', 'xa_cu': 'Xã Cũ', 'chu': ['Nguyễn Văn Giả'], 'dien_tich': 86.3,
                                             'ma_loai': 'ONT', 'dia_chi': 'Thôn A'},
                                   '55_6': {'V': '55', 'W': '6', 'T': '5', 'U': '6', 'xa_cu': 'Xã Cũ', 'chu': ['Người Mới'], 'dien_tich': 120.0,
                                            'ma_loai': 'ONT', 'dia_chi': 'Thôn B'}},
                             file={'12_34': ('HS1-GCN.pdf', 'HS1-GT.pdf')})


def test_dung_file_roi_dua_o_buoc_5_doi_ve_csdl(phien, dia_ban, so, tmp_path):
    tio, T = TD.error()
    tep = tmp_path / 'vt' / 'THEO_DOI_GCN.xlsx'
    truoc = TD.build_file(phien, dia_ban.id, tep)
    # file dựng lại đọc bằng tracker_io.load ra đúng sổ gốc, cả hai sheet
    for tab in (T.TRACKER_SHEET, T.OCR_SHEET):
        assert tio.load(tep, sheet=tab)[0] == tio.load(so, sheet=tab)[0], tab
    assert len(truoc) == 5 and truoc[(T.TRACKER_SHEET, '12_34')]['Thông tin chủ'] == 'Nguyễn Văn Giả'
    kq = _buoc_5_danh_dau(tep, tmp_path / 'sl')
    assert kq['danh_dau'] == ['12_34'] and kq['them'] == ['55_6']
    # trong lúc Bước 5 chạy, một người sửa đúng ô "Đã thu CCCD" của thửa 12_34 và ô Ghi chú của thửa khác
    bg = phien.execute(select(M.ParcelTracking).where(M.ParcelTracking.ma_to_thua == '12_34')).scalar_one()
    for k, v in TD.value_after(bg, {T.COLLECTED_CCCD: 'Chưa', 'Lý do chưa thu': 'người dùng vừa gõ'}).items():
        setattr(bg, k, v)
    bg.gia_tri = {**bg.gia_tri, T.COLLECTED_CCCD: 'Người khác sửa'}
    phien.commit()
    tom_tat = TD.apply_from_file(phien, dia_ban.id, tep, truoc)
    assert tom_tat == {'sua': 1, 'them': 1, 'giu_cua_nguoi_khac': 1}
    phien.commit()
    phien.refresh(bg)
    assert bg.gia_tri[T.COLLECTED_GCN] == T.COLLECTED_GCN and bg.gia_tri[T.DOSSIER_GCN] == 'HS1' and bg.gia_tri[T.SESSION_GCN] == 'ocr_thon_a'
    assert bg.gia_tri[T.FILENAME_GCN] == 'HS1-GCN.pdf' and bg.gia_tri[T.FILENAME_CCCD] == 'HS1-GT.pdf'
    assert bg.gia_tri[T.COLLECTED_CCCD] == 'Người khác sửa' and bg.gia_tri['Lý do chưa thu'] == 'người dùng vừa gõ'   # giữ của người khác
    assert bg.da_nop_gcn is True and bg.phien_ban == 2 and 'hs1' in bg.khoa_tim
    moi = phien.execute(select(M.ParcelTracking).where(M.ParcelTracking.ma_to_thua == '55_6')).scalar_one()
    assert moi.tab == T.OCR_SHEET and moi.thu_tu == 1 and moi.gia_tri['Sheet nguồn'] == T.SHEET_OCR and moi.gia_tri[T.DOSSIER_GCN] == 'HS5'
    assert TD.apply_from_file(phien, dia_ban.id, tep, truoc) == {'sua': 0, 'them': 0, 'giu_cua_nguoi_khac': 1}   # áp lại: không nhân dòng, không ghi lại
    assert phien.execute(select(func.count()).select_from(M.ParcelTracking)).scalar() == 6


def test_dia_ban_chua_co_so_thi_khong_dung_file(phien, dia_ban, tmp_path):
    assert TD.build_file(phien, dia_ban.id, tmp_path / 'x' / 'so.xlsx') is None and not (tmp_path / 'x').exists()


def test_buoc_5_tren_may_chu_danh_dau_vao_so(phien, may_khach, app_thu, vao, dia_ban, so, tmp_path, goc_may_chu):
    """Vòng đủ với script Bước 5 giả: vùng tạm có file sổ → "Bước 5" đánh dấu lên file → việc xong thì sổ trong CSDL đã cập nhật."""
    _, review = RS.error()
    cfg, T = TD.error()[0].paths.config, TD.error()[1]
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': 'HS1#1', '_ma_ho_so': 'HS1', '_trang_thai': 'Đã kiểm', '_ghi_chu_kiem': '', '_issues': '', '_yellow': set()})
    RS.import_table(phien, dia_ban, 'ocr_thon_a', 'ra_soat.xlsx', [r])
    po = phien.execute(select(M.OcrSession)).scalar_one()
    po.manifest, po.tong_ket = {}, {}
    phien.commit()
    kho = FileStore(goc_may_chu / 'kho_tep')
    app_thu.state.file_store = kho
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    v = may_khach.post(f'/api/v1/phien-ocr/{po.id}/bao-cao', headers=h, json={}).json()

    def chay(goc, ma_dia_ban, ma_phien, bang, tham_so):
        dd = cfg.paths(goc, ma_dia_ban)
        assert dd['TRACKING_PATH'].is_file()                                                   # vùng tạm có sổ → Bước 5 thật sẽ cập nhật sổ
        _buoc_5_danh_dau(dd['TRACKING_PATH'], dd['TRACKING_BACKUP'])
        td = cfg.batch_folder(ma_phien, batch_dir=dd['BATCH_DIR'])
        td['REPORT'].mkdir(parents=True)
        (td['REPORT'] / 'BaoCao_ThuThap_OCR_x_15-11-2026_11h00.xlsx').write_bytes(b'PK')
        return 0, 'xong'
    assert lam_viec.run_one_job(app_thu.state.session_factory, kho, chay) == 'xong'
    xong = may_khach.get(f'/api/v1/viec/{v["id"]}', headers=h).json()
    assert xong['ket_qua']['so_theo_doi'] == {'sua': 1, 'them': 1, 'giu_cua_nguoi_khac': 0}
    d = _doc(may_khach, h, dia_ban.id, tim='12_34')['dong'][0]
    assert d[T.COLLECTED_GCN] == T.COLLECTED_GCN and d[T.DOSSIER_GCN] == 'HS1' and d['phien_ban'] == 2
    assert _doc(may_khach, h, dia_ban.id, tab=T.OCR_SHEET)['tong'] == 2
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'theo_doi', M.AuditLog.hanh_dong == 'cap_nhat')).scalar_one()
    assert nk.sau['sua'] == 1 and nk.sau['them'] == 1 and nk.sau['bao_cao'].startswith('BaoCao_')
    sk = []
    for khoi in may_khach.get('/api/v1/su-kien?tu=0&mot_lan=1', headers=h).text.split('\n\n'):
        dong = dict(x.split(': ', 1) for x in khoi.splitlines() if ': ' in x and not x.startswith(':'))
        if dong and json.loads(dong['data'])['doi_tuong'] == 'theo_doi':
            sk.append((dong['event'], json.loads(dong['data'])['du_lieu']))
    assert [e for e, _ in sk] == ['nhap', 'sua'] and sk[1][1]['sua'] == 1 and sk[1][1]['them'] == 1


def test_lenh_chay_buoc_5_co_so_thi_khong_bo_qua_cap_nhat(monkeypatch, tmp_path):
    """chay_buoc_5 chỉ thêm --khong-cap-nhat-so khi vùng tạm không có file sổ."""
    from trung_tam import so_sach as SS
    cfg, _, _ = SS.error()
    goi = []

    class KQ:
        returncode, stdout, stderr = 0, '', ''
    monkeypatch.setattr(bo_chay.subprocess, 'run', lambda lenh, **kw: goi.append(lenh) or KQ())
    bo_chay.run_step5(tmp_path / 'a', MA_DB, 'p', 'ra_soat.xlsx', {})
    tep = cfg.paths(tmp_path / 'b', MA_DB)['TRACKING_PATH']
    tep.parent.mkdir(parents=True)
    tep.write_bytes(b'x')
    bo_chay.run_step5(tmp_path / 'b', MA_DB, 'p', 'ra_soat.xlsx', {'tach_chua_dat': True})
    assert '--khong-cap-nhat-so' in goi[0] and '--khong-cap-nhat-so' not in goi[1] and '--tach-chua-dat' in goi[1]
