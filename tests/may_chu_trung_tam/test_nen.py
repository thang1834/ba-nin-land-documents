"""Nền máy chủ trung tâm (GĐ1, PR 1): sức khỏe, dạng lỗi, ràng buộc bảng, migration khớp mô hình, không vào gói Windows."""

import re
from pathlib import Path

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError

from trung_tam import mo_hinh as M

from .conftest import KHOA_LUOT, cho_luot
from .http_that import kiem_csdl_thu

ROOT = Path(__file__).resolve().parents[2]

BANG_NEN = {'nguoi_dung', 'dia_ban', 'thon', 'quyen_dia_ban', 'thiet_bi', 'phien_dang_nhap', 'nhat_ky', 'khoa_lap', 'su_kien'}


def _so_migration_sqlx():
    """Số migration ở csdl::CAC_MIGRATION (mỗi migration một include_str!)."""
    return (ROOT / 'rust' / 'crates' / 'csdl' / 'src' / 'lib.rs').read_text(encoding='utf-8').count('include_str!("../migrations/')


def _ban_csdl_mong_doi():
    """`ban_csdl` của /api/v1/suc-khoe sau khi cắt sang sqlx (phương án (b): "sqlx-NNNN" theo max(version) của
    _sqlx_migrations WHERE success — 0007 là cao nhất hiện tại)."""
    return f"sqlx-{_so_migration_sqlx():04d}"


def test_suc_khoe_bao_ban_csdl(may_khach):
    r = may_khach.get('/api/v1/suc-khoe')
    assert r.status_code == 200 and r.json() == {'ok': True, 'ban_csdl': _ban_csdl_mong_doi()}


def test_dia_chi_la_tra_loi_dung_dang(may_khach):
    r = may_khach.get('/api/v1/khong-co-dau')
    assert r.status_code == 404 and r.json()['ma'] == 'khong_co' and r.json()['loi']
    r = may_khach.post('/api/v1/suc-khoe')
    assert r.status_code == 405 and r.json()['ma'] == 'sai_phuong_thuc'


@pytest.mark.chi_python('gắn thêm một tuyến hỏng vào app')
def test_loi_khong_luong_truoc_co_ma_loi_khong_lo_chu_python(app_thu, may_khach):
    @app_thu.get('/api/v1/thu-loi')
    def _hong():
        raise RuntimeError('chi tiết nội bộ C:\\duong\\dan.py')

    r = may_khach.get('/api/v1/thu-loi')
    than = r.json()
    assert r.status_code == 500 and than['ma'] == 'loi_chuong_trinh' and len(than['ma_loi']) == 6
    assert than['ma_loi'] in than['loi'] and 'RuntimeError' not in r.text and '.py' not in r.text


def test_rang_buoc_bang_nguoi_dung(phien):
    phien.add(M.NguoiDung(email='a@gmail.com'))
    phien.flush()
    nd = phien.query(M.NguoiDung).one()
    assert nd.vai == 'nhan_vien' and nd.phien_ban == 1 and nd.khoa is False and nd.tao_luc is not None
    for sai in (M.NguoiDung(email='A@Gmail.com'), M.NguoiDung(email='b@gmail.com', vai='sep'), M.NguoiDung(email='a@gmail.com')):
        lop = phien.begin_nested()
        phien.add(sai)
        with pytest.raises(IntegrityError):
            phien.flush()
        lop.rollback()


def test_thon_khong_trung_ten_trong_mot_dia_ban(phien):
    db = M.DiaBan(ma='bac_ninh/cam_ly', ten_tinh='Bắc Ninh', ten_xa='Cẩm Lý')
    phien.add(db)
    phien.flush()
    phien.add(M.Thon(dia_ban_id=db.id, ten='Trung Tâm', to_ban_do=['12', '13']))
    phien.flush()
    assert phien.query(M.Thon).one().old_village == {}
    lop = phien.begin_nested()
    phien.add(M.Thon(dia_ban_id=db.id, ten='Trung Tâm'))
    with pytest.raises(IntegrityError):
        phien.flush()
    lop.rollback()


def _chuan_kieu(kieu):
    """Chuỗi kiểu đã chuẩn hóa để so: VARCHAR(320), JSONB, TIMESTAMP WITH TIME ZONE… (bỏ khoảng trắng thừa / sau dấu phẩy)."""
    from sqlalchemy.types import TypeDecorator
    while isinstance(kieu, TypeDecorator):
        kieu = kieu.impl
    # PostgreSQL: FLOAT không ghi độ chính xác chính là DOUBLE PRECISION (kiểu Float của SQLAlchemy biên dịch ra
    # FLOAT, còn inspector đọc lại từ CSDL là DOUBLE PRECISION) — chuẩn hóa để hai bên khớp (12/12/2026).
    return re.sub(r'\bFLOAT\b', 'DOUBLE PRECISION',
                  re.sub(r'\s+', ' ', str(kieu.compile(dialect=postgresql.dialect()))).strip().upper().replace(', ', ','))


def _luoc_do(ket_noi):
    """{bảng: {'cot': {tên: (kiểu, nullable, khóa chính)}, 'duy_nhat': {(cột…)}, 'khoa_ngoai': {(cột…, bảng đích, cột đích…)}}}
    của schema public qua inspector — bỏ bảng ghi lượt của sqlx."""
    insp = inspect(ket_noi)
    ra = {}
    for ten in sorted(insp.get_table_names()):
        if ten == '_sqlx_migrations':
            continue
        # SQLAlchemy 2.1: get_columns() không còn trả khóa 'primary_key' (chỉ còn name/type/nullable/default/
        # autoincrement/comment) — khóa chính lấy qua get_pk_constraint (12/12/2026).
        khoa_chinh = set(insp.get_pk_constraint(ten)['constrained_columns'])
        ra[ten] = {
            'cot': {c['name']: (_chuan_kieu(c['type']), bool(c['nullable']), c['name'] in khoa_chinh)
                    for c in insp.get_columns(ten)},
            'duy_nhat': sorted(tuple(u['column_names']) for u in insp.get_unique_constraints(ten)),
            'khoa_ngoai': sorted((tuple(f['constrained_columns']), f['referred_table'], tuple(f['referred_columns']))
                                 for f in insp.get_foreign_keys(ten)),
        }
    return ra


def _luoc_do_mo_hinh():
    """Lược đồ kỳ vọng từ metadata SQLAlchemy của mo_hinh.py, cùng dạng với _luoc_do (không so mặc định: cùng giá trị mà DDL viết
    khác chữ thì PostgreSQL ghi khác — vd server_default='0' (chuỗi) cho '0'::bigint, sqlx DEFAULT 0 (số) cho 0 — so chữ là lệch giả)."""
    ra = {}
    for ten, bang in M.Base.metadata.tables.items():
        ra[ten] = {
            'cot': {c.name: (_chuan_kieu(c.type), bool(c.nullable), bool(c.primary_key)) for c in bang.columns},
            'duy_nhat': sorted(tuple(c.name for c in u.columns) for u in bang.constraints
                               if u.__class__.__name__ == 'UniqueConstraint'),
            'khoa_ngoai': sorted((tuple(c.name for c in fk.columns), fk.referred_table.name,
                                  tuple(e.column.name for e in fk.elements)) for fk in bang.foreign_key_constraints),
        }
    return ra


def _kiem_luoc_do_khop_mo_hinh(ket_noi):
    """Lược đồ CSDL thử do `banin-csdl len` dựng khớp metadata của mo_hinh.py: đủ bảng, đủ cột (kiểu / nullable / khóa chính),
    ràng buộc duy nhất và khóa ngoại (so theo cột, không theo tên — tên ràng buộc tùy DDL viết)."""
    assert _luoc_do(ket_noi) == _luoc_do_mo_hinh()
    assert BANG_NEN <= set(inspect(ket_noi).get_table_names())


def test_migration_khop_mo_hinh_va_xuong_len_sach(ket_noi):
    """Lược đồ do `banin-csdl len` dựng khớp mo_hinh.py (inspector so với metadata, thay cho autogenerate của Alembic); xóa sạch mọi
    bảng rồi dựng lại từ metadata thì lược đồ vẫn khớp — chạy trong giao dịch của test (PostgreSQL đổi cấu trúc có giao dịch) nên không
    ảnh hưởng test khác. Không còn downgrade: sqlx không hạ cấp, và dựng lại từ đầu bằng DROP SCHEMA + `len` không làm được trong giao
    dịch của test (DROP chưa commit thì tiến trình `len` không thấy; commit thì phá CSDL thử chung của gói) — xóa bảng rồi dựng lại từ
    metadata là cùng ý định (trống → dựng lại → khớp), còn đường `len` thì conftest đã chạy cho mọi test của gói."""
    _kiem_luoc_do_khop_mo_hinh(ket_noi)
    M.Base.metadata.drop_all(ket_noi)
    assert set(inspect(ket_noi).get_table_names()) <= {'_sqlx_migrations'}
    M.Base.metadata.create_all(ket_noi)
    _kiem_luoc_do_khop_mo_hinh(ket_noi)


def test_migration_thon_cu_chuyen_sang_danh_sach_giu_thu_tu(ket_noi):
    """e7a1c5d9b3f2 (17/11/2026): thon.old_village từ JSONB dạng object sang danh sách [{ten, to}] — dòng đang có chuyển đủ (theo thứ tự
    JSONB đang giữ: khóa ngắn trước), mã đọc ra dict đúng thứ tự đã ghi; ghi dict thì CSDL lưu dạng danh sách đúng thứ tự gán. Không còn
    downgrade (sqlx không hạ cấp) nên không hạ cấu trúc để gieo dữ liệu cũ nữa: gieo thẳng dữ liệu dạng object cũ bằng tay rồi kiểm đường
    đọc / ghi — phần chuyển ngược danh sách về object của downgrade cũ không còn cách nào kiểm, cũng không còn ý nghĩa sau khi cắt."""
    db_id = ket_noi.execute(text("INSERT INTO dia_ban (ma, ten_tinh, ten_xa) VALUES ('tinh_t/xa_p', 'T', 'P') RETURNING id")).scalar()
    ket_noi.execute(text("""INSERT INTO thon (dia_ban_id, ten, thon_cu) VALUES (:d, 'Có thôn cũ', CAST(:cu AS jsonb)), (:d, 'Rỗng', '{}')"""),
                    {'d': db_id, 'cu': '{"Xóm Dài Hơn": ["3", "4"], "Giữa": [], "Cũ": ["1"]}'})
    ket_noi.execute(text("INSERT INTO thon (dia_ban_id, ten) VALUES (:d, 'Mặc định')"), {'d': db_id})

    def tho():
        return dict(ket_noi.execute(text('SELECT ten, thon_cu FROM thon')).all())

    assert tho()['Mặc định'] == []    # đọc thô thấy dạng lưu (danh sách, server_default='[]'); {} chỉ là dạng nhìn qua ORM
    assert tho()['Có thôn cũ'] == {'Xóm Dài Hơn': ['3', '4'], 'Giữa': [], 'Cũ': ['1']}      # dữ liệu cũ dạng object, gieo bằng tay
    from sqlalchemy.orm import Session
    with Session(bind=ket_noi, join_transaction_mode='create_savepoint') as p:
        thon = {t.ten: t for t in p.query(M.Thon)}
        assert list(thon['Có thôn cũ'].old_village.items()) == [('Cũ', ['1']), ('Giữa', []), ('Xóm Dài Hơn', ['3', '4'])]
        assert thon['Rỗng'].old_village == thon['Mặc định'].old_village == {}
        thon['Rỗng'].old_village = {'Xóm Dài Hơn': ['9'], 'Cũ': []}             # ghi dict → danh sách đúng thứ tự gán
        thon['Có thôn cũ'].old_village = {'Xóm Dài Hơn': ['3', '4'], 'Giữa': [], 'Cũ': ['1']}       # chỉ đổi thứ tự cũng được ghi lại
        p.commit()
    assert tho()['Rỗng'] == [{'ten': 'Xóm Dài Hơn', 'to': ['9']}, {'ten': 'Cũ', 'to': []}]
    assert [x['ten'] for x in tho()['Có thôn cũ']] == ['Xóm Dài Hơn', 'Giữa', 'Cũ']
    ket_noi.execute(text("INSERT INTO thon (dia_ban_id, ten) VALUES (:d, 'Mặc định mới')"), {'d': db_id})
    with Session(bind=ket_noi, join_transaction_mode='create_savepoint') as p:
        thon = {t.ten: t for t in p.query(M.Thon)}
        assert list(thon['Có thôn cũ'].old_village) == ['Xóm Dài Hơn', 'Giữa', 'Cũ']
        assert thon['Mặc định mới'].old_village == {}


def test_thu_vien_da_ghim():
    """Thư viện riêng của trung_tam/ ghim trong constraints.txt."""
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name

    def doc(tep):
        dong = (d.split('#')[0].strip() for d in Path(tep).read_text(encoding='utf-8').splitlines())
        return [Requirement(d) for d in dong if d]

    ghim = {canonicalize_name(r.name): next(iter(r.specifier)).version for r in doc(ROOT / 'constraints.txt')}
    sai = [str(r) for r in doc(ROOT / 'trung_tam' / 'requirements.txt') if not r.specifier.contains(ghim.get(canonicalize_name(r.name), '0'))]
    assert not sai, f'trung_tam/requirements.txt có gói chưa ghim trong constraints.txt: {sai}'


def test_file_trien_khai_luon_lf_va_goi_du_phan_may_chu_can():
    """File chạy trên máy chủ Linux (trung_tam/trien_khai/*.sh, *.service) phải ra LF kể cả khi `git archive` chạy trên Windows có
    core.autocrlf — bash không chạy file CRLF; và mọi phần mã dua_len.py đóng gói phải có thật trong kho."""
    import importlib.util
    import subprocess
    tk = ROOT / 'trung_tam' / 'trien_khai'
    cac_tep = sorted(p.relative_to(ROOT).as_posix() for p in tk.iterdir() if p.suffix in ('.sh', '.service'))
    assert len(cac_tep) == 8                  # + cai_trinh_duyet.sh (16/11/2026), banin-cua.service (cửa Rust, 23/11/2026), cai_ocr.sh (01/12/2026)
    ra = subprocess.run(['git', 'check-attr', 'eol', '--', *cac_tep], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    assert ra.count('eol: lf') == len(cac_tep), ra
    spec = importlib.util.spec_from_file_location('dua_len_thu', tk / 'dua_len.py')
    dl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dl)
    thieu = [p for p in dl.PHAN_MA if not p.startswith(':') and not (ROOT / p).exists()]
    assert not thieu, f'dua_len.PHAN_MA có đường dẫn không còn trong kho: {thieu}'


def test_cors_chi_cho_nguon_goc_cua_app(may_khach, monkeypatch):
    """Trang giao diện trong app (cửa sổ giao-dien: http://127.0.0.1:8501) gọi thẳng máy chủ bằng fetch: trình duyệt hỏi trước (OPTIONS)
    và chỉ cho trang đọc trả lời khi máy chủ nêu đúng nguồn gốc đó — kể cả trả lời lỗi; trang lạ không được nêu."""
    from trung_tam.cau_hinh import NGUON_GOC_APP, CauHinh
    app = 'http://127.0.0.1:8501'
    hoi = {'Origin': app, 'Access-Control-Request-Method': 'PATCH',
           'Access-Control-Request-Headers': 'authorization,content-type,idempotency-key,x-banin-ban'}
    r = may_khach.options('/api/v1/ra-soat-dong/1', headers=hoi)
    assert r.status_code == 200 and r.headers['access-control-allow-origin'] == app
    cho = r.headers['access-control-allow-headers'].lower()
    assert all(h in cho for h in ('authorization', 'content-type', 'idempotency-key', 'x-banin-ban'))
    assert 'PATCH' in r.headers['access-control-allow-methods'] and 'access-control-allow-credentials' not in r.headers
    r = may_khach.get('/api/v1/toi', headers={'Origin': app})
    assert r.status_code == 401 and r.headers['access-control-allow-origin'] == app and r.json()['ma'] == 'chua_dang_nhap'
    assert 'access-control-allow-origin' not in may_khach.get('/api/v1/toi', headers={'Origin': 'https://trang-la.example'}).headers
    assert may_khach.options('/api/v1/toi', headers={**hoi, 'Origin': 'https://trang-la.example'}).status_code == 400

    monkeypatch.setenv('TRUNG_TAM_DB_URL', 'postgresql+psycopg://x/y')
    monkeypatch.delenv('TRUNG_TAM_NGUON_GOC', raising=False)
    assert CauHinh.tu_moi_truong().nguon_goc == NGUON_GOC_APP
    monkeypatch.setenv('TRUNG_TAM_NGUON_GOC', ' https://a.example , http://127.0.0.1:5173 , * ')
    assert CauHinh.tu_moi_truong().nguon_goc == ('http://127.0.0.1:5173',)   # #1034: nguồn lạ + "*" bị lọc bỏ
    monkeypatch.setenv('TRUNG_TAM_NGUON_GOC', 'https://banin.id.vn,https://app.banin.id.vn,http://localhost:5173')
    assert CauHinh.tu_moi_truong().nguon_goc == ('https://banin.id.vn', 'https://app.banin.id.vn', 'http://localhost:5173')


def test_luong_su_kien_khong_bi_nen_va_may_chu_dung_nhanh(monkeypatch):
    """Hai lỗi chỉ lộ trên máy chủ thật (15/11/2026): Caddy nén luồng sự kiện thì sự kiện nhỏ nằm trong bộ đệm của bộ nén, app không
    nhận được; app đang nghe sự kiện giữ kết nối mở nên uvicorn không đặt hạn dừng thì cập nhật bản mất 90 giây."""
    import threading

    import uvicorn

    from trung_tam import __main__ as chay
    caddy = (ROOT / 'trung_tam' / 'trien_khai' / 'cai_dat.sh').read_text(encoding='utf-8').split('/etc/caddy/Caddyfile <<EOF')[1].split('EOF')[0]
    assert '@nen not path /api/v1/su-kien' in caddy and 'encode @nen ' in caddy
    assert not [d for d in caddy.splitlines() if d.strip().startswith('encode') and '@nen' not in d]      # không còn dòng nén mọi thứ
    don_vi = (ROOT / 'trung_tam' / 'trien_khai' / 'banin-api.service').read_text(encoding='utf-8')
    assert 'TimeoutStopSec=20' in don_vi
    goi = {}
    monkeypatch.setattr(chay, 'create_app', lambda: 'app')
    monkeypatch.setattr(uvicorn, 'run', lambda app, **kw: goi.update(kw, app=app))
    monkeypatch.setattr(chay.daily_report_schedule, 'bat_dau', lambda app: goi.update(lich=app))   # lịch Báo cáo ngày 23:00 bật cùng app
    # hai luồng nền đồng bộ Sheet cũng bật cùng app: phải mock cả hai, không thì luồng thật chạy với app='app' (str), ngủ 300 giây
    # rồi log traceback AttributeError 'str' object has no attribute 'state' mỗi 5 phút suốt lượt Kiểm (nhiễu log, Kiểm #717)
    monkeypatch.setattr(chay.tracking_sheet, 'bat_dau', lambda app: goi.update(so_theo_doi=app))
    monkeypatch.setattr(chay.classification_sheet, 'bat_dau', lambda app: goi.update(phan_loai=app))
    truoc = {luong.ident for luong in threading.enumerate()}
    chay.main(['--cong', '8699'])
    # khóa hồi quy #1145: main() không được để lại luồng nền thật nào (luồng nền mới thêm sau này mà quên mock sẽ đỏ ngay ở đây,
    # thay vì rò sang các test khác rồi log traceback AttributeError mỗi 5 phút suốt lượt Kiểm)
    ro = [luong.name for luong in threading.enumerate() if luong.ident not in truoc and luong.is_alive()]
    assert ro == [], f'luồng nền thật bị rò khỏi test: {ro}'
    assert goi['app'] == goi['lich'] == goi['so_theo_doi'] == goi['phan_loai'] == 'app'
    assert goi['port'] == 8699 and goi['host'] == '127.0.0.1'
    assert 0 < goi['timeout_graceful_shutdown'] <= 10 < 20                 # uvicorn tự cắt trước khi systemd phải dừng hẳn


def test_moi_csdl_thu_chi_mot_luot_pytest_dung_mot_luc(engine_thu):
    """Nhiều phiên làm việc cùng chạy pytest trên một CSDL thử (15/11/2026: hai lần một lượt xóa bảng dưới chân lượt khác): lượt đang
    chạy giữ khóa của CSDL, lượt trước xong thì vào được."""
    khoa = 'SELECT pg_try_advisory_lock(:k)'
    a = engine_thu.connect().execution_options(isolation_level='AUTOCOMMIT')
    b = engine_thu.connect().execution_options(isolation_level='AUTOCOMMIT')
    try:
        assert a.execute(text(khoa), {'k': KHOA_LUOT}).scalar() is False          # chính lượt pytest này đang giữ
        rieng = KHOA_LUOT + 1                                                      # khóa riêng của test: a đóng vai lượt đang chạy
        assert a.execute(text(khoa), {'k': rieng}).scalar() is True
        cau = []
        with pytest.raises(pytest.fail.Exception, match='vẫn đang bị một lượt pytest khác giữ sau 0.3 giây'):
            cho_luot(b, cau.append, khoa=rieng, han=0.3, nhip=0.1)
        assert len(cau) == 1 and 'chờ lượt đó chạy xong' in cau[0]                # báo một lần, không lặp mỗi nhịp
        a.execute(text('SELECT pg_advisory_unlock(:k)'), {'k': rieng})
        cau.clear()
        cho_luot(b, cau.append, khoa=rieng, han=0.3, nhip=0.1)                     # lượt trước xong → vào ngay, không báo gì
        assert cau == []
    finally:
        for kn in (a, b):
            kn.execute(text('SELECT pg_advisory_unlock_all()'))
            kn.close()


@pytest.mark.parametrize('url, duoc', [
    ('postgresql+psycopg://a:b@127.0.0.1:5432/banin_thu', True), ('postgresql+psycopg://a:b@localhost/banin_thu_http', True),
    ('postgresql+psycopg://a:b@127.0.0.1:5432/banin', False), ('postgresql+psycopg://a:b@127.0.0.1:5432/banin_dev', False),
    ('postgresql+psycopg://a:b@127.0.0.1:5432/thuong_tin', False), ('postgresql+psycopg://a:b@129.0.0.1:5432/banin_thu', False)])
def test_chi_xoa_csdl_thu_tren_chinh_may(url, duoc):
    if duoc:
        assert kiem_csdl_thu(url)
    else:
        with pytest.raises(SystemExit, match='không phải CSDL thử'):
            kiem_csdl_thu(url)
