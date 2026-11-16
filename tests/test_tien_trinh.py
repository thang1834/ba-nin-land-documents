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


LOG_KHO = ['[kho] Chạy 4_ocr_processor.py trên kho Drive — địa bàn t/p, phiên d1',
           '[kho] Người làm: an@gmail.com trên máy MAY_A; vùng tạm C:\\GTDD_TAM\\x',
           '[kho] ✓ Giữ khóa: t/p:phien_d1_ocr',
           '[kho] ✓ Kéo về 130 file',
           *LOG_B4.strip().split('\n'),
           '[kho] Script xong, mã thoát 0',
           '[kho] ⚠ Đẩy lên: 140 tạo, 1 XUNG ĐỘT (kho đã đổi, đẩy bản riêng)',
           '[kho]    ⚠ t/p/dot/d1/x.json: XUNG ĐỘT (kho đã đổi, đẩy bản riêng) → t/p/dot/d1/x (xung đột MAY_A).json',
           '[kho] ✓ Kiểm trên kho: khớp',
           '[kho] ✓ Đề nghị chuyển 141 file/thư mục mới về tài khoản kho']


def test_doc_tien_do_pha_bo_chay_kho():
    """Việc chạy qua bộ chạy kho: pha Kéo về / Chạy / Đẩy lên / Kiểm từ dòng mốc [kho] (trước đây chỉ đọc dòng [k] của script nên lúc
    kéo / đẩy / kiểm vẫn hiện pha cuối của script); pha Chạy giữ tiến độ của script."""
    def pha(n):
        return tien_trinh.doc_tien_do(LOG_KHO[:n], giay_troi=120, kho=True)
    assert tien_trinh.doc_tien_do('', kho=True)['pha_kho'] == 'keo'                       # vừa bấm Chạy, chưa có dòng nào
    t = pha(3)
    assert t['pha_kho'] == 'keo' and t['thong_diep'] == 'kéo đầu vào từ kho về máy'
    t = pha(LOG_KHO.index('[kho] Script xong, mã thoát 0'))
    assert t['pha_kho'] == 'chay' and (t['i'], t['n']) == (2, 66) and t['thong_diep'].startswith('2/66 hồ sơ — còn khoảng')
    t = pha(LOG_KHO.index('[kho] Script xong, mã thoát 0') + 1)
    assert t['pha_kho'] == 'day' and t['thong_diep'] == 'đẩy kết quả lên kho' and (t['i'], t['n']) == (2, 66)
    assert pha(LOG_KHO.index('[kho] ✓ Kiểm trên kho: khớp'))['pha_kho'] == 'kiem'         # dòng con "[kho]    ⚠ …" không đổi pha
    t = pha(len(LOG_KHO))
    assert t['pha_kho'] == 'don' and t['thong_diep'] == 'ghi trạng thái phiên, dọn vùng tạm'
    giua = LOG_B4.split('\n')[6:]                     # script in nhiều: dòng đầu của bộ chạy đã trôi khỏi đoạn log đang xem
    assert tien_trinh.doc_tien_do(giua, kho=True)['pha_kho'] == 'chay'
    assert tien_trinh.doc_tien_do(giua)['pha_kho'] is None and tien_trinh.doc_tien_do(LOG_B4)['pha_kho'] is None   # chạy trên máy
    assert tien_trinh.thanh_pha_kho('keo') == '● Kéo về → ○ Chạy → ○ Đẩy lên → ○ Kiểm'
    assert tien_trinh.thanh_pha_kho('day') == '✓ Kéo về → ✓ Chạy → ● Đẩy lên → ○ Kiểm'
    assert tien_trinh.thanh_pha_kho('don') == '✓ Kéo về → ✓ Chạy → ✓ Đẩy lên → ✓ Kiểm'


def test_dinh_dang_giay_va_uoc():
    assert tien_trinh.dinh_dang_giay(45) == '45 giây' and tien_trinh.dinh_dang_giay(125) == '2 phút 5 giây'
    assert tien_trinh.dinh_dang_giay(1500) == '25 phút' and tien_trinh.dinh_dang_giay(3900) == '1 giờ 5 phút'
    assert tien_trinh.uoc_thoi_gian_ocr(287, 16) == 287 * 12 / 64 and tien_trinh.uoc_thoi_gian_ocr(0, 4) == 0


def test_trang_thai_dot(dia_ban_tam, tmp_path):
    cfg = dia_ban_tam
    assert tien_trinh.trang_thai_dot('d1') == {0: None, 1: 'chua', 2: 'chua', 4: 'chua', 5: 'chua'}     # Bước 3 gỡ 16/11/2026
    td = cfg.thu_muc_dot('d1')
    td['PHAN_LOAI'].mkdir(parents=True); (td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).write_bytes(b'')
    td['HO_SO'].mkdir(parents=True)
    (td['BAO_CAO']).mkdir(parents=True); (td['BAO_CAO'] / 'bc.xlsx').write_bytes(b'')
    cfg.THEO_DOI_DIR.mkdir(parents=True); cfg.THEO_DOI_PATH.write_bytes(b'')
    tt = tien_trinh.trang_thai_dot('d1')
    assert tt[1] == 'xong' and tt[2] == 'xong' and 3 not in tt and tt[4] == 'dang' and tt[5] == 'xong'
    td['TONG_KET'].write_text('{}')
    assert tien_trinh.trang_thai_dot('d1')[4] == 'xong' and tien_trinh.bieu_tuong('xong') == '✓'


def test_trang_thai_bao_cao_cu(dia_ban_tam):
    """Bước 5 'cu' (14/11/2026): phiên dùng lâu dài, bảng rà soát (mọi ra_soat*) đổi sau báo cáo mới nhất quá 60 giây → báo cáo cũ (màu cam);
    trong 60 giây hay báo cáo mới hơn → 'xong'; file khóa Excel ~$ không tính là báo cáo; tong_ket.json mới hơn không làm báo cáo cũ."""
    import os
    cfg = dia_ban_tam
    td = cfg.thu_muc_dot('ocr_x')
    td['BAO_CAO'].mkdir(parents=True)
    bc, rs, moi = td['BAO_CAO'] / 'BaoCao.xlsx', td['DOT'] / 'ra_soat.xlsx', td['DOT'] / 'ra_soat_moi_20261114_090000.xlsx'
    for f in (bc, rs, td['TONG_KET']):
        f.write_bytes(b'x')
    t = 1_800_000_000
    os.utime(bc, (t, t)); os.utime(rs, (t + 30, t + 30)); os.utime(td['TONG_KET'], (t + 999, t + 999))
    assert tien_trinh.trang_thai_dot('ocr_x')[5] == 'xong'
    moi.write_bytes(b'x'); os.utime(moi, (t + 61, t + 61))
    assert tien_trinh.trang_thai_dot('ocr_x')[5] == 'cu'
    (td['BAO_CAO'] / '~$BaoCao2.xlsx').write_bytes(b'x'); os.utime(td['BAO_CAO'] / '~$BaoCao2.xlsx', (t + 500, t + 500))
    assert tien_trinh.trang_thai_dot('ocr_x')[5] == 'cu'
    bc2 = td['BAO_CAO'] / 'BaoCao2.xlsx'
    bc2.write_bytes(b'x'); os.utime(bc2, (t + 100, t + 100))
    assert tien_trinh.trang_thai_dot('ocr_x')[5] == 'xong'
    mau, bt, chu = tien_trinh.TRANG_THAI_BUOC['cu']
    assert (mau, bt) == ('orange', 'schedule') and 'Báo cáo cũ' in chu
