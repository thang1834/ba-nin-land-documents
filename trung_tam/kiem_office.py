"""Kiểm file Office (xlsx/docx — bản chất ZIP) trước khi parse trong tiến trình API: chặn zip-bomb
(file nén nhỏ, giải nén phình vài GB làm openpyxl/python-docx nạp hết vào RAM). Chỉ đọc mục lục ZIP
(kích thước khai báo), không giải nén. File không phải ZIP (xls cũ) thì bỏ qua — đường đó qua LibreOffice."""

import io
import zipfile
from pathlib import Path

TONG_TOI_DA = 200 * 1024 * 1024          # tổng dung lượng giải nén
MUC_TOI_DA = 100 * 1024 * 1024           # một mục (vd xl/sharedStrings.xml)
SO_MUC_TOI_DA = 10_000


def kiem_office_zip(nguon):
    """nguon: bytes | đường dẫn. Vượt trần → ValueError (câu cho người dùng)."""
    if isinstance(nguon, (bytes, bytearray)):
        if nguon[:2] != b'PK':
            return
        nguon = io.BytesIO(bytes(nguon))
    elif not zipfile.is_zipfile(nguon):
        return
    try:
        with zipfile.ZipFile(nguon) as z:
            muc = z.infolist()
    except zipfile.BadZipFile:
        raise ValueError('file Office hỏng — không đọc được mục lục ZIP') from None
    if len(muc) > SO_MUC_TOI_DA:
        raise ValueError(f'file Office có quá nhiều mục bên trong ({len(muc)} > {SO_MUC_TOI_DA}) — nghi file nén phình')
    tong = 0
    for m in muc:
        if m.file_size > MUC_TOI_DA:
            raise ValueError(f'mục {m.filename} trong file Office giải nén tới {m.file_size // (1024 * 1024)} MB '
                             f'(tối đa {MUC_TOI_DA // (1024 * 1024)} MB) — nghi file nén phình')
        tong += m.file_size
        if tong > TONG_TOI_DA:
            raise ValueError(f'file Office giải nén tới hơn {TONG_TOI_DA // (1024 * 1024)} MB — nghi file nén phình')
