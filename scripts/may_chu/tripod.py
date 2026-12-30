"""Chế độ tripod (12/11/2026): điện thoại gắn trên giá bật camera ngay trong trang (khung ngắm), người vận hành bấm Chụp trên máy tính
(trang Tiếp nhận hồ sơ / Nhập đơn đăng ký) — điện thoại tự chụp và gửi ảnh, không ai chạm vào nó cho từng ảnh. Từ 16/11/2026 chỉ
máy chủ trung tâm dùng lớp này (trung_tam/routers/tripod.py — máy chủ tiếp nhận 8510 đã bỏ).

Trạng thái chỉ nằm trong bộ nhớ tiến trình máy chủ (khởi động lại thì điện thoại bật lại chế độ tripod):
- Mỗi lúc MỘT điện thoại tripod: máy bật sau thay máy bật trước (máy trước được báo ở lượt hỏi lệnh kế tiếp).
- Kênh lệnh là long-poll: điện thoại giữ GET /api/tripod/lenh tối đa COMMAND_WAIT_SECONDS giây, máy chủ trả ngay khi có lệnh — trễ vài chục mili
  giây, không cần WebSocket (Safari iOS hay từ chối WebSocket với chứng chỉ tự ký).
- Một lệnh một lúc. ĐÍCH của ảnh (hồ sơ + GCN/GT + trang cần thay, hoặc đơn + mặt thẻ) nằm trong lệnh do máy tính ra; điện thoại chỉ
  gửi ảnh kèm id lệnh, máy chủ ghi vào đúng đích đó — điện thoại không chọn nên không gửi nhầm hồ sơ.
- Máy tính chờ kết quả tối đa IMAGE_WAIT_SECONDS giây; quá hạn thì lệnh bị bỏ, ảnh về muộn không được nhận (người vận hành đã bấm lại).

Chờ bằng vòng asyncio.sleep ngắn trên trạng thái thường (không asyncio.Event): không gắn vào một vòng lặp sự kiện cụ thể, nên chạy như
nhau dưới uvicorn và dưới TestClient (mỗi yêu cầu một vòng lặp)."""

import asyncio
import secrets
import threading
import time

COMMAND_WAIT_SECONDS = 25.0                 # điện thoại giữ một lượt hỏi lệnh tối đa bấy nhiêu giây
IMAGE_WAIT_SECONDS = 30.0                  # máy tính chờ ảnh về sau khi ra lệnh (chụp + gửi + máy chủ xử lý; thẻ CCCD còn cắt và đọc QR)
ALIVE_SECONDS = 6.0                      # giữa hai lượt hỏi lệnh cách nhau quá bấy nhiêu giây → coi như điện thoại đã rời chế độ tripod
POLL_STEP = 0.03

SENTENCE_MISSING = ('Chưa có điện thoại nào ở chế độ tripod — trên điện thoại bấm "Chế độ tripod" (màn hình phải sáng, trang đang mở) rồi bấm lại.')
SENTENCE_CAPTURING = 'Điện thoại đang chụp ảnh trước — chờ xong rồi bấm lại.'
SENTENCE_EXPIRED = 'Lệnh chụp này đã hết hạn — ảnh không được nhận; máy tính bấm Chụp lại.'
SENTENCE_NO_CHECK_ERROR = (f'Điện thoại tripod không gửi ảnh về trong {int(IMAGE_WAIT_SECONDS)} giây — kiểm điện thoại còn mở trang ở chế độ tripod '
                     '(màn hình không tắt, còn Wi-Fi) rồi bấm Chụp lại.')
SENTENCE_PASSIVE_REPLACE = 'Điện thoại khác vừa bật chế độ tripod — máy này đã thoát chế độ tripod.'


class NotReady(RuntimeError):
    """Không có điện thoại tripod đang chờ lệnh."""


class Capturing(RuntimeError):
    """Lệnh trước chưa xong."""


class Expired(LookupError):
    """Lệnh không còn (đã xong, đã bỏ, của điện thoại khác)."""


class Tripod:
    def __init__(self, clock=time.monotonic):
        self._lock = threading.Lock()
        self._now = clock
        self.device = None              # {'id', 'ten'} điện thoại tripod hiện hành
        self.specs = {}          # {'rong', 'cao', 'kieu': 'anh' | 'khung'} — điện thoại báo lúc bật
        self.last_seen = 0.0
        self.waiting = 0           # số lượt hỏi lệnh đang giữ
        self.command = None

    # ---------------------------------------------------------------- điện thoại
    def start(self, device, specs=None):
        """Điện thoại `tb` thành máy tripod → tên máy tripod bị thay (hoặc '')."""
        with self._lock:
            previous = self.device['ten'] if self.device and self.device['id'] != device['id'] else ''
            self.device = {'id': device['id'], 'ten': device.get('ten', '')}
            self.specs = _specs(specs)
            self.last_seen = self._now()
            return previous

    def stop(self, device_id):
        with self._lock:
            if self.device and self.device['id'] == device_id:
                self.device, self.specs, self.waiting = None, {}, 0

    def is_device(self, device_id):
        return bool(self.device and self.device['id'] == device_id)

    def enter_poll(self):
        with self._lock:
            self.waiting += 1
            self.last_seen = self._now()

    def exit_poll(self):
        with self._lock:
            self.waiting = max(0, self.waiting - 1)
            self.last_seen = self._now()

    def has_pending_command(self, device_id):
        command = self.command
        return bool(command and command['tb'] == device_id and command['trang_thai'] == 'waiting')

    def take_command(self, device_id):
        """Lệnh đang chờ của điện thoại này → đánh dấu đã giao, trả phần điện thoại cần biết; không có → None."""
        with self._lock:
            command = self.command
            if not (command and command['tb'] == device_id and command['trang_thai'] == 'waiting'):
                return None
            command['trang_thai'] = 'da_giao'
            return {'id': command['id'], 'kieu': command['kieu'], 'nhan': command['nhan']}

    def command_of(self, command_id, device_id):
        """Lệnh đang mở của điện thoại này (để nhận ảnh / lỗi) — không còn → Expired."""
        command = self.command
        if not (command and command['id'] == command_id and command['tb'] == device_id and not command['xong']):
            raise Expired(SENTENCE_EXPIRED)
        return command

    def done(self, command_id, result=None, error=''):
        with self._lock:
            command = self.command
            if command and command['id'] == command_id and not command['xong']:
                command['ket_qua'], command['loi'], command['xong'] = result, error, True

    # ---------------------------------------------------------------- máy tính
    def ready(self):
        return bool(self.device and (self.waiting > 0 or self._now() - self.last_seen < ALIVE_SECONDS))

    def summary(self):
        with self._lock:
            return {'san_sang': self.ready(), 'thiet_bi': dict(self.device) if self.device else None, 'anh': dict(self.specs),
                    'dang_chup': bool(self.command and not self.command['xong'])}

    def issue_command(self, kind, target, label):
        """Lệnh chụp mới cho điện thoại tripod → dict lệnh (theo dõi 'xong', 'ket_qua', 'loi'). NotReady / Capturing."""
        with self._lock:
            if not self.ready():
                raise NotReady(SENTENCE_MISSING)
            if self.command and not self.command['xong']:
                raise Capturing(SENTENCE_CAPTURING)
            self.command = {'id': secrets.token_hex(8), 'tb': self.device['id'], 'kieu': kind, 'dich': dict(target), 'nhan': label,
                         'trang_thai': 'waiting', 'xong': False, 'ket_qua': None, 'loi': ''}
            return self.command

    def remove(self, command_id):
        """Máy tính thôi chờ: lệnh không còn nhận ảnh."""
        with self._lock:
            if self.command and self.command['id'] == command_id:
                self.command = None


def _specs(specs):
    specs = specs if isinstance(specs, dict) else {}

    def number(key):
        try:
            return max(0, min(int(specs.get(key) or 0), 100_000))
        except (TypeError, ValueError):
            return 0
    return {'rong': number('rong'), 'cao': number('cao'), 'kieu': 'anh' if specs.get('kieu') == 'anh' else 'khung'}


async def wait_until(condition, seconds, interrupt=None):
    """Chờ tới khi dieu_kien() đúng (→ True) hoặc hết `giay` giây / ngat() (coroutine, hỏi mỗi ~1 giây) trả True (→ False)."""
    deadline = time.monotonic() + seconds
    attempt = 0
    while not condition():
        if time.monotonic() >= deadline:
            return False
        attempt += 1
        if interrupt is not None and attempt % 30 == 0 and await interrupt():
            return False
        await asyncio.sleep(POLL_STEP)
    return True
