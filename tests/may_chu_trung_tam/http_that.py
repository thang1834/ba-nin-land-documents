"""Chế độ HTTP thật của bộ test máy chủ trung tâm (conftest.py chọn chế độ): bật máy chủ thử ở tiến trình riêng, trỏ vào CSDL thử, và
máy khách gọi nó với đúng giao diện của TestClient.

Mỗi cấu hình máy chủ (Config) một tiến trình, bật khi test đầu tiên cần, giữ tới hết lượt: test đổi cấu hình
(app_thu.state.config = …) là chuyển sang tiến trình khác. Thư mục của máy chủ (kho tệp, bản app…) cố định suốt lượt, dọn sau mỗi test.

Lệnh bật máy chủ: BANIN_THU_LENH, {cong} thay bằng cổng phải nghe; mặc định bản Python (may_chu_thu.py). Máy chủ đọc cấu hình ở biến môi
trường TRUNG_TAM_* như máy chủ thật, phần giả ở BANIN_THU_GIA_LAP (hợp đồng: gia_lap.py), sẵn sàng khi GET /api/v1/suc-khoe trả 200, và
nên tự dừng khi đầu vào chuẩn (stdin) đóng: lượt pytest bị tắt ngang thì không để lại tiến trình."""

import dataclasses
import itertools
import os
import shlex
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[2]
BIEN_HTTP, BIEN_LENH = 'BANIN_THU_HTTP', 'BANIN_THU_LENH'
# Múi giờ ghim cho mọi CSDL thử + máy chủ thử (issue #1036): Kiểm #693 đỏ 16 test parity vì timezone PostgreSQL của máy chạy đổi
# America/Los_Angeles → Asia/Ho_Chi_Minh giữa run, kết nối mới nhận múi mới nên tao_luc Python/Rust lệch offset. Ghim cố định
# Asia/Ho_Chi_Minh (khớp máy quản trị hiện tại + kỳ vọng sẵn trong bộ test) để kết quả không tùy cấu hình máy: phía Python bằng
# ALTER DATABASE … SET timezone (ghim_mui_gio_csdl_thu, conftest gọi đầu lượt), phía Rust bằng BANIN_CUA_MUI_GIO — bản Rust không
# đọc timezone của CSDL mà đọc log_timezone của cụm (rust/crates/may_chu/src/csdl.rs), không ghim cả hai thì hai bản vẫn lệch nhau
# trên máy có log_timezone khác.
MUI_GIO_THU = 'Asia/Ho_Chi_Minh'
HAN_BAT_GIAY = 90
_khach_chung = None
_khoa_khach = threading.Lock()


def goi(phuong, url, **kw):
    """Gọi HTTP một lần qua pool dùng chung của tiến trình test thay httpx.get/post (mỗi lời gọi một Client + kết nối mới,
    phía khách đóng trước để lại TIME_WAIT — vòng chờ máy chủ bật gọi mỗi 50 ms là nguồn cạn cổng ephemeral WinError 10048
    #1164, kết nối mới liên tục cũng dễ vỡ reset 10053/10054 #1139/#1140/#1192). Keep-alive hạn 1 giây như mọi khách
    socket thật trong tests. Timeout mặc định 5 giây như httpx.get/post.

    GET/HEAD (idempotent, không thân luồng) vỡ kết nối pool giữa chừng — ReadError/WriteError/RemoteProtocolError,
    tức WinError 10053/10054 khi máy chủ đóng kết nối rỗi đúng lúc pool tái dùng — thì thử lại đúng một lần trên kết
    nối mới. Không thử lại phương thức ghi (POST/PUT/DELETE… có thể đã ghi xong trước khi vỡ, thử lại là ghi hai lần),
    không thử lại Timeout (có test chủ ý timeout ngắn để ngắt kết nối) hay ConnectError (máy chủ chết thật; vòng chờ
    máy chủ bật đã tự thử lại ở ngoài), lỗi lần hai ném nguyên — không che lỗi thật."""
    global _khach_chung
    with _khoa_khach:
        if _khach_chung is None:
            _khach_chung = httpx.Client(limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
    kw.setdefault('timeout', 5)
    try:
        return _khach_chung.request(phuong, url, **kw)
    except (httpx.ReadError, httpx.WriteError, httpx.RemoteProtocolError):
        if phuong.upper() not in ('GET', 'HEAD') or any(k in kw for k in ('content', 'data', 'files')):
            raise
        return _khach_chung.request(phuong, url, **kw)
SO_MAY_TOI_DA = 4                   # tiến trình máy chủ cùng lúc; cần thêm thì tắt cái lâu không dùng nhất


def bat():
    """Lượt test này có chạy qua HTTP thật không."""
    return os.environ.get(BIEN_HTTP, '') not in ('', '0') or bool(os.environ.get(BIEN_LENH))


# ------------------------------------------------------------------------------------------------------------ CSDL thử
def kiem_csdl_thu(url):
    """Chuỗi kết nối phải trỏ vào một CSDL thử trên chính máy này (tên có khúc "thu") — mọi nơi xóa dữ liệu gọi trước khi xóa."""
    u = make_url(url)
    if u.host not in ('127.0.0.1', 'localhost', '::1') or 'thu' not in (u.database or '').split('_'):
        raise SystemExit(f'CSDL "{u.database}" ở {u.host} không phải CSDL thử (tên phải có khúc "thu", trên máy này) — dừng, không xóa gì')
    return u.database


def ghim_mui_gio_csdl_thu(kn, ten_csdl):
    """Ghim timezone của CSDL thử `ten_csdl` (đã qua kiem_csdl_thu) về MUI_GIO_THU ở mức database: mọi kết nối Python mở sau đó
    nhận múi này bất kể cấu hình cụm PostgreSQL của máy (issue #1036). Chạy trên kết nối AUTOCOMMIT `kn` (ALTER DATABASE không
    chạy trong giao dịch) và chỉ khi đang giữ khóa lượt (conftest.cho_luot) — đổi giữa lúc lượt khác đang chạy là đúng sự cố #693.
    Kết nối đã mở trước đó giữ múi cũ tới khi nối lại; conftest gọi hàm này trước khi mở kết nối dữ liệu đầu tiên của lượt."""
    # ALTER DATABASE không nhận tham số bind — nhúng thẳng hằng MUI_GIO_THU (chuỗi cố định trong mã, không phải dữ liệu ngoài)
    kn.execute(text(f'ALTER DATABASE "{ten_csdl.replace(chr(34), chr(34) * 2)}" SET timezone = \'{MUI_GIO_THU}\''))


class ThieuQuyenTaoCsdl(Exception):
    """Chạy song song mà CSDL thử riêng của tiến trình chưa có và tài khoản không được tạo CSDL (conftest: bỏ qua kèm lý do)."""


def csdl_cua_tien_trinh(url):
    """Chạy song song (pytest-xdist: PYTEST_XDIST_WORKER = gw0, gw1…): mỗi tiến trình test một CSDL thử riêng `<tên>_gw0`, `<tên>_gw1`… trên
    cùng máy PostgreSQL — khóa cho_luot và việc xóa sạch đầu lượt chỉ chạm CSDL của tiến trình đó. Chưa có thì tạo (tài khoản cần quyền
    CREATEDB, thiếu thì ThieuQuyenTaoCsdl; CSDL giữ lại cho lượt sau — xóa tay, docs/bao-tri.md mục 3). Không chạy song song: giữ nguyên url."""
    gw = os.environ.get('PYTEST_XDIST_WORKER')
    if not gw:
        return url
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool
    u = make_url(url)
    rieng = u.set(database=f'{u.database}_{gw}').render_as_string(hide_password=False)
    ten = kiem_csdl_thu(rieng)
    engine = create_engine(url, poolclass=NullPool, isolation_level='AUTOCOMMIT')
    try:
        with engine.connect() as kn:
            tao_csdl_neu_chua_co(kn, ten, gw)
    finally:
        engine.dispose()
    return rieng


def tao_csdl_neu_chua_co(kn, ten, gw):
    """Trên kết nối AUTOCOMMIT kn: tạo CSDL `ten` nếu chưa có. Tài khoản không có CREATEDB (tao_csdl_dev.ps1 trước 29/11/2026 không cấp) →
    ThieuQuyenTaoCsdl, không thử tạo."""
    from sqlalchemy.exc import ProgrammingError
    if kn.execute(text('SELECT 1 FROM pg_database WHERE datname = :t'), {'t': ten}).scalar():
        return
    if not kn.execute(text('SELECT rolcreatedb OR rolsuper FROM pg_roles WHERE rolname = current_user')).scalar():
        raise ThieuQuyenTaoCsdl(f'chạy song song (-n): CSDL thử riêng "{ten}" của tiến trình {gw} chưa có mà tài khoản của TRUNG_TAM_DB_THU '
                                'thiếu quyền CREATEDB — tài khoản postgres chạy ALTER ROLE <tài khoản> CREATEDB (hoặc tạo sẵn CSDL đó), '
                                'hay chạy không có -n')
    try:
        kn.execute(text(f'CREATE DATABASE "{ten}" ENCODING \'UTF8\' TEMPLATE template0'))
    except ProgrammingError as e:
        if 'already exists' not in str(e):         # lượt song song khác vừa tạo cùng lúc thì thôi
            raise


def cho_xoa_nhat_ky(kn):
    """Trong giao dịch này được xóa nhat_ky / lich_su và không ghi lịch sử — CSDL chỉ chịu ở CSDL thử (migration c4f8a1e6d2b7)."""
    kn.execute(text("SET LOCAL banin.don_nhat_ky = 'on'"))


def don_bang(engine, ten_csdl):
    """Xóa mọi dòng của mọi bảng, giữ bộ đếm id: máy chủ còn nhớ đệm theo id của test trước, không cấp lại id cũ. DELETE theo thứ tự khóa
    ngoại — đo 22/11/2026 trên dữ liệu cỡ một test: DELETE 8 ms, TRUNCATE 0,24 giây, CREATE DATABASE … TEMPLATE 0,4–0,9 giây (chưa kể
    máy chủ phải nối lại CSDL mới)."""
    from trung_tam import mo_hinh as M
    with engine.begin() as kn:
        if kn.execute(text('SELECT current_database()')).scalar() != ten_csdl:
            raise SystemExit('kết nối không ở CSDL thử — dừng, không xóa gì')
        kn.execute(text("SET LOCAL lock_timeout = '20s'"))
        cho_xoa_nhat_ky(kn)
        kn.execute(text('; '.join(f'DELETE FROM "{b.name}"' for b in reversed(M.Base.metadata.sorted_tables))))


# ------------------------------------------------------------------------------------------------------------ tiến trình máy chủ
def _cong_trong():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


# Dấu hiệu tiến trình máy chủ chết vì cổng vừa dò trống đã bị tiến trình khác lấy mất (khe đua đóng socket dò → máy chủ
# bind lại; 4 worker xdist + máy chủ thử/cửa Rust cùng dò cổng là dễ va, WinError 10048 #1164). Chỉ đúng các dấu này mới
# được thử lại với cổng mới — chết vì lý do khác (thiếu CSDL, lỗi cấu hình…) ném nguyên kèm nhật ký, không che lỗi thật.
_DAU_CONG_BI_CHIEM = ('10048', 'eaddrinuse', 'address already in use', 'only one usage of each socket',
                      'os error 98', 'errno 98')


def _cong_bi_chiem(nhat_ky):
    thap = nhat_ky.lower()
    return any(d in thap for d in _DAU_CONG_BI_CHIEM)


def _dong_tien_trinh(tt, han=10):
    """Giết tiến trình máy chủ thử/cửa và chờ có hạn: wait() không hạn ở teardown mà tiến trình không chết hẳn là cả
    worker treo tới trần cứng chó canh (#1155) thay vì đỏ rõ ở đúng test. Quá hạn thì bỏ qua — tiến trình đã bị kill,
    hệ điều hành thu hồi; lỗi dọn dẹp không được che kết quả test."""
    try:
        if tt.poll() is None:
            tt.kill()
        tt.wait(timeout=han)
    except (OSError, subprocess.TimeoutExpired):
        pass


def bien_may_chu(cau_hinh, thu_muc):
    """Biến môi trường của một máy chủ thử có cấu hình này (cửa Rust — test_cua_rust.py — dùng cùng bộ biến)."""
    bien = {k: v for k, v in os.environ.items() if not k.startswith(('TRUNG_TAM_', 'GTDD_'))}
    bien.update({
        'TRUNG_TAM_DB_URL': cau_hinh.db_url, 'TRUNG_TAM_BAN_TOI_THIEU': str(cau_hinh.min_app_version),
        'TRUNG_TAM_HAN_PHIEN_NGAY': str(cau_hinh.session_days), 'TRUNG_TAM_HAN_PHIEN_WEB_GIO': str(cau_hinh.web_session_hours),
        'TRUNG_TAM_KHO_TEP': cau_hinh.file_store, 'TRUNG_TAM_BAN_APP': cau_hinh.app_version_dir, 'TRUNG_TAM_GOI_MA': cau_hinh.package_dir,
        'TRUNG_TAM_GOOGLE_CLIENT_IDS': 'thu', 'TRUNG_TAM_GOOGLE_WEB_CLIENT_ID': cau_hinh.google_web_client_id,
        'TRUNG_TAM_WEB_DIST': cau_hinh.web_dist, 'TRUNG_TAM_WEB_DIST_CU': cau_hinh.old_web_dist, 'TRUNG_TAM_WEB_GOC': cau_hinh.web_origin,
        'TRUNG_TAM_CHAM_MS': str(cau_hinh.slow_ms),
        'BANIN_THU_GIA_LAP': str(thu_muc / 'gia_lap'), 'GTDD_DATA_ROOT': str(thu_muc / 'du_lieu'), 'PYTHONUTF8': '1',
        'BANIN_CUA_MUI_GIO': MUI_GIO_THU})       # cửa Rust ghim cùng múi với CSDL thử (MUI_GIO_THU), không đọc log_timezone của máy
    if cau_hinh.drive_token:            # Drive tài khoản kho: test có máy chủ Google giả (GOOGLE_GIA — may_chu_thu.py), test_cua_rust_tep (Drive hỏng)
        bien['TRUNG_TAM_KHO_DRIVE_TOKEN'] = cau_hinh.drive_token
    return bien


class _May:
    def __init__(self, cau_hinh, thu_muc, so):
        self.nhat_ky = thu_muc / f'may_chu_{so}.log'
        bien = bien_may_chu(cau_hinh, thu_muc)
        # Cổng dò trống có thể bị tiến trình khác lấy mất trước khi máy chủ bind (WinError 10048 #1164): chết sớm mà
        # nhật ký của đúng lượt này ghi cổng bị chiếm thì thử lại tối đa 2 lần nữa với cổng mới; chết vì lý do khác
        # hoặc quá hạn bật (treo thật) thì ném nguyên, không thử lại che lỗi.
        for luot in range(3):
            self.cong = _cong_trong()
            lenh = os.environ.get(BIEN_LENH)
            lenh = ([x.strip('"') for x in shlex.split(lenh.replace('{cong}', str(self.cong)), posix=False)] if lenh else
                    [sys.executable, '-X', 'utf8', str(Path(__file__).with_name('may_chu_thu.py')), '--cong', str(self.cong)])
            dau_nhat_ky = self.nhat_ky.stat().st_size if self.nhat_ky.exists() else 0
            with open(self.nhat_ky, 'ab') as f:
                self.tt = subprocess.Popen(lenh, cwd=ROOT, env=bien, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.PIPE)
            het = time.monotonic() + HAN_BAT_GIAY
            while True:
                if self.tt.poll() is not None or time.monotonic() > het:
                    break
                try:
                    if goi('GET', f'http://127.0.0.1:{self.cong}/api/v1/suc-khoe', timeout=2).status_code == 200:
                        return
                except httpx.TransportError:
                    pass
                time.sleep(0.05)
            chet_som = self.tt.poll() is not None
            self.dong()
            if chet_som and luot < 2 and _cong_bi_chiem(self.nhat_ky.read_bytes()[dau_nhat_ky:].decode('utf-8', 'replace')):
                continue
            raise RuntimeError(f'Máy chủ thử không chạy được ({lenh[0]}):\n' + self.nhat_ky.read_text('utf-8', 'replace')[-3000:])

    def dong(self):
        _dong_tien_trinh(self.tt)


class CumMayChu:
    """Các máy chủ thử của một lượt pytest."""

    def __init__(self, thu_muc):
        self.thu_muc = thu_muc
        (thu_muc / 'du_lieu').mkdir()
        self._may, self._khoa, self._so = {}, threading.Lock(), itertools.count(1)

    def cong(self, cau_hinh):
        khoa = dataclasses.astuple(cau_hinh)
        with self._khoa:
            m = self._may.pop(khoa, None)
            if m is None:
                while len(self._may) >= SO_MAY_TOI_DA:
                    self._may.pop(next(iter(self._may))).dong()
                m = _May(cau_hinh, self.thu_muc, next(self._so))
            self._may[khoa] = m                                # dùng gần nhất nằm cuối
            return m.cong

    def tat(self, cau_hinh):
        """Tắt máy chủ của cấu hình này (lần gọi sau bật máy mới: bộ nhớ tiến trình mất)."""
        with self._khoa:
            m = self._may.pop(dataclasses.astuple(cau_hinh), None)
        if m is not None:
            m.dong()

    def dong(self):
        for m in self._may.values():
            m.dong()
        self._may.clear()


# ------------------------------------------------------------------------------------------------------------ phía test
class NhaMay(sessionmaker):
    """Phiên CSDL thật của test (việc của máy làm việc chạy trong test). truoc(): commit dữ liệu test đang chuẩn bị."""
    truoc = staticmethod(lambda: None)

    def __call__(self, **kw):
        self.truoc()
        return super().__call__(**kw)


class TrangThaiXa:
    """app_thu.state khi app ở tiến trình khác: chỉ có phần nói chuyện được bằng cấu hình và CSDL."""

    def __init__(self, cum, cau_hinh, nha_may):
        self.__dict__.update(cum=cum, cau_hinh=cau_hinh, nha_may_phien=nha_may)

    def __setattr__(self, ten, gia_tri):
        if ten == 'cau_hinh':
            self.__dict__['cau_hinh'] = gia_tri
        elif ten == 'kho_tep':
            self.cau_hinh = dataclasses.replace(self.cau_hinh, kho_tep=str(gia_tri.goc) if gia_tri is not None else '')
        else:
            getattr(self, ten)

    def __getattr__(self, ten):
        if ten == 'kho_tep':
            from trung_tam.kho_tep import FileStore
            return FileStore(self.cau_hinh.file_store) if self.cau_hinh.file_store else None
        raise AttributeError(f'app.state.{ten} ở trong tiến trình máy chủ, chế độ HTTP thật không với tới — test cần nó thì '
                             'đánh dấu chi_python')


class UngDungXa:
    """Chỗ của app FastAPI trong fixture app_thu."""

    def __init__(self, cum, cau_hinh, nha_may):
        self.state = TrangThaiXa(cum, cau_hinh, nha_may)

    @property
    def cong(self):
        return self.state.cum.cong(self.state.config)


class _Duong(httpx.BaseTransport):
    """http://testserver/… (Host giữ nguyên, như TestClient) → cổng của máy chủ đang ứng với cấu hình của test."""

    def __init__(self, app, truoc):
        # Keep-alive hạn 1 giây như mọi httpx.Client socket thật trong tests: tắt hẳn (max_keepalive_connections=0, #1158) thì mỗi
        # yêu cầu một kết nối mới, TIME_WAIT cạn cổng ephemeral Windows làm 147 test vỡ WinError 10048 (Kiểm tổng #729); hạn 1 giây
        # ngắn hơn hạn keep-alive uvicorn (5 giây) nên pool tự đóng kết nối rỗi trước máy chủ, tránh 10053/10054 (#714/#716).
        self.app, self.truoc = app, truoc
        self._that = httpx.HTTPTransport(limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))

    def handle_request(self, request):
        self.truoc()
        dich = request.url.copy_with(scheme='http', host='127.0.0.1', port=self.app.cong)
        try:
            return self._that.handle_request(httpx.Request(request.method, dich, headers=request.headers, stream=request.stream,
                                                           extensions=request.extensions))
        except (httpx.ReadError, httpx.WriteError, httpx.RemoteProtocolError):
            # Flake #1140 (họ #1139/#1192): đường may_khach là đường gọi chính của bộ test HTTP thật nhưng trước đây
            # không có thử lại như http_that.goi — GET/HEAD không thân vỡ kết nối pool (máy chủ đóng kết nối rỗi đúng
            # lúc tái dùng, WinError 10053/10054) là test đỏ oan. Thử lại đúng một lần trên kết nối mới, dựng yêu cầu
            # mới không mang stream cũ (có thể đã đọc dở). Không thử lại phương thức ghi/có thân (có thể đã ghi xong
            # trước khi vỡ), Timeout (test chủ ý ngắt) hay ConnectError (máy chủ chết thật); lỗi lần hai ném nguyên.
            if (request.method.upper() not in ('GET', 'HEAD')
                    or request.headers.get('content-length') not in (None, '0')
                    or 'transfer-encoding' in request.headers):
                raise
            return self._that.handle_request(httpx.Request(request.method, dich, headers=request.headers,
                                                           extensions=request.extensions))

    def close(self):
        self._that.close()


_dem_ip = itertools.count(1)


def may_khach(app, truoc, headers=None):
    """httpx.Client thay TestClient. Mỗi máy khách một IP riêng (X-Forwarded-For — máy chủ tin kết nối từ 127.0.0.1): số lần đăng nhập
    của test trước không tính cho test sau."""
    n = next(_dem_ip)
    kh = httpx.Client(base_url='http://testserver', transport=_Duong(app, truoc), follow_redirects=True, timeout=120,
                      headers={'User-Agent': 'testclient', 'X-Forwarded-For': f'10.{n >> 16 & 255}.{n >> 8 & 255}.{n & 255}', **(headers or {})})
    kh.app, kh.so_yeu_cau = app, 0
    kh.event_hooks = {'request': [lambda _: setattr(kh, 'so_yeu_cau', kh.so_yeu_cau + 1)], 'response': []}
    return kh
