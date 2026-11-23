"""Chạy một script bước như `python -X utf8 <script> <tham số>` kèm hai việc của bộ so (không đổi hành vi script):

  BANIN_KHONG_LIBREOFFICE=1   như máy không cài LibreOffice (config.find_libreoffice → None): ca nhanh, chạy được trên máy không có soffice
  SO_BUOC_PHU=<thư mục>       ghi dòng / nhánh đã chạy của mã dự án (do_phu.py)

python chay_py.py <script.py> <tham số…>"""

import os
import runpy
import sys
from pathlib import Path


def main():
    script = Path(sys.argv[1]).resolve()
    sys.argv = [str(script), *sys.argv[2:]]
    sys.path[0] = str(script.parent)
    if os.environ.get('SO_BUOC_PHU'):
        sys.path.insert(1, str(Path(__file__).resolve().parent))
        import do_phu
        do_phu.bat(script.parent.parent, Path(os.environ['SO_BUOC_PHU']))
    if os.environ.get('BANIN_KHONG_LIBREOFFICE') == '1':
        import config
        config.find_libreoffice = lambda: None
    runpy.run_path(str(script), run_name='__main__')


if __name__ == '__main__':
    main()
