"""Kế hoạch tiếp nhận giai đoạn 2 (13/11/2026): kiểm lô trước khi chuyển (may_chu/batch_check.py, mục 6), sửa trang từ máy tính
(KhoTam.edit_page / change_group, mục 8 — xoay áp lúc ghép PDF), dọn ảnh vùng chờ (may_chu/don_vung_cho.py, mục 15), PDF ổn định (mục 16)."""

import hashlib
import io
from datetime import date, datetime

import pytest
from PIL import Image

from may_chu import anh as ANH
from may_chu import chuyen, don_vung_cho, kho_tam
from may_chu import kiem_lo as KL

LUC = datetime(2026, 11, 2, 8, 0, 0)
TB = {'id': 'tb1a2b3c', 'ten': 'Máy A'}


@pytest.fixture
def kho(dia_ban_tam):
    dia_ban_tam.save_villages(['An Đức'])
    return kho_tam.TempStore(dia_ban_tam.INTAKE_DIR)


def _jpeg(mau='white', size=(400, 300)):
    ra = io.BytesIO()
    Image.new('RGB', size, mau).save(ra, 'JPEG')
    return ANH.normalize_image(ra.getvalue())


def _ho_so(kho, gcn=('red', 'blue'), gt=('green',), ma='AA 00305474', luc=LUC, hoan_tat=True):
    hs = kho.create_dossier('An Đức', TB, 't/p', time=luc)
    for loai, maus in (('GCN', gcn), ('GT', gt)):
        for i, mau in enumerate(maus):
            jpeg, w, h = _jpeg(mau)
            kho.add_page(hs['id'], loai, jpeg, w, h, f'op-{hs["id"]}-{loai}-{i}', time=luc)
    if ma:
        kho.set_code(hs['id'], ma, 'giao_dien')
    return kho.complete(hs['id']) if hoan_tat else kho.read(hs['id'])


def _mau(kho, hs, t):
    """Màu điểm giữa ảnh của trang (để biết file nào đang nằm ở vị trí nào sau khi đổi chỗ)."""
    im = Image.open(kho.path_image(hs, t)).convert('RGB')
    return im.getpixel((im.width // 2, im.height // 2))


def _vi_tri(kho, hs):
    return [(t['loai'], t['stt'], t['tep'], max(range(3), key=lambda i: _mau(kho, hs, t)[i])) for t in hs['trang']]


# ---------------------------------------------------------------- kiểm lô
def test_kiem_lo_ba_muc_va_chuyen_duoc(kho):
    tot = _ho_so(kho, gt=('green', 'yellow'))
    thieu = _ho_so(kho, gcn=('red',), gt=(), ma='AB 123456')
    chua_ro = _ho_so(kho, ma=None)
    trung_a = _ho_so(kho, ma='CD 654321')
    trung_b = _ho_so(kho, ma='cd 654321')
    la = _ho_so(kho, ma='SO 12')
    ds = kho.list_date('2026-11-02')
    kq = KL.batch_check(ds)
    assert {m for m, _ in kq[tot['id']]} <= {KL.SIDE_REPORT}           # ảnh trắng nhỏ: chỉ có lời nhắc chất lượng ảnh
    assert not any(c.startswith(('GCN có', 'GT có', 'Chưa có GT')) for _, c in kq[tot['id']])
    assert ('canh_bao', 'GT 2: ít điểm ảnh, đưa máy lại gần, ảnh mờ') in kq[tot['id']]
    cau = [c for _, c in kq[thieu['id']]]
    assert 'GCN có 1 trang (thường 2: mặt ngoài và mặt trong)' in cau and 'Chưa có GT' in cau and KL.item(kq[thieu['id']]) == KL.SIDE_REPORT
    assert KL.item(kq[chua_ro['id']]) == KL.CHECK
    for h in (trung_a, trung_b):
        assert KL.item(kq[h['id']]) == KL.ERROR and any(c.startswith('Trùng mã với hồ sơ chụp lúc') for _, c in kq[h['id']])
    assert any('không đúng dạng' in c for _, c in kq[la['id']])
    # cảnh báo không giữ lại; cần kiểm chỉ khi tích; lỗi không bao giờ
    assert KL.convert_can(kq[thieu['id']], False)
    assert not KL.convert_can(kq[chua_ro['id']], False) and KL.convert_can(kq[chua_ro['id']], True)
    assert not KL.convert_can(kq[trung_a['id']], True)
    assert KL.total(kq) == {'dat': 0, 'kiem': 1, 'canh_bao': 3, 'loi': 2}
    assert KL.use_in_progress('aa  00305474') and KL.use_in_progress('AB123456') and not KL.use_in_progress('AB 1234567')


def test_kiem_lo_trung_voi_ho_so_da_chuyen_va_trang_thai_trung(kho):
    a = _ho_so(kho, ma='AB 123456')
    kho.set_status(a['id'], kho_tam.CONVERTED, 'chuyen')
    b = _ho_so(kho, ma='AB 123456')
    c = _ho_so(kho, ma='EF 111111')
    kho.set_status(c['id'], kho_tam.DUPLICATE, 'trung', convert={'ly_do': 'Đã có thư mục "EF 111111"'})
    kq = KL.batch_check(kho.list_date('2026-11-02'))
    assert a['id'] not in kq                                        # đã chuyển: không kiểm
    assert KL.item(kq[b['id']]) == KL.ERROR and 'Đã chuyển' in kq[b['id']][0][1]
    assert kq[c['id']][0] == (KL.ERROR, 'Trùng mã: Đã có thư mục "EF 111111" — sửa mã hoặc thôn rồi chuyển lại')


# ---------------------------------------------------------------- sửa trang
def test_xoay_chi_ghi_so_do_va_ap_luc_ghep_pdf(kho, dia_ban_tam):
    hs = _ho_so(kho, gcn=('red',), gt=())
    t = hs['trang'][0]
    sha = hashlib.sha256(kho.path_image(hs, t).read_bytes()).hexdigest()
    hs = kho.edit_page(hs['id'], t['id'], 'xoay_phai')
    hs = kho.edit_page(hs['id'], t['id'], 'xoay_phai', rev=hs['rev'])
    assert kho.page_of(hs, t['id'])['xoay'] == 180
    hs = kho.edit_page(hs['id'], t['id'], 'xoay_trai')
    assert kho.page_of(hs, t['id'])['xoay'] == 90
    assert hashlib.sha256(kho.path_image(hs, t).read_bytes()).hexdigest() == sha          # ảnh gốc không đổi
    with pytest.raises(kho_tam.StaleRevision):
        kho.edit_page(hs['id'], t['id'], 'xoay_trai', rev=hs['rev'] - 1)
    # ghép PDF: trang đã xoay 90° → khổ dọc (400 × 300 thành 300 × 400)
    kq = chuyen.convert_in_dossier_scan(kho, hs['id'], dia_ban_tam.require_locality())
    assert kq['trang_thai'] == kho_tam.CONVERTED, kq
    pdf = dia_ban_tam.ocr_source_folder('An Đức') / 'AA 00305474' / 'AA 00305474 - GCN.pdf'
    import pypdfium2 as pdfium
    p = pdfium.PdfDocument(str(pdf))[0]
    assert p.get_width() < p.get_height()
    assert not (kho.root / kho_tam.CONVERT_DIR / hs['id']).exists()                    # bản xoay tạm đã dọn


def test_doi_loai_doi_cho_va_doi_nhom(kho):
    hs = _ho_so(kho, gcn=('red', 'blue'), gt=('green',), hoan_tat=False)
    gcn1, gcn2 = [t['id'] for t in hs['trang'] if t['loai'] == 'GCN']
    bia = hs['bia_rev']
    # dời GCN 2 lên trước: hai file đổi chỗ, bìa đổi → bia_rev tăng
    hs = kho.edit_page(hs['id'], gcn2, 'len')
    assert _vi_tri(kho, hs) == [('GCN', 1, 'GCN 1.jpg', 2), ('GCN', 2, 'GCN 2.jpg', 0), ('GT', 1, 'GT 1.jpg', 1)]
    assert hs['bia_rev'] == bia + 1
    with pytest.raises(kho_tam.WrongStatus, match='đầu nhóm GCN'):
        kho.edit_page(hs['id'], gcn2, 'len')
    # chuyển GCN (đỏ, đang là GCN 2) sang GT: vào cuối nhóm GT, GCN dồn số
    hs = kho.edit_page(hs['id'], gcn1, 'doi_loai')
    assert _vi_tri(kho, hs) == [('GCN', 1, 'GCN 1.jpg', 2), ('GT', 1, 'GT 1.jpg', 1), ('GT', 2, 'GT 2.jpg', 0)]
    assert (kho.folder(hs['id']) / kho_tam.THUMBNAIL_DIR / 'GT 2.jpg').is_file()
    assert not (kho.folder(hs['id']) / 'GCN 2.jpg').exists()
    # đổi cả nhóm
    hs = kho.change_group(hs['id'])
    assert _vi_tri(kho, hs) == [('GCN', 1, 'GCN 1.jpg', 1), ('GCN', 2, 'GCN 2.jpg', 0), ('GT', 1, 'GT 1.jpg', 2)]
    assert [s['loai'] for s in hs['su_kien'][-3:]] == ['sua_trang', 'sua_trang', 'doi_nhom']


def test_ho_so_hoan_tat_phai_con_gcn_va_da_chuyen_khong_sua(kho):
    hs = _ho_so(kho, gcn=('red',), gt=())
    with pytest.raises(kho_tam.WrongStatus, match='ít nhất một trang GCN'):
        kho.edit_page(hs['id'], hs['trang'][0]['id'], 'doi_loai')
    with pytest.raises(kho_tam.WrongStatus, match='ít nhất một trang GCN'):
        kho.change_group(hs['id'])
    with pytest.raises(ValueError):
        kho.edit_page(hs['id'], hs['trang'][0]['id'], 'lat')
    kho.set_status(hs['id'], kho_tam.CONVERTED, 'chuyen')
    with pytest.raises(kho_tam.WrongStatus, match='Thu hồi'):
        kho.edit_page(hs['id'], hs['trang'][0]['id'], 'xoay_phai')


def test_doi_bia_ma_may_doc_thanh_can_kiem(kho):
    hs = _ho_so(kho, ma=None, hoan_tat=False)
    kho.write_suggestion(hs['id'], 'AA 00305474', False, ['AA 00305474'])
    hs = kho.read(hs['id'])
    assert hs['ma_nguon'] == 'rapidocr' and not hs['can_kiem']
    hs = kho.edit_page(hs['id'], hs['trang'][1]['id'], 'len')
    assert hs['can_kiem'] and hs['ly_do_kiem'] == 'bia_doi'


# ---------------------------------------------------------------- PDF ổn định
def test_ghep_pdf_cung_anh_ra_cung_byte(tmp_path):
    from ocr import ingest
    anh = []
    for i, mau in enumerate(('red', 'blue')):
        p = tmp_path / f'GCN {i + 1}.jpg'
        Image.new('RGB', (600, 800), mau).save(p, quality=90)
        anh.append(p)
    for d in ('a', 'b'):
        (tmp_path / d).mkdir()
        ingest.merge_pdf(anh, tmp_path / d / 'AB 123456 - GCN.pdf')
    a, b = ((tmp_path / d / 'AB 123456 - GCN.pdf').read_bytes() for d in ('a', 'b'))
    assert a == b and b'/CreationDate' not in a and b'/ID' not in a


# ---------------------------------------------------------------- dọn vùng chờ
def test_don_anh_ngay_cu_da_chuyen_het_va_thu_hoi_tra_ve(kho):
    a = _ho_so(kho)
    b = _ho_so(kho, ma='AB 123456')
    moi = _ho_so(kho, ma='CD 654321', luc=datetime(2026, 11, 12, 9, 0, 0))
    kho.set_status(a['id'], kho_tam.CONVERTED, 'chuyen')
    hom_nay = date(2026, 11, 13)
    assert don_vung_cho.cleanup_candidates(kho, hom_nay) == []                    # b còn chờ chuyển
    kho.cancel(b['id'])
    assert don_vung_cho.cleanup_candidates(kho, hom_nay) == [{'ngay': '2026-11-02', 'so_ho_so': 2}]
    assert don_vung_cho.cleanup_candidates(kho, date(2026, 11, 8)) == []          # chưa đủ 7 ngày
    kq = don_vung_cho.cleanup_day(kho, '2026-11-02')
    assert kq['so_ho_so'] == 2
    d = kho.folder(a['id'])
    assert sorted(p.name for p in d.iterdir()) == [kho_tam.DOSSIER_FILE]       # sổ hồ sơ ở lại
    assert len(kho.list_date('2026-11-02')) == 2
    rac = don_vung_cho.trash_folder(kho, a['id'])
    assert (rac / 'GCN 1.jpg').is_file() and (rac / kho_tam.THUMBNAIL_DIR / 'GCN 1.jpg').is_file()
    t = kho.read(a['id'])['trang'][0]
    assert don_vung_cho.find_image(kho, kho.read(a['id']), t) == rac / 'GCN 1.jpg'          # vẫn xem được
    assert don_vung_cho.cleanup_candidates(kho, hom_nay) == []                    # đã dọn: không nhắc nữa
    assert moi['id'] and (kho.folder(moi['id']) / 'GCN 1.jpg').is_file()                 # ngày khác không đụng
    # Thu hồi hồ sơ đã chuyển → ảnh về chỗ cũ, chuyển lại được
    kho.revoke(a['id'])
    assert (d / 'GCN 1.jpg').is_file() and not rac.exists()
    assert don_vung_cho.find_image(kho, kho.read(a['id']), t) == d / 'GCN 1.jpg'


def test_anh_goc_cat_giay_di_theo_trang_va_xoay_cung_lam_ro(kho, dia_ban_tam, monkeypatch):
    """Sau khi gộp cắt giấy / làm rõ màu (PR #261): ảnh gốc '<tên>.goc.jpg' đổi tên theo trang khi dời / đổi loại; lúc ghép PDF trang đã
    xoay rồi mới làm rõ màu."""
    hs = _ho_so(kho, gcn=('red', 'blue'), gt=(), hoan_tat=False)
    g1, g2 = [t['id'] for t in hs['trang'] if t['loai'] == 'GCN']
    d = kho.folder(hs['id'])
    (d / 'GCN 1.goc.jpg').write_bytes(b'goc-cua-g1')
    hs = kho.edit_page(hs['id'], g2, 'len')
    assert (d / 'GCN 2.goc.jpg').read_bytes() == b'goc-cua-g1' and not (d / 'GCN 1.goc.jpg').exists()
    hs = kho.edit_page(hs['id'], g1, 'doi_loai')
    assert (d / 'GT 1.goc.jpg').read_bytes() == b'goc-cua-g1'
    hs = kho.edit_page(hs['id'], g2, 'xoay_phai')
    hs = kho.complete(hs['id'])
    kho.set_code(hs['id'], 'AA 00305474', 'giao_dien')
    monkeypatch.setattr(chuyen.config, 'SERVER_CLARIFY_PDF', True)
    kq = chuyen.convert_in_dossier_scan(kho, hs['id'], dia_ban_tam.require_locality())
    assert kq['trang_thai'] == kho_tam.CONVERTED, kq
    import pypdfium2 as pdfium
    p = pdfium.PdfDocument(str(dia_ban_tam.ocr_source_folder('An Đức') / 'AA 00305474' / 'AA 00305474 - GCN.pdf'))[0]
    assert p.get_width() < p.get_height()


def test_trung_ngay_do_may_doc_chi_bao_mot_lan(kho):
    """Thử trên emulator 13/11/2026: hai hồ sơ máy đọc cùng mã → write_suggestion đánh can_kiem 'trung_ngay'; khung chi tiết chỉ hiện lỗi trùng
    (nói rõ hồ sơ nào), không thêm dòng cần kiểm "Trùng mã với hồ sơ khác trong ngày"."""
    ids = []
    for _ in range(2):
        hs = _ho_so(kho, ma=None, hoan_tat=False)
        kho.write_suggestion(hs['id'], 'AA 00305474', False, ['AA 00305474'])
        ids.append(kho.complete(hs['id'])['id'])
    kq = KL.batch_check(kho.list_date('2026-11-02'))
    for i in ids:
        assert kho.read(i)['ly_do_kiem'] == 'trung_ngay'
        assert [m for m, _ in kq[i] if m != KL.SIDE_REPORT] == [KL.ERROR]
