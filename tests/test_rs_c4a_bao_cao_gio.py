"""Rà soát C4a — giờ hiển thị và trang Báo cáo ngày / Quản trị kho / thanh bên kho: giờ Drive (UTC) in thẳng không đổi múi (T6-105),
cùng một mốc giờ hai kiểu ngày trên trang Báo cáo ngày (T6-201), nút dừng bấm là dừng không hỏi (T6-102), nhãn link 'Bản xem (Sheet)'
thiếu động từ 'Mở' (T6-104), nút 'Tính lại' khác họ nút đọc lại (T6-103), lỗi kho của Báo cáo ngày không nói cách xử lý và 'Đang chạy' ở
Quản trị kho khác kiểu hộp với thanh bên (T2-310). Chép / viết lại từ bộ test tái lập của đợt rà soát (test_rs_t6_tham_dinh_anh.py) và
CHECKLIST_MAT, giữ ID trong tên hàm. Chỉ dữ liệu giả, Drive + Sheets giả, không mạng."""

import calendar
import re
import sys
import time

import pytest

from conftest import ROOT
from kho import khoa
from kho.loi import KhoLoi
from test_bao_cao_ngay import THUA, _mau_gia, _phan_loai_gia
from test_giao_dien_kho import DB, THANH_BEN, _RunnerGia, kg  # noqa: F401 — fixture kg (Drive giả, An đăng nhập)

sys.path.insert(0, str(ROOT / 'ui'))
from core import kho_ui, tien_trinh  # noqa: E402

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest
TRANG_BCN = str(ROOT / 'ui' / 'views' / '7_bao_cao_ngay.py')


def _gio(y, mo, d, h, mi, s=0, dang='%d/%m/%Y %H:%M'):
    """Giờ máy (dạng `dang`) của một mốc UTC."""
    return time.strftime(dang, time.localtime(calendar.timegm((y, mo, d, h, mi, s))))


def _khoi(node, loai):
    out = []
    for c in getattr(node, 'children', {}).values():
        p = getattr(c, 'proto', None)
        if p is not None and type(p).__name__ == 'Block' and p.WhichOneof('type') == loai:
            out.append(c)
        out += _khoi(c, loai)
    return out


# ---------------------------------------------------------------- T6-105: một hàm đổi giờ dùng chung
def test_t6_105_gio_may_doi_gio_drive_utc_sang_gio_may():
    """T6-105: giờ Drive (ISO UTC đuôi Z) phải hiện theo giờ máy, một định dạng dd/mm/yyyy HH:MM; giờ không múi (ghi bằng
    datetime.now() trên máy) giữ nguyên; trống / sai dạng → ''."""
    assert tien_trinh.gio_may('2026-10-28T17:29:00.000Z') == _gio(2026, 10, 28, 17, 29)
    assert tien_trinh.gio_may('2026-10-28T17:29:00Z', '%H:%M') == _gio(2026, 10, 28, 17, 29, dang='%H:%M')
    assert tien_trinh.gio_may('2026-10-29T00:29:05') == '29/10/2026 00:29'
    assert tien_trinh.gio_may('2026-10-29', '%d/%m/%Y') == '29/10/2026'
    assert tien_trinh.gio_may('') == tien_trinh.gio_may(None) == tien_trinh.gio_may('sai') == ''


# ---------------------------------------------------------------- T6-201: Báo cáo ngày một kiểu ngày
def _bao_cao_may(cfg, monkeypatch):
    import bao_cao_ngay as BCN
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Giả A', THUA)
    cfg.BAO_CAO_NGAY_DIR.mkdir(parents=True)
    _mau_gia(cfg.BAO_CAO_NGAY_PATH, ['Giả A'])
    monkeypatch.setattr(cfg, 'find_libreoffice', lambda: None)
    assert BCN.main(['--dia-ban', 't/p', '--khong-tinh-lai']) == 0


def test_t6_201_bao_cao_ngay_mot_kieu_ngay_tren_trang(dia_ban_tam, monkeypatch):
    """T6-201: 'File báo cáo: … — sửa 29/10/2026 00:29' ngay trên 'Lần cập nhật gần nhất: 2026-10-29 00:29 — ngày 2026-10-29'. ĐÚNG:
    cùng kiểu dd/mm/yyyy."""
    _bao_cao_may(dia_ban_tam, monkeypatch)
    at = AppTest.from_file(TRANG_BCN, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    sua = next(c.value for c in at.caption if c.value.startswith('File báo cáo: `'))
    assert re.search(r'sửa \d{2}/\d{2}/\d{4} \d{2}:\d{2}$', sua), sua
    lan = next(m.value for m in at.markdown if m.value.startswith('**Lần cập nhật gần nhất:**'))
    assert re.match(r'\*\*Lần cập nhật gần nhất:\*\* \d{2}/\d{2}/\d{4} \d{2}:\d{2} — ngày \d{2}/\d{2}/\d{4} — máy ', lan), lan
    assert not re.search(r'\d{4}-\d{2}-\d{2}', lan), lan


# ---------------------------------------------------------------- T6-102: nút dừng có xác nhận
class _RunnerBcn(_RunnerGia):
    def __init__(self, nhan):
        super().__init__()
        self.label, self.chay = nhan, True


def test_t6_102_bao_cao_ngay_dung_co_xac_nhan(dia_ban_tam, monkeypatch):
    """T6-102: '■ Dừng' của Báo cáo ngày bấm là dừng ngay, không hỏi (Chạy bước có hộp xác nhận). ĐÚNG: nút chung '⏹ Dừng' mở hộp,
    bấm 'Xác nhận dừng' mới dừng; nút tính thử là '↻ Tính lại' (T6-103)."""
    from core import runner as R
    _bao_cao_may(dia_ban_tam, monkeypatch)
    r = _RunnerBcn('Báo cáo ngày')
    monkeypatch.setattr(R, 'get_runner', lambda: r)
    at = AppTest.from_file(TRANG_BCN, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert [p.proto.popover.label for p in _khoi(at.main, 'popover')] == ['⏹ Dừng']
    assert '■ Dừng' not in [b.label for b in at.button]
    assert any(b.label == '↻ Tính lại' and b.help for b in at.button)
    at.button(key='bcn_dung').click().run()
    assert not at.exception, at.exception
    assert r.goi == ['stop']


# ---------------------------------------------------------------- chế độ kho: Báo cáo ngày
def _bao_cao_kho(kg, tmp_path):
    from kho import dinh_danh as dd
    import config
    f = _phan_loai_gia(tmp_path / 'p1' / 'phan_loai', 'Bích Động', THUA)
    kg.k.tai_len(f, f'{DB}/dot/p1/phan_loai/{config.PHAN_LOAI_FILE}', kieu=dd.SHEET)
    mau = tmp_path / 'mau.xlsx'
    _mau_gia(mau, ['Bích Động'])
    assert kho_ui.tai_len_bao_cao_ngay(mau.read_bytes()) == ''
    return kg.k.thong_tin(f'{DB}/bao_cao_ngay/{config.BAO_CAO_NGAY_FILE}')


def test_t6_105_bao_cao_ngay_kho_gio_sua_theo_gio_may(kg, tmp_path, monkeypatch):
    """T6-105: chế độ kho in 'sửa {sua_luc[:16]}' — modifiedTime của Drive (UTC) cắt chuỗi, lệch 7 giờ, khác định dạng chế độ máy.
    ĐÚNG: 'sửa dd/mm/yyyy HH:MM' giờ máy; link bản xem tên 'Mở bản xem (Sheet)' (T6-104)."""
    t = _bao_cao_kho(kg, tmp_path)
    assert t.sua_luc.endswith('Z')
    monkeypatch.setattr(kho_ui, 'link', lambda p: 'https://drive.google.com/x')
    at = AppTest.from_file(TRANG_BCN, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    cap = next(c.value for c in at.caption if c.value.startswith('File báo cáo trên kho: `'))
    assert cap.endswith(f'sửa {tien_trinh.gio_may(t.sua_luc)}') and re.search(r'sửa \d{2}/\d{2}/\d{4} \d{2}:\d{2}$', cap), cap
    assert [b.proto.label for b in at.get('link_button')] == ['Mở trên Drive', 'Mở bản xem (Sheet)']


def test_t2_310_bao_cao_ngay_loi_kho_noi_cach_xu_ly(kg, monkeypatch):
    """T2-310: lỗi kho lúc mở trang Báo cáo ngày chỉ in 'Không đọc được kho Drive: {e}'. ĐÚNG: kèm cách xử lý như các trang khác."""
    import bao_cao_ngay as BCN

    def hong(*a, **kw):
        raise KhoLoi('Drive không phản hồi sau 8 lần thử')
    monkeypatch.setattr(BCN, 'NguonKho', hong)
    at = AppTest.from_file(TRANG_BCN, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert any(e.value.startswith('Không đọc được kho Drive: Drive không phản hồi') and 'tải lại trang (F5)' in e.value
               and 'Đăng nhập lại' in e.value for e in at.error), [e.value for e in at.error]


# ---------------------------------------------------------------- chế độ kho: thanh bên, Quản trị kho
def test_t6_105_thanh_ben_khoa_het_han_theo_gio_may(kg):
    """T6-105: khối 'Khóa máy này đang giữ' in 'hết hạn 2026-…Z' thô. ĐÚNG: giờ máy dd/mm/yyyy HH:MM."""
    k = khoa.gianh_khoa(kg.k, f'{DB}:theo_doi', cho=0)
    assert k is not None
    kho_ui.lam_moi()
    het_han = khoa.xem_khoa(kg.k, f'{DB}:theo_doi')[0].het_han
    at = AppTest.from_string(THANH_BEN, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert any(c.value == f'`{DB}:theo_doi` — hết hạn {tien_trinh.gio_may(het_han)}' for c in at.caption), [c.value for c in at.caption]


@pytest.mark.ngoai_goi
def test_t6_105_quan_tri_gio_may_va_dung_co_xac_nhan(kg, monkeypatch):
    """T6-105: Quản trị kho cột 'Tạo lúc' cắt ISO UTC, bảng khóa 'Hết hạn (UTC)', dung lượng 'ghi lần cuối … (giờ UTC)'. ĐÚNG: giờ máy
    dd/mm/yyyy HH:MM, không chữ UTC. T6-102: khi lệnh đang chạy, '■ Dừng' bấm là dừng → '⏹ Dừng' + 'Xác nhận dừng'. T2-310: 'Đang
    chạy: …' cùng kiểu hộp vàng như thanh bên."""
    from kho import dung_luong
    from test_quan_tri_kho import _mo_trang as _mo_quan_tri, _quan_tri    # gói phát hành không có phần quản trị
    _quan_tri(kg, monkeypatch)
    kg.k.ghi_bytes(f'{DB}/x.json', b'{}')                                     # file của An chưa thuộc kho
    khoa.gianh_khoa(kg.kk, f'{DB}:cua_kho', cho=0)
    dung_luong.ghi_ban_ghi_kho(kg.kk, dung_luong.DungLuong(email='kho', gioi_han=100, da_dung=50, trong_drive=40, thung_rac=0))
    kho_ui.lam_moi()
    at, r = _mo_quan_tri(monkeypatch)
    tt = kho_ui.quan_tri_tom_tat()
    cap = next(c.value for c in at.caption if c.value.startswith('Dung lượng kho ghi lần cuối'))
    assert 'UTC' not in cap and tien_trinh.gio_may(tt['ban_ghi'].luc) in cap, cap
    cho = next(d.value for d in at.dataframe if 'Tạo lúc' in d.value.columns)
    assert list(cho['Tạo lúc']) == [tien_trinh.gio_may(f['tao_luc']) for f in tt['cho_chuyen']]
    bang_khoa = next(d.value for d in at.dataframe if 'Khóa' in d.value.columns)
    assert 'Hết hạn' in bang_khoa.columns and not any('UTC' in c for c in bang_khoa.columns)
    assert list(bang_khoa['Hết hạn']) == [tien_trinh.gio_may(k.het_han) for k, _ in tt['khoa']]
    at.button(key='qt_chay_xac_nhan').click().run()                           # lệnh đang chạy: khối đầu trang
    assert not at.exception, at.exception
    assert any(w.value.startswith('Đang chạy: ') for w in at.warning), [w.value for w in at.warning]
    assert '■ Dừng' not in [b.label for b in at.button]
    assert '⏹ Dừng' in [p.proto.popover.label for p in _khoi(at.main, 'popover')]
    at.button(key='qt_dung').click().run()
    assert not at.exception, at.exception
    assert r.goi[-1] == 'stop'
