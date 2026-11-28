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
from trung_tam.cau_hinh import CauHinh
from trung_tam.loi import gan_bo_bat_loi

from . import so_cua
from .conftest import HTTP

URL_GIA = 'postgresql+psycopg://khong_co@127.0.0.1:1/khong_co'
SINH = re.compile(r'[0-9a-f]{16}')


@pytest.fixture
def app_that(request):
    if HTTP:
        return request.getfixturevalue('khach_moi')
    from trung_tam.ung_dung import tao_ung_dung
    return tao_ung_dung(CauHinh(db_url=URL_GIA), engine=create_engine(URL_GIA))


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
    tl = kh.post('/api/v1/dang-nhap/google', content=b'x' * (2 * 1024 * 1024), headers={'X-Request-Id': 'lon-1'})
    assert tl.status_code == 413 and tl.headers['x-request-id'] == 'lon-1'


def _app_nho(cham_ms):
    app = FastAPI()
    gan_bo_bat_loi(app)
    app.add_middleware(quan_sat.GanMaYeuCau, cham_ms=cham_ms)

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


def _engine_ngu():
    engine = create_engine('sqlite://')

    @event.listens_for(engine, 'connect')
    def _ngu(dbapi, _):
        dbapi.create_function('ngu', 1, lambda giay: time.sleep(giay) or 0)
    return engine


def test_truy_van_cham_ghi_ma_yeu_cau_che_chuoi(caplog):
    engine = _engine_ngu()
    quan_sat.gan_truy_van_cham(engine, 5)
    quan_sat.gan_truy_van_cham(engine, 5)                                           # gọi lại: không gắn hai lần

    def chay(cau, ma=''):
        def lam():
            if ma:
                quan_sat.MA.set(ma)
            with engine.connect() as kn:
                kn.execute(text(cau), {'ten': 'Nguyễn Văn A'})
        contextvars.copy_context().run(lam)
    with caplog.at_level(logging.WARNING, 'trung_tam'):
        chay("SELECT ngu(0.03), 'Trần Thị B' AS ten, 'it''s' AS x, :ten AS y", 'yc-1')
        chay('SELECT ngu(0.03)')                                                    # ngoài yêu cầu (luồng nền)
        chay('SELECT 1', 'yc-2')                                                    # nhanh
        quan_sat.gan_truy_van_cham(engine, 0)
        chay('SELECT ngu(0.03)', 'yc-3')                                            # 0 = không ghi
    dong = [r.getMessage() for r in caplog.records]
    assert len(dong) == 2, dong
    assert re.fullmatch(r"truy vấn chậm \d+ ms · mã yc-1 · SELECT ngu\(0\.03\), '\?' AS ten, '\?' AS x, \? AS y", dong[0]), dong
    assert re.fullmatch(r'truy vấn chậm \d+ ms · mã - · SELECT ngu\(0\.03\)', dong[1]), dong
    assert all('Nguyễn' not in d and 'Trần' not in d for d in dong)


def test_rut_gon_cau_sql():
    assert quan_sat.rut_gon("select  *\n  from x\twhere a = 'b''c' and d = 'e'") == "select * from x where a = '?' and d = '?'"
    dai = quan_sat.rut_gon('select ' + 'a, ' * 200)
    assert len(dai) == quan_sat.DAI_CAU + 1 and dai.endswith('…')


def test_mau_ma_hop_le_trung_bo_so_va_cua_rust():
    assert so_cua.MA_HOP_LE.pattern == quan_sat.MA_HOP_LE.pattern
    assert so_cua.HEADER_MA == quan_sat.HEADER.lower() and so_cua.HEADER_MA in so_cua.BO_HEADER
    rs = (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/ma_yeu_cau.rs').read_text('utf-8')
    assert '(1..=64)' in rs and "b'.' | b'_' | b'-'" in rs and 'from_static("x-request-id")' in rs


def test_bien_cham_ms_khai_trong_bang():
    from trung_tam import cau_hinh as CH
    b = next(b for b in CH.BANG if b.ten == 'TRUNG_TAM_CHAM_MS')
    assert (b.thuoc_tinh, b.mac_dinh, CauHinh(db_url='x').cham_ms) == ('cham_ms', 500, 500)
