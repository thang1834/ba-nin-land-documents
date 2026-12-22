"""Trạng thái chế độ tripod trong CSDL (bảng tripod, UNLOGGED): điện thoại đang là máy tripod của từng (địa bàn, tài khoản) và lệnh chụp đang
mở của nó — điện thoại hỏi lệnh ở tiến trình này, máy tính chờ ảnh ở tiến trình khác vẫn gặp nhau. Quy tắc, câu báo, hạn chờ là của lớp
Tripod trong scripts/may_chu/tripod.py (TP); ở đây mỗi bước là MỘT câu SQL có điều kiện, nên hai tiến trình cùng làm chỉ một bên được:
ra lệnh (một lệnh một lúc), nhận lệnh (một lượt hỏi), báo xong (lần đầu).

Giờ là giờ của CSDL. Điện thoại còn sống = gửi nhịp (lan_cuoi) trong SONG giây; đang giữ lượt hỏi lệnh thì máy chủ gửi nhịp hộ mỗi
NHIP_GIAY. Lệnh quá HAN_LENH giây coi như đã bỏ: tiến trình chờ ảnh chết giữa chừng không khóa nút Chụp."""

import secrets
from datetime import timedelta

from fastapi.encoders import jsonable_encoder
from sqlalchemy import and_, case, func, null, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN

TP = TN.mod('tripod')
BUOC = 0.1                      # giây giữa hai lần hỏi CSDL của một lượt chờ
NHIP_GIAY = 2.0
HAN_LENH = TP.CHO_ANH + 5
T = M.Tripod
_NOW = func.clock_timestamp()
_HAS_COMMAND = and_(T.lenh_id.is_not(None), T.lenh_luc > _NOW - timedelta(seconds=HAN_LENH))
_CAPTURING = and_(_HAS_COMMAND, T.lenh_xong.is_(False))
_READY = and_(T.thiet_bi_id.is_not(None), T.lan_cuoi > _NOW - timedelta(seconds=TP.SONG))
_CLEAR_COMMAND = {'lenh_id': None, 'lenh_thiet_bi_id': None, 'lenh': null(), 'lenh_luc': None, 'lenh_ket_qua': null(), 'lenh_loi': ''}


def _scope(dia_ban_id, nguoi_id):
    return T.dia_ban_id == dia_ban_id, T.nguoi_dung_id == nguoi_id


def _update(session, *dk, tra=T.dia_ban_id, **values):
    return session.execute(update(T).where(*dk).values(**values).returning(tra).execution_options(synchronize_session=False)).scalar()


# ------------------------------------------------------------------------------------------------------------ điện thoại
def _upsert(session, dia_ban_id, nguoi_id, tb, thong_so, only_if_empty):
    values = {'thiet_bi_id': tb['id'], 'ten': tb.get('ten', ''), 'thong_so': TP._thong_so(thong_so), 'lan_cuoi': _NOW}
    session.execute(pg_insert(T).values(dia_ban_id=dia_ban_id, nguoi_dung_id=nguoi_id, **values)
                  .on_conflict_do_update(index_elements=['dia_ban_id', 'nguoi_dung_id'], set_=values,
                                         where=T.thiet_bi_id.is_(None) if only_if_empty else None))


def bat(session, dia_ban_id, nguoi_id, tb, thong_so=None):
    """Điện thoại `tb` thành máy tripod → tên máy tripod bị thay (hoặc '')."""
    previous = session.execute(select(T.thiet_bi_id, T.ten).where(*_scope(dia_ban_id, nguoi_id)).with_for_update()).first()
    _upsert(session, dia_ban_id, nguoi_id, tb, thong_so, False)
    return previous.ten if previous and previous.thiet_bi_id not in (None, tb['id']) else ''


def tat(session, dia_ban_id, nguoi_id, tb_id):
    _update(session, *_scope(dia_ban_id, nguoi_id), T.thiet_bi_id == tb_id, thiet_bi_id=None, ten='', thong_so={})


def vao_cho(session, dia_ban_id, nguoi_id, tb):
    """Bắt đầu một lượt hỏi lệnh; chưa có máy tripod nào thì nhận `tb` làm máy tripod (cỡ ảnh chưa biết)."""
    _upsert(session, dia_ban_id, nguoi_id, tb, None, True)
    nhip(session, dia_ban_id, nguoi_id, tb['id'])


def nhip(session, dia_ban_id, nguoi_id, tb_id):
    _update(session, *_scope(dia_ban_id, nguoi_id), T.thiet_bi_id == tb_id, lan_cuoi=_NOW)


def hoi(session, dia_ban_id, nguoi_id, tb_id):
    """→ (điện thoại này còn là máy tripod, lệnh vừa nhận {id, kieu, nhan} | None). Lệnh đang chờ được đánh dấu đã giao."""
    r = session.execute(select(T.thiet_bi_id, and_(_CAPTURING, T.lenh_thiet_bi_id == tb_id, T.lenh_giao.is_(False)))
                      .where(*_scope(dia_ban_id, nguoi_id))).first()
    if r is None or r[0] != tb_id:
        return False, None
    if not r[1]:
        return True, None
    l = session.execute(update(T).where(*_scope(dia_ban_id, nguoi_id), _CAPTURING, T.lenh_thiet_bi_id == tb_id, T.lenh_giao.is_(False))
                      .values(lenh_giao=True).returning(T.lenh_id, T.lenh).execution_options(synchronize_session=False)).first()
    return True, l and {'id': l.lenh_id, 'kieu': l.lenh['kieu'], 'nhan': l.lenh['nhan']}


def lenh_cua(session, lenh_id, tb_id):
    """Lệnh đang mở của điện thoại này {kieu, dich, nhan} (để nhận ảnh / lỗi) — không còn → TP.HetHan."""
    l = session.execute(select(T.lenh).where(T.lenh_id == lenh_id, T.lenh_thiet_bi_id == tb_id, _CAPTURING)).scalar()
    if l is None:
        raise TP.HetHan(TP.CAU_HET_HAN)
    return l


def xong(factory, lenh_id, ket_qua=None, loi=''):
    """Báo xong lệnh cho máy tính đang chờ — giao dịch riêng (gọi sau khi yêu cầu nhận ảnh đã commit)."""
    with factory.begin() as session:
        xong_trong(session, lenh_id, ket_qua, loi)


def xong_trong(session, lenh_id, ket_qua=None, loi=''):
    """Báo xong lệnh trong giao dịch `session` — cùng commit với ảnh vừa ghi (viec.nen_qua_hang: không qua BackgroundTasks)."""
    _update(session, T.lenh_id == lenh_id, T.lenh_xong.is_(False), lenh_xong=True, lenh_ket_qua=null() if ket_qua is None else jsonable_encoder(ket_qua),
         lenh_loi=loi)


# ------------------------------------------------------------------------------------------------------------ máy tính
def tom_tat(session, dia_ban_id, nguoi_id):
    r = session.execute(select(T.thiet_bi_id, T.ten, T.thong_so, _READY, func.coalesce(_CAPTURING, False))
                      .where(*_scope(dia_ban_id, nguoi_id))).first()
    if r is None:
        return {'san_sang': False, 'thiet_bi': None, 'anh': {}, 'dang_chup': False}
    return {'san_sang': r[3], 'thiet_bi': {'id': r[0], 'ten': r[1]} if r[0] is not None else None, 'anh': r[2], 'dang_chup': r[4]}


def ra_lenh(session, dia_ban_id, nguoi_id, kieu, dich, nhan):
    """Lệnh chụp mới cho điện thoại tripod → id lệnh. TP.ChuaSanSang / TP.DangChup."""
    id_ = secrets.token_hex(8)
    if _update(session, *_scope(dia_ban_id, nguoi_id), _READY, or_(T.lenh_id.is_(None), ~_CAPTURING), tra=T.lenh_id,
            **{**_CLEAR_COMMAND, 'lenh_id': id_, 'lenh_thiet_bi_id': T.thiet_bi_id, 'lenh': {'kieu': kieu, 'dich': dich, 'nhan': nhan},
               'lenh_luc': _NOW, 'lenh_giao': False, 'lenh_xong': False}):
        return id_
    ready = session.execute(select(_READY).where(*_scope(dia_ban_id, nguoi_id))).scalar()
    raise TP.DangChup(TP.CAU_DANG_CHUP) if ready else TP.ChuaSanSang(TP.CAU_CHUA_CO)


def ket_qua(session, dia_ban_id, nguoi_id, lenh_id):
    """→ (xong chưa, kết quả, lỗi, tên điện thoại tripod) của lệnh; lệnh không còn → chưa xong."""
    r = session.execute(select(T.lenh_xong, T.lenh_ket_qua, T.lenh_loi, case((T.thiet_bi_id.is_(None), ''), else_=T.ten))
                      .where(*_scope(dia_ban_id, nguoi_id), T.lenh_id == lenh_id)).first()
    return tuple(r) if r is not None else (False, None, '', '')


def bo(session, lenh_id):
    """Máy tính thôi chờ: lệnh không còn nhận ảnh."""
    _update(session, T.lenh_id == lenh_id, **_CLEAR_COMMAND)
