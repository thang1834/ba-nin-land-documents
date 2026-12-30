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
from trung_tam.routers.ra_soat import DOI_TUONG, _du_lieu_su_kien, _ghi_thay_doi
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
CO_BANG_TOI_DA = 30 * 1024 * 1024
SO_BANG_TOI_DA = 30
HAN_NAP = timedelta(days=2)            # lần nạp bỏ dở quá hạn này bị dọn ở lần nạp sau
HAN_VE_GIAY = 12 * 3600                # vé tải ZIP: dùng được nhiều lần (tải tiếp sau khi đứt mạng) tới hết hạn sau ngần này giây
LOAI_VE = 'zip_chia'
CAU_HET_HAN = 'Lần nạp bảng này không còn — nạp lại các bảng trả về.'
CAU_VE_HET_HAN = 'Liên kết tải này đã hết hạn (dùng được 12 giờ) — mở lại trang, bấm Tải ZIP để lấy liên kết mới.'
CAU_VE_TU_CHOI = 'Liên kết tải này không còn dùng được (tài khoản bị khóa hoặc không còn quyền sửa) — bấm Tải ZIP lại.'
CHUA_SO_SANH = 'chua_so_sanh'
CAU_CHUA_SO = 'Kết quả so sánh không còn — bấm So sánh lại rồi ghi.'
CAU_NGUOI_KHAC = 'vừa được người khác sửa trên máy chủ — giữ giá trị của họ'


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


def _po(phien, ai, id_, can):
    po = phien.get(M.PhienOcr, id_)
    if po is None:
        raise LoiApi(404, KHONG_CO, 'Không có phiên OCR này.')
    kiem_quyen(phien, ai, po.dia_ban_id, can)
    return po


def _bang(phien, po, bang):
    cac = [b['ten'] for b in RS.cac_bang(phien, [po.id]).get(po.id, [])]
    if not cac:
        raise LoiApi(404, 'chua_co_bang', 'Phiên này chưa có bảng rà soát trên máy chủ.')
    ten = bang or cac[0]
    if ten not in cac:
        raise LoiApi(404, KHONG_CO, 'Phiên này không có bảng rà soát tên đó.')
    return ten


def _kho(request):
    kho = request.app.state.kho_tep
    if kho is None:
        raise LoiApi(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp nên chưa chia / gộp bảng được — báo quản trị viên.')
    return kho


_NGAY, _LUC, _TAP = '__ngay', '__luc', '__tap'


def _goi(v):
    """Kết quả so → JSON giữ đúng kiểu từng giá trị (ngày, ngày giờ, tập): lúc ghi so lại với giá trị trong CSDL, lệch kiểu là coi như
    người khác vừa sửa."""
    if isinstance(v, dict):
        return {k: _goi(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_goi(x) for x in v]
    if isinstance(v, (set, frozenset)):
        return {_TAP: sorted(v)}
    if isinstance(v, datetime):
        return {_LUC: v.isoformat()}
    if isinstance(v, date):
        return {_NGAY: v.isoformat()}
    return v


def _mo_goi(v):
    if isinstance(v, list):
        return [_mo_goi(x) for x in v]
    if isinstance(v, dict):
        if len(v) == 1:
            (k, x), = v.items()
            if k in (_NGAY, _LUC, _TAP):
                return {_NGAY: date.fromisoformat, _LUC: datetime.fromisoformat, _TAP: set}[k](x)
        return {k: _mo_goi(x) for k, x in v.items()}
    return v


def _lay_ket_qua_so(phien, token):
    """Kết quả so của lần nạp, lấy ra khỏi bảng (giao dịch hỏng thì trả lại; hai lệnh ghi cùng lúc chỉ một lệnh có) → None khi không còn."""
    kq = phien.execute(delete(M.GopKetQuaSo).where(M.GopKetQuaSo.token == token).returning(M.GopKetQuaSo.kq)
                       .execution_options(synchronize_session=False)).scalar()
    return _mo_goi(kq) if kq is not None else None


def _lan_nap(phien, ai, po, token, bat_buoc=True):
    """Lần nạp `token` của người này trên phiên này, đọc từ CSDL → {'token', 'bang', 'ban': [bảng đã nạp]}; không có → 409 (bat_buoc) hoặc
    None."""
    ds = phien.execute(select(M.GopNapBang).where(M.GopNapBang.token == str(token), M.GopNapBang.nguoi_dung_id == ai.nguoi.id,
                                                  M.GopNapBang.phien_ocr_id == po.id).order_by(M.GopNapBang.thu_tu, M.GopNapBang.id)).scalars().all()
    if not ds:
        if bat_buoc:
            raise LoiApi(409, DU_LIEU_DOI, CAU_HET_HAN)
        return None
    ban = [{'ten_tep': b.ten_tep, 'rows': [RS.dong_tu_json(d) for d in b.dong], 'nguoi': b.thong_tin.get('nguoi') or '',
            'chia': b.thong_tin.get('chia'), 'ma': set(b.thong_tin['ma']) if b.thong_tin.get('ma') is not None else None,
            'da_gop': b.thong_tin.get('da_gop') or ''} for b in ds]
    return {'token': ds[0].token, 'bang': ds[0].bang, 'ban': ban}


# ------------------------------------------------------------------------------------------------------------ chia
@router.get('/phien-ocr/{id_}/chia-gop')
def tong_quan(id_: int, request: Request, bang: str = '', ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    po = _po(phien, ai, id_, 'xem')
    ten = _bang(phien, po, bang)
    cg, _, _ = CG.loi()
    dong = [RS.dong_tu_ban_ghi(b) for b in RS.doc_bang(phien, po.id, ten)]
    return {'phien': po.ma, 'bang': ten, 'ho_so': cg.table_records(dong),
            'lan_chia': [cg.split_json(c) for c in CG.cac_lan_chia(phien, _kho(request), po)]}


@router.post('/phien-ocr/{id_}/chia-gop/chia')
def chia(id_: int, vao: ChiaVao, request: Request, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    po = _po(phien, ai, id_, 'sua')
    kho = _kho(request)
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    ten = _bang(phien, po, vao.bang)
    may_tho.chan_khi_ep_chay_lai(phien, po, ten)
    cg, _, _ = CG.loi()
    try:
        kq = CG.chia(phien, kho, ai, po, ten, [(g.ten, [_nfc(m) for m in g.ma]) for g in vao.giao])
    except ValueError as e:
        raise LoiApi(422, DU_LIEU_SAI, str(e), truong='giao') from None
    nhat_ky.ghi(phien, ai, 'chia', 'ra_soat_bang', po.id, dia_ban_id=po.dia_ban_id,
                sau={'phien': po.ma, 'bang': ten, 'lan_chia': kq['id'], 'phan': [{'ten': n['ten'], 'so_ho_so': len(n['ma'])} for n in kq['nguoi']]})
    thieu = sorted({m for n in kq['nguoi'] for m in n['thieu_ho_so']})
    return dong_bo.tra_loi(phien, lap, 201, {
        'lan_chia': cg.split_json(kq),
        'cau': f'Đã chia phiên {po.ma} thành {len(kq["nguoi"])} phần — bấm Tải ZIP ở từng phần để lấy file gửi đi.',
        'canh_bao': [f'Máy chủ chưa có hồ sơ của {cg.summarize_list(thieu)} — file ZIP vẫn có bảng nhưng thiếu ảnh các hồ sơ đó.'] if thieu else []})


def _phan_cua_lan_chia(phien, kho, po, ma_chia, phan):
    lan = next((c for c in CG.cac_lan_chia(phien, kho, po) if c['id'] == ma_chia), None)
    ng = next((n for n in (lan or {}).get('nguoi', []) if n.get('ten') == _nfc(phan)), None)
    if lan is None or ng is None or not lan.get('_goc'):
        raise LoiApi(404, KHONG_CO, 'Phần này của lần chia không còn — chia lại.')
    return lan, ng


def _ghi_tai(phien, ai_id, po, lan, ng, goi, thieu, ip, tu_byte=0):
    """Một dòng nhật ký cho một lượt tải (ai, IP nào tải phần nào) — lượt có đăng nhập luôn ghi; lượt bằng vé thì như gói hồ sơ báo cáo
    (VT.luot_moi: từ byte 0, hoặc IP chưa có dòng nào cho phần này trong hạn vé)."""
    phien.add(M.NhatKy(nguoi_dung_id=ai_id, hanh_dong='tai_zip', doi_tuong='ra_soat_bang', doi_tuong_id=str(po.id), dia_ban_id=po.dia_ban_id,
                       sau={'phien': po.ma, 'lan_chia': lan['id'], 'phan': ng['ten'], 'so_tep': goi.so_tep, 'thieu_tep': thieu[:50],
                            'tu_byte': tu_byte, 'ip': ip}))


def _goi_zip(phien, kho, po, lan, ng):
    muc, thieu = CG.ke_hoach_zip(phien, kho, po, phien.get(M.DiaBan, po.dia_ban_id), lan, ng['ten'])
    return GZ.GoiZip(muc, CG._bay_gio(), kho), thieu


@router.get('/phien-ocr/{id_}/chia-gop/{ma_chia}/zip')
def tai_zip(id_: int, ma_chia: str, phan: str, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    po = _po(phien, ai, id_, 'sua')                         # ZIP mang cả PDF hồ sơ ra khỏi máy chủ: cần quyền sửa như lúc chia
    kho = _kho(request)
    lan, ng = _phan_cua_lan_chia(phien, kho, po, ma_chia, phan)
    goi, thieu = _goi_zip(phien, kho, po, lan, ng)
    _ghi_tai(phien, ai.nguoi.id, po, lan, ng, goi, thieu, bao_mat.ip_that(request.scope))
    # phiên CSDL của yêu cầu đóng (và commit dòng nhật ký) ngay khi hàm này trả về; luồng phát sau đó chỉ đọc kho tệp
    return GZ.tra_loi(goi, None, ng.get('zip') or f'{po.ma}.zip', tai_tiep=False)


@router.post('/phien-ocr/{id_}/chia-gop/{ma_chia}/ve-tai')
def cap_ve_tai(id_: int, ma_chia: str, vao: VeTaiVao, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Bảng trong ZIP dựng lại mỗi lần (giờ trong file xlsx đổi theo lần dựng): gói dựng một lần ở đây và giữ trong vé, để lần tải tiếp ra
    đúng từng byte của lần tải đầu."""
    po = _po(phien, ai, id_, 'sua')
    kho = _kho(request)
    lan, ng = _phan_cua_lan_chia(phien, kho, po, ma_chia, vao.phan)
    goi, thieu = _goi_zip(phien, kho, po, lan, ng)
    ve = VT.cap(phien, LOAI_VE, {'nguoi_id': ai.nguoi.id, 'phien_ocr_id': po.id, 'ma_chia': ma_chia, 'phan': ng['ten'], 'goi': goi.ra_json(),
                                 'thieu': thieu[:50]}, HAN_VE_GIAY)
    return {'duong': f'/api/v1/tai-zip-chia/{ve}', 'ten': ng.get('zip') or f'{po.ma}.zip', 'co': goi.co, 'het_han_giay': HAN_VE_GIAY}


@router.get('/tai-zip-chia/{ve}')
def tai_zip_bang_ve(ve: str, request: Request, phien: Session = PHIEN):
    """Không có header đăng nhập (trình duyệt mở liên kết này để tải thẳng xuống đĩa): vé cấp cho đúng người có quyền sửa, dùng được nhiều
    lần trong 12 giờ (tải tiếp sau khi đứt mạng gọi lại đúng liên kết này kèm Range), không đoán được (256 bit). Quyền kiểm lại MỖI lần
    dùng vé — vừa bị thu quyền / bị khóa thì vé cũng hết dùng."""
    v = VT.doc(phien, ve, LOAI_VE)
    if v is None:
        raise LoiApi(404, KHONG_CO, CAU_VE_HET_HAN)
    po, nd = phien.get(M.PhienOcr, v['phien_ocr_id']), phien.get(M.NguoiDung, v['nguoi_id'])
    if po is None or nd is None or nd.khoa or not _con_quyen_sua(phien, nd, po.dia_ban_id):
        raise LoiApi(404, KHONG_CO, CAU_VE_TU_CHOI)
    kho = _kho(request)
    lan, ng = _phan_cua_lan_chia(phien, kho, po, v['ma_chia'], v['phan'])
    goi = GZ.GoiZip.tu_json(v['goi'], kho)
    khoang, ip = GZ.chon_khoang(request.headers, goi), bao_mat.ip_that(request.scope)
    if khoang is not None and VT.luot_moi(phien, khoang[0], ip, HAN_VE_GIAY, po.dia_ban_id, 'ra_soat_bang', str(po.id), nd.id,
                                          {'lan_chia': lan['id'], 'phan': ng['ten']}):
        _ghi_tai(phien, nd.id, po, lan, ng, goi, v.get('thieu') or [], ip, khoang[0])
    return GZ.tra_loi(goi, khoang, ng.get('zip') or f'{po.ma}.zip')


def _con_quyen_sua(phien, nd, dia_ban_id):
    if nd.vai == 'admin':
        return True
    return phien.execute(select(M.QuyenDiaBan.vai).where(M.QuyenDiaBan.nguoi_dung_id == nd.id, M.QuyenDiaBan.dia_ban_id == dia_ban_id)).scalar() == 'sua'


# ------------------------------------------------------------------------------------------------------------ gộp: nạp
def _nap_json(n, bo_qua, lan_chia):
    return {'token': n['token'], 'bo_qua': bo_qua,
            'ban': [{'ten_tep': b['ten_tep'], 'nguoi': b['nguoi'], 'so_dong': len(b['rows']), 'can_goc': b['chia'] is None, 'da_gop': b['da_gop']}
                    for b in n['ban']],
            'ung_vien': CG.ung_vien_goc(lan_chia) if any(b['chia'] is None for b in n['ban']) else []}


@router.put('/phien-ocr/{id_}/chia-gop/nap')
async def nap(id_: int, request: Request, bang: str = '', ten: str = '', token: str = '', ai: NguoiHienTai = DANG_NHAP,
              phien: Session = PHIEN):
    await run_in_threadpool(_po, phien, ai, id_, 'sua')
    _kho(request)
    ten_tep = _nfc(ten).replace('\\', '/').rsplit('/', 1)[-1][:200] or 'bang.xlsx'
    qua_lon = LoiApi(413, 'tep_qua_lon', f'Bảng lớn hơn {CO_BANG_TOI_DA // (1024 * 1024)} MB.')
    if int(request.headers.get('content-length') or 0) > CO_BANG_TOI_DA:
        raise qua_lon
    await run_in_threadpool(nha, phien)                     # bảng gửi chậm thì không giữ kết nối CSDL trong lúc nhận
    async with TL.than_tam(request, CO_BANG_TOI_DA, qua_lon, suffix='.xlsx') as (tam, _co, _sha):   # #1029: tệp tạm, _nap đọc từ đĩa
        return await run_in_threadpool(_nap, phien, ai, _kho(request), id_, bang, ten_tep, token, tam)


def _nap(phien, ai, kho, id_, bang, ten_tep, token, than):
    po = _po(phien, ai, id_, 'sua')
    ten_bang = _bang(phien, po, bang)
    cg, _, _ = CG.loi()
    if token:
        n = _lan_nap(phien, ai, po, token)
        if n['bang'] != ten_bang:
            raise LoiApi(409, DU_LIEU_DOI, CAU_HET_HAN)
    else:
        n = {'token': secrets.token_urlsafe(12), 'bang': ten_bang, 'ban': []}
    lan_chia = CG.cac_lan_chia(phien, kho, po)
    theo_id = {c['id']: c for c in lan_chia}
    bo_qua = []
    if len(n['ban']) >= SO_BANG_TOI_DA:
        raise LoiApi(422, DU_LIEU_SAI, f'Mỗi lần gộp tối đa {SO_BANG_TOI_DA} bảng — chọn ít hơn.', truong='tep')
    if not ten_tep.lower().endswith('.xlsx'):
        bo_qua.append({'ten': ten_tep, 'ly_do': 'không phải file .xlsx'})
    else:
        try:
            rows, dau = CG.doc_bang_tra_ve(than)
        except ValueError as e:
            rows, dau = None, None
            bo_qua.append({'ten': ten_tep, 'ly_do': str(e)})
        if rows is not None and dau and dau.get('phien') != po.ma:
            bo_qua.append({'ten': ten_tep, 'ly_do': f'bảng này chia từ phiên {dau.get("phien")}, không phải phiên {po.ma}'})
        elif rows is not None:
            lc = theo_id.get(dau['id']) if dau else None
            ng = next((x for x in lc['nguoi'] if x['ten'] == dau.get('nguoi')), None) if lc else None
            b = {'ten_tep': ten_tep, 'rows': rows, 'nguoi': (dau or {}).get('nguoi') or '',
                 'chia': dau['id'] if lc and lc.get('_goc') else None, 'ma': set(dau['ma']) if dau else None,
                 'da_gop': cg.display_time(ng['gop']) if ng and ng.get('gop') else ''}
            phien.execute(delete(M.GopNapBang).where(M.GopNapBang.tao_luc < func.now() - HAN_NAP))        # lần nạp bỏ dở đã quá hạn
            # kết quả so bỏ dở quá hạn, và kết quả so trước khi thêm bảng này (không còn đúng)
            phien.execute(delete(M.GopKetQuaSo).where((M.GopKetQuaSo.tao_luc < func.now() - HAN_NAP) | (M.GopKetQuaSo.token == n['token']))
                          .execution_options(synchronize_session=False))
            phien.add(M.GopNapBang(token=n['token'], nguoi_dung_id=ai.nguoi.id, phien_ocr_id=po.id, bang=ten_bang, thu_tu=len(n['ban']),
                                   ten_tep=ten_tep, dong=[RS.dong_ra_json(r) for r in rows],
                                   thong_tin={'nguoi': b['nguoi'], 'chia': b['chia'], 'ma': sorted(b['ma']) if b['ma'] is not None else None,
                                              'da_gop': b['da_gop']}))
            n['ban'].append(b)
    if not n['ban']:
        raise LoiApi(422, DU_LIEU_SAI, 'Không có bảng nào dùng được: ' + '; '.join(f'{b["ten"]} — {b["ly_do"]}' for b in bo_qua), truong='tep')
    return _nap_json(n, bo_qua, lan_chia)


# ------------------------------------------------------------------------------------------------------------ gộp: so sánh
@router.post('/phien-ocr/{id_}/chia-gop/so-sanh')
def so_sanh(id_: int, vao: SoSanhVao, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    po = _po(phien, ai, id_, 'sua')
    kho = _kho(request)
    n = _lan_nap(phien, ai, po, vao.token)
    cg, _, _ = CG.loi()
    _, chinh, _ = CG.dong_hien_tai(phien, po, n['bang'])
    goc_cua_lan = {c['id']: c['_goc'] for c in CG.cac_lan_chia(phien, kho, po) if c.get('_goc')}
    da_doc = {}

    def goc_cua(i, b):
        khoa = vao.goc.get(str(i), '')
        if not b['chia'] and khoa == cg.MAIN_SOURCE:              # bảng sửa trực tiếp: so thẳng với bảng chính (hai chiều)
            return chinh
        ma_chia = b['chia'] or (khoa[5:] if khoa.startswith('chia:') else '')
        sha256 = goc_cua_lan.get(ma_chia)
        if sha256 is None:
            raise LoiApi(422, DU_LIEU_SAI, f'Chưa chọn bản gốc cho bảng {b["ten_tep"]} — chọn bảng lúc chia, hoặc so thẳng với bảng chính.',
                         truong='goc')
        if sha256 not in da_doc:
            try:
                da_doc[sha256] = CG.doc_goc(kho, sha256)
            except (SystemExit, Exception):                       # noqa: BLE001 — tệp không còn trong kho / bảng hỏng
                raise LoiApi(422, 'loi_nghiep_vu', 'Không đọc được bảng lúc chia trên máy chủ — so thẳng với bảng chính, hoặc chia lại.') from None
        return da_doc[sha256]

    ban = [{'nhan': cg.table_label(b), 'rows': b['rows'], 'goc': goc_cua(i, b), 'ma': b['ma']} for i, b in enumerate(n['ban'])]
    for b in ban:
        b['hai_chieu'] = b['goc'] is chinh
    ss = cg.compare_tables(chinh, ban)
    can = {x['id'] for x in ss['xoa']}                      # dòng bảng chính lúc so: lệnh ghi chỉ cần của các dòng đề xuất xóa
    gia_tri = {'kq': _goi({'kq': ss, 'chinh': {r['_id']: r for r in chinh if r['_id'] in can}}), 'tao_luc': func.now()}
    phien.execute(pg_insert(M.GopKetQuaSo).values(token=n['token'], **gia_tri)
                  .on_conflict_do_update(index_elements=['token'], set_=gia_tri))
    return {'token': n['token'], 'phien': po.ma, 'bang': n['bang'], **cg.result_json(ss, ban, chinh)}


# ------------------------------------------------------------------------------------------------------------ gộp: ghi
def _ap_dung(phien, ai, po, bang, ss, chon):
    """Ghi kết quả gộp vào bảng chung, kiểm từng ô với giá trị đang có → {'o', 'dong', 'them', 'xoa', 'giu_cua_nguoi_khac',
    'co_trang_thai', 'canh_bao'}. Quy tắc chọn như cg.apply_merge của bản trên máy (ô: 'goc' | 'chinh' | 'b<i>'; xóa: 'xoa' | 'giu'; thêm:
    True | False)."""
    cg, review, _ = CG.loi()
    ra_soat, _ = RS.loi()
    kq, luc_so = ss['kq'], ss['chinh']
    ban_ghi, dong, theo_id = CG.dong_hien_tai(phien, po, bang, khoa=True)
    ds_xoa = [x for x in kq['xoa'] if (chon.get(x['khoa']) or x['chon']) == cg.DELETE]
    bo = {x['id'] for x in ds_xoa}
    canh_bao, giu, co_tt = [], 0, False
    # --- ô sửa: gom theo dòng, chỉ ô mà CSDL còn đúng giá trị lúc so
    thay = {}
    for it in kq['o']:
        c = chon.get(it['khoa']) or it['chon']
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
            canh_bao.append(f'Không sửa {it["id"]} · {cg.COLUMN_LABELS[it["cot"]]}: {CAU_NGUOI_KHAC} ("{cg.display_text(dang_co)}").')
            continue
        if it['cot'] == '_trang_thai' and v not in review.STATUSES:
            canh_bao.append(f'Không sửa {it["id"]} · {cg.COLUMN_LABELS[it["cot"]]}: "{cg.display_text(v)}" không phải trạng thái rà soát.')
            continue
        thay.setdefault(it['id'], {})[it['cot']] = v
        co_tt = co_tt or (it['cot'] == '_trang_thai' and v != review.STATUS_PENDING)
    so_o = 0
    for ma_dong, thay_doi in thay.items():
        bg = theo_id[ma_dong][0]
        bg = _ghi_thay_doi(phien, ai, bg, po, bg.phien_ban, thay_doi)
        dong_bo.phat(phien, 'sua', DOI_TUONG, bg.id, po.dia_ban_id, _du_lieu_su_kien(bg, RS.ra_dong(bg, RS.cung_ho_so(phien, bg))))
        so_o += len(thay_doi)
    # --- dòng thêm
    ma_dong_co = {}
    for b in ban_ghi:
        ma_dong_co.setdefault(b.ma_ho_so, []).append(b.ma_dong)
    so_them = 0
    for t in kq['them']:
        if chon.get(t['khoa'], True) is False:
            continue
        r = t['dong']
        tt = r['_trang_thai'] if r['_trang_thai'] in review.STATUSES else review.STATUS_PENDING
        ds_ma = ma_dong_co.setdefault(r['_ma_ho_so'], [])
        moi = M.RaSoatDong(phien_ocr_id=po.id, bang=bang, ma_ho_so=r['_ma_ho_so'], ma_dong=RS.ma_dong_tay(r['_ma_ho_so'], ds_ma),
                           trang_thai=tt, ghi_chu=_nfc(cg.cell_value(r, '_ghi_chu')), gia_tri=RS.gia_tri_tu_dong(r),
                           may={'_rel': RS.REL_THEM_TAY, **{k: r[k] for k in ('_file_gcn', '_file_gt') if r.get(k)}})
        phien.add(moi)
        phien.flush()
        phien.refresh(moi)
        ds_ma.append(moi.ma_dong)
        nhat_ky.ghi(phien, ai, 'them', DOI_TUONG, moi.id, sau=RS.anh(moi), dia_ban_id=po.dia_ban_id)
        dong_bo.phat(phien, 'them', DOI_TUONG, moi.id, po.dia_ban_id, _du_lieu_su_kien(moi, RS.ra_dong(moi, RS.cung_ho_so(phien, moi))))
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
            canh_bao.append(f'Không xóa dòng {x["id"]}: {CAU_NGUOI_KHAC}.')
            continue
        ly_do = ra_soat.ly_do_khong_xoa(list(con.values()), con[x['id']])
        if ly_do:
            canh_bao.append(f'Không xóa dòng {x["id"]}: {ly_do}')
            continue
        bg = dong_bo.xoa(phien, M.RaSoatDong, hien[0].id, hien[0].phien_ban, lambda b: RS.ra_dong(b, RS.cung_ho_so(phien, b)))
        nhat_ky.ghi(phien, ai, 'xoa', DOI_TUONG, bg.id, truoc=RS.anh(bg), dia_ban_id=po.dia_ban_id)
        dong_bo.phat(phien, 'xoa', DOI_TUONG, bg.id, po.dia_ban_id, _du_lieu_su_kien(bg))
        del con[x['id']]
        so_xoa += 1
    return {'o': so_o, 'dong': len(thay), 'them': so_them, 'xoa': so_xoa, 'giu_cua_nguoi_khac': giu, 'co_trang_thai': co_tt, 'canh_bao': canh_bao}


@router.post('/phien-ocr/{id_}/chia-gop/ghi')
def ghi(id_: int, vao: GhiVao, request: Request, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    po = _po(phien, ai, id_, 'sua')
    kho = _kho(request)
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    lich_su.dat(phien, nguon='gop')
    n = _lan_nap(phien, ai, po, vao.token)
    ss = _lay_ket_qua_so(phien, n['token'])
    if not ss:
        raise LoiApi(409, CHUA_SO_SANH, CAU_CHUA_SO)
    may_tho.chan_khi_ep_chay_lai(phien, po, n['bang'])
    cg, _, _ = CG.loi()
    thieu = cg.unresolved_choices(ss['kq'], vao.chon)
    if thieu:
        raise LoiApi(422, DU_LIEU_SAI, f'Còn {len(thieu)} chỗ xung đột chưa chọn — chọn hết rồi ghi.', truong='chon', thieu=thieu[:50])
    ten = n['bang']
    kq = _ap_dung(phien, ai, po, ten, ss, vao.chon)
    CG.danh_dau_da_gop(phien, kho, ai, po, {(b['chia'], b['nguoi']) for b in n['ban'] if b['chia']})
    tom_tat = {k: v for k, v in kq.items() if k != 'canh_bao'}
    nhat_ky.ghi(phien, ai, 'gop', 'ra_soat_bang', po.id, dia_ban_id=po.dia_ban_id,
                sau={'phien': po.ma, 'bang': ten, 'ban': [{'ten_tep': b['ten_tep'], 'nguoi': b['nguoi'], 'chia': b['chia']} for b in n['ban']],
                     'ket_qua': tom_tat, 'canh_bao': (kq['canh_bao'] + ss['kq']['canh_bao'])[:100]})
    da_hen = bool(kq['co_trang_thai']) and SN.hen(phien, ai, po, ten)
    phien.execute(delete(M.GopNapBang).where(M.GopNapBang.token == n['token']))
    phan = [f'sửa {kq["o"]} ô của {kq["dong"]} dòng'] if kq['o'] else []
    phan += [f'thêm {kq["them"]} dòng'] if kq['them'] else []
    phan += [f'xóa {kq["xoa"]} dòng'] if kq['xoa'] else []
    return dong_bo.tra_loi(phien, lap, 200, {
        'thong_bao': f'Đã gộp vào {ten}: ' + ', '.join(phan) + '.' if phan else 'Không có gì phải ghi — bảng chính đã đủ.',
        'ket_qua': tom_tat, 'canh_bao': kq['canh_bao'], 'so_nen': SN.cau(phien, po, ten), 'da_hen_so_nen': da_hen})
