"""Môi trường Alembic: lấy chuỗi kết nối theo thứ tự -x db=<url> → config.attributes['connection'] (test truyền kết nối sẵn) →
TRUNG_TAM_DB_URL (trung_tam/cau_hinh.py). So cấu trúc với trung_tam/mo_hinh.Base.metadata khi --autogenerate / `alembic check` — bỏ
qua bảng ghi lượt `_sqlx_migrations` của migration sqlx (rust/crates/csdl, `banin-csdl len|danh-dau`) để revision mới không đề nghị xóa
nó (bao_gom)."""

from alembic import context
from sqlalchemy import create_engine

from trung_tam.cau_hinh import CauHinh
from trung_tam.mo_hinh import Base

cau_hinh_alembic = context.config
metadata = Base.metadata
BANG_NGOAI = frozenset({'_sqlx_migrations'})         # bảng ghi lượt của sqlx — không thuộc mo_hinh, Alembic không quản


def bao_gom(doi_tuong, ten, loai, da_phan_chieu, so_voi):
    """include_object của autogenerate: bỏ bảng ngoài (BANG_NGOAI) có trong CSDL mà mo_hinh không có."""
    return not (loai == 'table' and ten in BANG_NGOAI)


def _chay(ket_noi):
    context.configure(connection=ket_noi, target_metadata=metadata, compare_type=True, include_object=bao_gom)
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
