"""Fixture của máy chủ trung tâm (tests/may_chu_trung_tam/) — cần PostgreSQL thử: TRUNG_TAM_DB_THU (biến môi trường hoặc
.secrets/trung_tam.env, tạo bằng trung_tam/tao_csdl_dev.ps1). Không có → mọi test dùng CSDL bỏ qua kèm lý do; test không cần CSDL vẫn chạy.

CSDL thử bị XÓA SẠCH (schema public) đầu mỗi lượt pytest rồi `alembic upgrade head` — đừng trỏ TRUNG_TAM_DB_THU vào CSDL thật.
Mỗi test chạy trong một giao dịch ngoài, xong thì rollback: phiên của yêu cầu commit vào savepoint, test sau không thấy gì của test trước."""

import sys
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


@pytest.fixture(scope='session')
def engine_thu(url_thu):
    engine = create_engine(url_thu)
    with engine.begin() as kn:
        kn.execute(text('DROP SCHEMA public CASCADE'))
        kn.execute(text('CREATE SCHEMA public'))
        command.upgrade(cau_hinh_alembic(kn), 'head')
    yield engine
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
