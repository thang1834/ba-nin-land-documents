"""Cơ chế đồng bộ dùng chung — mọi tuyến ghi dùng theo mẫu của trung_tam/routers/dia_ban.py.

1. Khóa lạc quan (bảng có mixin CoPhienBan):
   cap_nhat — UPDATE … WHERE id = … AND phien_ban = <bản app đã đọc>, tăng phien_ban, sua_luc = now(); xoa — DELETE … WHERE cùng điều
   kiện. Không dòng nào khớp (người khác vừa sửa) → 409 du_lieu_doi kèm `hien_tai` (bản mới nhất) để app cho người dùng so và chọn;
   không bao giờ đè mất sửa của người khác. Bản ghi không có → 404.

2. Chống gửi trùng (header Idempotency-Key, bảng khoa_lap): app sinh một khóa (UUID) cho mỗi thao tác ghi và gửi lại đúng khóa đó khi
   thử lại (mất mạng giữa chừng, không biết máy chủ đã nhận chưa). Lần đầu: giữ chỗ khóa (INSERT … ON CONFLICT DO NOTHING) rồi làm việc,
   phản hồi lưu vào cùng dòng trong CÙNG giao dịch. Gửi lại: trả đúng phản hồi lần đầu (header Idempotent-Replayed: true), không làm lại.
   Hai lần gửi đến cùng lúc: lần sau chờ ở ràng buộc duy nhất tới khi lần đầu commit rồi nhận phản hồi đã lưu. Lần đầu lỗi → giao dịch
   rollback cả chỗ giữ → gửi lại được làm lại (lỗi không bị "nhớ"). Cùng khóa mà khác nội dung → 422. Khóa giữ 48 giờ.

3. Sự kiện (bảng su_kien, app nhận qua SSE /api/v1/su-kien): phat() thêm sự kiện trong CÙNG giao dịch với thay đổi. Trước khi thêm, giữ
   khóa tư vấn của giao dịch (pg_advisory_xact_lock) — các giao dịch phát sự kiện commit lần lượt, nên `id` sự kiện tăng đúng thứ tự
   commit: app đọc theo con trỏ id không bao giờ bỏ sót sự kiện của một giao dịch commit muộn mà mang id nhỏ hơn."""

import hashlib
from dataclasses import dataclass, field
from datetime import timedelta

from fastapi import Depends
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from starlette.requests import Request
from starlette.responses import JSONResponse

from trung_tam import mo_hinh as M
from trung_tam.loi import DU_LIEU_DOI, DU_LIEU_SAI, KHONG_CO, LoiApi

HEADER_KHOA_LAP = 'Idempotency-Key'
KHOA_LAP_TOI_DA = 100
GIU_KHOA_LAP = timedelta(hours=48)
KHOA_SU_KIEN = 731_420_001          # số khóa tư vấn riêng cho việc phát sự kiện (pg_advisory_xact_lock)


# ------------------------------------------------------------------------------------------------------------ 1. khóa lạc quan
def _con_khong(phien, mo_hinh, id_, ra_json):
    hien = phien.execute(select(mo_hinh).where(mo_hinh.id == id_).execution_options(populate_existing=True)).scalar()
    if hien is None:
        raise LoiApi(404, KHONG_CO, 'Không có bản ghi này (có thể đã bị xóa).')
    raise LoiApi(409, DU_LIEU_DOI, 'Dữ liệu vừa được người khác sửa — chưa ghi; xem bản mới rồi sửa lại.', hien_tai=ra_json(hien))


def cap_nhat(phien, mo_hinh, id_, phien_ban_doc, thay_doi, ra_json):
    """→ bản ghi sau khi sửa. ra_json(bản ghi) → dict gửi app (dùng cho `hien_tai` của 409)."""
    kq = phien.execute(update(mo_hinh).where(mo_hinh.id == id_, mo_hinh.phien_ban == phien_ban_doc)
                       .values(**thay_doi, phien_ban=mo_hinh.phien_ban + 1, sua_luc=func.now())
                       .returning(mo_hinh.id))
    if kq.scalar() is None:
        _con_khong(phien, mo_hinh, id_, ra_json)
    return phien.execute(select(mo_hinh).where(mo_hinh.id == id_).execution_options(populate_existing=True)).scalar_one()


def xoa(phien, mo_hinh, id_, phien_ban_doc, ra_json):
    """Xóa bản ghi đúng phiên bản app đã đọc → bản ghi vừa xóa (để ghi nhật ký `truoc`). Lệch → 409, không có → 404."""
    cu = phien.execute(select(mo_hinh).where(mo_hinh.id == id_, mo_hinh.phien_ban == phien_ban_doc).with_for_update()).scalar()
    if cu is None:
        _con_khong(phien, mo_hinh, id_, ra_json)
    phien.delete(cu)
    phien.flush()
    return cu


# ------------------------------------------------------------------------------------------------------------ 2. chống gửi trùng
@dataclass
class YeuCauLap:
    khoa: str | None
    bam: str = ''
    id: int | None = field(default=None)


async def doc_khoa_lap(request: Request):
    """Dependency (đọc thân yêu cầu nên là async; Starlette nhớ thân, FastAPI đọc lại được): khóa + băm phương thức, đường, thân."""
    khoa = request.headers.get(HEADER_KHOA_LAP)
    if khoa is None:
        return YeuCauLap(None)
    khoa = khoa.strip()
    if not khoa or len(khoa) > KHOA_LAP_TOI_DA:
        raise LoiApi(422, DU_LIEU_SAI, f'{HEADER_KHOA_LAP} phải có 1–{KHOA_LAP_TOI_DA} ký tự.')
    than = await request.body()
    bam = hashlib.sha256(f'{request.method} {request.url.path}\n'.encode() + than).hexdigest()
    return YeuCauLap(khoa, bam)


KHOA_LAP = Depends(doc_khoa_lap)


def lap_lai(phien, ai, lap):
    """Gọi đầu tuyến ghi (sau khi kiểm quyền). → JSONResponse của lần đầu nếu đây là lần gửi lại; None thì làm việc như thường."""
    if not lap.khoa:
        return None
    phien.execute(delete(M.KhoaLap).where(M.KhoaLap.nguoi_dung_id == ai.nguoi.id, M.KhoaLap.tao_luc < func.now() - GIU_KHOA_LAP))
    lap.id = phien.execute(pg_insert(M.KhoaLap)
                           .values(nguoi_dung_id=ai.nguoi.id, khoa=lap.khoa, bam_than=lap.bam, ma_http=0)
                           .on_conflict_do_nothing(index_elements=['nguoi_dung_id', 'khoa'])
                           .returning(M.KhoaLap.id)).scalar()
    if lap.id is not None:
        return None
    cu = phien.execute(select(M.KhoaLap).where(M.KhoaLap.nguoi_dung_id == ai.nguoi.id, M.KhoaLap.khoa == lap.khoa)).scalar_one()
    if cu.bam_than != lap.bam:
        raise LoiApi(422, 'khoa_lap_khac', 'Khóa gửi lại này đã dùng cho một thao tác khác — app phải sinh khóa mới cho mỗi thao tác.')
    return JSONResponse(cu.than_phan_hoi, status_code=cu.ma_http, headers={'Idempotent-Replayed': 'true'})


def tra_loi(phien, lap, ma_http, than):
    """Cuối tuyến ghi: lưu phản hồi vào chỗ đã giữ (cùng giao dịch) → JSONResponse."""
    if lap.khoa and lap.id is not None:
        phien.execute(update(M.KhoaLap).where(M.KhoaLap.id == lap.id).values(ma_http=ma_http, than_phan_hoi=than))
    return JSONResponse(than, status_code=ma_http)


# ------------------------------------------------------------------------------------------------------------ 3. sự kiện
def phat(phien, loai, doi_tuong, doi_tuong_id=None, dia_ban_id=None, du_lieu=None):
    """Thêm một sự kiện trong giao dịch hiện tại (khóa tư vấn giữ tới commit — xem đầu file)."""
    phien.execute(text('SELECT pg_advisory_xact_lock(:k)'), {'k': KHOA_SU_KIEN})
    phien.add(M.SuKien(loai=loai, doi_tuong=doi_tuong, doi_tuong_id=None if doi_tuong_id is None else str(doi_tuong_id),
                       dia_ban_id=dia_ban_id, du_lieu=du_lieu))


def doc_su_kien(phien, ai, tu, gioi_han=200):
    """Sự kiện id > tu mà người này được thấy (admin: mọi sự kiện; nhân viên: sự kiện chung + địa bàn có quyền — đọc quyền mỗi lần,
    bỏ quyền là thôi nhận ngay), tăng dần theo id."""
    cau = select(M.SuKien).where(M.SuKien.id > tu).order_by(M.SuKien.id).limit(gioi_han)
    if not ai.la_admin:
        co_quyen = select(M.QuyenDiaBan.dia_ban_id).where(M.QuyenDiaBan.nguoi_dung_id == ai.nguoi.id)
        cau = cau.where((M.SuKien.dia_ban_id.is_(None)) | (M.SuKien.dia_ban_id.in_(co_quyen)))
    return phien.execute(cau).scalars().all()


def id_su_kien_moi_nhat(phien):
    return phien.execute(select(func.coalesce(func.max(M.SuKien.id), 0))).scalar_one()
