"""Vùng chờ hồ sơ chụp từ điện thoại (scripts/may_chu/kho_tam.py, anh.py) và bàn giao vào ho_so_quet (chuyen.py)."""

import io
import json
from datetime import datetime

import pytest
from PIL import Image

from may_chu import anh as ANH
from may_chu import chuyen, kho_tam
from ocr import ingest

LUC = datetime(2026, 11, 9, 8, 12, 3)
TB = {'id': 'tb1a2b3c', 'ten': 'Điện thoại Thắng'}


def anh_bytes(mau='white', size=(3000, 2000), dinh_dang='JPEG'):
    ra = io.BytesIO()
    Image.new('RGB', size, mau).save(ra, dinh_dang)
    return ra.getvalue()


@pytest.fixture
def kho(dia_ban_tam):
    dia_ban_tam.save_villages(['An Đức'])
    return kho_tam.TempStore(dia_ban_tam.INTAKE_DIR)


def _them(kho, hid, loai, op, mau='white', thay=None):
    jpeg, w, h = ANH.normalize_image(anh_bytes(mau))
    return kho.add_page(hid, loai, jpeg, w, h, op, replace=thay, time=LUC)


# ---------------------------------------------------------------- anh.py
def test_chuan_hoa_anh_thu_nho_bo_exif_va_tu_choi_heic():
    jpeg, w, h = ANH.normalize_image(anh_bytes(size=(5000, 2500)))
    assert (w, h) == (2500, 1250)
    im = Image.open(io.BytesIO(jpeg))
    assert im.format == 'JPEG' and not im.getexif()
    with pytest.raises(ANH.InvalidImage, match='HEIC'):
        ANH.normalize_image(b'\x00\x00\x00\x18ftypheic' + b'\x00' * 40)
    with pytest.raises(ANH.InvalidImage, match='JPEG hoặc PNG'):
        ANH.normalize_image(anh_bytes(dinh_dang='GIF'))
    with pytest.raises(ANH.BrokenImage):
        ANH.normalize_image(b'khong phai anh')
    nho = Image.open(io.BytesIO(ANH.thumbnail(jpeg)))
    assert max(nho.size) == 320


# ---------------------------------------------------------------- kho_tam.py
def test_tao_ho_so_theo_ngay_va_them_trang_idempotent(kho):
    hs = kho.create_dossier('An  Đức', TB, 't/p', time=LUC)
    assert hs['id'].startswith('20261109_081203_tb1a_') and hs['thon'] == 'An Đức' and hs['trang_thai'] == kho_tam.CAPTURING
    assert kho.folder(hs['id']).parent.name == '2026-11-09'
    t1, hs, moi = _them(kho, hs['id'], 'gcn', 'op-000000000001')
    assert moi and t1['tep'] == 'GCN 1.jpg' and t1['stt'] == 1
    t1b, hs, moi = _them(kho, hs['id'], 'gcn', 'op-000000000001', mau='black')      # gửi lại cùng op: không thêm
    assert not moi and t1b['id'] == t1['id'] and len(hs['trang']) == 1
    _them(kho, hs['id'], 'gt', 'op-000000000002')
    t3, hs, _ = _them(kho, hs['id'], 'gcn', 'op-000000000003')
    assert [t['tep'] for t in hs['trang']] == ['GCN 1.jpg', 'GCN 2.jpg', 'GT 1.jpg']
    d = kho.folder(hs['id'])
    assert sorted(p.name for p in d.iterdir()) == ['GCN 1.jpg', 'GCN 2.jpg', 'GT 1.jpg', '_thu_nho', 'ho_so.json']
    assert not list(d.glob('*.part')) and (d / '_thu_nho' / 'GT 1.jpg').exists()
    assert json.loads((d / 'ho_so.json').read_text(encoding='utf-8'))['rev'] == hs['rev'] == 4


def test_chup_lai_va_xoa_trang_danh_lai_stt(kho):
    hs = kho.create_dossier('An Đức', TB, 't/p', time=LUC)
    hid = hs['id']
    t1 = _them(kho, hid, 'GCN', 'op-000000000001')[0]
    t2 = _them(kho, hid, 'GCN', 'op-000000000002')[0]
    _them(kho, hid, 'GCN', 'op-000000000003')
    moi, hs, _ = _them(kho, hid, 'GCN', 'op-000000000004', mau='black', thay=t1['id'])
    assert moi['stt'] == 1 and moi['tep'] == 'GCN 1.jpg' and t1['id'] not in [t['id'] for t in hs['trang']]
    assert (kho.folder(hid) / '_xoa' / f'GCN 1_{t1["id"]}.jpg').exists()
    assert 'op-000000000001' not in hs['op']
    hs = kho.delete_page(hid, t2['id'])
    assert [t['tep'] for t in hs['trang']] == ['GCN 1.jpg', 'GCN 2.jpg']
    assert sorted(p.name for p in kho.folder(hid).glob('GCN*.jpg')) == ['GCN 1.jpg', 'GCN 2.jpg']
    assert Image.open(kho.folder(hid) / 'GCN 1.jpg').getpixel((0, 0)) == (0, 0, 0)       # ảnh thay là ảnh đen


def test_goi_y_ma_khong_de_ma_tay_va_hoan_tat_chuaro(kho):
    hs = kho.create_dossier('An Đức', TB, 't/p', time=LUC)
    hid = hs['id']
    hs = kho.write_suggestion(hid, 'AA 00305474', False, ['AA 00305474'], 1.2)
    assert hs['ma'] == 'AA 00305474' and hs['can_kiem'] is False and hs['ma_nguon'] == 'rapidocr'
    hs = kho.set_code(hid, ' aa  00305475 ', 'dien_thoai', rev=hs['rev'])
    assert hs['ma'] == 'aa 00305475' and hs['ma_nguon'] == 'tay_dien_thoai' and hs['su_kien'][-1]['chi_tiet'] == {
        'tu': 'AA 00305474', 'den': 'aa 00305475', 'boi': 'dien_thoai'}
    hs = kho.write_suggestion(hid, 'AA 00305474', False, ['AA 00305474'])                  # máy đọc lại: không đè mã tay
    assert hs['ma'] == 'aa 00305475' and hs['ma_goi_y'] == 'AA 00305474'
    with pytest.raises(kho_tam.StaleRevision):
        kho.set_code(hid, 'AB 1', 'giao_dien', rev=1)
    with pytest.raises(ValueError, match='chữ số'):
        kho.set_code(hid, 'khong co so', 'giao_dien')
    with pytest.raises(kho_tam.WrongStatus, match='Chưa có trang GCN'):
        kho.complete(hid)
    # hồ sơ khác không đọc được mã → CHUARO
    hs2 = kho.create_dossier('An Đức', TB, 't/p', time=LUC)
    _them(kho, hs2['id'], 'GCN', 'op-000000000009')
    hs2 = kho.complete(hs2['id'])
    assert hs2['ma'] == 'CHUARO_20261109_1' and hs2['can_kiem'] is True and hs2['trang_thai'] == kho_tam.WAITING_CONVERT
    hs3 = kho.create_dossier('An Đức', TB, 't/p', time=LUC)
    _them(kho, hs3['id'], 'GCN', 'op-000000000010')
    assert kho.complete(hs3['id'])['ma'] == 'CHUARO_20261109_2'
    with pytest.raises(kho_tam.WrongStatus, match='không nhận thêm trang'):
        _them(kho, hs3['id'], 'GT', 'op-000000000011')
    tt = kho_tam.summary(kho.list_date('2026-11-09'))
    assert tt['tong'] == 3 and tt['trang_thai']['cho_chuyen'] == 2 and tt['can_kiem'] == 2 and tt['da_sua_ma'] == 1
    assert tt['thon'] == {'An Đức': 3} and tt['thiet_bi'] == {'Điện thoại Thắng': 3} and tt['trang'] == {'GCN': 2, 'GT': 0}
    assert kho.dates() == ['2026-11-09']


def test_doc_id_la_va_huy(kho):
    with pytest.raises(kho_tam.Missing):
        kho.read('../x')
    with pytest.raises(kho_tam.Missing):
        kho.read('20261109_000000_abcd_0000')
    hs = kho.create_dossier('An Đức', TB, 't/p', time=LUC)
    assert kho.cancel(hs['id'])['trang_thai'] == kho_tam.CANCELLED
    assert kho_tam.summary(kho.list_date('2026-11-09')) ['huy'] == 1


# ---------------------------------------------------------------- chuyen.py
def _ho_so_cho_chuyen(kho, ma='AA 00305474', gt=True):
    hs = kho.create_dossier('An Đức', TB, 't/p', time=LUC)
    _them(kho, hs['id'], 'GCN', f'op-{hs["id"]}-1')
    _them(kho, hs['id'], 'GCN', f'op-{hs["id"]}-2', mau='black')
    if gt:
        _them(kho, hs['id'], 'GT', f'op-{hs["id"]}-3')
    kho.write_suggestion(hs['id'], ma, False, [ma])
    return kho.complete(hs['id'])


def test_chuyen_dung_pdf_ten_chuan_va_buoc_4_thay_mot_ho_so(kho, dia_ban_tam):
    cfg = dia_ban_tam
    dd = cfg.require_locality()
    hs = _ho_so_cho_chuyen(kho)
    nguon = cfg.ocr_source_folder('An Đức')
    assert not list(nguon.iterdir())                      # Hoàn tất chưa ghi gì vào ho_so_quet
    hs = chuyen.convert_in_dossier_scan(kho, hs['id'], dd)
    assert hs['trang_thai'] == kho_tam.CONVERTED and hs['chuyen']['pdf'] == ['AA 00305474 - GCN.pdf', 'AA 00305474 - GT.pdf']
    d = nguon / 'AA 00305474'
    assert sorted(p.name for p in d.iterdir()) == ['AA 00305474 - GCN.pdf', 'AA 00305474 - GT.pdf']   # không chép ảnh gốc (_anh_da_ghep)
    from pypdf import PdfReader
    assert len(PdfReader(d / 'AA 00305474 - GCN.pdf').pages) == 2 and len(PdfReader(d / 'AA 00305474 - GT.pdf').pages) == 1
    files = [str(p.relative_to(nguon)) for p in nguon.rglob('*') if p.is_file()]
    ho_so, sai, zips = ingest.phan_tich_nguon(files)
    assert set(ho_so) == {'AA 00305474'} and not sai and not zips
    assert not (kho.root / kho_tam.CONVERT_DIR / hs['id']).exists()
    assert hs['chuyen']['dich'] == 'dau_vao/ho_so_quet/An Đức/AA 00305474'


def test_chuyen_tu_choi_trung_thu_muc_da_ocr_va_vung_cho(kho, dia_ban_tam):
    cfg = dia_ban_tam
    dd = cfg.require_locality()
    hs1 = _ho_so_cho_chuyen(kho)
    chuyen.convert_in_dossier_scan(kho, hs1['id'], dd)
    hs2 = _ho_so_cho_chuyen(kho, 'aa 00305474')                      # cùng mã, khác hoa/thường
    hs2 = chuyen.convert_in_dossier_scan(kho, hs2['id'], dd)
    assert hs2['trang_thai'] == kho_tam.DUPLICATE and 'Đã có thư mục' in hs2['chuyen']['ly_do']
    # đã OCR ở phiên nào đó của địa bàn
    j = cfg.batch_folder('ocr_an_duc')['DOSSIER'] / 'CV 300012' / 'CV_300012.json'
    j.parent.mkdir(parents=True)
    j.write_text('{}', encoding='utf-8')
    hs3 = _ho_so_cho_chuyen(kho, 'CV 300012', gt=False)
    hs3 = chuyen.convert_in_dossier_scan(kho, hs3['id'], dd)
    assert hs3['trang_thai'] == kho_tam.DUPLICATE and 'đã OCR ở phiên ocr_an_duc' in hs3['chuyen']['ly_do']
    # hai hồ sơ cùng mã trong vùng chờ: cái thứ hai bị chặn
    hs4 = _ho_so_cho_chuyen(kho, 'AB 123456')
    hs5 = _ho_so_cho_chuyen(kho, 'AB 123456')
    assert chuyen.check_center('AB 123456', 'An Đức', dd, kho, set_result_id=hs5['id']).startswith('Trùng mã với hồ sơ chụp lúc')
    assert chuyen.check_center('AB 123457', 'An Đức', dd, kho) == ''
    # sửa mã → quay về chờ chuyển rồi chuyển được
    hs2 = kho.set_code(hs2['id'], 'AA 00305499', 'giao_dien')
    assert hs2['trang_thai'] == kho_tam.WAITING_CONVERT
    assert chuyen.convert_in_dossier_scan(kho, hs2['id'], dd)['trang_thai'] == kho_tam.CONVERTED
    with pytest.raises(kho_tam.WrongStatus):
        chuyen.convert_in_dossier_scan(kho, hs2['id'], dd)
    with pytest.raises(kho_tam.WrongStatus, match='đã chuyển'):
        kho.set_code(hs2['id'], 'AA 1', 'giao_dien')
    assert hs4['id']        # hồ sơ hs4 vẫn chờ


def test_dot_a_trung_ma_trong_ngay_va_phien_ban_bia(kho):
    """Đợt A (09/11/2026): hai hồ sơ cùng ngày máy đọc cùng mã → cả hai cần kiểm 'trung_ngay'; kết quả OCR của bìa cũ (bia_rev cũ) bị bỏ
    khi bìa đã đổi (chụp lại / xóa trang GCN 1); mã sửa tay xóa lý do kiểm."""
    a = kho.create_dossier('An Đức', TB, 't/p', time=LUC)
    _, a, _ = _them(kho, a['id'], 'GCN', 'op-a00000000001')
    assert a['bia_rev'] == 1
    a = kho.write_suggestion(a['id'], 'AA 00305474', False, ['AA 00305474'], reason='', cover_rev=1)
    assert a['ma'] == 'AA 00305474' and a['can_kiem'] is False and a['ly_do_kiem'] == ''
    b = kho.create_dossier('An Đức', TB, 't/p', time=LUC)
    _them(kho, b['id'], 'GCN', 'op-b00000000001')
    b = kho.write_suggestion(b['id'], 'aa 00305474', False, ['AA 00305474'])
    assert b['can_kiem'] is True and b['ly_do_kiem'] == 'trung_ngay'
    a = kho.read(a['id'])
    assert a['can_kiem'] is True and a['ly_do_kiem'] == 'trung_ngay' and a['su_kien'][-1]['loai'] == 'trung_ngay'
    # sửa tay hồ sơ b → hết cần kiểm, lý do trống; hồ sơ a vẫn được đánh dấu để người kiểm xem
    b = kho.set_code(b['id'], 'AB 123456', 'giao_dien')
    assert b['can_kiem'] is False and b['ly_do_kiem'] == ''
    # chụp lại trang GCN 1 → bia_rev tăng, kết quả OCR gửi với bia_rev cũ bị bỏ, kết quả đúng bìa mới được ghi
    t1 = next(t for t in a['trang'] if t['loai'] == 'GCN' and t['stt'] == 1)
    _, a, _ = _them(kho, a['id'], 'GCN', 'op-a00000000002', mau='black', thay=t1['id'])
    assert a['bia_rev'] == 2
    a = kho.write_suggestion(a['id'], 'ZZ 999999', False, ['ZZ 999999'], cover_rev=1)
    assert a['ma'] == 'AA 00305474' and a['ma_goi_y'] == 'AA 00305474'
    a = kho.write_suggestion(a['id'], 'ZZ 999999', False, ['ZZ 999999'], cover_rev=2)
    assert a['ma'] == 'ZZ 999999' and a['can_kiem'] is False
    # thêm GCN 2 không đổi bìa; xóa GCN 1 thì GCN 2 thành bìa → bia_rev tăng
    t2, a, _ = _them(kho, a['id'], 'GCN', 'op-a00000000003')
    assert a['bia_rev'] == 2
    a = kho.delete_page(a['id'], next(t['id'] for t in a['trang'] if t['loai'] == 'GCN' and t['stt'] == 1))
    assert a['bia_rev'] == 3 and a['trang'][0]['id'] == t2['id'] and a['trang'][0]['stt'] == 1
    # lý do không đọc được tự điền khi không có mã
    assert kho.write_suggestion(a['id'], None, True, [])['ly_do_kiem'] == 'khong_doc_duoc'
    assert kho.write_suggestion(a['id'], None, True, [], reason='trang_noi_dung')['ly_do_kiem'] == 'trang_noi_dung'


def test_chep_gt_tu_ho_so_khac(kho, dia_ban_tam):
    """13/11/2026 — một chủ nhiều GCN cùng một CCCD: copy_gt chép trang GT của hồ sơ nguồn thành file riêng (ảnh + ảnh nhỏ, GT 1…n,
    sha256), ghi gt_chep_tu + sự kiện; gửi lại cùng nguồn không chép lần hai; từ chối hồ sơ đã có GT / không đang chụp, nguồn là chính
    nó, khác ngày, khác địa bàn, đã hủy, không có GT; hồ sơ đích chuyển được như hồ sơ tự chụp GT."""
    nguon = kho.create_dossier('An Đức', TB, 't/p', time=LUC)
    _them(kho, nguon['id'], 'GCN', 'op-ng-00000001')
    t_gt = [_them(kho, nguon['id'], 'GT', f'op-ng-0000000{i}', mau=m)[0] for i, m in ((2, 'white'), (3, 'black'))]
    kho.write_suggestion(nguon['id'], 'AA 00305474', False, ['AA 00305474'])
    dich = kho.create_dossier('An Đức', {'id': 'tb9z', 'ten': 'Máy khác'}, 't/p', time=LUC)
    _them(kho, dich['id'], 'GCN', 'op-dc-00000001')
    _them(kho, dich['id'], 'GCN', 'op-dc-00000002')
    assert [h['id'] for h in kho.source_gt(dich['id'])] == [nguon['id']]
    assert kho.source_gt(nguon['id']) == []                                           # hồ sơ đích chưa có GT: không phải nguồn
    with pytest.raises(kho_tam.StaleRevision):
        kho.copy_gt(dich['id'], nguon['id'], rev=0)
    hs = kho.copy_gt(dich['id'], nguon['id'], rev=kho.read(dich['id'])['rev'], time=LUC)
    gt = [t for t in hs['trang'] if t['loai'] == 'GT']
    assert [(t['stt'], t['tep']) for t in gt] == [(1, 'GT 1.jpg'), (2, 'GT 2.jpg')]
    assert [t['sha256'] for t in gt] == [t['sha256'] for t in t_gt] and {t['id'] for t in gt}.isdisjoint({t['id'] for t in t_gt})
    d, d_ng = kho.folder(dich['id']), kho.folder(nguon['id'])
    for t in gt:
        assert (d / t['tep']).read_bytes() == (d_ng / t['tep']).read_bytes() and (d / '_thu_nho' / t['tep']).is_file()
        assert hs['op'][t['op']] == t['id']
    assert Image.open(d / 'GT 2.jpg').getpixel((0, 0)) == (0, 0, 0)                 # đúng thứ tự trang nguồn
    assert hs['gt_chep_tu'] == nguon['id'] and hs['su_kien'][-1]['loai'] == 'chep_gt'
    assert hs['su_kien'][-1]['chi_tiet'] == {'tu': nguon['id'], 'ma': 'AA 00305474', 'so_trang': 2}
    assert kho.copy_gt(dich['id'], nguon['id'])['rev'] == hs['rev']                  # gửi lại cùng nguồn: không chép lần hai
    assert len([t for t in kho.read(nguon['id'])['trang'] if t['loai'] == 'GT']) == 2  # nguồn không đổi
    with pytest.raises(kho_tam.WrongStatus, match='đã có trang GT'):
        kho.copy_gt(dich['id'], kho.create_dossier('An Đức', TB, 't/p', time=LUC)['id'])
    # từ chối theo nguồn
    moi = kho.create_dossier('An Đức', TB, 't/p', time=LUC)
    with pytest.raises(kho_tam.WrongStatus, match='hồ sơ khác'):
        kho.copy_gt(moi['id'], moi['id'])
    with pytest.raises(kho_tam.WrongStatus, match='chưa có trang GT'):
        kho.copy_gt(moi['id'], kho.create_dossier('An Đức', TB, 't/p', time=LUC)['id'])
    hom_truoc = kho.create_dossier('An Đức', TB, 't/p', time=datetime(2026, 11, 8, 9, 0, 0))
    _them(kho, hom_truoc['id'], 'GT', 'op-ht-00000001')
    with pytest.raises(kho_tam.WrongStatus, match='cùng ngày'):
        kho.copy_gt(moi['id'], hom_truoc['id'])
    khac_db = kho.create_dossier('An Đức', TB, 't/q', time=LUC)
    _them(kho, khac_db['id'], 'GT', 'op-kd-00000001')
    with pytest.raises(kho_tam.WrongStatus, match='cùng địa bàn'):
        kho.copy_gt(moi['id'], khac_db['id'])
    huy = kho.create_dossier('An Đức', TB, 't/p', time=LUC)
    _them(kho, huy['id'], 'GT', 'op-hu-00000001')
    kho.cancel(huy['id'])
    with pytest.raises(kho_tam.WrongStatus, match='hủy'):
        kho.copy_gt(moi['id'], huy['id'])
    assert {h['id'] for h in kho.source_gt(moi['id'])} == {nguon['id'], dich['id']}
    with pytest.raises(kho_tam.Missing):
        kho.copy_gt(moi['id'], '20261109_000000_xxxx_0000')
    # hồ sơ đích không đang chụp
    _them(kho, moi['id'], 'GCN', 'op-mo-00000001')
    kho.complete(moi['id'])
    with pytest.raises(kho_tam.WrongStatus, match='không chép GT'):
        kho.copy_gt(moi['id'], nguon['id'])
    # xóa hết trang GT đã chép: bỏ gt_chep_tu
    hs2 = kho.delete_page(dich['id'], gt[0]['id'])
    assert hs2['gt_chep_tu'] == nguon['id']
    assert 'gt_chep_tu' not in kho.delete_page(dich['id'], next(t['id'] for t in hs2['trang'] if t['loai'] == 'GT'))
    # chép lại rồi chuyển được như hồ sơ tự chụp GT
    kho.copy_gt(dich['id'], nguon['id'])
    kho.set_code(dich['id'], 'AA 00305475', 'dien_thoai')
    kho.complete(dich['id'])
    hs = chuyen.convert_in_dossier_scan(kho, dich['id'], dia_ban_tam.require_locality())
    assert hs['trang_thai'] == kho_tam.CONVERTED and hs['chuyen']['pdf'] == ['AA 00305475 - GCN.pdf', 'AA 00305475 - GT.pdf']
