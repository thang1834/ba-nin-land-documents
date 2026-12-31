"""Phần còn lại của máy chủ 8510 trên máy chủ trung tâm (trung_tam/tiep_nhan.py, routers/tiep_nhan.py, routers/tripod.py): sửa trang
(GCN ↔ GT, dời, đổi nhóm), Chỉnh 4 góc, thay / thêm trang bằng file khi hồ sơ đã Hoàn tất, máy chủ đọc mã bìa (RapidOCR giả) + khoanh
vùng đọc mã, thu hồi hồ sơ đã chuyển (việc còn chờ / đã OCR / đang OCR), dọn ảnh cũ, chế độ tripod. Ảnh, mã đều là dữ liệu giả."""

import json
import threading
import time
from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from tests.may_chu_trung_tam.test_tiep_nhan import _du, _jpeg, _tao, _trang, dia_ban, kho, nv  # noqa: F401 (fixture)
from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN

from .conftest import HTTP


@pytest.fixture
def goi_y(gia_lap, app_thu):
    """RapidOCR giả: read_code trả mã đặt sẵn, đếm số lần gọi; bật máy chủ đọc mã bìa (conftest tắt sẵn)."""
    if not HTTP:
        app_thu.state.read_cover_code = True
    gia_lap.dat('read_code', ma='AB 12345678', can_kiem=False, ung_vien=['AB 12345678'], ly_do='')
    return gia_lap.cac_lan('read_code'), gia_lap


def _hs(kh, h, id_):
    return kh.get(f'/api/v1/tiep-nhan/{id_}', headers=h).json()


def _sua(kh, h, id_, trang_id, viec, **kw):
    return kh.post(f'/api/v1/tiep-nhan/{id_}/trang/{trang_id}/sua', headers=h, json={'viec': viec, **kw})


# ------------------------------------------------------------------------------------------------------------ sửa trang
def test_doi_loai_doi_cho_doi_nhom(may_khach, nv, dia_ban, goi_y):
    hs = _tao(may_khach, nv, dia_ban.id)
    g = [_trang(may_khach, nv, hs['id'], 'GCN', op=f'op-g-{i:04d}', anh=_jpeg((200, 200, 190 + i))).json()['trang'] for i in range(3)]
    _trang(may_khach, nv, hs['id'], 'GT', op='op-t-0000')
    r = _sua(may_khach, nv, hs['id'], g[1]['id'], 'doi_loai')
    assert r.status_code == 200, r.text
    tr = {t['id']: (t['loai'], t['stt']) for t in r.json()['trang']}
    assert tr[g[1]['id']] == ('GT', 2) and tr[g[2]['id']] == ('GCN', 2) and tr[g[0]['id']] == ('GCN', 1)
    # dời GCN 2 (g[2]) lên đầu → bìa đổi → bia_rev tăng
    bia = r.json()['bia_rev']
    r = _sua(may_khach, nv, hs['id'], g[2]['id'], 'len', rev=r.json()['rev'])
    tr = {t['id']: (t['loai'], t['stt']) for t in r.json()['trang']}
    assert tr[g[2]['id']] == ('GCN', 1) and tr[g[0]['id']] == ('GCN', 2) and r.json()['bia_rev'] == bia + 1
    assert _sua(may_khach, nv, hs['id'], g[2]['id'], 'len').json()['ma'] == 'het_cho'
    assert _sua(may_khach, nv, hs['id'], g[2]['id'], 'len', rev=1).status_code == 409           # rev cũ
    # đổi cả nhóm
    r = may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/doi-nhom', headers=nv, json={})
    assert r.json()['so_trang'] == {'GCN': 2, 'GT': 2}
    loai = {t['id']: t['loai'] for t in r.json()['trang']}
    assert loai[g[1]['id']] == 'GCN' and loai[g[2]['id']] == 'GT'


def test_da_hoan_tat_phai_con_gcn_va_them_trang_tu_may_tinh(may_khach, nv, dia_ban, goi_y):
    hs = _tao(may_khach, nv, dia_ban.id)
    t = _trang(may_khach, nv, hs['id'], 'GCN', op='op-g-0001').json()['trang']
    may_khach.put(f'/api/v1/tiep-nhan/{hs["id"]}/ma', headers=nv, json={'ma': 'AB 11111111'})
    assert may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/hoan-tat', headers=nv, json={}).json()['trang_thai'] == 'cho_chuyen'
    r = _sua(may_khach, nv, hs['id'], t['id'], 'doi_loai')
    assert r.status_code == 422 and r.json()['ma'] == 'can_gcn'
    # trang Tiếp nhận (may_tinh) thay bìa bằng file: hồ sơ giữ Chờ chuyển
    r = may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/trang', headers=nv, data={'loai': 'GCN', 'thay': str(t['id']), 'may_tinh': 'true'},
                       files={'anh': ('b.jpg', _jpeg((150, 160, 170)), 'image/jpeg')})
    assert r.status_code == 200, r.text
    assert r.json()['ho_so']['trang_thai'] == 'cho_chuyen' and r.json()['ho_so']['so_trang'] == {'GCN': 1, 'GT': 0}
    assert r.json()['trang']['stt'] == 1 and r.json()['trang']['id'] != t['id']
    assert len(goi_y[0]) == 1                          # chỉ lần bìa đầu; mã do người đặt rồi thì không đọc lại bìa


def test_nan_4_goc(may_khach, nv, dia_ban, goi_y):
    hs = _tao(may_khach, nv, dia_ban.id)
    t = _trang(may_khach, nv, hs['id'], 'GCN', op='op-g-0001', anh=_jpeg(co=(1600, 1200))).json()['trang']
    duong = f'/api/v1/tiep-nhan/{hs["id"]}/trang/{t["id"]}'
    assert len(goi_y[0]) == 1                          # bìa mới, chưa có mã → máy chủ đọc mã
    may_khach.post(f'{duong}/xoay', headers=nv, json={'do': 90})
    goc = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.6], [0.1, 0.6]]           # chấm trên ảnh đã xoay (dọc)
    r = may_khach.post(f'{duong}/nan', headers=nv, json={'goc': goc})
    assert r.status_code == 200, r.text
    tr = r.json()['trang'][0]
    assert tr['goc'] and tr['goc'] != goc and tr['goc_hien'] == goc     # lưu theo khung ảnh gốc (nan.change_frame), trả lại cả khung đang hiện
    assert r.json()['bia_rev'] == 2 and len(goi_y[0]) == 2          # bìa đổi hình → đọc lại
    from PIL import Image
    import io
    nan = Image.open(io.BytesIO(may_khach.get(f'{duong}/anh', headers=nv).content)).size
    chi_xoay = Image.open(io.BytesIO(may_khach.get(f'{duong}/anh?nan=false', headers=nv).content)).size
    assert chi_xoay == (1200, 1600) and nan[0] < 1200 and nan[1] < 1600
    sai = may_khach.post(f'{duong}/nan', headers=nv, json={'goc': [[0.1, 0.1], [0.1, 0.6], [0.9, 0.6], [0.9, 0.1]]})
    assert sai.status_code == 422 and sai.json()['truong'] == 'goc'
    r = may_khach.post(f'{duong}/nan', headers=nv, json={'goc': None})
    assert r.json()['trang'][0]['goc'] is None


def _trang_hs(kh, h, hs_id, trang_id):
    return next(t for t in _hs(kh, h, hs_id)['trang'] if t['id'] == trang_id)


def test_trang_gt_xoay_dung_chieu_va_lam_ro(may_khach, nv, dia_ban, goi_y, kho, phien):
    """Trang GT đã cắt thành tấm thẻ (app) mà lộn ngược → máy chủ đặt xoay 180 (ảnh gốc giữ) và làm rõ sẵn như CCCD của đơn — chạy
    nền SAU khi trả lời (trang trả về chưa xoay); ảnh trang hiện ra là bản làm rõ đã xoay, khung chấm góc (nan=false) vẫn ảnh gốc;
    trang không ra hình thẻ giữ nguyên."""
    cv2 = pytest.importorskip('cv2')
    from PIL import Image
    import io
    from tests.test_cccd_don import _the_ve
    the = _the_ve('sau')
    hs = _tao(may_khach, nv, dia_ban.id)
    lon = cv2.imencode('.jpg', cv2.rotate(the, cv2.ROTATE_180), [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()
    tra = _trang(may_khach, nv, hs['id'], 'GT', op='op-t-0001', anh=lon).json()
    assert tra['trang']['xoay'] == 0                                            # trả lời không chờ việc dò thẻ
    t = _trang_hs(may_khach, nv, hs['id'], tra['trang']['id'])
    assert t['xoay'] == 180 and t['goc'] is None
    assert _hs(may_khach, nv, hs['id'])['rev'] > tra['rev']                      # việc nền ghi xoay → tăng rev, báo trang đang mở
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'tu_do_gt').order_by(M.AuditLog.id.desc())).scalars().first()
    assert nk.sau == {'trang': t['id'], 'xoay_tu_do': 180} and nk.nguoi_dung_id is None
    assert len(list((kho.root / TN.FOLDER_SHARPEN).rglob('*.jpg'))) == 1
    duong = f'/api/v1/tiep-nhan/{hs["id"]}/trang/{t["id"]}'
    hien = may_khach.get(f'{duong}/anh', headers=nv).content
    goc = may_khach.get(f'{duong}/anh?nan=false', headers=nv).content
    assert Image.open(io.BytesIO(hien)).size == Image.open(io.BytesIO(goc)).size == (1012, 638) and hien != goc
    t2 = _trang(may_khach, nv, hs['id'], 'GT', op='op-t-0002').json()['trang']          # ảnh 1600 × 1200 một màu: không phải thẻ
    t2 = _trang_hs(may_khach, nv, hs['id'], t2['id'])
    assert t2['xoay'] == 0 and t2['goc'] is None and len(list((kho.root / TN.FOLDER_SHARPEN).rglob('*.jpg'))) == 1


def test_trang_gt_nguyen_khung_tu_do_the_chay_nen(may_khach, nv, dia_ban, goi_y, kho):
    """Trang GT chụp nguyên khung (trình duyệt gửi ảnh chưa cắt): trả lời ngay, việc nền tự dò tấm thẻ → đặt góc như Chỉnh 4 góc và làm
    rõ sẵn bản đã nắn; người dùng đã chỉnh góc trong lúc dò thì việc nền bỏ kết quả."""
    pytest.importorskip('cv2')
    from tests.test_cccd_don import _chup, _the_ve
    jpg, _ = _chup(_the_ve('sau'), nghieng=(10, -8, 7))
    hs = _tao(may_khach, nv, dia_ban.id)
    tra = _trang(may_khach, nv, hs['id'], 'GT', op='op-n-0001', anh=jpg).json()['trang']
    assert tra['goc'] is None
    t = _trang_hs(may_khach, nv, hs['id'], tra['id'])
    assert t['goc'] and len(list((kho.root / TN.FOLDER_SHARPEN).rglob('*.jpg'))) == 1
    from PIL import Image
    import io
    hien = may_khach.get(f'/api/v1/tiep-nhan/{hs["id"]}/trang/{t["id"]}/anh', headers=nv).content
    assert TN._is_card(*Image.open(io.BytesIO(hien)).size)                      # trang hiện ra là tấm thẻ đã nắn + làm rõ


@pytest.mark.parametrize('doc', [False, True])
def test_trang_gt_pdf_camscanner_giu_ca_the(may_khach, nv, dia_ban, kho, doc):
    """Trang GT từ PDF CamScanner (21/11/2026, S 086461): thẻ kéo giãn kín trang + dải trắng dưới — góc tự dò là cả tấm thẻ (không
    khung trong lòng thẻ), trang hiện ra đúng tỉ lệ thẻ, nằm ngang (trang dọc thì máy chủ đặt xoay 90 / 270)."""
    pytest.importorskip('cv2')
    from PIL import Image
    import io
    from tests.test_may_chu_cat_giay import _trang_camscanner
    jpg, _, _ = _trang_camscanner('sau', doc=doc, rong=2500, cao=1767, le=24, dai=200)
    hs = _tao(may_khach, nv, dia_ban.id)
    tra = _trang(may_khach, nv, hs['id'], 'GT', op='op-cs-0001', anh=jpg).json()['trang']
    t = _trang_hs(may_khach, nv, hs['id'], tra['id'])
    truc = 1 if doc else 0                                                         # cạnh dài của thẻ trên trang
    assert t['goc'] and min(g[truc] for g in t['goc']) < 0.02 and max(g[truc] for g in t['goc']) > 0.98
    assert (t['xoay'] in (90, 270)) if doc else t['xoay'] == 0
    hien = Image.open(io.BytesIO(may_khach.get(f'/api/v1/tiep-nhan/{hs["id"]}/trang/{t["id"]}/anh', headers=nv).content))
    assert TN._is_card(*hien.size) and hien.size[0] > hien.size[1]


@pytest.mark.chi_python('giữ lại việc nền (monkeypatch xu_ly_gt_nen) rồi tự chạy sau')
def test_trang_gt_nen_bo_ket_qua_khi_da_chinh(may_khach, nv, dia_ban, kho, app_thu, monkeypatch):
    """Trang đã được chỉnh góc / xoay (hay bị xóa) trước khi việc nền ghi → không ghi đè."""
    pytest.importorskip('cv2')
    from tests.test_cccd_don import _chup, _the_ve
    jpg, _ = _chup(_the_ve('sau'), nghieng=(10, -8, 7))
    hen = []
    monkeypatch.setattr(TN, 'process_gt_background', lambda *a: hen.append(a))           # giữ việc nền lại, tự chạy sau
    hs = _tao(may_khach, nv, dia_ban.id)
    t = _trang(may_khach, nv, hs['id'], 'GT', op='op-b-0001', anh=jpg).json()['trang']
    monkeypatch.undo()
    assert len(hen) == 1 and hen[0][2:] == (hs['id'], t['id'])
    goc = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
    assert may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/trang/{t["id"]}/nan', headers=nv, json={'goc': goc}).status_code == 200
    rev = _hs(may_khach, nv, hs['id'])['rev']
    TN.process_gt_background(*hen[0])
    sau = _hs(may_khach, nv, hs['id'])
    assert sau['rev'] == rev and sau['trang'][0]['goc'] == goc
    may_khach.delete(f'/api/v1/tiep-nhan/{hs["id"]}/trang/{t["id"]}', headers=nv)
    TN.process_gt_background(*hen[0])                                                     # trang đã xóa: không lỗi, không ghi
    assert _hs(may_khach, nv, hs['id'])['rev'] == rev + 1


def test_may_chu_tu_do_goc_khi_nhan_trang(may_khach, nv, dia_ban, goi_y, phien):
    """Ảnh tờ giấy chụp nghiêng trên nền tối → máy chủ tự đặt góc như Chỉnh 4 góc (ảnh gốc giữ, xem nắn, Lấy lại ảnh gốc bỏ); ảnh
    đã cắt sẵn (cả khung một màu) → không đặt góc."""
    pytest.importorskip('cv2')
    from tests.test_may_chu_cat_giay import NGHIENG, _anh
    hs = _tao(may_khach, nv, dia_ban.id)
    t = _trang(may_khach, nv, hs['id'], 'GCN', op='op-g-0001', anh=_anh([NGHIENG])).json()['trang']
    assert t['goc'] and t['goc_hien'] == t['goc']
    assert all(abs(g[0] - x / 1874) < 0.03 and abs(g[1] - y / 2499) < 0.03 for g, (x, y) in zip(t['goc'], NGHIENG))
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'them_trang').order_by(M.AuditLog.id.desc())).scalars().first()
    assert nk.sau['goc_tu_do'] == t['goc']
    duong = f'/api/v1/tiep-nhan/{hs["id"]}/trang/{t["id"]}'
    from PIL import Image
    import io
    assert Image.open(io.BytesIO(may_khach.get(f'{duong}/anh?nan=false', headers=nv).content)).size == (1875, 2500)
    nan = Image.open(io.BytesIO(may_khach.get(f'{duong}/anh', headers=nv).content)).size
    assert nan[0] < 1875 and nan[1] < 2500
    assert may_khach.post(f'{duong}/nan', headers=nv, json={'goc': None}).json()['trang'][0]['goc'] is None
    assert _trang(may_khach, nv, hs['id'], 'GT', op='op-t-0001').json()['trang']['goc'] is None


# ------------------------------------------------------------------------------------------------------------ đọc mã bìa
def test_may_chu_doc_ma_bia(may_khach, nv, dia_ban, goi_y, app_thu, kho):
    goi, gia = goi_y
    hs = _tao(may_khach, nv, dia_ban.id)
    _trang(may_khach, nv, hs['id'], 'GT', op='op-t-0001')
    assert goi == []                                   # trang GT không phải bìa
    _trang(may_khach, nv, hs['id'], 'GCN', op='op-g-0001')
    x = _hs(may_khach, nv, hs['id'])
    assert len(goi) == 1 and x['ma'] == 'AB 12345678' and x['ma_nguon'] == 'rapidocr' and not x['can_kiem'] and x['ma_goi_y'] == 'AB 12345678'
    _trang(may_khach, nv, hs['id'], 'GCN', op='op-g-0002')
    assert len(goi) == 1                               # trang GCN 2: bìa không đổi
    # đọc không chắc → cần kiểm; kết quả của bìa cũ (bia_rev lệch) bị bỏ
    gia.dat('read_code', ma='CD 22222222', can_kiem=True, ly_do='mot_phieu', ung_vien=['CD 22222222', 'CD 22222223'])
    t1 = x['trang'][0]
    may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/trang', headers=nv, data={'loai': 'GCN', 'thay': str(t1['id']), 'op': 'op-g-0003'},
                   files={'anh': ('b.jpg', _jpeg((90, 90, 90)), 'image/jpeg')})
    x = _hs(may_khach, nv, hs['id'])
    assert x['ma'] == 'CD 22222222' and x['can_kiem'] and x['ly_do_kiem'] == 'mot_phieu' and x['ma_ung_vien'][1] == 'CD 22222223'
    TN.read_cover_background(app_thu.state.session_factory, kho, hs['id'], x['bia_rev'] - 1)
    assert len(goi) == 2
    # người gõ mã → bìa đổi sau đó không đè mã
    may_khach.put(f'/api/v1/tiep-nhan/{hs["id"]}/ma', headers=nv, json={'ma': 'EF 33333333', 'boi': 'tay'})
    may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/doi-nhom', headers=nv, json={})
    x = _hs(may_khach, nv, hs['id'])
    assert x['ma'] == 'EF 33333333' and len(goi) == 2


def _viec_bia(phien, hs_id):
    phien.expire_all()
    return phien.execute(select(M.Job).where(M.Job.loai == TN.JOB_KIND_COVER, M.Job.khoa_trung == TN.read_cover_lock(hs_id))).scalars().all()


@pytest.mark.chi_python('tự điều khiển máy làm việc của máy chủ (trung_tam/lam_viec.py) trong tiến trình test')
def test_doc_ma_bia_la_viec_trong_hang_khoi_dong_lai_van_doc(may_khach, nv, dia_ban, goi_y, app_thu, kho, phien, khoi_dong_lai):
    """KT-5: đổi bìa chỉ xếp việc doc_bia (tiến trình API không đọc); API khởi động lại, máy làm việc chết giữa lúc đọc → việc hết hạn
    thuê về hàng, lượt sau vẫn đọc ra mã; việc xong thì xóa khỏi bảng. Hồ sơ đã có việc mở thì không xếp trùng."""
    from trung_tam import lam_viec
    from trung_tam import viec as V
    goi, _ = goi_y
    app_thu.state.auto_cover_read = False
    nm = app_thu.state.session_factory
    hs = _tao(may_khach, nv, dia_ban.id)
    t = _trang(may_khach, nv, hs['id'], 'GCN', op='op-g-0001').json()['trang']
    vs = _viec_bia(phien, hs['id'])
    assert len(goi) == 0 and [(v.trang_thai, v.tham_so, v.nguoi_tao_id) for v in vs] == [('cho', {'ho_so_id': hs['id']}, None)]
    assert _hs(may_khach, nv, hs['id'])['ma'] is None
    # thay bìa khi việc còn chờ: không xếp trùng (việc đó đọc bìa mới nhất lúc được nhận)
    may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/trang', headers=nv, data={'loai': 'GCN', 'thay': str(t['id']), 'op': 'op-g-0002'},
                   files={'anh': ('b.jpg', _jpeg((90, 90, 90)), 'image/jpeg')})
    assert len(_viec_bia(phien, hs['id'])) == 1
    # máy làm việc nhận việc rồi chết giữa lúc đọc; API khởi động lại
    with nm.begin() as p:
        assert V.receive(p, None, lam_viec.SHORT_LANE).loai == TN.JOB_KIND_COVER
    khoi_dong_lai()
    with nm.begin() as p:
        p.execute(update(M.Job).where(M.Job.loai == TN.JOB_KIND_COVER).values(han_thue=func.now() - timedelta(seconds=1)))
    assert lam_viec.run_one_job(nm, kho, all_kind=lam_viec.SHORT_LANE) == 'xong'
    x = _hs(may_khach, nv, hs['id'])
    assert len(goi) == 1 and x['ma'] == 'AB 12345678' and x['ma_nguon'] == 'rapidocr' and _viec_bia(phien, hs['id']) == []
    assert lam_viec.run_one_job(nm, kho, all_kind=lam_viec.SHORT_LANE) is None


@pytest.mark.chi_python('tự điều khiển máy làm việc của máy chủ (trung_tam/lam_viec.py) trong tiến trình test')
def test_bia_doi_trong_luc_doc_thi_xep_them_luot(may_khach, nv, dia_ban, goi_y, app_thu, kho, phien, monkeypatch):
    """Bìa đổi trong lúc máy làm việc đang đọc: tuyến đổi bìa không xếp trùng (việc đang làm), kết quả bìa cũ bị bỏ, xong việc thì máy làm
    việc tự xếp thêm một lượt — lượt đó đọc bìa mới."""
    from trung_tam import lam_viec
    goi, gia = goi_y
    app_thu.state.auto_cover_read = False
    nm = app_thu.state.session_factory
    hs = _tao(may_khach, nv, dia_ban.id)
    t = _trang(may_khach, nv, hs['id'], 'GCN', op='op-g-0001').json()['trang']
    gy = TN.mod('goi_y_ma')
    doc_cu = gy.read_code

    def doc_va_doi_bia(anh, *a, **k):
        if len(goi) == 0:                              # lần đọc đầu: người dùng thay bìa đúng lúc này
            r = may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/trang', headers=nv, files={'anh': ('b.jpg', _jpeg((90, 90, 90)), 'image/jpeg')},
                               data={'loai': 'GCN', 'thay': str(t['id']), 'op': 'op-g-0002'})
            assert r.status_code == 200, r.text
            assert [v.trang_thai for v in _viec_bia(phien, hs['id'])] == ['dang_lam']
        return doc_cu(anh, *a, **k)
    monkeypatch.setattr(gy, 'read_code', doc_va_doi_bia)
    assert lam_viec.run_one_job(nm, kho, all_kind=lam_viec.SHORT_LANE) == 'xong'
    assert len(goi) == 1 and _hs(may_khach, nv, hs['id'])['ma'] is None        # kết quả của bìa cũ bị bỏ
    assert [v.trang_thai for v in _viec_bia(phien, hs['id'])] == ['cho']
    gia.dat('read_code', ma='CD 22222222', can_kiem=False, ung_vien=['CD 22222222'], ly_do='')
    assert lam_viec.run_one_job(nm, kho, all_kind=lam_viec.SHORT_LANE) == 'xong'
    assert len(goi) == 2 and _hs(may_khach, nv, hs['id'])['ma'] == 'CD 22222222' and _viec_bia(phien, hs['id']) == []


def test_khoanh_vung_doc_ma(may_khach, nv, dia_ban, goi_y, gia_lap):
    gia_lap.dat('read_code_region', ma='GH 44444444', ung_vien=['GH 44444444'])
    vung = gia_lap.cac_lan('read_code_region', json.loads)
    hs = _tao(may_khach, nv, dia_ban.id)
    t = _trang(may_khach, nv, hs['id'], 'GCN', op='op-g-0001').json()['trang']
    duong = f'/api/v1/tiep-nhan/{hs["id"]}/trang/{t["id"]}/doc-vung'
    r = may_khach.post(duong, headers=nv, json={'vung': [0.5, 0.7, 0.9, 0.8]})
    assert r.json() == {'ma': 'GH 44444444', 'ung_vien': ['GH 44444444']} and vung == [[0.5, 0.7, 0.9, 0.8]]
    assert may_khach.post(duong, headers=nv, json={'vung': [0.5, 0.7, 0.502, 0.701]}).status_code == 422
    assert _hs(may_khach, nv, hs['id'])['ma'] == 'AB 12345678'         # chỉ đọc, không ghi


# ------------------------------------------------------------------------------------------------------------ thu hồi
def _chuyen(kh, h, db_id, ngay):
    r = kh.post(f'/api/v1/dia-ban/{db_id}/tiep-nhan/chuyen', headers=h, json={'ngay': ngay})
    assert r.status_code == 200, r.text
    return r.json()


def _dang_chup_du(kh, h, db_id, ma):
    """Hồ sơ điện thoại gửi đủ (2 GCN, 2 GT, mã) mà KHÔNG bấm Hoàn tất."""
    hs = _tao(kh, h, db_id)
    for i, loai in enumerate(('GCN', 'GCN', 'GT', 'GT')):
        assert _trang(kh, h, hs['id'], loai, op=f'op-dc-{hs["id"]}-{i}', anh=_jpeg((200, 200 - i, 200))).status_code == 200
    kh.put(f'/api/v1/tiep-nhan/{hs["id"]}/ma', headers=h, json={'ma': ma})
    return hs


def _lui_gio(phien, id_, giay=TN.QUIET_SECONDS + 5):
    """Như thể trang cuối nhận từ `giay` giây trước."""
    phien.execute(update(M.IntakePage).where(M.IntakePage.ho_so_id == id_).values(tao_luc=M.IntakePage.tao_luc - timedelta(seconds=giay)))
    phien.execute(update(M.IntakeDossier).where(M.IntakeDossier.id == id_).values(tao_luc=M.IntakeDossier.tao_luc - timedelta(seconds=giay)))
    phien.commit()


def test_chuyen_ho_so_dang_chup_khong_can_hoan_tat(may_khach, nv, dia_ban, phien, goi_y):
    """Bỏ bước Hoàn tất (20/11/2026): hồ sơ đang chụp qua kiểm lô được chuyển; hồ sơ vừa nhận trang trong YEN_GIAY chờ lượt sau."""
    cu, moi = _dang_chup_du(may_khach, nv, dia_ban.id, 'AB 30000001'), _dang_chup_du(may_khach, nv, dia_ban.id, 'AB 30000002')
    _lui_gio(phien, cu['id'])
    ds = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan?ngay=hom-nay', headers=nv).json()
    theo = {h['id']: h for h in ds['ho_so']}
    assert theo[cu['id']]['trang_thai'] == 'dang_chup' and not theo[cu['id']]['dang_nhan']
    assert theo[cu['id']]['muc'] in ('', 'canh_bao')     # ảnh thử một màu: chỉ lời nhắc chất lượng
    assert theo[moi['id']]['dang_nhan'] and ds['chuyen_ngay'] == 1 and ds['tong']['dang_chup'] == 1
    kq = _chuyen(may_khach, nv, dia_ban.id, ds['ngay'])
    assert [(r['id'], r['ket_qua']) for r in kq['ket_qua']] == [(cu['id'], 'da_chuyen')]
    h = phien.get(M.IntakeDossier, cu['id'])
    phien.refresh(h)
    assert h.hoan_tat_luc is not None
    assert _hs(may_khach, nv, moi['id'])['trang_thai'] == 'dang_chup'
    # lệnh Hoàn tất của app cũ trên hồ sơ máy chủ đã tự chuyển: không lỗi, không đổi gì
    r = may_khach.post(f'/api/v1/tiep-nhan/{cu["id"]}/hoan-tat', headers=nv, json={})
    assert r.status_code == 200 and r.json()['trang_thai'] == 'da_chuyen'


def test_dien_thoai_gui_them_vao_ho_so_da_chuyen_tu_thu_hoi(may_khach, nv, dia_ban, phien, goi_y):
    hs = _dang_chup_du(may_khach, nv, dia_ban.id, 'AB 40000001')
    _lui_gio(phien, hs['id'])
    kq = _chuyen(may_khach, nv, dia_ban.id, TN.today().isoformat())
    vid = kq['viec'][0]['id']
    assert _trang(may_khach, nv, hs['id'], 'GT', op='op-them-000001').status_code == 200
    x = _hs(may_khach, nv, hs['id'])
    assert x['trang_thai'] == 'dang_chup' and x['dang_nhan'] and x['so_trang']['GT'] == 3 and x['chuyen']['thu_hoi']['bo_khoi_viec']
    v = phien.get(M.Job, vid)
    phien.refresh(v)
    assert v.trang_thai == 'huy'                         # hồ sơ duy nhất của việc OCR đã bỏ ra
    # điện thoại xóa trang của hồ sơ đã chuyển: cũng tự thu hồi
    _lui_gio(phien, hs['id'])
    _chuyen(may_khach, nv, dia_ban.id, TN.today().isoformat())
    gt = [t['id'] for t in _hs(may_khach, nv, hs['id'])['trang'] if t['loai'] == 'GT'][-1]
    assert may_khach.delete(f'/api/v1/tiep-nhan/{hs["id"]}/trang/{gt}', headers=nv).status_code == 200
    assert _hs(may_khach, nv, hs['id'])['trang_thai'] == 'dang_chup'
    # hồ sơ đã hủy: điện thoại không gửi thêm được
    may_khach.delete(f'/api/v1/tiep-nhan/{hs["id"]}', headers=nv)
    assert _trang(may_khach, nv, hs['id'], 'GT', op='op-them-000002').json()['ma'] == 'khong_dang_chup'


def test_thu_hoi_chi_nguoi_gui_hoac_quan_tri_vien(may_khach, vao, nv, dia_ban, phien, goi_y):
    """24/11/2026 cùng địa bàn sửa hồ sơ của nhau nhưng không xóa / thu hồi: người khác bấm Thu hồi, hay điện thoại của người khác thêm /
    xóa trang hồ sơ đã chuyển (tự thu hồi) → 403, hồ sơ giữ Đã chuyển; người gửi thu hồi được."""
    b = vao('b@gmail.com', quyen={dia_ban.id: 'sua'}, thiet_bi={'ten': 'Điện thoại B', 'loai': 'android'})
    hs = _dang_chup_du(may_khach, nv, dia_ban.id, 'AB 40000009')
    _lui_gio(phien, hs['id'])
    _chuyen(may_khach, b, dia_ban.id, TN.today().isoformat())             # b chuyển hồ sơ của nv được
    r = may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/thu-hoi', headers=b, json={})
    assert r.status_code == 403 and r.json()['ma'] == 'khong_du_quyen'
    r = _trang(may_khach, b, hs['id'], 'GT', op='op-b-thu-000001')
    assert r.status_code == 403 and r.json()['ma'] == 'khong_du_quyen'
    assert _hs(may_khach, b, hs['id'])['trang_thai'] == 'da_chuyen'
    r = may_khach.post(f'/api/v1/tiep-nhan/{hs["id"]}/thu-hoi', headers=nv, json={})
    assert r.status_code == 200 and r.json()['trang_thai'] == 'cho_chuyen', r.text


def test_thu_hoi_khi_viec_ocr_con_cho(may_khach, nv, dia_ban, phien, goi_y):
    a, b = _tao(may_khach, nv, dia_ban.id), _tao(may_khach, nv, dia_ban.id)
    _du(may_khach, nv, a['id'], ma='AB 10000001')
    x = _du(may_khach, nv, b['id'], ma='AB 10000002')
    assert may_khach.post(f'/api/v1/tiep-nhan/{a["id"]}/thu-hoi', headers=nv, json={}).json()['ma'] == 'chua_chuyen'
    kq = _chuyen(may_khach, nv, dia_ban.id, x['ngay'])
    vid = kq['viec'][0]['id']
    r = may_khach.post(f'/api/v1/tiep-nhan/{a["id"]}/thu-hoi', headers=nv, json={})
    assert r.status_code == 200, r.text
    assert r.json()['trang_thai'] == 'cho_chuyen' and r.json()['chuyen']['thu_hoi']['bo_khoi_viec']
    v = phien.get(M.Job, vid)
    phien.refresh(v)
    assert [h['id'] for h in v.tham_so['ho_so']] == [b['id']] and v.trang_thai == 'cho'
    may_khach.post(f'/api/v1/tiep-nhan/{b["id"]}/thu-hoi', headers=nv, json={})
    phien.refresh(v)
    assert v.trang_thai == 'huy'
    # chuyển lại được, không báo trùng
    kq = _chuyen(may_khach, nv, dia_ban.id, x['ngay'])
    assert {r['ket_qua'] for r in kq['ket_qua']} == {'da_chuyen'}


def test_thu_hoi_ho_so_da_ocr_go_ket_qua(may_khach, nv, dia_ban, phien, goi_y):
    from trung_tam import may_tho
    config = TN.error()[0]
    a = _tao(may_khach, nv, dia_ban.id)
    x = _du(may_khach, nv, a['id'], ma='AB 10000001')
    vid = _chuyen(may_khach, nv, dia_ban.id, x['ngay'])['viec'][0]['id']
    v = phien.get(M.Job, vid)
    assert may_tho.normalize_ocr_job(phien, v)              # máy thợ nhận: PDF vào hồ sơ quét của thôn
    v.trang_thai = 'dang_lam'
    phien.commit()
    r = may_khach.post(f'/api/v1/tiep-nhan/{a["id"]}/thu-hoi', headers=nv, json={})
    assert r.status_code == 409 and r.json()['ma'] == 'dang_ocr'
    v.trang_thai = 'xong'
    po = M.OcrSession(dia_ban_id=dia_ban.id, ma=config.ocr_session_of('Thôn Một'), manifest={
        'don_vi': 'Thôn Một', 'files': [{'duong_dan': 'AB 10000001/AB 10000001 - GCN.pdf', 'ten_file': 'AB 10000001 - GCN.pdf',
                                         'ma_ho_so': 'AB 10000001'},
                                        {'duong_dan': 'XY 9/XY 9 - GCN.pdf', 'ten_file': 'XY 9 - GCN.pdf', 'ma_ho_so': 'XY 9'}]})
    phien.add(po)
    phien.flush()
    phien.add_all([M.Dossier(phien_ocr_id=po.id, ma='AB 10000001', ket_qua={'ma': 'AB 10000001'}),
                   M.Dossier(phien_ocr_id=po.id, ma='XY 9', ket_qua={}),
                   M.ReviewRow(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong='AB 10000001#1', ma_ho_so='AB 10000001'),
                   M.ReviewRow(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong='AB 10000001#2', ma_ho_so='AB 10000001',
                                trang_thai='Đã kiểm', ghi_chu='người kiểm ghi'),
                   M.ReviewRow(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong='XY 9#1', ma_ho_so='XY 9')])
    phien.commit()
    from trung_tam import ho_so_quet as HQ
    assert any(d.startswith('AB 10000001/') for d in HQ.read(phien, dia_ban.id, 'gcn', 'Thôn Một'))
    r = may_khach.post(f'/api/v1/tiep-nhan/{a["id"]}/thu-hoi', headers=nv, json={})
    assert r.status_code == 200, r.text
    th = r.json()['chuyen']['thu_hoi']
    assert r.json()['trang_thai'] == 'cho_chuyen' and th['phien'] == [{'phien': po.ma, 'so_dong': 2}] and th['ho_so_quet']['bo'] == 2
    phien.expire_all()
    dong = {d.ma_dong: d for d in phien.execute(select(M.ReviewRow).where(M.ReviewRow.phien_ocr_id == po.id)).scalars()}
    assert dong['AB 10000001#1'].trang_thai == 'Loại bỏ' and dong['AB 10000001#1'].ghi_chu.startswith('Thu hồi ở trang Tiếp nhận')
    assert dong['AB 10000001#2'].trang_thai == 'Loại bỏ' and dong['AB 10000001#2'].ghi_chu == 'người kiểm ghi'
    assert dong['XY 9#1'].trang_thai == 'Chưa kiểm'
    ls = phien.execute(select(M.History).where(M.History.phien_ocr_id == po.id, M.History.viec == 'sua')).scalars().all()
    assert sorted(x.ma for x in ls) == ['AB 10000001#1', 'AB 10000001#2'] and {x.nguon for x in ls} == {'thu_hoi'}
    assert [h.ma for h in phien.execute(select(M.Dossier).where(M.Dossier.phien_ocr_id == po.id)).scalars()] == ['XY 9']
    assert [f['ma_ho_so'] for f in phien.get(M.OcrSession, po.id).manifest['files']] == ['XY 9']
    assert not any(d.startswith('AB 10000001/') for d in HQ.read(phien, dia_ban.id, 'gcn', 'Thôn Một'))
    kq = _chuyen(may_khach, nv, dia_ban.id, x['ngay'])                 # chuyển lại cùng mã: không trùng
    assert kq['ket_qua'][0]['ket_qua'] == 'da_chuyen'


# ------------------------------------------------------------------------------------------------------------ dọn ảnh cũ
def test_don_anh_cu(may_khach, nv, dia_ban, phien, kho, goi_y):
    a, b, c = (_tao(may_khach, nv, dia_ban.id) for _ in range(3))
    x = _du(may_khach, nv, a['id'], ma='AB 10000001')
    for i in range(2):                                 # ảnh GCN của b khác a (cùng nội dung thì cùng tệp trong kho)
        _trang(may_khach, nv, b['id'], 'GCN', op=f'op-b-{i:04d}', anh=_jpeg((50, 60, 70 + i)))
    may_khach.put(f'/api/v1/tiep-nhan/{b["id"]}/ma', headers=nv, json={'ma': 'AB 10000002'})
    may_khach.post(f'/api/v1/tiep-nhan/{b["id"]}/gt-tu/{a["id"]}', headers=nv, json={})        # b dùng chung tệp GT của a
    may_khach.post(f'/api/v1/tiep-nhan/{b["id"]}/hoan-tat', headers=nv, json={})
    _chuyen(may_khach, nv, dia_ban.id, x['ngay'])
    _trang(may_khach, nv, c['id'], 'GCN', op='op-c-0001', anh=_jpeg((1, 2, 3)))
    may_khach.delete(f'/api/v1/tiep-nhan/{c["id"]}', headers=nv)
    cu = TN.today() - timedelta(days=40)
    phien.execute(update(M.IntakeDossier).where(M.IntakeDossier.id.in_([a['id'], c['id']])).values(ngay=cu))
    phien.commit()
    sha_a = {t.tep_id: phien.get(M.FileRecord, t.tep_id).sha256 for t in phien.execute(select(M.IntakePage).where(M.IntakePage.ho_so_id == a['id'])).scalars()}
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/don-anh', headers=nv, json={})
    assert r.status_code == 200, r.text
    assert r.json()['ho_so'] == 2 and r.json()['trang'] == 5               # a: 2 GCN + 2 GT, c: 1 GCN; b (hôm nay) giữ
    assert r.json()['tep_xoa'] == 3                                          # 2 GT của a còn được b dùng → giữ
    giu = {s for s in sha_a.values() if kho.has_file(s)}
    assert len(giu) == 2
    ha = _hs(may_khach, nv, a['id'])
    assert ha['trang'] == [] and ha['chuyen']['don_anh'] and ha['chuyen']['tep']                        # PDF đã ghép vẫn ghi
    assert _hs(may_khach, nv, b['id'])['so_trang'] == {'GCN': 2, 'GT': 2}
    assert may_khach.post(f'/api/v1/tiep-nhan/{a["id"]}/thu-hoi', headers=nv, json={}).json()['ma'] == 'da_don_anh'
    tuong_lai = (TN.today() + timedelta(days=1)).isoformat()
    assert may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/tiep-nhan/don-anh', headers=nv, json={'truoc_ngay': tuong_lai}).status_code == 422


# ------------------------------------------------------------------------------------------------------------ tripod
def _cho(dk, giay=10):
    han = time.monotonic() + giay
    while not dk():
        assert time.monotonic() < han, 'quá giờ chờ'
        time.sleep(0.02)


def _cho_lenh(kh, duong, h):
    _cho(lambda: kh.get(duong, headers=h).json()['dang_chup'])


@pytest.mark.nhieu_ket_noi
@pytest.mark.parametrize('csdl_dung_lai', [False, True])
def test_tripod_may_chu_khoi_dong_lai_dien_thoai_dang_cho_van_la_may_tripod(may_khach, vao, nv, dia_ban, phien, khoi_dong_lai, csdl_dung_lai):
    """Máy chủ khởi động lại (đưa bản mới): trạng thái tripod còn trong CSDL. CSDL dựng lại (bảng UNLOGGED trống): điện thoại đang chờ lệnh hỏi
    lại → được nhận lại làm máy tripod. Cả hai: máy tính chụp được ngay; điện thoại khác của cùng tài khoản hỏi sau → vẫn 409 bi_thay."""
    dt = vao('nv@gmail.com', thiet_bi={'ten': 'Điện thoại giá', 'loai': 'web'})
    dt2 = vao('nv@gmail.com', thiet_bi={'ten': 'Máy thứ hai', 'loai': 'android'})
    hs = _tao(may_khach, nv, dia_ban.id)
    duong = f'/api/v1/dia-ban/{dia_ban.id}/tripod'
    assert may_khach.post(f'{duong}/bat', headers=dt, json={'rong': 3000, 'cao': 4000, 'kieu': 'khung'}).status_code == 200
    khoi_dong_lai()
    if csdl_dung_lai:
        phien.execute(M.Tripod.__table__.delete())
        phien.commit()
    kq = {}
    th = threading.Thread(target=lambda: kq.setdefault('l', may_khach.get(f'{duong}/lenh', headers=dt)))
    th.start()
    _cho(lambda: may_khach.get(duong, headers=nv).json()['san_sang'])
    tt = may_khach.get(duong, headers=nv).json()
    assert tt['san_sang'] and tt['thiet_bi']['ten'] == 'Điện thoại giá'
    assert may_khach.get(f'{duong}/lenh', headers=dt2).json()['ma'] == 'bi_thay'
    th2 = threading.Thread(target=lambda: kq.setdefault('c', may_khach.post(f'{duong}/chup', headers=nv,
                                                                                json={'ho_so_id': hs['id'], 'loai': 'GCN'})))
    th2.start()
    th.join(10)
    l = kq['l'].json()['lenh']
    assert l['kieu'] == 'ho_so'
    may_khach.post(f'/api/v1/tripod/lenh/{l["id"]}/anh', headers=dt, files={'anh': ('a.jpg', _jpeg(), 'image/jpeg')})
    th2.join(10)
    assert kq['c'].status_code == 200 and kq['c'].json()['trang']['loai'] == 'GCN'


@pytest.mark.nhieu_ket_noi
def test_tripod_may_tinh_ra_lenh_dien_thoai_chup(may_khach, vao, nv, dia_ban, app_thu, goi_y, phien):
    dt = vao('nv@gmail.com', thiet_bi={'ten': 'Điện thoại giá', 'loai': 'android'})          # cùng tài khoản, máy khác
    hs = _tao(may_khach, nv, dia_ban.id)
    duong = f'/api/v1/dia-ban/{dia_ban.id}/tripod'
    assert may_khach.post(f'{duong}/chup', headers=nv, json={'ho_so_id': hs['id'], 'loai': 'GCN'}).json()['ma'] == 'tripod_chua_san_sang'
    assert may_khach.post(f'{duong}/bat', headers=dt, json={'rong': 4000, 'cao': 3000}).json() == {'ok': True, 'thay': ''}
    tt = may_khach.get(duong, headers=nv).json()
    assert tt['san_sang'] and tt['thiet_bi']['ten'] == 'Điện thoại giá' and tt['anh']['rong'] == 4000
    khac = vao('nv2@gmail.com', quyen={dia_ban.id: 'sua'})
    assert not may_khach.get(duong, headers=khac).json()['san_sang']          # người khác không thấy điện thoại của mình

    kq = {}

    def chup(than):
        kq['r'] = may_khach.post(f'{duong}/chup', headers=nv, json=than)

    luc_doc, lenh_dang = [], {}
    if not HTTP:                                       # thứ tự trong máy chủ: chỉ xem được trong tiến trình
        gy = TN.mod('goi_y_ma')
        doc_cu = gy.read_code
        nha_may = app_thu.state.session_factory

        def con_cho():                                 # lệnh còn mà chưa báo xong
            with nha_may() as p:
                return p.execute(select(M.Tripod.lenh_id).where(M.Tripod.lenh_id == lenh_dang['l'], M.Tripod.lenh_xong.is_(False))).first()
        gy.read_code = lambda anh, *a, **k: luc_doc.append(con_cho()) or doc_cu(anh, *a, **k)     # monkeypatch của gia_lap hoàn lại
    for than, loai in (({'ho_so_id': hs['id'], 'loai': 'gcn'}, 'GCN'), ({'ho_so_id': hs['id'], 'loai': 'GT'}, 'GT')):
        th = threading.Thread(target=chup, args=(than,))
        th.start()
        _cho_lenh(may_khach, duong, nv)
        l = may_khach.get(f'{duong}/lenh', headers=dt).json()['lenh']
        lenh_dang['l'] = l['id']
        assert l['kieu'] == 'ho_so' and loai in l['nhan']
        r = may_khach.post(f'/api/v1/tripod/lenh/{l["id"]}/anh', headers=dt, data={'kieu': 'anh'},
                           files={'anh': ('a.jpg', _jpeg(co=(1600, 1200)), 'image/jpeg')})
        assert r.status_code == 200 and r.json()['anh_goc'] == {'rong': 1600, 'cao': 1200, 'kieu': 'anh', 'kb': r.json()['anh_goc']['kb']}
        th.join(10)
        assert kq['r'].status_code == 200, kq['r'].text
        assert kq['r'].json()['trang']['loai'] == loai and kq['r'].json()['thiet_bi'] == 'Điện thoại giá'
        # lệnh đã xong: gửi lại ảnh → hết hạn
        assert may_khach.post(f'/api/v1/tripod/lenh/{l["id"]}/anh', headers=dt,
                              files={'anh': ('a.jpg', _jpeg(), 'image/jpeg')}).json()['ma'] == 'het_han'
    assert _hs(may_khach, nv, hs['id'])['so_trang'] == {'GCN': 1, 'GT': 1}
    assert len(goi_y[0]) == 1                          # bìa vào bằng tripod cũng được đọc mã
    assert HTTP or luc_doc == [None]                   # máy tính được báo ảnh TRƯỚC khi đọc mã bìa (OCR chậm không giữ máy tính chờ)

    # điện thoại báo lỗi → máy tính nhận 502 ngay; đơn đang mở: ảnh vào mặt thẻ đã chọn
    th = threading.Thread(target=chup, args=({'ho_so_id': hs['id'], 'loai': 'GT'},))
    th.start()
    _cho_lenh(may_khach, duong, nv)
    l = may_khach.get(f'{duong}/lenh', headers=dt).json()['lenh']
    may_khach.post(f'/api/v1/tripod/lenh/{l["id"]}/loi', headers=dt, json={'loi': 'camera bận'})
    th.join(10)
    assert kq['r'].status_code == 502 and 'camera bận' in kq['r'].json()['loi']
    m = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv, json={}).json()
    th = threading.Thread(target=chup, args=({'kieu': 'don', 'don_mo_id': m['id'], 'loai': 'sau'},))
    th.start()
    _cho_lenh(may_khach, duong, nv)
    l = may_khach.get(f'{duong}/lenh', headers=dt).json()['lenh']
    assert l['kieu'] == 'don' and l['nhan'] == 'CCCD mặt sau'
    may_khach.post(f'/api/v1/tripod/lenh/{l["id"]}/anh', headers=dt, files={'anh': ('a.jpg', _jpeg(), 'image/jpeg')})
    th.join(10)
    assert kq['r'].status_code == 200 and set(kq['r'].json()['don']['anh_goc']) == {'sau'}
    # điện thoại khác của cùng người bật tripod → máy cũ bị thay
    dt2 = vao('nv@gmail.com', thiet_bi={'ten': 'Điện thoại hai', 'loai': 'android'})
    assert may_khach.post(f'{duong}/bat', headers=dt2, json={}).json()['thay'] == 'Điện thoại giá'
    assert may_khach.get(f'{duong}/lenh', headers=dt).json()['ma'] == 'bi_thay'
    # hồ sơ đã hủy → không ra lệnh (hồ sơ chưa chuyển nào cũng chụp tiếp được — bỏ bước Hoàn tất 20/11/2026)
    may_khach.delete(f'/api/v1/tiep-nhan/{hs["id"]}', headers=nv)
    assert may_khach.post(f'{duong}/chup', headers=nv, json={'ho_so_id': hs['id'], 'loai': 'GCN'}).json()['ma'] == 'khong_dang_chup'
    assert may_khach.post(f'{duong}/tat', headers=dt2).json() == {'ok': True}
    # nhật ký (27/11/2026): Bật / Ra lệnh chụp / Báo lỗi / Tắt; lệnh bị từ chối không ghi
    phien.expire_all()
    nk = phien.execute(select(M.AuditLog.hanh_dong, M.AuditLog.sau).where(M.AuditLog.doi_tuong == 'tripod', M.AuditLog.dia_ban_id == dia_ban.id)
                       .order_by(M.AuditLog.id)).all()
    assert [x[0] for x in nk] == ['bat', 'ra_lenh_chup', 'ra_lenh_chup', 'ra_lenh_chup', 'loi', 'ra_lenh_chup', 'bat', 'tat']
    assert nk[0][1] == {'dien_thoai': 'Điện thoại giá'} and nk[1][1]['chup'].endswith('GCN trang 1')
    assert nk[4][1] == {'chup': nk[3][1]['chup'], 'loi': 'camera bận'} and nk[5][1] == {'chup': 'CCCD mặt sau'}
    assert nk[6][1] == {'dien_thoai': 'Điện thoại hai', 'thay': 'Điện thoại giá'} and nk[7][1] == {'dien_thoai': 'Điện thoại hai'}
