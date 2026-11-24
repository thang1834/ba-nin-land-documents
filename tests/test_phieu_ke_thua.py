"""Phiếu kê thửa của trang Nhập đơn (core/phieu_ke_thua.py, 24/11/2026): dựng phiếu Word nhiều trang (STT nối tiếp, ô to), đọc Tờ / Thửa
bằng model OCR giả (tests/llm_gia.py — không gọi dịch vụ thật), lùi RapidOCR khi model lỗi / trả sai dạng (khung chữ giả). Ảnh giả."""

import io
import json

import pytest
from PIL import Image

from core import don_dang_ky as DD
from core import phieu_ke_thua as PK
from llm_gia import khong_llm, llm_gia  # noqa: F401 — fixture


def _png(rong=400, cao=300):
    b = io.BytesIO()
    Image.new('RGB', (rong, cao), 'white').save(b, format='PNG')
    return b.getvalue()


def _pdf(so_trang):
    b = io.BytesIO()
    anh = [Image.new('RGB', (300, 400), 'white') for _ in range(so_trang)]
    anh[0].save(b, format='PDF', save_all=True, append_images=anh[1:])
    return b.getvalue()


def _bang(doc):
    return [[o.text for o in h.cells] for t in doc.tables for h in t.rows]


# ------------------------------------------------------------------------------------------------------------ in phiếu
def test_phieu_mot_trang():
    doc = PK.tao_phieu('  nguyễn   văn thử ')
    hang = _bang(doc)
    assert len(doc.tables) == 1 and hang[0] == list(PK.COT)
    assert [h[0] for h in hang[1:]] == [str(i) for i in range(1, PK.SO_DONG_TRANG_DAU + 1)]
    assert all(h[1:] == [' '] * 4 for h in hang[1:])                       # ô để trống cho người dân viết tay
    chu = '\n'.join(p.text for p in doc.paragraphs)
    assert PK.TIEU_DE in chu and 'Họ và tên chủ sử dụng: NGUYỄN VĂN THỬ' in chu
    assert PK.ten_file('nguyễn  văn thử') == 'Phieu_ke_thua_nguyễn_văn_thử.docx' and PK.ten_file('') == 'Phieu_ke_thua.docx'
    assert PK.ten_file('a/b:c') == 'Phieu_ke_thua_abc.docx'


def test_phieu_nhieu_trang_stt_noi_tiep_va_html():
    doc = PK.tao_phieu('', 3)
    assert len(doc.tables) == 3 and PK.so_dong(3) == PK.SO_DONG_TRANG_DAU + 2 * PK.SO_DONG_TRANG_SAU
    stt = [h[0] for h in _bang(doc) if h[0] != 'STT']
    assert stt == [str(i) for i in range(1, PK.so_dong(3) + 1)]
    assert sum(h[0] == 'STT' for h in _bang(doc)) == 3                     # tiêu đề cột lặp lại mỗi trang
    chu = '\n'.join(p.text for p in doc.paragraphs)
    assert PK.CHO_TEN in chu and 'tiếp theo — trang 3/3' in chu
    h = DD.html_don(doc, 'Phiếu', phong='Times New Roman')
    assert h.count('class="to"') == 3 and "font-family: 'Times New Roman'" in h
    assert PK.tao_phieu('', 99).tables.__len__() == PK.SO_TRANG_TOI_DA


def test_ho_ten_duoc_thoat_trong_html():
    h = DD.html_don(PK.tao_phieu('<b>x</b>'), 'P')
    assert '<b>X</b>' not in h and '&lt;B&gt;X&lt;/B&gt;' in h


# ------------------------------------------------------------------------------------------------------------ trả lời của model
def test_doc_json_dung_dang():
    chu = '```json\n[{"stt": 1, "to": "12", "thua": " 34 ", "khong_chac": []}, {"stt": "2", "to": "5", "thua": "1?", "khong_chac": ["to"]},' \
          ' {"stt": 3, "to": "", "thua": ""}, {"stt": 4, "to": 7, "thua": "8a"}]\n```'
    assert PK.doc_json(chu, 2) == [
        {'trang': 2, 'stt': 1, 'to': '12', 'thua': '34', 'nghi': []},
        {'trang': 2, 'stt': 2, 'to': '5', 'thua': '1?', 'nghi': ['thua', 'to']},          # model báo không chắc + chữ không phải số
        {'trang': 2, 'stt': 4, 'to': '7', 'thua': '8a', 'nghi': []}]
    assert PK.doc_json('[]') == []


@pytest.mark.parametrize('chu', ['Không đọc được ảnh.', '[{"stt": 1, "to": "1"', '{"to": "1"}', '[1, 2]', '[{"to": ["1"], "thua": "2"}]'])
def test_doc_json_sai_dang(chu):
    assert PK.doc_json(chu) is None


# ------------------------------------------------------------------------------------------------------------ RapidOCR: khung chữ → dòng
def _khung_phieu():
    """Khung chữ như RapidOCR trả cho một trang phiếu: tiêu đề cột, STT in sẵn, vài ô viết tay."""
    k = [['PHIẾU KÊ THỬA ĐẤT', 0.3, 0.02, 0.7, 0.05, 0.99], ['STT', 0.09, 0.2, 0.13, 0.22, 0.99], ['Tờ', 0.21, 0.2, 0.24, 0.22, 0.98],
         ['Thửa', 0.36, 0.2, 0.41, 0.22, 0.99], ['Diện tích (m²)', 0.5, 0.2, 0.62, 0.22, 0.95], ['Xứ đồng', 0.75, 0.2, 0.83, 0.22, 0.97]]
    for i in range(1, 6):
        y = 0.25 + (i - 1) * 0.05
        k.append([str(i), 0.1, y, 0.12, y + 0.02, 0.99])
    k += [['12', 0.2, 0.25, 0.24, 0.27, 0.97], ['345', 0.35, 0.25, 0.4, 0.27, 0.96], ['250', 0.52, 0.25, 0.56, 0.27, 0.9],
          ['Đồng Cửa', 0.74, 0.25, 0.85, 0.27, 0.9],
          ['3', 0.21, 0.30, 0.23, 0.32, 0.6], ['1', 0.36, 0.30, 0.37, 0.32, 0.95], ['2', 0.375, 0.30, 0.39, 0.32, 0.93],
          ['7', 0.37, 0.40, 0.39, 0.42, 0.95]]
    return k


def test_dong_tu_khung():
    assert PK.dong_tu_khung(_khung_phieu(), 3) == [
        {'trang': 3, 'stt': 1, 'to': '12', 'thua': '345', 'nghi': []},
        {'trang': 3, 'stt': 2, 'to': '3', 'thua': '12', 'nghi': ['to']},                # điểm 0,6 < DIEM_CHAC; hai khung một ô ghép theo x
        {'trang': 3, 'stt': 4, 'to': '', 'thua': '7', 'nghi': ['to']}]                  # ô Tờ trống: tô màu để người nhập xem
    assert PK.dong_tu_khung([k for k in _khung_phieu() if k[0] not in ('Tờ', 'Thửa')]) == []   # không thấy tiêu đề cột → không đoán


def test_dong_tu_khung_tieu_de_mat_dau():
    """RapidOCR hay rơi chữ có dấu ở tiêu đề ("Thửa" → "Thra", "Tờ" → "Tò" — đo trên phiếu in thật 24/11/2026); thiếu hẳn một tiêu đề
    thì suy tâm cột theo STT + bề rộng cột đã in. Chữ "tha" ngoài hàng tiêu đề (tiêu đề phiếu) không tính."""
    doi = {'Tờ': 'Tò', 'Thửa': 'Thra'}
    k = [[doi.get(x[0], x[0]), *x[1:]] for x in _khung_phieu()] + [['tha', 0.6, 0.02, 0.62, 0.05, 0.9]]
    mong = [(1, '12', '345'), (2, '3', '12'), (4, '', '7')]
    assert [(d['stt'], d['to'], d['thua']) for d in PK.dong_tu_khung(k)] == mong
    # thiếu "Thửa": tâm cột suy từ STT (x 0,11) và Tờ (x 0,225) theo bề rộng cột 14 / 30 / 30 mm → 0,382 (đúng vị trí trên _khung_phieu)
    assert [(d['stt'], d['to'], d['thua']) for d in PK.dong_tu_khung([x for x in k if x[0] != 'Thra'])] == mong


# ------------------------------------------------------------------------------------------------------------ đọc cả phiếu
def test_doc_phieu_bang_model(llm_gia, monkeypatch):
    from ocr import toa_do
    monkeypatch.setattr(toa_do, 'khung_dong', lambda *a, **k: pytest.fail('đọc được bằng model thì không chạy RapidOCR'))
    llm_gia.tra(json.dumps([{'stt': 1, 'to': '12', 'thua': '345', 'khong_chac': []}, {'stt': 2, 'to': '4', 'thua': '56', 'khong_chac': ['thua']}]))
    kq = PK.doc_phieu([_png(), _pdf(2)])
    assert kq['nguon'] == 'llm' and kq['so_trang'] == 3 and kq['canh_bao'] == []
    assert [(d['trang'], d['stt'], d['to'], d['thua'], d['nghi']) for d in kq['dong']] == [
        (t, s, to, th, ng) for t in (1, 2, 3) for s, to, th, ng in ((1, '12', '345', []), (2, '4', '56', ['thua']))]
    assert len(llm_gia.lan) == 3
    noi = llm_gia.lan[0]['messages'][0]['content']
    assert noi[0]['text'] == PK.PROMPT and noi[1]['image_url']['url'].startswith('data:image/jpeg;base64,')


@pytest.mark.parametrize('hong', ['loi', 'sai_dang'])
def test_model_loi_hay_sai_dang_thi_doc_bang_rapidocr(llm_gia, monkeypatch, hong):
    from ocr import toa_do
    if hong == 'loi':
        llm_gia.tra_loi(401)
    else:
        llm_gia.tra('Tôi không đọc được bảng này.')
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: True)
    monkeypatch.setattr(toa_do, 'khung_dong', lambda anh, *a, **k: _khung_phieu())
    kq = PK.doc_phieu([_png()])
    assert kq['nguon'] == 'rapidocr' and len(llm_gia.lan) == 1
    assert [(d['stt'], d['to'], d['thua']) for d in kq['dong']] == [(1, '12', '345'), (2, '3', '12'), (4, '', '7')]
    assert len(kq['canh_bao']) == 1 and 'RapidOCR' in kq['canh_bao'][0] and '401' not in kq['canh_bao'][0]


def test_khong_model_khong_rapidocr(monkeypatch):
    from ocr import toa_do
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: False)
    with pytest.raises(PK.LoiPhieu, match='chưa cài RapidOCR') as e:
        PK.doc_phieu([_png()])
    assert e.value.trang_thai == 422


def test_khong_thay_dong_nao(monkeypatch):
    from ocr import toa_do
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: True)
    monkeypatch.setattr(toa_do, 'khung_dong', lambda anh, *a, **k: [])
    kq = PK.doc_phieu([_png()])
    assert kq['dong'] == [] and kq['canh_bao'][-1].startswith('Không thấy dòng nào')


def test_tep_sai():
    with pytest.raises(PK.LoiPhieu) as e:
        PK.doc_phieu([b'khong phai anh'])
    assert (e.value.trang_thai, e.value.ma) == (415, 'anh_khong_hop_le')
    with pytest.raises(PK.LoiPhieu) as e:
        PK.doc_phieu([b'%PDF-1.4 hong'])
    assert e.value.trang_thai == 415
    with pytest.raises(PK.LoiPhieu) as e:
        PK.doc_phieu([_pdf(PK.SO_ANH_TOI_DA), _png()])
    assert e.value.ma == 'qua_nhieu_trang'
    with pytest.raises(PK.LoiPhieu) as e:
        PK.doc_phieu([])
    assert e.value.ma == 'du_lieu_sai'
    with pytest.raises(PK.LoiPhieu) as e:
        PK.doc_phieu([b'x' * (PK.TEP_TOI_DA + 1)])
    assert e.value.trang_thai == 413


# ------------------------------------------------------------------------------------------------------------ kiểm chéo #713
def test_anh_to_thu_nho_va_pdf_kho_lon():
    """PDF app quét đặt trang bằng cỡ điểm ảnh (2000 × 2600 pt) trước dựng 4000 × 5200 px mỗi trang; ảnh JPEG to giải mã thu nhỏ."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument.new()
    pdf.new_page(2000, 2600)
    b = io.BytesIO()
    pdf.save(b)
    pdf.close()
    assert max(PK.anh_trang(b.getvalue())[0].size) <= PK.CANH_TOI_DA
    assert PK.anh_trang(_pdf(1))[0].size == (600, 800)                       # trang nhỏ giữ tỉ lệ dựng 2 ×
    j = io.BytesIO()
    Image.new('RGB', (6000, 4500), 'white').save(j, format='JPEG')
    img = PK.anh_trang(j.getvalue())[0]
    assert max(img.size) <= PK.CANH_TOI_DA and img.mode == 'RGB'


def test_anh_qua_nhieu_diem_va_dang_la(monkeypatch):
    monkeypatch.setattr(PK, 'DIEM_ANH_TOI_DA', 100 * 100)
    with pytest.raises(PK.LoiPhieu) as e:
        PK.anh_trang(_png(200, 200))
    assert (e.value.trang_thai, e.value.ma) == (413, 'anh_qua_lon')
    for dang in ('GIF', 'BMP', 'TIFF'):                                        # chỉ JPG / PNG / WebP, không để Pillow thử mọi dạng
        b = io.BytesIO()
        Image.new('RGB', (50, 50), 'white').save(b, format=dang)
        with pytest.raises(PK.LoiPhieu) as e:
            PK.anh_trang(b.getvalue())
        assert e.value.trang_thai == 415


@pytest.mark.parametrize('to, thua, mong', [
    ('-5', '7', ('5', '7', ['to'])),                  # số âm: dấu trừ bị bỏ thì vẫn tô
    ('12;13', '4', ('12;13', '4', ['to'])),
    ('12.', 4, ('12', '4', [])),                      # dấu chấm cuối, số nguyên: không tô
    ('3', 12.0, ('3', '12', [])),                     # model trả số thực tròn: không bỏ cả trang
    ('3', 1e20, ('3', '100000000000000000000', ['thua'])),
    ('ba', '|8', ('ba', '8', ['thua', 'to'])),
])
def test_doc_json_so_la(to, thua, mong):
    d = PK.doc_json(json.dumps([{'stt': 1, 'to': to, 'thua': thua}]))
    assert d is not None and (d[0]['to'], d[0]['thua'], d[0]['nghi']) == mong


def test_model_khong_tra_loi_thi_bo_qua_cac_trang_sau(llm_gia, monkeypatch):
    """Model hết giờ / lỗi ở trang đầu: các trang sau không gọi lại (10 trang × 150 giây chờ quá hạn cửa Rust 600 giây)."""
    from ocr import toa_do
    llm_gia.tra_loi(503, 'het')
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: True)
    monkeypatch.setattr(toa_do, 'khung_dong', lambda anh, *a, **k: _khung_phieu())
    kq = PK.doc_phieu([_pdf(3)])
    assert kq['nguon'] == 'rapidocr' and len(llm_gia.lan) == 1 and len(kq['dong']) == 9


def test_model_sai_dang_mot_trang_van_hoi_trang_sau(llm_gia, monkeypatch):
    from ocr import toa_do
    llm_gia.tra('không phải JSON')
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: True)
    monkeypatch.setattr(toa_do, 'khung_dong', lambda anh, *a, **k: _khung_phieu())
    assert len(PK.doc_phieu([_pdf(2)])['dong']) == 6 and len(llm_gia.lan) == 2


def test_doc_tep_dem_ca_lan():
    class Tep(io.BytesIO):
        lan = 0

        def read(self, n=-1):
            Tep.lan += 1
            return super().read(n)
    ds = [Tep(b'x' * (PK.TEP_TOI_DA // 2 + 10)) for _ in range(5)]
    doc = PK.doc_tep(ds)
    assert sum(map(len, doc)) == PK.TEP_TOI_DA + 1 and Tep.lan == 2          # thôi đọc khi đã quá cả lần
    with pytest.raises(PK.LoiPhieu) as e:
        PK.doc_phieu(doc)
    assert e.value.trang_thai == 413
