"""Compare a pycadkit DGN read against a saved MicroStation raw dump, without touching map data.

Example on the admin machine (PowerShell, one command per line):
    pip install pycadkit==0.5.8
    python -X utf8 scripts\\so_dgn_khong_microstation.py <file.dgn> --cach-microstation dxf
    python -X utf8 scripts\\so_dgn_khong_microstation.py <dgn-folder> --raw-dir <raw-folder>

``--raw-dir`` uses a saved MicroStation raw dump (``<stem>.raw.json``, or
``<sheet-number>.raw.json`` when the file name starts with the sheet number), so
MicroStation does not need to open. Without ``--raw-dir`` the reference side is
read through MicroStation with ``--cach-microstation dxf|com``. Exit code 0 when
the two sides match, 1 on any difference or error.

Identifiers and comments are English (#1045, batch 4). The file name, CLI flags,
printed output, ``--help`` text, JSON report keys (``khop``/``doan``/``texts``/
``dien_tich_shape``/...) and the raw schema keys shared with ``ban_do`` stay
Vietnamese: they are the contract with saved raw dumps, report files and docs.
Names imported from ``ban_do`` (``doc_dgn``, ``CadkitError``, ``read_cadkit``) keep
their spelling until that module has its own batch.
"""

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ban_do import doc_dgn  # noqa: E402
from ban_do.doc_dgn_cadkit import CadkitError, read_cadkit  # noqa: E402

# User-facing --help text, kept byte-identical to the pre-rename module docstring.
HELP_DESCRIPTION = """Đối chiếu đọc DGN bằng pycadkit với MicroStation/raw đã lưu, không ghi đè dữ liệu bản đồ.

Ví dụ trên máy quản trị (PowerShell, mỗi lệnh một dòng):
    pip install pycadkit==0.5.8
    python -X utf8 scripts\\so_dgn_khong_microstation.py <file.dgn> --cach-microstation dxf
    python -X utf8 scripts\\so_dgn_khong_microstation.py <thư-mục-dgn> --raw-dir <thư-mục-raw>

``--raw-dir`` dùng raw MicroStation đã lưu (``<stem>.raw.json`` hoặc ``<số tờ>.raw.json`` nếu
tên file bắt đầu bằng số tờ) nên không cần mở MicroStation. Không có ``--raw-dir`` thì đọc
MicroStation bằng ``--cach-microstation dxf|com``. Mã thoát 0 khi khớp, 1 khi lệch/lỗi.
"""


def _point_key(point, tolerance):
    # Quantize by the tolerance: enough for a report; a point exactly on a
    # boundary may be flagged as different so a human looks at it.
    return tuple(round(float(value) / tolerance) for value in point[:2])


def _segment_key(segment, tolerance):
    return (str(segment.get('level', '')), str(segment.get('kind', '')),
            tuple(_point_key(point, tolerance) for point in segment.get('pts', [])))


def _text_key(text, tolerance):
    return (str(text.get('level', '')), tuple(text.get('lines', [])),
            _point_key((text.get('x', 0), text.get('y', 0)), tolerance))


def _polygon_area(points):
    return abs(sum(x1 * y2 - x2 * y1
                   for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]))) / 2


def _shape_area_total(raw):
    return sum(_polygon_area(segment['pts']) for segment in raw.get('doan', [])
               if segment.get('kind') == 'shape' and len(segment.get('pts', [])) >= 3)


def compare_raw(reference, candidate, tolerance=1e-6):
    """Compare two raw dumps with the same schema; return the report dict.

    ``khop`` is True when no element differs. Report keys stay Vietnamese
    because they are written to the ``--json`` report file.
    """
    report = {}
    for section, key_of in (('doan', _segment_key), ('texts', _text_key)):
        reference_counts = Counter(key_of(item, tolerance)
                                   for item in reference.get(section, []))
        candidate_counts = Counter(key_of(item, tolerance)
                                   for item in candidate.get(section, []))
        report[section] = {
            'chuan': sum(reference_counts.values()),
            'thu': sum(candidate_counts.values()),
            'thieu': sum((reference_counts - candidate_counts).values()),
            'thua': sum((candidate_counts - reference_counts).values()),
            'mau_thieu': [repr(item)[:300] for item in
                          list((reference_counts - candidate_counts).elements())[:5]],
            'mau_thua': [repr(item)[:300] for item in
                         list((candidate_counts - reference_counts).elements())[:5]]}
    for section in ('doan', 'texts'):
        report[f'{section}_theo_level'] = {
            'chuan': dict(Counter(str(item.get('level', ''))
                                  for item in reference.get(section, []))),
            'thu': dict(Counter(str(item.get('level', ''))
                                for item in candidate.get(section, [])))}
    report['dien_tich_shape'] = {'chuan': _shape_area_total(reference),
                                 'thu': _shape_area_total(candidate)}
    report['dien_tich_shape']['lech'] = abs(report['dien_tich_shape']['chuan']
                                            - report['dien_tich_shape']['thu'])
    report['khop'] = not any(report[section]['thieu'] or report[section]['thua']
                             for section in ('doan', 'texts'))
    return report


def _load_saved_raw(path, raw_dir):
    candidates = [raw_dir / f'{path.stem}.raw.json']
    match = re.match(r'(\d+)', path.stem)
    if match:
        candidates.append(raw_dir / f'{int(match.group(1))}.raw.json')
    for candidate_path in candidates:
        if candidate_path.exists():
            return json.loads(candidate_path.read_text(encoding='utf-8')), candidate_path
    raise FileNotFoundError(f'không thấy raw đã lưu cho {path.name} trong {raw_dir}')


def _input_files(inputs):
    files = []
    for value in inputs:
        path = Path(value)
        files += sorted(path.rglob('*.dgn')) if path.is_dir() else [path]
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(description=HELP_DESCRIPTION)
    parser.add_argument('paths', metavar='duong_dan', nargs='+',
                        help='file .dgn hoặc thư mục chứa .dgn')
    parser.add_argument('--raw-dir', help='thư mục raw MicroStation đã lưu; bỏ trống thì đọc MicroStation')
    parser.add_argument('--cach-microstation', dest='microstation_method',
                        choices=('dxf', 'com'), default='dxf')
    parser.add_argument('--sai-so', dest='tolerance', metavar='SAI_SO', type=float,
                        default=1e-6, help='sai số tọa độ, mét (mặc định 1e-6)')
    parser.add_argument('--json', dest='json_path', metavar='JSON',
                        help='ghi báo cáo JSON vào file này')
    args = parser.parse_args(argv)
    if not math.isfinite(args.tolerance) or args.tolerance <= 0:
        parser.error('--sai-so phải là số dương')
    report, failures = [], 0
    for path in _input_files(args.paths):
        print(f'[{path}]')
        try:
            candidate, metadata = read_cadkit(path, return_meta=True)
            if args.raw_dir:
                reference, raw_path = _load_saved_raw(path, Path(args.raw_dir))
                print(f'  raw chuẩn: {raw_path}')
            else:
                reference = doc_dgn.read(path, method=args.microstation_method)
            comparison = compare_raw(reference, candidate, args.tolerance)
            entry = {'file': str(path), 'meta_cadkit': metadata, 'so': comparison}
            print(f"  đoạn {comparison['doan']['thu']}/{comparison['doan']['chuan']} "
                  f"(thiếu {comparison['doan']['thieu']}, thừa {comparison['doan']['thua']}); "
                  f"nhãn {comparison['texts']['thu']}/{comparison['texts']['chuan']} "
                  f"(thiếu {comparison['texts']['thieu']}, thừa {comparison['texts']['thua']}); "
                  f"diện tích shape lệch {comparison['dien_tich_shape']['lech']:.9g} m²; "
                  f"{'KHỚP' if comparison['khop'] else 'LỆCH'}")
            if not comparison['khop']:
                failures += 1
                for section in ('doan', 'texts'):
                    for sample in comparison[section]['mau_thieu']:
                        print(f'  thiếu {section}: {sample}')
                    for sample in comparison[section]['mau_thua']:
                        print(f'  thừa {section}: {sample}')
        except (CadkitError, doc_dgn.MicroStationError, OSError, ValueError) as error:
            failures += 1
            entry = {'file': str(path), 'loi': str(error)}
            print(f'  ✗ {error}')
        report.append(entry)
    if args.json_path:
        Path(args.json_path).write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                                   default=str), encoding='utf-8')
    print(f'Tổng: {len(report)} file, {failures} file lệch/lỗi')
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
