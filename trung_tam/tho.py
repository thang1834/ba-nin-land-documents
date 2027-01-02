"""python -m trung_tam.tho <lệnh> --may-chu <địa chỉ> — MÁY THỢ: máy Windows quản trị (GPU, MicroStation, RapidOCR, khóa 9router) nhận việc
nặng từ hàng đợi của máy chủ trung tâm (trung_tam/viec.py), chạy NGUYÊN script cũ trên một vùng tạm rồi trả kết quả lên. Người dùng ở nơi
khác bấm trong app là việc được xếp; không ai phải ngồi ở máy quản trị. Phần máy chủ: trung_tam/may_tho.py, trung_tam/routers/tho.py.

  dang-ky   cấp khóa thợ cho máy này (một lần): dùng phiên app Bá Nin của Gmail QUẢN TRỊ đã đăng nhập trên máy (hoặc TRUNG_TAM_PHIEN),
            khóa lưu vào Windows Credential Manager mục "khoa tho <địa chỉ máy chủ>.BaNin". Thu hồi: thu hồi thiết bị "Máy thợ …" ở trang
            quản trị người dùng / thiết bị — máy thợ dừng ở lần gọi kế tiếp. Credential Manager không ghi được (thử trước khi xin cấp
            khóa) thì dừng, không cấp khóa; --in-khoa: không lưu mà in khóa ra màn hình một lần để tự đặt vào TRUNG_TAM_KHOA_THO —
            mặc định khóa không bao giờ hiện ra màn hình.
  chay      vòng nhận việc: hỏi việc → làm → hỏi tiếp; hàng đợi trống thì nghỉ --nghi giây. Mã nguồn đổi (git pull) lúc rảnh → thoát mã 3
            để vỏ giu-chay chạy lại bằng bản mới. Một máy chỉ chạy một bản.
  cai-tu-chay   đăng ký tác vụ Task Scheduler "BaNin\\May tho": khi đăng nhập Windows chạy nền (pythonw, không cửa sổ) vỏ giu-chay — vỏ
            chạy `chay` và chạy lại khi nó thoát; nhật ký %LOCALAPPDATA%\\BaNin\\tho\\nhat_ky.txt. Chạy lại lệnh này khi đổi tham số.
  go-tu-chay    gỡ tác vụ đó (dừng máy thợ nền).

Mỗi việc: nhận (hạn thuê 5 phút) → một luồng gia hạn mỗi phút kèm tiến độ (máy chủ phát sự kiện `viec` cho app) → làm → báo xong / lỗi.
Nhật ký của script đang chạy (17/11/2026) đi kèm luồng gia hạn đó: có dòng mới thì cứ NHIP_NHAT_KY giây gửi một lô (≤ TRAN_LO_NHAT_KY dòng,
POST /api/v1/tho/viec/{id}/nhat-ky — kiêm gia hạn) thay cho lần gia hạn thường; máy chủ bản cũ không có tuyến đó thì thôi gửi nhật ký.
Gia hạn nhận 409 mat_viec (việc bị hủy, hoặc máy treo quá hạn và máy khác đã nhận) → dừng script đang chạy (cả cây tiến trình), bỏ kết
quả, không gửi gì thêm.

Loại việc làm được: `ocr` (Bước 4 — scripts/4_ocr_processor.py --don-vi, cả --loai ddk), `doc_ban_do` (đọc .dgn bằng MicroStation —
scripts/xuat_ban_do.py trên cây tệp của địa bàn, trung_tam/tep_dia_ban.py; tờ vào bảng bản đồ của máy chủ), `doi_ten_doc` / `doi_ten_doi` (Đổi tên theo mã GCN
trên thư mục nằm ở máy thợ — khai bằng --thu-muc-doi-ten, hoặc thư mục bất kỳ khi chính chủ máy thợ xếp việc; chỉ máy được nhắm mới nhận;
trung_tam/tho_doi_ten.py), `day_len` (28/11/2026 — đẩy dữ liệu của một địa bàn từ data/ của chính máy này: chạy python -m trung_tam.day_len
<mã> --may-chu <máy chủ này> --keo-khai-bao bằng phiên app Bá Nin đã đăng nhập ở máy, việc máy chủ tự xếp sau Bước 1 thêm --bo-qua-ban-do;
mặc định chỉ nhận khi máy có data/<tỉnh>/<xã>/thon.json — máy quản trị — và báo máy chủ các địa bàn đó). Tham số: --loai (mặc định mọi loại máy này làm được; tác vụ Task Scheduler ghi cứng danh sách lúc cai-tu-chay — thêm loại mới
thì chạy lại cai-tu-chay), --workers (số hồ sơ OCR song song của Bước 4, mặc định 4 —
việc mang "Hồ sơ xử lý song song" của trang thì theo việc), --mot-lan (làm hết việc đang chờ rồi thoát), --nghi (mặc định 10).
OCR gọi 9router (18/11/2026): máy chủ chỉ cho quản trị viên xếp và nhắm máy thợ CỦA người xếp — mỗi lần hỏi việc máy thợ báo tên máy và
9router của máy này trả lời không (llm_ocr.check_connection, đệm 60 giây) để trang của quản trị viên hiện "9router trên máy này: …".
Khóa thợ đặt được bằng biến TRUNG_TAM_KHOA_THO thay cho Credential Manager.
Bước 1 (`buoc_1`) không còn ở máy thợ từ 18/11/2026 — máy làm việc của máy chủ chạy (trung_tam/buoc_1.py); `--loai buoc_1` của tác vụ
Task Scheduler cũ vẫn nhận nhưng bỏ qua."""

import argparse
import collections
import fnmatch
import hashlib
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
import zlib
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BOUNDARY_KEY = 'TRUNG_TAM_KHOA_THO'
PAUSE_EXTEND_LEASE = 60                       # giây giữa hai lần gia hạn (hạn thuê 5 phút: lỡ 4 lần mới mất việc)
LEASE_SECONDS = 300
CODE_EXIT_CHANGE_CODE = 3                     # mã nguồn đã đổi lúc rảnh: vỏ chạy lại tiến trình
KEEP_LOG = 6000
INTERVAL_LOG = 5                        # giây giữa hai lô nhật ký gửi trong lúc chạy (chỉ khi có dòng mới)
CAP_BATCH_LOG = 500                   # dòng một lô (= may_tho.TRAN_DONG_MOT_LO); in nhanh hơn thì bỏ dòng cũ nhất, máy chủ ghi "…"
CAP_SIGN_AUTOMATIC = 2000                  # ký tự một dòng gửi đi
RESPONSE_BODY_CAP = 16 * 1024 * 1024       # #1029: trần thân trả lời JSON đọc vào RAM, như TRAN_THAN bản Rust (tho/may_chu.rs) — API chỉ trả JSON việc / trạng thái, tệp lớn đi download ghi thẳng ra đĩa
log = logging.getLogger('trung_tam.tho')


class LostJob(Exception):
    """Máy chủ báo máy này không còn giữ việc (409 mat_viec)."""


class ServerError(Exception):
    """Gọi máy chủ không được — câu cho người đọc nhật ký máy thợ. `ma_http`: mã HTTP máy chủ trả (None: không tới được)."""

    def __init__(self, message, ma_http=None):
        super().__init__(message)
        self.ma_http = ma_http


class StrangePackage(Exception):
    """Gói vùng tạm máy chủ gửi có thứ máy thợ không nhận (đường dẫn ra ngoài vùng tạm, chương trình / tham số ngoài danh sách cho
    phép) — việc báo lỗi kèm lý do, không chạy gì, không thử lại."""


# ------------------------------------------------------------------------------------------------------------ gọi máy chủ
class ResponseBodyTooLarge(Exception):
    """Thân trả lời vượt RESPONSE_BODY_CAP (#1029) — dừng đọc ngay, không thử lại (máy chủ trả lại cũng phình như cũ)."""


def _read_capped_body(response, truncate=False):
    """Đọc thân trả lời theo khúc, tối đa RESPONSE_BODY_CAP byte thực (#1029): đếm byte nhận được (đã giải nén), không xét
    Content-Length — khai nhỏ / chunked không khai vẫn bị chặn. Vượt trần → ResponseBodyTooLarge; truncate=True (thân lỗi của
    download, chỉ để lấy câu lỗi) thì giữ tối đa trần + 1 byte rồi bỏ phần còn lại, như tai_ve bản Rust."""
    chunks, total = [], 0
    for chunk in response.iter_bytes(1024 * 1024):
        if total + len(chunk) > RESPONSE_BODY_CAP:
            if not truncate:
                raise ResponseBodyTooLarge(f'máy chủ trả thân vượt trần {RESPONSE_BODY_CAP // 1024 // 1024} MiB (#1029)')
            chunks.append(chunk[:RESPONSE_BODY_CAP + 1 - total])
            break
        total += len(chunk)
        chunks.append(chunk)
    return b''.join(chunks)


def _parse_body(body):
    try:
        return json.loads(body)
    except ValueError:
        return {}


class Server:
    """Lớp gọi API của máy chủ trung tâm bằng một httpx.Client đã gắn base_url + Authorization (test truyền TestClient). Lỗi mạng / 502–504
    thử lại 3 lần, lệnh ghi gửi lại đúng Idempotency-Key (máy chủ trả lại phản hồi cũ, không làm hai lần)."""

    def __init__(self, http):
        self.http = http

    def call(self, method, path, json=None, content=None, replay_lock=None, thu=3):
        import httpx
        headers = {'Idempotency-Key': replay_lock} if replay_lock else {}
        status, body = None, b''
        for attempt in range(thu):
            try:
                # stream (#1029): thân trả lời đọc theo khúc có trần, không nạp trọn thân phình vào RAM như http.request
                with self.http.stream(method, path, json=json, content=content, headers=headers) as r:
                    status, body = r.status_code, _read_capped_body(r)
            except ResponseBodyTooLarge as e:
                raise ServerError(str(e)) from None
            except httpx.TransportError as e:
                if attempt == thu - 1:
                    raise ServerError(f'không tới được máy chủ ({type(e).__name__})') from None
                time.sleep(2 * (attempt + 1))
                continue
            if status in (502, 503, 504) and attempt < thu - 1:
                time.sleep(2 * (attempt + 1))
                continue
            break
        than = _parse_body(body)
        if status == 409 and isinstance(than, dict) and than.get('ma') == 'mat_viec':
            raise LostJob(than.get('loi') or 'mất việc')
        if status >= 400:
            raise ServerError((than.get('loi') if isinstance(than, dict) else None) or f'máy chủ trả mã {status}', status)
        return than

    def send(self, method, path, json=None, content=None):
        """Dạng `gui` của trung_tam/day_len (lỗi → KhongDayDuoc) để dùng lại các hàm đẩy hồ sơ / tệp."""
        from trung_tam.day_len import CannotPush
        try:
            return self.call(method, path, json=json, content=content)
        except ServerError as e:
            raise CannotPush(str(e)) from None

    def download(self, path, target):
        """GET tải thân về file `dich` theo khúc."""
        import httpx
        try:
            with self.http.stream('GET', path) as r:
                if r.status_code >= 400:
                    # #1029: thân lỗi chỉ để lấy câu lỗi — đọc tối đa RESPONSE_BODY_CAP + 1 byte thực, phình hơn thì bỏ phần còn lại
                    than = _parse_body(_read_capped_body(r, truncate=True))
                    if not isinstance(than, dict):
                        than = {}
                    if r.status_code == 409 and than.get('ma') == 'mat_viec':
                        raise LostJob(than.get('loi') or 'mất việc')
                    raise ServerError(than.get('loi') or f'máy chủ trả mã {r.status_code}')
                with open(target, 'wb') as f:
                    for chunk in r.iter_bytes(1024 * 1024):
                        f.write(chunk)
        except httpx.TransportError as e:
            raise ServerError(f'không tới được máy chủ ({type(e).__name__})') from None

    def receive(self, all_kind, lease_seconds=LEASE_SECONDS, machine=None):
        """Hỏi một việc; `may`: tên máy + tình trạng 9router của máy này (trang_thai_may) — máy chủ lưu để nhắm việc OCR của quản trị
        viên vào đúng máy và cho trang hiện "9router trên máy này" (máy chủ bản cũ bỏ qua khóa lạ)."""
        than = {'loai': list(all_kind), 'giay_thue': lease_seconds, **({'may': machine} if machine else {})}
        return self.call('POST', '/api/v1/viec/nhan', json=than, replay_lock=str(uuid.uuid4()))['viec']

    def extend_lease(self, job, progress=None, notice=None):
        return self.call('POST', f'/api/v1/viec/{job["id"]}/gia-han', json={'lan_nhan': job['lan_nhan'], 'giay_thue': LEASE_SECONDS,
                                                                         'tien_do': progress, 'thong_bao': notice})

    def log(self, job, first, row, progress=None, notice=None):
        """Một lô nhật ký kèm gia hạn (POST …/tho/viec/{id}/nhat-ky)."""
        return self.call('POST', f'/api/v1/tho/viec/{job["id"]}/nhat-ky', json={'lan_nhan': job['lan_nhan'], 'giay_thue': LEASE_SECONDS, 'dau': first,
                                                                             'dong': row, 'tien_do': progress, 'thong_bao': notice})

    def done(self, job, result):
        return self.call('POST', f'/api/v1/viec/{job["id"]}/xong', json={'lan_nhan': job['lan_nhan'], 'ket_qua': result},
                        replay_lock=str(uuid.uuid4()))

    def report_error(self, job, message, result=None, retry=False):
        return self.call('POST', f'/api/v1/viec/{job["id"]}/loi', json={'lan_nhan': job['lan_nhan'], 'loi': message[:1000], 'thu_lai': retry,
                                                                    'ket_qua': result}, replay_lock=str(uuid.uuid4()))


class HeldJob:
    """Luồng nền gia hạn việc đang làm mỗi NGHI_GIA_HAN giây kèm tiến độ mới nhất. Máy chủ báo mất việc → đặt `mat`, gọi các hàm
    `khi_mat` (dừng script). Lỗi mạng chỉ ghi nhật ký: hạn thuê 5 phút đủ cho vài lần lỡ.
    Nhật ký chạy trực tiếp: chay_script đưa từng dòng của script vào `ghi`; có dòng chưa gửi thì cứ `nhip_nhat_ky` giây luồng này gửi một
    lô (≤ TRAN_LO_NHAT_KY dòng cuối, đánh số từ 1) bằng POST …/nhat-ky — lời gọi đó cũng gia hạn, nên không thêm yêu cầu nào. Máy chủ bản
    cũ (404 / 405) → thôi gửi nhật ký, chỉ gia hạn như trước."""

    def __init__(self, server, job, paused=PAUSE_EXTEND_LEASE, interval_log=INTERVAL_LOG):
        self.server, self.job, self.paused = server, job, paused
        self.interval = max(0.01, min(paused, interval_log))
        self.progress, self.notice = 0, ''
        self.lost, self._build = threading.Event(), threading.Event()
        self.on_lost = []
        self._da_gui = None
        self._key_nk = threading.Lock()
        self._key_gui = threading.Lock()   # một lượt gửi gia hạn một lúc: luồng nền chụp 88% gửi chậm không được tới sau mốc 90% (Kiểm tổng #744)
        self._wait = collections.deque(maxlen=CAP_BATCH_LOG)      # (số dòng, chữ) chưa gửi
        self._row_count = 0
        self.send_log = True
        self._count = threading.Thread(target=self._run, name=f'gia_han_{job["id"]}', daemon=True)

    def report(self, progress, notice):
        td = max(0, min(99, int(progress)))
        if td >= self.progress:                  # tiến độ một việc không đi lùi (dòng [i/N] đến muộn sau mốc đẩy kết quả)
            self.progress, self.notice = td, notice[:500]

    def write(self, row):
        """Một dòng nhật ký của script đang chạy (gọi từ luồng đọc stdout)."""
        if not self.send_log:
            return
        with self._key_nk:
            self._row_count += 1
            self._wait.append((self._row_count, row.rstrip('\r\n')[:CAP_SIGN_AUTOMATIC]))

    def has_pending_log(self):
        return self.send_log and bool(self._wait)

    def extend_lease_now(self):
        """Gia hạn ngay (dùng ở đầu và ở các mốc lớn) — kèm lô nhật ký chưa gửi nếu có. Mất việc → MatViec. Cả lượt gửi giữ
        _khoa_gui và chụp tiến độ trong khóa: hai luồng (nền + mốc lớn) không gửi chồng nhau nên nhịp tới máy chủ không giảm."""
        with self._key_gui:
            return self._extend_lease_now()

    def _extend_lease_now(self):
        with self._key_nk:
            batch = list(self._wait) if self.send_log else []
        progress, notice = self.progress, self.notice
        try:
            if batch:
                try:
                    self.server.log(self.job, batch[0][0], [d for _, d in batch], progress, notice)
                except ServerError as e:
                    if e.ma_http not in (404, 405):
                        raise
                    log.info('việc %s: máy chủ chưa nhận nhật ký trực tiếp — chỉ gia hạn', self.job['id'])
                    with self._key_nk:
                        self.send_log = False
                        self._wait.clear()
                    self.server.extend_lease(self.job, progress, notice)
                else:
                    with self._key_nk:                 # bỏ các dòng vừa gửi (dòng mới đến trong lúc gửi còn lại)
                        while self._wait and self._wait[0][0] <= batch[-1][0]:
                            self._wait.popleft()
            else:
                self.server.extend_lease(self.job, progress, notice)
            self._da_gui = (progress, notice)
        except LostJob:
            self._mat()
            raise
        except ServerError as e:
            log.warning('việc %s: gia hạn không được (%s) — thử lại sau', self.job['id'], e)

    def _mat(self):
        if not self.lost.is_set():
            self.lost.set()
            for f in self.on_lost:
                try:
                    f()
                except Exception:                       # noqa: BLE001 — dừng script không được thì thôi, đã đặt cờ mất việc
                    log.exception('dừng việc %s', self.job['id'])

    def _run(self):
        time_last = time.monotonic()
        while not self._build.wait(self.interval):
            if not self.has_pending_log() and time.monotonic() - time_last < self.paused:
                continue
            time_last = time.monotonic()
            try:
                self.extend_lease_now()
            except LostJob:
                return

    def __enter__(self):
        self._count.start()
        return self

    def __exit__(self, *_):
        self._build.set()
        self._count.join(timeout=30)


# ------------------------------------------------------------------------------------------------------------ bộ đệm tệp
def hash_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


class CountStore:
    """Tệp đã kéo từ kho tệp của máy chủ, giữ trên đĩa máy thợ theo sha256 — lần OCR sau của cùng đơn vị không tải lại. Tệp không dùng
    quá `ngay_giu` ngày bị xóa khi máy thợ khởi động."""

    def __init__(self, root, day_keep=14):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        deadline = time.time() - day_keep * 86400
        for f in self.root.glob('*/*'):
            try:
                if f.stat().st_mtime < deadline:
                    f.unlink()
            except OSError:
                pass

    def get(self, server, sha256, has):
        if not SHA256_RE.fullmatch(str(sha256)):        # tên tệp trong bộ đệm: chỉ nhận đúng dạng sha256 hex
            raise StrangePackage('gói vùng tạm có sha256 lạ')
        target = self.root / sha256[:2] / sha256
        if target.is_file() and target.stat().st_size == has:
            os.utime(target)
            return target
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(f'.{os.getpid()}.tam')
        try:
            server.download(f'/api/v1/tho/tep/{sha256}', temp)
            if hash_file(temp) != sha256:
                raise ServerError('tệp tải về không khớp sha256')
            os.replace(temp, target)
        finally:
            temp.unlink(missing_ok=True)
        return target


# ------------------------------------------------------------------------------------------------------------ chạy script
def build_tree(proc):
    """Dừng script và mọi tiến trình con của nó (Bước 4 --workers mở tiến trình con)."""
    if proc.poll() is not None:
        return
    if sys.platform == 'win32':
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(proc.pid)], capture_output=True)
    else:
        proc.kill()


def run_script(command, root, locality_code, keep, new_row=None):
    """Chạy một script (đường dẫn .py, hoặc ['-m', mô-đun, …]) trên vùng tạm `goc` (GTDD_DATA_ROOT; None = dữ liệu của máy thợ) → (mã
    thoát, nhật ký). Mất việc giữa chừng → dừng cả cây."""
    from trung_tam import so_sach as SS
    cfg, _, _ = SS.error()
    env = {**os.environ, 'PYTHONIOENCODING': 'utf-8', cfg.STORE_BACKEND_ENV: 'local', 'PYTHONUNBUFFERED': '1'}
    if root is not None:                                 # vùng tạm (Bước 1, 4); goc None: dữ liệu của chính máy thợ (đổi tên — bộ nhớ đọc mã)
        env.update({cfg.DATA_ROOT_ENV: str(root), 'GTDD_DIA_BAN': locality_code})
    has = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == 'win32' else 0
    proc = subprocess.Popen([sys.executable, '-X', 'utf8', *command], cwd=str(PROJECT_ROOT), env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', creationflags=has)
    keep.on_lost.append(lambda: build_tree(proc))
    write = getattr(keep, 'write', None)                    # nhật ký chạy trực tiếp (GiuViec gửi dần lên máy chủ), bỏ đường dẫn vùng tạm như log_gon
    bo = [x for x in dict.fromkeys((str(root), str(root).replace('\\', '/')))] if root is not None else []
    row = []
    for d in proc.stdout:
        row.append(d)
        if write:
            for x in bo:
                d = d.replace(x, '')
            write(d)
        if new_row:
            new_row(d)
    proc.wait()
    return proc.returncode, ''.join(row)


PROGRESS_RE = re.compile(r'\[(\d+)/(\d+)\]')


CAP_WORKERS = 16                       # = may_tho.TRAN_WORKERS: "Hồ sơ xử lý song song" trang gửi kèm việc không vượt


def worker_count(ts, workers):
    """Số hồ sơ Bước 4 song song của một việc: trang gửi kèm (tham_so.workers — ô "Hồ sơ xử lý song song", 18/11/2026) thì theo đó, kẹp
    1…TRAN_WORKERS; không có thì --workers của máy thợ."""
    try:
        w = int(ts.get('workers') or 0)
    except (TypeError, ValueError):
        w = 0
    return max(1, min(w, CAP_WORKERS)) if w > 0 else workers


def step4_command(ts, workers):
    if ts.get('chi_tao_ra_soat'):                 # Chỉ tạo lại bảng rà soát: dựng bảng mới từ JSON hồ sơ của phiên, không OCR
        return [str(PROJECT_ROOT / 'scripts' / '4_ocr_processor.py'), '--dot', ts['ma_phien'], '--chi-tao-ra-soat']
    command = [str(PROJECT_ROOT / 'scripts' / '4_ocr_processor.py'), '--don-vi', ts['don_vi'], '--workers', str(worker_count(ts, workers))]
    if ts.get('loai') == 'ddk':
        command += ['--loai', 'ddk']
    if ts.get('ghi_de'):
        command.append('--ghi-de')
    if ts.get('ocr_lai'):
        command += ['--ocr-lai', *ts['ocr_lai']]
    if ts.get('ke_ca_da_lam'):
        command.append('--ke-ca-da-lam')
    if ts.get('sap_xep') is False:              # bỏ tích "Tự xếp hồ sơ vào thư mục riêng"
        command.append('--khong-sap-xep')
    return command


def run_step4(root, worker, ts, keep, workers):
    """Chạy Bước 4 không đổi trên vùng tạm; dòng "[i/N]" của nó thành tiến độ 10–88 % của việc."""
    def moi_dong(d):
        m = PROGRESS_RE.search(d)
        if m and int(m[2]):
            keep.report(10 + 78 * int(m[1]) / int(m[2]), f'OCR hồ sơ {m[1]}/{m[2]}')
    return run_script(step4_command(ts, workers), root, worker['ma_dia_ban'], keep, moi_dong)


# ------------------------------------------------------------------------------------------------------------ kiểm thứ máy chủ gửi
# Máy thợ là máy giữ dữ liệu thật: máy chủ bị chiếm không được mượn máy thợ chạy lệnh lạ hay đọc / ghi tệp ngoài vùng tạm (28/11/2026).
# Mọi thứ trong _tho.json qua kiem_goi TRƯỚC khi kéo tệp / chạy gì; bản Rust: rust/crates/tho/src/viec.rs (cùng thứ tự kiểm, cùng câu).
SCRIPT_ALLOW = {'xuat_ban_do.py': ('--bo', '--dgn', '--ghi-de', '--to')}     # script của kế hoạch (may_tho.plan) máy thợ chạy → cờ nhận
SHA256_RE = re.compile(r'[0-9a-f]{64}')
NAME_WINDOWS_HOLD = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}   # = config._WINDOWS_FORBIDDEN_NAMES


def strange_component(x):
    """Một thành phần đường dẫn (tên thư mục / tệp) máy thợ Windows không nhận: có ':' (ổ đĩa, luồng NTFS) hay ký tự điều khiển; chỉ
    gồm dấu chấm / khoảng trắng ('..', '.. ', '...', ' '); kết thúc bằng khoảng trắng (Win32 tự bỏ — tên ghi ra khác tên máy chủ
    gửi); tên thiết bị Windows kể cả có đuôi (CON, NUL.txt, COM1…). Tên có chữ mà kết thúc bằng dấu chấm hay bắt đầu bằng dấu cách vẫn
    nhận: thư mục hồ sơ quét đưa lên từ máy Mac / ZIP có thể mang tên như vậy, và Win32 chỉ đổi tên trong cùng thư mục."""
    return (any(c == ':' or ord(c) < 32 for c in x) or all(c == '.' or c.isspace() for c in x) or x[-1:].isspace()
            or x.split('.')[0].rstrip().upper() in NAME_WINDOWS_HOLD)


def in_area(root, path):
    """`goc / duong` của một đường dẫn máy chủ gửi; tuyệt đối, rỗng, có thành phần lạ (thanh_phan_la) → GoiLa."""
    from trung_tam.ho_so_quet import normalize_path
    s = str(path)
    try:
        if s.startswith(('/', '\\')) or any(strange_component(x) for x in re.split(r'[/\\]', s) if x not in ('', '.')):
            raise ValueError(s)
        normalize_path(s)
    except ValueError:
        raise StrangePackage(f'gói vùng tạm có đường dẫn lạ: {s}') from None
    return root / s


def check_package(root, worker, ts=None):
    """Kiểm _tho.json của gói vùng tạm → GoiLa ở thứ đầu tiên không nhận. `ts`: tham số của việc OCR (None: việc chạy script của kế
    hoạch — script phải có trong SCRIPT_CHO_PHEP, đối số chỉ gồm cờ của script đó, đường dẫn dưới thư mục địa bàn và giá trị trần)."""
    from trung_tam import may_tho as MT

    def mang(x, name):
        if not isinstance(x, list):
            raise StrangePackage(f'gói vùng tạm có tham số lạ: {name}')
        return x
    in_area(root, worker['ma_dia_ban'])
    for t in mang(worker['tep'], 'tep'):
        in_area(root, t['duong'])
        if not SHA256_RE.fullmatch(str(t['sha256'])):
            raise StrangePackage('gói vùng tạm có sha256 lạ')
    if ts is not None:
        if not isinstance(ts, dict):
            raise StrangePackage('gói vùng tạm có tham số lạ: tham_so')
        value = [ts[k] for k in ('don_vi', 'ma_phien') if ts.get(k)]
        for x in (worker['thu_muc_nguon'], worker['ma_phien'], *value):
            in_area(root, x)
        for x in (*value, *mang(ts.get('ocr_lai') or [], 'ocr_lai')):    # giá trị đứng sau cờ của Bước 4 không được thành cờ khác
            if str(x).startswith('-'):
                raise StrangePackage(f'gói vùng tạm có tham số lạ: {x}')
        return
    in_area(root, worker['thu_muc_dia_ban'])
    for x in mang(worker['day'], 'day'):
        in_area(root, x)
    has = SCRIPT_ALLOW.get(str(worker['script']))
    if has is None:
        raise StrangePackage(f'gói vùng tạm gọi chương trình lạ: {worker["script"]}')
    for a in map(str, mang(worker['doi_so'], 'doi_so')):
        if a.startswith('-'):
            is_ = a not in has
        elif MT.LOCALITY_PLACEHOLDER in a:
            is_ = not a.startswith(MT.LOCALITY_PLACEHOLDER + '/') or MT.LOCALITY_PLACEHOLDER in a[len(MT.LOCALITY_PLACEHOLDER):]
            if not is_:
                in_area(root, a[len(MT.LOCALITY_PLACEHOLDER) + 1:])
        else:
            is_ = '/' in a or '\\' in a or strange_component(a)
        if is_:
            raise StrangePackage(f'gói vùng tạm có tham số lạ: {a}')


# ------------------------------------------------------------------------------------------------------------ việc OCR
PACKAGE_ITEM_CAP = 50000
PACKAGE_EXTRACT_CAP = 2 * 1024 ** 3
PACKAGE_RATIO_CAP = 20   # #1029 hạ 30/12/2026: gói thật ~256 MB nén, giải nén vài trăm MB (tỉ lệ thật <3x)
PACKAGE_RATIO_FLOOR = 50 * 1024 * 1024   # chỉ xét tỷ lệ khi tổng giải nén vượt sàn này (gói nhỏ nén tốt là thường)


def extract(zip_path, target):
    # Gói hỏng / header khai cỡ sai (BadZipFile, EOF, zlib) là GoiLa — báo lỗi không thử lại,
    # thay vì lỗi chung thu_lai=True làm việc bomb/hỏng bị xếp lại mãi (#1029).
    try:
        _extract(zip_path, target)
    except (zipfile.BadZipFile, EOFError, RuntimeError, zlib.error) as e:
        raise StrangePackage(f'gói vùng tạm hỏng hoặc khai cỡ sai: {e}') from None


def _extract(zip_path, target):
    target = Path(target).resolve()
    with zipfile.ZipFile(zip_path) as z:
        item = z.infolist()
        total = sum(i.file_size for i in item)
        background = sum(i.compress_size for i in item) or 1
        if len(item) > PACKAGE_ITEM_CAP or total > PACKAGE_EXTRACT_CAP or (total / background > PACKAGE_RATIO_CAP and total > PACKAGE_RATIO_FLOOR):
            raise StrangePackage('gói vùng tạm quá lớn hoặc nghi zip bomb')
        already_replace = set()
        for info in item:
            name = info.filename
            p = in_area(target, name).resolve()
            if target not in p.parents and p != target:
                raise StrangePackage(f'gói vùng tạm có đường dẫn lạ: {name}')
            # #1029: như ingest.check_zip — mục symlink không được thành tệp thường
            # mang nội dung đích, tên trùng không phân biệt hoa/thường không ghi đè
            # nhau trên Windows; xét trước khi ghi bất kỳ tệp nào.
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise StrangePackage(f'gói vùng tạm có symlink: {name}')
            if not info.is_dir():
                key = name.replace('\\', '/').strip('/').lower()
                if key in already_replace:
                    raise StrangePackage(f'gói vùng tạm có tên trùng (không phân biệt hoa thường): {name}')
                already_replace.add(key)
        already_write = 0
        for info in item:
            p = in_area(target, info.filename).resolve()
            if info.is_dir():
                p.mkdir(parents=True, exist_ok=True)
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as source, open(p, 'wb') as out:
                while True:
                    chunk = source.read(1024 * 1024)
                    if not chunk:
                        break
                    already_write += len(chunk)
                    if already_write > PACKAGE_EXTRACT_CAP:
                        raise StrangePackage('gói vùng tạm giải nén vượt trần')
                    out.write(chunk)


def read_tables(batch):
    """{tên bảng: {ID dòng: dòng}} mọi bảng rà soát ngay trong thư mục phiên (tên theo máy chủ: bảng chính là ra_soat.xlsx)."""
    from trung_tam import ra_soat as RS
    _, review = RS.error()
    import config
    out = {}
    for f in config.review_tables(batch):
        out[config.table_key(f.name)] = {str(d.get('_id') or ''): d for d in review.read_review(f, full=True)}
    return out


def change_table(before, after, replace):
    """Phần khác nhau của các bảng sau Bước 4 → {tên: {them: [dòng json], sua: [{truoc, sau}]}}. thay: Ép chạy lại — mọi dòng là dòng mới."""
    from trung_tam import may_tho as MT
    from trung_tam import ra_soat as RS
    out = {}
    for name, row in after.items():
        old = {} if replace else before.get(name, {})
        add = [RS.row_to_json(d) for i, d in row.items() if i and i not in old]
        edit = [{'truoc': RS.row_to_json(old[i]), 'sau': RS.row_to_json(d)} for i, d in row.items()
               if i in old and MT._flatten_row(old[i]) != MT._flatten_row(d)]
        if add or edit:
            out[name] = {'them': add, 'sua': edit}
    return out


def folder_image(folder):
    """{đường dẫn tương đối: (cỡ, giờ sửa)} mọi file trong thư mục (bỏ file ẩn)."""
    from trung_tam.day_len import list_source
    return {d: (f.stat().st_size, f.stat().st_mtime_ns) for d, f in list_source(folder).items()}


def error_message(log, root):
    from trung_tam import bo_chay
    return bo_chay.error_message(log, root).replace('Bước 5', 'Bước 4')


def run_ocr(server, job, keep, count_store, workers=4, folder_temp=None, run=run_step4):
    """Làm một việc `ocr` đã nhận → 'xong' | 'loi'. MatViec / LoiMayChu nổi lên cho vòng ngoài."""
    from trung_tam import day_len
    from trung_tam import so_sach as SS
    cfg, _, _ = SS.error()
    ts = job['tham_so']
    start = time.time()
    with tempfile.TemporaryDirectory(prefix='banin_tho_', dir=folder_temp) as temp:
        root = Path(temp) / 'goc'
        keep.report(1, 'Đang tải vùng tạm từ máy chủ')
        keep.extend_lease_now()
        call = Path(temp) / 'goi.zip'
        server.download(f'/api/v1/tho/viec/{job["id"]}/goi?lan_nhan={job["lan_nhan"]}', call)
        extract(call, root)
        call.unlink()
        worker = json.loads((root / '_tho.json').read_text(encoding='utf-8'))
        ts = worker.get('tham_so') or ts                   # tham số máy chủ đã chuẩn hóa (việc do Tiếp nhận / Nhập đơn xếp)
        check_package(root, worker, ts)
        for i, t in enumerate(worker['tep'], 1):
            if keep.lost.is_set():
                raise LostJob('mất việc lúc kéo tệp')
            target = in_area(root, t['duong'])
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(count_store.get(server, t['sha256'], t['co']), target)
            if i % 20 == 0:
                keep.report(1 + 8 * i / len(worker['tep']), f'Đang kéo hồ sơ quét {i}/{len(worker["tep"])}')
        source = in_area(root, worker['thu_muc_nguon'])
        image_source = folder_image(source)
        dd = cfg.paths(root, worker['ma_dia_ban'])
        batch = cfg.batch_folder(worker['ma_phien'], batch_dir=dd['BATCH_DIR'])['BATCH']
        table_before = read_tables(batch)
        json_before = {p.relative_to(batch).as_posix(): hash_file(p) for p in batch.glob('ho_so/*/*.json')} if batch.is_dir() else {}
        tk = batch / 'tong_ket.json'
        tk_before = tk.read_bytes() if tk.is_file() else None
        keep.report(10, 'Đang chạy Bước 4')
        keep.extend_lease_now()
        code_exit, log_value = run(root, worker, ts, keep, workers)
        if keep.lost.is_set():
            raise LostJob('mất việc lúc chạy Bước 4')
        log_compact = (log_value or '').replace(str(root), '').replace(str(root).replace('\\', '/'), '')[-KEEP_LOG:]
        json_after = {p.relative_to(batch).as_posix(): hash_file(p) for p in batch.glob('ho_so/*/*.json')} if batch.is_dir() else {}
        change_json = [k for k, h in json_after.items() if json_before.get(k) != h]
        tk_after = tk.read_bytes() if tk.is_file() else None
        if code_exit != 0 and tk_after == tk_before and not change_json:
            server.report_error(job, error_message(log_value, root), {'nhat_ky': log_compact, 'ma_thoat': code_exit})
            return 'loi'
        if not batch.is_dir():                            # không có hồ sơ mới và phiên chưa có gì: Bước 4 không tạo phiên
            server.done(job, {'ma_thoat': code_exit, 'nhat_ky': log_compact, 'khong_co_ho_so_moi': True, 'may': socket.gethostname(),
                        'giay': round(time.time() - start)})
            return 'xong'
        # --- đẩy kết quả: tổng kết + hồ sơ đổi, rồi bảng + nguồn + báo xong trong một lệnh
        keep.report(90, 'Đang đẩy kết quả lên máy chủ')
        keep.extend_lease_now()
        error_day = []

        def thu(item, function):
            try:
                return function()
            except day_len.CannotPush as e:
                error_day.append(f'{item}: {e}')
                raise ServerError(f'{item}: {e}') from None
        read = lambda name: json.loads((batch / name).read_text(encoding='utf-8')) if (batch / name).is_file() else None   # noqa: E731
        ocr_session = thu('phiên', lambda: server.send('PUT', f'/api/v1/nhap/dia-ban/{worker["dia_ban_id"]}/phien-ocr/{worker["ma_phien"]}', json={}))
        dossier = None
        if change_json:
            only_code = {str(json.loads((batch / k).read_text(encoding='utf-8')).get('ma_ho_so') or '').strip() for k in change_json}
            dossier = day_len.push_dossier(server.send, ocr_session['id'], batch, f'phiên {worker["ma_phien"]}', thu, only_code=only_code, in_ra=log.info)
        table = change_table(table_before, read_tables(batch), bool(ts.get('ghi_de')) and bool(table_before))
        # --- thư mục nguồn: Bước 4 sắp xếp / ghép ảnh / đặt mã đơn → máy chủ áp phần khác
        image_after = folder_image(source)
        sha_source = {}
        for d, m in image_after.items():
            sha_source[d] = worker['nguon'][d] if image_source.get(d) == m and d in worker['nguon'] else hash_file(source / d)
        bo = [{'duong': d, 'sha256': s} for d, s in worker['nguon'].items() if sha_source.get(d) != s]
        add = [{'duong': d, 'sha256': s, 'co': image_after[d][0]} for d, s in sha_source.items() if worker['nguon'].get(d) != s]
        if add:
            day_len.download_missing_file(server.send, {t['sha256']: source / t['duong'] for t in add}, 'hồ sơ quét', thu)
        result = {'ma_thoat': code_exit, 'canh_bao': error_message(log_value, root) if code_exit else '', 'nhat_ky': log_compact,
                   'ho_so': dossier, 'may': socket.gethostname(), 'giay': round(time.time() - start)}
        server.call('POST', f'/api/v1/tho/viec/{job["id"]}/ocr-xong', replay_lock=str(uuid.uuid4()), json={
            'lan_nhan': job['lan_nhan'], 'manifest': read('manifest.json'), 'tong_ket': read('tong_ket.json'),
            'thay_bang': bool(ts.get('ghi_de')) and bool(table_before), 'bang': table, 'nguon': {'bo': bo, 'them': add}, 'ket_qua': result})
        return 'xong'


def run_change_number(root, worker, ts, keep, workers):
    """Chạy script của kế hoạch (scripts/<script> + đối số, DAT thay bằng thư mục địa bàn trong vùng tạm)."""
    from trung_tam import may_tho as MT
    if worker['script'] not in SCRIPT_ALLOW:            # lam_buoc đã kiểm cả gói (kiem_goi); chặn lại ngay chỗ chạy
        raise StrangePackage(f'gói vùng tạm gọi chương trình lạ: {worker["script"]}')
    folder = str(in_area(root, worker['thu_muc_dia_ban']))
    change_number = [a.replace(MT.LOCALITY_PLACEHOLDER, folder) for a in worker['doi_so']]
    keep.report(15, f'Đang chạy {worker["script"]}')
    return run_script([str(PROJECT_ROOT / 'scripts' / worker['script']), *change_number], root, worker['ma_dia_ban'], keep)


def run_step(server, job, keep, count_store, workers=4, folder_temp=None, run=run_change_number):
    """Làm một việc chạy script trên cây tệp của địa bàn (Bước 1…) → 'xong' | 'loi': kéo gói + file theo kế hoạch, chạy script không đổi,
    đẩy file mới / đổi trong phạm vi kết quả (máy chủ ghi, xung đột thì sang tên khác)."""
    from trung_tam import day_len
    start = time.time()
    with tempfile.TemporaryDirectory(prefix='banin_tho_', dir=folder_temp) as temp:
        root = Path(temp) / 'goc'
        keep.report(1, 'Đang tải vùng tạm từ máy chủ')
        keep.extend_lease_now()
        call = Path(temp) / 'goi.zip'
        server.download(f'/api/v1/tho/viec/{job["id"]}/goi?lan_nhan={job["lan_nhan"]}', call)
        extract(call, root)
        call.unlink()
        worker = json.loads((root / '_tho.json').read_text(encoding='utf-8'))
        check_package(root, worker)
        for t in worker['tep']:
            target = in_area(root, t['duong'])
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(count_store.get(server, t['sha256'], t['co']), target)
        folder = in_area(root, worker['thu_muc_dia_ban'])
        code_exit, log_value = run(root, worker, worker['tham_so'], keep, workers)
        if keep.lost.is_set():
            raise LostJob('mất việc lúc chạy script')
        log_compact = (log_value or '').replace(str(root), '').replace(str(root).replace('\\', '/'), '')[-KEEP_LOG:]
        result = []
        for progress_sheet in worker['day']:
            root_day = in_area(folder, progress_sheet)
            for f in sorted(root_day.rglob('*')) if root_day.is_dir() else ():
                if not f.is_file() or f.suffix.lower() in ('.tmp', '.tam') or f.name.startswith(('~$', '.')):
                    continue
                path = f.relative_to(folder).as_posix()
                if any(fnmatch.fnmatch(path, m) for m in worker.get('bo_qua') or ()):
                    continue
                sha = hash_file(f)
                if worker['truoc'].get(path) != sha:
                    result.append((path, sha, f))
        if code_exit != 0 and not result:
            from trung_tam import may_tho as MT
            server.report_error(job, error_message(log_value, root).replace('Bước 4', 'Bước'),       # dong_loi: ≤ 3 dòng ✗ cuối cho khung kết quả của trang
                       {'nhat_ky': log_compact, 'ma_thoat': code_exit, 'dong_loi': MT.log_summary(log_compact)['dong_loi']})
            return 'loi'
        keep.report(90, 'Đang đẩy kết quả lên máy chủ')
        keep.extend_lease_now()

        def thu(item, function):
            try:
                return function()
            except day_len.CannotPush as e:
                raise ServerError(f'{item}: {e}') from None
        day_len.download_missing_file(server.send, {sha: f for _, sha, f in result}, 'kết quả', thu)
        server.call('POST', f'/api/v1/tho/viec/{job["id"]}/tep-xong', replay_lock=str(uuid.uuid4()), json={
            'lan_nhan': job['lan_nhan'], 'tep': [{'duong': d, 'sha256': sha, 'truoc': worker['truoc'].get(d)} for d, sha, _ in result],
            'ket_qua': {'ma_thoat': code_exit, 'canh_bao': error_message(log_value, root).replace('Bước 4', 'Bước') if code_exit else '',
                        'nhat_ky': log_compact, 'may': socket.gethostname(), 'giay': round(time.time() - start)}})
        return 'xong'


# ------------------------------------------------------------------------------------------------------------ tên máy + 9router
SECONDS_COUNT_9_ROUTER = 60                   # kiem_ket_noi gọi tối đa mỗi phút một lần (hỏi việc 10 giây một lần)
_COUNT_9_ROUTER = {'luc': None, 'kq': None}


def check_9router():
    """9router (model OCR) của máy này trả lời không — llm_ocr.check_connection (GET /models, không gửi ảnh), đệm GIAY_DEM_9ROUTER giây →
    {'ok', 'ly_do'} (lý do ngắn)."""
    now = time.monotonic()
    if _COUNT_9_ROUTER['luc'] is not None and now - _COUNT_9_ROUTER['luc'] < SECONDS_COUNT_9_ROUTER:
        return _COUNT_9_ROUTER['kq']
    try:
        from trung_tam import so_sach as SS
        SS.error()
        from ocr import llm_ocr
        ok, message = llm_ocr.check_connection()
    except Exception as e:                          # noqa: BLE001 — kiểm không được thì báo chưa sẵn sàng, không làm hỏng vòng nhận việc
        ok, message = False, f'không kiểm được ({type(e).__name__})'
    _COUNT_9_ROUTER.update(luc=now, kq={'ok': bool(ok), 'ly_do': '' if ok else str(message)[:300]})
    return _COUNT_9_ROUTER['kq']


def machine_name():
    """Tên máy này như app Bá Nin đọc (lệnh `ten_may` của vỏ app — COMPUTERNAME trên Windows) và tên DNS → {'ten_may', 'ten_may_nb'}."""
    return {'ten_may': socket.gethostname()[:100], 'ten_may_nb': (os.environ.get('COMPUTERNAME') or '')[:100]}


def machine_status(all_kind):
    """Thứ máy thợ báo kèm mỗi lần hỏi việc: tên máy + 9router (chỉ khi máy này nhận việc OCR / đọc mã)."""
    return {**machine_name(), **({'llm': check_9router()} if {'ocr', 'doi_ten_doc'} & set(all_kind) else {})}


# ------------------------------------------------------------------------------------------------------------ đổi tên theo mã GCN
RENAME_FOLDER = {}                    # tên thư mục gốc → đường dẫn trên máy thợ (--thu-muc-doi-ten); vong() đặt
OWNER_INFO = {}                                # máy thợ này: {'thiet_bi_id', 'nguoi_id'} (GET /toi lúc chạy) — kiểm việc thư mục bất kỳ


def rename_roots(path):
    """[đường dẫn] → {tên hiện trên app: Path}: tên là tên thư mục, trùng thì thêm " (2)"…"""
    out = {}
    for d in path:
        p = Path(d).resolve()
        name, n = p.name or str(p), 1
        while name in out:
            n += 1
            name = f'{p.name} ({n})'
        out[name] = p
    return out


def _pdf_count(folder):
    try:
        return sum(1 for f in folder.iterdir() if f.is_file() and f.suffix.lower() == '.pdf')
    except OSError:
        return 0


def list_rename(all_root):
    """Thư mục gốc + thư mục con một cấp (bỏ thư mục ẩn / _trung / _goc) kèm số PDF — báo lên máy chủ cho app chọn."""
    out = []
    for name, p in all_root.items():
        try:
            remaining = sorted(x for x in p.iterdir() if x.is_dir() and not x.name.startswith(('.', '_')))
        except OSError:
            remaining = []
        out.append({'goc': name, 'so_pdf': _pdf_count(p), 'con': [{'ten': x.name, 'so_pdf': _pdf_count(x)} for x in remaining[:2000]]})
    return out


def report_info(server, all_kind):
    # 28/11/2026: máy nhận day_len báo thêm các địa bàn nó có data/ — máy chủ chỉ giao việc đẩy cho máy có địa bàn đó (may_tho_day_len)
    add = {'dia_ban': machine_localities()[:200]} if KIND_PUSH_UP in all_kind else {}
    try:
        server.call('PUT', '/api/v1/tho/thong-tin', json={'loai': list(all_kind), 'thu_muc_doi_ten': list_rename(RENAME_FOLDER), **machine_name(),
                                                    **add})
    except ServerError as e:
        log.warning('báo thông tin máy thợ không được: %s', e)


def job_folder(ts, job=None):
    """Thư mục của việc đổi tên trên máy này; ngoài thư mục gốc đã khai / không có → ValueError (câu cho người dùng).
    Việc mang `paths` (thư mục BẤT KỲ trên máy — 18/11/2026, chỉ quản trị viên xếp): máy thợ tự kiểm, không tin máy chủ — chỉ nhận khi
    việc nhắm đúng máy này và do CHÍNH chủ máy thợ xếp (v.nguoi_tao_id = người sở hữu khóa thợ, GET /toi lúc chạy), đường dẫn tuyệt đối,
    là thư mục có thật."""
    if ts.get('duong_dan'):
        if not OWNER_INFO or job is None or job.get('nguoi_tao_id') != OWNER_INFO.get('nguoi_id') or ts.get('may_tho') != OWNER_INFO.get('thiet_bi_id'):
            raise ValueError('Máy thợ này chỉ nhận thư mục ngoài thư mục đã khai khi chính chủ máy thợ xếp việc')
        p = Path(str(ts['duong_dan']))
        if not p.is_absolute():
            raise ValueError('Đường dẫn thư mục phải đầy đủ')
        p = p.resolve()
        if not p.is_dir():
            raise ValueError(f'Không thấy thư mục "{ts["duong_dan"]}" trên máy này')
        return p
    root = RENAME_FOLDER.get(ts.get('goc'))
    if root is None:
        raise ValueError(f'Máy thợ này không còn khai thư mục "{ts.get("goc")}"')
    p = (root / ts['thu_muc']).resolve() if ts.get('thu_muc') else root
    if p != root and root not in p.parents:
        raise ValueError('Thư mục nằm ngoài thư mục gốc đã khai')
    if not p.is_dir():
        raise ValueError(f'Không thấy thư mục "{ts.get("thu_muc") or ts.get("goc")}" trên máy thợ')
    return p


def run_rename(server, job, keep, count_store, workers=4, folder_temp=None, run=None):
    """Việc `doi_ten_doc` (đọc mã → kế hoạch + ảnh cắt dòng mã lên kho tệp) hoặc `doi_ten_doi` (đổi tên theo kế hoạch người dùng đã duyệt)
    trên thư mục nằm ở máy thợ → 'xong' | 'loi'."""
    from trung_tam import day_len
    ts, start = job['tham_so'], time.time()
    try:
        p = job_folder(ts, job)
    except ValueError as e:
        server.report_error(job, f'{e}.')
        return 'loi'
    with tempfile.TemporaryDirectory(prefix='banin_tho_', dir=folder_temp) as temp:
        temp = Path(temp)
        out = temp / 'ra.json'
        command = ['-m', 'trung_tam.tho_doi_ten', 'doc' if job['loai'] == 'doi_ten_doc' else 'doi', '--thu-muc', str(p), '--ra', str(out)]
        command += ['--gcn'] if ts.get('gcn') else []
        if job['loai'] == 'doi_ten_doc':
            command += ['--song-song', str(ts.get('song_song') or 1)] + (['--llm'] if ts.get('llm') else []) + (['--doc-lai'] if ts.get('doc_lai') else [])
            keep.report(2, 'Đang đọc mã')
        else:
            (temp / 'sua.json').write_text(json.dumps(ts.get('sua') or {}, ensure_ascii=False), encoding='utf-8')
            command += ['--sua', str(temp / 'sua.json')]
            keep.report(5, 'Đang đổi tên')
        keep.extend_lease_now()

        def new_row(d):
            m = PROGRESS_RE.search(d)
            if m and int(m[2]):
                keep.report(2 + 88 * int(m[1]) / int(m[2]), f'Đọc mã {m[1]}/{m[2]} file')
        code_exit, log_value = (run or run_script)(command, None, '', keep, new_row)
        if keep.lost.is_set():
            raise LostJob('mất việc lúc chạy đổi tên')
        log_compact = (log_value or '').replace(str(p), '<thư mục>')[-KEEP_LOG:]
        if code_exit != 0 or not out.is_file():
            server.report_error(job, error_message(log_value, temp).replace('Bước 4', 'Đổi tên'), {'nhat_ky': log_compact, 'ma_thoat': code_exit})
            return 'loi'
        result = json.loads(out.read_text(encoding='utf-8'))
        if result.get('ke_hoach'):                          # ảnh cắt dòng mã → kho tệp; dòng kế hoạch giữ sha256 thay base64 (việc đổi tên trả kế hoạch SAU khi đổi)
            import base64
            image = {}
            for d in result['ke_hoach']:
                if d.get('anh'):
                    b = base64.b64decode(d['anh'])
                    sha = hashlib.sha256(b).hexdigest()
                    f = temp / f'{sha}.jpg'
                    f.write_bytes(b)
                    image[sha], d['anh'] = f, sha
            keep.report(92, 'Đang gửi kế hoạch lên máy chủ')

            def thu(item, function):
                try:
                    return function()
                except day_len.CannotPush as e:
                    raise ServerError(f'{item}: {e}') from None
            day_len.download_missing_file(server.send, image, 'ảnh mã', thu)
        server.done(job, {**result, 'thu_muc': ts.get('duong_dan') or '/'.join(x for x in (ts.get('goc'), ts.get('thu_muc')) if x), 'nhat_ky_chay': log_compact,
                    'may': socket.gethostname(), 'giay': round(time.time() - start)})
        return 'xong'


# ------------------------------------------------------------------------------------------------------------ đẩy dữ liệu (day_len)
KIND_PUSH_UP = 'day_len'                # = may_tho.LOAI_DAY_LEN
LOCALITY_CODE_RE = re.compile(r'[a-z0-9_]+/[a-z0-9_]+')      # = quan_tri.doc_dia_ban_may


def machine_localities(root=None):
    """Mã các địa bàn máy này có dữ liệu (data/<tỉnh>/<xã>/thon.json) → ['tỉnh/xã', …] đã xếp."""
    return sorted(ma for f in (root or PROJECT_ROOT).glob('data/*/*/thon.json')
                  if f.is_file() and LOCALITY_CODE_RE.fullmatch(ma := f'{f.parent.parent.name}/{f.parent.name}'))


def has_machine_data(root=None):
    """Máy này có thư mục data/ với ít nhất một địa bàn (data/<tỉnh>/<xã>/thon.json) — máy quản trị: chỉ khi đó máy thợ mặc định nhận
    việc `day_len` (máy thợ khác không có gì để đẩy)."""
    return bool(machine_localities(root))


def run_push_up(server, job, keep, count_store, workers=4, folder_temp=None, run=None):
    """Việc `day_len` (28/11/2026 — nút Đẩy dữ liệu từ máy quản trị ở trang Tiến độ, hoặc máy chủ tự xếp sau Bước 1): chạy
    `python -m trung_tam.day_len <mã> --may-chu <máy chủ này> --keo-khai-bao` trên data/ của CHÍNH máy này, bằng phiên app Bá Nin đã đăng
    nhập ở máy (trung_tam/day_len.py tự đọc) — máy thợ tự dựng lệnh, máy chủ chỉ gửi mã địa bàn. → 'xong' | 'loi'. Lượt đẩy có mục không
    đẩy được (mã thoát 1 sau dòng "Xong: N mục không đẩy được.") vẫn là xong kèm canh_bao. Chỉ nhận mã có data/<mã>/thon.json (thư mục
    như data/templates/excel trong git không phải địa bàn — lệnh đẩy sẽ ghi dia_ban.json / thon.json vào đó). tham_so.bo_qua_ban_do (việc
    máy chủ tự xếp sau Bước 1): thêm --bo-qua-ban-do — không đẩy bản đồ của máy, tránh thay tờ vừa đọc DGN trên web."""
    ts, start = job['tham_so'] or {}, time.time()
    ma = str(ts.get('ma') or '')
    if not LOCALITY_CODE_RE.fullmatch(ma):
        raise StrangePackage(f'mã địa bàn lạ: {ma}')
    if not (PROJECT_ROOT / 'data' / ma / 'thon.json').is_file():
        server.report_error(job, f'Máy thợ này ({socket.gethostname()}) không có dữ liệu của địa bàn {ma} (data/{ma}/) — chạy lệnh đẩy ở máy quản trị '
                      'có dữ liệu đó.')
        return 'loi'
    server_url = OWNER_INFO.get('may_chu') or str(server.http.base_url).rstrip('/')
    keep.report(5, 'Đang đẩy dữ liệu lên máy chủ')
    keep.extend_lease_now()
    command = ['-m', 'trung_tam.day_len', ma, '--may-chu', server_url, '--keo-khai-bao', *(['--bo-qua-ban-do'] if ts.get('bo_qua_ban_do') else [])]
    code_exit, log_value = (run or run_script)(command, None, ma, keep)
    if keep.lost.is_set():
        raise LostJob('mất việc lúc đẩy dữ liệu')
    log_compact = (log_value or '')[-KEEP_LOG:]
    row = [d.strip() for d in (log_value or '').splitlines() if d.strip()]
    error = [d.lstrip('✗ ').strip() for d in row if d.startswith('✗')]
    done = next((d for d in reversed(row) if d.startswith('Xong:')), '')
    if code_exit != 0 and not done:
        message = (error or row or ['Lệnh đẩy dừng giữa chừng mà không báo lý do — xem nhật ký máy thợ.'])[-1]
        server.report_error(job, f'Đẩy dữ liệu không được: {message}'[:1000], {'nhat_ky': log_compact, 'ma_thoat': code_exit})
        return 'loi'
    server.done(job, {'ma_thoat': code_exit, 'canh_bao': f'{done} {"; ".join(error[-3:])}'.strip() if code_exit else '', 'nhat_ky': log_compact,
                'may': socket.gethostname(), 'giay': round(time.time() - start)})
    return 'xong'


HANDLERS = {'ocr': run_ocr, 'doc_ban_do': run_step, 'doi_ten_doc': run_rename, 'doi_ten_doi': run_rename, KIND_PUSH_UP: run_push_up}
OLD_KIND_SET = ('buoc_1',)                # loại máy thợ từng làm, nay máy chủ làm: --loai của tác vụ cũ còn ghi thì bỏ qua


def run_one_job(server, job, count_store, workers=4, folder_temp=None, work=None, pause_extend_lease=PAUSE_EXTEND_LEASE):
    """Làm việc `v` vừa nhận → 'xong' | 'loi' | 'mat_viec'. Lỗi không lường trước → báo lỗi (thử lại được) để việc không treo."""
    work = work or HANDLERS[job['loai']]
    log.info('nhận việc %s (%s, lần %s): %s', job['id'], job['loai'], job['lan_nhan'], job.get('tham_so'))
    with HeldJob(server, job, pause_extend_lease) as keep:
        try:
            result = work(server, job, keep, count_store, workers=workers, folder_temp=folder_temp)
        except LostJob as e:
            log.warning('việc %s: mất việc (%s) — bỏ kết quả', job['id'], e)
            return 'mat_viec'
        except StrangePackage as e:
            log.warning('việc %s: từ chối (%s)', job['id'], e)
            try:
                server.report_error(job, f'Máy thợ từ chối việc này ({e}) — cập nhật máy thợ cho khớp máy chủ; vẫn lỗi thì báo quản trị viên.')
            except (LostJob, ServerError):
                pass
            return 'loi'
        except Exception as e:                          # noqa: BLE001 — việc không được treo ở "đang làm"
            log.exception('việc %s lỗi', job['id'])
            message = (f'Máy thợ không đẩy được kết quả lên máy chủ ({e}) — việc sẽ được làm lại.' if isinstance(e, ServerError)
                   else 'Máy thợ gặp lỗi khi làm việc này — báo quản trị viên xem nhật ký máy thợ.')
            try:
                server.report_error(job, message, retry=True)
            except (LostJob, ServerError):
                pass
            return 'loi'
    log.info('việc %s: %s', job['id'], result)
    return result


# ------------------------------------------------------------------------------------------------------------ vòng nhận việc
def source_code_stamp():
    """Dấu của mã nguồn đang chạy (giờ sửa các file .py của trung_tam/ và scripts/) — đổi sau git pull."""
    h = hashlib.sha256()
    for folder in ('trung_tam', 'trung_tam/routers', 'scripts', 'scripts/ocr', 'scripts/ban_do'):
        for f in sorted((PROJECT_ROOT / folder).glob('*.py')):
            h.update(f'{f.name}{f.stat().st_mtime_ns}'.encode())
    return h.hexdigest()


def loop(server, all_kind, count_store, workers=4, one_time=False, paused=10, folder_temp=None, build=None):
    """Vòng nhận việc → mã thoát (0: hết việc với --mot-lan / dừng; 3: mã nguồn đã đổi)."""
    first = source_code_stamp()
    build = build or threading.Event()
    report_info(server, all_kind)
    time_report = time.monotonic()
    while not build.is_set():
        if time.monotonic() - time_report > 300:            # thư mục đổi tên thêm / bớt: app thấy sau tối đa 5 phút
            report_info(server, all_kind)
            time_report = time.monotonic()
        try:
            job = server.receive(all_kind, machine=machine_status(all_kind))
        except ServerError as e:
            log.warning('hỏi việc không được: %s', e)
            if one_time:
                return 1
            build.wait(paused * 3)
            continue
        if job is None:
            if one_time:
                return 0
            if source_code_stamp() != first:
                log.info('mã nguồn đã đổi — thoát để nạp bản mới')
                return CODE_EXIT_CHANGE_CODE
            build.wait(paused)
            continue
        run_one_job(server, job, count_store, workers, folder_temp)
    return 0


def _machine_folder():
    return Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'BaNin' / 'tho'


def keep_one_copy(server):
    """Khóa file để một máy chỉ chạy một bản máy thợ cho một máy chủ → đối tượng file (giữ tới hết tiến trình) hoặc None khi đã có bản khác."""
    p = _machine_folder() / f'{hashlib.sha256(server.encode()).hexdigest()[:12]}.khoa'
    p.parent.mkdir(parents=True, exist_ok=True)
    f = open(p, 'a+b')                                  # noqa: SIM115 — giữ mở suốt tiến trình
    try:
        if sys.platform == 'win32':
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def create_server(server, string):
    import httpx
    return Server(httpx.Client(base_url=server, headers={'Authorization': f'Bearer {string}'},
                               timeout=httpx.Timeout(60, read=900), limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)))


def lock_target(server):
    return f'khoa tho {server}.BaNin'


def try_write_cred(server):
    """Windows Credential Manager của tài khoản này ghi được không: ghi rồi xóa một mục thử (không đụng mục khóa thợ đang có) — dang-ky
    hỏi TRƯỚC khi xin máy chủ cấp khóa, để không tạo thiết bị máy thợ rồi mất khóa."""
    from trung_tam import day_len
    target = f'thu ghi {server}.BaNin'
    if not day_len.write_cred(target, 'thu', 'tho'):
        return False
    day_len._credential()[1].CredDeleteW(target, 1, 0)
    return True


# ------------------------------------------------------------------------------------------------------------ chạy nền (Task Scheduler)
TASK_NAME = r'\BaNin\May tho'
MAX_LOG = 10 * 1024 * 1024
PAUSE_ON_ERROR = 60


def log_file():
    return _machine_folder() / 'nhat_ky.txt'


def _job_kill_on_close():
    """Windows: Job Object có JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE — tiến trình gắn vào (và con cháu của nó) bị dừng khi vỏ chết / bị
    Task Scheduler dừng, không để máy thợ mồ côi giữ việc. → hàm gắn(pid) (không làm gì ngoài Windows / khi không tạo được job)."""
    if sys.platform != 'win32':
        return lambda pid: None
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.OpenProcess.restype = wintypes.HANDLE

    class GioiHan(ctypes.Structure):
        _fields_ = [('a', ctypes.c_int64), ('b', ctypes.c_int64), ('LimitFlags', wintypes.DWORD), ('c', ctypes.c_size_t),
                    ('d', ctypes.c_size_t), ('e', wintypes.DWORD), ('f', ctypes.c_size_t), ('g', wintypes.DWORD), ('h', wintypes.DWORD)]

    class GioiHanMoRong(ctypes.Structure):
        _fields_ = [('co_ban', GioiHan), ('io', ctypes.c_uint64 * 6), ('i', ctypes.c_size_t), ('j', ctypes.c_size_t),
                    ('k', ctypes.c_size_t), ('l', ctypes.c_size_t)]
    job = k32.CreateJobObjectW(None, None)
    gh = GioiHanMoRong()
    gh.co_ban.LimitFlags = 0x2000                                  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not job or not k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(gh), ctypes.sizeof(gh)):
        return lambda pid: None

    def gan(pid):
        h = k32.OpenProcess(0x0101, False, pid)                    # PROCESS_SET_QUOTA | PROCESS_TERMINATE
        if h:
            k32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(h))
            k32.CloseHandle(wintypes.HANDLE(h))
    return gan


def keep_running(argv_run, pause_on_error=PAUSE_ON_ERROR, build=None):
    """Vỏ chạy nền (Task Scheduler gọi bằng pythonw — không cửa sổ): chạy `python -m trung_tam.tho chay …` không cửa sổ, nhật ký ghi nối
    vào %LOCALAPPDATA%\\BaNin\\tho\\nhat_ky.txt (quá 10 MB thì đổi sang nhat_ky.1.txt); tiến trình thoát mã 3 (mã nguồn đổi) thì chạy
    lại ngay, mã khác (mất mạng lúc khởi động, khóa bị thu hồi…) thì chạy lại sau 60 giây."""
    build = build or threading.Event()
    python = Path(sys.executable)
    if python.name.lower() == 'pythonw.exe' and (python.parent / 'python.exe').is_file():
        python = python.parent / 'python.exe'
    has = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
    nk = log_file()
    nk.parent.mkdir(parents=True, exist_ok=True)
    attach = _job_kill_on_close()
    while not build.is_set():
        if nk.is_file() and nk.stat().st_size > MAX_LOG:
            os.replace(nk, nk.with_suffix('.1.txt'))
        with open(nk, 'ab') as f:
            remaining = subprocess.Popen([str(python), '-X', 'utf8', '-m', 'trung_tam.tho', 'chay', *argv_run], cwd=str(PROJECT_ROOT),
                                   stdout=f, stderr=subprocess.STDOUT, creationflags=has, env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
            attach(remaining.pid)
            ma = remaining.wait()
        if ma != CODE_EXIT_CHANGE_CODE:
            build.wait(pause_on_error)
    return 0


def task_xml(command, participate_number, folder):
    """Định nghĩa tác vụ Task Scheduler: chạy khi người dùng này đăng nhập, không giới hạn thời gian (mặc định của schtasks là 72 giờ),
    vẫn chạy khi máy xách tay dùng pin, tự chạy lại nếu lỗi."""
    from xml.sax.saxutils import escape
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Máy thợ Bá Nin: nhận việc OCR / bản đồ từ máy chủ trung tâm (python -m trung_tam.tho)</Description></RegistrationInfo>
  <Triggers><LogonTrigger><Enabled>true</Enabled><UserId>{escape(os.environ.get('USERDOMAIN', ''))}\\{escape(os.environ.get('USERNAME', ''))}</UserId></LogonTrigger></Triggers>
  <Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure>
    <StartWhenAvailable>true</StartWhenAvailable>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author"><Exec><Command>{escape(command)}</Command><Arguments>{escape(participate_number)}</Arguments><WorkingDirectory>{escape(folder)}</WorkingDirectory></Exec></Actions>
</Task>
"""


def install_autostart(argv_run):
    """Đăng ký tác vụ Task Scheduler "BaNin\\May tho" chạy vỏ giu-chay bằng pythonw khi đăng nhập Windows, rồi chạy nó ngay."""
    if sys.platform != 'win32':
        raise SystemExit('Tự chạy bằng Task Scheduler chỉ có trên Windows.')
    py = Path(sys.executable)
    pyw = py.with_name('pythonw.exe') if py.with_name('pythonw.exe').is_file() else py
    participate_number = subprocess.list2cmdline(['-X', 'utf8', '-m', 'trung_tam.tho', 'giu-chay', *argv_run])
    with tempfile.TemporaryDirectory() as temp:
        f = Path(temp) / 'tac_vu.xml'
        f.write_text(task_xml(str(pyw), participate_number, str(PROJECT_ROOT)), encoding='utf-16')
        r = subprocess.run(['schtasks', '/Create', '/TN', TASK_NAME, '/XML', str(f), '/F'], capture_output=True, text=True, errors='replace')
    if r.returncode != 0:
        raise SystemExit(f'✗ Không đăng ký được tác vụ Task Scheduler: {(r.stderr or r.stdout).strip()}')
    subprocess.run(['schtasks', '/End', '/TN', TASK_NAME], capture_output=True)
    subprocess.run(['schtasks', '/Run', '/TN', TASK_NAME], capture_output=True)
    print(f'✓ Đã đăng ký tác vụ "{TASK_NAME.strip(chr(92))}" (chạy khi đăng nhập Windows) và chạy ngay. Nhật ký: {log_file()}')
    return 0


def remove_autostart():
    if sys.platform != 'win32':
        raise SystemExit('Tự chạy bằng Task Scheduler chỉ có trên Windows.')
    subprocess.run(['schtasks', '/End', '/TN', TASK_NAME], capture_output=True)
    r = subprocess.run(['schtasks', '/Delete', '/TN', TASK_NAME, '/F'], capture_output=True, text=True, errors='replace')
    if r.returncode != 0:
        raise SystemExit(f'✗ Không gỡ được tác vụ: {(r.stderr or r.stdout).strip()}')
    print('✓ Đã gỡ tác vụ tự chạy máy thợ. Máy thợ đang làm dở việc nào thì việc đó về hàng đợi sau tối đa 5 phút.')
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam.tho', description='Máy thợ: nhận việc nặng từ máy chủ trung tâm và làm')
    p.add_argument('lenh', choices=('dang-ky', 'chay', 'cai-tu-chay', 'go-tu-chay', 'giu-chay'),
                   help='dang-ky: cấp khóa thợ cho máy này (một lần); chay: vòng nhận việc; cai-tu-chay / go-tu-chay: đăng ký / gỡ tác vụ '
                        'Task Scheduler chạy máy thợ nền khi đăng nhập Windows; giu-chay: vỏ chạy nền mà tác vụ đó gọi')
    p.add_argument('--may-chu', required=True, help='địa chỉ máy chủ trung tâm, vd https://may-chu.example')
    p.add_argument('--ten', default=None, help='dang-ky: tên máy thợ hiện ở trang quản trị (mặc định "Máy thợ <tên máy>")')
    p.add_argument('--in-khoa', action='store_true',
                   help='dang-ky: không lưu khóa vào Windows Credential Manager mà in ra màn hình một lần (máy không ghi được Credential '
                        'Manager) — tự đặt vào biến TRUNG_TAM_KHOA_THO')
    p.add_argument('--loai', nargs='+', default=None, choices=[*HANDLERS, *OLD_KIND_SET],
                   help='loại việc máy này nhận (mặc định: mọi loại làm được; day_len chỉ khi máy có thư mục data/ với địa bàn)')
    p.add_argument('--workers', type=int, default=4, help='số hồ sơ Bước 4 OCR song song (mặc định 4)')
    p.add_argument('--mot-lan', action='store_true', help='làm hết việc đang chờ rồi thoát')
    p.add_argument('--nghi', type=float, default=10, help='số giây nghỉ khi hàng đợi trống (mặc định 10)')
    p.add_argument('--thu-muc-doi-ten', nargs='+', default=[], metavar='THƯ MỤC',
                   help='thư mục PDF quét trên máy này cho Đổi tên theo mã GCN từ app (app chọn thư mục này hoặc thư mục con một cấp)')
    a = p.parse_args(argv)
    if a.loai is None:
        a.loai = [x for x in HANDLERS if x != KIND_PUSH_UP or has_machine_data()]
    a.loai = [x for x in a.loai if x in HANDLERS]
    if not a.loai:
        raise SystemExit('--loai không còn loại nào máy thợ làm — Bước 1 nay chạy trên máy chủ; bỏ --loai để nhận mọi loại máy thợ làm được.')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    logging.getLogger('httpx').setLevel(logging.WARNING)       # mỗi lần hỏi hàng đợi (10 giây) một dòng → nhật ký phình ~1 MB/ngày
    server = a.may_chu.rstrip('/')
    from trung_tam import day_len
    if a.lenh == 'dang-ky':
        string = os.environ.get(day_len.SESSION_BOUNDARY) or day_len.app_session(server)
        if not string:
            raise SystemExit(f'Chưa có phiên đăng nhập cho {server} — mở app Bá Nin, nhập đúng địa chỉ máy chủ này và đăng nhập bằng Gmail '
                             f'quản trị; hoặc đặt biến môi trường {day_len.SESSION_BOUNDARY}.')
        name = a.ten or f'Máy thợ {socket.gethostname()}'
        if not a.in_khoa and not try_write_cred(server):
            raise SystemExit(f'✗ Tài khoản Windows này không ghi được Windows Credential Manager — chưa cấp khóa nào. Sửa Credential '
                             f'Manager rồi chạy lại dang-ky; hoặc chạy lại dang-ky kèm --in-khoa để in khóa ra màn hình một lần rồi tự '
                             f'đặt vào biến môi trường {BOUNDARY_KEY}.')
        try:
            result = create_server(server, string).call('POST', '/api/v1/quan-tri/may-tho', json={'ten': name})
        except ServerError as e:
            raise SystemExit(f'✗ Không cấp được khóa thợ: {e}') from None
        if a.in_khoa:
            print(f'✓ Đã cấp khóa cho "{name}" (thiết bị số {result["thiet_bi"]["id"]}) — không lưu vào Credential Manager. Khóa chỉ hiện lần này:')
            print(f'  {result["khoa"]}')
            print(f'  Đặt khóa vào biến môi trường {BOUNDARY_KEY} của tài khoản chạy máy thợ, rồi xóa lịch sử màn hình này.')
            return 0
        if not day_len.write_cred(lock_target(server), result['khoa'], 'tho'):
            raise SystemExit(f'✗ Không lưu được khóa vào Windows Credential Manager — khóa vừa cấp cho "{name}" không in ra màn hình và '
                             f'không dùng được: thu hồi thiết bị đó ở trang quản trị, rồi chạy lại dang-ky (kèm --in-khoa nếu '
                             f'Credential Manager vẫn không ghi được).')
        print(f'✓ Đã cấp khóa cho "{name}" (thiết bị số {result["thiet_bi"]["id"]}), lưu ở Credential Manager mục "{lock_target(server)}".')
        print(f'  Chạy máy thợ: python -X utf8 -m trung_tam.tho chay --may-chu {server}')
        return 0
    argv_run = ['--may-chu', server, '--workers', str(a.workers), '--nghi', str(a.nghi), '--loai', *a.loai]
    if a.thu_muc_doi_ten:
        argv_run += ['--thu-muc-doi-ten', *(str(Path(x).resolve()) for x in a.thu_muc_doi_ten)]
    RENAME_FOLDER.update(rename_roots(a.thu_muc_doi_ten))
    if a.lenh == 'go-tu-chay':
        return remove_autostart()
    if a.lenh == 'giu-chay':
        return keep_running(argv_run)
    string = os.environ.get(BOUNDARY_KEY) or day_len.read_cred(lock_target(server))
    if not string:
        raise SystemExit(f'Máy này chưa có khóa thợ cho {server} — chạy một lần: python -X utf8 -m trung_tam.tho dang-ky --may-chu {server}')
    if a.lenh == 'cai-tu-chay':
        return install_autostart(argv_run)
    key = keep_one_copy(server)
    if key is None:
        raise SystemExit('Máy này đang chạy một máy thợ khác cho máy chủ này — không chạy bản thứ hai.')
    server = create_server(server, string)
    try:
        dark = server.call('GET', '/api/v1/toi')
    except ServerError as e:
        raise SystemExit(f'✗ Máy chủ không nhận khóa thợ: {e} (khóa bị thu hồi thì chạy lại dang-ky)') from None
    OWNER_INFO.update(thiet_bi_id=dark['thiet_bi']['id'], nguoi_id=dark['nguoi']['id'], may_chu=server)
    log.info('máy thợ "%s" nối %s, nhận việc: %s', dark['thiet_bi']['ten'], server, ', '.join(a.loai))
    try:
        return loop(server, a.loai, CountStore(_machine_folder() / 'tep'), a.workers, a.mot_lan, a.nghi)
    except KeyboardInterrupt:
        return 0


if __name__ == '__main__':
    sys.exit(main())
