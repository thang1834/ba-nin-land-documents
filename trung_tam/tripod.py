"""Trạng thái chế độ tripod trong CSDL (bảng tripod, UNLOGGED): điện thoại đang là máy tripod của từng (địa bàn, tài khoản) và lệnh chụp đang
mở của nó — điện thoại hỏi lệnh ở tiến trình này, máy tính chờ ảnh ở tiến trình khác vẫn gặp nhau. Quy tắc, câu báo, hạn chờ là của lớp
Tripod trong scripts/may_chu/tripod.py (TP); ở đây mỗi bước là MỘT câu SQL có điều kiện, nên hai tiến trình cùng làm chỉ một bên được:
ra lệnh (một lệnh một lúc), nhận lệnh (một lượt hỏi), báo xong (lần đầu).

Giờ là giờ của CSDL. Điện thoại còn sống = gửi nhịp (lan_cuoi) trong ALIVE_SECONDS giây; đang giữ lượt hỏi lệnh thì máy chủ gửi nhịp hộ mỗi
HEARTBEAT_SECONDS. Lệnh quá COMMAND_TTL_SECONDS giây coi như đã bỏ: tiến trình chờ ảnh chết giữa chừng không khóa nút Chụp."""

import secrets
from datetime import timedelta

from fastapi.encoders import jsonable_encoder
from sqlalchemy import and_, case, func, null, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN

TP = TN.mod('tripod')
STEP_SECONDS = 0.1                      # giây giữa hai lần hỏi CSDL của một lượt chờ
HEARTBEAT_SECONDS = 2.0
COMMAND_TTL_SECONDS = TP.IMAGE_WAIT_SECONDS + 5
T = M.Tripod
_NOW = func.clock_timestamp()
_COMMAND_OPEN = and_(T.lenh_id.is_not(None), T.lenh_luc > _NOW - timedelta(seconds=COMMAND_TTL_SECONDS))
_CAPTURING = and_(_COMMAND_OPEN, T.lenh_xong.is_(False))
_READY = and_(T.thiet_bi_id.is_not(None), T.lan_cuoi > _NOW - timedelta(seconds=TP.ALIVE_SECONDS))
_CLEAR_COMMAND = {'lenh_id': None, 'lenh_thiet_bi_id': None, 'lenh': null(), 'lenh_luc': None, 'lenh_ket_qua': null(), 'lenh_loi': ''}


def _scope(locality_id, user_id):
    return T.dia_ban_id == locality_id, T.nguoi_dung_id == user_id


def _update(session, *conditions, returning=T.dia_ban_id, **values):
    return session.execute(update(T).where(*conditions).values(**values).returning(returning).execution_options(synchronize_session=False)).scalar()


# ------------------------------------------------------------------------------------------------------------ điện thoại
def _insert(session, locality_id, user_id, device, specs, only_if_empty):
    values = {'thiet_bi_id': device['id'], 'ten': device.get('ten', ''), 'thong_so': TP._specs(specs), 'lan_cuoi': _NOW}
    session.execute(pg_insert(T).values(dia_ban_id=locality_id, nguoi_dung_id=user_id, **values)
                  .on_conflict_do_update(index_elements=['dia_ban_id', 'nguoi_dung_id'], set_=values,
                                         where=T.thiet_bi_id.is_(None) if only_if_empty else None))


def enable(session, locality_id, user_id, device, specs=None):
    """Điện thoại `device` thành máy tripod → tên máy tripod bị thay (hoặc '')."""
    previous = session.execute(select(T.thiet_bi_id, T.ten).where(*_scope(locality_id, user_id)).with_for_update()).first()
    _insert(session, locality_id, user_id, device, specs, False)
    return previous.ten if previous and previous.thiet_bi_id not in (None, device['id']) else ''


def disable(session, locality_id, user_id, device_id):
    _update(session, *_scope(locality_id, user_id), T.thiet_bi_id == device_id, thiet_bi_id=None, ten='', thong_so={})


def enter_wait(session, locality_id, user_id, device):
    """Bắt đầu một lượt hỏi lệnh; chưa có máy tripod nào thì nhận `device` làm máy tripod (cỡ ảnh chưa biết)."""
    _insert(session, locality_id, user_id, device, None, True)
    interval(session, locality_id, user_id, device['id'])


def interval(session, locality_id, user_id, device_id):
    _update(session, *_scope(locality_id, user_id), T.thiet_bi_id == device_id, lan_cuoi=_NOW)


def ask(session, locality_id, user_id, device_id):
    """→ (điện thoại này còn là máy tripod, lệnh vừa nhận {id, kieu, nhan} | None). Lệnh đang chờ được đánh dấu đã giao."""
    row = session.execute(select(T.thiet_bi_id, and_(_CAPTURING, T.lenh_thiet_bi_id == device_id, T.lenh_giao.is_(False)))
                      .where(*_scope(locality_id, user_id))).first()
    if row is None or row[0] != device_id:
        return False, None
    if not row[1]:
        return True, None
    command = session.execute(update(T).where(*_scope(locality_id, user_id), _CAPTURING, T.lenh_thiet_bi_id == device_id, T.lenh_giao.is_(False))
                      .values(lenh_giao=True).returning(T.lenh_id, T.lenh).execution_options(synchronize_session=False)).first()
    return True, command and {'id': command.lenh_id, 'kieu': command.lenh['kieu'], 'nhan': command.lenh['nhan']}


def command_of(session, command_id, device_id):
    """Lệnh đang mở của điện thoại này {kieu, dich, nhan} (để nhận ảnh / lỗi) — không còn → TP.Expired."""
    command = session.execute(select(T.lenh).where(T.lenh_id == command_id, T.lenh_thiet_bi_id == device_id, _CAPTURING)).scalar()
    if command is None:
        raise TP.Expired(TP.SENTENCE_EXPIRED)
    return command


def done(session_factory, command_id, result=None, error=''):
    """Báo xong lệnh cho máy tính đang chờ — giao dịch riêng (gọi sau khi yêu cầu nhận ảnh đã commit)."""
    with session_factory.begin() as session:
        done_within(session, command_id, result, error)


def done_within(session, command_id, result=None, error=''):
    """Báo xong lệnh trong giao dịch `session` — cùng commit với ảnh vừa ghi (viec.nen_qua_hang: không qua BackgroundTasks)."""
    _update(session, T.lenh_id == command_id, T.lenh_xong.is_(False), lenh_xong=True, lenh_ket_qua=null() if result is None else jsonable_encoder(result),
         lenh_loi=error)


# ------------------------------------------------------------------------------------------------------------ máy tính
def summary(session, locality_id, user_id):
    row = session.execute(select(T.thiet_bi_id, T.ten, T.thong_so, _READY, func.coalesce(_CAPTURING, False))
                      .where(*_scope(locality_id, user_id))).first()
    if row is None:
        return {'san_sang': False, 'thiet_bi': None, 'anh': {}, 'dang_chup': False}
    return {'san_sang': row[3], 'thiet_bi': {'id': row[0], 'ten': row[1]} if row[0] is not None else None, 'anh': row[2], 'dang_chup': row[4]}


def command_out(session, locality_id, user_id, kind, target, label):
    """Lệnh chụp mới cho điện thoại tripod → id lệnh. TP.NotReady / TP.Capturing."""
    id_ = secrets.token_hex(8)
    if _update(session, *_scope(locality_id, user_id), _READY, or_(T.lenh_id.is_(None), ~_CAPTURING), returning=T.lenh_id,
            **{**_CLEAR_COMMAND, 'lenh_id': id_, 'lenh_thiet_bi_id': T.thiet_bi_id, 'lenh': {'kieu': kind, 'dich': target, 'nhan': label},
               'lenh_luc': _NOW, 'lenh_giao': False, 'lenh_xong': False}):
        return id_
    ready = session.execute(select(_READY).where(*_scope(locality_id, user_id))).scalar()
    raise TP.Capturing(TP.SENTENCE_CAPTURING) if ready else TP.NotReady(TP.SENTENCE_MISSING)


def result(session, locality_id, user_id, command_id):
    """→ (xong chưa, kết quả, lỗi, tên điện thoại tripod) của lệnh; lệnh không còn → chưa xong."""
    row = session.execute(select(T.lenh_xong, T.lenh_ket_qua, T.lenh_loi, case((T.thiet_bi_id.is_(None), ''), else_=T.ten))
                      .where(*_scope(locality_id, user_id), T.lenh_id == command_id)).first()
    return tuple(row) if row is not None else (False, None, '', '')


def remove_command(session, command_id):
    """Máy tính thôi chờ: lệnh không còn nhận ảnh."""
    _update(session, T.lenh_id == command_id, **_CLEAR_COMMAND)
