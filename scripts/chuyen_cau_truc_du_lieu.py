"""
Chuyển cây dữ liệu cũ (data/input, data/processed, data/output — chia theo loại file) sang cấu trúc theo ĐỊA BÀN
(data/<tinh>/<phuong>/dau_vao, ban_do, theo_doi, dot/<mã phiên>/ — xem scripts/config.py) và dọn dữ liệu dẫn xuất.

Giữ (di chuyển):  input/excel, input/ho_so_quet, input/bieu_mau_da_ky → <địa bàn>/dau_vao/…; input/ban_do → dau_vao/ban_do/<bộ mặc định>/;
                  processed/ban_do/<tờ>.json (kết quả đọc DGN, không kể raw/) → <địa bàn>/ban_do/<bộ mặc định>/; README.md đi theo thư mục.
Bộ bản đồ (24/10/2026): --bo-ban-do chuyển bố cục PHẲNG (dau_vao/ban_do/*.dgn, ban_do/*.json + raw/) vào bộ mặc định
                  (bộ mang tên xã của địa bàn — config.bo_ban_do_mac_dinh) và ghi ban_do/bo_ban_do.json (mục Bộ bản đồ của trang Quản trị cũng có nút làm việc này).
Xóa (tạo lại được bằng cách chạy lại bước): processed/extracted, processed/ban_do/raw, processed/phan_loai, processed/ocr,
                  processed/theo_doi (sổ theo dõi — CẢNH BÁO: có thể chứa cột vàng nhập tay), output/ (báo cáo, biểu mẫu, log);
                  rồi input/, processed/, output/ khi đã rỗng. templates/ và chuan/ đứng yên.
Tạo: data/cau_hinh.json {"dia_ban": …}, data/_he_thong/, README địa bàn.

Mặc định chỉ LIỆT KÊ (chạy thử); thêm --xac-nhan mới thực hiện. Kiểm trước toàn bộ: đích dau_vao/ đã có dữ liệu thì dừng,
không gộp. Chạy lại lần hai không có gì để làm.

  python -X utf8 scripts/chuyen_cau_truc_du_lieu.py --dia-ban bac_ninh/viet_yen            # chạy thử: in bảng việc
  python -X utf8 scripts/chuyen_cau_truc_du_lieu.py --dia-ban bac_ninh/viet_yen --xac-nhan # thực hiện
  python -X utf8 scripts/chuyen_cau_truc_du_lieu.py --dia-ban t/p --root D:\\ban_sao_du_an
  python -X utf8 scripts/chuyen_cau_truc_du_lieu.py --dia-ban bac_ninh/viet_yen --bo-ban-do --xac-nhan   # bố cục phẳng → bộ mặc định
"""

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

# (đường dẫn cũ tính từ gốc dự án, khóa đích trong config.duong_dan(root, dia_ban))
CHUYEN_THU_MUC = [
    ('data/input/excel', 'INPUT_EXCEL'),
    ('data/input/ho_so_quet', 'INPUT_HO_SO'),
    ('data/input/bieu_mau_da_ky', 'INPUT_BIEU_MAU_DA_KY'),
]
CHUYEN_FILE = [('data/input/README.md', 'INPUT_DIR')]           # README đi theo thư mục dau_vao
BAN_DO_DGN_CU = 'data/input/ban_do'                               # *.dgn → dau_vao/ban_do/<bộ mặc định>/
BAN_DO_JSON_CU = 'data/processed/ban_do'                          # <tờ>.json → ban_do/<bộ mặc định>/ (bỏ raw/)
XOA = [
    ('data/processed/extracted', 'bản sao PDF của các phiên cũ'),
    ('data/processed/ban_do/raw', 'cache đọc DGN'),
    ('data/processed/phan_loai', 'kết quả Bước 1 cũ'),
    ('data/processed/ocr', 'kết quả OCR cũ'),
    ('data/processed/theo_doi', 'sổ theo dõi cũ — CÓ THỂ CÓ CỘT VÀNG NHẬP TAY'),
    ('data/output', 'báo cáo, biểu mẫu, log cũ'),
]
XOA_NEU_RONG = ['data/processed/ban_do', 'data/processed', 'data/input', 'data/output']
XOA_FILE_LE = ['data/processed/README.md', 'data/processed/extracted/README.md', 'data/output/README.md']


def _kich_thuoc(p):
    p = Path(p)
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob('*') if f.is_file()) if p.exists() else 0


def _co_du_lieu(p):
    return p.exists() and any(p.iterdir())


def ke_hoach(root, dia_ban):
    """Danh sách việc [(loai, nguồn, đích, bytes, ghi chú)]: loai ∈ chuyen / chuyen_file / xoa / tao. Không làm gì."""
    root = Path(root)
    dd = config.duong_dan(root, dia_ban)
    viec = []
    for cu, khoa in CHUYEN_THU_MUC:
        src, dst = root / cu, dd[khoa]
        if not _co_du_lieu(src):
            continue
        if _co_du_lieu(dst):
            raise SystemExit(f'✗ Đích đã có dữ liệu, không gộp: {dst} (nguồn {src}). Dọn tay rồi chạy lại.')
        viec.append(('chuyen', src, dst, _kich_thuoc(src), ''))
    for cu, khoa in CHUYEN_FILE:
        src = root / cu
        if src.exists():
            viec.append(('chuyen_file', src, dd[khoa] / src.name, src.stat().st_size, ''))
    ma_bo = config.bo_ban_do_mac_dinh(dia_ban, root=root)[0]
    tm = config.thu_muc_bo_ban_do(ma_bo, dd['INPUT_BAN_DO'], dd['BAN_DO_DIR'])
    src = root / BAN_DO_DGN_CU
    if _co_du_lieu(src):
        if _co_du_lieu(tm['DGN']):
            raise SystemExit(f'✗ Đích đã có dữ liệu, không gộp: {tm["DGN"]} (nguồn {src}). Dọn tay rồi chạy lại.')
        viec.append(('chuyen', src, tm['DGN'], _kich_thuoc(src), f'bộ bản đồ "{ma_bo}"'))
    bd = root / BAN_DO_JSON_CU
    if bd.exists():
        for f in sorted(bd.glob('*.json')):
            viec.append(('chuyen_file', f, tm['JSON'] / f.name, f.stat().st_size, 'JSON tờ bản đồ đã đọc'))
    for cu, ghi_chu in XOA:
        p = root / cu
        if p.exists():
            viec.append(('xoa', p, None, _kich_thuoc(p), ghi_chu))
    for cu in XOA_FILE_LE:
        p = root / cu
        if p.exists():
            viec.append(('xoa', p, None, p.stat().st_size, 'README của cấu trúc cũ'))
    if not dd['CAU_HINH_FILE'].exists() or config.chon_dia_ban(root) != dia_ban:
        viec.append(('tao', None, dd['CAU_HINH_FILE'], 0, f'dia_ban = {dia_ban}'))
    for khoa in ('INPUT_EXCEL', 'INPUT_HO_SO', 'INPUT_BAN_DO', 'INPUT_BIEU_MAU_DA_KY', 'BAN_DO_DIR', 'THEO_DOI_DIR', 'DOT_DIR',
                 'HE_THONG_LOG_UI', 'HE_THONG_TINH_TRANG'):
        if not dd[khoa].exists() and not any(v[2] == dd[khoa] for v in viec):
            viec.append(('tao', None, dd[khoa], 0, 'thư mục rỗng'))
    return viec


def thuc_hien(root, dia_ban, viec):
    """Thực hiện kế hoạch (đã kiểm trước ở ke_hoach): di chuyển, xóa, tạo; cuối cùng xóa thư mục cũ đã rỗng."""
    root = Path(root)
    dd = config.duong_dan(root, dia_ban)
    for loai, src, dst, _, _ in viec:
        if loai == 'chuyen':
            if dst.exists():
                dst.rmdir()                      # đích rỗng
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
        elif loai == 'chuyen_file':
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
    for loai, src, dst, _, _ in viec:
        if loai == 'xoa' and src.exists():
            if src.is_dir():
                shutil.rmtree(src)
            else:
                src.unlink()
    for loai, src, dst, _, ghi_chu in viec:
        if loai == 'tao':
            if dst == dd['CAU_HINH_FILE']:
                config.luu_dia_ban(dia_ban, root)
            else:
                dst.mkdir(parents=True, exist_ok=True)
    tinh, phuong = dia_ban.split('/')
    config.tao_dia_ban(tinh, phuong, root=root)      # README địa bàn + dau_vao/ đủ thư mục con
    for cu in XOA_NEU_RONG:
        p = root / cu
        if p.is_dir() and not any(p.iterdir()):
            p.rmdir()


# ---------------------------------------------------------------- bố cục phẳng → bộ bản đồ (một lần, mục Bộ bản đồ của trang Quản trị gọi lại hàm này)
def bo_ban_do_phang(dd):
    """Phát hiện dữ liệu bản đồ còn nằm phẳng (chưa chia bộ): → {'dgn': [...], 'json': [...], 'raw': Path|None, 'pid': Path|None}
    hoặc None nếu không có gì phẳng. dd = config.duong_dan(...) hoặc config hiện hành (dict có INPUT_BAN_DO, BAN_DO_DIR)."""
    inp, out = Path(dd['INPUT_BAN_DO']), Path(dd['BAN_DO_DIR'])
    dgn = sorted(inp.glob('*.dgn')) if inp.exists() else []
    js = sorted(p for p in out.glob('*.json') if p.name != config.BAN_DO_BO_FILE) if out.exists() else []
    raw = out / 'raw' if (out / 'raw').is_dir() else None
    pid = out / 'microstation.pid' if (out / 'microstation.pid').exists() else None
    if not (dgn or js or raw):
        return None
    return {'dgn': dgn, 'json': js, 'raw': raw, 'pid': pid}


def chuyen_bo_ban_do_phang(dd, ma_bo=None, ten_bo=None):
    """Chuyển bố cục phẳng vào bộ ma_bo (mặc định: tên thư mục xã của địa bàn — thư mục cha của BAN_DO_DIR, như
    config.bo_ban_do_mac_dinh; ten_bo = tên hiển thị, mặc định là mã): đổi chỗ file, không chép; ghi bo_ban_do.json nếu chưa có.
    → (số .dgn, số JSON) đã chuyển; (0, 0) nếu không có gì phẳng."""
    ma_bo = ma_bo or Path(dd['BAN_DO_DIR']).parent.name
    ph = bo_ban_do_phang(dd)
    if not ph:
        return 0, 0
    tm = config.thu_muc_bo_ban_do(ma_bo, dd['INPUT_BAN_DO'], dd['BAN_DO_DIR'])
    tm['DGN'].mkdir(parents=True, exist_ok=True)
    tm['JSON'].mkdir(parents=True, exist_ok=True)
    for f in ph['dgn']:
        shutil.move(str(f), str(tm['DGN'] / f.name))
    for f in ph['json']:
        shutil.move(str(f), str(tm['JSON'] / f.name))
    if ph['raw']:
        if tm['RAW'].exists():
            for f in ph['raw'].iterdir():
                shutil.move(str(f), str(tm['RAW'] / f.name))
            ph['raw'].rmdir()
        else:
            shutil.move(str(ph['raw']), str(tm['RAW']))
    if ph['pid']:
        shutil.move(str(ph['pid']), str(tm['JSON'] / ph['pid'].name))
    def sua(cfg):
        cfg['bo'].setdefault(ma_bo, {'ten': ma_bo, 'mau': config.BAN_DO_BO_MAU[0]})
        if ten_bo and cfg['bo'][ma_bo]['ten'] == ma_bo:      # bộ vừa suy từ thư mục có tờ (bo_ban_do_tu): tên còn là mã thư mục
            cfg['bo'][ma_bo]['ten'] = ten_bo
        if not cfg['chinh']:
            cfg['chinh'] = ma_bo
    config.sua_bo_ban_do(sua, dd['BAN_DO_DIR'])
    return len(ph['dgn']), len(ph['json'])


def bang(viec, root):
    root = Path(root)
    def rel(p):
        try:
            return str(Path(p).relative_to(root))
        except ValueError:
            return str(p)
    lines = []
    # nhiều file lẻ cùng thư mục nguồn/đích (JSON tờ bản đồ) gom thành một dòng
    nhom = {}
    for loai, src, dst, nbytes, ghi_chu in viec:
        if loai == 'chuyen_file' and ghi_chu:
            k = (src.parent, dst.parent, ghi_chu)
            nhom.setdefault(k, [0, 0])
            nhom[k][0] += 1
            nhom[k][1] += nbytes
    da_in = set()
    for loai, src, dst, nbytes, ghi_chu in viec:
        mb = f'{nbytes / 1e6:,.1f} MB' if nbytes else ''
        if loai == 'chuyen_file' and ghi_chu:
            k = (src.parent, dst.parent, ghi_chu)
            if k in da_in:
                continue
            da_in.add(k)
            n, tong = nhom[k]
            lines.append(f'   → GIỮ   {rel(src.parent)}\\*.json ({n} file, {tong / 1e6:,.1f} MB)  →  {rel(dst.parent)}\\  {ghi_chu}')
        elif loai in ('chuyen', 'chuyen_file'):
            lines.append(f'   → GIỮ   {rel(src)}  →  {rel(dst)}  {mb}  {ghi_chu}'.rstrip())
        elif loai == 'xoa':
            lines.append(f'   ✗ XÓA   {rel(src)}  {mb}  ({ghi_chu})')
        else:
            lines.append(f'   + TẠO   {rel(dst)}  {ghi_chu}')
    xoa = sum(n for l, _, _, n, _ in viec if l == 'xoa')
    lines.append(f'   Tổng xóa: {xoa / 1e6:,.1f} MB')
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description='Chuyển cây dữ liệu sang cấu trúc theo địa bàn và dọn dữ liệu dẫn xuất')
    ap.add_argument('--dia-ban', required=True, metavar='TINH/PHUONG', help='địa bàn nhận dữ liệu hiện có, ví dụ bac_ninh/viet_yen')
    ap.add_argument('--root', default=None, help='Thư mục dự án (mặc định: dự án chứa scripts/)')
    ap.add_argument('--xac-nhan', action='store_true', help='THỰC HIỆN (mặc định chỉ liệt kê)')
    ap.add_argument('--bo-ban-do', action='store_true',
                    help='chỉ chuyển dữ liệu bản đồ bố cục phẳng vào bộ mang tên xã của địa bàn (dau_vao/ban_do/<bộ>, ban_do/<bộ>)')
    a = ap.parse_args()
    root = Path(a.root).resolve() if a.root else config.PROJECT_ROOT
    if a.bo_ban_do:
        dd = config.duong_dan(root, a.dia_ban)
        ph = bo_ban_do_phang(dd)
        if not ph:
            print('✅ Không có dữ liệu bản đồ nằm phẳng (đã chia bộ)')
            return
        ma_bo, ten_bo = config.bo_ban_do_mac_dinh(a.dia_ban, root=root)
        print(f'Bố cục phẳng: {len(ph["dgn"])} file .dgn, {len(ph["json"])} JSON tờ' + (', raw/' if ph['raw'] else '')
              + f' → bộ "{ten_bo}" ({ma_bo})' + ('' if a.xac_nhan else '  (CHẠY THỬ — thêm --xac-nhan để thực hiện)'))
        if a.xac_nhan:
            n1, n2 = chuyen_bo_ban_do_phang(dd, ma_bo, ten_bo)
            print(f'✅ Đã chuyển {n1} .dgn, {n2} JSON; ghi {dd["BAN_DO_BO"]}')
        return
    viec = ke_hoach(root, a.dia_ban)
    print(f'Chuyển cấu trúc dữ liệu tại {root} → địa bàn {a.dia_ban}' + ('' if a.xac_nhan else '  (CHẠY THỬ — chưa làm gì)'))
    if not viec:
        print('✅ Không có gì để làm (đã ở cấu trúc mới)')
        return
    print(bang(viec, root))
    if not a.xac_nhan:
        print('\nThêm --xac-nhan để thực hiện. Việc XÓA không hoàn tác được.')
        return
    thuc_hien(root, a.dia_ban, viec)
    print(f'✅ Xong: {sum(1 for v in viec if v[0].startswith("chuyen"))} mục giữ, {sum(1 for v in viec if v[0] == "xoa")} mục xóa. '
          f'Địa bàn hiện hành: {config.chon_dia_ban(root)}')


if __name__ == '__main__':
    main()
