"""Phiên web (BM-8 bước một, trung_tam/xac_thuc.py): trần tuyệt đối 30 ngày từ lúc đăng nhập, đổi chuỗi phiên mỗi 24 giờ (chuỗi mới ở
header X-BaNin-Phien-Moi + đầu băm chuỗi cũ ở X-BaNin-Phien-Cu, Cache-Control: no-store; chuỗi cũ còn 10 phút — nhiều yêu cầu / nhiều thẻ
cùng lúc không đứt), chỉ phiên web và chỉ GET /api/v1/dia-ban đổi chuỗi; header cách ly COOP / CORP (trung_tam/bao_mat.py). Dữ liệu giả."""

import dataclasses
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import select, text

from trung_tam import mo_hinh as M
from trung_tam import xac_thuc

WEB = {'ten': 'Trình duyệt', 'loai': 'web'}
MOI = 'x-banin-phien-moi'
XOAY = xac_thuc.ROTATION_ROUTE


def _chuoi(h):
    return h['Authorization'].split(' ', 1)[1]


def _h(chuoi):
    return {'Authorization': f'Bearer {chuoi}'}


def _id(phien, h):
    return phien.execute(select(M.LoginSession.id).where(M.LoginSession.bam == xac_thuc.hash_token(_chuoi(h)))).scalar_one()


def _sua(phien, id_, gan):
    """SET `gan` (SQL) cho dòng phiên id_, commit."""
    phien.execute(text(f'UPDATE phien_dang_nhap SET {gan} WHERE id = :i'), {'i': id_})
    phien.commit()


def _dong(phien, id_):
    """(giây còn lại của hạn, băm đang dùng, băm cũ)."""
    phien.expire_all()
    r = phien.execute(text('SELECT extract(epoch FROM het_han_luc - now()), bam, bam_cu FROM phien_dang_nhap WHERE id = :i'), {'i': id_}).one()
    return float(r[0]), r[1], r[2]


# ------------------------------------------------------------------------------------------------------------ trần 30 ngày
def test_phien_web_gia_han_khong_qua_tran_30_ngay(phien, may_khach, vao):
    h = vao('a@gmail.com', thiet_bi=WEB)
    id_ = _id(phien, h)
    _sua(phien, id_, "tao_luc = now() - interval '30 days' + interval '2 hours', het_han_luc = now() + interval '30 minutes'")
    assert may_khach.get('/api/v1/toi', headers=h).status_code == 200
    con = _dong(phien, id_)[0]
    assert 2 * 3600 - 60 < con <= 2 * 3600 + 60                       # đẩy hạn tới trần, không đủ 7 ngày
    _sua(phien, id_, "tao_luc = now() - interval '30 days' - interval '1 second', het_han_luc = now() - interval '1 second'")
    r = may_khach.get('/api/v1/toi', headers=h)
    assert r.status_code == 401 and r.json()['ma'] == 'chua_dang_nhap'       # quá trần: như hết phiên, giao diện về màn đăng nhập


def test_phien_web_tao_truoc_khi_co_tran_qua_30_ngay_thi_het(phien, may_khach, vao):
    """Phiên đã gia hạn trước ngày có trần (hạn còn, đăng nhập đã quá 30 ngày): hết ngay ở yêu cầu kế tiếp. Phiên app không có trần."""
    h_web, h_app = vao('a@gmail.com', thiet_bi=WEB), vao('a@gmail.com')
    for h in (h_web, h_app):
        _sua(phien, _id(phien, h), "tao_luc = now() - interval '31 days', het_han_luc = now() + interval '3 days'")
    assert may_khach.get('/api/v1/toi', headers=h_web).status_code == 401
    assert may_khach.get('/api/v1/toi', headers=h_app).status_code == 200


def test_dang_nhap_web_hen_qua_30_ngay_thi_cat_o_tran(app_thu, phien, may_khach, vao):
    app_thu.state.config = dataclasses.replace(app_thu.state.config, web_session_hours=2000)
    h = vao('a@gmail.com', thiet_bi=WEB)
    assert timedelta(days=30) - timedelta(minutes=1) < timedelta(seconds=_dong(phien, _id(phien, h))[0]) <= timedelta(days=30)


# ------------------------------------------------------------------------------------------------------------ đổi chuỗi phiên
def test_phien_web_doi_chuoi_moi_24_gio_chuoi_cu_giu_10_phut(phien, may_khach, vao):
    h = vao('a@gmail.com', thiet_bi=WEB)
    id_, cu = _id(phien, h), _chuoi(h)
    r = may_khach.get(XOAY, headers=h)
    assert r.status_code == 200 and MOI not in r.headers                # mới đăng nhập: chưa tới lượt
    _sua(phien, id_, "tao_luc = now() - interval '25 hours'")
    r = may_khach.get(XOAY, headers=h)
    assert r.status_code == 200 and r.headers[MOI] not in ('', cu)
    assert r.headers['x-banin-phien-cu'] == xac_thuc.hash_token(cu)[:16] and r.headers['cache-control'] == 'no-store'
    moi = r.headers[MOI]
    assert _dong(phien, id_)[1:] == (xac_thuc.hash_token(moi), xac_thuc.hash_token(cu))
    for c in (cu, moi):                                                 # chuỗi cũ (yêu cầu đang bay, thẻ khác) vẫn dùng được, không đổi nữa
        for d in ('/api/v1/toi', XOAY):
            r = may_khach.get(d, headers=_h(c))
            assert r.status_code == 200 and MOI not in r.headers, (c == cu, d)
    assert xac_thuc.still_valid(phien, {xac_thuc.hash_token(cu), xac_thuc.hash_token(moi), 'khac'}) == {xac_thuc.hash_token(cu), xac_thuc.hash_token(moi)}
    assert may_khach.get('/api/v1/su-kien?mot_lan=1', headers=_h(cu)).status_code == 200
    _sua(phien, id_, "xoay_luc = now() - interval '11 minutes'")
    assert may_khach.get('/api/v1/toi', headers=_h(cu)).status_code == 401  # quá 10 phút: chuỗi cũ hết
    assert xac_thuc.still_valid(phien, {xac_thuc.hash_token(cu), xac_thuc.hash_token(moi)}) == {xac_thuc.hash_token(moi)}
    r = may_khach.get(XOAY, headers=_h(moi))
    assert r.status_code == 200 and MOI not in r.headers                # 24 giờ tính từ lần đổi trước
    _sua(phien, id_, "xoay_luc = now() - interval '25 hours'")
    r = may_khach.get(XOAY, headers=_h(moi))
    assert r.status_code == 200 and r.headers[MOI] not in (cu, moi)
    moi2 = r.headers[MOI]
    assert r.headers['cross-origin-resource-policy'] == 'same-origin'
    assert may_khach.post('/api/v1/dang-xuat', headers=_h(moi2)).status_code == 200
    for c in (moi, moi2):                                               # đăng xuất: hết cả chuỗi đang dùng lẫn chuỗi cũ
        assert may_khach.get('/api/v1/toi', headers=_h(c)).status_code == 401


def test_chi_phien_web_va_chi_get_tuyen_xoay_moi_doi_chuoi(phien, may_khach, vao):
    h_web, h_app = vao('a@gmail.com', thiet_bi=WEB), vao('a@gmail.com')
    for h in (h_web, h_app):
        _sua(phien, _id(phien, h), "tao_luc = now() - interval '25 hours'")
    r = may_khach.get(XOAY, headers=h_app)
    assert r.status_code == 200 and MOI not in r.headers                # phiên app: chuỗi nằm trong app, không đổi
    r = may_khach.post('/api/v1/ma-ghep', headers=h_web, json={})
    assert r.status_code == 201 and MOI not in r.headers                # lệnh ghi không đổi chuỗi
    assert may_khach.get(XOAY, headers=h_web).headers.get(MOI)
    assert may_khach.get('/api/v1/toi', headers=h_web).status_code == 200


def test_yeu_cau_bi_huy_truoc_khi_nhan_header_khong_mat_chuoi(phien, may_khach, vao):
    """Lần đổi commit trước khi trả lời: yêu cầu bị hủy (F5, đổi trang, ảnh / PDF / luồng sự kiện bị bỏ dở) thì máy khách không nhận được
    chuỗi mới. Chỉ GET /api/v1/dia-ban (nhẹ, gọi mỗi lần mở trang) đổi chuỗi — mọi yêu cầu khác dù tới lượt cũng không đổi, nên bỏ dở
    chúng (trả lời vứt đi ở đây) không làm chuỗi đang giữ chết sau 10 phút."""
    h = vao('a@gmail.com', thiet_bi=WEB)
    id_, cu = _id(phien, h), _chuoi(h)
    _sua(phien, id_, "tao_luc = now() - interval '25 hours'")
    for d in ('/api/v1/toi', '/api/v1/su-kien?mot_lan=1', '/api/v1/viec/999999999', '/api/v1/tiep-nhan/999999999/trang/1/anh'):
        assert MOI not in may_khach.get(d, headers=h).headers, d       # trả lời (không ai đọc) không mang chuỗi mới
    assert _dong(phien, id_)[1:] == (xac_thuc.hash_token(cu), None)            # chuỗi chưa đổi — chuỗi đang giữ vẫn là chuỗi sống
    assert may_khach.get(XOAY, headers=h).headers.get(MOI)              # lần mở trang sau mới đổi


def test_thu_hoi_thiet_bi_khoa_nguoi_thi_chuoi_cu_cung_het(phien, may_khach, vao):
    """Chuỗi cũ còn trong 10 phút sau lần đổi: thu hồi thiết bị / khóa người thì hết ngay như chuỗi đang dùng (cả luồng sự kiện)."""
    for cach in ('thu_hoi', 'khoa'):
        h = vao(f'{cach}@gmail.com', thiet_bi=WEB)
        id_, cu = _id(phien, h), _chuoi(h)
        _sua(phien, id_, "tao_luc = now() - interval '25 hours'")
        moi = may_khach.get(XOAY, headers=h).headers[MOI]
        assert may_khach.get('/api/v1/toi', headers=_h(cu)).status_code == 200
        if cach == 'thu_hoi':
            phien.execute(text('UPDATE thiet_bi SET thu_hoi_luc = now() WHERE id = (SELECT thiet_bi_id FROM phien_dang_nhap WHERE id = :i)'),
                          {'i': id_})
        else:
            phien.execute(text('UPDATE nguoi_dung SET khoa = true WHERE email = :e'), {'e': f'{cach}@gmail.com'})
        phien.commit()
        ma = 401 if cach == 'thu_hoi' else 403
        for c in (cu, moi):
            assert may_khach.get('/api/v1/toi', headers=_h(c)).status_code == ma, (cach, c == cu)
        assert xac_thuc.still_valid(phien, {xac_thuc.hash_token(cu), xac_thuc.hash_token(moi)}) == set(), cach


@pytest.mark.nhieu_ket_noi
def test_nhieu_yeu_cau_cung_luc_luc_doi_chuoi_khong_dut(phien, may_khach, vao):
    """Nhiều thẻ / yêu cầu bay cùng lúc bằng chuỗi cũ đúng lúc tới lượt đổi: tất cả 200, đúng MỘT trả lời mang chuỗi mới; sau đó cả hai
    chuỗi đều dùng được."""
    h = vao('a@gmail.com', thiet_bi=WEB)
    id_ = _id(phien, h)
    _sua(phien, id_, "tao_luc = now() - interval '25 hours'")
    with ThreadPoolExecutor(8) as ex:
        ds = list(ex.map(lambda _: may_khach.get(XOAY, headers=h), range(16)))
    assert [r.status_code for r in ds] == [200] * 16
    moi = [r.headers[MOI] for r in ds if MOI in r.headers]
    assert len(moi) == 1
    for c in (_chuoi(h), moi[0]):
        assert may_khach.get('/api/v1/toi', headers=_h(c)).status_code == 200


def test_header_cach_ly_tren_moi_tra_loi(may_khach, vao):
    h = vao('a@gmail.com', thiet_bi=WEB)
    for r in (may_khach.get('/api/v1/toi', headers=h), may_khach.get('/api/v1/toi'), may_khach.get('/api/v1/viec/999999999', headers=h)):
        assert r.headers['cross-origin-opener-policy'] == 'same-origin-allow-popups'      # nút Google (cửa sổ bật lên) vẫn chạy
        assert r.headers['cross-origin-resource-policy'] == 'same-origin'
