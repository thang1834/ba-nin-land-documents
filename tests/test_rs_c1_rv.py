"""Rà soát C1 — các phát hiện của reviewer độc lập trên nhánh C1 (RV-1…RV-5), giữ ID trong tên hàm. Chép và siết từ bộ kiểm của
reviewer (rv_c1_fac8/tests/test_rv_kiem_c1.py): RV-1 đổi 'Bảng rà soát' sang bảng có cùng ID dòng, RV-2 thẻ thửa trang Bản đồ khi tab
/ máy khác vừa lưu, RV-3 ghi chú bị trùng kèm 'Đã kiểm', RV-4 Sổ theo dõi đổi tập dòng cùng lượt với ô vừa sửa, RV-5 đệm còn thửa đã
bị xóa khỏi sổ. Chỉ dữ liệu giả, Drive giả + Sheets giả."""

import json
import os
import time
from types import SimpleNamespace

import openpyxl
import pandas as pd
import pytest

from conftest import ROOT
from ocr import review
from test_rs_c1a_ra_soat_ocr import BINH, BO_QUA, COT_C, SO_HS, _bang, _dong, _forms, _nut, _o, _o_sheet, _radio, _run, kg  # noqa: F401

st_testing = pytest.importorskip('streamlit.testing.v1')
import streamlit as st  # noqa: E402

from core import ban_do as BD  # noqa: E402  (test_rs_c1a_ra_soat_ocr đã thêm ui/ vào sys.path)


# ================================================================ RV-1: đổi bảng rà soát có dòng cùng ID
@pytest.fixture
def hai_bang(dia_ban_tam):
    """Phiên p1 có ra_soat.xlsx (HS1#1 C='AB 444 429') và ra_soat_moi_<giờ>.xlsx (HS1#1 C='ZZ 000 000'); ra_soat.xlsx mới nhất → bảng đầu."""
    td = dia_ban_tam.thu_muc_dot('p1')
    td['DOT'].mkdir(parents=True, exist_ok=True)
    td['MANIFEST'].write_text('{"files": []}', encoding='utf-8')
    td['TONG_KET'].write_text('{}', encoding='utf-8')
    a = td['DOT'] / 'ra_soat.xlsx'
    review.write_review(a, _dong(), BO_QUA, SO_HS)
    b = td['DOT'] / 'ra_soat_moi_20261029_090000.xlsx'
    dong_b = _dong()
    dong_b[0]['C'] = 'ZZ 000 000'
    review.write_review(b, dong_b, BO_QUA, SO_HS)
    t = time.time()
    os.utime(a, (t, t))
    os.utime(b, (t - 100, t - 100))
    return SimpleNamespace(a=a, b=b)


def test_rv_1_doi_bang_cung_id_dong_form_hien_gia_tri_bang_moi_va_luu_khong_ghi_gia_tri_bang_cu(hai_bang):
    """RV-1: khóa widget chỉ gồm (cột, ID dòng, rs_nap) → đổi 'Bảng rà soát' sang bảng có cùng ID dòng thì form vẫn hiện giá trị (và ô
    đang gõ dở) của bảng trước, trong khi gốc so sánh là dòng của bảng mới; Lưu ghi giá trị bảng cũ vào bảng mới.
    ĐÚNG: form hiện giá trị của bảng mới; Lưu kèm Đã kiểm chỉ đổi trạng thái của bảng mới, C giữ nguyên; bảng cũ không đổi."""
    at = _run()
    assert _o(at, COT_C, 'form_HS1#1').value == 'AB 444 429'
    _o(at, COT_C, 'form_HS1#1').set_value('A GO DO')                         # gõ dở ở bảng A (form chưa gửi)
    next(s for s in at.selectbox if s.label == 'Bảng rà soát').select_index(1).run()
    assert not at.exception, [e.message for e in at.exception]
    c_b = _o(at, COT_C, 'form_HS1#1')
    assert c_b.value == 'ZZ 000 000', f'form bảng B hiện C của bảng A: {c_b.value!r}'
    _radio(at, 'form_HS1#1').set_value(review.STATUS_DA)
    _nut(at, 'Lưu').click()
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    rb = {r['_id']: r for r in review.read_review(hai_bang.b, full=True)}['HS1#1']
    ra = {r['_id']: r for r in review.read_review(hai_bang.a, full=True)}['HS1#1']
    assert rb['C'] == 'ZZ 000 000' and rb['_trang_thai'] == review.STATUS_DA
    assert ra['C'] == 'AB 444 429' and ra['_trang_thai'] == review.STATUS_CHUA


# ================================================================ RV-3: chỉ ghi chú bị trùng kèm Đã kiểm
def test_rv_3_ghi_chu_bi_trung_kem_da_kiem_thi_trang_thai_chua_doi(kg):
    """RV-3: Bình sửa 'Ghi chú người kiểm' của HS1#1 trên web; An gõ ghi chú khác, chọn Đã kiểm rồi Lưu. Lỗi: ghi chú và trạng thái ghi
    cùng một lần nên ghi chú bị trùng mà trạng thái vẫn thành 'Đã kiểm', dòng rời bộ lọc, không cảnh báo.
    ĐÚNG (như T1-203): trạng thái chưa đổi, ở lại form HS1#1 kèm cảnh báo ghi chú bị trùng và trạng thái chưa đổi."""
    k, b, ref = _bang(kg)
    at = _run()
    kg.ms.ket_noi(BINH).sheets_ghi_gia_tri(ref.file_id, _o_sheet(kg, ref, 'Ghi chú người kiểm', 2), [['Bình ghi']], 'USER_ENTERED')
    next(w for w in at.text_input if w.label == 'Ghi chú người kiểm' and w.proto.form_id == 'form_HS1#1').set_value('An ghi chú')
    _radio(at, 'form_HS1#1').set_value(review.STATUS_DA)
    _nut(at, 'Lưu').click()
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    r = {x['_id']: x for x in review.doc_ra_soat_sheets(b, ref)}['HS1#1']
    assert r['_trang_thai'] == review.STATUS_CHUA and r['_ghi_chu_kiem'] == 'Bình ghi'
    canh_bao = [w.value for w in at.warning]
    assert 'form_HS1#1' in _forms(at), list(_forms(at))
    assert any('Ghi chú người kiểm' in m and 'đã được sửa ở trình duyệt' in m for m in canh_bao), canh_bao
    assert any('Trạng thái rà soát' in m and review.STATUS_DA in m for m in canh_bao), canh_bao


def test_rv_3_doi_chung_chi_ghi_chu_kem_da_kiem_khong_trung_thi_ghi_ca_hai(kg):
    """RV-3 (đối chứng): ghi chú + Đã kiểm khi không ai sửa trùng → cả hai đều ghi."""
    k, b, ref = _bang(kg)
    at = _run()
    next(w for w in at.text_input if w.label == 'Ghi chú người kiểm' and w.proto.form_id == 'form_HS1#1').set_value('An ghi chú')
    _radio(at, 'form_HS1#1').set_value(review.STATUS_DA)
    _nut(at, 'Lưu').click()
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    r = {x['_id']: x for x in review.doc_ra_soat_sheets(b, ref)}['HS1#1']
    assert r['_trang_thai'] == review.STATUS_DA and r['_ghi_chu_kiem'] == 'An ghi chú' and not at.warning


# ================================================================ RV-2: thẻ thửa trang Bản đồ khi tab / máy khác vừa lưu
TRANG_BD = ROOT / 'ui' / 'views' / '5_ban_do.py'
CHU = 'Chủ sử dụng xác minh'


def _the_may(cfg):
    """Tờ 81 (thửa 1, 2), Bước 1 có 81_1 và 81_2 chưa có chủ; CAP_NHAT_THUA.xlsx đã có 81_9."""
    from test_ui_pages import _thua, _to_json
    tm = cfg.thu_muc_bo_ban_do('sau_quy_hoach')
    tm['JSON'].mkdir(parents=True)
    (tm['JSON'] / '81.json').write_text(json.dumps(_to_json(81, [_thua(1, 0), _thua(2, 10)])), encoding='utf-8')
    td = cfg.thu_muc_dot('dot1')
    td['PHAN_LOAI'].mkdir(parents=True)
    cot = ['STT', 'Mã tờ-thửa', 'Địa chỉ thửa đất', 'Tên chủ', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ',
           'Địa chỉ thửa đất chi tiết', 'Diện tích', 'Mã loại đất', 'Tên loại đất']
    with pd.ExcelWriter(td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE) as w:
        pd.DataFrame([[''] * len(cot), cot, [1, '81_2', None, None, 81, 2, None, '', 80.0, 'LUC', ''],
                      [2, '81_1', None, None, 81, 1, None, '', 80.0, 'LUC', '']]).to_excel(
            w, sheet_name='NN - Chưa có chủ', index=False, header=False)
    BD.luu_cap_nhat(cfg.BAN_DO_CAP_NHAT, '81_9', 81, 9, {CHU: 'Có sẵn'})
    return cfg.BAN_DO_CAP_NHAT


def _mo_the(ma, so=None):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(TRANG_BD), default_timeout=60)
    at.session_state['to_truoc'] = '81'
    at.session_state['thua_truoc'] = {'to': 81, 'ma_to_thua': ma}
    at.run()
    assert not at.exception, at.exception
    return at


def _o_the(at, nhan):
    return next(t for t in list(at.text_input) + list(at.text_area) if t.label == nhan)


def test_rv_2_tab_khac_vua_luu_thua_khac_thi_o_vua_doi_van_luu(dia_ban_tam):
    """RV-2: khóa ô thẻ thửa chứa mtime CAP_NHAT_THUA.xlsx → tab A tự lưu thửa 81_1 xong, tab B (đang mở 81_2) đổi ô 'Chủ sử dụng xác
    minh' thì lượt chạy đổi key: ô hiện lại '', không lưu, không báo. ĐÚNG (docs/giao-dien.md: hai tab tự lưu hai thửa đều còn):
    81_2 được lưu với giá trị tab B vừa gõ, 81_1 và 81_9 vẫn còn, có toast 'Đã lưu thửa 81_2'."""
    p = _the_may(dia_ban_tam)
    at = _mo_the('81_2')
    time.sleep(0.05)
    BD.luu_cap_nhat(p, '81_1', 81, 1, {CHU: 'Tab A lưu'})                         # tab A tự lưu thửa khác
    _o_the(at, CHU).set_value('Tab B gõ').run()                                   # tab B rời ô thửa 81_2
    assert not at.exception, at.exception
    d = BD.nap_cap_nhat(p)
    assert sorted(d) == ['81_1', '81_2', '81_9'], f'ô tab B vừa đổi không được lưu: {sorted(d)}'
    assert d['81_2'][CHU] == 'Tab B gõ' and d['81_1'][CHU] == 'Tab A lưu'
    assert any('Đã lưu thửa 81_2' in t.value for t in at.toast)
    assert _o_the(at, CHU).value == 'Tab B gõ'


def test_rv_2_tab_khac_vua_luu_o_khac_cung_thua_thi_khong_ghi_tra_ve_cu(dia_ban_tam):
    """RV-2 (chỉ ghi ô đã đổi): tab A lưu 'Ghi chú' của 81_2 sau khi tab B mở thẻ 81_2; tab B đổi 'Chủ sử dụng xác minh' → bản ghi 81_2
    có cả Chủ của tab B lẫn Ghi chú của tab A (ô tab B không đổi không ghi trả về giá trị cũ); lưu xong thẻ nạp lại giá trị mới."""
    p = _the_may(dia_ban_tam)
    at = _mo_the('81_2')
    time.sleep(0.05)
    BD.luu_cap_nhat(p, '81_2', 81, 2, {CHU: '', 'Ghi chú': 'Tab A ghi'})
    _o_the(at, CHU).set_value('Tab B gõ').run()
    assert not at.exception, at.exception
    d = BD.nap_cap_nhat(p)
    assert d['81_2'][CHU] == 'Tab B gõ' and d['81_2']['Ghi chú'] == 'Tab A ghi', d.get('81_2')
    assert _o_the(at, 'Ghi chú').value == 'Tab A ghi'                         # lưu xong (bộ đếm lần lưu đổi) → ô nạp lại từ file


@pytest.fixture
def kg_bd(tmp_path, monkeypatch, dia_ban_tam):
    """Trang Bản đồ chế độ kho: fixture kg của test_bang_kho_loai_b (Drive giả + Sheets giả, An), thêm: mỗi lần ghi Sheet qua SheetsGia
    thì phiên bản file trên Drive giả tăng như Drive thật; tờ 81 + Bước 1 (81_1 có chủ) trên kho; trang kết nối bằng An."""
    import config
    import kho
    from core import kho_ui
    from kho import bang as B, chia_se, dinh_danh as dd, khoa
    from kho.bang_gia import MayChuSheets, SheetsGia
    from kho.kho import Kho, NguoiLam
    from kho.kho_gia import MayChuGia
    from test_bang_kho_loai_b import AN, DB, KHO, _gd1_gia
    from test_ui_pages import _thua, _to_json
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
    monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))
    mc = MayChuGia(KHO)
    mc.goc = mc.tao_goc()
    kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    for p in (DB, '_he_thong'):
        chia_se.cap_quyen(kk, kk.dam_bao_diem_vao(p).duong_dan, AN)
        chia_se.cap_quyen(kk, kk.dam_bao_diem_vao(p).duong_dan, BINH)
    ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))
    xong_goc = SheetsGia._xong

    def _xong(self, sheet_id, bang):
        xong_goc(self, sheet_id, bang)
        f = mc.files.get(sheet_id)
        if f is not None:
            f['version'] += 1
            f['modifiedTime'] = mc._gio()
    monkeypatch.setattr(SheetsGia, '_xong', _xong)

    def mo(email=AN, viec=None):
        k = Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may='MAY01', email=email, viec=viec), cho_chi_muc=0)
        return k, B.Bang(ms.ket_noi(email), k.ai, KHO)
    monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: mo(AN, viec))
    k, b = mo(AN, 'ban_do')
    k.ghi_bytes(f'{DB}/ban_do/sau_quy_hoach/81.json', json.dumps(_to_json(81, [_thua(1, 0), _thua(2, 10)])).encode())
    k.ghi_bytes(f'{DB}/ban_do/bo_ban_do.json', json.dumps({'chinh': 'sau_quy_hoach', 'bo': {'sau_quy_hoach': {'ten': 'Sau QH'}}}).encode())
    _gd1_gia(tmp_path / config.PHAN_LOAI_FILE)
    k.tai_len(tmp_path / config.PHAN_LOAI_FILE, f'{DB}/dot/p1/phan_loai/{config.PHAN_LOAI_FILE}', kieu=dd.SHEET)
    k.ghi_bytes(f'{DB}/dot/p1/phan_loai/phan_loai.json', json.dumps({'tdp': 'A'}).encode())
    BD.luu_cap_nhat_kho(k, b, DB, '81_1', 81, 1, {CHU: 'NGUYEN VAN A', 'Xác minh chủ': 'Đã xác minh'}, {})
    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setattr(BD, 'ket_noi_kho', lambda: mo(AN, 'ban_do'))
    monkeypatch.setattr(kho_ui, 'ket_noi', lambda: mo(AN, 'giao_dien'))
    kho_ui.lam_moi()
    st.cache_resource.clear()
    st.cache_data.clear()
    yield SimpleNamespace(mo=mo, DB=DB)
    kho_ui.lam_moi()
    st.cache_resource.clear()
    st.cache_data.clear()


def _binh_luu(kg_bd, gia_tri):
    """Bình (máy khác) lưu thửa 81_1 lên Sheet từ bản đang có; trang của An đọc lại kho ở lượt sau (hết hạn nhớ 20 s)."""
    k, b = kg_bd.mo(BINH, 'ban_do')
    cn = BD.nap_cap_nhat_kho(b, k.thong_tin(BD.cap_nhat_tren_kho(kg_bd.DB)).id)['81_1']
    BD.luu_cap_nhat_kho(k, b, kg_bd.DB, '81_1', 81, 1, {**{c: cn[c] for c in BD.CAP_NHAT_SUA}, **gia_tri}, cn)
    st.cache_data.clear()


def _sheet_81_1(kg_bd):
    k, b = kg_bd.mo(BINH)
    return BD.nap_cap_nhat_kho(b, k.thong_tin(BD.cap_nhat_tren_kho(kg_bd.DB)).id)['81_1']


def test_rv_2_kho_may_khac_luu_o_khac_cung_thua_thi_o_minh_doi_van_luu(kg_bd):
    """RV-2 chế độ kho: khóa ô thẻ chứa phiên bản Drive của CAP_NHAT_THUA → Bình lưu 'Ghi chú' của 81_1 xong, An đổi 'Số điện thoại'
    thì ô bị bỏ lặng lẽ. ĐÚNG: Sheet có cả số điện thoại của An lẫn ghi chú của Bình, không báo trùng."""
    at = _mo_the('81_1')
    _binh_luu(kg_bd, {'Ghi chú': 'Bình ghi'})
    _o_the(at, 'Số điện thoại').set_value('0912345678').run()
    assert not at.exception, at.exception
    r = _sheet_81_1(kg_bd)
    assert r['Số điện thoại'] == '0912345678' and r['Ghi chú'] == 'Bình ghi' and r[CHU] == 'NGUYEN VAN A', r
    assert not at.warning, [w.value for w in at.warning]


def test_rv_2_kho_may_khac_sua_cung_o_thi_bao_trung_khong_de(kg_bd):
    """RV-2 chế độ kho: Bình sửa 'Chủ sử dụng xác minh' của 81_1 sau khi An mở thẻ; An đổi chính ô đó → không đè ô của Bình mà báo
    trùng (giá trị kỳ vọng là giá trị lúc An mở thẻ), ô nạp lại giá trị trên kho."""
    at = _mo_the('81_1')
    _binh_luu(kg_bd, {CHU: 'BINH SUA'})
    _o_the(at, CHU).set_value('AN SUA').run()
    assert not at.exception, at.exception
    assert _sheet_81_1(kg_bd)[CHU] == 'BINH SUA'
    canh_bao = [w.value for w in at.warning]
    assert any(CHU in m and 'đã được sửa ở trình duyệt' in m and 'BINH SUA' in m for m in canh_bao), canh_bao
    assert _o_the(at, CHU).value == 'BINH SUA'


# ================================================================ RV-4, RV-5: Sổ theo dõi chế độ máy
def test_rv_4_buoc2_them_thua_cung_luot_voi_o_vua_sua_khong_mat_o(dia_ban_tam):
    """RV-4: key bảng gồm dấu tập dòng đang hiện; Bước 2 ghi sổ thêm thửa 1_3 đúng lúc người dùng sửa ô của 1_2 (trình duyệt gửi theo
    bảng cũ) → bảng mới, trạng thái bảng cũ (chứa ô vừa sửa) không được đọc, ô của 1_2 mất lặng lẽ.
    ĐÚNG: ô của 1_2 vào đệm (hiện trên bảng, nằm trong 'thửa có thay đổi chưa lưu'); Lưu ghi cả hai thửa."""
    from core import tracker_io
    from test_rs_c1a_so_theo_doi import _co_chua_luu, _mo_trang, _so_may, _sua_o
    from test_so_theo_doi_kho import nguon
    T = tracker_io.T
    p = _so_may(dia_ban_tam, '1_1', '1_2')
    at = _mo_trang()
    at = _sua_o(at, {'0': {'Ghi chú': 'ô thứ nhất'}})
    assert _co_chua_luu(at)
    df, cf, _, _ = T.merge(nguon(('1_1', 'X'), ('1_2', 'X'), ('1_3', 'X')), T.read_existing(p))
    T.write_tracker(df, cf, p)
    at = _sua_o(at, {'0': {'Ghi chú': 'ô thứ nhất'}, '1': {'Ghi chú': 'ô thứ hai'}})
    bang = at.dataframe[0].value[['Mã tờ-thửa', 'Ghi chú']].values.tolist()
    assert bang == [['1_1', 'ô thứ nhất'], ['1_2', 'ô thứ hai'], ['1_3', '']], bang
    assert any('2 thửa có thay đổi chưa lưu' in i.value and '1_2' in i.value for i in at.info), [i.value for i in at.info]
    next(b for b in at.button if b.label == 'Lưu vào sổ theo dõi').click().run()
    assert not at.exception, at.exception
    rows = {r['Mã tờ-thửa']: r for r in tracker_io.load(p)[0]}
    assert rows['1_1']['Ghi chú'] == 'ô thứ nhất' and rows['1_2']['Ghi chú'] == 'ô thứ hai' and rows['1_3']['Ghi chú'] == ''


def test_rv_5_dem_con_thua_da_bi_xoa_khoi_so_thi_luu_phan_con_lai_va_bao(dia_ban_tam):
    """RV-5: đệm còn ô của thửa 1_2, rồi có người xóa dòng 1_2 trong Excel. Lỗi: Lưu ném KeyError (trang báo traceback), mọi ô trong
    đệm không ghi được, lần Lưu nào cũng lỗi. ĐÚNG: ghi các thửa còn trong sổ, báo 'Không còn trong sổ … 1_2', hết đệm."""
    from core import tracker_io
    from test_rs_c1a_so_theo_doi import _co_chua_luu, _mo_trang, _so_may, _sua_o
    p = _so_may(dia_ban_tam, '1_1', '1_2', '1_3')
    at = _mo_trang()
    at = _sua_o(at, {'0': {'Ghi chú': 'giữ 1_1'}, '1': {'Ghi chú': 'của 1_2'}})
    assert any('2 thửa có thay đổi chưa lưu' in i.value for i in at.info)
    wb = openpyxl.load_workbook(p)
    ws = wb[tracker_io.T.TRACKER_SHEET]
    hm = {c.value: i for i, c in enumerate(ws[1], 1)}
    r12 = next(r for r in range(2, ws.max_row + 1) if ws.cell(r, hm['Mã tờ-thửa']).value == '1_2')
    ws.delete_rows(r12)                                                       # Excel xóa dòng 1_2
    wb.save(p)
    t = os.stat(p).st_mtime + 5
    os.utime(p, (t, t))
    at.run()
    next(b for b in at.button if b.label == 'Lưu vào sổ theo dõi').click().run()
    assert not at.exception, at.exception
    rows = {r['Mã tờ-thửa']: r for r in tracker_io.load(p)[0]}
    assert sorted(rows) == ['1_1', '1_3'] and rows['1_1']['Ghi chú'] == 'giữ 1_1'
    assert any('Không còn trong sổ' in e.value and '1_2' in e.value for e in at.error), [e.value for e in at.error]
    assert not _co_chua_luu(at)
