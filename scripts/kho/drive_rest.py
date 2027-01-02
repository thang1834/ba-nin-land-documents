"""
Gọi Google Drive API v3 bằng REST trên một phiên HTTP đã xác thực (xac_thuc.http_session; test truyền phiên giả).

- Thử lại khi 429, 5xx, 403 rateLimitExceeded/userRateLimitExceeded/backendError hoặc lỗi mạng: chờ min(2^n + ngẫu nhiên, 64) giây,
  theo Retry-After nếu Drive gửi, tối đa SO_LAN_THU lần (https://developers.google.com/workspace/drive/api/guides/limits).
- Tải lên: ≤ NGUONG_NOI_TIEP gửi một lần (multipart); lớn hơn thì nối tiếp (resumable) từng khối KHOI (bội số 256 KiB), đứt mạng
  thì hỏi Drive đã nhận tới đâu rồi gửi tiếp; phiên tải lên hết hạn (404/410) thì làm lại từ đầu
  (https://developers.google.com/workspace/drive/api/guides/manage-uploads). File mới mang ID dựng sẵn thì thử lại mà Drive đã có file
  sẽ trả 409, không sinh bản trùng.
- Tải về: ghi <đích>.part, đứt mạng thì xin tiếp bằng Range, xong kiểm sha256 (nếu biết) rồi mới đổi tên thành file đích.
- Thân JSON / lỗi đọc vào RAM tối đa RESPONSE_BODY_CAP byte thực (#1029, đếm byte nhận được, không xét Content-Length);
  nội dung file tải về đi thẳng ra đĩa theo khúc, không qua trần này.
- KHÔNG có lệnh xóa vĩnh viễn: _goi chỉ cho DELETE với quyền chia sẻ (/permissions/); bỏ file chỉ bằng vao_thung_rac
  (Drive tự dọn thùng rác sau 30 ngày).
- Quyền: liệt kê / cấp / bỏ quyền.
- Chép: sao_chep — Drive chép ở phía Google (bàn giao tự động của máy chủ, trung_tam/ban_giao_drive.py).
"""

import hashlib
import io
import json
import mimetypes
import os
import random
import time
import uuid
from pathlib import Path

import requests

from kho.loi import StoreNotSignedIn, StoreOutOfSpace, StoreNoPermission, StoreShaMismatch, StoreError, StoreHttpError, StoreDisconnected

ROOT_URL = 'https://www.googleapis.com/drive/v3'
UPLOAD_ROOT_URL = 'https://www.googleapis.com/upload/drive/v3'
FILE_FIELDS = ('id,name,mimeType,parents,size,md5Checksum,sha256Checksum,version,createdTime,modifiedTime,trashed,'
               'ownedByMe,owners(emailAddress),properties,capabilities(canEdit,canTrash)')
PERMISSION_FIELDS = 'id,type,emailAddress,role,pendingOwner'
MAX_ATTEMPTS = 8
MAX_WAIT = 64                          # giây
RESUMABLE_THRESHOLD = 5 * 1024 * 1024        # file lớn hơn → tải lên nối tiếp
CHUNK = 8 * 1024 * 1024                   # khối tải lên nối tiếp (bội số 256 KiB); PDF quét vài MB đi trọn một khối
DOWNLOAD_CHUNK = 1024 * 1024
RESPONSE_BODY_CAP = 16 * 1024 * 1024   # #1029: trần thân JSON / lỗi đọc vào RAM, như các trần 16 MiB khác — Drive chỉ trả siêu dữ liệu / lỗi, vài KB tới vài MB khi liệt kê
TIMEOUT = (10, 120)                # (kết nối, đọc) giây
_RETRY_REASONS = {'rateLimitExceeded', 'userRateLimitExceeded', 'backendError', 'internalError'}
_TIMEOUT_REASONS = {'storageQuotaExceeded', 'quotaExceeded'}
_OTHER_403_REASONS = {'generatedIdNotSupported', 'fileNotDownloadable', 'fileNotExportable', 'exportSizeLimitExceeded',
                   'fileNotCopyable', 'cannotCopyFile'}      # 403 không phải do thiếu quyền → StoreHttpError giữ lý do
try:   # token hết hiệu lực / mất mạng lúc làm mới token (google-auth); thiếu thư viện thì chỉ còn lỗi mạng của requests
    from google.auth.exceptions import RefreshError, TransportError
    _TOKEN_ERRORS, _NETWORK_ERRORS = (RefreshError,), (requests.ConnectionError, requests.Timeout, TransportError)
except ImportError:   # pragma: no cover
    _TOKEN_ERRORS, _NETWORK_ERRORS = (), (requests.ConnectionError, requests.Timeout)
_DOWNLOAD_NETWORK_ERRORS = _NETWORK_ERRORS + (requests.exceptions.ChunkedEncodingError,)   # đứt giữa lúc đang nhận nội dung


class ResponseBodyTooLarge(StoreError):
    """Thân JSON / lỗi của Drive vượt RESPONSE_BODY_CAP (#1029) — dừng đọc ngay, không thử lại (Drive trả lại cũng phình như cũ)."""


def _read_capped_body(resp):
    """Đọc thân trả lời theo khúc, tối đa RESPONSE_BODY_CAP byte thực (#1029): đếm byte nhận được (đã giải nén), không xét
    Content-Length — khai nhỏ / chunked không khai vẫn bị chặn, dừng đọc ngay khi vượt trần. Vượt trần → ResponseBodyTooLarge.
    Đọc xong thân nằm ở resp._content nên resp.text / resp.json() dùng như cũ; kết nối đóng trong mọi trường hợp."""
    try:
        chunks, total = [], 0
        for chunk in resp.iter_content(DOWNLOAD_CHUNK):
            total += len(chunk)
            if total > RESPONSE_BODY_CAP:
                raise ResponseBodyTooLarge(f'Drive trả thân vượt trần {RESPONSE_BODY_CAP // 1024 // 1024} MiB (#1029)')
            chunks.append(chunk)
        resp._content = b''.join(chunks)
    finally:
        resp.close()


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(DOWNLOAD_CHUNK), b''):
            h.update(chunk)
    return h.hexdigest()


def _reason(resp):
    """Lý do Drive ghi trong thân lỗi (error.errors[0].reason), '' nếu không đọc được."""
    try:
        err = resp.json().get('error') or {}
    except ValueError:
        return ''
    errs = err.get('errors') or [{}]
    return errs[0].get('reason') or err.get('status') or ''


def _should_retry(resp):
    return resp.status_code == 429 or resp.status_code >= 500 or (resp.status_code == 403 and _reason(resp) in _RETRY_REASONS)


def _error_from_response(resp):
    reason = _reason(resp)
    detail = resp.text[:200] if resp.text else ''
    if resp.status_code == 401:
        return StoreNotSignedIn('Google từ chối token (401) — đăng nhập lại: python -X utf8 scripts/kho_dang_nhap.py --kho')
    if resp.status_code == 403 and reason in _TIMEOUT_REASONS:
        return StoreOutOfSpace('Drive báo hết dung lượng của tài khoản tạo file (storageQuotaExceeded)')
    if resp.status_code == 403 and reason not in _OTHER_403_REASONS:
        return StoreNoPermission(f'Tài khoản đang đăng nhập không có quyền ({reason or "403"})')
    return StoreHttpError(resp.status_code, reason, detail)


def _received_position(range_header):
    """'bytes=0-1048575' → 1048576 (byte kế tiếp cần gửi); không có Range → 0."""
    if not range_header or '-' not in range_header:
        return 0
    return int(range_header.rsplit('-', 1)[1]) + 1


class UploadSessionExpired(StoreError):
    """URI tải lên nối tiếp không còn dùng được (404/410) — phải xin phiên mới và gửi lại từ đầu."""


class DriveRest:
    def __init__(self, session, sleep=time.sleep):
        self.session = session
        self.sleep_fn = sleep

    # ---- lõi gọi HTTP ----
    def _wait(self, attempt, resp=None):
        after = resp.headers.get('Retry-After') if resp is not None else None
        seconds = float(after) if after and str(after).isdigit() else min(2 ** attempt + random.random(), MAX_WAIT)
        self.sleep_fn(min(seconds, MAX_WAIT))

    def _call(self, method, url, *, ok=(200,), stream=False, **kw):
        if method.upper() == 'DELETE' and '/permissions/' not in url:
            raise ValueError('Kho không có lệnh xóa vĩnh viễn — dùng vao_thung_rac()')
        kw.setdefault('timeout', TIMEOUT)
        last_error, rate_limited = None, False
        for attempt in range(MAX_ATTEMPTS):
            try:
                # stream=True luôn (#1029): thân JSON / lỗi đọc theo khúc có trần ở dưới, không nạp trọn thân phình vào RAM;
                # stream=True của nơi gọi (tải nội dung file) mà mã đạt thì trả nguyên để ghi thẳng ra đĩa, không qua trần
                resp = self.session.request(method, url, stream=True, **kw)
                if not (stream and resp.status_code in ok):
                    _read_capped_body(resp)
            except _TOKEN_ERRORS as e:
                raise StoreNotSignedIn('Token Google hết hiệu lực (đã đổi mật khẩu hoặc thu hồi quyền app) — đăng nhập lại: '
                                      'python -X utf8 scripts/kho_dang_nhap.py --kho') from e
            except _DOWNLOAD_NETWORK_ERRORS as e:   # đứt cả giữa lúc đang đọc thân, như đứt lúc gửi yêu cầu
                last_error, rate_limited = e, False
                self._wait(attempt)
                continue
            if resp.status_code in ok:
                return resp
            if not _should_retry(resp):
                raise _error_from_response(resp)
            last_error, rate_limited = _error_from_response(resp), resp.status_code == 429
            self._wait(attempt, resp)
        if rate_limited:                     # lần thử cuối vẫn 429: vượt hạn mức mỗi phút (rà soát T7-201), không phải mất mạng
            # Drive tính theo đơn vị hạn mức mỗi phút (325 000/người: files.list 100, files.get 5…)
            raise StoreDisconnected(f'Google Drive quá hạn mức (429 — vượt số yêu cầu Drive mỗi phút) sau {MAX_ATTEMPTS} lần thử — chờ '
                               f'khoảng một phút rồi chạy lại; nhiều máy cùng đẩy / tải lên thì giãn ra ({last_error})')
        raise StoreDisconnected(f'Drive không phản hồi sau {MAX_ATTEMPTS} lần thử ({last_error})')

    # ---- siêu dữ liệu ----
    def about(self, fields='user(emailAddress,displayName),storageQuota'):
        return self._call('GET', f'{ROOT_URL}/about', params={'fields': fields}).json()

    def files_get(self, file_id, fields=FILE_FIELDS):
        return self._call('GET', f'{ROOT_URL}/files/{file_id}', params={'fields': fields}).json()

    def files_list(self, q, fields=FILE_FIELDS, order_by=None, page_size=1000):
        """Mọi file khớp q (tự lật trang)."""
        out, token = [], None
        while True:
            params = {'q': q, 'fields': f'nextPageToken,files({fields})', 'pageSize': page_size, 'spaces': 'drive'}
            if order_by:
                params['orderBy'] = order_by
            if token:
                params['pageToken'] = token
            d = self._call('GET', f'{ROOT_URL}/files', params=params).json()
            out.extend(d.get('files') or [])
            token = d.get('nextPageToken')
            if not token:
                return out

    def create(self, metadata, fields=FILE_FIELDS):
        """Tạo file không có nội dung (thư mục, Sheet rỗng). metadata có 'id' dựng sẵn mà Drive đã có → trả file đó."""
        try:
            return self._call('POST', f'{ROOT_URL}/files', params={'fields': fields}, json=metadata).json()
        except StoreHttpError as e:
            if e.status == 409 and metadata.get('id'):
                return self.files_get(metadata['id'], fields)
            raise

    def copy(self, file_id, metadata, fields=FILE_FIELDS):
        """Bản chép của file, Drive chép ở phía Google (không tải nội dung về / lên); metadata: tên, thư mục cha, thuộc tính của bản chép."""
        return self._call('POST', f'{ROOT_URL}/files/{file_id}/copy', params={'fields': fields}, json=metadata).json()

    def update(self, file_id, metadata=None, add_parents=None, remove_parents=None, fields=FILE_FIELDS):
        """Đổi tên/thuộc tính/thư mục cha (di chuyển giữ nguyên ID)."""
        params = {'fields': fields}
        if add_parents:
            params['addParents'] = add_parents
        if remove_parents:
            params['removeParents'] = remove_parents
        return self._call('PATCH', f'{ROOT_URL}/files/{file_id}', params=params, json=metadata or {}).json()

    def trash(self, file_id):
        """Cách bỏ file DUY NHẤT (chỉ chủ sở hữu làm được; khôi phục được trong 30 ngày)."""
        return self.update(file_id, {'trashed': True})

    # ---- quyền chia sẻ ----
    def list_permissions(self, file_id):
        return self._call('GET', f'{ROOT_URL}/files/{file_id}/permissions',
                         params={'fields': f'permissions({PERMISSION_FIELDS})'}).json().get('permissions') or []

    def create_permission(self, file_id, body, send_email=False):
        return self._call('POST', f'{ROOT_URL}/files/{file_id}/permissions', json=body,
                         params={'fields': PERMISSION_FIELDS, 'sendNotificationEmail': str(bool(send_email)).lower()}).json()

    def remove_permission(self, file_id, permission_id):
        """Bỏ một quyền chia sẻ (không đụng tới file)."""
        self._call('DELETE', f'{ROOT_URL}/files/{file_id}/permissions/{permission_id}', ok=(200, 204))

    # ---- tải lên ----
    def upload(self, source, metadata, file_id=None, mime=None, fields=FILE_FIELDS, resume_uri=None, save_uri=None, progress=None):
        """Tải lên nội dung nguon (đường dẫn file cục bộ hoặc bytes). file_id=None → tạo mới theo metadata (nên có 'id' dựng sẵn, 'parents', 'properties');
        file_id có → thay nội dung file đó (metadata chỉ chứa trường cần đổi). Đặt metadata['mimeType'] = MIME_SHEET để Drive
        chuyển xlsx thành Google Sheet. uri_tiep/luu_uri: tiếp tục / ghi lại URI tải lên nối tiếp để chạy lại sau khi máy treo.
        tien_do(da_gui, tong). Trả tài nguyên file sau khi Drive nhận đủ."""
        if isinstance(source, (bytes, bytearray)):
            source, total = bytes(source), len(source)
            mime = mime or 'application/octet-stream'
        else:
            source = Path(source)
            total = source.stat().st_size
            mime = mime or mimetypes.guess_type(source.name)[0] or 'application/octet-stream'
        try:
            if total <= RESUMABLE_THRESHOLD and not resume_uri:
                return self._upload_once(source, metadata, file_id, mime, fields)
            return self._upload_resumable(source, total, metadata, file_id, mime, fields, resume_uri, save_uri, progress)
        except StoreHttpError as e:
            if e.status == 409 and not file_id and metadata.get('id'):
                return self.files_get(metadata['id'], fields)    # lần thử trước đã tới nơi
            raise

    def _upload_url(self, file_id):
        return (f'{UPLOAD_ROOT_URL}/files/{file_id}', 'PATCH') if file_id else (f'{UPLOAD_ROOT_URL}/files', 'POST')

    def _upload_once(self, source, metadata, file_id, mime, fields):
        ranh = f'gtdd_{uuid.uuid4().hex}'
        than = (f'--{ranh}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n'.encode('utf-8')
                + json.dumps(metadata, ensure_ascii=False).encode('utf-8')
                + f'\r\n--{ranh}\r\nContent-Type: {mime}\r\n\r\n'.encode('utf-8')
                + (source if isinstance(source, bytes) else source.read_bytes()) + f'\r\n--{ranh}--'.encode('utf-8'))
        url, method = self._upload_url(file_id)
        return self._call(method, url, params={'uploadType': 'multipart', 'fields': fields}, data=than,
                         headers={'Content-Type': f'multipart/related; boundary={ranh}'}).json()

    def _open_upload_session(self, total, metadata, file_id, mime, fields):
        url, method = self._upload_url(file_id)
        r = self._call(method, url, params={'uploadType': 'resumable', 'fields': fields}, json=metadata,
                      headers={'X-Upload-Content-Type': mime, 'X-Upload-Content-Length': str(total)})
        return r.headers['Location']

    def _query_position(self, uri, total):
        """Hỏi Drive đã nhận tới đâu → (byte kế tiếp, None) hoặc (tong, tài nguyên file) nếu đã đủ."""
        for attempt in range(MAX_ATTEMPTS):
            try:
                r = self.session.request('PUT', uri, data=b'', headers={'Content-Range': f'bytes */{total}'}, timeout=TIMEOUT, stream=True)
                _read_capped_body(r)   # #1029: thân JSON / lỗi có trần như _call, không nạp trọn vào RAM
            except _DOWNLOAD_NETWORK_ERRORS:
                self._wait(attempt)
                continue
            if r.status_code in (200, 201):
                return total, r.json()
            if r.status_code == 308:
                return _received_position(r.headers.get('Range')), None
            if r.status_code in (404, 410):
                raise UploadSessionExpired(f'Phiên tải lên hết hạn (HTTP {r.status_code})')
            if not _should_retry(r):
                raise _error_from_response(r)
            self._wait(attempt, r)
        raise StoreDisconnected('Không hỏi được Drive đã nhận tới đâu')

    def _upload_resumable(self, source, total, metadata, file_id, mime, fields, uri, save_uri, progress):
        for _ in range(2):                                     # lượt 2: phiên cũ hết hạn → xin phiên mới, gửi lại từ đầu
            try:
                if uri:
                    position, xong = self._query_position(uri, total)
                    if xong is not None:
                        return xong
                else:
                    uri, position = self._open_upload_session(total, metadata, file_id, mime, fields), 0
                    if save_uri:
                        save_uri(uri)
                return self._send_chunks(uri, source, total, position, progress)
            except UploadSessionExpired:
                uri = None
        raise StoreDisconnected('Drive liên tục hủy phiên tải lên')

    def _send_chunks(self, uri, source, total, position, progress):
        attempt = 0
        with (io.BytesIO(source) if isinstance(source, bytes) else open(source, 'rb')) as f:
            while True:
                f.seek(position)
                chunk = f.read(CHUNK)
                last = position + len(chunk) - 1
                try:
                    r = self.session.request('PUT', uri, data=chunk, timeout=TIMEOUT, stream=True,
                                           headers={'Content-Range': f'bytes {position}-{last}/{total}' if chunk else f'bytes */{total}'})
                    _read_capped_body(r)   # #1029: thân JSON / lỗi có trần như _call, không nạp trọn vào RAM
                except _DOWNLOAD_NETWORK_ERRORS:
                    r = None
                if r is not None and r.status_code in (200, 201):
                    if progress:
                        progress(total, total)
                    return r.json()
                if r is not None and r.status_code == 308:
                    position, attempt = _received_position(r.headers.get('Range')), 0
                    if progress:
                        progress(position, total)
                    continue
                if r is not None and r.status_code in (404, 410):
                    raise UploadSessionExpired(f'Phiên tải lên hết hạn (HTTP {r.status_code})')
                if r is not None and not _should_retry(r):
                    raise _error_from_response(r)
                attempt += 1
                if attempt >= MAX_ATTEMPTS:
                    raise StoreDisconnected(f'Tải lên {getattr(source, "name", "dữ liệu")} đứt sau {MAX_ATTEMPTS} lần thử')
                self._wait(attempt, r)
                position, xong = self._query_position(uri, total)
                if xong is not None:
                    return xong

    # ---- tải về ----
    def download(self, file_id, destination, expected_sha256=None, export_mime=None):
        """Tải nội dung file về dich (qua dich.part, đứt mạng thì xin tiếp từ byte đã có). xuat_mime: xuất Google Sheet sang
        định dạng đó (files.export, Drive giới hạn 10 MB, không tiếp được nên tải lại từ đầu). Lệch sha256 → bỏ .part, báo lỗi.
        .part sót từ lần trước chỉ được nối tiếp khi file trên Drive vẫn là bản đó: `version` + `md5Checksum` lúc bắt đầu tải ghi cạnh
        .part (`<tên>.part.json`), lần sau hỏi lại Drive (một files.get) — khác hay thiếu dấu → bỏ .part, tải từ đầu, không ra file lai
        hai bản (rà soát 11/11/2026). Trả sha256 của file đã tải."""
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        center = destination.with_name(destination.name + '.part')
        head = center.with_name(center.name + '.json')
        if export_mime:
            url, params = f'{ROOT_URL}/files/{file_id}/export', {'mimeType': export_mime}
            center.unlink(missing_ok=True)
            head.unlink(missing_ok=True)
        else:
            url, params = f'{ROOT_URL}/files/{file_id}', {'alt': 'media'}
            tt = self.files_get(file_id, fields='version,md5Checksum')
            map = {'version': tt.get('version'), 'md5': tt.get('md5Checksum')}
            if center.exists() and _read_head(head) != map:
                center.unlink()                      # Drive đã có bản khác (hoặc không biết bản nào): byte đã tải không nối được
            if not center.exists():
                head.write_text(json.dumps(map), encoding='utf-8')
        for attempt in range(MAX_ATTEMPTS):
            already_has = center.stat().st_size if center.exists() else 0
            # identity: phiên xin gzip (xac_thuc.session_from_creds) — Range phải tính trên đúng byte của file để tải tiếp sau khi đứt
            headers = {'Accept-Encoding': 'identity', **({'Range': f'bytes={already_has}-'} if already_has else {})}
            r = self._call('GET', url, ok=(200, 206, 416), stream=True, params=params, headers=headers)
            try:
                if r.status_code == 416:          # .part đã đủ từ lần trước (máy treo trước khi đổi tên)
                    break
                with open(center, 'ab' if r.status_code == 206 else 'wb') as f:
                    for chunk in r.iter_content(DOWNLOAD_CHUNK):
                        f.write(chunk)
                break
            except _DOWNLOAD_NETWORK_ERRORS:
                if export_mime and center.exists():
                    center.unlink()
                self._wait(attempt)
            finally:
                r.close()
        else:
            raise StoreDisconnected(f'Tải về {destination.name} đứt sau {MAX_ATTEMPTS} lần thử (phần đã tải giữ ở {center.name})')
        sha = file_sha256(center)
        if expected_sha256 and sha != expected_sha256.lower():
            center.unlink()
            head.unlink(missing_ok=True)
            raise StoreShaMismatch(f'Tải về {destination.name} lệch sha256 so với Drive — đã bỏ bản tải, thử lại')
        os.replace(center, destination)
        head.unlink(missing_ok=True)
        return sha


def _read_head(head):
    """Dấu bản (version + md5) ghi cạnh .part; thiếu / hỏng → None (coi như không biết bản nào → tải lại từ đầu)."""
    try:
        d = json.loads(head.read_text(encoding='utf-8'))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None
