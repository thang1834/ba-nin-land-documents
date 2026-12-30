"""Tọa độ thật của ô trên ảnh trang (08/11/2026, scripts/ocr/toa_do.py): khung dòng RapidOCR GIẢ (monkeypatch, không chạy model),
khớp giá trị ô theo loại cột, ghi vào JSON hồ sơ, Bước 4 ghi khung ở luồng nền của tiến trình chính, --toa-do, trang Rà soát vẽ khung
đỏ; GPU / trần luồng CPU của RapidOCR (10/11/2026).
Mọi tên người, số giấy tờ, mã GCN, địa chỉ ở đây đều là giả."""
import importlib
import importlib.util
import json
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'ui'), str(Path(__file__).resolve().parents[1] / 'scripts')]
from conftest import load_script, pdf_gia  # noqa: E402
from core import images, ra_soat  # noqa: E402
from ocr import ingest, toa_do  # noqa: E402

# Dòng chữ như RapidOCR đọc trang GCN mới (mất dấu, vài chữ sai) — (text, x0, y0, x1, y1, điểm) đã chuẩn hóa 0–1
GCN1 = [['CONG HOA XA HOI CHU NGHIA VIET NAM', 0.27, 0.03, 0.73, 0.05, 0.94],
        ['1. Nguoi su dung dat, chu so huu tai san gan lien voi dat:', 0.09, 0.24, 0.58, 0.27, 0.95],
        ['Ong Nguyen Van Gia, CCCD: 0123 4567 8901', 0.09, 0.26, 0.5, 0.28, 0.98],
        ['Ba Le Th Hoa Gia, CCCD: 0987 6543 2109', 0.09, 0.28, 0.45, 0.3, 0.96],
        ['2. Thong tin thua dat:', 0.09, 0.32, 0.28, 0.34, 0.98],
        ['a. Thura dat s6: 633; to ban do s6: 50,', 0.09, 0.34, 0.39, 0.36, 0.9],
        ['b. Dien tich: 113,6m2,', 0.52, 0.34, 0.7, 0.36, 0.97],
        ['c. Loai dat: Dat o tai nong thon,', 0.09, 0.36, 0.35, 0.37, 0.93],
        ['e. Dia chi: thon Mau, xa Thu Nghiem, huyen Gia, tinh Vi Du.', 0.09, 0.38, 0.64, 0.4, 0.97],
        ['Ha Noi, ngay 8 thang 4 nam 2025', 0.48, 0.61, 0.79, 0.63, 0.97],
        ['Nguyen Van Ky', 0.55, 0.77, 0.72, 0.79, 0.95],
        ['ZZ 99000001', 0.05, 0.855, 0.21, 0.88, 1.0],
        ['mo qua', 0.3, 0.9, 0.4, 0.92, 0.3]]                      # điểm thấp: khung_dong bỏ
GT1 = [['CAN CUOC CONG DAN', 0.29, 0.22, 0.78, 0.29, 0.98],
       ['So / No.:', 0.29, 0.37, 0.4, 0.44, 0.9], ['012345678901', 0.42, 0.37, 0.73, 0.44, 0.99],
       ['Ho va ten / Full name:', 0.29, 0.45, 0.53, 0.49, 0.99], ['NGUYEN VAN GIA', 0.29, 0.5, 0.57, 0.56, 0.9],
       ['Ngay sinh / Date of birth:', 0.29, 0.55, 0.56, 0.6, 0.98], ['15/06/1970', 0.58, 0.56, 0.75, 0.61, 1.0],
       ['Gioi tinh / Sex: N', 0.29, 0.61, 0.53, 0.66, 0.96], ['Quoc tich / Nationality: Viet Nam', 0.56, 0.61, 0.95, 0.66, 0.98]]
GCN1_OK = [d for d in GCN1 if d[5] >= 0.5]


class RapidGia:
    """Thay RapidOCR: trả hộp 4 điểm theo cỡ ảnh từ danh sách dòng 0–1 (như thư viện thật), đếm số lần gọi."""
    def __init__(self, dong):
        self.dong, self.goi = dong, []

    def __call__(self, arr):
        h, w = arr.shape[:2]
        self.goi.append((w, h))
        boxes = [[[d[1] * w, d[2] * h], [d[3] * w, d[2] * h], [d[3] * w, d[4] * h], [d[1] * w, d[4] * h]] for d in self.dong]
        return SimpleNamespace(boxes=boxes, txts=[d[0] for d in self.dong], scores=[d[5] for d in self.dong])


def _td():
    """Module ocr.toa_do ĐANG trong sys.modules: test nap_lai chạy trước có thể đã nạp lại gói ocr, khi đó images / Bước 4 dùng bản mới
    còn tên `toa_do` ở đầu file này là bản cũ — vá phải trúng bản đang dùng."""
    return importlib.import_module('ocr.toa_do')


@pytest.fixture
def rapid_gia(monkeypatch):
    eng = RapidGia(GCN1)
    for m in {toa_do, _td()}:
        monkeypatch.setattr(m, 'has_rapidocr', lambda: True)
        monkeypatch.setattr(m, '_get_engine', lambda luong=None: eng)
    return eng


def _png(path, w=100, h=140):
    from PIL import Image
    Image.new('RGB', (w, h), 'white').save(path)
    return path


def test_khung_dong_chuan_hoa_0_1(rapid_gia, tmp_path):
    """Hộp 4 điểm theo điểm ảnh → [text, x0, y0, x1, y1, conf] 0–1 làm tròn 4 chữ số, bỏ dòng điểm < 0,5, xếp từ trên xuống;
    nhận ảnh PIL / đường dẫn / bytes."""
    k = toa_do.row_frames(_png(tmp_path / 'a.png', 200, 280))
    assert rapid_gia.goi == [(200, 280)] and len(k) == len(GCN1) - 1 and 'mo qua' not in [d[0] for d in k]
    assert toa_do.row_frames(_png(tmp_path / 'to.png', 2480, 3508)) == k and rapid_gia.goi[-1] == (990, 1400)   # ảnh 300 dpi thu về 1400 px
    assert toa_do.IMAGE_SIDE == 1400
    assert k[0] == ['CONG HOA XA HOI CHU NGHIA VIET NAM', 0.27, 0.03, 0.73, 0.05, 0.94] and k[-1][0] == 'ZZ 99000001'
    assert toa_do.row_frames((tmp_path / 'a.png').read_bytes()) == k and toa_do.row_frames(str(tmp_path / 'a.png')) == k
    rapid_gia.dong = []
    assert toa_do.row_frames(_png(tmp_path / 'b.png')) == []


def test_tim_khung_theo_loai_cot():
    """Khớp giá trị ô với dòng: số CCCD bỏ khoảng cách (dòng có nhãn CCCD), mã GCN, tờ / thửa từ riêng + bắt buộc nhãn, ngày viết số rời,
    diện tích dấu phẩy, tên bỏ dấu chịu sai 2 ký tự, mã loại đất theo tên; bề ngang thu về đoạn chữ khớp; không khớp → None."""
    b = toa_do.find_frame('I', '012345678901', GCN1)
    assert b[1] == 0.26 and b[3] == 0.28 and 0.3 < b[0] < 0.4 and 0.45 < b[2] <= 0.5          # cuối dòng tên chủ
    h = toa_do.find_frame('H', 'Nguyễn Văn Giả', GCN1)
    assert h[1] == 0.26 and 0.11 < h[0] < 0.14 and 0.25 < h[2] < 0.3                           # sau "Ong "
    assert toa_do.find_frame('H', 'Lê Thị Hoài Giả', GCN1)[1] == 0.28                            # OCR rơi hai chữ "i"
    assert toa_do.find_frame('H', 'Trần Văn Không Có', GCN1) is None
    t, u = toa_do.find_frame('T', '50', GCN1), toa_do.find_frame('U', '633', GCN1)
    assert t[1] == u[1] == 0.34 and u[0] < t[0] and t[2] <= 0.39                                # cùng dòng thửa / tờ, thửa đứng trước
    assert toa_do.find_frame('U', '8', GCN1) is None                                              # "8" trong dòng ngày: không có nhãn thửa
    roi = [['a. Thura dt so; 633; to bn do s: 50,', 0.09, 0.34, 0.39, 0.36, 0.9]]                 # nhãn in rơi nguyên âm (OCR thật)
    assert toa_do.find_frame('T', '50', roi)[1] == 0.34 and toa_do.find_frame('U', '633', roi)[1] == 0.34
    assert toa_do.find_frame('C', 'ZZ 99000001', GCN1) == [0.05, 0.855, 0.21, 0.88]
    assert toa_do.find_frame('C', 'ZZ 99000002', GCN1) == [0.05, 0.855, 0.21, 0.88]              # sai 1 ký tự (mã ≥ 10)
    assert toa_do.find_frame('C', 'ZY 99000002', GCN1) is None
    d = toa_do.find_frame('D', date(2025, 4, 8), GCN1)
    assert d[1] == 0.61 and d[0] > 0.55 and toa_do.find_frame('D', '2025-04-08', GCN1) == d and toa_do.find_frame('D', '08/04/2025', GCN1) == d
    assert toa_do.find_frame('D', '2025-04-09', GCN1) is None and toa_do.find_frame('J', '2025', GCN1)[1] == 0.61
    assert toa_do.find_frame('AA', 113.6, GCN1)[1] == 0.34 and toa_do.find_frame('AA', '113,6', GCN1)[0] > 0.6
    assert toa_do.find_frame('AA', 113, GCN1) is None and toa_do.find_frame('AA', 'abc', GCN1) is None
    assert toa_do.find_frame('Z', 'ONT', GCN1)[1] == 0.36 and toa_do.find_frame('Z', 'LUC', GCN1) is None
    assert toa_do.find_frame('X', 'thôn Mẫu, xã Thử Nghiệm, huyện Giả, tỉnh Ví Dụ', GCN1)[1] == 0.38      # ≥ 60 % từ (dài > 30)
    assert toa_do.find_frame('H', '', GCN1) is None and toa_do.find_frame('H', 'x', []) is None and toa_do.find_frame('D', 'xx', GCN1) is None
    # thẻ: số ở khung riêng cạnh nhãn "Số / No." (+1 nhãn kề trái), giới tính đọc thành "N" vẫn nhận theo nhãn, nhưng "Nam" trong
    # "Việt Nam" không có nhãn → không
    assert toa_do.find_frame('I', '012345678901', GT1) == [0.42, 0.37, 0.73, 0.44]
    assert toa_do.find_frame('J', '1970-06-15', GT1) == [0.58, 0.56, 0.75, 0.61]
    k = toa_do.find_frame('K', 'Nữ', GT1)
    assert k[1] == 0.61 and k[2] <= 0.53 and toa_do.find_frame('K', 'Nam', GT1) == k
    assert toa_do.find_frame('K', 'Nam', GCN1) is None and toa_do.find_frame('H', 'Nguyễn Văn Giả', GT1)[1] == 0.5


def test_gan_khung_ghi_json_ho_so(rapid_gia, tmp_path):
    """gan_khung: documents[].pages[].khung (trang có sẵn giữ nguyên), _fields_src[cột].bbox theo trang đã đọc; cột không có nguồn (I, J, K
    từ thẻ) tìm mọi trang — thẻ trước, thêm _fields_src 'tu_khung'; cột theo quy tắc (M, N) không tìm; không khớp → bbox None;
    ảnh lỗi → trang bỏ qua. thieu_khung báo còn trang chưa tính."""
    hs = {'documents': [{'file': 'g.pdf', 'loai': 'GCN', 'pages': [{'page': 1, 'rotation': 0}, {'page': 2, 'rotation': 90, 'khung': []}]},
                        {'file': 't.pdf', 'loai': 'GT', 'pages': [{'page': 1, 'rotation': 0}]}],
          'rows': [{'_id': 'A#1', 'C': 'ZZ 99000001', 'H': 'Nguyễn Văn Giả', 'I': '012345678901', 'J': '1970-06-15', 'K': 'Nam', 'M': 'Vợ chồng',
                    'T': '50', 'U': '633', 'E': 'CN 1959', 'O': '',
                    '_fields_src': {'C': {'file': 'g.pdf', 'page': 1, 'bbox': None, 'conf': None}, 'H': {'file': 'g.pdf', 'page': 1, 'bbox': None},
                                    'E': {'file': 'g.pdf', 'page': 2, 'bbox': [10, 20, 30, 40]}, 'T': {'file': 'g.pdf', 'page': 1},
                                    'U': {'file': 'g.pdf', 'page': 1}}},
                   {'_id': 'A#2', 'H': 'Lê Thị Hoài Giả'}]}
    assert toa_do.missing_frames(hs)
    goi = []

    def anh_cua(f, tr, goc):
        goi.append((f, tr, goc))
        rapid_gia.dong = GT1 if f == 't.pdf' else GCN1
        return _png(tmp_path / 'p.png')
    assert toa_do.assign_frames(hs, anh_cua) == 2 and goi == [('g.pdf', 1, 0), ('t.pdf', 1, 0)]     # trang 2 đã có khung (rỗng) không tính lại
    assert not toa_do.missing_frames(hs) and hs['documents'][0]['pages'][0]['khung'] == GCN1_OK
    r = hs['rows'][0]['_fields_src']
    assert r['C']['bbox'] == [0.05, 0.855, 0.21, 0.88] and r['H']['bbox'][1] == 0.26 and r['T']['bbox'][1] == r['U']['bbox'][1] == 0.34
    assert r['E']['bbox'] is None                                          # trang 2 khung rỗng: bbox điểm ảnh cũ (Tesseract) bỏ
    assert r['I'] == {'file': 't.pdf', 'page': 1, 'bbox': [0.42, 0.37, 0.73, 0.44], 'conf': None, 'tu_khung': True}    # thẻ trước GCN
    assert r['J']['tu_khung'] and r['K']['file'] == 't.pdf' and 'M' not in r and 'O' not in r
    h2 = hs['rows'][1]['_fields_src']['H']
    assert h2['file'] == 'g.pdf' and h2['page'] == 1 and h2['tu_khung'] and h2['bbox'][1] == 0.28
    assert toa_do.assign_frames(hs, anh_cua) == 0                              # chạy lại: đủ khung, không dựng ảnh

    def loi(*_):
        raise OSError('hỏng')
    hs2 = {'documents': [{'file': 'g.pdf', 'loai': 'GCN', 'pages': [{'page': 1}]}],
           'rows': [{'_id': 'B#1', 'H': 'A', '_fields_src': {'H': {'file': 'g.pdf', 'page': 1, 'bbox': None}}}]}
    assert toa_do.assign_frames(hs2, loi) == 0 and 'khung' not in hs2['documents'][0]['pages'][0] and hs2['rows'][0]['_fields_src']['H']['bbox'] is None
    assert toa_do.missing_frames(hs2) and not toa_do.missing_frames({})


def test_tinh_json_ghi_lai_nguyen_tu(rapid_gia, tmp_path, monkeypatch):
    """tinh_json: đọc JSON hồ sơ, dựng ảnh trang từ PDF cạnh JSON (xoay theo rotation), ghi lại qua .tmp; đủ khung → 0, không ghi.
    anh_trang_pdf dựng từ PDF thật (giả); co_rapidocr thật trả False khi thiếu thư viện."""
    d = tmp_path / 'ho_so' / 'AA 1'
    pdf_gia(d / 'AA 1-GCN.pdf', pages=1)
    js = d / 'AA_1.json'
    js.write_text(json.dumps({'documents': [{'file': 'AA 1-GCN.pdf', 'loai': 'GCN', 'pages': [{'page': 1, 'rotation': 90}]}],
                              'rows': [{'_id': 'AA 1#1', 'C': 'ZZ 99000001', '_fields_src': {'C': {'file': 'AA 1-GCN.pdf', 'page': 1, 'bbox': None}}}]}),
                  encoding='utf-8')
    goc = []
    that = toa_do.pdf_page_image
    monkeypatch.setattr(toa_do, 'pdf_page_image', lambda pdf, tr, goc_=0: (goc.append((Path(pdf).name, tr, goc_)), _png(tmp_path / 'p.png'))[1])
    assert toa_do.compute_json(js) == 1 and goc == [('AA 1-GCN.pdf', 1, 90)]
    hs = json.loads(js.read_text(encoding='utf-8'))
    assert hs['rows'][0]['_fields_src']['C']['bbox'] == [0.05, 0.855, 0.21, 0.88] and hs['documents'][0]['pages'][0]['khung'] == GCN1_OK
    assert toa_do.compute_json(js) == 0 and not js.with_suffix('.json.tmp').exists()
    im = that(d / 'AA 1-GCN.pdf', 1, 90, side=300)                       # PDF giả 60×40 nằm ngang: xoay 90° → đứng, cạnh dài 300
    assert max(im.size) == 300 and im.height > im.width
    monkeypatch.undo()
    monkeypatch.setitem(sys.modules, 'rapidocr', None)
    assert toa_do.has_rapidocr() is False


def test_images_read_boxes_and_missing_boxes(tmp_path):
    """images.record_field_boxes: {ID: {cột: {'k', 'bbox'}}} chỉ hộp 0–1 hợp lệ; thieu_khung. (Tính tọa độ ở nền giờ chỉ còn
    `api/anh_ho_so.tinh_toa_do_nen` trên bản sao JSON — test ở tests/api/test_api_ra_soat_ocr.py; bản cũ `images.tinh_toa_do_nen` ghi
    JSON tại chỗ không kiểm mtime đã bỏ, rà soát 11/11/2026.)"""
    js = tmp_path / 'x.json'
    js.write_text(json.dumps({'documents': [{'file': 'g.pdf', 'pages': [{'page': 1}]}],
                              'rows': [{'_id': 'A#1', '_fields_src': {'C': {'file': 'g.pdf', 'page': 1, 'bbox': [0.1, 0.2, 0.3, 0.4]},
                                                                      'E': {'file': 'g.pdf', 'page': 2, 'bbox': [10, 20, 30, 40]},
                                                                      'H': {'file': 'g.pdf', 'page': 1, 'bbox': None}}},
                                       {'_id': 'A#2', '_fields_src': {}}]}), encoding='utf-8')
    assert images.record_field_boxes(js) == {'A#1': {'C': {'k': 'g.pdf#1', 'bbox': [0.1, 0.2, 0.3, 0.4]}}, 'A#2': {}}
    assert images.missing_boxes(js) and not images.missing_boxes(tmp_path / 'khong.json') and images.record_field_boxes(b'hong') == {}
    assert not hasattr(images, 'tinh_toa_do_nen')                                   # mã chết đã bỏ, không ai gọi lại


def test_vi_tri_o_uu_tien_hop_that_va_khung_do(tmp_path):
    """ra_soat.cell_positions(…, boxes=): ô có hộp thật → 'bbox' + k, y theo hộp (dòng văn bản giữ khi cùng trang, bỏ khi khác trang; hộp
    trang không có trong khung ảnh bỏ; ô trống bỏ); khung ảnh (thành phần Vue) vẽ khung đỏ, phóng vào hộp; không hộp → dải vàng."""
    trang = [('g.pdf#1', 'gcn', 'Ông Trần Văn Giả, CCCD: 0123 4567 8901' + chr(10) + 'AA 000001'), ('t.pdf#1', 'gt', 'Số / No.: 012345678901')]
    row = {'C': 'AA 000001', 'H': 'Trần Văn Giả', 'I': '012345678901', 'O': 'x', 'E': ''}
    khung = {'H': {'k': 'g.pdf#1', 'bbox': [0.1, 0.26, 0.3, 0.28]}, 'I': {'k': 't.pdf#1', 'bbox': [0.4, 0.37, 0.7, 0.44]},
             'O': {'k': 'g.pdf#2', 'bbox': [0, 0, 1, 1]}, 'E': {'k': 'g.pdf#1', 'bbox': [0, 0, 1, 1]}}
    vt = ra_soat.cell_positions(row, trang, {'O': 'g.pdf#1'}, khung)
    assert vt['H'] == {'k': 'g.pdf#1', 'y': 0.27, 'dong': 'Ông Trần Văn Giả, CCCD: 0123 4567 8901', 'bbox': [0.1, 0.26, 0.3, 0.28]}
    assert vt['I'] == {'k': 't.pdf#1', 'y': 0.405, 'bbox': [0.4, 0.37, 0.7, 0.44]}        # văn bản tìm thấy ở GCN → hộp ở thẻ: bỏ dòng
    assert vt['O'] == {'k': 'g.pdf#1'} and 'E' not in vt and vt['C'] == ra_soat.cell_positions(row, trang)['C']


def test_buoc4_khung_o_tien_trinh_chinh_va_toa_do_phien(rapid_gia, tmp_path, monkeypatch, capsys):
    """Bước 4 (10/11/2026): process_ho_so — chạy trong tiến trình con khi --workers > 1 — KHÔNG chạy RapidOCR; ocr_dossiers tính khung
    của hồ sơ vừa xong ở MỘT luồng nền của tiến trình chính (một model cho cả lượt; ảnh dựng lại từ đúng PDF vừa OCR, xoay theo
    rotation) rồi ghi khung + bbox vào JSON, cả khi chạy song song; không có thư viện → JSON không có 'khung'. --toa-do (toa_do_phien):
    tính cho JSON còn thiếu của phiên, bỏ qua hồ sơ đủ, thiếu thư viện → dừng. --phan-tich-lai giữ khung và tính lại bbox cho dòng mới
    không cần model."""
    from concurrent.futures import ThreadPoolExecutor
    b4 = load_script('4_ocr_processor')
    groups = {}
    for ma in ('HS1', 'HS2'):
        pdf_gia(tmp_path / 'nguon' / ma / f'{ma} - GCN.pdf', pages=1)
        groups[ma] = {'GCN': [ingest.ManifestEntry(ten_file=f'{ma} - GCN.pdf', duong_dan=f'{ma}/{ma} - GCN.pdf', ma_ho_so=ma, loai='GCN',
                                                   trang_thai='ok', sha256='x')], 'GT': []}
    text = 'Ông Nguyễn Văn Giả, CCCD: 0123 4567 8901' + chr(10) + 'a. Thửa đất số: 633; tờ bản đồ số: 50,' + chr(10) + 'ZZ 99000001'
    monkeypatch.setattr(b4.extract, 'read_pdf', lambda pdf, tam, **kw: [b4.extract.PageRead(
        file=Path(pdf).name, page=1, image=str(_png(Path(tam) / 'p1.png', 100, 140)), width=100, height=140, engine='fake', status='ok',
        text=text, rotation=90)])
    dung = []
    monkeypatch.setattr(b4.toa_do, 'pdf_page_image', lambda pdf, tr, goc=0: (dung.append((Path(pdf), tr, goc)), _png(tmp_path / 'p.png'))[1])
    # tiến trình con (process_dossier) không đụng tới model
    monkeypatch.setattr(b4.toa_do, '_get_engine', lambda luong=None: (_ for _ in ()).throw(AssertionError('tiến trình con chạy RapidOCR')))
    b4.process_dossier('HS1', groups['HS1'], tmp_path / 'nguon', tmp_path / 'c', False, 'llm')
    assert 'khung' not in json.loads(next((tmp_path / 'c' / 'ho_so').glob('*/*.json')).read_text(encoding='utf-8'))['documents'][0]['pages'][0]
    monkeypatch.setattr(b4.toa_do, '_get_engine', lambda luong=None: rapid_gia)
    b4.ocr_dossiers({'HS1': groups['HS1']}, tmp_path / 'nguon', tmp_path / 'a', False, 'llm', 1)
    hs = json.loads(next((tmp_path / 'a' / 'ho_so').glob('*/*.json')).read_text(encoding='utf-8'))
    assert dung == [(tmp_path / 'nguon' / 'HS1' / 'HS1 - GCN.pdf', 1, 90)] and rapid_gia.goi == [(100, 140)]   # đúng PDF vừa OCR, xoay 90°
    assert hs['documents'][0]['pages'][0]['khung'] == GCN1_OK and hs['rows'][0]['_fields_src']['C']['bbox'] == [0.05, 0.855, 0.21, 0.88]
    assert hs['rows'][0]['_fields_src']['H']['bbox'][1] == 0.26 and hs['rows'][0]['_fields_src']['T']['bbox'][1] == 0.34
    assert 'Tọa độ ô: 1 trang, RapidOCR chạy' in capsys.readouterr().out
    # chạy song song (tiến trình con thay bằng luồng): khung vẫn tính ở tiến trình chính cho từng hồ sơ xong
    monkeypatch.setattr(b4, 'ProcessPoolExecutor', ThreadPoolExecutor)
    b4.ocr_dossiers(groups, tmp_path / 'nguon', tmp_path / 'd', False, 'llm', 2)
    assert all(json.loads(p.read_text(encoding='utf-8'))['documents'][0]['pages'][0]['khung'] == GCN1_OK
               for p in (tmp_path / 'd' / 'ho_so').glob('*/*.json')) and len(rapid_gia.goi) == 3
    # không có thư viện: không có khung, bbox None như trước (vá đúng module Bước 4 đang dùng)
    monkeypatch.setattr(b4.toa_do, 'has_rapidocr', lambda: False)
    b4.ocr_dossiers({'HS1': groups['HS1']}, tmp_path / 'nguon', tmp_path / 'b', False, 'llm', 1)
    hs2 = json.loads(next((tmp_path / 'b' / 'ho_so').glob('*/*.json')).read_text(encoding='utf-8'))
    assert 'khung' not in hs2['documents'][0]['pages'][0] and hs2['rows'][0]['_fields_src']['C']['bbox'] is None
    with pytest.raises(SystemExit, match='rapidocr'):
        b4.coordinates_session(tmp_path / 'b')
    # --toa-do: hồ sơ b thiếu khung → tính (ảnh từ PDF bản sao cạnh JSON), hồ sơ a đủ → bỏ qua
    monkeypatch.setattr(b4.toa_do, 'has_rapidocr', lambda: True)
    assert b4.coordinates_session(tmp_path / 'b') == (1, 0, {}) and b4.coordinates_session(tmp_path / 'a') == (0, 1, {})
    hs2 = json.loads(next((tmp_path / 'b' / 'ho_so').glob('*/*.json')).read_text(encoding='utf-8'))
    assert hs2['rows'][0]['_fields_src']['C']['bbox'] == [0.05, 0.855, 0.21, 0.88]
    out = capsys.readouterr().out
    assert 'Tính tọa độ ô trên ảnh cho 1 hồ sơ' in out and '1 hồ sơ đã tính, 0 hồ sơ đã có sẵn' in out and '0 hồ sơ đã tính, 1 hồ sơ đã có sẵn' in out
    # phân tích lại: giữ khung, tính lại bbox cho dòng mới mà không gọi model
    monkeypatch.setattr(b4.toa_do, '_get_engine', lambda luong=None: (_ for _ in ()).throw(AssertionError('không được gọi model')))
    (tmp_path / 'a' / 'manifest.json').write_text(json.dumps({'files': [], 'don_vi': 'X'}), encoding='utf-8')
    b4.reparse_batch(tmp_path / 'a')
    hs = json.loads(next((tmp_path / 'a' / 'ho_so').glob('*/*.json')).read_text(encoding='utf-8'))
    assert hs['documents'][0]['pages'][0]['khung'] == GCN1_OK and hs['rows'][0]['_fields_src']['C']['bbox'] == [0.05, 0.855, 0.21, 0.88]


def test_co_rapidocr_kiem_that_cv2(monkeypatch):
    """28/11/2026 máy chính: gói opencv-python-headless còn metadata mà mất thư mục cv2 — `import rapidocr` (nạp lười) vẫn qua nên
    co_rapidocr cũ trả True, Bước 4 OCR xong mà hồ sơ không có khung. Nay kiểm thật cv2 / onnxruntime / `from rapidocr import RapidOCR`
    (cv2 hỏng giả bằng sys.modules, không đụng thư viện thật); lý do ngắn, không lộ code; cách sửa không bảo cài opencv-python."""
    import types
    td = _toa_do_rieng()                                                           # conftest thay co_rapidocr của bản dùng chung
    rapid = types.ModuleType('rapidocr')
    rapid.RapidOCR = object
    monkeypatch.setitem(sys.modules, 'rapidocr', rapid)
    monkeypatch.setitem(sys.modules, 'onnxruntime', types.ModuleType('onnxruntime'))
    monkeypatch.setitem(sys.modules, 'cv2', None)                                  # mất thư mục cv2
    assert td.rapidocr_reason() == 'thiếu cv2 (gói opencv-python-headless)' and td.has_rapidocr() is False
    cau = td.frame_warning(td.rapidocr_reason())
    assert cau.startswith('   ⚠ Tọa độ ô: không tính được — thiếu cv2') and 'opencv-python-headless -c constraints.txt' in cau
    assert 'không cài thêm opencv-python' in cau and '--toa-do' in cau and 'Error' not in cau
    that = importlib.import_module

    def dll_hong(ten, *a, **kw):
        if ten == 'cv2':
            raise OSError('DLL load failed')
        return that(ten, *a, **kw)
    monkeypatch.setattr(td.importlib, 'import_module', dll_hong)
    assert td.rapidocr_reason() == 'cv2 (gói opencv-python-headless) nạp lỗi'
    monkeypatch.setattr(td.importlib, 'import_module', that)
    monkeypatch.setitem(sys.modules, 'cv2', types.ModuleType('cv2'))
    assert td.rapidocr_reason() == '' and td.has_rapidocr() is True
    monkeypatch.setitem(sys.modules, 'onnxruntime', None)
    assert td.rapidocr_reason() == 'thiếu onnxruntime' and 'requirements-cpu.txt' in td.frame_warning('thiếu onnxruntime')
    monkeypatch.setitem(sys.modules, 'onnxruntime', types.ModuleType('onnxruntime'))
    del rapid.RapidOCR                                                             # gói rapidocr dở: không có lớp RapidOCR
    assert td.rapidocr_reason() == 'rapidocr nạp lỗi'
    monkeypatch.setitem(sys.modules, 'rapidocr', None)
    assert td.rapidocr_reason() == td.MISSING_RAPIDOCR


def test_gan_khung_dem_trang_loi(rapid_gia, tmp_path):
    """gan_khung(dem=…): cộng số trang thử tính + lý do trang lỗi đầu tiên (lỗi import → tên thư viện, khác → LOI_TRANG); số trả về
    như cũ."""
    hs = {'documents': [{'file': 'g.pdf', 'loai': 'GCN', 'pages': [{'page': 1}, {'page': 2}, {'page': 3, 'khung': []}]}], 'rows': []}
    dem = {}

    def thieu(*_):
        raise ModuleNotFoundError("No module named 'pypdfium2'", name='pypdfium2')
    assert toa_do.assign_frames(hs, thieu, count=dem) == 0 and dem == {'thu': 2, 'ly_do': 'thiếu pypdfium2'}
    dem = {}
    assert toa_do.assign_frames(hs, lambda *_: (_ for _ in ()).throw(RuntimeError('x')), count=dem) == 0
    assert dem == {'thu': 2, 'ly_do': toa_do.PAGE_ERROR}
    assert toa_do.assign_frames(hs, lambda *_: _png(tmp_path / 'p.png'), count=dem) == 2 and dem['thu'] == 4


def test_buoc4_bao_khi_khong_tinh_duoc_toa_do(rapid_gia, tmp_path, monkeypatch, capsys):
    """Bước 4 bật tọa độ ô: rapidocr có mà không chạy được (thiếu cv2) → một dòng ⚠ có lý do + cách sửa, không khung; không cài rapidocr
    (tùy chọn) → im như trước; RapidOCR lỗi mọi trang (0/N) → ⚠ "chỉ tính được 0/1 trang"; bình thường không có ⚠. Bản Rust
    (`banin buoc-4`) in đúng câu 0/N đó."""
    b4 = load_script('4_ocr_processor')
    pdf_gia(tmp_path / 'nguon' / 'HS1' / 'HS1 - GCN.pdf', pages=1)
    groups = {'HS1': {'GCN': [ingest.ManifestEntry(ten_file='HS1 - GCN.pdf', duong_dan='HS1/HS1 - GCN.pdf', ma_ho_so='HS1', loai='GCN',
                                                   trang_thai='ok', sha256='x')], 'GT': []}}
    monkeypatch.setattr(b4.extract, 'read_pdf', lambda pdf, tam, **kw: [b4.extract.PageRead(
        file=Path(pdf).name, page=1, image=str(_png(Path(tam) / 'p1.png', 100, 140)), width=100, height=140, engine='fake', status='ok',
        text='ZZ 99000001', rotation=0)])
    monkeypatch.setattr(b4.toa_do, 'pdf_page_image', lambda pdf, tr, goc=0: _png(tmp_path / 'p.png'))
    monkeypatch.setattr(b4.toa_do, '_get_engine', lambda luong=None: rapid_gia)
    b4.ocr_dossiers(groups, tmp_path / 'nguon', tmp_path / 'a', False, 'llm', 1)
    out = capsys.readouterr().out
    assert 'Tọa độ ô: 1 trang' in out and '⚠' not in out                                       # bình thường: như cũ
    monkeypatch.setattr(b4.toa_do, 'has_rapidocr', lambda: False)
    monkeypatch.setattr(b4.toa_do, 'rapidocr_reason', lambda: 'thiếu cv2 (gói opencv-python-headless)')
    b4.ocr_dossiers(groups, tmp_path / 'nguon', tmp_path / 'b', False, 'llm', 1)
    out = capsys.readouterr().out
    assert out.count('⚠ Tọa độ ô: không tính được — thiếu cv2 (gói opencv-python-headless)') == 1 and 'Traceback' not in out
    assert 'khung' not in json.loads(next((tmp_path / 'b' / 'ho_so').glob('*/*.json')).read_text(encoding='utf-8'))['documents'][0]['pages'][0]
    with pytest.raises(SystemExit, match='thiếu cv2.*opencv-python-headless'):
        b4.coordinates_session(tmp_path / 'b')
    monkeypatch.setattr(b4.toa_do, 'rapidocr_reason', lambda: b4.toa_do.MISSING_RAPIDOCR)
    b4.ocr_dossiers(groups, tmp_path / 'nguon', tmp_path / 'c', False, 'llm', 1)
    assert '⚠' not in capsys.readouterr().out                                                   # không cài rapidocr: im như trước
    monkeypatch.setattr(b4.toa_do, 'has_rapidocr', lambda: True)
    monkeypatch.setattr(b4.toa_do, '_get_engine', lambda luong=None: (_ for _ in ()).throw(RuntimeError('onnxruntime hỏng')))
    b4.ocr_dossiers(groups, tmp_path / 'nguon', tmp_path / 'd', False, 'llm', 1)
    out = capsys.readouterr().out
    assert b4.toa_do.frame_warning(b4.toa_do.PAGE_ERROR, 0, 1) in out and 'Tọa độ ô: 0 trang' not in out
    # bản Rust in đúng câu 0/N (chuỗi nối dòng bằng "\" ở don_vi.rs)
    import re
    rs = (Path(__file__).resolve().parents[1] / 'rust/crates/banin/src/buoc_4/don_vi.rs').read_text(encoding='utf-8')
    assert b4.toa_do.frame_warning(b4.toa_do.PAGE_ERROR, '{t}', '{thu}') in re.sub(r'\\\n\s*', '', rs)


# ---------------------------------------------------------------- đường LLM (08/11/2026 tối)
LLM_TRA = {'H1': [120, 260, 290, 281], 'I1': [300, 260, 500, 281], 'T1': [360, 337, 387, 358], 'U1': [215, 337, 250, 358],
           'C1': [50, 855, 210, 882], 'D1': [600, 612, 790, 632], 'X1': None, 'Z1': [0, 0, 1000, 1000], 'J1': 'xx'}


def _transcribe_gia(ghi, tra=LLM_TRA):
    def f(path, prompt=None, **kw):
        ghi.append((Path(path).name, prompt))
        import json
        return 'Đây là JSON: ' + json.dumps(tra) + ' hết', 'gia:model'
    return f


def test_hop_llm_doc_json_va_loc_hop(tmp_path):
    """hop_llm: câu lệnh liệt kê từng mục (khóa: tên cột = giá trị), đọc JSON trong câu trả lời, hộp 0–1000 → 0–1; null / sai dạng /
    to quá nửa trang / ngoài trang bỏ; model lỗi hay không có JSON → {}."""
    ghi = []
    muc = {'H1': ('H', 'Nguyễn Văn Giả'), 'I1': ('I', '012345678901'), 'X1': ('X', 'thôn A'), 'Z1': ('Z', 'ONT'), 'J1': ('J', '1970-06-15'),
           'C1': ('C', 'ZZ 99000001')}
    hop = toa_do.llm_box(tmp_path / 'a.png', muc, _transcribe_gia(ghi))
    assert hop == {'H1': [0.12, 0.26, 0.29, 0.281], 'I1': [0.3, 0.26, 0.5, 0.281], 'C1': [0.05, 0.855, 0.21, 0.882]}
    assert ghi[0][0] == 'a.png' and '- H1: họ và tên = "Nguyễn Văn Giả"' in ghi[0][1] and '- I1: số CCCD / định danh = "012345678901"' in ghi[0][1]
    assert 'null' in ghi[0][1] and ghi[0][1].startswith(toa_do.BOX_PROMPT)
    assert toa_do.llm_box(tmp_path / 'a.png', {}, _transcribe_gia(ghi)) == {} and len(ghi) == 1
    assert toa_do.llm_box(tmp_path / 'a.png', muc, lambda p, prompt=None: (None, 'lỗi')) == {}
    assert toa_do.llm_box(tmp_path / 'a.png', muc, lambda p, prompt=None: ('không phải json', 'x')) == {}
    assert toa_do._valid_llm_box([10, 20, 30, 40]) == [0.01, 0.02, 0.03, 0.04] and toa_do._valid_llm_box([30, 20, 10, 40]) is None
    assert toa_do._valid_llm_box([0, 0, 990, 20]) is None and toa_do._valid_llm_box([0, 0, 100, 700]) is None


def test_gan_khung_llm_va_tinh_json_llm(tmp_path, monkeypatch):
    """gan_khung_llm: mỗi trang chưa có khung MỘT yêu cầu gồm ô có nguồn ở trang + ô chưa có nguồn (thẻ trước); ghi bbox + 'hop': 'llm',
    ô chưa có nguồn thêm _fields_src 'tu_khung'; trang đánh dấu khung = [] + hop_llm; trang lỗi bỏ qua; gan_khung (RapidOCR) sau đó
    không đè hộp LLM; tinh_json_llm ghi lại JSON và lần sau trả 0."""
    hs = {'documents': [{'file': 'g.pdf', 'loai': 'GCN', 'pages': [{'page': 1}, {'page': 2, 'khung': GCN1_OK}]},
                        {'file': 't.pdf', 'loai': 'GT', 'pages': [{'page': 1}]}],
          'rows': [{'_id': 'A#1', 'C': 'ZZ 99000001', 'H': 'Nguyễn Văn Giả', 'I': '012345678901', 'J': '1970-06-15', 'M': 'Vợ chồng', 'T': '50',
                    'E': 'CN 1959', '_fields_src': {'C': {'file': 'g.pdf', 'page': 1, 'bbox': None}, 'H': {'file': 'g.pdf', 'page': 1},
                                                    'E': {'file': 'g.pdf', 'page': 2, 'bbox': None}, 'T': {'file': 'g.pdf', 'page': 1}}},
                   {'_id': 'A#2', 'H': 'Lê Thị Hoài Giả'}]}
    ghi = []
    tra = {'g.pdf': {'C1': [50, 855, 210, 882], 'H1': [120, 260, 290, 281], 'T1': [360, 337, 387, 358], 'I1': [300, 260, 500, 281],
                     'J1': None, 'H2': [110, 280, 230, 300]},
           't.pdf': {'I1': [420, 370, 730, 440], 'J1': [580, 560, 750, 610], 'H2': None}}

    import threading
    thu_tu = []

    def transcribe(path, prompt=None, **kw):
        import json
        ghi.append((Path(path).name, prompt))
        thu_tu.append('llm')
        return json.dumps(tra[Path(path).name.split('_')[0] + '.pdf']), 'gia'

    def anh_cua(f, tr, goc):
        thu_tu.append(('anh', threading.get_ident()))
        return tmp_path / f'{Path(f).stem}_{tr}.png'
    n = toa_do.assign_frames_llm(hs, anh_cua, transcribe, parallel=2)
    assert n == 2 and sorted(a for a, _ in ghi) == ['g_1.png', 't_1.png']          # trang 2 đã có khung: không hỏi
    # ảnh dựng tuần tự ở luồng gọi TRƯỚC mọi yêu cầu mạng (pypdfium2 không an toàn đa luồng); chỉ transcribe chạy trong luồng con
    assert thu_tu[:2] == [('anh', threading.get_ident())] * 2 and thu_tu[2:] == ['llm', 'llm']
    hoi_g = next(pr for a, pr in ghi if a == 'g_1.png')
    assert '- C1:' in hoi_g and '- H1:' in hoi_g and '- T1:' in hoi_g and '- I1:' in hoi_g and '- H2:' in hoi_g
    assert '- E1:' not in hoi_g and '- M1:' not in hoi_g                           # E nguồn ở trang 2; M theo quy tắc
    hoi_t = next(pr for a, pr in ghi if a == 't_1.png')
    assert '- I1:' in hoi_t and '- C1:' not in hoi_t                                # C có nguồn trang khác: không hỏi trang thẻ
    r = hs['rows'][0]['_fields_src']
    assert r['C'] == {'file': 'g.pdf', 'page': 1, 'bbox': [0.05, 0.855, 0.21, 0.882], 'hop': 'llm'}
    assert r['T']['bbox'] == [0.36, 0.337, 0.387, 0.358] and r['E']['bbox'] is None
    assert r['I'] == {'file': 't.pdf', 'page': 1, 'bbox': [0.42, 0.37, 0.73, 0.44], 'conf': None, 'tu_khung': True, 'hop': 'llm'}   # thẻ trước
    assert r['J']['file'] == 't.pdf' and hs['rows'][1]['_fields_src']['H']['bbox'] == [0.11, 0.28, 0.23, 0.3]
    assert hs['documents'][0]['pages'][0] == {'page': 1, 'khung': [], 'hop_llm': True} and hs['documents'][1]['pages'][0]['hop_llm']
    assert not toa_do.missing_frames(hs) and toa_do.assign_frames_llm(hs, anh_cua, transcribe) == 0
    # RapidOCR chạy sau (reparse) không đè hộp LLM, cũng không bỏ nguồn tu_khung của LLM
    def loi(*_):
        raise OSError
    toa_do.assign_frames(hs, loi)
    assert r['C']['hop'] == 'llm' and r['I']['tu_khung'] and r['E']['bbox'] is None
    # trang lỗi (ảnh hỏng) → không đánh dấu, ô giữ nguyên
    hs2 = {'documents': [{'file': 'g.pdf', 'loai': 'GCN', 'pages': [{'page': 1}]}],
           'rows': [{'_id': 'B#1', 'H': 'A B', '_fields_src': {'H': {'file': 'g.pdf', 'page': 1, 'bbox': None}}}]}
    assert toa_do.assign_frames_llm(hs2, loi, transcribe) == 0 and 'khung' not in hs2['documents'][0]['pages'][0]
    # tinh_json_llm: ảnh dựng từ PDF giả cạnh JSON vào thư mục tạm, ghi lại nguyên tử
    d = tmp_path / 'ho_so' / 'AA 1'
    pdf_gia(d / 'AA 1-GCN.pdf', pages=1)
    js = d / 'AA_1.json'
    js.write_text(json.dumps({'documents': [{'file': 'AA 1-GCN.pdf', 'loai': 'GCN', 'pages': [{'page': 1, 'rotation': 0}]}],
                              'rows': [{'_id': 'AA 1#1', 'C': 'ZZ 99000001', '_fields_src': {'C': {'file': 'AA 1-GCN.pdf', 'page': 1, 'bbox': None}}}]}),
                  encoding='utf-8')
    tra['AA 1-GCN.pdf'] = {'C1': [50, 855, 210, 882]}
    assert toa_do.compute_json_llm(js, transcribe, parallel=1) == 1
    hs3 = json.loads(js.read_text(encoding='utf-8'))
    assert hs3['rows'][0]['_fields_src']['C']['bbox'] == [0.05, 0.855, 0.21, 0.882] and hs3['documents'][0]['pages'][0]['hop_llm']
    assert toa_do.compute_json_llm(js, transcribe) == 0 and not js.with_suffix('.json.tmp').exists()


def test_buoc4_toa_do_llm_va_chia_luong(tmp_path, monkeypatch, capsys):
    """--toa-do-llm: toa_do_phien(llm=True) hỏi model qua llm_ocr.transcribe cho JSON còn thiếu (luồng), thiếu khóa → dừng; --toa-do nhiều
    tiến trình (10/11/2026): k = min(--workers, toa_do.max_processes()) tiến trình chia nhau nửa số luồng CPU, GPU tối đa 2 tiến
    trình, k = 1 thì không mở pool (không mở pool thật trong test)."""
    b4 = load_script('4_ocr_processor')
    d = tmp_path / 'a' / 'ho_so' / 'HS1'
    pdf_gia(d / 'HS1 - GCN.pdf', pages=1)
    (d / 'HS1.json').write_text(json.dumps({'ma_ho_so': 'HS1', 'documents': [{'file': 'HS1 - GCN.pdf', 'loai': 'GCN', 'pages': [{'page': 1}]}],
                                            'rows': [{'_id': 'HS1#1', 'C': 'ZZ 99000001', '_fields_src': {'C': {'file': 'HS1 - GCN.pdf', 'page': 1, 'bbox': None}}}]}),
                                encoding='utf-8')
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda providers=None: [])
    with pytest.raises(SystemExit, match='toa-do-llm'):
        b4.coordinates_session(tmp_path / 'a', 2, llm=True)
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda providers=None: [{'name': 'gia'}])
    ghi = []
    monkeypatch.setattr(b4.llm_ocr, 'transcribe', _transcribe_gia(ghi, {'C1': [50, 855, 210, 882]}))
    assert b4.coordinates_session(tmp_path / 'a', 2, llm=True) == (1, 0, {}) and len(ghi) == 1 and 'ZZ 99000001' in ghi[0][1]
    hs = json.loads((d / 'HS1.json').read_text(encoding='utf-8'))
    assert hs['rows'][0]['_fields_src']['C'] == {'file': 'HS1 - GCN.pdf', 'page': 1, 'bbox': [0.05, 0.855, 0.21, 0.882], 'hop': 'llm'}
    assert b4.coordinates_session(tmp_path / 'a', 2, llm=True) == (0, 1, {})
    out = capsys.readouterr().out
    assert 'hỏi model OCR, 2 hồ sơ ×' in out and 'ảnh gửi ra ngoài máy như OCR' in out
    # chia luồng: 16 luồng CPU → 8 cho RapidOCR / 4 tiến trình = 2 luồng mỗi tiến trình; pool giả ghi lại tham số
    goi = []

    class PoolGia:
        def __init__(self, max_workers):
            goi.append(('pool', max_workers))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def submit(self, fn, p, luong):
            goi.append((fn.__name__, luong))
            from concurrent.futures import Future
            f = Future()
            f.set_result(0)
            return f
    monkeypatch.setattr(b4, 'ProcessPoolExecutor', PoolGia)
    monkeypatch.setattr(b4.os, 'cpu_count', lambda: 16)
    monkeypatch.setattr(b4.toa_do, 'has_rapidocr', lambda: True)
    assert b4.coordinates_session(tmp_path / 'a', 4) == (0, 1, {}) and goi == [('pool', 4), ('compute_json', 2)]
    goi.clear()
    assert b4.coordinates_session(tmp_path / 'a', 16) == (0, 1, {}) and goi == [('pool', 8), ('compute_json', 1)]     # 16 xin → 8 tiến trình × 1
    goi.clear()
    monkeypatch.setattr(b4.toa_do, 'has_gpu', lambda: True)                       # GPU: ~1 GB bộ nhớ GPU mỗi tiến trình → 2 tiến trình
    assert b4.coordinates_session(tmp_path / 'a', 4) == (0, 1, {}) and goi == [('pool', 2), ('compute_json', 4)]
    goi.clear()
    monkeypatch.setattr(b4.toa_do, 'has_gpu', lambda: False)
    monkeypatch.setattr(importlib.import_module('config'), 'RAPIDOCR_CPU_THREADS', 1)
    assert b4.coordinates_session(tmp_path / 'a', 4) == (0, 1, {}) and goi == []       # chỉ 1 luồng CPU: một tiến trình, không mở pool
    assert 'RapidOCR trên CPU tối đa 1 luồng' in capsys.readouterr().out


def _toa_do_rieng():
    """Bản ocr/toa_do nạp riêng: conftest thay _lay_engine của bản dùng chung (test không chạy RapidOCR thật), test này cần hàm thật."""
    spec = importlib.util.spec_from_file_location('toa_do_thu_engine', Path(toa_do.__file__))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.ma_nguon
def test_lay_engine_gpu_va_tran_luong_cpu(monkeypatch):
    """_lay_engine (10/11/2026, người dùng: "chạy bằng cả GPU, không để nhiều luồng tới mức full CPU"): luồng CPU onnxruntime = luong
    (mặc định luong_toi_da = nửa số luồng CPU), không quá luong_toi_da kể cả khi xin hơn; onnxruntime-gpu (CUDAExecutionProvider) +
    config.RAPIDOCR_GPU → use_cuda, cuDNN HEURISTIC, nạp DLL CUDA trước, tắt cảnh báo rác; may_doc theo phiên thật; tien_trinh_toi_da:
    GPU RAPIDOCR_GPU_PROCESSES, CPU luong_toi_da; RapidOCR giả, không nạp model."""
    import os
    m = _toa_do_rieng()
    cfg = importlib.import_module('config')
    tao, goi, nha = [], [], ['CPUExecutionProvider']

    class RapidThamSo:
        def __init__(self, params):
            tao.append(params)
            p = ('CUDAExecutionProvider' if params.get('EngineConfig.onnxruntime.use_cuda') else
                 'DmlExecutionProvider' if params.get('EngineConfig.onnxruntime.use_dml') else 'CPUExecutionProvider')
            self.text_det = SimpleNamespace(session=SimpleNamespace(session=SimpleNamespace(get_providers=lambda: [p])))
    monkeypatch.setitem(sys.modules, 'rapidocr', SimpleNamespace(RapidOCR=RapidThamSo))
    monkeypatch.setitem(sys.modules, 'onnxruntime', SimpleNamespace(get_available_providers=lambda: nha, preload_dlls=lambda: goi.append('dll'),
                                                                    set_default_logger_severity=lambda n: goi.append(n)))
    monkeypatch.setattr(os, 'cpu_count', lambda: 16)
    assert m.max_threads() == 8 and m.max_threads(6) == 3 and m.max_threads(1) == 1 and m.reader_machine() == ''
    e = m._get_engine(2)
    assert tao == [{'Global.log_level': 'error', 'EngineConfig.onnxruntime.intra_op_num_threads': 2}] and m._get_engine() is e
    assert m.reader_machine() == 'CPU 2 luồng' and not m.has_gpu() and m.max_processes() == 8 and goi == []
    m._engine = None
    m._get_engine(64)                                                            # xin quá trần → nửa số luồng CPU
    assert tao[-1]['EngineConfig.onnxruntime.intra_op_num_threads'] == 8 and m.reader_machine() == 'CPU 8 luồng'
    nha.insert(0, 'CUDAExecutionProvider')                                       # máy cài onnxruntime-gpu
    assert not m.has_gpu()                                                        # config.RAPIDOCR_GPU tắt (conftest) → vẫn CPU
    monkeypatch.setattr(cfg, 'RAPIDOCR_GPU', True)
    assert m.has_gpu() and m.max_processes() == 2
    assert m.max_processes(gpu_cap=4) == 4                                  # trần GPU riêng của nơi gọi (trang Đổi tên: theo bộ nhớ card)
    gb = m.gpu_memory_gb()                                                       # bộ nhớ card của chính máy chạy test: đọc được thì là số GB dương
    assert gb is None or gb > 0
    with monkeypatch.context() as mp:
        mp.setattr(sys, 'platform', 'linux')
        assert m.gpu_memory_gb() is None
    m._engine = None
    m._get_engine()
    assert tao[-1]['EngineConfig.onnxruntime.use_cuda'] is True and tao[-1]['EngineConfig.onnxruntime.intra_op_num_threads'] == 8
    assert tao[-1]['EngineConfig.onnxruntime.cuda_ep_cfg.cudnn_conv_algo_search'] == 'HEURISTIC' and goi == ['dll', 3]
    assert m.reader_machine() == 'GPU (CUDA)'
    monkeypatch.setattr(cfg, 'RAPIDOCR_CPU_THREADS', 3)
    assert m.max_threads() == 3 and m.max_threads(64) == 3
    # onnxruntime-directml (11/11/2026): card bất kỳ có DirectX 12 — use_dml, KHÔNG truyền dml_ep_cfg (có thì phiên lùi về CPU)
    nha[:] = ['DmlExecutionProvider', 'CPUExecutionProvider']
    assert m.gpu_type() == 'DirectML' and m.has_gpu() and m.max_processes() == 2
    m._engine = None
    m._get_engine(1)
    assert tao[-1]['EngineConfig.onnxruntime.use_dml'] is True and tao[-1]['EngineConfig.onnxruntime.intra_op_num_threads'] == 1
    assert not any('dml_ep_cfg' in k or 'cuda' in k for k in tao[-1]) and m.reader_machine() == 'GPU (DirectML)'
    monkeypatch.setattr(cfg, 'RAPIDOCR_GPU', False)
    assert m.gpu_type() == '' and not m.has_gpu()
    monkeypatch.setitem(sys.modules, 'onnxruntime', None)                        # không có onnxruntime → không GPU
    assert not m.has_gpu()


@pytest.mark.ma_nguon
def test_va_dml_rapidocr_tra_dict_thuong(monkeypatch):
    """RapidOCR 3.10 đưa dml_ep_cfg cho onnxruntime dạng DictConfig → onnxruntime từ chối, lặng lẽ lùi về CPU (đo 11/11/2026: đó là lý do
    PR #140 tưởng DirectML không chạy). _va_dml_rapidocr thay ProviderConfig.dml_ep_cfg của bản RapidOCR ĐANG CÀI bằng dict thường chọn
    card mạnh nhất; RapidOCR khác cấu trúc thì để nguyên, không lỗi."""
    pytest.importorskip('onnxruntime', reason='máy chưa cài onnxruntime (requirements-cpu.txt hay bản GPU)')   # provider_config import nó
    pc = importlib.import_module('rapidocr.inference_engine.onnxruntime.provider_config')
    monkeypatch.setattr(pc.ProviderConfig, 'dml_ep_cfg', pc.ProviderConfig.dml_ep_cfg)   # trả lại hàm gốc sau test
    m = _toa_do_rieng()
    m._patch_dml_rapidocr()
    cfg = pc.ProviderConfig.dml_ep_cfg(None)
    assert type(cfg) is dict and cfg == {'performance_preference': 'high_performance', 'device_filter': 'gpu'}
    cfg['device_filter'] = 'npu'
    assert m.DML_CONFIG['device_filter'] == 'gpu'                              # mỗi lần một dict mới, sửa không lan
    monkeypatch.setitem(sys.modules, 'rapidocr.inference_engine.onnxruntime.provider_config', SimpleNamespace())
    m._patch_dml_rapidocr()                                                         # không có ProviderConfig: bỏ qua
