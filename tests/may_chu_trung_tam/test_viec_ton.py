"""Việc tồn + trạng thái máy thợ cho thanh bên (GET /api/v1/dia-ban/{id}/viec-ton — trung_tam/viec_ton.py): từng số đếm đúng với dữ liệu
giả (hồ sơ Tiếp nhận chưa chuyển quá hạn, dòng Chưa kiểm của bảng ra_soat.xlsx, báo cáo Bước 5 chờ bàn giao, việc đang chờ / đang làm, việc
của chính người gọi), máy thợ sống / chết theo lần dùng cuối, không lộ tên máy thợ, quyền theo địa bàn. Chạy được cả chế độ HTTP thật."""

from datetime import timedelta

import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN
from trung_tam import viec_ton

CHUA, DA, LOAI = M.REVIEW_STATUS


@pytest.fixture
def hai_dia_ban(phien):
    a, b = M.Locality(ma='tinh_t/xa_a', ten_tinh='Tỉnh T', ten_xa='Xã A'), M.Locality(ma='tinh_t/xa_b', ten_tinh='Tỉnh T', ten_xa='Xã B')
    phien.add_all([a, b])
    phien.commit()
    return a, b


def _doc(kh, h, db_id):
    r = kh.get(f'/api/v1/dia-ban/{db_id}/viec-ton', headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_quyen_theo_dia_ban(may_khach, vao, hai_dia_ban):
    a, b = hai_dia_ban
    xem = vao('xem@gmail.com', quyen={a.id: 'xem'})
    khac = vao('khac@gmail.com', quyen={b.id: 'sua'})
    # người chỉ có quyền xem vẫn đọc được; địa bàn trống: mọi số bằng 0, chưa có máy thợ
    assert _doc(may_khach, xem, a.id) == {
        'may_tho': {'song': False, 'nghe_luc': None}, 'viec': {'cho': 0, 'dang_lam': 0, 'so_cua_toi': 0, 'cua_toi': [], 'anh_cho': 0},
        'ton': {'tiep_nhan': 0, 'tiep_nhan_tong': 0, 'so_ngay': viec_ton.INTAKE_BACKLOG_DAYS, 'chua_kiem': 0, 'bao_cao': 0}}
    r = may_khach.get(f'/api/v1/dia-ban/{a.id}/viec-ton', headers=khac)
    assert (r.status_code, r.json()['ma']) == (403, 'khong_du_quyen')
    assert may_khach.get(f'/api/v1/dia-ban/{a.id}/viec-ton').status_code == 401
    assert may_khach.get('/api/v1/dia-ban/999999/viec-ton', headers=xem).status_code == 404
    assert _doc(may_khach, vao('admin@gmail.com', 'admin'), b.id)['ton']['chua_kiem'] == 0     # quản trị viên: mọi địa bàn


def test_ho_so_tiep_nhan_chua_chuyen_qua_han(phien, may_khach, vao, hai_dia_ban):
    a, b = hai_dia_ban
    nay, n = TN.today(), viec_ton.INTAKE_BACKLOG_DAYS
    cu = lambda db, ngay, tt: M.IntakeDossier(dia_ban_id=db.id, ngay=nay - timedelta(days=ngay), thon='Thôn Một', trang_thai=tt)   # noqa: E731
    phien.add_all([cu(a, n + 2, 'cho_chuyen'), cu(a, n, 'trung'), cu(a, n + 1, 'loi_chuyen'),      # tồn: nhận từ n ngày trước trở về trước
                   cu(a, n - 1, 'dang_chup'), cu(a, 0, 'cho_chuyen'),                               # chưa chuyển nhưng còn mới
                   cu(a, n + 7, 'da_chuyen'), cu(a, n + 7, 'huy'),                                  # đã chuyển / đã hủy: không tính
                   cu(b, n + 9, 'cho_chuyen')])                                                     # địa bàn khác
    phien.commit()
    ton = _doc(may_khach, vao('xem@gmail.com', quyen={a.id: 'xem'}), a.id)['ton']
    assert (ton['tiep_nhan'], ton['tiep_nhan_tong'], ton['so_ngay']) == (3, 5, n)


def test_dong_chua_kiem_chi_bang_ra_soat_cua_dia_ban(phien, may_khach, vao, hai_dia_ban):
    a, b = hai_dia_ban
    p1, p2, p3 = (M.OcrSession(dia_ban_id=db.id, ma=ma) for db, ma in ((a, 'ocr_thon_mot'), (a, 'ddk_thon_mot'), (b, 'ocr_thon_mot')))
    phien.add_all([p1, p2, p3])
    phien.flush()
    dong = lambda po, bang, i, tt: M.ReviewRow(phien_ocr_id=po.id, bang=bang, ma_dong=f'HS{i}#1', ma_ho_so=f'HS{i}', trang_thai=tt)   # noqa: E731
    phien.add_all([dong(p1, 'ra_soat.xlsx', 1, CHUA), dong(p1, 'ra_soat.xlsx', 2, CHUA), dong(p1, 'ra_soat.xlsx', 3, DA),
                   dong(p1, 'ra_soat.xlsx', 4, LOAI),
                   *(dong(p1, 'ra_soat_moi_20261128_0900.xlsx', i, CHUA) for i in range(1, 4)),     # bảng dựng lại: không tính
                   dong(p2, 'ra_soat.xlsx', 1, CHUA),
                   *(dong(p3, 'ra_soat.xlsx', i, CHUA) for i in range(1, 5))])                      # địa bàn khác
    phien.commit()
    h = vao('admin@gmail.com', 'admin')
    assert _doc(may_khach, h, a.id)['ton']['chua_kiem'] == 3
    assert _doc(may_khach, h, b.id)['ton']['chua_kiem'] == 4


def test_bao_cao_cho_ban_giao(phien, may_khach, vao, hai_dia_ban):
    a, b = hai_dia_ban
    tep = M.FileRecord(sha256='a' * 64, co=1)
    phien.add(tep)
    phien.flush()

    def bao_cao(db, ten, ho_so):
        bc = M.Report(dia_ban_id=db.id, ten=ten, duong_dan=f'bao_cao_ocr/{ten}', tep_id=tep.id,
                      kiem={'ho_so': {ma: {'phien': 'ocr_thon_mot', 'thon': 'Thôn Một', 'dong': 1, 'dau': 'x'} for ma in ho_so}} if ho_so is not None else {})
        phien.add(bc)
        phien.flush()
        return bc.id
    bc1 = bao_cao(a, 'bc1.xlsx', ['AB 1', 'AB 2'])
    bc2 = bao_cao(a, 'bc2.xlsx', ['AB 3'])
    bao_cao(a, 'bc3.xlsx', ['ab  3'])          # xuất lại cùng hồ sơ (mã chỉ khác cách viết)
    bao_cao(a, 'bc4.xlsx', None)               # báo cáo không có hồ sơ nào: không có gì để bàn giao
    bao_cao(b, 'bc5.xlsx', ['AB 9'])           # địa bàn khác
    phien.commit()
    h = vao('sua@gmail.com', quyen={a.id: 'sua'})
    so = lambda: _doc(may_khach, h, a.id)['ton']['bao_cao']       # noqa: E731
    assert so() == 3                                                     # bc1, bc2, bc3 — chưa báo cáo nào đánh dấu
    assert may_khach.post(f'/api/v1/bao-cao/{bc2}/ban-giao', json={}, headers=h).status_code == 200
    assert so() == 1                                                     # bc3 hết tính: hồ sơ của nó đã bàn giao theo bc2
    assert may_khach.post(f'/api/v1/bao-cao/{bc1}/ban-giao', json={}, headers=h).status_code == 200
    assert so() == 0
    assert may_khach.delete(f'/api/v1/bao-cao/{bc2}/ban-giao', headers=h).status_code == 200
    assert so() == 2                                                     # bỏ đánh dấu: bc2 và bc3 lại chờ


def test_hang_viec_va_viec_cua_toi(phien, may_khach, khach_moi, vao, hai_dia_ban):
    a, b = hai_dia_ban
    admin = vao('admin@gmail.com', 'admin')
    toi, khac = vao('toi@gmail.com', quyen={a.id: 'sua'}), vao('khac@gmail.com', quyen={a.id: 'sua', b.id: 'sua'})
    xep = lambda h, db, loai: may_khach.post(f'/api/v1/dia-ban/{db.id}/viec', json={'loai': loai}, headers=h).json()['id']   # noqa: E731
    v_a, v_b = xep(toi, a, 'thu_a'), xep(toi, a, 'thu_b')
    v_c = xep(khac, a, 'thu_c')
    xep(khac, b, 'thu_a')                                                # địa bàn khác
    phien.add(M.Job(dia_ban_id=a.id, loai=viec_ton.BACKGROUND_JOB_TYPES[0]))         # việc nền máy chủ tự xếp: không tính
    phien.commit()
    khoa = may_khach.post('/api/v1/quan-tri/may-tho', json={'ten': 'Máy thợ thử'}, headers=admin).json()['khoa']
    tho = khach_moi({'Authorization': f'Bearer {khoa}'})
    v = tho.post('/api/v1/viec/nhan', json={'loai': ['thu_a'], 'dia_ban_id': a.id}).json()['viec']
    assert v['id'] == v_a
    assert tho.post(f'/api/v1/viec/{v_a}/gia-han', json={'lan_nhan': v['lan_nhan'], 'tien_do': 40}).status_code == 200
    kq = _doc(may_khach, toi, a.id)
    assert kq['viec'] == {'cho': 2, 'dang_lam': 1, 'so_cua_toi': 2,
                          'cua_toi': [{'id': v_b, 'loai': 'thu_b', 'trang_thai': 'cho', 'tien_do': 0},
                                      {'id': v_a, 'loai': 'thu_a', 'trang_thai': 'dang_lam', 'tien_do': 40}], 'anh_cho': 0}
    cua_khac = _doc(may_khach, khac, a.id)['viec']
    assert (cua_khac['so_cua_toi'], cua_khac['cua_toi']) == (1, [{'id': v_c, 'loai': 'thu_c', 'trang_thai': 'cho', 'tien_do': 0}])
    assert may_khach.post(f'/api/v1/viec/{v_b}/huy', headers=toi).status_code == 200
    assert _doc(may_khach, toi, a.id)['viec']['cho'] == 1
    # khóa thợ không mở tuyến này
    assert tho.get(f'/api/v1/dia-ban/{a.id}/viec-ton').status_code == 403


def test_viec_cua_toi_dem_du_danh_sach_chi_nam_viec_moi_nhat(may_khach, vao, hai_dia_ban):
    """Người có nhiều việc đang mở hơn MAX_MY_JOBS: `so_cua_toi` đếm đủ (thanh bên ghi "N việc của bạn" theo số này), danh sách
    `cua_toi` chỉ giữ các việc mới nhất."""
    a, _ = hai_dia_ban
    toi = vao('toi@gmail.com', quyen={a.id: 'sua'})
    ids = [may_khach.post(f'/api/v1/dia-ban/{a.id}/viec', json={'loai': f'thu_{i}'}, headers=toi).json()['id'] for i in range(7)]
    v = _doc(may_khach, toi, a.id)['viec']
    assert (v['cho'], v['so_cua_toi']) == (7, 7)
    assert [x['id'] for x in v['cua_toi']] == ids[::-1][:viec_ton.MAX_MY_JOBS] and len(v['cua_toi']) == 5


def test_may_tho_song_chet_theo_lan_dung_cuoi_khong_lo_ten_may(phien, may_khach, vao, hai_dia_ban):
    a, _ = hai_dia_ban
    admin, nv = vao('admin@gmail.com', 'admin'), vao('nv@gmail.com', quyen={a.id: 'xem'})
    assert _doc(may_khach, nv, a.id)['may_tho'] == {'song': False, 'nghe_luc': None}
    r = may_khach.post('/api/v1/quan-tri/may-tho', json={'ten': 'Máy thợ BI-MAT-01'}, headers=admin).json()
    tb = r['thiet_bi']['id']

    def lui(phut):
        phien.execute(text('UPDATE thiet_bi SET dung_cuoi_luc = now() - make_interval(mins => :p) WHERE id = :i'), {'p': phut, 'i': tb})
        phien.commit()
        return may_khach.get(f'/api/v1/dia-ban/{a.id}/viec-ton', headers=nv)
    r = lui(1)
    assert r.json()['may_tho']['song'] is True and r.json()['may_tho']['nghe_luc']
    assert set(r.json()['may_tho']) == {'song', 'nghe_luc'} and 'BI-MAT' not in r.text      # người thường không thấy tên máy / khóa
    assert lui(viec_ton.WORKER.MINUTE_ACTIVITY - 1).json()['may_tho']['song'] is True
    r = lui(viec_ton.WORKER.MINUTE_ACTIVITY + 1)                                                    # không hỏi việc quá 10 phút: coi như tắt
    assert r.json()['may_tho']['song'] is False and r.json()['may_tho']['nghe_luc']
    # máy thợ đã thu hồi không tính
    lui(1)
    assert may_khach.post(f'/api/v1/quan-tri/thiet-bi/{tb}/thu-hoi', headers=admin).status_code == 200
    assert _doc(may_khach, nv, a.id)['may_tho'] == {'song': False, 'nghe_luc': None}
