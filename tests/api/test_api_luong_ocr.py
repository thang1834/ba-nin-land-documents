"""API trang Chạy bước OCR (router api/routers/luong_ocr.py + api/chay_buoc.py + api/tai_len.py) — danh sách kiểm 03-chay-buoc.md "Bổ sung
sau soát" mục D, nhãn [OCR] và [Chung], chế độ máy. Thay các test AppTest: test_ui_pages (theo đơn vị trên máy, tên đơn vị sai, Ép chạy lại
một lần, khóa tải lên khi Bước 4 của đơn vị chạy, khóa nút khi không gọi được model), test_thon (cả xã), test_xuat_ho_so,
test_rs_ddk_giao_dien, test_ocr_lai_chua_xong (câu đếm). Chế độ kho: tests/api/test_api_luong_kho.py."""

import io
import json
import zipfile
from datetime import date

import pytest

from core import commands
from test_api_luong_excel import _goi_start, gia_viec_xong

URL = '/api/luong-ocr'
PDF = 'application/pdf'


@pytest.fixture
def thon_bd(dia_ban_tam, may, monkeypatch):
    """Đơn vị OCR 'Bích Động' (ô Thôn / TDP của thanh bên), model OCR giả gọi được."""
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (True, 'giả'))
    dia_ban_tam.luu_tdp('t/p', 'Bích Động')
    may.lay_nc()
    return dia_ban_tam


def _tep(*ds):
    """[(tên kèm đường dẫn tương đối, bytes)] → (files, data) của multipart: phần `tep` + trường `duong_dan` cùng thứ tự."""
    return [('tep', (t.rsplit('/', 1)[-1], nd, PDF)) for t, nd in ds], {'duong_dan': [t for t, _ in ds]}


def _tai_len(may, *ds):
    files, data = _tep(*ds)
    return may.post(f'{URL}/tai-len-ho-so', files=files, data=data)


def _da_ocr(cfg, phien, ma, chua_xong=None):
    d = cfg.thu_muc_dot(phien)['HO_SO'] / ma
    d.mkdir(parents=True, exist_ok=True)
    (d / f'{ma}.json').write_text('{}', encoding='utf-8')
    cfg.thu_muc_dot(phien)['MANIFEST'].write_text('{}', encoding='utf-8')
    if chua_xong is not None:
        cfg.thu_muc_dot(phien)['TONG_KET'].write_text(json.dumps({'ho_so_chua_xong': chua_xong}), encoding='utf-8')


def _yc(buoc, **ts):
    return {'buoc': buoc, 'tham_so': ts}


# ------------------------------------------------------------------------------------------------ ngữ cảnh
def test_ngu_canh_don_vi(thon_bd, may):
    d = may.get(f'{URL}/ngu-canh').json()
    assert d['don_vi'] == {'ten': 'Bích Động', 'loi': '', 'phien': 'ocr_bich_dong', 'phien_ddk': 'ddk_bich_dong', 'ca_xa': False,
                           'thon': [], 'trung_phien': []}
    assert [(b['so'], b['nhan'], b['trang_thai']) for b in d['buoc']] == [(4, 'Bước 4 — OCR hồ sơ quét', 'chua'),
                                                                         (5, 'Bước 5 — Báo cáo Excel', 'chua')]
    assert d['so_nhan_cpu'] >= 1 and d['tesseract_bat'] is False and d['phien5'] == [] and d['phien_tao_lai'] == []


def test_ten_don_vi_sai_chan_trang(dia_ban_tam, may, dv, monkeypatch):
    """D.17: tên đơn vị không dùng được → câu lỗi (trang dừng); lệnh chạy / tải lên 422, không ghi gì."""
    monkeypatch.setattr('core.paths.don_vi_ocr', lambda: 'a?b')
    d = may.get(f'{URL}/ngu-canh').json()
    assert d['don_vi']['loi'].endswith('chọn thôn / TDP khác ở ô Địa bàn làm việc đầu trang') and 'buoc' not in d
    goi = _goi_start(dv, monkeypatch)
    assert may.post(f'{URL}/chay', json=_yc(4)).status_code == 422 and goi == []
    r = _tai_len(may, ('HS1 - GCN.pdf', b'%PDF'))
    assert r.status_code == 422 and r.json()['ma'] == 'don_vi_sai'
    assert not dia_ban_tam.INPUT_HO_SO.exists() or not any(dia_ban_tam.INPUT_HO_SO.rglob('*.pdf'))


def test_ca_xa_khoa_buoc4_va_bao_cao_gom(dia_ban_tam, may, dv, monkeypatch):
    """D.29, D.56, D.30 (test_thon): cả xã có thon.json — OCR mới / OCR đơn khóa với câu chọn thôn, Chỉ tạo lại bảng vẫn chạy; hồ sơ chưa
    chia thôn; Bước 5 chọn thôn đã xong → nhiều --dot; chọn thôn chưa xong → 422."""
    cfg = dia_ban_tam
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (True, 'giả'))
    cfg.THON_PATH.parent.mkdir(parents=True, exist_ok=True)
    cfg.THON_PATH.write_text(json.dumps({'thon': ['Thôn A', 'Thôn B', 'Thôn C']}, ensure_ascii=False), encoding='utf-8')
    for ph in ('ocr_thon_a', 'ocr_thon_b', 'ddk_thon_a'):
        _da_ocr(cfg, ph, 'HS1', {})
    xa = cfg.thu_muc_nguon_ocr(cfg.ten_don_vi(__import__('core.paths', fromlist=['x']).don_vi_ocr()))
    (xa / 'HS9').mkdir(parents=True)
    (xa / 'HS9' / 'HS9 - GCN.pdf').write_bytes(b'%PDF')
    may.lay_nc()
    d = may.get(f'{URL}/ngu-canh').json()
    assert d['don_vi']['ca_xa'] and d['chua_chia_thon'] == 1
    assert d['thon5'] == {'xong': ['Thôn A', 'Thôn B'], 'chua': ['Thôn C'], 'ddk': ['Thôn A']}
    for che_do in ('moi', 'ddk'):
        k = may.post(f'{URL}/kiem-lenh', json=_yc(4, che_do4=che_do)).json()
        assert k['loi'] == 'Bước 4 cần đơn vị OCR — chọn một thôn để OCR ở ô Địa bàn làm việc đầu trang', che_do
    assert may.get(f'{URL}/ho-so-don-vi').json() == {'ca_xa': True}
    r = _tai_len(may, ('HS1 - GCN.pdf', b'%PDF'))
    assert r.status_code == 422 and r.json()['ma'] == 'ca_xa'
    goi = _goi_start(dv, monkeypatch)
    assert may.post(f'{URL}/chay', json=_yc(4, che_do4='tao_lai', phien_tao_lai='ocr_thon_a')).status_code == 202
    assert goi[-1][1:3] == ('4_ocr_processor.py', ['--dot', 'ocr_thon_a', '--chi-tao-ra-soat'])
    assert may.post(f'{URL}/chay', json=_yc(5, thon5=['Thôn A', 'Thôn B'])).status_code == 202
    assert goi[-1][2] == ['--dot', 'ocr_thon_a', 'ocr_thon_b']
    # 14/11/2026: Kèm đơn ĐKĐĐ → thêm phiên ddk_<thôn> đã xong của thôn chọn (Thôn B chưa có phiên đơn)
    assert may.post(f'{URL}/chay', json=_yc(5, thon5=['Thôn A', 'Thôn B'], kem_ddk5=True)).status_code == 202
    assert goi[-1][2] == ['--dot', 'ocr_thon_a', 'ocr_thon_b', 'ddk_thon_a']
    r = may.post(f'{URL}/chay', json=_yc(5, thon5=['Thôn C']))
    assert r.status_code == 422 and r.json()['truong'] == 'thon5'
    assert may.post(f'{URL}/kiem-lenh', json=_yc(5, thon5=[])).json()['loi'] == 'Bước 5 cần chọn phiên Bước 4 — chọn ít nhất một thôn'


# ------------------------------------------------------------------------------------------------ 📎 tải hồ sơ (chế độ máy)
def test_tai_len_file_zip_thu_muc_khong_de(thon_bd, may):
    """D.5, D.6, D.8, D.9, D.51 (test_ui_pages::…_ocr_theo_don_vi_tren_may): nhiều PDF + ZIP + cả thư mục (đường dẫn tương đối) →
    <đơn vị>/<Mã>/; tên sai, ZIP lồng, file ẩn Mac bị bỏ kèm lý do; tải lại không đè."""
    cfg = thon_bd
    nguon = cfg.thu_muc_nguon_ocr('Bích Động')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('HS3/GT.pdf', b'%PDF 3t')
        z.writestr('HS3/HS3 - GCN.pdf', b'%PDF 3g')
        z.writestr('trong.zip', b'PK')
        z.writestr('__MACOSX/HS3/._GT.pdf', b'x')
    files = [('tep', ('HS1 - GCN.pdf', b'%PDF 1g', PDF)), ('tep', ('bo.zip', buf.getvalue(), 'application/zip')),
             ('tep', ('scan_001.pdf', b'%PDF sai', PDF)), ('tep', ('GCN.pdf', b'%PDF 2g', PDF)), ('tep', ('GT_1.pdf', b'%PDF 2t', PDF)),
             ('tep', ('GCN.pdf', b'%PDF roi', PDF))]
    data = {'duong_dan': ['HS1 - GCN.pdf', 'bo.zip', 'scan_001.pdf', 'Quét 29-10/HS2/GCN.pdf', 'Quét 29-10/HS2/GT_1.pdf', 'GCN.pdf']}
    r = may.post(f'{URL}/tai-len-ho-so', files=files, data=data)
    assert r.status_code == 200, r.json()
    d = r.json()
    assert d['don_vi'] == 'Bích Động' and d['so_file'] == 5 and d['ho_so'] == ['HS1', 'HS2', 'HS3'] and d['da_ocr_tu_truoc'] == []
    bo = {b['ten']: b['ly_do'] for b in d['bo']}
    assert bo['scan_001.pdf'].startswith('tên file không đúng cú pháp') and 'ZIP nằm trong ZIP' in bo['bo.zip/trong.zip']
    assert 'Chọn Thư mục' in bo['GCN.pdf'] and 'Upload directories' not in bo['GCN.pdf']                    # 03 B.18
    assert sorted(p.relative_to(nguon).as_posix() for p in nguon.rglob('*.pdf')) == [
        'HS1/HS1 - GCN.pdf', 'HS2/HS2 - GCN.pdf', 'HS2/HS2 - GT_1.pdf', 'HS3/HS3 - GCN.pdf', 'HS3/HS3 - GT.pdf']
    assert not list(nguon.rglob('*.part'))
    d = _tai_len(may, ('HS1 - GCN.pdf', b'%PDF khac'), ('HS1 - GCN.pdf', b'%PDF 1g')).json()
    assert d['so_file'] == 0 and 'KHÁC nội dung — không đè' in d['bo'][0]['ly_do'] and 'cùng nội dung' in d['bo'][1]['ly_do']
    assert (nguon / 'HS1' / 'HS1 - GCN.pdf').read_bytes() == b'%PDF 1g'


def test_tai_len_ho_so_da_ocr_tu_truoc(thon_bd, may):
    """D.51 / RV-6: hồ sơ vừa nhận file đã OCR từ trước → danh sách cảnh báo; hồ sơ chưa OCR xong thì không (OCR mới làm lại)."""
    cfg = thon_bd
    _da_ocr(cfg, 'ocr_bich_dong', 'HS1', {'HS2': 1})
    _da_ocr(cfg, 'ocr_bich_dong', 'HS2', {'HS2': 1})
    d = _tai_len(may, ('HS1 - GT.pdf', b'%PDF'), ('HS2 - GT.pdf', b'%PDF'), ('HS3 - GT.pdf', b'%PDF')).json()
    assert d['ho_so'] == ['HS1', 'HS2', 'HS3'] and d['da_ocr_tu_truoc'] == ['HS1']


@pytest.mark.parametrize('ten,ly_do', [('../x.pdf', 'đường dẫn không hợp lệ'), ('C:/x.pdf', 'đường dẫn không hợp lệ'),
                                       ('HS1 - GCN.exe', 'chỉ nhận PDF, ảnh (JPG, PNG, TIF) hoặc ZIP')])
def test_tai_len_ten_sai_khong_ghi(thon_bd, may, ten, ly_do):
    d = _tai_len(may, (ten, b'MZ')).json()
    assert d['so_file'] == 0 and d['bo'][0]['ly_do'].startswith(ly_do)
    assert not thon_bd.INPUT_HO_SO.exists() or not any(p.is_file() for p in thon_bd.INPUT_HO_SO.rglob('*'))


def test_tai_len_anh_ghep_pdf(thon_bd, may):
    """Chế độ máy nhận ảnh chụp trong <Mã>/ và ghép ngay thành PDF (ingest.luu_tai_len)."""
    from PIL import Image
    b = io.BytesIO()
    Image.new('RGB', (40, 30), 'white').save(b, 'JPEG')
    files = [('tep', ('1.jpg', b.getvalue(), 'image/jpeg'))]
    d = may.post(f'{URL}/tai-len-ho-so', files=files, data={'duong_dan': ['AB 123456/GCN 1.jpg']}).json()
    assert d['ghep'] and d['ghep'][0]['ghi_chu'].startswith('ghép ảnh thành PDF'), d


def test_tai_len_tab_khac_doi_thon_409_khong_ghi(thon_bd, may, may_khac):
    """D.2, D.3 (lỗi có sẵn 03 A.5): tab khác vừa đổi thôn → 📎 của tab cũ bị từ chối, file KHÔNG vào đơn vị mới."""
    cfg = thon_bd
    may_khac.lay_nc()
    cfg.THON_PATH.parent.mkdir(parents=True, exist_ok=True)
    cfg.THON_PATH.write_text(json.dumps({'thon': ['Bích Động', 'Tự']}, ensure_ascii=False), encoding='utf-8')
    assert may.put('/api/thon/dang-chon', json={'tdp': 'Tự'}).status_code == 200
    r = _tai_len(may_khac, ('HS1 - GCN.pdf', b'%PDF'))
    assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi' and r.json()['loi'].startswith('Thôn / TDP vừa được đổi ở tab khác')
    assert not cfg.INPUT_HO_SO.exists() or not any(cfg.INPUT_HO_SO.rglob('*.pdf'))


def test_tai_len_khoa_khi_buoc4_cua_don_vi_dang_chay(thon_bd, may, dv, kich_ban):
    """D.4 (RV-7): Bước 4 có --don-vi trùng đơn vị (so chuan_tdp) đang chạy → 423 câu nguyên văn, không ghi; đơn vị khác vẫn tải được."""
    cfg = thon_bd
    ngu = kich_ban('4_ocr_processor.py', 'import time\ntime.sleep(20)\n')
    dv.viec.chay('chay_buoc', 'Bước 4 — OCR hồ sơ quét', ngu, ['--don-vi', 'bích  động'], dia_ban='t/p')
    try:
        tt = may.get('/api/viec/trang-thai').json()
        assert tt['buoc'] == {'luong': 'ocr', 'so': 4, 'don_vi': 'bích  động'}
        r = _tai_len(may, ('HS1 - GCN.pdf', b'%PDF'))
        assert r.status_code == 423 and r.json()['loi'] == ('Bước 4 đang chạy cho đơn vị Bích Động — chờ xong rồi mới tải thêm: script đã '
                                                             'liệt kê hồ sơ, file tải vào giữa chừng không được tính.')
        assert not cfg.INPUT_HO_SO.exists() or not any(cfg.INPUT_HO_SO.rglob('*.pdf'))
        assert may.get(f'{URL}/ket-qua').json()['loai'] == 'cua_luong'
    finally:
        dv.viec.runner.stop()
    cfg.luu_tdp('t/p', 'Tự')
    may.lay_nc()
    dv.viec.chay('chay_buoc', 'Bước 4 — OCR hồ sơ quét', ngu, ['--don-vi', 'Bích Động'], dia_ban='t/p')
    try:
        assert _tai_len(may, ('HS1 - GCN.pdf', b'%PDF')).status_code == 200
    finally:
        dv.viec.runner.stop()


def test_tai_len_khoa_theo_ten_423(thon_bd, may, dv):
    with dv.khoa.giu(f'tai_len_ho_so:{dv.root}:t/p:{thon_bd.chuan_tdp("Bích Động")}'):
        r = _tai_len(may, ('HS1 - GCN.pdf', b'%PDF'))
    assert r.status_code == 423 and r.json()['ma'] == 'dang_khoa'


# ------------------------------------------------------------------------------------------------ Bước 4
def test_ho_so_don_vi_o_so_va_cau(thon_bd, may):
    """D.52, D.13, RV-4: ô số + câu "lần này OCR …" + ước thời gian; Ép chạy lại chỉ khi có kết quả để làm lại."""
    cfg = thon_bd
    d = may.get(f'{URL}/ho-so-don-vi').json()
    assert d['co_ho_so'] is False and not d['co_the_ep']
    _tai_len(may, ('HS1 - GCN.pdf', b'%PDF'), ('HS2 - GCN.pdf', b'%PDF'), ('HS3 - GCN.pdf', b'%PDF'))
    d = may.get(f'{URL}/ho-so-don-vi', params={'workers': 2, 'ghi_de': True}).json()
    assert [(o['nhan'], o['gia_tri']) for o in d['o_so']] == [('Hồ sơ', 3), ('Đã OCR', 0), ('Chờ OCR', 3)] and not d['co_the_ep']
    assert d['cau'] == ('Đơn vị có 3 hồ sơ, 0 đã OCR — lần này OCR 3 hồ sơ chưa OCR · 3 PDF (~7 trang) → ước OCR khoảng 10 giây với '
                        '2 hồ sơ song song.')
    _da_ocr(cfg, 'ocr_bich_dong', 'HS1', {'HS1': 2})
    d = may.get(f'{URL}/ho-so-don-vi', params={'workers': 999}).json()
    import os
    assert d['workers'] == max(1, os.cpu_count() or 1) and [(o['nhan'], o['gia_tri']) for o in d['o_so']] == [
        ('Hồ sơ', 3), ('Đã OCR', 1), ('Chưa OCR xong', 1), ('Chờ OCR', 3)] and d['co_the_ep']
    assert d['cau'].startswith('Đơn vị có 3 hồ sơ, 1 đã OCR (1 chưa OCR xong) — lần này OCR 2 hồ sơ chưa OCR + 1 hồ sơ OCR lại')
    assert may.get(f'{URL}/ho-so-don-vi', params={'ghi_de': True}).json()['cau'].startswith('Đơn vị có 3 hồ sơ — Ép chạy lại')


def test_ocr_lai_ho_so_chon_va_pdf_moi(thon_bd, may, dv, monkeypatch):
    """14/11/2026: hồ sơ OCR lại được = đã OCR ở chính phiên ocr_<đơn vị> (không chưa xong); ô số Có PDF mới (hồ sơ đã OCR mà nguồn có PDF
    bản đã OCR không có); hồ sơ chọn OCR lại vào Chờ OCR + câu; ▶ Chạy → --ocr-lai (mã lạ 422, Ép chạy lại thì bỏ)."""
    cfg = thon_bd
    goi = _goi_start(dv, monkeypatch)
    _tai_len(may, ('HS1 - GCN.pdf', b'%PDF'), ('HS2 - GCN.pdf', b'%PDF'), ('HS3 - GCN.pdf', b'%PDF'))
    for ma in ('HS1', 'HS2'):
        _da_ocr(cfg, 'ocr_bich_dong', ma, {})
        (cfg.thu_muc_dot('ocr_bich_dong')['HO_SO'] / ma / f'{ma} - GCN.pdf').write_bytes(b'%PDF')
    _tai_len(may, ('HS2 - GT.pdf', b'%PDF gt'))                                     # GT bổ sung sau khi đã OCR
    d = may.get(f'{URL}/ho-so-don-vi').json()
    assert d['ma_ocr_lai'] == ['HS1', 'HS2'] and d['ma_pdf_moi'] == ['HS2'], d
    assert ('Có PDF mới', 1) in [(o['nhan'], o['gia_tri']) for o in d['o_so']] and d['o_so'][-1] == {'nhan': 'Chờ OCR', 'gia_tri': 1}
    d = may.get(f'{URL}/ho-so-don-vi', params={'ocr_lai': 'hs2,HS9'}).json()
    assert d['o_so'][-1] == {'nhan': 'Chờ OCR', 'gia_tri': 2} and 'lần này OCR 1 hồ sơ chưa OCR + 1 hồ sơ chọn OCR lại' in d['cau'], d['cau']
    assert may.post(f'{URL}/chay', json=_yc(4, ocr_lai=['hs2'])).status_code == 202
    a = goi[-1][2]
    assert a[a.index('--ocr-lai'):] == ['--ocr-lai', 'HS2'], a
    r = may.post(f'{URL}/kiem-lenh', json=_yc(4, ocr_lai=['HS3']))                 # HS3 chưa OCR: không OCR lại được
    assert r.status_code == 422 and r.json()['truong'] == 'ocr_lai'
    may.post(f'{URL}/chay', json=_yc(4, ocr_lai=['HS2'], ghi_de=True))
    assert '--ocr-lai' not in goi[-1][2] and '--ghi-de' in goi[-1][2]


def test_thanh_buoc_theo_phien_dang_xem(thon_bd, may):
    """14/11/2026: ngu-canh trả trạng thái bước của từng phiên (buoc_phien) — trang chọn theo chế độ Bước 4 / phiên Bước 5."""
    cfg = thon_bd
    _da_ocr(cfg, 'ddk_bich_dong', 'CHUACOGIAY_1', {})
    _da_ocr(cfg, 'phien_cu', 'HS1', {})
    (cfg.thu_muc_dot('phien_cu')['BAO_CAO']).mkdir(parents=True)
    (cfg.thu_muc_dot('phien_cu')['BAO_CAO'] / 'bc.xlsx').write_bytes(b'x')
    d = may.get(f'{URL}/ngu-canh').json()
    tt = {ma: [b['trang_thai'] for b in ds] for ma, ds in d['buoc_phien'].items()}
    assert tt['ocr_bich_dong'] == ['chua', 'chua'] and tt['ddk_bich_dong'] == ['xong', 'chua'] and tt['phien_cu'] == ['xong', 'xong'], tt
    assert [b['trang_thai'] for b in d['buoc']] == ['chua', 'chua']


def test_chay_buoc4_lenh_ke_va_bo_co(thon_bd, may, dv, monkeypatch):
    """D.1, D.12, D.13, D.32, D.33, D.34: --don-vi; workers kẹp 1…số nhân; Ép chạy lại bị bỏ khi chưa có gì để làm lại, có kết quả thì
    --ghi-de + cảnh báo "(không xóa)… (tốn hạn mức)"; Kể cả hồ sơ đã làm bị bỏ khi chưa khai danh sách; tesseract (đang tắt) → 422."""
    import os
    cfg = thon_bd
    goi = _goi_start(dv, monkeypatch)
    _tai_len(may, ('HS1 - GCN.pdf', b'%PDF'))
    r = may.post(f'{URL}/chay', json=_yc(4, workers=999, ghi_de=True, ke_ca_da_lam=True, sap_xep=False))
    assert r.status_code == 202 and not r.json()['ghi_de_da_dung']
    n = max(1, os.cpu_count() or 1)
    assert goi[-1][:3] == ('Bước 4 — OCR hồ sơ quét', '4_ocr_processor.py',
                           ['--don-vi', 'Bích Động', '--engine', 'llm', '--workers', str(n), '--khong-sap-xep'])
    assert dv.viec.viec_hien_tai()['ket_qua_duong_dan'].replace('\\', '/').endswith('dot/ocr_bich_dong/ra_soat.xlsx')
    _da_ocr(cfg, 'ocr_bich_dong', 'HS1')
    k = may.post(f'{URL}/kiem-lenh', json=_yc(4, workers=0, ghi_de=True)).json()
    assert k['canh_bao'][0].startswith('Ép chạy lại: kết quả OCR cũ của phiên "ocr_bich_dong" (nếu có) được dời vào dot/ocr_bich_dong/_cu_')
    assert '(không xóa)' in k['canh_bao'][0] and '(tốn hạn mức)' in k['canh_bao'][0] and k['kiem_ocr']
    r = may.post(f'{URL}/chay', json=_yc(4, workers=0, ghi_de=True))
    assert r.status_code == 202 and r.json()['ghi_de_da_dung'] and goi[-1][2] == ['--don-vi', 'Bích Động', '--engine', 'llm',
                                                                                 '--workers', '1', '--ghi-de']
    r = may.post(f'{URL}/chay', json=_yc(4, engine='tesseract'))
    assert r.status_code == 422 and r.json()['loi'].startswith('Tesseract đang tắt')
    assert may.post(f'{URL}/chay', json=_yc(4, engine='abc')).status_code == 422


def test_ke_ca_da_lam_khi_co_danh_sach(thon_bd, may, dv, monkeypatch):
    import da_lam
    goi = _goi_start(dv, monkeypatch)

    class DL:
        ten = 'Bieu1.xlsx'

        def co_ma(self, ma):
            return ma == 'HS1'

        def dong_cua_ma(self, ma):
            return [{'dong': 5}]
    monkeypatch.setattr(da_lam, 'hay_none', lambda *a, **k: (DL(), ''))
    _tai_len(may, ('HS1 - GCN.pdf', b'%PDF'), ('HS2 - GCN.pdf', b'%PDF'))
    d = may.get(f'{URL}/ho-so-don-vi').json()
    assert d['da_lam'] == {'co': True, 'ten': 'Bieu1.xlsx', 'canh_bao': ''}
    assert ('Đã làm (Biểu 1)', 1) in [(o['nhan'], o['gia_tri']) for o in d['o_so']] and d['o_so'][-1] == {'nhan': 'Chờ OCR', 'gia_tri': 1}
    assert d['cau'].startswith('Đơn vị có 2 hồ sơ, 0 đã OCR — lần này OCR 1 hồ sơ chưa OCR (bỏ 1 hồ sơ đã làm — Biểu 1) · 1 PDF'), d['cau']
    assert may.get(f'{URL}/ho-so-don-vi', params={'ke_ca_da_lam': True}).json()['o_so'][-1]['gia_tri'] == 2
    may.post(f'{URL}/chay', json=_yc(4, ke_ca_da_lam=True))
    assert '--ke-ca-da-lam' in goi[-1][2]


def test_khong_goi_duoc_model_khoa_chay(thon_bd, may, dv, monkeypatch):
    """D.27, D.28: OCR mới (engine llm) mà máy không gọi được model → 422 câu nguyên văn, không chạy; Chỉ tạo lại bảng không kiểm."""
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (False, 'không kết nối được 127.0.0.1:20128'))
    goi = _goi_start(dv, monkeypatch)
    _tai_len(may, ('HS1 - GCN.pdf', b'%PDF'))
    k = may.get(f'{URL}/ket-noi-ocr').json()
    assert not k['ok'] and k['cau'].startswith('Máy này không gọi được model OCR (không kết nối được 127.0.0.1:20128). OCR chỉ chạy ở máy có')
    r = may.post(f'{URL}/chay', json=_yc(4))
    assert r.status_code == 422 and r.json()['ma'] == 'khong_goi_duoc_ocr' and goi == []
    _da_ocr(thon_bd, 'ocr_bich_dong', 'HS1')
    assert may.post(f'{URL}/chay', json=_yc(4, che_do4='tao_lai', phien_tao_lai='ocr_bich_dong')).status_code == 202
    r = may.post(f'{URL}/chay', json=_yc(4, che_do4='tao_lai', phien_tao_lai='../x'))
    assert r.status_code == 422 and r.json()['truong'] == 'phien_tao_lai'


def test_don_dkdd(thon_bd, may, dv, monkeypatch):
    """D.21 (test_rs_ddk_giao_dien): thiếu mã xã → lỗi dựng lệnh chặn; file rời cảnh báo; ô số + câu; lệnh --loai ddk không --workers."""
    cfg = thon_bd
    goc = cfg.thu_muc_nguon_ddk('Bích Động')
    (goc / 'hs a').mkdir(parents=True)
    (goc / 'hs a' / 'don.pdf').write_bytes(b'%PDF')
    (goc / 'roi.pdf').write_bytes(b'%PDF')
    d = may.get(f'{URL}/don-dkdd').json()
    assert d['ma_xa'] == '' and d['so_roi'] == 1 and d['roi'] == ['roi.pdf'] and d['phien'] == 'ddk_bich_dong' and not d['co_the_ep']
    assert [(o['nhan'], o['gia_tri']) for o in d['o_so']] == [('Hồ sơ', 1), ('Đã OCR', 0), ('Chờ OCR', 1)]
    assert d['cau'] == 'Thôn có 1 hồ sơ đơn, 0 đã OCR — lần này OCR 1 hồ sơ.'
    k = may.post(f'{URL}/kiem-lenh', json=_yc(4, che_do4='ddk')).json()
    assert k['loi'].startswith('OCR đơn đăng ký cần mã xã của địa bàn')
    monkeypatch.setattr(cfg, 'doc_ma_xa', lambda *a, **k: '07519')
    goi = _goi_start(dv, monkeypatch)
    assert may.post(f'{URL}/chay', json=_yc(4, che_do4='ddk', ghi_de=True)).status_code == 202
    assert goi[-1][2] == ['--don-vi', 'Bích Động', '--loai', 'ddk', '--engine', 'llm']                   # ghi_de bỏ: chưa có kết quả


# ------------------------------------------------------------------------------------------------ Bước 5
def _bang_rs(path, trang_thai):
    """ra_soat.xlsx thật (review.write_review) với trạng thái từng dòng; dòng i thuộc hồ sơ HS<i // 2>."""
    import openpyxl
    from ocr import review
    rows = [{'_id': f'HS{i // 2}#{i}', '_ma_ho_so': f'HS{i // 2}'} for i in range(len(trang_thai))]
    review.write_review(path, rows, [], {})
    wb = openpyxl.load_workbook(path)
    for i, tt in enumerate(trang_thai, 2):
        wb[review.SHEET].cell(i, 3).value = tt
    wb.save(path)


def test_tien_do_ra_soat_buoc5(dia_ban_tam, may, monkeypatch):
    """Thẻ Tiến độ rà soát của Bước 5 (14/11/2026): số dòng Đã kiểm / Chưa kiểm / Loại bỏ (trạng thái ngoài danh mục = chưa kiểm) và hồ sơ
    còn dòng chưa kiểm; một phiên theo bảng chọn, nhiều phiên (cả xã) theo ra_soat.xlsx; phiên chưa xong → 422; phiên không có bảng → lỗi
    của phiên đó, không hỏng cả thẻ."""
    cfg = dia_ban_tam
    for ph in ('ocr_thon_a', 'ocr_thon_b', 'ocr_thon_c'):
        _da_ocr(cfg, ph, 'HS1', {})
    a, b = cfg.thu_muc_dot('ocr_thon_a')['DOT'], cfg.thu_muc_dot('ocr_thon_b')['DOT']
    _bang_rs(a / 'ra_soat.xlsx', ['Đã kiểm', 'Đã kiểm', 'Chưa kiểm', 'Loại bỏ', 'đã kiểm', None])
    _bang_rs(a / 'ra_soat_moi_20261114_090000.xlsx', ['Đã kiểm'])
    _bang_rs(b / 'ra_soat.xlsx', ['Đã kiểm', 'Đã kiểm'])
    may.lay_nc()
    d = may.get(f'{URL}/tien-do-ra-soat', params={'phien': 'ocr_thon_a', 'ra_soat': 'ra_soat.xlsx'}).json()
    assert d['phien'] == [{'phien': 'ocr_thon_a', 'bang': 'ra_soat.xlsx', 'tong': 6, 'da_kiem': 2, 'loai_bo': 1, 'chua_kiem': 3,
                           'ho_so': 3, 'ho_so_chua_kiem_het': 2, 'da_ban_giao': 0, 'cho_ban_giao': 1, 'sua_sau_ban_giao': 0, 'ma_sua': []}]
    assert d['loi_so'] == ''
    d = may.get(f'{URL}/tien-do-ra-soat', params={'phien': 'ocr_thon_a', 'ra_soat': 'ra_soat_moi_20261114_090000.xlsx'}).json()
    assert d['phien'][0]['tong'] == 1 and d['phien'][0]['chua_kiem'] == 0
    d = may.get(f'{URL}/tien-do-ra-soat', params={'phien': 'ocr_thon_a,ocr_thon_b,ocr_thon_c'}).json()['phien']
    assert [(p['phien'], p.get('bang'), p.get('chua_kiem')) for p in d] == [('ocr_thon_a', 'ra_soat.xlsx', 3), ('ocr_thon_b', 'ra_soat.xlsx', 0),
                                                                           ('ocr_thon_c', None, None)]
    assert d[2]['loi']
    r = may.get(f'{URL}/tien-do-ra-soat', params={'phien': 'ocr_khong_co'})
    assert r.status_code == 422 and r.json()['truong'] == 'phien'
    assert may.get(f'{URL}/tien-do-ra-soat', params={'phien': ''}).json() == {'phien': [], 'loi_so': ''}


def _bao_cao_gia(cfg, phien, ten, ho_so, ma_doi_chieu=()):
    """Báo cáo Bước 5 giả trong dot/<phiên>/bao_cao/: ho_so (dict) → <tên>_kiem.json có "ho_so" (báo cáo mới); None → báo cáo cũ, hồ sơ
    đọc ở DoiChieu (ma_doi_chieu)."""
    import openpyxl
    td = cfg.thu_muc_dot(phien)
    td['BAO_CAO'].mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'DoiChieu'
    for i, ma in enumerate(ma_doi_chieu, 6):
        ws.cell(i, 1).value, ws.cell(i, 2).value = i - 5, ma
    wb.save(td['BAO_CAO'] / ten)
    td['LOG'].mkdir(parents=True, exist_ok=True)
    kiem = {'batch_id': phien, 'thoi_gian': '2026-11-14T10:00:00', 'dong': 3}
    if ho_so is not None:
        kiem.update(ho_so=ho_so, pham_vi='chua-ban-giao')
    (td['LOG'] / f'{ten.rsplit(".", 1)[0]}_kiem.json').write_text(json.dumps(kiem), encoding='utf-8')
    return f'dot/{phien}/bao_cao/{ten}'


def test_ban_giao_danh_sach_danh_dau_bo(dia_ban_tam, may, monkeypatch):
    """Bàn giao báo cáo (14/11/2026): danh sách báo cáo của phiên kèm trạng thái bàn giao; đánh dấu (ngày, ghi chú) → sổ, thẻ Tiến độ đếm
    đã / chờ bàn giao và hồ sơ sửa sau bàn giao; báo cáo cũ lấy hồ sơ ở DoiChieu; bỏ đánh dấu; tên báo cáo lạ 422; sổ mở Excel 423."""
    import ban_giao
    cfg = dia_ban_tam
    _da_ocr(cfg, 'ocr_thon_a', 'HS0', {})
    a = cfg.thu_muc_dot('ocr_thon_a')['DOT']
    _bang_rs(a / 'ra_soat.xlsx', ['Đã kiểm', 'Đã kiểm', 'Đã kiểm', 'Chưa kiểm', 'Đã kiểm'])    # HS0, HS0, HS1, HS1, HS2
    from ocr import review
    dau = ban_giao.dau_ho_so(review.read_review(a / 'ra_soat.xlsx'))
    moi = _bao_cao_gia(cfg, 'ocr_thon_a', 'BaoCao_moi.xlsx', {'HS0': {'phien': 'ocr_thon_a', 'thon': 'A', 'dong': 2, 'dau': dau['HS0']},
                                                              'HS1': {'phien': 'ocr_thon_a', 'thon': 'A', 'dong': 1, 'dau': 'cu'}})
    cu = _bao_cao_gia(cfg, 'ocr_thon_a', 'BaoCao_cu.xlsx', None, ['HS2', 'HS2'])
    may.lay_nc()
    ds = may.get(f'{URL}/bao-cao', params={'phien': 'ocr_thon_a'}).json()
    assert ds['loi_so'] == '' and {(b['bao_cao'], b['so_ho_so'], b['ban_giao']) for b in ds['bao_cao']} == {(moi, 2, None), (cu, 1, None)}
    r = may.post(f'{URL}/ban-giao', json={'bao_cao': moi, 'ngay': '2026-11-14', 'ghi_chu': 'VPĐK'})
    assert r.status_code == 200 and r.json() == {'bao_cao': moi, 'so_ho_so': 2}
    (a / 'log' / 'BaoCao_cu_kiem.json').unlink()                                  # báo cáo cũ không có file kiểm: phiên theo thư mục
    assert may.post(f'{URL}/ban-giao', json={'bao_cao': cu}).json()['so_ho_so'] == 1
    assert {d['ma']: d['phien'] for d in ban_giao.doc(ban_giao.duong_dan(cfg.duong_dan(cfg.DATA_ROOT, cfg.DIA_BAN)))}['HS2'] == 'ocr_thon_a'
    ds = {b['bao_cao']: b for b in may.get(f'{URL}/bao-cao', params={'phien': 'ocr_thon_a'}).json()['bao_cao']}
    assert ds[moi]['ban_giao']['ngay'] == '2026-11-14' and ds[moi]['ban_giao']['ghi_chu'] == 'VPĐK' and ds[moi]['ban_giao']['so_ho_so'] == 2
    td = may.get(f'{URL}/tien-do-ra-soat', params={'phien': 'ocr_thon_a'}).json()['phien'][0]
    assert (td['da_ban_giao'], td['cho_ban_giao'], td['sua_sau_ban_giao'], td['ma_sua']) == (3, 0, 1, ['HS1']), td   # HS1: dấu khác
    assert may.post(f'{URL}/bo-ban-giao', json={'bao_cao': moi}).json()['so_ho_so'] == 2
    td = may.get(f'{URL}/tien-do-ra-soat', params={'phien': 'ocr_thon_a'}).json()['phien'][0]
    assert (td['da_ban_giao'], td['cho_ban_giao']) == (1, 2), td
    r = may.post(f'{URL}/ban-giao', json={'bao_cao': '../../x.xlsx'})
    assert r.status_code == 422 and r.json()['truong'] == 'bao_cao'
    monkeypatch.setattr(ban_giao, '_ghi', lambda *a: (_ for _ in ()).throw(PermissionError()))
    r = may.post(f'{URL}/ban-giao', json={'bao_cao': moi})
    assert r.status_code == 423 and 'đang mở trong Excel' in r.json()['loi']


def test_bao_cao_gom_thu_muc_ngay(dia_ban_tam, may):
    """18/11/2026 ("chia theo ngày đi cho dễ nhìn"): báo cáo gom cả xã nằm trong bao_cao_ocr/<dd-mm-yyyy>/ — danh sách có cả báo cáo đó lẫn
    báo cáo cũ nằm thẳng bao_cao_ocr/, tên trong sổ bàn giao vẫn bao_cao_ocr/<tên file>; log/ và thư mục _ho_so không bị đọc như báo cáo."""
    import openpyxl
    cfg = dia_ban_tam
    for p in ('ocr_thon_a', 'ocr_thon_b'):
        _da_ocr(cfg, p, f'HS_{p}', {})
    goc = cfg.BAO_CAO_OCR_DIR
    ngay = cfg.thu_muc_ngay(goc)
    for d in (ngay, goc / 'log', ngay / 'BaoCao_moi_ho_so'):
        d.mkdir(parents=True, exist_ok=True)
    for f in (ngay / 'BaoCao_moi.xlsx', goc / 'BaoCao_cu.xlsx', goc / 'log' / 'BaoCao_moi_recalc_check.xlsx', ngay / 'BaoCao_moi_ho_so' / 'x.xlsx'):
        openpyxl.Workbook().save(f)
    (goc / 'log' / 'BaoCao_moi_kiem.json').write_text(json.dumps({'thoi_gian': '2026-11-18T07:45:00', 'dong': 2, 'ho_so': {
        'HS1': {'phien': 'ocr_thon_a', 'thon': 'A', 'dong': 2, 'dau': 'x'}}}), encoding='utf-8')
    assert ngay.name == date.today().strftime('%d-%m-%Y')
    may.lay_nc()
    ds = may.get(f'{URL}/bao-cao', params={'phien': 'ocr_thon_a,ocr_thon_b'}).json()['bao_cao']
    assert sorted(b['bao_cao'] for b in ds) == ['bao_cao_ocr/BaoCao_cu.xlsx', 'bao_cao_ocr/BaoCao_moi.xlsx']
    assert may.post(f'{URL}/ban-giao', json={'bao_cao': 'bao_cao_ocr/BaoCao_moi.xlsx'}).json()['so_ho_so'] == 1


def test_buoc5_pham_vi_ban_giao(thon_bd, may, dv, monkeypatch):
    goi = _goi_start(dv, monkeypatch)
    _da_ocr(thon_bd, 'ocr_bich_dong', 'HS1', {})
    (thon_bd.thu_muc_dot('ocr_bich_dong')['DOT'] / 'ra_soat.xlsx').write_bytes(b'x')
    may.post(f'{URL}/chay', json=_yc(5, phien5='ocr_bich_dong', ra_soat='ra_soat.xlsx'))
    assert '--ke-ca-da-ban-giao' not in goi[-1][2] and '--chi-sua-sau-ban-giao' not in goi[-1][2]
    may.post(f'{URL}/chay', json=_yc(5, phien5='ocr_bich_dong', ra_soat='ra_soat.xlsx', pham_vi5='sua-sau-ban-giao'))
    assert '--chi-sua-sau-ban-giao' in goi[-1][2]
    r = may.post(f'{URL}/kiem-lenh', json=_yc(5, phien5='ocr_bich_dong', pham_vi5='la'))
    assert r.status_code == 422


def test_buoc5_thong_bao_ket_qua(thon_bd, may, dv, monkeypatch):
    """16/11/2026: ô Kèm Thông báo kết quả đăng ký đất đai → --thong-bao [--tb-so-dau N] [--tb-ngay yyyy-mm-dd]; bỏ tích thì không gửi
    số / ngày; ngày sai, số < 1 → 422."""
    goi = _goi_start(dv, monkeypatch)
    _da_ocr(thon_bd, 'ocr_bich_dong', 'HS1', {})
    (thon_bd.thu_muc_dot('ocr_bich_dong')['DOT'] / 'ra_soat.xlsx').write_bytes(b'x')
    may.post(f'{URL}/chay', json=_yc(5, phien5='ocr_bich_dong', ra_soat='ra_soat.xlsx', thong_bao5=True, tb_so5=12, tb_ngay5='2026-11-20'))
    assert goi[-1][2][-5:] == ['--thong-bao', '--tb-so-dau', '12', '--tb-ngay', '2026-11-20']
    may.post(f'{URL}/chay', json=_yc(5, phien5='ocr_bich_dong', ra_soat='ra_soat.xlsx', thong_bao5=False, tb_so5=12))
    assert not {'--thong-bao', '--tb-so-dau', '--tb-ngay'} & set(goi[-1][2])
    r = may.post(f'{URL}/kiem-lenh', json=_yc(5, phien5='ocr_bich_dong', thong_bao5=True, tb_ngay5='2026-02-31'))
    assert r.status_code == 422 and r.json()['truong'] == 'tb_ngay5'
    assert may.post(f'{URL}/kiem-lenh', json=_yc(5, phien5='ocr_bich_dong', thong_bao5=True, tb_so5=0)).status_code == 422


def test_buoc5_phien_bang_va_xuat_ho_so(thon_bd, may, dv, monkeypatch):
    """D.30, D.18 (test_xuat_ho_so): Bước 5 cần phiên Bước 4 đã xong; --ra-soat chỉ khi bảng khác ra_soat.xlsx; ba lựa chọn xuất hồ sơ."""
    cfg = thon_bd
    goi = _goi_start(dv, monkeypatch)
    assert may.post(f'{URL}/kiem-lenh', json=_yc(5)).json()['loi'] == 'Bước 5 cần chọn phiên Bước 4'
    _da_ocr(cfg, 'ocr_bich_dong', 'HS1', {})
    d = cfg.thu_muc_dot('ocr_bich_dong')['DOT']
    (d / 'ra_soat.xlsx').write_bytes(b'x')
    (d / 'ra_soat_moi_1.xlsx').write_bytes(b'x')
    nc = may.get(f'{URL}/ngu-canh').json()
    assert nc['phien5'] == ['ocr_bich_dong']
    assert nc['phien5_tt'] == [{'ma': 'ocr_bich_dong', 'don_vi': 'Bích Động', 'da_co': [4]}]            # nhãn mục ô chọn phiên Bước 5
    assert sorted(may.get(f'{URL}/bang-ra-soat', params={'phien': 'ocr_bich_dong'}).json()['bang']) == ['ra_soat.xlsx', 'ra_soat_moi_1.xlsx']
    assert may.get(f'{URL}/bang-ra-soat', params={'phien': 'khac'}).status_code == 422
    may.post(f'{URL}/chay', json=_yc(5, phien5='ocr_bich_dong', ra_soat='ra_soat.xlsx', xuat_ho_so='theo-ho-so', tach_chua_dat=True))
    assert goi[-1][1:3] == ('5_export_ocr_report.py', ['--dot', 'ocr_bich_dong', '--tach-chua-dat', '--xuat-ho-so', 'theo-ho-so'])
    may.post(f'{URL}/chay', json=_yc(5, phien5='ocr_bich_dong', ra_soat='ra_soat_moi_1.xlsx', xuat_ho_so='chung'))
    assert goi[-1][2] == ['--dot', 'ocr_bich_dong', '--ra-soat', str(d / 'ra_soat_moi_1.xlsx'), '--xuat-ho-so', 'chung']
    r = may.post(f'{URL}/chay', json=_yc(5, phien5='ocr_bich_dong', ra_soat='..\\..\\x.xlsx'))
    assert r.status_code == 422 and r.json()['truong'] == 'ra_soat'
    r = may.post(f'{URL}/chay', json=_yc(5, phien5='ocr_bich_dong', xuat_ho_so='tat_ca'))
    assert r.status_code == 422


# ------------------------------------------------------------------------------------------------ kết quả, log
def test_ket_qua_buoc4_cau_va_tiep_theo(thon_bd, may, dv):
    """D.46: Bước 4 xong — câu cau_ket_qua_ocr_don_vi; Chỉ tạo lại bảng thì không; bước kế Bước 5."""
    gia_viec_xong(dv, 'Bước 4 — OCR hồ sơ quét', ['4_ocr_processor.py', '--don-vi', 'Bích Động', '--engine', 'llm'], 0,
                  ['✅ HOÀN THÀNH OCR ĐƠN VỊ Bích Động: 2 hồ sơ mới', 'Bỏ qua 3 hồ sơ đã OCR; phiên ocr_bich_dong có 5 hồ sơ'], 'data/x')
    d = may.get(f'{URL}/ket-qua').json()
    assert d['xong'] and d['cau_ocr'].startswith('Đã OCR thêm 2 hồ sơ, bỏ qua 3 đã có — phiên ocr_bich_dong có 5 hồ sơ.')
    assert d['buoc_ke'] == 5 and not d['chi_tao_ra_soat']
    gia_viec_xong(dv, 'Bước 4 — OCR hồ sơ quét', ['4_ocr_processor.py', '--dot', 'p', '--chi-tao-ra-soat'], 0, ['✅ xong'])
    d = may.get(f'{URL}/ket-qua').json()
    assert d['chi_tao_ra_soat'] and 'cau_ocr' not in d
    gia_viec_xong(dv, 'Bước 5 — Báo cáo Excel', ['5_export_ocr_report.py', '--dot', 'p'], 0)
    assert may.get(f'{URL}/ket-qua').json()['buoc_ke'] is None


def test_log_gom_theo_ho_so_va_an_nhieu(thon_bd, dv, may, kich_ban):
    """LogView (03 D.49): dòng log mang `ma` / `nhom` để gom theo hồ sơ Bước 4, dòng nhiễu đánh dấu `an`."""
    ma = ('print("[2] Đọc và OCR 2 hồ sơ")\nprint("  · HS1: 2 trang cần đọc")\nprint("  · HS1 - GCN.pdf trang 1: GCN")\n'
          'print("  ✗ HS1: 1/2 trang chưa OCR — lỗi mạng")\nprint("  • [1/2] HS1: GCN 1 file")\n'
          'print("C:/x/site-packages/a.py: UserWarning: y")\nprint("⚠ 2 mã không có trong sổ")\nprint("  ↳ 1_2")\n')
    dv.viec.chay('chay_buoc', 'Bước 4 — OCR hồ sơ quét', kich_ban('4_ocr_processor.py', ma), [], dia_ban='t/p')
    dv.viec.runner.wait(10)
    dong = may.get('/api/viec/log').json()['dong']
    theo = {d['chu'].strip(): d for d in dong}
    assert theo['· HS1: 2 trang cần đọc']['nhom'] == 'start' and theo['· HS1: 2 trang cần đọc']['tong'] == 2
    assert theo['· HS1 - GCN.pdf trang 1: GCN']['ma'] == 'HS1' and theo['· HS1 - GCN.pdf trang 1: GCN']['nhom'] == 'page'
    e = theo['✗ HS1: 1/2 trang chưa OCR — lỗi mạng']
    assert e['nhom'] == 'err' and e['err_tail'] == '1/2 trang chưa OCR — lỗi mạng'
    assert theo['• [1/2] HS1: GCN 1 file']['nhom'] == 'done'
    assert theo['C:/x/site-packages/a.py: UserWarning: y'].get('an') and theo['↳ 1_2']['lop'] == 'sub'
    assert may.get('/api/viec/trang-thai').json()['buoc'] == {'luong': 'ocr', 'so': 4, 'don_vi': None}


def test_chay_buoc4_khi_dang_tai_ho_so_423(thon_bd, may, dv, monkeypatch):
    """Soát PR #145 điểm 1: 📎 đang tải vào đơn vị (giữ khóa tải lên) → ▶ Chạy Bước 4 OCR mới của đơn vị đó 423 dang_khoa, không chạy;
    đơn vị khác / Chỉ tạo lại bảng không bị chặn."""
    from api import chay_buoc as CB
    goi = _goi_start(dv, monkeypatch)
    _tai_len(may, ('HS1 - GCN.pdf', b'%PDF'))
    with dv.khoa.giu(CB.khoa_tai_len(dv, 't/p', 'bích động')):
        r = may.post(f'{URL}/chay', json=_yc(4))
        assert r.status_code == 423 and r.json()['ma'] == 'dang_khoa' and r.json()['loi'].startswith('Đang tải hồ sơ lên đơn vị Bích Động')
        assert goi == []
        _da_ocr(thon_bd, 'ocr_bich_dong', 'HS1')
        assert may.post(f'{URL}/chay', json=_yc(4, che_do4='tao_lai', phien_tao_lai='ocr_bich_dong')).status_code == 202
    assert may.post(f'{URL}/chay', json=_yc(4)).status_code == 202


def test_don_vi_gach_dau_bi_chan(dia_ban_tam, may, dv, monkeypatch):
    """Soát PR #145 điểm 4: tên đơn vị bắt đầu bằng '-' → trang dừng ở câu lỗi, không vào argv (argparse chết, log tiếng Anh)."""
    monkeypatch.setattr('core.paths.don_vi_ocr', lambda: '-abc')
    assert 'dấu "-"' in may.get(f'{URL}/ngu-canh').json()['don_vi']['loi']
    goi = _goi_start(dv, monkeypatch)
    assert may.post(f'{URL}/chay', json=_yc(4)).status_code == 422 and goi == []


def test_ban_khong_ocr_chi_con_buoc5(thon_bd, may, dv, monkeypatch):
    """Bản không chạy OCR (dong_goi --khong-ocr): thanh bước chỉ còn Bước 5; gọi thẳng Bước 4 → 422, không chạy gì; Bước 5 chạy như thường."""
    import config
    monkeypatch.setattr(config, 'KHONG_OCR', True)
    cfg = thon_bd
    goi = _goi_start(dv, monkeypatch)
    assert [(b['so'], b['nhan']) for b in may.get(f'{URL}/ngu-canh').json()['buoc']] == [(5, 'Bước 5 — Báo cáo Excel')]
    for tuyen in ('kiem-lenh', 'chay'):
        r = may.post(f'{URL}/{tuyen}', json=_yc(4))
        assert r.status_code == 422 and r.json()['truong'] == 'buoc', r.json()
    assert goi == []
    _da_ocr(cfg, 'ocr_bich_dong', 'HS1', {})
    (cfg.thu_muc_dot('ocr_bich_dong')['DOT'] / 'ra_soat.xlsx').write_bytes(b'x')
    assert may.post(f'{URL}/chay', json=_yc(5, phien5='ocr_bich_dong', ra_soat='ra_soat.xlsx')).status_code == 202
    assert goi[-1][1:3] == ('5_export_ocr_report.py', ['--dot', 'ocr_bich_dong'])
