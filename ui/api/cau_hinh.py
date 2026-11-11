"""Ghi cấu hình / đọc JSON nhỏ từ máy chủ giao diện (ConfigStore — 10-tong-hop.md mục 3 và mục 5 điểm 8).

- Luôn truyền root = gốc dữ liệu của app (config.DATA_ROOT) — gọi thiếu root, vài hàm config lùi về PROJECT_ROOT (02 mục 9.2).
- doc_json: file có mà hỏng → LỖI (422 du_lieu_sai kèm tên file), KHÔNG đọc thành rỗng rồi ghi đè; chưa có → mặc định.
- Ghi JSON (kể cả data/cau_hinh.json) đi qua hàm của config (`config.ghi_json` + `config.khoa_json`: khóa theo file, file tạm rồi
  os.replace); bản ghi_json riêng của lớp này không còn (rà soát 11/11/2026).
"""

import json
from pathlib import Path

import config

from api.loi import DU_LIEU_SAI, LoiApi


class ConfigStore:
    def __init__(self, root, root_mau):
        self.root = Path(root)
        self.root_mau = Path(root_mau)

    # ---- ngữ cảnh địa bàn / thôn (data/cau_hinh.json)
    def dat_dia_ban(self, dia_ban):
        config.dat_dia_ban(dia_ban, root=self.root, root_mau=self.root_mau, luu=True)

    def luu_tdp(self, dia_ban, tdp):
        config.luu_tdp(dia_ban, tdp, root=self.root)

    # ---- JSON nhỏ của trang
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
