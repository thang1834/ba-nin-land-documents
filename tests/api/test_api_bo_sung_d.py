"""API test thay các test AppTest (Streamlit) nhóm D còn thiếu ở tầng API (CAN_TEST_API_MOI): Rà soát OCR (kho: không đè ô người khác,
cảnh báo ghi nhầm khi dòng bị dời, lỗi mạng khi đọc bảng; máy: ghi đúng bảng được chọn), Sổ theo dõi (lọc Đã nộp theo ô Đã thu / mã
Đơn ĐKĐĐ, cột Mở hồ sơ trên kho), danh sách thôn (cột Tờ bản đồ, thôn đang chọn bị bỏ), Tiếp nhận (đóng nhận / thu hồi khi máy chủ
tiếp nhận chạy, chuyển khi máy chủ bận), Đổi tên theo mã GCN (Nối -GCN, ẩn cột bản đóng gói, cấu hình máy + số luồng), Quản trị kho
(lịch đã cài, tóm tắt file chờ về kho / dung lượng / khóa). Mỗi test ghi trong docstring test cũ nó thay. Chỉ dữ liệu giả."""

import os
import time

import pytest

from api import cau_tiep_nhan as CTN
from core import kho_ui, paths, tracker_io
try:
    from core import quan_tri_kho as QT     # phần quản trị không có trong gói phát hành: test dùng QT gắn ngoai_goi
except ImportError:
    QT = None
from kho import khoa
from ocr import review
from test_api_doi_ten_gcn import MA, _doc_xong
from test_api_ra_soat_ocr import _bang, _doc, _dong, _form, _p, bang_kho, phien  # noqa: F401 — fixture bang_kho, phien
from test_api_so_theo_doi import _ghi_ngoai, _so
from test_api_tiep_nhan import _MayChuGia, _cong_trong, _ho_so
from test_giao_dien_kho import AN, BINH, DB, KHO, kg  # noqa: F401 — fixture kg (Drive + Sheets giả)
from test_so_theo_doi_kho import SO, nguon

RS = '/api/ra-soat'
T = tracker_io.T
DOC_LICH = QT.doc_lich if QT else None    # bản thật (fixture qt thay QT.doc_lich bằng hàm giả)
DONG_CSV = (r'"MAYTHU","\GTDD kho nhan so huu","10/28/2026 8:30:00 AM","Ready","Interactive only","10/28/2026 8:23:03 AM","0","MAYTHU\nguoi",'
            r'""C:\Py\pythonw.exe" -X utf8 "C:\GTDD\scripts\kho_nhan_so_huu.py" --lich","N/A","N/A","Enabled","Disabled",'
            r'"Stop On Battery Mode, No Start On Batteries","nguoi","Disabled","72:00:00","Scheduling data is not available in this format.",'
            r'"One Time Only, Minute ","4:40:00 PM","10/26/2026","N/A","N/A","N/A","0 Hour(s), 10 Minute(s)","None","Disabled","Disabled"')


class _KetQua:
    def __init__(self, returncode=0, stdout='', stderr=''):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


# ================================================================================================ Rà soát OCR
def _o_sheet(kg, ref, cot, dong):
    """A1 của ô (tiêu đề cột, số dòng trên Sheet) trong tab Rà soát."""
    from kho import kieu
    hm = {h: i for i, h in enumerate(kg.ms.gia_tri(ref.file_id, review.SHEET)[0])}
    return f"'{review.SHEET}'!{kieu.chu_cot(hm[cot])}{dong}"


def test_kho_luu_khong_de_o_nguoi_khac_vua_sua_cung_dong(bang_kho, may):
    """Thay TestC1aRaSoatOcr::test_t1_201_luu_khong_dao_o_nguoi_khac_vua_sua_cung_dong (tests/test_rs_ra_soat_ocr.py): Bình sửa ô I của
    CHÍNH dòng đang mở sau khi An nạp bảng; An chỉ sửa ô H rồi Lưu (form gửi cả ô I như lúc nạp) → chỉ H được ghi, ô I của Bình còn
    nguyên, không có xung đột."""
    kg, b, ref = bang_kho
    d = _bang(may, 'p1')
    cot_i = review.data_header('I', 'Số định danh / CCCD')
    kg.ms.ket_noi(BINH).sheets_ghi_gia_tri(ref.file_id, _o_sheet(kg, ref, cot_i, 2), [['999999999999']], 'RAW')
    r = may.post(f'{RS}/luu', json=_form(d, 'HS1#1', H='SUA THEO ANH'))
    assert r.status_code == 200, r.json()
    assert r.json()['xung_dot'] == [] and r.json()['thong_bao'] == 'Đã lưu HS1#1'
    x = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref)}['HS1#1']
    assert x['H'] == 'SUA THEO ANH' and x['I'] == '999999999999'


def _doi_cho_hang(kg):
    """Móc truoc_ghi: Bình đổi chỗ dòng 2 (HS1#1) và 3 (HS1#2) trên web Sheets ngay trước lần ghi đầu."""
    def doi_cho(sid):
        kg.ms.truoc_ghi = None
        tab = next(t for t in kg.ms.bang[sid]['tabs'] if t['properties']['title'] == review.SHEET)
        for c in range(tab['properties']['gridProperties']['columnCount']):
            tab['o'][(1, c)], tab['o'][(2, c)] = tab['o'].get((2, c), {}), tab['o'].get((1, c), {})
    return doi_cho


def _chen_dong_trong(kg):
    """Móc truoc_ghi: Bình chèn một dòng trống ngay trên dòng 2 (HS1#1) trên web Sheets, trước lần ghi đầu."""
    def chen(sid):
        kg.ms.truoc_ghi = None
        tab = next(t for t in kg.ms.bang[sid]['tabs'] if t['properties']['title'] == review.SHEET)
        tab['o'] = {((r + 1) if r >= 1 else r, c): o for (r, c), o in tab['o'].items()}
        tab['properties']['gridProperties']['rowCount'] += 1
    return chen


@pytest.mark.parametrize('moc', [_doi_cho_hang, _chen_dong_trong], ids=['doi_cho', 'chen_dong_trong'])
def test_kho_luu_dong_bi_doi_cho_luc_ghi_bao_ghi_nham(bang_kho, may, moc):
    """Thay TestC5aBangRaSoat::test_t1_202_dong_bi_doi_cho_luc_ghi_tren_kho_giao_dien_khong_bao_ghi_nham và
    TestC5aBangRaSoat::test_rv2_chen_dong_trong_luc_ghi_trang_ra_soat_bao_ghi_nham (tests/test_rs_ra_soat_ocr.py): có người đổi chỗ / chèn
    dòng trên web giữa lúc đọc và ghi → H vẫn tới đúng dòng HS1#1, và phản hồi /luu mang cảnh báo "ghi nhầm" (lỗi gốc: trang bỏ qua
    kq.canh_bao nên chỉ báo Đã lưu)."""
    kg, b, ref = bang_kho
    d = _bang(may, 'p1')
    kg.ms.truoc_ghi = moc(kg)
    r = may.post(f'{RS}/luu', json=_form(d, 'HS1#1', H='SUA THEO ANH'))
    assert r.status_code == 200, r.json()
    assert kg.ms.truoc_ghi is None                                                     # móc đã chạy
    doc = {x['_id']: x for x in review.doc_ra_soat_sheets(b, ref)}
    assert doc['HS1#1']['H'] == 'SUA THEO ANH'
    assert any('ghi nhầm' in c for c in r.json()['canh_bao']), r.json()
    assert all(c.startswith('Lần lưu HS1#1 (ra_soat.xlsx, phiên p1): ') for c in r.json()['canh_bao'])


def test_kho_loi_doc_bang_502_khong_traceback(bang_kho, may, monkeypatch):
    """Thay TestC2aRaSoatOcr::test_t2_209b_ra_soat_kho_loi_doc_bang_traceback (tests/test_rs_ra_soat_ocr.py): mất mạng lúc đọc bảng rà
    soát trên kho (nhánh đọc bảng, không phải liệt kê phiên) → 502 câu 'Không đọc được kho Drive…', không traceback."""
    from kho.loi import KhoMatKetNoi

    def mat_mang(*a, **k):
        raise KhoMatKetNoi('Mất mạng khi đọc Sheet')
    monkeypatch.setattr(review, 'doc_ra_soat_sheets', mat_mang)
    r = may.get(f'{RS}/bang', params={'phien': 'p1'})
    assert r.status_code == 502 and r.json()['ma'] == 'loi_kho' and r.json()['loi'].startswith('Không đọc được kho Drive')
    assert 'Traceback' not in r.text and 'KhoMatKetNoi' not in r.text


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


def test_kho_cot_mo_ho_so_la_thu_muc_drive(kg, may):
    """Thay TestC1aSoTheoDoi::test_cot_mo_ho_so_tren_kho_la_thu_muc_drive (tests/test_rs_so_theo_doi.py): chế độ kho — ô Mở hồ sơ là
    thư mục dot/<phiên>/ho_so/<mã> trên Drive; không thấy (phiên trống / mã đơn) → trang tìm kiếm Drive theo mã; không mã → trống."""
    T.chay_tren_kho(nguon(('1_1',), ('1_2',), ('1_3',)))
    k, b = kg.mo()
    t = k.thong_tin(SO)
    tracker_io.apply_changes_kho(b, t, {'1_1': {T.HO_SO_GCN: 'AA 000123', T.PHIEN_GCN: 'ocr_a'},
                                        '1_2': {T.DON_DKDD: 'CHUACOGIAY_07519_1_2'}}, {})
    tm = k.tao_thu_muc('t/p/dot/ocr_a/ho_so/AA 000123')
    r = may.get('/api/so-theo-doi/dong')
    assert r.status_code == 200, r.json()
    o = {x['Mã tờ-thửa']: x['_mo'] for x in r.json()['dong']}
    assert o['1_1']['url'] == f'https://drive.google.com/drive/folders/{tm.id}' and o['1_1']['ma'] == 'AA 000123'
    assert o['1_2']['url'] == 'https://drive.google.com/drive/search?q=CHUACOGIAY_07519_1_2'
    assert o['1_3'] is None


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
def m_tn(dia_ban_tam, monkeypatch):
    """Như fixture m của tests/api/test_api_tiep_nhan.py: vùng chờ của địa bàn tạm, máy chủ tiếp nhận tắt hẳn (cổng không ai nghe)."""
    from types import SimpleNamespace

    from may_chu import anh as ANH
    from may_chu import kho_tam as KT
    dia_ban_tam.luu_thon(['An Đức'])
    monkeypatch.setenv('GTDD_MAY_CHU_CONG', str(_cong_trong()))
    return SimpleNamespace(cfg=dia_ban_tam, KT=KT, ANH=ANH, kho=KT.KhoTam(dia_ban_tam.TIEP_NHAN_DIR))


@pytest.fixture
def may_chu_chay(m_tn, monkeypatch):
    """Máy chủ tiếp nhận giả (cùng gốc dữ liệu, cùng địa bàn) có thêm DELETE: ghi lời gọi, trả {'da_thu_hoi': 1}."""
    from may_chu import mang
    g = _MayChuGia(mang.dau_goc(m_tn.cfg.DATA_ROOT))

    def do_DELETE(self):
        g.goi.append(('DELETE', self.path, None))
        return self._tra({'da_thu_hoi': 1})
    g.sv.RequestHandlerClass.do_DELETE = do_DELETE
    monkeypatch.setenv('GTDD_MAY_CHU_CONG', str(g.cong))
    yield g
    g.tat()


def test_tiep_nhan_dong_nhan_thu_hoi_khi_may_chu_chay(m_tn, may, may_chu_chay):
    """Thay test_trang_trong_va_may_chu_tat (tests/test_tiep_nhan_ui.py), đường thành công: máy chủ tiếp nhận đang chạy → trạng thái
    'chay' + phiên đang mở + số điện thoại; liên kết điện thoại kèm PIN; Đóng nhận thu hồi mọi điện thoại; Thu hồi một điện thoại; id
    không có trong danh sách → 422, không gọi DELETE."""
    g = may_chu_chay
    d = may.get('/api/tiep-nhan/trang-thai').json()
    assert d['may_chu']['trang'] == 'chay' and d['phien']['mo'] is True and d['phien']['so_thiet_bi'] == 1
    assert d['phien']['mo_luc'] == '08:00'
    kn = may.get('/api/tiep-nhan/ket-noi').json()
    assert kn['url'].endswith('?pin=123456') and kn['pin'] == '123456'
    r = may.post('/api/tiep-nhan/dong-nhan')
    assert r.status_code == 200 and r.json() == {'da_thu_hoi': 1} and ('DELETE', '/quan-tri/phien', None) in g.goi
    r = may.post('/api/tiep-nhan/thu-hoi', json={'id': 'khong_co'})
    assert r.status_code == 422 and r.json()['truong'] == 'id'
    assert not [x for x in g.goi if x[:2] == ('DELETE', '/quan-tri/thiet-bi/khong_co')]
    r = may.post('/api/tiep-nhan/thu-hoi', json={'id': 'tb1'})
    assert r.status_code == 200 and r.json() == {'ok': True} and g.goi[-1] == ('DELETE', '/quan-tri/thiet-bi/tb1', None)


def test_tiep_nhan_chuyen_khi_may_chu_ban_khong_chuyen_khong_ghi(m_tn, may, monkeypatch):
    """Thay test_het_gio_ma_may_chu_van_chay_thi_khong_ghi_thang (tests/test_tiep_nhan_ui.py), phần Chuyển: cổng tiếp nhận nhận kết nối
    nhưng không trả lời (máy chủ bận) → không chuyển thẳng, không ghi ho_so.json, không tạo thư mục quét; câu 'đang bận' theo từng hồ
    sơ. Cổng từ chối lại (tắt hẳn) → ghi thẳng được như trước."""
    import socket
    hs = _ho_so(m_tn, 'AA 00305474', False)
    truoc = m_tn.kho.doc(hs['id'])
    nghe = socket.socket()
    nghe.bind(('127.0.0.1', 0))
    nghe.listen(16)
    try:
        monkeypatch.setenv('GTDD_MAY_CHU_CONG', str(nghe.getsockname()[1]))
        r = may.post('/api/tiep-nhan/chuyen', json={})
        assert r.status_code == 200, r.json()
        j = r.json()
        assert j['so_da_chuyen'] == 0 and j['ket_qua'][0]['ket_qua'] == CTN.CAU_BAN and j['hang_doi'] is None
        assert m_tn.kho.doc(hs['id']) == truoc
        assert not (m_tn.cfg.thu_muc_nguon_ocr('An Đức') / 'AA 00305474').exists()
    finally:
        nghe.close()
    monkeypatch.setenv('GTDD_MAY_CHU_CONG', str(_cong_trong()))
    r = may.put('/api/tiep-nhan/ma', json={'id': hs['id'], 'ma': 'AB 123456'})
    assert r.status_code == 200 and m_tn.kho.doc(hs['id'])['ma'] == 'AB 123456'


# ================================================================================================ Đổi tên theo mã GCN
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


# ================================================================================================ Quản trị kho
@pytest.fixture
def qt(kg, monkeypatch):
    """Như fixture qt của tests/api/test_api_quan_tri_kho.py: máy An là máy quản trị (token kho giả); có templates / chuan; schtasks
    giả (chưa cài lịch)."""
    import kho
    monkeypatch.setattr(kho, 'mo_kho', lambda vai='nguoi', viec=None: kg.kk if vai == 'kho' else kg.k)
    for p in ('templates', 'chuan'):
        kg.kk.dam_bao_diem_vao(p)
    monkeypatch.setattr(QT, 'doc_lich', lambda ten, chay=None: None)
    kho_ui.lam_moi()
    return kg


@pytest.mark.ngoai_goi
def test_quan_tri_lich_da_cai_va_tom_tat_cho_chuyen_dung_luong_khoa(qt, may, monkeypatch):
    """Thay test_trang_quan_tri_viec_nen_khoa_lich_che_do (tests/test_quan_tri_kho.py), phần còn thiếu ở API: lịch ĐÃ cài (mô tả từ CSV
    schtasks); tóm tắt có file app tạo chưa thuộc kho theo người (An chưa đề nghị 2, Bình đã đề nghị 1), dung lượng kho đã ghi, bảng
    khóa có máy và trạng thái còn / hết hạn."""
    from kho import dung_luong, so_huu
    kg = qt
    lich = DOC_LICH('GTDD kho nhan so huu', chay=lambda lenh, **kw: _KetQua(0, DONG_CSV))
    monkeypatch.setattr(QT, 'doc_lich', lambda ten, chay=None: lich if ten == 'GTDD kho nhan so huu' else None)
    d = may.get('/api/quan-tri-kho/viec-nen').json()
    assert d['da_cai'] is True and d['mo_ta'].startswith('● **Đã cài lịch** "GTDD kho nhan so huu"')
    assert 'chạy tiếp 10/28/2026 8:30:00 AM' in d['mo_ta']

    kg.k.ghi_bytes(f'{DB}/x.json', b'{}')                                                            # file của An chưa đề nghị
    kg.k.ghi_bytes(f'{DB}/y.json', b'{}')
    kb = kg.mo('MAY_B', BINH)[0]
    t = kb.ghi_bytes(f'{DB}/z.json', b'{}')
    so_huu.de_nghi_chuyen(kb.dr, [t.id], KHO)                                                        # Bình đã đề nghị
    khoa.gianh_khoa(kg.kk, f'{DB}:cua_kho', cho=0)
    kg.mc.tien_gio(khoa.TTL + 1)
    khoa.gianh_khoa(kb, f'{DB}:theo_doi', cho=0)
    dung_luong.ghi_ban_ghi_kho(kg.kk, dung_luong.DungLuong(email=KHO, gioi_han=100, da_dung=50, trong_drive=40, thung_rac=0))
    kho_ui.lam_moi()
    t = may.get('/api/quan-tri-kho/tom-tat').json()
    assert t['cho_chuyen']['so'] == 3
    assert {x['chu']: (x['so'], x['da_de_nghi']) for x in t['cho_chuyen']['theo_nguoi']} == {AN: (2, 0), BINH: (1, 1)}
    assert t['ghi_lan_cuoi'].startswith('Dung lượng kho ghi lần cuối') and t['dung_luong']['chu'].startswith('Kho: ')
    kh = {x['khoa']: x for x in t['khoa']}
    assert kh[f'{DB}:theo_doi']['may'] == 'MAY_B' and kh[f'{DB}:theo_doi']['trang_thai'] == 'còn hạn'
    assert kh[f'{DB}:cua_kho']['trang_thai'] == 'hết hạn' and (t['so_khoa_con'], t['so_khoa_het']) == (1, 1)
