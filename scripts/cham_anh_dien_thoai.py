"""Phone-photo benchmark and per-field RapidOCR scoring, with and without preprocessing (CN-10).

Identifiers, comments and docstrings in this module are English (#1045, second batch). The CLI help text in
``HELP_TEXT`` below, every printed string, the benchmark/result JSON keys and the preprocessing method names
(``goc``, ``tu_dong``, ...) are user-facing or on-disk contracts shared with other modules, so they stay
byte-for-byte identical to the Vietnamese original.
"""
import argparse
import json
import random
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# User-facing CLI help (argparse epilog): Vietnamese on purpose, do not translate or rewrap.
HELP_TEXT = """
Bộ chuẩn ảnh điện thoại + chấm RapidOCR theo trường, có / không tiền xử lý (CN-10 kế hoạch cải thiện, 28/11/2026).

Ba lệnh, chạy lần lượt:
  --dung <thư mục địa bàn>   đọc (chỉ đọc) bảng rà soát các phiên OCR của địa bàn (dot/*/Rà soát*.xlsx), lấy dòng "Đã kiểm" + JSON hồ sơ để
                             biết ô nằm ở trang nào của PDF nào; ghi bộ chuẩn (đường dẫn PDF, trang, góc xoay, giá trị người đã kiểm theo
                             trường, chỉ số ảnh rẻ của ocr/tien_xu_ly) ra --ra. Chỉ lấy PDF chụp bằng điện thoại (Producer iOS / CamScanner /
                             Android ML Kit / Haru…; máy quét bỏ qua).
  --cham <bộ chuẩn>          mỗi trang: RapidOCR (ocr/toa_do.row_frames) với từng phép trong --phep, khớp giá trị chuẩn bằng toa_do.find_frame
                             (trường C, T, U, AA, H trang GCN; I, J, H trang thẻ); trang bìa (có số phát hành) thêm goi_y_ma.doc_ma. Ghi
                             kết quả từng trang ra --ket-qua.
  --tong-hop <kết quả>       in bảng tổng hợp: phép × nhóm ảnh (tốt / xấu theo chỉ số) × tỉ lệ đúng theo trường × giây/trang; mã bìa: đúng,
                             tự đặt đúng, tự đặt SAI; mô phỏng "chỉ áp khi lượt thường chưa chắc".

Bộ chuẩn và kết quả chứa dữ liệu thật (đường dẫn, mã GCN, số CCCD): --ra / --ket-qua phải nằm NGOÀI thư mục dự án (script từ chối ghi
trong đó). Bảng tổng hợp chỉ có số đếm.

Ví dụ:
  python -X utf8 scripts/cham_anh_dien_thoai.py --dung "data/bac_ninh/cam_ly" --ra "%TEMP%/ocr-chuan/bo_chuan.json" --toi-da 60
  python -X utf8 scripts/cham_anh_dien_thoai.py --cham "%TEMP%/ocr-chuan/bo_chuan.json" --tien-trinh 2 --toi-da-trang 200
  python -X utf8 scripts/cham_anh_dien_thoai.py --tong-hop "%TEMP%/ocr-chuan/ket_qua.json"
"""

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CERTIFICATE_FIELDS = ('C', 'T', 'U', 'AA', 'H')
ID_CARD_FIELDS = ('I', 'J', 'H')
DEFAULT_METHODS = 'goc,tu_dong,sang,keo_gian,clahe,khu_nhieu,lam_net,xoay_thang,phong_to'
RENDER_LONG_EDGE = 2000                  # long edge of the page image rendered from the PDF (near intake size); khung_dong shrinks it to toa_do.IMAGE_SIDE


def _source_group(producer, creator):
    """PDF Producer / Creator -> image source group; '' = not a phone photo (scanner, PDF printer)."""
    text = f'{producer} {creator}'.lower()
    if 'intsig' in text or 'camscanner' in text:
        return 'camscanner'
    if text.startswith('ios') or 'clearscanner' in text or 'adobe scan' in text:
        return 'iphone'
    if 'mlkit' in text or 'haru' in text:
        return 'android'
    if text.startswith('macos'):
        return 'mac'
    return ''


def _embedded_image_long_edge(pdf, page_number):
    """Long edge (px) of the largest image embedded in the PDF page — the photo's real resolution; no image -> None."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as pdfium_c
    import config
    with config.PDFIUM_LOCK:
        read = pdfium.PdfDocument(str(pdf))
        try:
            largest = max((max(obj.get_px_size()) for obj in read[page_number - 1].get_objects(filter=(pdfium_c.FPDF_PAGEOBJ_IMAGE,))), default=0)
        finally:
            read.close()
    return largest or None


def _outside_project(path):
    resolved = Path(path).resolve()
    if resolved == PROJECT_ROOT or PROJECT_ROOT in resolved.parents:
        raise SystemExit(f'✗ {resolved} nằm trong thư mục dự án — bộ chuẩn / kết quả chứa dữ liệu thật, ghi ra ngoài kho (ví dụ thư mục tạm)')
    return resolved


def _normalize_certificate_number(value):
    """Issued certificate number -> 'AA 01234567' form for comparison; not that shape -> ''."""
    from may_chu import goi_y_ma
    normalized = ' '.join(str(value or '').upper().split())
    match = goi_y_ma.CODE_GCN_CHEAP.fullmatch(normalized) or goi_y_ma.CODE_GCN_CHEAP.fullmatch(normalized.replace(' ', ''))
    return f'{match[1]} {match[2]}' if match else ''


# ---------------------------------------------------------------- build the benchmark
def build_benchmark(area_dir, output_path, max_records, seed):
    from pypdf import PdfReader
    from ocr import review, tien_xu_ly, toa_do
    rng = random.Random(seed)
    pages, source_by_pdf = {}, {}
    for xlsx in sorted(Path(area_dir).glob('dot/*/Rà soát*.xlsx')):
        session_dir = xlsx.parent
        rows = [row for row in review.read_review(str(xlsx)) if row['_trang_thai'] == review.STATUS_DONE]
        rows_by_record = defaultdict(list)
        for row in rows:
            rows_by_record[row['_ma_ho_so']].append(row)
        record_codes = sorted(rows_by_record)
        rng.shuffle(record_codes)
        taken = 0
        for record_code in record_codes:
            if taken >= max_records:
                break
            record_json = next((session_dir / 'ho_so' / record_code).glob('*.json'), None) if (session_dir / 'ho_so' / record_code).is_dir() else None
            if record_json is None:
                continue
            record = json.loads(record_json.read_text(encoding='utf-8'))
            source_by_row_id = {row.get('_id'): row.get('_fields_src') or {} for row in record.get('rows', [])}
            page_info_by_key = {(document['file'], page['page']): (document.get('loai'), int(page.get('rotation') or 0))
                                for document in record.get('documents', []) for page in document.get('pages', [])}
            added = False
            for row in rows_by_record[record_code]:
                source = source_by_row_id.get(row['_id']) or {}
                for field in set(CERTIFICATE_FIELDS) | set(ID_CARD_FIELDS):
                    field_source, value = source.get(field), row.get(field)
                    if not isinstance(field_source, dict) or not field_source.get('file') or not field_source.get('page') or value in ('', None):
                        continue
                    page_key = (field_source['file'], field_source['page'])
                    if page_key not in page_info_by_key:
                        continue
                    document_type, rotation = page_info_by_key[page_key]
                    if field not in (ID_CARD_FIELDS if document_type == 'GT' else CERTIFICATE_FIELDS):
                        continue
                    pdf = record_json.parent / field_source['file']
                    if not pdf.exists():
                        continue
                    if pdf not in source_by_pdf:
                        try:
                            metadata = PdfReader(str(pdf)).metadata or {}
                            source_by_pdf[pdf] = _source_group(str(metadata.get('/Producer', '')), str(metadata.get('/Creator', '')))
                        except Exception:  # noqa: BLE001 — corrupt PDF: skip it
                            source_by_pdf[pdf] = ''
                    if not source_by_pdf[pdf]:
                        continue
                    key = f'{pdf}|{field_source["page"]}'
                    entry = pages.setdefault(key, {'pdf': str(pdf), 'trang': field_source['page'], 'goc': rotation, 'loai': document_type or 'GCN',
                                                   'nguon': source_by_pdf[pdf], 'truong': {}})
                    ground_truth = _normalize_certificate_number(value) if field == 'C' else str(value)
                    if ground_truth:
                        entry['truong'].setdefault(field, ground_truth)
                        added = True
            taken += added
        print(f'· {session_dir.name}: {taken} hồ sơ', flush=True)
    started_at = time.time()
    for entry in pages.values():                 # cheap metrics on the image rotated as displayed
        image = toa_do.pdf_page_image(entry['pdf'], entry['trang'], entry['goc'], side=RENDER_LONG_EDGE)
        entry['chi_so'] = tien_xu_ly.image_metrics(image, _embedded_image_long_edge(entry['pdf'], entry['trang']))
        entry['ly_do'] = tien_xu_ly.quality_reasons(entry['chi_so'])
    output_path = _outside_project(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    benchmark = [dict(entry, id=index) for index, entry in enumerate(pages.values())]
    output_path.write_text(json.dumps(benchmark, ensure_ascii=False), encoding='utf-8')
    bad_pages = sum(1 for entry in benchmark if entry['ly_do'])
    print(f'✅ Bộ chuẩn {len(benchmark)} trang ({sum(1 for entry in benchmark if "C" in entry["truong"])} trang bìa có số phát hành), {bad_pages} trang xấu theo '
          f'chỉ số; đo chỉ số {(time.time() - started_at) / max(len(benchmark), 1):.2f} s/trang → {output_path}')


# ---------------------------------------------------------------- score
def _method_image(image, method, page):
    from ocr import tien_xu_ly
    if method == 'goc':
        return image
    if method == 'tu_dong':
        return tien_xu_ly.preprocess_image(image, page['ly_do'], page['chi_so'])
    return tien_xu_ly.apply_operation(image, method, angle=page['chi_so']['nghieng'] if method == 'xoay_thang' else None)


def _score_page(page, methods, previous, include_good_pages):
    """One page: 'goc' always runs; other methods read fields only on metric-bad pages (include_good_pages: every page) and read the
    cover code only while the 'goc' pass is unsure — exactly where the real RapidOCR path applies preprocessing. previous: this page's
    earlier result (resume: only the missing methods run)."""
    from may_chu import goi_y_ma
    from ocr import tien_xu_ly, toa_do
    image = toa_do.pdf_page_image(page['pdf'], page['trang'], page['goc'], side=RENDER_LONG_EDGE)
    started_at = time.time()
    page = dict(page, chi_so=tien_xu_ly.image_metrics(image, _embedded_image_long_edge(page['pdf'], page['trang'])))   # re-measure with current code (benchmark built with old thresholds)
    page['ly_do'] = tien_xu_ly.quality_reasons(page['chi_so'])
    metric_seconds = round(time.time() - started_at, 3)
    unrotated = toa_do.pdf_page_image(page['pdf'], page['trang'], 0, side=RENDER_LONG_EDGE) if page['goc'] and 'C' in page['truong'] else image
    results = dict((previous or {}).get('kq') or {})
    for method in methods:
        if method in results:
            continue
        if method == 'tu_dong' and not page['ly_do']:
            results[method] = {'bo_qua': True}   # good image: the real path does not preprocess — the summary reuses the 'goc' result
            continue
        result = {}
        if method == 'goc' or page['ly_do'] or include_good_pages:
            method_started_at = time.time()
            lines = toa_do.row_frames(_method_image(image, method, page), 2)
            result['truong'] = {field: toa_do.find_frame(field, expected, lines) is not None for field, expected in page['truong'].items()}
            result['giay'] = round(time.time() - method_started_at, 3)
        if 'C' in page['truong'] and (method == 'goc' or not results['goc']['ma']['chac']):   # cover: read the code as intake / rename does (image not LLM-rotated)
            method_started_at = time.time()
            code_result = goi_y_ma.read_code(_method_image(unrotated, method, page), 2)
            result['ma'] = {'dung': code_result['ma'] == page['truong']['C'], 'chac': not code_result['can_kiem'],
                            'co': bool(code_result['ma']), 'ly_do': code_result['ly_do']}
            result['giay_ma'] = round(time.time() - method_started_at, 3)
        results[method] = result
    return {'id': page['id'], 'nguon': page['nguon'], 'loai': page['loai'], 'ly_do': page['ly_do'], 'chi_so': page['chi_so'],
            'giay_chi_so': metric_seconds, 'cot': sorted(page['truong']), 'kq': results}


def score_benchmark(benchmark_path, results_path, methods, workers, max_other_pages, include_good_pages, seed):
    pages = json.loads(Path(benchmark_path).read_text(encoding='utf-8'))
    cover_pages = [page for page in pages if 'C' in page['truong']]
    other_pages = [page for page in pages if 'C' not in page['truong']]
    random.Random(seed).shuffle(other_pages)
    selected = cover_pages + (other_pages[:max_other_pages] if max_other_pages is not None else other_pages)
    results_path = _outside_project(results_path or Path(benchmark_path).with_name('ket_qua.json'))
    previous_by_id = {}
    if results_path.exists():                    # resume / add methods: pages already holding every method are skipped
        previous_by_id = {result['id']: result for result in json.loads(results_path.read_text(encoding='utf-8'))}
    pending = [page for page in selected if not all(method in (previous_by_id.get(page['id']) or {}).get('kq', {}) for method in methods)]
    print(f'· {len(selected)} trang ({len(cover_pages)} bìa), còn {len(pending)}; phép: {", ".join(methods)}', flush=True)
    started_at = time.time()

    def write_results():
        results_path.write_text(json.dumps(list(previous_by_id.values()), ensure_ascii=False), encoding='utf-8')
    with ProcessPoolExecutor(max(1, min(2, workers))) as executor:
        scored_pages = executor.map(_score_page, pending, [methods] * len(pending),
                                    [previous_by_id.get(page['id']) for page in pending], [include_good_pages] * len(pending))
        for index, result in enumerate(scored_pages, 1):
            previous_by_id[result['id']] = result
            if index % 10 == 0:
                write_results()
                print(f'· {index}/{len(pending)} trang, {(time.time() - started_at) / index:.1f} s/trang', flush=True)
    write_results()
    print(f'✅ Chấm xong {len(pending)} trang trong {time.time() - started_at:.0f} s → {results_path}')


# ---------------------------------------------------------------- summarize
def _ratio(found, total):
    return f'{found}/{total} ({100 * found / total:.0f} %)' if total else '—'


def _average_seconds(seconds):
    return f'{sum(seconds) / len(seconds):.2f}' if seconds else '—'


def _method_result(results, method):
    """One page's result for a method; a skipped tu_dong (good image) counts as the goc result."""
    result = results.get(method)
    return results.get('goc', {}) if result is not None and result.get('bo_qua') else result


def summarize(results_path):
    pages = json.loads(Path(results_path).read_text(encoding='utf-8'))
    results_by_id = {page['id']: page['kq'] for page in pages}
    methods = [method for method in DEFAULT_METHODS.split(',') if any(method in results_by_id[page['id']] for page in pages)]
    groups = {'mọi trang': pages, 'tốt': [page for page in pages if not page['ly_do']], 'xấu': [page for page in pages if page['ly_do']]}
    for reason in sorted({reason for page in pages for reason in page['ly_do']}):
        groups[f'xấu: {reason}'] = [page for page in pages if reason in page['ly_do']]
    fields = list(dict.fromkeys(field for field in CERTIFICATE_FIELDS + ID_CARD_FIELDS if any(field in page['cot'] for page in pages)))
    print(f'# Chấm RapidOCR theo trường — {len(pages)} trang ảnh điện thoại\n')
    print('Nguồn: ' + ', '.join(f'{source} {sum(1 for page in pages if page["nguon"] == source)}' for source in sorted({page['nguon'] for page in pages}))
          + f'; đo chỉ số {_average_seconds([page["giay_chi_so"] for page in pages])} s/trang')
    print('\n## Trường tìm thấy trên khung dòng RapidOCR (tim_khung khớp giá trị người đã kiểm)\n')
    print('Mỗi phép chỉ tính trên các trang đã đọc với phép đó; cột cuối: lượt goc trên cùng các trang.\n')
    print('| Nhóm | Phép | ' + ' | '.join(fields) + ' | Tổng | goc cùng trang | s/trang |')
    print('|' + '---|' * (len(fields) + 5))
    for group_name, group_pages in groups.items():
        for method in methods:
            scored = [page for page in group_pages if 'truong' in (_method_result(results_by_id[page['id']], method) or {})]
            if not scored:
                continue
            cells, total_found, total_expected, baseline_found = [], 0, 0, 0
            for field in fields:
                found = sum(1 for page in scored if field in page['cot'] and _method_result(results_by_id[page['id']], method)['truong'].get(field))
                expected = sum(1 for page in scored if field in page['cot'])
                cells.append(_ratio(found, expected))
                total_found, total_expected = total_found + found, total_expected + expected
                baseline_found += sum(1 for page in scored if field in page['cot'] and results_by_id[page['id']]['goc']['truong'].get(field))
            seconds = [_method_result(results_by_id[page['id']], method)['giay'] for page in scored]
            print(f'| {group_name} ({len(scored)}) | {method} | ' + ' | '.join(cells)
                  + f' | {_ratio(total_found, total_expected)} | {_ratio(baseline_found, total_expected)} | {_average_seconds(seconds)} |')
    print('\n## Mã bìa (goi_y_ma.doc_ma)\n')
    print('Phép chỉ chạy khi lượt goc chưa chắc; lấy kết quả sau phép khi nó chắc hoặc lượt goc không ra mã (như goi_y_ma.doc_ma khi bật '
          'config.TIEN_XU_LY_ANH_MA). "Chỉ ảnh xấu": như trên nhưng chỉ ở trang xấu theo chỉ số.\n')
    print('| Nhóm | Phép | Ra đúng mã | Tự đặt đúng | Tự đặt SAI | Chỉ ảnh xấu: đúng / tự đặt đúng / SAI | s/bìa thêm |')
    print('|---|---|---|---|---|---|---|')

    def count_codes(code_results):
        return (sum(code['dung'] for code in code_results), sum(code['dung'] and code['chac'] for code in code_results),
                sum(code['chac'] and not code['dung'] for code in code_results))
    for group_name, group_pages in groups.items():
        cover_pages = [page for page in group_pages if 'ma' in results_by_id[page['id']].get('goc', {})]
        if not cover_pages:
            continue
        for method in methods:
            chosen_codes, bad_only_codes, extra_seconds = [], [], []
            for page in cover_pages:
                baseline_code = results_by_id[page['id']]['goc']['ma']
                method_code = (_method_result(results_by_id[page['id']], method) or {}).get('ma')
                if method == 'goc' or baseline_code['chac'] or method_code is None:
                    chosen_codes.append(baseline_code)
                    bad_only_codes.append(baseline_code)
                    continue
                chosen = method_code if (method_code['chac'] or not baseline_code['co']) else baseline_code
                chosen_codes.append(chosen)
                bad_only_codes.append(chosen if page['ly_do'] else baseline_code)
                extra_seconds.append(_method_result(results_by_id[page['id']], method)['giay_ma'] if page['ly_do'] or method != 'tu_dong' else 0)
            correct, auto_correct, auto_wrong = count_codes(chosen_codes)
            print(f'| {group_name} ({len(cover_pages)}) | {method} | {_ratio(correct, len(cover_pages))} | {_ratio(auto_correct, len(cover_pages))} | {auto_wrong} | '
                  f'{" / ".join(map(str, count_codes(bad_only_codes)))} | '
                  f'{_average_seconds(extra_seconds) if method != "goc" else _average_seconds([results_by_id[page["id"]]["goc"]["giay_ma"] for page in cover_pages])} |')


def main():
    parser = argparse.ArgumentParser(description='Bộ chuẩn ảnh điện thoại + chấm RapidOCR theo trường, có / không tiền xử lý (CN-10)',
                                     formatter_class=argparse.RawDescriptionHelpFormatter, epilog=HELP_TEXT)
    parser.add_argument('--dung', dest='build_from', metavar='THU_MUC_DIA_BAN', help='dựng bộ chuẩn từ dòng Đã kiểm của các phiên OCR (data/<tỉnh>/<xã>)')
    parser.add_argument('--ra', dest='output', metavar='JSON', help='--dung: nơi ghi bộ chuẩn (ngoài thư mục dự án)')
    parser.add_argument('--toi-da', dest='max_records', metavar='TOI_DA', type=int, default=60, help='--dung: tối đa số hồ sơ mỗi phiên, chọn ngẫu nhiên (mặc định 60)')
    parser.add_argument('--cham', dest='benchmark', metavar='JSON', help='chấm RapidOCR trên bộ chuẩn')
    parser.add_argument('--ket-qua', dest='results', metavar='JSON', help='--cham: nơi ghi kết quả từng trang (mặc định ket_qua.json cạnh bộ chuẩn); '
                                                                          'có sẵn thì chỉ đọc trang / phép còn thiếu')
    parser.add_argument('--phep', dest='methods', metavar='PHEP', default=DEFAULT_METHODS,
                        help=f'--cham: các phép, phẩy (mặc định {DEFAULT_METHODS}; goc = không tiền '
                             'xử lý, luôn chạy; tu_dong = chỉ áp phép ứng với lý do xấu của ảnh)')
    parser.add_argument('--tien-trinh', dest='workers', metavar='TIEN_TRINH', type=int, default=1, help='--cham: số tiến trình RapidOCR (1–2; mỗi tiến trình GPU ~1 GB)')
    parser.add_argument('--toi-da-trang', dest='max_other_pages', metavar='TOI_DA_TRANG', type=int, help='--cham: mọi trang bìa + tối đa N trang khác, chọn ngẫu nhiên (mặc định mọi trang)')
    parser.add_argument('--ca-trang-tot', dest='include_good_pages', action='store_true', help='--cham: áp các phép (trừ goc) cả lên trang tốt theo chỉ số — mặc định '
                                                                                                'chỉ trang xấu, như đường RapidOCR thật')
    parser.add_argument('--hat', dest='seed', metavar='HAT', type=int, default=1, help='hạt ngẫu nhiên khi chọn hồ sơ / trang (mặc định 1)')
    parser.add_argument('--tong-hop', dest='summary_input', metavar='JSON', help='in bảng tổng hợp (chỉ số đếm) từ file kết quả của --cham')
    args = parser.parse_args()
    if args.build_from:
        if not args.output:
            parser.error('--dung cần --ra <file bộ chuẩn ngoài thư mục dự án>')
        build_benchmark(args.build_from, args.output, args.max_records, args.seed)
    elif args.benchmark:
        methods = [method.strip() for method in args.methods.split(',') if method.strip()]
        if 'goc' not in methods:
            methods.insert(0, 'goc')
        score_benchmark(args.benchmark, args.results, methods, args.workers, args.max_other_pages, args.include_good_pages, args.seed)
    elif args.summary_input:
        summarize(args.summary_input)
    else:
        parser.error('cần --dung, --cham hoặc --tong-hop')


if __name__ == '__main__':
    main()
