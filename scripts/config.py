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
#                                   manifest.json, tong_ket.json, Rà soát <thôn>.xlsx (cũ: ra_soat.xlsx), bao_cao/, danh_gia/, log/
#   data/_he_thong/                 log_giao_dien/, tinh_trang/, ban_do/ (pid xuất ngầm) — không theo địa bàn
# Cấu trúc cũ (input/processed/output) chuyển một lần bằng scripts/chuyen_cau_truc_du_lieu.py.
THEO_DOI_FILE = 'THEO_DOI_GCN.xlsx'
PHAN_LOAI_FILE = 'PHAN_LOAI_DAT.xlsx'
PHAN_LOAI_THEO_THON = 'theo_thon'                 # phan_loai/theo_thon/<thôn> phân loại đất.xlsx — Bước 1 --tach-theo-thon (12/11/2026)
PHAN_LOAI_THEO_THON_CU = 'theo_thon_cu'           # phan_loai/theo_thon_cu/<thôn cũ> phân loại đất.xlsx — Bước 1 --tach-theo-thon-cu (13/11/2026)
BAN_DO_NHAT_KY_FILE = 'nhat_ky_quy_chu.xlsx'     # quy chủ trên bản đồ, chế độ máy: sửa gì, ở đâu (scripts/quy_chu.py)
BAO_CAO_NGAY_FILE = 'BAO_CAO_CONG_VIEC.xlsx'      # báo cáo công việc hằng ngày theo mẫu 12/11/2026 (scripts/bao_cao_ngay.py)
THON_FILE = 'thon.json'                           # danh sách thôn / TDP của địa bàn — đơn vị OCR (doc_thon / luu_thon)
DIA_BAN_FILE = 'dia_ban.json'                     # thuộc tính địa bàn người dùng tự khai: {"ma_xa": "07519"} (doc_ma_xa / luu_ma_xa)
BAN_DO_BO_FILE = 'bo_ban_do.json'            # ban_do/: {"chinh": mã bộ, "bo": {mã: {"ten", "mau"[, "xa_cu"]}}} — các BỘ bản đồ (mỗi xã cũ một bộ: Cẩm Lý, Vũ Xá, Đan Hội-Ở…)

# Quy đổi tờ ghi trên GCN (T) → tờ bản đồ địa chính hiện hành (V) theo địa bàn — validate.sheet_parcel_bddc. Người dùng chốt 02/11/2026:
# "tờ < 55 cộng 100" (chốt 23/10/2026) chỉ đúng với Việt Yên; Cẩm Lý theo bảng "Quy đổi tờ bản đồ" của xã (tờ 1–129 Cẩm Lý cũ giữ số,
# 130–176 = Vũ Xá cũ 1–47, 177–250 = Đan Hội cũ 1–74). "xa_cu": chọn mục theo tên xã cũ trong địa chỉ thửa trên GCN; tờ ngoài khoảng của
# xã cũ → giữ nguyên. W luôn = U (cachnhap 05/11/2026); "to_doi_thua" (tờ đã đánh lại số thửa) chỉ còn để tham khảo. Địa bàn không có ở
# đây → V để trống.
QUY_DOI_TO = {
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
# data/<tỉnh>/<xã>/dia_ban.json "ma_xa" (người dùng khai ở thanh bên, 05/11/2026 — doc_ma_xa), 'ma_xa' ở đây chỉ còn là dự phòng cho địa bàn
# chưa có file; cột Q (địa chỉ người sử dụng hiện tại) thuộc một xã cũ trong 'xa_cu' → "Thôn <thôn mới>, <xa_moi>, <tinh_moi>", thôn mới theo
# 'thon_doi' (thôn cũ → thôn mới) hoặc tên thôn trùng thon.json. Địa bàn không có ở đây: B và Q tra bảng 2 cấp Việt Yên (DIA_CHI_2_CAP_XLSX).
# 'tinh_moi' của Cẩm Lý là "Thành phố Bắc Ninh" (người dùng 11/11/2026: "Bắc Ninh giờ là thành phố rồi" — địa chỉ ghi "Thôn Hố Trúc, Xã
# Cẩm Lý, Thành phố Bắc Ninh"; trước đó "Tỉnh Bắc Ninh"). Chữ cấp ở đầu 'xa_moi' / 'tinh_moi' ("Xã", "Thành phố") cũng là nguồn cho chữ
# cấp đơn vị ở ô Địa bàn làm việc đầu trang (cap_xa, cap_tinh).
# Mã ĐVHC mặc định theo địa bàn khi dia_ban.json chưa khai (Việt Yên 07777 — Walter chốt 16/12/2026, không phải 077777)
MA_XA_MAC_DINH = {'bac_ninh/viet_yen': '07777'}
DIA_CHI_2_CAP = {
    'bac_ninh/cam_ly': {'ma_xa': '07519', 'xa_moi': 'Xã Cẩm Lý', 'tinh_moi': 'Thành phố Bắc Ninh', 'xa_cu': ['Cẩm Lý', 'Vũ Xá', 'Đan Hội'],
                        'thon_doi': {'Triệu': 'An Đức', 'Bưởi': 'An Đức'}},
}
CAP_TINH = ('Thành phố', 'Tỉnh')
CAP_XA = ('Xã', 'Phường', 'Đặc khu')         # cấp xã từ 01/7/2025
BAN_DO_BO_MAU = ['#e53935', '#1e88e5', '#43a047', '#fb8c00', '#8e24aa']   # màu viền gợi ý cho bộ 1, 2, 3…
CAU_HINH_FILE_NAME = 'cau_hinh.json'
THU_MUC_DAU_VAO = ('excel', 'ho_so_quet', 'ban_do', 'bieu_mau_da_ky')
_TEN_KHONG_DIA_BAN = {'templates', 'chuan'}


@loi_rust.chon('chuan_hoa_ten')
def chuan_hoa_ten(s):
    """Tên thư mục địa bàn: bỏ dấu, chữ thường, ký tự khác chữ/số thành '_' ("Việt Yên" → "viet_yen")."""
    import re
    import unicodedata
    s = str(s).replace('đ', 'd').replace('Đ', 'D')
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-z0-9]+', '_', s.lower()).strip('_')


def _tach_dia_ban(dia_ban):
    parts = [p for p in str(dia_ban).replace('\\', '/').split('/') if p]
    if len(parts) != 2 or any(chuan_hoa_ten(p) != p for p in parts):
        raise ValueError(f'Địa bàn phải dạng "<tinh>/<phuong>" không dấu, chữ thường (ví dụ bac_ninh/viet_yen), nhận: {dia_ban!r}')
    return parts


def liet_ke_dia_ban(root=None):
    """Mọi địa bàn đã có trong data/: ['bac_ninh/viet_yen', …] (thư mục <tinh>/<phuong>/dau_vao tồn tại; bản chỉ Rà soát OCR nhận cả
    <tinh>/<phuong>/dot — máy rà soát chỉ chép thư mục phiên sang)."""
    data = Path(root or PROJECT_ROOT) / 'data'
    out = []
    if data.exists():
        for tinh in sorted(p for p in data.iterdir() if p.is_dir() and not p.name.startswith('_') and p.name not in _TEN_KHONG_DIA_BAN):
            for phuong in sorted(p for p in tinh.iterdir()
                                 if p.is_dir() and ((p / 'dau_vao').is_dir() or CHI_RA_SOAT and (p / 'dot').is_dir())):
                out.append(f'{tinh.name}/{phuong.name}')
    return out


def chon_dia_ban(root=None):
    """Địa bàn đang làm: biến môi trường GTDD_DIA_BAN > data/cau_hinh.json > None (chưa chọn)."""
    import json
    if os.environ.get('GTDD_DIA_BAN'):
        return os.environ['GTDD_DIA_BAN'].strip()
    f = Path(root or PROJECT_ROOT) / 'data' / CAU_HINH_FILE_NAME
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


def nfc_o(v):
    """Giá trị một ô bảng ở biên đọc: chuỗi → nfc(); số, ngày, None… giữ nguyên kiểu."""
    return nfc(v) if isinstance(v, str) else v


@loi_rust.chon('khong_dau')
def khong_dau(s):
    """Khóa tìm kiếm không dấu: chữ thường, tách dấu tổ hợp rồi bỏ, đ → d — gõ có dấu hay không, dấu gộp hay dấu rời đều khớp
    ('Phạm Văn Sắc' dạng NFD, 'pham van sac' → cùng một khóa)."""
    import unicodedata
    s = unicodedata.normalize('NFD', str(s or '')).casefold()
    return ''.join(c for c in s if unicodedata.category(c) != 'Mn').replace('đ', 'd')


@loi_rust.chon('chuan_tdp')
def chuan_tdp(ten):
    """Khóa so sánh tên tổ dân phố (và tên gõ tay khác: bộ bản đồ, tên sheet): NFC, gộp khoảng trắng, không phân biệt hoa/thường
    ('TDP BÍCH ĐỘNG' ≡ 'Bích Động' dạng NFD)."""
    import re
    return re.sub(r'\s+', ' ', nfc(ten)).casefold()


@loi_rust.chon('tdp_tu_ten_file')
def tdp_tu_ten_file(ten):
    """Tên tổ dân phố suy từ tên file Excel TDP: 'TDP Bích Động 2026_2027_1.xlsx' → 'Bích Động', 'TDP Dục Quang (1).xlsx' →
    'Dục Quang', 'Thôn Trung_2.xlsx' → 'Trung'. Chỉ bỏ hậu tố bản sao `_N` / `(N)` / năm; số cách bằng dấu cách là một phần
    tên TDP ('TDP Hùng Lãm 1' ≠ 'TDP Hùng Lãm 2', 'Tổ 12' → '12'). Không nhận ra → ''."""
    import re
    import unicodedata
    s = unicodedata.normalize('NFC', Path(str(ten or '')).stem).strip()
    s = re.sub(r'\s*\(\d+\)\s*$', '', s)                       # (1)
    s = re.sub(r'[\s_-]*\d{4}[\s_-]+\d{4}.*$', '', s)            # 2026_2027_1
    s = re.sub(r'_\d+$', '', s)                                   # _1 (bản sao), KHÔNG cắt " 1" (số của TDP)
    s, co_tien_to = re.subn(r'^(tdp|tổ dân phố|khu phố|thôn|tổ|khu)\s+', '', s, flags=re.I)
    s = re.sub(r'\s+', ' ', s.strip(' _-'))
    if re.search(r'[^\W\d_]', s) or (co_tien_to and re.search(r'\d', s)):
        return s                                                   # có chữ, hoặc số đi sau tiền tố ("TDP 12" → "12")
    return ''                                                      # "1.xlsx", "_.xlsx" → không nhận ra


def chon_tdp(dia_ban, root=None):
    """Tổ dân phố đang làm của địa bàn (phạm vi lọc trên giao diện): biến môi trường GTDD_TDP > data/cau_hinh.json["tdp"][dia_ban] > ''."""
    import json
    if os.environ.get('GTDD_TDP'):
        return nfc(os.environ['GTDD_TDP'])
    f = Path(root or DATA_ROOT) / 'data' / CAU_HINH_FILE_NAME
    try:
        return nfc((json.loads(f.read_text(encoding='utf-8')).get('tdp') or {}).get(dia_ban or ''))
    except (OSError, ValueError, AttributeError):
        return ''


_KHOA_CAU_HINH = threading.Lock()     # đọc-sửa-ghi cau_hinh.json của các luu_*: hai tab (hai luồng cùng máy chủ giao diện) cùng lưu thì
                                      # bên ghi sau không đè mất khóa bên kia vừa ghi (rà soát T3-308 / T4-101, 29/10/2026)


def _ghi_cau_hinh(f, d):
    """Ghi data/cau_hinh.json qua file tạm riêng (tiến trình + luồng) rồi os.replace: tiến trình / tab khác đọc đúng lúc đang ghi luôn
    thấy bản cũ hoặc bản mới, không thấy file rỗng — write_text cắt file về 0 byte trước khi ghi, người đọc trúng khe đó nhận
    chon_dia_ban None (rà soát T3-307 / T4-102, 29/10/2026). Windows: đích đang có người mở đọc thì os.replace
    báo PermissionError — thử lại vài lần. Người gọi cầm _KHOA_CAU_HINH suốt lượt đọc-sửa-ghi."""
    import time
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


class JsonHong(ValueError):
    """File JSON khai báo của địa bàn (dia_ban.json, thon.json, ban_do/bo_ban_do.json) không đọc được: lưu dừng, không ghi đè — đọc
    thành rỗng rồi ghi lại sẽ xóa mất các khai báo khác trong file (10/11/2026)."""


_KHOA_JSON = {}                       # đường dẫn (normcase) → RLock: đọc-sửa-ghi các file JSON khai báo của địa bàn (hai tab cùng lưu)
_KHOA_JSON_CHUNG = threading.Lock()


def khoa_json(f):
    """Khóa (RLock, theo tiến trình) cho lượt đọc-sửa-ghi file JSON f: `with config.khoa_json(f): ...`."""
    k = os.path.normcase(os.path.abspath(str(f)))
    with _KHOA_JSON_CHUNG:
        return _KHOA_JSON.setdefault(k, threading.RLock())


def doc_json_de_sua(f):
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
        raise JsonHong(f'File {f.name} của địa bàn bị hỏng (không đọc được nội dung) — chưa lưu gì để khỏi ghi đè các khai báo khác '
                       f'trong file. Mở {f.name} sửa lại cho đúng, hoặc đổi tên file đó rồi khai lại.')
    return d


def ghi_json(f, d, indent=1):
    """Ghi dict d vào f qua file tạm tên riêng (tiến trình + luồng) rồi os.replace: người đọc luôn thấy bản cũ hoặc bản mới, không thấy
    file cụt. Windows: đích đang có người mở đọc thì os.replace báo PermissionError — thử lại vài lần. Lỗi → xóa file tạm, ném lại."""
    import time
    f = Path(f)
    f.parent.mkdir(parents=True, exist_ok=True)
    tam = f.with_name(f'{f.name}.{os.getpid()}_{threading.get_ident()}.tmp')
    try:
        tam.write_text(json.dumps(d, ensure_ascii=False, indent=indent), encoding='utf-8')
        for lan in range(20):
            try:
                os.replace(tam, f)
                return
            except PermissionError:
                if lan == 19:
                    raise
                time.sleep(0.05)
    finally:
        tam.unlink(missing_ok=True)


KHOA_PDFIUM = threading.RLock()     # pypdfium2 không an toàn đa luồng (đo 08/11/2026): mọi lần mở / dựng trang PDF trong một tiến trình giữ khóa này


def don_sao_luu(thu_muc, giu=30, mau='*.xlsx', ngay=14):
    """Giữ `giu` bản sao lưu mới nhất (theo giờ sửa) trong thu_muc, xóa bản cũ hơn: mỗi lần Lưu rà soát / ghi sổ chép nguyên file vài MB
    vào sao lưu, một ngày vài trăm lần → vài GB không ai dọn (rà soát 11/11/2026). Giữ thêm MỖI NGÀY MỘT BẢN cho `ngay` ngày gần nhất có
    bản sao lưu (12/11/2026): `giu` bản mới nhất chỉ phủ một quãng trong buổi làm, bản của hôm trước / trước Bước 2 từng bị cuốn mất.
    Ngày = ngày (giờ máy) của giờ sửa file. Nơi gọi chép bằng shutil.copy2 nên giờ sửa của bản sao là lúc NỘI DUNG đó được ghi, không
    phải lúc chép: bản có giờ sửa muộn nhất của một ngày là trạng thái cuối ngày ấy — chính là bản chép trước lần ghi đầu tiên của ngày
    làm việc kế tiếp — nên giữ bản đó. → số file đã xóa; lỗi đọc thư mục → 0."""
    from datetime import datetime
    try:
        ds = sorted(((f.stat().st_mtime_ns, f) for f in Path(thu_muc).glob(mau)), key=lambda x: x[0])
    except OSError:
        return 0
    if giu <= 0:
        return 0
    cuoi_ngay = {}                                  # {ngày: bản có giờ sửa muộn nhất của ngày}, ngày tăng dần
    for ns, f in ds:
        cuoi_ngay[datetime.fromtimestamp(ns // 10**9).date()] = f
    giu_lai = {f for _, f in ds[-giu:]} | set(list(cuoi_ngay.values())[-ngay:] if ngay > 0 else [])
    n = 0
    for _, f in ds:
        if f in giu_lai:
            continue
        try:
            f.unlink()
            n += 1
        except OSError:
            pass
    return n


def luu_tdp(dia_ban, tdp, root=None):
    """Ghi TDP đang làm của địa bàn vào data/cau_hinh.json (khóa "tdp": {địa bàn: TDP}; '' = cả xã). Ghi dạng NFC — TDP dạng NFD
    lưu ở đây từng làm ô Tổ dân phố ở thanh bên đổi rồi rerun mãi (so khác chuỗi đã chuẩn hóa)."""
    import json
    f = Path(root or DATA_ROOT) / 'data' / CAU_HINH_FILE_NAME
    with _KHOA_CAU_HINH:
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            d = {}
        m = d.get('tdp') if isinstance(d.get('tdp'), dict) else {}
        m[dia_ban] = nfc(tdp)
        d['tdp'] = m
        _ghi_cau_hinh(f, d)


def luu_dia_ban(dia_ban, root=None):
    """Ghi địa bàn đang làm vào data/cau_hinh.json (giữ các khóa khác nếu có)."""
    import json
    f = Path(root or PROJECT_ROOT) / 'data' / CAU_HINH_FILE_NAME
    with _KHOA_CAU_HINH:
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            d = {}
        d['dia_ban'] = dia_ban
        _ghi_cau_hinh(f, d)


def duong_dan(root, dia_ban=None, root_mau=None):
    """Mọi thư mục/file của dự án tính từ root — nguồn duy nhất của cây dữ liệu (tinh_trang.py, script chuyển cấu trúc
    và test gọi với root khác). dia_ban=None → các khóa theo địa bàn bằng None (gọi can_dia_ban() để báo lỗi rõ).
    root_mau: thư mục chứa data/templates nếu khác root (test dùng mẫu thật với dữ liệu tạm). data/chuan (bộ chuẩn chấm OCR) là
    dữ liệu nên theo root."""
    root = Path(root)
    data = root / 'data'
    tpl = Path(root_mau or root) / 'data' / 'templates'
    he = data / '_he_thong'
    d = {
        'DATA_DIR': data,
        'CAU_HINH_FILE': data / CAU_HINH_FILE_NAME,
        'TEMPLATES_DIR': tpl,
        'TEMPLATES_WORD': tpl / 'word',
        'TEMPLATES_EXCEL': tpl / 'excel',
        'TEMPLATES_REFERENCE': tpl / 'reference',
        'CHUAN_DIR': data / 'chuan',
        'HE_THONG_DIR': he,
        'HE_THONG_LOG_UI': he / 'log_giao_dien',          # log từng lần chạy từ giao diện (mọi địa bàn)
        'HE_THONG_TINH_TRANG': he / 'tinh_trang',         # TINH_TRANG_<ngày>.md
        'HE_THONG_BAN_DO': he / 'ban_do',                 # pid của xuất bản đồ ngầm
        'HE_THONG_TIEP_NHAN': he / 'tiep_nhan',           # _don/: phiên đơn ảnh CCCD + chữ ký của trang Nhập đơn (theo máy)
    }
    d.update({
        'LAND_CODES_JSON': d['TEMPLATES_REFERENCE'] / 'land-classification-codes.json',
        'TDP_SAP_NHAP_XLSX': d['TEMPLATES_REFERENCE'] / 'TDP trước sáp nhập 2026.xlsx',       # ocr/dia_chi.py: TDP cũ → mới
        'DIA_CHI_2_CAP_XLSX': d['TEMPLATES_REFERENCE'] / 'Địa chỉ 2 cấp TX. Việt Yên.xlsx',   # xã/thị trấn cũ → phường + mã ĐVHC
        'WORD_DAT_O': d['TEMPLATES_WORD'] / 'Mẫu đất ở.docx',
        'WORD_NN_1_THUA': d['TEMPLATES_WORD'] / 'Mẫu đất nông nghiệp 1 chủ 1 thửa.docx',
        'WORD_NN_NHIEU_THUA': d['TEMPLATES_WORD'] / 'Mẫu đất nông nghiệp 1 chủ nhiều thửa.docx',
        'EXCEL_OCR_TEMPLATE': d['TEMPLATES_EXCEL'] / 'BaoCao_ThuThap_OCR_mau_trang.xlsx',     # bản trắng của báo cáo 20-10, theo kho mã
        'BO_CHUAN_JSON': d['CHUAN_DIR'] / 'bo_chuan.json',
    })
    khoa_dia_ban = ('DIA_BAN', 'DIA_BAN_DIR', 'INPUT_DIR', 'INPUT_EXCEL', 'INPUT_HO_SO', 'INPUT_BAN_DO', 'INPUT_BIEU_MAU_DA_KY',
                    'BAN_DO_DIR', 'BAN_DO_BO', 'BAN_DO_BACKUP', 'BAN_DO_NHAT_KY', 'THEO_DOI_DIR', 'THEO_DOI_PATH',
                    'THEO_DOI_BACKUP', 'DOT_DIR', 'BAO_CAO_NGAY_DIR', 'BAO_CAO_NGAY_PATH', 'THON_PATH', 'DIA_BAN_PATH', 'BAO_CAO_OCR_DIR',
                    'TIEP_NHAN_DIR', 'NHAP_DON_DIR')
    if dia_ban:
        tinh, phuong = _tach_dia_ban(dia_ban)
        db = data / tinh / phuong
        inp = db / 'dau_vao'
        d.update({
            'DIA_BAN': f'{tinh}/{phuong}',
            'DIA_BAN_DIR': db,
            'INPUT_DIR': inp,
            'INPUT_EXCEL': inp / 'excel',                    # Excel gốc của từng tổ; file cụ thể truyền qua tham số Bước 1
            'INPUT_HO_SO': inp / 'ho_so_quet',               # PDF GCN/GT: <đơn vị>/<Mã>/ (thu_muc_nguon_ocr; Bước 0, Bước 4 tự xếp)
            'INPUT_BAN_DO': inp / 'ban_do',                  # bản đồ địa chính .dgn: <bộ>/*.dgn (thu_muc_bo_ban_do)
            'INPUT_BIEU_MAU_DA_KY': inp / 'bieu_mau_da_ky',  # đơn Word đã ký, quét lại
            'BAN_DO_DIR': db / 'ban_do',                     # <bộ>/<tờ>.json thửa đọc từ DGN (scripts/xuat_ban_do.py) + file dùng chung bên dưới
            'BAN_DO_BO': db / 'ban_do' / BAN_DO_BO_FILE,     # danh sách bộ bản đồ + bộ chính
            'BAN_DO_BACKUP': db / 'ban_do' / 'sao_luu',      # sao lưu file cập nhật trước mỗi lần ghi
            'BAN_DO_NHAT_KY': db / 'ban_do' / BAN_DO_NHAT_KY_FILE,   # nhật ký quy chủ trên bản đồ (ghi thẳng file phân loại)
            'THEO_DOI_DIR': db / 'theo_doi',                 # sổ theo dõi Bước 2 (dùng chung mọi đợt)
            'THEO_DOI_PATH': db / 'theo_doi' / THEO_DOI_FILE,
            'THEO_DOI_BACKUP': db / 'theo_doi' / 'sao_luu',  # sao lưu sổ theo dõi trước mỗi lần ghi
            'DOT_DIR': db / 'dot',                           # mỗi đợt một thư mục (thu_muc_dot)
            'BAO_CAO_NGAY_DIR': db / 'bao_cao_ngay',         # báo cáo ngày theo mẫu phường (scripts/bao_cao_ngay.py) + bao_cao_ngay.json
            'BAO_CAO_NGAY_PATH': db / 'bao_cao_ngay' / BAO_CAO_NGAY_FILE,
            'THON_PATH': db / THON_FILE,                     # {"thon": [...]}: thôn / TDP ở thanh bên, mỗi thôn một đơn vị OCR
            'DIA_BAN_PATH': db / DIA_BAN_FILE,               # {"ma_xa": "07519"}: mã ĐVHC cấp xã (cột B báo cáo, mã CHUACOGIAY)
            'BAO_CAO_OCR_DIR': db / 'bao_cao_ocr',           # báo cáo OCR gom nhiều thôn (Bước 5 --ca-xa / nhiều --dot)
            'TIEP_NHAN_DIR': db / 'tiep_nhan',               # hồ sơ chụp từ điện thoại chờ chuyển: <ngày>/<id>/ (scripts/may_chu)
            'NHAP_DON_DIR': db / 'nhap_don',                 # sổ đơn đã Lưu vào hồ sơ ở trang Nhập đơn: <ngày>/<id>/ (ui/core/so_don.py)
        })
    else:
        d.update({k: None for k in khoa_dia_ban})
    return d


_KY_TU_CAM_MA_PHIEN = '/\\:*?"<>|'


@loi_rust.chon('loi_ma_phien')
def loi_ma_phien(ma_dot):
    """'' khi mã phiên dùng được làm MỘT tên thư mục dưới dot/; ngược lại câu lỗi (rà soát T8-105, 29/10/2026): mã rỗng (trỏ vào chính
    dot/), '.' / '..' (ra thư mục địa bàn), '/' '\\' (thư mục lồng, phiên không hiện trong danh sách — hay gặp khi gõ ngày '29/10'),
    ':' và ký tự Windows không nhận (đường dẫn tuyệt đối 'C:\\…' bỏ hẳn dot/), ký tự điều khiển, dấu chấm cuối (Windows tự bỏ)."""
    ma = nfc(ma_dot)
    if not ma:
        return 'Mã phiên trống — gõ mã, ví dụ phien_2026-10-29'
    if ma in ('.', '..') or ma.endswith('.') or any(c in _KY_TU_CAM_MA_PHIEN or ord(c) < 32 for c in ma):
        return (f'Mã phiên "{ma}" không dùng được: mã là tên một thư mục trong dot/ của địa bàn — không được là "." / "..", không có '
                f'ký tự {" ".join(_KY_TU_CAM_MA_PHIEN)}, không kết thúc bằng dấu chấm. Dùng chữ, số, gạch dưới, gạch ngang '
                '(ngày gõ 29-10 thay cho 29/10), ví dụ phien_2026-10-29')
    return ''


# Báo cáo gom cả xã (Bước 5, bao_cao_ocr/): mỗi ngày xuất một thư mục con yyyy-mm-dd (ISO, #1041; thư mục dd-mm-yyyy cũ vẫn đọc được) (18/11/2026, người dùng: "phần báo cáo này chia
# theo ngày đi cho dễ nhìn") — báo cáo + thư mục hồ sơ xuất kèm + file Thông báo nằm chung; file kiểm vẫn ở bao_cao_ocr/log/. Báo cáo
# xuất trước đó nằm thẳng trong bao_cao_ocr/ vẫn đọc được. Tên trong sổ bàn giao vẫn bao_cao_ocr/<tên file> (tên có giờ, không trùng).
DANG_THU_MUC_NGAY = '%Y-%m-%d'
RE_THU_MUC_NGAY = re.compile(r'\d{4}-\d{2}-\d{2}|\d{2}-\d{2}-\d{4}')   # ISO mới + dd-mm-yyyy cũ


def thu_muc_ngay(goc, luc=None):
    """goc / <yyyy-mm-dd> của ngày luc (mặc định hôm nay)."""
    from datetime import datetime
    return Path(goc) / (luc or datetime.now()).strftime(DANG_THU_MUC_NGAY)


def file_bao_cao(goc):
    """Các file .xlsx thẳng trong goc và trong thư mục ngày (yyyy-mm-dd mới, dd-mm-yyyy cũ) của nó (không vào log/, thư mục _ho_so)."""
    goc = Path(goc)
    if not goc.is_dir():
        return []
    out = list(goc.glob('*.xlsx'))
    for d in goc.iterdir():
        if d.is_dir() and RE_THU_MUC_NGAY.fullmatch(d.name):
            out += d.glob('*.xlsx')
    return out


# ---- Tên bảng rà soát của phiên (18/11/2026 — người dùng: "đổi tên file rà soát theo phiên đi, ví dụ "rà soát an đức", "đơn DKDD an
# đức"", chốt đổi tên file thật). Bảng chính của phiên ddk_<thôn> là "Đơn ĐKĐĐ <đơn vị>.xlsx", phiên khác "Rà soát <đơn vị>.xlsx" (đơn vị
# = manifest.json "don_vi" — thôn của phiên). Phiên còn file tên cũ ra_soat.xlsx (chưa đổi tên, máy thợ dựng lại phiên từ máy chủ, phiên
# không theo đơn vị) thì dùng file đó — mọi nơi lấy bảng chính qua thu_muc_dot()['RA_SOAT'] / bang_ra_soat(). Bảng phụ (Bước 4 dựng lại
# khi đã có bảng) giữ tên ra_soat_moi_<giờ>.xlsx. Máy chủ trung tâm giữ khóa / tên cũ ra_soat.xlsx cho bảng chính:
# khoa_bang() đổi tên file về khóa đó khi đẩy lên.
TEN_BANG_CU = 'ra_soat.xlsx'
MAU_BANG_PHU = 'ra_soat_moi_*.xlsx'
DAU_BANG = 'Rà soát'
DAU_BANG_DDK = 'Đơn ĐKĐĐ'
_KY_TU_CAM_TEN = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_MAU_BANG_CHINH = re.compile(f'(?:{DAU_BANG}|{DAU_BANG_DDK}) [^/\\\\]+\\.xlsx')
_DON_VI_NHO = {}                                 # manifest.json → ((mtime, cỡ), don_vi): thu_muc_dot gọi dày, không đọc lại file lớn


def ten_bang_ra_soat(ma_dot, don_vi):
    """Tên file bảng chính của phiên `ma_dot` theo đơn vị: "Rà soát An Đức.xlsx" / "Đơn ĐKĐĐ An Đức.xlsx"; không có đơn vị → ra_soat.xlsx."""
    ten = ' '.join(_KY_TU_CAM_TEN.sub(' ', nfc(str(don_vi or ''))).split()).strip(' .')
    if not ten:
        return TEN_BANG_CU
    return f'{DAU_BANG_DDK if nfc(str(ma_dot)).startswith(PHIEN_DDK_TIEN_TO) else DAU_BANG} {ten}.xlsx'


def ten_phien(ma_dot, don_vi):
    """Tên phiên cho người dùng (ô chọn phiên — 18/11/2026, người dùng: "các phiên này cũng đổi tên có dấu đi nhìn cho dễ"): như tên bảng
    chính bỏ đuôi — "Rà soát An Đức" / "Đơn ĐKĐĐ An Đức"; phiên không theo thôn → mã phiên. Mã phiên (thư mục, khóa máy chủ) không đổi."""
    ten = ten_bang_ra_soat(ma_dot, don_vi)
    return nfc(str(ma_dot)) if ten == TEN_BANG_CU else ten[:-len('.xlsx')]


def la_bang_chinh(ten):
    """Tên file là bảng chính của một phiên (tên cũ ra_soat.xlsx hoặc tên theo đơn vị)?"""
    ten = nfc(str(ten))
    return ten == TEN_BANG_CU or bool(_MAU_BANG_CHINH.fullmatch(ten))


def la_bang_ra_soat(ten):
    """Tên file là một bảng rà soát của phiên (bảng chính hoặc bảng phụ ra_soat_moi_<giờ>.xlsx)?"""
    from fnmatch import fnmatch
    return la_bang_chinh(ten) or fnmatch(nfc(str(ten)), MAU_BANG_PHU)


def khoa_bang(ten):
    """Tên bảng trên máy chủ trung tâm: bảng chính (tên nào cũng vậy) → ra_soat.xlsx, bảng phụ giữ tên."""
    return TEN_BANG_CU if la_bang_chinh(ten) else nfc(str(ten))


def don_vi_phien(d):
    """Đơn vị (thôn) của thư mục phiên d theo manifest.json "don_vi" — '' khi không có."""
    mf = Path(d) / 'manifest.json'
    try:
        st = mf.stat()
    except OSError:
        return ''
    vet = (st.st_mtime_ns, st.st_size)
    co = _DON_VI_NHO.get(str(mf))
    if co and co[0] == vet:
        return co[1]
    try:
        don_vi = json.loads(mf.read_text(encoding='utf-8')).get('don_vi') or ''
    except (OSError, ValueError, AttributeError):
        don_vi = ''
    _DON_VI_NHO[str(mf)] = (vet, str(don_vi))
    return str(don_vi)


def bang_ra_soat(d):
    """Bảng chính của thư mục phiên d (có thể chưa có file): ra_soat.xlsx nếu file đó còn, không thì tên theo đơn vị trong manifest."""
    d = Path(d)
    cu = d / TEN_BANG_CU
    return cu if cu.exists() else d / ten_bang_ra_soat(d.name, don_vi_phien(d))


def cac_bang_ra_soat(d):
    """Mọi bảng rà soát có trong thư mục phiên d: bảng chính (tên cũ / tên theo đơn vị) rồi bảng phụ ra_soat_moi_* theo tên."""
    d = Path(d)
    if not d.is_dir():
        return []
    tep = [p for p in d.iterdir() if p.is_file() and la_bang_ra_soat(p.name)]
    return sorted(tep, key=lambda p: (not la_bang_chinh(p.name), p.name))


def thu_muc_dot(ma_dot, dot_dir=None):
    """Thư mục/file của một đợt dưới DOT_DIR (địa bàn đang chọn) — nơi duy nhất ghép tên đợt vào đường dẫn (mã đợt về
    NFC). Mã không hợp lệ (loi_ma_phien) → ValueError: kết quả không bao giờ ghi ra ngoài dot/<mã>/."""
    base = Path(dot_dir) if dot_dir is not None else can_dia_ban()['DOT_DIR']
    loi = loi_ma_phien(ma_dot)
    if loi:
        raise ValueError(loi)
    d = base / nfc(ma_dot)
    return {
        'DOT': d,
        'PHAN_LOAI': d / 'phan_loai',               # Bước 1: PHAN_LOAI_DAT.xlsx, phan_loai.json, log
        'BIEU_MAU': d / 'bieu_mau',                 # Bước 3: dat_o/, nong_nghiep_*/, LY_DO_CHUA_TAO.xlsx
        'HO_SO': d / 'ho_so',                       # Bước 4: <Mã>/ gồm bản sao PDF, ảnh trang, <Mã>.json
        'MANIFEST': d / 'manifest.json',
        'TONG_KET': d / 'tong_ket.json',
        'RA_SOAT': bang_ra_soat(d),                # bảng chính: ra_soat.xlsx (tên cũ) hoặc "Rà soát <đơn vị>.xlsx"
        'BAO_CAO': d / 'bao_cao',                   # Bước 5
        'DANH_GIA': d / 'danh_gia',                 # chấm theo bộ chuẩn
        'LOG': d / 'log',                           # log Bước 4/5, <tên báo cáo>_kiem.json
        'RA_SOAT_BACKUP': d / 'log' / 'sao_luu_ra_soat',
    }


KET_QUA_OCR_KEYS = ('HO_SO', 'MANIFEST', 'TONG_KET', 'RA_SOAT', 'BAO_CAO', 'DANH_GIA', 'LOG')   # Bước 4 ghi + Bước 5 dựng trên đó


def ket_qua_ocr_cu(td):
    """Kết quả Bước 4/5 đã có trong thư mục đợt (từ thu_muc_dot) — không tính phan_loai/ (Bước 1) và bieu_mau/ (Bước 3),
    vì cùng mã đợt dùng chung thư mục cho cả Bước 1–5."""
    return [td[k] for k in KET_QUA_OCR_KEYS if td[k].exists()] + [p for p in cac_bang_ra_soat(td['DOT']) if p != td['RA_SOAT']]


# OCR theo ĐƠN VỊ (người dùng chốt 29/10/2026, theo thôn 02/11/2026): đơn vị = thôn / TDP đang chọn ở ô "Thôn / TDP" của thanh bên
# (thôn trong thon.json, không có file thì TDP của các phiên Bước 1); "(cả xã)" → đơn vị = phường/xã. Mỗi đơn vị MỘT chỗ chứa hồ sơ dau_vao/ho_so_quet/<tên đơn vị>/<Mã>/ (tải thêm bao nhiêu lần cũng vào đây) và MỘT
# phiên OCR lâu dài dot/ocr_<tên dạng mã>/ — Bước 4 chỉ OCR hồ sơ chưa có kết quả ở phiên này hay phiên cũ nào của địa bàn.
PHIEN_OCR_TIEN_TO = 'ocr_'
_TEN_WINDOWS_CAM = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}


def ten_don_vi(ten):
    """Tên đơn vị OCR dạng chuẩn: NFC, gộp khoảng trắng ('  Bích   Động ' → 'Bích Động')."""
    return ' '.join(nfc(ten).split())


@loi_rust.chon('loi_don_vi')
def loi_don_vi(ten):
    """'' khi tên đơn vị dùng được làm MỘT tên thư mục dưới dau_vao/ho_so_quet/ và cho ra mã phiên ocr_<…>; ngược lại câu lỗi (cùng
    luật ký tự với loi_ma_phien)."""
    t = ten_don_vi(ten)
    if not t:
        return 'Chưa có đơn vị OCR — chọn thôn / TDP ở ô Địa bàn làm việc đầu trang'
    if (t in ('.', '..') or t.endswith('.') or any(c in _KY_TU_CAM_MA_PHIEN or ord(c) < 32 for c in t)
            or t.split('.')[0].upper() in _TEN_WINDOWS_CAM):
        return (f'Tên đơn vị "{t}" không dùng được: tên là một thư mục trong dau_vao/ho_so_quet/ — không được là "." / "..", không có '
                f'ký tự {" ".join(_KY_TU_CAM_MA_PHIEN)}, không kết thúc bằng dấu chấm, không trùng tên thiết bị Windows (CON, NUL, '
                'COM1…)')
    if t.startswith('-'):           # BM-6: tên đi sau --don-vi của Bước 4 — argparse hiểu nhầm thành cờ khác
        return f'Tên đơn vị "{t}" không được bắt đầu bằng dấu "-" (dòng lệnh hiểu nhầm thành tham số) — bỏ dấu "-" ở đầu'
    if not chuan_hoa_ten(t):
        return f'Tên đơn vị "{t}" không có chữ / số nào để đặt mã phiên ocr_<…>'
    return ''


def _can_don_vi(ten):
    loi = loi_don_vi(ten)
    if loi:
        raise ValueError(loi)
    return ten_don_vi(ten)


def doc_thon(thon_path=None):
    """Danh sách thôn / TDP của địa bàn trong data/<tỉnh>/<xã>/thon.json ({"thon": [...]}; người dùng chốt 02/11/2026: xã Cẩm Lý chia
    9 thôn, mỗi thôn một thư mục hồ sơ và một phiên OCR, không cần phiên Bước 1 riêng): tên dạng ten_don_vi, bỏ tên sai (loi_don_vi)
    và tên trùng (chuan_tdp), giữ thứ tự trong file. Không có file / file hỏng → [] (thanh bên lùi về TDP của các phiên Bước 1)."""
    f = Path(thon_path) if thon_path is not None else can_dia_ban()['THON_PATH']
    try:
        ds = json.loads(f.read_text(encoding='utf-8')).get('thon') or []
    except (OSError, ValueError, AttributeError):
        return []
    out, da = [], set()
    for x in ds if isinstance(ds, list) else []:
        t = ten_don_vi(x) if isinstance(x, str) else ''
        if t and not loi_don_vi(t) and chuan_tdp(t) not in da:
            da.add(chuan_tdp(t))
            out.append(t)
    return out


def chuan_to(v):
    """Số tờ bản đồ dạng dùng trong Mã tờ-thửa: chuỗi NFC, bỏ 0 đầu, '12.0' → '12'; trống → ''."""
    s = nfc(str(v if v is not None else '')).strip()
    if s.endswith('.0') and s[:-2].isdigit():
        s = s[:-2]
    return (s.lstrip('0') or '0') if s.isdigit() else s


@loi_rust.chon('doc_day_to')
def doc_day_to(chuoi):
    """Chuỗi tờ bản đồ người gõ ("232, 234-236; 240") → ['232', '234', '235', '236', '240'] (bỏ trùng, giữ thứ tự; dãy a-b chỉ với số,
    tối đa 500 tờ). Danh sách (ô chọn nhiều của hộp sửa thôn, 09/11/2026) đọc như chuỗi nối bằng dấu phẩy — phần tử "234-236" vẫn là
    dãy. Không phải chuỗi / danh sách, trống → []. Phần không đọc được → ValueError nêu phần đó."""
    if isinstance(chuoi, (list, tuple)):
        chuoi = ', '.join(str(x) for x in chuoi)
    if not isinstance(chuoi, str) or not chuoi.strip():
        return []
    out = []
    for phan in re.split(r'[,;\s]+', nfc(chuoi).strip()):
        if not phan:
            continue
        m = re.fullmatch(r'(\d+)\s*[-–]\s*(\d+)', phan)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a > b or b - a > 500:
                raise ValueError(f'dãy "{phan}" không hợp lệ')
            ds = [str(i) for i in range(a, b + 1)]
        elif re.fullmatch(r'[0-9A-Za-z]+', phan):
            ds = [chuan_to(phan)]
        else:
            raise ValueError(f'"{phan}" không phải số tờ (ghi 232, 234-236)')
        out += [t for t in ds if t not in out]
    return out


def chuoi_day_to(ds):
    """Danh sách tờ → chuỗi gọn để hiện / sửa: số liền nhau gộp thành dãy ("232, 234-236, 240"); tờ không phải số giữ nguyên."""
    so = sorted({int(t) for t in ds if str(t).isdigit()})
    khac = [str(t) for t in dict.fromkeys(ds) if not str(t).isdigit()]
    out, i = [], 0
    while i < len(so):
        j = i
        while j + 1 < len(so) and so[j + 1] == so[j] + 1:
            j += 1
        out.append(str(so[i]) if j == i else f'{so[i]}-{so[j]}')
        i = j + 1
    return ', '.join(out + khac)


def doc_to_thon(thon_path=None):
    """Tờ bản đồ của từng thôn trong thon.json ({"to_ban_do": {thôn: [tờ]}}, 09/11/2026 — trang Tiến độ thống kê còn quy chủ / thu hồ
    sơ theo thôn và tờ) → {thôn (tên như doc_thon): [tờ chuan_to]}; chỉ thôn có trong danh sách, thôn không khai → không có khóa."""
    f = Path(thon_path) if thon_path is not None else can_dia_ban()['THON_PATH']
    try:
        d = json.loads(f.read_text(encoding='utf-8'))
        goc = d.get('to_ban_do') or {}
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(goc, dict):
        return {}
    theo_khoa = {chuan_tdp(k): v for k, v in goc.items() if isinstance(k, str)}
    out = {}
    for t in doc_thon(f):
        v = theo_khoa.get(chuan_tdp(t))
        ds = [chuan_to(x) for x in v if chuan_to(x)] if isinstance(v, list) else []
        if ds:
            out[t] = list(dict.fromkeys(ds))
    return out


def doc_thon_cu(thon_path=None):
    """Thôn cũ gộp vào từng thôn trong thon.json ({"thon_cu": {thôn: {thôn cũ: [tờ theo số của xã cũ, trước quy đổi]}}}, 11/11/2026 —
    trang Tiến độ hiện cột Thôn cũ gộp vào; sửa tay trong file) → {thôn (tên như doc_thon): {thôn cũ: [tờ chuan_to]}}; thôn cũ không
    khai tờ → []; chỉ thôn có trong danh sách, thôn không khai → không có khóa."""
    f = Path(thon_path) if thon_path is not None else can_dia_ban()['THON_PATH']
    try:
        goc = json.loads(f.read_text(encoding='utf-8')).get('thon_cu') or {}
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(goc, dict):
        return {}
    theo_khoa = {chuan_tdp(k): v for k, v in goc.items() if isinstance(k, str)}
    out = {}
    for t in doc_thon(f):
        v = theo_khoa.get(chuan_tdp(t))
        cu = {nfc(k).strip(): list(dict.fromkeys([chuan_to(x) for x in (ds if isinstance(ds, list) else []) if chuan_to(x)]))
              for k, ds in v.items() if isinstance(k, str) and k.strip()} if isinstance(v, dict) else {}
        if cu:
            out[t] = cu
    return out


# Thửa thuộc thôn nào theo tờ bản đồ — quy tắc của Bước 1 chế độ Tách theo thôn (1_process_land_data.tach_theo_thon, 12–13/11/2026); cột
# Tổng phân khai / Tổng phải làm của báo cáo ngày đếm bằng chính ba hàm này (bao_cao_ngay.so_lieu_thon, 17/11/2026).
def thon_theo_to(to_thon):
    """{tờ 2 cấp: [thôn có khai tờ đó, theo thứ tự to_thon]} từ doc_to_thon — tờ chung của nhiều thôn có từ hai thôn trở lên."""
    out = {}
    for th, ds in to_thon.items():
        for t in ds:
            out.setdefault(chuan_to(t), []).append(th)
    return out


def thon_cu_theo_thon_moi(to_thon, thon_cu):
    """{thôn cũ: [thôn mới có khai nó, theo thứ tự to_thon]} — chỉ thôn mới đã khai tờ (thôn chưa khai tờ không có file). Thôn cũ khai
    ở từ hai thôn mới trở lên là thôn cũ TÁCH (13/11/2026: Hoàng Lạt cũ một phần về Vũ Xá, một phần về Hoàng Lạt)."""
    noi = {}
    for th in to_thon:
        for c in thon_cu.get(th, {}):
            noi.setdefault(c, []).append(th)
    return noi


def thon_cua_thua(cac, to3, thon_cu, noi_khai, theo_cu=False):
    """Thôn của một thửa theo quy tắc Tách theo thôn. cac = thôn có tờ 2 cấp của thửa (thon_theo_to), to3 = tờ 3 cấp của thửa (chuan_to;
    '' khi không có), thon_cu = doc_thon_cu, noi_khai = thon_cu_theo_thon_moi. → {thôn mới: [thôn cũ của thôn ấy có tờ 3 cấp này]}: mọi
    thôn trong `cac` (thửa ở tờ chung vào mọi thôn có tờ đó), thêm thôn mới khác cùng khai một thôn cũ TÁCH mà thửa đã khớp (người dùng
    chốt 13/11/2026 "vào cả hai file"). theo_cu: {thôn cũ khớp: [thôn mới khai nó]} — rỗng khi không thôn cũ nào khớp. `cac` rỗng → {}."""
    khop = {th: [c for c, ds in thon_cu.get(th, {}).items() if to3 and to3 in ds] for th in cac}
    nhom = {} if theo_cu else {th: list(cu) for th, cu in khop.items()}
    for th, cu in khop.items():
        for c in cu:
            for moi in dict.fromkeys((th, *noi_khai[c])):      # thôn cũ tách: mọi thôn mới có khai nó
                kem = nhom.setdefault(c if theo_cu else moi, [])
                if (moi if theo_cu else c) not in kem:
                    kem.append(moi if theo_cu else c)
    return nhom


def luu_thon(ds, thon_path=None, input_ho_so=None, to_ban_do=None, thon_cu=None):
    """Ghi danh sách thôn vào thon.json (bỏ dòng trống, bỏ tên trùng theo chuan_tdp) và tạo sẵn dau_vao/ho_so_quet/<thôn>/ — tên sai
    (loi_don_vi) → ValueError nêu tên, không ghi gì. Danh sách rỗng ghi {"thon": []} (thanh bên lùi về TDP của Bước 1). Trả danh sách đã ghi.
    to_ban_do (09/11/2026): {tên thôn: [tờ] hoặc chuỗi "232, 234-236"} ghi vào "to_ban_do" (tờ qua chuan_to / doc_day_to — chuỗi sai →
    ValueError); None → giữ tờ đã khai của các thôn còn trong danh sách (thon.json hỏng → JsonHong, không ghi). "thon_cu" (doc_thon_cu)
    của các thôn còn trong danh sách luôn được giữ; thon_cu (12/11/2026, trang Quản trị địa bàn): {tên thôn: {thôn cũ: [tờ] hoặc chuỗi
    "1, 3-5"}} thì ghi thay cho phần đang có (thôn không có trong dict → hết thôn cũ; tờ theo số của xã cũ, chuỗi sai → ValueError).
    Đọc-sửa-ghi dưới khoa_json, ghi tạm + os.replace (ghi_json)."""
    out, da = [], set()
    for x in ds:
        t = ten_don_vi(x)
        if not t:
            continue
        loi = loi_don_vi(t)
        if loi:
            raise ValueError(loi)
        if chuan_tdp(t) not in da:
            da.add(chuan_tdp(t))
            out.append(t)
    f = Path(thon_path) if thon_path is not None else can_dia_ban()['THON_PATH']
    base = Path(input_ho_so) if input_ho_so is not None else can_dia_ban()['INPUT_HO_SO']
    with khoa_json(f):
        if to_ban_do is None:                     # giữ tờ đã khai: thon.json hỏng thì JsonHong (không ghi đè mất tờ của mọi thôn)
            doc_json_de_sua(f)
            to_ban_do = doc_to_thon(f) if f.exists() else {}
        to_ghi = {}
        for k, v in to_ban_do.items():
            ten = next((t for t in out if chuan_tdp(t) == chuan_tdp(ten_don_vi(str(k)))), None)
            ds_to = doc_day_to(v) if isinstance(v, str) else [chuan_to(x) for x in (v or []) if chuan_to(x)]
            if ten and ds_to:
                to_ghi[ten] = list(dict.fromkeys(ds_to))
        if thon_cu is None:
            cu = {chuan_tdp(k): v for k, v in doc_thon_cu(f).items()}
        else:
            cu = {}
            for k, v in thon_cu.items():
                ten_cu = {ten_don_vi(c): (doc_day_to(to) if isinstance(to, str) else [chuan_to(x) for x in (to or []) if chuan_to(x)])
                          for c, to in (v if isinstance(v, dict) else {}).items() if ten_don_vi(c)}
                if ten_cu:
                    cu[chuan_tdp(ten_don_vi(str(k)))] = {c: list(dict.fromkeys(to)) for c, to in ten_cu.items()}
        cu_ghi = {t: cu[chuan_tdp(t)] for t in out if chuan_tdp(t) in cu}
        ghi_json(f, {'thon': out, **({'to_ban_do': to_ghi} if to_ghi else {}), **({'thon_cu': cu_ghi} if cu_ghi else {})})
    for t in out:
        (base / t).mkdir(parents=True, exist_ok=True)
    return out


def loi_ma_xa(ma):
    """'' khi mã ĐVHC cấp xã dùng được (đúng 5 chữ số, giữ số 0 đầu — Cẩm Lý 07519); ngược lại câu lỗi. Rỗng cũng là lỗi."""
    s = str(ma or '').strip()
    if not s:
        return 'Chưa có mã xã'
    if not (s.isdigit() and len(s) == 5):
        return f'Mã xã "{s}" không đúng: cần đúng 5 chữ số theo danh mục đơn vị hành chính cấp xã (ví dụ 07519)'
    return ''


def _doc_dia_ban_json(f):
    try:
        d = json.loads(Path(f).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def doc_ma_xa(dia_ban_path=None, dia_ban=None):
    """Mã ĐVHC cấp xã của địa bàn (cột B báo cáo, mã CHUACOGIAY_<mã xã>_<tờ>_<thửa>): data/<tỉnh>/<xã>/dia_ban.json "ma_xa" (người dùng
    khai bằng nút ✎ Mã xã ở thanh bên, 05/11/2026) → dự phòng DIA_CHI_2_CAP[địa bàn]['ma_xa'] (Cẩm Lý 07519 chạy tiếp không cần tạo
    file) → ''. Mã trong file sai (loi_ma_xa) coi như chưa có."""
    f = Path(dia_ban_path) if dia_ban_path is not None else globals().get('DIA_BAN_PATH')   # chưa chọn địa bàn → chỉ còn dự phòng
    s = str(_doc_dia_ban_json(f).get('ma_xa') or '').strip() if f else ''
    if s and not loi_ma_xa(s):
        return s
    db = dia_ban or globals().get('DIA_BAN')
    return str((DIA_CHI_2_CAP.get(db) or {}).get('ma_xa') or MA_XA_MAC_DINH.get(db) or '')


def luu_ma_xa(ma, dia_ban_path=None):
    """Ghi "ma_xa" vào dia_ban.json của địa bàn (giữ các khóa khác của file; khoa_json + ghi tạm + os.replace). Mã sai → ValueError
    (loi_ma_xa), dia_ban.json hỏng → JsonHong; cả hai không ghi gì. Trả mã đã ghi."""
    s = str(ma or '').strip()
    loi = loi_ma_xa(s)
    if loi:
        raise ValueError(loi)
    f = Path(dia_ban_path) if dia_ban_path is not None else can_dia_ban()['DIA_BAN_PATH']
    with khoa_json(f):
        d = doc_json_de_sua(f)                # file hỏng → JsonHong, không ghi đè mất khai báo "da_lam"
        d['ma_xa'] = s
        ghi_json(f, d)
    return s


# Cấu hình khác của địa bàn trong dia_ban.json (12/11/2026, người dùng: trang quản trị địa bàn "đàng hoàng", thêm địa bàn không phải
# sửa code): "quy_doi_to" (hình dạng một mục của QUY_DOI_TO), "dia_chi_2_cap" ({'xa_moi', 'tinh_moi', 'xa_cu', 'thon_doi'} — một mục
# của DIA_CHI_2_CAP không kèm 'ma_xa'), "ten" ([tỉnh, xã] có dấu). Khóa có trong file (là dict / danh sách đúng kiểu) thì THAY HẲN mục
# trong hai bảng ở đầu file; không có khóa → dùng bảng trong code (Cẩm Lý, Việt Yên chạy như trước khi có file). Hai file dia_ban.json +
# thon.json là toàn bộ cấu hình địa bàn — bản đóng gói kèm đúng hai file này.
def _tep_dia_ban(dia_ban=None, dia_ban_path=None):
    """dia_ban.json của địa bàn `dia_ban` (None = địa bàn đang chọn) dưới DATA_ROOT; không xác định được → None."""
    if dia_ban_path is not None:
        return Path(dia_ban_path)
    g = globals()
    db = str(dia_ban or g.get('DIA_BAN') or '')
    if db and db == g.get('DIA_BAN') and g.get('DIA_BAN_PATH'):
        return Path(g['DIA_BAN_PATH'])
    try:
        tinh, phuong = _tach_dia_ban(db)
    except ValueError:
        return None
    return Path(g.get('DATA_ROOT') or PROJECT_ROOT) / 'data' / tinh / phuong / DIA_BAN_FILE


def _khoa_dia_ban(khoa, kieu, dia_ban=None, dia_ban_path=None):
    """Giá trị khóa `khoa` trong dia_ban.json của địa bàn nếu đúng kiểu `kieu`; không có file / file hỏng / sai kiểu → None."""
    f = _tep_dia_ban(dia_ban, dia_ban_path)
    v = _doc_dia_ban_json(f).get(khoa) if f else None
    return v if isinstance(v, kieu) else None


def quy_doi_to(dia_ban=None, dia_ban_path=None):
    """Bảng quy đổi tờ GCN → tờ BĐĐC của địa bàn (None = đang chọn): dia_ban.json "quy_doi_to" (kể cả {} — đã khai "không có bảng") →
    QUY_DOI_TO[địa bàn] → None. Người gọi chỉ đọc, không sửa dict trả về."""
    v = _khoa_dia_ban('quy_doi_to', dict, dia_ban, dia_ban_path)
    return v if v is not None else QUY_DOI_TO.get(str(dia_ban or globals().get('DIA_BAN') or ''))


def dia_chi_2_cap(dia_ban=None, dia_ban_path=None):
    """Cấu hình địa chỉ 2 cấp của địa bàn (None = đang chọn): dia_ban.json "dia_chi_2_cap" → DIA_CHI_2_CAP[địa bàn] → None (địa bàn
    không cấu hình: cột B / Q tra bảng 2 cấp Việt Yên như trước)."""
    v = _khoa_dia_ban('dia_chi_2_cap', dict, dia_ban, dia_ban_path)
    return v if v is not None else DIA_CHI_2_CAP.get(str(dia_ban or globals().get('DIA_BAN') or ''))


def _sua_dia_ban_json(ham, dia_ban_path=None):
    """Đọc-sửa-ghi dia_ban.json dưới khoa_json: ham(dict) sửa tại chỗ; file hỏng → JsonHong, không ghi (như luu_ma_xa)."""
    f = Path(dia_ban_path) if dia_ban_path is not None else can_dia_ban()['DIA_BAN_PATH']
    with khoa_json(f):
        d = doc_json_de_sua(f)
        ham(d)
        ghi_json(f, d)


def _so_to(v, ten, nho_nhat=None):
    try:
        so = int(str(v).strip())
    except (TypeError, ValueError):
        raise ValueError(f'{ten} "{v}" không phải số nguyên') from None
    if nho_nhat is not None and so < nho_nhat:
        raise ValueError(f'{ten} phải từ {nho_nhat} trở lên, nhận {so}')
    return so


def _khoang_to(m, dong):
    """Một dòng khoảng tờ {'to_tu', 'to_den', 'cong'} đã kiểm (tờ từ ≥ 1, tờ đến ≥ tờ từ, cộng là số nguyên)."""
    if not isinstance(m, dict):
        raise ValueError(f'{dong}: không đúng dạng')
    tu, den = _so_to(m.get('to_tu'), f'{dong}: tờ từ', 1), _so_to(m.get('to_den'), f'{dong}: tờ đến', 1)
    if den < tu:
        raise ValueError(f'{dong}: tờ đến ({den}) nhỏ hơn tờ từ ({tu})')
    return {'to_tu': tu, 'to_den': den, 'cong': _so_to(m.get('cong') or 0, f'{dong}: số cộng')}


def chuan_quy_doi_to(bang):
    """Bảng quy đổi tờ người khai → dạng ghi vào dia_ban.json; sai → ValueError nêu dòng. Hai kiểu, không dùng lẫn: "mac_dinh" (một
    bảng cho cả địa bàn: các khoảng tờ từ–đến cộng thêm) hoặc "xa_cu" (mỗi xã cũ một hoặc nhiều khoảng không giao nhau + "to_doi_thua"
    tờ đã đánh lại số thửa, kèm "xa_moi" tên xã mới và "thon_xa_cu" thôn → xã cũ mặc định). Không khoảng nào → {} ("không có bảng":
    V để trống)."""
    if not isinstance(bang, dict):
        raise ValueError('Bảng quy đổi tờ không đúng dạng')
    mac_dinh, xa_cu = bang.get('mac_dinh') or [], bang.get('xa_cu') or []
    if not isinstance(mac_dinh, list) or not isinstance(xa_cu, list):
        raise ValueError('Bảng quy đổi tờ không đúng dạng')
    if mac_dinh and xa_cu:
        raise ValueError('Chọn một kiểu: một bảng chung cho cả địa bàn, hoặc theo từng xã cũ')
    if mac_dinh:
        return {'mac_dinh': [_khoang_to(m, f'Dòng {i}') for i, m in enumerate(mac_dinh, 1)]}
    if not xa_cu:
        return {}
    muc, khoang = [], {}
    for i, m in enumerate(xa_cu, 1):
        ten = ten_don_vi(m.get('ten') if isinstance(m, dict) else '')
        if not ten:
            raise ValueError(f'Dòng {i}: chưa có tên xã cũ')
        dong = _khoang_to(m, f'Dòng {i} ({ten})')
        for tu, den in khoang.setdefault(chuan_tdp(ten), []):
            if dong['to_tu'] <= den and tu <= dong['to_den']:
                raise ValueError(f'Dòng {i}: xã cũ "{ten}" khai hai lần với khoảng tờ giao nhau')
        khoang[chuan_tdp(ten)].append((dong['to_tu'], dong['to_den']))
        doi = m.get('to_doi_thua') or []
        doi = doc_day_to(doi) if isinstance(doi, (str, list, tuple)) else []
        muc.append({'ten': ten, **dong,
                    **({'to_doi_thua': [int(t) if t.isdigit() else t for t in doi]} if doi else {})})
    out = {'xa_cu': muc}
    if ten_don_vi(bang.get('xa_moi') or ''):
        out = {'xa_moi': ten_don_vi(bang['xa_moi']), **out}
    thon = bang.get('thon_xa_cu') or {}
    if not isinstance(thon, dict):
        raise ValueError('Bảng thôn → xã cũ không đúng dạng')
    thon_ghi = {}
    for t, x in thon.items():
        t, x = ten_don_vi(t), ten_don_vi(x)
        if not t or not x:
            continue
        dung = next((m['ten'] for m in muc if chuan_tdp(m['ten']) == chuan_tdp(x)), None)
        if dung is None:
            raise ValueError(f'Thôn "{t}": xã cũ "{x}" không có trong bảng xã cũ')
        thon_ghi[t] = dung
    if thon_ghi:
        out['thon_xa_cu'] = thon_ghi
    return out


def luu_quy_doi_to(bang, dia_ban_path=None):
    """Ghi "quy_doi_to" vào dia_ban.json (chuan_quy_doi_to; giữ các khóa khác). bang None → bỏ khóa (về bảng trong code nếu có).
    Sai → ValueError, file hỏng → JsonHong; cả hai không ghi gì. Trả bảng đã ghi (None khi bỏ khóa)."""
    moi = None if bang is None else chuan_quy_doi_to(bang)
    _sua_dia_ban_json(lambda d: d.pop('quy_doi_to', None) if moi is None else d.__setitem__('quy_doi_to', moi), dia_ban_path)
    return moi


def chuan_dia_chi_2_cap(cfg):
    """Cấu hình địa chỉ 2 cấp người khai → dạng ghi vào dia_ban.json; sai → ValueError. 'xa_moi' / 'tinh_moi' kèm chữ cấp ("Xã Cẩm Lý",
    "Thành phố Bắc Ninh" — bắt buộc cả hai); 'xa_cu' danh sách tên xã cũ (bỏ trùng); 'thon_doi' {thôn cũ: thôn mới} — thôn cũ tách về
    nhiều thôn mới (13/11/2026, Hoàng Lạt cũ → Vũ Xá + Hoàng Lạt) thì giá trị là danh sách [thôn mới, …] (bỏ trùng; còn một thì ghi chuỗi)."""
    if not isinstance(cfg, dict):
        raise ValueError('Cấu hình địa chỉ 2 cấp không đúng dạng')
    xa, tinh = ten_don_vi(cfg.get('xa_moi') or ''), ten_don_vi(cfg.get('tinh_moi') or '')
    if not _cap_dau(xa, CAP_XA):
        raise ValueError(f'Tên xã / phường mới phải bắt đầu bằng {", ".join(CAP_XA)} (ví dụ "Xã Cẩm Lý")')
    if not _cap_dau(tinh, CAP_TINH):
        raise ValueError(f'Tên tỉnh / thành phố mới phải bắt đầu bằng {", ".join(CAP_TINH)} (ví dụ "Thành phố Bắc Ninh")')
    xa_cu, thon_doi = cfg.get('xa_cu') or [], cfg.get('thon_doi') or {}
    if not isinstance(xa_cu, list) or not isinstance(thon_doi, dict):
        raise ValueError('Cấu hình địa chỉ 2 cấp không đúng dạng')
    ds = list({chuan_tdp(x): ten_don_vi(x) for x in xa_cu if isinstance(x, str) and ten_don_vi(x)}.values())
    doi = {}
    for k, v in thon_doi.items():
        moi = list({chuan_tdp(x): ten_don_vi(x) for x in ([v] if isinstance(v, str) else v if isinstance(v, list) else [])
                    if isinstance(x, str) and ten_don_vi(x)}.values())
        if ten_don_vi(k) and moi:
            doi[ten_don_vi(k)] = moi[0] if len(moi) == 1 else moi
    return {'xa_moi': xa, 'tinh_moi': tinh, 'xa_cu': ds, 'thon_doi': doi}


def luu_dia_chi_2_cap(cfg, dia_ban_path=None):
    """Ghi "dia_chi_2_cap" vào dia_ban.json (chuan_dia_chi_2_cap; giữ các khóa khác). cfg None → bỏ khóa. Trả cấu hình đã ghi."""
    moi = None if cfg is None else chuan_dia_chi_2_cap(cfg)
    _sua_dia_ban_json(lambda d: d.pop('dia_chi_2_cap', None) if moi is None else d.__setitem__('dia_chi_2_cap', moi), dia_ban_path)
    return moi


def luu_ten(tinh, xa, dia_ban_path=None):
    """Ghi tên có dấu của địa bàn vào dia_ban.json ("ten": [tỉnh, xã] — đi theo thư mục địa bàn sang máy khác, khác tên nhớ riêng từng
    máy ở data/cau_hinh.json). Tên rỗng → ValueError. Trả (tỉnh, xã) đã ghi."""
    ten = (ten_don_vi(tinh), ten_don_vi(xa))
    if not all(ten):
        raise ValueError('Tên tỉnh / thành phố và tên xã / phường không được để trống')
    _sua_dia_ban_json(lambda d: d.__setitem__('ten', list(ten)), dia_ban_path)
    return ten


def don_vi_ocr(tdp='', dia_ban=None, tdp_ds=()):
    """Đơn vị OCR theo ô "Thôn / TDP" của thanh bên: tên thôn / tổ; '' ("(cả xã)") → tổ trong tdp_ds (danh sách TDP của địa bàn, từ
    kết quả Bước 1) trùng tên thư mục phường khi bỏ dấu (xã 2 cấp: TDP "Cẩm Lý" là cả xã cam_ly), không có
    thì tên thư mục phường ('cam_ly'). Không lấy tên có dấu đã nhớ trong data/cau_hinh.json: tên đó riêng từng máy (chỉ máy tạo địa
    bàn có) — hai máy ra hai thư mục nguồn cho cùng phiên ocr_<…> (rà soát RV-2, 30/10/2026)."""
    t = ten_don_vi(tdp)
    if t:
        return t
    db = dia_ban or globals().get('DIA_BAN')
    if not db:
        raise ValueError('Chưa chọn địa bàn — không biết tên phường/xã làm đơn vị OCR')
    ma = str(db).replace('\\', '/').rstrip('/').split('/')[-1]
    return next((ten_don_vi(x) for x in tdp_ds if chuan_hoa_ten(x) == ma and not loi_don_vi(x)), ma)


def phien_ocr_cua(don_vi):
    """Mã phiên OCR lâu dài của đơn vị: 'ocr_' + tên bỏ dấu, chữ thường, khoảng trắng → '_' ('Bích Động' → 'ocr_bich_dong').
    Một hàm duy nhất cho giao diện, Bước 0, Bước 4. Tên không hợp lệ (loi_don_vi) → ValueError."""
    return PHIEN_OCR_TIEN_TO + chuan_hoa_ten(_can_don_vi(don_vi))


def don_vi_khac_cua_phien(td, don_vi):
    """Phiên OCR (td: thu_muc_dot) đã là phiên của đơn vị KHÁC don_vi (manifest.json "don_vi", so bằng chuan_tdp) → tên đơn vị đó;
    chưa có manifest, manifest không ghi đơn vị (lệnh cũ --dot) hay cùng đơn vị → ''. Hai tên chỉ khác dấu / ký tự ('Xuân Đông' và
    'Xuân Động', 'Tổ 1' và 'Tổ-1') ra cùng mã phiên ocr_<…> nhưng là hai thư mục nguồn: không dùng chung một phiên (rà soát RV-1)."""
    import json
    try:
        cu = json.loads(Path(td['MANIFEST']).read_text(encoding='utf-8')).get('don_vi') or ''
    except (OSError, ValueError, AttributeError):
        return ''
    return cu if isinstance(cu, str) and chuan_tdp(cu) != chuan_tdp(don_vi) else ''


def thu_muc_nguon_ocr(don_vi, input_ho_so=None):
    """Thư mục chứa hồ sơ quét của đơn vị: dau_vao/ho_so_quet/<tên đơn vị>/ (tên có dấu, NFC) — mỗi hồ sơ một thư mục <Mã>/."""
    base = Path(input_ho_so) if input_ho_so is not None else can_dia_ban()['INPUT_HO_SO']
    return base / _can_don_vi(don_vi)


PHIEN_DDK_TIEN_TO = 'ddk_'


def phien_ddk_cua(don_vi):
    """Mã phiên OCR đơn đăng ký đất đai (chưa có GCN) của đơn vị: 'ddk_' + tên dạng mã ('An Đức' → 'ddk_an_duc') — phiên riêng, tách
    khỏi phiên GCN ocr_<…> (người dùng chốt 05/11/2026). Tên không hợp lệ → ValueError."""
    return PHIEN_DDK_TIEN_TO + chuan_hoa_ten(_can_don_vi(don_vi))


def thu_muc_nguon_ddk(don_vi, input_bieu_mau=None):
    """Thư mục đơn ĐKĐĐ đã ký + CCCD quét của đơn vị: dau_vao/bieu_mau_da_ky/<tên đơn vị>/ — mỗi hồ sơ một thư mục con (tên tùy ý,
    Bước 4 --loai ddk đổi thành CHUACOGIAY_<mã xã>_<tờ>_<thửa>)."""
    base = Path(input_bieu_mau) if input_bieu_mau is not None else can_dia_ban()['INPUT_BIEU_MAU_DA_KY']
    return base / _can_don_vi(don_vi)


def tinh_trang_ddk(don_vi):
    """Hồ sơ đơn ĐKĐĐ chưa có GCN trong dau_vao/bieu_mau_da_ky/<đơn vị>/ (giao diện hiện trước khi bấm OCR, Bước 4 --loai ddk) →
    {'don_vi', 'phien' (ddk_<…>), 'thu_muc', 'ma_xa', 'ho_so' {tên thư mục con: số file PDF / ảnh}, 'da_ocr' {tên: [phiên]} (thư mục đã
    mang mã CHUACOGIAY_… / DDK_CHUA_RO_… có JSON ở phiên nào của địa bàn), 'chua_ocr' [tên], 'roi' [file nằm rời], 'trong' [thư mục không
    có file]}. Chỉ trên máy."""
    don_vi = _can_don_vi(don_vi)
    thu_muc = thu_muc_nguon_ddk(don_vi)
    muc = sorted(thu_muc.iterdir()) if thu_muc.is_dir() else []
    files = [f.relative_to(thu_muc).as_posix() for p in muc for f in ([p] if p.is_file() else p.rglob('*')) if f.is_file()]
    return tinh_trang_ddk_tu_tep(don_vi, thu_muc, doc_ma_xa(), files, lambda co_ma: ho_so_da_ocr(chi_ma=co_ma),
                                 [p.name for p in muc if p.is_dir()])


def tinh_trang_ddk_tu_tep(don_vi, thu_muc, ma_xa, files, da_ocr_cua, thu_muc_con=()):
    """Phần tính của tinh_trang_ddk, không đọc đĩa — dùng chung cho thư mục trên máy và bảng hồ sơ quét của máy chủ trung tâm
    (trung_tam/may_tho.py): files = đường dẫn tương đối ('<thư mục con>/…/x.pdf', file rời 'x.pdf') của mọi file trong thư mục đơn của
    đơn vị, theo thứ tự hiện; da_ocr_cua([tên thư mục mang mã]) → như ho_so_da_ocr(chi_ma=…); thu_muc_con: tên mọi thư mục con (kể cả
    thư mục không có file nào — vào 'trong')."""
    from ocr import don_dkdd, ingest
    out = {'don_vi': don_vi, 'phien': phien_ddk_cua(don_vi), 'thu_muc': str(thu_muc), 'ma_xa': ma_xa, 'ho_so': {}, 'da_ocr': {},
           'chua_ocr': [], 'roi': [], 'trong': []}
    bo = {'_goc', ingest.MERGED_IMAGE_FOLDER, ingest.SKIPPED_FOLDERS}
    dem = {t: 0 for t in thu_muc_con if not t.startswith(('_', '.'))}
    for rel in files:
        dau, *con = str(rel).replace('\\', '/').split('/')
        if not con:
            if not dau.startswith(('.', '~$')):
                out['roi'].append(dau)
            continue
        if dau.startswith(('_', '.')):
            continue
        dem.setdefault(dau, 0)
        if not con[-1].startswith(('.', '~$')) and not (bo & set(con)) and (con[-1].lower().endswith('.pdf') or ingest.is_image(con[-1])):
            dem[dau] += 1
    for ten, n in dem.items():
        (out['ho_so'].__setitem__(ten, n) if n else out['trong'].append(ten))
    co_ma = [t for t in out['ho_so'] if don_dkdd.is_ddk_code(t) or t.startswith(don_dkdd.TEMP_CODE_PREFIX)]
    da = da_ocr_cua(co_ma) if co_ma else {}
    out['da_ocr'] = {t: [x['phien'] for x in da[khoa_ma_ho_so(t)]] for t in co_ma if khoa_ma_ho_so(t) in da}
    out['chua_ocr'] = [t for t in out['ho_so'] if t not in out['da_ocr']]
    return out


@loi_rust.chon('khoa_ma_ho_so')
def khoa_ma_ho_so(ma):
    """Khóa so khớp một mã hồ sơ giữa nguồn và các phiên: tên thư mục hồ sơ (ingest.dossier_folder_name) dạng NFC, không phân biệt
    hoa/thường (NTFS, Drive qua vùng tạm Windows)."""
    from ocr import ingest
    return ingest.dossier_folder_name(nfc(ma)).casefold()


def ho_so_da_ocr(chi_ma=None, dot_dir=None):
    """Hồ sơ đã có kết quả OCR (JSON hồ sơ ho_so/<Mã>/<tên>.json; không tính _xong.json / _tk.json của phiên nhiều máy) trong MỌI
    phiên của địa bàn → {khoa_ma_ho_so: [{'phien', 'thu_muc' (tên thư mục <Mã>), 'json' [tên], 'pdf' {tên: (kích thước, md5 | None)}}]}
    theo tên phiên. Kết quả đã dời vào _cu_<giờ>/ (Ép chạy lại) không tính; hồ sơ lỗi khi OCR (không có JSON) không tính.
    chi_ma: chỉ xét các mã này (None = mọi mã). Duyệt dot/*/ho_so/<Mã>/ (md5 luôn None)."""
    chi = None if chi_ma is None else {khoa_ma_ho_so(m) for m in chi_ma}
    out = {}

    def ghi(phien, thu_muc, tep):
        js = sorted(t for t, _ in tep if t.lower().endswith('.json') and not t.startswith('_'))
        if js:
            out.setdefault(khoa_ma_ho_so(thu_muc), []).append(
                {'phien': phien, 'thu_muc': thu_muc, 'json': js, 'pdf': {t: v for t, v in tep if t.lower().endswith('.pdf')}})

    def can(ten):
        return not ten.startswith('_') and (chi is None or khoa_ma_ho_so(ten) in chi)
    base = Path(dot_dir) if dot_dir is not None else can_dia_ban()['DOT_DIR']
    if not base.is_dir():
        return out
    for ph in sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith('_')):
        if not (ph / 'ho_so').is_dir():
            continue
        for d in sorted(x for x in (ph / 'ho_so').iterdir() if x.is_dir() and can(x.name)):
            ghi(ph.name, d.name, [(f.name, (f.stat().st_size, None)) for f in d.iterdir() if f.is_file()])
    return out


def tinh_trang_don_vi(don_vi):
    """Hồ sơ trong thư mục nguồn của đơn vị và phần chưa OCR (giao diện hiện trước khi bấm OCR, Bước 0) → {'don_vi', 'phien',
    'thu_muc', 'ho_so' {Mã: [đường dẫn tương đối]}, 'sai' [(đường dẫn, lý do)], 'zip' [đường dẫn], 'da_ocr' {Mã: [phiên]},
    'chua_ocr' [Mã], 'chua_xong' {Mã: số trang chưa OCR được}, 'thay' {Mã: [đường dẫn]}, 'anh' {Mã: số ảnh chờ ghép}}. 'anh': ảnh chụp Bước 4 sẽ ghép thành PDF (ingest.merge_image_tree) — hồ sơ của chúng tính vào 'ho_so' như đã có PDF ghép. 'chua_xong': hồ sơ đã OCR ở chính phiên
    ocr_<đơn vị> mà còn trang lỗi (tong_ket.json 'ho_so_chua_xong' — không đọc JSON hồ sơ; rà soát RV-4): OCR mới OCR lại chúng (vẫn
    nằm trong 'da_ocr'). 'thay': hồ sơ đã OCR (trừ 'chua_xong') mà nguồn có PDF bản đã OCR không có (so theo tên — bổ sung GT sau khi
    đã OCR…): OCR mới bỏ qua hồ sơ đó (Bước 4 so thêm nội dung)."""
    import json
    don_vi = _can_don_vi(don_vi)
    thu_muc = thu_muc_nguon_ocr(don_vi)
    phien = phien_ocr_cua(don_vi)
    files = [p.relative_to(thu_muc).as_posix() for p in thu_muc.rglob('*') if p.is_file()] if thu_muc.is_dir() else []

    def tong_ket_cua():
        try:
            return json.loads(thu_muc_dot(phien)['TONG_KET'].read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}
    return tinh_trang_don_vi_tu_tep(don_vi, phien, thu_muc, files, lambda ma: ho_so_da_ocr(chi_ma=ma), tong_ket_cua)


def tinh_trang_don_vi_tu_tep(don_vi, phien, thu_muc, files, da_ocr_cua, tong_ket_cua):
    """Phần tính của tinh_trang_don_vi, không đọc đĩa — dùng chung cho thư mục trên máy và bảng hồ sơ quét của máy chủ
    trung tâm (trung_tam/may_tho.py): files = đường dẫn tương đối mọi file trong nguồn của đơn vị; da_ocr_cua([mã]) → như
    ho_so_da_ocr(chi_ma=…); tong_ket_cua() → nội dung tong_ket.json của phiên ({} khi không có / hỏng), chỉ gọi khi phiên có hồ sơ đã
    OCR của nguồn. Ảnh có mã tính vào hồ sơ như PDF sẽ ghép."""
    from ocr import ingest
    ho_so, sai, zips = ingest.analyze_source(files)
    anh = ingest.image_merge_plan(files)[0]
    for tm, ma, loai in anh:                     # ảnh Bước 4 sẽ ghép thành PDF: tính vào hồ sơ ngay (chưa OCR thì OCR luôn lần này)
        pdf = f'{tm}/{ingest.dossier_folder_name(ma)} - {loai}.pdf'.lstrip('/')
        if pdf not in ho_so.get(ma, []):
            ho_so.setdefault(ma, []).append(pdf)
    da = da_ocr_cua(list(ho_so)) if ho_so else {}
    da_ocr = {ma: [x['phien'] for x in da[khoa_ma_ho_so(ma)]] for ma in ho_so if khoa_ma_ho_so(ma) in da}
    tk = tong_ket_cua() if any(phien in ps for ps in da_ocr.values()) else {}
    cx = {khoa_ma_ho_so(m): n for m, n in ((tk if isinstance(tk, dict) else {}).get('ho_so_chua_xong') or {}).items()}
    chua_xong = {ma: cx[khoa_ma_ho_so(ma)] for ma, ps in da_ocr.items() if phien in ps and khoa_ma_ho_so(ma) in cx}
    thay = {}
    for ma in da_ocr:
        ban = {t.casefold() for x in da[khoa_ma_ho_so(ma)] for t in x['pdf']}
        moi = [rel for rel in ho_so[ma] if ingest.destination_name(rel).casefold() not in ban] if ban and ma not in chua_xong else []
        if moi:
            thay[ma] = moi
    return {'don_vi': don_vi, 'phien': phien, 'thu_muc': thu_muc, 'ho_so': ho_so, 'sai': sai, 'zip': zips,
            'da_ocr': da_ocr, 'chua_ocr': [ma for ma in ho_so if ma not in da_ocr], 'chua_xong': chua_xong, 'thay': thay,
            'anh': {ma: sum(len(v) for (_, m, _), v in anh.items() if m == ma) for _, ma, _ in anh}}


def thu_muc_bo_ban_do(ma_bo, input_ban_do=None, ban_do_dir=None):
    """Thư mục của một BỘ bản đồ (bộ của một xã cũ…) — nơi duy nhất ghép mã bộ vào đường dẫn.
    → {'DGN': file .dgn của bộ, 'JSON': tờ đã đọc, 'RAW': cache đọc DGN}. File PID MicroStation (microstation_<pid>.pid) nằm trong JSON."""
    inp = Path(input_ban_do) if input_ban_do is not None else can_dia_ban()['INPUT_BAN_DO']
    out = Path(ban_do_dir) if ban_do_dir is not None else can_dia_ban()['BAN_DO_DIR']
    return {'DGN': inp / str(ma_bo), 'JSON': out / str(ma_bo), 'RAW': out / str(ma_bo) / 'raw'}


def doc_bo_ban_do(ban_do_dir=None):
    """Đọc ban_do/bo_ban_do.json → {'chinh': mã hoặc None, 'bo': {mã: {'ten', 'mau'}}} (bộ theo thứ tự ghi).
    Thư mục con có JSON tờ mà chưa ghi trong file cũng được thêm (tên hiển thị = tên thư mục). Bộ chính thiếu hoặc không còn
    → bộ đầu tiên."""
    out = Path(ban_do_dir) if ban_do_dir is not None else can_dia_ban()['BAN_DO_DIR']
    f = out / BAN_DO_BO_FILE
    d = {}
    if f.exists():
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            pass
    co_to = [p.name for p in sorted(out.iterdir()) if p.is_dir() and any(p.glob('*.json'))] if out.exists() else []
    return bo_ban_do_tu(d, co_to)


def bo_ban_do_tu(d, thu_muc_co_to):
    """Cấu hình bộ bản đồ từ nội dung bo_ban_do.json (d; {} khi chưa có) và tên các thư mục con của ban_do/ có tờ JSON (theo thứ
    tự tên). Bỏ thư mục raw/, sao_luu/, _…
    Bộ có ghi "xa_cu" (tên xã cũ của QUY_DOI_TO mà bộ thuộc về, '' = không thuộc xã cũ nào — cách xem tờ 2 cấp của trang Bản đồ) thì giữ."""
    cfg = {'chinh': None, 'bo': {}}
    try:
        cfg = {'chinh': d.get('chinh'), 'bo': {str(k): {'ten': v.get('ten') or str(k), 'mau': v.get('mau') or BAN_DO_BO_MAU[0],
                                                        **({'xa_cu': nfc(v['xa_cu'])} if isinstance(v.get('xa_cu'), str) else {})}
                                               for k, v in (d.get('bo') or {}).items()}}
    except AttributeError:
        pass
    for ten in thu_muc_co_to:
        if ten not in ('raw', 'sao_luu') and not ten.startswith('_'):
            cfg['bo'].setdefault(ten, {'ten': ten, 'mau': BAN_DO_BO_MAU[len(cfg['bo']) % len(BAN_DO_BO_MAU)]})
    if cfg['chinh'] not in cfg['bo']:
        cfg['chinh'] = next(iter(cfg['bo']), None)
    return cfg


def bo_ban_do_mac_dinh(dia_ban=None, root=None):
    """(mã, tên hiển thị) của bộ nhận dữ liệu khi địa bàn chưa có bộ nào (chuyển bố cục phẳng cũ; đọc .dgn khi chưa tạo bộ): bộ bản đồ
    đặt theo xã nên lấy thư mục xã của địa bàn và tên có dấu của xã — 'bac_ninh/cam_ly' → ('cam_ly', 'Cẩm Lý')."""
    dia_ban = dia_ban or can_dia_ban()['DIA_BAN']
    return _tach_dia_ban(dia_ban)[1], ten_co_dau(dia_ban, root=root)[1]


def ghi_bo_ban_do(cfg, ban_do_dir=None):
    """Ghi cấu hình bộ bản đồ vào ban_do/bo_ban_do.json (khoa_json + ghi tạm + os.replace)."""
    out = Path(ban_do_dir) if ban_do_dir is not None else can_dia_ban()['BAN_DO_DIR']
    with khoa_json(out / BAN_DO_BO_FILE):
        ghi_json(out / BAN_DO_BO_FILE, cfg, indent=2)


def sua_bo_ban_do(ham, ban_do_dir=None):
    """Đọc-sửa-ghi bo_ban_do.json dưới khoa_json: cấu hình (như doc_bo_ban_do) → ham(cấu hình) sửa tại chỗ → ghi lại. → (cấu hình mới,
    giá trị ham trả). File hỏng → JsonHong, không gọi ham, không ghi (doc_bo_ban_do vẫn đọc thành cấu hình mặc định để hiện trang)."""
    out = Path(ban_do_dir) if ban_do_dir is not None else can_dia_ban()['BAN_DO_DIR']
    f = out / BAN_DO_BO_FILE
    with khoa_json(f):
        d = doc_json_de_sua(f)
        co_to = [p.name for p in sorted(out.iterdir()) if p.is_dir() and any(p.glob('*.json'))] if out.exists() else []
        cfg = bo_ban_do_tu(d, co_to)
        kq = ham(cfg)
        ghi_bo_ban_do(cfg, out)
    return cfg, kq


def can_dia_ban():
    """Dict đường dẫn hiện hành, hoặc SystemExit rõ ràng khi chưa chọn địa bàn."""
    g = globals()
    if not g.get('DIA_BAN'):
        raise SystemExit('✗ Chưa chọn địa bàn: thêm --dia-ban <tinh>/<phuong> (ví dụ bac_ninh/viet_yen), đặt biến GTDD_DIA_BAN, '
                         f'hoặc chọn ở ô Địa bàn làm việc đầu trang của giao diện (ghi vào data/{CAU_HINH_FILE_NAME}). Địa bàn đã có: {liet_ke_dia_ban() or "chưa có"}')
    return {k: g[k] for k in ('DIA_BAN', 'DIA_BAN_DIR', 'INPUT_DIR', 'INPUT_EXCEL', 'INPUT_HO_SO', 'INPUT_BAN_DO',
                               'INPUT_BIEU_MAU_DA_KY', 'BAN_DO_DIR', 'BAN_DO_BO', 'BAN_DO_BACKUP', 'BAN_DO_NHAT_KY', 'THEO_DOI_DIR',
                               'THEO_DOI_PATH', 'THEO_DOI_BACKUP', 'DOT_DIR', 'BAO_CAO_NGAY_DIR', 'BAO_CAO_NGAY_PATH',
                               'THON_PATH', 'DIA_BAN_PATH', 'BAO_CAO_OCR_DIR', 'TIEP_NHAN_DIR', 'NHAP_DON_DIR')}


def dat_dia_ban(dia_ban, root=None, root_mau=None, luu=False):
    """Đổi địa bàn đang làm cho tiến trình này (cập nhật mọi hằng của module); luu=True ghi vào data/cau_hinh.json.
    Test gọi với root=tmp, root_mau=PROJECT_ROOT để dùng dữ liệu tạm nhưng mẫu thật."""
    r = Path(root) if root else PROJECT_ROOT
    globals().update(duong_dan(r, dia_ban, root_mau=root_mau))
    globals()['DATA_ROOT'] = r
    globals()['MAU_ROOT'] = Path(root_mau) if root_mau else r
    if luu and dia_ban:
        luu_dia_ban(dia_ban, r)
    return globals().get('DIA_BAN')


def ten_dia_ban(root=None):
    """Tên có dấu gõ lúc tạo địa bàn, để giao diện hiện thay tên thư mục: {'bac_ninh/cam_ly': ('Bắc Ninh', 'Cẩm Lý')}
    (data/cau_hinh.json["ten_dia_ban"]; địa bàn tạo bằng tên không dấu thì không có)."""
    import json
    f = Path(root or DATA_ROOT) / 'data' / CAU_HINH_FILE_NAME
    try:
        m = json.loads(f.read_text(encoding='utf-8')).get('ten_dia_ban') or {}
        return {k: tuple(v) for k, v in m.items() if isinstance(v, list) and len(v) == 2}
    except (OSError, ValueError, AttributeError):
        return {}


# Tên có dấu chuẩn khi data/cau_hinh.json chưa nhớ tên của địa bàn (tạo bằng tên không dấu, data/ chép từ máy khác) — 03/11/2026:
# tỉnh / thành phố theo đơn vị hành chính từ 01/7/2025 kèm tên tỉnh cũ (thư mục tạo trước sáp nhập); xã / phường đã gặp trong dự án.
TEN_TINH_CHUAN = {chuan_hoa_ten(t): t for t in (
    'Hà Nội', 'Huế', 'Lai Châu', 'Điện Biên', 'Sơn La', 'Lạng Sơn', 'Quảng Ninh', 'Thanh Hóa', 'Nghệ An', 'Hà Tĩnh', 'Cao Bằng',
    'Tuyên Quang', 'Lào Cai', 'Thái Nguyên', 'Phú Thọ', 'Bắc Ninh', 'Hưng Yên', 'Hải Phòng', 'Ninh Bình', 'Quảng Trị', 'Đà Nẵng',
    'Quảng Ngãi', 'Gia Lai', 'Khánh Hòa', 'Lâm Đồng', 'Đắk Lắk', 'Hồ Chí Minh', 'Đồng Nai', 'Tây Ninh', 'Cần Thơ', 'Vĩnh Long',
    'Đồng Tháp', 'Cà Mau', 'An Giang',
    'Hà Giang', 'Yên Bái', 'Bắc Kạn', 'Hòa Bình', 'Vĩnh Phúc', 'Bắc Giang', 'Thái Bình', 'Hải Dương', 'Hà Nam', 'Nam Định',
    'Quảng Bình', 'Thừa Thiên Huế', 'Quảng Nam', 'Kon Tum', 'Bình Định', 'Phú Yên', 'Ninh Thuận', 'Đắk Nông', 'Bình Thuận',
    'Bình Phước', 'Bình Dương', 'Bà Rịa - Vũng Tàu', 'Long An', 'Tiền Giang', 'Bến Tre', 'Trà Vinh', 'Hậu Giang', 'Sóc Trăng',
    'Bạc Liêu', 'Kiên Giang')}
TEN_XA_CHUAN = {f'{chuan_hoa_ten(t)}/{chuan_hoa_ten(x)}': x for t, ds in {
    'Bắc Ninh': ('Cẩm Lý', 'Việt Yên', 'Tự Lạn', 'Nếnh', 'Vân Hà'),
}.items() for x in ds}


def _cap_dau(chu, cac_cap):
    """Chữ cấp đơn vị đứng đầu chuỗi: ('Xã Cẩm Lý', CAP_XA) → 'Xã'; ('Thành phố Bắc Ninh', CAP_TINH) → 'Thành phố'; không có → ''."""
    t = ' '.join(nfc(chu).split()).lower()
    return next((c for c in cac_cap if t.startswith(c.lower() + ' ')), '')


def cap_xa(dia_ban):
    """'Xã' / 'Phường' / 'Đặc khu' của địa bàn 'bac_ninh/cam_ly': chữ đầu của DIA_CHI_2_CAP[địa bàn]['xa_moi'] ('Xã Cẩm Lý' → 'Xã' — cùng
    nguồn với dòng Kính gửi của đơn, don_word.kinh_gui_mac_dinh). Địa bàn không có cấu hình → '' (thanh bên ghi chung
    "Phường / xã", dòng thôn ghi "Thôn / TDP")."""
    return _cap_dau((dia_chi_2_cap(dia_ban) or {}).get('xa_moi'), CAP_XA) if dia_ban else ''


def chu_thon(cap_xa=''):
    """Chữ gọi thôn GIỮA CÂU theo cấp của địa bàn (28/11/2026, người dùng: "đơn vị hành chính là phường thì phải là tổ dân phố (TDP)
    chứ không phải là thôn", "đổi những chỗ như vậy sang tdp, cả phường đối với phường, đối với xã thì để là thôn, cả xã"): 'Phường' →
    'TDP', 'Đặc khu' → 'thôn / TDP', 'Xã' và chưa biết cấp → 'thôn' (câu cũ giữ nguyên). Giao diện: cap-don-vi.ts chuThonNho; Rust:
    loi::thon::chu_thon."""
    return {'Phường': 'TDP', 'Đặc khu': 'thôn / TDP'}.get(cap_xa or '', 'thôn')


def chu_thon_dau(cap_xa=''):
    """Như chu_thon, ĐẦU CÂU / đầu nhãn: 'Thôn' / 'TDP' / 'Thôn / TDP'."""
    t = chu_thon(cap_xa)
    return t[:1].upper() + t[1:]


def chu_ca_xa(cap_xa=''):
    """'cả phường' khi địa bàn là phường, còn lại 'cả xã' (như "(cả xã)" của ô Thôn / TDP)."""
    return 'cả phường' if cap_xa == 'Phường' else 'cả xã'


def cap_tinh(dia_ban):
    """'Thành phố' / 'Tỉnh' của tỉnh chứa địa bàn (nhận 'bac_ninh/cam_ly' hoặc mã tỉnh 'bac_ninh'): chữ đầu của 'tinh_moi' của địa bàn đó
    trong DIA_CHI_2_CAP ('Thành phố Bắc Ninh' → 'Thành phố'); địa bàn chưa cấu hình thì theo một địa bàn đã cấu hình cùng tỉnh (cấp là
    của tỉnh, không của xã — ô tỉnh không đổi chữ khi đổi xã). Tỉnh chưa có địa bàn nào cấu hình → '' (thanh bên ghi chung)."""
    db = str(dia_ban or '')
    tinh = db.split('/')[0]
    cung_tinh = dict.fromkeys([*DIA_CHI_2_CAP, *liet_ke_dia_ban(globals().get('DATA_ROOT'))])     # cả địa bàn khai trong dia_ban.json
    ung_vien = [db, *(k for k in cung_tinh if k.split('/')[0] == tinh)] if tinh else []
    return next((c for c in (_cap_dau((dia_chi_2_cap(k) or {}).get('tinh_moi'), CAP_TINH) for k in ung_vien) if c), '')


def ten_co_dau(dia_ban, ten=None, root=None):
    """(tỉnh, phường) để giao diện hiện cho 'bac_ninh/cam_ly': tên gõ lúc tạo (ten_dia_ban — truyền sẵn qua ten khi gọi nhiều lần), không
    có thì bảng tên chuẩn (TEN_TINH_CHUAN / TEN_XA_CHUAN) → ('Bắc Ninh', 'Cẩm Lý'); phần không có trong bảng giữ mã thư mục. Tên khai
    trong dia_ban.json của địa bàn ("ten", luu_ten — 12/11/2026) đứng trước cả ba: đi theo thư mục địa bàn, máy nào cũng hiện như nhau."""
    try:
        f = Path(root) / 'data' / Path(*_tach_dia_ban(dia_ban)) / DIA_BAN_FILE if root else None
    except ValueError:
        f = None
    trong_file = _khoa_dia_ban('ten', list, dia_ban, f) or []
    if len(trong_file) == 2 and all(isinstance(x, str) and x.strip() for x in trong_file):
        return tuple(trong_file)
    ten = ten_dia_ban(root) if ten is None else ten
    if dia_ban in ten:
        return ten[dia_ban]
    tinh, _, xa = str(dia_ban).partition('/')
    return TEN_TINH_CHUAN.get(tinh, tinh), TEN_XA_CHUAN.get(dia_ban, xa)


def luu_ten_dia_ban(dia_ban, tinh, phuong, root=None):
    """Ghi tên có dấu của địa bàn vào data/cau_hinh.json (khóa "ten_dia_ban": {địa bàn: [tỉnh, phường]})."""
    import json
    f = Path(root or DATA_ROOT) / 'data' / CAU_HINH_FILE_NAME
    with _KHOA_CAU_HINH:
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            d = {}
        m = d.get('ten_dia_ban') if isinstance(d.get('ten_dia_ban'), dict) else {}
        m[dia_ban] = [tinh, phuong]
        d['ten_dia_ban'] = m
        _ghi_cau_hinh(f, d)


# Cấu hình địa bàn cho app điện thoại Bá Nin Quét (14/11/2026, người dùng: "dữ liệu địa bàn từ admin config … import vào app luôn"):
# bản đã gộp mọi lớp (dia_ban.json / thon.json → bảng trong code → tên chuẩn) để app không phải biết các lớp đó. Máy chủ tiếp nhận
# trả bản của địa bàn đang chạy (GET /api/dia-ban), xuat_dia_ban_app.py ghi bản mọi địa bàn để đóng vào APK lúc dựng.
CAU_HINH_APP_PHIEN_BAN = 1


def cau_hinh_app(dia_ban, root=None):
    """Cấu hình một địa bàn ('bac_ninh/cam_ly') cho app điện thoại, dưới `root` (None = DATA_ROOT): {'ma', 'tinh', 'xa' (tên có dấu),
    'cap_xa' ('Xã' / 'Phường' / 'Đặc khu' / ''), 'ma_xa', 'xa_moi', 'tinh_moi' (dòng địa chỉ: 'Xã Cẩm Lý', 'Thành phố Bắc Ninh'),
    'xa_cu' [tên], 'thon' [tên], 'to_ban_do' {thôn: [tờ]}, 'thon_cu' {thôn: {thôn cũ: [tờ]}}, 'thon_doi' {tên cũ trong địa chỉ: thôn
    hoặc [thôn]}, 'quy_doi_to' (bảng quy đổi tờ GCN → BĐĐC hoặc None)}. Chỉ đọc."""
    goc = Path(root or globals().get('DATA_ROOT') or PROJECT_ROOT) / 'data' / Path(*_tach_dia_ban(dia_ban))
    f_db, f_thon = goc / DIA_BAN_FILE, goc / THON_FILE
    dc = dia_chi_2_cap(dia_ban, f_db) or {}
    tinh, xa = ten_co_dau(dia_ban, root=root)
    return {
        'ma': dia_ban, 'tinh': tinh, 'xa': xa, 'cap_xa': _cap_dau(dc.get('xa_moi'), CAP_XA), 'ma_xa': doc_ma_xa(f_db, dia_ban),
        'xa_moi': nfc(dc.get('xa_moi')), 'tinh_moi': nfc(dc.get('tinh_moi')),
        'xa_cu': [nfc(x) for x in dc.get('xa_cu') or [] if isinstance(x, str) and x.strip()],
        'thon': doc_thon(f_thon), 'to_ban_do': doc_to_thon(f_thon), 'thon_cu': doc_thon_cu(f_thon),
        'thon_doi': {nfc(k): v for k, v in (dc.get('thon_doi') or {}).items() if isinstance(k, str)},
        'quy_doi_to': quy_doi_to(dia_ban, f_db),
    }


def cau_hinh_app_tat_ca(root=None, dia_ban=None):
    """Bản cho app: {'phien_ban', 'tao_luc', 'dang_lam' (địa bàn đang chọn của máy), 'dia_ban': [cau_hinh_app]} — mọi địa bàn trong
    data/ (dia_ban = None) hoặc chỉ một địa bàn (máy chủ tiếp nhận chạy cho một địa bàn)."""
    from datetime import datetime
    root = root or globals().get('DATA_ROOT') or PROJECT_ROOT
    ds = [dia_ban] if dia_ban else liet_ke_dia_ban(root)
    return {'phien_ban': CAU_HINH_APP_PHIEN_BAN, 'tao_luc': datetime.now().isoformat(timespec='seconds'),
            'dang_lam': dia_ban or chon_dia_ban(root), 'dia_ban': [cau_hinh_app(d, root) for d in ds]}


def tao_dia_ban(tinh, phuong, root=None, ma_xa='', ma_tinh=None):
    """Tạo cây data/<tinh>/<phuong>/dau_vao/{excel,ho_so_quet,ban_do,bieu_mau_da_ky} (tên được chuẩn hóa) → 'tinh/phuong'.
    Gõ tên có dấu ('Bắc Ninh', 'Cẩm Lý') thì nhớ tên đó (luu_ten_dia_ban) để giao diện hiện — cả khi địa bàn đã có.
    ma_xa (5 chữ số) → ghi dia_ban.json luôn (luu_ma_xa); sai → ValueError trước khi tạo thư mục.
    ma_tinh: mã thư mục của tỉnh đã có (hộp Thêm xã / phường chọn tỉnh trong danh sách — 13/11/2026) — dùng thẳng thay cho chuẩn hóa
    `tinh`, vì tên có dấu của tỉnh có thể đã sửa khác mã (thư mục không đổi tên); `tinh` khi đó chỉ là tên để nhớ."""
    import unicodedata
    co_dau = tuple(' '.join(unicodedata.normalize('NFC', str(x)).split()) for x in (tinh, phuong))
    tinh, phuong = (ma_tinh if ma_tinh else chuan_hoa_ten(tinh)), chuan_hoa_ten(phuong)
    if not tinh or not phuong:
        raise ValueError('Tên tỉnh/phường không được rỗng')
    if str(ma_xa or '').strip() and loi_ma_xa(ma_xa):
        raise ValueError(loi_ma_xa(ma_xa))
    r = Path(root) if root else PROJECT_ROOT
    dd = duong_dan(r, f'{tinh}/{phuong}')
    for ten in THU_MUC_DAU_VAO:
        (dd['INPUT_DIR'] / ten).mkdir(parents=True, exist_ok=True)
    if str(ma_xa or '').strip():
        luu_ma_xa(ma_xa, dd['DIA_BAN_PATH'])
    rd = dd['DIA_BAN_DIR'] / 'README.md'
    if not rd.exists():
        rd.write_text(f'# Địa bàn {tinh}/{phuong}\n\n- `dau_vao/`: Excel TDP, PDF quét (`ho_so_quet/<đơn vị>/<Mã>/`), bản đồ DGN, đơn đã ký — '
                      'thứ duy nhất tự đặt vào.\n- `ban_do/`, `theo_doi/`, `dot/<mã phiên>/`: chương trình sinh ra.\n', encoding='utf-8')
    if co_dau != (tinh, phuong):
        luu_ten_dia_ban(dd['DIA_BAN'], *co_dau, root=r)
    return dd['DIA_BAN']


CAU_HINH_GOI_DIR = 'cau_hinh_dia_ban'      # <gói>/cau_hinh_dia_ban/<tỉnh>/<xã>/{dia_ban.json, thon.json} — dong_goi.py --dia-ban chép vào


def nap_cau_hinh_goi(goi_root=None, data_root=None):
    """Bản đóng gói (12/11/2026, người dùng chốt cấu hình địa bàn "kèm sẵn trong gói" — bản đó không có trang Quản trị địa bàn): chép
    cấu hình địa bàn kèm gói vào data/<tỉnh>/<xã>/ lúc máy chủ giao diện khởi động — tạo dau_vao/{excel, ho_so_quet, ban_do,
    bieu_mau_da_ky} nếu chưa có (máy mới có ngay địa bàn), ghi dia_ban.json / thon.json khi nội dung khác bản của gói, tạo sẵn thư mục
    hồ sơ của từng thôn. Không đụng file nào khác của địa bàn. → [(địa bàn, [file đã ghi])] của mọi địa bàn kèm gói; gói không kèm cấu
    hình → [].
    Từ 16/11/2026 gói có trang Quản trị cho quản trị viên (sửa cấu hình ngay trên máy): mỗi file nhớ băm bản gói đã chép
    (<địa bàn>/.cau_hinh_goi.json) — cùng bản gói thì KHÔNG chép đè chỗ đã sửa trên máy; cài gói có cấu hình khác thì gói thắng như cũ."""
    goc = Path(goi_root or PROJECT_ROOT) / CAU_HINH_GOI_DIR
    out = []
    if not goc.is_dir():
        return out
    r = Path(data_root or globals().get('DATA_ROOT') or PROJECT_ROOT)
    for tinh in sorted(p for p in goc.iterdir() if p.is_dir()):
        for xa in sorted(p for p in tinh.iterdir() if p.is_dir()):
            try:
                dd = duong_dan(r, f'{tinh.name}/{xa.name}')
            except ValueError:
                continue
            for ten in THU_MUC_DAU_VAO:
                (dd['INPUT_DIR'] / ten).mkdir(parents=True, exist_ok=True)
            ghi = []
            tep_nho = dd['DIA_BAN_PATH'].parent / '.cau_hinh_goi.json'
            try:
                da_chep = json.loads(tep_nho.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                da_chep = {}
            nho_moi = dict(da_chep) if isinstance(da_chep, dict) else {}
            for ten, dich in ((DIA_BAN_FILE, dd['DIA_BAN_PATH']), (THON_FILE, dd['THON_PATH'])):
                nguon = xa / ten
                if not nguon.is_file():
                    continue
                moi = nguon.read_bytes()
                bam = hashlib.sha256(moi).hexdigest()
                try:
                    cu = dich.read_bytes()
                except OSError:
                    cu = None
                if cu != moi and not (cu is not None and nho_moi.get(ten) == bam):      # cùng bản gói, máy đã sửa → giữ
                    tam = dich.with_name(f'{dich.name}.{os.getpid()}.tmp')
                    tam.write_bytes(moi)
                    os.replace(tam, dich)
                    ghi.append(ten)
                nho_moi[ten] = bam
            if nho_moi != da_chep:
                tep_nho.write_text(json.dumps(nho_moi, ensure_ascii=False, indent=1), encoding='utf-8')
            for t in doc_thon(dd['THON_PATH']):
                (dd['INPUT_HO_SO'] / t).mkdir(parents=True, exist_ok=True)
            out.append((dd['DIA_BAN'], ghi))
    return out


def cau_khai_dia_ban(muc, cap_xa=''):
    """Mệnh đề chỉ cách khai một mục cấu hình địa bàn, ghép vào câu thông báo — muc: 'thon' (danh sách thôn), 'to' (tờ bản đồ của từng
    thôn), 'thon_cu' (thôn cũ gộp vào từng thôn), 'ma_xa', 'dia_ban' (tạo địa bàn). Bản của quản trị viên → "… ở trang Quản trị"; bản đóng gói không có trang đó
    (12/11/2026: "trang này quản trị viên dùng, đóng gói cho user không bao giờ gửi kèm" — cấu hình địa bàn đi kèm gói) → "nhờ quản trị
    viên … rồi gửi lại bản cài". Giao diện có hàm cùng câu: ui/web/src/api/trang-thai.ts cauKhaiDiaBan."""
    t = chu_thon(cap_xa)                          # cap_xa: cấp của địa bàn ('Phường' → TDP — chu_thon); '' giữ câu cũ
    viec = {'thon': f'khai danh sách {t}', 'to': f'gán tờ bản đồ cho từng {t}', 'thon_cu': f'khai thôn cũ cho từng {t}',
            'ma_xa': 'khai mã xã', 'dia_ban': 'tạo địa bàn'}[muc]
    if not BAN_PHAT_HANH:
        return f'{viec} ở trang Quản trị'
    return 'nhờ quản trị viên gửi bản cài có kèm địa bàn' if muc == 'dia_ban' else f'nhờ quản trị viên {viec} rồi gửi lại bản cài'


def them_tham_so_dia_ban(parser):
    """Thêm --dia-ban vào argparse của script (mặc định: GTDD_DIA_BAN hoặc data/cau_hinh.json)."""
    parser.add_argument('--dia-ban', default=None, metavar='TINH/PHUONG',
                        help='Địa bàn đang làm, ví dụ bac_ninh/viet_yen (mặc định: biến GTDD_DIA_BAN hoặc data/cau_hinh.json)')
    return parser


CAU_KHO_DRIVE_DA_GO = ('Chế độ kho Drive (GTDD) đã gỡ khỏi phần mềm ngày 22/11/2026 mà máy này còn đặt {cho} — chưa chạy gì. Dữ liệu '
                       'vẫn nguyên trên Google Drive của tài khoản kho (thư mục GTDD). Về chế độ máy: {cach} (phần mềm không tự sửa), chép '
                       'dữ liệu địa bàn từ Drive về data/<tỉnh>/<xã>/ rồi chạy lại — docs/kho-drive.md.')


def loi_kho_drive_da_go():
    """Câu báo khi máy còn đặt chế độ kho Drive đã gỡ (biến KHO_BACKEND=drive, hoặc data/cau_hinh.json "kho": "drive" — biến đè
    cau_hinh.json như trước) — data/ trên máy đó thường trống, chạy tiếp là ra kết quả sai mà không ai biết; '' = không đặt.
    Hai bản một trang (CHI_RA_SOAT, CHI_DOI_TEN) xưa nay luôn làm trên máy, biến còn sót cũng bỏ qua."""
    if CHI_RA_SOAT or CHI_DOI_TEN:
        return ''
    v = (os.environ.get(KHO_BACKEND_ENV) or '').strip().lower()
    if v:
        return CAU_KHO_DRIVE_DA_GO.format(cho=f'biến môi trường {KHO_BACKEND_ENV}=drive', cach=f'xóa biến {KHO_BACKEND_ENV}') if v == 'drive' else ''
    import json
    try:
        v = str(json.loads(globals()['CAU_HINH_FILE'].read_text(encoding='utf-8')).get('kho') or '').strip().lower()
    except (OSError, ValueError, AttributeError):
        v = ''
    return CAU_KHO_DRIVE_DA_GO.format(cho='"kho": "drive" trong data/cau_hinh.json', cach='xóa dòng "kho" trong data/cau_hinh.json') if v == 'drive' else ''


def chan_kho_drive_da_go():
    """Script bước chạy trên data/ của máy còn đặt chế độ kho Drive → dừng với câu loi_kho_drive_da_go. Có GTDD_DATA_ROOT (máy thợ, máy
    chủ trung tâm, máy chủ giao diện — đã tự kiểm lúc khởi động): gốc dữ liệu do bên gọi chỉ rõ, không kiểm."""
    if not os.environ.get(DATA_ROOT_ENV) and (loi := loi_kho_drive_da_go()):
        raise SystemExit(f'✗ {loi}')


def ap_dung_dia_ban(args):
    """Gọi đầu main() của script: chọn địa bàn theo --dia-ban / mặc định; chưa có → SystemExit rõ ràng. Trả 'tinh/phuong'.
    Mã phiên (--dot, dest dot / run_id / batch_id) không hợp lệ (loi_ma_phien) → SystemExit '✗ …' trước khi ghi gì."""
    chan_kho_drive_da_go()
    for ten in ('dot', 'run_id', 'batch_id'):
        ma = getattr(args, ten, None)
        if ma is not None and loi_ma_phien(ma):
            raise SystemExit(f'✗ --dot: {loi_ma_phien(ma)}')
    db = getattr(args, 'dia_ban', None) or chon_dia_ban(DATA_ROOT)
    if db:
        dat_dia_ban(db, root=DATA_ROOT, root_mau=MAU_ROOT)
    can_dia_ban()
    return db


DATA_ROOT_ENV = 'GTDD_DATA_ROOT'  # máy thợ / máy chủ trung tâm trỏ gốc data/ vào vùng tạm của việc
DATA_ROOT = Path(os.environ.get(DATA_ROOT_ENV) or PROJECT_ROOT)   # gốc cây data/ đang dùng (test đổi qua dat_dia_ban(root=...))
MAU_ROOT = PROJECT_ROOT           # gốc chứa data/templates (mẫu Word, bảng tra đi theo mã nguồn); data/chuan theo DATA_ROOT
globals().update(duong_dan(DATA_ROOT, chon_dia_ban(DATA_ROOT), root_mau=MAU_ROOT))
# Hằng số có sẵn sau dòng trên (xem khóa trong duong_dan): DATA_DIR, CAU_HINH_FILE, TEMPLATES_*, LAND_CODES_JSON, WORD_*,
# EXCEL_OCR_TEMPLATE, CHUAN_DIR, BO_CHUAN_JSON, HE_THONG_*, và theo địa bàn (None khi chưa chọn): DIA_BAN, DIA_BAN_DIR,
# INPUT_DIR, INPUT_EXCEL, INPUT_HO_SO, INPUT_BAN_DO, INPUT_BIEU_MAU_DA_KY, BAN_DO_DIR, BAN_DO_BO, BAN_DO_BACKUP, BAN_DO_NHAT_KY,
# THEO_DOI_DIR, THEO_DOI_PATH, THEO_DOI_BACKUP, DOT_DIR, BAO_CAO_NGAY_DIR, BAO_CAO_NGAY_PATH, THON_PATH, BAO_CAO_OCR_DIR, TIEP_NHAN_DIR, NHAP_DON_DIR. Thư mục của một bộ bản đồ: thu_muc_bo_ban_do(ma_bo).
# Thư mục của một đợt: thu_muc_dot(ma_dot).

# Bản đồ địa chính (trang Bản đồ, scripts/xuat_ban_do.py). DGN gCadas/Famis: tọa độ VN-2000 múi 3°, kinh tuyến trục theo tỉnh
# (Bắc Giang 107°00' — Thông tư 973/2001/TT-TCĐC); đổi tỉnh thì sửa số này. Khung WGS84 để phát hiện sai kinh tuyến trục.
VN2000_KINH_TUYEN_TRUC = 107.0
BAN_DO_KHUNG_WGS84 = (105.8, 21.1, 107.2, 21.65)      # (lon_min, lat_min, lon_max, lat_max) tỉnh Bắc Giang (cũ)
BAN_DO_PHIEN_MS = 1                                   # số phiên MicroStation ngầm đọc .dgn cùng lúc (giai đoạn 1 của xuat_ban_do.py). V8i ở máy này là COM
                                                      # đơn thể hiện (DispatchEx thứ hai bám vào cửa sổ đang chạy) nên >1 chỉ có tác dụng khi máy mở được nhiều ustation.exe;
                                                      # bám vào MicroStation đang chạy (người dùng / lượt khác) thì phiên từ chối (doc_dgn.MicroStationAlreadyOpen)
BAN_DO_LEVEL_RANH = None                              # tên level ranh thửa trong DGN; None = tự chọn (xuat_ban_do.xu_ly, cac-buoc.md mục 10)

# Nghiệp vụ
# Cột B (mã ĐVHC cấp xã) không còn ghi cứng: ocr/dia_chi.py tra theo phường sau sáp nhập từ DIA_CHI_2_CAP_XLSX (23/10/2026)
TU_KHOA_UBND = 'UBND'            # Chỉ dùng từ khóa này trong cột "Thông tin chủ"
DIA_DANH_KY = 'Việt Yên'         # Địa danh dòng ký ({{DIA_DANH}} của ba mẫu Word) — chốt với người dùng 21/10/2026, khi chỉ có Việt Yên;
                                 # từ 10/11/2026 chỉ dùng khi chưa chọn địa bàn (don_word.dia_danh_mac_dinh: tên có dấu của xã)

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
# llm_ocr.transcribe phải ghi loai_anh= (test_llm_duoc_gui buộc); loại không có trong LLM_DUOC_GUI (hay không ghi) thì không gửi, trả
# (None, lý do) và ghi cảnh báo logger 'llm_ocr'; Bước 4 kiểm trước cho cả file (extract.read_pdf): trang ghi status 'chan', không phải
# "chưa OCR" — OCR mới không gửi lại. Mặc định cho phép đủ bốn loại như trước. Thẻ CCCD đi hai đường: file GT (`gt`) và thẻ kèm trong hồ
# sơ đơn ĐKĐĐ (`don` — chưa biết loại trang trước khi đọc): muốn chặn ảnh CCCD thì bớt cả `gt` lẫn `don`. Bản Rust: hằng cùng tên ở
# rust/crates/llm_ocr lấy lúc dựng — đổi danh sách thì sửa cả hằng đó, dựng lại banin và cập nhật máy thợ (test so khớp).
LLM_LOAI_ANH = {
    'gcn': 'ảnh GCN — cả trang (đọc trang, hỏi hướng 600 px, đọc lại dòng ngày ký / số vào sổ, hộp ô) hay phần cắt (dải dòng viết tay, '
           'dòng mã sê-ri ở Đổi tên theo mã GCN)',
    'gt': 'ảnh cả trang thẻ CCCD / giấy tờ tùy thân (file GT) — đọc trang, hỏi hướng, hộp ô',
    'don': 'ảnh cả trang hồ sơ đơn ĐKĐĐ (Bước 4 loại ddk: trang đơn và thẻ kèm, chưa biết loại trang trước khi đọc)',
    'phieu_ke_thua': 'ảnh Phiếu kê thửa (trang Nhập đơn) — dòng cắt hai ô Tờ + Thửa, hay cả trang khi không cắt được',
}
LLM_DUOC_GUI = ('gcn', 'gt', 'don', 'phieu_ke_thua')   # bớt một loại = ảnh loại đó không còn ra ngoài (trang 'chan', nhập tay từ ảnh)
LLM_MAX_SIDE = 2000                                  # cạnh dài tối đa (px) của ảnh gửi đi
LLM_MAX_SIDE_GT = 1400                               # file GT (thẻ CCCD) của Bước 4: cạnh dài ảnh gửi đi; 0 = LLM_MAX_SIDE. Đo trên hồ sơ
                                                     # thật 28/11/2026 (docs/cac-buoc.md mục 5): số CCCD / họ tên / ngày sinh không giảm,
                                                     # token ảnh trang GT còn ~một nửa; GCN giữ 2000 (1400 chưa chắc cho số phát hành, vào sổ)
LLM_MAX_SIDE_GCN = 0                                 # file GCN của Bước 4: cạnh dài ảnh gửi đi; 0 = LLM_MAX_SIDE. Đo 28/11/2026 (cac-buoc.md
                                                     # mục 5): 1400 bớt 24 % token vào trang GCN nhưng ngày cấp D giảm thật → giữ 0
LLM_QR_THE = False                                   # file GT của Bước 4: trang có đúng một mã QR CCCD 7 trường đọc được trên máy (zxing-cpp)
                                                     # thì lấy thẻ từ mã, không gửi model (extract.page_card_qr). Đo 28/11/2026: bớt ~32 %
                                                     # lời gọi trang GT nhưng mất 2 / 1.705 người (thẻ không mã cùng trang) → tắt sẵn
                                                     # (bản Rust: hằng cùng tên ở rust/crates/banin/src/buoc_4/trang.rs)
# Giảm chi phí model OCR — PC-8 bước hai (29/11/2026). Cả ba TẮT sẵn: (a), (c) đo trên hồ sơ thật 01/12/2026 chưa đạt,
# (b) chưa đo (chưa có model nhỏ cùng nhà cung cấp); số đo, số ước tính, cách bật:
# docs/cac-buoc.md mục 5 "Nhớ đệm câu lệnh, model nhỏ, dải cắt". Bản Rust `banin buoc-4`: hằng cùng tên trong trang.rs.
LLM_NHO_DEM_PROMPT = False                           # (a) câu lệnh cố định gửi thành tin system đặt đầu yêu cầu (Gemini: systemInstruction),
                                                     # tin người dùng chỉ còn ảnh: 9router gắn nhớ đệm (cache_control 1 giờ) vào khối system
                                                     # cuối khi chuyển sang Claude, OpenAI tự nhớ đệm phần đầu ≥ 1.024 token — mọi lời gọi
                                                     # llm_ocr.transcribe (đọc trang, hỏi hướng, đọc lại viết tay, hộp ô, Phiếu kê thửa…)
LLM_MODEL_NHO = ''                                   # (b) tên model / combo nhỏ trong 9router (chỉ nhà cung cấp kind openai) cho việc dễ;
                                                     # '' = tắt. Câu hỏi hướng trang: chỉ khi khung RapidOCR cho hướng dòng chữ và góc model
                                                     # nhỏ cùng hướng đó (extract.recognize_small_corner), không thì model chính; trang GT của Bước 4:
                                                     # văn bản không đạt extract.certain_card (số 12 chữ số tự kiểm: MRZ / giới tính + năm sinh)
                                                     # → model chính đọc lại
LLM_CAT_VUNG_VIET_TAY = False                        # (c) lượt đọc lại dòng viết tay chỉ gửi các dải cắt quanh dòng ngày ký / số vào sổ do
                                                     # RapidOCR tìm (extract.handwriting_band); không tìm thấy đủ / không có RapidOCR / kết quả
                                                     # thiếu dòng (extract.full_crop_band) → cả trang
LLM_PAGE_WORKERS = 4                                # số trang của một file gửi LLM cùng lúc (× --workers = số yêu cầu đồng thời)
LLM_AUTO_ROTATE = True                               # dò hướng trang và xoay thẳng trước khi gửi LLM: trang quét xoay ngang là chỗ
                                                     # model bịa tên/ngày/số nhiều nhất (22/10/2026)
ROTATE_DETECT = 'llm'                                # cách dò hướng: 'llm' = hỏi model bằng ảnh nhỏ 600 px (+1 gọi nhỏ/trang, ~6 s, chạy
                                                     # song song); 'tesseract' = đếm từ chắc ở 4 hướng (chỉ khi TESSERACT_ENABLED); 'off'
LLM_TIMEOUT = 75                                     # giây chờ một yêu cầu; hết giờ/lỗi mạng chỉ thử lại MỘT lần với ảnh nhỏ hơn rồi bỏ
LLM_RETRY_MAX_SIDE = 1400                            # cạnh dài ảnh ở lần thử lại sau khi hết giờ
LLM_DOC_LAI_VIET_TAY = True                          # trang GCN: gọi thêm một lượt chỉ chép dòng ngày ký + số vào sổ (chữ viết tay),
                                                     # khác lượt đọc cả trang thì lấy lượt này, tô vàng và ghi chú đối chiếu ảnh
# RapidOCR (tọa độ ô, đọc mã GCN — ocr/toa_do.py). 10/11/2026: Bước 4 --workers 16 dựng 16 RapidOCR × 8 luồng onnxruntime → CPU 95 %,
# GPU NVIDIA bỏ không; người dùng: "chạy bằng cả GPU, không để nhiều luồng tới mức full CPU".
RAPIDOCR_GPU = True                  # có gói onnxruntime-directml (card bất kỳ) / onnxruntime-gpu (NVIDIA) thì chạy GPU; không thì CPU; False = luôn CPU
RAPIDOCR_LUONG_CPU = 0               # tổng số luồng CPU mọi RapidOCR của một lượt được dùng; 0 = nửa số luồng CPU của máy (16 → 8)
RAPIDOCR_GPU_TIEN_TRINH = 2          # số tiến trình cùng đọc trên GPU khi đọc song song (--toa-do; mức sàn của trang Đổi tên): mỗi tiến trình 1,2–1,5 GB bộ nhớ card
DOI_TEN_GPU_TIEN_TRINH = 4           # trang Đổi tên theo mã GCN: trần số tiến trình cùng đọc trên GPU — số thật tính theo bộ nhớ card của từng máy
                                     # (doi_ten_gcn.tran_gpu: card 8 GB → 4, 6 GB → 3, nhỏ hơn / card tích hợp / không đọc được → RAPIDOCR_GPU_TIEN_TRINH);
                                     # đầy bộ nhớ card thì đọc chậm hẳn (đo 13/11/2026)
TIEN_XU_LY_ANH_MA = ''               # đọc mã bìa (goi_y_ma.doc_ma — Tiếp nhận, Đổi tên theo mã GCN bản Python): lượt thường chưa chắc → đọc thêm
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
# chương trình khác giữ thì thư mục nằm lại → don_thu_muc_tam_sot dọn (12/11/2026).
TAM_TIEN_TO = ('gtdd_anh_', 'gtdd_don_')
TAM_SOT_GIAY = 3600                     # cũ hơn từng này giây là sót (không lượt nào còn ghi) — cùng mốc với DXF tạm của đọc bản đồ


def don_thu_muc_tam_sot(thu_muc=None, giay=TAM_SOT_GIAY):
    """Xóa các THƯ MỤC tên bắt đầu bằng TAM_TIEN_TO nằm ngay trong thư mục tạm hệ thống (thu_muc: thư mục khác khi test) mà giờ sửa
    cũ hơn `giay` giây → số thư mục đã xóa. Chỉ đúng tiền tố của dự án: file, liên kết và thư mục tên khác không đụng; thư mục đang
    bị giữ thì bỏ qua, lần sau dọn tiếp. Gọi lúc khởi động máy chủ giao diện và lúc bắt đầu Bước 4."""
    import shutil
    import tempfile
    import time
    han = time.time() - giay
    da_xoa = 0
    try:
        ds = [p for p in Path(thu_muc or tempfile.gettempdir()).iterdir() if p.name.startswith(TAM_TIEN_TO)]
    except OSError:
        return 0
    for p in ds:
        try:
            if p.is_symlink() or not p.is_dir() or p.stat().st_mtime >= han:
                continue
        except OSError:
            continue
        shutil.rmtree(p, ignore_errors=True)
        da_xoa += not p.exists()
    return da_xoa

# Ảnh hồ sơ / CCCD điện thoại gửi (scripts/may_chu — dùng chung với máy chủ trung tâm và trang Nhập đơn; máy chủ tiếp nhận 8510 trên máy
# đã bỏ 16/11/2026).
MAY_CHU_ANH_TOI_DA = 30 * 1024 ** 2     # một ảnh tải lên tối đa 30 MB
MAY_CHU_DIEM_ANH_TOI_DA = 60_000_000    # ảnh khai (rộng × cao) quá 60 triệu điểm thì từ chối trước khi giải mã — điện thoại chụp tối đa ~50 triệu
MAY_CHU_CANH_ANH = 2500                 # ảnh lưu lại thu về cạnh dài ≤ 2500 px (Bước 4 đưa về LLM_MAX_SIDE, RapidOCR 1400)
MAY_CHU_CAT_GIAY = False                # cắt trang GCN theo tờ giấy lúc nhận (may_chu/cat_giay.py, ảnh gốc giữ "GCN <n>.goc.jpg") — tắt tới khi đo đủ ảnh thật
MAY_CHU_LAM_RO_PDF = False              # làm rõ màu ảnh lúc ghép PDF khi chuyển hồ sơ (may_chu/lam_ro.py; ảnh trong vùng chờ không đổi) — tắt tới khi đo đủ


KHO_BACKEND_ENV = 'KHO_BACKEND'                   # chế độ kho Drive gỡ 22/11/2026: 'drive' → loi_kho_drive_da_go; 'local' = như không đặt
# Bản đóng gói phát cho người dùng (dong_goi/dong_goi.py ghi PHIEN_BAN.txt ở gốc; 28/10/2026). Đóng gói gỡ 24/11/2026 (docs/dong-goi.md, đã xoá 17/12/2026):
# không còn gì ghi PHIEN_BAN.txt nên ở mã nguồn các cờ dưới đây luôn False. Còn giữ vì mã (cau_khai_dia_ban, loi_kho_drive_da_go,
# ui/core/commands.py), test và bản Rust (rust/crates/cau_hinh) còn đọc, trung_tam/goi_ma.py dùng cùng các dòng dấu — gỡ thì gỡ cả hai bản.
# Các chú thích dưới tả gói lúc còn dựng.
BAN_PHAT_HANH = (PROJECT_ROOT / 'PHIEN_BAN.txt').is_file()
# Bản chỉ Rà soát OCR (dong_goi --chi-ra-soat, 01/11/2026): PHIEN_BAN.txt có thêm dòng DAU_CHI_RA_SOAT — app chỉ có trang Rà soát OCR,
# không đăng nhập Google
DAU_CHI_RA_SOAT = 'Bản: chỉ Rà soát OCR'
CHI_RA_SOAT = BAN_PHAT_HANH and DAU_CHI_RA_SOAT in (PROJECT_ROOT / 'PHIEN_BAN.txt').read_text(encoding='utf-8')
# Bản chỉ Đổi tên theo mã GCN (dong_goi --chi-doi-ten, 10/11/2026 — người dùng: "đóng gói riêng chỉ phần doi_ten_gcn"): PHIEN_BAN.txt
# có dòng DAU_CHI_DOI_TEN — app chỉ có trang Đổi tên theo mã GCN (làm trên thư mục bất kỳ của máy, không cần địa bàn),
# không đăng nhập Google, không máy chủ tiếp nhận
DAU_CHI_DOI_TEN = 'Bản: chỉ Đổi tên theo mã GCN'
CHI_DOI_TEN = BAN_PHAT_HANH and DAU_CHI_DOI_TEN in (PROJECT_ROOT / 'PHIEN_BAN.txt').read_text(encoding='utf-8')
# Bản không chạy OCR (dong_goi --khong-ocr, 11/11/2026 — người dùng: "đóng gói 1 version có đủ, trừ doi_ten_gcn và Bước 4 — OCR hồ sơ
# quét. Nhất định có bước 5"): PHIEN_BAN.txt có dòng DAU_KHONG_OCR — như bản đầy đủ nhưng không có trang Đổi tên theo mã GCN, trang
# Chạy bước OCR chỉ còn Bước 5, trang Tiếp nhận chuyển hồ sơ vào thư mục quét mà không chạy Bước 4
DAU_KHONG_OCR = 'Bản: không chạy OCR'
# Gói mặc định từ 16/11/2026 (người dùng: "giờ đóng gói thì đóng gói full trừ ocr thôi"): đủ mọi trang / bước nhưng KHÔNG kèm thư viện
# OCR (RapidOCR, onnxruntime) — OCR (Bước 4, Đổi tên theo mã GCN) chạy ở máy thợ của máy chủ trung tâm. PHIEN_BAN.txt có dòng
# DAU_KHONG_KEM_OCR (không phải dòng loại gói: gói vẫn loại BaNin) → KHONG_OCR như bản --khong-ocr cũ; trang Đổi tên theo mã GCN vẫn
# có nhưng chỉ làm ở máy chủ trung tâm
DAU_KHONG_KEM_OCR = 'OCR: không kèm trên máy'
KHONG_KEM_OCR = BAN_PHAT_HANH and DAU_KHONG_KEM_OCR in (PROJECT_ROOT / 'PHIEN_BAN.txt').read_text(encoding='utf-8')
KHONG_OCR = BAN_PHAT_HANH and DAU_KHONG_OCR in (PROJECT_ROOT / 'PHIEN_BAN.txt').read_text(encoding='utf-8') or KHONG_KEM_OCR
# Tài khoản kho: Gmail sở hữu dữ liệu trên Google Drive (kho tệp, Sheet, sao lưu của máy chủ trung tâm). Máy quản trị đăng nhập nó bằng
# scripts/kho_dang_nhap.py --kho; trung_tam/trien_khai/dang_nhap_drive.py so Gmail vừa chọn với token này trước khi cấp cho máy chủ. Gmail
# không phải bí mật nên ghi thẳng ở đây; biến môi trường đè được.
KHO_EMAIL_ENV = 'GTDD_KHO_EMAIL'                  # biến đè KHO_EMAIL_MAC_DINH
KHO_EMAIL_MAC_DINH = 'quythaibacninh@gmail.com'               # tài khoản kho (người dùng cấp 26/10/2026, gói 5 TB): chủ mọi file
KHO_CLIENT_FILE = PROJECT_ROOT / '.secrets' / 'google_client.json'     # OAuth client loại Desktop (chỉ máy quản trị)
KHO_TOKEN_FILE = PROJECT_ROOT / '.secrets' / 'google_token_kho.dpapi'  # token tài khoản kho (DPAPI), chỉ máy quản trị


def kho_email():
    """Gmail tài khoản kho: biến GTDD_KHO_EMAIL > KHO_EMAIL_MAC_DINH."""
    return (os.environ.get(KHO_EMAIL_ENV) or KHO_EMAIL_MAC_DINH or '').strip()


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
