"""
Nạp lại code cục bộ (ui/core/*.py, ui/views/*.py, ui/app.py, scripts/**) khi file đổi mà không phải khởi động lại giao diện.

Streamlit chỉ chạy lại file trang mỗi lượt; module đã import nằm trong sys.modules cho tới khi tiến trình tắt. Cơ chế
theo dõi file của Streamlit không dùng được ở đây: nó chỉ xếp hàng gỡ module trong watcher của phiên hiện tại (F5 đóng
phiên là mất hàng đợi) và không theo dõi scripts/ (vào sys.path bằng sys.path.insert, không phải PYTHONPATH).

Cách làm: app.py gọi kiem_tra() đầu mỗi lượt chạy và chup() cuối lượt.
- Module cục bộ = module trong sys.modules có __file__ dưới ui/ hoặc scripts/ (so tiền tố chuỗi, không resolve() từng file —
  resolve ~1.600 module tốn ~0,6 s mỗi lần). Script nạp qua core.paths.load_script được đăng ký vào sys.modules nên cũng được theo dõi.
- File trang (ui/app.py, ui/views/*.py) không là module: theo dõi mtime riêng; đổi thì xóa cache bytecode trang của Streamlit
  (chỉ tự xóa khi MỌI phiên ngắt — mở hai tab là mã trang cũ chạy mãi).
- Có file đổi → gỡ TẤT CẢ module cục bộ khỏi sys.modules (trừ BO_QUA) để trang import lại bản mới — gỡ hết chứ không riêng
  file đổi, vì module khác đang giữ tham chiếu tới bản cũ (vd core.ra_soat giữ ocr.review). Riêng kho.loi giữ nguyên (lớp lỗi
  dùng chung giữa các phiên đang chạy lượt) — sửa scripts/kho/loi.py thì phải khởi động lại giao diện.
- chup() cuối lượt chỉ GHI THÊM mtime của module vừa import trong lượt (setdefault): file lưu trong lúc trang đang chạy vẫn
  được coi là "đổi" ở lượt sau.
"""

import os
import sys
from pathlib import Path

UI = Path(__file__).resolve().parent.parent
GOC = (UI, UI.parent / 'scripts')
BO_QUA = {'core.nap_lai', 'core.runner', '__main__',   # chính nó (giữ ảnh chụp), runner (giữ tiến trình con), __main__ của Streamlit
          'core.so_nen',   # bộ ghi sổ theo dõi nền (hẹn giờ + tiến trình con của trang Rà soát) một bản suốt tiến trình
          'quy_chu',       # hàng chờ + luồng ghi nền quy chủ (trang Bản đồ): một luồng, một bộ khóa suốt tiến trình (02 mục 1.4)
          'api.vo_nap_lai',   # vỏ ASGI của máy chủ giao diện mới: giữ app hiện hành, dựng lại app khi code đổi
          'kho.loi'}   # lớp lỗi kho một bản suốt tiến trình: tab khác F5 giữa lượt thì `except KhoLoi` cũ vẫn bắt lỗi do gói mới ném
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


def file_trang(goc=None):
    """File trang Streamlit (không phải module): <ui>/app.py và <ui>/views/*.py."""
    ui = Path(list(goc or GOC)[0])
    return [p for p in [ui / 'app.py'] + sorted((ui / 'views').glob('*.py')) if p.is_file()]


def _chup(files):
    moi = {}
    for f in files:
        try:
            moi[f] = f.stat().st_mtime_ns
        except OSError:
            moi[f] = None
    return moi


def chup(goc=None):
    """Gọi cuối mỗi lượt chạy: ghi mtime các module vừa import trong lượt (chỉ thêm, không ghi đè; không gỡ gì)."""
    for f, m in _chup(list(module_cuc_bo(goc).values()) + file_trang(goc)).items():
        _mtime.setdefault(f, m)


def _xoa_cache_trang():
    """Xóa cache bytecode trang của Streamlit (ScriptCache dùng chung mọi phiên) để lượt sau biên dịch lại app.py / views/*.py."""
    if 'streamlit' not in sys.modules:     # máy chủ FastAPI: không kéo Streamlit vào tiến trình
        return
    try:
        from streamlit.runtime import get_instance
        get_instance()._script_cache.clear()
    except Exception:                        # ngoài Streamlit (test) hoặc API đổi → bỏ qua
        pass


def kiem_tra(goc=None):
    """Gọi đầu mỗi lượt chạy. Trả về danh sách file đổi (đường dẫn tương đối) sau khi đã gỡ module / xóa cache trang;
    lần đầu chỉ chụp, trả []."""
    mods = module_cuc_bo(goc)
    moi = _chup(list(mods.values()) + file_trang(goc))
    lan_dau = not _mtime
    doi = [f for f, m in moi.items() if f in _mtime and _mtime[f] != m]
    _mtime.update(moi)
    if lan_dau or not doi:
        return []
    go_het(goc)
    _xoa_cache_trang()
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
