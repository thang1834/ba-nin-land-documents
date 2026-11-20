"""Bản Google Sheet CỐ ĐỊNH của file Báo cáo ngày (BÁO CÁO CÔNG VIỆC) để lãnh đạo theo dõi (18/11/2026 — docs/may-chu-trung-tam.md mục 5t).

File báo cáo của địa bàn nằm trong cây tệp (bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx); kho tệp đưa nó lên Drive dưới tên = sha256 nên mỗi lần
sửa là một file mới, không có chỗ cố định để mở / chia sẻ. Ở đây máy chủ giữ MỘT Google Sheet mỗi địa bàn trên Drive tài khoản kho
(token TRUNG_TAM_KHO_DRIVE_TOKEN, phạm vi drive.file), thư mục `Bá Nin — báo cáo công việc`, tên `Báo cáo công việc — <xã>`: lần đầu tải
xlsx lên thành Sheet, các lần sau THAY NỘI DUNG chính Sheet đó (giữ ID → link và người được chia sẻ không đổi).

Không bảng mới: Sheet nhận ra bằng properties {banin_bao_cao_ngay: <id địa bàn>}, sha256 của bản xlsx đã đưa lên ở banin_sha256 (bản
trên Drive đã đúng thì không tải lại). Máy chủ chạy một tiến trình (workers=1) nên khóa + nhớ id trong tiến trình là đủ để hai lượt đồng
bộ cùng lúc không tạo hai Sheet. Người dùng xóa Sheet trên Drive → lượt sau tạo Sheet mới (link mới).

Sheet Sổ theo dõi theo thôn (20/11/2026 — trung_tam/so_theo_doi_sheet.py) đi cùng đường: dong_bo_chung, cùng thư mục, thuộc tính nhận ra
riêng (banin_so_theo_doi), chia sẻ bằng chính các hàm ở cuối file."""

import re
import threading
from pathlib import Path

TEN_THU_MUC = 'Bá Nin — báo cáo công việc'
KHOA_THU_MUC = 'banin_bao_cao'
KHOA_DIA_BAN = 'banin_bao_cao_ngay'
KHOA_SHA = 'banin_sha256'
MIME_SHEET = 'application/vnd.google-apps.spreadsheet'
MIME_THU_MUC = 'application/vnd.google-apps.folder'
MIME_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
EMAIL = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')

_khoa_chung = threading.Lock()
_khoa = {}                  # id địa bàn → Lock
_nho = {}                   # id địa bàn → (id Sheet, sha256 bản đã đưa lên)


def url(id_sheet):
    return f'https://docs.google.com/spreadsheets/d/{id_sheet}/edit'


def _khoa_cua(dia_ban_id):
    with _khoa_chung:
        return _khoa.setdefault(dia_ban_id, threading.Lock())


def quen():
    """Bỏ mọi id đã nhớ (test)."""
    _nho.clear()


def _thu_muc(dr):
    q = (f"name = '{TEN_THU_MUC}' and mimeType = '{MIME_THU_MUC}' and trashed = false"
         f" and properties has {{ key='{KHOA_THU_MUC}' and value='1' }}")
    co = dr.files_list(q, fields='id', order_by='createdTime')
    if co:
        return co[0]['id']
    return dr.tao({'name': TEN_THU_MUC, 'mimeType': MIME_THU_MUC, 'properties': {KHOA_THU_MUC: '1'}}, fields='id')['id']


def _tim(dr, dia_ban_id, khoa=KHOA_DIA_BAN):
    """(id Sheet, sha256 đã đưa) của địa bàn trên Drive, hoặc None. Có hai (tạo đồng thời từ hai tiến trình) → lấy cái tạo trước.
    khoa: thuộc tính nhận ra loại Sheet (Báo cáo ngày, Sổ theo dõi theo thôn — trung_tam/so_theo_doi_sheet.py)."""
    q = f"properties has {{ key='{khoa}' and value='{int(dia_ban_id)}' }} and trashed = false"
    co = dr.files_list(q, fields='id,properties', order_by='createdTime')
    return (co[0]['id'], (co[0].get('properties') or {}).get(KHOA_SHA)) if co else None


def _la_khong_co(e):
    return getattr(e, 'status', None) == 404


def dong_bo_chung(dr, nho, khoa, dia_ban_id, ten, dau, noi_dung):
    """Sheet loại `khoa` của địa bàn mang đúng bản `dau` (chuỗi nhận ra bản: sha256 file, dấu của dữ liệu…) → id Sheet. Đã đúng thì không
    gọi noi_dung() (→ bytes xlsx), không tải lên. nho: {id địa bàn: (id Sheet, dấu)} của loại đó (nhớ trong tiến trình); ten: tên Sheet
    khi phải tạo mới."""
    with _khoa_cua((khoa, dia_ban_id)):
        co = nho.get(dia_ban_id) or _tim(dr, dia_ban_id, khoa)
        if co and co[1] == dau:
            nho[dia_ban_id] = co
            return co[0]
        nd = noi_dung()
        f = None
        if co:
            try:
                f = dr.tai_len(nd, {'properties': {KHOA_SHA: dau}}, file_id=co[0], mime=MIME_XLSX, fields='id')
            except Exception as e:
                if not _la_khong_co(e):            # Sheet đã bị xóa hẳn trên Drive → tạo lại
                    raise
        if f is None:
            f = dr.tai_len(nd, {'name': ten, 'mimeType': MIME_SHEET, 'parents': [_thu_muc(dr)],
                                'properties': {khoa: str(int(dia_ban_id)), KHOA_SHA: dau}}, mime=MIME_XLSX, fields='id')
        nho[dia_ban_id] = (f['id'], dau)
        return f['id']


def dong_bo(dr, kho, dia_ban_id, ten_xa, sha256):
    """Sheet Báo cáo ngày của địa bàn mang đúng nội dung xlsx `sha256` (tệp trong kho tệp) → id Sheet. Đã đúng thì không gọi tải lên."""
    return dong_bo_chung(dr, _nho, KHOA_DIA_BAN, dia_ban_id, f'Báo cáo công việc — {ten_xa}', sha256,
                         lambda: Path(kho.mo(sha256)).read_bytes())


# ------------------------------------------------------------------------------------------------------------ chia sẻ
def nguoi_xem(dr, id_sheet):
    """[{email, vai}] những người có quyền trên Sheet (chủ — tài khoản kho — trước), bỏ quyền không theo Gmail."""
    ds = [{'email': p['emailAddress'].lower(), 'vai': p.get('role', '')} for p in dr.quyen_liet_ke(id_sheet)
          if p.get('type') == 'user' and p.get('emailAddress')]
    return sorted(ds, key=lambda x: (x['vai'] != 'owner', x['email']))


def them_nguoi_xem(dr, id_sheet, email, gui_thu):
    """Cho `email` quyền xem Sheet → True; đã có quyền (bất kỳ vai nào) → False, không đổi gì. gui_thu: Google gửi thư báo kèm link."""
    email = email.strip().lower()
    if any(p['email'] == email for p in nguoi_xem(dr, id_sheet)):
        return False
    dr.quyen_tao(id_sheet, {'type': 'user', 'role': 'reader', 'emailAddress': email}, gui_thu=gui_thu)
    return True


def bo_nguoi_xem(dr, id_sheet, email):
    """Bỏ quyền của `email` → True; không có / là chủ → False."""
    email = email.strip().lower()
    for p in dr.quyen_liet_ke(id_sheet):
        if (p.get('emailAddress') or '').lower() == email and p.get('role') != 'owner':
            dr.quyen_bo(id_sheet, p['id'])
            return True
    return False
