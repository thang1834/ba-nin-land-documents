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
PUT  /api/v1/quan-tri-dia-ban/xa                 {dia_ban, ten, ma_xa, commune_level_name, xa_cu} — hộp Sửa của dòng xã
GET  /api/v1/quan-tri-dia-ban/thon-moi-xa        bảng thôn của mọi xã
POST /api/v1/quan-tri-dia-ban/thon/kiem          {dong, them, dia_ban} — kiểm bảng đang sửa (không ghi)
PUT  /api/v1/quan-tri-dia-ban/thon               cùng thân — lưu CẢ bảng thôn của một xã
GET | PUT /api/v1/quan-tri-dia-ban/to?dia_ban=           bảng tờ bản đồ nhìn từ phía tờ
GET | PUT /api/v1/quan-tri-dia-ban/quy-doi-to?dia_ban=   bảng quy đổi tờ GCN → tờ BĐĐC
POST /api/v1/quan-tri-dia-ban/quy-doi-to/thu?dia_ban=    tính thử bằng hàm của Bước 4
PUT  /api/v1/quan-tri-dia-ban/vbdlis/cau-hinh       {dia_ban, cau_hinh} — sửa cấu hình VBDLIS của một xã (GĐ C, 07/12/2026)

Cách ghi — "vùng tạm" như Bước 5 trên máy chủ (bo_chay.py) và app_config (routers/don_dkdd.py): dựng dia_ban.json + thon.json của địa
bàn từ CSDL vào thư mục tạm, sửa bằng CHÍNH các hàm của bản trên máy (config.save_name / save_commune_code / save_two_level_address / save_villages /
save_sheet_conversion, core.quan_tri_dia_ban) rồi đưa hai file về CSDL (quan_tri.ap_dia_ban: nhật ký + sự kiện từng bản ghi đổi) — cùng quy tắc,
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
from trung_tam.csdl import PHIEN, thoat_like
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import ADMIN, NguoiHienTai

router = APIRouter(prefix='/api/v1/quan-tri-dia-ban')


def _loi():
    """→ (config, core.quan_tri_dia_ban, core.paths) — mã dùng chung với giao diện trên máy (BD.loi nạp sys.path ui/ + scripts/)."""
    _, config, paths = BD.loi()
    from core import quan_tri_dia_ban as QT
    return config, QT, paths


def _chu_thon(cfg, db):
    """'thôn' / 'TDP' (phường) / 'thôn / TDP' (đặc khu) cho câu về thôn của địa bàn `db` (config.village_owner, 28/11/2026)."""
    return cfg.village_owner(cfg._first_level(_dc(cfg, db).get('xa_moi'), cfg.CAP_XA))


def _sai(cau, truong, **them):
    return LoiApi(422, DU_LIEU_SAI, cau, truong=truong, **them)


# ------------------------------------------------------------------------------------------------------------ đọc CSDL
def _dia_ban(phien, ma, khoa=False):
    """Địa bàn theo mã `tinh/xa` (khoa=True: FOR UPDATE — lệnh ghi); không có → 404."""
    cau = select(M.DiaBan).where(M.DiaBan.ma == (ma or '').strip())
    db = phien.execute(cau.with_for_update() if khoa else cau).scalar()
    if db is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này trên máy chủ — tải lại trang rồi chọn lại.')
    return db


def _thon(phien, db_id):
    return phien.execute(select(M.Thon).where(M.Thon.dia_ban_id == db_id).order_by(M.Thon.thu_tu, M.Thon.id)).scalars().all()


def _dc(cfg, db):
    """Cấu hình Địa chỉ 2 cấp của địa bàn như config.two_level_address: cột cau_hinh → bảng có sẵn trong chương trình → {}."""
    v = (db.cau_hinh or {}).get('dia_chi_2_cap')
    return v if isinstance(v, dict) else (cfg.ADDRESS_2_LEVEL.get(db.ma) or {})


def _ho_so(phien, db_id=None):
    """{id địa bàn: {đơn vị: số hồ sơ}} — hồ sơ = thư mục <Mã>/ (đoạn đầu của `duong`) trong đơn vị, chỉ hồ sơ GCN."""
    cau = select(M.HoSoQuet.dia_ban_id, M.HoSoQuet.don_vi, M.HoSoQuet.duong).where(M.HoSoQuet.loai == 'gcn')
    if db_id is not None:
        cau = cau.where(M.HoSoQuet.dia_ban_id == db_id)
    thu_muc = {}
    for id_, don_vi, duong in phien.execute(cau):
        if '/' in duong:
            thu_muc.setdefault(id_, {}).setdefault(don_vi, set()).add(duong.split('/', 1)[0])
    return {id_: {dv: len(s) for dv, s in theo.items()} for id_, theo in thu_muc.items()}


def _dem_ho_so(cfg, theo_don_vi):
    """Hàm đếm hồ sơ của một thôn (so tên như config.normalize_tdp)."""
    so = {}
    for dv, n in theo_don_vi.items():
        so[cfg.normalize_tdp(dv)] = so.get(cfg.normalize_tdp(dv), 0) + n
    return lambda ten: so.get(cfg.normalize_tdp(ten), 0)


def _goi_y(cfg, db, theo_don_vi, ds_thon):
    """Tên gợi ý cho hộp thêm thôn — như QT.goi_y_thon: đơn vị đã có hồ sơ quét mà chưa có trong danh sách thôn."""
    da, out, xa = {cfg.normalize_tdp(t) for t in ds_thon}, [], db.ma.split('/')[-1]
    for t in sorted(theo_don_vi):
        t = cfg.unit_name(t)
        if t and not cfg.unit_error(t) and cfg.normalize_name(t) != xa and cfg.normalize_tdp(t) not in da:
            da.add(cfg.normalize_tdp(t))
            out.append(t)
    return out


def _to_theo_bo(phien, db_id):
    """({tên bộ: [tờ]}, mọi tờ đã đọc xếp theo số) của địa bàn."""
    _, _, paths = _loi()
    bo, theo_bo, _ = BD.cac_bo(phien, db_id)
    return {b['ten']: theo_bo[m] for m, b in bo['bo'].items()}, paths.sap_xep_to({t for ds in theo_bo.values() for t in ds})


def _ds_tinh(phien):
    """({mã tỉnh: bản ghi riêng}, mã các tỉnh đang có: tỉnh của các địa bàn + tỉnh có bản ghi riêng)."""
    rieng = {t.ma: t for t in phien.execute(select(M.Tinh).order_by(M.Tinh.ma)).scalars()}
    cua_xa = [m.split('/')[0] for m in phien.execute(select(M.DiaBan.ma).order_by(M.DiaBan.ma)).scalars()]
    return rieng, list(dict.fromkeys([*cua_xa, *rieng]))


def _cap_tinh_khac(cfg, phien, ma_tinh):
    """Cấp của tỉnh theo một xã cùng tỉnh đã khai Địa chỉ 2 cấp (như config.province_level_name) → '' khi chưa xã nào khai."""
    for db in phien.execute(select(M.DiaBan).where(M.DiaBan.ma.like(f'{thoat_like(ma_tinh)}/%', escape='\\')).order_by(M.DiaBan.ma)).scalars():
        cap = cfg._first_level(_dc(cfg, db).get('tinh_moi'), cfg.PROVINCE_LEVEL)
        if cap:
            return cap
    return ''


# ------------------------------------------------------------------------------------------------------------ vùng tạm
def _ghi_json(duong, noi_dung):
    Path(duong).parent.mkdir(parents=True, exist_ok=True)
    Path(duong).write_text(json.dumps(noi_dung, ensure_ascii=False), encoding='utf-8')


@contextmanager
def _vung_tam(phien, ds):
    """dia_ban.json + thon.json của các địa bàn `ds` dựng từ CSDL vào một thư mục tạm → (gốc, {mã: bộ đường dẫn của config}). "ten" /
    "ma_xa" trong dia_ban.json theo cột của CSDL."""
    cfg = _loi()[0]
    with tempfile.TemporaryDirectory(prefix='banin_quan_tri_') as tam:
        dd = {}
        for db in ds:
            dd[db.ma] = cfg.paths(Path(tam), db.ma)
            thon = _thon(phien, db.id)
            _ghi_json(dd[db.ma]['LOCALITY_PATH'], {**(db.cau_hinh or {}), 'ten': [db.ten_tinh, db.ten_xa], **({'ma_xa': db.ma_xa} if db.ma_xa else {})})
            _ghi_json(dd[db.ma]['VILLAGE_PATH'], {'thon': [t.ten for t in thon], 'to_ban_do': {t.ten: t.to_ban_do for t in thon if t.to_ban_do},
                                               'thon_cu': {t.ten: t.old_village for t in thon if t.old_village}})
        yield Path(tam), dd


def _ve_csdl(phien, ai, db, dd):
    """Đưa dia_ban.json + thon.json của vùng tạm về CSDL: cột tên / mã xã theo file, cau_hinh = nguyên file, bảng thôn thay cả bảng (thôn
    không còn trong file thì xóa). → kết quả của quan_tri.ap_dia_ban."""
    cfg = _loi()[0]
    ch = json.loads(Path(dd['LOCALITY_PATH']).read_text(encoding='utf-8'))
    ten = ch.get('ten')
    ten_tinh, ten_xa = ten if isinstance(ten, list) and len(ten) == 2 and all(isinstance(x, str) and x for x in ten) else (db.ten_tinh, db.ten_xa)
    ma_xa = str(ch.get('ma_xa') or '')
    f = dd['VILLAGE_PATH']
    to, cu = cfg.read_sheet_villages(f), cfg.read_old_villages(f)
    thon = [{'ten': t, 'thu_tu': i, 'to_ban_do': to.get(t, []), 'thon_cu': cu.get(t, {})} for i, t in enumerate(cfg.read_villages(f))]
    return QTT.ap_dia_ban(phien, {'ma': db.ma, 'ten_tinh': ten_tinh, 'ten_xa': ten_xa, 'ma_xa': ma_xa if re.fullmatch(r'\d{5}', ma_xa) else db.ma_xa,
                                  'cau_hinh': ch}, thon, ai=ai, xoa_thua=True)


def cap_dia_ban(phien, ds):
    """{id địa bàn: {'province_level_name', 'commune_level_name'}} của các địa bàn `ds` theo đúng cách mục Tổng quan tính (Địa chỉ 2 cấp của xã; cấp tỉnh chưa
    khai thì theo bản ghi riêng của tỉnh rồi theo xã khác cùng tỉnh) — '' khi chưa biết. Ô Địa bàn làm việc của bản web ghi chữ cấp thật
    ("Thành phố", "Xã", "Thôn") như bản trên máy (17/11/2026)."""
    if not ds:
        return {}
    cfg = _loi()[0]
    rieng = {t.ma: t.cap for t in phien.execute(select(M.Tinh)).scalars()}
    cap = {}
    for db in ds:
        dc = _dc(cfg, db)
        cap[db.id] = {'cap_tinh': cfg._first_level(dc.get('tinh_moi'), cfg.PROVINCE_LEVEL), 'cap_xa': cfg._first_level(dc.get('xa_moi'), cfg.CAP_XA)}
    theo_tinh = {}
    for db in ds:
        theo_tinh.setdefault(db.ma.split('/')[0], []).append(db.id)
    for ma_tinh, ids in theo_tinh.items():
        chung = rieng.get(ma_tinh) or next((cap[i]['cap_tinh'] for i in ids if cap[i]['cap_tinh']), '') \
            or _cap_tinh_khac(cfg, phien, ma_tinh)
        for i in ids:
            cap[i]['cap_tinh'] = cap[i]['cap_tinh'] or chung or ''
    return cap


# ------------------------------------------------------------------------------------------------------------ Tổng quan
@router.get('/tong-quan')
def tong_quan(ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    cfg = _loi()[0]
    ds = phien.execute(select(M.DiaBan).where(M.DiaBan.cat_luc.is_(None)).order_by(M.DiaBan.ma)).scalars().all()
    thon = {}
    for id_, to in phien.execute(select(M.Thon.dia_ban_id, M.Thon.to_ban_do)):
        n, s = thon.get(id_, (0, set()))
        thon[id_] = (n + 1, s | {str(t) for t in to or []})
    ho_so = _ho_so(phien)
    so_phien = dict(phien.execute(select(M.PhienOcr.dia_ban_id, func.count()).group_by(M.PhienOcr.dia_ban_id)).all())
    da_lam = dict(phien.execute(select(M.DaLamNguon.dia_ban_id, M.DaLamNguon.ten)).all())
    out = []
    for db in ds:
        dc = _dc(cfg, db)
        kb = (db.cau_hinh or {}).get('da_lam')
        so_thon, to = thon.get(db.id, (0, set()))
        out.append({'ma': db.ma, 'tinh': db.ma.split('/')[0], 'ten_tinh': db.ten_tinh, 'ten_xa': db.ten_xa,
                    'cap_tinh': cfg._first_level(dc.get('tinh_moi'), cfg.PROVINCE_LEVEL), 'cap_xa': cfg._first_level(dc.get('xa_moi'), cfg.CAP_XA),
                    'so_thon': so_thon, 'so_to': len(to), 'so_ho_so': sum(ho_so.get(db.id, {}).values()), 'so_phien': so_phien.get(db.id, 0),
                    'ma_xa': db.ma_xa or '', 'da_lam': da_lam.get(db.id) or (kb.get('file') if isinstance(kb, dict) else '') or '',
                    'quy_doi_to': bool(BD.quy_doi(db)), 'dia_chi_2_cap': bool(dc), 'xa_cu': list(dc.get('xa_cu') or []), 'tren_may': True})
    rieng, ma_tinh = _ds_tinh(phien)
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


def _dat_cat(phien, ai, db, luc):
    """Cất (luc = now()) / đưa lại (None) một địa bàn: nhật ký trước / sau + sự kiện 'dia_ban' (ô Địa bàn đang mở đọc lại danh sách)."""
    from trung_tam import dong_bo
    from trung_tam.routers.dia_ban import ra_dia_ban
    truoc = {'cat_luc': db.cat_luc.isoformat() if db.cat_luc else None}
    db.cat_luc = luc
    db.phien_ban += 1
    phien.flush()
    phien.refresh(db)
    nhat_ky.ghi(phien, ai, 'cat' if luc is not None else 'dua_lai', 'dia_ban', db.id, truoc=truoc,
                sau={'cat_luc': db.cat_luc.isoformat() if db.cat_luc else None}, dia_ban_id=db.id)
    dong_bo.phat(phien, 'sua', 'dia_ban', db.id, db.id, {**ra_dia_ban(db), 'cat': db.cat_luc is not None})


@router.post('/cat')
def cat(than: Cat, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    """Nút Cất của dòng xã (như POST /api/quan-tri-dia-ban/cat của máy — đổi tên thư mục sang data/_cu_/): cất MỀM — địa bàn không còn
    trong danh sách địa bàn, ô Địa bàn, Tiến độ, trang Quản trị; mọi dữ liệu (hồ sơ, phiên, sổ, bản đồ, quyền) giữ nguyên. Đưa lại: Thêm
    xã / phường cùng tên (POST /tao). Đang có việc chờ / chạy ở địa bàn → 423. → {dia_ban}."""
    from trung_tam import viec as V
    db = _dia_ban(phien, than.dia_ban, khoa=True)
    if db.cat_luc is not None:
        raise LoiApi(404, KHONG_CO, 'Địa bàn này đã cất — tải lại trang.')
    if phien.execute(select(M.Viec.id).where(M.Viec.dia_ban_id == db.id, M.Viec.trang_thai.in_(V.DANG_MO)).limit(1)).scalar() is not None:
        raise LoiApi(423, 'dang_chay_viec', 'Địa bàn đang có việc chờ / đang chạy (máy thợ, máy chủ) — chờ xong hoặc hủy việc rồi cất.')
    _dat_cat(phien, ai, db, func.now())
    return {'dia_ban': db.ma}


# ------------------------------------------------------------------------------------------------------------ Tỉnh / thành phố
class TinhMoi(BaseModel):
    ten: str = ''
    cap: str = ''


class TinhSua(BaseModel):
    tinh: str = ''
    ten: str = ''
    cap: str = ''


def _luu_tinh(phien, ai, ma, ten, cap):
    cu = phien.get(M.Tinh, ma)
    truoc = {'ten': cu.ten, 'cap': cu.cap} if cu else None
    if cu is None:
        cu = M.Tinh(ma=ma)
        phien.add(cu)
    cu.ten, cu.cap, cu.sua_luc = ten, cap, datetime.now(timezone.utc)
    phien.flush()
    if truoc != {'ten': ten, 'cap': cap}:
        nhat_ky.ghi(phien, ai, 'sua' if truoc else 'them', 'tinh', ma, truoc=truoc, sau={'ten': ten, 'cap': cap})


@router.post('/tinh')
def them_tinh(than: TinhMoi, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    """Như QT.tao_tinh: mã = config.normalize_name(tên); tên sai, cấp lạ, trùng tỉnh đã có → 422 không ghi gì. → {ma, ten, cap}."""
    cfg, QT, _ = _loi()
    ten, ok = QT.ten_go(than.ten)
    if not ok:
        raise _sai(QT.CAU_TEN_SAI, 'ten')
    ten, cap = cfg.unit_name(ten), (than.cap or '').strip()
    if not ten:
        raise _sai('Gõ tên tỉnh / thành phố', 'ten')
    if cap not in cfg.PROVINCE_LEVEL:
        raise _sai(f'Cấp phải là một trong: {", ".join(cfg.PROVINCE_LEVEL)}', 'ten')
    ma = cfg.normalize_name(ten)
    if not ma:
        raise _sai('Tên tỉnh / thành phố phải có chữ hoặc số', 'ten')
    if ma in cfg._NON_LOCALITY_NAMES or ma.split('.')[0].upper() in cfg._WINDOWS_FORBIDDEN_NAMES:
        raise _sai(f'Tên tỉnh "{ten}" trùng tên dành riêng của chương trình — đặt tên khác', 'ten')
    if ma in _ds_tinh(phien)[1]:
        raise _sai(f'Đã có tỉnh / thành phố "{ten}" trong danh sách', 'ten')
    _luu_tinh(phien, ai, ma, ten, cap)
    return {'ma': ma, 'ten': ten, 'cap': cap}


@router.put('/tinh')
def luu_tinh(than: TinhSua, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    """Tên có dấu + chữ cấp ('' = giữ) của tỉnh `tinh` cho bản ghi riêng và MỌI xã của tỉnh (QT.doi_tinh trên vùng tạm: tên tỉnh của từng
    xã, 'tinh_moi' của Địa chỉ 2 cấp ở xã đã khai). → {rename, doi_cap} (mã các xã đã ghi)."""
    cfg, QT, _ = _loi()
    rieng, ma_tinh = _ds_tinh(phien)
    tinh = (than.tinh or '').strip()
    if tinh not in ma_tinh:
        raise _sai('Không có tỉnh / thành phố này trong danh sách — tải lại trang rồi chọn lại.', 'tinh')
    ten, ok = QT.ten_go(than.ten)
    if not ok:
        raise _sai(QT.CAU_TEN_SAI, 'ten')
    cap = (than.cap or '').strip()
    cua = phien.execute(select(M.DiaBan).where(M.DiaBan.ma.like(f'{thoat_like(tinh)}/%', escape='\\')).order_by(M.DiaBan.ma).with_for_update()).scalars().all()
    with _vung_tam(phien, cua) as (tam, dd):
        try:
            kq = QT.doi_tinh(tam, [d.ma for d in cua], ten, cap)
        except ValueError as e:
            raise _sai(str(e), 'ten') from None
        for d in cua:
            _ve_csdl(phien, ai, d, dd[d.ma])
    _luu_tinh(phien, ai, tinh, cfg.unit_name(ten), cap or (rieng[tinh].cap if tinh in rieng else ''))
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


def _kiem_ten(phien, than):
    """Như kiem_ten của bản trên máy (tỉnh chọn trong danh sách): tên gọn, lỗi [câu], mã `tinh/xa`, đủ?, đã có?"""
    cfg, QT, _ = _loi()
    rieng, ma_tinh = _ds_tinh(phien)
    tinh_ma = (than.tinh_ma or '').strip()
    co_tinh = tinh_ma in ma_tinh
    xa_dau = phien.execute(select(M.DiaBan).where(M.DiaBan.ma.like(f'{thoat_like(tinh_ma)}/%', escape='\\')).order_by(M.DiaBan.ma)).scalars().first() if co_tinh else None
    tinh = ((rieng[tinh_ma].ten if tinh_ma in rieng else '') or (xa_dau.ten_tinh if xa_dau else cfg.STANDARD_PROVINCE_NAME.get(tinh_ma, tinh_ma))) if co_tinh else ''
    phuong, ok = QT.ten_go(than.phuong)
    ma_xa = (than.ma_xa or '').strip()
    loi = [] if co_tinh or not tinh_ma else ['Chọn tỉnh / thành phố trong danh sách — tỉnh mới thêm ở mục Tỉnh / thành phố.']
    if not ok:
        loi.append(QT.CAU_TEN_SAI)
    if ma_xa and cfg.commune_code_error(ma_xa):
        loi.append(cfg.commune_code_error(ma_xa))
    cp = cfg.normalize_name(phuong)
    if cp and cp.split('.')[0].upper() in cfg._WINDOWS_FORBIDDEN_NAMES:
        loi.append(f'Tên "{phuong}" trùng tên thiết bị của Windows — đặt tên khác.')
    du = not loi and bool(co_tinh and cp)
    ma = f'{tinh_ma}/{cp}'
    co = phien.execute(select(M.DiaBan).where(M.DiaBan.ma == ma)).scalar() if du else None
    return {'tinh': tinh, 'phuong': phuong, 'ma_xa': ma_xa, 'loi': loi, 'ma': ma, 'du': du, 'da_co': co is not None, 'ma_tinh': tinh_ma,
            'da_cat': bool(co is not None and co.cat_luc is not None)}


@router.post('/kiem-ten')
def kiem(than: TenDiaBan, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    k = _kiem_ten(phien, than)
    cau = ''
    if k['du']:
        cau = (f'Địa bàn `{k["ma"]}` đã cất trên máy chủ — bấm Đưa lại để dùng tiếp (dữ liệu cũ còn nguyên).' if k['da_cat'] else
               f'Đã có địa bàn `{k["ma"]}` trên máy chủ — chuyển sang địa bàn này.' if k['da_co'] else
               f'Mã địa bàn sẽ tạo: `{k["ma"]}`. Tạo xong thì cấp quyền cho từng người ở mục Người dùng.')
    nut = 'Đưa lại' if k['da_cat'] else 'Chuyển sang' if k['da_co'] else 'Tạo địa bàn'
    return {**k, 'chu_thich': cau, 'nut': nut, 'ghi_de': []}


@router.post('/tao')
def tao(than: TenDiaBan, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    """Tạo địa bàn (tên tỉnh theo tỉnh đã chọn). Đã có → không ghi gì, chỉ trả mã (trang chuyển sang địa bàn đó); đã cất → đưa lại
    (bỏ dấu cất, dữ liệu như lúc cất). → {dia_ban, ghi_de}."""
    k = _kiem_ten(phien, than)
    if not k['du']:
        raise _sai('; '.join(k['loi']) or 'Chọn tỉnh / thành phố và gõ tên phường / xã.', 'ten')
    if k['da_cat']:
        db = _dia_ban(phien, k['ma'], khoa=True)
        _dat_cat(phien, ai, db, None)
    elif not k['da_co']:
        cfg = _loi()[0]
        ten = [k['tinh'], cfg.unit_name(k['phuong'])]
        QTT.ap_dia_ban(phien, {'ma': k['ma'], 'ten_tinh': ten[0], 'ten_xa': ten[1], 'ma_xa': k['ma_xa'] or None,
                               'cau_hinh': {'ten': ten, **({'ma_xa': k['ma_xa']} if k['ma_xa'] else {})}}, [], ai=ai)
    return {'dia_ban': k['ma'], 'ghi_de': []}


@router.put('/xa')
def sua_xa(than: SuaXa, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    """Hộp Sửa của dòng xã: tên có dấu + mã xã (trống = giữ) + cấp xã và các xã cũ của Địa chỉ 2 cấp (QT.dia_chi_xa). Kiểm hết rồi mới ghi."""
    cfg, QT, _ = _loi()
    db = _dia_ban(phien, than.dia_ban, khoa=True)
    ten, ok = QT.ten_go(than.ten)
    if not ok:
        raise _sai(QT.CAU_TEN_SAI, 'ten')
    if not ten:
        raise _sai('Gõ tên xã / phường.', 'ten')
    ma = (than.ma_xa or '').strip()
    if ma and cfg.commune_code_error(ma):
        raise _sai(cfg.commune_code_error(ma), 'ma_xa')
    ma_tinh = db.ma.split('/')[0]
    rieng = phien.get(M.Tinh, ma_tinh)
    tinh = (rieng.ten if rieng else '') or db.ten_tinh
    try:
        dc = QT.dia_chi_xa(_dc(cfg, db), ten, tinh, than.commune_level_name, than.xa_cu, rieng.cap if rieng else '', _cap_tinh_khac(cfg, phien, ma_tinh))
    except ValueError as e:
        raise _sai(str(e), 'cap_xa') from None
    with _vung_tam(phien, [db]) as (_, dd):
        f = dd[db.ma]['LOCALITY_PATH']
        try:
            if dc is not None:
                cfg.normalize_two_level_address(dc)
            cfg.save_name(tinh, ten, f)
            if ma:
                cfg.save_commune_code(ma, f)
            if dc is not None:
                cfg.save_two_level_address(dc, f)
        except ValueError as e:
            raise _sai(str(e), 'ten') from None
        _ve_csdl(phien, ai, db, dd[db.ma])
    return {'ok': True, 'dia_ban': db.ma}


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


def _bang_thon(phien, db, ho_so):
    """Bảng thôn của một địa bàn đúng khuôn GET /api/quan-tri-dia-ban/thon của 8501."""
    cfg, QT, paths = _loi()
    thon = _thon(phien, db.id)
    dc = _dc(cfg, db)
    doi = QT.cap_doi(dc)
    _, to_doc = _to_theo_bo(phien, db.id)
    to_thon = {t.ten: list(t.to_ban_do or []) for t in thon}
    dem = _dem_ho_so(cfg, ho_so)
    return {'dong': [{'ten': t.ten, 'to_ban_do': to_thon[t.ten], 'so_ho_so': dem(t.ten),
                      'thon_cu': [{'ten': c, 'to': list(ds)} for c, ds in (t.old_village or {}).items()],
                      'ten_cu': [k for k, m in doi if cfg.normalize_tdp(m) == cfg.normalize_tdp(t.ten)]} for t in thon],
            'co_dia_chi': bool(dc), 'to_chon': paths.sap_xep_to(set(to_doc) | {x for ds in to_thon.values() for x in ds}),
            'goi_y': _goi_y(cfg, db, ho_so, [t.ten for t in thon]), 'ghi_chu': QT.ghi_chu_to(to_thon, to_doc, _chu_thon(cfg, db))}


@router.get('/thon-moi-xa')
def thon_moi_xa(ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    cfg = _loi()[0]
    ho_so = _ho_so(phien)
    return {'xa': [{'ma': db.ma, 'ten_xa': db.ten_xa, 'cap_xa': cfg._first_level(_dc(cfg, db).get('xa_moi'), cfg.CAP_XA), 'ten_tinh': db.ten_tinh,
                    'loi': '', **_bang_thon(phien, db, ho_so.get(db.id, {}))}
                   for db in phien.execute(select(M.DiaBan).where(M.DiaBan.cat_luc.is_(None)).order_by(M.DiaBan.ma)).scalars().all()]}


def _kiem_thon(phien, than, db):
    """→ (thôn đang có, tên mới, {tên: [tờ]}, lỗi, trùng, cảnh báo, thôn cũ mới | None, Địa chỉ 2 cấp đang có, thon_doi mới | None)."""
    cfg, QT, _ = _loi()
    goc = [t.ten for t in _thon(phien, db.id)]
    ho_so = _ho_so(phien, db.id).get(db.id, {})
    goi_y = _goi_y(cfg, db, ho_so, goc)

    def chon_them(x):
        ten = next((g for g in goi_y if cfg.nfc(g) == cfg.nfc(x)), None)
        if ten is None:
            raise _sai(f'Không có {x!s:.60} trong danh sách hiện có — tải lại trang rồi chọn lại.', 'them')
        return ten
    ten, to_moi, loi, trung, canh_bao, cu_moi = QT.kiem_thon(than, goc, _dem_ho_so(cfg, ho_so), chon_them, _chu_thon(cfg, db))
    dc = _dc(cfg, db)
    doi, loi_doi = QT.thon_doi_moi(than, goc, dc)
    return goc, ten, to_moi, loi + loi_doi, trung, canh_bao, cu_moi, dc, doi


@router.post('/thon/kiem')
def thon_kiem(than: BangThon, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    QT = _loi()[1]
    db = _dia_ban(phien, than.dia_ban)
    _, _, to_moi, loi, trung, canh_bao, _, _, _ = _kiem_thon(phien, than, db)
    return {'loi': loi, 'trung': trung, 'canh_bao': canh_bao,
            'ghi_chu': QT.ghi_chu_to(to_moi, _to_theo_bo(phien, db.id)[1], _chu_thon(_loi()[0], db))}


@router.put('/thon')
def thon_luu(than: BangThon, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    """Lưu CẢ bảng thôn của xã `dia_ban` (config.save_villages trên vùng tạm: bỏ trùng, giữ thứ tự; thôn bỏ khỏi bảng thì xóa khỏi CSDL — hồ sơ
    quét và phiên OCR của thôn giữ nguyên) và, khi các dòng gửi 'ten_cu', "thon_doi" của Địa chỉ 2 cấp. Lỗi → 422, không ghi gì."""
    cfg = _loi()[0]
    db = _dia_ban(phien, than.dia_ban, khoa=True)
    _, ten, to_moi, loi, _, _, cu_moi, dc, doi = _kiem_thon(phien, than, db)
    moi_dc = None if doi is None else {**{k: dc[k] for k in ('xa_moi', 'tinh_moi', 'xa_cu') if k in dc}, 'thon_doi': doi}
    if moi_dc is not None:
        try:
            cfg.normalize_two_level_address(moi_dc)
        except ValueError as e:
            loi.append(f'Tên thôn cũ trong địa chỉ: {e}')
    if loi:
        raise _sai('; '.join(loi), 'dong', loi_dong=loi)
    with _vung_tam(phien, [db]) as (_, dd):
        d = dd[db.ma]
        ds = cfg.save_villages(ten, village_path=d['VILLAGE_PATH'], input_dossier=d['INPUT_DOSSIER'], sheet_map=to_moi, old_village=cu_moi)
        if moi_dc is not None:
            cfg.save_two_level_address(moi_dc, d['LOCALITY_PATH'])
        _ve_csdl(phien, ai, db, d)
    return {'thon': ds, 'dia_ban': db.ma}


# ------------------------------------------------------------------------------------------------------------ Tờ bản đồ
class DongTo(BaseModel):
    to: str = ''
    thon: list[str] = []


class BangTo(BaseModel):
    dong: list[DongTo] = []


def _bang_to(phien, db):
    QT = _loi()[1]
    thon = _thon(phien, db.id)
    return {'dong': QT.bang_to({t.ten: list(t.to_ban_do) for t in thon if t.to_ban_do}, _to_theo_bo(phien, db.id)[0], BD.quy_doi(db)),
            'thon': [t.ten for t in thon]}


@router.get('/to')
def to_bang(dia_ban: str = '', ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    return _bang_to(phien, _dia_ban(phien, dia_ban))


@router.put('/to')
def to_luu(than: BangTo, dia_ban: str = '', ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    """Lưu bảng tờ: ghi lại tờ của MỌI thôn theo bảng gửi lên (tờ không có trong bảng → không còn gán cho thôn nào); danh sách thôn và thôn
    cũ giữ nguyên. Thôn lạ, số tờ sai → 422, không ghi gì. → bảng mới."""
    cfg, QT, _ = _loi()
    db = _dia_ban(phien, dia_ban, khoa=True)
    ds_thon = [t.ten for t in _thon(phien, db.id)]
    t = _chu_thon(cfg, db)
    if not ds_thon:
        raise _sai(f'Địa bàn chưa có {t} nào — khai danh sách {t} ở mục Thôn / TDP rồi mới gán tờ.', 'dong')
    moi, loi = QT.to_thon_tu_bang([(d.to, d.thon) for d in than.dong if (d.to or '').strip()], ds_thon, t)
    if loi:
        raise _sai('; '.join(loi), 'dong', loi_dong=loi)
    with _vung_tam(phien, [db]) as (_, dd):
        d = dd[db.ma]
        cfg.save_villages(ds_thon, village_path=d['VILLAGE_PATH'], input_dossier=d['INPUT_DOSSIER'], sheet_map=moi)
        _ve_csdl(phien, ai, db, d)
    phien.expire_all()
    return _bang_to(phien, db)


# ------------------------------------------------------------------------------------------------------------ quy đổi tờ
class QuyDoiTo(BaseModel):
    bang: dict | None = None


class ThuQuyDoi(BaseModel):
    bang: dict | None = None
    to: str = ''
    xa_cu: str = ''


def _quy_doi(phien, db):
    cfg = _loi()[0]
    co = isinstance((db.cau_hinh or {}).get('quy_doi_to'), dict)
    return {'bang': BD.quy_doi(db) or {}, 'nguon': 'file' if co else 'code' if db.ma in cfg.SHEET_CONVERSION else '', 'thon': [t.ten for t in _thon(phien, db.id)]}


@router.get('/quy-doi-to')
def quy_doi_to(dia_ban: str = '', ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    return _quy_doi(phien, _dia_ban(phien, dia_ban))


@router.put('/quy-doi-to')
def luu_quy_doi_to(than: QuyDoiTo, dia_ban: str = '', ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    """Lưu bảng (config.save_sheet_conversion trên vùng tạm); bang null = bỏ khai báo của địa bàn (về bảng có sẵn trong chương trình nếu có)."""
    cfg = _loi()[0]
    db = _dia_ban(phien, dia_ban, khoa=True)
    with _vung_tam(phien, [db]) as (_, dd):
        try:
            cfg.save_sheet_conversion(than.bang, dd[db.ma]['LOCALITY_PATH'])
        except ValueError as e:
            raise _sai(str(e), 'bang') from None
        _ve_csdl(phien, ai, db, dd[db.ma])
    phien.expire_all()
    return _quy_doi(phien, db)


@router.post('/quy-doi-to/thu')
def thu_quy_doi_to(than: ThuQuyDoi, dia_ban: str = '', ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    """Tính thử bằng đúng hàm của Bước 4 (validate.to_thua_bddc): không gửi `bang` thì theo bảng đang có hiệu lực của địa bàn."""
    cfg = _loi()[0]
    from ocr import validate
    db = _dia_ban(phien, dia_ban)
    try:
        bang = (BD.quy_doi(db) or {}) if than.bang is None else (cfg.normalize_sheet_conversion(than.bang) or {})
    except ValueError as e:
        raise _sai(str(e), 'bang') from None
    to = (than.to or '').strip()
    if not to.isdigit():
        raise _sai('Gõ số tờ ghi trên GCN (chỉ chữ số).', 'to')
    xa = cfg.unit_name(than.xa_cu)
    v, _, ly_do = validate.to_thua_bddc(to, '', f'xã {xa}' if xa else '', bang)
    return {'to': v, 'ly_do': ly_do}


# ------------------------------------------------------------------------------------------------------------ VBDLIS
class SuaVbdlis(BaseModel):
    dia_ban: str = ''
    cau_hinh: dict = {}


@router.put('/vbdlis/cau-hinh')
def sua_vbdlis(than: SuaVbdlis, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    """Sửa cấu hình VBDLIS của một địa bàn (chỉ quản trị viên): ghi đè toàn bộ cột `dia_ban.cau_hinh_vbdlis` bằng khuôn
    `trung_tam/vbdlis_cau_hinh.py` (khóa lạ, mã xã sai, ngày kiểm sai → 422, không ghi gì); `phien_ban_cau_hinh` tự tăng 1;
    ghi nhật ký trước / sau (test_nhat_ky_du soát). Khóa dòng địa bàn (FOR UPDATE) như các lệnh ghi khác của file này."""
    db = _dia_ban(phien, than.dia_ban, khoa=True)
    try:
        moi = VBDLIS.CauHinhVbdlis.model_validate(than.cau_hinh or {})
    except ValidationError as e:
        loi = '; '.join(f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors())
        raise _sai(f'Cấu hình VBDLIS không đúng khuôn: {loi}', 'cau_hinh') from None
    if moi.ma_dvhc and db.ma_xa and moi.ma_dvhc != db.ma_xa:
        raise _sai(f"Mã ĐVHC trong cấu hình ({moi.ma_dvhc}) khác mã xã của địa bàn ({db.ma_xa}).", 'cau_hinh')
    cu = db.cau_hinh_vbdlis or {}
    moi.phien_ban_cau_hinh = (cu.get('phien_ban_cau_hinh') or 0) + 1
    truoc = nhat_ky.anh(db, ('cau_hinh_vbdlis',))
    db.cau_hinh_vbdlis = moi.model_dump()
    db.phien_ban = (db.phien_ban or 1) + 1
    nhat_ky.ghi(phien, ai, 'sua', 'dia_ban', db.id, truoc=truoc, sau=nhat_ky.anh(db, ('cau_hinh_vbdlis',)), dia_ban_id=db.id)
    return {'ok': True, 'dia_ban': db.ma, 'phien_ban_cau_hinh': moi.phien_ban_cau_hinh}
