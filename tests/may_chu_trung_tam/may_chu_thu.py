"""Máy chủ trung tâm bản Python để thử qua HTTP thật: python -X utf8 tests/may_chu_trung_tam/may_chu_thu.py --cong <cổng> — http_that.py
tự bật. App dựng đúng như máy chủ thật từ biến môi trường TRUNG_TAM_*, cài phần giả (gia_lap.py), không lịch nền, không đọc .secrets/.
Không Drive — trừ khi test đặt GOOGLE_GIA (máy chủ Google giả google_gia.py) cùng TRUNG_TAM_KHO_DRIVE_TOKEN: mọi lời gọi Google đổi sang đó
(chay_python_google.py). Chỉ chạy trên CSDL thử (http_that.kiem_csdl_thu)."""

import argparse
import os
import sys
import threading
from pathlib import Path

THU_MUC = Path(__file__).resolve().parent
sys.path[:0] = [str(THU_MUC.parents[1]), str(THU_MUC)]


class ChoViecNen:
    """Giữ khúc cuối của trả lời tới khi app chạy xong cả việc nền và việc đọc mã bìa vừa xếp (hợp đồng ở gia_lap.py)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        import asyncio

        import gia_lap
        cuoi = []

        async def gui(tin):
            if tin['type'] == 'http.response.body' and not tin.get('more_body'):
                cuoi.append(tin)
            else:
                await send(tin)
        xong = False
        try:
            await self.app(scope, receive, gui if scope['type'] == 'http' else send)
            xong = True
        finally:
            # app lỗi (ServerErrorMiddleware đã gửi 500 rồi ném tiếp): gửi ngay khúc cuối, không chờ việc đọc bìa — chờ ở đây thì
            # uvicorn cắt kết nối, test thấy "Server disconnected" thay vì 500 (29/11/2026, sau KT-5)
            if cuoi and xong:
                await asyncio.to_thread(gia_lap.lam_doc_bia, self.app)
            for tin in cuoi:
                await send(tin)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--cong', type=int, required=True)
    a = p.parse_args(argv)

    import uvicorn
    from starlette.datastructures import State

    import gia_lap
    from http_that import kiem_csdl_thu
    from trung_tam import cau_hinh, tiep_nhan
    from trung_tam.ung_dung import create_app

    kiem_csdl_thu(os.environ['TRUNG_TAM_DB_URL'])
    if os.environ.get('GOOGLE_GIA'):
        import chay_python_google  # noqa: F401  — vá requests: Google → máy chủ giả
    # lượt pytest tắt ngang: dừng theo. Canh ở bản sao của stdin, stdin thật trỏ vào rỗng: script con (Bước 0, 1…) thừa kế ống mà luồng
    # canh đang đọc thì treo ngay lúc khởi động trên Windows
    ong = os.dup(0)
    os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
    threading.Thread(target=lambda: (os.read(ong, 1), os._exit(0)), daemon=True).start()
    cau_hinh.read_env = lambda tep=None: {}                          # chỉ biến môi trường test đặt, không lẫn cấu hình máy dev
    tiep_nhan.error()                                                 # nạp sys.path của scripts/
    from ocr import toa_do
    if os.environ.get('BANIN_THU_RAPIDOCR') != '1':                 # test_cua_rust_doc_vung.py đặt 1: RapidOCR thật (so mã đọc với cửa Rust)
        toa_do.has_rapidocr = lambda: False                          # như tests/conftest.py: không chạy model thật dù máy có cài
    gl = gia_lap.GiaLap(os.environ['BANIN_THU_GIA_LAP'])
    gia_lap.cai(gl, setattr)

    class TrangThai(State):
        read_cover_code = property(lambda _: gl.get('read_code') is not None)

    app = create_app()
    app.state = TrangThai(app.state._state)
    uvicorn.run(ChoViecNen(app), host='127.0.0.1', port=a.cong, workers=1, log_level='warning', timeout_graceful_shutdown=2)


if __name__ == '__main__':
    main()
