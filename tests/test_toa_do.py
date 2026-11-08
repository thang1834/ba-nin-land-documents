"""Tọa độ thật của ô trên ảnh trang (08/11/2026, scripts/ocr/toa_do.py): khung dòng RapidOCR GIẢ (monkeypatch, không chạy model),
khớp giá trị ô theo loại cột, ghi vào JSON hồ sơ, Bước 4 ghi khung ở luồng nền, --toa-do, trang Rà soát vẽ khung đỏ.
Mọi tên người, số giấy tờ, mã GCN, địa chỉ ở đây đều là giả."""
import importlib
import json
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'ui'), str(Path(__file__).resolve().parents[1] / 'scripts')]
from conftest import load_script, pdf_gia  # noqa: E402
from core import image_viewer, images, ra_soat  # noqa: E402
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
        monkeypatch.setattr(m, 'co_rapidocr', lambda: True)
        monkeypatch.setattr(m, '_lay_engine', lambda luong=None: eng)
    return eng


def _png(path, w=100, h=140):
    from PIL import Image
    Image.new('RGB', (w, h), 'white').save(path)
    return path


def test_khung_dong_chuan_hoa_0_1(rapid_gia, tmp_path):
    """Hộp 4 điểm theo điểm ảnh → [text, x0, y0, x1, y1, conf] 0–1 làm tròn 4 chữ số, bỏ dòng điểm < 0,5, xếp từ trên xuống;
    nhận ảnh PIL / đường dẫn / bytes."""
    k = toa_do.khung_dong(_png(tmp_path / 'a.png', 200, 280))
    assert rapid_gia.goi == [(200, 280)] and len(k) == len(GCN1) - 1 and 'mo qua' not in [d[0] for d in k]
    assert k[0] == ['CONG HOA XA HOI CHU NGHIA VIET NAM', 0.27, 0.03, 0.73, 0.05, 0.94] and k[-1][0] == 'ZZ 99000001'
    assert toa_do.khung_dong((tmp_path / 'a.png').read_bytes()) == k and toa_do.khung_dong(str(tmp_path / 'a.png')) == k
    rapid_gia.dong = []
    assert toa_do.khung_dong(_png(tmp_path / 'b.png')) == []


def test_tim_khung_theo_loai_cot():
    """Khớp giá trị ô với dòng: số CCCD bỏ khoảng cách (dòng có nhãn CCCD), mã GCN, tờ / thửa từ riêng + bắt buộc nhãn, ngày viết số rời,
    diện tích dấu phẩy, tên bỏ dấu chịu sai 2 ký tự, mã loại đất theo tên; bề ngang thu về đoạn chữ khớp; không khớp → None."""
    b = toa_do.tim_khung('I', '012345678901', GCN1)
    assert b[1] == 0.26 and b[3] == 0.28 and 0.3 < b[0] < 0.4 and 0.45 < b[2] <= 0.5          # cuối dòng tên chủ
    h = toa_do.tim_khung('H', 'Nguyễn Văn Giả', GCN1)
    assert h[1] == 0.26 and 0.11 < h[0] < 0.14 and 0.25 < h[2] < 0.3                           # sau "Ong "
    assert toa_do.tim_khung('H', 'Lê Thị Hoài Giả', GCN1)[1] == 0.28                            # OCR rơi hai chữ "i"
    assert toa_do.tim_khung('H', 'Trần Văn Không Có', GCN1) is None
    t, u = toa_do.tim_khung('T', '50', GCN1), toa_do.tim_khung('U', '633', GCN1)
    assert t[1] == u[1] == 0.34 and u[0] < t[0] and t[2] <= 0.39                                # cùng dòng thửa / tờ, thửa đứng trước
    assert toa_do.tim_khung('U', '8', GCN1) is None                                              # "8" trong dòng ngày: không có nhãn thửa
    roi = [['a. Thura dt so; 633; to bn do s: 50,', 0.09, 0.34, 0.39, 0.36, 0.9]]                 # nhãn in rơi nguyên âm (OCR thật)
    assert toa_do.tim_khung('T', '50', roi)[1] == 0.34 and toa_do.tim_khung('U', '633', roi)[1] == 0.34
    assert toa_do.tim_khung('C', 'ZZ 99000001', GCN1) == [0.05, 0.855, 0.21, 0.88]
    assert toa_do.tim_khung('C', 'ZZ 99000002', GCN1) == [0.05, 0.855, 0.21, 0.88]              # sai 1 ký tự (mã ≥ 10)
    assert toa_do.tim_khung('C', 'ZY 99000002', GCN1) is None
    d = toa_do.tim_khung('D', date(2025, 4, 8), GCN1)
    assert d[1] == 0.61 and d[0] > 0.55 and toa_do.tim_khung('D', '2025-04-08', GCN1) == d and toa_do.tim_khung('D', '08/04/2025', GCN1) == d
    assert toa_do.tim_khung('D', '2025-04-09', GCN1) is None and toa_do.tim_khung('J', '2025', GCN1)[1] == 0.61
    assert toa_do.tim_khung('AA', 113.6, GCN1)[1] == 0.34 and toa_do.tim_khung('AA', '113,6', GCN1)[0] > 0.6
    assert toa_do.tim_khung('AA', 113, GCN1) is None and toa_do.tim_khung('AA', 'abc', GCN1) is None
    assert toa_do.tim_khung('Z', 'ONT', GCN1)[1] == 0.36 and toa_do.tim_khung('Z', 'LUC', GCN1) is None
    assert toa_do.tim_khung('X', 'thôn Mẫu, xã Thử Nghiệm, huyện Giả, tỉnh Ví Dụ', GCN1)[1] == 0.38      # ≥ 60 % từ (dài > 30)
    assert toa_do.tim_khung('H', '', GCN1) is None and toa_do.tim_khung('H', 'x', []) is None and toa_do.tim_khung('D', 'xx', GCN1) is None
    # thẻ: số ở khung riêng cạnh nhãn "Số / No." (+1 nhãn kề trái), giới tính đọc thành "N" vẫn nhận theo nhãn, nhưng "Nam" trong
    # "Việt Nam" không có nhãn → không
    assert toa_do.tim_khung('I', '012345678901', GT1) == [0.42, 0.37, 0.73, 0.44]
    assert toa_do.tim_khung('J', '1970-06-15', GT1) == [0.58, 0.56, 0.75, 0.61]
    k = toa_do.tim_khung('K', 'Nữ', GT1)
    assert k[1] == 0.61 and k[2] <= 0.53 and toa_do.tim_khung('K', 'Nam', GT1) == k
    assert toa_do.tim_khung('K', 'Nam', GCN1) is None and toa_do.tim_khung('H', 'Nguyễn Văn Giả', GT1)[1] == 0.5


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
    assert toa_do.thieu_khung(hs)
    goi = []

    def anh_cua(f, tr, goc):
        goi.append((f, tr, goc))
        rapid_gia.dong = GT1 if f == 't.pdf' else GCN1
        return _png(tmp_path / 'p.png')
    assert toa_do.gan_khung(hs, anh_cua) == 2 and goi == [('g.pdf', 1, 0), ('t.pdf', 1, 0)]     # trang 2 đã có khung (rỗng) không tính lại
    assert not toa_do.thieu_khung(hs) and hs['documents'][0]['pages'][0]['khung'] == GCN1_OK
    r = hs['rows'][0]['_fields_src']
    assert r['C']['bbox'] == [0.05, 0.855, 0.21, 0.88] and r['H']['bbox'][1] == 0.26 and r['T']['bbox'][1] == r['U']['bbox'][1] == 0.34
    assert r['E']['bbox'] is None                                          # trang 2 khung rỗng: bbox điểm ảnh cũ (Tesseract) bỏ
    assert r['I'] == {'file': 't.pdf', 'page': 1, 'bbox': [0.42, 0.37, 0.73, 0.44], 'conf': None, 'tu_khung': True}    # thẻ trước GCN
    assert r['J']['tu_khung'] and r['K']['file'] == 't.pdf' and 'M' not in r and 'O' not in r
    h2 = hs['rows'][1]['_fields_src']['H']
    assert h2['file'] == 'g.pdf' and h2['page'] == 1 and h2['tu_khung'] and h2['bbox'][1] == 0.28
    assert toa_do.gan_khung(hs, anh_cua) == 0                              # chạy lại: đủ khung, không dựng ảnh

    def loi(*_):
        raise OSError('hỏng')
    hs2 = {'documents': [{'file': 'g.pdf', 'loai': 'GCN', 'pages': [{'page': 1}]}],
           'rows': [{'_id': 'B#1', 'H': 'A', '_fields_src': {'H': {'file': 'g.pdf', 'page': 1, 'bbox': None}}}]}
    assert toa_do.gan_khung(hs2, loi) == 0 and 'khung' not in hs2['documents'][0]['pages'][0] and hs2['rows'][0]['_fields_src']['H']['bbox'] is None
    assert toa_do.thieu_khung(hs2) and not toa_do.thieu_khung({})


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
    that = toa_do.anh_trang_pdf
    monkeypatch.setattr(toa_do, 'anh_trang_pdf', lambda pdf, tr, goc_=0: (goc.append((Path(pdf).name, tr, goc_)), _png(tmp_path / 'p.png'))[1])
    assert toa_do.tinh_json(js) == 1 and goc == [('AA 1-GCN.pdf', 1, 90)]
    hs = json.loads(js.read_text(encoding='utf-8'))
    assert hs['rows'][0]['_fields_src']['C']['bbox'] == [0.05, 0.855, 0.21, 0.88] and hs['documents'][0]['pages'][0]['khung'] == GCN1_OK
    assert toa_do.tinh_json(js) == 0 and not js.with_suffix('.json.tmp').exists()
    im = that(d / 'AA 1-GCN.pdf', 1, 90, canh=300)                       # PDF giả 60×40 nằm ngang: xoay 90° → đứng, cạnh dài 300
    assert max(im.size) == 300 and im.height > im.width
    monkeypatch.undo()
    monkeypatch.setitem(sys.modules, 'rapidocr', None)
    assert toa_do.co_rapidocr() is False


def test_images_doc_khung_va_tinh_nen(rapid_gia, tmp_path, monkeypatch):
    """images.ho_so_khung_o: {ID: {cột: {'k', 'bbox'}}} chỉ hộp 0–1 hợp lệ; thieu_khung; tinh_toa_do_nen chạy toa_do.tinh_json ở luồng nền
    một lần cho mỗi (JSON, mtime), không có rapidocr → None."""
    js = tmp_path / 'x.json'
    js.write_text(json.dumps({'documents': [{'file': 'g.pdf', 'pages': [{'page': 1}]}],
                              'rows': [{'_id': 'A#1', '_fields_src': {'C': {'file': 'g.pdf', 'page': 1, 'bbox': [0.1, 0.2, 0.3, 0.4]},
                                                                      'E': {'file': 'g.pdf', 'page': 2, 'bbox': [10, 20, 30, 40]},
                                                                      'H': {'file': 'g.pdf', 'page': 1, 'bbox': None}}},
                                       {'_id': 'A#2', '_fields_src': {}}]}), encoding='utf-8')
    assert images.ho_so_khung_o(js) == {'A#1': {'C': {'k': 'g.pdf#1', 'bbox': [0.1, 0.2, 0.3, 0.4]}}, 'A#2': {}}
    assert images.thieu_khung(js) and not images.thieu_khung(tmp_path / 'khong.json') and images.ho_so_khung_o(b'hong') == {}
    goi = []
    monkeypatch.setattr(_td(), 'tinh_json', lambda p, luong=None, chi_thieu=True: goi.append(p))
    t = images.tinh_toa_do_nen(str(js), 1.0)
    t.join(5)
    assert goi == [str(js)] and images.tinh_toa_do_nen(str(js), 1.0) is None       # cùng mtime: không chạy lại
    assert images.tinh_toa_do_nen(str(js), 2.0).join(5) is None and len(goi) == 2
    monkeypatch.setattr(_td(), 'co_rapidocr', lambda: False)
    assert images.tinh_toa_do_nen(str(js), 3.0) is None and len(goi) == 2


def test_vi_tri_o_uu_tien_hop_that_va_khung_do(tmp_path):
    """ra_soat.vi_tri_o(…, khung=): ô có hộp thật → 'bbox' + k, y theo hộp (dòng văn bản giữ khi cùng trang, bỏ khi khác trang; hộp
    trang không có trong khung ảnh bỏ; ô trống bỏ); image_viewer vẽ khung đỏ #o, phóng vào hộp; không hộp → dải vàng như cũ."""
    trang = [('g.pdf#1', 'gcn', 'Ông Trần Văn Giả, CCCD: 0123 4567 8901' + chr(10) + 'AA 000001'), ('t.pdf#1', 'gt', 'Số / No.: 012345678901')]
    row = {'C': 'AA 000001', 'H': 'Trần Văn Giả', 'I': '012345678901', 'O': 'x', 'E': ''}
    khung = {'H': {'k': 'g.pdf#1', 'bbox': [0.1, 0.26, 0.3, 0.28]}, 'I': {'k': 't.pdf#1', 'bbox': [0.4, 0.37, 0.7, 0.44]},
             'O': {'k': 'g.pdf#2', 'bbox': [0, 0, 1, 1]}, 'E': {'k': 'g.pdf#1', 'bbox': [0, 0, 1, 1]}}
    vt = ra_soat.vi_tri_o(row, trang, {'O': 'g.pdf#1'}, khung)
    assert vt['H'] == {'k': 'g.pdf#1', 'y': 0.27, 'dong': 'Ông Trần Văn Giả, CCCD: 0123 4567 8901', 'bbox': [0.1, 0.26, 0.3, 0.28]}
    assert vt['I'] == {'k': 't.pdf#1', 'y': 0.405, 'bbox': [0.4, 0.37, 0.7, 0.44]}        # văn bản tìm thấy ở GCN → hộp ở thẻ: bỏ dòng
    assert vt['O'] == {'k': 'g.pdf#1'} and 'E' not in vt and vt['C'] == ra_soat.vi_tri_o(row, trang)['C']
    jpeg = images.thumb_bytes(_png(tmp_path / 'a.png'), max_side=30)
    co = image_viewer.render([{'label': 'GCN 1/1', 'kind': 'gcn', 'k': 'g.pdf#1', 'jpeg': jpeg, 'text': ''}], 'd/b', 'A#1', vi_tri=vt)
    assert '"bbox": [0.1, 0.26, 0.3, 0.28]' in co and '<div id="o"></div>' in co and '#o{' in co and 'b:v.bbox' in co
    assert 'Array.isArray(v.bbox)' in co and 'Math.max(b[2]-b[0]+.1,.35)' in co and 'khung đỏ; dải vàng = ước lượng' in co


def test_buoc4_ghi_khung_o_luong_nen_va_toa_do_phien(rapid_gia, tmp_path, monkeypatch, capsys):
    """Bước 4: có rapidocr → process_ho_so tính khung mỗi trang ở luồng nền (ảnh tạm xoay theo rotation) và ghi khung + bbox vào JSON;
    không có → JSON không có 'khung'. --toa-do (toa_do_phien): tính cho JSON còn thiếu của phiên, bỏ qua hồ sơ đủ, thiếu thư viện → dừng.
    --phan-tich-lai giữ khung và tính lại bbox cho dòng mới không cần model."""
    b4 = load_script('4_ocr_processor')
    nguon = tmp_path / 'nguon' / 'HS1'
    pdf_gia(nguon / 'HS1 - GCN.pdf', pages=1)
    e = ingest.ManifestEntry(ten_file='HS1 - GCN.pdf', duong_dan='HS1/HS1 - GCN.pdf', ma_ho_so='HS1', loai='GCN', trang_thai='ok', sha256='x')
    text = 'Ông Nguyễn Văn Giả, CCCD: 0123 4567 8901' + chr(10) + 'a. Thửa đất số: 633; tờ bản đồ số: 50,' + chr(10) + 'ZZ 99000001'
    monkeypatch.setattr(b4.extract, 'read_pdf', lambda pdf, tam, **kw: [b4.extract.PageRead(
        file=Path(pdf).name, page=1, image=str(_png(Path(tam) / 'p1.png', 100, 140)), width=100, height=140, engine='fake', status='ok',
        text=text, rotation=90)])
    b4.process_ho_so('HS1', {'GCN': [e], 'GT': []}, tmp_path / 'nguon', tmp_path / 'a', False, 'llm')
    hs = json.loads(next((tmp_path / 'a' / 'ho_so').glob('*/*.json')).read_text(encoding='utf-8'))
    assert rapid_gia.goi == [(140, 100)]                                                  # ảnh đã xoay 90° như khung ảnh hiển thị
    assert hs['documents'][0]['pages'][0]['khung'] == GCN1_OK and hs['rows'][0]['_fields_src']['C']['bbox'] == [0.05, 0.855, 0.21, 0.88]
    assert hs['rows'][0]['_fields_src']['H']['bbox'][1] == 0.26 and hs['rows'][0]['_fields_src']['T']['bbox'][1] == 0.34
    # không có thư viện: không có khung, bbox None như trước (vá đúng module Bước 4 đang dùng)
    monkeypatch.setattr(b4.toa_do, 'co_rapidocr', lambda: False)
    b4.process_ho_so('HS1', {'GCN': [e], 'GT': []}, tmp_path / 'nguon', tmp_path / 'b', False, 'llm')
    hs2 = json.loads(next((tmp_path / 'b' / 'ho_so').glob('*/*.json')).read_text(encoding='utf-8'))
    assert 'khung' not in hs2['documents'][0]['pages'][0] and hs2['rows'][0]['_fields_src']['C']['bbox'] is None
    with pytest.raises(SystemExit, match='rapidocr'):
        b4.toa_do_phien(tmp_path / 'b')
    # --toa-do: hồ sơ b thiếu khung → tính (ảnh từ PDF bản sao cạnh JSON), hồ sơ a đủ → bỏ qua
    monkeypatch.setattr(b4.toa_do, 'co_rapidocr', lambda: True)
    monkeypatch.setattr(b4.toa_do, 'anh_trang_pdf', lambda pdf, tr, goc=0: _png(tmp_path / 'p.png'))
    assert b4.toa_do_phien(tmp_path / 'b') == (1, 0, {}) and b4.toa_do_phien(tmp_path / 'a') == (0, 1, {})
    hs2 = json.loads(next((tmp_path / 'b' / 'ho_so').glob('*/*.json')).read_text(encoding='utf-8'))
    assert hs2['rows'][0]['_fields_src']['C']['bbox'] == [0.05, 0.855, 0.21, 0.88]
    out = capsys.readouterr().out
    assert 'Tính tọa độ ô trên ảnh cho 1 hồ sơ' in out and '1 hồ sơ đã tính, 0 hồ sơ đã có sẵn' in out and '0 hồ sơ đã tính, 1 hồ sơ đã có sẵn' in out
    # phân tích lại: giữ khung, tính lại bbox cho dòng mới mà không gọi model
    monkeypatch.setattr(b4.toa_do, '_lay_engine', lambda luong=None: (_ for _ in ()).throw(AssertionError('không được gọi model')))
    (tmp_path / 'a' / 'manifest.json').write_text(json.dumps({'files': [], 'don_vi': 'X'}), encoding='utf-8')
    b4.reparse_batch(tmp_path / 'a')
    hs = json.loads(next((tmp_path / 'a' / 'ho_so').glob('*/*.json')).read_text(encoding='utf-8'))
    assert hs['documents'][0]['pages'][0]['khung'] == GCN1_OK and hs['rows'][0]['_fields_src']['C']['bbox'] == [0.05, 0.855, 0.21, 0.88]
