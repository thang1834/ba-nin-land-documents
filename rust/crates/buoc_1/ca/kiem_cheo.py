"""Ca thu nhỏ từ lượt kiểm chéo PR #668 (bộ sinh riêng + dữ liệu thật trên máy quản trị): mỗi ca là một chỗ bản Rust từng lệch bản
Python. Chạy bản Python (py_b1) và lưu [ca, kết quả] vào ca/kiem_cheo.json để `cargo test -p buoc_1` so. Dữ liệu giả.

    python -X utf8 rust/crates/buoc_1/ca/kiem_cheo.py
"""

import json
import sys
from pathlib import Path

THU_MUC = Path(__file__).resolve().parent
sys.path.insert(0, str(THU_MUC))
from sinh_ca import chay  # noqa: E402

H = ['STT', 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ', 'Tên chủ', 'Địa chỉ thửa đất chi tiết',
     'Diện tích', 'Mã loại đất', 'Đã thu hồi']


def tdp(h, rows):
    return {'sheets': [{'ten': 'TDP', 'dong': [[None] * len(h), h] + rows}], 'nhat_ky_doc': {'doc_bang': 'openpyxl'}}


def ca_kiem_cheo():
    ds = []
    # Cột "Có chủ" có sẵn trong file nguồn, kiểu số (int + ô trống → float64): sheet Đất UBND giữ cột ấy, map({True, False}) trên
    # cột số tra chỉ mục bool nên mọi ô ra nan (''), không phải "Đã có" / "Chưa có" như cột object.
    h = H + ['Có chủ']
    for ten, cot in (('co_chu_nguon_so_thuc', [1, 0, None, 1]), ('co_chu_nguon_so_nguyen', [1, 0, 2, 1]),
                     ('co_chu_nguon_object', [1, 0, 'x', True])):
        rows = [[i + 1, 'Xã Giả', 'Phường Thử', 5, i + 1, 'UBND xã Giả', None, 'Thôn Giả', 10, 'DGT', None, cot[i]] for i in range(4)]
        rows.append([9, 'Xã Giả', 'Phường Thử', 6, 1, 'Hộ Giả An 1', None, 'Thôn Giả', 20, 'ODT', None, 1])
        ds.append({'ten': ten, 'lenh': 'phan_loai', 'tham_so': {'moi': 'TDP Giả.xlsx', 'tdp': 'Giả'},
                   'tep': {'TDP Giả.xlsx': tdp(h, rows)}})
    return ds


def main():
    ds = [chay(c) for c in ca_kiem_cheo()]
    (THU_MUC / 'kiem_cheo.json').write_text(json.dumps(ds, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f'kiem_cheo.json: {len(ds)} ca')


if __name__ == '__main__':
    main()
