"""Trang Nhập đơn — 27/11/2026, người dùng: trang DANH SÁCH CÁC THỬA ĐẤT của đơn nhiều thửa khổ ngang (ui/core/don_dang_ky._landscape_parcel_table:
phần riêng, bảng giãn hết bề ngang, cột theo nội dung), Thời hạn thêm "50 năm", Nguồn gốc thêm "-/-". Chỉ dữ liệu giả."""

import io
import sys
from datetime import date
from pathlib import Path

from docx.oxml.ns import qn
from docx.shared import Mm
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import don_dang_ky as DD  # noqa: E402
from ocr import validate  # noqa: E402

THUA = [{'thua': str(i), 'to': '12', 'dia_chi': 'Thôn Hố Trúc, Xã Cẩm Lý', 'dien_tich': '1436,3', 'loai_dat': 'LUC', 'thoi_han': '50 năm',
         'nguon_goc': '-/-'} for i in range(1, 4)]


def _du(**kw):
    return {'kinh_gui': 'Ủy ban nhân dân xã Cẩm Lý', 'dia_danh': 'Cẩm Lý', 'ngay': date(2026, 11, 27), 'ho_ten': 'nguyễn văn thử',
            'cac_thua': THUA, **kw}


def _jpeg():
    b = io.BytesIO()
    Image.new('RGB', (856, 540), 'gray').save(b, 'JPEG')
    return b.getvalue()


def _ngang(s):
    return s.page_width > s.page_height


def test_goi_y_thoi_han_nguon_goc():
    assert DD.TERM_OPTIONS == ('Lâu dài', '50 năm', '-/-')
    assert DD.ORIGIN_OPTIONS == (*validate.NGUON_GOC_DANH_SACH, '-/-')
    assert '-/-' not in validate.NGUON_GOC_DANH_SACH                      # danh sách kiểm của BIEU 01 không đổi
    chu = [p.text for p in DD.create_form('nn1', _du(thoi_han='50 năm', nguon_goc='-/-')).paragraphs]
    assert any(x.endswith('(8): 50 năm') for x in chu) and 'e) Nguồn gốc sử dụng đất (9): -/-.' in chu


def test_trang_danh_sach_kho_ngang():
    doc = DD.create_form('nnN', _du())
    don, ds = doc.sections
    goc = DD.create_form('nn1', _du()).sections[0]
    assert (don.page_width, don.page_height, don.left_margin) == (goc.page_width, goc.page_height, goc.left_margin)   # trang đơn như cũ
    assert _ngang(ds) and (ds.page_width, ds.page_height) == (don.page_height, don.page_width)                     # cùng giấy, xoay ngang
    assert all(abs(x - Mm(DD.LANDSCAPE_MARGIN_MM)) < Mm(0.1) for x in (ds.left_margin, ds.right_margin, ds.top_margin, ds.bottom_margin))   # twip
    body = list(doc.element.body)
    tieu_de = next(i for i, e in enumerate(body) if ''.join(e.itertext()).startswith('DANH SÁCH CÁC THỬA'))
    ngat = body[tieu_de - 1]
    assert ngat.find(f'{qn("w:pPr")}/{qn("w:sectPr")}') is not None              # đoạn ngắt trang cũ thành chỗ ngắt phần
    assert not [b for b in ngat.iter(qn('w:br')) if b.get(qn('w:type')) == 'page'] and not ''.join(ngat.itertext()).strip()
    bang = doc.tables[-1]
    rong = [int(c.w) for c in bang._tbl.tblGrid.gridCol_lst]
    dung = ds.page_width - ds.left_margin - ds.right_margin
    assert abs(sum(rong) - dung) < Mm(0.5) and rong[0] < rong[1] < rong[3] and rong[3] < rong[7]           # giãn hết bề ngang, cột theo nội dung
    assert bang.rows[0].cells[0].text == 'Số thứ tự' and '\n' not in ''.join(c.text for c in bang.rows[0].cells)
    assert [c.text for c in bang.rows[2].cells] == ['1', '1', '12', 'Thôn Hố Trúc, Xã Cẩm Lý', '1436,3', 'LUC', '50 năm', '-/-']
    assert bang._tbl.tblPr.find(qn('w:tblLayout')).get(qn('w:type')) == 'fixed'


def test_cccd_va_15a_sau_trang_ngang():
    doc = DD.create_form('nnN', _du(anh_cccd=(_jpeg(), _jpeg())))
    s = doc.sections
    assert [_ngang(x) for x in s] == [False, True, False] and s[2].page_width == s[0].page_width
    doc = DD.create_form('nnN', _du(anh_cccd=(_jpeg(), _jpeg()), chung_quyen=[{'ho_ten': 'B'}]))
    assert [_ngang(x) for x in doc.sections] == [False, True, True, False]
    assert not any(b.get(qn('w:type')) == 'page' for b in doc.element.body[-4:][0].iter(qn('w:br')))


def test_mot_thua_khong_doi():
    assert len(DD.create_form('dat_o', _du()).sections) == 1 and len(DD.create_form('nn1', _du()).sections) == 1


def test_html_to_ngang():
    h = DD.form_html(DD.create_form('nnN', _du()))
    assert h.count('<div class="to">') == 1 and h.count('<div class="to ngang"') == 1
    assert h.index('<div class="to ngang"') < h.index('DANH SÁCH CÁC THỬA')
    assert '<td>Số thứ tự</td>' not in h and 'Số thứ tự' in h
