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


def _so_trang(pdf, nho):
    if pdf not in nho:
        try:
            nho[pdf] = len(pdfium.PdfDocument(str(pdf)))
        except Exception:  # noqa: BLE001
            nho[pdf] = 0
    return nho[pdf]


def quet(dot_dir):
    """→ (ảnh xóa được [(png, bytes)], ảnh giữ lại [(png, lý do)]) trong dot/<mã>/ho_so/."""
    xoa, giu, nho = [], [], {}
    ho_so = Path(dot_dir) / 'ho_so'
    if not ho_so.is_dir():
        return xoa, giu
    for png in sorted(ho_so.rglob('*_p*.png')):
        m = _PNG.match(png.name)
        if not m:
            continue
        pdf = png.with_name(m.group(1) + '.pdf')
        if not pdf.is_file():
            giu.append((png, 'không có PDF cùng tên'))
        elif _so_trang(pdf, nho) < int(m.group(2)):
            giu.append((png, 'PDF không mở được hoặc ít trang hơn' if _so_trang(pdf, nho) else 'PDF không mở được'))
        else:
            xoa.append((png, png.stat().st_size))
    return xoa, giu


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    import lenh_rust                    # BANIN_LENH_RUST có don-anh-trang: `banin don-anh-trang` (nhường mã 75 → bản này)
    ma = lenh_rust.chay_lenh('don-anh-trang', argv, Path(__file__).resolve().parents[1])
    if ma is not None:
        return ma
    ap = argparse.ArgumentParser(description='Xóa ảnh trang PNG của phiên OCR cũ (ảnh dựng lại được từ PDF)')
    ap.add_argument('--dot', '--phien', dest='dot', help='mã phiên cần dọn (dot/<mã>/)')
    ap.add_argument('--tat-ca', action='store_true', help='dọn mọi phiên của địa bàn')
    ap.add_argument('--thu', action='store_true', help='chỉ liệt kê, không xóa')
    config.them_tham_so_dia_ban(ap)
    a = ap.parse_args(argv)
    if bool(a.dot) == a.tat_ca:
        ap.error('cần --dot <mã phiên> hoặc --tat-ca (một trong hai)')
    config.ap_dung_dia_ban(a)
    dot_root = config.can_dia_ban()['DOT_DIR']
    if a.dot:
        d = config.thu_muc_dot(a.dot)['DOT']
        if not d.is_dir():
            raise SystemExit(f'✗ Không có phiên {a.dot} ở {dot_root}')
        phien = [d]
    else:
        phien = sorted(p for p in dot_root.iterdir() if p.is_dir() and not p.name.startswith('_')) if dot_root.is_dir() else []
    tong_xoa, tong_byte, tong_giu = 0, 0, 0
    for d in phien:
        xoa, giu = quet(d)
        if not xoa and not giu:
            continue
        byte = sum(b for _, b in xoa)
        print(f'{"[thử] " if a.thu else ""}{d.name}: {len(xoa)} ảnh xóa được ({byte / 1e9:.1f} GB), {len(giu)} giữ lại')
        for png, ly_do in giu:
            print(f'   ⚠ giữ {png.relative_to(d)}: {ly_do}')
        if not a.thu:
            for png, _ in xoa:
                png.unlink()
        tong_xoa, tong_byte, tong_giu = tong_xoa + len(xoa), tong_byte + byte, tong_giu + len(giu)
    print(f'{"Sẽ xóa" if a.thu else "✅ Đã xóa"} {tong_xoa} ảnh trang, {tong_byte / 1e9:.1f} GB; giữ lại {tong_giu}'
          + (' — chạy lại không --thu để xóa' if a.thu and tong_xoa else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
