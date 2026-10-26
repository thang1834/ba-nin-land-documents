"""
Tổng hợp tình trạng toàn trình: bước nào đã chạy, số liệu chính, còn thiếu gì (theo trường), bước kế tiếp cần gì.

Chỉ đọc các kết quả đã có trong data/<địa bàn>/dot/<mã phiên>/ và đếm file đầu vào; không OCR, không gọi dịch vụ ngoài,
không sửa gì. In ra màn hình và ghi data/_he_thong/tinh_trang/TINH_TRANG_<ngày_giờ>.md để gửi cho tổ.

Cách chạy:
  python -X utf8 scripts/tinh_trang.py            # toàn bộ
  python -X utf8 scripts/tinh_trang.py --khong-ghi  # chỉ in, không ghi file
"""

import argparse
import collections
import re
import json
import sys
from datetime import datetime
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

TRACKER_REQUIRED = ['Chủ sử dụng xác minh', 'Số CCCD', 'Địa chỉ thường trú']   # Bước 3 cần ngoài các cột trạng thái
REPORT_KEYS = [('C', 'Số phát hành'), ('D', 'Ngày cấp'), ('E', 'Số vào sổ'), ('H', 'Họ tên'), ('I', 'CCCD'), ('J', 'Ngày sinh'),
               ('T', 'Tờ'), ('U', 'Thửa'), ('Z', 'Loại đất'), ('AA', 'Diện tích')]


def _mtime(p):
    return datetime.fromtimestamp(Path(p).stat().st_mtime).strftime('%d/%m/%Y %H:%M')


def _load_json(p):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _sheet_rows(path, sheet, header_row=1):
    """Đọc một sheet thành list dict theo header (chỉ giá trị), bỏ dòng trống."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if sheet not in wb.sheetnames:
        return [], []
    ws = wb[sheet]
    rows = list(ws.iter_rows(min_row=header_row, values_only=True))
    if not rows:
        return [], []
    hdr = [str(h).strip() if h is not None else '' for h in rows[0]]
    out = [dict(zip(hdr, r)) for r in rows[1:] if any(v not in (None, '') for v in r)]
    return hdr, out


def _blank(v):
    return v is None or str(v).strip() == ''


# ----------------------------------------------------------------------------
# Từng bước
# ----------------------------------------------------------------------------
def inputs(dd):
    raw = sorted(p.name for p in dd['INPUT_EXCEL'].glob('*.xls*')) if dd['INPUT_EXCEL'].exists() else []
    inc = dd['INPUT_HO_SO']
    pdfs = len(list(inc.rglob('*.pdf'))) if inc.exists() else 0
    zips = len(list(inc.rglob('*.zip'))) if inc.exists() else 0
    return {'excel': raw, 'pdf': pdfs, 'zip': zips}


def _cac_dot(dd):
    """[(mã đợt, thu_muc_dot)] trong dot/ của địa bàn, theo tên."""
    dot_dir = dd['DOT_DIR']
    return [(d.name, config.thu_muc_dot(d.name, dot_dir)) for d in sorted(dot_dir.iterdir()) if d.is_dir()] if dot_dir and dot_dir.exists() else []


def stage1(dd):
    out = []
    for ma_dot, td in _cac_dot(dd):
        d = td['PHAN_LOAI']
        f = d / config.PHAN_LOAI_FILE
        if not f.exists():
            continue
        log = _load_json(d / 'phan_loai.json') or {}
        b = log.get('buoc', {})
        out.append({'run_id': ma_dot, 'luc': _mtime(f), 'file': f,
                    'sau_gop': b.get('gop', {}).get('sau_gop'), 'thu_hoi': b.get('thu_hoi', {}).get('loai'),
                    'ubnd': b.get('ubnd', {}).get('tach'), 'da_xu_ly': b.get('da_xu_ly', {}).get('loai'),
                    'phan_loai': b.get('phan_loai', {}), 'tong_hop': log.get('ket_qua', {}).get('tong_hop'),
                    'can_ra_soat': log.get('ket_qua', {}).get('can_ra_soat'),
                    'thieu_log': not log})
    return out


def stage2(dd):
    f = dd['THEO_DOI_PATH']
    if not f.exists():
        return None
    hdr, rows = _sheet_rows(f, 'THEO DÕI')
    n = len(rows)
    xm = collections.Counter(str(r.get('Xác minh chủ') or 'trống') for r in rows)
    gcn = collections.Counter(str(r.get('Tình trạng cấp GCN') or 'trống') for r in rows)
    thieu = {c: sum(1 for r in rows if _blank(r.get(c))) for c in TRACKER_REQUIRED}
    du_dieu_kien = sum(1 for r in rows if r.get('Xác minh chủ') == 'Đã xác minh' and r.get('Tình trạng cấp GCN') == 'Chưa cấp'
                       and r.get('Đồng sử dụng') == 'Không' and all(not _blank(r.get(c)) for c in TRACKER_REQUIRED))
    _, xung_dot = _sheet_rows(f, 'Xung đột nguồn')
    return {'file': f, 'luc': _mtime(f), 'so_thua': n, 'xac_minh': dict(xm), 'cap_gcn': dict(gcn), 'thieu': thieu,
            'du_dieu_kien': du_dieu_kien, 'xung_dot': len(xung_dot)}


def stage3(dd):
    """Đơn Word của mọi đợt (dot/<mã>/bieu_mau/) gộp lại; file lý do mới nhất."""
    bms = [td['BIEU_MAU'] for _, td in _cac_dot(dd) if td['BIEU_MAU'].exists()]
    if not bms:
        return None
    don = collections.Counter()
    for bm in bms:
        for d in bm.iterdir():
            if d.is_dir():
                don[d.name] += len(list(d.glob('*.docx')))
    don = dict(don)
    ly_do = sorted((f for bm in bms for f in bm.glob('LY_DO_CHUA_TAO*.xlsx')), key=lambda p: p.stat().st_mtime)
    reasons = collections.Counter()
    n_ly_do = 0
    if ly_do:
        hdr, rows = _sheet_rows(ly_do[-1], openpyxl.load_workbook(ly_do[-1], read_only=True).sheetnames[0])
        col = next((h for h in hdr if 'Lý do' in h), None)
        for r in rows:
            n_ly_do += 1
            for part in str(r.get(col) or '').split(';'):
                part = part.strip()
                if part:
                    reasons[part.split(':')[0][:60]] += 1
    if not any(don.values()) and not ly_do:
        return None
    return {'don': don, 'ly_do_file': ly_do[-1] if ly_do else None, 'luc': _mtime(ly_do[-1]) if ly_do else None,
            'n_chua_tao': n_ly_do, 'ly_do': reasons.most_common(6)}


def stage4(dd):
    out = []
    for ma_dot, td in _cac_dot(dd):
        d = td['DOT']
        if not (td['MANIFEST'].exists() or td['TONG_KET'].exists() or td['HO_SO'].exists()):
            continue                      # đợt chưa chạy Bước 4
        tk = _load_json(d / 'tong_ket.json')
        sheets = sorted(d.glob('ra_soat*.xlsx'), key=lambda p: p.stat().st_mtime)
        item = {'batch_id': d.name, 'dang_chay': tk is None, 'tong_ket': tk or {}, 'ra_soat': sheets[-1] if sheets else None,
                'luc': _mtime(d / 'tong_ket.json') if tk else _mtime(d)}
        if sheets:
            hdr, rows = _sheet_rows(sheets[-1], 'Rà soát')
            item['dong'] = len(rows)
            item['trang_thai'] = dict(collections.Counter(str(r.get('Trạng thái rà soát') or 'Chưa kiểm') for r in rows))
            cols = {k: next((h for h in hdr if h.startswith(k + ' ·')), None) for k, _ in REPORT_KEYS}
            item['thieu'] = {k: sum(1 for r in rows if r.get('Trạng thái rà soát') != 'Loại bỏ' and _blank(r.get(cols[k])))
                             for k, _ in REPORT_KEYS if cols[k]}
            item['du_cdij'] = sum(1 for r in rows if str(r.get('Phân loại C,D,I,J (OCR)') or '').startswith('Đủ'))
            m = _load_json(d / 'manifest.json') or {}
            item['bo_qua'] = sum(1 for f in m.get('files', []) if f.get('trang_thai') != 'ok')
        dg = td['DANH_GIA'] / f'{d.name}.md'
        if dg.exists():                      # điểm chấm theo bộ chuẩn (scripts/danh_gia_ocr.py)
            mm = re.search(r'\*\*Đúng (\d+)/(\d+) ô = ([\d.,]+)%\*\*', dg.read_text(encoding='utf-8'))
            item['danh_gia'] = f'{mm.group(1)}/{mm.group(2)} ô ({mm.group(3)}%)' if mm else 'có file'
        out.append(item)
    return out


def stage5(dd):
    out = []
    for ma_dot, td in _cac_dot(dd):
        d = td['BAO_CAO']
        files = sorted(d.glob('*.xlsx'), key=lambda p: p.stat().st_mtime) if d.exists() else []
        if not files:
            continue
        k = (_load_json(td['LOG'] / f'{files[-1].stem}_kiem.json')        # file kiểm của đúng báo cáo mới nhất
             or _load_json(td['LOG'] / 'kiem_bao_cao.json') or {})          # báo cáo xuất trước 24/10/2026: một file kiểm chung
        kc = k.get('kiem_cong_thuc', {})
        out.append({'batch_id': ma_dot, 'file': files[-1], 'luc': _mtime(files[-1]), 'dat': kc.get('dat'),
                    'loi': kc.get('loi', []), 'dong': k.get('dong'), 'du_cdij': k.get('du_CDIJ'), 'chua_kiem': k.get('chua_kiem')})
    return out


# ----------------------------------------------------------------------------
# Dựng báo cáo
# ----------------------------------------------------------------------------
def build(root, dia_ban=None):
    """Báo cáo Markdown cho một địa bàn (mặc định: địa bàn trong data/cau_hinh.json của root)."""
    root = Path(root)
    dia_ban = dia_ban or config.chon_dia_ban(root)
    L = []
    add = L.append
    add(f'# Tình trạng xử lý — {datetime.now().strftime("%d/%m/%Y %H:%M")}')
    if not dia_ban:
        co = config.liet_ke_dia_ban(root)
        add(f'Thư mục dự án: `{root}` — **chưa chọn địa bàn**. ' + (f'Địa bàn đã có: {", ".join(co)} — chọn ở thanh bên giao diện hoặc --dia-ban.' if co
            else 'Chưa có địa bàn nào: tạo bằng nút "Thêm địa bàn" trên giao diện (data/<tinh>/<phuong>/dau_vao/).'))
        return '\n'.join(L)
    dd = config.duong_dan(root, dia_ban)
    inp = inputs(dd)
    s1, s2, s3, s4, s5 = stage1(dd), stage2(dd), stage3(dd), stage4(dd), stage5(dd)
    add(f'Thư mục dự án: `{root}` — địa bàn `{dia_ban}` (`{dd["DIA_BAN_DIR"].relative_to(root)}`)')
    add('')
    add('## Đầu vào')
    add(f'- Excel trong `dau_vao/excel`: {len(inp["excel"])} file' + (' — ' + ', '.join(inp['excel']) if inp['excel'] else ' — **chưa có**'))
    add(f'- Hồ sơ quét trong `dau_vao/ho_so_quet`: {inp["pdf"]} PDF, {inp["zip"]} ZIP' + ('' if inp['pdf'] or inp['zip'] else ' — **chưa có**'))
    add('')

    # ---- Luồng Excel
    add('## Luồng Excel đất đai')
    add('')
    add('| Bước | Trạng thái | Số liệu | Còn thiếu |')
    add('|---|---|---|---|')
    if s1:
        r = s1[-1]
        pl = ', '.join(f'{k} {v.get("tong")} (có chủ {v.get("co_chu")}, chưa {v.get("chua_co_chu")})' for k, v in r['phan_loai'].items())
        add(f'| Bước 1 Phân loại | Đã chạy — phiên `{r["run_id"]}` ({r["luc"]}){", phiên khác: " + ", ".join(x["run_id"] for x in s1[:-1]) if len(s1) > 1 else ""} '
            f'| Sau gộp {r["sau_gop"]} → thu hồi −{r["thu_hoi"]}, UBND −{r["ubnd"]}, đã xử lý −{r["da_xu_ly"]} → TỔNG HỢP **{r["tong_hop"]}**; {pl} '
            f'| Cần rà soát: **{r["can_ra_soat"]}** thửa (sheet `Cần rà soát`: mã đất ghép / thiếu khóa) |')
    else:
        add('| Bước 1 Phân loại | **Chưa chạy** | — | Cần Excel trong `dau_vao/excel` |')
    if s2:
        xm = s2['xac_minh']; gcn = s2['cap_gcn']
        thieu = ', '.join(f'{c}: {n}' for c, n in s2['thieu'].items())
        add(f'| Bước 2 Sổ theo dõi | Đã tạo ({s2["luc"]}), {s2["so_thua"]} thửa; xung đột nguồn {s2["xung_dot"]} '
            f'| Xác minh chủ: {", ".join(f"{k} {v}" for k, v in xm.items())}; Cấp GCN: {", ".join(f"{k} {v}" for k, v in gcn.items())}; đủ điều kiện làm đơn **{s2["du_dieu_kien"]}** '
            f'| Trống — {thieu} |')
    else:
        add('| Bước 2 Sổ theo dõi | **Chưa tạo** | — | Cần kết quả Bước 1 |')
    if s3:
        don = ', '.join(f'{k} {v}' for k, v in s3['don'].items())
        ly = '; '.join(f'{k} ({v})' for k, v in s3['ly_do']) or '—'
        add(f'| Bước 3 Đơn Word | Đã chạy ({s3["luc"]}) | Đơn: {don}; chưa tạo {s3["n_chua_tao"]} thửa | Lý do (gộp): {ly} |')
    else:
        add('| Bước 3 Đơn Word | **Chưa chạy** | — | Cần sổ theo dõi có dòng đủ điều kiện |')
    add('')
    add('**Bước tiếp theo (luồng Excel):** ' + next_excel(inp, s1, s2, s3))
    add('')

    # ---- Luồng OCR
    add('## Luồng hồ sơ quét')
    add('')
    if not s4:
        add('| Bước | Trạng thái | Số liệu | Còn thiếu |')
        add('|---|---|---|---|')
        add('| Bước 4 OCR | **Chưa chạy** | — | ' + ('Cần PDF/ZIP trong `dau_vao/ho_so_quet`' if not (inp['pdf'] or inp['zip']) else f'Có {inp["pdf"]} PDF, {inp["zip"]} ZIP sẵn sàng') + ' |')
        add('| Bước 5 Báo cáo | **Chưa chạy** | — | Cần phiên Bước 4 đã rà soát |')
    else:
        add('| Phiên | Bước 4 OCR | Rà soát | Thiếu theo cột (dòng chưa loại bỏ) | Bước 5 Báo cáo |')
        add('|---|---|---|---|---|')
        rep = {r['batch_id']: r for r in s5}
        for b in s4:
            tk = b['tong_ket']
            if b['dang_chay']:
                ocr = 'đang chạy / dở dang (chưa có tong_ket.json)'
            else:
                ocr = (f'{tk.get("ho_so")} hồ sơ, {tk.get("trang_ok")} trang LLM'
                       + (f' (Tesseract {tk.get("trang_tesseract")})' if tk.get('trang_tesseract') else '')
                       + (f', **chưa OCR {tk.get("trang_chua_ocr")} trang**' if tk.get('trang_chua_ocr') else '')
                       + f', {tk.get("dong_sau_tach")} dòng, đủ C/D/I/J {tk.get("du_CDIJ")}'
                       + (f', bỏ qua {b.get("bo_qua")} file' if b.get('bo_qua') else '')
                       + (f', chấm theo bộ chuẩn: {b["danh_gia"]}' if b.get('danh_gia') else ''))
            if b.get('ra_soat'):
                ts = b['trang_thai']
                rs = f'`{b["ra_soat"].name}`: ' + ', '.join(f'{k} {v}' for k, v in ts.items())
                thieu = ', '.join(f'{k} {v}' for k, v in b['thieu'].items() if v) or 'không'
            else:
                rs, thieu = 'chưa có bảng', '—'
            r5 = rep.get(b['batch_id'])
            if r5:
                bc = f'`{r5["file"].name}` ({r5["luc"]}): ' + ('**ĐẠT**' if r5['dat'] else '**CHƯA ĐẠT** — ' + '; '.join(r5['loi'])[:120])
            else:
                bc = 'chưa xuất'
            add(f'| `{b["batch_id"]}` ({b["luc"]}) | {ocr} | {rs} | {thieu} | {bc} |')
    add('')
    add('**Bước tiếp theo (luồng hồ sơ quét):** ' + next_ocr(inp, s4, s5))
    add('')
    add('---')
    add('Chú thích: "Đủ C, D, I, J" = có đủ số phát hành, ngày cấp, CCCD, ngày sinh — chưa phải xác nhận đúng pháp lý. '
        'Mọi giá trị OCR phải được người kiểm đối chiếu ảnh trước khi xuất báo cáo chính thức.')
    return '\n'.join(L)


def next_excel(inp, s1, s2, s3):
    if not inp['excel']:
        return 'Đặt Excel của tổ vào `dau_vao/excel/` của địa bàn rồi `python -X utf8 scripts/0_kiem_tra.py --luong excel --moi ...` và Bước 1.'
    if not s1:
        return 'Chạy Bước 1: `python -X utf8 scripts/1_process_land_data.py --moi "<dau_vao/excel/TDP mới>.xlsx" [--cu ...] [--da-xu-ly ...] --dot <mã phiên>`.'
    run = s1[-1]['run_id']
    if not s2:
        return f'Chạy Bước 2: `python -X utf8 scripts/2_gcn_tracker.py --input "<dot/{run}/phan_loai/PHAN_LOAI_DAT.xlsx>"`.'
    if s2['du_dieu_kien'] == 0:
        chua = s2['xac_minh'].get('Chưa xác minh', 0) + s2['xac_minh'].get('trống', 0)
        return (f'Nhập sổ theo dõi `THEO_DOI_GCN.xlsx` (cột vàng): còn {chua} thửa chưa xác minh chủ; '
                f'thiếu Số CCCD {s2["thieu"]["Số CCCD"]}, Địa chỉ thường trú {s2["thieu"]["Địa chỉ thường trú"]}. '
                'Mỗi thửa cần: Xác minh chủ = Đã xác minh, Tình trạng cấp GCN = Chưa cấp, Đồng sử dụng = Không, đủ chủ/CCCD/địa chỉ → '
                f'rồi chạy Bước 3: `python -X utf8 scripts/3_generate_forms.py --dot {run}`.')
    if not s3:
        return f'{s2["du_dieu_kien"]} thửa đủ điều kiện — chạy Bước 3: `python -X utf8 scripts/3_generate_forms.py --dot {run}`.'
    return (f'Sổ có {s2["du_dieu_kien"]} thửa đủ điều kiện; đơn đã tạo: {sum(s3["don"].values())}. Nhập tiếp sổ theo dõi rồi chạy lại Bước 3 '
            f'(`--dot {run}`); đơn ký xong lưu vào `dau_vao/bieu_mau_da_ky/`.')


def next_ocr(inp, s4, s5):
    if not (inp['pdf'] or inp['zip']):
        return 'Đặt PDF/ZIP (tên `<Số GCN>-GCN.pdf`, `<Số GCN>-GT.pdf`) vào `dau_vao/ho_so_quet/<bộ>/` của địa bàn.'
    if not s4:
        return ('Kiểm rồi chạy Bước 4: `python -X utf8 scripts/0_kiem_tra.py --luong ocr --incoming "<dau_vao/ho_so_quet/bộ>" --dot <mã phiên>` → '
                '`python -X utf8 scripts/4_ocr_processor.py --source "<dau_vao/ho_so_quet/bộ>" --dot <mã phiên> --engine llm --workers 4` '
                '(cần NINE_ROUTER_API_KEY trong cửa sổ chạy).')
    rep = {r['batch_id']: r for r in s5}
    todo = []
    for b in s4:
        if b['dang_chay']:
            todo.append(f'`{b["batch_id"]}`: Bước 4 chưa xong (chờ chạy xong hoặc chạy lại với mã phiên mới).')
            continue
        chua = b.get('trang_thai', {}).get('Chưa kiểm', 0)
        r5 = rep.get(b['batch_id'])
        if chua:
            thieu = ', '.join(f'{k} {v}' for k, v in b['thieu'].items() if v and k in ('C', 'D', 'I', 'J')) or 'không'
            todo.append(f'`{b["batch_id"]}`: rà soát {chua} dòng "Chưa kiểm" trong `{b["ra_soat"].name}` (thiếu C/D/I/J: {thieu}), '
                        f'rồi `python -X utf8 scripts/5_export_ocr_report.py --dot {b["batch_id"]}'
                        + (f' --ra-soat "{b["ra_soat"]}"' if b['ra_soat'].name != 'ra_soat.xlsx' else '') + '`.')
        elif not r5:
            todo.append(f'`{b["batch_id"]}`: đã rà soát xong — chạy Bước 5: `python -X utf8 scripts/5_export_ocr_report.py --dot {b["batch_id"]}`.')
        elif not r5['dat']:
            todo.append(f'`{b["batch_id"]}`: báo cáo CHƯA ĐẠT ({"; ".join(r5["loi"])[:100]}) — sửa rồi chạy lại Bước 5.')
        else:
            todo.append(f'`{b["batch_id"]}`: báo cáo đạt — bàn giao `{r5["file"].name}`, cập nhật sổ theo dõi.')
    return ' '.join(todo)


def main():
    parser = argparse.ArgumentParser(description='Tổng hợp tình trạng toàn trình')
    parser.add_argument('--khong-ghi', action='store_true', help='Chỉ in, không ghi file')
    parser.add_argument('--root', default=None, help='Thư mục dự án khác (mặc định thư mục chứa scripts/)')
    config.them_tham_so_dia_ban(parser)
    args = parser.parse_args()
    root = Path(args.root).resolve() if args.root else config.PROJECT_ROOT
    text = build(root, args.dia_ban)
    print(text)
    if not args.khong_ghi:
        out = config.duong_dan(root)['HE_THONG_TINH_TRANG'] / f'TINH_TRANG_{datetime.now().strftime("%Y-%m-%d_%H%M")}.md'
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding='utf-8')
        print(f'\n📄 Đã ghi: {out}')


if __name__ == '__main__':
    main()
