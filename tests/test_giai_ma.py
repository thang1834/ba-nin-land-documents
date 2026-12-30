"""Giải mã PDF người dùng / điện thoại gửi trong tiến trình con (trung_tam/giai_ma.py — BM-11, 28/11/2026): kết quả trùng giải mã
trong tiến trình; tiến trình con treo (ép ngủ xác định) → QuaHan và bị giết; PDF "bom" (1,5 KB khai 10 trang 5 × 5 m, dựng ra
vài trăm MB) vượt trần bộ nhớ → QuaNang; PDF hỏng → ValueError cùng câu của thư viện như trước. Không cần CSDL."""

import io
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfWriter

ROOT = Path(__file__).resolve().parents[1]
for d in (ROOT, ROOT / 'ui', ROOT / 'scripts'):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

from core import phieu_ke_thua as PK  # noqa: E402
from core import the_pdf  # noqa: E402

from trung_tam import giai_ma as GM  # noqa: E402


def _pdf_anh():
    im = Image.new('RGB', (620, 877), 'white')
    for y in range(0, 877, 20):
        im.paste((y % 255, 30, 90), (0, y, 620, y + 4))
    b = io.BytesIO()
    im.save(b, 'PDF', resolution=75)
    return b.getvalue()


def _pdf_trang(n, co=(595, 842)):
    w = PdfWriter()
    for _ in range(n):
        w.add_blank_page(*co)
    b = io.BytesIO()
    w.write(b)
    return b.getvalue()


@pytest.fixture
def popen(monkeypatch):
    """Ghi lại các tiến trình con giai_ma tạo."""
    cac, goc = [], subprocess.Popen

    def ghi(*a, **k):
        p = goc(*a, **k)
        cac.append(p)
        return p
    monkeypatch.setattr(GM.subprocess, 'Popen', ghi)
    return cac


@pytest.fixture
def thu_muc_tam(monkeypatch):
    """Ghi lại các thư mục tạm _chay tạo cho tiến trình con."""
    cac, goc = [], GM.tempfile.mkdtemp

    def ghi(*a, **k):
        d = goc(*a, **k)
        cac.append(Path(d))
        return d
    monkeypatch.setattr(GM.tempfile, 'mkdtemp', ghi)
    return cac


def test_ket_qua_trung_giai_ma_trong_tien_trinh(popen, thu_muc_tam, tmp_path):
    pdf = _pdf_anh()
    assert GM.first_page_png(pdf) == the_pdf.first_page_png(pdf)
    from ocr import extract                              # chỉ dựng trang đầu mà trùng từng byte trang 1 của render_pdf (dựng mọi trang)
    (tmp_path / 'a.pdf').write_bytes(pdf)
    assert the_pdf.first_page_png(pdf) == Path(extract.render_pdf(tmp_path / 'a.pdf', tmp_path / 'anh')[0][1]).read_bytes()
    assert len(thu_muc_tam) == 1 and not thu_muc_tam[0].exists()
    assert GM.card_images_from_gt_pdf(pdf) == the_pdf.card_images_from_gt_pdf(pdf)
    con, trong = GM.form_page_image(pdf), PK.page_images(pdf)
    assert [(a.size, a.mode, a.tobytes()) for a in con] == [(a.size, a.mode, a.tobytes()) for a in trong]
    assert len(popen) == 3 and all(p.returncode == 0 for p in popen)
    png = io.BytesIO()
    Image.new('RGB', (40, 30)).save(png, 'PNG')
    assert GM.form_page_image(png.getvalue())[0].size == (40, 30) and len(popen) == 3        # ảnh: giải mã trong tiến trình


def test_pdf_treo_qua_han_giet_tien_trinh_con(popen, monkeypatch, thu_muc_tam):
    # Ép tiến trình con ngủ 30 giây thay lệnh giải mã thật (giữ nguyên cwd/env/ống của _run_child, fixture popen vẫn ghi lại):
    # con thật với hạn 0,3 giây đua nạp thư viện/giải mã xong — Kiểm tổng #757 (25/12/2026, hosted) con xong đúng lúc
    # communicate quá hạn nên kill() thành no-op, returncode=0 dù QuaHan vẫn ném, assert returncode != 0 đỏ oan.
    # Con ngủ xác định thì quá hạn chắc chắn khi nó còn treo: bị giết thật, returncode != 0 (POSIX -9, Windows 1).
    ghi_popen = GM.subprocess.Popen

    def ngu(*_a, **k):
        return ghi_popen([sys.executable, '-c', 'import time; time.sleep(30)'], **k)
    monkeypatch.setattr(GM.subprocess, 'Popen', ngu)
    monkeypatch.setattr(GM, 'TIMEOUT_SECONDS', 0.3)
    with pytest.raises(GM.Overdue, match='quá 0.3 giây'):
        GM.first_page_png(_pdf_anh())
    assert len(popen) == 1 and popen[0].returncode is not None and popen[0].returncode != 0
    assert len(thu_muc_tam) == 1 and not thu_muc_tam[0].exists()      # thư mục tạm của tiến trình con đã xóa dù nó bị giết
    monkeypatch.setattr(GM, 'TIMEOUT_SECONDS', 0.05)              # phiếu kê thửa: quá hạn thành LoiPhieu 422 cho tuyến
    with pytest.raises(PK.ParcelSheetError) as e:
        GM.form_page_image(_pdf_anh())
    assert (e.value.code, e.value.status) == (GM.TIMEOUT_CODE, 422)
    assert len(popen) == 2 and all(p.returncode is not None and p.returncode != 0 for p in popen)
    assert not any(d.exists() for d in thu_muc_tam)


def test_pdf_bom_vuot_tran_bo_nho(monkeypatch):
    bom = _pdf_trang(10, (14400, 14400))
    assert len(bom) < 5000
    with pytest.raises(GM.TooHeavy):
        GM.run('anh_trang_phieu', bom, memory_limit=250 * 1024 * 1024)
    monkeypatch.setattr(GM, 'MEMORY_LIMIT_BYTES', 250 * 1024 * 1024)
    with pytest.raises(PK.ParcelSheetError) as e:
        GM.form_page_image(bom)
    assert (e.value.code, e.value.status) == (GM.MEMORY_CODE, 413)


def test_don_nhieu_yeu_cau_khong_qua_tran_tien_trinh_con(popen, monkeypatch):
    """Tám lượt giải mã dồn cùng lúc: số tiến trình con sống cùng lúc không quá MAX_CONCURRENT; lượt chờ quá WAIT_SECONDS → 503 qua_tai + Retry-After."""
    import threading
    import time

    from trung_tam.loi import ApiError
    monkeypatch.setattr(GM, 'WAIT_SECONDS', 0.3)               # ngắn hơn lúc nạp Python + thư viện của một tiến trình con
    pdf, ket_qua, dinh, xong = _pdf_anh(), [], [0], threading.Event()

    def mot():
        try:
            GM.first_page_png(pdf)
        except Exception as e:  # noqa: BLE001 — ghi lại lớp lỗi
            ket_qua.append(e)

    def dem():
        while not xong.is_set():
            dinh[0] = max(dinh[0], sum(p.poll() is None for p in list(popen)))
            time.sleep(0.02)
    canh = threading.Thread(target=dem)
    canh.start()
    luong = [threading.Thread(target=mot) for _ in range(8)]
    for t in luong:
        t.start()
    for t in luong:
        t.join()
    xong.set()
    canh.join()
    assert 1 <= dinh[0] <= GM.MAX_CONCURRENT and len(popen) <= GM.MAX_CONCURRENT * 2
    ban = [e for e in ket_qua if isinstance(e, ApiError)]
    assert ban and all((e.status, e.code, e.detail.get('thu_lai_sau')) == (503, 'qua_tai', 3) for e in ban)
    assert all(isinstance(e, ApiError) for e in ket_qua) and len(ket_qua) == 8 - len(popen)
    assert all(p.returncode is not None for p in popen)


def test_pdf_hong_bao_nhu_truoc():
    with pytest.raises(ValueError) as con:
        GM.first_page_png(b'%PDF-1.4 hong')
    with pytest.raises(Exception) as trong:
        the_pdf.first_page_png(b'%PDF-1.4 hong')
    assert str(con.value) == str(trong.value) and not isinstance(con.value, (GM.Overdue, GM.TooHeavy))
    with pytest.raises(PK.ParcelSheetError) as e:
        GM.form_page_image(b'%PDF-1.4 hong')
    assert (e.value.code, e.value.status) == ('anh_khong_hop_le', 415)
