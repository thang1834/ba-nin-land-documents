"""Kiểm kê hàm OpenCV / Pillow / zxing-cpp mã Python đang gọi (đọc cây cú pháp, không chạy mã): tên hàm, số chỗ gọi, file, cờ / tham số.

    python -X utf8 kiem_ke.py            # bảng Markdown cho README
"""

import ast
import sys
from collections import defaultdict
from pathlib import Path

GOC = Path(__file__).resolve().parents[3]
FILE = ['scripts/ocr/extract.py', 'scripts/ocr/ingest.py', 'scripts/ocr/llm_ocr.py', 'scripts/ocr/toa_do.py', 'scripts/may_chu/cccd.py',
        'scripts/may_chu/cat_giay.py', 'scripts/may_chu/anh.py', 'scripts/may_chu/nan.py', 'scripts/may_chu/lam_ro.py', 'scripts/may_chu/don.py',
        'trung_tam/tiep_nhan.py', 'trung_tam/ho_so.py', 'scripts/doi_ten_gcn.py', 'ui/core/images.py', 'ui/core/nhap_don_form.py']
# phương thức của ảnh PIL (gọi trên biến, nên nhận theo tên phương thức trong file có import PIL)
PIL_PT = {'thumbnail', 'resize', 'rotate', 'transform', 'crop', 'convert', 'paste', 'getchannel', 'reduce', 'draft', 'transpose', 'getexif'}
BO_QUA = {'error', 'setNumThreads', 'setRNGSeed'}


def ten(n):
    if isinstance(n, ast.Attribute):
        t = ten(n.value)
        return f'{t}.{n.attr}' if t else n.attr
    return n.id if isinstance(n, ast.Name) else ''


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    dem = defaultdict(lambda: {'n': 0, 'file': set(), 'co': set()})
    for f in FILE:
        p = GOC / f
        if not p.exists():
            continue
        cay = ast.parse(p.read_text(encoding='utf-8'))
        co_pil = any(isinstance(x, ast.ImportFrom) and (x.module or '').startswith('PIL') for x in ast.walk(cay))
        for n in ast.walk(cay):
            if not isinstance(n, ast.Call):
                continue
            t = ten(n.func)
            goc = t.split('.')[0]
            if goc == 'cv2' and t.split('.')[-1] not in BO_QUA:
                k = t
            elif goc in ('Image', 'ImageOps') or (goc == 'zxingcpp'):
                k = t
            elif co_pil and isinstance(n.func, ast.Attribute) and n.func.attr in PIL_PT and goc not in ('np', 'cv2', 'wb', 'p'):
                k = f'Image.{n.func.attr} (phương thức)'
            elif (co_pil and isinstance(n.func, ast.Attribute) and n.func.attr == 'save'
                  and any(isinstance(a, ast.Constant) and a.value in ('JPEG', 'PDF', 'PNG') for a in n.args)):
                k = 'Image.save (phương thức)'
            else:
                continue
            d = dem[k]
            d['n'] += 1
            d['file'].add(Path(f).stem)
            for a in list(n.args) + [kw.value for kw in n.keywords]:
                if isinstance(a, ast.Constant) and a.value in ('JPEG', 'PDF', 'PNG', '.jpg', '.png'):
                    d['co'].add(a.value)
                for x in ([] if isinstance(a, ast.Call) else ast.walk(a)):
                    if isinstance(x, ast.Attribute) and ten(x).split('.')[0] in ('cv2', 'Image', 'zxingcpp') and x.attr.isupper():
                        d['co'].add(x.attr)
            d['co'].update(kw.arg for kw in n.keywords if kw.arg)
    print('| Hàm | Chỗ gọi | File | Cờ / tham số tên |')
    print('|---|---:|---|---|')
    for k, d in sorted(dem.items(), key=lambda x: (x[0].split('.')[0], -x[1]['n'], x[0])):
        print(f'| `{k}` | {d["n"]} | {", ".join(sorted(d["file"]))} | {", ".join(sorted(d["co"])) or "—"} |')
    print(f'\n{len(dem)} hàm, {sum(d["n"] for d in dem.values())} chỗ gọi.')


if __name__ == '__main__':
    main()
