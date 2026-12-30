"""Phiên đơn của trang Nhập đơn đăng ký (10/11/2026): ảnh CCCD hai mặt + chữ ký điện thoại gửi lên cho ĐƠN ĐANG MỞ trên máy tính.

Thư mục data/_he_thong/tiep_nhan/_don/ (theo máy, không theo địa bàn):
  current.json            {"id": "<id>"} — đơn đang mở; trang Nhập đơn đặt khi mở trang / bấm Đơn mới, điện thoại gửi ảnh vào đây
                           nên chụp xong người này chuyển sang người kế tiếp không phải quét lại mã QR.
  <id>/phien.json          {"id", "tao_luc", "rev", "anh": {loai: {"tep", "rong", "cao", "luc", "cat"}}, "cccd": {so, ho_ten, …, nguon}}
  <id>/truoc.jpg, sau.jpg  thẻ đã cắt và nắn phẳng (cccd.cut_card), chu_ky.png nét đen nền trong suốt.

Ai ghi: máy chủ giao diện (tạo phiên, ảnh chọn từ file hoặc kéo về từ máy chủ trung tâm — ui/api/routers/nhap_don.py; máy chủ
tiếp nhận 8510 từng ghi ảnh điện thoại vào đây, đã bỏ 16/11/2026); máy chủ trung tâm cho trang Nhập đơn trên bản web (trung_tam/routers/
nhap_don.py, 16/11/2026: một KhoDon riêng của máy chủ, id phiên = id đơn đang mở trong CSDL — ensure) — mỗi lần ghi phien.json là ghi tạm rồi đổi tên (nguyên
tử), khóa trong tiến trình cho hai yêu cầu cùng lúc. Phiên cũ hơn KEEP_HOUR giờ bị xóa khi tạo phiên mới: ảnh CCCD không nằm lại máy.
"""

import io
import json
import os
import secrets
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path

from may_chu import anh as IMAGE
from may_chu import cccd

DIR_NAME = '_don'
CURRENT = 'hien_tai.json'
KIND = ('truoc', 'sau', 'chu_ky')
KIND_NAMES = {'truoc': 'Mặt trước', 'sau': 'Mặt sau', 'chu_ky': 'Chữ ký'}
FILE_NAMES = {'truoc': 'truoc.jpg', 'sau': 'sau.jpg', 'chu_ky': 'chu_ky.png'}
KEEP_HOUR = 24
_LOCK = threading.Lock()
_CARD_READ_LOCK = threading.Lock()     # hai mặt thẻ gửi gần nhau: mặt gửi sau chờ mặt trước ghi xong rồi mới đọc lại cả hai (không mất kết quả QR)


class MissingSession(LookupError):
    """Phiên đơn không còn (đã xóa / id lạ)."""


def _now_text():
    return datetime.now().isoformat(timespec='seconds')


def _write_json(path, data):
    temp = path.with_name(f'.{path.name}.{os.getpid()}.tam')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(temp, path)


def _valid(session_id):
    return isinstance(session_id, str) and len(session_id) == 16 and all(char in '0123456789abcdef' for char in session_id)


class FormStore:
    def __init__(self, intake_root):
        self.original = Path(intake_root) / DIR_NAME

    def _folder(self, session_id):
        if not _valid(session_id):
            raise MissingSession('Mã đơn không hợp lệ')
        return self.original / session_id

    def create_session(self):
        """Phiên mới, thành đơn đang mở → id. Dọn phiên cũ."""
        session_id = secrets.token_hex(8)
        with _LOCK:
            folder = self._folder(session_id)
            folder.mkdir(parents=True)
            _write_json(folder / 'phien.json', {'id': session_id, 'tao_luc': _now_text(), 'rev': 0, 'anh': {}, 'cccd': {}})
            _write_json(self.original / CURRENT, {'id': session_id})
        self.clean_up(keep=session_id)
        return session_id

    def ensure(self, session_id):
        """Phiên id_ chưa có thì tạo (không đổi đơn đang mở, không dọn) → True khi vừa tạo. Máy chủ trung tâm giữ ảnh đã xử lý của
        đơn đang mở trên bản web theo id của đơn đó (16/11/2026)."""
        folder = self._folder(session_id)
        with _LOCK:
            if (folder / 'phien.json').is_file():
                return False
            folder.mkdir(parents=True, exist_ok=True)
            _write_json(folder / 'phien.json', {'id': session_id, 'tao_luc': _now_text(), 'rev': 0, 'anh': {}, 'cccd': {}})
        return True

    def set_current(self, session_id):
        """Đơn id_ (vẫn còn) thành đơn đang mở — trang Nhập đơn nạp lại đơn của mình khi tab khác đã mở đơn khác."""
        self.read(session_id)
        with _LOCK:
            _write_json(self.original / CURRENT, {'id': session_id})

    def current(self):
        """id đơn đang mở (còn thư mục) hoặc None."""
        try:
            session_id = json.loads((self.original / CURRENT).read_text(encoding='utf-8')).get('id')
        except (OSError, ValueError, AttributeError):
            return None
        return session_id if _valid(session_id) and (self.original / session_id / 'phien.json').is_file() else None

    def read(self, session_id):
        try:
            return json.loads((self._folder(session_id) / 'phien.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise MissingSession('Đơn này đã đóng trên máy tính — mở lại trang Nhập đơn đăng ký') from None

    def paths(self, session_id, kind):
        """Path ảnh loai của đơn (có thể chưa có file)."""
        if kind not in FILE_NAMES:
            raise ValueError(f'Loại ảnh "{kind}" không có (chỉ: {", ".join(KIND)})')
        return self._folder(session_id) / FILE_NAMES[kind]

    def image(self, session_id, kind):
        """bytes ảnh loai hoặc None khi chưa gửi."""
        try:
            return self.paths(session_id, kind).read_bytes()
        except (OSError, MissingSession):
            return None

    def save_image(self, session_id, kind, data, image_qr=()):
        """Ảnh điện thoại gửi → chuẩn hóa (mặt CCCD: xoay EXIF, cắt thẻ — thẻ trình duyệt đã cắt sẵn thì không tìm khung lại,
        cccd.card_cut_ready; chữ ký: nét đen nền trong suốt), ghi file, đọc lại họ tên + số CCCD khi là mặt thẻ → phien.json mới. anh_qr:
        vùng mã QR cắt từ ảnh chụp gốc trình duyệt gửi kèm (bytes JPEG) — đọc QR trên đó trước. ANH.AnhKhongHopLe / AnhHong /
        cccd.ChuaKy / ValueError khi ảnh không dùng được."""
        folder = self._folder(session_id)
        self.read(session_id)
        from PIL import Image
        warnings = []
        if kind == 'chu_ky':
            output, cropped = cccd.normalize_signature(data), False
        elif kind in ('truoc', 'sau'):
            original = IMAGE.normalize_image(data)[0]
            result = cccd.card_cut_ready(original) if cccd.invalid_card_cut_ready(original) else cccd.scan_card(original)
            output, cropped, warnings = result['anh'], result['cat'], result['canh_bao']
        else:
            raise ValueError(f'Loại ảnh "{kind}" không có (chỉ: {", ".join(KIND)})')
        width, height = Image.open(io.BytesIO(output)).size
        if kind == 'chu_ky':
            return self._write_image(folder, session_id, kind, output, width, height, cropped, None)
        with _CARD_READ_LOCK:
            other = 'sau' if kind == 'truoc' else 'truoc'
            both = {kind: output, other: self.image(session_id, other)}
            reread = cccd.read_cccd(both['truoc'], both['sau'], original_images=(*image_qr, original)) or {}
            if kind == 'sau' and reread.get('nguon') != 'qr':
                # mã QR đọc từ ảnh GỐC mặt trước (độ phân giải cao) lúc gửi mặt trước chắc hơn đọc lại ảnh đã cắt 1012 px (mã QR dày
                # ở ngưỡng giải được — nén lại một lần là hỏng, ảnh thật 11/11/2026): giữ, không hạ xuống chữ in
                previous = self.read(session_id).get('cccd') or {}
                if previous.get('nguon') == 'qr':
                    reread = previous
            return self._write_image(folder, session_id, kind, output, width, height, cropped, reread, warnings)

    def _write_image(self, folder, session_id, kind, output, width, height, cropped, reread, warnings=()):
        with _LOCK:
            session = self.read(session_id)
            temp = folder / f'.{FILE_NAMES[kind]}.{os.getpid()}.tam'
            temp.write_bytes(output)
            os.replace(temp, folder / FILE_NAMES[kind])
            session['anh'][kind] = {'tep': FILE_NAMES[kind], 'rong': width, 'cao': height, 'luc': _now_text(), 'cat': cropped}
            if warnings:                           # lời hướng dẫn chụp lại (cccd.evaluate: mờ, lóa, thẻ nhỏ, sát mép, tối)
                session['anh'][kind]['canh_bao'] = list(warnings)
            if reread is not None:
                session['cccd'] = reread
            session['rev'] = int(session.get('rev', 0)) + 1
            _write_json(folder / 'phien.json', session)
        return session

    def load_ready(self, session_id, images, cccd=None):
        """Phiên vừa tạo cho việc SỬA một đơn đã lưu (trang Nhập đơn, 11/11/2026): chép sẵn ảnh đã chuẩn hóa của đơn đó ({loại: bytes} —
        thẻ đã cắt, chữ ký nền trong suốt; không xử lý lại) và kết quả đọc thẻ → phien.json mới. Loại lạ / ảnh không mở được bỏ qua."""
        from PIL import Image
        folder = self._folder(session_id)
        with _CARD_READ_LOCK, _LOCK:
            session = self.read(session_id)
            for kind, content in (images or {}).items():
                if kind not in FILE_NAMES or not content:
                    continue
                try:
                    width, height = Image.open(io.BytesIO(content)).size
                except (OSError, ValueError):
                    continue
                temp = folder / f'.{FILE_NAMES[kind]}.{os.getpid()}.tam'
                temp.write_bytes(content)
                os.replace(temp, folder / FILE_NAMES[kind])
                session['anh'][kind] = {'tep': FILE_NAMES[kind], 'rong': width, 'cao': height, 'luc': _now_text(), 'cat': kind != 'chu_ky'}
            if cccd:
                session['cccd'] = dict(cccd)
            session['rev'] = int(session.get('rev', 0)) + 1
            _write_json(folder / 'phien.json', session)
        return session

    def delete_image(self, session_id, kind):
        path = self.paths(session_id, kind)
        with _CARD_READ_LOCK, _LOCK:
            session = self.read(session_id)
            if session['anh'].pop(kind, None) is None:
                return session
            try:
                path.unlink()
            except OSError:
                pass
            if kind in ('truoc', 'sau'):
                session['cccd'] = {}
            session['rev'] = int(session.get('rev', 0)) + 1
            _write_json(path.parent / 'phien.json', session)
        return session

    def clean_up(self, keep=None, hour=KEEP_HOUR):
        """Xóa thư mục phiên cũ hơn `gio` giờ (theo giờ sửa), trừ phiên giu và đơn đang mở."""
        if not self.original.is_dir():
            return
        cutoff = time.time() - hour * 3600
        keep_ids = {keep, self.current()}
        for entry in self.original.iterdir():
            if entry.is_dir() and entry.name not in keep_ids and _valid(entry.name):
                try:
                    if entry.stat().st_mtime < cutoff:
                        shutil.rmtree(entry, ignore_errors=True)
                except OSError:
                    pass


def gon(session):
    """Phần trạng thái gửi cho điện thoại: không có đường dẫn, chỉ loại ảnh đã có (cắt được thẻ chưa, lời hướng dẫn chụp lại nếu có)
    + rev + họ tên / số / ngày sinh đã đọc (ngày sinh từ mã QR thẻ — trang Nhập đơn điền ô Năm sinh, PL01 (2), 16/11/2026)."""
    if not session:
        return {'id': None}
    card = session.get('cccd') or {}
    # cho: thẻ trình duyệt cắt sẵn, máy chủ Rust đã đọc QR, còn chờ máy thợ làm rõ / đọc chữ in (việc anh_don — 02/12/2026)
    images = {key: {'cat': value.get('cat', False), **({'canh_bao': value['canh_bao']} if value.get('canh_bao') else {}),
               **({'cho': True} if value.get('cho') else {})}
           for key, value in (session.get('anh') or {}).items()}
    return {'id': session['id'], 'rev': session.get('rev', 0), 'anh': images,
            'cccd': {key: card.get(key, '') for key in ('so', 'ho_ten', 'ngay_sinh', 'nguon')}}
