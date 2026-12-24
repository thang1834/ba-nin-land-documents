"""Mọi câu SQL tĩnh của cửa Rust (rust/crates/may_chu, rust/crates/kho_drive) phải chuẩn bị được (PREPARE) trên CSDL thử do `banin-csdl len`
dựng — bắt sai tên bảng / cột / kiểu ngay sau khi đổi lược đồ, không cần gọi từng tuyến. Câu thu từ mã nguồn (cau_sql_rust.py).

PREPARE chỉ phân tích và lập kế hoạch câu, không chạy; xong câu nào DEALLOCATE câu đó. Tham số PostgreSQL không tự đoán được kiểu
(`$1 IS NULL` đứng riêng — sqlx gửi kèm kiểu của giá trị bind) thì khai `text` cho riêng tham số đó rồi chuẩn bị lại.

Câu dựng động và đầu câu QueryBuilder phải có trong hai bảng dưới (BIEN_THE_DONG, DUOI_QB): thêm chỗ dựng câu kiểu mới ở Rust mà chưa
ghi vào đây thì test_thu_du_cau đỏ. Thiếu TRUNG_TAM_DB_THU thì test chuẩn bị câu bỏ qua kèm lý do (như mọi test dùng CSDL thử)."""

import re

import pytest

from . import cau_sql_rust as C

# Câu dựng động (format! / AssertSqlSafe): (tệp, đầu mẫu) → hàm mẫu → các biến thể đem chuẩn bị (None = cùng câu với dòng khác của bảng).
BIEN_THE_DONG = {
    # sheet sổ theo dõi: một cột `gia_tri ->> $n` cho mỗi phần tử COT_THUA (n từ 3) — thử với hai cột
    ('kho_drive/src/sheet/so_theo_doi.rs', 'SELECT {} FROM theo_doi_thua'):
        lambda m: [m.replace('{}', 'gia_tri ->> $3, gia_tri ->> $4')],
    ('kho_drive/src/sheet/so_theo_doi.rs', 'sqlx : : AssertSqlSafe ( sql )'): None,
    # goi.rs: khóa một việc đang giữ (MOT + FOR UPDATE) — ghép hằng nội bộ, không có input người dùng
    ('may_chu/src/tep/goi.rs', 'sqlx : : AssertSqlSafe ( cau )'):
        lambda m: ['SELECT id, dia_ban_id, phien_ocr_id, loai, khoa_trung, tham_so, trang_thai, tien_do, thong_bao, '
                   'ket_qua AS ket_qua, loi, nguoi_tao_id, thiet_bi_nhan_id, so_lan_nhan, '
                   'to_char(han_thue, \'YYYY-MM-DD"T"HH24:MI:SS.USTZH:TZM\') AS han_thue, '
                   'to_char(khong_truoc, \'YYYY-MM-DD"T"HH24:MI:SS.USTZH:TZM\') AS khong_truoc, '
                   'trang_thai = \'dang_lam\' AND han_thue IS NOT NULL AND han_thue < clock_timestamp() AS qua_han, '
                   'to_char(tao_luc, \'YYYY-MM-DD"T"HH24:MI:SS.USTZH:TZM\') AS tao_luc, '
                   'to_char(bat_dau_luc, \'YYYY-MM-DD"T"HH24:MI:SS.USTZH:TZM\') AS bat_dau_luc, '
                   'to_char(xong_luc, \'YYYY-MM-DD"T"HH24:MI:SS.USTZH:TZM\') AS xong_luc FROM viec WHERE id = $1 FOR UPDATE'],
    # ra_soat_dong.rs: danh sách cột cố định nội bộ (cot_ban_ghi!()) — hai biến thể khóa / không khóa
    ('may_chu/src/tuyen/ra_soat_dong.rs', 'SELECT {} FROM ra_soat_dong'):
        lambda m: [m.replace('{}', 'id, phien_ocr_id, bang, ma_dong, ma_ho_so, trang_thai, ghi_chu, '
                                   'gia_tri::text AS gia_tri, may::text AS may, phien_ban')],
    ('may_chu/src/tuyen/ra_soat_dong.rs', 'sqlx : : AssertSqlSafe ( cau )'): None,
    # banin-csdl: hai câu đọc/ghi bảng ghi lượt của sqlx (`_sqlx_migrations`) — CSDL thử do `banin-csdl len` dựng nên bảng đã có,
    # chuẩn bị thật với tên bảng thật (trước đợt cắt Alembic: bảng chưa có nên chỉ liệt kê; test_sqlx_migrate.py chạy thật hai câu
    # này — file đó đã xóa cùng đợt cắt vì mục đích so Alembic↔sqlx chết cùng Alembic)
    ('csdl/src/main.rs', 'sqlx : : AssertSqlSafe ( format ! ( SELECT version, checksum, success FROM {bang}'):
        lambda m: ['SELECT version, checksum, success FROM _sqlx_migrations ORDER BY version'],
    ('csdl/src/main.rs', 'SELECT version, checksum, success FROM {bang}'):
        lambda m: ['SELECT version, checksum, success FROM _sqlx_migrations ORDER BY version'],
    ('csdl/src/main.rs', 'sqlx : : AssertSqlSafe ( format ! ( INSERT INTO {} (version, description'):
        lambda m: ['INSERT INTO _sqlx_migrations (version, description, success, checksum, execution_time) '
                   'VALUES ($1, $2, TRUE, $3, 0)'],
    ('csdl/src/main.rs', 'INSERT INTO {} (version, description'):
        lambda m: ['INSERT INTO _sqlx_migrations (version, description, success, checksum, execution_time) '
                   'VALUES ($1, $2, TRUE, $3, 0)'],
}

# Đầu câu QueryBuilder (và hằng làm đầu câu): (tệp, đuôi của đầu câu) → phần nối thêm tối thiểu cho đủ câu. Điều kiện lọc ghép lúc chạy
# (nhat_ky::dieu_kien, so_theo_doi Doc::dieu_kien, …) chưa phủ — các tuyến đó có test so hai bản.
DUOI_QB = {
    ('may_chu/src/tuyen/lich_su.rs', '<> ALL ('): '$1)))',
    ('may_chu/src/tuyen/so_theo_doi.rs', 'SELECT count(*) FROM theo_doi_thua'): ' WHERE dia_ban_id = $1 AND tab = $2',
    ('may_chu/src/tuyen/so_theo_doi.rs', 'SELECT id, tab, phien_ban, thu_tu, gia_tri FROM theo_doi_thua'):
        ' WHERE dia_ban_id = $1 AND tab = $2 ORDER BY thu_tu, id OFFSET $3 LIMIT $4',
    ('may_chu/src/tuyen/so_theo_doi.rs', 'ARRAY['): 'gia_tri ->> $1]::text[] AS o FROM theo_doi_thua WHERE dia_ban_id = $2',
    ('may_chu/src/tuyen/so_theo_doi.rs', 'FROM theo_doi_thua WHERE'): 'id = ANY($1)',           # hằng COT_DONG (đã có dấu cách cuối)
    ('may_chu/src/tuyen_ghi/nhat_ky_xuat.rs', 'FROM nhat_ky WHERE true'): ' ORDER BY id DESC LIMIT $1',
    # buoc_2 áp sổ: INSERT QueryBuilder push_values 8 cột (lát 5 gỡ Python, #1382)
    ('may_chu/src/viec_nen/buoc_2.rs', 'da_nop_gcn, da_nop_don)'): ' VALUES ($1, $2, $3, $4, $5, $6, $7, $8)',
}

# Câu đã biết không chuẩn bị được: (tệp, đoạn trong câu) → lý do. Câu hỏng thật thì sửa ở Rust, trừ các ngoại lệ dưới đây —
# chúng chỉ chạy được trên CSDL có đúng thứ nó đọc, mà CSDL thử do `banin-csdl len` dựng không có.
# so_do.rs đọc pg_stat_statements (extension tùy chọn, chỉ phục vụ tuyến truy-vấn-chậm); CSDL thử chạy bằng
# role banin_dev (chỉ CREATEDB, không superuser — xem trung_tam/tao_csdl_dev.ps1) nên không cài được extension, hai câu này
# không PREPARE được ở đây. Tuyến chạy thật đã tự hủy savepoint khi extension chưa bật (so_do.rs) nên không phải lỗi code.
# csdl/src/main.rs đọc alembic_version trong lệnh `danh-dau` (chỉ chạy trên CSDL do Alembic dựng, sau khi đã kiểm tra bảng có
# tồn tại); CSDL thử do `banin-csdl len` dựng nên không có bảng này — trước đợt cắt, CSDL thử dựng bằng Alembic nên câu này
# PREPARE được, sau đợt cắt thì không (12/12/2026).
BIET_HONG = {
    ('may_chu/src/tuyen/so_do.rs', 'FROM pg_stat_statements'): 'extension pg_stat_statements chưa bật trên CSDL thử',
    ('csdl/src/main.rs', 'FROM alembic_version'): 'chỉ chạy trên CSDL do Alembic dựng (lệnh danh-dau); CSDL thử do sqlx dựng không có bảng này',
}

KIEU_TEXT = 25          # oid của text


@pytest.fixture(scope='module')
def thu():
    return C.thu_tat_ca()


def _tep(noi):
    return noi.rsplit(':', 1)[0]


def _duoi(noi, sql):
    for (tep, duoi), them in DUOI_QB.items():
        if _tep(noi) == tep and sql.rstrip().endswith(duoi):
            return them
    return None


def test_tach_token_va_mo_macro(tmp_path):
    """Bộ đọc mã: chuỗi thô, `\\` cuối dòng, chú thích lồng, concat! lồng macro tự viết có $crate / literal / expr."""
    tk = C.tach_token('let a = r#"x "y" z"#; /* a /* b */ c */ let b = "m\\\n    n\\t"; // "SELECT bỏ"\nlet c = \'"\';')
    assert [t.gt for t in tk if t.loai == 'chuoi'] == ['x "y" z', 'mn\t']
    assert [t.gt for t in tk if t.loai == 'kytu'] == ['"']
    p = tmp_path / 'a.rs'
    c = C.Crate('thu', {p: '''macro_rules! gio { ($cot:literal) => { concat!("to_char(", $cot, ")") }; }
macro_rules! chon { ($cot:expr, $dk:literal) => { concat!("SELECT ", $cot, " FROM t WHERE ", $dk) }; }
macro_rules! cot { () => { concat!("a, ", $crate::gio!("b")) }; }
macro_rules! hai { ($d:literal) => { [concat!($d, "1"), concat!($d, "2")] }; }
const X: &str = chon!(cot!(), "id = $1");
const H: [&str; 2] = hai!("SELECT ");
fn f() { sqlx::query_as::<_, (i64, i32)>("SET LOCAL x = 1"); sqlx::query(X); let s = format!("SELECT {} FROM t", 1); }'''})
    t = C.Thu()
    C._quet(c, t, c.tep[p], p, 'a.rs')
    assert list(t.tinh) == ['SELECT a, to_char(b) FROM t WHERE id = $1', 'SELECT 1', 'SELECT 2', 'SET LOCAL x = 1']
    assert [m for _, m in t.dong] == ['SELECT {} FROM t']
    assert t.loi_goi == {'chuỗi tại chỗ': 1, 'tên (biến / hằng / phần tử mảng)': 1} and not t.la


def test_macro_nhap_bang_bi_danh(tmp_path):
    """`use crate::a::{chon as chon_a}` + `use crate::b::chon` trong cùng tệp: `chon_a!` mở macro của a, `chon!` mở macro của b (tho_xep.rs)."""
    a, b, x = tmp_path / 'a.rs', tmp_path / 'b.rs', tmp_path / 'x.rs'
    c = C.Crate('thu', {a: 'macro_rules! chon { ($dk:literal) => { concat!("SELECT 1 FROM a", $dk) }; }',
                        b: 'macro_rules! chon { ($kq:expr, $dk:literal) => { concat!("SELECT ", $kq, " FROM b WHERE ", $dk) }; }',
                        x: 'use crate::a::{MayTho, chon as chon_a};\nuse crate::b::{Viec, chon};\n'
                           'fn f() { sqlx::query(chon_a!(" ORDER BY id")); sqlx::query(chon!("k", "id = $1")); }'})
    t = C.Thu()
    C._quet(c, t, c.tep[x], x, 'x.rs')
    assert not t.la, t.la
    assert list(t.tinh) == ['SELECT 1 FROM a ORDER BY id', 'SELECT k FROM b WHERE id = $1']


def test_thu_du_cau(thu):
    """Mọi crate dùng sqlx đều được đọc; mọi lời gọi sqlx đọc được; câu động / đầu câu QueryBuilder đều có trong bảng của test này."""
    co_sqlx = {p.parent.name for p in (C.GOC / 'rust' / 'crates').glob('*/Cargo.toml')
               if re.search(r'^sqlx\b', p.read_text(encoding='utf-8'), re.MULTILINE)}
    assert co_sqlx == set(C.CRATE_SQLX), f'crate có sqlx: {sorted(co_sqlx)} — sửa CRATE_SQLX của cau_sql_rust.py'
    assert not thu.la, 'dạng mã Rust bộ thu chưa đọc được (sửa cau_sql_rust.py):\n' + '\n'.join(thu.la)
    theo_crate = {}
    for cau in thu.tinh.values():
        theo_crate[cau.noi[0].split('/')[0]] = theo_crate.get(cau.noi[0].split('/')[0], 0) + 1
    assert theo_crate.get('may_chu', 0) > 400 and theo_crate.get('kho_drive', 0) > 20, theo_crate
    assert sum(thu.loi_goi.values()) > 500, thu.loi_goi
    thieu = [f'{noi}: {mau[:80]}' for noi, mau in thu.dong
             if not any(_tep(noi) == tep and mau.startswith(dau) for tep, dau in BIEN_THE_DONG)]
    assert not thieu, 'câu SQL dựng động chưa có biến thể trong BIEN_THE_DONG:\n' + '\n'.join(thieu)
    thieu = [f'{c.noi}: …{sql[-60:]}' for sql, c in thu.dau_qb.items() if _duoi(c.noi[0], sql) is None]
    assert not thieu, 'đầu câu QueryBuilder chưa có phần nối trong DUOI_QB:\n' + '\n'.join(thieu)


def _cac_cau(thu):
    """[(nơi, câu đem chuẩn bị)]"""
    ra = []
    for sql, c in thu.tinh.items():
        ra.append((c.noi[0], sql + (_duoi(c.noi[0], sql) or '')))
    for sql, c in thu.dau_qb.items():
        ra.append((c.noi[0], sql + (_duoi(c.noi[0], sql) or '')))
    for noi, mau in thu.dong:
        for (tep, dau), bien in BIEN_THE_DONG.items():
            if _tep(noi) == tep and mau.startswith(dau) and bien is not None:
                ra.extend((noi, s) for s in bien(mau))
    return ra


def _chuan_bi(pg, ten, sql, khai_text=None):
    """PREPARE (giao thức mở rộng, như sqlx) → None khi được, câu lỗi khi hỏng. Tham số không đoán được kiểu → text rồi thử lại
    (đếm vào khai_text)."""
    from psycopg import pq
    kieu = []
    for _ in range(40):
        r = pg.prepare(ten.encode(), sql.encode(), kieu or None)
        if r.status == pq.ExecStatus.COMMAND_OK:
            d = pg.exec_(f'DEALLOCATE {ten}'.encode())
            assert d.status == pq.ExecStatus.COMMAND_OK, d.error_message
            if kieu and khai_text is not None:
                khai_text.append(ten)
            return None
        loi = r.error_message.decode(errors='replace').strip()
        m = re.search(r'\$(\d+)', loi)
        if r.error_field(pq.DiagnosticField.SQLSTATE) == b'42P18' and m:
            n = int(m.group(1))
            kieu.extend([0] * (n - len(kieu)))
            if kieu[n - 1] == KIEU_TEXT:
                return loi
            kieu[n - 1] = KIEU_TEXT
            continue
        return loi
    return 'quá nhiều lần thử kiểu tham số'


def test_moi_cau_chuan_bi_duoc(thu, engine_thu):
    cau = _cac_cau(thu)
    goc = engine_thu.raw_connection()
    try:
        kn = goc.driver_connection
        kn.autocommit = True                # mỗi PREPARE ngoài giao dịch: câu hỏng không làm hỏng câu sau
        assert 'cot_khong_co' in _chuan_bi(kn.pgconn, 'kiem_rust_sai', 'SELECT cot_khong_co FROM dia_ban WHERE id = $1')
        hong, khai_text = [], []
        for i, (noi, sql) in enumerate(cau):
            loi = _chuan_bi(kn.pgconn, f'kiem_rust_{i}', sql, khai_text)
            if loi and not any(_tep(noi) == tep and doan in sql for tep, doan in BIET_HONG):
                hong.append(f'{noi}: {loi}\n    {" ".join(sql.split())[:300]}')
        kn.autocommit = False
    finally:
        goc.close()
    assert not hong, f'{len(hong)}/{len(cau)} câu SQL của Rust không chuẩn bị được trên CSDL thử:\n' + '\n'.join(hong)
    print(f'\n{len(cau)} câu SQL của Rust chuẩn bị được ({len(khai_text)} câu phải khai text cho tham số không đoán được kiểu)')
