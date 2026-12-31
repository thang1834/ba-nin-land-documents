"""Kiểm file Office (xlsx/docx — bản chất ZIP) trước khi parse trong tiến trình API: chặn zip-bomb
(file nén nhỏ, giải nén phình vài GB làm openpyxl/python-docx nạp hết vào RAM). Chỉ đọc mục lục ZIP
(kích thước khai báo), không giải nén. File không phải ZIP (xls cũ) thì bỏ qua — đường đó qua LibreOffice."""

import io
import zipfile
from pathlib import Path

MAX_TOTAL_BYTES = 200 * 1024 * 1024          # tổng dung lượng giải nén
MAX_ENTRY_BYTES = 100 * 1024 * 1024           # một mục (vd xl/sharedStrings.xml)
MAX_ENTRIES = 10_000


def check_office_zip(source):
    """source: bytes | đường dẫn. Vượt trần → ValueError (câu cho người dùng)."""
    if isinstance(source, (bytes, bytearray)):
        if source[:2] != b'PK':
            return
        source = io.BytesIO(bytes(source))
    elif not zipfile.is_zipfile(source):
        return
    try:
        with zipfile.ZipFile(source) as z:
            entries = z.infolist()
    except zipfile.BadZipFile:
        raise ValueError('file Office hỏng — không đọc được mục lục ZIP') from None
    if len(entries) > MAX_ENTRIES:
        raise ValueError(f'file Office có quá nhiều mục bên trong ({len(entries)} > {MAX_ENTRIES}) — nghi file nén phình')
    total = 0
    for entry in entries:
        if entry.file_size > MAX_ENTRY_BYTES:
            raise ValueError(f'mục {entry.filename} trong file Office giải nén tới {entry.file_size // (1024 * 1024)} MB '
                             f'(tối đa {MAX_ENTRY_BYTES // (1024 * 1024)} MB) — nghi file nén phình')
        total += entry.file_size
        if total > MAX_TOTAL_BYTES:
            raise ValueError(f'file Office giải nén tới hơn {MAX_TOTAL_BYTES // (1024 * 1024)} MB — nghi file nén phình')
