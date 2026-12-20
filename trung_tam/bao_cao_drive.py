"""Bản Google Sheet CỐ ĐỊNH của file Báo cáo ngày (BÁO CÁO CÔNG VIỆC) để lãnh đạo theo dõi (18/11/2026 — docs/may-chu-trung-tam.md mục 5t).

File báo cáo của địa bàn nằm trong cây tệp (bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx); kho tệp đưa nó lên Drive dưới tên = sha256 nên mỗi lần
sửa là một file mới, không có chỗ cố định để mở / chia sẻ. Ở đây máy chủ giữ MỘT Google Sheet mỗi địa bàn trên Drive tài khoản kho
(token TRUNG_TAM_KHO_DRIVE_TOKEN, phạm vi drive.file), thư mục `Bá Nin — Dữ liệu/<xã>/0. Bảng theo dõi` (muc_luc_drive.thu_muc_bang), tên
`Báo cáo công việc — <xã>`: lần đầu tải xlsx lên thành Sheet, các lần sau THAY NỘI DUNG chính Sheet đó (giữ ID → link và người được chia
sẻ không đổi). Sheet tạo trước 22/11/2026 nằm ở thư mục `Bá Nin — báo cáo công việc`: lệnh muc-luc dời sang (giữ ID).

Sheet nhận ra bằng properties {banin_bao_cao_ngay: <id địa bàn>}, sha256 của bản xlsx đã đưa lên ở banin_sha256 (bản trên Drive đã đúng
thì không tải lại). Hai lượt đồng bộ cùng lúc, kể cả ở hai tiến trình máy chủ, đi lần lượt (khoa_chung 'sheet:…') và cùng nhớ id Sheet ở
bảng sheet_nho: Drive tìm theo thuộc tính có khi chưa thấy Sheet vừa tạo vài giây trước — chỉ dựa vào tìm thì lượt sau tạo Sheet thứ hai.
Bản nhớ quá NHO_GIAY thì tìm lại trên Drive. Người dùng xóa Sheet trên Drive → lượt sau tạo Sheet mới (link mới).

Sheet Sổ theo dõi theo thôn (20/11/2026 — trung_tam/so_theo_doi_sheet.py) đi cùng đường: dong_bo_chung, cùng thư mục, thuộc tính nhận ra
riêng (banin_so_theo_doi), chia sẻ bằng chính các hàm ở cuối file."""

import re
import threading
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from trung_tam import khoa_chung as KC
from trung_tam import mo_hinh as M
from trung_tam import muc_luc_drive as ML

KHOA_THU_MUC = 'banin_bao_cao'          # thuộc tính của thư mục `Bá Nin — báo cáo công việc` cũ (muc_luc_drive dời Sheet đi, thư mục để lại)
KHOA_DIA_BAN = 'banin_bao_cao_ngay'
KHOA_SHA = 'banin_sha256'
KHOA_THU_MUC_BANG = 'thu_muc_bang'      # dòng của bảng sheet_nho giữ id thư mục "0. Bảng theo dõi"; cũng là tên khóa chung lúc tạo nó
MIME_SHEET = 'application/vnd.google-apps.spreadsheet'
MIME_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
# Lượng từ chiếm hữu (possessive, Python 3.11+): không quay lui chồng chéo quanh dấu chấm miền — tránh ReDoS đa thức (CodeQL py/polynomial-redos)
EMAIL = re.compile(r'^[^@\s]++@[^@\s.]++(?:\.[^@\s.]++)++$')

_khoa_chung = threading.Lock()
_khoa = {}                  # (thuộc tính, id địa bàn) → Lock: cùng tiến trình chỉ một luồng mở kết nối chờ khóa chung
NHO_GIAY = 3600


def url(id_sheet):
    return f'https://docs.google.com/spreadsheets/d/{id_sheet}/edit'


def _khoa_cua(khoa):
    with _khoa_chung:
        return _khoa.setdefault(khoa, threading.Lock())


def _doc_nho(kn, khoa, dia_ban_id):
    r = kn.execute(select(M.SheetNho.id_sheet, M.SheetNho.dau).where(
        M.SheetNho.khoa == khoa, M.SheetNho.dia_ban_id == dia_ban_id,
        M.SheetNho.luc > func.clock_timestamp() - timedelta(seconds=NHO_GIAY))).first()
    return tuple(r) if r is not None else None


def _ghi_nho(kn, khoa, dia_ban_id, id_sheet, dau):
    gia_tri = {'id_sheet': id_sheet, 'dau': dau, 'luc': func.clock_timestamp()}
    kn.execute(pg_insert(M.SheetNho).values(khoa=khoa, dia_ban_id=dia_ban_id, **gia_tri)
               .on_conflict_do_update(index_elements=['khoa', 'dia_ban_id'], set_=gia_tri))


def _da_biet(kn, dr, khoa, dia_ban_id):
    """(id Sheet, dấu bản đã đưa lên) | None — kn: kết nối đang giữ khóa 'sheet' của nó."""
    co = _doc_nho(kn, khoa, dia_ban_id)
    if co is None and (co := _tim(dr, dia_ban_id, khoa)) is not None:
        _ghi_nho(kn, khoa, dia_ban_id, *co)
    return co


def co_sheet(engine, dr, khoa, dia_ban_id):
    """Địa bàn đã có Sheet loại `khoa` chưa."""
    with KC.giu(engine, 'sheet', khoa, dia_ban_id) as kn:
        return _da_biet(kn, dr, khoa, dia_ban_id) is not None


def _tim(dr, dia_ban_id, khoa=KHOA_DIA_BAN):
    """(id Sheet, sha256 đã đưa) của địa bàn trên Drive, hoặc None. Có hai (tạo đồng thời từ hai tiến trình) → lấy cái tạo trước.
    khoa: thuộc tính nhận ra loại Sheet (Báo cáo ngày, Sổ theo dõi theo thôn — trung_tam/so_theo_doi_sheet.py)."""
    q = f"properties has {{ key='{khoa}' and value='{int(dia_ban_id)}' }} and trashed = false"
    co = dr.files_list(q, fields='id,properties', order_by='createdTime')
    return (co[0]['id'], (co[0].get('properties') or {}).get(KHOA_SHA)) if co else None


def _la_khong_co(e):
    return getattr(e, 'status', None) == 404


def dong_bo_chung(engine, dr, khoa, dia_ban_id, ten_xa, ten, ban):
    """Sheet loại `khoa` của địa bàn mang đúng bản mới nhất → id Sheet. ban() → (dấu nhận ra bản: sha256 file, dấu của dữ liệu…, hàm ra
    bytes xlsx), gọi SAU khi tới lượt: lượt chờ lâu không đưa bản cũ đè bản mới. Dấu đã đúng thì không dựng, không tải lên. ten_xa, ten:
    thư mục xã và tên Sheet khi phải tạo mới."""
    with _khoa_cua((khoa, dia_ban_id)), KC.giu(engine, 'sheet', khoa, dia_ban_id) as kn:
        co = _da_biet(kn, dr, khoa, dia_ban_id)
        dau, noi_dung = ban()
        if co and co[1] == dau:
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
            KC.khoa_tren(kn, KHOA_THU_MUC_BANG)
            tm = _doc_nho(kn, KHOA_THU_MUC_BANG, dia_ban_id)
            if tm is None:
                tm = (ML.thu_muc_bang(dr, dia_ban_id, ten_xa), None)
                _ghi_nho(kn, KHOA_THU_MUC_BANG, dia_ban_id, *tm)
            f = dr.tai_len(nd, {'name': ten, 'mimeType': MIME_SHEET, 'parents': [tm[0]],
                                'properties': {khoa: str(int(dia_ban_id)), KHOA_SHA: dau}}, mime=MIME_XLSX, fields='id')
        _ghi_nho(kn, khoa, dia_ban_id, f['id'], dau)
        return f['id']


def dong_bo(engine, dr, kho, dia_ban_id, ten_xa, sha256):
    """Sheet Báo cáo ngày của địa bàn mang đúng nội dung file báo cáo hiện có (sha256(): tệp trong kho tệp) → id Sheet. Đã đúng thì không
    gọi tải lên."""
    def ban():
        s = sha256()
        return s, lambda: Path(kho.mo(s)).read_bytes()
    return dong_bo_chung(engine, dr, KHOA_DIA_BAN, dia_ban_id, ten_xa, f'Báo cáo công việc — {ten_xa}', ban)


# ------------------------------------------------------------------------------------------------------------ chia sẻ
def nguoi_xem(dr, id_sheet):
    """[{email, vai}] những người có quyền trên Sheet (chủ — tài khoản kho — trước), bỏ quyền không theo Gmail."""
    ds = [{'email': p['emailAddress'].lower(), 'vai': p.get('role', '')} for p in dr.quyen_liet_ke(id_sheet)
          if p.get('type') == 'user' and p.get('emailAddress')]
    return sorted(ds, key=lambda x: (x['vai'] != 'owner', x['email']))


def them_nguoi_xem(engine, dr, id_sheet, email, gui_thu):
    """Cho `email` quyền xem Sheet → True; đã có quyền (bất kỳ vai nào) → False, không đổi gì. gui_thu: Google gửi thư báo kèm link. Hai
    người bấm cùng lúc đi lần lượt (không gửi hai thư)."""
    email = email.strip().lower()
    with KC.giu(engine, 'chia_se', id_sheet):
        if any(p['email'] == email for p in nguoi_xem(dr, id_sheet)):
            return False
        dr.quyen_tao(id_sheet, {'type': 'user', 'role': 'reader', 'emailAddress': email}, gui_thu=gui_thu)
        return True


def bo_nguoi_xem(engine, dr, id_sheet, email):
    """Bỏ quyền của `email` → True; không có / là chủ → False. Quyền không mang email (`anyone` — ai có link, `domain`) không bao giờ
    khớp: email rỗng (`?email=`) từng bỏ nhầm quyền "bất kỳ ai có link" (28/11/2026)."""
    email = email.strip().lower()
    with KC.giu(engine, 'chia_se', id_sheet):
        for p in dr.quyen_liet_ke(id_sheet):
            e = (p.get('emailAddress') or '').lower()
            if e and e == email and p.get('role') != 'owner':
                dr.quyen_bo(id_sheet, p['id'])
                return True
        return False
