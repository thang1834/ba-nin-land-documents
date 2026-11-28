"""Ghi sổ theo dõi NỀN khi lưu ở trang Rà soát — trên máy chủ trung tâm (16/11/2026; bản trên máy: ui/core/so_nen.py, người dùng chốt
09/11/2026: sổ cập nhật ngay trong lúc rà soát, không chờ Bước 5).

Mỗi lần lưu một dòng rà soát có trạng thái Đã kiểm / Loại bỏ (địa bàn đã có sổ theo dõi trong CSDL, phiên đã có tổng kết Bước 4),
router gọi hen(): một VIỆC HẸN GIỜ `cap_nhat_so` của (phiên, bảng) trong hàng đợi (trung_tam/viec.py, cột `khong_truoc`):
  - chưa có việc mở  → tạo việc, GOM_GIAY giây nữa mới được giao;
  - việc đang chờ    → dời giờ giao tới GOM_GIAY giây sau lần lưu này (gom các lần lưu liên tiếp thành một lượt ghi), nhưng không quá
                       GOM_TOI_DA giây kể từ lúc tạo — nhiều người lưu liên tục thì sổ vẫn được ghi;
  - việc đang chạy   → đánh dấu `lai`: lượt đang chạy đã đọc bảng trước lần lưu này, xong thì máy làm việc hẹn thêm một lượt.
Máy làm việc của máy chủ (trung_tam/lam_viec.py) làm việc đó bằng lam(). Từ 22/11/2026 đi THẲNG TRÊN CSDL (_luot_thang): đọc bảng rà soát,
dòng máy đọc, danh sách đã làm và sổ từ CSDL, gọi 5_export_ocr_report.cap_nhat_so_thang ngay trong tiến trình — cùng các hàm mà
`--chi-cap-nhat-so` dùng, nên quy tắc "chỉ hồ sơ đã rà soát hết dòng", đánh dấu Đã thu GCN / CCCD, mã + phiên hồ sơ, thêm thửa vào HỒ SƠ
OCR vẫn là mã của Bước 5 / Bước 2 — rồi đưa đúng ô đã đổi vào CSDL (theo_doi.ap_so: ô người khác vừa sửa thì giữ của họ). Không file xlsx
nào: sổ một xã ~30.000 dòng dựng thành file rồi nạp, ghi lại mất gần một phút mỗi lượt.
Đường cũ (_luot_qua_file: vùng tạm của Bước 5 rồi chạy script trong tiến trình con) giữ làm đường lùi: đặt biến môi trường
TRUNG_TAM_SO_NEN_CU=1 cho máy làm việc rồi khởi động lại nó.
Tóm tắt (như script ghi cap_nhat_so.json) nằm ở ket_qua.tom_tat của việc; trang Rà soát hiện một câu từ đó (cau()), cùng chữ với bản trên
máy."""

import importlib
import io
import json
import logging
import os
import subprocess
import tempfile
import traceback
from contextlib import contextmanager, redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select

from trung_tam import bo_chay, dong_bo, lich_su, nhat_ky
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
DUONG_CU = 'TRUNG_TAM_SO_NEN_CU'    # biến môi trường: 1 = chạy Bước 5 trên vùng tạm như trước 22/11/2026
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
    """Chạy Bước 5 --chi-cap-nhat-so trên vùng tạm → (mã thoát, toàn bộ chữ script in ra). BANIN_LENH_RUST có buoc-5: lệnh Rust
    `banin buoc-5` qua lớp bọc của scripts/lenh_rust.py (nhường mã 75 → script Python), như bo_chay.chay_buoc_5; mặc định Python."""
    cfg, _, _ = SS.loi()
    import lenh_rust
    lenh = lenh_rust.lenh(bo_chay.GOC_DU_AN / 'scripts' / '5_export_ocr_report.py', ['--dot', ma_phien, '--chi-cap-nhat-so'])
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
    tt['thoi_gian'] = _gio_vn()
    return tt


def _gio_vn():
    """Giờ Việt Nam lúc ghi xong (`thoi_gian` của tóm tắt): Bước 5 lấy giờ của máy chạy, máy chủ ở múi giờ khác."""
    return datetime.now(SS.GIO_VN).replace(tzinfo=None).isoformat(timespec='seconds')


def _luot_qua_file(phien, goc, po, dia_ban, bang, chay):
    """Đường cũ: dựng vùng tạm → chạy Bước 5 --chi-cap-nhat-so (chay) → so file sổ. → hàm tinh() như _luot_thang."""
    ma_dia_ban, ma_phien, dia_ban_id = dia_ban.ma, po.ma, dia_ban.id
    tt = bo_chay.dung_vung_tam(phien, goc, po, dia_ban, bang)

    def tinh():
        if tt['so_truoc'] is None:                               # sổ vừa bị gỡ khỏi CSDL sau lúc hẹn
            return {'cap_nhat_so': {'bo_qua': 'chua_co_so'}}, '', None
        ma, log = chay(goc, ma_dia_ban, ma_phien, bang)
        log_sach = (log or '').replace(str(goc), '')[-6000:]
        if ma != 0:
            raise KhongChayDuoc(bo_chay.cau_loi(log, goc, 'Ghi sổ theo dõi'), log_sach)
        ap = (lambda p: TD.ap_tu_file(p, dia_ban_id, tt['so_theo_doi'], tt['so_truoc'])) if tt['so_theo_doi'].is_file() else None
        return doc_tom_tat(tt['dot']), log_sach, ap
    return tinh


@contextmanager
def _config_dia_ban(goc, ma_dia_ban):
    """scripts/config trỏ vào địa bàn của việc trong vùng tạm `goc` (bảng quy đổi tờ, mã xã… đọc từ dia_ban.json, thon.json ở đó), xong
    thì trả lại như cũ. Hằng của module là chung cho cả tiến trình: chỉ dùng trong máy làm việc (một việc một lúc), không dùng trong tiến
    trình phục vụ yêu cầu."""
    cfg, _, _ = SS.loi()
    cu = {k: getattr(cfg, k) for k in (*cfg.duong_dan(goc, ma_dia_ban), 'DATA_ROOT', 'MAU_ROOT')}
    cfg.dat_dia_ban(ma_dia_ban, root=goc, root_mau=cfg.PROJECT_ROOT)
    try:
        yield
    finally:
        vars(cfg).update(cu)


def _luot_thang(phien, goc, po, dia_ban, bang):
    """Đọc mọi thứ một lượt ghi sổ cần từ CSDL → hàm tinh() (không đụng CSDL) → (tóm tắt, nhật ký, ap): ap(phiên) ghi phần đã đổi vào
    CSDL, None khi không có sổ."""
    _, review = RS.loi()
    _, T = TD.loi()
    ma_dia_ban, ma_phien, dia_ban_id, manifest = dia_ban.ma, po.ma, dia_ban.id, po.manifest
    ban_ghi = bo_chay.bang_cac_phien(phien, [po], bang)[po.id]
    so_truoc = TD.doc_so(phien, dia_ban_id)
    if not so_truoc:                                             # sổ vừa bị gỡ khỏi CSDL sau lúc hẹn
        return lambda: ({'cap_nhat_so': {'bo_qua': 'chua_co_so'}}, '', None)
    bo_chay.dung_dia_ban(phien, goc, dia_ban, bieu_1=False)
    dl, _ = SS.doc_da_lam(phien, dia_ban_id)
    reviewed = bo_chay.dong_nhu_buoc_5(phien, po, bang, ban_ghi)
    for d in reviewed:                                           # bốn cột nhận dạng cũng như đọc lại từ file bảng
        for k in ('_id', '_ma_ho_so', '_trang_thai', '_ghi_chu_kiem'):
            d[k] = review._chu(review.sach(d[k]))
    # chỉ ba khóa Bước 5 đọc trong JSON hồ sơ, theo thứ tự mã như thư mục ho_so/ — phần còn lại (chữ OCR từng trang) rất lớn
    cac_hs = [{k: v for k, v in (('ma_ho_so', ma), ('id_dau', id_dau), ('rows', rows)) if v is not None}
              for ma, id_dau, rows in phien.execute(select(M.HoSo.ket_qua['ma_ho_so'], M.HoSo.ket_qua['id_dau'], M.HoSo.ket_qua['rows'])
                                                    .where(M.HoSo.phien_ocr_id == po.id).order_by(M.HoSo.ma))]

    def tinh():
        buoc_5 = importlib.import_module('5_export_ocr_report')  # tên file bắt đầu bằng số: không import thường được
        so, chu = T.SoDong(so_truoc), io.StringIO()
        try:
            with _config_dia_ban(goc, ma_dia_ban), redirect_stdout(chu):
                tom_tat = buoc_5.cap_nhat_so_thang(ma_phien, manifest, cac_hs, Path(bang), reviewed, dl,
                                                   lambda cap_nhat, **kw: T.danh_dau(so, cap_nhat, **kw)[0])
        except (Exception, SystemExit) as e:                     # noqa: BLE001 — như script dừng giữa chừng: việc báo lỗi kèm nhật ký
            log = chu.getvalue() + (f'{e}' if isinstance(e, SystemExit) else traceback.format_exc())
            raise KhongChayDuoc(bo_chay.cau_loi(log, goc, 'Ghi sổ theo dõi'), log.replace(str(goc), '')[-6000:]) from e
        tom_tat['thoi_gian'] = _gio_vn()
        return tom_tat, chu.getvalue().replace(str(goc), '')[-6000:], lambda p: TD.ap_so(p, dia_ban_id, so)
    return tinh


def lam(nha_may, kho, viec_id, lan_nhan, chay=None):
    """Thực hiện việc `cap_nhat_so` đã nhận (đúng lần nhận `lan_nhan`): đọc CSDL → áp quy tắc của Bước 5 → đưa ô đã đổi của sổ vào CSDL
    → báo xong; có lần lưu trong lúc chạy (`lai`) thì hẹn thêm một lượt. Hỏng thì báo lỗi. chay: hàm chạy script thay cho bản thật — đi
    đường cũ qua file (test; DUONG_CU=1 cũng đi đường đó). → 'xong' | 'loi'."""
    if chay is None and os.environ.get(DUONG_CU) == '1':
        chay = chay_cap_nhat_so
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
                ma_phien, dia_ban_id, po_id, nguoi_xep = po.ma, dia_ban.id, po.id, v.nguoi_tao_id
                tinh = _luot_qua_file(p, goc, po, dia_ban, bang, chay) if chay else _luot_thang(p, goc, po, dia_ban, bang)
                p.rollback()
            tom_tat, log_sach, ap = tinh()
            with nha_may.begin() as p:
                TD.khoa_ghi_so(p, dia_ban_id)                       # Bước 5 ở làn kia có thể đang ghi cùng sổ
                lich_su.dat_viec(p, nguoi_xep)
                so = ap(p) if ap else None
                if so is not None:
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
