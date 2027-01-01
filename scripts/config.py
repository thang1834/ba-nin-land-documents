"""
Đường dẫn và hằng số dùng chung cho toàn bộ script.

Mọi đường dẫn tính từ thư mục gốc dự án (thư mục chứa README.md), không phụ thuộc
thư mục làm việc khi chạy. Input/template/batch luôn được chỉ định rõ qua tham số
dòng lệnh; file ở đây chỉ là giá trị mặc định.
"""

import hashlib
import json
import os
import re
import threading
from pathlib import Path

import loi_rust

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Khóa API lưu lâu dài trên máy này: .secrets/khoa_api.env (mỗi dòng TEN=giá_trị; .gitignore đã loại thư mục này).
# Biến môi trường đã đặt sẵn được ưu tiên; file chỉ bổ sung biến còn thiếu. File do người quản trị tạo tay (giao diện không có ô nhập khóa, bỏ 23/10/2026).
SECRETS_FILE = PROJECT_ROOT / '.secrets' / 'khoa_api.env'


def load_local_secrets(path=SECRETS_FILE):
    """Nạp TEN=giá_trị từ file vào os.environ (không ghi đè biến đã có). Trả về danh sách tên đã nạp."""
    loaded = []
    try:
        lines = Path(path).read_text(encoding='utf-8').splitlines()
    except OSError:
        return loaded
    for line in lines:
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        name, value = line.split('=', 1)
        name, value = name.strip(), value.strip().strip('"').strip("'")
        if name and value and not os.environ.get(name):
            os.environ[name] = value
            loaded.append(name)
    return loaded


load_local_secrets()

# Cây dữ liệu (chốt 24/10/2026): tổ chức theo ĐỊA BÀN (tỉnh/phường) và ĐỢT, mỗi hồ sơ một thư mục.
#   data/cau_hinh.json              {"dia_ban": "bac_ninh/viet_yen"} — địa bàn đang làm (giao diện có ô chọn; script có --dia-ban)
#   data/templates/                 cố định theo kho mã: word/, excel/, reference/ (bảng tra TDP ↔ phường, mã ĐVHC)
#   data/chuan/                     bộ chuẩn chấm OCR (có dữ liệu cá nhân, không đưa lên kho mã)
#   data/<tinh>/<phuong>/           một địa bàn (tên KHÔNG dấu, chữ thường, gạch dưới — MicroStation không nhận đường dẫn có dấu)
#     dau_vao/                      thứ duy nhất người dùng tự đặt vào: excel/, ho_so_quet/<đơn vị>/<Mã>/, ban_do/*.dgn, bieu_mau_da_ky/
#     ban_do/                       <tờ>.json xuất từ DGN (+ raw/ cache) — dùng chung mọi đợt
#     theo_doi/                     THEO_DOI_GCN.xlsx (Bước 2, nhập tay) + sao_luu/
#     dot/<mã đợt>/                 MỌI thứ của một đợt: phan_loai/, bieu_mau/, ho_so/<Mã>/ (PDF + ảnh trang + JSON),
#                                   manifest.json, total_result.json, Rà soát <thôn>.xlsx (cũ: ra_soat.xlsx), bao_cao/, evaluate/, log/
#   data/_he_thong/                 log_giao_dien/, tinh_trang/, ban_do/ (pid xuất ngầm) — không theo địa bàn
# Cấu trúc cũ (input/processed/output) chuyển một lần bằng scripts/chuyen_cau_truc_du_lieu.py.
TRACKING_FILE = 'THEO_DOI_GCN.xlsx'
CLASSIFICATION_FILE = 'PHAN_LOAI_DAT.xlsx'
CLASSIFICATION_BY_VILLAGE = 'theo_thon'                 # phan_loai/theo_thon/<thôn> phân loại đất.xlsx — Bước 1 --tach-theo-thon (12/11/2026)
CLASSIFICATION_BY_OLD_VILLAGE = 'theo_thon_cu'           # phan_loai/theo_thon_cu/<thôn cũ> phân loại đất.xlsx — Bước 1 --tach-theo-thon-cu (13/11/2026)
MAP_JOURNAL_FILE = 'nhat_ky_quy_chu.xlsx'     # quy chủ trên bản đồ, chế độ máy: sửa gì, ở đâu (scripts/quy_chu.py)
DAILY_REPORT_FILE = 'BAO_CAO_CONG_VIEC.xlsx'      # báo cáo công việc hằng ngày theo mẫu 12/11/2026 (scripts/bao_cao_ngay.py)
VILLAGE_FILE = 'thon.json'                           # danh sách thôn / TDP của địa bàn — đơn vị OCR (read_villages / save_villages)
LOCALITY_FILE = 'dia_ban.json'                     # thuộc tính địa bàn người dùng tự khai: {"ma_xa": "07519"} (read_commune_code / save_commune_code)
MAP_SET_FILE = 'bo_ban_do.json'            # ban_do/: {"chinh": mã bộ, "bo": {mã: {"ten", "mau"[, "xa_cu"]}}} — các BỘ bản đồ (mỗi xã cũ một bộ: Cẩm Lý, Vũ Xá, Đan Hội-Ở…)

# Quy đổi tờ ghi trên GCN (T) → tờ bản đồ địa chính hiện hành (V) theo địa bàn — validate.sheet_parcel_bddc. Người dùng chốt 02/11/2026:
# "tờ < 55 cộng 100" (chốt 23/10/2026) chỉ đúng với Việt Yên; Cẩm Lý theo bảng "Quy đổi tờ bản đồ" của xã (tờ 1–129 Cẩm Lý cũ giữ số,
# 130–176 = Vũ Xá cũ 1–47, 177–250 = Đan Hội cũ 1–74). "xa_cu": chọn mục theo tên xã cũ trong địa chỉ thửa trên GCN; tờ ngoài khoảng của
# xã cũ → giữ nguyên. W luôn = U (cachnhap 05/11/2026); "to_doi_thua" (tờ đã đánh lại số thửa) chỉ còn để tham khảo. Địa bàn không có ở
# đây → V để trống.
SHEET_CONVERSION = {
    'bac_ninh/viet_yen': {'mac_dinh': [{'to_tu': 1, 'to_den': 54, 'cong': 100}, {'to_tu': 55, 'to_den': 9999, 'cong': 0}]},
    # xa_moi: tên xã mới (trùng tên xã cũ Cẩm Lý); thon_xa_cu: thôn mới → xã cũ mặc định khi quy đổi tờ cho phiên của thôn đó
    # (validate.choose_old_commune; người dùng chốt 06/11/2026: hồ sơ An Đức — thôn Triệu, Bưởi cũ — đều thuộc Đan Hội cũ)
    'bac_ninh/cam_ly': {'xa_moi': 'Cẩm Lý', 'thon_xa_cu': {'An Đức': 'Đan Hội'}, 'xa_cu': [
        {'ten': 'Cẩm Lý', 'to_tu': 1, 'to_den': 250, 'cong': 0},   # 1–129 số cũ = số mới; GCN cấp sau sáp nhập ghi "xã Cẩm Lý" + tờ mới 1–250
        {'ten': 'Vũ Xá', 'to_tu': 1, 'to_den': 47, 'cong': 129, 'to_doi_thua': [*range(130, 139), 147]},
        {'ten': 'Đan Hội', 'to_tu': 1, 'to_den': 74, 'cong': 176, 'to_doi_thua': [226, 227, 228, 230, 231, 232, 234]},
    ]},
}
# Địa chỉ 2 cấp theo địa bàn (cachnhap.txt 05/11/2026) — ocr/dia_chi.two_levels / ma_xa: cột B = mã ĐVHC cấp xã của địa bàn — nguồn ưu tiên là
# data/<tỉnh>/<xã>/dia_ban.json "ma_xa" (người dùng khai ở thanh bên, 05/11/2026 — read_commune_code), 'ma_xa' ở đây chỉ còn là dự phòng cho địa bàn
# chưa có file; cột Q (địa chỉ người sử dụng hiện tại) thuộc một xã cũ trong 'xa_cu' → "Thôn <thôn mới>, <xa_moi>, <tinh_moi>", thôn mới theo
# 'thon_doi' (thôn cũ → thôn mới) hoặc tên thôn trùng thon.json. Địa bàn không có ở đây: B và Q tra bảng 2 cấp Việt Yên (ADDRESS_2_LEVEL_XLSX).
# 'tinh_moi' của Cẩm Lý là "Thành phố Bắc Ninh" (người dùng 11/11/2026: "Bắc Ninh giờ là thành phố rồi" — địa chỉ ghi "Thôn Hố Trúc, Xã
# Cẩm Lý, Thành phố Bắc Ninh"; trước đó "Tỉnh Bắc Ninh"). Chữ cấp ở đầu 'xa_moi' / 'tinh_moi' ("Xã", "Thành phố") cũng là nguồn cho chữ
# cấp đơn vị ở ô Địa bàn làm việc đầu trang (commune_level_name, province_level_name).
# Mã ĐVHC mặc định theo địa bàn khi dia_ban.json chưa khai (Việt Yên 07777 — Walter chốt 16/12/2026, không phải 077777)
DEFAULT_COMMUNE_CODE = {'bac_ninh/viet_yen': '07777'}
ADDRESS_2_LEVEL = {
    'bac_ninh/cam_ly': {'ma_xa': '07519', 'xa_moi': 'Xã Cẩm Lý', 'tinh_moi': 'Thành phố Bắc Ninh', 'xa_cu': ['Cẩm Lý', 'Vũ Xá', 'Đan Hội'],
                        'thon_doi': {'Triệu': 'An Đức', 'Bưởi': 'An Đức'}},
}
PROVINCE_LEVEL = ('Thành phố', 'Tỉnh')
COMMUNE_LEVEL = ('Xã', 'Phường', 'Đặc khu')         # cấp xã từ 01/7/2025
MAP_SET_COLORS = ['#e53935', '#1e88e5', '#43a047', '#fb8c00', '#8e24aa']   # màu viền gợi ý cho bộ 1, 2, 3…
CONFIG_FILE_NAME = 'cau_hinh.json'
INPUT_FOLDER = ('excel', 'ho_so_quet', 'ban_do', 'bieu_mau_da_ky')
_NON_LOCALITY_NAMES = {'templates', 'chuan'}


@loi_rust.choose('chuan_hoa_ten')
def normalize_name(s):
    """Tên thư mục địa bàn: bỏ dấu, chữ thường, ký tự khác chữ/số thành '_' ("Việt Yên" → "viet_yen")."""
    import re
    import unicodedata
    s = str(s).replace('đ', 'd').replace('Đ', 'D')
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-z0-9]+', '_', s.lower()).strip('_')


def _split_locality(locality):
    parts = [p for p in str(locality).replace('\\', '/').split('/') if p]
    if len(parts) != 2 or any(normalize_name(p) != p for p in parts):
        raise ValueError(f'Địa bàn phải dạng "<tinh>/<phuong>" không dấu, chữ thường (ví dụ bac_ninh/viet_yen), nhận: {locality!r}')
    return parts


def list_localities(root=None):
    """Mọi địa bàn đã có trong data/: ['bac_ninh/viet_yen', …] (thư mục <tinh>/<phuong>/dau_vao tồn tại; bản chỉ Rà soát OCR nhận cả
    <tinh>/<phuong>/dot — máy rà soát chỉ chép thư mục phiên sang)."""
    data = Path(root or PROJECT_ROOT) / 'data'
    out = []
    if data.exists():
        for province in sorted(p for p in data.iterdir() if p.is_dir() and not p.name.startswith('_') and p.name not in _NON_LOCALITY_NAMES):
            for ward in sorted(p for p in province.iterdir()
                                 if p.is_dir() and ((p / 'dau_vao').is_dir() or REVIEW_ONLY and (p / 'dot').is_dir())):
                out.append(f'{province.name}/{ward.name}')
    return out


def choose_locality(root=None):
    """Địa bàn đang làm: biến môi trường GTDD_DIA_BAN > data/cau_hinh.json > None (chưa chọn)."""
    import json
    if os.environ.get('GTDD_DIA_BAN'):
        return os.environ['GTDD_DIA_BAN'].strip()
    f = Path(root or PROJECT_ROOT) / 'data' / CONFIG_FILE_NAME
    try:
        return (json.loads(f.read_text(encoding='utf-8')).get('dia_ban') or '').strip() or None
    except (OSError, ValueError):
        return None


def nfc(s):
    """Chuỗi về dạng Unicode NFC (dấu gộp) và bỏ khoảng trắng hai đầu; None → ''. Gọi ở mọi BIÊN ĐỌC dữ liệu (ô Excel, text OCR,
    ô nhập trên giao diện) — quyết định 28/10/2026 sau khi file Cẩm Lý có 11 ô gõ dấu tổ hợp (NFD: "a" + dấu
    nặng rời) làm Bước 2 báo xung đột giả: phía trong chương trình chỉ còn chuỗi NFC nên mọi phép so chuỗi tiếng Việt về sau khớp."""
    import unicodedata
    return '' if s is None else unicodedata.normalize('NFC', str(s)).strip()


def nfc_cell(v):
    """Giá trị một ô bảng ở biên đọc: chuỗi → nfc(); số, ngày, None… giữ nguyên kiểu."""
    return nfc(v) if isinstance(v, str) else v


@loi_rust.choose('khong_dau')
def unaccented(s):
    """Khóa tìm kiếm không dấu: chữ thường, tách dấu tổ hợp rồi bỏ, đ → d — gõ có dấu hay không, dấu gộp hay dấu rời đều khớp
    ('Phạm Văn Sắc' dạng NFD, 'pham van sac' → cùng một khóa)."""
    import unicodedata
    s = unicodedata.normalize('NFD', str(s or '')).casefold()
    return ''.join(c for c in s if unicodedata.category(c) != 'Mn').replace('đ', 'd')


@loi_rust.choose('chuan_tdp')
def normalize_tdp(name):
    """Khóa so sánh tên tổ dân phố (và tên gõ tay khác: bộ bản đồ, tên sheet): NFC, gộp khoảng trắng, không phân biệt hoa/thường
    ('TDP BÍCH ĐỘNG' ≡ 'Bích Động' dạng NFD)."""
    import re
    return re.sub(r'\s+', ' ', nfc(name)).casefold()


@loi_rust.choose('tdp_tu_ten_file')
def tdp_from_filename(name):
    """Tên tổ dân phố suy từ tên file Excel TDP: 'TDP Bích Động 2026_2027_1.xlsx' → 'Bích Động', 'TDP Dục Quang (1).xlsx' →
    'Dục Quang', 'Thôn Trung_2.xlsx' → 'Trung'. Chỉ bỏ hậu tố bản sao `_N` / `(N)` / năm; số cách bằng dấu cách là một phần
    tên TDP ('TDP Hùng Lãm 1' ≠ 'TDP Hùng Lãm 2', 'Tổ 12' → '12'). Không nhận ra → ''."""
    import re
    import unicodedata
    s = unicodedata.normalize('NFC', Path(str(name or '')).stem).strip()
    s = re.sub(r'\s*\(\d+\)\s*$', '', s)                       # (1)
    s = re.sub(r'[\s_-]*\d{4}[\s_-]+\d{4}.*$', '', s)            # 2026_2027_1
    s = re.sub(r'_\d+$', '', s)                                   # _1 (bản sao), KHÔNG cắt " 1" (số của TDP)
    s, has_prefix = re.subn(r'^(tdp|tổ dân phố|khu phố|thôn|tổ|khu)\s+', '', s, flags=re.I)
    s = re.sub(r'\s+', ' ', s.strip(' _-'))
    if re.search(r'[^\W\d_]', s) or (has_prefix and re.search(r'\d', s)):
        return s                                                   # có chữ, hoặc số đi sau tiền tố ("TDP 12" → "12")
    return ''                                                      # "1.xlsx", "_.xlsx" → không nhận ra


def choose_tdp(locality, root=None):
    """Tổ dân phố đang làm của địa bàn (phạm vi lọc trên giao diện): biến môi trường GTDD_TDP > data/cau_hinh.json["tdp"][dia_ban] > ''."""
    import json
    if os.environ.get('GTDD_TDP'):
        return nfc(os.environ['GTDD_TDP'])
    f = Path(root or DATA_ROOT) / 'data' / CONFIG_FILE_NAME
    try:
        return nfc((json.loads(f.read_text(encoding='utf-8')).get('tdp') or {}).get(locality or ''))
    except (OSError, ValueError, AttributeError):
        return ''


_CONFIG_LOCK = threading.Lock()     # đọc-sửa-ghi cau_hinh.json của các luu_*: hai tab (hai luồng cùng máy chủ giao diện) cùng lưu thì
                                      # bên ghi sau không đè mất khóa bên kia vừa ghi (rà soát T3-308 / T4-101, 29/10/2026)


def _write_config(f, d):
    """Ghi data/cau_hinh.json qua file tạm riêng (tiến trình + luồng) rồi os.replace: tiến trình / tab khác đọc đúng lúc đang ghi luôn
    thấy bản cũ hoặc bản mới, không thấy file rỗng — write_text cắt file về 0 byte trước khi ghi, người đọc trúng khe đó nhận
    choose_locality None (rà soát T3-307 / T4-102, 29/10/2026). Windows: đích đang có người mở đọc thì os.replace
    báo PermissionError — thử lại vài lần. Người gọi cầm _CONFIG_LOCK suốt lượt đọc-sửa-ghi."""
    import time
    f.parent.mkdir(parents=True, exist_ok=True)
    temp = f.with_name(f'{f.name}.{os.getpid()}_{threading.get_ident()}.tmp')
    temp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    for attempt in range(20):
        try:
            os.replace(temp, f)
            return
        except PermissionError:
            if attempt == 19:
                temp.unlink(missing_ok=True)
                raise
            time.sleep(0.05)


class BrokenJson(ValueError):
    """File JSON khai báo của địa bàn (dia_ban.json, thon.json, ban_do/bo_ban_do.json) không đọc được: lưu dừng, không ghi đè — đọc
    thành rỗng rồi ghi lại sẽ xóa mất các khai báo khác trong file (10/11/2026)."""


_JSON_LOCKS = {}                       # đường dẫn (normcase) → RLock: đọc-sửa-ghi các file JSON khai báo của địa bàn (hai tab cùng lưu)
_JSON_LOCKS_GUARD = threading.Lock()


def json_lock(f):
    """Khóa (RLock, theo tiến trình) cho lượt đọc-sửa-ghi file JSON f: `with config.json_lock(f): ...`."""
    k = os.path.normcase(os.path.abspath(str(f)))
    with _JSON_LOCKS_GUARD:
        return _JSON_LOCKS.setdefault(k, threading.RLock())


def read_json_for_edit(f):
    """Nội dung dict của file JSON f để sửa rồi ghi lại: chưa có file → {}; có mà hỏng (không phải JSON / không phải dict) → JsonHong
    câu tiếng Việt (không coi là rỗng); lỗi đọc khác (OSError) ném nguyên."""
    f = Path(f)
    try:
        txt = f.read_text(encoding='utf-8')
    except FileNotFoundError:
        return {}
    try:
        d = json.loads(txt)
    except ValueError:
        d = None
    if not isinstance(d, dict):
        raise BrokenJson(f'File {f.name} của địa bàn bị hỏng (không đọc được nội dung) — chưa lưu gì để khỏi ghi đè các khai báo khác '
                       f'trong file. Mở {f.name} sửa lại cho đúng, hoặc đổi tên file đó rồi khai lại.')
    return d


def write_json(f, d, indent=1):
    """Ghi dict d vào f qua file tạm tên riêng (tiến trình + luồng) rồi os.replace: người đọc luôn thấy bản cũ hoặc bản mới, không thấy
    file cụt. Windows: đích đang có người mở đọc thì os.replace báo PermissionError — thử lại vài lần. Lỗi → xóa file tạm, ném lại."""
    import time
    f = Path(f)
    f.parent.mkdir(parents=True, exist_ok=True)
    temp = f.with_name(f'{f.name}.{os.getpid()}_{threading.get_ident()}.tmp')
    try:
        temp.write_text(json.dumps(d, ensure_ascii=False, indent=indent), encoding='utf-8')
        for attempt in range(20):
            try:
                os.replace(temp, f)
                return
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.05)
    finally:
        temp.unlink(missing_ok=True)


PDFIUM_LOCK = threading.RLock()     # pypdfium2 không an toàn đa luồng (đo 08/11/2026): mọi lần mở / dựng trang PDF trong một tiến trình giữ khóa này


def clean_backups(folder, keep=30, template='*.xlsx', date=14):
    """Giữ `giu` bản sao lưu mới nhất (theo giờ sửa) trong folder, xóa bản cũ hơn: mỗi lần Lưu rà soát / ghi sổ chép nguyên file vài MB
    vào sao lưu, một ngày vài trăm lần → vài GB không ai dọn (rà soát 11/11/2026). Giữ thêm MỖI NGÀY MỘT BẢN cho `ngay` ngày gần nhất có
    bản sao lưu (12/11/2026): `giu` bản mới nhất chỉ phủ một quãng trong buổi làm, bản của hôm trước / trước Bước 2 từng bị cuốn mất.
    Ngày = ngày (giờ máy) của giờ sửa file. Nơi gọi chép bằng shutil.copy2 nên giờ sửa của bản sao là lúc NỘI DUNG đó được ghi, không
    phải lúc chép: bản có giờ sửa muộn nhất của một ngày là trạng thái cuối ngày ấy — chính là bản chép trước lần ghi đầu tiên của ngày
    làm việc kế tiếp — nên giữ bản đó. → số file đã xóa; lỗi đọc thư mục → 0."""
    from datetime import datetime
    try:
        items = sorted(((f.stat().st_mtime_ns, f) for f in Path(folder).glob(template)), key=lambda x: x[0])
    except OSError:
        return 0
    if keep <= 0:
        return 0
    last_date = {}                                  # {ngày: bản có giờ sửa muộn nhất của ngày}, ngày tăng dần
    for ns, f in items:
        last_date[datetime.fromtimestamp(ns // 10**9).date()] = f
    keep_again = {f for _, f in items[-keep:]} | set(list(last_date.values())[-date:] if date > 0 else [])
    n = 0
    for _, f in items:
        if f in keep_again:
            continue
        try:
            f.unlink()
            n += 1
        except OSError:
            pass
    return n


def save_tdp(locality, tdp, root=None):
    """Ghi TDP đang làm của địa bàn vào data/cau_hinh.json (khóa "tdp": {địa bàn: TDP}; '' = cả xã). Ghi dạng NFC — TDP dạng NFD
    lưu ở đây từng làm ô Tổ dân phố ở thanh bên đổi rồi rerun mãi (so khác chuỗi đã chuẩn hóa)."""
    import json
    f = Path(root or DATA_ROOT) / 'data' / CONFIG_FILE_NAME
    with _CONFIG_LOCK:
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            d = {}
        m = d.get('tdp') if isinstance(d.get('tdp'), dict) else {}
        m[locality] = nfc(tdp)
        d['tdp'] = m
        _write_config(f, d)


def save_locality(locality, root=None):
    """Ghi địa bàn đang làm vào data/cau_hinh.json (giữ các khóa khác nếu có)."""
    import json
    f = Path(root or PROJECT_ROOT) / 'data' / CONFIG_FILE_NAME
    with _CONFIG_LOCK:
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            d = {}
        d['dia_ban'] = locality
        _write_config(f, d)


def paths(root, locality=None, root_template=None):
    """Mọi thư mục/file của dự án tính từ root — nguồn duy nhất của cây dữ liệu (tinh_trang.py, script chuyển cấu trúc
    và test gọi với root khác). dia_ban=None → các khóa theo địa bàn bằng None (gọi require_locality() để báo lỗi rõ).
    root_mau: thư mục chứa data/templates nếu khác root (test dùng mẫu thật với dữ liệu tạm). data/chuan (bộ chuẩn chấm OCR) là
    dữ liệu nên theo root."""
    root = Path(root)
    data = root / 'data'
    tpl = Path(root_template or root) / 'data' / 'templates'
    system = data / '_he_thong'
    d = {
        'DATA_DIR': data,
        'CONFIG_FILE': data / CONFIG_FILE_NAME,
        'TEMPLATES_DIR': tpl,
        'TEMPLATES_WORD': tpl / 'word',
        'TEMPLATES_EXCEL': tpl / 'excel',
        'TEMPLATES_REFERENCE': tpl / 'reference',
        'STANDARD_DIR': data / 'chuan',
        'SYSTEM_DIR': system,
        'SYSTEM_LOG_UI': system / 'log_giao_dien',          # log từng lần chạy từ giao diện (mọi địa bàn)
        'SYSTEM_STATUS': system / 'tinh_trang',         # TINH_TRANG_<ngày>.md
        'SYSTEM_MAP': system / 'ban_do',                 # pid của xuất bản đồ ngầm
        'SYSTEM_INTAKE': system / 'tiep_nhan',           # _don/: phiên đơn ảnh CCCD + chữ ký của trang Nhập đơn (theo máy)
    }
    d.update({
        'LAND_CODES_JSON': d['TEMPLATES_REFERENCE'] / 'land-classification-codes.json',
        'TDP_MERGED_XLSX': d['TEMPLATES_REFERENCE'] / 'TDP trước sáp nhập 2026.xlsx',       # ocr/dia_chi.py: TDP cũ → mới
        'ADDRESS_2_LEVEL_XLSX': d['TEMPLATES_REFERENCE'] / 'Địa chỉ 2 cấp TX. Việt Yên.xlsx',   # xã/thị trấn cũ → phường + mã ĐVHC
        'WORD_RESIDENTIAL_LAND': d['TEMPLATES_WORD'] / 'Mẫu đất ở.docx',
        'WORD_NN_1_PARCEL': d['TEMPLATES_WORD'] / 'Mẫu đất nông nghiệp 1 chủ 1 thửa.docx',
        'WORD_NN_MANY_PARCELS': d['TEMPLATES_WORD'] / 'Mẫu đất nông nghiệp 1 chủ nhiều thửa.docx',
        'EXCEL_OCR_TEMPLATE': d['TEMPLATES_EXCEL'] / 'BaoCao_ThuThap_OCR_mau_trang.xlsx',     # bản trắng của báo cáo 20-10, theo kho mã
        'STANDARD_SET_JSON': d['STANDARD_DIR'] / 'bo_chuan.json',
    })
    locality_key = ('LOCALITY', 'LOCALITY_DIR', 'INPUT_DIR', 'INPUT_EXCEL', 'INPUT_DOSSIER', 'INPUT_MAP', 'INPUT_SIGNED_FORMS',
                    'MAP_DIR', 'MAP_SET', 'MAP_BACKUP', 'MAP_JOURNAL', 'TRACKING_DIR', 'TRACKING_PATH',
                    'TRACKING_BACKUP', 'BATCH_DIR', 'DAILY_REPORT_DIR', 'DAILY_REPORT_PATH', 'VILLAGE_PATH', 'LOCALITY_PATH', 'OCR_REPORT_DIR',
                    'INTAKE_DIR', 'FORM_ENTRY_DIR')
    if locality:
        province, ward = _split_locality(locality)
        db = data / province / ward
        inp = db / 'dau_vao'
        d.update({
            'LOCALITY': f'{province}/{ward}',
            'LOCALITY_DIR': db,
            'INPUT_DIR': inp,
            'INPUT_EXCEL': inp / 'excel',                    # Excel gốc của từng tổ; file cụ thể truyền qua tham số Bước 1
            'INPUT_DOSSIER': inp / 'ho_so_quet',               # PDF GCN/GT: <đơn vị>/<Mã>/ (ocr_source_folder; Bước 0, Bước 4 tự xếp)
            'INPUT_MAP': inp / 'ban_do',                  # bản đồ địa chính .dgn: <bộ>/*.dgn (map_set_folder)
            'INPUT_SIGNED_FORMS': inp / 'bieu_mau_da_ky',  # đơn Word đã ký, quét lại
            'MAP_DIR': db / 'ban_do',                     # <bộ>/<tờ>.json thửa đọc từ DGN (scripts/xuat_ban_do.py) + file dùng chung bên dưới
            'MAP_SET': db / 'ban_do' / MAP_SET_FILE,     # danh sách bộ bản đồ + bộ chính
            'MAP_BACKUP': db / 'ban_do' / 'sao_luu',      # sao lưu file cập nhật trước mỗi lần ghi
            'MAP_JOURNAL': db / 'ban_do' / MAP_JOURNAL_FILE,   # nhật ký quy chủ trên bản đồ (ghi thẳng file phân loại)
            'TRACKING_DIR': db / 'theo_doi',                 # sổ theo dõi Bước 2 (dùng chung mọi đợt)
            'TRACKING_PATH': db / 'theo_doi' / TRACKING_FILE,
            'TRACKING_BACKUP': db / 'theo_doi' / 'sao_luu',  # sao lưu sổ theo dõi trước mỗi lần ghi
            'BATCH_DIR': db / 'dot',                           # mỗi đợt một thư mục (batch_folder)
            'DAILY_REPORT_DIR': db / 'bao_cao_ngay',         # báo cáo ngày theo mẫu phường (scripts/bao_cao_ngay.py) + bao_cao_ngay.json
            'DAILY_REPORT_PATH': db / 'bao_cao_ngay' / DAILY_REPORT_FILE,
            'VILLAGE_PATH': db / VILLAGE_FILE,                     # {"thon": [...]}: thôn / TDP ở thanh bên, mỗi thôn một đơn vị OCR
            'LOCALITY_PATH': db / LOCALITY_FILE,               # {"ma_xa": "07519"}: mã ĐVHC cấp xã (cột B báo cáo, mã CHUACOGIAY)
            'OCR_REPORT_DIR': db / 'bao_cao_ocr',           # báo cáo OCR gom nhiều thôn (Bước 5 --ca-xa / nhiều --dot)
            'INTAKE_DIR': db / 'tiep_nhan',               # hồ sơ chụp từ điện thoại chờ chuyển: <ngày>/<id>/ (scripts/may_chu)
            'FORM_ENTRY_DIR': db / 'nhap_don',                 # sổ đơn đã Lưu vào hồ sơ ở trang Nhập đơn: <ngày>/<id>/ (ui/core/so_don.py)
        })
    else:
        d.update({k: None for k in locality_key})
    return d


_FORBIDDEN_SESSION_CODE_CHARS = '/\\:*?"<>|'


@loi_rust.choose('loi_ma_phien')
def session_code_error(code_batch):
    """'' khi mã phiên dùng được làm MỘT tên thư mục dưới dot/; ngược lại câu lỗi (rà soát T8-105, 29/10/2026): mã rỗng (trỏ vào chính
    dot/), '.' / '..' (ra thư mục địa bàn), '/' '\\' (thư mục lồng, phiên không hiện trong danh sách — hay gặp khi gõ ngày '29/10'),
    ':' và ký tự Windows không nhận (đường dẫn tuyệt đối 'C:\\…' bỏ hẳn dot/), ký tự điều khiển, dấu chấm cuối (Windows tự bỏ)."""
    code = nfc(code_batch)
    if not code:
        return 'Mã phiên trống — gõ mã, ví dụ phien_2026-10-29'
    if code in ('.', '..') or code.endswith('.') or any(c in _FORBIDDEN_SESSION_CODE_CHARS or ord(c) < 32 for c in code):
        return (f'Mã phiên "{code}" không dùng được: mã là tên một thư mục trong dot/ của địa bàn — không được là "." / "..", không có '
                f'ký tự {" ".join(_FORBIDDEN_SESSION_CODE_CHARS)}, không kết thúc bằng dấu chấm. Dùng chữ, số, gạch dưới, gạch ngang '
                '(ngày gõ 29-10 thay cho 29/10), ví dụ phien_2026-10-29')
    return ''


# Báo cáo gom cả xã (Bước 5, bao_cao_ocr/): mỗi ngày xuất một thư mục con yyyy-mm-dd (ISO, #1041; thư mục dd-mm-yyyy cũ vẫn đọc được) (18/11/2026, người dùng: "phần báo cáo này chia
# theo ngày đi cho dễ nhìn") — báo cáo + thư mục hồ sơ xuất kèm + file Thông báo nằm chung; file kiểm vẫn ở bao_cao_ocr/log/. Báo cáo
# xuất trước đó nằm thẳng trong bao_cao_ocr/ vẫn đọc được. Tên trong sổ bàn giao vẫn bao_cao_ocr/<tên file> (tên có giờ, không trùng).
DATE_FOLDER_PATTERN = '%Y-%m-%d'
DATE_FOLDER_RE = re.compile(r'\d{4}-\d{2}-\d{2}|\d{2}-\d{2}-\d{4}')   # ISO mới + dd-mm-yyyy cũ


def date_folder(root, time=None):
    """goc / <yyyy-mm-dd> của ngày luc (mặc định hôm nay)."""
    from datetime import datetime
    return Path(root) / (time or datetime.now()).strftime(DATE_FOLDER_PATTERN)


def report_file(root):
    """Các file .xlsx thẳng trong goc và trong thư mục ngày (yyyy-mm-dd mới, dd-mm-yyyy cũ) của nó (không vào log/, thư mục _ho_so)."""
    root = Path(root)
    if not root.is_dir():
        return []
    out = list(root.glob('*.xlsx'))
    for d in root.iterdir():
        if d.is_dir() and DATE_FOLDER_RE.fullmatch(d.name):
            out += d.glob('*.xlsx')
    return out


# ---- Tên bảng rà soát của phiên (18/11/2026 — người dùng: "đổi tên file rà soát theo phiên đi, ví dụ "rà soát an đức", "đơn DKDD an
# đức"", chốt đổi tên file thật). Bảng chính của phiên ddk_<thôn> là "Đơn ĐKĐĐ <đơn vị>.xlsx", phiên khác "Rà soát <đơn vị>.xlsx" (đơn vị
# = manifest.json "don_vi" — thôn của phiên). Phiên còn file tên cũ ra_soat.xlsx (chưa đổi tên, máy thợ dựng lại phiên từ máy chủ, phiên
# không theo đơn vị) thì dùng file đó — mọi nơi lấy bảng chính qua batch_folder()['REVIEW'] / review_table(). Bảng phụ (Bước 4 dựng lại
# khi đã có bảng) giữ tên ra_soat_moi_<giờ>.xlsx. Máy chủ trung tâm giữ khóa / tên cũ ra_soat.xlsx cho bảng chính:
# table_key() đổi tên file về khóa đó khi đẩy lên.
OLD_TABLE_NAME = 'ra_soat.xlsx'
AUX_TABLE_TEMPLATE = 'ra_soat_moi_*.xlsx'
HEADER = 'Rà soát'
DKDD_HEADER = 'Đơn ĐKĐĐ'
_FORBIDDEN_NAME_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_MAIN_TABLE_TEMPLATE = re.compile(f'(?:{HEADER}|{DKDD_HEADER}) [^/\\\\]+\\.xlsx')
_SMALL_UNIT = {}                                 # manifest.json → ((mtime, cỡ), don_vi): batch_folder gọi dày, không đọc lại file lớn


def review_table_name(code_batch, unit):
    """Tên file bảng chính của phiên `ma_dot` theo đơn vị: "Rà soát An Đức.xlsx" / "Đơn ĐKĐĐ An Đức.xlsx"; không có đơn vị → ra_soat.xlsx."""
    name = ' '.join(_FORBIDDEN_NAME_CHARS.sub(' ', nfc(str(unit or ''))).split()).strip(' .')
    if not name:
        return OLD_TABLE_NAME
    return f'{DKDD_HEADER if nfc(str(code_batch)).startswith(DKDD_SESSION_PREFIX) else HEADER} {name}.xlsx'


def session_name(code_batch, unit):
    """Tên phiên cho người dùng (ô chọn phiên — 18/11/2026, người dùng: "các phiên này cũng đổi tên có dấu đi nhìn cho dễ"): như tên bảng
    chính bỏ đuôi — "Rà soát An Đức" / "Đơn ĐKĐĐ An Đức"; phiên không theo thôn → mã phiên. Mã phiên (thư mục, khóa máy chủ) không đổi."""
    name = review_table_name(code_batch, unit)
    return nfc(str(code_batch)) if name == OLD_TABLE_NAME else name[:-len('.xlsx')]


def is_main_table(name):
    """Tên file là bảng chính của một phiên (tên cũ ra_soat.xlsx hoặc tên theo đơn vị)?"""
    name = nfc(str(name))
    return name == OLD_TABLE_NAME or bool(_MAIN_TABLE_TEMPLATE.fullmatch(name))


def is_review_table(name):
    """Tên file là một bảng rà soát của phiên (bảng chính hoặc bảng phụ ra_soat_moi_<giờ>.xlsx)?"""
    from fnmatch import fnmatch
    return is_main_table(name) or fnmatch(nfc(str(name)), AUX_TABLE_TEMPLATE)


def table_key(name):
    """Tên bảng trên máy chủ trung tâm: bảng chính (tên nào cũng vậy) → ra_soat.xlsx, bảng phụ giữ tên."""
    return OLD_TABLE_NAME if is_main_table(name) else nfc(str(name))


def session_unit(d):
    """Đơn vị (thôn) của thư mục phiên d theo manifest.json "don_vi" — '' khi không có."""
    mf = Path(d) / 'manifest.json'
    try:
        st = mf.stat()
    except OSError:
        return ''
    vet = (st.st_mtime_ns, st.st_size)
    has = _SMALL_UNIT.get(str(mf))
    if has and has[0] == vet:
        return has[1]
    try:
        unit = json.loads(mf.read_text(encoding='utf-8')).get('don_vi') or ''
    except (OSError, ValueError, AttributeError):
        unit = ''
    _SMALL_UNIT[str(mf)] = (vet, str(unit))
    return str(unit)


def review_table(d):
    """Bảng chính của thư mục phiên d (có thể chưa có file): ra_soat.xlsx nếu file đó còn, không thì tên theo đơn vị trong manifest."""
    d = Path(d)
    old = d / OLD_TABLE_NAME
    return old if old.exists() else d / review_table_name(d.name, session_unit(d))


def review_tables(d):
    """Mọi bảng rà soát có trong thư mục phiên d: bảng chính (tên cũ / tên theo đơn vị) rồi bảng phụ ra_soat_moi_* theo tên."""
    d = Path(d)
    if not d.is_dir():
        return []
    file = [p for p in d.iterdir() if p.is_file() and is_review_table(p.name)]
    return sorted(file, key=lambda p: (not is_main_table(p.name), p.name))


def batch_folder(code_batch, batch_dir=None):
    """Thư mục/file của một đợt dưới BATCH_DIR (địa bàn đang chọn) — nơi duy nhất ghép tên đợt vào đường dẫn (mã đợt về
    NFC). Mã không hợp lệ (session_code_error) → ValueError: kết quả không bao giờ ghi ra ngoài dot/<mã>/."""
    base = Path(batch_dir) if batch_dir is not None else require_locality()['BATCH_DIR']
    error = session_code_error(code_batch)
    if error:
        raise ValueError(error)
    d = base / nfc(code_batch)
    return {
        'BATCH': d,
        'CLASSIFICATION': d / 'phan_loai',               # Bước 1: PHAN_LOAI_DAT.xlsx, phan_loai.json, log
        'FORM': d / 'bieu_mau',                 # Bước 3: residential_land/, nong_nghiep_*/, LY_DO_CHUA_TAO.xlsx
        'DOSSIER': d / 'ho_so',                       # Bước 4: <Mã>/ gồm bản sao PDF, ảnh trang, <Mã>.json
        'MANIFEST': d / 'manifest.json',
        'SUMMARY': d / 'tong_ket.json',
        'REVIEW': review_table(d),                # bảng chính: ra_soat.xlsx (tên cũ) hoặc "Rà soát <đơn vị>.xlsx"
        'REPORT': d / 'bao_cao',                   # Bước 5
        'EVALUATION': d / 'danh_gia',                 # chấm theo bộ chuẩn
        'LOG': d / 'log',                           # log Bước 4/5, <tên báo cáo>_kiem.json
        'REVIEW_BACKUP': d / 'log' / 'sao_luu_ra_soat',
    }


OCR_RESULT_KEYS = ('DOSSIER', 'MANIFEST', 'SUMMARY', 'REVIEW', 'REPORT', 'EVALUATION', 'LOG')   # Bước 4 ghi + Bước 5 dựng trên đó


def old_ocr_result(td):
    """Kết quả Bước 4/5 đã có trong thư mục đợt (từ batch_folder) — không tính phan_loai/ (Bước 1) và bieu_mau/ (Bước 3),
    vì cùng mã đợt dùng chung thư mục cho cả Bước 1–5."""
    return [td[k] for k in OCR_RESULT_KEYS if td[k].exists()] + [p for p in review_tables(td['BATCH']) if p != td['REVIEW']]


# OCR theo ĐƠN VỊ (người dùng chốt 29/10/2026, theo thôn 02/11/2026): đơn vị = thôn / TDP đang chọn ở ô "Thôn / TDP" của thanh bên
# (thôn trong thon.json, không có file thì TDP của các phiên Bước 1); "(cả xã)" → đơn vị = phường/xã. Mỗi đơn vị MỘT chỗ chứa hồ sơ dau_vao/ho_so_quet/<tên đơn vị>/<Mã>/ (tải thêm bao nhiêu lần cũng vào đây) và MỘT
# phiên OCR lâu dài dot/ocr_<tên dạng mã>/ — Bước 4 chỉ OCR hồ sơ chưa có kết quả ở phiên này hay phiên cũ nào của địa bàn.
OCR_SESSION_PREFIX = 'ocr_'
_WINDOWS_FORBIDDEN_NAMES = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}


def unit_name(name):
    """Tên đơn vị OCR dạng chuẩn: NFC, gộp khoảng trắng ('  Bích   Động ' → 'Bích Động')."""
    return ' '.join(nfc(name).split())


@loi_rust.choose('loi_don_vi')
def unit_error(name):
    """'' khi tên đơn vị dùng được làm MỘT tên thư mục dưới dau_vao/ho_so_quet/ và cho ra mã phiên ocr_<…>; ngược lại câu lỗi (cùng
    luật ký tự với session_code_error)."""
    t = unit_name(name)
    if not t:
        return 'Chưa có đơn vị OCR — chọn thôn / TDP ở ô Địa bàn làm việc đầu trang'
    if (t in ('.', '..') or t.endswith('.') or any(c in _FORBIDDEN_SESSION_CODE_CHARS or ord(c) < 32 for c in t)
            or t.split('.')[0].upper() in _WINDOWS_FORBIDDEN_NAMES):
        return (f'Tên đơn vị "{t}" không dùng được: tên là một thư mục trong dau_vao/ho_so_quet/ — không được là "." / "..", không có '
                f'ký tự {" ".join(_FORBIDDEN_SESSION_CODE_CHARS)}, không kết thúc bằng dấu chấm, không trùng tên thiết bị Windows (CON, NUL, '
                'COM1…)')
    if t.startswith('-'):           # BM-6: tên đi sau --don-vi của Bước 4 — argparse hiểu nhầm thành cờ khác
        return f'Tên đơn vị "{t}" không được bắt đầu bằng dấu "-" (dòng lệnh hiểu nhầm thành tham số) — bỏ dấu "-" ở đầu'
    if not normalize_name(t):
        return f'Tên đơn vị "{t}" không có chữ / số nào để đặt mã phiên ocr_<…>'
    return ''


def _need_unit(name):
    error = unit_error(name)
    if error:
        raise ValueError(error)
    return unit_name(name)


def read_villages(village_path=None):
    """Danh sách thôn / TDP của địa bàn trong data/<tỉnh>/<xã>/thon.json ({"thon": [...]}; người dùng chốt 02/11/2026: xã Cẩm Lý chia
    9 thôn, mỗi thôn một thư mục hồ sơ và một phiên OCR, không cần phiên Bước 1 riêng): tên dạng unit_name, bỏ tên sai (unit_error)
    và tên trùng (normalize_tdp), giữ thứ tự trong file. Không có file / file hỏng → [] (thanh bên lùi về TDP của các phiên Bước 1)."""
    f = Path(village_path) if village_path is not None else require_locality()['VILLAGE_PATH']
    try:
        items = json.loads(f.read_text(encoding='utf-8')).get('thon') or []
    except (OSError, ValueError, AttributeError):
        return []
    out, done = [], set()
    for x in items if isinstance(items, list) else []:
        t = unit_name(x) if isinstance(x, str) else ''
        if t and not unit_error(t) and normalize_tdp(t) not in done:
            done.add(normalize_tdp(t))
            out.append(t)
    return out


def normalize_sheet(v):
    """Số tờ bản đồ dạng dùng trong Mã tờ-thửa: chuỗi NFC, bỏ 0 đầu, '12.0' → '12'; trống → ''."""
    s = nfc(str(v if v is not None else '')).strip()
    if s.endswith('.0') and s[:-2].isdigit():
        s = s[:-2]
    return (s.lstrip('0') or '0') if s.isdigit() else s


@loi_rust.choose('doc_day_to')
def read_sheet_range(string):
    """Chuỗi tờ bản đồ người gõ ("232, 234-236; 240") → ['232', '234', '235', '236', '240'] (bỏ trùng, giữ thứ tự; dãy a-b chỉ với số,
    tối đa 500 tờ). Danh sách (ô chọn nhiều của hộp sửa thôn, 09/11/2026) đọc như chuỗi nối bằng dấu phẩy — phần tử "234-236" vẫn là
    dãy. Không phải chuỗi / danh sách, trống → []. Phần không đọc được → ValueError nêu phần đó."""
    if isinstance(string, (list, tuple)):
        string = ', '.join(str(x) for x in string)
    if not isinstance(string, str) or not string.strip():
        return []
    out = []
    for part in re.split(r'[,;\s]+', nfc(string).strip()):
        if not part:
            continue
        m = re.fullmatch(r'(\d+)\s*[-–]\s*(\d+)', part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a > b or b - a > 500:
                raise ValueError(f'dãy "{part}" không hợp lệ')
            items = [str(i) for i in range(a, b + 1)]
        elif re.fullmatch(r'[0-9A-Za-z]+', part):
            items = [normalize_sheet(part)]
        else:
            raise ValueError(f'"{part}" không phải số tờ (ghi 232, 234-236)')
        out += [t for t in items if t not in out]
    return out


def sheet_range_string(sheets):
    """Danh sách tờ → chuỗi gọn để hiện / sửa: số liền nhau gộp thành dãy ("232, 234-236, 240"); tờ không phải số giữ nguyên."""
    number = sorted({int(t) for t in sheets if str(t).isdigit()})
    other = [str(t) for t in dict.fromkeys(sheets) if not str(t).isdigit()]
    out, i = [], 0
    while i < len(number):
        j = i
        while j + 1 < len(number) and number[j + 1] == number[j] + 1:
            j += 1
        out.append(str(number[i]) if j == i else f'{number[i]}-{number[j]}')
        i = j + 1
    return ', '.join(out + other)


def read_sheet_villages(village_path=None):
    """Tờ bản đồ của từng thôn trong thon.json ({"to_ban_do": {thôn: [tờ]}}, 09/11/2026 — trang Tiến độ thống kê còn quy chủ / thu hồ
    sơ theo thôn và tờ) → {thôn (tên như read_villages): [tờ normalize_sheet]}; chỉ thôn có trong danh sách, thôn không khai → không có khóa."""
    f = Path(village_path) if village_path is not None else require_locality()['VILLAGE_PATH']
    try:
        d = json.loads(f.read_text(encoding='utf-8'))
        root = d.get('to_ban_do') or {}
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(root, dict):
        return {}
    by_key = {normalize_tdp(k): v for k, v in root.items() if isinstance(k, str)}
    out = {}
    for t in read_villages(f):
        v = by_key.get(normalize_tdp(t))
        items = [normalize_sheet(x) for x in v if normalize_sheet(x)] if isinstance(v, list) else []
        if items:
            out[t] = list(dict.fromkeys(items))
    return out


def read_old_villages(village_path=None):
    """Thôn cũ gộp vào từng thôn trong thon.json ({"old_village": {thôn: {thôn cũ: [tờ theo số của xã cũ, trước quy đổi]}}}, 11/11/2026 —
    trang Tiến độ hiện cột Thôn cũ gộp vào; sửa tay trong file) → {thôn (tên như read_villages): {thôn cũ: [tờ normalize_sheet]}}; thôn cũ không
    khai tờ → []; chỉ thôn có trong danh sách, thôn không khai → không có khóa."""
    f = Path(village_path) if village_path is not None else require_locality()['VILLAGE_PATH']
    try:
        root = json.loads(f.read_text(encoding='utf-8')).get('thon_cu') or {}
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(root, dict):
        return {}
    by_key = {normalize_tdp(k): v for k, v in root.items() if isinstance(k, str)}
    out = {}
    for t in read_villages(f):
        v = by_key.get(normalize_tdp(t))
        old = {nfc(k).strip(): list(dict.fromkeys([normalize_sheet(x) for x in (items if isinstance(items, list) else []) if normalize_sheet(x)]))
              for k, items in v.items() if isinstance(k, str) and k.strip()} if isinstance(v, dict) else {}
        if old:
            out[t] = old
    return out


# Thửa thuộc thôn nào theo tờ bản đồ — quy tắc của Bước 1 chế độ Tách theo thôn (1_process_land_data.split_by_village, 12–13/11/2026); cột
# Tổng phân khai / Tổng phải làm của báo cáo ngày đếm bằng chính ba hàm này (bao_cao_ngay.village_figures, 17/11/2026).
def village_by_sheet(sheet_village):
    """{tờ 2 cấp: [thôn có khai tờ đó, theo thứ tự sheet_village]} từ read_sheet_villages — tờ chung của nhiều thôn có từ hai thôn trở lên."""
    out = {}
    for th, items in sheet_village.items():
        for t in items:
            out.setdefault(normalize_sheet(t), []).append(th)
    return out


def old_village_by_new_village(sheet_village, old_village):
    """{thôn cũ: [thôn mới có khai nó, theo thứ tự sheet_village]} — chỉ thôn mới đã khai tờ (thôn chưa khai tờ không có file). Thôn cũ khai
    ở từ hai thôn mới trở lên là thôn cũ TÁCH (13/11/2026: Hoàng Lạt cũ một phần về Vũ Xá, một phần về Hoàng Lạt)."""
    content = {}
    for th in sheet_village:
        for c in old_village.get(th, {}):
            content.setdefault(c, []).append(th)
    return content


def village_of_parcel(items, to3, old_village, content_declare, by_old=False):
    """Thôn của một thửa theo quy tắc Tách theo thôn. cac = thôn có tờ 2 cấp của thửa (village_by_sheet), to3 = tờ 3 cấp của thửa (normalize_sheet;
    '' khi không có), old_village = read_old_villages, noi_khai = old_village_by_new_village. → {thôn mới: [thôn cũ của thôn ấy có tờ 3 cấp này]}: mọi
    thôn trong `cac` (thửa ở tờ chung vào mọi thôn có tờ đó), thêm thôn mới khác cùng khai một thôn cũ TÁCH mà thửa đã khớp (người dùng
    chốt 13/11/2026 "vào cả hai file"). theo_cu: {thôn cũ khớp: [thôn mới khai nó]} — rỗng khi không thôn cũ nào khớp. `cac` rỗng → {}."""
    match_value = {th: [c for c, items in old_village.get(th, {}).items() if to3 and to3 in items] for th in items}
    group = {} if by_old else {th: list(old) for th, old in match_value.items()}
    for th, old in match_value.items():
        for c in old:
            for new in dict.fromkeys((th, *content_declare[c])):      # thôn cũ tách: mọi thôn mới có khai nó
                attached = group.setdefault(c if by_old else new, [])
                if (new if by_old else c) not in attached:
                    attached.append(new if by_old else c)
    return group


def save_villages(villages, village_path=None, input_dossier=None, sheet_map=None, old_village=None):
    """Ghi danh sách thôn vào thon.json (bỏ dòng trống, bỏ tên trùng theo normalize_tdp) và tạo sẵn dau_vao/ho_so_quet/<thôn>/ — tên sai
    (unit_error) → ValueError nêu tên, không ghi gì. Danh sách rỗng ghi {"thon": []} (thanh bên lùi về TDP của Bước 1). Trả danh sách đã ghi.
    to_ban_do (09/11/2026): {tên thôn: [tờ] hoặc chuỗi "232, 234-236"} ghi vào "to_ban_do" (tờ qua normalize_sheet / read_sheet_range — chuỗi sai →
    ValueError); None → giữ tờ đã khai của các thôn còn trong danh sách (thon.json hỏng → JsonHong, không ghi). "old_village" (read_old_villages)
    của các thôn còn trong danh sách luôn được giữ; old_village (12/11/2026, trang Quản trị địa bàn): {tên thôn: {thôn cũ: [tờ] hoặc chuỗi
    "1, 3-5"}} thì ghi thay cho phần đang có (thôn không có trong dict → hết thôn cũ; tờ theo số của xã cũ, chuỗi sai → ValueError).
    Đọc-sửa-ghi dưới json_lock, ghi tạm + os.replace (write_json)."""
    out, done = [], set()
    for x in villages:
        t = unit_name(x)
        if not t:
            continue
        error = unit_error(t)
        if error:
            raise ValueError(error)
        if normalize_tdp(t) not in done:
            done.add(normalize_tdp(t))
            out.append(t)
    f = Path(village_path) if village_path is not None else require_locality()['VILLAGE_PATH']
    base = Path(input_dossier) if input_dossier is not None else require_locality()['INPUT_DOSSIER']
    with json_lock(f):
        if sheet_map is None:                     # giữ tờ đã khai: thon.json hỏng thì JsonHong (không ghi đè mất tờ của mọi thôn)
            read_json_for_edit(f)
            sheet_map = read_sheet_villages(f) if f.exists() else {}
        sheet_write = {}
        for k, v in sheet_map.items():
            name = next((t for t in out if normalize_tdp(t) == normalize_tdp(unit_name(str(k)))), None)
            list_sheet = read_sheet_range(v) if isinstance(v, str) else [normalize_sheet(x) for x in (v or []) if normalize_sheet(x)]
            if name and list_sheet:
                sheet_write[name] = list(dict.fromkeys(list_sheet))
        if old_village is None:
            old = {normalize_tdp(k): v for k, v in read_old_villages(f).items()}
        else:
            old = {}
            for k, v in old_village.items():
                name_old = {unit_name(c): (read_sheet_range(to) if isinstance(to, str) else [normalize_sheet(x) for x in (to or []) if normalize_sheet(x)])
                          for c, to in (v if isinstance(v, dict) else {}).items() if unit_name(c)}
                if name_old:
                    old[normalize_tdp(unit_name(str(k)))] = {c: list(dict.fromkeys(to)) for c, to in name_old.items()}
        old_write = {t: old[normalize_tdp(t)] for t in out if normalize_tdp(t) in old}
        write_json(f, {'thon': out, **({'to_ban_do': sheet_write} if sheet_write else {}), **({'thon_cu': old_write} if old_write else {})})
    for t in out:
        (base / t).mkdir(parents=True, exist_ok=True)
    return out


def commune_code_error(code):
    """'' khi mã ĐVHC cấp xã dùng được (đúng 5 chữ số, giữ số 0 đầu — Cẩm Lý 07519); ngược lại câu lỗi. Rỗng cũng là lỗi."""
    s = str(code or '').strip()
    if not s:
        return 'Chưa có mã xã'
    if not (s.isdigit() and len(s) == 5):
        return f'Mã xã "{s}" không đúng: cần đúng 5 chữ số theo danh mục đơn vị hành chính cấp xã (ví dụ 07519)'
    return ''


def _read_locality_json(f):
    try:
        d = json.loads(Path(f).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def read_commune_code(locality_path=None, locality=None):
    """Mã ĐVHC cấp xã của địa bàn (cột B báo cáo, mã CHUACOGIAY_<mã xã>_<tờ>_<thửa>): data/<tỉnh>/<xã>/dia_ban.json "ma_xa" (người dùng
    khai bằng nút ✎ Mã xã ở thanh bên, 05/11/2026) → dự phòng ADDRESS_2_LEVEL[địa bàn]['ma_xa'] (Cẩm Lý 07519 chạy tiếp không cần tạo
    file) → ''. Mã trong file sai (commune_code_error) coi như chưa có."""
    f = Path(locality_path) if locality_path is not None else globals().get('LOCALITY_PATH')   # chưa chọn địa bàn → chỉ còn dự phòng
    s = str(_read_locality_json(f).get('ma_xa') or '').strip() if f else ''
    if s and not commune_code_error(s):
        return s
    db = locality or globals().get('LOCALITY')
    return str((ADDRESS_2_LEVEL.get(db) or {}).get('ma_xa') or DEFAULT_COMMUNE_CODE.get(db) or '')


def save_commune_code(code, locality_path=None):
    """Ghi "ma_xa" vào dia_ban.json của địa bàn (giữ các khóa khác của file; json_lock + ghi tạm + os.replace). Mã sai → ValueError
    (commune_code_error), dia_ban.json hỏng → JsonHong; cả hai không ghi gì. Trả mã đã ghi."""
    s = str(code or '').strip()
    error = commune_code_error(s)
    if error:
        raise ValueError(error)
    f = Path(locality_path) if locality_path is not None else require_locality()['LOCALITY_PATH']
    with json_lock(f):
        d = read_json_for_edit(f)                # file hỏng → JsonHong, không ghi đè mất khai báo "da_lam"
        d['ma_xa'] = s
        write_json(f, d)
    return s


# Cấu hình khác của địa bàn trong dia_ban.json (12/11/2026, người dùng: trang quản trị địa bàn "đàng hoàng", thêm địa bàn không phải
# sửa code): "quy_doi_to" (hình dạng một mục của SHEET_CONVERSION), "dia_chi_2_cap" ({'xa_moi', 'tinh_moi', 'xa_cu', 'thon_doi'} — một mục
# của ADDRESS_2_LEVEL không kèm 'ma_xa'), "ten" ([tỉnh, xã] có dấu). Khóa có trong file (là dict / danh sách đúng kiểu) thì THAY HẲN mục
# trong hai bảng ở đầu file; không có khóa → dùng bảng trong code (Cẩm Lý, Việt Yên chạy như trước khi có file). Hai file dia_ban.json +
# thon.json là toàn bộ cấu hình địa bàn — bản đóng gói kèm đúng hai file này.
def _locality_file(locality=None, locality_path=None):
    """dia_ban.json của địa bàn `dia_ban` (None = địa bàn đang chọn) dưới DATA_ROOT; không xác định được → None."""
    if locality_path is not None:
        return Path(locality_path)
    g = globals()
    db = str(locality or g.get('LOCALITY') or '')
    if db and db == g.get('LOCALITY') and g.get('LOCALITY_PATH'):
        return Path(g['LOCALITY_PATH'])
    try:
        province, ward = _split_locality(db)
    except ValueError:
        return None
    return Path(g.get('DATA_ROOT') or PROJECT_ROOT) / 'data' / province / ward / LOCALITY_FILE


def _locality_key(key, kind, locality=None, locality_path=None):
    """Giá trị khóa `khoa` trong dia_ban.json của địa bàn nếu đúng kiểu `kieu`; không có file / file hỏng / sai kiểu → None."""
    f = _locality_file(locality, locality_path)
    v = _read_locality_json(f).get(key) if f else None
    return v if isinstance(v, kind) else None


def convert_sheet(locality=None, locality_path=None):
    """Bảng quy đổi tờ GCN → tờ BĐĐC của địa bàn (None = đang chọn): dia_ban.json "quy_doi_to" (kể cả {} — đã khai "không có bảng") →
    SHEET_CONVERSION[địa bàn] → None. Người gọi chỉ đọc, không sửa dict trả về."""
    v = _locality_key('quy_doi_to', dict, locality, locality_path)
    return v if v is not None else SHEET_CONVERSION.get(str(locality or globals().get('LOCALITY') or ''))


def two_level_address(locality=None, locality_path=None):
    """Cấu hình địa chỉ 2 cấp của địa bàn (None = đang chọn): dia_ban.json "dia_chi_2_cap" → ADDRESS_2_LEVEL[địa bàn] → None (địa bàn
    không cấu hình: cột B / Q tra bảng 2 cấp Việt Yên như trước)."""
    v = _locality_key('dia_chi_2_cap', dict, locality, locality_path)
    return v if v is not None else ADDRESS_2_LEVEL.get(str(locality or globals().get('LOCALITY') or ''))


def _edit_locality_json(function, locality_path=None):
    """Đọc-sửa-ghi dia_ban.json dưới json_lock: ham(dict) sửa tại chỗ; file hỏng → JsonHong, không ghi (như save_commune_code)."""
    f = Path(locality_path) if locality_path is not None else require_locality()['LOCALITY_PATH']
    with json_lock(f):
        d = read_json_for_edit(f)
        function(d)
        write_json(f, d)


def _sheet_number(v, name, smallest=None):
    try:
        number = int(str(v).strip())
    except (TypeError, ValueError):
        raise ValueError(f'{name} "{v}" không phải số nguyên') from None
    if smallest is not None and number < smallest:
        raise ValueError(f'{name} phải từ {smallest} trở lên, nhận {number}')
    return number


def _sheet_range(m, row):
    """Một dòng khoảng tờ {'to_tu', 'to_den', 'cong'} đã kiểm (tờ từ ≥ 1, tờ đến ≥ tờ từ, cộng là số nguyên)."""
    if not isinstance(m, dict):
        raise ValueError(f'{row}: không đúng dạng')
    from_value, to = _sheet_number(m.get('to_tu'), f'{row}: tờ từ', 1), _sheet_number(m.get('to_den'), f'{row}: tờ đến', 1)
    if to < from_value:
        raise ValueError(f'{row}: tờ đến ({to}) nhỏ hơn tờ từ ({from_value})')
    return {'to_tu': from_value, 'to_den': to, 'cong': _sheet_number(m.get('cong') or 0, f'{row}: số cộng')}


def normalize_sheet_conversion(table):
    """Bảng quy đổi tờ người khai → dạng ghi vào dia_ban.json; sai → ValueError nêu dòng. Hai kiểu, không dùng lẫn: "mac_dinh" (một
    bảng cho cả địa bàn: các khoảng tờ từ–đến cộng thêm) hoặc "xa_cu" (mỗi xã cũ một hoặc nhiều khoảng không giao nhau + "to_doi_thua"
    tờ đã đánh lại số thửa, kèm "xa_moi" tên xã mới và "thon_xa_cu" thôn → xã cũ mặc định). Không khoảng nào → {} ("không có bảng":
    V để trống)."""
    if not isinstance(table, dict):
        raise ValueError('Bảng quy đổi tờ không đúng dạng')
    default, old_commune = table.get('mac_dinh') or [], table.get('xa_cu') or []
    if not isinstance(default, list) or not isinstance(old_commune, list):
        raise ValueError('Bảng quy đổi tờ không đúng dạng')
    if default and old_commune:
        raise ValueError('Chọn một kiểu: một bảng chung cho cả địa bàn, hoặc theo từng xã cũ')
    if default:
        return {'mac_dinh': [_sheet_range(m, f'Dòng {i}') for i, m in enumerate(default, 1)]}
    if not old_commune:
        return {}
    item, range = [], {}
    for i, m in enumerate(old_commune, 1):
        name = unit_name(m.get('ten') if isinstance(m, dict) else '')
        if not name:
            raise ValueError(f'Dòng {i}: chưa có tên xã cũ')
        row = _sheet_range(m, f'Dòng {i} ({name})')
        for from_value, to in range.setdefault(normalize_tdp(name), []):
            if row['to_tu'] <= to and from_value <= row['to_den']:
                raise ValueError(f'Dòng {i}: xã cũ "{name}" khai hai lần với khoảng tờ giao nhau')
        range[normalize_tdp(name)].append((row['to_tu'], row['to_den']))
        change = m.get('to_doi_thua') or []
        change = read_sheet_range(change) if isinstance(change, (str, list, tuple)) else []
        item.append({'ten': name, **row,
                    **({'to_doi_thua': [int(t) if t.isdigit() else t for t in change]} if change else {})})
    out = {'xa_cu': item}
    if unit_name(table.get('xa_moi') or ''):
        out = {'xa_moi': unit_name(table['xa_moi']), **out}
    village = table.get('thon_xa_cu') or {}
    if not isinstance(village, dict):
        raise ValueError('Bảng thôn → xã cũ không đúng dạng')
    village_write = {}
    for t, x in village.items():
        t, x = unit_name(t), unit_name(x)
        if not t or not x:
            continue
        use = next((m['ten'] for m in item if normalize_tdp(m['ten']) == normalize_tdp(x)), None)
        if use is None:
            raise ValueError(f'Thôn "{t}": xã cũ "{x}" không có trong bảng xã cũ')
        village_write[t] = use
    if village_write:
        out['thon_xa_cu'] = village_write
    return out


def save_sheet_conversion(table, locality_path=None):
    """Ghi "quy_doi_to" vào dia_ban.json (normalize_sheet_conversion; giữ các khóa khác). bang None → bỏ khóa (về bảng trong code nếu có).
    Sai → ValueError, file hỏng → JsonHong; cả hai không ghi gì. Trả bảng đã ghi (None khi bỏ khóa)."""
    new = None if table is None else normalize_sheet_conversion(table)
    _edit_locality_json(lambda d: d.pop('quy_doi_to', None) if new is None else d.__setitem__('quy_doi_to', new), locality_path)
    return new


def normalize_two_level_address(cfg):
    """Cấu hình địa chỉ 2 cấp người khai → dạng ghi vào dia_ban.json; sai → ValueError. 'xa_moi' / 'tinh_moi' kèm chữ cấp ("Xã Cẩm Lý",
    "Thành phố Bắc Ninh" — bắt buộc cả hai); 'xa_cu' danh sách tên xã cũ (bỏ trùng); 'thon_doi' {thôn cũ: thôn mới} — thôn cũ tách về
    nhiều thôn mới (13/11/2026, Hoàng Lạt cũ → Vũ Xá + Hoàng Lạt) thì giá trị là danh sách [thôn mới, …] (bỏ trùng; còn một thì ghi chuỗi)."""
    if not isinstance(cfg, dict):
        raise ValueError('Cấu hình địa chỉ 2 cấp không đúng dạng')
    commune, province = unit_name(cfg.get('xa_moi') or ''), unit_name(cfg.get('tinh_moi') or '')
    if not _first_level(commune, COMMUNE_LEVEL):
        raise ValueError(f'Tên xã / phường mới phải bắt đầu bằng {", ".join(COMMUNE_LEVEL)} (ví dụ "Xã Cẩm Lý")')
    if not _first_level(province, PROVINCE_LEVEL):
        raise ValueError(f'Tên tỉnh / thành phố mới phải bắt đầu bằng {", ".join(PROVINCE_LEVEL)} (ví dụ "Thành phố Bắc Ninh")')
    old_commune, village_change = cfg.get('xa_cu') or [], cfg.get('thon_doi') or {}
    if not isinstance(old_commune, list) or not isinstance(village_change, dict):
        raise ValueError('Cấu hình địa chỉ 2 cấp không đúng dạng')
    items = list({normalize_tdp(x): unit_name(x) for x in old_commune if isinstance(x, str) and unit_name(x)}.values())
    change = {}
    for k, v in village_change.items():
        new = list({normalize_tdp(x): unit_name(x) for x in ([v] if isinstance(v, str) else v if isinstance(v, list) else [])
                    if isinstance(x, str) and unit_name(x)}.values())
        if unit_name(k) and new:
            change[unit_name(k)] = new[0] if len(new) == 1 else new
    return {'xa_moi': commune, 'tinh_moi': province, 'xa_cu': items, 'thon_doi': change}


def save_two_level_address(cfg, locality_path=None):
    """Ghi "dia_chi_2_cap" vào dia_ban.json (normalize_two_level_address; giữ các khóa khác). cfg None → bỏ khóa. Trả cấu hình đã ghi."""
    new = None if cfg is None else normalize_two_level_address(cfg)
    _edit_locality_json(lambda d: d.pop('dia_chi_2_cap', None) if new is None else d.__setitem__('dia_chi_2_cap', new), locality_path)
    return new


def save_name(province, commune, locality_path=None):
    """Ghi tên có dấu của địa bàn vào dia_ban.json ("ten": [tỉnh, xã] — đi theo thư mục địa bàn sang máy khác, khác tên nhớ riêng từng
    máy ở data/cau_hinh.json). Tên rỗng → ValueError. Trả (tỉnh, xã) đã ghi."""
    name = (unit_name(province), unit_name(commune))
    if not all(name):
        raise ValueError('Tên tỉnh / thành phố và tên xã / phường không được để trống')
    _edit_locality_json(lambda d: d.__setitem__('ten', list(name)), locality_path)
    return name


def ocr_unit(tdp='', locality=None, tdp_list=()):
    """Đơn vị OCR theo ô "Thôn / TDP" của thanh bên: tên thôn / tổ; '' ("(cả xã)") → tổ trong tdp_ds (danh sách TDP của địa bàn, từ
    kết quả Bước 1) trùng tên thư mục phường khi bỏ dấu (xã 2 cấp: TDP "Cẩm Lý" là cả xã cam_ly), không có
    thì tên thư mục phường ('cam_ly'). Không lấy tên có dấu đã nhớ trong data/cau_hinh.json: tên đó riêng từng máy (chỉ máy tạo địa
    bàn có) — hai máy ra hai thư mục nguồn cho cùng phiên ocr_<…> (rà soát RV-2, 30/10/2026)."""
    t = unit_name(tdp)
    if t:
        return t
    db = locality or globals().get('LOCALITY')
    if not db:
        raise ValueError('Chưa chọn địa bàn — không biết tên phường/xã làm đơn vị OCR')
    code = str(db).replace('\\', '/').rstrip('/').split('/')[-1]
    return next((unit_name(x) for x in tdp_list if normalize_name(x) == code and not unit_error(x)), code)


def ocr_session_of(unit):
    """Mã phiên OCR lâu dài của đơn vị: 'ocr_' + tên bỏ dấu, chữ thường, khoảng trắng → '_' ('Bích Động' → 'ocr_bich_dong').
    Một hàm duy nhất cho giao diện, Bước 0, Bước 4. Tên không hợp lệ (unit_error) → ValueError."""
    return OCR_SESSION_PREFIX + normalize_name(_need_unit(unit))


def other_unit_of_session(td, unit):
    """Phiên OCR (td: batch_folder) đã là phiên của đơn vị KHÁC don_vi (manifest.json "don_vi", so bằng normalize_tdp) → tên đơn vị đó;
    chưa có manifest, manifest không ghi đơn vị (lệnh cũ --dot) hay cùng đơn vị → ''. Hai tên chỉ khác dấu / ký tự ('Xuân Đông' và
    'Xuân Động', 'Tổ 1' và 'Tổ-1') ra cùng mã phiên ocr_<…> nhưng là hai thư mục nguồn: không dùng chung một phiên (rà soát RV-1)."""
    import json
    try:
        old = json.loads(Path(td['MANIFEST']).read_text(encoding='utf-8')).get('don_vi') or ''
    except (OSError, ValueError, AttributeError):
        return ''
    return old if isinstance(old, str) and normalize_tdp(old) != normalize_tdp(unit) else ''


def ocr_source_folder(unit, input_dossier=None):
    """Thư mục chứa hồ sơ quét của đơn vị: dau_vao/ho_so_quet/<tên đơn vị>/ (tên có dấu, NFC) — mỗi hồ sơ một thư mục <Mã>/."""
    base = Path(input_dossier) if input_dossier is not None else require_locality()['INPUT_DOSSIER']
    return base / _need_unit(unit)


DKDD_SESSION_PREFIX = 'ddk_'


def dkdd_session_of(unit):
    """Mã phiên OCR đơn đăng ký đất đai (chưa có GCN) của đơn vị: 'ddk_' + tên dạng mã ('An Đức' → 'ddk_an_duc') — phiên riêng, tách
    khỏi phiên GCN ocr_<…> (người dùng chốt 05/11/2026). Tên không hợp lệ → ValueError."""
    return DKDD_SESSION_PREFIX + normalize_name(_need_unit(unit))


def dkdd_source_folder(unit, input_form=None):
    """Thư mục đơn ĐKĐĐ đã ký + CCCD quét của đơn vị: dau_vao/bieu_mau_da_ky/<tên đơn vị>/ — mỗi hồ sơ một thư mục con (tên tùy ý,
    Bước 4 --loai ddk đổi thành CHUACOGIAY_<mã xã>_<tờ>_<thửa>)."""
    base = Path(input_form) if input_form is not None else require_locality()['INPUT_SIGNED_FORMS']
    return base / _need_unit(unit)


def dkdd_status(unit):
    """Hồ sơ đơn ĐKĐĐ chưa có GCN trong dau_vao/bieu_mau_da_ky/<đơn vị>/ (giao diện hiện trước khi bấm OCR, Bước 4 --loai ddk) →
    {'don_vi', 'phien' (ddk_<…>), 'folder', 'ma_xa', 'ho_so' {tên thư mục con: số file PDF / ảnh}, 'da_ocr' {tên: [phiên]} (thư mục đã
    mang mã CHUACOGIAY_… / DDK_CHUA_RO_… có JSON ở phiên nào của địa bàn), 'chua_ocr' [tên], 'roi' [file nằm rời], 'trong' [thư mục không
    có file]}. Chỉ trên máy."""
    unit = _need_unit(unit)
    folder = dkdd_source_folder(unit)
    item = sorted(folder.iterdir()) if folder.is_dir() else []
    files = [f.relative_to(folder).as_posix() for p in item for f in ([p] if p.is_file() else p.rglob('*')) if f.is_file()]
    return dkdd_status_from_file(unit, folder, read_commune_code(), files, lambda has_code: ocr_done_dossier(only_code=has_code),
                                 [p.name for p in item if p.is_dir()])


def dkdd_status_from_file(unit, folder, commune_code, files, done_ocr_of, subfolder=()):
    """Phần tính của dkdd_status, không đọc đĩa — dùng chung cho thư mục trên máy và bảng hồ sơ quét của máy chủ trung tâm
    (trung_tam/may_tho.py): files = đường dẫn tương đối ('<thư mục con>/…/x.pdf', file rời 'x.pdf') của mọi file trong thư mục đơn của
    đơn vị, theo thứ tự hiện; da_ocr_cua([tên thư mục mang mã]) → như ocr_done_dossier(chi_ma=…); thu_muc_con: tên mọi thư mục con (kể cả
    thư mục không có file nào — vào 'trong')."""
    from ocr import don_dkdd, ingest
    out = {'don_vi': unit, 'phien': dkdd_session_of(unit), 'thu_muc': str(folder), 'ma_xa': commune_code, 'ho_so': {}, 'da_ocr': {},
           'chua_ocr': [], 'roi': [], 'trong': []}
    remove = {'_goc', ingest.MERGED_IMAGE_FOLDER, ingest.SKIPPED_FOLDERS}
    count = {t: 0 for t in subfolder if not t.startswith(('_', '.'))}
    for rel in files:
        first, *remaining = str(rel).replace('\\', '/').split('/')
        if not remaining:
            if not first.startswith(('.', '~$')):
                out['roi'].append(first)
            continue
        if first.startswith(('_', '.')):
            continue
        count.setdefault(first, 0)
        if not remaining[-1].startswith(('.', '~$')) and not (remove & set(remaining)) and (remaining[-1].lower().endswith('.pdf') or ingest.is_image(remaining[-1])):
            count[first] += 1
    for name, n in count.items():
        (out['ho_so'].__setitem__(name, n) if n else out['trong'].append(name))
    has_code = [t for t in out['ho_so'] if don_dkdd.is_ddk_code(t) or t.startswith(don_dkdd.TEMP_CODE_PREFIX)]
    done = done_ocr_of(has_code) if has_code else {}
    out['da_ocr'] = {t: [x['phien'] for x in done[dossier_code_key(t)]] for t in has_code if dossier_code_key(t) in done}
    out['chua_ocr'] = [t for t in out['ho_so'] if t not in out['da_ocr']]
    return out


@loi_rust.choose('khoa_ma_ho_so')
def dossier_code_key(code):
    """Khóa so khớp một mã hồ sơ giữa nguồn và các phiên: tên thư mục hồ sơ (ingest.dossier_folder_name) dạng NFC, không phân biệt
    hoa/thường (NTFS, Drive qua vùng tạm Windows)."""
    from ocr import ingest
    return ingest.dossier_folder_name(nfc(code)).casefold()


def ocr_done_dossier(only_code=None, batch_dir=None):
    """Hồ sơ đã có kết quả OCR (JSON hồ sơ ho_so/<Mã>/<tên>.json; không tính _xong.json / _tk.json của phiên nhiều máy) trong MỌI
    phiên của địa bàn → {dossier_code_key: [{'phien', 'folder' (tên thư mục <Mã>), 'json' [tên], 'pdf' {tên: (kích thước, md5 | None)}}]}
    theo tên phiên. Kết quả đã dời vào _cu_<giờ>/ (Ép chạy lại) không tính; hồ sơ lỗi khi OCR (không có JSON) không tính.
    chi_ma: chỉ xét các mã này (None = mọi mã). Duyệt dot/*/ho_so/<Mã>/ (md5 luôn None)."""
    only = None if only_code is None else {dossier_code_key(m) for m in only_code}
    out = {}

    def write(session, folder, file):
        js = sorted(t for t, _ in file if t.lower().endswith('.json') and not t.startswith('_'))
        if js:
            out.setdefault(dossier_code_key(folder), []).append(
                {'phien': session, 'thu_muc': folder, 'json': js, 'pdf': {t: v for t, v in file if t.lower().endswith('.pdf')}})

    def need(name):
        return not name.startswith('_') and (only is None or dossier_code_key(name) in only)
    base = Path(batch_dir) if batch_dir is not None else require_locality()['BATCH_DIR']
    if not base.is_dir():
        return out
    for ph in sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith('_')):
        if not (ph / 'ho_so').is_dir():
            continue
        for d in sorted(x for x in (ph / 'ho_so').iterdir() if x.is_dir() and need(x.name)):
            write(ph.name, d.name, [(f.name, (f.stat().st_size, None)) for f in d.iterdir() if f.is_file()])
    return out


def unit_status(unit):
    """Hồ sơ trong thư mục nguồn của đơn vị và phần chưa OCR (giao diện hiện trước khi bấm OCR, Bước 0) → {'don_vi', 'phien',
    'folder', 'ho_so' {Mã: [đường dẫn tương đối]}, 'sai' [(đường dẫn, lý do)], 'zip' [đường dẫn], 'da_ocr' {Mã: [phiên]},
    'chua_ocr' [Mã], 'chua_xong' {Mã: số trang chưa OCR được}, 'thay' {Mã: [đường dẫn]}, 'anh' {Mã: số ảnh chờ ghép}}. 'anh': ảnh chụp Bước 4 sẽ ghép thành PDF (ingest.merge_image_tree) — hồ sơ của chúng tính vào 'ho_so' như đã có PDF ghép. 'chua_xong': hồ sơ đã OCR ở chính phiên
    ocr_<đơn vị> mà còn trang lỗi (tong_ket.json 'ho_so_chua_xong' — không đọc JSON hồ sơ; rà soát RV-4): OCR mới OCR lại chúng (vẫn
    nằm trong 'da_ocr'). 'thay': hồ sơ đã OCR (trừ 'chua_xong') mà nguồn có PDF bản đã OCR không có (so theo tên — bổ sung GT sau khi
    đã OCR…): OCR mới bỏ qua hồ sơ đó (Bước 4 so thêm nội dung)."""
    import json
    unit = _need_unit(unit)
    folder = ocr_source_folder(unit)
    session = ocr_session_of(unit)
    files = [p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()] if folder.is_dir() else []

    def summary_of():
        try:
            return json.loads(batch_folder(session)['SUMMARY'].read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}
    return unit_status_from_file(unit, session, folder, files, lambda code: ocr_done_dossier(only_code=code), summary_of)


def unit_status_from_file(unit, session, folder, files, done_ocr_of, summary_of):
    """Phần tính của unit_status, không đọc đĩa — dùng chung cho thư mục trên máy và bảng hồ sơ quét của máy chủ
    trung tâm (trung_tam/may_tho.py): files = đường dẫn tương đối mọi file trong nguồn của đơn vị; da_ocr_cua([mã]) → như
    ocr_done_dossier(chi_ma=…); tong_ket_cua() → nội dung tong_ket.json của phiên ({} khi không có / hỏng), chỉ gọi khi phiên có hồ sơ đã
    OCR của nguồn. Ảnh có mã tính vào hồ sơ như PDF sẽ ghép."""
    from ocr import ingest
    dossier, wrong, zips = ingest.analyze_source(files)
    image = ingest.image_merge_plan(files)[0]
    for tm, code, kind in image:                     # ảnh Bước 4 sẽ ghép thành PDF: tính vào hồ sơ ngay (chưa OCR thì OCR luôn lần này)
        pdf = f'{tm}/{ingest.dossier_folder_name(code)} - {kind}.pdf'.lstrip('/')
        if pdf not in dossier.get(code, []):
            dossier.setdefault(code, []).append(pdf)
    done = done_ocr_of(list(dossier)) if dossier else {}
    done_ocr = {code: [x['phien'] for x in done[dossier_code_key(code)]] for code in dossier if dossier_code_key(code) in done}
    account = summary_of() if any(session in ps for ps in done_ocr.values()) else {}
    cx = {dossier_code_key(m): n for m, n in ((account if isinstance(account, dict) else {}).get('ho_so_chua_xong') or {}).items()}
    pending = {code: cx[dossier_code_key(code)] for code, ps in done_ocr.items() if session in ps and dossier_code_key(code) in cx}
    replace = {}
    for code in done_ocr:
        map = {t.casefold() for x in done[dossier_code_key(code)] for t in x['pdf']}
        new = [rel for rel in dossier[code] if ingest.destination_name(rel).casefold() not in map] if map and code not in pending else []
        if new:
            replace[code] = new
    return {'don_vi': unit, 'phien': session, 'thu_muc': folder, 'ho_so': dossier, 'sai': wrong, 'zip': zips,
            'da_ocr': done_ocr, 'chua_ocr': [code for code in dossier if code not in done_ocr], 'chua_xong': pending, 'thay': replace,
            'anh': {code: sum(len(v) for (_, m, _), v in image.items() if m == code) for _, code, _ in image}}


def map_set_folder(code_set, input_map=None, map_dir=None):
    """Thư mục của một BỘ bản đồ (bộ của một xã cũ…) — nơi duy nhất ghép mã bộ vào đường dẫn.
    → {'DGN': file .dgn của bộ, 'JSON': tờ đã đọc, 'RAW': cache đọc DGN}. File PID MicroStation (microstation_<pid>.pid) nằm trong JSON."""
    inp = Path(input_map) if input_map is not None else require_locality()['INPUT_MAP']
    out = Path(map_dir) if map_dir is not None else require_locality()['MAP_DIR']
    return {'DGN': inp / str(code_set), 'JSON': out / str(code_set), 'RAW': out / str(code_set) / 'raw'}


def read_map_set(map_dir=None):
    """Đọc ban_do/bo_ban_do.json → {'chinh': mã hoặc None, 'bo': {mã: {'ten', 'mau'}}} (bộ theo thứ tự ghi).
    Thư mục con có JSON tờ mà chưa ghi trong file cũng được thêm (tên hiển thị = tên thư mục). Bộ chính thiếu hoặc không còn
    → bộ đầu tiên."""
    out = Path(map_dir) if map_dir is not None else require_locality()['MAP_DIR']
    f = out / MAP_SET_FILE
    d = {}
    if f.exists():
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            pass
    has_sheet = [p.name for p in sorted(out.iterdir()) if p.is_dir() and any(p.glob('*.json'))] if out.exists() else []
    return map_set_from(d, has_sheet)


def map_set_from(d, folder_has_sheet):
    """Cấu hình bộ bản đồ từ nội dung bo_ban_do.json (d; {} khi chưa có) và tên các thư mục con của ban_do/ có tờ JSON (theo thứ
    tự tên). Bỏ thư mục raw/, sao_luu/, _…
    Bộ có ghi "xa_cu" (tên xã cũ của SHEET_CONVERSION mà bộ thuộc về, '' = không thuộc xã cũ nào — cách xem tờ 2 cấp của trang Bản đồ) thì giữ."""
    cfg = {'chinh': None, 'bo': {}}
    try:
        cfg = {'chinh': d.get('chinh'), 'bo': {str(k): {'ten': v.get('ten') or str(k), 'mau': v.get('mau') or MAP_SET_COLORS[0],
                                                        **({'xa_cu': nfc(v['xa_cu'])} if isinstance(v.get('xa_cu'), str) else {})}
                                               for k, v in (d.get('bo') or {}).items()}}
    except AttributeError:
        pass
    for name in folder_has_sheet:
        if name not in ('raw', 'sao_luu') and not name.startswith('_'):
            cfg['bo'].setdefault(name, {'ten': name, 'mau': MAP_SET_COLORS[len(cfg['bo']) % len(MAP_SET_COLORS)]})
    if cfg['chinh'] not in cfg['bo']:
        cfg['chinh'] = next(iter(cfg['bo']), None)
    return cfg


def default_map_set(locality=None, root=None):
    """(mã, tên hiển thị) của bộ nhận dữ liệu khi địa bàn chưa có bộ nào (chuyển bố cục phẳng cũ; đọc .dgn khi chưa tạo bộ): bộ bản đồ
    đặt theo xã nên lấy thư mục xã của địa bàn và tên có dấu của xã — 'bac_ninh/cam_ly' → ('cam_ly', 'Cẩm Lý')."""
    locality = locality or require_locality()['LOCALITY']
    return _split_locality(locality)[1], accented_name(locality, root=root)[1]


def write_map_set(cfg, map_dir=None):
    """Ghi cấu hình bộ bản đồ vào ban_do/bo_ban_do.json (json_lock + ghi tạm + os.replace)."""
    out = Path(map_dir) if map_dir is not None else require_locality()['MAP_DIR']
    with json_lock(out / MAP_SET_FILE):
        write_json(out / MAP_SET_FILE, cfg, indent=2)


def edit_map_set(function, map_dir=None):
    """Đọc-sửa-ghi bo_ban_do.json dưới json_lock: cấu hình (như read_map_set) → ham(cấu hình) sửa tại chỗ → ghi lại. → (cấu hình mới,
    giá trị ham trả). File hỏng → JsonHong, không gọi ham, không ghi (read_map_set vẫn đọc thành cấu hình mặc định để hiện trang)."""
    out = Path(map_dir) if map_dir is not None else require_locality()['MAP_DIR']
    f = out / MAP_SET_FILE
    with json_lock(f):
        d = read_json_for_edit(f)
        has_sheet = [p.name for p in sorted(out.iterdir()) if p.is_dir() and any(p.glob('*.json'))] if out.exists() else []
        cfg = map_set_from(d, has_sheet)
        result = function(cfg)
        write_map_set(cfg, out)
    return cfg, result


def require_locality():
    """Dict đường dẫn hiện hành, hoặc SystemExit rõ ràng khi chưa chọn địa bàn."""
    g = globals()
    if not g.get('LOCALITY'):
        raise SystemExit('✗ Chưa chọn địa bàn: thêm --dia-ban <tinh>/<phuong> (ví dụ bac_ninh/viet_yen), đặt biến GTDD_DIA_BAN, '
                         f'hoặc chọn ở ô Địa bàn làm việc đầu trang của giao diện (ghi vào data/{CONFIG_FILE_NAME}). Địa bàn đã có: {list_localities() or "chưa có"}')
    return {k: g[k] for k in ('LOCALITY', 'LOCALITY_DIR', 'INPUT_DIR', 'INPUT_EXCEL', 'INPUT_DOSSIER', 'INPUT_MAP',
                               'INPUT_SIGNED_FORMS', 'MAP_DIR', 'MAP_SET', 'MAP_BACKUP', 'MAP_JOURNAL', 'TRACKING_DIR',
                               'TRACKING_PATH', 'TRACKING_BACKUP', 'BATCH_DIR', 'DAILY_REPORT_DIR', 'DAILY_REPORT_PATH',
                               'VILLAGE_PATH', 'LOCALITY_PATH', 'OCR_REPORT_DIR', 'INTAKE_DIR', 'FORM_ENTRY_DIR')}


def set_locality(locality, root=None, root_template=None, save=False):
    """Đổi địa bàn đang làm cho tiến trình này (cập nhật mọi hằng của module); luu=True ghi vào data/cau_hinh.json.
    Test gọi với root=tmp, root_mau=PROJECT_ROOT để dùng dữ liệu tạm nhưng mẫu thật."""
    r = Path(root) if root else PROJECT_ROOT
    globals().update(paths(r, locality, root_template=root_template))
    globals()['DATA_ROOT'] = r
    globals()['TEMPLATE_ROOT'] = Path(root_template) if root_template else r
    if save and locality:
        save_locality(locality, r)
    return globals().get('LOCALITY')


def locality_name(root=None):
    """Tên có dấu gõ lúc tạo địa bàn, để giao diện hiện thay tên thư mục: {'bac_ninh/cam_ly': ('Bắc Ninh', 'Cẩm Lý')}
    (data/cau_hinh.json["ten_dia_ban"]; địa bàn tạo bằng tên không dấu thì không có)."""
    import json
    f = Path(root or DATA_ROOT) / 'data' / CONFIG_FILE_NAME
    try:
        m = json.loads(f.read_text(encoding='utf-8')).get('ten_dia_ban') or {}
        return {k: tuple(v) for k, v in m.items() if isinstance(v, list) and len(v) == 2}
    except (OSError, ValueError, AttributeError):
        return {}


# Tên có dấu chuẩn khi data/cau_hinh.json chưa nhớ tên của địa bàn (tạo bằng tên không dấu, data/ chép từ máy khác) — 03/11/2026:
# tỉnh / thành phố theo đơn vị hành chính từ 01/7/2025 kèm tên tỉnh cũ (thư mục tạo trước sáp nhập); xã / phường đã gặp trong dự án.
STANDARD_PROVINCE_NAME = {normalize_name(t): t for t in (
    'Hà Nội', 'Huế', 'Lai Châu', 'Điện Biên', 'Sơn La', 'Lạng Sơn', 'Quảng Ninh', 'Thanh Hóa', 'Nghệ An', 'Hà Tĩnh', 'Cao Bằng',
    'Tuyên Quang', 'Lào Cai', 'Thái Nguyên', 'Phú Thọ', 'Bắc Ninh', 'Hưng Yên', 'Hải Phòng', 'Ninh Bình', 'Quảng Trị', 'Đà Nẵng',
    'Quảng Ngãi', 'Gia Lai', 'Khánh Hòa', 'Lâm Đồng', 'Đắk Lắk', 'Hồ Chí Minh', 'Đồng Nai', 'Tây Ninh', 'Cần Thơ', 'Vĩnh Long',
    'Đồng Tháp', 'Cà Mau', 'An Giang',
    'Hà Giang', 'Yên Bái', 'Bắc Kạn', 'Hòa Bình', 'Vĩnh Phúc', 'Bắc Giang', 'Thái Bình', 'Hải Dương', 'Hà Nam', 'Nam Định',
    'Quảng Bình', 'Thừa Thiên Huế', 'Quảng Nam', 'Kon Tum', 'Bình Định', 'Phú Yên', 'Ninh Thuận', 'Đắk Nông', 'Bình Thuận',
    'Bình Phước', 'Bình Dương', 'Bà Rịa - Vũng Tàu', 'Long An', 'Tiền Giang', 'Bến Tre', 'Trà Vinh', 'Hậu Giang', 'Sóc Trăng',
    'Bạc Liêu', 'Kiên Giang')}
STANDARD_COMMUNE_NAME = {f'{normalize_name(t)}/{normalize_name(x)}': x for t, communes in {
    'Bắc Ninh': ('Cẩm Lý', 'Việt Yên', 'Tự Lạn', 'Nếnh', 'Vân Hà'),
}.items() for x in communes}


def _first_level(owner, items_level):
    """Chữ cấp đơn vị đứng đầu chuỗi: ('Xã Cẩm Lý', CAP_XA) → 'Xã'; ('Thành phố Bắc Ninh', PROVINCE_LEVEL) → 'Thành phố'; không có → ''."""
    t = ' '.join(nfc(owner).split()).lower()
    return next((c for c in items_level if t.startswith(c.lower() + ' ')), '')


def commune_level_name(locality, locality_path=None):
    """'Xã' / 'Phường' / 'Đặc khu' của địa bàn 'bac_ninh/cam_ly': chữ đầu của 'xa_moi' trong Địa chỉ 2 cấp của địa bàn
    (dia_ban.json — locality_path khi cây dữ liệu không phải DATA_ROOT đang chọn, vd day_len --goc — rồi ADDRESS_2_LEVEL[địa bàn];
    'Xã Cẩm Lý' → 'Xã' — cùng nguồn với dòng Kính gửi của đơn, don_word.longitude_send_default). Địa bàn không có cấu hình → ''
    (thanh bên ghi chung "Phường / xã", dòng thôn ghi "Thôn / TDP")."""
    return _first_level((two_level_address(locality, locality_path) or {}).get('xa_moi'), COMMUNE_LEVEL) if locality else ''


def village_owner(commune_level_name=''):
    """Chữ gọi thôn GIỮA CÂU theo cấp của địa bàn (28/11/2026, người dùng: "đơn vị hành chính là phường thì phải là tổ dân phố (TDP)
    chứ không phải là thôn", "đổi những chỗ như vậy sang tdp, cả phường đối với phường, đối với xã thì để là thôn, cả xã"): 'Phường' →
    'TDP', 'Đặc khu' → 'thôn / TDP', 'Xã' và chưa biết cấp → 'thôn' (câu cũ giữ nguyên). Giao diện: cap-don-vi.ts chuThonNho; Rust:
    loi::thon::village_owner."""
    return {'Phường': 'TDP', 'Đặc khu': 'thôn / TDP'}.get(commune_level_name or '', 'thôn')


def first_village_owner(commune_level_name=''):
    """Như village_owner, ĐẦU CÂU / đầu nhãn: 'Thôn' / 'TDP' / 'Thôn / TDP'."""
    t = village_owner(commune_level_name)
    return t[:1].upper() + t[1:]


def whole_commune_owner(commune_level_name=''):
    """'cả phường' khi địa bàn là phường, 'cả đặc khu' khi là đặc khu (#1677 — đặc khu không gọi là xã), còn lại 'cả xã'
    (như "(cả xã)" của ô Thôn / TDP). Giao diện: cap-don-vi.ts chuCaXa; Rust: loi::thon::chu_ca_xa."""
    return {'Phường': 'cả phường', 'Đặc khu': 'cả đặc khu'}.get(commune_level_name or '', 'cả xã')


def province_level_name(locality):
    """'Thành phố' / 'Tỉnh' của tỉnh chứa địa bàn (nhận 'bac_ninh/cam_ly' hoặc mã tỉnh 'bac_ninh'): chữ đầu của 'tinh_moi' của địa bàn đó
    trong ADDRESS_2_LEVEL ('Thành phố Bắc Ninh' → 'Thành phố'); địa bàn chưa cấu hình thì theo một địa bàn đã cấu hình cùng tỉnh (cấp là
    của tỉnh, không của xã — ô tỉnh không đổi chữ khi đổi xã). Tỉnh chưa có địa bàn nào cấu hình → '' (thanh bên ghi chung)."""
    db = str(locality or '')
    province = db.split('/')[0]
    hardware_province = dict.fromkeys([*ADDRESS_2_LEVEL, *list_localities(globals().get('DATA_ROOT'))])     # cả địa bàn khai trong dia_ban.json
    response_staff = [db, *(k for k in hardware_province if k.split('/')[0] == province)] if province else []
    return next((c for c in (_first_level((two_level_address(k) or {}).get('tinh_moi'), PROVINCE_LEVEL) for k in response_staff) if c), '')


def accented_name(locality, name=None, root=None):
    """(tỉnh, phường) để giao diện hiện cho 'bac_ninh/cam_ly': tên gõ lúc tạo (ten_dia_ban — truyền sẵn qua ten khi gọi nhiều lần), không
    có thì bảng tên chuẩn (STANDARD_PROVINCE_NAME / STANDARD_COMMUNE_NAME) → ('Bắc Ninh', 'Cẩm Lý'); phần không có trong bảng giữ mã thư mục. Tên khai
    trong dia_ban.json của địa bàn ("ten", save_name — 12/11/2026) đứng trước cả ba: đi theo thư mục địa bàn, máy nào cũng hiện như nhau."""
    try:
        f = Path(root) / 'data' / Path(*_split_locality(locality)) / LOCALITY_FILE if root else None
    except ValueError:
        f = None
    inside_file = _locality_key('ten', list, locality, f) or []
    if len(inside_file) == 2 and all(isinstance(x, str) and x.strip() for x in inside_file):
        return tuple(inside_file)
    name = locality_name(root) if name is None else name
    if locality in name:
        return name[locality]
    province, _, commune = str(locality).partition('/')
    return STANDARD_PROVINCE_NAME.get(province, province), STANDARD_COMMUNE_NAME.get(locality, commune)


def save_locality_name(locality, province, ward, root=None):
    """Ghi tên có dấu của địa bàn vào data/cau_hinh.json (khóa "ten_dia_ban": {địa bàn: [tỉnh, phường]})."""
    import json
    f = Path(root or DATA_ROOT) / 'data' / CONFIG_FILE_NAME
    with _CONFIG_LOCK:
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            d = {}
        m = d.get('ten_dia_ban') if isinstance(d.get('ten_dia_ban'), dict) else {}
        m[locality] = [province, ward]
        d['ten_dia_ban'] = m
        _write_config(f, d)


# Cấu hình địa bàn cho app điện thoại Bá Nin Quét (14/11/2026, người dùng: "dữ liệu địa bàn từ admin config … import vào app luôn"):
# bản đã gộp mọi lớp (dia_ban.json / thon.json → bảng trong code → tên chuẩn) để app không phải biết các lớp đó. Máy chủ tiếp nhận
# trả bản của địa bàn đang chạy (GET /api/dia-ban), xuat_dia_ban_app.py ghi bản mọi địa bàn để đóng vào APK lúc dựng.
APP_CONFIG_VERSION = 1


def app_config(locality, root=None):
    """Cấu hình một địa bàn ('bac_ninh/cam_ly') cho app điện thoại, dưới `root` (None = DATA_ROOT): {'ma', 'tinh', 'xa' (tên có dấu),
    'cap_xa' ('Xã' / 'Phường' / 'Đặc khu' / ''), 'ma_xa', 'xa_moi', 'tinh_moi' (dòng địa chỉ: 'Xã Cẩm Lý', 'Thành phố Bắc Ninh'),
    'xa_cu' [tên], 'thon' [tên], 'to_ban_do' {thôn: [tờ]}, 'thon_cu' {thôn: {thôn cũ: [tờ]}}, 'thon_doi' {tên cũ trong địa chỉ: thôn
    hoặc [thôn]}, 'quy_doi_to' (bảng quy đổi tờ GCN → BĐĐC hoặc None)}. Chỉ đọc."""
    root_2 = Path(root or globals().get('DATA_ROOT') or PROJECT_ROOT) / 'data' / Path(*_split_locality(locality))
    f_db, f_village = root_2 / LOCALITY_FILE, root_2 / VILLAGE_FILE
    dc = two_level_address(locality, f_db) or {}
    province, commune = accented_name(locality, root=root)
    return {
        'ma': locality, 'tinh': province, 'xa': commune, 'cap_xa': _first_level(dc.get('xa_moi'), COMMUNE_LEVEL), 'ma_xa': read_commune_code(f_db, locality),
        'xa_moi': nfc(dc.get('xa_moi')), 'tinh_moi': nfc(dc.get('tinh_moi')),
        'xa_cu': [nfc(x) for x in dc.get('xa_cu') or [] if isinstance(x, str) and x.strip()],
        'thon': read_villages(f_village), 'to_ban_do': read_sheet_villages(f_village), 'thon_cu': read_old_villages(f_village),
        'thon_doi': {nfc(k): v for k, v in (dc.get('thon_doi') or {}).items() if isinstance(k, str)},
        'quy_doi_to': convert_sheet(locality, f_db),
    }


def all_app_config(root=None, locality=None):
    """Bản cho app: {'phien_ban', 'tao_luc', 'dang_lam' (địa bàn đang chọn của máy), 'dia_ban': [app_config]} — mọi địa bàn trong
    data/ (dia_ban = None) hoặc chỉ một địa bàn (máy chủ tiếp nhận chạy cho một địa bàn)."""
    from datetime import datetime
    root = root or globals().get('DATA_ROOT') or PROJECT_ROOT
    items = [locality] if locality else list_localities(root)
    return {'phien_ban': APP_CONFIG_VERSION, 'tao_luc': datetime.now().isoformat(timespec='seconds'),
            'dang_lam': locality or choose_locality(root), 'dia_ban': [app_config(d, root) for d in items]}


def create_locality(province, ward, root=None, commune_code='', province_code=None):
    """Tạo cây data/<tinh>/<phuong>/dau_vao/{excel,ho_so_quet,ban_do,bieu_mau_da_ky} (tên được chuẩn hóa) → 'tinh/phuong'.
    Gõ tên có dấu ('Bắc Ninh', 'Cẩm Lý') thì nhớ tên đó (save_locality_name) để giao diện hiện — cả khi địa bàn đã có.
    ma_xa (5 chữ số) → ghi dia_ban.json luôn (save_commune_code); sai → ValueError trước khi tạo thư mục.
    ma_tinh: mã thư mục của tỉnh đã có (hộp Thêm xã / phường chọn tỉnh trong danh sách — 13/11/2026) — dùng thẳng thay cho chuẩn hóa
    `tinh`, vì tên có dấu của tỉnh có thể đã sửa khác mã (thư mục không đổi tên); `tinh` khi đó chỉ là tên để nhớ."""
    import unicodedata
    accented = tuple(' '.join(unicodedata.normalize('NFC', str(x)).split()) for x in (province, ward))
    province, ward = (province_code if province_code else normalize_name(province)), normalize_name(ward)
    if not province or not ward:
        raise ValueError('Tên tỉnh/phường không được rỗng')
    if str(commune_code or '').strip() and commune_code_error(commune_code):
        raise ValueError(commune_code_error(commune_code))
    r = Path(root) if root else PROJECT_ROOT
    dd = paths(r, f'{province}/{ward}')
    for name in INPUT_FOLDER:
        (dd['INPUT_DIR'] / name).mkdir(parents=True, exist_ok=True)
    if str(commune_code or '').strip():
        save_commune_code(commune_code, dd['LOCALITY_PATH'])
    rd = dd['LOCALITY_DIR'] / 'README.md'
    if not rd.exists():
        rd.write_text(f'# Địa bàn {province}/{ward}\n\n- `dau_vao/`: Excel TDP, PDF quét (`ho_so_quet/<đơn vị>/<Mã>/`), bản đồ DGN, đơn đã ký — '
                      'thứ duy nhất tự đặt vào.\n- `ban_do/`, `theo_doi/`, `dot/<mã phiên>/`: chương trình sinh ra.\n', encoding='utf-8')
    if accented != (province, ward):
        save_locality_name(dd['LOCALITY'], *accented, root=r)
    return dd['LOCALITY']


PACKAGE_CONFIG_DIR = 'cau_hinh_dia_ban'      # <gói>/cau_hinh_dia_ban/<tỉnh>/<xã>/{dia_ban.json, thon.json} — dong_goi.py --dia-ban chép vào


def load_package_config(call_root=None, data_root=None):
    """Bản đóng gói (12/11/2026, người dùng chốt cấu hình địa bàn "kèm sẵn trong gói" — bản đó không có trang Quản trị địa bàn): chép
    cấu hình địa bàn kèm gói vào data/<tỉnh>/<xã>/ lúc máy chủ giao diện khởi động — tạo dau_vao/{excel, ho_so_quet, ban_do,
    bieu_mau_da_ky} nếu chưa có (máy mới có ngay địa bàn), ghi dia_ban.json / thon.json khi nội dung khác bản của gói, tạo sẵn thư mục
    hồ sơ của từng thôn. Không đụng file nào khác của địa bàn. → [(địa bàn, [file đã ghi])] của mọi địa bàn kèm gói; gói không kèm cấu
    hình → [].
    Từ 16/11/2026 gói có trang Quản trị cho quản trị viên (sửa cấu hình ngay trên máy): mỗi file nhớ băm bản gói đã chép
    (<địa bàn>/.cau_hinh_goi.json) — cùng bản gói thì KHÔNG chép đè chỗ đã sửa trên máy; cài gói có cấu hình khác thì gói thắng như cũ."""
    root = Path(call_root or PROJECT_ROOT) / PACKAGE_CONFIG_DIR
    out = []
    if not root.is_dir():
        return out
    r = Path(data_root or globals().get('DATA_ROOT') or PROJECT_ROOT)
    for province in sorted(p for p in root.iterdir() if p.is_dir()):
        for commune in sorted(p for p in province.iterdir() if p.is_dir()):
            try:
                dd = paths(r, f'{province.name}/{commune.name}')
            except ValueError:
                continue
            for name in INPUT_FOLDER:
                (dd['INPUT_DIR'] / name).mkdir(parents=True, exist_ok=True)
            write = []
            file_small = dd['LOCALITY_PATH'].parent / '.cau_hinh_goi.json'
            try:
                done_copy = json.loads(file_small.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                done_copy = {}
            small_new = dict(done_copy) if isinstance(done_copy, dict) else {}
            for name, target in ((LOCALITY_FILE, dd['LOCALITY_PATH']), (VILLAGE_FILE, dd['VILLAGE_PATH'])):
                source = commune / name
                if not source.is_file():
                    continue
                new = source.read_bytes()
                press = hashlib.sha256(new).hexdigest()
                try:
                    old = target.read_bytes()
                except OSError:
                    old = None
                if old != new and not (old is not None and small_new.get(name) == press):      # cùng bản gói, máy đã sửa → giữ
                    temp = target.with_name(f'{target.name}.{os.getpid()}.tmp')
                    temp.write_bytes(new)
                    os.replace(temp, target)
                    write.append(name)
                small_new[name] = press
            if small_new != done_copy:
                file_small.write_text(json.dumps(small_new, ensure_ascii=False, indent=1), encoding='utf-8')
            for t in read_villages(dd['VILLAGE_PATH']):
                (dd['INPUT_DOSSIER'] / t).mkdir(parents=True, exist_ok=True)
            out.append((dd['LOCALITY'], write))
    return out


def declared_locality_sentence(item, commune_level_name=''):
    """Mệnh đề chỉ cách khai một mục cấu hình địa bàn, ghép vào câu thông báo — muc: 'thon' (danh sách thôn), 'to' (tờ bản đồ của từng
    thôn), 'old_village' (thôn cũ gộp vào từng thôn), 'ma_xa', 'dia_ban' (tạo địa bàn). Bản của quản trị viên → "… ở trang Quản trị"; bản đóng gói không có trang đó
    (12/11/2026: "trang này quản trị viên dùng, đóng gói cho user không bao giờ gửi kèm" — cấu hình địa bàn đi kèm gói) → "nhờ quản trị
    viên … rồi gửi lại bản cài". Giao diện có hàm cùng câu: ui/web/src/api/trang-thai.ts cauKhaiDiaBan."""
    t = village_owner(commune_level_name)                          # commune_level_name: cấp của địa bàn ('Phường' → TDP — village_owner); '' giữ câu cũ
    work = {'thon': f'khai danh sách {t}', 'to': f'gán tờ bản đồ cho từng {t}', 'thon_cu': f'khai thôn cũ cho từng {t}',
            'ma_xa': 'khai mã xã', 'dia_ban': 'tạo địa bàn'}[item]
    if not RELEASE:
        return f'{work} ở trang Quản trị'
    return 'nhờ quản trị viên gửi bản cài có kèm địa bàn' if item == 'dia_ban' else f'nhờ quản trị viên {work} rồi gửi lại bản cài'


def add_locality_argument(parser):
    """Thêm --dia-ban vào argparse của script (mặc định: GTDD_DIA_BAN hoặc data/cau_hinh.json)."""
    parser.add_argument('--dia-ban', default=None, metavar='TINH/PHUONG',
                        help='Địa bàn đang làm, ví dụ bac_ninh/viet_yen (mặc định: biến GTDD_DIA_BAN hoặc data/cau_hinh.json)')
    return parser


REMOVED_DRIVE_STORE_MESSAGE = ('Chế độ kho Drive (GTDD) đã gỡ khỏi phần mềm ngày 22/11/2026 mà máy này còn đặt {cho} — chưa chạy gì. Dữ liệu '
                       'vẫn nguyên trên Google Drive của tài khoản kho (thư mục GTDD). Về chế độ máy: {cach} (phần mềm không tự sửa), chép '
                       'dữ liệu địa bàn từ Drive về data/<tỉnh>/<xã>/ rồi chạy lại — docs/kho-drive.md.')


def removed_drive_store_error():
    """Câu báo khi máy còn đặt chế độ kho Drive đã gỡ (biến KHO_BACKEND=drive, hoặc data/cau_hinh.json "kho": "drive" — biến đè
    cau_hinh.json như trước) — data/ trên máy đó thường trống, chạy tiếp là ra kết quả sai mà không ai biết; '' = không đặt.
    Hai bản một trang (REVIEW_ONLY, RENAME_ONLY) xưa nay luôn làm trên máy, biến còn sót cũng bỏ qua."""
    if REVIEW_ONLY or RENAME_ONLY:
        return ''
    v = (os.environ.get(STORE_BACKEND_ENV) or '').strip().lower()
    if v:
        return REMOVED_DRIVE_STORE_MESSAGE.format(cho=f'biến môi trường {STORE_BACKEND_ENV}=drive', cach=f'xóa biến {STORE_BACKEND_ENV}') if v == 'drive' else ''
    import json
    try:
        v = str(json.loads(globals()['CONFIG_FILE'].read_text(encoding='utf-8')).get('kho') or '').strip().lower()
    except (OSError, ValueError, AttributeError):
        v = ''
    return REMOVED_DRIVE_STORE_MESSAGE.format(cho='"kho": "drive" trong data/cau_hinh.json', cach='xóa dòng "kho" trong data/cau_hinh.json') if v == 'drive' else ''


def block_removed_drive_store():
    """Script bước chạy trên data/ của máy còn đặt chế độ kho Drive → dừng với câu removed_drive_store_error. Có GTDD_DATA_ROOT (máy thợ, máy
    chủ trung tâm, máy chủ giao diện — đã tự kiểm lúc khởi động): gốc dữ liệu do bên gọi chỉ rõ, không kiểm."""
    if not os.environ.get(DATA_ROOT_ENV) and (error := removed_drive_store_error()):
        raise SystemExit(f'✗ {error}')


def apply_locality(args):
    """Gọi đầu main() của script: chọn địa bàn theo --dia-ban / mặc định; chưa có → SystemExit rõ ràng. Trả 'tinh/phuong'.
    Mã phiên (--dot, dest dot / run_id / batch_id) không hợp lệ (session_code_error) → SystemExit '✗ …' trước khi ghi gì."""
    block_removed_drive_store()
    for name in ('dot', 'run_id', 'batch_id'):
        code = getattr(args, name, None)
        if code is not None and session_code_error(code):
            raise SystemExit(f'✗ --dot: {session_code_error(code)}')
    db = getattr(args, 'dia_ban', None) or choose_locality(DATA_ROOT)
    if db:
        set_locality(db, root=DATA_ROOT, root_template=TEMPLATE_ROOT)
    require_locality()
    return db


DATA_ROOT_ENV = 'GTDD_DATA_ROOT'  # máy thợ / máy chủ trung tâm trỏ gốc data/ vào vùng tạm của việc
DATA_ROOT = Path(os.environ.get(DATA_ROOT_ENV) or PROJECT_ROOT)   # gốc cây data/ đang dùng (test đổi qua set_locality(root=...))
TEMPLATE_ROOT = PROJECT_ROOT           # gốc chứa data/templates (mẫu Word, bảng tra đi theo mã nguồn); data/chuan theo DATA_ROOT
globals().update(paths(DATA_ROOT, choose_locality(DATA_ROOT), root_template=TEMPLATE_ROOT))
# Hằng số có sẵn sau dòng trên (xem khóa trong paths): DATA_DIR, CONFIG_FILE, TEMPLATES_*, LAND_CODES_JSON, WORD_*,
# EXCEL_OCR_TEMPLATE, STANDARD_DIR, STANDARD_SET_JSON, HE_THONG_*, và theo địa bàn (None khi chưa chọn): LOCALITY, LOCALITY_DIR,
# INPUT_DIR, INPUT_EXCEL, INPUT_DOSSIER, INPUT_MAP, INPUT_SIGNED_FORMS, MAP_DIR, MAP_SET, MAP_BACKUP, MAP_JOURNAL,
# TRACKING_DIR, TRACKING_PATH, TRACKING_BACKUP, BATCH_DIR, DAILY_REPORT_DIR, DAILY_REPORT_PATH, VILLAGE_PATH, OCR_REPORT_DIR, INTAKE_DIR, FORM_ENTRY_DIR. Thư mục của một bộ bản đồ: map_set_folder(ma_bo).
# Thư mục của một đợt: batch_folder(ma_dot).

# Bản đồ địa chính (trang Bản đồ, scripts/xuat_ban_do.py). DGN gCadas/Famis: tọa độ VN-2000 múi 3°, kinh tuyến trục theo tỉnh
# (Bắc Giang 107°00' — Thông tư 973/2001/TT-TCĐC); đổi tỉnh thì sửa số này. Khung WGS84 để phát hiện sai kinh tuyến trục.
VN2000_CENTRAL_MERIDIAN = 107.0
MAP_WGS84_FRAME = (105.8, 21.1, 107.2, 21.65)      # (lon_min, lat_min, lon_max, lat_max) tỉnh Bắc Giang (cũ)
MAP_SESSION_MS = 1                                   # số phiên MicroStation ngầm đọc .dgn cùng lúc (giai đoạn 1 của xuat_ban_do.py). V8i ở máy này là COM
                                                      # đơn thể hiện (DispatchEx thứ hai bám vào cửa sổ đang chạy) nên >1 chỉ có tác dụng khi máy mở được nhiều ustation.exe;
                                                      # bám vào MicroStation đang chạy (người dùng / lượt khác) thì phiên từ chối (doc_dgn.MicroStationAlreadyOpen)
MAP_BOUNDARY_LEVEL = None                              # tên level ranh thửa trong DGN; None = tự chọn (xuat_ban_do.process, cac-buoc.md mục 10)

# Nghiệp vụ
# Cột B (mã ĐVHC cấp xã) không còn ghi cứng: ocr/dia_chi.py tra theo phường sau sáp nhập từ ADDRESS_2_LEVEL_XLSX (23/10/2026)
UBND_KEYWORDS = 'UBND'            # Chỉ dùng từ khóa này trong cột "Thông tin chủ"
LOCALITY_REGISTRY = 'Việt Yên'         # Địa danh dòng ký ({{DIA_DANH}} của ba mẫu Word) — chốt với người dùng 21/10/2026, khi chỉ có Việt Yên;
                                 # từ 10/11/2026 chỉ dùng khi chưa chọn địa bàn (don_word.locality_list_default: tên có dấu của xã)

# Công cụ ngoài (phải cài riêng; không mặc định có)
TESSERACT_CANDIDATES = [
    Path(r'C:\Program Files\Tesseract-OCR\tesseract.exe'),
    Path.home() / 'AppData' / 'Local' / 'Programs' / 'Tesseract-OCR' / 'tesseract.exe',
]
# So sánh trên bản quét thật 22/10/2026: 'vie' giữ dấu tiếng Việt trên GCN (185 so với 79 ký tự có dấu/trang) nhưng đọc
# số CCCD/nhãn song ngữ trên thẻ kém hơn 'vie+eng' → mỗi loại tài liệu một ngôn ngữ; tên trên thẻ được đọc lại bằng 'vie'
TESSERACT_LANG = 'vie+eng'        # mặc định
TESSERACT_LANG_GCN = 'vie'
TESSERACT_LANG_GT = 'vie+eng'
TESSERACT_LANG_GCN_ALT = 'vie+eng'   # lượt đọc phụ trên GCN để bù trường số (tờ, số phát hành, ngày)

# OCR bằng mô hình đa phương thức qua 9router. Người dùng xác nhận 22/10/2026 cho phép gửi ảnh GCN/CCCD
# lên dịch vụ ngoài (thay nguyên tắc "chỉ OCR cục bộ" trước đó). Khóa API chỉ lấy từ biến môi trường / .secrets.
OCR_ENGINE = 'llm'                                   # 'llm' (qua LLM_PROVIDERS; Tesseract đang tắt, không dự phòng) hoặc 'tesseract'
# Danh sách nhà cung cấp theo thứ tự ưu tiên; hết hạn mức/lỗi thì chuyển sang mục kế tiếp. Mỗi mục:
#   kind: 'openai' (endpoint tương thích OpenAI; ocr/llm_ocr.py còn hỗ trợ 'gemini' = API Google trực tiếp nếu sau này cần)
#   base_url: gốc API; key_env: tên biến môi trường chứa khóa (không ghi khóa vào đây); model: tên model đúng như endpoint liệt kê
# Chỉ dùng 9router (quyết định 22/10/2026): http://127.0.0.1:20128/v1, khóa ở dashboard 9router → biến NINE_ROUTER_API_KEY.
# 127.0.0.1, không 'localhost' (30/10/2026): Windows thử ::1 trước, 9router chỉ nghe IPv4 nên mỗi kết nối mất ~2 s chờ bị từ chối —
# lần kiểm 3 s của giao diện báo nhầm "không kết nối được" dù 9router đang chạy, mỗi lần gọi OCR cũng chậm thêm ~2 s.
# Tên model/combo lấy từ GET /v1/models của 9router; combo (gồm model nào, chuyển đổi ra sao) cấu hình trong dashboard 9router.
LLM_PROVIDERS = [
    {'name': 'combo-9router', 'kind': 'openai', 'base_url': 'http://127.0.0.1:20128/v1',
     'key_env': ['NINE_ROUTER_API_KEY'], 'model': 'bat-lin'},            # combo GPT (cx/gpt-5.6-luna → sol → gpt-6-astra)
]
# Chỉ một mục (22/10/2026, người dùng chốt): combo hết hạn mức thì KHÔNG tự chuyển model khác — Bước 4 đọc tạm bằng Tesseract,
# in cảnh báo "HẾT HẠN MỨC" đỏ trong log và ghi vào bảng rà soát để người vận hành biết mà OCR lại.
# Bảng loại ảnh được gửi model OCR (BM-10, 01/12/2026) — cột "Dữ liệu ra ngoài máy" của docs/bao-mat-luu-tru.md mục 7. Mọi lời gọi
# llm_ocr.transcribe phải ghi loai_anh= (test_llm_duoc_gui buộc); loại không có trong LLM_SEND_ALLOWED (hay không ghi) thì không gửi, trả
# (None, lý do) và ghi cảnh báo logger 'llm_ocr'; Bước 4 kiểm trước cho cả file (extract.read_pdf): trang ghi status 'chan', không phải
# "chưa OCR" — OCR mới không gửi lại. Mặc định cho phép đủ bốn loại như trước. Thẻ CCCD đi hai đường: file GT (`gt`) và thẻ kèm trong hồ
# sơ đơn ĐKĐĐ (`don` — chưa biết loại trang trước khi đọc): muốn chặn ảnh CCCD thì bớt cả `gt` lẫn `don`. Bản Rust: hằng cùng tên ở
# rust/crates/llm_ocr lấy lúc dựng — đổi danh sách thì sửa cả hằng đó, dựng lại banin và cập nhật máy thợ (test so khớp).
LLM_IMAGE_KIND = {
    'gcn': 'ảnh GCN — cả trang (đọc trang, hỏi hướng 600 px, đọc lại dòng ngày ký / số vào sổ, hộp ô) hay phần cắt (dải dòng viết tay, '
           'dòng mã sê-ri ở Đổi tên theo mã GCN)',
    'gt': 'ảnh cả trang thẻ CCCD / giấy tờ tùy thân (file GT) — đọc trang, hỏi hướng, hộp ô',
    'don': 'ảnh cả trang hồ sơ đơn ĐKĐĐ (Bước 4 loại ddk: trang đơn và thẻ kèm, chưa biết loại trang trước khi đọc)',
    'phieu_ke_thua': 'ảnh Phiếu kê thửa (trang Nhập đơn) — dòng cắt hai ô Tờ + Thửa, hay cả trang khi không cắt được',
}
LLM_SEND_ALLOWED = ('gcn', 'gt', 'don', 'phieu_ke_thua')   # bớt một loại = ảnh loại đó không còn ra ngoài (trang 'chan', nhập tay từ ảnh)
LLM_MAX_SIDE = 2000                                  # cạnh dài tối đa (px) của ảnh gửi đi
LLM_MAX_SIDE_GT = 1400                               # file GT (thẻ CCCD) của Bước 4: cạnh dài ảnh gửi đi; 0 = LLM_MAX_SIDE. Đo trên hồ sơ
                                                     # thật 28/11/2026 (docs/cac-buoc.md mục 5): số CCCD / họ tên / ngày sinh không giảm,
                                                     # token ảnh trang GT còn ~một nửa; GCN giữ 2000 (1400 chưa chắc cho số phát hành, vào sổ)
LLM_MAX_SIDE_GCN = 0                                 # file GCN của Bước 4: cạnh dài ảnh gửi đi; 0 = LLM_MAX_SIDE. Đo 28/11/2026 (cac-buoc.md
                                                     # mục 5): 1400 bớt 24 % token vào trang GCN nhưng ngày cấp D giảm thật → giữ 0
LLM_QR_CARD = False                                   # file GT của Bước 4: trang có đúng một mã QR CCCD 7 trường đọc được trên máy (zxing-cpp)
                                                     # thì lấy thẻ từ mã, không gửi model (extract.page_card_qr). Đo 28/11/2026: bớt ~32 %
                                                     # lời gọi trang GT nhưng mất 2 / 1.705 người (thẻ không mã cùng trang) → tắt sẵn
                                                     # (bản Rust: hằng cùng tên ở rust/crates/banin/src/buoc_4/trang.rs)
# Giảm chi phí model OCR — PC-8 bước hai (29/11/2026). Cả ba TẮT sẵn: (a), (c) đo trên hồ sơ thật 01/12/2026 chưa đạt,
# (b) chưa đo (chưa có model nhỏ cùng nhà cung cấp); số đo, số ước tính, cách bật:
# docs/cac-buoc.md mục 5 "Nhớ đệm câu lệnh, model nhỏ, dải cắt". Bản Rust `banin buoc-4`: hằng cùng tên trong trang.rs.
LLM_CACHE_PROMPT = False                           # (a) câu lệnh cố định gửi thành tin system đặt đầu yêu cầu (Gemini: systemInstruction),
                                                     # tin người dùng chỉ còn ảnh: 9router gắn nhớ đệm (cache_control 1 giờ) vào khối system
                                                     # cuối khi chuyển sang Claude, OpenAI tự nhớ đệm phần đầu ≥ 1.024 token — mọi lời gọi
                                                     # llm_ocr.transcribe (đọc trang, hỏi hướng, đọc lại viết tay, hộp ô, Phiếu kê thửa…)
LLM_SMALL_MODEL = ''                                   # (b) tên model / combo nhỏ trong 9router (chỉ nhà cung cấp kind openai) cho việc dễ;
                                                     # '' = tắt. Câu hỏi hướng trang: chỉ khi khung RapidOCR cho hướng dòng chữ và góc model
                                                     # nhỏ cùng hướng đó (extract.recognize_small_corner), không thì model chính; trang GT của Bước 4:
                                                     # văn bản không đạt extract.certain_card (số 12 chữ số tự kiểm: MRZ / giới tính + năm sinh)
                                                     # → model chính đọc lại
LLM_CROP_HANDWRITING_REGION = False                        # (c) lượt đọc lại dòng viết tay chỉ gửi các dải cắt quanh dòng ngày ký / số vào sổ do
                                                     # RapidOCR tìm (extract.handwriting_band); không tìm thấy đủ / không có RapidOCR / kết quả
                                                     # thiếu dòng (extract.full_crop_band) → cả trang
LLM_PAGE_WORKERS = 4                                # số trang của một file gửi LLM cùng lúc (× --workers = số yêu cầu đồng thời)
LLM_AUTO_ROTATE = True                               # dò hướng trang và xoay thẳng trước khi gửi LLM: trang quét xoay ngang là chỗ
                                                     # model bịa tên/ngày/số nhiều nhất (22/10/2026)
ROTATE_DETECT = 'llm'                                # cách dò hướng: 'llm' = hỏi model bằng ảnh nhỏ 600 px (+1 gọi nhỏ/trang, ~6 s, chạy
                                                     # song song); 'tesseract' = đếm từ chắc ở 4 hướng (chỉ khi TESSERACT_ENABLED); 'off'
LLM_TIMEOUT = 75                                     # giây chờ một yêu cầu; hết giờ/lỗi mạng chỉ thử lại MỘT lần với ảnh nhỏ hơn rồi bỏ
LLM_RETRY_MAX_SIDE = 1400                            # cạnh dài ảnh ở lần thử lại sau khi hết giờ
LLM_REREAD_HANDWRITING = True                          # trang GCN: gọi thêm một lượt chỉ chép dòng ngày ký + số vào sổ (chữ viết tay),
                                                     # khác lượt đọc cả trang thì lấy lượt này, tô vàng và ghi chú đối chiếu ảnh
# RapidOCR (tọa độ ô, đọc mã GCN — ocr/toa_do.py). 10/11/2026: Bước 4 --workers 16 dựng 16 RapidOCR × 8 luồng onnxruntime → CPU 95 %,
# GPU NVIDIA bỏ không; người dùng: "chạy bằng cả GPU, không để nhiều luồng tới mức full CPU".
RAPIDOCR_GPU = True                  # có gói onnxruntime-directml (card bất kỳ) / onnxruntime-gpu (NVIDIA) thì chạy GPU; không thì CPU; False = luôn CPU
RAPIDOCR_CPU_THREADS = 0               # tổng số luồng CPU mọi RapidOCR của một lượt được dùng; 0 = nửa số luồng CPU của máy (16 → 8)
RAPIDOCR_GPU_PROCESSES = 2          # số tiến trình cùng đọc trên GPU khi đọc song song (--toa-do; mức sàn của trang Đổi tên): mỗi tiến trình 1,2–1,5 GB bộ nhớ card
RENAME_GPU_PROCESSES = 4           # trang Đổi tên theo mã GCN: trần số tiến trình cùng đọc trên GPU — số thật tính theo bộ nhớ card của từng máy
                                     # (doi_ten_gcn.gpu_ceiling: card 8 GB → 4, 6 GB → 3, nhỏ hơn / card tích hợp / không đọc được → RAPIDOCR_GPU_PROCESSES);
                                     # đầy bộ nhớ card thì đọc chậm hẳn (đo 13/11/2026)
CODE_IMAGE_PREPROCESS = ''               # đọc mã bìa (code_suggestion.read_code — Tiếp nhận, Đổi tên theo mã GCN bản Python): lượt thường chưa chắc → đọc thêm
                                     # một lượt trên ảnh đã tiền xử lý (ocr/tien_xu_ly, CN-10). '' = tắt; 'khu_nhieu' (lọc trung vị — tốt nhất
                                     # trên bộ chuẩn 28/11/2026) hay phép khác của tien_xu_ly.OPERATIONS; 'theo_chi_so' = chỉ ảnh xấu theo chỉ số
                                     # (số đo docs/cac-buoc.md mục 5c)
# Tesseract: người dùng tắt ngày 22/10/2026 (chất lượng thấp trên giấy tờ này) — không dự phòng, không dò hướng bằng Tesseract;
# trang LLM không đọc được ghi "chưa OCR" để chạy lại. Mã Tesseract giữ nguyên, bật lại khi đã cải thiện.
TESSERACT_ENABLED = False
# Thư mục tessdata riêng của dự án (bản cài trong Program Files không cho ghi thêm vie.traineddata)
TESSDATA_DIR = PROJECT_ROOT / 'tools' / 'tessdata'
LIBREOFFICE_CANDIDATES = [
    Path(r'C:\Program Files\LibreOffice\program\soffice.exe'),
    Path(r'C:\Program Files (x86)\LibreOffice\program\soffice.exe'),
    Path('/usr/bin/soffice'),                   # máy chủ trung tâm (Ubuntu, gói libreoffice-calc-nogui) — Bước 5 trên máy chủ
]

# Giới hạn an toàn khi giải nén ZIP
# #1029 hạ trần 30/12/2026 theo số đo thật: thân ZIP hồ sơ quét tối đa 300 MB
# (bao_mat.TRAN_THAN), một tệp tối đa 60 MB, hồ sơ là PDF/ảnh đã nén sẵn nên
# tỉ lệ giải nén thật ~1-2x; trần cũ 4 GiB = 13,7x thân tối đa, tỉ lệ 200x
# không bao giờ chạm trước trần tổng. Trần mới 1 GiB = 3,4x thân tối đa và
# tỉ lệ 20x vẫn rộng gấp ~10 lần hồ sơ thật, nhưng zip bomb bị chặn sớm hơn.
ZIP_MAX_TOTAL_BYTES = 1024 ** 3         # 1 GiB tổng dung lượng giải nén
ZIP_MAX_FILES = 5000                    # giữ: một đơn vị TDP vài nghìn thửa, mỗi thửa một tệp
ZIP_MAX_RATIO = 20                      # Tỷ lệ nén tối đa (chống zip bomb)

# Thư mục tạm của chính dự án trong thư mục tạm hệ thống (%TEMP%) có dữ liệu cá nhân: ảnh trang Bước 4 (gtdd_anh_*), đơn đăng ký
# don.html + don.pdf (gtdd_don_*). Bình thường xóa ngay khi xong; bấm Dừng giữa Bước 4 (dừng cứng tiến trình con) hoặc file bị
# chương trình khác giữ thì thư mục nằm lại → clean_leftover_temp_folders dọn (12/11/2026).
TEMP_PREFIX = ('gtdd_anh_', 'gtdd_don_')
TEMP_LEFTOVER_SECONDS = 3600                     # cũ hơn từng này giây là sót (không lượt nào còn ghi) — cùng mốc với DXF tạm của đọc bản đồ


def clean_leftover_temp_folders(folder=None, paper=TEMP_LEFTOVER_SECONDS):
    """Xóa các THƯ MỤC tên bắt đầu bằng TEMP_PREFIX nằm ngay trong thư mục tạm hệ thống (folder: thư mục khác khi test) mà giờ sửa
    cũ hơn `giay` giây → số thư mục đã xóa. Chỉ đúng tiền tố của dự án: file, liên kết và thư mục tên khác không đụng; thư mục đang
    bị giữ thì bỏ qua, lần sau dọn tiếp. Gọi lúc khởi động máy chủ giao diện và lúc bắt đầu Bước 4."""
    import shutil
    import tempfile
    import time
    deadline = time.time() - paper
    done_delete = 0
    try:
        items = [p for p in Path(folder or tempfile.gettempdir()).iterdir() if p.name.startswith(TEMP_PREFIX)]
    except OSError:
        return 0
    for p in items:
        try:
            if p.is_symlink() or not p.is_dir() or p.stat().st_mtime >= deadline:
                continue
        except OSError:
            continue
        shutil.rmtree(p, ignore_errors=True)
        done_delete += not p.exists()
    return done_delete

# Ảnh hồ sơ / CCCD điện thoại gửi (scripts/may_chu — dùng chung với máy chủ trung tâm và trang Nhập đơn; máy chủ tiếp nhận 8510 trên máy
# đã bỏ 16/11/2026).
SERVER_IMAGE_MAX = 30 * 1024 ** 2     # một ảnh tải lên tối đa 30 MB
SERVER_IMAGE_SCORE_MAX = 60_000_000    # ảnh khai (rộng × cao) quá 60 triệu điểm thì từ chối trước khi giải mã — điện thoại chụp tối đa ~50 triệu
SERVER_IMAGE_EDGE = 2500                 # ảnh lưu lại thu về cạnh dài ≤ 2500 px (Bước 4 đưa về LLM_MAX_SIDE, RapidOCR 1400)
SERVER_PAPER_CUT = False                # cắt trang GCN theo tờ giấy lúc nhận (may_chu/paper_cut.py, ảnh gốc giữ "GCN <n>.goc.jpg") — tắt tới khi đo đủ ảnh thật
SERVER_CLARIFY_PDF = False              # làm rõ màu ảnh lúc ghép PDF khi chuyển hồ sơ (may_chu/clarify.py; ảnh trong vùng chờ không đổi) — tắt tới khi đo đủ


STORE_BACKEND_ENV = 'KHO_BACKEND'                   # chế độ kho Drive gỡ 22/11/2026: 'drive' → removed_drive_store_error; 'local' = như không đặt
# Bản đóng gói phát cho người dùng (dong_goi/dong_goi.py ghi VERSION.txt ở gốc; 28/10/2026). Đóng gói gỡ 24/11/2026 (docs/dong-goi.md, đã xoá 17/12/2026):
# không còn gì ghi VERSION.txt nên ở mã nguồn các cờ dưới đây luôn False. Còn giữ vì mã (declared_locality_sentence, removed_drive_store_error,
# ui/core/commands.py), test và bản Rust (rust/crates/cau_hinh) còn đọc, trung_tam/goi_ma.py dùng cùng các dòng dấu — gỡ thì gỡ cả hai bản.
# Các chú thích dưới tả gói lúc còn dựng.
RELEASE = (PROJECT_ROOT / 'PHIEN_BAN.txt').is_file()
# Bản chỉ Rà soát OCR (dong_goi --chi-ra-soat, 01/11/2026): VERSION.txt có thêm dòng REVIEW_ONLY_MARKER — app chỉ có trang Rà soát OCR,
# không đăng nhập Google
REVIEW_ONLY_MARKER = 'Bản: chỉ Rà soát OCR'
REVIEW_ONLY = RELEASE and REVIEW_ONLY_MARKER in (PROJECT_ROOT / 'PHIEN_BAN.txt').read_text(encoding='utf-8')
# Bản chỉ Đổi tên theo mã GCN (dong_goi --chi-doi-ten, 10/11/2026 — người dùng: "đóng gói riêng chỉ phần doi_ten_gcn"): VERSION.txt
# có dòng RENAME_ONLY_MARKER — app chỉ có trang Đổi tên theo mã GCN (làm trên thư mục bất kỳ của máy, không cần địa bàn),
# không đăng nhập Google, không máy chủ tiếp nhận
RENAME_ONLY_MARKER = 'Bản: chỉ Đổi tên theo mã GCN'
RENAME_ONLY = RELEASE and RENAME_ONLY_MARKER in (PROJECT_ROOT / 'PHIEN_BAN.txt').read_text(encoding='utf-8')
# Bản không chạy OCR (dong_goi --khong-ocr, 11/11/2026 — người dùng: "đóng gói 1 version có đủ, trừ doi_ten_gcn và Bước 4 — OCR hồ sơ
# quét. Nhất định có bước 5"): VERSION.txt có dòng NO_OCR_MARKER — như bản đầy đủ nhưng không có trang Đổi tên theo mã GCN, trang
# Chạy bước OCR chỉ còn Bước 5, trang Tiếp nhận chuyển hồ sơ vào thư mục quét mà không chạy Bước 4
NO_OCR_MARKER = 'Bản: không chạy OCR'
# Gói mặc định từ 16/11/2026 (người dùng: "giờ đóng gói thì đóng gói full trừ ocr thôi"): đủ mọi trang / bước nhưng KHÔNG kèm thư viện
# OCR (RapidOCR, onnxruntime) — OCR (Bước 4, Đổi tên theo mã GCN) chạy ở máy thợ của máy chủ trung tâm. VERSION.txt có dòng
# NO_OCR_ATTACHMENT_MARKER (không phải dòng loại gói: gói vẫn loại BaNin) → NO_OCR như bản --khong-ocr cũ; trang Đổi tên theo mã GCN vẫn
# có nhưng chỉ làm ở máy chủ trung tâm
NO_OCR_ATTACHMENT_MARKER = 'OCR: không kèm trên máy'
NO_OCR_ATTACHMENT = RELEASE and NO_OCR_ATTACHMENT_MARKER in (PROJECT_ROOT / 'PHIEN_BAN.txt').read_text(encoding='utf-8')
NO_OCR = RELEASE and NO_OCR_MARKER in (PROJECT_ROOT / 'PHIEN_BAN.txt').read_text(encoding='utf-8') or NO_OCR_ATTACHMENT
# Tài khoản kho: Gmail sở hữu dữ liệu trên Google Drive (kho tệp, Sheet, sao lưu của máy chủ trung tâm). Máy quản trị đăng nhập nó bằng
# scripts/kho_dang_nhap.py --kho; trung_tam/trien_khai/dang_nhap_drive.py so Gmail vừa chọn với token này trước khi cấp cho máy chủ. Gmail
# không phải bí mật nên ghi thẳng ở đây; biến môi trường đè được.
STORE_EMAIL_ENV = 'GTDD_KHO_EMAIL'                  # biến đè STORE_EMAIL_DEFAULT
STORE_EMAIL_DEFAULT = 'quythaibacninh@gmail.com'               # tài khoản kho (người dùng cấp 26/10/2026, gói 5 TB): chủ mọi file
STORE_CLIENT_FILE = PROJECT_ROOT / '.secrets' / 'google_client.json'     # OAuth client loại Desktop (chỉ máy quản trị)
STORE_TOKEN_FILE = PROJECT_ROOT / '.secrets' / 'google_token_kho.dpapi'  # token tài khoản kho (DPAPI), chỉ máy quản trị


def vault_email():
    """Gmail tài khoản kho: biến GTDD_KHO_EMAIL > STORE_EMAIL_DEFAULT."""
    return (os.environ.get(STORE_EMAIL_ENV) or STORE_EMAIL_DEFAULT or '').strip()


def find_tesseract():
    for p in TESSERACT_CANDIDATES:
        if p.exists():
            return p
    return None


def find_libreoffice():
    for p in LIBREOFFICE_CANDIDATES:
        if p.exists():
            return p
    return None
