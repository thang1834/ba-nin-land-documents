"""API trang Nhập đơn đăng ký — danh sách kiểm 04 "Bổ sung sau soát" mục D (ND-01…ND-26, C-01…C-06); tương đương các test AppTest của
tests/test_nhap_don.py (test_trang_xem_truoc_in_don_va_don_moi, test_trang_chua_co_danh_sach_thon, test_trang_bao_loi_khi_thieu_mau).
Chỉ dữ liệu giả."""

import io
import json
from datetime import date
from urllib.parse import unquote

import pytest
from docx import Document

from core import don_dang_ky as DD

URL = '/api/nhap-don'


@pytest.fixture
def co_thon(dia_ban_tam):
    (dia_ban_tam.DIA_BAN_DIR / 'thon.json').write_text(json.dumps({'thon': ['An Đức', 'Chợ Sa']}, ensure_ascii=False), encoding='utf-8')
    return dia_ban_tam


def _don(mau='dat_o', **kw):
    return {'mau': mau, 'du_lieu': {'kinh_gui': 'Ủy ban nhân dân xã Thử', 'dia_danh': 'Thử', 'ngay': '2026-11-10',
                                    'ho_ten': 'nguyễn  văn thử', 'dia_chi': 'Thôn Chợ Sa, p, t', 'thua': '67', 'to': '23',
                                    'giay_to': ['CCCD', '', ''], **kw}}


def _anh_chup(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob('*'))


def test_mac_dinh_theo_dia_ban(co_thon, may):
    d = may.get(f'{URL}/mac-dinh').json()
    assert d['dia_chi_thon'] == ['Thôn An Đức, p, t', 'Thôn Chợ Sa, p, t'] and d['khac'] == 'Khác — gõ tay…'      # ND-17, ND-20
    assert d['giay_to_mac_dinh'] == ['CCCD', '', ''] and d['hom_nay'] == date.today().isoformat()                   # ND-15
    assert [m['ma'] for m in d['mau']] == ['dat_o', 'nn1', 'nnN'] and d['mau'][0]['nhan'] == 'Đất ở'
    assert [m for m, _ in d['loai_dat']['dat_o']][:2] == ['ONT', 'ODT'] and 'CLN' in {m for m, _ in d['loai_dat']['dat_o']}   # ND-18, #138
    assert d['loai_dat']['nn1'] == d['loai_dat']['nnN'] and len(d['loai_dat']['nn1']) > 3
    assert d['loai_dat_mac_dinh']['nn1'] == '' and d['thoi_han'] == ['Lâu dài', '50 năm'] and d['nguon_goc']
    assert d['kinh_gui'] == DD.kinh_gui_mac_dinh() and d['dia_danh'] == DD.dia_danh_mac_dinh()


def test_chua_co_thon(dia_ban_tam, may):
    assert may.get(f'{URL}/mac-dinh').json()['dia_chi_thon'] == []                                                 # ND-20


def test_xem_truoc_va_word_khong_ghi_gi(co_thon, may):
    """ND-01, ND-03, ND-05, ND-06, ND-10, ND-23, ND-24: HTML của html_don, tên in hoa, chữ gõ đã thoát, không file nào được ghi."""
    truoc = _anh_chup(co_thon.DATA_ROOT)
    r = may.post(f'{URL}/xem-truoc', json=_don(cccd='<b>x</b>'))
    assert r.status_code == 200
    d = r.json()
    assert d['ten_file'] == 'Don_nguyễn_văn_thử_To23_Thua67.docx'
    h = d['html']
    assert 'NGUYỄN VĂN THỬ' in h and 'Thôn Chợ Sa, p, t' in h and '&lt;b&gt;x&lt;/b&gt;' in h and '<b>x</b>' not in h
    assert '<title>Don_nguyễn_văn_thử_To23_Thua67</title>' in h and h.count('<div class="to">') == 1
    assert '@page { size: A4; margin: 0; }' in h and 'window.print()' not in h                                   # ND-22
    r = may.post(f'{URL}/word', json=_don())
    assert r.status_code == 200 and r.content[:2] == b'PK' and r.headers['cache-control'] == 'no-store'           # C-04
    assert unquote(r.headers['content-disposition'].split("utf-8''")[1]) == 'Don_nguyễn_văn_thử_To23_Thua67.docx'
    chu = [p.text for p in Document(io.BytesIO(r.content)).paragraphs]
    assert 'Kính gửi: Ủy ban nhân dân xã Thử' in chu                                                              # ND-08
    assert _anh_chup(co_thon.DATA_ROOT) == truoc


def test_nhieu_thua_hai_to_va_khac_go_tay(co_thon, may):
    thua = [{'thua': '1', 'to': '201', 'dia_chi': 'Thôn An Đức, p, t', 'dien_tich': '300', 'loai_dat': 'luc', 'thoi_han': '50 năm'},
            {'thua': '', 'to': ''}]
    d = may.post(f'{URL}/xem-truoc', json=_don('nnN', cac_thua=thua, thua='bỏ qua')).json()
    assert d['html'].count('<div class="to">') == 2 and 'LUC' in d['html'] and d['ten_file'] == 'Don_nguyễn_văn_thử_1_thua.docx'   # ND-09
    d = may.post(f'{URL}/xem-truoc', json=_don(dia_chi='Số 5, phường Thử, tỉnh Thử')).json()                        # Khác — gõ tay
    assert 'Số 5, phường Thử, tỉnh Thử' in d['html']
    d = may.post(f'{URL}/xem-truoc', json=_don(ho_ten='', thua='', giay_to=['', '', ''], ngay='')).json()            # ND-07
    assert DD.CHO_DAI in d['html'] and f'(1){DD.DONG_CHAM}' in d['html'] and d['ten_file'] == 'Don_dang_ky.docx'


def test_loai_dat_ghep_va_thoi_diem_ngay(co_thon, may):
    """PR #138: mã ghép 'odt + cln' → ODT+CLN; thời điểm kiểu Ngày tháng năm (ISO) → dd/mm/yyyy; ngày sai / ngoài 1900…hôm nay → 422."""
    d = may.post(f'{URL}/xem-truoc', json=_don(loai_dat='odt + cln', thoi_diem='bỏ', thoi_diem_ngay='1993-10-15')).json()
    assert 'Đất ở (ODT+CLN)' in d['html'] and '15/10/1993' in d['html'] and 'bỏ' not in d['html']
    d = may.post(f'{URL}/xem-truoc', json=_don(thoi_diem='trước 1980')).json()
    assert 'trước 1980' in d['html']
    for ngay in ('15/10/1993', '1899-12-31', '2999-01-01'):
        r = may.post(f'{URL}/xem-truoc', json=_don(thoi_diem_ngay=ngay))
        assert r.status_code == 422 and r.json()['truong'] == 'thoi_diem_ngay', ngay


def test_thieu_mau_va_mau_hong_422(co_thon, may, monkeypatch, tmp_path):
    """ND-12, A8: mẫu thiếu / không phải zip → 422 mau_loi đúng câu, không HTML."""
    monkeypatch.setattr(co_thon, 'WORD_DAT_O', tmp_path / 'khong_co.docx')
    r = may.post(f'{URL}/xem-truoc', json=_don())
    assert r.status_code == 422 and r.json()['ma'] == 'mau_loi'
    assert r.json()['loi'].startswith('Không điền được mẫu đơn:') and 'khong_co.docx' in r.json()['loi'] and 'html' not in r.json()
    hong = tmp_path / 'hong.docx'
    hong.write_bytes(b'khong phai zip')
    monkeypatch.setattr(co_thon, 'WORD_DAT_O', hong)
    for u in ('xem-truoc', 'word'):
        r = may.post(f'{URL}/{u}', json=_don())
        assert r.status_code == 422 and r.json()['ma'] == 'mau_loi' and 'BadZipFile' not in r.json()['loi'], u


def test_du_lieu_sai_422(co_thon, may):
    for than, truong in ((_don('khac'), 'mau'), (_don(ngay='10/11/2026'), 'ngay'), (_don(ho_ten='{{HO_TEN}}'), 'du_lieu')):
        r = may.post(f'{URL}/xem-truoc', json=than)
        assert r.status_code == 422 and r.json()['truong'] == truong, than
    r = may.post(f'{URL}/xem-truoc', json=_don(ho_ten='a' * 501))
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai'
    r = may.post(f'{URL}/xem-truoc', json=_don(ho_ten='nguyễn\x07 thử\x00'))                      # ký tự điều khiển (B22): bỏ, vẫn in
    assert r.status_code == 200 and 'NGUYỄN THỬ' in r.json()['html']
    # U+FFFE / U+FFFF (dán từ nơi khác): thành dấu cách, không thành "mẫu hỏng"; surrogate lẻ: Pydantic từ chối 422 du_lieu_sai
    # (trình duyệt lọc trước khi gửi — components/nhap_don/don.ts lamSach), không bao giờ ra 422 mau_loi
    than = json.dumps(_don(cccd='@@')).replace('"@@"', r'"1\ufffe2\uffff3"')
    r = may.post(f'{URL}/xem-truoc', content=than.encode(), headers={'Content-Type': 'application/json'})
    assert r.status_code == 200, r.json()
    assert '1 2 3' in r.json()['html']
    than = json.dumps(_don(cccd='@@')).replace('"@@"', r'"1\ud8002"')
    r = may.post(f'{URL}/xem-truoc', content=than.encode(), headers={'Content-Type': 'application/json'})
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai'


def test_ngu_canh_lech_409_va_cong(co_thon, may, may_khac, dv, monkeypatch):
    """ND-04: tab đang hiện địa bàn cũ không xem trước / tải được đơn — 409 ngu_canh_doi (SPA đặt lại các ô và báo). C-05, C-06."""
    co_thon.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=co_thon.DATA_ROOT)
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'})
    for u in ('xem-truoc', 'word'):
        r = may_khac.post(f'{URL}/{u}', json=_don())
        assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi', u
    d = may.get(f'{URL}/mac-dinh').json()
    assert d['dia_ban'] == 'bac_ninh/cam_ly' and d['dia_danh'] == DD.dia_danh_mac_dinh()
    co_thon.dat_dia_ban(None, root=co_thon.DATA_ROOT, root_mau=co_thon.MAU_ROOT)
    r = may.c.get(f'{URL}/mac-dinh')
    assert r.status_code == 409 and r.json()['ma'] == 'chua_co_dia_ban'                                           # C-05: không 500
    co_thon.dat_dia_ban('t/p', root=co_thon.DATA_ROOT, root_mau=co_thon.MAU_ROOT)
    monkeypatch.setattr(dv.kho, 'tren_kho', lambda: True)
    monkeypatch.setattr(dv.kho, 'trang_thai', lambda: {'che_do': 'drive', 'da_dang_nhap': False, 'dang_cho_dang_nhap': False})
    r = may.c.get(f'{URL}/mac-dinh')
    assert r.status_code == 401 and r.json()['ma'] == 'chua_dang_nhap_kho'                                          # C-06


def test_dang_chay_viec_van_dung_duoc(co_thon, may, dv, kich_ban):
    """ND-14: trang không ghi gì nên việc đang chạy không chặn."""
    dv.viec.chay('thu', 'Đọc bản đồ', kich_ban('ngu.py', 'import time\ntime.sleep(20)\n'), [], dia_ban='t/p')
    try:
        assert may.post(f'{URL}/xem-truoc', json=_don()).status_code == 200
    finally:
        dv.viec.runner.stop()
