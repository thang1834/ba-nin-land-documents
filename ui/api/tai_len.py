"""Nhận file tải lên từ trình duyệt (UploadService — 10-tong-hop.md mục 3; 03-chay-buoc.md mục 8, D.5–D.11). Dùng chung cho trang Chạy bước
(hồ sơ quét, Excel lên kho) và các trang sau (.dgn của Bản đồ).

- Một yêu cầu multipart: các phần `tep` (file) + các trường `duong_dan` cùng thứ tự (đường dẫn tương đối khi chọn cả thư mục —
  webkitRelativePath; file chỉ tên loại "GCN.pdf" trong thư mục <Mã>/ lấy mã từ tên thư mục). Thiếu `duong_dan` → tên file.
- Giới hạn: tối đa GIOI_HAN_BYTE mỗi yêu cầu (ranh_gioi đếm thân — router khai GIOI_HAN_THAN), tối đa TOI_DA_FILE file (trình duyệt
  chia lô); file lớn nằm trên đĩa (SpooledTemporaryFile của Starlette), đọc từng file khi cần — không giữ cả lô trong RAM ở chế độ máy.
- Lọc đuôi ở máy chủ (không tin `accept` của ô chọn file — 03 B.1); tên về NFC, '\\' → '/', bỏ '/' đầu; '..' / ổ đĩa → từ chối mục đó.
- Không đè, ghi `.part` + os.replace, kho từ chối tên chỉ khác hoa / thường: nằm ở lõi (ingest.luu_tai_len, kho_ui.tai_len_*); ở đây
  thêm chặn kho ≥ 95 % cho CẢ lần tải trước khi đẩy file nào (507 kho_gan_day — 03 D.10).
"""

import unicodedata
from pathlib import PurePosixPath

from api.loi import LoiApi

GIOI_HAN_BYTE = 1024 ** 3                 # 1 GB mỗi yêu cầu (bằng maxUploadSize của Streamlit); trình duyệt chia lô lớn hơn
TOI_DA_FILE = 400                         # dưới giới hạn 1000 phần của Starlette (mỗi file thêm một trường duong_dan)


def _ten(ten):
    s = unicodedata.normalize('NFC', str(ten or '')).replace('\\', '/').strip().lstrip('/')
    phan = [x for x in s.split('/') if x and x != '.']
    if not phan or '..' in phan or ':' in phan[0]:
        return None
    return '/'.join(phan)


class TepTaiLen:
    """Một file đã nhận: tên (kèm đường dẫn tương đối), cỡ, đọc bytes khi cần."""

    def __init__(self, ten, up):
        self.ten = ten
        self._up = up
        f = up.file
        f.seek(0, 2)
        self.co = f.tell()
        f.seek(0)

    def doc(self):
        self._up.file.seek(0)
        return self._up.file.read()


def nhan(tep, duong_dan, duoi):
    """(file nhận, [(tên, lý do)] bị bỏ ngay) — duoi: tập đuôi thường ('.pdf', '.zip', …) được nhận; None = để lõi tự lọc (hồ sơ quét:
    ingest.dich_tai_len từ chối loại lạ với câu riêng của chế độ máy / kho)."""
    if not tep:
        raise LoiApi(422, 'du_lieu_sai', 'Chưa chọn file nào.', truong='tep')
    if len(tep) > TOI_DA_FILE:
        raise LoiApi(422, 'du_lieu_sai', f'Mỗi lần tải tối đa {TOI_DA_FILE} file — chọn ít hơn.', truong='tep')
    if duong_dan and len(duong_dan) != len(tep):
        raise LoiApi(422, 'du_lieu_sai', 'Danh sách đường dẫn không khớp số file.', truong='duong_dan')
    ok, bo = [], []
    for i, up in enumerate(tep):
        goc = (duong_dan[i] if duong_dan and duong_dan[i] else None) or up.filename or ''
        ten = _ten(goc)
        if ten is None:
            bo.append((str(goc)[:200], 'đường dẫn không hợp lệ'))
            continue
        if duoi is not None and PurePosixPath(ten).suffix.lower() not in duoi:
            bo.append((ten, f'loại file không nhận (chỉ nhận {", ".join(sorted(d.lstrip(".").upper() for d in duoi))})'))
            continue
        ok.append(TepTaiLen(ten, up))
    return ok, bo


def cap_lazy(ds):
    """[(tên, bytes)] đọc dần từng file (ingest.luu_tai_len duyệt tuần tự — chỉ một file trong RAM một lúc)."""
    for t in ds:
        yield t.ten, t.doc()


def chan_kho_day(ds):
    """Chế độ kho: kho ≥ 95 % (tính cả phần sắp tải) → 507, không tải file nào (kho_ui._chan_kho_day, cùng câu)."""
    from core import kho_ui
    from kho import dung_luong
    k, _ = kho_ui.ket_noi()
    chan = dung_luong.chan_day(k, sum(t.co for t in ds))
    if chan:
        raise LoiApi(507, 'kho_gan_day', f'Không tải lên kho được: {chan}; chưa tải file nào lên — quản trị dọn xong thì tải lại')


def loi_luu(e, kho):
    """Lỗi cả lần tải (KhoLoi, ValueError, OSError) → LoiApi với câu "Không tải lên [kho ]được: …" (03 mục 3.6)."""
    from core import thong_bao
    from kho.loi import KhoChuaDangNhap, KhoLoi
    cau = f'Không tải lên {"kho " if kho else ""}được: {thong_bao.cau_loi(e)}'
    if isinstance(e, PermissionError):
        return LoiApi(423, 'file_dang_mo', cau)
    if isinstance(e, KhoChuaDangNhap):
        return LoiApi(401, 'chua_dang_nhap_kho', cau)
    if isinstance(e, KhoLoi):
        return LoiApi(502, 'loi_kho', cau)
    return LoiApi(422, 'khong_tai_len_duoc', cau)
