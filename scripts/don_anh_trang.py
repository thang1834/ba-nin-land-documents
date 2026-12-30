"""
Xóa ảnh trang PNG của các phiên OCR cũ: từ 07/11/2026 Bước 4 không lưu ảnh trang nữa (trang Rà soát OCR dựng ảnh thẳng từ bản sao PDF
trong ho_so/<Mã>/), nhưng phiên đã OCR trước đó vẫn còn <stem>_p<n>.png cạnh PDF — ~8 MB/trang, 54 GB cho 4 phiên Cẩm Lý.

Chỉ xóa ảnh TÁI TẠO ĐƯỢC: cùng thư mục phải có <stem>.pdf mở được và đủ số trang (pypdfium2, đúng thư viện trang Rà soát dùng để dựng
ảnh). Ảnh không có PDF tương ứng (hay PDF hỏng) giữ lại và được liệt kê. Không đụng file nào khác, không xóa thư mục.

Cách chạy (trên máy, dữ liệu data/ của địa bàn đang chọn):
  python -X utf8 scripts/don_anh_trang.py --dot ocr_an_duc          # một phiên
  python -X utf8 scripts/don_anh_trang.py --tat-ca                  # mọi phiên của địa bàn
  python -X utf8 scripts/don_anh_trang.py --tat-ca --thu            # chỉ liệt kê, chưa xóa gì

Bản Rust cùng việc (01/12/2026, mặc định tắt): `banin don-anh-trang` cùng tham số, dòng in, mã thoát, đếm trang bằng cùng pdfium của
pypdfium2; bật bằng BANIN_LENH_RUST=don-anh-trang + BANIN_LENH_RUST_TEP (scripts/lenh_rust.py) — main() chạy bản Rust, nhường (mã 75:
không có / không nạp được pdfium, máy không phải Windows, xóa thật mà có ảnh chỉ-đọc / liên kết) thì chạy tiếp bản này.
"""

import argparse
import re
import sys
from pathlib import Path

import pypdfium2 as pdfium

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

_PNG = re.compile(r'^(.*)_p(\d+)\.png$')


def _page_count(pdf, cache):
    if pdf not in cache:
        try:
            cache[pdf] = len(pdfium.PdfDocument(str(pdf)))
        except Exception:  # noqa: BLE001
            cache[pdf] = 0
    return cache[pdf]


def scan(batch_dir):
    """Return (deletable [(png, bytes)], kept [(png, reason)]) under dot/<id>/ho_so/."""
    deletable, kept, cache = [], [], {}
    records_dir = Path(batch_dir) / 'ho_so'
    if not records_dir.is_dir():
        return deletable, kept
    for png in sorted(records_dir.rglob('*_p*.png')):
        match = _PNG.match(png.name)
        if not match:
            continue
        pdf = png.with_name(match.group(1) + '.pdf')
        if not pdf.is_file():
            kept.append((png, 'không có PDF cùng tên'))
        elif _page_count(pdf, cache) < int(match.group(2)):
            kept.append((png, 'PDF không mở được hoặc ít trang hơn' if _page_count(pdf, cache) else 'PDF không mở được'))
        else:
            deletable.append((png, png.stat().st_size))
    return deletable, kept


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    import lenh_rust                    # Rust command don-anh-trang; exit 75 falls back to this implementation
    exit_code = lenh_rust.run_command('don-anh-trang', argv, Path(__file__).resolve().parents[1])
    if exit_code is not None:
        return exit_code
    parser = argparse.ArgumentParser(description='Xóa ảnh trang PNG của phiên OCR cũ (ảnh dựng lại được từ PDF)')
    parser.add_argument('--dot', '--phien', dest='batch_id', help='mã phiên cần dọn (dot/<mã>/)')
    parser.add_argument('--tat-ca', dest='all_batches', action='store_true', help='dọn mọi phiên của địa bàn')
    parser.add_argument('--thu', dest='dry_run', action='store_true', help='chỉ liệt kê, không xóa')
    config.add_locality_argument(parser)
    args = parser.parse_args(argv)
    if bool(args.batch_id) == args.all_batches:
        parser.error('cần --dot <mã phiên> hoặc --tat-ca (một trong hai)')
    config.apply_locality(args)
    batches_root = config.require_locality()['BATCH_DIR']
    if args.batch_id:
        batch_dir = config.batch_folder(args.batch_id)['BATCH']
        if not batch_dir.is_dir():
            raise SystemExit(f'✗ Không có phiên {args.batch_id} ở {batches_root}')
        batches = [batch_dir]
    else:
        batches = sorted(path for path in batches_root.iterdir() if path.is_dir() and not path.name.startswith('_')) if batches_root.is_dir() else []
    total_deleted, total_bytes, total_kept = 0, 0, 0
    for batch_dir in batches:
        deletable, kept = scan(batch_dir)
        if not deletable and not kept:
            continue
        batch_bytes = sum(size for _, size in deletable)
        print(f'{"[thử] " if args.dry_run else ""}{batch_dir.name}: {len(deletable)} ảnh xóa được ({batch_bytes / 1e9:.1f} GB), {len(kept)} giữ lại')
        for png, reason in kept:
            print(f'   ⚠ giữ {png.relative_to(batch_dir)}: {reason}')
        if not args.dry_run:
            for png, _ in deletable:
                png.unlink()
        total_deleted, total_bytes, total_kept = total_deleted + len(deletable), total_bytes + batch_bytes, total_kept + len(kept)
    print(f'{"Sẽ xóa" if args.dry_run else "✅ Đã xóa"} {total_deleted} ảnh trang, {total_bytes / 1e9:.1f} GB; giữ lại {total_kept}'
          + (' — chạy lại không --thu để xóa' if args.dry_run and total_deleted else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
