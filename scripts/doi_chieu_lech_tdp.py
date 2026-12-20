"""Đối chiếu khô (dry-run) lệch Chi tiết ↔ sheet phụ Đất ở/Đất NN của file TDP Việt Yên — CLI (#1079).

Chỉ đọc .xlsx tại máy, không ghi DB/sheet/Drive, không tự sửa ô nào. Mã thoát 0 = không lệch,
1 = có ô lệch hoặc lỗi cấu trúc (trùng/thiếu/thừa khóa, dòng hỏng), 2 = không đọc được file.
Ví dụ Mỏ Thổ: python -X utf8 scripts/doi_chieu_lech_tdp.py TDP_Mo_Tho.xlsx --csv lech.csv
Báo cáo chứa giá trị thật (tên chủ, ghi chú) để sửa tay; cần chia sẻ thì thêm --an-gia-tri.
"""

import argparse
import csv
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # gốc repo
from openpyxl.utils.exceptions import InvalidFileException  # noqa: E402

from trung_tam.doi_chieu_lech_tdp import doi_chieu  # noqa: E402

GIOI_HAN_IN = 200               # dòng lệch in tối đa ra màn hình; đầy đủ ở --csv / --bao-cao
COT_CSV = ('ma', 'cot', 'sheet_nguon', 'ma_loai_dat', 'gia_tri_chi_tiet', 'gia_tri_nguon',
           'dang_chi_tiet', 'dang_nguon', 'dong_chi_tiet', 'dong_nguon')
TEN_DANG = {'tinh': 'tĩnh', 'cong_thuc': 'công thức'}


def _che_gia_tri(bc):
    """Bản sao báo cáo che giá trị ô lệch (tên chủ, ghi chú) để chia sẻ được; mã/cột/số đếm giữ nguyên."""
    bc = json.loads(json.dumps(bc, ensure_ascii=False))
    for x in bc['lech']:
        for k in ('gia_tri_chi_tiet', 'gia_tri_nguon'):
            x[k] = '•••' if x[k] else ''
    return bc


def main(argv=None):
    p = argparse.ArgumentParser(description='Đối chiếu khô lệch Chi tiết ↔ sheet phụ Đất ở/Đất NN của '
                                            'file TDP Việt Yên (chỉ đọc, không ghi DB/sheet/Drive, không tự sửa).')
    p.add_argument('tep', help='file .xlsx sheet TDP tại máy (bản tải tươi từ Drive nếu đã có file chính thức)')
    p.add_argument('--csv', help='ghi danh sách ô lệch đầy đủ vào CSV này (utf-8-sig, Excel mở đúng tiếng Việt)')
    p.add_argument('--bao-cao', help='ghi báo cáo đầy đủ (JSON: lệch + lỗi cấu trúc + cảnh báo + thống kê) vào đường dẫn này')
    p.add_argument('--an-gia-tri', action='store_true',
                   help='che giá trị ô lệch (tên chủ, ghi chú) trong mọi đầu ra để chia sẻ; chỉ còn mã tờ-thửa + cột + số đếm')
    a = p.parse_args(argv)

    try:
        bc = doi_chieu(a.tep)
    except (OSError, zipfile.BadZipFile, InvalidFileException) as e:
        print(f'Không đọc được file {a.tep}: {e}', file=sys.stderr)
        return 2
    if a.an_gia_tri:
        bc = _che_gia_tri(bc)
    tk = bc['thong_ke']
    print(f"DRY-RUN đối chiếu lệch Chi tiết ↔ sheet phụ {tk['tep']} (sha256 {tk['sha256'][:12]}…): "
          f"Chi tiết {tk['thua_chi_tiet']} thửa, sheet nguồn {tk['thua_nguon']} thửa, "
          f"đối chiếu {tk['thua_doi_chieu']} thửa. Chưa ghi gì vào DB/sheet/Drive, chưa sửa ô nào.")
    print(f"  Ô lệch: {tk['o_lech']} ô trên {tk['thua_lech']} thửa; theo cột {tk['lech_theo_cot']}; "
          f"theo sheet nguồn {tk['lech_theo_sheet_nguon']}.")
    for x in bc['lech'][:GIOI_HAN_IN]:
        print(f"  LỆCH {x['ma']} · {x['cot']} · {x['sheet_nguon']}"
              f"{' (' + x['ma_loai_dat'] + ')' if x['ma_loai_dat'] else ''} · "
              f"Chi tiết {x['gia_tri_chi_tiet']!r} ({TEN_DANG[x['dang_chi_tiet']]}, dòng {x['dong_chi_tiet']}) ≠ "
              f"nguồn {x['gia_tri_nguon']!r} ({TEN_DANG[x['dang_nguon']]}, dòng {x['dong_nguon']})")
    if len(bc['lech']) > GIOI_HAN_IN:
        print(f"  … còn {len(bc['lech']) - GIOI_HAN_IN} ô lệch nữa, xem đầy đủ ở --csv / --bao-cao.")
    for x in bc['loi_cau_truc']:
        print(f"  LỖI CẤU TRÚC [{x['loai']}] { {k: v for k, v in x.items() if k != 'loai'} }")
    for x in bc['canh_bao']:
        print(f"  CẢNH BÁO [{x['loai']}] { {k: v for k, v in x.items() if k != 'loai'} }")
    print('KHÔNG LỆCH — Chi tiết khớp sheet phụ ở 4 cột đối chiếu.' if bc['ok']
          else f"CÓ LỆCH — {tk['o_lech']} ô lệch, {len(bc['loi_cau_truc'])} mục lỗi cấu trúc; "
               'người quản trị tự quyết sửa bên nào, lệnh này không tự sửa.')
    if a.csv:
        with open(a.csv, 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.DictWriter(f, fieldnames=COT_CSV)
            w.writeheader()
            w.writerows({k: x[k] for k in COT_CSV} for x in bc['lech'])
    if a.bao_cao:
        Path(a.bao_cao).write_text(json.dumps(bc, ensure_ascii=False, indent=1), encoding='utf-8')
    return 0 if bc['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
