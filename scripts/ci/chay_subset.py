"""Chạy subset pytest từ input workflow_dispatch `duong_dan_test` của kiem.yml.

Walter chốt 23:23 19/12/2026: sửa test đỏ thì chạy subset trên runner may-chinh,
Kiểm tổng đầy đủ chỉ 1 lượt xanh cuối trước deploy. Input là danh sách nodeid
cách nhau khoảng trắng; chỉ nhận ký tự của đường dẫn/nodeid pytest, mọi ký tự
shell bị từ chối. Chạy pytest bằng danh sách tham số (không qua shell).
"""

import re
import subprocess
import sys
from pathlib import Path

MAU = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_./:\[\]-]*$')


def tach(chuoi):
    """Chuỗi input → danh sách nodeid hợp lệ; rỗng/ký tự lạ → ValueError."""
    ds = chuoi.split()
    if not ds or any(not MAU.match(d) or '..' in d.split('/') for d in ds):
        raise ValueError(f'duong_dan_test không hợp lệ: {chuoi!r}')
    return ds


def kiem_tra(ds, goc='.'):
    """Nodeid subset → danh sách lỗi đường dẫn không tồn tại (rỗng = hợp lệ).

    Kiểm #783 (28/12/2026): dispatch nhầm tests/may_chu_trung_tam/test_day_drive_tdp.py
    (file thật tests/test_day_drive_tdp.py) — pytest collected 0 sau 21 phút dựng Rust.
    Kiểm sớm trước dựng Rust, gợi ý file cùng tên nếu có.
    """
    goc = Path(goc)
    loi = []
    for d in ds:
        duong = d.split('::')[0]
        if not (goc / duong).exists():
            goi = sorted(x.relative_to(goc).as_posix() for x in goc.glob(f'tests/**/{Path(duong).name}'))
            loi.append(f'{duong} không tồn tại' + (f' — có phải {", ".join(goi)}?' if goi else ''))
    return loi


def main():
    args = sys.argv[1:]
    chi_kiem = bool(args and args[0] == '--kiem-tra')
    if chi_kiem:
        args = args[1:]
    try:
        ds = tach(args[0] if args else '')
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    loi = kiem_tra(ds)
    if loi:
        print('duong_dan_test sai đường dẫn:', *loi, sep='\n  ', file=sys.stderr)
        return 2
    if chi_kiem:
        print('subset hợp lệ:', ' '.join(ds))
        return 0
    lenh = [sys.executable, '-X', 'utf8', '-m', 'pytest', *ds,
            '-v', '--tb=short', '-p', 'no:cacheprovider']
    print('subset:', ' '.join(ds), flush=True)
    return subprocess.run(lenh).returncode  # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-tainted-env-args.dangerous-subprocess-use-tainted-env-args -- nodeid đã qua tach() lọc regex ký tự, chạy danh sách tham số không shell


if __name__ == '__main__':
    sys.exit(main())
