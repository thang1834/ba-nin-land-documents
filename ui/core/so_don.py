"""
Sổ đơn đã lưu của trang Nhập đơn đăng ký (11/11/2026 — người dùng: trang Nhập đơn "hiển thị theo ngày, thu thập được bao nhiêu" như trang
Tiếp nhận, và sửa / xóa / chụp lại CCCD của đơn đã lưu).

data/<địa bàn>/nhap_don/<YYYY-MM-DD>/<id>/ — mỗi lần Lưu vào hồ sơ một thư mục (ngày là ngày lưu lần đầu; sửa sau đó vẫn ở ngày đó):
  don.json          {'id', 'tao_luc', 'cap_nhat_luc', 'rev', 'trang_thai' (da_luu | da_xoa), 'ma', 'thon', 'mau', 'ho_ten', 'thua'
                    [{'to', 'thua'}], 'du_lieu' (thân du_lieu trang gửi lúc lưu), 'form' (trạng thái ô nhập của trình duyệt — nạp lại để sửa),
                    'anh' [loại ảnh đang giữ], 'cccd' (kết quả đọc thẻ), 'duong_dan' (thư mục hồ sơ, tương đối địa bàn), 'phien', 'su_kien'}
  chu_ky.png, truoc.jpg, sau.jpg   ảnh của phiên đơn lúc lưu (phiên đơn điện thoại bị dọn sau 24 giờ) — sửa đơn dựng lại được PDF có chữ
                    ký và trang CCCD. Ảnh CCCD là dữ liệu cá nhân, cùng loại với "<Mã> - GT.pdf" đã nằm trong hồ sơ của địa bàn.
  _cu_<giờ>/<Mã>/   thư mục hồ sơ (PDF) của lần lưu trước khi sửa, hoặc của đơn đã xóa — không xóa byte nào.

id = <YYYYMMDD>_<HHMMSS>_<4 hex>. don.json ghi qua file tạm + os.replace, mỗi lần ghi tăng rev. Chỉ máy chủ giao diện ghi (một tiến
trình), khóa trong tiến trình cho hai yêu cầu cùng lúc. Chỉ chế độ máy. Phần thuần — router: ui/api/routers/nhap_don.py.
"""

import json
import os
import re
import secrets
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

TEP = 'don.json'
DA_LUU, DA_XOA = 'da_luu', 'da_xoa'
TEP_ANH = {'truoc': 'truoc.jpg', 'sau': 'sau.jpg', 'chu_ky': 'chu_ky.png'}
_ID = re.compile(r'\d{8}_\d{6}_[0-9a-f]{4}')
_KHOA = threading.RLock()
_NHO = {}                     # (gốc, ngày) → (dấu vết, [bản ghi]): cột Theo ngày không đọc lại ngày không đổi


class KhongCo(LookupError):
    """Không có đơn đã lưu với id này."""


def _gio(luc=None):
    return (luc or datetime.now()).replace(microsecond=0).isoformat()


def _ghi_json(f, d):
    tam = f.with_name(f'.{f.name}.{os.getpid()}.{threading.get_ident()}.tmp')
    try:
        tam.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
        os.replace(tam, f)
    finally:
        tam.unlink(missing_ok=True)


def nhan_ngay(ngay):
    """'2026-11-09' / date → '09.11.26' (như cột Theo ngày của trang Tiếp nhận)."""
    s = ngay.isoformat() if isinstance(ngay, date) else str(ngay)
    return f'{s[8:10]}.{s[5:7]}.{s[2:4]}'


class SoDon:
    """Sổ đơn đã lưu của MỘT địa bàn (goc = dd['NHAP_DON_DIR'])."""

    def __init__(self, goc):
        self.goc = Path(goc)

    # ---------------------------------------------------------------- đường dẫn
    def thu_muc(self, id_):
        s = str(id_)
        if not _ID.fullmatch(s):
            raise KhongCo('Mã đơn đã lưu không hợp lệ')
        return self.goc / f'{s[:4]}-{s[4:6]}-{s[6:8]}' / s

    def thu_muc_cu(self, id_, luc=None):
        """Thư mục _cu_<giờ>/ (chưa có) trong thư mục của đơn — nơi dời thư mục hồ sơ cũ khi sửa / xóa."""
        goc = self.thu_muc(id_)
        gio = (luc or datetime.now()).strftime('%Y%m%d_%H%M%S')
        ten = f'_cu_{gio}'
        for n in range(2, 100):
            if not (goc / ten).exists():
                break
            ten = f'_cu_{gio}-{n}'
        return goc / ten

    # ---------------------------------------------------------------- đọc
    def doc(self, id_):
        try:
            return json.loads((self.thu_muc(id_) / TEP).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise KhongCo('Không còn đơn đã lưu này — tải lại danh sách') from None

    def anh(self, id_, loai):
        """bytes ảnh `loai` (chu_ky | truoc | sau) của đơn hoặc None."""
        if loai not in TEP_ANH:
            return None
        try:
            return (self.thu_muc(id_) / TEP_ANH[loai]).read_bytes()
        except OSError:
            return None

    def cac_ngay(self):
        """Các ngày có thư mục đơn, mới nhất trước."""
        if not self.goc.is_dir():
            return []
        return sorted((p.name for p in self.goc.iterdir() if p.is_dir() and len(p.name) == 10 and p.name[4] == '-'), reverse=True)

    def _dau_vet(self, ngay):
        try:
            return max((p.stat().st_mtime for p in (self.goc / str(ngay)).glob(f'*/{TEP}')), default=0)
        except OSError:
            return 0

    def liet_ke_ngay(self, ngay):
        """Đơn còn hiệu lực (không tính đã xóa) lưu trong ngày, mới nhất trước; file hỏng bỏ qua. Nhớ theo mtime của don.json."""
        ngay = ngay.isoformat() if isinstance(ngay, date) else str(ngay)
        khoa, vet = (str(self.goc), ngay), self._dau_vet(ngay)
        co = _NHO.get(khoa)
        if co and co[0] == vet:
            return co[1]
        out = []
        d = self.goc / ngay
        if d.is_dir():
            for t in sorted((p for p in d.iterdir() if p.is_dir() and _ID.fullmatch(p.name)), reverse=True):
                try:
                    r = json.loads((t / TEP).read_text(encoding='utf-8'))
                except (OSError, ValueError):
                    continue
                if isinstance(r, dict) and r.get('trang_thai') == DA_LUU:
                    out.append(r)
        _NHO[khoa] = (vet, out)
        return out

    def dem_theo_ngay(self, hom_nay=None):
        """[(ngày ISO, số đơn)] mới nhất trước; hôm nay luôn có mặt (kể cả 0 đơn), ngày chỉ còn đơn đã xóa thì bỏ."""
        hom_nay = (hom_nay or datetime.now(timezone(timedelta(hours=7))).date()).isoformat()
        out = [(n, len(self.liet_ke_ngay(n))) for n in sorted(set(self.cac_ngay()) | {hom_nay}, reverse=True)]
        return [(n, so) for n, so in out if so or n == hom_nay]

    def tim(self, tu):
        """Đơn của mọi ngày có mã hoặc họ tên chứa `tu` (bỏ khoảng trắng, không phân biệt hoa thường) → [(ngày ISO, bản ghi)]."""
        khoa = ''.join(str(tu or '').split()).casefold()
        if not khoa:
            return []
        return [(n, r) for n in self.cac_ngay() for r in self.liet_ke_ngay(n)
                if khoa in ''.join(str(r.get('ma') or '').split()).casefold() or khoa in ''.join(str(r.get('ho_ten') or '').split()).casefold()]

    def tim_dau(self, khop):
        """Đơn còn hiệu lực mới nhất mà khop(bản ghi) đúng (ví dụ cùng mã + thôn) → bản ghi | None."""
        for n in self.cac_ngay():
            for r in self.liet_ke_ngay(n):
                if khop(r):
                    return r
        return None

    # ---------------------------------------------------------------- ghi
    def _luu(self, r, su_kien=None, chi_tiet=None, luc=None):
        r['rev'] = int(r.get('rev', 0)) + 1
        r['cap_nhat_luc'] = _gio(luc)
        if su_kien:
            r.setdefault('su_kien', []).append({'luc': r['cap_nhat_luc'], 'loai': su_kien, 'chi_tiet': chi_tiet or {}})
        _ghi_json(self.thu_muc(r['id']) / TEP, r)
        return r

    def _ghi_anh(self, id_, anh):
        """Thư mục của đơn chỉ còn đúng các ảnh trong `anh` {loại: bytes} (loại vắng / None → bỏ file cũ) → [loại đang giữ]."""
        d = self.thu_muc(id_)
        giu = []
        for loai, ten in TEP_ANH.items():
            b = (anh or {}).get(loai)
            f = d / ten
            if b:
                tam = d / f'.{ten}.part'
                tam.write_bytes(b)
                os.replace(tam, f)
                giu.append(loai)
            else:
                f.unlink(missing_ok=True)
        return giu

    def tao(self, ban_ghi, anh=None, luc=None):
        """Đơn mới (trang_thai da_luu) từ ban_ghi {'ma', 'thon', 'mau', 'ho_ten', 'thua', 'du_lieu', 'form', 'cccd', 'duong_dan', 'phien'}
        + ảnh {loại: bytes} → bản ghi đã lưu."""
        luc = luc or datetime.now()
        with _KHOA:
            while True:
                id_ = f'{luc:%Y%m%d_%H%M%S}_{secrets.token_hex(2)}'
                d = self.thu_muc(id_)
                if not d.exists():
                    break
            d.mkdir(parents=True)
            r = {'id': id_, 'tao_luc': _gio(luc), 'cap_nhat_luc': _gio(luc), 'rev': 0, 'trang_thai': DA_LUU, **ban_ghi,
                 'anh': self._ghi_anh(id_, anh), 'su_kien': []}
            return self._luu(r, 'luu', {'ma': r.get('ma'), 'thon': r.get('thon')}, luc)

    def cap_nhat(self, id_, thay, su_kien, chi_tiet=None, anh=None, luc=None):
        """Sửa bản ghi (thay: các khóa cần đổi); anh khác None → thay cả bộ ảnh đang giữ. → bản ghi mới."""
        with _KHOA:
            r = self.doc(id_)
            r.update(thay)
            if anh is not None:
                r['anh'] = self._ghi_anh(id_, anh)
            return self._luu(r, su_kien, chi_tiet, luc)
