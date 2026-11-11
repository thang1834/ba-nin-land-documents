"""
Nạp lại code cục bộ (ui/**/*.py, scripts/**) khi file đổi mà không phải khởi động lại giao diện ("sửa .py → F5").

Module đã import nằm trong sys.modules cho tới khi tiến trình tắt; uvicorn --reload thì khởi động lại cả tiến trình (giết việc đang
chạy, hủy hẹn ghi nền) nên không dùng. Cách làm: vỏ ASGI của máy chủ giao diện (api/vo_nap_lai) gọi kiem_tra() ở mỗi yêu cầu tải trang
và chup() sau yêu cầu có import module mới; kiem_tra() báo đổi thì vỏ dựng lại app.
- Module cục bộ = module trong sys.modules có __file__ dưới ui/ hoặc scripts/ (so tiền tố chuỗi, không resolve() từng file —
  resolve ~1.600 module tốn ~0,6 s mỗi lần). Script nạp qua core.paths.load_script được đăng ký vào sys.modules nên cũng được theo dõi.
- Có file đổi → gỡ TẤT CẢ module cục bộ khỏi sys.modules (trừ BO_QUA) để lần dựng app sau import lại bản mới — gỡ hết chứ không riêng
  file đổi, vì module khác đang giữ tham chiếu tới bản cũ (vd core.ra_soat giữ ocr.review). Module trong BO_QUA giữ một bản suốt tiến
  trình (tiến trình con, hẹn giờ, luồng ghi nền, lớp lỗi dùng chung) — sửa file của chúng thì phải khởi động lại giao diện.
- chup() chỉ GHI THÊM mtime của module vừa import (setdefault): file lưu trong lúc một yêu cầu đang chạy vẫn được coi là "đổi" ở lần
  kiểm sau.
"""

import os
import sys
from pathlib import Path

UI = Path(__file__).resolve().parent.parent
GOC = (UI, UI.parent / 'scripts')
BO_QUA = {'core.nap_lai', 'core.runner', '__main__',   # chính nó (giữ ảnh chụp), runner (giữ tiến trình con), kịch bản chạy máy chủ
          'core.so_nen',   # bộ ghi sổ theo dõi nền (hẹn giờ + tiến trình con của trang Rà soát) một bản suốt tiến trình
          'quy_chu',       # hàng chờ + luồng ghi nền quy chủ (trang Bản đồ): một luồng, một bộ khóa suốt tiến trình (02 mục 1.4)
          'api.vo_nap_lai',   # vỏ ASGI của máy chủ giao diện mới: giữ app hiện hành, dựng lại app khi code đổi
          'ocr.toa_do',    # RapidOCR + khóa một bản suốt tiến trình: nạp lại thì engine cũ (~1 GB GPU) còn bị luồng nền giữ, hai engine chạy song song (11/11/2026)
          'kho.loi'}   # lớp lỗi kho một bản suốt tiến trình: yêu cầu còn chạy trên app cũ thì `except KhoLoi` cũ vẫn bắt lỗi do gói mới ném
_mtime = {}                                  # file → mtime_ns ở lần kiểm trước; sống theo tiến trình
_cuc_bo = {}                                 # __file__ → Path dưới GOC hoặc None (cache, chỉ dùng khi goc mặc định)


def _tien_to(goc):
    return tuple(os.path.normcase(os.path.abspath(str(g))) + os.sep for g in goc)


def _file(mod, tien_to, cache):
    f = getattr(mod, '__file__', None)
    if not f:
        return None
    if cache and f in _cuc_bo:
        return _cuc_bo[f]
    nf = os.path.normcase(os.path.abspath(f))
    p = Path(nf) if any(nf.startswith(t) for t in tien_to) else None
    if cache:
        _cuc_bo[f] = p
    return p


def module_cuc_bo(goc=None):
    """{tên module: file} của các module trong sys.modules có file nằm dưới một thư mục trong `goc` (mặc định GOC)."""
    tien_to = _tien_to(goc or GOC)
    cache = goc is None
    out = {}
    for ten, mod in list(sys.modules.items()):
        f = _file(mod, tien_to, cache)
        if f:
            out[ten] = f
    return out


def _chup(files):
    moi = {}
    for f in files:
        try:
            moi[f] = f.stat().st_mtime_ns
        except OSError:
            moi[f] = None
    return moi


def chup(goc=None):
    """Gọi sau yêu cầu có import module mới: ghi mtime các module vừa import (chỉ thêm, không ghi đè; không gỡ gì)."""
    for f, m in _chup(list(module_cuc_bo(goc).values())).items():
        _mtime.setdefault(f, m)


def kiem_tra(goc=None):
    """Gọi ở mỗi yêu cầu tải trang. Trả về danh sách file đổi (đường dẫn tương đối) sau khi đã gỡ module; lần đầu chỉ chụp, trả []."""
    mods = module_cuc_bo(goc)
    moi = _chup(list(mods.values()))
    lan_dau = not _mtime
    doi = [f for f, m in moi.items() if f in _mtime and _mtime[f] != m]
    _mtime.update(moi)
    if lan_dau or not doi:
        return []
    go_het(goc)
    return [tuong_doi(f) for f in doi]


def go_het(goc=None):
    """Gỡ mọi module cục bộ (trừ BO_QUA) khỏi sys.modules. Máy chủ giao diện gọi lại khi lần dựng app trước lỗi (file đang sửa dở,
    SyntaxError): module import hỏng không còn trong sys.modules nên kiem_tra() không thấy nó đổi nữa — gỡ hết rồi dựng lại."""
    for ten in module_cuc_bo(goc):
        if ten not in BO_QUA:
            sys.modules.pop(ten, None)


def tuong_doi(f):
    try:
        return str(Path(f).resolve().relative_to(UI.parent)).replace('\\', '/')
    except ValueError:
        return str(f)
