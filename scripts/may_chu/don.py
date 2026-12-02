"""Phiên đơn của trang Nhập đơn đăng ký (10/11/2026): ảnh CCCD hai mặt + chữ ký điện thoại gửi lên cho ĐƠN ĐANG MỞ trên máy tính.

Thư mục data/_he_thong/tiep_nhan/_don/ (theo máy, không theo địa bàn):
  hien_tai.json            {"id": "<id>"} — đơn đang mở; trang Nhập đơn đặt khi mở trang / bấm Đơn mới, điện thoại gửi ảnh vào đây
                           nên chụp xong người này chuyển sang người kế tiếp không phải quét lại mã QR.
  <id>/phien.json          {"id", "tao_luc", "rev", "anh": {loai: {"tep", "rong", "cao", "luc", "cat"}}, "cccd": {so, ho_ten, …, nguon}}
  <id>/truoc.jpg, sau.jpg  thẻ đã cắt và nắn phẳng (cccd.cat_the), chu_ky.png nét đen nền trong suốt.

Ai ghi: máy chủ giao diện (tạo phiên, ảnh chọn từ file hoặc kéo về từ máy chủ trung tâm — ui/api/routers/nhap_don.py; máy chủ
tiếp nhận 8510 từng ghi ảnh điện thoại vào đây, đã bỏ 16/11/2026); máy chủ trung tâm cho trang Nhập đơn trên bản web (trung_tam/routers/
nhap_don.py, 16/11/2026: một KhoDon riêng của máy chủ, id phiên = id đơn đang mở trong CSDL — dam_bao) — mỗi lần ghi phien.json là ghi tạm rồi đổi tên (nguyên
tử), khóa trong tiến trình cho hai yêu cầu cùng lúc. Phiên cũ hơn GIU_GIO giờ bị xóa khi tạo phiên mới: ảnh CCCD không nằm lại máy.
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

from may_chu import anh as ANH
from may_chu import cccd

THU_MUC = '_don'
HIEN_TAI = 'hien_tai.json'
LOAI = ('truoc', 'sau', 'chu_ky')
TEN_LOAI = {'truoc': 'Mặt trước', 'sau': 'Mặt sau', 'chu_ky': 'Chữ ký'}
TEP = {'truoc': 'truoc.jpg', 'sau': 'sau.jpg', 'chu_ky': 'chu_ky.png'}
GIU_GIO = 24
_KHOA = threading.Lock()
_DOC_THE = threading.Lock()     # hai mặt thẻ gửi gần nhau: mặt gửi sau chờ mặt trước ghi xong rồi mới đọc lại cả hai (không mất kết quả QR)


class KhongCoPhien(LookupError):
    """Phiên đơn không còn (đã xóa / id lạ)."""


def _gio():
    return datetime.now().isoformat(timespec='seconds')


def _ghi_json(f, d):
    tam = f.with_name(f'.{f.name}.{os.getpid()}.tam')
    tam.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tam, f)


def _hop_le(id_):
    return isinstance(id_, str) and len(id_) == 16 and all(c in '0123456789abcdef' for c in id_)


class KhoDon:
    def __init__(self, goc_tiep_nhan):
        self.goc = Path(goc_tiep_nhan) / THU_MUC

    def _thu_muc(self, id_):
        if not _hop_le(id_):
            raise KhongCoPhien('Mã đơn không hợp lệ')
        return self.goc / id_

    def tao_phien(self):
        """Phiên mới, thành đơn đang mở → id. Dọn phiên cũ."""
        id_ = secrets.token_hex(8)
        with _KHOA:
            tm = self._thu_muc(id_)
            tm.mkdir(parents=True)
            _ghi_json(tm / 'phien.json', {'id': id_, 'tao_luc': _gio(), 'rev': 0, 'anh': {}, 'cccd': {}})
            _ghi_json(self.goc / HIEN_TAI, {'id': id_})
        self.don_dep(giu=id_)
        return id_

    def dam_bao(self, id_):
        """Phiên id_ chưa có thì tạo (không đổi đơn đang mở, không dọn) → True khi vừa tạo. Máy chủ trung tâm giữ ảnh đã xử lý của
        đơn đang mở trên bản web theo id của đơn đó (16/11/2026)."""
        tm = self._thu_muc(id_)
        with _KHOA:
            if (tm / 'phien.json').is_file():
                return False
            tm.mkdir(parents=True, exist_ok=True)
            _ghi_json(tm / 'phien.json', {'id': id_, 'tao_luc': _gio(), 'rev': 0, 'anh': {}, 'cccd': {}})
        return True

    def dat_hien_tai(self, id_):
        """Đơn id_ (vẫn còn) thành đơn đang mở — trang Nhập đơn nạp lại đơn của mình khi tab khác đã mở đơn khác."""
        self.doc(id_)
        with _KHOA:
            _ghi_json(self.goc / HIEN_TAI, {'id': id_})

    def hien_tai(self):
        """id đơn đang mở (còn thư mục) hoặc None."""
        try:
            id_ = json.loads((self.goc / HIEN_TAI).read_text(encoding='utf-8')).get('id')
        except (OSError, ValueError, AttributeError):
            return None
        return id_ if _hop_le(id_) and (self.goc / id_ / 'phien.json').is_file() else None

    def doc(self, id_):
        try:
            return json.loads((self._thu_muc(id_) / 'phien.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise KhongCoPhien('Đơn này đã đóng trên máy tính — mở lại trang Nhập đơn đăng ký') from None

    def duong_dan(self, id_, loai):
        """Path ảnh loai của đơn (có thể chưa có file)."""
        if loai not in TEP:
            raise ValueError(f'Loại ảnh "{loai}" không có (chỉ: {", ".join(LOAI)})')
        return self._thu_muc(id_) / TEP[loai]

    def anh(self, id_, loai):
        """bytes ảnh loai hoặc None khi chưa gửi."""
        try:
            return self.duong_dan(id_, loai).read_bytes()
        except (OSError, KhongCoPhien):
            return None

    def luu_anh(self, id_, loai, du_lieu, anh_qr=()):
        """Ảnh điện thoại gửi → chuẩn hóa (mặt CCCD: xoay EXIF, cắt thẻ — thẻ trình duyệt đã cắt sẵn thì không tìm khung lại,
        cccd.the_cat_san; chữ ký: nét đen nền trong suốt), ghi file, đọc lại họ tên + số CCCD khi là mặt thẻ → phien.json mới. anh_qr:
        vùng mã QR cắt từ ảnh chụp gốc trình duyệt gửi kèm (bytes JPEG) — đọc QR trên đó trước. ANH.AnhKhongHopLe / AnhHong /
        cccd.ChuaKy / ValueError khi ảnh không dùng được."""
        tm = self._thu_muc(id_)
        self.doc(id_)
        from PIL import Image
        canh_bao = []
        if loai == 'chu_ky':
            ra, cat = cccd.chuan_chu_ky(du_lieu), False
        elif loai in ('truoc', 'sau'):
            goc = ANH.chuan_hoa_anh(du_lieu)[0]
            kq = cccd.the_cat_san(goc) if cccd.la_the_cat_san(goc) else cccd.quet_the(goc)
            ra, cat, canh_bao = kq['anh'], kq['cat'], kq['canh_bao']
        else:
            raise ValueError(f'Loại ảnh "{loai}" không có (chỉ: {", ".join(LOAI)})')
        rong, cao = Image.open(io.BytesIO(ra)).size
        if loai == 'chu_ky':
            return self._ghi_anh(tm, id_, loai, ra, rong, cao, cat, None)
        with _DOC_THE:
            khac = 'sau' if loai == 'truoc' else 'truoc'
            hai = {loai: ra, khac: self.anh(id_, khac)}
            doc_lai = cccd.doc_cccd(hai['truoc'], hai['sau'], anh_goc=(*anh_qr, goc)) or {}
            if loai == 'sau' and doc_lai.get('nguon') != 'qr':
                # mã QR đọc từ ảnh GỐC mặt trước (độ phân giải cao) lúc gửi mặt trước chắc hơn đọc lại ảnh đã cắt 1012 px (mã QR dày
                # ở ngưỡng giải được — nén lại một lần là hỏng, ảnh thật 11/11/2026): giữ, không hạ xuống chữ in
                cu = self.doc(id_).get('cccd') or {}
                if cu.get('nguon') == 'qr':
                    doc_lai = cu
            return self._ghi_anh(tm, id_, loai, ra, rong, cao, cat, doc_lai, canh_bao)

    def _ghi_anh(self, tm, id_, loai, ra, rong, cao, cat, doc_lai, canh_bao=()):
        with _KHOA:
            p = self.doc(id_)
            tam = tm / f'.{TEP[loai]}.{os.getpid()}.tam'
            tam.write_bytes(ra)
            os.replace(tam, tm / TEP[loai])
            p['anh'][loai] = {'tep': TEP[loai], 'rong': rong, 'cao': cao, 'luc': _gio(), 'cat': cat}
            if canh_bao:                           # lời hướng dẫn chụp lại (cccd.danh_gia: mờ, lóa, thẻ nhỏ, sát mép, tối)
                p['anh'][loai]['canh_bao'] = list(canh_bao)
            if doc_lai is not None:
                p['cccd'] = doc_lai
            p['rev'] = int(p.get('rev', 0)) + 1
            _ghi_json(tm / 'phien.json', p)
        return p

    def nap_san(self, id_, anh, cccd=None):
        """Phiên vừa tạo cho việc SỬA một đơn đã lưu (trang Nhập đơn, 11/11/2026): chép sẵn ảnh đã chuẩn hóa của đơn đó ({loại: bytes} —
        thẻ đã cắt, chữ ký nền trong suốt; không xử lý lại) và kết quả đọc thẻ → phien.json mới. Loại lạ / ảnh không mở được bỏ qua."""
        from PIL import Image
        tm = self._thu_muc(id_)
        with _DOC_THE, _KHOA:
            p = self.doc(id_)
            for loai, b in (anh or {}).items():
                if loai not in TEP or not b:
                    continue
                try:
                    rong, cao = Image.open(io.BytesIO(b)).size
                except (OSError, ValueError):
                    continue
                tam = tm / f'.{TEP[loai]}.{os.getpid()}.tam'
                tam.write_bytes(b)
                os.replace(tam, tm / TEP[loai])
                p['anh'][loai] = {'tep': TEP[loai], 'rong': rong, 'cao': cao, 'luc': _gio(), 'cat': loai != 'chu_ky'}
            if cccd:
                p['cccd'] = dict(cccd)
            p['rev'] = int(p.get('rev', 0)) + 1
            _ghi_json(tm / 'phien.json', p)
        return p

    def xoa_anh(self, id_, loai):
        f = self.duong_dan(id_, loai)
        with _DOC_THE, _KHOA:
            p = self.doc(id_)
            if p['anh'].pop(loai, None) is None:
                return p
            try:
                f.unlink()
            except OSError:
                pass
            if loai in ('truoc', 'sau'):
                p['cccd'] = {}
            p['rev'] = int(p.get('rev', 0)) + 1
            _ghi_json(f.parent / 'phien.json', p)
        return p

    def don_dep(self, giu=None, gio=GIU_GIO):
        """Xóa thư mục phiên cũ hơn `gio` giờ (theo giờ sửa), trừ phiên giu và đơn đang mở."""
        if not self.goc.is_dir():
            return
        han = time.time() - gio * 3600
        dang = {giu, self.hien_tai()}
        for d in self.goc.iterdir():
            if d.is_dir() and d.name not in dang and _hop_le(d.name):
                try:
                    if d.stat().st_mtime < han:
                        shutil.rmtree(d, ignore_errors=True)
                except OSError:
                    pass


def gon(p):
    """Phần trạng thái gửi cho điện thoại: không có đường dẫn, chỉ loại ảnh đã có (cắt được thẻ chưa, lời hướng dẫn chụp lại nếu có)
    + rev + họ tên / số / ngày sinh đã đọc (ngày sinh từ mã QR thẻ — trang Nhập đơn điền ô Năm sinh, PL01 (2), 16/11/2026)."""
    if not p:
        return {'id': None}
    c = p.get('cccd') or {}
    # cho: thẻ trình duyệt cắt sẵn, máy chủ Rust đã đọc QR, còn chờ máy thợ làm rõ / đọc chữ in (việc anh_don — 02/12/2026)
    anh = {k: {'cat': v.get('cat', False), **({'canh_bao': v['canh_bao']} if v.get('canh_bao') else {}),
               **({'cho': True} if v.get('cho') else {})}
           for k, v in (p.get('anh') or {}).items()}
    return {'id': p['id'], 'rev': p.get('rev', 0), 'anh': anh,
            'cccd': {k: c.get(k, '') for k in ('so', 'ho_ten', 'ngay_sinh', 'nguon')}}
