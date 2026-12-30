"""Nhóm D — 4 tuyến Rust (rust/crates/may_chu/src/tuyen/viec_ton.rs, tuyen/so_do.rs, tuyen/quan_tri.rs::bang_file,
tuyen_ghi/dang_nhap.rs::doi_sang_cookie) trùng máy chủ Python. Bỏ qua khi chưa dựng nhị phân (fixture `may`).

Lưu ý truy-van-cham: số liệu pg_stat_statements trôi giữa hai lượt gọi liên tiếp (chính lượt gọi trước đã ghi thêm vào bảng thống kê),
nên khi CSDL thử CÓ bật pg_stat_statements thì so từng byte hai bản không ổn định — ca so ở đây nhận cả hai trạng thái như
test_truy_van_cham_tren_csdl_thu (test_so_do.py); nội dung rút gọn câu (rut_gon, làm tròn 1 chữ số) kiểm bằng test đơn vị Rust
trong tuyen/so_do.rs. CSDL thử thường không bật extension này nên ca so thường gặp {bat: false} ở cả hai bản."""

from datetime import datetime, timedelta, timezone

from trung_tam import mo_hinh as M

from .test_cua_rust import _h, _hai, _id, may  # noqa: F401 (fixture)


def test_viec_ton_trung_ban_python(may):
    db = _id(may, M.Locality)
    for ten in ('admin', 'nv'):
        for i in (db[0], 0, 999999999):
            b, kq = _hai(may, f'/api/v1/dia-ban/{i}/viec-ton', _h(may.nguoi[ten]))
            assert kq == [], (ten, i, kq)
    b, kq = _hai(may, f'/api/v1/dia-ban/{db[0]}/viec-ton', _h(may.nguoi['admin']))
    assert kq == [] and b.status_code == 200 and b.headers['x-banin-cua'] == 'rust'
    kq = b.json()
    assert set(kq) == {'may_tho', 'viec', 'ton'}
    assert set(kq['may_tho']) == {'song', 'nghe_luc'}
    assert set(kq['viec']) == {'cho', 'dang_lam', 'so_cua_toi', 'cua_toi', 'anh_cho'}
    assert set(kq['ton']) == {'tiep_nhan', 'tiep_nhan_tong', 'so_ngay', 'chua_kiem', 'bao_cao'}
    assert kq['ton']['so_ngay'] == 3
    ton_truoc = kq['ton']
    # Hoán đổi tiep_nhan/tiep_nhan_tong không lộ khi cả hai đều 0 — gieo hồ sơ cũ + mới rồi đếm chênh lệch.
    # Cũ = nhận từ 10 / 5 ngày trước (vẫn tồn dù lệch giờ ±1 ngày), mới = hôm nay; đã chuyển + địa bàn khác không được đếm.
    hom_nay = datetime.now(timezone(timedelta(hours=7))).date()
    with may.nha_may.begin() as p:
        p.add_all([M.IntakeDossier(dia_ban_id=db[0], ngay=hom_nay - timedelta(days=10), thon='Alpha', trang_thai='cho_chuyen'),
                   M.IntakeDossier(dia_ban_id=db[0], ngay=hom_nay - timedelta(days=5), thon='Alpha', trang_thai='dang_chup'),
                   M.IntakeDossier(dia_ban_id=db[0], ngay=hom_nay, thon='Alpha', trang_thai='dang_chup'),
                   M.IntakeDossier(dia_ban_id=db[0], ngay=hom_nay - timedelta(days=10), thon='Alpha', trang_thai='da_chuyen'),
                   M.IntakeDossier(dia_ban_id=db[1], ngay=hom_nay - timedelta(days=10), thon='Alpha', trang_thai='cho_chuyen')])
    b, kq = _hai(may, f'/api/v1/dia-ban/{db[0]}/viec-ton', _h(may.nguoi['admin']))
    assert kq == [] and b.status_code == 200 and b.headers['x-banin-cua'] == 'rust'
    ton = b.json()['ton']
    assert ton['tiep_nhan'] == ton_truoc['tiep_nhan'] + 2, ton
    assert ton['tiep_nhan_tong'] == ton_truoc['tiep_nhan_tong'] + 3, ton


def test_bo_file_trung_ban_python(may):
    db = _id(may, M.Locality)
    for ma in ('cam_ly', 'vu_xa', 'khong', 'bo_cu'):
        b, kq = _hai(may, f'/api/v1/dia-ban/{db[0]}/quan-tri-ban-do/bo/file?ma={ma}', _h(may.nguoi['admin']))
        assert kq == [], (ma, kq)
        if ma in ('cam_ly', 'vu_xa'):
            assert b.status_code == 200 and b.headers['x-banin-cua'] == 'rust', ma
            kq = b.json()
            assert set(kq) == {'ma', 'ten', 'file', 'can_doc', 'khong_ro', 'thu_muc'}
            assert kq['ma'] == ma and kq['thu_muc'] == ''
            assert all(set(f) == {'ten', 'trang_thai', 'to', 'so_to', 'thua', 'doc_luc', 'dung_luong', 'sua_luc', 'loi'} for f in kq['file'])
    b, kq = _hai(may, f'/api/v1/dia-ban/{db[0]}/quan-tri-ban-do/bo/file', _h(may.nguoi['admin']))
    assert kq == [] and b.status_code == 422            # thiếu ma: Python viết 422
    b, kq = _hai(may, f'/api/v1/dia-ban/{db[0]}/quan-tri-ban-do/bo/file?ma=cam_ly', _h(may.nguoi['nv']))
    assert kq == [] and b.status_code == 403            # chỉ quản trị viên


def test_truy_van_cham_trung_ban_python(may):
    for q in ('', '?gioi_han=3', '?gioi_han=1&xep=tb', '?gioi_han=0', '?gioi_han=51', '?xep=x'):
        b, kq = _hai(may, f'/api/v1/quan-tri/truy-van-cham{q}', _h(may.nguoi['admin']))
        assert kq == [], (q, kq)
    b = may.rs.get('/api/v1/quan-tri/truy-van-cham', headers=_h(may.nguoi['admin']))
    assert b.status_code == 200 and b.headers['x-banin-cua'] == 'rust'
    kq = b.json()
    assert set(kq) == {'bat', 'ly_do', 'truy_van'}
    if kq['bat']:
        assert kq['ly_do'] is None and all(set(c) == {'cau', 'so_lan', 'tong_ms', 'tb_ms', 'lon_nhat_ms', 'so_dong'} for c in kq['truy_van'])
    else:
        assert kq['truy_van'] == [] and kq['ly_do']
    b, kq = _hai(may, '/api/v1/quan-tri/truy-van-cham', _h(may.nguoi['nv']))
    assert kq == [] and b.status_code == 403            # chỉ quản trị viên


def test_hang_so_chep_tay_khop_ban_python():
    """Số / câu của nhóm D viết thẳng theo Python: viec_ton (3 ngày tồn, 5 việc của tôi, máy thợ nghe trong 10 phút),
    truy-van-cham (giới hạn 1–50, tối đa 200 ký tự, câu chưa cài / chưa nạp), bo/file (tối đa 8 tờ, lỗi không cắt
    200 ký tự từ i18n122 để câu lỗi .dgn dài không cụt khiến UI không khớp mẫu dịch)."""
    from trung_tam import viec_ton
    from trung_tam import quan_tri_ban_do as QB
    from trung_tam.routers import so_do as SD

    from .test_cua_rust import GOC

    src = GOC / 'rust/crates/may_chu/src'
    vt = (src / 'tuyen/viec_ton.rs').read_text('utf-8')
    sd = (src / 'tuyen/so_do.rs').read_text('utf-8')
    qt = (src / 'tuyen/quan_tri.rs').read_text('utf-8')
    assert (viec_ton.INTAKE_BACKLOG_DAYS, viec_ton.MAX_MY_JOBS) == (3, 5)
    assert 'INTAKE_BACKLOG_DAYS: i64 = 3' in vt and 'MAX_MY_JOBS: usize = 5' in vt
    assert "interval '10 minutes'" in vt
    assert sd.count('CAU_TONG') >= 1 and sd.count('CAU_TB') >= 1
    assert f'"{SD.NOT_INSTALLED_MESSAGE}"' in sd and f'"{SD.NOT_LOADED_MESSAGE}"' in sd
    assert '"42P01"' in sd and '"55000"' in sd
    assert 'gon.chars().count() <= 200' in sd  # MAX_SQL_LENGTH của quan_sat.rut_gon
    assert "f.to.len() <= 8" in qt and 'let loi: String = f.loi.join("; ");' in qt
    assert QB._kb and SD.SQL_PG_STAT
