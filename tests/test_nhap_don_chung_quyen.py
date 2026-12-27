"""Trang Nhập đơn — trang chung quyền Mẫu số 15a (27/11/2026, ui/core/don_dang_ky.py _add_co_ownership_page): ô "Có chung quyền" của
form → đơn (mọi mẫu) in kèm trang 15a đã điền, khổ ngang, sau đơn và trước trang CCCD; không tick → đơn như cũ từng byte. Chỉ dữ liệu giả."""

import io
import sys
from datetime import date
from pathlib import Path

import pytest
from docx.enum.section import WD_ORIENT
from docx.oxml.ns import qn
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import don_dang_ky as DD  # noqa: E402
from core import nhap_don_form as F  # noqa: E402

NGAY = date(2026, 11, 27)
NGUOI = {'ho_ten': 'nguyễn văn thử', 'nam_sinh': '02/03/1970', 'loai_giay_to': 'CCCD', 'so_giay_to': '001070000001',
         'ngay_cap': '01/01/2021', 'noi_cap': 'Cục Cảnh sát QLHC về TTXH', 'dia_chi': 'Thôn An Đức, Xã Cẩm Lý'}


def _du(**kw):
    return {'kinh_gui': 'Ủy ban nhân dân xã Cẩm Lý', 'dia_danh': 'Cẩm Lý', 'ngay': NGAY, 'ho_ten': 'nguyễn văn thử', 'thua': '67',
            'to': '23', 'cac_thua': [{'thua': '67', 'to': '23'}], **kw}


def _jpeg():
    b = io.BytesIO()
    Image.new('RGB', (856, 540), 'gray').save(b, 'JPEG')
    return b.getvalue()


def _png():
    b = io.BytesIO()
    Image.new('RGBA', (300, 100), (0, 0, 0, 255)).save(b, 'PNG')
    return b.getvalue()


def _xml(doc):
    return doc.element.xml


def test_mau_15a_la_mau_trang():
    """Mẫu chép vào kho mã là mẫu trắng: tám dòng thành viên trống, dòng ký chưa điền."""
    from docx import Document
    m = Document(DD.co_ownership_template_path())
    bang = m.tables[0]
    assert [c.text for c in bang.rows[2].cells] == [f'({i})' for i in range(1, 9)]
    assert [r.cells[0].text for r in bang.rows[3:]] == [str(i) for i in range(1, 9)]
    assert all(not c.text.strip() for r in bang.rows[3:] for c in r.cells[1:])
    assert m.sections[0].orientation == WD_ORIENT.LANDSCAPE


@pytest.mark.parametrize('mau', ['dat_o', 'nn1', 'nnN'])
def test_khong_tick_don_nhu_cu(mau):
    """chung_quyen None (form không tick — nhap_don_form mặc định) → đơn y hệt khi không có khóa đó."""
    assert _xml(DD.create_form(mau, _du(chung_quyen=None))) == _xml(DD.create_form(mau, _du()))
    assert len(DD.create_form(mau, _du(chung_quyen=None)).sections) == (2 if mau == 'nnN' else 1)     # nnN: trang danh sách thửa khổ ngang


@pytest.mark.parametrize('mau', ['dat_o', 'nn1', 'nnN'])
def test_tick_them_trang_15a_kho_ngang(mau):
    doc = DD.create_form(mau, _du(chung_quyen=[NGUOI, {}, {**NGUOI, 'ho_ten': 'Trần Thị B', 'nam_sinh': '1975'}]))
    s = doc.sections
    assert len(s) == (3 if mau == 'nnN' else 2) and s[0].orientation != WD_ORIENT.LANDSCAPE and s[-1].page_width > s[-1].page_height
    bang = doc.tables[-2]                                   # bảng thành viên, rồi khối ký của trang 15a
    assert [c.text for c in bang.rows[3].cells] == ['1', 'NGUYỄN VĂN THỬ', '1970', 'CCCD', '001070000001', '01/01/2021',
                                                    'Cục Cảnh sát QLHC về TTXH', 'Thôn An Đức, Xã Cẩm Lý']
    assert [c.text for c in bang.rows[4].cells][:3] == ['2', 'TRẦN THỊ B', '1975']      # dòng trống bỏ qua
    assert len(bang.rows) == 3 + 8 and not any(c.text for c in bang.rows[5].cells[1:])  # còn dòng trống của mẫu để viết tay
    assert bang._tbl.tblPr.find(qn('w:tblBorders')) is not None and not bang._tbl.findall('.//' + qn('w:tcBorders'))
    chu = '\n'.join(p.text for p in doc.paragraphs)
    assert f'Sử dụng chung thửa đất: {DD.CHECK_MARK}; Sở hữu chung tài sản gắn liền với đất: □' in chu
    ky = doc.tables[-1].rows[0].cells[1].text
    assert ky.startswith('Cẩm Lý, ngày 27 tháng 11 năm 2026\nNgười sử dụng đất/Người kê khai')
    # đơn vẫn y nguyên trước trang 15a: phần đầu của thân trùng đơn không chung quyền
    goc = DD.create_form(mau, _du()).element.body
    than = doc.element.body
    for a, b in zip(list(goc)[:-1], list(than)[:len(goc) - 1]):
        assert a.tag == b.tag and ''.join(a.itertext()) == ''.join(b.itertext())


def test_tick_khong_nguoi_nao_in_mau_trong():
    doc = DD.create_form('nn1', _du(chung_quyen=[]))
    assert len(doc.sections) == 2
    assert all(not c.text for r in doc.tables[-2].rows[3:] for c in r.cells[1:])


def test_qua_tam_nguoi_them_dong():
    doc = DD.create_form('dat_o', _du(chung_quyen=[{**NGUOI, 'ho_ten': f'Người {i}'} for i in range(11)]))
    bang = doc.tables[-2]
    assert len(bang.rows) == 3 + 11
    assert [r.cells[0].text for r in bang.rows[3:]] == [str(i) for i in range(1, 12)]
    assert bang.rows[-1].cells[1].text == 'NGƯỜI 10'


def test_chu_ky_va_cccd_sau_trang_15a():
    """Chữ ký in ở khối ký của đơn và của trang 15a; trang CCCD sau trang 15a, lại khổ của đơn (không thêm ngắt trang thừa)."""
    doc = DD.create_form('dat_o', _du(chung_quyen=[NGUOI], chu_ky=_png(), anh_cccd=(_jpeg(), _jpeg())))
    s = doc.sections
    assert len(s) == 3 and s[1].page_width > s[1].page_height and s[2].page_width == s[0].page_width
    assert doc.tables[-1]._tbl.find('.//' + qn('w:drawing')) is not None                  # chữ ký trên trang 15a
    cuoi = list(doc.element.body)[-4:-1]
    assert not any(x.find('.//' + qn('w:br')) is not None for x in cuoi)
    assert sum(1 for x in cuoi if x.find('.//' + qn('w:drawing')) is not None) == 2


def test_html_to_ngang_va_gop_o_doc():
    doc = DD.create_form('nn1', _du(chung_quyen=[NGUOI], anh_cccd=(_jpeg(), _jpeg())))
    h = DD.form_html(doc)
    assert h.count('<div class="to') == 3 and h.count('<div class="to ngang" style="padding:10mm 10mm 10mm 20mm">') == 1
    assert h.index('ngang') < h.index('data:image/jpeg')                                 # trang CCCD sau trang 15a
    assert 'rowspan="2"' in h and 'Giấy tờ pháp nhân, nhân thân' in h
    assert '<table class="bang luoi">' in h


def test_html_don_mot_phan_khong_doi():
    h = DD.form_html(DD.create_form('dat_o', _du()))
    assert '<div class="to ' not in h and 'rowspan' not in h
    assert h.count('<div class="to">') == 1


def test_form_chung_quyen():
    than = F.DonForm(mau='nnN', du_lieu={'ho_ten': 'A', 'chung_quyen': [{'ho_ten': 'B\x07'}]})
    _, d = F.chuan_bi(than)
    assert d['chung_quyen'] == [{'ho_ten': 'B ', 'nam_sinh': '', 'loai_giay_to': '', 'so_giay_to': '', 'ngay_cap': '', 'noi_cap': '',
                                 'dia_chi': ''}]
    _, d = F.chuan_bi(F.DonForm(mau='dat_o', du_lieu={'ho_ten': 'A'}))
    assert d['chung_quyen'] is None
    with pytest.raises(F.LoiForm):
        F.chuan_bi(F.DonForm(mau='dat_o', du_lieu={'chung_quyen': [{'dia_chi': '{{X}}'}]}))


def test_thieu_mau_15a(monkeypatch, tmp_path):
    monkeypatch.setattr(DD, 'co_ownership_template_path', lambda: tmp_path / DD.CO_OWNERSHIP_TEMPLATE)
    with pytest.raises(ValueError, match='Thiếu mẫu Word "Mẫu số 15a'):
        DD.create_form('dat_o', _du(chung_quyen=[]))


def test_tran_so_nguoi_khop_trang():
    """Trần dòng thành viên của máy chủ = trần nút ＋ Thêm người của trang (don.ts); quá trần → LoiForm / 422 (cửa Rust nhường mọi thân có
    chung_quyen nên không có bản Rust của trần này)."""
    import re
    ts = (ROOT / 'ui' / 'web' / 'src' / 'components' / 'nhap_don' / 'don.ts').read_text(encoding='utf-8')
    assert int(re.search(r'export const SO_THANH_VIEN_TOI_DA = (\d+)', ts)[1]) == F.SO_THANH_VIEN_TOI_DA
    F.DonForm(mau='nn1', du_lieu={'chung_quyen': [{}] * F.SO_THANH_VIEN_TOI_DA})
    with pytest.raises(ValueError):
        F.DonForm(mau='nn1', du_lieu={'chung_quyen': [{}] * (F.SO_THANH_VIEN_TOI_DA + 1)})
