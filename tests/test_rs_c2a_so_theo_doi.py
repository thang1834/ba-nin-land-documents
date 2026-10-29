"""Rà soát C2a — trang Sổ theo dõi (ui/views/4_so_theo_doi.py, ui/core/tracker_io.py) không traceback, báo một câu có nguyên nhân + cách
xử lý: Lưu xong ở chế độ máy mất câu 'Đã lưu' vì st.rerun() (T1-103, T2-303), Lưu dòng Mã tờ-thửa trống ra KeyError (T1-105, T2-312), sổ
mất sheet THEO DÕI (T1-109), lỗi kho lúc đọc Sheet nằm ngoài try (T2-209), kết nối kho cũ sau nạp lại code (T5-201, T2-202).
Chép từ bộ test tái lập của đợt rà soát (test_rs_t1a_so_theo_doi.py, test_rs_t2b_trang_vo.py, test_rs_t2_thong_bao.py,
test_rs_t5_nap_lai.py), giữ ID trong tên hàm; `test_*control*` là rào chắn có sẵn (xanh trước và sau khi sửa) — control của T1-103 và
T1-105 nằm ở test_rs_c1a_so_theo_doi.py (test_kiem_soat_kho_luu_xong_hien_thong_bao, test_kiem_soat_permission_error_giu_sua)."""

import sys

import openpyxl
import pytest

from kho.loi import KhoMatKetNoi
from test_rs_c1a_so_theo_doi import PAGE, ROOT, T, _co_chua_luu, _mo_trang, _nut, _so_may, _sua_o
from test_rs_c2b_khoi_dong_lai import _nap_lai_nhu_app, giu_module_kho  # noqa: F401 — fixture trả lại module kho sau test
from test_so_theo_doi_kho import kg, nguon  # noqa: F401 — fixture Drive + Sheets giả

sys.path.insert(0, str(ROOT / 'ui'))
from core import tracker_io  # noqa: E402

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest


# ---------------------------------------------------------------- T1-103 / T2-303: st.success rồi st.rerun()
def test_t1_103_luu_xong_khong_thay_thong_bao_da_luu(dia_ban_tam):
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


def test_t2_303_success_roi_rerun_ngay_khong_bao_gio_hien(dia_ban_tam):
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
def test_t1_105_luu_dong_khoa_trong_vo_trang(dia_ban_tam):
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


def test_t2_312_apply_changes_khoa_khong_co_bao_lam_moi(dia_ban_tam):
    """T2-312 (tầng hàm — AppTest không tạo được khe sổ đổi mà mtime giữ nguyên): khóa không còn trong sổ → KeyError có câu tiếng Việt
    nói cách xử lý (↻ Đọc lại), trang bắt và báo như T1-105."""
    p = _so_may(dia_ban_tam, '1_1')
    with pytest.raises(KeyError) as e:
        tracker_io.apply_changes(p, {'9_9': {'Ghi chú': 'x'}}, backup_dir=dia_ban_tam.THEO_DOI_BACKUP)
    assert 'Không có thửa "9_9"' in e.value.args[0] and '"↻ Đọc lại"' in e.value.args[0]


# ---------------------------------------------------------------- T1-109: sổ không còn sheet THEO DÕI
def test_t1_109_so_mat_sheet_theo_doi_vo_trang(dia_ban_tam):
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


def test_t2_209_so_theo_doi_kho_loi_doc_sheet_traceback(kg, monkeypatch):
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
    assert any('2 thửa' in c.value for c in at.caption)
    return at, giu


def _mat_mang(monkeypatch, k):
    """Kết nối kho (Kho của lượt trước, đang nằm trong st.cache_resource) gặp lỗi mạng như drive_rest._goi."""
    from kho.drive_rest import SO_LAN_THU

    def hong(*a, **kw):
        raise KhoMatKetNoi(f'Drive không phản hồi sau {SO_LAN_THU} lần thử (ConnectionError)')
    monkeypatch.setattr(k, 'thong_tin', hong)


@pytest.mark.ma_nguon
def test_t5_201_so_theo_doi_loi_kho_sau_nap_lai_thanh_traceback(kg, monkeypatch, giu_module_kho):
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
        assert any(e.value.startswith('Không đọc được sổ trên kho Drive:') for e in at.error) or any('2 thửa' in c.value for c in at.caption)
    finally:
        st.cache_resource.clear()


def test_t5_201_control_loi_kho_khong_nap_lai_hien_st_error(kg, monkeypatch):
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
def test_t2_202_so_theo_doi_nap_lai_code_mo_ket_noi_moi(kg, monkeypatch, giu_module_kho):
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
