"""
Dọn bản cũ đã quá hạn lưu của một địa bàn (12/11/2026). Chương trình không tự xóa gì: sửa / xóa / thu hồi / chạy lại chỉ dời bản cũ sang
bên cạnh, nên các thư mục này lớn dần và giữ dữ liệu cá nhân (ảnh GCN, CCCD, đơn) mãi:
  - `_cu_<giờ>/` — kết quả cũ của Bước 3, Bước 4 (--ghi-de, --phan-tich-lai, hồ sơ OCR lại), hồ sơ gỡ khỏi phiên, bản cũ của đơn đã lưu,
    file / bộ bản đồ đã bỏ;
  - `_xoa/` — ảnh đã thay / bỏ của hồ sơ chụp từ điện thoại;
  - `tiep_nhan/_thu_hoi/<giờ>_<id>/` — hồ sơ đã chuyển bị thu hồi.

Hạn lưu mặc định 90 ngày kể từ lần cuối bản cũ được ghi (giờ sửa mới nhất của thư mục và mọi thứ bên trong — tức là lúc nó bị dời sang,
không phải lúc file gốc được tạo). Lệnh này chạy tay, mặc định CHỈ LIỆT KÊ; thêm --xac-nhan mới xóa, và xóa là xóa hẳn (không vào Thùng rác).
Không đụng thứ gì khác: sao lưu sổ / bảng rà soát đã có `config.don_sao_luu` lo.

Cách chạy (địa bàn đang chọn, hoặc --dia-ban):
  python -X utf8 scripts/don_cu.py                          # liệt kê bản cũ quá 90 ngày
  python -X utf8 scripts/don_cu.py --cu-hon 180             # hạn khác
  python -X utf8 scripts/don_cu.py --xac-nhan               # xóa hẳn những mục vừa liệt kê
"""

import argparse
import os
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

HAN_NGAY = 90


def tim(goc):
    """Mọi bản cũ dưới thư mục địa bàn: thư mục `_cu_*`, `_xoa` và từng mục con của `_thu_hoi` (không đi vào bên trong chúng)."""
    out = []
    for cha, dirs, _ in os.walk(goc):
        giu = []
        for d in dirs:
            p = Path(cha) / d
            if d.startswith('_cu_') or d == '_xoa':
                out.append(p)
            elif d == '_thu_hoi':
                out.extend(p.iterdir())
            else:
                giu.append(d)
        dirs[:] = giu
    return sorted(out)


def do(p):
    """(giờ sửa mới nhất, tổng byte) của một mục: chính nó và mọi thư mục / file bên trong."""
    st = p.stat()
    moi, byte = st.st_mtime, 0 if p.is_dir() else st.st_size
    for cha, dirs, files in os.walk(p):
        for ten in dirs + files:
            st = os.stat(os.path.join(cha, ten))
            moi = max(moi, st.st_mtime)
            byte += st.st_size if ten in files else 0
    return moi, byte


def qua_han(goc, cu_hon=HAN_NGAY, luc=None):
    """Bản cũ quá `cu_hon` ngày dưới `goc` → [(đường dẫn, số ngày, byte)], cũ nhất trước."""
    luc = time.time() if luc is None else luc
    out = []
    for p in tim(goc):
        moi, byte = do(p)
        ngay = int((luc - moi) // 86400)
        if ngay >= cu_hon:
            out.append((p, ngay, byte))
    return sorted(out, key=lambda m: -m[1])


def main(argv=None):
    ap = argparse.ArgumentParser(description='Dọn bản cũ (_cu_<giờ>, _xoa, _thu_hoi) quá hạn lưu của địa bàn; mặc định chỉ liệt kê')
    ap.add_argument('--cu-hon', type=int, default=HAN_NGAY, metavar='NGÀY',
                    help=f'hạn lưu: chỉ lấy bản cũ không được ghi thêm gì trong từng ấy ngày (mặc định {HAN_NGAY})')
    ap.add_argument('--xac-nhan', action='store_true', help='xóa hẳn các mục liệt kê (không vào Thùng rác); không có cờ này chỉ liệt kê')
    config.them_tham_so_dia_ban(ap)
    a = ap.parse_args(argv)
    if a.cu_hon < 1:
        ap.error('--cu-hon phải từ 1 ngày trở lên')
    config.ap_dung_dia_ban(a)
    goc = config.can_dia_ban()['DIA_BAN_DIR']
    muc = qua_han(goc, a.cu_hon)
    loi = 0
    for p, ngay, byte in muc:
        print(f'{ngay:>5} ngày {byte / 1e6:>10.1f} MB  {p.relative_to(goc).as_posix()}')
        if a.xac_nhan:
            try:
                shutil.rmtree(p) if p.is_dir() else p.unlink()
            except OSError as e:
                loi += 1
                print(f'   ⚠ không xóa được (đang mở ở chương trình khác?): {e.strerror or e}')
    tong = f'{len(muc)} bản cũ quá {a.cu_hon} ngày, {sum(b for _, _, b in muc) / 1e9:.2f} GB'
    if not a.xac_nhan:
        print(f'Tìm thấy {tong}' + (' — chạy lại với --xac-nhan để xóa hẳn' if muc else ''))
    elif loi:
        print(f'⚠ {tong}: {loi} mục không xóa được, đã xóa {len(muc) - loi}')
    else:
        print(f'✅ Đã xóa {tong}')
    return 1 if loi else 0


if __name__ == '__main__':
    sys.exit(main())
