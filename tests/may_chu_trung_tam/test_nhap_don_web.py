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

from .gia_lap import b64

PDF_GIA = b'%PDF-1.4 gia'


@pytest.fixture
def dia_ban(phien):
    db = M.Locality(ma='tinh_t/xa_q', ten_tinh='Tỉnh Thử', ten_xa='Quế Thử', ma_xa='99999',
                  cau_hinh={'dia_chi_2_cap': {'xa_moi': 'Xã Quế Thử', 'tinh_moi': 'Tỉnh Thử'}})
    phien.add(db)
    phien.flush()
    phien.add_all([M.Hamlet(dia_ban_id=db.id, ten='Một', thu_tu=1), M.Hamlet(dia_ban_id=db.id, ten='Hai', thu_tu=2)])
    phien.commit()
    return db


@pytest.fixture
def nv(vao, dia_ban):
    return vao('nv@gmail.com', quyen={dia_ban.id: 'sua'}, thiet_bi={'ten': 'Trình duyệt', 'loai': 'khac'})


@pytest.fixture
def xem(vao, dia_ban):
    return vao('xem@gmail.com', quyen={dia_ban.id: 'xem'}, thiet_bi={'ten': 'Trình duyệt', 'loai': 'khac'})


@pytest.fixture
def pdf_gia(gia_lap):
    """Trình duyệt giả: nhận HTML, trả PDF giả (test không chạy Chromium / Edge) → các HTML đã nhận."""
    gia_lap.dat('find_browser', co=True)
    gia_lap.dat('pdf_from_html', pdf=b64(PDF_GIA))
    return gia_lap.cac_lan('pdf_from_html', lambda b: b.decode('utf-8'))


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
    assert r.headers['content-type'].startswith('application/vnd.openxmlformats') and "filename*=UTF-8''" in r.headers['content-disposition']
    xml = zipfile.ZipFile(io.BytesIO(r.content)).read('word/document.xml').decode('utf-8')
    assert 'NGUYỄN VĂN THỬ' in xml and 'Ủy ban nhân dân xã Quế Thử' in xml and '{{' not in xml


def test_chung_quyen_kem_trang_15a(may_khach, xem, dia_ban):
    """Ô "Có chung quyền" (27/11/2026): du_lieu.chung_quyen → xem trước có tờ khổ ngang Mẫu số 15a đã điền, Word có phần khổ ngang."""
    than = _don(chung_quyen=[{'ho_ten': 'Trần Thị Thử', 'nam_sinh': '1975', 'loai_giay_to': 'CCCD', 'so_giay_to': '001075000002'}])
    r = may_khach.post(_url(dia_ban, 'xem-truoc'), headers=xem, json=than)
    assert r.status_code == 200, r.text
    h = r.json()['html']
    assert h.count('<div class="to ngang"') == 1 and 'TRẦN THỊ THỬ' in h and '001075000002' in h and 'Quế Thử, ngày' in h
    r = may_khach.post(_url(dia_ban, 'word'), headers=xem, json=than)
    xml = zipfile.ZipFile(io.BytesIO(r.content)).read('word/document.xml').decode('utf-8')
    assert 'w:orient="landscape"' in xml and 'TRẦN THỊ THỬ' in xml
    r = may_khach.post(_url(dia_ban, 'xem-truoc'), headers=xem, json=_don(chung_quyen=[{'ho_ten': 'x' * 501}]))
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai'


@pytest.mark.chi_python('monkeypatch create_form cho hỏng')
def test_mau_hong_422_khong_lo_loi(may_khach, xem, dia_ban, monkeypatch):
    DD = ND.error()[0]
    monkeypatch.setattr(DD, 'create_form', lambda *a, **k: (_ for _ in ()).throw(KeyError('word/document.xml')))
    r = may_khach.post(_url(dia_ban, 'xem-truoc'), headers=xem, json=_don())
    assert r.status_code == 422 and r.json()['ma'] == 'mau_loi' and 'KeyError' not in r.text


# ------------------------------------------------------------------------------------------------------------ PDF
def test_pdf_trinh_duyet_gia(may_khach, xem, dia_ban, pdf_gia):
    r = may_khach.post(_url(dia_ban, 'pdf'), headers=xem, json=_don())
    assert r.status_code == 200 and r.content == PDF_GIA and r.headers['content-type'] == 'application/pdf'
    assert '.pdf' in r.headers['content-disposition'] and 'no-store' in r.headers['cache-control']
    assert 'Ủy ban nhân dân xã Quế Thử' in pdf_gia[0]


def test_pdf_thieu_trinh_duyet_503(may_khach, xem, dia_ban, gia_lap):
    gia_lap.dat('find_browser', co=False)
    r = may_khach.post(_url(dia_ban, 'pdf'), headers=xem, json=_don())
    assert r.status_code == 503 and r.json()['ma'] == 'thieu_trinh_duyet'


def test_pdf_loi_trinh_duyet_422(may_khach, xem, dia_ban, gia_lap):
    gia_lap.dat('find_browser', co=True)
    gia_lap.dat('pdf_from_html', loi='Trình duyệt tạo PDF quá 90 giây — thử lại')
    r = may_khach.post(_url(dia_ban, 'pdf'), headers=xem, json=_don())
    assert r.status_code == 422 and r.json() == {'loi': 'Trình duyệt tạo PDF quá 90 giây — thử lại', 'ma': 'loi_pdf'}


def test_pdf_that_mot_trang(may_khach, xem, dia_ban):
    """Trình duyệt thật của máy (Edge trên Windows, Chromium trên máy chủ Linux): đơn đất ở một thửa ra đúng một trang A4."""
    if not ND.error()[0].find_browser():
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
    form_html dựng (cả hai biến thể tu_in) — sửa script mà quên băm thì trên web bản xem trước mất tự co / lật trang / In."""
    import hashlib

    from trung_tam import bao_mat
    DD = ND.error()[0]
    doc = DD.create_form('dat_o', {'kinh_gui': 'Ủy ban nhân dân xã Thử', 'dia_danh': 'Thử'})
    bam = set()
    for tu_in in (False, True):
        for phong in (None, 'Times New Roman'):
            for s in re.findall(r'<script>(.*?)</script>', DD.form_html(doc, 't', auto_print=tu_in, font=phong), re.S):
                bam.add("'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'")
    assert bam == set(bao_mat.SCRIPT_VIEW_BEFORE)
    assert all(b in bao_mat.CSP_WEB for b in bam) and "'unsafe-inline'" not in bao_mat.CSP_WEB.split('script-src', 1)[1].split(';')[0]


# ------------------------------------------------------------------------------------------------------------ ảnh CCCD + chữ ký trên web
# Ảnh tổng hợp (PIL), số / tên bịa; cắt thẻ + đọc thẻ giả (không chạy OpenCV / RapidOCR) như tests/api/test_api_nhap_don.py.
SO_GIA, TEN_GIA = '001234567890', 'Nguyễn Văn Thử'


def _anh(kieu='PNG', co=(856, 540)):
    from PIL import Image
    b = io.BytesIO()
    Image.new('RGB', co, (230, 230, 240)).save(b, kieu)
    return b.getvalue()


def _chu_ky():
    from PIL import Image, ImageDraw
    k = Image.new('RGBA', (600, 200), (0, 0, 0, 0))
    ImageDraw.Draw(k).line([(40, 150), (300, 40), (560, 160)], fill=(0, 0, 0, 255), width=8)
    b = io.BytesIO()
    k.save(b, 'PNG')
    return b.getvalue()


@pytest.fixture
def kho(app_thu, goc_may_chu):
    from trung_tam.kho_tep import FileStore
    k = FileStore(goc_may_chu / 'kho_tep')
    app_thu.state.file_store = k
    return k


@pytest.fixture
def the_gia(gia_lap):
    """scan_card / read_cccd giả → danh sách lần cắt thẻ (đếm xử lý)."""
    gia_lap.dat('scan_card', anh=b64(_anh('JPEG')), cat=True, canh_bao=[])
    gia_lap.dat('read_cccd', so=SO_GIA, ho_ten=TEN_GIA, ngay_sinh='15/10/1980', gioi_tinh='Nam', dia_chi='Thôn 1', nguon='qr')
    return gia_lap.cac_lan('scan_card')


def _nap(kh, h, db, don_id, loai, du_lieu, ten='a.png'):
    return kh.post(_url(db, 'anh'), headers=h, data={'don_id': don_id, 'loai': loai}, files={'tep': (ten, du_lieu, 'image/png')})


def test_phien_anh_tu_file_xu_ly_mot_lan_va_dien_thoai_thay(may_khach, nv, dia_ban, kho, the_gia, goc_may_chu):
    p = may_khach.post(_url(dia_ban, 'phien'), headers=nv, json={})
    assert p.status_code == 200, p.text
    p = p.json()
    assert p['id'].isdigit() and p['anh'] == {} and p['dang_mo'] and not p['co_cccd']
    r = _nap(may_khach, nv, dia_ban, p['id'], 'truoc', _anh())
    assert r.status_code == 200, r.text
    t = r.json()
    assert t['anh']['truoc']['cat'] is True and t['cccd'] == {'so': SO_GIA, 'ho_ten': TEN_GIA, 'ngay_sinh': '15/10/1980', 'nguon': 'qr'}
    assert t['co_cccd'] and not t['du'] and t['rev'] > p['rev'] and len(the_gia) == 1
    # hỏi lại: không xử lý lại; điện thoại thấy kết quả (khuôn GET /api/don của 8510)
    h = may_khach.get(_url(dia_ban, 'phien'), headers=nv, params={'id': p['id']}).json()
    assert h['anh'] == t['anh'] and len(the_gia) == 1
    dt = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv).json()
    assert dt['id'] == int(p['id']) and dt['anh']['truoc']['cat'] is True and dt['cccd']['so'] == SO_GIA
    # ảnh đã xử lý nằm cạnh kho tệp, không trong kho tệp
    assert (goc_may_chu / 'don_web' / '_don' / f'{int(p["id"]):016x}' / 'truoc.jpg').is_file()


@pytest.mark.chi_python('nghe từng câu SQL của máy chủ, monkeypatch FormStore.ensure')
def test_xu_ly_khoa_hang_don_truoc_khong_khoa_python(may_khach, nv, dia_ban, kho, the_gia, ket_noi, monkeypatch):
    """20/11/2026 máy chủ treo: _process_images giữ khóa Python theo đơn rồi chờ khóa hàng don_mo, còn nap_anh giữ khóa hàng (+ khóa sự kiện chung)
    rồi chờ khóa Python → kẹt chéo PostgreSQL không thấy, hết kết nối. Nay _process_images khóa HÀNG đơn trong CSDL trước mọi việc xử lý ảnh
    (cùng thứ tự với lối ghi đơn), không còn khóa Python."""
    from sqlalchemy import event
    assert not hasattr(ND, '_khoa') and not hasattr(ND, '_KHOA_DON')
    p = may_khach.post(_url(dia_ban, 'phien'), headers=nv, json={}).json()
    assert _nap(may_khach, nv, dia_ban, p['id'], 'truoc', _anh()).status_code == 200
    thu_tu = []

    def ghi_cau(conn, cursor, cau, *a):
        if 'FOR UPDATE' in cau and 'FROM don_mo' in cau:
            thu_tu.append('khoa_hang')

    FormStore = ND.TN.mod('don').FormStore
    ensure = FormStore.ensure
    monkeypatch.setattr(FormStore, 'ensure', lambda self, kid: thu_tu.append('xu_ly') or ensure(self, kid))
    event.listen(ket_noi, 'before_cursor_execute', ghi_cau)
    try:
        h = may_khach.get(_url(dia_ban, 'phien'), headers=nv, params={'id': p['id']})
    finally:
        event.remove(ket_noi, 'before_cursor_execute', ghi_cau)
    assert h.status_code == 200, h.text
    assert thu_tu[:2] == ['khoa_hang', 'xu_ly']
    assert h.json()['anh']['truoc']['cat'] is True and len(the_gia) == 1          # hỏi lại vẫn không xử lý lại


def test_dien_thoai_gui_anh_trang_hoi_thi_xu_ly(may_khach, nv, dia_ban, kho, the_gia):
    p = may_khach.post(_url(dia_ban, 'phien'), headers=nv, json={}).json()
    r = may_khach.post(f'/api/v1/don-mo/{p["id"]}/anh', headers=nv, data={'loai': 'sau'}, files={'anh': ('s.jpg', _anh('JPEG'), 'image/jpeg')})
    assert r.status_code == 200 and r.json()['anh']['sau']['cat'] is False           # chưa ai xử lý
    h = may_khach.get(_url(dia_ban, 'phien'), headers=nv, params={'id': p['id']}).json()
    assert h['anh']['sau']['cat'] is True and len(the_gia) == 1
    # điện thoại gỡ ảnh → phiên gỡ theo
    assert may_khach.delete(f'/api/v1/don-mo/{p["id"]}/anh/sau', headers=nv).status_code == 200
    assert may_khach.get(_url(dia_ban, 'phien'), headers=nv, params={'id': p['id']}).json()['anh'] == {}


def test_trang_chup_dien_thoai_doi_ma_ghep_roi_chup_va_ky(may_khach, nv, dia_ban, kho, the_gia):
    """Trang Chụp CCCD + ký của bản web (18/11/2026): máy tính mở đơn, tạo mã ghép trang 'chup' → liên kết /lam-viec/chup?ghep=; điện
    thoại (camera thường) đổi mã lấy phiên web của cùng người, đọc đơn đang mở, gửi ảnh vào đó qua nhap-don/anh → máy chủ xử lý ngay,
    máy tính thấy kết quả. Máy tính mở đơn mới → điện thoại đọc lại thấy đơn mới."""
    p = may_khach.post(_url(dia_ban, 'phien'), headers=nv, json={}).json()
    q = may_khach.post('/api/v1/ma-ghep', headers=nv, json={'dia_ban_id': dia_ban.id, 'goc': 'https://may.chu.thu', 'trang': 'chup'}).json()
    assert q['lien_ket'] == f'https://may.chu.thu/lam-viec/chup?ghep={q["ma"]}'
    d = may_khach.post('/api/v1/dang-nhap/ma-ghep', json={'ma': q['ma'], 'thiet_bi': {'ten': 'Trình duyệt · Android', 'loai': 'web'}})
    assert d.status_code == 200 and d.json()['dia_ban_id'] == dia_ban.id
    dt = {'Authorization': f'Bearer {d.json()["phien"]}'}
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=dt).json()['id'] == int(p['id'])
    r = _nap(may_khach, dt, dia_ban, p['id'], 'truoc', _anh('JPEG'), 't.jpg')
    assert r.status_code == 200 and r.json()['anh']['truoc']['cat'] is True and r.json()['cccd']['ho_ten'] == TEN_GIA
    r = _nap(may_khach, dt, dia_ban, p['id'], 'chu_ky', _chu_ky(), 'chu_ky.png')
    assert r.status_code == 200 and 'chu_ky' in r.json()['anh']
    h = may_khach.get(_url(dia_ban, 'phien'), headers=nv, params={'id': p['id']}).json()
    assert set(h['anh']) == {'truoc', 'chu_ky'} and len(the_gia) == 1
    moi = may_khach.post(_url(dia_ban, 'phien'), headers=nv, json={}).json()
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=dt).json() == {'id': int(moi['id']), 'rev': moi['rev'], 'anh': {},
                                                                                       'cccd': {'so': '', 'ho_ten': '', 'nguon': ''}}
    assert may_khach.post('/api/v1/ma-ghep', headers=nv, json={'goc': 'https://may.chu.thu', 'trang': 'khac'}).status_code == 422


def test_anh_hong_ghi_loi_khong_xu_ly_lai(may_khach, nv, dia_ban, kho, gia_lap):
    gia_lap.dat('scan_card', loi='Ảnh hỏng — chụp lại')
    goi = gia_lap.cac_lan('scan_card')
    p = may_khach.post(_url(dia_ban, 'phien'), headers=nv, json={}).json()
    t = _nap(may_khach, nv, dia_ban, p['id'], 'truoc', _anh()).json()
    assert t['anh'] == {} and len(goi) == 1
    may_khach.get(_url(dia_ban, 'phien'), headers=nv, params={'id': p['id']})
    assert len(goi) == 1
    dt = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv).json()
    assert dt['anh']['truoc'] == {'cat': False, 'canh_bao': ['Ảnh hỏng — chụp lại']}


def test_ban_dung_kem_anh_va_dung_don_tach_cccd(may_khach, nv, dia_ban, kho, the_gia, pdf_gia, gia_lap):
    gia_lap.dat('split_pdf', don=b64(b'%PDF don'), gt=b64(b'%PDF gt'))
    p = may_khach.post(_url(dia_ban, 'phien'), headers=nv, json={}).json()
    khong_anh = may_khach.post(_url(dia_ban, 'xem-truoc'), headers=nv, json=_don()).json()['html']
    for loai, du_lieu in (('truoc', _anh()), ('sau', _anh()), ('chu_ky', _chu_ky())):
        assert _nap(may_khach, nv, dia_ban, p['id'], loai, du_lieu).status_code == 200
    co_anh = may_khach.post(_url(dia_ban, 'xem-truoc'), headers=nv, json={**_don(), 'don_id': p['id']}).json()['html']
    assert co_anh.count('data:image') >= khong_anh.count('data:image') + 3              # chữ ký + hai mặt thẻ
    r = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(), 'don_id': p['id'], 'thon': 'Một'})
    assert r.status_code == 200, r.text
    j = r.json()
    assert base64.b64decode(j['tep']['don']) == b'%PDF don' and base64.b64decode(j['tep']['cccd']) == b'%PDF gt'
    assert all(j['tep'][k] for k in ('chu_ky', 'truoc', 'sau')) and j['canh_bao'] == []
    k = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(), 'don_id': p['id'], 'chi_kiem': True}).json()
    assert k['canh_bao'] == []


def test_phien_cua_nguoi_khac_dong_hay_sai(may_khach, nv, vao, dia_ban, kho, the_gia):
    """27/11/2026 (theo quyền địa bàn): người có quyền sửa cùng địa bàn mở / nạp ảnh vào phiên đơn của người khác; khác địa bàn → 403."""
    p = may_khach.post(_url(dia_ban, 'phien'), headers=nv, json={}).json()
    _nap(may_khach, nv, dia_ban, p['id'], 'chu_ky', _chu_ky())
    khac = vao('khac@gmail.com', quyen={dia_ban.id: 'sua'}, thiet_bi={'ten': 'Trình duyệt', 'loai': 'khac'})
    r = may_khach.get(_url(dia_ban, 'phien'), headers=khac, params={'id': p['id']})
    assert r.status_code == 200 and r.json()['id'] == p['id']
    assert _nap(may_khach, khac, dia_ban, p['id'], 'truoc', _anh()).status_code == 200
    xem_anh = may_khach.post(_url(dia_ban, 'xem-truoc'), headers=khac, json={**_don(), 'don_id': p['id']}).json()['html']
    assert xem_anh != may_khach.post(_url(dia_ban, 'xem-truoc'), headers=khac, json=_don()).json()['html']   # có chữ ký của phiên đó
    assert may_khach.get(_url(dia_ban, 'phien'), headers=vao('la@gmail.com'), params={'id': p['id']}).status_code == 403
    assert may_khach.get(_url(dia_ban, 'phien'), headers=nv, params={'id': 'abc'}).status_code == 422
    assert _nap(may_khach, nv, dia_ban, p['id'], 'truoc', b'khong phai anh').status_code == 415
    assert may_khach.post(f'/api/v1/don-mo/{p["id"]}/dong', headers=nv).status_code == 200
    assert may_khach.get(_url(dia_ban, 'phien'), headers=nv, params={'id': p['id']}).status_code == 404
    moi = may_khach.post(_url(dia_ban, 'phien'), headers=nv, json={'id': p['id']}).json()       # đơn đã đóng → đơn mới
    assert moi['id'] != p['id'] and moi['anh'] == {}


def test_phien_can_quyen_sua(may_khach, xem, dia_ban, kho):
    assert may_khach.post(_url(dia_ban, 'phien'), headers=xem, json={}).status_code == 403


# ------------------------------------------------------------------------------------------------------------ sửa đơn đã lưu
O_NHAP = {'mau': 'dat_o', 'ho_ten': 'Nguyễn Văn  Thử', 'cccd': '001070000001', 'thua': '67', 'to': '23'}


def _luu_don(kh, h, db, don_id='', ma_khach='web-don-1', o_nhap=O_NHAP, **them):
    """Như nút Lưu lên máy chủ của trang: dựng đơn, tải tệp lên theo sha256, lưu bản ghi đơn → phản hồi POST /don."""
    import hashlib
    j = kh.post(_url(db, 'dung-don'), headers=h, json={**_don(**them.pop('du_lieu', {})), 'don_id': don_id, 'thon': 'Một'}).json()
    sha = {}
    for k, v in j['tep'].items():
        if v:
            b = base64.b64decode(v)
            sha[k] = hashlib.sha256(b).hexdigest()
            assert kh.put(f'/api/v1/dia-ban/{db.id}/tep/{sha[k]}', headers=h, content=b).status_code == 200
    return kh.post(f'/api/v1/dia-ban/{db.id}/don', headers=h, json={
        'ma_khach': ma_khach, 'ma': j['ma'], 'thon': j['thon'], 'ho_ten': j['ho_ten'], 'mau': j['mau'], 'so_thua': j['so_thua'],
        'form': {'than': _don(), 'o_nhap': o_nhap, 'ngay_don': j['ngay']}, 'tep': sha, 'don_id': don_id, **them})


@pytest.fixture
def da_luu(may_khach, nv, dia_ban, kho, the_gia, pdf_gia, gia_lap):
    """Một đơn đã lưu từ bản web, đủ chữ ký + hai mặt thẻ → (đơn, id đơn đang mở lúc lưu — đã đóng)."""
    gia_lap.dat('split_pdf', don=b64(b'%PDF don'), gt=b64(b'%PDF gt'))
    p = may_khach.post(_url(dia_ban, 'phien'), headers=nv, json={}).json()
    for loai, du_lieu in (('truoc', _anh()), ('sau', _anh()), ('chu_ky', _chu_ky())):
        assert _nap(may_khach, nv, dia_ban, p['id'], loai, du_lieu).status_code == 200
    r = _luu_don(may_khach, nv, dia_ban, p['id'])
    assert r.status_code == 201, r.text
    assert may_khach.post(f'/api/v1/don-mo/{p["id"]}/dong', headers=nv).status_code == 200
    return r.json(), p['id']


def test_mo_da_luu_nap_form_va_anh_khong_xu_ly_lai(may_khach, nv, dia_ban, da_luu, the_gia, goc_may_chu):
    import shutil
    don, phien_cu = da_luu
    da_cat = len(the_gia)
    r = may_khach.post(_url(dia_ban, 'mo-da-luu'), headers=nv, json={'id': str(don['id'])})
    assert r.status_code == 200 and 'no-store' in r.headers['cache-control'], r.text
    j = r.json()
    assert j['id'] == str(don['id']) and j['form'] == O_NHAP and j['ma'] == don['ma'] and j['thon'] == 'Một' and j['mau'] == 'dat_o'
    assert j['ma_khach'] == 'web-don-1' and j['phien_ban'] == don['phien_ban'] and j['co_chu_ky'] is True
    assert j['ngay_don'] == '/'.join(reversed(don['ngay_luu'].split('-'))) and re.fullmatch(r'\d{4}-\d\d-\d\d \d\d:\d\d', j['luu_luc'])
    p = j['phien']
    assert p['id'] != phien_cu and p['dang_mo'] and p['du'] and not p['chua_doc']
    assert p['anh'] == {'chu_ky': {'cat': False}, 'truoc': {'cat': True}, 'sau': {'cat': True}}
    assert (p['cccd']['so'], p['cccd']['ho_ten']) == ('001070000001', 'Nguyễn Văn Thử')        # theo ô đã lưu, không đọc lại thẻ
    assert len(the_gia) == da_cat                                                              # ảnh đã xử lý: chép thẳng
    # phiên mới là đơn đang mở của người dùng: điện thoại thấy, bản xem trước / dựng đơn kèm đúng ảnh đã lưu
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don-mo', headers=nv).json()['id'] == int(p['id'])
    h = may_khach.get(_url(dia_ban, 'phien'), headers=nv, params={'id': p['id']}).json()
    assert h['rev'] == p['rev'] and h['anh'] == p['anh']
    co_anh = may_khach.post(_url(dia_ban, 'xem-truoc'), headers=nv, json={**_don(), 'don_id': p['id']}).json()['html']
    assert co_anh.count('data:image') >= may_khach.post(_url(dia_ban, 'xem-truoc'), headers=nv, json=_don()).json()['html'].count('data:image') + 3
    d = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(), 'don_id': p['id'], 'thon': 'Một'}).json()
    import hashlib
    assert {k: hashlib.sha256(base64.b64decode(d['tep'][k])).hexdigest() for k in ('chu_ky', 'truoc', 'sau')} \
        == {k: don['tep'][k] for k in ('chu_ky', 'truoc', 'sau')}
    # thư mục ảnh đã xử lý bị dọn (quá 24 giờ) → lần hỏi sau chép lại từ kho tệp, vẫn không cắt thẻ lại
    shutil.rmtree(goc_may_chu / 'don_web' / '_don' / f'{int(p["id"]):016x}')
    h = may_khach.get(_url(dia_ban, 'phien'), headers=nv, params={'id': p['id']}).json()
    assert h['anh'] == p['anh'] and h['cccd']['so'] == '001070000001' and len(the_gia) == da_cat
    # chụp lại một mặt thẻ trong lúc sửa → mặt đó xử lý như ảnh mới
    t = _nap(may_khach, nv, dia_ban, p['id'], 'sau', _anh(co=(900, 560))).json()
    assert t['anh']['sau']['cat'] is True and len(the_gia) == da_cat + 1 and t['cccd']['so'] == SO_GIA


def test_luu_thay_doi_cap_nhat_dung_don_va_kiem_phien_ban(may_khach, nv, vao, dia_ban, da_luu):
    don, _ = da_luu
    mo = may_khach.post(_url(dia_ban, 'mo-da-luu'), headers=nv, json={'id': str(don['id'])}).json()
    # người thứ hai cùng sửa đơn này chỉ có thể là quản trị viên (17/11/2026: người khác không thấy đơn không phải của mình)
    khac = vao('khac@gmail.com', vai='admin', thiet_bi={'ten': 'Trình duyệt', 'loai': 'khac'})
    mo_khac = may_khach.post(_url(dia_ban, 'mo-da-luu'), headers=khac, json={'id': str(don['id'])})
    assert mo_khac.status_code == 200 and mo_khac.json()['phien']['id'] != mo['phien']['id']    # mỗi người một đơn đang mở riêng
    o_moi = {**O_NHAP, 'ho_ten': 'Nguyễn Văn Sửa'}
    r = _luu_don(may_khach, nv, dia_ban, mo['phien']['id'], ma_khach=mo['ma_khach'], o_nhap=o_moi, phien_ban=mo['phien_ban'],
                 du_lieu={'ho_ten': 'Nguyễn Văn Sửa'})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j['id'] == don['id'] and j['phien_ban'] == don['phien_ban'] + 1 and j['ho_ten'] == 'Nguyễn Văn Sửa'
    assert j['ngay_luu'] == don['ngay_luu'] and j['form']['o_nhap'] == o_moi and j['co_chu_ky'] and j['co_gt']
    ds = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv).json()
    assert [x['id'] for x in ds['ds']] == [don['id']]                                         # không thành đơn thứ hai
    # người kia lưu theo bản đã đọc trước đó → 409, đơn giữ bản của người lưu trước
    r = _luu_don(may_khach, khac, dia_ban, mo_khac.json()['phien']['id'], ma_khach=mo['ma_khach'], phien_ban=mo_khac.json()['phien_ban'],
                 du_lieu={'ho_ten': 'Người Sau'})
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi' and 'cột Theo ngày' in r.json()['loi']
    assert r.json()['hien_tai']['phien_ban'] == j['phien_ban']
    assert may_khach.get(f'/api/v1/don/{don["id"]}', headers=nv).json()['ho_ten'] == 'Nguyễn Văn Sửa'
    # app / điện thoại gửi lại không kèm phien_ban: vẫn cập nhật như trước
    assert _luu_don(may_khach, nv, dia_ban, ma_khach=mo['ma_khach']).status_code == 200


def test_mo_da_luu_tu_choi_don_da_huy_don_dien_thoai_va_quyen_mo_duoc_don_da_chuyen(may_khach, nv, xem, vao, dia_ban, da_luu, phien):
    don, _ = da_luu
    url = _url(dia_ban, 'mo-da-luu')
    assert may_khach.post(url, headers=xem, json={'id': str(don['id'])}).status_code == 403
    assert may_khach.post(url, headers=nv, json={'id': str(don['id'] + 999)}).status_code == 404
    assert may_khach.post(url, headers=nv, json={'id': 'abc'}).status_code == 422
    khac_db = M.Locality(ma='tinh_t/xa_k', ten_tinh='Tỉnh Thử', ten_xa='Khác')
    phien.add(khac_db)
    phien.commit()
    o_khac = vao('okhac@gmail.com', quyen={khac_db.id: 'sua'}, thiet_bi={'ten': 'Trình duyệt', 'loai': 'khac'})
    assert may_khach.post(_url(khac_db, 'mo-da-luu'), headers=o_khac, json={'id': str(don['id'])}).status_code == 404   # đơn địa bàn khác
    # không có ô nhập của trang lẫn bản ghi của app điện thoại
    dt = _luu_don(may_khach, nv, dia_ban, ma_khach='dt-0001', o_nhap=None, du_lieu={'thua': '68'}, nguon='dien_thoai').json()
    r = may_khach.post(url, headers=nv, json={'id': str(dt['id'])})
    assert r.status_code == 422 and r.json()['ma'] == 'khong_co_form' and 'ô nhập' in r.json()['loi']
    # đã hủy
    assert may_khach.delete(f'/api/v1/don/{dt["id"]}?phien_ban={dt["phien_ban"]}', headers=nv).status_code == 200
    r = may_khach.post(url, headers=nv, json={'id': str(dt['id'])})
    assert r.status_code == 409 and r.json()['ma'] == 'da_huy'
    # đã chuyển vào OCR (18/11/2026 — như sổ đơn trên máy): vẫn mở để sửa, kèm câu nhắc; lưu cập nhật đúng đơn, giữ trạng thái
    assert may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don/chuyen', headers=nv, json={'ids': [don['id']]}).status_code == 200
    r = may_khach.post(url, headers=nv, json={'id': str(don['id'])})
    assert r.status_code == 200 and any('đã chuyển vào OCR' in c for c in r.json()['canh_bao'])
    mo = r.json()
    r = _luu_don(may_khach, nv, dia_ban, mo['phien']['id'], ma_khach=mo['ma_khach'], phien_ban=mo['phien_ban'],
                 du_lieu={'ho_ten': 'Người Sửa Sau Chuyển'})
    assert r.status_code == 200 and r.json()['trang_thai'] == 'da_chuyen' and r.json()['ho_ten'] == 'Người Sửa Sau Chuyển'


# ------------------------------------------------------------------------------------------------------------ sửa đơn điện thoại gửi
MA_DT = 'CHUACOGIAY_99999_23_67'


def _ban_ghi_app(ho_ten='Trần Thị Điện', so_cung_thua=None):
    """Bản ghi đơn đúng dạng app Bá Nin Quét gửi (LandFormJson.record) — mẫu đất ở, tờ 23 thửa 67."""
    r = {'form': {'template': 'dat_o', 'fullName': ho_ten, 'idNumber': '001080000002', 'address': 'Thôn Một, Xã Quế Thử, Tỉnh Thử',
                  'phone': '0912345678', 'email': '', 'attachments': ['CCCD', 'Giấy A', '', 'Sổ hộ khẩu'],
                  'parcel': {'id': '5F0B6F47-0000-4000-8000-000000000001', 'number': '67', 'sheet': '23', 'address': 'Thôn Một', 'area': '300',
                             'landUse': '', 'term': 'Lâu dài', 'origin': 'Nhà nước giao đất có thu tiền sử dụng đất'},
                  'since': '1995', 'parcels': [], 'recipient': 'Ủy ban nhân dân xã Quế Thử', 'place': 'Quế Thử', 'day': 5, 'month': 3, 'year': 2026},
         'locality': {'id': '5F0B6F47-0000-4000-8000-0000000000AA', 'level': 'Xã', 'name': 'Quế Thử', 'province': 'Tỉnh Thử',
                      'communeCode': '99999', 'hamlets': ['Một', 'Hai']},
         'hamlet': 'Một', 'signature': 'chu_ky_1.png'}
    if so_cung_thua:
        r['sameParcelNumber'] = so_cung_thua
    return r


def _gui_dien_thoai(kh, h, db, ban_ghi, gt=b'%PDF-1.4 gt dien thoai'):
    """Như TrungTamForms.sendOne của app: tải PDF đơn + PDF CCCD (trang chụp) + chữ ký theo sha256 rồi lưu bản ghi đơn."""
    import hashlib
    sha = {}
    for k, b in {'don': b'%PDF-1.4 don dien thoai', 'cccd': gt, 'chu_ky': _chu_ky()}.items():
        sha[k] = hashlib.sha256(b).hexdigest()
        assert kh.put(f'/api/v1/dia-ban/{db.id}/tep/{sha[k]}', headers=h, content=b).status_code == 200
    return kh.post(f'/api/v1/dia-ban/{db.id}/don', headers=h, json={
        'ma_khach': '7C1D2E3F-0000-4000-8000-000000000042', 'ma': MA_DT, 'thon': ban_ghi['hamlet'], 'ho_ten': ban_ghi['form']['fullName'],
        'mau': ban_ghi['form']['template'], 'form': ban_ghi, 'so_thua': 1, 'nguon': 'dien_thoai', 'tep': sha})


def test_sua_don_dien_thoai_gui_tren_web(may_khach, nv, dia_ban, kho, pdf_gia):
    goc = _ban_ghi_app()
    dt = _gui_dien_thoai(may_khach, nv, dia_ban, goc)
    assert dt.status_code == 201, dt.text
    dt = dt.json()
    # bấm đơn ở cột Theo ngày: ô nhập đổi từ bản ghi app, ngày in trên đơn = ngày của đơn trên điện thoại, phiên có chữ ký đã lưu
    r = may_khach.post(_url(dia_ban, 'mo-da-luu'), headers=nv, json={'id': str(dt['id'])})
    assert r.status_code == 200, r.text
    mo = r.json()
    o = mo['form']
    assert (o['mau'], o['ho_ten'], o['cccd'], o['thua'], o['to'], o['thoi_diem'], o['loai']['dat_o']) == \
        ('dat_o', 'Trần Thị Điện', '001080000002', '67', '23', '1995', ['ONT'])
    assert o['gt'] == ['CCCD', 'Giấy A', ''] and o['nam_sinh'] == ''
    assert mo['tu_dien_thoai'] is True and mo['ngay_don'] == '05/03/2026' and mo['co_chu_ky'] is True
    assert mo['ma_khach'] == '7C1D2E3F-0000-4000-8000-000000000042' and mo['phien_ban'] == dt['phien_ban']
    assert mo['canh_bao'][0] == ND.PHONE_REBUILT_NOTE.format(ma=MA_DT) and mo['canh_bao'][1] == ND.PHONE_ID_PDF_NOTE.format(ma=MA_DT)
    assert 'Sổ hộ khẩu' in mo['canh_bao'][2]
    assert mo['phien']['anh'] == {'chu_ky': {'cat': False}} and mo['phien']['cccd']['ho_ten'] == 'Trần Thị Điện'
    # hộp Lưu khi sửa: đơn đã có GT.pdf → không nhắc "chưa có ảnh CCCD" (lưu không gửi GT mới thì GT cũ giữ nguyên)
    than = {**_don(ho_ten='Trần Thị Sửa'), 'don_id': mo['phien']['id'], 'thon': 'Một', 'chi_kiem': True}
    the = ND.error()[1].NO_ID_CARD_WARNING
    assert the in may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json=than).json()['canh_bao']
    k = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**than, 'sua_id': mo['id']}).json()
    assert the not in k['canh_bao'] and k['da_co'] is None and k['ma'] == MA_DT
    # Lưu thay đổi trên web: cập nhật đúng đơn, GT.pdf điện thoại gửi giữ nguyên, bản ghi app giữ ở form.dien_thoai
    o_moi = {**o, 'ho_ten': 'Trần Thị Sửa'}
    r = _luu_don(may_khach, nv, dia_ban, mo['phien']['id'], ma_khach=mo['ma_khach'], o_nhap=o_moi, phien_ban=mo['phien_ban'],
                 du_lieu={'ho_ten': 'Trần Thị Sửa'})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j['id'] == dt['id'] and j['ho_ten'] == 'Trần Thị Sửa' and j['nguon'] == 'dien_thoai' and j['co_gt'] and j['co_chu_ky']
    assert j['tep']['cccd'] == dt['tep']['cccd'] and j['tep']['don'] != dt['tep']['don']
    assert j['form']['o_nhap'] == o_moi and j['form']['dien_thoai'] == goc
    sau_web = j['phien_ban']
    # điện thoại gửi lại cả lô, đơn này không đổi → 200, không ghi gì (bản sửa trên web giữ nguyên)
    r = _gui_dien_thoai(may_khach, nv, dia_ban, goc)
    assert r.status_code == 200, r.text
    assert r.json()['phien_ban'] == sau_web and r.json()['ho_ten'] == 'Trần Thị Sửa'
    # điện thoại sửa đơn này rồi gửi lại → 409, không đè âm thầm
    r = _gui_dien_thoai(may_khach, nv, dia_ban, _ban_ghi_app(ho_ten='Trần Thị Điện Thoại'))
    assert r.status_code == 409 and r.json()['ma'] == 'da_sua_tren_may_tinh' and MA_DT in r.json()['loi'], r.text
    d = may_khach.get(f'/api/v1/don/{dt["id"]}', headers=nv).json()
    assert d['phien_ban'] == sau_web and d['ho_ten'] == 'Trần Thị Sửa'
    # mở lại: là đơn đã sửa trên máy tính — ô nhập đã lưu, không còn câu của đơn điện thoại; sửa lần hai vẫn giữ bản ghi app gốc
    mo2 = may_khach.post(_url(dia_ban, 'mo-da-luu'), headers=nv, json={'id': str(dt['id'])}).json()
    assert mo2['form'] == o_moi and mo2['tu_dien_thoai'] is False and mo2['canh_bao'] == []
    r = _luu_don(may_khach, nv, dia_ban, mo2['phien']['id'], ma_khach=mo2['ma_khach'], o_nhap={**o_moi, 'cccd': '1'}, phien_ban=mo2['phien_ban'])
    assert r.status_code == 200 and r.json()['form']['dien_thoai'] == goc


def _gt_app(*co):
    """GT.pdf như app Bá Nin Quét (PdfExport.writePdf): mỗi trang A4 một ảnh thẻ đã cắt đặt giữa trang (cỡ `co` từng trang)."""
    from PIL import Image
    a4 = []
    for i, (w, h) in enumerate(co):
        trang = Image.new('RGB', (1240, 1754), (255, 255, 255))
        trang.paste(Image.new('RGB', (w, h), (200, 210 + i * 20, 230)), ((1240 - w) // 2, (1754 - h) // 2))
        a4.append(trang)
    b = io.BytesIO()
    a4[0].save(b, 'PDF', save_all=True, append_images=a4[1:])
    return b.getvalue()


def _gt_anh(*co):
    """GT.pdf mỗi trang là đúng một ảnh nhúng cỡ `co` (pypdf thấy ảnh thẻ như PDF app tạo)."""
    from PIL import Image
    trang = [Image.new('RGB', c, (200, 210 + i * 20, 230)) for i, c in enumerate(co)]
    b = io.BytesIO()
    trang[0].save(b, 'PDF', save_all=True, append_images=trang[1:])
    return b.getvalue()


def test_sua_don_dien_thoai_tach_gt_thanh_hai_mat_the(may_khach, nv, dia_ban, kho, the_gia, pdf_gia, gia_lap):
    """19/11/2026 — người dùng: "ở app mobile có chụp ảnh cccd, ký rồi nhưng sao gửi lên máy chủ ở đây lại chưa có cccd": đơn điện
    thoại chỉ có GT.pdf → mở để sửa thì trang 1, 2 thành mặt trước / sau của phiên (thẻ app đã cắt: dùng thẳng, không cắt lại),
    form và bản xem trước có trang CCCD; Lưu thay đổi dựng lại GT.pdf từ hai mặt đó."""
    dt = _gui_dien_thoai(may_khach, nv, dia_ban, _ban_ghi_app(), gt=_gt_anh((1012, 638), (1012, 638))).json()
    mo = may_khach.post(_url(dia_ban, 'mo-da-luu'), headers=nv, json={'id': str(dt['id'])}).json()
    assert mo['canh_bao'][:2] == [ND.PHONE_REBUILT_NOTE.format(ma=MA_DT), ND.PHONE_ID_SPLIT_NOTE.format(ma=MA_DT)]
    assert mo['phien']['anh'] == {'chu_ky': {'cat': False}, 'truoc': {'cat': True}, 'sau': {'cat': True}}, mo['phien']
    assert the_gia == [] and mo['phien']['cccd']['so'] == '001080000002'          # thẻ đã cắt: không cắt / đọc lại
    truoc = may_khach.get(f'/api/v1/don-mo/{mo["phien"]["id"]}/anh/truoc', headers=nv)
    assert truoc.status_code == 200 and truoc.content[:3] == b'\xff\xd8\xff'
    # bản xem trước / dựng đơn có ảnh thẻ của phiên (không nhắc thiếu CCCD); Lưu thay đổi gửi GT.pdf mới dựng từ hai mặt thẻ
    gia_lap.dat('split_pdf', don=b64(b'%PDF don moi'), gt=b64(b'%PDF gt moi'))
    than = {**_don(), 'don_id': mo['phien']['id'], 'thon': 'Một', 'sua_id': mo['id']}
    k = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json=than).json()
    assert ND.error()[1].NO_ID_CARD_WARNING not in k['canh_bao'] and k['tep']['truoc'] and k['tep']['sau'] and k['tep']['cccd']
    r = _luu_don(may_khach, nv, dia_ban, mo['phien']['id'], ma_khach=mo['ma_khach'], o_nhap=mo['form'], phien_ban=mo['phien_ban'])
    assert r.status_code == 200, r.text
    j = r.json()
    assert j['co_gt'] and j['tep']['cccd'] != dt['tep']['cccd'] and j['tep']['truoc'] and j['tep']['sau']
    # đơn đã có ảnh thẻ: mở lại dùng ảnh đã lưu, không tách GT.pdf nữa
    mo2 = may_khach.post(_url(dia_ban, 'mo-da-luu'), headers=nv, json={'id': str(dt['id'])}).json()
    assert ND.PHONE_ID_SPLIT_NOTE.format(ma=MA_DT) not in mo2['canh_bao'] and set(mo2['phien']['anh']) == {'chu_ky', 'truoc', 'sau'}


def test_tach_gt_trang_khong_phai_the_thi_cat_nhu_anh_chup(may_khach, nv, dia_ban, kho, the_gia):
    """GT.pdf mà trang là cả tờ A4 (ảnh không có tỉ lệ thẻ) → mặt đó đi qua cắt thẻ như ảnh chụp; GT.pdf hỏng → như cũ."""
    dt = _gui_dien_thoai(may_khach, nv, dia_ban, _ban_ghi_app(), gt=_gt_app((1012, 638))).json()
    mo = may_khach.post(_url(dia_ban, 'mo-da-luu'), headers=nv, json={'id': str(dt['id'])}).json()
    assert mo['phien']['anh'] == {'chu_ky': {'cat': False}, 'truoc': {'cat': True}} and len(the_gia) == 1
    assert ND.PHONE_ID_SPLIT_NOTE.format(ma=MA_DT) in mo['canh_bao']


def test_card_images_from_gt_pdf_lay_anh_nhung_va_ti_le_the():
    F = ND.error()[1]
    from PIL import Image
    ra = F.card_images_from_gt_pdf(_gt_anh((1012, 638), (1012, 638), (1012, 638)))
    assert [(Image.open(io.BytesIO(b)).size, la) for b, la in ra] == [((1012, 638), True)] * 2      # chỉ hai trang đầu
    assert [la for _, la in F.card_images_from_gt_pdf(_gt_anh((638, 1012)))] == [False]                      # thẻ dựng đứng: cắt lại
    with pytest.raises(Exception):
        F.card_images_from_gt_pdf(b'%PDF-1.4 hong')


def test_don_dien_thoai_chua_sua_tren_web_dien_thoai_gui_lai_van_cap_nhat(may_khach, nv, dia_ban, kho):
    """Chưa ai sửa trên máy tính: điện thoại gửi lại bản đã sửa → cập nhật như trước (quy tắc ma_khach); mã có hậu tố (n) báo ở dải."""
    dt = _gui_dien_thoai(may_khach, nv, dia_ban, _ban_ghi_app()).json()
    r = _gui_dien_thoai(may_khach, nv, dia_ban, _ban_ghi_app(ho_ten='Trần Thị Mới', so_cung_thua=2))
    assert r.status_code == 200 and r.json()['ho_ten'] == 'Trần Thị Mới' and r.json()['phien_ban'] == dt['phien_ban'] + 1
    mo = may_khach.post(_url(dia_ban, 'mo-da-luu'), headers=nv, json={'id': str(dt['id'])}).json()
    assert mo['form']['ho_ten'] == 'Trần Thị Mới' and any('"(2)"' in c for c in mo['canh_bao'])


# ------------------------------------------------------------------------------------------------------------ thẻ từ PDF, ký bù, bổ sung CCCD
def _pdf_quet(so_trang=1):
    from PIL import Image
    b = io.BytesIO()
    trang = [Image.new('RGB', (856, 540), (230, 230, 240)) for _ in range(so_trang)]
    trang[0].save(b, 'PDF', save_all=True, append_images=trang[1:])
    return b.getvalue()


def test_the_cccd_chon_tu_file_pdf(may_khach, nv, dia_ban, kho, the_gia):
    p = may_khach.post(_url(dia_ban, 'phien'), headers=nv, json={}).json()
    r = _nap(may_khach, nv, dia_ban, p['id'], 'truoc', _pdf_quet(2), ten='the.pdf')
    assert r.status_code == 200, r.text
    assert r.json()['anh']['truoc']['cat'] is True and len(the_gia) == 1
    goc = may_khach.get(f'/api/v1/don-mo/{p["id"]}/anh/truoc', headers=nv)                   # ảnh gốc giữ lại là trang đầu (PNG)
    assert goc.headers['content-type'] == 'image/png' and goc.content[:8] == b'\x89PNG\r\n\x1a\n'
    r = _nap(may_khach, nv, dia_ban, p['id'], 'chu_ky', _pdf_quet(), ten='ky.pdf')
    assert r.status_code == 415 and 'không nhận PDF' in r.json()['loi']
    r = _nap(may_khach, nv, dia_ban, p['id'], 'sau', b'%PDF-1.4 hong', ten='hong.pdf')
    assert r.status_code == 415 and 'Không đọc được trang đầu của PDF' in r.json()['loi'] and 'Traceback' not in r.text
    assert may_khach.get(_url(dia_ban, 'phien'), headers=nv, params={'id': p['id']}).json()['anh'].keys() == {'truoc'}


def _tai_len(kh, h, db, tep):
    """Tải các tệp base64 của dung-don lên kho của địa bàn → {loại: sha256}."""
    import hashlib
    sha = {}
    for k, v in tep.items():
        if v:
            b = base64.b64decode(v)
            sha[k] = hashlib.sha256(b).hexdigest()
            assert kh.put(f'/api/v1/dia-ban/{db.id}/tep/{sha[k]}', headers=h, content=b).status_code == 200
    return sha


@pytest.fixture
def chua_the(may_khach, nv, dia_ban, kho, the_gia, pdf_gia, gia_lap):
    """Một đơn đã lưu từ bản web CHƯA có chữ ký, CHƯA có CCCD."""
    gia_lap.dat('split_pdf', don=b64(b'%PDF don'), gt=b64(b'%PDF gt'))
    r = _luu_don(may_khach, nv, dia_ban)
    assert r.status_code == 201 and not r.json()['co_gt'] and not r.json()['co_chu_ky'], r.text
    return r.json()


def test_ky_bu_tai_may_tinh_giu_ngay_va_du_lieu_da_luu(may_khach, nv, dia_ban, chua_the, pdf_gia):
    """Luồng nút Ký bù của bản web: mở đơn chưa ký → chữ ký vào đơn đang mở (Ký trên màn hình / file) → dựng lại bằng dữ liệu ĐÃ LƯU
    kèm chữ ký của phiên, ngày giữ → /ky-bu."""
    mo = may_khach.post(_url(dia_ban, 'mo-da-luu'), headers=nv, json={'id': str(chua_the['id'])}).json()
    assert mo['co_chu_ky'] is False and mo['phien']['anh'] == {}
    assert _nap(may_khach, nv, dia_ban, mo['phien']['id'], 'chu_ky', _chu_ky()).status_code == 200
    mot = may_khach.get(f'/api/v1/don/{chua_the["id"]}', headers=nv).json()
    j = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**mot['form']['than'], 'don_id': mo['phien']['id'], 'thon': mot['thon'],
                                                                     'ngay': '2026-11-10'}).json()
    assert j['tep']['chu_ky'] and j['tep']['don'] and j['tep']['cccd'] is None
    assert 'ngày 10 tháng 11 năm 2026' in re.sub('<[^>]+>', '', pdf_gia[-1])
    sha = _tai_len(may_khach, nv, dia_ban, {k: j['tep'][k] for k in ('don', 'chu_ky')})
    r = may_khach.post(f'/api/v1/don/{chua_the["id"]}/ky-bu', headers=nv, json={'phien_ban': mot['phien_ban'], **sha})
    assert r.status_code == 200, r.text
    assert r.json()['co_chu_ky'] and r.json()['ky_bu_luc'] and r.json()['ngay_luu'] == chua_the['ngay_luu']
    assert may_khach.post(_url(dia_ban, 'mo-da-luu'), headers=nv, json={'id': str(chua_the['id'])}).json()['co_chu_ky'] is True


def test_bo_sung_cccd_cho_don_da_luu_thieu_the(may_khach, nv, xem, dia_ban, chua_the):
    don = chua_the
    url = f'/api/v1/don/{don["id"]}/bo-sung-cccd'
    # hộp Lưu của một đơn MỚI cùng tờ / thửa: máy chủ báo mã đã có đơn lưu, thiếu CCCD
    p = may_khach.post(_url(dia_ban, 'phien'), headers=nv, json={}).json()
    for loai in ('truoc', 'sau'):
        assert _nap(may_khach, nv, dia_ban, p['id'], loai, _anh()).status_code == 200
    k = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(), 'don_id': p['id'], 'chi_kiem': True}).json()
    assert k['da_co'] == {'id': don['id'], 'thon': 'Một', 'ho_ten': 'Nguyễn Văn Thử', 'co_gt': False, 'trang_thai': 'da_luu',
                          'phien_ban': don['phien_ban'], 'ngay': '/'.join(reversed(don['ngay_luu'].split('-')))}
    # đang sửa chính đơn đó: không tính là trùng; mã khác: không có
    assert may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(), 'chi_kiem': True, 'sua_id': str(don['id'])}).json()['da_co'] is None
    assert may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(thua='99'), 'chi_kiem': True}).json()['da_co'] is None
    j = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(), 'don_id': p['id'], 'thon': k['da_co']['thon']}).json()
    tep = {x: j['tep'][x] for x in ('cccd', 'truoc', 'sau')}
    import hashlib
    chua_tai = {x: hashlib.sha256(base64.b64decode(v)).hexdigest() for x, v in tep.items()}
    r = may_khach.post(url, headers=nv, json={'phien_ban': don['phien_ban'], **chua_tai})
    assert r.status_code == 409 and r.json()['ma'] == 'thieu_tep'                              # tệp chưa tải lên kho của địa bàn
    sha = _tai_len(may_khach, nv, dia_ban, tep)
    assert may_khach.post(url, headers=xem, json={'phien_ban': don['phien_ban'], **sha}).status_code == 403
    assert may_khach.post(url, headers=nv, json={'phien_ban': don['phien_ban'], 'truoc': sha['truoc']}).status_code == 422   # thiếu trang CCCD
    r = may_khach.post(url, headers=nv, json={'phien_ban': don['phien_ban'] + 5, **sha})
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi'
    r = may_khach.post(url, headers=nv, json={'phien_ban': don['phien_ban'], **sha})
    assert r.status_code == 200, r.text
    sau = r.json()
    assert sau['co_gt'] and sau['phien_ban'] == don['phien_ban'] + 1 and sau['ngay_luu'] == don['ngay_luu']
    assert sau['tep']['cccd'] == sha['cccd'] and sau['tep']['truoc'] == sha['truoc'] and sau['tep']['don'] == don['tep']['don']
    assert may_khach.get(f'/api/v1/don/{don["id"]}/tep/cccd', headers=nv).content == b'%PDF gt'
    # đã có CCCD: không đè — thay thẻ thì sửa đơn rồi Lưu thay đổi; hộp Lưu thấy đơn đủ CCCD
    r = may_khach.post(url, headers=nv, json={'phien_ban': sau['phien_ban'], **sha})
    assert r.status_code == 409 and r.json()['ma'] == 'da_co_gt' and 'Lưu thay đổi' in r.json()['loi']
    assert may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(), 'chi_kiem': True}).json()['da_co']['co_gt'] is True


def test_bo_sung_cccd_don_da_chuyen_ve_da_luu_va_tu_choi_don_da_huy(may_khach, nv, dia_ban, chua_the, phien):
    """18/11/2026: đơn đã chuyển vào OCR vẫn bổ sung CCCD được (trên máy bổ sung được, dòng báo cáo dựng lại theo thẻ) — máy chủ gỡ
    đơn khỏi việc OCR còn chờ, đơn về Đã lưu để Chuyển vào OCR lại (đọc cả CCCD)."""
    don = chua_the
    khac = _luu_don(may_khach, nv, dia_ban, ma_khach='web-don-2', du_lieu={'thua': '68'}).json()
    p = may_khach.post(_url(dia_ban, 'phien'), headers=nv, json={}).json()
    assert _nap(may_khach, nv, dia_ban, p['id'], 'truoc', _anh()).status_code == 200
    j = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(), 'don_id': p['id'], 'thon': 'Một'}).json()
    sha = _tai_len(may_khach, nv, dia_ban, {x: j['tep'][x] for x in ('cccd', 'truoc')})
    c = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don/chuyen', headers=nv, json={'ids': [don['id']]})
    assert c.status_code == 200
    k = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(), 'chi_kiem': True}).json()
    assert k['da_co']['trang_thai'] == 'da_chuyen'
    r = may_khach.post(f'/api/v1/don/{don["id"]}/bo-sung-cccd', headers=nv, json={'phien_ban': don['phien_ban'] + 1, **sha})
    assert r.status_code == 200, r.text
    assert r.json()['co_gt'] and r.json()['trang_thai'] == 'da_luu' and r.json()['go_ocr']['bo_khoi_viec'] is True
    phien.expire_all()
    assert phien.get(M.Job, c.json()['viec'][0]['id']).trang_thai == 'huy'          # việc chỉ có đơn này → hủy
    assert may_khach.delete(f'/api/v1/don/{khac["id"]}?phien_ban={khac["phien_ban"]}', headers=nv).status_code == 200
    r = may_khach.post(f'/api/v1/don/{khac["id"]}/bo-sung-cccd', headers=nv, json={'phien_ban': khac['phien_ban'] + 1, **sha})
    assert r.status_code == 409 and r.json()['ma'] == 'da_huy'
    assert may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(thua='68'), 'chi_kiem': True}).json()['da_co'] is None   # đơn đã hủy không tính


# ------------------------------------------------------------------------------------------------------------ đơn và phiên OCR (18/11/2026)
def _phien_ddk(phien, db, ma, tep_id=None, thon='Một'):
    """Kết quả OCR giả của một hồ sơ trong phiên ddk_<thôn> trên máy chủ: bản ghi hồ sơ (+ tệp GCN) và một dòng rà soát Đã kiểm."""
    cfg = ND.TN.error()[0]
    from sqlalchemy import select
    po = phien.execute(select(M.OcrSession).where(M.OcrSession.dia_ban_id == db.id, M.OcrSession.ma == cfg.dkdd_session_of(thon))).scalar()
    if po is None:
        po = M.OcrSession(dia_ban_id=db.id, ma=cfg.dkdd_session_of(thon))
        phien.add(po)
        phien.flush()
    hs = M.Dossier(phien_ocr_id=po.id, ma=ma, ket_qua={'documents': [{'file': f'{ma} - GCN.pdf', 'loai': 'GCN', 'sha256': 'cu'}]})
    phien.add(hs)
    phien.flush()
    if tep_id:
        phien.add(M.DossierFile(ho_so_id=hs.id, ten=f'{ma} - GCN.pdf', tep_id=tep_id, so_trang=1))
    phien.add(M.ReviewRow(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong=f'{ma}#1', ma_ho_so=ma, trang_thai='Đã kiểm'))
    phien.commit()
    return po.id, hs.id


def _da_ocr_xong(phien, viec_id):
    """Máy thợ nhận việc OCR của lần chuyển (tệp kèm việc → hồ sơ quét đơn ĐKĐĐ của thôn) rồi chạy xong."""
    from trung_tam import may_tho as MT
    v = phien.get(M.Job, viec_id)
    MT.normalize_ocr_job(phien, v)
    v.trang_thai = 'xong'
    phien.commit()


def test_luu_tu_choi_ma_da_ocr_o_phien(may_khach, nv, dia_ban, chua_the, phien):
    """Như chuyen.kiem_trung ddk=True trên máy: mã đã OCR ở một phiên của địa bàn (vd. hồ sơ OCR bấm ở cột Theo ngày nạp vào form) không
    lưu thành đơn mới được — hộp Lưu báo trước (da_co.phien_ocr), POST /don 409 trung_ma. Đơn đang sửa giữ mã của nó thì không tính."""
    k = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(thua='68'), 'chi_kiem': True}).json()
    assert k['da_co'] is None
    _phien_ddk(phien, dia_ban, k['ma'])
    k = may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(thua='68'), 'chi_kiem': True}).json()
    assert k['da_co']['trang_thai'] == 'da_ocr' and k['da_co']['phien_ocr'] == ['ddk_mot'] and k['da_co']['id'] == 0
    r = _luu_don(may_khach, nv, dia_ban, ma_khach='web-don-ocr', du_lieu={'thua': '68'})
    assert r.status_code == 409 and r.json()['ma'] == 'trung_ma' and f'Mã {k["ma"]} đã OCR ở phiên ddk_mot' in r.json()['loi']
    # đơn đã lưu đổi sang mã đã OCR → cũng từ chối; giữ mã của nó (dù phiên có hồ sơ cùng mã) → lưu được
    don = chua_the
    r = _luu_don(may_khach, nv, dia_ban, ma_khach='web-don-1', phien_ban=don['phien_ban'], du_lieu={'thua': '68'})
    assert r.status_code == 409 and r.json()['ma'] == 'trung_ma'
    _phien_ddk(phien, dia_ban, don['ma'])
    assert may_khach.post(_url(dia_ban, 'dung-don'), headers=nv, json={**_don(), 'chi_kiem': True,
                                                                       'sua_id': str(don['id'])}).json()['da_co'] is None
    assert _luu_don(may_khach, nv, dia_ban, ma_khach='web-don-1', phien_ban=don['phien_ban']).status_code == 200


def test_sua_don_khong_doi_duoc_mau(may_khach, nv, dia_ban, chua_the):
    """Như _luu_thay trên máy: đơn đã lưu sửa được nội dung, không chuyển loại đơn (trang khóa ô Mẫu đơn — máy chủ cũng chặn)."""
    mot = may_khach.get(f'/api/v1/don/{chua_the["id"]}', headers=nv).json()
    than = {k: mot[k] for k in ('ma_khach', 'ma', 'thon', 'ho_ten', 'so_thua', 'form', 'phien_ban')}
    tep = {k: v for k, v in mot['tep'].items() if v}
    r = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv, json={**than, 'mau': 'nn1', 'tep': tep})
    assert r.status_code == 422 and r.json()['truong'] == 'mau' and 'không đổi được loại đơn' in r.json()['loi']
    assert may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv, json={**than, 'mau': 'dat_o', 'tep': tep}).status_code == 200


def test_sua_don_da_chuyen_viec_con_cho_bo_khoi_viec_ve_da_luu(may_khach, nv, dia_ban, chua_the, phien):
    """Đơn đã chuyển, máy thợ chưa nhận việc: Lưu thay đổi đổi mã → đơn ra khỏi việc OCR (hết đơn thì hủy việc), về Đã lưu để Chuyển lại."""
    don = chua_the
    c = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don/chuyen', headers=nv, json={'ids': [don['id']]}).json()
    mo = may_khach.post(_url(dia_ban, 'mo-da-luu'), headers=nv, json={'id': str(don['id'])}).json()
    assert any('gỡ kết quả OCR cũ' in x for x in mo['canh_bao'])
    r = _luu_don(may_khach, nv, dia_ban, ma_khach='web-don-1', phien_ban=mo['phien_ban'], du_lieu={'thua': '69'})
    assert r.status_code == 200, r.text
    assert r.json()['trang_thai'] == 'da_luu' and r.json()['go_ocr']['bo_khoi_viec'] is True and r.json()['ma'].endswith('69')
    phien.expire_all()
    assert phien.get(M.Job, c['viec'][0]['id']).trang_thai == 'huy'
    ds = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv).json()
    assert ds['tong']['chua_chuyen'] == 1                                            # bấm Chuyển vào OCR lại được


def test_huy_va_ky_bu_don_da_chuyen_da_ocr(may_khach, nv, dia_ban, chua_the, phien):
    """Đơn đã chuyển và đã OCR: ký bù thay "<Mã> - GCN.pdf" ở hồ sơ quét + bản sao trong phiên, dòng rà soát giữ nguyên, đơn vẫn đã chuyển
    (như core/don_phien.replace_form_pdf); Hủy gỡ phần của đơn ở OCR (như Xóa đơn trên máy) — file khỏi hồ sơ quét, hồ sơ khỏi phiên, dòng rà
    soát Loại bỏ kèm ghi chú — rồi hủy. Máy thợ đang OCR thôn đó → 409, chưa đổi gì."""
    import hashlib
    from sqlalchemy import select
    don = chua_the
    c = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don/chuyen', headers=nv, json={'ids': [don['id']]}).json()
    _da_ocr_xong(phien, c['viec'][0]['id'])
    tep_cu = phien.execute(select(M.RegistrationForm.tep_don_id).where(M.RegistrationForm.id == don['id'])).scalar_one()
    po_id, hs_id = _phien_ddk(phien, dia_ban, don['ma'], tep_cu)
    quet = lambda: sorted(phien.execute(select(M.ScannedDossier.duong, M.FileRecord.sha256).join(M.FileRecord, M.FileRecord.id == M.ScannedDossier.tep_id)  # noqa: E731
                                        .where(M.ScannedDossier.dia_ban_id == dia_ban.id, M.ScannedDossier.loai == 'ddk')).all())
    assert [d for d, _ in quet()] == [f'{don["ma"]}/{don["ma"]} - GCN.pdf']
    # ký bù
    ky, moi = b'\x89PNG chu ky', b'%PDF don da ky'
    sha = {'chu_ky': hashlib.sha256(ky).hexdigest(), 'don': hashlib.sha256(moi).hexdigest()}
    for b, s in ((ky, sha['chu_ky']), (moi, sha['don'])):
        assert may_khach.put(f'/api/v1/dia-ban/{dia_ban.id}/tep/{s}', headers=nv, content=b).status_code == 200
    mot = may_khach.get(f'/api/v1/don/{don["id"]}', headers=nv).json()
    r = may_khach.post(f'/api/v1/don/{don["id"]}/ky-bu', headers=nv, json={'phien_ban': mot['phien_ban'], **sha})
    assert r.status_code == 200 and r.json()['trang_thai'] == 'da_chuyen', r.text
    phien.expire_all()
    assert quet() == [(f'{don["ma"]}/{don["ma"]} - GCN.pdf', sha['don'])]
    ht = phien.execute(select(M.DossierFile).where(M.DossierFile.ho_so_id == hs_id)).scalar_one()
    assert phien.get(M.FileRecord, ht.tep_id).sha256 == sha['don'] and phien.get(M.Dossier, hs_id).ket_qua['documents'][0]['sha256'] == sha['don']
    dong = phien.execute(select(M.ReviewRow).where(M.ReviewRow.phien_ocr_id == po_id)).scalar_one()
    assert dong.trang_thai == 'Đã kiểm'
    # máy thợ đang OCR thôn → không hủy được, chưa đổi gì
    v = M.Job(dia_ban_id=dia_ban.id, loai='ocr', khoa_trung='ocr:ddk_mot', trang_thai='dang_lam', tham_so={})
    phien.add(v)
    phien.commit()
    r = may_khach.delete(f'/api/v1/don/{don["id"]}?phien_ban={r.json()["phien_ban"]}', headers=nv)
    assert r.status_code == 409 and r.json()['ma'] == 'dang_ocr'
    v.trang_thai = 'xong'
    phien.commit()
    # hủy
    pb = may_khach.get(f'/api/v1/don/{don["id"]}', headers=nv).json()['phien_ban']
    r = may_khach.delete(f'/api/v1/don/{don["id"]}?phien_ban={pb}', headers=nv)
    assert r.status_code == 200 and r.json()['trang_thai'] == 'huy', r.text
    assert r.json()['go_ocr']['phien'] == [{'phien': 'ddk_mot', 'so_dong': 1}] and r.json()['go_ocr']['ho_so_quet']['bo'] == 1
    phien.expire_all()
    assert quet() == [] and phien.get(M.Dossier, hs_id) is None
    dong = phien.execute(select(M.ReviewRow).where(M.ReviewRow.phien_ocr_id == po_id)).scalar_one()
    assert dong.trang_thai == 'Loại bỏ' and 'đã hủy ở trang Nhập đơn' in dong.ghi_chu
    # gỡ khỏi OCR mang nguồn 'revoke', phần của đơn trong cùng lượt vẫn là sửa tay
    ls = {x.bang: x for x in phien.execute(select(M.History).order_by(M.History.id)).scalars()}
    assert ls['ra_soat_dong'].nguon == 'thu_hoi' and ls['ra_soat_dong'].sau['trang_thai'] == 'Loại bỏ'
    assert ls['don_dkdd'].nguon == 'tay' and ls['don_dkdd'].sau == {'trang_thai': 'huy'} and ls['don_dkdd'].luot == ls['ra_soat_dong'].luot


# ------------------------------------------------------------------------------------------------------------ Lưu vào hồ sơ đơn ĐKĐĐ (18/11/2026)
def _pdf_mau(mau):
    from PIL import Image
    b = io.BytesIO()
    Image.new('RGB', (595, 842), mau).save(b, 'PDF')
    return b.getvalue()


@pytest.fixture
def pdf_that(gia_lap):
    """PDF đơn / trang CCCD thật (một trang mỗi file) — ingest của Bước 4 đọc được số trang."""
    gia_lap.dat('find_browser', co=True)
    gia_lap.dat('pdf_from_html', pdf=b64(_pdf_mau((250, 250, 250))))
    gia_lap.dat('split_pdf', don=b64(_pdf_mau((255, 255, 255))), gt=b64(_pdf_mau((200, 210, 220))))


def _luu_ho_so(kh, h, db, don, don_id=''):
    return kh.post(_url(db, 'luu-ho-so'), headers=h, json={'id': str(don['id']), 'phien_ban': don['phien_ban'], 'don_id': don_id})


def _phien_moi_du_anh(kh, h, db):
    p = kh.post(_url(db, 'phien'), headers=h, json={}).json()
    for loai, du_lieu in (('truoc', _anh()), ('sau', _anh()), ('chu_ky', _chu_ky())):
        assert _nap(kh, h, db, p['id'], loai, du_lieu).status_code == 200
    return p['id']


def test_luu_vao_ho_so_ghi_thang_phien_ddk_da_kiem(may_khach, nv, xem, dia_ban, kho, the_gia, pdf_that, phien):
    """Như hộp Lưu vào hồ sơ đơn ĐKĐĐ trên máy (core/don_phien.write_session): đơn vừa Lưu lên máy chủ → hồ sơ (JSON nguon nhap_don + hai PDF)
    vào phiên ddk_<thôn>, một dòng Biểu 01 "Đã kiểm" (họ tên / số thẻ đọc từ mã QR của phiên đơn), hai PDF vào hồ sơ quét đơn ĐKĐĐ của
    thôn, manifest + tổng kết của phiên; đơn thành Đã chuyển (không việc máy thợ), cột Theo ngày không còn đơn chờ chuyển."""
    from sqlalchemy import select
    from core import don_phien as DP
    don_id = _phien_moi_du_anh(may_khach, nv, dia_ban)
    don = _luu_don(may_khach, nv, dia_ban, don_id)
    assert don.status_code == 201, don.text
    don = don.json()
    assert may_khach.post(_url(dia_ban, 'luu-ho-so'), headers=xem, json={'id': str(don['id']), 'phien_ban': don['phien_ban']}).status_code == 403
    r = _luu_ho_so(may_khach, nv, dia_ban, {**don, 'phien_ban': don['phien_ban'] + 3}, don_id)
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi'
    r = _luu_ho_so(may_khach, nv, dia_ban, don, don_id)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j['trang_thai'] == 'da_chuyen' and j['phien'] == {'phien': 'ddk_mot', 'so_dong': 1} and j['chuyen']['nguon'] == 'nhap_don'
    assert 'viec_id' not in j['chuyen'] and [t['ten'] for t in j['chuyen']['tep']] == [f'{don["ma"]} - GCN.pdf', f'{don["ma"]} - GT.pdf']
    phien.expire_all()
    po = phien.execute(select(M.OcrSession).where(M.OcrSession.dia_ban_id == dia_ban.id, M.OcrSession.ma == 'ddk_mot')).scalar_one()
    assert len(po.manifest['files']) == 2 and po.manifest['don_vi'] == 'Một' and po.tong_ket['loai'] == 'DDK'
    hs = phien.execute(select(M.Dossier).where(M.Dossier.phien_ocr_id == po.id)).scalar_one()
    assert hs.ma == don['ma'] and hs.ket_qua['nguon'] == DP.SOURCE and hs.ket_qua['rows'][0]['_id'] == f'{don["ma"]}#1'
    assert sorted(t.ten for t in phien.execute(select(M.DossierFile).where(M.DossierFile.ho_so_id == hs.id)).scalars()) == [
        f'{don["ma"]} - GCN.pdf', f'{don["ma"]} - GT.pdf']
    dong = phien.execute(select(M.ReviewRow).where(M.ReviewRow.phien_ocr_id == po.id)).scalar_one()
    assert (dong.bang, dong.ma_dong, dong.trang_thai, dong.ghi_chu) == ('ra_soat.xlsx', f'{don["ma"]}#1', 'Đã kiểm', DP.TYPED_FORM_NOTE)
    assert dong.gia_tri['C'] == don['ma'] and dong.gia_tri['I'] == SO_GIA
    ls = phien.execute(select(M.History).where(M.History.nguon == 'nhap_don')).scalars().all()
    assert {(x.bang, x.viec) for x in ls} >= {('ra_soat_dong', 'them'), ('don_dkdd', 'sua')} and len({x.luot for x in ls}) == 1
    quet = sorted(phien.execute(select(M.ScannedDossier.don_vi, M.ScannedDossier.duong).where(M.ScannedDossier.dia_ban_id == dia_ban.id,
                                                                                  M.ScannedDossier.loai == 'ddk')).all())
    assert quet == [('Một', f'{don["ma"]}/{don["ma"]} - GCN.pdf'), ('Một', f'{don["ma"]}/{don["ma"]} - GT.pdf')]
    assert phien.execute(select(M.Job).where(M.Job.dia_ban_id == dia_ban.id, M.Job.loai == 'ocr')).first() is None
    ds = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv).json()
    assert ds['tong']['chua_chuyen'] == 0
    # đã chuyển: không ghi lại
    r = _luu_ho_so(may_khach, nv, dia_ban, j, don_id)
    assert r.status_code == 409 and r.json()['ma'] == 'da_chuyen'
    # hủy đơn → phần ở OCR gỡ như đơn đã chuyển (dòng Loại bỏ, hồ sơ + hồ sơ quét bỏ); lưu lại cùng mã → ID dòng đánh tiếp #2
    h = may_khach.delete(f'/api/v1/don/{j["id"]}?phien_ban={j["phien_ban"]}', headers=nv)
    assert h.status_code == 200 and h.json()['go_ocr']['phien'] == [{'phien': 'ddk_mot', 'so_dong': 1}], h.text
    lai = _luu_don(may_khach, nv, dia_ban, don_id, ma_khach='web-don-lai').json()
    r = _luu_ho_so(may_khach, nv, dia_ban, lai, don_id)
    assert r.status_code == 200, r.text
    phien.expire_all()
    dong = {d.ma_dong: d.trang_thai for d in phien.execute(select(M.ReviewRow).where(M.ReviewRow.phien_ocr_id == po.id)).scalars()}
    assert dong == {f'{don["ma"]}#1': 'Loại bỏ', f'{don["ma"]}#2': 'Đã kiểm'}


def _the_cua_dong(phien):
    from sqlalchemy import select
    phien.expire_all()
    d = phien.execute(select(M.ReviewRow).where(M.ReviewRow.trang_thai == 'Đã kiểm')).scalar_one().gia_tri
    return d.get('I'), (d.get('J') or {}).get('ngay'), d.get('K'), d.get('L')


def test_sua_don_dong_bao_cao_khong_mat_ngay_sinh_gioi_tinh(may_khach, nv, dia_ban, kho, the_gia, pdf_that, phien, gia_lap):
    """22/11/2026: mở đơn đã lưu để sửa chỉ giữ số + họ tên của thẻ nên Lưu vào hồ sơ lần sau mất cột J, K. Nay kết quả đọc thẻ giữ kèm đơn
    (form.cccd) lúc lưu, sửa nhiều lần (không chụp lại thẻ) vẫn đủ — không đọc lại ảnh; trang không nhận ngày sinh (không tự điền Năm sinh
    vào đơn chỉ mở xem)."""
    o_nhap = {**O_NHAP, 'cccd': SO_GIA}
    don_id = _phien_moi_du_anh(may_khach, nv, dia_ban)
    don = _luu_don(may_khach, nv, dia_ban, don_id, o_nhap=o_nhap).json()
    the = {'so': SO_GIA, 'ho_ten': TEN_GIA, 'ngay_sinh': '15/10/1980', 'gioi_tinh': 'Nam', 'dia_chi': 'Thôn 1', 'nguon': 'qr'}
    assert phien.get(M.RegistrationForm, don['id']).form['cccd'] == the
    don = _luu_ho_so(may_khach, nv, dia_ban, don, don_id).json()
    du = (SO_GIA, '1980-10-15', 'Nam', 'Thôn 1')
    assert _the_cua_dong(phien) == du
    doc_the = gia_lap.cac_lan('read_cccd')
    da_doc = len(doc_the)
    for _ in range(2):
        mo = may_khach.post(_url(dia_ban, 'mo-da-luu'), headers=nv, json={'id': str(don['id'])}).json()
        assert mo['phien']['cccd'] == {'so': SO_GIA, 'ho_ten': 'Nguyễn Văn Thử', 'ngay_sinh': '', 'nguon': 'da_luu'}
        p = mo['phien']['id']
        don = _luu_don(may_khach, nv, dia_ban, p, o_nhap=o_nhap, phien_ban=mo['phien_ban'], du_lieu={'ho_ten': f'Nguyễn Văn Sửa {_}'},
                       thon='Hai' if _ else 'Một').json()
        if don['trang_thai'] == 'da_chuyen':                # file đơn giả giống hệt: chỉ lần đổi thôn mới gỡ khỏi phiên
            continue
        don = _luu_ho_so(may_khach, nv, dia_ban, don, p).json()
        assert don['trang_thai'] == 'da_chuyen' and _the_cua_dong(phien) == du
    assert phien.get(M.RegistrationForm, don['id']).form['cccd']['ngay_sinh'] == '15/10/1980'
    assert len(doc_the) == da_doc                           # không đọc lại thẻ


@pytest.mark.parametrize('so_the, ra', [(SO_GIA, (SO_GIA, '1980-10-15', 'Nam', 'Thôn 1')), ('001999999999', (SO_GIA, None, None, None))])
def test_sua_don_cu_chua_giu_ket_qua_doc_thi_doc_lai_the_da_luu(may_khach, nv, dia_ban, kho, the_gia, pdf_that, phien, gia_lap, so_the, ra):
    """Đơn lưu trước 22/11/2026 (không có form.cccd): Lưu vào hồ sơ đọc lại hai mặt thẻ đã lưu, đúng số CCCD của đơn mới dùng; giữ kèm đơn."""
    o_nhap = {**O_NHAP, 'cccd': SO_GIA}
    don = _luu_don(may_khach, nv, dia_ban, _phien_moi_du_anh(may_khach, nv, dia_ban), o_nhap=o_nhap).json()
    d = phien.get(M.RegistrationForm, don['id'])
    d.form = {k: v for k, v in d.form.items() if k != 'cccd'}
    phien.commit()
    mo = may_khach.post(_url(dia_ban, 'mo-da-luu'), headers=nv, json={'id': str(don['id'])}).json()
    don = _luu_don(may_khach, nv, dia_ban, mo['phien']['id'], o_nhap=o_nhap, phien_ban=mo['phien_ban']).json()
    phien.expire_all()
    assert 'cccd' not in phien.get(M.RegistrationForm, don['id']).form
    gia_lap.dat('read_cccd', so=so_the, ho_ten=TEN_GIA, ngay_sinh='15/10/1980', gioi_tinh='Nam', dia_chi='Thôn 1', nguon='qr')
    assert _luu_ho_so(may_khach, nv, dia_ban, don, mo['phien']['id']).status_code == 200
    kq = _the_cua_dong(phien)
    assert kq[:3] == ra[:3] and (kq[3] == 'Thôn 1') == (so_the == SO_GIA)
    assert ('cccd' in phien.get(M.RegistrationForm, don['id']).form) == (so_the == SO_GIA)


def test_sua_don_da_chuyen_doi_thon_thi_doi_phien(may_khach, nv, dia_ban, kho, the_gia, pdf_that, phien):
    """22/11/2026 (đơn đổi địa chỉ Tam Kiệu → Trung Tâm): Lưu thay đổi đơn đã ở phiên ddk_mot sang thôn Hai → cột Theo ngày ghi Hai, hồ sơ
    quét + hồ sơ + dòng rà soát rời ddk_mot (dòng Loại bỏ); Lưu vào hồ sơ ghi dòng Đã kiểm vào ddk_hai."""
    from sqlalchemy import select
    don = _luu_ho_so(may_khach, nv, dia_ban, _luu_don(may_khach, nv, dia_ban).json()).json()
    assert don['thon'] == 'Một' and don['chuyen']['phien'] == 'ddk_mot'
    r = _luu_don(may_khach, nv, dia_ban, phien_ban=don['phien_ban'], thon='Hai')
    assert r.status_code == 200 and r.json()['thon'] == 'Hai' and r.json()['trang_thai'] == 'da_luu', r.text
    assert r.json()['go_ocr']['phien'] == [{'phien': 'ddk_mot', 'so_dong': 1}]
    r = _luu_ho_so(may_khach, nv, dia_ban, r.json())
    assert r.status_code == 200 and r.json()['phien'] == {'phien': 'ddk_hai', 'so_dong': 1}, r.text
    ds = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv).json()['ds']
    assert [(d['id'], d['thon'], d['trang_thai']) for d in ds] == [(don['id'], 'Hai', 'da_chuyen')]
    phien.expire_all()
    dong = phien.execute(select(M.OcrSession.ma, M.ReviewRow.trang_thai).join(M.OcrSession, M.OcrSession.id == M.ReviewRow.phien_ocr_id)).all()
    assert sorted(dong) == [('ddk_hai', 'Đã kiểm'), ('ddk_mot', 'Loại bỏ')]
    assert phien.execute(select(M.OcrSession.ma).join(M.Dossier, M.Dossier.phien_ocr_id == M.OcrSession.id)).scalars().all() == ['ddk_hai']
    assert set(phien.execute(select(M.ScannedDossier.don_vi).where(M.ScannedDossier.loai == 'ddk')).scalars()) == {'Hai'}


def test_luu_vao_ho_so_tu_choi_khi_dang_ocr_hay_trung_ho_so_quet(may_khach, nv, dia_ban, kho, the_gia, pdf_that, phien):
    """Máy thợ đang OCR phiên ddk_<thôn> → 409 dang_ocr; mã đã có trong hồ sơ quét đơn ĐKĐĐ (thôn khác) → 409 trung_ma; không ghi gì, đơn
    vẫn Đã lưu (bấm Chuyển vào OCR được)."""
    from sqlalchemy import func, select
    don = _luu_don(may_khach, nv, dia_ban).json()
    v = M.Job(dia_ban_id=dia_ban.id, loai='ocr', khoa_trung='ocr:ddk_mot', trang_thai='dang_lam', tham_so={})
    phien.add(v)
    phien.commit()
    r = _luu_ho_so(may_khach, nv, dia_ban, don)
    assert r.status_code == 409 and r.json()['ma'] == 'dang_ocr'
    v.trang_thai = 'xong'
    t = M.FileRecord(sha256='a' * 64, co=3)
    phien.add(t)
    phien.flush()
    phien.add(M.ScannedDossier(dia_ban_id=dia_ban.id, loai='ddk', don_vi='Hai', duong=f'{don["ma"]}/{don["ma"]} - GCN.pdf', tep_id=t.id))
    phien.commit()
    r = _luu_ho_so(may_khach, nv, dia_ban, don)
    assert r.status_code == 409 and r.json()['ma'] == 'trung_ma' and 'thôn Hai' in r.json()['loi']
    phien.expire_all()
    assert phien.execute(select(func.count()).select_from(M.ReviewRow)).scalar() == 0
    assert phien.get(M.RegistrationForm, don['id']).trang_thai == 'da_luu'


def test_luu_vao_ho_so_doi_chieu_so_theo_doi(may_khach, nv, dia_ban, kho, the_gia, pdf_that, phien):
    """Dòng đối chiếu sổ theo dõi trong CSDL như Bước 4 (don_dkdd.compare_register) — chỉ các thửa của đơn được dựng thành file sổ."""
    from sqlalchemy import select
    for i, (to, thua, chu) in enumerate((('23', '67', 'Nguyễn Văn Thử'), ('23', '99', 'Khác'))):
        phien.add(M.ParcelTracking(dia_ban_id=dia_ban.id, tab='THEO DÕI', ma_to_thua=f'{to}-{thua}', thu_tu=i,
                                gia_tri={'Số tờ bản đồ': to, 'Số thứ tự thửa đất': thua, 'Chủ sử dụng xác minh': chu}))
    phien.commit()
    don = _luu_don(may_khach, nv, dia_ban, _phien_moi_du_anh(may_khach, nv, dia_ban)).json()
    assert _luu_ho_so(may_khach, nv, dia_ban, don).status_code == 200
    hs = phien.execute(select(M.Dossier)).scalar_one()
    assert 'khớp sổ theo dõi' in hs.ket_qua['rows'][0]['_rel'] and hs.ket_qua['khop_so'] == 1
    # thửa không có trong sổ (lọc ra sổ không dòng nào): cảnh báo như Bước 4 (_luu_don giữ form.than của thửa 67 — đổi sổ cho khỏi khớp)
    for b in phien.execute(select(M.ParcelTracking)).scalars():
        b.gia_tri = {**b.gia_tri, 'Số thứ tự thửa đất': '7' + b.gia_tri['Số thứ tự thửa đất']}
    phien.commit()
    khac = _luu_don(may_khach, nv, dia_ban, ma_khach='web-don-68', du_lieu={'thua': '68'}).json()
    assert _luu_ho_so(may_khach, nv, dia_ban, khac).status_code == 200
    hs = phien.execute(select(M.Dossier).where(M.Dossier.ma == khac['ma'])).scalar_one()
    assert hs.ket_qua['khop_so'] == 0 and any('không có trong sổ theo dõi' in x for x in hs.ket_qua['rows'][0]['_issues'])


# ------------------------------------------------------------------------------------------------------------ dấu phân loại Bước 1
def test_tra_thua_buoc_1(may_khach, xem, dia_ban, phien):
    from core import ban_do as BD
    tra = {'thua': [{'to': '23', 'thua': '67'}, {'to': '23', 'thua': '68'}, {'to': '', 'thua': '1'}]}
    r = may_khach.post(_url(dia_ban, 'thua'), headers=xem, json=tra).json()
    assert r['co_buoc1'] is False and [t['co'] for t in r['thua']] == [None, None, None]
    phien.add(M.ParcelClassification(dia_ban_id=dia_ban.id, tdp='Một', thu_tu_tdp=1, phien='b1', ma_to_thua=BD.parcel_key('23', '67'),
                             gia_tri={'Diện tích': '1436.3', 'Mã loại đất': 'ONT+CLN', 'Tên chủ': 'Lê Thử', 'Sheet nguồn': 'Đất ở'}))
    phien.commit()
    r = may_khach.post(_url(dia_ban, 'thua'), headers=xem, json={'thua': [{'to': '023', 'thua': ' 67 '}, {'to': '23', 'thua': '68'}]})
    assert r.status_code == 200 and 'no-store' in r.headers['cache-control']
    a, b = r.json()['thua']
    assert r.json()['co_buoc1'] is True and a['co'] is True and b['co'] is False
    assert (a['dien_tich'], a['loai_dat'], a['chu'], a['tdp'], a['to']) == ('1436,3', 'ONT+CLN', 'Lê Thử', 'Một', '023')


# ------------------------------------------------------------------------------------------------------------ Chỉ in CCCD (29/12/2026)
def test_chi_in_cccd_anh_the_pdf_va_gan(may_khach, nv, xem, dia_ban, kho, the_gia, pdf_gia):
    """Tab Chỉ in CCCD: ảnh mặt thẻ đã cắt lấy qua anh-the, PDF mỗi người một trang A4 hai mặt cỡ thật (xoay/cắt theo chỉnh),
    Lưu kèm người chép hai mặt sang đơn đang nhập ở form; quyền xem không gọi được, mặt chưa chụp 404, không ảnh thì PDF 422."""
    p = may_khach.post(_url(dia_ban, 'phien'), headers=nv, json={}).json()
    assert _nap(may_khach, nv, dia_ban, p['id'], 'truoc', _anh()).status_code == 200
    assert _nap(may_khach, nv, dia_ban, p['id'], 'sau', _anh()).status_code == 200
    r = may_khach.get(_url(dia_ban, 'anh-the/truoc'), headers=nv, params={'don_id': p['id']})
    assert r.status_code == 200 and r.headers['content-type'].startswith('image/jpeg') and 'no-store' in r.headers['cache-control']
    assert may_khach.get(_url(dia_ban, 'anh-the/truoc'), headers=xem, params={'don_id': p['id']}).status_code == 403
    trong = may_khach.post(_url(dia_ban, 'phien'), headers=nv, json={}).json()
    r = may_khach.get(_url(dia_ban, 'anh-the/sau'), headers=nv, params={'don_id': trong['id']})
    assert r.status_code == 404 and r.json()['ma'] == 'chua_co_anh'
    # PDF: hai người (một đủ hai mặt xoay/cắt mặt trước, một chưa có ảnh bị bỏ), HTML gửi trình duyệt có đúng một trang
    than = {'trang': [{'don_id': p['id'], 'truoc': {'xoay': 90, 'phong': 2, 'dx': 0.5, 'dy': 0}, 'sau': {}},
                      {'don_id': trong['id'], 'truoc': {}, 'sau': {}}]}
    r = may_khach.post(_url(dia_ban, 'chi-in-cccd/pdf'), headers=nv, json=than)
    assert r.status_code == 200 and r.content == PDF_GIA and 'CCCD.pdf' in r.headers['content-disposition']
    html = pdf_gia[-1]
    assert html.count('class="trang"') == 1 and html.count('data:image/jpeg;base64,') == 2 and '85.6mm' in html
    r = may_khach.post(_url(dia_ban, 'chi-in-cccd/pdf'), headers=nv, json={'trang': [{'don_id': trong['id']}]})
    assert r.status_code == 422 and 'Chưa có ảnh CCCD' in r.json()['loi']
    # Lưu kèm người: đơn form (trong) nhận hai mặt của p, xử lý/đọc lại ngay trong trả lời
    r = may_khach.post(_url(dia_ban, 'chi-in-cccd/gan'), headers=nv, json={'tu_don_id': p['id'], 'den_don_id': trong['id']})
    assert r.status_code == 200, r.text
    t = r.json()
    assert t['id'] == trong['id'] and set(t['anh']) == {'truoc', 'sau'} and t['cccd']['ho_ten'] == TEN_GIA
    r = may_khach.post(_url(dia_ban, 'chi-in-cccd/gan'), headers=nv, json={'tu_don_id': '999999', 'den_don_id': trong['id']})
    assert r.status_code == 404


def test_chi_in_cccd_hop_cat_va_chuan_chinh():
    """Hộp cắt/chuẩn hóa chỉnh mặt của máy chủ khớp công thức chi-in-cccd.ts của trang."""
    assert ND._crop_box(1000, 600, 1, 0, 0) == (0, 0, 1000, 600)
    assert ND._crop_box(1000, 600, 2, 0.5, -0.5) == (500, 0, 1000, 300)
    assert ND._clamp_adjustment(ND.ChinhMatVao(xoay=-90, phong=9, dx=2, dy=-2)) == (270, 3.0, 0.5, -0.5)
    from PIL import Image
    xoay = ND._adjusted_card_image(_anh('JPEG', (200, 100)), ND.ChinhMatVao(xoay=90))
    assert Image.open(io.BytesIO(xoay)).size == (100, 200)
    cat = ND._adjusted_card_image(_anh('JPEG', (200, 100)), ND.ChinhMatVao(phong=2))
    assert Image.open(io.BytesIO(cat)).size == (100, 50)
