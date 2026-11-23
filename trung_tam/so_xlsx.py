"""So hai file xlsx như openpyxl đọc — kiểm bản Rust của một bước Excel trùng bản Python (rust/README.md): danh sách sheet, từng ô (giá trị,
kiểu giá trị, phông, nền, viền, căn lề, dạng số, khóa ô, ghi chú, liên kết), độ rộng cột, dòng, vùng gộp, cố định dòng, lọc, kiểm tra dữ
liệu, định dạng có điều kiện, tên vùng.

python -m trung_tam.so_xlsx <a.xlsx> <b.xlsx> — trùng: thoát 0; lệch: in chỗ lệch (chỉ vị trí và loại, KHÔNG in giá trị ô), thoát 1."""

import sys

import openpyxl
from openpyxl.styles.cell_style import StyleArray
from openpyxl.worksheet.formula import ArrayFormula, DataTableFormula
from openpyxl.xml.functions import tostring

IN_TOI_DA = 50
KIEU = ('font', 'fill', 'border', 'alignment', 'number_format', 'protection')


def _gia_tri(o):
    v = o.value
    if v is None or v == '':                # ô chữ rỗng: openpyxl ghi ra thành ô trống
        return None
    if isinstance(v, (ArrayFormula, DataTableFormula)):
        return type(v).__name__, dict(v), getattr(v, 'text', None)
    return type(v).__name__, v, o.data_type


def _xml(v):
    """Đối tượng openpyxl → chuỗi XML để so."""
    return None if v is None else tostring(v.to_tree())


def _cac_kieu(wb):
    """Hàm ô / cột / dòng → {thuộc tính kiểu: chuỗi}, nhớ theo kiểu (file lớn chỉ có vài chục kiểu)."""
    nho = {}

    def kieu(o):
        k = o._style or StyleArray()
        if k not in nho:
            # openpyxl bỏ các thuộc tính False của căn lề khi ghi: không có = False
            nho[k] = {t: repr(getattr(o, t)).replace('=False', '=None') for t in KIEU} | {'quotePrefix': k.quotePrefix, 'xfId': k.xfId}
        return nho[k]
    return kieu


def _o(ws):
    return {k: o for k, o in ws._cells.items() if o.value not in (None, '') or o.has_style or o.comment or o.hyperlink}


def _sheet(ws, kieu):
    """Thuộc tính cả sheet → {tên: giá trị so được}."""
    return {'trạng thái': ws.sheet_state, 'cố định': ws.freeze_panes, 'vùng gộp': sorted(r.coord for r in ws.merged_cells.ranges),
            'lọc': _xml(ws.auto_filter), 'khung nhìn': _xml(ws.views), 'thuộc tính': _xml(ws.sheet_properties),
            'in': (_xml(ws.page_setup), _xml(ws.page_margins), _xml(ws.print_options), ws.print_area, ws.print_title_rows, ws.print_title_cols),
            'khóa sheet': _xml(ws.protection),
            # outlineLevelCol: openpyxl tự tính lại từ các cột (so ở 'cột') mỗi lần ghi
            'dạng sheet': {k: v for k, v in ws.sheet_format if k != 'outlineLevelCol'},
            'kiểm tra dữ liệu': sorted(_xml(d) for d in ws.data_validations.dataValidation),
            'định dạng có điều kiện': sorted((str(c.sqref), [(_xml(r), repr(r.dxf)) for r in c.rules]) for c in ws.conditional_formatting),
            'bảng': sorted(ws.tables.items()),           # TableList.items() đã là (tên, vùng)
            'tên vùng': sorted((n, v.attr_text) for n, v in ws.defined_names.items()),
            'cột': sorted((k, d.width, d.hidden, d.min, d.max, d.outlineLevel, kieu(d)) for k, d in ws.column_dimensions.items()),
            'dòng': sorted((k, d.height, d.hidden, d.outlineLevel, kieu(d)) for k, d in ws.row_dimensions.items())}


def so(a, b):
    """[chỗ lệch] giữa hai file (đường dẫn hay đối tượng file); rỗng = trùng."""
    wa, wb = openpyxl.load_workbook(a), openpyxl.load_workbook(b)
    ra = []
    if wa.sheetnames != wb.sheetnames:
        return ['danh sách sheet']
    if [(s.title, type(s).__name__) for s in wa._sheets] != [(s.title, type(s).__name__) for s in wb._sheets]:
        ra.append('loại sheet')
    if wa._active_sheet_index != wb._active_sheet_index:
        ra.append('sheet đang mở')
    if getattr(wa.calculation, 'fullCalcOnLoad', None) != getattr(wb.calculation, 'fullCalcOnLoad', None):   # không có <calcPr>: None
        ra.append('tính lại khi mở')
    if sorted((n, v.attr_text) for n, v in wa.defined_names.items()) != sorted((n, v.attr_text) for n, v in wb.defined_names.items()):
        ra.append('tên vùng của file')
    ka, kb = _cac_kieu(wa), _cac_kieu(wb)
    for sa, sb in zip(wa.worksheets, wb.worksheets):
        ta, tb = _sheet(sa, ka), _sheet(sb, kb)
        ra += [f'{sa.title}: {t}' for t in ta if ta[t] != tb[t]]
        ca, cb = _o(sa), _o(sb)
        for k in sorted(ca.keys() | cb.keys()):
            oa, ob = sa._cells.get(k) or sa.cell(*k), sb._cells.get(k) or sb.cell(*k)
            lech = [] if _gia_tri(oa) == _gia_tri(ob) else ['giá trị']
            ma, mb = ka(oa), kb(ob)
            lech += [t for t in ma if ma[t] != mb[t]]
            if (oa.comment and oa.comment.text) != (ob.comment and ob.comment.text):
                lech.append('ghi chú')
            if _lien_ket(oa) != _lien_ket(ob):
                lech.append('liên kết')
            if lech:
                ra.append(f'{sa.title}!{oa.coordinate}: {", ".join(lech)}')
    return ra


def _lien_ket(o):
    h = o.hyperlink
    return h and (h.ref, h.target, h.location, h.tooltip)


def main(argv=None):
    a, b = (argv or sys.argv[1:])[:2]
    ds = so(a, b)
    for c in ds[:IN_TOI_DA]:
        print(c)
    print(f'{len(ds)} chỗ lệch' if ds else 'Trùng')
    return 1 if ds else 0


if __name__ == '__main__':
    sys.exit(main())
