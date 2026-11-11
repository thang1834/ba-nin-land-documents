"""
Gọi Google Drive API v3 bằng REST trên một phiên HTTP đã xác thực (xac_thuc.phien_http; test truyền phiên giả).

- Thử lại khi 429, 5xx, 403 rateLimitExceeded/userRateLimitExceeded/backendError hoặc lỗi mạng: chờ min(2^n + ngẫu nhiên, 64) giây,
  theo Retry-After nếu Drive gửi, tối đa SO_LAN_THU lần (https://developers.google.com/workspace/drive/api/guides/limits). Riêng
  lời gọi không lũy đẳng (Sheets values:append, _goi thu_lai_mang=False) không gửi lại khi lỗi mạng: máy chủ có thể đã chèn dòng.
- Tải lên: ≤ NGUONG_NOI_TIEP gửi một lần (multipart); lớn hơn thì nối tiếp (resumable) từng khối KHOI (bội số 256 KiB), đứt mạng
  thì hỏi Drive đã nhận tới đâu rồi gửi tiếp; phiên tải lên hết hạn (404/410) thì làm lại từ đầu
  (https://developers.google.com/workspace/drive/api/guides/manage-uploads). File mới nên mang ID dựng sẵn (generate_ids):
  thử lại mà Drive đã có file thì trả 409, không sinh bản trùng.
- Tải về: ghi <đích>.part, đứt mạng thì xin tiếp bằng Range, xong kiểm sha256 (nếu biết) rồi mới đổi tên thành file đích.
- KHÔNG có lệnh xóa vĩnh viễn: _goi chỉ cho DELETE với quyền chia sẻ (/permissions/); bỏ file chỉ bằng vao_thung_rac
  (Drive tự dọn thùng rác sau 30 ngày).
- Quyền: liệt kê / cấp / sửa (kể cả đề nghị và nhận chuyển sở hữu giữa hai Gmail cá nhân, pendingOwner) / bỏ quyền
  (https://developers.google.com/workspace/drive/api/guides/transfer-file).
"""

import hashlib
import io
import json
import mimetypes
import os
import random
import time
import uuid
from datetime import timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests

from kho.dinh_danh import MIME_THU_MUC
from kho.loi import KhoChuaDangNhap, KhoHetDungLuong, KhoKhongCoQuyen, KhoLechSha, KhoLoi, KhoLoiHttp, KhoMatKetNoi

GOC = 'https://www.googleapis.com/drive/v3'
GOC_TAI_LEN = 'https://www.googleapis.com/upload/drive/v3'
TRUONG_FILE = ('id,name,mimeType,parents,size,md5Checksum,sha256Checksum,version,createdTime,modifiedTime,trashed,'
               'ownedByMe,owners(emailAddress),properties,capabilities(canEdit,canTrash)')
TRUONG_QUYEN = 'id,type,emailAddress,role,pendingOwner'
SO_LAN_THU = 8
CHO_TOI_DA = 64                          # giây
NGUONG_NOI_TIEP = 5 * 1024 * 1024        # file lớn hơn → tải lên nối tiếp
KHOI = 8 * 1024 * 1024                   # khối tải lên nối tiếp (bội số 256 KiB); PDF quét vài MB đi trọn một khối
KHOI_TAI_VE = 1024 * 1024
THOI_GIAN_CHO = (10, 120)                # (kết nối, đọc) giây
_LY_DO_THU_LAI = {'rateLimitExceeded', 'userRateLimitExceeded', 'backendError', 'internalError'}
_LY_DO_HET_CHO = {'storageQuotaExceeded', 'quotaExceeded'}
_LY_DO_403_KHAC = {'generatedIdNotSupported', 'fileNotDownloadable', 'fileNotExportable', 'exportSizeLimitExceeded',
                   'fileNotCopyable', 'cannotCopyFile'}      # 403 không phải do thiếu quyền → KhoLoiHttp giữ lý do
try:   # token hết hiệu lực / mất mạng lúc làm mới token (google-auth); thiếu thư viện thì chỉ còn lỗi mạng của requests
    from google.auth.exceptions import RefreshError, TransportError
    _LOI_TOKEN, _LOI_MANG = (RefreshError,), (requests.ConnectionError, requests.Timeout, TransportError)
except ImportError:   # pragma: no cover
    _LOI_TOKEN, _LOI_MANG = (), (requests.ConnectionError, requests.Timeout)
_LOI_MANG_TAI_VE = _LOI_MANG + (requests.exceptions.ChunkedEncodingError,)   # đứt giữa lúc đang nhận nội dung


def sha256_tep(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for khoi in iter(lambda: f.read(KHOI_TAI_VE), b''):
            h.update(khoi)
    return h.hexdigest()


def _ly_do(resp):
    """Lý do Drive ghi trong thân lỗi (error.errors[0].reason), '' nếu không đọc được."""
    try:
        err = resp.json().get('error') or {}
    except ValueError:
        return ''
    errs = err.get('errors') or [{}]
    return errs[0].get('reason') or err.get('status') or ''


def _nen_thu_lai(resp):
    return resp.status_code == 429 or resp.status_code >= 500 or (resp.status_code == 403 and _ly_do(resp) in _LY_DO_THU_LAI)


def _loi_tu_phan_hoi(resp):
    ly_do = _ly_do(resp)
    chi_tiet = resp.text[:200] if resp.text else ''
    if resp.status_code == 401:
        return KhoChuaDangNhap('Google từ chối token (401) — đăng nhập lại: python -X utf8 scripts/kho_dang_nhap.py')
    if resp.status_code == 403 and ly_do in _LY_DO_HET_CHO:
        return KhoHetDungLuong('Drive báo hết dung lượng của tài khoản tạo file (storageQuotaExceeded)')
    if resp.status_code == 403 and ly_do not in _LY_DO_403_KHAC:
        return KhoKhongCoQuyen(f'Tài khoản đang đăng nhập không có quyền ({ly_do or "403"}) — nhờ quản trị chia sẻ thư mục địa bàn')
    return KhoLoiHttp(resp.status_code, ly_do, chi_tiet)


def _vi_tri_da_nhan(range_header):
    """'bytes=0-1048575' → 1048576 (byte kế tiếp cần gửi); không có Range → 0."""
    if not range_header or '-' not in range_header:
        return 0
    return int(range_header.rsplit('-', 1)[1]) + 1


class PhienTaiLenHetHan(KhoLoi):
    """URI tải lên nối tiếp không còn dùng được (404/410) — phải xin phiên mới và gửi lại từ đầu."""


class DriveRest:
    def __init__(self, phien, ngu=time.sleep):
        self.phien = phien
        self.ngu = ngu

    # ---- lõi gọi HTTP ----
    def _cho(self, lan, resp=None):
        sau = resp.headers.get('Retry-After') if resp is not None else None
        giay = float(sau) if sau and str(sau).isdigit() else min(2 ** lan + random.random(), CHO_TOI_DA)
        self.ngu(min(giay, CHO_TOI_DA))

    def _goi(self, method, url, *, ok=(200,), stream=False, thu_lai_mang=True, **kw):
        """thu_lai_mang=False: lời gọi không lũy đẳng (values:append) — lỗi mạng / hết giờ đọc thì KHÔNG gửi lại (máy chủ có thể đã
        nhận) mà ném KhoMatKetNoi ngay để bên gọi kiểm trên máy chủ; 429 / 5xx có phản hồi vẫn thử lại."""
        if method.upper() == 'DELETE' and '/permissions/' not in url:
            raise ValueError('Kho không có lệnh xóa vĩnh viễn — dùng vao_thung_rac()')
        kw.setdefault('timeout', THOI_GIAN_CHO)
        loi_cuoi, han_muc = None, False
        for lan in range(SO_LAN_THU):
            try:
                resp = self.phien.request(method, url, stream=stream, **kw)
            except _LOI_TOKEN as e:
                raise KhoChuaDangNhap('Token Google hết hiệu lực (đã đổi mật khẩu hoặc thu hồi quyền app) — đăng nhập lại: '
                                      'python -X utf8 scripts/kho_dang_nhap.py') from e
            except _LOI_MANG as e:
                if not thu_lai_mang:
                    raise KhoMatKetNoi(f'Mất kết nối giữa lời gọi không gửi lại được ({e}) — máy chủ có thể đã nhận') from e
                loi_cuoi, han_muc = e, False
                self._cho(lan)
                continue
            if resp.status_code in ok:
                return resp
            if not _nen_thu_lai(resp):
                raise _loi_tu_phan_hoi(resp)
            loi_cuoi, han_muc = _loi_tu_phan_hoi(resp), resp.status_code == 429
            self._cho(lan, resp)
        if han_muc:                     # lần thử cuối vẫn 429: vượt hạn mức mỗi phút (rà soát T7-201), không phải mất mạng
            if 'sheets.googleapis.com' in url:
                raise KhoMatKetNoi(f'Google Sheets quá hạn mức (429 — vượt số lượt đọc/ghi mỗi phút: 60/người, 300 cả nhóm) sau '
                                   f'{SO_LAN_THU} lần thử — chờ khoảng một phút rồi sửa lại ô (hoặc chạy lại); nhiều người cùng nhập '
                                   f'thì giãn ra ({loi_cuoi})')
            # Drive tính theo đơn vị hạn mức mỗi phút (325 000/người: files.list 100, files.get 5…), không phải 60 lượt như Sheets
            raise KhoMatKetNoi(f'Google Drive quá hạn mức (429 — vượt số yêu cầu Drive mỗi phút) sau {SO_LAN_THU} lần thử — chờ '
                               f'khoảng một phút rồi chạy lại; nhiều máy cùng đẩy / tải lên thì giãn ra ({loi_cuoi})')
        raise KhoMatKetNoi(f'Drive không phản hồi sau {SO_LAN_THU} lần thử ({loi_cuoi})')

    # ---- siêu dữ liệu ----
    def about(self, fields='user(emailAddress,displayName),storageQuota'):
        return self._goi('GET', f'{GOC}/about', params={'fields': fields}).json()

    def gio_may_chu(self):
        """Giờ của Drive (UTC, theo header Date) — khóa thuê tính hạn theo giờ này, Bước 0 so lệch với đồng hồ máy."""
        r = self._goi('GET', f'{GOC}/about', params={'fields': 'user(emailAddress)'})
        return parsedate_to_datetime(r.headers['Date']).astimezone(timezone.utc)

    def files_get(self, file_id, fields=TRUONG_FILE):
        return self._goi('GET', f'{GOC}/files/{file_id}', params={'fields': fields}).json()

    def files_list(self, q, fields=TRUONG_FILE, order_by=None, page_size=1000):
        """Mọi file khớp q (tự lật trang)."""
        out, token = [], None
        while True:
            params = {'q': q, 'fields': f'nextPageToken,files({fields})', 'pageSize': page_size, 'spaces': 'drive'}
            if order_by:
                params['orderBy'] = order_by
            if token:
                params['pageToken'] = token
            d = self._goi('GET', f'{GOC}/files', params=params).json()
            out.extend(d.get('files') or [])
            token = d.get('nextPageToken')
            if not token:
                return out

    def generate_ids(self, count=1):
        return self._goi('GET', f'{GOC}/files/generateIds', params={'count': count, 'space': 'drive', 'type': 'files'}).json()['ids']

    def tao(self, metadata, fields=TRUONG_FILE):
        """Tạo file không có nội dung (thư mục, Sheet rỗng, file khóa 0 byte). metadata có 'id' dựng sẵn mà Drive đã có → trả file đó."""
        try:
            return self._goi('POST', f'{GOC}/files', params={'fields': fields}, json=metadata).json()
        except KhoLoiHttp as e:
            if e.status == 409 and metadata.get('id'):
                return self.files_get(metadata['id'], fields)
            raise

    def tao_thu_muc(self, ten, cha_id, properties=None, file_id=None, fields=TRUONG_FILE):
        meta = {'name': ten, 'mimeType': MIME_THU_MUC, 'parents': [cha_id], 'properties': properties or {}}
        if file_id:
            meta['id'] = file_id
        return self.tao(meta, fields)

    def sua(self, file_id, metadata=None, add_parents=None, remove_parents=None, fields=TRUONG_FILE):
        """Đổi tên/thuộc tính/thư mục cha (di chuyển giữ nguyên ID)."""
        params = {'fields': fields}
        if add_parents:
            params['addParents'] = add_parents
        if remove_parents:
            params['removeParents'] = remove_parents
        return self._goi('PATCH', f'{GOC}/files/{file_id}', params=params, json=metadata or {}).json()

    def vao_thung_rac(self, file_id):
        """Cách bỏ file DUY NHẤT (chỉ chủ sở hữu làm được; khôi phục được trong 30 ngày)."""
        return self.sua(file_id, {'trashed': True})

    def khoi_phuc(self, file_id):
        return self.sua(file_id, {'trashed': False})

    def sao_chep(self, file_id, metadata, fields=TRUONG_FILE):
        return self._goi('POST', f'{GOC}/files/{file_id}/copy', params={'fields': fields}, json=metadata).json()

    # ---- quyền chia sẻ ----
    def quyen_liet_ke(self, file_id):
        return self._goi('GET', f'{GOC}/files/{file_id}/permissions',
                         params={'fields': f'permissions({TRUONG_QUYEN})'}).json().get('permissions') or []

    def quyen_tao(self, file_id, body, gui_thu=False):
        return self._goi('POST', f'{GOC}/files/{file_id}/permissions', json=body,
                         params={'fields': TRUONG_QUYEN, 'sendNotificationEmail': str(bool(gui_thu)).lower()}).json()

    def quyen_sua(self, file_id, quyen_id, body, chuyen_so_huu=False):
        """chuyen_so_huu=True + body {'role': 'owner'}: người được đề nghị (pendingOwner) nhận làm chủ."""
        params = {'fields': TRUONG_QUYEN}
        if chuyen_so_huu:
            params['transferOwnership'] = 'true'
        return self._goi('PATCH', f'{GOC}/files/{file_id}/permissions/{quyen_id}', params=params, json=body).json()

    def quyen_bo(self, file_id, quyen_id):
        """Bỏ một quyền chia sẻ (không đụng tới file)."""
        self._goi('DELETE', f'{GOC}/files/{file_id}/permissions/{quyen_id}', ok=(200, 204))

    # ---- tải lên ----
    def tai_len(self, nguon, metadata, file_id=None, mime=None, fields=TRUONG_FILE, uri_tiep=None, luu_uri=None, tien_do=None):
        """Tải lên nội dung nguon (đường dẫn file cục bộ hoặc bytes). file_id=None → tạo mới theo metadata (nên có 'id' dựng sẵn, 'parents', 'properties');
        file_id có → thay nội dung file đó (metadata chỉ chứa trường cần đổi). Đặt metadata['mimeType'] = MIME_SHEET để Drive
        chuyển xlsx thành Google Sheet. uri_tiep/luu_uri: tiếp tục / ghi lại URI tải lên nối tiếp để chạy lại sau khi máy treo.
        tien_do(da_gui, tong). Trả tài nguyên file sau khi Drive nhận đủ."""
        if isinstance(nguon, (bytes, bytearray)):
            nguon, tong = bytes(nguon), len(nguon)
            mime = mime or 'application/octet-stream'
        else:
            nguon = Path(nguon)
            tong = nguon.stat().st_size
            mime = mime or mimetypes.guess_type(nguon.name)[0] or 'application/octet-stream'
        try:
            if tong <= NGUONG_NOI_TIEP and not uri_tiep:
                return self._tai_len_mot_lan(nguon, metadata, file_id, mime, fields)
            return self._tai_len_noi_tiep(nguon, tong, metadata, file_id, mime, fields, uri_tiep, luu_uri, tien_do)
        except KhoLoiHttp as e:
            if e.status == 409 and not file_id and metadata.get('id'):
                return self.files_get(metadata['id'], fields)    # lần thử trước đã tới nơi
            raise

    def _url_tai_len(self, file_id):
        return (f'{GOC_TAI_LEN}/files/{file_id}', 'PATCH') if file_id else (f'{GOC_TAI_LEN}/files', 'POST')

    def _tai_len_mot_lan(self, nguon, metadata, file_id, mime, fields):
        ranh = f'gtdd_{uuid.uuid4().hex}'
        than = (f'--{ranh}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n'.encode('utf-8')
                + json.dumps(metadata, ensure_ascii=False).encode('utf-8')
                + f'\r\n--{ranh}\r\nContent-Type: {mime}\r\n\r\n'.encode('utf-8')
                + (nguon if isinstance(nguon, bytes) else nguon.read_bytes()) + f'\r\n--{ranh}--'.encode('utf-8'))
        url, method = self._url_tai_len(file_id)
        return self._goi(method, url, params={'uploadType': 'multipart', 'fields': fields}, data=than,
                         headers={'Content-Type': f'multipart/related; boundary={ranh}'}).json()

    def _mo_phien_tai_len(self, tong, metadata, file_id, mime, fields):
        url, method = self._url_tai_len(file_id)
        r = self._goi(method, url, params={'uploadType': 'resumable', 'fields': fields}, json=metadata,
                      headers={'X-Upload-Content-Type': mime, 'X-Upload-Content-Length': str(tong)})
        return r.headers['Location']

    def _hoi_vi_tri(self, uri, tong):
        """Hỏi Drive đã nhận tới đâu → (byte kế tiếp, None) hoặc (tong, tài nguyên file) nếu đã đủ."""
        for lan in range(SO_LAN_THU):
            try:
                r = self.phien.request('PUT', uri, data=b'', headers={'Content-Range': f'bytes */{tong}'}, timeout=THOI_GIAN_CHO)
            except _LOI_MANG:
                self._cho(lan)
                continue
            if r.status_code in (200, 201):
                return tong, r.json()
            if r.status_code == 308:
                return _vi_tri_da_nhan(r.headers.get('Range')), None
            if r.status_code in (404, 410):
                raise PhienTaiLenHetHan(f'Phiên tải lên hết hạn (HTTP {r.status_code})')
            if not _nen_thu_lai(r):
                raise _loi_tu_phan_hoi(r)
            self._cho(lan, r)
        raise KhoMatKetNoi('Không hỏi được Drive đã nhận tới đâu')

    def _tai_len_noi_tiep(self, nguon, tong, metadata, file_id, mime, fields, uri, luu_uri, tien_do):
        for _ in range(2):                                     # lượt 2: phiên cũ hết hạn → xin phiên mới, gửi lại từ đầu
            try:
                if uri:
                    vi_tri, xong = self._hoi_vi_tri(uri, tong)
                    if xong is not None:
                        return xong
                else:
                    uri, vi_tri = self._mo_phien_tai_len(tong, metadata, file_id, mime, fields), 0
                    if luu_uri:
                        luu_uri(uri)
                return self._gui_cac_khoi(uri, nguon, tong, vi_tri, tien_do)
            except PhienTaiLenHetHan:
                uri = None
        raise KhoMatKetNoi('Drive liên tục hủy phiên tải lên')

    def _gui_cac_khoi(self, uri, nguon, tong, vi_tri, tien_do):
        lan = 0
        with (io.BytesIO(nguon) if isinstance(nguon, bytes) else open(nguon, 'rb')) as f:
            while True:
                f.seek(vi_tri)
                khoi = f.read(KHOI)
                cuoi = vi_tri + len(khoi) - 1
                try:
                    r = self.phien.request('PUT', uri, data=khoi, timeout=THOI_GIAN_CHO,
                                           headers={'Content-Range': f'bytes {vi_tri}-{cuoi}/{tong}' if khoi else f'bytes */{tong}'})
                except _LOI_MANG:
                    r = None
                if r is not None and r.status_code in (200, 201):
                    if tien_do:
                        tien_do(tong, tong)
                    return r.json()
                if r is not None and r.status_code == 308:
                    vi_tri, lan = _vi_tri_da_nhan(r.headers.get('Range')), 0
                    if tien_do:
                        tien_do(vi_tri, tong)
                    continue
                if r is not None and r.status_code in (404, 410):
                    raise PhienTaiLenHetHan(f'Phiên tải lên hết hạn (HTTP {r.status_code})')
                if r is not None and not _nen_thu_lai(r):
                    raise _loi_tu_phan_hoi(r)
                lan += 1
                if lan >= SO_LAN_THU:
                    raise KhoMatKetNoi(f'Tải lên {getattr(nguon, "name", "dữ liệu")} đứt sau {SO_LAN_THU} lần thử')
                self._cho(lan, r)
                vi_tri, xong = self._hoi_vi_tri(uri, tong)
                if xong is not None:
                    return xong

    # ---- tải về ----
    def doc_noi_dung(self, file_id, xuat_mime=None):
        """Nội dung file vào bộ nhớ (file nhỏ: JSON, ảnh xem rà soát) — không ghi đĩa, không tải tiếp."""
        if xuat_mime:
            return self._goi('GET', f'{GOC}/files/{file_id}/export', params={'mimeType': xuat_mime}).content
        return self._goi('GET', f'{GOC}/files/{file_id}', params={'alt': 'media'}).content

    def tai_ve(self, file_id, dich, sha256_mong_doi=None, xuat_mime=None):
        """Tải nội dung file về dich (qua dich.part, đứt mạng thì xin tiếp từ byte đã có). xuat_mime: xuất Google Sheet sang
        định dạng đó (files.export, Drive giới hạn 10 MB, không tiếp được nên tải lại từ đầu). Lệch sha256 → bỏ .part, báo lỗi.
        .part sót từ lần trước chỉ được nối tiếp khi file trên Drive vẫn là bản đó: `version` + `md5Checksum` lúc bắt đầu tải ghi cạnh
        .part (`<tên>.part.json`), lần sau hỏi lại Drive (một files.get) — khác hay thiếu dấu → bỏ .part, tải từ đầu, không ra file lai
        hai bản (rà soát 11/11/2026). Trả sha256 của file đã tải."""
        dich = Path(dich)
        dich.parent.mkdir(parents=True, exist_ok=True)
        tam = dich.with_name(dich.name + '.part')
        dau = tam.with_name(tam.name + '.json')
        if xuat_mime:
            url, params = f'{GOC}/files/{file_id}/export', {'mimeType': xuat_mime}
            tam.unlink(missing_ok=True)
            dau.unlink(missing_ok=True)
        else:
            url, params = f'{GOC}/files/{file_id}', {'alt': 'media'}
            tt = self.files_get(file_id, fields='version,md5Checksum')
            ban = {'version': tt.get('version'), 'md5': tt.get('md5Checksum')}
            if tam.exists() and _doc_dau(dau) != ban:
                tam.unlink()                      # Drive đã có bản khác (hoặc không biết bản nào): byte đã tải không nối được
            if not tam.exists():
                dau.write_text(json.dumps(ban), encoding='utf-8')
        for lan in range(SO_LAN_THU):
            da_co = tam.stat().st_size if tam.exists() else 0
            # identity: phiên xin gzip (xac_thuc.phien_tu_creds) — Range phải tính trên đúng byte của file để tải tiếp sau khi đứt
            headers = {'Accept-Encoding': 'identity', **({'Range': f'bytes={da_co}-'} if da_co else {})}
            r = self._goi('GET', url, ok=(200, 206, 416), stream=True, params=params, headers=headers)
            try:
                if r.status_code == 416:          # .part đã đủ từ lần trước (máy treo trước khi đổi tên)
                    break
                with open(tam, 'ab' if r.status_code == 206 else 'wb') as f:
                    for khoi in r.iter_content(KHOI_TAI_VE):
                        f.write(khoi)
                break
            except _LOI_MANG_TAI_VE:
                if xuat_mime and tam.exists():
                    tam.unlink()
                self._cho(lan)
            finally:
                r.close()
        else:
            raise KhoMatKetNoi(f'Tải về {dich.name} đứt sau {SO_LAN_THU} lần thử (phần đã tải giữ ở {tam.name})')
        sha = sha256_tep(tam)
        if sha256_mong_doi and sha != sha256_mong_doi.lower():
            tam.unlink()
            dau.unlink(missing_ok=True)
            raise KhoLechSha(f'Tải về {dich.name} lệch sha256 so với Drive — đã bỏ bản tải, thử lại')
        os.replace(tam, dich)
        dau.unlink(missing_ok=True)
        return sha


def _doc_dau(dau):
    """Dấu bản (version + md5) ghi cạnh .part; thiếu / hỏng → None (coi như không biết bản nào → tải lại từ đầu)."""
    try:
        d = json.loads(dau.read_text(encoding='utf-8'))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None
