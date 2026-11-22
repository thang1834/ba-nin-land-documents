"""
Đo thời gian ghi báo cáo và bộ nhớ đỉnh: Python (excel_report.write_report) / sửa thẳng XML / umya, theo số dòng.

  python -X utf8 do_toc_do.py <mau-excel.exe> <thư mục có ca_<n>.json> 500 3000 10000
"""

import subprocess
import sys
import time
from pathlib import Path

import win32process

exe, thu, *ns = sys.argv[1:]
chuan = Path(__file__).with_name('chuan.py')


def chay(lenh):
    t = time.perf_counter()
    p = subprocess.Popen(lenh, stdout=subprocess.PIPE, encoding='utf-8')
    ra = p.communicate()[0]
    dinh = win32process.GetProcessMemoryInfo(int(p._handle))['PeakWorkingSetSize']       # Windows: còn đọc được sau khi tiến trình thoát
    return float(ra.strip().split()[-1]), time.perf_counter() - t, dinh / 1e6


for n in ns:
    for cach in ('xml', 'umya', 'python'):
        dau = [sys.executable, '-X', 'utf8', '-B', str(chuan)] if cach == 'python' else [exe]
        kq = [chay([*dau, cach, f'{thu}/mau_trang.xlsx', f'{thu}/ca_{n}.json', f'{thu}/{"py" if cach == "python" else cach}_trang_{n}.xlsx'])
              for _ in range(1 if cach == 'python' else 3)]
        ghi, ca, mb = min(kq)
        print(f'{n:>6} dòng  {cach:<7} ghi {ghi:8.3f} s   cả tiến trình {ca:8.2f} s   bộ nhớ {mb:7.0f} MB', flush=True)
