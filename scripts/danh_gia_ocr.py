"""
Chấm điểm một phiên OCR (Bước 4) theo BỘ CHUẨN — "học từ những lần thất bại": mỗi lần đổi model, đổi prompt hay sửa quy tắc đọc,
chạy lại phiên rồi chấm, để biết chính xác trường nào tốt lên/xấu đi thay vì nhìn bằng mắt.

Bộ chuẩn là JSON {mã hồ sơ: {"gcn": {C, D, E, T, U, Z, AA, AE, AF}, "nguoi": [{H, I, J, K, L}]}}:
  --tao-chuan-tu-ra-soat <ra_soat.xlsx>   lấy các dòng "Đã kiểm" của người rà soát (nguồn đúng nhất)
  --tao-chuan-tu-dot <mã phiên>             lấy kết quả một phiên đã được đối chiếu ảnh (bộ chuẩn tạm)
  --dot <mã phiên> [--chuan <file.json>]    chấm phiên theo bộ chuẩn (mặc định data/chuan/bo_chuan.json)

So sánh: trường GCN lấy ở dòng đầu của hồ sơ; người ghép theo số CCCD (I), không có thì theo tên; H so không phân biệt
hoa/thường/dấu, L so sau khi bỏ dấu và ký tự không phải chữ số. Kết quả in ra màn hình và ghi data/<địa bàn>/dot/<mã phiên>/evaluate/<mã phiên>.md.

Ví dụ:
  python -X utf8 scripts/danh_gia_ocr.py --tao-chuan-tu-dot dot_2026-10-22
  python -X utf8 scripts/danh_gia_ocr.py --dot dot_2026-10-22-1
"""

import argparse
import json
import os
import re
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from ocr import review, validate  # noqa: E402
from ocr.extract import norm_name, strip_accents  # noqa: E402

GCN_FIELDS = ['C', 'D', 'E', 'T', 'U', 'Z', 'AA', 'AE', 'AF']
PERSON_FIELDS = ['H', 'J', 'K', 'L']
DEFAULT_BENCHMARK = config.STANDARD_SET_JSON


def _normalize(v):
    """Chuẩn hóa giá trị để so: ngày → ISO, số → bỏ .0, chuỗi → NFC + strip (bộ chuẩn gõ tay dấu tổ hợp vẫn so được)."""
    if v is None:
        return ''
    if isinstance(v, (date, datetime)):
        return v.strftime('%Y-%m-%d')
    if isinstance(v, float):
        return f'{v:g}'
    s = unicodedata.normalize('NFC', str(v)).strip()
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}T.*', s):
        return s[:10]
    if re.fullmatch(r'\d+\.0', s):
        return s[:-2]
    return s


def _equal(field, left, right):
    left, right = _normalize(left), _normalize(right)
    if field == 'H':
        return norm_name(left) == norm_name(right)
    if field == 'L':                       # địa chỉ: bản ngắn ("TDP Đông") nằm trong bản dài là coi như khớp
        na, nb = (re.sub(r'[^a-z0-9]', '', strip_accents(x).lower()) for x in (left, right))
        return bool(na) and bool(nb) and (na in nb or nb in na)
    if field in ('T', 'U'):
        return left.lstrip('0') == right.lstrip('0')
    return left == right


def rows_to_benchmark(rows):
    """Danh sách dòng (dict theo chữ cột + _ma_ho_so) → bộ chuẩn."""
    out = {}
    for r in rows:
        record_id = r.get('_ma_ho_so') or r.get('Mã hồ sơ')
        record = out.setdefault(record_id, {'gcn': {}, 'nguoi': []})
        if not record['gcn']:
            record['gcn'] = {k: _normalize(r.get(k)) for k in GCN_FIELDS}
        person = {k: _normalize(r.get(k)) for k in ['I'] + PERSON_FIELDS}
        if person['I'] == validate.DEAD_I:                      # người kiểm ghi Chết: không phải số, ghép người theo tên
            person['I'] = ''
        if person['I'] or person['H']:
            if not any(p['I'] == person['I'] and p['H'] == person['H'] for p in record['nguoi']):
                record['nguoi'].append(person)
    return out


def load_batch_rows(batch_id):
    from ocr import ingest
    d = config.batch_folder(batch_id)['DOSSIER']
    if not d.exists():
        raise SystemExit(f'✗ Không có phiên {batch_id} ({d})')
    rows = []
    for f in ingest.find_dossier_json(d.parent):
        with open(f, encoding='utf-8') as fh:
            rows += json.load(fh)['rows']
    return rows


def read_benchmark(benchmark_path, remedy):
    """{mã hồ sơ: …} của bộ chuẩn (bỏ khóa _nguon, _tao_luc). File hỏng (ghi dở, sửa tay sai) → SystemExit ✗ nói rõ file và cách_xu_ly
    thay vì traceback JSONDecodeError (rà soát T8-208)."""
    try:
        with open(benchmark_path, encoding='utf-8') as f:
            d = json.load(f)
        return {k: v for k, v in d.items() if not k.startswith('_')}
    except OSError as e:
        reason = e.strerror or str(e)
    except ValueError as e:
        reason = f'JSON hỏng ở dòng {e.lineno}, cột {e.colno}' if hasattr(e, 'lineno') else 'không phải JSON'
    except AttributeError:
        reason = 'không phải bảng {mã hồ sơ: …}'
    raise SystemExit(f'✗ {remedy[0]} {benchmark_path} không đọc được ({reason}) — {remedy[1]}')


def write_benchmark(benchmark_path, d):
    """Ghi bộ chuẩn qua <tên>.tmp rồi os.replace: ngắt giữa chừng (đĩa đầy, Ctrl+C, mất điện) không mất bộ chuẩn cũ (rà soát T8-208)."""
    benchmark_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = benchmark_path.with_name(benchmark_path.name + '.tmp')
    try:
        with open(tmp_path, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp_path, benchmark_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def score(benchmark, rows):
    """→ (bảng điểm theo trường, danh sách sai lệch, tổng kết hồ sơ)."""
    by_record = {}
    for r in rows:
        by_record.setdefault(r['_ma_ho_so'], []).append(r)
    scores = {k: {'correct': 0, 'wrong': 0, 'missing': 0} for k in GCN_FIELDS + PERSON_FIELDS}
    diffs, totals = [], {'records': 0, 'missing_records': 0, 'missing_people': 0, 'extra_people': 0}
    for record_id, record in benchmark.items():
        totals['records'] += 1
        got = by_record.get(record_id, [])
        if not got:
            totals['missing_records'] += 1
            diffs.append((record_id, '*', 'cả hồ sơ', '(không có dòng nào)'))
            continue
        for k in GCN_FIELDS:
            want, have = record['gcn'].get(k, ''), _normalize(got[0].get(k))
            if not want:
                continue
            if _equal(k, want, have):
                scores[k]['correct'] += 1
            elif not have:
                scores[k]['missing'] += 1
                diffs.append((record_id, k, want, '(trống)'))
            else:
                scores[k]['wrong'] += 1
                diffs.append((record_id, k, want, have))
        matched = set()
        for p in record['nguoi']:
            candidates = [r for r in got if (p['I'] and _normalize(r.get('I')) == p['I']) or (not p['I'] and _equal('H', r.get('H'), p['H']))]
            if not candidates:
                totals['missing_people'] += 1
                diffs.append((record_id, 'người', f"{p['H']} ({p['I']})", '(không có dòng)'))
                continue
            r = candidates[0]
            matched.add(id(r))
            for k in PERSON_FIELDS:
                want, have = p.get(k, ''), _normalize(r.get(k))
                if not want:
                    continue
                if _equal(k, want, have):
                    scores[k]['correct'] += 1
                elif not have:
                    scores[k]['missing'] += 1
                    diffs.append((record_id, k, want, '(trống)'))
                else:
                    scores[k]['wrong'] += 1
                    diffs.append((record_id, k, want, have))
        extra = {id(r) for r in got} - matched
        # mỗi người có thể nhiều dòng (nhiều thửa): chỉ đếm dòng thừa theo người không có trong chuẩn
        extra_people = {(_normalize(r.get('I')), norm_name(_normalize(r.get('H')))) for r in got if id(r) in extra}
        extra_people -= {(p['I'], norm_name(p['H'])) for p in record['nguoi']}
        if extra_people:
            totals['extra_people'] += len(extra_people)
            diffs.append((record_id, 'dòng thừa', '', ', '.join(f'{h} ({i})' for i, h in sorted(extra_people))))
    return scores, diffs, totals


def render_report(batch_id, benchmark_path, scores, diffs, totals):
    good = sum(v['correct'] + v['wrong'] + v['missing'] for v in scores.values())
    ok = sum(v['correct'] for v in scores.values())
    lines = [f'# Chấm điểm OCR phiên `{batch_id}` theo bộ chuẩn `{benchmark_path.name}`', '',
             f'Hồ sơ trong chuẩn: {totals["records"]}; thiếu hẳn: {totals["missing_records"]}; người thiếu dòng: {totals["missing_people"]}; '
             f'người thừa (không có trong chuẩn): {totals["extra_people"]}', '',
             f'**Đúng {ok}/{good} ô = {100 * ok / good:.1f}%**' if good else '**Không có ô nào để so**', '',
             '| Trường | Đúng | Sai | Trống |', '|---|---|---|---|']
    for k, v in scores.items():
        if v['correct'] + v['wrong'] + v['missing']:
            lines.append(f'| {k} | {v["correct"]} | {v["wrong"]} | {v["missing"]} |')
    if diffs:
        lines += ['', '## Sai lệch', '', '| Hồ sơ | Trường | Chuẩn | Đọc được |', '|---|---|---|---|']
        lines += [f'| {record_id} | {k} | {str(w)[:60]} | {str(h)[:60]} |' for record_id, k, w, h in diffs]
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description='Chấm điểm phiên OCR theo bộ chuẩn')
    parser.add_argument('--dot', '--phien', dest='batch_id', metavar='BATCH', help='mã phiên Bước 4 cần chấm')
    parser.add_argument('--chuan', dest='benchmark', metavar='CHUAN', default=str(DEFAULT_BENCHMARK),
                    help='file bộ chuẩn JSON (mặc định data/chuan/bo_chuan.json)')
    parser.add_argument('--tao-chuan-tu-ra-soat', dest='from_review', metavar='XLSX', help='tạo bộ chuẩn từ các dòng Đã kiểm của bảng rà soát')
    parser.add_argument('--tao-chuan-tu-dot', dest='from_batch', metavar='MA_PHIEN', help='tạo bộ chuẩn tạm từ kết quả một phiên đã đối chiếu ảnh')
    config.add_locality_argument(parser)
    args = parser.parse_args()
    if args.batch_id or args.from_batch:
        config.apply_locality(args)
    benchmark_path = Path(args.benchmark)
    if args.from_review or args.from_batch:
        if args.from_review:
            rows = [r for r in review.read_review(args.from_review) if r['_trang_thai'] == review.STATUS_DONE]
            source = f'{args.from_review} (dòng Đã kiểm)'
        else:
            rows = load_batch_rows(args.from_batch)
            source = f'phiên {args.from_batch} (chưa qua người kiểm — bộ chuẩn tạm)'
        benchmark = rows_to_benchmark(rows)
        if not benchmark:
            raise SystemExit('✗ Không có dòng nào để làm bộ chuẩn (bảng rà soát chưa có dòng "Đã kiểm"?) — giữ nguyên bộ chuẩn cũ. '
                             'Mở trang Rà soát OCR, đối chiếu ảnh, đặt "Đã kiểm" cho từng dòng rồi chạy lại.')
        if benchmark_path.exists():
            old_benchmark = read_benchmark(benchmark_path, ('Bộ chuẩn cũ', 'đổi tên hoặc xóa file đó (hồ sơ chỉ có trong bộ cũ sẽ không được giữ) rồi chạy '
                                                         'lại lệnh này để tạo bộ chuẩn mới'))
            missing_ids = sorted(set(old_benchmark) - set(benchmark))
            if missing_ids:
                print(f'   ⚠ Bộ chuẩn mới không có {len(missing_ids)} hồ sơ đang có trong bộ chuẩn cũ ({", ".join(missing_ids[:5])}...): giữ lại các hồ sơ đó')
                for k in missing_ids:
                    benchmark[k] = old_benchmark[k]
        write_benchmark(benchmark_path, {'_nguon': source, '_tao_luc': datetime.now().isoformat(timespec='seconds'), **benchmark})
        print(f'✅ Bộ chuẩn {len(benchmark)} hồ sơ, {sum(len(h["nguoi"]) for h in benchmark.values())} người → {benchmark_path}\n   nguồn: {source}')
        return
    if not args.batch_id:
        parser.error('cần --dot <mã phiên> hoặc --tao-chuan-tu-...')
    if not benchmark_path.exists():
        raise SystemExit(f'✗ Chưa có bộ chuẩn {benchmark_path}: tạo bằng --tao-chuan-tu-ra-soat hoặc --tao-chuan-tu-dot')
    benchmark = read_benchmark(benchmark_path, ('Bộ chuẩn', 'tạo lại bằng --tao-chuan-tu-ra-soat <bảng rà soát đã kiểm>.xlsx (hoặc '
                                                   '--tao-chuan-tu-dot <mã phiên>) rồi chấm lại'))
    scores, diffs, totals = score(benchmark, load_batch_rows(args.batch_id))
    md = render_report(args.batch_id, benchmark_path, scores, diffs, totals)
    out = config.batch_folder(args.batch_id)['EVALUATION'] / f'{args.batch_id}.md'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding='utf-8')
    print(md)
    print(f'\n📄 {out}')


if __name__ == '__main__':
    main()
