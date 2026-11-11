"""Dựng app FastAPI của giao diện mới: tao_ung_dung(root, root_mau).

Kiến trúc (docs/chuyen-giao-dien/ke-hoach.md): SPA Vue (ui/web/dist) + /api/* JSON; một tiến trình uvicorn, một worker, 127.0.0.1,
không --reload (scripts/may_chu_giao_dien.py). Router tự phát hiện: mỗi module trong api/routers/ có biến `router` (APIRouter) — phiên
trang thêm file của mình, không sửa danh sách chung. Module của trang tên `<mã trang>.py` / `<mã trang>_….py` (api/trang.py) chỉ được
import khi trang có trong bản (bản một trang, bản phát hành không có Quản trị kho). Module có thể khai `GIOI_HAN_THAN = {tiền tố: byte}`
để nới giới hạn thân cho tuyến tải lên, và hàm `khoi_tao(dv)` (gọi một lần khi dựng app — đăng ký móc dừng việc…).

root PHẢI là config.DATA_ROOT hiện hành: lớp ui/core đọc hằng toàn cục của config, tham số root không tự tách dữ liệu (02 A.7) — lệch
thì không dựng (test quên fixture dia_ban_tam không ghi được vào data/ thật).
"""

import importlib
import mimetypes
import sys
import pkgutil
from contextlib import asynccontextmanager
from pathlib import Path

import config
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from starlette.routing import Match

from api import loi, routers
from api.dich_vu import DichVu
from api.ranh_gioi import GIOI_HAN_MAC_DINH, RanhGioi

WEB_DIST = Path(__file__).resolve().parent.parent / 'web' / 'dist'

# Registry Windows có thể ghi sai kiểu (máy dev: .mjs = text/plain) → trình duyệt từ chối module script, trang trắng (00 mục 2)
for _duoi, _kieu in {'.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
                     '.svg': 'image/svg+xml', '.woff': 'font/woff', '.woff2': 'font/woff2', '.html': 'text/html'}.items():
    mimetypes.add_type(_kieu, _duoi)

CHUA_DUNG = ('<!doctype html><html lang="vi"><meta charset="utf-8"><title>GTDD</title><body style="font-family:sans-serif;padding:2rem">'
             '<p>Chưa có bản dựng giao diện (ui/web/dist). Chạy: <code>cd ui\\web ; npm ci ; npm run build</code> rồi tải lại trang.</p>')


def _cung(a, b):
    return Path(a).resolve() == Path(b).resolve()


def module_router():
    """Tên các module router trong api/routers/ (bỏ module bắt đầu bằng '_')."""
    return sorted(m.name for m in pkgutil.iter_modules(routers.__path__) if not m.name.startswith('_'))


def tao_ung_dung(root=None, root_mau=None, *, web_dist=None, cong=None, nguon_them=(), runner=None, ben=None, ma_nap=''):
    """root / root_mau mặc định config.DATA_ROOT / config.MAU_ROOT (và phải bằng chúng). cong: cổng phục vụ (kiểm Host / Origin);
    nguon_them: Origin nhận thêm (máy chủ dev Vite); runner: JobRunner (mặc định get_runner() — một bản cả tiến trình).
    ben / ma_nap: do vỏ nạp lại (api/vo_nap_lai) truyền — trạng thái dịch vụ sống qua lần dựng lại app, dấu lần nạp lại cho SPA."""
    root = Path(root) if root is not None else config.DATA_ROOT
    root_mau = Path(root_mau) if root_mau is not None else config.MAU_ROOT
    if not _cung(root, config.DATA_ROOT) or not _cung(root_mau, config.MAU_ROOT):
        raise RuntimeError(f'tao_ung_dung: root {root} / root_mau {root_mau} khác config.DATA_ROOT {config.DATA_ROOT} / config.MAU_ROOT '
                           f'{config.MAU_ROOT} — đặt GTDD_DATA_ROOT trước khi import config, hoặc dùng fixture dia_ban_tam trong test')
    if runner is None:
        from core.runner import get_runner
        runner = get_runner()
    web_dist = Path(web_dist) if web_dist is not None else WEB_DIST
    dv = DichVu(root, root_mau, runner, web_dist, cong=cong, ben=ben, ma_nap=ma_nap)

    def tat():
        dv.noi_bo.dung_het()                   # việc nền trong tiến trình (hàng đợi OCR, đọc mã): dừng trước khi tắt
        try:
            from core import so_nen
            so_nen.bo().chay_ngay_het()        # hẹn ghi sổ còn chờ: chạy nốt, không mất (11/11/2026)
        except Exception as e:  # noqa: BLE001 — tắt máy chủ không được vỡ vì ghi sổ
            print(f'⚠ Ghi sổ theo dõi lúc tắt: {type(e).__name__}: {e}', file=sys.stderr)
        # tắt máy chủ: dừng việc đang chạy cùng cây tiến trình con (runner còn atexit) — 02 D.20
        if runner.is_running():
            runner.stop()

    @asynccontextmanager
    async def lifespan(app):
        yield
        tat()

    app = FastAPI(title='GTDD', docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.dv = dv
    app.state.tat = tat                        # vỏ nạp lại (api/vo_nap_lai) giữ lifespan, lúc tắt gọi tat() của app hiện hành
    loi.gan_xu_ly_loi(app)

    gioi_han = {}
    for ten in module_router():
        from api import trang
        if not trang.module_duoc_gan(ten):
            continue
        mod = importlib.import_module(f'api.routers.{ten}')
        app.include_router(mod.router)
        if hasattr(mod, 'khoi_tao'):          # đăng ký với dịch vụ của app này (móc dừng việc theo loại…), một lần mỗi app
            mod.khoi_tao(dv)
        gioi_han.update(getattr(mod, 'GIOI_HAN_THAN', {}))

    @app.api_route('/api/{phan:path}', methods=['GET', 'POST', 'PUT', 'PATCH', 'DELETE'], include_in_schema=False)
    def _api_khong_co(phan: str, request: Request):
        # /api sai không rơi vào index.html của SPA (00 mục 2); đường dẫn có thật nhưng sai phương thức → 405 như không có tuyến này
        for r in app.router.routes:
            if r is not _route_bat_moi[0] and getattr(r, 'matches', None) and r.matches(request.scope)[0] == Match.PARTIAL:
                raise HTTPException(405)
        raise HTTPException(404)
    _route_bat_moi = [app.router.routes[-1]]

    if (web_dist / 'index.html').is_file():
        app.frontend('/', directory=web_dist, fallback='index.html')
    else:
        @app.get('/{phan:path}', include_in_schema=False)
        def _chua_dung(phan: str):
            return HTMLResponse(CHUA_DUNG, status_code=503)

    def gioi_han_cua(path):
        for tien_to, n in sorted(gioi_han.items(), key=lambda x: -len(x[0])):
            if path.startswith(tien_to):
                return n
        return GIOI_HAN_MAC_DINH

    app.add_middleware(RanhGioi, cong=cong, nguon_them=tuple(nguon_them), gioi_han=gioi_han_cua, ma_ban=dv.ma_ban)
    app.add_middleware(loi.BatLoi)        # thêm sau = bọc ngoài RanhGioi
    return app
