"""Ghi sổ theo dõi NỀN khi lưu ở trang Rà soát — trên máy chủ trung tâm (16/11/2026; bản trên máy: ui/core/so_nen.py, người dùng chốt
09/11/2026: sổ cập nhật ngay trong lúc rà soát, không chờ Bước 5).

Mỗi lần lưu một dòng rà soát có trạng thái Đã kiểm / Loại bỏ (địa bàn đã có sổ theo dõi trong CSDL, phiên đã có tổng kết Bước 4),
router gọi hen(): một VIỆC HẸN GIỜ `cap_nhat_so` của (phiên, bảng) trong hàng đợi (trung_tam/viec.py, cột `khong_truoc`):
  - chưa có việc mở  → tạo việc, GOM_GIAY giây nữa mới được giao;
  - việc đang chờ    → dời giờ giao tới GOM_GIAY giây sau lần lưu này (gom các lần lưu liên tiếp thành một lượt ghi), nhưng không quá
                       GOM_TOI_DA giây kể từ lúc tạo — nhiều người lưu liên tục thì sổ vẫn được ghi;
  - việc đang chạy   → đánh dấu `lai`: lượt đang chạy đã đọc bảng trước lần lưu này, xong thì máy làm việc hẹn thêm một lượt.
Máy làm việc của máy chủ (trung_tam/lam_viec.py) làm việc đó bằng lam(): dựng đúng vùng tạm của Bước 5 (bo_chay.dung_vung_tam), chạy
    scripts/5_export_ocr_report.py --dot <phiên> --chi-cap-nhat-so
KHÔNG ĐỔI — quy tắc "chỉ hồ sơ đã rà soát hết dòng", đánh dấu Đã thu GCN / CCCD, mã + phiên hồ sơ, thêm thửa vào HỒ SƠ OCR vẫn là mã
của Bước 5 — rồi đưa những ô script đã đổi trên file sổ vào CSDL (theo_doi.ap_tu_file: ô người khác vừa sửa thì giữ của họ). Tóm tắt
script ghi (cap_nhat_so.json) nằm ở ket_qua.tom_tat của việc; trang Rà soát hiện một câu từ đó (cau()), cùng chữ với bản trên máy."""

import json
import logging
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select

from trung_tam import bo_chay, dong_bo, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam import theo_doi as TD
from trung_tam import viec as V
from trung_tam.bo_chay import KhongChayDuoc
from trung_tam.loi import DA_CO, LoiApi

LOAI_VIEC = 'cap_nhat_so'
GOM_GIAY = 60                       # giây chờ kể từ lần lưu cuối rồi mới ghi sổ (như ui/core/so_nen.GOM_GIAY)
GOM_TOI_DA = 300                    # việc đang chờ không bị dời quá ngần này giây kể từ lúc tạo
HAN_SCRIPT = 600
TOM_TAT = 'cap_nhat_so.json'        # khớp 5_export_ocr_report.TOM_TAT_SO
CAU_LOI = 'Sổ theo dõi: lần ghi nền không chạy được — báo quản trị viên'
nhat_ky_may = logging.getLogger('trung_tam.so_nen')


def khoa(phien_ocr_id, bang):
    """`khoa_trung` của việc: mỗi (phiên, bảng) một việc ghi sổ mở."""
    return f'so_nen:{phien_ocr_id}:{bang}'[:200]


def bat(phien, po):
    """Phiên này có ghi sổ nền không: địa bàn đã có sổ theo dõi trong CSDL và phiên đã có tổng kết Bước 4 (Bước 5 cần)."""
    if po.manifest is None or po.tong_ket is None:
        return False
    return phien.execute(select(M.TheoDoiThua.id).where(M.TheoDoiThua.dia_ban_id == po.dia_ban_id).limit(1)).scalar() is not None


def _sau(giay):
    return func.now() + timedelta(seconds=giay)


def hen(phien, ai, po, bang):
    """Hẹn ghi sổ cho (phiên, bảng) sau lần lưu vừa rồi → True khi có việc sẽ ghi (False: phiên không ghi sổ nền — bat())."""
    if not bat(phien, po):
        return False
    k = khoa(po.id, bang)
    v = phien.execute(select(M.Viec).where(M.Viec.dia_ban_id == po.dia_ban_id, M.Viec.khoa_trung == k, M.Viec.trang_thai.in_(V.DANG_MO))
                      .with_for_update()).scalar()
    if v is None:
        try:
            V.tao(phien, ai.nguoi.id if ai else None, po.dia_ban_id, LOAI_VIEC, {'bang': bang}, po.id, k, khong_truoc=_sau(GOM_GIAY))
        except LoiApi as e:
            if e.ma != DA_CO:               # người khác vừa hẹn đúng lúc này: việc của họ chạy sau GOM_GIAY giây, đọc cả lần lưu này
                raise
    elif v.trang_thai == 'cho':
        v.khong_truoc = func.least(_sau(GOM_GIAY), M.Viec.tao_luc + timedelta(seconds=GOM_TOI_DA))
    else:
        v.tham_so = {**(v.tham_so or {}), 'lai': True}
    phien.flush()
    return True


# ------------------------------------------------------------------------------------------------------------ câu cho trang Rà soát
def viec_gan_nhat(phien, po, bang):
    return phien.execute(select(M.Viec).where(M.Viec.dia_ban_id == po.dia_ban_id, M.Viec.loai == LOAI_VIEC, M.Viec.phien_ocr_id == po.id,
                                              M.Viec.khoa_trung == khoa(po.id, bang)).order_by(M.Viec.id.desc()).limit(1)).scalar()


def cau(phien, po, bang):
    """Một câu cho thanh trạng thái trang Rà soát (như bản trên máy: đang chờ / đang ghi / kết quả lần ghi gần nhất / lỗi); None khi
    phiên không ghi sổ nền hoặc chưa có lần ghi nào."""
    if not bat(phien, po):
        return None
    v = viec_gan_nhat(phien, po, bang)
    if v is None:
        return None
    if v.trang_thai == 'loi':
        return CAU_LOI
    RS.loi()
    from core import so_nen as lo
    tt = {'dang_chay': v.trang_thai == 'dang_lam', 'cho': v.trang_thai == 'cho', 'loi': '', 'ma_thoat': 0}
    c = lo.cau_trang_thai(tt, (v.ket_qua or {}).get('tom_tat'), GOM_GIAY)
    return CAU_LOI if c and lo.LOG in c else c          # câu của bản trên máy chỉ tới file log của phiên — máy chủ không có file đó


# ------------------------------------------------------------------------------------------------------------ làm một việc
def chay_cap_nhat_so(goc, ma_dia_ban, ma_phien, bang):
    """Chạy Bước 5 --chi-cap-nhat-so trên vùng tạm → (mã thoát, toàn bộ chữ script in ra)."""
    cfg, _, _ = SS.loi()
    lenh = [sys.executable, '-X', 'utf8', str(bo_chay.GOC_DU_AN / 'scripts' / '5_export_ocr_report.py'), '--dot', ma_phien, '--chi-cap-nhat-so']
    if bang != bo_chay.BANG_MAC_DINH:
        lenh += ['--ra-soat', str(cfg.thu_muc_dot(ma_phien, dot_dir=cfg.duong_dan(goc, ma_dia_ban)['DOT_DIR'])['DOT'] / bang)]
    env = {**os.environ, cfg.DATA_ROOT_ENV: str(goc), 'GTDD_DIA_BAN': ma_dia_ban, 'PYTHONIOENCODING': 'utf-8', cfg.KHO_BACKEND_ENV: 'local'}
    try:
        p = subprocess.run(lenh, env=env, cwd=str(bo_chay.GOC_DU_AN), capture_output=True, text=True, encoding='utf-8', errors='replace',
                           timeout=HAN_SCRIPT)
    except subprocess.TimeoutExpired as e:
        return 124, (e.stdout or '') + f'\n✗ Ghi sổ theo dõi chạy quá {HAN_SCRIPT // 60} phút — đã dừng.'
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def doc_tom_tat(dot):
    """Tóm tắt script vừa ghi ở <thư mục phiên>/log/ → dict (không đọc được → {}). `thoi_gian` đổi sang giờ Việt Nam: script lấy giờ
    của máy chạy (máy chủ ở múi giờ khác), câu trên trang hiện giờ của người làm."""
    try:
        tt = json.loads((Path(dot) / 'log' / TOM_TAT).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    tt['thoi_gian'] = datetime.now(SS.GIO_VN).replace(tzinfo=None).isoformat(timespec='seconds')
    return tt


def lam(nha_may, kho, viec_id, lan_nhan, chay=None):
    """Thực hiện việc `cap_nhat_so` đã nhận (đúng lần nhận `lan_nhan`): dựng vùng tạm → chạy Bước 5 --chi-cap-nhat-so → đưa ô đã đổi
    của sổ vào CSDL → báo xong; có lần lưu trong lúc chạy (`lai`) thì hẹn thêm một lượt. Hỏng thì báo lỗi. → 'xong' | 'loi'."""
    chay = chay or chay_cap_nhat_so
    with tempfile.TemporaryDirectory(prefix='banin_so_nen_') as tam:
        goc = Path(tam)
        try:
            with nha_may() as p:
                v = p.get(M.Viec, viec_id)
                po = p.get(M.PhienOcr, v.phien_ocr_id) if v.phien_ocr_id else None
                if po is None:
                    raise KhongChayDuoc('Việc ghi sổ theo dõi này không gắn với phiên OCR nào.')
                dia_ban = p.get(M.DiaBan, v.dia_ban_id)
                bang = (v.tham_so or {}).get('bang') or bo_chay.BANG_MAC_DINH
                ma_dia_ban, ma_phien, dia_ban_id, po_id = dia_ban.ma, po.ma, dia_ban.id, po.id
                tt = bo_chay.dung_vung_tam(p, goc, po, dia_ban, bang)
                p.rollback()
            if tt['so_truoc'] is None:                           # sổ vừa bị gỡ khỏi CSDL sau lúc hẹn
                tom_tat, so, log_sach = {'cap_nhat_so': {'bo_qua': 'chua_co_so'}}, None, ''
            else:
                ma, log = chay(goc, ma_dia_ban, ma_phien, bang)
                log_sach = (log or '').replace(str(goc), '')[-6000:]
                if ma != 0:
                    raise KhongChayDuoc(bo_chay.cau_loi(log, goc, 'Ghi sổ theo dõi'), log_sach)
                tom_tat, so = doc_tom_tat(tt['dot']), None
            with nha_may.begin() as p:
                if tt['so_truoc'] is not None and tt['so_theo_doi'].is_file():
                    so = TD.ap_tu_file(p, dia_ban_id, tt['so_theo_doi'], tt['so_truoc'])
                    if so['sua'] or so['them']:
                        nhat_ky.ghi(p, None, 'cap_nhat', 'theo_doi', dia_ban_id, sau={**so, 'ra_soat': ma_phien}, dia_ban_id=dia_ban_id)
                        dong_bo.phat(p, 'sua', 'theo_doi', dia_ban_id, dia_ban_id, {**so, 'ra_soat': ma_phien})
                v = V.xong(p, None, viec_id, lan_nhan, {'tom_tat': tom_tat, 'so_theo_doi': so, 'nhat_ky': log_sach})
                if (v.tham_so or {}).get('lai'):                 # có lần lưu sau khi lượt này đọc bảng: ghi thêm một lượt
                    V.tao(p, v.nguoi_tao_id, dia_ban_id, LOAI_VIEC, {'bang': bang}, po_id, v.khoa_trung, khong_truoc=_sau(GOM_GIAY))
            return 'xong'
        except KhongChayDuoc as e:
            cau_, log_loi = str(e), e.nhat_ky
        except LoiApi:
            raise                                                 # mất việc (đã hủy / máy khác nhận): không ghi gì thêm
        except Exception:                                         # noqa: BLE001 — lỗi không lường: việc không được treo ở "đang làm"
            nhat_ky_may.exception('lỗi khi làm việc cap_nhat_so %s', viec_id)
            cau_, log_loi = 'Máy chủ gặp lỗi khi ghi sổ theo dõi — báo quản trị viên.', ''
        with nha_may.begin() as p:
            V.bao_loi(p, None, viec_id, lan_nhan, cau_, ket_qua={'nhat_ky': log_loi} if log_loi else None)
        return 'loi'
