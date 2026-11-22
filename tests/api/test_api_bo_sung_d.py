"""API test thay các test AppTest (Streamlit) nhóm D còn thiếu ở tầng API (CAN_TEST_API_MOI): Rà soát OCR (ghi đúng bảng được chọn), Sổ theo dõi (lọc Đã nộp theo ô Đã thu / mã
Đơn ĐKĐĐ), danh sách thôn (cột Tờ bản đồ, thôn đang chọn bị bỏ), Đổi tên theo mã
GCN (Nối -GCN, ẩn cột bản đóng gói, cấu hình máy + số luồng).
Mỗi test ghi trong docstring test cũ nó thay. Chỉ dữ liệu giả."""

import os
import time

import pytest

from core import paths, tracker_io
from ocr import review
from test_api_doi_ten_gcn import MA, _doc_xong
from test_api_ra_soat_ocr import _bang, _doc, _dong, _form, _p, phien  # noqa: F401 — fixture phien
from test_api_so_theo_doi import _so

RS = '/api/ra-soat'
T = tracker_io.T


# ================================================================================================ Rà soát OCR
def test_hai_bang_cung_id_dong_ghi_dung_bang_chon(phien, may):
    """Thay TestC1Rv::test_rv_1_doi_bang_cung_id_dong_form_hien_gia_tri_bang_moi_va_luu_khong_ghi_gia_tri_bang_cu
    (tests/test_rs_ra_soat_ocr.py): phiên có hai bảng rà soát cùng ID dòng → đọc / lưu theo đúng bảng được chọn; bảng kia không đổi."""
    a = _p(phien)
    ten_b = 'ra_soat_moi_20261029_090000.xlsx'
    bp = a.parent / ten_b
    dong_b = _dong()
    dong_b[0]['C'] = 'ZZ 000 000'
    review.write_review(bp, dong_b, [], {'HS1': (2, 1), 'HS2': (1, 0)})
    t = time.time()
    os.utime(a, (t, t))
    os.utime(bp, (t - 100, t - 100))
    assert may.get(f'{RS}/phien').json()['phien'][0]['bang'] == ['ra_soat.xlsx', ten_b]                 # mới nhất trước
    assert next(x for x in _bang(may)['dong'] if x['_id'] == 'HS1#1')['C'] == 'AB 1'
    d = _bang(may, bang=ten_b)
    assert d['bang'] == ten_b and next(x for x in d['dong'] if x['_id'] == 'HS1#1')['C'] == 'ZZ 000 000'
    r = may.post(f'{RS}/luu', json=_form(d, 'HS1#1', trang_thai='Đã kiểm'))
    assert r.status_code == 200, r.json()
    rb = {x['_id']: x for x in review.read_review(bp)}['HS1#1']
    assert rb['C'] == 'ZZ 000 000' and rb['_trang_thai'] == review.STATUS_DA
    ra = _doc(phien)['HS1#1']
    assert ra['C'] == 'AB 1' and ra['_trang_thai'] == review.STATUS_CHUA


def test_luu_loai_dat_chu_thuong_va_dien_tich_dau_cham(phien, may):
    """Bổ sung tùy chọn cho TestC4aRaSoatSo::test_o_loai_dat_chon_hoac_go_va_chip_van_de_mot_hang và
    TestC4aRaSoatSo::test_o_dien_tich_bat_buoc_dau_cham (tests/test_rs_ra_soat_ocr.py): loại đất gõ thường 'odt' lưu thành 'ODT';
    diện tích '12.5' (dấu chấm) lưu thành số 12.5."""
    d = _bang(may)
    r = may.post(f'{RS}/luu', json=_form(d, 'HS1#1', Z='odt', AA='12.5'))
    assert r.status_code == 200, r.json()
    x = _doc(phien)['HS1#1']
    assert x['Z'] == 'ODT' and x['AA'] == 12.5


# ================================================================================================ Sổ theo dõi
def test_loc_ho_so_gcn_gt_va_don_dkdd_theo_o_da_thu_va_ma_don(dia_ban_tam, may):
    """Thay TestC1aSoTheoDoi::test_loc_ho_so_gcn_gt_va_don_dkdd_da_nop (tests/test_rs_so_theo_doi.py): "Đã nộp" GCN/GT = có mã hồ sơ
    hoặc chỉ đánh ô Đã thu GCN; "Đã nộp" đơn = có mã Đơn ĐKĐĐ (ô Đã thu CCCD không tính cho GCN/GT)."""
    _so(dia_ban_tam, '1_1', '1_2', '1_3', '1_4',
        sua={'1_1': {T.HO_SO_GCN: 'AA 000123', T.PHIEN_GCN: 'ocr_a', T.DA_THU: 'Đã thu GCN'},
             '1_2': {T.DON_DKDD: 'CHUACOGIAY_07519_1_2', T.DA_THU_CCCD: 'Đã thu CCCD'},
             '1_3': {T.DA_THU: 'Đã thu GCN'}})

    def ma(**tham):
        r = may.get('/api/so-theo-doi/dong', params=tham)
        assert r.status_code == 200, r.json()
        return sorted(x['Mã tờ-thửa'] for x in r.json()['dong'])
    assert ma() == ['1_1', '1_2', '1_3', '1_4']
    assert ma(gcn='Đã nộp') == ['1_1', '1_3'] and ma(gcn='Chưa nộp') == ['1_2', '1_4']
    assert ma(gcn='Chưa nộp', don='Chưa nộp') == ['1_4'] and ma(don='Đã nộp') == ['1_2']


# ================================================================================================ Danh sách thôn
@pytest.mark.ngoai_goi                               # tuyến của trang Quản trị địa bàn — bản đóng gói không có
def test_thon_bang_to_chon_gom_moi_bo_ban_do_va_to_da_khai(dia_ban_tam, may):
    """Thay test_hop_sua_thon_co_cot_to_ban_do (tests/test_thon.py): lựa chọn cột Tờ bản đồ = tờ đã đọc của MỌI bộ bản đồ ∪ tờ đã khai,
    xếp theo số; dãy "14-15" lưu thành từng tờ."""
    cfg = dia_ban_tam
    cfg.luu_thon(['An Đức', 'Chợ Sa'], to_ban_do={'An Đức': ['232', '234', '235']})
    for bo, cac_to in (('truoc', ('1', '240', '12')), ('sau', ('240', '241'))):
        d = cfg.thu_muc_bo_ban_do(bo)['JSON']
        d.mkdir(parents=True)
        for t in cac_to:
            (d / f'{t}.json').write_text('{}', encoding='utf-8')
    assert paths.list_to_dia_ban() == ['1', '12', '240', '241']
    d = may.get('/api/quan-tri-dia-ban/thon').json()
    assert d['to_chon'] == ['1', '12', '232', '234', '235', '240', '241']
    assert [(x['ten'], x['to_ban_do']) for x in d['dong']] == [('An Đức', ['232', '234', '235']), ('Chợ Sa', [])]
    r = may.put('/api/quan-tri-dia-ban/thon', json={'dong': [{'ten': 'An Đức', 'to_ban_do': ['232', '234', '235']},
                                                 {'ten': 'Chợ Sa', 'to_ban_do': ['12', '14-15']}]})
    assert r.status_code == 200, r.json()
    assert cfg.doc_to_thon() == {'An Đức': ['232', '234', '235'], 'Chợ Sa': ['12', '14', '15']}


@pytest.mark.ngoai_goi                               # bỏ thôn qua tuyến của trang Quản trị địa bàn — bản đóng gói không có
def test_thon_dang_chon_bi_bo_khoi_danh_sach_van_noi_cuoi(dia_ban_tam, may):
    """Thay test_thanh_ben_ba_cap_va_hop_sua_thon (tests/test_thon.py), phần còn thiếu ở API: thôn đang chọn bị bỏ khỏi thon.json vẫn
    nằm cuối danh sách chọn (không âm thầm đổi thôn đang làm)."""
    dia_ban_tam.luu_thon(['An Đức', 'Chợ Sa'])
    assert may.put('/api/thon/dang-chon', json={'tdp': 'Chợ Sa'}).status_code == 200
    r = may.put('/api/quan-tri-dia-ban/thon', json={'dong': [{'ten': 'An Đức'}, {'ten': 'Tứ Sơn'}]})
    assert r.status_code == 200, r.json()
    d = may.get('/api/thon/danh-sach').json()
    assert d['lua_chon'] == ['An Đức', 'Tứ Sơn', 'Chợ Sa'] and d['dang_chon'] == 'Chợ Sa'


# ================================================================================================ Tiếp nhận
@pytest.fixture
def m_dt(dia_ban_tam, tmp_path, monkeypatch):
    """Như fixture m của tests/api/test_api_doi_ten_gcn.py: thư mục 5 PDF giả, doc_ma_pdf giả (không RapidOCR), không gọi được model,
    gợi ý 1 luồng, không mở hộp thoại thật."""
    import doi_ten_gcn as DT
    from conftest import pdf_gia
    from core import commands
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


def test_doi_ten_noi_gcn_va_an_cot_ban_dong_goi(m_dt, may, dv, monkeypatch):
    """Thay test_cong_tac_noi_gcn_tat_san_va_ban_dong_goi_an_cot (tests/test_doi_ten_gcn_ui.py): tên mới mặc định <Mã>.pdf; gcn=True →
    <Mã>-GCN.pdf; Đổi tên với gcn=True ghi đúng tên đó; tắt lại thì ba file vừa đổi được đề xuất về <Mã>.pdf; an_cot theo
    config.BAN_PHAT_HANH (nhật ký vẫn đủ cột Nguồn mã / Máy đọc)."""
    monkeypatch.setattr(m_dt.DT.config, 'BAN_PHAT_HANH', False)
    _doc_xong(may, dv, m_dt.tm)
    url = '/api/doi-ten/ke-hoach'
    d = may.post(url, json={'thu_muc': str(m_dt.tm)}).json()
    assert [x['ten_moi'] for x in d['xem_truoc']] == ['CI540230.pdf', 'CI540229.pdf', 'CI540228.pdf'] and d['an_cot'] is False
    d = may.post(url, json={'thu_muc': str(m_dt.tm), 'gcn': True}).json()
    assert [x['ten_moi'] for x in d['xem_truoc']] == ['CI540230-GCN.pdf', 'CI540229-GCN.pdf', 'CI540228-GCN.pdf'] and d['se_doi'] == 3
    r = may.post('/api/doi-ten/doi', json={'thu_muc': str(m_dt.tm), 'gcn': True})
    assert r.status_code == 200, r.json()
    assert [p.name for p in m_dt.DT.ds_pdf(m_dt.tm)] == ['4.pdf', '5.pdf', 'CI540228-GCN.pdf', 'CI540229-GCN.pdf', 'CI540230-GCN.pdf']
    d = may.post(url, json={'thu_muc': str(m_dt.tm), 'gcn': True}).json()
    assert {x['ten']: x['khoa_tt'] for x in d['bang']}['CI540230-GCN.pdf'] == 'da_dung'
    d = may.post(url, json={'thu_muc': str(m_dt.tm)}).json()                                   # tắt lại: đề xuất về <Mã>.pdf
    assert d['se_doi'] == 3 and sorted(x['ten_moi'] for x in d['xem_truoc']) == ['CI540228.pdf', 'CI540229.pdf', 'CI540230.pdf']
    monkeypatch.setattr(m_dt.DT.config, 'BAN_PHAT_HANH', True)
    assert may.post(url, json={'thu_muc': str(m_dt.tm)}).json()['an_cot'] is True
    assert set(m_dt.DT.doc_nhat_ky(m_dt.tm)[0]) >= {'Nguồn mã', 'Máy đọc'}


def test_doi_ten_cau_may_toc_do_va_so_luong_song_song(m_dt, may, dv, monkeypatch):
    """Thay test_cau_hinh_may_goi_y_va_so_luong_doc_song_song (tests/test_doi_ten_gcn_ui.py): dòng cấu hình máy + gợi ý / tối đa số
    luồng; số đo tốc độ đã ghi của máy; số luồng chọn chuyển xuống doc_thu_muc và bị kẹp ≤ tối đa; máy không chạy được song song →
    cảnh báo; Đọc lại từ đầu rồi đọc lại cả thư mục."""
    DT = m_dt.DT
    monkeypatch.setattr(DT, 'cau_hinh_may', lambda: {'cpu': 'CPU thử', 'nhan': 8, 'luong': 16, 'ram_gb': 32.0, 'ram_trong_gb': 20.5})
    monkeypatch.setattr(DT, 'goi_y_song_song', lambda may, so_file=None, toc_do=None: (4, 5))
    goi = []
    that = DT.doc_thu_muc

    def doc(tm, **kw):
        goi.append(kw['song_song'])
        kq = that(tm, **{**kw, 'song_song': 1})                              # test không mở tiến trình con
        kw['thong_ke']['song_song_hong'] = True
        return kq
    monkeypatch.setattr(DT, 'doc_thu_muc', doc)
    url = '/api/doi-ten/ke-hoach'
    d = may.post(url, json={'thu_muc': str(m_dt.tm)}).json()
    assert d['cau_may'] == ('Máy này: CPU thử · 8 nhân / 16 luồng CPU · RAM 32 GB (đang trống 20,5 GB). Gợi ý đọc **4** luồng song song, '
                            'tối đa **5** (mỗi luồng đọc chiếm khoảng một nhân CPU và 0,6 GB RAM — máy cần làm việc khác thì giảm xuống, đọc '
                            'chậm hơn). Máy này chưa có số đo tốc độ: gợi ý tạm tính mỗi nhân CPU '
                            'một luồng đọc; đọc xong một lượt từ 10 file trở lên trang sẽ ghi tốc độ thật của máy.')
    assert (d['goi_y'], d['toi_da']) == (4, 5)
    # máy có bộ đọc GPU (gói phát hành 11/11/2026: onnxruntime-directml) → dòng cấu hình máy ghi rõ đọc bằng card màn hình
    monkeypatch.setattr(DT.toa_do, 'loai_gpu', lambda: 'DirectML')
    assert ('16 luồng CPU · RAM 32 GB (đang trống 20,5 GB) · đọc mã bằng **card màn hình (GPU, DirectML)**, CPU nhẹ. Gợi ý'
            in may.post(url, json={'thu_muc': str(m_dt.tm)}).json()['cau_may'])
    monkeypatch.setattr(DT.toa_do, 'loai_gpu', lambda: '')
    DT.ghi_toc_do(1, 62, 303.8)
    DT.ghi_toc_do(8, 62, 267.8)
    cau = may.post(url, json={'thu_muc': str(m_dt.tm)}).json()['cau_may']
    assert cau.endswith('Đã đo trên máy này: 1 luồng 4,9 giây/file (62 file) · 8 luồng 4,3 giây/file (62 file). Gợi ý lấy mức nhanh nhất '
                        'đã đo.')
    # lượt đọc biết số trang (13/11/2026): số đo theo TRANG — file 12 trang với file 346 trang không so được theo file
    DT._tep_toc_do().unlink()
    DT.ghi_toc_do(1, 37, 1644, 1078)
    DT.ghi_toc_do(2, 37, 1020, 1078)
    cau = may.post(url, json={'thu_muc': str(m_dt.tm)}).json()['cau_may']
    assert cau.endswith('Đã đo trên máy này: 1 luồng 1,5 giây/trang (1.078 trang) · 2 luồng 0,9 giây/trang (1.078 trang). Gợi ý lấy mức '
                        'nhanh nhất đã đo.')
    tv = _doc_xong(may, dv, m_dt.tm, song_song=3)
    assert goi == [3] and m_dt.da_doc == list(MA) and tv.du_lieu['song_song'] == 3
    assert tv.ket_qua['canh_bao'] == ['Máy không chạy được các luồng đọc song song nên phần còn lại đã đọc lần lượt từng file.']
    v = may.post('/api/doi-ten/viec', json={'thu_muc': str(m_dt.tm)}).json()['viec']
    assert v['ket_qua']['canh_bao'] == tv.ket_qua['canh_bao']
    d = may.post(url, json={'thu_muc': str(m_dt.tm)}).json()
    assert d['da_doc'] == 5 and d['cau_may'].startswith('Máy này: CPU thử') and d['toi_da'] == 5   # đọc xong vẫn còn cấu hình máy
    assert may.post('/api/doi-ten/doc-lai', json={'thu_muc': str(m_dt.tm)}).status_code == 200
    assert may.post(url, json={'thu_muc': str(m_dt.tm)}).json()['nut_doc'] == 'Đọc mã 5 file'
    _doc_xong(may, dv, m_dt.tm, song_song=99)
    assert goi == [3, 5] and m_dt.da_doc == list(MA) * 2                                      # 99 kẹp về tối đa 5
