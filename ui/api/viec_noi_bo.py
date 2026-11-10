"""Việc nền TRONG tiến trình máy chủ giao diện (LocalTaskService — 10-tong-hop mục 3): việc không phải script con của JobRunner, chạy ở
luồng riêng, có tiến độ có cấu trúc và nút Dừng. Dùng cho: hàng đợi OCR của trang Tiếp nhận (Q5), đọc mã của trang Đổi tên (Q7).

- Mỗi việc có `khoa` (tên tài nguyên nó độc chiếm, ví dụ thư mục đang đọc): việc cùng khóa đang chạy → 423 dang_khoa. Tuyến khác đụng
  cùng tài nguyên (Đổi tên, Đọc lại từ đầu khi thư mục đang đọc — 04 B26) gọi `can_ranh(khoa)`.
- Dừng: `dung(id)` bật cờ; hàm việc gọi `tv.kiem_dung()` ở điểm an toàn → ném `Dung` (KHÔNG kế thừa OSError / ImportError: lõi đọc mã coi
  hai lớp đó là "tiến trình con hỏng, đọc tiếp lần lượt" — 04 B28). Phần đã làm giữ nguyên (lõi tự ghi sau từng mục).
- Kết quả: `trang_thai` 'dang_chay' | 'xong' | 'loi' | 'dung'; `loi` là câu đã qua thong_bao.cau_loi (không traceback, không đường dẫn
  .py); việc xong vẫn giữ để trang hiện kết quả tới khi việc mới cùng khóa bắt đầu.
"""

import itertools
import threading
import time
from datetime import datetime

from core import thong_bao

from api.loi import DANG_KHOA, LoiApi


class Dung(Exception):
    """Người dùng bấm Dừng — ném từ tv.kiem_dung(). Không phải OSError / ImportError."""


class TacVu:
    def __init__(self, id_, loai, nhan, khoa, du_lieu):
        self.id, self.loai, self.nhan, self.khoa = id_, loai, nhan, khoa
        self.du_lieu = dict(du_lieu or {})
        self.bat_dau = time.monotonic()
        self.luc = datetime.now()
        self.ket_thuc = None
        self.trang_thai = 'dang_chay'
        self.tien_do = {'i': 0, 'n': 0, 'cau': ''}
        self.ket_qua = {}
        self.loi = ''
        self.dong = False                 # việc đã quyết thoát (dong_neu): không nhận nối thêm; việc mới cùng khóa được tạo
        self._dung = threading.Event()
        self._xong = threading.Event()

    # ---- hàm việc gọi
    def cap_nhat(self, i=None, n=None, cau=None, **ket_qua):
        if i is not None:
            self.tien_do['i'] = i
        if n is not None:
            self.tien_do['n'] = n
        if cau is not None:
            self.tien_do['cau'] = cau
        self.ket_qua.update(ket_qua)

    def kiem_dung(self):
        if self._dung.is_set():
            raise Dung()

    @property
    def bi_dung(self):
        return self._dung.is_set()

    def cho(self, giay):
        """Ngủ tối đa `giay` giây, thức ngay khi bị dừng → True nếu bị dừng."""
        return self._dung.wait(giay)

    def cho_xong(self, giay=None):
        return self._xong.wait(giay)

    def to_dict(self):
        da = (self.ket_thuc or time.monotonic()) - self.bat_dau
        return {'id': self.id, 'loai': self.loai, 'nhan': self.nhan, 'trang_thai': self.trang_thai, 'dang_chay': self.trang_thai == 'dang_chay',
                'tien_do': dict(self.tien_do), 'ket_qua': dict(self.ket_qua), 'loi': self.loi, 'du_lieu': dict(self.du_lieu),
                'da_chay_giay': round(da, 1), 'luc': self.luc.strftime('%d/%m/%Y %H:%M'), 'dang_dung': self.bi_dung and self.trang_thai == 'dang_chay'}


class LocalTaskService:
    def __init__(self):
        self._khoa = threading.Lock()
        self._theo_khoa = {}             # khóa tài nguyên → việc gần nhất (đang chạy hoặc đã xong)
        self._dem = itertools.count(1)

    def dang_chay(self, khoa):
        tv = self._theo_khoa.get(khoa)
        return tv if tv and tv.trang_thai == 'dang_chay' and not tv.dong else None

    def can_ranh(self, khoa, cau='Đang có việc nền trên tài nguyên này — chờ xong (hoặc bấm Dừng) rồi làm lại.'):
        tv = self.dang_chay(khoa)
        if tv:
            raise LoiApi(423, DANG_KHOA, cau, viec=tv.nhan)

    def chay(self, loai, nhan, khoa, ham, du_lieu=None, cau_ban=None, noi=None):
        """Bắt đầu `ham(tv)` ở luồng riêng. Cùng khóa đang chạy → 423 — trừ khi có `noi(tv)`: khi đó nối phần việc vào việc đang chạy
        (cùng khóa với dong_neu: phần nối không rơi giữa lúc việc kia quyết thoát) và trả việc đó. → TacVu."""
        with self._khoa:
            cu = self.dang_chay(khoa)
            if cu is not None and noi is not None:
                noi(cu)
                return cu
            self.can_ranh(khoa, cau_ban or f'Đang chạy: {nhan} — chờ xong (hoặc bấm Dừng) rồi làm lại.')
            tv = TacVu(next(self._dem), loai, nhan, khoa, du_lieu)
            self._theo_khoa[khoa] = tv
        threading.Thread(target=self._chay, args=(tv, ham), name=f'viec_noi_bo_{loai}_{tv.id}', daemon=True).start()
        return tv

    @staticmethod
    def _chay(tv, ham):
        try:
            ham(tv)
            tv.trang_thai = 'dung' if tv.bi_dung else 'xong'
        except Dung:
            tv.trang_thai = 'dung'
        except BaseException as e:  # noqa: BLE001 — việc nền: mọi lỗi thành câu cho người dùng, máy chủ không chết theo
            tv.loi = thong_bao.cau_loi(e)
            tv.trang_thai = 'loi'
        finally:
            tv.ket_thuc = time.monotonic()
            tv._xong.set()

    def dong_neu(self, tv, dieu_kien):
        """Hàm việc gọi ở đầu mỗi vòng: dieu_kien() đúng (ví dụ hàng đợi rỗng) → đánh dấu tv.dong trong khóa → True (thoát vòng);
        chay(noi=…) sau đó tạo việc mới thay vì nối vào việc sắp thoát."""
        with self._khoa:
            if dieu_kien():
                tv.dong = True
                return True
            return False

    def lay(self, khoa):
        return self._theo_khoa.get(khoa)

    def tim(self, id_):
        return next((tv for tv in list(self._theo_khoa.values()) if tv.id == id_), None)

    def dung(self, id_):
        """Bật cờ dừng của việc `id_` → True nếu việc đang chạy."""
        tv = self.tim(id_)
        if not tv or tv.trang_thai != 'dang_chay':
            return False
        tv._dung.set()
        return True

    def dung_het(self, cho=5.0):
        """Tắt máy chủ / test: dừng mọi việc và chờ chúng thoát."""
        for tv in list(self._theo_khoa.values()):
            tv._dung.set()
        for tv in list(self._theo_khoa.values()):
            tv.cho_xong(cho)
