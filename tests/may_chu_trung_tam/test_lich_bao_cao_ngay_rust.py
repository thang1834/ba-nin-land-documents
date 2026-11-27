"""Lịch 23:00 Báo cáo ngày bản Rust (`banin-may-chu lich-bao-cao-ngay`, rust/crates/may_chu/src/viec_nen/lich.rs) so với bản Python
(trung_tam/lich_bao_cao_ngay.chay_mot_luot): cùng dữ liệu gieo (test_cua_rust_bao_cao_ngay._gieo_bcn, thêm thôn cho địa bàn có file hỏng và
địa bàn có tệp đã mất khỏi kho) trên CSDL thử, một lượt với công tắc tắt (bản Python), gieo lại, một lượt với công tắc bật — kết quả lượt,
ảnh chụp mọi bảng (nhật ký, lịch sử, cây tệp), nội dung tệp trong kho, lượt đưa lên Google Sheet phải trùng; địa bàn bản Rust nhường (tệp đã
mất) thì bản Python làm. Luồng giờ (giờ giả): chỉ chạy lúc 23:00, mỗi ngày một lượt, bật sau 23:00 thì không chạy bù — công tắc chỉ đổi
người làm phần cập nhật. Dữ liệu giả, không PII.

Cần nhị phân: BANIN_MAY_CHU_RUST=<banin-may-chu> hoặc bản dựng trong CARGO_TARGET_DIR / rust/target (release trước debug)."""

import shutil
from datetime import datetime, timedelta

import pytest

from trung_tam import lich_bao_cao_ngay as LBC
from trung_tam import mo_hinh as M
from trung_tam import so_sach as SS
from trung_tam.cau_hinh import CauHinh
from trung_tam.ung_dung import tao_ung_dung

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
    m.bin = tm / 'rust'                           # như /opt/banin/rust/hien_tai: banin (BANIN_LENH_RUST_TEP) cạnh banin-may-chu
    m.bin.mkdir()
    shutil.copy2(exe, m.bin / TEN)
    m.banin = m.bin / TEN.replace('banin-may-chu', 'banin')
    m.banin.write_bytes(b'')                      # lenh_rust.nhi_phan chỉ xét có file
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m.cau_hinh = CauHinh(db_url=url_thu, web_dist=str(dist), web_dist_cu=str(dist), kho_tep=str(m.kho))
    bo_dem_dau = _bo_dem(engine_thu)
    try:
        yield m
    finally:
        http_that.don_bang(engine_thu, m.ten)
        _tra_bo_dem(engine_thu, bo_dem_dau)


def _luot(m, monkeypatch, rust):
    """Gieo lại rồi chạy một lượt → (kết quả, địa bàn bản Python tự cập nhật, địa bàn đưa lên Google Sheet, ngữ cảnh, ảnh bảng, cây tệp)."""
    c = _gieo_bcn(m)
    with sessionmaker_(m) as p:                   # db3: file hỏng + tóm tắt không phải UTF-8; db4: tệp đã mất khỏi kho
        p.add_all([M.Thon(dia_ban_id=c['db3'], ten='Một', thu_tu=0), M.Thon(dia_ban_id=c['db4'], ten='Một', thu_tu=0)])
        p.commit()
    py, sheet = [], []
    goc = LBC.cap_nhat_mot
    monkeypatch.setattr(LBC, 'cap_nhat_mot', lambda app, id_: (py.append(id_), goc(app, id_))[1])
    monkeypatch.setattr(LBC.R, '_co_drive', lambda app: True)                  # như máy chủ nối Drive: lượt nào cũng đưa lên Sheet
    monkeypatch.setattr(LBC.R, 'dong_bo_nen', lambda app, id_: sheet.append(id_))
    if rust:
        monkeypatch.setenv('BANIN_LENH_RUST', f'buoc-0,{LBC.LENH_RUST}')
        monkeypatch.setenv('BANIN_LENH_RUST_TEP', str(m.banin))
        monkeypatch.setenv('TRUNG_TAM_DB_URL', m.url)
        monkeypatch.setenv('TRUNG_TAM_KHO_TEP', str(m.kho))
    else:
        monkeypatch.delenv('BANIN_LENH_RUST', raising=False)
    kq = LBC.chay_mot_luot(tao_ung_dung(m.cau_hinh, m.engine))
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
    assert LBC.chay_rust() is None
    monkeypatch.setenv('BANIN_LENH_RUST', LBC.LENH_RUST)
    rong = tmp_path / ('banin' + TEN.removeprefix('banin-may-chu'))
    rong.write_bytes(b'')
    monkeypatch.setenv('BANIN_LENH_RUST_TEP', str(rong))
    assert LBC.chay_rust() is None                                              # không có banin-may-chu cạnh banin
    monkeypatch.setenv('BANIN_LENH_RUST_TEP', str(may_lich.banin))
    monkeypatch.setenv('TRUNG_TAM_DB_URL', may_lich.url)
    monkeypatch.setenv('TRUNG_TAM_KHO_TEP', 'kho_tuong_doi')
    assert LBC.chay_rust() is None


def test_luong_gio_gia_chi_23_gio_khong_chay_bu(monkeypatch):
    """Giờ giả: bật luồng lúc 23:30 (đã qua giờ) thì không chạy bù hôm đó; chạy đúng 23:00 hai ngày sau, mỗi ngày một lượt, chỉ khi giữ khóa
    nền — cùng một nhịp dù công tắc Rust bật hay tắt (công tắc nằm trong chay_mot_luot)."""
    gio = [datetime(2026, 11, 20, 23, 30, tzinfo=SS.GIO_VN)]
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
        def la_minh():
            return next(giu)

    class App:
        class state:
            nen = Nen

    monkeypatch.setattr(LBC, 'datetime', Dong)
    monkeypatch.setattr(LBC, 'time', Ngu)
    monkeypatch.setattr(LBC, 'chay_mot_luot', lambda app: chay.append(gio[0]))
    with pytest.raises(StopIteration):
        LBC._vong(App)
    assert chay == [datetime(2026, 11, 21, 23, 0, tzinfo=SS.GIO_VN), datetime(2026, 11, 23, 23, 0, tzinfo=SS.GIO_VN)]   # 22/11: không giữ khóa
