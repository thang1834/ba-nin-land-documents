"""Phần ảnh (rust/crates/anh) và OCR (rust/crates/ocr) bằng Rust qua module `banin_loi`, công tắc BANIN_ANH_RUST (scripts/anh_rust.py)
và BANIN_OCR_RUST (scripts/ocr_rust.py): tắt thì nguyên bản Python; 1 thì bản Rust, nhường bản Python khi không chắc / lỗi; so thì trả
bản Python và chỉ đếm lệch. Ảnh dựng bằng numpy / OpenCV (giấy, thẻ, chữ giả), không dùng ảnh thật.

Phần cần module bỏ qua khi máy chưa dựng (`cargo build --release -p banin_loi_py` trong rust/). OCR chỉ kiểm phần bọc bằng module giả
(bộ test không chạy RapidOCR thật — conftest); so hai bản trên ảnh thật: rust/so_gd5.py."""

import os
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

cv2 = pytest.importorskip('cv2')

GOC = Path(__file__).resolve().parents[1]

import anh_rust as AR  # noqa: E402
import loi_rust  # noqa: E402
import ocr_rust as OR  # noqa: E402
from may_chu import cat_giay as CG  # noqa: E402
from may_chu import cccd as THE  # noqa: E402
from may_chu import nan as NAN  # noqa: E402
from ocr import toa_do  # noqa: E402


# ---------------------------------------------------------------- công tắc, với module giả
class KhongChac(Exception):
    pass


class Gia:
    """Module banin_loi giả: trả `tra` hoặc ném `nem`."""
    KhongChac = KhongChac

    def __init__(self, tra=None, nem=None):
        self.tra, self.nem, self.goi = tra, nem, 0

    def __getattr__(self, ten):
        if not ten.startswith('anh_'):
            raise AttributeError(ten)

        def f(*a):
            self.goi += 1
            if self.nem:
                raise self.nem
            return self.tra
        return f


def _py(kq):
    dem = []

    def f(*a):
        dem.append(a)
        return kq
    f.dem = dem
    return f


GOC_A = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]


def test_tat_la_nguyen_ban_python(monkeypatch):
    monkeypatch.setattr(AR, '_MODULE', None)                                      # bộ test có thể chạy với BANIN_ANH_RUST=1 / so
    py, m = _py(GOC_A), Gia(tra=None)
    assert AR.detect_corners(b'x', 'GT', py, module=m, mode='0') == GOC_A and m.goi == 0 and len(py.dem) == 1
    assert AR.detect_corners(b'x', 'GT', py, module=None, mode='1') == GOC_A          # không có module
    f = toa_do.row_frames
    assert OR.choose_frame_row(f, m=Gia(), mode='0') is f
    assert OR.choose_frame_row(f, m=Gia(), mode='1') is f                     # module bản cũ, không có ocr_khung_dong


def test_che_do_1_nhuong_khi_khong_chac_hay_loi():
    the = np.zeros((54, 86, 3), np.uint8)
    rust = np.full_like(the, 7)
    AR.FALLBACKS.clear()
    assert (AR.enhance_card(the, _py(the), module=Gia(tra=rust.tobytes()), mode='1') == 7).all()
    assert not AR.enhance_card(the, _py(the), module=Gia(nem=KhongChac('x')), mode='1').any()
    assert not AR.enhance_card(the, _py(the), module=Gia(nem=RuntimeError('hỏng')), mode='1').any()
    assert AR.FALLBACKS['lam_ro_the'] == 2
    py, m = _py(180), Gia(tra=90)            # chiều thẻ: chế độ 1 vẫn bản Python (kiểm chéo 23/11/2026), không gọi bản Rust
    assert AR.orient_card(the, py, module=m, mode='1') == 180 and m.goi == 0


def test_che_do_so_tra_python_va_dem_lech():
    AR.MISMATCHES.clear()
    jpeg = cv2.imencode('.jpg', np.zeros((8, 8, 3), np.uint8))[1].tobytes()
    lech = [[v + 0.01 for v in p] for p in GOC_A]
    gan = [[v + 0.001 for v in p] for p in GOC_A]
    assert AR.detect_corners(jpeg, 'GCN', _py(GOC_A), module=Gia(tra=gan), mode='so') == GOC_A
    assert AR.detect_corners(jpeg, 'GCN', _py(GOC_A), module=Gia(tra=lech), mode='so') == GOC_A
    assert AR.detect_corners(jpeg, 'GCN', _py(None), module=Gia(tra=GOC_A), mode='so') is None
    assert AR.detect_corners(jpeg, 'GCN', _py(GOC_A), module=Gia(nem=KhongChac()), mode='so') == GOC_A
    the = np.zeros((54, 86, 3), np.uint8)
    assert AR.orient_card(the, _py(0), module=Gia(tra=180), mode='so') == 0
    assert dict(AR.MISMATCHES) == {'goc_tu_do:goc': 1, 'goc_tu_do:ket_luan': 1, 'xoay_the:chieu': 1}


def test_compare_images_threshold():
    a = np.full((100, 100, 3), 100, np.uint8)
    b = a.copy()
    b[0, 0] = 110                                                              # 1 / 30.000 điểm: dưới TI_LE_DIEM
    assert AR.compare_images(a, b) == '' and AR.compare_images(a, a[:50]) == 'co'
    b[:2] = 110
    assert AR.compare_images(a, b) == 'diem'


def test_so_dong_ocr():
    d = [['AB 123456', 0.1, 0.2, 0.3, 0.25, 0.97], ['CONG HOA', 0.2, 0.05, 0.8, 0.08, 0.99]]
    assert OR.row_count(d, [list(x) for x in d]) == 0
    assert OR.row_count(d, [d[0], ['CONG H0A', *d[1][1:]]]) == 1
    assert OR.row_count(d, [d[0]]) == 1
    assert OR.row_count(d, [d[0], [d[1][0], 0.21, *d[1][2:]]]) == 1           # khung lệch 0,01


# ---------------------------------------------------------------- module thật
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
    if mod is None or not hasattr(mod, 'anh_goc_tu_do'):
        pytest.skip('chưa dựng module banin_loi (cargo build --release -p banin_loi_py trong rust/)')
    return mod


def goc(f):
    return getattr(f, '__wrapped__', f)


def _giay():
    rng = np.random.default_rng(1)
    g = np.full((1190, 840, 3), (228, 232, 236), np.uint8)
    for y in range(120, 1070, 46):
        x = 90
        while x < 680:
            dai = int(rng.integers(30, 110))
            cv2.rectangle(g, (x, y), (x + dai, y + 14), (40, 40, 40), -1)
            x += dai + 18
    return g


def _the():
    """Mặt sau thẻ giả (BGR, 1012 × 638): nền sáng, khối chữ, ba dòng kiểu MRZ ở dưới."""
    t = np.full((638, 1012, 3), (215, 222, 226), np.uint8)
    for y in (90, 140, 190):
        cv2.rectangle(t, (360, y), (900, y + 18), (60, 60, 60), -1)
    for y in (470, 520, 570):
        cv2.rectangle(t, (40, y), (970, y + 26), (30, 30, 30), -1)
    return t


def _dan(anh, vat, q, nen=(58, 60, 55), size=(1600, 2000)):
    W, H = size
    rng = np.random.default_rng(2)
    img = np.clip(np.full((H, W, 3), nen, np.int16) + rng.integers(-6, 7, (H, W, 3)), 0, 255).astype(np.uint8)
    h, w = vat.shape[:2]
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.float32(q))
    phu = cv2.warpPerspective(vat, M, (W, H))
    mat = cv2.warpPerspective(np.full((h, w), 255, np.uint8), M, (W, H)) > 127
    img[mat] = phu[mat]
    return cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()


@pytest.mark.parametrize('loai, vat, q', [
    ('GCN', _giay, [[260, 330], [1290, 290], [1370, 1720], [200, 1680]]),
    ('GT', _the, [[300, 700], [1300, 650], [1330, 1290], [280, 1320]]),
])
def test_detect_corners_matches_python(m, loai, vat, q):
    jpeg = _dan(None, vat(), q)
    py = CG.root_from_measure(jpeg, loai)
    AR.MISMATCHES.clear()
    assert AR.detect_corners(jpeg, loai, CG.root_from_measure, module=m, mode='1') == py
    assert py is not None
    AR.detect_corners(jpeg, loai, CG.root_from_measure, module=m, mode='so')
    assert not AR.MISMATCHES


def test_detect_corners_undecodable_image(m):
    assert AR.detect_corners(b'khong phai jpeg', 'GT', CG.root_from_measure, module=m, mode='1') is None


@pytest.mark.parametrize('w, h', [(2000, 1), (1, 2000), (2, 2000)])
def test_detect_corners_narrow_strip_falls_back(m, w, h):
    """Kiểm chéo 23/11/2026: ảnh dải hẹp — bản Python ném (cv2.resize ra cạnh 0); bản Rust trước đó PanicException (BaseException, lọt
    qua `except Exception`) hay lặp không dừng. Nay KhongChac → bản Python, lỗi của nó như cũ."""
    img = np.random.default_rng(3).integers(0, 255, (h, w, 3)).astype(np.uint8)
    jpeg = cv2.imencode('.jpg', img)[1].tobytes()
    with pytest.raises(m.KhongChac):
        m.anh_goc_tu_do(img.tobytes(), w, h, True)
    with pytest.raises(cv2.error):
        AR.detect_corners(jpeg, 'GT', CG.root_from_measure, module=m, mode='1')


def test_flatten_page_odd_corners_fall_back(m):
    """Góc NaN / vô cực / ngoài ảnh (máy chủ chỉ nắn theo góc nan.check_root đã kiểm): trước đó panic hay cấp phát hàng tỉ tỉ byte làm dừng
    cả tiến trình; nay KhongChac."""
    im = np.zeros((40, 60, 3), np.uint8)
    for g in ([[float('nan'), 0], [1, 0], [1, 1], [0, 1]], [[float('inf'), 0], [1, 0], [1, 1], [0, 1]],
              [[0, 0], [1e6, 0], [1e6, 1e6], [0, 1e6]], [[-0.5, 0], [1, 0], [1, 1], [0, 1]]):
        with pytest.raises(m.KhongChac):
            m.anh_nan(im.tobytes(), 60, 40, g)


def test_orient_and_enhance_card_match_python(m):
    the = _the()
    for k, do in ((None, 0), (cv2.ROTATE_180, 180), (cv2.ROTATE_90_CLOCKWISE, 270)):
        t = the if k is None else cv2.rotate(the, k)
        assert THE.rotate_card(t) == do
        assert m.anh_xoay_the(t.tobytes(), t.shape[1], t.shape[0]) == do
    AR.MISMATCHES.clear()
    AR.orient_card(the, THE.rotate_card, module=m, mode='so')
    r = AR.enhance_card(the, THE.clarify_card, module=m, mode='1')
    assert r.shape == the.shape and AR.compare_images(THE.clarify_card(the), r) == ''
    AR.enhance_card(the, THE.clarify_card, module=m, mode='so')
    assert not AR.MISMATCHES


def test_orient_card_without_mrz_or_qr_falls_back(m):
    t = np.full((638, 1012, 3), 200, np.uint8)
    with pytest.raises(m.KhongChac):
        m.anh_xoay_the(t.tobytes(), 1012, 638)
    assert AR.orient_card(t, THE.rotate_card, module=m, mode='1') == THE.rotate_card(t)


def test_flatten_page_matches_python(m):
    im = Image.fromarray(_giay()[..., ::-1].copy())
    q = [[0.05, 0.02], [0.93, 0.06], [0.97, 0.98], [0.02, 0.9]]
    r = AR.flatten_page(im, q, NAN.straighten, module=m, mode='1')
    assert r.size == NAN.straighten(im, q).size and AR.compare_images(np.asarray(NAN.straighten(im, q)), np.asarray(r)) == ''
    with pytest.raises(ValueError):                                          # vùng quá hẹp: bản Python báo câu của nó
        AR.flatten_page(im, [[0.1, 0.1], [0.11, 0.1], [0.11, 0.11], [0.1, 0.11]], NAN.straighten, module=m, mode='1')
    with pytest.raises(m.KhongChac):
        m.anh_nan(b'123', 2, 2, q)                                           # sai cỡ


class OcrGia:
    """banin_loi giả cho phần OCR: ocr_nap ghi tham số, ocr_khung_dong ghi cỡ ảnh nhận được và trả `tra` (hoặc ném `nem`)."""
    KhongChac = KhongChac

    def __init__(self, tra=(), nem=None):
        self.tra, self.nem, self.nap, self.co = list(tra), nem, [], []

    def ocr_nap(self, ort, mo_hinh, may, luong):
        self.nap.append((may, luong))
        return f'CPU {luong} luồng'

    def ocr_khung_dong(self, b, w, h):
        self.co.append((w, h, len(b)))
        if self.nem:
            raise self.nem
        return self.tra


def _ma_hoa(bgr, kieu='JPEG', exif_huong=None):
    """Ảnh BGR → byte gửi lên như điện thoại: JPEG q92 (kèm EXIF Orientation nếu có — điểm ảnh lưu nằm ngang) hay PNG."""
    import io
    im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
    b = io.BytesIO()
    if exif_huong:
        ex = Image.Exif()
        ex[0x0112] = exif_huong
        im.transpose(Image.Transpose.ROTATE_90).save(b, 'JPEG', quality=92, exif=ex)     # Orientation 6 = xoay 90° chiều kim đồng hồ khi xem
    else:
        im.save(b, kieu, **({'quality': 92} if kieu == 'JPEG' else {}))
    return b.getvalue()


def test_so_nhan_byte_goc_ban_rust_trung_nhan_python(m):
    """GĐ C hướng A: banin_loi.anh_do_anh_tep (byte gốc, bộ giải của crate anh, xoay EXIF) với bản Python của tuyến gửi trang
    (normalize_image → measure_image trên JPEG đã lưu): cùng nhãn ít điểm ảnh / mờ / tối, số đo gần nhau, trên ảnh giả — trang sắc nét, tối, mờ
    hẳn, lớn hơn cạnh thu 2.500 px, PNG, EXIF xoay. Ảnh không phải ảnh → KhongChac."""
    from may_chu import anh as A
    g = _giay()
    to = cv2.resize(g, (2400, 3400), interpolation=cv2.INTER_CUBIC)                    # > SERVER_IMAGE_EDGE: Python thu về 2.500
    ca = {
        'nét': _ma_hoa(g), 'tối': _ma_hoa((g * 0.3).astype(np.uint8)), 'mờ': _ma_hoa(cv2.GaussianBlur(g, (0, 0), 8)),
        'tối + mờ': _ma_hoa((cv2.GaussianBlur(g, (0, 0), 8) * 0.3).astype(np.uint8)), 'lớn': _ma_hoa(to), 'PNG': _ma_hoa(g, 'PNG'),
        'EXIF xoay': _ma_hoa(g, exif_huong=6),
    }
    for ten, b in ca.items():
        jpeg, rong, cao = A.normalize_image(b)
        py = A.measure_image(jpeg)
        net, sang, r_rong, r_cao = m.anh_do_anh_tep(b)
        assert (r_rong, r_cao) == ((2400, 3400) if ten == 'lớn' else (rong, cao)), ten                   # xoay EXIF như Python
        assert A.receive_image({'net': net, 'sang': sang}, 'GT', r_rong, r_cao) == A.receive_image(py, 'GT', rong, cao), (ten, py, net, sang)
        assert abs(sang - py['sang']) <= 3, (ten, py, sang)
        assert abs(net - py['net']) <= 0.15 * py['net'] + 2, (ten, py, net)
    with pytest.raises(m.KhongChac):
        m.anh_do_anh_tep(b'khong phai anh')
    # ảnh khai 100.000 × 100.000 điểm (chỉ phần đầu tệp — "bom giải nén"): từ chối trước khi giải nén, không cấp phát
    import struct
    import zlib

    def khuc(loai, d):
        return struct.pack('>I', len(d)) + loai + d + struct.pack('>I', zlib.crc32(loai + d))
    dau = khuc(b'IHDR', struct.pack('>IIBBBBB', 100_000, 100_000, 8, 2, 0, 0, 0))
    bom = bytes([0x89]) + b'PNG' + bytes([13, 10, 26, 10]) + dau + khuc(b'IEND', b'')
    with pytest.raises(m.KhongChac):
        m.anh_do_anh_tep(bom)


def test_ocr_boc_khung_dong(monkeypatch, tmp_path):
    p = tmp_path / 'to.png'
    Image.new('RGB', (2800, 2100), 'white').save(p)
    py = _py([['GIAY CHUNG NHAN', 0.1, 0.1, 0.5, 0.2, 0.98]])
    td = {'_image': toa_do._image, 'IMAGE_SIDE': toa_do.IMAGE_SIDE, 'gpu_type': lambda: '', 'max_threads': lambda: 4, '_get_engine': None}
    monkeypatch.setattr(OR, '_ort_library', lambda: 'onnxruntime.dll')
    monkeypatch.setitem(sys.modules, 'rapidocr', type(sys)('rapidocr'))
    sys.modules['rapidocr'].__file__ = str(tmp_path / 'rapidocr' / '__init__.py')
    OR._reader.clear()
    m = OcrGia(tra=[('AB 01234567', 0.1, 0.2, 0.3, 0.25, 0.97)])
    f = OR.choose_frame_row(py, m=m, mode='1', namespace=td)
    assert f(str(p)) == [['AB 01234567', 0.1, 0.2, 0.3, 0.25, 0.97]] and not py.dem
    assert m.co == [(1400, 1050, 1400 * 1050 * 3)] and m.nap == [('cpu', 4)]   # Pillow thu về CANH_ANH trước
    m.nem = RuntimeError('hỏng')
    assert f(str(p)) == py() and len(py.dem) == 2                              # bản Rust lỗi: bản Python đọc
    OR.DIFFS.clear()
    m.nem = None
    assert OR.choose_frame_row(py, m=m, mode='so', namespace=td)(str(p)) == py()
    assert OR.DIFFS == {'loi_goi': 1, 'dong': 1}
    f = OR.choose_frame_row(py, m=m, mode='1', namespace=td)
    td['_get_engine'] = lambda luong=None: 'RapidOCR giả'                    # RapidOCR bị thay sau khi bọc (test): bản Python
    n = len(m.co)
    assert f(str(p)) == py() and len(m.co) == n
    td['_get_engine'] = None
    OR._reader.clear()
    monkeypatch.setattr(OR, '_ort_library', lambda: None)                         # không thấy onnxruntime: bản Python suốt tiến trình
    assert OR.choose_frame_row(py, m=OcrGia(), mode='1', namespace=td)(str(p)) == py()
    OR._reader.clear()
