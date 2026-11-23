"""Ca rút gọn từ lượt kiểm chéo độc lập (23/11/2026) → ca/kiem_cheo.json, cùng dạng sinh.json; `cargo test -p buoc_2` chạy cả file này.

    python -X utf8 rust/crates/buoc_2/ca/kiem_cheo.py          # sinh lại
    python -X utf8 rust/crates/buoc_2/ca/kiem_cheo.py kiem     # bản Python hiện tại còn ra đúng file không

Mỗi ca là một lệch đã gặp (bản Python là chuẩn), dữ liệu bịa.
"""

import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ca_b2 as C  # noqa: E402

T = C.T
RA = Path(__file__).resolve().parent / 'kiem_cheo.json'
COT = ['Mã tờ-thửa', 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ (3 cấp)', 'Số thứ tự thửa đất (3 cấp)',
       'Mã loại đất', 'Diện tích', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết']


def dong(k):
    return [k, 'Cẩm Lý', 'Vũ Xá', 5, 12, 3, 7, 'ONT', 120.5, 'Nguyễn Văn An', 'Thôn Triệu']


def nguon(cac_khoa, sheet='Đất UBND'):
    return {sheet: [['BẢNG'], COT] + [dong(k) for k in cac_khoa]}


# Mã tờ-thửa cả cột là ngày giờ (cột datetime64): `astype(str)` định dạng chung cả cột — toàn nửa đêm thì chỉ ngày, có phần lẻ giây
# thì cả cột cùng số chữ số lẻ (kiểm chéo: bản Rust ghi "2026-01-01 00:00:00" thay vì "2026-01-01").
KHOA_NGAY = [
    [dt.datetime(2026, 1, 1)],
    [dt.datetime(2026, 1, 1), dt.datetime(2026, 1, 2)],
    [dt.datetime(2026, 1, 1), dt.datetime(2026, 1, 2, 3, 4, 5)],
    [dt.datetime(2026, 1, 1), dt.datetime(2026, 1, 2, 3, 4, 5, 120000)],
    [dt.datetime(2026, 1, 1), dt.datetime(2026, 1, 2, 3, 4, 5, 120001)],
    [dt.datetime(2026, 1, 1, 0, 0, 0, 1000)],
]


def sinh():
    ca = []
    with C.thu_muc_tam() as tam:
        for ks in KHOA_NGAY:
            for ten, sheet in (('read_dien', 'Đất UBND'), ('read_source', 'NN - Có chủ')):
                d = Path(tam) / 'PHAN_LOAI_DAT.xlsx'
                C.ghi_xlsx(nguon(ks, sheet), d)
                bang = C.doc_lai(d)
                if ten == 'read_dien':
                    ca.append([['read_dien', [bang]], C.ma_khung(T.read_dien(d))])
                else:
                    src, in_, thoat = C.chay_in(T.read_source, d)
                    ca.append([['read_source', [bang]], {'thoat': str(thoat.code), 'in': C.dong_in(in_)} if thoat else
                               {'src': C.ma_khung(src), 'in': C.dong_in(in_)}])
    return json.loads(json.dumps(ca, ensure_ascii=False))


if __name__ == '__main__':
    ca = sinh()
    if sys.argv[1:] == ['kiem']:
        cu = json.loads(RA.read_text(encoding='utf-8'))
        print('khớp' if cu == ca else 'KHÁC — sinh lại')
        sys.exit(0 if cu == ca else 1)
    RA.write_text(json.dumps(ca, ensure_ascii=False, indent=None) + '\n', encoding='utf-8')
    print(f'{len(ca)} ca → {RA.name}')
