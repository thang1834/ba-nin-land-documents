"""python -m trung_tam.lich_nen {bao-cao-ngay | so-theo-doi-sheet | phan-loai-sheet} — làm MỘT lượt của một việc nền theo lịch rồi thoát,
cho timer systemd (KT-5, 28/11/2026). Trước đó ba việc này chỉ là luồng nền trong tiến trình API (`python -m trung_tam` bật —
trung_tam/__main__.py), và vẫn vậy trên máy chưa bật timer:
  bao-cao-ngay        Báo cáo ngày của mọi địa bàn (lich_bao_cao_ngay.chay_mot_luot)   timer banin-bao-cao-ngay: 23:00 giờ Việt Nam
  so-theo-doi-sheet   Sổ theo dõi theo thôn lên Google Sheet đã có (so_theo_doi_sheet)   timer banin-so-theo-doi-sheet: 5 phút một lượt
  phan-loai-sheet     Danh sách phân loại lên Google Sheet (phan_loai_sheet)             timer banin-phan-loai-sheet: 5 phút một lượt
Cùng mã với luồng nền: bản Rust (BANIN_LENH_RUST có lich-bao-cao-ngay / drive-sheet) chọn như ở đó. Lỗi của một địa bàn chỉ ghi nhật
ký; lỗi cả lượt (CSDL không nối được…) thì thoát mã khác 0, systemd ghi lỗi, lượt sau chạy lại.

CHUYỂN AN TOÀN: cai_van_hanh.sh sinh unit + timer nhưng KHÔNG bật. Bật timer (`systemctl enable --now <tên>.timer`) thì luồng đó trong
API tự thôi từ lượt kế (da_bat_timer: timer đã có liên kết trong timers.target.wants) — không chạy hai lần, không phải khởi động lại
API; tắt timer (`systemctl disable --now`) thì luồng trong API chạy lại như cũ. Cách làm: docs/quan-tri-may-chu.md mục 8."""

import argparse
import logging
import sys
from pathlib import Path

TIMER = {'bao-cao-ngay': 'banin-bao-cao-ngay', 'so-theo-doi-sheet': 'banin-so-theo-doi-sheet', 'phan-loai-sheet': 'banin-phan-loai-sheet'}
THU_MUC_BAT = Path('/etc/systemd/system/timers.target.wants')     # `systemctl enable` đặt liên kết của timer ở đây (WantedBy=timers.target)


def da_bat_timer(viec):
    """Timer của `viec` (khóa của TIMER) đã bật trên máy này — luồng nền cùng việc trong API thì thôi. Máy không có systemd: False."""
    lk = THU_MUC_BAT / f'{TIMER[viec]}.timer'
    return lk.is_symlink() or lk.exists()


def chay(app, viec):
    """Một lượt của `viec` trên app đã dựng (cùng trạng thái như tiến trình API: CSDL, kho tệp, Drive)."""
    if viec == 'bao-cao-ngay':
        from trung_tam import lich_bao_cao_ngay
        lich_bao_cao_ngay.chay_mot_luot(app)
    elif viec == 'so-theo-doi-sheet':
        from trung_tam import so_theo_doi_sheet
        so_theo_doi_sheet.luot(app)
    else:
        from trung_tam import phan_loai_sheet
        phan_loai_sheet.luot(app)


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam.lich_nen',
                                description='Một lượt việc nền theo lịch của máy chủ trung tâm (cho timer systemd)')
    p.add_argument('viec', choices=list(TIMER),
                   help='bao-cao-ngay: Báo cáo ngày mọi địa bàn (23:00); so-theo-doi-sheet / phan-loai-sheet: đưa lên Google Sheet (5 phút)')
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    from trung_tam.ung_dung import tao_ung_dung
    app = tao_ung_dung()
    try:
        chay(app, a.viec)
    finally:
        app.state.engine.dispose()
    return 0


if __name__ == '__main__':
    sys.exit(main())
