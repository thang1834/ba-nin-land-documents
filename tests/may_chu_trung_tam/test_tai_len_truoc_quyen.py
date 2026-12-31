"""Tuyến nhận tệp kiểm phiên + quyền TRƯỚC khi đọc thân (trung_tam/tai_len.py — BM-11, 28/11/2026): gửi thân 8 MB khi không đăng nhập
được / không có quyền / đối tượng không có → 401 / 403 / 404 / 409 mà máy chủ không đọc thân (đếm khúc thân ở lớp ASGI); có quyền thì
đọc đủ như cũ; trường form thiếu vẫn 422 như FastAPI. PDF qua tuyến: quá hạn → 422 giai_ma_qua_han, "bom" → 413 giai_ma_qua_nang
(trung_tam/giai_ma.py). Dữ liệu giả."""

import io

import pytest
from pypdf import PdfWriter

from trung_tam import giai_ma as GM
from trung_tam import mo_hinh as M

pytestmark = pytest.mark.chi_python('đếm khúc thân ở lớp ASGI trong tiến trình, monkeypatch hạn giải mã')

CO_THAN = 8 * 1024 * 1024
KHUC = 64 * 1024
RANH = 'ranhgioithu'


class DemThan:
    """Bọc app: thân yêu cầu đưa vào theo từng khúc KHUC byte, đếm số byte tuyến đã đọc."""

    def __init__(self, app):
        self.app, self.da_doc = app, 0

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        tin = await receive()
        than = tin.get('body', b'')
        khuc = [than[i:i + KHUC] for i in range(0, len(than), KHUC)]

        async def nhan():
            if khuc:
                b = khuc.pop(0)
                self.da_doc += len(b)
                return {'type': 'http.request', 'body': b, 'more_body': bool(khuc)}
            return await receive()
        await self.app(scope, nhan, send)


def _form(truong, tep_ten='anh', du_lieu=b'\xff\xd8\xff' + b'0' * CO_THAN, ten_file='a.jpg'):
    """Thân multipart: các trường chữ + một tệp."""
    phan = [f'--{RANH}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in truong.items()]
    phan.append(f'--{RANH}\r\nContent-Disposition: form-data; name="{tep_ten}"; filename="{ten_file}"\r\n'
                f'Content-Type: application/octet-stream\r\n\r\n'.encode() + du_lieu + b'\r\n')
    return b''.join(phan) + f'--{RANH}--\r\n'.encode()


DAU_FORM = {'Content-Type': f'multipart/form-data; boundary={RANH}'}


@pytest.fixture
def dia_ban(phien):
    db = M.Locality(ma='tinh_t/xa_tl', ten_tinh='Tỉnh Thử', ten_xa='Tải Lên', ma_xa='99997')
    phien.add(db)
    phien.commit()
    return db


@pytest.fixture
def kho(app_thu, goc_may_chu):
    from trung_tam.kho_tep import FileStore
    k = FileStore(goc_may_chu / 'kho_tep')
    app_thu.state.file_store = k
    return k


@pytest.fixture
def dem(app_thu, khach_moi):
    d = DemThan(app_thu)
    d.kh = khach_moi(app=d)
    return d


def test_khong_quyen_thi_khong_doc_than(dem, vao, dia_ban, kho, may_khach, phien):
    nv = vao('nv@gmail.com', quyen={dia_ban.id: 'sua'}, thiet_bi={'ten': 'Điện thoại', 'loai': 'android'})
    xem = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'}, thiet_bi={'ten': 'Điện thoại', 'loai': 'android'})
    don_mo = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv, json={}).json()['id']
    db = dia_ban.id
    from datetime import date, datetime, timezone
    id_nv = phien.query(M.User.id).filter(M.User.email == 'nv@gmail.com').scalar()
    don = M.RegistrationForm(dia_ban_id=db, ngay_luu=date(2026, 11, 28), nguoi_dung_id=id_nv, nguon='may_tinh', ma_khach='tl-1', ma='TL 001',
                    khoa_ma='tl 001', thon='Alpha', tao_luc=datetime(2026, 11, 28, tzinfo=timezone.utc))
    ho_so = M.IntakeDossier(dia_ban_id=db, ngay=date(2026, 11, 28), thon='Alpha', nguoi_dung_id=id_nv)
    phien.add_all([don, ho_so])
    phien.commit()
    ca = [
        ('chu-ky-cho, chỉ quyền xem', xem, f'/api/v1/don/{don.id}/chu-ky-cho', _form({}), 403),
        ('tiếp nhận trang, chỉ quyền xem', xem, f'/api/v1/tiep-nhan/{ho_so.id}/trang', _form({'loai': 'GCN'}), 403),
        ('chu-ky-cho, token sai', {'Authorization': 'Bearer sai'}, '/api/v1/don/999999/chu-ky-cho', _form({}), 401),
        ('chu-ky-cho, đơn không có', nv, '/api/v1/don/999999/chu-ky-cho', _form({}), 404),
        ('chu-ky-cho, thân hỏng', nv, '/api/v1/don/999999/chu-ky-cho', b'rac' * 100_000, 404),
        ('don-mo ảnh, chỉ quyền xem', xem, f'/api/v1/don-mo/{don_mo}/anh', _form({'loai': 'sau'}), 403),
        ('don-mo ảnh, đơn không có', nv, '/api/v1/don-mo/999999/anh', _form({'loai': 'sau'}), 404),
        ('nhập đơn ảnh, chỉ quyền xem', xem, f'/api/v1/dia-ban/{db}/nhap-don/anh', _form({'don_id': '1', 'loai': 'sau'}, 'tep'), 403),
        ('phiếu kê thửa, chỉ quyền xem', xem, f'/api/v1/dia-ban/{db}/nhap-don/phieu-ke-thua/doc', _form({}, 'tep'), 403),
        ('tiếp nhận trang, hồ sơ không có', nv, '/api/v1/tiep-nhan/999999/trang', _form({'loai': 'GCN'}), 404),
        ('tripod ảnh, lệnh không có', nv, '/api/v1/tripod/lenh/khong-co/anh', _form({}), 409),
    ]
    for ten, dau, duong, than, ma in ca:
        dem.da_doc = 0
        r = dem.kh.post(duong, headers={**dau, **DAU_FORM}, content=than)
        assert (ten, r.status_code) == (ten, ma), r.text
        assert dem.da_doc <= KHUC, (ten, dem.da_doc)
    # có quyền: đọc đủ thân, ghi ảnh như cũ
    dem.da_doc = 0
    than = _form({'loai': 'sau'})
    r = dem.kh.post(f'/api/v1/don-mo/{don_mo}/anh', headers={**nv, **DAU_FORM}, content=than)
    assert r.status_code == 200 and dem.da_doc == len(than) and 'sau' in r.json()['anh']


def test_truong_form_thieu_van_422(may_khach, vao, dia_ban, kho):
    nv = vao('nv@gmail.com', quyen={dia_ban.id: 'sua'}, thiet_bi={'ten': 'Điện thoại', 'loai': 'android'})
    don_mo = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv, json={}).json()['id']
    r = may_khach.post(f'/api/v1/don-mo/{don_mo}/anh', headers=nv, files={'x': ('a.jpg', b'\xff\xd8\xff', 'image/jpeg')})
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai' and r.json()['truong'] == ['anh', 'loai']
    r = may_khach.post(f'/api/v1/don-mo/{don_mo}/anh', headers=nv, data={'anh': 'chu', 'loai': 'mat'})
    assert r.status_code == 422 and r.json()['truong'] == ['anh', 'loai']
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/nhap-don/phieu-ke-thua/doc', headers=nv, data={'loai': 'x'})
    assert r.status_code == 422 and r.json()['truong'] == ['tep']
    r = may_khach.post('/api/v1/don/999999/chu-ky-cho', headers={**nv, **DAU_FORM}, content=b'rac')
    assert r.status_code == 404                                    # thân hỏng: quyền / đơn trước (trước 28/11/2026: 400)


def _pdf_trang(n, co=(595, 842)):
    w = PdfWriter()
    for _ in range(n):
        w.add_blank_page(*co)
    b = io.BytesIO()
    w.write(b)
    return b.getvalue()


def test_pdf_qua_han_qua_nang_qua_tuyen(may_khach, vao, dia_ban, kho, monkeypatch):
    nv = vao('nv@gmail.com', quyen={dia_ban.id: 'sua'}, thiet_bi={'ten': 'Trình duyệt', 'loai': 'khac'})
    monkeypatch.setattr(GM, 'TIMEOUT_SECONDS', 0.01)               # quá hạn chắc chắn: tiến trình con không nạp xong Python trong 10 ms (0,3 s từng kịp xong trên runner nhanh — Kiểm #787)
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/nhap-don/anh', headers=nv, data={'don_id': '1', 'loai': 'truoc'},
                       files={'tep': ('the.pdf', _pdf_trang(3000), 'application/pdf')})
    assert r.status_code == 422 and r.json()['ma'] == GM.TIMEOUT_CODE and r.json()['truong'] == 'tep'
    assert r.json()['loi'] == GM.TIMEOUT_MESSAGE.format(seconds=0.01)
    monkeypatch.setattr(GM, 'TIMEOUT_SECONDS', 30)                 # PDF 3000 trang: chỉ dựng trang đầu nên qua (trước 28/11/2026: hàng phút)
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/nhap-don/anh', headers=nv, data={'don_id': '1', 'loai': 'truoc'},
                       files={'tep': ('the.pdf', _pdf_trang(3000), 'application/pdf')})
    assert r.status_code == 404 and r.json()['ma'] == 'khong_co'          # ảnh đã dựng; đơn đang mở '1' không có
    monkeypatch.setattr(GM, 'MEMORY_LIMIT_BYTES', 250 * 1024 * 1024)
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/nhap-don/phieu-ke-thua/doc', headers=nv,
                       files={'tep': ('phieu.pdf', _pdf_trang(10, (14400, 14400)), 'application/pdf')})
    assert r.status_code == 413 and r.json()['ma'] == GM.MEMORY_CODE and r.json()['loi'] == GM.MEMORY_MESSAGE
    # đủ MAX_CONCURRENT tiến trình con đang chạy (giữ hết chỗ) → 503 qua_tai + Retry-After, không bật thêm tiến trình
    monkeypatch.setattr(GM, 'WAIT_SECONDS', 0.2)
    for _ in range(GM.MAX_CONCURRENT):
        assert GM._SLOTS.acquire(timeout=5)
    try:
        for duong, kw in ((f'/api/v1/dia-ban/{dia_ban.id}/nhap-don/anh', {'data': {'don_id': '1', 'loai': 'truoc'},
                                                                          'files': {'tep': ('the.pdf', _pdf_trang(1), 'application/pdf')}}),
                          (f'/api/v1/dia-ban/{dia_ban.id}/nhap-don/phieu-ke-thua/doc',
                           {'files': {'tep': ('phieu.pdf', _pdf_trang(1), 'application/pdf')}})):
            r = may_khach.post(duong, headers=nv, **kw)
            assert r.status_code == 503 and r.json()['ma'] == 'qua_tai' and r.headers['retry-after'] == '3', r.text
    finally:
        for _ in range(GM.MAX_CONCURRENT):
            GM._SLOTS.release()
