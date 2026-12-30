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
from trung_tam.loi import DATA_CHANGED, INVALID_DATA, NOT_FOUND, ApiError

HEADER_REPLAY_LOCK = 'Idempotency-Key'
REPLAY_LOCK_MAXIMUM = 100
KEEP_REPLAY_LOCK = timedelta(hours=48)
KEY_EVENT = 731_420_001          # số khóa tư vấn riêng cho việc phát sự kiện (pg_advisory_xact_lock)


# ------------------------------------------------------------------------------------------------------------ 1. khóa lạc quan
def _raise_conflict(session, model, id_, to_json):
    current = session.execute(select(model).where(model.id == id_).execution_options(populate_existing=True)).scalar()
    if current is None:
        raise ApiError(404, NOT_FOUND, 'Không có bản ghi này (có thể đã bị xóa).')
    raise ApiError(409, DATA_CHANGED, 'Dữ liệu vừa được người khác sửa — chưa ghi; xem bản mới rồi sửa lại.', hien_tai=to_json(current))


def update_record(session, model, id_, read_version, changes, to_json):
    """→ bản ghi sau khi sửa. to_json(bản ghi) → dict gửi app (dùng cho `hien_tai` của 409)."""
    result = session.execute(update(model).where(model.id == id_, model.phien_ban == read_version)
                       .values(**changes, phien_ban=model.phien_ban + 1, sua_luc=func.now())
                       .returning(model.id))
    if result.scalar() is None:
        _raise_conflict(session, model, id_, to_json)
    return session.execute(select(model).where(model.id == id_).execution_options(populate_existing=True)).scalar_one()


def delete_record(session, model, id_, read_version, to_json):
    """Xóa bản ghi đúng phiên bản app đã đọc → bản ghi vừa xóa (để ghi nhật ký `truoc`). Lệch → 409, không có → 404."""
    existing = session.execute(select(model).where(model.id == id_, model.phien_ban == read_version).with_for_update()).scalar()
    if existing is None:
        _raise_conflict(session, model, id_, to_json)
    session.delete(existing)
    session.flush()
    return existing


# ------------------------------------------------------------------------------------------------------------ 2. chống gửi trùng
@dataclass
class ReplayRequest:
    key: str | None
    hash: str = ''
    id: int | None = field(default=None)


async def read_replay_lock(request: Request):
    """Dependency (đọc thân yêu cầu nên là async; Starlette nhớ thân, FastAPI đọc lại được): khóa + băm phương thức, đường, thân."""
    key = request.headers.get(HEADER_REPLAY_LOCK)
    if key is None:
        return ReplayRequest(None)
    key = key.strip()
    if not key or len(key) > REPLAY_LOCK_MAXIMUM:
        raise ApiError(422, INVALID_DATA, f'{HEADER_REPLAY_LOCK} phải có 1–{REPLAY_LOCK_MAXIMUM} ký tự.')
    body = await request.body()
    # Băm tăng dần (#1029): nối đầu băm + thân sao chép cả thân (tới 300 MB ở tuyến máy thợ) chỉ để băm.
    hasher = hashlib.sha256()
    hasher.update(f'{request.method} {request.url.path}\n'.encode())
    hasher.update(body)
    digest = hasher.hexdigest()
    return ReplayRequest(key, digest)


REPLAY_LOCK = Depends(read_replay_lock)


def replay(session, actor, replay):
    """Gọi đầu tuyến ghi (sau khi kiểm quyền). → JSONResponse của lần đầu nếu đây là lần gửi lại; None thì làm việc như thường."""
    if not replay.key:
        return None
    session.execute(delete(M.ReplayLock).where(M.ReplayLock.nguoi_dung_id == actor.user.id, M.ReplayLock.tao_luc < func.now() - KEEP_REPLAY_LOCK))
    replay.id = session.execute(pg_insert(M.ReplayLock)
                           .values(nguoi_dung_id=actor.user.id, khoa=replay.key, bam_than=replay.hash, ma_http=0)
                           .on_conflict_do_nothing(index_elements=['nguoi_dung_id', 'khoa'])
                           .returning(M.ReplayLock.id)).scalar()
    if replay.id is not None:
        return None
    existing = session.execute(select(M.ReplayLock).where(M.ReplayLock.nguoi_dung_id == actor.user.id, M.ReplayLock.khoa == replay.key)).scalar_one()
    if existing.bam_than != replay.hash:
        raise ApiError(422, 'khoa_lap_khac', 'Khóa gửi lại này đã dùng cho một thao tác khác — app phải sinh khóa mới cho mỗi thao tác.')
    return JSONResponse(existing.than_phan_hoi, status_code=existing.http_code, headers={'Idempotent-Replayed': 'true'})


def reply(session, replay, status_code, body):
    """Cuối tuyến ghi: lưu phản hồi vào chỗ đã giữ (cùng giao dịch) → JSONResponse."""
    if replay.key and replay.id is not None:
        session.execute(update(M.ReplayLock).where(M.ReplayLock.id == replay.id).values(ma_http=status_code, than_phan_hoi=body))
    return JSONResponse(body, status_code=status_code)


# ------------------------------------------------------------------------------------------------------------ 3. sự kiện
def emit(session, kind, target, target_id=None, locality_id=None, data=None):
    """Thêm một sự kiện trong giao dịch hiện tại (khóa tư vấn giữ tới commit — xem đầu file)."""
    session.execute(text('SELECT pg_advisory_xact_lock(:k)'), {'k': KEY_EVENT})
    session.add(M.Event(loai=kind, doi_tuong=target, doi_tuong_id=None if target_id is None else str(target_id),
                       dia_ban_id=locality_id, du_lieu=data))


def read_events(session, actor, after_id, limit=200):
    """Sự kiện id > after_id mà người này được thấy (admin: mọi sự kiện; nhân viên: sự kiện chung + địa bàn có quyền — đọc quyền mỗi lần,
    bỏ quyền là thôi nhận ngay), tăng dần theo id."""
    query = select(M.Event).where(M.Event.id > after_id).order_by(M.Event.id).limit(limit)
    if not actor.is_admin:
        permitted = select(M.LocalityPermission.dia_ban_id).where(M.LocalityPermission.nguoi_dung_id == actor.user.id)
        query = query.where((M.Event.dia_ban_id.is_(None)) | (M.Event.dia_ban_id.in_(permitted)))
    return session.execute(query).scalars().all()


def latest_event_id(session):
    return session.execute(select(func.coalesce(func.max(M.Event.id), 0))).scalar_one()
