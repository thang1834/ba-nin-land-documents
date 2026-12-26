"""Chế độ tripod (12/11/2026): điện thoại gắn trên giá bật camera ngay trong trang (khung ngắm), người vận hành bấm Chụp trên máy tính
(trang Tiếp nhận hồ sơ / Nhập đơn đăng ký) — điện thoại tự chụp và gửi ảnh, không ai chạm vào nó cho từng ảnh. Từ 16/11/2026 chỉ
máy chủ trung tâm dùng lớp này (trung_tam/routers/tripod.py — máy chủ tiếp nhận 8510 đã bỏ).

Trạng thái chỉ nằm trong bộ nhớ tiến trình máy chủ (khởi động lại thì điện thoại bật lại chế độ tripod):
- Mỗi lúc MỘT điện thoại tripod: máy bật sau thay máy bật trước (máy trước được báo ở lượt hỏi lệnh kế tiếp).
- Kênh lệnh là long-poll: điện thoại giữ GET /api/tripod/lenh tối đa CHO_LENH giây, máy chủ trả ngay khi có lệnh — trễ vài chục mili
  giây, không cần WebSocket (Safari iOS hay từ chối WebSocket với chứng chỉ tự ký).
- Một lệnh một lúc. ĐÍCH của ảnh (hồ sơ + GCN/GT + trang cần thay, hoặc đơn + mặt thẻ) nằm trong lệnh do máy tính ra; điện thoại chỉ
  gửi ảnh kèm id lệnh, máy chủ ghi vào đúng đích đó — điện thoại không chọn nên không gửi nhầm hồ sơ.
- Máy tính chờ kết quả tối đa CHO_ANH giây; quá hạn thì lệnh bị bỏ, ảnh về muộn không được nhận (người vận hành đã bấm lại).

Chờ bằng vòng asyncio.sleep ngắn trên trạng thái thường (không asyncio.Event): không gắn vào một vòng lặp sự kiện cụ thể, nên chạy như
nhau dưới uvicorn và dưới TestClient (mỗi yêu cầu một vòng lặp)."""

import asyncio
import secrets
import threading
import time

CHO_LENH = 25.0                 # điện thoại giữ một lượt hỏi lệnh tối đa bấy nhiêu giây
CHO_ANH = 30.0                  # máy tính chờ ảnh về sau khi ra lệnh (chụp + gửi + máy chủ xử lý; thẻ CCCD còn cắt và đọc QR)
SONG = 6.0                      # giữa hai lượt hỏi lệnh cách nhau quá bấy nhiêu giây → coi như điện thoại đã rời chế độ tripod
POLL_STEP = 0.03

CAU_CHUA_CO = ('Chưa có điện thoại nào ở chế độ tripod — trên điện thoại bấm "Chế độ tripod" (màn hình phải sáng, trang đang mở) rồi bấm lại.')
CAU_DANG_CHUP = 'Điện thoại đang chụp ảnh trước — chờ xong rồi bấm lại.'
CAU_HET_HAN = 'Lệnh chụp này đã hết hạn — ảnh không được nhận; máy tính bấm Chụp lại.'
CAU_KHONG_TRA_LOI = (f'Điện thoại tripod không gửi ảnh về trong {int(CHO_ANH)} giây — kiểm điện thoại còn mở trang ở chế độ tripod '
                     '(màn hình không tắt, còn Wi-Fi) rồi bấm Chụp lại.')
CAU_BI_THAY = 'Điện thoại khác vừa bật chế độ tripod — máy này đã thoát chế độ tripod.'


class ChuaSanSang(RuntimeError):
    """Không có điện thoại tripod đang chờ lệnh."""


class DangChup(RuntimeError):
    """Lệnh trước chưa xong."""


class HetHan(LookupError):
    """Lệnh không còn (đã xong, đã bỏ, của điện thoại khác)."""


class Tripod:
    def __init__(self, clock=time.monotonic):
        self._lock = threading.Lock()
        self._now = clock
        self.device = None              # {'id', 'ten'} điện thoại tripod hiện hành
        self.thong_so = {}          # {'rong', 'cao', 'kieu': 'anh' | 'khung'} — điện thoại báo lúc bật
        self.lan_cuoi = 0.0
        self.dang_cho = 0           # số lượt hỏi lệnh đang giữ
        self.lenh = None

    # ---------------------------------------------------------------- điện thoại
    def bat(self, device, specs=None):
        """Điện thoại `tb` thành máy tripod → tên máy tripod bị thay (hoặc '')."""
        with self._lock:
            previous = self.device['ten'] if self.device and self.device['id'] != device['id'] else ''
            self.device = {'id': device['id'], 'ten': device.get('ten', '')}
            self.thong_so = _thong_so(specs)
            self.lan_cuoi = self._now()
            return previous

    def tat(self, device_id):
        with self._lock:
            if self.device and self.device['id'] == device_id:
                self.device, self.thong_so, self.dang_cho = None, {}, 0

    def la(self, device_id):
        return bool(self.device and self.device['id'] == device_id)

    def vao_cho(self):
        with self._lock:
            self.dang_cho += 1
            self.lan_cuoi = self._now()

    def ra_cho(self):
        with self._lock:
            self.dang_cho = max(0, self.dang_cho - 1)
            self.lan_cuoi = self._now()

    def co_lenh(self, device_id):
        command = self.lenh
        return bool(command and command['tb'] == device_id and command['trang_thai'] == 'cho')

    def nhan_lenh(self, device_id):
        """Lệnh đang chờ của điện thoại này → đánh dấu đã giao, trả phần điện thoại cần biết; không có → None."""
        with self._lock:
            command = self.lenh
            if not (command and command['tb'] == device_id and command['trang_thai'] == 'cho'):
                return None
            command['trang_thai'] = 'da_giao'
            return {'id': command['id'], 'kieu': command['kieu'], 'nhan': command['nhan']}

    def lenh_cua(self, command_id, device_id):
        """Lệnh đang mở của điện thoại này (để nhận ảnh / lỗi) — không còn → HetHan."""
        command = self.lenh
        if not (command and command['id'] == command_id and command['tb'] == device_id and not command['xong']):
            raise HetHan(CAU_HET_HAN)
        return command

    def xong(self, command_id, result=None, error=''):
        with self._lock:
            command = self.lenh
            if command and command['id'] == command_id and not command['xong']:
                command['ket_qua'], command['loi'], command['xong'] = result, error, True

    # ---------------------------------------------------------------- máy tính
    def san_sang(self):
        return bool(self.device and (self.dang_cho > 0 or self._now() - self.lan_cuoi < SONG))

    def tom_tat(self):
        with self._lock:
            return {'san_sang': self.san_sang(), 'thiet_bi': dict(self.device) if self.device else None, 'anh': dict(self.thong_so),
                    'dang_chup': bool(self.lenh and not self.lenh['xong'])}

    def ra_lenh(self, kind, target, label):
        """Lệnh chụp mới cho điện thoại tripod → dict lệnh (theo dõi 'xong', 'ket_qua', 'loi'). ChuaSanSang / DangChup."""
        with self._lock:
            if not self.san_sang():
                raise ChuaSanSang(CAU_CHUA_CO)
            if self.lenh and not self.lenh['xong']:
                raise DangChup(CAU_DANG_CHUP)
            self.lenh = {'id': secrets.token_hex(8), 'tb': self.device['id'], 'kieu': kind, 'dich': dict(target), 'nhan': label,
                         'trang_thai': 'cho', 'xong': False, 'ket_qua': None, 'loi': ''}
            return self.lenh

    def bo(self, command_id):
        """Máy tính thôi chờ: lệnh không còn nhận ảnh."""
        with self._lock:
            if self.lenh and self.lenh['id'] == command_id:
                self.lenh = None


def _thong_so(specs):
    specs = specs if isinstance(specs, dict) else {}

    def number(key):
        try:
            return max(0, min(int(specs.get(key) or 0), 100_000))
        except (TypeError, ValueError):
            return 0
    return {'rong': number('rong'), 'cao': number('cao'), 'kieu': 'anh' if specs.get('kieu') == 'anh' else 'khung'}


async def cho(condition, seconds, interrupt=None):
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
