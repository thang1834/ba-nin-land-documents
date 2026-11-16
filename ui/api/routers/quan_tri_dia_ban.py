"""Trang Quản trị địa bàn — mọi lệnh khai báo / tạo địa bàn (12/11/2026, người dùng: "trang này quản trị viên dùng, đóng gói cho user
không bao giờ gửi kèm"). Tên module = mã trang `quan_tri_dia_ban`: bản không có trang (bản phát hành, bản một trang) không gắn router
này (api/trang.module_duoc_gan) và gói không chép file này (dong_goi QUAN_TRI) — gọi thẳng /api/quan-tri-dia-ban/… ở đó là 404. Chọn địa
bàn / thôn đang làm (mọi bản) ở api/routers/ngu_canh.py.

Bảng Các địa bàn: GET /tong-quan (mỗi địa bàn kèm số thôn, hồ sơ, phiên, các khai báo đã có), POST /cat (cất địa bàn không làm nữa — đổi tên
thư mục sang data/_cu_/…, chỉ chế độ máy), PUT /xa (hộp Sửa của dòng xã: tên có dấu + mã xã của xã bất kỳ trên máy — 13/11/2026, thay
PUT /ten, /ma-xa của tab Thông tin đã bỏ; 14/11/2026 thêm cấp xã + các xã cũ của Địa chỉ 2 cấp — thay GET / PUT /dia-chi-2-cap). Danh sách đã làm khai ở ô "Tổng hợp thửa đã xử lý" của Bước 1 (api/routers/luong_excel.py PUT
/da-lam — có ở bản đóng gói). Khai báo của địa bàn đang làm (dia_ban.json): PUT /quy-doi-to (+ POST /quy-doi-to/thu tính thử — không
gửi bảng thì theo bảng đã lưu, khung Thử quy đổi tờ ở mục Tổng quan); thon.json: GET / PUT /thon (tên, tờ bản đồ, thôn cũ, tên thôn cũ
trong địa chỉ — ghi "thon_doi" của dia_ban.json), POST /thon/kiem — địa bàn đang làm, hoặc
xã gửi kèm `dia_ban` (13/11/2026: mục Thôn / TDP làm trên MỌI xã có thư mục trên máy; GET /thon-moi-xa gom bảng thôn của mọi xã); GET / PUT
/to (bảng tờ bản đồ nhìn từ phía tờ — gán tờ cho thôn, địa bàn đang làm). Tỉnh / thành phố (13/11/2026 — giao diện quản trị tách thành các
mục Tỉnh / thành phố · Xã / phường · Thôn / TDP · Tờ bản đồ): POST /tinh thêm tỉnh chưa có xã (data/<tỉnh>/tinh.json — QT.tao_tinh), PUT
/tinh tên có dấu + chữ cấp của tỉnh, ghi tinh.json và dia_ban.json của mọi xã của tỉnh; GET /tong-quan trả cả danh sách tỉnh.

Thêm địa bàn (hộp "Thêm xã / phường": tỉnh chọn trong danh sách → `tinh_ma`, gõ tên xã): POST /kiem-ten (kiểm từng lần gõ — câu chữ do máy
chủ sinh), /tao (máy), /tao-tren-kho (quản trị kho), /yeu-cau (thành viên kho). Sửa xã, Danh sách thôn / TDP, quy đổi tờ: lệnh ghi
qua cổng ngữ cảnh (nc_ghi) — mở cho địa bàn X, tab khác đổi sang Y, bấm Lưu → 409, file của Y không đổi (B1, D.5). Đang chạy việc → 423
(Q6, D.61, D.66). dia_ban.json và thon.json: khóa theo file ở máy chủ (D.11) và từ chối ghi khi file đang có mà hỏng (B7 — config đọc
file hỏng thành rỗng rồi ghi đè). Chế độ kho: các file này vẫn là file TRÊN MÁY (R10).
"""

import re
import unicodedata

import config
from core import kho_ui, paths, thong_bao
from core import quan_tri_dia_ban as QT
from core.tien_trinh import gio_may
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from api import dinh_danh
from api.quyen_quan_tri import can_quan_tri
from api.dich_vu import DichVu, dich_vu
from api.loi import DU_LIEU_SAI, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

# bản đóng gói: chỉ Gmail quản trị viên máy chủ trung tâm (api/quyen_quan_tri.py, 16/11/2026)
router = APIRouter(prefix='/api/quan-tri-dia-ban', tags=['quan_tri_dia_ban'], dependencies=[Depends(can_quan_tri)])

KY_TU_TEN = ' .,-()'
CAU_TEN_SAI = 'Tên tỉnh / phường chỉ gồm chữ, số, dấu cách và . , - ( )'
KHONG_DU_QUYEN = 'khong_du_quyen'
CHI_CHE_DO_MAY = 'chi_che_do_may'


# ---------------------------------------------------------------- Thêm địa bàn
class TenDiaBan(BaseModel):
    tinh: str = ''
    phuong: str = ''
    ma_xa: str = ''
    tinh_ma: str = ''          # mã thư mục của tỉnh đã có (hộp Thêm xã / phường chọn tỉnh trong danh sách); '' = gõ tên tỉnh như cũ


class TaoTrenKho(TenDiaBan):
    chia_se: str = ''


def ten_go(s):
    """Tên tỉnh / phường gõ → (tên NFC gọn dấu cách, hợp lệ?): chỉ chữ (có dấu), số và ' . , - ( )' (ui/app.py _ten_go — tên thành
    tên thư mục trên Drive và nằm trong yêu cầu gửi quản trị)."""
    s = ' '.join(unicodedata.normalize('NFC', s or '').split())
    return s, all(c.isalnum() or c in KY_TU_TEN for c in s)


def _ds_hien(dv):
    """Danh sách địa bàn đang hiện ở ô Địa bàn (+ địa bàn đang làm nếu thiếu) — 'đã có' so với danh sách này (01 mục 4.1)."""
    ds, _ = dv.ngu_canh.ds_dia_ban()
    return ([config.DIA_BAN] if config.DIA_BAN and config.DIA_BAN not in ds else []) + ds


def _ds_tren_may(dv):
    """Địa bàn đang hiện mà có thư mục trên máy (chế độ kho: địa bàn chưa kéo về máy không có file khai báo để đọc / ghi)."""
    return [d for d in _ds_hien(dv) if config.duong_dan(dv.root, d)['DIA_BAN_DIR'].is_dir()]


def _ma_tinh_co(dv):
    """Mã các tỉnh / thành phố đang có: tỉnh của các địa bàn đang hiện và tỉnh có bản ghi riêng (thêm ở mục Tỉnh / thành phố, chưa có xã)."""
    return {d.split('/')[0] for d in _ds_hien(dv)} | set(QT.ds_tinh_rieng(dv.root))


def _ten_tinh(dv, ma, ten=None):
    """Tên có dấu của tỉnh `ma`: bản ghi riêng (tinh.json) > tên tỉnh xã đầu tiên của tỉnh đang ghi > bảng tên chuẩn > mã thư mục."""
    rieng = QT.doc_tinh(dv.root, ma).get('ten')
    if rieng:
        return rieng
    xa = next((d for d in _ds_hien(dv) if d.split('/')[0] == ma), None)
    return config.ten_co_dau(xa, ten, root=dv.root)[0] if xa else config.TEN_TINH_CHUAN.get(ma, ma)


def kiem_ten(than, dv, dung_ma_xa=True):
    """→ dict: tinh, phuong (đã gọn), loi [câu], ma, du, da_co, ma_tinh. dung_ma_xa=False: nhánh thành viên không dùng ô mã xã (B10a).
    than.tinh_ma (hộp Thêm xã / phường chọn tỉnh trong danh sách — 13/11/2026): mã thư mục của tỉnh đã có, dùng thẳng làm mã (tên có dấu
    của tỉnh có thể đã sửa khác mã); 'tinh' là tên của tỉnh đó. Mã không có trong danh sách tỉnh → lỗi."""
    ma_tinh = (than.tinh_ma or '').strip()
    co_tinh = not ma_tinh or ma_tinh in _ma_tinh_co(dv)
    tinh, ok_tinh = ((_ten_tinh(dv, ma_tinh) if co_tinh else ''), True) if ma_tinh else ten_go(than.tinh)
    phuong, ok_phuong = ten_go(than.phuong)
    ma_xa = (than.ma_xa or '').strip()
    loi = [] if co_tinh else ['Chọn tỉnh / thành phố trong danh sách — tỉnh mới thêm ở mục Tỉnh / thành phố.']
    if not (ok_tinh and ok_phuong):
        loi.append(CAU_TEN_SAI)
    loi_ma = config.loi_ma_xa(ma_xa) if ma_xa and dung_ma_xa else ''
    if loi_ma:
        loi.append(loi_ma)
    ct, cp = (ma_tinh if ma_tinh else config.chuan_hoa_ten(tinh)), config.chuan_hoa_ten(phuong)
    if not ma_tinh and ct in config._TEN_KHONG_DIA_BAN:      # chuan/…, templates/… trùng thư mục hệ thống (B10f)
        loi.append(f'Tên tỉnh "{tinh}" trùng thư mục hệ thống của chương trình — đặt tên khác.')
    for goc, c in ([] if ma_tinh else [(tinh, ct)]) + [(phuong, cp)]:     # nul, con, com1…: Windows không tạo được thư mục (WinError 3)
        if c and c.split('.')[0].upper() in dinh_danh._TEN_WINDOWS:
            loi.append(f'Tên "{goc}" trùng tên thiết bị của Windows — đặt tên khác.')
    du = not loi and bool(ct and cp)
    ma = f'{ct}/{cp}'
    return {'tinh': tinh, 'phuong': phuong, 'ma_xa': ma_xa, 'loi': loi, 'ma': ma, 'du': du, 'da_co': du and ma in _ds_hien(dv),
            'ma_tinh': ma_tinh}


def _ten_kho(k):
    """'Tỉnh/Phường' gửi kho (thư mục trên Drive mang tên có dấu, mã suy từ tên): tỉnh chọn trong danh sách mà tên có dấu đã sửa khác mã
    thì gửi mã — kho nhận đúng tỉnh đang có, không sinh tỉnh mới."""
    tinh = k['tinh'] if not k['ma_tinh'] or config.chuan_hoa_ten(k['tinh']) == k['ma_tinh'] else k['ma_tinh']
    return f'{tinh}/{k["phuong"]}'


def ghi_de(k, dv):
    """Q8 (ke-hoach.md, 10-tong-hop.md): "Chuyển sang" một địa bàn đã có vẫn ghi tên có dấu / mã xã vừa gõ (như Streamlit) nhưng PHẢI
    BÁO RÕ giá trị cũ → mới — tên có dấu in trên đơn Word / báo cáo ngày, mã xã vào cột B BIEU 01 và mã CHUACOGIAY_ (01 B11).
    → [câu] (rỗng khi không đổi gì). Chỉ tính khi đã có địa bàn và chế độ máy (config.tao_dia_ban ghi như dưới)."""
    if not (k['du'] and k['da_co']):
        return []
    out = []
    cu = config.ten_co_dau(k['ma'], config.ten_dia_ban(dv.root))
    moi = (k['tinh'], k['phuong'])
    if moi != tuple(k['ma'].split('/')) and tuple(cu) != moi:              # tao_dia_ban chỉ nhớ tên khi khác dạng mã thư mục
        out.append(f'Tên có dấu đang nhớ "{" › ".join(cu)}" sẽ đổi thành "{" › ".join(moi)}" — tên này in trên đơn Word và báo cáo.')
    if k['ma_xa']:
        f = config.duong_dan(dv.root, k['ma'])['DIA_BAN_PATH']
        ma_cu = config.doc_ma_xa(f, k['ma'])
        if ma_cu != k['ma_xa']:
            out.append(f'Mã xã đang khai {ma_cu or "(chưa khai)"} sẽ đổi thành {k["ma_xa"]} — mã này vào cột B báo cáo BIEU 01 và mã hồ sơ '
                       'CHUACOGIAY_<mã xã>_<tờ>_<thửa>.')
    return out


def _can_du(k):
    if not k['du']:
        raise LoiApi(422, DU_LIEU_SAI, '; '.join(k['loi']) or 'Gõ tên tỉnh / thành phố và phường / xã.', truong='ten')


def _la_quan_tri(dv):
    return dv.kho.la_quan_tri()


@router.post('/kiem-ten')
def kiem(than: TenDiaBan, dv: DichVu = Depends(dich_vu)):
    """Kiểm tên đang gõ trong hộp Thêm địa bàn (không ghi gì): lỗi, mã, đã có, nhánh (may / kho_quan_tri / kho_thanh_vien) + câu."""
    tren = dv.kho.tren_kho()
    if not tren:
        k = kiem_ten(than, dv)
        cau = ''
        if k['du']:
            cau = (f'Đã có `data/{k["ma"]}/` — chuyển sang địa bàn này; tên vừa gõ sẽ hiện ở ô Địa bàn.' if k['da_co'] else
                   f'Thư mục sẽ tạo: `data/{k["ma"]}/dau_vao/` — nơi đặt Excel TDP, PDF quét, bản đồ .dgn.')
        return {**k, 'nhanh': 'may', 'chu_thich': cau, 'nut': 'Chuyển sang' if k['da_co'] else 'Tạo địa bàn', 'ghi_de': ghi_de(k, dv)}
    dv.kho.can_dang_nhap()
    quan_tri = _la_quan_tri(dv)
    k = kiem_ten(than, dv, dung_ma_xa=quan_tri)
    email = dv.kho.email()
    if quan_tri:
        return {**k, 'nhanh': 'kho_quan_tri', 'email': email,
                'chu_thich_dau': 'Máy quản trị: tạo ngay trên kho bằng tài khoản kho, rồi cấp cho các Gmail dưới đây quyền sửa địa bàn và '
                                 '`_he_thong`, xem `templates`, `chuan`.',
                'chu_thich': f'Sẽ tạo `{k["ma"]}` — tên trên Drive "{k["tinh"]}/{k["phuong"]}".' if k['du'] and not k['da_co'] else ''}
    cho = next((y for y in kho_ui.yeu_cau_dia_ban_cua_toi() if y.get('ma') == k['ma']), None) if k['du'] else None
    return {**k, 'nhanh': 'kho_thanh_vien', 'email': email,
            'chu_thich_dau': 'Chế độ kho: địa bàn mới do quản trị tạo trên kho rồi chia sẻ cho Gmail của bạn, app không tự tạo — bấm gửi '
                             'yêu cầu, quản trị thấy ở trang Quản trị (nhóm Kho Drive).',
            'yeu_cau_dang_cho': (f'Đã gửi yêu cầu tạo "{cho.get("dia_ban")}" lúc {gio_may(cho.get("luc"))} — đang chờ quản trị. Làm xong '
                                 'thì địa bàn hiện trong ô Địa bàn sau tối đa 1 phút.') if cho else '',
            'chu_thich': (f'Sẽ gửi quản trị yêu cầu tạo "{k["tinh"]}/{k["phuong"]}" và chia sẻ cho Gmail {email}.'
                          if k['du'] and not k['da_co'] and not cho else '')}


@router.post('/tao')
def tao(than: TenDiaBan, dv: DichVu = Depends(dich_vu)):
    """Chế độ máy: tạo data/<tinh>/<phuong>/dau_vao/ (hoặc chuyển sang địa bàn đã có, nhớ tên có dấu + mã xã vừa gõ — Q8: vẫn ghi
    như Streamlit nhưng báo rõ: phản hồi kèm 'ghi_de' [câu cũ → mới]) rồi đổi địa bàn → ngữ cảnh mới. Đây là lệnh đổi ngữ cảnh (như PUT /dia-ban/dang-chon), không so header cũ."""
    if dv.kho.tren_kho():
        raise LoiApi(409, CHI_CHE_DO_MAY, 'Chế độ kho: địa bàn mới tạo trên kho (máy quản trị) hoặc gửi yêu cầu cho quản trị.')
    with dv.khoa_nc.ghi():
        dv.viec.can_ranh()
        k = kiem_ten(than, dv)
        _can_du(k)
        doi = ghi_de(k, dv)
        try:
            moi = config.tao_dia_ban(k['tinh'], k['phuong'], root=dv.root, ma_xa=k['ma_xa'], ma_tinh=k['ma_tinh'] or None)
        except OSError as e:
            raise LoiApi(500, 'loi_chuong_trinh', f'Không tạo được thư mục địa bàn: {thong_bao.cau_loi(e)}') from None
        dv.cau_hinh.dat_dia_ban(moi)
        return {**dv.ngu_canh.hien_tai(), 'ghi_de': [c.replace(' sẽ đổi thành ', ' → đã đổi thành ') for c in doi]}


@router.post('/tao-tren-kho')
def tao_tren_kho(than: TaoTrenKho, dv: DichVu = Depends(dich_vu)):
    """(Máy quản trị, chế độ kho) tạo địa bàn trên kho bằng tài khoản kho + cấp trọn gói cho các Gmail (tách theo khoảng trắng , ;),
    rồi chuyển sang; nhớ tên có dấu trên máy (B10b) và mã xã (file trên máy). Gmail sai → 422, không tạo gì trên kho (D.24)."""
    from kho.loi import KhoLoi
    if not dv.kho.tren_kho():
        raise LoiApi(409, 'chi_che_do_kho', 'Máy này đang ở chế độ máy (không dùng kho Drive).')
    dv.kho.can_dang_nhap()
    dv.viec.can_ranh()
    with dv.khoa.giu('dia_ban:tao', 'Đang tạo địa bàn ở tab khác — chờ xong.'):
        if not _la_quan_tri(dv):
            raise LoiApi(403, KHONG_DU_QUYEN, 'Chỉ máy quản trị tạo được địa bàn trên kho — máy này gửi yêu cầu cho quản trị.')
        k = kiem_ten(than, dv)
        _can_du(k)
        if k['da_co']:
            raise LoiApi(422, DU_LIEU_SAI, 'Địa bàn này đã có trong ô Địa bàn — chọn ở đó.', truong='ten')
        dv.viec.can_ranh()                                    # kiểm lại ngay trước khi ghi lên Drive
        try:
            moi = kho_ui.tao_dia_ban(_ten_kho(k), [e for e in re.split(r'[\s,;]+', than.chia_se or '') if e])
        except ValueError as e:
            raise LoiApi(422, DU_LIEU_SAI, thong_bao.cau_loi(e), truong='chia_se') from None
        except KhoLoi as e:
            raise LoiApi(502, 'loi_kho', thong_bao.cau_loi(e)) from None
        with dv.khoa_nc.ghi():
            dv.viec.can_ranh()
            dv.cau_hinh.dat_dia_ban(moi)
            config.luu_ten_dia_ban(moi, k['tinh'], k['phuong'], root=dv.root)
            if k['ma_xa']:
                config.luu_ma_xa(k['ma_xa'], config.can_dia_ban()['DIA_BAN_PATH'])
            return dv.ngu_canh.hien_tai()


@router.post('/yeu-cau')
def yeu_cau(than: TenDiaBan, dv: DichVu = Depends(dich_vu)):
    """(Thành viên, chế độ kho) gửi quản trị yêu cầu tạo địa bàn — không tạo gì trên máy; đã có yêu cầu cùng mã đang chờ thì không gửi
    thêm (D.23, kể cả bấm hai lần liền: khóa theo tên)."""
    from kho.loi import KhoLoi
    if not dv.kho.tren_kho():
        raise LoiApi(409, 'chi_che_do_kho', 'Máy này đang ở chế độ máy (không dùng kho Drive).')
    dv.kho.can_dang_nhap()
    dv.viec.can_ranh()
    with dv.khoa.giu('dia_ban:yeu_cau', 'Đang gửi yêu cầu ở tab khác — chờ xong.'):
        k = kiem_ten(than, dv, dung_ma_xa=False)
        _can_du(k)
        if k['da_co']:
            raise LoiApi(422, DU_LIEU_SAI, 'Địa bàn này đã có trong ô Địa bàn — chọn ở đó.', truong='ten')
        ten, email = _ten_kho(k), dv.kho.email()
        try:
            kho_ui.gui_yeu_cau_dia_ban(ten)
        except (KhoLoi, ValueError) as e:
            raise LoiApi(502, 'loi_kho', f'Không gửi được yêu cầu ({thong_bao.cau_loi(e)}) — nhắn quản trị tên địa bàn "{ten}" và Gmail '
                         f'{email}.') from None
        return {'cau': f'Đã gửi quản trị yêu cầu tạo "{ten}" cho Gmail {email}. Quản trị tạo và chia sẻ xong thì địa bàn hiện trong ô '
                       'Địa bàn sau tối đa 1 phút.'}


# ---------------------------------------------------------------- hộp Sửa của dòng xã: tên có dấu + mã xã (dia_ban.json)
def _khoa_dia_ban_json(dv, nc):
    return _khoa_json_cua(dv, nc.dia_ban)


def _khoa_json_cua(dv, dia_ban):
    return dv.khoa.giu(f'dia_ban_json:{dv.root}:{dia_ban}', 'Đang lưu khai báo địa bàn ở tab khác — chờ xong rồi làm lại.', cho=5)


class SuaXa(BaseModel):
    dia_ban: str = ''
    ten: str = ''              # tên xã / phường có dấu
    ma_xa: str = ''            # 5 chữ số; trống = không đổi
    cap_xa: str = ''           # Xã / Phường / Đặc khu (Địa chỉ 2 cấp); trống = giữ cấp đang khai
    xa_cu: list[str] | None = None   # các xã cũ đã sáp nhập vào; None = giữ như đang khai


def _dia_chi_xa(dv, db, f, ten, tinh, than):
    """Địa chỉ 2 cấp ghi kèm hộp Sửa xã (14/11/2026, người dùng: "phần xã cũ cho vào xã") → cấu hình để ghi, hoặc None khi xã chưa khai và
    hộp không chọn cấp (không có gì để ghi). Tên xã mới = tên trong hộp kèm chữ cấp; tỉnh mới = tên chuẩn của tỉnh kèm cấp của tỉnh (tinh.json
    > cấp đang khai của xã > cấp tỉnh theo xã khác cùng tỉnh); thôn cũ → thôn mới giữ nguyên (khai ở mục Thôn / TDP). Thiếu cấp → 422."""
    c = config.dia_chi_2_cap(db, f) or {}
    cap = (than.cap_xa or '').strip()
    if cap and cap not in config.CAP_XA:
        raise LoiApi(422, DU_LIEU_SAI, f'Cấp xã phải là một trong: {", ".join(config.CAP_XA)}', truong='cap_xa')
    cap = cap or config._cap_dau(c.get('xa_moi'), config.CAP_XA)
    xa_cu = c.get('xa_cu') or [] if than.xa_cu is None else than.xa_cu
    if not cap:
        if xa_cu:
            raise LoiApi(422, DU_LIEU_SAI, 'Chọn cấp xã (Xã / Phường / Đặc khu) trước khi khai các xã cũ.', truong='cap_xa')
        return None
    cap_tinh = (QT.doc_tinh(dv.root, db.split('/')[0]).get('cap') or config._cap_dau(c.get('tinh_moi'), config.CAP_TINH)
                or config.cap_tinh(db))
    if not cap_tinh:
        raise LoiApi(422, DU_LIEU_SAI, 'Tỉnh / thành phố của xã chưa có cấp — chọn cấp ở mục Tỉnh / thành phố (nút Sửa) trước.', truong='cap_xa')
    xa = ten if config._cap_dau(ten, config.CAP_XA) == cap else f'{cap} {ten}'      # tên gõ kèm chữ cấp ("Phường P") thì không lặp
    return {'xa_moi': xa, 'tinh_moi': f'{cap_tinh} {tinh}', 'xa_cu': xa_cu, 'thon_doi': c.get('thon_doi') or {}}


@router.put('/xa')
def sua_xa(than: SuaXa, nc: NC = Depends(nc_ghi(can_dia_ban=False)), dv: DichVu = Depends(dich_vu)):
    """Hộp Sửa của dòng xã ở mục Xã / phường (13/11/2026, người dùng bỏ khung Tên hiển thị và khung Mã xã của tab Thông tin: "khi edit
    thông tin xã thì điền mã luôn"): tên có dấu của xã + mã xã (5 chữ số — config.loi_ma_xa; trống = giữ mã đang có) của địa bàn `dia_ban`
    bất kỳ có thư mục trên máy — không cần là địa bàn đang làm. Ghi dia_ban.json của xã đó: "ten" (tên tỉnh theo bản ghi riêng tinh.json, không có thì như đang hiện — sửa ở mục
    Tỉnh / thành phố) và "ma_xa"; từ 14/11/2026 cả "dia_chi_2_cap" (cấp xã + các xã cũ — _dia_chi_xa; khối Địa chỉ 2 cấp dưới bảng xã đã
    bỏ). Kiểm hết rồi mới ghi: tên sai / trống, mã sai, xã lạ → 422 không ghi gì; dia_ban.json hỏng → 422; đang
    chạy việc → 423; tab đang mở ngữ cảnh cũ → 409. → ngữ cảnh mới (sửa địa bàn đang làm thì ô Địa bàn, tiêu đề tab đổi theo)."""
    dv.viec.can_ranh()
    db = dinh_danh.dia_ban(than.dia_ban, _ds_tren_may(dv))
    ten, ok = ten_go(than.ten)
    if not ok:
        raise LoiApi(422, DU_LIEU_SAI, CAU_TEN_SAI, truong='ten')
    if not ten:
        raise LoiApi(422, DU_LIEU_SAI, 'Gõ tên xã / phường.', truong='ten')
    ma = (than.ma_xa or '').strip()
    loi = config.loi_ma_xa(ma) if ma else ''
    if loi:
        raise LoiApi(422, DU_LIEU_SAI, loi, truong='ma_xa')
    f = config.duong_dan(dv.root, db)['DIA_BAN_PATH']
    with _khoa_json_cua(dv, db):
        dv.cau_hinh.doc_json(f, {})                               # hỏng → 422, không ghi đè mất "da_lam" / bảng quy đổi
        try:
            tinh = QT.doc_tinh(dv.root, db.split('/')[0]).get('ten') or config.ten_co_dau(db, root=dv.root)[0]   # tên chuẩn của tỉnh
            dc = _dia_chi_xa(dv, db, f, ten, tinh, than)              # kiểm cấp trước khi ghi gì
            if dc is not None:
                config.chuan_dia_chi_2_cap(dc)
            config.luu_ten(tinh, ten, f)
            if ma:
                config.luu_ma_xa(ma, f)
            if dc is not None:
                config.luu_dia_chi_2_cap(dc, f)
        except ValueError as e:
            raise LoiApi(422, DU_LIEU_SAI, thong_bao.cau_loi(e), truong='ten') from None
    return dv.ngu_canh.hien_tai()


# ---------------------------------------------------------------- Danh sách thôn / TDP (thon.json)
class ThonCu(BaseModel):
    ten: str = ''
    to: list[str] = []


class DongThon(BaseModel):
    ten: str = ''
    to_ban_do: list[str] = []
    thon_cu: list[ThonCu] | None = None      # thôn cũ gộp vào thôn + tờ theo số của xã cũ; None = không gửi → giữ phần đang có trong file
    ten_cu: list[str] | None = None          # tên thôn cũ trong địa chỉ → thôn này ("thon_doi" của Địa chỉ 2 cấp); None = không gửi → giữ


class BangThon(BaseModel):
    dong: list[DongThon] = []
    them: list[str] = []
    dia_ban: str = ''          # xã của bảng (mục Thôn / TDP làm trên mọi xã — 13/11/2026); '' = địa bàn đang làm


def _dich_thon(dv, dia_ban):
    """Địa bàn của lệnh thôn → (mã, bộ đường dẫn). Gửi kèm `dia_ban`: xã đó, phải có thư mục trên máy (lạ → 422) — mục Thôn / TDP của trang
    Quản trị làm trên mọi xã không cần đổi địa bàn đang làm; không gửi: địa bàn đang làm, qua đủ cổng như trước (chưa chọn → 409,
    chế độ kho chưa được chia sẻ → 403)."""
    if not (dia_ban or '').strip():
        dv.ngu_canh.kiem_cong()
        return config.DIA_BAN, config.can_dia_ban()
    db = dinh_danh.dia_ban(dia_ban, _ds_tren_may(dv))
    return db, (config.can_dia_ban() if db == config.DIA_BAN else config.duong_dan(dv.root, db))


def _nguon_thon(db, dd):
    """(thôn trong thon.json, tờ đã đọc bản đồ, gợi ý tên thôn, hàm đếm hồ sơ của một thôn) của địa bàn db. Địa bàn đang làm: core.paths như
    trước (chế độ kho: tờ và phiên Bước 1 trên kho); xã khác: file trên máy (QT)."""
    if db == config.DIA_BAN:
        return paths.list_thon(), paths.list_to_dia_ban(), paths.goi_y_thon(), paths.so_ho_so_thon
    ds = config.doc_thon(dd['THON_PATH'])
    return ds, QT.to_da_doc(dd), QT.goi_y_thon(dd, db, ds), lambda t: QT.so_ho_so_thon(dd, t)


def _cap_doi(dc):
    """Các cặp (thôn cũ, thôn mới) của "thon_doi" trong Địa chỉ 2 cấp (thôn cũ tách về nhiều thôn mới → mỗi thôn mới một cặp)."""
    return [(k, m) for k, v in (dc.get('thon_doi') or {}).items() for m in ([v] if isinstance(v, str) else v)]


def _thon_doi_moi(than, goc, dc):
    """"thon_doi" mới theo bảng thôn đang gửi (14/11/2026, người dùng: "phần thôn cũ cho vào thôn" — ô Tên thôn cũ trong địa chỉ của hộp
    Sửa thôn): mỗi dòng gửi 'ten_cu' thì các thôn cũ đó → thôn của dòng (đổi tên thôn thì đi theo tên mới, bỏ thôn thì bỏ theo); cặp trỏ
    vào thôn không có trong danh sách thôn đang có (goc — không hiện được trên bảng) giữ nguyên. → (thon_doi mới | None khi không dòng nào
    gửi 'ten_cu' hoặc không đổi gì, lỗi [câu]). Xã chưa khai Địa chỉ 2 cấp mà có tên cũ → lỗi (chưa có xã / tỉnh mới để ghi)."""
    if not any(d.ten_cu is not None for d in than.dong):
        return None, []
    co = {config.chuan_tdp(t) for t in goc}
    cap = [(k, m) for k, m in _cap_doi(dc) if config.chuan_tdp(m) not in co]
    for d in than.dong:
        t = config.ten_don_vi(d.ten or '')
        if t:
            cap += [(config.ten_don_vi(k), t) for k in d.ten_cu or [] if config.ten_don_vi(k)]
    khoa = lambda ds: {(config.chuan_tdp(k), config.chuan_tdp(m)) for k, m in ds}      # noqa: E731
    if khoa(cap) == khoa(_cap_doi(dc)):
        return None, []
    if not dc:
        return None, ['Tên thôn cũ trong địa chỉ: xã chưa khai Địa chỉ 2 cấp — chọn Cấp xã trong hộp Sửa ở mục Xã / phường trước.']
    doi = {}
    for k, m in cap:
        doi.setdefault(k, []).append(m)
    return doi, []


def _bang_thon(dv, db, dd):
    """Bảng thôn của địa bàn db: dòng (tên, tờ, thôn cũ gộp vào, số hồ sơ), lựa chọn cột Tờ (mọi tờ đã đọc + tờ đã khai), gợi ý, ghi chú về
    tờ. thon.json hỏng → 422 (không mở ra bảng rỗng để Lưu đè — B7)."""
    f = dd['THON_PATH']
    dv.cau_hinh.doc_json(f, {})
    goc, to_doc, goi_y, so_ho_so = _nguon_thon(db, dd)
    to_thon = config.doc_to_thon(f) if f.exists() else {}
    cu = config.doc_thon_cu(f) if f.exists() else {}
    dc = config.dia_chi_2_cap(db, dd['DIA_BAN_PATH']) or {}
    doi = _cap_doi(dc)
    return {'dong': [{'ten': t, 'to_ban_do': list(to_thon.get(t, [])), 'so_ho_so': so_ho_so(t),
                      'thon_cu': [{'ten': c, 'to': list(ds)} for c, ds in cu.get(t, {}).items()],
                      'ten_cu': [k for k, m in doi if config.chuan_tdp(m) == config.chuan_tdp(t)]} for t in goc],
            'co_dia_chi': bool(dc),
            'to_chon': paths.sap_xep_to(set(to_doc) | {t for ds in to_thon.values() for t in ds}), 'goi_y': goi_y,
            'ghi_chu': QT.ghi_chu_to(to_thon, to_doc)}


@router.get('/thon')
def thon_bang(dia_ban: str = '', nc: NC = Depends(nc_doc(can_dia_ban=False)), dv: DichVu = Depends(dich_vu)):
    """Bảng thôn của địa bàn đang làm, hoặc của xã `dia_ban` (_dich_thon)."""
    return _bang_thon(dv, *_dich_thon(dv, dia_ban))


@router.get('/thon-moi-xa')
def thon_moi_xa(nc: NC = Depends(nc_doc(can_dia_ban=False)), dv: DichVu = Depends(dich_vu)):
    """Mục Thôn / TDP (13/11/2026, người dùng: trang quản trị chung cho mọi địa bàn → "Thôn mọi xã, chọn xã khi thêm"): bảng thôn của MỌI
    xã có thư mục trên máy, mỗi xã kèm mã, tên / cấp xã, tên tỉnh và bảng như GET /thon. thon.json của một xã hỏng → 'loi' của xã đó, xã
    khác vẫn hiện."""
    ten = config.ten_dia_ban(dv.root)
    out = []
    for db in _ds_tren_may(dv):
        tinh, xa = config.ten_co_dau(db, ten, root=dv.root)
        x = {'ma': db, 'ten_xa': xa, 'cap_xa': config.cap_xa(db), 'ten_tinh': tinh, 'loi': ''}
        try:
            x.update(_bang_thon(dv, db, config.can_dia_ban() if db == config.DIA_BAN else config.duong_dan(dv.root, db)))
        except LoiApi as e:
            x.update({'dong': [], 'to_chon': [], 'goi_y': [], 'ghi_chu': [], 'loi': e.loi})
        out.append(x)
    return {'xa': out}


def kiem_thon(than, goi_y, ds_thon, so_ho_so):
    """→ (tên, {tên: [tờ]}, lỗi [câu], trùng [tên], cảnh báo [câu], thôn cũ {tên: {thôn cũ: [tờ]}} | None) theo đúng câu của ui/app.py
    _hop_sua_thon (01 mục 4.2). Thôn cũ None khi không dòng nào gửi 'thon_cu' (giữ phần đang có trong thon.json). ds_thon, so_ho_so:
    thôn đang có và hàm đếm hồ sơ của địa bàn của bảng (_nguon_thon) — cảnh báo bỏ / đổi tên thôn đã có hồ sơ."""
    ten, to_moi, loi_to, cu_moi = [], {}, [], {}
    co_cu = any(d.thon_cu is not None for d in than.dong)
    for d in than.dong:
        if not (d.ten or '').strip():
            continue
        t = config.ten_don_vi(d.ten)
        ten.append(t)
        try:
            to_moi[t] = config.doc_day_to(list(d.to_ban_do))
        except ValueError as e:
            loi_to.append(f'"{t}" — Tờ bản đồ: {e}')
        for c in d.thon_cu or []:
            tc = config.ten_don_vi(c.ten)
            if not tc:
                if c.to:
                    loi_to.append(f'"{t}" — Thôn cũ: có tờ mà chưa có tên thôn cũ')
                continue
            try:
                cu_moi.setdefault(t, {})[tc] = config.doc_day_to(list(c.to))
            except ValueError as e:
                loi_to.append(f'"{t}" — Thôn cũ "{tc}": {e}')
    for x in than.them:
        ten.append(dinh_danh.trong_danh_sach(x, goi_y, 'them'))
    loi = [f'"{t}": {e}' for t in ten if (e := config.loi_don_vi(t))] + loi_to
    con = {config.chuan_tdp(t) for t in ten}
    trung = list(dict.fromkeys([t for i, t in enumerate(ten) if config.chuan_tdp(t) in {config.chuan_tdp(x) for x in ten[:i]}]))
    canh_bao = (['Trùng tên (chỉ giữ một): ' + ', '.join(trung)] if trung else [])
    for t in ds_thon:
        n = so_ho_so(t)
        if config.chuan_tdp(t) not in con and n:
            canh_bao.append(f'Bỏ / đổi tên "{t}": {n} hồ sơ trong `dau_vao/ho_so_quet/{t}/` và phiên OCR của thôn vẫn giữ nguyên, chỉ không '
                            'còn trong ô Thôn / TDP.')
    return ten, to_moi, loi, trung, canh_bao, (cu_moi if co_cu else None)


@router.post('/thon/kiem')
def thon_kiem(than: BangThon, nc: NC = Depends(nc_doc(can_dia_ban=False)), dv: DichVu = Depends(dich_vu)):
    """Kiểm bảng đang sửa của địa bàn đang làm / xã `dia_ban` (không ghi): lỗi (khóa Lưu), trùng, cảnh báo, và ghi chú về tờ theo bảng
    đang gõ (tờ gán cho nhiều thôn, tờ đã đọc chưa gán thôn nào — không chặn Lưu)."""
    db, dd = _dich_thon(dv, than.dia_ban)
    goc, to_doc, goi_y, so_ho_so = _nguon_thon(db, dd)
    _, to_moi, loi, trung, canh_bao, _ = kiem_thon(than, goi_y, goc, so_ho_so)
    loi += _thon_doi_moi(than, goc, config.dia_chi_2_cap(db, dd['DIA_BAN_PATH']) or {})[1]
    return {'loi': loi, 'trung': trung, 'canh_bao': canh_bao, 'ghi_chu': QT.ghi_chu_to(to_moi, to_doc)}


@router.put('/thon')
def thon_luu(than: BangThon, nc: NC = Depends(nc_ghi(can_dia_ban=False)), dv: DichVu = Depends(dich_vu)):
    """Lưu thon.json của địa bàn đang làm / xã `dia_ban` (bỏ trùng, tạo sẵn dau_vao/ho_so_quet/<thôn>/; bỏ thôn KHÔNG xóa thư mục / phiên
    — D.12–D.16) và, khi các dòng gửi 'ten_cu', "thon_doi" của Địa chỉ 2 cấp trong dia_ban.json (_thon_doi_moi); lỗi → 422, không ghi
    gì. → danh sách thôn mới, địa bàn đã ghi + ngữ cảnh (ô Thôn / TDP nạp lại khi đó là địa bàn
    đang làm)."""
    dv.viec.can_ranh()
    db, dd = _dich_thon(dv, than.dia_ban)
    goc, _, goi_y, so_ho_so = _nguon_thon(db, dd)
    ten, to_moi, loi, _, _, cu_moi = kiem_thon(than, goi_y, goc, so_ho_so)
    dc = config.dia_chi_2_cap(db, dd['DIA_BAN_PATH']) or {}
    doi, loi_doi = _thon_doi_moi(than, goc, dc)
    loi += loi_doi
    moi_dc = None if doi is None else {**{k: dc[k] for k in ('xa_moi', 'tinh_moi', 'xa_cu') if k in dc}, 'thon_doi': doi}
    if moi_dc is not None:
        dv.cau_hinh.doc_json(dd['DIA_BAN_PATH'], {})              # dia_ban.json hỏng → 422 trước khi ghi gì
        try:
            config.chuan_dia_chi_2_cap(moi_dc)
        except ValueError as e:
            loi.append(f'Tên thôn cũ trong địa chỉ: {thong_bao.cau_loi(e)}')
    if loi:
        raise LoiApi(422, DU_LIEU_SAI, '; '.join(loi), truong='dong', loi_dong=loi)
    f = dd['THON_PATH']
    with dv.khoa.giu(f'thon_json:{dv.root}:{db}', 'Đang lưu danh sách thôn ở tab khác — chờ xong rồi làm lại.', cho=5):
        dv.cau_hinh.doc_json(f, {})
        try:
            ds = config.luu_thon(ten, thon_path=f, input_ho_so=dd['INPUT_HO_SO'], to_ban_do=to_moi, thon_cu=cu_moi)
        except OSError as e:
            raise LoiApi(500, 'loi_chuong_trinh', f'Không ghi được danh sách thôn: {thong_bao.cau_loi(e)}') from None
    if moi_dc is not None:
        with _khoa_json_cua(dv, db):
            try:
                config.luu_dia_chi_2_cap(moi_dc, dd['DIA_BAN_PATH'])
            except (ValueError, OSError) as e:
                raise LoiApi(422, DU_LIEU_SAI, f'Đã lưu danh sách thôn, chưa lưu được tên thôn cũ trong địa chỉ: {thong_bao.cau_loi(e)}') from None
    return {'thon': ds, 'dia_ban': db, 'ngu_canh': dv.ngu_canh.hien_tai()}


# ---------------------------------------------------------------- mục Tờ bản đồ: bảng nhìn từ phía tờ (thon.json "to_ban_do")
class DongTo(BaseModel):
    to: str = ''
    thon: list[str] = []


class BangTo(BaseModel):
    dong: list[DongTo] = []


def _bang_to(nc):
    f = nc.dd['THON_PATH']
    bo = paths.bo_ban_do()['bo']
    return {'dong': QT.bang_to(config.doc_to_thon(f) if f.exists() else {}, {b['ten']: paths.list_ban_do(m) for m, b in bo.items()},
                               config.quy_doi_to(nc.dia_ban, nc.dd['DIA_BAN_PATH'])),
            'thon': paths.list_thon()}


@router.get('/to')
def to_bang(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Bảng tờ bản đồ của địa bàn đang làm: mỗi tờ (đã đọc bản đồ hoặc đã gán cho thôn) kèm thôn có tờ, bộ bản đồ đã đọc tờ, tờ
    ghi trên GCN cũ theo bảng quy đổi (QT.bang_to) + danh sách thôn để chọn."""
    dv.cau_hinh.doc_json(nc.dd['THON_PATH'], {})                  # hỏng → 422 (không mở ra bảng rỗng để Lưu đè)
    return _bang_to(nc)


@router.put('/to')
def to_luu(than: BangTo, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Lưu bảng tờ: ghi lại "to_ban_do" của MỌI thôn trong thon.json theo bảng gửi lên (tờ không có trong bảng / không chọn thôn nào →
    không còn gán cho thôn nào); danh sách thôn và thôn cũ giữ nguyên. Thôn lạ, số tờ sai → 422, không ghi gì. → bảng mới."""
    dv.viec.can_ranh()
    ds_thon = paths.list_thon()
    if not ds_thon:
        raise LoiApi(422, DU_LIEU_SAI, 'Địa bàn chưa có thôn nào — khai danh sách thôn ở mục Thôn / TDP rồi mới gán tờ.', truong='dong')
    moi, loi = QT.to_thon_tu_bang([(d.to, d.thon) for d in than.dong if (d.to or '').strip()], ds_thon)
    if loi:
        raise LoiApi(422, DU_LIEU_SAI, '; '.join(loi), truong='dong', loi_dong=loi)
    f = nc.dd['THON_PATH']
    with dv.khoa.giu(f'thon_json:{dv.root}:{nc.dia_ban}', 'Đang lưu danh sách thôn ở tab khác — chờ xong rồi làm lại.', cho=5):
        dv.cau_hinh.doc_json(f, {})
        try:
            config.luu_thon(ds_thon, thon_path=f, input_ho_so=nc.dd['INPUT_HO_SO'], to_ban_do=moi)
        except OSError as e:
            raise LoiApi(500, 'loi_chuong_trinh', f'Không ghi được bảng tờ: {thong_bao.cau_loi(e)}') from None
    return _bang_to(nc)


# ---------------------------------------------------------------- bảng Các địa bàn: số liệu + cất
@router.get('/tong-quan')
def tong_quan(dv: DichVu = Depends(dich_vu)):
    """Mọi địa bàn đang hiện ở ô Địa bàn, mỗi địa bàn kèm tên / cấp và số liệu trên máy (QT.so_lieu): số thôn, hồ sơ quét, phiên, mã xã,
    file đã làm, đã có bảng quy đổi tờ / địa chỉ 2 cấp. Chế độ kho: danh sách theo kho, số liệu vẫn đếm trên máy.
    'tinh': mọi tỉnh / thành phố — tỉnh của các địa bàn (theo thứ tự gặp) rồi tỉnh chỉ có bản ghi riêng (chưa có xã) — kèm tên (tinh.json >
    tên xã đầu tiên ghi), cấp (tinh.json > Địa chỉ 2 cấp của xã), 'rieng' = đã có tinh.json. Xã chưa khai Địa chỉ 2 cấp lấy cấp tỉnh trong
    tinh.json."""
    tren = dv.kho.tren_kho()
    if tren:
        dv.kho.can_dang_nhap()
    ds, loi = dv.ngu_canh.ds_dia_ban()
    ten = config.ten_dia_ban(dv.root)
    out = []
    for db in ([config.DIA_BAN] if config.DIA_BAN and config.DIA_BAN not in ds else []) + list(ds):
        tinh, xa = config.ten_co_dau(db, ten, root=dv.root)
        out.append({'ma': db, 'tinh': db.split('/')[0], 'ten_tinh': tinh, 'ten_xa': xa, 'cap_tinh': config.cap_tinh(db),
                    'cap_xa': config.cap_xa(db), **QT.so_lieu(dv.root, db)})
    rieng = {m: QT.doc_tinh(dv.root, m) for m in dict.fromkeys([*(x['tinh'] for x in out), *QT.ds_tinh_rieng(dv.root)])}
    ds_tinh = []
    for m, r in rieng.items():
        xa = [x for x in out if x['tinh'] == m]
        for x in xa:
            x['cap_tinh'] = x['cap_tinh'] or r.get('cap', '')
        ds_tinh.append({'ma': m, 'ten': r.get('ten') or (xa[0]['ten_tinh'] if xa else config.TEN_TINH_CHUAN.get(m, m)),
                        'cap': r.get('cap') or next((x['cap_tinh'] for x in xa if x['cap_tinh']), ''), 'rieng': bool(r)})
    return {'ds': out, 'tinh': ds_tinh, 'loi': loi or '', 'tren_kho': tren}


class Cat(BaseModel):
    dia_ban: str = ''


@router.post('/cat')
def cat(than: Cat, dv: DichVu = Depends(dich_vu)):
    """Cất địa bàn không làm nữa (chế độ máy): đổi tên thư mục sang data/_cu_/<tỉnh>/<xã>_<ngày giờ>/ — không xóa gì. Đang là địa bàn làm
    việc thì chuyển sang địa bàn còn lại đầu tiên (không còn → chưa chọn). → ngữ cảnh mới + 'cat_vao'. Đây là lệnh đổi ngữ cảnh, không so
    header cũ."""
    if dv.kho.tren_kho():
        raise LoiApi(409, CHI_CHE_DO_MAY, 'Chế độ kho: cất địa bàn chỉ làm ở chế độ máy — trên kho thì thu quyền của từng người ở mục Địa bàn & thành viên (nhóm Kho Drive).')
    with dv.khoa_nc.ghi():
        dv.viec.can_ranh()
        ds = config.liet_ke_dia_ban(dv.root)
        db = dinh_danh.dia_ban(than.dia_ban, ds)
        try:
            from core import so_nen
            so_nen.bo().chay_ngay_het()               # hẹn ghi sổ còn chờ của địa bàn: ghi nốt trước khi dời thư mục
            dich = QT.cat(dv.root, db)
        except OSError as e:
            raise LoiApi(409, 'khong_cat_duoc', 'Không cất được địa bàn — có file hay thư mục của địa bàn đang mở ở chương trình khác (Excel, '
                         f'Explorer…)? Đóng rồi làm lại. ({thong_bao.cau_loi(e)})') from None
        if db == config.DIA_BAN:
            con = [d for d in ds if d != db]
            if con:
                dv.cau_hinh.dat_dia_ban(con[0])
            else:
                config.luu_dia_ban('', dv.root)
                config.dat_dia_ban(None, root=dv.root, root_mau=dv.root_mau)
        return {**dv.ngu_canh.hien_tai(), 'cat_vao': dich.relative_to(dv.root).as_posix()}


# ---------------------------------------------------------------- mục Tỉnh / thành phố: thêm tỉnh; tên có dấu + chữ cấp cho mọi xã của tỉnh
class TinhMoi(BaseModel):
    ten: str = ''
    cap: str = ''


@router.post('/tinh')
def them_tinh(than: TinhMoi, dv: DichVu = Depends(dich_vu)):
    """Thêm tỉnh / thành phố chưa có xã (13/11/2026, người dùng: mục Tỉnh / thành phố "dùng để thêm tỉnh / thành phố"): thư mục data/<mã>/
    + tinh.json (tên có dấu, cấp Tỉnh / Thành phố — QT.tao_tinh); xã thêm sau ở mục Xã / phường, chọn tỉnh này. Chế độ kho cũng là bản
    ghi trên máy: trên kho, tỉnh có khi tạo xã đầu tiên của nó. Tên sai, cấp lạ, trùng tỉnh đã có → 422 không ghi gì; đang chạy việc →
    423. → {'ma', 'ten', 'cap'}."""
    with dv.khoa_nc.ghi():
        dv.viec.can_ranh()
        ten, ok = ten_go(than.ten)
        if not ok:
            raise LoiApi(422, DU_LIEU_SAI, CAU_TEN_SAI, truong='ten')
        if config.chuan_hoa_ten(ten).split('.')[0].upper() in dinh_danh._TEN_WINDOWS:
            raise LoiApi(422, DU_LIEU_SAI, f'Tên "{ten}" trùng tên thiết bị của Windows — đặt tên khác.', truong='ten')
        try:
            ma = QT.tao_tinh(dv.root, ten, (than.cap or '').strip(), _ma_tinh_co(dv))
        except ValueError as e:
            raise LoiApi(422, DU_LIEU_SAI, thong_bao.cau_loi(e), truong='ten') from None
        except OSError as e:
            raise LoiApi(500, 'loi_chuong_trinh', f'Không tạo được tỉnh / thành phố: {thong_bao.cau_loi(e)}') from None
        return {'ma': ma, **QT.doc_tinh(dv.root, ma)}


class Tinh(BaseModel):
    tinh: str = ''
    ten: str = ''
    cap: str = ''


@router.put('/tinh')
def luu_tinh(than: Tinh, dv: DichVu = Depends(dich_vu)):
    """Đặt tên có dấu và chữ cấp (Tỉnh / Thành phố; '' = giữ) của tỉnh `tinh` (mã thư mục, kể cả tỉnh chưa có xã): ghi bản ghi riêng
    tinh.json của tỉnh và mọi xã của tỉnh có thư mục trên máy (QT.doi_tinh — dia_ban.json của TỪNG xã, không chỉ địa bàn đang làm, nên giữ
    khóa ghi ngữ cảnh như /cat thay cho cổng nc_ghi; chữ cấp vào Địa chỉ 2 cấp của xã đã khai). Một dia_ban.json / tinh.json hỏng → 422,
    chưa ghi file nào. → ngữ cảnh mới + 'doi_ten' / 'doi_cap' (các xã đã ghi)."""
    with dv.khoa_nc.ghi():
        dv.viec.can_ranh()
        ds = _ds_tren_may(dv)
        tinh = dinh_danh.trong_danh_sach((than.tinh or '').strip(), sorted({d.split('/')[0] for d in ds} | set(QT.ds_tinh_rieng(dv.root))),
                                         'tinh', khoa=str)
        ten, ok = ten_go(than.ten)
        if not ok:
            raise LoiApi(422, DU_LIEU_SAI, CAU_TEN_SAI, truong='ten')
        cua = [d for d in ds if d.split('/')[0] == tinh]
        cap = (than.cap or '').strip()
        tep = {d: config.duong_dan(dv.root, d)['DIA_BAN_PATH'] for d in cua}
        for f in [*tep.values(), QT.tinh_path(dv.root, tinh)]:
            dv.cau_hinh.doc_json(f, {})
        try:
            kq = QT.doi_tinh(dv.root, cua, ten, cap)
            QT.luu_tinh(dv.root, tinh, config.ten_don_vi(ten), cap or QT.doc_tinh(dv.root, tinh).get('cap', ''))
        except ValueError as e:
            raise LoiApi(422, DU_LIEU_SAI, thong_bao.cau_loi(e), truong='ten') from None
        except OSError as e:
            raise LoiApi(500, 'loi_chuong_trinh', f'Không ghi được khai báo địa bàn: {thong_bao.cau_loi(e)}') from None
        return {**dv.ngu_canh.hien_tai(), **kq}


# ---------------------------------------------------------------- quy đổi tờ (dia_ban.json)
def _nguon(nc, khoa, bang_code):
    """Nguồn của một cấu hình: 'file' (khóa có trong dia_ban.json), 'code' (bảng trong config.py), '' (chưa có)."""
    if config._khoa_dia_ban(khoa, dict, nc.dia_ban, nc.dd['DIA_BAN_PATH']) is not None:
        return 'file'
    return 'code' if nc.dia_ban in bang_code else ''


def _quy_doi(nc):
    return {'bang': config.quy_doi_to(nc.dia_ban, nc.dd['DIA_BAN_PATH']) or {}, 'nguon': _nguon(nc, 'quy_doi_to', config.QUY_DOI_TO),
            'thon': paths.list_thon()}


@router.get('/quy-doi-to')
def quy_doi_to(nc: NC = Depends(nc_doc())):
    """Bảng quy đổi tờ GCN → tờ BĐĐC đang có hiệu lực của địa bàn + nguồn (file / code / chưa có) + danh sách thôn (thôn → xã cũ)."""
    return _quy_doi(nc)


class QuyDoiTo(BaseModel):
    bang: dict | None = None


@router.put('/quy-doi-to')
def luu_quy_doi_to(than: QuyDoiTo, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Lưu bảng vào dia_ban.json (config.luu_quy_doi_to); bang null = bỏ khóa trong file (về bảng trong code nếu có). Sai → 422."""
    dv.viec.can_ranh()
    f = nc.dd['DIA_BAN_PATH']
    with _khoa_dia_ban_json(dv, nc):
        dv.cau_hinh.doc_json(f, {})
        try:
            config.luu_quy_doi_to(than.bang, f)
        except ValueError as e:
            raise LoiApi(422, DU_LIEU_SAI, thong_bao.cau_loi(e), truong='bang') from None
    return _quy_doi(nc)


class ThuQuyDoi(BaseModel):
    bang: dict | None = None   # None = bảng ĐÃ LƯU của địa bàn đang làm (không khai thì bảng có sẵn) — như Bước 4
    to: str = ''
    xa_cu: str = ''


@router.post('/quy-doi-to/thu')
def thu_quy_doi_to(than: ThuQuyDoi, nc: NC = Depends(nc_doc())):
    """Tính thử bằng đúng hàm của Bước 4 (validate.to_thua_bddc): tờ ghi trên GCN + xã cũ → tờ BĐĐC hoặc lý do để trống. Không gửi `bang`
    (khung Thử quy đổi tờ ở mục Tổng quan — 13/11/2026, người dùng: "đưa sang phần tổng quan"): theo bảng đã lưu của địa bàn đang làm,
    địa bàn chưa khai thì bảng có sẵn trong chương trình; gửi `bang`: theo bảng đó (chưa lưu)."""
    from ocr import validate
    try:
        bang = None if than.bang is None else (config.chuan_quy_doi_to(than.bang) or None)
    except ValueError as e:
        raise LoiApi(422, DU_LIEU_SAI, thong_bao.cau_loi(e), truong='bang') from None
    to = (than.to or '').strip()
    if not to.isdigit():
        raise LoiApi(422, DU_LIEU_SAI, 'Gõ số tờ ghi trên GCN (chỉ chữ số).', truong='to')
    xa = config.ten_don_vi(than.xa_cu)
    v, _, ly_do = validate.to_thua_bddc(to, '', f'xã {xa}' if xa else '', bang or None)
    return {'to': v, 'ly_do': ly_do}

