"""Chạy một lệnh Python của máy chủ trung tâm với mọi lời gọi Google (https://www.googleapis.com, https://oauth2.googleapis.com) đổi sang
máy chủ Google giả ở biến GOOGLE_GIA (google_gia.py) — để test so với bản Rust (BANIN_GOOGLE_GOC_THU). Không phải test (pytest không gom).

  python -X utf8 chay_python_google.py <module> <tham số…>      ví dụ: chay_python_google.py trung_tam.kho_drive dong-bo"""

import importlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import requests  # noqa: E402

GOC = os.environ['GOOGLE_GIA']
_cu = requests.Session.request


def _request(self, method, url, *a, **kw):
    for g in ('https://www.googleapis.com', 'https://oauth2.googleapis.com'):
        if url.startswith(g):
            url = GOC + url[len(g):]
    return _cu(self, method, url, *a, **kw)


requests.Session.request = _request

if __name__ == '__main__':
    sys.exit(importlib.import_module(sys.argv[1]).main(sys.argv[2:]))
