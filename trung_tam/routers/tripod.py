"""Chế độ tripod trên máy chủ trung tâm (thay /api/tripod/… + /quan-tri/tripod… của máy chủ 8510): điện thoại Bá Nin Quét gắn trên giá
bật chế độ tripod, người ngồi máy tính bấm Chụp ở trang Tiếp nhận / Nhập đơn — điện thoại tự chụp và gửi ảnh vào đúng hồ sơ / đơn máy
tính đã chọn, không ai chạm điện thoại cho từng ảnh.

Mỗi (địa bàn, tài khoản) một điện thoại tripod: điện thoại và app máy tính đăng nhập CÙNG tài khoản (ghép bằng mã như đơn đang mở) — máy
tính của người khác không ra lệnh cho điện thoại của mình. Trạng thái ở bảng tripod (trung_tam/tripod.py), quy tắc của lớp Tripod trong
scripts/may_chu/tripod.py: long-poll, một lệnh một lúc, đích của ảnh nằm trong lệnh. Lượt chờ không giữ kết nối CSDL: mỗi KT.STEP_SECONDS giây hỏi
một câu ngắn ở nhóm SO_LUONG luồng riêng.

Điện thoại (quyền sửa ở địa bàn):
POST /api/v1/dia-ban/{id}/tripod/bat         {rong?, cao?, kieu?: anh | khung} → {ok, thay: tên máy tripod bị thay | ''}
POST /api/v1/dia-ban/{id}/tripod/tat
GET  /api/v1/dia-ban/{id}/tripod/lenh        long-poll ≤ 25 s → {lenh: {id, kieu: ho_so | don, nhan} | null}; điện thoại khác vừa bật → 409;
                                             chưa có máy tripod (CSDL vừa dựng lại) → nhận điện thoại đang hỏi làm máy tripod
POST /api/v1/tripod/lenh/{lenh_id}/anh        multipart anh (+ kieu: anh | khung) → {ok, nhan, anh_goc}; lệnh hết hạn → 409
POST /api/v1/tripod/lenh/{lenh_id}/loi        {loi} — điện thoại không chụp được, báo ngay cho máy tính đang chờ
Máy tính:
GET  /api/v1/dia-ban/{id}/tripod             → {ready, thiet_bi, anh, dang_chup}
POST /api/v1/dia-ban/{id}/tripod/chup        {kieu: ho_so, ho_so_id, loai: GCN | GT, thay?} | {kieu: don, don_mo_id, loai: truoc | sau}
                                             → chờ ảnh về ≤ 30 s: {anh_goc, thiet_bi, trang + ho_so | don}; chưa có điện thoại tripod / đang
                                             chụp ảnh trước → 409; điện thoại không trả lời → 504; điện thoại / ảnh lỗi → 502.
Nhật ký (27/11/2026, đối tượng `tripod`): Bật, Tắt, Ra lệnh chụp, Báo lỗi; ảnh về ghi ở hồ sơ / đơn đang mở như ảnh điện thoại gửi.
Lượt hỏi lệnh (GET …/tripod/lenh, mỗi 25 giây) không ghi."""

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.requests import Request

from trung_tam import mo_hinh as M
from trung_tam import nhat_ky as NK
from trung_tam import tai_len as TL
from trung_tam import tiep_nhan as TN
from trung_tam import tripod as KT
from trung_tam import viec as VIEC
from trung_tam.csdl import PHIEN, nha
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.routers import don_mo as DM
from trung_tam.routers.tiep_nhan import MAX_IMAGE_BYTES, _file_store, _record_json, _schedule_cover_read, _schedule_id_card
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
TP = KT.TP
DOI_TUONG = 'tripod'
NGHE_NGAT_GIAY = 1.0            # bao lâu kiểm điện thoại còn nối một lần
SO_LUONG = 2
_LUONG = ThreadPoolExecutor(SO_LUONG, thread_name_prefix='tripod')


async def _o_luong(nha_may, ham, *doi_so):
    """Một câu ngắn trong giao dịch riêng, ở nhóm luồng của tripod."""
    def lam():
        with nha_may.begin() as phien:
            return ham(phien, *doi_so)
    return await asyncio.get_running_loop().run_in_executor(_LUONG, lam)


def _lenh(phien, lenh_id, tb_id):
    """Lệnh đang mở của điện thoại này — không còn → 409."""
    try:
        return KT.command_of(phien, lenh_id, tb_id)
    except TP.HetHan as e:
        raise LoiApi(409, 'het_han', str(e)) from None


def _dia_ban(phien, ai, id_):
    if phien.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, 'sua')


# ------------------------------------------------------------------------------------------------------------ điện thoại
class BatVao(BaseModel):
    rong: int | None = None
    cao: int | None = None
    kieu: str | None = None


class LoiVao(BaseModel):
    loi: str = ''


def _tb(ai):
    return {'id': ai.thiet_bi.id, 'ten': ai.thiet_bi.ten or ''}


@router.post('/dia-ban/{id_}/tripod/bat')
def bat(id_: int, vao: BatVao, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _dia_ban(phien, ai, id_)
    thay = KT.bat(phien, id_, ai.nguoi.id, _tb(ai), vao.model_dump())
    NK.ghi(phien, ai, 'bat', DOI_TUONG, sau={'dien_thoai': ai.thiet_bi.ten or '', **({'thay': thay} if thay else {})}, dia_ban_id=id_)
    return {'ok': True, 'thay': thay}


@router.post('/dia-ban/{id_}/tripod/tat')
def tat(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _dia_ban(phien, ai, id_)
    KT.tat(phien, id_, ai.nguoi.id, ai.thiet_bi.id)
    NK.ghi(phien, ai, 'tat', DOI_TUONG, sau={'dien_thoai': ai.thiet_bi.ten or ''}, dia_ban_id=id_)
    return {'ok': True}


def _vao_cho(phien, ai, id_):
    _dia_ban(phien, ai, id_)
    # chưa có máy tripod nào của tài khoản này (CSDL vừa dựng lại): điện thoại vẫn đang chờ lệnh thì nhận lại làm máy tripod (cỡ ảnh không
    # còn), không báo "điện thoại khác vừa bật" rồi đuổi ra (19/11/2026 thử trên S22). Máy tự Tắt thì vòng hỏi lệnh của nó đã dừng, không
    # gọi lại tuyến này.
    KT.vao_cho(phien, id_, ai.nguoi.id, _tb(ai))
    nha(phien)


@router.get('/dia-ban/{id_}/tripod/lenh')
async def lenh(id_: int, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    cua = (id_, ai.nguoi.id, ai.thiet_bi.id)
    await run_in_threadpool(_vao_cho, phien, ai, id_)
    nha_may = request.app.state.nha_may_phien
    luc = time.monotonic()
    han, nhip, nghe = luc + TP.COMMAND_WAIT_SECONDS, luc + KT.HEARTBEAT_SECONDS, luc + NGHE_NGAT_GIAY
    while True:
        la, l = await _o_luong(nha_may, KT.hoi, *cua)
        luc = time.monotonic()
        if not la or l or luc >= han:
            break
        if luc >= nhip:
            await _o_luong(nha_may, KT.nhip, *cua)
            nhip = luc + KT.HEARTBEAT_SECONDS
        if luc >= nghe:
            if await request.is_disconnected():
                break
            nghe = luc + NGHE_NGAT_GIAY
        await asyncio.sleep(KT.STEP_SECONDS)
    await _o_luong(nha_may, KT.nhip, *cua)
    if not la:
        raise LoiApi(409, 'bi_thay', TP.SENTENCE_PASSIVE_REPLACE)
    return {'lenh': l}


class _AnhVao(TL.Form):
    anh: UploadFile
    kieu: str = 'khung'


@router.post('/tripod/lenh/{lenh_id}/anh')
async def anh(lenh_id: str, request: Request, bg: BackgroundTasks, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Ảnh của một lệnh chụp: ghi vào ĐÍCH ghi trong lệnh (hồ sơ + loại + trang cần thay, hoặc đơn đang mở + mặt thẻ) — không theo gì
    điện thoại gửi. Máy tính đang chờ được báo SAU khi ghi xong vào CSDL (BackgroundTasks), để nó tải lại thấy ngay trang mới. Lệnh
    không phải của điện thoại này / hết hạn → 409 TRƯỚC khi nhận ảnh (BM-11, trung_tam/tai_len)."""
    await run_in_threadpool(_lenh, phien, lenh_id, ai.thiet_bi.id)
    await run_in_threadpool(nha, phien)                     # ảnh tới 25 MB từ điện thoại: không giữ kết nối CSDL trong lúc nhận
    async with TL.nhan(request, _AnhVao) as vao:
        return await run_in_threadpool(_anh, phien, ai, request, bg, lenh_id, vao.anh, vao.kieu)


def _anh(phien, ai, request, bg, lenh_id, anh, kieu):
    # đọc lại lệnh SAU khi nhận xong ảnh: mạng chậm mà máy tính đã bỏ / lệnh hết hạn trong lúc đó → 409 het_han, không ghi theo lệnh cũ
    l = _lenh(phien, lenh_id, ai.thiet_bi.id)
    nha_may = request.app.state.nha_may_phien
    anh_mod = TN.loi()[2]
    try:
        kho = _file_store(request)
        du_lieu = anh.file.read(MAX_IMAGE_BYTES + 1)
        if len(du_lieu) > MAX_IMAGE_BYTES:
            raise LoiApi(413, 'qua_lon', 'Ảnh quá lớn (tối đa 25 MB).')
        kq = {'anh_goc': {**anh_mod.kich_thuoc(du_lieu), 'kieu': 'anh' if kieu == 'anh' else 'khung', 'kb': len(du_lieu) // 1024}}
        d = l['dich']
        if l['kieu'] == 'don':
            don = DM._require_open_form(phien, ai, d['don_mo_id'], lock=True)
            if not (du_lieu[:3] == b'\xff\xd8\xff' or du_lieu[:8] == b'\x89PNG\r\n\x1a\n'):
                raise LoiApi(415, 'anh_sai', 'Chỉ nhận ảnh JPEG hoặc PNG.', truong='anh')
            kq['don'] = DM.day_du(DM.receive_image(phien, kho, ai, don, d['loai'], du_lieu))
        else:
            h = TN.doc(phien, d['ho_so_id'], khoa=True)
            kiem_quyen(phien, ai, h.dia_ban_id, 'sua')
            t, da_co, doi_bia = TN.nhan_trang(phien, kho, ai, h, d['loai'], du_lieu, op=f'tripod-{lenh_id}', thay=d.get('thay'))
            kq['trang'], kq['rev'] = TN.ra_trang(t), h.phien_ban
            kq['ho_so'] = _record_json(phien, h, ai)
    except LoiApi as e:
        phien.rollback()
        KT.xong(nha_may, lenh_id, error=e.loi)
        raise
    if VIEC.nen_qua_hang():
        KT.xong_trong(phien, lenh_id, kq)          # cùng commit với ảnh: máy tính thấy xong là thấy trang mới, API chết sau commit không mất
    else:
        bg.add_task(KT.xong, nha_may, lenh_id, kq)
    if l['kieu'] != 'don' and d['loai'] == 'GT':
        _schedule_id_card(request, bg, h, t, phien)          # dò thẻ / làm rõ / xoay sau khi máy tính đã được báo
    if l['kieu'] != 'don' and doi_bia:
        # đọc mã bìa (RapidOCR, ~10 giây trên máy chủ ARM): một việc trong hàng việc, máy làm việc đọc sau — máy tính không chờ OCR
        # (19/11/2026 thử trên S22 khi còn đọc trong tiến trình API: điện thoại gửi ảnh 1,2 giây, máy tính chờ 13 giây)
        _schedule_cover_read(request, bg, phien, h)
    if l['kieu'] != 'don' and not da_co:
        # sau cùng: BackgroundTasks chạy lần lượt — so nhãn không làm trễ báo xong cho máy tính, dò GT, đọc bìa
        TN.hen_so_nhan(bg, nha_may, kho, t, du_lieu)
    return {'ok': True, 'nhan': l['nhan'], 'anh_goc': kq['anh_goc']}


@router.post('/tripod/lenh/{lenh_id}/loi')
def bao_loi(lenh_id: str, vao: LoiVao, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Bản Rust: rust/crates/may_chu/src/tuyen_ghi/tripod_loi.rs — đổi ở đây thì đổi ở đó."""
    l = _lenh(phien, lenh_id, ai.thiet_bi.id)
    cau = (vao.loi or '').strip()[:200] or 'không rõ lý do'
    db = phien.execute(select(KT.T.dia_ban_id).where(KT.T.lenh_id == lenh_id)).scalar()
    NK.ghi(phien, ai, 'loi', DOI_TUONG, sau={'chup': l.get('nhan'), 'loi': cau}, dia_ban_id=db)
    nha(phien)
    KT.xong(request.app.state.nha_may_phien, lenh_id, error='Điện thoại tripod không chụp được: ' + cau)
    return {'ok': True}


# ------------------------------------------------------------------------------------------------------------ máy tính
class ChupVao(BaseModel):
    kieu: Literal['ho_so', 'don'] = 'ho_so'
    ho_so_id: int | None = None
    don_mo_id: int | None = None
    loai: str
    thay: int | None = None


@router.get('/dia-ban/{id_}/tripod')
def tom_tat(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _dia_ban(phien, ai, id_)
    return KT.summary(phien, id_, ai.nguoi.id)


def _ra_lenh(phien, ai, id_, vao):
    """Kiểm hồ sơ / đơn rồi ra lệnh chụp (đã commit) → id lệnh."""
    _dia_ban(phien, ai, id_)
    if vao.kieu == 'don':
        if vao.loai not in ('truoc', 'sau'):
            raise LoiApi(422, DU_LIEU_SAI, 'Chế độ tripod chỉ chụp mặt trước hoặc mặt sau của thẻ.', truong='loai')
        if vao.don_mo_id is None:
            raise LoiApi(422, DU_LIEU_SAI, 'Thiếu đơn đang mở.', truong='don_mo_id')
        d = DM._require_open_form(phien, ai, vao.don_mo_id)
        DM._require_still_open(d)
        if d.dia_ban_id != id_:
            raise LoiApi(404, KHONG_CO, 'Không có đơn đang mở này.')
        dich, nhan = {'don_mo_id': d.id, 'loai': vao.loai}, f'CCCD mặt {"trước" if vao.loai == "truoc" else "sau"}'
    else:
        loai = vao.loai.upper()
        if loai not in M.LOAI_TRANG:
            raise LoiApi(422, DU_LIEU_SAI, 'Loại trang phải là GCN hoặc GT.', truong='loai')
        if vao.ho_so_id is None:
            raise LoiApi(422, DU_LIEU_SAI, 'Thiếu hồ sơ.', truong='ho_so_id')
        h = TN.doc(phien, vao.ho_so_id)
        if h.dia_ban_id != id_:
            raise LoiApi(404, KHONG_CO, 'Không có hồ sơ tiếp nhận này.')
        if h.trang_thai in TN.XONG:              # hồ sơ chưa chuyển nào cũng chụp tiếp được (bỏ bước Hoàn tất 20/11/2026)
            raise LoiApi(409, 'khong_dang_chup', f'Hồ sơ {TN.TEN_TRANG_THAI[h.trang_thai].lower()} — '
                                                 + ('bấm Thu hồi rồi chụp tiếp.' if h.trang_thai == 'da_chuyen' else 'chụp hồ sơ mới.'))
        cac = TN.cac_trang(phien, [h.id])[h.id]
        if vao.thay is not None:
            t = next((x for x in cac if x.id == vao.thay), None)
            if t is None:
                raise LoiApi(404, KHONG_CO, 'Trang cần chụp lại không còn trong hồ sơ — tải lại.')
            viec = f'chụp lại {t.loai} trang {t.stt}'
        else:
            viec = f'{loai} trang {sum(1 for x in cac if x.loai == loai) + 1}'
        dich, nhan = {'ho_so_id': h.id, 'loai': loai, 'thay': vao.thay}, f'{h.ma or "Hồ sơ chưa có mã"} · {viec}'
    try:
        lenh_id = KT.ra_lenh(phien, id_, ai.nguoi.id, vao.kieu, dich, nhan)
    except (TP.NotReady, TP.Capturing) as e:
        raise LoiApi(409, 'tripod_chua_san_sang' if isinstance(e, TP.NotReady) else 'dang_chup', str(e)) from None
    NK.ghi(phien, ai, 'ra_lenh_chup', DOI_TUONG, sau={'chup': nhan}, dia_ban_id=id_)
    nha(phien)
    return lenh_id


@router.post('/dia-ban/{id_}/tripod/chup')
async def chup(id_: int, vao: ChupVao, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    nguoi_id, nha_may = ai.nguoi.id, request.app.state.nha_may_phien
    lenh_id = await run_in_threadpool(_ra_lenh, phien, ai, id_, vao)
    han = time.monotonic() + TP.IMAGE_WAIT_SECONDS
    try:
        while True:
            xong, ket_qua, loi, ten = await _o_luong(nha_may, KT.ket_qua, id_, nguoi_id, lenh_id)
            if xong:
                break
            if time.monotonic() >= han:
                raise LoiApi(504, 'khong_tra_loi', TP.SENTENCE_NO_CHECK_ERROR)
            await asyncio.sleep(KT.STEP_SECONDS)
    finally:
        await _o_luong(nha_may, KT.bo, lenh_id)
    if loi:
        raise LoiApi(502, 'loi_tripod', loi)
    return {**ket_qua, 'thiet_bi': ten}
