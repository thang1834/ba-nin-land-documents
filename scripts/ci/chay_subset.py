"""Chạy subset pytest từ input workflow_dispatch `duong_dan_test` của kiem.yml.

Walter chốt 23:23 19/12/2026: sửa test đỏ thì chạy subset trên runner may-chinh,
Kiểm tổng đầy đủ chỉ 1 lượt xanh cuối trước deploy. Input là danh sách nodeid
cách nhau khoảng trắng; chỉ nhận ký tự của đường dẫn/nodeid pytest, mọi ký tự
shell bị từ chối. Chạy pytest bằng danh sách tham số (không qua shell).
"""

import re
import subprocess
import sys

MAU = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_./:\[\]-]*$')


def tach(chuoi):
    """Chuỗi input → danh sách nodeid hợp lệ; rỗng/ký tự lạ → ValueError."""
    ds = chuoi.split()
    if not ds or any(not MAU.match(d) or '..' in d.split('/') for d in ds):
        raise ValueError(f'duong_dan_test không hợp lệ: {chuoi!r}')
    return ds


def main():
    try:
        ds = tach(sys.argv[1] if len(sys.argv) > 1 else '')
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    lenh = [sys.executable, '-X', 'utf8', '-m', 'pytest', *ds,
            '-v', '--tb=short', '-p', 'no:cacheprovider']
    print('subset:', ' '.join(ds), flush=True)
    return subprocess.run(lenh).returncode  # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-tainted-env-args.dangerous-subprocess-use-tainted-env-args -- nodeid đã qua tach() lọc regex ký tự, chạy danh sách tham số không shell


if __name__ == '__main__':
    sys.exit(main())
