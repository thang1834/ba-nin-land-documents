"""Quan sát tối thiểu của máy chủ trung tâm (28/11/2026 — docs/ke-hoach-cai-thien.md PC-1, docs/may-chu-trung-tam.md mục 11a):

- Mã yêu cầu: mỗi yêu cầu HTTP một mã, trả lại ở header X-Request-Id. Yêu cầu đã mang header hợp lệ (MA_HOP_LE — cửa Rust đứng trước
  tự đặt rồi mới chuyển sang đây) thì dùng đúng mã đó, không thì sinh mới (16 chữ số hex). Mã đi kèm các dòng nhật ký của yêu cầu: lỗi
  500 (loi.py), yêu cầu chậm, truy vấn chậm — quản trị lấy mã ở header (công cụ của trình duyệt) rồi tìm trong `journalctl -u banin-api`.
- Yêu cầu chậm: từ lúc nhận tới lúc gửi dòng đầu trả lời quá TRUNG_TAM_CHAM_MS mili-giây → một dòng WARNING: thời gian, phương thức,
  MẪU tuyến (`/api/v1/dia-ban/{id_}/viec` — không id, không vé, không truy vấn), mã trả lời, mã yêu cầu.
- Truy vấn chậm: một câu SQL chạy quá ngưỡng đó → một dòng WARNING: thời gian, mã yêu cầu (`-` khi là luồng nền), câu SQL rút gọn — các
  chuỗi trong câu thay bằng '?', số trần từ 5 chữ số thay bằng ? (_CHUOI_SQL), không bao giờ in tham số.
- Nhật ký truy cập của uvicorn (`uvicorn.access`, máy thật chạy mức info): AnTruyVanTrongNhatKy cắt chuỗi truy vấn `?…` của đường dẫn —
  `?q=<tên chủ>`, `?tim=`, `?token=` không nằm trong journald.
- Số đo (29/11/2026, SoDo): đếm trong bộ nhớ của tiến trình, từ lúc khởi động — mỗi MẪU tuyến số yêu cầu, lỗi 5xx, số chậm, độ trễ trung
  bình / lớn nhất. Quản trị viên đọc ở GET /api/v1/quan-tri/so-do (routers/so_do.py). TRUNG_TAM_SO_DO_TEP đặt (mặc định không): sau
  một yêu cầu, tối đa GHI_TEP_GIAY giây một lần, ghi ảnh số đo ra tệp đó (ghi_tep) — `banin-van-hanh kiem-tra` (root) đọc để báo khi
  vượt ngưỡng và gửi bảng 10 tuyến chậm nhất mỗi tuần (trung_tam/trien_khai/van_hanh.py so_do_kiem).
Không ghi thân yêu cầu, truy vấn của đường dẫn, header nào khác."""

import contextvars
import json
import logging
import os
import re
import secrets
import threading
import time
import weakref

from sqlalchemy import event
from starlette.datastructures import Headers

nhat_ky = logging.getLogger('trung_tam')

HEADER = 'X-Request-Id'
_TEN = HEADER.lower().encode()
# Header nội bộ: mẫu tuyến của yêu cầu (`<phương thức> <mẫu tuyến>`) để cửa Rust đếm số đo của tuyến chuyển tiếp (PC-1: số đo xuống
# PostgreSQL — rust/crates/may_chu/src/so_do.rs); cửa đọc rồi bỏ trước khi trả cho người gọi.
_TEN_TUYEN = b'x-banin-tuyen'
KHOA = 'banin.ma_yeu_cau'                   # khóa của scope ASGI (loi.py đọc lại ở lỗi 500 — lớp bắt lỗi nằm ngoài mọi middleware)
MA_HOP_LE = re.compile(r'[A-Za-z0-9._-]{1,64}')   # = rust/crates/may_chu/src/ma_yeu_cau.rs, tests/may_chu_trung_tam/so_cua.py
DAI_CAU = 200
PHUONG_THUC = frozenset({'GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'})
# Hằng trong câu SQL cho nhật ký / số đo — một lượt quét, bên trái trước: chuỗi $$…$$ / $tag$…$tag$, chuỗi E'…' (thoát \x và ''), chuỗi
# '…' → '?'; số trần từ 5 chữ số (CCCD 12 số, mã GCN số ghép thẳng vào câu) → ?. Số nhỏ (LIMIT 50, id vài chữ số) và $1 giữ nguyên.
_CHUOI_SQL = re.compile(r"\$(?P<the>(?:[A-Za-z_]\w*)?)\$.*?\$(?P=the)\$|\b[Ee]'(?:[^'\\]|\\.|'')*'|'(?:[^']|'')*'|(?P<so>\b\d{5,}\b)", re.S)

# Mã của yêu cầu đang chạy, cho dòng truy vấn chậm. uvicorn chạy mỗi yêu cầu trong một task riêng và nhóm luồng (tuyến sync) chạy trong
# bản sao ngữ cảnh của task đó: không cần đặt lại sau yêu cầu; luồng nền dựng lúc khởi động không có mã.
MA = contextvars.ContextVar('ma_yeu_cau', default='')
BIEN_TEP = 'TRUNG_TAM_SO_DO_TEP'
GHI_TEP_GIAY = 60


def nhan_ma(gia_tri):
    """Header X-Request-Id gửi lên → mã của yêu cầu: hợp lệ thì giữ, không có / lạ thì sinh mới."""
    return gia_tri if gia_tri and MA_HOP_LE.fullmatch(gia_tri) else secrets.token_hex(8)


def _tuyen(scope):
    return getattr(scope.get('route'), 'path', None) or '?'


class SoDo:
    """Số đo của tiến trình API từ lúc khởi động: mỗi '<phương thức> <mẫu tuyến>' một dòng [số yêu cầu, số 5xx, số chậm, tổng ms, lớn
    nhất ms]. Mẫu tuyến (không id, không truy vấn) nên số dòng có trần = số tuyến; yêu cầu không khớp tuyến nào gom vào mẫu '?'."""

    def __init__(self, tep=None, tu_choi=None):
        """tep: đường dẫn ảnh số đo cho kiem-tra (ghi_tep) — None thì không ghi; tu_choi() → số yêu cầu cổng phiên CSDL đã từ chối."""
        self.tu_luc = time.time()
        self._khoa, self._tuyen = threading.Lock(), {}
        self.tep, self._tu_choi, self._da_ghi = tep, tu_choi, None

    def ghi(self, tuyen, ma_tra_loi, ms, cham):
        with self._khoa:
            d = self._tuyen.setdefault(tuyen, [0, 0, 0, 0.0, 0.0])
            d[0] += 1
            d[1] += ma_tra_loi >= 500
            d[2] += cham
            d[3] += ms
            d[4] = max(d[4], ms)
            bay_gio = time.monotonic()
            den_luot = self.tep and (self._da_ghi is None or bay_gio - self._da_ghi >= GHI_TEP_GIAY)
            if den_luot:
                self._da_ghi = bay_gio
                tuyen_anh = {t: [x[0], x[1], x[2], float(x[3]), float(x[4])] for t, x in self._tuyen.items()}
        if den_luot:
            self.ghi_tep(tuyen_anh)

    def ghi_tep(self, tuyen_anh):
        """Ảnh số đo ra self.tep (ghi tệp tạm rồi thay — người đọc không thấy tệp dở): {pid, tu_luc, luc, tu_choi, tuyen: {mẫu tuyến: [số,
        5xx, chậm, tổng ms, lớn nhất ms]}} — số cộng dồn từ lúc tiến trình khởi động (pid + tu_luc nhận ra tiến trình). Hỏng (thư mục không
        ghi được…) chỉ ghi nhật ký: số đo không được làm hỏng yêu cầu."""
        d = {'pid': os.getpid(), 'tu_luc': self.tu_luc, 'luc': time.time(), 'tu_choi': int(self._tu_choi()) if self._tu_choi else 0,
             'tuyen': tuyen_anh}
        tam = f'{self.tep}.tmp'
        try:
            with open(tam, 'w', encoding='utf-8') as f:
                json.dump(d, f, ensure_ascii=False)
            os.replace(tam, self.tep)
        except OSError as e:
            nhat_ky.warning('không ghi được ảnh số đo %s: %s', self.tep, type(e).__name__)

    def anh(self):
        """[{tuyen, so, loi_5xx, cham, tb_ms, lon_nhat_ms}] — tuyến tốn nhiều thời gian nhất (tổng ms) trước."""
        with self._khoa:
            ds = sorted(self._tuyen.items(), key=lambda kv: -kv[1][3])
            return [{'tuyen': t, 'so': d[0], 'loi_5xx': d[1], 'cham': d[2], 'tb_ms': round(d[3] / d[0], 1), 'lon_nhat_ms': round(d[4], 1)}
                    for t, d in ds]


class GanMaYeuCau:
    """Middleware ASGI ngoài cùng (ung_dung.py): gắn mã yêu cầu, ghi yêu cầu chậm, đếm số đo (SoDo). ASGI thuần — luồng sự kiện vẫn đẩy
    từng khối."""

    def __init__(self, app, cham_ms=0, so_do=None):
        self.app, self.cham_ms, self.so_do = app, cham_ms, so_do if so_do is not None else SoDo()

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        ma = nhan_ma(Headers(scope=scope).get(HEADER))
        scope[KHOA] = ma
        MA.set(ma)
        bat_dau = time.perf_counter()
        da_tra = []

        def dem(ma_tra_loi):
            ms = (time.perf_counter() - bat_dau) * 1000
            cham = 0 < self.cham_ms <= ms
            pt = scope['method'] if scope['method'] in PHUONG_THUC else 'KHAC'     # phương thức lạ của máy quét không làm phình SoDo (nhãn phải ASCII: header x-banin-tuyen không nhận ký tự có dấu)
            self.so_do.ghi(f'{pt} {_tuyen(scope)}', ma_tra_loi, ms, cham)
            da_tra.append(ma_tra_loi)
            return ms, cham

        async def gui(tin):
            if tin['type'] == 'http.response.start':
                tin['headers'] = [*(h for h in tin.get('headers') or () if h[0].lower() not in (_TEN, _TEN_TUYEN)),
                                  (_TEN, ma.encode()), (_TEN_TUYEN, f"{scope['method'] if scope['method'] in PHUONG_THUC else 'KHAC'} {_tuyen(scope)}".encode())]
                ms, cham = dem(tin['status'])
                if cham:
                    nhat_ky.warning('yêu cầu chậm %d ms · %s %s → %d · mã %s', ms, scope['method'], _tuyen(scope), tin['status'], ma)
            await send(tin)

        try:
            await self.app(scope, receive, gui)
        except Exception:
            if not da_tra:          # lỗi chưa bắt: lớp bắt lỗi của Starlette (ngoài mọi middleware) trả 500 — vẫn đếm
                dem(500)
            raise


class AnTruyVanTrongNhatKy(logging.Filter):
    """Bộ lọc cho logger `uvicorn.access` (__main__.py): đối thứ 3 của dòng truy cập là đường dẫn kèm chuỗi truy vấn — bỏ phần từ '?'.
    Giữ đủ 5 đối (AccessFormatter của uvicorn tách đúng 5): phương thức, đường dẫn, mã trả lời vẫn như cũ."""

    def filter(self, record):
        a = record.args
        if isinstance(a, tuple) and len(a) >= 3 and isinstance(a[2], str) and '?' in a[2]:
            record.args = (*a[:2], a[2].split('?', 1)[0], *a[3:])
        return True


def rut_gon(cau):
    """Câu SQL cho nhật ký: chuỗi trong câu thành '?', số trần từ 5 chữ số thành ? (_CHUOI_SQL), gộp khoảng trắng, tối đa DAI_CAU ký tự."""
    cau = ' '.join(_CHUOI_SQL.sub(lambda m: '?' if m['so'] else "'?'", cau).split())
    return cau if len(cau) <= DAI_CAU else cau[:DAI_CAU] + '…'


_NGUONG = weakref.WeakKeyDictionary()       # engine → ngưỡng ms (một engine dùng chung cho nhiều app khi test)


def _truoc(conn, _cursor, _cau, _tham_so, _ngu_canh, _nhieu):
    conn.info['banin.bat_dau'] = time.perf_counter()


def _sau(conn, _cursor, cau, _tham_so, _ngu_canh, _nhieu):
    bat_dau = conn.info.pop('banin.bat_dau', None)
    if bat_dau is None:
        return
    ms = (time.perf_counter() - bat_dau) * 1000
    nguong = _NGUONG.get(conn.engine, 0)
    if 0 < nguong <= ms:
        nhat_ky.warning('truy vấn chậm %d ms · mã %s · %s', ms, MA.get() or '-', rut_gon(cau))


def gan_truy_van_cham(engine, cham_ms):
    """Ghi câu SQL chạy quá cham_ms mili-giây (≤ 0: không ghi). Gọi lại với cùng engine chỉ đổi ngưỡng."""
    if engine not in _NGUONG:
        event.listen(engine, 'before_cursor_execute', _truoc)
        event.listen(engine, 'after_cursor_execute', _sau)
    _NGUONG[engine] = cham_ms

