"""API trang Đổi tên theo mã GCN — danh sách kiểm 04 "Bổ sung sau soát" mục D (DT-…) và các chốt A9–A11, B26–B34; tương đương
tests/test_doi_ten_gcn_ui.py (AppTest). doc_ma_pdf giả (không chạy RapidOCR), máy không gọi được model OCR, không mở hộp thoại thật."""

import os
import time

import pytest

from conftest import pdf_gia
from core import commands, paths

URL = '/api/doi-ten'
MA = {'1.pdf': ('CI 116230', False, ''), '2.pdf': ('CI 116229', False, ''), '3.pdf': ('CI 116228', False, ''),
      '4.pdf': ('CL 116198', False, ''), '5.pdf': (None, True, 'khong_doc_duoc')}


@pytest.fixture
def m(dia_ban_tam, tmp_path, monkeypatch):
    import doi_ten_gcn as DT
    from ocr import toa_do
    tm = tmp_path / 'quet'
    for ten in MA:
        pdf_gia(tm / ten)
    da_doc = []

    def doc(p, luong=None):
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
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm), 'sua': {'5.pdf': {'ma': 'cd116000'}, '2.pdf': {'doi': False},
                                                                           'khong_co.pdf': {'ma': 'AA 111111'}}}).json()
    bang = {r['ten']: r for r in d['bang']}
    assert bang['5.pdf']['doi'] and bang['5.pdf']['khoa_tt'] == 'sua_tay' and not bang['2.pdf']['doi'] and d['se_doi'] == 3
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm), 'sua': {'5.pdf': {'ma': 'xx'}}}).json()
    assert {r['ten']: r for r in d['bang']}['5.pdf']['khoa_tt'] == 'ma_sai' and d['chu_thich'][0]['ten'] == '5.pdf'
    # Đổi tên: máy chủ tự tính kế hoạch (DT-02), một file nhật ký (DT-08)
    r = may.post(f'{URL}/doi', json={'thu_muc': str(m.tm), 'sua': {'5.pdf': {'ma': 'CD 116000'}, '2.pdf': {'doi': False}}})
    assert r.status_code == 200, r.json()
    kq = r.json()
    assert kq['thanh_cong'].startswith('Đã đổi tên 3 file — nhật ký của lần này: nhat_ky_doi_ten_') and kq['loi'] == []
    ten = sorted(p.name for p in m.tm.iterdir() if p.is_file())
    assert 'CI116230.pdf' in ten and 'CD116000.pdf' in ten and '2.pdf' in ten and sum(t.startswith('nhat_ky_doi_ten_') for t in ten) == 1
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm)}).json()
    assert {r['ten']: r for r in d['bang']}['CI116230.pdf']['khoa_tt'] == 'da_dung'                                    # DT-07
    assert d['nhat_ky_doi_ten']['so_lan'] == 1 and len(d['nhat_ky_doi_ten']['dong']) == 3
    r = may.post(f'{URL}/doi', json={'thu_muc': str(m.tm), 'sua': {'2.pdf': {'doi': False}, '4.pdf': {'doi': False}}})
    assert r.status_code == 409 and r.json()['ma'] == 'khong_co_gi'                                                   # DT-28


def test_dang_doc_khoa_doi_ten_va_doc_lai_va_dung(m, may, dv, monkeypatch):
    """DT-06, B26, B28: thư mục đang đọc → Đổi tên / Đọc lại / đọc lần hai → 423; Dừng giữ phần đã đọc."""
    goc = m.DT.doc_ma_pdf

    def cham(p, luong=None):
        time.sleep(0.4)
        return goc(p, luong)
    monkeypatch.setattr(m.DT, 'doc_ma_pdf', cham)
    r = may.post(f'{URL}/doc', json={'thu_muc': str(m.tm)})
    assert r.status_code == 202
    try:
        for u, j in (('doi', {'thu_muc': str(m.tm)}), ('doc-lai', {'thu_muc': str(m.tm)}), ('doc', {'thu_muc': str(m.tm)})):
            r = may.post(f'{URL}/{u}', json=j)
            assert r.status_code == 423 and r.json()['ma'] == 'dang_khoa', u
        while len(m.da_doc) < 2:
            time.sleep(0.05)
        assert may.post(f'{URL}/dung', json={'thu_muc': str(m.tm)}).json() == {'da_dung': True}
    finally:
        tv = dv.noi_bo.lay(f'doi_ten:{os.path.normcase(str(m.tm))}')
        assert tv.cho_xong(20)
    assert tv.trang_thai == 'dung' and 2 <= len(m.da_doc) < 5
    d = may.post(f'{URL}/ke-hoach', json={'thu_muc': str(m.tm)}).json()
    assert 2 <= d['da_doc'] < 5                                                                                         # DT-12
    assert not [p for p in m.tm.iterdir() if p.name.startswith('nhat_ky')]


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
    assert (m.tm / 'CI116230.pdf').is_file()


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
