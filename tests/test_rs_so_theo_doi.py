"""Rà soát — trang Sổ theo dõi và sổ THEO_DOI_GCN.xlsx: ô đã sửa chưa lưu, ghi nguyên tử, không đè nhau, báo lỗi không traceback.

Gộp ngày 02/11/2026 từ 5 file test_rs_c* theo chủ đề; mỗi lớp Test<Nguồn> là một file cũ, giữ nguyên
test, docstring và mốc ngày của file đó (docstring của lớp = docstring của file cũ). Nguồn theo thứ tự:
- test_rs_c1a_so_theo_doi.py
- test_rs_c1b_so_theo_doi.py
- test_rs_c2a_so_theo_doi.py
- test_rs_c1_rv.py (phần C)
- test_rs_c6_sau_review.py (phần SO)"""

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import config
import openpyxl
import pandas as pd
import pytest
import streamlit as st
from kho.loi import KhoMatKetNoi
from streamlit.proto.WidgetStates_pb2 import WidgetStates

from conftest import load_script, ROOT
from test_rs_giao_dien import _cac_muc, _nap_lai_nhu_app
from test_so_theo_doi_kho import BINH, nguon, SO
import test_rs_giao_dien
import test_so_theo_doi_kho

sys.path.insert(0, str(ROOT / 'ui'))

from core import paths, tracker_io  # noqa: E402
from core.runner import get_runner  # noqa: E402

try:
    from streamlit.testing.v1 import AppTest  # noqa: E402
except ImportError:      # thiếu streamlit.testing: chỉ bỏ qua các lớp cần AppTest (trước 02/11/2026 là importorskip cả file)
    AppTest = None
CAN_APPTEST = pytest.mark.skipif(AppTest is None, reason='cần streamlit.testing.v1')


# ======================================================================== từ test_rs_c1a_so_theo_doi.py
T = tracker_io.T
PAGE = ROOT / 'ui' / 'views' / '4_so_theo_doi.py'


# ---------------------------------------------------------------- tiện ích
def _so_may(cfg, *ma):
    """Sổ theo dõi xlsx trên máy (chế độ local) tại THEO_DOI_PATH của địa bàn tạm, các thửa `ma` (TDP 'X')."""
    df, cf, _, _ = T.merge(nguon(*[(m, 'X') for m in ma]), None)
    cfg.THEO_DOI_DIR.mkdir(parents=True, exist_ok=True)
    T.write_tracker(df, cf, cfg.THEO_DOI_PATH)
    return cfg.THEO_DOI_PATH


def _mo_trang():
    at = AppTest.from_file(str(PAGE), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def _editor_id(at):
    """id phần tử của st.data_editor (phần tử dataframe duy nhất trên trang)."""
    assert len(at.dataframe) == 1
    return at.dataframe[0].proto.id


def _sua_o(at, edited_rows):
    """Giả lập người dùng sửa ô trên data_editor: gửi WidgetStates như trình duyệt (edited_rows: {vị trí dòng: {cột: giá trị}})."""
    ws = WidgetStates()
    w = ws.widgets.add()
    w.id = _editor_id(at)
    w.string_value = json.dumps({'edited_rows': edited_rows, 'added_rows': [], 'deleted_rows': []})
    at._run(ws)
    assert not at.exception, at.exception
    return at


def _co_chua_luu(at):
    return any('thay đổi chưa lưu' in i.value for i in at.info)


def _nut(at, nhan):
    return next(b for b in at.button if b.label == nhan)


# ---------------------------------------------------------------- T1-107: chế độ kho, phiên bản Sheet trong key
def _mo_trang_kho(kg, monkeypatch):
    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setattr(tracker_io, 'ket_noi_kho', lambda: kg.mo(viec='so_theo_doi'))
    st.cache_resource.clear()
    st.cache_data.clear()
    at = AppTest.from_file(str(PAGE), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


@CAN_APPTEST
class TestC1aSoTheoDoi:
    """Rà soát C1a — Sổ theo dõi: ô vàng đã sửa chưa lưu không mất khi gõ ô Tìm / đổi lọc / đổi trang (T1-101), khi sổ bị ghi ngoài trên
    máy (T1-102) hay phiên bản Google Sheet trên kho đổi (T1-107). Chép từ bộ test tái lập của đợt rà soát (test_rs_t1a_so_theo_doi.py),
    giữ ID trong tên hàm; `test_kiem_soat_*` là rào chắn có sẵn (xanh trước và sau khi sửa).

    Sửa ô trên st.data_editor trong AppTest (1.66.1 không có accessor data_editor): gửi WidgetStates với id phần tử của editor
    (proto.id) và giá trị JSON đúng định dạng DataEditorSerde — chính là gói trình duyệt gửi khi người dùng sửa một ô.
    """

    kg = staticmethod(test_so_theo_doi_kho.kg)

    # ---------------------------------------------------------------- đệm sửa (thuần Python)
    def test_t1_101_gop_sua_giu_gia_tri_luc_bat_dau_sua_bo_o_tra_ve_cu_va_doi_ngoai(self):
        """tracker_io.gop_sua: ô sửa lần đầu nhớ giá trị đang có trong sổ; sửa tiếp ô đó giữ giá trị lúc bắt đầu; sửa trả về đúng giá trị
        trong sổ thì bỏ khỏi đệm. doi_ngoai: sổ nạp lại có ô đang sửa đổi khác giá trị lúc bắt đầu → báo đúng ô đó."""
        rows = [{'Mã tờ-thửa': '1_1', 'Ghi chú': '', 'Lý do chưa thu': '1'}, {'Mã tờ-thửa': '1_2', 'Ghi chú': 'cũ', 'Lý do chưa thu': ''}]
        sua = {}
        hien = [dict(r) for r in rows]
        tracker_io.gop_sua(sua, rows, hien, [{**hien[0], 'Ghi chú': 'a'}, {**hien[1], 'Ghi chú': 'b'}])
        assert sua == {'1_1': {'Ghi chú': ('', 'a')}, '1_2': {'Ghi chú': ('cũ', 'b')}}
        hien = [{**hien[0], 'Ghi chú': 'a'}, {**hien[1], 'Ghi chú': 'b'}]
        tracker_io.gop_sua(sua, rows, hien, [{**hien[0], 'Ghi chú': 'a2', 'Lý do chưa thu': '2'}, {**hien[1], 'Ghi chú': 'cũ'}])
        assert sua == {'1_1': {'Ghi chú': ('', 'a2'), 'Lý do chưa thu': ('1', '2')}}
        assert tracker_io.doi_ngoai(sua, rows) == []
        moi = [{**rows[0], 'Lý do chưa thu': '9'}, rows[1]]                                # ai đó ghi ô đang sửa ở nơi khác
        assert tracker_io.doi_ngoai(sua, moi) == [('1_1', 'Lý do chưa thu')]
        tracker_io.gop_sua(sua, [{**rows[0], 'Ghi chú': 'a2'}, rows[1]], hien, hien)       # sổ đã có đúng giá trị mới → hết sửa ô đó
        assert sua == {'1_1': {'Lý do chưa thu': ('1', '2')}}

    # ---------------------------------------------------------------- phân trang dưới bảng (03/11/2026)
    def test_phan_trang_duoi_bang_doi_trang_va_ve_trang_1_khi_loc(self, dia_ban_tam):
        """Phân trang ở dưới bảng (03/11/2026, người dùng yêu cầu; trước là ô số "Trang (mỗi trang 500 dòng, N dòng khớp)" trên bảng):
        sổ 502 thửa → ô "Trang 1 / 2", 500 dòng, nút ⏮ ‹ tắt; bấm › sang trang 2 (2 dòng, "Dòng 501–502 / 502"), › ⏭ tắt; gõ ô
        Tìm → về trang 1; còn một trang thì không có nút / ô trang, chỉ câu số dòng."""
        _so_may(dia_ban_tam, *[f'1_{i}' for i in range(1, 503)])
        at = _mo_trang()
        assert not at.number_input                                                              # ô số trang cũ trên bảng đã bỏ
        trang = at.selectbox(key='so_trang')
        assert trang.value == 1 and list(trang.options) == ['Trang 1 / 2', 'Trang 2 / 2'] and len(at.dataframe[0].value) == 500
        assert at.button(key='so_trang_dau').disabled and at.button(key='so_trang_truoc').disabled
        assert any(c.value == 'Dòng 1–500 / 502' for c in at.caption), [c.value for c in at.caption]
        at.button(key='so_trang_sau').click().run()
        assert not at.exception, at.exception
        assert at.selectbox(key='so_trang').value == 2 and len(at.dataframe[0].value) == 2
        assert any(c.value == 'Dòng 501–502 / 502' for c in at.caption)
        assert at.button(key='so_trang_sau').disabled and at.button(key='so_trang_cuoi').disabled
        tim = next(t for t in at.text_input if t.label.startswith('Tìm'))
        tim.set_value('1_').run()                                                               # vẫn khớp cả 502 dòng: về trang 1
        assert at.selectbox(key='so_trang').value == 1 and len(at.dataframe[0].value) == 500
        tim.set_value('1_50').run()                                                             # 1_50, 1_500…1_502: một trang
        assert not any((b.key or '').startswith('so_trang') for b in at.button) and not any(x.key == 'so_trang' for x in at.selectbox)
        assert any(c.value == 'Dòng 1–4 / 4' for c in at.caption), [c.value for c in at.caption]

    # ---------------------------------------------------------------- lọc theo hồ sơ đã nộp (06/11/2026)
    def test_loc_ho_so_gcn_gt_va_don_dkdd_da_nop(self, dia_ban_tam):
        """Người dùng yêu cầu 06/11/2026: hai ô lọc đầu hàng là "Hồ sơ GCN/GT" và "Đơn ĐKĐĐ" (Đã nộp / Chưa nộp) thay Xác minh chủ /
        Tình trạng cấp GCN. Đã nộp = có mã hồ sơ, hoặc chỉ đánh ô Đã thu tương ứng."""
        so = _so_may(dia_ban_tam, '1_1', '1_2', '1_3', '1_4')
        tracker_io.apply_changes(so, {'1_1': {'Hồ sơ GCN/GT': 'AA 000123', 'Phiên GCN/GT': 'ocr_a', 'Đã thu GCN': 'Đã thu GCN'},
                                      '1_2': {'Đơn ĐKĐĐ': 'CHUACOGIAY_07519_1_2', 'Đã thu CCCD': 'Đã thu CCCD'},
                                      '1_3': {'Đã thu GCN': 'Đã thu GCN'}}, backup_dir=dia_ban_tam.THEO_DOI_BACKUP)
        at = _mo_trang()
        assert [s.label for s in at.selectbox][:2] == ['Hồ sơ GCN/GT', 'Đơn ĐKĐĐ']
        assert not any(s.label in ('Xác minh chủ', 'Tình trạng cấp GCN') for s in at.selectbox)

        def ma():
            v = at.dataframe[0].value
            return sorted(v['Mã tờ-thửa']) if 'Mã tờ-thửa' in v.columns else []
        assert ma() == ['1_1', '1_2', '1_3', '1_4']
        at.selectbox(key='so_loc_gcn').set_value('Đã nộp').run()
        assert ma() == ['1_1', '1_3']
        at.selectbox(key='so_loc_gcn').set_value('Chưa nộp').run()
        assert ma() == ['1_2', '1_4']
        at.selectbox(key='so_loc_don').set_value('Chưa nộp').run()
        assert not at.exception and ma() == ['1_4']                                   # chưa nộp gì
        at.selectbox(key='so_loc_gcn').set_value('(tất cả)').run()
        at.selectbox(key='so_loc_don').set_value('Đã nộp').run()
        assert ma() == ['1_2']

    # ---------------------------------------------------------------- sheet HỒ SƠ OCR (06/11/2026)
    def test_o_chon_sheet_ho_so_ocr_xem_va_luu_dung_sheet(self, dia_ban_tam):
        """Người dùng chốt 06/11/2026: thửa Bước 5 thêm từ hồ sơ GCN/GT nằm ở sheet riêng HỒ SƠ OCR; trang có ô chọn sheet (chỉ khi
        sổ có sheet đó), xem / sửa / lưu đúng sheet đang chọn."""
        so = _so_may(dia_ban_tam, '1_1', '1_2')
        at = _mo_trang()
        assert not any(s.key == 'so_sheet' for s in at.selectbox)                      # chưa có sheet HỒ SƠ OCR: không có ô
        T.danh_dau_da_thu(so, {'232_517': ('CP 664321', 'ocr_a')}, dia_ban_tam.THEO_DOI_BACKUP,
                          thua={'232_517': {'V': '232', 'W': '517', 'T': '56', 'U': '517', 'xa_cu': 'Đan Hội', 'chu': ['Vũ Văn Phao'],
                                            'dien_tich': 1182.1, 'ma_loai': 'ONT', 'dia_chi': 'Thôn Triệu, xã Đan Hội'}})
        at = _mo_trang()
        o = at.selectbox(key='so_sheet')
        assert list(o.options) == ['Thửa phân loại', 'Hồ sơ OCR'] and o.value == T.TRACKER_SHEET
        assert sorted(at.dataframe[0].value['Mã tờ-thửa']) == ['1_1', '1_2']
        o.set_value(T.OCR_SHEET).run()
        assert not at.exception, at.exception
        assert list(at.dataframe[0].value['Mã tờ-thửa']) == ['232_517']
        ws = at._tree.get_widget_states()                                            # mọi ô như trình duyệt + ô vừa sửa trên bảng
        w = ws.widgets.add()
        w.id = _editor_id(at)
        w.string_value = json.dumps({'edited_rows': {'0': {'Ghi chú': 'đã gọi chủ'}}, 'added_rows': [], 'deleted_rows': []})
        at._run(ws)
        assert not at.exception, at.exception
        _nut(at, 'Lưu vào sổ theo dõi').click().run()
        assert not at.exception, at.exception
        rows, _ = tracker_io.load(so, sheet=T.OCR_SHEET)
        assert rows[0]['Ghi chú'] == 'đã gọi chủ' and [r['Ghi chú'] for r in tracker_io.load(so)[0]] == ['', '']

    # ---------------------------------------------------------------- cột Mở hồ sơ (09/11/2026)
    def test_cot_mo_ho_so_dau_bang_va_tab_moi_mo_thu_muc(self, dia_ban_tam, monkeypatch):
        """Người dùng yêu cầu 09/11/2026: cột liên kết "Mở hồ sơ" ghim đầu bảng, bấm mở bộ hồ sơ của dòng. Chế độ máy: ô là
        ?mo_ho_so=<mã>&phien=<phiên> (theo Hồ sơ GCN/GT, hoặc Đơn ĐKĐĐ; không mã → trống, không lưu vào sổ); tab mới với tham số đó mở
        thư mục dot/<phiên>/ho_so/<mã> trong Explorer (phiên trống / sai thì tìm mọi phiên), báo một câu rồi dừng; không thấy → lỗi."""
        so = _so_may(dia_ban_tam, '1_1', '1_2', '1_3')
        tracker_io.apply_changes(so, {'1_1': {'Hồ sơ GCN/GT': 'AA 000123', 'Phiên GCN/GT': 'ocr_a'},
                                      '1_2': {'Đơn ĐKĐĐ': 'CHUACOGIAY_07519_1_2'}}, backup_dir=dia_ban_tam.THEO_DOI_BACKUP)
        at = _mo_trang()
        cfg = {k.removeprefix('col:'): v for k, v in json.loads(at.dataframe[0].proto.columns).items()}
        assert cfg['Mở hồ sơ']['pinned'] and cfg['Mở hồ sơ']['disabled'] and cfg['Mở hồ sơ']['type_config']['type'] == 'link'
        v = at.dataframe[0].value
        assert list(v.columns)[0] == 'Mở hồ sơ'
        o = dict(zip(v['Mã tờ-thửa'], v['Mở hồ sơ']))
        assert (o['1_1'], o['1_2']) == ('?mo_ho_so=AA%20000123&phien=ocr_a', '?mo_ho_so=CHUACOGIAY_07519_1_2') and o['1_3'] == ''      # không mã: '' (None → cột toàn None thành chữ "None")
        assert not _co_chua_luu(at)                                                   # cột thêm không tính là ô sửa

        goi = []
        monkeypatch.setattr(paths, 'mo_thu_muc', goi.append)
        d = dia_ban_tam.DOT_DIR / 'ocr_a' / 'ho_so' / 'AA 000123'
        d.mkdir(parents=True)
        at = AppTest.from_file(str(PAGE), default_timeout=60)
        at.query_params['mo_ho_so'] = 'AA 000123'
        at.query_params['phien'] = 'ocr_a'
        at.run()
        assert not at.exception, at.exception
        assert goi == [d] and at.success[0].value.startswith('Đã mở thư mục hồ sơ AA 000123 (phiên ocr_a)') and not at.dataframe
        at = AppTest.from_file(str(PAGE), default_timeout=60)
        at.query_params['mo_ho_so'] = 'AA 000123'                                      # mã gõ tay không có phiên: tìm mọi phiên
        at.query_params['phien'] = 'khong_co'
        at.run()
        assert goi == [d, d], goi
        at = AppTest.from_file(str(PAGE), default_timeout=60)
        at.query_params['mo_ho_so'] = 'ZZ 1'
        at.run()
        assert not at.exception and goi == [d, d] and 'Không thấy thư mục hồ sơ ZZ 1 trên máy này' in at.error[0].value

    def test_cot_mo_ho_so_tren_kho_la_thu_muc_drive(self, kg, monkeypatch):
        """Chế độ kho: ô Mở hồ sơ là thư mục hồ sơ dot/<phiên>/ho_so/<mã> trên Drive (một lượt liệt kê mỗi phiên); không thấy (phiên
        trống, mã gõ tay) → trang tìm kiếm Drive theo mã."""
        T.chay_tren_kho(nguon(('1_1',), ('1_2',), ('1_3',)))
        k, b = kg.mo()
        t = k.thong_tin(SO)
        tracker_io.apply_changes_kho(b, t, {'1_1': {'Hồ sơ GCN/GT': 'AA 000123', 'Phiên GCN/GT': 'ocr_a'},
                                            '1_2': {'Đơn ĐKĐĐ': 'CHUACOGIAY_07519_1_2'}}, {})
        tm = k.tao_thu_muc('t/p/dot/ocr_a/ho_so/AA 000123')
        at = _mo_trang_kho(kg, monkeypatch)
        try:
            v = at.dataframe[0].value
            o = dict(zip(v['Mã tờ-thửa'], v['Mở hồ sơ']))
            assert o['1_1'] == f'https://drive.google.com/drive/folders/{tm.id}', o
            assert o['1_2'] == 'https://drive.google.com/drive/search?q=CHUACOGIAY_07519_1_2' and o['1_3'] == ''
        finally:
            st.cache_resource.clear()
            st.cache_data.clear()

    def test_sau_cot_an_san_van_con_trong_bang(self, dia_ban_tam):
        """Người dùng chốt 06/11/2026: Loại đất, Sheet nguồn, Chủ sử dụng xác minh, Tình trạng cấp GCN, Phiên GCN/GT, Phiên ĐKĐĐ ẩn sẵn
        trên bảng (bật lại ở menu hiện/ẩn cột), không bỏ khỏi sổ; cột khác vẫn hiện."""
        _so_may(dia_ban_tam, '1_1')
        at = _mo_trang()
        cfg = {k.removeprefix('col:'): v for k, v in json.loads(at.dataframe[0].proto.columns).items()}
        an = ['Loại đất', 'Sheet nguồn', 'Chủ sử dụng xác minh', 'Tình trạng cấp GCN', 'Phiên GCN/GT', 'Phiên ĐKĐĐ']
        assert [c for c in cfg if cfg[c].get('hidden') and c != '_index'] == an       # _index: cột chỉ số Streamlit tự ẩn
        assert set(an) <= set(at.dataframe[0].value.columns)

    # ---------------------------------------------------------------- T1-101: key editor gồm bộ lọc + ô tìm + trang
    def test_t1_101_go_o_tim_mat_sua_chua_luu(self, dia_ban_tam):
        """T1-101: gõ vào ô Tìm một chuỗi vẫn khớp đúng những dòng đang hiện → key editor đổi → mọi ô vừa sửa mất, không cảnh báo.
        ĐÚNG: sửa chưa lưu vẫn còn (đệm theo Mã tờ-thửa) và có dòng cảnh báo 'còn n thửa chưa lưu'."""
        _so_may(dia_ban_tam, '1_1', '1_2')
        at = _mo_trang()
        at = _sua_o(at, {'0': {'Ghi chú': 'nhập tay chưa lưu'}})
        assert _co_chua_luu(at) and any('1_1' in i.value for i in at.info)
        next(t for t in at.text_input if t.label.startswith('Tìm')).set_value('1_').run()        # vẫn khớp cả 1_1 và 1_2
        assert not at.exception, at.exception
        assert len(at.dataframe[0].value) == 2                                                   # bảng vẫn đúng hai dòng ấy
        assert _co_chua_luu(at) or any('chưa lưu' in w.value for w in at.warning), \
            'sửa chưa lưu biến mất sau khi gõ ô Tìm, không có cảnh báo'

    def test_t1_101_doi_loc_an_dong_dang_sua_roi_quay_lai_van_con_va_luu_ca_dem(self, dia_ban_tam):
        """T1-101 (bổ sung): lọc tới dòng KHÁC (1_2) khiến dòng đang sửa (1_1) khuất, sửa tiếp 1_2, bỏ lọc → ô của 1_1 vẫn hiện trên
        bảng, cảnh báo 'Còn 2 thửa chưa lưu'; bấm Lưu ghi cả hai thửa; Lưu xong hết cảnh báo."""
        p = _so_may(dia_ban_tam, '1_1', '1_2')
        at = _mo_trang()
        at = _sua_o(at, {'0': {'Ghi chú': 'sửa 1_1'}})
        tim = next(t for t in at.text_input if t.label.startswith('Tìm'))
        tim.set_value('1_2').run()
        assert at.dataframe[0].value['Mã tờ-thửa'].tolist() == ['1_2']
        assert any('Còn 1 thửa chưa lưu' in w.value for w in at.warning)
        at = _sua_o(at, {'0': {'Ghi chú': 'sửa 1_2'}})
        next(t for t in at.text_input if t.label.startswith('Tìm')).set_value('').run()
        assert not at.exception, at.exception
        v = at.dataframe[0].value
        assert v['Ghi chú'].tolist() == ['sửa 1_1', 'sửa 1_2']
        assert any('Còn 2 thửa chưa lưu' in w.value for w in at.warning)
        _nut(at, 'Lưu vào sổ theo dõi').click().run()
        assert not at.exception, at.exception
        rows, _ = tracker_io.load(p)
        assert [r['Ghi chú'] for r in rows] == ['sửa 1_1', 'sửa 1_2']
        assert not _co_chua_luu(at) and not any('chưa lưu' in w.value for w in at.warning)

    def test_t1_101_lam_moi_bo_dem(self, dia_ban_tam):
        """T1-101 (bổ sung): bấm '↻ Đọc lại' bỏ các ô chưa lưu (đệm và trạng thái bảng), bảng về nội dung sổ."""
        _so_may(dia_ban_tam, '1_1', '1_2')
        at = _mo_trang()
        at = _sua_o(at, {'0': {'Ghi chú': 'bỏ đi'}})
        assert _co_chua_luu(at)
        at.button(key='so_doc_lai').click().run()                               # nút ↻ góc phải hàng lọc (03/11/2026)
        assert not at.exception, at.exception
        assert not _co_chua_luu(at) and at.dataframe[0].value['Ghi chú'].tolist() == ['', '']

    # ---------------------------------------------------------------- T1-102: nhãn mtime trong key (chế độ máy)
    def test_t1_102_file_doi_mtime_mat_sua_khong_bao(self, dia_ban_tam):
        """T1-102: nhan = mtime đọc lại MỖI lượt và nằm trong key editor. File đổi mtime (Bước 2 chạy xong, Excel lưu, đồng bộ…) trong
        lúc đang sửa → lượt kế tiếp mất hết sửa, không báo. ĐÚNG: còn thấy sửa chưa lưu, hoặc hiện 'File đã bị sửa ngoài'."""
        p = _so_may(dia_ban_tam, '1_1', '1_2')
        at = _mo_trang()
        at = _sua_o(at, {'0': {'Ghi chú': 'nhập tay chưa lưu'}})
        assert _co_chua_luu(at)
        s = p.stat()
        os.utime(p, (s.st_atime, s.st_mtime + 7))          # tiến trình khác ghi lại file (nội dung không đổi cũng đủ)
        at.run()
        assert not at.exception, at.exception
        assert _co_chua_luu(at) or any('File đã bị sửa ngoài' in e.value for e in at.error), \
            'sửa chưa lưu biến mất khi mtime đổi, không có thông báo nào'

    def test_t1_102_o_dang_sua_bi_ghi_ngoai_thi_bao_khong_de(self, dia_ban_tam, tmp_path):
        """T1-102 (bổ sung): đúng ô đang sửa bị ghi ngoài (Excel) sau khi bắt đầu sửa → bấm Lưu báo 'File đã bị sửa ngoài' kèm ô, không ghi
        đè, ô đang sửa còn trên bảng; ô khác bị ghi ngoài (Bước 2 ghi cột máy, người khác sửa thửa khác) thì Lưu bình thường."""
        p = _so_may(dia_ban_tam, '1_1', '1_2')
        at = _mo_trang()
        at = _sua_o(at, {'0': {'Ghi chú': 'web'}})
        tracker_io.apply_changes(p, {'1_2': {'Ghi chú': 'excel thửa khác'}}, backup_dir=tmp_path / 'bk')
        at.run()
        assert _co_chua_luu(at)
        tracker_io.apply_changes(p, {'1_1': {'Ghi chú': 'excel cùng ô'}}, backup_dir=tmp_path / 'bk')
        _nut(at, 'Lưu vào sổ theo dõi').click().run()
        assert not at.exception, at.exception
        assert any('File đã bị sửa ngoài' in e.value and '1_1' in e.value for e in at.error)
        assert [r['Ghi chú'] for r in tracker_io.load(p)[0]] == ['excel cùng ô', 'excel thửa khác'] and _co_chua_luu(at)

    def test_t1_107_kho_phien_ban_sheet_doi_mat_sua_chua_luu(self, kg, monkeypatch):
        """T1-107: chế độ kho, nhan = t.phien_ban đọc lại mỗi lượt và nằm trong key editor. Người khác sửa Sheet → Drive tăng version →
        lượt kế tiếp mất hết sửa chưa lưu. ĐÚNG: sửa chưa lưu còn, người dùng bấm Lưu được (xung đột từng ô mới báo)."""
        kg.mc.tang_phien_ban_sau_tao = False                     # bỏ việc Drive tự tăng version sau khi tạo để kịch bản chỉ còn một nguyên nhân
        T.chay_tren_kho(nguon(('1_1',), ('1_2',)))
        at = _mo_trang_kho(kg, monkeypatch)
        try:
            at = _sua_o(at, {'0': {'Ghi chú': 'nhập tay chưa lưu'}})
            assert _co_chua_luu(at)
            k, _ = kg.mo()
            t = k.thong_tin(SO)
            kg.ms.ket_noi(BINH).sheets_ghi_gia_tri(t.id, f"'{T.TRACKER_SHEET}'!AJ3", [['Bình ghi']], 'USER_ENTERED')
            kg.mc.files[t.id]['version'] += 1                    # Drive thật tăng version khi Sheet bị sửa; Sheets giả không nối Drive giả
            at.run()
            assert not at.exception, at.exception
            assert _co_chua_luu(at), 'sửa chưa lưu biến mất khi phiên bản Sheet trên Drive đổi'
        finally:
            st.cache_resource.clear()
            st.cache_data.clear()

    def test_t1_107_kho_luu_ke_gia_tri_luc_bat_dau_sua_bao_o_nguoi_khac_vua_sua(self, kg, monkeypatch):
        """T1-107 (bổ sung): Bình sửa đúng ô An đang sửa sau khi An bắt đầu sửa (sổ nạp lại có giá trị của Bình) → An bấm Lưu: ô đó báo
        'đã được sửa ở trình duyệt', không đè (ky_vong = giá trị lúc An bắt đầu sửa, không phải bản vừa nạp lại); ô khác vẫn ghi."""
        kg.mc.tang_phien_ban_sau_tao = False
        T.chay_tren_kho(nguon(('1_1',), ('1_2',)))
        at = _mo_trang_kho(kg, monkeypatch)
        try:
            at = _sua_o(at, {'0': {'Ghi chú': 'An ghi'}, '1': {'Ghi chú': 'An ghi 2'}})
            k, b = kg.mo(viec='so_theo_doi')
            t = k.thong_tin(SO)
            cot = {c: i for i, c in enumerate(T.ALL_COLUMNS)}
            from kho import kieu
            kg.ms.ket_noi(BINH).sheets_ghi_gia_tri(t.id, f"'{T.TRACKER_SHEET}'!{kieu.chu_cot(cot['Ghi chú'])}2", [['Bình ghi']], 'USER_ENTERED')
            kg.mc.files[t.id]['version'] += 1
            at.run()
            assert _co_chua_luu(at)
            _nut(at, 'Lưu vào sổ theo dõi').click().run()
            assert not at.exception, at.exception
            assert any('1_1' in w.value and 'Bình ghi' in w.value for w in at.warning)
            assert [r['Ghi chú'] for r in tracker_io.load_kho(b, tracker_io.so_kho(k, 't/p'))] == ['Bình ghi', 'An ghi 2']
        finally:
            st.cache_resource.clear()
            st.cache_data.clear()

    def test_kiem_soat_kho_luu_xong_hien_thong_bao(self, kg, monkeypatch):
        """CONTROL: chế độ kho giữ kết quả Lưu qua session_state[BAO] nên sau st.rerun vẫn thấy 'Đã lưu … lên Google Sheet'."""
        kg.mc.tang_phien_ban_sau_tao = False
        T.chay_tren_kho(nguon(('1_1',), ('1_2',)))
        at = _mo_trang_kho(kg, monkeypatch)
        try:
            at = _sua_o(at, {'0': {'Ghi chú': 'đã nhập'}})
            _nut(at, 'Lưu vào sổ theo dõi').click().run()
            assert not at.exception, at.exception
            assert any('Đã lưu 1 thửa lên Google Sheet' in s.value for s in at.success)
            k, b = kg.mo(viec='so_theo_doi')
            t = tracker_io.so_kho(k, 't/p')
            assert tracker_io.load_kho(b, t)[0]['Ghi chú'] == 'đã nhập'
        finally:
            st.cache_resource.clear()
            st.cache_data.clear()

    # ---------------------------------------------------------------- CONTROL chế độ máy
    def test_kiem_soat_rao_runner_buoc2_dang_chay_giu_sua(self, dia_ban_tam, monkeypatch):
        """CONTROL: Bước 2 chạy trong CÙNG app (runner) → bấm Lưu bị chặn 'Bước 2 đang chạy trên sổ này, chờ xong.', sửa vẫn
        còn trên bảng, file không đổi."""
        p = _so_may(dia_ban_tam, '1_1', '1_2')
        r = get_runner()
        monkeypatch.setattr(r, 'is_running', lambda: True)
        monkeypatch.setattr(r, 'status', lambda: {'running': True, 'label': 'Bước 2 — Sổ theo dõi', 'argv': ['2_gcn_tracker.py', '--input', 'x'],
                                                  'elapsed': '0 phút 1 giây', 'returncode': None, 'log_file': ''})
        m0 = p.stat().st_mtime
        at = _mo_trang()
        at = _sua_o(at, {'0': {'Ghi chú': 'đang nhập'}})
        _nut(at, 'Lưu vào sổ theo dõi').click().run()
        assert not at.exception, at.exception
        assert any('Bước 2 đang chạy' in e.value for e in at.error)
        assert _co_chua_luu(at) and p.stat().st_mtime == m0

    def test_kiem_soat_permission_error_giu_sua(self, dia_ban_tam, monkeypatch):
        """CONTROL: nhánh PermissionError được bắt — báo 'file đang mở trong Excel', sửa vẫn còn trên bảng."""
        _so_may(dia_ban_tam, '1_1', '1_2')

        def nem(*a, **k):
            raise PermissionError(13, 'đang mở')
        monkeypatch.setattr(tracker_io, 'apply_changes', nem)
        at = _mo_trang()
        at = _sua_o(at, {'0': {'Ghi chú': 'đang nhập'}})
        _nut(at, 'Lưu vào sổ theo dõi').click().run()
        assert not at.exception, at.exception
        assert any('đang mở trong Excel' in e.value for e in at.error) and _co_chua_luu(at)


# ======================================================================== từ test_rs_c1b_so_theo_doi.py
SCRIPTS = ROOT / 'scripts'
COT_NGUON = ['Mã tờ-thửa', 'TDP', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Mã loại đất', 'Tên loại đất', 'Diện tích', 'Tên chủ',
             'Thông tin chủ', 'Địa chỉ thửa đất chi tiết']


def _nguon_xlsx(path, dong):
    """PHAN_LOAI_DAT.xlsx giả như Bước 1 (tiêu đề dòng 1, header dòng 2) chỉ có sheet 'Đất ở - Có chủ'. dong: list theo COT_NGUON."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Đất ở - Có chủ'
    ws.append(['ĐẤT Ở - CÓ CHỦ'])
    ws.append(COT_NGUON)
    for d in dong:
        ws.append(d)
    wb.save(path)
    return path


def _dong_nguon(ma, dt=100.0, chu='Nguyễn Văn A'):
    to, so = ma.split('_')
    return [ma, 'X', int(to), int(so), 'ODT', 'Đất ở tại đô thị', dt, chu, chu, 'TDP X']


def _ghi_chu(path):
    rows, _ = tracker_io.load(path)
    return {r['Mã tờ-thửa']: r['Ghi chú'] for r in rows}


class _CongDoiTen:
    """Ép lịch tại os.replace(.tmp → <ten_dich>): luồng tới chỗ đổi tên báo Event rồi chờ cổng riêng của mình. A chạy tới chỗ đổi tên
    (đã lưu .tmp) → B bắt đầu và chạy tới chỗ đổi tên (đè .tmp của A) → A đổi tên xong → B đổi tên.
    Khác bản của hunter (test_rs_t4a_tmp_chung.py): B không bắt buộc phải tới chỗ đổi tên trong lúc A đang chờ — sau khi sửa, hàm ghi
    giữ khóa nên B đứng chờ khóa (không nạp file cũ); khi đó cổng của A mở sau 2 s và B chạy trọn sau A."""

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


def _so_theo_doi(path, dong):
    df, conflicts, _, _ = T.merge(pd.DataFrame(dong), None)
    path.parent.mkdir(parents=True, exist_ok=True)
    T.write_tracker(df, conflicts, path)
    return path


def _dong(ma, sheet, chu, loai):
    to, so = ma.split('_')
    return {'Mã tờ-thửa': ma, 'TDP': 'Bịa', 'Loại đất': loai, 'Số tờ bản đồ': int(to), 'Số thứ tự thửa đất': int(so),
            'Mã loại đất': 'ODT' if loai == 'Đất ở' else 'LUC', 'Tên loại đất': 'Đất ở tại đô thị' if loai == 'Đất ở' else 'Đất chuyên trồng lúa',
            'Diện tích': 100.0, 'Tên chủ': chu, 'Thông tin chủ': chu, 'Địa chỉ thửa đất chi tiết': 'TDP Bịa', 'Sheet nguồn': sheet}


DONG = [_dong('1_1', 'Đất ở - Có chủ', 'Nguyễn Văn Bịa', 'Đất ở'), _dong('1_2', 'NN - Chưa có chủ', '', 'Đất nông nghiệp')]


DONG_MOI = DONG + [_dong('1_3', 'Đất ở - Chưa có chủ', '', 'Đất ở')]


def _sua_o_c1b_so_theo_doi(at, edited_rows):
    """Giả lập người dùng sửa ô trên data_editor: gửi WidgetStates như trình duyệt (edited_rows: {vị trí dòng: {cột: giá trị}})."""
    assert len(at.dataframe) == 1
    ws = WidgetStates()
    w = ws.widgets.add()
    w.id = at.dataframe[0].proto.id
    w.string_value = json.dumps({'edited_rows': edited_rows, 'added_rows': [], 'deleted_rows': []})
    at._run(ws)
    assert not at.exception, at.exception
    return at


# ---------------------------------------------------------------- hai tiến trình thật (T4-108) và Bước 2 bị Dừng (T1-303)
DRIVER_DAU = '''import importlib, os, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
co, go, token = Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
import config
config.KHO_TOKEN_FILES = {'nguoi': token / 'nguoi.dpapi', 'kho': token / 'kho.dpapi'}       # không bao giờ đụng token thật
config.KHO_EMAIL_MAC_DINH = config.KHO_GOC_ID_MAC_DINH = ''


def cho_cong():
    """Rendezvous: báo đã tới chỗ ghi, chờ test mở cổng (hạn 90 s)."""
    co.touch()
    het = time.time() + 90
    while not go.exists():
        if time.time() > het:
            raise SystemExit('rendezvous quá hạn')
        time.sleep(0.02)
'''


# Khác bản của hunter: cổng nhận *a, **k (write_tracker có thêm tham số dau=…)
DRIVER_BUOC2 = DRIVER_DAU + '''
T = importlib.import_module('2_gcn_tracker')
_goc = T.write_tracker


def cong(*a, **k):
    cho_cong()                                  # đã read_existing + sao lưu xong, sắp ghi đè cả sổ
    return _goc(*a, **k)


T.write_tracker = cong
sys.argv = ['2_gcn_tracker.py', *sys.argv[5:]]
T.main()
'''


def _env(root, may, kho_tam):
    env = {k: v for k, v in os.environ.items() if k not in ('GTDD_DIA_BAN', 'GTDD_TDP', 'GTDD_KHO_VIEC', 'GTDD_KHO_VAI')}
    env.update({config.KHO_BACKEND_ENV: 'local', config.DATA_ROOT_ENV: str(root), config.KHO_TAM_ENV: str(kho_tam), 'GTDD_MAY': may,
                'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8', 'PYTHONUNBUFFERED': '1'})
    return env


def _tien_trinh(driver, root, may, co, go, *tham_so):
    token = root / 'token_khong_co'
    return subprocess.Popen([sys.executable, '-X', 'utf8', str(driver), str(SCRIPTS), str(co), str(go), str(token), *tham_so],
                            cwd=str(ROOT), env=_env(root, may, root / 'kho_tam'), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding='utf-8', errors='replace')


def _cho_co(tien_trinh, *co, han=90):
    """Chờ mọi tiến trình tới cổng (file-cờ); tiến trình chết trước khi tới cổng → fail ngay với output của nó."""
    het = time.time() + han
    while not all(c.exists() for c in co):
        for p in tien_trinh:
            if p.poll() is not None:
                out, err = p.communicate()
                raise AssertionError(f'tiến trình thoát {p.returncode} trước khi tới cổng:\n{out[-1500:]}\n{err[-1500:]}')
        assert time.time() < het, f'rendezvous quá hạn: thiếu {[c.name for c in co if not c.exists()]}'
        time.sleep(0.05)


def _nguon_buoc1(path, dong):
    """PHAN_LOAI_DAT.xlsx tối thiểu cho Bước 2 (read_source: header dòng 2, bốn sheet SOURCE_SHEETS)."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    cot = [c for c in T.SOURCE_COLUMNS if c not in ('Loại đất', 'Sheet nguồn')]
    for sheet in T.SOURCE_SHEETS:
        ws = wb.create_sheet(sheet)
        ws.append([sheet.upper()])
        ws.append(cot)
        for d in dong:
            if d['Sheet nguồn'] == sheet:
                ws.append([d.get(c) for c in cot])
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


CON = '''\
import importlib, sys, time
from pathlib import Path
sys.path.insert(0, {scripts!r})
tin = Path(sys.argv[1])
{hook}
mod = importlib.import_module({module!r})
sys.argv = [{module!r} + '.py'] + sys.argv[2:]
mod.main()
'''


# Hook: bên trong wb.save(...) của openpyxl — save_workbook đã mở ZipFile(<đích>, 'w') (file bị cắt về 0 byte) nhưng chưa ghi phần nào.
HOOK_OPENPYXL_SAVE = '''\
import openpyxl.writer.excel as OE
def _hook(self):
    tin.write_text('x')
    time.sleep(600)
OE.ExcelWriter.write_data = _hook
'''


def _giet_giua_luc_ghi(tmp_path, module, hook, argv):
    """Chạy <module>.main() trong tiến trình con với hook; chờ file `tin` (hook đã tới chỗ ghi) rồi kill (TerminateProcess, như
    taskkill /F của runner.stop). → nội dung log của tiến trình con."""
    kich_ban = tmp_path / f'con_{module}.py'
    kich_ban.write_text(CON.format(scripts=str(SCRIPTS), hook=hook, module=module), encoding='utf-8')
    tin, log = tmp_path / f'dang_ghi_{module}.tin', tmp_path / f'con_{module}.log'
    env = {**os.environ, 'PYTHONUTF8': '1', 'KHO_BACKEND': 'local', 'GTDD_DATA_ROOT': str(tmp_path / 'data_root'),
           'GTDD_KHO_TAM': str(tmp_path / 'kho_tam'), 'GTDD_MAY': 'MAY_T1'}
    with open(log, 'w', encoding='utf-8') as f:
        proc = subprocess.Popen([sys.executable, '-X', 'utf8', str(kich_ban), str(tin), *argv], env=env,
                                stdout=f, stderr=subprocess.STDOUT)
        han = time.monotonic() + 180
        try:
            while not tin.exists():
                if proc.poll() is not None:
                    raise AssertionError('tiến trình con kết thúc trước khi tới chỗ ghi:\n' + log.read_text(encoding='utf-8', errors='replace'))
                assert time.monotonic() < han, 'quá 180 s chưa tới chỗ ghi'
                time.sleep(0.05)                       # đồng bộ hóa với tiến trình con, không phải bằng chứng
        finally:
            proc.kill()
            proc.wait(timeout=60)
    return log.read_text(encoding='utf-8', errors='replace')


@CAN_APPTEST
class TestC1bSoTheoDoi:
    """Rà soát C1b — sổ theo dõi THEO_DOI_GCN.xlsx (chế độ máy): ghi nguyên tử và không đè nhau giữa trang Sổ theo dõi
    (tracker_io.apply_changes) và Bước 2 (2_gcn_tracker). T1-108 / T4-103: hai tab lưu cùng lúc (tên tạm cố định, đọc-sửa-ghi không khóa);
    T1-106 / T4-108: Bước 2 chạy ngoài app ghi đè ô trang vừa lưu; T1-303: Bước 2 bị Dừng giữa lúc ghi để sổ 0 byte.
    Chép từ bộ test tái lập của đợt rà soát (test_rs_t1a_so_theo_doi.py, test_rs_t4a_tmp_chung.py, test_rs_t1_ghi_file_dich.py), giữ ID
    trong tên hàm; chỗ khác bản của hunter ghi ở docstring. Chỉ dữ liệu giả."""

    # ---------------------------------------------------------------- T1-108: hai tab lưu cùng lúc, .tmp chung
    def test_t1_108_hai_tab_luu_cung_luc_tmp_chung(self, dia_ban_tam, tmp_path, monkeypatch):
        """T1-108: tracker_io.apply_changes dùng tên tạm cố định THEO_DOI_GCN.tmp.xlsx rồi os.replace, không khóa. Hai phiên (hai tab cùng
        app) lưu gần nhau: A save(tmp), B save(tmp) đè, A replace → file chỉ còn sửa của B, B replace → FileNotFoundError (traceback).
        ĐÚNG mong đợi: cả hai ô đều được ghi, không lỗi.
        Khác bản của hunter: A chờ B lưu .tmp có hạn 2 s và không assert — sau khi sửa, apply_changes giữ khóa nên B đứng chờ khóa."""
        p = _so_may(dia_ban_tam, '1_1', '1_2')
        a_saved, b_saved, a_replaced = threading.Event(), threading.Event(), threading.Event()
        goc_copy2, goc_replace = shutil.copy2, os.replace

        def copy2_hook(*a, **k):                    # bước sao lưu ngay trước wb.save(tmp): B chờ A save tmp xong rồi mới save đè
            r = goc_copy2(*a, **k)
            if threading.current_thread().name == 'B':
                assert a_saved.wait(10)
            return r

        def replace_hook(src, dst):                 # ngay sau wb.save(tmp)
            ten = threading.current_thread().name
            if ten == 'A':
                a_saved.set()
                b_saved.wait(2)                     # trước khi sửa: B đã save đè .tmp; sau khi sửa: B chờ khóa
                try:
                    return goc_replace(src, dst)
                finally:
                    a_replaced.set()
            if ten == 'B':
                b_saved.set()
                assert a_replaced.wait(10)
            return goc_replace(src, dst)
        monkeypatch.setattr(shutil, 'copy2', copy2_hook)
        monkeypatch.setattr(os, 'replace', replace_hook)
        loi = {}

        def luu(ten, ch):
            try:
                tracker_io.apply_changes(p, ch, backup_dir=tmp_path / 'bk')
            except Exception as e:                  # noqa: BLE001 — ghi lại để báo
                loi[ten] = repr(e)
        ta = threading.Thread(target=luu, name='A', args=('A', {'1_1': {'Ghi chú': 'tab A'}}))
        tb = threading.Thread(target=luu, name='B', args=('B', {'1_2': {'Ghi chú': 'tab B'}}))
        ta.start(), tb.start(), ta.join(15), tb.join(15)
        rows, _ = tracker_io.load(p)
        assert not loi, loi
        assert (rows[0]['Ghi chú'], rows[1]['Ghi chú']) == ('tab A', 'tab B')
        assert sorted(x.name for x in p.parent.iterdir() if x.is_file()) == [p.name]          # không để file tạm

    def test_T4_103_so_theo_doi_hai_tab_luu_cung_luc_mat_sua_va_FileNotFoundError(self, tmp_path, monkeypatch):
        """T4-103: apply_changes nạp cả sổ → sửa → wb.save(<sổ>.tmp.xlsx) → os.replace; tên .tmp cố định, không khóa. Hai tab cùng bấm
        'Lưu vào sổ theo dõi': B save đè .tmp của A; A đổi tên → sổ = bản của B; B đổi tên → FileNotFoundError. Sửa của A không nằm ở bản
        sao lưu nào. MONG ĐỢI: cả hai sửa đều có trong sổ, không traceback."""
        p = _so_theo_doi(tmp_path / 'theo_doi' / config.THEO_DOI_FILE, DONG)
        bk = tmp_path / 'sao_luu'
        cong = _CongDoiTen(monkeypatch, p.name)
        loi = cong.chay(lambda: tracker_io.apply_changes(p, {'1_1': {'Ghi chú': 'tab A'}}, backup_dir=bk),
                        lambda: tracker_io.apply_changes(p, {'1_2': {'Ghi chú': 'tab B'}}, backup_dir=bk))
        ghi = _ghi_chu(p)
        trong_sao_luu = any('tab A' in _ghi_chu(b).values() for b in bk.glob('*.xlsx'))
        assert not loi and ghi == {'1_1': 'tab A', '1_2': 'tab B'}, \
            f'sổ sau hai lượt lưu: {ghi}; tab bị traceback: {loi}; sửa của tab A có trong sao lưu: {trong_sao_luu}'

    def test_t1_108_so_bi_ghi_ngoai_trong_luc_luu_thi_khong_de(self, tmp_path, monkeypatch):
        """T1-108 / T4-103 (bổ sung): tiến trình khác (Bước 2 dòng lệnh, Excel) ghi sổ trong lúc apply_changes đang nạp-sửa-ghi → ném
        SoDaDoi, không đè bản vừa ghi, không để file tạm; trang bấm Lưu lại là áp sửa lên bản mới."""
        p = _so_theo_doi(tmp_path / 'theo_doi' / config.THEO_DOI_FILE, DONG)
        goc_load = openpyxl.load_workbook

        def load_roi_ghi_ngoai(path, *a, **k):
            wb = goc_load(path, *a, **k)
            if Path(str(path)) == p and not a and not k:            # lần nạp của apply_changes: "nơi khác" ghi sổ ngay sau đó
                ngoai = goc_load(p)
                ngoai[T.TRACKER_SHEET].cell(3, T.ALL_COLUMNS.index('Ghi chú') + 1, 'ghi ngoài')
                ngoai.save(p.with_name('ngoai.xlsx'))
                os.replace(p.with_name('ngoai.xlsx'), p)
            return wb
        monkeypatch.setattr(openpyxl, 'load_workbook', load_roi_ghi_ngoai)
        with pytest.raises(tracker_io.SoDaDoi):
            tracker_io.apply_changes(p, {'1_1': {'Ghi chú': 'trang'}}, backup_dir=tmp_path / 'bk')
        monkeypatch.setattr(openpyxl, 'load_workbook', goc_load)
        assert _ghi_chu(p) == {'1_1': '', '1_2': 'ghi ngoài'}                                  # không đè bản ghi ngoài
        assert sorted(x.name for x in p.parent.iterdir() if x.is_file()) == [p.name]
        tracker_io.apply_changes(p, {'1_1': {'Ghi chú': 'trang'}}, backup_dir=tmp_path / 'bk')   # bấm Lưu lại
        assert _ghi_chu(p) == {'1_1': 'trang', '1_2': 'ghi ngoài'}

    @pytest.mark.parametrize('loi, chu', [(FileNotFoundError(2, 'không thấy file tạm'), 'Không ghi được sổ'),
                                          ('so_da_doi', 'vừa được ghi ở nơi khác')])
    def test_t1_108_trang_bat_loi_ghi_giu_sua(self, dia_ban_tam, monkeypatch, loi, chu):
        """T1-108 / T4-103: trang chỉ bắt PermissionError → FileNotFoundError (hay lỗi ghi khác) là traceback. ĐÚNG: báo lỗi trên trang,
        sửa vẫn còn trên bảng; sổ vừa bị ghi ở nơi khác trong lúc lưu (SoDaDoi) thì nhắc bấm Lưu lại."""
        _so_may(dia_ban_tam, '1_1', '1_2')

        def nem(*a, **k):
            raise tracker_io.SoDaDoi('đổi') if loi == 'so_da_doi' else loi
        monkeypatch.setattr(tracker_io, 'apply_changes', nem)
        at = _mo_trang()
        at = _sua_o_c1b_so_theo_doi(at, {'0': {'Ghi chú': 'đang nhập'}})
        next(b for b in at.button if b.label == 'Lưu vào sổ theo dõi').click().run()
        assert not at.exception, at.exception
        assert any(chu in e.value for e in at.error), [e.value for e in at.error]
        assert any('thay đổi chưa lưu' in i.value for i in at.info)

    # ---------------------------------------------------------------- T1-106 / T4-108: Bước 2 ghi đè ô trang vừa lưu
    def test_t1_106_buoc2_ghi_de_ban_vua_luu_tren_trang(self, dia_ban_tam, tmp_path, monkeypatch, capsys):
        """T1-106: Bước 2 (CLI / tiến trình khác — rào runner của trang chỉ thấy việc trong cùng app) đọc sổ (read_existing) rồi merge +
        write_tracker ghi đè CẢ file. Trang Sổ theo dõi lưu (tracker_io.apply_changes) trong khoảng đó → phần vừa lưu bị đè, không bản
        sao nào có nó. ĐÚNG mong đợi: ô vừa lưu còn trong sổ sau Bước 2.
        Khác bản của hunter: trang lưu MỘT lần (lần ghép đầu); sau khi sửa Bước 2 thấy sổ đổi, đọc lại và ghép lại — móc của hunter lưu
        lại mỗi lần ghép nên sổ đổi mãi."""
        cfg = dia_ban_tam
        trk = _so_may(cfg, '1_1', '1_2')
        src = _nguon_xlsx(tmp_path / 'PHAN_LOAI_DAT.xlsx', [_dong_nguon('1_1'), _dong_nguon('1_2'), _dong_nguon('1_3')])
        goc, lan = T.merge, []

        def merge_hook(src_df, existing, *a):           # đúng khe giữa read_existing và write_tracker: trang Sổ theo dõi bấm Lưu
            if not lan:
                tracker_io.apply_changes(trk, {'1_1': {'Ghi chú': 'nhập tay trên trang'}}, backup_dir=tmp_path / 'bk')
            lan.append(1)
            return goc(src_df, existing, *a)
        monkeypatch.setattr(T, 'merge', merge_hook)
        monkeypatch.setattr(sys, 'argv', ['2_gcn_tracker.py', '--input', str(src), '--tracker', str(trk)])
        T.main()
        rows, _ = tracker_io.load(trk)
        assert [r['Mã tờ-thửa'] for r in rows] == ['1_1', '1_2', '1_3']
        assert rows[0]['Ghi chú'] == 'nhập tay trên trang', 'Bước 2 ghi đè ô trang vừa lưu'
        assert 'vừa được ghi ở nơi khác' in capsys.readouterr().out
        assert sorted(x.name for x in trk.parent.iterdir() if x.is_file()) == [trk.name]

    def test_t1_106_buoc2_so_doi_mai_thi_dung_khong_ghi(self, dia_ban_tam, tmp_path, monkeypatch):
        """T1-106 (bổ sung): sổ bị ghi ở nơi khác trong mọi lần ghép → Bước 2 dừng (✗), không ghi; ô nơi khác ghi vẫn còn."""
        cfg = dia_ban_tam
        trk = _so_may(cfg, '1_1', '1_2')
        src = _nguon_xlsx(tmp_path / 'PHAN_LOAI_DAT.xlsx', [_dong_nguon('1_1'), _dong_nguon('1_2'), _dong_nguon('1_3')])
        goc, lan = T.merge, []

        def merge_hook(src_df, existing, *a):
            lan.append(1)
            tracker_io.apply_changes(trk, {'1_1': {'Ghi chú': f'lần {len(lan)}'}}, backup_dir=tmp_path / 'bk')
            return goc(src_df, existing, *a)
        monkeypatch.setattr(T, 'merge', merge_hook)
        monkeypatch.setattr(sys, 'argv', ['2_gcn_tracker.py', '--input', str(src), '--tracker', str(trk)])
        with pytest.raises(SystemExit, match='ghi ở nơi khác'):
            T.main()
        assert _ghi_chu(trk) == {'1_1': f'lần {len(lan)}', '1_2': ''}

    def test_kiem_soat_buoc2_chay_lai_giu_cot_vang(self, dia_ban_tam, tmp_path, monkeypatch):
        """CONTROL cho T1-106: Bước 2 chạy lại (main, chế độ máy) với nguồn đổi (diện tích 1_1 đổi, thêm 1_3, 1_2 không còn) giữ nguyên
        cột vàng đã nhập tay, ghi khác biệt vào 'Xung đột nguồn', có sao lưu."""
        cfg = dia_ban_tam
        trk = _so_may(cfg, '1_1', '1_2')
        tracker_io.apply_changes(trk, {'1_1': {'Ghi chú': 'nhập tay', 'Hồ sơ GCN/GT': '012345678901', 'Xác minh chủ': 'Đã xác minh',
                                               'Chủ sử dụng xác minh': 'Nguyễn Văn A'},
                                       '1_2': {'Tình trạng cấp GCN': 'Đã cấp'}}, backup_dir=tmp_path / 'bk')
        src = _nguon_xlsx(tmp_path / 'PHAN_LOAI_DAT.xlsx', [_dong_nguon('1_1', dt=120.0), _dong_nguon('1_3')])
        monkeypatch.setattr(sys, 'argv', ['2_gcn_tracker.py', '--input', str(src), '--tracker', str(trk)])
        T.main()
        rows, _ = tracker_io.load(trk)
        r = {x['Mã tờ-thửa']: x for x in rows}
        assert set(r) == {'1_1', '1_2', '1_3'}
        assert (r['1_1']['Ghi chú'], r['1_1']['Hồ sơ GCN/GT'], r['1_1']['Xác minh chủ'], r['1_1']['Diện tích']) == ('nhập tay', '012345678901', 'Đã xác minh', '100')
        assert r['1_2']['Tình trạng cấp GCN'] == 'Đã cấp' and r['1_3']['Xác minh chủ'] == 'Chưa xác minh'
        xd = pd.read_excel(trk, sheet_name=T.CONFLICT_SHEET, dtype=str)
        assert sorted(zip(xd['Mã tờ-thửa'], xd['Cột'])) == [('1_1', 'Diện tích'), ('1_2', '(dòng)')]
        assert list(cfg.THEO_DOI_BACKUP.glob('THEO_DOI_GCN_*.xlsx'))

    @pytest.mark.ma_nguon
    def test_T4_108_luu_so_tren_trang_dung_luc_buoc2_cli_ghi_de_TOCTOU_hai_tien_trinh(self, tmp_path):
        """T4-108: Bước 2 đọc sổ (read_existing), sao lưu, merge rồi ghi ĐÈ cả sổ; giữa đọc và ghi, trang Sổ theo dõi lưu (rào runner
        không thấy Bước 2 chạy từ terminal) → sửa tay vừa lưu bị bản merge từ dữ liệu cũ ghi đè, không nằm ở bản sao lưu nào.
        Hai tiến trình THẬT: Bước 2 CLI (cổng ngay trước write_tracker) và trang (tiến trình test) gọi tracker_io.apply_changes.
        MONG ĐỢI: sửa tay trên trang còn trong sổ sau khi Bước 2 xong."""
        root = tmp_path / 'root'
        config.tao_dia_ban('t', 'p', root=root)
        d = config.duong_dan(root, 't/p', root_mau=config.PROJECT_ROOT)
        so = _so_theo_doi(d['THEO_DOI_PATH'], DONG)
        nguon_b1 = _nguon_buoc1(config.thu_muc_dot('p1', d['DOT_DIR'])['PHAN_LOAI'] / config.PHAN_LOAI_FILE, DONG_MOI)
        driver = tmp_path / 'driver_b2.py'
        driver.write_text(DRIVER_BUOC2, encoding='utf-8')
        co, go = tmp_path / 'co', tmp_path / 'go'
        p = _tien_trinh(driver, root, 'MAY_T1', co, go, '--input', str(nguon_b1), '--dia-ban', 't/p')     # Bước 2 từ terminal
        _cho_co([p], co)                                                                                 # Bước 2 đã đọc sổ, chưa ghi
        assert tracker_io.apply_changes(so, {'1_1': {'Ghi chú': 'ghi tay trên trang'}}, backup_dir=d['THEO_DOI_BACKUP']) == 1
        assert _ghi_chu(so)['1_1'] == 'ghi tay trên trang'                                                # trang báo 'Đã lưu 1 thửa'
        go.touch()
        out, err = p.communicate(timeout=120)
        assert p.returncode == 0, f'Bước 2 mã {p.returncode}:\n{out[-800:]}\n{err[-1200:]}'
        ghi = _ghi_chu(so)
        sao_luu = {b.name: _ghi_chu(b).get('1_1') for b in d['THEO_DOI_BACKUP'].glob('*.xlsx')}
        assert '1_3' in ghi, 'Bước 2 chưa ghi thửa mới — kịch bản không đúng'
        assert ghi['1_1'] == 'ghi tay trên trang', f'sổ sau Bước 2: Ghi chú 1_1 = {ghi["1_1"]!r}; sao lưu: {sao_luu}'

    def test_buoc2_bi_dung_giua_luc_ghi_so_con_0_byte_khong_tu_khoi_phuc(self, tmp_path):
        """T1-303: write_tracker → wb.save(path) ghi THẲNG sổ; openpyxl mở ZipFile(path, 'w') nên sổ bị cắt về 0 byte trước khi ghi. Bấm
        Dừng (taskkill /F) hay mất điện lúc này → sổ với mọi cột vàng đã nhập hỏng.
        ĐÚNG mong đợi: sau khi bị ngắt, THEO_DOI_GCN.xlsx vẫn mở được và còn ô vàng (ghi file tạm + os.replace)."""
        TT = load_script('2_gcn_tracker.py')
        src = tmp_path / 'PHAN_LOAI_DAT.xlsx'
        cot = COT_NGUON
        with pd.ExcelWriter(src) as w:
            pd.DataFrame([[''] * len(cot), cot, ['1_1', 'TDP X', 1, 1, 'ODT', 'Đất ở tại đô thị', 100.0, 'Chủ Giả', 'Chủ Giả', 'TDP X']]
                         ).to_excel(w, sheet_name='Đất ở - Có chủ', index=False, header=False)
        so = tmp_path / 'theo_doi' / 'THEO_DOI_GCN.xlsx'
        so.parent.mkdir()
        df, c, _, _ = TT.merge(TT.read_source(src), None)
        TT.write_tracker(df, c, so)
        wb = openpyxl.load_workbook(so)                                   # người dùng đã nhập cột vàng
        ws = wb[TT.TRACKER_SHEET]
        hm = {o.value: i for i, o in enumerate(ws[1], 1)}
        ws.cell(2, hm['Xác minh chủ'], 'Đã xác minh')
        ws.cell(2, hm['Chủ sử dụng xác minh'], 'Chủ Giả Nhập Tay')
        wb.save(so)

        _giet_giua_luc_ghi(tmp_path, '2_gcn_tracker', HOOK_OPENPYXL_SAVE, ['--input', str(src), '--tracker', str(so)])

        sao_luu = sorted(so.parent.rglob('THEO_DOI_GCN_*.xlsx'))
        assert sao_luu, 'Bước 2 không sao lưu trước khi ghi'
        assert so.stat().st_size > 0, (f'sổ bị cắt về 0 byte (sao lưu {sao_luu[-1].name} có nhưng không tự khôi phục, '
                                       'không báo cho người dùng)')
        ws2 = openpyxl.load_workbook(so)[TT.TRACKER_SHEET]
        assert ws2.cell(2, hm['Chủ sử dụng xác minh']).value == 'Chủ Giả Nhập Tay'


# ======================================================================== từ test_rs_c2a_so_theo_doi.py
# ---------------------------------------------------------------- T2-209: đọc Sheet nằm ngoài try/except KhoLoi
def _trang_kho(kg, monkeypatch, mo=None):
    import streamlit as st
    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setattr(tracker_io, 'ket_noi_kho', mo or (lambda: kg.mo(viec='so_theo_doi')))
    st.cache_resource.clear()
    st.cache_data.clear()
    at = AppTest.from_file(str(PAGE), default_timeout=60)
    at.run()
    return at


# ---------------------------------------------------------------- T5-201 / T2-202: kết nối kho cũ sau nạp lại code + F5
def _trang_so_kho(kg, monkeypatch):
    T.chay_tren_kho(nguon(('1_1',), ('1_2',)))
    giu = {'lan': 0}

    def mo():
        giu['lan'] += 1
        giu['kb'] = kg.mo(viec='so_theo_doi')
        return giu['kb']
    at = _trang_kho(kg, monkeypatch, mo)
    assert not at.exception, at.exception
    assert any(c.value == 'Dòng 1–2 / 2' for c in at.caption)
    return at, giu


def _mat_mang(monkeypatch, k):
    """Kết nối kho (Kho của lượt trước, đang nằm trong st.cache_resource) gặp lỗi mạng như drive_rest._goi."""
    from kho.drive_rest import SO_LAN_THU

    def hong(*a, **kw):
        raise KhoMatKetNoi(f'Drive không phản hồi sau {SO_LAN_THU} lần thử (ConnectionError)')
    monkeypatch.setattr(k, 'thong_tin', hong)


@CAN_APPTEST
class TestC2aSoTheoDoi:
    """Rà soát C2a — trang Sổ theo dõi (ui/views/4_so_theo_doi.py, ui/core/tracker_io.py) không traceback, báo một câu có nguyên nhân + cách
    xử lý: Lưu xong ở chế độ máy mất câu 'Đã lưu' vì st.rerun() (T1-103, T2-303), Lưu dòng Mã tờ-thửa trống ra KeyError (T1-105, T2-312), sổ
    mất sheet THEO DÕI (T1-109), lỗi kho lúc đọc Sheet nằm ngoài try (T2-209), kết nối kho cũ sau nạp lại code (T5-201, T2-202).
    Chép từ bộ test tái lập của đợt rà soát (test_rs_t1a_so_theo_doi.py, test_rs_t2b_trang_vo.py, test_rs_t2_thong_bao.py,
    test_rs_t5_nap_lai.py), giữ ID trong tên hàm; `test_*control*` là rào chắn có sẵn (xanh trước và sau khi sửa) — control của T1-103 và
    T1-105 nằm ở test_rs_so_theo_doi.py::TestC1aSoTheoDoi (test_kiem_soat_kho_luu_xong_hien_thong_bao, test_kiem_soat_permission_error_giu_sua)."""

    giu_module_kho = test_rs_giao_dien.TestC2bKhoiDongLai.giu_module_kho
    kg = staticmethod(test_so_theo_doi_kho.kg)

    # ---------------------------------------------------------------- T1-103 / T2-303: st.success rồi st.rerun()
    def test_t1_103_luu_xong_khong_thay_thong_bao_da_luu(self, dia_ban_tam):
        """T1-103: chế độ máy st.success(...) rồi st.rerun() ngay → lượt mới không vẽ lại → người dùng không thấy 'Đã lưu n thửa…' (chế độ kho
        giữ qua session_state[BAO]). ĐÚNG: sau khi lưu, trang hiện thông báo đã lưu."""
        p = _so_may(dia_ban_tam, '1_1', '1_2')
        at = _mo_trang()
        at = _sua_o(at, {'0': {'Ghi chú': 'đã nhập'}})
        _nut(at, 'Lưu vào sổ theo dõi').click().run()
        assert not at.exception, at.exception
        rows, _ = tracker_io.load(p)
        assert rows[0]['Ghi chú'] == 'đã nhập'                                       # ghi thật đã xong
        assert any('Đã lưu' in s.value for s in at.success), 'không có thông báo Đã lưu sau khi lưu'

    def test_t2_303_success_roi_rerun_ngay_khong_bao_gio_hien(self, dia_ban_tam):
        """T2-303 (cùng gốc T1-103): bản hunter là mô hình thu nhỏ `st.success(); st.rerun()` — luôn đỏ vì không chạy mã trang; ở đây chạy
        trang thật. ĐÚNG: câu 'Đã lưu 1 thửa … sao lưu' hiện sau Lưu và còn ở lượt chạy lại kế tiếp (tới khi sửa tiếp), như chế độ kho."""
        _so_may(dia_ban_tam, '1_1', '1_2')
        at = _mo_trang()
        at = _sua_o(at, {'1': {'Ghi chú': 'nhập'}})
        _nut(at, 'Lưu vào sổ theo dõi').click().run()
        assert not at.exception, at.exception
        at.run()                                                                       # lượt bất kỳ sau đó (đổi lọc, bấm nút khác…)
        assert not at.exception, at.exception
        assert any(s.value.startswith('Đã lưu 1 thửa') and 'sao_luu' in s.value for s in at.success), [s.value for s in at.success]

    # ---------------------------------------------------------------- T1-105 / T2-312: chỉ bắt PermissionError
    def test_t1_105_luu_dong_khoa_trong_vo_trang(self, dia_ban_tam):
        """T1-105: sổ có dòng Mã tờ-thửa trống (dòng gõ tay dưới bảng trong Excel — hoặc dòng Tổng lọt vào từ Bước 1 trước khi sửa T1-104)
        → trang vẫn hiện dòng ấy (tracker_io.load) → sửa ô rồi Lưu → tracker_io.apply_changes ném KeyError('Không có thửa "" trong sổ theo
        dõi'), trang chỉ bắt PermissionError → traceback. ĐÚNG: không traceback, st.error rõ ràng, sửa còn trên bảng.
        (Khác bản hunter: dòng khóa trống dựng bằng openpyxl vì read_source đã lọc dòng thiếu Mã tờ-thửa — C1b, T1-104.)"""
        p = _so_may(dia_ban_tam, '1_1')
        wb = openpyxl.load_workbook(p)
        ws = wb[T.TRACKER_SHEET]
        hm = {c.value: i for i, c in enumerate(ws[1], 1)}
        ws.cell(ws.max_row + 1, hm['Ghi chú']).value = 'gõ tay dưới bảng'
        wb.save(p)
        rows, _ = tracker_io.load(p)
        assert [r['Mã tờ-thửa'] for r in rows] == ['1_1', '']                      # dòng khóa trống đã nằm trong sổ
        at = _mo_trang()
        at = _sua_o(at, {'1': {'Ghi chú': 'ghi vào dòng không mã'}})
        assert _co_chua_luu(at)
        _nut(at, 'Lưu vào sổ theo dõi').click().run()
        assert not at.exception, f'trang vỡ: {at.exception[0].message if at.exception else ""}'
        assert any(e.value.startswith('Không lưu được') and 'Mã tờ-thửa trống' in e.value for e in at.error), [e.value for e in at.error]
        assert _co_chua_luu(at)

    def test_t2_312_apply_changes_khoa_khong_co_bao_lam_moi(self, dia_ban_tam):
        """T2-312 (tầng hàm — AppTest không tạo được khe sổ đổi mà mtime giữ nguyên): khóa không còn trong sổ → KeyError có câu tiếng Việt
        nói cách xử lý (↻ Đọc lại), trang bắt và báo như T1-105."""
        p = _so_may(dia_ban_tam, '1_1')
        with pytest.raises(KeyError) as e:
            tracker_io.apply_changes(p, {'9_9': {'Ghi chú': 'x'}}, backup_dir=dia_ban_tam.THEO_DOI_BACKUP)
        assert 'Không có thửa "9_9"' in e.value.args[0] and '"↻ Đọc lại"' in e.value.args[0]

    # ---------------------------------------------------------------- T1-109: sổ không còn sheet THEO DÕI
    def test_t1_109_so_mat_sheet_theo_doi_vo_trang(self, dia_ban_tam):
        """T1-109: sheet 'THEO DÕI' bị đổi tên/xóa trong Excel → tracker_io.load wb[T.TRACKER_SHEET] ném KeyError ngay lúc nạp → traceback.
        ĐÚNG: st.error nêu sổ thiếu sheet THEO DÕI và cách xử lý, rồi dừng."""
        cfg = dia_ban_tam
        cfg.THEO_DOI_DIR.mkdir(parents=True, exist_ok=True)
        wb = openpyxl.Workbook()
        wb.active.title = 'Sheet1'
        wb.active.append(T.ALL_COLUMNS)
        wb.save(cfg.THEO_DOI_PATH)
        at = AppTest.from_file(str(PAGE), default_timeout=60)
        at.run()
        assert not at.exception, f'trang vỡ: {at.exception[0].message if at.exception else ""}'
        assert any(T.TRACKER_SHEET in e.value and 'không có sheet' in e.value for e in at.error), [e.value for e in at.error]

    def test_t2_209_so_theo_doi_kho_loi_doc_sheet_traceback(self, kg, monkeypatch):
        """T2-209: chỉ _ket_noi + so_kho nằm trong try/except KhoLoi; _load_kho (đọc Sheet) ở ngoài → mất mạng / hết hạn đăng nhập đúng lúc
        đọc sổ → traceback thay vì st.error. ĐÚNG: st.error 'Không đọc được sổ trên kho Drive: …'."""
        import streamlit as st
        T.chay_tren_kho(nguon(('1_1',), ('1_2',)))

        def mat_mang(*a, **kw):
            raise KhoMatKetNoi('Mất mạng khi đọc Sheet')
        monkeypatch.setattr(tracker_io, 'load_kho', mat_mang)
        try:
            at = _trang_kho(kg, monkeypatch)
            assert not at.exception, [e.value for e in at.exception]
            assert any(e.value.startswith('Không đọc được sổ trên kho Drive') for e in at.error), [e.value for e in at.error]
        finally:
            st.cache_resource.clear()
            st.cache_data.clear()

    @pytest.mark.ma_nguon
    def test_t5_201_so_theo_doi_loi_kho_sau_nap_lai_thanh_traceback(self, kg, monkeypatch, giu_module_kho):
        """T5-201: sau nạp lại code + F5, _ket_noi (cache_resource 30 phút) vẫn là Kho của module cũ → lỗi kho ném KhoLoi LỚP CŨ, `except
        KhoLoi` (lớp mới) không bắt → traceback. ĐÚNG: 'Không đọc được sổ trên kho Drive: …'. (Khác bản hunter: helper nạp lại đánh dấu
        kho.py đổi — kho.loi nằm trong nap_lai.BO_QUA từ C2b nên không còn bị gỡ.)"""
        import streamlit as st
        at, giu = _trang_so_kho(kg, monkeypatch)
        _mat_mang(monkeypatch, giu['kb'][0])          # lớp lỗi lấy TRƯỚC khi nạp lại (đúng như module cũ đang giữ)
        _nap_lai_nhu_app(monkeypatch)
        at.run()                                      # F5 / lượt kế tiếp
        try:
            assert not at.exception, f'trang vỡ: {at.exception[0].message if at.exception else ""}'
            assert any(e.value.startswith('Không đọc được sổ trên kho Drive:') for e in at.error) or any(c.value == 'Dòng 1–2 / 2' for c in at.caption)
        finally:
            st.cache_resource.clear()

    def test_t5_201_control_loi_kho_khong_nap_lai_hien_st_error(self, kg, monkeypatch):
        """Control: cùng lỗi mạng nhưng KHÔNG nạp lại code → except KhoLoi bắt được, trang báo st.error (rào có thật)."""
        import streamlit as st
        at, giu = _trang_so_kho(kg, monkeypatch)
        _mat_mang(monkeypatch, giu['kb'][0])
        tracker_io.quen_so_kho()                      # = hết 15 s nhớ phiên bản sổ (tracker_io.so_kho_nho): lượt sau hỏi lại kho
        at.run()
        try:
            assert not at.exception, at.exception
            assert any(e.value.startswith('Không đọc được sổ trên kho Drive:') and 'Drive không phản hồi' in e.value for e in at.error)
        finally:
            st.cache_resource.clear()

    @pytest.mark.ma_nguon
    def test_t2_202_so_theo_doi_nap_lai_code_mo_ket_noi_moi(self, kg, monkeypatch, giu_module_kho):
        """T2-202 (trang Sổ theo dõi): sau khi core/nap_lai gỡ gói kho và F5, trang phải mở kết nối mới bằng lớp Kho vừa nạp (như
        5_ban_do.py khóa theo id(lớp Kho)), không dùng tiếp (Kho, Bang) của module cũ trong st.cache_resource tới 30 phút."""
        import streamlit as st
        at, giu = _trang_so_kho(kg, monkeypatch)
        assert giu['lan'] == 1
        at.run()
        assert giu['lan'] == 1                        # lượt thường: dùng lại kết nối đã nhớ
        _nap_lai_nhu_app(monkeypatch)
        at.run()
        try:
            assert not at.exception, at.exception
            assert giu['lan'] == 2, 'sau nạp lại code trang vẫn dùng kết nối kho của module cũ'
        finally:
            st.cache_resource.clear()


# ======================================================================== từ test_rs_c1_rv.py (phần C: test_rv_4_, test_rv_5_…)
@CAN_APPTEST
class TestC1Rv:
    """Rà soát C1 — các phát hiện của reviewer độc lập trên nhánh C1 (RV-1…RV-5), giữ ID trong tên hàm. Chép và siết từ bộ kiểm của
    reviewer (rv_c1_fac8/tests/test_rv_kiem_c1.py): RV-1 đổi 'Bảng rà soát' sang bảng có cùng ID dòng, RV-2 thẻ thửa trang Bản đồ khi tab
    / máy khác vừa lưu, RV-3 ghi chú bị trùng kèm 'Đã kiểm', RV-4 Sổ theo dõi đổi tập dòng cùng lượt với ô vừa sửa, RV-5 đệm còn thửa đã
    bị xóa khỏi sổ. Chỉ dữ liệu giả, Drive giả + Sheets giả."""

    # ================================================================ RV-4, RV-5: Sổ theo dõi chế độ máy
    def test_rv_4_buoc2_them_thua_cung_luot_voi_o_vua_sua_khong_mat_o(self, dia_ban_tam):
        """RV-4: key bảng gồm dấu tập dòng đang hiện; Bước 2 ghi sổ thêm thửa 1_3 đúng lúc người dùng sửa ô của 1_2 (trình duyệt gửi theo
        bảng cũ) → bảng mới, trạng thái bảng cũ (chứa ô vừa sửa) không được đọc, ô của 1_2 mất lặng lẽ.
        ĐÚNG: ô của 1_2 vào đệm (hiện trên bảng, nằm trong 'thửa có thay đổi chưa lưu'); Lưu ghi cả hai thửa."""
        from core import tracker_io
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

    def test_rv_5_dem_con_thua_da_bi_xoa_khoi_so_thi_luu_phan_con_lai_va_bao(self, dia_ban_tam):
        """RV-5: đệm còn ô của thửa 1_2, rồi có người xóa dòng 1_2 trong Excel. Lỗi: Lưu ném KeyError (trang báo traceback), mọi ô trong
        đệm không ghi được, lần Lưu nào cũng lỗi. ĐÚNG: ghi các thửa còn trong sổ, báo 'Không còn trong sổ … 1_2', hết đệm."""
        from core import tracker_io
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


# ======================================================================== từ test_rs_c6_sau_review.py (phần SO: test_rv_4_…)
@CAN_APPTEST
class TestC6SauReview:
    """Rà soát C6 — các phát hiện của reviewer độc lập sau bản sửa C6 (RV-1 … RV-8).

    - RV-1: chế độ kho mỗi lượt đọc bản đồ một vùng tạm mới → MicroStation mồ côi của lượt bị giết (file PID ở vùng tạm cũ) không được lượt
      sau tắt. Mong đợi: lượt sau quét cả vùng tạm sót của bước Đọc bản đồ.
    - RV-2: _tat_mo_coi tắt PID ghi trong file chỉ vì PID đó đang là ustation.exe — PID tái cấp (mất điện, người dùng tự mở MicroStation)
      bị tắt nhầm. Mong đợi: ustation ra đời sau lúc ghi file thì chỉ xóa file.
    - RV-3: mỗi tiến trình một hồ sơ LibreOffice mới → ở thư mục sâu lần soffice đầu của MỌI tiến trình tự dừng 0xC0000409. Mong đợi: chạy
      lại một lần; câu "đường dẫn quá dài" chỉ khi đường dẫn hồ sơ thật sự dài.
    - RV-4 / RV-5 / RV-6: file ngoài phạm vi C6, làm ở đợt tích hợp (trước đó xfail strict): Sổ theo dõi max_entries=2 cho _load /
      _load_kho, tên sao lưu ra_soat / Bước 2 tới micro giây, JSON hồ sơ OCR (reparse_batch / process_ho_so) ghi nguyên tử qua ghi_json.
    - RV-7: kết quả đăng nhập lỗi giữ ở biến module → câu lỗi hiện ở mọi tab, F5 không bỏ được. Mong đợi: theo phiên đọc kết quả.
    - RV-8: load_values: TemporaryDirectory ném PermissionError khi dọn (file còn bị giữ) làm hỏng lần đọc đã xong. Mong đợi: bỏ qua lỗi dọn.

    Không giết tiến trình thật nào (taskkill bị chặn — ChanTaskkill), không mở MicroStation (máy giả), không gọi Drive thật (kg)."""

    # ---------------------------------------------------------------- RV-4 / RV-5 / RV-6: ngoài phạm vi C6, làm ở đợt tích hợp
    def test_rv_4_so_theo_doi_may_moi_lan_so_doi_ngoai_them_mot_ban_cache(self, dia_ban_tam):
        """RV-4 (cùng T5-103, trang Sổ theo dõi): sổ THEO_DOI_GCN.xlsx bị ghi ngoài trang N lần (Bước 2 chạy lại, tiến trình khác) →
        _load(path, mtime) giữ N+1 bản đầy đủ (rows + khóa tìm), chỉ mất khi chính trang Lưu. MONG ĐỢI: tối đa 2 bản."""
        p = _so_may(dia_ban_tam, '1_1', '1_2', '1_3')
        at = AppTest.from_file(str(PAGE), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        for i in range(1, 6):
            t = p.stat().st_mtime + 10 * i
            os.utime(p, (t, t))
            at.run()
            assert not at.exception, at.exception
        muc = _cac_muc('_load')
        assert len(muc) <= 2, f'_load giữ {len(muc)} bản của cùng một sổ'
