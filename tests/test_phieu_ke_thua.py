"""Phiếu kê thửa của trang Nhập đơn (core/phieu_ke_thua.py, 24/11/2026): dựng phiếu Word nhiều trang (STT nối tiếp, ô to), đọc Tờ / Thửa
bằng RapidOCR trước (khung chữ giả, và RapidOCR thật trên ảnh phiếu dựng bằng PIL), dòng không chắc mới hỏi model OCR giả
(tests/llm_gia.py — không gọi dịch vụ thật) bằng ảnh cắt dòng, nhiều dòng / không thấy bảng thì cả trang (27/11/2026). Ảnh giả."""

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
    doc = PK.create_sheet('  nguyễn   văn thử ', 1)
    hang = _bang(doc)
    assert len(doc.tables) == 1 and hang[0] == list(PK.COLUMNS)
    assert [h[0] for h in hang[1:]] == [str(i) for i in range(1, PK.FIRST_PAGE_ROWS + 1)]
    assert all(h[1:] == [' '] * 4 for h in hang[1:])                       # ô để trống cho người dân viết tay
    chu = '\n'.join(p.text for p in doc.paragraphs)
    assert PK.TITLE in chu and 'Họ và tên: NGUYỄN VĂN THỬ' in chu and 'Người sử dụng đất tự ghi' not in chu
    assert PK.file_name('nguyễn  văn thử') == 'Phieu_ke_thua_nguyễn_văn_thử.docx' and PK.file_name('') == 'Phieu_ke_thua.docx'
    assert PK.file_name('a/b:c') == 'Phieu_ke_thua_abc.docx'


def test_phieu_mac_dinh_hai_mat_va_dong_ho_ten_vua_mot_dong():
    """28/11/2026: mặc định một tờ hai mặt (2 trang); dòng họ tên là "Họ và tên:" + dấu chấm ngắn hơn bề ngang trang (không tràn dòng)."""
    doc = PK.create_sheet()
    assert PK.DEFAULT_PAGES == 2 and len(doc.tables) == 2
    assert [h[0] for h in _bang(doc) if h[0] != 'STT'] == [str(i) for i in range(1, PK.row_count(2) + 1)]
    dong = next(p.text for p in doc.paragraphs if p.text.startswith('Họ và tên:'))
    assert dong == 'Họ và tên: ' + PK.NAME_BLANK and len(PK.NAME_BLANK) <= 24


def test_phieu_nhieu_trang_stt_noi_tiep_va_html():
    doc = PK.create_sheet('', 3)
    assert len(doc.tables) == 3 and PK.row_count(3) == PK.FIRST_PAGE_ROWS + 2 * PK.LATER_PAGE_ROWS
    stt = [h[0] for h in _bang(doc) if h[0] != 'STT']
    assert stt == [str(i) for i in range(1, PK.row_count(3) + 1)]
    assert sum(h[0] == 'STT' for h in _bang(doc)) == 3                     # tiêu đề cột lặp lại mỗi trang
    chu = '\n'.join(p.text for p in doc.paragraphs)
    assert PK.NAME_BLANK in chu and 'tiếp theo — trang 3/3' in chu
    h = DD.form_html(doc, 'Phiếu', font='Times New Roman')
    assert h.count('class="to"') == 3 and "font-family: 'Times New Roman'" in h
    assert PK.create_sheet('', 99).tables.__len__() == PK.MAX_PAGES


def test_ho_ten_duoc_thoat_trong_html():
    h = DD.form_html(PK.create_sheet('<b>x</b>'), 'P')
    assert '<b>X</b>' not in h and '&lt;B&gt;X&lt;/B&gt;' in h


# ------------------------------------------------------------------------------------------------------------ trả lời của model
def test_doc_json_dung_dang():
    chu = '```json\n[{"stt": 1, "to": "12", "thua": " 34 ", "khong_chac": []}, {"stt": "2", "to": "5", "thua": "1?", "khong_chac": ["to"]},' \
          ' {"stt": 3, "to": "", "thua": ""}, {"stt": 4, "to": 7, "thua": "8a"}]\n```'
    assert PK.parse_llm_rows(chu, 2) == [
        {'trang': 2, 'stt': 1, 'to': '12', 'thua': '34', 'nghi': []},
        {'trang': 2, 'stt': 2, 'to': '5', 'thua': '1?', 'nghi': ['thua', 'to']},          # model báo không chắc + chữ không phải số
        {'trang': 2, 'stt': 4, 'to': '7', 'thua': '8a', 'nghi': []}]
    assert PK.parse_llm_rows('[]') == []


@pytest.mark.parametrize('chu', ['Không đọc được ảnh.', '[{"stt": 1, "to": "1"', '{"to": "1"}', '[1, 2]', '[{"to": ["1"], "thua": "2"}]'])
def test_doc_json_sai_dang(chu):
    assert PK.parse_llm_rows(chu) is None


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
    assert PK.rows_from_boxes(_khung_phieu(), 3) == [
        {'trang': 3, 'stt': 1, 'to': '12', 'thua': '345', 'nghi': []},
        {'trang': 3, 'stt': 2, 'to': '3', 'thua': '12', 'nghi': ['to']},                # điểm 0,6 < DIEM_CHAC; hai khung một ô ghép theo x
        {'trang': 3, 'stt': 4, 'to': '', 'thua': '7', 'nghi': ['to']}]                  # ô Tờ trống: tô màu để người nhập xem
    assert PK.rows_from_boxes([k for k in _khung_phieu() if k[0] not in ('Tờ', 'Thửa')]) == []   # không thấy tiêu đề cột → không đoán


def test_dong_tu_khung_tieu_de_mat_dau():
    """RapidOCR hay rơi chữ có dấu ở tiêu đề ("Thửa" → "Thra", "Tờ" → "Tò" — đo trên phiếu in thật 24/11/2026); thiếu hẳn một tiêu đề
    thì suy tâm cột theo STT + bề rộng cột đã in. Chữ "tha" ngoài hàng tiêu đề (tiêu đề phiếu) không tính."""
    doi = {'Tờ': 'Tò', 'Thửa': 'Thra'}
    k = [[doi.get(x[0], x[0]), *x[1:]] for x in _khung_phieu()] + [['tha', 0.6, 0.02, 0.62, 0.05, 0.9]]
    mong = [(1, '12', '345'), (2, '3', '12'), (4, '', '7')]
    assert [(d['stt'], d['to'], d['thua']) for d in PK.rows_from_boxes(k)] == mong
    # thiếu "Thửa": tâm cột suy từ STT (x 0,11) và Tờ (x 0,225) theo bề rộng cột 14 / 30 / 30 mm → 0,382 (đúng vị trí trên _khung_phieu)
    assert [(d['stt'], d['to'], d['thua']) for d in PK.rows_from_boxes([x for x in k if x[0] != 'Thra'])] == mong


# ------------------------------------------------------------------------------------------------------------ đọc cả phiếu
# 27/11/2026 (người dùng chốt): RapidOCR đọc trước; chỉ dòng không chắc mới gửi model (ảnh cắt dòng), nhiều dòng / không thấy bảng thì
# gửi cả trang một lần; không có model thì giữ kết quả RapidOCR, ô không chắc vẫn đánh dấu.
def _khung_chac():
    """_khung_phieu bỏ các ô không chắc (dòng 2, dòng 4) rồi ghi lại dòng 2 bằng ô chắc: mọi ô RapidOCR đọc chắc."""
    return [k for k in _khung_phieu() if not (k[2] in (0.30, 0.40) and 0.2 < k[1] < 0.42)] + [['8', 0.21, 0.30, 0.23, 0.32, 0.95],
                                                                                           ['56', 0.35, 0.30, 0.4, 0.32, 0.97]]


def _rapid(monkeypatch, khung):
    from ocr import toa_do
    monkeypatch.setattr(toa_do, 'has_rapidocr', lambda: True)
    monkeypatch.setattr(toa_do, 'row_frames', lambda anh, *a, **k: khung() if callable(khung) else list(khung))


def _co_anh(lan):
    """Cỡ ảnh đã gửi model trong một lần gọi."""
    import base64
    url = lan['messages'][0]['content'][1]['image_url']['url']
    return Image.open(io.BytesIO(base64.b64decode(url.split(',', 1)[1]))).size


def test_rapidocr_chac_thi_khong_goi_model(llm_gia, monkeypatch):
    _rapid(monkeypatch, _khung_chac)
    kq = PK.read_sheet([_png(), _pdf(1)])
    assert kq['nguon'] == 'rapidocr' and kq['canh_bao'] == [] and llm_gia.lan == [] and kq['so_trang'] == 2
    assert [(d['trang'], d['stt'], d['to'], d['thua'], d['nghi']) for d in kq['dong']] == [
        (t, s, to, th, []) for t in (1, 2) for s, to, th in ((1, '12', '345'), (2, '8', '56'))]


def test_dong_khong_chac_gui_anh_cat_dong(llm_gia, monkeypatch):
    _rapid(monkeypatch, _khung_phieu)
    llm_gia.tra('```json\n{"to": "8", "thua": "12", "khong_chac": []}\n```')
    kq = PK.read_sheet([_png(1000, 1400)])
    assert kq['nguon'] == 'ca_hai' and kq['canh_bao'] == []
    assert [(d['stt'], d['to'], d['thua'], d['nghi']) for d in kq['dong']] == [(1, '12', '345', []), (2, '8', '12', []), (4, '8', '12', [])]
    assert len(llm_gia.lan) == 2                                                        # dòng 2 (điểm thấp), dòng 4 (ô Tờ trống)
    assert all(x['messages'][0]['content'][0]['text'] == PK.ROW_PROMPT for x in llm_gia.lan)
    rong, cao = _co_anh(llm_gia.lan[0])
    assert rong < 1000 * 0.4 * 2 and cao < 1400 * 0.1 * 2                               # chỉ hai ô Tờ + Thửa của dòng, không cả trang


def test_model_tra_sai_dang_giu_rapidocr(llm_gia, monkeypatch):
    _rapid(monkeypatch, _khung_phieu)
    llm_gia.tra('Tôi không đọc được.')
    kq = PK.read_sheet([_png()])
    assert kq['nguon'] == 'rapidocr' and len(llm_gia.lan) == 2
    assert [(d['stt'], d['to'], d['thua'], d['nghi']) for d in kq['dong']] == [(1, '12', '345', []), (2, '3', '12', ['to']),
                                                                               (4, '', '7', ['to'])]
    assert len(kq['canh_bao']) == 1 and 'RapidOCR' in kq['canh_bao'][0]


def test_nhieu_dong_khong_chac_gui_ca_trang_mot_lan(llm_gia, monkeypatch):
    _rapid(monkeypatch, _khung_phieu)
    monkeypatch.setattr(PK, 'MAX_CROPPED_ROWS', 1)
    llm_gia.tra(json.dumps([{'stt': 1, 'to': '99', 'thua': '99'}, {'stt': 2, 'to': '8', 'thua': '12', 'khong_chac': ['thua']},
                            {'stt': 3, 'to': '5', 'thua': '6'}]))
    kq = PK.read_sheet([_png()])
    assert len(llm_gia.lan) == 1 and llm_gia.lan[0]['messages'][0]['content'][0]['text'] == PK.PROMPT
    # dòng 1 RapidOCR chắc: giữ; dòng 2 lấy của model; dòng 3 chỉ model thấy; dòng 4 model không đọc: giữ RapidOCR, vẫn tô
    assert [(d['stt'], d['to'], d['thua'], d['nghi']) for d in kq['dong']] == [
        (1, '12', '345', []), (2, '8', '12', ['thua']), (3, '5', '6', []), (4, '', '7', ['to'])]
    assert kq['nguon'] == 'ca_hai'


def test_khong_co_model_giu_rapidocr(monkeypatch):
    _rapid(monkeypatch, _khung_phieu)
    kq = PK.read_sheet([_png()])
    assert kq['nguon'] == 'rapidocr' and [d['nghi'] for d in kq['dong']] == [[], ['to'], ['to']]
    assert len(kq['canh_bao']) == 1 and 'chưa nhờ được model OCR' in kq['canh_bao'][0]


def test_model_loi_thi_thoi_goi_ca_luot(llm_gia, monkeypatch):
    """Model hết giờ / lỗi ở lần đầu: các dòng, trang sau không gọi lại (10 trang × 150 giây chờ quá hạn cửa Rust 600 giây)."""
    _rapid(monkeypatch, _khung_phieu)
    llm_gia.tra_loi(503, 'het')
    kq = PK.read_sheet([_pdf(3)])
    assert kq['nguon'] == 'rapidocr' and len(llm_gia.lan) == 1 and len(kq['dong']) == 9
    assert '503' not in kq['canh_bao'][0]


def test_tran_so_lan_goi_model(llm_gia, monkeypatch):
    _rapid(monkeypatch, _khung_phieu)
    monkeypatch.setattr(PK, 'MAX_LLM_CALLS', 3)
    llm_gia.tra('{"to": "8", "thua": "12"}')
    kq = PK.read_sheet([_pdf(3)])
    assert len(llm_gia.lan) == 3 and sum(1 for d in kq['dong'] if d['nghi']) == 3 and kq['canh_bao']


def test_rapidocr_khong_thay_bang_thi_gui_ca_trang(llm_gia, monkeypatch):
    _rapid(monkeypatch, [])
    llm_gia.tra(json.dumps([{'stt': 1, 'to': '12', 'thua': '345', 'khong_chac': []}]))
    kq = PK.read_sheet([_png()])
    assert kq['nguon'] == 'llm' and len(llm_gia.lan) == 1 and [(d['stt'], d['to'], d['thua']) for d in kq['dong']] == [(1, '12', '345')]


def test_khong_rapidocr_doc_bang_model(llm_gia, monkeypatch):
    from ocr import toa_do
    monkeypatch.setattr(toa_do, 'has_rapidocr', lambda: False)
    monkeypatch.setattr(toa_do, 'row_frames', lambda *a, **k: pytest.fail('máy không có RapidOCR'))
    llm_gia.tra(json.dumps([{'stt': 1, 'to': '12', 'thua': '345'}, {'stt': 2, 'to': '4', 'thua': '56', 'khong_chac': ['thua']}]))
    kq = PK.read_sheet([_png(), _pdf(2)])
    assert kq['nguon'] == 'llm' and kq['so_trang'] == 3 and kq['canh_bao'] == [] and len(llm_gia.lan) == 3
    assert [(d['trang'], d['stt'], d['nghi']) for d in kq['dong']] == [(t, s, ng) for t in (1, 2, 3) for s, ng in ((1, []), (2, ['thua']))]


@pytest.mark.parametrize('chu, mong', [
    ('{"to": "12", "thua": "3a", "khong_chac": ["thua"]}', ('12', '3a', ['thua'])),
    ('{"to": 7, "thua": 8.0}', ('7', '8', [])),
    ('{"to": "", "thua": ""}', None), ('[{"to": "1"}]', ('1', '', ['thua'])), ('không đọc được', None), ('{"to": ["1"], "thua": "2"}', None),
])
def test_doc_json_dong(chu, mong):
    d = PK.parse_llm_row(chu, 2, 5)
    assert (None if d is None else (d['to'], d['thua'], d['nghi'])) == mong
    assert d is None or (d['trang'], d['stt']) == (2, 5)


def test_chu_lech_giua_hai_dong_thi_khong_chac():
    """Chữ viết tràn giữa hai dòng (lệch tâm dòng 0,6–1 chiều cao dòng): vào dòng gần nhất, ô đó không chắc; xa hơn thì bỏ."""
    k = _khung_chac() + [['9', 0.37, 0.483, 0.39, 0.503, 0.99], ['5', 0.21, 0.55, 0.23, 0.57, 0.99]]     # tâm 0,493 (dòng 5 ở 0,46)
    dong, hinh = PK.read_boxes(k)
    assert [(d['stt'], d['thua'], d['nghi']) for d in dong] == [(1, '345', []), (2, '56', []), (5, '9', ['thua', 'to'])]
    assert hinh['cao'] == pytest.approx(0.05) and hinh['y'][5] == pytest.approx(0.46) and hinh['trai'] < 0.21 < 0.39 < hinh['phai']


def _anh_phieu_in(cac):
    """Ảnh phiếu dựng bằng PIL như phiếu in (tiêu đề cột, STT in sẵn) với Tờ / Thửa đánh máy — RapidOCR thật đọc chắc."""
    from PIL import ImageDraw, ImageFont
    font = None
    for ten in ('arial.ttf', 'DejaVuSans.ttf'):
        try:
            font = ImageFont.truetype(ten, 34)
            break
        except OSError:
            pass
    if font is None:
        pytest.skip('máy không có phông Arial / DejaVu')
    img = Image.new('RGB', (1240, 1754), 'white')            # A4 ~150 dpi, cột theo bề rộng đã in (RONG_MM), chữ giữa ô như phiếu thật
    v = ImageDraw.Draw(img)
    mm = 1240 / 210
    x = [round(15 * mm)]
    for r in PK.COLUMN_WIDTHS_MM:
        x.append(x[-1] + round(r * mm))
    tren, cao = 300, round(PK.ROW_HEIGHT_MM * mm)

    def giua(o, y, chu):
        h = v.textbbox((0, 0), chu, font=font)
        v.text(((x[o] + x[o + 1] - h[2]) / 2, y + (cao - h[3]) / 2), chu, fill='black', font=font)
    for i in range(len(cac) + 2):
        v.line([(x[0], tren + i * cao), (x[-1], tren + i * cao)], fill='black', width=2)
    for c in x:
        v.line([(c, tren), (c, tren + (len(cac) + 1) * cao)], fill='black', width=2)
    for o, chu in enumerate(PK.COLUMNS):
        giua(o, tren, chu)
    for i, (to, thua) in enumerate(cac, 1):
        for o, chu in enumerate((str(i), to, thua)):
            giua(o, tren + i * cao, chu)
    b = io.BytesIO()
    img.save(b, format='PNG')
    return b.getvalue()


def test_rapidocr_that_doc_phieu_danh_may(llm_gia, monkeypatch):
    """RapidOCR thật trên ảnh phiếu giả chữ in: đọc đủ Tờ / Thửa, không gửi gì cho model. conftest tắt RapidOCR thật cho mọi test — ở
    đây lấy lại bản gốc từ một bản nạp riêng của ocr/toa_do."""
    import importlib.util

    from ocr import toa_do
    spec = importlib.util.find_spec('ocr.toa_do')
    goc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(goc)
    if not goc.has_rapidocr():
        pytest.skip('máy chưa cài RapidOCR')
    monkeypatch.setattr(toa_do, 'has_rapidocr', goc.has_rapidocr)
    monkeypatch.setattr(toa_do, '_get_engine', goc._get_engine)
    cac = [('12', '345'), ('7', '89'), ('130', '1024')]
    kq = PK.read_sheet([_anh_phieu_in(cac)])
    assert [(d['to'], d['thua']) for d in kq['dong']] == cac
    assert kq['nguon'] == 'rapidocr' and llm_gia.lan == [] and all(not d['nghi'] for d in kq['dong'])


@pytest.mark.parametrize('rap', ['khong_cai', 'loi'])
def test_model_tra_sai_dang_ma_khong_doc_duoc_rapidocr_thi_bao_loi(llm_gia, monkeypatch, rap):
    """Không có kết quả RapidOCR (chưa cài / lỗi) mà model trả lời sai dạng: báo lỗi, không trả kết quả rỗng như phiếu trắng
    (góp ý rà soát #772 — trước: `goi['con']` còn đúng nên lọt, ra 0 dòng nhãn rapidocr)."""
    from ocr import toa_do
    monkeypatch.setattr(toa_do, 'has_rapidocr', lambda: rap == 'loi')

    def hong(*a, **k):
        raise RuntimeError('model RapidOCR hỏng')
    monkeypatch.setattr(toa_do, 'row_frames', hong)
    llm_gia.tra('Tôi không đọc được.')
    with pytest.raises(PK.ParcelSheetError, match='Không đọc được phiếu') as e:
        PK.read_sheet([_png()])
    assert e.value.status == 422 and len(llm_gia.lan) == 1


def test_khong_model_khong_rapidocr(monkeypatch):
    from ocr import toa_do
    monkeypatch.setattr(toa_do, 'has_rapidocr', lambda: False)
    with pytest.raises(PK.ParcelSheetError, match='chưa cài RapidOCR') as e:
        PK.read_sheet([_png()])
    assert e.value.status == 422


def test_khong_thay_dong_nao(monkeypatch):
    from ocr import toa_do
    monkeypatch.setattr(toa_do, 'has_rapidocr', lambda: True)
    monkeypatch.setattr(toa_do, 'row_frames', lambda anh, *a, **k: [])
    kq = PK.read_sheet([_png()])
    assert kq['dong'] == [] and kq['canh_bao'][-1].startswith('Không thấy dòng nào')


def test_tep_sai():
    with pytest.raises(PK.ParcelSheetError) as e:
        PK.read_sheet([b'khong phai anh'])
    assert (e.value.status, e.value.code) == (415, 'anh_khong_hop_le')
    with pytest.raises(PK.ParcelSheetError) as e:
        PK.read_sheet([b'%PDF-1.4 hong'])
    assert e.value.status == 415
    with pytest.raises(PK.ParcelSheetError) as e:
        PK.read_sheet([_pdf(PK.MAX_PAGE_IMAGES), _png()])
    assert e.value.code == 'qua_nhieu_trang'
    with pytest.raises(PK.ParcelSheetError) as e:
        PK.read_sheet([])
    assert e.value.code == 'du_lieu_sai'
    with pytest.raises(PK.ParcelSheetError) as e:
        PK.read_sheet([b'x' * (PK.MAX_UPLOAD_BYTES + 1)])
    assert e.value.status == 413


# ------------------------------------------------------------------------------------------------------------ kiểm chéo #713
def test_anh_to_thu_nho_va_pdf_kho_lon():
    """PDF app quét đặt trang bằng cỡ điểm ảnh (2000 × 2600 pt) trước dựng 4000 × 5200 px mỗi trang; ảnh JPEG to giải mã thu nhỏ."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument.new()
    pdf.new_page(2000, 2600)
    b = io.BytesIO()
    pdf.save(b)
    pdf.close()
    assert max(PK.page_images(b.getvalue())[0].size) <= PK.MAX_IMAGE_SIDE
    assert PK.page_images(_pdf(1))[0].size == (600, 800)                       # trang nhỏ giữ tỉ lệ dựng 2 ×
    j = io.BytesIO()
    Image.new('RGB', (6000, 4500), 'white').save(j, format='JPEG')
    img = PK.page_images(j.getvalue())[0]
    assert max(img.size) <= PK.MAX_IMAGE_SIDE and img.mode == 'RGB'


def test_anh_qua_nhieu_diem_va_dang_la(monkeypatch):
    monkeypatch.setattr(PK, 'MAX_IMAGE_PIXELS', 100 * 100)
    with pytest.raises(PK.ParcelSheetError) as e:
        PK.page_images(_png(200, 200))
    assert (e.value.status, e.value.code) == (413, 'anh_qua_lon')
    for dang in ('GIF', 'BMP', 'TIFF'):                                        # chỉ JPG / PNG / WebP, không để Pillow thử mọi dạng
        b = io.BytesIO()
        Image.new('RGB', (50, 50), 'white').save(b, format=dang)
        with pytest.raises(PK.ParcelSheetError) as e:
            PK.page_images(b.getvalue())
        assert e.value.status == 415


@pytest.mark.parametrize('to, thua, mong', [
    ('-5', '7', ('5', '7', ['to'])),                  # số âm: dấu trừ bị bỏ thì vẫn tô
    ('12;13', '4', ('12;13', '4', ['to'])),
    ('12.', 4, ('12', '4', [])),                      # dấu chấm cuối, số nguyên: không tô
    ('3', 12.0, ('3', '12', [])),                     # model trả số thực tròn: không bỏ cả trang
    ('3', 1e20, ('3', '100000000000000000000', ['thua'])),
    ('ba', '|8', ('ba', '8', ['thua', 'to'])),
])
def test_doc_json_so_la(to, thua, mong):
    d = PK.parse_llm_rows(json.dumps([{'stt': 1, 'to': to, 'thua': thua}]))
    assert d is not None and (d[0]['to'], d[0]['thua'], d[0]['nghi']) == mong


def test_doc_tep_dem_ca_lan():
    class Tep(io.BytesIO):
        lan = 0

        def read(self, n=-1):
            Tep.lan += 1
            return super().read(n)
    ds = [Tep(b'x' * (PK.MAX_UPLOAD_BYTES // 2 + 10)) for _ in range(5)]
    doc = PK.read_uploads(ds)
    assert sum(map(len, doc)) == PK.MAX_UPLOAD_BYTES + 1 and Tep.lan == 2          # thôi đọc khi đã quá cả lần
    with pytest.raises(PK.ParcelSheetError) as e:
        PK.read_sheet(doc)
    assert e.value.status == 413
