"""So hai file xlsx như openpyxl đọc — kiểm bản Rust của một bước Excel trùng bản Python (rust/README.md): danh sách sheet, từng ô (giá trị,
kiểu giá trị, phông, nền, viền, căn lề, dạng số, khóa ô, ghi chú, liên kết), độ rộng cột, dòng, vùng gộp, cố định dòng, lọc, kiểm tra dữ
liệu, định dạng có điều kiện, tên vùng.

python -m trung_tam.so_xlsx <a.xlsx> <b.xlsx> — trùng: thoát 0; lệch: in chỗ lệch (chỉ vị trí và loại, KHÔNG in giá trị ô), thoát 1."""

import sys

import openpyxl
from openpyxl.styles.cell_style import StyleArray
from openpyxl.worksheet.formula import ArrayFormula, DataTableFormula
from openpyxl.xml.functions import tostring

MAX_PRINTED = 50
STYLE_ATTRIBUTES = ('font', 'fill', 'border', 'alignment', 'number_format', 'protection')


def _cell_value(cell):
    value = cell.value
    if value is None or value == '':                # ô chữ rỗng: openpyxl ghi ra thành ô trống
        return None
    if isinstance(value, (ArrayFormula, DataTableFormula)):
        return type(value).__name__, dict(value), getattr(value, 'text', None)
    return type(value).__name__, value, cell.data_type


def _xml_text(value):
    """Đối tượng openpyxl → chuỗi XML để so."""
    return None if value is None else tostring(value.to_tree())


def _style_reader(workbook):
    """Hàm ô / cột / dòng → {thuộc tính kiểu: chuỗi}, nhớ theo kiểu (file lớn chỉ có vài chục kiểu)."""
    cache = {}

    def style_of(cell):
        style = cell._style or StyleArray()
        if style not in cache:
            # openpyxl bỏ các thuộc tính False của căn lề khi ghi: không có = False
            cache[style] = {attribute: repr(getattr(cell, attribute)).replace('=False', '=None') for attribute in STYLE_ATTRIBUTES} | {'quotePrefix': style.quotePrefix, 'xfId': style.xfId}
        return cache[style]
    return style_of


def _cells(sheet):
    return {key: cell for key, cell in sheet._cells.items() if cell.value not in (None, '') or cell.has_style or cell.comment or cell.hyperlink}


def _sheet_attributes(sheet, style_of):
    """Thuộc tính cả sheet → {tên: giá trị so được}."""
    return {'trạng thái': sheet.sheet_state, 'cố định': sheet.freeze_panes, 'vùng gộp': sorted(cell_range.coord for cell_range in sheet.merged_cells.ranges),
            'lọc': _xml_text(sheet.auto_filter), 'khung nhìn': _xml_text(sheet.views), 'thuộc tính': _xml_text(sheet.sheet_properties),
            'in': (_xml_text(sheet.page_setup), _xml_text(sheet.page_margins), _xml_text(sheet.print_options), sheet.print_area, sheet.print_title_rows, sheet.print_title_cols),
            'khóa sheet': _xml_text(sheet.protection),
            # outlineLevelCol: openpyxl tự tính lại từ các cột (so ở 'cột') mỗi lần ghi
            'dạng sheet': {key: value for key, value in sheet.sheet_format if key != 'outlineLevelCol'},
            'kiểm tra dữ liệu': sorted(_xml_text(validation) for validation in sheet.data_validations.dataValidation),
            'định dạng có điều kiện': sorted((str(rule.sqref), [(_xml_text(cell_range), repr(cell_range.dxf)) for cell_range in rule.rules]) for rule in sheet.conditional_formatting),
            'bảng': sorted(sheet.tables.items()),           # TableList.items() đã là (tên, vùng)
            'tên vùng': sorted((name, value.attr_text) for name, value in sheet.defined_names.items()),
            'cột': sorted((key, dimension.width, dimension.hidden, dimension.min, dimension.max, dimension.outlineLevel, style_of(dimension)) for key, dimension in sheet.column_dimensions.items()),
            'dòng': sorted((key, dimension.height, dimension.hidden, dimension.outlineLevel, style_of(dimension)) for key, dimension in sheet.row_dimensions.items())}


def number_of(first, second):
    """[chỗ lệch] giữa hai file (đường dẫn hay đối tượng file); rỗng = trùng."""
    first_book, second_book = openpyxl.load_workbook(first), openpyxl.load_workbook(second)
    differences = []
    if first_book.sheetnames != second_book.sheetnames:
        return ['danh sách sheet']
    if [(worksheet.title, type(worksheet).__name__) for worksheet in first_book._sheets] != [(worksheet.title, type(worksheet).__name__) for worksheet in second_book._sheets]:
        differences.append('loại sheet')
    if first_book._active_sheet_index != second_book._active_sheet_index:
        differences.append('sheet đang mở')
    if getattr(first_book.calculation, 'fullCalcOnLoad', None) != getattr(second_book.calculation, 'fullCalcOnLoad', None):   # không có <calcPr>: None
        differences.append('tính lại khi mở')
    if sorted((name, value.attr_text) for name, value in first_book.defined_names.items()) != sorted((name, value.attr_text) for name, value in second_book.defined_names.items()):
        differences.append('tên vùng của file')
    first_style_of, second_style_of = _style_reader(first_book), _style_reader(second_book)
    for first_sheet, second_sheet in zip(first_book.worksheets, second_book.worksheets):
        first_attributes, second_attributes = _sheet_attributes(first_sheet, first_style_of), _sheet_attributes(second_sheet, second_style_of)
        differences += [f'{first_sheet.title}: {attribute}' for attribute in first_attributes if first_attributes[attribute] != second_attributes[attribute]]
        first_cells, second_cells = _cells(first_sheet), _cells(second_sheet)
        for key in sorted(first_cells.keys() | second_cells.keys()):
            first_cell, second_cell = first_sheet._cells.get(key) or first_sheet.cell(*key), second_sheet._cells.get(key) or second_sheet.cell(*key)
            cell_differences = [] if _cell_value(first_cell) == _cell_value(second_cell) else ['giá trị']
            first_style, second_style = first_style_of(first_cell), second_style_of(second_cell)
            cell_differences += [attribute for attribute in first_style if first_style[attribute] != second_style[attribute]]
            if (first_cell.comment and first_cell.comment.text) != (second_cell.comment and second_cell.comment.text):
                cell_differences.append('ghi chú')
            if _hyperlink_of(first_cell) != _hyperlink_of(second_cell):
                cell_differences.append('liên kết')
            if cell_differences:
                differences.append(f'{first_sheet.title}!{first_cell.coordinate}: {", ".join(cell_differences)}')
    return differences


def _hyperlink_of(cell):
    link = cell.hyperlink
    return link and (link.ref, link.target, link.location, link.tooltip)


def main(argv=None):
    first, second = (argv or sys.argv[1:])[:2]
    differences = number_of(first, second)
    for difference in differences[:MAX_PRINTED]:
        print(difference)
    print(f'{len(differences)} chỗ lệch' if differences else 'Trùng')
    return 1 if differences else 0


if __name__ == '__main__':
    sys.exit(main())
