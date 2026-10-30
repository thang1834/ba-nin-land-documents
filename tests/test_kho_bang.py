"""Lớp Google Sheets (scripts/kho/): kiểu ô (kieu.py), lớp bảng (bang.py) trên Sheets giả (bang_gia.py), chuẩn hóa bảng loại B
(chuyen_doi.py) — không mạng. Sheets giả mô phỏng điều kiểm thử độ trung thực 26/10/2026 thấy trên Sheets thật."""

from datetime import date, datetime

import openpyxl
import pytest
from openpyxl.worksheet.datavalidation import DataValidation

from kho import bang as B, chuyen_doi, dinh_danh as dd, kieu
from kho.bang_gia import MayChuSheets, tach_a1
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.kieu import CONG_THUC, NGAY, NGUOI, SO, Cot
from kho.loi import KhoLoi, KhoLoiHttp

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
COT = [
    Cot('Mã'), Cot('Số CCCD'), Cot('Ngày cấp', NGAY), Cot('Diện tích', SO, mau_so='0.0'),
    Cot('Xác minh', chu=NGUOI, ds=('Chưa', 'Đã xác minh')), Cot('Ghi chú', chu=NGUOI),
    Cot('Kiểm tra', CONG_THUC, cong_thuc='=IF(AND({Xác minh}="Đã xác minh",{Ghi chú}=""),"Thiếu ghi chú","")'),
    Cot('Máy đọc', an=True),
]
REF = B.BangRef('S1', 'THEO DÕI')


# ---------- kiểu ô ----------

def test_kieu_ghi_doc_giu_so_0_dau_ngay_serial_so_thap_phan_phay():
    cccd, ngay, so = Cot('CCCD'), Cot('Ngày', NGAY), Cot('DT', SO)
    assert kieu.gia_tri_ghi(' 012345678901 ', cccd) == '012345678901' and kieu.gia_tri_ghi(12.0, cccd) == '12'
    assert kieu.gia_tri_ghi('06/10/2003', ngay) == 37900 == kieu.gia_tri_ghi(date(2003, 10, 6), ngay)
    assert kieu.gia_tri_ghi(datetime(2003, 10, 6), ngay) == 37900 and kieu.gia_tri_ghi('2003-10-06 00:00:00', ngay) == 37900
    assert kieu.gia_tri_ghi('chỉ có năm 2003', ngay) == 'chỉ có năm 2003'           # không đọc được ngày: giữ chữ, không mất
    assert kieu.gia_tri_ghi('86,3', so) == 86.3 and kieu.gia_tri_ghi('120', so) == 120 and kieu.gia_tri_ghi('khoảng 80', so) == 'khoảng 80'
    assert kieu.gia_tri_ghi('', cccd) is None and kieu.gia_tri_ghi(float('nan'), so) is None
    assert kieu.gia_tri_doc(37900, ngay) == date(2003, 10, 6) and kieu.gia_tri_doc(37900, ngay, 'chuoi') == '06/10/2003'
    assert kieu.gia_tri_doc(12345678901, cccd) == '12345678901' and kieu.gia_tri_doc('', so) is None
    assert kieu.bang_nhau('86,3', 86.3, so) and not kieu.bang_nhau('012', 12, cccd)
    assert kieu.o_ghi('012', cccd) == {'stringValue': '012'} and kieu.o_ghi('', cccd) is None
    assert kieu.dinh_dang(cccd) == {'type': 'TEXT'} and kieu.dinh_dang(ngay)['pattern'] == 'dd/mm/yyyy' and kieu.dinh_dang(so) is None
    with pytest.raises(ValueError):
        Cot('X', CONG_THUC)


def test_cong_thuc_doi_dau_theo_locale():
    f = '=IF(AND(A2="a,b",\'Tab, 1\'!B2>1.5),ROUND(C2*0.5,1),"x.y")'
    assert kieu.cong_thuc(f, 'vi_VN') == '=IF(AND(A2="a,b";\'Tab, 1\'!B2>1,5);ROUND(C2*0,5;1);"x.y")'
    assert kieu.cong_thuc(f, 'en_US') == f
    assert kieu.cong_thuc_dong('=IF({Xác minh}="",{r},0)', 7, {'Xác minh': 'E'}) == '=IF(E7="";7;0)'
    with pytest.raises(KeyError):
        kieu.cong_thuc_dong('={Không có}', 2, {})
    assert [kieu.chu_cot(i) for i in (0, 25, 26, 35)] == ['A', 'Z', 'AA', 'AJ'] and kieu.so_cot('AJ') == 35


def test_tach_a1():
    assert tach_a1("'THEO DÕI'!A2:D") == ('THEO DÕI', (1, None, 0, 4))
    assert tach_a1("'It''s'!C:C") == ("It's", (0, None, 2, 3))
    assert tach_a1('A1:D1') == (None, (0, 1, 0, 4)) and tach_a1("'Tab'!3:3") == ('Tab', (2, 3, 0, None))
    assert tach_a1("'Tab'") == ('Tab', (0, None, 0, None)) and tach_a1("'Tab'!B5") == ('Tab', (4, 5, 1, 2))


# ---------- lớp bảng trên Sheets giả ----------

@pytest.fixture
def ms():
    m = MayChuSheets(KHO)
    m.tao('S1')
    return m


def bang_cua(ms, email):
    return B.Bang(ms.ket_noi(email), NguoiLam(may='MAY01', email=email, viec='job1'), KHO)


@pytest.fixture
def bk(ms):
    b = bang_cua(ms, KHO)
    assert b.dam_bao_cau_truc(REF, COT, 1)
    return b


def _them_3(b):
    return b.them_dong(REF, COT, [
        {'Mã': '1_1', 'Số CCCD': '012345678901', 'Ngày cấp': '06/10/2003', 'Diện tích': '86,3', 'Xác minh': 'Chưa'},
        {'Mã': '1_2', 'Số CCCD': '001234567890', 'Ngày cấp': date(2003, 10, 7), 'Diện tích': 120, 'Xác minh': 'Đã xác minh'},
        {'Mã': '2_5', 'Diện tích': 5.5, 'Máy đọc': 'x'}], khoa='Mã')


def test_dam_bao_cau_truc_dung_tab_mot_lan(ms, bk):
    bang = ms.lay('S1')
    tab = next(t for t in bang['tabs'] if t['properties']['title'] == 'THEO DÕI')
    assert tab['properties']['sheetId'] == 0 and tab['properties']['gridProperties']['frozenRowCount'] == 1   # đổi tên tab mặc định
    assert ms.gia_tri('S1', 'THEO DÕI') == [[c.ten for c in COT]]
    assert ms.o('S1', "'THEO DÕI'!B2")['nf'] == {'type': 'TEXT'} and ms.o('S1', "'THEO DÕI'!C900")['nf']['pattern'] == 'dd/mm/yyyy'
    assert ms.o('S1', "'THEO DÕI'!E2")['dv']['condition']['type'] == 'ONE_OF_LIST' and tab['an_cot'] == {7: True}
    khoa = {k['description']: k for k in tab['khoa']}
    assert khoa['gtdd:tieu_de']['editors']['users'] == [KHO] and not khoa['gtdd:tieu_de']['warningOnly']
    assert khoa['gtdd:cot_may:Số CCCD']['warningOnly'] and 'gtdd:cot_may:Ghi chú' not in khoa      # cột người nhập không khóa
    nk = next(t for t in bang['tabs'] if t['properties']['title'] == B.TAB_NHAT_KY)
    assert nk['properties']['hidden'] and bang['properties']['locale'] == 'vi_VN' and bang['properties']['timeZone'] == 'Asia/Saigon'
    truoc = dict(ms.dem)
    assert not bk.dam_bao_cau_truc(REF, COT, 1)                                    # cùng phiên bản: chỉ một lượt đọc
    assert ms.dem == {'doc': truoc['doc'] + 1, 'ghi': truoc['ghi']}


def test_doi_phien_ban_them_cot_cuoi_giu_thu_tu(ms, bk):
    _them_3(bk)
    assert bk.dam_bao_cau_truc(REF, [Cot('Mới'), *COT], 2)
    assert ms.gia_tri('S1', 'THEO DÕI')[0] == [c.ten for c in COT] + ['Mới']
    tab = next(t for t in ms.lay('S1')['tabs'] if t['properties']['title'] == 'THEO DÕI')
    assert [m['metadataValue'] for m in tab['meta']] == ['2'] and sum(k['description'] == 'gtdd:tieu_de' for k in tab['khoa']) == 1


def test_them_dong_co_kieu_dinh_dang_cong_thuc_va_khong_nhan_dong(ms, bk):
    kq = _them_3(bk)
    assert kq.them == ['1_1', '1_2', '2_5'] and kq.dong_them == (2, 4)
    assert ms.gia_tri('S1', 'THEO DÕI')[1][:4] == ['1_1', '012345678901', 37900, 86.3]
    # dòng values.append chèn vào không mang định dạng (F-05) → lớp bảng đặt lại
    assert ms.o('S1', "'THEO DÕI'!B3")['nf'] == {'type': 'TEXT'} and ms.o('S1', "'THEO DÕI'!C3")['nf']['type'] == 'DATE'
    assert ms.o('S1', "'THEO DÕI'!E4")['dv']['condition']['values'][1]['userEnteredValue'] == 'Đã xác minh'
    assert ms.o('S1', "'THEO DÕI'!G3")['f'] == '=IF(AND(E3="Đã xác minh";F3="");"Thiếu ghi chú";"")'     # dấu ; của vi_VN
    assert all(r[6] != '#ERROR!' for r in ms.gia_tri('S1', 'THEO DÕI')[1:] if len(r) > 6)
    kq2 = bk.them_dong(REF, COT, [{'Mã': '1_1'}, {'Mã': '3_1'}, {'Mã': '3_1'}], khoa='Mã')
    assert kq2.khong_doi == ['1_1', '3_1'] and kq2.them == ['3_1'] and len(ms.gia_tri('S1', 'THEO DÕI')) == 5
    with pytest.raises(KhoLoi, match='thiếu cột'):
        bk.them_dong(REF, COT, [{'Mã': '9', 'Cột lạ': 1}])


def test_doc_va_doc_df(bk):
    _them_3(bk)
    d = bk.doc(REF, COT)
    assert d[0] == {'Mã': '1_1', 'Số CCCD': '012345678901', 'Ngày cấp': date(2003, 10, 6), 'Diện tích': 86.3, 'Xác minh': 'Chưa',
                    'Ghi chú': '', 'Kiểm tra': '', 'Máy đọc': '', '_dong': 2}
    df = bk.doc_df(REF, COT)
    assert list(df.columns) == [c.ten for c in COT] and df.loc[1, 'Ngày cấp'] == '07/10/2003' and df.loc[1, 'Diện tích'] == '120'
    assert df.isna().loc[2, 'Số CCCD'] and df.loc[2, 'Diện tích'] == '5.5'                       # ô trống NaN như read_excel


def test_upsert_cot_may_cot_nguoi_ky_vong_va_nhat_ky(ms, bk):
    _them_3(bk)
    kq = bk.upsert_theo_khoa(REF, COT, 'Mã', [{'Mã': '1_1', 'Diện tích': '86,3'}, {'Mã': '1_2', 'Diện tích': 121.5},
                                            {'Mã': '9_9', 'Diện tích': 1}])
    assert kq.ghi == [('1_2', 'Diện tích')] and kq.khong_doi == ['1_1'] and kq.khong_co == ['9_9']
    with pytest.raises(ValueError, match='ky_vong'):
        bk.upsert_theo_khoa(REF, COT, 'Mã', [{'Mã': '1_1', 'Ghi chú': 'x'}], cot_ghi=['Ghi chú'])
    # người khác sửa ô trên web (USER_ENTERED) sau khi giao diện đã đọc → xung đột, không đè
    ms.ket_noi(BINH).sheets_ghi_gia_tri('S1', "'THEO DÕI'!F2", [['Bình ghi']], 'USER_ENTERED')
    kq = bang_cua(ms, AN).upsert_theo_khoa(REF, COT, 'Mã', [{'Mã': '1_1', 'Ghi chú': 'An ghi'}, {'Mã': '1_2', 'Ghi chú': 'An ghi'}],
                                          cot_ghi=['Ghi chú'], ky_vong={'1_1': {'Ghi chú': ''}, '1_2': {'Ghi chú': ''}})
    assert kq.ghi == [('1_2', 'Ghi chú')] and kq.xung_dot[0]['khoa'] == '1_1' and kq.xung_dot[0]['hien_tai'] == 'Bình ghi'
    g = ms.gia_tri('S1', 'THEO DÕI')
    assert g[1][5] == 'Bình ghi' and g[2][5] == 'An ghi'
    nk = ms.gia_tri('S1', B.TAB_NHAT_KY)
    assert nk[0] == B.COT_NHAT_KY and [r[1:] for r in nk[1:]] == [
        [KHO, 'MAY01', 'job1', 'THEO DÕI', '1_2', 'Diện tích', '120', '121.5'], [AN, 'MAY01', 'job1', 'THEO DÕI', '1_2', 'Ghi chú', '', 'An ghi']]


def test_upsert_khoa_trung_them_moi_va_so_loi_goi(ms, bk):
    _them_3(bk)
    ms.ket_noi(BINH).sheets_ghi_gia_tri('S1', "'THEO DÕI'!A5", [['1_1']])          # ai đó gõ trùng khóa trên web
    truoc = dict(ms.dem)
    kq = bk.upsert_theo_khoa(REF, COT, 'Mã', [{'Mã': '1_1', 'Diện tích': 1}, {'Mã': '2_5', 'Diện tích': 6},
                                            {'Mã': '4_4', 'Diện tích': 2, 'Xác minh': 'Chưa'}], them_moi=True)
    assert kq.xung_dot[0]['ly_do'].startswith('khóa trùng') and kq.ghi == [('2_5', 'Diện tích')] and kq.them == ['4_4']
    assert ms.dem['doc'] - truoc['doc'] == 3 and ms.dem['ghi'] - truoc['ghi'] == 4     # đọc + kiểm lại + cột khóa trước khi thêm;
    #                                                                                    ghi, nhật ký, thêm + định dạng
    assert ms.gia_tri('S1', 'THEO DÕI')[-1][:5] == ['4_4', '', '', 2, 'Chưa']


def test_upsert_dong_bi_doi_cho_luc_ghi_thi_ghi_lai_dung_dong(ms, bk):
    _them_3(bk)

    def doi_cho(sid):                                       # người khác đổi chỗ dòng 2 và 3 ngay trước lần ghi đầu
        ms.truoc_ghi = None
        o = next(t for t in ms.bang[sid]['tabs'] if t['properties']['title'] == 'THEO DÕI')['o']
        for c in range(len(COT)):
            o[(1, c)], o[(2, c)] = o.get((2, c), {}), o.get((1, c), {})
    ms.truoc_ghi = doi_cho
    kq = bk.upsert_theo_khoa(REF, COT, 'Mã', [{'Mã': '1_1', 'Diện tích': 99}])
    g = ms.gia_tri('S1', 'THEO DÕI')
    assert g[2][0] == '1_1' and g[2][3] == 99                    # khóa 1_1 giờ ở dòng 3: đã ghi lại đúng
    assert g[1][0] == '1_2' and g[1][3] == 120 and 'Dòng 2' in kq.canh_bao[0]  # dòng 2 bị ghi nhầm: trả lại giá trị cũ của 1_2, vẫn báo
    assert 'đã trả lại giá trị cũ' in kq.canh_bao[0] and kq.xung_dot == []


def test_thanh_vien_khong_sua_duoc_tieu_de_nhung_ghi_duoc_cot_may(ms, bk):
    _them_3(bk)
    sr = ms.ket_noi(AN)
    with pytest.raises(KhoLoiHttp) as e:
        sr.sheets_ghi_gia_tri('S1', "'THEO DÕI'!A1", [['đổi tiêu đề']])
    assert (e.value.status, e.value.ly_do) == (400, 'INVALID_ARGUMENT')            # F-10: 400, không phải 403
    assert bang_cua(ms, AN).upsert_theo_khoa(REF, COT, 'Mã', [{'Mã': '1_1', 'Máy đọc': 'y'}]).ghi == [('1_1', 'Máy đọc')]
    with pytest.raises(NotImplementedError, match='F-09'):
        sr.sheets_cap_nhat('S1', [{'appendCells': {'sheetId': 0, 'rows': []}}])


def test_thay_tab_tao_roi_thay_het(ms, bk):
    ref = B.BangRef('S1', 'Xung đột nguồn')
    bk.thay_tab(ref, ['Mã', 'Cột', 'Ngày'], [['1_1', 'Diện tích', date(2026, 10, 26)], ['1_2', 'Tên chủ', None]])
    assert ms.gia_tri('S1', 'Xung đột nguồn') == [['Mã', 'Cột', 'Ngày'], ['1_1', 'Diện tích', 46321], ['1_2', 'Tên chủ']]
    bk.thay_tab(ref, ['Mã', 'Cột'], [['2_2', 'Loại đất']])
    assert ms.gia_tri('S1', 'Xung đột nguồn') == [['Mã', 'Cột'], ['2_2', 'Loại đất']]


# ---------- bảng loại B ----------

def _phan_loai_gia(f):
    """Như PHAN_LOAI_DAT của Bước 1: tab ẩn _DANH_MUC, dropdown INDIRECT ở dòng 3–5 cột M, một dropdown danh sách."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Đất ở - Có chủ'
    ws.append(['Tiêu đề'])
    ws.append(['Mã tờ-thửa'] + [None] * 11 + ['Mã loại đất'])
    for i in range(3):
        ws.append([f'1_{i}'] + [None] * 11 + ['ODT'])
    dv = DataValidation(type='list', formula1='INDIRECT("\'_DANH_MUC\'!$A$2:$A$69")', allow_blank=True, prompt='Chọn mã')
    ws.add_data_validation(dv)
    dv.add('M3:M5')
    dv2 = DataValidation(type='list', formula1='"Có,Không"')
    ws.add_data_validation(dv2)
    dv2.add('B3:B5')
    dm = wb.create_sheet('_DANH_MUC')
    dm.append(['Mã'])
    dm.append(['ODT'])
    dm.sheet_state = 'hidden'
    wb.save(f)


def test_doi_indirect():
    assert chuyen_doi.doi_indirect('=INDIRECT("\'_DANH_MUC\'!$A$2:$A$69")') == "='_DANH_MUC'!$A$2:$A$69"
    assert chuyen_doi.doi_indirect('=INDIRECT(A1)') is None and chuyen_doi.doi_indirect('=$A$2:$A$9') is None


def test_chuan_hoa_doi_dropdown_indirect_va_locale(tmp_path):
    f = tmp_path / 'PHAN_LOAI_DAT.xlsx'
    _phan_loai_gia(f)
    ms = MayChuSheets(KHO)
    ms.nap_xlsx('P1', f)
    assert ms.o('P1', "'Đất ở - Có chủ'!M3")['dv']['condition']['values'][0]['userEnteredValue'].startswith('=INDIRECT')   # như F-01
    truoc = dict(ms.dem)
    kq = chuyen_doi.chuan_hoa(ms.ket_noi(KHO), 'P1')
    assert kq == {'dropdown': 1, 'locale': True} and ms.dem['ghi'] - truoc['ghi'] == 1        # 3 ô liền nhau → một vùng
    o = ms.o('P1', "'Đất ở - Có chủ'!M5")['dv']
    assert o['condition'] == {'type': 'ONE_OF_RANGE', 'values': [{'userEnteredValue': "='_DANH_MUC'!$A$2:$A$69"}]}
    assert o['inputMessage'] == 'Chọn mã' and o['strict']
    assert ms.o('P1', "'Đất ở - Có chủ'!B3")['dv']['condition']['type'] == 'ONE_OF_LIST'
    assert ms.lay('P1')['tabs'][1]['properties']['hidden'] and ms.lay('P1')['properties']['timeZone'] == 'Asia/Saigon'
    assert chuyen_doi.chuan_hoa(ms.ket_noi(KHO), 'P1') == {'dropdown': 0, 'locale': False}


def test_day_bang_len_kho_thanh_sheet_roi_chuan_hoa(tmp_path):
    mc = MayChuGia(KHO)
    mc.goc = mc.tao_goc()
    k = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAY01', email=KHO), cho_chi_muc=0)
    k.tao_thu_muc('bac_ninh/viet_yen')
    ms = MayChuSheets(KHO, nguon=lambda fid: mc.files[fid]['noi_dung'])
    f = tmp_path / 'PHAN_LOAI_DAT.xlsx'
    _phan_loai_gia(f)
    t, kq = chuyen_doi.day_bang(k, f, 'bac_ninh/viet_yen/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx', sr=ms.ket_noi(KHO))
    assert t.kieu == dd.SHEET and t.ten_drive == 'Việt Yên phân loại đất' and kq['dropdown'] == 1     # tên theo bảng tra địa chỉ 2 cấp
    assert k.thong_tin('bac_ninh/viet_yen/dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx').id == t.id              # vẫn nhận theo tên logic
    assert ms.o(t.id, "'Đất ở - Có chủ'!M3")['dv']['condition']['values'][0]['userEnteredValue'] == "='_DANH_MUC'!$A$2:$A$69"
