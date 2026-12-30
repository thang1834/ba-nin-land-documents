"""Cổng của phiên CSDL (trung_tam/csdl.py Cong — docs/may-chu-trung-tam.md mục 11): nhiều yêu cầu cùng lúc hơn số kết nối của bể thì xếp
hàng rồi được phục vụ, hoặc nhận 503 `qua_tai` kèm Retry-After — không treo tới hết hạn của bể rồi 500. Dữ liệu giả."""

import asyncio
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import create_engine

from trung_tam import csdl
from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config
from trung_tam.loi import ApiError

pytestmark = pytest.mark.nhieu_ket_noi
QUA_TAI = {'loi': 'Máy chủ đang bận — đợi vài giây rồi thử lại.', 'ma': 'qua_tai', 'thu_lai_sau': 3}


@pytest.fixture
def dia_ban(phien):
    db = M.Locality(ma='t/x', ten_tinh='T', ten_xa='Xã X')
    phien.add(db)
    phien.commit()
    return db


def _tra_loi(s, giay=90):
    """Đọc hết trả lời (yêu cầu gửi Connection: close) → (mã HTTP, phần đầu viết thường)."""
    s.settimeout(giay)
    nd = b''
    while khuc := s.recv(65536):
        nd += khuc
    dau = nd.split(b'\r\n\r\n', 1)[0].decode('latin-1').lower()
    return int(dau.split()[1]), dau


def test_60_yeu_cau_cung_luc_khong_con_500(app_thu, may_khach, dia_chi, vao, dia_ban):
    """Phép đo của mục 11: 60 yêu cầu /dia-ban cùng một lúc, bể 10 kết nối, nhóm luồng 40 — trước khi có cổng 40 yêu cầu nhận 500 sau
    32–38 giây."""
    h = vao('a@gmail.com', quyen={dia_ban.id: 'xem'})
    dc = dia_chi(app_thu)
    dau = f'GET /api/v1/dia-ban HTTP/1.1\r\nHost: x\r\nConnection: close\r\nAuthorization: {h["Authorization"]}\r\n\r\n'.encode()
    luc = time.monotonic()
    ds = [socket.create_connection(dc, 10) for _ in range(60)]
    try:
        for s in ds:
            s.sendall(dau)
        kq = [_tra_loi(s) for s in ds]
    finally:
        for s in ds:
            s.close()
    ma = [m for m, _ in kq]
    assert set(ma) <= {200, 503}, sorted(ma)
    assert all('retry-after:' in d for m, d in kq if m == 503)
    assert ma.count(200) >= 8 and time.monotonic() - luc < 25
    assert may_khach.get('/api/v1/dia-ban', headers=h).status_code == 200


def _dong_cong_day(caplog):
    return [r.getMessage() for r in caplog.records if 'cổng phiên CSDL đầy' in r.getMessage()]


def test_cong_xep_hang_vao_truoc_ra_truoc_het_gio_thi_503(caplog, monkeypatch):
    async def chay():
        cong = csdl.Gate(1, 0.1)
        tra = await cong.enter()
        with pytest.raises(ApiError) as e:
            await cong.enter('GET /a')
        assert (e.value.status, e.value.than()) == (503, QUA_TAI)
        with pytest.raises(ApiError):
            await cong.enter('GET /b')                        # liền sau dòng trước: không ghi thêm dòng nhật ký
        assert _dong_cong_day(caplog) == ['cổng phiên CSDL đầy · GET /a chờ quá 0.1 giây → 503 · đang giữ 1 / 1 chỗ, đang chờ 0 · '
                                          '1 lượt bị từ chối từ dòng trước']
        monkeypatch.setattr(csdl, 'WARN_INTERVAL_SECONDS', 0)
        with pytest.raises(ApiError):
            await cong.enter('GET /c')
        assert _dong_cong_day(caplog)[1:] == ['cổng phiên CSDL đầy · GET /c chờ quá 0.1 giây → 503 · đang giữ 1 / 1 chỗ, đang chờ 0 · '
                                              '2 lượt bị từ chối từ dòng trước']
        cong.wait_seconds, thu_tu = 20, []

        async def cho(i):
            t = await cong.enter()
            thu_tu.append(i)
            return t
        viec = [asyncio.create_task(cho(i)) for i in range(3)]
        await asyncio.sleep(0.05)
        viec[1].cancel()                                    # yêu cầu bị hủy lúc đang chờ: không được trao chỗ
        threading.Thread(target=tra).start()                # trả chỗ từ luồng khác (nha() chạy trong nhóm luồng)
        tra_0 = await viec[0]
        tra()                                               # trả lần nữa không tính
        await asyncio.sleep(0.05)
        assert thu_tu == [0] and not viec[2].done()
        tra_0()
        (await viec[2])()
        assert thu_tu == [0, 2]
        cong.wait_seconds = 0.01
        (await cong.enter())()                                # không chỗ nào bị giữ sót
    asyncio.run(chay())


@pytest.mark.chi_python('giữ chỗ của cổng ngay trong tiến trình')
def test_cong_day_thi_503_con_suc_khoe_va_luong_su_kien_van_tra_loi(app_thu, may_khach, vao, dia_ban, caplog):
    h = vao('a@gmail.com', quyen={dia_ban.id: 'xem'})
    cong = app_thu.state.gate
    assert (cong.slot_count, cong.wait_seconds) == (8, 15)
    cong.slot_count, cong.wait_seconds = 2, 0.3
    giu = [asyncio.run(cong.enter()) for _ in range(2)]
    r = may_khach.get('/api/v1/dia-ban', headers=h)
    assert (r.status_code, r.json(), r.headers['retry-after']) == (503, QUA_TAI, '3')
    assert _dong_cong_day(caplog) == ['cổng phiên CSDL đầy · GET /api/v1/dia-ban chờ quá 0.3 giây → 503 · đang giữ 2 / 2 chỗ, đang chờ 0 · '
                                      '1 lượt bị từ chối từ dòng trước']
    assert may_khach.get('/api/v1/suc-khoe').json()['ok'] is True
    assert may_khach.get('/api/v1/su-kien?mot_lan=1', headers=h).status_code == 200
    cong.wait_seconds = 30                                      # có chỗ trong hạn chờ: xếp hàng rồi được phục vụ
    with ThreadPoolExecutor(1) as ex:
        f = ex.submit(may_khach.get, '/api/v1/dia-ban', headers=h)
        time.sleep(0.3)
        assert not f.done()
        giu.pop()()
        assert f.result(30).status_code == 200
    giu.pop()()
    assert may_khach.get('/api/v1/dia-ban', headers=h).status_code == 200


@pytest.mark.chi_python('thu nhỏ cổng ngay trong tiến trình')
def test_luot_cho_tripod_khong_giu_cho_cua_cong(app_thu, may_khach, vao, dia_ban):
    """Bốn lượt chờ lệnh của điện thoại tripod (long-poll 25 giây) đang mở, cổng chỉ hai chỗ: tuyến khác vẫn vào được."""
    nv = vao('nv@gmail.com', quyen={dia_ban.id: 'sua'})
    dt = vao('nv@gmail.com', thiet_bi={'ten': 'Điện thoại giá', 'loai': 'android'})
    app_thu.state.gate.slot_count, app_thu.state.gate.wait_seconds = 2, 5
    duong = f'/api/v1/dia-ban/{dia_ban.id}/tripod'
    assert may_khach.post(f'{duong}/bat', headers=dt, json={}).status_code == 200
    with ThreadPoolExecutor(4) as ex:
        cho = [ex.submit(may_khach.get, f'{duong}/lenh', headers=dt) for _ in range(4)]
        time.sleep(1)
        assert not any(f.done() for f in cho)
        assert may_khach.get(duong, headers=nv).json()['san_sang'] is True
        assert may_khach.post(f'{duong}/tat', headers=dt).status_code == 200
        assert [f.result(15).status_code for f in cho] == [409] * 4


@pytest.mark.chi_python('app thứ hai với bể kết nối một chỗ')
def test_be_ket_noi_het_cho_thi_503_khong_500(app_thu, khach_moi, vao, dia_ban, url_thu):
    from trung_tam.ung_dung import create_app
    h = vao('a@gmail.com', quyen={dia_ban.id: 'xem'})
    assert app_thu.state.engine.pool.timeout() == csdl.POOL_TIMEOUT_SECONDS
    engine = create_engine(url_thu, pool_size=1, max_overflow=0, pool_timeout=0.3)
    try:
        kh = khach_moi(app=create_app(app_thu.state.config, engine=engine))
        with engine.connect():
            r = kh.get('/api/v1/dia-ban', headers=h)
        assert (r.status_code, r.json(), r.headers['retry-after']) == (503, QUA_TAI, '3')
        assert kh.get('/api/v1/dia-ban', headers=h).status_code == 200
    finally:
        engine.dispose()


def test_cau_hinh_cong_tu_moi_truong(monkeypatch):
    monkeypatch.setenv('TRUNG_TAM_DB_URL', 'postgresql+psycopg://x/y')
    monkeypatch.setattr('trung_tam.cau_hinh.read_env', lambda tep=None: {})
    for ten in ('TRUNG_TAM_YEU_CAU_CUNG_LUC', 'TRUNG_TAM_CHO_CONG_GIAY'):
        monkeypatch.delenv(ten, raising=False)
    ch = Config.from_env()
    assert (ch.max_concurrent_requests, ch.gate_wait_seconds) == (8, 15) == (Config(db_url='x').max_concurrent_requests, Config(db_url='x').gate_wait_seconds)
    monkeypatch.setenv('TRUNG_TAM_YEU_CAU_CUNG_LUC', '4')
    monkeypatch.setenv('TRUNG_TAM_CHO_CONG_GIAY', '1.5')
    ch = Config.from_env()
    assert (ch.max_concurrent_requests, ch.gate_wait_seconds) == (4, 1.5)
    monkeypatch.setenv('TRUNG_TAM_YEU_CAU_CUNG_LUC', '0')                   # 0 thì mọi yêu cầu nhận 503: kẹp về 1
    assert Config.from_env().max_concurrent_requests == 1
