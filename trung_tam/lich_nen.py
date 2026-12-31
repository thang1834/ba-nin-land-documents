"""python -m trung_tam.lich_nen {bao-cao-ngay [--dia-ban ID | --sheet ID] | so-theo-doi-sheet | phan-loai-sheet} — làm MỘT lượt của một việc nền theo lịch rồi thoát,
cho timer systemd (KT-5, 28/11/2026). Trước đó ba việc này chỉ là luồng nền trong tiến trình API (`python -m trung_tam` bật —
trung_tam/__main__.py), và vẫn vậy trên máy chưa bật timer:
  bao-cao-ngay        Báo cáo ngày của mọi địa bàn (lich_bao_cao_ngay.chay_mot_luot)   timer banin-bao-cao-ngay: 23:00 giờ Việt Nam
  so-theo-doi-sheet   Sổ theo dõi theo thôn lên Google Sheet đã có (so_theo_doi_sheet)   timer banin-so-theo-doi-sheet: 5 phút một lượt
  phan-loai-sheet     Danh sách phân loại lên Google Sheet (phan_loai_sheet)             timer banin-phan-loai-sheet: 5 phút một lượt
Cùng mã với luồng nền: bản Rust (BANIN_LENH_RUST có lich-bao-cao-ngay / drive-sheet) chọn như ở đó. Lỗi của một địa bàn chỉ ghi nhật
ký; lỗi cả lượt (CSDL không nối được…) thì thoát mã khác 0, systemd ghi lỗi, lượt sau chạy lại.

ExecStart của ba dịch vụ là vỏ trung_tam/trien_khai/banin-lich-nen: BANIN_LICH_RUST=1 (`banin-van-hanh rust bat lich`) thì bao-cao-ngay
chạy cả lượt bằng `banin-may-chu lich-nen bao-cao-ngay`; bản Rust nhường thì lệnh này. Bản Rust gọi lại lệnh này cho phần nó nhường:
  --dia-ban ID   một địa bàn (cập nhật + Google Sheet, như một vòng của lượt), không lấy khóa lượt (bản Rust đang giữ); in một dòng JSON
                 {"dia_ban_id": ID, "so_thon": số thôn | null}
  --sheet ID     chỉ đưa file Báo cáo ngày của địa bàn lên Google Sheet (tien_do_bao_cao_ngay.dong_bo_nen)

CHUYỂN AN TOÀN: cai_van_hanh.sh sinh unit + timer nhưng KHÔNG bật. Bật timer (`systemctl enable --now <tên>.timer`) thì luồng đó trong
API tự thôi từ lượt kế (da_bat_timer: timer đã có liên kết trong timers.target.wants) — không chạy hai lần, không phải khởi động lại
API; tắt timer (`systemctl disable --now`) thì luồng trong API chạy lại như cũ. Cách làm: docs/quan-tri-may-chu.md mục 8."""

import argparse
import json
import logging
import sys
from pathlib import Path

TIMER = {'bao-cao-ngay': 'banin-bao-cao-ngay', 'so-theo-doi-sheet': 'banin-so-theo-doi-sheet', 'phan-loai-sheet': 'banin-phan-loai-sheet'}
ENABLED_DIR = Path('/etc/systemd/system/timers.target.wants')     # `systemctl enable` đặt liên kết của timer ở đây (WantedBy=timers.target)


def timer_enabled(job):
    """Timer của `job` (khóa của TIMER) đã bật trên máy này — luồng nền cùng việc trong API thì thôi. Máy không có systemd: False."""
    link = ENABLED_DIR / f'{TIMER[job]}.timer'
    return link.is_symlink() or link.exists()


def _run_job(app, job):
    """Một lượt của `job` trên app đã dựng (cùng trạng thái như tiến trình API: CSDL, kho tệp, Drive)."""
    if job == 'bao-cao-ngay':
        from trung_tam import lich_bao_cao_ngay
        lich_bao_cao_ngay.run_pass(app)
    elif job == 'so-theo-doi-sheet':
        from trung_tam import so_theo_doi_sheet
        so_theo_doi_sheet.run_pass(app)
    else:
        from trung_tam import phan_loai_sheet
        phan_loai_sheet.run_pass(app)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m trung_tam.lich_nen',
                                description='Một lượt việc nền theo lịch của máy chủ trung tâm (cho timer systemd)')
    parser.add_argument('job', choices=list(TIMER),
                   help='bao-cao-ngay: Báo cáo ngày mọi địa bàn (23:00); so-theo-doi-sheet / phan-loai-sheet: đưa lên Google Sheet (5 phút)')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--dia-ban', dest='locality_id', type=int, metavar='ID',
                     help='bao-cao-ngay: chỉ một địa bàn, không lấy khóa lượt, in một dòng JSON kết quả (bản Rust gọi cho địa bàn nó nhường)')
    group.add_argument('--sheet', type=int, metavar='ID',
                     help='bao-cao-ngay: chỉ đưa file Báo cáo ngày của một địa bàn lên Google Sheet (bản Rust gọi khi nó nhường phần này)')
    args = parser.parse_args(argv)
    if (args.locality_id is not None or args.sheet is not None) and args.job != 'bao-cao-ngay':
        parser.error('--dia-ban / --sheet chỉ đi với bao-cao-ngay')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    from trung_tam.ung_dung import create_app
    app = create_app()
    try:
        if args.locality_id is not None:
            from trung_tam import lich_bao_cao_ngay
            village_count = lich_bao_cao_ngay.one_locality(app, args.locality_id)
            print(json.dumps({'dia_ban_id': args.locality_id, 'so_thon': village_count}), flush=True)
        elif args.sheet is not None:
            from trung_tam.routers import tien_do_bao_cao_ngay as progress_router
            if progress_router._has_drive(app):
                progress_router.dong_bo_nen(app, args.sheet)
        else:
            _run_job(app, args.job)
    finally:
        app.state.engine.dispose()
    return 0


if __name__ == '__main__':
    sys.exit(main())
