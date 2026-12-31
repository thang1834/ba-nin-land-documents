"""Đầu-cuối khung việc ảnh GĐ A (docs/ke-hoach-rust.md GĐ5 *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*): máy chủ thử (Python + cửa Rust
`rust ghi *`, CSDL thử) xếp sẵn việc `anh_trang` cho một trang Tiếp nhận → `banin-tho chay --loai anh_trang --mot-lan` nhận việc qua
cửa (viec_tep ghi lúc giao), tải ảnh gốc (GET /tho/tep/{sha256}), đọc cỡ ảnh, báo `POST /tho/viec/{id}/anh-xong` (tuyến chỉ có bản Rust)
→ trang mang cỡ ảnh thật, việc xong `ap`. Không khai `--loai` thì máy thợ không nhận việc ảnh (GĐ A chưa xử lý ảnh thật).

Cần nhị phân: BANIN_THO_RUST=<banin-tho.exe> (`cargo build -p tho`) và banin-may-chu (như test_cua_rust); không có thì bỏ qua."""

import hashlib
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M

from .test_cua_rust_ghi import sessionmaker_
from .test_cua_rust_ghi_nhap import _gieo_nhap, may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`

ROOT = Path(__file__).resolve().parents[2]
# JPEG tối thiểu đủ đầu tệp: SOI, APP0 (16 byte), SOF0 cao 600 rộng 800, EOI
JPEG = bytes([0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x10, *b'JFIF\x00', *([0] * 9), 0xFF, 0xC0, 0x00, 0x11, 0x08, 0x02, 0x58, 0x03, 0x20, 0x03,
              *([0] * 9), 0xFF, 0xD9])
SHA = hashlib.sha256(JPEG).hexdigest()


@pytest.fixture
def nhi_phan():
    p = os.environ.get('BANIN_THO_RUST', '')
    if not p or not Path(p).is_file():
        pytest.skip('chưa có nhị phân banin-tho (BANIN_THO_RUST=<đường dẫn>, cargo build -p tho)')
    return p


def _gieo(m):
    c = _gieo_nhap(m)
    f = m.kho / SHA[:2] / SHA[2:4] / SHA
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(JPEG)
    with sessionmaker_(m) as p:
        t = M.FileRecord(sha256=SHA, co=len(JPEG))
        h = M.IntakeDossier(dia_ban_id=c['db0'], ngay=date(2026, 12, 1), thon='Alpha', ma='GT9', nguoi_dung_id=c['id_nv'])
        p.add_all([t, h])
        p.flush()
        tr = M.IntakePage(ho_so_id=h.id, loai='GT', stt=1, tep_id=t.id, rong=100, cao=100)
        p.add(tr)
        p.flush()
        v = M.Job(dia_ban_id=c['db0'], loai='anh_trang', trang_thai='cho', tham_so={'ho_so_id': h.id, 'trang_id': tr.id, 'tep': [SHA]})
        p.add(v)
        p.commit()
        c.update({'trang': tr.id, 'viec': v.id})
    return c


def _chay(nhi_phan, m, c, tmp_path, *argv, may_chu=None):
    tam = tmp_path / 'tam'                          # thư mục tạm riêng: banin-tho dọn thư mục tạm sót lúc khởi động — không đụng %TEMP% thật
    tam.mkdir(exist_ok=True)
    bien = {**os.environ, 'LOCALAPPDATA': str(tmp_path), 'TRUNG_TAM_KHOA_THO': c['h']['tho']['Authorization'].removeprefix('Bearer '),
            'BANIN_PYTHON': sys.executable, 'BANIN_GOC': str(ROOT), 'PYTHONIOENCODING': 'utf-8', 'TEMP': str(tam), 'TMP': str(tam)}
    return subprocess.run([nhi_phan, 'chay', '--may-chu', may_chu or m.cua.goc, '--mot-lan', *argv], env=bien, cwd=ROOT, capture_output=True,
                          text=True, encoding='utf-8', errors='replace', timeout=300)


def _doc(m, c):
    with m.engine.connect() as kn:
        v = kn.execute(text('SELECT trang_thai, ket_qua::text FROM viec WHERE id = :i'), {'i': c['viec']}).one()
        tr = kn.execute(text('SELECT rong, cao FROM tn_trang WHERE id = :i'), {'i': c['trang']}).one()
        vt = kn.execute(text('SELECT viec_id, sha256 FROM viec_tep')).all()
    return v[0], json.loads(v[1]) if v[1] else None, tuple(tr), vt


def test_banin_tho_lam_viec_anh_trang_qua_cua(nhi_phan, may_nhap, tmp_path):  # noqa: F811
    m = may_nhap
    c = _gieo(m)
    r = _chay(nhi_phan, m, c, tmp_path, '--loai', 'anh_trang')
    assert r.returncode == 0, (r.stdout[-2000:], r.stderr[-2000:])
    tt, kq, tr, vt = _doc(m, c)
    assert (tt, kq, tr) == ('xong', {'ap': True, 'trang_id': c['trang']}, (800, 600)), (r.stdout[-2000:], r.stderr[-2000:])
    assert vt == [] or vt == [(c['viec'], SHA)]          # dòng của việc đã thôi `dang_lam` dọn ở lượt giao / phát gói sau
    assert not list((tmp_path / 'tam').glob('gtdd_anh_tho_*'))   # ảnh hồ sơ không nằm lại thư mục tạm
    with m.engine.connect() as kn:
        assert kn.execute(text("SELECT count(*) FROM nhat_ky WHERE hanh_dong = 'anh_may_tho' AND nguon = 'tu_dong'")).scalar() == 1


def test_banin_tho_khong_nhan_viec_anh_khi_khong_khai_loai(nhi_phan, may_nhap, tmp_path):  # noqa: F811
    m = may_nhap
    c = _gieo(m)
    r = _chay(nhi_phan, m, c, tmp_path)
    assert r.returncode == 0, (r.stdout[-2000:], r.stderr[-2000:])
    assert _doc(m, c)[:3] == ('cho', None, (100, 100))


def test_banin_tho_cua_chet_404_la_loi_tam_thoi(nhi_phan, may_nhap, tmp_path):  # noqa: F811
    """Máy thợ nói thẳng với Python (cửa chết): anh-xong 404 → báo lỗi kèm thử lại (việc về hàng / hết lượt thì lỗi), trang không đổi."""
    m = may_nhap
    c = _gieo(m)
    r = _chay(nhi_phan, m, c, tmp_path, '--loai', 'anh_trang', may_chu=f'http://127.0.0.1:{m.cong_py}')
    assert r.returncode == 0, (r.stdout[-2000:], r.stderr[-2000:])
    tt, kq, tr, _ = _doc(m, c)
    assert tt in ('cho', 'loi') and kq is None and tr == (100, 100), (tt, kq, r.stdout[-1500:])
    with m.engine.connect() as kn:
        cau = kn.execute(text('SELECT coalesce(loi, thong_bao) FROM viec WHERE id = :i'), {'i': c['viec']}).scalar()
    assert 'không đẩy được kết quả lên máy chủ' in cau or 'ngừng giữa chừng' in cau, cau


def _the_gia(goc_xoay, nen=(70, 72, 75), co=(1600, 1200), qr=None, quay=0, mrz=True):
    """Ảnh chụp giả một tấm thẻ (không phải ảnh thật): khung 85,6 : 54 sáng có khối chữ tối; `qr` 'sach' / 'hong' (mã QR giả ở góc trên
    phải như mặt trước CCCD — 'hong': hai dải trắng chéo qua giữa mã, còn ba ô định vị mà không giải được); thẻ quay `quay` độ (0 / 90 /
    180 / 270), nghiêng `goc_xoay` độ trên nền tối, JPEG q92."""
    import io

    import segno
    from PIL import Image, ImageDraw, ImageFilter
    the = Image.new('RGB', (856, 540), (235, 228, 210))
    d = ImageDraw.Draw(the)
    d.rectangle([30, 40, 230, 290], fill=(160, 150, 140))
    for i in range(6):
        d.rectangle([270, 60 + i * 55, 600 if qr else 800, 80 + i * 55], fill=(40, 40, 60))
    for i in range(3 if mrz else 0):                                                   # ba dòng tối ở đáy (như MRZ)
        d.rectangle([40, 400 + i * 40, 820, 420 + i * 40], fill=(30, 30, 30))
    if qr:
        b = io.BytesIO()
        segno.make('001090012345|123456789|NGUYEN VAN GIA|01011990|Nam|THON A, XA B|01012021', error='l').save(b, kind='png', scale=4, border=2)
        ma = Image.open(io.BytesIO(b.getvalue())).convert('RGB').resize((200, 200), Image.NEAREST)
        if qr == 'hong':
            ImageDraw.Draw(ma).rectangle([0, 66, 199, 134], fill=(255, 255, 255))          # chừa ba ô định vị ở góc
            ImageDraw.Draw(ma).rectangle([66, 0, 134, 199], fill=(255, 255, 255))
        the.paste(ma, (630, 40))
    if quay:
        the = the.rotate(quay, expand=True)
    the = the.rotate(goc_xoay, expand=True, fillcolor=nen, resample=Image.BICUBIC)
    anh = Image.new('RGB', co, nen)
    anh.paste(the, ((co[0] - the.width) // 2, (co[1] - the.height) // 2))
    b = io.BytesIO()
    anh.filter(ImageFilter.GaussianBlur(1)).save(b, 'JPEG', quality=92)
    return b.getvalue()


# (nghiêng, mã QR, quay, có ba dòng MRZ): ba thẻ không mã QR, mã rõ / hỏng ở các chiều; ba thẻ cuối mã hỏng và không MRZ — anh::rotate_card
# của Rust không quyết được, máy thợ xét theo vị trí mã dò được mà không giải (anh::qr::vi_tri) như _vi_tri_qr của Python
CA_THE = [(0, None, 0, True), (7, None, 0, True), (-12, None, 0, True), (7, 'sach', 0, True), (0, 'sach', 180, True), (5, 'sach', 90, True),
          (-4, 'sach', 270, True), (0, 'hong', 0, True), (6, 'hong', 180, True), (0, 'hong', 90, True), (0, 'hong', 0, False),
          (5, 'hong', 180, False), (0, 'hong', 90, False)]


def test_chay_song_song_do_the_gt_may_tho_khop_may_chu(nhi_phan, may_nhap, tmp_path, monkeypatch):  # noqa: F811
    """GĐ B: cùng ảnh trang GT — máy chủ (xu_ly_gt_nen thật, Python + OpenCV) ghi góc / xoay vào trang, máy thợ (banin-tho, Rust thuần,
    việc so qua cửa → anh-so) chỉ ghi vào việc; trung_tam.anh_so so hai bên: góc mọi ảnh khớp (≤ 0,5 % cạnh)."""
    from sqlalchemy.orm import sessionmaker

    from trung_tam import anh_so
    from trung_tam import tiep_nhan as TN
    from trung_tam.kho_tep import FileStore
    m = may_nhap
    c = _gieo_nhap(m)
    monkeypatch.setenv(TN.NUMBER_IMAGE_BOUNDARY, 'gt')
    nha_may = sessionmaker(m.engine)
    kho = FileStore(m.kho)
    trang = []
    with nha_may() as p:
        h = M.IntakeDossier(dia_ban_id=c['db0'], ngay=date(2026, 12, 1), thon='Alpha', ma='GTSO', nguoi_dung_id=c['id_nv'])
        p.add(h)
        p.flush()
        for i, (x, qr, quay, mrz) in enumerate(CA_THE):
            j = _the_gia(x, qr=qr, quay=quay, mrz=mrz)
            sha = hashlib.sha256(j).hexdigest()
            f = m.kho / sha[:2] / sha[2:4] / sha
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(j)
            t = M.FileRecord(sha256=sha, co=len(j))
            p.add(t)
            p.flush()
            tr = M.IntakePage(ho_so_id=h.id, loai='GT', stt=i + 1, tep_id=t.id, rong=1600, cao=1200)
            p.add(tr)
            p.flush()
            TN.schedule_ledger(p, h, 'gt', tr)                       # việc so cho máy thợ (không xếp do_gt: máy chủ làm ngay dưới đây)
            trang.append(tr.id)
        p.commit()
        h_id = h.id
    for t in trang:
        TN.process_gt_background(nha_may, kho, h_id, t)
    r = _chay(nhi_phan, m, c, tmp_path, '--loai', 'anh_trang')
    assert r.returncode == 0, (r.stdout[-2000:], r.stderr[-2000:])
    with nha_may() as p:
        kq = anh_so.compare_number(p)
        nk = p.execute(text("SELECT count(*) FROM nhat_ky WHERE hanh_dong = 'tu_do_gt'")).scalar()
    assert nk == len(CA_THE), nk                             # máy chủ dò ra mọi thẻ
    # góc mọi ảnh trùng máy chủ (lệch ≤ 0,5 % cạnh); có mã QR (rõ hay hỏng) thì chiều thẻ trùng máy chủ; thẻ không có MRZ / mã QR: bản
    # Python cho chiều 0, máy thợ không quyết được → 'khong_chac' (máy chủ giữ phần việc đó)
    assert kq['gt'] == {'dat': len(CA_THE) - 3, 'lech': 0, 'khong_chac': 3, 'cho': 0, 'bia_doi': 0, 'bo_qua': 0}, json.dumps(kq['ca_lech'], ensure_ascii=False)


def _bia_gia(ma, quay=0):
    """Trang bìa GCN giả (không phải ảnh thật): giấy kem, tiêu đề và số phát hành `ma` in to (font Arial của Windows), quay `quay` độ
    ngược chiều kim đồng hồ (trang cần xoay `quay` độ theo chiều kim đồng hồ mới đúng chiều), JPEG q92."""
    import io

    from PIL import Image, ImageDraw, ImageFont
    trang = Image.new('RGB', (1240, 1754), (246, 238, 220))
    d = ImageDraw.Draw(trang)
    to, vua = ImageFont.truetype('arial.ttf', 64), ImageFont.truetype('arial.ttf', 44)
    d.text((170, 260), 'GIẤY CHỨNG NHẬN', font=to, fill=(160, 30, 30))
    d.text((150, 360), 'QUYỀN SỬ DỤNG ĐẤT', font=vua, fill=(160, 30, 30))
    d.text((430, 1450), ma, font=to, fill=(20, 20, 20))
    if quay:
        trang = trang.rotate(quay, expand=True)
    b = io.BytesIO()
    trang.save(b, 'JPEG', quality=92)
    return b.getvalue()


def test_chay_song_song_doc_bia_may_tho_khop_may_chu(nhi_phan, may_nhap, tmp_path, monkeypatch):  # noqa: F811
    """GĐ B mục bìa: cùng trang bìa — máy chủ (doc_bia_nen thật, RapidOCR Python) ghi ma_goi_y, máy thợ (banin-tho, ocr::ma_bia bằng Rust
    với onnxruntime + mô hình của gói Python đang cài) gửi anh-so; trung_tam.anh_so: cùng mã. Cần rapidocr trong Python của máy."""
    import importlib.util

    from sqlalchemy.orm import sessionmaker

    from ocr import toa_do
    goc_td = importlib.util.module_from_spec(spec := importlib.util.find_spec('ocr.toa_do'))
    spec.loader.exec_module(goc_td)                   # conftest tắt RapidOCR thật cho mọi test — lấy lại bản gốc (như test_phieu_ke_thua)
    if not goc_td.has_rapidocr():
        pytest.skip('máy chưa cài RapidOCR')
    for ten in ('has_rapidocr', 'rapidocr_reason', '_get_engine'):
        monkeypatch.setattr(toa_do, ten, getattr(goc_td, ten))

    from trung_tam import anh_so
    from trung_tam import tiep_nhan as TN
    from trung_tam.kho_tep import FileStore
    m = may_nhap
    c = _gieo_nhap(m)
    monkeypatch.setenv(TN.NUMBER_IMAGE_BOUNDARY, 'bia')
    nha_may = sessionmaker(m.engine)
    kho = FileStore(m.kho)
    ho_so = []
    with nha_may() as p:
        for i, (ma, quay) in enumerate((('CI 540241', 0), ('AB 123456', 90), ('DE 778899', 0))):
            j = _bia_gia(ma, quay)
            sha = hashlib.sha256(j).hexdigest()
            f = m.kho / sha[:2] / sha[2:4] / sha
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(j)
            t = M.FileRecord(sha256=sha, co=len(j))
            h = M.IntakeDossier(dia_ban_id=c['db0'], ngay=date(2026, 12, 1), thon='Alpha', nguoi_dung_id=c['id_nv'])
            p.add_all([t, h])
            p.flush()
            tr = M.IntakePage(ho_so_id=h.id, loai='GCN', stt=1, tep_id=t.id, rong=1240, cao=1754, xoay=quay)
            p.add(tr)
            p.flush()
            TN.schedule_ledger(p, h, 'bia', tr, {'bia_rev': h.bia_rev, 'loai_trang': 'GCN', 'goc': None, 'xoay': quay})
            ho_so.append((h.id, h.bia_rev))
        p.commit()
    for h_id, rev in ho_so:
        TN.read_cover_background(nha_may, kho, h_id, rev)
    r = _chay(nhi_phan, m, c, tmp_path, '--loai', 'anh_trang')
    assert r.returncode == 0, (r.stdout[-2000:], r.stderr[-2000:])
    with nha_may() as p:
        kq = anh_so.compare_number(p)
        ma = [p.get(M.IntakeDossier, h).ma_goi_y for h, _ in ho_so]
    assert all(ma), ma                                      # máy chủ đọc ra mã cả ba bìa (chữ I của Arial có khi ra L — không sao: so hai bên)
    assert kq['bia'] == {'dat': 3, 'lech': 0, 'khong_chac': 0, 'cho': 0, 'bia_doi': 0, 'bo_qua': 0}, json.dumps(kq['ca_lech'], ensure_ascii=False)


def test_banin_tho_loai_anh_trang_hop_le_trong_tham_so(nhi_phan, tmp_path):
    r = subprocess.run([nhi_phan, 'chay', '--may-chu', 'http://127.0.0.1:9', '--loai', 'anh_trang_khong_co'], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env={**os.environ, 'LOCALAPPDATA': str(tmp_path), 'TEMP': str(tmp_path),
                                                            'TMP': str(tmp_path)}, timeout=60)
    assert r.returncode == 2 and "'anh_trang'" in r.stderr, r.stderr
