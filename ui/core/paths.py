"""
Đường dẫn và tiện ích liệt kê dữ liệu cho giao diện: đưa scripts/ vào sys.path, nạp config,
nạp script có tên bắt đầu bằng số, liệt kê file đầu vào / đợt đã có của ĐỊA BÀN đang chọn (config.DIA_BAN).
Chưa chọn địa bàn thì mọi hàm liệt kê trả về rỗng (app.py chặn trước khi vào trang).
Chế độ kho Drive (KHO_BACKEND=drive): Excel TDP, hồ sơ của đơn vị OCR, đợt, bảng rà soát đọc từ kho (core/kho_ui.py) — đường dẫn
"ảo" trong cây data/ để commands.build_argv đổi thành kho:<đường dẫn trong địa bàn>.
"""

import glob
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import config  # noqa: E402

PYTHON = os.environ.get('GTDD_PYTHON') or sys.executable      # Python chạy script (cho phép venv riêng cho UI)

def load_script(name):
    """Nạp script scripts/<name> theo tên module (tên bắt đầu bằng số nên không viết `import` thường được); sys.modules
    giữ cache và core/nap_lai thấy file đổi mà nạp lại. Theo tên chứ không theo đường dẫn: bản đóng gói chỉ còn file vỏ
    .py, mã nằm trong module đã biên dịch (dong_goi/)."""
    return importlib.import_module(Path(name).stem)


def co_dia_ban():
    return bool(config.DIA_BAN)


def ten_hien_dia_ban():
    """Tên hiện của địa bàn đang làm: 'Tỉnh › Phường' có dấu như ô Địa bàn ở thanh bên (config.ten_co_dau: tên đã nhớ, không có thì
    bảng tên chuẩn); cả tỉnh lẫn phường đều không biết tên có dấu thì mã thư mục."""
    ten = config.ten_co_dau(config.DIA_BAN, root=config.DATA_ROOT)
    return config.DIA_BAN if '/'.join(ten) == config.DIA_BAN else ' › '.join(ten)


def tren_kho():
    """Chế độ kho Drive: các danh sách dưới đọc từ kho thay cho data/ trên máy."""
    from core import kho_ui
    return kho_ui.tren_kho()


def la_thu_muc(p):
    """p (từ các danh sách dưới) là thư mục — trên kho xét theo tên vì đường dẫn ảo không có trên máy."""
    if tren_kho():
        from core import kho_ui
        return kho_ui.la_thu_muc(p)
    return Path(p).is_dir()


def thu_muc_dot(ma_dot):
    return config.thu_muc_dot(ma_dot)


def list_raw_excel():
    if tren_kho():
        from core import kho_ui
        return kho_ui.ds_excel()
    d = config.INPUT_EXCEL
    return sorted(p for p in d.glob('*.xls*')) if d and d.exists() else []


def tdp_cua_dot(td):
    """(TDP, suy_tu_ten_file) của một đợt: khóa 'tdp' trong phan_loai.json (Bước 1 ghi); đợt cũ chưa có khóa thì suy từ tên
    file --moi đã đọc. Không có Bước 1 → ('', False)."""
    try:
        log = json.loads((td['PHAN_LOAI'] / 'phan_loai.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return '', False
    return tdp_tu_log(log)


def tdp_tu_log(log):
    """(TDP, suy_tu_ten_file) từ nội dung phan_loai.json (đọc trên máy hoặc từ kho). TDP về NFC, gộp khoảng trắng như Bước 1 ghi từ
    28/10/2026 — log cũ ghi tên gõ dấu tổ hợp từng làm ô Tổ dân phố ở thanh bên rerun mãi."""
    if log.get('tdp'):
        return ' '.join(config.nfc(log['tdp']).split()), False
    files = log.get('doc_file') or []
    return (config.tdp_tu_ten_file(files[0].get('file', '')) if files else ''), True


def list_dot():
    """Mọi đợt của địa bàn: [(mã đợt, {'phan_loai': bool, 'ocr': bool, 'ocr_xong': bool, 'tdp': str, 'tdp_suy': bool,
    'moc_gd1': float})], thư mục mới sửa trước. 'moc_gd1' = mtime của PHAN_LOAI_DAT.xlsx (lúc chạy Bước 1), 0 nếu chưa có —
    dùng để chọn đợt Bước 1 mới nhất của một TDP (mtime thư mục đợt đổi cả khi lưu rà soát / chạy Bước 4-5 nên không dùng được)."""
    if tren_kho():
        from core import kho_ui
        return kho_ui.ds_phien() if config.DIA_BAN else []
    d = config.DOT_DIR
    if not d or not d.exists():
        return []
    out = []
    for p in d.iterdir():
        if not p.is_dir():
            continue
        td = config.thu_muc_dot(p.name, d)
        tdp, suy = tdp_cua_dot(td)
        f_gd1 = td['PHAN_LOAI'] / config.PHAN_LOAI_FILE
        out.append((p.name, {'phan_loai': f_gd1.exists(), 'moc_gd1': f_gd1.stat().st_mtime if f_gd1.exists() else 0.0,
                             'ocr': td['MANIFEST'].exists() or td['HO_SO'].exists(),
                             'ocr_xong': td['TONG_KET'].exists(), 'tdp': tdp, 'tdp_suy': suy}))
    return sorted(out, key=lambda t: (d / t[0]).stat().st_mtime, reverse=True)


def list_tdp(ca_chua_gan=False):
    """{TDP: [mã đợt có Bước 1, Bước 1 chạy gần nhất trước]} của địa bàn — TDP là phạm vi làm việc (profile).
    Gom theo config.chuan_tdp (không phân biệt hoa/thường, NFC), tên hiển thị lấy của đợt mới nhất.
    ca_chua_gan=True: thêm khóa '' cho đợt có Bước 1 nhưng chưa gắn TDP."""
    out, ten = {}, {}
    for m, i in sorted(list_dot(), key=lambda t: t[1]['moc_gd1'], reverse=True):
        if not i['phan_loai'] or not (i['tdp'] or ca_chua_gan):
            continue
        k = config.chuan_tdp(i['tdp'])
        ten.setdefault(k, i['tdp'])
        out.setdefault(ten[k], []).append(m)
    return out


def tdp_hien():
    """TDP đang chọn ở thanh bên ('' = cả xã)."""
    return config.chon_tdp(config.DIA_BAN) if config.DIA_BAN else ''


def list_thon():
    """Danh sách thôn / TDP của địa bàn trong thon.json (config.doc_thon — đơn vị OCR, người dùng chốt 02/11/2026); rỗng khi chưa có
    file (ô Thôn / TDP ở thanh bên khi đó lấy theo phiên Bước 1 như cũ). Chế độ kho cũng đọc bản trên máy."""
    return config.doc_thon() if config.DIA_BAN else []


def so_ho_so_thon(ten):
    """Số hồ sơ (thư mục <Mã>/) đã có trong dau_vao/ho_so_quet/<thôn>/ — cột Hồ sơ của hộp sửa danh sách thôn; tên sai / chưa có → 0."""
    if not config.DIA_BAN or config.loi_don_vi(ten):
        return 0
    d = config.thu_muc_nguon_ocr(ten)
    return sum(1 for p in d.iterdir() if p.is_dir()) if d.is_dir() else 0


def goi_y_thon():
    """Tên gợi ý cho hộp sửa danh sách thôn (05/11/2026): thư mục con của dau_vao/ho_so_quet/ đã chứa thư mục hồ sơ (chia thôn bằng
    Explorer) và TDP của các phiên Bước 1 — bỏ tên đã có trong thon.json, tên trùng thư mục phường/xã (thư mục cả xã), thư mục bắt
    đầu bằng '_' (_cu_…) và tên không dùng được làm đơn vị OCR."""
    if not config.DIA_BAN:
        return []
    base, xa = config.INPUT_HO_SO, config.DIA_BAN.split('/')[-1]
    ten = [p.name for p in sorted(base.iterdir()) if p.is_dir() and not p.name.startswith('_')
           and any(c.is_dir() for c in p.iterdir())] if base.is_dir() else []
    da, out = {config.chuan_tdp(t) for t in list_thon()}, []
    for t in ten + list(list_tdp()):
        t = config.ten_don_vi(t)
        if t and not config.loi_don_vi(t) and config.chuan_hoa_ten(t) != xa and config.chuan_tdp(t) not in da:
            da.add(config.chuan_tdp(t))
            out.append(t)
    return out


def tdp_loc():
    """TDP dùng để LỌC THỬA ở các trang Excel (Bản đồ…): TDP đang chọn nếu nó có phiên Bước 1 riêng (list_tdp), không thì '' = cả xã —
    thôn của thon.json chỉ là đơn vị OCR, Bước 1 có thể chạy một lần cho cả xã (Cẩm Lý)."""
    tdp = tdp_hien()
    return tdp if tdp and config.chuan_tdp(tdp) in {config.chuan_tdp(t) for t in list_tdp()} else ''


def list_runs():
    """Mã đợt đã có kết quả Bước 1 (PHAN_LOAI_DAT.xlsx), mới nhất trước."""
    return [m for m, i in list_dot() if i['phan_loai']]


def list_batches():
    """Mã đợt đã chạy Bước 4; kèm cờ hoàn tất (có tong_ket.json). Mới nhất trước."""
    return [(m, i['ocr_xong']) for m, i in list_dot() if i['ocr']]


def list_ra_soat(ma_dot):
    """Các bảng rà soát của một đợt, mới nhất trước (ra_soat.xlsx và ra_soat_moi_*.xlsx)."""
    if not co_dia_ban():
        return []
    if tren_kho():                                # trên kho: tên bảng (Bước 5 --ra-soat <tên bảng>)
        from core import kho_ui
        return kho_ui.ds_ra_soat(ma_dot)
    d = config.thu_muc_dot(ma_dot)['DOT']
    return sorted(d.glob('ra_soat*.xlsx'), key=lambda p: p.stat().st_mtime, reverse=True) if d.exists() else []


def don_vi_ocr():
    """Đơn vị OCR của luồng hồ sơ quét (người dùng chốt 29/10/2026, theo thôn 02/11/2026): thôn / TDP đang chọn ở ô "Thôn / TDP" của thanh bên; "(cả
    xã)" → TDP trùng tên thư mục phường nếu có, không thì tên thư mục phường (config.don_vi_ocr — cùng một tên trên mọi máy). Chưa
    kiểm tên dùng được không — bên gọi xét config.loi_don_vi."""
    tdp = tdp_hien()
    return config.don_vi_ocr(tdp, tdp_ds=() if tdp else list(list_tdp()))


def don_vi_trung_phien(don_vi):
    """Đơn vị khác (tổ trong list_tdp và đơn vị của "(cả xã)") ra CÙNG mã phiên ocr_<…> với don_vi — tên chỉ khác dấu / ký tự ('Xuân
    Đông' và 'Xuân Động'): hai thư mục nguồn, một phiên; Bước 4 dừng khi phiên đã là của đơn vị kia (config.don_vi_khac_cua_phien).
    → [tên] (rỗng khi không trùng)."""
    ds = list(dict.fromkeys([*list_thon(), *list_tdp()]))
    phien = config.phien_ocr_cua(don_vi)
    ten = [*ds, config.don_vi_ocr('', tdp_ds=ds)]
    return [x for x in dict.fromkeys(config.ten_don_vi(t) for t in ten)
            if not config.loi_don_vi(x) and config.chuan_tdp(x) != config.chuan_tdp(don_vi) and config.phien_ocr_cua(x) == phien]


def tinh_trang_ddk(don_vi):
    """Hồ sơ đơn ĐKĐĐ chưa có GCN trong dau_vao/bieu_mau_da_ky/<đơn vị>/ (config.tinh_trang_ddk); chế độ kho → None (chưa hỗ trợ)."""
    if tren_kho():
        return None
    return config.tinh_trang_ddk(don_vi)


def tinh_trang_don_vi(don_vi):
    """Hồ sơ trong dau_vao/ho_so_quet/<đơn vị>/ và phần chưa OCR (config.tinh_trang_don_vi: 'ho_so', 'sai', 'zip', 'da_ocr',
    'chua_ocr', 'chua_xong', 'thay', 'phien'…). Chế độ kho: đọc trên kho (kho_ui.tinh_trang_don_vi — nhớ 60 giây; lỗi kho → None)."""
    if tren_kho():
        from core import kho_ui
        return kho_ui.tinh_trang_don_vi(don_vi)
    return config.tinh_trang_don_vi(don_vi)


def bo_ban_do():
    """Cấu hình bộ bản đồ của địa bàn: {'chinh': mã, 'bo': {mã: {'ten', 'mau'}}} (config.doc_bo_ban_do; chế độ kho: ban_do/ trên kho);
    chưa chọn địa bàn → rỗng."""
    if not co_dia_ban():
        return {'chinh': None, 'bo': {}}
    if tren_kho():
        from core import kho_ui
        return kho_ui.ban_do_kho()[0]
    return config.doc_bo_ban_do()


def _bo(ma_bo):
    return ma_bo or bo_ban_do()['chinh']


def sap_xep_to(cac_to):
    return sorted(cac_to, key=lambda s: (not str(s).isdigit(), int(s) if str(s).isdigit() else str(s)))


def list_ban_do(ma_bo=None):
    """Số tờ đã đọc của một bộ bản đồ (mặc định bộ chính), tăng dần theo số (chế độ kho: tờ trên kho)."""
    ma_bo = _bo(ma_bo)
    if not co_dia_ban() or not ma_bo:
        return []
    if tren_kho():
        from core import kho_ui
        return kho_ui.ds_to(ma_bo)
    d = config.thu_muc_bo_ban_do(ma_bo)['JSON']
    return sap_xep_to(p.stem for p in d.glob('*.json')) if d.exists() else []


def list_to_dia_ban():
    """Mọi số tờ đã đọc của địa bàn, gộp các bộ bản đồ (list_ban_do từng bộ), tăng dần theo số — danh sách chọn của cột Tờ bản đồ
    trong hộp sửa danh sách thôn (09/11/2026); chưa đọc bộ nào → []."""
    return sap_xep_to({t for m in bo_ban_do()['bo'] for t in list_ban_do(m)})


def thu_muc_ho_so(ma, phien=''):
    """Thư mục hồ sơ dot/<phiên>/ho_so/<Mã>/ trên máy (PDF + JSON — cột Mở hồ sơ trang Sổ theo dõi, 09/11/2026): phiên = cột Phiên của sổ;
    không có / không đúng (mã gõ tay) thì tìm trong mọi phiên của địa bàn. → Path hoặc None."""
    from ocr import ingest
    ten = ingest.ten_thu_muc_ho_so(' '.join(str(ma or '').split()))
    if not ten or not config.DOT_DIR:
        return None
    cac = []
    if phien and not config.loi_ma_phien(phien):
        cac.append(config.thu_muc_dot(phien)['HO_SO'] / ten)
    cac += sorted(Path(config.DOT_DIR).glob(f'*/ho_so/{glob.escape(ten)}')) if Path(config.DOT_DIR).is_dir() else []
    return next((p for p in cac if p.is_dir()), None)


def mo_thu_muc(p):
    """Mở thư mục trong trình quản lý file của máy (Explorer / Finder)."""
    lenh = {'win32': 'explorer', 'darwin': 'open'}.get(sys.platform, 'xdg-open')
    subprocess.Popen([lenh, str(p)])


_MA_CHON_THU_MUC = ('import sys, tkinter, tkinter.filedialog as fd\n'
                    'goc = tkinter.Tk()\n'
                    'goc.withdraw()\n'
                    'goc.attributes("-topmost", True)\n'
                    'p = fd.askdirectory(parent=goc, title=sys.argv[1], initialdir=sys.argv[2] or None, mustexist=True)\n'
                    'sys.stdout.buffer.write(str(p or "").encode("utf-8"))\n')


def chon_thu_muc(tieu_de, bat_dau=''):
    """Hộp chọn thư mục của hệ điều hành, mở trên chính máy này (giao diện chỉ nghe 127.0.0.1 nên người dùng ngồi tại máy) → đường dẫn đã
    chọn, '' khi bấm Hủy, None khi máy không mở được hộp thoại (Python thiếu tkinter, tiến trình con lỗi). tkinter chạy ở TIẾN TRÌNH CON:
    Tk phải ở luồng chính, luồng trang Streamlit gọi thẳng thì treo; tham số và kết quả đi bằng UTF-8 nên thư mục tên tiếng Việt giữ
    nguyên. Chờ tới khi người dùng đóng hộp thoại (tối đa 15 phút)."""
    try:
        kq = subprocess.run([PYTHON, '-X', 'utf8', '-c', _MA_CHON_THU_MUC, tieu_de, str(bat_dau or '')], capture_output=True, timeout=900,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.SubprocessError):
        return None
    if kq.returncode != 0:
        return None
    p = kq.stdout.decode('utf-8', 'replace').strip()
    return os.path.normpath(p) if p else ''


def tracker_path():
    return config.THEO_DOI_PATH


def rel(p):
    """Đường dẫn tương đối thư mục dự án để hiển thị."""
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


_PHIEN_BAN = None


def phien_ban_ma():
    """'<commit ngắn> <ngày commit>' của mã đang chạy (git log -1 trong thư mục dự án). Không có git hoặc không phải kho git
    (bản đóng gói của dong_goi/) thì lấy dòng "Mã nguồn: …" của PHIEN_BAN.txt; không có cả hai → ''.
    Hiện ở cuối thanh bên để biết giao diện đang chạy bản nào (26/10/2026: sửa xong mà máy vận hành vẫn chạy bản cũ, nhìn log không
    phân biệt được). Tính một lần mỗi tiến trình; sửa code rồi F5 thì core/nap_lai nạp lại module này nên giá trị cũng mới."""
    global _PHIEN_BAN
    if _PHIEN_BAN is None:
        try:
            r = subprocess.run(['git', '-C', str(ROOT), 'log', '-1', '--format=%h %cd', '--date=short'],
                               capture_output=True, text=True, timeout=5)
            _PHIEN_BAN = r.stdout.strip() if r.returncode == 0 else ''
        except (OSError, subprocess.SubprocessError):
            _PHIEN_BAN = ''
        if not _PHIEN_BAN:
            try:
                dong = (ROOT / 'PHIEN_BAN.txt').read_text(encoding='utf-8').splitlines()
            except OSError:
                dong = []
            _PHIEN_BAN = next((d.split(':', 1)[1].strip() for d in dong if d.startswith('Mã nguồn:')), '')
    return _PHIEN_BAN
