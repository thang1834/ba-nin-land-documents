"""Chạy thử nhị phân Rust trước khi bật (van_hanh.py `rust cai` / `rust kiem` / `rust bat phu` gọi trên máy chủ, sau khi kiểm sha256): file
giả nhỏ, kết quả phải trùng bản Python từng ô (docs/quan-tri-may-chu.md mục 7). Chỉ cần openpyxl.

python trung_tam/trien_khai/thu_rust.py <banin-phu-phan-loai> — trùng: thoát 0; không chạy được / lệch: in lý do, thoát 1."""

import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
import openpyxl  # noqa: E402

from trung_tam import phan_loai_phu as PLP  # noqa: E402
from trung_tam import so_xlsx  # noqa: E402

QUY_CHU = {'can': {'1_1': {'Tên chủ': 'Chủ Thử', 'Ghi chú': '=1+1'}, '9_9': {'Tên chủ': ''}}, 'ngoai': {'5_5': {'Ghi chú': 'ngoài'}},
           'ho_so': {'1_2': 'AB 100001', '1_1': ''}}


def main(argv=None):
    chuong_trinh, = argv or sys.argv[1:]
    wb = openpyxl.Workbook()
    for ten in ('TỔNG HỢP', 'NN - Có chủ'):
        ws = wb.create_sheet(ten)
        ws.append([ten])
        ws.append(['STT', PLP.COT_MA, *PLP.COT_SUA, PLP.COT_HO_SO])
        ws.append([1, '1_1', 'Chủ Cũ'])
        ws.append([2, '1_2', None, '=A4', 'x'])
        ws.merge_cells('A1:C1')
    b = io.BytesIO()
    wb.save(b)
    py, kq = PLP.phu(b.getvalue(), QUY_CHU['can'], QUY_CHU['ngoai'], QUY_CHU['ho_so'])
    with tempfile.TemporaryDirectory(prefix='banin_thu_') as t:
        vao, qc, ra = Path(t) / 'vao.xlsx', Path(t) / 'qc.json', Path(t) / 'ra.xlsx'
        vao.write_bytes(b.getvalue())
        qc.write_text(json.dumps(QUY_CHU, ensure_ascii=False), encoding='utf-8')
        try:
            r = subprocess.run([chuong_trinh, str(vao), str(qc), str(ra)], capture_output=True, text=True, encoding='utf-8', errors='replace',
                               timeout=60)
        except (OSError, subprocess.SubprocessError) as e:
            print(f'thu_rust: không chạy được {chuong_trinh}: {e}')
            return 1
        if r.returncode != 0 or r.stdout.strip() != json.dumps(kq):
            print(f'thu_rust: thoát mã {r.returncode}, in ra "{r.stdout.strip()}" (phải là "{json.dumps(kq)}") {r.stderr.strip()[-500:]}')
            return 1
        lech = so_xlsx.so(io.BytesIO(py), str(ra))
    if lech:
        print(f'thu_rust: lệch bản Python: {lech[:10]}')
        return 1
    print(f'thu_rust: {chuong_trinh} trùng bản Python')
    return 0


if __name__ == '__main__':
    sys.exit(main())
