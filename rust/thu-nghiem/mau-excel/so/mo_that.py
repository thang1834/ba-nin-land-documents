"""
Mở file bằng chương trình thật, so hai bản (chuẩn Python, thử Rust).

  python -X utf8 mo_that.py excel <chuẩn.xlsx> <thử.xlsx>   # Excel thật (phiên ẩn riêng): có báo sửa lỗi không, giá trị tính từng ô của mọi sheet
  python -X utf8 mo_that.py pdf <chuẩn> <thử> <thư mục>     # LibreOffice → PDF: số trang, từng trang khác bao nhiêu điểm ảnh
  python -X utf8 mo_that.py word <chuẩn.docx> <thử.docx>    # Word thật: mở được không, số trang
"""

import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'scripts'))


def _excel(f):
    import win32com.client
    xl = win32com.client.DispatchEx('Excel.Application')
    try:
        xl.DisplayAlerts = False
        xl.Visible = False
        wb = xl.Workbooks.Open(str(Path(f).resolve()), 0, True)
        xl.CalculateFull()
        tieu_de = str(xl.ActiveWindow.Caption)
        ra = {}
        for ws in wb.Worksheets:
            v = ws.UsedRange
            ra[ws.Name] = (v.Address, v.Value, ws.Comments.Count, ws.Shapes.Count, ws.PageSetup.PrintArea, ws.PageSetup.PrintTitleRows)
        wb.Close(False)
        return tieu_de, ra
    finally:
        xl.Quit()


def excel(a, b):
    kq = []
    for f in (a, b):
        try:
            kq.append(_excel(f))
            print(f'{Path(f).name}: mở được; tiêu đề cửa sổ "{kq[-1][0]}"')
        except Exception as e:  # noqa: BLE001
            print(f'{Path(f).name}: KHÔNG mở được — {type(e).__name__}: {e}')
            return 1
    khac = 0
    for ten, x in kq[0][1].items():
        y = kq[1][1].get(ten)
        if y is None:
            print('  thiếu sheet', ten)
            khac += 1
            continue
        for nhan, u, v in zip(('vùng', 'giá trị', 'ghi chú', 'hình', 'vùng in', 'tiêu đề lặp'), x, y):
            if u == v:
                continue
            khac += 1
            if nhan != 'giá trị' or x[0] != y[0]:
                print(f'  {ten}: {nhan} {str(u)[:80]} ≠ {str(v)[:80]}')
                continue
            o = [(i, j, p, q) for i, (p_, q_) in enumerate(zip(u, v)) for j, (p, q) in enumerate(zip(p_, q_)) if p != q]
            print(f'  {ten}: {len(o)} ô khác giá trị tính; ví dụ {o[:3]}')
    print('✓ Excel tính ra như nhau' if not khac else f'✗ {khac} chỗ khác')
    return khac


def pdf(a, b, thu):
    import numpy as np
    import pypdfium2

    import excel_io
    thu = Path(thu)
    anh = []
    for i, f in enumerate((a, b)):
        d = thu / f'pdf{i}'
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        vao = d / f'vao{Path(f).suffix}'
        shutil.copy2(f, vao)
        subprocess.run(excel_io.soffice_command('--convert-to', 'pdf', '--outdir', str(d), str(vao)), timeout=600, check=False, capture_output=True)
        p = pypdfium2.PdfDocument(d / 'vao.pdf')
        anh.append([np.asarray(t.render(scale=1.5, grayscale=True).to_pil()) for t in p])
    print('số trang:', len(anh[0]), len(anh[1]))
    khac = [(i + 1, 100 * float((np.abs(x.astype(int) - y.astype(int)) > 40).mean()) if x.shape == y.shape else 100.0)
            for i, (x, y) in enumerate(zip(*anh))]
    khac = [(i, round(p, 3)) for i, p in khac if p > 0]
    print('trang khác (trang, % điểm ảnh):', khac[:12] or 'không')
    return len(anh[0]) != len(anh[1]) or bool(khac)


def word(a, b):
    import win32com.client
    so = []
    for f in (a, b):
        w = win32com.client.DispatchEx('Word.Application')
        try:
            w.Visible = False
            w.DisplayAlerts = 0
            d = w.Documents.Open(str(Path(f).resolve()), False, True, False, OpenAndRepair=False)
            so.append((d.ComputeStatistics(2), d.Paragraphs.Count, d.Tables.Count, d.InlineShapes.Count, d.Sections.Count))
            d.Close(False)
        finally:
            w.Quit()
    print('(trang, đoạn, bảng, ảnh, section):', *so, '✓' if so[0] == so[1] else '✗')
    return so[0] != so[1]


if __name__ == '__main__':
    raise SystemExit(bool({'excel': excel, 'pdf': pdf, 'word': word}[sys.argv[1]](*sys.argv[2:])))
