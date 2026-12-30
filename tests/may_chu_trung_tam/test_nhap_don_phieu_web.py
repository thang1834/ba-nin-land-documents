"""Phiếu kê thửa trên bản web (trung_tam/routers/nhap_don_phieu.py, 24/11/2026): in phiếu trắng (quyền xem), đọc phiếu đã ghi (quyền sửa)
bằng RapidOCR trước (khung chữ giả), ô không chắc mới hỏi model OCR giả (tests/llm_gia.py — 27/11/2026), máy không có RapidOCR thì model
cả trang, tệp sai → câu tiếng Việt, trả lời no-store. Dữ liệu giả."""

import io
import json

import pytest
from PIL import Image

from trung_tam import mo_hinh as M

from llm_gia import khong_llm, llm_gia  # noqa: F401 — fixture
from test_phieu_ke_thua import _khung_phieu

from .gia_lap import b64

pytestmark = pytest.mark.chi_python('model OCR giả / RapidOCR giả cài bằng monkeypatch trong tiến trình')


@pytest.fixture
def dia_ban(phien):
    db = M.Locality(ma='tinh_t/xa_p', ten_tinh='Tỉnh Thử', ten_xa='Phú Thử', ma_xa='99998')
    phien.add(db)
    phien.commit()
    return db


@pytest.fixture
def nv(vao, dia_ban):
    return vao('nv@gmail.com', quyen={dia_ban.id: 'sua'}, thiet_bi={'ten': 'Trình duyệt', 'loai': 'khac'})


@pytest.fixture
def xem(vao, dia_ban):
    return vao('xem@gmail.com', quyen={dia_ban.id: 'xem'}, thiet_bi={'ten': 'Trình duyệt', 'loai': 'khac'})


def _url(db, duoi=''):
    return f'/api/v1/dia-ban/{db.id}/nhap-don/phieu-ke-thua{duoi}'


def _png():
    b = io.BytesIO()
    Image.new('RGB', (400, 300), 'white').save(b, format='PNG')
    return b.getvalue()


def test_in_phieu(may_khach, xem, dia_ban, gia_lap, vao):
    r = may_khach.post(_url(dia_ban), headers=xem, json={'ho_ten': 'Lê Văn Thử', 'so_trang': 2})
    assert r.status_code == 200 and 'no-store' in r.headers['cache-control']
    assert r.json()['html'].count('class="to"') == 2 and 'LÊ VĂN THỬ' in r.json()['html']
    r = may_khach.post(_url(dia_ban), headers=xem, json={})                # không gửi so_trang: một tờ hai mặt (28/11/2026)
    assert r.status_code == 200 and r.json()['html'].count('class="to"') == 2
    r = may_khach.post(_url(dia_ban, '/word'), headers=xem, json={})
    assert r.status_code == 200 and r.content[:2] == b'PK' and 'Phieu_ke_thua.docx' in r.headers['content-disposition']
    gia_lap.dat('find_browser', co=True)
    gia_lap.dat('pdf_from_html', pdf=b64(b'%PDF-1.4 gia'))
    r = may_khach.post(_url(dia_ban, '/pdf'), headers=xem, json={'so_trang': 1})
    assert r.status_code == 200 and r.content == b'%PDF-1.4 gia'
    assert 'PHIẾU KÊ THỬA ĐẤT' in gia_lap.cac_lan('pdf_from_html', lambda b: b.decode('utf-8'))[0]
    la = vao('la@gmail.com', thiet_bi={'ten': 'Trình duyệt', 'loai': 'khac'})
    assert may_khach.post(_url(dia_ban), headers=la, json={}).status_code == 403
    assert may_khach.post(_url(dia_ban), json={}).status_code == 401


def test_doc_phieu(may_khach, nv, xem, dia_ban, llm_gia, monkeypatch, phien):
    llm_gia.tra(json.dumps([{'stt': 3, 'to': '21', 'thua': '9', 'khong_chac': []}]))
    tep = {'tep': ('phieu.png', _png(), 'image/png')}
    assert may_khach.post(_url(dia_ban, '/doc'), headers=xem, files=tep).status_code == 403          # đọc phiếu: quyền sửa
    r = may_khach.post(_url(dia_ban, '/doc'), headers=nv, files=tep)
    assert r.status_code == 200 and 'no-store' in r.headers['cache-control']
    assert r.json() == {'dong': [{'trang': 1, 'stt': 3, 'to': '21', 'thua': '9', 'nghi': []}], 'nguon': 'llm', 'canh_bao': [], 'so_trang': 1}

    from ocr import toa_do                       # RapidOCR trước: dòng không chắc hỏi model, model lỗi thì giữ RapidOCR (ô vẫn tô)
    llm_gia.tra_loi(401)
    monkeypatch.setattr(toa_do, 'has_rapidocr', lambda: True)
    monkeypatch.setattr(toa_do, 'row_frames', lambda anh, *a, **k: _khung_phieu())
    lan = len(llm_gia.lan)
    j = may_khach.post(_url(dia_ban, '/doc'), headers=nv, files=tep).json()
    assert j['nguon'] == 'rapidocr' and [(d['stt'], d['to'], d['thua']) for d in j['dong']] == [(1, '12', '345'), (2, '3', '12'), (4, '', '7')]
    assert len(llm_gia.lan) == lan + 1 and [d['nghi'] for d in j['dong']] == [[], ['to'], ['to']] and j['canh_bao']

    r = may_khach.post(_url(dia_ban, '/doc'), headers=nv, files={'tep': ('a.txt', b'chu', 'text/plain')})
    assert r.status_code == 415 and r.json()['ma'] == 'anh_khong_hop_le'
    nk = phien.query(M.AuditLog.sau).filter(M.AuditLog.doi_tuong == 'phieu_ke_thua', M.AuditLog.hanh_dong == 'doc').order_by(M.AuditLog.id).all()
    assert [x[0] for x in nk] == [{'so_trang': 1, 'so_dong': 1}, {'so_trang': 1, 'so_dong': 3}]       # mỗi lượt đọc được một dòng nhật ký
