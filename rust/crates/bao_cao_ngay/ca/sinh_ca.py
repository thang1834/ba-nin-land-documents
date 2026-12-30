"""Sinh bộ ca cố định của crates/bao_cao_ngay: gọi đúng hàm của scripts/bao_cao_ngay.py trên dữ liệu giả (sinh.py, hạt 2026), lưu
[tên ca, tham số, kết quả bản Python] vào ca/ham.json (hàm thuần, nguồn số liệu) và ca/so.json (hàm trên workbook: ảnh chụp trước / sau).
Thêm vài ca check_recalculation tính bằng LibreOffice thật nếu máy có. `cargo test -p bao_cao_ngay` so mọi ca.

  python -X utf8 rust/crates/bao_cao_ngay/ca/sinh_ca.py
"""

import io
import json
import random
import sys
import tempfile
from pathlib import Path

THU_MUC = Path(__file__).resolve().parent
sys.path.insert(0, str(THU_MUC))

import du_lieu as D  # noqa: E402
from chung import B, config, goi  # noqa: E402
from sinh import _ten_thon, sinh  # noqa: E402

HAM_SO = {'tao_mau', 'doc_noi_dung', 'kiem_tinh_lai', *__import__('chung').HAM_SO}


def libreoffice(rd, n):
    """Ca check_recalculation trên file LibreOffice tính thật (máy không có LibreOffice → không có ca)."""
    if not config.find_libreoffice():
        return []
    out = []
    for _ in range(n):
        wb, *_ = D.tao_file(rd)
        ten = _ten_thon(wb)
        if rd.random() < .5:
            ws = wb[rd.choice(ten)] if ten else wb.worksheets[0]
            ws['C7'] = "='Không có'!A1"                         # #REF! sau khi tính
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / 'kiem.xlsx'
            wb.save(src)
            ra = B.excel_io.convert_with_libreoffice(src, Path(d) / 'ra')
            out.append(('kiem_tinh_lai', {'nd': Path(ra).read_bytes(), 'tdp': ten}))
    return out


def main():
    rd = random.Random(2026)
    ham, so = [], []
    for ten, a in sinh(rd, 1, 2) + libreoffice(rd, 3):
        vao, ra = goi(ten, a)
        (so if ten in HAM_SO else ham).append([ten, vao, ra])
    for ten, ds in (('ham.json', ham), ('so.json', so)):
        nd = json.dumps(ds, ensure_ascii=False, separators=(',', ':'))
        (THU_MUC / ten).write_text(nd.replace('],["', '],\n["'), encoding='utf-8')
        print(f'{ten}: {len(ds)} ca, {len(nd) // 1024} KB')


if __name__ == '__main__':
    main()
