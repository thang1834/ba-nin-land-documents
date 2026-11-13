"""API trang Đổi tên theo mã GCN — danh sách kiểm 04 "Bổ sung sau soát" mục D (DT-…) và các chốt A9–A11, B26–B34; tương đương
tests/test_doi_ten_gcn_ui.py (AppTest). doc_ma_pdf giả (không chạy RapidOCR), máy không gọi được model OCR, không mở hộp thoại thật."""

import os
import time

import pytest

from conftest import pdf_gia
from core import commands, paths

URL = '/api/doi-ten'
MA = {'1.pdf': ('CI 540230', False, ''), '2.pdf': ('CI 540229', False, ''), '3.pdf': ('CI 540228', False, ''),
      '4.pdf': ('CL 540198', False, ''), '5.pdf': (None, True, 'khong_doc_duoc')}


@pytest.fixture
def m(dia_ban_tam, tmp_path, monkeypatch):
    import doi_ten_gcn as DT
    from ocr import toa_do
    tm = tmp_path / 'quet'
    for ten in MA:
        pdf_gia(tm / ten)
    da_doc = []

    def doc(p, luong=None, bao_trang=None):
        da_doc.append(p.name)
        ma, kiem, ly_do = MA[p.name]
        return {'ma': ma, 'can_kiem': kiem, 'ly_do': ly_do, 'ung_vien': [ma] if ma else [], 'trang': 1,
                'khung': [0.5, 0.8, 0.7, 0.84] if ma else None, 'phieu': {ma: {'phieu': 4, 'diem': 0.99, 'sach': True}} if ma else {},
                'anh': b'\xff\xd8jpeg'}
    monkeypatch.setattr(DT, 'doc_ma_pdf', doc)
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: True)
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (False, 'chưa có khóa'))
    monkeypatch.setattr(DT, 'goi_y_song_song', lambda may, so_file=None, toc_do=None: (1, 1))
    monkeypatch.setattr(paths, 'chon_thu_muc', lambda *a, **k: pytest.fail('test không được mở hộp chọn thư mục thật'))
    monkeypatch.setattr(paths, 'mo_thu_muc', lambda p: None)
    return type('M', (), {'DT': DT, 'tm': tm, 'da_doc': da_doc})


def _cho(dieu_kien, giay=20):
    het = time.monotonic() + giay
    while not dieu_kien():
        assert time.monotonic() < het, 'chờ quá lâu'
        time.sleep(0.05)


def _doc_xong(may, dv, tm, **kw):
    r = may.post(f'{URL}/doc', json={'thu_muc': str(tm), **kw})
    assert r.status_code == 202, r.json()
    tv = dv.noi_bo.lay(f'doi_ten:{os.path.normcase(str(tm))}')
    assert tv.cho_xong(20)
    return tv


def test_thu_muc_sai_trong_va_gan_nhat(m, may):
    """DT-22, DT-24, A11: trống / không phải thư mục → 422 đúng câu; dán kèm nháy kép vẫn nhận; thư mục hợp lệ nhớ ngay (kể cả chưa có PDF)."""
    r = may.post(f'{URL}/mo', json={'thu_muc': '  '})
    assert r.status_code == 422 and r.json()['truong'] == 'thu_muc'
    r = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm / 'khong_co')})
    assert r.status_code == 422 and r.json()['loi'] == 'Không thấy thư mục này trên máy — kiểm tra lại đường dẫn.'
    (m.tm / 'rong').mkdir()
    r = may.post(f'{URL}/mo', json={'thu_muc': f'"{m.tm / "rong"}"'})
    assert r.status_code == 200 and r.json()['thu_muc'] == str(m.tm / 'rong')
    assert may.get(f'{URL}/gan-nhat').json()['thu_muc'] == str(m.tm / 'rong')
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm / 'rong')}).json()
    assert d['so_pdf'] == 0 and d['trong'].startswith('Thư mục chưa có file PDF nào nằm ngay bên trong')


def test_doc_ma_bang_va_doi_ten(m, may, dv):
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm)}).json()
    assert d['so_pdf'] == 5 and d['da_doc'] == 0 and d['nut_doc'] == 'Đọc mã 5 file' and d['bang'] == []           # DT-34
    assert d['cau_may'].startswith('Máy này: ') and 'Gợi ý đọc **1** luồng' in d['cau_may'] and not d['co_llm']
    tv = _doc_xong(may, dv, m.tm)
    assert tv.trang_thai == 'xong' and tv.tien_do['i'] == 5 and tv.tien_do['cau'].startswith('Đã đọc 5/5 file (vừa xong ')
    assert len(tv.ket_qua['vua_xong']) == 5 and set(tv.ket_qua['vua_xong'][0]) >= {'ten', 'ma', 'ket_qua'}             # DT-35
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm)}).json()
    assert d['da_doc'] == 5 and d['can_doc'] == 0
    bang = {r['ten']: r for r in d['bang']}
    assert [r['khoa_tt'] for r in d['bang']] == ['can_kiem', 'khong_ma', 'chac', 'chac', 'chac']                        # DT-36: nhóm
    assert bang['4.pdf']['ghi_chu'] and not bang['4.pdf']['doi']                    # DT-15: chữ đầu CL một lần, CI ba lần → Cần kiểm
    assert bang['1.pdf']['doi'] and bang['1.pdf']['tinh_trang'] == 'Chắc' and not bang['5.pdf']['doi']                 # DT-05
    assert bang['1.pdf']['anh'] and may.get(f'{URL}/anh/{bang["1.pdf"]["anh"]}').content == b'\xff\xd8jpeg'
    assert may.get(f'{URL}/anh/khong_co_ma').status_code == 404
    assert d['tom_tat'].startswith('Sẽ đổi tên **3** file · 1 dòng Cần kiểm chưa tick · 1 chưa có mã') and d['se_doi'] == 3   # DT-38
    # sửa mã dòng 5 (chưa tick sẵn) = đồng ý đổi (DT-17); sửa sai dạng → ma_sai, không đổi (DT-16)
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm), 'sua': {'5.pdf': {'ma': 'cd540000'}, '2.pdf': {'doi': False},
                                                                           'khong_co.pdf': {'ma': 'AA 111111'}}}).json()
    bang = {r['ten']: r for r in d['bang']}
    assert bang['5.pdf']['doi'] and bang['5.pdf']['khoa_tt'] == 'sua_tay' and not bang['2.pdf']['doi'] and d['se_doi'] == 3
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm), 'sua': {'5.pdf': {'ma': 'xx'}}}).json()
    assert {r['ten']: r for r in d['bang']}['5.pdf']['khoa_tt'] == 'ma_sai' and d['chu_thich'][0]['ten'] == '5.pdf'
    # Đổi tên: máy chủ tự tính kế hoạch (DT-02), một file nhật ký (DT-08)
    r = may.post(f'{URL}/doi', json={'thu_muc': str(m.tm), 'sua': {'5.pdf': {'ma': 'CD 540000'}, '2.pdf': {'doi': False}}})
    assert r.status_code == 200, r.json()
    kq = r.json()
    assert kq['thanh_cong'].startswith('Đã đổi tên 3 file — nhật ký của lần này: nhat_ky_doi_ten_') and kq['loi'] == []
    ten = sorted(p.name for p in m.tm.iterdir() if p.is_file())
    assert 'CI540230.pdf' in ten and 'CD540000.pdf' in ten and '2.pdf' in ten and sum(t.startswith('nhat_ky_doi_ten_') for t in ten) == 1
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm)}).json()
    assert {r['ten']: r for r in d['bang']}['CI540230.pdf']['khoa_tt'] == 'da_dung'                                    # DT-07
    assert d['nhat_ky_doi_ten']['so_lan'] == 1 and len(d['nhat_ky_doi_ten']['dong']) == 3
    r = may.post(f'{URL}/doi', json={'thu_muc': str(m.tm), 'sua': {'2.pdf': {'doi': False}, '4.pdf': {'doi': False}}})
    assert r.status_code == 409 and r.json()['ma'] == 'khong_co_gi'                                                   # DT-28


def test_dang_doc_khoa_doi_ten_va_doc_lai_va_dung(m, may, dv, monkeypatch):
    """DT-06, B26, B28: thư mục đang đọc → Đổi tên / Đọc lại / đọc lần hai → 423; Dừng giữ phần đã đọc."""
    goc = m.DT.doc_ma_pdf

    def cham(p, luong=None, bao_trang=None):
        time.sleep(0.4)
        return goc(p, luong)
    monkeypatch.setattr(m.DT, 'doc_ma_pdf', cham)
    r = may.post(f'{URL}/doc', json={'thu_muc': str(m.tm)})
    assert r.status_code == 202
    try:
        for u, j in (('doi', {'thu_muc': str(m.tm)}), ('doc-lai', {'thu_muc': str(m.tm)}), ('doc', {'thu_muc': str(m.tm)})):
            r = may.post(f'{URL}/{u}', json=j)
            assert r.status_code == 423 and r.json()['ma'] == 'dang_khoa', u
        assert sorted(p.name for p in m.tm.glob('*.pdf')) == sorted(MA)                 # 423 → không đổi tên file nào
        _cho(lambda: len(m.da_doc) >= 2)
        assert may.post(f'{URL}/dung', json={'thu_muc': str(m.tm)}).json() == {'da_dung': True}
    finally:
        tv = dv.noi_bo.lay(f'doi_ten:{os.path.normcase(str(m.tm))}')
        assert tv.cho_xong(20)
    assert tv.trang_thai == 'dung' and 2 <= len(m.da_doc) < 5
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm)}).json()
    assert 2 <= d['da_doc'] < 5                                                                                         # DT-12
    assert not [p for p in m.tm.iterdir() if p.name.startswith('nhat_ky_doi_ten')]          # chưa đổi tên file nào (lượt đọc thì có nhật ký đọc)


def test_doc_lai_tu_dau_giu_ma_da_duyet(m, may, dv):
    _doc_xong(may, dv, m.tm)
    m.da_doc.clear()
    r = may.post(f'{URL}/doc-lai', json={'thu_muc': str(m.tm)})
    assert r.status_code == 200
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm)}).json()
    assert d['da_doc'] == 0 and sorted(p.name for p in m.tm.glob('*.pdf')) == sorted(MA)                              # DT-20


def test_khong_rapidocr_va_khong_ghi_duoc(m, may, dv, monkeypatch):
    from ocr import toa_do
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: False)
    r = may.post(f'{URL}/doc', json={'thu_muc': str(m.tm)})
    assert r.status_code == 409 and r.json()['ma'] == 'khong_rapidocr'                                                # DT-26
    monkeypatch.setattr(toa_do, 'co_rapidocr', lambda: True)
    _doc_xong(may, dv, m.tm)

    def hong(*a, **k):
        raise PermissionError(13, 'Access is denied')
    monkeypatch.setattr(m.DT.tempfile, 'mkstemp', hong)
    r = may.post(f'{URL}/doi', json={'thu_muc': str(m.tm)})
    assert r.status_code == 422 and r.json()['loi'].startswith('Chưa đổi tên file nào — không ghi được vào thư mục này:')       # DT-09
    assert sorted(p.name for p in m.tm.glob('*.pdf')) == sorted(MA)


def test_loi_ghi_sau_khi_da_doi_bao_dung(m, may, dv, monkeypatch):
    """DT-10, A9 (PR #135): ghi nhật ký hỏng SAU khi đã đổi → báo đúng số file đã đổi kèm cảnh báo, không nói "chưa đổi file nào"."""
    _doc_xong(may, dv, m.tm)

    def hong(*a, **k):
        raise OSError(28, 'No space left on device')
    monkeypatch.setattr(m.DT, '_luu_nhat_ky', hong)
    r = may.post(f'{URL}/doi', json={'thu_muc': str(m.tm)})
    assert r.status_code == 200, r.json()
    kq = r.json()
    assert kq['thanh_cong'].startswith('Đã đổi tên 3 file') and 'file nhật ký' in kq['canh_bao'] and kq['canh_bao'].startswith('Đã đổi tên 3 file')
    assert (m.tm / 'CI540230.pdf').is_file()


def test_chon_mo_thu_muc_va_ngu_canh(m, may, may_khac, dv, monkeypatch, dia_ban_tam):
    """DT-19, DT-21, DT-23: hộp chọn trả '' (Hủy) / None (không mở được); mở thư mục chỉ khi là thư mục; không cần địa bàn."""
    monkeypatch.setattr(paths, 'chon_thu_muc', lambda *a, **k: None)
    assert may.post(f'{URL}/chon-thu-muc', json={'hien': ''}).json() == {'thu_muc': '', 'khong_mo': True}
    monkeypatch.setattr(paths, 'chon_thu_muc', lambda *a, **k: str(m.tm))
    assert may.post(f'{URL}/chon-thu-muc', json={'hien': ''}).json() == {'thu_muc': str(m.tm), 'khong_mo': False}
    with dv.khoa.giu(f'doi_ten:hop_thoai:{dv.root}'):
        assert may.post(f'{URL}/chon-thu-muc', json={}).status_code == 423
    mo = []
    monkeypatch.setattr(paths, 'mo_thu_muc', mo.append)
    assert may.post(f'{URL}/mo-thu-muc', json={'thu_muc': str(m.tm / '1.pdf')}).status_code == 422 and mo == []
    assert may.post(f'{URL}/mo-thu-muc', json={'thu_muc': str(m.tm)}).status_code == 200 and mo == [m.tm]
    dia_ban_tam.tao_dia_ban('Bắc Ninh', 'Cẩm Lý', root=dia_ban_tam.DATA_ROOT)
    may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'bac_ninh/cam_ly'})
    assert may_khac.post(f'{URL}/doi', json={'thu_muc': str(m.tm)}).json()['ma'] == 'ngu_canh_doi'
    dia_ban_tam.dat_dia_ban(None, root=dia_ban_tam.DATA_ROOT, root_mau=dia_ban_tam.MAU_ROOT)
    may.lay_nc()
    assert may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm)}).status_code == 200                                 # DT-21
    assert may.c.post(f'{URL}/doi', headers={'X-GTDD': '1'}, json={'thu_muc': str(m.tm)}).status_code == 422          # thiếu ngữ cảnh


def test_dang_doi_ten_thi_doc_423(m, may, dv):
    """DT-06 chiều ngược (soát #151): Đổi tên / Đọc lại đang giữ khóa ghi của thư mục → ▶ Đọc 423, không bắt đầu đọc."""
    with dv.khoa.giu(f'doi_ten:{os.path.normcase(str(m.tm))}:ghi'):
        r = may.post(f'{URL}/doc', json={'thu_muc': str(m.tm)})
        assert r.status_code == 423 and r.json()['ma'] == 'dang_khoa'
    assert m.da_doc == [] and dv.noi_bo.lay(f'doi_ten:{os.path.normcase(str(m.tm))}') is None
    _doc_xong(may, dv, m.tm)


def test_trung_ma_chuyen_vao_thu_muc_trung(m, may, dv, monkeypatch):
    """#134: hai hồ sơ cùng mã → một file mang tên mã, file kia chuyển vào _trung, nhật ký ghi "Trùng"."""
    monkeypatch.setitem(MA, '2.pdf', ('CI 540230', False, ''))
    _doc_xong(may, dv, m.tm)
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm)}).json()
    tt = sorted(r['khoa_tt'] for r in d['bang'] if r['ten'] in ('1.pdf', '2.pdf'))
    assert tt == ['chac', 'trung_chuyen'] and 'chuyển **1** file trùng mã vào thư mục _trung' in d['tom_tat']
    kq = may.post(f'{URL}/doi', json={'thu_muc': str(m.tm)}).json()
    assert kq['thanh_cong'].startswith('Đã đổi tên 2 file, chuyển 1 file trùng mã vào thư mục _trung'), kq
    assert (m.tm / 'CI540230.pdf').is_file() and len(list((m.tm / '_trung').glob('*.pdf'))) == 1
    nk = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm)}).json()['nhat_ky_doi_ten']['dong']
    assert any(dg['ket_qua'].startswith('Trùng') for dg in nk)


def test_file_gop_moi_gcn_mot_dong_tach_ra_file_rieng(m, may, dv, monkeypatch):
    """Người dùng 13/11/2026: file có từ hai GCN → mỗi GCN một dòng bảng (khóa dòng '<tên>|<thứ tự>', kèm trang), sửa mã / tick theo
    khóa dòng, ảnh mã riêng từng GCN; bấm Đổi tên là cắt riêng các trang GCN, file gốc tách đủ thì vào _goc; tiến độ đọc theo trang;
    mỗi lượt đọc một file nhật ký Excel."""
    pdf_gia(m.tm / 'gop.pdf', pages=6)

    def mot(ma, trang, kiem=False):
        return {'ma': ma, 'can_kiem': kiem, 'ly_do': 'mot_phieu' if kiem else '', 'ung_vien': [ma], 'trang': trang[0], 'cac_trang': trang,
                'khung': [0.5, 0.8, 0.7, 0.84], 'phieu': {ma: {'phieu': 4, 'diem': 0.99, 'sach': True}}, 'anh': b'\xff\xd8' + ma.encode()}
    goc = m.DT.doc_ma_pdf

    def doc(p, luong=None, bao_trang=None):
        if p.name != 'gop.pdf':
            return goc(p, luong)
        for i in range(6):
            bao_trang(i, 6)
        gcn = [mot('CI 540301', [3, 4]), mot('CI 540302', [5, 6], True)]
        return {**gcn[0], 'so_trang': 6, 'gcn': gcn}
    monkeypatch.setattr(m.DT, 'doc_ma_pdf', doc)
    tv = _doc_xong(may, dv, m.tm)
    assert tv.trang_thai == 'xong' and tv.ket_qua['nhat_ky'].startswith('nhat_ky_doc_ma_') and (m.tm / tv.ket_qua['nhat_ky']).is_file()
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm)}).json()
    assert d['so_pdf'] == 6 and d['da_doc'] == 6 and len(d['bang']) == 7
    bang = {r['khoa']: r for r in d['bang']}
    assert (bang['gop.pdf|0']['ten'], bang['gop.pdf|0']['tach'], bang['gop.pdf|0']['trang'], bang['gop.pdf|0']['doi']) == ('gop.pdf', True, '3–4', True)
    assert (bang['gop.pdf|1']['khoa_tt'], bang['gop.pdf|1']['doi'], bang['1.pdf']['tach'], bang['1.pdf']['khoa']) == ('can_kiem', False, False, '1.pdf')
    assert may.get(f'{URL}/anh/{bang["gop.pdf|1"]["anh"]}').content == b'\xff\xd8CI 540302'
    assert d['file_gop'] == [{'ten': 'gop.pdf', 'cau': '6 trang → **2 GCN** (4 trang), 2 trang giấy tờ khác không thuộc GCN nào (ở lại file gốc)'}]
    assert d['tom_tat'].startswith('Sẽ đổi tên **3** file · tách **1** GCN ra file riêng') and (d['se_doi'], d['so_tach']) == (4, 1)
    assert {'ten': 'gop.pdf (trang 3–4)', 'ten_moi': 'CI540301.pdf', 'nguon': 'Máy đọc'} in d['xem_truoc']
    # người dùng 13/11/2026 ("trung bình tận 44 giây" — lô có file 346 trang): tốc độ tính theo TRANG khi biết số trang
    assert d['nhat_ky_doc']['tom_tat'].endswith(' giây/trang (6 trang)')
    sua ={'gop.pdf|1': {'ma': 'ci540303'}, '1.pdf': {'doi': False}, '2.pdf': {'doi': False}, '3.pdf': {'doi': False}}
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm), 'sua': sua}).json()
    assert {r['khoa']: r for r in d['bang']}['gop.pdf|1']['khoa_tt'] == 'sua_tay' and (d['se_doi'], d['so_tach']) == (2, 2)
    kq = may.post(f'{URL}/doi', json={'thu_muc': str(m.tm), 'sua': sua}).json()
    assert kq['thanh_cong'].startswith('Đã tách 2 GCN ra file riêng (chuyển 1 file gốc đã tách đủ vào thư mục _goc) — nhật ký của lần này: '), kq
    assert kq['loi'] == [] and (m.tm / '_goc' / 'gop.pdf').is_file() and not (m.tm / 'gop.pdf').exists()
    assert (m.tm / 'CI540301.pdf').is_file() and (m.tm / 'CI540303.pdf').is_file()
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm)}).json()
    assert d['file_gop'] == [] and {r['ten']: r['khoa_tt'] for r in d['bang']}['CI540303.pdf'] == 'da_dung' and d['can_doc'] == 0
    nk = d['nhat_ky_doi_ten']['dong']
    assert [(g['ten_cu'], g['trang'], g['ten_moi']) for g in nk[::-1]] == [
        ('gop.pdf', '3–4', 'CI540301.pdf'), ('gop.pdf', '5–6', 'CI540303.pdf'), ('gop.pdf', '', '_goc/gop.pdf')]


def test_dung_giua_file_nhieu_trang(m, may, dv, monkeypatch):
    """File gộp hàng trăm trang: ⏹ Dừng có hiệu lực giữa file (kiểm ở mỗi trang), câu tiến độ theo trang."""
    def doc(p, luong=None, bao_trang=None):
        m.da_doc.append(p.name)
        for i in range(400):
            bao_trang(i, 400)
            time.sleep(0.02)
    monkeypatch.setattr(m.DT, 'doc_ma_pdf', doc)
    assert may.post(f'{URL}/doc', json={'thu_muc': str(m.tm)}).status_code == 202
    tv = dv.noi_bo.lay(f'doi_ten:{os.path.normcase(str(m.tm))}')
    try:
        _cho(lambda: ' — trang ' in tv.tien_do['cau'])
        assert tv.tien_do['cau'].startswith('Đang đọc 1.pdf — trang ') and tv.tien_do['cau'].endswith('/400')
        assert may.post(f'{URL}/dung', json={'thu_muc': str(m.tm)}).json() == {'da_dung': True}
    finally:
        assert tv.cho_xong(20)
    assert tv.trang_thai == 'dung' and m.da_doc == ['1.pdf']


def test_anh_doc_bo_nho_mot_lan_va_ma_theo_thu_muc(m, may, dv, monkeypatch, tmp_path):
    """Soát #151: GET /anh dùng bộ nhớ đọc mã đã nhớ đệm (mtime + cỡ) — không đọc lại cả JSON mỗi ảnh; mã ảnh theo từng thư mục (xem
    thư mục khác không làm mã ảnh của thư mục trước 404)."""
    from api.routers import doi_ten_gcn as R
    _doc_xong(may, dv, m.tm)
    bang = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm)}).json()['bang']
    dem = []
    goc = R.doc_kho
    monkeypatch.setattr(R, 'doc_kho', lambda *a, **k: dem.append(1) or goc(*a, **k))
    anh = [r['anh'] for r in bang if r['anh']]
    for a in anh:
        assert may.get(f'{URL}/anh/{a}').content == b'\xff\xd8jpeg'
    assert len(anh) == 5 and dem == []
    khac = tmp_path / 'khac'
    pdf_gia(khac / '1.pdf')
    _doc_xong(may, dv, khac)
    assert may.post(f'{URL}/ke-hoach', json={'thu_muc': str(khac)}).json()['bang'][0]['anh']
    assert may.get(f'{URL}/anh/{anh[0]}').status_code == 200


def test_bo_nho_dang_ghi_thu_lai_khong_coi_la_chua_doc(m, may, dv, monkeypatch):
    """Soát #151: PermissionError lúc lõi đang os.replace file bộ nhớ → thử lại; hỏng mãi → 422, không báo "chưa đọc file nào"."""
    from pathlib import Path
    _doc_xong(may, dv, m.tm)
    f = m.DT.tep_kho_nho(m.tm.resolve())
    goc = Path.read_text
    lan = []

    def doc(self, *a, **k):
        if self == f and len(lan) < 2:
            lan.append(1)
            raise PermissionError(13, 'Access is denied')
        return goc(self, *a, **k)
    monkeypatch.setattr(Path, 'read_text', doc)
    r = may.post(f'{URL}/doi', json={'thu_muc': str(m.tm), 'sua': {'1.pdf': {'doi': False}, '3.pdf': {'doi': False}}})
    assert r.status_code == 200 and r.json()['thanh_cong'].startswith('Đã đổi tên 1 file') and len(lan) == 2

    def hong(self, *a, **k):
        if self == f:
            raise PermissionError(13, 'Access is denied')
        return goc(self, *a, **k)
    monkeypatch.setattr(Path, 'read_text', hong)
    f.touch()                                    # đổi mtime: bỏ nhớ đệm
    r = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm)})
    assert r.status_code == 422 and r.json()['ma'] == 'khong_doc_duoc'


def test_thu_muc_chuan_hoa_va_canh_bao_trong_data(m, may, dv):
    """Soát #151: đường dẫn có '..' → một thư mục một khóa (resolve); thư mục trong data/ của chương trình → câu nhắc."""
    d = may.post(f'{URL}/mo', json={'thu_muc': str(m.tm / 'x' / '..')})
    assert d.status_code == 422 or d.json()['thu_muc'] == str(m.tm.resolve())
    (m.tm / 'x').mkdir()
    assert may.post(f'{URL}/mo', json={'thu_muc': str(m.tm / 'x' / '..')}).json()['thu_muc'] == str(m.tm.resolve())
    assert may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm)}).json()['canh_bao_thu_muc'] == ''
    trong = dv.root / 'data' / 'quet_thu'
    trong.mkdir(parents=True)
    assert may.post(f'{URL}/ke-hoach', json={'thu_muc': str(trong)}).json()['canh_bao_thu_muc'].startswith('Thư mục này nằm trong thư mục dữ liệu')


def test_hop_chon_thu_muc_khong_giu_khoa_ngu_canh(m, may, dv, monkeypatch):
    """Soát #151: lúc hộp chọn thư mục đang mở, đổi địa bàn (khóa ghi ngữ cảnh) không phải chờ."""
    lay_duoc = []

    def chon(*a, **k):
        with dv.khoa_nc.ghi(giay=0.5):           # còn giữ khóa đọc ngữ cảnh thì chỗ này 423
            lay_duoc.append(True)
        return str(m.tm)
    monkeypatch.setattr(paths, 'chon_thu_muc', chon)
    r = may.post(f'{URL}/chon-thu-muc', json={'hien': ''})
    assert r.status_code == 200 and lay_duoc == [True]
