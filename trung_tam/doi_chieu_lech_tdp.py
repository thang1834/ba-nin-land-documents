"""Đối chiếu khô (dry-run) lệch Chi tiết ↔ sheet phụ Đất ở/Đất NN của file TDP Việt Yên (#1079, 20/12/2026).

Chỉ ĐỌC file .xlsx tại máy: không ghi DB, không ghi sheet, không gọi Drive, không tự sửa ô nào —
báo cáo để người quản trị tự quyết sửa bên nào. Sinh ra sau khi Mỏ Thổ đổi Chi tiết cột Trạng thái /
Ghi chú / In lại từ lookup sang giá trị cố định đồng bộ từ sheet phụ (20/12/2026, giảm lag cuộn):
sửa một bên không còn tự sang bên kia, báo cáo ngày 20/12/2026 thấy 60 ô lệch (Trạng thái 26,
In lại 11, Ghi chú 5, Thông tin chủ tĩnh 18). Lệnh này bắt đúng dạng lệch đó theo khóa tờ_thửa,
phân loại theo cột và sheet nguồn (loại đất), trước khi in đơn / làm báo cáo.

Khuôn như các TDP đã import: tiêu đề dòng 2, dữ liệu từ dòng 3, cột dò theo tiêu đề chứ không ghim
chữ cái (Mỏ Thổ Trạng thái/Ghi chú/In lại là C/O/P, TDP khác In lại là Q). Bốn cột đối chiếu:
Trạng thái, Ghi chú, In lại, Thông tin chủ. Ô công thức (kể cả ArrayFormula tra sheet Quy chủ ở
cột chủ Mỏ Thổ) so bằng giá trị đã lưu trong file; công thức chưa có giá trị lưu (file chưa từng
được Excel/Google Sheets tính) thì liệt vào cảnh báo "chưa đối chiếu được", không đoán là lệch
hay khớp. So sánh sau chuẩn hoá NFC + cắt khoảng trắng đầu/cuối, phân biệt hoa/thường ('Đã in'
≠ 'đã in' — danh mục viết thường). Dòng ngăn mục / dòng trống (không tờ, không thửa) bỏ qua;
dòng hỏng khóa (thiếu một nửa khóa, tờ/thửa không phải số nguyên), mã trùng trong một sheet hay
giữa các sheet nguồn, thửa thiếu/thừa giữa Chi tiết và sheet nguồn đều báo thành lỗi cấu trúc và
loại khỏi phần so giá trị, không crash, không sửa. Chủ ở Chi tiết là giá trị tĩnh trong khi các
dòng khác dùng công thức (dạng 18 ô J tĩnh ở Mỏ Thổ) mà hiện khớp giá trị thì cảnh báo riêng:
khớp hôm nay nhưng quy chủ sau sẽ không tự cập nhật.
"""

import hashlib
from collections import Counter
from pathlib import Path

import openpyxl
from openpyxl.worksheet.formula import ArrayFormula

from trung_tam.dong_bo_tdp import normalize
from trung_tam.kiem_tra_sheet_tdp import _column_index, _parcel_code   # dò cột theo tiêu đề dòng 2 + mã tờ_thửa, chung khuôn TDP

DETAIL_SHEET = 'Chi tiết'
SOURCE_SHEETS = ('Đất ở', 'Đất NN', 'Đất khác')          # Đất khác tùy chọn như kiem_tra_sheet_tdp
REQUIRED_SOURCE_SHEETS = ('Đất ở', 'Đất NN')
COMPARE_COLUMNS = (('trang_thai', 'Trạng thái'), ('ghi_chu', 'Ghi chú'),
                 ('in_lai', 'In lại'), ('chu', 'Thông tin chủ'))
REQUIRED_COLUMN_TITLES = {'to_2': 'Số tờ bản đồ (2 cấp)', 'thua_2': 'Số thứ tự thửa đất (2 cấp)',
                    **dict(COMPARE_COLUMNS)}
LIST_LIMIT = 100          # mã liệt kê tối đa mỗi mục lỗi/cảnh báo; phần còn chỉ đếm (như kiem_tra_sheet_tdp)


def _cell(formula_ws, value_ws, row, column):
    """Một ô → (giá trị thô, 'cong_thuc'|'tinh', có giá trị để so không).

    Ô công thức lấy giá trị đã lưu ở bản data_only; chưa có giá trị lưu → (None, 'cong_thuc', False).
    """
    cell = formula_ws.cell(row=row, column=column + 1)
    if cell.data_type == 'f' or isinstance(cell.value, ArrayFormula) \
            or (isinstance(cell.value, str) and cell.value.startswith('=')):
        v = value_ws.cell(row=row, column=column + 1).value
        return v, 'cong_thuc', v is not None
    return cell.value, 'tinh', True


def _read_sheet(formula_ws, value_ws, name, errors):
    """Đọc một sheet → ({mã: {'row', 'cells': {khóa cột: (giá trị, dạng, có giá trị)}}}, {mã loại vì trùng},
    số dòng bỏ qua). Lỗi thiếu cột / trùng mã / dòng hỏng khóa ghi vào `errors`, dòng đó không vào kết quả.
    """
    column = _column_index(formula_ws)
    missing_columns = [REQUIRED_COLUMN_TITLES[k] for k in REQUIRED_COLUMN_TITLES if k not in column]
    if missing_columns:
        errors.append({'loai': 'thieu_cot', 'sheet': name, 'cot': missing_columns})
        return {}, set(), 0
    rows, rows_by_code, skipped = {}, {}, 0
    for r in range(3, formula_ws.max_row + 1):
        map_sheet, _, _ = _cell(formula_ws, value_ws, r, column['to_2'])
        parcel, _, _ = _cell(formula_ws, value_ws, r, column['thua_2'])
        if not normalize(map_sheet) and not normalize(parcel):
            skipped += 1                       # dòng ngăn mục "TDP CŨ: …" / dòng trống
            continue
        code = _parcel_code(map_sheet, parcel)
        if not code:
            errors.append({'loai': 'dong_hong', 'sheet': name, 'dong': r,
                        'to': normalize(map_sheet), 'thua': normalize(parcel)})
            continue
        rows_by_code.setdefault(code, []).append(r)
        if code in rows:
            continue
        cells = {k: _cell(formula_ws, value_ws, r, column[k]) for k, _ in COMPARE_COLUMNS}
        if 'ma_loai_dat' in column:
            cells['ma_loai_dat'] = _cell(formula_ws, value_ws, r, column['ma_loai_dat'])
        rows[code] = {'row': r, 'cells': cells}
    duplicates = {code for code, codes in rows_by_code.items() if len(codes) > 1}
    for code in sorted(duplicates, key=_code_key):
        errors.append({'loai': 'ma_trung', 'sheet': name, 'ma': code, 'dong': rows_by_code[code]})
        del rows[code]
    return rows, duplicates, skipped


def _code_key(code):
    map_sheet, _, parcel = code.partition('_')
    return int(map_sheet), int(parcel)


def _listed_codes(codes):
    return sorted(codes, key=_code_key)[:LIST_LIMIT]


def reconcile(path):
    """Đối chiếu khô một file sheet TDP → báo cáo dict (JSON được) {ok, lech, loi_cau_truc, canh_bao, thong_ke}.

    `ok` = không ô lệch và không lỗi cấu trúc. Mỗi mục `lech`: {ma, cot, sheet_nguon, ma_loai_dat,
    gia_tri_chi_tiet, gia_tri_nguon, dang_chi_tiet, dang_nguon ('tinh'|'cong_thuc'), dong_chi_tiet,
    dong_nguon}. Báo cáo chứa giá trị thật của ô (tên chủ, ghi chú) để sửa tay — file tại máy,
    không dán công khai; CLI có cờ che giá trị khi cần chia sẻ.
    """
    p = Path(path)
    errors, warnings, mismatches = [], [], []
    formula_wb = openpyxl.load_workbook(p, data_only=False)
    value_wb = openpyxl.load_workbook(p, data_only=True)
    try:
        stats = {'tep': p.name, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
                    'sheet': list(formula_wb.sheetnames)}
        missing_sheets = [s for s in (DETAIL_SHEET, *REQUIRED_SOURCE_SHEETS) if s not in formula_wb.sheetnames]
        if missing_sheets:
            errors.append({'loai': 'thieu_sheet', 'sheet': missing_sheets})

        detail, detail_excluded, skipped = {}, set(), {}
        if DETAIL_SHEET in formula_wb.sheetnames:
            detail, detail_excluded, skipped[DETAIL_SHEET] = _read_sheet(
                formula_wb[DETAIL_SHEET], value_wb[DETAIL_SHEET], DETAIL_SHEET, errors)
        source, source_excluded = {}, set()
        for name in SOURCE_SHEETS:
            if name not in formula_wb.sheetnames:
                continue
            rows, duplicates, skipped[name] = _read_sheet(formula_wb[name], value_wb[name], name, errors)
            source_excluded |= duplicates
            for code, d in rows.items():
                if code in source:
                    errors.append({'loai': 'ma_trung_giua_sheet_nguon', 'ma': code,
                                'sheet': [source[code][0], name]})
                    source_excluded.add(code)
                    del source[code]
                elif code not in source_excluded:
                    source[code] = (name, d)

        # Thiếu/thừa chỉ tính thửa đọc được sạch; mã đã loại vì trùng đã có lỗi riêng, không báo chồng.
        missing = set(source) - set(detail) - detail_excluded
        extra = set(detail) - set(source) - source_excluded
        if missing:
            errors.append({'loai': 'thieu_o_chi_tiet', 'so': len(missing), 'ma': _listed_codes(missing)})
        if extra:
            errors.append({'loai': 'thua_o_chi_tiet', 'so': len(extra), 'ma': _listed_codes(extra)})

        common = sorted(set(detail) & set(source), key=_code_key)
        unreadable, static_owners = [], []
        has_formula_owner = any(detail[code]['cells']['chu'][1] == 'cong_thuc' for code in common)
        for code in common:
            source_name, source_row = source[code]
            for k, column_title in COMPARE_COLUMNS:
                detail_value, detail_kind, detail_has_value = detail[code]['cells'][k]
                source_value, source_kind, source_has_value = source_row['cells'][k]
                if not detail_has_value or not source_has_value:
                    unreadable.append({'ma': code, 'cot': column_title, 'sheet_nguon': source_name,
                                           'phia': 'chi_tiet' if not detail_has_value else 'nguon'})
                    continue
                if normalize(detail_value) != normalize(source_value):
                    mismatches.append({'ma': code, 'cot': column_title, 'sheet_nguon': source_name,
                                 'ma_loai_dat': normalize(source_row['cells']['ma_loai_dat'][0])
                                 if 'ma_loai_dat' in source_row['cells'] else '',
                                 'gia_tri_chi_tiet': normalize(detail_value), 'gia_tri_nguon': normalize(source_value),
                                 'dang_chi_tiet': detail_kind, 'dang_nguon': source_kind,
                                 'dong_chi_tiet': detail[code]['row'], 'dong_nguon': source_row['row']})
                elif k == 'chu' and detail_kind == 'tinh' and has_formula_owner:
                    static_owners.append(code)
        if unreadable:
            warnings.append({'loai': 'khong_doc_duoc_gia_tri', 'so': len(unreadable),
                             'muc': unreadable[:LIST_LIMIT],
                             'ghi_chu': 'ô công thức chưa có giá trị lưu trong file — mở bằng '
                                        'Excel/Google Sheets cho tính lại rồi tải bản tươi, chưa kết luận lệch/khớp'})
        if static_owners:
            warnings.append({'loai': 'chu_tinh', 'so': len(static_owners), 'ma': _listed_codes(static_owners),
                             'ghi_chu': 'Thông tin chủ ở Chi tiết là giá trị tĩnh trong khi dòng khác dùng '
                                        'công thức (tra Quy chủ): hiện khớp sheet nguồn nhưng quy chủ sau '
                                        'sẽ không tự cập nhật'})

        by_column = Counter(x['cot'] for x in mismatches)
        by_sheet = Counter(x['sheet_nguon'] for x in mismatches)
        stats.update({
            'thua_chi_tiet': len(detail), 'thua_nguon': len(source), 'thua_doi_chieu': len(common),
            'o_lech': len(mismatches), 'thua_lech': len({x['ma'] for x in mismatches}),
            'lech_theo_cot': {name: by_column.get(name, 0) for _, name in COMPARE_COLUMNS},
            'lech_theo_sheet_nguon': {name: by_sheet.get(name, 0) for name in SOURCE_SHEETS
                                      if name in formula_wb.sheetnames},
            'lech_theo_cot_va_sheet': {column_title: {name: sum(1 for x in mismatches
                                                          if x['cot'] == column_title and x['sheet_nguon'] == name)
                                                 for name in SOURCE_SHEETS if name in formula_wb.sheetnames}
                                       for _, column_title in COMPARE_COLUMNS},
            'dong_hong': sum(1 for x in errors if x['loai'] == 'dong_hong'),
            'dong_bo_qua': skipped,
        })
        return {'ok': not mismatches and not errors, 'lech': mismatches, 'loi_cau_truc': errors,
                'canh_bao': warnings, 'thong_ke': stats}
    finally:
        formula_wb.close()
        value_wb.close()
