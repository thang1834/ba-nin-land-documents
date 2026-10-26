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
    t = tien_trinh.doc_tien_do(LOG_B4, giay_troi=120)
    assert (t['i'], t['n']) == (2, 66) and t['pha'].startswith('Đọc và OCR 66 hồ sơ') and not t['xong']
    assert abs(t['eta_giay'] - 120 / 2 * 64) < 1e-6 and '2/66 hồ sơ' in t['thong_diep'] and 'còn khoảng' in t['thong_diep']
    t0 = tien_trinh.doc_tien_do(LOG_B4.split('[2]')[0])
    assert t0['i'] is None and t0['thong_diep'].startswith('Tiếp nhận')
    xong = LOG_B4 + "\n✅ HOÀN THÀNH OCR (kết quả cần người đối chiếu ảnh trước khi xuất báo cáo)\n📁 C:\\x\n   PDF hợp lệ 130 / bỏ qua 0 / lỗi 0; hồ sơ 66\n--- kết thúc, mã thoát 0 ---"
    assert tien_trinh.doc_tien_do(xong)['xong']
    tt = tien_trinh.tom_tat_log(xong)
    assert tt['ma_thoat'] == 0 and tt['ket_qua'][0].startswith('✅ HOÀN THÀNH') and any('PDF hợp lệ 130' in x for x in tt['ket_qua'])
    assert tt['loi'] == ['✗ P 684102: P 684102-GCN.pdf trang 3 — chưa OCR: hết giờ']
    # thoát vì ngoại lệ Python: lấy cả dòng cuối traceback "TênLỗi: thông điệp" (trước đây khung lỗi chỉ hiện "Traceback …")
    gay = 'a\nTraceback (most recent call last):\n  File "x.py", line 1\nRuntimeError: LibreOffice không trả lời sau 300 s\n--- kết thúc, mã thoát 1 ---'
    assert tien_trinh.tom_tat_log(gay)['loi'] == ['Traceback (most recent call last):', 'RuntimeError: LibreOffice không trả lời sau 300 s']
    assert tien_trinh.tom_tat_log('   · P 1-GCN.pdf trang 1: 12.0s\n   Error: x')['loi'] == ['Error: x']   # dòng thường không bị bắt nhầm


def test_dinh_dang_giay_va_uoc():
    assert tien_trinh.dinh_dang_giay(45) == '45 giây' and tien_trinh.dinh_dang_giay(125) == '2 phút 5 giây'
    assert tien_trinh.dinh_dang_giay(1500) == '25 phút' and tien_trinh.dinh_dang_giay(3900) == '1 giờ 5 phút'
    assert tien_trinh.uoc_thoi_gian_ocr(287, 16) == 287 * 12 / 64 and tien_trinh.uoc_thoi_gian_ocr(0, 4) == 0


def test_trang_thai_dot_va_lich_su(dia_ban_tam, tmp_path):
    cfg = dia_ban_tam
    assert tien_trinh.trang_thai_dot('d1') == {0: None, 1: 'chua', 2: 'chua', 3: 'chua', 4: 'chua', 5: 'chua'}
    td = cfg.thu_muc_dot('d1')
    td['PHAN_LOAI'].mkdir(parents=True); (td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).write_bytes(b'')
    td['HO_SO'].mkdir(parents=True)
    (td['BAO_CAO']).mkdir(parents=True); (td['BAO_CAO'] / 'bc.xlsx').write_bytes(b'')
    cfg.THEO_DOI_DIR.mkdir(parents=True); cfg.THEO_DOI_PATH.write_bytes(b'')
    tt = tien_trinh.trang_thai_dot('d1')
    assert tt[1] == 'xong' and tt[2] == 'xong' and tt[3] == 'chua' and tt[4] == 'dang' and tt[5] == 'xong'
    td['TONG_KET'].write_text('{}')
    assert tien_trinh.trang_thai_dot('d1')[4] == 'xong' and tien_trinh.bieu_tuong('xong') == '✓'
    # lịch sử log
    d = tmp_path / 'logs'
    d.mkdir()
    (d / '20261024_001337_4_ocr_processor.log').write_text('a\n--- kết thúc, mã thoát 1 ---\n', encoding='utf-8')
    (d / '20261024_002417_0_kiem_tra.log').write_text('✅ ok\n--- kết thúc, mã thoát 0 ---\n', encoding='utf-8')
    (d / '20261024_003000_0_kiem_tra.log').write_text('=' * 20 + '\nBƯỚC 0: KIỂM TRA TRƯỚC KHI CHẠY — LUỒNG HỒ SƠ QUÉT (Bước 4 → 5)\n'
                                                      + '=' * 20 + '\n✅ ok\n--- kết thúc, mã thoát 0 ---\n', encoding='utf-8')
    ls = tien_trinh.lich_su_log(d)
    assert [x['script'] for x in ls] == ['0_kiem_tra', '0_kiem_tra', '4_ocr_processor'] and [x['ma_thoat'] for x in ls] == [0, 0, 1]
    assert [x['luong'] for x in ls] == ['ocr', None, None]           # luồng chỉ đọc được từ tiêu đề log Bước 0 chạy theo luồng
    assert ls[1]['buoc'] == 0 and ls[1]['luc'].hour == 0 and ls[1]['luc'].minute == 24
    assert tien_trinh.lich_su_log(tmp_path / 'khong') == []
