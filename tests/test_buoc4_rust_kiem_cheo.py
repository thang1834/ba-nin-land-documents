"""Kiểm chéo 24/11/2026 cầu nối Bước 4 bản Rust (scripts/buoc4_rust.py): dòng của `_doc_ho_so` bản Python dùng chung dict nguồn
(_fields_src H / C / D / E / T / U / AA) giữa các dòng và với GCN; --phan-tich-lai gọi gan_khung ngay trên các dòng đó nên bản Python ghi
'bbox' lên chính dict dùng chung (dòng sau đè hộp dòng trước, GCN nhận hộp). Bản Rust tính từng dòng riêng → cầu nối phải ghi lại như bản
Python. Đầu vào lạ của tim_khung so với module đã dựng (bỏ qua khi chưa dựng). Dữ liệu giả."""

import copy
import datetime
import importlib
import json
import unicodedata

import pytest

import buoc4_rust as B
from ocr import extract, toa_do

B4 = importlib.import_module('4_ocr_processor')
PY_GAN = getattr(toa_do._assign_cells, '__wrapped__', toa_do._assign_cells)
PY_DOC = getattr(B4._read_dossier, '__wrapped__', B4._read_dossier)


class KhongChac(Exception):
    pass


class PanicException(BaseException):
    pass


class RustGia:
    """Mô hình bản Rust của _gan_o: mỗi dòng tính riêng trên bản sao (không có dict dùng chung), cùng quy tắc bản Python."""
    KhongChac = KhongChac
    PanicException = PanicException

    def __init__(self):
        self.goi = 0

    def buoc4_gan_o(self, rows, trang, cot_bo):
        self.goi += 1
        tr = dict(trang)
        ra = []
        for r in rows:
            x = copy.deepcopy(r)
            PY_GAN([x], tr, set(cot_bo))
            ra.append(x['_fields_src'])
        return ra

    def buoc4_doc_ho_so(self, *a):
        self.goi += 1
        raise AssertionError('phân tích lại không được gọi bản Rust')


KHUNG = [['Ông Nguyễn Văn An, sinh năm 1960', 0.1, 0.10, 0.6, 0.12, 0.9],
         ['Bà Nguyễn Thị Bình, sinh năm 1962', 0.1, 0.13, 0.7, 0.15, 0.9],
         ['Số phát hành: AB 123456', 0.5, 0.02, 0.9, 0.04, 0.9],
         ['Thửa đất số: 12; tờ bản đồ số: 5', 0.1, 0.30, 0.8, 0.32, 0.9],
         ['Diện tích: 1.234,5 m²', 0.1, 0.33, 0.5, 0.35, 0.9]]
TRANG = {('g.pdf', 2): ('GCN', KHUNG), ('t.pdf', 1): ('GT', [['Họ và tên: NGUYỄN VĂN AN', 0.1, 0.2, 0.6, 0.25, 0.9]])}


def _ho_so(llm=False):
    """(dòng, GCN) như --phan-tich-lai: src chủ, số phát hành, thửa dùng chung giữa dòng và với GCN; T / U một dict."""
    s_chu = {'file': 'g.pdf', 'page': 2, 'bbox': None, 'conf': 90}
    if llm:
        s_chu['hop'] = 'llm'
    s_c = {'file': 'g.pdf', 'page': 2, 'bbox': [0, 0, 1, 1], 'conf': 80}
    s_thua = {'file': 'g.pdf', 'page': 2, 'bbox': None, 'conf': None}
    s_dt = {'file': 'g.pdf', 'page': 9, 'bbox': [0.1, 0.1, 0.2, 2], 'conf': None}       # trang chưa có khung, hộp hỏng → None
    cert = {'chu': [{'src': s_chu}], 'so_phat_hanh': [{'src': s_c}], 'thua': [{'so_to': {'src': s_thua}, 'dien_tich': {'src': s_dt}}]}
    rows = []
    for ten in ('Nguyễn Văn An', 'Nguyễn Thị Bình'):          # một dict nguồn H cho hai giá trị H (hai dòng của cùng chủ GCN)
        rows.append({'C': 'AB 123456', 'H': ten, 'I': '012345678901', 'K': 'Nam', 'T': '5', 'U': '12', 'AA': 1234.5, 'B': 'x',
                     '_id': 'A#1', '_fields_src': {'H': s_chu, 'C': s_c, 'T': s_thua, 'U': s_thua, 'AA': s_dt,
                                                   'L': {'file': 't.pdf', 'page': 1, 'bbox': None, 'tu_khung': True}}})
    return rows, cert


def _json(x):
    return json.dumps(extract.to_jsonable(x), ensure_ascii=False, sort_keys=False)


@pytest.mark.parametrize('llm', [False, True])
def test_dict_nguon_dung_chung_ghi_nhu_python(llm):
    py = _ho_so(llm)
    PY_GAN(py[0], TRANG, toa_do.NOT_FOUND_COLUMNS)
    rs = _ho_so(llm)
    gia = RustGia()
    B.wrap_assign_cells(PY_GAN, m=gia, mode='1')(rs[0], TRANG, toa_do.NOT_FOUND_COLUMNS)
    assert gia.goi == 1
    assert _json(rs) == _json(py)                              # cả dòng lẫn GCN (dict dùng chung) như bản Python
    assert rs[0][0]['_fields_src']['H'] is rs[0][1]['_fields_src']['H'] is rs[1]['chu'][0]['src']
    if not llm:                                               # bản Python: hộp H của dòng đầu là của dòng sau (đè)
        assert py[0][0]['_fields_src']['H']['bbox'] == toa_do.find_frame('H', 'Nguyễn Thị Bình', KHUNG)


def test_dem_lech_khong_bao_nham_khi_dung_chung():
    B.DIFFS.clear()
    rows, _ = _ho_so()
    B.wrap_assign_cells(PY_GAN, m=RustGia(), mode='so')(rows, TRANG, toa_do.NOT_FOUND_COLUMNS)
    assert not B.DIFFS
    goc, _ = _ho_so()
    PY_GAN(goc, TRANG, toa_do.NOT_FOUND_COLUMNS)
    assert _json(rows) == _json(goc)                          # chế độ so trả đúng bản Python


def test_hai_dong_chung_mot_fields_src_nhuong_python():
    rows, _ = _ho_so()
    rows[1]['_fields_src'] = rows[0]['_fields_src']
    py = copy.deepcopy(rows)
    PY_GAN(py, TRANG, toa_do.NOT_FOUND_COLUMNS)
    gia = RustGia()
    B.wrap_assign_cells(PY_GAN, m=gia, mode='1')(rows, TRANG, toa_do.NOT_FOUND_COLUMNS)
    assert gia.goi == 0 and _json(rows) == _json(py)


def test_phan_tich_lai_doc_truong_bang_python():
    goi = []

    def f(*a):
        goi.append(a)
        return 'py'
    gia = RustGia()
    assert B.wrap_read(f, m=gia, mode='1')('A', [], {}, 1, False) == 'py'
    assert B.wrap_read(f, m=gia, mode='1')('A', [], {}, 1, report_merge=False) == 'py'
    assert gia.goi == 0 and len(goi) == 2
    with pytest.raises(AssertionError):                        # lượt OCR (bao_gop) vẫn gọi bản Rust
        B.wrap_read(f, m=gia, mode='1')('A', [], {}, 1, True)


def test_doc_ho_so_python_dung_chung_dict_nguon():
    """Điều kiện của lỗi trên: bản Python thật trả dòng dùng chung dict nguồn với GCN (nếu đổi thì bỏ được nhánh nhường ở wrap_read)."""
    pages = [extract.PageRead(file='g.pdf', page=1, image='', status='ok', engine='llm',
                              text='GIẤY CHỨNG NHẬN\nSố phát hành: AB 123456\nÔng: NGUYỄN VĂN AN, sinh năm 1960\n'
                                   'Thửa đất số: 12, tờ bản đồ số: 5\nDiện tích: 100 m2')]
    _, _, cert, rows, _ = PY_DOC('A', [('GCN', 'g.pdf', pages)], {'GCN': ['g.pdf'], 'GT': [], '_gt_pages': 0}, 1, False)
    ids = {id(s) for r in rows for s in r['_fields_src'].values() if isinstance(s, dict)}
    cert_ids = {id(x.get('src')) for k in ('so_phat_hanh', 'chu') for x in cert[k] if isinstance(x, dict)}
    assert ids & cert_ids


# ---------------------------------------------------------------- module đã dựng
@pytest.fixture(scope='module')
def M():
    import test_buoc4_rust as T
    tep = T._tep_module()
    import loi_rust
    mod = loi_rust.load(tep) if tep else None
    if mod is None or not hasattr(mod, 'buoc4_gan_o'):
        pytest.skip('chưa dựng module banin_loi có Bước 4 (cargo build --release -p banin_loi_py)')
    return mod


@pytest.mark.parametrize('llm', [False, True])
def test_module_dict_dung_chung(M, llm):
    py = _ho_so(llm)
    PY_GAN(py[0], TRANG, toa_do.NOT_FOUND_COLUMNS)
    rs = _ho_so(llm)
    B.wrap_assign_cells(PY_GAN, m=M, mode='1')(rs[0], TRANG, toa_do.NOT_FOUND_COLUMNS)
    assert _json(rs) == _json(py)


LA = [('H', unicodedata.normalize('NFD', 'Nguyễn Văn An'), KHUNG), ('AA', '1_000', [['dien tich 1000 m2', 0.1, 0.1, 0.5, 0.2, 0.9]]),
      ('AA', 'inf', KHUNG), ('AA', '1e-05', [['0,00001', 0.1, 0.1, 0.5, 0.2, 0.9]]), ('AA', 1e300, KHUNG), ('AA', -0.0, [['0 m', 0.0, 0.0, 0.1, 0.1, 0.9]]),
      ('D', '٢٠١٩-03-05', [['ngày 05 tháng 03 năm 2019', 0.1, 0.1, 0.9, 0.2, 0.9]]), ('J', 1960, KHUNG), ('J', datetime.date(1962, 1, 1), KHUNG),
      ('J', datetime.datetime(1962, 1, 1), KHUNG), ('I', '012345678909', [['So: 0123 4567 8901', -0.2, -0.1, 1.3, 0.05, 0.9]]),
      ('I', '0123456789012', [['01234567890', 0.1, 0.1, 0.2, 0.2, 0.9]]), ('H', 'Nguyễn Văn An', []), ('H', 0, KHUNG), ('H', False, KHUNG),
      ('K', 'Nữ', [['Giới tính / Sex: N', 0.1, 0.1, 0.4, 0.2, 0.9], ['Giới tính / Sex: N', 0.1, 0.1, 0.4, 0.2, 0.9]]),
      ('U', '12', [KHUNG[3], KHUNG[3]]), ('C', '---', [['- x', 0.1, 0.1, 0.2, 0.2, 0.9]]), ('L', 'a\x1cb', [['a b', 0.1, 0.1, 0.2, 0.2, 0.9]]),
      ('AA', 1234.5, [['Diện tích: 1.234,5 m²', 0.03125, 0.33, 0.09375, 0.35, 0.9]]), ('T', 10 ** 20, KHUNG)]


@pytest.mark.parametrize('cot,v,khung', LA)
def test_module_tim_khung_dau_vao_la(M, cot, v, khung):
    try:
        mong = ('ok', toa_do.find_frame(cot, v, khung))
    except Exception as e:  # noqa: BLE001 — bản Python ném lỗi: bản Rust phải nhường (bên gọi chạy lại bản Python, nhận đúng lỗi)
        mong = ('loi', type(e))
    try:
        kq = ('ok', M.buoc4_tim_khung(cot, v, khung))
    except (M.KhongChac, TypeError):
        return
    assert mong[0] == 'ok' and repr(kq[1]) == repr(mong[1])
