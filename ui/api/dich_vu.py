"""Các dịch vụ một bản của máy chủ giao diện, gắn ở app.state.dv. Tuyến lấy bằng phụ thuộc `dich_vu` hoặc request.app.state.dv."""

import hashlib
from pathlib import Path

from fastapi import Request

from api.cau_hinh import ConfigStore
from api.kho import KhoFacade
from api.khoa import KhoaDocGhi, KhoaTheoTen
from api.cau_tiep_nhan import TiepNhanBridge
from api.ngu_canh import NguCanh
from api.viec import JobService
from api.viec_noi_bo import LocalTaskService


def giu(ben, ten, obj):
    """Dựng lại app khi code đổi (api/vo_nap_lai): `obj` mới — lớp của mã vừa nạp — dùng CHUNG trạng thái (__dict__) với dịch vụ cùng
    tên của lần dựng trước, nên việc đang chạy, hàng việc nền, khóa đang giữ không mất và yêu cầu còn chạy trên app cũ thấy cùng trạng
    thái. Thuộc tính mới mà bản cũ chưa có thì lấy của obj mới. → obj."""
    cu = ben.get(ten)
    if cu is None:
        ben[ten] = obj.__dict__
    else:
        for k, v in obj.__dict__.items():
            cu.setdefault(k, v)
        obj.__dict__ = cu
    return obj


class DichVu:
    def __init__(self, root, root_mau, runner, web_dist, cong=None, ben=None, ma_nap=''):
        ben = {} if ben is None else ben
        self.root = Path(root)
        self.root_mau = Path(root_mau)
        self.web_dist = Path(web_dist)
        self.cong = cong
        self.ma_nap = ma_nap              # '' hoặc dấu lần nạp lại code (vỏ api/vo_nap_lai) — SPA hiện "Đã cập nhật giao diện bản mới"
        # dịch vụ có trạng thái sống qua lần nạp lại code (giu); NguCanh (chỉ giữ dv) và nhớ đệm dựng mới — nạp lại = xóa nhớ đệm
        self.cau_hinh = giu(ben, 'cau_hinh', ConfigStore(root, root_mau))
        self.kho = giu(ben, 'kho', KhoFacade())
        self.viec = giu(ben, 'viec', JobService(runner, self.root))
        self.khoa_nc = giu(ben, 'khoa_nc', KhoaDocGhi())
        self.khoa = giu(ben, 'khoa', KhoaTheoTen())
        self.ngu_canh = NguCanh(self)
        self.noi_bo = giu(ben, 'noi_bo', LocalTaskService())      # việc nền trong tiến trình có Dừng (hàng đợi OCR Tiếp nhận, đọc mã)
        # cầu tiếp nhận dựng MỚI mỗi lần: nó nhớ đối tượng KhoTam của may_chu.kho_tam — giữ qua lần nạp lại thì ném lớp lỗi của module cũ
        self.tiep_nhan = TiepNhanBridge(self.root)    # gọi hộ máy chủ tiếp nhận (GTDD_MAY_CHU_CONG / MAY_CHU_CONG)
        self._ma_ban = (None, '')
        self.nho = {}                     # nhớ đệm nhỏ của trang: khóa luôn gồm gốc dữ liệu (không rò số giữa hai cây — 07 test T8-210)

    def ma_ban(self):
        """Mã bản giao diện = băm index.html của bản dựng (tên file JS/CSS có băm nội dung nên đổi bản dựng là đổi index.html). Tab đang
        chạy bản JS cũ so mã này với header X-GTDD-Ma-Ban để nhắc tải lại (02 D.86, 10-tong-hop T5)."""
        f = self.web_dist / 'index.html'
        try:
            moc = f.stat().st_mtime_ns
        except OSError:
            return 'chua_dung'
        if self._ma_ban[0] != moc:
            self._ma_ban = (moc, hashlib.sha1(f.read_bytes()).hexdigest()[:12])
        return self._ma_ban[1]


def dich_vu(request: Request) -> DichVu:
    return request.app.state.dv
