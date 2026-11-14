"""Môi trường Alembic: lấy chuỗi kết nối theo thứ tự -x db=<url> → config.attributes['connection'] (test truyền kết nối sẵn) →
TRUNG_TAM_DB_URL (trung_tam/cau_hinh.py). So cấu trúc với trung_tam/mo_hinh.Base.metadata khi --autogenerate."""

from alembic import context
from sqlalchemy import create_engine

from trung_tam.cau_hinh import CauHinh
from trung_tam.mo_hinh import Base

cau_hinh_alembic = context.config
metadata = Base.metadata


def _chay(ket_noi):
    context.configure(connection=ket_noi, target_metadata=metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def chay_truc_tuyen():
    ket_noi = cau_hinh_alembic.attributes.get('connection')
    if ket_noi is not None:
        _chay(ket_noi)
        return
    url = context.get_x_argument(as_dictionary=True).get('db') or CauHinh.tu_moi_truong().db_url
    engine = create_engine(url)
    with engine.connect() as ket_noi:
        _chay(ket_noi)
    engine.dispose()


if context.is_offline_mode():
    raise SystemExit('Không hỗ trợ chế độ offline (--sql) — chạy với CSDL thật')
chay_truc_tuyen()
