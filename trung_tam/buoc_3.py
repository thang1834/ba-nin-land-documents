"""Bước 3 trên máy chủ trung tâm: tạo đơn đăng ký Word từ sổ theo dõi trong CSDL (bảng theo_doi_thua) cho một phiên — không cần máy
quản trị (python-docx, không cần LibreOffice hay GPU).

Cùng cách với Bước 2 / Bước 5 (trung_tam/buoc_2.py, trung_tam/bo_chay.py): dựng một VÙNG TẠM có đúng thứ scripts/3_generate_forms.py
đọc rồi chạy script đó KHÔNG ĐỔI (GTDD_DATA_ROOT trỏ vào vùng tạm) — điều kiện tạo đơn, gom nông nghiệp theo chủ, tên file, Kính gửi /
địa danh theo địa bàn, LY_DO_CHUA_TAO vẫn là mã của Bước 3.

Vùng tạm <gốc>/data/<tỉnh>/<xã>/:
  dia_ban.json, thon.json                      như Bước 5 (bo_chay.dung_dia_ban) — Kính gửi, địa danh theo địa bàn
  theo_doi/THEO_DOI_GCN.xlsx                    sổ dựng lại từ CSDL (theo_doi.dung_file); địa bàn chưa có sổ thì không chạy
  dot/<phiên>/bieu_mau/<THU_MUC_DON>/…           đơn đang có của phiên trong cây tệp của địa bàn — để Bước 3 dời đơn không tạo lại /
                                                đơn khác bản vừa sinh sang _cu_<giờ>/ như trên máy

Xong thì cây tệp dot/<phiên>/bieu_mau/ của địa bàn thành đúng như vùng tạm: mọi file Bước 3 vừa ghi (đơn, _cu_<giờ>/, LY_DO_CHUA_TAO)
vào cây tệp (trung_tam/tep_dia_ban.py), đơn cũ Bước 3 đã dời đi thì bỏ khỏi chỗ cũ (vẫn còn ở _cu_<giờ>/). Sổ theo dõi không đổi.

Việc `buoc_3` do máy làm việc của máy chủ (`python -m trung_tam.lam_viec`) thực hiện bằng lam()."""

import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import openpyxl
from sqlalchemy import func, select

from trung_tam import bo_chay
from trung_tam import mo_hinh as M
from trung_tam import so_sach as SS
from trung_tam import tep_dia_ban as TDB
from trung_tam import theo_doi as TD
from trung_tam import viec as V
from trung_tam.bo_chay import KhongChayDuoc
from trung_tam.kho_tep import KhongCoTep
from trung_tam.loi import DU_LIEU_SAI, LoiApi

LOAI_VIEC = 'buoc_3'
HAN_SCRIPT = 1500
CHUA_CO_SO = 'chua_co_so'
# Thư mục đơn của scripts/3_generate_forms.py (main: dirs) — đơn đang có ở đây được đưa vào vùng tạm; _cu_<giờ>/ và LY_DO thì không
THU_MUC_DON = {'dat_o': 'dat_o', 'nn1': 'nong_nghiep_1chu1thua', 'nnN': 'nong_nghiep_1chunhieuthua'}
nhat_ky_may = logging.getLogger('trung_tam.buoc_3')


def tien_to(dot):
    """Thư mục đơn của phiên `dot` trong cây tệp của địa bàn."""
    return f'dot/{dot}/bieu_mau/'


def xep(phien, ai, dia_ban, dot):
    """Xếp việc Bước 3 cho phiên `dot` → Viec. Địa bàn chưa có sổ theo dõi trên máy chủ → 422 chua_co_so; phiên đang có việc Bước 3 mở
    → 409 da_co."""
    cfg, _, _ = SS.loi()
    dot = cfg.nfc(dot or '').strip()
    if not dot or cfg.loi_ma_phien(dot):
        raise LoiApi(422, DU_LIEU_SAI, cfg.loi_ma_phien(dot) if dot else 'Thiếu mã phiên.', truong='dot')
    if not phien.execute(select(func.count()).select_from(M.TheoDoiThua).where(M.TheoDoiThua.dia_ban_id == dia_ban.id)).scalar():
        raise LoiApi(422, CHUA_CO_SO, 'Địa bàn chưa có sổ theo dõi trên máy chủ — chạy Bước 2 (Thêm thửa từ Bước 1) trước.')
    return V.tao(phien, ai.nguoi.id, dia_ban.id, LOAI_VIEC, {'dot': dot}, None, f'{LOAI_VIEC}:{dot}')


# ------------------------------------------------------------------------------------------------------------ vùng tạm + chạy script
def dung_vung_tam(phien, kho, goc, dia_ban, dot):
    """Dựng cây data/ của Bước 3 dưới `goc` → (thư mục bieu_mau/ của phiên trong vùng tạm, {đường dẫn cây tệp: sha256} của đơn đang có
    đã đưa vào). Đơn có trong CSDL mà kho tệp không còn thì bỏ qua (không đưa vào, cũng không bị xóa khỏi cây tệp)."""
    cfg, _, _ = SS.loi()
    dd = bo_chay.dung_dia_ban(phien, goc, dia_ban)
    if TD.dung_file(phien, dia_ban.id, Path(dd['THEO_DOI_PATH'])) is None:
        raise KhongChayDuoc('Địa bàn chưa có sổ theo dõi trên máy chủ — chạy Bước 2 (Thêm thửa từ Bước 1) trước.')
    ra = Path(cfg.thu_muc_dot(dot, dot_dir=dd['DOT_DIR'])['BIEU_MAU'])
    tt, da_dua = tien_to(dot), {}
    for duong, t in TDB.doc(phien, dia_ban.id, tt).items():
        con = duong[len(tt):]
        if con.split('/')[0] not in THU_MUC_DON.values():
            continue
        try:
            trong_kho = kho.mo(t['sha256'])
        except KhongCoTep:
            continue
        dich = ra / con
        dich.parent.mkdir(parents=True, exist_ok=True)
        dich.write_bytes(Path(trong_kho).read_bytes())
        da_dua[duong] = t['sha256']
    return ra, da_dua


def chay_buoc_3(goc, ma_dia_ban, dot):
    """Chạy scripts/3_generate_forms.py trên vùng tạm → (mã thoát, toàn bộ chữ script in ra)."""
    cfg, _, _ = SS.loi()
    lenh = [sys.executable, '-X', 'utf8', str(bo_chay.GOC_DU_AN / 'scripts' / '3_generate_forms.py'), '--dot', dot]
    env = {**os.environ, cfg.DATA_ROOT_ENV: str(goc), 'GTDD_DIA_BAN': ma_dia_ban, 'PYTHONIOENCODING': 'utf-8', cfg.KHO_BACKEND_ENV: 'local'}
    try:
        p = subprocess.run(lenh, env=env, cwd=str(bo_chay.GOC_DU_AN), capture_output=True, text=True, encoding='utf-8', errors='replace',
                           timeout=HAN_SCRIPT)
    except subprocess.TimeoutExpired as e:
        return 124, (e.stdout or '') + f'\n✗ Bước 3 chạy quá {HAN_SCRIPT // 60} phút — đã dừng.'
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def dem_ket_qua(ra, dot):
    """Thư mục bieu_mau/ sau khi Bước 3 chạy → {'don': {khóa THU_MUC_DON: số đơn}, 'chua_tao', 'loi', 'ly_do'}: số dòng hai sheet của
    LY_DO_CHUA_TAO_<phiên>.xlsx và đường dẫn của nó trong cây tệp (None khi không có)."""
    kq = {'don': {k: len(list((ra / t).glob('*.docx'))) for k, t in THU_MUC_DON.items()}, 'chua_tao': 0, 'loi': 0, 'ly_do': None}
    f = ra / f'LY_DO_CHUA_TAO_{dot}.xlsx'
    if f.is_file():
        kq['ly_do'] = tien_to(dot) + f.name
        wb = openpyxl.load_workbook(f, read_only=True)
        try:
            for sheet, k in (('Chưa tạo', 'chua_tao'), ('Lỗi', 'loi')):
                if sheet in wb.sheetnames:
                    kq[k] = sum(1 for d in wb[sheet].iter_rows(min_row=2, values_only=True) if any(v not in (None, '') for v in d))
        finally:
            wb.close()
    return kq


# ------------------------------------------------------------------------------------------------------------ làm một việc
def lam(nha_may, kho, viec_id, lan_nhan, chay=None):
    """Thực hiện việc `buoc_3` đã nhận (đúng lần nhận `lan_nhan`): dựng vùng tạm → chạy Bước 3 → thư mục bieu_mau/ của phiên vào cây
    tệp → báo xong; hỏng thì báo lỗi kèm câu cho người dùng. Vùng tạm xóa khi xong. → 'xong' | 'loi'."""
    chay = chay or chay_buoc_3
    with tempfile.TemporaryDirectory(prefix='banin_buoc3_') as tam:
        goc = Path(tam)
        try:
            with nha_may() as p:
                v = p.get(M.Viec, viec_id)
                dia_ban = p.get(M.DiaBan, v.dia_ban_id)
                dot, ma_dia_ban, dia_ban_id = (v.tham_so or {}).get('dot') or '', dia_ban.ma, dia_ban.id
                ra, da_dua = dung_vung_tam(p, kho, goc, dia_ban, dot)
                p.rollback()
            ma, log = chay(goc, ma_dia_ban, dot)
            log_sach = (log or '').replace(str(goc), '')[-6000:]
            if ma != 0:
                raise KhongChayDuoc(bo_chay.cau_loi(log, goc, 'Bước 3'), log_sach)
            dem = dem_ket_qua(ra, dot)
            cac_tep = []
            for f in sorted(ra.rglob('*')):
                if f.is_file():
                    sha256, co, _ = kho.nhap(f)
                    cac_tep.append((tien_to(dot) + f.relative_to(ra).as_posix(), sha256, co))
            con_lai = {d for d, _, _ in cac_tep}
            with nha_may.begin() as p:
                tep = TDB.ghi(p, dia_ban_id, cac_tep, None, viec_id)
                tep['bo'] = TDB.xoa(p, dia_ban_id, [d for d in da_dua if d not in con_lai])
                V.xong(p, None, viec_id, lan_nhan, {**dem, 'tep': tep, 'nhat_ky': log_sach})
            return 'xong'
        except KhongChayDuoc as e:
            cau, log_loi = str(e), e.nhat_ky
        except LoiApi:
            raise                                                 # mất việc (đã hủy / máy khác nhận): không ghi gì thêm
        except Exception:                                         # noqa: BLE001 — lỗi không lường: việc không được treo ở "đang làm"
            nhat_ky_may.exception('lỗi khi làm việc buoc_3 %s', viec_id)
            cau, log_loi = 'Máy chủ gặp lỗi khi chạy Bước 3 — báo quản trị viên.', ''
        with nha_may.begin() as p:
            V.bao_loi(p, None, viec_id, lan_nhan, cau, ket_qua={'nhat_ky': log_loi} if log_loi else None)
        return 'loi'
