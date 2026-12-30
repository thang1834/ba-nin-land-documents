"""Đọc mã bìa GCN cả đường bằng Rust (rust/crates/ocr ma_bia + rust/crates/loi ma_bia) qua module `banin_loi`, công tắc BANIN_MA_RUST
(scripts/ocr_rust.py choose_read_code / choose_read_code_region / choose_receive_page): tắt thì nguyên hàm Python; 1 thì bản Rust, nhường bản Python khi
không chắc / lỗi; so thì trả bản Python và chỉ đếm lệch. Phần quyết định (bỏ phiếu, khung dòng mã, khoanh vùng, loại trang của Đổi tên
theo mã GCN) so với bản Python trên dòng chữ dựng sẵn — cần module đã dựng; bộ test không chạy RapidOCR thật (so trên ảnh thật:
rust/so_gd5.py --phan ma_rs,rename)."""

import os
import random
import sys
from pathlib import Path

import pytest
from PIL import Image

GOC = Path(__file__).resolve().parents[1]

import doi_ten_gcn as DT  # noqa: E402
import loi_rust  # noqa: E402
import ocr_rust as OR  # noqa: E402
from may_chu import goi_y_ma as G  # noqa: E402
from ocr import toa_do  # noqa: E402


class KhongChac(Exception):
    pass


class MaGia:
    """banin_loi giả: ocr_nap ghi số luồng; ocr_doc_ma / ocr_doc_ma_vung / ocr_nhan_trang trả `tra` (hoặc ném `nem`), ghi cỡ ảnh."""
    KhongChac = KhongChac

    def __init__(self, tra=None, nem=None):
        self.tra, self.nem, self.nap, self.co = tra, nem, [], []

    def ocr_nap(self, ort, mo_hinh, may, luong):
        self.nap.append(luong)
        return f'CPU {luong} luồng'

    def _tra(self, b, w, h, *a):
        self.co.append((w, h))
        if self.nem:
            raise self.nem
        return self.tra

    ocr_doc_ma = ocr_doc_ma_vung = ocr_nhan_trang = ocr_khung_dong = _tra


def _py(kq):
    dem = []

    def f(*a, **kw):
        dem.append((a, kw))
        return kq
    f.dem = dem
    return f


@pytest.fixture
def td(monkeypatch, tmp_path):
    """Không gian tên toa_do giả: có RapidOCR, ảnh mở bằng Pillow, máy đọc nạp được (thư viện onnxruntime giả)."""
    monkeypatch.setattr(OR, '_ort_library', lambda: 'onnxruntime.dll')
    monkeypatch.setitem(sys.modules, 'rapidocr', type(sys)('rapidocr'))
    sys.modules['rapidocr'].__file__ = str(tmp_path / 'rapidocr' / '__init__.py')
    OR._reader.clear()
    yield {'_image': toa_do._image, 'has_rapidocr': lambda: True, 'row_frames': object(), '_get_engine': None, 'gpu_type': lambda: '',
           'max_threads': lambda: 8}
    OR._reader.clear()


KQ_PY = {'ma': 'AA 00305474', 'can_kiem': False, 'ung_vien': ['AA 00305474'], 'ly_do': '', 'phieu': {}, 'khung': [0.1, 0.9, 0.9, 0.93]}


def test_tat_la_nguyen_ham_python():
    f = G.read_code
    for che_do in ('0', 'khac'):
        assert OR.choose_read_code(f, m=MaGia(), mode=che_do, namespace={}) is f
        assert OR.choose_receive_page(f, m=MaGia(), mode=che_do, namespace={}) is f
    m = MaGia()
    del MaGia.ocr_doc_ma                                                      # module bản cũ, chưa có đọc mã
    try:
        assert OR.choose_read_code(f, m=m, mode='1', namespace={}) is f
    finally:
        MaGia.ocr_doc_ma = MaGia._tra
    assert OR.CODE_MODE == os.environ.get('BANIN_MA_RUST', '').strip().lower()


def test_che_do_1_ban_rust_nhuong_khi_khong_chac_loi_hay_test(td):
    anh = Image.new('RGB', (300, 400), 'white')
    py, m = _py(KQ_PY), MaGia(tra={**KQ_PY, 'ma': 'CV 300012'})
    f = OR.choose_read_code(py, m=m, mode='1', namespace=td)
    assert f(anh)['ma'] == 'CV 300012' and not py.dem and m.co == [(300, 400)]
    assert m.nap == [2]                                                       # read_code mặc định luong=2: máy đọc 2 luồng như bản Python
    OR.CODE_FALLBACKS.clear()
    m.nem = KhongChac('ảnh lớn')
    assert f(anh) == KQ_PY and OR.CODE_FALLBACKS == {'doc_ma': 1}
    m.nem = RuntimeError('hỏng')
    assert f(anh, 4) == KQ_PY and OR.CODE_FALLBACKS == {'doc_ma': 2}
    m.nem = None
    assert f(b'', dong=[]) == KQ_PY and py.dem[-1] == ((b'',), {'dong': []})  # dòng sẵn (test): bản Python
    td['row_frames'] = lambda *a: []                                          # test vá khung_dong sau khi bọc: bản Python
    n = len(m.co)
    assert f(anh) == KQ_PY and len(m.co) == n
    td['has_rapidocr'] = lambda: False
    assert OR.choose_read_code(py, m=m, mode='1', namespace=td)(anh) == KQ_PY and len(m.co) == n


def test_che_do_so_tra_python_va_dem_lech(td):
    anh = Image.new('RGB', (300, 400), 'white')
    py = _py(KQ_PY)
    OR.CODE_DIFFS.clear()
    m = MaGia(tra={**KQ_PY, 'khung': [0.1, 0.9, 0.9, 0.931]})
    assert OR.choose_read_code(py, m=m, mode='so', namespace=td)(anh) == KQ_PY and not OR.CODE_DIFFS        # khung lệch 0,001: không tính
    m.tra = {**KQ_PY, 'can_kiem': True, 'ly_do': 'mot_phieu', 'khung': None}
    assert OR.choose_read_code(py, m=m, mode='so', namespace=td)(anh) == KQ_PY
    assert OR.CODE_DIFFS == {'doc_ma': 1, 'doc_ma:can_kiem': 1, 'doc_ma:ly_do': 1, 'doc_ma:khung': 1}
    OR.CODE_DIFFS.clear()
    m.tra = ('bia', 0)
    assert OR.choose_receive_page(_py(('bia', 2)), m=m, mode='so', namespace=td)(anh) == ('bia', 2)
    assert OR.CODE_DIFFS == {'nhan_trang': 1, 'nhan_trang:tu_khoa': 1}
    OR.CODE_DIFFS.clear()
    m.tra = ('AA 00305474', ['AA 00305474'])
    vung = OR.choose_read_code_region(_py({'ma': 'AA 00305474', 'ung_vien': ['AA 00305474']}), m=m, mode='so', namespace=td)
    assert vung(anh, [0.5, 0.8, 0.9, 0.9]) == {'ma': 'AA 00305474', 'ung_vien': ['AA 00305474']} and not OR.CODE_DIFFS
    m.nem = KhongChac('x')
    OR.CODE_FALLBACKS.clear()
    assert vung(anh, [0.5, 0.8, 0.9, 0.9])['ma'] == 'AA 00305474' and OR.CODE_FALLBACKS == {'doc_ma_vung': 1} and not OR.CODE_DIFFS


def test_doi_ten_nhan_trang_qua_ham_boc(monkeypatch):
    """_read_page gọi _page_label (bọc được); tắt công tắc thì là _page_kind(toa_do.row_frames(…))."""
    monkeypatch.setattr(DT.toa_do, 'row_frames', lambda img, luong=None: [['GIAY CHUNG NHAN', 0, 0, 1, 1, 0.9]])
    assert DT._page_label(Image.new('RGB', (10, 10))) == ('bia', 0)


# ---------------------------------------------------------------- module thật: phần quyết định trùng bản Python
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


MAU = ['AA 00305474', 'Số: AA 0O305474', 'SOU 947134', 'B0 540157', 'CCCD 012345678901', 'Số vào sổ cấp GCN: CH 012345', 'GIẤY CHỨNG NHẬN',
       'GIAY CHU\'NG NHAN', '1. Thửa đất số: 25; Tờ bản đồ số: 12', 'Diện tích: 250 m2', 'Mục đích sử dụng: Đất ở', 'Q 616685', 'cv300012',
       '7>>>>>>>>>>>A01020106', 'AA 00000000', 'ABC 123456', 'SO 123456', 'Nguồn gốc sử dụng', 'Ghi chú', 'Cây lâu năm', 'CI 540241',
       'C1 540241', 'CL 540198', 'AB12345678', 'II. Thay đổi sau khi cấp GCN', 'Số đỏ thửa đất', 'Cấp GCN', 'TP 1234567', '٣٣ 123456']


def _dong_ngau(r):
    out = []
    for _ in range(r.randint(0, 6)):
        t = r.choice(MAU)
        if r.random() < 0.3:
            t = ''.join(c if r.random() > 0.1 else r.choice('0O1IL8B5S2Z6G ') for c in t)
        y = round(r.random(), 4)
        out.append([t, round(r.random() * 0.5, 4), y, round(0.5 + r.random() * 0.5, 4), min(1.0, round(y + 0.03, 4)),
                    round(r.choice([0.99, 0.95, 0.9, 0.89, 0.5, r.random()]), 3)])
    return out


def test_quyet_dinh_khung_vung_loai_trang_trung_ban_python(m):
    r = random.Random(20261124)
    ten = ['toan', 'duoi', 'goc_phai', 'do', 'chan_trai', 'xoay_trai', 'xoay_phai']
    for _ in range(3000):
        cac = {t: _dong_ngau(r) for t in r.sample(ten, r.randint(0, 5))}
        loi = r.random() < 0.1
        py = G._decision_fixed({t: G._slip_of_variable_card(d) for t, d in cac.items()}, loi, list(cac.values()))
        assert m.ma_tu_dong(list(cac.items()), loi) == py
        if py['ma']:
            assert m.ma_khung(py['ma'], list(cac.items())) == G._frame_of_code(py['ma'], cac)
        vung = [r.random() for _ in range(4)]
        dv = [_dong_ngau(r) for _ in range(r.randint(0, 2))]
        ma, ung = m.ma_vung(dv, vung)
        assert {'ma': ma, 'ung_vien': list(ung)} == G.read_code_region(b'', vung, row=dict(zip(('toan', 'do'), dv)))
        d = _dong_ngau(r)
        assert tuple(m.ma_loai_trang(d)) == DT._page_kind(d)


def test_doc_ma_chua_nap_may_doc_la_loi(m):
    if hasattr(m, 'ocr_nap') and OR._reader.get('result'):
        pytest.skip('máy đọc đã nạp trong tiến trình này')
    with pytest.raises(RuntimeError):
        m.ocr_doc_ma(bytes(300 * 400 * 3), 300, 400)
