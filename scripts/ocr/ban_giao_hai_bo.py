"""Đóng gói bàn giao hai bộ + đối chiếu Excel địa chính theo mã GCN (skill OCR Việt Yên, 16/12/2026).

Bàn giao hai bộ: bộ ĐẠT và bộ CHƯA CHUẨN, mỗi bộ gồm Excel chỉ một sheet BIEU 01 (không sheet đối chiếu
trong file cuối) + ZIP PDF GCN–GT khớp mã hồ sơ + báo cáo lỗi .txt riêng; PDF chưa xác định được hồ sơ
vào ZIP riêng. Xuất nội bộ hiện tại (BIEU 01 + Chưa đạt chuẩn + DoiChieu cùng workbook) giữ nguyên.

Đối chiếu Excel địa chính: tự dò cột mã phát hành (Thiết Sơn cột N, Ngân Xuân cột M — dò theo tiêu đề,
không cố định cột), một mã nhiều thửa nhiều dòng; T/U theo GCN, V/W lấy từ Excel 2 cấp khi dòng còn
trống; lệch số thửa/diện tích ghi CHENH_SO_THUA / CHENH_DIEN_TICH kèm nhãn lỗi chuẩn.
"""

import re
import zipfile
from pathlib import Path

import openpyxl

import config
from ocr import excel_report, validate

DISCREPANCY_LABEL = ('CHENH_SO_THUA', 'CHENH_DIEN_TICH')


def _normalize_code(v):
    return re.sub(r'[^A-Z0-9]', '', config.unaccented(str(v or '')).upper())


def _count(v):
    try:
        return float(str(v).replace(',', '.'))
    except (TypeError, ValueError):
        return None


def _attach(row, label, issue):
    row.setdefault('_issues', [])
    if issue not in row['_issues']:
        row['_issues'].append(issue)
    row.setdefault('_nhan_loi', [])
    if label not in row['_nhan_loi']:
        row['_nhan_loi'].append(label)


# ---------------------------------------------------------------- đối chiếu Excel địa chính
def read_cadastral_excel(path):
    """Excel địa chính → {mã chuẩn: [{'V','W','dien_tich'}]}. Dò cột theo tiêu đề dòng đầu có chứa
    'phát hành'/'số GCN' (mã), 'tờ' + '2 cấp/BĐĐC/địa chính' (V), 'thửa' tương tự (W), 'diện tích'.
    Không dò được cột mã → ValueError nêu rõ."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb.active
        row = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()
    column = {}
    title_row = None
    for i, h in enumerate(row[:10]):
        for j, v in enumerate(h or ()):
            t = config.unaccented(str(v or '')).lower()
            if 'phat hanh' in t or 'so gcn' in t or 'ma gcn' in t:
                column.setdefault('ma', j)
            elif 'dien tich' in t:
                column.setdefault('dien_tich', j)
            elif 'to' in t and any(k in t for k in ('2 cap', 'bddc', 'dia chinh', 'ban do')):
                column.setdefault('V', j)
            elif 'thua' in t and any(k in t for k in ('2 cap', 'bddc', 'dia chinh', 'ban do')):
                column.setdefault('W', j)
        if 'ma' in column:
            title_row = i
            break
    if 'ma' not in column:
        raise ValueError('Excel địa chính không dò được cột mã phát hành GCN (tiêu đề chứa "phát hành"/"số GCN")')
    out = {}
    for h in row[title_row + 1:]:
        if not h or column['ma'] >= len(h):
            continue
        code = _normalize_code(h[column['ma']])
        if not code:
            continue
        get = lambda k: h[column[k]] if k in column and column[k] < len(h) else None  # noqa: E731
        out.setdefault(code, []).append({'V': get('V'), 'W': get('W'), 'dien_tich': _count(get('dien_tich'))})
    return out


def compare_cadastral_excel(rows, path):
    """Gắn đối chiếu vào từng dòng: mã C (hoặc mã hồ sơ) không có trong Excel → MA_KHONG_KHOP;
    có mà V/W trống → điền V/W từ Excel 2 cấp (khớp thửa theo diện tích gần nhất khi nhiều thửa);
    V/W đã có mà không khớp dòng Excel nào → CHENH_SO_THUA; diện tích lệch >0,5 m² → CHENH_DIEN_TICH.
    → {'khop','ma_khong_khop','chenh_so_thua','chenh_dien_tich','dien_vw'}."""
    table = read_cadastral_excel(path)
    result = {'khop': 0, 'ma_khong_khop': 0, 'chenh_so_thua': 0, 'chenh_dien_tich': 0, 'dien_vw': 0}
    for r in rows:
        code = _normalize_code(r.get('C') or r.get('_ma_ho_so'))
        ds = table.get(code)
        if not ds:
            if code:
                _attach(r, 'MA_KHONG_KHOP', f'MA_KHONG_KHOP: mã {r.get("C") or r.get("_ma_ho_so")} không có trong Excel địa chính')
                result['ma_khong_khop'] += 1
            continue
        area = _count(r.get('AA'))
        choose = min(ds, key=lambda d: abs((d['dien_tich'] or 0) - (area or 0))) if area is not None else ds[0]
        v, w = str(r.get('V') or '').strip(), str(r.get('W') or '').strip()
        if not v and not w and choose['V'] is not None and choose['W'] is not None:
            r['V'], r['W'] = choose['V'], choose['W']
            result['dien_vw'] += 1
        elif v and w and not any(str(d['V']).strip().lstrip('0') == v.lstrip('0') and
                                 str(d['W']).strip().lstrip('0') == w.lstrip('0') for d in ds):
            _attach(r, 'CHENH_SO_THUA', f'CHENH_SO_THUA: V/W {v}/{w} không khớp Excel địa chính của mã {code}')
            result['chenh_so_thua'] += 1
            continue
        if area is not None and choose['dien_tich'] is not None and abs(area - choose['dien_tich']) > 0.5:
            _attach(r, 'CHENH_DIEN_TICH',
                 f'CHENH_DIEN_TICH: diện tích GCN {area} lệch Excel địa chính {choose["dien_tich"]}')
            result['chenh_dien_tich'] += 1
            continue
        result['khop'] += 1
    for r in rows:
        validate.assign_error_label(r)
    return result


# ---------------------------------------------------------------- đóng gói hai bộ
def _only_form_01(path):
    """Bỏ mọi sheet trừ BIEU 01 khỏi workbook bàn giao (skill: file cuối chỉ một sheet)."""
    wb = openpyxl.load_workbook(path)
    for name in list(wb.sheetnames):
        if name != excel_report.SHEET_DATA:
            del wb[name]
    wb.save(path)


def _zip_pdfs(files_by_code, codes, destination):
    """ZIP PDF của các hồ sơ cac_ma, tên trong ZIP <Mã>/<tên file>. → (số file, [mã thiếu file])."""
    n, missing = 0, []
    with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED) as z:
        for code in sorted(set(codes)):
            has = False
            for p in files_by_code.get(code) or []:
                if Path(p).is_file():
                    z.write(p, f'{code}/{Path(p).name}')
                    n, has = n + 1, True
            if not has:
                missing.append(code)
    return n, missing


def pack_two_sets(template, assigned_rows, unassigned_rows, files_by_code, folder, base_name, undetermined_pdfs=()):
    """Hai bộ ĐẠT / CHƯA CHUẨN trong folder: mỗi bộ <ten_goc>_DAT.xlsx (chỉ BIEU 01) +
    <ten_goc>_DAT_PDF.zip + <ten_goc>_DAT_loi.txt (tương tự _CHUA_CHUAN); PDF chưa xác định →
    <ten_goc>_CHUA_XAC_DINH_PDF.zip. Không ghi đè file đã có. → tóm tắt dict."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    result = {}
    for label, rows in (('DAT', assigned_rows), ('CHUA_CHUAN', unassigned_rows)):
        xlsx = folder / f'{base_name}_{label}.xlsx'
        if xlsx.exists():
            raise SystemExit(f'✗ Đã có {xlsx}; không ghi đè')
        excel_report.write_report(template, list(rows), xlsx, label, {}, ())
        _only_form_01(xlsx)
        n_pdf, missing = _zip_pdfs(files_by_code, [r.get('_ma_ho_so') for r in rows if r.get('_ma_ho_so')],
                                folder / f'{base_name}_{label}_PDF.zip')
        error = []
        for r in rows:
            issues = list(dict.fromkeys([r.get('_ly_do_chua_dat', '')] + list(r.get('_issues', []))))
            issues = [v for v in issues if v]
            if issues:
                error.append(f"{r.get('_ma_ho_so', '')} | {r.get('H', '')} | {' | '.join(issues)}")
        error += [f'{code} | THIẾU PDF GCN/GT khớp mã' for code in missing]
        (folder / f'{base_name}_{label}_loi.txt').write_text(
            '\n'.join(error) + ('\n' if error else 'Không có lỗi.\n'), encoding='utf-8')
        result[label] = {'xlsx': str(xlsx), 'dong': len(rows), 'pdf': n_pdf, 'thieu_pdf': missing, 'loi': len(error)}
    if undetermined_pdfs:
        destination = folder / f'{base_name}_CHUA_XAC_DINH_PDF.zip'
        with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED) as z:
            for p in undetermined_pdfs:
                if Path(p).is_file():
                    z.write(p, Path(p).name)
        result['CHUA_XAC_DINH'] = {'zip': str(destination), 'pdf': len(undetermined_pdfs)}
    return result
