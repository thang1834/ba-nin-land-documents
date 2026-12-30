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

PATTERN = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_./:\[\]-]*$')


def split_nodeids(text):
    """Chuỗi input → danh sách nodeid hợp lệ; rỗng/ký tự lạ → ValueError."""
    nodeids = text.split()
    if not nodeids or any(not PATTERN.match(d) or '..' in d.split('/') for d in nodeids):
        raise ValueError(f'duong_dan_test không hợp lệ: {text!r}')
    return nodeids


def check_paths(nodeids, root='.'):
    """Nodeid subset → danh sách lỗi đường dẫn không tồn tại (rỗng = hợp lệ).

    Kiểm #783 (28/12/2026): dispatch nhầm tests/may_chu_trung_tam/test_day_drive_tdp.py
    (file thật tests/test_day_drive_tdp.py) — pytest collected 0 sau 21 phút dựng Rust.
    Kiểm sớm trước dựng Rust, gợi ý file cùng tên nếu có.
    """
    root = Path(root)
    error = []
    for d in nodeids:
        path = d.split('::')[0]
        if not (root / path).exists():
            suggestions = sorted(x.relative_to(root).as_posix() for x in root.glob(f'tests/**/{Path(path).name}'))
            error.append(f'{path} không tồn tại' + (f' — có phải {", ".join(suggestions)}?' if suggestions else ''))
    return error


def main():
    args = sys.argv[1:]
    only_check = bool(args and args[0] == '--kiem-tra')
    if only_check:
        args = args[1:]
    try:
        nodeids = split_nodeids(args[0] if args else '')
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    error = check_paths(nodeids)
    if error:
        print('duong_dan_test sai đường dẫn:', *error, sep='\n  ', file=sys.stderr)
        return 2
    if only_check:
        print('subset hợp lệ:', ' '.join(nodeids))
        return 0
    command = [sys.executable, '-X', 'utf8', '-m', 'pytest', *nodeids,
            '-v', '--tb=short', '-p', 'no:cacheprovider']
    print('subset:', ' '.join(nodeids), flush=True)
    return subprocess.run(command).returncode  # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-tainted-env-args.dangerous-subprocess-use-tainted-env-args -- nodeid đã qua split_nodeids() lọc regex ký tự, chạy danh sách tham số không shell


if __name__ == '__main__':
    sys.exit(main())
