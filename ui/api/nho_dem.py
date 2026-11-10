"""Truy cập DichVu.nho an toàn luồng (handler `def` chạy trong nhóm luồng: duyệt dict trong lúc luồng khác ghi → RuntimeError; đọc lại
khóa vừa bị luồng khác bỏ → KeyError). Một khóa cho mỗi app, giữ ngay trong DichVu.nho (setdefault là nguyên tử). Việc tốn thời gian
(đọc sổ, đọc bảng) làm NGOÀI khóa; luôn trả biến cục bộ, không đọc lại dict sau khi ghi."""

import threading

_KHOA = ('_khoa_nho',)


def khoa(dv):
    return dv.nho.setdefault(_KHOA, threading.Lock())


def lay(dv, k, mac_dinh=None):
    with khoa(dv):
        return dv.nho.get(k, mac_dinh)


def dat(dv, k, v, bo_tien_to=None, giu=0):
    """Ghi k = v; bo_tien_to: bỏ các khóa tuple cùng tiền tố (k[:len(tiền tố)]), chỉ giữ `giu` bản mới nhất (không kể k). → v."""
    with khoa(dv):
        if bo_tien_to is not None:
            n = len(bo_tien_to)
            cu = [x for x in dv.nho if isinstance(x, tuple) and x[:n] == bo_tien_to and x != k]
            for x in cu[:max(0, len(cu) - giu)]:
                dv.nho.pop(x, None)
        dv.nho[k] = v
    return v


def bo(dv, *tien_to):
    """Bỏ mọi khóa tuple bắt đầu bằng một trong các tiền tố."""
    with khoa(dv):
        for x in [x for x in dv.nho if isinstance(x, tuple) and any(x[:len(t)] == t for t in tien_to)]:
            dv.nho.pop(x, None)


def lay_hoac_tao(dv, k, tao, bo_tien_to=None, giu=0):
    """Có k → giá trị; chưa có → tao() (ngoài khóa) rồi dat(...). → giá trị (biến cục bộ)."""
    v = lay(dv, k, _CHUA)
    if v is not _CHUA:
        return v
    return dat(dv, k, tao(), bo_tien_to, giu)


_CHUA = object()
