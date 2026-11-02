"""Ghép ảnh chụp thành PDF (người dùng chốt 02/11/2026, chỉ trên máy): ảnh trong thư mục <Mã>/ hoặc tên "<Mã> - GCN 1.jpg" → "<Mã> - GCN.pdf"
/ "<Mã> - GT.pdf", trang theo tên (số tự nhiên), ảnh không ghi loại vào GCN, ảnh gốc vào <Mã>/_anh_da_ghep/, PDF trùng tên như _dat_file;
tải lên qua luu_tai_len ghép ngay; phan_tich_nguon / tinh_trang_don_vi / Bước 4. Ảnh PIL giả, không OCR thật."""

import io

from PIL import Image
from pypdf import PdfReader

import config
from conftest import load_script
from ocr import ingest


def anh(mau, kieu='JPEG', co=(60, 80)):
    """Ảnh một màu (màu khác → nội dung khác) ở dạng bytes."""
    buf = io.BytesIO()
    Image.new('RGB', co, mau).save(buf, kieu)
    return buf.getvalue()


def _mau_trang(pdf):
    """Màu điểm giữa của từng trang PDF (đọc lại thứ tự trang)."""
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(pdf))
    try:
        out = []
        for i in range(len(doc)):
            im = doc[i].render(scale=1).to_pil().convert('RGB')
            out.append(im.getpixel((im.width // 2, im.height // 2)))
        return out
    finally:
        doc.close()


def _gan(c, d, sai=40):
    return all(abs(a - b) <= sai for a, b in zip(c, d))


def test_ma_loai_anh():
    assert ingest.ma_loai_anh('HS1/GCN 2.jpg') == ('HS1', 'HS1', 'GCN', '')
    assert ingest.ma_loai_anh('Đợt 1/HS1/gt_1.PNG') == ('Đợt 1/HS1', 'HS1', 'GT', '')
    assert ingest.ma_loai_anh('HS1/IMG_0001.jpg') == ('HS1', 'HS1', 'GCN', '')          # không ghi loại → GCN
    assert ingest.ma_loai_anh('HS2 - GT 1.jpg') == ('HS2', 'HS2', 'GT', '')            # tên đủ ở thư mục đơn vị → <Mã>/
    assert ingest.ma_loai_anh('Đợt 1/HS 999/HS2 - GCN 3.tif') ==('Đợt 1/HS2', 'HS2', 'GCN', '')   # thư mục hồ sơ khác: về đúng mã
    assert ingest.ma_loai_anh('IMG_0001.jpg')[3] == ingest.LY_DO_ANH_KHONG_MA         # ảnh rời không mã
    assert ingest.ma_loai_anh('Bích Động/GCN.jpg')[3] == ingest.LY_DO_ANH_KHONG_MA    # thư mục không giống mã
    assert 'không thuộc phạm vi OCR' in ingest.ma_loai_anh('HS1 - DDK 1.jpg')[3]


def test_ghep_theo_thu_muc_va_ten_du(tmp_path):
    root = tmp_path / 'Thôn A'
    (root / 'HS1').mkdir(parents=True)
    for ten, mau in (('GCN 10.jpg', (0, 0, 255)), ('GCN 2.jpg', (255, 0, 0)), ('IMG_5.jpg', (0, 255, 0)), ('GT 1.png', (255, 255, 0))):
        (root / 'HS1' / ten).write_bytes(anh(mau, 'PNG' if ten.endswith('png') else 'JPEG'))
    (root / 'HS2 - GT 1.jpg').write_bytes(anh((0, 0, 0)))
    (root / 'HS2 - GT 2.jpg').write_bytes(anh((255, 255, 255)))
    (root / 'IMG_0001.jpg').write_bytes(anh((9, 9, 9)))                              # không rõ mã: để nguyên
    kq = {(tm, pdf): (n, note, a) for tm, pdf, n, note, a in ingest.ghep_anh_cay(root)}
    assert set(kq) == {('HS1', 'HS1/HS1 - GCN.pdf'), ('HS1', 'HS1/HS1 - GT.pdf'), ('HS2', 'HS2/HS2 - GT.pdf')}
    assert kq[('HS1', 'HS1/HS1 - GCN.pdf')][:2] == (3, '')
    assert kq[('HS1', 'HS1/HS1 - GCN.pdf')][2] == ['HS1/GCN 2.jpg', 'HS1/GCN 10.jpg', 'HS1/IMG_5.jpg']   # số tự nhiên: 2 < 10
    mau = _mau_trang(root / 'HS1' / 'HS1 - GCN.pdf')
    assert [_gan(m, c) for m, c in zip(mau, [(255, 0, 0), (0, 0, 255), (0, 255, 0)])] == [True] * 3, mau
    assert len(PdfReader(root / 'HS2' / 'HS2 - GT.pdf').pages) == 2
    assert sorted(p.name for p in (root / 'HS1' / ingest.THU_MUC_ANH_DA_GHEP).iterdir()) == ['GCN 10.jpg', 'GCN 2.jpg', 'GT 1.png',
                                                                                            'IMG_5.jpg']
    assert (root / 'HS2' / ingest.THU_MUC_ANH_DA_GHEP / 'HS2 - GT 1.jpg').is_file() and (root / 'IMG_0001.jpg').is_file()
    assert ingest.ghep_anh_cay(root) == []                                          # lần sau không còn gì để ghép
    files = [p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()]
    ho_so, sai, _ = ingest.phan_tich_nguon(files)
    assert sorted(ho_so) == ['HS1', 'HS2'] and sai == [('IMG_0001.jpg', ingest.LY_DO_ANH_KHONG_MA)]   # _anh_da_ghep/ bị bỏ
    assert not any(ingest.THU_MUC_ANH_DA_GHEP in e.duong_dan for e in ingest.build_manifest(root))


def test_pdf_trung_ten_va_tren_kho(tmp_path):
    root = tmp_path / 'Thôn A'
    (root / 'HS1').mkdir(parents=True)
    (root / 'HS1' / 'HS1 - GCN.pdf').write_bytes(b'%PDF ban cu')                    # đã có PDF cùng tên, khác nội dung
    (root / 'HS1' / 'GCN 1.jpg').write_bytes(anh((1, 2, 3)))
    [(tm, pdf, n, note, _)] = ingest.ghep_anh_cay(root)
    assert pdf == 'HS1/HS1 - GCN (2).pdf' and n == 1 and 'KHÁC nội dung' in note and '1 ảnh' in note
    assert (root / 'HS1' / 'HS1 - GCN.pdf').read_bytes() == b'%PDF ban cu'
    ho_so, sai, _ = ingest.phan_tich_nguon(['HS3/GCN 1.jpg'], ghep_anh=False)     # trên kho: ảnh chưa ghép → bỏ qua có lý do
    assert ho_so == {} and sai == [('HS3/GCN 1.jpg', ingest.LY_DO_ANH_TREN_KHO)]


def test_anh_hong_de_nguyen_cho(tmp_path):
    root = tmp_path / 'Thôn A'
    (root / 'HS1').mkdir(parents=True)
    (root / 'HS1' / 'GCN 1.jpg').write_bytes(b'khong phai anh')
    [(tm, pdf, n, note, a)] = ingest.ghep_anh_cay(root)
    assert pdf is None and 'không ghép được' in note and (root / 'HS1' / 'GCN 1.jpg').is_file()
    assert not list((root / 'HS1').glob('*.pdf')) and not list((root / 'HS1').glob('.*.part'))


def test_tai_len_anh_ghep_ngay(tmp_path):
    kq = ingest.luu_tai_len([('HS1/GCN 1.jpg', anh((255, 0, 0))), ('HS1/GCN 2.jpg', anh((0, 255, 0))), ('HS2 - GT 1.jpg', anh((0, 0, 0))),
                             ('IMG_1.jpg', anh((1, 1, 1))), ('a.docx', b'x')], tmp_path)
    by = {t: (d, g) for t, d, g in kq}
    assert by['IMG_1.jpg'] == (None, ingest.LY_DO_ANH_KHONG_MA) and by['a.docx'] == (None, ingest.LOI_LOAI_TAI_LEN_ANH)
    ghep = {str(d.relative_to(tmp_path)).replace('\\', '/'): g for t, d, g in kq if d and g.startswith(ingest.GHI_CHU_GHEP)}
    assert ghep == {'HS1/HS1 - GCN.pdf': f'{ingest.GHI_CHU_GHEP} (2 trang)', 'HS2/HS2 - GT.pdf': f'{ingest.GHI_CHU_GHEP} (1 trang)'}
    assert not list(tmp_path.glob('HS1/*.jpg'))
    lai = ingest.luu_tai_len([('HS1/GCN 1.jpg', anh((255, 0, 0)))], tmp_path)          # tải lại ảnh đã ghép: bỏ qua
    assert lai == [('HS1/GCN 1.jpg', None, 'ảnh này đã ghép thành PDF từ trước (cùng nội dung) — bỏ qua')]
    assert ingest.dich_tai_len('HS1/GCN 1.jpg') == (None, ingest.LOI_LOAI_TAI_LEN)     # kho (anh=False): không nhận ảnh


def test_tinh_trang_va_buoc4_ghep_truoc_khi_ocr(dia_ban_tam, monkeypatch, capsys):
    """Ảnh chép thẳng vào thư mục thôn: tinh_trang_don_vi tính hồ sơ (khóa 'anh'), Bước 4 ghép rồi OCR PDF ghép."""
    from test_ocr_theo_don_vi import _chay, _chuan_bi
    b4 = load_script('4_ocr_processor.py')
    goi = []
    _chuan_bi(b4, monkeypatch, goi)
    nguon = dia_ban_tam.thu_muc_nguon_ocr('Thôn A')
    (nguon / 'HS1').mkdir(parents=True)
    (nguon / 'HS1' / 'GCN 1.jpg').write_bytes(anh((255, 0, 0)))
    (nguon / 'HS1' / 'GT 1.jpg').write_bytes(anh((0, 255, 0)))
    tt = config.tinh_trang_don_vi('Thôn A')
    assert tt['anh'] == {'HS1': 2} and tt['chua_ocr'] == ['HS1'] and tt['sai'] == []
    out = _chay(b4, monkeypatch, capsys, '--don-vi', 'Thôn A')
    assert goi == ['HS1'] and 'ghép 1 ảnh → HS1/HS1 - GCN.pdf (1 trang)' in out and 'Nguồn có 1 hồ sơ (2 PDF)' in out, out
    assert config.tinh_trang_don_vi('Thôn A')['anh'] == {}
