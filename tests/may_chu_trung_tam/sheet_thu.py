"""Chạy một lượt đồng bộ nền Sheet của bản Python (`so_theo_doi_sheet.chay_mot_luot` / `phan_loai_sheet.chay_mot_luot`) với Google đổi sang
máy chủ giả (chay_python_google.py) và app dựng từ biến môi trường như máy chủ — để test_drive_sheet_rust.py so với
`banin-may-chu kho-drive sheet <loại> --in-ket-qua`. In kết quả cùng dạng bản Rust. Không phải test (pytest không gom).

  python -X utf8 sheet_thu.py so-theo-doi | phan-loai"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

import chay_python_google  # noqa: E402,F401  — vá requests

from trung_tam import csdl, kho_drive  # noqa: E402
from trung_tam import phan_loai_sheet as PLS  # noqa: E402
from trung_tam import so_theo_doi_sheet as STS  # noqa: E402
from trung_tam.cau_hinh import Config  # noqa: E402

if __name__ == '__main__':
    ch = Config.from_env()
    engine = csdl.create_db_engine(ch.db_url)
    app = SimpleNamespace(state=SimpleNamespace(engine=engine, session_factory=csdl.create_factory(engine), file_store=kho_drive.create_store(ch),
                                                drive_store=kho_drive.create_drive(ch.drive_token)))
    if sys.argv[1] == 'so-theo-doi':
        kq = [[k, v] for k, v in STS.run_one_pass(app).items()]
    else:
        kq = [[k[0], k[1], v] for k, v in PLS.run_one_pass(app).items()]
    engine.dispose()
    print(json.dumps(kq, ensure_ascii=False))
