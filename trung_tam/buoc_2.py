"""Bước 2 trên máy chủ trung tâm: thêm thửa của một phiên Bước 1 vào sổ theo dõi trong CSDL (bảng theo_doi_thua) — thay cho việc chạy
Bước 2 ở máy quản trị rồi nhập đè cả sổ (`nhap-so-theo-doi --ghi-de` xóa mọi ô người khác đã sửa trên máy chủ).

Cùng cách với Bước 5 (trung_tam/bo_chay.py): dựng một VÙNG TẠM có đúng thứ scripts/2_gcn_tracker.py đọc rồi chạy script đó KHÔNG ĐỔI
(GTDD_DATA_ROOT trỏ vào vùng tạm) — đọc bốn sheet nguồn, bỏ dòng thiếu / lặp khóa, ghép với sổ đang có, ghi "Xung đột nguồn" vẫn là mã
của Bước 2.

Vùng tạm <gốc>/data/<tỉnh>/<xã>/:
  dia_ban.json, thon.json                  như Bước 5 (bo_chay.dung_dia_ban)
  dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx  bản đang có trong cây tệp của địa bàn (trung_tam/tep_dia_ban.py — việc Bước 1 của máy thợ
                                           ghi vào, hoặc `day_len --tep dot/<phiên>/phan_loai`)
  theo_doi/THEO_DOI_GCN.xlsx                sổ dựng lại từ CSDL (theo_doi.dung_file); địa bàn chưa có sổ thì Bước 2 tạo sổ mới

Xong thì theo_doi.ap_tu_file đưa về CSDL ĐÚNG hai thứ Bước 2 được làm với sổ: thửa mới (nối cuối sheet THEO DÕI) và ô COT_DIEN còn
trống của dòng cũ (xã / tờ-thửa 3 cấp) — như Bước 2 trên kho Drive (ghi_tracker_sheets). Cột vàng và mọi ô khác của dòng cũ không
đụng tới, nên người đang sửa sổ trong lúc Bước 2 chạy không mất gì. Sheet "Xung đột nguồn" không lưu thành bảng: số dòng + 200 dòng
đầu nằm ở `ket_qua.xung_dot` của việc.

Việc `buoc_2` do máy làm việc của máy chủ (`python -m trung_tam.lam_viec`) thực hiện bằng lam() — không cần máy quản trị."""

import logging
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import openpyxl
from sqlalchemy import select

from trung_tam import bo_chay, dong_bo, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import so_sach as SS
from trung_tam import tep_dia_ban as TDB
from trung_tam import theo_doi as TD
from trung_tam import viec as V
from trung_tam.bo_chay import KhongChayDuoc
from trung_tam.kho_tep import KhongCoTep
from trung_tam.loi import DU_LIEU_SAI, LoiApi

LOAI_VIEC = 'buoc_2'
KHOA_TRUNG = 'so_theo_doi'          # một địa bàn một việc Bước 2 mở: hai lượt cùng thêm thửa vào một sổ thì phải lần lượt
HAN_SCRIPT = 1500
SO_XUNG_DOT_GIU = 200
CHUA_CO_TEP = 'chua_co_tep'
nhat_ky_may = logging.getLogger('trung_tam.buoc_2')


def duong_nguon(dot):
    """Đường dẫn của danh sách phân loại phiên `dot` trong cây tệp của địa bàn."""
    cfg, _, _ = SS.loi()
    return f'dot/{dot}/phan_loai/{cfg.PHAN_LOAI_FILE}'


def cac_phien(phien, dia_ban_id):
    """Phiên Bước 1 có danh sách phân loại trên máy chủ → [{'ma', 'sua_luc'}], mới sửa trước."""
    cfg, _, _ = SS.loi()
    duoi = f'/phan_loai/{cfg.PHAN_LOAI_FILE}'
    ds = [{'ma': d[len('dot/'):-len(duoi)], 'sua_luc': t['sua_luc']} for d, t in TDB.doc(phien, dia_ban_id, 'dot/').items()
          if d.endswith(duoi) and '/' not in d[len('dot/'):-len(duoi)]]
    return sorted(ds, key=lambda x: x['sua_luc'], reverse=True)


def viec_gan_nhat(phien, dia_ban_id):
    """Việc Bước 2 tạo sau cùng của địa bàn (đang chờ / đang chạy / đã kết thúc), hoặc None."""
    return phien.execute(select(M.Viec).where(M.Viec.dia_ban_id == dia_ban_id, M.Viec.loai == LOAI_VIEC)
                         .order_by(M.Viec.id.desc()).limit(1)).scalar()


def xep(phien, ai, dia_ban, dot):
    """Xếp việc Bước 2 cho phiên Bước 1 `dot` → Viec. Phiên chưa có danh sách phân loại trên máy chủ → 422 chua_co_tep; địa bàn đang
    có việc Bước 2 mở → 409 da_co."""
    cfg, _, _ = SS.loi()
    dot = cfg.nfc(dot or '').strip()
    if not dot or cfg.loi_ma_phien(dot):
        raise LoiApi(422, DU_LIEU_SAI, cfg.loi_ma_phien(dot) if dot else 'Thiếu mã phiên.', truong='dot')
    if TDB.mot(phien, dia_ban.id, duong_nguon(dot)) is None:
        raise LoiApi(422, CHUA_CO_TEP, f'Phiên {dot} chưa có danh sách phân loại trên máy chủ — chạy Bước 1 phân loại trước.', truong='dot')
    return V.tao(phien, ai.nguoi.id, dia_ban.id, LOAI_VIEC, {'dot': dot}, None, KHOA_TRUNG)


# ------------------------------------------------------------------------------------------------------------ vùng tạm + chạy script
def dung_vung_tam(phien, kho, goc, dia_ban, dot):
    """Dựng cây data/ của Bước 2 dưới `goc` → (file nguồn, file sổ, bản sổ lúc dựng {(tab, Mã tờ-thửa): dòng} | None khi chưa có sổ)."""
    cfg, _, _ = SS.loi()
    tep = TDB.mot(phien, dia_ban.id, duong_nguon(dot))
    if tep is None:
        raise KhongChayDuoc(f'Phiên {dot} không còn danh sách phân loại trên máy chủ — chạy Bước 1 phân loại rồi chạy lại.')
    try:
        trong_kho = kho.mo(tep[1])
    except KhongCoTep:
        raise KhongChayDuoc(f'Máy chủ thiếu tệp danh sách phân loại của phiên {dot} — quản trị viên đưa file của phiên lên lại.') from None
    dd = bo_chay.dung_dia_ban(phien, goc, dia_ban)
    nguon = cfg.thu_muc_dot(dot, dot_dir=dd['DOT_DIR'])['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE
    nguon.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(trong_kho, nguon)
    so = Path(dd['THEO_DOI_PATH'])
    return nguon, so, TD.dung_file(phien, dia_ban.id, so)


def chay_buoc_2(goc, ma_dia_ban, nguon):
    """Chạy scripts/2_gcn_tracker.py trên vùng tạm → (mã thoát, toàn bộ chữ script in ra)."""
    cfg, _, _ = SS.loi()
    lenh = [sys.executable, '-X', 'utf8', str(bo_chay.GOC_DU_AN / 'scripts' / '2_gcn_tracker.py'), '--input', str(nguon)]
    env = {**os.environ, cfg.DATA_ROOT_ENV: str(goc), 'GTDD_DIA_BAN': ma_dia_ban, 'PYTHONIOENCODING': 'utf-8', cfg.KHO_BACKEND_ENV: 'local'}
    try:
        p = subprocess.run(lenh, env=env, cwd=str(bo_chay.GOC_DU_AN), capture_output=True, text=True, encoding='utf-8', errors='replace',
                           timeout=HAN_SCRIPT)
    except subprocess.TimeoutExpired as e:
        return 124, (e.stdout or '') + f'\n✗ Bước 2 chạy quá {HAN_SCRIPT // 60} phút — đã dừng.'
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def doc_xung_dot(so):
    """Sheet "Xung đột nguồn" của file sổ Bước 2 vừa ghi → {'tong', 'khong_con_trong_nguon', 'cot', 'dong'}: `dong` là SO_XUNG_DOT_GIU
    dòng đầu, mỗi dòng theo thứ tự `cot` (CONFLICT_COLUMNS của Bước 2). Thửa không còn trong nguồn (thửa của phiên Bước 1 khác, thửa đã
    thu hồi…) đếm riêng — địa bàn chạy Bước 1 nhiều phiên thì phần lớn dòng là loại này."""
    _, T = TD.loi()
    kq = {'tong': 0, 'khong_con_trong_nguon': 0, 'cot': list(T.CONFLICT_COLUMNS), 'dong': []}
    wb = openpyxl.load_workbook(so, read_only=True)
    try:
        if T.CONFLICT_SHEET not in wb.sheetnames:
            return kq
        for d in wb[T.CONFLICT_SHEET].iter_rows(min_row=2, max_col=len(T.CONFLICT_COLUMNS), values_only=True):
            if not any(v not in (None, '') for v in d):
                continue
            kq['tong'] += 1
            kq['khong_con_trong_nguon'] += d[1] == '(dòng)'
            if len(kq['dong']) < SO_XUNG_DOT_GIU:
                kq['dong'].append(['' if v is None else str(v) for v in d])
    finally:
        wb.close()
    return kq


# ------------------------------------------------------------------------------------------------------------ làm một việc
def lam(nha_may, kho, viec_id, lan_nhan, chay=None):
    """Thực hiện việc `buoc_2` đã nhận (đúng lần nhận `lan_nhan`): dựng vùng tạm → chạy Bước 2 → đưa thửa mới + ô vừa điền vào CSDL →
    báo xong; hỏng thì báo lỗi kèm câu cho người dùng. Vùng tạm xóa khi xong. → 'xong' | 'loi'."""
    chay = chay or chay_buoc_2
    _, T = TD.loi()
    with tempfile.TemporaryDirectory(prefix='banin_buoc2_') as tam:
        goc = Path(tam)
        try:
            with nha_may() as p:
                v = p.get(M.Viec, viec_id)
                dia_ban = p.get(M.DiaBan, v.dia_ban_id)
                dot, ma_dia_ban, dia_ban_id = (v.tham_so or {}).get('dot') or '', dia_ban.ma, dia_ban.id
                nguon, so, so_truoc = dung_vung_tam(p, kho, goc, dia_ban, dot)
                p.rollback()
            ma, log = chay(goc, ma_dia_ban, nguon)
            log_sach = (log or '').replace(str(goc), '')[-6000:]
            if ma != 0:
                raise KhongChayDuoc(bo_chay.cau_loi(log, goc, 'Bước 2'), log_sach)
            if not so.is_file():
                raise KhongChayDuoc('Bước 2 chạy xong nhưng không thấy sổ theo dõi — báo quản trị viên xem nhật ký của việc.', log_sach)
            xung_dot = doc_xung_dot(so)
            with nha_may.begin() as p:
                kq = TD.ap_tu_file(p, dia_ban_id, so, so_truoc or {}, chi_cot=T.COT_DIEN)
                tom_tat = {**kq, 'buoc_2': dot, 'so_moi': so_truoc is None, 'xung_dot': xung_dot['tong']}
                if kq['sua'] or kq['them']:
                    nhat_ky.ghi(p, None, 'cap_nhat', 'theo_doi', dia_ban_id, sau=tom_tat, dia_ban_id=dia_ban_id)
                    dong_bo.phat(p, 'sua', 'theo_doi', dia_ban_id, dia_ban_id, tom_tat)
                V.xong(p, None, viec_id, lan_nhan, {'so_theo_doi': {**kq, 'so_moi': so_truoc is None}, 'xung_dot': xung_dot, 'nhat_ky': log_sach})
            return 'xong'
        except KhongChayDuoc as e:
            cau, log_loi = str(e), e.nhat_ky
        except LoiApi:
            raise                                                 # mất việc (đã hủy / máy khác nhận): không ghi gì thêm
        except Exception:                                         # noqa: BLE001 — lỗi không lường: việc không được treo ở "đang làm"
            nhat_ky_may.exception('lỗi khi làm việc buoc_2 %s', viec_id)
            cau, log_loi = 'Máy chủ gặp lỗi khi chạy Bước 2 — báo quản trị viên.', ''
        with nha_may.begin() as p:
            V.bao_loi(p, None, viec_id, lan_nhan, cau, ket_qua={'nhat_ky': log_loi} if log_loi else None)
        return 'loi'
