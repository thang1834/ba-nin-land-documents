"""Sự kiện thay đổi cho app (Server-Sent Events).

GET /api/v1/su-kien?tu=<id>[&mot_lan=1]
    Luồng `text/event-stream`: mỗi sự kiện `id: <id>` / `event: <them|sua|xoa>` / `data: {"doi_tuong", "doi_tuong_id", "dia_ban_id",
    "du_lieu"}`. `tu` (hoặc header Last-Event-ID) = id cuối app đã nhận — kết nối lại không mất sự kiện; không gửi thì bắt đầu từ sự kiện
    mới nhất. Máy chủ đọc bảng su_kien mỗi giây, 15 giây không có gì thì gửi dòng `: ping` giữ kết nối. Mỗi vòng kiểm lại phiên đăng
    nhập và quyền: thiết bị bị thu hồi / phiên hết hạn / người bị khóa → gửi `event: het_phien` rồi đóng; bỏ quyền địa bàn → thôi nhận
    sự kiện địa bàn đó ngay. `mot_lan=1`: gửi phần còn thiếu rồi đóng (app bắt kịp sau khi mất mạng, test)."""

import asyncio
import json

from fastapi import APIRouter, Request
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse

from trung_tam import dong_bo, xac_thuc
from trung_tam.csdl import PHIEN
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai

router = APIRouter(prefix='/api/v1')
LO = 200                 # tối đa bao nhiêu sự kiện mỗi lần đọc
NHIP_GIAY = 1.0
PING_GIAY = 15.0


def _dong(sk):
    du = {'doi_tuong': sk.doi_tuong, 'doi_tuong_id': sk.doi_tuong_id, 'dia_ban_id': sk.dia_ban_id, 'du_lieu': sk.du_lieu}
    return f'id: {sk.id}\nevent: {sk.loai}\ndata: {json.dumps(du, ensure_ascii=False)}\n\n'


def _mot_vong(nha_may_phien, chuoi, con_tro):
    """Một lần đọc (đồng bộ, chạy trong nhóm luồng): None khi phiên hết hiệu lực / người bị khóa, không thì các sự kiện mới."""
    with nha_may_phien() as phien:
        dong = xac_thuc.tim_phien(phien, chuoi)
        if dong is None or dong[2].khoa:
            return None
        return dong_bo.doc_su_kien(phien, xac_thuc.NguoiHienTai(dong[2], dong[1], dong[0].id), con_tro, LO)


async def luong_su_kien(nha_may_phien, chuoi, tu, mot_lan, nhip=NHIP_GIAY, ping=PING_GIAY, ngu=asyncio.sleep):
    """Bộ sinh BẤT ĐỒNG BỘ các khối SSE: chỉ mượn một luồng của nhóm luồng trong lúc đọc CSDL (một phiên ngắn mỗi vòng), lúc chờ thì
    nhả — nhiều app cùng giữ kết nối không chiếm hết luồng của các yêu cầu khác (bộ sinh đồng bộ sẽ giữ một luồng suốt kết nối)."""
    con_tro, im = tu, 0.0
    while True:
        ds = await run_in_threadpool(_mot_vong, nha_may_phien, chuoi, con_tro)
        if ds is None:
            yield 'event: het_phien\ndata: {}\n\n'
            return
        for sk in ds:
            yield _dong(sk)
            con_tro = sk.id
        if len(ds) == LO:
            continue
        if mot_lan:
            return
        if ds:
            im = 0.0
        elif im >= ping:
            yield ': ping\n\n'
            im = 0.0
        await ngu(nhip)
        im += nhip


@router.get('/su-kien')
def su_kien(request: Request, tu: int | None = None, mot_lan: bool = False, ai: NguoiHienTai = DANG_NHAP,
            phien: Session = PHIEN):
    if tu is None and request.headers.get('Last-Event-ID', '').isdigit():
        tu = int(request.headers['Last-Event-ID'])
    if tu is None:
        tu = dong_bo.id_su_kien_moi_nhat(phien)
    return StreamingResponse(luong_su_kien(request.app.state.nha_may_phien, xac_thuc.chuoi_phien(request), tu, mot_lan),
                             media_type='text/event-stream', headers={'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})
