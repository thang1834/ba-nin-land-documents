"""Trang Quản trị trên bản web — các mục địa bàn (16/11/2026, người dùng: "Phần quản trị chưa đầy đủ nhỉ" → "Tất cả"): Tổng quan, Tỉnh /
thành phố, Xã / phường, Thôn / TDP, Tờ bản đồ. Bản web không có máy chủ giao diện 8501 nên máy chủ trung tâm trả lời — CÙNG KHUÔN với
/api/quan-tri-dia-ban/* của 8501 (ui/api/routers/quan_tri_dia_ban.py) để các màn hình dùng một cách vẽ; nguồn là CSDL thay cho
dia_ban.json / thon.json / tinh.json trên máy. Chỉ quản trị viên.

GET  /api/v1/quan-tri-dia-ban/tong-quan          mọi địa bàn + số liệu (thôn, tờ đã gán, hồ sơ quét, phiên OCR, các khai báo) + danh sách tỉnh
POST /api/v1/quan-tri-dia-ban/tinh               {ten, cap} — thêm tỉnh chưa có xã (bảng `tinh`)
PUT  /api/v1/quan-tri-dia-ban/tinh               {tinh, ten, cap} — tên có dấu + chữ cấp cho mọi xã của tỉnh
POST /api/v1/quan-tri-dia-ban/kiem-ten           {tinh_ma, phuong, ma_xa} — kiểm tên đang gõ trong hộp Thêm xã / phường (không ghi)
POST /api/v1/quan-tri-dia-ban/tao                cùng thân — tạo địa bàn (đã có thì chỉ trả mã để trang chuyển sang; đã cất thì đưa lại)
POST /api/v1/quan-tri-dia-ban/cat                {dia_ban} — Cất địa bàn (mềm: không còn trong danh sách, dữ liệu giữ nguyên)
PUT  /api/v1/quan-tri-dia-ban/xa                 {dia_ban, ten, ma_xa, cap_xa, xa_cu} — hộp Sửa của dòng xã
GET  /api/v1/quan-tri-dia-ban/thon-moi-xa        bảng thôn của mọi xã
POST /api/v1/quan-tri-dia-ban/thon/kiem          {dong, them, dia_ban} — kiểm bảng đang sửa (không ghi)
PUT  /api/v1/quan-tri-dia-ban/thon               cùng thân — lưu CẢ bảng thôn của một xã
GET | PUT /api/v1/quan-tri-dia-ban/to?dia_ban=           bảng tờ bản đồ nhìn từ phía tờ
GET | PUT /api/v1/quan-tri-dia-ban/quy-doi-to?dia_ban=   bảng quy đổi tờ GCN → tờ BĐĐC
POST /api/v1/quan-tri-dia-ban/quy-doi-to/thu?dia_ban=    tính thử bằng hàm của Bước 4
PUT  /api/v1/quan-tri-dia-ban/vbdlis/cau-hinh       {dia_ban, cau_hinh} — sửa cấu hình VBDLIS của một xã (GĐ C, 07/12/2026)

Cách ghi — "vùng tạm" như Bước 5 trên máy chủ (bo_chay.py) và cau_hinh_app (routers/don_dkdd.py): dựng dia_ban.json + thon.json của địa
bàn từ CSDL vào thư mục tạm, sửa bằng CHÍNH các hàm của bản trên máy (config.save_name / luu_ma_xa / luu_dia_chi_2_cap / luu_thon /
luu_quy_doi_to, core.quan_tri_dia_ban) rồi đưa hai file về CSDL (quan_tri.ap_dia_ban: nhật ký + sự kiện từng bản ghi đổi) — cùng quy tắc,
cùng câu báo, không viết lại phép kiểm. Khi dựng, "ten" và "ma_xa" của dia_ban.json lấy theo cột của CSDL (cột là gốc), nên sau mỗi lần ghi
hai nơi khớp nhau. Mỗi lệnh ghi khóa dòng địa bàn (FOR UPDATE): hai quản trị viên lưu cùng lúc thì lần sau ghi đè lần trước — bảng khai
báo ít người sửa, không dùng phien_ban từng dòng như tuyến /dia-ban, /thon của app.

Khác bản trên máy: Cất địa bàn là cất mềm (cột dia_ban.cat_luc — 18/11/2026; máy dời thư mục sang data/_cu_/), tạo lại xã cùng tên thì
đưa lại; số hồ sơ quét đếm
theo bảng ho_so_quet (thư mục <Mã>/ của từng đơn vị), số phiên theo phien_ocr; gợi ý tên thôn = đơn vị đã có hồ sơ quét."""

import json
import re
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from trung_tam import ban_do as BD
from trung_tam import mo_hinh as M
from trung_tam import nhat_ky
from trung_tam import quan_tri as QTT
from trung_tam import vbdlis_cau_hinh as VBDLIS
from trung_tam.csdl import SESSION, escape_like
from trung_tam.loi import INVALID_DATA, NOT_FOUND, ApiError
from trung_tam.xac_thuc import ADMIN, CurrentUser

router = APIRouter(prefix='/api/v1/quan-tri-dia-ban')


def _core_modules():
    """→ (config, core.quan_tri_dia_ban, core.paths) — mã dùng chung với giao diện trên máy (BD.loi nạp sys.path ui/ + scripts/)."""
    _, config, paths = BD.error()
    from core import quan_tri_dia_ban as QT
    return config, QT, paths


def _village_word(config, locality):
    """'thôn' / 'TDP' (phường) / 'thôn / TDP' (đặc khu) cho câu về thôn của địa bàn `db` (config.village_owner, 28/11/2026)."""
    return config.village_owner(config._first_level(_two_level_address(config, locality).get('xa_moi'), config.COMMUNE_LEVEL))


def _field_error(message, field, **extra):
    return ApiError(422, INVALID_DATA, message, truong=field, **extra)


# ------------------------------------------------------------------------------------------------------------ đọc CSDL
def _locality_by_code(session, code, lock=False):
    """Địa bàn theo mã `tinh/xa` (khoa=True: FOR UPDATE — lệnh ghi); không có → 404."""
    query = select(M.Locality).where(M.Locality.ma == (code or '').strip())
    locality = session.execute(query.with_for_update() if lock else query).scalar()
    if locality is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này trên máy chủ — tải lại trang rồi chọn lại.')
    return locality


def _villages(session, locality_id):
    return session.execute(select(M.Hamlet).where(M.Hamlet.dia_ban_id == locality_id).order_by(M.Hamlet.thu_tu, M.Hamlet.id)).scalars().all()


def _two_level_address(config, locality):
    """Cấu hình Địa chỉ 2 cấp của địa bàn như config.two_level_address: cột cau_hinh → bảng có sẵn trong chương trình → {}."""
    v = (locality.cau_hinh or {}).get('dia_chi_2_cap')
    return v if isinstance(v, dict) else (config.ADDRESS_2_LEVEL.get(locality.ma) or {})


def _record_counts(session, locality_id=None):
    """{id địa bàn: {đơn vị: số hồ sơ}} — hồ sơ = thư mục <Mã>/ (đoạn đầu của `duong`) trong đơn vị, chỉ hồ sơ GCN."""
    cau = select(M.ScannedDossier.dia_ban_id, M.ScannedDossier.don_vi, M.ScannedDossier.duong).where(M.ScannedDossier.loai == 'gcn')
    if locality_id is not None:
        cau = cau.where(M.ScannedDossier.dia_ban_id == locality_id)
    thu_muc = {}
    for id_, don_vi, duong in session.execute(cau):
        if '/' in duong:
            thu_muc.setdefault(id_, {}).setdefault(don_vi, set()).add(duong.split('/', 1)[0])
    return {id_: {dv: len(s) for dv, s in theo.items()} for id_, theo in thu_muc.items()}


def _record_counter(config, by_unit):
    """Hàm đếm hồ sơ của một thôn (so tên như config.normalize_tdp)."""
    so = {}
    for dv, n in by_unit.items():
        so[config.normalize_tdp(dv)] = so.get(config.normalize_tdp(dv), 0) + n
    return lambda ten: so.get(config.normalize_tdp(ten), 0)


def _village_suggestions(config, locality, by_unit, villages):
    """Tên gợi ý cho hộp thêm thôn — như QT.hamlet_suggestions: đơn vị đã có hồ sơ quét mà chưa có trong danh sách thôn."""
    da, out, xa = {config.normalize_tdp(t) for t in villages}, [], locality.ma.split('/')[-1]
    for t in sorted(by_unit):
        t = config.unit_name(t)
        if t and not config.unit_error(t) and config.normalize_name(t) != xa and config.normalize_tdp(t) not in da:
            da.add(config.normalize_tdp(t))
            out.append(t)
    return out


def _sheets_by_set(session, locality_id):
    """({tên bộ: [tờ]}, mọi tờ đã đọc xếp theo số) của địa bàn."""
    _, _, paths = _core_modules()
    bo, theo_bo, _ = BD.sets(session, locality_id)
    return {b['ten']: theo_bo[m] for m, b in bo['bo'].items()}, paths.sort_sheets({t for ds in theo_bo.values() for t in ds})


def _province_records(session):
    """({mã tỉnh: bản ghi riêng}, mã các tỉnh đang có: tỉnh của các địa bàn + tỉnh có bản ghi riêng)."""
    rieng = {t.ma: t for t in session.execute(select(M.Province).order_by(M.Province.ma)).scalars()}
    cua_xa = [m.split('/')[0] for m in session.execute(select(M.Locality.ma).order_by(M.Locality.ma)).scalars()]
    return rieng, list(dict.fromkeys([*cua_xa, *rieng]))


def _province_level(config, session, province_code):
    """Cấp của tỉnh theo một xã cùng tỉnh đã khai Địa chỉ 2 cấp (như config.province_level_name) → '' khi chưa xã nào khai."""
    for locality in session.execute(select(M.Locality).where(M.Locality.ma.like(f'{escape_like(province_code)}/%', escape='\\')).order_by(M.Locality.ma)).scalars():
        cap = config._first_level(_two_level_address(config, locality).get('tinh_moi'), config.PROVINCE_LEVEL)
        if cap:
            return cap
    return ''


# ------------------------------------------------------------------------------------------------------------ vùng tạm
def _write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')


@contextmanager
def _temp_workspace(session, localities):
    """dia_ban.json + thon.json của các địa bàn `ds` dựng từ CSDL vào một thư mục tạm → (gốc, {mã: bộ đường dẫn của config}). "ten" /
    "ma_xa" trong dia_ban.json theo cột của CSDL."""
    cfg = _core_modules()[0]
    with tempfile.TemporaryDirectory(prefix='banin_quan_tri_') as tam:
        dd = {}
        for locality in localities:
            dd[locality.ma] = cfg.paths(Path(tam), locality.ma)
            thon = _villages(session, locality.id)
            _write_json(dd[locality.ma]['LOCALITY_PATH'], {**(locality.cau_hinh or {}), 'ten': [locality.ten_tinh, locality.ten_xa], **({'ma_xa': locality.ma_xa} if locality.ma_xa else {})})
            _write_json(dd[locality.ma]['VILLAGE_PATH'], {'thon': [t.ten for t in thon], 'to_ban_do': {t.ten: t.to_ban_do for t in thon if t.to_ban_do},
                                               'thon_cu': {t.ten: t.thon_cu for t in thon if t.thon_cu}})
        yield Path(tam), dd


def _sync_workspace_to_db(session, user, locality, paths):
    """Đưa dia_ban.json + thon.json của vùng tạm về CSDL: cột tên / mã xã theo file, cau_hinh = nguyên file, bảng thôn thay cả bảng (thôn
    không còn trong file thì xóa). → kết quả của quan_tri.ap_dia_ban."""
    cfg = _core_modules()[0]
    ch = json.loads(Path(paths['LOCALITY_PATH']).read_text(encoding='utf-8'))
    ten = ch.get('ten')
    ten_tinh, ten_xa = ten if isinstance(ten, list) and len(ten) == 2 and all(isinstance(x, str) and x for x in ten) else (locality.ten_tinh, locality.ten_xa)
    ma_xa = str(ch.get('ma_xa') or '')
    f = paths['VILLAGE_PATH']
    to, cu = cfg.read_sheet_villages(f), cfg.read_old_villages(f)
    thon = [{'ten': t, 'thu_tu': i, 'to_ban_do': to.get(t, []), 'thon_cu': cu.get(t, {})} for i, t in enumerate(cfg.read_villages(f))]
    return QTT.apply_locality(session, {'ma': locality.ma, 'ten_tinh': ten_tinh, 'ten_xa': ten_xa, 'ma_xa': ma_xa if re.fullmatch(r'\d{5}', ma_xa) else locality.ma_xa,
                                  'cau_hinh': ch}, thon, user=user, delete_parcel=True)


def cap_dia_ban(session, ds):
    """{id địa bàn: {'cap_tinh', 'cap_xa'}} của các địa bàn `ds` theo đúng cách mục Tổng quan tính (Địa chỉ 2 cấp của xã; cấp tỉnh chưa
    khai thì theo bản ghi riêng của tỉnh rồi theo xã khác cùng tỉnh) — '' khi chưa biết. Ô Địa bàn làm việc của bản web ghi chữ cấp thật
    ("Thành phố", "Xã", "Thôn") như bản trên máy (17/11/2026)."""
    if not ds:
        return {}
    cfg = _core_modules()[0]
    rieng = {t.ma: t.cap for t in session.execute(select(M.Province)).scalars()}
    cap = {}
    for locality in ds:
        dc = _two_level_address(cfg, locality)
        cap[locality.id] = {'cap_tinh': cfg._first_level(dc.get('tinh_moi'), cfg.PROVINCE_LEVEL), 'cap_xa': cfg._first_level(dc.get('xa_moi'), cfg.COMMUNE_LEVEL)}
    theo_tinh = {}
    for locality in ds:
        theo_tinh.setdefault(locality.ma.split('/')[0], []).append(locality.id)
    for ma_tinh, ids in theo_tinh.items():
        chung = rieng.get(ma_tinh) or next((cap[i]['cap_tinh'] for i in ids if cap[i]['cap_tinh']), '') \
            or _province_level(cfg, session, ma_tinh)
        for i in ids:
            cap[i]['cap_tinh'] = cap[i]['cap_tinh'] or chung or ''
    return cap


# ------------------------------------------------------------------------------------------------------------ Tổng quan
@router.get('/tong-quan')
def tong_quan(user: CurrentUser = ADMIN, session: Session = SESSION):
    cfg = _core_modules()[0]
    ds = session.execute(select(M.Locality).where(M.Locality.cat_luc.is_(None)).order_by(M.Locality.ma)).scalars().all()
    thon = {}
    for id_, to in session.execute(select(M.Hamlet.dia_ban_id, M.Hamlet.to_ban_do)):
        n, s = thon.get(id_, (0, set()))
        thon[id_] = (n + 1, s | {str(t) for t in to or []})
    ho_so = _record_counts(session)
    so_phien = dict(session.execute(select(M.OcrSession.dia_ban_id, func.count()).group_by(M.OcrSession.dia_ban_id)).all())
    da_lam = dict(session.execute(select(M.DoneSource.dia_ban_id, M.DoneSource.ten)).all())
    out = []
    for locality in ds:
        dc = _two_level_address(cfg, locality)
        kb = (locality.cau_hinh or {}).get('da_lam')
        so_thon, to = thon.get(locality.id, (0, set()))
        out.append({'ma': locality.ma, 'tinh': locality.ma.split('/')[0], 'ten_tinh': locality.ten_tinh, 'ten_xa': locality.ten_xa,
                    'cap_tinh': cfg._first_level(dc.get('tinh_moi'), cfg.PROVINCE_LEVEL), 'cap_xa': cfg._first_level(dc.get('xa_moi'), cfg.COMMUNE_LEVEL),
                    'so_thon': so_thon, 'so_to': len(to), 'so_ho_so': sum(ho_so.get(locality.id, {}).values()), 'so_phien': so_phien.get(locality.id, 0),
                    'ma_xa': locality.ma_xa or '', 'da_lam': da_lam.get(locality.id) or (kb.get('file') if isinstance(kb, dict) else '') or '',
                    'quy_doi_to': bool(BD.convert(locality)), 'dia_chi_2_cap': bool(dc), 'xa_cu': list(dc.get('xa_cu') or []), 'tren_may': True})
    rieng, ma_tinh = _province_records(session)
    ds_tinh = []
    for m in ma_tinh:
        r, xa = rieng.get(m), [x for x in out if x['tinh'] == m]
        cap = (r.cap if r else '') or next((x['cap_tinh'] for x in xa if x['cap_tinh']), '')
        for x in xa:
            x['cap_tinh'] = x['cap_tinh'] or cap
        ds_tinh.append({'ma': m, 'ten': (r.ten if r else '') or (xa[0]['ten_tinh'] if xa else cfg.STANDARD_PROVINCE_NAME.get(m, m)), 'cap': cap, 'rieng': bool(r)})
    return {'ds': out, 'tinh': ds_tinh}


class Cat(BaseModel):
    dia_ban: str = ''


def _set_archived(session, user, locality, moment):
    """Cất (luc = now()) / đưa lại (None) một địa bàn: nhật ký trước / sau + sự kiện 'dia_ban' (ô Địa bàn đang mở đọc lại danh sách)."""
    from trung_tam import dong_bo
    from trung_tam.routers.dia_ban import ra_dia_ban
    truoc = {'cat_luc': locality.cat_luc.isoformat() if locality.cat_luc else None}
    locality.cat_luc = moment
    locality.phien_ban += 1
    session.flush()
    session.refresh(locality)
    nhat_ky.write(session, user, 'cat' if moment is not None else 'dua_lai', 'dia_ban', locality.id, before=truoc,
                after={'cat_luc': locality.cat_luc.isoformat() if locality.cat_luc else None}, locality_id=locality.id)
    dong_bo.emit(session, 'sua', 'dia_ban', locality.id, locality.id, {**ra_dia_ban(locality), 'cat': locality.cat_luc is not None})


@router.post('/cat')
def cat(payload: Cat, user: CurrentUser = ADMIN, session: Session = SESSION):
    """Nút Cất của dòng xã (như POST /api/quan-tri-dia-ban/cat của máy — đổi tên thư mục sang data/_cu_/): cất MỀM — địa bàn không còn
    trong danh sách địa bàn, ô Địa bàn, Tiến độ, trang Quản trị; mọi dữ liệu (hồ sơ, phiên, sổ, bản đồ, quyền) giữ nguyên. Đưa lại: Thêm
    xã / phường cùng tên (POST /tao). Đang có việc chờ / chạy ở địa bàn → 423. → {dia_ban}."""
    from trung_tam import viec as V
    locality = _locality_by_code(session, payload.dia_ban, lock=True)
    if locality.cat_luc is not None:
        raise ApiError(404, NOT_FOUND, 'Địa bàn này đã cất — tải lại trang.')
    if session.execute(select(M.Job.id).where(M.Job.dia_ban_id == locality.id, M.Job.trang_thai.in_(V.OPEN)).limit(1)).scalar() is not None:
        raise ApiError(423, 'dang_chay_viec', 'Địa bàn đang có việc chờ / đang chạy (máy thợ, máy chủ) — chờ xong hoặc hủy việc rồi cất.')
    _set_archived(session, user, locality, func.now())
    return {'dia_ban': locality.ma}


# ------------------------------------------------------------------------------------------------------------ Tỉnh / thành phố
class TinhMoi(BaseModel):
    ten: str = ''
    cap: str = ''


class TinhSua(BaseModel):
    tinh: str = ''
    ten: str = ''
    cap: str = ''


def _save_province(session, user, code, name, level):
    cu = session.get(M.Province, code)
    truoc = {'ten': cu.ten, 'cap': cu.cap} if cu else None
    if cu is None:
        cu = M.Province(ma=code)
        session.add(cu)
    cu.ten, cu.cap, cu.sua_luc = name, level, datetime.now(timezone.utc)
    session.flush()
    if truoc != {'ten': name, 'cap': level}:
        nhat_ky.write(session, user, 'sua' if truoc else 'them', 'tinh', code, before=truoc, after={'ten': name, 'cap': level})


@router.post('/tinh')
def them_tinh(payload: TinhMoi, user: CurrentUser = ADMIN, session: Session = SESSION):
    """Như QT.create_province: mã = config.normalize_name(tên); tên sai, cấp lạ, trùng tỉnh đã có → 422 không ghi gì. → {ma, ten, cap}."""
    cfg, QT, _ = _core_modules()
    ten, ok = QT.typed_name(payload.ten)
    if not ok:
        raise _field_error(QT.INVALID_NAME_MESSAGE, 'ten')
    ten, cap = cfg.unit_name(ten), (payload.cap or '').strip()
    if not ten:
        raise _field_error('Gõ tên tỉnh / thành phố', 'ten')
    if cap not in cfg.PROVINCE_LEVEL:
        raise _field_error(f'Cấp phải là một trong: {", ".join(cfg.PROVINCE_LEVEL)}', 'ten')
    ma = cfg.normalize_name(ten)
    if not ma:
        raise _field_error('Tên tỉnh / thành phố phải có chữ hoặc số', 'ten')
    if ma in cfg._NON_LOCALITY_NAMES or ma.split('.')[0].upper() in cfg._WINDOWS_FORBIDDEN_NAMES:
        raise _field_error(f'Tên tỉnh "{ten}" trùng tên dành riêng của chương trình — đặt tên khác', 'ten')
    if ma in _province_records(session)[1]:
        raise _field_error(f'Đã có tỉnh / thành phố "{ten}" trong danh sách', 'ten')
    _save_province(session, user, ma, ten, cap)
    return {'ma': ma, 'ten': ten, 'cap': cap}


@router.put('/tinh')
def luu_tinh(payload: TinhSua, user: CurrentUser = ADMIN, session: Session = SESSION):
    """Tên có dấu + chữ cấp ('' = giữ) của tỉnh `tinh` cho bản ghi riêng và MỌI xã của tỉnh (QT.rename_province trên vùng tạm: tên tỉnh của từng
    xã, 'tinh_moi' của Địa chỉ 2 cấp ở xã đã khai). → {doi_ten, doi_cap} (mã các xã đã ghi)."""
    cfg, QT, _ = _core_modules()
    rieng, ma_tinh = _province_records(session)
    tinh = (payload.tinh or '').strip()
    if tinh not in ma_tinh:
        raise _field_error('Không có tỉnh / thành phố này trong danh sách — tải lại trang rồi chọn lại.', 'tinh')
    ten, ok = QT.typed_name(payload.ten)
    if not ok:
        raise _field_error(QT.INVALID_NAME_MESSAGE, 'ten')
    cap = (payload.cap or '').strip()
    cua = session.execute(select(M.Locality).where(M.Locality.ma.like(f'{escape_like(tinh)}/%', escape='\\')).order_by(M.Locality.ma).with_for_update()).scalars().all()
    with _temp_workspace(session, cua) as (tam, dd):
        try:
            kq = QT.rename_province(tam, [d.ma for d in cua], ten, cap)
        except ValueError as e:
            raise _field_error(str(e), 'ten') from None
        for d in cua:
            _sync_workspace_to_db(session, user, d, dd[d.ma])
    _save_province(session, user, tinh, cfg.unit_name(ten), cap or (rieng[tinh].cap if tinh in rieng else ''))
    return {'ok': True, **kq}


# ------------------------------------------------------------------------------------------------------------ Xã / phường
class TenDiaBan(BaseModel):
    tinh_ma: str = ''
    phuong: str = ''
    ma_xa: str = ''


class SuaXa(BaseModel):
    dia_ban: str = ''
    ten: str = ''
    ma_xa: str = ''
    cap_xa: str = ''
    xa_cu: list[str] | None = None


def _check_names(session, payload):
    """Như kiem_ten của bản trên máy (tỉnh chọn trong danh sách): tên gọn, lỗi [câu], mã `tinh/xa`, đủ?, đã có?"""
    cfg, QT, _ = _core_modules()
    rieng, ma_tinh = _province_records(session)
    tinh_ma = (payload.tinh_ma or '').strip()
    co_tinh = tinh_ma in ma_tinh
    xa_dau = session.execute(select(M.Locality).where(M.Locality.ma.like(f'{escape_like(tinh_ma)}/%', escape='\\')).order_by(M.Locality.ma)).scalars().first() if co_tinh else None
    tinh = ((rieng[tinh_ma].ten if tinh_ma in rieng else '') or (xa_dau.ten_tinh if xa_dau else cfg.STANDARD_PROVINCE_NAME.get(tinh_ma, tinh_ma))) if co_tinh else ''
    phuong, ok = QT.typed_name(payload.phuong)
    ma_xa = (payload.ma_xa or '').strip()
    loi = [] if co_tinh or not tinh_ma else ['Chọn tỉnh / thành phố trong danh sách — tỉnh mới thêm ở mục Tỉnh / thành phố.']
    if not ok:
        loi.append(QT.INVALID_NAME_MESSAGE)
    if ma_xa and cfg.commune_code_error(ma_xa):
        loi.append(cfg.commune_code_error(ma_xa))
    cp = cfg.normalize_name(phuong)
    if cp and cp.split('.')[0].upper() in cfg._WINDOWS_FORBIDDEN_NAMES:
        loi.append(f'Tên "{phuong}" trùng tên thiết bị của Windows — đặt tên khác.')
    du = not loi and bool(co_tinh and cp)
    ma = f'{tinh_ma}/{cp}'
    co = session.execute(select(M.Locality).where(M.Locality.ma == ma)).scalar() if du else None
    return {'tinh': tinh, 'phuong': phuong, 'ma_xa': ma_xa, 'loi': loi, 'ma': ma, 'du': du, 'da_co': co is not None, 'ma_tinh': tinh_ma,
            'da_cat': bool(co is not None and co.cat_luc is not None)}


@router.post('/kiem-ten')
def kiem(payload: TenDiaBan, user: CurrentUser = ADMIN, session: Session = SESSION):
    k = _check_names(session, payload)
    cau = ''
    if k['du']:
        cau = (f'Địa bàn `{k["ma"]}` đã cất trên máy chủ — bấm Đưa lại để dùng tiếp (dữ liệu cũ còn nguyên).' if k['da_cat'] else
               f'Đã có địa bàn `{k["ma"]}` trên máy chủ — chuyển sang địa bàn này.' if k['da_co'] else
               f'Mã địa bàn sẽ tạo: `{k["ma"]}`. Tạo xong thì cấp quyền cho từng người ở mục Người dùng.')
    nut = 'Đưa lại' if k['da_cat'] else 'Chuyển sang' if k['da_co'] else 'Tạo địa bàn'
    return {**k, 'chu_thich': cau, 'nut': nut, 'ghi_de': []}


@router.post('/tao')
def tao(payload: TenDiaBan, user: CurrentUser = ADMIN, session: Session = SESSION):
    """Tạo địa bàn (tên tỉnh theo tỉnh đã chọn). Đã có → không ghi gì, chỉ trả mã (trang chuyển sang địa bàn đó); đã cất → đưa lại
    (bỏ dấu cất, dữ liệu như lúc cất). → {dia_ban, ghi_de}."""
    k = _check_names(session, payload)
    if not k['du']:
        raise _field_error('; '.join(k['loi']) or 'Chọn tỉnh / thành phố và gõ tên phường / xã.', 'ten')
    if k['da_cat']:
        locality = _locality_by_code(session, k['ma'], lock=True)
        _set_archived(session, user, locality, None)
    elif not k['da_co']:
        cfg = _core_modules()[0]
        ten = [k['tinh'], cfg.unit_name(k['phuong'])]
        QTT.apply_locality(session, {'ma': k['ma'], 'ten_tinh': ten[0], 'ten_xa': ten[1], 'ma_xa': k['ma_xa'] or None,
                               'cau_hinh': {'ten': ten, **({'ma_xa': k['ma_xa']} if k['ma_xa'] else {})}}, [], user=user)
    return {'dia_ban': k['ma'], 'ghi_de': []}


@router.put('/xa')
def sua_xa(payload: SuaXa, user: CurrentUser = ADMIN, session: Session = SESSION):
    """Hộp Sửa của dòng xã: tên có dấu + mã xã (trống = giữ) + cấp xã và các xã cũ của Địa chỉ 2 cấp (QT.commune_address_config). Kiểm hết rồi mới ghi."""
    cfg, QT, _ = _core_modules()
    locality = _locality_by_code(session, payload.dia_ban, lock=True)
    ten, ok = QT.typed_name(payload.ten)
    if not ok:
        raise _field_error(QT.INVALID_NAME_MESSAGE, 'ten')
    if not ten:
        raise _field_error('Gõ tên xã / phường.', 'ten')
    ma = (payload.ma_xa or '').strip()
    if ma and cfg.commune_code_error(ma):
        raise _field_error(cfg.commune_code_error(ma), 'ma_xa')
    ma_tinh = locality.ma.split('/')[0]
    rieng = session.get(M.Province, ma_tinh)
    tinh = (rieng.ten if rieng else '') or locality.ten_tinh
    try:
        dc = QT.commune_address_config(_two_level_address(cfg, locality), ten, tinh, payload.cap_xa, payload.xa_cu, rieng.cap if rieng else '', _province_level(cfg, session, ma_tinh))
    except ValueError as e:
        raise _field_error(str(e), 'cap_xa') from None
    with _temp_workspace(session, [locality]) as (_, dd):
        f = dd[locality.ma]['LOCALITY_PATH']
        try:
            if dc is not None:
                cfg.normalize_two_level_address(dc)
            cfg.save_name(tinh, ten, f)
            if ma:
                cfg.save_commune_code(ma, f)
            if dc is not None:
                cfg.save_two_level_address(dc, f)
        except ValueError as e:
            raise _field_error(str(e), 'ten') from None
        _sync_workspace_to_db(session, user, locality, dd[locality.ma])
    return {'ok': True, 'dia_ban': locality.ma}


# ------------------------------------------------------------------------------------------------------------ Thôn / TDP
class ThonCu(BaseModel):
    ten: str = ''
    to: list[str] = []


class DongThon(BaseModel):
    ten: str = ''
    to_ban_do: list[str] = []
    thon_cu: list[ThonCu] | None = None
    ten_cu: list[str] | None = None


class BangThon(BaseModel):
    dong: list[DongThon] = []
    them: list[str] = []
    dia_ban: str = ''


def _village_table(session, locality, record_counts):
    """Bảng thôn của một địa bàn đúng khuôn GET /api/quan-tri-dia-ban/thon của 8501."""
    cfg, QT, paths = _core_modules()
    thon = _villages(session, locality.id)
    dc = _two_level_address(cfg, locality)
    doi = QT.rename_pairs(dc)
    _, to_doc = _sheets_by_set(session, locality.id)
    to_thon = {t.ten: list(t.to_ban_do or []) for t in thon}
    dem = _record_counter(cfg, record_counts)
    return {'dong': [{'ten': t.ten, 'to_ban_do': to_thon[t.ten], 'so_ho_so': dem(t.ten),
                      'thon_cu': [{'ten': c, 'to': list(ds)} for c, ds in (t.thon_cu or {}).items()],
                      'ten_cu': [k for k, m in doi if cfg.normalize_tdp(m) == cfg.normalize_tdp(t.ten)]} for t in thon],
            'co_dia_chi': bool(dc), 'to_chon': paths.sort_sheets(set(to_doc) | {x for ds in to_thon.values() for x in ds}),
            'goi_y': _village_suggestions(cfg, locality, record_counts, [t.ten for t in thon]), 'ghi_chu': QT.sheet_notes(to_thon, to_doc, _village_word(cfg, locality))}


@router.get('/thon-moi-xa')
def thon_moi_xa(user: CurrentUser = ADMIN, session: Session = SESSION):
    cfg = _core_modules()[0]
    ho_so = _record_counts(session)
    return {'xa': [{'ma': locality.ma, 'ten_xa': locality.ten_xa, 'cap_xa': cfg._first_level(_two_level_address(cfg, locality).get('xa_moi'), cfg.COMMUNE_LEVEL), 'ten_tinh': locality.ten_tinh,
                    'loi': '', **_village_table(session, locality, ho_so.get(locality.id, {}))}
                   for locality in session.execute(select(M.Locality).where(M.Locality.cat_luc.is_(None)).order_by(M.Locality.ma)).scalars().all()]}


def _check_villages(session, payload, locality):
    """→ (thôn đang có, tên mới, {tên: [tờ]}, lỗi, trùng, cảnh báo, thôn cũ mới | None, Địa chỉ 2 cấp đang có, thon_doi mới | None)."""
    cfg, QT, _ = _core_modules()
    goc = [t.ten for t in _villages(session, locality.id)]
    ho_so = _record_counts(session, locality.id).get(locality.id, {})
    goi_y = _village_suggestions(cfg, locality, ho_so, goc)

    def chon_them(x):
        ten = next((g for g in goi_y if cfg.nfc(g) == cfg.nfc(x)), None)
        if ten is None:
            raise _field_error(f'Không có {x!s:.60} trong danh sách hiện có — tải lại trang rồi chọn lại.', 'them')
        return ten
    ten, to_moi, loi, trung, canh_bao, cu_moi = QT.validate_hamlets(payload, goc, _record_counter(cfg, ho_so), chon_them, _village_word(cfg, locality))
    dc = _two_level_address(cfg, locality)
    doi, loi_doi = QT.new_hamlet_renames(payload, goc, dc)
    return goc, ten, to_moi, loi + loi_doi, trung, canh_bao, cu_moi, dc, doi


@router.post('/thon/kiem')
def thon_kiem(payload: BangThon, user: CurrentUser = ADMIN, session: Session = SESSION):
    QT = _core_modules()[1]
    locality = _locality_by_code(session, payload.dia_ban)
    _, _, to_moi, loi, trung, canh_bao, _, _, _ = _check_villages(session, payload, locality)
    return {'loi': loi, 'trung': trung, 'canh_bao': canh_bao,
            'ghi_chu': QT.sheet_notes(to_moi, _sheets_by_set(session, locality.id)[1], _village_word(_core_modules()[0], locality))}


@router.put('/thon')
def thon_luu(payload: BangThon, user: CurrentUser = ADMIN, session: Session = SESSION):
    """Lưu CẢ bảng thôn của xã `dia_ban` (config.save_villages trên vùng tạm: bỏ trùng, giữ thứ tự; thôn bỏ khỏi bảng thì xóa khỏi CSDL — hồ sơ
    quét và phiên OCR của thôn giữ nguyên) và, khi các dòng gửi 'ten_cu', "thon_doi" của Địa chỉ 2 cấp. Lỗi → 422, không ghi gì."""
    cfg = _core_modules()[0]
    locality = _locality_by_code(session, payload.dia_ban, lock=True)
    _, ten, to_moi, loi, _, _, cu_moi, dc, doi = _check_villages(session, payload, locality)
    moi_dc = None if doi is None else {**{k: dc[k] for k in ('xa_moi', 'tinh_moi', 'xa_cu') if k in dc}, 'thon_doi': doi}
    if moi_dc is not None:
        try:
            cfg.normalize_two_level_address(moi_dc)
        except ValueError as e:
            loi.append(f'Tên thôn cũ trong địa chỉ: {e}')
    if loi:
        raise _field_error('; '.join(loi), 'dong', loi_dong=loi)
    with _temp_workspace(session, [locality]) as (_, dd):
        d = dd[locality.ma]
        ds = cfg.save_villages(ten, village_path=d['VILLAGE_PATH'], input_dossier=d['INPUT_DOSSIER'], sheet_map=to_moi, old_village=cu_moi)
        if moi_dc is not None:
            cfg.save_two_level_address(moi_dc, d['LOCALITY_PATH'])
        _sync_workspace_to_db(session, user, locality, d)
    return {'thon': ds, 'dia_ban': locality.ma}


# ------------------------------------------------------------------------------------------------------------ Tờ bản đồ
class DongTo(BaseModel):
    to: str = ''
    thon: list[str] = []


class BangTo(BaseModel):
    dong: list[DongTo] = []


def _sheet_table(session, locality):
    QT = _core_modules()[1]
    thon = _villages(session, locality.id)
    return {'dong': QT.sheet_table({t.ten: list(t.to_ban_do) for t in thon if t.to_ban_do}, _sheets_by_set(session, locality.id)[0], BD.convert(locality)),
            'thon': [t.ten for t in thon]}


@router.get('/to')
def to_bang(dia_ban: str = '', user: CurrentUser = ADMIN, session: Session = SESSION):
    return _sheet_table(session, _locality_by_code(session, dia_ban))


@router.put('/to')
def to_luu(payload: BangTo, dia_ban: str = '', user: CurrentUser = ADMIN, session: Session = SESSION):
    """Lưu bảng tờ: ghi lại tờ của MỌI thôn theo bảng gửi lên (tờ không có trong bảng → không còn gán cho thôn nào); danh sách thôn và thôn
    cũ giữ nguyên. Thôn lạ, số tờ sai → 422, không ghi gì. → bảng mới."""
    cfg, QT, _ = _core_modules()
    locality = _locality_by_code(session, dia_ban, lock=True)
    ds_thon = [t.ten for t in _villages(session, locality.id)]
    t = _village_word(cfg, locality)
    if not ds_thon:
        raise _field_error(f'Địa bàn chưa có {t} nào — khai danh sách {t} ở mục Thôn / TDP rồi mới gán tờ.', 'dong')
    moi, loi = QT.hamlet_sheets_from_table([(d.to, d.thon) for d in payload.dong if (d.to or '').strip()], ds_thon, t)
    if loi:
        raise _field_error('; '.join(loi), 'dong', loi_dong=loi)
    with _temp_workspace(session, [locality]) as (_, dd):
        d = dd[locality.ma]
        cfg.save_villages(ds_thon, village_path=d['VILLAGE_PATH'], input_dossier=d['INPUT_DOSSIER'], sheet_map=moi)
        _sync_workspace_to_db(session, user, locality, d)
    session.expire_all()
    return _sheet_table(session, locality)


# ------------------------------------------------------------------------------------------------------------ quy đổi tờ
class QuyDoiTo(BaseModel):
    bang: dict | None = None


class ThuQuyDoi(BaseModel):
    bang: dict | None = None
    to: str = ''
    xa_cu: str = ''


def _sheet_conversion(session, locality):
    cfg = _core_modules()[0]
    co = isinstance((locality.cau_hinh or {}).get('quy_doi_to'), dict)
    return {'bang': BD.convert(locality) or {}, 'nguon': 'file' if co else 'code' if locality.ma in cfg.SHEET_CONVERSION else '', 'thon': [t.ten for t in _villages(session, locality.id)]}


@router.get('/quy-doi-to')
def quy_doi_to(dia_ban: str = '', user: CurrentUser = ADMIN, session: Session = SESSION):
    return _sheet_conversion(session, _locality_by_code(session, dia_ban))


@router.put('/quy-doi-to')
def luu_quy_doi_to(payload: QuyDoiTo, dia_ban: str = '', user: CurrentUser = ADMIN, session: Session = SESSION):
    """Lưu bảng (config.save_sheet_conversion trên vùng tạm); bang null = bỏ khai báo của địa bàn (về bảng có sẵn trong chương trình nếu có)."""
    cfg = _core_modules()[0]
    locality = _locality_by_code(session, dia_ban, lock=True)
    with _temp_workspace(session, [locality]) as (_, dd):
        try:
            cfg.save_sheet_conversion(payload.bang, dd[locality.ma]['LOCALITY_PATH'])
        except ValueError as e:
            raise _field_error(str(e), 'bang') from None
        _sync_workspace_to_db(session, user, locality, dd[locality.ma])
    session.expire_all()
    return _sheet_conversion(session, locality)


@router.post('/quy-doi-to/thu')
def thu_quy_doi_to(payload: ThuQuyDoi, dia_ban: str = '', user: CurrentUser = ADMIN, session: Session = SESSION):
    """Tính thử bằng đúng hàm của Bước 4 (validate.sheet_parcel_bddc): không gửi `bang` thì theo bảng đang có hiệu lực của địa bàn."""
    cfg = _core_modules()[0]
    from ocr import validate
    locality = _locality_by_code(session, dia_ban)
    try:
        bang = (BD.convert(locality) or {}) if payload.bang is None else (cfg.normalize_sheet_conversion(payload.bang) or {})
    except ValueError as e:
        raise _field_error(str(e), 'bang') from None
    to = (payload.to or '').strip()
    if not to.isdigit():
        raise _field_error('Gõ số tờ ghi trên GCN (chỉ chữ số).', 'to')
    xa = cfg.unit_name(payload.xa_cu)
    v, _, ly_do = validate.sheet_parcel_bddc(to, '', f'xã {xa}' if xa else '', bang)
    return {'to': v, 'ly_do': ly_do}


# ------------------------------------------------------------------------------------------------------------ VBDLIS
class SuaVbdlis(BaseModel):
    dia_ban: str = ''
    cau_hinh: dict = {}


@router.put('/vbdlis/cau-hinh')
def sua_vbdlis(payload: SuaVbdlis, user: CurrentUser = ADMIN, session: Session = SESSION):
    """Sửa cấu hình VBDLIS của một địa bàn (chỉ quản trị viên): ghi đè toàn bộ cột `dia_ban.cau_hinh_vbdlis` bằng khuôn
    `trung_tam/vbdlis_cau_hinh.py` (khóa lạ, mã xã sai, ngày kiểm sai → 422, không ghi gì); `phien_ban_cau_hinh` tự tăng 1;
    ghi nhật ký trước / sau (test_nhat_ky_du soát). Khóa dòng địa bàn (FOR UPDATE) như các lệnh ghi khác của file này."""
    locality = _locality_by_code(session, payload.dia_ban, lock=True)
    try:
        moi = VBDLIS.VbdlisConfig.model_validate(payload.cau_hinh or {})
    except ValidationError as e:
        loi = '; '.join(f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors())
        raise _field_error(f'Cấu hình VBDLIS không đúng khuôn: {loi}', 'cau_hinh') from None
    if moi.ma_dvhc and locality.ma_xa and moi.ma_dvhc != locality.ma_xa:
        raise _field_error(f"Mã ĐVHC trong cấu hình ({moi.ma_dvhc}) khác mã xã của địa bàn ({locality.ma_xa}).", 'cau_hinh')
    cu = locality.cau_hinh_vbdlis or {}
    moi.phien_ban_cau_hinh = (cu.get('phien_ban_cau_hinh') or 0) + 1
    truoc = nhat_ky.snapshot(locality, ('cau_hinh_vbdlis',))
    locality.cau_hinh_vbdlis = moi.model_dump()
    locality.phien_ban = (locality.phien_ban or 1) + 1
    nhat_ky.write(session, user, 'sua', 'dia_ban', locality.id, before=truoc, after=nhat_ky.snapshot(locality, ('cau_hinh_vbdlis',)), locality_id=locality.id)
    return {'ok': True, 'dia_ban': locality.ma, 'phien_ban_cau_hinh': moi.phien_ban_cau_hinh}
