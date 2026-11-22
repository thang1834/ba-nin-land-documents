"""Bản web (GĐ9-1, docs/ban-web.md): giao diện ở /lam-viec/ (trung_tam/routers/web.py), cấu hình đăng nhập web, thiết bị loại `web`
(phiên 7 ngày tính từ lần dùng cuối), nút Mở bản web của trang đầu. Giới hạn đăng nhập (429) + trần thân yêu cầu (413) là của trung_tam/bao_mat.py (GĐ9-4)."""

import dataclasses
from datetime import datetime, timedelta, timezone

import pytest

INDEX = '<!doctype html><html><head><base href="/"><script type="module" src="./assets/a.js"></script></head><body></body></html>'
WEB_ID = '957-web.apps.googleusercontent.com'


@pytest.fixture
def ban_dung(app_thu, goc_may_chu):
    """Bản dựng giả của ui/web (dist) + một tệp bí mật NGOÀI thư mục bản dựng → thư mục dist."""
    dist = goc_may_chu / 'dist'
    (dist / 'assets').mkdir(parents=True)
    (dist / 'index.html').write_text(INDEX, encoding='utf-8')
    (dist / 'assets' / 'a.js').write_text('console.log(1)', encoding='utf-8')
    (dist / 'favicon.svg').write_text('<svg/>', encoding='utf-8')
    (goc_may_chu / 'bi_mat.txt').write_text('BI MAT', encoding='utf-8')
    app_thu.state.cau_hinh = dataclasses.replace(app_thu.state.cau_hinh, web_dist=str(dist), google_web_client_id=WEB_ID)
    return dist


def test_vao_lam_viec_chuyen_sang_co_gach_cuoi(may_khach, ban_dung):
    r = may_khach.get('/lam-viec', follow_redirects=False)
    assert r.status_code == 307 and r.headers['location'] == '/lam-viec/'


@pytest.mark.parametrize('duong', ['/lam-viec/', '/lam-viec/index.html', '/lam-viec/ra_soat_ocr', '/lam-viec/quan_tri/tt_nguoi'])
def test_trang_va_duong_cua_router_tra_index_doi_base(may_khach, ban_dung, duong):
    r = may_khach.get(duong)
    assert r.status_code == 200 and r.headers['content-type'].startswith('text/html')
    assert '<base href="/lam-viec/">' in r.text and '<base href="/">' not in r.text
    csp = r.headers['content-security-policy']
    assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp and 'https://accounts.google.com/gsi/client' in csp
    assert r.headers['cache-control'] == 'no-cache' and r.headers['x-content-type-options'] == 'nosniff'


def test_tep_tinh_va_bo_dem(may_khach, ban_dung):
    r = may_khach.get('/lam-viec/assets/a.js')
    assert r.status_code == 200 and r.text == 'console.log(1)' and 'immutable' in r.headers['cache-control']
    r = may_khach.get('/lam-viec/favicon.svg')
    assert r.status_code == 200 and r.headers['cache-control'] == 'no-cache'
    for duong in ('/lam-viec/assets/khong.js', '/lam-viec/khong.png'):
        r = may_khach.get(duong)
        assert r.status_code == 404 and r.json()['ma'] == 'khong_co', duong


@pytest.mark.parametrize('duong', ['/lam-viec/..%2Fbi_mat.txt', '/lam-viec/%2e%2e/bi_mat.txt', '/lam-viec/assets/..%2F..%2Fbi_mat.txt',
                                   '/lam-viec/%2Fetc%2Fpasswd'])
def test_khong_ra_ngoai_thu_muc_ban_dung(may_khach, ban_dung, duong):
    r = may_khach.get(duong)
    assert 'BI MAT' not in r.text and 'root:' not in r.text
    assert r.status_code in (200, 404)                     # 200 = trang (đường của router), không phải tệp


def test_chua_co_ban_dung_hay_ban_dung_cu_thi_404(app_thu, may_khach, ban_dung):
    (ban_dung / 'index.html').write_text('<html><head></head></html>', encoding='utf-8')        # bản dựng base '/' cũ
    r = may_khach.get('/lam-viec/')
    assert r.status_code == 404 and r.json()['ma'] == 'khong_co'
    app_thu.state.cau_hinh = dataclasses.replace(app_thu.state.cau_hinh, web_dist=str(ban_dung / 'khong_co'))
    r = may_khach.get('/lam-viec/ra_soat_ocr')
    assert r.status_code == 404 and r.json() == {'loi': 'Bản web chưa có trên máy chủ này.', 'ma': 'khong_co'}


def test_cau_hinh_web_va_nut_trang_dau(app_thu, may_khach, ban_dung):
    assert may_khach.get('/api/v1/web/cau-hinh').json() == {'google_client_id': WEB_ID}
    trang = may_khach.get('/').text
    assert 'href="/lam-viec/"' in trang
    assert 'làm ngay trên trình duyệt' in trang and '<b>App Windows</b>' in trang and '<b>Bá Nin Quét</b>' in trang   # mục dùng cái nào
    app_thu.state.cau_hinh = dataclasses.replace(app_thu.state.cau_hinh, google_web_client_id='')
    assert may_khach.get('/api/v1/web/cau-hinh').json() == {'google_client_id': ''}
    trang = may_khach.get('/').text
    assert 'href="/lam-viec/"' not in trang and 'Sắp có' in trang
    assert 'làm ngay trên trình duyệt' not in trang and '<b>App Windows</b>' in trang and '$' not in trang  # chưa có bản web: bỏ dòng đó


def test_cau_hinh_tu_moi_truong_nhan_client_web(monkeypatch):
    from trung_tam.cau_hinh import CauHinh
    monkeypatch.setenv('TRUNG_TAM_DB_URL', 'postgresql+psycopg://x@y/z')
    monkeypatch.setenv('TRUNG_TAM_GOOGLE_CLIENT_IDS', 'desktop-id')
    monkeypatch.setenv('TRUNG_TAM_GOOGLE_WEB_CLIENT_ID', WEB_ID)
    monkeypatch.setenv('TRUNG_TAM_WEB_GOC', 'https://banin.id.vn/')
    ch = CauHinh.tu_moi_truong()
    assert ch.google_web_client_id == WEB_ID and ch.google_client_ids == ('desktop-id', WEB_ID) and ch.han_phien_web_gio == 168
    assert ch.web_goc == 'https://banin.id.vn'


def test_dang_nhap_web_phien_7_ngay_tu_gia_han(phien, may_khach, vao):
    """Phiên web hạn 7 ngày tính từ lần dùng cuối (19/11/2026, người dùng: "Nhớ máy, 7 ngày tự gia hạn"): dùng thì hạn đẩy ra lại đủ
    7 ngày, ghi tối đa một lần mỗi giờ; phiên app không gia hạn theo lần dùng."""
    from sqlalchemy import text

    from trung_tam import mo_hinh as M
    h_web = vao('a@gmail.com', thiet_bi={'ten': 'Trình duyệt', 'loai': 'web'})
    h_app = vao('a@gmail.com')

    def con(loai):
        phien.expire_all()
        tb = phien.query(M.ThietBi).filter_by(loai=loai).one()
        return phien.query(M.PhienDangNhap).filter_by(thiet_bi_id=tb.id).one().het_han_luc - datetime.now(timezone.utc)

    def dat_con(loai, gio):
        phien.execute(text("UPDATE phien_dang_nhap SET het_han_luc = now() + make_interval(mins => :p) WHERE thiet_bi_id IN "
                           "(SELECT id FROM thiet_bi WHERE loai = :l)"), {'p': int(gio * 60), 'l': loai})
        phien.commit()

    assert timedelta(days=7) - timedelta(minutes=1) < con('web') <= timedelta(days=7, minutes=1)
    dat_con('web', 2)                                                       # bỏ máy gần 7 ngày, còn 2 giờ
    assert may_khach.get('/api/v1/toi', headers=h_web).status_code == 200
    assert con('web') > timedelta(days=7) - timedelta(minutes=1)           # dùng lại → đủ 7 ngày
    dat_con('web', 168 - 0.5)                                               # vừa gia hạn chưa tới một giờ: không ghi lại
    may_khach.get('/api/v1/toi', headers=h_web)
    assert con('web') < timedelta(days=7) - timedelta(minutes=20)
    dat_con('windows', 2)
    assert may_khach.get('/api/v1/toi', headers=h_app).status_code == 200
    assert con('windows') < timedelta(hours=2, minutes=1)                  # app: hạn tính từ lúc đăng nhập, không gia hạn



def test_ten_cua_app_chuyen_sang_ten_cua_ban_web(app_thu, may_khach, ban_dung):
    """Đặt TRUNG_TAM_WEB_GOC (https://banin.id.vn): mở / hay /lam-viec/… bằng tên khác của cùng máy chủ (app.banin.id.vn) → 307 sang tên
    của bản web, giữ đường dẫn + truy vấn; API và liên kết ghép /?ghep= không chuyển."""
    app_thu.state.cau_hinh = dataclasses.replace(app_thu.state.cau_hinh, web_goc='https://banin.id.vn')
    for duong, dich in (('/', 'https://banin.id.vn/'), ('/lam-viec', 'https://banin.id.vn/lam-viec'),
                        ('/lam-viec/ra_soat_ocr?a=1', 'https://banin.id.vn/lam-viec/ra_soat_ocr?a=1'),
                        ('/lam-viec/chup?ghep=ma-ghep', 'https://banin.id.vn/lam-viec/chup?ghep=ma-ghep')):
        r = may_khach.get(duong, follow_redirects=False)
        assert r.status_code == 307 and r.headers['location'] == dich, duong
    assert may_khach.get('/?ghep=ma-ghep', follow_redirects=False).status_code == 200
    assert may_khach.get('/api/v1/web/cau-hinh', follow_redirects=False).status_code == 200
    app_thu.state.cau_hinh = dataclasses.replace(app_thu.state.cau_hinh, web_goc='http://testserver')     # đang ở đúng tên
    assert may_khach.get('/', follow_redirects=False).status_code == 200
    r = may_khach.get('/lam-viec/', follow_redirects=False)
    assert r.status_code == 200 and '<base href="/lam-viec/">' in r.text
    r = may_khach.get('/lam-viec/chup?ghep=ma-ghep', follow_redirects=False)        # trang Chụp CCCD + ký: cùng index.html
    assert r.status_code == 200 and '<base href="/lam-viec/">' in r.text
    trang = may_khach.get('/').text
    assert trang.index('Vào làm việc') < trang.index('Tải app Windows')                              # nút chính lên đầu


def test_tep_cua_ban_truoc_van_tai_duoc(app_thu, may_khach, ban_dung, goc_may_chu):
    """Đưa bản mới lên: tab đang mở từ bản trước xin assets/* tên cũ → lấy ở bản dựng của bản trước (web_dist_cu), cache lâu như thường;
    chỉ assets/*, không ra ngoài thư mục assets của bản trước; bản trước không có tệp / không cấu hình → 404."""
    cu = goc_may_chu / 'cu_dist'
    (cu / 'assets').mkdir(parents=True)
    (cu / 'assets' / 'nhap_don-cu.js').write_text('console.log("cu")', encoding='utf-8')
    (cu / 'index.html').write_text('BAN CU', encoding='utf-8')
    (cu / 'bi_mat.txt').write_text('BI MAT CU', encoding='utf-8')
    app_thu.state.cau_hinh = dataclasses.replace(app_thu.state.cau_hinh, web_dist_cu=str(cu))
    r = may_khach.get('/lam-viec/assets/nhap_don-cu.js')
    assert r.status_code == 200 and r.text == 'console.log("cu")' and 'immutable' in r.headers['cache-control']
    assert may_khach.get('/lam-viec/assets/a.js').text == 'console.log(1)'                 # bản đang chạy vẫn đứng trước
    for duong in ('/lam-viec/assets/khong.js', '/lam-viec/assets/..%2Fbi_mat.txt'):
        r = may_khach.get(duong)
        assert r.status_code == 404 and 'BI MAT' not in r.text, duong
    assert 'BAN CU' not in may_khach.get('/lam-viec/assets/..%2Findex.html').text          # ra ngoài assets/ của bản trước: không lấy
    r = may_khach.get('/lam-viec/index.html')
    assert 'BAN CU' not in r.text                                                            # trang luôn là bản đang chạy
    app_thu.state.cau_hinh = dataclasses.replace(app_thu.state.cau_hinh, web_dist_cu='')
    assert may_khach.get('/lam-viec/assets/nhap_don-cu.js').status_code == 404


def test_ma_ban_web_o_trang_header_va_tuyen_ban(app_thu, may_khach, ban_dung):
    """Báo có bản mới (18/11/2026): mã bản dựng (12 ký tự đầu dau_nguon.txt; không có thì băm index.html) ở thẻ meta của index.html, header
    X-BaNin-Ban-Web của mọi trả lời /api/v1/* (cả trả lời lỗi) và GET /api/v1/web/ban; đưa bản dựng mới lên → mã mới ngay, không khởi
    động lại; chưa có bản dựng → không meta, không header, ban_web ''."""
    import hashlib
    import os

    ma_index = hashlib.sha256((ban_dung / 'index.html').read_bytes()).hexdigest()[:12]
    assert may_khach.get('/api/v1/web/ban').json() == {'ban_web': ma_index}
    (ban_dung / 'dau_nguon.txt').write_text('885618a2da8191df7547b260d75910d0\n', encoding='utf-8')
    r = may_khach.get('/lam-viec/ra_soat_ocr')
    assert '<base href="/lam-viec/"><meta name="banin-ban-web" content="885618a2da81">' in r.text
    r = may_khach.get('/api/v1/web/ban')
    assert r.json() == {'ban_web': '885618a2da81'} and r.headers['x-banin-ban-web'] == '885618a2da81'
    r = may_khach.get('/api/v1/toi')                                                        # chưa đăng nhập: 401 vẫn mang mã
    assert r.status_code == 401 and r.headers['x-banin-ban-web'] == '885618a2da81'
    assert 'x-banin-ban-web' not in may_khach.get('/lam-viec/assets/a.js').headers           # chỉ /api/v1/*

    tep = ban_dung / 'dau_nguon.txt'                                                        # đưa bản mới lên (thời điểm sửa đổi)
    tep.write_text('aaaabbbbcccc1111\n', encoding='utf-8')
    os.utime(tep, ns=(tep.stat().st_atime_ns, tep.stat().st_mtime_ns + 1_000_000_000))
    assert may_khach.get('/api/v1/web/cau-hinh').headers['x-banin-ban-web'] == 'aaaabbbbcccc'
    tep.write_text('<script>"\n', encoding='utf-8')                                        # dấu lạ: không đưa vào HTML / header
    os.utime(tep, ns=(tep.stat().st_atime_ns, tep.stat().st_mtime_ns + 2_000_000_000))
    assert may_khach.get('/api/v1/web/ban').json() == {'ban_web': ma_index}

    app_thu.state.cau_hinh = dataclasses.replace(app_thu.state.cau_hinh, web_dist=str(ban_dung / 'khong_co'))
    r = may_khach.get('/api/v1/web/ban')
    assert r.json() == {'ban_web': ''} and 'x-banin-ban-web' not in r.headers
