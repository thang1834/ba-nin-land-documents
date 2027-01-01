"""Gói mã của thư mục Bá Nin (docs/app-windows.md mục 5e): phần trang + bước xử lý mà app tải về khi bấm Cập nhật.

Gói phát cho người dùng (dong_goi/dong_goi.py → BaNin_<ngày>_<commit>.zip, thư mục gốc BaNin/) được tách làm hai tệp ZIP (gói có bin/: ba):
- `ma_<…>.zip`: mọi thứ trừ `python/` — `scripts/`, `ui/` (mã đã biên dịch + `ui/web/dist`), `chay_giao_dien.bat`, `data/templates/`,
  `PHIEN_BAN.txt`… Đường dẫn trong ZIP tính từ thư mục Bá Nin (không còn tiền tố BaNin/).
- `python_<…>.zip`: thư mục `python/` (Python + thư viện, vài trăm MB) kèm thêm `python/DAU_GOI.txt` = dấu của bộ thư viện. App chỉ tải
  tệp này khi dấu trên máy khác dấu của bản mới (lần đầu cập nhật một máy cài tay luôn tải, vì máy đó chưa có file dấu).
- `rust_<…>.zip` (chỉ khi gói có, 24/11/2026): thư mục `bin/` — nhị phân Rust Windows x64 (`banin.exe`, `banin-tho.exe`…) + bản kê
  `bin/SHA256.txt` (dòng `<sha256>  <tên>` như sha256sum, dong_goi.py ghi); dấu = sha256 của bản kê. tach_goi kiểm từng nhị phân với
  bản kê — sai thì không phát. Phần riêng (không nằm trong `ma_…`): app 0.6.x chỉ đọc hai phần trên nên không bao giờ chép đè exe
  đang chạy; phía nhận thay `bin/` bằng cách đổi tên (rust/crates/tho `thay_bin`, chưa nối vào app / máy thợ).

Loại gói (một bản phát hành cho mỗi loại) đọc từ các dòng dấu trong PHIEN_BAN.txt — app trên máy tính cùng một quy tắc
(vo_app/src-tauri/src/goi_ma.rs `loai_goi`). Bản trên máy khác bản phát hành ⇔ sha256 của PHIEN_BAN.txt khác.

Thư mục phát hành trên máy chủ (TRUNG_TAM_GOI_MA): <loại>/goi.json + hai tệp ZIP (trung_tam/routers/goi_ma.py đọc,
trung_tam/trien_khai/phat_hanh_goi.py ghi)."""

import hashlib
import json
import re
import zipfile
from contextlib import ExitStack
from pathlib import Path, PurePosixPath

# Cùng chữ với dong_goi/dong_goi.py và scripts/config.py (tests/may_chu_trung_tam/test_goi_ma.py kiểm) — máy chủ không có dong_goi/
REVIEW_ONLY_STAMP = 'Bản: chỉ Rà soát OCR'
RENAME_ONLY_STAMP = 'Bản: chỉ Đổi tên theo mã GCN'
NO_OCR_STAMP = 'Bản: không chạy OCR'
MACHINE_MODE_STAMP = 'Chế độ: máy'

VERSION_NAME = 'PHIEN_BAN.txt'
PYTHON_STAMP_NAME = 'python/DAU_GOI.txt'
NAME_PACKAGE_JSON = 'goi.json'
FOLDER_RUST = 'bin'
NAME_RUST_MANIFEST = 'bin/SHA256.txt'
MANIFEST_LINE = re.compile(r'([0-9a-f]{64})  ([A-Za-z0-9][A-Za-z0-9._-]*\.exe)')
PART = ('ma', 'python')                 # phần luôn có; 'rust' thêm khi gói có bin/
# #1029: trần gói phát hành như gói vùng tạm máy thợ (tho.giai_nen) — gói thật ~256 MB tải về,
# python/ vài trăm MB giải nén; vượt trần/tỉ lệ nén bất thường thì từ chối trước khi ghi tệp tách.
PACKAGE_ITEM_CAP = 50000
PACKAGE_EXTRACT_CAP = 2 * 1024 ** 3
PACKAGE_RATIO_CAP = 20   # #1029 hạ 30/12/2026 như tho.TRAN_GOI_TY_LE (tỉ lệ thật của gói <3x)
PACKAGE_META_CAP = 1024 * 1024   # #1029: PHIEN_BAN.txt / bin/SHA256.txt thật vài trăm byte; đọc có trần, header khai nhỏ mà byte thật lớn không phình RAM
KIND = re.compile(r'BaNin(_RaSoat|_DoiTen|_KhongOCR)?(_Drive)?')
FILE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*\.zip')


class PackageError(Exception):
    """Tệp ZIP không phải gói Bá Nin cho Windows dùng được."""


def _read_meta(archive, entry_name, label):
    """Đọc PHIEN_BAN.txt / bin/SHA256.txt có trần PACKAGE_META_CAP (#1029): xét mục lục chỉ thấy cỡ header khai,
    archive.read trọn mục thì header khai nhỏ mà byte thật lớn vẫn phình RAM trước khi trần thực kịp chặn."""
    with archive.open(entry_name) as stream:
        data = stream.read(PACKAGE_META_CAP + 1)
    if len(data) > PACKAGE_META_CAP:
        raise PackageError(f'{label} quá lớn (>{PACKAGE_META_CAP} byte) — dựng lại gói bằng dong_goi.py')
    return data


def package_kind(version_text):
    """Nội dung PHIEN_BAN.txt → loại gói: BaNin / BaNin_RaSoat / BaNin_DoiTen / BaNin_KhongOCR, gói chế độ kho Drive thêm _Drive
    (hai bản một trang luôn làm trên máy nên không có _Drive)."""
    if REVIEW_ONLY_STAMP in version_text:
        return 'BaNin_RaSoat'
    if RENAME_ONLY_STAMP in version_text:
        return 'BaNin_DoiTen'
    root = 'BaNin_KhongOCR' if NO_OCR_STAMP in version_text else 'BaNin'
    return root if MACHINE_MODE_STAMP in version_text else f'{root}_Drive'


def source_code(version_text):
    """Dòng 'Mã nguồn: <commit> <ngày>' của PHIEN_BAN.txt → '<commit> <ngày>' (hiện cho người dùng); không có → ''."""
    for line in version_text.splitlines():
        if line.startswith('Mã nguồn:'):
            return line.partition(':')[2].strip()
    return ''


def python_stamp(entries):
    """Dấu của bộ Python + thư viện: sha256 của (tên + cỡ các tệp ngay trong python/, tên các thư mục *.dist-info của site-packages).
    Cùng bản Python và cùng bản từng thư viện → cùng dấu, dù dựng lại lúc khác (file .pyc, giờ trong ZIP không tính).
    ten_tep: [(đường dẫn trong thư mục Bá Nin, cỡ byte)]."""
    line = set()
    for name, size in entries:
        if name == PYTHON_STAMP_NAME:             # chính file dấu (gói dong_goi.py dựng từ 16/11/2026 có sẵn) không tính
            continue
        path = PurePosixPath(name)
        if len(path.parts) == 2 and path.parts[0] == 'python':
            line.add(f'{path.name}\t{size}')
        elif len(path.parts) > 4 and path.parts[:3] == ('python', 'Lib', 'site-packages') and path.parts[3].endswith('.dist-info'):
            line.add(path.parts[3])
    return hashlib.sha256('\n'.join(sorted(line)).encode('utf-8')).hexdigest()


def python_stamp_folder(root):
    """dau_python của thư mục Bá Nin `goc` trên đĩa (dong_goi.py ghi sẵn python/DAU_GOI.txt vào gói: máy cài tay từ ZIP cập nhật lần
    đầu khỏi tải lại python/ khi thư viện không đổi)."""
    root = Path(root)
    return python_stamp((file.relative_to(root).as_posix(), file.stat().st_size) for file in (root / 'python').rglob('*') if file.is_file())


def file_sha256(file_path):
    digest = hashlib.sha256()
    with open(file_path, 'rb') as file:
        for chunk in iter(lambda: file.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def write_rust_manifest(hashes):
    """{tên nhị phân: sha256} → nội dung bin/SHA256.txt (xếp theo tên)."""
    return ''.join(f'{hashes[name]}  {name}\n' for name in sorted(hashes))


def read_rust_manifest(text):
    """Nội dung bin/SHA256.txt → {tên nhị phân: sha256}; dòng lạ / tên lặp → LoiGoi."""
    listing = {}
    for line in text.splitlines():
        match = MANIFEST_LINE.fullmatch(line)
        # tên trùng không phân biệt hoa/thường ghi đè nhau trên Windows (#1029)
        if not match or match[2].lower() in {entry_name.lower() for entry_name in listing}:
            raise PackageError(f'{NAME_RUST_MANIFEST} có dòng lạ: {line[:80]!r}')
        listing[match[2]] = match[1]
    if not listing:
        raise PackageError(f'{NAME_RUST_MANIFEST} trống')
    return listing


def rust_manifest(archive, root, bin_names):
    """Phần bin/ của gói đang mở `z` (thư mục gốc `goc`; ten_bin: đường dẫn trong thư mục Bá Nin của mọi tệp dưới bin/) → (bản kê
    {tên: sha256}, byte của bin/SHA256.txt); gói không có bin/ → ({}, b''). Tệp dưới bin/ không khớp bản kê → LoiGoi."""
    if not bin_names:
        return {}, b''
    if NAME_RUST_MANIFEST not in bin_names:
        raise PackageError(f'Gói có {FOLDER_RUST}/ mà không có {NAME_RUST_MANIFEST} — dựng lại gói bằng dong_goi.py')
    listing_bytes = _read_meta(archive, f'{root}/{NAME_RUST_MANIFEST}', NAME_RUST_MANIFEST)
    try:
        listing = read_rust_manifest(listing_bytes.decode('utf-8'))
    except UnicodeDecodeError:
        raise PackageError(f'{NAME_RUST_MANIFEST} không phải UTF-8') from None
    mismatch = set(bin_names) ^ {NAME_RUST_MANIFEST, *(f'{FOLDER_RUST}/{entry_name}' for entry_name in listing)}
    if mismatch:
        raise PackageError(f'{FOLDER_RUST}/ không khớp {NAME_RUST_MANIFEST}: ' + ', '.join(sorted(mismatch)))
    return listing, listing_bytes


def split_package(source_zip, output_dir):
    """Gói dong_goi.py (BaNin_….zip) → hai (gói có bin/: ba) tệp ZIP trong thư mục `ra` + phần mô tả cho goi.json (chưa có chữ ký):
    {loai, ma_nguon, phien_ban_sha, ma: {tep, sha256, co}, python: {tep, sha256, co, dau}[, rust: {tep, sha256, co, dau}]}."""
    output_dir = Path(output_dir)
    with zipfile.ZipFile(source_zip) as archive:
        # #1029: như ingest.check_zip / tho.giai_nen — mục symlink không được thành tệp thường
        # mang nội dung đích trong gói phát hành, tên trùng không phân biệt hoa/thường không
        # ghi đè nhau khi app giải nén trên Windows; xét trước khi ghi tệp tách nào.
        infos = archive.infolist()
        total_size = sum(match.file_size for match in infos)
        compressed_size = sum(match.compress_size for match in infos) or 1
        if len(infos) > PACKAGE_ITEM_CAP or total_size > PACKAGE_EXTRACT_CAP or (total_size / compressed_size > PACKAGE_RATIO_CAP and total_size > 50 * 1024 * 1024):
            raise PackageError('Gói quá lớn hoặc nghi zip bomb — dựng lại gói bằng dong_goi.py')
        seen = set()
        for match in infos:
            if (match.external_attr >> 16) & 0o170000 == 0o120000:
                raise PackageError(f'Gói có symlink: {match.filename} — dựng lại gói bằng dong_goi.py')
            if not match.is_dir():
                key = match.filename.replace('\\', '/').strip('/').lower()
                if key in seen:
                    raise PackageError(f'Gói có tên trùng (không phân biệt hoa thường): {match.filename} — dựng lại gói bằng dong_goi.py')
                seen.add(key)
        files = [match for match in archive.infolist() if not match.is_dir()]
        root = {PurePosixPath(match.filename).parts[0] for match in files}
        if len(root) != 1:
            raise PackageError('ZIP phải có đúng một thư mục gốc (BaNin/…) như gói dong_goi.py dựng ra')
        root = root.pop()
        name = {match.filename: str(PurePosixPath(*PurePosixPath(match.filename).parts[1:])) for match in files}
        if f'{root}/{VERSION_NAME}' not in name:
            raise PackageError(f'ZIP không có {VERSION_NAME} — không phải gói phát hành của dong_goi.py')
        if f'{root}/python/python.exe' not in name:
            raise PackageError('ZIP không có python/python.exe — chỉ phát gói Windows (gói Mac không tự cập nhật)')
        version_bytes = _read_meta(archive, f'{root}/{VERSION_NAME}', VERSION_NAME)
        version_text = version_bytes.decode('utf-8')
        if not source_code(version_text):
            raise PackageError(f'{VERSION_NAME} không có dòng "Mã nguồn:"')
        kind = package_kind(version_text)
        python_stamp_value = python_stamp((name[match.filename], match.file_size) for match in files if name[match.filename].startswith('python/'))
        label = hashlib.sha256(version_bytes).hexdigest()[:12]
        listing, listing_bytes = rust_manifest(archive, root, [name[match.filename] for match in files if name[match.filename].startswith(f'{FOLDER_RUST}/')])
        rust_stamp = hashlib.sha256(listing_bytes).hexdigest() if listing else ''
        code_zip, python_zip, rust_zip = output_dir / f'ma_{label}.zip', output_dir / f'python_{python_stamp_value[:12]}.zip', output_dir / f'rust_{rust_stamp[:12]}.zip'
        written = 0
        with ExitStack() as stack:
            code_out, python_out = (stack.enter_context(zipfile.ZipFile(entry_name, 'w', zipfile.ZIP_DEFLATED, compresslevel=6)) for entry_name in (code_zip, python_zip))
            rust_out = stack.enter_context(zipfile.ZipFile(rust_zip, 'w', zipfile.ZIP_DEFLATED, compresslevel=6)) if listing else None
            for match in files:
                entry_name = name[match.filename]
                target = python_out if entry_name.startswith('python/') else rust_out if entry_name.startswith(f'{FOLDER_RUST}/') else code_out
                if entry_name == PYTHON_STAMP_NAME:
                    continue
                new_info = zipfile.ZipInfo(entry_name, match.date_time)
                new_info.compress_type = zipfile.ZIP_DEFLATED     # ZipInfo tự tạo mặc định KHÔNG nén (ZIP_STORED)
                digest = hashlib.sha256()
                with archive.open(match) as source, target.open(new_info, 'w') as target_stream:
                    for chunk in iter(lambda: source.read(1 << 20), b''):
                        written += len(chunk)      # header file_size nói dối cũng bị chặn ở trần thực
                        if written > PACKAGE_EXTRACT_CAP:
                            raise PackageError('Gói giải nén vượt trần — dựng lại gói bằng dong_goi.py')
                        digest.update(chunk)
                        target_stream.write(chunk)
                if target is rust_out and entry_name != NAME_RUST_MANIFEST and digest.hexdigest() != listing[PurePosixPath(entry_name).name]:
                    raise PackageError(f'{entry_name} sai mã kiểm so với {NAME_RUST_MANIFEST} — gói hỏng hoặc bị sửa, dựng lại bằng dong_goi.py')
            python_out.writestr(PYTHON_STAMP_NAME, python_stamp_value + '\n', zipfile.ZIP_DEFLATED)
    description = {'loai': kind, 'ma_nguon': source_code(version_text), 'phien_ban_sha': hashlib.sha256(version_bytes).hexdigest(),
             'ma': {'tep': code_zip.name, 'sha256': file_sha256(code_zip), 'co': code_zip.stat().st_size},
             'python': {'tep': python_zip.name, 'sha256': file_sha256(python_zip), 'co': python_zip.stat().st_size, 'dau': python_stamp_value}}
    if listing:
        description['rust'] = {'tep': rust_zip.name, 'sha256': file_sha256(rust_zip), 'co': rust_zip.stat().st_size, 'dau': rust_stamp}
    return description


def read_package(root, kind):
    """goi.json của một loại trong thư mục phát hành + đường dẫn các tệp (hai, ba khi có phần rust); chưa cấu hình / chưa phát / hỏng / thiếu tệp → None."""
    if not root or not KIND.fullmatch(kind):
        return None
    kind_dir = Path(root) / kind
    try:
        description = json.loads((kind_dir / NAME_PACKAGE_JSON).read_text(encoding='utf-8'))
        file_path = {}
        for part in (*PART, *(['rust'] if 'rust' in description else [])):
            name = description[part]['tep']
            if not FILE.fullmatch(name) or not description[part]['chu_ky'] or (kind_dir / name).resolve().parent != kind_dir.resolve() or not (kind_dir / name).is_file():   # resolve: symlink trỏ ra ngoài thư mục loại cũng từ chối
                return None
            file_path[name] = kind_dir / name
        if description['loai'] != kind or not description['phien_ban_sha']:
            return None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return description, file_path
