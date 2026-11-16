"""Trang Quản trị — mục "Đóng gói" (14/11/2026, người dùng: "cái việc đóng gói ấy, cho vào giao diện admin luôn được chứ"): chạy
dong_goi/dong_goi.py từ giao diện, xem nhật ký trực tiếp, dừng, danh sách gói ZIP trong dist/ (tải về, mở thư mục).

Chốt với người dùng 14/11/2026: đóng gói chạy RIÊNG, không chặn việc khác — việc nền trong tiến trình (LocalTaskService, khóa KHOA) gọi
script con, chỉ chặn bấm đóng gói lần hai; JobRunner vẫn chạy bước như thường (máy chậm hơn trong lúc dựng). Trang hiện đủ tùy chọn của
script: loại gói, chế độ của gói (máy / kho Drive — --che-do, 14/11/2026), địa bàn kèm cấu hình, số lần biên dịch cùng lúc, cho dựng khi còn sửa chưa commit (--thu-muc / --google-client để mặc
định). Gói dựng từ mã của chính thư mục máy chủ đang chạy (config.PROJECT_ROOT) — như gõ lệnh ở đó.

Tên module mang tiền tố `quan_tri` → bản phát hành không import (api/trang.module_duoc_gan); file không vào gói (dong_goi.QUAN_TRI).
Việc giữ ở dv.noi_bo nên F5 / nạp lại code không mất; khởi động lại chay_giao_dien.bat thì trang mất dấu việc (script con vẫn chạy tới
hết, ZIP vẫn ra dist/).
"""

import importlib.util
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import config
from core import paths
from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from api import dinh_danh
from api.dich_vu import DichVu, dich_vu
from api.loi import DU_LIEU_SAI, LoiApi

router = APIRouter(prefix='/api/quan-tri-dong-goi', tags=['quan-tri-dong-goi'])
KHOA = 'dong_goi'
NHAN = 'Đóng gói'
NHAT_KY = 'nhat_ky_giao_dien.log'          # trong thư mục dựng (.dong_goi/) — script chỉ dựng lại BaNin*/, thu_test/, log/ trong đó
SO_DONG_NHAT_KY = 400
SO_BUOC = 8                                # dong_goi.py in "[1] … [8] Nén ZIP"
RE_BUOC = re.compile(r'^\[(\d+)\]\s*(.+)$')
# loại gói: mã → (nhãn, cờ dòng lệnh, tên thư mục gốc — tiền tố tên ZIP, mô tả)
LOAI = {
    # 16/11/2026 (người dùng: "giờ đóng gói thì đóng gói full trừ ocr thôi"): bản đầy đủ không kèm OCR — thay luôn bản Không OCR cũ
    'day_du': ('Đầy đủ (không kèm OCR)', [], 'TEN_GOC',
               'Mọi trang, cả phần quản trị cho Gmail quản trị viên; không kèm OCR — Bước 4 và Đổi tên theo mã GCN làm ở máy chủ trung tâm.'),
    'chi_ra_soat': ('Chỉ Rà soát OCR', ['--chi-ra-soat'], 'TEN_GOC_RA_SOAT',
                    'Chỉ trang Rà soát OCR, đọc data\\ trên máy, không kho Drive.'),
    'chi_doi_ten': ('Chỉ Đổi tên theo mã GCN', ['--chi-doi-ten'], 'TEN_GOC_DOI_TEN',
                    'Chỉ trang Đổi tên theo mã GCN, làm trên thư mục của máy (không kèm địa bàn).'),
}
# chế độ của gói (dong_goi --che-do, 14/11/2026 — người dùng chọn "Chế độ máy": gói kho Drive chặn Tiếp nhận, mã QR điện thoại ở Nhập đơn,
# Tiến độ, Báo cáo ngày): mã → (nhãn, mô tả); chỉ loại có chế độ (CO_CHE_DO) — hai bản một trang luôn chế độ máy
CHE_DO = {
    'may': ('Máy', 'Làm trên thư mục data\\ của máy nhận: có Tiếp nhận, mã QR điện thoại, Tiến độ, Báo cáo ngày.'),
    'drive': ('Kho Drive', 'Làm trên kho chung Google Drive, người dùng đăng nhập Gmail; không có Tiếp nhận, mã QR điện thoại, Tiến độ, '
                           'Báo cáo ngày.'),
}
CO_CHE_DO = ('day_du',)
_dg = None


def goc():
    """Thư mục mã nguồn dựng gói (test thay bằng cây tạm)."""
    return config.PROJECT_ROOT


def dg():
    """Module dong_goi/dong_goi.py (không phải gói Python — nạp theo đường dẫn; nhớ một bản cho mỗi lần nạp code)."""
    global _dg
    if _dg is None:
        spec = importlib.util.spec_from_file_location('dong_goi_cua_giao_dien', config.PROJECT_ROOT / 'dong_goi' / 'dong_goi.py')
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _dg = m                     # gán khi đã nạp xong: việc nền và lời gọi trang cùng gọi dg() ngay sau nạp lại code (14/11/2026:
    return _dg                      # bấm Đóng gói ngay sau F5 → AttributeError THU_MUC_DUNG trên module nạp dở)


def lenh_dong_goi(tham_so):
    """Dòng lệnh chạy script (test thay bằng script giả)."""
    return [sys.executable, '-X', 'utf8', '-u', str(goc() / 'dong_goi' / 'dong_goi.py'), *tham_so]


def _f_nhat_ky():
    return goc() / dg().THU_MUC_DUNG / NHAT_KY


def _loai_co():
    """Loại gói dựng được trên máy này — macOS chỉ bản Chỉ Rà soát OCR (như dong_goi.main)."""
    return [m for m in LOAI if sys.platform == 'win32' or m == 'chi_ra_soat']


def _ten_goc():
    return {getattr(dg(), LOAI[m][2]): m for m in LOAI}


def _git(*tham_so):
    r = subprocess.run(['git', *tham_so], cwd=goc(), capture_output=True, text=True, encoding='utf-8', errors='replace')
    return r.stdout.strip() if r.returncode == 0 else ''


def ds_goi():
    """Gói ZIP trong dist/ (tên đúng mẫu <thư mục gốc>[_mac]_<ngày>_<commit>.zip), mới nhất trước."""
    d = goc() / 'dist'
    theo_ten = _ten_goc()
    mau = re.compile(r'^(' + '|'.join(re.escape(t) for t in sorted(theo_ten, key=len, reverse=True)) + r')(_mac)?_(\d{8})_([0-9a-f]+)\.zip$')
    out = []
    for f in d.glob('*.zip') if d.is_dir() else ():
        m = mau.match(f.name)
        if not m:
            continue
        try:
            st = f.stat()
        except OSError:
            continue
        out.append({'ten': f.name, 'loai': LOAI[theo_ten[m.group(1)]][0] + (' (macOS)' if m.group(2) else ''), 'commit': m.group(4),
                    'luc': datetime.fromtimestamp(st.st_mtime).strftime('%d/%m/%Y %H:%M'), 'dung_luong_mb': round(st.st_size / 1e6),
                    '_moc': st.st_mtime})
    out.sort(key=lambda g: g.pop('_moc'), reverse=True)
    return out


def _nhat_ky(n=SO_DONG_NHAT_KY):
    try:
        dong = _f_nhat_ky().read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError:
        return []
    return dong[-n:]


def _tien_do(tv):
    """Bước gần nhất script đã in ("[3] Biên dịch …") → tiến độ của việc."""
    for ln in reversed(_nhat_ky(10 ** 6)):
        m = RE_BUOC.match(ln.strip())
        if m:
            tv.cap_nhat(i=int(m.group(1)), n=SO_BUOC, cau=m.group(2))
            return


def _giet(p):
    """Tắt script và mọi tiến trình con của nó (Nuitka, MSVC, pytest, máy chủ thử)."""
    if sys.platform == 'win32':
        subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'], capture_output=True)
    else:
        p.kill()
    try:
        p.wait(30)
    except subprocess.TimeoutExpired:
        pass


def _cau_loi(ma):
    """Dòng '✗ …' script in khi dừng vì lỗi (LoiDongGoi) → câu báo; không có thì mã thoát."""
    for ln in reversed(_nhat_ky(60)):
        if ln.startswith('✗'):
            return ln[1:].strip()
    return f'Đóng gói dừng giữa chừng (mã {ma}) — xem nhật ký bên dưới.'


def _ham(lenh):
    def ham(tv):
        f = _f_nhat_ky()
        f.parent.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8', 'PYTHONUNBUFFERED': '1'}
        env.pop(config.DATA_ROOT_ENV, None)        # dựng như gõ lệnh ở thư mục dự án: địa bàn kèm gói đọc ở <dự án>/data/
        with open(f, 'w', encoding='utf-8') as out:
            out.write(f'$ dong_goi.py {" ".join(lenh[5:])}\n')
            out.flush()
            # stdin đóng: câu hỏi của Nuitka ("Proceed and download?") tự nhận "no" thay vì chờ đầu vào của máy chủ giao diện mãi
            p = subprocess.Popen(lenh, cwd=goc(), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, env=env,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            tv.du_lieu['pid'] = p.pid
            while p.poll() is None:
                _tien_do(tv)
                if tv.cho(1):
                    _giet(p)
                    out.write('\n⏹ Đã dừng theo yêu cầu.\n')
                    return
        _tien_do(tv)
        if p.returncode:
            raise RuntimeError(_cau_loi(p.returncode))
        g = ds_goi()
        tv.cap_nhat(i=SO_BUOC, n=SO_BUOC, cau='Xong', goi=g[0]['ten'] if g else '')
    return ham


def _viec(dv):
    tv = dv.noi_bo.lay(KHOA)
    if tv is None:
        return None
    return {**tv.to_dict(), 'nhat_ky': _nhat_ky()}


# ------------------------------------------------------------------------------------------------ tuyến
@router.get('')
def tong_quan(dv: DichVu = Depends(dich_vu)):
    """Loại gói (co_che_do: chọn được chế độ của gói), chế độ của gói, địa bàn có thể kèm, commit + cây git còn sửa chưa commit, gói đã dựng, việc đóng gói (đang chạy / lần gần nhất)."""
    co = _loai_co()
    sua = _git('status', '--porcelain', '--untracked-files=no')
    return {'loai': [{'ma': m, 'nhan': LOAI[m][0], 'mo_ta': LOAI[m][3], 'co_che_do': m in CO_CHE_DO} for m in co],
            'che_do': [{'ma': m, 'nhan': n, 'mo_ta': mt} for m, (n, mt) in CHE_DO.items()],
            'dia_ban': dg().dia_ban_co(goc() / 'data'), 'commit': _git('rev-parse', '--short', 'HEAD'),
            'nhanh': _git('rev-parse', '--abbrev-ref', 'HEAD'), 'chua_commit': bool(sua), 'goi': ds_goi(), 'viec': _viec(dv)}


@router.get('/viec')
def viec(dv: DichVu = Depends(dich_vu)):
    """Việc đóng gói + nhật ký (trang hỏi lại mỗi giây khi đang chạy)."""
    return {'viec': _viec(dv)}


class BatDau(BaseModel):
    loai: str
    che_do: str = 'may'                              # 'may' | 'drive' — chỉ loại CO_CHE_DO
    dia_ban: str = 'tat_ca'                          # 'tat_ca' | 'chon' | 'khong'
    chon: list[str] = Field(default_factory=list)    # khi dia_ban = 'chon'
    song_song: int = Field(4, ge=1, le=32)
    chua_commit: bool = False


@router.post('/bat-dau')
def bat_dau(than: BatDau, dv: DichVu = Depends(dich_vu)):
    loai = dinh_danh.trong_danh_sach(than.loai, _loai_co(), 'loai')
    ts = [*LOAI[loai][1], '--song-song', str(than.song_song)]
    if loai in CO_CHE_DO:
        ts += ['--che-do', dinh_danh.trong_danh_sach(than.che_do, list(CHE_DO), 'che_do')]
    if than.chua_commit:
        ts.append('--chua-commit')
    if loai != 'chi_doi_ten':                        # bản chỉ Đổi tên không kèm địa bàn
        if than.dia_ban == 'khong':
            ts += ['--dia-ban', dg().KHONG_KEM]
        elif than.dia_ban == 'chon':
            co = dg().dia_ban_co(goc() / 'data')
            chon = [dinh_danh.trong_danh_sach(d, co, 'dia_ban') for d in dict.fromkeys(than.chon)]
            if not chon:
                raise LoiApi(422, DU_LIEU_SAI, 'Chọn ít nhất một địa bàn kèm theo gói (hoặc chọn Mọi địa bàn / Không kèm).')
            ts += ['--dia-ban', ','.join(chon)]
        elif than.dia_ban != 'tat_ca':
            raise LoiApi(422, DU_LIEU_SAI, 'Cách kèm địa bàn không đúng.')
    dv.noi_bo.chay(KHOA, f'{NHAN} — {LOAI[loai][0]}', KHOA, _ham(lenh_dong_goi(ts)), du_lieu={'loai': loai, 'tham_so': ts},
                        cau_ban='Đang đóng gói — chờ xong (hoặc bấm Dừng) rồi dựng gói khác.')
    return {'viec': _viec(dv)}


@router.post('/dung')
def dung(dv: DichVu = Depends(dich_vu)):
    tv = dv.noi_bo.dang_chay(KHOA)
    return {'da_dung': bool(tv and dv.noi_bo.dung(tv.id))}


@router.get('/tai/{ten}')
def tai(ten: str):
    ten = dinh_danh.trong_danh_sach(ten, [g['ten'] for g in ds_goi()], 'ten')
    return FileResponse(goc() / 'dist' / ten, media_type='application/zip', filename=ten)


@router.post('/mo-thu-muc')
def mo_thu_muc():
    d = goc() / 'dist'
    d.mkdir(exist_ok=True)
    paths.mo_thu_muc(d)
    return {'cau': 'Đã mở thư mục dist trong Explorer.'}
