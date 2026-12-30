"""Google Sheet "Danh sách phân loại" của trang Chạy bước Excel (bản web): Sheet cố định cho mỗi (địa bàn, phiên) mang bản
PHAN_LOAI_DAT.xlsx đang có trong cây tệp PHỦ quy chủ (trung_tam/phan_loai_sheet.py + trung_tam/phan_loai_phu.py), nút Mở / Chia sẻ /
Tải về, luồng nền 5 phút. Drive giả trong bộ nhớ (test_bao_cao_drive.GiaDrive). Dữ liệu giả, không PII."""

import io

import openpyxl
import pytest

from tests.may_chu_trung_tam.test_bao_cao_drive import CHU, GiaDrive, quen
from trung_tam import bao_cao_drive as BCD
from trung_tam import mo_hinh as M
from trung_tam import muc_luc_drive as ML
from trung_tam import phan_loai_phu as PLP
from trung_tam import phan_loai_sheet as PLS
from trung_tam import tep_dia_ban as TDB

from .test_buoc_2 import kho  # noqa: F401 — fixture dùng chung

COT = ['STT', 'Mã tờ-thửa', 'TDP', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ', 'Ghi chú', 'Tên chủ', 'Tên hồ sơ']


def _xlsx(theo_sheet):
    """bytes file như PHAN_LOAI_DAT.xlsx của Bước 1: dòng 1 tên bảng, dòng 2 tiêu đề; theo_sheet {sheet: [(mã, thông tin chủ, tên chủ)]}."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for sheet, ds in theo_sheet.items():
        ws = wb.create_sheet(sheet)
        ws.append([sheet.upper()])
        ws.append(COT)
        for i, (ma, ttc, tc) in enumerate(ds, 1):
            to, thua = ma.split('_')
            ws.append([i, ma, 'TDP A', int(to), int(thua), ttc, None, tc, None])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _dua(phien, kho, db, tmp_path, dot, theo_sheet):  # noqa: F811
    f = tmp_path / f'{dot}.xlsx'
    f.write_bytes(_xlsx(theo_sheet))
    sha256, co, _ = kho.import_file(f)
    TDB.write(phien, db.id, [(PLS.path_of(dot), sha256, co)])
    phien.commit()
    return sha256


def _doc(b):
    """{sheet: {mã: {cột: (giá trị, chữ đỏ đậm của ô quy chủ?)}}} của một bản xlsx; khóa '_vang' của dòng: cả dòng nền vàng (đã có hồ
    sơ)?"""
    wb = openpyxl.load_workbook(io.BytesIO(b))
    out = {}
    for ws in wb.worksheets:
        hang = list(ws.iter_rows())
        dau = 1 if ws.title == PLP.TAB_OWNER_ASSIGNMENT else 2
        ten = [c.value for c in hang[dau - 1]]
        out[ws.title] = {r[ten.index('Mã tờ-thửa')].value: {**{t: (o.value, bool(o.font.bold) and o.font.color is not None
                                                                         and str(o.font.color.rgb).endswith('C00000')) for t, o in zip(ten, r) if t},
                                                             '_vang': all(o.fill.fgColor.rgb == '00FFF2CC' for o, t in zip(r, ten) if t)}
                         for r in hang[dau:]}
    return out


@pytest.fixture
def db(phien):
    d = M.Locality(ma='tinh_t/xa_s', ten_tinh='Tỉnh T', ten_xa='Xã S', ma_xa='04323')
    phien.add(d)
    phien.commit()
    return d


@pytest.fixture
def drive(app_thu):
    quen(app_thu)
    gia = GiaDrive()
    app_thu.state.drive_store = lambda: gia
    yield gia
    quen(app_thu)


def test_ten_sheet_theo_so_tdp():
    xa = 'Danh sách phân loại — Xã S'
    assert PLS.name_of('Xã S', 'p1', {'p1': 'TDP A'}) == PLS.name_of('Xã S', 'p1', {'p1': ''}) == xa
    hai = {'p1': 'TDP A', 'p2': ''}
    assert [PLS.name_of('Xã S', p, hai) for p in ('p1', 'p2', 'p_cu')] == [f'{xa} — TDP A', f'{xa} — p2', f'{xa} — p_cu']
    assert PLS.name_of('Xã S', 'p_cu', {'p1': 'TDP A'}) == PLS.name_of('Xã S', 'p_cu', {}) == f'{xa} — p_cu'


def _mo(kh, h, db_id, dot):
    return kh.post(f'/api/v1/dia-ban/{db_id}/buoc-1/google-sheet', headers=h, json={'dot': dot})


def test_phu_quy_chu_len_file(tmp_path):
    """phan_loai_phu.phu: ghi vào mọi sheet có thửa (sheet của thửa + TỔNG HỢP), ô có quy chủ tô vàng kể cả khi giá trị đã đúng, tab
    Quy chủ trên bản đồ liệt kê cả thửa không thấy trong file và thửa ngoài danh sách."""
    goc = _xlsx({'TỔNG HỢP': [('1_2', 'Chủ Giả', None), ('1_3', None, None)], 'NN - Có chủ': [('1_2', 'Chủ Giả', None)],
                 'NN - Chưa có chủ': [('1_3', None, 'Tên Đúng')]})
    can = {'1_2': {'Tên chủ': 'Chủ Giả Mới', 'Ghi chú': '=ghi chú', 'Thời điểm': '2026-11-21 09:00:00'},
           '1_3': {'Tên chủ': 'Tên Đúng', 'Thời điểm': '2026-11-21 08:00:00'},
           '9_9': {'Tên chủ': 'Không Thấy', 'Thời điểm': ''}}
    b, kq = PLP.overlay(goc, can, {'5_5': {'Tên chủ': 'Ngoài Giả', 'Thời điểm': '2026-11-20 07:00:00'}}, {'1_3': 'AB 100001; DK 2', '7_7': ''})
    assert kq == {'o': 6, 'thua': 2, 'thieu': 1, 'ho_so': 1}
    d = _doc(b)
    assert d['TỔNG HỢP']['1_2']['Tên chủ'] == ('Chủ Giả Mới', True) and d['NN - Có chủ']['1_2']['Tên chủ'] == ('Chủ Giả Mới', True)
    assert d['NN - Có chủ']['1_2']['Ghi chú'] == ('=ghi chú', True) and d['NN - Có chủ']['1_2']['Thông tin chủ'] == ('Chủ Giả', False)
    assert d['NN - Chưa có chủ']['1_3']['Tên chủ'] == ('Tên Đúng', True)
    # thửa đã có hồ sơ: vàng cả dòng ở mọi sheet có thửa, cột Tên hồ sơ ghi mã; thửa không có hồ sơ không tô
    assert d['NN - Chưa có chủ']['1_3']['_vang'] and d['TỔNG HỢP']['1_3']['_vang'] and not d['TỔNG HỢP']['1_2']['_vang']
    assert d['TỔNG HỢP']['1_3']['Tên hồ sơ'][0] == 'AB 100001; DK 2'
    tab = d[PLP.TAB_OWNER_ASSIGNMENT]
    assert {m: v['Trong danh sách phân loại'][0] for m, v in tab.items()} == {'1_2': PLP.CO, '1_3': PLP.CO, '9_9': PLP.NO_REPLACE,
                                                                              '5_5': PLP.OUTSIDE}
    # giá trị bắt đầu bằng '=' là chữ, không thành công thức — cả ở sheet lẫn tab quy chủ
    wb = openpyxl.load_workbook(io.BytesIO(b))
    o_ghi_chu = {ws.title: [o for hang in ws.iter_rows() for o in hang if o.value == '=ghi chú'] for ws in wb.worksheets}
    assert o_ghi_chu['NN - Có chủ'] and o_ghi_chu[PLP.TAB_OWNER_ASSIGNMENT] and all(o.data_type == 's' for ds in o_ghi_chu.values() for o in ds)
    # file đầu vào đã có tab quy chủ (bản phủ cũ) → dựng tab mới, không nhân đôi
    b2, _ = PLP.overlay(b, {}, {})
    assert openpyxl.load_workbook(io.BytesIO(b2)).sheetnames.count(PLP.TAB_OWNER_ASSIGNMENT) == 1


@pytest.mark.chi_python('Drive giả trong tiến trình (app.state.drive_store)')
def test_mo_danh_sach_phan_loai_phu_quy_chu(may_khach, vao, db, kho, drive, phien, tmp_path, app_thu):  # noqa: F811
    xem = vao('xem@gmail.com', quyen={db.id: 'xem'})
    _dua(phien, kho, db, tmp_path, 'phien_a', {'NN - Có chủ': [('12_34', 'Chủ Giả', None), ('12_35', None, None)]})
    phien.add(M.ParcelClassification(dia_ban_id=db.id, tdp='TDP A', phien='phien_a', ma_to_thua='12_34', gia_tri={}))
    phien.add(M.ParcelOwnerAssignment(dia_ban_id=db.id, ma_to_thua='12_35',
                           gia_tri={'Tên chủ': 'Tên Máy', 'Thời điểm': '2026-11-20 10:00:00', 'TDP': 'TDP A', 'Phiên': 'phien_a'}))
    phien.add(M.ParcelOwnerAssignment(dia_ban_id=db.id, ma_to_thua='12_34',              # TDP khác → không áp vào danh sách của TDP A
                           gia_tri={'Tên chủ': 'Tên TDP Khác', 'Thời điểm': '2026-11-20 10:00:00', 'TDP': 'TDP B', 'Phiên': 'phien_b'}))
    phien.commit()
    r = _mo(may_khach, xem, db.id, ' phien_a ')
    assert r.status_code == 200, r.text
    (id_s, f), = drive.sheet()
    assert r.json() == {'url': BCD.url(id_s)}
    assert f['name'] == 'Danh sách phân loại — Xã S' and drive.duong(id_s)[:-1] == [ML.ROOT_NAME, 'Xã S', ML.TABLE] and f['properties'][PLS.lock_key('phien_a')] == str(db.id)
    d = _doc(f['du_lieu'])
    assert d['NN - Có chủ']['12_35']['Tên chủ'] == ('Tên Máy', True) and d['NN - Có chủ']['12_34']['Tên chủ'] == (None, False)
    assert [p['emailAddress'] for p in f['quyen']] == [CHU, 'xem@gmail.com'] and drive.thu == []
    # bấm lại khi không đổi gì: không tải lại
    n = drive.so_tai_len
    assert _mo(may_khach, xem, db.id, 'phien_a').status_code == 200 and drive.so_tai_len == n
    # quy chủ trên bản đồ máy chủ (mới hơn) → bản mới thay nội dung CHÍNH Sheet đó
    phien.add(M.OwnerAssignmentEdit(dia_ban_id=db.id, ma_to_thua='12_35',
                          gia_tri={'Tên chủ': 'Tên Web', 'luc': {'Tên chủ': '2026-11-21 09:00:00'}, 'TDP': 'TDP A'}))
    phien.commit()
    assert _mo(may_khach, xem, db.id, 'phien_a').json() == {'url': BCD.url(id_s)} and drive.so_tai_len == n + 1
    assert _doc(drive.tep[id_s]['du_lieu'])['NN - Có chủ']['12_35']['Tên chủ'] == ('Tên Web', True)
    # chạy lại Bước 1 (file mới) sau khi máy chủ khởi động lại: Sheet cũ, quy chủ vẫn phủ
    _dua(phien, kho, db, tmp_path, 'phien_a', {'NN - Chưa có chủ': [('12_35', None, None)]})
    quen(app_thu)
    assert _mo(may_khach, xem, db.id, 'phien_a').json() == {'url': BCD.url(id_s)} and drive.so_tai_len == n + 2
    assert _doc(drive.tep[id_s]['du_lieu'])['NN - Chưa có chủ']['12_35']['Tên chủ'] == ('Tên Web', True)
    # Tải về bản phủ = nội dung Sheet; không phu_quy_chu → file gốc
    u = f'/api/v1/dia-ban/{db.id}/tep/tai?duong={PLS.path_of("phien_a")}'
    r = may_khach.get(u + '&phu_quy_chu=true', headers=xem)
    assert r.status_code == 200 and r.content == drive.tep[id_s]['du_lieu']
    goc = TDB.one_file(phien, db.id, PLS.path_of('phien_a'))[1]
    assert may_khach.get(u, headers=xem).content == kho.open_file(goc).read_bytes()


@pytest.mark.chi_python('Drive giả trong tiến trình (app.state.drive_store)')
def test_chia_se_danh_sach_phan_loai(may_khach, vao, db, kho, drive, phien, tmp_path):  # noqa: F811
    sua, xem = vao('sua@gmail.com', quyen={db.id: 'sua'}), vao('xem@gmail.com', quyen={db.id: 'xem'})
    _dua(phien, kho, db, tmp_path, 'phien_a', {'NN - Có chủ': [('1_1', None, None)]})
    u = f'/api/v1/dia-ban/{db.id}/buoc-1/google-sheet/chia-se?dot=phien_a'
    assert may_khach.get(u, headers=xem).status_code == 403
    r = may_khach.post(u, headers=sua, json={'email': 'Ngoai@Gmail.com'})
    assert r.status_code == 200 and 'ngoai@gmail.com' in r.json()['cau']
    (id_s, _), = drive.sheet()
    assert drive.thu == [(id_s, 'ngoai@gmail.com')]
    assert may_khach.post(u, headers=sua, json={'email': 'khong-hop-le'}).status_code == 422
    r = may_khach.get(u, headers=sua)
    assert r.json() == {'url': BCD.url(id_s), 'nguoi': [{'email': CHU, 'vai': 'owner'}, {'email': 'ngoai@gmail.com', 'vai': 'reader'}]}
    assert may_khach.delete(u + '&email=ngoai@gmail.com', headers=sua).status_code == 200
    assert may_khach.delete(u + '&email=ngoai@gmail.com', headers=sua).status_code == 404


def test_luong_nen_tao_va_cap_nhat_sheet(app_thu, db, kho, drive, phien, tmp_path):  # noqa: F811
    """Luồng nền: phiên Bước 1 mới nhất của từng TDP có file → tạo Sheet; không đổi → không tải lại; quy chủ đổi → tải bản mới; phiên
    trong bảng mà chưa có file thì bỏ qua."""
    _dua(phien, kho, db, tmp_path, 'phien_a', {'NN - Có chủ': [('1_1', None, None)]})
    phien.add(M.ParcelClassification(dia_ban_id=db.id, tdp='TDP A', phien='phien_a', ma_to_thua='1_1', gia_tri={}))
    phien.add(M.ParcelClassification(dia_ban_id=db.id, tdp='TDP C', phien='phien_c', ma_to_thua='2_2', gia_tri={}))
    phien.commit()
    kq = PLS.run_one_pass(app_thu)
    (id_s, _), = drive.sheet()
    assert kq == {(db.id, 'phien_a'): id_s, (db.id, 'phien_c'): None}
    n = drive.so_tai_len
    PLS.run_one_pass(app_thu)
    assert drive.so_tai_len == n
    phien.add(M.OwnerAssignmentEdit(dia_ban_id=db.id, ma_to_thua='1_1', gia_tri={'Ghi chú': 'Đã gặp chủ', 'luc': {'Ghi chú': '2026-11-21 10:00:00'}}))
    phien.commit()
    PLS.run_one_pass(app_thu)
    assert drive.so_tai_len == n + 1
    assert _doc(drive.tep[id_s]['du_lieu'])['NN - Có chủ']['1_1']['Ghi chú'] == ('Đã gặp chủ', True)
    # hồ sơ mới của thửa vào sổ theo dõi (Bước 5 / Rà soát ghi sổ) → lượt nền sau tô vàng cả dòng, ghi mã hồ sơ
    phien.add(M.ParcelTracking(dia_ban_id=db.id, tab='THEO DÕI', ma_to_thua='1_1', thu_tu=0, da_nop_gcn=True,
                            gia_tri={'Mã tờ-thửa': '1_1', 'Hồ sơ GCN/GT': 'AB 100001'}))
    phien.commit()
    PLS.run_one_pass(app_thu)
    assert drive.so_tai_len == n + 2
    dong = _doc(drive.tep[id_s]['du_lieu'])['NN - Có chủ']['1_1']
    assert dong['_vang'] and dong['Tên hồ sơ'][0] == 'AB 100001' and dong['Ghi chú'] == ('Đã gặp chủ', True)
    # chưa nối Drive → không làm gì
    app_thu.state.drive_store = None
    assert PLS.run_one_pass(app_thu) == {}


@pytest.mark.chi_python('Drive giả trong tiến trình (app.state.drive_store)')
def test_loi_chua_co_phan_loai_chua_noi_drive_va_quyen(may_khach, vao, db, kho, phien, tmp_path, app_thu):  # noqa: F811
    xem = vao('xem@gmail.com', quyen={db.id: 'xem'})
    _dua(phien, kho, db, tmp_path, 'phien_a', {'NN - Có chủ': []})
    r = _mo(may_khach, xem, db.id, 'phien_a')
    assert r.status_code == 503 and r.json()['ma'] == 'chua_co_drive'
    gia = GiaDrive()
    app_thu.state.drive_store = lambda: gia
    quen(app_thu)
    r = _mo(may_khach, xem, db.id, 'phien_khac')
    assert r.status_code == 404 and r.json()['ma'] == 'chua_co_phan_loai' and 'chưa có danh sách phân loại' in r.json()['loi']
    assert _mo(may_khach, vao('nguoi_ngoai@gmail.com'), db.id, 'phien_a').status_code == 403
    gia.hong = True
    r = _mo(may_khach, xem, db.id, 'phien_a')
    assert r.status_code == 502 and 'Google Drive' in r.json()['loi']
    quen(app_thu)
