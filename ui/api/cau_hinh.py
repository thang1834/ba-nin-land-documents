"""Ghi cấu hình / JSON nhỏ từ máy chủ giao diện (ConfigStore — 10-tong-hop.md mục 3 và mục 5 điểm 8).

- Luôn truyền root = gốc dữ liệu của app (config.DATA_ROOT) — gọi thiếu root, vài hàm config lùi về PROJECT_ROOT (02 mục 9.2).
- doc_json: file có mà hỏng → LỖI (422 du_lieu_sai kèm tên file), KHÔNG đọc thành rỗng rồi ghi đè; chưa có → mặc định.
- ghi_json: khóa theo file + file tạm tên riêng (tiến trình + luồng) + os.replace, thử lại khi Windows báo đang mở.
Đọc / ghi data/cau_hinh.json đi qua hàm của config (đã khóa + nguyên tử); phiên sửa lõi làm chặt thêm phía config.
"""

import json
import os
import threading
import time
from pathlib import Path

import config

from api.loi import DU_LIEU_SAI, LoiApi


class ConfigStore:
    def __init__(self, root, root_mau):
        self.root = Path(root)
        self.root_mau = Path(root_mau)
        self._khoa = threading.Lock()
        self._theo_file = {}

    # ---- ngữ cảnh địa bàn / thôn (data/cau_hinh.json)
    def dat_dia_ban(self, dia_ban):
        config.dat_dia_ban(dia_ban, root=self.root, root_mau=self.root_mau, luu=True)

    def luu_tdp(self, dia_ban, tdp):
        config.luu_tdp(dia_ban, tdp, root=self.root)

    # ---- JSON nhỏ của trang
    def _khoa_file(self, f):
        with self._khoa:
            return self._theo_file.setdefault(str(Path(f).resolve()), threading.Lock())

    @staticmethod
    def doc_json(f, mac_dinh=None):
        f = Path(f)
        if not f.exists():
            return mac_dinh
        try:
            return json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise LoiApi(422, DU_LIEU_SAI, f'Không đọc được {f.name} (file cụt / hỏng) — sửa hoặc xóa file rồi làm lại; '
                         'chương trình không ghi đè file hỏng.') from None

    def ghi_json(self, f, d):
        f = Path(f)
        with self._khoa_file(f):
            f.parent.mkdir(parents=True, exist_ok=True)
            tam = f.with_name(f'{f.name}.{os.getpid()}_{threading.get_ident()}.tmp')
            tam.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
            for lan in range(20):
                try:
                    os.replace(tam, f)
                    return
                except PermissionError:
                    if lan == 19:
                        tam.unlink(missing_ok=True)
                        raise
                    time.sleep(0.05)
