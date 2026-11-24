"""API phiếu kê thửa của trang Nhập đơn trên máy (routers/nhap_don_phieu.py, 24/11/2026): in phiếu trắng (HTML / Word / PDF, không cần đơn
đã lưu), đọc phiếu đã ghi bằng model OCR giả (tests/llm_gia.py), model lỗi / trả sai dạng → RapidOCR (khung chữ giả), tệp sai → câu tiếng
Việt. Không ghi gì vào dữ liệu. Ảnh, tên đều giả."""

import io
import json
from urllib.parse import unquote

import pytest
from docx import Document
from PIL import Image

from core import don_dang_ky as DD
from llm_gia import khong_llm, llm_gia  # noqa: F401 — fixture
from test_phieu_ke_thua import _khung_phieu

URL = '/api/nhap-don/phieu-ke-thua'


def _png():
    b = io.BytesIO()
    Image.new('RGB', (400, 300), 'white').save(b, format='PNG')
    return b.getvalue()


def _chup(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob('*'))


def test_in_phieu_trang(dia_ban_tam, may, monkeypatch):
    truoc = _chup(dia_ban_tam.DATA_ROOT)
    r = may.post(URL, json={'ho_ten': 'Trần Thị Thử', 'so_trang': 2})
    assert r.status_code == 200
    j = r.json()
    assert j['ten_file'] == 'Phieu_ke_thua_Trần_Thị_Thử.docx' and j['html'].count('class="to"') == 2
    assert 'TRẦN THỊ THỬ' in j['html'] and 'PHIẾU KÊ THỬA ĐẤT' in j['html']
    assert may.post(URL, json={}).json()['html'].count('class="to"') == 1                   # phiếu trắng: không tên, một trang
    assert may.post(URL, json={'so_trang': 11}).status_code == 422

    r = may.post(f'{URL}/word', json={'ho_ten': 'Trần Thị Thử'})
    assert r.status_code == 200 and r.headers['content-type'] == DD.MIME_DOCX
    assert unquote(r.headers['content-disposition'].split("''")[1]) == 'Phieu_ke_thua_Trần_Thị_Thử.docx'
    assert len(Document(io.BytesIO(r.content)).tables) == 1

    goi = []
    monkeypatch.setattr(DD, 'pdf_tu_html', lambda h, **k: goi.append(h) or b'%PDF-1.4 gia')
    r = may.post(f'{URL}/pdf', json={'so_trang': 3})
    assert r.status_code == 200 and r.content == b'%PDF-1.4 gia' and goi[0].count('class="to"') == 3
    assert unquote(r.headers['content-disposition'].split("''")[1]) == 'Phieu_ke_thua.pdf'
    assert _chup(dia_ban_tam.DATA_ROOT) == truoc                                          # không ghi gì


def test_doc_phieu_bang_model(dia_ban_tam, may, llm_gia):
    llm_gia.tra(json.dumps([{'stt': 1, 'to': '12', 'thua': '345', 'khong_chac': []}, {'stt': 2, 'to': '7', 'thua': '8', 'khong_chac': ['to']}]))
    r = may.post(f'{URL}/doc', files=[('tep', ('a.png', _png(), 'image/png')), ('tep', ('b.png', _png(), 'image/png'))])
    assert r.status_code == 200, r.text
    j = r.json()
    assert j['nguon'] == 'llm' and j['so_trang'] == 2 and j['canh_bao'] == []
    assert [(d['trang'], d['stt'], d['to'], d['thua'], d['nghi']) for d in j['dong']] == [
        (1, 1, '12', '345', []), (1, 2, '7', '8', ['to']), (2, 1, '12', '345', []), (2, 2, '7', '8', ['to'])]


@pytest.mark.parametrize('hong', ['loi', 'sai_dang'])
def test_model_loi_thi_rapidocr(dia_ban_tam, may, llm_gia, monkeypatch, hong):
    from ocr import toa_do
    llm_gia.tra_loi(503, 'all upstream accounts busy') if hong == 'loi' else llm_gia.tra('[{"stt": 1, "to": ')
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: True)
    monkeypatch.setattr(toa_do, 'khung_dong', lambda anh, *a, **k: _khung_phieu())
    r = may.post(f'{URL}/doc', files={'tep': ('a.png', _png(), 'image/png')})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j['nguon'] == 'rapidocr' and [(d['stt'], d['to'], d['thua']) for d in j['dong']] == [(1, '12', '345'), (2, '3', '12'), (4, '', '7')]
    assert 'RapidOCR' in j['canh_bao'][0] and 'upstream' not in r.text                    # câu không lộ lỗi nhà cung cấp


def test_doc_phieu_loi(dia_ban_tam, may, monkeypatch):
    from ocr import toa_do
    r = may.post(f'{URL}/doc', files={'tep': ('a.txt', b'khong phai anh', 'text/plain')})
    assert r.status_code == 415 and r.json()['ma'] == 'anh_khong_hop_le' and 'không phải ảnh' in r.json()['loi']
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: False)
    r = may.post(f'{URL}/doc', files={'tep': ('a.png', _png(), 'image/png')})
    assert r.status_code == 422 and 'gõ tay' in r.json()['loi']
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: True)
    monkeypatch.setattr(toa_do, 'khung_dong', lambda anh, *a, **k: (_ for _ in ()).throw(RuntimeError('onnx hỏng')))
    r = may.post(f'{URL}/doc', files={'tep': ('a.png', _png(), 'image/png')})
    assert r.status_code == 422 and 'onnx' not in r.text
