"""Kiểm khói đầu-cuối bằng trình duyệt (PC-6 a, 29/11/2026 — docs/ke-hoach-cai-thien.md): bản web dựng thật (ui/web/dist) mở trong
Chromium không giao diện, đi qua CỬA RUST (banin-may-chu) đứng trước máy chủ Python — đúng đường và đúng header của máy chủ thật (CSP,
COOP, CORP, Permissions-Policy, nosniff), vì một lỗi kiểu CSP chặn im lặng service worker (23/11/2026) chỉ lộ ra với header thật.
Dữ liệu giả trên CSDL thử (dựng như các test máy chủ: http_that, gia_lap — đăng nhập Google, in PDF là phần giả), không nối Drive /
Sheets, không gọi Google: mọi yêu cầu ra ngoài 127.0.0.1 bị chặn, thư viện nút Google (accounts.google.com/gsi/client) thay bằng bản giả
trả ID token `gia:<email>`. Mỗi kịch bản còn kiểm không có lỗi console / vi phạm CSP nào trên trang.

Chỉ chạy khi đặt BANIN_E2E=1 (cả bộ pytest thường bỏ qua — lý do "khác", không tính trần BANIN_TRAN_BO_QUA). Cần: CSDL thử
(TRUNG_TAM_DB_THU), nhị phân banin-may-chu (cargo build trong rust/ — hoặc BANIN_MAY_CHU_RUST), bản dựng ui/web/dist (npm run build trong
ui/web), thư viện playwright (requirements-e2e.txt) và Chromium của nó (một lần: python -m playwright install --only-shell chromium).
docs/bao-tri.md mục 3 ghi cách chạy. BANIN_E2E_CONG_TAC: dòng công tắc của cửa (BANIN_CUA_TAT, vd `so *` như máy chủ thật lúc đầu) —
không đặt = mặc định của cửa (tuyến đọc Rust trả lời, tuyến ghi về Python). BANIN_E2E_HIEN=1: mở cửa sổ trình duyệt để xem."""

import io
import os
import re
import time
from datetime import date
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from trung_tam import ban_do as BDT
from trung_tam import bao_mat
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam.cau_hinh import CauHinh
from trung_tam.quan_tri import nhap_ra_soat, nhap_so_theo_doi

from . import http_that
from .test_cua_rust import Cua, _nhi_phan
from .test_ra_soat import _dong as _dong_rs
from .test_theo_doi import _dong_so, _ghi_so

GOC = Path(__file__).resolve().parents[2]
DIST = GOC / 'ui' / 'web' / 'dist'
MA_DB, TINH, XA = 'tinh_t/xa_p', 'Tỉnh T', 'Xã P'
EMAIL = 'nv.thu@gmail.com'
PHIEN_RS = 'phien_e2e'
HAN_MS = 20_000
# Thư viện nút Google giả: initialize nhớ callback, renderButton vẽ một nút — bấm thì trả ID token giả (gia_lap.kiem_google nhận)
GSI_GIA = """window.google = { accounts: { id: {
  initialize(c) { window.__gsi = c },
  renderButton(el) { const b = document.createElement('button'); b.textContent = 'Đăng nhập bằng Google (giả)'; b.type = 'button';
    b.onclick = () => window.__gsi.callback({ credential: 'gia:%s' }); el.appendChild(b) },
} } }""" % EMAIL
# Mọi khung (cả khung srcdoc của bản xem trước đơn): ghi vi phạm CSP và lần gọi print() vào cửa sổ trên cùng
THEO_DOI = """(() => {
  const top_ = () => { try { return window.top } catch { return window } }
  document.addEventListener('securitypolicyviolation', e => {
    const t = top_(); (t.__csp = t.__csp || []).push(e.violatedDirective + ' ' + (e.blockedURI || '') + ' @' + location.href.slice(0, 80))
  })
  window.print = () => { const t = top_(); t.__so_lan_in = (t.__so_lan_in || 0) + 1 }
})()"""


# ------------------------------------------------------------------------------------------------------------ dữ liệu giả
def _jpeg(mau=(200, 200, 200), co=(1200, 900)):
    from PIL import Image
    b = io.BytesIO()
    Image.new('RGB', co, mau).save(b, 'JPEG', quality=85)
    return b.getvalue()


def _du_lieu(p):
    """Một địa bàn hai thôn, một nhân viên quyền sửa."""
    db = M.DiaBan(ma=MA_DB, ten_tinh=TINH, ten_xa=XA, ma_xa='01234')
    p.add(db)
    p.flush()
    p.add_all([M.Thon(dia_ban_id=db.id, ten='Thôn Một', thu_tu=1), M.Thon(dia_ban_id=db.id, ten='Thôn Hai', thu_tu=2)])
    nd = M.NguoiDung(email=EMAIL, ho_ten='Người Thử')
    p.add(nd)
    p.flush()
    p.add(M.QuyenDiaBan(nguoi_dung_id=nd.id, dia_ban_id=db.id, vai='sua'))
    return db.id


class May:
    pass


@pytest.fixture(scope='module')
def may(request, tmp_path_factory):
    """Máy chủ Python + cửa Rust (phục vụ ui/web/dist) trên CSDL thử có dữ liệu giả, và một Chromium.
    Bỏ qua ở fixture chứ không ở cấp module: file vẫn được thu (số test README đếm bằng --collect-only, đỏ khi có file bị bỏ lúc thu);
    xét BANIN_E2E trước khi xin CSDL thử để lượt thường không tính các ca này là thiếu CSDL."""
    if os.environ.get('BANIN_E2E', '') in ('', '0'):
        pytest.skip('kiểm đầu-cuối trình duyệt chỉ chạy khi đặt BANIN_E2E=1 (docs/bao-tri.md mục 3)')
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip('thiếu thư viện playwright (pip install -r requirements-e2e.txt -c constraints.txt)')
    engine_thu, url_thu = request.getfixturevalue('engine_thu'), request.getfixturevalue('url_thu')
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if not (DIST / 'index.html').is_file():
        pytest.skip('ui/web/dist trống — npm run build trong ui/web')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('dau_cuoi')
    m = May()
    m.cau_hinh = CauHinh(db_url=url_thu, google_web_client_id='thu-web', web_dist=str(DIST), web_dist_cu=str(DIST), kho_tep=str(tm / 'kho'))
    m.bien = {**http_that.bien_may_chu(m.cau_hinh, tm), 'BANIN_CUA_TAT': os.environ.get('BANIN_E2E_CONG_TAC', '')}
    ten = http_that.kiem_csdl_thu(url_thu)
    http_that.don_bang(engine_thu, ten)
    m.nha_may = sessionmaker(bind=engine_thu, expire_on_commit=False)
    cum = http_that.CumMayChu(tm)
    ds_cua, trinh = [], None
    try:
        with m.nha_may.begin() as p:
            m.db_id = _du_lieu(p)
        m.cong_py = cum.cong(m.cau_hinh)

        def bat_cua():
            c = Cua(m.cong_py, m.bien, tm / f'cua_{len(ds_cua)}.log')
            ds_cua.append(c)
            return c
        m.bat_cua, m.cua = bat_cua, bat_cua()
        m.goc = m.cua.goc
        m.api = httpx.Client(base_url=m.goc, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        r = m.api.post('/api/v1/dang-nhap/google', json={'id_token': f'gia:{EMAIL}', 'thiet_bi': {'ten': 'Máy thử', 'loai': 'web'}})
        assert r.status_code == 200, r.text
        m.phien = r.json()['phien']
        m.api.headers['Authorization'] = f'Bearer {m.phien}'
        m.pw = sync_playwright().start()
        trinh = m.pw.chromium.launch(headless=os.environ.get('BANIN_E2E_HIEN', '') in ('', '0'))
        m.trinh = trinh
        yield m
    finally:
        if trinh is not None:
            trinh.close()
            m.pw.stop()
        for c in ds_cua:
            c.dong()
        cum.dong()
        http_that.don_bang(engine_thu, ten)


class Trang:
    """Một thẻ trình duyệt mới (ngữ cảnh riêng: localStorage, Cache Storage, service worker riêng) và các lỗi nó gặp."""

    def __init__(self, may, phien=True, app=False, goc=None):
        self.goc = goc or may.goc
        self.ngu_canh = may.trinh.new_context(viewport={'width': 1600, 'height': 900}, locale='vi-VN', accept_downloads=True)
        self.ngu_canh.set_default_timeout(HAN_MS)
        self.loi, self.ra_ngoai = [], []
        self.ngu_canh.route(re.compile(r'^https?://(?!127\.0\.0\.1[:/])'), self._ngoai)
        self.ngu_canh.add_init_script(THEO_DOI)
        if app:                         # cửa sổ app Bá Nin: phiên do app trao (lệnh Tauri phien_trung_tam), các lệnh khác trả rỗng;
            # tên lệnh đã gọi ghi vào window.__lenh (bao_ban_do_ngoai_tuyen = đã lưu xong khung trang + bản đồ để mở khi mất mạng)
            self.ngu_canh.add_init_script("""window.__lenh = []; window.__TAURI_INTERNALS__ = { invoke: async (lenh) => (window.__lenh.push(lenh),
              lenh === 'phien_trung_tam' ? { may_chu: location.origin, phien: %r, ban: '' }
              : lenh === 'thong_tin_app' ? { ban: '0.9.0', may_chu: location.origin }
              : lenh === 'kiem_ban_moi' ? { app: { ban_moi: null, ghi_chu: '' } } : '') }""" % may.phien)
        elif phien:
            self.ngu_canh.add_init_script("""try { if (!localStorage.getItem('banin_web_phien')) {
              localStorage.setItem('banin_web_phien', %r); localStorage.setItem('banin_web_nguoi', %r) } } catch (e) {}""" % (may.phien, EMAIL))
        self.p = self.ngu_canh.new_page()
        self.p.on('console', lambda t: t.type == 'error' and self.loi.append('console: ' + t.text))
        self.p.on('pageerror', lambda e: self.loi.append(f'pageerror: {e}'))

    def _ngoai(self, route):
        u = route.request.url
        if u.startswith('https://accounts.google.com/gsi/client'):
            route.fulfill(status=200, content_type='text/javascript', body=GSI_GIA)
            return
        self.ra_ngoai.append(u)
        route.fulfill(status=204, body=b'')

    def mo(self, duong=''):
        self.p.goto(self.goc + '/lam-viec/' + duong)
        return self.p

    def kiem_sach(self, bo_qua=()):
        """Không lỗi console / lỗi chưa bắt / vi phạm CSP (bo_qua: mẫu regex của câu lỗi đã biết, có lý do ở nơi gọi)."""
        csp = self.p.evaluate('window.__csp || []')
        loi = [x for x in self.loi if not any(re.search(b, x) for b in bo_qua)]
        assert not csp, 'vi phạm CSP:\n  ' + '\n  '.join(csp)
        assert not loi, 'lỗi trên trang:\n  ' + '\n  '.join(loi)

    def dong(self):
        self.ngu_canh.close()


@pytest.fixture
def trang(may):
    ds = []

    def tao(**kw):
        t = Trang(may, **kw)
        ds.append(t)
        return t
    yield tao
    for t in ds:
        t.dong()


def _cho(dk, han=HAN_MS / 1000, nhip=0.2):
    """Chờ dk() đúng (Page.wait_for_function đánh giá chuỗi bằng eval — CSP thật của bản web chặn, nên hỏi bằng evaluate)."""
    het = time.monotonic() + han
    while not (kq := dk()):
        assert time.monotonic() < het, 'quá hạn chờ'
        time.sleep(nhip)
    return kq


# ------------------------------------------------------------------------------------------------------------ 1. header, đăng nhập
def test_trang_qua_cua_rust_mang_dung_header_that(may):
    r = http_that.goi('GET', may.goc + '/lam-viec/')
    h = r.headers
    assert r.status_code == 200 and h['x-banin-cua'] == 'rust'
    assert h['content-security-policy'] == bao_mat.CSP_WEB and h['permissions-policy'] == bao_mat.PERMISSIONS_WEB
    assert h['x-content-type-options'] == 'nosniff' and h['referrer-policy'] == 'same-origin'
    assert h['cross-origin-opener-policy'] == bao_mat.COOP and h['cross-origin-resource-policy'] == bao_mat.CORP


def test_dang_nhap_bang_nut_google(may, trang):
    t = trang(phien=False)
    p = t.mo()
    p.get_by_role('button', name='Đăng nhập bằng Google (giả)').click()
    _cho(lambda: p.evaluate("localStorage.getItem('banin_web_phien')"))   # wait_for_function dùng eval — CSP thật chặn
    p.get_by_text(EMAIL).first.wait_for(state='attached')                  # Gmail ở thanh bên (thu gọn)
    assert p.get_by_role('button', name='Đăng nhập bằng Google (giả)').count() == 0
    t.kiem_sach()


# ------------------------------------------------------------------------------------------------------------ 2. Tiếp nhận → chuyển
def _ho_so_du(api, db_id, ma):
    """Hồ sơ quét đủ qua API (như điện thoại gửi): 2 trang GCN, 2 trang GT, mã, Hoàn tất → id."""
    r = api.post(f'/api/v1/dia-ban/{db_id}/tiep-nhan', json={'thon': 'Thôn Một'})
    assert r.status_code == 201, r.text
    hs = r.json()['id']
    for i, loai in enumerate(('GCN', 'GCN', 'GT', 'GT')):
        r = api.post(f'/api/v1/tiep-nhan/{hs}/trang', data={'loai': loai, 'op': f'op-e2e-{hs}-{i}'},
                     files={'anh': ('t.jpg', _jpeg((200, 200, 200 - i)), 'image/jpeg')})
        assert r.status_code == 200, r.text
    assert api.put(f'/api/v1/tiep-nhan/{hs}/ma', json={'ma': ma}).status_code == 200
    assert api.post(f'/api/v1/tiep-nhan/{hs}/hoan-tat', json={}).status_code == 200
    return hs


def test_tiep_nhan_chuyen_vao_ocr(may, trang):
    hs = _ho_so_du(may.api, may.db_id, 'AB 11111111')
    t = trang()
    p = t.mo('tiep_nhan')
    p.get_by_role('button', name=re.compile(r'^Chuyển 1 hồ sơ vào OCR$')).click()
    p.get_by_role('dialog').get_by_role('button', name='Chuyển', exact=True).click()
    _cho(lambda: may.api.get(f'/api/v1/tiep-nhan/{hs}').json()['trang_thai'] == 'da_chuyen')
    assert [v['loai'] for v in may.api.get(f'/api/v1/dia-ban/{may.db_id}/viec').json()] == ['ocr']
    t.kiem_sach()


# ------------------------------------------------------------------------------------------------------------ 3. Rà soát OCR sửa ô, lưu
def test_ra_soat_sua_o_roi_luu(may, trang, tmp_path):
    goc = tmp_path / 'du_an'
    d = goc / 'data' / 'tinh_t' / 'xa_p' / 'dot' / PHIEN_RS
    d.mkdir(parents=True)
    _, review = RS.loi()
    review.write_review(d / 'ra_soat.xlsx', [_dong_rs('HS1#1', 'HS1', C='AB 400400', D=date(2003, 10, 6), H='NGUYỄN VĂN GIẢ', T='12', U='34')],
                        [], {'HS1': (1, 1)})
    with may.nha_may.begin() as p:
        assert nhap_ra_soat(p, MA_DB, PHIEN_RS, goc) == {'ra_soat.xlsx': 1}
        po = p.execute(select(M.PhienOcr.id).where(M.PhienOcr.ma == PHIEN_RS)).scalar_one()
    t = trang()
    p = t.mo(f'ra_soat_ocr?phien={PHIEN_RS}&bang=ra_soat.xlsx&dong=HS1%231')
    o = p.get_by_label('H · Họ và tên', exact=True)
    o.wait_for()
    assert o.input_value() == 'NGUYỄN VĂN GIẢ'
    o.fill('NGUYỄN VĂN SỬA')
    p.get_by_role('button', name='Lưu', exact=True).click()

    def dong():
        return next(x for x in may.api.get(f'/api/v1/phien-ocr/{po}/ra-soat').json()['dong'] if x['_id'] == 'HS1#1')
    _cho(lambda: dong()['phien_ban'] == 2)
    assert dong()['H'] == 'NGUYỄN VĂN SỬA'
    t.kiem_sach()


# ------------------------------------------------------------------------------------------------------------ 4. Sổ theo dõi sửa ô
def test_so_theo_doi_sua_o_roi_luu(may, trang, tmp_path):
    goc = tmp_path / 'du_an'
    _ghi_so(goc / 'data' / 'tinh_t' / 'xa_p' / 'theo_doi' / 'THEO_DOI_GCN.xlsx', [_dong_so('12_34', 'Nguyễn Văn Giả'), _dong_so('47_5', 'Trần Thị Giả')])
    with may.nha_may.begin() as p:
        nhap_so_theo_doi(p, MA_DB, goc)
    t = trang()
    p = t.mo('so_theo_doi')
    o = p.locator('tr', has_text='12_34').get_by_label('Ghi chú', exact=True)
    o.fill('ghi từ trình duyệt')
    o.press('Tab')                                   # ô bảng nhận giá trị ở sự kiện change
    p.get_by_role('button', name='Lưu vào sổ theo dõi').click()

    def ghi_chu():
        return may.api.get(f'/api/v1/dia-ban/{may.db_id}/so-theo-doi', params={'tim': '12_34'}).json()['dong'][0]['Ghi chú']
    _cho(lambda: ghi_chu() == 'ghi từ trình duyệt')
    p.get_by_role('button', name='Lưu vào sổ theo dõi').wait_for(state='detached')    # hết ô chưa lưu
    t.kiem_sach()


# ------------------------------------------------------------------------------------------------------------ 5. Nhập đơn in
def test_nhap_don_in_trong_khung_xem_truoc(may, trang):
    """Bản xem trước (khung srcdoc, chịu CSP_WEB: script nội tuyến chỉ chạy nhờ băm SCRIPT_XEM_TRUOC) dựng trên máy chủ; In đơn gọi print()
    của khung — init script thay print() bằng bộ đếm, không mở hộp in thật."""
    t = trang()
    p = t.mo('nhap_don')
    p.locator('#nd-ho-ten input').fill('Nguyễn Văn In')
    p.frame_locator('iframe.gtdd-khung-in').get_by_text(re.compile('Nguyễn Văn In', re.I)).first.wait_for()
    p.get_by_role('button', name='In đơn', exact=True).click()
    _cho(lambda: p.evaluate('window.__so_lan_in || 0') == 1)
    t.kiem_sach()


# ------------------------------------------------------------------------------------------------------------ 6. Bản đồ mất mạng
def _ban_do_gia(p, db_id):
    """Một bộ chính, một tờ ba thửa (tờ JSON gọn — BDT.dong_goi_to)."""
    bo = M.BoBanDo(dia_ban_id=db_id, ma='bo_e2e', ten='Bộ thử', mau='#1e88e5', thu_tu=0, chinh=True)
    p.add(bo)
    p.flush()
    thua = []
    for i in range(3):
        x, lon = i * 20, 106.1 + i * 2e-4
        thua.append({'so_thua': i + 1, 'so_khac': [], 'ma_loai_dat': 'ONT', 'dien_tich': 100.0, 'dien_tich_tinh': 100.0, 'chu': f'Chủ {i + 1}',
                     'dia_chi': '', 'ghi_chu': '', 'canh_bao': '', 'vn2000': [[x, 0], [x + 10, 0], [x + 10, 10], [x, 10]],
                     'wgs84': [[lon, 21.2], [lon + 1e-4, 21.2], [lon + 1e-4, 21.2001], [lon, 21.2001]], 'tam': [lon + 5e-5, 21.20005]})
    sha, nd = BDT.dong_goi_to({'to': 1, 'loi': '', 'thua': thua})
    p.add(M.ToBanDo(bo_id=bo.id, so_to='1', sha256=sha, noi_dung=nd, so_thua=len(thua)))


def test_ban_do_mat_mang_van_mo_trong_app(may, trang):
    """Cửa sổ app: service worker (đăng ký dưới CSP thật) + Cache Storage giữ khung trang và tờ đã tải; tắt cửa (mất mạng) rồi tải lại trang
    vẫn ra tờ, kèm dải Không có mạng."""
    with may.nha_may.begin() as p:
        _ban_do_gia(p, may.db_id)
    c = may.bat_cua()                                # cửa riêng để tắt — các kịch bản khác vẫn dùng cửa chung
    t = trang(app=True, goc=c.goc)
    p = t.mo('ban_do')
    vung = p.locator('.gtdd-ban-do path.leaflet-interactive')
    _cho(lambda: vung.count() >= 3)
    # khung trang + bản đồ đã lưu xong (AppShell báo app sau luuVo), service worker đang điều khiển trang
    _cho(lambda: p.evaluate("window.__lenh.includes('bao_ban_do_ngoai_tuyen') && !!navigator.serviceWorker.controller"), han=60)
    t.kiem_sach()
    hong = []
    p.on('requestfailed', lambda r: hong.append(r.url))
    c.dong()
    p.reload()
    p.get_by_text('Không có mạng').first.wait_for()
    _cho(lambda: vung.count() >= 3)
    # mất mạng: lời gọi máy chủ (/api/*, trang trả bản đã lưu) và favicon (không lưu) hỏng — assets/* phải ra từ bản lưu của service worker
    # (29/11/2026 kịch bản này bắt lỗi: Vary: Origin làm script module không khớp bản lưu → trang trắng; sửa ở sw.js)
    assert hong and not [u for u in hong if '/assets/' in u], hong
    t.kiem_sach(bo_qua=(r'^console: Failed to load resource: net::ERR_',))


# ------------------------------------------------------------------------------------------------------------ 7. mọi trang
TRANG_WEB = ('tien_do', '', 'so_theo_doi', 'ban_do', 'nhap_don', 'tiep_nhan', 'doi_ten_gcn', 'luong_ocr', 'ra_soat_ocr', 'huong_dan')


@pytest.mark.parametrize('duong', TRANG_WEB)
def test_mo_moi_trang_khong_loi(may, trang, duong):
    """Mọi trang của TRANG_WEB (ui/web/src/api/web.ts; '' = Chạy bước Excel) mở qua cửa: không lỗi console / chưa bắt, không vi phạm CSP."""
    t = trang()
    p = t.mo(duong)
    _cho(lambda: 'Đang đọc' not in p.inner_text('body'))
    time.sleep(1)
    t.kiem_sach()
