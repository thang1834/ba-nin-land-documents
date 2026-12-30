"""ui/core/tien_trinh.py: trạng thái đợt cho stepper, đọc tiến độ từ log Bước 4, tóm tắt log, lịch sử log, ước thời gian."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import tien_trinh  # noqa: E402

LOG_B4 = """================================================================================
BƯỚC 4: TIẾP NHẬN VÀ OCR HỒ SƠ QUÉT
================================================================================
   Địa bàn: bac_ninh/viet_yen — phiên: d1 → x

[1] Tiếp nhận x → y (mỗi hồ sơ một thư mục)
   PDF hợp lệ: 130 → 66 hồ sơ (64 đủ GCN+GT, 2 chỉ có GT); bỏ qua: 0; lỗi: 0

[2] Đọc và OCR 66 hồ sơ (16 tiến trình song song)...
   · P 684102-GCN.pdf trang 2: 42.3s combo-9router:bat-lin, xoay 270°
   ✗ P 684102: P 684102-GCN.pdf trang 3 — chưa OCR: hết giờ
   • [1/66] N 760153: GCN 1 file, GT 1 file → 3 dòng người–thửa; vấn đề: 6  (44 s, tổng 0.7 phút)
   • [2/66] N 760154: GCN 1 file, GT 1 file → 2 dòng người–thửa; vấn đề: 4  (50 s, tổng 0.9 phút)
"""


def test_doc_tien_do_va_tom_tat():
    t = tien_trinh.parse_progress_log(LOG_B4, elapsed_seconds=120)
    assert (t['i'], t['n']) == (2, 66) and t['pha'].startswith('Đọc và OCR 66 hồ sơ') and not t['xong']
    assert abs(t['eta_giay'] - 120 / 2 * 64) < 1e-6 and '2/66 hồ sơ' in t['thong_diep'] and 'còn khoảng' in t['thong_diep']
    t0 = tien_trinh.parse_progress_log(LOG_B4.split('[2]')[0])
    assert t0['i'] is None and t0['thong_diep'].startswith('Tiếp nhận')
    xong = LOG_B4 + "\n✅ HOÀN THÀNH OCR (kết quả cần người đối chiếu ảnh trước khi xuất báo cáo)\n📁 C:\\x\n   PDF hợp lệ 130 / bỏ qua 0 / lỗi 0; hồ sơ 66\n--- kết thúc, mã thoát 0 ---"
    assert tien_trinh.parse_progress_log(xong)['xong']
    tt = tien_trinh.summarize_log(xong)
    assert tt['ma_thoat'] == 0 and tt['ket_qua'][0].startswith('✅ HOÀN THÀNH') and any('PDF hợp lệ 130' in x for x in tt['ket_qua'])
    assert tt['loi'] == ['✗ P 684102: P 684102-GCN.pdf trang 3 — chưa OCR: hết giờ']
    # thoát vì ngoại lệ Python: lấy cả dòng cuối traceback "TênLỗi: thông điệp" (trước đây khung lỗi chỉ hiện "Traceback …")
    gay = 'a\nTraceback (most recent call last):\n  File "x.py", line 1\nRuntimeError: LibreOffice không trả lời sau 300 s\n--- kết thúc, mã thoát 1 ---'
    assert tien_trinh.summarize_log(gay)['loi'] == ['Traceback (most recent call last):', 'RuntimeError: LibreOffice không trả lời sau 300 s']
    assert tien_trinh.summarize_log('   · P 1-GCN.pdf trang 1: 12.0s\n   Error: x')['loi'] == ['Error: x']   # dòng thường không bị bắt nhầm




def test_dinh_dang_giay_va_uoc():
    assert tien_trinh.format_duration(45) == '45 giây' and tien_trinh.format_duration(125) == '2 phút 5 giây'
    assert tien_trinh.format_duration(1500) == '25 phút' and tien_trinh.format_duration(3900) == '1 giờ 5 phút'
    assert tien_trinh.estimate_ocr_seconds(287, 16) == 287 * 12 / 64 and tien_trinh.estimate_ocr_seconds(0, 4) == 0


def test_trang_thai_dot(dia_ban_tam, tmp_path):
    cfg = dia_ban_tam
    assert tien_trinh.batch_stage_status('d1') == {0: None, 1: 'chua', 2: 'chua', 4: 'chua', 5: 'chua'}     # Bước 3 gỡ 16/11/2026
    td = cfg.batch_folder('d1')
    td['CLASSIFICATION'].mkdir(parents=True); (td['CLASSIFICATION'] / cfg.CLASSIFICATION_FILE).write_bytes(b'')
    td['DOSSIER'].mkdir(parents=True)
    (td['REPORT']).mkdir(parents=True); (td['REPORT'] / 'bc.xlsx').write_bytes(b'')
    cfg.TRACKING_DIR.mkdir(parents=True); cfg.TRACKING_PATH.write_bytes(b'')
    tt = tien_trinh.batch_stage_status('d1')
    assert tt[1] == 'xong' and tt[2] == 'xong' and 3 not in tt and tt[4] == 'dang' and tt[5] == 'xong'
    td['SUMMARY'].write_text('{}')
    assert tien_trinh.batch_stage_status('d1')[4] == 'xong' and tien_trinh.status_symbol('xong') == '✓'


def test_trang_thai_bao_cao_cu(dia_ban_tam):
    """Bước 5 'cu' (14/11/2026): phiên dùng lâu dài, bảng rà soát (mọi ra_soat*) đổi sau báo cáo mới nhất quá 60 giây → báo cáo cũ (màu cam);
    trong 60 giây hay báo cáo mới hơn → 'xong'; file khóa Excel ~$ không tính là báo cáo; tong_ket.json mới hơn không làm báo cáo cũ."""
    import os
    cfg = dia_ban_tam
    td = cfg.batch_folder('ocr_x')
    td['REPORT'].mkdir(parents=True)
    bc, rs, moi = td['REPORT'] / 'BaoCao.xlsx', td['BATCH'] / 'ra_soat.xlsx', td['BATCH'] / 'ra_soat_moi_20261114_090000.xlsx'
    for f in (bc, rs, td['SUMMARY']):
        f.write_bytes(b'x')
    t = 1_800_000_000
    os.utime(bc, (t, t)); os.utime(rs, (t + 30, t + 30)); os.utime(td['SUMMARY'], (t + 999, t + 999))
    assert tien_trinh.batch_stage_status('ocr_x')[5] == 'xong'
    moi.write_bytes(b'x'); os.utime(moi, (t + 61, t + 61))
    assert tien_trinh.batch_stage_status('ocr_x')[5] == 'cu'
    (td['REPORT'] / '~$BaoCao2.xlsx').write_bytes(b'x'); os.utime(td['REPORT'] / '~$BaoCao2.xlsx', (t + 500, t + 500))
    assert tien_trinh.batch_stage_status('ocr_x')[5] == 'cu'
    bc2 = td['REPORT'] / 'BaoCao2.xlsx'
    bc2.write_bytes(b'x'); os.utime(bc2, (t + 100, t + 100))
    assert tien_trinh.batch_stage_status('ocr_x')[5] == 'xong'
    mau, bt, chu = tien_trinh.STAGE_STATUS_STYLES['cu']
    assert (mau, bt) == ('orange', 'schedule') and 'Báo cáo cũ' in chu
