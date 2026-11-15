"""Gói mã của thư mục Bá Nin (docs/app-windows.md mục 5e): phần trang + bước xử lý mà app tải về khi bấm Cập nhật.

Gói phát cho người dùng (dong_goi/dong_goi.py → BaNin_<ngày>_<commit>.zip, thư mục gốc BaNin/) được tách làm hai tệp ZIP:
- `ma_<…>.zip`: mọi thứ trừ `python/` — `scripts/`, `ui/` (mã đã biên dịch + `ui/web/dist`), `chay_giao_dien.bat`, `data/templates/`,
  `PHIEN_BAN.txt`… Đường dẫn trong ZIP tính từ thư mục Bá Nin (không còn tiền tố BaNin/).
- `python_<…>.zip`: thư mục `python/` (Python + thư viện, vài trăm MB) kèm thêm `python/DAU_GOI.txt` = dấu của bộ thư viện. App chỉ tải
  tệp này khi dấu trên máy khác dấu của bản mới (lần đầu cập nhật một máy cài tay luôn tải, vì máy đó chưa có file dấu).

Loại gói (một bản phát hành cho mỗi loại) đọc từ các dòng dấu trong PHIEN_BAN.txt — app trên máy tính cùng một quy tắc
(vo_app/src-tauri/src/goi_ma.rs `loai_goi`). Bản trên máy khác bản phát hành ⇔ sha256 của PHIEN_BAN.txt khác.

Thư mục phát hành trên máy chủ (TRUNG_TAM_GOI_MA): <loại>/goi.json + hai tệp ZIP (trung_tam/routers/goi_ma.py đọc,
trung_tam/trien_khai/phat_hanh_goi.py ghi)."""

import hashlib
import json
import re
import zipfile
from pathlib import Path, PurePosixPath

# Cùng chữ với dong_goi/dong_goi.py và scripts/config.py (tests/may_chu_trung_tam/test_goi_ma.py kiểm) — máy chủ không có dong_goi/
DAU_CHI_RA_SOAT = 'Bản: chỉ Rà soát OCR'
DAU_CHI_DOI_TEN = 'Bản: chỉ Đổi tên theo mã GCN'
DAU_KHONG_OCR = 'Bản: không chạy OCR'
DAU_CHE_DO_MAY = 'Chế độ: máy'

TEN_PHIEN_BAN = 'PHIEN_BAN.txt'
TEN_DAU_PYTHON = 'python/DAU_GOI.txt'
TEN_GOI_JSON = 'goi.json'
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


def tach_goi(zip_goc, ra):
    """Gói dong_goi.py (BaNin_….zip) → hai tệp ZIP trong thư mục `ra` + phần mô tả cho goi.json (chưa có chữ ký):
    {loai, ma_nguon, phien_ban_sha, ma: {tep, sha256, co}, python: {tep, sha256, co, dau}}."""
    ra = Path(ra)
    with zipfile.ZipFile(zip_goc) as z:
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
        tep_ma, tep_py = ra / f'ma_{nhan}.zip', ra / f'python_{dau[:12]}.zip'
        with zipfile.ZipFile(tep_ma, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zm, \
                zipfile.ZipFile(tep_py, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zp:
            for m in muc:
                dich = zp if ten[m.filename].startswith('python/') else zm
                if ten[m.filename] == TEN_DAU_PYTHON:
                    continue
                muc_moi = zipfile.ZipInfo(ten[m.filename], m.date_time)
                muc_moi.compress_type = zipfile.ZIP_DEFLATED     # ZipInfo tự tạo mặc định KHÔNG nén (ZIP_STORED)
                with z.open(m) as nguon, dich.open(muc_moi, 'w') as dich_mo:
                    for khoi in iter(lambda: nguon.read(1 << 20), b''):
                        dich_mo.write(khoi)
            zp.writestr(TEN_DAU_PYTHON, dau + '\n', zipfile.ZIP_DEFLATED)
    return {'loai': loai, 'ma_nguon': ma_nguon(phien_ban), 'phien_ban_sha': hashlib.sha256(phien_ban_byte).hexdigest(),
            'ma': {'tep': tep_ma.name, 'sha256': sha256_tep(tep_ma), 'co': tep_ma.stat().st_size},
            'python': {'tep': tep_py.name, 'sha256': sha256_tep(tep_py), 'co': tep_py.stat().st_size, 'dau': dau}}


def doc_goi(goc, loai):
    """goi.json của một loại trong thư mục phát hành + hai đường dẫn tệp; chưa cấu hình / chưa phát / hỏng / thiếu tệp → None."""
    if not goc or not LOAI.fullmatch(loai):
        return None
    thu_muc = Path(goc) / loai
    try:
        tt = json.loads((thu_muc / TEN_GOI_JSON).read_text(encoding='utf-8'))
        tep = {}
        for phan in ('ma', 'python'):
            ten = tt[phan]['tep']
            if not TEP.fullmatch(ten) or not tt[phan]['chu_ky'] or not (thu_muc / ten).is_file():
                return None
            tep[ten] = thu_muc / ten
        if tt['loai'] != loai or not tt['phien_ban_sha']:
            return None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return tt, tep
