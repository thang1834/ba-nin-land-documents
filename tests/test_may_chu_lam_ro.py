"""Làm rõ màu ảnh lúc ghép PDF khi chuyển hồ sơ tiếp nhận (scripts/may_chu/lam_ro.py, nơi gọi ở chuyen.py) — ảnh dựng bằng numpy:
tờ giấy thiếu sáng một bên, chữ đen, dấu đỏ."""

from datetime import datetime

import numpy as np
import pytest

cv2 = pytest.importorskip('cv2')

import config
from may_chu import chuyen, kho_tam
from may_chu import lam_ro as LR

LUC = datetime(2026, 11, 9, 8, 12, 3)
TB = {'id': 'tb1a2b3c', 'ten': 'Điện thoại Thắng'}
DO = (slice(700, 900), slice(900, 1300))           # vùng dấu đỏ
TRANG = (slice(1200, 1500), slice(200, 1300))      # vùng giấy trắng


def _trang_toi():
    """Trang giấy (BGR) chụp thiếu sáng: nền ~ (200, 205, 210) tối dần sang trái, dòng chữ đen, khối dấu đỏ đặc."""
    g = np.full((1600, 1200, 3), (205, 210, 215), np.float32)
    g *= np.linspace(0.72, 1.0, 1200, dtype=np.float32)[None, :, None]
    for y in range(150, 650, 40):
        cv2.rectangle(g, (120, y), (1050, y + 12), (35, 35, 35), -1)
    cv2.rectangle(g, (DO[1].start, DO[0].start), (DO[1].stop - 1, DO[0].stop - 1), (45, 45, 175), -1)
    g = np.clip(g, 0, 255).astype(np.uint8)
    return g, cv2.imencode('.jpg', g, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()


def _xam(img):
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)


def test_cung_anh_cung_byte_nen_khong_toi_do_khong_den():
    _, jpeg = _trang_toi()
    ra = LR.clarify(jpeg)
    assert ra and ra != jpeg and LR.clarify(jpeg) == ra                     # cùng đầu vào → cùng byte
    truoc = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    sau = cv2.imdecode(np.frombuffer(ra, np.uint8), cv2.IMREAD_COLOR)
    assert sau.shape == truoc.shape
    # nền giấy không tối đi (sáng lên), phía thiếu sáng được bù
    assert _xam(sau)[TRANG].mean() >= _xam(truoc)[TRANG].mean() + 5
    assert _xam(sau)[TRANG][:, :200].mean() >= _xam(truoc)[TRANG][:, :200].mean()
    # dấu đỏ vẫn đỏ, không thành đen
    b, g, r = (sau[DO][..., i].astype(np.float32).mean() for i in range(3))
    assert r >= 120 and r - max(g, b) >= 80
    # chữ đen vẫn tối
    assert _xam(sau)[156:160, 200:1000].mean() < 90


def test_lam_ro_vao_ghi_ban_tam_giu_thu_tu_va_anh_goc(tmp_path):
    _, jpeg = _trang_toi()
    (tmp_path / 'GCN 1.jpg').write_bytes(jpeg)
    (tmp_path / 'GCN 2.jpg').write_bytes(b'khong phai anh')                 # không làm rõ được: chép nguyên
    ra = LR.clarify_in([tmp_path / 'GCN 1.jpg', tmp_path / 'GCN 2.jpg'], tmp_path / 'tam')
    assert [p.name for p in ra] == ['000 GCN 1.jpg', '001 GCN 2.jpg'] and all(p.parent == tmp_path / 'tam' for p in ra)
    assert ra[0].read_bytes() == LR.clarify(jpeg) and ra[1].read_bytes() == b'khong phai anh'
    assert (tmp_path / 'GCN 1.jpg').read_bytes() == jpeg


@pytest.fixture
def kho(dia_ban_tam):
    dia_ban_tam.save_villages(['An Đức'])
    return kho_tam.TempStore(dia_ban_tam.INTAKE_DIR)


def _ho_so(kho, jpeg):
    hid = kho.create_dossier('An Đức', TB, 't/p', time=LUC)['id']
    kho.add_page(hid, 'GCN', jpeg, 1200, 1600, 'op-1', time=LUC)
    kho.add_page(hid, 'GT', jpeg, 1200, 1600, 'op-2', time=LUC)
    kho.write_suggestion(hid, 'AA 00305474', False, ['AA 00305474'])
    return kho.complete(hid)['id']


@pytest.mark.parametrize('bat', [False, True])
def test_chuyen_lam_ro_khi_bat_anh_vung_cho_khong_doi(kho, dia_ban_tam, monkeypatch, bat):
    from pypdf import PdfReader
    monkeypatch.setattr(config, 'SERVER_CLARIFY_PDF', bat)
    _, jpeg = _trang_toi()
    hid = _ho_so(kho, jpeg)
    hs = chuyen.convert_in_dossier_scan(kho, hid, dia_ban_tam.require_locality())
    assert hs['trang_thai'] == kho_tam.CONVERTED
    assert (kho.folder(hid) / 'GCN 1.jpg').read_bytes() == jpeg                  # ảnh vùng chờ không đổi
    assert not (kho.root / kho_tam.CONVERT_DIR / hid).exists()                  # thư mục tạm đã dọn
    d = dia_ban_tam.ocr_source_folder('An Đức') / 'AA 00305474'
    assert sorted(p.name for p in d.iterdir()) == ['AA 00305474 - GCN.pdf', 'AA 00305474 - GT.pdf']
    anh = PdfReader(d / 'AA 00305474 - GCN.pdf').pages[0].images[0].image
    sang = np.asarray(anh.convert('L'), dtype=np.float32)[TRANG].mean()
    goc = _xam(cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR))[TRANG].mean()
    assert (sang >= goc + 5) if bat else abs(sang - goc) < 3


def test_mac_dinh_tat():
    assert config.SERVER_CLARIFY_PDF is False and config.SERVER_PAPER_CUT is False
