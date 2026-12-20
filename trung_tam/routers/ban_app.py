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

from trung_tam.dau_tep import dau_ten_file
from trung_tam.loi import KHONG_CO, LoiApi

router = APIRouter()
TEN_BAN = 'ban.json'
NEN_WINDOWS = 'windows-x86_64'
NEN_ANDROID = 'android-apk'
KIEU_TEP = {'.apk': 'application/vnd.android.package-archive'}
NEN = re.compile(r'[a-z0-9]++(?:-[a-z0-9_]++)++')   # possessive: tránh ReDoS đa thức (CodeQL py/polynomial-redos)
HAU_TO_THU = '-thu'


def so_ban(ban):
    """'0.2.0' / 'v0.2.0' → (0, 2, 0) để so; không phải dãy số → () (nhỏ hơn mọi bản)."""
    try:
        return tuple(int(x) for x in str(ban).strip().removeprefix('v').split('.'))
    except ValueError:
        return ()


def doc_ban(request, nen):
    """(nội dung ban.json, đường dẫn bộ cài) của một nền; chưa cấu hình / chưa phát hành / ban.json hỏng / `co` lệch cỡ tệp → None.
    Không kiểm `chu_ky`: APK Android không có — tuyến hỏi bản mới tự kiểm."""
    goc = request.app.state.cau_hinh.ban_app
    if not goc or not NEN.fullmatch(nen):
        return None
    thu_muc = Path(goc) / nen
    try:
        tt = json.loads((thu_muc / TEN_BAN).read_text(encoding='utf-8'))
        tep = thu_muc / tt['tep']
        if not so_ban(tt['ban']) or tep.parent != thu_muc or tep.resolve().parent != thu_muc.resolve() or not tep.is_file():   # resolve: symlink trỏ ra ngoài thư mục nền cũng từ chối
            return None
        if tt.get('co') is not None and tt['co'] != tep.stat().st_size:
            return None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return tt, tep


@router.get('/api/v1/ban-app/{nen}')
def ban_moi(nen: str, request: Request, ban: str = '', kenh: str = ''):
    # ứng viên: bản kênh ổn định và (máy kênh thử) bản kênh thử; chỉ nhận bản MỚI HƠN máy và dùng được (APK không cần chu_ky).
    # Lấy bản lớn hơn, bằng nhau thì bản ổn định — bản thử thiếu chu_ky thì rơi về bản ổn định (nếu nó mới hơn) thay vì 204
    tot = []
    for n in ([nen + HAU_TO_THU] if kenh == 'thu' else []) + [nen]:
        c = doc_ban(request, n)
        if c and so_ban(c[0]['ban']) > so_ban(ban) and (nen == NEN_ANDROID or c[0].get('chu_ky')):
            tot.append((so_ban(c[0]['ban']), n == nen, n, c))
    if not tot:
        return Response(status_code=204)
    nen_dang_phat, co = max(tot, key=lambda x: x[:2])[2:]
    tt, tep = co
    tra = {'version': tt['ban'], 'notes': tt.get('ghi_chu') or '', 'url': str(request.url_for('tep_ban_app', nen=nen_dang_phat, ten=tep.name))}
    if nen == NEN_ANDROID:
        # app Bá Nin Quét: cỡ để hiện trước khi tải, băm để so sau khi tải; chữ ký APK do máy Android tự kiểm lúc cài
        tra['size'] = tep.stat().st_size
        if tt.get('sha256'):
            tra['sha256'] = tt['sha256']
    else:
        tra['signature'] = tt['chu_ky']
    if tt.get('luc'):
        tra['pub_date'] = tt['luc']
    return tra


@router.get('/api/v1/ban-app/{nen}/tep/{ten}', name='tep_ban_app')
def tep_ban_app(nen: str, ten: str, request: Request):
    co = doc_ban(request, nen)
    if not co or co[1].name != ten:
        raise LoiApi(404, KHONG_CO, 'Không có bản app này trên máy chủ.')
    return FileResponse(co[1], media_type=KIEU_TEP.get(co[1].suffix.lower(), 'application/octet-stream'),
                        headers={'Content-Disposition': dau_ten_file(ten)})


@router.get('/api/v1/ban-app/{nen}/bo-cai')
def bo_cai_moi_nhat(nen: str, request: Request):
    """Link cố định của bộ cài đang phát (cài app lên máy mới): không phải sửa link mỗi lần phát bản."""
    co = doc_ban(request, nen)
    if not co:
        raise LoiApi(404, KHONG_CO, 'Máy chủ chưa phát hành bản app nào.')
    return RedirectResponse(str(request.url_for('tep_ban_app', nen=nen, ten=co[1].name)), status_code=307)
