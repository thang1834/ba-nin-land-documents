"""Gói ZIP xác định, tải tiếp được (trung_tam/goi_zip.py): cùng danh sách → cùng byte; phát từ một vị trí bất kỳ (giữa đầu mục, giữa
tệp, ngay ranh giới, trong danh mục / phần kết) ghép lại trùng tải một lần; zipfile mở được; ZIP64; HTTP Range / If-Range."""

import io
import zipfile
from datetime import datetime

import pytest

from trung_tam import goi_zip as GZ
from trung_tam.kho_tep import FileStore


@pytest.fixture
def kho(tmp_path):
    return FileStore(tmp_path / 'kho')


def _nhap(kho, tmp_path, ten, noi_dung):
    f = tmp_path / ten
    f.write_bytes(noi_dung)
    sha, co, _ = kho.import_file(f)
    return sha, co


def _muc(kho, tmp_path):
    lon = bytes(range(256)) * 9_000                                         # 2,3 MB: nhiều khúc 1 MB
    return [
        ('goc/bang.json', b'{"a": 1}'),
        ('goc/ho_so/HS1/HS1 - GCN.pdf', _nhap(kho, tmp_path, 'a.pdf', b'%PDF-gia HS1 ' * 50)),
        ('goc/ho_so/Thửa đất/Nguyễn Văn Giả - GT.pdf', _nhap(kho, tmp_path, 'b.pdf', lon)),       # tên UTF-8
        ('goc/rong.txt', b''),
        ('goc/ho_so/HS2/HS2 - GCN.pdf', _nhap(kho, tmp_path, 'a.pdf', b'%PDF-gia HS1 ' * 50)),   # cùng tệp kho, hai tên
    ], lon


LUC = datetime(2026, 11, 24, 9, 30, 15)


def test_ca_goi_zipfile_mo_duoc_va_dung_byte(kho, tmp_path):
    muc, lon = _muc(kho, tmp_path)
    goi = GZ.ZipPackage(muc, LUC, kho)
    ca = b''.join(goi.emit())
    assert len(ca) == goi.size
    z = zipfile.ZipFile(io.BytesIO(ca))
    assert z.testzip() is None
    assert z.namelist() == [t for t, _ in muc]
    assert z.read('goc/ho_so/Thửa đất/Nguyễn Văn Giả - GT.pdf') == lon and z.read('goc/rong.txt') == b''
    assert all(i.compress_type == zipfile.ZIP_STORED and i.date_time == (2026, 11, 24, 9, 30, 14) for i in z.infolist())
    # cùng danh sách → cùng byte, cùng ETag (dựng lại ở yêu cầu khác, CRC đã lưu đệm)
    goi2 = GZ.ZipPackage(muc, LUC, kho)
    assert goi2.etag == goi.etag and goi2.size == goi.size and b''.join(goi2.emit()) == ca
    assert GZ.ZipPackage.from_json(goi.to_json(), kho).etag == goi.etag
    # đổi tên / mốc giờ / nội dung → ETag khác
    assert GZ.ZipPackage([('khac.json', b'{"a": 1}'), *muc[1:]], LUC, kho).etag != goi.etag
    assert GZ.ZipPackage(muc, datetime(2026, 11, 25), kho).etag != goi.etag
    assert GZ.ZipPackage([('goc/bang.json', b'{"a": 2}'), *muc[1:]], LUC, kho).etag != goi.etag


def test_tai_tiep_tu_moi_vi_tri_ghep_lai_trung_tai_mot_lan(kho, tmp_path):
    muc, _ = _muc(kho, tmp_path)
    goi = GZ.ZipPackage(muc, LUC, kho)
    ca = b''.join(goi.emit())
    ranh = sorted({p[0] for p in goi._parts} | {goi.size - 1})
    vi_tri = {0, 1, 7, 29, 30, 31, goi.size // 2, goi.size - 22, goi.size - 1}
    for r in ranh:
        vi_tri |= {max(0, r - 1), r, min(goi.size - 1, r + 1), min(goi.size - 1, r + 13)}
    vi_tri |= {ranh[2] + 1024 * 1024 + 5}                                    # giữa tệp lớn, sau khúc đầu
    for a in sorted(vi_tri):
        moi = GZ.ZipPackage(muc, LUC, kho)                                       # mỗi lần tải tiếp là một yêu cầu mới
        assert ca[:a] + b''.join(moi.emit(a)) == ca, a
        b = min(goi.size - 1, a + 4097)
        assert b''.join(GZ.ZipPackage(muc, LUC, kho).emit(a, b)) == ca[a:b + 1], a


def test_crc_luu_dem_lan_tai_tiep_khong_doc_lai_tep(kho, tmp_path, monkeypatch):
    muc, _ = _muc(kho, tmp_path)
    ca = b''.join(GZ.ZipPackage(muc, LUC, kho).emit())
    assert len(list((kho.root / '.crc').rglob('*'))) >= 2
    monkeypatch.setattr(kho, 'open_file', lambda sha: (_ for _ in ()).throw(AssertionError('không được đọc lại tệp')))
    goi = GZ.ZipPackage(muc, LUC, kho)
    a = goi._parts[-2][0]                                                    # đầu danh mục trung tâm: cần CRC của mọi tệp
    assert b''.join(goi.emit(a)) == ca[a:]


def test_tep_roi_kho_giua_luc_phat_thi_dut(kho, tmp_path):
    muc, _ = _muc(kho, tmp_path)
    goi = GZ.ZipPackage(muc, LUC, kho)
    kho.open_file(muc[2][1][0]).unlink()
    with pytest.raises(GZ.MissingFile):
        b''.join(goi.emit())


def test_zip64_qua_65535_muc(kho, tmp_path):
    sha = _nhap(kho, tmp_path, 'x.pdf', b'x')
    muc = [(f'd/{i:05d}.pdf', sha) for i in range(66_000)]
    goi = GZ.ZipPackage(muc, LUC, kho)
    ca = b''.join(goi.emit())
    assert b'PK\x06\x06' in ca[-200:] and len(ca) == goi.size
    z = zipfile.ZipFile(io.BytesIO(ca))
    assert len(z.namelist()) == 66_000 and z.read('d/65999.pdf') == b'x' and z.read('d/00000.pdf') == b'x'
    a = goi.size - 60                                                         # tải tiếp giữa phần kết ZIP64
    assert ca[:a] + b''.join(GZ.ZipPackage(muc, LUC, kho).emit(a)) == ca


class _KhoAo:
    """Kho có một tệp 5 GB ảo (không ghi ra đĩa): CRC giả lưu sẵn; chỉ phần sau tệp lớn được đọc thật."""

    def __init__(self, kho):
        self.that = kho

    def saved_crc32(self, sha):
        return 0x12345678 if sha == 'a' * 64 else self.that.saved_crc32(sha)

    def crc32(self, sha, noi_dung=None):
        return 0x12345678 if sha == 'a' * 64 else self.that.crc32(sha, noi_dung)

    def open_file(self, sha):
        assert sha != 'a' * 64, 'không đọc tệp ảo'
        return self.that.open_file(sha)


class _TepAo(io.RawIOBase):
    """File-like đọc thẳng gói qua phat(a, b) — zipfile chỉ đọc đúng chỗ nó seek tới."""

    def __init__(self, goi):
        self.goi, self.vt = goi, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def seek(self, o, w=0):
        self.vt = {0: o, 1: self.vt + o, 2: self.goi.size + o}[w]
        return self.vt

    def tell(self):
        return self.vt

    def readinto(self, b):
        n = min(len(b), self.goi.size - self.vt)
        if n <= 0:
            return 0
        b[:n] = b''.join(self.goi.emit(self.vt, self.vt + n - 1))
        self.vt += n
        return n


def test_zip64_qua_4_gb(kho, tmp_path):
    nho = b'%PDF-sau 4 GB'
    muc = [('g/lon.pdf', ('a' * 64, 5 * 1024 ** 3)), ('g/sau.pdf', _nhap(kho, tmp_path, 's.pdf', nho)), ('g/bang.json', b'{}')]
    goi = GZ.ZipPackage(muc, LUC, _KhoAo(kho))
    assert goi.size > 5 * 1024 ** 3
    z = zipfile.ZipFile(_TepAo(goi))
    lon, sau, bang = z.infolist()
    assert (lon.file_size, lon.CRC) == (5 * 1024 ** 3, 0x12345678) and sau.header_offset > 0xFFFFFFFF
    assert z.read('g/sau.pdf') == nho and z.read('g/bang.json') == b'{}'
    # tải tiếp ngay ranh giới sau thân tệp lớn (vị trí > 4 GB): khớp đúng phần zipfile vừa đọc
    a = sau.header_offset
    sau_lon = b''.join(GZ.ZipPackage(muc, LUC, _KhoAo(kho)).emit(a))
    assert sau_lon[:4] == b'PK\x03\x04' and len(sau_lon) == goi.size - a and sau_lon.endswith(b''.join(goi.emit(goi.size - 22)))


# ------------------------------------------------------------------------------------------------------------ HTTP Range
class _Goi:
    size, etag = 1000, '"abc"'


@pytest.mark.parametrize('dau, kq', [
    ({}, (0, 999)),
    ({'range': 'bytes=10-'}, (10, 999)),
    ({'range': 'bytes=10-19'}, (10, 19)),
    ({'range': 'bytes=990-5000'}, (990, 999)),
    ({'range': 'bytes=-5'}, (995, 999)),
    ({'range': 'bytes=-5000'}, (0, 999)),
    ({'range': 'bytes=999-'}, (999, 999)),
    ({'range': 'bytes=1000-'}, None),
    ({'range': 'bytes=-0'}, None),
    ({'range': 'bytes=20-10'}, (0, 999)),
    ({'range': 'bytes=0-1,5-6'}, (0, 999)),
    ({'range': 'items=0-1'}, (0, 999)),
    ({'range': 'bytes=10-', 'if-range': '"abc"'}, (10, 999)),
    ({'range': 'bytes=10-', 'if-range': '"khac"'}, (0, 999)),
    ({'range': 'bytes=10-', 'if-range': 'W/"abc"'}, (0, 999)),
    ({'range': 'bytes=10-', 'if-range': 'Tue, 24 Nov 2026 09:00:00 GMT'}, (0, 999)),
    ({'range': 'bytes=5000-', 'if-range': '"khac"'}, (0, 999)),
])
def test_chon_khoang(dau, kq):
    assert GZ.choose_range(dau, _Goi()) == kq


# ------------------------------------------------------------------------------------------------------------ kiểm chéo 24/11/2026
@pytest.mark.parametrize('spec', ['2.4', '2.0'])
def test_nguoi_tai_ngat_giua_chung_tep_kho_dong_ngay(kho, tmp_path, monkeypatch, spec):
    """Người tải ngắt giữa tệp (trình quản lý tải mở / ngắt nhiều kết nối): Starlette bỏ dở luồng phát, luồng nằm trong vòng tham chiếu nên
    tệp kho (và nội dung tệp nhỏ đọc sẵn ≤ 64 MB) chỉ được nhả khi bộ gom rác chạy — đo trên uvicorn thật: tệp còn mở tới gc.collect().
    Nay đóng ngay khi trả lời kết thúc. Cả hai đường ngắt của Starlette: ASGI 2.4 (send báo OSError) và cũ (nhận http.disconnect)."""
    import asyncio

    from starlette.requests import ClientDisconnect

    sha, co = _nhap(kho, tmp_path, 'lon.pdf', bytes(range(256)) * 20_000)          # 5 MB: nhiều khúc 1 MB
    mo = []

    def mo_theo_doi(*a, **k):
        f = open(*a, **k)
        mo.append(f)
        return f

    monkeypatch.setattr(GZ, 'open', mo_theo_doi, raising=False)
    goi = GZ.ZipPackage([('a.pdf', (sha, co))], LUC, kho)
    tl = GZ.reply(goi, (100, goi.size - 1), 'a.zip')
    da_gui, kq = [], []

    async def send(tin):
        da_gui.append(tin)
        if tin['type'] == 'http.response.body' and len(da_gui) > 2:
            if spec == '2.4':
                raise OSError('mất kết nối')
            await asyncio.sleep(3600)

    async def receive():
        await asyncio.sleep(0 if spec == '2.4' else 0.2)
        if spec == '2.4':
            await asyncio.sleep(3600)
        return {'type': 'http.disconnect'}

    async def chay():
        try:
            await tl({'type': 'http', 'asgi': {'spec_version': spec}, 'method': 'GET', 'path': '/', 'headers': []}, receive, send)
        except ClientDisconnect:                           # Starlette đổi OSError của send thành ClientDisconnect
            pass
        kq.append([f.closed for f in mo])                  # vòng sự kiện còn chạy (như máy chủ thật): chưa ai dọn hộ

    asyncio.run(chay())
    assert len(da_gui) >= 2 and kq == [[True] * len(mo)] and mo


def test_ve_khong_ghi_ra_nhat_ky_truy_cap():
    """uvicorn ghi nguyên đường dẫn vào nhật ký truy cập (journalctl -u banin-api) — vé 12 giờ dùng nhiều lần thì không được nằm ở đó."""
    import logging

    from trung_tam import ve_tai as VT

    def dong(duong):
        r = logging.LogRecord('uvicorn.access', logging.INFO, '', 0, '%s - "%s %s HTTP/%s" %d', ('1.2.3.4:5', 'GET', duong, '1.1', 206), None)
        assert VT.HideTicketInLog().filter(r)
        return r.getMessage()

    ve = 'Abc-_123xyzXYZ0987654321abcdefghijklmnopqrs'
    assert dong(f'/api/v1/tai-zip-ho-so/{ve}') == '1.2.3.4:5 - "GET /api/v1/tai-zip-ho-so/… HTTP/1.1" 206'
    assert ve not in dong(f'/api/v1/tai-zip-chia/{ve}?x=1') and '/api/v1/tai-zip-chia/…?x=1' in dong(f'/api/v1/tai-zip-chia/{ve}?x=1')
    assert dong('/api/v1/bao-cao/3/ho-so') == '1.2.3.4:5 - "GET /api/v1/bao-cao/3/ho-so HTTP/1.1" 206'
