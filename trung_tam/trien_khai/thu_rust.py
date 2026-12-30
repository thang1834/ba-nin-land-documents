"""Chạy thử nhị phân Rust trước khi bật (van_hanh.py `rust cai` / `rust kiem` / `rust bat phu` gọi trên máy chủ, sau khi kiểm sha256): file
giả nhỏ, kết quả phải trùng bản Python từng ô (docs/quan-tri-may-chu.md mục 7). Chỉ cần openpyxl.

python trung_tam/trien_khai/thu_rust.py <banin-phu-phan-loai> — trùng: thoát 0; không chạy được / lệch: in lý do, thoát 1."""

import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))
import openpyxl  # noqa: E402

from trung_tam import phan_loai_phu as CLASSIFICATION_OVERLAY  # noqa: E402
from trung_tam import so_xlsx as xlsx_compare  # noqa: E402

OWNER_ASSIGNMENTS = {'can': {'1_1': {'Tên chủ': 'Chủ Thử', 'Ghi chú': '=1+1'}, '9_9': {'Tên chủ': ''}},
                     'ngoai': {'5_5': {'Ghi chú': 'ngoài'}}, 'ho_so': {'1_2': 'AB 100001', '1_1': ''}}


def main(argv=None):
    program, = argv or sys.argv[1:]
    workbook = openpyxl.Workbook()
    for sheet_name in ('TỔNG HỢP', 'NN - Có chủ'):
        sheet = workbook.create_sheet(sheet_name)
        sheet.append([sheet_name])
        sheet.append(['STT', CLASSIFICATION_OVERLAY.COLUMN_CODE, *CLASSIFICATION_OVERLAY.COLUMN_EDIT,
                      CLASSIFICATION_OVERLAY.COLUMN_DOSSIER])
        sheet.append([1, '1_1', 'Chủ Cũ'])
        sheet.append([2, '1_2', None, '=A4', 'x'])
        sheet.merge_cells('A1:C1')
    buffer = io.BytesIO()
    workbook.save(buffer)
    python_output, expected_result = CLASSIFICATION_OVERLAY.overlay(
        buffer.getvalue(), OWNER_ASSIGNMENTS['can'], OWNER_ASSIGNMENTS['ngoai'], OWNER_ASSIGNMENTS['ho_so'])
    with tempfile.TemporaryDirectory(prefix='banin_thu_') as temp_dir:
        input_path = Path(temp_dir) / 'vao.xlsx'
        assignments_path = Path(temp_dir) / 'qc.json'
        output_path = Path(temp_dir) / 'ra.xlsx'
        input_path.write_bytes(buffer.getvalue())
        assignments_path.write_text(json.dumps(OWNER_ASSIGNMENTS, ensure_ascii=False), encoding='utf-8')
        try:
            result = subprocess.run([program, str(input_path), str(assignments_path), str(output_path)],
                                    capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        except (OSError, subprocess.SubprocessError) as error:
            print(f'thu_rust: không chạy được {program}: {error}')
            return 1
        if result.returncode != 0 or result.stdout.strip() != json.dumps(expected_result):
            print(f'thu_rust: thoát mã {result.returncode}, in ra "{result.stdout.strip()}" '
                  f'(phải là "{json.dumps(expected_result)}") {result.stderr.strip()[-500:]}')
            return 1
        differences = xlsx_compare.number_of(io.BytesIO(python_output), str(output_path))
    if differences:
        print(f'thu_rust: lệch bản Python: {differences[:10]}')
        return 1
    print(f'thu_rust: {program} trùng bản Python')
    return 0


if __name__ == '__main__':
    sys.exit(main())
