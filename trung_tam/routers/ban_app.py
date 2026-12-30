"""Bản app Bá Nin để app tự cập nhật (docs/app-windows.md mục 5d) — hai tuyến KHÔNG cần đăng nhập và không kiểm bản app: app đã cũ
hơn bản tối thiểu (426) hay phiên đã hết vẫn phải lấy được bản mới. Bộ cài không chứa dữ liệu nào của người dùng; app chỉ cài bản
có chữ ký đúng khóa của quản trị (khóa công khai nằm trong app), nên máy chủ này không tự đưa được bản lạ vào máy người dùng.

Thư mục TRUNG_TAM_BAN_APP/<nền>/ gồm bộ cài và ban.json:
    {"ban": "0.2.0", "tep": "BaNin_0.2.0_x64-setup.exe", "chu_ky": "<nội dung file .sig>", "ghi_chu": "…", "luc": "<RFC 3339>"}
- `windows-x86_64`: app Bá Nin, do trung_tam/trien_khai/phat_hanh_app.py chép lên.
- `android-apk`: APK Bá Nin Quét, do trung_tam/trien_khai/phat_hanh_android.py chép lên; không có `chu_ky` (APK đã ký bằng khóa phát hành
  Android, máy Android tự kiểm khi cài đè) mà có `sha256` + `co` (số byte) của APK: {"ban", "tep", "sha256", "co", "ghi_chu", "luc"}.

Kênh thử (VH-7): bản thử nằm ở thư mục riêng `<nền>-thu/` cùng dạng; máy chọn kênh thử hỏi thêm `&kenh=thu` và nhận bản LỚN HƠN trong
hai kênh (bản thử chưa lên ổn định thì chỉ máy thử thấy; lên ổn định rồi thì ai cũng thấy). Máy không gửi `kenh` là kênh ổn định như cũ.

GET /api/v1/ban-app/{nen}?ban=<bản đang chạy>[&kenh=thu]   204 khi không có bản nào mới hơn; có thì trả đúng dạng trình cập nhật của Tauri đọc
                                                (version, notes, pub_date, url, signature); `android-apk` thay `signature` bằng
                                                `size` (số byte) và `sha256` (ban.json cũ chưa ghi băm thì không có `sha256`)
GET /api/v1/ban-app/{nen}/tep/{ten}             bộ cài — chỉ đúng tệp ban.json đang ghi
GET /api/v1/ban-app/{nen}/bo-cai                chuyển (307) tới bộ cài đang phát — link cố định gửi cho máy chưa cài app"""

import json
import re
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, RedirectResponse, Response
from starlette.requests import Request

from trung_tam.dau_tep import file_name_prefix
from trung_tam.loi import NOT_FOUND, ApiError

router = APIRouter()
MANIFEST_NAME = 'ban.json'
NEN_WINDOWS = 'windows-x86_64'
NEN_ANDROID = 'android-apk'
MEDIA_TYPES = {'.apk': 'application/vnd.android.package-archive'}
PLATFORM_RE = re.compile(r'[a-z0-9]++(?:-[a-z0-9_]++)++')   # possessive: tránh ReDoS đa thức (CodeQL py/polynomial-redos)
TEST_SUFFIX = '-thu'


def so_ban(version):
    """'0.2.0' / 'v0.2.0' → (0, 2, 0) để so; không phải dãy số → () (nhỏ hơn mọi bản)."""
    try:
        return tuple(int(part) for part in str(version).strip().removeprefix('v').split('.'))
    except ValueError:
        return ()


def doc_ban(request, platform):
    """(nội dung ban.json, đường dẫn bộ cài) của một nền; chưa cấu hình / chưa phát hành / ban.json hỏng / `co` lệch cỡ tệp → None.
    Không kiểm `chu_ky`: APK Android không có — tuyến hỏi bản mới tự kiểm."""
    root = request.app.state.config.app_version_dir
    if not root or not PLATFORM_RE.fullmatch(platform):
        return None
    directory = Path(root) / platform
    try:
        manifest = json.loads((directory / MANIFEST_NAME).read_text(encoding='utf-8'))
        installer = directory / manifest['tep']
        if not so_ban(manifest['ban']) or installer.parent != directory or installer.resolve().parent != directory.resolve() or not installer.is_file():   # resolve: symlink trỏ ra ngoài thư mục nền cũng từ chối
            return None
        if manifest.get('co') is not None and manifest['co'] != installer.stat().st_size:
            return None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return manifest, installer


@router.get('/api/v1/ban-app/{nen}')
def ban_moi(nen: str, request: Request, ban: str = '', kenh: str = ''):
    # ứng viên: bản kênh ổn định và (máy kênh thử) bản kênh thử; chỉ nhận bản MỚI HƠN máy và dùng được (APK không cần chu_ky).
    # Lấy bản lớn hơn, bằng nhau thì bản ổn định — bản thử thiếu chu_ky thì rơi về bản ổn định (nếu nó mới hơn) thay vì 204
    candidates = []
    for channel_platform in ([nen + TEST_SUFFIX] if kenh == 'thu' else []) + [nen]:
        release = doc_ban(request, channel_platform)
        if release and so_ban(release[0]['ban']) > so_ban(ban) and (nen == NEN_ANDROID or release[0].get('chu_ky')):
            candidates.append((so_ban(release[0]['ban']), channel_platform == nen, channel_platform, release))
    if not candidates:
        return Response(status_code=204)
    published_platform, release = max(candidates, key=lambda candidate: candidate[:2])[2:]
    manifest, installer = release
    payload = {'version': manifest['ban'], 'notes': manifest.get('ghi_chu') or '', 'url': str(request.url_for('tep_ban_app', nen=published_platform, ten=installer.name))}
    if nen == NEN_ANDROID:
        # app Bá Nin Quét: cỡ để hiện trước khi tải, băm để so sau khi tải; chữ ký APK do máy Android tự kiểm lúc cài
        payload['size'] = installer.stat().st_size
        if manifest.get('sha256'):
            payload['sha256'] = manifest['sha256']
    else:
        payload['signature'] = manifest['chu_ky']
    if manifest.get('luc'):
        payload['pub_date'] = manifest['luc']
    return payload


@router.get('/api/v1/ban-app/{nen}/tep/{ten}', name='tep_ban_app')
def tep_ban_app(nen: str, ten: str, request: Request):
    release = doc_ban(request, nen)
    if not release or release[1].name != ten:
        raise ApiError(404, NOT_FOUND, 'Không có bản app này trên máy chủ.')
    return FileResponse(release[1], media_type=MEDIA_TYPES.get(release[1].suffix.lower(), 'application/octet-stream'),
                        headers={'Content-Disposition': file_name_prefix(ten)})


@router.get('/api/v1/ban-app/{nen}/bo-cai')
def bo_cai_moi_nhat(nen: str, request: Request):
    """Link cố định của bộ cài đang phát (cài app lên máy mới): không phải sửa link mỗi lần phát bản."""
    release = doc_ban(request, nen)
    if not release:
        raise ApiError(404, NOT_FOUND, 'Máy chủ chưa phát hành bản app nào.')
    return RedirectResponse(str(request.url_for('tep_ban_app', nen=nen, ten=release[1].name)), status_code=307)
