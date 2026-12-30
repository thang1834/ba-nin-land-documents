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

RECORD_FILE = 'don.json'
SAVED, DELETED = 'da_luu', 'da_xoa'
IMAGE_FILES = {'truoc': 'truoc.jpg', 'sau': 'sau.jpg', 'chu_ky': 'chu_ky.png'}
_ID = re.compile(r'\d{8}_\d{6}_[0-9a-f]{4}')
_LOCK = threading.RLock()
_CACHE = {}                     # (gốc, ngày) → (dấu vết, [bản ghi]): cột Theo ngày không đọc lại ngày không đổi


class SavedFormNotFound(LookupError):
    """Không có đơn đã lưu với id này."""


def _timestamp(moment=None):
    return (moment or datetime.now()).replace(microsecond=0).isoformat()


def _write_json(path, folder):
    temp = path.with_name(f'.{path.name}.{os.getpid()}.{threading.get_ident()}.tmp')
    try:
        temp.write_text(json.dumps(folder, ensure_ascii=False, indent=1), encoding='utf-8')
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def day_label(day):
    """'2026-11-09' / date → '09.11.26' (như cột Theo ngày của trang Tiếp nhận)."""
    text = day.isoformat() if isinstance(day, date) else str(day)
    return f'{text[8:10]}.{text[5:7]}.{text[2:4]}'


class SavedFormStore:
    """Sổ đơn đã lưu của MỘT địa bàn (goc = dd['NHAP_DON_DIR'])."""

    def __init__(self, root):
        self.root = Path(root)

    # ---------------------------------------------------------------- đường dẫn
    def folder(self, id_):
        text = str(id_)
        if not _ID.fullmatch(text):
            raise SavedFormNotFound('Mã đơn đã lưu không hợp lệ')
        return self.root / f'{text[:4]}-{text[4:6]}-{text[6:8]}' / text

    def archive_folder(self, id_, moment=None):
        """Thư mục _cu_<giờ>/ (chưa có) trong thư mục của đơn — nơi dời thư mục hồ sơ cũ khi sửa / xóa."""
        base = self.folder(id_)
        stamp = (moment or datetime.now()).strftime('%Y%m%d_%H%M%S')
        name = f'_cu_{stamp}'
        for suffix in range(2, 100):
            if not (base / name).exists():
                break
            name = f'_cu_{stamp}-{suffix}'
        return base / name

    # ---------------------------------------------------------------- đọc
    def read(self, id_):
        try:
            return json.loads((self.folder(id_) / RECORD_FILE).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise SavedFormNotFound('Không còn đơn đã lưu này — tải lại danh sách') from None

    def image(self, id_, kind):
        """bytes ảnh `loai` (chu_ky | truoc | sau) của đơn hoặc None."""
        if kind not in IMAGE_FILES:
            return None
        try:
            return (self.folder(id_) / IMAGE_FILES[kind]).read_bytes()
        except OSError:
            return None

    def days(self):
        """Các ngày có thư mục đơn, mới nhất trước."""
        if not self.root.is_dir():
            return []
        return sorted((p.name for p in self.root.iterdir() if p.is_dir() and len(p.name) == 10 and p.name[4] == '-'), reverse=True)

    def _fingerprint(self, day):
        try:
            return max((p.stat().st_mtime for p in (self.root / str(day)).glob(f'*/{RECORD_FILE}')), default=0)
        except OSError:
            return 0

    def list_day(self, day):
        """Đơn còn hiệu lực (không tính đã xóa) lưu trong ngày, mới nhất trước; file hỏng bỏ qua. Nhớ theo mtime của don.json."""
        day = day.isoformat() if isinstance(day, date) else str(day)
        key, fingerprint = (str(self.root), day), self._fingerprint(day)
        cached = _CACHE.get(key)
        if cached and cached[0] == fingerprint:
            return cached[1]
        results = []
        folder = self.root / day
        if folder.is_dir():
            for entry in sorted((p for p in folder.iterdir() if p.is_dir() and _ID.fullmatch(p.name)), reverse=True):
                try:
                    record = json.loads((entry / RECORD_FILE).read_text(encoding='utf-8'))
                except (OSError, ValueError):
                    continue
                if isinstance(record, dict) and record.get('trang_thai') == SAVED:
                    results.append(record)
        _CACHE[key] = (fingerprint, results)
        return results

    def count_by_day(self, today=None):
        """[(ngày ISO, số đơn)] mới nhất trước; hôm nay luôn có mặt (kể cả 0 đơn), ngày chỉ còn đơn đã xóa thì bỏ."""
        today = (today or datetime.now(timezone(timedelta(hours=7))).date()).isoformat()
        results = [(day, len(self.list_day(day))) for day in sorted(set(self.days()) | {today}, reverse=True)]
        return [(day, count) for day, count in results if count or day == today]

    def search(self, query):
        """Đơn của mọi ngày có mã hoặc họ tên chứa `tu` (bỏ khoảng trắng, không phân biệt hoa thường) → [(ngày ISO, bản ghi)]."""
        key = ''.join(str(query or '').split()).casefold()
        if not key:
            return []
        return [(day, record) for day in self.days() for record in self.list_day(day)
                if key in ''.join(str(record.get('ma') or '').split()).casefold() or key in ''.join(str(record.get('ho_ten') or '').split()).casefold()]

    def find_first(self, predicate):
        """Đơn còn hiệu lực mới nhất mà khop(bản ghi) đúng (ví dụ cùng mã + thôn) → bản ghi | None."""
        for day in self.days():
            for record in self.list_day(day):
                if predicate(record):
                    return record
        return None

    # ---------------------------------------------------------------- ghi
    def _save(self, record, event=None, detail=None, moment=None):
        record['rev'] = int(record.get('rev', 0)) + 1
        record['cap_nhat_luc'] = _timestamp(moment)
        if event:
            record.setdefault('su_kien', []).append({'luc': record['cap_nhat_luc'], 'loai': event, 'chi_tiet': detail or {}})
        _write_json(self.folder(record['id']) / RECORD_FILE, record)
        return record

    def _write_images(self, id_, images):
        """Thư mục của đơn chỉ còn đúng các ảnh trong `anh` {loại: bytes} (loại vắng / None → bỏ file cũ) → [loại đang giữ]."""
        folder = self.folder(id_)
        kept = []
        for kind, name in IMAGE_FILES.items():
            data = (images or {}).get(kind)
            path = folder / name
            if data:
                temp = folder / f'.{name}.part'
                temp.write_bytes(data)
                os.replace(temp, path)
                kept.append(kind)
            else:
                path.unlink(missing_ok=True)
        return kept

    def create(self, fields, images=None, moment=None):
        """Đơn mới (trang_thai da_luu) từ ban_ghi {'ma', 'thon', 'mau', 'ho_ten', 'thua', 'du_lieu', 'form', 'cccd', 'duong_dan', 'phien'}
        + ảnh {loại: bytes} → bản ghi đã lưu."""
        moment = moment or datetime.now()
        with _LOCK:
            while True:
                id_ = f'{moment:%Y%m%d_%H%M%S}_{secrets.token_hex(2)}'
                folder = self.folder(id_)
                if not folder.exists():
                    break
            folder.mkdir(parents=True)
            record = {'id': id_, 'tao_luc': _timestamp(moment), 'cap_nhat_luc': _timestamp(moment), 'rev': 0, 'trang_thai': SAVED, **fields,
                 'anh': self._write_images(id_, images), 'su_kien': []}
            return self._save(record, 'luu', {'ma': record.get('ma'), 'thon': record.get('thon')}, moment)

    def update(self, id_, changes, event, detail=None, images=None, moment=None):
        """Sửa bản ghi (thay: các khóa cần đổi); anh khác None → thay cả bộ ảnh đang giữ. → bản ghi mới."""
        with _LOCK:
            record = self.read(id_)
            record.update(changes)
            if images is not None:
                record['anh'] = self._write_images(id_, images)
            return self._save(record, event, detail, moment)
