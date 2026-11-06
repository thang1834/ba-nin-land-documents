"""Sổ theo dõi trên kho (Google Sheet): Bước 2 ghi theo dòng và chuyển sổ xlsx cũ, Bước 3 đọc bằng doc_df, trang Sổ theo dõi
(tracker_io) đọc / lưu kèm giá trị lúc nạp — trên Drive giả (kho_gia) + Sheets giả (bang_gia), không mạng."""

import sys
from types import SimpleNamespace

import pandas as pd
import pytest

import kho
from conftest import ROOT, load_script
from kho import bang as B, chia_se, dinh_danh as dd, kieu
from kho.bang_gia import MayChuSheets
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia

sys.path.insert(0, str(ROOT / 'ui'))
from core import tracker_io  # noqa: E402

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
T = tracker_io.T
SO = 't/p/theo_doi/THEO_DOI_GCN.xlsx'
COT = {c: i for i, c in enumerate(T.ALL_COLUMNS)}


def o(ten, dong):
    return f"'{T.TRACKER_SHEET}'!{kieu.chu_cot(COT[ten])}{dong}"


def nguon(*dong):
    """DataFrame như read_source của Bước 2: (mã, TDP, diện tích, loại đất); xã 2 / 3 cấp cố định, tờ 3 cấp = tờ + 20."""
    return pd.DataFrame([{'Mã tờ-thửa': ma, 'TDP': tdp, 'Xã 2 cấp': 'Xã X', 'Xã 3 cấp': 'Xã Y', 'Loại đất': loai,
                          'Số tờ bản đồ': int(ma.split('_')[0]), 'Số thứ tự thửa đất': int(ma.split('_')[1]),
                          'Số tờ bản đồ (3 cấp)': int(ma.split('_')[0]) + 20, 'Số thứ tự thửa đất (3 cấp)': int(ma.split('_')[1]),
                          'Mã loại đất': 'ODT' if loai == 'Đất ở' else 'LUC', 'Diện tích': dt, 'Thông tin chủ': 'Nguyễn Văn A',
                          'Địa chỉ thửa đất chi tiết': 'TDP X', 'Sheet nguồn': 'Đất ở - Có chủ'}
                         for ma, tdp, dt, loai in [d + ('', 100.0, 'Đất ở')[len(d) - 1:] for d in dong]])


@pytest.fixture
def kg(dia_ban_tam, monkeypatch):
    """Kho giả có địa bàn t/p chia cho An; Sheets giả dựng bảng từ nội dung Drive giả; kho.mo_kho_bang → An."""
    mc = MayChuGia(KHO)
    mc.goc = mc.tao_goc()
    kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    kk.tao_thu_muc('t/p')
    chia_se.cap_quyen(kk, 't/p', AN)
    ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))

    def mo(vai=None, viec=None):
        k = Kho(mc.ket_noi(AN), mc.goc, KHO, NguoiLam(may='MAY01', email=AN, viec=viec), cho_chi_muc=0)
        return k, B.Bang(ms.ket_noi(AN), k.ai, KHO)
    monkeypatch.setattr(kho, 'mo_kho_bang', mo)
    return SimpleNamespace(mc=mc, ms=ms, mo=mo)


def test_buoc2_ghi_sheet_theo_dong_giu_phan_nguoi_sua(kg):
    T.chay_tren_kho(nguon(('1_1',), ('1_2',)).assign(**{'Xã 3 cấp': ''}))      # Bước 1 cũ chưa có Xã 3 cấp
    k, _ = kg.mo()
    t = k.thong_tin(SO)
    assert t.kieu == dd.SHEET and t.ten_drive == 'THEO_DOI_GCN'
    g = kg.ms.gia_tri(t.id, T.TRACKER_SHEET)
    assert g[0] == T.ALL_COLUMNS and [r[0] for r in g[1:]] == [1, 2] and [r[1] for r in g[1:]] == ['1_1', '1_2']
    assert g[1][COT['Xác minh chủ']] == 'Chưa xác minh' and g[1][COT['Diện tích']] == 100
    f = kg.ms.o(t.id, o('Kiểm tra', 2))['f']
    assert f.startswith('=IF(AND(') and ';"Chưa cấp GCN' in f and f'{kieu.chu_cot(COT["Đã thu GCN"])}2' in f   # công thức vi_VN
    assert kg.ms.o(t.id, o('Hồ sơ GCN/GT', 3))['nf'] == {'type': 'TEXT'}
    assert kg.ms.gia_tri(t.id, T.GUIDE_SHEET)[1] == [T.GUIDE[0]] and kg.ms.gia_tri(t.id, T.CONFLICT_SHEET) == [T.CONFLICT_COLUMNS]
    # người khác sửa cột vàng trên trình duyệt; Bước 2 chạy lại với nguồn mới: có Xã 3 cấp, diện tích 1_1 đổi, thêm 1_3
    kg.ms.ket_noi(BINH).sheets_ghi_gia_tri(t.id, o('Ghi chú', 2), [['Bình ghi']], 'USER_ENTERED')
    T.chay_tren_kho(nguon(('1_1', 'Bích Động', 120.0, 'Đất ở'), ('1_2', 'Bích Động', 100.0, 'Đất ở'), ('1_3', 'Bích Động', 50.0, 'Đất ở')))
    g = kg.ms.gia_tri(t.id, T.TRACKER_SHEET)
    assert [r[1] for r in g[1:]] == ['1_1', '1_2', '1_3'] and g[3][0] == 3
    assert g[1][COT['Ghi chú']] == 'Bình ghi' and g[1][COT['Diện tích']] == 100              # không đè phần người sửa, không tự sửa nguồn
    assert [r[COT['Xã 3 cấp']] for r in g[1:]] == ['Xã Y'] * 3 and 'TDP' not in g[0]       # dòng cũ chưa có Xã 3 cấp được điền
    assert kg.ms.gia_tri(t.id, T.CONFLICT_SHEET)[1][:4] == ['1_1', 'Diện tích', '100', '120']
    assert [x.duong_dan for x in k.liet_ke('t/p/theo_doi/sao_luu')][0].startswith('t/p/theo_doi/sao_luu/THEO_DOI_GCN_')
    nk = kg.ms.gia_tri(t.id, B.TAB_NHAT_KY)
    assert [(r[1], r[5], r[6]) for r in nk[1:]] == [(AN, '1_1', 'Xã 3 cấp'), (AN, '1_2', 'Xã 3 cấp')]


def test_buoc2_chuyen_so_xlsx_cu_thanh_sheet(kg, tmp_path):
    df, cf, _, _ = T.merge(nguon(('1_1',)), None)
    df.loc[0, 'Ghi chú'] = 'giữ'
    T.write_tracker(df, cf, tmp_path / 'THEO_DOI_GCN.xlsx')
    k, _ = kg.mo()
    k.tai_len(tmp_path / 'THEO_DOI_GCN.xlsx', SO)                                      # sổ xlsx bộ chạy giai đoạn 2 đẩy lên
    T.chay_tren_kho(nguon(('1_1',), ('1_2',)))
    k, _ = kg.mo()
    t = k.thong_tin(SO)
    assert t.kieu == dd.SHEET
    sl = sorted(x.duong_dan.rsplit('/', 1)[1][:17] for x in k.liet_ke('t/p/theo_doi/sao_luu'))
    assert sl == ['THEO_DOI_GCN_2026', 'THEO_DOI_GCN_xlsx']                          # bản xlsx cũ + bản sao Sheet trước khi ghi
    g = kg.ms.gia_tri(t.id, T.TRACKER_SHEET)
    assert [(r[0], r[1], (r + [''] * len(COT))[COT['Ghi chú']]) for r in g[1:]] == [(1, '1_1', 'giữ'), (2, '1_2', '')]


def test_trang_so_doc_luu_kem_gia_tri_luc_nap_va_buoc3_doc_doc_df(kg, tmp_path, monkeypatch):
    T.chay_tren_kho(nguon(('1_1', 'X'), ('1_2', 'X')))
    k, b = kg.mo(viec='so_theo_doi')
    t = tracker_io.so_kho(k, 't/p')
    rows = tracker_io.load_kho(b, t)
    assert [r['Mã tờ-thửa'] for r in rows] == ['1_1', '1_2'] and rows[0]['Diện tích'] == '100' and rows[0]['Kiểm tra'] == ''
    goc = {r['Mã tờ-thửa']: r for r in rows}
    kg.ms.ket_noi(BINH).sheets_ghi_gia_tri(t.id, o('Ghi chú', 3), [['Bình ghi']], 'USER_ENTERED')     # sau khi trang đã nạp
    du = {'Xác minh chủ': 'Đã xác minh', 'Chủ sử dụng xác minh': 'Nguyễn Văn A', 'Tình trạng cấp GCN': 'Chưa cấp',
          'Đã thu GCN': 'Không áp dụng', 'Hồ sơ GCN/GT': '000123', 'Phiên GCN/GT': 'ocr_x'}
    kq = tracker_io.apply_changes_kho(b, t, {'1_1': du, '1_2': {'Ghi chú': 'An ghi'}, '9_9': {'Ghi chú': 'x'}}, goc)
    assert len(kq.ghi) == 6 and kq.xung_dot[0]['khoa'] == '1_2' and kq.xung_dot[0]['hien_tai'] == 'Bình ghi' and kq.khong_co == ['9_9']
    with pytest.raises(ValueError):
        tracker_io.apply_changes_kho(b, t, {'1_1': {'Tình trạng giấy': 'Có lẽ'}}, goc)
    rows = tracker_io.load_kho(b, t)
    assert rows[0]['Hồ sơ GCN/GT'] == '000123' and rows[1]['Ghi chú'] == 'Bình ghi'                # mã giữ số 0 đầu (cột TEXT)
    assert (rows[0]['Xã 3 cấp'], rows[0]['Số tờ bản đồ (3 cấp)']) == ('Xã Y', '21')
    assert kg.ms.gia_tri(t.id, B.TAB_NHAT_KY)[-1][1:4] == [AN, 'MAY01', 'so_theo_doi']
    # Bước 3 trong bộ chạy: đọc Google Sheet bằng doc_df, thửa 1_1 đủ điều kiện → một đơn đất ở
    monkeypatch.setenv(kho.VIEC_ENV, 'job1')
    monkeypatch.setattr(sys, 'argv', ['3_generate_forms.py', '--dot', 'p1', '--out-dir', str(tmp_path / 'bm'), '--dia-ban', 't/p'])
    load_script('3_generate_forms.py').main()
    assert len(list((tmp_path / 'bm' / 'dat_o').glob('*.docx'))) == 1


def test_buoc2_nang_cau_truc_sheet_cu(kg):
    """Sổ Google Sheet cấu trúc 1 (trước 06/11/2026): trang biết cột thiếu (báo "Sổ còn cấu trúc cũ"); Bước 2 nâng cấu trúc 2 — cột
    mới thêm vào cuối, cột cũ (Số CCCD…) còn nguyên trên Sheet, ô xã / tờ-thửa 3 cấp của dòng cũ điền từ nguồn, ô vàng giữ."""
    from test_tracker_io import COT_CU
    k, b = kg.mo()
    t = k.tao_sheet(SO)
    ref = B.BangRef(t.id, T.TRACKER_SHEET)
    cot_cu = [kieu.Cot(c) for c in COT_CU if c != T.CHECK_COLUMN]
    b.dam_bao_cau_truc(ref, cot_cu, 1)
    b.them_dong(ref, cot_cu, [{'STT': 1, 'Mã tờ-thửa': '1_1', 'TDP': 'X', 'Loại đất': 'Đất ở', 'Số CCCD': '012345678901', 'Ghi chú': 'giữ',
                               'Xác minh chủ': 'Chưa xác minh'}], khoa='Mã tờ-thửa')
    k2, b2 = kg.mo(viec='so_theo_doi')
    thieu = []
    tracker_io.load_kho(b2, tracker_io.so_kho(k2, 't/p'), thieu)
    assert 'Xã 2 cấp' in thieu and 'Hồ sơ GCN/GT' in thieu and 'Ghi chú' not in thieu
    T.chay_tren_kho(nguon(('1_1', 'X'), ('1_2', 'X')))
    g = kg.ms.gia_tri(t.id, T.TRACKER_SHEET)
    cu = [c for c in COT_CU if c != T.CHECK_COLUMN]
    assert g[0][:len(cu)] == cu and set(T.ALL_COLUMNS) <= set(g[0])                # cột cũ giữ chỗ, cột mới thêm vào cuối
    assert g[1][g[0].index('Số CCCD')] == '012345678901'                             # cột cũ không xóa
    thieu = []
    rows = tracker_io.load_kho(b2, tracker_io.so_kho(k2, 't/p'), thieu)
    assert thieu == [] and [r['Mã tờ-thửa'] for r in rows] == ['1_1', '1_2']
    assert (rows[0]['Ghi chú'], rows[0]['Xã 3 cấp'], rows[0]['Số tờ bản đồ (3 cấp)'], rows[1]['STT']) == ('giữ', 'Xã Y', '21', '2')


def test_buoc3_tren_kho_doi_don_cu_tren_drive(kg, monkeypatch, capsys):
    """Bước 3 trong bộ chạy: đơn trên kho mà lần này không tạo lại dời thẳng trên Drive vào bieu_mau/_cu_<giờ>/ (giữ ID — đơn cũ
    không kéo về vùng tạm); đơn được tạo lại để nguyên cho bộ chạy ghi đè; bảng lý do không phải đơn."""
    T.chay_tren_kho(nguon(('1_1', 'X'), ('1_2', 'X')))
    k, b = kg.mo(viec='so_theo_doi')
    t = tracker_io.so_kho(k, 't/p')
    goc = {r['Mã tờ-thửa']: r for r in tracker_io.load_kho(b, t)}
    du = {'Xác minh chủ': 'Đã xác minh', 'Chủ sử dụng xác minh': 'Nguyễn Văn A', 'Tình trạng cấp GCN': 'Chưa cấp',
          'Đã thu GCN': 'Không áp dụng'}
    tracker_io.apply_changes_kho(b, t, {'1_1': du}, goc)
    bm = 't/p/dot/p1/bieu_mau'
    cu = k.ghi_bytes(f'{bm}/dat_o/Don_Nguyễn_Văn_B_To1_Thua2.docx', b'don cu')       # 1_2 từng có đơn, nay chưa đủ điều kiện
    giu = k.ghi_bytes(f'{bm}/dat_o/Don_Nguyễn_Văn_A_To1_Thua1.docx', b'don truoc')   # lần này tạo lại
    k.ghi_bytes(f'{bm}/LY_DO_CHUA_TAO_p1.xlsx', b'x')
    monkeypatch.setenv(kho.VIEC_ENV, 'job1')
    monkeypatch.setattr(sys, 'argv', ['3_generate_forms.py', '--dot', 'p1', '--dia-ban', 't/p'])
    load_script('3_generate_forms.py').main()
    don_cu = [x for x in k.liet_ke(bm, de_quy=True) if '/_cu_' in x.duong_dan and x.kieu == dd.NHI_PHAN]
    assert [(x.duong_dan.split('/_cu_')[1].split('/', 1)[1], x.id) for x in don_cu] == [('dat_o/Don_Nguyễn_Văn_B_To1_Thua2.docx', cu.id)]
    assert k.thong_tin(f'{bm}/dat_o/Don_Nguyễn_Văn_A_To1_Thua1.docx').id == giu.id
    assert k.thong_tin(f'{bm}/LY_DO_CHUA_TAO_p1.xlsx') is not None
    assert f'1 đơn cũ không tạo lại lần này' in capsys.readouterr().out


def test_buoc3_tren_kho_chua_co_so(kg, monkeypatch, tmp_path):
    monkeypatch.setenv(kho.VIEC_ENV, 'job1')
    monkeypatch.setattr(sys, 'argv', ['3_generate_forms.py', '--dot', 'p1', '--out-dir', str(tmp_path / 'bm'), '--dia-ban', 't/p'])
    with pytest.raises(SystemExit, match='Chưa có sổ theo dõi trên kho'):
        load_script('3_generate_forms.py').main()


def test_trang_so_theo_doi_che_do_kho(kg, monkeypatch):
    st_testing = pytest.importorskip('streamlit.testing.v1')
    import streamlit as st
    T.chay_tren_kho(nguon(('1_1',), ('1_2',)))
    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setattr(tracker_io, 'ket_noi_kho', lambda: kg.mo(viec='so_theo_doi'))
    st.cache_resource.clear()
    st.cache_data.clear()
    at = st_testing.AppTest.from_file(str(ROOT / 'ui' / 'views' / '4_so_theo_doi.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert not any('thửa;' in c.value for c in at.caption)                       # dòng chú thích trên bảng bỏ 03/11/2026
    nut = at.button(key='so_doc_lai')                                              # ↻ chỉ biểu tượng, góc phải hàng lọc
    assert nut.label == '' and nut.proto.icon == ':material/refresh:' and 'trên kho' in nut.help
    lien_ket = at.get('link_button')
    assert len(lien_ket) == 1 and lien_ket[0].proto.icon == ':material/open_in_new:' and 'docs.google.com/spreadsheets' in lien_ket[0].proto.url
    assert 'Mở Google Sheet t/p/theo_doi/THEO_DOI_GCN.xlsx' in lien_ket[0].proto.help
    st.cache_resource.clear()


@pytest.mark.ngoai_goi
def test_viec_nen_siet_khoa_tieu_de_sau_khi_nhan_so_huu(kg, capsys):
    import kho_nhan_so_huu
    from kho import so_huu
    from kho.loi import KhoLoi, KhoLoiHttp
    kk = Kho(kg.mc.ket_noi(KHO), kg.mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)

    def nguoi_sua(sid):
        return [k['editors']['users'] for tab in kg.ms.lay(sid)['tabs'] for k in tab['khoa'] if k['description'] == B.MO_TA_TIEU_DE]
    T.chay_tren_kho(nguon(('1_1',)))                                    # An dựng cấu trúc sổ → Sheets cho An sửa tiêu đề
    k, b = kg.mo()
    t = k.thong_tin(SO)
    t2 = k.tao_sheet('t/p/dot/p1/bang2.xlsx')                           # bảng thứ hai An tạo, chưa đề nghị chuyển
    b.dam_bao_cau_truc(B.BangRef(t2.id, 'A'), [kieu.Cot('Mã')], 1)
    assert nguoi_sua(t.id) == [[KHO, AN]] == nguoi_sua(t2.id)
    so_huu.de_nghi_chuyen(k.dr, [t.id], KHO)
    assert kho_nhan_so_huu.main([], kho=kk, sr=kg.ms.ket_noi(KHO)) == 0
    assert 'Siết khóa dòng tiêu đề 1/1 Google Sheet' in capsys.readouterr().out
    assert nguoi_sua(t.id) == [[KHO]] and nguoi_sua(t2.id) == [[KHO, AN]]  # bảng 2 chưa thuộc kho: chưa xét
    with pytest.raises(KhoLoiHttp):
        kg.ms.ket_noi(AN).sheets_ghi_gia_tri(t.id, o('Mã tờ-thửa', 1), [['An đổi tiêu đề']])
    # lượt sau: bảng 2 sửa trước mốc lượt đầu nhưng vừa được nhận → vẫn siết
    so_huu.de_nghi_chuyen(k.dr, [t2.id], KHO)
    assert kho_nhan_so_huu.main([], kho=kk, sr=kg.ms.ket_noi(KHO)) == 0
    assert nguoi_sua(t2.id) == [[KHO]]
    kg.mc.tien_gio(5)                                                   # mốc theo giây của giờ Drive: Sheet sửa cùng giây với mốc
    assert kho_nhan_so_huu.main([], kho=kk, sr=kg.ms.ket_noi(KHO)) == 0  # được xét lại một lần (đọc thừa, vô hại)
    kg.mc.tien_gio(5)
    truoc = kg.ms.dem['doc']                                            # không còn gì mới: không đọc Sheet nào
    assert kho_nhan_so_huu.main([], kho=kk, sr=kg.ms.ket_noi(KHO)) == 0 and kg.ms.dem['doc'] == truoc
    with pytest.raises(KhoLoi, match='--vai kho'):                      # đã siết: người làm không nâng cấu trúc được, báo rõ
        b.dam_bao_cau_truc(B.BangRef(t.id, T.TRACKER_SHEET), T.cot_sheets(), 99)
