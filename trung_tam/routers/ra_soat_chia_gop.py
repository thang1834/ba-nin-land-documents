"""Chia bảng rà soát cho nhiều người và gộp các bảng trả về — trên máy chủ trung tâm (trung_tam/chia_gop.py; bản trên máy:
ui/api/routers/ra_soat_ocr_chia_gop.py). Trả cùng dạng JSON với bản trên máy để trang Rà soát dùng lại nguyên hộp Chia phiên và màn
hình Gộp.

GET  /api/v1/phien-ocr/{id}/chia-gop?bang=                 quyền xem — hồ sơ của bảng (để giao) + các lần chia đã có
POST /api/v1/phien-ocr/{id}/chia-gop/chia                  quyền sửa — {bang, giao: [{ten, ma: [mã hồ sơ]}]} → {lan_chia, cau, canh_bao}
POST /api/v1/phien-ocr/{id}/chia-gop/{mã lần chia}/ve-tai  quyền sửa — {phan} → {duong, ten, co, het_han_giay}: VÉ TẢI (12 giờ, dùng nhiều
                                                           lần) để trình duyệt tải thẳng file ZIP xuống đĩa bằng một liên kết thường
                                                           (thẻ <a> không gửi được header Authorization; tải bằng fetch thì cả file nằm
                                                           trong bộ nhớ). Gói dựng NGAY lúc cấp vé và giữ trong vé: mọi lần dùng vé ra
                                                           đúng từng byte đó
GET  /api/v1/tai-zip-chia/{vé}                             không cần đăng nhập, vé là quyền — file ZIP của phần đó, phát dạng luồng, nhận
                                                           Range / If-Range (đứt mạng thì trình duyệt tải tiếp — trung_tam/goi_zip.py)
GET  /api/v1/phien-ocr/{id}/chia-gop/{mã lần chia}/zip?phan=   quyền sửa — cùng file ZIP, gọi có đăng nhập (script, test); dựng lại mỗi
                                                           lần nên không nhận Range
PUT  /api/v1/phien-ocr/{id}/chia-gop/nap?bang=&ten=&token= quyền sửa — thân là MỘT bảng .xlsx trả về; `token` trống = mở lần nạp mới,
                                                           có = thêm bảng vào lần nạp đó → {token, ban, bo_qua, ung_vien}
POST /api/v1/phien-ocr/{id}/chia-gop/so-sanh               quyền sửa — {token, goc: {thứ tự bảng: khóa bản gốc}} → ô tự gộp, ô xung đột,
                                                           dòng thêm, dòng đề xuất xóa
POST /api/v1/phien-ocr/{id}/chia-gop/ghi                   quyền sửa — {token, chon: {khóa mục: lựa chọn}} → ghi vào bảng chung

App không gửi giá trị ô: chỉ token + lựa chọn theo khóa mục; giá trị ghi lấy từ bảng máy chủ đã đọc. Các bảng đã nạp nằm trong CSDL
(bảng gop_nap_bang, theo token + người nạp + phiên), kết quả so ở bảng gop_ket_qua_so (UNLOGGED — so ở tiến trình này, ghi ở tiến trình
khác được; PostgreSQL chết đột ngột thì mất: lệnh ghi trả 409 `chua_so_sanh`, app so lại, giữ các lựa chọn, rồi ghi). Lúc ghi kiểm TỪNG Ô
với giá trị đang có trong CSDL (người khác vẫn lưu trong lúc gộp): ô vừa bị người khác sửa thì giữ của họ và báo lại.
Phiên đang có việc OCR Ép chạy lại → chia và ghi trả 423 (may_tho.chan_khi_ep_chay_lai)."""

import secrets
import unicodedata
from datetime import date, datetime, timedelta

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session
from starlette.requests import Request

from trung_tam import chia_gop as CG
from trung_tam import bao_mat, dong_bo, lich_su, may_tho, nhat_ky
from trung_tam import goi_zip as GZ
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_nen as SN
from trung_tam import tai_len as TL
from trung_tam import ve_tai as VT
from trung_tam.csdl import PHIEN, nha
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.loi import DU_LIEU_DOI, DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.routers.ra_soat import EVENT_OBJECT, _event_data, _save_row_changes
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
MAX_TABLE_BYTES = 30 * 1024 * 1024
MAX_TABLES = 30
UPLOAD_TTL = timedelta(days=2)            # lần nạp bỏ dở quá hạn này bị dọn ở lần nạp sau
TICKET_TTL_SECONDS = 12 * 3600                # vé tải ZIP: dùng được nhiều lần (tải tiếp sau khi đứt mạng) tới hết hạn sau ngần này giây
TICKET_KIND = 'zip_chia'
UPLOAD_EXPIRED_MESSAGE = 'Lần nạp bảng này không còn — nạp lại các bảng trả về.'
TICKET_EXPIRED_MESSAGE = 'Liên kết tải này đã hết hạn (dùng được 12 giờ) — mở lại trang, bấm Tải ZIP để lấy liên kết mới.'
TICKET_REJECTED_MESSAGE = 'Liên kết tải này không còn dùng được (tài khoản bị khóa hoặc không còn quyền sửa) — bấm Tải ZIP lại.'
NOT_COMPARED_CODE = 'chua_so_sanh'
NOT_COMPARED_MESSAGE = 'Kết quả so sánh không còn — bấm So sánh lại rồi ghi.'
OTHER_EDITOR_NOTE = 'vừa được người khác sửa trên máy chủ — giữ giá trị của họ'


class Giao(BaseModel):
    ten: str = Field(max_length=200)
    ma: list[str]


class ChiaVao(BaseModel):
    bang: str = Field(default='', max_length=200)
    giao: list[Giao] = Field(min_length=1, max_length=200)


class VeTaiVao(BaseModel):
    phan: str = Field(min_length=1, max_length=200)


class SoSanhVao(BaseModel):
    token: str
    goc: dict[str, str] = {}


class GhiVao(BaseModel):
    token: str
    chon: dict[str, str | bool] = {}


def _nfc(s):
    return unicodedata.normalize('NFC', str(s if s is not None else '')).strip()


def _require_ocr_session(session, user, id_, permission):
    ocr_session = session.get(M.PhienOcr, id_)
    if ocr_session is None:
        raise LoiApi(404, KHONG_CO, 'Không có phiên OCR này.')
    kiem_quyen(session, user, ocr_session.dia_ban_id, permission)
    return ocr_session


def _require_table(session, ocr_session, table_name):
    cac = [b['ten'] for b in RS.cac_bang(session, [ocr_session.id]).get(ocr_session.id, [])]
    if not cac:
        raise LoiApi(404, 'chua_co_bang', 'Phiên này chưa có bảng rà soát trên máy chủ.')
    ten = table_name or cac[0]
    if ten not in cac:
        raise LoiApi(404, KHONG_CO, 'Phiên này không có bảng rà soát tên đó.')
    return ten


def _file_store(request):
    store = request.app.state.kho_tep
    if store is None:
        raise LoiApi(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp nên chưa chia / gộp bảng được — báo quản trị viên.')
    return store


_DATE_TAG, _DATETIME_TAG, _SET_TAG = '__ngay', '__luc', '__tap'


def _pack_value(v):
    """Kết quả so → JSON giữ đúng kiểu từng giá trị (ngày, ngày giờ, tập): lúc ghi so lại với giá trị trong CSDL, lệch kiểu là coi như
    người khác vừa sửa."""
    if isinstance(v, dict):
        return {k: _pack_value(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_pack_value(x) for x in v]
    if isinstance(v, (set, frozenset)):
        return {_SET_TAG: sorted(v)}
    if isinstance(v, datetime):
        return {_DATETIME_TAG: v.isoformat()}
    if isinstance(v, date):
        return {_DATE_TAG: v.isoformat()}
    return v


def _unpack_value(v):
    if isinstance(v, list):
        return [_unpack_value(x) for x in v]
    if isinstance(v, dict):
        if len(v) == 1:
            (k, x), = v.items()
            if k in (_DATE_TAG, _DATETIME_TAG, _SET_TAG):
                return {_DATE_TAG: date.fromisoformat, _DATETIME_TAG: datetime.fromisoformat, _SET_TAG: set}[k](x)
        return {k: _unpack_value(x) for k, x in v.items()}
    return v


def _take_compare_result(session, token):
    """Kết quả so của lần nạp, lấy ra khỏi bảng (giao dịch hỏng thì trả lại; hai lệnh ghi cùng lúc chỉ một lệnh có) → None khi không còn."""
    kq = session.execute(delete(M.GopKetQuaSo).where(M.GopKetQuaSo.token == token).returning(M.GopKetQuaSo.kq)
                       .execution_options(synchronize_session=False)).scalar()
    return _unpack_value(kq) if kq is not None else None


def _require_upload(session, user, ocr_session, token, required=True):
    """Lần nạp `token` của người này trên phiên này, đọc từ CSDL → {'token', 'bang', 'ban': [bảng đã nạp]}; không có → 409 (bat_buoc) hoặc
    None."""
    ds = session.execute(select(M.GopNapBang).where(M.GopNapBang.token == str(token), M.GopNapBang.nguoi_dung_id == user.nguoi.id,
                                                  M.GopNapBang.phien_ocr_id == ocr_session.id).order_by(M.GopNapBang.thu_tu, M.GopNapBang.id)).scalars().all()
    if not ds:
        if required:
            raise LoiApi(409, DU_LIEU_DOI, UPLOAD_EXPIRED_MESSAGE)
        return None
    ban = [{'ten_tep': b.ten_tep, 'rows': [RS.dong_tu_json(d) for d in b.dong], 'nguoi': b.thong_tin.get('nguoi') or '',
            'chia': b.thong_tin.get('chia'), 'ma': set(b.thong_tin['ma']) if b.thong_tin.get('ma') is not None else None,
            'da_gop': b.thong_tin.get('da_gop') or ''} for b in ds]
    return {'token': ds[0].token, 'bang': ds[0].bang, 'ban': ban}


# ------------------------------------------------------------------------------------------------------------ chia
@router.get('/phien-ocr/{id_}/chia-gop')
def tong_quan(id_: int, request: Request, bang: str = '', user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    ocr_session = _require_ocr_session(session, user, id_, 'xem')
    ten = _require_table(session, ocr_session, bang)
    cg, _, _ = CG.loi()
    dong = [RS.dong_tu_ban_ghi(b) for b in RS.doc_bang(session, ocr_session.id, ten)]
    return {'phien': ocr_session.ma, 'bang': ten, 'ho_so': cg.table_records(dong),
            'lan_chia': [cg.split_json(c) for c in CG.cac_lan_chia(session, _file_store(request), ocr_session)]}


@router.post('/phien-ocr/{id_}/chia-gop/chia')
def chia(id_: int, payload: ChiaVao, request: Request, user: NguoiHienTai = DANG_NHAP, replay: YeuCauLap = KHOA_LAP, session: Session = PHIEN):
    ocr_session = _require_ocr_session(session, user, id_, 'sua')
    store = _file_store(request)
    if (cu := dong_bo.lap_lai(session, user, replay)) is not None:
        return cu
    ten = _require_table(session, ocr_session, payload.bang)
    may_tho.chan_khi_ep_chay_lai(session, ocr_session, ten)
    cg, _, _ = CG.loi()
    try:
        kq = CG.chia(session, store, user, ocr_session, ten, [(g.ten, [_nfc(m) for m in g.ma]) for g in payload.giao])
    except ValueError as e:
        raise LoiApi(422, DU_LIEU_SAI, str(e), truong='giao') from None
    nhat_ky.ghi(session, user, 'chia', 'ra_soat_bang', ocr_session.id, dia_ban_id=ocr_session.dia_ban_id,
                sau={'phien': ocr_session.ma, 'bang': ten, 'lan_chia': kq['id'], 'phan': [{'ten': n['ten'], 'so_ho_so': len(n['ma'])} for n in kq['nguoi']]})
    thieu = sorted({m for n in kq['nguoi'] for m in n['thieu_ho_so']})
    return dong_bo.tra_loi(session, replay, 201, {
        'lan_chia': cg.split_json(kq),
        'cau': f'Đã chia phiên {ocr_session.ma} thành {len(kq["nguoi"])} phần — bấm Tải ZIP ở từng phần để lấy file gửi đi.',
        'canh_bao': [f'Máy chủ chưa có hồ sơ của {cg.summarize_list(thieu)} — file ZIP vẫn có bảng nhưng thiếu ảnh các hồ sơ đó.'] if thieu else []})


def _split_part(session, store, ocr_session, split_id, part_name):
    split = next((c for c in CG.cac_lan_chia(session, store, ocr_session) if c['id'] == split_id), None)
    person = next((n for n in (split or {}).get('nguoi', []) if n.get('ten') == _nfc(part_name)), None)
    if split is None or person is None or not split.get('_goc'):
        raise LoiApi(404, KHONG_CO, 'Phần này của lần chia không còn — chia lại.')
    return split, person


def _log_download(session, user_id, ocr_session, split, person, package, missing, ip, from_byte=0):
    """Một dòng nhật ký cho một lượt tải (ai, IP nào tải phần nào) — lượt có đăng nhập luôn ghi; lượt bằng vé thì như gói hồ sơ báo cáo
    (VT.luot_moi: từ byte 0, hoặc IP chưa có dòng nào cho phần này trong hạn vé)."""
    session.add(M.NhatKy(nguoi_dung_id=user_id, hanh_dong='tai_zip', doi_tuong='ra_soat_bang', doi_tuong_id=str(ocr_session.id), dia_ban_id=ocr_session.dia_ban_id,
                       sau={'phien': ocr_session.ma, 'lan_chia': split['id'], 'phan': person['ten'], 'so_tep': package.so_tep, 'thieu_tep': missing[:50],
                            'tu_byte': from_byte, 'ip': ip}))


def _split_zip(session, store, ocr_session, split, person):
    muc, thieu = CG.ke_hoach_zip(session, store, ocr_session, session.get(M.DiaBan, ocr_session.dia_ban_id), split, person['ten'])
    return GZ.GoiZip(muc, CG._bay_gio(), store), thieu


@router.get('/phien-ocr/{id_}/chia-gop/{ma_chia}/zip')
def tai_zip(id_: int, ma_chia: str, phan: str, request: Request, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    ocr_session = _require_ocr_session(session, user, id_, 'sua')                         # ZIP mang cả PDF hồ sơ ra khỏi máy chủ: cần quyền sửa như lúc chia
    store = _file_store(request)
    split, person = _split_part(session, store, ocr_session, ma_chia, phan)
    package, thieu = _split_zip(session, store, ocr_session, split, person)
    _log_download(session, user.nguoi.id, ocr_session, split, person, package, thieu, bao_mat.ip_that(request.scope))
    # phiên CSDL của yêu cầu đóng (và commit dòng nhật ký) ngay khi hàm này trả về; luồng phát sau đó chỉ đọc kho tệp
    return GZ.tra_loi(package, None, person.get('zip') or f'{ocr_session.ma}.zip', tai_tiep=False)


@router.post('/phien-ocr/{id_}/chia-gop/{ma_chia}/ve-tai')
def cap_ve_tai(id_: int, ma_chia: str, payload: VeTaiVao, request: Request, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    """Bảng trong ZIP dựng lại mỗi lần (giờ trong file xlsx đổi theo lần dựng): gói dựng một lần ở đây và giữ trong vé, để lần tải tiếp ra
    đúng từng byte của lần tải đầu."""
    ocr_session = _require_ocr_session(session, user, id_, 'sua')
    store = _file_store(request)
    split, person = _split_part(session, store, ocr_session, ma_chia, payload.phan)
    package, thieu = _split_zip(session, store, ocr_session, split, person)
    ve = VT.cap(session, TICKET_KIND, {'nguoi_id': user.nguoi.id, 'phien_ocr_id': ocr_session.id, 'ma_chia': ma_chia, 'phan': person['ten'], 'goi': package.ra_json(),
                                 'thieu': thieu[:50]}, TICKET_TTL_SECONDS)
    return {'duong': f'/api/v1/tai-zip-chia/{ve}', 'ten': person.get('zip') or f'{ocr_session.ma}.zip', 'co': package.co, 'het_han_giay': TICKET_TTL_SECONDS}


@router.get('/tai-zip-chia/{ve}')
def tai_zip_bang_ve(ve: str, request: Request, session: Session = PHIEN):
    """Không có header đăng nhập (trình duyệt mở liên kết này để tải thẳng xuống đĩa): vé cấp cho đúng người có quyền sửa, dùng được nhiều
    lần trong 12 giờ (tải tiếp sau khi đứt mạng gọi lại đúng liên kết này kèm Range), không đoán được (256 bit). Quyền kiểm lại MỖI lần
    dùng vé — vừa bị thu quyền / bị khóa thì vé cũng hết dùng."""
    v = VT.doc(session, ve, TICKET_KIND)
    if v is None:
        raise LoiApi(404, KHONG_CO, TICKET_EXPIRED_MESSAGE)
    ocr_session, account = session.get(M.PhienOcr, v['phien_ocr_id']), session.get(M.NguoiDung, v['nguoi_id'])
    if ocr_session is None or account is None or account.khoa or not _can_still_edit(session, account, ocr_session.dia_ban_id):
        raise LoiApi(404, KHONG_CO, TICKET_REJECTED_MESSAGE)
    store = _file_store(request)
    split, person = _split_part(session, store, ocr_session, v['ma_chia'], v['phan'])
    package = GZ.GoiZip.tu_json(v['goi'], store)
    khoang, ip = GZ.chon_khoang(request.headers, package), bao_mat.ip_that(request.scope)
    if khoang is not None and VT.luot_moi(session, khoang[0], ip, TICKET_TTL_SECONDS, ocr_session.dia_ban_id, 'ra_soat_bang', str(ocr_session.id), account.id,
                                          {'lan_chia': split['id'], 'phan': person['ten']}):
        _log_download(session, account.id, ocr_session, split, person, package, v.get('thieu') or [], ip, khoang[0])
    return GZ.tra_loi(package, khoang, person.get('zip') or f'{ocr_session.ma}.zip')


def _can_still_edit(session, account, locality_id):
    if account.vai == 'admin':
        return True
    return session.execute(select(M.QuyenDiaBan.vai).where(M.QuyenDiaBan.nguoi_dung_id == account.id, M.QuyenDiaBan.dia_ban_id == locality_id)).scalar() == 'sua'


# ------------------------------------------------------------------------------------------------------------ gộp: nạp
def _upload_json(upload, skipped, splits):
    return {'token': upload['token'], 'bo_qua': skipped,
            'ban': [{'ten_tep': b['ten_tep'], 'nguoi': b['nguoi'], 'so_dong': len(b['rows']), 'can_goc': b['chia'] is None, 'da_gop': b['da_gop']}
                    for b in upload['ban']],
            'ung_vien': CG.ung_vien_goc(splits) if any(b['chia'] is None for b in upload['ban']) else []}


@router.put('/phien-ocr/{id_}/chia-gop/nap')
async def nap(id_: int, request: Request, bang: str = '', ten: str = '', token: str = '', user: NguoiHienTai = DANG_NHAP,
              session: Session = PHIEN):
    await run_in_threadpool(_require_ocr_session, session, user, id_, 'sua')
    _file_store(request)
    ten_tep = _nfc(ten).replace('\\', '/').rsplit('/', 1)[-1][:200] or 'bang.xlsx'
    qua_lon = LoiApi(413, 'tep_qua_lon', f'Bảng lớn hơn {MAX_TABLE_BYTES // (1024 * 1024)} MB.')
    if int(request.headers.get('content-length') or 0) > MAX_TABLE_BYTES:
        raise qua_lon
    await run_in_threadpool(nha, session)                     # bảng gửi chậm thì không giữ kết nối CSDL trong lúc nhận
    async with TL.than_tam(request, MAX_TABLE_BYTES, qua_lon, suffix='.xlsx') as (tam, _co, _sha):   # #1029: tệp tạm, _upload_table đọc từ đĩa
        return await run_in_threadpool(_upload_table, session, user, _file_store(request), id_, bang, ten_tep, token, tam)


def _upload_table(session, user, store, id_, table_name, filename, token, path):
    ocr_session = _require_ocr_session(session, user, id_, 'sua')
    ten_bang = _require_table(session, ocr_session, table_name)
    cg, _, _ = CG.loi()
    if token:
        upload = _require_upload(session, user, ocr_session, token)
        if upload['bang'] != ten_bang:
            raise LoiApi(409, DU_LIEU_DOI, UPLOAD_EXPIRED_MESSAGE)
    else:
        upload = {'token': secrets.token_urlsafe(12), 'bang': ten_bang, 'ban': []}
    lan_chia = CG.cac_lan_chia(session, store, ocr_session)
    theo_id = {c['id']: c for c in lan_chia}
    bo_qua = []
    if len(upload['ban']) >= MAX_TABLES:
        raise LoiApi(422, DU_LIEU_SAI, f'Mỗi lần gộp tối đa {MAX_TABLES} bảng — chọn ít hơn.', truong='tep')
    if not filename.lower().endswith('.xlsx'):
        bo_qua.append({'ten': filename, 'ly_do': 'không phải file .xlsx'})
    else:
        try:
            rows, dau = CG.doc_bang_tra_ve(path)
        except ValueError as e:
            rows, dau = None, None
            bo_qua.append({'ten': filename, 'ly_do': str(e)})
        if rows is not None and dau and dau.get('phien') != ocr_session.ma:
            bo_qua.append({'ten': filename, 'ly_do': f'bảng này chia từ phiên {dau.get("phien")}, không phải phiên {ocr_session.ma}'})
        elif rows is not None:
            lc = theo_id.get(dau['id']) if dau else None
            person = next((x for x in lc['nguoi'] if x['ten'] == dau.get('nguoi')), None) if lc else None
            b = {'ten_tep': filename, 'rows': rows, 'nguoi': (dau or {}).get('nguoi') or '',
                 'chia': dau['id'] if lc and lc.get('_goc') else None, 'ma': set(dau['ma']) if dau else None,
                 'da_gop': cg.display_time(person['gop']) if person and person.get('gop') else ''}
            session.execute(delete(M.GopNapBang).where(M.GopNapBang.tao_luc < func.now() - UPLOAD_TTL))        # lần nạp bỏ dở đã quá hạn
            # kết quả so bỏ dở quá hạn, và kết quả so trước khi thêm bảng này (không còn đúng)
            session.execute(delete(M.GopKetQuaSo).where((M.GopKetQuaSo.tao_luc < func.now() - UPLOAD_TTL) | (M.GopKetQuaSo.token == upload['token']))
                          .execution_options(synchronize_session=False))
            session.add(M.GopNapBang(token=upload['token'], nguoi_dung_id=user.nguoi.id, phien_ocr_id=ocr_session.id, bang=ten_bang, thu_tu=len(upload['ban']),
                                   ten_tep=filename, dong=[RS.dong_ra_json(r) for r in rows],
                                   thong_tin={'nguoi': b['nguoi'], 'chia': b['chia'], 'ma': sorted(b['ma']) if b['ma'] is not None else None,
                                              'da_gop': b['da_gop']}))
            upload['ban'].append(b)
    if not upload['ban']:
        raise LoiApi(422, DU_LIEU_SAI, 'Không có bảng nào dùng được: ' + '; '.join(f'{b["ten"]} — {b["ly_do"]}' for b in bo_qua), truong='tep')
    return _upload_json(upload, bo_qua, lan_chia)


# ------------------------------------------------------------------------------------------------------------ gộp: so sánh
@router.post('/phien-ocr/{id_}/chia-gop/so-sanh')
def so_sanh(id_: int, payload: SoSanhVao, request: Request, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    ocr_session = _require_ocr_session(session, user, id_, 'sua')
    store = _file_store(request)
    upload = _require_upload(session, user, ocr_session, payload.token)
    cg, _, _ = CG.loi()
    _, chinh, _ = CG.dong_hien_tai(session, ocr_session, upload['bang'])
    goc_cua_lan = {c['id']: c['_goc'] for c in CG.cac_lan_chia(session, store, ocr_session) if c.get('_goc')}
    da_doc = {}

    def goc_cua(i, b):
        khoa = payload.goc.get(str(i), '')
        if not b['chia'] and khoa == cg.MAIN_SOURCE:              # bảng sửa trực tiếp: so thẳng với bảng chính (hai chiều)
            return chinh
        ma_chia = b['chia'] or (khoa[5:] if khoa.startswith('chia:') else '')
        sha256 = goc_cua_lan.get(ma_chia)
        if sha256 is None:
            raise LoiApi(422, DU_LIEU_SAI, f'Chưa chọn bản gốc cho bảng {b["ten_tep"]} — chọn bảng lúc chia, hoặc so thẳng với bảng chính.',
                         truong='goc')
        if sha256 not in da_doc:
            try:
                da_doc[sha256] = CG.doc_goc(store, sha256)
            except (SystemExit, Exception):                       # noqa: BLE001 — tệp không còn trong kho / bảng hỏng
                raise LoiApi(422, 'loi_nghiep_vu', 'Không đọc được bảng lúc chia trên máy chủ — so thẳng với bảng chính, hoặc chia lại.') from None
        return da_doc[sha256]

    ban = [{'nhan': cg.table_label(b), 'rows': b['rows'], 'goc': goc_cua(i, b), 'ma': b['ma']} for i, b in enumerate(upload['ban'])]
    for b in ban:
        b['hai_chieu'] = b['goc'] is chinh
    ss = cg.compare_tables(chinh, ban)
    can = {x['id'] for x in ss['xoa']}                      # dòng bảng chính lúc so: lệnh ghi chỉ cần của các dòng đề xuất xóa
    gia_tri = {'kq': _pack_value({'kq': ss, 'chinh': {r['_id']: r for r in chinh if r['_id'] in can}}), 'tao_luc': func.now()}
    session.execute(pg_insert(M.GopKetQuaSo).values(token=upload['token'], **gia_tri)
                  .on_conflict_do_update(index_elements=['token'], set_=gia_tri))
    return {'token': upload['token'], 'phien': ocr_session.ma, 'bang': upload['bang'], **cg.result_json(ss, ban, chinh)}


# ------------------------------------------------------------------------------------------------------------ gộp: ghi
def _apply_merge(session, user, ocr_session, table_name, comparison, choices):
    """Ghi kết quả gộp vào bảng chung, kiểm từng ô với giá trị đang có → {'o', 'dong', 'them', 'xoa', 'giu_cua_nguoi_khac',
    'co_trang_thai', 'canh_bao'}. Quy tắc chọn như cg.apply_merge của bản trên máy (ô: 'goc' | 'chinh' | 'b<i>'; xóa: 'xoa' | 'giu'; thêm:
    True | False)."""
    cg, review, _ = CG.loi()
    ra_soat, _ = RS.loi()
    kq, luc_so = comparison['kq'], comparison['chinh']
    ban_ghi, dong, theo_id = CG.dong_hien_tai(session, ocr_session, table_name, khoa=True)
    ds_xoa = [x for x in kq['xoa'] if (choices.get(x['khoa']) or x['chon']) == cg.DELETE]
    bo = {x['id'] for x in ds_xoa}
    canh_bao, giu, co_tt = [], 0, False
    # --- ô sửa: gom theo dòng, chỉ ô mà CSDL còn đúng giá trị lúc so
    thay = {}
    for it in kq['o']:
        c = choices.get(it['khoa']) or it['chon']
        if c == cg.MAIN_SOURCE or it['id'] in bo:
            continue
        if c != cg.BASE_SOURCE and c not in it['ban']:
            raise LoiApi(422, DU_LIEU_SAI, f'Lựa chọn không hợp lệ cho {it["id"]} · {cg.COLUMN_LABELS[it["cot"]]}.', truong='chon')
        v = it['goc'] if c == cg.BASE_SOURCE else it['ban'][c]
        if cg.cells_equal(v, it['chinh']):
            continue
        hien = theo_id.get(it['id'])
        if hien is None:
            canh_bao.append(f'Không sửa {it["id"]} · {cg.COLUMN_LABELS[it["cot"]]}: dòng vừa bị xóa khỏi bảng.')
            continue
        dang_co = cg.cell_value(hien[1], it['cot'])
        if cg.cells_equal(dang_co, v):
            continue                                            # người khác vừa ghi đúng giá trị định ghi
        if not cg.cells_equal(dang_co, it['chinh']):
            giu += 1
            canh_bao.append(f'Không sửa {it["id"]} · {cg.COLUMN_LABELS[it["cot"]]}: {OTHER_EDITOR_NOTE} ("{cg.display_text(dang_co)}").')
            continue
        if it['cot'] == '_trang_thai' and v not in review.STATUSES:
            canh_bao.append(f'Không sửa {it["id"]} · {cg.COLUMN_LABELS[it["cot"]]}: "{cg.display_text(v)}" không phải trạng thái rà soát.')
            continue
        thay.setdefault(it['id'], {})[it['cot']] = v
        co_tt = co_tt or (it['cot'] == '_trang_thai' and v != review.STATUS_PENDING)
    so_o = 0
    for ma_dong, thay_doi in thay.items():
        record = theo_id[ma_dong][0]
        record = _save_row_changes(session, user, record, ocr_session, record.phien_ban, thay_doi)
        dong_bo.phat(session, 'sua', EVENT_OBJECT, record.id, ocr_session.dia_ban_id, _event_data(record, RS.ra_dong(record, RS.cung_ho_so(session, record))))
        so_o += len(thay_doi)
    # --- dòng thêm
    ma_dong_co = {}
    for b in ban_ghi:
        ma_dong_co.setdefault(b.ma_ho_so, []).append(b.ma_dong)
    so_them = 0
    for t in kq['them']:
        if choices.get(t['khoa'], True) is False:
            continue
        r = t['dong']
        tt = r['_trang_thai'] if r['_trang_thai'] in review.STATUSES else review.STATUS_PENDING
        ds_ma = ma_dong_co.setdefault(r['_ma_ho_so'], [])
        moi = M.RaSoatDong(phien_ocr_id=ocr_session.id, bang=table_name, ma_ho_so=r['_ma_ho_so'], ma_dong=RS.ma_dong_tay(r['_ma_ho_so'], ds_ma),
                           trang_thai=tt, ghi_chu=_nfc(cg.cell_value(r, '_ghi_chu')), gia_tri=RS.gia_tri_tu_dong(r),
                           may={'_rel': RS.REL_THEM_TAY, **{k: r[k] for k in ('_file_gcn', '_file_gt') if r.get(k)}})
        session.add(moi)
        session.flush()
        session.refresh(moi)
        ds_ma.append(moi.ma_dong)
        nhat_ky.ghi(session, user, 'them', EVENT_OBJECT, moi.id, sau=RS.anh(moi), dia_ban_id=ocr_session.dia_ban_id)
        dong_bo.phat(session, 'them', EVENT_OBJECT, moi.id, ocr_session.dia_ban_id, _event_data(moi, RS.ra_dong(moi, RS.cung_ho_so(session, moi))))
        so_them += 1
        co_tt = co_tt or tt != review.STATUS_PENDING
    # --- dòng xóa: không xóa dòng vừa bị sửa sau lúc so, không xóa dòng máy đọc cuối cùng của hồ sơ
    con = {b.ma_dong: d for b, d in zip(ban_ghi, dong)}
    so_xoa = 0
    for x in ds_xoa:
        hien, cu = theo_id.get(x['id']), luc_so.get(x['id'])
        if hien is None:
            continue                                            # đã có người xóa
        if cu is None or any(not cg.cells_equal(cg.cell_value(hien[1], c), cg.cell_value(cu, c)) for c in cg.COMPARE_COLUMNS):
            giu += 1
            canh_bao.append(f'Không xóa dòng {x["id"]}: {OTHER_EDITOR_NOTE}.')
            continue
        ly_do = ra_soat.delete_block_reason(list(con.values()), con[x['id']])
        if ly_do:
            canh_bao.append(f'Không xóa dòng {x["id"]}: {ly_do}')
            continue
        record = dong_bo.xoa(session, M.RaSoatDong, hien[0].id, hien[0].phien_ban, lambda b: RS.ra_dong(b, RS.cung_ho_so(session, b)))
        nhat_ky.ghi(session, user, 'xoa', EVENT_OBJECT, record.id, truoc=RS.anh(record), dia_ban_id=ocr_session.dia_ban_id)
        dong_bo.phat(session, 'xoa', EVENT_OBJECT, record.id, ocr_session.dia_ban_id, _event_data(record))
        del con[x['id']]
        so_xoa += 1
    return {'o': so_o, 'dong': len(thay), 'them': so_them, 'xoa': so_xoa, 'giu_cua_nguoi_khac': giu, 'co_trang_thai': co_tt, 'canh_bao': canh_bao}


@router.post('/phien-ocr/{id_}/chia-gop/ghi')
def ghi(id_: int, payload: GhiVao, request: Request, user: NguoiHienTai = DANG_NHAP, replay: YeuCauLap = KHOA_LAP, session: Session = PHIEN):
    ocr_session = _require_ocr_session(session, user, id_, 'sua')
    store = _file_store(request)
    if (cu := dong_bo.lap_lai(session, user, replay)) is not None:
        return cu
    lich_su.dat(session, nguon='gop')
    upload = _require_upload(session, user, ocr_session, payload.token)
    comparison = _take_compare_result(session, upload['token'])
    if not comparison:
        raise LoiApi(409, NOT_COMPARED_CODE, NOT_COMPARED_MESSAGE)
    may_tho.chan_khi_ep_chay_lai(session, ocr_session, upload['bang'])
    cg, _, _ = CG.loi()
    thieu = cg.unresolved_choices(comparison['kq'], payload.chon)
    if thieu:
        raise LoiApi(422, DU_LIEU_SAI, f'Còn {len(thieu)} chỗ xung đột chưa chọn — chọn hết rồi ghi.', truong='chon', thieu=thieu[:50])
    ten = upload['bang']
    kq = _apply_merge(session, user, ocr_session, ten, comparison, payload.chon)
    CG.danh_dau_da_gop(session, store, user, ocr_session, {(b['chia'], b['nguoi']) for b in upload['ban'] if b['chia']})
    tom_tat = {k: v for k, v in kq.items() if k != 'canh_bao'}
    nhat_ky.ghi(session, user, 'gop', 'ra_soat_bang', ocr_session.id, dia_ban_id=ocr_session.dia_ban_id,
                sau={'phien': ocr_session.ma, 'bang': ten, 'ban': [{'ten_tep': b['ten_tep'], 'nguoi': b['nguoi'], 'chia': b['chia']} for b in upload['ban']],
                     'ket_qua': tom_tat, 'canh_bao': (kq['canh_bao'] + comparison['kq']['canh_bao'])[:100]})
    da_hen = bool(kq['co_trang_thai']) and SN.hen(session, user, ocr_session, ten)
    session.execute(delete(M.GopNapBang).where(M.GopNapBang.token == upload['token']))
    phan = [f'sửa {kq["o"]} ô của {kq["dong"]} dòng'] if kq['o'] else []
    phan += [f'thêm {kq["them"]} dòng'] if kq['them'] else []
    phan += [f'xóa {kq["xoa"]} dòng'] if kq['xoa'] else []
    return dong_bo.tra_loi(session, replay, 200, {
        'thong_bao': f'Đã gộp vào {ten}: ' + ', '.join(phan) + '.' if phan else 'Không có gì phải ghi — bảng chính đã đủ.',
        'ket_qua': tom_tat, 'canh_bao': kq['canh_bao'], 'so_nen': SN.cau(session, ocr_session, ten), 'da_hen_so_nen': da_hen})
