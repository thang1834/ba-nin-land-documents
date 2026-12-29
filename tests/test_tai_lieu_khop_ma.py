"""Tài liệu ↔ mã ↔ giao diện: kiểm tự động những chỗ tài liệu hay lệch khỏi code (CLAUDE.md: "sửa code thì cập nhật tài liệu cùng
lần"). Rà soát dự án 29/10/2026, cụm C3 (soạn từ test của hunter T10b, chỉnh theo mã và tài liệu sau các cụm C1, C2, C4, C5, C6).

Năm lớp:
  (1) cờ argparse của từng script ↔ tài liệu (README, HUONG_DAN_SU_DUNG.md, docs/*.md), hai chiều;
  (2) nhãn nút / ô / khối mà HUONG_DAN mục 2b và docs/giao-dien.md nêu ↔ nhãn thật của giao diện (Vue ui/web/src, chuỗi trong ui/);
  (3) số test README ↔ `pytest --collect-only`; số test của từng file nêu trong docs; số test cũ ghi rõ là lúc đó;
  (4) Hướng dẫn chi tiết (ui/core/huong_dan.py MUC) ↔ HUONG_DAN: tiêu đề mục tương ứng, tham chiếu "Hướng dẫn chi tiết mục N",
      đánh số bước theo giao diện (không có "Bước 6" — người dùng chốt 29/10/2026), số liệu (thời gian OCR, số ô form), câu V/W;
  (5) phím tắt + màu trạng thái trang Bản đồ ↔ HUONG_DAN và docs/giao-dien.md; --help / docstring của script không hứa
      "Tesseract dự phòng" (Tesseract tắt 22/10/2026).
Thêm vài chỗ đã lệch một lần (cây mã docs/kien-truc.md, chữ "đọc" bản đồ, chú thích .gitignore, nút Xóa tờ không rõ nguồn và ô
So với bộ của trang Bản đồ).

Mọi ngoại lệ nằm trong allowlist có ghi lý do. Chỉ đọc file nguồn (AST / regex, không chạy giao diện); riêng (3) chạy
`pytest --collect-only` ở tiến trình con (khoảng 6 giây). Không đọc dữ liệu thật (data/<địa bàn>/), không cần mạng.
"""

import ast
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif((ROOT / 'PHIEN_BAN.txt').is_file() or not (ROOT / 'docs').is_dir(),
                                reason='bản đóng gói không có mã nguồn và docs/')

TAI_LIEU = [ROOT / 'README.md'] + sorted((ROOT / 'docs').glob('*.md'))      # docs/ có cả HUONG_DAN_SU_DUNG.md (08/11/2026)
HD = ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md'
GD = ROOT / 'docs' / 'giao-dien.md'


def _doc(p):
    return unicodedata.normalize('NFC', p.read_text(encoding='utf-8'))


def _rel(p):
    return p.relative_to(ROOT).as_posix()


def _py_ui():
    """Mọi file .py của ui/ — bỏ ui/web/node_modules (gói npm như flatted của ESLint kèm file .py của chính nó)."""
    return sorted(f for f in (ROOT / 'ui').rglob('*.py') if 'node_modules' not in f.parts)


def _huong_dan():
    sys.path.insert(0, str(ROOT / 'ui'))
    from core import huong_dan
    return huong_dan


# ===========================================================================================================================
# (1) cờ argparse ↔ tài liệu
# ===========================================================================================================================

def _co_argparse():
    """{script: [(dòng, (cờ, alias…))]} từ mọi add_argument('--…') trong scripts/*.py, trung_tam/*.py (máy chủ trung tâm, 14/11/2026),
    trung_tam/trien_khai/*.py (dựng máy chủ thật, 15/11/2026). dong_goi/dong_goi.py gỡ 24/11/2026."""
    out = {}
    for f in sorted(list((ROOT / 'scripts').glob('*.py')) + list((ROOT / 'trung_tam').glob('*.py')) + list((ROOT / 'trung_tam' / 'trien_khai').glob('*.py'))):
        for n in ast.walk(ast.parse(f.read_text(encoding='utf-8'))):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'add_argument':
                co = tuple(a.value for a in n.args if isinstance(a, ast.Constant) and isinstance(a.value, str)
                           and a.value.startswith('--'))
                if co:
                    out.setdefault(f.name, []).append((n.lineno, co))
    return out


def _muc(text):
    """Cắt Markdown theo tiêu đề '#' / '##' (mục lớn; '###' vẫn thuộc mục cha) → [(dòng đầu, nội dung)]."""
    out, dau, buf = [], 1, []
    for i, line in enumerate(text.splitlines(), 1):
        if re.match(r'#{1,2} ', line) and buf:
            out.append((dau, '\n'.join(buf)))
            dau, buf = i, []
        buf.append(line)
    out.append((dau, '\n'.join(buf)))
    return out


def _co_trong(text):
    # `--gtdd-*` là biến CSS token giao diện (docs/giao-dien.md), không phải cờ argparse —
    # loại theo tiền tố để token mới không phải thêm allowlist từng tên.
    return {c for c in re.findall(r'(?<![\w-])--[a-z][a-z0-9-]*', text) if not c.startswith('--gtdd-')}


# Cờ dùng chung mọi script, tả một lần — không bắt nhắc lại ở từng mục script
CO_CHUNG = {'--dia-ban': 'config.them_tham_so_dia_ban thêm cho mọi script; tả chung ở docs/kien-truc.md mục 3'}
# File có add_argument nhưng không phải bước người vận hành chạy tay
SCRIPT_BO_QUA = {'config.py': 'không phải script (chỉ có hàm them_tham_so_dia_ban)'}


def test_co_argparse_cua_tung_script_co_trong_tai_lieu():
    """Mỗi add_argument (một cờ hoặc nhóm alias) phải được nêu trong ít nhất một mục tài liệu (#/## …) có nhắc tên script đó.
    Đỏ trước rà soát C3: --tracker (Bước 2, 3), --out-dir của Bước 3, --root (tinh_trang, chuyen_cau_truc_du_lieu), --khong-tinh-lai
    (bao_cao_ngay), --gui-thu (kho_chia_se), --out (xuat_ban_do) — T10-201."""
    muc = [m for p in TAI_LIEU for _, m in _muc(_doc(p))]
    thieu = []
    for script, ds in _co_argparse().items():
        if script in SCRIPT_BO_QUA:
            continue
        pham_vi = set()
        for m in muc:
            if Path(script).stem in m:              # tên file hoặc tên module (chuyen_cau_truc_du_lieu.chuyen_bo_ban_do_phang)
                pham_vi |= _co_trong(m)
        for dong, co in ds:
            if set(co) & set(CO_CHUNG) or set(co) & pham_vi:
                continue
            noi = 'trung_tam' if (ROOT / 'trung_tam' / script).is_file() else 'scripts'
            thieu.append(f'{noi}/{script}:{dong} {"/".join(co)}')
    assert not thieu, 'Cờ dòng lệnh chưa có trong tài liệu của script đó:\n  ' + '\n  '.join(thieu)


# Chuỗi '--x' trong tài liệu không phải cờ argparse của dự án
CO_TAI_LIEU_KHONG_PHAI_ARGPARSE = {
    '--help': 'cờ có sẵn của argparse',
    '--khong-ocr': 'cờ dong_goi.py đã bỏ 16/11/2026 (gói mặc định không kèm OCR) — tài liệu nhắc để nói về gói loại BaNin_KhongOCR cũ',
    '--che-do': 'cờ dong_goi.py đã bỏ 22/11/2026 cùng chế độ kho Drive — docs/dong-goi.md, bảng mốc docs/bao-tri.md còn nhắc',
    '--tham-gia': 'cờ đã bỏ (29/10/2026) — bảng mốc docs/bao-tri.md còn nhắc',
    '--chi-doi-ten': 'cờ dong_goi.py — đóng gói gỡ 24/11/2026; bảng mốc docs/bao-tri.md còn nhắc',
    '--chi-ra-soat': 'cờ dong_goi.py — đóng gói gỡ 24/11/2026; bảng mốc docs/bao-tri.md còn nhắc',
    '--gui-thu': 'cờ của kho_chia_se.py, gỡ 22/11/2026 — bảng mốc docs/bao-tri.md còn nhắc',
    '--trang-thai': 'xuat_ban_do_ngam.py đọc sys.argv tay (không argparse); kho_dang_nhap có --trang-thai thật',
    '--dung': 'xuat_ban_do_ngam.py đọc sys.argv tay (không argparse)',
    '--ngay': 'docs/cac-buoc.md nói rõ bao_cao_ngay KHÔNG có --ngay',
    '--tao-chuan-tu-': 'viết tắt --tao-chuan-tu-{ra-soat,dot} trong docs',
    '--upgrade': 'tham số của pip (pip install --upgrade …) trong HUONG_DAN / loi-thuong-gap',
    '--ignore-scripts': 'tham số của npm ci (không chạy script cài đặt, BM-3/PR #1113) trong docs/bang-viec.md',
    '--release': 'cờ của cargo (cargo build --release …) trong docs/may-chu-trung-tam.md',
    '--force-reinstall': 'tham số của pip (cài lại opencv-python-headless khi mất thư mục cv2) trong cai-dat / loi-thuong-gap',
    '--no-deps': 'tham số của pip (cài lại opencv-python-headless khi mất thư mục cv2) trong cai-dat / loi-thuong-gap',
    '--basetemp': 'tham số của pytest trong docs/bao-tri.md',
    '--collect-only': 'tham số của pytest (docs/bao-tri.md: cách test này đếm số test)',
    '--durations': 'tham số của pytest (docs/bao-tri.md mục 3: lượt nhanh in các ca lâu nhất)',
    '--dist': 'tham số của pytest-xdist (docs/bao-tri.md mục 3b: mỗi shard -n 2 --dist loadgroup, #1671)',
    '--ref': 'tham số của gh workflow run (docs/bao-tri.md mục 3b: chạy arm64.yml trên main, cả ở kho phụ)',
    '--autogenerate': 'tham số của alembic revision (docs/may-chu-trung-tam.md mục 6: sinh migration từ trung_tam/mo_hinh.py)',
    '--rs-cao': 'biến CSS chiều cao khung ảnh / form trang Rà soát OCR (docs/giao-dien.md), không phải cờ dòng lệnh',
    '--rs-trai': 'biến CSS độ rộng cột form trang Rà soát OCR (khe kéo, docs/giao-dien.md), không phải cờ dòng lệnh',
    '--tn-ngay': 'biến CSS độ rộng cột Theo ngày trang Tiếp nhận hồ sơ (khe kéo, docs/giao-dien.md), không phải cờ dòng lệnh',
    '--tn-giua': 'biến CSS độ rộng cột hồ sơ trang Tiếp nhận hồ sơ (khe kéo, docs/giao-dien.md), không phải cờ dòng lệnh',
    '--no-sandbox': 'tham số Chromium in PDF đã bỏ 28/12/2026 (#1033 bảo mật chặt) — CHANGELOG/docs còn nhắc để nói đã bỏ, không phải cờ argparse',
    '--print-to-pdf': 'tham số Edge / Chrome không giao diện tạo PDF của trang Nhập đơn (don_dang_ky.pdf_from_html, 10/11/2026)',
    '--python': 'tham số của banin-may-chu (Rust, docs/may-chu-trung-tam.md mục 10) và tests/may_chu_trung_tam/so_cua.py',
    '--bat-python': 'tham số của banin-may-chu (Rust, chỉ để thử — docs/may-chu-trung-tam.md mục 7)',
    '--db': 'cờ của nhị phân Rust banin-csdl (len/xem/danh-dau — rust/crates/csdl/src/main.rs), không phải argparse Python; docs/bang-viec.md mục 4 nhắc khi kể lượt đưa lên tự lùi (mã 41)',
    '--ma-ghep': 'tham số của gói cài banin-cai (Rust, không có bản Python — rust/crates/tho/src/cai.rs, docs/may-chu-trung-tam.md mục 5n)',
    '--khong-tu-chay': 'tham số của gói cài banin-cai (Rust — rust/crates/tho/src/cai.rs)',
    '--giu-khoa': 'tham số của gói cài banin-cai (Rust — rust/crates/tho/src/cai.rs)',
    '--in-khoa': 'tham số của gói cài banin-cai (Rust — rust/crates/tho/src/cai.rs; cùng tên với cờ của dang-ky ở #791)',
    '--nd-cao': 'biến CSS chiều cao hai khung trang Nhập đơn đăng ký (docs/giao-dien.md), không phải cờ dòng lệnh',
    '--nd-trai': 'biến CSS độ rộng khung đầu trang Nhập đơn đăng ký (khe kéo, docs/giao-dien.md), không phải cờ dòng lệnh',
    '--now': 'tham số của systemctl enable/disable --now (docs/quan-tri-may-chu.md mục kho tệp: tắt/bật timer kho Drive)',
    '--no-pager': 'tham số của journalctl (docs/kt1-so-rust.md: xuất nhật ký cửa banin-cua ra cua.log)',
    '--role': 'tham số của pg_restore (pg_restore --role banin, docs/quan-tri-may-chu.md mục 3: khôi phục CSDL)',
}


def test_co_tai_lieu_neu_deu_ton_tai_trong_argparse():
    """Chiều ngược: mọi '--x' tài liệu nêu phải là cờ argparse thật (hoặc nằm trong allowlist có lý do) — bỏ cờ thì xóa luôn chỗ
    tài liệu nhắc tới nó (CLAUDE.md)."""
    co_that = {c for ds in _co_argparse().values() for _, co in ds for c in co}
    la = []
    for p in TAI_LIEU:
        for i, line in enumerate(_doc(p).splitlines(), 1):
            for c in _co_trong(line):
                if c not in co_that and c not in CO_TAI_LIEU_KHONG_PHAI_ARGPARSE:
                    la.append(f'{_rel(p)}:{i} {c}')
    assert not la, 'Tài liệu nêu cờ không có trong argparse:\n  ' + '\n  '.join(la)


# ===========================================================================================================================
# (2) nhãn giao diện mà tài liệu nêu ↔ nhãn thật trong ui/
# ===========================================================================================================================

HAM_NHAN = {'button', 'form_submit_button', 'link_button', 'download_button', 'selectbox', 'checkbox', 'radio', 'toggle',
            'expander', 'popover', 'text_input', 'number_input', 'multiselect', 'file_uploader', 'slider', 'text_area',
            'date_input', 'segmented_control', 'pills', 'page_link', 'Page', 'tabs', 'subheader', 'header', 'title', 'dialog',
            'markdown', 'caption', 'color_picker',
            'success', 'warning', 'info', 'error', 'toast'}      # khối báo (thanh bên "Đọc bản đồ xong: …")


def _chuan_nhan(s):
    s = unicodedata.normalize('NFC', s).replace('\xa0', ' ').replace('**', '')
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'^:material/\w+:\s*', '', s)                    # biểu tượng Material đầu nhãn (tab Bản đồ ':material/edit: Quy chủ')
    return re.sub(r'^[^\w(«»＋?/\x00]+', '', s).strip()      # bỏ biểu tượng đầu nhãn (▶ ⬇ ⬆ ↻ 📂 ☁ ⛶ ■ ⏹ …)


def _bien_the(n):
    """Mọi chuỗi một biểu thức nhãn có thể cho ra; '\\x00' = phần tính lúc chạy."""
    if isinstance(n, ast.Constant) and isinstance(n.value, str):
        return [n.value]
    if isinstance(n, ast.IfExp):
        return _bien_the(n.body) + _bien_the(n.orelse)
    if isinstance(n, ast.JoinedStr):
        out = ['']
        for v in n.values:
            con = [v.value] if isinstance(v, ast.Constant) else (_bien_the(v.value) or ['\x00'])
            out = [o + c for o in out for c in con][:16]
        return out
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
        return [a + b for a in (_bien_the(n.left) or ['\x00']) for b in (_bien_the(n.right) or ['\x00'])][:16]
    return []


def _nhan_ui():
    nhan = set()
    for f in _py_ui():
        t = ast.parse(f.read_text(encoding='utf-8'))
        manh_fstring = {id(v) for j in ast.walk(t) if isinstance(j, ast.JoinedStr) for v in j.values}
        for n in ast.walk(t):
            if isinstance(n, ast.Call) and getattr(n.func, 'attr', getattr(n.func, 'id', None)) in HAM_NHAN:
                for a in list(n.args[:2]) + [k.value for k in n.keywords if k.arg in ('label', 'title')]:
                    nhan.update(_chuan_nhan(s) for s in _bien_the(a))
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in manh_fstring:
                v = n.value
                if len(v) <= 60 and '\n' not in v:            # nhãn đặt qua biến (NHAN_DOC = 'Đọc bản đồ', bảng nút…)
                    nhan.add(_chuan_nhan(v))
                for m in re.finditer(r'>([^<>{}\n]{1,60})<', v):                                        # nút HTML/JS
                    nhan.add(_chuan_nhan(m.group(1)))
                for m in re.finditer(r'(?:title|aria-label|placeholder)\s*[=:]\s*["\']([^"\']{1,80})["\']', v):
                    nhan.add(_chuan_nhan(m.group(1)))
    # giao diện mới (ui/web/src, Vue — docs/chuyen-giao-dien/quy-uoc.md): chữ giữa thẻ, thuộc tính chữ, chuỗi ngắn trong script
    from quet_nhan_vue import nhan_vue
    nhan |= {_chuan_nhan(s) for s in nhan_vue(ROOT)}
    # nhãn dựng lúc chạy từ bảng: thanh bước f'{biểu tượng} {số} · {STAGE_LABELS}' (chay_buoc.py), ô form Rà soát f'{chữ cột} · {tên}'
    # (3_ra_soat_ocr.py, review.DATA_COLUMNS)
    sys.path.insert(0, str(ROOT / 'ui'))
    sys.path.insert(0, str(ROOT / 'scripts'))
    from core import tien_trinh
    from ocr import review
    nhan |= {f'{s} · {ten}' for s, ten in tien_trinh.STAGE_LABELS.items()}
    nhan |= {review.data_header(c, ten) for c, ten in review.DATA_COLUMNS}
    return {s for s in nhan if s}


_DAU_NHAN = (' (', ':', ' —', ' `', ' ·')


def _co_nhan(x, nhan):
    """x khớp nguyên một nhãn, hoặc là phần đầu nhãn trước ' (…)', ':', ' —', ' `', ' ·' (tài liệu bỏ phần giải thích / số đếm)."""
    def du_chu(t):
        return len(re.sub(r'[\W_]', '', t.replace('\x00', ''))) >= 3

    def mau(t):
        return re.compile(''.join('.+' if ch == '\x00' else re.escape(ch) for ch in t))

    x = _chuan_nhan(x)
    for t in nhan:
        if '\x00' not in t:
            if t == x or any(t.startswith(x + d) for d in _DAU_NHAN):
                return True
        elif du_chu(t):
            if mau(t).fullmatch(x):
                return True
            for d in _DAU_NHAN:
                k = t.find(d)
                if k > 0 and du_chu(t[:k]) and mau(t[:k]).fullmatch(x):
                    return True
    return False


# Chữ in đậm / nghiêng sau "nút / ô / khối…" nhưng không phải nhãn chữ trong ui/ (có lý do)
NHAN_KHONG_PHAI_CHU_UI = {
    '»': 'nút thu/mở thanh bên của chính Streamlit',
    '«': 'nút thu/mở thanh bên của chính Streamlit',
    '＋': 'nút chỉ có biểu tượng (ui/app.py: button("", icon=":material/add:", help="Thêm địa bàn"))',
    '🗑': 'nút chỉ có biểu tượng (3_ra_soat_ocr.py: popover("🗑", help="Xóa hẳn dòng…")) — _chuan_nhan bỏ biểu tượng đầu nhãn',
    '📎': 'nút chỉ có biểu tượng (chay_buoc._tai_len_ho_so: popover("", icon=":material/attach_file:", help="Tải lên hồ sơ đơn vị …"))',
    'Upload': 'nút có sẵn của ô tải file Streamlit, chữ cố định không dịch được',
    'GCN': 'nút thanh công cụ khung ảnh dựng trong JS (ui/core/image_viewer.py) từ loại trang',
    'GT (thẻ)': 'như GCN',
    'Tìm': 'viết tắt ô "Tìm Mã tờ-thửa / chủ / mã hồ sơ" (4_so_theo_doi.py)',
    'tìm số thửa': 'ô tìm trên bản đồ (JS, placeholder "Số thửa hoặc tờ_thửa…") — tài liệu gọi theo chức năng',
    'cài đặt': 'nút biểu tượng bánh răng trên bản đồ (title "Cài đặt bản đồ (S)")',
    'Lớp': 'nút biểu tượng ▣ trên bản đồ (title "Lớp bản đồ (L)")',
    'Bảng thửa': 'nút biểu tượng trên bản đồ (title "Bảng thửa bên phải…")',
    'Nâng cao → Đi tới …': 'nút trên trang cảnh báo của Google khi đăng nhập (không phải của app)',
    'Bảo mật → Ứng dụng bên thứ ba có quyền truy cập': 'mục trong tài khoản Google của người dùng (mất máy), không phải của app',
    'API Keys': 'mục trên dashboard của 9router (tạo khóa OCR), không phải của app',
    'vàng đậm': '"Ô **vàng đậm**" là màu ô trong ra_soat.xlsx, không phải nhãn',
    'ID dòng': 'tên cột A của ra_soat.xlsx (review.META_COLUMNS), người dùng sửa trong Excel',
    '▸ N vấn đề': 'nhãn mở hàng chip vấn đề trang Rà soát OCR, dựng lúc chạy trong HTML f"<b>{số} vấn đề</b>" (▸ / ▾ là CSS ::before)',
    'Tương thích nhất': 'mục Cài đặt → Camera → Định dạng của iPhone (ảnh HEIC), không phải của app (09/11/2026)',
    'Cập nhật': 'nút của cửa sổ vỏ app Bá Nin (vo_app/src/App.vue — app riêng, ngoài ui/; 15/11/2026)',
    'Kiểm tra bản mới': 'nút của cửa sổ vỏ app Bá Nin (vo_app/src/App.vue, 15/11/2026)',
    'Đăng nhập bằng Gmail': 'nút thẻ Tài khoản của cửa sổ vỏ app Bá Nin (vo_app/src/App.vue, 14/11/2026)',
    'Về máy chủ mặc định': 'nút thẻ Cài đặt của cửa sổ vỏ app Bá Nin (vo_app/src/App.vue, 15/11/2026)',
    'Tiếp tục': 'nút của danh sách tải xuống của trình duyệt (Ctrl+J) — tải tiếp gói ZIP Hồ sơ / Tải ZIP khi đứt mạng (24/11/2026)',
    # chữ thôn theo cấp địa bàn (cap-don-vi.ts chuThon, 27/11/2026): nhãn `${…} đưa vào…` mở đầu bằng phần tính lúc chạy —
    # quet_nhan_vue bỏ qua
    'Thôn đưa vào báo cáo gom': 'ô của hộp Báo cáo Bước 5 (BaoCaoTrungTam.vue `${chuT} đưa vào báo cáo gom`; phường: TDP …)',
}


def _cau_nhan(text):
    """[(dòng, nhãn)] chữ in đậm / nghiêng ngay sau 'nút / bấm / ô / khối / mục gập / tab / hộp / →' (cả '**A** và **B**',
    '**A**/**B**'; '→ **X**' là bước bấm kế tiếp, ví dụ '… → **Lưu tên/màu**')."""
    kw = r'(?:[Nn]út|[Bb]ấm|[Ôô]|ô tích|[Kk]hối|[Mm]ục gập|[Tt]ab|[Hh]ộp|→)'
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        for m in re.finditer(kw + r' (\*\*[^*]+\*\*(?:(?: và | hoặc |/| / |, )\*\*[^*]+\*\*)*)', line):
            out += [(i, x) for x in re.findall(r'\*\*([^*]+)\*\*', m.group(1))]
        for m in re.finditer(kw + r' \*([^*]+)\*(?!\*)', line):
            out.append((i, m.group(1)))
    return out


def test_nhan_tai_lieu_neu_co_trong_giao_dien():
    """Nút / ô / khối mà HUONG_DAN_SU_DUNG.md, Hướng dẫn chi tiết + Hỏi đáp (ui/core/huong_dan.py) và docs/giao-dien.md nêu phải có
    nhãn đó trong ui/. Đổi nhãn nút thì sửa luôn tài liệu (docs/bao-tri.md mục 4 — nhãn một họ). Đỏ trước C4 / C3: '**Đọc**' (thật:
    'Đọc N file cần đọc'), khối 'Bản đồ DGN của địa bàn', khối 'Số liệu hiện tại' (thật: 'Số liệu hiện tại theo tổ dân phố …'), ô
    *Họ và tên* của Thêm dòng tay (thật: 'H · Họ và tên'), khối *File bản đồ (.dgn)* (thật: '… của địa bàn').
    Giới hạn: so với nhãn của cả ui/, không theo trang."""
    nhan = _nhan_ui()
    cau = [(_rel(p), i, x) for p in (HD, GD) for i, x in _cau_nhan(_doc(p))]
    cau += [('ui/core/huong_dan.py (guide_markdown)', i, x) for i, x in _cau_nhan(_huong_dan().guide_markdown('t/p'))]
    la = [f'{p}:{i} «{x}»' for p, i, x in cau if x not in NHAN_KHONG_PHAI_CHU_UI and not _co_nhan(x, nhan)]
    assert not la, 'Tài liệu nêu nhãn không có trong giao diện:\n  ' + '\n  '.join(la)


def test_bo_so_khop_nhan_bat_duoc_nhan_sai():
    """Đối chứng cho bộ so khớp (2): nhãn thật (cả nhãn đã đổi ở rà soát C4: ↻ Đọc lại, ⏹ Dừng + Xác nhận dừng, ⬇ Tải …, Bỏ … ở Bản
    đồ) khớp; nhãn bịa / nhãn cũ đã bỏ / nhãn bị cắt giữa không khớp."""
    nhan = _nhan_ui()
    for that in ('Lưu vào sổ theo dõi', '▶ Cập nhật hôm nay', 'Việc đọc bản đồ', 'Số tờ', 'Bộ lọc',
                 'Hướng dẫn chi tiết', '↻ Đọc lại', '⏹ Dừng', 'Xác nhận dừng',
                 '⬇ Tải file báo cáo', 'Bỏ bộ, dời .dgn sang _cu_', 'Đọc 5 file cần đọc', 'Đặt bộ chính', 'Thuộc xã cũ', 'Cách xem',
                 'Đọc bản đồ xong', 'Lưu số nhập tay'):
        assert _co_nhan(that, nhan), that
    for sai in ('Bản đồ DGN của địa bàn', 'Lưu tất cả', 'Xóa bộ', 'Số liệu hiện tại', 'Hủy đọc',
                'Bỏ 3 file đã chọn',        # nút bỏ từng file .dgn bỏ 04/11/2026
                'Lưu tên/màu',              # 12/11/2026: nút của hộp Sửa bộ thành Lưu (lưu cả ô Thuộc xã cũ)
                # 13/11/2026: tab Quản lý bản đồ của trang Bản đồ thành mục Bộ bản đồ của trang Quản trị (bảng bộ, cột thao tác)
                'Quản lý bản đồ', 'File bản đồ (.dgn) của địa bàn', 'Đặt làm bộ chính',
                'Lần đọc bản đồ'):           # 24/11/2026: khối đọc bản đồ trên máy (8501) gỡ — đọc là việc ở máy thợ (Việc đọc bản đồ)
        assert not _co_nhan(sai, nhan), sai


# ===========================================================================================================================
# (3) số test
# ===========================================================================================================================

def _env_con(tmp_path):
    """Môi trường tiến trình con: kho local, dữ liệu tạm (máy dev có thể đặt KHO_BACKEND=drive ở mức user)."""
    env = {k: v for k, v in os.environ.items()
           if k not in ('NINE_ROUTER_API_KEY', 'GTDD_TDP', 'GTDD_PYTHON', 'GTDD_DIA_BAN')}
    (tmp_path / 'data').mkdir(exist_ok=True)
    env.update({'KHO_BACKEND': 'local', 'GTDD_DATA_ROOT': str(tmp_path / 'data'),
                'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'})
    return env


def test_so_test_readme_khop_collect_only(tmp_path):
    """README ghi '<N> test, chỉ dữ liệu giả' (CLAUDE.md: README có số test) cộng tổng khai báo `README ±N test` trong các mảnh
    changelog.d chưa gom phải bằng số `pytest --collect-only` của tests/ — thêm/bỏ test thì khai trong mảnh của PR, không sửa
    README (điểm chạm chung); lúc gom mảnh mới cập nhật README một lần.
    Số chỉ tin được khi không file test nào bị bỏ lúc thu (importorskip thiếu thư viện, vd cv2 → thiếu 46 ca test_anh_rust /
    test_may_chu_cat_giay / test_may_chu_lam_ro) hay lỗi nạp: `-rs` in dòng SKIPPED cho file bị bỏ, mã thoát ≠ 0 khi lỗi nạp."""
    m = re.search(r'^(\d[\d .]*) test, chỉ dữ liệu giả', _doc(ROOT / 'README.md'), re.M)
    assert m, 'README không còn dòng "<N> test, chỉ dữ liệu giả"'
    ghi = int(re.sub(r'\D', '', m.group(1)))
    import importlib.util
    spec = importlib.util.spec_from_file_location('gom_changelog', ROOT / 'scripts' / 'ci' / 'gom_changelog.py')
    gom_changelog = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gom_changelog)
    khai = gom_changelog.tong_thay_doi_so_test(ROOT)
    r = subprocess.run([sys.executable, '-X', 'utf8', '-m', 'pytest', 'tests', '--collect-only', '-q', '-rs', '-p', 'no:cacheprovider'],
                       cwd=ROOT, env=_env_con(tmp_path), capture_output=True, text=True, encoding='utf-8', errors='replace',
                       timeout=600)
    bo = [d for d in r.stdout.splitlines() if d.startswith('SKIPPED')]
    assert r.returncode == 0 and not bo, ('thu test không trọn (thiếu thư viện / lỗi nạp) — cài đủ requirements rồi đếm lại:\n'
                                          + '\n'.join(bo) + '\n' + r.stdout[-2000:] + r.stderr[-2000:])
    m2 = re.search(r'(\d+) tests? collected', r.stdout)
    assert m2, r.stdout[-2000:] + r.stderr[-2000:]
    assert ghi + khai == int(m2.group(1)), (f'README ghi {ghi} test + mảnh changelog.d khai {khai:+d} = {ghi + khai}, '
                                            f'pytest thu được {m2.group(1)} — khai đúng `README ±N test` trong mảnh của PR')


def test_so_test_tung_file_neu_trong_docs_khop():
    """'`tests/<file>.py` (N test' trong tài liệu ↔ số hàm test_* của file (file không dùng parametrize)."""
    la = []
    for p in TAI_LIEU:
        for i, line in enumerate(_doc(p).splitlines(), 1):
            for m in re.finditer(r'`tests/(test_\w+\.py)`\s*\((\d+) test', line):
                src = (ROOT / 'tests' / m.group(1)).read_text(encoding='utf-8')
                if 'parametrize' in src:
                    continue
                n = sum(1 for x in ast.walk(ast.parse(src)) if isinstance(x, ast.FunctionDef) and x.name.startswith('test_'))
                if n != int(m.group(2)):
                    la.append(f'{_rel(p)}:{i} {m.group(1)} ghi {m.group(2)}, thật {n}')
    assert not la, '\n'.join(la)


def test_so_test_cu_trong_docs_ghi_ro_la_luc_do():
    """Ngoài dòng số test của README (kiểm ở trên) và số test từng file, mọi 'N test' trong tài liệu là số của một lần chạy cũ
    — phải đi kèm ngày hay chữ 'lúc đó' để người đọc không tưởng là số hiện tại."""
    la = []
    for p in TAI_LIEU:
        for i, line in enumerate(_doc(p).splitlines(), 1):
            if p.name == 'README.md' and re.match(r'\d[\d .]* test, chỉ dữ liệu giả', line):
                continue
            bo = re.sub(r'`tests/test_\w+\.py`\s*\(\d+ test', '', line)
            if re.search(r'\b\d+ test\b', bo) and not (re.search(r'\d{1,2}/\d{1,2}/\d{4}', bo) or 'lúc đó' in bo):
                la.append(f'{_rel(p)}:{i} {line.strip()[:100]}')
    assert not la, 'Số test không rõ là của lần nào:\n  ' + '\n  '.join(la)


def test_so_tuyen_cua_rust_trong_tai_lieu_khop_ma():
    """Số tuyến của hai bản máy chủ trung tâm ghi trong tài liệu = số scripts/dem_tuyen.py đếm từ mã (28/11/2026 — trước đó đếm tay:
    tài liệu ghi 68 tuyến đọc / 97 tuyến ghi / 12 tuyến tệp khi mã đã có 69 / 104 / 17). docs/may-chu-trung-tam.md mục 10 chép nguyên
    bảng `dem_tuyen.py markdown`; mọi cụm in đậm '**<N> tuyến đọc | ghi | tệp**' ở tài liệu đó và rust/README.md phải đúng số, mỗi
    file nêu đủ ba nhóm. Thêm / bỏ tuyến: chạy `python -X utf8 scripts/dem_tuyen.py markdown` rồi sửa các chỗ đó."""
    import dem_tuyen                                   # scripts/ đã ở sys.path (tests/conftest.py)
    kq = dem_tuyen.count_routes()
    assert not kq['unmatched_rust'], f'Tuyến của cửa Rust không khớp tuyến Python nào: {kq["unmatched_rust"]}'
    assert dem_tuyen.markdown(kq) in _doc(ROOT / 'docs' / 'may-chu-trung-tam.md'), \
        'docs/may-chu-trung-tam.md mục 10: bảng số tuyến khác kết quả `python -X utf8 scripts/dem_tuyen.py markdown`'
    la = []
    for p in (ROOT / 'docs' / 'may-chu-trung-tam.md', ROOT / 'rust' / 'README.md'):
        neu = re.findall(r'\*\*(\d+) tuyến (đọc|ghi|tệp)\*\*', _doc(p))
        # dem_tuyen counts use English group keys (#1045); the docs quote the Vietnamese labels.
        group_key = {'đọc': 'read', 'ghi': 'write', 'tệp': 'file'}
        la += [f'{_rel(p)}: ghi {n} tuyến {nhom}, mã có {kq["counts"][f"rust_{group_key[nhom]}"]}'
               for n, nhom in neu if int(n) != kq['counts'][f'rust_{group_key[nhom]}']]
        la += [f'{_rel(p)}: không còn cụm in đậm "<N> tuyến {nhom}"' for nhom in ('đọc', 'ghi', 'tệp') if nhom not in {x for _, x in neu}]
    assert not la, '\n'.join(la)


# ===========================================================================================================================
# (4) Hướng dẫn chi tiết (ui/core/huong_dan.py MUC) ↔ HUONG_DAN_SU_DUNG.md
# ===========================================================================================================================

# Mục của Hướng dẫn chi tiết ↔ chỗ tương ứng trong HUONG_DAN (dòng bắt đầu bằng chuỗi này). cung_ten=True: tên mục (bỏ số) phải là
# phần đầu tiêu đề HUONG_DAN — đổi tên một bên thì đổi bên kia. Thêm mục vào MUC thì thêm vào đây.
MUC_HUONG_DAN = {
    'tong_quan': (['## 1. Công cụ làm gì', '## 5. Luồng hồ sơ quét'], False),
    'chuan_bi': (['**Quét và đặt tên file thế nào?**'], False),
    'thu_muc': (['## 3. Thư mục — đặt gì ở đâu'], False),
    'buoc_0_4': (['### Bước 4 — OCR hồ sơ'], False),
    'ra_soat': (['### Rà soát kết quả OCR'], True),
    'quy_tac': (['### Rà soát kết quả OCR'], False),
    'buoc_5': (['### Bước 5 — Xuất báo cáo'], False),
    'loi': (['## 6. Khi gặp lỗi'], False),
    'hoi_dap': (['## 8. Hỏi đáp'], True),
}


def test_tieu_de_muc_huong_dan_chi_tiet_co_cho_tuong_ung_trong_huong_dan():
    """Mỗi mục của Hướng dẫn chi tiết có chỗ tương ứng trong HUONG_DAN_SU_DUNG.md (CLAUDE.md: hai nơi phải khớp); mục cùng tên giữ
    cùng tên. Đỏ trước C3: HUONG_DAN gọi phần rà soát là '### Bước 5 — Rà soát' (T10-102)."""
    hd = _huong_dan()
    dong = _doc(HD).splitlines()
    assert set(MUC_HUONG_DAN) == {k for k, _ in hd.SECTIONS}, 'SECTIONS đổi: cập nhật MUC_HUONG_DAN trong test này'
    la = []
    for k, ten in hd.SECTIONS:
        neo, cung_ten = MUC_HUONG_DAN[k]
        for n in neo:
            if sum(1 for ln in dong if ln.startswith(n)) != 1:
                la.append(f'{k}: HUONG_DAN không có đúng một dòng bắt đầu "{n}"')
        if cung_ten:
            ten_bo_so = ten.split('. ', 1)[1]
            if not any(re.sub(r'^#+ (\d+[a-z]?\. )?', '', ln).startswith(ten_bo_so) for ln in dong if ln.startswith('#')):
                la.append(f'{k}: tiêu đề "{ten_bo_so}" của Hướng dẫn chi tiết không có trong tiêu đề HUONG_DAN')
    assert not la, '\n'.join(la)


# Câu nhắc "Hướng dẫn chi tiết mục N" có chữ này → tiêu đề mục N phải có chữ kia
NOI_DUNG_MUC = {'bàn giao': 'bàn giao', 'không dịch được': 'Lỗi', 'Drag and drop': 'Lỗi'}


def test_tham_chieu_muc_huong_dan_chi_tiet_dung_muc():
    """Mọi 'Hướng dẫn chi tiết mục N' / 'Hướng dẫn mục N' trong tài liệu và ui/ trỏ tới một mục có trong huong_dan.SECTIONS, đúng nội dung
    (giao diện in 'bàn giao … Hướng dẫn chi tiết mục 7' — chữ cố định, đổi thứ tự MUC thì sửa chữ đó)."""
    muc = {t.split('.')[0]: t for _, t in _huong_dan().SECTIONS}
    la = []
    for p in TAI_LIEU + _py_ui():
        for i, line in enumerate(_doc(p).splitlines(), 1):
            for m in re.finditer(r'Hướng dẫn(?: chi tiết)?,? mục (\d+[a-z]?)', line):
                if m.group(1) not in muc:
                    la.append(f'{_rel(p)}:{i} mục {m.group(1)} không có')
                    continue
                for chu, phai in NOI_DUNG_MUC.items():
                    if chu in line and phai not in muc[m.group(1)]:
                        la.append(f'{_rel(p)}:{i} nhắc "{chu}" nhưng mục {m.group(1)} là "{muc[m.group(1)]}"')
    assert not la, '\n'.join(la)


def test_danh_so_buoc_theo_giao_dien():
    """Người dùng chốt 29/10/2026 (T10-102): đánh số theo thanh bước giao diện (commands.STAGES 0–5, tên script) — không có 'Bước 6';
    rà soát kết quả OCR là mục không số giữa Bước 4 và Bước 5. Áp cho HUONG_DAN và Hướng dẫn chi tiết."""
    sys.path.insert(0, str(ROOT / 'ui'))
    from core import commands
    la = []
    for ten, md in (('HUONG_DAN_SU_DUNG.md', _doc(HD)), ('ui/core/huong_dan.py', _huong_dan().guide_markdown('t/p'))):
        for i, line in enumerate(md.splitlines(), 1):
            for m in re.finditer(r'\b[Bb]ước (\d+)\b', line):
                if int(m.group(1)) not in commands.STAGES:
                    la.append(f'{ten}:{i} "{m.group(0)}" — giao diện chỉ có Bước {min(commands.STAGES)}–{max(commands.STAGES)}')
            if re.match(r'#+ Bước \d+ — Rà soát', line):
                la.append(f'{ten}:{i} "{line}" — rà soát không mang số bước')
    assert not la, '\n'.join(la)


def test_huong_dan_chi_tiet_khop_huong_dan_su_dung_va_form():
    """Hai số liệu Hướng dẫn chi tiết nêu phải khớp HUONG_DAN / code. Đỏ trước C3 (T10-107 / T10-108 / T10-203):
    - bảng quy trình: Bước 4 'Máy (15–60 phút/phiên)' — HUONG_DAN và Hỏi đáp: 'cả phiên khoảng 3 800 trang mất 2–3 giờ';
    - '27 ô dữ liệu' — form vẽ DATA_COLUMNS trừ cột ẩn '_…' = 26 ô (ui/views/3_ra_soat_ocr.py).
    Thời gian: dòng Bước 4 của bảng quy trình phải ghi đúng 'N–M giờ' HUONG_DAN nói ('mất (khoảng) N–M giờ', mọi chỗ cùng một số) và
    không ghi thời gian nào khác; Hướng dẫn chi tiết không còn mẫu '… phút/phiên' / '… giờ/phiên' (trước chỉ bắt đúng mẫu cũ
    '(N–M phút/phiên)' — rà soát C3)."""
    sys.path.insert(0, str(ROOT / 'scripts'))
    from ocr import review
    md = _huong_dan().guide_markdown(include_faq=False)
    la = []
    so_o = sum(1 for c, _ in review.DATA_COLUMNS if not c.startswith('_'))
    if not re.search(r'(\d+) ô dữ liệu', md):
        la.append('Hướng dẫn chi tiết mục 5 không còn nói số ô dữ liệu của form')
    for m in re.finditer(r'(\d+) ô dữ liệu', md):
        if int(m.group(1)) != so_o:
            la.append(f'Hướng dẫn chi tiết ghi "{m.group(0)}", form rà soát vẽ {so_o} ô')
    tg_hd = set(re.findall(r'mất (?:khoảng )?(\d+–\d+ giờ)', _doc(HD)))
    if len(tg_hd) != 1:
        la.append(f'HUONG_DAN phải nói thời gian OCR cả phiên một cách "mất (khoảng) N–M giờ", đang thấy: {sorted(tg_hd)}')
    else:
        tg = tg_hd.pop()
        dong_b4 = [ln for ln in md.splitlines() if '**Bước 4** OCR' in ln]
        if not dong_b4:
            la.append('Hướng dẫn chi tiết mục 1: không còn dòng "**Bước 4** OCR" trong bảng quy trình')
        for ln in dong_b4:
            khac = [x for x in re.findall(r'\d+(?:\s*[–-]\s*\d+)?\s*(?:phút|giờ)', ln) if x != tg]
            if tg not in ln or khac:
                la.append(f'Hướng dẫn chi tiết, bảng quy trình Bước 4 ghi {khac or "không có thời gian"} — HUONG_DAN: cả phiên mất khoảng {tg}')
        la += [f'Hướng dẫn chi tiết ghi "{m.group(0)}" — HUONG_DAN: cả phiên mất khoảng {tg}'
               for m in re.finditer(r'\d+(?:\s*[–-]\s*\d+)?\s*(?:phút|giờ)/phiên', md)]
    assert not la, '\n'.join(la)


def test_vw_moi_tai_lieu_noi_cung_mot_cach():
    """Người dùng chốt 29/10/2026 (T10-105): V/W máy tính từ T/U (02/11/2026: theo bảng quy đổi tờ của địa bàn — Việt Yên tờ < 55
    cộng 100, Cẩm Lý theo bảng của xã), Bước 5 tính lại khi trống, người kiểm sửa tay
    khi khác bản đồ địa chính — đúng như mã (validate.to_thua_bddc). Trước đó Hướng dẫn chi tiết mục 6 xếp V/W vào cột công thức
    'không nhập tay', docs/bao-tri.md bảo 'tra bản đồ địa chính hiện hành để điền'."""
    md = _huong_dan().guide_markdown(include_faq=False)
    quy_tac = md.split('\n## 6. ')[1].split('\n## ')[0]
    nguon = {'Hướng dẫn chi tiết mục 6': quy_tac, 'HUONG_DAN_SU_DUNG.md': _doc(HD),
             'docs/bao-tri.md': _doc(ROOT / 'docs' / 'bao-tri.md'), 'docs/cac-buoc.md': _doc(ROOT / 'docs' / 'cac-buoc.md')}
    la = []
    for ten, t in nguon.items():
        dong = [ln for ln in t.splitlines() if 'V/W' in ln and ('T/U' in ln or 'tờ/thửa BĐĐC' in ln or 'không nhập tay' in ln)]
        if not dong:
            la.append(f'{ten}: không có câu nói nguồn V/W')
        for ln in dong:
            if 'không nhập tay' in ln:
                la.append(f'{ten}: V/W nằm trong câu "không nhập tay": {ln.strip()[:90]}')
            elif not ('55' in ln and '100' in ln and '176' in ln and 'sửa tay' in ln):
                la.append(f'{ten}: câu V/W thiếu quy đổi tờ theo địa bàn (Việt Yên tờ < 55 cộng 100, Cẩm Lý Đan Hội cũ cộng 176) '
                          f'hoặc "sửa tay": {ln.strip()[:90]}')
            elif 'Việt Yên' not in ln:
                la.append(f'{ten}: câu V/W không nói "tờ < 55 cộng 100" chỉ của Việt Yên (người dùng chốt 02/11/2026): {ln.strip()[:90]}')
            if 'tra bản đồ địa chính hiện hành để điền' in ln:
                la.append(f'{ten}: còn "tra bản đồ địa chính hiện hành để điền"')
    assert not la, '\n'.join(la)


# ===========================================================================================================================
# (5) phím tắt + màu trang Bản đồ; --help / docstring script
# ===========================================================================================================================

PHIM_LEAFLET = {'+ / −', '← ↑ → ↓'}       # phím có sẵn của Leaflet, bảng ? liệt kê cho đủ, tài liệu không cần nêu


BAN_DO_LEAFLET = ROOT / 'ui' / 'web' / 'src' / 'components' / 'chung' / 'ban-do' / 'ban-do-leaflet.ts'


def _phim_code():
    src = BAN_DO_LEAFLET.read_text(encoding='utf-8')
    khoi = re.search(r'export const PHIM: \[string, KhoaChu\]\[\] = \[(.*?)\n\]', src, re.S).group(1)
    return set(re.findall(r"\[\s*'([^']+)'\s*,", khoi)) - PHIM_LEAFLET


def _phim_doc(cau):
    """'Space về tờ, T về thửa, F toàn màn hình, / tìm thửa, …' → {'Space', 'T', 'F', '/', …}."""
    return {x.strip().split(' ')[0] for x in cau.split(',') if x.strip()}


def test_phim_tat_ban_do_khop_tai_lieu():
    """Mọi phím trong bảng PHIM (ui/web/src/components/chung/ban-do/ban-do-leaflet.ts — cũng là bảng của nút ?) phải có trong danh
    sách phím tắt của HUONG_DAN mục 2b và docs/giao-dien.md mục 6.5. Đỏ trước C3 (T10-110 / T10-204): HUONG_DAN thiếu L W M U S ? Esc; giao-dien.md thiếu ?, L, W."""
    code = _phim_code()
    m_hd = re.search(r'(Space về tờ, [^.]+)\.', _doc(HD))
    m_gd = re.search(r'^- Phím tắt[^:\n]*: (Space[^.]+)\.', _doc(GD), re.M)
    assert m_hd and m_gd, 'không còn câu phím tắt "Space về tờ, …" ở HUONG_DAN mục 2b / giao-dien.md mục 6.5'
    la = []
    if code - _phim_doc(m_hd.group(1)):
        la.append(f'HUONG_DAN mục 2b thiếu phím: {sorted(code - _phim_doc(m_hd.group(1)))}')
    if code - _phim_doc(m_gd.group(1)):
        la.append(f'docs/giao-dien.md mục 6.5 thiếu phím: {sorted(code - _phim_doc(m_gd.group(1)))}')
    thua = (_phim_doc(m_hd.group(1)) | _phim_doc(m_gd.group(1))) - code
    if thua:
        la.append(f'tài liệu nêu phím không có trong PHIM: {sorted(thua)}')
    assert not la, '\n'.join(la)


MAU_TEN = {'xanh dương': '#2962ff', 'xanh lá': '#00c853', 'cam': '#ff9100', 'tím': '#aa00ff', 'hồng': '#e91e63', 'nâu': '#8d6e63',
           'xám': '#9e9e9e', 'xám nhạt': '#cfd8dc'}   # tên màu HUONG_DAN dùng ↔ mã màu TRANG_THAI: đổi màu trong code thì sửa cả đây và HUONG_DAN


def test_mau_trang_thai_ban_do_khop_huong_dan():
    """Câu 'Màu: <màu> <trạng thái>, …' của HUONG_DAN mục 2b nêu mỗi trạng thái tô màu (ui/core/ban_do.py STATUS_COLORS) đúng tên và
    đúng màu; mỗi mục khớp nguyên tên trạng thái (không tìm chuỗi con: 'có chủ' nằm trong 'chưa có chủ', 'khác' trong 'TDP khác');
    'TDP khác' nêu trong ngoặc '(thửa của TDP khác tô xám nhạt …)'. Đỏ trước C3: thiếu 'Cần rà soát' (hồng), 'Khác' (nâu);
    'Không có trong Bước 1' ghi là 'xám không có trong sổ' (nguồn là Bước 1 từ 24/10)."""
    src = unicodedata.normalize('NFC', (ROOT / 'ui' / 'core' / 'ban_do.py').read_text(encoding='utf-8'))
    trang_thai = dict(re.findall(r"'([^']+)': '(#[0-9a-fA-F]{6})'", re.search(r'STATUS_COLORS = \{(.*?)\n\}', src, re.S).group(1)))
    cau = re.search(r'Màu: ([^.]+)\.', _doc(HD)).group(1)
    ten_mau = '|'.join(sorted(map(re.escape, MAU_TEN), key=len, reverse=True))
    doc, la = {}, []
    for muc in re.sub(r'\([^)]*\)', '', cau).split(','):
        m = re.fullmatch(rf'\s*({ten_mau}) (.+?)\s*', muc)
        if m:
            doc[m.group(2).lower()] = m.group(1)
        else:
            la.append(f'mục "{muc.strip()}" không có dạng "<màu> <trạng thái>" (màu trong MAU_TEN)')
    for ngoac in re.findall(r'\(([^)]*)\)', cau):
        for tt, mau in re.findall(rf'thửa của (.+?) tô ({ten_mau})(?!\w)', ngoac):
            doc[tt.lower()] = mau
    for tt, ma in trang_thai.items():
        mau = doc.pop(tt.lower(), None)
        if mau is None:
            la.append(f'thiếu trạng thái "{tt}"')
        elif MAU_TEN[mau] != ma.lower():
            la.append(f'"{tt}": tài liệu ghi {mau} ({MAU_TEN[mau]}), giao diện tô {ma}')
    la += [f'nêu trạng thái không có trong STATUS_COLORS: "{t}"' for t in doc]
    assert not la, f'HUONG_DAN "Màu: {cau}":\n' + '\n'.join(la)
    assert 'trong sổ' not in cau.lower(), 'bản đồ đối chiếu với Bước 1, không với sổ theo dõi'


def _help_argparse(script, co):
    """Chuỗi help= của add_argument(co, …) trong scripts/<script> (đọc AST, nối chuỗi liền nhau)."""
    for n in ast.walk(ast.parse((ROOT / 'scripts' / script).read_text(encoding='utf-8'))):
        if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == 'add_argument' and any(
                isinstance(a, ast.Constant) and a.value == co for a in n.args):
            h = next((k.value for k in n.keywords if k.arg == 'help'), None)
            return ''.join(_bien_the(h)) if h is not None else ''
    raise AssertionError(f'{script} không có {co}')


def test_help_buoc4_khong_con_tesseract_du_phong():
    """--help Bước 4 không hứa 'Tesseract dự phòng' (Tesseract tắt 22/10/2026, config.TESSERACT_ENABLED = False, không dự phòng) và
    --workers không khuyên con số trái giao diện (giao diện mặc định = số nhân CPU). Đỏ trước C3 (T8-108): '--engine … llm =
    Gemini/OpenAI (Tesseract dự phòng)', '--workers … máy 16 nhân nên dùng 6–8'."""
    engine = _help_argparse('4_ocr_processor.py', '--engine')
    workers = _help_argparse('4_ocr_processor.py', '--workers')
    assert 'dự phòng' not in engine, engine
    assert '6–8' not in workers and 'số nhân CPU' in workers, workers
    cfg = (ROOT / 'scripts' / 'config.py').read_text(encoding='utf-8')
    dong_engine = next(ln for ln in cfg.splitlines() if ln.startswith('OCR_ENGINE'))
    assert 'Tesseract dự phòng' not in dong_engine, dong_engine
    req = (ROOT / 'requirements.txt').read_text(encoding='utf-8')
    assert not re.search(r'còn cần: Tesseract', req), 'requirements.txt: Tesseract là tùy chọn (đang tắt), không phải bắt buộc'
    # 28/11/2026: ba bản onnxruntime chung một thư mục — requirements.txt ghi bản nào thì máy dùng bản khác bị cài đè khi cài lại
    goi = [ln.split(';')[0].strip() for ln in req.splitlines() if ln.strip() and not ln.lstrip().startswith('#')]
    assert not [g for g in goi if g.lower().startswith('onnxruntime')], 'requirements.txt không ghi onnxruntime (requirements-cpu.txt)'
    cpu = [ln.strip() for ln in (ROOT / 'requirements-cpu.txt').read_text(encoding='utf-8').splitlines()
           if ln.strip() and not ln.lstrip().startswith('#')]
    assert cpu == ['onnxruntime>=1.32.0'], cpu


def test_docstring_script_khop_cau_truc_va_quy_tac_hien_tai():
    """Docstring / log của script không tả cấu trúc hay quy tắc đã đổi. Đỏ trước C3 (T10-205, T8-108, T8-103):
    - 4_ocr_processor.py 'pages/<file>_pN.png', 'ho_so/<mã>.json' (thật: ho_so/<Mã>/<stem>_p<n>.png, ho_so/<Mã>/<Mã>.json);
    - 4_ocr_processor.py 'cuối cùng là Tesseract';
    - 1_process_land_data.py docstring và log '[BƯỚC 4] … theo từ khóa trong "Thông tin chủ"' (thật: Tên chủ trước — owner_value).
    (Phần 3_generate_forms.py 'Cách chạy' thiếu --dot bỏ 16/11/2026 cùng Bước 3.)"""
    la = []
    ds4 = ast.get_docstring(ast.parse((ROOT / 'scripts' / '4_ocr_processor.py').read_text(encoding='utf-8'))) or ''
    for cu in ('pages/<file>_pN.png', 'ho_so/<mã>.json', 'cuối cùng là Tesseract'):
        if cu in ds4:
            la.append(f'4_ocr_processor.py docstring còn "{cu}"')
    for i, line in enumerate((ROOT / 'scripts' / '1_process_land_data.py').read_text(encoding='utf-8').splitlines(), 1):
        if 'UBND' in line and 'theo từ khóa trong "Thông tin chủ"' in line:
            la.append(f'1_process_land_data.py:{i} "{line.strip()[:90]}" — code xét Tên chủ trước')
    assert not la, '\n'.join(la)


# ===========================================================================================================================
# Cây mã, thuật ngữ, chú thích quy ước
# ===========================================================================================================================

def test_cay_ma_kien_truc_neu_du_file_ui():
    """docs/kien-truc.md mục 5 (cây mã nguồn) nêu mọi file .py của ui/ (trừ __init__). Đỏ trước C3: thiếu ui/trang/nhung.py (T10-206)."""
    cay = _doc(ROOT / 'docs' / 'kien-truc.md').split('## 5. Cây mã nguồn')[1].split('\n## ')[0]
    thieu = [_rel(f) for f in _py_ui() if f.name != '__init__.py' and f.name not in cay]
    assert not thieu, f'docs/kien-truc.md mục 5 thiếu: {thieu}'


def test_thuat_ngu_ban_do_goi_la_doc():
    """docs/giao-dien.md mục 2.7 (đến 13/11/2026 là mục 6.4): việc dựng tờ từ DGN gọi là 'đọc', không dùng 'xuất' (chốt 24/10/2026; tên file xuat_ban_do*.py giữ).
    Đỏ trước C3 (T10-116 / T10-207): HUONG_DAN 'Muốn xuất nhiều tờ', 'Trang Bản đồ xuất ra …json', cai-dat.md 'tờ đã xuất sẵn',
    cac-buoc.md 'xuất lại với --to'."""
    la = []
    for p in (HD, ROOT / 'docs' / 'cai-dat.md', ROOT / 'docs' / 'cac-buoc.md'):
        for i, line in enumerate(_doc(p).splitlines(), 1):
            for m in re.finditer(r'xuất (?:nhiều |lại |sẵn )?tờ|tờ đã xuất|Bản đồ xuất ra|xuất lại với `--to`', line):
                la.append(f'{_rel(p)}:{i} "{m.group(0)}"')
    assert not la, '\n'.join(la)


def _cau_chua(t, s):
    """Câu chứa s: từ '. ' (hay đầu ô bảng '| ') trước s tới '. ' (hay cuối ô ' |') sau s — '.dgn' không cắt câu."""
    i = t.index(s)
    a = max(t.rfind('. ', 0, i), t.rfind('| ', 0, i)) + 2
    return t[a:min(x for x in (t.find('. ', i), t.find(' |', i), len(t)) if x >= 0)]


def _vue(*phan):
    return unicodedata.normalize('NFC', ROOT.joinpath('ui', 'web', 'src', *phan).read_text(encoding='utf-8'))


def test_xoa_to_khong_ro_nguon_tai_lieu_noi_khong_hoan_tac():
    """Nút 'Xóa N tờ không rõ nguồn' (trang Quản trị, mục Bộ bản đồ — đến 13/11/2026 là tab Quản lý bản đồ của trang Bản đồ; chế độ
    máy) → 'Xóa hẳn': xóa JSON + dữ liệu thô của tờ mà file .dgn nguồn đã mất, 'Không hoàn tác được'. HUONG_DAN nói đúng vậy, không
    hứa 'đọc lại được từ .dgn' (câu của nút Bỏ bộ, nơi .dgn chỉ dời sang _cu_<giờ>/; rà soát C3)."""
    src = _vue('components', 'quan_tri_ban_do', 'MucBoBanDo.vue')
    khoi = src[src.index(':nhan-nut="chu(\'bbd.xoa_khong_ro\''):][:400]
    ngon = _vue('ngon-ngu.ts')
    assert "chu('bbd.xoa_han')" in khoi and "'bbd.xoa_khong_ro': 'Xóa {n} tờ không rõ nguồn'" in ngon \
        and "'bbd.xoa_han': 'Xóa hẳn'" in ngon and 'Không hoàn tác được' in ngon, \
        'hộp xóa tờ không rõ nguồn đã đổi — sửa HUONG_DAN và test'
    cau = _cau_chua(_doc(HD), '**Xóa N tờ không rõ nguồn**')
    assert '**Xóa hẳn**' in cau and 'không hoàn tác' in cau and 'đọc lại được từ .dgn' not in cau, cau


def test_o_so_voi_bo_tai_lieu_noi_tu_hai_bo():
    """Ô 'So với bộ' (trang Bản đồ) vẽ khi có bộ phụ, tức từ hai bộ, mục đầu 'Không so sánh' (04/11/2026, người dùng yêu cầu; trước
    chỉ vẽ từ ba bộ, hai bộ thì luôn so — rà soát C3 đã buộc HUONG_DAN nói 'từ ba bộ'). HUONG_DAN phải nói đúng điều kiện và mục mới."""
    src = _vue('pages', 'ban_do.vue')
    ngon = _vue('ngon-ngu.ts')
    assert 'v-if="phuList.length" :label="chu(\'bdo.so_voi_bo\')"' in src \
        and "label: chu('bdo.khong_so_sanh')" in src \
        and "'bdo.so_voi_bo': 'So với bộ'" in ngon and "'bdo.khong_so_sanh': 'Không so sánh'" in ngon, \
        'điều kiện vẽ ô So với bộ đã đổi — sửa HUONG_DAN và test'
    cau = _cau_chua(_doc(HD), '**So với bộ**')
    assert 'từ hai bộ' in cau and 'Không so sánh' in cau and 'từ ba bộ' not in cau, cau


def test_chu_thich_gitignore_khong_nhac_thu_da_bo():
    """.gitignore không tả .secrets/ là 'khóa API giao diện web ghi' — giao diện bỏ ô nhập khóa từ 23/10/2026 (docs/cai-dat.md); nay
    .secrets/ chứa khoa_api.env do quản trị tạo tay và file Google (T10-208). Chú thích nêu được tên mọi file .secrets/ trong
    scripts/config.py (google_client.json, token google_token_*.dpapi — trước ghi 'google_*.json', sót token .dpapi; rà soát C3).
    Đọc mã nguồn config.py, không đọc config đã nạp: conftest đổi KHO_TOKEN_FILE sang thư mục tạm."""
    from fnmatch import fnmatch
    gi = (ROOT / '.gitignore').read_text(encoding='utf-8')
    assert 'giao diện web ghi' not in gi
    assert re.search(r'^\.secrets/$', gi, re.M), '.secrets/ phải còn trong .gitignore'
    chu_thich = next(ln for ln in gi.splitlines() if ln.startswith('#') and '.secrets/' in ln)
    mau = re.findall(r'[\w*]+\.(?:env|json|dpapi)', chu_thich)
    ten = re.findall(r"'\.secrets' / '([^']+)'", (ROOT / 'scripts' / 'config.py').read_text(encoding='utf-8'))
    assert len(ten) >= 3, f'scripts/config.py không còn nêu file .secrets/ như trước: {ten}'
    thieu = [t for t in ten if not any(fnmatch(t, m) for m in mau)]
    assert not thieu, f'chú thích .secrets/ trong .gitignore không nêu: {thieu} ("{chu_thich}")'


def test_bang_bien_cau_hinh_may_chu_trong_tai_lieu_khop_ma():
    """Bảng biến TRUNG_TAM_* ở docs/may-chu-trung-tam.md mục 2 = bảng sinh từ BANG của trung_tam/cau_hinh.py (28/11/2026): thêm / đổi
    biến, mặc định hay khoảng hợp lệ mà quên tài liệu là đỏ."""
    sys.path.insert(0, str(ROOT))
    from trung_tam import cau_hinh
    text = _doc(ROOT / 'docs' / 'may-chu-trung-tam.md')
    assert text.count(cau_hinh.DAU_BANG) == 1 and text.count(cau_hinh.CUOI_BANG) == 1, 'thiếu hai dòng chú thích bao quanh bảng biến'
    trong = text.split(cau_hinh.DAU_BANG)[1].split(cau_hinh.CUOI_BANG)[0].strip()
    assert trong == unicodedata.normalize('NFC', cau_hinh.bang_markdown()), (
        'Bảng biến ở docs/may-chu-trung-tam.md mục 2 lệch BANG của trung_tam/cau_hinh.py — chạy `python -X utf8 -m trung_tam.cau_hinh '
        '--bang-tai-lieu` rồi chép kết quả vào giữa hai dòng chú thích "bảng biến"')
