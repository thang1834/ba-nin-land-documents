"""
Mục [0] Kho của Bước 0 (scripts/0_kiem_tra.py) và `kho_dang_nhap.py --trang-thai`: máy này đã đăng nhập đúng Gmail chưa, được
chia sẻ địa bàn nào, dung lượng (của mình và của kho), file mình tạo đã chuyển sở hữu về kho chưa, thư mục có bị chia sẻ công
khai không, đồng hồ máy, chỗ trống cho vùng tạm. Mục [3] trong bộ chạy kho: file/thư mục trùng tên trong cây hồ sơ quét (ban_trung).
Chỉ đọc siêu dữ liệu Drive, không đọc/ghi nội dung hồ sơ.
"""

import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
from kho import chia_se, dung_luong, so_huu, ten_may, xac_thuc
from kho.drive_rest import DriveRest
from kho.kho import Kho, NguoiLam
from kho.loi import KhoKhongCoQuyen, KhoLoi, KhoLoiHttp

OK, WARN, ERR = '✓', '⚠', '✗'
LECH_GIO_TOI_DA = timedelta(seconds=30)          # khóa thuê tính hạn theo giờ Drive
CHO_CHUYEN_TOI_DA = timedelta(hours=24)          # file của mình chưa về kho sau từng này → việc nền máy quản trị có vấn đề
VUNG_TAM_TRONG_TOI_THIEU = 10 * 1024 ** 3


def _mo_drive(vai='nguoi'):
    return DriveRest(xac_thuc.phien_http(vai))


def kiem_quyen_goc(dr, goc_id):
    """(Tài khoản kho) → (ký hiệu, câu): thư mục gốc kho có tồn tại, sửa được không."""
    if not goc_id:
        return WARN, 'Chưa có ID thư mục gốc kho (config.KHO_GOC_ID_MAC_DINH hoặc biến GTDD_KHO_GOC_ID)'
    try:
        f = dr.files_get(goc_id, fields='id,name,capabilities(canEdit)')
    except (KhoKhongCoQuyen, KhoLoiHttp):
        return ERR, f'Không mở được thư mục gốc kho {goc_id} (sai ID, hoặc đang đăng nhập nhầm tài khoản)'
    if (f.get('capabilities') or {}).get('canEdit'):
        return OK, f'Thư mục gốc kho "{f.get("name")}" sửa được'
    return WARN, f'Chỉ xem được thư mục gốc kho "{f.get("name")}"'


def kiem_dia_ban(kho, dia_ban=None):
    """(Người trong nhóm) → [(ký hiệu, câu)]: được chia sẻ địa bàn nào; địa bàn đang chọn có sửa được không."""
    ds = kho.liet_ke_dia_ban()
    if not ds:
        return [(ERR, 'Gmail này chưa được chia sẻ địa bàn nào trong kho — nhờ quản trị chạy: '
                      'python -X utf8 scripts/kho_chia_se.py --cap <tinh>/<phuong> <gmail>')]
    out = [(OK, f'Được chia sẻ {len(ds)} địa bàn: ' + ', '.join(t.duong_dan + ('' if t.sua_duoc else ' (chỉ xem)') for t in ds))]
    if dia_ban:
        t = {x.duong_dan: x for x in ds}.get(dia_ban)
        if t is None:
            out.append((ERR, f'Chưa được chia sẻ địa bàn đang chọn {dia_ban} — nhờ quản trị cấp quyền'))
        elif not t.sua_duoc:
            out.append((WARN, f'Chỉ có quyền xem địa bàn {dia_ban} — không chạy bước / rà soát được'))
    return out


def _vung_tam(report):
    goc = Path(os.environ.get(config.KHO_TAM_ENV) or config.KHO_TAM_MAC_DINH)
    if not str(goc).isascii():
        report(ERR, f'Vùng tạm {goc} có ký tự có dấu — MicroStation/Tesseract không mở được; đặt {config.KHO_TAM_ENV} đường dẫn không dấu')
        return
    o = goc.anchor or str(goc)
    try:
        trong = shutil.disk_usage(o).free
    except OSError:
        report(ERR, f'Không đọc được ổ {o} của vùng tạm {goc}')
        return
    du = trong >= VUNG_TAM_TRONG_TOI_THIEU
    report(OK if du else WARN, f'Vùng tạm {goc}: ổ {o} còn {dung_luong.gb(trong)}'
           + ('' if du else f' (nên ≥ {dung_luong.gb(VUNG_TAM_TRONG_TOI_THIEU)} cho một phiên OCR)'))


def kiem_kho(report, bat_buoc=False, dia_ban=None, bay_gio=None):
    """In các dòng ✓/⚠/✗ qua report(level, msg). bat_buoc=True (KHO_BACKEND=drive): chưa đăng nhập / lỗi kết nối là ✗ chặn."""
    nang = ERR if bat_buoc else WARN
    kho_email, goc = config.kho_email(), config.kho_goc_id()
    if not Path(config.KHO_CLIENT_FILE).is_file():
        report(nang, f'Thiếu {Path(config.KHO_CLIENT_FILE).name} trong .secrets/ — quản trị chép OAuth client "Desktop" vào máy này')
    elif xac_thuc.kiem_client():
        report(nang, xac_thuc.kiem_client())
    if not kho_email:
        report(nang, 'Chưa có Gmail tài khoản kho (config.KHO_EMAIL_MAC_DINH hoặc biến GTDD_KHO_EMAIL)')
    if not xac_thuc.co_token('nguoi'):
        report(nang, 'Máy này chưa đăng nhập Gmail của bạn — chạy: python -X utf8 scripts/kho_dang_nhap.py')
        _vung_tam(report)
        return
    try:
        dr = _mo_drive('nguoi')
        dl = dung_luong.doc(dr)
        if kho_email and dl.email.casefold() == kho_email.casefold():
            report(ERR, f'Đang đăng nhập tài khoản kho {dl.email} ở vai người làm — mỗi người dùng Gmail của mình '
                        '(kho_dang_nhap.py --dang-xuat rồi đăng nhập lại)')
        else:
            report(OK, f'Đang đăng nhập: {dl.email}')
        report(*dung_luong.danh_gia_ca_nhan(dl))
        kho = Kho(dr, goc, kho_email, NguoiLam(may=ten_may(), email=dl.email))
        for ky_hieu, cau in kiem_dia_ban(kho, dia_ban):
            report(ky_hieu, cau)
        lech = abs((bay_gio or datetime.now(timezone.utc)) - dr.gio_may_chu())
        report(OK if lech <= LECH_GIO_TOI_DA else WARN, f'Đồng hồ máy lệch giờ Drive {lech.total_seconds():.0f} giây'
               + ('' if lech <= LECH_GIO_TOI_DA else ' — chỉnh giờ Windows (khóa thuê tính hạn theo giờ Drive)'))
        _cho_chuyen(report, dr, bay_gio)
        _dung_luong_kho(report, kho, bay_gio)
        _cong_khai(report, kho)
    except KhoLoi as e:
        report(nang, f'Kho Drive: {e}')
    except ImportError as e:
        report(nang, f'Thiếu thư viện Google ({e.name}) — pip install -r requirements.txt')
    _vung_tam(report)


def ban_trung(report, thu_muc):
    """Mục [3] của Bước 0 trong bộ chạy kho, thu_muc là cây hồ sơ quét kéo về: ⚠ file/thư mục trùng tên trong cùng thư mục trên kho.
    Drive cho trùng tên (máy khác tạo đua; 29/10/2026 file Bước 0 dời vào <Mã>/ đúng lúc người khác kéo thả cả cây lên web), app chỉ
    đọc bản tạo sớm nhất (dinh_danh.chon_ban_chinh) — bản kia, cả file trong thư mục trùng tạo sau, bị bỏ qua mà không ai biết."""
    from kho import mo_kho_bang
    from kho.sap_xep import duong_dan_logic
    p = duong_dan_logic(thu_muc)
    if p is None:
        return
    try:
        kho, _ = mo_kho_bang()
        kho.liet_ke(p, de_quy=True)                   # ghi bản thừa vào kho.trung
    except KhoLoi as e:
        report(WARN, f'Không kiểm được file trùng tên trên kho: {e}')
        return
    trung = sorted({x[len(p) + 1:] if x.startswith(p + '/') else x for x, _ in kho.trung})
    if trung:
        report(WARN, f'{len(trung)} file/thư mục trùng tên trong cùng thư mục trên kho — app chỉ đọc bản tạo sớm nhất, bản kia (cả file '
                     'trong thư mục trùng tạo sau) bị bỏ qua; báo quản trị giữ bản đúng: ' + ', '.join(trung[:8])
               + (' …' if len(trung) > 8 else ''))


def _cho_chuyen(report, dr, bay_gio):
    """File app tạo (thuộc tính gk) mà mình vẫn sở hữu: chờ máy quản trị nhận; quá 24 giờ thì báo."""
    mine = so_huu.cua_toi_trong_kho(dr, fields='id,createdTime,properties')
    if not mine:
        report(OK, 'Không có file nào của bạn chờ chuyển sở hữu về kho')
        return
    moc = (bay_gio or datetime.now(timezone.utc)) - CHO_CHUYEN_TOI_DA
    cu = [f for f in mine if datetime.fromisoformat(f['createdTime'].replace('Z', '+00:00')) < moc]
    report(WARN if cu else OK, f'{len(mine)} file của bạn chờ kho nhận sở hữu'
           + (f', {len(cu)} file quá 24 giờ — báo quản trị kiểm việc nền kho_nhan_so_huu.py' if cu else ''))


def _dung_luong_kho(report, kho, bay_gio):
    try:
        dl_kho = dung_luong.doc_ban_ghi_kho(kho)
    except dung_luong.BanGhiHong as e:            # bản ghi lạ dạng: báo, mục [0] kiểm tiếp
        report(WARN, str(e))
        return
    if dl_kho is None:
        report(WARN, f'Chưa có số liệu dung lượng kho ({dung_luong.BAN_GHI_KHO}) — máy quản trị chưa chạy kho_nhan_so_huu.py '
                     'hoặc chưa chia sẻ thư mục _he_thong cho Gmail này')
        return
    report(*dung_luong.danh_gia_kho(dl_kho))
    if dung_luong.ban_ghi_cu(dl_kho, bay_gio):
        report(WARN, f'Máy quản trị không cập nhật từ {dl_kho.luc} — file mới chưa được nhận sở hữu')


def _cong_khai(report, kho):
    """Thư mục địa bàn sửa được (đọc được danh sách quyền) không được chia sẻ "bất kỳ ai có đường liên kết"."""
    cong_khai = []
    for t in kho.liet_ke_dia_ban():
        if t.sua_duoc and chia_se.quyen_cong_khai(kho.dr, t.id):
            cong_khai.append(t.duong_dan)
    if cong_khai:
        report(ERR, f'Đang chia sẻ "bất kỳ ai có đường liên kết": {", ".join(cong_khai)} — quản trị tắt ngay (dữ liệu CCCD/GCN)')
    else:
        report(OK, 'Không thư mục địa bàn nào chia sẻ công khai')
