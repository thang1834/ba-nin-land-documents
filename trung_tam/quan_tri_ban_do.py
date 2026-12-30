"""Trang Quản trị → Bộ bản đồ trên máy chủ trung tâm (18/11/2026, người dùng chốt "làm theo đề xuất": app Windows / bản web làm được như
bản trên máy) — phần không dính FastAPI của routers/quan_tri_ban_do.py. Làm như /api/quan-tri-ban-do/… của máy chủ giao diện trên máy
(ui/api/routers/quan_tri_ban_do.py, core/ban_do.py) nhưng trên CSDL + cây tệp của địa bàn:

- bộ = bảng bo_ban_do (thay ban_do/bo_ban_do.json): Thêm (mã tự sinh từ tên bằng chính core.ban_do.ma_bo_tu_ten, bộ đầu tiên thành bộ
  chính), Sửa tên / màu / xã cũ, Đặt bộ chính, Bỏ;
- file .dgn = cây tệp `dau_vao/ban_do/<bộ>/` (đưa lên bằng PUT /ban-do/dgn của routers/tho.py), tờ đã đọc = to_ban_do; trạng thái từng
  file (Đã đọc / Chưa đọc / Cần đọc lại / Lỗi) và tờ không rõ nguồn tính bằng CHÍNH luật của máy (kho.to_ban_do.sort_dgn) từ nguồn ghi ở
  to_ban_do.goc — so sha256 .dgn lúc đọc với tệp đang có trên máy chủ;
- đọc = việc `doc_ban_do` ở máy thợ (MicroStation — may_tho.xep_doc_ban_do), không phải bộ chạy của máy; đang có việc đọc bản đồ chờ /
  đang chạy ở địa bàn → 423 cho mọi lệnh đổi bộ / đọc (như can_khong_doc của máy).

Khác máy: Bỏ bộ là cất MỀM — bộ không còn hiện (bo_ban_do.bo_luc), tờ giữ nguyên trong CSDL, .dgn (và JSON tờ máy thợ đẩy về) dời trong
cây tệp sang `dau_vao/ban_do/_cu_<giờ>/<bộ>/` (`ban_do/_cu_<giờ>/<bộ>/`) — không xóa gì; máy xóa thư mục tờ đã đọc. Không có bố cục phẳng
cũ (chuyện thư mục trên máy). Tờ đẩy lên từ máy quản trị trước 18/11/2026 chưa có nguồn (goc NULL): không tính cho file nào, không bị coi
là không rõ nguồn. Mọi lệnh ghi khóa theo địa bàn (khóa tư vấn trong giao dịch) và ghi nhật ký + sự kiện 'ban_do' (ban_do.bao_doi); bộ vừa thêm / sửa /
đặt chính / bỏ mang dấu bo_ban_do.sua_web_luc — lượt day_len của máy quản trị không xóa / không đè bộ đó (ban_do.ap_bo)."""

import re
from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath

from sqlalchemy import delete, func, select, text, update

from trung_tam import ban_do as BDT
from trung_tam import mo_hinh as M
from trung_tam import tep_dia_ban as TDB
from trung_tam import viec as V
from trung_tam.loi import DU_LIEU_DOI, DU_LIEU_SAI, LoiApi

GIO_VN = timezone(timedelta(hours=7))
RE_MAU = re.compile(r'^#[0-9a-fA-F]{6}$')
DGN = 'dau_vao/ban_do/'
TO = 'ban_do/'
CAU_DANG_DOC = 'Đang đọc bản đồ ở máy thợ — chờ xong (hoặc Hủy việc ở bảng Việc đọc bản đồ) rồi làm lại.'


def sai(truong, cau):
    return LoiApi(422, DU_LIEU_SAI, cau, truong=truong)


def khoa(phien, db_id):
    """Mọi thao tác đổi bộ / file / đọc trên một địa bàn lần lượt (như _khoa_bo của máy): Bỏ bộ chạy song song Đọc không làm bộ vừa bỏ
    sống lại."""
    phien.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'ban_do:bo:{db_id}'})


def viec_doc_dang_mo(phien, db_id):
    """Việc đọc bản đồ đang chờ / đang chạy của địa bàn (mới nhất trước)."""
    return phien.execute(select(M.Viec).where(M.Viec.dia_ban_id == db_id, M.Viec.loai == 'doc_ban_do', M.Viec.trang_thai.in_(V.DANG_MO))
                         .order_by(M.Viec.id.desc())).scalars().all()


def can_khong_doc(phien, db_id):
    if viec_doc_dang_mo(phien, db_id):
        raise LoiApi(423, 'dang_chay_viec', CAU_DANG_DOC)


def _cac_bo(phien, db_id, khoa_dong=False):
    cau = select(M.BoBanDo).where(M.BoBanDo.dia_ban_id == db_id, M.BoBanDo.bo_luc.is_(None)).order_by(M.BoBanDo.thu_tu, M.BoBanDo.id)
    return phien.execute(cau.with_for_update() if khoa_dong else cau).scalars().all()


def _bo(ds, ma):
    """Bộ đang dùng có mã `ma` (mã gửi từ trình duyệt đối chiếu danh sách trước khi ghép đường dẫn) — không có → 422."""
    ma = str(ma or '').strip()
    for b in ds:
        if b.ma == ma:
            return b
    raise sai('ma', 'Không có bộ này — tải lại trang.')


# ------------------------------------------------------------------------------------------------------------ file .dgn
def _kb(n):
    return f'{n / 1048576:.1f} MB' if n >= 1048576 else f'{n / 1024:.0f} KB'


def dgn_cua_bo(phien, db_id, ma):
    """{tên file: dòng cây tệp} — .dgn nằm thẳng trong dau_vao/ban_do/<bộ>/ (không tính thư mục con)."""
    goc = f'{DGN}{ma}/'
    return {d[len(goc):]: r for d, r in TDB.doc(phien, db_id, goc).items() if d.lower().endswith('.dgn') and '/' not in d[len(goc):]}


def so_dgn(phien, db):
    """Cột File .dgn của bảng bộ: {mã bộ: số file .dgn trên máy chủ}."""
    tep = TDB.doc(phien, db.id, DGN)
    out = {}
    for b in _cac_bo(phien, db.id):
        goc = f'{DGN}{b.ma}/'
        out[b.ma] = sum(1 for d in tep if d.startswith(goc) and d.lower().endswith('.dgn') and '/' not in d[len(goc):])
    return out


def ds_dgn(phien, db_id, b):
    """(file, tờ không rõ nguồn) của bộ như core.ban_do.danh_sach_dgn — luật trạng thái của máy (kho.to_ban_do.sort_dgn): sha256 của .dgn
    đang có trên máy chủ so với sha_nguon tờ ghi lúc đọc; tờ không ghi sha thì so giờ."""
    BDT.loi()
    from kho import to_ban_do as tb
    theo_nguon = {}
    for so_to, so_thua, goc in phien.execute(select(M.ToBanDo.so_to, M.ToBanDo.so_thua, M.ToBanDo.goc).where(M.ToBanDo.bo_id == b.id)):
        if goc is None:                       # tờ đẩy lên trước khi có cột nguồn: không biết .dgn nào
            continue
        theo_nguon.setdefault(goc.get('nguon') or '', []).append({'to': str(so_to), 'xuat_luc': goc.get('xuat_luc') or '',
                                                                  'loi': goc.get('loi') or '', 'so_thua': so_thua,
                                                                  'sha': goc.get('sha_nguon') or ''})
    files = []
    for ten, r in sorted(dgn_cua_bo(phien, db_id, b.ma).items(), key=lambda x: x[0].lower()):
        sua_luc = datetime.fromisoformat(r['sua_luc']).astimezone(GIO_VN).replace(tzinfo=None)
        files.append((ten, r['co'], sua_luc, r['sha256']))
    return tb.sort_dgn(files, theo_nguon)


def bang_file(phien, db, ma):
    """Như GET /api/quan-tri-ban-do/bo/file của máy: bảng file .dgn (cột đã định dạng), file cần đọc, tờ không rõ nguồn."""
    BDT.loi()
    from kho.to_ban_do import READABLE_EXTENSIONS
    b = _bo(_cac_bo(phien, db.id), ma)
    ds, khong_ro = ds_dgn(phien, db.id, b)
    dang = {}                                 # việc đọc đang mở của bộ: file của nó hiện "Đang đọc…" (dgn rỗng = mọi file)
    for v in viec_doc_dang_mo(phien, db.id):
        if (v.tham_so or {}).get('bo') == b.ma:
            dang = {'tat_ca': True} if not v.tham_so.get('dgn') else {**dang, **{PurePosixPath(d).name: True for d in v.tham_so['dgn']}}
            if dang.get('tat_ca'):
                break
    dong = [{'ten': f['ten'], 'trang_thai': 'Đang đọc…' if dang.get('tat_ca') or f['ten'] in dang else f['trang_thai'],
             'to': ', '.join(f['to']) if len(f['to']) <= 8 else f'{len(f["to"])} tờ: ' + ', '.join(f['to'][:6]) + ' …',
             'so_to': len(f['to']), 'thua': f['so_thua'] or None,
             'doc_luc': f['doc_luc'].replace('T', ' ')[:16] if f['doc_luc'] else '', 'dung_luong': _kb(f['kich_thuoc']),
             'sua_luc': f['sua_luc'].strftime('%Y-%m-%d %H:%M'), 'loi': '; '.join(f['loi'])} for f in ds]
    return {'ma': b.ma, 'ten': b.ten, 'file': dong, 'can_doc': [f['ten'] for f in ds if f['trang_thai'] in READABLE_EXTENSIONS],
            'khong_ro': [{'to': str(t['to']), 'nguon': t['nguon'] or '?'} for t in khong_ro], 'thu_muc': ''}


# ------------------------------------------------------------------------------------------------------------ bộ: thêm / sửa / chính / bỏ
def _kiem_mau(mau):
    if mau and not RE_MAU.match(mau):
        raise sai('mau', 'Màu phải dạng #rrggbb.')
    return mau


def _ten(cfg, ten, ds, tru=None):
    """Tên gọn (NFC, một khoảng trắng); không có chữ / số hoặc trùng tên bộ khác (so như config.normalize_tdp) → 422 — như máy."""
    ten = ' '.join(cfg.nfc(str(ten or '')).split())
    if not re.search(r'\w', ten):
        raise sai('ten', 'Tên bộ phải có ít nhất một chữ hoặc số')
    if any(b is not tru and cfg.normalize_tdp(b.ten) == cfg.normalize_tdp(ten) for b in ds):
        raise sai('ten', f'Đã có bộ tên "{ten}"')
    return ten


def _anh(b):
    return {'ma': b.ma, 'ten': b.ten, 'mau': b.mau, 'xa_cu': b.xa_cu, 'chinh': b.chinh}


def tao_bo(phien, ai, db, ten, mau=''):
    """＋ Thêm bộ: mã từ tên (core.ban_do.ma_bo_tu_ten — trùng mã bộ đang dùng thì _2, _3); bộ đầu tiên thành bộ chính. → mã."""
    BD, cfg, _ = BDT.loi()
    _kiem_mau(mau)
    khoa(phien, db.id)
    can_khong_doc(phien, db.id)
    ds = _cac_bo(phien, db.id, khoa_dong=True)
    ten = _ten(cfg, ten, ds)
    try:
        ma = BD.set_code_from_name(ten, {b.ma for b in ds})
    except ValueError as e:
        raise sai('ten', str(e)) from None
    b = M.BoBanDo(dia_ban_id=db.id, ma=ma, ten=ten, mau=mau or cfg.MAP_SET_COLORS[len(ds) % len(cfg.MAP_SET_COLORS)],
                  thu_tu=max([x.thu_tu for x in ds], default=-1) + 1, chinh=not any(x.chinh for x in ds), sua_web_luc=func.now())
    phien.add(b)
    phien.flush()
    BDT.bao_doi(phien, ai, db, 'them_bo', {'bo': _anh(b)})
    return ma


def sua_bo(phien, ai, db, ma, ten=None, mau=None, xa_cu=None):
    """Lưu tên / màu / xã cũ (None = giữ; xa_cu '' = không thuộc xã cũ nào; xã cũ phải có trong bảng quy đổi tờ của địa bàn)."""
    _, cfg, _ = BDT.loi()
    _kiem_mau(mau)
    if xa_cu:
        xa_cu = BDT.trong(cfg.nfc(xa_cu), [m['ten'] for m in (BDT.quy_doi(db) or {}).get('xa_cu', ())], 'xa_cu')
    khoa(phien, db.id)
    can_khong_doc(phien, db.id)
    ds = _cac_bo(phien, db.id, khoa_dong=True)
    b = _bo(ds, ma)
    truoc = _anh(b)
    if ten is not None:
        b.ten = _ten(cfg, ten, ds, tru=b)
    if mau:
        b.mau = mau
    if xa_cu is not None:
        b.xa_cu = cfg.nfc(xa_cu)
    if _anh(b) != truoc:
        b.sua_luc = b.sua_web_luc = func.now()
        phien.flush()
        BDT.bao_doi(phien, ai, db, 'sua_bo', {'truoc': truoc, 'bo': _anh(b)})
    return b.ma


def dat_bo_chinh(phien, ai, db, ma):
    khoa(phien, db.id)
    can_khong_doc(phien, db.id)
    ds = _cac_bo(phien, db.id, khoa_dong=True)
    b = _bo(ds, ma)
    if not b.chinh:
        cu = next((x.ma for x in ds if x.chinh), None)
        for x in ds:
            x.chinh = x is b
        b.sua_web_luc = func.now()            # lượt day_len sau giữ bộ chính đặt ở đây (ban_do.ap_bo)
        phien.flush()
        BDT.bao_doi(phien, ai, db, 'bo_chinh', {'truoc': cu, 'chinh': b.ma})
    return b.ma


def _doi_tien_to(phien, db_id, cu, moi):
    """Dời mọi file của cây tệp dưới `cu` sang `moi` (đổi đường dẫn — tệp trong kho giữ nguyên) → số file."""
    r = phien.execute(update(M.TepDiaBan).where(M.TepDiaBan.dia_ban_id == db_id, M.TepDiaBan.duong.startswith(cu, autoescape=True))
                      .values(duong=func.concat(moi, func.substr(M.TepDiaBan.duong, len(cu) + 1)), phien_ban=M.TepDiaBan.phien_ban + 1,
                              sua_luc=func.now()).execution_options(synchronize_session=False))
    return r.rowcount or 0


def bo_bo(phien, ai, db, ma):
    """Bỏ bộ — cất mềm: bộ không còn hiện (bo_luc), tờ giữ trong CSDL; .dgn dời sang dau_vao/ban_do/_cu_<giờ>/<bộ>/, JSON tờ máy thợ đẩy
    về sang ban_do/_cu_<giờ>/<bộ>/ (bộ mới cùng tên không kéo nhầm). Bộ chính khi còn bộ khác → 422 (đặt bộ khác làm bộ chính trước).
    → mã bộ chính sau khi bỏ."""
    khoa(phien, db.id)
    can_khong_doc(phien, db.id)
    ds = _cac_bo(phien, db.id, khoa_dong=True)
    b = _bo(ds, ma)
    if b.chinh and len(ds) > 1:
        raise sai('ma', 'Đang là bộ chính: chọn bộ khác làm bộ chính rồi mới bỏ.')
    cu = f'_cu_{datetime.now(GIO_VN):%Y%m%d_%H%M%S}'
    so_dgn = _doi_tien_to(phien, db.id, f'{DGN}{b.ma}/', f'{DGN}{cu}/{b.ma}/')
    so_json = _doi_tien_to(phien, db.id, f'{TO}{b.ma}/', f'{TO}{cu}/{b.ma}/')
    so_to = phien.execute(select(func.count()).select_from(M.ToBanDo).where(M.ToBanDo.bo_id == b.id)).scalar_one()
    b.bo_luc, b.chinh, b.sua_luc, b.sua_web_luc = func.now(), False, func.now(), func.now()
    phien.flush()
    BDT.bao_doi(phien, ai, db, 'bo_bo', {'bo': _anh(b), 'so_to': so_to, 'so_dgn': so_dgn, 'so_json': so_json, 'cat_vao': f'{DGN}{cu}/{b.ma}/'})
    return next((x.ma for x in ds if x is not b and x.chinh), None)


# ------------------------------------------------------------------------------------------------------------ đọc (việc ở máy thợ)
def _so_to(s):
    s = str(s or '').strip()
    if s and not (s.isdigit() and int(s) > 0):
        raise sai('so_to', 'Số tờ phải là số nguyên (ví dụ 85) hoặc để trống.')
    return s


def doc(phien, ai, db, ma, kieu, ten=(), so_to=''):
    """Đọc N file cần đọc / Đọc lại N file đã chọn [thành tờ N] / Đọc lại tất cả — như POST /api/quan-tri-ban-do/doc của máy, nhưng
    xếp việc `doc_ban_do` cho máy thợ (luôn đọc đè như --ghi-de --doc-lai của máy). Số tờ chỉ khi chọn đúng một file chưa đọc ra nhiều
    tờ. → (Viec, số tờ đã dùng)."""
    BDT.loi()
    from kho.to_ban_do import READABLE_EXTENSIONS

    from trung_tam import may_tho as MT
    so_to = _so_to(so_to)
    khoa(phien, db.id)
    can_khong_doc(phien, db.id)
    b = _bo(_cac_bo(phien, db.id), ma)
    ds, _ = ds_dgn(phien, db.id, b)
    if kieu == 'can_doc':
        chon, so_to = [f['ten'] for f in ds if f['trang_thai'] in READABLE_EXTENSIONS], ''
        if not chon:
            raise LoiApi(422, 'khong_co_file', 'Không có file nào cần đọc.')
    elif kieu == 'chon':
        if not ten:
            raise sai('ten', 'Chưa chọn file nào.')
        co = {f['ten']: f for f in ds}
        chon = list(dict.fromkeys(BDT.trong(t, co, 'ten', 'File này không còn trên máy chủ — tải lại trang.') for t in ten))
        if len(chon) != 1 or len(co[chon[0]]['to']) > 1:
            so_to = ''                        # nhiều file / file tổng nhiều tờ: không nhận số tờ (--to tắt tách khung tờ)
    elif kieu == 'tat_ca':
        chon, so_to = [], ''
        if not ds:
            raise LoiApi(422, 'khong_co_file', f'Bộ "{b.ten}" chưa có file .dgn nào.')
    else:
        raise sai('kieu', 'Kiểu đọc không hợp lệ.')
    v = MT.xep_doc_ban_do(phien, ai, db, b.ma, [f'{DGN}{b.ma}/{t}' for t in chon], ghi_de=True, so_to=so_to)
    return v, so_to


# ------------------------------------------------------------------------------------------------------------ tờ không rõ nguồn
def xoa_khong_ro(phien, ai, db, ma, da_thay):
    """Xóa hẳn tờ không rõ nguồn của bộ (tính lại lúc bấm; khác số trình duyệt thấy → 409, không xóa gì) — dòng to_ban_do + JSON tờ máy
    thợ đẩy về trong cây tệp (ban_do/<bộ>/<tờ>.json; tệp trong kho giữ). Không đụng .dgn. → [tờ đã xóa]."""
    khoa(phien, db.id)
    can_khong_doc(phien, db.id)
    b = _bo(_cac_bo(phien, db.id), ma)
    _, khong_ro = ds_dgn(phien, db.id, b)
    if len(khong_ro) != int(da_thay):
        raise LoiApi(409, DU_LIEU_DOI, f'Danh sách tờ không rõ nguồn vừa đổi: lúc bấm thấy {da_thay} tờ, giờ là {len(khong_ro)} tờ — '
                     'chưa xóa gì; xem lại danh sách rồi bấm Xóa hẳn lần nữa.', so_moi=len(khong_ro))
    to = [str(t['to']) for t in khong_ro]
    if to:
        phien.execute(delete(M.ToBanDo).where(M.ToBanDo.bo_id == b.id, M.ToBanDo.so_to.in_(to)))
        TDB.xoa(phien, db.id, [f'{TO}{b.ma}/{t}.json' for t in to] + [f'{TO}{b.ma}/raw/{t}.raw.json' for t in to])
        BDT.bao_doi(phien, ai, db, 'xoa_to_khong_ro', {'bo': b.ma, 'to': to})
    return to
