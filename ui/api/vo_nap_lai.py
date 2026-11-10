"""Vỏ ASGI giữ "sửa .py → F5" cho máy chủ giao diện (Q3; 02-ha-tang mục 1.5 cách A và B.18).

uvicorn giữ MỘT vỏ suốt tiến trình (module này nằm trong core/nap_lai.BO_QUA, không bao giờ bị gỡ). Mỗi yêu cầu TẢI TRANG (GET không
phải /api/*, trình duyệt xin text/html — tức F5 hay mở tab) vỏ gọi nap_lai.kiem_tra(): có file .py dưới ui/ hoặc scripts/ đổi → module
cục bộ đã bị gỡ khỏi sys.modules → import lại module dựng app và gọi hàm dựng để có app MỚI; yêu cầu đang chạy đi nốt trên app cũ, yêu
cầu sau dùng app mới. Lời gọi /api/* (SPA hỏi việc mỗi giây) không kiểm.

Trạng thái phải sống qua lần dựng lại nằm ở `ben` (dict của vỏ, truyền cho hàm dựng): dịch vụ của app mới dùng chung trạng thái của dịch
vụ cùng tên ở app cũ (api/dich_vu.giu) — việc đang chạy (JobRunner — core.runner trong BO_QUA — và thông tin việc của JobService), việc
nền trong tiến trình (LocalTaskService), khóa, lượt đăng nhập kho. Ghi sổ nền (core.so_nen) và quy chủ ghi nền (quy_chu) nằm trong BO_QUA.

Dựng lại lỗi (file đang sửa dở): giữ app cũ, in lỗi ra cửa sổ lệnh / nhật ký, thử lại ở mỗi lần tải trang sau (module hỏng không còn
trong sys.modules nên kiem_tra không thấy nó đổi — gỡ hết rồi dựng lại). Sự kiện lifespan thuộc vỏ: lúc tắt gọi app.state.tat() của
app hiện hành.

Không import module nạp lại được ở cấp module (chỉ core.nap_lai — cũng trong BO_QUA — và thư viện ngoài): module giữ một bản mà cầm
tham chiếu module bị nạp lại thì dùng mãi bản cũ (02 mục 1.4).
"""

import importlib
import sys
import threading
import traceback
import uuid

from starlette.concurrency import run_in_threadpool

from core import nap_lai


class VoNapLai:
    """`module`.`ham`(**kw, ben=…, ma_nap=…) dựng app. ma_nap = '' ở lần dựng đầu, '<dấu tiến trình>:<lần>' sau mỗi lần dựng lại —
    /api/he-thong/khoi-dong trả cho SPA để tab vừa F5 hiện "Đã cập nhật giao diện bản mới". goc: thư mục theo dõi (mặc định ui/, scripts/)."""

    def __init__(self, module, ham, kw=None, goc=None):
        self.module, self.ham, self.kw, self.goc = module, ham, dict(kw or {}), goc
        self.ben = {}
        self.lan = 0
        self.loi = ''                       # câu lỗi lần dựng lại gần nhất ('' = app hiện hành là bản mới nhất)
        self._dau = uuid.uuid4().hex[:8]
        self._khoa = threading.Lock()
        self.app = self._dung()
        nap_lai.kiem_tra(goc)               # lần đầu: chỉ chụp mtime
        self._so_module = len(sys.modules)

    def ma_nap(self, lan=None):
        lan = self.lan if lan is None else lan
        return f'{self._dau}:{lan}' if lan else ''

    def _dung(self, lan=0):
        m = importlib.import_module(self.module)
        return getattr(m, self.ham)(**self.kw, ben=self.ben, ma_nap=self.ma_nap(lan))

    def kiem(self):
        """Kiểm file đổi, dựng lại app nếu cần → True nếu vừa thay app."""
        with self._khoa:
            doi = nap_lai.kiem_tra(self.goc)
            if not doi and not self.loi:
                return False
            if not doi:
                nap_lai.go_het(self.goc)    # lần dựng trước lỗi: gỡ cả module đã import dở rồi thử lại
            importlib.invalidate_caches()
            try:
                app = self._dung(self.lan + 1)
            except (Exception, SystemExit) as e:    # noqa: BLE001 — giữ app cũ, máy chủ không chết vì file đang sửa dở
                self.loi = f'{type(e).__name__}: {e}'
                print('[giao diện] Mã vừa sửa có lỗi — vẫn chạy bản trước, sửa xong tải lại trang (F5):', file=sys.stderr)
                traceback.print_exc()
                return False
            self.app, self.loi = app, ''
            self.lan += 1
            nap_lai.chup(self.goc)
            self._so_module = len(sys.modules)
            print(f'[giao diện] Đã nạp lại mã: {", ".join(doi) or "(thử lại sau lỗi)"}', file=sys.stderr)
            return True

    def _chup_neu_co_module_moi(self):
        """Module import muộn trong một yêu cầu (import trong thân hàm) → ghi mtime ngay (nap_lai.chup chỉ thêm): sửa nó trước lần tải
        trang kế vẫn được nạp lại (02 B.18a). Rẻ: chỉ chạy khi số module của tiến trình đổi."""
        if len(sys.modules) != self._so_module and self._khoa.acquire(blocking=False):
            try:
                nap_lai.chup(self.goc)
                self._so_module = len(sys.modules)
            finally:
                self._khoa.release()

    @staticmethod
    def la_tai_trang(scope):
        if scope.get('type') != 'http' or scope.get('method') not in ('GET', 'HEAD'):
            return False
        if scope.get('path', '').startswith('/api/'):
            return False
        accept = next((v for k, v in scope.get('headers') or () if k == b'accept'), b'')
        return b'text/html' in accept

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'lifespan':
            return await self._lifespan(receive, send)
        if self.la_tai_trang(scope):
            await run_in_threadpool(self.kiem)
        app = self.app
        try:
            await app(scope, receive, send)
        finally:
            self._chup_neu_co_module_moi()

    async def _lifespan(self, receive, send):
        while True:
            m = await receive()
            if m['type'] == 'lifespan.startup':
                await send({'type': 'lifespan.startup.complete'})
            elif m['type'] == 'lifespan.shutdown':
                try:
                    tat = getattr(self.app.state, 'tat', None)
                    if tat is not None:
                        await run_in_threadpool(tat)
                finally:
                    await send({'type': 'lifespan.shutdown.complete'})
                return
