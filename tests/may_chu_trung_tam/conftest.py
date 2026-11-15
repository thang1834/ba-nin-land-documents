"""Fixture của máy chủ trung tâm (tests/may_chu_trung_tam/) — cần PostgreSQL thử: TRUNG_TAM_DB_THU (biến môi trường hoặc
.secrets/trung_tam.env, tạo bằng trung_tam/tao_csdl_dev.ps1). Không có → mọi test dùng CSDL bỏ qua kèm lý do; test không cần CSDL vẫn chạy.

CSDL thử bị XÓA SẠCH (schema public) đầu mỗi lượt pytest rồi `alembic upgrade head` — đừng trỏ TRUNG_TAM_DB_THU vào CSDL thật.
Mỗi CSDL thử chỉ MỘT lượt pytest dùng một lúc (cho_luot — khóa của PostgreSQL): nhiều phiên làm việc cùng chạy test trên một máy thì
lượt sau chờ lượt trước chạy xong các test của gói này, không xóa bảng dưới chân nhau.
Mỗi test chạy trong một giao dịch ngoài, xong thì rollback: phiên của yêu cầu commit vào savepoint, test sau không thấy gì của test trước."""

import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

sqlalchemy = pytest.importorskip('sqlalchemy', reason='thiếu thư viện máy chủ trung tâm (pip install -r trung_tam/requirements.txt)')
pytest.importorskip('alembic')
pytest.importorskip('psycopg')

from alembic import command                                   # noqa: E402
from sqlalchemy import create_engine, text                    # noqa: E402
from sqlalchemy.orm import sessionmaker                       # noqa: E402

from trung_tam.cau_hinh import CauHinh, lay                   # noqa: E402
from trung_tam.csdl import cau_hinh_alembic                   # noqa: E402


@pytest.fixture(scope='session')
def url_thu():
    url = lay('TRUNG_TAM_DB_THU')
    if not url:
        pytest.skip('chưa có CSDL thử TRUNG_TAM_DB_THU (chạy trung_tam/tao_csdl_dev.ps1 một lần)')
    return url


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


@pytest.fixture(scope='package')
def engine_thu(url_thu, request):
    """Phạm vi là GÓI test này (không phải cả lượt pytest): chạy cả bộ `pytest tests/` thì khóa nhả ngay khi xong các test máy chủ
    trung tâm, không giữ tới hết lượt."""
    engine = create_engine(url_thu)
    giu = engine.connect().execution_options(isolation_level='AUTOCOMMIT')      # kết nối riêng chỉ để giữ khóa
    try:
        cho_luot(giu, lambda cau: _bao(request.config, cau))
        with engine.begin() as kn:
            kn.execute(text('DROP SCHEMA public CASCADE'))
            kn.execute(text('CREATE SCHEMA public'))
            command.upgrade(cau_hinh_alembic(kn), 'head')
        yield engine
    finally:
        giu.execute(text('SELECT pg_advisory_unlock_all()'))     # kết nối trả về bể vẫn mở — phải nhả khóa tường minh
        giu.close()
        engine.dispose()


@pytest.fixture
def ket_noi(engine_thu):
    kn = engine_thu.connect()
    gd = kn.begin()
    yield kn
    gd.rollback()
    kn.close()


@pytest.fixture
def phien(ket_noi):
    """Phiên ORM trong giao dịch của test (dữ liệu chuẩn bị cho test)."""
    p = sessionmaker(bind=ket_noi, join_transaction_mode='create_savepoint', expire_on_commit=False)()
    yield p
    p.close()


@pytest.fixture
def app_thu(ket_noi, url_thu):
    from trung_tam.ung_dung import tao_ung_dung
    app = tao_ung_dung(CauHinh(db_url=url_thu), engine=ket_noi.engine)
    app.state.nha_may_phien = sessionmaker(bind=ket_noi, join_transaction_mode='create_savepoint', expire_on_commit=False)
    app.state.doc_ma_bia = False            # máy chủ đọc mã bìa bằng RapidOCR: chỉ test của nó bật (test_tiep_nhan_sua.py, RapidOCR giả)
    return app


@pytest.fixture
def may_khach(app_thu):
    from fastapi.testclient import TestClient
    with TestClient(app_thu, raise_server_exceptions=False) as kh:
        yield kh


@pytest.fixture
def vao(phien, may_khach, monkeypatch):
    """vao(email, vai='nhan_vien', quyen={id địa bàn: 'xem'|'sua'}) → header Authorization của người đó (tạo người nếu chưa có,
    đăng nhập bằng ID token giả — không gọi Google)."""
    from trung_tam import mo_hinh as M
    from trung_tam import xac_thuc
    monkeypatch.setattr(xac_thuc, 'kiem_google', lambda token, _ids: {'email': token.partition(':')[2], 'email_verified': True})

    def _vao(email, vai='nhan_vien', quyen=None, thiet_bi=None):
        nd = phien.query(M.NguoiDung).filter_by(email=email).one_or_none()
        if nd is None:
            nd = M.NguoiDung(email=email, vai=vai)
            phien.add(nd)
            phien.flush()
        for db_id, v in (quyen or {}).items():
            phien.add(M.QuyenDiaBan(nguoi_dung_id=nd.id, dia_ban_id=db_id, vai=v))
        phien.commit()
        r = may_khach.post('/api/v1/dang-nhap/google', json={'id_token': f'gia:{email}',
                                                            'thiet_bi': thiet_bi or {'ten': 'Máy thử', 'loai': 'windows'}})
        assert r.status_code == 200, r.text
        return {'Authorization': f'Bearer {r.json()["phien"]}'}
    return _vao
