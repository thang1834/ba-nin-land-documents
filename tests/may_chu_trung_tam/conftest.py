"""Fixture của máy chủ trung tâm (tests/may_chu_trung_tam/) — cần PostgreSQL thử: TRUNG_TAM_DB_THU (biến môi trường hoặc
.secrets/trung_tam.env, tạo bằng trung_tam/tao_csdl_dev.ps1). Không có → mọi test dùng CSDL bỏ qua kèm lý do; test không cần CSDL vẫn chạy.

CSDL thử bị XÓA SẠCH (schema public) đầu mỗi lượt pytest rồi `banin-csdl len` dựng lại bằng migration sqlx — đừng trỏ TRUNG_TAM_DB_THU
vào CSDL thật (tên CSDL không có khúc "thu" là dừng ngay: http_that.kiem_csdl_thu).
Múi giờ CSDL thử + máy chủ thử ghim cố định Asia/Ho_Chi_Minh (http_that.MUI_GIO_THU, issue #1036): kết quả parity không tùy cấu hình
timezone/log_timezone của PostgreSQL trên máy chạy.
Mỗi CSDL thử chỉ MỘT lượt pytest dùng một lúc (cho_luot — khóa của PostgreSQL): nhiều phiên làm việc cùng chạy test trên một máy thì
lượt sau chờ lượt trước chạy xong các test của gói này, không xóa bảng dưới chân nhau. Chạy song song (pytest-xdist `-n`): mỗi tiến trình
một CSDL thử riêng `<tên>_gw0`… (http_that.csdl_cua_tien_trinh), cùng các quy tắc trên.

Hai chế độ, cùng một bộ test:
- Trong tiến trình (mặc định): app FastAPI chạy chung tiến trình với test, mỗi test trong một giao dịch ngoài, xong thì rollback; phiên của
  yêu cầu commit vào savepoint, test sau không thấy gì của test trước.
- HTTP thật (BANIN_THU_HTTP=1: bản Python ở tiến trình riêng; BANIN_THU_LENH="<lệnh> {cong}": máy chủ khác, vd bản Rust — http_that.py):
  dữ liệu commit thật, phiên `phien` được commit trước mỗi yêu cầu, xong test thì xóa mọi bảng. Chỉ chạy test gọi máy chủ qua
  may_khach / may_khach_that và không đánh dấu `chi_python(lý do)` (test cần ruột tiến trình Python: monkeypatch, app.state, hàm nội bộ).
Test đánh dấu `nhieu_ket_noi` (nhiều yêu cầu cùng lúc, hai tiến trình): trong tiến trình cũng commit thật, bể kết nối như máy chủ thật,
xong thì xóa mọi bảng như chế độ HTTP. may_hai() = tiến trình máy chủ thứ hai trên cùng CSDL; dia_chi(app) = địa chỉ HTTP thật của máy chủ
(socket, SSE) ở cả hai chế độ.
Test viết mới: dựng dữ liệu bằng `phien` hay qua API, gọi bằng may_khach / khach_moi, thư mục máy chủ đọc / ghi dưới goc_may_chu, phần
giả qua gia_lap — là chạy được cả hai chế độ."""

import dataclasses
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

sqlalchemy = pytest.importorskip('sqlalchemy', reason='thiếu thư viện máy chủ trung tâm (pip install -r trung_tam/requirements.txt)')
pytest.importorskip('psycopg')

from sqlalchemy import create_engine, text                    # noqa: E402
from sqlalchemy.orm import sessionmaker                       # noqa: E402

from trung_tam.cau_hinh import Config, get                   # noqa: E402

from . import gia_lap as GL                                   # noqa: E402
from . import http_that                                       # noqa: E402

HTTP = http_that.bat()
# Mọi tiến trình Rust test bật trực tiếp (tho, việc nền… ngoài bien_may_chu) thừa hưởng biến này: phiên CSDL của bản Rust ghim cùng
# múi với CSDL thử thay vì log_timezone của cụm (http_that.MUI_GIO_THU, issue #1036). Đặt cứng, không tôn trọng giá trị sẵn có —
# ghim là để mọi máy chạy ra cùng một múi.
os.environ['BANIN_CUA_MUI_GIO'] = http_that.MUI_GIO_THU


def pytest_collection_modifyitems(items):
    """Test không gọi máy chủ tự nhận nhãn chi_python (chọn được bằng `-m chi_python` / `-m "not chi_python"`); chế độ HTTP thật bỏ qua mọi
    test có nhãn đó."""
    for it in items:
        if Path(__file__).parent not in it.path.parents:
            continue
        if not it.get_closest_marker('chi_python') and not {'may_khach', 'may_khach_that', 'khach_moi', 'app_that'} & set(it.fixturenames):
            it.add_marker(pytest.mark.chi_python('không gọi máy chủ: thử hàm, lệnh, script, ràng buộc CSDL'))
        nhan = it.get_closest_marker('chi_python')
        if HTTP and nhan:
            it.add_marker(pytest.mark.skip(reason='chi_python: ' + nhan.args[0]))


@pytest.fixture(scope='session')
def url_thu():
    url = get('TRUNG_TAM_DB_THU')
    if not url:
        pytest.skip('chưa có CSDL thử TRUNG_TAM_DB_THU (chạy trung_tam/tao_csdl_dev.ps1 một lần)')
    http_that.kiem_csdl_thu(url)
    try:
        return http_that.csdl_cua_tien_trinh(url)       # chạy song song: CSDL riêng mỗi tiến trình
    except http_that.ThieuQuyenTaoCsdl as e:            # lý do có chữ TRUNG_TAM_DB_THU: bảng ca bỏ qua tính "thiếu CSDL thử" (CI đỏ)
        pytest.skip(str(e))


KHOA_LUOT = 20261115            # số của khóa — tùy chọn, chỉ cần mọi lượt pytest dùng cùng một số
NHIP_CHO_GIAY, HAN_CHO_GIAY = 2, 600


def cho_luot(kn, bao, khoa=KHOA_LUOT, han=HAN_CHO_GIAY, nhip=NHIP_CHO_GIAY):
    """Lấy khóa của CSDL thử trên kết nối kn (advisory lock: theo kết nối, riêng từng CSDL, tự nhả khi kết nối đóng — lượt pytest
    bị tắt ngang không để lại khóa). Lượt khác đang giữ thì gọi bao(câu) một lần rồi hỏi lại mỗi `nhip` giây; quá `han` giây → dừng
    các test dùng CSDL kèm câu nói rõ lý do (không chờ mãi một lượt bị treo)."""
    het = time.monotonic() + han
    da_bao = False
    while not kn.execute(text('SELECT pg_try_advisory_lock(:k)'), {'k': khoa}).scalar():
        if not da_bao:
            bao('CSDL thử của máy chủ trung tâm đang được một lượt pytest khác dùng — chờ lượt đó chạy xong…')
            da_bao = True
        if time.monotonic() >= het:
            pytest.fail(f'CSDL thử của máy chủ trung tâm vẫn đang bị một lượt pytest khác giữ sau {han:g} giây — chờ lượt đó xong '
                        '(hoặc tắt nó nếu đã treo) rồi chạy lại', pytrace=False)
        time.sleep(nhip)


def _bao(config, cau):
    """Một dòng ra màn hình ngay, kể cả khi pytest đang giữ đầu ra của test."""
    man_hinh = config.pluginmanager.get_plugin('terminalreporter')
    giu_dau_ra = config.pluginmanager.get_plugin('capturemanager')
    if man_hinh and giu_dau_ra:
        with giu_dau_ra.global_and_fixture_disabled():
            man_hinh.write_line('')
            man_hinh.write_line(cau)


BIEN_CSDL_RUST = 'BANIN_CSDL_RUST'


def _nhi_phan_banin_csdl():
    """Đường dẫn nhị phân `banin-csdl` (cargo build -p csdl); không có thì bỏ qua như test_sqlx_migrate.py cũ đã làm."""
    p = os.environ.get(BIEN_CSDL_RUST, '')
    if not p or not Path(p).is_file():
        pytest.skip(f'chưa có nhị phân banin-csdl ({BIEN_CSDL_RUST}=<đường dẫn>, cargo build -p csdl)')
    return p


@pytest.fixture(scope='package')
def engine_thu(url_thu, request):
    """Phạm vi là GÓI test này (không phải cả lượt pytest): chạy cả bộ `pytest tests/` thì khóa nhả ngay khi xong các test máy chủ
    trung tâm, không giữ tới hết lượt."""
    nhi_phan = _nhi_phan_banin_csdl()
    engine = create_engine(url_thu)
    giu = engine.connect().execution_options(isolation_level='AUTOCOMMIT')      # kết nối riêng chỉ để giữ khóa
    try:
        cho_luot(giu, lambda cau: _bao(request.config, cau))
        # Ghim múi giờ ở mức database NGAY sau khi lấy khóa lượt, trước kết nối dữ liệu đầu tiên của lượt (kết nối giữ khóa `giu`
        # mở trước nên giữ múi cũ — nó chỉ giữ khóa, không đọc/ghi dữ liệu; mọi kết nối mở sau nhận múi đã ghim). Kiểm chứng bằng
        # một kết nối mới: ghim không ăn (thiếu quyền chủ CSDL…) thì đỏ ngay tại đây, không để parity lệch âm thầm (issue #1036).
        http_that.ghim_mui_gio_csdl_thu(giu, http_that.kiem_csdl_thu(url_thu))
        with engine.connect() as kn:
            mui = kn.execute(text("SELECT current_setting('TimeZone')")).scalar()
        assert mui == http_that.MUI_GIO_THU, f'CSDL thử chưa ghim được múi giờ: TimeZone={mui!r}, cần {http_that.MUI_GIO_THU!r}'
        with engine.begin() as kn:
            kn.execute(text('DROP SCHEMA public CASCADE'))
            kn.execute(text('CREATE SCHEMA public'))
        r = subprocess.run([nhi_phan, 'len', '--db', url_thu], capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=300)
        assert r.returncode == 0, f'banin-csdl len lỗi trên CSDL thử: {r.stderr}'
        yield engine
    finally:
        giu.execute(text('SELECT pg_advisory_unlock_all()'))     # kết nối trả về bể vẫn mở — phải nhả khóa tường minh
        giu.close()
        engine.dispose()


@pytest.fixture(scope='package')
def cum_may_chu(tmp_path_factory, engine_thu):
    """Chế độ HTTP thật: các tiến trình máy chủ thử của lượt này."""
    cum = http_that.CumMayChu(tmp_path_factory.mktemp('may_chu_thu'))
    yield cum
    cum.dong()


@pytest.fixture
def goc_may_chu(request, tmp_path):
    """Thư mục đặt mọi thứ máy chủ đọc / ghi trên đĩa (kho tệp, bản app, gói mã, bản dựng web). HTTP thật: cố định suốt lượt (nằm trong
    cấu hình của tiến trình máy chủ), dọn trước và sau mỗi test."""
    if not HTTP:
        yield tmp_path
        return
    goc = request.getfixturevalue('cum_may_chu').thu_muc / 'tep'
    shutil.rmtree(goc, ignore_errors=True)
    goc.mkdir(exist_ok=True)
    yield goc
    shutil.rmtree(goc, ignore_errors=True)


@pytest.fixture
def gia_lap(request, tmp_path, monkeypatch):
    """Phần giả của máy chủ (gia_lap.py): gia_lap.dat('pdf_from_html', pdf=…), gia_lap.cac_lan('pdf_from_html')."""
    if HTTP:
        gl = GL.GiaLap(request.getfixturevalue('cum_may_chu').thu_muc / 'gia_lap')
        gl.xoa()
        yield gl
        gl.xoa()
    else:
        gl = GL.GiaLap(tmp_path / 'gia_lap')
        GL.cai(gl, monkeypatch.setattr)
        yield gl


@pytest.fixture
def db_url_gia(monkeypatch):
    """Lệnh quản trị (nhap-…) đọc Config.from_env() dù test đã thay tao_engine: đặt TRUNG_TAM_DB_URL giả để không phụ thuộc
    .secrets/trung_tam.env của máy (máy chạy CI không có file đó)."""
    monkeypatch.setenv('TRUNG_TAM_DB_URL', 'postgresql+psycopg://gia:gia@127.0.0.1:1/gia')


@pytest.fixture
def ket_noi(engine_thu):
    if HTTP:
        pytest.fail('ket_noi là giao dịch ngoài của chế độ trong tiến trình — test dùng thẳng nó thì đánh dấu chi_python', pytrace=False)
    kn = engine_thu.connect()
    gd = kn.begin()
    yield kn
    gd.rollback()
    kn.close()


def _commit_that(request):
    return HTTP or request.node.get_closest_marker('nhieu_ket_noi') is not None


@pytest.fixture
def phien(request, engine_thu, url_thu):
    """Phiên ORM để test dựng và đọc dữ liệu. Trong tiến trình: nằm trong giao dịch của test. HTTP thật: phiên thường trên CSDL thử, được
    commit trước mỗi yêu cầu gửi máy chủ; xong test thì xóa mọi bảng (nhieu_ket_noi cũng vậy, test tự commit)."""
    if not _commit_that(request):
        p = sessionmaker(bind=request.getfixturevalue('ket_noi'), join_transaction_mode='create_savepoint', expire_on_commit=False)()
        yield p
        p.close()
        return
    ten = http_that.kiem_csdl_thu(url_thu)
    http_that.don_bang(engine_thu, ten)
    p = sessionmaker(bind=engine_thu, expire_on_commit=False)()
    yield p
    p.close()
    http_that.don_bang(engine_thu, ten)


@pytest.fixture
def engine_that(url_thu):
    """Bể kết nối như máy chủ thật."""
    from trung_tam.csdl import create_db_engine
    engine = create_db_engine(url_thu)
    yield engine
    engine.dispose()


@pytest.fixture
def may_hai(request, app_thu, url_thu):
    """may_hai() → app của tiến trình máy chủ thứ hai (cùng CSDL, cùng thư mục), theo cấu hình của app_thu lúc gọi."""
    mo = []

    def tao():
        if HTTP:                            # cấu hình khác một số không dùng tới trong test → CumMayChu bật tiến trình khác
            cfg = app_thu.state.config
            app = http_that.UngDungXa(app_thu.state.cum, dataclasses.replace(cfg, han_phien_ngay=cfg.session_days + 1), app_thu.state.session_factory)
        else:
            from trung_tam.csdl import create_db_engine
            from trung_tam.ung_dung import create_app
            mo.append(create_db_engine(url_thu))
            app = create_app(app_thu.state.config, engine=mo[-1])
            app.state.file_store, app.state.read_cover_code = app_thu.state.file_store, False
        return app
    yield tao
    for e in mo:
        e.dispose()


@pytest.fixture
def dia_chi():
    """dia_chi(app) → (máy, cổng) HTTP thật của máy chủ: HTTP thật là tiến trình của nó, trong tiến trình thì bật uvicorn ở một luồng."""
    import threading
    mo = []

    def lay_dia_chi(app):
        if HTTP:
            return '127.0.0.1', app.cong
        import uvicorn
        sv = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=http_that._cong_trong(), log_level='warning', timeout_graceful_shutdown=1))
        th = threading.Thread(target=sv.run, daemon=True)
        th.start()
        mo.append((sv, th))
        het = time.monotonic() + 20
        while not sv.started:
            assert time.monotonic() < het and th.is_alive(), 'uvicorn không chạy'
            time.sleep(0.02)
        return '127.0.0.1', sv.config.port
    yield lay_dia_chi
    for sv, th in mo:
        sv.should_exit = True
        th.join(10)


@pytest.fixture
def app_thu(request, url_thu, phien):
    if HTTP:
        nha_may = http_that.NhaMay(bind=phien.get_bind(), expire_on_commit=False)
        nha_may.truoc = phien.commit
        cau_hinh = Config(db_url=url_thu)
        return http_that.UngDungXa(request.getfixturevalue('cum_may_chu'), cau_hinh, nha_may)
    from trung_tam.ung_dung import create_app
    if _commit_that(request):
        app = create_app(Config(db_url=url_thu), engine=request.getfixturevalue('engine_that'))
        app.state.read_cover_code = False
        return app
    ket_noi = request.getfixturevalue('ket_noi')
    app = create_app(Config(db_url=url_thu), engine=ket_noi.engine)
    app.state.session_factory = sessionmaker(bind=ket_noi, join_transaction_mode='create_savepoint', expire_on_commit=False)
    app.state.read_cover_code = False            # máy chủ đọc mã bìa bằng RapidOCR: chỉ test của nó bật (test_tiep_nhan_sua.py, RapidOCR giả)
    return app


@pytest.fixture
def khach_moi(app_thu, phien):
    """khach_moi(headers, app=…) → máy khách khác của cùng máy chủ, hay của app (may_hai()) — đã mở; đóng khi xong test."""
    import threading
    mo = []

    def tao(headers=None, app=app_thu):
        if HTTP:
            luong = threading.get_ident()
            kh = http_that.may_khach(app, lambda: phien.commit() if threading.get_ident() == luong else None, headers)
        else:
            from fastapi.testclient import TestClient

            class Khach(TestClient):
                """Sau mỗi yêu cầu, máy làm việc làm việc đọc mã bìa vừa xếp (gia_lap.lam_doc_bia) — như máy chủ thử của chế độ HTTP."""
                def request(self, *a, **k):
                    r = super().request(*a, **k)
                    GL.lam_doc_bia(app)
                    return r
            kh = Khach(app, raise_server_exceptions=False, headers=headers)
        mo.append(kh.__enter__())
        return kh
    yield tao
    for kh in mo:
        # Trần cứng teardown (Kiểm tổng #728, 19/12/2026): TestClient.__exit__ từng treo vô hạn ở
        # anyio start_blocking_portal -> Thread.join (portal idle IocpProactor._poll, py-spy worker
        # 26484) làm đứng cả lượt kiểm. Đóng trong luồng daemon có trần: quá trần thì fail rõ tên
        # fixture thay vì treo; luồng sót tự chết theo tiến trình worker.
        xong = threading.Event()
        loi = []
        def dong(kh=kh):
            try:
                kh.__exit__(None, None, None)
            except BaseException as e:  # noqa: BLE001 - chuyển lỗi teardown về luồng chính
                loi.append(e)
            finally:
                xong.set()
        threading.Thread(target=dong, daemon=True, name='dong-khach-moi').start()
        if not xong.wait(90):   # 90 s: máy tải nặng (Kiểm #730) portal đóng chậm hơn 30 s cũ, vẫn có trần chống treo vô hạn
            pytest.fail('khach_moi: đóng TestClient quá 90 s (teardown treo ở portal anyio, Kiểm #728)', pytrace=False)
        if loi:
            raise loi[0]
    if HTTP and not sum(kh.so_yeu_cau for kh in mo):
        pytest.fail('test không gọi tuyến nào của máy chủ (ngoài đăng nhập của vao) — đánh dấu chi_python', pytrace=False)


@pytest.fixture
def khoi_dong_lai(app_thu):
    """khoi_dong_lai() — máy chủ khởi động lại: mọi thứ chỉ giữ trong bộ nhớ tiến trình mất."""
    def lam():
        if HTTP:
            app_thu.state.cum.tat(app_thu.state.config)
            return
        from trung_tam.khoa_chung import Alone
        from trung_tam.routers.su_kien import Chuong
        app_thu.state.background_lock.release()
        app_thu.state.background_lock = Alone(app_thu.state.engine, 'nen')
        app_thu.state.event_hub = Chuong(lambda: app_thu.state.session_factory())
    return lam


@pytest.fixture
def may_khach(khach_moi):
    return khach_moi()


@pytest.fixture
def may_khach_that(request, monkeypatch):
    """(máy khách, nhà máy phiên) của một máy chủ mà mỗi yêu cầu một kết nối, commit thật — thử nhiều giao dịch cùng lúc. Trong tiến trình
    dữ liệu KHÔNG tự hoàn lại: test tự xóa thứ nó tạo."""
    if HTTP:
        yield request.getfixturevalue('may_khach'), request.getfixturevalue('app_thu').state.session_factory
        return
    from fastapi.testclient import TestClient

    from trung_tam import xac_thuc
    from trung_tam.ung_dung import create_app
    engine = request.getfixturevalue('engine_thu')
    monkeypatch.setattr(xac_thuc, 'check_google', GL.check_google)
    with TestClient(create_app(Config(db_url=request.getfixturevalue('url_thu')), engine=engine), raise_server_exceptions=False) as kh:
        yield kh, sessionmaker(bind=engine, expire_on_commit=False)
    from trung_tam import mo_hinh as M
    with engine.begin() as kn:              # số lần đăng nhập (bao_mat.thu, commit thật) của test này không tính cho test sau
        kn.execute(M.LoginRateLimit.__table__.delete())


@pytest.fixture
def vao(phien, may_khach, monkeypatch):
    """vao(email, vai='nhan_vien', quyen={id địa bàn: 'xem'|'sua'}) → header Authorization của người đó (tạo người nếu chưa có,
    đăng nhập bằng ID token giả — không gọi Google)."""
    from trung_tam import mo_hinh as M
    from trung_tam import xac_thuc
    if not HTTP:
        monkeypatch.setattr(xac_thuc, 'check_google', GL.check_google)

    def _vao(email, vai='nhan_vien', quyen=None, thiet_bi=None):
        nd = phien.query(M.User).filter_by(email=email).one_or_none()
        if nd is None:
            nd = M.User(email=email, vai=vai)
            phien.add(nd)
            phien.flush()
        for db_id, v in (quyen or {}).items():
            phien.add(M.LocalityPermission(nguoi_dung_id=nd.id, dia_ban_id=db_id, vai=v))
        phien.commit()
        r = may_khach.post('/api/v1/dang-nhap/google', json={'id_token': f'gia:{email}',
                                                            'thiet_bi': thiet_bi or {'ten': 'Máy thử', 'loai': 'windows'}})
        assert r.status_code == 200, r.text
        if HTTP:
            may_khach.so_yeu_cau -= 1
        return {'Authorization': f'Bearer {r.json()["phien"]}'}
    return _vao
