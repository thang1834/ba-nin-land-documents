"""Quan sát tối thiểu (trung_tam/quan_sat.py — docs/ke-hoach-cai-thien.md PC-1): mã yêu cầu ở header X-Request-Id của mọi trả lời (giữ mã
hợp lệ người gọi gửi, không thì sinh), dòng nhật ký lỗi 500 / yêu cầu chậm / truy vấn chậm mang mã đó và không mang dữ liệu của yêu cầu.
Không cần CSDL thử: app thật dựng với engine không kết nối (như test_bao_mat.py), truy vấn chậm thử trên SQLite trong bộ nhớ. Chế độ HTTP
thật (BANIN_THU_LENH = cửa Rust) chạy được test đầu — cửa phải trả cùng header."""

import asyncio
import contextvars
import logging
import re
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text

from trung_tam import quan_sat
from trung_tam.cau_hinh import Config
from trung_tam.loi import attach_error_handler

from . import so_cua
from .conftest import HTTP

URL_GIA = 'postgresql+psycopg://khong_co@127.0.0.1:1/khong_co'
SINH = re.compile(r'[0-9a-f]{16}')


@pytest.fixture
def app_that(request):
    if HTTP:
        return request.getfixturevalue('khach_moi')
    from trung_tam.ung_dung import create_app
    return create_app(Config(db_url=URL_GIA), engine=create_engine(URL_GIA))


def _khach(app):
    return app() if HTTP else TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize('duong', ['/api/v1/web/ban', '/api/v1/khong-co', '/lam-viec/khong-co.js'])
def test_moi_tra_loi_co_ma_yeu_cau(app_that, duong):
    kh = _khach(app_that)
    for gui, giu in ((None, False), ('ab-1.C_2', True), ('x' * 64, True), ('x' * 65, False), ('a b', False), ('a/b', False),
                     ('có'.encode(), False), ('', False)):
        tl = kh.get(duong, headers={} if gui is None else {'X-Request-Id': gui})
        ma = tl.headers.get_list('x-request-id')
        assert len(ma) == 1, (gui, tl.headers)
        assert ma[0] == gui if giu else SINH.fullmatch(ma[0]), (gui, ma)
    assert kh.get(duong).headers['x-request-id'] != kh.get(duong).headers['x-request-id']     # mỗi yêu cầu một mã


def test_cors_va_413_cung_co_ma(app_that):
    kh = _khach(app_that)
    tl = kh.options('/api/v1/toi', headers={'Origin': 'http://tauri.localhost', 'Access-Control-Request-Method': 'GET', 'X-Request-Id': 'cors-1'})
    assert tl.status_code == 200 and tl.headers['x-request-id'] == 'cors-1'
    # không dùng tuyến đăng nhập: nó đếm số lần ở CSDL trước khi xét cỡ thân (bao_mat.thu), app ở đây không có CSDL
    tl = kh.post('/api/v1/khong-co', content=b'x' * (2 * 1024 * 1024), headers={'X-Request-Id': 'lon-1'})
    assert tl.status_code == 413 and tl.headers['x-request-id'] == 'lon-1'


def _app_nho(slow_ms, metrics=None):
    app = FastAPI()
    attach_error_handler(app)
    app.add_middleware(quan_sat.AssignRequestId, slow_ms=slow_ms, metrics=metrics)

    @app.get('/hong')
    def hong():
        raise RuntimeError('Nguyễn Văn Bí Mật')

    @app.get('/cham/{ma_ho_so}')
    async def cham(ma_ho_so: str):
        await asyncio.sleep(0.03)
        return {'ma': ma_ho_so}
    return app


def test_loi_500_mang_ma_yeu_cau(caplog):
    with TestClient(_app_nho(0), raise_server_exceptions=False) as kh, caplog.at_level(logging.ERROR, 'trung_tam'):
        tl = kh.get('/hong', headers={'X-Request-Id': 'loi-500-a'})
        tl2 = kh.get('/hong')
    assert tl.status_code == 500 and tl.headers['x-request-id'] == 'loi-500-a'
    assert tl.json()['ma_loi'] in tl.json()['loi']                                  # câu báo vẫn như cũ (mã lỗi 6 ký tự)
    assert SINH.fullmatch(tl2.headers['x-request-id'])
    dong = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
    assert dong[0] == f'lỗi {tl.json()["ma_loi"]} · GET /hong · mã loi-500-a'
    assert dong[1].endswith(f'· mã {tl2.headers["x-request-id"]}')


def test_yeu_cau_cham_ghi_mau_tuyen_khong_ghi_du_lieu(caplog):
    with caplog.at_level(logging.WARNING, 'trung_tam'):
        with TestClient(_app_nho(10)) as kh:
            tl = kh.get('/cham/CHUACOGIAY_07519?ten=Nguyen+Van+A', headers={'X-Request-Id': 'cham-1'})
        with TestClient(_app_nho(0)) as kh:
            kh.get('/cham/khong-ghi')
    assert tl.status_code == 200 and tl.headers['x-request-id'] == 'cham-1'
    dong = [r.getMessage() for r in caplog.records]
    assert len(dong) == 1, dong
    assert re.fullmatch(r'yêu cầu chậm \d+ ms · GET /cham/\{ma_ho_so\} → 200 · mã cham-1', dong[0]), dong
    assert 'CHUACOGIAY' not in dong[0] and 'Nguyen' not in dong[0]


def test_so_do_dem_mau_tuyen_loi_500_va_cham():
    so_do = quan_sat.Metrics()
    with TestClient(_app_nho(10, so_do), raise_server_exceptions=False) as kh:
        kh.get('/cham/HS_BI_MAT_1?ten=Nguyen')
        kh.get('/cham/HS_BI_MAT_2')
        kh.get('/hong')
        kh.get('/khong-co')
        kh.request('BIMAT1', '/khong-co')
    ds = {t['tuyen']: t for t in so_do.snapshot()}
    assert set(ds) == {'GET /cham/{ma_ho_so}', 'GET /hong', 'GET ?', 'KHAC ?'}, ds           # mẫu tuyến: không mã hồ sơ, không truy vấn
    assert ds['GET /cham/{ma_ho_so}']['so'] == 2 and ds['GET /cham/{ma_ho_so}']['cham'] == 2 and ds['GET /cham/{ma_ho_so}']['loi_5xx'] == 0
    assert ds['GET /cham/{ma_ho_so}']['lon_nhat_ms'] >= ds['GET /cham/{ma_ho_so}']['tb_ms'] >= 10
    assert (ds['GET /hong']['so'], ds['GET /hong']['loi_5xx']) == (1, 1)            # lỗi chưa bắt: Starlette trả 500 ngoài middleware
    assert (ds['GET ?']['so'], ds['GET ?']['loi_5xx']) == (1, 0)
    assert next(iter(ds)) == 'GET /cham/{ma_ho_so}'                                 # tổng thời gian lớn trước


def _engine_ngu():
    engine = create_engine('sqlite://')

    @event.listens_for(engine, 'connect')
    def _ngu(dbapi, _):
        dbapi.create_function('ngu', 1, lambda giay: time.sleep(giay) or 0)
    return engine


def test_truy_van_cham_ghi_ma_yeu_cau_che_chuoi(caplog):
    engine = _engine_ngu()
    quan_sat.attach_slow_query(engine, 5)
    quan_sat.attach_slow_query(engine, 5)                                           # gọi lại: không gắn hai lần

    def chay(cau, ma=''):
        def lam():
            if ma:
                quan_sat.REQUEST_ID.set(ma)
            with engine.connect() as kn:
                kn.execute(text(cau), {'ten': 'Nguyễn Văn A'})
        contextvars.copy_context().run(lam)
    with caplog.at_level(logging.WARNING, 'trung_tam'):
        chay("SELECT ngu(0.03), 'Trần Thị B' AS ten, 'it''s' AS x, :ten AS y", 'yc-1')
        chay('SELECT ngu(0.03)')                                                    # ngoài yêu cầu (luồng nền)
        chay('SELECT 1', 'yc-2')                                                    # nhanh
        quan_sat.attach_slow_query(engine, 0)
        chay('SELECT ngu(0.03)', 'yc-3')                                            # 0 = không ghi
    dong = [r.getMessage() for r in caplog.records]
    assert len(dong) == 2, dong
    assert re.fullmatch(r"truy vấn chậm \d+ ms · mã yc-1 · SELECT ngu\(0\.03\), '\?' AS ten, '\?' AS x, \? AS y", dong[0]), dong
    assert re.fullmatch(r'truy vấn chậm \d+ ms · mã - · SELECT ngu\(0\.03\)', dong[1]), dong
    assert all('Nguyễn' not in d and 'Trần' not in d for d in dong)


def test_nhat_ky_truy_cap_khong_ghi_chuoi_truy_van(monkeypatch):
    """Máy thật chạy uvicorn mức info (__main__.py): dòng uvicorn.access có mặt trong journald — đường dẫn không được mang ?q=<tên chủ>,
    ?token=…; vé tải vẫn bị che. Dựng đúng như main() (bộ lọc gắn ở đó), dòng in qua AccessFormatter của uvicorn."""
    import io

    import uvicorn
    from uvicorn.logging import AccessFormatter

    import trung_tam.__main__ as chinh
    monkeypatch.setattr(chinh, 'create_app', lambda: None)
    for m in (chinh.daily_report_schedule, chinh.tracking_sheet, chinh.classification_sheet):
        monkeypatch.setattr(m, 'bat_dau', lambda _app: None)
    goi = {}
    monkeypatch.setattr(uvicorn, 'run', lambda _app, **kw: goi.update(kw))
    log = logging.getLogger('uvicorn.access')
    cu = (list(log.filters), list(log.handlers), log.level, log.propagate)
    ra = io.StringIO()
    try:
        chinh.main([])
        assert goi['log_level'] == 'info'
        h = logging.StreamHandler(ra)
        h.setFormatter(AccessFormatter('%(client_addr)s - "%(request_line)s" %(status_code)s', use_colors=False))
        log.handlers[:], log.propagate = [h], False
        log.setLevel(logging.INFO)
        for duong in ('/api/v1/ban-do/tim-chu?q=Nguyễn Văn A', '/api/v1/so-theo-doi?tim=Trần&gcn=CS 123',
                      '/api/v1/chia-gop/nap?token=bimat', '/api/v1/tai-zip-chia/VeBiMat123?x=1', '/api/v1/viec', '/?'):
            log.info('%s - "%s %s HTTP/%s" %d', '1.2.3.4:5', 'GET', duong, '1.1', 200)
    finally:
        log.filters[:], log.handlers[:] = cu[0], cu[1]
        log.setLevel(cu[2])
        log.propagate = cu[3]
    dong = ra.getvalue().splitlines()
    assert dong == ['1.2.3.4:5 - "GET /api/v1/ban-do/tim-chu HTTP/1.1" 200 OK', '1.2.3.4:5 - "GET /api/v1/so-theo-doi HTTP/1.1" 200 OK',
                    '1.2.3.4:5 - "GET /api/v1/chia-gop/nap HTTP/1.1" 200 OK', '1.2.3.4:5 - "GET /api/v1/tai-zip-chia/… HTTP/1.1" 200 OK',
                    '1.2.3.4:5 - "GET /api/v1/viec HTTP/1.1" 200 OK', '1.2.3.4:5 - "GET / HTTP/1.1" 200 OK'], dong


def test_rut_gon_cau_sql():
    assert quan_sat.shorten("select  *\n  from x\twhere a = 'b''c' and d = 'e'") == "select * from x where a = '?' and d = '?'"
    dai = quan_sat.shorten('select ' + 'a, ' * 200)
    assert len(dai) == quan_sat.MAX_SQL_LENGTH + 1 and dai.endswith('…')


@pytest.mark.parametrize('cau, mong', [
    ('select * from x where cccd = 001234567890 and id = 42 limit 50', 'select * from x where cccd = ? and id = 42 limit 50'),
    ('select $$CCCD 001234567890 Nguyễn$$, $1', "select '?', $1"),
    ("select $t$a$$b 001234567890 'x'$t$ from y", "select '?' from y"),
    ("select E'it\\'s 001234567890 ''Trần''' , e'a\\\\', col12345", "select '?' , '?', col12345"),
    ("insert into t values ('a''b', 79123456789012)", "insert into t values ('?', ?)"),
])
def test_rut_gon_che_so_dai_va_chuoi_dac_biet(cau, mong):
    """CCCD 12 số ghép thẳng vào câu (số trần, trong $$…$$ / $tag$…$tag$, trong E'…' có \\' và '') không lọt ra nhật ký / số đo."""
    kq = quan_sat.shorten(cau)
    assert kq == mong
    assert '001234567890' not in kq and 'Nguyễn' not in kq and 'Trần' not in kq


def test_mau_ma_hop_le_trung_bo_so_va_cua_rust():
    assert so_cua.MA_HOP_LE.pattern == quan_sat.VALID_REQUEST_ID.pattern
    assert so_cua.HEADER_MA == quan_sat.HEADER.lower() and so_cua.HEADER_MA in so_cua.BO_HEADER
    rs = (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/ma_yeu_cau.rs').read_text('utf-8')
    assert '(1..=64)' in rs and "b'.' | b'_' | b'-'" in rs and 'from_static("x-request-id")' in rs


def test_bien_cham_ms_khai_trong_bang():
    from trung_tam import cau_hinh as CH
    b = next(b for b in CH.ENV_TABLE if b.name == 'TRUNG_TAM_CHAM_MS')
    assert (b.attribute, b.default, Config(db_url='x').slow_ms) == ('cham_ms', 500, 500)


def test_so_do_ghi_tep_cho_kiem_tra(tmp_path, monkeypatch):
    """TRUNG_TAM_SO_DO_TEP (PC-1): sau một yêu cầu, tối đa SNAPSHOT_INTERVAL_SECONDS giây một lần, ghi ảnh số đo (pid, tu_luc, tu_choi, tuyen: [số,
    5xx, chậm, tổng ms, lớn nhất ms]) — dạng kiem-tra đọc; không đặt thì không ghi; thư mục không ghi được thì yêu cầu không hỏng."""
    import json
    import os
    tep = tmp_path / 'so_do.json'
    so_do = quan_sat.Metrics(str(tep), lambda: 2)
    so_do.record('GET /a', 200, 12.5, False)
    d = json.loads(tep.read_text(encoding='utf-8'))
    assert d['pid'] == os.getpid() and d['tu_luc'] == so_do.started_at and d['tu_choi'] == 2 and d['tuyen'] == {'GET /a': [1, 0, 0, 12.5, 12.5]}
    so_do.record('GET /a', 503, 7.5, True)
    assert json.loads(tep.read_text(encoding='utf-8'))['tuyen'] == {'GET /a': [1, 0, 0, 12.5, 12.5]}        # chưa tới lượt ghi
    monkeypatch.setattr(quan_sat, 'SNAPSHOT_INTERVAL_SECONDS', 0)
    so_do.record('POST /b', 200, 1.0, False)
    assert json.loads(tep.read_text(encoding='utf-8'))['tuyen'] == {'GET /a': [2, 1, 1, 20.0, 12.5], 'POST /b': [1, 0, 0, 1.0, 1.0]}
    assert not (tmp_path / 'so_do.json.tmp').exists()
    quan_sat.Metrics(str(tmp_path / 'khong_co' / 'x.json')).record('GET /a', 200, 1.0, False)       # không ném lỗi
    khong = quan_sat.Metrics()
    khong.record('GET /a', 200, 1.0, False)
    assert khong.snapshot_path is None and sorted(p.name for p in tmp_path.iterdir()) == ['so_do.json']
