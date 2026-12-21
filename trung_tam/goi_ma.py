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
DAU_CHI_RA_SOAT = 'Bản: chỉ Rà soát OCR'
DAU_CHI_DOI_TEN = 'Bản: chỉ Đổi tên theo mã GCN'
DAU_KHONG_OCR = 'Bản: không chạy OCR'
DAU_CHE_DO_MAY = 'Chế độ: máy'

TEN_PHIEN_BAN = 'PHIEN_BAN.txt'
TEN_DAU_PYTHON = 'python/DAU_GOI.txt'
TEN_GOI_JSON = 'goi.json'
THU_MUC_RUST = 'bin'
TEN_KE_RUST = 'bin/SHA256.txt'
DONG_KE = re.compile(r'([0-9a-f]{64})  ([A-Za-z0-9][A-Za-z0-9._-]*\.exe)')
PHAN = ('ma', 'python')                 # phần luôn có; 'rust' thêm khi gói có bin/
# #1029: trần gói phát hành như gói vùng tạm máy thợ (tho.giai_nen) — gói thật ~256 MB tải về,
# python/ vài trăm MB giải nén; vượt trần/tỉ lệ nén bất thường thì từ chối trước khi ghi tệp tách.
TRAN_GOI_MUC = 50000
TRAN_GOI_GIAI_NEN = 2 * 1024 ** 3
TRAN_GOI_TY_LE = 200
LOAI = re.compile(r'BaNin(_RaSoat|_DoiTen|_KhongOCR)?(_Drive)?')
TEP = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*\.zip')


class LoiGoi(Exception):
    """Tệp ZIP không phải gói Bá Nin cho Windows dùng được."""


def loai_goi(phien_ban):
    """Nội dung PHIEN_BAN.txt → loại gói: BaNin / BaNin_RaSoat / BaNin_DoiTen / BaNin_KhongOCR, gói chế độ kho Drive thêm _Drive
    (hai bản một trang luôn làm trên máy nên không có _Drive)."""
    if DAU_CHI_RA_SOAT in phien_ban:
        return 'BaNin_RaSoat'
    if DAU_CHI_DOI_TEN in phien_ban:
        return 'BaNin_DoiTen'
    goc = 'BaNin_KhongOCR' if DAU_KHONG_OCR in phien_ban else 'BaNin'
    return goc if DAU_CHE_DO_MAY in phien_ban else f'{goc}_Drive'


def ma_nguon(phien_ban):
    """Dòng 'Mã nguồn: <commit> <ngày>' của PHIEN_BAN.txt → '<commit> <ngày>' (hiện cho người dùng); không có → ''."""
    for dong in phien_ban.splitlines():
        if dong.startswith('Mã nguồn:'):
            return dong.partition(':')[2].strip()
    return ''


def dau_python(ten_tep):
    """Dấu của bộ Python + thư viện: sha256 của (tên + cỡ các tệp ngay trong python/, tên các thư mục *.dist-info của site-packages).
    Cùng bản Python và cùng bản từng thư viện → cùng dấu, dù dựng lại lúc khác (file .pyc, giờ trong ZIP không tính).
    ten_tep: [(đường dẫn trong thư mục Bá Nin, cỡ byte)]."""
    dong = set()
    for ten, co in ten_tep:
        if ten == TEN_DAU_PYTHON:             # chính file dấu (gói dong_goi.py dựng từ 16/11/2026 có sẵn) không tính
            continue
        p = PurePosixPath(ten)
        if len(p.parts) == 2 and p.parts[0] == 'python':
            dong.add(f'{p.name}\t{co}')
        elif len(p.parts) > 4 and p.parts[:3] == ('python', 'Lib', 'site-packages') and p.parts[3].endswith('.dist-info'):
            dong.add(p.parts[3])
    return hashlib.sha256('\n'.join(sorted(dong)).encode('utf-8')).hexdigest()


def dau_python_thu_muc(goc):
    """dau_python của thư mục Bá Nin `goc` trên đĩa (dong_goi.py ghi sẵn python/DAU_GOI.txt vào gói: máy cài tay từ ZIP cập nhật lần
    đầu khỏi tải lại python/ khi thư viện không đổi)."""
    goc = Path(goc)
    return dau_python((f.relative_to(goc).as_posix(), f.stat().st_size) for f in (goc / 'python').rglob('*') if f.is_file())


def sha256_tep(tep):
    h = hashlib.sha256()
    with open(tep, 'rb') as f:
        for khoi in iter(lambda: f.read(1 << 20), b''):
            h.update(khoi)
    return h.hexdigest()


def ghi_ke_rust(sha):
    """{tên nhị phân: sha256} → nội dung bin/SHA256.txt (xếp theo tên)."""
    return ''.join(f'{sha[ten]}  {ten}\n' for ten in sorted(sha))


def doc_ke_rust(chu):
    """Nội dung bin/SHA256.txt → {tên nhị phân: sha256}; dòng lạ / tên lặp → LoiGoi."""
    ke = {}
    for dong in chu.splitlines():
        m = DONG_KE.fullmatch(dong)
        # tên trùng không phân biệt hoa/thường ghi đè nhau trên Windows (#1029)
        if not m or m[2].lower() in {t.lower() for t in ke}:
            raise LoiGoi(f'{TEN_KE_RUST} có dòng lạ: {dong[:80]!r}')
        ke[m[2]] = m[1]
    if not ke:
        raise LoiGoi(f'{TEN_KE_RUST} trống')
    return ke


def ke_rust(z, goc, ten_bin):
    """Phần bin/ của gói đang mở `z` (thư mục gốc `goc`; ten_bin: đường dẫn trong thư mục Bá Nin của mọi tệp dưới bin/) → (bản kê
    {tên: sha256}, byte của bin/SHA256.txt); gói không có bin/ → ({}, b''). Tệp dưới bin/ không khớp bản kê → LoiGoi."""
    if not ten_bin:
        return {}, b''
    if TEN_KE_RUST not in ten_bin:
        raise LoiGoi(f'Gói có {THU_MUC_RUST}/ mà không có {TEN_KE_RUST} — dựng lại gói bằng dong_goi.py')
    ke_byte = z.read(f'{goc}/{TEN_KE_RUST}')
    try:
        ke = doc_ke_rust(ke_byte.decode('utf-8'))
    except UnicodeDecodeError:
        raise LoiGoi(f'{TEN_KE_RUST} không phải UTF-8') from None
    lech = set(ten_bin) ^ {TEN_KE_RUST, *(f'{THU_MUC_RUST}/{t}' for t in ke)}
    if lech:
        raise LoiGoi(f'{THU_MUC_RUST}/ không khớp {TEN_KE_RUST}: ' + ', '.join(sorted(lech)))
    return ke, ke_byte


def tach_goi(zip_goc, ra):
    """Gói dong_goi.py (BaNin_….zip) → hai (gói có bin/: ba) tệp ZIP trong thư mục `ra` + phần mô tả cho goi.json (chưa có chữ ký):
    {loai, ma_nguon, phien_ban_sha, ma: {tep, sha256, co}, python: {tep, sha256, co, dau}[, rust: {tep, sha256, co, dau}]}."""
    ra = Path(ra)
    with zipfile.ZipFile(zip_goc) as z:
        # #1029: như ingest.check_zip / tho.giai_nen — mục symlink không được thành tệp thường
        # mang nội dung đích trong gói phát hành, tên trùng không phân biệt hoa/thường không
        # ghi đè nhau khi app giải nén trên Windows; xét trước khi ghi tệp tách nào.
        muc_luc = z.infolist()
        tong = sum(m.file_size for m in muc_luc)
        nen = sum(m.compress_size for m in muc_luc) or 1
        if len(muc_luc) > TRAN_GOI_MUC or tong > TRAN_GOI_GIAI_NEN or (tong / nen > TRAN_GOI_TY_LE and tong > 50 * 1024 * 1024):
            raise LoiGoi('Gói quá lớn hoặc nghi zip bomb — dựng lại gói bằng dong_goi.py')
        da_thay = set()
        for m in muc_luc:
            if (m.external_attr >> 16) & 0o170000 == 0o120000:
                raise LoiGoi(f'Gói có symlink: {m.filename} — dựng lại gói bằng dong_goi.py')
            if not m.is_dir():
                khoa = m.filename.replace('\\', '/').strip('/').lower()
                if khoa in da_thay:
                    raise LoiGoi(f'Gói có tên trùng (không phân biệt hoa thường): {m.filename} — dựng lại gói bằng dong_goi.py')
                da_thay.add(khoa)
        muc = [m for m in z.infolist() if not m.is_dir()]
        goc = {PurePosixPath(m.filename).parts[0] for m in muc}
        if len(goc) != 1:
            raise LoiGoi('ZIP phải có đúng một thư mục gốc (BaNin/…) như gói dong_goi.py dựng ra')
        goc = goc.pop()
        ten = {m.filename: str(PurePosixPath(*PurePosixPath(m.filename).parts[1:])) for m in muc}
        if f'{goc}/{TEN_PHIEN_BAN}' not in ten:
            raise LoiGoi(f'ZIP không có {TEN_PHIEN_BAN} — không phải gói phát hành của dong_goi.py')
        if f'{goc}/python/python.exe' not in ten:
            raise LoiGoi('ZIP không có python/python.exe — chỉ phát gói Windows (gói Mac không tự cập nhật)')
        phien_ban_byte = z.read(f'{goc}/{TEN_PHIEN_BAN}')
        phien_ban = phien_ban_byte.decode('utf-8')
        if not ma_nguon(phien_ban):
            raise LoiGoi(f'{TEN_PHIEN_BAN} không có dòng "Mã nguồn:"')
        loai = loai_goi(phien_ban)
        dau = dau_python((ten[m.filename], m.file_size) for m in muc if ten[m.filename].startswith('python/'))
        nhan = hashlib.sha256(phien_ban_byte).hexdigest()[:12]
        ke, ke_byte = ke_rust(z, goc, [ten[m.filename] for m in muc if ten[m.filename].startswith(f'{THU_MUC_RUST}/')])
        dau_rust = hashlib.sha256(ke_byte).hexdigest() if ke else ''
        tep_ma, tep_py, tep_rust = ra / f'ma_{nhan}.zip', ra / f'python_{dau[:12]}.zip', ra / f'rust_{dau_rust[:12]}.zip'
        da_ghi = 0
        with ExitStack() as mo:
            zm, zp = (mo.enter_context(zipfile.ZipFile(t, 'w', zipfile.ZIP_DEFLATED, compresslevel=6)) for t in (tep_ma, tep_py))
            zr = mo.enter_context(zipfile.ZipFile(tep_rust, 'w', zipfile.ZIP_DEFLATED, compresslevel=6)) if ke else None
            for m in muc:
                t = ten[m.filename]
                dich = zp if t.startswith('python/') else zr if t.startswith(f'{THU_MUC_RUST}/') else zm
                if t == TEN_DAU_PYTHON:
                    continue
                muc_moi = zipfile.ZipInfo(t, m.date_time)
                muc_moi.compress_type = zipfile.ZIP_DEFLATED     # ZipInfo tự tạo mặc định KHÔNG nén (ZIP_STORED)
                h = hashlib.sha256()
                with z.open(m) as nguon, dich.open(muc_moi, 'w') as dich_mo:
                    for khoi in iter(lambda: nguon.read(1 << 20), b''):
                        da_ghi += len(khoi)      # header file_size nói dối cũng bị chặn ở trần thực
                        if da_ghi > TRAN_GOI_GIAI_NEN:
                            raise LoiGoi('Gói giải nén vượt trần — dựng lại gói bằng dong_goi.py')
                        h.update(khoi)
                        dich_mo.write(khoi)
                if dich is zr and t != TEN_KE_RUST and h.hexdigest() != ke[PurePosixPath(t).name]:
                    raise LoiGoi(f'{t} sai mã kiểm so với {TEN_KE_RUST} — gói hỏng hoặc bị sửa, dựng lại bằng dong_goi.py')
            zp.writestr(TEN_DAU_PYTHON, dau + '\n', zipfile.ZIP_DEFLATED)
    mo_ta = {'loai': loai, 'ma_nguon': ma_nguon(phien_ban), 'phien_ban_sha': hashlib.sha256(phien_ban_byte).hexdigest(),
             'ma': {'tep': tep_ma.name, 'sha256': sha256_tep(tep_ma), 'co': tep_ma.stat().st_size},
             'python': {'tep': tep_py.name, 'sha256': sha256_tep(tep_py), 'co': tep_py.stat().st_size, 'dau': dau}}
    if ke:
        mo_ta['rust'] = {'tep': tep_rust.name, 'sha256': sha256_tep(tep_rust), 'co': tep_rust.stat().st_size, 'dau': dau_rust}
    return mo_ta


def doc_goi(goc, loai):
    """goi.json của một loại trong thư mục phát hành + đường dẫn các tệp (hai, ba khi có phần rust); chưa cấu hình / chưa phát / hỏng / thiếu tệp → None."""
    if not goc or not LOAI.fullmatch(loai):
        return None
    thu_muc = Path(goc) / loai
    try:
        tt = json.loads((thu_muc / TEN_GOI_JSON).read_text(encoding='utf-8'))
        tep = {}
        for phan in (*PHAN, *(['rust'] if 'rust' in tt else [])):
            ten = tt[phan]['tep']
            if not TEP.fullmatch(ten) or not tt[phan]['chu_ky'] or (thu_muc / ten).resolve().parent != thu_muc.resolve() or not (thu_muc / ten).is_file():   # resolve: symlink trỏ ra ngoài thư mục loại cũng từ chối
                return None
            tep[ten] = thu_muc / ten
        if tt['loai'] != loai or not tt['phien_ban_sha']:
            return None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return tt, tep
