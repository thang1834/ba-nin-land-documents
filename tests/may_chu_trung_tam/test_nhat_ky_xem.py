"""Nhật ký lượt xem ảnh / PDF giấy tờ (BM-7, trung_tam/nhat_ky.ghi_xem): một dòng `xem_giay_to` cho mỗi người + đối tượng + loại giấy +
giờ; lượt lỗi không ghi; hai lượt cùng lúc chỉ một dòng. Tuyến tệp của đơn / đơn đang mở: test_tiep_nhan.py; ảnh Rà soát OCR:
test_ho_so.py; PDF hồ sơ của sổ theo dõi: test_theo_doi.py; cửa Rust ghi trùng: test_cua_rust_tep.py, test_cua_rust_tiep_nhan_anh.py."""

from types import SimpleNamespace

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from trung_tam import mo_hinh as M
from trung_tam import nhat_ky

from .test_tiep_nhan import _jpeg, _tao, _trang, dia_ban, kho, nv  # noqa: F401 — fixture dùng chung

NGUOI_GIA = 987_654_321                 # người không có trong bảng (nhat_ky không khóa ngoại)
AI_GIA = SimpleNamespace(nguoi=SimpleNamespace(id=NGUOI_GIA), thiet_bi=SimpleNamespace(id=1))


def _xem(phien):
    phien.expire_all()
    return [tuple(x) for x in phien.execute(select(M.NhatKy.email, M.NhatKy.doi_tuong, M.NhatKy.doi_tuong_id, M.NhatKy.dia_ban_id, M.NhatKy.ma,
                                                   M.NhatKy.truoc, M.NhatKy.sau)
                                            .where(M.NhatKy.hanh_dong == 'xem_giay_to').order_by(M.NhatKy.id))]


def test_anh_trang_tiep_nhan_gop_theo_ho_so_loai_va_gio(may_khach, vao, nv, dia_ban, phien):  # noqa: F811
    hs = _tao(may_khach, nv, dia_ban.id)
    t = [_trang(may_khach, nv, hs['id'], loai, op=f'op-xem-{i}', anh=_jpeg((200, 20 * i, 10))).json()['trang']['id']
         for i, loai in enumerate(('GCN', 'GCN', 'GT'))]
    assert may_khach.put(f'/api/v1/tiep-nhan/{hs["id"]}/ma', headers=nv, json={'ma': 'AB 12345678'}).status_code == 200
    khac = vao('khac@gmail.com', quyen={dia_ban.id: 'xem'})
    ngoai = vao('ngoai@gmail.com')
    duong = f'/api/v1/tiep-nhan/{hs["id"]}/trang/'
    for h, tid, mong in ((nv, t[0], 200), (nv, t[1], 200), (nv, t[0], 200), (nv, f'{t[0]}/anh?canh=200', 200), (nv, t[2], 200),
                         (khac, t[1], 200), (ngoai, t[0], 403), (nv, 999_999_999, 404), (None, t[0], 401)):
        d = duong + (tid if isinstance(tid, str) else f'{tid}/anh')
        assert may_khach.get(d, headers=h).status_code == mong, d
    s = {'ma': 'AB 12345678'}
    assert _xem(phien) == [
        ('nv@gmail.com', 'tn_ho_so', str(hs['id']), dia_ban.id, 'AB 12345678', None, {'giay': 'Ảnh trang GCN', **s}),   # cả ảnh thu nhỏ
        ('nv@gmail.com', 'tn_ho_so', str(hs['id']), dia_ban.id, 'AB 12345678', None, {'giay': 'Ảnh trang GT', **s}),
        ('khac@gmail.com', 'tn_ho_so', str(hs['id']), dia_ban.id, 'AB 12345678', None, {'giay': 'Ảnh trang GCN', **s})]


def test_hai_luot_cung_luc_chi_mot_dong(engine_thu):
    """Lượt thứ hai cùng người + đối tượng + loại giấy trong lúc lượt đầu chưa commit: khóa tư vấn đang bị giữ → bỏ qua, không chờ; loại
    giấy khác là khóa khác → vẫn ghi."""
    a, b = engine_thu.connect(), engine_thu.connect()
    try:
        ga, gb = a.begin(), b.begin()
        nhat_ky.ghi_xem(Session(bind=a), AI_GIA, 'tn_ho_so', 5, 'Ảnh trang GCN', 1, 'AB 1')
        nhat_ky.ghi_xem(Session(bind=b), AI_GIA, 'tn_ho_so', 5, 'Ảnh trang GCN', 1, 'AB 1')
        nhat_ky.ghi_xem(Session(bind=b), AI_GIA, 'tn_ho_so', 5, 'Ảnh trang GT', 1, 'AB 1')
        cau = text("SELECT sau ->> 'giay' FROM nhat_ky WHERE nguoi_dung_id = :n AND hanh_dong = 'xem_giay_to' ORDER BY id")
        assert a.execute(cau, {'n': NGUOI_GIA}).scalars().all() == ['Ảnh trang GCN']
        assert b.execute(cau, {'n': NGUOI_GIA}).scalars().all() == ['Ảnh trang GT']
    finally:
        ga.rollback()                                   # nhat_ky chỉ thêm: không commit dòng thử
        gb.rollback()
        a.close()
        b.close()


def test_dong_truoc_dau_gio_khong_gop(engine_thu):
    """Dòng của giờ trước (dù chỉ trước đầu giờ một giây) không tính: lượt đầu của giờ này ghi dòng mới, lượt sau đó thì không."""
    with engine_thu.connect() as kn:
        gd = kn.begin()
        try:
            kn.execute(text("INSERT INTO nhat_ky (nguoi_dung_id, hanh_dong, doi_tuong, doi_tuong_id, sau, luc) VALUES "
                            "(:n, 'xem_giay_to', 'don_mo', '7', '{\"giay\": \"Chữ ký\"}', date_trunc('hour', now()) - interval '1 second')"),
                       {'n': NGUOI_GIA})
            p = Session(bind=kn)
            for _ in range(2):
                nhat_ky.ghi_xem(p, AI_GIA, 'don_mo', 7, 'Chữ ký', 3)
            ds = kn.execute(text("SELECT dia_ban_id, thiet_bi_id, sau::text FROM nhat_ky WHERE nguoi_dung_id = :n ORDER BY id"), {'n': NGUOI_GIA}).all()
            assert [tuple(x) for x in ds] == [(None, None, '{"giay": "Chữ ký"}'), (3, 1, '{"giay": "Chữ ký"}')]   # không `ma` khi không có mã
        finally:
            gd.rollback()
