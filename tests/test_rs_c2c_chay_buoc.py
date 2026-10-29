"""Rà soát C2c — trang Chạy bước (ui/trang/chay_buoc.py, ui/core/commands.py): máy 1 nhân (T2-101), khối Sẵn sàng? Bước 5 với bảng
rà soát hỏng (T2-102), Lịch sử chạy khi log bị xóa giữa lúc liệt kê và lúc đọc (T2-108), ô Mã phiên mới (T8-105). Dữ liệu giả trên
thư mục tạm (dia_ban_tam)."""

import os
import sys
from pathlib import Path

import pytest

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import tien_trinh  # noqa: E402

PAGES = ROOT / 'ui' / 'views'


def _loi(at):
    return [e.value for e in at.exception]


@pytest.mark.parametrize('n_cpu', [1, None])
def test_t2_101_slider_song_song_may_mot_nhan_khong_vo_trang(dia_ban_tam, monkeypatch, n_cpu):
    """T2-101: máy 1 nhân, hoặc os.cpu_count() trả None (máy ảo / container): slider 'Hồ sơ xử lý song song' min = max = 1 →
    StreamlitInvalidMinMaxError. ĐÚNG: trang Bước 4 vẫn vẽ (caption '1 hồ sơ một lúc'), lệnh chạy với 1 hồ sơ."""
    monkeypatch.setattr(os, 'cpu_count', lambda: n_cpu)
    at = AppTest.from_file(str(PAGES / '2_luong_ocr.py'), default_timeout=60)
    at.run()
    assert not at.exception, _loi(at)
    at.segmented_control(key='ocr_stage_sel').set_value(4).run()
    assert not at.exception, _loi(at)
    assert any(m.value.startswith('#### Bước 4') for m in at.markdown)
    assert any('1 hồ sơ một lúc' in c.value for c in at.caption), [c.value for c in at.caption]


@pytest.mark.parametrize('kieu_hong', ['nua_file', 'thieu_sheet'])
def test_t2_102_san_sang_buoc5_bang_ra_soat_hong_khong_vo_trang(dia_ban_tam, kieu_hong):
    """T2-102: phiên Bước 4 đã xong nhưng ra_soat.xlsx hỏng (ghi dở) hoặc bị lưu đè bằng file không có sheet 'Rà soát'. ĐÚNG: khối
    "Sẵn sàng?" của Bước 5 báo ❌ không đọc được bảng rà soát kèm cách dựng lại, trang vẫn vẽ (trước: traceback BadZipFile, hoặc
    SystemExit của read_review làm trang cụt sau 'Sẵn sàng?')."""
    td = dia_ban_tam.thu_muc_dot('p1')
    td['HO_SO'].mkdir(parents=True)
    td['MANIFEST'].write_text('{}', encoding='utf-8')
    td['TONG_KET'].write_text('{}', encoding='utf-8')
    if kieu_hong == 'nua_file':
        td['RA_SOAT'].write_bytes(b'PK\x03\x04 nua file xlsx bi cat khi dang ghi')
    else:
        import openpyxl
        wb = openpyxl.Workbook()
        wb.active.title = 'Sheet1'
        wb.save(td['RA_SOAT'])
    at = AppTest.from_file(str(PAGES / '2_luong_ocr.py'), default_timeout=60)
    at.run()
    assert not at.exception, _loi(at)
    at.segmented_control(key='ocr_stage_sel').set_value(5).run()
    assert not at.exception, _loi(at)
    assert any(e.label == 'Log' for e in at.expander), ('trang cụt, không báo lỗi', [m.value for m in at.markdown])
    loi = [m.value for m in at.markdown if m.value.startswith('❌') and 'rà soát' in m.value]
    assert loi and 'Chỉ tạo lại bảng rà soát' in loi[0], [m.value for m in at.markdown]


def test_t2_108_lich_su_chay_log_bi_xoa_giua_liet_ke_va_doc(dia_ban_tam, monkeypatch):
    """T2-108: mục Lịch sử chạy đọc read_bytes() cho tới 20 file log ở MỌI lượt vẽ; file bị xóa / dọn giữa lúc liệt kê và lúc đọc →
    FileNotFoundError. ĐÚNG: nút Tải chỉ đọc file khi bấm (truyền hàm cho download_button), trang vẫn vẽ."""
    d = dia_ban_tam.HE_THONG_LOG_UI
    d.mkdir(parents=True, exist_ok=True)
    (d / '20261029_100000_1_process_land_data.log').write_text('[1] x\n--- kết thúc, mã thoát 0 ---\n', encoding='utf-8')
    goc = tien_trinh.lich_su_log

    def liet_ke_roi_mat_file(thu_muc, n=20):
        ls = goc(thu_muc, n)
        for x in ls:
            x['file'].unlink()                  # dọn log đúng giữa liệt kê và read_bytes
        return ls
    monkeypatch.setattr(tien_trinh, 'lich_su_log', liet_ke_roi_mat_file)
    at = AppTest.from_file(str(PAGES / '1_luong_excel.py'), default_timeout=60)
    at.run()
    assert not at.exception, _loi(at)


def test_t2_108_control_tai_log_hien_tai_file_mat_khong_vo(dia_ban_tam, monkeypatch, tmp_path):
    """Control (xanh trước và sau): status['log_file'] trỏ file đã bị xóa → nút ⬇ Tải .log bị bỏ (except OSError), trang vẫn vẽ."""
    from core.runner import get_runner
    r = get_runner()
    monkeypatch.setattr(r, 'is_running', lambda: False)
    monkeypatch.setattr(r, 'tail', lambda n=400: '--- kết thúc, mã thoát 0 ---')
    monkeypatch.setattr(r, 'status', lambda: {'running': False, 'label': 'Bước 1 — Gộp, lọc, phân loại', 'elapsed': '0 phút 3 giây',
                                              'argv': ['1_process_land_data.py', '--dot', 'p1'], 'returncode': 0,
                                              'log_file': str(tmp_path / 'da_xoa.log')})
    at = AppTest.from_file(str(PAGES / '1_luong_excel.py'), default_timeout=60)
    at.run()
    assert not at.exception, _loi(at)
    assert not any(b.proto.label == '⬇ Tải .log' for b in at.get('download_button'))


@pytest.mark.parametrize('ma', ['29/10', '..', 'C:\\ngoai', 'a\\b', 'phien?1', ''])
def test_t8_105_o_ma_phien_moi_tu_choi_ma_khong_hop_le(dia_ban_tam, ma):
    """T8-105: ô 'Mã phiên mới' nhận mã '29/10' (gõ ngày theo thói quen), '..', đường dẫn tuyệt đối… ĐÚNG: báo lỗi ngay ở ô, không dựng
    lệnh, trang không traceback (thu_muc_dot từ chối mã đó)."""
    at = AppTest.from_file(str(PAGES / '1_luong_excel.py'), default_timeout=60)
    at.run()
    at.text_input(key='excel_ma_dot_moi').set_value(ma).run()
    assert not at.exception, _loi(at)
    assert any('Mã phiên' in e.value for e in at.error), [e.value for e in at.error]
    assert not any(b.label == '▶ Chạy' for b in at.button)
