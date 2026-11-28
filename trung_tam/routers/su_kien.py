"""Sự kiện thay đổi cho app (Server-Sent Events).

GET /api/v1/su-kien?tu=<id>[&mot_lan=1]
    Luồng `text/event-stream`: mỗi sự kiện `id: <id>` / `event: <them|sua|xoa>` / `data: {"doi_tuong", "doi_tuong_id", "dia_ban_id",
    "du_lieu"}`. `tu` (hoặc header Last-Event-ID) = id cuối app đã nhận — kết nối lại không mất sự kiện; không gửi thì bắt đầu từ sự kiện
    mới nhất. 15 giây không gửi gì thì gửi dòng `: ping` giữ kết nối. Thiết bị bị thu hồi / phiên hết hạn / người bị khóa → gửi
    `event: het_phien` rồi đóng; quyền địa bàn đọc lại ở mỗi lần đọc sự kiện. `mot_lan=1`: gửi phần còn thiếu rồi đóng (app bắt kịp sau
    khi mất mạng, test).

Luồng đang mở không giữ kết nối CSDL, không hỏi CSDL riêng: MỘT luồng canh của tiến trình (Chuong) mỗi giây hỏi id sự kiện mới nhất và
những phiên đăng nhập nào còn dùng được, có gì mới mới đánh thức các luồng; luồng được đánh thức tự đọc phần của mình (_mot_vong — con trỏ
id, thứ tự commit và quyền như cũ). Mọi lần chạm CSDL của tuyến này (mở, đọc) là một hàm trọn vẹn — mượn kết nối, đọc, trả — chạy ở nhóm
SO_LUONG luồng riêng: bao nhiêu app mở cùng lúc cũng chỉ dùng chừng đó kết nối và không chiếm nhóm luồng chung. Trước 23/11/2026 lúc mở đi
qua phiên CSDL của yêu cầu, kết nối bị giữ qua nhiều lượt của nhóm luồng chung: 200 app mở cùng lúc (máy chủ vừa khởi động lại) thì mọi
luồng ngồi chờ kết nối, kết nối nằm ở yêu cầu đang chờ luồng — cả máy chủ đứng tới hết hạn 30 giây."""

import asyncio
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Request
from starlette.responses import StreamingResponse

from trung_tam import dong_bo, xac_thuc

LOG = logging.getLogger(__name__)
router = APIRouter(prefix='/api/v1')
LO = 200                 # tối đa bao nhiêu sự kiện mỗi lần đọc
NHIP_GIAY = 1.0
PING_GIAY = 15.0
SO_LUONG = 3
_LUONG = ThreadPoolExecutor(SO_LUONG, thread_name_prefix='su_kien')


def _dong(sk):
    du = {'doi_tuong': sk.doi_tuong, 'doi_tuong_id': sk.doi_tuong_id, 'dia_ban_id': sk.dia_ban_id, 'du_lieu': sk.du_lieu}
    return f'id: {sk.id}\nevent: {sk.loai}\ndata: {json.dumps(du, ensure_ascii=False)}\n\n'


async def _o_luong(ham, *doi_so):
    return await asyncio.get_running_loop().run_in_executor(_LUONG, ham, *doi_so)


def _mot_vong(nha_may_phien, chuoi, con_tro):
    """Một lần đọc (đồng bộ, chạy trong nhóm luồng): None khi phiên hết hiệu lực / người bị khóa, không thì các sự kiện mới."""
    with nha_may_phien() as phien:
        dong = xac_thuc.tim_phien(phien, chuoi)
        if dong is None or dong[2].khoa:
            return None
        return dong_bo.doc_su_kien(phien, xac_thuc.NguoiHienTai(dong[2], dong[1], dong[0].id), con_tro, LO)


# ------------------------------------------------------------------------------------------------------------ đánh thức
class _Nghe:
    """Một luồng đang mở: `co` được đặt khi có thể có gì để đọc."""

    def __init__(self, bam):
        self.bam, self._vong, self.co = bam, asyncio.get_running_loop(), asyncio.Event()

    def danh_thuc(self):
        try:
            self._vong.call_soon_threadsafe(self.co.set)
        except RuntimeError:                    # vòng sự kiện đã đóng (máy chủ đang dừng)
            pass


class Chuong:
    """Luồng canh chung của các luồng sự kiện trong một tiến trình; chỉ chạy khi có luồng đang mở."""

    def __init__(self, nha_may_phien):
        self._nha_may, self._khoa, self._nghe, self._luong = nha_may_phien, threading.Lock(), set(), None

    def vao(self, bam):
        nghe = _Nghe(bam)
        with self._khoa:
            self._nghe.add(nghe)
            if self._luong is None:
                self._luong = threading.Thread(target=self._chay, name='canh_su_kien', daemon=True)
                self._luong.start()
        return nghe

    def ra(self, nghe):
        with self._khoa:
            self._nghe.discard(nghe)

    def _hoi(self, cac_bam):
        with self._nha_may() as phien:
            return dong_bo.id_su_kien_moi_nhat(phien), xac_thuc.con_dung_duoc(phien, cac_bam)

    def _chay(self):
        moc = None                              # None: lượt đầu / vừa không hỏi được → đánh thức tất cả
        while True:
            with self._khoa:
                ds = list(self._nghe)
                if not ds:
                    self._luong = None
                    return
            try:
                moi, con = self._hoi({n.bam for n in ds})
                cu = set(ds)
                with self._khoa:                # luồng vào trong lúc hỏi: lần đọc đầu của nó có thể trước sự kiện câu hỏi vừa thấy
                    ds = list(self._nghe)
                for n in ds:
                    if moi != moc or n.bam not in con or n not in cu:
                        n.danh_thuc()
                moc = moi
            except Exception:                   # CSDL mất kết nối…: lượt sau hỏi lại, luồng canh không chết
                LOG.warning('Luồng canh sự kiện không hỏi được CSDL', exc_info=True)
                moc = None
            time.sleep(NHIP_GIAY)


async def luong_su_kien(nha_may_phien, chuong, chuoi, tu, mot_lan, ping=PING_GIAY):
    """Bộ sinh các khối SSE. Đăng ký với `chuong` TRƯỚC lần đọc đầu và xóa cờ TRƯỚC mỗi lần đọc: sự kiện commit sau lần đọc chắc chắn đặt lại
    cờ, không bao giờ ngủ quên."""
    con_tro, gio = tu, asyncio.get_running_loop().time
    nghe = None if mot_lan else chuong.vao(xac_thuc.bam(chuoi))
    try:
        han_ping = gio() + ping
        while True:
            if nghe is not None:
                nghe.co.clear()
            while True:
                ds = await _o_luong(_mot_vong, nha_may_phien, chuoi, con_tro)
                if ds is None:
                    yield 'event: het_phien\ndata: {}\n\n'
                    return
                for sk in ds:
                    yield _dong(sk)
                    con_tro, han_ping = sk.id, gio() + ping
                if len(ds) < LO:
                    break
            if nghe is None:
                return
            while not nghe.co.is_set():
                try:
                    await asyncio.wait_for(nghe.co.wait(), max(han_ping - gio(), 0))
                except TimeoutError:
                    yield ': ping\n\n'
                    han_ping = gio() + ping
            if gio() >= han_ping:               # cứ bị đánh thức mà không có gì của mình: vẫn giữ kết nối
                yield ': ping\n\n'
                han_ping = gio() + ping
    finally:
        if nghe is not None:
            chuong.ra(nghe)


def _mo(request, tu):
    """Kiểm phiên đăng nhập như mọi tuyến (xac_thuc.nguoi_hien_tai — có thể đổi chuỗi phiên web và commit giữa chừng) → con trỏ bắt đầu."""
    with request.app.state.nha_may_phien() as phien:
        xac_thuc.nguoi_hien_tai(request, phien)
        if tu is None and request.headers.get('Last-Event-ID', '').isdigit():
            tu = int(request.headers['Last-Event-ID'])
        tu = dong_bo.id_su_kien_moi_nhat(phien) if tu is None else tu
        phien.commit()
        return tu


@router.get('/su-kien')
async def su_kien(request: Request, tu: int | None = None, mot_lan: bool = False):
    st = request.app.state
    tu = await _o_luong(_mo, request, tu)
    return StreamingResponse(luong_su_kien(st.nha_may_phien, st.chuong_su_kien, xac_thuc.chuoi_dang_dung(request), tu, mot_lan),
                             media_type='text/event-stream', headers={'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})
