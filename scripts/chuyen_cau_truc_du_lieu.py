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
MOVE_DIRS = [
    ('data/input/excel', 'INPUT_EXCEL'),
    ('data/input/ho_so_quet', 'INPUT_HO_SO'),
    ('data/input/bieu_mau_da_ky', 'INPUT_BIEU_MAU_DA_KY'),
]
MOVE_FILES = [('data/input/README.md', 'INPUT_DIR')]           # README đi theo thư mục dau_vao
OLD_MAP_DGN = 'data/input/ban_do'                               # *.dgn → dau_vao/ban_do/<bộ mặc định>/
OLD_MAP_JSON = 'data/processed/ban_do'                          # <tờ>.json → ban_do/<bộ mặc định>/ (bỏ raw/)
DELETE = [
    ('data/processed/extracted', 'bản sao PDF của các phiên cũ'),
    ('data/processed/ban_do/raw', 'cache đọc DGN'),
    ('data/processed/phan_loai', 'kết quả Bước 1 cũ'),
    ('data/processed/ocr', 'kết quả OCR cũ'),
    ('data/processed/theo_doi', 'sổ theo dõi cũ — CÓ THỂ CÓ CỘT VÀNG NHẬP TAY'),
    ('data/output', 'báo cáo, biểu mẫu, log cũ'),
]
DELETE_IF_EMPTY = ['data/processed/ban_do', 'data/processed', 'data/input', 'data/output']
DELETE_STRAY_FILES = ['data/processed/README.md', 'data/processed/extracted/README.md', 'data/output/README.md']


def _size(p):
    p = Path(p)
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob('*') if f.is_file()) if p.exists() else 0


def _has_data(p):
    return p.exists() and any(p.iterdir())


def plan(root, locality):
    """Danh sách việc [(kind, source, destination, bytes, note)]: kind in move / move_file / delete / create. Không làm gì."""
    root = Path(root)
    paths = config.duong_dan(root, locality)
    jobs = []
    for old, key in MOVE_DIRS:
        src, dst = root / old, paths[key]
        if not _has_data(src):
            continue
        if _has_data(dst):
            raise SystemExit(f'✗ Đích đã có dữ liệu, không gộp: {dst} (nguồn {src}). Dọn tay rồi chạy lại.')
        jobs.append(('move', src, dst, _size(src), ''))
    for old, key in MOVE_FILES:
        src = root / old
        if src.exists():
            jobs.append(('move_file', src, paths[key] / src.name, src.stat().st_size, ''))
    set_id = config.bo_ban_do_mac_dinh(locality, root=root)[0]
    set_dirs = config.thu_muc_bo_ban_do(set_id, paths['INPUT_BAN_DO'], paths['BAN_DO_DIR'])
    src = root / OLD_MAP_DGN
    if _has_data(src):
        if _has_data(set_dirs['DGN']):
            raise SystemExit(f'✗ Đích đã có dữ liệu, không gộp: {set_dirs["DGN"]} (nguồn {src}). Dọn tay rồi chạy lại.')
        jobs.append(('move', src, set_dirs['DGN'], _size(src), f'bộ bản đồ "{set_id}"'))
    json_dir = root / OLD_MAP_JSON
    if json_dir.exists():
        for f in sorted(json_dir.glob('*.json')):
            jobs.append(('move_file', f, set_dirs['JSON'] / f.name, f.stat().st_size, 'JSON tờ bản đồ đã đọc'))
    for old, note in DELETE:
        p = root / old
        if p.exists():
            jobs.append(('delete', p, None, _size(p), note))
    for old in DELETE_STRAY_FILES:
        p = root / old
        if p.exists():
            jobs.append(('delete', p, None, p.stat().st_size, 'README của cấu trúc cũ'))
    if not paths['CAU_HINH_FILE'].exists() or config.chon_dia_ban(root) != locality:
        jobs.append(('create', None, paths['CAU_HINH_FILE'], 0, f'dia_ban = {locality}'))
    for key in ('INPUT_EXCEL', 'INPUT_HO_SO', 'INPUT_BAN_DO', 'INPUT_BIEU_MAU_DA_KY', 'BAN_DO_DIR', 'THEO_DOI_DIR', 'DOT_DIR',
                 'HE_THONG_LOG_UI', 'HE_THONG_TINH_TRANG'):
        if not paths[key].exists() and not any(v[2] == paths[key] for v in jobs):
            jobs.append(('create', None, paths[key], 0, 'thư mục rỗng'))
    return jobs


def execute(root, locality, jobs):
    """Thực hiện kế hoạch (đã kiểm trước ở plan): di chuyển, xóa, tạo; cuối cùng xóa thư mục cũ đã rỗng."""
    root = Path(root)
    paths = config.duong_dan(root, locality)
    for kind, src, dst, _, _ in jobs:
        if kind == 'move':
            if dst.exists():
                dst.rmdir()                      # đích rỗng
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
        elif kind == 'move_file':
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
    for kind, src, dst, _, _ in jobs:
        if kind == 'delete' and src.exists():
            if src.is_dir():
                shutil.rmtree(src)
            else:
                src.unlink()
    for kind, src, dst, _, note in jobs:
        if kind == 'create':
            if dst == paths['CAU_HINH_FILE']:
                config.luu_dia_ban(locality, root)
            else:
                dst.mkdir(parents=True, exist_ok=True)
    province, ward = locality.split('/')
    config.tao_dia_ban(province, ward, root=root)      # README địa bàn + dau_vao/ đủ thư mục con
    for old in DELETE_IF_EMPTY:
        p = root / old
        if p.is_dir() and not any(p.iterdir()):
            p.rmdir()


# ---------------------------------------------------------------- bố cục phẳng → bộ bản đồ (một lần, mục Bộ bản đồ của trang Quản trị gọi lại hàm này)
def flat_map_layout(paths):
    """Phát hiện dữ liệu bản đồ còn nằm phẳng (chưa chia bộ): → {'dgn': [...], 'json': [...], 'raw': Path|None, 'pid': Path|None}
    hoặc None nếu không có gì phẳng. dd = config.duong_dan(...) hoặc config hiện hành (dict có INPUT_BAN_DO, BAN_DO_DIR)."""
    inp, out = Path(paths['INPUT_BAN_DO']), Path(paths['BAN_DO_DIR'])
    dgn = sorted(inp.glob('*.dgn')) if inp.exists() else []
    js = sorted(p for p in out.glob('*.json') if p.name != config.BAN_DO_BO_FILE) if out.exists() else []
    raw = out / 'raw' if (out / 'raw').is_dir() else None
    pid = out / 'microstation.pid' if (out / 'microstation.pid').exists() else None
    if not (dgn or js or raw):
        return None
    return {'dgn': dgn, 'json': js, 'raw': raw, 'pid': pid}


def move_flat_map_layout(paths, set_id=None, set_name=None):
    """Chuyển bố cục phẳng vào bộ ma_bo (mặc định: tên thư mục xã của địa bàn — thư mục cha của BAN_DO_DIR, như
    config.bo_ban_do_mac_dinh; ten_bo = tên hiển thị, mặc định là mã): đổi chỗ file, không chép; ghi bo_ban_do.json nếu chưa có.
    → (số .dgn, số JSON) đã chuyển; (0, 0) nếu không có gì phẳng."""
    set_id = set_id or Path(paths['BAN_DO_DIR']).parent.name
    flat = flat_map_layout(paths)
    if not flat:
        return 0, 0
    set_dirs = config.thu_muc_bo_ban_do(set_id, paths['INPUT_BAN_DO'], paths['BAN_DO_DIR'])
    set_dirs['DGN'].mkdir(parents=True, exist_ok=True)
    set_dirs['JSON'].mkdir(parents=True, exist_ok=True)
    for f in flat['dgn']:
        shutil.move(str(f), str(set_dirs['DGN'] / f.name))
    for f in flat['json']:
        shutil.move(str(f), str(set_dirs['JSON'] / f.name))
    if flat['raw']:
        if set_dirs['RAW'].exists():
            for f in flat['raw'].iterdir():
                shutil.move(str(f), str(set_dirs['RAW'] / f.name))
            flat['raw'].rmdir()
        else:
            shutil.move(str(flat['raw']), str(set_dirs['RAW']))
    if flat['pid']:
        shutil.move(str(flat['pid']), str(set_dirs['JSON'] / flat['pid'].name))
    def edit(cfg):
        cfg['bo'].setdefault(set_id, {'ten': set_id, 'mau': config.BAN_DO_BO_MAU[0]})
        if set_name and cfg['bo'][set_id]['ten'] == set_id:      # bộ vừa suy từ thư mục có tờ (bo_ban_do_tu): tên còn là mã thư mục
            cfg['bo'][set_id]['ten'] = set_name
        if not cfg['chinh']:
            cfg['chinh'] = set_id
    config.sua_bo_ban_do(edit, paths['BAN_DO_DIR'])
    return len(flat['dgn']), len(flat['json'])


def render_table(jobs, root):
    root = Path(root)
    def rel(p):
        try:
            return str(Path(p).relative_to(root))
        except ValueError:
            return str(p)
    lines = []
    # nhiều file lẻ cùng thư mục nguồn/đích (JSON tờ bản đồ) gom thành một dòng
    groups = {}
    for kind, src, dst, nbytes, note in jobs:
        if kind == 'move_file' and note:
            k = (src.parent, dst.parent, note)
            groups.setdefault(k, [0, 0])
            groups[k][0] += 1
            groups[k][1] += nbytes
    printed = set()
    for kind, src, dst, nbytes, note in jobs:
        mb = f'{nbytes / 1e6:,.1f} MB' if nbytes else ''
        if kind == 'move_file' and note:
            k = (src.parent, dst.parent, note)
            if k in printed:
                continue
            printed.add(k)
            n, total = groups[k]
            lines.append(f'   → GIỮ   {rel(src.parent)}\\*.json ({n} file, {total / 1e6:,.1f} MB)  →  {rel(dst.parent)}\\  {note}')
        elif kind in ('move', 'move_file'):
            lines.append(f'   → GIỮ   {rel(src)}  →  {rel(dst)}  {mb}  {note}'.rstrip())
        elif kind == 'delete':
            lines.append(f'   ✗ XÓA   {rel(src)}  {mb}  ({note})')
        else:
            lines.append(f'   + TẠO   {rel(dst)}  {note}')
    delete_bytes = sum(n for l, _, _, n, _ in jobs if l == 'delete')
    lines.append(f'   Tổng xóa: {delete_bytes / 1e6:,.1f} MB')
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description='Chuyển cây dữ liệu sang cấu trúc theo địa bàn và dọn dữ liệu dẫn xuất')
    parser.add_argument('--dia-ban', dest='locality', required=True, metavar='TINH/PHUONG', help='địa bàn nhận dữ liệu hiện có, ví dụ bac_ninh/viet_yen')
    parser.add_argument('--root', default=None, help='Thư mục dự án (mặc định: dự án chứa scripts/)')
    parser.add_argument('--xac-nhan', dest='confirm', action='store_true', help='THỰC HIỆN (mặc định chỉ liệt kê)')
    parser.add_argument('--bo-ban-do', dest='map_set', action='store_true',
                    help='chỉ chuyển dữ liệu bản đồ bố cục phẳng vào bộ mang tên xã của địa bàn (dau_vao/ban_do/<bộ>, ban_do/<bộ>)')
    args = parser.parse_args()
    root = Path(args.root).resolve() if args.root else config.PROJECT_ROOT
    if args.map_set:
        paths = config.duong_dan(root, args.locality)
        flat = flat_map_layout(paths)
        if not flat:
            print('✅ Không có dữ liệu bản đồ nằm phẳng (đã chia bộ)')
            return
        set_id, set_name = config.bo_ban_do_mac_dinh(args.locality, root=root)
        print(f'Bố cục phẳng: {len(flat["dgn"])} file .dgn, {len(flat["json"])} JSON tờ' + (', raw/' if flat['raw'] else '')
              + f' → bộ "{set_name}" ({set_id})' + ('' if args.confirm else '  (CHẠY THỬ — thêm --xac-nhan để thực hiện)'))
        if args.confirm:
            n1, n2 = move_flat_map_layout(paths, set_id, set_name)
            print(f'✅ Đã chuyển {n1} .dgn, {n2} JSON; ghi {paths["BAN_DO_BO"]}')
        return
    jobs = plan(root, args.locality)
    print(f'Chuyển cấu trúc dữ liệu tại {root} → địa bàn {args.locality}' + ('' if args.confirm else '  (CHẠY THỬ — chưa làm gì)'))
    if not jobs:
        print('✅ Không có gì để làm (đã ở cấu trúc mới)')
        return
    print(render_table(jobs, root))
    if not args.confirm:
        print('\nThêm --xac-nhan để thực hiện. Việc XÓA không hoàn tác được.')
        return
    execute(root, args.locality, jobs)
    print(f'✅ Xong: {sum(1 for v in jobs if v[0].startswith('move'))} mục giữ, {sum(1 for v in jobs if v[0] == "delete")} mục xóa. '
          f'Địa bàn hiện hành: {config.chon_dia_ban(root)}')


if __name__ == '__main__':
    main()
