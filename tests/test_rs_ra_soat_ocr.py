"""Rà soát — trang Rà soát OCR và bảng ra_soat.xlsx / Sheet rà soát: khóa widget, lưu kèm kiểm trùng, ghi không đè, form Thêm dòng tay.

Gộp ngày 02/11/2026 từ 6 file test_rs_c* theo chủ đề; mỗi lớp Test<Nguồn> là một file cũ, giữ nguyên
test, docstring và mốc ngày của file đó (docstring của lớp = docstring của file cũ). Nguồn theo thứ tự:
- test_rs_c1a_ra_soat_ocr.py
- test_rs_c5a_bang_ra_soat.py
- test_rs_c1a_ghi_ra_soat.py
- test_rs_c2a_ra_soat_ocr.py
- test_rs_c4a_ra_soat_so.py
- test_rs_c1_rv.py (phần A)"""

import importlib
import json
import os
import sys
import threading
import time
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote

import kho
import openpyxl
import pytest
import requests
import streamlit as st
from kho import bang as B, chia_se
from kho.bang_gia import MayChuSheets, SheetsGia
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.loi import KhoLoi, KhoMatKetNoi
from kho.sheets_rest import GOC_SHEETS, SheetsRest
from ocr import review
from PIL import Image

from conftest import load_script, ROOT
from test_review_roundtrip import _row as _row_rt
from test_rs_giao_dien import _nap_lai_nhu_app
from test_rs_so_theo_doi import _mo_trang as _mo_so, _so_may
import test_rs_giao_dien

sys.path.insert(0, str(ROOT / 'ui'))

from core import commands, ra_soat  # noqa: E402

try:
    from streamlit.testing.v1 import AppTest  # noqa: E402
except ImportError:      # thiếu streamlit.testing: chỉ bỏ qua các lớp cần AppTest (trước 02/11/2026 là importorskip cả file)
    AppTest = None
CAN_APPTEST = pytest.mark.skipif(AppTest is None, reason='cần streamlit.testing.v1')


# ======================================================================== từ test_rs_c1a_ra_soat_ocr.py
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
    at = AppTest.from_file(str(TRANG), default_timeout=60)
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def _o(at, nhan, form_id):
    """Ô text_input theo nhãn (bỏ dấu 🟨) trong form form_id."""
    return next(w for w in at.text_input if w.label.split(' 🟨')[0] == nhan and w.proto.form_id == form_id)


def _radio(at, form_id):
    return next(w for w in at.radio if w.label == 'Trạng thái rà soát' and w.proto.form_id == form_id)


# nút biểu tượng của form dòng (03/11/2026: chỉ có biểu tượng, nhãn rỗng) — test vẫn gọi theo tên cũ
NUT_FORM = {'Lưu': 'rs_luu', 'Lưu và sang dòng kế': 'rs_luu_ke', '➕ Thêm dòng chép': 'rs_chep'}


def _nut(at, nhan):
    if nhan in NUT_FORM:
        return at.button(key=NUT_FORM[nhan])
    return next(b for b in at.button if b.label == nhan)


def _forms(at):
    """{form_id: enter_to_submit} của mọi st.form đang vẽ."""
    return {n.proto.form.form_id: n.proto.form.enter_to_submit for n in at.main if getattr(n, 'type', '') == 'form'}


def _thong_bao(at):
    return [w.value for w in list(at.warning) + list(at.error)] + [t.value for t in at.toast]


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


@CAN_APPTEST
class TestC1aRaSoatOcr:
    """Rà soát C1a — trang Rà soát OCR (ui/views/3_ra_soat_ocr.py): khóa widget không theo phiên bản Drive / mtime (T1-201), lưu kèm
    'Đã kiểm' khi có ô bị trùng (T1-203), cảnh báo nhắc giá trị vừa gõ (T1-204), rào 'Bảng đã bị sửa ngoài' ở chế độ máy (T1-209).
    Chép từ bộ test tái lập của đợt rà soát (test_rs_t1b_ra_soat_ocr.py), giữ ID trong tên hàm. Chỉ dữ liệu giả, Drive giả + Sheets giả."""

    # ---------------------------------------------------------------- chế độ máy: phiên p1 có ra_soat.xlsx
    @pytest.fixture
    def may(self, dia_ban_tam):
        td = dia_ban_tam.thu_muc_dot('p1')
        td['DOT'].mkdir(parents=True, exist_ok=True)
        td['MANIFEST'].write_text('{"files": []}', encoding='utf-8')
        td['TONG_KET'].write_text('{}', encoding='utf-8')
        p = td['DOT'] / 'ra_soat.xlsx'
        review.write_review(p, _dong(), BO_QUA, SO_HS)
        return SimpleNamespace(cfg=dia_ban_tam, p=p, dot=td['DOT'])

    # ---------------------------------------------------------------- chế độ kho: Drive giả + Sheets giả, trang đọc qua kho.mo_kho_bang
    @pytest.fixture
    def kg(self, dia_ban_tam, monkeypatch):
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

    # ================================================================ TÁI LẬP
    def test_t1_201_phien_ban_kho_doi_do_nguoi_khac_lam_form_nap_lai_mat_o_dang_go(self, kg):
        """T1-201: khóa widget gắn mtime = sheet.phien_ban (Drive version, tăng mỗi khi BẤT KỲ AI sửa Sheet). Người kiểm đang gõ (chưa
        Lưu), người khác lưu một dòng KHÁC, hết 60 s, một lượt chạy ngoài form (bấm một nút ngoài form — trước '⛶ Mở rộng', nay nút ⇄ khi
        JS bố cục chưa nạp) → khóa/id widget mới → giá trị gõ dở bị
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
        at.button(key='rs_doi_ben').click()                          # lượt chạy ngoài form (AppTest không chạy JS chặn cú bấm)
        at.run()
        assert not at.exception, [e.message for e in at.exception]
        h2 = _o(at, COT_H, 'form_HS1#1')
        hien = dang_go.get(h2.id, h2.value)                          # trình duyệt chỉ giữ giá trị gõ dở cho đúng id cũ
        assert h2.id == id_cu and hien == 'GÕ TAY CHƯA LƯU', \
            f'khóa widget {khoa_cu!r} → {h2.key!r}: ô H vẽ lại từ Sheet = {hien!r}; khóa cũ còn trong session_state: {khoa_cu in at.session_state}'

    def test_t1_201_luu_khong_dao_o_nguoi_khac_vua_sua_cung_dong(self, kg):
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

    def test_t1_203_luu_dat_da_kiem_kem_o_bi_trung_thi_roi_dong_canh_bao_khong_hien(self, kg):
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

    def test_t1_203_luu_dat_da_kiem_khong_trung_thi_ghi_trang_thai(self, kg):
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

    def test_t1_204_o_bi_trung_khi_luu_thi_gia_tri_vua_go_khong_hien_lai(self, kg):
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

    def test_t1_209_che_do_may_file_bi_sua_ngoai_form_nap_lai_lang_le_rao_mtime_khong_kich(self, may):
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

    def test_t1_209_luu_lan_luot_khong_bao_sua_ngoai_va_lam_moi_nap_lai(self, may):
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
        at.button(key='rs_doc_lai').click()
        at.run()
        assert _o(at, COT_H, 'form_HS1#1').value == 'LAN 2'
        _o(at, COT_H, 'form_HS1#1').set_value('LAN 3')
        _nut(at, 'Lưu').click()
        at.run()
        assert not at.error, [e.value for e in at.error]
        doc = {r['_id']: r for r in review.read_review(may.p)}
        assert doc['HS1#1']['H'] == 'LAN 3' and doc['HS1#2']['_ghi_chu_kiem'] == 'Excel ghi'


# ======================================================================== từ test_rs_c5a_bang_ra_soat.py
def _chen_dong_trong(kg):
    """Móc truoc_ghi: Bình chèn một dòng trống ngay trên dòng 2 (HS1#1) trên web Sheets, trước lần ghi đầu."""
    def chen(sid):
        kg.ms.truoc_ghi = None
        tab = next(t for t in kg.ms.bang[sid]['tabs'] if t['properties']['title'] == review.SHEET)
        tab['o'] = {((r + 1) if r >= 1 else r, c): o for (r, c), o in tab['o'].items()}
        tab['properties']['gridProperties']['rowCount'] += 1
    return chen


class _PhienHttpGia:
    """Phiên HTTP giả cho SheetsRest: chuyển lời gọi REST sang SheetsGia (máy chủ). `het_gio_sau_append` lần: máy chủ đã nhận và ghi
    xong values:append rồi phía khách mới hết giờ đọc (requests.Timeout) — như mất mạng ngay sau khi gửi."""

    def __init__(self, sg, het_gio_sau_append=0):
        self.sg, self.con, self.append = sg, het_gio_sau_append, 0

    def request(self, method, url, stream=False, **kw):
        p, body = kw.get('params') or {}, kw.get('json')
        sid, _, phan = url[len(GOC_SHEETS) + 1:].partition('/')
        if sid.endswith(':batchUpdate'):
            d = self.sg.sheets_cap_nhat(sid[:-len(':batchUpdate')], body['requests'], body.get('includeSpreadsheetInResponse', False))
        elif phan == '':
            d = self.sg.sheets_lay(sid, fields=p.get('fields'), ranges=p.get('ranges'), include_grid=p.get('includeGridData') == 'true')
        elif phan == 'values:batchGet':
            d = {'valueRanges': [{'values': v} for v in self.sg.sheets_doc(sid, p['ranges'], p['valueRenderOption'], p['dateTimeRenderOption'], p['majorDimension'])]}
        elif phan == 'values:batchUpdate':
            d = self.sg.sheets_ghi_nhieu(sid, [(x['range'], x['values']) for x in body['data']], body['valueInputOption'])
        elif phan.startswith('values/') and phan.endswith(':append'):
            self.append += 1
            d = self.sg.sheets_noi_dong(sid, unquote(phan[len('values/'):-len(':append')]), body['values'], p['valueInputOption'],
                                        p['insertDataOption'] == 'INSERT_ROWS')
            if self.con:
                self.con -= 1
                raise requests.Timeout('Read timed out (máy chủ đã ghi xong)')
        elif phan.startswith('values/') and method == 'PUT':
            d = self.sg.sheets_ghi_gia_tri(sid, unquote(phan[len('values/'):]), body['values'], p['valueInputOption'])
        else:
            raise NotImplementedError(f'{method} {url}')
        return SimpleNamespace(status_code=200, headers={}, text='', json=lambda: d)


@CAN_APPTEST
class TestC5aBangRaSoat:
    """Rà soát C5a — lớp bảng Sheets (kho/bang.py) dưới trang Rà soát OCR (chép từ hunter T1b): dòng bị dời giữa lúc đọc và ghi (T1-202 —
    ô ghi nhầm vào dòng khác được trả lại giá trị cũ), values.append không gửi lại sau lỗi mạng (T1-208). `test_ctl_*` là control (xanh).
    Chỉ dữ liệu giả, Drive giả + Sheets giả, không mạng, không sleep."""

    # ---------------------------------------------------------------- chế độ máy: phiên p1 có ra_soat.xlsx
    @pytest.fixture
    def kg(self, dia_ban_tam, monkeypatch):
        """Như tests/test_ra_soat_kho.py::kg, thêm: (1) Drive giả không tự tăng version sau khi tạo (nền ổn định); (2) mỗi lần ghi Sheet qua
        SheetsGia thì version/modifiedTime của file trên Drive giả tăng — như Drive thật (TepKho.phien_ban = Drive `version`, tăng mỗi lần
        đổi: scripts/kho/kho.py:79); (3) KHO_BACKEND=drive, ra_soat.ket_noi_kho → An."""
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

    def test_t1_202_dong_bi_doi_cho_luc_ghi_tren_kho_giao_dien_khong_bao_ghi_nham(self, kg):
        """T1-202 (GT4; scripts/kho/bang.py:218-239 + ui/views/3_ra_soat_ocr.py:233-247): có người sắp xếp/chèn dòng trên web giữa lúc đọc
        và ghi → _kiem_lai ghi lại đúng dòng, KHÔNG khôi phục ô đã ghi nhầm vào dòng khác, chỉ thêm kq.canh_bao 'bị ghi nhầm — xem lịch sử
        phiên bản'. Trang Rà soát chỉ đọc kq.xung_dot, bỏ qua kq.canh_bao → toast '✅ Đã lưu', không ai biết dòng HS1#2 vừa bị ghi H sai.
        ĐÚNG mong đợi: cảnh báo 'ghi nhầm' hiện trên trang (hoặc ô bị ghi nhầm được trả lại giá trị cũ)."""
        k, b, ref = _bang(kg)
        at = _run()

        def doi_cho(sid):                                            # Bình đổi chỗ dòng 2 (HS1#1) và 3 (HS1#2) ngay trước lần ghi đầu
            kg.ms.truoc_ghi = None
            tab = next(t for t in kg.ms.bang[sid]['tabs'] if t['properties']['title'] == review.SHEET)
            n = tab['properties']['gridProperties']['columnCount']
            for c in range(n):
                tab['o'][(1, c)], tab['o'][(2, c)] = tab['o'].get((2, c), {}), tab['o'].get((1, c), {})
        kg.ms.truoc_ghi = doi_cho
        _o(at, COT_H, 'form_HS1#1').set_value('SUA THEO ANH')
        _nut(at, 'Lưu').click()
        at.run()
        assert not at.exception, [e.message for e in at.exception]
        doc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref)}
        assert doc['HS1#1']['H'] == 'SUA THEO ANH'                  # ghi lại đúng dòng (rào có sẵn)
        tb = _thong_bao(at)
        assert doc['HS1#2']['H'] == '' or any('ghi nhầm' in m for m in tb), \
            f'HS1#2 bị ghi H={doc["HS1#2"]["H"]!r} (trước là trống) mà trang chỉ báo: {tb}'

    def test_ctl_rv2_chen_dong_trong_lop_bang_ghi_lai_dung_dong_va_co_canh_bao(self, kg):
        """CONTROL RV-2 (lớp bảng): dòng trống chèn giữa đọc–ghi → H tới đúng dòng mới của HS1#1, ô ghi nhầm vào dòng trống không trả lại
        được (dòng không có khóa) nên kq.canh_bao báo 'ghi nhầm — xem lịch sử phiên bản'; không có xung đột."""
        k, b, ref = _bang(kg)
        goc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref, full=True)}
        kg.ms.truoc_ghi = _chen_dong_trong(kg)
        kq, _ = review.sua_ra_soat_sheets(b, ref, {'HS1#1': {'H': 'SUA'}}, goc)
        doc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref)}
        assert doc['HS1#1']['H'] == 'SUA' and kq.xung_dot == []
        assert any('ghi nhầm' in c and 'xem lịch sử phiên bản' in c and 'đã trả lại' not in c for c in kq.canh_bao), kq.canh_bao

    def test_rv2_chen_dong_trong_luc_ghi_trang_ra_soat_bao_ghi_nham(self, kg):
        """RV-2 (rà soát bản sửa T1-202): _tra_lai chỉ trả lại ô ghi nhầm khi dòng đích là của một khóa có trong bản đọc trước. Bình chèn
        một dòng trống phía trên HS1#1 trên web Sheets đúng lúc An bấm Lưu → H ghi vào dòng trống vừa chèn, _kiem_lai ghi lại đúng dòng mới
        của HS1#1, _tra_lai bỏ qua (dòng trống không có khóa) nên chỉ thêm kq.canh_bao '… bị ghi nhầm — xem lịch sử phiên bản'. Trang chỉ
        đọc kq.xung_dot → '✅ Đã lưu', ô sai nằm im trên Sheet. MONG ĐỢI: trang hiện cảnh báo 'ghi nhầm' (bền sau st.rerun)."""
        k, b, ref = _bang(kg)
        at = _run()
        kg.ms.truoc_ghi = _chen_dong_trong(kg)
        _o(at, COT_H, 'form_HS1#1').set_value('SUA THEO ANH')
        _nut(at, 'Lưu').click()
        at.run()
        assert not at.exception, [e.message for e in at.exception]
        doc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref)}
        assert doc['HS1#1']['H'] == 'SUA THEO ANH'                  # ghi lại đúng dòng mới của HS1#1
        tb = _thong_bao(at)
        assert any('ghi nhầm' in m for m in tb), f'ô H ghi nhầm vào dòng trống vừa chèn mà trang chỉ báo: {tb}'
        at.run()                                                     # bền qua lượt chạy lại kế tiếp (C2a: st.warning từ session_state)
        assert any('ghi nhầm' in w.value for w in at.warning), _thong_bao(at)

    def test_t1_208_values_append_thu_lai_sau_timeout_nhan_dong_roi_khoa_trung(self):
        """T1-208 (GT5; scripts/kho/drive_rest.py:118-127 + scripts/kho/bang.py:300): _goi thử lại MỌI lời gọi khi lỗi mạng / hết giờ đọc,
        kể cả POST values:append không lũy đẳng. Máy chủ đã nhận lần một → lần hai chèn thêm bộ dòng y hệt. Hậu quả: upsert theo khóa
        thấy 'khóa trùng trong bảng — sửa trên Sheet trước' → dòng đó không lưu được từ giao diện nữa (cả bảng nếu là Bước 4 đang thêm).
        ĐÚNG mong đợi: mỗi ID một dòng sau khi thử lại (append kiểm lại khóa trước khi gửi lại, hoặc dọn dòng trùng)."""
        ms = MayChuSheets(KHO)
        ms.tao('S1')
        phien = _PhienHttpGia(ms.ket_noi(AN))
        b = B.Bang(SheetsRest(phien, ngu=lambda giay: None), NguoiLam(may='MAY01', email=AN, viec='ra_soat'), KHO)
        ref = B.BangRef('S1', review.SHEET)
        review.tao_ra_soat_sheets(b, 'S1', _dong(), BO_QUA, SO_HS)              # dựng bảng: mạng tốt
        phien.con = 1                                                           # lần append kế tiếp: máy chủ nhận xong rồi mới hết giờ
        kq, n = review.sua_ra_soat_sheets(b, ref, {}, {}, new_rows=[{'_ma_ho_so': 'HS2', 'H': 'Lê Văn Giả', '_ghi_chu': 'Thêm tay'}])
        ids = [r['_id'] for r in review.doc_ra_soat_sheets(b, ref)]
        goc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref, full=True)}
        kq2, _ = review.sua_ra_soat_sheets(b, ref, {'HS2#tay1': {'_trang_thai': review.STATUS_LOAI}}, goc)
        assert n == 1 and ids.count('HS2#tay1') == 1, \
            f'append gọi {phien.append} lần, bảng có {ids}; lưu dòng tay sau đó: {[(x["cot"], x["ly_do"]) for x in kq2.xung_dot]}'

    def test_ctl_kiem_lai_ghi_lai_dung_dong_khi_doi_cho(self, kg):
        """GT4 (scripts/kho/bang.py:218-239): dòng bị dời giữa đọc–ghi → giá trị vẫn tới đúng dòng theo khóa và có canh_bao
        (tests/test_kho_bang.py::test_upsert_dong_bi_doi_cho_luc_ghi_thi_ghi_lai_dung_dong đã có; đây là bản trên bảng rà soát)."""
        k, b, ref = _bang(kg)
        goc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref, full=True)}

        def doi_cho(sid):
            kg.ms.truoc_ghi = None
            tab = next(t for t in kg.ms.bang[sid]['tabs'] if t['properties']['title'] == review.SHEET)
            for c in range(tab['properties']['gridProperties']['columnCount']):
                tab['o'][(1, c)], tab['o'][(2, c)] = tab['o'].get((2, c), {}), tab['o'].get((1, c), {})
        kg.ms.truoc_ghi = doi_cho
        kq, _ = review.sua_ra_soat_sheets(b, ref, {'HS1#1': {'H': 'SUA'}}, goc)
        doc = {r['_id']: r for r in review.doc_ra_soat_sheets(b, ref)}
        assert doc['HS1#1']['H'] == 'SUA' and any('ghi nhầm' in c for c in kq.canh_bao) and kq.xung_dot == []


# ======================================================================== từ test_rs_c1a_ghi_ra_soat.py
def _bang_ra_soat(tmp_path):
    rows = [_row('HS1#1', 'HS1', H='NGUYEN VAN GIA'), _row('HS2#1', 'HS2', H='TRAN THI GIA')]
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, rows, [], {'HS1': (1, 1), 'HS2': (1, 1)})
    return p


# ---------------------------------------------------------------- T4-105: cổng tại os.replace
class _CongDoiTen:
    """Ép lịch tại os.replace(.tmp → <ten_dich>): luồng tới chỗ đổi tên báo Event rồi chờ cổng riêng của mình. A chạy tới chỗ đổi tên
    (đã lưu .tmp) → B bắt đầu và chạy tới chỗ đổi tên (đè .tmp của A) → A đổi tên xong → B đổi tên.
    Khác bản của hunter: B không bắt buộc phải tới chỗ đổi tên trong lúc A đang chờ — sau khi sửa, update_review giữ khóa nên B đứng
    chờ khóa (không nạp bảng cũ); khi đó cổng của A mở sau 2 s và B chạy trọn sau A."""

    def __init__(self, monkeypatch, ten_dich):
        self.ten, self.cong, self.toi, self.goc = ten_dich, {}, {}, os.replace
        monkeypatch.setattr(os, 'replace', self._replace)

    def _replace(self, src, dst):
        if Path(dst).name == self.ten:
            ten = threading.current_thread().name
            self.toi[ten].set()
            assert self.cong[ten].wait(timeout=20), 'cổng không mở'
        return self.goc(src, dst)

    def chay(self, viec_a, viec_b):
        loi = {}

        def boc(ten, f):
            def _():
                try:
                    f()
                except BaseException as e:      # noqa: BLE001 — traceback người dùng sẽ thấy
                    loi[ten] = e
                    self.toi[ten].set()
            return _

        self.toi = {'A': threading.Event(), 'B': threading.Event()}
        self.cong = {'A': threading.Event(), 'B': threading.Event()}
        ta = threading.Thread(target=boc('A', viec_a), name='A', daemon=True)
        ta.start()
        assert self.toi['A'].wait(timeout=20), 'A không tới chỗ đổi tên'
        tb = threading.Thread(target=boc('B', viec_b), name='B', daemon=True)
        tb.start()
        self.toi['B'].wait(timeout=2)           # trước khi sửa: B tới chỗ đổi tên (đã đè .tmp); sau khi sửa: B chờ khóa
        self.cong['A'].set()
        ta.join(timeout=20)
        self.cong['B'].set()
        tb.join(timeout=20)
        assert not ta.is_alive() and not tb.is_alive(), 'luồng treo'
        return {k: f'{type(v).__name__}: {v}' for k, v in loi.items()}


# ---------------------------------------------------------------- T1-307 / T1-308: hai luồng cùng lưu
def _chay_song_song(ham, n=2):
    """ham(i) trên n luồng (như n phiên Streamlit trong một tiến trình). → [('ok', kq) | ('loi', exc)]."""
    kq = [None] * n

    def _w(i):
        try:
            kq[i] = ('ok', ham(i))
        except BaseException as e:  # noqa: BLE001
            kq[i] = ('loi', e)
    ts = [threading.Thread(target=_w, args=(i,)) for i in range(n)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=90)
    assert all(not t.is_alive() for t in ts), 'luồng treo'
    return kq


class TestC1aGhiRaSoat:
    """Rà soát C1a — bảng rà soát ra_soat.xlsx (chế độ máy): review.update_review đọc-sửa-ghi cả workbook không khóa, tên tạm cố định
    ra_soat.tmp.xlsx (T4-105, T1-307, T1-308). Hai tab Streamlit là hai luồng của CÙNG tiến trình máy chủ nên gọi thẳng update_review trên
    hai luồng, ép lịch tại load_workbook / wb.save / os.replace. Chép từ bộ test tái lập của đợt rà soát (test_rs_t4a_tmp_chung.py,
    test_rs_t1_ghi_file_dich.py), giữ ID trong tên hàm. Chỉ dữ liệu giả."""

    def test_T4_105_ra_soat_hai_tab_luu_cung_luc_mat_sua_va_FileNotFoundError(self, tmp_path, monkeypatch):
        """T4-105: update_review nạp cả ra_soat.xlsx → sửa → save <tên>.tmp.xlsx cố định → os.replace. Hai người kiểm hai dòng khác nhau trên
        hai tab bấm Lưu gần nhau: sửa của tab trước mất, tab sau FileNotFoundError. MONG ĐỢI: cả hai sửa đều còn, không traceback."""
        p = _bang_ra_soat(tmp_path)
        bk = tmp_path / 'bk'
        cong = _CongDoiTen(monkeypatch, p.name)
        loi = cong.chay(lambda: review.update_review(p, {'HS1#1': {'_ghi_chu': 'tab A'}}, backup_dir=bk),
                        lambda: review.update_review(p, {'HS2#1': {'_ghi_chu': 'tab B'}}, backup_dir=bk))
        ghi = {r['_id']: r['_ghi_chu_kiem'] for r in review.read_review(p, full=True)}
        assert not loi and ghi == {'HS1#1': 'tab A', 'HS2#1': 'tab B'}, f'ra_soat sau hai lượt lưu: {ghi}; tab bị traceback: {loi}'

    def test_t1_307_update_review_hai_nguoi_cung_luu_mat_sua_doi_mot_ben(self, tmp_path, monkeypatch):
        """T1-307: update_review nạp cả workbook → sửa → ghi lại cả file, không khóa. Hai tab lưu hai dòng khác nhau cùng lúc: cả hai được
        'Đã lưu' nhưng file cuối chỉ còn sửa đổi của một người. ĐÚNG: cả hai dòng đều mang trạng thái vừa lưu.
        Khác bản của hunter: rào hai bên cùng nạp có hạn 2 s và được bỏ qua khi vỡ — sau khi sửa, khóa không cho hai lần nạp chồng nhau."""
        p = _bang_ra_soat(tmp_path)
        rao, khoa, dang_thu = threading.Barrier(2, timeout=2), threading.Lock(), [True]
        goc_load, goc_save, goc_replace = openpyxl.load_workbook, openpyxl.Workbook.save, os.replace

        def load_roi_cho(path, *a, **k):
            wb = goc_load(path, *a, **k)
            if dang_thu[0] and Path(str(path)).name == 'ra_soat.xlsx':
                try:
                    rao.wait()                                # cả hai đã nạp bảng cũ (hai tab cùng bấm Lưu)
                except threading.BrokenBarrierError:
                    pass
            return wb

        def save_giu_khoa(self, filename):                    # cặp ghi .tmp + os.replace của mỗi luồng chạy trọn — chỉ còn lỗi đọc-sửa-ghi
            khoa.acquire()
            try:
                goc_save(self, filename)
            except BaseException:
                khoa.release()
                raise

        def replace_tra_khoa(src, dst):
            try:
                goc_replace(src, dst)
            finally:
                if khoa.locked():
                    khoa.release()

        monkeypatch.setattr(openpyxl, 'load_workbook', load_roi_cho)
        monkeypatch.setattr(openpyxl.Workbook, 'save', save_giu_khoa)
        monkeypatch.setattr(os, 'replace', replace_tra_khoa)
        kq = _chay_song_song(lambda i: review.update_review(p, {f'HS{i + 1}#1': {'_trang_thai': review.STATUS_DA, '_ghi_chu': f'kiểm {i}'}}))
        dang_thu[0] = False
        assert all(k[0] == 'ok' for k in kq), kq              # cả hai đều 'Đã lưu'
        got = {r['_id']: r for r in review.read_review(p)}
        assert got['HS1#1']['_trang_thai'] == review.STATUS_DA and got['HS2#1']['_trang_thai'] == review.STATUS_DA, \
            f'mất sửa đổi của một người kiểm: {[(k, v["_trang_thai"]) for k, v in got.items()]}'

    def test_t1_308_update_review_cung_ten_tmp_mot_tab_FileNotFoundError(self, tmp_path, monkeypatch):
        """T1-308: update_review ghi ra tên tạm CỐ ĐỊNH ra_soat.tmp.xlsx rồi os.replace. Hai tab cùng ghi: bên ghi .tmp sau đè .tmp của
        bên trước, os.replace của bên replace sau ném FileNotFoundError. ĐÚNG: hai luồng cùng ghi không ném lỗi."""
        p = _bang_ra_soat(tmp_path)
        rao, khoa, khoa_replace = threading.Barrier(2, timeout=30), threading.Lock(), threading.Lock()
        goc_save, goc_replace = openpyxl.Workbook.save, os.replace

        def save_roi_cho(self, filename):
            with khoa:
                goc_save(self, filename)
            if Path(str(filename)).name == 'ra_soat.tmp.xlsx':
                rao.wait()                                    # cả hai đã ghi xong CÙNG MỘT file .tmp, giờ mới os.replace

        def replace_tuan_tu(src, dst):
            with khoa_replace:
                goc_replace(src, dst)
        monkeypatch.setattr(openpyxl.Workbook, 'save', save_roi_cho)
        monkeypatch.setattr(os, 'replace', replace_tuan_tu)
        kq = _chay_song_song(lambda i: review.update_review(p, {f'HS{i + 1}#1': {'_ghi_chu': f'kiểm {i}'}}))
        loi = [k[1] for k in kq if k[0] == 'loi']
        assert not loi, f'một tab vỡ: {[repr(e) for e in loi]}'

    # ---------------------------------------------------------------- mtime lúc nạp (trang truyền vào), kiểm trong khóa
    def test_t4_105_update_review_mtime_lech_thi_khong_ghi(self, tmp_path):
        """T4-105 (bổ sung): update_review(mtime=<mtime lúc trang nạp>) — bảng đã đổi (tab khác vừa lưu, Excel) thì ném BangDaDoi, không
        ghi, không để file tạm; mtime khớp thì ghi bình thường."""
        p = _bang_ra_soat(tmp_path)
        m0 = p.stat().st_mtime
        review.update_review(p, {'HS1#1': {'_ghi_chu': 'tab A'}}, mtime=m0)
        with pytest.raises(review.BangDaDoi):
            review.update_review(p, {'HS2#1': {'_ghi_chu': 'tab B'}}, mtime=m0)
        assert {r['_id']: r['_ghi_chu_kiem'] for r in review.read_review(p)} == {'HS1#1': 'tab A', 'HS2#1': ''}
        assert sorted(x.name for x in tmp_path.iterdir()) == ['ra_soat.xlsx']


# ======================================================================== từ test_rs_c2a_ra_soat_ocr.py
def _phien_gia(cfg, tt=None, ma_dot='dot1'):
    """Phiên Bước 4 giả: hai hồ sơ, ảnh trang PNG, tong_ket.json, ra_soat.xlsx với HS1#1 và HS2#1 đủ C/D/I/J. tt = {ID dòng: chuỗi ghi vào
    ô 'Trạng thái rà soát'} — gõ tay ngoài danh mục để thử."""
    b = cfg.thu_muc_dot(ma_dot)['DOT']
    for ma in ('HS1', 'HS2'):
        (b / 'ho_so' / ma).mkdir(parents=True)
    for name in ('HS1-GCN_p1.png', 'HS1-GT_p1.png', 'HS2-GCN_p1.png', 'HS2-GT_p1.png'):
        Image.new('RGB', (60, 40), 'white').save(b / 'ho_so' / name.split('-')[0] / name)
    (b / 'tong_ket.json').write_text('{}', encoding='utf-8')
    p = b / 'ra_soat.xlsx'
    review.write_review(p, [_row_rt('HS1#1', 'HS1', C='AB 1', D=date(2020, 1, 1), H='A', I='012345678901', J=date(1970, 1, 1), AA=10.0),
                            _row_rt('HS2#1', 'HS2', C='AB 2', D=date(2020, 1, 2), H='B', I='012345678902', J=date(1971, 1, 1), AA=20.0)],
                        [], {'HS1': (1, 1), 'HS2': (1, 1)})
    if tt:
        wb = openpyxl.load_workbook(p)
        ws = wb[review.SHEET]
        hm = {str(c.value): i for i, c in enumerate(ws[1], 1) if c.value}
        for r in range(2, ws.max_row + 1):
            _id = ws.cell(r, hm['ID dòng']).value
            if _id in tt:
                ws.cell(r, hm['Trạng thái rà soát']).value = tt[_id]
        wb.save(p)
    return p


def _loi(at):
    return ' | '.join(f'{getattr(e, "type", "")}: {e.value}' for e in at.exception)


# ---------------------------------------------------------------- T8-203: ra_soat.xlsx cụt (write_review ghi thẳng)
def _dong_b4(ma):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': f'{ma}#1', '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '', '_rel': 'Chủ trên GCN', '_so_trang': '1 / 0',
              '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}, 'H': 'A'})
    return r


def _phien_bang_cut(cfg, ma='dot1'):
    """Phiên có ho_so/HS1/HS1.json, manifest và ra_soat.xlsx bị cụt — như Bước 4 bị giết giữa wb.save."""
    td = cfg.thu_muc_dot(ma)
    (td['HO_SO'] / 'HS1').mkdir(parents=True)
    (td['HO_SO'] / 'HS1' / 'HS1.json').write_text(json.dumps({'ma_ho_so': 'HS1', 'documents': [], 'rows': [_dong_b4('HS1')], 'issues': []}),
                                                   encoding='utf-8')
    td['MANIFEST'].write_text('{"files": []}', encoding='utf-8')
    review.write_review(td['RA_SOAT'], [_dong_b4('HS1')], [], {'HS1': (1, 0)})
    nd = td['RA_SOAT'].read_bytes()
    td['RA_SOAT'].write_bytes(nd[: len(nd) // 2])
    return td


@CAN_APPTEST
class TestC2aRaSoatOcr:
    """Rà soát C2a — trang Rà soát OCR (ui/views/3_ra_soat_ocr.py, scripts/ocr/review.py) và khung Sẵn sàng? Bước 5 (ui/core/commands.py)
    không traceback, báo một câu có nguyên nhân + cách xử lý: form Thêm dòng tay chỉ bắt PermissionError (T1-205, T2-203, T2-307) và không có
    rào runner như nút Lưu (T1-207); kết nối kho cũ sau nạp lại code làm _phien_kho không pickle được TepKho (T2-202); lỗi kho lúc đọc bảng /
    ảnh nằm ngoài try (T2-209); bảng rà soát cụt (T8-203); cảnh báo 'ghi nhầm' của lớp bảng bị bỏ qua khi Thêm dòng (T1-202 — nút Lưu ở
    test_rs_ra_soat_ocr.py::TestC5aBangRaSoat); Sẵn sàng? Bước 5 đếm trạng thái gõ tay ngoài danh mục là đạt chuẩn (T2-206).
    Chép từ bộ test tái lập của đợt rà soát (test_rs_t1b_ra_soat_ocr.py, test_rs_t2b_trang_vo.py, test_rs_t2_thong_bao.py,
    test_rs_t8b_buoc4.py), giữ ID trong tên hàm. Chỉ dữ liệu giả, Drive giả + Sheets giả, không mạng."""

    giu_module_kho = test_rs_giao_dien.TestC2bKhoiDongLai.giu_module_kho
    kg = TestC5aBangRaSoat.kg

    @pytest.fixture
    def may(self, dia_ban_tam):
        """Chế độ máy: phiên p1 có ra_soat.xlsx (HS1#1, HS1#2, HS2#1)."""
        td = dia_ban_tam.thu_muc_dot('p1')
        td['DOT'].mkdir(parents=True, exist_ok=True)
        td['MANIFEST'].write_text('{"files": []}', encoding='utf-8')
        td['TONG_KET'].write_text('{}', encoding='utf-8')
        p = td['DOT'] / 'ra_soat.xlsx'
        review.write_review(p, _dong(), BO_QUA, SO_HS)
        return SimpleNamespace(cfg=dia_ban_tam, p=p, dot=td['DOT'])

    # ---------------------------------------------------------------- T1-205 / T2-203 / T2-307: Thêm dòng tay chỉ bắt PermissionError
    def test_t1_205_them_dong_tay_thieu_ma_ho_so_vo_trang_che_do_may(self, may):
        """T1-205: xóa ô 'Mã hồ sơ' rồi bấm 'Thêm dòng' → update_review ném ValueError('Dòng thêm tay phải có Mã hồ sơ'); form chỉ bắt
        PermissionError → traceback thô trên trang. ĐÚNG: st.error nêu thiếu Mã hồ sơ, không traceback, không ghi gì."""
        at = _run()
        n0 = len(review.read_review(may.p))
        _o(at, 'Mã hồ sơ', 'them_dong').set_value('')
        _o(at, COT_H, 'them_dong').set_value('Lê Văn Giả')
        _nut(at, 'Thêm dòng').click()
        at.run()
        assert not at.exception, [e.message for e in at.exception]
        assert any('Mã hồ sơ' in e.value for e in at.error)
        assert len(review.read_review(may.p)) == n0

    def test_t1_205b_them_dong_tay_loi_kho_vo_trang_che_do_kho(self, kg, monkeypatch):
        """T1-205b: chế độ kho, 'Thêm dòng' gặp KhoLoi (mất mạng, hết hạn đăng nhập) → không được bắt như nút Lưu → traceback.
        ĐÚNG: st.error 'Không lưu được lên kho: …', giữ form."""
        _bang(kg)
        at = _run()

        def hong(*a, **k):
            raise KhoLoi('Drive không phản hồi sau 8 lần thử')
        monkeypatch.setattr(review, 'sua_ra_soat_sheets', hong)
        _o(at, COT_H, 'them_dong').set_value('Lê Văn Giả')
        _nut(at, 'Thêm dòng').click()
        at.run()
        assert not at.exception, [e.message for e in at.exception]
        assert any('Không lưu được lên kho' in e.value for e in at.error)
        assert _o(at, COT_H, 'them_dong').value == 'Lê Văn Giả'

    def test_t2_203_ra_soat_them_dong_tay_ma_trong_traceback(self, dia_ban_tam):
        """T2-203: form 'Thêm dòng tay' chỉ bắt PermissionError. Người kiểm xóa ô 'Mã hồ sơ' rồi bấm Thêm dòng (hay Enter trong ô) →
        ValueError → traceback. ĐÚNG: st.error báo thiếu Mã hồ sơ, form giữ nguyên."""
        _phien_gia(dia_ban_tam)
        at = AppTest.from_file(str(TRANG), default_timeout=60)
        at.run()
        assert not at.exception, _loi(at)
        next(t for t in at.text_input if t.label == 'Mã hồ sơ').set_value('')
        next(b for b in at.button if b.label == 'Thêm dòng').click().run()
        assert not at.exception, _loi(at)
        assert any('Mã hồ sơ' in e.value for e in at.error), [e.value for e in at.error]

    def test_t2_203b_ra_soat_kho_them_dong_tay_loi_kho_traceback(self, kg, monkeypatch):
        """T2-203 (kho): cùng form 'Thêm dòng tay', lỗi kho khi ghi Sheet → KhoLoi không được bắt (form Lưu chính bắt) → traceback.
        ĐÚNG: st.error 'Không lưu được lên kho: …'."""
        _bang(kg)
        at = _run()

        def mat_mang(*a, **kw):
            raise KhoMatKetNoi('Mất mạng khi ghi Sheet')
        monkeypatch.setattr(review, 'sua_ra_soat_sheets', mat_mang)
        _o(at, COT_H, 'them_dong').set_value('Lê Văn Giả')       # dòng không tên / CCCD / ngày sinh bị từ chối trước khi ghi (T1-206)
        next(b for b in at.button if b.label == 'Thêm dòng').click().run()
        assert not at.exception, _loi(at)
        assert any('Không lưu được lên kho' in e.value for e in at.error), [e.value for e in at.error]

    def test_t2_307_them_dong_tay_thieu_ma_ho_so_vo_trang(self, dia_ban_tam):
        """T2-307: để trống 'Mã hồ sơ' thì review.update_review ném ValueError → traceback đỏ thay cho một câu báo. ĐÚNG: st.error về Mã hồ
        sơ, không có ngoại lệ chưa bắt."""
        td = dia_ban_tam.thu_muc_dot('dot1')
        b = td['DOT']
        (b / 'ho_so' / 'HS1').mkdir(parents=True)
        for name in ('HS1-GCN_p1.png', 'HS1-GT_p1.png'):
            Image.new('RGB', (60, 40), 'white').save(b / 'ho_so' / 'HS1' / name)
        (b / 'tong_ket.json').write_text('{}', encoding='utf-8')
        (b / 'ho_so' / 'HS1' / 'HS1.json').write_text(json.dumps({'documents': [
            {'file': 'HS1-GCN.pdf', 'pages': [{'page': 1, 'rotation': 0, 'text': 'GCN trang 1'}]},
            {'file': 'HS1-GT.pdf', 'pages': [{'page': 1, 'rotation': 0, 'text': 'thẻ'}]}]}), encoding='utf-8')
        r = {c: '' for c, _ in review.DATA_COLUMNS}
        r.update({'AY': 'Loại 4', '_id': 'HS1#1', '_ma_ho_so': 'HS1', '_file_gcn': 'HS1-GCN.pdf', '_file_gt': 'HS1-GT.pdf', '_rel': 'Chủ trên GCN',
                  '_so_trang': '1 / 1', '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {},
                  'C': 'AB 1', 'H': 'A', 'I': '012345678901', 'J': date(1970, 1, 1), 'AA': 10.0})
        review.write_review(b / 'ra_soat.xlsx', [r], [], {'HS1': (1, 1)})
        at = AppTest.from_file(str(TRANG), default_timeout=60)
        at.run()
        assert not at.exception, _loi(at)
        next(t for t in at.text_input if t.label == 'Mã hồ sơ').set_value('')       # người kiểm xóa mã rồi bấm Thêm dòng
        next(bt for bt in at.button if bt.label == 'Thêm dòng').click().run()
        assert not at.exception, [e.value for e in at.exception]
        assert any('Mã hồ sơ' in e.value for e in at.error), [e.value for e in at.error]

    # ---------------------------------------------------------------- T1-207: Thêm dòng không có rào runner như nút Lưu
    def test_t1_207_them_dong_tay_khong_chan_khi_runner_dang_chay_phien(self, may, monkeypatch):
        """T1-207: nút Lưu từ chối khi runner đang chạy Bước 4/5 trên phiên này ('Đang có việc chạy trên phiên này'), nút 'Thêm dòng' thì
        ghi luôn. ĐÚNG: cùng một rào cho hai nút."""
        from core.runner import get_runner       # đúng đối tượng trang dùng (sys.modules['core.runner']), như test_kiem_soat_rao_runner_*
        r = get_runner()
        monkeypatch.setattr(r, 'is_running', lambda: True)
        monkeypatch.setattr(r, 'status', lambda: {'running': True, 'label': 'Bước 5', 'argv': ['5_export_ocr_report.py', '--dot', 'p1'],
                                                  'elapsed': '', 'returncode': None, 'log_file': ''})
        at = _run()
        _o(at, COT_H, 'form_HS1#1').set_value('SUA')
        _nut(at, 'Lưu').click()
        at.run()
        assert any('Đang có việc chạy trên phiên này' in e.value for e in at.error)          # rào của nút Lưu (có sẵn)
        n0 = len(review.read_review(may.p))
        _o(at, COT_H, 'them_dong').set_value('Lê Văn Giả')
        _nut(at, 'Thêm dòng').click()
        at.run()
        assert not at.exception, [e.message for e in at.exception]
        assert len(review.read_review(may.p)) == n0 and any('Đang có việc chạy' in e.value for e in at.error), \
            f'Thêm dòng tay ghi {len(review.read_review(may.p)) - n0} dòng trong lúc Bước 5 đang chạy phiên p1; thông báo: {_thong_bao(at)}'

    # ---------------------------------------------------------------- T1-202 (phần trang, nhánh Thêm dòng): cảnh báo lớp bảng
    def test_t1_202_them_dong_tay_kho_hien_canh_bao_lop_bang_ben_qua_rerun(self, kg, monkeypatch):
        """T1-202 / RV-2 (nhánh Thêm dòng tay): kq.canh_bao của lớp bảng (dòng bị ghi nhầm vì có người dời dòng trên web lúc ghi…) phải hiện
        bằng st.warning sau st.rerun và còn ở lượt chạy lại kế tiếp — không chỉ toast 'Đã thêm dòng'."""
        _bang(kg)
        at = _run()
        goc = review.sua_ra_soat_sheets

        def co_canh_bao(*a, **kw):
            kq, n = goc(*a, **kw)
            kq.canh_bao.append('Dòng 3 của "Rà soát" đổi chỗ trong lúc ghi nên bị ghi nhầm — xem lịch sử phiên bản của Sheet')
            return kq, n
        monkeypatch.setattr(review, 'sua_ra_soat_sheets', co_canh_bao)
        _o(at, COT_H, 'them_dong').set_value('Lê Văn Giả')
        _nut(at, 'Thêm dòng').click()
        at.run()
        assert not at.exception, [e.message for e in at.exception]
        assert any('ghi nhầm' in w.value for w in at.warning), _thong_bao(at)
        at.run()                                                     # lượt bất kỳ sau đó: cảnh báo vẫn còn
        assert any('ghi nhầm' in w.value for w in at.warning), _thong_bao(at)

    # ---------------------------------------------------------------- T2-202: kết nối kho cũ sau nạp lại code + F5
    @pytest.mark.ma_nguon
    def test_t2_202_ra_soat_kho_ket_noi_cu_sau_nap_lai_lam_vo_trang(self, kg, monkeypatch, giu_module_kho):
        """T2-202: _ket_noi là st.cache_resource (ttl 1800) KHÔNG khóa theo lớp Kho đang nạp như 5_ban_do.py. Đã mở trang ở chế độ kho →
        sửa bất kỳ file .py cục bộ → F5: core/nap_lai gỡ gói kho khỏi sys.modules, app.py xóa cache_data (không xóa cache_resource) →
        _phien_kho chạy lại với Kho CŨ, trả TepKho của lớp cũ → st.cache_data pickle → PicklingError → trang vỡ. ĐÚNG: trang vẽ lại bình
        thường. (Khác bản hunter: kết nối giả dựng bằng lớp Kho / Bang đang nạp lúc gọi — như kho.mo_kho_bang thật sau khi nạp lại — và
        nạp lại bằng nap_lai.kiem_tra thật trên scripts/kho; bản hunter dựng bằng lớp cũ nên đỏ cả khi đã sửa.)"""
        _bang(kg)

        def mo_theo_lop_dang_nap():
            kk, bb = importlib.import_module('kho.kho'), importlib.import_module('kho.bang')
            k = kk.Kho(kg.mc.ket_noi(AN), kg.mc.goc, KHO, kk.NguoiLam(may='MAY01', email=AN, viec='ra_soat'), cho_chi_muc=0)
            return k, bb.Bang(kg.ms.ket_noi(AN), k.ai, KHO)
        monkeypatch.setattr(ra_soat, 'ket_noi_kho', mo_theo_lop_dang_nap)
        at = _run()
        _nap_lai_nhu_app(monkeypatch)
        at.run()
        assert not at.exception, _loi(at)
        assert _nut(at, 'Lưu').proto.form_id.startswith('form_')

    # ---------------------------------------------------------------- T2-209: lỗi kho lúc đọc bảng / ảnh nằm ngoài try
    def test_t2_209b_ra_soat_kho_loi_doc_bang_traceback(self, kg, monkeypatch):
        """T2-209: try/except KhoLoi chỉ bọc kết nối + liệt kê phiên; _rows_kho và _trang_kho đọc kho ngoài try → lỗi kho lúc đó (mất mạng,
        hết hạn đăng nhập) thành traceback. ĐÚNG: st.error 'Không đọc được kho Drive: …'."""
        _bang(kg)

        def mat_mang(*a, **kw):
            raise KhoMatKetNoi('Mất mạng khi đọc Sheet')
        monkeypatch.setattr(review, 'doc_ra_soat_sheets', mat_mang)
        at = AppTest.from_file(str(TRANG), default_timeout=60)
        at.run()
        assert not at.exception, _loi(at)
        assert any(e.value.startswith('Không đọc được kho Drive') for e in at.error), [e.value for e in at.error]

    def test_t2_209c_ra_soat_kho_loi_doc_anh_trang_traceback(self, kg, monkeypatch):
        """T2-209 (khối ảnh): _trang_kho (tìm ảnh trang trên kho) lỗi mạng khi chuyển dòng → traceback. ĐÚNG: st.error 'Không đọc được
        ảnh trang trên kho Drive: …'."""
        _bang(kg)

        def mat_mang(*a, **kw):
            raise KhoMatKetNoi('Mất mạng khi tìm ảnh trang')
        monkeypatch.setattr(ra_soat, 'trang_kho', mat_mang)
        at = AppTest.from_file(str(TRANG), default_timeout=60)
        at.run()
        assert not at.exception, _loi(at)
        assert any(e.value.startswith('Không đọc được ảnh trang trên kho Drive') for e in at.error), [e.value for e in at.error]

    def test_trang_ra_soat_bang_cut_khong_vo_trang(self, dia_ban_tam):
        """T8-203a: trang Rà soát OCR mở phiên có ra_soat.xlsx cụt. ĐÚNG: st.error 'Không đọc được bảng rà soát … chạy Bước 4
        --chi-tao-ra-soat' rồi dừng. Hiện: traceback zipfile.BadZipFile từ openpyxl (_rows → review.read_review)."""
        _phien_bang_cut(dia_ban_tam)
        at = AppTest.from_file(str(TRANG), default_timeout=60)
        at.run()
        assert not at.exception, [e.value for e in at.exception]
        assert any('bảng rà soát' in e.value and 'chi-tao-ra-soat' in e.value for e in at.error), [e.value for e in at.error]

    def test_buoc5_bang_cut_bao_ro_khong_traceback(self, dia_ban_tam, monkeypatch):
        """T8-203b: Bước 5 đọc ra_soat.xlsx cụt. ĐÚNG: SystemExit '✗ Không đọc được bảng rà soát …'. Hiện: traceback BadZipFile."""
        td = _phien_bang_cut(dia_ban_tam)
        td['TONG_KET'].write_text('{}', encoding='utf-8')
        b5 = load_script('5_export_ocr_report.py')
        monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dot', 'dot1', '--dia-ban', 't/p'])
        with pytest.raises(SystemExit, match='bảng rà soát'):
            b5.main()

    def test_t8_203_write_review_ghi_qua_file_tam(self, tmp_path, monkeypatch):
        """T8-203 (gốc): write_review ghi file tạm rồi os.replace như update_review — bị ngắt giữa lúc lưu thì ra_soat.xlsx cũ còn nguyên
        (hoặc chưa có), không có file đích cụt; file tạm không trùng mẫu 'ra_soat*.xlsx' của list_ra_soat."""
        p = tmp_path / 'ra_soat.xlsx'
        review.write_review(p, [_dong_b4('HS1')], [], {'HS1': (1, 0)})
        truoc = p.read_bytes()

        def ngat(self, ten):
            open(ten, 'wb').write(b'PK\x03\x04 cut')
            raise OSError('mất điện giữa lúc lưu (giả)')
        monkeypatch.setattr(openpyxl.Workbook, 'save', ngat)
        with pytest.raises(OSError):
            review.write_review(p, [_dong_b4('HS2')], [], {'HS2': (1, 0)})
        assert p.read_bytes() == truoc and sorted(x.name for x in tmp_path.iterdir()) == ['ra_soat.xlsx']

    # ---------------------------------------------------------------- T2-206: Sẵn sàng? Bước 5 đếm trạng thái lạ là đạt chuẩn
    def test_t2_206_readiness_buoc5_dem_trang_thai_la_la_dat_chuan(self, dia_ban_tam):
        """T2-206: dòng có 'Trạng thái rà soát' gõ tay 'đã kiểm' (ngoài danh mục), đủ C/D/I/J. ĐÚNG: dòng "Sẵn sàng?" Bước 5 đếm dòng đó là
        CHƯA đạt — Bước 5 coi mọi dòng != 'Đã kiểm' là chưa đạt và trang Rà soát coi trạng thái lạ là Chưa kiểm."""
        _phien_gia(dia_ban_tam, tt={'HS1#1': 'đã kiểm', 'HS2#1': review.STATUS_DA})
        ds = commands.readiness(5)
        dong = [(dat, m) for dat, m in ds if 'đạt chuẩn' in m]
        assert dong, ds
        dat, m = dong[0]
        assert not dat and '1 chưa đạt' in m, m

    def test_an_toan_t2_201_ra_soat_trang_thai_ngoai_danh_muc_khong_vo_trang(self, dia_ban_tam):
        """Control T2-201 (trang Rà soát coi trạng thái lạ là Chưa kiểm — cùng quy tắc T2-206 đòi ở Sẵn sàng?): ô gõ tay 'đã kiểm' → trang
        vẫn vẽ, radio là Chưa kiểm."""
        _phien_gia(dia_ban_tam, tt={'HS1#1': 'đã kiểm'})
        at = AppTest.from_file(str(TRANG), default_timeout=60)
        at.run()
        assert not at.exception, _loi(at)
        at.multiselect(key='ra_soat_f_status').set_value([]).run()
        assert not at.exception, _loi(at)
        next(sb for sb in at.selectbox if sb.label == 'Hồ sơ').select_index(0).run()
        assert not at.exception, _loi(at)
        assert next(r for r in at.radio if r.label == 'Trạng thái rà soát').value == review.STATUS_CHUA


# ======================================================================== từ test_rs_c4a_ra_soat_so.py
NUT_DOC_LAI = '↻ Đọc lại'


@CAN_APPTEST
class TestC4aRaSoatSo:
    """Rà soát C4a — trang Rà soát OCR (ui/views/3_ra_soat_ocr.py) và Sổ theo dõi (ui/views/4_so_theo_doi.py): form Thêm dòng tay nhận Enter
    và không kiểm ô trống (T1-206); nút 'Lưu và sang dòng kế' bị cắt ở 1366×768 (T6-108); bộ lọc Trạng thái bỏ hết hiện chữ Anh 'Choose
    options' (T2-309); nút làm mới mỗi trang một tên, câu báo nhắc nút không tồn tại (T6-103, T2-310); chú thích Sổ theo dõi nói 'cột xanh /
    cột vàng' trong khi bảng trên trang không tô màu (T6-204). Chép / viết lại từ bộ test tái lập của đợt rà soát (test_rs_t1b_ra_soat_ocr.py)
    và ảnh T6a, giữ ID trong tên hàm. Chỉ dữ liệu giả."""

    @pytest.fixture
    def may(self, dia_ban_tam):
        """Chế độ máy: phiên p1 có ra_soat.xlsx (HS1#1, HS1#2, HS2#1)."""
        td = dia_ban_tam.thu_muc_dot('p1')
        td['DOT'].mkdir(parents=True, exist_ok=True)
        td['MANIFEST'].write_text('{"files": []}', encoding='utf-8')
        td['TONG_KET'].write_text('{}', encoding='utf-8')
        p = td['DOT'] / 'ra_soat.xlsx'
        review.write_review(p, _dong(), BO_QUA, SO_HS)
        return SimpleNamespace(cfg=dia_ban_tam, p=p, dot=td['DOT'])

    # ---------------------------------------------------------------- T1-206: Thêm dòng tay
    def test_t1_206_them_dong_tay_khong_nhan_enter_va_tu_choi_dong_trong(self, may):
        """T1-206: form 'Thêm dòng tay' để enter_to_submit mặc định — Enter trong ô Mã hồ sơ (điền sẵn) hay ô Họ tên là bấm 'Thêm dòng'; không
        kiểm ô trống nên thêm '<mã>#tay1' không tên / CCCD / ngày sinh, trạng thái 'Đã kiểm' (mặc định dòng tay), ẩn khỏi bộ lọc 'Chưa kiểm'
        và vào thẳng báo cáo Bước 5. ĐÚNG: Enter không thêm dòng; H, I, J đều trống thì báo lỗi, không ghi."""
        at = _run()
        assert _forms(at)['them_dong'] is False                                 # Enter trong ô không bấm Thêm dòng
        n0 = len(review.read_review(may.p))
        _nut(at, 'Thêm dòng').click()                                           # không gõ gì
        at.run()
        assert not at.exception, [e.message for e in at.exception]
        rows = review.read_review(may.p)
        out, _, _ = load_script('5_export_ocr_report.py').merge_review(_dong(), rows)
        assert len(rows) == n0 and not [r for r in out if r['_id'] == 'HS1#tay1'], 'dòng tay trống vẫn được thêm và vào báo cáo Bước 5'
        assert any(e.value.startswith('Không thêm được dòng: chưa có Họ tên, Số định danh hay Ngày sinh') for e in at.error), \
            [e.value for e in at.error]

    def test_t1_206_control_co_ho_ten_thi_them_duoc(self, may):
        """Rào chắn: có Họ tên thì vẫn thêm dòng như trước (trạng thái mặc định của dòng tay giữ là 'Đã kiểm' — chủ ý, HUONG_DAN)."""
        at = _run()
        _o(at, COT_H, 'them_dong').set_value('Lê Văn Giả')
        _nut(at, 'Thêm dòng').click()
        at.run()
        assert not at.exception, [e.message for e in at.exception]
        them = [r for r in review.read_review(may.p) if r['_id'] == 'HS1#tay1']
        assert them and them[0]['H'] == 'Lê Văn Giả' and them[0]['_trang_thai'] == review.STATUS_DA

    # ---------------------------------------------------------------- 02/11/2026: ➕ thêm dòng chép, ô ngày dạng chữ
    def test_nut_them_dong_chep_dong_dang_xem_va_chuyen_sang(self, may):
        """➕ Thêm dòng chép (trong form): thêm '<mã>#tay1' chép đủ mọi ô đang hiện trên form — kể cả ô vừa gõ chưa Lưu (cũng được lưu
        vào dòng đang xem) — cùng ảnh hồ sơ, Chưa kiểm, rồi form chuyển sang dòng mới và khung ảnh vẫn có trang."""
        at = _run()
        _o(at, review.data_header('T', 'Số tờ ghi trên GCN'), 'form_HS1#1').set_value('74')
        _o(at, review.data_header('U', 'Số thửa ghi trên GCN'), 'form_HS1#1').set_value('18')
        _nut(at, '➕ Thêm dòng chép').click()
        at.run()
        assert not at.exception, [e.message for e in at.exception]
        rows = {r['_id']: r for r in review.read_review(may.p, full=True)}
        moi, goc = rows.get('HS1#tay1'), rows['HS1#1']
        assert (goc['T'], goc['U']) == ('74', '18')
        assert moi and moi['_trang_thai'] == review.STATUS_CHUA and moi['_ghi_chu_kiem'] == 'Chép từ dòng HS1#1'
        assert all(moi[c] == goc[c] for c, _ in review.DATA_COLUMNS), {c: (moi[c], goc[c]) for c, _ in review.DATA_COLUMNS if moi[c] != goc[c]}
        assert (moi['_file_gcn'], moi['_file_gt']) == (goc['_file_gcn'], goc['_file_gt']) != ('', '')
        assert _forms(at).get('form_HS1#tay1') is not None, list(_forms(at))          # form đang hiện là dòng mới

    def test_o_ngay_la_o_chu_dan_duoc_moi_nam_va_bao_sai(self, may):
        """J · Ngày sinh / D · Ngày cấp GCN là ô chữ: dán '2/11/1935' lưu được ngày 1935 (date_input cũ chỉ ±10 năm); ô sai thì không
        ghi gì và báo câu có cách sửa."""
        at = _run()
        cot_j = review.data_header('J', 'Ngày sinh')
        assert _o(at, cot_j, 'form_HS1#1').value == '02/11/1974'
        _o(at, cot_j, 'form_HS1#1').set_value('2/11/1935')
        _nut(at, 'Lưu').click()
        at.run()
        assert not at.exception, [e.message for e in at.exception]
        assert next(r for r in review.read_review(may.p) if r['_id'] == 'HS1#1')['J'] == date(1935, 11, 2)
        at = _run()
        mtime = may.p.stat().st_mtime
        _o(at, cot_j, 'form_HS1#1').set_value('31/02/1980')
        _nut(at, 'Lưu').click()
        at.run()
        assert may.p.stat().st_mtime == mtime and any('ô ngày sai' in e.value for e in at.error), _thong_bao(at)

    def test_o_loai_dat_chon_hoac_go_va_chip_van_de_mot_hang(self, may):
        """Z / AE · Loại đất là ô chọn mã (phổ biến ODT, ONT, LUK, LUC, RSX trước, rồi mã khác của file mẫu — 02/11/2026) cho gõ mã khác
        (accept_new_options — AppTest chỉ chọn được mục có sẵn; gõ mã mới → chữ hoa: test_ra_soat_core.test_chuan_loai_dat); chọn rồi Lưu
        ghi vào bảng. Trạng thái rà soát và Ghi chú người kiểm sau các ô dữ liệu. Chip vấn đề nằm trong <details> (một hàng, nhãn
        'N vấn đề' bấm mở hết — 03/11/2026)."""
        at = _run()
        o = next(w for w in at.selectbox if w.label.split(' 🟨')[0] == review.data_header('Z', 'Loại đất 1')
                 and w.proto.form_id == 'form_HS1#1')
        assert list(o.options)[:6] == ['', 'ODT', 'ONT', 'LUK', 'LUC', 'RSX'] and 'TMD' in o.options and o.proto.accept_new_options
        assert not [w for w in at.text_input if w.label.startswith(('Z ·', 'AE ·'))]
        form = next(n for n in at.main if getattr(n, 'type', '') == 'form' and n.proto.form.form_id == 'form_HS1#1')
        loai = [type(w).__name__ + ':' + getattr(w, 'label', '').split(' 🟨')[0] for w in form]
        vt = lambda nhan: next(i for i, x in enumerate(loai) if x.endswith(':' + nhan))  # noqa: E731
        assert vt('Trạng thái rà soát') > vt(review.data_header('AG', 'Nguồn gốc 2')) and vt('Ghi chú người kiểm') > vt('Trạng thái rà soát'), loai
        chip = next(m.value for m in at.markdown if m.value.startswith('<details class="vd-chips">'))
        assert '<b>1 vấn đề</b><span>Cột D trống</span>' in chip
        o.set_value('TMD')
        _nut(at, 'Lưu').click()
        at.run()
        assert not at.exception, [e.message for e in at.exception]
        assert next(r for r in review.read_review(may.p) if r['_id'] == 'HS1#1')['Z'] == 'TMD'

    def test_loai_dat_dien_tich_nguon_goc_mot_hang(self, may):
        """03/11/2026: Z · Loại đất 1 / AA · Diện tích 1 / AB · Nguồn gốc 1 chung một hàng ngang trên form, AE / AF / AG một hàng; T / U /
        V / W một hàng (bố cục ra_soat.hang_form — test_ra_soat_core.test_hang_form_phan_dat_ba_o_mot_hang)."""
        at = _run()
        form = next(n for n in at.main if getattr(n, 'type', '') == 'form' and n.proto.form.form_id == 'form_HS1#1')
        hd = dict(review.DATA_COLUMNS)

        def nhan_trong(khoi):
            return {getattr(w, 'label', '').split(' 🟨')[0] for w in khoi}

        hang_ngang = [nhan_trong(k) for k in form.children.values() if getattr(k, 'type', '') == 'flex_container'
                      or type(k).__name__ == 'Block']
        for bo in (('Z', 'AA', 'AB'), ('AE', 'AF', 'AG'), ('T', 'U', 'V', 'W')):
            can = {review.data_header(c, hd[c]) for c in bo}
            assert any(can <= h for h in hang_ngang), (bo, hang_ngang)

    def test_hang_nut_bieu_tuong_ben_phai(self, may):
        """03/11/2026 (người dùng yêu cầu): hàng dưới ô chọn = thống kê + tiêu đề dòng, rồi bên phải các nút chỉ có biểu tượng theo thứ tự
        Bộ lọc → 🗑 xóa dòng → ↻ Đọc lại → ⇄ đổi bên → ? hướng dẫn (trước nút chữ ở hai đầu hàng, 🗑 cuối hàng ô chọn); tên ở tooltip,
        nội dung popover giữ nguyên. Không còn nút '⛶ Mở rộng' dưới khung ảnh (Mở rộng vào thanh công cụ khung ảnh)."""
        from test_rs_giao_dien import _khoi
        at = _run()
        loc = next(p for p in _khoi(at.main, 'popover') if p.proto.popover.icon == ':material/filter_alt:')

        def tim_cha(node):
            for c in getattr(node, 'children', {}).values():
                if loc in getattr(c, 'children', {}).values():
                    return c
                if (k := tim_cha(c)) is not None:
                    return k
        hang = list(tim_cha(at.main).children.values())

        def ten(n):
            p = n.proto
            if type(p).__name__ == 'Block':
                return p.popover.icon if p.WhichOneof('type') == 'popover' else 'khoi'
            return p.icon if type(p).__name__ == 'Button' else type(p).__name__
        assert [ten(n) for n in hang] == ['khoi', ':material/filter_alt:', ':material/delete:', ':material/refresh:',
                                          ':material/swap_horiz:', ':material/help:']
        assert loc.proto.popover.help == 'Bộ lọc' and loc.proto.popover.label == ''
        doi = at.button(key='rs_doi_ben')
        assert doi.label == '' and 'Đổi bên' in doi.proto.help
        assert not [b for b in at.button if b.label in ('↻ Đọc lại', 'Bộ lọc', '🗑', '?', '⛶ Mở rộng')]
        assert next(b for b in at.button if b.label == 'Xóa dòng này')                    # popover 🗑 vẫn vẽ nút xác nhận
        # thanh trạng thái thẳng hàng với nút: bỏ lề âm của khối markdown, ẩn ô script (cao 0 nhưng thêm khoảng cách), cao 40 px như nút
        css = next(m.value for m in at.markdown if m.value.startswith('<style>'))
        assert '[data-testid="stMarkdownContainer"]:has(.rs-tt) { margin-bottom: 0; }' in css and 'min-height: 40px' in css
        assert '[data-testid="stElementContainer"]:has(> [data-testid="stHtml"] > script) { display: none; }' in css

    def test_bo_cuc_keo_khe_va_doi_ben(self, may):
        """03/11/2026: trang chèn st.html(BO_CUC_JS, unsafe_allow_javascript=True) — kéo khe giữa cột form và cột ảnh đổi độ rộng (biến
        --rs-trai 25–70 %, nhớ localStorage, nhấp đúp về mặc định, lúc kéo tắt chuột của iframe; đang đổi bên thì tính từ mép phải);
        nút ⇄ (key rs_doi_ben) đổi bên bằng lớp html.rs-doi (CSS row-reverse), chặn cú bấm trước React, nhớ localStorage."""
        sys.path.insert(0, str(ROOT / 'ui'))
        from core import ra_soat
        at = _run()
        h = [e.proto for e in at.get('html') if 'gtdd_rs_trai' in e.proto.body]
        assert len(h) == 1 and h[0].unsafe_allow_javascript and h[0].body == ra_soat.BO_CUC_JS
        css = next(m.value for m in at.markdown if m.value.startswith('<style>'))
        assert 'var(--rs-trai, calc(40% - .5rem))' in css and 'html.rs-keo iframe { pointer-events: none; }' in css
        assert 'flex-direction: row-reverse' in css and 'right: auto; left: calc(-.5rem - 2px)' in css
        js = ra_soat.BO_CUC_JS
        assert 'Math.min(70,Math.max(25' in js and 'localStorage.setItem(K' in js and "'dblclick'" in js and 'window.__gtddBoCuc' in js
        assert "closest('.st-key-rs_doi_ben button')" in js and 'e.stopPropagation()' in js and "localStorage.setItem(KD" in js
        assert 'doi?b.right-ev.clientX' in js

    def test_gioi_tinh_radio_nam_nu_giu_gia_tri_la(self, may):
        """03/11/2026: K · Giới tính là radio Nam / Nữ. Giá trị viết khác kiểu ('nữ') chọn sẵn đúng ô; giá trị lạ ('Khác') thì chưa chọn và
        Lưu không xóa; chọn Nam rồi Lưu ghi 'Nam'."""
        review.update_review(may.p, {'HS1#1': {'K': 'nữ'}, 'HS2#1': {'K': 'Khác'}})
        at = _run()
        k = lambda: next(r for r in at.radio if r.label.split(' 🟨')[0] == review.data_header('K', 'Giới tính'))     # noqa: E731
        assert list(k().options) == ['Nam', 'Nữ'] and k().value == 'Nữ' and k().proto.form_id == 'form_HS1#1'
        assert not [w for w in at.text_input if w.label.startswith('K ·')]
        k().set_value('Nam')
        _nut(at, 'Lưu và sang dòng kế').click()
        at.run()
        assert not at.exception, [e.message for e in at.exception]
        assert next(r for r in review.read_review(may.p) if r['_id'] == 'HS1#1')['K'] == 'Nam'
        next(sb for sb in at.selectbox if sb.label == 'Hồ sơ').select_index(1).run()      # sang HS2#1
        assert k().proto.form_id == 'form_HS2#1'
        assert k().value is None
        _o(at, COT_H, 'form_HS2#1').set_value('TRAN THI GIA 2')
        _nut(at, 'Lưu').click()
        at.run()
        assert next(r for r in review.read_review(may.p) if r['_id'] == 'HS2#1')['K'] == 'Khác'

    # ---------------------------------------------------------------- T6-108: nút lưu ở 1366×768
    def test_t6_108_nut_form_chi_bieu_tuong_khong_cat_chu(self, may):
        """T6-108 (đo ở 1366×768: nhãn 'Lưu và sang dòng kế' bị cắt thành 'Lưu và s…'). 03/11/2026 (người dùng yêu cầu form đỡ phải cuộn,
        nút chỉ biểu tượng): ba nút submit của form không còn chữ để cắt — 💾 Lưu (primary, Ctrl+Enter), → Lưu và sang dòng kế
        (Ctrl+Shift+Enter), ＋ Thêm dòng chép — tên + phím tắt ở tooltip, chung một hàng với ô ghi chú (nhãn thành placeholder); radio trạng
        thái ẩn nhãn. Gợi ý phím tắt trong nút ẩn bằng CSS."""
        at = _run()
        nut = {k: at.button(key=k).proto for k in ('rs_luu', 'rs_luu_ke', 'rs_chep')}
        assert all(p.label == '' and p.form_id == 'form_HS1#1' for p in nut.values())
        assert [nut[k].icon for k in ('rs_luu', 'rs_luu_ke', 'rs_chep')] == [':material/save:', ':material/arrow_forward:', ':material/add:']
        assert nut['rs_luu'].type == 'primary' and nut['rs_luu'].shortcut == 'ctrl+enter' and nut['rs_luu_ke'].shortcut == 'ctrl+shift+enter'
        assert nut['rs_luu'].help.startswith('Lưu (') and nut['rs_luu_ke'].help.startswith('Lưu và sang dòng kế (')
        assert nut['rs_chep'].help.startswith('Thêm dòng chép: ')
        gc = next(t for t in at.text_input if t.label == 'Ghi chú người kiểm')
        assert gc.proto.placeholder == 'Ghi chú người kiểm' and gc.proto.label_visibility.value == 2         # COLLAPSED
        assert _radio(at, 'form_HS1#1').proto.label_visibility.value == 2
        css = next(m.value for m in at.markdown if m.value.startswith('<style>'))
        assert '[data-testid^="stBaseButton"] kbd { display: none; }' in css

    # ---------------------------------------------------------------- T2-309: chữ Anh cố định của Streamlit
    def test_t2_309_bo_loc_trang_thai_co_placeholder_tieng_viet(self, may):
        """T2-309: bỏ hết lựa chọn ở bộ lọc Trạng thái thì multiselect hiện chữ Anh 'Choose options'. ĐÚNG: placeholder tiếng Việt."""
        at = _run()
        assert at.multiselect(key='ra_soat_f_status').proto.placeholder == 'Chọn trạng thái'

    def test_t2_309_o_tai_file_len_co_help_tieng_viet(self, dia_ban_tam):
        """T2-309: ô tải file của Streamlit chỉ có chữ Anh cố định ('Drag and drop files here', nút 'Upload', '… per file'). ĐÚNG: ô có
        help tiếng Việt nói cách dùng (kéo thả hoặc bấm Upload)."""
        at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '7_bao_cao_ngay.py'), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        h = at.get('file_uploader')[0].proto.help
        assert 'Kéo thả' in h and 'Upload' in h, h

    # ---------------------------------------------------------------- T6-103 / T2-310: nút đọc lại và câu nhắc nút
    def test_t6_103_ra_soat_nut_doc_lai(self, may):
        """T6-103: nút đọc lại của Rà soát OCR tên 'Làm mới', Sổ theo dõi 'Làm mới từ file', trang khác '↻ Đọc lại'… ĐÚNG: '↻ Đọc lại'.
        03/11/2026 (người dùng yêu cầu nút chỉ có biểu tượng): Rà soát OCR là nút biểu tượng mũi tên vòng (↻), tooltip 'Đọc lại …' —
        câu nhắc 'bấm ↻ Đọc lại' vẫn khớp."""
        at = _run()
        nut = at.button(key='rs_doc_lai')
        assert nut.label == '' and nut.proto.icon == ':material/refresh:' and nut.proto.help.startswith('Đọc lại bảng')
        assert not any(b.label.startswith('Làm mới') for b in at.button)
        _o(at, COT_H, 'form_HS1#1').set_value('SỬA')                 # bảng bị sửa ngoài sau khi nạp → câu nhắc đúng nhãn nút
        import os
        st_ = may.p.stat()
        os.utime(may.p, (st_.st_atime, st_.st_mtime + 5))
        _nut(at, 'Lưu').click()
        at.run()
        assert any(e.value == 'Bảng đã bị sửa ngoài (Excel?) sau khi nạp — bấm ↻ Đọc lại.' for e in at.error), [e.value for e in at.error]
        nut.click()
        at.run()
        assert not at.exception, at.exception

    def test_t6_103_so_theo_doi_nut_doc_lai(self, dia_ban_tam):
        """T6-103 / T2-310: Sổ theo dõi 'Làm mới từ file' trong khi câu báo nhắc 'bấm Làm mới'. ĐÚNG: nút '↻ Đọc lại', câu nhắc đúng nhãn."""
        _so_may(dia_ban_tam, '1_1', '1_2')
        at = _mo_so()
        assert NUT_DOC_LAI in [b.label for b in at.button] and not any(b.label.startswith('Làm mới') for b in at.button)

    @pytest.mark.ma_nguon
    def test_t2_310_cau_nhac_nut_dung_nhan_that(self):
        """T2-310: câu báo ở Rà soát OCR / Sổ theo dõi (và lớp ui/core của hai trang) nhắc nút 'Làm mới' / 'Làm mới từ file' không còn trên
        trang. ĐÚNG: không còn chữ 'Làm mới' — câu nhắc nút đọc lại dùng đúng nhãn '↻ Đọc lại'."""
        for f in ('ui/views/3_ra_soat_ocr.py', 'ui/views/4_so_theo_doi.py', 'ui/core/tracker_io.py', 'ui/core/ra_soat.py'):
            nd = (ROOT / f).read_text(encoding='utf-8')
            assert 'Làm mới' not in nd, f
            if f == 'ui/views/3_ra_soat_ocr.py':          # nút biểu tượng ↻ (03/11/2026), tên ở tooltip
                assert "icon=':material/refresh:', key='rs_doc_lai'" in nd and "help='Đọc lại bảng '" in nd, f
            elif f.startswith('ui/views'):
                assert f"'{NUT_DOC_LAI}'" in nd, f

    # ---------------------------------------------------------------- T6-204: chú thích Sổ theo dõi
    def test_t6_204_chu_thich_so_khong_noi_mau_tren_trang(self, dia_ban_tam):
        """T6-204: chú thích trên bảng ghi 'cột xanh từ Bước 1 (khóa), cột vàng sửa được' nhưng data_editor không tô màu cột nào (màu chỉ có
        trong file Excel). ĐÚNG: nói cột nào khóa / sửa được, màu là của file Excel."""
        _so_may(dia_ban_tam, '1_1')
        at = _mo_so()
        cap = next(c.value for c in at.caption if 'thửa' in c.value)
        assert 'cột xanh' not in cap and 'cột vàng' not in cap, cap
        assert 'khóa' in cap and 'trong file Excel' in cap, cap

    # ---------------------------------------------------------------- tài liệu đi cùng nhãn mới
    def test_t6_103_hai_ban_huong_dan_cung_nhan_nut_moi(self):
        """Đổi nhãn nút thì sửa mọi chỗ tài liệu nhắc nhãn cũ: HUONG_DAN_SU_DUNG.md và trang Hướng dẫn trong app (ui/core/huong_dan.py) cùng
        nêu '↻ Đọc lại', '⏹ Dừng' + 'Xác nhận dừng', 'Mở bản xem (Sheet)', chữ Anh cố định của Streamlit (T2-309) và câu Thêm dòng tay mới
        (T1-206); không còn 'Làm mới', '■ Dừng', '**Bản xem (Sheet)**'."""
        from core import huong_dan
        md = (ROOT / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
        for ten, nd in (('HUONG_DAN_SU_DUNG.md', md), ('ui/core/huong_dan.py', huong_dan.noi_dung('t/p'))):
            for y in ('↻ Đọc lại', '⏹ Dừng', 'Xác nhận dừng', 'Mở bản xem (Sheet)', 'Drag and drop files here',
                      'Không thêm được dòng: chưa có Họ tên, Số định danh hay Ngày sinh'):
                assert y in nd, (ten, y)
            for cu in ('Làm mới', '■ Dừng', '**Bản xem (Sheet)**'):
                assert cu not in nd, (ten, cu)


# ======================================================================== từ test_rs_c1_rv.py (phần A: test_rv_1_, test_rv_3_…)
@CAN_APPTEST
class TestC1Rv:
    """Rà soát C1 — các phát hiện của reviewer độc lập trên nhánh C1 (RV-1…RV-5), giữ ID trong tên hàm. Chép và siết từ bộ kiểm của
    reviewer (rv_c1_fac8/tests/test_rv_kiem_c1.py): RV-1 đổi 'Bảng rà soát' sang bảng có cùng ID dòng, RV-2 thẻ thửa trang Bản đồ khi tab
    / máy khác vừa lưu, RV-3 ghi chú bị trùng kèm 'Đã kiểm', RV-4 Sổ theo dõi đổi tập dòng cùng lượt với ô vừa sửa, RV-5 đệm còn thửa đã
    bị xóa khỏi sổ. Chỉ dữ liệu giả, Drive giả + Sheets giả."""

    kg = TestC1aRaSoatOcr.kg

    # ================================================================ RV-1: đổi bảng rà soát có dòng cùng ID
    @pytest.fixture
    def hai_bang(self, dia_ban_tam):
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

    def test_rv_1_doi_bang_cung_id_dong_form_hien_gia_tri_bang_moi_va_luu_khong_ghi_gia_tri_bang_cu(self, hai_bang):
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
    def test_rv_3_ghi_chu_bi_trung_kem_da_kiem_thi_trang_thai_chua_doi(self, kg):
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

    def test_rv_3_doi_chung_chi_ghi_chu_kem_da_kiem_khong_trung_thi_ghi_ca_hai(self, kg):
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
