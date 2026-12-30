"""Kiểm chéo 24/11/2026 phần quyết định đọc mã bìa bản Rust (rust/crates/loi ma_bia) với bản Python (`code_suggestion`, `doi_ten_gcn._page_kind`)
trên dòng chữ dựng từng ký tự — khác bộ mẫu của tests/test_ma_rust.py: chữ NFD, chữ số mọi bộ (Ả Rập, toàn khổ, Devanagari), số mũ,
khoảng trắng lạ, ký tự gấp chữ (ß, ﬁ, İ), dấu "<<", tọa độ âm / trùng / rất lớn / vô cực, điểm NaN, ứng viên hòa phiếu hòa điểm.
Cần module banin_loi đã dựng (không thì bỏ qua); không chạy RapidOCR."""

import math
import os
import random
import sys
import unicodedata
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parents[1]

import doi_ten_gcn as DT  # noqa: E402
import loi_rust  # noqa: E402
from may_chu import goi_y_ma as G  # noqa: E402


def _tep():
    ten = 'banin_loi.dll' if os.name == 'nt' else 'libbanin_loi.dylib' if sys.platform == 'darwin' else 'libbanin_loi.so'
    ung = [os.environ.get(loi_rust.ENV_FILE)]
    ung += [Path(g) / 'release' / ten for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g]
    return next((str(u) for u in ung if u and os.path.isfile(u)), None)


@pytest.fixture(scope='module')
def m():
    if not (GOC / 'rust').is_dir():
        pytest.skip('bản đóng gói không có rust/')
    tep = _tep()
    mod = loi_rust.load(tep) if tep else None
    if mod is None or not hasattr(mod, 'ma_tu_dong'):
        pytest.skip('chưa dựng module banin_loi (cargo build --release -p banin_loi_py trong rust/)')
    return mod


def _gon(x):
    """So cả NaN (NaN == NaN ở đây) và phân biệt int / float như repr."""
    if isinstance(x, float):
        return 'nan' if math.isnan(x) else repr(x)
    if isinstance(x, dict):
        return {k: _gon(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_gon(v) for v in x]
    return x


KY = ('ABCDEFGHIJKLMNOPQRSTUVWXYZ' * 3 + '0123456789' * 4 + 'abcdeghinoqsuvy' + '   ::' + '\t 　 \x1c'
      + 'ÔỐỘôốĐđ' + '̣̂́' + '０１２３٣٤५' + '²³½' + 'ßﬁİı' + '<>.-/')
TU = ['AA', 'CI', 'CL', 'SO', 'SÔ', 'SỐ', 'SO:', 'Số:', 'vào sổ', 'VAO SO', 'GIẤY CHỨNG NHẬN', 'giay chung nhan', 'CCCD', '<<', '>>',
      'thửa đất số:', 'tờ bản đồ số', 'diện tích', 'mục đích sử dụng', 'hình thức sử dụng', 'thời hạn sử dụng', 'nguồn gốc sử dụng',
      'cấp GCN', 'cây lâu năm', 'công trình xây', 'rừng sản xuất là r', 'sơ đồ thửa đ', 'ghi chú', 'thay đổi sau khi cấp', 'm²']


def _chu(r):
    """Một dòng chữ: ghép mảnh mã (tiền tố 0–3 ký tự, 5–9 chữ số có lẫn chữ dễ nhầm), từ khóa, ký tự lạ; có khi đổi sang NFD."""
    phan = []
    for _ in range(r.randint(1, 4)):
        k = r.random()
        if k < 0.45:
            dau = ''.join(r.choice('ABCDILOQSZ0128') for _ in range(r.choice([0, 1, 1, 2, 2, 2, 3])))
            so = ''.join(r.choice('0123456789' * 6 + 'OQDILBSZÔ') for _ in range(r.choice([5, 6, 6, 7, 8, 8, 9, 12])))
            phan.append(dau + r.choice(['', ' ', ' ', '  ', ' ']) + so)
        elif k < 0.75:
            phan.append(r.choice(TU))
        else:
            phan.append(''.join(r.choice(KY) for _ in range(r.randint(0, 10))))
    t = r.choice([' ', '', ': ', ' - ']).join(phan)
    if r.random() < 0.2:
        t = unicodedata.normalize('NFD', t)
    if r.random() < 0.1:
        t = r.choice([' ', '\t', '　']) + t + r.choice(['', ' ', '\n'])
    return t


def _so(r):
    return r.choice([0.0, 1.0, 0.5, -0.25, 1.5, 1e9, -1e9, math.inf, round(r.random(), 4), round(r.random(), 4), round(r.random(), 4)])


def _dong(r, n=None):
    out = []
    for _ in range(r.randint(0, 7) if n is None else n):
        x0, y0 = _so(r), _so(r)
        x1, y1 = (x0, y0) if r.random() < 0.1 else (_so(r), _so(r))
        diem = r.choice([0.99, 0.95, 0.9, 0.9, 0.899, 0.5, 0.0, -0.1, 1.0, math.nan, round(r.random(), 3)])
        out.append([_chu(r), x0, y0, x1, y1, diem])
    return out


TEN = ['toan', 'duoi', 'goc_phai', 'do', 'chan_trai', 'xoay_trai', 'xoay_phai']


def _cung_ma(r):
    """Các biến thể cùng đọc một mã (có khi sửa chữ ↔ số, một chữ đầu, điểm thấp) — để ra đủ mọi lý do, không chỉ nhiều ứng viên."""
    dau = r.choice(['CI', 'AA', 'Q', 'C1', 'B0', 'SOU', 'SỐ: CH'])
    so = ''.join(r.choice('0123456789') for _ in range(r.choice([6, 8])))
    cac = {}
    for t in r.sample(TEN, r.randint(1, 5)):
        s = ''.join(c if r.random() > 0.08 else r.choice('OILBSZ') for c in so)
        cac[t] = [[f'{dau} {s}', 0.6, 0.9, 0.9, 0.93, r.choice([0.99, 0.95, 0.9, 0.89, 0.5])]] + _dong(r, r.choice([0, 0, 1]))
    return cac


def test_ung_vien_phieu_quyet_dinh_khung_trung_ban_python_tren_chu_la(m):
    r = random.Random(24112026)
    ly_do = set()
    for _ in range(4000):
        cac = _cung_ma(r) if r.random() < 0.5 else {t: _dong(r) for t in r.sample(TEN, r.randint(0, 7))}
        loi = r.random() < 0.15
        py = G._decision_fixed({t: G._slip_of_variable_card(d) for t, d in cac.items()}, loi, list(cac.values()))
        assert _gon(m.ma_tu_dong(list(cac.items()), loi)) == _gon(py), cac
        ly_do.add(py['ly_do'])
        if py['ma']:
            assert _gon(m.ma_khung(py['ma'], list(cac.items()))) == _gon(G._frame_of_code(py['ma'], cac)), cac
        d = _dong(r)
        assert tuple(m.ma_loai_trang(d)) == DT._page_kind(d), d
    # bộ sinh ra đủ mọi lý do của _decision_fixed (không chỉ so hai kết quả rỗng)
    assert ly_do == set(G.REASON_NAME) - {'trung_ngay', 'khong_rapidocr', 'bia_doi'}, ly_do


def test_hoa_phieu_hoa_diem_giu_thu_tu_gap_dau(m):
    """Ba mã cùng 2 phiếu, cùng điểm: thứ tự ứng viên = thứ tự gặp đầu (sorted ổn định của Python)."""
    def dong(*ma):
        return [[x, 0.1, 0.5, 0.9, 0.55, 0.95] for x in ma]
    cac = {'toan': dong('CI 540241', 'AB 123456'), 'duoi': dong('ZZ 999999', 'AB 123456'), 'do': dong('CI 540241', 'ZZ 999999')}
    py = G._decision_fixed({t: G._slip_of_variable_card(d) for t, d in cac.items()}, False, list(cac.values()))
    assert py['ung_vien'] == ['CI 540241', 'AB 123456', 'ZZ 999999'] and py['ly_do'] == 'nhieu_ung_vien'
    assert m.ma_tu_dong(list(cac.items()), False) == py


def test_khoanh_vung_trung_ban_python_vung_la(m):
    r = random.Random(2411)
    for _ in range(3000):
        vung = [r.choice([-0.5, 0.0, 1.0, 2.0, math.inf, -math.inf, round(r.random(), 3), round(r.random(), 3)]) for _ in range(4)]
        dv = [_dong(r) for _ in range(r.randint(0, 2))]
        ma, ung = m.ma_vung(dv, vung)
        assert {'ma': ma, 'ung_vien': list(ung)} == G.read_code_region(b'', vung, row=dict(zip(('toan', 'do'), dv))), (vung, dv)
