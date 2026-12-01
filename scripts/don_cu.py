"""
Dọn bản cũ đã quá hạn lưu của một địa bàn (12/11/2026). Chương trình không tự xóa gì: sửa / xóa / thu hồi / chạy lại chỉ dời bản cũ sang
bên cạnh, nên các thư mục này lớn dần và giữ dữ liệu cá nhân (ảnh GCN, CCCD, đơn) mãi:
  - `_cu_<giờ>/` — kết quả cũ của Bước 3, Bước 4 (--ghi-de, --phan-tich-lai, hồ sơ OCR lại), hồ sơ gỡ khỏi phiên, bản cũ của đơn đã lưu,
    file / bộ bản đồ đã bỏ;
  - `_xoa/` — ảnh đã thay / bỏ của hồ sơ chụp từ điện thoại;
  - `tiep_nhan/_thu_hoi/<giờ>_<id>/` — hồ sơ đã chuyển bị thu hồi.

Hạn lưu mặc định 90 ngày kể từ lần cuối bản cũ được ghi (giờ sửa mới nhất của thư mục và mọi thứ bên trong — tức là lúc nó bị dời sang,
không phải lúc file gốc được tạo). Chạy tay thì mặc định CHỈ LIỆT KÊ; thêm --xac-nhan mới xóa, và xóa là xóa hẳn (không vào Thùng rác).
Không đụng thứ gì khác: sao lưu sổ / bảng rà soát đã có `config.don_sao_luu` lo.

Cách chạy (địa bàn đang chọn, hoặc --dia-ban):
  python -X utf8 scripts/don_cu.py                          # liệt kê bản cũ quá 90 ngày
  python -X utf8 scripts/don_cu.py --cu-hon 180             # hạn khác
  python -X utf8 scripts/don_cu.py --xac-nhan               # xóa hẳn những mục vừa liệt kê

Tự dọn mỗi tháng (BM-13, người dùng chốt 29/11/2026 — MẶC ĐỊNH TẮT):
  python -X utf8 scripts/don_cu.py --tu-dong                # một lượt mọi địa bàn của máy theo khóa "don_cu_tu_dong" của data/cau_hinh.json
  python -X utf8 scripts/don_cu.py --dang-ky-lich           # Task Scheduler chạy --tu-dong ngày 1 mỗi tháng lúc 02:00 (lỡ giờ: chạy khi bật máy)
  python -X utf8 scripts/don_cu.py --go-lich                # gỡ lịch
"don_cu_tu_dong": "tat" (mặc định — không làm gì), "thu" (chỉ liệt kê), "bat" (xóa hẳn); giá trị khác thì báo, coi như tắt. Có khóa
"ntfy_url" (địa chỉ chủ đề ntfy, như NTFY_URL của máy chủ) thì gửi danh sách mục sẽ xóa / đã xóa — chỉ đường dẫn tương đối của thư mục bản
cũ (ngày, id, mã hồ sơ), không nội dung tệp. Lượt tự dọn ghi thêm vào data/_he_thong/don_cu/<năm-tháng>.log.
"bat" xóa hẳn trên máy này: bản cũ có thể là bản DUY NHẤT (đơn cũ, hồ sơ thu hồi chưa đẩy lên máy chủ) — chạy "thu" và đọc danh sách trước.

Bản Rust cùng việc (01/12/2026, mặc định tắt): `banin don-cu` cùng tham số, dòng in, mã thoát; bật bằng BANIN_LENH_RUST=don-cu +
BANIN_LENH_RUST_TEP (scripts/lenh_rust.py) — main() chạy bản Rust, nhường (mã 75, chưa in / ghi gì: --dang-ky-lich / --go-lich, --tu-dong
đang bật mà có "ntfy_url", data/cau_hinh.json không phải dict, xóa thật mà bản cũ có liên kết / tệp chỉ-đọc) thì chạy tiếp bản này.
"""

import argparse
import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

HAN_NGAY = 90
CHE_DO = ('tat', 'thu', 'bat')           # khóa "don_cu_tu_dong" của data/cau_hinh.json
TEN_LICH = 'BaNin - don ban cu'
TRAN_NTFY = 3500                         # byte thân tin ntfy (ntfy nhận tới 4096)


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


def don(goc, cu_hon, xac_nhan):
    """Liệt kê (và xóa khi xac_nhan) bản cũ quá hạn dưới `goc`, in từng dòng → ([đường dẫn tương đối đã liệt kê / đã xóa], số lỗi)."""
    muc = qua_han(goc, cu_hon)
    loi, xong = 0, []
    for p, ngay, byte in muc:
        ten = p.relative_to(goc).as_posix()
        print(f'{ngay:>5} ngày {byte / 1e6:>10.1f} MB  {ten}')
        if xac_nhan:
            try:
                shutil.rmtree(p) if p.is_dir() else p.unlink()
            except OSError as e:
                loi += 1
                print(f'   ⚠ không xóa được (đang mở ở chương trình khác?): {e.strerror or e}')
                continue
        xong.append(ten)
    tong = f'{len(muc)} bản cũ quá {cu_hon} ngày, {sum(b for _, _, b in muc) / 1e9:.2f} GB'
    if not xac_nhan:
        print(f'Tìm thấy {tong}' + (' — chạy lại với --xac-nhan để xóa hẳn' if muc else ''))
    elif loi:
        print(f'⚠ {tong}: {loi} mục không xóa được, đã xóa {len(muc) - loi}')
    else:
        print(f'✅ Đã xóa {tong}')
    return xong, loi


def doc_tu_dong(root=None):
    """(chế độ, địa chỉ ntfy) theo data/cau_hinh.json; chế độ lạ → (None, …)."""
    f = Path(root or config.DATA_ROOT) / 'data' / config.CAU_HINH_FILE_NAME
    try:
        ch = json.loads(f.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        ch = {}
    cd = str(ch.get('don_cu_tu_dong') or 'tat').strip()
    return (cd if cd in CHE_DO else None), str(ch.get('ntfy_url') or '').strip()


def gui_ntfy(url, tieu_de, than, mo=urllib.request.urlopen):
    """Một tin ntfy: thân chữ (cắt ở TRAN_NTFY byte), tiêu đề ở tham số `title` của thân JSON — header HTTP không nhận chữ có dấu.
    Hỏng chỉ in, không dừng lượt."""
    du = than.encode('utf-8')
    if len(du) > TRAN_NTFY:
        than = du[:TRAN_NTFY].decode('utf-8', 'ignore').rsplit('\n', 1)[0] + '\n…'
    goc, _, chu_de = url.rstrip('/').rpartition('/')
    yc = urllib.request.Request(goc + '/', method='POST', headers={'Content-Type': 'application/json'},
                                data=json.dumps({'topic': chu_de, 'title': tieu_de, 'message': than, 'tags': ['wastebasket']},
                                                ensure_ascii=False).encode('utf-8'))
    try:
        with mo(yc, timeout=20) as r:
            r.read()
    except OSError as e:
        print(f'⚠ không gửi được ntfy: {e}')


def tu_dong(cu_hon=HAN_NGAY, gui=None):
    """Một lượt tự dọn mọi địa bàn của máy theo "don_cu_tu_dong" → mã thoát (0 ổn, 1 có mục không xóa được, 2 chế độ lạ)."""
    gui = gui or gui_ntfy
    cd, url = doc_tu_dong()
    if cd is None:
        print('⚠ data/cau_hinh.json: "don_cu_tu_dong" không phải "tat" / "thu" / "bat" — coi như tắt, không làm gì')
        return 2
    if cd == 'tat':
        print('Tự dọn bản cũ đang tắt ("don_cu_tu_dong" trong data/cau_hinh.json) — không làm gì')
        return 0
    dong, loi = [], 0
    for db in config.liet_ke_dia_ban(config.DATA_ROOT):
        print(f'— {db}')
        xong, n = don(Path(config.DATA_ROOT) / 'data' / db, cu_hon, cd == 'bat')
        dong += [f'{db}: {t}' for t in xong]
        loi += n
    if url and (dong or loi):
        viec = 'đã xóa' if cd == 'bat' else 'sẽ xóa khi bật (chạy thử)'
        gui(url, f'Bá Nin: dọn bản cũ — {len(dong)} mục {viec}',
            '\n'.join(dong + ([f'{loi} mục không xóa được — xem data/_he_thong/don_cu/'] if loi else [])))
    return 1 if loi else 0


def lenh_lich():
    py = Path(sys.executable)
    exe = py.with_name('pythonw.exe') if py.with_name('pythonw.exe').exists() else py   # pythonw: không bật cửa sổ đen
    tr = f'"{exe}" -X utf8 "{Path(__file__).resolve()}" --tu-dong'
    if len(tr) > 261:
        raise ValueError(f'Lệnh lịch dài {len(tr)} ký tự, Task Scheduler chỉ nhận 261 — chuyển dự án vào thư mục có đường dẫn ngắn hơn')
    return ['schtasks', '/Create', '/F', '/SC', 'MONTHLY', '/D', '1', '/ST', '02:00', '/TN', TEN_LICH, '/TR', tr]


def lenh_chay_bu():
    """schtasks không có cờ StartWhenAvailable: bật sau khi tạo — máy tắt đúng 02:00 ngày 1 thì chạy khi bật lại."""
    return ['powershell', '-NoProfile', '-Command', f"$t = Get-ScheduledTask -TaskName '{TEN_LICH}'; "
            '$t.Settings.StartWhenAvailable = $true; Set-ScheduledTask -InputObject $t | Out-Null']


def main(argv=None, chay_lenh=subprocess.run):
    argv = sys.argv[1:] if argv is None else list(argv)
    import lenh_rust                    # BANIN_LENH_RUST có don-cu: `banin don-cu` (nhường mã 75 → bản này)
    ma = lenh_rust.chay_lenh('don-cu', argv, Path(__file__).resolve().parents[1])
    if ma is not None:
        return ma
    ap = argparse.ArgumentParser(description='Dọn bản cũ (_cu_<giờ>, _xoa, _thu_hoi) quá hạn lưu của địa bàn; mặc định chỉ liệt kê')
    ap.add_argument('--cu-hon', type=int, default=HAN_NGAY, metavar='NGÀY',
                    help=f'hạn lưu: chỉ lấy bản cũ không được ghi thêm gì trong từng ấy ngày (mặc định {HAN_NGAY})')
    ap.add_argument('--xac-nhan', action='store_true', help='xóa hẳn các mục liệt kê (không vào Thùng rác); không có cờ này chỉ liệt kê')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--tu-dong', action='store_true',
                   help='một lượt mọi địa bàn theo "don_cu_tu_dong" của data/cau_hinh.json (tat — mặc định / thu / bat), gửi ntfy; lịch gọi')
    g.add_argument('--dang-ky-lich', action='store_true', help='đăng ký Task Scheduler chạy --tu-dong ngày 1 mỗi tháng lúc 02:00')
    g.add_argument('--go-lich', action='store_true', help='gỡ lịch đã đăng ký')
    config.them_tham_so_dia_ban(ap)
    a = ap.parse_args(argv)
    if a.cu_hon < 1:
        ap.error('--cu-hon phải từ 1 ngày trở lên')
    if (a.tu_dong or a.dang_ky_lich or a.go_lich) and (a.xac_nhan or a.dia_ban):
        ap.error('--tu-dong / --dang-ky-lich / --go-lich không đi với --xac-nhan, --dia-ban (chế độ lấy ở data/cau_hinh.json)')
    if a.dang_ky_lich or a.go_lich:
        try:
            lenh = lenh_lich() if a.dang_ky_lich else ['schtasks', '/Delete', '/F', '/TN', TEN_LICH]
        except ValueError as e:
            print(f'✗ {e}')
            return 1
        r = chay_lenh(lenh, capture_output=True, text=True, errors='replace')
        if not r.returncode and a.dang_ky_lich:
            r = chay_lenh(lenh_chay_bu(), capture_output=True, text=True, errors='replace')
        if r.returncode:
            print(f'✗ schtasks lỗi (mã {r.returncode}): {((r.stdout or "") + (r.stderr or "")).strip()}')
            return 1
        print(f'✅ Đã đặt lịch "{TEN_LICH}" ngày 1 mỗi tháng lúc 02:00 (Task Scheduler) — làm gì theo "don_cu_tu_dong"'
              if a.dang_ky_lich else f'✅ Đã gỡ lịch "{TEN_LICH}"')
        return 0
    if a.tu_dong:
        thu_muc = Path(config.DATA_ROOT) / 'data' / '_he_thong' / 'don_cu'
        thu_muc.mkdir(parents=True, exist_ok=True)
        with open(thu_muc / f'{datetime.now():%Y-%m}.log', 'a', encoding='utf-8') as f, \
                contextlib.redirect_stdout(f), contextlib.redirect_stderr(f):
            print(f'--- {datetime.now():%Y-%m-%d %H:%M:%S}')
            return tu_dong(a.cu_hon)
    config.ap_dung_dia_ban(a)
    return 1 if don(config.can_dia_ban()['DIA_BAN_DIR'], a.cu_hon, a.xac_nhan)[1] else 0


if __name__ == '__main__':
    sys.exit(main())
