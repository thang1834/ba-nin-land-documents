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
SHORT_NAME_RE = re.compile(r'^(?P<loai>GCN|GT)(?![^\W\d_])(?P<con>.*?)\s*\.pdf$', re.IGNORECASE)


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
    written = 0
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
                    written += len(khuc)
                    if written > config.ZIP_MAX_TOTAL_BYTES:
                        raise SystemExit('✗ ZIP giải nén vượt trần dung lượng')
                    out.write(khuc)
    return dest


SKIPPED_FOLDERS = '_bo_qua'          # trong ho_so/ của đợt: file không phải PDF hoặc tên sai cú pháp, giữ đường dẫn tương đối để tra lại
MERGED_IMAGE_FOLDER = '_anh_da_ghep'   # trong <Mã>/ của nguồn: ảnh gốc đã ghép thành PDF (ghep_anh_cay) — không đọc lại, không OCR
_TEMP_EXTRACT_FOLDER = '_giai_nen_tam'


def _destination_by_dossier(dest, rel):
    """Chỗ đặt một file trong ho_so/ của đợt: PDF tên hợp lệ → <Mã>/<tên> (file chỉ tên loại trong thư mục <Mã>/ → tên đầy đủ,
    ten_dich); còn lại → _bo_qua/<đường dẫn tương đối>."""
    rel = Path(rel)
    if rel.suffix.lower() == '.pdf':
        name = destination_name(rel.as_posix())
        code, _, _, why = parse_name(name)
        if not why:
            return dest / dossier_folder_name(code) / name
    return dest / SKIPPED_FOLDERS / rel


def _place_file(src_file, target, move, note):
    """Chép/di chuyển một file vào target; trùng tên: cùng nội dung thì bỏ (ghi chú), khác nội dung thì thêm hậu tố (2), (3)…"""
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if sha256_of(target) == sha256_of(src_file):
            note.append(f'{src_file.name}: trùng nội dung với file đã có trong {target.parent.name}/, chỉ giữ một bản')
            if move:
                src_file.unlink()
            return None
        n = 2
        while True:
            cand = target.with_name(f'{target.stem} ({n}){target.suffix}')
            if not cand.exists():
                break
            n += 1
        note.append(f'{src_file.name}: trùng tên nhưng KHÁC nội dung với file đã có trong {target.parent.name}/, lưu thành {cand.name} — kiểm tra tay')
        target = cand
    if move:
        shutil.move(str(src_file), str(target))
    else:
        shutil.copy2(src_file, target)
    return target


def _arrange_tree_into(src, dest, note, move=False):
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
            temp = dest / _TEMP_EXTRACT_FOLDER / rel.with_suffix('')
            extract_zip(p, temp)
            rejected += _arrange_tree_into(temp, dest, note, move=True)
            continue
        _place_file(p, _destination_by_dossier(dest, rel), move, note)
    temp_root = dest / _TEMP_EXTRACT_FOLDER
    if temp_root.exists():
        shutil.rmtree(temp_root, ignore_errors=True)
    return rejected


def copy_folder(src, dest):
    """Sao chép thư mục nguồn (PDF rời, thư mục con, ZIP bên trong) vào thư mục ho_so/ mới rỗng của đợt, xếp sẵn theo
    <Mã>/<tên file>; file không phải PDF hoặc tên sai vào _bo_qua/. ZIP bị từ chối thì ghi lại lý do, không dừng cả đợt.
    → (dest, rejected, ghi_chu)."""
    src, dest = Path(src), Path(dest)
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f'✗ Thư mục đích đã có dữ liệu, không ghi đè: {dest}')
    dest.mkdir(parents=True, exist_ok=True)
    note = []
    rejected = _arrange_tree_into(src, dest, note)
    return dest, rejected, note


# ----------------------------------------------------------------------------
# Tên file và manifest
# ----------------------------------------------------------------------------
def parse_name(name):
    """→ (ma, loai, ghichu, ly_do). ly_do khác '' khi tên không hợp lệ cho OCR."""
    m = NAME_RE.match(name)
    if not m:
        return '', '', '', 'Sai cú pháp tên file (cần <Mã hồ sơ>-GCN.pdf hoặc <Mã hồ sơ>-GT.pdf)'
    code = m.group('ma').strip()
    kind = m.group('loai').upper()
    ghichu = (m.group('ghichu') or '').strip()
    if not code:
        return '', kind, ghichu, 'Thiếu mã hồ sơ trước dấu "-"'
    if kind not in OCR_TYPES:
        return code, kind, ghichu, f'Loại tài liệu {kind} không thuộc phạm vi OCR (chỉ GCN/GT)'
    return code, kind, ghichu, ''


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
        page_number = len(reader.pages)
    except Exception as e:  # noqa: BLE001
        return 0, f'PDF lỗi: {type(e).__name__}: {e}'
    try:
        with config.PDFIUM_LOCK:
            pdfium.PdfDocument(str(path)).close()
    except Exception as e:  # noqa: BLE001
        return 0, f'PDF lỗi (không dựng được ảnh trang): {type(e).__name__}: {e}'
    return page_number, ''


def build_manifest(batch_dir, only=None):
    """Mục manifest cho mọi file trong batch_dir (ho_so/ của phiên). chi: chỉ các file này (đường dẫn trong batch_dir) — tiếp nhận bổ
    sung vào ho_so/ đang có (ingest_bo_sung); cảnh báo trùng mã / trùng nội dung chỉ xét trong các file đó."""
    batch_dir = Path(batch_dir)
    entries = []
    for p in (sorted(batch_dir.rglob('*')) if only is None else sorted({batch_dir / x for x in only})):
        if not p.is_file() or p.stem.lower() == 'readme':     # README.md hướng dẫn trong thư mục hồ sơ: bỏ qua, không liệt kê
            continue
        if MERGED_IMAGE_FOLDER in p.relative_to(batch_dir).parts:
            continue
        rel = str(p.relative_to(batch_dir))
        e = ManifestEntry(ten_file=p.name, duong_dan=rel, sha256=sha256_of(p), kich_thuoc=p.stat().st_size)
        if p.suffix.lower() != '.pdf':
            e.trang_thai, e.ly_do = 'bo_qua', 'Không phải PDF'
            entries.append(e)
            continue
        code, kind, ghichu, why = parse_name(p.name)
        e.ma_ho_so, e.loai, e.ghi_chu_ten = code, kind, ghichu
        if why:
            e.trang_thai, e.ly_do = 'bo_qua', why
            entries.append(e)
            continue
        if ghichu:
            e.canh_bao.append(f'Tên file có hậu tố ghi chú "{ghichu}"; mã hồ sơ lấy là "{code}"')
        wrong = wrong_folder(p, batch_dir, code)
        if wrong:
            e.canh_bao.append(wrong)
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
    for (code, kind), group in by_key.items():
        if len(group) > 1:
            names = [g.ten_file for g in group]
            for g in group:
                g.canh_bao.append(f'Có {len(group)} file cùng mã {code} loại {kind}: {names}; giữ đủ, không ghi đè')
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
def dossier_folder_name(code):
    """Tên thư mục cho một mã hồ sơ: gộp khoảng trắng, bỏ ký tự Windows cấm và ký tự điều khiển, bỏ dấu chấm cuối (Windows tự bỏ → đường
    dẫn lệch, 11/11/2026); giữ khoảng trắng ("CV 300012")."""
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', '', re.sub(r'\s+', ' ', code)).strip().rstrip('.').strip()


def wrong_folder(path, root, code):
    """Cảnh báo khi PDF nằm trong thư mục con mà tên thư mục khác mã trong tên file; '' nếu đúng chỗ hoặc nằm ngay ở root.
    Mã hồ sơ vẫn lấy theo tên file."""
    parent = Path(path).parent
    if not code or parent.resolve() == Path(root).resolve() or dossier_folder_name(code) == parent.name:
        return ''
    if is_dossier_folder_name(parent.name):
        return f'File mang mã "{code}" nhưng nằm trong thư mục hồ sơ "{parent.name}": kiểm tra file có để nhầm hồ sơ không'
    return ''


def is_dossier_folder_name(name):
    """Tên thư mục giống một mã hồ sơ (ví dụ "CV 300012", "AA 00100007"): chữ cái rồi số."""
    return bool(re.fullmatch(r'[A-Za-z]{1,3}\s?\d{3,9}', name.strip()))


@loi_rust.choose('ma_tu_thu_muc')
def code_from_folder(name):
    """Tên thư mục dùng làm mã hồ sơ cho file chỉ tên loại bên trong ("GCN.pdf" trong "CV 300012/"): NFC, gộp khoảng trắng; phải có
    chữ số (mã GCN luôn có số sê-ri — thư mục bộ / đơn vị như "Bích Động" không bị nhận nhầm), không ký tự Windows cấm, ≤ 40 ký tự.
    Không dùng được → ''."""
    t = ' '.join(config.nfc(name).split())
    if (not t or len(t) > 40 or not re.search(r'\d', t) or t != dossier_folder_name(t) or t.startswith(('_', '.')) or t.endswith('.')
            or t.split('.')[0].upper() in config._WINDOWS_FORBIDDEN_NAMES):     # COM1… có chữ số nhưng là tên thiết bị Windows (11/11/2026)
        return ''
    return t


def full_name(name, folder):
    """File chỉ tên loại trong thư mục mang tên mã: ('GCN.pdf', 'CV 300012') → 'CV 300012 - GCN.pdf'; ('GT_2.pdf', …) →
    'CV 300012 - GT_2.pdf'; ('GCN1.pdf', …) → 'CV 300012 - GCN 1.pdf'. Tên đã đủ cú pháp, không phải dạng ngắn, hoặc thư mục không
    giống mã (ma_tu_thu_muc) → None."""
    m = SHORT_NAME_RE.match(config.nfc(name))
    code = code_from_folder(folder or '')
    if not m or not code:
        return None
    remaining = m['con']
    if remaining and remaining[0] not in ' -_':
        remaining = ' ' + remaining
    new_name = f'{code} - {m["loai"]}{remaining}{config.nfc(name)[-4:]}'
    code_2, _, _, why = parse_name(new_name)
    return new_name if code_2 == code and not why else None


def destination_name(rel):
    """Tên file sau khi sắp xếp / tiếp nhận của file ở đường dẫn tương đối rel ('CV 1/GCN.pdf' → 'CV 1 - GCN.pdf'); tên đã đủ thì
    giữ nguyên."""
    *cha, name = str(rel).replace('\\', '/').split('/')
    return full_name(name, cha[-1] if cha else '') or name


# ----------------------------------------------------------------------------
# Ảnh chụp → PDF (02/11/2026, chỉ trên máy): ảnh trong <Mã>/ hoặc tên "<Mã> - GCN 1.jpg" ghép thành "<Mã> - GCN.pdf" / "<Mã> - GT.pdf"
# ----------------------------------------------------------------------------
IMAGE_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.tif', '.tiff')
NO_CODE_IMAGE_REASON = ('Ảnh không rõ mã hồ sơ — đặt ảnh trong thư mục <Mã>/ hoặc đặt tên "<Mã> - GCN 1.jpg" / "<Mã> - GT 1.jpg"')


def is_image(name):
    return str(name).lower().endswith(IMAGE_EXTENSIONS)


def image_type_code(rel):
    """Ảnh ở đường dẫn tương đối rel → (thư mục <Mã>/ tương đối nơi đặt PDF ghép, mã, loại GCN/GT, lý do). Trong thư mục mang tên mã
    (ma_tu_thu_muc): "GCN 2.jpg" / "GT_1.png" theo loại trong tên, ảnh không ghi loại ("IMG_001.jpg") vào GCN; tên đủ "<Mã> - GT 1.jpg"
    ở bất kỳ đâu theo mã trong tên — thư mục đích chọn như ke_hoach_sap_xep. Không xác định được → ('', '', '', lý do)."""
    *cha, name = str(rel).replace('\\', '/').split('/')
    corner = config.nfc(name.rsplit('.', 1)[0])
    tm_code = code_from_folder(cha[-1]) if cha else ''
    m = SHORT_NAME_RE.match(corner + '.pdf')
    if m and tm_code:
        return '/'.join(cha), tm_code, m['loai'].upper(), ''
    code, kind, _, why = parse_name(corner + '.pdf')
    if code and not why:
        code = ' '.join(code.split())
        if cha and cha[-1] == dossier_folder_name(code):
            return '/'.join(cha), code, kind, ''
        base = list(cha)
        while base and is_dossier_folder_name(base[-1]):
            base.pop()
        return '/'.join([*base, dossier_folder_name(code)]), code, kind, ''
    if tm_code and not kind:
        return '/'.join(cha), tm_code, 'GCN', ''
    return '', '', '', why if code and kind else NO_CODE_IMAGE_REASON


def image_merge_plan(files):
    """Ảnh trong files (đường dẫn tương đối của mọi file trong cây) → ({(thư mục <Mã>/, mã, loại): [ảnh]}, [(ảnh, lý do)] ảnh không
    ghép được). Bỏ _bo_qua/, _anh_da_ghep/, file ẩn / khóa Office."""
    group, wrong = {}, []
    for rel in sorted(files, key=lambda r: [x.casefold() for x in str(r).replace('\\', '/').split('/')]):
        rel = str(rel).replace('\\', '/')
        *cha, name = rel.split('/')
        if not is_image(name) or SKIPPED_FOLDERS in cha or MERGED_IMAGE_FOLDER in cha or name.startswith(('~$', '.')):
            continue
        tm, code, kind, why = image_type_code(rel)
        if why:
            wrong.append((rel, why))
        else:
            group.setdefault((tm, code, kind), []).append(rel)
    return group, wrong


def _natural_order(name):
    """Khóa xếp tên theo số tự nhiên: "GCN 2" trước "GCN 10"."""
    return [int(t) if t.isdigit() else t.casefold() for t in re.split(r'(\d+)', Path(name).stem)]


def _merge_pdf(image, destination):
    """Ghép các file ảnh (theo thứ tự) thành một PDF ở dich: xoay theo EXIF, về RGB, mọi trang của TIFF nhiều trang; độ phân giải đặt để
    cạnh dài nhất ≈ khổ A4 (Bước 4 dựng lại ảnh trang ~300 dpi). Không ghi ngày tạo → cùng ảnh ra cùng PDF. → số trang."""
    from PIL import Image, ImageOps, ImageSequence
    page = []
    for p in image:
        with Image.open(p) as im:
            for fr in ImageSequence.Iterator(im):
                page.append(ImageOps.exif_transpose(fr).convert('RGB'))
    if not page:
        raise ValueError('không có trang nào')
    dpi = max(72.0, max(max(t.size) for t in page) / 11.69)
    page[0].save(destination, 'PDF', save_all=True, append_images=page[1:], resolution=dpi, quality=90,
                  title=Path(destination).name.split('.pdf')[0].lstrip('.'), creationDate=None, modDate=None)
    return len(page)


merge_pdf = _merge_pdf      # dùng ngoài gói: scripts/may_chu/chuyen.py dựng PDF cho hồ sơ chụp từ điện thoại (09/11/2026)


def merge_image_tree(root):
    """Ghép ảnh chụp trong cây root (thư mục nguồn của đơn vị) theo ke_hoach_ghep_anh: mỗi nhóm (thư mục <Mã>/, loại) → "<Mã> - GCN.pdf"
    / "<Mã> - GT.pdf" trong thư mục đó, trang xếp theo tên (số tự nhiên); PDF trùng tên: cùng nội dung thì giữ một bản, khác nội dung
    thì lưu thêm "… (2).pdf" (như _dat_file). Ảnh gốc chuyển vào <Mã>/_anh_da_ghep/ (không xóa). Ảnh hỏng → cả nhóm để nguyên chỗ.
    → [(thư mục, PDF tương đối | None, số trang, ghi chú, [ảnh tương đối])] — ghi chú '' là ghép xong không vướng gì."""
    from PIL import Image
    root = Path(root)
    files = [p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and not p.is_symlink()]
    out = []
    for (tm, code, kind), image in image_merge_plan(files)[0].items():
        image = sorted(image, key=lambda r: _natural_order(r.rsplit('/', 1)[-1]))
        d = root / tm
        name = f'{dossier_folder_name(code)} - {kind}.pdf'
        temp = d / f'.{name}.part'
        d.mkdir(parents=True, exist_ok=True)
        try:
            n = _merge_pdf([root / r for r in image], temp)
        except (OSError, ValueError, Image.DecompressionBombError) as e:
            temp.unlink(missing_ok=True)
            out.append((tm, None, 0, f'không ghép được ({type(e).__name__}: {e}) — ảnh để nguyên chỗ, kiểm tra ảnh hỏng', image))
            continue
        write = []
        pdf = _place_file(temp, d / name, True, write) or d / name
        for r in image:
            _place_file(root / r, d / MERGED_IMAGE_FOLDER / r.rsplit('/', 1)[-1], True, [])
        out.append((tm, pdf.relative_to(root).as_posix(), n, '; '.join(g.replace(temp.name, f'{len(image)} ảnh', 1) for g in write), image))
    return out


def analyze_source(files):
    """Nguồn OCR của một đơn vị (đường dẫn tương đối dạng 'Mã/x.pdf' của mọi file trong cây) → ({mã: [đường dẫn]} theo mã trong tên
    file — tên đầy đủ hoặc mã của thư mục, [(đường dẫn, lý do)] tên sai / không phải PDF, [đường dẫn ZIP]). Bỏ _bo_qua/, _anh_da_ghep/,
    README, file khóa Office (~$…), file tạm, file ẩn (tên bắt đầu bằng dấu chấm: file phụ '._…' của máy Mac). Ảnh chụp có mã
    bỏ qua không báo (Bước 4 ghép thành PDF — ghep_anh_cay), ảnh không rõ mã vào danh sách sai."""
    dossier, wrong, zips = {}, [], []
    for rel in sorted(files, key=lambda r: [x.casefold() for x in str(r).replace('\\', '/').split('/')]):
        rel = str(rel).replace('\\', '/')
        *cha, name = rel.split('/')
        if (SKIPPED_FOLDERS in cha or MERGED_IMAGE_FOLDER in cha or name.startswith(('~$', '.')) or Path(name).stem.lower() == 'readme'
                or name.lower().endswith(('.tmp', '.part'))):
            continue
        if name.lower().endswith('.zip'):
            zips.append(rel)
            continue
        if is_image(name):
            if why := image_type_code(rel)[3]:
                wrong.append((rel, why))
            continue
        if not name.lower().endswith('.pdf'):
            wrong.append((rel, 'Không phải PDF'))
            continue
        code, _, _, why = parse_name(destination_name(rel))
        if not code or why:
            wrong.append((rel, why or 'Sai cú pháp tên file'))
            continue
        dossier.setdefault(' '.join(code.split()), []).append(rel)
    return dossier, wrong, zips


def sort_dossiers(folder):
    """Chuyển PDF nằm ngay trong folder vào folder/<Mã>/ (giữ tên gốc, không sửa nội dung; không đụng thư mục con, ZIP).
    Tên sai cú pháp giữ nguyên chỗ. Đích đã có file: cùng nội dung thì để nguyên bản ở ngoài, khác nội dung thì không ghi đè.
    → [(tên file, tên thư mục đích hoặc None, ghi chú)]; ghi chú '' nghĩa là đã chuyển."""
    folder = Path(folder)
    out = []
    for p in sorted(folder.iterdir()):
        if not p.is_file() or p.is_symlink() or p.suffix.lower() != '.pdf':
            continue
        code, _, _, why = parse_name(p.name)
        if not code:
            out.append((p.name, None, why))
            continue
        sub = dossier_folder_name(code)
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


def group_by_dossier(entries):
    """{mã hồ sơ: {'GCN': [entry...], 'GT': [entry...]}} chỉ với file trạng thái ok."""
    groups = {}
    for e in entries:
        if e.trang_thai == 'ok' and e.loai in OCR_TYPES:
            groups.setdefault(e.ma_ho_so, {'GCN': [], 'GT': []})[e.loai].append(e)
    return groups


def manifest_to_dicts(entries):
    return [asdict(e) for e in entries]


def ingest(source, dossier_dir):
    """
    Tiếp nhận ZIP hoặc thư mục (PDF rời, thư mục con, ZIP bên trong) → ho_so/ của đợt (dot/<mã đợt>/ho_so/<Mã>/<tên file>),
    không còn bản sao trung gian. Trả (ho_so_dir, manifest entries); paths trong manifest tính từ ho_so_dir.
    ZIP bị từ chối → mục manifest 'loi'; file trùng nội dung bị bỏ / trùng tên khác nội dung được đổi tên → ghi vào cảnh báo.
    """
    source, dest = Path(source), Path(dossier_dir)
    if not source.exists():
        raise SystemExit(f'✗ Không thấy nguồn {source}')
    note_2, rejected = [], []
    if source.is_file() and source.suffix.lower() == '.zip':
        if dest.exists() and any(dest.iterdir()):
            raise SystemExit(f'✗ Thư mục đích đã có dữ liệu, không ghi đè: {dest}')
        errors = check_zip(source)
        if errors:
            raise SystemExit('✗ ZIP bị từ chối:\n  - ' + '\n  - '.join(errors))
        temp = dest / _TEMP_EXTRACT_FOLDER / source.stem
        extract_zip(source, temp)
        rejected = _arrange_tree_into(temp, dest, note_2, move=True)
    elif source.is_dir():
        _, rejected, note_2 = copy_folder(source, dest)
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
    for note in note_2:
        name = note.split(':', 1)[0]
        e = next((x for x in entries if x.ten_file == name), None)
        if e is not None:
            e.canh_bao.append(note)
        else:
            entries.append(ManifestEntry(ten_file=name, duong_dan='', trang_thai='bo_qua', ly_do=note))
    return dest, entries


def ingest_supplement(source, dossier_dir, only_files):
    """OCR theo đơn vị: tiếp nhận CHỈ các file chi_tep (đường dẫn tương đối trong thư mục nguồn source — hồ sơ chưa OCR) vào ho_so/
    ĐANG CÓ của phiên (không đòi thư mục rỗng như ingest): mỗi file → ho_so/<Mã>/<tên đầy đủ> (ten_dich). Đích đã có cùng nội dung
    (lần trước hồ sơ lỗi khi OCR, đã có bản sao) thì dùng luôn; khác nội dung → thêm hậu tố (2) và cảnh báo như ingest. Manifest chỉ
    lập cho các file này. → (ho_so_dir, entries)."""
    source, dest = Path(source), Path(dossier_dir)
    dest.mkdir(parents=True, exist_ok=True)
    note_2, land = [], []
    for rel in sorted(set(only_files), key=lambda r: [x.casefold() for x in str(r).replace('\\', '/').split('/')]):
        src = source / rel
        target = _destination_by_dossier(dest, rel)
        if target.exists() and sha256_of(target) == sha256_of(src):
            land.append(target)
            continue
        t = _place_file(src, target, False, note_2)
        if t is not None:
            land.append(t)
    entries = build_manifest(dest, only=[p.relative_to(dest) for p in land])
    for note in note_2:
        name = note.split(':', 1)[0]
        e = next((x for x in entries if x.ten_file == name), None)
        (e.canh_bao.append(note) if e is not None
         else entries.append(ManifestEntry(ten_file=name, duong_dan='', trang_thai='bo_qua', ly_do=note)))
    return dest, entries


# ----------------------------------------------------------------------------
# Tải lên từ giao diện (luu_tai_len) → dau_vao/ho_so_quet/<đơn vị>/<Mã>/
# ----------------------------------------------------------------------------
UPLOAD_TYPE_ERROR = 'chỉ nhận PDF hoặc ZIP'
UPLOAD_IMAGE_TYPE_ERROR = 'chỉ nhận PDF, ảnh (JPG, PNG, TIF) hoặc ZIP'


def upload_destination(name, image=False):
    """Tên file người tải lên — có thể kèm đường dẫn tương đối khi tải cả thư mục ('Đợt 3/CV 1/GCN.pdf') hay là file trong ZIP —
    → (đường dẫn trong thư mục đơn vị '<Mã>/<tên đầy đủ>' | None, lý do từ chối). Mã lấy theo tên file đúng cú pháp
    (<Mã> - GCN.pdf / <Mã> - GT.pdf, có hậu tố ghi chú) hoặc, với file chỉ tên loại (GCN*.pdf / GT*.pdf), theo tên thư mục chứa nó.
    Thư mục trung gian khác bị bỏ: hồ sơ luôn nằm ngay dưới thư mục đơn vị. anh (chế độ máy): nhận cả ảnh chụp — mã theo ma_loai_anh
    (thư mục <Mã>/ chứa ảnh hoặc tên "<Mã> - GCN 1.jpg"), giữ tên ảnh: '<Mã>/<tên ảnh>' (ghep_anh_cay ghép sau)."""
    part = [config.nfc(x) for x in str(name).replace('\\', '/').split('/')]
    part = [x for x in part if x and x != '.']
    if not part or '..' in part:
        return None, f'đường dẫn không hợp lệ: {name}'
    file = part[-1]
    if image and is_image(file) and not (file.startswith('.') or '__MACOSX' in part):
        _, code, _, why = image_type_code('/'.join(part[-2:]))
        sub = dossier_folder_name(code) if code else ''
        if why or not sub or sub.endswith('.') or re.search(r'[\\/:*?"<>|\x00-\x1f]', file):
            return None, why or 'tên ảnh có ký tự không dùng được'
        return f'{sub}/{file}', ''
    if not file.lower().endswith('.pdf'):
        return None, UPLOAD_IMAGE_TYPE_ERROR if image else UPLOAD_TYPE_ERROR
    if file.startswith('.') or '__MACOSX' in part:
        return None, 'file ẩn / file phụ của máy Mac (tên bắt đầu bằng dấu chấm) — bỏ qua'
    cha = part[-2] if len(part) > 1 else ''
    new_name = full_name(file, cha) or file
    code, _, _, why = parse_name(new_name)
    sub = dossier_folder_name(code) if code else ''
    if (not code or why) and new_name == file and SHORT_NAME_RE.match(file):    # "GCN.pdf" không có thư mục <Mã>/: báo đúng nguyên nhân (RV-5)
        return None, ((f'file chỉ tên loại nằm trong thư mục "{cha}" không giống mã hồ sơ (mã GCN có chữ số)' if cha else
                       'file chỉ tên loại mà không có thư mục <Mã>/ chứa nó — kéo thả thư mục KHÔNG giữ tên thư mục, '
                       'hãy chọn cả thư mục bằng nút 📎 → Chọn Thư mục')
                      + ' — không biết mã hồ sơ; hoặc đổi tên thành "<Mã> - GCN.pdf" / "<Mã> - GT.pdf"')
    if not code or why or not sub or sub.endswith('.') or re.search(r'[\\/:*?"<>|\x00-\x1f]', new_name):
        return None, ('tên file không đúng cú pháp <Mã> - GCN.pdf / <Mã> - GT.pdf (hoặc GCN*.pdf / GT*.pdf trong thư mục <Mã>/): '
                      + (why or 'tên có ký tự không dùng được'))
    return f'{sub}/{new_name}', ''


def upload_file(file, image=False):
    """[(tên, bytes)] người tải lên → lần lượt (tên hiện, đường dẫn trong thư mục đơn vị | None, lý do, bytes | None): PDF / file trong
    thư mục theo dich_tai_len (anh: nhận cả ảnh chụp); ZIP được kiểm (check_zip: đường dẫn tuyệt đối, '..', symlink, quá
    lớn, zip bomb) rồi mở trong bộ nhớ, từng PDF bên trong như file tải lên kèm đường dẫn trong ZIP ('<tên zip>/<đường dẫn>'). Sinh dần
    (một file bên trong ZIP mỗi lần)."""
    import io
    for name, nd in file:
        name = config.nfc(str(name).replace('\\', '/')).strip('/')
        if not name.lower().endswith('.zip'):
            destination, reason = upload_destination(name, image)
            yield name, destination, reason, nd if destination else None
            continue
        try:
            error = check_zip(io.BytesIO(nd))
        except (zipfile.BadZipFile, OSError, ValueError) as e:
            yield name, None, f'ZIP hỏng, không mở được ({type(e).__name__})', None
            continue
        if error:
            yield name, None, 'ZIP bị từ chối: ' + '; '.join(error), None
            continue
        with zipfile.ZipFile(io.BytesIO(nd)) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                empty = f'{name}/{config.nfc(info.filename)}'
                if info.filename.lower().endswith('.zip'):
                    yield empty, None, 'ZIP nằm trong ZIP không được mở — giải nén ra rồi tải lại', None
                    continue
                destination, reason = upload_destination(info.filename, image)
                yield empty, destination, reason, z.read(info) if destination else None


MERGE_NOTE = 'ghép ảnh thành PDF'


def save_upload(file, folder):
    """Chế độ máy: [(tên, bytes)] từ giao diện → folder (dau_vao/ho_so_quet/<đơn vị>/) theo tep_tai_len (nhận cả ảnh chụp); không ghi
    đè: đích đã có cùng nội dung → bỏ qua (ghi chú), khác nội dung → từ chối. Đích chỉ khác hoa/thường với file đã có (NTFS coi là một)
    cũng là "đã có". Có ảnh vừa nhận → ghép ngay (ghep_anh_cay), mỗi PDF ghép thêm một mục (tên hiện '<n> ảnh → <PDF>', đường dẫn PDF,
    ghi chú bắt đầu bằng GHI_CHU_GHEP); ghép lỗi → mục không có đường dẫn kèm lý do.
    → [(tên hiện, đường dẫn đã ghi | None, ghi chú)]."""
    folder, out = Path(folder), []
    has_image = False
    for name, destination, reason, nd in upload_file(file, image=True):
        if not destination:
            out.append((name, None, reason))
            continue
        p = folder / destination
        old = p.parent / MERGED_IMAGE_FOLDER / p.name
        if is_image(p.name) and old.exists() and hashlib.sha256(nd).hexdigest() == sha256_of(old):
            out.append((name, None, 'ảnh này đã ghép thành PDF từ trước (cùng nội dung) — bỏ qua'))
            continue
        if p.exists():
            same = hashlib.sha256(nd).hexdigest() == sha256_of(p)
            out.append((name, None, 'đã có file này (cùng nội dung) — bỏ qua' if same
                        else f'đã có {p.parent.name}/{p.name} KHÁC nội dung — không đè; đổi tên (hậu tố ghi chú, ví dụ "_2") rồi tải lại'))
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        temp = p.with_name(p.name + '.part')
        try:
            temp.write_bytes(nd)
            os.replace(temp, p)
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
        out.append((name, p, ''))
        has_image = has_image or is_image(p.name)
    if has_image:
        for tm, pdf, n, note, image in merge_image_tree(folder):
            out.append((f'{len(image)} ảnh → {pdf or tm + "/"}', folder / pdf if pdf else None,
                        f'{MERGE_NOTE} ({n} trang)' + (f' — {note}' if note else '') if pdf else note))
    return out


def result_dossier_folder(batch_dir, code):
    """Thư mục của một hồ sơ trong đợt: dot/<mã đợt>/ho_so/<Mã>/ (bản sao PDF + ảnh trang + <Mã>.json)."""
    return Path(batch_dir) / 'ho_so' / dossier_folder_name(code)


def find_dossier_json(batch_dir):
    """Mọi JSON hồ sơ của đợt: ho_so/<Mã>/*.json (cấu trúc mới) — đợt cũ không còn ho_so/*.json phẳng thì rỗng. Bỏ file tên bắt đầu
    bằng '_' (_xong.json, _tk.json của phiên nhiều máy cũ; safe_stem không bao giờ ra tên như vậy)."""
    d = Path(batch_dir) / 'ho_so'
    if not d.exists():
        return []
    new_name = sorted(p for p in d.glob('*/*.json') if p.parent.name != SKIPPED_FOLDERS and not p.name.startswith('_'))
    return new_name or sorted(d.glob('*.json'))


def sort_plan(files, hash_fn):
    """Kế hoạch của sap_xep_cay, thuần. files: đường dẫn tương
    đối dạng 'bộ/x.pdf' của MỌI file trong cây (để biết đích đã có chưa); bam(rel) → băm nội dung, chỉ gọi khi đích trùng tên.
    → [(rel, thư mục đích tương đối hoặc None, ghi chú)] như sap_xep_cay; ghi chú '' là một lần dời rel → <đích>/<ten_dich(rel)>,
    theo đúng thứ tự phải làm (file dời trước có thể làm đích của file sau đã có). File chỉ tên loại trong thư mục <Mã>/ ("GCN.pdf")
    được đổi tên tại chỗ thành tên đầy đủ: đích là chính thư mục đó."""
    current = {r.casefold(): r for r in files}           # đường dẫn sau các lần dời đã lập → đường dẫn gốc của file ở đó (NTFS, Drive
    out = []                                          # không phân biệt hoa/thường)
    for rel in sorted((r for r in files if r.lower().endswith('.pdf')), key=lambda r: [x.casefold() for x in r.split('/')]):
        *cha, name = rel.split('/')
        if SKIPPED_FOLDERS in cha:
            continue
        new_name = destination_name(rel)
        code, _, _, why = parse_name(new_name)
        if not code or why:
            out.append((rel, None, why))
            continue
        if cha and cha[-1] == dossier_folder_name(code):
            if new_name == name:
                continue                               # đã nằm trong thư mục mang đúng mã của nó
            sub = '/'.join(cha)                        # "GCN.pdf" trong <Mã>/ → đổi tên tại chỗ
        else:
            base = list(cha)
            while base and is_dossier_folder_name(base[-1]):
                base.pop()
            sub = '/'.join([*base, dossier_folder_name(code)])
        destination = f'{sub}/{new_name}'.casefold()
        if destination in current:
            same = hash_fn(current[destination]) == hash_fn(rel)
            out.append((rel, sub, 'đã có file cùng nội dung trong thư mục hồ sơ, để nguyên bản ở ngoài' if same
                        else 'thư mục hồ sơ đã có file cùng tên KHÁC nội dung, không ghi đè — kiểm tra tay'))
            continue
        current[destination] = current.pop(rel.casefold())
        out.append((rel, sub, ''))
    return out


def sort_tree(root):
    """Như sap_xep_ho_so nhưng cho cả cây: mọi PDF tên hợp lệ chưa nằm đúng <Mã>/ được chuyển vào <Mã>/ đặt tại thư mục
    "bộ" gần nhất (tổ tiên đầu tiên không mang tên kiểu mã hồ sơ) — PDF rời trong thư mục bộ → <bộ>/<Mã>/, file để nhầm trong
    thư mục hồ sơ khác → ra <Mã>/ đúng của nó; file chỉ tên loại trong <Mã>/ ("GCN.pdf") đổi tên tại chỗ thành "<Mã> - GCN.pdf"
    (ten_dich). Tên sai để nguyên; trùng tên: cùng nội dung để nguyên bản cũ, khác thì không ghi đè.
    → [(đường dẫn tương đối của file, đường dẫn tương đối thư mục đích hoặc None, ghi chú)] — ghi chú '' nghĩa là đã chuyển.
    Đường dẫn dạng 'bộ/x.pdf'; kế hoạch: ke_hoach_sap_xep."""
    root = Path(root)
    files = [p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and not p.is_symlink()]
    out = sort_plan(files, lambda r: sha256_of(root / r))
    for rel, sub, note in out:
        if sub and not note:
            target = root / sub / destination_name(rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(root / rel), str(target))
    return out


def safe_stem(code):
    """Tên file an toàn cho ho_so/<mã>.json từ mã hồ sơ ("AA 00100007" → "AA_00100007")."""
    return re.sub(r'[\\/:*?"<>|\s]+', '_', code).strip('_') or 'khong_ma'


def quick_env_check():
    return {
        'tesseract': str(config.find_tesseract() or ''),
        'tessdata': str(config.TESSDATA_DIR) if (config.TESSDATA_DIR / 'vie.traineddata').exists() else '',
        'libreoffice': str(config.find_libreoffice() or ''),
        'cwd_trusted': os.getcwd(),
    }


# ---------------------------------------------------------------- sửa tên file theo nội dung (skill OCR Việt Yên, 16/12/2026)
UUID_RE = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', re.IGNORECASE)


def rename_by_content_plan(item, excel_code=None):
    """Kế hoạch sửa tên theo nội dung thật, KHÔNG tự đổi file: muc = [{'ten_file','loai_ruot' ('GCN'|'GT'|'CCCD'|''),
    'ma_doc' (mã đọc trên phôi), 'sha256'}]; ma_excel = tập mã trong Excel địa chính (None = không đối chiếu).
    Quy tắc: bỏ UUID Android khỏi tên; hậu tố GCN mà ruột là CCCD/GT → chuyển loại GT; tên đích trùng mà
    khác nội dung → giữ hậu tố _CAN_SOAT_n; mã đọc trên phôi lệch Excel → dừng gán (ten_moi None, can_soat).
    → [{'ten_cu','ten_moi'|None,'ly_do','can_soat'}]."""
    normalized_excel_code = {re.sub(r'[^A-Z0-9]', '', str(m).upper()) for m in excel_code} if excel_code is not None else None
    used = {}
    out = []
    for m in item:
        name = str(m.get('ten_file') or '')
        corner, below = Path(name).stem, Path(name).suffix or '.pdf'
        reason = []
        clean = UUID_RE.sub('', corner).strip(' -_')
        if clean != corner:
            reason.append('bỏ UUID Android khỏi tên')
        name_type = (NAME_RE.match(name).group('loai').upper() if NAME_RE.match(name) else '')
        ruot = str(m.get('loai_ruot') or '').upper()
        kind = 'GT' if ruot in ('CCCD', 'GT') else ruot or name_type
        if name_type == 'GCN' and kind == 'GT':
            reason.append('hậu tố GCN nhưng ruột là CCCD/GT → chuyển GT')
        read_code = re.sub(r'[^A-Z0-9]', '', str(m.get('ma_doc') or '').upper())
        if read_code and normalized_excel_code is not None and read_code not in normalized_excel_code:
            out.append({'ten_cu': name, 'ten_moi': None, 'can_soat': True,
                        'ly_do': f'mã đọc trên phôi {m.get("ma_doc")} lệch Excel địa chính — dừng gán, cần soát'})
            continue
        code = str(m.get('ma_doc') or '').strip() or (NAME_RE.match(name).group('ma').strip() if NAME_RE.match(name) else clean)
        new_name = f'{code}-{kind}{below}' if code and kind else f'{clean or corner}{below}'
        key = new_name.casefold()
        if key in used and used[key] != m.get('sha256'):
            n = 1
            while f'{Path(new_name).stem}_CAN_SOAT_{n}{below}'.casefold() in used:
                n += 1
            new_name = f'{Path(new_name).stem}_CAN_SOAT_{n}{below}'
            reason.append('tên trùng khác nội dung → giữ _CAN_SOAT')
            key = new_name.casefold()
        used[key] = m.get('sha256')
        out.append({'ten_cu': name, 'ten_moi': new_name, 'can_soat': any('CAN_SOAT' in x for x in reason),
                    'ly_do': '; '.join(reason) or 'giữ nguyên'})
    return out
