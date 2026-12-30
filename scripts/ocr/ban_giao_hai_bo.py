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

NHAN_CHENH = ('CHENH_SO_THUA', 'CHENH_DIEN_TICH')


def _chuan_ma(v):
    return re.sub(r'[^A-Z0-9]', '', config.unaccented(str(v or '')).upper())


def _so(v):
    try:
        return float(str(v).replace(',', '.'))
    except (TypeError, ValueError):
        return None


def _gan(row, nhan, issue):
    row.setdefault('_issues', [])
    if issue not in row['_issues']:
        row['_issues'].append(issue)
    row.setdefault('_nhan_loi', [])
    if nhan not in row['_nhan_loi']:
        row['_nhan_loi'].append(nhan)


# ---------------------------------------------------------------- đối chiếu Excel địa chính
def doc_excel_dia_chinh(path):
    """Excel địa chính → {mã chuẩn: [{'V','W','dien_tich'}]}. Dò cột theo tiêu đề dòng đầu có chứa
    'phát hành'/'số GCN' (mã), 'tờ' + '2 cấp/BĐĐC/địa chính' (V), 'thửa' tương tự (W), 'diện tích'.
    Không dò được cột mã → ValueError nêu rõ."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb.active
        hang = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()
    cot = {}
    dong_tieu_de = None
    for i, h in enumerate(hang[:10]):
        for j, v in enumerate(h or ()):
            t = config.unaccented(str(v or '')).lower()
            if 'phat hanh' in t or 'so gcn' in t or 'ma gcn' in t:
                cot.setdefault('ma', j)
            elif 'dien tich' in t:
                cot.setdefault('dien_tich', j)
            elif 'to' in t and any(k in t for k in ('2 cap', 'bddc', 'dia chinh', 'ban do')):
                cot.setdefault('V', j)
            elif 'thua' in t and any(k in t for k in ('2 cap', 'bddc', 'dia chinh', 'ban do')):
                cot.setdefault('W', j)
        if 'ma' in cot:
            dong_tieu_de = i
            break
    if 'ma' not in cot:
        raise ValueError('Excel địa chính không dò được cột mã phát hành GCN (tiêu đề chứa "phát hành"/"số GCN")')
    out = {}
    for h in hang[dong_tieu_de + 1:]:
        if not h or cot['ma'] >= len(h):
            continue
        ma = _chuan_ma(h[cot['ma']])
        if not ma:
            continue
        lay = lambda k: h[cot[k]] if k in cot and cot[k] < len(h) else None  # noqa: E731
        out.setdefault(ma, []).append({'V': lay('V'), 'W': lay('W'), 'dien_tich': _so(lay('dien_tich'))})
    return out


def doi_chieu_excel_dia_chinh(rows, path):
    """Gắn đối chiếu vào từng dòng: mã C (hoặc mã hồ sơ) không có trong Excel → MA_KHONG_KHOP;
    có mà V/W trống → điền V/W từ Excel 2 cấp (khớp thửa theo diện tích gần nhất khi nhiều thửa);
    V/W đã có mà không khớp dòng Excel nào → CHENH_SO_THUA; diện tích lệch >0,5 m² → CHENH_DIEN_TICH.
    → {'khop','ma_khong_khop','chenh_so_thua','chenh_dien_tich','dien_vw'}."""
    bang = doc_excel_dia_chinh(path)
    kq = {'khop': 0, 'ma_khong_khop': 0, 'chenh_so_thua': 0, 'chenh_dien_tich': 0, 'dien_vw': 0}
    for r in rows:
        ma = _chuan_ma(r.get('C') or r.get('_ma_ho_so'))
        ds = bang.get(ma)
        if not ds:
            if ma:
                _gan(r, 'MA_KHONG_KHOP', f'MA_KHONG_KHOP: mã {r.get("C") or r.get("_ma_ho_so")} không có trong Excel địa chính')
                kq['ma_khong_khop'] += 1
            continue
        dt = _so(r.get('AA'))
        chon = min(ds, key=lambda d: abs((d['dien_tich'] or 0) - (dt or 0))) if dt is not None else ds[0]
        v, w = str(r.get('V') or '').strip(), str(r.get('W') or '').strip()
        if not v and not w and chon['V'] is not None and chon['W'] is not None:
            r['V'], r['W'] = chon['V'], chon['W']
            kq['dien_vw'] += 1
        elif v and w and not any(str(d['V']).strip().lstrip('0') == v.lstrip('0') and
                                 str(d['W']).strip().lstrip('0') == w.lstrip('0') for d in ds):
            _gan(r, 'CHENH_SO_THUA', f'CHENH_SO_THUA: V/W {v}/{w} không khớp Excel địa chính của mã {ma}')
            kq['chenh_so_thua'] += 1
            continue
        if dt is not None and chon['dien_tich'] is not None and abs(dt - chon['dien_tich']) > 0.5:
            _gan(r, 'CHENH_DIEN_TICH',
                 f'CHENH_DIEN_TICH: diện tích GCN {dt} lệch Excel địa chính {chon["dien_tich"]}')
            kq['chenh_dien_tich'] += 1
            continue
        kq['khop'] += 1
    for r in rows:
        validate.gan_nhan_loi(r)
    return kq


# ---------------------------------------------------------------- đóng gói hai bộ
def _chi_bieu_01(path):
    """Bỏ mọi sheet trừ BIEU 01 khỏi workbook bàn giao (skill: file cuối chỉ một sheet)."""
    wb = openpyxl.load_workbook(path)
    for ten in list(wb.sheetnames):
        if ten != excel_report.SHEET_DATA:
            del wb[ten]
    wb.save(path)


def _zip_pdf(tep_theo_ma, cac_ma, dich):
    """ZIP PDF của các hồ sơ cac_ma, tên trong ZIP <Mã>/<tên file>. → (số file, [mã thiếu file])."""
    n, thieu = 0, []
    with zipfile.ZipFile(dich, 'w', zipfile.ZIP_DEFLATED) as z:
        for ma in sorted(set(cac_ma)):
            co = False
            for p in tep_theo_ma.get(ma) or []:
                if Path(p).is_file():
                    z.write(p, f'{ma}/{Path(p).name}')
                    n, co = n + 1, True
            if not co:
                thieu.append(ma)
    return n, thieu


def dong_goi_hai_bo(template, rows_dat, rows_chua, tep_theo_ma, thu_muc, ten_goc, pdf_chua_xac_dinh=()):
    """Hai bộ ĐẠT / CHƯA CHUẨN trong folder: mỗi bộ <ten_goc>_DAT.xlsx (chỉ BIEU 01) +
    <ten_goc>_DAT_PDF.zip + <ten_goc>_DAT_loi.txt (tương tự _CHUA_CHUAN); PDF chưa xác định →
    <ten_goc>_CHUA_XAC_DINH_PDF.zip. Không ghi đè file đã có. → tóm tắt dict."""
    thu_muc = Path(thu_muc)
    thu_muc.mkdir(parents=True, exist_ok=True)
    kq = {}
    for nhan, rows in (('DAT', rows_dat), ('CHUA_CHUAN', rows_chua)):
        xlsx = thu_muc / f'{ten_goc}_{nhan}.xlsx'
        if xlsx.exists():
            raise SystemExit(f'✗ Đã có {xlsx}; không ghi đè')
        excel_report.write_report(template, list(rows), xlsx, nhan, {}, ())
        _chi_bieu_01(xlsx)
        n_pdf, thieu = _zip_pdf(tep_theo_ma, [r.get('_ma_ho_so') for r in rows if r.get('_ma_ho_so')],
                                thu_muc / f'{ten_goc}_{nhan}_PDF.zip')
        loi = []
        for r in rows:
            van_de = list(dict.fromkeys([r.get('_ly_do_chua_dat', '')] + list(r.get('_issues', []))))
            van_de = [v for v in van_de if v]
            if van_de:
                loi.append(f"{r.get('_ma_ho_so', '')} | {r.get('H', '')} | {' | '.join(van_de)}")
        loi += [f'{ma} | THIẾU PDF GCN/GT khớp mã' for ma in thieu]
        (thu_muc / f'{ten_goc}_{nhan}_loi.txt').write_text(
            '\n'.join(loi) + ('\n' if loi else 'Không có lỗi.\n'), encoding='utf-8')
        kq[nhan] = {'xlsx': str(xlsx), 'dong': len(rows), 'pdf': n_pdf, 'thieu_pdf': thieu, 'loi': len(loi)}
    if pdf_chua_xac_dinh:
        dich = thu_muc / f'{ten_goc}_CHUA_XAC_DINH_PDF.zip'
        with zipfile.ZipFile(dich, 'w', zipfile.ZIP_DEFLATED) as z:
            for p in pdf_chua_xac_dinh:
                if Path(p).is_file():
                    z.write(p, Path(p).name)
        kq['CHUA_XAC_DINH'] = {'zip': str(dich), 'pdf': len(pdf_chua_xac_dinh)}
    return kq
