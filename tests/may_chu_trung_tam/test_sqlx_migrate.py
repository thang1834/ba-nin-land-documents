"""Migration sqlx (rust/crates/csdl, nhị phân `banin-csdl`) dựng đúng lược đồ của Alembic head (và `danh-dau` đánh dấu CSDL do Alembic dựng): CSDL thử của gói này (engine_thu — vừa
`alembic upgrade head`) so với CSDL thử riêng `<tên>_sqlx` dựng bằng `banin-csdl len` — bảng, cột (thứ tự, kiểu, NOT NULL, mặc định,
identity, collation), ràng buộc, chỉ mục, trigger, hàm, sequence (và cột sở hữu), kiểu enum, domain (kiểu gốc, NOT NULL, mặc định, ràng
buộc), view, rule, policy (kèm role, permissive), extension, chú thích, quyền (ACL của bảng / view / sequence, cột, hàm, kiểu, schema
ngoài public, quyền mặc định), chủ sở hữu (bảng, hàm, kiểu), FORCE RLS — đọc từ pg_catalog, bỏ bảng ghi lượt của mỗi bên (alembic_version, _sqlx_migrations). Thêm revision Alembic mà chưa
thêm migration sqlx tương ứng (hay chưa đổi csdl::ALEMBIC_HEAD) thì đỏ. Alembic (env.py, include_object) không đề nghị xóa
`_sqlx_migrations` khi autogenerate / check trên CSDL đã chạy sqlx.

Cần nhị phân: BANIN_CSDL_RUST=<đường dẫn banin-csdl.exe> (`cargo build -p csdl`); không có thì bỏ qua. Tài khoản của TRUNG_TAM_DB_THU cần
CREATEDB (tạo / xóa CSDL `<tên>_sqlx`)."""

import hashlib
import os
import re
import subprocess
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

ROOT = Path(__file__).resolve().parents[2]
BIEN = 'BANIN_CSDL_RUST'
BANG_GHI_LUOT = ('alembic_version', '_sqlx_migrations')
BANG_SQLX = ('CREATE TABLE _sqlx_migrations (version BIGINT PRIMARY KEY, description TEXT NOT NULL, installed_on TIMESTAMPTZ NOT NULL '
             'DEFAULT now(), success BOOLEAN NOT NULL, checksum BYTEA NOT NULL, execution_time BIGINT NOT NULL)')   # dạng sqlx tạo

# (tên mục, truy vấn) — mỗi dòng một chuỗi so được; schema public
TRUY_VAN = {
    'bang': """SELECT c.relname || ' ' || c.relkind::text || ' ' || c.relpersistence::text || ' rls=' || c.relrowsecurity
                      || ' force=' || c.relforcerowsecurity || ' opt=' || coalesce(array_to_string(c.reloptions, ','), '')
               FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'S', 'f') AND c.relname <> ALL(:bo)""",
    'cot': """SELECT c.relname || '.' || a.attname || ' #' || row_number() OVER (PARTITION BY c.oid ORDER BY a.attnum)
                     || ' ' || format_type(a.atttypid, a.atttypmod) || ' notnull=' || a.attnotnull
                     || ' default=' || coalesce(pg_get_expr(d.adbin, d.adrelid), '') || ' identity=' || a.attidentity::text
                     || ' generated=' || a.attgenerated::text || ' collation=' || coalesce(co.collname, '')
              FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid JOIN pg_namespace n ON n.oid = c.relnamespace
              LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
              LEFT JOIN pg_collation co ON co.oid = a.attcollation AND a.attcollation <> 0
              WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'f') AND a.attnum > 0 AND NOT a.attisdropped
                AND c.relname <> ALL(:bo)""",
    'rang_buoc': """SELECT cl.relname || ' ' || co.conname || ' ' || co.contype::text || ' ' || pg_get_constraintdef(co.oid, true)
                           || ' deferrable=' || co.condeferrable || ' deferred=' || co.condeferred
                    FROM pg_constraint co JOIN pg_class cl ON cl.oid = co.conrelid JOIN pg_namespace n ON n.oid = co.connamespace
                    WHERE n.nspname = 'public' AND cl.relname <> ALL(:bo)""",
    'chi_muc': """SELECT pg_get_indexdef(i.indexrelid) FROM pg_index i JOIN pg_class c ON c.oid = i.indrelid
                  JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relname <> ALL(:bo)""",
    'trigger': """SELECT pg_get_triggerdef(t.oid, true) || ' enabled=' || t.tgenabled::text FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
                  JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND NOT t.tgisinternal""",
    'ham': """SELECT pg_get_functiondef(p.oid) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
              WHERE n.nspname = 'public' AND p.prokind IN ('f', 'p')""",
    'sequence': """SELECT c.relname || ' ' || format_type(s.seqtypid, NULL) || ' ' || s.seqstart || ' ' || s.seqincrement || ' ' || s.seqmin
                          || ' ' || s.seqmax || ' ' || s.seqcache || ' ' || s.seqcycle
                          || ' cua=' || coalesce((SELECT t.relname || '.' || a.attname FROM pg_depend d
                                                  JOIN pg_class t ON t.oid = d.refobjid
                                                  JOIN pg_attribute a ON a.attrelid = d.refobjid AND a.attnum = d.refobjsubid
                                                  WHERE d.objid = c.oid AND d.classid = 'pg_class'::regclass
                                                    AND d.refclassid = 'pg_class'::regclass AND d.deptype IN ('a', 'i')), '')
                   FROM pg_sequence s JOIN pg_class c ON c.oid = s.seqrelid JOIN pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname <> ALL(:bo)""",
    'kieu': """SELECT t.typname || ' ' || t.typtype::text || ' ' || coalesce((SELECT string_agg(e.enumlabel, ',' ORDER BY e.enumsortorder)
                                                                      FROM pg_enum e WHERE e.enumtypid = t.oid), '')
                      || ' acl=' || CASE WHEN t.typtype = 'd' THEN '' ELSE coalesce(t.typacl::text, '') END    -- domain: mục 'domain'
               FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace
               WHERE n.nspname = 'public' AND t.typtype IN ('e', 'd', 'c', 'r')
                 AND NOT EXISTS (SELECT 1 FROM pg_class c WHERE c.oid = t.typrelid AND c.relkind <> 'c')""",
    'view': """SELECT c.relname || ' ' || pg_get_viewdef(c.oid, true) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relkind IN ('v', 'm')""",
    'rule': "SELECT tablename || ' ' || rulename || ' ' || definition FROM pg_rules WHERE schemaname = 'public'",
    'policy': """SELECT tablename || ' ' || policyname || ' ' || permissive || ' ' || cmd || ' roles=' || array_to_string(roles, ',')
                        || ' ' || coalesce(qual, '') || ' ' || coalesce(with_check, '')
                 FROM pg_policies WHERE schemaname = 'public'""",
    'domain': """SELECT t.typname || ' ' || format_type(t.typbasetype, t.typtypmod) || ' notnull=' || t.typnotnull
                        || ' default=' || coalesce(t.typdefault, '') || ' collation=' || coalesce(co.collname, '')
                        || ' acl=' || coalesce(t.typacl::text, '')
                        || ' ' || coalesce((SELECT string_agg(c.conname || ' ' || pg_get_constraintdef(c.oid, true), ',' ORDER BY c.conname)
                                            FROM pg_constraint c WHERE c.contypid = t.oid), '')
                 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace
                 LEFT JOIN pg_collation co ON co.oid = t.typcollation AND t.typcollation <> 0
                 WHERE n.nspname = 'public' AND t.typtype = 'd'""",
    'quyen_bang': """SELECT c.relname || ' ' || c.relkind::text || ' ' || coalesce(c.relacl::text, '')
                     FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                     WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'S', 'f') AND c.relname <> ALL(:bo)""",
    'quyen_cot': """SELECT c.relname || '.' || a.attname || ' ' || a.attacl::text
                    FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public' AND a.attacl IS NOT NULL AND c.relname <> ALL(:bo)""",
    'quyen_ham': """SELECT p.oid::regprocedure::text || ' ' || coalesce(p.proacl::text, '') || ' definer=' || p.prosecdef
                    FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'public'""",
    # schema migration tạo (ngoài public — chủ / quyền của public do cách tạo CSDL quyết, trung_tam/trien_khai, không do migration)
    'quyen_schema': """SELECT nspname || ' ' || pg_get_userbyid(nspowner) || ' ' || coalesce(nspacl::text, '')
                       FROM pg_namespace WHERE nspname NOT IN ('public', 'information_schema') AND left(nspname, 3) <> 'pg_'""",
    'quyen_mac_dinh': """SELECT pg_get_userbyid(d.defaclrole) || ' ' || coalesce(n.nspname, '*') || ' ' || d.defaclobjtype::text
                                || ' ' || d.defaclacl::text
                         FROM pg_default_acl d LEFT JOIN pg_namespace n ON n.oid = d.defaclnamespace""",
    # chủ sở hữu: bảng / view / sequence, hàm, kiểu tự tạo (enum, domain, composite, range)
    'chu': """SELECT 'rel ' || c.relname || ' ' || pg_get_userbyid(c.relowner) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
              WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'S', 'f', 'c') AND c.relname <> ALL(:bo)
              UNION ALL
              SELECT 'ham ' || p.oid::regprocedure::text || ' ' || pg_get_userbyid(p.proowner) FROM pg_proc p
              JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'public'
              UNION ALL
              SELECT 'kieu ' || t.typname || ' ' || pg_get_userbyid(t.typowner) FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace
              WHERE n.nspname = 'public' AND t.typtype IN ('e', 'd', 'r')""",
    'extension': "SELECT extname || ' ' || extversion FROM pg_extension",
    'chu_thich': """SELECT c.relname || '.' || coalesce(a.attname, '') || ' ' || d.description FROM pg_description d
                    JOIN pg_class c ON c.oid = d.objoid AND d.classoid = 'pg_class'::regclass
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    LEFT JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = d.objsubid AND d.objsubid > 0
                    WHERE n.nspname = 'public'""",
}


def luoc_do(engine):
    """{mục: [chuỗi đã sắp]} của schema public."""
    with engine.connect() as kn:
        return {ten: sorted(kn.execute(text(q), {'bo': list(BANG_GHI_LUOT)}).scalars())
                for ten, q in TRUY_VAN.items()}


@pytest.fixture(scope='module')
def nhi_phan():
    p = os.environ.get(BIEN, '')
    if not p or not Path(p).is_file():
        pytest.skip(f'chưa có nhị phân banin-csdl ({BIEN}=<đường dẫn>, cargo build -p csdl)')
    return p


@pytest.fixture
def csdl_sqlx(engine_thu):
    """CSDL thử trống `<tên>_sqlx` cạnh CSDL thử của gói (tạo mới mỗi lần, xóa khi xong)."""
    u = make_url(engine_thu.url.render_as_string(hide_password=False))
    ten = f'{u.database}_sqlx'
    quan = create_engine(u, poolclass=NullPool, isolation_level='AUTOCOMMIT')
    if not quan.connect().execute(text('SELECT rolcreatedb OR rolsuper FROM pg_roles WHERE rolname = current_user')).scalar():
        pytest.skip('tài khoản của TRUNG_TAM_DB_THU thiếu quyền CREATEDB (cần tạo CSDL thử thứ hai)')
    with quan.connect() as kn:
        kn.execute(text(f'DROP DATABASE IF EXISTS "{ten}" WITH (FORCE)'))
        kn.execute(text(f'CREATE DATABASE "{ten}" ENCODING \'UTF8\' TEMPLATE template0'))
    url = u.set(database=ten).render_as_string(hide_password=False)
    engine = create_engine(url, poolclass=NullPool)
    try:
        yield url, engine
    finally:
        engine.dispose()
        with quan.connect() as kn:
            kn.execute(text(f'DROP DATABASE IF EXISTS "{ten}" WITH (FORCE)'))
        quan.dispose()


def _chay(nhi_phan, *argv):
    return subprocess.run([nhi_phan, *argv], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300)


def _cac_migration():
    """[(số, mô tả)] của csdl::CAC_MIGRATION."""
    lib = (ROOT / 'rust' / 'crates' / 'csdl' / 'src' / 'lib.rs').read_text(encoding='utf-8')
    return [(int(so), mo_ta) for so, mo_ta in re.findall(r'\(\s*(\d+),\s*"(\w+)",\s*include_str!', lib)]


def _so_migration():
    """Số migration ở csdl::CAC_MIGRATION (mỗi migration một include_str!)."""
    return (ROOT / 'rust' / 'crates' / 'csdl' / 'src' / 'lib.rs').read_text(encoding='utf-8').count('include_str!("../migrations/')


def test_alembic_head_khop_migration_sqlx():
    from alembic.script import ScriptDirectory

    from trung_tam.csdl import cau_hinh_alembic
    m = re.search(r'pub const ALEMBIC_HEAD: &str = "(\w+)";', (ROOT / 'rust' / 'crates' / 'csdl' / 'src' / 'lib.rs').read_text(encoding='utf-8'))
    assert m, 'thiếu csdl::ALEMBIC_HEAD'
    head = ScriptDirectory.from_config(cau_hinh_alembic()).get_current_head()
    assert m[1] == head, (f'Alembic head {head} nhưng migration sqlx tương ứng {m[1]} — thêm migration rust/crates/csdl/migrations/<NNNN>_*.sql '
                          'cùng lược đồ và đổi ALEMBIC_HEAD (rust/README.md mục CSDL: migration sqlx)')


def _chuan_mac_dinh(s):
    """'cot': PostgreSQL ghi cùng mặc định theo hai dạng tùy DDL viết — Alembic server_default='0' (chuỗi) cho
    '0'::bigint / '0'::double precision, sqlx DEFAULT 0 (số) cho 0. Cùng giá trị, chỉ khác chữ; chuẩn hóa về dạng số
    để so sánh lược đồ không báo lệch giả (giá trị khác nhau thật vẫn lệch)."""
    return re.sub(r"default='([0-9]+(?:\.[0-9]+)?)'::(?:bigint|double precision)", r'default=\1', s)


def _chuan_rang_buoc(s):
    """'rang_buoc': tên ràng buộc PRIMARY KEY khác nhau tùy DDL viết — Alembic đặt tên tường minh pk_<bảng>, sqlx để
    PostgreSQL đặt tên mặc định <bảng>_pkey. Cùng ràng buộc, chỉ khác tên; chuẩn hóa về dạng <bảng>_pkey để so sánh
    lược đồ không báo lệch giả (cột/ràng buộc khác nhau thật vẫn lệch)."""
    return re.sub(r"^(\S+) pk_(\S+) p PRIMARY KEY ", r"\g<1> \g<2>_pkey p PRIMARY KEY ", s)


def _chuan_chi_muc(s):
    """'chi_muc': chỉ mục UNIQUE đứng sau PRIMARY KEY mang tên ràng buộc — Alembic đặt tên tường minh pk_<bảng>,
    sqlx để PostgreSQL đặt tên mặc định <bảng>_pkey. Cùng chỉ mục, chỉ khác tên; chuẩn hóa về dạng <bảng>_pkey để so
    sánh lược đồ không báo lệch giả (cột/chỉ mục khác nhau thật vẫn lệch)."""
    return re.sub(r"^CREATE UNIQUE INDEX pk_(\S+) ON ", r"CREATE UNIQUE INDEX \1_pkey ON ", s)


def test_sqlx_dung_luoc_do_nhu_alembic_head(nhi_phan, engine_thu, csdl_sqlx):
    url, engine = csdl_sqlx
    r = _chay(nhi_phan, 'xem', '--db', url)
    assert r.returncode == 0 and 'chưa chạy' in r.stdout and 'đã chạy' not in r.stdout, r.stderr
    with engine.connect() as kn:                        # xem không tạo bảng ghi lượt
        assert kn.execute(text("SELECT to_regclass('_sqlx_migrations')")).scalar() is None
    r = _chay(nhi_phan, 'len', '--db', url)
    assert r.returncode == 0, r.stderr
    assert '0001 goc: đã chạy' in r.stdout
    assert _chay(nhi_phan, 'len', '--db', url).returncode == 0        # chạy lại: không làm gì
    a, b = luoc_do(engine_thu), luoc_do(engine)
    a['cot'] = [_chuan_mac_dinh(x) for x in a['cot']]
    b['cot'] = [_chuan_mac_dinh(x) for x in b['cot']]
    a['rang_buoc'] = [_chuan_rang_buoc(x) for x in a['rang_buoc']]
    b['rang_buoc'] = [_chuan_rang_buoc(x) for x in b['rang_buoc']]
    a['chi_muc'] = [_chuan_chi_muc(x) for x in a['chi_muc']]
    b['chi_muc'] = [_chuan_chi_muc(x) for x in b['chi_muc']]
    for muc in TRUY_VAN:
        thieu, thua = sorted(set(a[muc]) - set(b[muc])), sorted(set(b[muc]) - set(a[muc]))
        assert not thieu and not thua, f'{muc}: chỉ Alembic có {thieu[:5]}; chỉ sqlx có {thua[:5]}'
    assert len(a['bang']) > 30 and a['trigger'] and a['ham']           # có so thật (không phải hai CSDL trống)
    with engine.connect() as kn:
        assert kn.execute(text('SELECT version, success FROM _sqlx_migrations ORDER BY version')).all() == [
            (n, True) for n in range(1, _so_migration() + 1)]
        assert kn.execute(text("SELECT to_regclass('alembic_version')")).scalar() is None
    with engine_thu.connect() as kn:
        assert kn.execute(text("SELECT to_regclass('alembic_version')")).scalar() is not None


def test_so_luoc_do_bat_lech_quyen_policy_domain(engine_thu, csdl_sqlx):
    """Các mục so thêm (quyền, policy kèm role, domain, force RLS, typacl) bắt được lệch ở THUỘC TÍNH, không chỉ khi có đối tượng mới:
    CSDL thứ hai dựng bằng Alembic head (khớp CSDL thử), tạo sẵn các đối tượng thử (schema, policy, domain, enum, quyền mặc định), chụp
    lược đồ; rồi mỗi lần chỉ đổi một thuộc tính của đối tượng ĐÃ CÓ → đúng mục đó lệch. Bỏ phần đó khỏi câu so thì đỏ. Không cần nhị
    phân Rust."""
    _url, engine = csdl_sqlx
    _alembic_head(engine)
    assert luoc_do(engine) == luoc_do(engine_thu)
    with engine.begin() as kn:
        ham = kn.execute(text("SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
                              "WHERE n.nspname = 'public' AND p.prokind = 'f' ORDER BY 1 LIMIT 1")).scalar()
        for cau in ('CREATE SCHEMA thu_quyen',
                    'CREATE POLICY thu ON dia_ban FOR SELECT TO PUBLIC USING (true)',
                    "CREATE DOMAIN ma_thu AS text NOT NULL DEFAULT 'x' CONSTRAINT ma_thu_khong_rong CHECK (VALUE <> '')",
                    "CREATE TYPE kieu_thu AS ENUM ('a', 'b')",
                    'ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO PUBLIC'):
            kn.execute(text(cau))
    goc = luoc_do(engine)
    doi = [
        ('quyen_bang', 'GRANT SELECT ON TABLE dia_ban TO PUBLIC'),
        ('quyen_cot', 'GRANT SELECT (ma) ON TABLE dia_ban TO PUBLIC'),
        ('quyen_ham', f'REVOKE EXECUTE ON FUNCTION {ham} FROM PUBLIC'),
        ('quyen_schema', 'GRANT USAGE ON SCHEMA thu_quyen TO PUBLIC'),
        ('quyen_mac_dinh', 'ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT INSERT ON TABLES TO PUBLIC'),
        ('policy', 'ALTER POLICY thu ON dia_ban TO CURRENT_USER'),
        ('domain', 'ALTER DOMAIN ma_thu DROP NOT NULL'),
        ('domain', "ALTER DOMAIN ma_thu SET DEFAULT 'y'"),
        ('domain', 'ALTER DOMAIN ma_thu DROP CONSTRAINT ma_thu_khong_rong'),
        ('domain', 'REVOKE USAGE ON DOMAIN ma_thu FROM PUBLIC'),
        ('kieu', 'REVOKE USAGE ON TYPE kieu_thu FROM PUBLIC'),
        ('bang', 'ALTER TABLE dia_ban FORCE ROW LEVEL SECURITY'),
    ]
    for muc, cau in doi:
        with engine.begin() as kn:
            kn.execute(text(cau))
        moi = luoc_do(engine)
        assert [k for k in moi if moi[k] != goc[k]] == [muc], f'{muc}: lệch sai mục sau {cau!r}'
        goc = moi                                       # lần đổi sau so với lược đồ đã đổi tới đây


def _alembic_khong_de_nghi(engine):
    """`alembic check` qua env.py (gắn alembic_version = head trước) không thấy khác biệt nào; compare_metadata KHÔNG qua env.py thì có
    đề nghị xóa `_sqlx_migrations` — include_object của env.py là thứ bỏ nó."""
    from alembic import command
    from alembic.autogenerate import compare_metadata
    from alembic.runtime.migration import MigrationContext

    from trung_tam import mo_hinh as M
    from trung_tam.csdl import cau_hinh_alembic
    with engine.begin() as kn:
        assert kn.execute(text("SELECT to_regclass('_sqlx_migrations')")).scalar() is not None
        command.stamp(cau_hinh_alembic(kn), 'head')
        command.check(cau_hinh_alembic(kn))             # khác biệt → AutogenerateDiffsDetected
        assert [(d[0], d[1].name) for d in compare_metadata(MigrationContext.configure(kn), M.Base.metadata)] == [
            ('remove_table', '_sqlx_migrations')]


def test_alembic_bo_qua_sqlx_migrations_sau_len(nhi_phan, csdl_sqlx):
    """CSDL dựng bằng `banin-csdl len`: autogenerate / check của Alembic không đề nghị xóa bảng ghi lượt của sqlx."""
    url, engine = csdl_sqlx
    r = _chay(nhi_phan, 'len', '--db', url)
    assert r.returncode == 0, r.stderr
    _alembic_khong_de_nghi(engine)


def test_alembic_bo_qua_sqlx_migrations(csdl_sqlx):
    """Như trên, không cần nhị phân Rust: CSDL Alembic head + bảng `_sqlx_migrations` dựng tay (dạng sqlx tạo)."""
    _url, engine = csdl_sqlx
    _alembic_head(engine)
    with engine.begin() as kn:
        kn.execute(text(BANG_SQLX))
    _alembic_khong_de_nghi(engine)


def test_tham_so_sai_ma_2(nhi_phan):
    r = _chay(nhi_phan, 'len')
    assert r.returncode == 2 and r.stderr.startswith('dùng: banin-csdl')


def _alembic_head(engine):
    from alembic import command

    from trung_tam.csdl import cau_hinh_alembic
    with engine.begin() as kn:
        command.upgrade(cau_hinh_alembic(kn), 'head')


def test_danh_dau_csdl_alembic_roi_len_khong_chay_lai(nhi_phan, engine_thu, csdl_sqlx):
    """Bước 2 của cách chuyển: CSDL do Alembic dựng → `danh-dau` ghi đủ `_sqlx_migrations` (không chạy SQL), `len` sau đó không làm gì,
    lược đồ vẫn như Alembic head; chạy lại `danh-dau` thì báo đã đánh dấu."""
    url, engine = csdl_sqlx
    _alembic_head(engine)
    r = _chay(nhi_phan, 'danh-dau', '--db', url)
    assert r.returncode == 0, r.stderr
    assert 'Đã đánh dấu' in r.stdout and '0001 goc: đã chạy' in r.stdout
    with engine.connect() as kn:
        dong = kn.execute(text('SELECT version, description, success, execution_time FROM _sqlx_migrations ORDER BY version')).all()
    assert dong == [(so, mo_ta, True, 0) for so, mo_ta in _cac_migration()]
    r = _chay(nhi_phan, 'len', '--db', url)                 # checksum khớp: sqlx không chạy lại, không báo lệch
    assert r.returncode == 0 and '0001 goc: đã chạy' in r.stdout, r.stderr
    r = _chay(nhi_phan, 'danh-dau', '--db', url)
    assert r.returncode == 0 and 'đã đánh dấu — không ghi thêm' in r.stdout, r.stderr
    assert luoc_do(engine) == luoc_do(engine_thu)
    with engine.connect() as kn:
        assert kn.execute(text('SELECT version_num FROM alembic_version')).scalar() is not None   # Alembic còn nguyên để quay về


def test_danh_dau_tu_choi(nhi_phan, csdl_sqlx):
    url, engine = csdl_sqlx
    r = _chay(nhi_phan, 'danh-dau', '--db', url)            # CSDL trống: không có alembic_version
    assert r.returncode == 1 and 'không có bảng alembic_version' in r.stderr
    _alembic_head(engine)
    with engine.begin() as kn:                              # Alembic ở revision khác head của bộ migration
        kn.execute(text("UPDATE alembic_version SET version_num = 'cu0000000000'"))
    r = _chay(nhi_phan, 'danh-dau', '--db', url)
    assert r.returncode == 1 and 'cu0000000000' in r.stderr
    with engine.connect() as kn:                            # từ chối thì không ghi gì
        assert kn.execute(text("SELECT to_regclass('_sqlx_migrations')")).scalar() is None
    with engine.begin() as kn:                              # bảng ghi lượt có dòng lạ
        kn.execute(text("UPDATE alembic_version SET version_num = :h"), {'h': _head_crate()})
        kn.execute(text(BANG_SQLX))
        kn.execute(text("INSERT INTO _sqlx_migrations VALUES (1, 'goc', now(), TRUE, decode('00', 'hex'), 0)"))
    r = _chay(nhi_phan, 'danh-dau', '--db', url)
    assert r.returncode == 1 and 'dòng khác bộ migration' in r.stderr
    with engine.connect() as kn:                            # từ chối thì dòng cũ còn nguyên
        assert kn.execute(text('SELECT version, description, success, checksum FROM _sqlx_migrations')).all() == [
            (1, 'goc', True, bytes(1))]
    with engine.begin() as kn:                              # đủ số, đúng checksum mà có dòng chưa chạy xong (success = false)
        kn.execute(text('DELETE FROM _sqlx_migrations'))
        for so, mo_ta in _cac_migration():
            kn.execute(text('INSERT INTO _sqlx_migrations VALUES (:s, :m, now(), :x, :c, 0)'),
                       {'s': so, 'm': mo_ta, 'x': so != 1, 'c': _checksum(so, mo_ta)})
    r = _chay(nhi_phan, 'danh-dau', '--db', url)
    assert r.returncode == 1 and 'dòng khác bộ migration' in r.stderr


def _checksum(so, mo_ta):
    """Checksum sqlx của một migration: SHA-384 của SQL."""
    return hashlib.sha384((ROOT / 'rust' / 'crates' / 'csdl' / 'migrations' / f'{so:04}_{mo_ta}.sql').read_bytes()).digest()


def test_len_tu_choi_csdl_alembic_chua_danh_dau(nhi_phan, csdl_sqlx):
    """`len` trên CSDL do Alembic dựng mà chưa `danh-dau` (bảng ghi lượt chưa có, hay có mà trống) → từ chối, không chạy gì; bảng ghi
    lượt có mà trống thì `danh-dau` vẫn đánh dấu được, sau đó `len` chạy bình thường."""
    url, engine = csdl_sqlx
    _alembic_head(engine)
    r = _chay(nhi_phan, 'len', '--db', url)
    assert r.returncode == 1 and 'chạy `banin-csdl danh-dau` trước' in r.stderr
    with engine.connect() as kn:
        assert kn.execute(text("SELECT to_regclass('_sqlx_migrations')")).scalar() is None
    with engine.begin() as kn:
        kn.execute(text(BANG_SQLX))
    r = _chay(nhi_phan, 'len', '--db', url)
    assert r.returncode == 1 and 'chạy `banin-csdl danh-dau` trước' in r.stderr
    r = _chay(nhi_phan, 'danh-dau', '--db', url)            # bảng ghi lượt có mà trống: đánh dấu được
    assert r.returncode == 0 and 'Đã đánh dấu' in r.stdout, r.stderr
    r = _chay(nhi_phan, 'len', '--db', url)
    assert r.returncode == 0, r.stderr
    with engine.connect() as kn:
        assert [x[0] for x in kn.execute(text('SELECT version FROM _sqlx_migrations ORDER BY version'))] == [
            so for so, _ in _cac_migration()]


def _head_crate():
    return re.search(r'pub const ALEMBIC_HEAD: &str = "(\w+)";',
                     (ROOT / 'rust' / 'crates' / 'csdl' / 'src' / 'lib.rs').read_text(encoding='utf-8'))[1]
