"""Rà soát C1a — trang Rà soát OCR (ui/views/3_ra_soat_ocr.py): khóa widget không theo phiên bản Drive / mtime (T1-201), lưu kèm
'Đã kiểm' khi có ô bị trùng (T1-203), cảnh báo nhắc giá trị vừa gõ (T1-204), rào 'Bảng đã bị sửa ngoài' ở chế độ máy (T1-209).
Chép từ bộ test tái lập của đợt rà soát (test_rs_t1b_ra_soat_ocr.py), giữ ID trong tên hàm. Chỉ dữ liệu giả, Drive giả + Sheets giả."""

import os
import sys
from datetime import date
from types import SimpleNamespace

import openpyxl
import pytest

import kho
from conftest import ROOT
from kho import bang as B, chia_se
from kho.bang_gia import MayChuSheets, SheetsGia
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from ocr import review

st_testing = pytest.importorskip('streamlit.testing.v1')
import streamlit as st  # noqa: E402

sys.path.insert(0, str(ROOT / 'ui'))
from core import ra_soat  # noqa: E402

TRANG = ROOT / 'ui' / 'views' / '3_ra_soat_ocr.py'
KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
BO_QUA = [{'ma_ho_so': '', 'ten_file': 'x.pdf', 'trang_thai': 'bo_qua', 'ly_do': 'sai', 'canh_bao': ''}]
SO_HS = {'HS1': (1, 1), 'HS2': (1, 1)}
COT_C, COT_H = review.data_header('C', 'Số phát hành GCN'), review.data_header('H', 'Họ và tên')


def _row(_id, ma, **kw):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'AY': 'Loại 4', '_id': _id, '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf',
              '_rel': 'Chủ trên GCN', '_so_trang': '2 / 2', '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}})
    r.update(kw)
    return r


def _dong():
    return [_row('HS1#1', 'HS1', C='AB 444 429', H='NGUYEN VAN GIA', I='012345678901', J=date(1974, 11, 2), AA=86.3),
            _row('HS1#2', 'HS1', H='', I='', J=''),
            _row('HS2#1', 'HS2', C='CD 000001', D=date(2020, 1, 1), H='TRAN THI GIA', I='000000000002', J=date(1980, 2, 2))]


# ---------------------------------------------------------------- khung chạy trang bằng AppTest
def _run():
    st.cache_data.clear()
    at = st_testing.AppTest.from_file(str(TRANG), default_timeout=60)
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def _o(at, nhan, form_id):
    """Ô text_input theo nhãn (bỏ dấu 🟨) trong form form_id."""
    return next(w for w in at.text_input if w.label.split(' 🟨')[0] == nhan and w.proto.form_id == form_id)


def _radio(at, form_id):
    return next(w for w in at.radio if w.label == 'Trạng thái rà soát' and w.proto.form_id == form_id)


def _nut(at, nhan):
    return next(b for b in at.button if b.label == nhan)


def _forms(at):
    """{form_id: enter_to_submit} của mọi st.form đang vẽ."""
    return {n.proto.form.form_id: n.proto.form.enter_to_submit for n in at.main if getattr(n, 'type', '') == 'form'}


def _thong_bao(at):
    return [w.value for w in list(at.warning) + list(at.error)] + [t.value for t in at.toast]


# ---------------------------------------------------------------- chế độ máy: phiên p1 có ra_soat.xlsx
@pytest.fixture
def may(dia_ban_tam):
    td = dia_ban_tam.thu_muc_dot('p1')
    td['DOT'].mkdir(parents=True, exist_ok=True)
    td['MANIFEST'].write_text('{"files": []}', encoding='utf-8')
    td['TONG_KET'].write_text('{}', encoding='utf-8')
    p = td['DOT'] / 'ra_soat.xlsx'
    review.write_review(p, _dong(), BO_QUA, SO_HS)
    return SimpleNamespace(cfg=dia_ban_tam, p=p, dot=td['DOT'])


# ---------------------------------------------------------------- chế độ kho: Drive giả + Sheets giả, trang đọc qua kho.mo_kho_bang
@pytest.fixture
def kg(dia_ban_tam, monkeypatch):
    """Như tests/test_ra_soat_kho.py::kg, thêm: (1) Drive giả không tự tăng version sau khi tạo (nền ổn định); (2) mỗi lần ghi Sheet qua
    SheetsGia thì version/modifiedTime của file trên Drive giả tăng — như Drive thật; (3) KHO_BACKEND=drive, ra_soat.ket_noi_kho → An."""
    mc = MayChuGia(KHO)
    mc.tang_phien_ban_sau_tao = False
    mc.goc = mc.tao_goc()
    kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    kk.tao_thu_muc('t/p')
    chia_se.cap_quyen(kk, 't/p', AN)
    ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))
    xong_goc = SheetsGia._xong

    def _xong(self, sheet_id, bang):
        xong_goc(self, sheet_id, bang)
        f = mc.files.get(sheet_id)
        if f is not None:
            f['version'] += 1
            f['modifiedTime'] = mc._gio()
    monkeypatch.setattr(SheetsGia, '_xong', _xong)

    def mo(vai=None, viec=None):
        k = Kho(mc.ket_noi(AN), mc.goc, KHO, NguoiLam(may='MAY01', email=AN, viec=viec), cho_chi_muc=0)
        return k, B.Bang(ms.ket_noi(AN), k.ai, KHO)
    monkeypatch.setattr(kho, 'mo_kho_bang', mo)
    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setattr(ra_soat, 'ket_noi_kho', lambda: mo(viec='ra_soat'))
    st.cache_resource.clear()
    st.cache_data.clear()
    yield SimpleNamespace(mc=mc, ms=ms, mo=mo)
    st.cache_resource.clear()
    st.cache_data.clear()


def _bang(kg, p='t/p/dot/p1/ra_soat.xlsx'):
    k, b = kg.mo()
    t = k.tao_sheet(p)
    review.tao_ra_soat_sheets(b, t.id, _dong(), BO_QUA, SO_HS)
    return k, b, B.BangRef(t.id, review.SHEET)


def _o_sheet(kg, ref, cot, dong):
    """A1 của ô (tiêu đề cột, số dòng trên Sheet) trong tab Rà soát."""
    hm = {h: i for i, h in enumerate(kg.ms.gia_tri(ref.file_id, review.SHEET)[0])}
    from kho import kieu
    return f"'{review.SHEET}'!{kieu.chu_cot(hm[cot])}{dong}"


# ================================================================ TÁI LẬP
def test_t1_201_phien_ban_kho_doi_do_nguoi_khac_lam_form_nap_lai_mat_o_dang_go(kg):
    """T1-201: khóa widget gắn mtime = sheet.phien_ban (Drive version, tăng mỗi khi BẤT KỲ AI sửa Sheet). Người kiểm đang gõ (chưa
    Lưu), người khác lưu một dòng KHÁC, hết 60 s, một lượt chạy ngoài form (bấm '⛶ Mở rộng') → khóa/id widget mới → giá trị gõ dở bị
    bỏ. ĐÚNG: id/khóa widget của dòng không đổi khi người KHÁC sửa dòng KHÁC."""
    k, b, ref = _bang(kg)
    at = _run()
    h = _o(at, COT_H, 'form_HS1#1')
    id_cu, khoa_cu = h.id, h.key
    dang_go = {id_cu: 'GÕ TAY CHƯA LƯU'}                         # mô hình trình duyệt: giá trị gõ dở chờ submit, theo id phần tử
    at.run()                                                     # lượt chạy bất kỳ khi chưa ai sửa Sheet: ô vẫn là ô cũ (rào)
    assert _o(at, COT_H, 'form_HS1#1').id == id_cu
    kg.ms.ket_noi(BINH).sheets_ghi_gia_tri(ref.file_id, _o_sheet(kg, ref, COT_C, 4), [['Bình sửa HS2']], 'USER_ENTERED')
    st.cache_data.clear()                                        # = hết TTL 60 s của _phien_kho (không chờ thật)
    at.run()
    _nut(at, '⛶ Mở rộng').click()                                # lượt chạy ngoài form: chỉ muốn xem ảnh to
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    h2 = _o(at, COT_H, 'form_HS1#1')
    hien = dang_go.get(h2.id, h2.value)                          # trình duyệt chỉ giữ giá trị gõ dở cho đúng id cũ
    assert h2.id == id_cu and hien == 'GÕ TAY CHƯA LƯU', \
        f'khóa widget {khoa_cu!r} → {h2.key!r}: ô H vẽ lại từ Sheet = {hien!r}; khóa cũ còn trong session_state: {khoa_cu in at.session_state}'


def test_t1_201_luu_khong_dao_o_nguoi_khac_vua_sua_cung_dong(kg):
    """T1-201 (bổ sung): khóa widget không đổi theo phiên bản nên form giữ giá trị lúc vẽ. Bình sửa ô I của CHÍNH dòng đang mở (sau khi
    form đã vẽ), An chỉ sửa ô H rồi Lưu → chỉ H được ghi; ô I của Bình còn nguyên (thay đổi so với dòng lúc vẽ form, không so với bản
    vừa nạp lại). Lưu xong khóa đổi (form nạp lại giá trị mới)."""
    k, b, ref = _bang(kg)
    at = _run()
    khoa_cu = _o(at, COT_H, 'form_HS1#1').key
    cot_i = review.data_header('I', 'Số định danh / CCCD')
    kg.ms.ket_noi(BINH).sheets_ghi_gia_tri(ref.file_id, _o_sheet(kg, ref, cot_i, 2), [['999999999999']], 'RAW')
    st.cache_data.clear()
    at.run()
    at.run()
    _o(at, COT_H, 'form_HS1#1').set_value('SUA THEO ANH')
    _nut(at, 'Lưu').click()
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    r = {x['_id']: x for x in review.doc_ra_soat_sheets(b, ref)}['HS1#1']
    assert r['H'] == 'SUA THEO ANH' and r['I'] == '999999999999', r
    assert not any('đã được sửa ở trình duyệt' in w.value for w in at.warning)
    at.run()
    assert _o(at, COT_H, 'form_HS1#1').key != khoa_cu


def test_t1_203_luu_dat_da_kiem_kem_o_bi_trung_thi_roi_dong_canh_bao_khong_hien(kg):
    """T1-203: người kiểm sửa ô C và đặt 'Đã kiểm' trong một lần Lưu; ô C đã bị Bình sửa trên web → C không ghi (đúng). Lỗi: trạng thái
    vẫn ghi 'Đã kiểm' → dòng rời bộ lọc 'Chưa kiểm', trang nhảy sang dòng kế, cảnh báo không hiện.
    ĐÚNG (docs/kho-drive.md 'ở lại dòng đó tới khi lưu sạch'): trạng thái KHÔNG đổi khi có ô cùng dòng bị trùng (dòng giữ 'Chưa kiểm',
    ở lại bộ lọc), vẫn hiện form HS1#1 kèm cảnh báo ô C. (Bản gốc của hunter khẳng định trạng thái đã ghi 'Đã kiểm' như phần rào — đổi
    thành 'Chưa kiểm' theo cách sửa đã chọn.)"""
    k, b, ref = _bang(kg)
    at = _run()
    kg.ms.ket_noi(BINH).sheets_ghi_gia_tri(ref.file_id, _o_sheet(kg, ref, COT_C, 2), [['Bình sửa']], 'USER_ENTERED')
    _o(at, COT_C, 'form_HS1#1').set_value('AB 999')
    _radio(at, 'form_HS1#1').set_value(review.STATUS_DA)
    _nut(at, 'Lưu').click()
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    r = {x['_id']: x for x in review.doc_ra_soat_sheets(b, ref)}['HS1#1']
    assert r['_trang_thai'] == review.STATUS_CHUA and r['C'] == 'Bình sửa'          # không đè ô của Bình, chưa đặt Đã kiểm
    forms, tb = _forms(at), _thong_bao(at)
    assert 'form_HS1#1' in forms and any('đã được sửa ở trình duyệt' in m for m in [w.value for w in at.warning]), \
        f'form đang vẽ: {list(forms)}; thông báo: {tb}'
    assert any('Trạng thái rà soát' in w.value and review.STATUS_DA in w.value for w in at.warning)


def test_t1_203_luu_dat_da_kiem_khong_trung_thi_ghi_trang_thai(kg):
    """T1-203 (đối chứng): sửa ô và đặt 'Đã kiểm' khi không ai sửa trùng → cả ô và trạng thái đều ghi."""
    k, b, ref = _bang(kg)
    at = _run()
    _o(at, COT_C, 'form_HS1#1').set_value('AB 999')
    _radio(at, 'form_HS1#1').set_value(review.STATUS_DA)
    _nut(at, 'Lưu').click()
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    r = {x['_id']: x for x in review.doc_ra_soat_sheets(b, ref)}['HS1#1']
    assert r['_trang_thai'] == review.STATUS_DA and r['C'] == 'AB 999' and not at.warning


def test_t1_204_o_bi_trung_khi_luu_thi_gia_tri_vua_go_khong_hien_lai(kg):
    """T1-204: ô C bị Bình sửa, người kiểm chỉ sửa C → ở lại dòng, có cảnh báo 'đã được sửa ở trình duyệt — trên Sheet giờ là
    "Bình sửa"'. Lỗi: giá trị người kiểm gõ ('AB 999') không có trong cảnh báo, cũng không còn trên form.
    ĐÚNG: cảnh báo kèm giá trị vừa gõ, hoặc ô C vẫn giữ 'AB 999' để người kiểm so và quyết định."""
    k, b, ref = _bang(kg)
    at = _run()
    kg.ms.ket_noi(BINH).sheets_ghi_gia_tri(ref.file_id, _o_sheet(kg, ref, COT_C, 2), [['Bình sửa']], 'USER_ENTERED')
    _o(at, COT_C, 'form_HS1#1').set_value('AB 999')
    _nut(at, 'Lưu').click()
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    canh_bao = [w.value for w in at.warning]
    assert 'form_HS1#1' in _forms(at) and any('đã được sửa ở trình duyệt' in m and 'Bình sửa' in m for m in canh_bao), canh_bao  # rào
    at.run()
    c, canh_bao = _o(at, COT_C, 'form_HS1#1'), [w.value for w in at.warning]
    assert c.value == 'AB 999' or any('AB 999' in m for m in canh_bao), f'ô C trên form: {c.value!r}; cảnh báo: {canh_bao}'


def test_t1_209_che_do_may_file_bi_sua_ngoai_form_nap_lai_lang_le_rao_mtime_khong_kich(may):
    """T1-209: rào 'Bảng đã bị sửa ngoài (Excel?) sau khi nạp' so sheet.stat().st_mtime với `mtime` tính ở ĐẦU CÙNG LƯỢT chạy nên không
    bao giờ khác. Excel ghi file trong lúc người kiểm đang gõ → lượt Lưu đổi khóa widget → 'Không có gì thay đổi.' và form hiện giá trị
    của file. ĐÚNG: báo 'Bảng đã bị sửa ngoài', giữ giá trị đang gõ để người kiểm Làm mới rồi sửa lại."""
    at = _run()
    wb = openpyxl.load_workbook(may.p)
    wb[review.SHEET].cell(3, 4).value = 'Excel ghi'
    wb.save(may.p)
    t = os.stat(may.p).st_mtime + 5
    os.utime(may.p, (t, t))
    _o(at, COT_H, 'form_HS1#1').set_value('SUA THEO ANH')
    _nut(at, 'Lưu').click()
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    doc = {r['_id']: r for r in review.read_review(may.p)}
    assert doc['HS1#1']['H'] == 'NGUYEN VAN GIA' and doc['HS1#2']['_ghi_chu_kiem'] == 'Excel ghi'       # không ghi đè file (đúng)
    h = _o(at, COT_H, 'form_HS1#1')
    assert any('Bảng đã bị sửa ngoài' in e.value for e in at.error) and h.value == 'SUA THEO ANH', \
        f'thông báo: {_thong_bao(at) + [i.value for i in at.info]}; ô H trên form: {h.value!r}'


def test_t1_209_luu_lan_luot_khong_bao_sua_ngoai_va_lam_moi_nap_lai(may):
    """T1-209 (bổ sung): lưu của chính mình không bị coi là 'sửa ngoài' — lưu hai lần liên tiếp trên cùng dòng đều ghi; bấm Làm mới
    sau khi bảng bị sửa ngoài thì form nạp lại giá trị trong file và Lưu lại được."""
    at = _run()
    _o(at, COT_H, 'form_HS1#1').set_value('LAN 1')
    _nut(at, 'Lưu').click()
    at.run()
    at.run()
    _o(at, COT_H, 'form_HS1#1').set_value('LAN 2')
    _nut(at, 'Lưu').click()
    at.run()
    assert not at.exception and not at.error, [e.value for e in at.error]
    assert {r['_id']: r for r in review.read_review(may.p)}['HS1#1']['H'] == 'LAN 2'
    wb = openpyxl.load_workbook(may.p)
    wb[review.SHEET].cell(3, 4).value = 'Excel ghi'
    wb.save(may.p)
    t = os.stat(may.p).st_mtime + 5
    os.utime(may.p, (t, t))
    _o(at, COT_H, 'form_HS1#1').set_value('LAN 3')
    _nut(at, 'Lưu').click()
    at.run()
    assert any('Bảng đã bị sửa ngoài' in e.value for e in at.error)
    _nut(at, '↻ Đọc lại').click()
    at.run()
    assert _o(at, COT_H, 'form_HS1#1').value == 'LAN 2'
    _o(at, COT_H, 'form_HS1#1').set_value('LAN 3')
    _nut(at, 'Lưu').click()
    at.run()
    assert not at.error, [e.value for e in at.error]
    doc = {r['_id']: r for r in review.read_review(may.p)}
    assert doc['HS1#1']['H'] == 'LAN 3' and doc['HS1#2']['_ghi_chu_kiem'] == 'Excel ghi'
