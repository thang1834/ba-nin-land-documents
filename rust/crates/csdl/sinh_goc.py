"""Sinh migration gốc của sqlx (migrations/0001_goc.sql) từ lược đồ Alembic head — chạy MỘT lần khi lập crate (29/11/2026); migration
đã đưa lên máy chủ thì không sinh lại (sqlx kiểm checksum từng migration đã chạy). Thêm migration mới: viết tay
migrations/<NNNN>_<describe>.sql (xem rust/README.md mục *CSDL: migration sqlx*), không chạy lại script này.

    python -X utf8 rust/crates/csdl/sinh_goc.py <CSDL thử>      # tên CSDL có khúc "thu"; XÓA SẠCH schema public của CSDL đó

Chuỗi kết nối lấy từ TRUNG_TAM_DB_THU (đổi tên CSDL thành tham số), pg_dump của PostgreSQL trên máy (PG_DUMP hay
C:/Program Files/PostgreSQL/<bản>/bin/pg_dump.exe). Bỏ khỏi bản dump: lệnh SET / set_config, \restrict, chú thích pg_dump, bảng
alembic_version."""

import os
import re
import subprocess
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(GOC))

from alembic import command  # noqa: E402
from alembic.script import ScriptDirectory  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from trung_tam.cau_hinh import lay  # noqa: E402
from trung_tam.csdl import cau_hinh_alembic  # noqa: E402

RA = Path(__file__).resolve().parent / 'migrations' / '0001_goc.sql'


def pg_dump():
    if os.environ.get('PG_DUMP'):
        return os.environ['PG_DUMP']
    for d in sorted(Path('C:/Program Files/PostgreSQL').glob('*/bin/pg_dump.exe'), reverse=True):
        return str(d)
    return 'pg_dump'


def lam_sach(sql):
    """Bản pg_dump → SQL chạy được bằng sqlx (một chuỗi nhiều lệnh), không còn phần của Alembic."""
    ra, bo, trong_than = [], False, False
    for dong in sql.splitlines():
        if trong_than:                                      # thân hàm ($$ … $$) giữ nguyên từng dòng, cả dòng "--"
            ra.append(dong)
            trong_than = dong.count('$$') % 2 == 0
            continue
        if bo:                                              # bỏ tới hết lệnh (dòng kết thúc bằng ;)
            bo = not dong.rstrip().endswith(';')
            continue
        if (dong.startswith(('SET ', '\\restrict', '\\unrestrict', '--')) or 'set_config(' in dong
                or dong == 'CREATE SCHEMA public;'):
            continue
        trong_than = dong.count('$$') % 2 == 1
        if re.match(r'(CREATE TABLE|ALTER TABLE ONLY) public\.alembic_version\b', dong):
            bo = not dong.rstrip().endswith(';')
            continue
        ra.append(dong)
    sql = re.sub(r'\n{3,}', '\n\n', '\n'.join(ra)).strip() + '\n'
    # `cột IN ('a', 'b')` trên varchar (CHECK, điều kiện chỉ mục): pg_dump in dạng đã phân tích, dựng lại từ dạng đó ra cây biểu thức
    # khác (ARRAY['a'::varchar::text…] thay ARRAY['a'::varchar…]::text[]) — viết lại về dạng IN như Alembic tạo để PostgreSQL lưu y hệt
    return re.sub(r"\(\((\w+)\)::text = ANY \(\(ARRAY\[([^\]]*)\]\)::text\[\]\)\)",
                  lambda m: f"({m[1]} IN ({m[2].replace('::character varying', '')}))", sql)


def main(argv):
    ten = argv[0]
    u = make_url(lay('TRUNG_TAM_DB_THU')).set(database=ten)
    if u.host not in ('127.0.0.1', 'localhost', '::1') or 'thu' not in ten.split('_'):
        raise SystemExit(f'"{ten}" không phải CSDL thử trên máy này')
    engine = create_engine(u)
    with engine.begin() as kn:
        kn.execute(text('DROP SCHEMA public CASCADE'))
        kn.execute(text('CREATE SCHEMA public'))
        command.upgrade(cau_hinh_alembic(kn), 'head')
    engine.dispose()
    head = ScriptDirectory.from_config(cau_hinh_alembic(None)).get_current_head()
    moi = {**os.environ, 'PGPASSWORD': u.password or ''}
    r = subprocess.run([pg_dump(), '--schema-only', '--no-owner', '--no-privileges', '--schema=public', '-h', u.host, '-p', str(u.port or 5432),
                        '-U', u.username, ten], env=moi, capture_output=True, text=True, encoding='utf-8', check=True)
    dau = (f'-- Migration gốc: lược đồ của Alembic head {head} (trung_tam/migrations), sinh bằng rust/crates/csdl/sinh_goc.py\n'
           '-- (pg_dump --schema-only). Không sửa file này khi đã chạy trên máy chủ: sqlx kiểm checksum.\n\n')
    RA.write_text(dau + lam_sach(r.stdout), encoding='utf-8', newline='\n')
    print(f'{RA.name}: Alembic head {head}, {RA.stat().st_size} byte')


if __name__ == '__main__':
    main(sys.argv[1:])
