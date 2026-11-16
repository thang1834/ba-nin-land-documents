"""Cây tệp của địa bàn trên máy chủ trung tâm (GĐ5, bảng tep_dia_ban) — thay các file nằm dưới data/<tỉnh>/<xã>/ trên máy quản trị cho
những bước chạy ở máy thợ mà kết quả là file (Bước 1 phân loại, về sau đọc bản đồ…): đầu vào (dau_vao/excel/<file TDP>.xlsx) và kết quả
(dot/<phiên>/phan_loai/…). Mỗi dòng: đường dẫn trong thư mục địa bàn như trên máy + tệp trong kho tệp (sha256) + phiên bản.

- Máy quản trị đẩy file vào bằng `day_len --tep` (tuyến /api/v1/nhap/dia-ban/{id}/tep); app liệt kê / tải về.
- Máy thợ kéo file theo kế hoạch của việc rồi ghi kết quả bằng `ghi_ket_qua`: file nào có sha256 lúc kéo khác bản đang có trên máy chủ
  (người khác vừa thay) thì kết quả ghi sang tên xung đột `<tên> (xung đột <giờ>).<đuôi>`, không đè."""

from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath

from sqlalchemy import delete, func, select

from trung_tam import mo_hinh as M
from trung_tam.ho_so_quet import chuan_duong, tep_id

GIO_VN = timezone(timedelta(hours=7))


def doc(phien, dia_ban_id, tien_to=''):
    """→ {đường dẫn: {'sha256', 'co', 'phien_ban', 'sua_luc'}} file của địa bàn bắt đầu bằng tien_to (rỗng = mọi file)."""
    cau = (select(M.TepDiaBan.duong, M.Tep.sha256, M.Tep.co, M.TepDiaBan.phien_ban, M.TepDiaBan.sua_luc)
           .join(M.Tep, M.Tep.id == M.TepDiaBan.tep_id).where(M.TepDiaBan.dia_ban_id == dia_ban_id).order_by(M.TepDiaBan.duong))
    if tien_to:
        cau = cau.where(M.TepDiaBan.duong.startswith(tien_to, autoescape=True))
    return {d: {'sha256': s, 'co': c, 'phien_ban': pb, 'sua_luc': sl.isoformat()} for d, s, c, pb, sl in phien.execute(cau)}


def mot(phien, dia_ban_id, duong):
    """(đường dẫn, sha256, số byte) của một file, hoặc None."""
    return phien.execute(select(M.TepDiaBan.duong, M.Tep.sha256, M.Tep.co).join(M.Tep, M.Tep.id == M.TepDiaBan.tep_id)
                         .where(M.TepDiaBan.dia_ban_id == dia_ban_id, M.TepDiaBan.duong == duong)).first()


def ghi(phien, dia_ban_id, cac_tep, nguoi_id=None, viec_id=None):
    """Đưa file vào cây tệp (thêm, hoặc thay khi khác nội dung): cac_tep [(đường dẫn, sha256, số byte)] — tệp đã trong kho.
    → {'them', 'thay', 'giu'}."""
    kq = {'them': 0, 'thay': 0, 'giu': 0}
    for duong, sha256, co in cac_tep:
        duong = chuan_duong(duong)
        tid = tep_id(phien, sha256, co)
        bg = phien.execute(select(M.TepDiaBan).where(M.TepDiaBan.dia_ban_id == dia_ban_id, M.TepDiaBan.duong == duong)
                           .with_for_update()).scalar()
        if bg is None:
            phien.add(M.TepDiaBan(dia_ban_id=dia_ban_id, duong=duong, tep_id=tid, nguoi_sua_id=nguoi_id, viec_id=viec_id))
            kq['them'] += 1
        elif bg.tep_id != tid:
            bg.tep_id, bg.phien_ban, bg.nguoi_sua_id, bg.viec_id, bg.sua_luc = tid, bg.phien_ban + 1, nguoi_id, viec_id, func.now()
            kq['thay'] += 1
        else:
            kq['giu'] += 1
        phien.flush()
    return kq


def xoa(phien, dia_ban_id, cac_duong):
    """Bỏ các file khỏi cây tệp của địa bàn (tệp vẫn ở kho tệp) → số file đã bỏ. Bước 3 trên máy chủ dùng khi đơn cũ đã dời sang _cu_."""
    cac_duong, n = [chuan_duong(d) for d in cac_duong], 0
    for i in range(0, len(cac_duong), 1000):                  # từng nghìn đường dẫn: một lệnh không vượt trần tham số của PostgreSQL
        n += phien.execute(delete(M.TepDiaBan).where(M.TepDiaBan.dia_ban_id == dia_ban_id,
                                                     M.TepDiaBan.duong.in_(cac_duong[i:i + 1000]))).rowcount
    return n


def ten_xung_dot(duong, luc=None):
    p = PurePosixPath(duong)
    return str(p.with_name(f'{p.stem} (xung đột {(luc or datetime.now(GIO_VN)).strftime("%Y%m%d %H%M%S")}){p.suffix}'))


def ghi_ket_qua(phien, dia_ban_id, cac_tep, nguoi_id=None, viec_id=None):
    """Kết quả máy thợ: cac_tep [(đường dẫn, sha256, số byte, sha256 lúc kéo | None khi chưa có)]. Bản đang có khác bản lúc kéo → ghi
    sang tên xung đột. → {'them', 'thay', 'giu', 'xung_dot': [tên xung đột]}."""
    kq = {'them': 0, 'thay': 0, 'giu': 0, 'xung_dot': []}
    for duong, sha256, co, truoc in cac_tep:
        duong = chuan_duong(duong)
        hien = mot(phien, dia_ban_id, duong)
        if (hien[1] if hien else None) not in (truoc, sha256):
            duong = ten_xung_dot(duong)
            kq['xung_dot'].append(duong)
        for k, n in ghi(phien, dia_ban_id, [(duong, sha256, co)], nguoi_id, viec_id).items():
            kq[k] += n
    return kq
