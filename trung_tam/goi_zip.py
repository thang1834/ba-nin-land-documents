"""Gói ZIP XÁC ĐỊNH, tải tiếp được (24/11/2026) — gói hồ sơ xuất kèm báo cáo Bước 5 (routers/bao_cao.py) và ZIP của một phần Chia
phiên (routers/ra_soat_chia_gop.py).

Vì sao: gói hồ sơ có thể nhiều GB (báo cáo 14: 6.063 tệp, ~8,4 GB); trước đây ZIP dựng bằng zipfile thành luồng không biết trước độ
dài, đứt mạng sau 45 phút là phải tải lại từ đầu. Ở đây mọi byte của gói tính được trước khi phát: cùng danh sách mục → cùng byte.

- Thứ tự mục giữ nguyên danh sách đưa vào; mục là tệp kho (sha256 + số byte) hoặc nội dung dựng sẵn (bytes). Chỉ đóng gói (ZIP_STORED,
  PDF / ảnh không nén thêm được), không thư mục, không chú thích; giờ của mọi mục là một mốc cố định (`luc`).
- Vị trí từng phần (đầu mục, thân tệp, danh mục trung tâm, phần kết) chỉ phụ thuộc tên + số byte → `co` (Content-Length) và ETag mạnh
  (băm tên + sha256 + số byte + mốc giờ) có ngay; phát một khoảng byte bất kỳ (`phat`) mở thẳng tệp chứa byte đầu, `seek` tới giữa tệp —
  không đọc lại từ đầu gói.
- CRC-32 của tệp kho (cần cho đầu mục và danh mục) lưu đệm cạnh kho (KhoTep.crc32): lượt tải đầu tính khi phát tới tệp đó (tệp nhỏ đọc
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

from trung_tam.dau_tep import dau_ten_file

KHUC = 1024 * 1024
DOC_CA_TEP = 64 * 1024 * 1024             # tệp chưa có CRC lưu sẵn, nhỏ hơn ngần này: đọc một lần vào bộ nhớ, tính CRC rồi phát luôn
PHIEN_BAN = 1                             # đổi cách xếp byte thì tăng — ETag đổi theo, trình duyệt không ghép nhầm hai bản
_TRAN_32 = 0xFFFFFFFF
_TRAN_16 = 0xFFFF
_MAU_RANGE = re.compile(r'\s*bytes\s*=\s*(\d*)\s*-\s*(\d*)\s*', re.I)


class TepThieu(Exception):
    """Tệp kho của một mục không mở được / ngắn hơn số byte đã tính lúc dựng gói."""


def _gio_dos(luc):
    """datetime (giờ Việt Nam, không múi) → (ngày, giờ) kiểu DOS; không có / trước 1980 → 01/01/1980 00:00."""
    if luc is None or luc.year < 1980:
        return (0 << 9) | (1 << 5) | 1, 0
    return ((luc.year - 1980) << 9) | (luc.month << 5) | luc.day, (luc.hour << 11) | (luc.minute << 5) | (luc.second // 2)


class _Muc:
    __slots__ = ('ten', 'ten_b', 'co', 'sha', 'dl', 'vt', 'crc', 'z64', 'co_z64_vt', 'can', 'co_hieu', 'them_dau', 'them_cd')

    def __init__(self, ten, nguon, vt):
        self.ten, self.ten_b, self.vt, self.crc = ten, ten.encode('utf-8'), vt, None
        if isinstance(nguon, (bytes, bytearray)):
            self.sha, self.dl, self.co = None, bytes(nguon), len(nguon)
        else:
            (self.sha, self.co), self.dl = nguon, None
        self.z64 = self.co >= _TRAN_32
        self.co_z64_vt = vt >= _TRAN_32
        self.can = 45 if self.z64 or self.co_z64_vt else 20
        self.co_hieu = 0 if ten.isascii() else 0x800                    # tên UTF-8
        self.them_dau = struct.pack('<HHQQ', 1, 16, self.co, self.co) if self.z64 else b''
        truong = ([self.co, self.co] if self.z64 else []) + ([vt] if self.co_z64_vt else [])
        self.them_cd = struct.pack(f'<HH{len(truong)}Q', 1, 8 * len(truong), *truong) if truong else b''

    @property
    def dai_dau(self):
        return 30 + len(self.ten_b) + len(self.them_dau)

    @property
    def dai_cd(self):
        return 46 + len(self.ten_b) + len(self.them_cd)


class GoiZip:
    def __init__(self, muc, luc=None, kho=None):
        """muc: [(tên trong ZIP, nguồn)] — nguồn là bytes (nội dung dựng sẵn) hoặc (sha256, số byte) của tệp trong `kho` (KhoTep).
        luc: mốc giờ ghi cho mọi mục (datetime giờ Việt Nam, không múi)."""
        self.luc, self._kho = luc, kho
        self._ngay, self._gio = _gio_dos(luc)
        self._muc, self._phan, vt = [], [], 0                    # phần: (vị trí đầu, độ dài, kiểu, chỉ số mục)
        for i, (ten, nguon) in enumerate(muc):
            m = _Muc(ten, nguon, vt)
            self._muc.append(m)
            self._phan.append((vt, m.dai_dau, 'dau', i))
            vt += m.dai_dau
            if m.co:
                self._phan.append((vt, m.co, 'than', i))
                vt += m.co
        n, cd_vt, cd_co = len(self._muc), vt, sum(m.dai_cd for m in self._muc)
        if cd_co:
            self._phan.append((vt, cd_co, 'cd', None))
            vt += cd_co
        het = b''
        if n >= _TRAN_16 or cd_vt >= _TRAN_32 or cd_co >= _TRAN_32:
            het = (struct.pack('<4sQ2H2L4Q', b'PK\x06\x06', 44, 45, 45, 0, 0, n, n, cd_co, cd_vt)
                   + struct.pack('<4sLQL', b'PK\x06\x07', 0, cd_vt + cd_co, 1))
        self._het = het + struct.pack('<4s4H2LH', b'PK\x05\x06', 0, 0, min(n, _TRAN_16), min(n, _TRAN_16), min(cd_co, _TRAN_32),
                                      min(cd_vt, _TRAN_32), 0)
        self._phan.append((vt, len(self._het), 'het', None))
        self.co = vt + len(self._het)
        self._dau_phan = [p[0] for p in self._phan]
        self._cd = None
        self._crc_sha = {}                                       # sha256 → CRC đã biết trong gói này (một tệp kho nhiều tên)
        self._san = None                                         # (chỉ số mục, nội dung) của tệp nhỏ vừa đọc cả vào bộ nhớ
        dau = json.dumps([PHIEN_BAN, self._ngay, self._gio, [[m.ten, m.co, m.sha or hashlib.sha256(m.dl).hexdigest()] for m in self._muc]],
                         ensure_ascii=False, separators=(',', ':'))
        self.etag = '"' + hashlib.sha256(dau.encode('utf-8')).hexdigest()[:40] + '"'

    @property
    def so_tep(self):
        return sum(1 for m in self._muc if m.sha is not None)

    # ---------------------------------------------------------------------------------------------------- lưu trong vé tải / dựng lại
    def ra_json(self):
        """Dạng JSON giữ trong vé tải (trung_tam/ve_tai.py): dựng lại bằng tu_json ra đúng từng byte."""
        return {'luc': self.luc.isoformat() if self.luc else None,
                'muc': [[m.ten, m.sha, m.co] if m.sha else [m.ten, None, base64.b64encode(m.dl).decode('ascii')] for m in self._muc]}

    @classmethod
    def tu_json(cls, d, kho):
        muc = [(ten, (sha, co) if sha else base64.b64decode(co)) for ten, sha, co in d['muc']]
        return cls(muc, datetime.fromisoformat(d['luc']) if d.get('luc') else None, kho)

    # ---------------------------------------------------------------------------------------------------- byte của từng phần
    def _crc(self, i):
        m = self._muc[i]
        if m.crc is None:
            if m.sha is None:
                m.crc = zlib.crc32(m.dl)
            elif (c := self._crc_sha.get(m.sha)) is not None:
                m.crc = c
            else:
                m.crc = self._crc_sha[m.sha] = self._kho.crc32(m.sha)
        return m.crc

    def _doc_ca(self, m):
        try:
            with open(self._kho.mo(m.sha), 'rb') as f:
                nd = f.read(m.co + 1)
        except Exception as e:                                   # noqa: BLE001 — tệp rời kho / Drive không tải về được
            raise TepThieu(m.ten) from e
        if len(nd) != m.co:
            raise TepThieu(m.ten)
        return nd

    def _dau(self, i):
        m = self._muc[i]
        if m.crc is None and m.sha is not None and m.co <= DOC_CA_TEP:
            m.crc = self._crc_sha.get(m.sha)
            if m.crc is None:
                m.crc = self._kho.crc32_da_luu(m.sha)
            if m.crc is None:                                    # chưa có CRC lưu sẵn: đọc tệp một lần, tính CRC, phát thân từ bộ nhớ
                nd = self._doc_ca(m)
                m.crc, self._san = self._kho.crc32(m.sha, nd), (i, nd)
            self._crc_sha[m.sha] = m.crc
        co = _TRAN_32 if m.z64 else m.co
        return struct.pack('<4s5H3L2H', b'PK\x03\x04', m.can, m.co_hieu, 0, self._gio, self._ngay, self._crc(i), co, co, len(m.ten_b),
                           len(m.them_dau)) + m.ten_b + m.them_dau

    def _danh_muc(self):
        if self._cd is None:
            cd = bytearray()
            for i, m in enumerate(self._muc):
                co = _TRAN_32 if m.z64 else m.co
                cd += struct.pack('<4s6H3L5H2L', b'PK\x01\x02', m.can, m.can, m.co_hieu, 0, self._gio, self._ngay, self._crc(i), co, co,
                                  len(m.ten_b), len(m.them_cd), 0, 0, 0, 0, _TRAN_32 if m.co_z64_vt else m.vt)
                cd += m.ten_b + m.them_cd
            self._cd = bytes(cd)
        return self._cd

    def _than(self, i, tu, den):
        m = self._muc[i]
        if m.dl is not None:
            yield m.dl[tu:den]
            return
        if self._san is not None and self._san[0] == i:
            nd = self._san[1]
            for k in range(tu, den, KHUC):
                yield nd[k:min(k + KHUC, den)]
            if den == m.co:
                self._san = None
            return
        try:
            f = open(self._kho.mo(m.sha), 'rb')
        except Exception as e:                                   # noqa: BLE001
            raise TepThieu(m.ten) from e
        with f:
            f.seek(tu)
            con = den - tu
            while con:
                k = f.read(min(KHUC, con))
                if not k:
                    raise TepThieu(m.ten)
                con -= len(k)
                yield k

    def _cac_khuc(self, dau, cuoi):
        k, vt = bisect_right(self._dau_phan, dau) - 1, dau
        while vt <= cuoi:
            bd, dai, kieu, i = self._phan[k]
            tu, den = vt - bd, min(dai, cuoi + 1 - bd)
            if kieu == 'than':
                yield from self._than(i, tu, den)
            else:
                yield (self._dau(i) if kieu == 'dau' else self._danh_muc() if kieu == 'cd' else self._het)[tu:den]
            vt, k = bd + den, k + 1

    def phat(self, dau=0, cuoi=None):
        """Byte [dau, cuoi] (cả hai đầu tính) của gói, từng khúc ~1 MB (đầu mục nhỏ gom lại, không phát từng mẩu)."""
        cuoi = self.co - 1 if cuoi is None else cuoi
        gom = bytearray()
        for khuc in self._cac_khuc(dau, cuoi):
            if not gom and len(khuc) >= KHUC:
                yield khuc
                continue
            gom += khuc
            if len(gom) >= KHUC:
                yield bytes(gom)
                gom.clear()
        if gom:
            yield bytes(gom)


# -------------------------------------------------------------------------------------------------------- HTTP Range
def chon_khoang(dau_yc, goi):
    """Header của yêu cầu → (byte đầu, byte cuối) phải phát; None = Range ngoài gói (416). Không có Range, If-Range không khớp ETag (kể cả
    If-Range kiểu ngày — gói không gửi Last-Modified), Range lạ hay nhiều khoảng → cả gói."""
    ca = (0, goi.co - 1)
    rg = dau_yc.get('range')
    if not rg or ((ir := dau_yc.get('if-range')) is not None and ir.strip() != goi.etag):
        return ca
    m = _MAU_RANGE.fullmatch(rg)
    if not m or not (m[1] or m[2]):
        return ca
    if not m[1]:
        n = int(m[2])
        return (max(0, goi.co - n), goi.co - 1) if n else None
    a, b = int(m[1]), int(m[2]) if m[2] else None
    if b is not None and b < a:
        return ca
    return (a, goi.co - 1 if b is None else min(b, goi.co - 1)) if a < goi.co else None


class _PhatGoi(StreamingResponse):
    """StreamingResponse đóng luồng phát (tệp kho đang mở, nội dung tệp nhỏ đọc sẵn ≤ 64 MB) NGAY khi trả lời xong hay người tải ngắt
    giữa chừng. Starlette bỏ dở iterator khi mất kết nối: luồng nằm trong vòng tham chiếu, chỉ đóng khi bộ gom rác chạy — đo 24/11/2026
    (uvicorn thật, ngắt giữa tệp 4 GB): tệp vẫn mở tới gc.collect(); trình quản lý tải mở / ngắt nhiều kết nối thì giữ nhiều tệp + bộ nhớ."""

    def __init__(self, luong, **kw):
        super().__init__(luong, **kw)
        self._luong = luong

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            try:
                self._luong.close()            # không luồng nào đang chạy nó: anyio chờ lượt next() đang chạy xong rồi mới thoát
            except ValueError:                 # "generator already executing": để bộ gom rác đóng như trước
                pass


def tra_loi(goi, khoang, ten, tai_tiep=True):
    """Trả lời tải gói: 200 cả gói / 206 một khoảng / 416 (khoang None). tai_tiep=False: gói không xác định (dựng lại mỗi lần) — không
    nhận Range, luôn 200 cả gói."""
    # filename ASCII dự phòng + filename* UTF-8 như mọi header tên file (#1041, dau_tep.py) — trước chỉ có filename*
    dau = {'Content-Disposition': dau_ten_file(ten), 'Cache-Control': 'private, no-store, no-transform'}
    if tai_tiep:
        dau.update({'Accept-Ranges': 'bytes', 'ETag': goi.etag})
    else:
        dau['Accept-Ranges'], khoang = 'none', (0, goi.co - 1)
    if khoang is None:
        return Response(status_code=416, headers={**dau, 'Content-Range': f'bytes */{goi.co}'})
    a, b = khoang
    dau['Content-Length'] = str(b - a + 1)
    if (a, b) == (0, goi.co - 1):
        return _PhatGoi(goi.phat(a, b), media_type='application/zip', headers=dau)
    dau['Content-Range'] = f'bytes {a}-{b}/{goi.co}'
    return _PhatGoi(goi.phat(a, b), status_code=206, media_type='application/zip', headers=dau)
