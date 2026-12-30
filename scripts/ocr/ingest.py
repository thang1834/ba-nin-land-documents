"""
Tiếp nhận batch hồ sơ quét: giải nén ZIP an toàn (hoặc sao chép thư mục), kiểm tên file,
ghép mã hồ sơ – loại tài liệu và lập manifest.

Quy tắc tên file (chốt 21/10, nới 22/10/2026 theo dữ liệu thật):
  Chuẩn: <Mã hồ sơ>-GCN.pdf, <Mã hồ sơ>-GT.pdf. Dấu phân cách trước loại có thể là '-', '_' hoặc khoảng trắng;
  sau loại nhận hậu tố ghi chú bất kỳ ("_1", " thửa 221_1", "- Nháp Thử") và được ghi cảnh báo.
  Khoảng trắng thừa trong mã được gộp; không chuẩn hóa gì khác. Loại khác (DDK, TBXN, ...) hoặc sai cú pháp
  (GTN, CT...) chỉ liệt kê lý do, không OCR. Nguồn là thư mục thì PDF rời xử lý trước, rồi tới từng ZIP bên trong.
Thư mục theo hồ sơ (Bước 0 --sap-xep, 22/10/2026): <Mã>/<Mã>-GCN.pdf, <Mã>-GT.pdf; mã vẫn lấy theo tên file,
file nằm trong thư mục hồ sơ khác mã thì ghi cảnh báo.
Thư mục <Mã GCN>/ chứa file chỉ tên loại (29/10/2026): "GCN.pdf", "GT 2.pdf", "GCN_1.pdf" trong thư mục mang tên mã (có chữ số) →
mã lấy theo tên thư mục, tên đầy đủ "<Mã> - GCN.pdf" (ten_day_du / ten_dich); sắp xếp đổi tên file trong nguồn thành tên đầy đủ, tiếp
nhận / tải lên đặt bản sao bằng tên đầy đủ.
OCR theo đơn vị (29/10/2026): nguồn là dau_vao/ho_so_quet/<đơn vị>/ (phan_tich_nguon: mã → file), Bước 4 chỉ tiếp nhận hồ sơ chưa OCR
vào ho_so/ đang có của phiên (ingest_bo_sung); tải lên từ giao diện đặt thẳng vào <đơn vị>/<Mã>/ (tep_tai_len, luu_tai_len).
Ảnh chụp (02/11/2026, chỉ trên máy): JPG/PNG/TIF trong <Mã>/ hoặc tên "<Mã> - GCN 1.jpg" được ghép thành "<Mã> - GCN.pdf" /
"<Mã> - GT.pdf" (ghep_anh_cay — Bước 4 trước khi OCR, luu_tai_len ngay khi nhận); ảnh gốc chuyển vào <Mã>/_anh_da_ghep/.
"""

import hashlib
import os
import re
import shutil
import stat
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pypdfium2 as pdfium
from pypdf import PdfReader

import config
import loi_rust

# Chuẩn: <Mã>-GCN.pdf / <Mã>-GT.pdf. Nới (chốt 22/10/2026): dấu phân cách trước loại có thể là "-", "_" hoặc
# khoảng trắng; sau loại nhận hậu tố ghi chú bất kỳ ("_1", " thửa 221_1", "- Nháp Thử") — ghi cảnh báo, không đổi tên file.
NAME_RE = re.compile(
    r'^(?P<ma>.*?)\s*[-_ ]\s*(?P<loai>GCN|GT|DDK|TBXN)(?:\s*[-_ ]\s*(?P<ghichu>.*?))?\s*\.pdf$',
    re.IGNORECASE,
)
OCR_TYPES = {'GCN', 'GT'}
# Tên chỉ có loại, nằm trong thư mục <Mã GCN>/: "GCN.pdf", "GT 2.pdf", "GCN_1.pdf", "GCN1.pdf" — không nhận "GTN.pdf" (loại khác)
TEN_NGAN_RE = re.compile(r'^(?P<loai>GCN|GT)(?![^\W\d_])(?P<con>.*?)\s*\.pdf$', re.IGNORECASE)


@dataclass
class ManifestEntry:
    ten_file: str                 # Tên gốc, không đổi
    duong_dan: str                # Đường dẫn trong thư mục extracted
    sha256: str = ''
    kich_thuoc: int = 0
    ma_ho_so: str = ''
    loai: str = ''                # GCN / GT / DDK / TBXN / ''
    ghi_chu_ten: str = ''         # Hậu tố ghi chú trong tên (nếu có)
    so_trang: int = 0
    trang_thai: str = ''          # ok / bo_qua / loi
    ly_do: str = ''
    canh_bao: list = field(default_factory=list)


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


# ----------------------------------------------------------------------------
# Giải nén an toàn
# ----------------------------------------------------------------------------
def _is_symlink(info):
    return stat.S_ISLNK(info.external_attr >> 16)


def check_zip(zpath):
    """Trả về danh sách lỗi; rỗng nghĩa là ZIP được chấp nhận."""
    errors = []
    with zipfile.ZipFile(zpath) as z:
        infos = z.infolist()
        if len(infos) > config.ZIP_MAX_FILES:
            errors.append(f'Quá nhiều mục trong ZIP ({len(infos)} > {config.ZIP_MAX_FILES})')
        total = sum(i.file_size for i in infos)
        compressed = sum(i.compress_size for i in infos) or 1
        if total > config.ZIP_MAX_TOTAL_BYTES:
            errors.append(f'Tổng dung lượng giải nén quá lớn ({total} byte)')
        if total / compressed > config.ZIP_MAX_RATIO and total > 50 * 1024 * 1024:
            errors.append(f'Tỷ lệ nén bất thường ({total / compressed:.0f}x), nghi zip bomb')
        seen_lower = {}
        for info in infos:
            name = info.filename
            p = Path(name.replace('\\', '/'))
            if p.is_absolute() or re.match(r'^[A-Za-z]:', name) or name.startswith('/') or name.startswith('\\'):
                errors.append(f'Đường dẫn tuyệt đối: {name}')
            if '..' in p.parts:
                errors.append(f'Path traversal: {name}')
            if _is_symlink(info):
                errors.append(f'Symlink không được phép: {name}')
            key = str(p).lower()
            if not info.is_dir():
                if key in seen_lower:
                    errors.append(f'Trùng tên (không phân biệt hoa thường trên Windows): {name} ~ {seen_lower[key]}')
                seen_lower[key] = name
    return errors


def extract_zip(zpath, dest):
    """Giải nén vào thư mục mới rỗng; không thực thi gì từ ZIP."""
    dest = Path(dest)
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f'✗ Thư mục đích đã có dữ liệu, không ghi đè: {dest}')
    dest.mkdir(parents=True, exist_ok=True)
    errors = check_zip(zpath)
    if errors:
        raise SystemExit('✗ ZIP bị từ chối:\n  - ' + '\n  - '.join(errors))
    da_ghi = 0
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            target = (dest / info.filename.replace('\\', '/')).resolve()
            if dest.resolve() not in target.parents:
                raise SystemExit(f'✗ Mục nằm ngoài thư mục đích: {info.filename}')
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, 'wb') as out:
                while True:
                    khuc = src.read(1024 * 1024)
                    if not khuc:
                        break
                    da_ghi += len(khuc)
                    if da_ghi > config.ZIP_MAX_TOTAL_BYTES:
                        raise SystemExit('✗ ZIP giải nén vượt trần dung lượng')
                    out.write(khuc)
    return dest


THU_MUC_BO_QUA = '_bo_qua'          # trong ho_so/ của đợt: file không phải PDF hoặc tên sai cú pháp, giữ đường dẫn tương đối để tra lại
THU_MUC_ANH_DA_GHEP = '_anh_da_ghep'   # trong <Mã>/ của nguồn: ảnh gốc đã ghép thành PDF (ghep_anh_cay) — không đọc lại, không OCR
_THU_MUC_GIAI_NEN_TAM = '_giai_nen_tam'


def _dich_theo_ho_so(dest, rel):
    """Chỗ đặt một file trong ho_so/ của đợt: PDF tên hợp lệ → <Mã>/<tên> (file chỉ tên loại trong thư mục <Mã>/ → tên đầy đủ,
    ten_dich); còn lại → _bo_qua/<đường dẫn tương đối>."""
    rel = Path(rel)
    if rel.suffix.lower() == '.pdf':
        ten = ten_dich(rel.as_posix())
        ma, _, _, why = parse_name(ten)
        if not why:
            return dest / ten_thu_muc_ho_so(ma) / ten
    return dest / THU_MUC_BO_QUA / rel


def _dat_file(src_file, target, move, ghi_chu):
    """Chép/di chuyển một file vào target; trùng tên: cùng nội dung thì bỏ (ghi chú), khác nội dung thì thêm hậu tố (2), (3)…"""
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if sha256_of(target) == sha256_of(src_file):
            ghi_chu.append(f'{src_file.name}: trùng nội dung với file đã có trong {target.parent.name}/, chỉ giữ một bản')
            if move:
                src_file.unlink()
            return None
        n = 2
        while True:
            cand = target.with_name(f'{target.stem} ({n}){target.suffix}')
            if not cand.exists():
                break
            n += 1
        ghi_chu.append(f'{src_file.name}: trùng tên nhưng KHÁC nội dung với file đã có trong {target.parent.name}/, lưu thành {cand.name} — kiểm tra tay')
        target = cand
    if move:
        shutil.move(str(src_file), str(target))
    else:
        shutil.copy2(src_file, target)
    return target


def _xep_cay_vao(src, dest, ghi_chu, move=False):
    """Đưa mọi file trong cây src vào dest theo <Mã>/ (ZIP bên trong được kiểm, giải nén vào thư mục tạm rồi xếp tiếp).
    → danh sách ZIP bị từ chối [{'zip', 'ly_do'}]."""
    src, dest = Path(src), Path(dest)
    rejected = []
    for p in sorted(src.rglob('*')):
        if p.is_symlink() or not p.is_file():
            continue
        rel = p.relative_to(src)
        if p.suffix.lower() == '.zip':
            errors = check_zip(p)
            if errors:
                rejected.append({'zip': str(rel), 'ly_do': errors})
                continue
            tam = dest / _THU_MUC_GIAI_NEN_TAM / rel.with_suffix('')
            extract_zip(p, tam)
            rejected += _xep_cay_vao(tam, dest, ghi_chu, move=True)
            continue
        _dat_file(p, _dich_theo_ho_so(dest, rel), move, ghi_chu)
    tam_root = dest / _THU_MUC_GIAI_NEN_TAM
    if tam_root.exists():
        shutil.rmtree(tam_root, ignore_errors=True)
    return rejected


def copy_folder(src, dest):
    """Sao chép thư mục nguồn (PDF rời, thư mục con, ZIP bên trong) vào thư mục ho_so/ mới rỗng của đợt, xếp sẵn theo
    <Mã>/<tên file>; file không phải PDF hoặc tên sai vào _bo_qua/. ZIP bị từ chối thì ghi lại lý do, không dừng cả đợt.
    → (dest, rejected, ghi_chu)."""
    src, dest = Path(src), Path(dest)
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f'✗ Thư mục đích đã có dữ liệu, không ghi đè: {dest}')
    dest.mkdir(parents=True, exist_ok=True)
    ghi_chu = []
    rejected = _xep_cay_vao(src, dest, ghi_chu)
    return dest, rejected, ghi_chu


# ----------------------------------------------------------------------------
# Tên file và manifest
# ----------------------------------------------------------------------------
def parse_name(name):
    """→ (ma, loai, ghichu, ly_do). ly_do khác '' khi tên không hợp lệ cho OCR."""
    m = NAME_RE.match(name)
    if not m:
        return '', '', '', 'Sai cú pháp tên file (cần <Mã hồ sơ>-GCN.pdf hoặc <Mã hồ sơ>-GT.pdf)'
    ma = m.group('ma').strip()
    loai = m.group('loai').upper()
    ghichu = (m.group('ghichu') or '').strip()
    if not ma:
        return '', loai, ghichu, 'Thiếu mã hồ sơ trước dấu "-"'
    if loai not in OCR_TYPES:
        return ma, loai, ghichu, f'Loại tài liệu {loai} không thuộc phạm vi OCR (chỉ GCN/GT)'
    return ma, loai, ghichu, ''


def inspect_pdf(path):
    """→ (số trang, lỗi). PDF mật khẩu/hỏng trả lỗi, không coi là đã đọc. Mở bằng cả pypdf (đếm trang) và pdfium (thư viện Bước 4
    dựng ảnh trang, extract.render_pdf): PDF pypdf đọc được mà pdfium không mở (đầu file hỏng, /Count sai) cũng là lỗi — trước
    29/10/2026 file như vậy qua tiếp nhận rồi làm Bước 4 dừng giữa phiên (rà soát T8-901). Bước 0 dùng chung hàm này."""
    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            try:
                if reader.decrypt('') == 0:
                    return 0, 'PDF có mật khẩu'
            except Exception:  # noqa: BLE001
                return 0, 'PDF có mật khẩu'
        so_trang = len(reader.pages)
    except Exception as e:  # noqa: BLE001
        return 0, f'PDF lỗi: {type(e).__name__}: {e}'
    try:
        with config.PDFIUM_LOCK:
            pdfium.PdfDocument(str(path)).close()
    except Exception as e:  # noqa: BLE001
        return 0, f'PDF lỗi (không dựng được ảnh trang): {type(e).__name__}: {e}'
    return so_trang, ''


def build_manifest(batch_dir, chi=None):
    """Mục manifest cho mọi file trong batch_dir (ho_so/ của phiên). chi: chỉ các file này (đường dẫn trong batch_dir) — tiếp nhận bổ
    sung vào ho_so/ đang có (ingest_bo_sung); cảnh báo trùng mã / trùng nội dung chỉ xét trong các file đó."""
    batch_dir = Path(batch_dir)
    entries = []
    for p in (sorted(batch_dir.rglob('*')) if chi is None else sorted({batch_dir / x for x in chi})):
        if not p.is_file() or p.stem.lower() == 'readme':     # README.md hướng dẫn trong thư mục hồ sơ: bỏ qua, không liệt kê
            continue
        if THU_MUC_ANH_DA_GHEP in p.relative_to(batch_dir).parts:
            continue
        rel = str(p.relative_to(batch_dir))
        e = ManifestEntry(ten_file=p.name, duong_dan=rel, sha256=sha256_of(p), kich_thuoc=p.stat().st_size)
        if p.suffix.lower() != '.pdf':
            e.trang_thai, e.ly_do = 'bo_qua', 'Không phải PDF'
            entries.append(e)
            continue
        ma, loai, ghichu, why = parse_name(p.name)
        e.ma_ho_so, e.loai, e.ghi_chu_ten = ma, loai, ghichu
        if why:
            e.trang_thai, e.ly_do = 'bo_qua', why
            entries.append(e)
            continue
        if ghichu:
            e.canh_bao.append(f'Tên file có hậu tố ghi chú "{ghichu}"; mã hồ sơ lấy là "{ma}"')
        nham = nham_thu_muc(p, batch_dir, ma)
        if nham:
            e.canh_bao.append(nham)
        pages, err = inspect_pdf(p)
        e.so_trang = pages
        if err:
            e.trang_thai, e.ly_do = 'loi', err
        else:
            e.trang_thai = 'ok'
        entries.append(e)

    # Nhiều file cùng mã/loại: giữ đủ, cảnh báo. Trùng nội dung (hash) ở mã khác nhau: cảnh báo, không loại.
    by_key, by_hash = {}, {}
    for e in entries:
        if e.trang_thai in ('ok', 'loi') and e.ma_ho_so:
            by_key.setdefault((e.ma_ho_so, e.loai), []).append(e)
        by_hash.setdefault(e.sha256, []).append(e)
    for (ma, loai), group in by_key.items():
        if len(group) > 1:
            names = [g.ten_file for g in group]
            for g in group:
                g.canh_bao.append(f'Có {len(group)} file cùng mã {ma} loại {loai}: {names}; giữ đủ, không ghi đè')
    for h, group in by_hash.items():
        mas = {g.ma_ho_so for g in group if g.ma_ho_so}
        if len(group) > 1:
            for g in group:
                g.canh_bao.append(f'Nội dung trùng (sha256) với {[x.ten_file for x in group if x is not g]}'
                                  + ('; khác mã hồ sơ, không loại' if len(mas) > 1 else ''))
    return entries


# ----------------------------------------------------------------------------
# Thư mục theo hồ sơ (Bước 0 --sap-xep): <thư mục>/<Mã>/<Mã>-GCN.pdf, <Mã>-GT.pdf
# ----------------------------------------------------------------------------
@loi_rust.choose('ten_thu_muc_ho_so')
def ten_thu_muc_ho_so(ma):
    """Tên thư mục cho một mã hồ sơ: gộp khoảng trắng, bỏ ký tự Windows cấm và ký tự điều khiển, bỏ dấu chấm cuối (Windows tự bỏ → đường
    dẫn lệch, 11/11/2026); giữ khoảng trắng ("CV 300012")."""
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', '', re.sub(r'\s+', ' ', ma)).strip().rstrip('.').strip()


def nham_thu_muc(path, root, ma):
    """Cảnh báo khi PDF nằm trong thư mục con mà tên thư mục khác mã trong tên file; '' nếu đúng chỗ hoặc nằm ngay ở root.
    Mã hồ sơ vẫn lấy theo tên file."""
    parent = Path(path).parent
    if not ma or parent.resolve() == Path(root).resolve() or ten_thu_muc_ho_so(ma) == parent.name:
        return ''
    if is_ho_so_folder_name(parent.name):
        return f'File mang mã "{ma}" nhưng nằm trong thư mục hồ sơ "{parent.name}": kiểm tra file có để nhầm hồ sơ không'
    return ''


def is_ho_so_folder_name(name):
    """Tên thư mục giống một mã hồ sơ (ví dụ "CV 300012", "AA 00100007"): chữ cái rồi số."""
    return bool(re.fullmatch(r'[A-Za-z]{1,3}\s?\d{3,9}', name.strip()))


@loi_rust.choose('ma_tu_thu_muc')
def ma_tu_thu_muc(ten):
    """Tên thư mục dùng làm mã hồ sơ cho file chỉ tên loại bên trong ("GCN.pdf" trong "CV 300012/"): NFC, gộp khoảng trắng; phải có
    chữ số (mã GCN luôn có số sê-ri — thư mục bộ / đơn vị như "Bích Động" không bị nhận nhầm), không ký tự Windows cấm, ≤ 40 ký tự.
    Không dùng được → ''."""
    t = ' '.join(config.nfc(ten).split())
    if (not t or len(t) > 40 or not re.search(r'\d', t) or t != ten_thu_muc_ho_so(t) or t.startswith(('_', '.')) or t.endswith('.')
            or t.split('.')[0].upper() in config._WINDOWS_FORBIDDEN_NAMES):     # COM1… có chữ số nhưng là tên thiết bị Windows (11/11/2026)
        return ''
    return t


def ten_day_du(ten, thu_muc):
    """File chỉ tên loại trong thư mục mang tên mã: ('GCN.pdf', 'CV 300012') → 'CV 300012 - GCN.pdf'; ('GT_2.pdf', …) →
    'CV 300012 - GT_2.pdf'; ('GCN1.pdf', …) → 'CV 300012 - GCN 1.pdf'. Tên đã đủ cú pháp, không phải dạng ngắn, hoặc thư mục không
    giống mã (ma_tu_thu_muc) → None."""
    m = TEN_NGAN_RE.match(config.nfc(ten))
    ma = ma_tu_thu_muc(thu_muc or '')
    if not m or not ma:
        return None
    con = m['con']
    if con and con[0] not in ' -_':
        con = ' ' + con
    moi = f'{ma} - {m["loai"]}{con}{config.nfc(ten)[-4:]}'
    ma2, _, _, why = parse_name(moi)
    return moi if ma2 == ma and not why else None


def ten_dich(rel):
    """Tên file sau khi sắp xếp / tiếp nhận của file ở đường dẫn tương đối rel ('CV 1/GCN.pdf' → 'CV 1 - GCN.pdf'); tên đã đủ thì
    giữ nguyên."""
    *cha, ten = str(rel).replace('\\', '/').split('/')
    return ten_day_du(ten, cha[-1] if cha else '') or ten


# ----------------------------------------------------------------------------
# Ảnh chụp → PDF (02/11/2026, chỉ trên máy): ảnh trong <Mã>/ hoặc tên "<Mã> - GCN 1.jpg" ghép thành "<Mã> - GCN.pdf" / "<Mã> - GT.pdf"
# ----------------------------------------------------------------------------
DUOI_ANH = ('.jpg', '.jpeg', '.png', '.tif', '.tiff')
LY_DO_ANH_KHONG_MA = ('Ảnh không rõ mã hồ sơ — đặt ảnh trong thư mục <Mã>/ hoặc đặt tên "<Mã> - GCN 1.jpg" / "<Mã> - GT 1.jpg"')


def la_anh(ten):
    return str(ten).lower().endswith(DUOI_ANH)


def ma_loai_anh(rel):
    """Ảnh ở đường dẫn tương đối rel → (thư mục <Mã>/ tương đối nơi đặt PDF ghép, mã, loại GCN/GT, lý do). Trong thư mục mang tên mã
    (ma_tu_thu_muc): "GCN 2.jpg" / "GT_1.png" theo loại trong tên, ảnh không ghi loại ("IMG_001.jpg") vào GCN; tên đủ "<Mã> - GT 1.jpg"
    ở bất kỳ đâu theo mã trong tên — thư mục đích chọn như ke_hoach_sap_xep. Không xác định được → ('', '', '', lý do)."""
    *cha, ten = str(rel).replace('\\', '/').split('/')
    goc = config.nfc(ten.rsplit('.', 1)[0])
    ma_tm = ma_tu_thu_muc(cha[-1]) if cha else ''
    m = TEN_NGAN_RE.match(goc + '.pdf')
    if m and ma_tm:
        return '/'.join(cha), ma_tm, m['loai'].upper(), ''
    ma, loai, _, why = parse_name(goc + '.pdf')
    if ma and not why:
        ma = ' '.join(ma.split())
        if cha and cha[-1] == ten_thu_muc_ho_so(ma):
            return '/'.join(cha), ma, loai, ''
        base = list(cha)
        while base and is_ho_so_folder_name(base[-1]):
            base.pop()
        return '/'.join([*base, ten_thu_muc_ho_so(ma)]), ma, loai, ''
    if ma_tm and not loai:
        return '/'.join(cha), ma_tm, 'GCN', ''
    return '', '', '', why if ma and loai else LY_DO_ANH_KHONG_MA


def ke_hoach_ghep_anh(files):
    """Ảnh trong files (đường dẫn tương đối của mọi file trong cây) → ({(thư mục <Mã>/, mã, loại): [ảnh]}, [(ảnh, lý do)] ảnh không
    ghép được). Bỏ _bo_qua/, _anh_da_ghep/, file ẩn / khóa Office."""
    nhom, sai = {}, []
    for rel in sorted(files, key=lambda r: [x.casefold() for x in str(r).replace('\\', '/').split('/')]):
        rel = str(rel).replace('\\', '/')
        *cha, ten = rel.split('/')
        if not la_anh(ten) or THU_MUC_BO_QUA in cha or THU_MUC_ANH_DA_GHEP in cha or ten.startswith(('~$', '.')):
            continue
        tm, ma, loai, why = ma_loai_anh(rel)
        if why:
            sai.append((rel, why))
        else:
            nhom.setdefault((tm, ma, loai), []).append(rel)
    return nhom, sai


def _thu_tu_tu_nhien(ten):
    """Khóa xếp tên theo số tự nhiên: "GCN 2" trước "GCN 10"."""
    return [int(t) if t.isdigit() else t.casefold() for t in re.split(r'(\d+)', Path(ten).stem)]


def _ghep_pdf(anh, dich):
    """Ghép các file ảnh (theo thứ tự) thành một PDF ở dich: xoay theo EXIF, về RGB, mọi trang của TIFF nhiều trang; độ phân giải đặt để
    cạnh dài nhất ≈ khổ A4 (Bước 4 dựng lại ảnh trang ~300 dpi). Không ghi ngày tạo → cùng ảnh ra cùng PDF. → số trang."""
    from PIL import Image, ImageOps, ImageSequence
    trang = []
    for p in anh:
        with Image.open(p) as im:
            for fr in ImageSequence.Iterator(im):
                trang.append(ImageOps.exif_transpose(fr).convert('RGB'))
    if not trang:
        raise ValueError('không có trang nào')
    dpi = max(72.0, max(max(t.size) for t in trang) / 11.69)
    trang[0].save(dich, 'PDF', save_all=True, append_images=trang[1:], resolution=dpi, quality=90,
                  title=Path(dich).name.split('.pdf')[0].lstrip('.'), creationDate=None, modDate=None)
    return len(trang)


ghep_pdf = _ghep_pdf      # dùng ngoài gói: scripts/may_chu/chuyen.py dựng PDF cho hồ sơ chụp từ điện thoại (09/11/2026)


def ghep_anh_cay(root):
    """Ghép ảnh chụp trong cây root (thư mục nguồn của đơn vị) theo ke_hoach_ghep_anh: mỗi nhóm (thư mục <Mã>/, loại) → "<Mã> - GCN.pdf"
    / "<Mã> - GT.pdf" trong thư mục đó, trang xếp theo tên (số tự nhiên); PDF trùng tên: cùng nội dung thì giữ một bản, khác nội dung
    thì lưu thêm "… (2).pdf" (như _dat_file). Ảnh gốc chuyển vào <Mã>/_anh_da_ghep/ (không xóa). Ảnh hỏng → cả nhóm để nguyên chỗ.
    → [(thư mục, PDF tương đối | None, số trang, ghi chú, [ảnh tương đối])] — ghi chú '' là ghép xong không vướng gì."""
    from PIL import Image
    root = Path(root)
    files = [p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and not p.is_symlink()]
    out = []
    for (tm, ma, loai), anh in ke_hoach_ghep_anh(files)[0].items():
        anh = sorted(anh, key=lambda r: _thu_tu_tu_nhien(r.rsplit('/', 1)[-1]))
        d = root / tm
        ten = f'{ten_thu_muc_ho_so(ma)} - {loai}.pdf'
        tam = d / f'.{ten}.part'
        d.mkdir(parents=True, exist_ok=True)
        try:
            n = _ghep_pdf([root / r for r in anh], tam)
        except (OSError, ValueError, Image.DecompressionBombError) as e:
            tam.unlink(missing_ok=True)
            out.append((tm, None, 0, f'không ghép được ({type(e).__name__}: {e}) — ảnh để nguyên chỗ, kiểm tra ảnh hỏng', anh))
            continue
        ghi = []
        pdf = _dat_file(tam, d / ten, True, ghi) or d / ten
        for r in anh:
            _dat_file(root / r, d / THU_MUC_ANH_DA_GHEP / r.rsplit('/', 1)[-1], True, [])
        out.append((tm, pdf.relative_to(root).as_posix(), n, '; '.join(g.replace(tam.name, f'{len(anh)} ảnh', 1) for g in ghi), anh))
    return out


def phan_tich_nguon(files):
    """Nguồn OCR của một đơn vị (đường dẫn tương đối dạng 'Mã/x.pdf' của mọi file trong cây) → ({mã: [đường dẫn]} theo mã trong tên
    file — tên đầy đủ hoặc mã của thư mục, [(đường dẫn, lý do)] tên sai / không phải PDF, [đường dẫn ZIP]). Bỏ _bo_qua/, _anh_da_ghep/,
    README, file khóa Office (~$…), file tạm, file ẩn (tên bắt đầu bằng dấu chấm: file phụ '._…' của máy Mac). Ảnh chụp có mã
    bỏ qua không báo (Bước 4 ghép thành PDF — ghep_anh_cay), ảnh không rõ mã vào danh sách sai."""
    ho_so, sai, zips = {}, [], []
    for rel in sorted(files, key=lambda r: [x.casefold() for x in str(r).replace('\\', '/').split('/')]):
        rel = str(rel).replace('\\', '/')
        *cha, ten = rel.split('/')
        if (THU_MUC_BO_QUA in cha or THU_MUC_ANH_DA_GHEP in cha or ten.startswith(('~$', '.')) or Path(ten).stem.lower() == 'readme'
                or ten.lower().endswith(('.tmp', '.part'))):
            continue
        if ten.lower().endswith('.zip'):
            zips.append(rel)
            continue
        if la_anh(ten):
            if why := ma_loai_anh(rel)[3]:
                sai.append((rel, why))
            continue
        if not ten.lower().endswith('.pdf'):
            sai.append((rel, 'Không phải PDF'))
            continue
        ma, _, _, why = parse_name(ten_dich(rel))
        if not ma or why:
            sai.append((rel, why or 'Sai cú pháp tên file'))
            continue
        ho_so.setdefault(' '.join(ma.split()), []).append(rel)
    return ho_so, sai, zips


def sap_xep_ho_so(folder):
    """Chuyển PDF nằm ngay trong folder vào folder/<Mã>/ (giữ tên gốc, không sửa nội dung; không đụng thư mục con, ZIP).
    Tên sai cú pháp giữ nguyên chỗ. Đích đã có file: cùng nội dung thì để nguyên bản ở ngoài, khác nội dung thì không ghi đè.
    → [(tên file, tên thư mục đích hoặc None, ghi chú)]; ghi chú '' nghĩa là đã chuyển."""
    folder = Path(folder)
    out = []
    for p in sorted(folder.iterdir()):
        if not p.is_file() or p.is_symlink() or p.suffix.lower() != '.pdf':
            continue
        ma, _, _, why = parse_name(p.name)
        if not ma:
            out.append((p.name, None, why))
            continue
        sub = ten_thu_muc_ho_so(ma)
        target = folder / sub / p.name
        if target.exists():
            same = sha256_of(target) == sha256_of(p)
            out.append((p.name, sub, 'đã có file cùng nội dung trong thư mục hồ sơ, để nguyên bản ở ngoài' if same
                        else 'thư mục hồ sơ đã có file cùng tên KHÁC nội dung, không ghi đè — kiểm tra tay'))
            continue
        target.parent.mkdir(exist_ok=True)
        shutil.move(str(p), str(target))
        out.append((p.name, sub, ''))
    return out


def group_by_ho_so(entries):
    """{mã hồ sơ: {'GCN': [entry...], 'GT': [entry...]}} chỉ với file trạng thái ok."""
    groups = {}
    for e in entries:
        if e.trang_thai == 'ok' and e.loai in OCR_TYPES:
            groups.setdefault(e.ma_ho_so, {'GCN': [], 'GT': []})[e.loai].append(e)
    return groups


def manifest_to_dicts(entries):
    return [asdict(e) for e in entries]


def ingest(source, ho_so_dir):
    """
    Tiếp nhận ZIP hoặc thư mục (PDF rời, thư mục con, ZIP bên trong) → ho_so/ của đợt (dot/<mã đợt>/ho_so/<Mã>/<tên file>),
    không còn bản sao trung gian. Trả (ho_so_dir, manifest entries); paths trong manifest tính từ ho_so_dir.
    ZIP bị từ chối → mục manifest 'loi'; file trùng nội dung bị bỏ / trùng tên khác nội dung được đổi tên → ghi vào cảnh báo.
    """
    source, dest = Path(source), Path(ho_so_dir)
    if not source.exists():
        raise SystemExit(f'✗ Không thấy nguồn {source}')
    ghi_chu, rejected = [], []
    if source.is_file() and source.suffix.lower() == '.zip':
        if dest.exists() and any(dest.iterdir()):
            raise SystemExit(f'✗ Thư mục đích đã có dữ liệu, không ghi đè: {dest}')
        errors = check_zip(source)
        if errors:
            raise SystemExit('✗ ZIP bị từ chối:\n  - ' + '\n  - '.join(errors))
        tam = dest / _THU_MUC_GIAI_NEN_TAM / source.stem
        extract_zip(source, tam)
        rejected = _xep_cay_vao(tam, dest, ghi_chu, move=True)
    elif source.is_dir():
        _, rejected, ghi_chu = copy_folder(source, dest)
    else:
        raise SystemExit('✗ Nguồn phải là file .zip hoặc thư mục')
    # Không cho phép file thực thi lẫn trong batch được chạy; chỉ cảnh báo tồn tại
    entries = build_manifest(dest)
    for e in entries:
        if Path(e.ten_file).suffix.lower() in ('.exe', '.bat', '.cmd', '.ps1', '.vbs', '.js', '.py', '.lnk'):
            e.canh_bao.append('File thực thi/script trong batch — không được chạy')
    for r in rejected:
        entries.append(ManifestEntry(ten_file=Path(r['zip']).name, duong_dan=r['zip'], trang_thai='loi',
                                     ly_do='ZIP bị từ chối: ' + '; '.join(r['ly_do'])))
    for note in ghi_chu:
        ten = note.split(':', 1)[0]
        e = next((x for x in entries if x.ten_file == ten), None)
        if e is not None:
            e.canh_bao.append(note)
        else:
            entries.append(ManifestEntry(ten_file=ten, duong_dan='', trang_thai='bo_qua', ly_do=note))
    return dest, entries


def ingest_bo_sung(source, ho_so_dir, chi_tep):
    """OCR theo đơn vị: tiếp nhận CHỈ các file chi_tep (đường dẫn tương đối trong thư mục nguồn source — hồ sơ chưa OCR) vào ho_so/
    ĐANG CÓ của phiên (không đòi thư mục rỗng như ingest): mỗi file → ho_so/<Mã>/<tên đầy đủ> (ten_dich). Đích đã có cùng nội dung
    (lần trước hồ sơ lỗi khi OCR, đã có bản sao) thì dùng luôn; khác nội dung → thêm hậu tố (2) và cảnh báo như ingest. Manifest chỉ
    lập cho các file này. → (ho_so_dir, entries)."""
    source, dest = Path(source), Path(ho_so_dir)
    dest.mkdir(parents=True, exist_ok=True)
    ghi_chu, dat = [], []
    for rel in sorted(set(chi_tep), key=lambda r: [x.casefold() for x in str(r).replace('\\', '/').split('/')]):
        src = source / rel
        target = _dich_theo_ho_so(dest, rel)
        if target.exists() and sha256_of(target) == sha256_of(src):
            dat.append(target)
            continue
        t = _dat_file(src, target, False, ghi_chu)
        if t is not None:
            dat.append(t)
    entries = build_manifest(dest, chi=[p.relative_to(dest) for p in dat])
    for note in ghi_chu:
        ten = note.split(':', 1)[0]
        e = next((x for x in entries if x.ten_file == ten), None)
        (e.canh_bao.append(note) if e is not None
         else entries.append(ManifestEntry(ten_file=ten, duong_dan='', trang_thai='bo_qua', ly_do=note)))
    return dest, entries


# ----------------------------------------------------------------------------
# Tải lên từ giao diện (luu_tai_len) → dau_vao/ho_so_quet/<đơn vị>/<Mã>/
# ----------------------------------------------------------------------------
LOI_LOAI_TAI_LEN = 'chỉ nhận PDF hoặc ZIP'
LOI_LOAI_TAI_LEN_ANH = 'chỉ nhận PDF, ảnh (JPG, PNG, TIF) hoặc ZIP'


def dich_tai_len(ten, anh=False):
    """Tên file người tải lên — có thể kèm đường dẫn tương đối khi tải cả thư mục ('Đợt 3/CV 1/GCN.pdf') hay là file trong ZIP —
    → (đường dẫn trong thư mục đơn vị '<Mã>/<tên đầy đủ>' | None, lý do từ chối). Mã lấy theo tên file đúng cú pháp
    (<Mã> - GCN.pdf / <Mã> - GT.pdf, có hậu tố ghi chú) hoặc, với file chỉ tên loại (GCN*.pdf / GT*.pdf), theo tên thư mục chứa nó.
    Thư mục trung gian khác bị bỏ: hồ sơ luôn nằm ngay dưới thư mục đơn vị. anh (chế độ máy): nhận cả ảnh chụp — mã theo ma_loai_anh
    (thư mục <Mã>/ chứa ảnh hoặc tên "<Mã> - GCN 1.jpg"), giữ tên ảnh: '<Mã>/<tên ảnh>' (ghep_anh_cay ghép sau)."""
    phan = [config.nfc(x) for x in str(ten).replace('\\', '/').split('/')]
    phan = [x for x in phan if x and x != '.']
    if not phan or '..' in phan:
        return None, f'đường dẫn không hợp lệ: {ten}'
    tep = phan[-1]
    if anh and la_anh(tep) and not (tep.startswith('.') or '__MACOSX' in phan):
        _, ma, _, why = ma_loai_anh('/'.join(phan[-2:]))
        sub = ten_thu_muc_ho_so(ma) if ma else ''
        if why or not sub or sub.endswith('.') or re.search(r'[\\/:*?"<>|\x00-\x1f]', tep):
            return None, why or 'tên ảnh có ký tự không dùng được'
        return f'{sub}/{tep}', ''
    if not tep.lower().endswith('.pdf'):
        return None, LOI_LOAI_TAI_LEN_ANH if anh else LOI_LOAI_TAI_LEN
    if tep.startswith('.') or '__MACOSX' in phan:
        return None, 'file ẩn / file phụ của máy Mac (tên bắt đầu bằng dấu chấm) — bỏ qua'
    cha = phan[-2] if len(phan) > 1 else ''
    moi = ten_day_du(tep, cha) or tep
    ma, _, _, why = parse_name(moi)
    sub = ten_thu_muc_ho_so(ma) if ma else ''
    if (not ma or why) and moi == tep and TEN_NGAN_RE.match(tep):    # "GCN.pdf" không có thư mục <Mã>/: báo đúng nguyên nhân (RV-5)
        return None, ((f'file chỉ tên loại nằm trong thư mục "{cha}" không giống mã hồ sơ (mã GCN có chữ số)' if cha else
                       'file chỉ tên loại mà không có thư mục <Mã>/ chứa nó — kéo thả thư mục KHÔNG giữ tên thư mục, '
                       'hãy chọn cả thư mục bằng nút 📎 → Chọn Thư mục')
                      + ' — không biết mã hồ sơ; hoặc đổi tên thành "<Mã> - GCN.pdf" / "<Mã> - GT.pdf"')
    if not ma or why or not sub or sub.endswith('.') or re.search(r'[\\/:*?"<>|\x00-\x1f]', moi):
        return None, ('tên file không đúng cú pháp <Mã> - GCN.pdf / <Mã> - GT.pdf (hoặc GCN*.pdf / GT*.pdf trong thư mục <Mã>/): '
                      + (why or 'tên có ký tự không dùng được'))
    return f'{sub}/{moi}', ''


def tep_tai_len(tep, anh=False):
    """[(tên, bytes)] người tải lên → lần lượt (tên hiện, đường dẫn trong thư mục đơn vị | None, lý do, bytes | None): PDF / file trong
    thư mục theo dich_tai_len (anh: nhận cả ảnh chụp); ZIP được kiểm (check_zip: đường dẫn tuyệt đối, '..', symlink, quá
    lớn, zip bomb) rồi mở trong bộ nhớ, từng PDF bên trong như file tải lên kèm đường dẫn trong ZIP ('<tên zip>/<đường dẫn>'). Sinh dần
    (một file bên trong ZIP mỗi lần)."""
    import io
    for ten, nd in tep:
        ten = config.nfc(str(ten).replace('\\', '/')).strip('/')
        if not ten.lower().endswith('.zip'):
            dich, ly_do = dich_tai_len(ten, anh)
            yield ten, dich, ly_do, nd if dich else None
            continue
        try:
            loi = check_zip(io.BytesIO(nd))
        except (zipfile.BadZipFile, OSError, ValueError) as e:
            yield ten, None, f'ZIP hỏng, không mở được ({type(e).__name__})', None
            continue
        if loi:
            yield ten, None, 'ZIP bị từ chối: ' + '; '.join(loi), None
            continue
        with zipfile.ZipFile(io.BytesIO(nd)) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                trong = f'{ten}/{config.nfc(info.filename)}'
                if info.filename.lower().endswith('.zip'):
                    yield trong, None, 'ZIP nằm trong ZIP không được mở — giải nén ra rồi tải lại', None
                    continue
                dich, ly_do = dich_tai_len(info.filename, anh)
                yield trong, dich, ly_do, z.read(info) if dich else None


GHI_CHU_GHEP = 'ghép ảnh thành PDF'


def luu_tai_len(tep, thu_muc):
    """Chế độ máy: [(tên, bytes)] từ giao diện → folder (dau_vao/ho_so_quet/<đơn vị>/) theo tep_tai_len (nhận cả ảnh chụp); không ghi
    đè: đích đã có cùng nội dung → bỏ qua (ghi chú), khác nội dung → từ chối. Đích chỉ khác hoa/thường với file đã có (NTFS coi là một)
    cũng là "đã có". Có ảnh vừa nhận → ghép ngay (ghep_anh_cay), mỗi PDF ghép thêm một mục (tên hiện '<n> ảnh → <PDF>', đường dẫn PDF,
    ghi chú bắt đầu bằng GHI_CHU_GHEP); ghép lỗi → mục không có đường dẫn kèm lý do.
    → [(tên hiện, đường dẫn đã ghi | None, ghi chú)]."""
    thu_muc, out = Path(thu_muc), []
    co_anh = False
    for ten, dich, ly_do, nd in tep_tai_len(tep, anh=True):
        if not dich:
            out.append((ten, None, ly_do))
            continue
        p = thu_muc / dich
        cu = p.parent / THU_MUC_ANH_DA_GHEP / p.name
        if la_anh(p.name) and cu.exists() and hashlib.sha256(nd).hexdigest() == sha256_of(cu):
            out.append((ten, None, 'ảnh này đã ghép thành PDF từ trước (cùng nội dung) — bỏ qua'))
            continue
        if p.exists():
            same = hashlib.sha256(nd).hexdigest() == sha256_of(p)
            out.append((ten, None, 'đã có file này (cùng nội dung) — bỏ qua' if same
                        else f'đã có {p.parent.name}/{p.name} KHÁC nội dung — không đè; đổi tên (hậu tố ghi chú, ví dụ "_2") rồi tải lại'))
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        tam = p.with_name(p.name + '.part')
        try:
            tam.write_bytes(nd)
            os.replace(tam, p)
        except BaseException:
            tam.unlink(missing_ok=True)
            raise
        out.append((ten, p, ''))
        co_anh = co_anh or la_anh(p.name)
    if co_anh:
        for tm, pdf, n, note, anh in ghep_anh_cay(thu_muc):
            out.append((f'{len(anh)} ảnh → {pdf or tm + "/"}', thu_muc / pdf if pdf else None,
                        f'{GHI_CHU_GHEP} ({n} trang)' + (f' — {note}' if note else '') if pdf else note))
    return out


def thu_muc_ho_so_ket_qua(dot_dir, ma):
    """Thư mục của một hồ sơ trong đợt: dot/<mã đợt>/ho_so/<Mã>/ (bản sao PDF + ảnh trang + <Mã>.json)."""
    return Path(dot_dir) / 'ho_so' / ten_thu_muc_ho_so(ma)


def tim_json_ho_so(dot_dir):
    """Mọi JSON hồ sơ của đợt: ho_so/<Mã>/*.json (cấu trúc mới) — đợt cũ không còn ho_so/*.json phẳng thì rỗng. Bỏ file tên bắt đầu
    bằng '_' (_xong.json, _tk.json của phiên nhiều máy cũ; safe_stem không bao giờ ra tên như vậy)."""
    d = Path(dot_dir) / 'ho_so'
    if not d.exists():
        return []
    moi = sorted(p for p in d.glob('*/*.json') if p.parent.name != THU_MUC_BO_QUA and not p.name.startswith('_'))
    return moi or sorted(d.glob('*.json'))


def ke_hoach_sap_xep(files, bam):
    """Kế hoạch của sap_xep_cay, thuần. files: đường dẫn tương
    đối dạng 'bộ/x.pdf' của MỌI file trong cây (để biết đích đã có chưa); bam(rel) → băm nội dung, chỉ gọi khi đích trùng tên.
    → [(rel, thư mục đích tương đối hoặc None, ghi chú)] như sap_xep_cay; ghi chú '' là một lần dời rel → <đích>/<ten_dich(rel)>,
    theo đúng thứ tự phải làm (file dời trước có thể làm đích của file sau đã có). File chỉ tên loại trong thư mục <Mã>/ ("GCN.pdf")
    được đổi tên tại chỗ thành tên đầy đủ: đích là chính thư mục đó."""
    hien = {r.casefold(): r for r in files}           # đường dẫn sau các lần dời đã lập → đường dẫn gốc của file ở đó (NTFS, Drive
    out = []                                          # không phân biệt hoa/thường)
    for rel in sorted((r for r in files if r.lower().endswith('.pdf')), key=lambda r: [x.casefold() for x in r.split('/')]):
        *cha, ten = rel.split('/')
        if THU_MUC_BO_QUA in cha:
            continue
        moi = ten_dich(rel)
        ma, _, _, why = parse_name(moi)
        if not ma or why:
            out.append((rel, None, why))
            continue
        if cha and cha[-1] == ten_thu_muc_ho_so(ma):
            if moi == ten:
                continue                               # đã nằm trong thư mục mang đúng mã của nó
            sub = '/'.join(cha)                        # "GCN.pdf" trong <Mã>/ → đổi tên tại chỗ
        else:
            base = list(cha)
            while base and is_ho_so_folder_name(base[-1]):
                base.pop()
            sub = '/'.join([*base, ten_thu_muc_ho_so(ma)])
        dich = f'{sub}/{moi}'.casefold()
        if dich in hien:
            same = bam(hien[dich]) == bam(rel)
            out.append((rel, sub, 'đã có file cùng nội dung trong thư mục hồ sơ, để nguyên bản ở ngoài' if same
                        else 'thư mục hồ sơ đã có file cùng tên KHÁC nội dung, không ghi đè — kiểm tra tay'))
            continue
        hien[dich] = hien.pop(rel.casefold())
        out.append((rel, sub, ''))
    return out


def sap_xep_cay(root):
    """Như sap_xep_ho_so nhưng cho cả cây: mọi PDF tên hợp lệ chưa nằm đúng <Mã>/ được chuyển vào <Mã>/ đặt tại thư mục
    "bộ" gần nhất (tổ tiên đầu tiên không mang tên kiểu mã hồ sơ) — PDF rời trong thư mục bộ → <bộ>/<Mã>/, file để nhầm trong
    thư mục hồ sơ khác → ra <Mã>/ đúng của nó; file chỉ tên loại trong <Mã>/ ("GCN.pdf") đổi tên tại chỗ thành "<Mã> - GCN.pdf"
    (ten_dich). Tên sai để nguyên; trùng tên: cùng nội dung để nguyên bản cũ, khác thì không ghi đè.
    → [(đường dẫn tương đối của file, đường dẫn tương đối thư mục đích hoặc None, ghi chú)] — ghi chú '' nghĩa là đã chuyển.
    Đường dẫn dạng 'bộ/x.pdf'; kế hoạch: ke_hoach_sap_xep."""
    root = Path(root)
    files = [p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and not p.is_symlink()]
    out = ke_hoach_sap_xep(files, lambda r: sha256_of(root / r))
    for rel, sub, note in out:
        if sub and not note:
            target = root / sub / ten_dich(rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(root / rel), str(target))
    return out


def safe_stem(ma):
    """Tên file an toàn cho ho_so/<mã>.json từ mã hồ sơ ("AA 00100007" → "AA_00100007")."""
    return re.sub(r'[\\/:*?"<>|\s]+', '_', ma).strip('_') or 'khong_ma'


def quick_env_check():
    return {
        'tesseract': str(config.find_tesseract() or ''),
        'tessdata': str(config.TESSDATA_DIR) if (config.TESSDATA_DIR / 'vie.traineddata').exists() else '',
        'libreoffice': str(config.find_libreoffice() or ''),
        'cwd_trusted': os.getcwd(),
    }


# ---------------------------------------------------------------- sửa tên file theo nội dung (skill OCR Việt Yên, 16/12/2026)
UUID_RE = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', re.IGNORECASE)


def ke_hoach_sua_ten_theo_noi_dung(muc, ma_excel=None):
    """Kế hoạch sửa tên theo nội dung thật, KHÔNG tự đổi file: muc = [{'ten_file','loai_ruot' ('GCN'|'GT'|'CCCD'|''),
    'ma_doc' (mã đọc trên phôi), 'sha256'}]; ma_excel = tập mã trong Excel địa chính (None = không đối chiếu).
    Quy tắc: bỏ UUID Android khỏi tên; hậu tố GCN mà ruột là CCCD/GT → chuyển loại GT; tên đích trùng mà
    khác nội dung → giữ hậu tố _CAN_SOAT_n; mã đọc trên phôi lệch Excel → dừng gán (ten_moi None, can_soat).
    → [{'ten_cu','ten_moi'|None,'ly_do','can_soat'}]."""
    ma_excel_chuan = {re.sub(r'[^A-Z0-9]', '', str(m).upper()) for m in ma_excel} if ma_excel is not None else None
    da_dung = {}
    out = []
    for m in muc:
        ten = str(m.get('ten_file') or '')
        goc, duoi = Path(ten).stem, Path(ten).suffix or '.pdf'
        ly_do = []
        sach = UUID_RE.sub('', goc).strip(' -_')
        if sach != goc:
            ly_do.append('bỏ UUID Android khỏi tên')
        loai_ten = (NAME_RE.match(ten).group('loai').upper() if NAME_RE.match(ten) else '')
        ruot = str(m.get('loai_ruot') or '').upper()
        loai = 'GT' if ruot in ('CCCD', 'GT') else ruot or loai_ten
        if loai_ten == 'GCN' and loai == 'GT':
            ly_do.append('hậu tố GCN nhưng ruột là CCCD/GT → chuyển GT')
        ma_doc = re.sub(r'[^A-Z0-9]', '', str(m.get('ma_doc') or '').upper())
        if ma_doc and ma_excel_chuan is not None and ma_doc not in ma_excel_chuan:
            out.append({'ten_cu': ten, 'ten_moi': None, 'can_soat': True,
                        'ly_do': f'mã đọc trên phôi {m.get("ma_doc")} lệch Excel địa chính — dừng gán, cần soát'})
            continue
        ma = str(m.get('ma_doc') or '').strip() or (NAME_RE.match(ten).group('ma').strip() if NAME_RE.match(ten) else sach)
        ten_moi = f'{ma}-{loai}{duoi}' if ma and loai else f'{sach or goc}{duoi}'
        khoa = ten_moi.casefold()
        if khoa in da_dung and da_dung[khoa] != m.get('sha256'):
            n = 1
            while f'{Path(ten_moi).stem}_CAN_SOAT_{n}{duoi}'.casefold() in da_dung:
                n += 1
            ten_moi = f'{Path(ten_moi).stem}_CAN_SOAT_{n}{duoi}'
            ly_do.append('tên trùng khác nội dung → giữ _CAN_SOAT')
            khoa = ten_moi.casefold()
        da_dung[khoa] = m.get('sha256')
        out.append({'ten_cu': ten, 'ten_moi': ten_moi, 'can_soat': any('CAN_SOAT' in x for x in ly_do),
                    'ly_do': '; '.join(ly_do) or 'giữ nguyên'})
    return out
