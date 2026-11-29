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

import base64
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

from trung_tam import bao_mat
from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import CauHinh

from . import http_that
from .test_cua_rust import Cua, _nhi_phan

if os.environ.get('BANIN_E2E', '') in ('', '0'):
    pytest.skip('kiểm đầu-cuối trình duyệt chỉ chạy khi đặt BANIN_E2E=1 (docs/bao-tri.md mục 3)', allow_module_level=True)
pw = pytest.importorskip('playwright.sync_api', reason='thiếu thư viện playwright (pip install -r requirements-e2e.txt -c constraints.txt)')

GOC = Path(__file__).resolve().parents[2]
DIST = GOC / 'ui' / 'web' / 'dist'
MA_DB, TINH, XA = 'tinh_t/xa_p', 'Tỉnh T', 'Xã P'
EMAIL = 'nv.thu@gmail.com'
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
def may(engine_thu, url_thu, tmp_path_factory):
    """Máy chủ Python + cửa Rust (phục vụ ui/web/dist) trên CSDL thử có dữ liệu giả, và một Chromium."""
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
        m.api = httpx.Client(base_url=m.goc, timeout=60)
        r = m.api.post('/api/v1/dang-nhap/google', json={'id_token': f'gia:{EMAIL}', 'thiet_bi': {'ten': 'Máy thử', 'loai': 'web'}})
        assert r.status_code == 200, r.text
        m.phien = r.json()['phien']
        m.api.headers['Authorization'] = f'Bearer {m.phien}'
        m.pw = pw.sync_playwright().start()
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
        if app:                         # cửa sổ app Bá Nin: phiên do app trao (lệnh Tauri phien_trung_tam), các lệnh khác trả rỗng
            self.ngu_canh.add_init_script("""window.__TAURI_INTERNALS__ = { invoke: async (lenh) => lenh === 'phien_trung_tam'
              ? { may_chu: location.origin, phien: %r, ban: '' } : lenh === 'thong_tin_app' ? { ban: '0.9.0', may_chu: location.origin }
              : lenh === 'kiem_ban_moi' ? { app: { ban_moi: null, ghi_chu: '' } } : '' }""" % may.phien)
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
    r = httpx.get(may.goc + '/lam-viec/')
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
    p.screenshot(path=os.environ['E2E_ANH'] + '/e2e_1.png')
    t.kiem_sach()


# ------------------------------------------------------------------------------------------------------------ 2. Tiếp nhận → chuyển
# (CHƯA CHẠY THỬ — viết xong lúc dừng 29/11/2026)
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
