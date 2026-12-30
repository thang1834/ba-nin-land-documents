"""Whole-pipeline status summary: which stages have run, the headline numbers, what is still missing per field, and what
the next stage needs.

Reads only the results already under data/<locality>/dot/<run id>/ and counts the input files; no OCR, no external
service, nothing modified. Prints the report and writes data/_he_thong/tinh_trang/TINH_TRANG_<date_time>.md for the team.

Identifiers, comments and docstrings in this module are English (#1045, seventh batch). The printed report, the CLI flag
names and help text, the JSON keys read from stage logs, sheet names and column headers, and every name imported from
`config` are user-facing or on-disk contracts, so they stay byte-for-byte identical to the Vietnamese original.

    python -X utf8 scripts/tinh_trang.py            # everything
    python -X utf8 scripts/tinh_trang.py --khong-ghi  # print only, write no file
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

TRACKER_REQUIRED = ['Chủ sử dụng xác minh']   # needed on top of the status columns (forms leave the person fields blank since 06/11/2026)
REPORT_KEYS = [('C', 'Số phát hành'), ('D', 'Ngày cấp'), ('E', 'Số vào sổ'), ('H', 'Họ tên'), ('I', 'CCCD'), ('J', 'Ngày sinh'),
               ('T', 'Tờ'), ('U', 'Thửa'), ('Z', 'Loại đất'), ('AA', 'Diện tích')]


def _modified_label(path):
    return datetime.fromtimestamp(Path(path).stat().st_mtime).strftime('%d/%m/%Y %H:%M')


def _load_json(path):
    try:
        with open(path, encoding='utf-8') as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def _rows_to_dicts(rows):
    """Value rows (first row is the header) -> (headers, list of dicts by header), blank rows dropped. Headers and string
    cells are normalized to NFC."""
    if not rows:
        return [], []
    headers = [config.nfc(header) for header in rows[0]]
    return headers, [dict(zip(headers, (config.nfc_cell(value) for value in row)))
                     for row in rows[1:] if any(value not in (None, '') for value in row)]


def _sheet_rows(path, sheet, header_row=1):
    """Read one sheet as a list of dicts by header (values only), blank rows dropped. sheet None: the first sheet."""
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = sheet or workbook.sheetnames[0]
        if sheet not in workbook.sheetnames:
            return [], []
        return _rows_to_dicts(list(workbook[sheet].iter_rows(min_row=header_row, values_only=True)))
    finally:
        workbook.close()                            # read_only keeps the file open until close: must not block os.replace by stage 2 / the review page (11/11/2026)


def _blank(value):
    return value is None or str(value).strip() == ''


# ----------------------------------------------------------------------------
# Read source: the data/ tree on this machine — the stages below only call through here. Paths are always Path objects
# inside data/ (config.paths / batch_folder).
# ----------------------------------------------------------------------------
class LocalSource:

    def exists(self, path):
        return Path(path).exists()

    def subdirectories(self, path):
        return sorted((entry.name for entry in Path(path).iterdir() if entry.is_dir()),
                      key=str.casefold) if path and Path(path).exists() else []

    def files(self, path, pattern, files_only=False):
        """Files in path matching a glob pattern (non-recursive)."""
        return [entry for entry in Path(path).glob(pattern) if entry.is_file()] if Path(path).exists() else []

    def count_suffix(self, path, suffix):
        return len(list(Path(path).rglob('*' + suffix))) if Path(path).exists() else 0

    def load_json(self, path):
        return _load_json(path)

    def read_text(self, path):
        return Path(path).read_text(encoding='utf-8') if Path(path).is_file() else None

    def modified_at(self, path):
        return datetime.fromtimestamp(Path(path).stat().st_mtime)

    def modified_label(self, path):
        return _modified_label(path)

    def sheet_rows(self, path, sheet):
        return _sheet_rows(path, sheet)

    def command_path(self, path):
        """How a file is written in a suggested command (--ra-soat ...)."""
        return str(path)

    def describe_root(self, root):
        return f'Thư mục dự án: `{root}`'

    def localities(self, root):
        return config.list_localities(root)


LOCAL = LocalSource()


# ----------------------------------------------------------------------------
# Stages
# ----------------------------------------------------------------------------
def inputs(paths, source=LOCAL):
    excel_names = sorted(path.name for path in source.files(paths['INPUT_EXCEL'], '*.xls*'))
    scanned = paths['INPUT_DOSSIER']
    return {'excel': excel_names, 'pdf': source.count_suffix(scanned, '.pdf'), 'zip': source.count_suffix(scanned, '.zip')}


def _runs(paths, source=LOCAL):
    """[(run id, run paths)] under the locality's dot/, by name."""
    runs_dir = paths['BATCH_DIR']
    return [(name, config.batch_folder(name, runs_dir)) for name in source.subdirectories(runs_dir)] if runs_dir else []


def stage1(paths, source=LOCAL):
    result = []
    for run_id, run_paths in _runs(paths, source):
        stage_dir = run_paths['CLASSIFICATION']
        classification_file = stage_dir / config.CLASSIFICATION_FILE
        if not source.exists(classification_file):
            continue
        log = source.load_json(stage_dir / 'phan_loai.json') or {}
        stages = log.get('buoc', {})
        result.append({'run_id': run_id, 'modified_label': source.modified_label(classification_file),
                       'file': classification_file,
                       'after_merge': stages.get('gop', {}).get('sau_gop'),
                       'withdrawn': stages.get('thu_hoi', {}).get('loai'),
                       'ubnd_removed': stages.get('ubnd', {}).get('tach'),
                       'processed_removed': stages.get('da_xu_ly', {}).get('loai'),
                       'classification': stages.get('phan_loai', {}),
                       'total': log.get('ket_qua', {}).get('tong_hop'),
                       'needs_review': log.get('ket_qua', {}).get('can_ra_soat'),
                       'missing_log': not log})
    return result


def stage2(paths, source=LOCAL):
    tracker_file = paths['TRACKING_PATH']
    if not source.exists(tracker_file):
        return None
    _headers, rows = source.sheet_rows(tracker_file, 'THEO DÕI')
    verification = collections.Counter(str(row.get('Xác minh chủ') or 'trống') for row in rows)
    certificate = collections.Counter(str(row.get('Tình trạng cấp GCN') or 'trống') for row in rows)
    missing = {column: sum(1 for row in rows if _blank(row.get(column))) for column in TRACKER_REQUIRED}
    eligible = sum(1 for row in rows if row.get('Xác minh chủ') == 'Đã xác minh'
                   and row.get('Tình trạng cấp GCN') == 'Chưa cấp'
                   and all(not _blank(row.get(column)) for column in TRACKER_REQUIRED))
    _conflict_headers, conflicts = source.sheet_rows(tracker_file, 'Xung đột nguồn')
    return {'file': tracker_file, 'modified_label': source.modified_label(tracker_file), 'parcels': len(rows),
            'owner_verification': dict(verification), 'certificate_status': dict(certificate), 'missing': missing,
            'eligible': eligible, 'source_conflicts': len(conflicts)}


def stage4(paths, source=LOCAL):
    result = []
    for _run_id, run_paths in _runs(paths, source):
        run_dir = run_paths['BATCH']
        if not (source.exists(run_paths['MANIFEST']) or source.exists(run_paths['SUMMARY'])
                or source.exists(run_paths['DOSSIER'])):
            continue                      # this run has not reached stage 4 yet
        summary = source.load_json(run_dir / 'tong_ket.json')
        sheets = sorted((path for path in source.files(run_dir, '*.xlsx') if config.is_review_table(path.name)),
                        key=source.modified_at)
        item = {'batch_id': run_dir.name, 'running': summary is None, 'summary': summary or {},
                'review_sheet': sheets[-1] if sheets else None,
                'modified_label': source.modified_label(run_dir / 'tong_ket.json' if summary else run_dir)}
        if sheets:
            headers, rows = source.sheet_rows(sheets[-1], 'Rà soát')
            item['rows'] = len(rows)
            item['statuses'] = dict(collections.Counter(str(row.get('Trạng thái rà soát') or 'Chưa kiểm') for row in rows))
            columns = {key: next((header for header in headers if header.startswith(key + ' ·')), None)
                       for key, _label in REPORT_KEYS}
            item['missing'] = {key: sum(1 for row in rows if row.get('Trạng thái rà soát') != 'Loại bỏ'
                                        and _blank(row.get(columns[key])))
                               for key, _label in REPORT_KEYS if columns[key]}
            item['complete_cdij'] = sum(1 for row in rows
                                        if str(row.get('Phân loại C,D,I,J (OCR)') or '').startswith('Đủ'))
            manifest = source.load_json(run_dir / 'manifest.json') or {}
            item['skipped'] = sum(1 for entry in manifest.get('files', []) if entry.get('trang_thai') != 'ok')
        benchmark_text = source.read_text(run_paths['EVALUATION'] / f'{run_dir.name}.md')
        if benchmark_text is not None:                   # score against the benchmark set (scripts/danh_gia_ocr.py)
            match = re.search(r'\*\*Đúng (\d+)/(\d+) ô = ([\d.,]+)%\*\*', benchmark_text)
            item['benchmark'] = f'{match.group(1)}/{match.group(2)} ô ({match.group(3)}%)' if match else 'có file'
        result.append(item)
    return result


def stage5(paths, source=LOCAL):
    result = []
    for run_id, run_paths in _runs(paths, source):
        report_dir = run_paths['REPORT']
        files = sorted(source.files(report_dir, '*.xlsx', files_only=True), key=source.modified_at)
        if not files:
            continue
        check = (source.load_json(run_paths['LOG'] / f'{files[-1].stem}_kiem.json')          # check file of the newest report itself
                 or source.load_json(run_paths['LOG'] / 'kiem_bao_cao.json') or {})            # reports exported before 24/10/2026: one shared check file
        formula_check = check.get('kiem_cong_thuc', {})
        result.append({'batch_id': run_id, 'file': files[-1], 'modified_label': source.modified_label(files[-1]),
                       'passed': formula_check.get('dat'), 'errors': formula_check.get('loi', []),
                       'rows': check.get('dong'), 'complete_cdij': check.get('du_CDIJ'),
                       'unchecked': check.get('chua_kiem')})
    return result


# ----------------------------------------------------------------------------
# Report assembly
# ----------------------------------------------------------------------------
def build(root, locality=None, source=LOCAL):
    """Markdown report for one locality (default: the locality in root's data/cau_hinh.json). source: LocalSource
    (data/ under root)."""
    root = Path(root)
    locality = locality or config.choose_locality(root)
    lines = []
    add = lines.append
    add(f'# Tình trạng xử lý — {datetime.now().strftime("%d/%m/%Y %H:%M")}')
    if not locality:
        available = source.localities(root)
        add(f'{source.describe_root(root)} — **chưa chọn địa bàn**. ' + (f'Địa bàn đã có: {", ".join(available)} — chọn ở ô Địa bàn làm việc đầu trang của giao diện hoặc --dia-ban.' if available
            else 'Chưa có địa bàn nào: tạo ở trang Quản trị của giao diện — nút "Thêm xã / phường" ở mục Xã / phường '
                 '(data/<tinh>/<phuong>/dau_vao/).'))
        return '\n'.join(lines)
    paths = config.paths(root, locality)
    input_counts = inputs(paths, source)
    stage1_result = stage1(paths, source)
    stage2_result = stage2(paths, source)
    stage4_result = stage4(paths, source)
    stage5_result = stage5(paths, source)
    add(f'{source.describe_root(root)} — địa bàn `{locality}` (`{paths["LOCALITY_DIR"].relative_to(root)}`)')
    add('')
    add('## Đầu vào')
    add(f'- Excel trong `dau_vao/excel`: {len(input_counts["excel"])} file' + (' — ' + ', '.join(input_counts['excel']) if input_counts['excel'] else ' — **chưa có**'))
    add(f'- Hồ sơ quét trong `dau_vao/ho_so_quet`: {input_counts["pdf"]} PDF, {input_counts["zip"]} ZIP' + ('' if input_counts['pdf'] or input_counts['zip'] else ' — **chưa có**'))
    add('')

    # ---- Excel flow
    add('## Luồng Excel đất đai')
    add('')
    add('| Bước | Trạng thái | Số liệu | Còn thiếu |')
    add('|---|---|---|---|')
    if stage1_result:
        latest = stage1_result[-1]
        classification = ', '.join(f'{name} {values.get("tong")} (có chủ {values.get("co_chu")}, chưa {values.get("chua_co_chu")})'
                                   for name, values in latest['classification'].items())
        add(f'| Bước 1 Phân loại | Đã chạy — phiên `{latest["run_id"]}` ({latest["modified_label"]}){", phiên khác: " + ", ".join(item["run_id"] for item in stage1_result[:-1]) if len(stage1_result) > 1 else ""} '
            f'| Sau gộp {latest["after_merge"]} → thu hồi −{latest["withdrawn"]}, UBND −{latest["ubnd_removed"]}, đã xử lý −{latest["processed_removed"]} → TỔNG HỢP **{latest["total"]}**; {classification} '
            f'| Cần rà soát: **{latest["needs_review"]}** thửa (sheet `Cần rà soát`: mã đất ghép / thiếu khóa) |')
    else:
        add('| Bước 1 Phân loại | **Chưa chạy** | — | Cần Excel trong `dau_vao/excel` |')
    if stage2_result:
        verification = stage2_result['owner_verification']
        certificate = stage2_result['certificate_status']
        missing = ', '.join(f'{column}: {count}' for column, count in stage2_result['missing'].items())
        add(f'| Bước 2 Sổ theo dõi | Đã tạo ({stage2_result["modified_label"]}), {stage2_result["parcels"]} thửa; xung đột nguồn {stage2_result["source_conflicts"]} '
            f'| Xác minh chủ: {", ".join(f"{name} {count}" for name, count in verification.items())}; Cấp GCN: {", ".join(f"{name} {count}" for name, count in certificate.items())}; đủ điều kiện làm đơn **{stage2_result["eligible"]}** '
            f'| Trống — {missing} |')
    else:
        add('| Bước 2 Sổ theo dõi | **Chưa tạo** | — | Cần kết quả Bước 1 |')
    add('')
    add('**Bước tiếp theo (luồng Excel):** ' + next_excel(input_counts, stage1_result, stage2_result))
    add('')

    # ---- OCR flow
    add('## Luồng hồ sơ quét')
    add('')
    if not stage4_result:
        add('| Bước | Trạng thái | Số liệu | Còn thiếu |')
        add('|---|---|---|---|')
        add('| Bước 4 OCR | **Chưa chạy** | — | ' + ('Cần PDF/ZIP trong `dau_vao/ho_so_quet`' if not (input_counts['pdf'] or input_counts['zip']) else f'Có {input_counts["pdf"]} PDF, {input_counts["zip"]} ZIP sẵn sàng') + ' |')
        add('| Bước 5 Báo cáo | **Chưa chạy** | — | Cần phiên Bước 4 đã rà soát |')
    else:
        add('| Phiên | Bước 4 OCR | Rà soát | Thiếu theo cột (dòng chưa loại bỏ) | Bước 5 Báo cáo |')
        add('|---|---|---|---|---|')
        reports = {item['batch_id']: item for item in stage5_result}
        for batch in stage4_result:
            summary = batch['summary']
            if batch['running']:
                ocr = 'đang chạy / dở dang (chưa có tong_ket.json)'
            else:
                ocr = (f'{summary.get("ho_so")} hồ sơ, {summary.get("trang_ok")} trang LLM'
                       + (f' (Tesseract {summary.get("trang_tesseract")})' if summary.get('trang_tesseract') else '')
                       + (f', **chưa OCR {summary.get("trang_chua_ocr")} trang**' if summary.get('trang_chua_ocr') else '')
                       + f', {summary.get("dong_sau_tach")} dòng, đủ C/D/I/J {summary.get("du_CDIJ")}'
                       + (f', bỏ qua {batch.get("skipped")} file' if batch.get('skipped') else '')
                       + (f', chấm theo bộ chuẩn: {batch["benchmark"]}' if batch.get('benchmark') else ''))
            if batch.get('review_sheet'):
                statuses = batch['statuses']
                review = f'`{batch["review_sheet"].name}`: ' + ', '.join(f'{name} {count}' for name, count in statuses.items())
                missing = ', '.join(f'{key} {count}' for key, count in batch['missing'].items() if count) or 'không'
            else:
                review, missing = 'chưa có bảng', '—'
            report = reports.get(batch['batch_id'])
            if report:
                report_text = f'`{report["file"].name}` ({report["modified_label"]}): ' + ('**ĐẠT**' if report['passed'] else '**CHƯA ĐẠT** — ' + '; '.join(report['errors'])[:120])
            else:
                report_text = 'chưa xuất'
            add(f'| `{batch["batch_id"]}` ({batch["modified_label"]}) | {ocr} | {review} | {missing} | {report_text} |')
    add('')
    add('**Bước tiếp theo (luồng hồ sơ quét):** ' + next_ocr(input_counts, stage4_result, stage5_result, source))
    add('')
    add('---')
    add('Chú thích: "Đủ C, D, I, J" = có đủ số phát hành, ngày cấp, CCCD, ngày sinh — chưa phải xác nhận đúng pháp lý. '
        'Mọi giá trị OCR phải được người kiểm đối chiếu ảnh trước khi xuất báo cáo chính thức.')
    return '\n'.join(lines)


def next_excel(input_counts, stage1_result, stage2_result):
    """Stage 3 (bulk Word forms) was removed on 16/11/2026: registration forms are made per person on the form-entry page."""
    if not input_counts['excel']:
        return 'Đặt Excel của tổ vào `dau_vao/excel/` của địa bàn rồi `python -X utf8 scripts/0_kiem_tra.py --luong excel --moi ...` và Bước 1.'
    if not stage1_result:
        return ('Chạy Bước 1: `python -X utf8 scripts/1_process_land_data.py --moi "<dau_vao/excel/TDP mới>.xlsx" [--cu ...] [--da-xu-ly ...] '
                '--dot <mã phiên> --roi-buoc-2` (kèm Bước 2 — sổ theo dõi).')
    run_id = stage1_result[-1]['run_id']
    if not stage2_result:
        return f'Chạy Bước 2: `python -X utf8 scripts/2_gcn_tracker.py --input "<dot/{run_id}/phan_loai/PHAN_LOAI_DAT.xlsx>"`.'
    unverified = stage2_result['owner_verification'].get('Chưa xác minh', 0) + stage2_result['owner_verification'].get('trống', 0)
    return (f'Nhập sổ theo dõi (trang Sổ theo dõi): còn {unverified} thửa chưa xác minh chủ. Đơn đăng ký làm từng người ở trang Nhập đơn đăng '
            'ký; đơn ký xong lưu vào `dau_vao/bieu_mau_da_ky/`.')


def next_ocr(input_counts, stage4_result, stage5_result, source=LOCAL):
    if not (input_counts['pdf'] or input_counts['zip']):
        return 'Đặt PDF/ZIP (tên `<Số GCN>-GCN.pdf`, `<Số GCN>-GT.pdf`) vào `dau_vao/ho_so_quet/<bộ>/` của địa bàn.'
    if not stage4_result:
        return ('Kiểm rồi chạy Bước 4: `python -X utf8 scripts/0_kiem_tra.py --luong ocr --incoming "<dau_vao/ho_so_quet/bộ>" --dot <mã phiên>` → '
                '`python -X utf8 scripts/4_ocr_processor.py --source "<dau_vao/ho_so_quet/bộ>" --dot <mã phiên> --engine llm --workers 4` '
                '(cần NINE_ROUTER_API_KEY trong cửa sổ chạy).')
    reports = {item['batch_id']: item for item in stage5_result}
    todo = []
    for batch in stage4_result:
        if batch['running']:
            todo.append(f'`{batch["batch_id"]}`: Bước 4 chưa xong (chờ chạy xong hoặc chạy lại với mã phiên mới).')
            continue
        unchecked = batch.get('statuses', {}).get('Chưa kiểm', 0)
        report = reports.get(batch['batch_id'])
        if unchecked:
            missing = ', '.join(f'{key} {count}' for key, count in batch['missing'].items() if count and key in ('C', 'D', 'I', 'J')) or 'không'
            todo.append(f'`{batch["batch_id"]}`: rà soát {unchecked} dòng "Chưa kiểm" trong `{batch["review_sheet"].name}` (thiếu C/D/I/J: {missing}), '
                        f'rồi `python -X utf8 scripts/5_export_ocr_report.py --dot {batch["batch_id"]}'
                        + (f' --ra-soat "{source.command_path(batch["review_sheet"])}"' if not config.is_main_table(batch['review_sheet'].name) else '') + '`.')
        elif not report:
            todo.append(f'`{batch["batch_id"]}`: đã rà soát xong — chạy Bước 5: `python -X utf8 scripts/5_export_ocr_report.py --dot {batch["batch_id"]}`.')
        elif not report['passed']:
            todo.append(f'`{batch["batch_id"]}`: báo cáo CHƯA ĐẠT ({"; ".join(report["errors"])[:100]}) — sửa rồi chạy lại Bước 5.')
        else:
            todo.append(f'`{batch["batch_id"]}`: báo cáo đạt — bàn giao `{report["file"].name}`, cập nhật sổ theo dõi.')
    return ' '.join(todo)


def main():
    parser = argparse.ArgumentParser(description='Tổng hợp tình trạng toàn trình')
    parser.add_argument('--khong-ghi', dest='no_write', action='store_true', help='Chỉ in, không ghi file')
    parser.add_argument('--root', default=None, help='Thư mục dự án khác (mặc định thư mục chứa scripts/)')
    config.add_locality_argument(parser)
    args = parser.parse_args()
    root = Path(args.root).resolve() if args.root else config.PROJECT_ROOT
    config.block_removed_drive_store()
    text = build(root, args.dia_ban)
    print(text)
    if not args.no_write:
        output = config.paths(root)['SYSTEM_STATUS'] / f'TINH_TRANG_{datetime.now().strftime("%Y-%m-%d_%H%M")}.md'
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding='utf-8')
        print(f'\n📄 Đã ghi: {output}')


if __name__ == '__main__':
    main()
