"""Nền máy chủ trung tâm (GĐ1, PR 1): sức khỏe, dạng lỗi, ràng buộc bảng, migration khớp mô hình, không vào gói Windows."""

from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from trung_tam import mo_hinh as M
from trung_tam.csdl import cau_hinh_alembic

from .conftest import KHOA_LUOT, cho_luot
from .http_that import kiem_csdl_thu

ROOT = Path(__file__).resolve().parents[2]

BANG_NEN = {'nguoi_dung', 'dia_ban', 'thon', 'quyen_dia_ban', 'thiet_bi', 'phien_dang_nhap', 'nhat_ky', 'khoa_lap', 'su_kien'}


def _head():
    return ScriptDirectory.from_config(cau_hinh_alembic()).get_current_head()


def test_suc_khoe_bao_ban_csdl(may_khach):
    r = may_khach.get('/api/v1/suc-khoe')
    assert r.status_code == 200 and r.json() == {'ok': True, 'ban_csdl': _head()}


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
    assert phien.query(M.Thon).one().thon_cu == {}
    lop = phien.begin_nested()
    phien.add(M.Thon(dia_ban_id=db.id, ten='Trung Tâm'))
    with pytest.raises(IntegrityError):
        phien.flush()
    lop.rollback()


def test_migration_khop_mo_hinh_va_xuong_len_sach(ket_noi):
    """Bản migration mới nhất tạo đúng các bảng của mo_hinh.py (autogenerate không thấy khác gì); downgrade base xóa sạch, upgrade
    head dựng lại — chạy trong giao dịch của test (PostgreSQL đổi cấu trúc có giao dịch) nên không ảnh hưởng test khác."""
    assert compare_metadata(MigrationContext.configure(ket_noi), M.Base.metadata) == []
    assert BANG_NEN <= set(inspect(ket_noi).get_table_names())
    from alembic import command
    command.downgrade(cau_hinh_alembic(ket_noi), 'base')
    assert set(inspect(ket_noi).get_table_names()) <= {'alembic_version'}
    command.upgrade(cau_hinh_alembic(ket_noi), 'head')
    assert BANG_NEN <= set(inspect(ket_noi).get_table_names())
    assert ket_noi.execute(text('SELECT version_num FROM alembic_version')).scalar() == _head()


def test_migration_thon_cu_chuyen_sang_danh_sach_giu_thu_tu(ket_noi):
    """e7a1c5d9b3f2 (17/11/2026): thon.thon_cu từ JSONB dạng object sang danh sách [{ten, to}] — dòng đang có chuyển đủ (theo thứ tự
    JSONB đang giữ: khóa ngắn trước), mã đọc ra dict đúng thứ tự đã ghi; downgrade đưa về lại dạng object."""
    from alembic import command
    from sqlalchemy.orm import Session
    ch = cau_hinh_alembic(ket_noi)
    command.downgrade(ch, 'd2b7f4a9c6e1')
    db_id = ket_noi.execute(text("INSERT INTO dia_ban (ma, ten_tinh, ten_xa) VALUES ('tinh_t/xa_p', 'T', 'P') RETURNING id")).scalar()
    ket_noi.execute(text("""INSERT INTO thon (dia_ban_id, ten, thon_cu) VALUES (:d, 'Có thôn cũ', CAST(:cu AS jsonb)), (:d, 'Rỗng', '{}')"""),
                    {'d': db_id, 'cu': '{"Xóm Dài Hơn": ["3", "4"], "Giữa": [], "Cũ": ["1"]}'})
    ket_noi.execute(text("INSERT INTO thon (dia_ban_id, ten) VALUES (:d, 'Mặc định')"), {'d': db_id})

    def tho():
        return dict(ket_noi.execute(text('SELECT ten, thon_cu FROM thon')).all())

    assert tho()['Mặc định'] == {}
    command.upgrade(ch, 'e7a1c5d9b3f2')
    assert tho() == {'Có thôn cũ': [{'ten': 'Cũ', 'to': ['1']}, {'ten': 'Giữa', 'to': []}, {'ten': 'Xóm Dài Hơn', 'to': ['3', '4']}],
                     'Rỗng': [], 'Mặc định': []}
    ket_noi.execute(text("INSERT INTO thon (dia_ban_id, ten) VALUES (:d, 'Mặc định mới')"), {'d': db_id})
    with Session(bind=ket_noi, join_transaction_mode='create_savepoint') as p:
        thon = {t.ten: t for t in p.query(M.Thon)}
        assert list(thon['Có thôn cũ'].thon_cu.items()) == [('Cũ', ['1']), ('Giữa', []), ('Xóm Dài Hơn', ['3', '4'])]
        assert thon['Rỗng'].thon_cu == thon['Mặc định mới'].thon_cu == {}
        thon['Rỗng'].thon_cu = {'Xóm Dài Hơn': ['9'], 'Cũ': []}             # ghi dict → danh sách đúng thứ tự gán
        thon['Có thôn cũ'].thon_cu = {'Xóm Dài Hơn': ['3', '4'], 'Giữa': [], 'Cũ': ['1']}       # chỉ đổi thứ tự cũng được ghi lại
        p.commit()
    assert tho()['Rỗng'] == [{'ten': 'Xóm Dài Hơn', 'to': ['9']}, {'ten': 'Cũ', 'to': []}]
    assert [x['ten'] for x in tho()['Có thôn cũ']] == ['Xóm Dài Hơn', 'Giữa', 'Cũ']
    command.downgrade(ch, 'd2b7f4a9c6e1')
    assert tho() == {'Có thôn cũ': {'Xóm Dài Hơn': ['3', '4'], 'Giữa': [], 'Cũ': ['1']}, 'Rỗng': {'Xóm Dài Hơn': ['9'], 'Cũ': []},
                     'Mặc định': {}, 'Mặc định mới': {}}
    command.upgrade(ch, 'head')
    assert ket_noi.execute(text('SELECT version_num FROM alembic_version')).scalar() == _head()


def test_khong_vao_goi_windows_va_thu_vien_da_ghim():
    """trung_tam/ không vào gói phát hành (dong_goi chỉ chép scripts/, ui/…); thư viện riêng của nó ghim trong constraints.txt."""
    import importlib.util
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name
    spec = importlib.util.spec_from_file_location('dong_goi_thu', ROOT / 'dong_goi' / 'dong_goi.py')
    dg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dg)
    assert dg.chon_file(['trung_tam/ung_dung.py', 'trung_tam/requirements.txt', 'scripts/config.py']) == ['scripts/config.py']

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
    assert len(cac_tep) == 7                  # + cai_trinh_duyet.sh (16/11/2026), banin-cua.service (cửa Rust, 23/11/2026)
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
    monkeypatch.setenv('TRUNG_TAM_NGUON_GOC', ' https://a.example , http://127.0.0.1:5173 ')
    assert CauHinh.tu_moi_truong().nguon_goc == ('https://a.example', 'http://127.0.0.1:5173')


def test_luong_su_kien_khong_bi_nen_va_may_chu_dung_nhanh(monkeypatch):
    """Hai lỗi chỉ lộ trên máy chủ thật (15/11/2026): Caddy nén luồng sự kiện thì sự kiện nhỏ nằm trong bộ đệm của bộ nén, app không
    nhận được; app đang nghe sự kiện giữ kết nối mở nên uvicorn không đặt hạn dừng thì cập nhật bản mất 90 giây."""
    import uvicorn

    from trung_tam import __main__ as chay
    caddy = (ROOT / 'trung_tam' / 'trien_khai' / 'cai_dat.sh').read_text(encoding='utf-8').split('/etc/caddy/Caddyfile <<EOF')[1].split('EOF')[0]
    assert '@nen not path /api/v1/su-kien' in caddy and 'encode @nen ' in caddy
    assert not [d for d in caddy.splitlines() if d.strip().startswith('encode') and '@nen' not in d]      # không còn dòng nén mọi thứ
    don_vi = (ROOT / 'trung_tam' / 'trien_khai' / 'banin-api.service').read_text(encoding='utf-8')
    assert 'TimeoutStopSec=20' in don_vi
    goi = {}
    monkeypatch.setattr(chay, 'tao_ung_dung', lambda: 'app')
    monkeypatch.setattr(uvicorn, 'run', lambda app, **kw: goi.update(kw, app=app))
    monkeypatch.setattr(chay.lich_bao_cao_ngay, 'bat_dau', lambda app: goi.update(lich=app))   # lịch Báo cáo ngày 23:00 bật cùng app
    chay.main(['--cong', '8699'])
    assert goi['app'] == goi['lich'] == 'app' and goi['port'] == 8699 and goi['host'] == '127.0.0.1'
    assert 0 < goi['timeout_graceful_shutdown'] <= 10 < 20                 # uvicorn tự cắt trước khi systemd phải dừng hẳn


def test_moi_csdl_thu_chi_mot_luot_pytest_dung_mot_luc(engine_thu):
    """Nhiều phiên làm việc cùng chạy pytest trên một CSDL thử (15/11/2026: hai lần một lượt xóa bảng dưới chân lượt khác): lượt đang
    chạy giữ khóa của CSDL, lượt sau chờ — hết hạn thì dừng kèm câu rõ ràng, lượt trước xong thì vào được."""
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
