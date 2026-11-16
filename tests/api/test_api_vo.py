"""Vỏ máy chủ giao diện mới: ranh giới, lỗi, khởi động, danh sách trang (02-ha-tang.md D.1–D.2, D.28–D.30, D.72, D.90–D.91)."""

import re
import threading
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
GOC = 'http://127.0.0.1:8502'
H = {'X-GTDD': '1'}


def _them_tuyen(app, path, ham, methods=('GET',)):
    """Tuyến thử chèn lên đầu (trước tuyến bắt mọi /api/* trả 404)."""
    app.router.routes.insert(0, APIRoute(path, ham, methods=list(methods)))


def _sach(than):
    """Phản hồi lỗi không lộ code (02 D.72)."""
    s = str(than)
    return 'Traceback' not in s and '.py' not in s and 'detail' not in s and not re.search(r'\b[A-Z]\w+(Error|Exception|Exit)\b', s)


# ------------------------------------------------------------------------------------------------ hệ thống
def test_suc_khoe_va_khoi_dong_khong_cham_kho(may, dv):
    r = may.get('/api/he-thong/suc-khoe')
    assert r.status_code == 200 and r.json()['ok'] and r.json()['ung_dung'] == 'gtdd-giao-dien'
    assert r.json()['thu_muc'] == str(dv.root)          # app Bá Nin so với thư mục đã chọn
    d = may.get('/api/he-thong/khoi-dong').json()
    import config
    assert d['che_do_kho'] == 'local' and d['ban_phat_hanh'] is config.BAN_PHAT_HANH and d['ma_ban'] and d['ma_ban'] != 'chua_dung'
    # Báo cáo ngày là tab của Tiến độ. Trang Quản trị (quan_tri — 13/11/2026 gộp Quản trị địa bàn + Quản trị kho, nhóm Kho Drive do giao
    # diện hiện theo che_do_kho) chỉ ở bản không đóng gói (12/11/2026: "trang này quản trị viên dùng, đóng gói cho user không bao giờ gửi
    # kèm"), miễn cổng địa bàn
    quan_tri = [] if config.BAN_PHAT_HANH else ['Quản trị']
    assert [t['tieu_de'] for t in d['trang']] == ['Tiến độ', 'Chạy bước Excel', 'Sổ theo dõi', 'Bản đồ',
                                                    'Nhập đơn đăng ký', 'Tiếp nhận hồ sơ', 'Đổi tên theo mã GCN', 'Chạy bước OCR',
                                                    'Rà soát OCR', *quan_tri, 'Hỏi đáp']
    if quan_tri:
        qt = next(t for t in d['trang'] if t['ma'] == 'quan_tri')
        assert qt['can_dia_ban'] is False and qt['duong_dan'] == '/quan_tri'
    assert [t['duong_dan'] for t in d['trang']][:3] == ['/tien_do', '/', '/so_theo_doi']
    hd = next(t for t in d['trang'] if t['ma'] == 'huong_dan')
    assert hd['duong_dan'] == '/huong_dan' and not hd['can_dia_ban'] and not hd['can_kho']


@pytest.mark.ma_nguon
def test_bieu_tuong_trang_deu_dong_goi_san_o_spa(may):
    """Mọi biểu tượng máy chủ trả có trong ui/web/src/bieu-tuong.ts (đóng gói sẵn, chạy không mạng — 02 D.90); không emoji."""
    ts = (ROOT / 'ui' / 'web' / 'src' / 'bieu-tuong.ts').read_text(encoding='utf-8')
    co = set(re.findall(r'^\s+(\w+): \'material-symbols-light:', ts, re.M))
    for t in may.get('/api/he-thong/khoi-dong').json()['trang']:
        assert t['bieu_tuong'] in co, t


def test_ban_mot_trang_va_ban_phat_hanh(dia_ban_tam, monkeypatch):
    import config
    from api import trang
    monkeypatch.setattr(config, 'CHI_RA_SOAT', True)
    assert trang.ds_trang(False) == [{**trang.ds_trang(False)[0], 'ma': 'ra_soat_ocr', 'duong_dan': '/', 'mac_dinh': True}]
    assert trang.module_duoc_gan('ra_soat_ocr') and not trang.module_duoc_gan('tien_do_bao_cao_ngay') and trang.module_duoc_gan('viec')
    monkeypatch.setattr(config, 'CHI_RA_SOAT', False)
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    assert not {'quan_tri', 'quan_tri_kho', 'quan_tri_dia_ban'} & {t['ma'] for t in trang.ds_trang(True)}     # thanh bên không liệt kê
    # 16/11/2026: gói có router quản trị (chặn theo đăng nhập — api/quyen_quan_tri.py), trừ Đóng gói
    assert trang.module_duoc_gan('quan_tri_kho') and trang.module_duoc_gan('quan_tri_dia_ban') and trang.module_duoc_gan('quan_tri_ban_do')
    assert not trang.module_duoc_gan('quan_tri_dong_goi') and trang.module_duoc_gan('ngu_canh') and trang.module_duoc_gan('ban_do')
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', False)
    assert trang.module_duoc_gan('quan_tri_ban_do')
    assert [t['ma'] for t in trang.ds_trang(True) if t['ma'].startswith('quan_tri')] == ['quan_tri']       # một trang cho cả hai phần
    assert [t['ma'] for t in trang.ds_trang(False) if t['ma'].startswith('quan_tri')] == ['quan_tri']
    assert trang.module_duoc_gan('quan_tri_dia_ban') and trang.module_duoc_gan('quan_tri_kho')                 # mã trang là tiền tố của hai router


def test_ban_phat_hanh_tuyen_quan_tri_chi_cho_quan_tri_vien(dia_ban_tam, web_gia, runner_tam, monkeypatch):
    """12/11/2026 bản đóng gói không gắn router quản trị; 16/11/2026 (người dùng: "Đăng nhập tài khoản admin thì hiển thị phần admin")
    gói gắn router quản trị địa bàn / bản đồ / kho nhưng chỉ phiên quản trị viên máy chủ trung tâm dùng được: không phiên → 401, nhân
    viên → 403 (không tạo được địa bàn, không sửa thôn / mã xã, không tải / đọc .dgn); Đóng gói và đường dẫn cũ /api/ban-do/… → 404;
    chọn địa bàn / thôn (ngu_canh), xem bản đồ vẫn có; thanh bên không liệt kê trang Quản trị."""
    import config
    from api import quyen_quan_tri as QQ
    from api.ung_dung import tao_ung_dung
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    monkeypatch.setattr(QQ, 'hoi_vai', lambda phien, goc=None: 'nhan_vien')
    monkeypatch.setattr(QQ, '_nho', {})
    app = tao_ung_dung(root=config.DATA_ROOT, root_mau=config.MAU_ROOT, web_dist=web_gia, cong=8502, runner=runner_tam)
    c = TestClient(app, base_url=GOC, headers={**H, 'Origin': GOC})
    assert 'quan_tri' not in [t['ma'] for t in c.get('/api/he-thong/khoi-dong').json()['trang']]
    for phuong_thuc, url in (('post', '/api/quan-tri-dia-ban/tao'), ('post', '/api/quan-tri-dia-ban/kiem-ten'),
                             ('put', '/api/quan-tri-dia-ban/xa'), ('put', '/api/quan-tri-dia-ban/thon'),
                             ('get', '/api/quan-tri-dia-ban/quy-doi-to'), ('get', '/api/quan-tri-dia-ban/thon'),
                             ('post', '/api/quan-tri-dia-ban/tinh'), ('get', '/api/quan-tri-dia-ban/thon-moi-xa'),
                             ('post', '/api/quan-tri-ban-do/bo'), ('put', '/api/quan-tri-ban-do/bo-chinh'), ('post', '/api/quan-tri-ban-do/doc'),
                             ('post', '/api/quan-tri-ban-do/tai-len'), ('get', '/api/quan-tri-ban-do/bo/file'),
                             ('post', '/api/quan-tri-ban-do/chuyen-bo-phang')):
        kw = {} if phuong_thuc == 'get' else {'json': {}}
        r = getattr(c, phuong_thuc)(url, **kw)
        assert r.status_code == 401 and r.json()['ma'] == 'can_dang_nhap_quan_tri', url
        r = getattr(c, phuong_thuc)(url, headers={QQ.HEADER: 'phien-nhan-vien'}, **kw)
        assert r.status_code == 403 and r.json()['ma'] == 'khong_phai_quan_tri', url
    assert not (config.DATA_ROOT / 'data' / 't' / 'q').exists()
    for phuong_thuc, url in (('get', '/api/quan-tri-dong-goi'), ('post', '/api/ban-do/bo'), ('post', '/api/ban-do/doc'),
                             ('post', '/api/ban-do/tai-len'), ('post', '/api/ban-do/chuyen-bo-phang')):
        r = getattr(c, phuong_thuc)(url, **({} if phuong_thuc == 'get' else {'json': {}}))
        assert r.status_code == 404 and r.json()['ma'] == 'khong_co', url
    assert c.get('/api/dia-ban/danh-sach').status_code == 200 and c.get('/api/thon/danh-sach').status_code == 200
    assert c.put('/api/luong-excel/da-lam', json={}).status_code != 404          # danh sách đã làm khai ở Bước 1 — có ở gói (13/11/2026)
    assert c.get('/api/ban-do/tong-quan').status_code != 404


def test_app_mot_trang_khong_gan_router_trang_khac(dia_ban_tam, web_gia, runner_tam, monkeypatch):
    import config
    from api.ung_dung import tao_ung_dung
    monkeypatch.setattr(config, 'CHI_DOI_TEN', True)
    app = tao_ung_dung(root=config.DATA_ROOT, root_mau=config.MAU_ROOT, web_dist=web_gia, cong=8502, runner=runner_tam)
    c = TestClient(app, base_url=GOC)
    assert c.get('/api/bao-cao-ngay/trang-thai').json()['ma'] == 'khong_co'        # gọi thẳng URL cũng không có (02 D.37)
    assert [t['ma'] for t in c.get('/api/he-thong/khoi-dong').json()['trang']] == ['doi_ten_gcn']


def test_root_phai_la_config_data_root(dia_ban_tam, tmp_path, web_gia, runner_tam):
    from api.ung_dung import tao_ung_dung
    with pytest.raises(RuntimeError, match='DATA_ROOT'):
        tao_ung_dung(root=tmp_path / 'khac', root_mau=dia_ban_tam.MAU_ROOT, web_dist=web_gia, runner=runner_tam)


# ------------------------------------------------------------------------------------------------ ranh giới
def test_host_sai_bi_tu_choi_moi_yeu_cau(app_api):
    c = TestClient(app_api, base_url=GOC)
    for url in ('/api/he-thong/suc-khoe', '/', '/assets/index-abc123.js'):
        r = c.get(url, headers={'Host': 'gtdd.evil.example:8502'})
        assert r.status_code == 403 and r.json()['ma'] == 'ranh_gioi'
    assert c.get('/api/he-thong/suc-khoe', headers={'Host': '127.0.0.1:9999'}).status_code == 403     # sai cổng
    assert c.get('/api/he-thong/suc-khoe', headers={'Host': 'localhost:8502'}).status_code == 200


def test_yeu_cau_ghi_can_x_gtdd_va_cung_nguon(app_api):
    c = TestClient(app_api, base_url=GOC)
    url = '/api/ngu-canh/tu-chon'
    assert c.post(url).status_code == 403                                                   # thiếu X-GTDD
    assert c.post(url, headers={**H, 'Origin': 'https://evil.example'}).status_code == 403
    assert c.post(url, headers={**H, 'Origin': 'null'}).status_code == 403
    assert c.post(url, headers={**H, 'Sec-Fetch-Site': 'same-site'}).status_code == 403     # cổng khác cùng máy vẫn là same-site
    assert c.post(url, headers={**H, 'Sec-Fetch-Site': 'cross-site'}).status_code == 403
    assert c.post(url, headers={**H, 'Origin': GOC, 'Sec-Fetch-Site': 'same-origin'}).status_code == 200
    assert c.post(url, headers={**H, 'Origin': 'http://localhost:8502'}).status_code == 200
    assert c.post(url, headers={**H, 'Origin': 'http://127.0.0.1:5173'}).status_code == 403  # máy chủ dev Vite chỉ khi --dev


def test_get_api_tu_trang_khac_bi_tu_choi(app_api):
    c = TestClient(app_api, base_url=GOC)
    assert c.get('/api/ngu-canh', headers={'Sec-Fetch-Site': 'cross-site'}).status_code == 403
    assert c.get('/api/ngu-canh', headers={'Sec-Fetch-Site': 'same-origin'}).status_code == 200
    assert c.get('/api/ngu-canh', headers={'Sec-Fetch-Site': 'none'}).status_code == 200      # gõ thẳng địa chỉ


def test_gioi_han_than(app_api):
    c = TestClient(app_api, base_url=GOC)
    r = c.put('/api/dia-ban/dang-chon', headers={**H, 'Content-Type': 'application/json'}, content=b'{"dia_ban":"' + b'x' * (3 << 20) + b'"}')
    assert r.status_code == 413 and r.json()['ma'] == 'qua_lon'

    def khuc():                                                      # thân gửi từng khúc, không Content-Length
        for _ in range(40):
            yield b'x' * (100 * 1024)
    r = c.put('/api/dia-ban/dang-chon', headers={**H, 'Content-Type': 'application/json'}, content=khuc())
    assert r.status_code == 413 and r.json()['ma'] == 'qua_lon'


def test_header_cache_va_an_toan(may):
    r = may.get('/api/ngu-canh')
    assert r.headers['cache-control'] == 'no-store' and r.headers['x-content-type-options'] == 'nosniff'
    assert r.headers['referrer-policy'] == 'no-referrer' and r.headers['x-gtdd-ma-ban']
    r = may.c.get('/so_theo_doi', headers={'Accept': 'text/html'})          # url cũ của trang → index.html của SPA (F5 ở trang sâu)
    assert r.status_code == 200 and '<div id="app">' in r.text and r.headers['cache-control'] == 'no-store'
    r = may.c.get('/assets/index-abc123.js')
    assert r.status_code == 200 and 'immutable' in r.headers['cache-control'] and r.headers['content-type'].startswith('text/javascript')
    assert may.c.get('/assets/khong-co.js').status_code == 404
    assert may.c.get('/docs').status_code != 200 or 'swagger' not in may.c.get('/docs').text.lower()
    assert may.c.get('/openapi.json', headers={'Accept': 'application/json'}).status_code == 404


def test_api_sai_tra_json_khong_nuot_vao_index(may):
    for url in ('/api/khong-co', '/api/he-thong/khong-co'):
        r = may.c.get(url, headers={'Accept': 'text/html'})
        assert r.status_code == 404 and r.json() == {'loi': 'Không có địa chỉ này trên máy chủ giao diện.', 'ma': 'khong_co'}
    r = may.c.delete('/api/he-thong/suc-khoe', headers=H)
    assert r.status_code == 405 and r.json()['ma'] == 'sai_phuong_thuc'
    r = may.put('/api/dia-ban/dang-chon', json={'sai': 1})
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai' and r.json()['truong'] == ['dia_ban']


# ------------------------------------------------------------------------------------------------ lỗi
def test_loi_cua_loi_thanh_json_va_may_chu_song(app_api, may):
    """SystemExit của lõi (`def` lẫn `async def`) → 422 {loi, ma}, yêu cầu kế vẫn trả lời (02 D.1–D.2); lỗi khác theo loại."""
    def se():
        raise SystemExit('✗ Bảng rà soát hỏng: thiếu sheet RA_SOAT — chạy lại Bước 4')

    async def se_async():
        raise SystemExit('✗ Chưa có phiên nào')

    def loi_la():
        raise KeyError('cot_khong_co')

    def gia_tri():
        raise ValueError('Mã phiên không hợp lệ')

    def zip_hong():
        raise zipfile.BadZipFile('File is not a zip file')

    def dang_mo():
        raise PermissionError(13, 'Permission denied', 'C:\\x\\THEO_DOI_GCN.xlsx')

    for p, h in (('/api/thu/se', se), ('/api/thu/se-async', se_async), ('/api/thu/loi-la', loi_la), ('/api/thu/gia-tri', gia_tri),
                 ('/api/thu/zip', zip_hong), ('/api/thu/dang-mo', dang_mo)):
        _them_tuyen(app_api, p, h)
    r = may.get('/api/thu/se')
    assert r.status_code == 422 and r.json() == {'loi': 'Bảng rà soát hỏng: thiếu sheet RA_SOAT — chạy lại Bước 4', 'ma': 'loi_nghiep_vu'}
    assert may.get('/api/thu/se-async').json()['ma'] == 'loi_nghiep_vu'
    r = may.get('/api/thu/loi-la')
    assert r.status_code == 500 and r.json()['ma'] == 'loi_chuong_trinh' and r.json()['loi'].startswith('lỗi chương trình')
    assert may.get('/api/thu/gia-tri').json() == {'loi': 'Mã phiên không hợp lệ', 'ma': 'du_lieu_sai'}
    assert may.get('/api/thu/zip').json()['ma'] == 'file_hong'
    r = may.get('/api/thu/dang-mo')
    assert r.status_code == 423 and r.json()['ma'] == 'file_dang_mo' and 'THEO_DOI_GCN.xlsx' in r.json()['loi']
    for p in ('/api/thu/se', '/api/thu/loi-la', '/api/thu/zip', '/api/thu/dang-mo'):
        assert _sach(may.get(p).json()), p
    assert may.get('/api/he-thong/suc-khoe').status_code == 200


def test_loi_la_co_ma_loi_va_khoi_log(app_api, may, capsys):
    """Lỗi không lường trước: câu ra trình duyệt kết bằng mã lỗi; loi_giao_dien.log có đúng mã đó kèm giờ, phương thức + MẪU đường dẫn
    của tuyến (không tham số thật, không chuỗi truy vấn) và traceback đầy đủ — kể cả nhánh OSError và câu chung của ValueError chữ Anh.
    Lỗi lường trước (câu tiếng Việt của lõi, 404) không có mã, không ghi log."""
    import config
    from core import thong_bao

    def loi_la(ma: str):
        raise KeyError('cot_khong_co')

    def loi_dia():
        raise OSError(5, 'Input/output error')

    def chu_anh():
        raise ValueError('invalid literal for int() with base 10')

    def gia_tri():
        raise ValueError('Mã phiên không hợp lệ')

    _them_tuyen(app_api, '/api/thu/ho-so/{ma}', loi_la, methods=('POST',))
    for p, h in (('/api/thu/loi-dia', loi_dia), ('/api/thu/chu-anh', chu_anh), ('/api/thu/gia-tri', gia_tri)):
        _them_tuyen(app_api, p, h)
    tep = config.HE_THONG_LOG_UI / 'loi_giao_dien.log'
    assert not tep.exists()
    assert 'ma_loi' not in may.get('/api/thu/gia-tri').json() and 'ma_loi' not in may.get('/api/khong-co').json()
    assert not tep.exists()

    r = may.post('/api/thu/ho-so/BK-123456?ten=Nguyen-Van-A')
    d = r.json()
    assert r.status_code == 500 and d['ma'] == 'loi_chuong_trinh' and re.fullmatch(r'[A-HJKMNP-Z2-9]{6}', d['ma_loi'])
    assert d['loi'] == f'{thong_bao.LOI_CHUNG} — mã lỗi {d["ma_loi"]}' and _sach(d)
    log = tep.read_text(encoding='utf-8')
    assert re.search(rf'^=== lỗi {d["ma_loi"]} · \d{{4}}-\d\d-\d\d \d\d:\d\d:\d\d · POST /api/thu/ho-so/{{ma}} ===$', log, re.M)
    assert 'Traceback (most recent call last)' in log and "KeyError: 'cot_khong_co'" in log and 'in loi_la' in log
    assert 'BK-123456' not in log and 'Nguyen-Van-A' not in log
    assert f'=== lỗi {d["ma_loi"]} ' in capsys.readouterr().err               # cửa sổ đen / khay.log cũng có khối này

    d2 = may.get('/api/thu/loi-dia').json()                                    # nhánh OSError: trước đây chỉ in repr
    d3 = may.get('/api/thu/chu-anh').json()                                    # 422 nhưng câu là câu chung → vẫn có mã
    assert d2['ma'] == 'loi_chuong_trinh' and d2['loi'].endswith(f'— mã lỗi {d2["ma_loi"]}')
    assert d3['ma'] == 'du_lieu_sai' and d3['loi'] == f'{thong_bao.LOI_CHUNG} — mã lỗi {d3["ma_loi"]}'
    assert len({d['ma_loi'], d2['ma_loi'], d3['ma_loi']}) == 3
    log = tep.read_text(encoding='utf-8')
    khoi2 = log.split(f'=== lỗi {d2["ma_loi"]} ')[1].split('=== lỗi ')[0]
    assert 'GET /api/thu/loi-dia ===' in khoi2 and 'Traceback' in khoi2 and 'in loi_dia' in khoi2 and 'OSError' in khoi2
    assert f'=== lỗi {d3["ma_loi"]} ' in log and 'in chu_anh' in log
    assert may.get('/api/he-thong/suc-khoe').status_code == 200


def test_log_loi_xoay_vong_va_an_gmail_url(dia_ban_tam, monkeypatch, capsys):
    """loi_giao_dien.log ghi nối; đầy thì xoay .1.log, .2.log, bản cũ nhất bỏ (tối đa LOG_SO_FILE file). Gmail và URL trong
    traceback đổi thành <gmail> / <url>. Không ghi được file vẫn trả mã (khối còn ở stderr)."""
    from api import loi as L

    def nem(cau):
        try:
            raise RuntimeError(cau)
        except RuntimeError as e:
            return e

    thu_muc = dia_ban_tam.HE_THONG_LOG_UI
    ma = L.ghi_loi_co_ma(nem('ai-do@gmail.com vào https://accounts.google.com/o?client_id=1&state=2 hỏng'), 'GET /api/x')
    log = (thu_muc / 'loi_giao_dien.log').read_text(encoding='utf-8')
    assert f'=== lỗi {ma} ' in log and '<gmail>' in log and '<url>' in log
    assert 'ai-do@gmail.com' not in log and 'client_id' not in log
    assert 'ai-do@gmail.com' not in capsys.readouterr().err

    monkeypatch.setattr(L, 'LOG_TOI_DA', 1500)
    ds = [L.ghi_loi_co_ma(nem('x' * 700), 'GET /api/x') for _ in range(12)]
    ten = sorted(f.name for f in thu_muc.glob('loi_giao_dien*'))
    assert ten == ['loi_giao_dien.1.log', 'loi_giao_dien.2.log', 'loi_giao_dien.log']
    assert all(f.stat().st_size <= 1500 for f in thu_muc.glob('loi_giao_dien*'))
    assert f'=== lỗi {ds[-1]} ' in (thu_muc / 'loi_giao_dien.log').read_text(encoding='utf-8')
    con = ''.join(f.read_text(encoding='utf-8') for f in thu_muc.glob('loi_giao_dien*'))
    assert f'=== lỗi {ds[0]} ' not in con and f'=== lỗi {ma} ' not in con      # bản cũ nhất đã bỏ

    monkeypatch.setattr(L, 'tep_log', lambda: thu_muc / 'loi_giao_dien.log' / 'khong_ghi_duoc.log')
    assert re.fullmatch(r'[A-HJKMNP-Z2-9]{6}', L.ghi_loi_co_ma(nem('y'), 'GET /api/x'))
    assert 'không ghi được loi_giao_dien.log' in capsys.readouterr().err


def test_systemexit_tren_uvicorn_that_khong_tat_may_chu(dia_ban_tam, web_gia, runner_tam):
    """Kiểm trên tiến trình uvicorn thật, cổng tạm (02 A.1: BaseHTTPMiddleware làm cả uvicorn thoát — lớp mới là ASGI thuần)."""
    import socket
    import urllib.error
    import urllib.request

    import uvicorn

    from api.ung_dung import tao_ung_dung
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    cong = s.getsockname()[1]
    s.close()
    app = tao_ung_dung(root=dia_ban_tam.DATA_ROOT, root_mau=dia_ban_tam.MAU_ROOT, web_dist=web_gia, cong=cong, runner=runner_tam)

    def se():
        raise SystemExit('✗ Chưa chọn địa bàn')
    _them_tuyen(app, '/api/thu/se', se)
    sv = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=cong, log_level='critical', ws='none', http='h11', loop='asyncio',
                                       lifespan='on', timeout_graceful_shutdown=1))
    t = threading.Thread(target=sv.run, daemon=True)
    t.start()
    try:
        for _ in range(100):
            if sv.started:
                break
            time.sleep(0.05)
        try:
            urllib.request.urlopen(f'http://127.0.0.1:{cong}/api/thu/se', timeout=5)
            assert False, 'phải 422'
        except urllib.error.HTTPError as e:
            assert e.code == 422 and b'loi_nghiep_vu' in e.read()
        time.sleep(0.3)
        assert not sv.should_exit and t.is_alive()
        with urllib.request.urlopen(f'http://127.0.0.1:{cong}/api/he-thong/suc-khoe', timeout=5) as r:
            assert r.status == 200
    finally:
        sv.should_exit = True
        t.join(5)


# ------------------------------------------------------------------------------------------------ khởi động
def test_kiem_khoi_dong(tmp_path):
    from api import khoi_dong as K
    assert K.kiem_bien_moi_truong({'GTDD_DIA_BAN': 'a/b'}) and K.kiem_bien_moi_truong({'GTDD_TDP': 'x'})
    assert not K.kiem_bien_moi_truong({'GTDD_DATA_ROOT': 'x'})
    assert not K.kiem_mot_tien_trinh()
    assert K.kiem_web(tmp_path)
    a, b = K.KhoaMotBan(tmp_path), K.KhoaMotBan(tmp_path)
    assert a.giu() == [] and b.giu() and 'máy chủ giao diện khác' in b.giu()[0]
    a.nha()
    assert b.giu() == []
    b.nha()


def test_kich_ban_chay_tu_choi_bien_moi_truong(tmp_path, monkeypatch):
    import subprocess
    import sys
    env = {k: v for k, v in __import__('os').environ.items() if k not in ('GTDD_TDP',)}
    env.update({'GTDD_DIA_BAN': 't/p', 'GTDD_DATA_ROOT': str(tmp_path), 'KHO_BACKEND': 'local', 'PYTHONUTF8': '1'})
    r = subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'scripts' / 'may_chu_giao_dien.py'), '--cong', '8599'],
                       env=env, capture_output=True, text=True, encoding='utf-8', timeout=60)
    assert r.returncode == 2 and 'GTDD_DIA_BAN' in r.stderr and not (tmp_path / 'data' / '_he_thong' / 'may_chu_giao_dien.lock').exists()


def test_router_tu_phat_hien_va_khoi_tao(dia_ban_tam, web_gia, runner_tam, monkeypatch):
    """Router tự phát hiện trong api/routers/ (phiên trang không sửa danh sách chung); module có khoi_tao(dv) được gọi một lần."""
    import types

    from fastapi import APIRouter

    import api.ung_dung as U
    assert {'he_thong', 'ngu_canh', 'viec', 'kho', 'tien_do_bao_cao_ngay'} <= set(U.module_router())
    goi = []
    mod = types.ModuleType('api.routers.thu_khoi_tao')
    mod.router = APIRouter(prefix='/api/thu-khoi-tao')
    mod.router.add_api_route('/x', lambda: {'ok': 1})
    mod.khoi_tao = goi.append
    monkeypatch.setitem(__import__('sys').modules, 'api.routers.thu_khoi_tao', mod)
    monkeypatch.setattr(U, 'module_router', lambda: ['he_thong', 'thu_khoi_tao'])
    app = U.tao_ung_dung(root=dia_ban_tam.DATA_ROOT, root_mau=dia_ban_tam.MAU_ROOT, web_dist=web_gia, cong=8502, runner=runner_tam)
    assert goi == [app.state.dv]
    assert TestClient(app, base_url=GOC).get('/api/thu-khoi-tao/x').json() == {'ok': 1}


def test_ban_khong_ocr_khong_trang_doi_ten(dia_ban_tam, web_gia, runner_tam, monkeypatch):
    """Bản không chạy OCR (dong_goi --khong-ocr): đủ trang trừ Đổi tên theo mã GCN (router không gắn), khoi-dong báo cờ khong_ocr."""
    import config
    from api.ung_dung import tao_ung_dung
    monkeypatch.setattr(config, 'KHONG_OCR', True)
    app = tao_ung_dung(root=config.DATA_ROOT, root_mau=config.MAU_ROOT, web_dist=web_gia, cong=8502, runner=runner_tam)
    c = TestClient(app, base_url=GOC)
    kd = c.get('/api/he-thong/khoi-dong').json()
    ma = [t['ma'] for t in kd['trang']]
    assert kd['khong_ocr'] is True and 'doi_ten_gcn' not in ma and {'luong_excel', 'luong_ocr', 'ra_soat_ocr', 'tiep_nhan'} <= set(ma)
    assert c.get('/api/doi-ten-gcn/trang-thai').json()['ma'] == 'khong_co'


# ---------------------------------------------------------------- nhắc Đọc bản đồ xong
def test_doc_ban_do_xong_nhac(dv, may, kich_ban):
    assert may.get('/api/vo/doc-ban-do').json() == {'co': False}
    dv.viec.chay('doc_ban_do', 'Đọc bản đồ', kich_ban('doc.py', 'print("xong")\n'), [], dia_ban='t/p')
    for _ in range(200):
        if not dv.viec.dang_chay():
            break
        threading.Event().wait(0.05)
    d = may.get('/api/vo/doc-ban-do').json()
    assert d['co'] and d['so_viec_xong'] == dv.viec.runner.finished_count() and d['cau'] and d['muc'] in ('success', 'warning')
