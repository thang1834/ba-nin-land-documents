"""
Bộ ca dữ liệu giả + bản chuẩn Python cho thử nghiệm mau-excel.

  python -X utf8 chuan.py du-lieu <thư mục>               # sinh ca_<n>.json và các mẫu (trắng / khó / lưu lại bằng LibreOffice, Excel)
  python -X utf8 chuan.py python <mẫu> <ca.json> <ra>     # chạy excel_report.write_report (bản đang dùng), in giây
  python -X utf8 chuan.py recalc <báo cáo> <số dòng> <log># cổng kiểm LibreOffice của Bước 5 (excel_report.recalc_check)

Mọi họ tên, CCCD, GCN ở đây sinh ngẫu nhiên có hạt giống cố định; không đọc data/ của dự án ngoài mẫu trắng theo git.
"""

import json
import os
import random
import shutil
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

GOC = Path(__file__).resolve().parents[4]
os.environ.setdefault('GTDD_DATA_ROOT', str(Path(os.environ.get('TEMP', '/tmp')) / 'gtdd_thu_office'))
sys.path.insert(0, str(GOC / 'scripts'))

HOM_NAY = datetime(2026, 11, 22, 9, 0, 0)
HO = ['Nguyễn Văn', 'Trần Thị', 'Lê Hữu', 'Phạm Đức', 'Đỗ Thị Ánh', 'Giáp Văn']
TEN = ['Giả', 'Thử', 'Mẫu', 'Ví Dụ', 'Kiểm', 'Nháp']
LOAI = ['ONT', 'ODT', 'CLN', 'LUC', 'ONT+CLN', '']
NGUON = ['Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất', 'Nhận chuyển nhượng', '']


def dong(r, i):
    ma = f'{r.choice("ABCĐ")}{r.choice("ABCD")} {i:06d}'
    d = {'C': ma, 'D': date(r.randint(1995, 2026), r.randint(1, 12), r.randint(1, 28)), 'E': f'CN {i:05d}',
         'H': f'{r.choice(HO)} {r.choice(TEN)}', 'I': ''.join(r.choice('0123456789') for _ in range(12)),
         'J': date(r.randint(1930, 2005), r.randint(1, 12), r.randint(1, 28)), 'K': r.choice(['Nam', 'Nữ', '']), 'L': f'Thôn {r.choice("CDE")}, xã Giả',
         'M': r.choice(['Cá nhân', 'Hộ gia đình', 'Vợ chồng', '']), 'N': 'Cá nhân', 'O': '', 'P': None, 'T': str(r.randint(1, 99)),
         'U': f'{r.randint(1, 900)}{r.choice(["", "", "a"])}', 'V': str(r.randint(1, 99)), 'W': str(r.randint(1, 900)),
         'X': f'Thôn {r.choice("CDE")}, xã Giả, tỉnh Bắc Ninh', 'B': r.choice(['07519', '07520', '']), 'Z': r.choice(LOAI),
         'AA': round(r.uniform(5, 5000), 1), 'AB': r.choice(NGUON), 'AY': r.choice(['Loại 1', 'Loại 4', 'Loại 5']), 'AZ': r.choice(['', '123456789']),
         '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf', '_rel': 'Chủ trên GCN', '_so_trang': '2 / 2',
         '_thoi_han': r.choice(['Lâu dài', '', '15/10/2043']), '_phan_loai': 'Đủ C, D, I, J', '_issues': []}
    if r.random() < .3:
        d['AE'], d['AF'], d['AG'] = 'CLN', r.choice([100, 250.5, 33.333, 0.1 + 0.2]), NGUON[1]
    if r.random() < .05:
        d['AJ'], d['AK'] = 'LUC', '12,5'                     # diện tích không phải số → ghi chữ
    k = r.random()
    if k < .05:
        d['I'] = 'Chết'
    elif k < .12:
        d['I'] = '012345678'
    elif k < .16:
        d['D'] = ''
    elif k < .20:
        d['J'] = str(r.randint(1930, 1990))
    elif k < .22:
        d['J'] = 'khoảng 1950'
    elif k < .24:
        d['Z'], d['AA'] = 'ONT', ''
    elif k < .26:
        d['J'] = 1965
    if r.random() < .1:
        d['_issues'] = ['Ngày sinh chỉ đọc được "1960"', 'Tờ/thửa & chủ <không khớp>', 'Ngày sinh chỉ đọc được "1960"']
    return d


def dac_biet(i):
    r = random.Random(7)
    a = dong(r, i)
    a.update(C='=SUM(1)', D='', E='', H='  Trần & <Thị> "Giả"  ', I='025000020', J='1960', X='Thôn C,\nxã E\tcột', L='A\x0bB\x00C điều khiển',
             AA='', Z='', O='👍 biểu tượng', E2=None)
    a.pop('E2')
    b = dong(r, i + 1)
    b.update(H='Nguyễn Văn Giả', AA=1234567.891, D='2024-08-01', J='05/07/1971', AF=0, AE='ONT', AK=12, AJ='ODT', C="'nháy")
    c = dong(r, i + 2)
    c.update(AA='300', D=date(2009, 12, 10), I='', AB='x' * 600, B='', E='#REF', H='#N/A thử')
    return [a, b, c]


def ma_hoa(o):
    if isinstance(o, datetime):
        o = o.date()
    if isinstance(o, date):
        return {'ngay': o.isoformat()}
    raise TypeError(type(o))


def giai_ma(d):
    return {k: date.fromisoformat(v['ngay']) if isinstance(v, dict) else v for k, v in d.items()}


def mau_kho(tu, ra):
    """Mẫu khó: thêm những thứ mẫu trắng hiện tại KHÔNG có (ghi chú ô, vùng in, tiêu đề lặp, đầu / chân trang, ảnh, liên kết, lọc, khóa khung)."""
    import io

    import openpyxl
    from openpyxl.comments import Comment
    from openpyxl.drawing.image import Image
    from openpyxl.worksheet.pagebreak import Break
    from PIL import Image as PI
    wb = openpyxl.load_workbook(tu)
    ws = wb['BIEU 01']
    for o, c in (('A1', 'Ghi chú số thứ tự'), ('I2', 'CCCD 12 số\nchết ghi "Chết"'), ('C2', 'Số phát hành & seri')):
        ws[o].comment = Comment(c, 'Mẫu', height=80, width=200)
    ws.print_area = 'A1:BJ538'
    ws.print_title_rows = '2:4'
    ws.print_title_cols = 'A:C'
    ws.freeze_panes = 'F5'
    ws.auto_filter.ref = 'A4:BJ538'
    ws.oddHeader.center.text = 'BIỂU 01 — &D'
    ws.oddFooter.right.text = 'Trang &P / &N'
    ws.page_setup.orientation, ws.page_setup.fitToHeight = 'landscape', 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws['H2'].hyperlink = 'https://example.com/mau'
    ws.row_breaks.append(Break(id=40))
    ws.column_dimensions.group('O', 'R', hidden=True, outline_level=1)
    b = io.BytesIO()
    PI.new('RGB', (40, 30), (200, 30, 30)).save(b, 'PNG')
    b.seek(0)
    ws.add_image(Image(b), 'F1')
    wb.save(ra)


def qua_libreoffice(tu, ra):
    import config
    import excel_io
    if not config.find_libreoffice():
        return False
    d = Path(ra).parent / '_lo'
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir()
    shutil.copy2(tu, d / 'vao.xlsx')
    (d / 'ra').mkdir()
    subprocess.run(excel_io.soffice_command('--convert-to', 'xlsx', '--outdir', str(d / 'ra'), str(d / 'vao.xlsx')), timeout=300, check=False,
                   capture_output=True)
    shutil.copy2(d / 'ra' / 'vao.xlsx', ra)
    return True


def qua_excel(tu, ra):
    """Mở bằng Excel thật (phiên ẩn riêng) rồi lưu lại → file đúng kiểu người dùng gửi: sharedStrings, calcChain, x14ac, printerSettings."""
    import win32com.client
    xl = win32com.client.DispatchEx('Excel.Application')
    try:
        xl.DisplayAlerts = False
        wb = xl.Workbooks.Open(str(tu))
        wb.SaveAs(str(ra), 51)
        wb.Close(False)
    finally:
        xl.Quit()


def du_lieu(thu):
    import config
    from ocr import validate
    thu = Path(thu).resolve()
    thu.mkdir(parents=True, exist_ok=True)
    for n in (40, 500, 3000, 10000):
        r = random.Random(n)
        rows = [dong(r, i) for i in range(1, n + 1)]
        cd = [dong(r, 900000 + i) for i in range(n // 10)]
        if n == 40:
            rows += dac_biet(500)
        for x in cd:
            x['_ly_do_chua_dat'] = 'Chưa kiểm; thiếu D'
        for x in rows + cd:
            x['_xem_lai'] = validate.ly_do_xem_lai(x)       # lõi GĐ2 — ở đây chỉ thử phần ghi Excel
        ca = {'phien': f'thử_{n}', 'hom_nay': HOM_NAY.strftime('%d-%m-%Y'), 'dong': rows, 'chua_dat': cd,
              'thong_ke': {'pdf_hop_le': 2 * n, 'pdf_bo_qua': 1, 'pdf_loi': 0, 'ho_so': n,
                           'bo_qua': [{'ma_ho_so': '', 'ten_file': 'x.pdf', 'loai': '', 'ly_do': 'Sai cú pháp'},
                                      {'ma_ho_so': 'AB 1', 'ten_file': 'AB 1-GCN.pdf', 'loai': 'GCN', 'ly_do': 'Đã bàn giao ngày 01/11/2026'}]}}
        (thu / f'ca_{n}.json').write_text(json.dumps(ca, ensure_ascii=False, default=ma_hoa), encoding='utf-8')
    trang = thu / 'mau_trang.xlsx'
    shutil.copy2(config.EXCEL_OCR_TEMPLATE, trang)
    mau_kho(trang, thu / 'mau_kho.xlsx')
    print('LibreOffice:', qua_libreoffice(trang, thu / 'mau_lo.xlsx'))
    try:
        qua_excel(thu / 'mau_kho.xlsx', thu / 'mau_excel.xlsx')
        print('Excel: True')
    except Exception as e:  # noqa: BLE001 — máy không có Excel
        print('Excel: bỏ qua —', type(e).__name__, e)


def chay_python(mau, ca, ra):
    from ocr import excel_report
    ca = json.loads(Path(ca).read_text(encoding='utf-8'))
    rows, cd = [[giai_ma(x) for x in ca[k]] for k in ('dong', 'chua_dat')]
    Path(ra).unlink(missing_ok=True)

    class Dong(datetime):
        @classmethod
        def now(cls, tz=None):
            return HOM_NAY
    excel_report.datetime = Dong
    t = time.perf_counter()
    _, extra = excel_report.write_report(mau, rows, ra, ca['phien'], ca['thong_ke'], cd)
    print(f'{time.perf_counter() - t:.3f}')
    return extra


if __name__ == '__main__':
    lenh, *ts = sys.argv[1:]
    if lenh == 'du-lieu':
        du_lieu(*ts)
    elif lenh == 'python':
        chay_python(*ts)
    elif lenh == 'recalc':
        from ocr import excel_report
        kq = excel_report.recalc_check(ts[0], int(ts[1]), ts[2])
        print(json.dumps({k: (v[:10] if isinstance(v, list) else v) for k, v in kq.items()}, ensure_ascii=False))
    else:
        raise SystemExit(__doc__)
