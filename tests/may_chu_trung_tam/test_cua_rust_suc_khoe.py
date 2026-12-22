"""GET /api/v1/suc-khoe qua cửa Rust (rust/crates/may_chu/src/tuyen/suc_khoe.rs) so với máy chủ Python.

Không đăng nhập, không cần dữ liệu gieo: chỉ trạng thái migration sqlx trong CSDL thử. CSDL thử của gói này do
`banin-csdl len` dựng nên ĐÃ có bảng `_sqlx_migrations` (7 dòng thật) — fixture `bang_sqlx` lưu lại các dòng đó, xóa
rồi dựng lại bảng trống để chèn các dòng kiểm tra, xong test thì KHÔI PHỤC đúng các dòng đã lưu (không để mất bảng
ghi lượt của CSDL thử chung cho các test khác trong gói, vd test_nen.test_suc_khoe_bao_ban_csdl).

Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật (fixture `may` của test_cua_rust.py).
"""

import re
from pathlib import Path

import pytest
from sqlalchemy import text

from .test_cua_rust import may  # noqa: F401 — fixture máy chủ Python + cửa Rust

# Đúng dạng sqlx tạo (test_sqlx_migrate.BANG_SQLX cũ — file đó đã xóa cùng đợt cắt Alembic vì mục đích so
# Alembic↔sqlx chết cùng Alembic; hằng này ở lại đây vì test này vẫn cần dựng lại bảng ghi lượt).
BANG_SQLX = ('CREATE TABLE _sqlx_migrations (version BIGINT PRIMARY KEY, description TEXT NOT NULL, installed_on TIMESTAMPTZ NOT NULL '
             'DEFAULT now(), success BOOLEAN NOT NULL, checksum BYTEA NOT NULL, execution_time BIGINT NOT NULL)')

GOC = Path(__file__).resolve().parents[2]
DUONG = '/api/v1/suc-khoe'


def _luu_ban(engine_thu):
    """Các dòng hiện tại của `_sqlx_migrations` (để khôi phục sau test) — None khi chưa có bảng."""
    with engine_thu.begin() as kn:
        if kn.execute(text("SELECT to_regclass('_sqlx_migrations')")).scalar() is None:
            return None
        return kn.execute(text('SELECT version, description, installed_on, success, checksum, execution_time '
                               'FROM _sqlx_migrations ORDER BY version')).all()


def _khoi_phuc_ban(engine_thu, da_luu):
    """Dựng lại `_sqlx_migrations` đúng các dòng đã lưu (None: chỉ xóa bảng như trước khi cắt)."""
    with engine_thu.begin() as kn:
        kn.execute(text('DROP TABLE IF EXISTS _sqlx_migrations'))
        if da_luu is None:
            return
        kn.execute(text(BANG_SQLX))
        for v, m, luc, ok, cs, tg in da_luu:
            kn.execute(text('INSERT INTO _sqlx_migrations VALUES (:v, :m, :luc, :ok, :cs, :tg)'),
                       {'v': v, 'm': m, 'luc': luc, 'ok': ok, 'cs': cs, 'tg': tg})


@pytest.fixture
def bang_sqlx(engine_thu):
    """Bảng `_sqlx_migrations` trống (đúng dạng sqlx tạo) trên CSDL thử, xong test khôi phục đúng các dòng đã lưu."""
    da_luu = _luu_ban(engine_thu)
    with engine_thu.begin() as kn:
        kn.execute(text('DROP TABLE IF EXISTS _sqlx_migrations'))
        kn.execute(text(BANG_SQLX))
    yield
    _khoi_phuc_ban(engine_thu, da_luu)


def _dat_ban(engine_thu, cao_nhat):
    """Chèn các dòng migration 1..cao_nhat (đã chạy thành công) + một dòng thất bại ở cao_nhat + 1 (phải bị bỏ qua)."""
    with engine_thu.begin() as kn:
        kn.execute(text('DELETE FROM _sqlx_migrations'))
        for v in range(1, cao_nhat + 1):
            kn.execute(text("INSERT INTO _sqlx_migrations VALUES (:v, 'm', now(), TRUE, decode('00', 'hex'), 0)"), {'v': v})
        kn.execute(text("INSERT INTO _sqlx_migrations VALUES (:v, 'hong', now(), FALSE, decode('00', 'hex'), 0)"),
                   {'v': cao_nhat + 1})


def _goi_ca_hai(m):
    return m.py.get(DUONG), m.rs.get(DUONG)


@pytest.mark.parametrize('cao_nhat, mong', [(7, 'sqlx-0007'), (1, 'sqlx-0001'), (12, 'sqlx-0012')])
def test_suc_khoe_rust_trung_ban_python(may, engine_thu, bang_sqlx, cao_nhat, mong):
    """CSDL ở sqlx-NNNN: hai bản trả đúng từng byte, cửa trả lời (x-banin-cua rust); dòng migration thất bại không tính."""
    _dat_ban(engine_thu, cao_nhat)
    py, rs = _goi_ca_hai(may)
    assert (py.status_code, rs.status_code) == (200, 200), (py.text[:300], rs.text[:300])
    assert rs.headers.get('x-banin-cua') == 'rust'
    assert py.content == rs.content == b'{"ok":true,"ban_csdl":"' + mong.encode() + b'"}'


def test_suc_khoe_rust_khi_chua_chay_migration_nao(may, engine_thu, bang_sqlx):
    """Bảng có mà chưa dòng nào: ban_csdl null ở cả hai bản, cửa trả lời."""
    py, rs = _goi_ca_hai(may)
    assert (py.status_code, rs.status_code) == (200, 200), (py.text[:300], rs.text[:300])
    assert rs.headers.get('x-banin-cua') == 'rust'
    assert py.content == rs.content == b'{"ok":true,"ban_csdl":null}'


def test_suc_khoe_rust_khi_chua_co_bang_sqlx(may, engine_thu):
    """Chưa có bảng _sqlx_migrations: cửa nhường Python — cả hai 503 csdl_loi, cùng thân, không có x-banin-cua."""
    da_luu = _luu_ban(engine_thu)
    try:
        with engine_thu.begin() as kn:
            kn.execute(text('DROP TABLE IF EXISTS _sqlx_migrations'))
        py, rs = _goi_ca_hai(may)
        assert (py.status_code, rs.status_code) == (503, 503), (py.text[:300], rs.text[:300])
        assert 'x-banin-cua' not in rs.headers
        assert py.content == rs.content
        assert py.json() == {'loi': 'Máy chủ chưa tới được cơ sở dữ liệu, hoặc cơ sở dữ liệu chưa tạo bảng.', 'ma': 'csdl_loi'}
    finally:
        _khoi_phuc_ban(engine_thu, da_luu)          # bảng ghi lượt của CSDL thử chung phải còn cho test sau


def test_cau_sql_khop_ban_python():
    """Câu SQL hai bản viết cùng một chuỗi — không cần CSDL, không cần nhị phân Rust."""
    from trung_tam.routers.suc_khoe import VERSION_QUERY
    chu = (GOC / 'rust/crates/may_chu/src/tuyen/suc_khoe.rs').read_text(encoding='utf-8')
    m = re.search(r'const CAU: &str = "([^"]+)";', chu)
    assert m and m.group(1) == VERSION_QUERY
