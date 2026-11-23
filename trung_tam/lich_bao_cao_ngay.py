"""Lịch tự cập nhật Báo cáo ngày trên máy chủ trung tâm (20/11/2026, người dùng: "11h tối tự động cập nhật báo cáo ngày").

Mỗi ngày lúc 23:00 giờ Việt Nam, máy chủ làm đúng việc của nút ▶ Cập nhật hôm nay (routers/tien_do_bao_cao_ngay.cap_nhat) cho MỌI địa bàn
đã khai thôn / TDP: tạo file nếu chưa có, ghi số lũy kế của từng thôn, tóm tắt ghi "máy chủ trung tâm (tự động lúc 23:00)", nhật ký
`bao_cao_ngay` không người, rồi đưa bản mới lên Google Sheet của địa bàn (nếu máy chủ nối Drive).

- Chạy trong chính tiến trình API (một luồng nền, `python -m trung_tam` bật — trung_tam/__main__.py); app dựng trong test không bật. Nhiều
  tiến trình cùng bật thì chỉ tiến trình giữ khóa nền (app.state.nen, giữ suốt đời tiến trình) chạy.
- Mỗi địa bàn một giao dịch riêng, dưới cùng khóa với nút (lệnh ghi của tab đang chạy thì chờ nhau); địa bàn không cập nhật được (chưa
  thôn nào có thửa Bước 1 hay hồ sơ, file hỏng) → bỏ qua, không tạo file, chỉ ghi log; địa bàn sau vẫn chạy.
- Máy chủ tắt đúng lúc 23:00 thì hôm đó không chạy bù (người vận hành bấm nút như trước)."""

import logging
import threading
import time
from datetime import datetime, timedelta

from sqlalchemy import select

from trung_tam import mo_hinh as M
from trung_tam import lich_su, nhat_ky
from trung_tam import so_sach as SS
from trung_tam.routers import tien_do_bao_cao_ngay as R

LOG = logging.getLogger(__name__)
GIO_CHAY = 23                                   # giờ Việt Nam
EMAIL = f'tự động lúc {GIO_CHAY}:00'           # chỗ Gmail người bấm trong tóm tắt: trang hiện "máy chủ trung tâm (tự động lúc 23:00)"


def lan_toi(bay_gio):
    """Lần chạy kế tiếp (giờ Việt Nam, có múi) sau `bay_gio` (datetime có múi)."""
    vn = bay_gio.astimezone(SS.GIO_VN)
    moc = vn.replace(hour=GIO_CHAY, minute=0, second=0, microsecond=0)
    return moc if moc > vn else moc + timedelta(days=1)


def cap_nhat_mot(app, id_):
    """▶ Cập nhật hôm nay cho một địa bàn, không người bấm. → số thôn có số liệu; không cập nhật được → None (giao dịch bỏ, không tạo
    file)."""
    with app.state.nha_may_phien() as phien:
        lich_su.dat(phien, nguon='tu_dong')
        db = phien.get(M.DiaBan, id_)
        ng = R.NguonCsdl(phien, db, app.state.kho_tep)
        R._khoa(phien, id_)
        dong = []
        try:
            _, kq = ng.BCN.chay(ng, ngay=R.TDR._hom_nay().date(), tinh_lai=False, email=EMAIL, in_ra=dong.append)
        except R.LOI_DOC:
            LOG.warning('Báo cáo ngày tự động: không đọc được file của địa bàn %s', db.ma, exc_info=True)
            phien.rollback()
            return None
        if kq is None:
            LOG.info('Báo cáo ngày tự động: bỏ qua địa bàn %s — %s', db.ma,
                     next((d for d in dong if d.startswith(ng.BCN.ERR)), '').removeprefix(ng.BCN.ERR).strip())
            phien.rollback()
            return None
        nhat_ky.ghi(phien, None, 'sua', 'bao_cao_ngay', id_, sau={'cap_nhat': kq['ngay'], 'thon': sorted(kq['tdp']), 'tu_dong': True},
                    dia_ban_id=id_)
        phien.commit()
    if R._co_drive(app):
        R.dong_bo_nen(app, id_)
    return len(kq['tdp'])


def chay_mot_luot(app):
    """Cập nhật mọi địa bàn đã khai thôn / TDP (theo id). Lỗi của một địa bàn không chặn địa bàn sau. → {id địa bàn: số thôn | None}."""
    if app.state.kho_tep is None:
        LOG.warning('Báo cáo ngày tự động: máy chủ chưa đặt kho tệp — bỏ qua')
        return {}
    with app.state.nha_may_phien() as phien:
        ds = phien.execute(select(M.Thon.dia_ban_id).distinct().order_by(M.Thon.dia_ban_id)).scalars().all()
    out = {}
    for id_ in ds:
        try:
            out[id_] = cap_nhat_mot(app, id_)
        except Exception:
            LOG.exception('Báo cáo ngày tự động: lỗi ở địa bàn id %s', id_)
            out[id_] = None
    LOG.info('Báo cáo ngày tự động: xong %d/%d địa bàn', sum(v is not None for v in out.values()), len(out))
    return out


def _vong(app):
    while True:
        cho = (lan_toi(datetime.now(SS.GIO_VN)) - datetime.now(SS.GIO_VN)).total_seconds()
        time.sleep(max(cho, 1))
        try:
            if app.state.nen.la_minh():
                chay_mot_luot(app)
        except Exception:                       # CSDL mất kết nối…: lượt sau thử lại, luồng không chết
            LOG.exception('Báo cáo ngày tự động: lượt hỏng')
        time.sleep(60)                          # qua hẳn phút 23:00 rồi mới tính lần tới


def bat_dau(app):
    """Bật luồng nền của lịch (daemon: tắt theo tiến trình)."""
    threading.Thread(target=_vong, args=(app,), name='bao_cao_ngay_23h', daemon=True).start()
