"""Gói ZIP XÁC ĐỊNH, tải tiếp được (24/11/2026) — gói hồ sơ xuất kèm báo cáo Bước 5 (routers/bao_cao.py) và ZIP của một phần Chia
phiên (routers/ra_soat_chia_gop.py).

Vì sao: gói hồ sơ có thể nhiều GB (báo cáo 14: 6.063 tệp, ~8,4 GB); trước đây ZIP dựng bằng zipfile thành luồng không biết trước độ
dài, đứt mạng sau 45 phút là phải tải lại từ đầu. Ở đây mọi byte của gói tính được trước khi phát: cùng danh sách mục → cùng byte.

- Thứ tự mục giữ nguyên danh sách đưa vào; mục là tệp kho (sha256 + số byte) hoặc nội dung dựng sẵn (bytes). Chỉ đóng gói (ZIP_STORED,
  PDF / ảnh không nén thêm được), không thư mục, không chú thích; giờ của mọi mục là một mốc cố định (`luc`).
- Vị trí từng phần (đầu mục, thân tệp, danh mục trung tâm, phần kết) chỉ phụ thuộc tên + số byte → `co` (Content-Length) và ETag mạnh
  (băm tên + sha256 + số byte + mốc giờ) có ngay; phát một khoảng byte bất kỳ (`phat`) mở thẳng tệp chứa byte đầu, `seek` tới giữa tệp —
  không đọc lại từ đầu gói.
- CRC-32 của tệp kho (cần cho đầu mục và danh mục) lưu đệm cạnh kho (FileStore.crc32): lượt tải đầu tính khi phát tới tệp đó (tệp nhỏ đọc
  một lần vào bộ nhớ, vừa tính vừa phát), lượt tải tiếp chỉ đọc lại số đã lưu.
- ZIP64 khi một tệp / vị trí / danh mục vượt 4 GB hay quá 65.534 mục (như zipfile của Python).
- `chon_khoang` + `tra_loi`: HTTP Range một khoảng (`bytes=a-b`, `a-`, `-n`) → 206; If-Range khác ETag, Range lạ / nhiều khoảng → 200
  cả gói; khoảng ngoài gói → 416. Tệp kho mất giữa lúc phát → TepThieu: kết nối đứt (byte đã hứa không phát bừa được), tải tiếp sau.
"""

import base64
import hashlib
import json
import re
import struct
import zlib
from bisect import bisect_right
from datetime import datetime

from starlette.responses import Response, StreamingResponse

from trung_tam.dau_tep import file_name_prefix as content_disposition

CHUNK_SIZE = 1024 * 1024
READ_WHOLE_LIMIT = 64 * 1024 * 1024             # tệp chưa có CRC lưu sẵn, nhỏ hơn ngần này: đọc một lần vào bộ nhớ, tính CRC rồi phát luôn
VERSION = 1                             # đổi cách xếp byte thì tăng — ETag đổi theo, trình duyệt không ghép nhầm hai bản
_LIMIT_32 = 0xFFFFFFFF
_LIMIT_16 = 0xFFFF
_RANGE_PATTERN = re.compile(r'\s*bytes\s*=\s*(\d*)\s*-\s*(\d*)\s*', re.I)


class MissingFile(Exception):
    """Tệp kho của một mục không mở được / ngắn hơn số byte đã tính lúc dựng gói."""


def _dos_datetime(moment):
    """datetime (giờ Việt Nam, không múi) → (ngày, giờ) kiểu DOS; không có / trước 1980 → 01/01/1980 00:00."""
    if moment is None or moment.year < 1980:
        return (0 << 9) | (1 << 5) | 1, 0
    return ((moment.year - 1980) << 9) | (moment.month << 5) | moment.day, (moment.hour << 11) | (moment.minute << 5) | (moment.second // 2)


class _Entry:
    __slots__ = ('name', 'name_bytes', 'size', 'sha', 'data', 'offset', 'crc', 'z64', 'zip64_offset', 'version_needed', 'flags', 'local_extra', 'central_extra')

    def __init__(self, name, source, offset):
        self.name, self.name_bytes, self.offset, self.crc = name, name.encode('utf-8'), offset, None
        if isinstance(source, (bytes, bytearray)):
            self.sha, self.data, self.size = None, bytes(source), len(source)
        else:
            (self.sha, self.size), self.data = source, None
        self.z64 = self.size >= _LIMIT_32
        self.zip64_offset = offset >= _LIMIT_32
        self.version_needed = 45 if self.z64 or self.zip64_offset else 20
        self.flags = 0 if name.isascii() else 0x800                    # tên UTF-8
        self.local_extra = struct.pack('<HHQQ', 1, 16, self.size, self.size) if self.z64 else b''
        fields = ([self.size, self.size] if self.z64 else []) + ([offset] if self.zip64_offset else [])
        self.central_extra = struct.pack(f'<HH{len(fields)}Q', 1, 8 * len(fields), *fields) if fields else b''

    @property
    def local_header_size(self):
        return 30 + len(self.name_bytes) + len(self.local_extra)

    @property
    def central_size(self):
        return 46 + len(self.name_bytes) + len(self.central_extra)


class ZipPackage:
    def __init__(self, entries, timestamp=None, store=None):
        """muc: [(tên trong ZIP, nguồn)] — nguồn là bytes (nội dung dựng sẵn) hoặc (sha256, số byte) của tệp trong `kho` (FileStore).
        luc: mốc giờ ghi cho mọi mục (datetime giờ Việt Nam, không múi)."""
        self.timestamp, self._store = timestamp, store
        self._dos_date, self._dos_time = _dos_datetime(timestamp)
        self._entries, self._parts, offset = [], [], 0                    # phần: (vị trí đầu, độ dài, kiểu, chỉ số mục)
        for index, (name, source) in enumerate(entries):
            entry = _Entry(name, source, offset)
            self._entries.append(entry)
            self._parts.append((offset, entry.local_header_size, 'dau', index))
            offset += entry.local_header_size
            if entry.size:
                self._parts.append((offset, entry.size, 'than', index))
                offset += entry.size
        count, central_offset, central_size = len(self._entries), offset, sum(entry.central_size for entry in self._entries)
        if central_size:
            self._parts.append((offset, central_size, 'cd', None))
            offset += central_size
        end = b''
        if count >= _LIMIT_16 or central_offset >= _LIMIT_32 or central_size >= _LIMIT_32:
            end = (struct.pack('<4sQ2H2L4Q', b'PK\x06\x06', 44, 45, 45, 0, 0, count, count, central_size, central_offset)
                   + struct.pack('<4sLQL', b'PK\x06\x07', 0, central_offset + central_size, 1))
        self._end_record = end + struct.pack('<4s4H2LH', b'PK\x05\x06', 0, 0, min(count, _LIMIT_16), min(count, _LIMIT_16), min(central_size, _LIMIT_32),
                                      min(central_offset, _LIMIT_32), 0)
        self._parts.append((offset, len(self._end_record), 'het', None))
        self.size = offset + len(self._end_record)
        self._part_starts = [part[0] for part in self._parts]
        self._cd = None
        self._crc_by_sha = {}                                       # sha256 → CRC đã biết trong gói này (một tệp kho nhiều tên)
        self._ready = None                                         # (chỉ số mục, nội dung) của tệp nhỏ vừa đọc cả vào bộ nhớ
        seed = json.dumps([VERSION, self._dos_date, self._dos_time, [[entry.name, entry.size, entry.sha or hashlib.sha256(entry.data).hexdigest()] for entry in self._entries]],
                         ensure_ascii=False, separators=(',', ':'))
        self.etag = '"' + hashlib.sha256(seed.encode('utf-8')).hexdigest()[:40] + '"'

    @property
    def file_count(self):
        return sum(1 for entry in self._entries if entry.sha is not None)

    # ---------------------------------------------------------------------------------------------------- lưu trong vé tải / dựng lại
    def to_json(self):
        """Dạng JSON giữ trong vé tải (trung_tam/ve_tai.py): dựng lại bằng tu_json ra đúng từng byte."""
        return {'luc': self.timestamp.isoformat() if self.timestamp else None,
                'muc': [[entry.name, entry.sha, entry.size] if entry.sha else [entry.name, None, base64.b64encode(entry.data).decode('ascii')] for entry in self._entries]}

    @classmethod
    def from_json(cls, data, store):
        entries = [(name, (sha, size) if sha else base64.b64decode(size)) for name, sha, size in data['muc']]
        return cls(entries, datetime.fromisoformat(data['luc']) if data.get('luc') else None, store)

    # ---------------------------------------------------------------------------------------------------- byte của từng phần
    def _crc(self, index):
        entry = self._entries[index]
        if entry.crc is None:
            if entry.sha is None:
                entry.crc = zlib.crc32(entry.data)
            elif (known := self._crc_by_sha.get(entry.sha)) is not None:
                entry.crc = known
            else:
                entry.crc = self._crc_by_sha[entry.sha] = self._store.crc32(entry.sha)
        return entry.crc

    def _read_whole(self, entry):
        try:
            with open(self._store.open_file(entry.sha), 'rb') as file:
                content = file.read(entry.size + 1)
        except Exception as error:                               # noqa: BLE001 — tệp rời kho / Drive không tải về được
            raise MissingFile(entry.name) from error
        if len(content) != entry.size:
            raise MissingFile(entry.name)
        return content

    def _local_header(self, index):
        entry = self._entries[index]
        if entry.crc is None and entry.sha is not None and entry.size <= READ_WHOLE_LIMIT:
            entry.crc = self._crc_by_sha.get(entry.sha)
            if entry.crc is None:
                entry.crc = self._store.saved_crc32(entry.sha)
            if entry.crc is None:                                # chưa có CRC lưu sẵn: đọc tệp một lần, tính CRC, phát thân từ bộ nhớ
                content = self._read_whole(entry)
                entry.crc, self._ready = self._store.crc32(entry.sha, content), (index, content)
            self._crc_by_sha[entry.sha] = entry.crc
        size = _LIMIT_32 if entry.z64 else entry.size
        return struct.pack('<4s5H3L2H', b'PK\x03\x04', entry.version_needed, entry.flags, 0, self._dos_time, self._dos_date, self._crc(index), size, size, len(entry.name_bytes),
                           len(entry.local_extra)) + entry.name_bytes + entry.local_extra

    def _central_directory(self):
        if self._cd is None:
            directory = bytearray()
            for index, entry in enumerate(self._entries):
                size = _LIMIT_32 if entry.z64 else entry.size
                directory += struct.pack('<4s6H3L5H2L', b'PK\x01\x02', entry.version_needed, entry.version_needed, entry.flags, 0, self._dos_time, self._dos_date, self._crc(index), size, size,
                                  len(entry.name_bytes), len(entry.central_extra), 0, 0, 0, 0, _LIMIT_32 if entry.zip64_offset else entry.offset)
                directory += entry.name_bytes + entry.central_extra
            self._cd = bytes(directory)
        return self._cd

    def _body(self, index, start, end):
        entry = self._entries[index]
        if entry.data is not None:
            yield entry.data[start:end]
            return
        if self._ready is not None and self._ready[0] == index:
            content = self._ready[1]
            for at in range(start, end, CHUNK_SIZE):
                yield content[at:min(at + CHUNK_SIZE, end)]
            if end == entry.size:
                self._ready = None
            return
        try:
            file = open(self._store.open_file(entry.sha), 'rb')
        except Exception as error:                               # noqa: BLE001
            raise MissingFile(entry.name) from error
        with file:
            file.seek(start)
            remaining = end - start
            while remaining:
                chunk = file.read(min(CHUNK_SIZE, remaining))
                if not chunk:
                    raise MissingFile(entry.name)
                remaining -= len(chunk)
                yield chunk

    def _chunks(self, first, last):
        at, offset = bisect_right(self._part_starts, first) - 1, first
        while offset <= last:
            part_start, part_length, kind, index = self._parts[at]
            start, end = offset - part_start, min(part_length, last + 1 - part_start)
            if kind == 'than':
                yield from self._body(index, start, end)
            else:
                yield (self._local_header(index) if kind == 'dau' else self._central_directory() if kind == 'cd' else self._end_record)[start:end]
            offset, at = part_start + end, at + 1

    def emit(self, first=0, last=None):
        """Byte [dau, cuoi] (cả hai đầu tính) của gói, từng khúc ~1 MB (đầu mục nhỏ gom lại, không phát từng mẩu)."""
        last = self.size - 1 if last is None else last
        buffer = bytearray()
        for chunk in self._chunks(first, last):
            if not buffer and len(chunk) >= CHUNK_SIZE:
                yield chunk
                continue
            buffer += chunk
            if len(buffer) >= CHUNK_SIZE:
                yield bytes(buffer)
                buffer.clear()
        if buffer:
            yield bytes(buffer)


# -------------------------------------------------------------------------------------------------------- HTTP Range
def choose_range(headers, package):
    """Header của yêu cầu → (byte đầu, byte cuối) phải phát; None = Range ngoài gói (416). Không có Range, If-Range không khớp ETag (kể cả
    If-Range kiểu ngày — gói không gửi Last-Modified), Range lạ hay nhiều khoảng → cả gói."""
    whole = (0, package.size - 1)
    range_header = headers.get('range')
    if not range_header or ((if_range := headers.get('if-range')) is not None and if_range.strip() != package.etag):
        return whole
    match = _RANGE_PATTERN.fullmatch(range_header)
    if not match or not (match[1] or match[2]):
        return whole
    if not match[1]:
        suffix = int(match[2])
        return (max(0, package.size - suffix), package.size - 1) if suffix else None
    start, end = int(match[1]), int(match[2]) if match[2] else None
    if end is not None and end < start:
        return whole
    return (start, package.size - 1 if end is None else min(end, package.size - 1)) if start < package.size else None


class _PackageStream(StreamingResponse):
    """StreamingResponse đóng luồng phát (tệp kho đang mở, nội dung tệp nhỏ đọc sẵn ≤ 64 MB) NGAY khi trả lời xong hay người tải ngắt
    giữa chừng. Starlette bỏ dở iterator khi mất kết nối: luồng nằm trong vòng tham chiếu, chỉ đóng khi bộ gom rác chạy — đo 24/11/2026
    (uvicorn thật, ngắt giữa tệp 4 GB): tệp vẫn mở tới gc.collect(); trình quản lý tải mở / ngắt nhiều kết nối thì giữ nhiều tệp + bộ nhớ."""

    def __init__(self, stream, **kwargs):
        super().__init__(stream, **kwargs)
        self._stream = stream

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            try:
                self._stream.close()            # không luồng nào đang chạy nó: anyio chờ lượt next() đang chạy xong rồi mới thoát
            except ValueError:                 # "generator already executing": để bộ gom rác đóng như trước
                pass


def reply(package, byte_range, name, load_next=True):
    """Trả lời tải gói: 200 cả gói / 206 một khoảng / 416 (khoang None). tai_tiep=False: gói không xác định (dựng lại mỗi lần) — không
    nhận Range, luôn 200 cả gói."""
    # filename ASCII dự phòng + filename* UTF-8 như mọi header tên file (#1041, dau_tep.py) — trước chỉ có filename*
    headers = {'Content-Disposition': content_disposition(name), 'Cache-Control': 'private, no-store, no-transform'}
    if load_next:
        headers.update({'Accept-Ranges': 'bytes', 'ETag': package.etag})
    else:
        headers['Accept-Ranges'], byte_range = 'none', (0, package.size - 1)
    if byte_range is None:
        return Response(status_code=416, headers={**headers, 'Content-Range': f'bytes */{package.size}'})
    start, end = byte_range
    headers['Content-Length'] = str(end - start + 1)
    if (start, end) == (0, package.size - 1):
        return _PackageStream(package.emit(start, end), media_type='application/zip', headers=headers)
    headers['Content-Range'] = f'bytes {start}-{end}/{package.size}'
    return _PackageStream(package.emit(start, end), status_code=206, media_type='application/zip', headers=headers)
