"""
So hai báo cáo Excel: từng ô (giá trị, kiểu dữ liệu, phông, nền, viền, canh lề, định dạng số, khóa ô), dòng, cột, vùng gộp, danh sách chọn,
định dạng có điều kiện, ghi chú, liên kết, ảnh, khung nhìn, in ấn, tên định nghĩa; và các phần trong gói (phần nào mất / thêm).

  python -X utf8 so_sanh.py <chuẩn.xlsx> <thử.xlsx> [--sheet "BIEU 01"]

In mỗi loại khác biệt một dòng: số lượng + tối đa 3 ví dụ. Mã thoát 0 khi không khác.
"""

import sys
import zipfile
from collections import OrderedDict

import openpyxl
from openpyxl.xml.functions import tostring


def xml(o):
    return tostring(o.to_tree()).decode() if o is not None else None


class So:
    def __init__(self):
        self.khac = OrderedDict()

    def them(self, loai, cho, a, b):
        self.khac.setdefault(loai, []).append((cho, a, b))

    def bang(self, loai, cho, a, b):
        if a != b:
            self.them(loai, cho, a, b)


def mau(c):
    """Màu → (kiểu, giá trị, sắc độ); màu không đặt → None."""
    if c is None:
        return None
    return (c.type, c.value, round(c.tint or 0, 6))


def phong(f):
    return (f.name, f.sz, bool(f.b), bool(f.i), f.u, bool(f.strike), mau(f.color), f.vertAlign)


def nen(f):
    if f.fill_type is None:
        return None
    return (f.fill_type, mau(f.fgColor), mau(f.bgColor) if f.fill_type != 'solid' else None)


def vien(b):
    def mot(s):
        return (s.style, mau(s.color)) if s is not None and s.style else None
    return tuple(mot(getattr(b, k)) for k in ('left', 'right', 'top', 'bottom', 'diagonal'))


def canh(a):
    return (a.horizontal, a.vertical, bool(a.wrap_text), a.textRotation, a.indent, bool(a.shrink_to_fit))


def mot_sheet(s, a, b):
    t = a.title
    s.bang('kích thước', t, (a.max_row, a.max_column), (b.max_row, b.max_column))
    for r in range(1, max(a.max_row, b.max_row) + 1):
        for c in range(1, max(a.max_column, b.max_column) + 1):
            x, y = a.cell(r, c), b.cell(r, c)
            cho = f'{t}!{x.coordinate}'
            if x.value != y.value:
                s.them('ô: giá trị', cho, x.value, y.value)
            elif x.value is not None and x.data_type != y.data_type:
                s.them('ô: kiểu dữ liệu', cho, x.data_type, y.data_type)
            if x._style is None and y._style is None:
                continue
            s.bang('ô: phông', cho, phong(x.font), phong(y.font))
            s.bang('ô: nền', cho, nen(x.fill), nen(y.fill))
            s.bang('ô: viền', cho, vien(x.border), vien(y.border))
            s.bang('ô: canh lề', cho, canh(x.alignment), canh(y.alignment))
            s.bang('ô: định dạng số', cho, x.number_format, y.number_format)
            s.bang('ô: khóa', cho, (x.protection.locked, x.protection.hidden), (y.protection.locked, y.protection.hidden))
            s.bang('ghi chú ô', cho, x.comment and (x.comment.text, x.comment.author), y.comment and (y.comment.text, y.comment.author))
            s.bang('liên kết', cho, x.hyperlink and x.hyperlink.target, y.hyperlink and y.hyperlink.target)

    def dong(ws):
        return {r: (d.ht, bool(d.hidden), d.outlineLevel, phong(d.font) if d.s else None) for r, d in ws.row_dimensions.items()
                if d.ht is not None or d.hidden or d.s}

    def cot(ws):
        ra = {}
        for d in ws.column_dimensions.values():
            for i in range(d.min or 0, min((d.max or 0), 200) + 1):
                ra[i] = (round(d.width, 4), bool(d.hidden), d.outlineLevel, phong(d.font), d.number_format)
        return ra
    for loai, f in (('dòng', dong), ('cột', cot)):
        x, y = f(a), f(b)
        for k in sorted(set(x) | set(y)):
            s.bang(f'{loai}: cao / rộng / kiểu', f'{t} {k}', x.get(k), y.get(k))
    s.bang('vùng gộp', t, sorted(map(str, a.merged_cells.ranges)), sorted(map(str, b.merged_cells.ranges)))

    def cf(ws):
        ra = []
        for vung, rules in ws.conditional_formatting._cf_rules.items():
            for r in rules:
                ra.append((str(vung.sqref), r.type, r.operator, r.priority, tuple(r.formula or ()), xml(r.dxf) if r.dxf is not None else None))
        return sorted(ra, key=repr)

    def dv(ws):
        return sorted(((' '.join(sorted(str(d.sqref).split())), d.type, d.operator, d.formula1, d.formula2, bool(d.allowBlank),
                        bool(d.showDropDown), bool(d.showErrorMessage), d.error, d.errorTitle, bool(d.showInputMessage), d.prompt,
                        d.promptTitle) for d in ws.data_validations.dataValidation), key=repr)

    def cac(loai, x, y):
        for k in x:
            if k not in y:
                s.them(f'{loai}: mất', t, k, None)
        for k in y:
            if k not in x:
                s.them(f'{loai}: thừa', t, None, k)
    cac('định dạng có điều kiện', cf(a), cf(b))
    cac('danh sách chọn', dv(a), dv(b))
    for ten in ('print_area', 'print_title_rows', 'print_title_cols', 'freeze_panes', 'sheet_state'):
        s.bang(ten, t, getattr(a, ten), getattr(b, ten))
    s.bang('lọc', t, a.auto_filter.ref, b.auto_filter.ref)
    s.bang('lề in', t, dict(a.page_margins), dict(b.page_margins))
    s.bang('khổ in', t, *({k: v for k, v in dict(w.page_setup).items() if k not in ('id', 'verticalDpi', 'horizontalDpi')} for w in (a, b)))
    s.bang('tùy chọn in', t, dict(a.print_options), dict(b.print_options))
    s.bang('đầu / chân trang', t, *(tuple((getattr(getattr(w, k), p).text or '') for k in ('oddHeader', 'oddFooter') for p in ('left', 'center', 'right'))
                                      for w in (a, b)))
    s.bang('vừa trang', t, *(bool(w.sheet_properties.pageSetUpPr and w.sheet_properties.pageSetUpPr.fitToPage) for w in (a, b)))
    s.bang('ngắt trang', t, *([k.id for k in w.row_breaks.brk] for w in (a, b)))
    s.bang('khung nhìn', t, *((w.sheet_view.zoomScale, w.sheet_view.showGridLines, w.sheet_view.showZeros, w.sheet_view.view) for w in (a, b)))
    s.bang('ảnh', t, *([(i.anchor._from.col, i.anchor._from.row, i.anchor.ext and i.anchor.ext.width) if hasattr(i.anchor, '_from') else i.anchor
                        for i in w._images] for w in (a, b)))
    s.bang('định dạng mặc định', t, *((w.sheet_format.defaultRowHeight, w.sheet_format.defaultColWidth) for w in (a, b)))


def main():
    a, b = sys.argv[1:3]
    chi = sys.argv[4] if '--sheet' in sys.argv else None
    s = So()
    pa, pb = (set(zipfile.ZipFile(f).namelist()) for f in (a, b))
    wa, wb = (openpyxl.load_workbook(f) for f in (a, b))
    if not chi:
        s.bang('tên sheet', '', wa.sheetnames, wb.sheetnames)
        s.bang('trạng thái sheet', '', [w.sheet_state for w in wa], [w.sheet_state for w in wb])
        s.bang('tên định nghĩa', '', sorted(wa.defined_names), sorted(wb.defined_names))
        s.bang('tính lại khi mở', '', bool(wa.calculation.fullCalcOnLoad), bool(wb.calculation.fullCalcOnLoad))
    for ten in wa.sheetnames:
        if ten in wb.sheetnames and chi in (None, ten):
            mot_sheet(s, wa[ten], wb[ten])
    print('phần chỉ có ở chuẩn:', sorted(pa - pb))
    print('phần chỉ có ở thử:  ', sorted(pb - pa))
    for k, v in s.khac.items():
        print(f'✗ {k}: {len(v)}')
        for cho, x, y in v[:3]:
            print(f'    {cho}\n      chuẩn {str(x)[:260]}\n      thử   {str(y)[:260]}')
    n = sum(map(len, s.khac.values()))
    print('✓ không khác' if not n else f'Tổng {n} khác biệt')
    return bool(n)


if __name__ == '__main__':
    raise SystemExit(main())
