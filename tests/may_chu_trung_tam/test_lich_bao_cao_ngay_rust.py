"""Lịch 23:00 Báo cáo ngày bản Rust (`banin-may-chu lich-bao-cao-ngay`, rust/crates/may_chu/src/viec_nen/lich.rs) so với bản Python
(trung_tam/lich_bao_cao_ngay.chay_mot_luot): cùng dữ liệu gieo (test_cua_rust_bao_cao_ngay._gieo_bcn, thêm thôn cho địa bàn có file hỏng và
địa bàn có tệp đã mất khỏi kho) trên CSDL thử, một lượt với công tắc tắt (bản Python), gieo lại, một lượt với công tắc bật — kết quả lượt,
ảnh chụp mọi bảng (nhật ký, lịch sử, cây tệp), nội dung tệp trong kho, lượt đưa lên Google Sheet phải trùng; địa bàn bản Rust nhường (tệp đã
mất) thì bản Python làm. Luồng giờ (giờ giả): chỉ chạy lúc 23:00, mỗi ngày một lượt, bật sau 23:00 thì không chạy bù — công tắc chỉ đổi
người làm phần cập nhật. Dữ liệu giả, không PII.

Cần nhị phân: BANIN_MAY_CHU_RUST=<banin-may-chu> hoặc bản dựng trong CARGO_TARGET_DIR / rust/target (release trước debug)."""

import shutil
import subprocess
import time
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from trung_tam import lich_bao_cao_ngay as LBC
from trung_tam import mo_hinh as M
from trung_tam import so_sach as SS
from trung_tam.cau_hinh import Config
from trung_tam.ung_dung import create_app

from . import http_that
from .test_cua_rust import TEN, _nhi_phan
from .test_cua_rust_bao_cao_ngay import _bo_tep, _cay_tep, _gieo_bcn
from .test_cua_rust_ghi import _anh, _bo_dem, _so_anh, _tra_bo_dem, sessionmaker_

pytestmark = [pytest.mark.chi_python('gọi thẳng chay_mot_luot trong tiến trình'), pytest.mark.nhieu_ket_noi]


class May:
    pass


@pytest.fixture(scope='module')
def may_lich(engine_thu, url_thu, tmp_path_factory):
    exe = _nhi_phan()
    if not exe:
        pytest.skip('chưa dựng banin-may-chu (cargo build -p may_chu --release, hoặc BANIN_MAY_CHU_RUST)')
    tm = tmp_path_factory.mktemp('lich_bcn')
    m = May()
    m.tm, m.engine, m.url, m.ten, m.kho = tm, engine_thu, url_thu, http_that.kiem_csdl_thu(url_thu), tm / 'kho'
    m.bin = tm / 'rust'                           # như /opt/banin/rust/current: banin (BANIN_LENH_RUST_TEP) cạnh banin-may-chu
    m.bin.mkdir()
    shutil.copy2(exe, m.bin / TEN)
    m.banin = m.bin / TEN.replace('banin-may-chu', 'banin')
    m.banin.write_bytes(b'')                      # lenh_rust.second_part chỉ xét có file
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m.cau_hinh = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist), file_store=str(m.kho))
    bo_dem_dau = _bo_dem(engine_thu)
    try:
        yield m
    finally:
        http_that.don_bang(engine_thu, m.ten)
        _tra_bo_dem(engine_thu, bo_dem_dau)


def _luot(m, monkeypatch, rust, run=None):
    """Gieo lại rồi chạy một lượt → (kết quả, địa bàn bản Python tự cập nhật, địa bàn đưa lên Google Sheet, ngữ cảnh, ảnh bảng, cây tệp).
    run(c): hàm thay subprocess.run của luồng (kiểm chéo: bản Rust chết giữa chừng)."""
    c = _gieo_bcn(m)
    with sessionmaker_(m) as p:                   # db3: file hỏng + tóm tắt không phải UTF-8; db4: tệp đã mất khỏi kho
        p.add_all([M.Hamlet(dia_ban_id=c['db3'], ten='Một', thu_tu=0), M.Hamlet(dia_ban_id=c['db4'], ten='Một', thu_tu=0)])
        p.commit()
    py, sheet = [], []
    goc = LBC.update_one
    monkeypatch.setattr(LBC, 'update_one', lambda app, id_: (py.append(id_), goc(app, id_))[1])
    monkeypatch.setattr(LBC.R, '_has_drive', lambda app: True)                  # như máy chủ nối Drive: lượt nào cũng đưa lên Sheet
    monkeypatch.setattr(LBC.R, 'dong_bo_nen', lambda app, id_: sheet.append(id_))
    if rust:
        monkeypatch.setenv('BANIN_LENH_RUST', f'buoc-0,{LBC.RUST_COMMAND}')
        monkeypatch.setenv('BANIN_LENH_RUST_TEP', str(m.banin))
        monkeypatch.setenv('TRUNG_TAM_DB_URL', m.url)
        monkeypatch.setenv('TRUNG_TAM_KHO_TEP', str(m.kho))
    else:
        monkeypatch.delenv('BANIN_LENH_RUST', raising=False)
    app = create_app(m.cau_hinh, m.engine)
    if run:
        monkeypatch.setattr(LBC.subprocess, 'run', run(c))
    kq = LBC.run_one_pass(app)
    monkeypatch.undo()
    return kq, py, sheet, c, _bo_tep(_anh(m)), _cay_tep(m)


def test_mot_luot_ban_rust_trung_ban_python(may_lich, monkeypatch):
    kq_py, py_py, sheet_py, c, anh_py, cay_py = _luot(may_lich, monkeypatch, rust=False)
    kq_rs, py_rs, sheet_rs, _, anh_rs, cay_rs = _luot(may_lich, monkeypatch, rust=True)
    db = [c[f'db{i}'] for i in range(5)]
    assert kq_py == kq_rs == {db[0]: 1, db[2]: None, db[3]: None, db[4]: None}
    assert py_py == [db[0], db[2], db[3], db[4]] and py_rs == [db[4]]          # db4: tệp không còn trên đĩa → bản Rust nhường
    assert sheet_py == sheet_rs == [db[0]]
    assert not (lech := _so_anh(anh_py, anh_rs)), '\n'.join(lech[:30])
    assert cay_py == cay_rs
    nk = [d for d in anh_rs['nhat_ky'] if d['doi_tuong'] == 'bao_cao_ngay']
    assert len(nk) == 1 and nk[0]['nguoi_dung_id'] is None and '"tu_dong": true' in nk[0]['sau']
    tom = next(v for (i, duong), v in cay_rs.items() if i == db[0] and duong.endswith('.json'))
    assert '"email": "tự động lúc 23:00"' in tom and '"may": "chủ trung tâm"' in tom


def test_cong_tac_tat_hay_nhi_phan_nhuong_thi_ban_python(may_lich, monkeypatch, tmp_path):
    """Tắt (mặc định), bật mà thiếu banin-may-chu, hay bản Rust nhường cả lượt (kho tệp tương đối) → chay_rust None, bản Python làm cả lượt."""
    monkeypatch.delenv('BANIN_LENH_RUST', raising=False)
    assert LBC.run_rust() is None
    monkeypatch.setenv('BANIN_LENH_RUST', LBC.RUST_COMMAND)
    rong = tmp_path / ('banin' + TEN.removeprefix('banin-may-chu'))
    rong.write_bytes(b'')
    monkeypatch.setenv('BANIN_LENH_RUST_TEP', str(rong))
    assert LBC.run_rust() is None                                              # không có banin-may-chu cạnh banin
    monkeypatch.setenv('BANIN_LENH_RUST_TEP', str(may_lich.banin))
    monkeypatch.setenv('TRUNG_TAM_DB_URL', may_lich.url)
    monkeypatch.setenv('TRUNG_TAM_KHO_TEP', 'kho_tuong_doi')
    assert LBC.run_rust() is None


# ------------------------------------------------------------------------------------------------------------ kiểm chéo #783
def _chet_khi_cho_khoa(m, id_khoa):
    """subprocess.run thay thế: một kết nối khác giữ khóa của nút ▶ Cập nhật hôm nay ở địa bàn `id_khoa` (như người bấm nút đúng 23:00), chạy
    bản Rust THẬT, chờ tới khi nó đứng chờ đúng khóa đó (pg_locks) rồi giết nó, nhả khóa, trả những gì nó đã in — bản Rust chết giữa
    chừng sau khi làm xong các địa bàn đứng trước."""
    khoa = {'a': LBC.R.REPORT_LOCK_KEY, 'b': id_khoa}

    def run(lenh, **kw):
        with m.engine.connect() as giu, m.engine.connect().execution_options(isolation_level='AUTOCOMMIT') as xem:
            gd = giu.begin()
            giu.execute(text('SELECT pg_advisory_xact_lock(:a, :b)'), khoa)
            p = subprocess.Popen(lenh, stdout=subprocess.PIPE)
            try:
                han = time.monotonic() + 90
                # Lọc đúng CSDL này + khóa hai số (objsubid = 2): pg_locks là của cả cụm, tiến trình song song (-n) ở CSDL _gw* khác
                # chờ khóa cùng (a, id địa bàn gieo lại từ đầu) cũng lọt vào nếu không lọc (mẫu CHO_KHOA_SU_KIEN của test_cua_rust_ghi).
                while not xem.execute(text("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted AND objsubid = 2 "
                                           'AND classid = :a AND objid = :b '
                                           'AND database = (SELECT oid FROM pg_database WHERE datname = current_database())'), khoa).scalar():
                    assert p.poll() is None, f'bản Rust thoát (mã {p.returncode}) mà không chờ khóa của nút'
                    assert time.monotonic() < han, 'bản Rust không tới chỗ chờ khóa của nút'
                    time.sleep(0.1)
            finally:
                p.kill()
                ra = p.communicate()[0]
                gd.rollback()
        return subprocess.CompletedProcess(lenh, p.returncode, stdout=ra)
    return run


@pytest.mark.parametrize('cho, da_xong', [('db0', []), ('db2', ['db0'])])
def test_ban_rust_cho_khoa_cua_nut_roi_chet_giua_chung_thi_ban_python_lam_not_khong_lam_doi(may_lich, monkeypatch, cho, da_xong):
    """Bản Rust dùng đúng khóa của nút ▶ (chờ khi có người đang bấm), và chết giữa chừng thì: địa bàn nó đã báo không làm lại (một dòng
    nhật ký, phiên bản tệp như một lượt thường), địa bàn chưa báo do bản Python làm — CSDL, cây tệp, lượt đưa lên Sheet trùng lượt Python."""
    kq_py, _, sheet_py, _, anh_py, cay_py = _luot(may_lich, monkeypatch, rust=False)
    kq, py, sheet, c, anh, cay = _luot(may_lich, monkeypatch, rust=True, run=lambda c: _chet_khi_cho_khoa(may_lich, c[cho]))
    db = [c[f'db{i}'] for i in (0, 2, 3, 4)]
    xong = [c[x] for x in da_xong]
    assert kq == kq_py == {db[0]: 1, db[1]: None, db[2]: None, db[3]: None}
    assert py == [i for i in db if i not in xong]
    assert sheet == sheet_py == [db[0]]
    assert not (lech := _so_anh(anh_py, anh)), '\n'.join(lech[:30])
    assert cay == cay_py
    assert len([d for d in anh['nhat_ky'] if d['doi_tuong'] == 'bao_cao_ngay']) == 1


class _AppGia:
    """app tối thiểu cho chay_mot_luot: kho tệp đã đặt, phiên chỉ trả danh sách địa bàn đã khai thôn."""

    def __init__(self, ds):
        class Phien:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, cau):
                return self

            def scalars(self):
                return self

            def all(self):
                return list(ds)

        class state:
            file_store = object()
            session_factory = Phien
        self.state = state


def _luot_gia(monkeypatch, tmp_path, ds, ra=b'', ma=0, nem=None, bat=True):
    """Một lượt với banin-may-chu giả (subprocess.run trả `ra` / `ma` hay ném `nem`), cap_nhat_mot giả trả 7 → (kết quả, địa bàn bản Python
    làm, địa bàn đưa lên Sheet vì bản Rust đã làm, các lần gọi subprocess.run)."""
    banin = tmp_path / TEN.replace('banin-may-chu', 'banin')
    banin.write_bytes(b'')
    (tmp_path / TEN).write_bytes(b'')
    if bat:
        monkeypatch.setenv('BANIN_LENH_RUST', f'buoc-0 {LBC.RUST_COMMAND}')
    else:
        monkeypatch.setenv('BANIN_LENH_RUST', 'buoc-0,kho-drive')
    monkeypatch.setenv('BANIN_LENH_RUST_TEP', str(banin))
    goi, py, sheet = [], [], []

    def run(lenh, **kw):
        goi.append((lenh, kw))
        if nem:
            raise nem
        return subprocess.CompletedProcess(lenh, ma, stdout=ra)
    monkeypatch.setattr(LBC.subprocess, 'run', run)
    monkeypatch.setattr(LBC, 'update_one', lambda app, id_: (py.append(id_), 7)[1])
    monkeypatch.setattr(LBC.R, '_has_drive', lambda app: True)
    monkeypatch.setattr(LBC.R, 'dong_bo_nen', lambda app, id_: sheet.append(id_))
    kq = LBC.run_one_pass(_AppGia(ds))
    monkeypatch.undo()
    return kq, py, sheet, goi


DU = b'{"dia_ban_id": 1, "so_thon": 2}\n{"dia_ban_id": 2, "so_thon": null}\n{"dia_ban_id": 3, "nhuong": "x"}\n{"dia_ban_id": 5, "so_thon": 4}\n'
RAC = ('rác\r\n[1, 2]\r\n{"dia_ban_id": true, "so_thon": 1}\r\n{"dia_ban_id": "2", "so_thon": 1}\r\n{"dia_ban_id": 2.0, "so_thon": 1}\r\n'
       '{"so_thon": 1}\r\n{"dia_ban_id": 3}\r\n\r\n{"dia_ban_id": 9, "so_thon": 1}\r\n{"dia_ban_id": 5, "so_thon": 1}\r\n').encode() + b'\xff\xfe{'


CA_RUST = [
    ('du', DU, 0, [3], {1: 2, 2: None, 3: 7, 5: 4}, [1, 5]),
    ('ma_1_da_in_het', DU, 1, [3], {1: 2, 2: None, 3: 7, 5: 4}, [1, 5]),
    ('chet_giua_dong', b'{"dia_ban_id": 1, "so_thon": 2}\n{"dia_ban_id": 2, "so_th', -9, [2, 3, 5], {1: 2, 2: 7, 3: 7, 5: 7}, [1]),
    ('chet_chua_in_gi', b'', 101, [1, 2, 3, 5], {1: 7, 2: 7, 3: 7, 5: 7}, []),
    ('rac', RAC, 0, [1, 2, 3], {1: 7, 2: 7, 3: 7, 5: 1}, [5]),
    ('nhuong_ca_luot', b'', 75, [1, 2, 3, 5], {1: 7, 2: 7, 3: 7, 5: 7}, []),
    ('ma_75_ma_da_in', b'{"dia_ban_id": 1, "so_thon": 2}\n', 75, [2, 3, 5], {1: 2, 2: 7, 3: 7, 5: 7}, [1]),
]


@pytest.mark.parametrize('ten, ra, ma, py, kq, sheet', CA_RUST, ids=[c[0] for c in CA_RUST])
def test_luong_python_lam_dung_phan_ban_rust_chua_bao(monkeypatch, tmp_path, ten, ra, ma, py, kq, sheet):
    """Bản Rust in đủ / thoát mã lỗi / chết giữa dòng / in rác / nhường: địa bàn có dòng `so_thon` hợp lệ không làm lại (chỉ đưa lên Sheet
    khi đã cập nhật), mọi địa bàn khác bản Python làm — không sót, không làm đôi, đúng thứ tự id."""
    assert _luot_gia(monkeypatch, tmp_path, [1, 2, 3, 5], ra, ma)[:3] == (kq, py, sheet)


def test_ban_rust_treo_qua_han_thi_dung_no_va_lam_not(monkeypatch, tmp_path):
    """Hết giờ (TimeoutExpired — subprocess.run đã dừng tiến trình): các dòng đã in vẫn tính, phần còn lại bản Python làm."""
    nem = subprocess.TimeoutExpired(['x'], 1, output=b'{"dia_ban_id": 1, "so_thon": 2}\n{"dia_ban')
    kq, py, sheet, goi = _luot_gia(monkeypatch, tmp_path, [1, 2], nem=nem)
    assert (kq, py, sheet) == ({1: 2, 2: 7}, [2], [1])
    assert goi[0][1].get('timeout') == LBC.RUST_TIMEOUT_SECONDS and 0 < LBC.RUST_TIMEOUT_SECONDS <= 3600
    kq, py, sheet, _ = _luot_gia(monkeypatch, tmp_path, [1, 2], nem=subprocess.TimeoutExpired(['x'], 1))       # chưa in gì: output None
    assert (kq, py, sheet) == ({1: 7, 2: 7}, [1, 2], [])


@pytest.mark.parametrize('nem', [OSError('không chạy được'), RuntimeError('lỗi lạ'), ValueError('x')])
def test_goi_ban_rust_hong_kieu_nao_ban_python_cung_lam_ca_luot(monkeypatch, tmp_path, nem):
    assert _luot_gia(monkeypatch, tmp_path, [1, 2], nem=nem)[:3] == ({1: 7, 2: 7}, [1, 2], [])


def test_cong_tac_tat_khong_goi_tien_trinh_nao(monkeypatch, tmp_path):
    """BANIN_LENH_RUST bật lệnh khác (buoc-0, kho-drive) mà không có lich-bao-cao-ngay: không gọi tiến trình nào, bản Python làm cả lượt."""
    kq, py, sheet, goi = _luot_gia(monkeypatch, tmp_path, [1, 2], ra=DU, bat=False)
    assert (kq, py, sheet, goi) == ({1: 7, 2: 7}, [1, 2], [], [])


def test_luong_gio_gia_chi_23_gio_khong_chay_bu(monkeypatch):
    """Giờ giả: bật luồng lúc 23:30 (đã qua giờ) thì không chạy bù hôm đó; chạy đúng 23:00 hai ngày sau, mỗi ngày một lượt, chỉ khi giữ khóa
    nền — cùng một nhịp dù công tắc Rust bật hay tắt (công tắc nằm trong chay_mot_luot)."""
    gio = [datetime(2026, 11, 20, 23, 30, tzinfo=SS.VN_TIME)]
    chay, giu = [], iter([True, False, True])

    class Dong:
        @staticmethod
        def now(tz):
            return gio[0].astimezone(tz)

    class Ngu:
        @staticmethod
        def sleep(s):
            if len(chay) >= 2 and s == 60:
                raise StopIteration
            gio[0] += timedelta(seconds=s)

    class Nen:
        @staticmethod
        def is_alone():
            return next(giu)

    class App:
        class state:
            background_lock = Nen

    monkeypatch.setattr(LBC, 'datetime', Dong)
    monkeypatch.setattr(LBC, 'time', Ngu)
    monkeypatch.setattr(LBC, 'run_pass', lambda app: chay.append(gio[0]))
    with pytest.raises(StopIteration):
        LBC._loop(App)
    assert chay == [datetime(2026, 11, 21, 23, 0, tzinfo=SS.VN_TIME), datetime(2026, 11, 23, 23, 0, tzinfo=SS.VN_TIME)]   # 22/11: không giữ khóa
