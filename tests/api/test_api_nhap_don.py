"""API trang Nhập đơn đăng ký — danh sách kiểm 04 "Bổ sung sau soát" mục D (ND-01…ND-26, C-01…C-06); tương đương các test AppTest của
tests/test_nhap_don.py (test_trang_xem_truoc_in_don_va_don_moi, test_trang_chua_co_danh_sach_thon, test_trang_bao_loi_khi_thieu_mau).
Chỉ dữ liệu giả."""

import io
import json
from datetime import date
from urllib.parse import unquote

import pytest
from docx import Document

import config
from core import don_dang_ky as DD
from api.routers import nhap_don as R

URL = '/api/nhap-don'


@pytest.fixture
def co_thon(dia_ban_tam):
    (dia_ban_tam.DIA_BAN_DIR / 'thon.json').write_text(json.dumps({'thon': ['An Đức', 'Chợ Sa']}, ensure_ascii=False), encoding='utf-8')
    return dia_ban_tam


def _don(mau='dat_o', **kw):
    return {'mau': mau, 'du_lieu': {'ho_ten': 'nguyễn  văn thử', 'dia_chi': 'Thôn Chợ Sa, p, t', 'thua': '67', 'to': '23',
                                    'giay_to': ['CCCD', '', ''], **kw}}


def _anh_chup(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob('*'))


def test_mac_dinh_theo_dia_ban(co_thon, may):
    d = may.get(f'{URL}/mac-dinh').json()
    assert d['dia_chi_thon'] == ['Thôn An Đức, p, t', 'Thôn Chợ Sa, p, t'] and 'khac' not in d      # ND-17; mục "Khác — gõ tay…" bỏ 11/11/2026
    assert d['giay_to_mac_dinh'] == ['CCCD', '', ''] and d['hom_nay'] == date.today().isoformat()                   # ND-15
    assert [m['ma'] for m in d['mau']] == ['dat_o', 'nn1', 'nnN'] and d['mau'][0]['nhan'] == 'Đất ở'
    assert [m for m, _ in d['loai_dat']['dat_o']][:2] == ['ONT', 'ODT'] and 'CLN' in {m for m, _ in d['loai_dat']['dat_o']}   # ND-18, #138
    assert d['loai_dat']['nn1'] == d['loai_dat']['nnN'] and len(d['loai_dat']['nn1']) > 3
    assert d['loai_dat_mac_dinh']['nn1'] == '' and d['thoi_han'] == ['Lâu dài', '-/-'] and d['nguon_goc']
    assert 'kinh_gui' not in d and 'dia_danh' not in d and d['dien_thoai'] is True        # PR #158: Kính gửi / địa danh / ngày theo địa bàn
    assert d['goi_y_to'].split('\n')[1] == 'Địa bàn chưa có bảng quy đổi tờ: tờ cũ giữ nguyên số.'   # t/p không có trong QUY_DOI_TO


def test_chua_co_thon(dia_ban_tam, may):
    d = may.get(f'{URL}/mac-dinh').json()
    assert d['dia_chi_thon'] == [] and d['dia_chi_mac_dinh'] == ''                                                 # ND-20


def test_dia_chi_mac_dinh_theo_thon_dang_chon(co_thon, may):
    """11/11/2026 (người dùng: "địa bàn có chọn thôn rồi thì tự fill"): mac-dinh trả địa chỉ 2 cấp của thôn đang chọn ở thanh bên —
    đúng một phần tử của dia_chi_thon (SPA tự điền hai ô địa chỉ còn trống); cả xã → ''."""
    assert may.get(f'{URL}/mac-dinh').json()['dia_chi_mac_dinh'] == ''                                              # (cả xã)
    assert may.put('/api/thon/dang-chon', json={'tdp': 'chợ sa'}).json()['tdp'] == 'Chợ Sa'
    d = may.get(f'{URL}/mac-dinh').json()
    assert d['dia_chi_mac_dinh'] == 'Thôn Chợ Sa, p, t' == d['dia_chi_thon'][1]
    assert may.put('/api/thon/dang-chon', json={'tdp': ''}).json()['tdp'] == ''
    assert may.get(f'{URL}/mac-dinh').json()['dia_chi_mac_dinh'] == ''


def test_tra_thua_trong_danh_sach_phan_loai(co_thon, may):
    """11/11/2026: ✓ / ✗ cạnh ô tờ / thửa theo PHAN_LOAI_DAT.xlsx của phiên Bước 1 (gộp mọi TDP như trang Bản đồ); khóa chuẩn hóa
    ("01", " 4 "); thiếu tờ / thửa hay địa bàn chưa có Bước 1 → co None; không ghi gì."""
    from test_bao_cao_ngay import THUA, _phan_loai_gia
    hoi = lambda ds: may.post(f'{URL}/thua', json={'thua': ds}).json()
    d = hoi([{'to': '1', 'thua': '1'}])
    assert d['co_buoc1'] is False and d['loi'] == '' and d['thua'] == [{'to': '1', 'thua': '1', 'co': None, 'tdp': '', 'sheet': '', 'chu': '',
                                                                        'dien_tich': '', 'loai_dat': ''}]
    _phan_loai_gia(co_thon.thu_muc_dot('p1')['PHAN_LOAI'], 'Bích Động', THUA)
    truoc = _anh_chup(co_thon.DATA_ROOT)
    d = hoi([{'to': '1', 'thua': '1'}, {'to': '01', 'thua': ' 4 '}, {'to': '1', 'thua': '9'}, {'to': '', 'thua': '1'}, {'to': '12A', 'thua': '3'}])
    assert d['co_buoc1'] is True and d['loi'] == ''
    assert [t['co'] for t in d['thua']] == [True, True, False, None, False]
    assert d['thua'][0] == {'to': '1', 'thua': '1', 'co': True, 'tdp': 'Bích Động', 'sheet': 'Đất ở - Có chủ', 'chu': 'NGUYEN A',
                            'dien_tich': '100', 'loai_dat': 'ONT'}                     # diện tích / mã loại đất để SPA tự điền
    assert d['thua'][1]['to'] == '01' and d['thua'][1]['thua'] == ' 4 ' and d['thua'][1]['chu'] == 'UBND X'
    assert d['thua'][2]['sheet'] == '' and d['thua'][2]['dien_tich'] == '' and _anh_chup(co_thon.DATA_ROOT) == truoc
    assert hoi([]) == {'co_buoc1': True, 'loi': '', 'thua': []}
    from api.routers import nhap_don as R
    assert [R._dien_tich_don(x) for x in ('1436.3', '300.0', 300, 1436.3, '1.436,3', '150,5', '', 'abc', None)] == \
        ['1436,3', '300', '300', '1436,3', '1436,3', '150,5', '', 'abc', '']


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
    assert f'Kính gửi: {DD.kinh_gui_mac_dinh()}' in chu                                                           # ND-08, PR #158: theo địa bàn
    assert _anh_chup(co_thon.DATA_ROOT) == truoc


def test_thong_bao_ket_qua_xem_truoc_word_pdf_ten(co_thon, may):
    """16/11/2026 (Phụ lục 01): giay 'tb' → Thông báo kết quả đăng ký đất đai dựng từ cùng các ô (Times New Roman); số / ngày / nội
    dung xác nhận / nơi nhận theo ô tb; ngày sai → 422; Word tên ThongBao_…; không ghi gì."""
    truoc = _anh_chup(co_thon.DATA_ROOT)
    than = {**_don(nam_sinh='1970'), 'giay': 'tb', 'tb': {'so': '7', 'ngay': '2026-11-16', 'xac_nhan': '- Đã kiểm tra thực địa.'}}
    d = may.post(f'{URL}/xem-truoc', json=than).json()
    h = d['html']
    assert d['ten_file'] == 'ThongBao_nguyễn_văn_thử_To23_Thua67.docx'
    assert 'THÔNG BÁO KẾT QUẢ ĐĂNG KÝ ĐẤT ĐAI' in h and 'Số: 7/TB-ĐKĐĐ' in h and 'NGUYỄN VĂN THỬ, năm sinh: 1970' in h
    assert '- Đã kiểm tra thực địa.' in h and "font-family: 'Times New Roman', serif" in h and 'ĐƠN ĐĂNG KÝ' not in h
    r = may.post(f'{URL}/word', json=than)
    assert r.status_code == 200 and unquote(r.headers['content-disposition'].split("utf-8''")[1]) == 'ThongBao_nguyễn_văn_thử_To23_Thua67.docx'
    r = may.post(f'{URL}/xem-truoc', json={**than, 'tb': {'ngay': '16/11/2026'}})
    assert r.status_code == 422 and r.json()['truong'] == 'tb.ngay'
    assert may.post(f'{URL}/xem-truoc', json={**than, 'giay': 'khac'}).status_code == 422
    assert _anh_chup(co_thon.DATA_ROOT) == truoc


def test_nhieu_thua_hai_to_va_khac_go_tay(co_thon, may):
    thua = [{'thua': '1', 'to': '201', 'dia_chi': 'Thôn An Đức, p, t', 'dien_tich': '300', 'loai_dat': 'luc', 'thoi_han': '50 năm'},
            {'thua': '', 'to': ''}]
    d = may.post(f'{URL}/xem-truoc', json=_don('nnN', cac_thua=thua, thua='bỏ qua')).json()
    assert d['html'].count('<div class="to">') == 2 and 'LUC' in d['html'] and d['ten_file'] == 'Don_nguyễn_văn_thử_1_thua.docx'   # ND-09
    d = may.post(f'{URL}/xem-truoc', json=_don(dia_chi='Số 5, phường Thử, tỉnh Thử')).json()                        # chữ gõ tay ngoài danh sách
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
    for than, truong in ((_don('khac'), 'mau'), (_don(ho_ten='{{HO_TEN}}'), 'du_lieu'), ({**_don(), 'don_id': '../x'}, 'don_id')):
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
    assert d['dia_ban'] == 'bac_ninh/cam_ly'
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


# ------------------------------------------------------------------------------------------------ CCCD + chữ ký từ điện thoại (PR #158)
# Ảnh tổng hợp (PIL), số / tên bịa; ảnh ghi thẳng vào phiên đơn như máy chủ tiếp nhận đã nhận (không chạy OpenCV / RapidOCR).
SO_GIA, TEN_GIA = '001234567890', 'Nguyễn Văn Thử'


def _jpeg(mau=(225, 235, 245)):
    from PIL import Image
    b = io.BytesIO()
    Image.new('RGB', (856, 540), mau).save(b, 'JPEG')
    return b.getvalue()


def _chu_ky():
    from PIL import Image, ImageDraw
    k = Image.new('RGBA', (600, 200), (0, 0, 0, 0))
    ImageDraw.Draw(k).line([(30, 150), (200, 40), (380, 170)], fill=(0, 0, 0, 255), width=7)
    b = io.BytesIO()
    k.save(b, 'PNG')
    return b.getvalue()


def _kho_don(dia_ban_tam):
    from may_chu import don as DON
    return DON.KhoDon(dia_ban_tam.HE_THONG_TIEP_NHAN)


def _gui(kd, id_, *loai, doc_lai=None):
    """Như máy chủ tiếp nhận nhận ảnh điện thoại gửi: ghi ảnh + phien.json (rev + 1); mặt thẻ kèm kết quả đọc QR giả."""
    for l in loai:
        b = _chu_ky() if l == 'chu_ky' else _jpeg()
        kq = None if l == 'chu_ky' else ({'so': SO_GIA, 'ho_ten': TEN_GIA, 'nguon': 'qr'} if doc_lai is None else doc_lai)
        kd._ghi_anh(kd.goc / id_, id_, l, b, 10, 10, l != 'chu_ky', kq)


@pytest.fixture
def du_luu(co_thon):
    """Địa bàn đủ để Lưu vào hồ sơ: thôn (co_thon) + mã xã."""
    (co_thon.DIA_BAN_DIR / 'dia_ban.json').write_text(json.dumps({'ma_xa': '07519'}), encoding='utf-8')
    return co_thon


@pytest.fixture
def pdf_gia(monkeypatch, tmp_path):
    """pdf_tu_html giả: PDF 2 trang (trang đơn + trang CCCD) — không chạy Edge / Chrome; ghi lại HTML mỗi lần gọi."""
    from conftest import pdf_gia as tao
    goi = []
    b = tao(tmp_path / 'gia.pdf', pages=2).read_bytes()
    monkeypatch.setattr(DD, 'pdf_tu_html', lambda h, **k: goi.append(h) or b)
    return goi


def test_phien_don_mo_dat_lai_va_hoi(co_thon, may):
    """Mỗi tab một phiên đơn, là đơn đang mở của máy; tab khác mở → mất quyền, mở lại bằng id cũ; id sai 422, phiên đã đóng 404."""
    a = may.post(f'{URL}/dien-thoai/phien', json={}).json()
    assert a['dang_mo'] and a['rev'] == 0 and not a['du'] and a['cccd'] == {'so': '', 'ho_ten': '', 'ngay_sinh': '', 'nguon': ''}
    b = may.post(f'{URL}/dien-thoai/phien', json={}).json()                      # tab thứ hai
    assert b['id'] != a['id'] and not may.get(f'{URL}/dien-thoai/phien', params={'id': a['id']}).json()['dang_mo']
    assert may.post(f'{URL}/dien-thoai/phien', json={'id': a['id']}).json() == a
    assert _kho_don(co_thon).hien_tai() == a['id']
    for la in ('../../etc', 'ABCDEF0123456789', 'x' * 16):
        r = may.get(f'{URL}/dien-thoai/phien', params={'id': la})
        assert r.status_code == 422 and r.json()['truong'] == 'id', la
        assert may.post(f'{URL}/dien-thoai/phien', json={'id': la}).status_code == 422
    r = may.get(f'{URL}/dien-thoai/phien', params={'id': '0' * 16})
    assert r.status_code == 404 and r.json()['ma'] == 'khong_co'
    c = may.post(f'{URL}/dien-thoai/phien', json={'id': '0' * 16}).json()       # phiên đã bị dọn → phiên mới
    assert c['id'] not in (a['id'], b['id'], '0' * 16) and c['dang_mo']


def test_anh_dien_thoai_vao_dung_don(co_thon, may):
    """Ảnh của phiên trong thân → chữ ký + trang CCCD trên bản xem trước / Word; phiên khác (Đơn mới) không có ảnh của người trước."""
    kd = _kho_don(co_thon)
    a = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    _gui(kd, a, 'truoc')
    t = may.get(f'{URL}/dien-thoai/phien', params={'id': a}).json()
    assert t['rev'] == 1 and t['co_cccd'] and not t['du'] and not t['chua_doc'] and t['cccd']['so'] == SO_GIA
    _gui(kd, a, 'sau', 'chu_ky')
    t = may.get(f'{URL}/dien-thoai/phien', params={'id': a}).json()
    assert t['du'] and t['rev'] == 3 and 'tep' not in json.dumps(t)                                   # không đường dẫn / tên file
    h = may.post(f'{URL}/xem-truoc', json={**_don(), 'don_id': a, 'don_rev': 3}).json()['html']
    assert h.count('<img') == 3 and h.count('<div class="to">') == 2                                  # chữ ký + hai mặt thẻ, trang CCCD
    w = may.post(f'{URL}/word', json={**_don(), 'don_id': a})
    assert w.status_code == 200 and len(Document(io.BytesIO(w.content)).inline_shapes) == 3
    b = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']                                    # Đơn mới
    assert '<img' not in may.post(f'{URL}/xem-truoc', json={**_don(), 'don_id': b}).json()['html']
    assert '<img' not in may.post(f'{URL}/xem-truoc', json={**_don(), 'don_id': '0' * 16}).json()['html']    # phiên đã đóng


def test_chua_doc_duoc_cccd(co_thon, may):
    a = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    _gui(_kho_don(co_thon), a, 'truoc', doc_lai={})
    assert may.get(f'{URL}/dien-thoai/phien', params={'id': a}).json()['chua_doc']


def test_dien_thoai_chi_che_do_may(co_thon, may, dv, monkeypatch):
    """Chế độ kho: Lưu vào hồ sơ → 409 chi_che_do_may trước cổng kho (không chạm Drive). Phiên đơn + ảnh của nó dùng được cả chế
    độ kho (16/11/2026 — Nơi làm = Máy chủ trung tâm nạp ảnh điện thoại gửi máy chủ vào phiên): xem trước có chữ ký của phiên."""
    a = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    _gui(_kho_don(co_thon), a, 'chu_ky')
    monkeypatch.setattr(dv.kho, 'tren_kho', lambda: True)
    monkeypatch.setattr(dv.kho, 'trang_thai', lambda: {'che_do': 'drive', 'da_dang_nhap': False, 'dang_cho_dang_nhap': False})
    for phuong, u, than in (('post', 'luu-ho-so/kiem', _don()), ('post', 'luu-ho-so', _don())):
        kw = {'json': than} if than is not None else {}
        r = getattr(may, phuong)(f'{URL}/{u}', **kw)
        assert r.status_code == 409 and r.json()['ma'] == 'chi_che_do_may', (u, r.json())
    from api.routers import nhap_don as R
    assert set(R.anh_don(dv, R.Don(**_don(), don_id=a))) == {'chu_ky'}


def test_xuat_pdf(co_thon, may, pdf_gia, monkeypatch):
    r = may.post(f'{URL}/pdf', json=_don())
    assert r.status_code == 200 and r.content.startswith(b'%PDF') and r.headers['cache-control'] == 'no-store'
    assert unquote(r.headers['content-disposition'].split("utf-8''")[1]) == 'Don_nguyễn_văn_thử_To23_Thua67.pdf'
    assert '<title>Don_nguyễn_văn_thử_To23_Thua67</title>' in pdf_gia[0]

    def hong(h, **k):
        raise DD.LoiPdf('Không thấy Microsoft Edge / Google Chrome trên máy để tạo PDF')
    monkeypatch.setattr(DD, 'pdf_tu_html', hong)
    r = may.post(f'{URL}/pdf', json=_don())
    assert r.status_code == 422 and r.json()['ma'] == 'loi_pdf' and 'Edge' in r.json()['loi']


def _du_anh(dia_ban_tam, may):
    a = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    _gui(_kho_don(dia_ban_tam), a, 'truoc', 'sau', 'chu_ky')
    return a


def test_kiem_luu(du_luu, may):
    a = _du_anh(du_luu, may)
    d = may.post(f'{URL}/luu-ho-so/kiem', json={**_don(dia_chi_thua='Thôn Chợ Sa, p, t'), 'don_id': a}).json()
    assert d == {'ma': 'CHUACOGIAY_07519_23_67', 'thon': ['An Đức', 'Chợ Sa'], 'thon_mac_dinh': 'Chợ Sa', 'thieu': [],
                 'anh': {'chu_ky': True, 'truoc': True, 'sau': True}, 'canh_bao': [], 'da_co': None, 'sua': None}
    d = may.post(f'{URL}/luu-ho-so/kiem', json=_don('nnN', cac_thua=[{'thua': '5', 'to': '9', 'dia_chi': 'Thôn An Đức, p, t'}])).json()
    assert d['ma'] == 'CHUACOGIAY_07519_9_5' and d['thon_mac_dinh'] == 'An Đức' and d['thieu'] == []     # 11/11/2026: thiếu ảnh không chặn
    assert d['anh'] == {'chu_ky': False, 'truoc': False, 'sau': False} and d['canh_bao'] == [R.CANH_BAO_CHU_KY, R.CANH_BAO_THE]
    (du_luu.DIA_BAN_DIR / 'dia_ban.json').write_text('{}', encoding='utf-8')
    (du_luu.DIA_BAN_DIR / 'thon.json').unlink()
    d = may.post(f'{URL}/luu-ho-so/kiem', json={**_don(), 'don_id': a}).json()
    assert d['ma'] == '' and d['thieu'] == [f'Địa bàn chưa khai mã xã — {config.cau_khai_dia_ban("ma_xa")}',
                                            f'Địa bàn chưa có danh sách thôn — {config.cau_khai_dia_ban("thon")}']


def test_luu_ho_so_ghi_hai_pdf_va_khong_de(du_luu, may, pdf_gia):
    a = _du_anh(du_luu, may)
    than = {**_don(), 'don_id': a, 'thon': 'Chợ Sa'}
    r = may.post(f'{URL}/luu-ho-so', json=than)
    assert r.status_code == 200, r.json()
    assert r.json()['ma'] == 'CHUACOGIAY_07519_23_67'
    assert r.json()['duong_dan'] == 'dau_vao/bieu_mau_da_ky/Chợ Sa/CHUACOGIAY_07519_23_67'   # thư mục Bước 4 --loai ddk đọc (11/11/2026)
    goc = du_luu.thu_muc_nguon_ddk('Chợ Sa', du_luu.INPUT_BIEU_MAU_DA_KY) / 'CHUACOGIAY_07519_23_67'
    assert sorted(p.name for p in goc.iterdir()) == ['CHUACOGIAY_07519_23_67 - GCN.pdf', 'CHUACOGIAY_07519_23_67 - GT.pdf']
    assert not (du_luu.INPUT_HO_SO / 'Chợ Sa').exists()                              # không vào ho_so_quet/ (Bước 4 thường nhận nhầm GCN)
    # 11/11/2026: ghi thẳng vào phiên ddk_cho_sa — JSON + dòng Biểu 01 Đã kiểm (họ tên / số theo thẻ điện thoại đọc), không OCR lại
    from ocr import review
    assert r.json()['phien'] == {'phien': 'ddk_cho_sa', 'so_dong': 1, 'ra_soat': 'ra_soat.xlsx',
                                 'json': 'dot/ddk_cho_sa/ho_so/CHUACOGIAY_07519_23_67/CHUACOGIAY_07519_23_67.json'} and r.json()['loi_phien'] == ''
    td = du_luu.thu_muc_dot('ddk_cho_sa')
    dong = review.read_review(td['RA_SOAT'], full=True)
    assert [(x['_id'], x['_trang_thai'], x['H'], x['I'], x['T'], x['U']) for x in dong] == \
        [('CHUACOGIAY_07519_23_67#1', review.STATUS_DA, TEN_GIA, SO_GIA, '23', '67')]
    assert (td['HO_SO'] / 'CHUACOGIAY_07519_23_67' / 'CHUACOGIAY_07519_23_67 - GT.pdf').exists()
    assert du_luu.tinh_trang_ddk('Chợ Sa')['da_ocr'] == {'CHUACOGIAY_07519_23_67': ['ddk_cho_sa']}
    assert pdf_gia[0].count('<img') == 3                                           # PDF dựng từ đơn có chữ ký + trang CCCD
    truoc = _anh_chup(du_luu.DIA_BAN_DIR)
    r = may.post(f'{URL}/luu-ho-so', json=than)                                     # bấm lại: trùng mã → không đè
    assert r.status_code == 409 and r.json()['ma'] == 'trung_ma' and 'cột Theo ngày' in r.json()['loi']   # sổ đơn còn đơn cùng mã
    assert len(pdf_gia) == 1                                                        # trùng báo trước khi dựng PDF (sau soát #161)
    assert _anh_chup(du_luu.DIA_BAN_DIR) == truoc


def test_luu_trung_theo_so_don_khi_thu_muc_bi_xoa_tay(du_luu, may, pdf_gia):
    """12/11/2026 (Cẩm Lý, mã CHUACOGIAY_07519_74_308): thư mục hồ sơ trong bieu_mau_da_ky và thư mục kết quả trong phiên bị xóa tay rồi
    lưu lại cùng mã thì trước đây qua được — hai đơn cùng mã, dòng báo cáo cũ còn "Đã kiểm". Nay sổ đơn đã lưu còn đơn cùng mã → 409
    trung_ma chỉ sang sửa / xóa đơn ở cột Theo ngày (kể cả lưu sang thôn khác, kể cả đổi mã của đơn khác thành mã này), chưa ghi gì;
    xóa đơn (menu chuột phải của hàng đơn) rồi lưu lại thì được. Thư mục có sẵn mà sổ đơn không có đơn → vẫn câu "Đã có thư mục" như trước."""
    import shutil
    from ocr import review
    a = _du_anh(du_luu, may)
    than = {**_don(), 'don_id': a, 'thon': 'Chợ Sa'}
    id_a = may.post(f'{URL}/luu-ho-so', json=than).json()['da_luu_id']
    goc = du_luu.thu_muc_nguon_ddk('Chợ Sa', du_luu.INPUT_BIEU_MAU_DA_KY)
    td = du_luu.thu_muc_dot('ddk_cho_sa')
    shutil.rmtree(goc / MA)                                                         # xóa tay cả hai thư mục
    shutil.rmtree(td['HO_SO'] / MA)
    truoc = _anh_chup(du_luu.DIA_BAN_DIR)
    for thon in ('Chợ Sa', 'An Đức'):
        r = may.post(f'{URL}/luu-ho-so', json={**than, 'thon': thon})
        assert r.status_code == 409 and r.json()['ma'] == 'trung_ma', r.json()
        assert 'cột Theo ngày' in r.json()['loi'] and 'thôn Chợ Sa' in r.json()['loi'] and MA in r.json()['loi']
    assert _anh_chup(du_luu.DIA_BAN_DIR) == truoc and len(pdf_gia) == 1 and len(may.get(f'{URL}/da-luu').json()['ds']) == 1
    b = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']                   # đơn khác, sửa thành mã của đơn đầu → cũng chặn
    id_b = may.post(f'{URL}/luu-ho-so', json={**_don(thua='99'), 'don_id': b, 'thon': 'Chợ Sa'}).json()['da_luu_id']
    p = may.post(f'{URL}/da-luu/mo', json={'id': id_b}).json()['phien']['id']
    r = may.post(f'{URL}/luu-ho-so', json={**_don(), 'don_id': p, 'thon': 'Chợ Sa', 'sua_id': id_b})
    assert r.status_code == 409 and r.json()['ma'] == 'trung_ma' and 'cột Theo ngày' in r.json()['loi']
    (goc / 'CHUACOGIAY_07519_23_68').mkdir()                                        # thư mục có sẵn, sổ đơn không có đơn
    r = may.post(f'{URL}/luu-ho-so', json={**_don(thua='68'), 'don_id': a, 'thon': 'Chợ Sa'})
    assert r.status_code == 409 and r.json()['ma'] == 'trung_ma' and 'Đã có thư mục' in r.json()['loi']
    assert may.post(f'{URL}/da-luu/xoa', json={'id': id_a}).status_code == 200      # cách đúng: xóa đơn rồi lưu lại
    r = may.post(f'{URL}/luu-ho-so', json=than)
    assert r.status_code == 200, r.json()
    assert [(i, tt) for i, tt, *_ in _dong_phien(du_luu, 'ddk_cho_sa') if i.startswith(MA)] == \
        [(f'{MA}#1', review.STATUS_LOAI), (f'{MA}#2', review.STATUS_DA)]


def test_luu_ho_so_tu_choi_khong_ghi_gi(du_luu, may, may_khac, dv, kich_ban, pdf_gia):
    """409 ngữ cảnh lệch, 423 đang chạy việc / đang khóa, 422 thiếu ảnh / mã / thôn sai — không file nào được ghi, không tạo PDF."""
    a = _du_anh(du_luu, may)
    chup = lambda: [_anh_chup(du_luu.DIA_BAN_DIR), _anh_chup(du_luu.HE_THONG_TIEP_NHAN)]      # (việc thử ghi log / kịch bản ngoài hai chỗ này)
    ok = {**_don(), 'don_id': a, 'thon': 'Chợ Sa'}
    truoc = chup()
    for than, truong in (({**ok, 'don_id': '..\\x'}, 'don_id'), ({**ok, 'thon': 'Không Có'}, 'thon'),
                         ({**ok, 'thon': '../An Đức'}, 'thon'), ({**ok, 'thon': ''}, 'thon'),
                         ({**_don(thua=''), 'don_id': a, 'thon': 'Chợ Sa'}, 'ma'), ({**ok, 'mau': 'khac'}, 'mau')):
        r = may.post(f'{URL}/luu-ho-so', json=than)
        assert r.status_code == 422 and r.json()['truong'] == truong, (than, r.json())
    with dv.khoa.giu(f'nhap_don:luu:{dv.root}'):
        r = may.post(f'{URL}/luu-ho-so', json=ok)
        assert r.status_code == 423 and r.json()['ma'] == 'dang_khoa'
    dv.viec.chay('thu', 'Bước 4', kich_ban('ngu.py', 'import time\ntime.sleep(20)\n'), [], dia_ban='t/p')
    try:
        r = may.post(f'{URL}/luu-ho-so', json=ok)
        assert r.status_code == 423 and r.json()['ma'] == 'dang_chay_viec'
    finally:
        dv.viec.runner.stop()
    assert chup() == truoc and pdf_gia == []
    du_luu.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=du_luu.DATA_ROOT)
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'})
    truoc = chup()
    for u, than in (('luu-ho-so', ok), ('dien-thoai/phien', {})):
        r = may_khac.post(f'{URL}/{u}', json=than)
        assert r.status_code == 409 and r.json()['ma'] == 'ngu_canh_doi', u
    assert chup() == truoc and pdf_gia == []


@pytest.mark.ma_nguon
def test_ma_nguon_khong_chua_ky_tu_la():
    """Mẫu lọc ký tự lạ viết bằng escape, không chứa U+FFFE / U+FFFF thật trong file (công cụ / trình soạn có thể làm hỏng)."""
    from pathlib import Path
    f = Path(__file__).resolve().parents[2] / 'ui' / 'core' / 'nhap_don_form.py'      # mẫu lọc chung của 8501 và máy chủ trung tâm (16/11/2026)
    b = f.read_bytes()
    assert '\ufffe'.encode() not in b and '\uffff'.encode() not in b
    assert rb'\ufffe\uffff' in b


def test_loi_file_khi_tao_pdf_va_luu_khong_500(du_luu, may, monkeypatch, tmp_path):
    """Sau soát #161: OSError của lõi (thư mục tạm Edge còn giữ, đổi tên bị từ chối, ổ đầy) và PDF pypdf không đọc được → 422 / 423 câu
    tiếng Việt (như trang Streamlit bắt OSError), không 500 câu chung; không thư mục hồ sơ nào được tạo."""
    a = _du_anh(du_luu, may)
    ok = {**_don(), 'don_id': a, 'thon': 'Chợ Sa'}

    def bi_giu(h, **k):
        raise PermissionError(32, 'The process cannot access the file', str(tmp_path / 'gtdd_don_x' / 'don.pdf'))
    monkeypatch.setattr(DD, 'pdf_tu_html', bi_giu)
    for u, than in (('pdf', _don()), ('luu-ho-so', ok)):
        r = may.post(f'{URL}/{u}', json=than)
        assert r.status_code == 423 and r.json()['ma'] == 'file_dang_mo' and r.json()['loi'].startswith('Không tạo được PDF:'), u
        assert '.py' not in r.json()['loi'] and 'Traceback' not in r.json()['loi']
    monkeypatch.setattr(DD, 'pdf_tu_html', lambda h, **k: b'%PDF-1.4 hong')       # PDF cụt: pypdf không đọc được
    r = may.post(f'{URL}/luu-ho-so', json=ok)
    assert r.status_code == 422 and r.json()['ma'] == 'loi_pdf'
    from conftest import pdf_gia as tao
    monkeypatch.setattr(DD, 'pdf_tu_html', lambda h, **k: tao(tmp_path / 'g.pdf', pages=2).read_bytes())

    def day(*a, **k):
        raise OSError(28, 'No space left on device')
    monkeypatch.setattr(DD, 'luu_ho_so', day)
    r = may.post(f'{URL}/luu-ho-so', json=ok)
    assert r.status_code == 422 and r.json()['ma'] == 'loi_ghi' and r.json()['loi'].startswith('Không lưu được hồ sơ:')
    for thon in (du_luu.INPUT_BIEU_MAU_DA_KY / 'Chợ Sa', du_luu.INPUT_HO_SO / 'Chợ Sa'):
        assert not thon.exists() or not any(thon.iterdir())


def test_luu_tu_choi_to_thua_khong_thanh_ma(du_luu, may, pdf_gia):
    """Sau soát #161: tờ / thửa "5." hay "23/1" cho mã không khớp don_dkdd.MA_RE (Bước 4 không nhận; tên thư mục / file lệch) → hộp thoại
    liệt kê thiếu, Lưu 422 truong=ma, không tạo PDF, không ghi."""
    a = _du_anh(du_luu, may)
    for to, thua in (('23', '5.'), ('23/1', '4'), ('tờ 2', '7')):
        d = may.post(f'{URL}/luu-ho-so/kiem', json={**_don(to=to, thua=thua), 'don_id': a}).json()
        assert len(d['thieu']) == 1 and 'không hợp lệ' in d['thieu'][0], (to, thua)
        r = may.post(f'{URL}/luu-ho-so', json={**_don(to=to, thua=thua), 'don_id': a, 'thon': 'Chợ Sa'})
        assert r.status_code == 422 and r.json()['truong'] == 'ma', (to, thua)
    assert pdf_gia == []
    for thon in (du_luu.INPUT_BIEU_MAU_DA_KY / 'Chợ Sa', du_luu.INPUT_HO_SO / 'Chợ Sa'):
        assert not thon.exists() or not any(thon.iterdir())
    d = may.post(f'{URL}/luu-ho-so/kiem', json={**_don(to='12A', thua='3'), 'don_id': a}).json()
    assert d['thieu'] == [] and d['ma'] == 'CHUACOGIAY_07519_12A_3'                  # tờ có chữ cái hậu tố vẫn hợp lệ


def test_khoi_dong_don_phien_don_cu(co_thon, may, dv):
    """Sau soát #161: dựng app (khoi_tao) xóa phiên đơn cũ hơn 24 giờ — ảnh CCCD không nằm lại máy khi không ai mở trang nữa; giữ đơn
    đang mở và phiên mới."""
    import os
    import time
    from api.routers import nhap_don as R
    kd = _kho_don(co_thon)
    cu = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    _gui(kd, cu, 'truoc')
    moi = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']               # đơn đang mở
    con = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    kd.dat_hien_tai(moi)
    xa = time.time() - 25 * 3600
    for i in (cu, moi):
        os.utime(kd.goc / i, (xa, xa))
    R.khoi_tao(dv)
    assert not (kd.goc / cu).exists() and (kd.goc / moi).is_dir() and (kd.goc / con).is_dir()


def test_kiem_trung_loi_doc_thu_muc_khong_500(du_luu, may, monkeypatch, pdf_gia):
    """Soát #163: kiem_trung đọc thư mục đơn đã ký của thôn bị Windows từ chối → 423 câu tiếng Việt, không 500; chưa tạo PDF.
    Tuyến gọi kiem_trung(ddk=True) — kiểm ở bieu_mau_da_ky/, không phải ho_so_quet/."""
    from may_chu import chuyen
    goi = []

    def bi_tu_choi(*a, **k):
        goi.append(k)
        raise PermissionError(5, 'Access is denied', str(du_luu.INPUT_BIEU_MAU_DA_KY / 'Chợ Sa'))
    monkeypatch.setattr(chuyen, 'kiem_trung', bi_tu_choi)
    r = may.post(f'{URL}/luu-ho-so', json={**_don(), 'don_id': _du_anh(du_luu, may), 'thon': 'Chợ Sa'})
    assert r.status_code == 423 and r.json()['ma'] == 'file_dang_mo' and r.json()['loi'].startswith('Không kiểm được hồ sơ trùng:')
    assert pdf_gia == [] and goi == [{'ddk': True}]


def _png(rong=856, cao=540):
    from PIL import Image
    b = io.BytesIO()
    Image.new('RGB', (rong, cao), (230, 230, 240)).save(b, 'PNG')
    return b.getvalue()


def test_nap_anh_cccd_tu_file(co_thon, may, monkeypatch, tmp_path):
    """11/11/2026: chọn file ảnh / PDF thẻ từ máy → vào phiên đơn qua đúng đường xử lý của điện thoại (luu_anh: cắt thẻ, đọc QR / chữ in —
    ở đây giả); PDF lấy trang đầu; file không phải ảnh → 415; loại sai → 422; phiên đóng → 404."""
    from may_chu import cccd
    from conftest import pdf_gia
    goi = []
    monkeypatch.setattr(cccd, 'quet_the', lambda jpeg, lam_ro=True: goi.append(len(jpeg)) or {'anh': _jpeg(), 'cat': True, 'canh_bao': []})
    monkeypatch.setattr(cccd, 'doc_cccd', lambda truoc=None, sau=None, anh_goc=(): {'so': SO_GIA, 'ho_ten': TEN_GIA, 'ngay_sinh': '15/10/1980',
                                                                                  'gioi_tinh': 'Nam', 'dia_chi': 'Thôn 1', 'nguon': 'qr'})
    a = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    r = may.post(f'{URL}/dien-thoai/anh', data={'don_id': a, 'loai': 'truoc'}, files={'tep': ('mat truoc.png', _png(), 'image/png')})
    assert r.status_code == 200, r.json()
    d = r.json()
    assert d['id'] == a and d['rev'] == 1 and d['anh']['truoc']['cat'] is True and d['cccd'] == {'so': SO_GIA, 'ho_ten': TEN_GIA, 'ngay_sinh': '15/10/1980', 'nguon': 'qr'}
    assert d['co_cccd'] and not d['du'] and len(goi) == 1
    pdf = pdf_gia(tmp_path / 'the.pdf', pages=2, size=(400, 250)).read_bytes()
    r = may.post(f'{URL}/dien-thoai/anh', data={'don_id': a, 'loai': 'sau'}, files={'tep': ('the.pdf', pdf, 'application/pdf')})
    assert r.status_code == 200 and r.json()['rev'] == 2 and sorted(r.json()['anh']) == ['sau', 'truoc'] and len(goi) == 2
    assert _kho_don(co_thon).doc(a)['cccd']['ngay_sinh'] == '15/10/1980'                       # dict đầy đủ giữ trong phiên (cccd_cua)
    r = may.post(f'{URL}/dien-thoai/anh', data={'don_id': a, 'loai': 'truoc'}, files={'tep': ('a.txt', b'khong phai anh', 'text/plain')})
    assert r.status_code in (415, 422) and r.json()['ma'] in ('anh_khong_hop_le', 'anh_hong')   # PIL không mở được → AnhHong
    r = may.post(f'{URL}/dien-thoai/anh', data={'don_id': a, 'loai': 'chu'}, files={'tep': ('a.png', _png(), 'image/png')})
    assert r.status_code == 422 and r.json()['truong'] == 'loai'
    r = may.post(f'{URL}/dien-thoai/anh', data={'don_id': 'f' * 16, 'loai': 'truoc'}, files={'tep': ('a.png', _png(), 'image/png')})
    assert r.status_code == 404 and r.json()['ma'] == 'khong_co'


def test_luu_khong_anh_roi_bo_sung_cccd(du_luu, may, pdf_gia):
    """11/11/2026 (người dùng: không dùng điện thoại vẫn lưu được, bổ sung CCCD sau): phiên không ảnh → kiểm báo cảnh báo, Lưu ghi chỉ
    GCN.pdf + phiên (dòng thiếu J); sau đó có thẻ → kiểm thấy da_co thiếu GT → Bổ sung: thêm GT.pdf, cập nhật H/I/J/K/L trong phiên;
    bổ sung lần hai → 409 da_co_gt; bổ sung khi chưa lưu → 409 chua_luu."""
    from ocr import review
    a = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    than = {**_don(), 'don_id': a, 'thon': 'Chợ Sa'}
    k = may.post(f'{URL}/luu-ho-so/kiem', json=than).json()
    assert k['thieu'] == [] and k['canh_bao'] == [R.CANH_BAO_CHU_KY, R.CANH_BAO_THE] and k['da_co'] is None
    r = may.post(f'{URL}/luu-ho-so', json={**than, 'bo_sung': True})
    assert r.status_code == 422 and r.json()['truong'] == 'don_id'                                # bổ sung mà chưa có thẻ
    r = may.post(f'{URL}/luu-ho-so', json=than)
    assert r.status_code == 200, r.json()
    d = r.json()
    assert d['bo_sung'] is False and d['canh_bao'] == [R.CANH_BAO_CHU_KY, R.CANH_BAO_THE] and d['phien']['so_dong'] == 1
    goc = du_luu.thu_muc_nguon_ddk('Chợ Sa', du_luu.INPUT_BIEU_MAU_DA_KY) / 'CHUACOGIAY_07519_23_67'
    assert sorted(p.name for p in goc.iterdir()) == ['CHUACOGIAY_07519_23_67 - GCN.pdf']            # không GT
    assert pdf_gia[0].count('<img') == 0                                                          # đơn không chữ ký / trang thẻ
    td = du_luu.thu_muc_dot('ddk_cho_sa')
    dong = {x['_id']: x for x in review.read_review(td['RA_SOAT'], full=True)}
    assert dong['CHUACOGIAY_07519_23_67#1']['J'] == '' and dong['CHUACOGIAY_07519_23_67#1']['H'] == 'NGUYỄN VĂN THỬ'   # H theo đơn
    k = may.post(f'{URL}/luu-ho-so/kiem', json=than).json()
    assert k['da_co'] == {'thon': 'Chợ Sa', 'co_gt': False}
    r = may.post(f'{URL}/luu-ho-so', json=than)
    assert r.status_code == 409 and r.json()['ma'] == 'trung_ma'                                   # Lưu lại thường: trùng
    _gui(_kho_don(du_luu), a, 'truoc', 'sau', doc_lai={'so': SO_GIA, 'ho_ten': TEN_GIA, 'ngay_sinh': '15/10/1980', 'gioi_tinh': 'Nam',
                                                        'dia_chi': 'Thôn 1', 'nguon': 'qr'})
    r = may.post(f'{URL}/luu-ho-so', json={**than, 'bo_sung': True})
    assert r.status_code == 200, r.json()
    d = r.json()
    assert d['bo_sung'] is True and d['phien'] == {'phien': 'ddk_cho_sa', 'so_dong': 1, 'json': True} and d['loi_phien'] == ''
    assert d['duong_dan'].endswith('/CHUACOGIAY_07519_23_67/CHUACOGIAY_07519_23_67 - GT.pdf') and (goc / 'CHUACOGIAY_07519_23_67 - GT.pdf').exists()
    assert (td['HO_SO'] / 'CHUACOGIAY_07519_23_67' / 'CHUACOGIAY_07519_23_67 - GT.pdf').exists()
    dong = {x['_id']: x for x in review.read_review(td['RA_SOAT'], full=True)}
    x = dong['CHUACOGIAY_07519_23_67#1']
    assert (x['H'], x['I'], str(x['J'])[:10], x['K'], x['L'], x['_trang_thai']) == (TEN_GIA, SO_GIA, '1980-10-15', 'Nam', 'Thôn 1', review.STATUS_DA)
    assert 'CCCD bổ sung' in x['_ghi_chu_kiem']
    hs = json.loads((td['HO_SO'] / 'CHUACOGIAY_07519_23_67' / 'CHUACOGIAY_07519_23_67.json').read_text(encoding='utf-8'))
    assert [x['loai'] for x in hs['documents']] == ['GCN', 'GT'] and hs['people'][0]['so_dinh_danh'] == SO_GIA and hs['rows'][0]['_file_gt'].endswith('GT.pdf')
    assert hs['rows'][0]['J'] == '1980-10-15' and hs['bo_sung_gt']                       # Bước 5 lấy tên file / dòng từ JSON
    r = may.post(f'{URL}/luu-ho-so', json={**than, 'bo_sung': True})
    assert r.status_code == 409 and r.json()['ma'] == 'da_co_gt'
    r = may.post(f'{URL}/luu-ho-so', json={**_don(thua='68'), 'don_id': a, 'thon': 'Chợ Sa', 'bo_sung': True})
    assert r.status_code == 409 and r.json()['ma'] == 'chua_luu'


def test_mo_thu_muc_ho_so_va_cac_don(du_luu, may, dv, pdf_gia, monkeypatch):
    """📂 Mở thư mục (chế độ máy): thân có `don` → thư mục hồ sơ đã lưu của đơn đang nhập (mã theo tờ / thửa, tìm ở mọi thôn), chưa lưu
    → 404, chưa đủ tờ / thửa → 422; thân trống → dau_vao/bieu_mau_da_ky/ (các đơn đã lưu, để gửi in), chưa lưu đơn nào → 404; chế độ
    kho → 409. Không ghi gì."""
    from core import paths
    mo = []
    monkeypatch.setattr(paths, 'mo_thu_muc', mo.append)
    du_luu.INPUT_BIEU_MAU_DA_KY.rmdir()                                           # địa bàn chưa từng có thư mục đơn đã ký
    r = may.post(f'{URL}/mo-thu-muc', json={})
    assert r.status_code == 404 and r.json()['loi'].startswith('Chưa có đơn nào lưu vào hồ sơ')
    r = may.post(f'{URL}/mo-thu-muc', json={'don': _don()})
    assert r.status_code == 404 and r.json()['loi'] == 'Hồ sơ CHUACOGIAY_07519_23_67 chưa lưu — bấm Lưu vào hồ sơ trước.'
    r = may.post(f'{URL}/mo-thu-muc', json={'don': _don(thua='')})
    assert r.status_code == 422 and r.json()['truong'] == 'ma' and 'Chưa có tờ bản đồ / số thửa' in r.json()['loi']
    assert may.post(f'{URL}/luu-ho-so', json={**_don(), 'thon': 'Chợ Sa'}).status_code == 200
    truoc = _anh_chup(du_luu.DIA_BAN_DIR)
    goc = du_luu.INPUT_BIEU_MAU_DA_KY
    r = may.post(f'{URL}/mo-thu-muc', json={'don': _don()})
    assert r.status_code == 200 and mo == [goc / 'Chợ Sa' / 'CHUACOGIAY_07519_23_67']
    assert r.json()['cau'] == 'Đã mở thư mục hồ sơ CHUACOGIAY_07519_23_67 (thôn Chợ Sa).'
    r = may.post(f'{URL}/mo-thu-muc', json={})
    assert r.status_code == 200 and mo[-1] == goc and r.json()['cau'].startswith('Đã mở thư mục các đơn đã lưu')
    assert _anh_chup(du_luu.DIA_BAN_DIR) == truoc
    monkeypatch.setattr(dv.kho, 'tren_kho', lambda: True)
    monkeypatch.setattr(dv.kho, 'trang_thai', lambda: {'che_do': 'drive', 'da_dang_nhap': False, 'dang_cho_dang_nhap': False})
    r = may.post(f'{URL}/mo-thu-muc', json={})
    assert r.status_code == 409 and r.json()['ma'] == 'chi_che_do_may' and len(mo) == 2


# ------------------------------------------------------------------------------------------------ đơn đã lưu theo ngày, sửa, xóa (11/11/2026)
MA = 'CHUACOGIAY_07519_23_67'


def _dong_phien(cfg, phien):
    from ocr import review
    return [(x['_id'], x['_trang_thai'], x['T'], x['U'], x['_ghi_chu_kiem']) for x in review.read_review(cfg.thu_muc_dot(phien)['RA_SOAT'], full=True)]


def test_da_luu_dem_thua_khop_phan_loai(du_luu, may, pdf_gia):
    """12/11/2026 (người dùng: đơn nhiều thửa chỉ ghi số thửa + bao nhiêu thửa khớp / không khớp danh sách phân loại): mỗi dòng cột Theo
    ngày và kết quả tìm kèm 'khop' / 'khong_khop' theo PHAN_LOAI_DAT.xlsx của Bước 1 (cùng nguồn POST /thua); địa bàn chưa có Bước 1 →
    None; không ghi gì."""
    from test_bao_cao_ngay import _phan_loai_gia
    a = _du_anh(du_luu, may)
    assert may.post(f'{URL}/luu-ho-so', json={**_don(), 'don_id': a, 'thon': 'Chợ Sa'}).status_code == 200
    b = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    nn = _don('nnN', cac_thua=[{'thua': '5', 'to': '9'}, {'thua': '6', 'to': '9'}, {'thua': '7', 'to': '9'}], ho_ten='trần thị b')
    assert may.post(f'{URL}/luu-ho-so', json={**nn, 'don_id': b, 'thon': 'An Đức'}).status_code == 200
    dem = lambda ds: {x['ho_ten']: (x['so_thua'], x['khop'], x['khong_khop']) for x in ds}
    assert dem(may.get(f'{URL}/da-luu').json()['ds']) == {'nguyễn văn thử': (1, None, None), 'trần thị b': (3, None, None)}
    _phan_loai_gia(du_luu.thu_muc_dot('p1')['PHAN_LOAI'], 'Bích Động',
                   [('23_67', 'Đất ở - Có chủ', 'A'), ('9_5', 'NN - Chưa có chủ', ''), ('9_7', 'Đất khác', 'UBND X')])
    truoc = _anh_chup(du_luu.DATA_ROOT)
    assert dem(may.get(f'{URL}/da-luu').json()['ds']) == {'nguyễn văn thử': (1, 1, 0), 'trần thị b': (3, 2, 1)}
    assert dem(may.get(f'{URL}/da-luu/tim', params={'tu': 'trần'}).json()['ds']) == {'trần thị b': (3, 2, 1)}
    assert _anh_chup(du_luu.DATA_ROOT) == truoc


def _o_chu(pl, sheet, ma):
    """Ô Thông tin chủ của thửa `ma` ở `sheet` của file phân loại giả ('' khi trống, None khi sheet không có thửa)."""
    import openpyxl
    wb = openpyxl.load_workbook(pl, read_only=True)
    try:
        hang = list(wb[sheet].iter_rows(min_row=2, values_only=True))
    finally:
        wb.close()
    cot = list(hang[0]).index('Thông tin chủ')
    return next((r[cot] or '' for r in hang[1:] if r[0] == ma), None)


def test_luu_don_tu_dien_thong_tin_chu(du_luu, may, pdf_gia, monkeypatch):
    """12/11/2026 (người dùng: thửa ở Đất khác / Đất UBND / NN - Chưa có chủ / Đất ở - Chưa có chủ chưa điền Thông tin chủ thì khi lưu đơn
    tự động cập nhật): lưu đơn ghi nhật ký quy chủ Cột "Thông tin chủ" = họ tên trên đơn cho thửa cần quy chủ còn trống ("Vắng chủ" cũng
    là trống) rồi xếp ghi nền file phân loại; ô đã có tên, sheet Có chủ, thửa ngoài danh sách không đụng; ✓ tra thửa và Tiến độ thấy
    ngay. Lưu thay đổi đổi theo tên mới, thửa bỏ khỏi đơn trả về giá trị trước; Xóa đơn trả lại ô còn đúng tên đơn đã điền (ô đã sửa ở
    nơi khác giữ nguyên). Nhật ký đang mở trong Excel → vẫn lưu, có câu báo, lần Lưu thay đổi sau điền bù."""
    import openpyxl
    import quy_chu as QC
    from core import ban_do as BD, tien_do
    from test_bao_cao_ngay import _phan_loai_gia
    nk = du_luu.BAN_DO_NHAT_KY
    xep = []
    monkeypatch.setattr(QC, 'xep_ghi', lambda *a: xep.append(a))                       # không chạy luồng nền: test tự gọi ap_dung
    a = _du_anh(du_luu, may)
    r = may.post(f'{URL}/luu-ho-so', json={**_don(), 'don_id': a, 'thon': 'Chợ Sa'}).json()   # địa bàn chưa có Bước 1: không ghi gì
    assert (r['dien_chu'], r['loi_chu']) == (0, '') and not nk.exists()
    pl = _phan_loai_gia(du_luu.thu_muc_dot('p1')['PHAN_LOAI'], 'Bích Động',
                        [('9_5', 'NN - Chưa có chủ', ''), ('9_6', 'Đất UBND', ''), ('9_7', 'Đất khác', ''), ('9_8', 'NN - Có chủ', ''),
                         ('23_70', 'Đất ở - Chưa có chủ', '')])
    wb = openpyxl.load_workbook(pl)
    for ws in wb.worksheets:
        for hang in ws.iter_rows(min_row=3):
            hang[BD.GD1_COT.index('Thông tin chủ')].value = {'9_6': 'Vắng chủ', '9_7': 'UBND X'}.get(hang[0].value)
    wb.save(pl)
    b = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    cac = lambda *so: [{'thua': s, 'to': '9'} for s in so]
    nn = _don('nnN', cac_thua=cac('5', '6', '7', '8', '9'), ho_ten='trần  thị b')
    ghi_that, dang_mo = QC.ghi_nhat_ky, [True]

    def ghi(*a):
        if dang_mo[0]:
            raise PermissionError(13, 'đang mở')
        return ghi_that(*a)
    monkeypatch.setattr(QC, 'ghi_nhat_ky', ghi)
    r = may.post(f'{URL}/luu-ho-so', json={**nn, 'don_id': b, 'thon': 'An Đức'}).json()        # nhật ký đang mở trong Excel
    assert r['dien_chu'] == 0 and 'đang mở trong Excel' in r['loi_chu'] and r['phien']['so_dong'] == 5 and not nk.exists()
    dang_mo[0] = False
    id_b = r['da_luu_id']
    p = may.post(f'{URL}/da-luu/mo', json={'id': id_b}).json()['phien']['id']
    r = may.post(f'{URL}/luu-ho-so', json={**nn, 'don_id': p, 'thon': 'An Đức', 'sua_id': id_b}).json()   # Lưu thay đổi điền bù
    assert (r['dien_chu'], r['loi_chu']) == (2, '')
    dong = lambda: [(d['Mã tờ-thửa'], d['Cột'], d['Cũ'], d['Mới'], d['Sheet'], d['TDP'], d['Phiên']) for d in QC.doc_nhat_ky(nk)]
    assert dong() == [('9_5', 'Thông tin chủ', '', 'trần thị b', 'NN - Chưa có chủ', 'Bích Động', 'p1'),
                      ('9_6', 'Thông tin chủ', 'Vắng chủ', 'trần thị b', 'Đất UBND', 'Bích Động', 'p1')]
    assert xep == [(pl, nk, 'Bích Động')]
    tra = lambda *so: [t['chu'] for t in may.post(f'{URL}/thua', json={'thua': cac(*so)}).json()['thua']]
    assert tra('5', '6', '7', '8') == ['trần thị b', 'trần thị b', 'UBND X', '']       # thấy ngay, file chưa ghi
    assert _o_chu(pl, 'NN - Chưa có chủ', '9_5') == ''
    dem = lambda: {x['nhom']: x['da_quy_chu'] for x in tien_do.dem_phan_loai(pl, QC.moi_nhat(QC.doc_nhat_ky(nk)))}
    assert dem() == {'Đất ở': 0, 'Đất nông nghiệp': 1, 'Đất UBND': 1, 'Đất khác': 1}
    assert BD.cap_nhat_tu_nhat_ky(QC.moi_nhat(QC.doc_nhat_ky(nk))) == {}               # không phải sửa trên bản đồ: không viền nét đứt
    assert QC.ap_dung(*xep[0])['thua'] == 2
    assert [_o_chu(pl, s, m) for s, m in (('NN - Chưa có chủ', '9_5'), ('TỔNG HỢP', '9_5'), ('Đất UBND', '9_6'), ('Đất khác', '9_7'),
                                          ('NN - Có chủ', '9_8'))] == ['trần thị b', 'trần thị b', 'trần thị b', 'UBND X', '']
    # Lưu thay đổi: đổi họ tên, bỏ thửa 9/6, thêm thửa 23/70 → 9_5 theo tên mới, 9_6 về "Vắng chủ", 23_70 điền mới
    sua = _don('nnN', cac_thua=cac('5', '7') + [{'thua': '70', 'to': '23'}], ho_ten='trần thị c')
    r = may.post(f'{URL}/luu-ho-so', json={**sua, 'don_id': p, 'thon': 'An Đức', 'sua_id': id_b}).json()
    assert (r['dien_chu'], r['loi_chu']) == (2, '')
    assert dong()[2:] == [('9_5', 'Thông tin chủ', 'trần thị b', 'trần thị c', 'NN - Chưa có chủ', 'Bích Động', 'p1'),
                          ('9_6', 'Thông tin chủ', 'trần thị b', 'Vắng chủ', 'Đất UBND', 'Bích Động', 'p1'),
                          ('23_70', 'Thông tin chủ', '', 'trần thị c', 'Đất ở - Chưa có chủ', 'Bích Động', 'p1')]
    r = may.post(f'{URL}/luu-ho-so', json={**sua, 'don_id': p, 'thon': 'An Đức', 'sua_id': id_b}).json()   # lưu lại y nguyên: không ghi thêm
    assert r['dien_chu'] == 0 and len(dong()) == 5
    # Xóa đơn: ô 9_5 đã bị sửa ở nơi khác giữ nguyên, 23_70 trả về trống
    QC.ghi_nhat_ky(nk, [{'TDP': 'Bích Động', 'Mã tờ-thửa': '9_5', 'Cột': 'Thông tin chủ', 'Cũ': 'trần thị c', 'Mới': 'Người khác'}])
    r = may.post(f'{URL}/da-luu/xoa', json={'id': id_b}).json()
    assert (r['tra_chu'], r['loi_chu']) == (1, '') and dong()[-1][:4] == ('23_70', 'Thông tin chủ', 'trần thị c', '')
    QC.ap_dung(pl, nk, 'Bích Động')
    assert [_o_chu(pl, s, m) for s, m in (('NN - Chưa có chủ', '9_5'), ('Đất UBND', '9_6'), ('Đất ở - Chưa có chủ', '23_70'))] == \
        ['Người khác', 'Vắng chủ', '']


def test_da_luu_theo_ngay_tim_va_mo(du_luu, may, pdf_gia):
    """Mỗi lần Lưu vào hồ sơ ghi một bản ghi vào sổ nhap_don/<ngày>/<id>/ (form + ảnh): cột Theo ngày đếm đơn / thửa / thiếu CCCD, tìm
    theo mã hay họ tên, mở đơn → phiên đơn mới chép sẵn ảnh đã lưu (bản xem trước đủ chữ ký + trang CCCD)."""
    hom_nay = date.today().isoformat()
    d = may.get(f'{URL}/da-luu').json()
    assert d['ngay'] == hom_nay and d['cac_ngay'] == [{'ngay': hom_nay, 'nhan': date.today().strftime('%d.%m.%y'), 'so': 0}] and d['ds'] == []
    a = _du_anh(du_luu, may)
    form = {'mau': 'dat_o', 'ho_ten': 'nguyễn  văn thử', 'bang': [{'thua': '', 'to': ''}]}
    r = may.post(f'{URL}/luu-ho-so', json={**_don(), 'don_id': a, 'thon': 'Chợ Sa', 'form': form})
    assert r.status_code == 200, r.json()
    id_a = r.json()['da_luu_id']
    thu_muc = du_luu.NHAP_DON_DIR / hom_nay / id_a
    assert sorted(p.name for p in thu_muc.iterdir()) == ['chu_ky.png', 'don.json', 'sau.jpg', 'truoc.jpg']
    b = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    nn = _don('nnN', cac_thua=[{'thua': '5', 'to': '9', 'dia_chi': 'Thôn An Đức, p, t'}, {'thua': '6', 'to': '9'}], ho_ten='trần thị b')
    assert may.post(f'{URL}/luu-ho-so', json={**nn, 'don_id': b, 'thon': 'An Đức'}).status_code == 200
    d = may.get(f'{URL}/da-luu').json()
    assert d['cac_ngay'][0]['so'] == 2 and d['tong'] == {'don': 2, 'thua': 3, 'thieu_cccd': 1, 'thieu_chu_ky': 1, 'ho_so': 0}
    x = next(x for x in d['ds'] if x['id'] == id_a)
    assert (x['ma'], x['ho_ten'], x['thon'], x['mau'], x['so_thua'], x['co_gt'], x['co_chu_ky'], x['da_sua']) == \
        (MA, 'nguyễn văn thử', 'Chợ Sa', 'dat_o', 1, True, True, False)
    assert may.get(f'{URL}/da-luu', params={'ngay': '2020-01-01'}).json()['ngay'] == hom_nay            # ngày không có đơn → hôm nay
    assert may.get(f'{URL}/da-luu', params={'ngay': 'x'}).status_code == 422
    assert [x['id'] for x in may.get(f'{URL}/da-luu/tim', params={'tu': '23_67'}).json()['ds']] == [id_a]
    tim = may.get(f'{URL}/da-luu/tim', params={'tu': 'TRẦN thị'}).json()['ds']
    assert len(tim) == 1 and tim[0]['ma'] == 'CHUACOGIAY_07519_9_5' and tim[0]['ngay'] == hom_nay and tim[0]['nhan_ngay']
    m = may.post(f'{URL}/da-luu/mo', json={'id': id_a})
    assert m.status_code == 200, m.json()
    m = m.json()
    assert m['ma'] == MA and m['thon'] == 'Chợ Sa' and m['form'] == form and m['du_lieu']['thua'] == '67'
    assert m['phien']['id'] not in (a, b) and sorted(m['phien']['anh']) == ['chu_ky', 'sau', 'truoc'] and m['phien']['dang_mo']
    assert m['phien']['cccd']['so'] == SO_GIA and m['phien']['du']
    n = len(pdf_gia)
    may.post(f'{URL}/pdf', json={**_don(), 'don_id': m['phien']['id']})
    assert pdf_gia[n].count('<img') == 3                                                             # ảnh đã lưu vào lại đơn
    for id_ in ('../x', 'abc'):
        assert may.post(f'{URL}/da-luu/mo', json={'id': id_}).status_code == 422
    assert may.post(f'{URL}/da-luu/mo', json={'id': '20200101_000000_abcd'}).status_code == 404


def test_sua_don_da_luu_thay_ho_so(du_luu, may, pdf_gia):
    """Lưu kèm sua_id = thay đơn đã lưu: cùng mã → dòng cũ Loại bỏ, dòng mới '<Mã>#2' Đã kiểm, thư mục hồ sơ cũ vào _cu_ của bản ghi;
    đổi tờ / thửa / thôn → hồ sơ sang mã + thôn mới, phiên cũ gỡ; mã mới trùng đơn khác → 409, chưa đổi gì; kiểm không tính chính nó."""
    from ocr import review
    hom_nay = date.today().isoformat()
    a = _du_anh(du_luu, may)
    id_a = may.post(f'{URL}/luu-ho-so', json={**_don(), 'don_id': a, 'thon': 'Chợ Sa', 'form': {'ho_ten': 'a'}}).json()['da_luu_id']
    b = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    assert may.post(f'{URL}/luu-ho-so', json={**_don(thua='99'), 'don_id': b, 'thon': 'Chợ Sa'}).status_code == 200
    p = may.post(f'{URL}/da-luu/mo', json={'id': id_a}).json()['phien']['id']
    than = {**_don(ho_ten='nguyễn văn sửa'), 'don_id': p, 'thon': 'Chợ Sa', 'sua_id': id_a}
    k = may.post(f'{URL}/luu-ho-so/kiem', json=than).json()
    assert k['sua'] == {'id': id_a, 'ma': MA, 'thon': 'Chợ Sa'} and k['da_co'] is None and k['thieu'] == []
    assert may.post(f'{URL}/luu-ho-so/kiem', json={**than, 'sua_id': ''}).json()['da_co'] == {'thon': 'Chợ Sa', 'co_gt': True}
    assert may.post(f'{URL}/luu-ho-so', json={**than, 'bo_sung': True}).status_code == 422
    r = may.post(f'{URL}/luu-ho-so', json=than)                                                       # cùng mã, cùng thôn
    assert r.status_code == 200, r.json()
    assert r.json()['sua'] is True and r.json()['da_luu_id'] == id_a and r.json()['phien']['so_dong'] == 1
    goc = du_luu.thu_muc_nguon_ddk('Chợ Sa', du_luu.INPUT_BIEU_MAU_DA_KY)
    assert sorted(x.name for x in (goc / MA).iterdir()) == [f'{MA} - GCN.pdf', f'{MA} - GT.pdf']
    ban_ghi = du_luu.NHAP_DON_DIR / hom_nay / id_a
    cu = [x for x in ban_ghi.glob('_cu_*')]
    assert len(cu) == 1 and (cu[0] / MA / f'{MA} - GCN.pdf').is_file()
    dong = _dong_phien(du_luu, 'ddk_cho_sa')
    assert [(i, tt) for i, tt, *_ in dong if i.startswith(MA)] == [(f'{MA}#1', review.STATUS_LOAI), (f'{MA}#2', review.STATUS_DA)]
    td = du_luu.thu_muc_dot('ddk_cho_sa')
    hs = json.loads((td['HO_SO'] / MA / f'{MA}.json').read_text(encoding='utf-8'))
    assert hs['id_dau'] == 2 and hs['rows'][0]['_id'] == f'{MA}#2' and len(list(td['DOT'].glob('_cu_*/ho_so/' + MA))) == 1
    d = may.get(f'{URL}/da-luu').json()
    x = next(x for x in d['ds'] if x['id'] == id_a)
    assert d['tong']['don'] == 2 and x['ho_ten'] == 'nguyễn văn sửa' and x['da_sua'] and x['co_gt']
    assert may.post(f'{URL}/da-luu/mo', json={'id': id_a}).json()['form'] == {'ho_ten': 'a'}            # không gửi form: giữ form đã lưu
    # mã mới trùng đơn khác → 409, chưa đổi gì
    truoc = _anh_chup(du_luu.DIA_BAN_DIR)
    r = may.post(f'{URL}/luu-ho-so', json={**_don(thua='99'), 'don_id': p, 'thon': 'Chợ Sa', 'sua_id': id_a})
    assert r.status_code == 409 and r.json()['ma'] == 'trung_ma' and _anh_chup(du_luu.DIA_BAN_DIR) == truoc
    # 12/11/2026 (người dùng: đơn đã lưu "được phép chỉnh sửa nhưng không chuyển loại đơn"): lưu thay bằng mẫu khác → 422, chưa đổi gì
    r = may.post(f'{URL}/luu-ho-so', json={**_don('nn1'), 'don_id': p, 'thon': 'Chợ Sa', 'sua_id': id_a})
    assert r.status_code == 422 and r.json()['truong'] == 'mau' and 'không đổi được loại đơn' in r.json()['loi'], r.json()
    assert _anh_chup(du_luu.DIA_BAN_DIR) == truoc
    # đổi thửa + thôn → hồ sơ sang mã / thôn mới
    r = may.post(f'{URL}/luu-ho-so', json={**_don(thua='70'), 'don_id': p, 'thon': 'An Đức', 'sua_id': id_a, 'form': {'thua': '70'}})
    assert r.status_code == 200, r.json()
    moi = 'CHUACOGIAY_07519_23_70'
    assert r.json()['ma'] == moi and not (goc / MA).exists()
    assert (du_luu.thu_muc_nguon_ddk('An Đức', du_luu.INPUT_BIEU_MAU_DA_KY) / moi / f'{moi} - GT.pdf').is_file()
    assert [(i, tt) for i, tt, *_ in _dong_phien(du_luu, 'ddk_cho_sa') if i.startswith(MA)] == \
        [(f'{MA}#1', review.STATUS_LOAI), (f'{MA}#2', review.STATUS_LOAI)]
    assert [(i, tt, t, u) for i, tt, t, u, _ in _dong_phien(du_luu, 'ddk_an_duc')] == [(f'{moi}#1', review.STATUS_DA, '23', '70')]
    assert du_luu.ho_so_da_ocr(chi_ma=[MA]) == {} and len(list(ban_ghi.glob('_cu_*'))) == 2
    x = next(x for x in may.get(f'{URL}/da-luu').json()['ds'] if x['id'] == id_a)
    assert (x['ma'], x['thon']) == (moi, 'An Đức') and may.post(f'{URL}/da-luu/mo', json={'id': id_a}).json()['form'] == {'thua': '70'}
    r = may.post(f'{URL}/luu-ho-so', json={**_don(), 'don_id': p, 'thon': 'Chợ Sa', 'sua_id': '20200101_000000_abcd'})
    assert r.status_code == 404
    r = may.post(f'{URL}/luu-ho-so', json={**_don(), 'don_id': p, 'thon': 'Chợ Sa', 'form': {'x': 'y' * 300_000}})
    assert r.status_code == 422 and r.json()['truong'] == 'form' and not (goc / MA).exists()            # form quá lớn: chưa ghi gì


def test_xoa_don_da_luu_va_bo_sung_cap_nhat_so(du_luu, may, dv, kich_ban, pdf_gia, monkeypatch):
    """Xóa đơn đã lưu: dòng rà soát Loại bỏ, thư mục hồ sơ vào _cu_ của bản ghi, không còn trong danh sách, lưu lại cùng mã được; đang
    chạy việc → 423; bổ sung CCCD cập nhật ảnh của bản ghi; chế độ kho → 409."""
    import time
    from ocr import review
    hom_nay = date.today().isoformat()
    a = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    than = {**_don(), 'don_id': a, 'thon': 'Chợ Sa'}
    id_a = may.post(f'{URL}/luu-ho-so', json=than).json()['da_luu_id']
    assert may.get(f'{URL}/da-luu').json()['ds'][0]['co_gt'] is False
    _gui(_kho_don(du_luu), a, 'truoc', 'sau')
    assert may.post(f'{URL}/luu-ho-so', json={**than, 'bo_sung': True}).status_code == 200
    x = may.get(f'{URL}/da-luu').json()['ds'][0]
    assert x['co_gt'] is True and x['co_chu_ky'] is False and (du_luu.NHAP_DON_DIR / hom_nay / id_a / 'truoc.jpg').is_file()
    dv.viec.chay('thu', 'Đọc bản đồ', kich_ban('ngu.py', 'import time\ntime.sleep(20)\n'), [], dia_ban='t/p')
    try:
        assert may.post(f'{URL}/da-luu/xoa', json={'id': id_a}).status_code == 423
    finally:
        dv.viec.runner.stop()
    for _ in range(100):
        if not dv.viec.dang_chay():
            break
        time.sleep(0.1)
    goc = du_luu.thu_muc_nguon_ddk('Chợ Sa', du_luu.INPUT_BIEU_MAU_DA_KY) / MA
    assert goc.is_dir()
    r = may.post(f'{URL}/da-luu/xoa', json={'id': id_a})
    assert r.status_code == 200 and r.json() == {'ok': True, 'ma': MA, 'thon': 'Chợ Sa', 'so_dong': 1, 'tra_chu': 0, 'loi_chu': ''}
    assert not goc.exists() and len(list((du_luu.NHAP_DON_DIR / hom_nay / id_a).glob(f'_cu_*/{MA}/*.pdf'))) == 2
    dong = _dong_phien(du_luu, 'ddk_cho_sa')
    assert [(i, tt) for i, tt, *_ in dong] == [(f'{MA}#1', review.STATUS_LOAI)] and 'CCCD bổ sung' in dong[0][4]   # giữ ghi chú đã có
    d = may.get(f'{URL}/da-luu').json()
    assert d['ds'] == [] and d['tong']['don'] == 0 and d['cac_ngay'][0]['so'] == 0
    assert may.post(f'{URL}/da-luu/xoa', json={'id': id_a}).status_code == 404
    assert may.post(f'{URL}/da-luu/mo', json={'id': id_a}).status_code == 404
    r = may.post(f'{URL}/luu-ho-so', json=than)                                                     # lưu lại cùng mã: không còn trùng
    assert r.status_code == 200 and r.json()['da_luu_id'] != id_a
    assert [(i, tt) for i, tt, *_ in _dong_phien(du_luu, 'ddk_cho_sa')] == [(f'{MA}#1', review.STATUS_LOAI), (f'{MA}#2', review.STATUS_DA)]
    monkeypatch.setattr(dv.kho, 'tren_kho', lambda: True)
    monkeypatch.setattr(dv.kho, 'trang_thai', lambda: {'che_do': 'drive', 'da_dang_nhap': False, 'dang_cho_dang_nhap': False})
    for goi in (lambda: may.get(f'{URL}/da-luu'), lambda: may.get(f'{URL}/da-luu/tim', params={'tu': 'a'}),
                lambda: may.post(f'{URL}/da-luu/mo', json={'id': id_a}), lambda: may.post(f'{URL}/da-luu/xoa', json={'id': id_a})):
        r = goi()
        assert r.status_code == 409 and r.json()['ma'] == 'chi_che_do_may', r.json()


def test_sua_xoa_don_bang_ra_soat_dang_mo_thi_chua_doi_gi(du_luu, may, pdf_gia, monkeypatch):
    """Bảng rà soát của phiên đơn ĐKĐĐ đang mở trong Excel → Lưu thay đổi / Xóa đơn 423 file_dang_mo: thư mục hồ sơ đã dời được trả về
    chỗ, cây dữ liệu địa bàn y như trước; đóng file rồi bấm lại thì được."""
    from ocr import review
    a = _du_anh(du_luu, may)
    id_a = may.post(f'{URL}/luu-ho-so', json={**_don(), 'don_id': a, 'thon': 'Chợ Sa'}).json()['da_luu_id']
    truoc = _anh_chup(du_luu.DIA_BAN_DIR)
    that = review.update_review

    def dang_mo(*a, **k):
        raise PermissionError(13, 'Permission denied')
    monkeypatch.setattr(review, 'update_review', dang_mo)
    r = may.post(f'{URL}/luu-ho-so', json={**_don(ho_ten='sửa'), 'don_id': a, 'thon': 'Chợ Sa', 'sua_id': id_a})
    assert r.status_code == 423 and r.json()['ma'] == 'file_dang_mo' and _anh_chup(du_luu.DIA_BAN_DIR) == truoc
    r = may.post(f'{URL}/da-luu/xoa', json={'id': id_a})
    assert r.status_code == 423 and r.json()['ma'] == 'file_dang_mo' and _anh_chup(du_luu.DIA_BAN_DIR) == truoc
    assert may.get(f'{URL}/da-luu').json()['tong']['don'] == 1
    monkeypatch.setattr(review, 'update_review', that)
    assert may.post(f'{URL}/da-luu/xoa', json={'id': id_a}).status_code == 200


def _chu_ky_giay():
    """Ảnh chữ ký chụp từ giấy: nét tối trên nền trắng đục (JPEG, không có nền trong suốt)."""
    from PIL import Image, ImageDraw
    k = Image.new('RGB', (600, 200), 'white')
    ImageDraw.Draw(k).line([(30, 150), (200, 40), (380, 170)], fill=(20, 20, 60), width=7)
    b = io.BytesIO()
    k.save(b, 'JPEG', quality=95)
    return b.getvalue()


def test_nap_chu_ky_tu_file(co_thon, may, tmp_path):
    """12/11/2026 (ký bù): file ảnh chữ ký chọn từ máy → vào phiên đơn như chữ ký điện thoại gửi (nét tối thành nét ký, nền trong
    suốt); ảnh trắng không nét → 422; PDF → 415."""
    from PIL import Image
    from conftest import pdf_gia
    a = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    r = may.post(f'{URL}/dien-thoai/anh', data={'don_id': a, 'loai': 'chu_ky'}, files={'tep': ('ky.jpg', _chu_ky_giay(), 'image/jpeg')})
    assert r.status_code == 200, r.json()
    assert sorted(r.json()['anh']) == ['chu_ky'] and r.json()['rev'] == 1
    anh = Image.open(io.BytesIO(_kho_don(co_thon).anh(a, 'chu_ky')))
    assert anh.mode == 'RGBA' and anh.getchannel('A').getextrema() == (0, 255) and anh.width < 600        # cắt sát nét, nền trong suốt
    r = may.post(f'{URL}/dien-thoai/anh', data={'don_id': a, 'loai': 'chu_ky'}, files={'tep': ('trang.png', _png(), 'image/png')})
    assert r.status_code == 422 and r.json()['ma'] == 'anh_hong'
    pdf = pdf_gia(tmp_path / 'ky.pdf').read_bytes()
    r = may.post(f'{URL}/dien-thoai/anh', data={'don_id': a, 'loai': 'chu_ky'}, files={'tep': ('ky.pdf', pdf, 'application/pdf')})
    assert r.status_code == 415 and r.json()['ma'] == 'anh_khong_hop_le'


def test_don_moi_tren_may_ky_tu_file_hoac_khung_ky(du_luu, may, pdf_gia):
    """16/11/2026 (bỏ 8510 — chữ ký đơn mới không còn từ điện thoại qua máy chủ trên máy): đơn MỚI ở Trên máy này nạp chữ ký từ file
    ảnh hoặc từ khung Ký trên màn hình (PNG nền trong suốt như canvas) vào phiên đơn qua /dien-thoai/anh → hộp Lưu thấy đã có chữ ký,
    hết cảnh báo thiếu chữ ký; Lưu vào hồ sơ ghi chu_ky.png và đơn đã lưu có chữ ký. Ký lại thì thay chữ ký cũ."""
    a = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    for loai in ('truoc', 'sau'):
        _gui(_kho_don(du_luu), a, loai)
    d = may.post(f'{URL}/luu-ho-so/kiem', json={**_don(), 'don_id': a}).json()
    assert d['anh']['chu_ky'] is False and R.CANH_BAO_CHU_KY in d['canh_bao']
    r = may.post(f'{URL}/dien-thoai/anh', data={'don_id': a, 'loai': 'chu_ky'}, files={'tep': ('ky.jpg', _chu_ky_giay(), 'image/jpeg')})
    assert r.status_code == 200 and r.json()['anh']['chu_ky']
    rev = r.json()['rev']
    r = may.post(f'{URL}/dien-thoai/anh', data={'don_id': a, 'loai': 'chu_ky'}, files={'tep': ('chu_ky.png', _chu_ky(), 'image/png')})
    assert r.status_code == 200 and r.json()['rev'] == rev + 1                         # ký lại trên khung: thay chữ ký cũ
    d = may.post(f'{URL}/luu-ho-so/kiem', json={**_don(), 'don_id': a}).json()
    assert d['anh'] == {'chu_ky': True, 'truoc': True, 'sau': True} and R.CANH_BAO_CHU_KY not in d['canh_bao']
    r = may.post(f'{URL}/luu-ho-so', json={**_don(), 'don_id': a, 'thon': 'Chợ Sa'})
    assert r.status_code == 200, r.json()
    x = next(x for x in may.get(f'{URL}/da-luu').json()['ds'] if x['id'] == r.json()['da_luu_id'])
    assert x['co_chu_ky'] is True


def _doi_ngay_luu(thu_muc, ngay):
    """Sửa bản ghi sổ đơn như thể đơn lưu ngày `ngay` (ISO) — test ký bù giữ ngày lưu đơn."""
    f = thu_muc / 'don.json'
    r = json.loads(f.read_text(encoding='utf-8'))
    r['tao_luc'] = ngay + r['tao_luc'][10:]
    for sk in r['su_kien']:
        sk['luc'] = ngay + sk['luc'][10:]
    f.write_text(json.dumps(r, ensure_ascii=False), encoding='utf-8')


def test_ky_bu_don_da_luu(du_luu, may, pdf_gia):
    """12/11/2026 (người dùng: "tạo chức năng ký bù"): đơn lưu chưa ký → Ký bù chỉ thêm chữ ký: đơn dựng lại từ dữ liệu ĐÃ LƯU với ngày
    lưu đơn (không phải hôm nay), bản chưa ký vào _cu_ của bản ghi, bản sao + sha trong phiên thay theo, dòng báo cáo giữ nguyên; phiên
    chưa có chữ ký 422, ký bù lần hai 409 da_ky, đơn không có 404."""
    import hashlib
    import re
    hom_nay = date.today().isoformat()
    a = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    r = may.post(f'{URL}/luu-ho-so', json={**_don(), 'don_id': a, 'thon': 'Chợ Sa'})
    assert r.status_code == 200, r.json()
    id_ = r.json()['da_luu_id']
    thu_muc = du_luu.NHAP_DON_DIR / hom_nay / id_
    _doi_ngay_luu(thu_muc, '2026-11-05')
    goc = du_luu.thu_muc_nguon_ddk('Chợ Sa', du_luu.INPUT_BIEU_MAU_DA_KY) / MA
    gcn = goc / f'{MA} - GCN.pdf'
    gcn.write_bytes(b'%PDF-chua-ky')                                               # phân biệt bản chưa ký với PDF giả của lần ký bù
    td = du_luu.thu_muc_dot('ddk_cho_sa')
    dong = _dong_phien(du_luu, 'ddk_cho_sa')
    m = may.post(f'{URL}/da-luu/mo', json={'id': id_}).json()
    assert m['co_chu_ky'] is False and m['ngay_don'] == '05/11/2026'
    b = m['phien']['id']
    r = may.post(f'{URL}/da-luu/ky-bu', json={'id': id_, 'don_id': b})
    assert r.status_code == 422 and r.json()['truong'] == 'don_id' and gcn.read_bytes() == b'%PDF-chua-ky'   # chưa có chữ ký: chưa đổi gì
    _gui(_kho_don(du_luu), b, 'chu_ky')
    n = len(pdf_gia)
    r = may.post(f'{URL}/da-luu/ky-bu', json={'id': id_, 'don_id': b})
    assert r.status_code == 200, r.json()
    d = r.json()
    assert (d['ma'], d['thon'], d['ngay_don'], d['phien'], d['loi_phien']) == (MA, 'Chợ Sa', '2026-11-05', 'ddk_cho_sa', '')
    assert d['duong_dan'].endswith(f'/{MA}')
    html = pdf_gia[n]
    chu = ' '.join(re.sub(r'<[^>]+>', '', html).split())
    assert html.count('<img') == 1 and 'ngày 05 tháng 11 năm 2026' in chu and 'NGUYỄN VĂN THỬ' in chu     # chữ ký + ngày lưu đơn
    moi = gcn.read_bytes()
    assert moi != b'%PDF-chua-ky' and sorted(p.name for p in goc.iterdir()) == [f'{MA} - GCN.pdf']
    cu = [p for p in thu_muc.iterdir() if p.name.startswith('_cu_')]
    assert len(cu) == 1 and (cu[0] / MA / f'{MA} - GCN.pdf').read_bytes() == b'%PDF-chua-ky'               # không xóa byte nào
    assert (td['HO_SO'] / MA / f'{MA} - GCN.pdf').read_bytes() == moi                                      # bản sao trong phiên
    sha = hashlib.sha256(moi).hexdigest()
    mf = json.loads(td['MANIFEST'].read_text(encoding='utf-8'))
    assert [f['sha256'] for f in mf['files'] if f['ten_file'] == f'{MA} - GCN.pdf'] == [sha]
    hs = json.loads((td['HO_SO'] / MA / f'{MA}.json').read_text(encoding='utf-8'))
    assert [x['sha256'] for x in hs['documents'] if x['loai'] == 'GCN'] == [sha] and hs['ky_bu']
    assert _dong_phien(du_luu, 'ddk_cho_sa') == dong                                                       # dòng báo cáo không đổi
    ban_ghi = json.loads((thu_muc / 'don.json').read_text(encoding='utf-8'))
    assert ban_ghi['anh'] == ['chu_ky'] and (thu_muc / 'chu_ky.png').is_file() and not (thu_muc / '.ky_bu.khoa').exists()
    assert ban_ghi['su_kien'][-1]['loai'] == 'ky_bu' and ban_ghi['su_kien'][-1]['chi_tiet']['nguon'] == 'máy tính'
    x = next(x for x in may.get(f'{URL}/da-luu', params={'ngay': hom_nay}).json()['ds'] if x['id'] == id_)
    assert x['co_chu_ky'] is True and x['da_sua'] is False
    r = may.post(f'{URL}/da-luu/ky-bu', json={'id': id_, 'don_id': b})
    assert r.status_code == 409 and r.json()['ma'] == 'da_ky' and gcn.read_bytes() == moi
    r = may.post(f'{URL}/da-luu/ky-bu', json={'id': '20200101_000000_abcd', 'don_id': b})
    assert r.status_code == 404 and r.json()['ma'] == 'khong_co'


def test_in_ca_ngay_ghep_don_kem_cccd_in_hai_mat(du_luu, may, pdf_gia):
    """14/11/2026 — nút In cả ngày: mọi đơn đã lưu trong ngày (mới nhất trước), mỗi đơn GCN.pdf rồi GT.pdf, file lẻ trang thêm một trang
    trắng (in hai mặt: file sau bắt đầu ở tờ mới); đơn mất file → bỏ qua, đếm ở X-GTDD-Thieu; ngày sai 422, ngày không đơn 404. Chỉ đọc."""
    from pypdf import PdfReader
    a = _du_anh(du_luu, may)
    assert may.post(f'{URL}/luu-ho-so', json={**_don(), 'don_id': a, 'thon': 'Chợ Sa'}).status_code == 200   # GCN 1 trang + GT 1 trang
    b = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    assert may.post(f'{URL}/luu-ho-so', json={**_don(thua='68'), 'don_id': b, 'thon': 'Chợ Sa'}).status_code == 200   # không thẻ: GCN 2 trang
    hom_nay = date.today().isoformat()
    truoc = _anh_chup(du_luu.DIA_BAN_DIR)
    r = may.get(f'{URL}/da-luu/in', params={'ngay': hom_nay})
    assert r.status_code == 200 and r.headers['content-type'] == 'application/pdf' and r.headers['x-gtdd-thieu'] == '0'
    assert 'inline' in r.headers['content-disposition'] and '_2_don.pdf' in r.headers['content-disposition']
    trang = PdfReader(io.BytesIO(r.content)).pages
    assert len(trang) == 2 + 2 + 2                     # đơn 68: 2 trang | đơn 67: GCN 1 + trắng, GT 1 + trắng
    assert _anh_chup(du_luu.DIA_BAN_DIR) == truoc
    goc = du_luu.thu_muc_nguon_ddk('Chợ Sa', du_luu.INPUT_BIEU_MAU_DA_KY)
    (goc / 'CHUACOGIAY_07519_23_68' / 'CHUACOGIAY_07519_23_68 - GCN.pdf').unlink()
    r = may.get(f'{URL}/da-luu/in', params={'ngay': hom_nay})
    assert r.headers['x-gtdd-thieu'] == '1' and len(PdfReader(io.BytesIO(r.content)).pages) == 4
    assert may.get(f'{URL}/da-luu/in', params={'ngay': '14-11-2026'}).status_code == 422
    r = may.get(f'{URL}/da-luu/in', params={'ngay': '2000-01-01'})
    assert r.status_code == 404 and r.json()['ma'] == 'khong_co'


def test_ghep_in_hai_mat_them_trang_trang_sau_file_le(tmp_path):
    """DD.ghep_in_hai_mat: file 1 / 2 / 3 trang → 2 + 2 + 4 trang; trang trắng cùng khổ trang cuối của file đó."""
    from conftest import pdf_gia as tao
    from pypdf import PdfReader
    tep = [tao(tmp_path / f'{n}.pdf', pages=n) for n in (1, 2, 3)]
    rd = PdfReader(io.BytesIO(DD.ghep_in_hai_mat(tep)))
    assert len(rd.pages) == 8
    goc = PdfReader(str(tep[0])).pages[0].mediabox
    assert (rd.pages[1].mediabox.width, rd.pages[1].mediabox.height) == (goc.width, goc.height)


def test_dung_don_cho_may_chu_trung_tam(du_luu, may, pdf_gia):
    """Nơi làm = Máy chủ trung tâm (16/11/2026): /dung-don dựng mã + thôn + hai PDF (base64) + ảnh của phiên, không ghi gì trên máy;
    chi_kiem chỉ mã / thôn; chu_ky base64 (chữ ký điện thoại chờ ghép) thay chữ ký của phiên, ngay giữ ngày trên đơn."""
    import base64
    import re
    a = may.post(f'{URL}/dien-thoai/phien', json={}).json()['id']
    _gui(_kho_don(du_luu), a, 'truoc', 'sau')
    truoc = _anh_chup(du_luu.DIA_BAN_DIR)
    k = may.post(f'{URL}/dung-don', json={**_don(dia_chi_thua='Thôn Chợ Sa, p, t'), 'don_id': a, 'chi_kiem': True}).json()
    assert k['ma'] == 'CHUACOGIAY_07519_23_67' and k['thon'] == 'Chợ Sa' and k['thon_ds'] == ['An Đức', 'Chợ Sa'] and not pdf_gia
    r = may.post(f'{URL}/dung-don', json={**_don(dia_chi_thua='Thôn Chợ Sa, p, t'), 'don_id': a})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d['ma'] == 'CHUACOGIAY_07519_23_67' and d['ho_ten'] == 'nguyễn văn thử' and d['so_thua'] == 1 and d['mau'] == 'dat_o'
    assert base64.b64decode(d['tep']['don']).startswith(b'%PDF') and base64.b64decode(d['tep']['cccd']).startswith(b'%PDF')
    assert d['tep']['chu_ky'] is None and d['tep']['truoc'] and any('chữ ký' in c for c in d['canh_bao'])
    ky = base64.b64encode(_chu_ky()).decode()
    d2 = may.post(f'{URL}/dung-don', json={**_don(), 'thon': 'An Đức', 'ngay': '2026-11-12', 'chu_ky': ky}).json()
    assert d2['thon'] == 'An Đức' and base64.b64decode(d2['tep']['chu_ky']).startswith(b'\x89PNG') and d2['tep']['cccd'] is None
    chu = ' '.join(re.sub(r'<[^>]+>', '', pdf_gia[-1]).split())
    assert pdf_gia[-1].count('<img') == 1 and 'ngày 12 tháng 11 năm 2026' in chu         # chữ ký gửi kèm + ngày giữ nguyên
    r = may.post(f'{URL}/dung-don', json={**_don(), 'chu_ky': 'khong phai base64!'})
    assert r.status_code == 422
    r = may.post(f'{URL}/dung-don', json={**_don(), 'thon': 'Thôn Lạ'})
    assert r.status_code == 422 and r.json()['truong'] == 'thon'
    assert _anh_chup(du_luu.DIA_BAN_DIR) == truoc                      # không ghi gì vào dữ liệu địa bàn


def test_da_luu_co_ho_so_phien_ddk(du_luu, may, monkeypatch):
    """18/11/2026 — cột Theo ngày có cả hồ sơ đơn trong các phiên ddk_<thôn> (quét / OCR): ngày tới rõ từ 17.11 → đúng ngày (có giờ),
    trước đó / vừa chuyển từ phiên khác sang → mục "Trước 17.11"; mọi thôn; mã đã có đơn trong sổ đơn không hiện lại; mở PDF, nạp vào form."""
    from datetime import datetime

    from conftest import pdf_gia as tao
    from core import don_phien_ddk as DP
    from core import so_don as SD
    luc = {'CHUACOGIAY_07519_1_1': datetime(2026, 11, 10, 9, 0), 'CHUACOGIAY_07519_1_2': datetime(2026, 11, 17, 11, 2),
           'CHUACOGIAY_07519_1_3': datetime(2026, 11, 17, 12, 40), 'CHUACOGIAY_07519_1_4': datetime(2026, 11, 17, 12, 41),
           'CHUACOGIAY_07519_2_1': datetime(2026, 11, 18, 8, 15)}
    monkeypatch.setattr(DP, 'luc_tao', lambda p: luc[p.name])

    def phien(ten, thon, cac_ma, lan_chay):
        dot = du_luu.DIA_BAN_DIR / 'dot' / ten
        for ma in cac_ma:
            tao(dot / 'ho_so' / ma / f'{ma} - GCN.pdf', pages=1)
            tao(dot / 'ho_so' / ma / f'{ma} - GT.pdf', pages=1)
            (dot / 'ho_so' / ma / f'{ma}.json').write_text(json.dumps({'ma_ho_so': ma, 'don': {'ho_ten': {'value': f'NGƯỜI {ma[-3:]}'},
                                                                                              'thua': [{}]}}, ensure_ascii=False), encoding='utf-8')
        (dot / 'manifest.json').write_text(json.dumps({'don_vi': thon, 'lan_chay': lan_chay}, ensure_ascii=False), encoding='utf-8')
    phien('ddk_an_duc', 'An Đức', ['CHUACOGIAY_07519_1_1', 'CHUACOGIAY_07519_1_2', 'CHUACOGIAY_07519_1_3', 'CHUACOGIAY_07519_1_4'],
          [{'thoi_gian': '2026-11-17T11:00:00', 'chuyen_tu': 'ddk_cu'}, {'thoi_gian': '2026-11-17T13:00:00', 'ho_so_moi': 2}])
    phien('ddk_cho_sa', 'Chợ Sa', ['CHUACOGIAY_07519_2_1'], [])
    SD.SoDon(du_luu.NHAP_DON_DIR).tao({'ma': 'CHUACOGIAY_07519_1_4', 'thon': 'An Đức', 'mau': 'dat_o', 'ho_ten': 'x', 'thua': []},
                                      luc=datetime(2026, 11, 12, 8, 0))

    d = may.get(f'{URL}/da-luu', params={'ngay': '2026-11-17'}).json()
    assert d['ngay'] == '2026-11-17' and d['ds'] == [] and d['tong']['ho_so'] == 1
    assert [(x['ma'], x['ho_ten'], x['thon'], x['gio'], x['so_thua'], x['co_don'], x['co_gt']) for x in d['ho_so']] ==         [('CHUACOGIAY_07519_1_3', 'NGƯỜI 1_3', 'An Đức', '12:40', 1, True, True)]
    cac = {x['ngay']: x for x in d['cac_ngay']}
    assert d['cac_ngay'][-1] == {'ngay': 'truoc', 'nhan': 'Trước 17.11', 'so': 2}
    assert cac['2026-11-18']['so'] >= 1 and cac['2026-11-12']['so'] == 1                       # 1_4 chỉ là đơn của sổ đơn ngày 12.11
    t = may.get(f'{URL}/da-luu', params={'ngay': 'truoc'}).json()
    assert t['nhan_ngay'] == 'Trước 17.11' and [(x['ma'], x['gio']) for x in t['ho_so']] == [('CHUACOGIAY_07519_1_2', ''), ('CHUACOGIAY_07519_1_1', '')]
    assert [x['ma'] for x in may.get(f'{URL}/da-luu/tim', params={'tu': 'người 2_1'}).json()['ho_so']] == ['CHUACOGIAY_07519_2_1']
    # thôn đang chọn không lọc hồ sơ phiên (18/11/2026 — như đơn đã lưu ở cột: mọi thôn)
    assert may.put('/api/thon/dang-chon', json={'tdp': 'chợ sa'}).json()['tdp'] == 'Chợ Sa'
    c = may.get(f'{URL}/da-luu', params={'ngay': 'truoc'}).json()
    assert c['ngay'] == 'truoc' and len(c['ho_so']) == 2
    assert may.put('/api/thon/dang-chon', json={'tdp': ''}).status_code == 200
    # mở PDF: tra theo mã trong phiên, không nhận đường dẫn
    h = d['ho_so'][0]
    r = may.get(f'{URL}/ho-so-ddk/tep', params={'phien': h['phien'], 'ma': h['ma'], 'loai': 'cccd'})
    assert r.status_code == 200 and r.content[:4] == b'%PDF'
    # bấm hồ sơ: khung bên phải hiện bản quét gốc — đơn nối tiếp CCCD trong một PDF (thiếu GT thì chỉ đơn)
    import io

    from pypdf import PdfReader
    r = may.get(f'{URL}/ho-so-ddk/tep', params={'phien': h['phien'], 'ma': h['ma'], 'loai': 'ca'})
    assert r.status_code == 200 and len(PdfReader(io.BytesIO(r.content)).pages) == 2
    (du_luu.DIA_BAN_DIR / 'dot' / 'ddk_an_duc' / 'ho_so' / h['ma'] / f'{h["ma"]} - GT.pdf').unlink()
    r = may.get(f'{URL}/ho-so-ddk/tep', params={'phien': h['phien'], 'ma': h['ma'], 'loai': 'ca'})
    assert r.status_code == 200 and len(PdfReader(io.BytesIO(r.content)).pages) == 1
    for tham in ({'phien': 'ocr_an_duc', 'ma': h['ma'], 'loai': 'don'}, {'phien': '../x', 'ma': h['ma'], 'loai': 'don'},
                 {'phien': 'ddk_an_duc', 'ma': 'khong_co', 'loai': 'don'}):
        assert may.get(f'{URL}/ho-so-ddk/tep', params=tham).status_code == 404
        assert may.get(f'{URL}/ho-so-ddk/form', params={k: v for k, v in tham.items() if k != 'loai'}).status_code == 404
    # bấm hồ sơ → kết quả đọc đổi sang ô nhập của trang (core/nhap_don_form.form_ocr), nạp vào form như đơn mới
    f = may.get(f'{URL}/ho-so-ddk/form', params={'phien': h['phien'], 'ma': h['ma']}).json()
    assert (f['ma'], f['form']['ho_ten'], f['form']['mau']) == ('CHUACOGIAY_07519_1_3', 'NGƯỜI 1_3', 'nn1')


def test_menu_chuot_phai_xem_va_xuat_don_da_luu(du_luu, may, pdf_gia):
    """18/11/2026 — nút Xuất file trên hàng nút bỏ; menu chuột phải của từng đơn ở cột Theo ngày: Xem PDF đơn / CCCD = đúng file đã lưu,
    Xuất Word (.docx) = dựng lại từ dữ liệu đã lưu (kèm chữ ký + thẻ đã lưu), Xuất PDF = file đơn đã lưu. Không ghi gì."""
    a = _du_anh(du_luu, may)
    r = may.post(f'{URL}/luu-ho-so', json={**_don(), 'don_id': a, 'thon': 'Chợ Sa'})
    assert r.status_code == 200, r.json()
    id_ = r.json()['da_luu_id']
    tm = du_luu.DIA_BAN_DIR / 'dau_vao' / 'bieu_mau_da_ky' / 'Chợ Sa' / MA
    truoc = _anh_chup(du_luu.DIA_BAN_DIR)
    don = may.get(f'{URL}/da-luu/tep', params={'id': id_, 'loai': 'don'})
    assert don.status_code == 200 and don.content == (tm / f'{MA} - GCN.pdf').read_bytes()
    assert may.get(f'{URL}/da-luu/tep', params={'id': id_, 'loai': 'cccd'}).content == (tm / f'{MA} - GT.pdf').read_bytes()
    w = may.get(f'{URL}/da-luu/tep', params={'id': id_, 'loai': 'word'})
    assert w.status_code == 200 and w.content[:2] == b'PK' and unquote(w.headers['content-disposition']).endswith('.docx')
    d = Document(io.BytesIO(w.content))
    assert 'NGUYỄN VĂN THỬ' in '\n'.join(p.text for p in d.paragraphs).upper() and d.inline_shapes          # chữ ký / thẻ đã lưu
    assert _anh_chup(du_luu.DIA_BAN_DIR) == truoc                                                            # chỉ đọc
    assert may.get(f'{URL}/da-luu/tep', params={'id': id_, 'loai': 'x'}).status_code == 422
    assert may.get(f'{URL}/da-luu/tep', params={'id': '20200101_000000_abcd', 'loai': 'don'}).status_code == 404
    (tm / f'{MA} - GT.pdf').unlink()
    assert may.get(f'{URL}/da-luu/tep', params={'id': id_, 'loai': 'cccd'}).status_code == 404
