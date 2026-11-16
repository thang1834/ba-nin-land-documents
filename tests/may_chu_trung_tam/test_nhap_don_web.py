"""Trang Nhập đơn trên bản web (GĐ9-3): máy chủ trung tâm dựng xem trước / Word / PDF của đơn và Thông báo kết quả đăng ký từ ô form,
dựng đơn để lưu (mã hồ sơ, thôn, PDF) — mã chung core/don_dang_ky + core/nhap_don_form, Kính gửi / địa danh / mã xã theo địa bàn trong
CSDL, quyền theo địa bàn, lỗi câu tiếng Việt, trả lời no-store. Tên, số đều là dữ liệu giả."""

import base64
import io
import re
import zipfile

import pytest

from trung_tam import mo_hinh as M
from trung_tam.routers import nhap_don as ND

PDF_GIA = b'%PDF-1.4 gia'


@pytest.fixture
def dia_ban(phien):
    db = M.DiaBan(ma='tinh_t/xa_q', ten_tinh='Tỉnh Thử', ten_xa='Quế Thử', ma_xa='99999',
                  cau_hinh={'dia_chi_2_cap': {'xa_moi': 'Xã Quế Thử', 'tinh_moi': 'Tỉnh Thử'}})
    phien.add(db)
    phien.flush()
    phien.add_all([M.Thon(dia_ban_id=db.id, ten='Một', thu_tu=1), M.Thon(dia_ban_id=db.id, ten='Hai', thu_tu=2)])
    phien.commit()
    return db


@pytest.fixture
def nv(vao, dia_ban):
    return vao('nv@gmail.com', quyen={dia_ban.id: 'sua'}, thiet_bi={'ten': 'Trình duyệt', 'loai': 'khac'})


@pytest.fixture
def xem(vao, dia_ban):
    return vao('xem@gmail.com', quyen={dia_ban.id: 'xem'}, thiet_bi={'ten': 'Trình duyệt', 'loai': 'khac'})


@pytest.fixture
def pdf_gia(monkeypatch):
    """Trình duyệt giả: nhận HTML, trả PDF giả (test không chạy Chromium / Edge)."""
    DD = ND.loi()[0]
    da_goi = []
    monkeypatch.setattr(DD, 'tim_trinh_duyet', lambda: '/trinh/duyet')
    monkeypatch.setattr(DD, 'pdf_tu_html', lambda h, *a, **k: da_goi.append(h) or PDF_GIA)
    return da_goi


def _url(db, duoi):
    return f'/api/v1/dia-ban/{db.id}/nhap-don/{duoi}'


def _don(mau='dat_o', giay='don', **du_lieu):
    d = {'ho_ten': 'Nguyễn Văn Thử', 'nam_sinh': '1970', 'cccd': '001070000001', 'thua': '67', 'to': '23',
         'dia_chi_thua': 'Thôn Hai, Xã Quế Thử, Tỉnh Thử', 'dien_tich': '300', 'loai_dat': 'ONT', 'thoi_diem': '1993', **du_lieu}
    return {'mau': mau, 'du_lieu': d, 'giay': giay}


# ------------------------------------------------------------------------------------------------------------ danh sách chọn
def test_mac_dinh_theo_dia_ban(may_khach, xem, dia_ban):
    r = may_khach.get(_url(dia_ban, 'mac-dinh'), headers=xem, params={'thon': 'hai'})
    assert r.status_code == 200 and 'no-store' in r.headers['cache-control']
    j = r.json()
    assert [m['ma'] for m in j['mau']] == ['dat_o', 'nn1', 'nnN'] and j['dien_thoai'] is False
    assert j['dia_chi_thon'] == ['Thôn Một, Xã Quế Thử, Tỉnh Thử', 'Thôn Hai, Xã Quế Thử, Tỉnh Thử']
    assert j['dia_chi_mac_dinh'] == 'Thôn Hai, Xã Quế Thử, Tỉnh Thử'
    assert j['loai_dat_mac_dinh']['dat_o'] == 'ONT'                          # cấp "Xã" của xã mới → đất ở nông thôn
    assert any(ma == 'LUC' for ma, _ in j['loai_dat']['nn1'])
    assert 'Lâu dài' in j['thoi_han'] and j['giay_to_mac_dinh'] == ['CCCD', '', '']


def test_khong_quyen_va_dia_ban_la(may_khach, vao, dia_ban):
    la = vao('la@gmail.com', thiet_bi={'ten': 'Trình duyệt', 'loai': 'khac'})
    assert may_khach.get(_url(dia_ban, 'mac-dinh'), headers=la).status_code == 403
    assert may_khach.post(_url(dia_ban, 'xem-truoc'), headers=la, json=_don()).status_code == 403
    assert may_khach.post(f'/api/v1/dia-ban/{dia_ban.id + 999}/nhap-don/xem-truoc', headers=la, json=_don()).status_code == 404
    assert may_khach.post(_url(dia_ban, 'xem-truoc'), json=_don()).status_code == 401


# ------------------------------------------------------------------------------------------------------------ xem trước / Word
def test_xem_truoc_don_theo_dia_ban_va_thoat_chu(may_khach, xem, dia_ban):
    r = may_khach.post(_url(dia_ban, 'xem-truoc'), headers=xem, json=_don(ho_ten='<b>Lê Thử</b>'))
    assert r.status_code == 200, r.text
    assert 'no-store' in r.headers['cache-control']
    j = r.json()
    assert j['ten_file'].endswith('.docx')
    h = j['html']
    chu = re.sub('<[^>]+>', '', h)
    assert 'Kính gửi: Ủy ban nhân dân xã Quế Thử' in chu and 'Quế Thử, ngày' in chu   # Kính gửi + địa danh theo địa bàn trong CSDL
    assert '<b>LÊ THỬ</b>' not in h and '&lt;B&gt;LÊ THỬ&lt;/B&gt;' in h     # chữ gõ đã thoát


def test_xem_truoc_thong_bao(may_khach, xem, dia_ban):
    than = {**_don(giay='tb'), 'tb': {'so': '12', 'ngay': '2026-11-16', 'ngay_dk': '15/11/2026'}}
    r = may_khach.post(_url(dia_ban, 'xem-truoc'), headers=xem, json=than)
    assert r.status_code == 200, r.text
    h = r.json()['html']
    assert 'THÔNG BÁO' in h and 'XÃ QUẾ THỬ' in h and '12/TB-ĐKĐĐ' in h and 'Times New Roman' in h


@pytest.mark.parametrize('than, truong', [
    ({'mau': 'la', 'du_lieu': {}}, 'mau'),
    (_don(ho_ten='{{HO_TEN}}'), 'du_lieu'),
    (_don(thoi_diem_ngay='2026-13-01'), 'thoi_diem_ngay'),
    ({**_don(giay='tb'), 'tb': {'ngay': 'hôm nay'}}, 'tb.ngay'),
])
def test_o_sai_422(may_khach, xem, dia_ban, than, truong):
    r = may_khach.post(_url(dia_ban, 'xem-truoc'), headers=xem, json=than)
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai' and r.json()['truong'] == truong


def test_than_qua_dai_422(may_khach, xem, dia_ban):
    r = may_khach.post(_url(dia_ban, 'xem-truoc'), headers=xem, json=_don(ho_ten='A' * 501))
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai'
    assert 'Traceback' not in r.text and 'pydantic' not in r.text.lower()


def test_word_nhieu_thua(may_khach, xem, dia_ban):
    than = _don(mau='nnN', cac_thua=[{'thua': str(i), 'to': '5', 'dien_tich': '500', 'loai_dat': 'LUC'} for i in range(1, 4)])
    r = may_khach.post(_url(dia_ban, 'word'), headers=xem, json=than)
    assert r.status_code == 200, r.text
    assert r.headers['content-type'].startswith('application/vnd.openxmlformats') and "filename*=utf-8''" in r.headers['content-disposition']
    xml = zipfile.ZipFile(io.BytesIO(r.content)).read('word/document.xml').decode('utf-8')
    assert 'NGUYỄN VĂN THỬ' in xml and 'Ủy ban nhân dân xã Quế Thử' in xml and '{{' not in xml


def test_mau_hong_422_khong_lo_loi(may_khach, xem, dia_ban, monkeypatch):
    DD = ND.loi()[0]
    monkeypatch.setattr(DD, 'tao_don', lambda *a, **k: (_ for _ in ()).throw(KeyError('word/document.xml')))
    r = may_khach.post(_url(dia_ban, 'xem-truoc'), headers=xem, json=_don())
    assert r.status_code == 422 and r.json()['ma'] == 'mau_loi' and 'KeyError' not in r.text


# ------------------------------------------------------------------------------------------------------------ PDF
def test_pdf_trinh_duyet_gia(may_khach, xem, dia_ban, pdf_gia):
    r = may_khach.post(_url(dia_ban, 'pdf'), headers=xem, json=_don())
    assert r.status_code == 200 and r.content == PDF_GIA and r.headers['content-type'] == 'application/pdf'
    assert '.pdf' in r.headers['content-disposition'] and 'no-store' in r.headers['cache-control']
    assert 'Ủy ban nhân dân xã Quế Thử' in pdf_gia[0]


def test_pdf_thieu_trinh_duyet_503(may_khach, xem, dia_ban, monkeypatch):
    monkeypatch.setattr(ND.loi()[0], 'tim_trinh_duyet', lambda: None)
    r = may_khach.post(_url(dia_ban, 'pdf'), headers=xem, json=_don())
    assert r.status_code == 503 and r.json()['ma'] == 'thieu_trinh_duyet'


def test_pdf_loi_trinh_duyet_422(may_khach, xem, dia_ban, monkeypatch):
    DD = ND.loi()[0]
    monkeypatch.setattr(DD, 'tim_trinh_duyet', lambda: '/trinh/duyet')

    def hong(_h, *a, **k):
        raise DD.LoiPdf('Trình duyệt tạo PDF quá 90 giây — thử lại')
    monkeypatch.setattr(DD, 'pdf_tu_html', hong)
    r = may_khach.post(_url(dia_ban, 'pdf'), headers=xem, json=_don())
    assert r.status_code == 422 and r.json() == {'loi': 'Trình duyệt tạo PDF quá 90 giây — thử lại', 'ma': 'loi_pdf'}


def test_pdf_that_mot_trang(may_khach, xem, dia_ban):
    """Trình duyệt thật của máy (Edge trên Windows, Chromium trên máy chủ Linux): đơn đất ở một thửa ra đúng một trang A4."""
    if not ND.loi()[0].tim_trinh_duyet():
        pytest.skip('máy không có Edge / Chrome / Chromium')
    from pypdf import PdfReader
    r = may_khach.post(_url(dia_ban, 'pdf'), headers=xem, json=_don())
    assert r.status_code == 200, r.text
    assert len(PdfReader(io.BytesIO(r.content)).pages) == 1


# ------------------------------------------------------------------------------------------------------------ dựng đơn để lưu
def test_dung_don_chi_kiem_ma_va_thon_theo_dia_chi(may_khach, nv, dia_ban):
    r = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(), 'chi_kiem': True})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j['ma'] == 'CHUACOGIAY_99999_23_67' and j['thon'] == 'Hai' and j['thon_ds'] == ['Một', 'Hai']
    assert any('Chưa có chữ ký' in c for c in j['canh_bao']) and any('Chưa có ảnh CCCD' in c for c in j['canh_bao'])


def test_dung_don_pdf_va_ky_bu(may_khach, nv, dia_ban, pdf_gia):
    from PIL import Image
    b = io.BytesIO()
    anh = Image.new('RGB', (600, 200), 'white')
    anh.paste((0, 0, 0), (50, 90, 550, 110))                                  # một nét ngang = chữ ký giả
    anh.save(b, 'PNG')
    r = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv,
                       json={**_don(), 'thon': 'một', 'ngay': '2026-11-10', 'chu_ky': base64.b64encode(b.getvalue()).decode()})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j['thon'] == 'Một' and j['mau'] == 'dat_o' and j['ho_ten'] == 'Nguyễn Văn Thử' and j['so_thua'] == 1
    assert base64.b64decode(j['tep']['don']) == PDF_GIA and j['tep']['chu_ky'] and j['tep']['cccd'] is None
    assert not any('Chưa có chữ ký' in c for c in j['canh_bao'])
    assert 'ngày 10 tháng 11 năm 2026' in re.sub('<[^>]+>', '', pdf_gia[0])                        # ký bù giữ ngày lưu đơn


@pytest.mark.parametrize('sua, thon, cau', [
    ({'ma_xa': None}, '', 'chưa khai mã xã'),
    ({}, 'Ba', 'không có trong danh sách thôn'),
])
def test_dung_don_thieu_422(may_khach, nv, dia_ban, phien, sua, thon, cau):
    for k, v in sua.items():
        setattr(dia_ban, k, v)
    phien.commit()
    r = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(), 'thon': thon, 'chi_kiem': True})
    assert r.status_code == 422 and cau in r.json()['loi']


def test_dung_don_can_quyen_sua(may_khach, xem, dia_ban):
    assert may_khach.post(_url(dia_ban, 'dung-don'), headers=xem, json={**_don(), 'chi_kiem': True}).status_code == 403


def test_dung_don_chu_ky_hong(may_khach, nv, dia_ban):
    r = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(), 'chu_ky': 'khong-phai-base64!'})
    assert r.status_code == 422 and r.json()['ma'] == 'anh_hong'


# ------------------------------------------------------------------------------------------------------------ CSP bản web
def test_csp_web_cho_dung_script_ban_xem_truoc():
    """Bản xem trước nằm trong khung srcdoc của trang /lam-viec/ nên chịu CSP_WEB: băm SCRIPT_XEM_TRUOC phải khớp đúng script nội tuyến
    html_don dựng (cả hai biến thể tu_in) — sửa script mà quên băm thì trên web bản xem trước mất tự co / lật trang / In."""
    import hashlib

    from trung_tam import bao_mat
    DD = ND.loi()[0]
    doc = DD.tao_don('dat_o', {'kinh_gui': 'Ủy ban nhân dân xã Thử', 'dia_danh': 'Thử'})
    bam = set()
    for tu_in in (False, True):
        for phong in (None, 'Times New Roman'):
            for s in re.findall(r'<script>(.*?)</script>', DD.html_don(doc, 't', tu_in=tu_in, phong=phong), re.S):
                bam.add("'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'")
    assert bam == set(bao_mat.SCRIPT_XEM_TRUOC)
    assert all(b in bao_mat.CSP_WEB for b in bam) and "'unsafe-inline'" not in bao_mat.CSP_WEB.split('script-src', 1)[1].split(';')[0]
