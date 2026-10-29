"""Rà soát C1a — Sổ theo dõi: ô vàng đã sửa chưa lưu không mất khi gõ ô Tìm / đổi lọc / đổi trang (T1-101), khi sổ bị ghi ngoài trên
máy (T1-102) hay phiên bản Google Sheet trên kho đổi (T1-107). Chép từ bộ test tái lập của đợt rà soát (test_rs_t1a_so_theo_doi.py),
giữ ID trong tên hàm; `test_kiem_soat_*` là rào chắn có sẵn (xanh trước và sau khi sửa).

Sửa ô trên st.data_editor trong AppTest (1.66.1 không có accessor data_editor): gửi WidgetStates với id phần tử của editor
(proto.id) và giá trị JSON đúng định dạng DataEditorSerde — chính là gói trình duyệt gửi khi người dùng sửa một ô.
"""

import json
import os
import sys
from pathlib import Path

import pytest

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest

import streamlit as st  # noqa: E402
from streamlit.proto.WidgetStates_pb2 import WidgetStates  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import tracker_io  # noqa: E402
from core.runner import get_runner  # noqa: E402
from test_so_theo_doi_kho import BINH, SO, kg, nguon  # noqa: E402,F401  (fixture kg + nguồn giả của bộ test kho)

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


# ---------------------------------------------------------------- đệm sửa (thuần Python)

def test_t1_101_gop_sua_giu_gia_tri_luc_bat_dau_sua_bo_o_tra_ve_cu_va_doi_ngoai():
    """tracker_io.gop_sua: ô sửa lần đầu nhớ giá trị đang có trong sổ; sửa tiếp ô đó giữ giá trị lúc bắt đầu; sửa trả về đúng giá trị
    trong sổ thì bỏ khỏi đệm. doi_ngoai: sổ nạp lại có ô đang sửa đổi khác giá trị lúc bắt đầu → báo đúng ô đó."""
    rows = [{'Mã tờ-thửa': '1_1', 'Ghi chú': '', 'Số CCCD': '1'}, {'Mã tờ-thửa': '1_2', 'Ghi chú': 'cũ', 'Số CCCD': ''}]
    sua = {}
    hien = [dict(r) for r in rows]
    tracker_io.gop_sua(sua, rows, hien, [{**hien[0], 'Ghi chú': 'a'}, {**hien[1], 'Ghi chú': 'b'}])
    assert sua == {'1_1': {'Ghi chú': ('', 'a')}, '1_2': {'Ghi chú': ('cũ', 'b')}}
    hien = [{**hien[0], 'Ghi chú': 'a'}, {**hien[1], 'Ghi chú': 'b'}]
    tracker_io.gop_sua(sua, rows, hien, [{**hien[0], 'Ghi chú': 'a2', 'Số CCCD': '2'}, {**hien[1], 'Ghi chú': 'cũ'}])
    assert sua == {'1_1': {'Ghi chú': ('', 'a2'), 'Số CCCD': ('1', '2')}}
    assert tracker_io.doi_ngoai(sua, rows) == []
    moi = [{**rows[0], 'Số CCCD': '9'}, rows[1]]                                       # ai đó ghi ô đang sửa ở nơi khác
    assert tracker_io.doi_ngoai(sua, moi) == [('1_1', 'Số CCCD')]
    tracker_io.gop_sua(sua, [{**rows[0], 'Ghi chú': 'a2'}, rows[1]], hien, hien)       # sổ đã có đúng giá trị mới → hết sửa ô đó
    assert sua == {'1_1': {'Số CCCD': ('1', '2')}}


# ---------------------------------------------------------------- T1-101: key editor gồm bộ lọc + ô tìm + trang

def test_t1_101_go_o_tim_mat_sua_chua_luu(dia_ban_tam):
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


def test_t1_101_doi_loc_an_dong_dang_sua_roi_quay_lai_van_con_va_luu_ca_dem(dia_ban_tam):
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


def test_t1_101_lam_moi_bo_dem(dia_ban_tam):
    """T1-101 (bổ sung): bấm 'Làm mới từ file' bỏ các ô chưa lưu (đệm và trạng thái bảng), bảng về nội dung sổ."""
    _so_may(dia_ban_tam, '1_1', '1_2')
    at = _mo_trang()
    at = _sua_o(at, {'0': {'Ghi chú': 'bỏ đi'}})
    assert _co_chua_luu(at)
    _nut(at, 'Làm mới từ file').click().run()
    assert not at.exception, at.exception
    assert not _co_chua_luu(at) and at.dataframe[0].value['Ghi chú'].tolist() == ['', '']


# ---------------------------------------------------------------- T1-102: nhãn mtime trong key (chế độ máy)

def test_t1_102_file_doi_mtime_mat_sua_khong_bao(dia_ban_tam):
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


def test_t1_102_o_dang_sua_bi_ghi_ngoai_thi_bao_khong_de(dia_ban_tam, tmp_path):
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


def test_t1_107_kho_phien_ban_sheet_doi_mat_sua_chua_luu(kg, monkeypatch):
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


def test_t1_107_kho_luu_ke_gia_tri_luc_bat_dau_sua_bao_o_nguoi_khac_vua_sua(kg, monkeypatch):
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


def test_kiem_soat_kho_luu_xong_hien_thong_bao(kg, monkeypatch):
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

def test_kiem_soat_rao_runner_buoc2_dang_chay_giu_sua(dia_ban_tam, monkeypatch):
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


def test_kiem_soat_permission_error_giu_sua(dia_ban_tam, monkeypatch):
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
