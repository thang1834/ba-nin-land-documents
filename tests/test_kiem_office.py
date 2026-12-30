"""#1028: file Office nén phình (zip-bomb) bị chặn trước khi parse, file thường qua."""
import io
import zipfile

import pytest

from trung_tam.kiem_office import check_office_zip


def _zip(muc):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for ten, du_lieu in muc.items():
            z.writestr(ten, du_lieu)
    return buf.getvalue()


def test_kiem_office_zip_chan_nen_phinh():
    check_office_zip(_zip({'xl/sharedStrings.xml': b'<si/>' * 1000}))          # file thường: qua
    check_office_zip(b'khong phai zip')                                        # xls cũ: bỏ qua
    phinh = _zip({'xl/sharedStrings.xml': b'0' * (101 * 1024 * 1024)})       # nén còn rất nhỏ
    assert len(phinh) < 1024 * 1024
    with pytest.raises(ValueError, match='nén phình'):
        check_office_zip(phinh)
