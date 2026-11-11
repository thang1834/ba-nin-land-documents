"""Vỏ ứng dụng — bốn hộp thoại của thanh bên và nhắc "Đọc bản đồ xong" (01-vo-ung-dung.md mục 3.3–3.5, 4, 12 và "Bổ sung sau soát").

Thêm địa bàn: POST /api/dia-ban/kiem-ten (kiểm từng lần gõ — câu chữ do máy chủ sinh), /tao (máy), /tao-tren-kho (quản trị), /yeu-cau
(thành viên). Mã xã, Danh sách đã làm, Danh sách thôn / TDP: lệnh ghi qua cổng ngữ cảnh (nc_ghi) — hộp mở cho địa bàn X, tab khác đổi
sang Y, bấm Lưu → 409, file của Y không đổi (B1, D.5 — chặt hơn Streamlit có chủ ý). Đang chạy việc → 423 (Q6, D.61, D.66).
dia_ban.json (mã xã + đã làm) và thon.json: khóa theo file ở máy chủ (D.11) và từ chối ghi khi file đang có mà hỏng (B7 — config đọc
file hỏng thành rỗng rồi ghi đè). Chế độ kho: ba file này vẫn là file TRÊN MÁY (R10).
"""

import re
import unicodedata
import zipfile
from datetime import datetime, timedelta

import config
import da_lam
from core import kho_ui, paths, thong_bao
from core.tien_trinh import gio_may
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from api import dinh_danh
from api.dich_vu import DichVu, dich_vu
from api.loi import DU_LIEU_SAI, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

router = APIRouter(prefix='/api', tags=['vo'])

KY_TU_TEN = ' .,-()'
KHONG = '— không —'
CAU_TEN_SAI = 'Tên tỉnh / phường chỉ gồm chữ, số, dấu cách và . , - ( )'
KHONG_DU_QUYEN = 'khong_du_quyen'
CHI_CHE_DO_MAY = 'chi_che_do_may'


# ---------------------------------------------------------------- Thêm địa bàn
class TenDiaBan(BaseModel):
    tinh: str = ''
    phuong: str = ''
    ma_xa: str = ''


class TaoTrenKho(TenDiaBan):
    chia_se: str = ''


def ten_go(s):
    """Tên tỉnh / phường gõ → (tên NFC gọn dấu cách, hợp lệ?): chỉ chữ (có dấu), số và ' . , - ( )' (ui/app.py _ten_go — tên thành
    tên thư mục trên Drive và nằm trong yêu cầu gửi quản trị)."""
    s = ' '.join(unicodedata.normalize('NFC', s or '').split())
    return s, all(c.isalnum() or c in KY_TU_TEN for c in s)


def _ds_hien(dv):
    """Danh sách địa bàn đang hiện ở thanh bên (+ địa bàn đang làm nếu thiếu) — 'đã có' so với danh sách này (01 mục 4.1)."""
    ds, _ = dv.ngu_canh.ds_dia_ban()
    return ([config.DIA_BAN] if config.DIA_BAN and config.DIA_BAN not in ds else []) + ds


def kiem_ten(than, dv, dung_ma_xa=True):
    """→ dict: tinh, phuong (đã gọn), loi [câu], ma, du, da_co. dung_ma_xa=False: nhánh thành viên không dùng ô mã xã (B10a)."""
    tinh, ok_tinh = ten_go(than.tinh)
    phuong, ok_phuong = ten_go(than.phuong)
    ma_xa = (than.ma_xa or '').strip()
    loi = []
    if not (ok_tinh and ok_phuong):
        loi.append(CAU_TEN_SAI)
    loi_ma = config.loi_ma_xa(ma_xa) if ma_xa and dung_ma_xa else ''
    if loi_ma:
        loi.append(loi_ma)
    ct, cp = config.chuan_hoa_ten(tinh), config.chuan_hoa_ten(phuong)
    if ct in config._TEN_KHONG_DIA_BAN:                       # chuan/…, templates/… trùng thư mục hệ thống (B10f)
        loi.append(f'Tên tỉnh "{tinh}" trùng thư mục hệ thống của chương trình — đặt tên khác.')
    for goc, c in ((tinh, ct), (phuong, cp)):                 # nul, con, com1…: Windows không tạo được thư mục (WinError 3)
        if c and c.split('.')[0].upper() in dinh_danh._TEN_WINDOWS:
            loi.append(f'Tên "{goc}" trùng tên thiết bị của Windows — đặt tên khác.')
    du = not loi and bool(ct and cp)
    ma = f'{ct}/{cp}'
    return {'tinh': tinh, 'phuong': phuong, 'ma_xa': ma_xa, 'loi': loi, 'ma': ma, 'du': du, 'da_co': du and ma in _ds_hien(dv)}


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
    return not config.BAN_PHAT_HANH and dv.kho.la_quan_tri()


@router.post('/dia-ban/kiem-ten')
def kiem(than: TenDiaBan, dv: DichVu = Depends(dich_vu)):
    """Kiểm tên đang gõ trong hộp Thêm địa bàn (không ghi gì): lỗi, mã, đã có, nhánh (may / kho_quan_tri / kho_thanh_vien) + câu."""
    tren = dv.kho.tren_kho()
    if not tren:
        k = kiem_ten(than, dv)
        cau = ''
        if k['du']:
            cau = (f'Đã có `data/{k["ma"]}/` — chuyển sang địa bàn này; tên vừa gõ sẽ hiện ở ô Địa bàn.' if k['da_co'] else
                   f'Thư mục sẽ tạo: `data/{k["ma"]}/` — chép thư mục phiên Bước 4 vào `data/{k["ma"]}/dot/`.' if config.CHI_RA_SOAT else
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
                             'yêu cầu, quản trị thấy ở trang Quản trị kho.',
            'yeu_cau_dang_cho': (f'Đã gửi yêu cầu tạo "{cho.get("dia_ban")}" lúc {gio_may(cho.get("luc"))} — đang chờ quản trị. Làm xong '
                                 'thì địa bàn hiện trong ô Địa bàn sau tối đa 1 phút.') if cho else '',
            'chu_thich': (f'Sẽ gửi quản trị yêu cầu tạo "{k["tinh"]}/{k["phuong"]}" và chia sẻ cho Gmail {email}.'
                          if k['du'] and not k['da_co'] and not cho else '')}


@router.post('/dia-ban/tao')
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
            moi = config.tao_dia_ban(k['tinh'], k['phuong'], root=dv.root, ma_xa=k['ma_xa'])
        except OSError as e:
            raise LoiApi(500, 'loi_chuong_trinh', f'Không tạo được thư mục địa bàn: {thong_bao.cau_loi(e)}') from None
        dv.cau_hinh.dat_dia_ban(moi)
        return {**dv.ngu_canh.hien_tai(), 'ghi_de': [c.replace(' sẽ đổi thành ', ' → đã đổi thành ') for c in doi]}


@router.post('/dia-ban/tao-tren-kho')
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
            moi = kho_ui.tao_dia_ban(f'{k["tinh"]}/{k["phuong"]}', [e for e in re.split(r'[\s,;]+', than.chia_se or '') if e])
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


@router.post('/dia-ban/yeu-cau')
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
        ten, email = f'{k["tinh"]}/{k["phuong"]}', dv.kho.email()
        try:
            kho_ui.gui_yeu_cau_dia_ban(ten)
        except (KhoLoi, ValueError) as e:
            raise LoiApi(502, 'loi_kho', f'Không gửi được yêu cầu ({thong_bao.cau_loi(e)}) — nhắn quản trị tên địa bàn "{ten}" và Gmail '
                         f'{email}.') from None
        return {'cau': f'Đã gửi quản trị yêu cầu tạo "{ten}" cho Gmail {email}. Quản trị tạo và chia sẻ xong thì địa bàn hiện trong ô '
                       'Địa bàn sau tối đa 1 phút.'}


# ---------------------------------------------------------------- dòng phụ + Mã xã + Danh sách đã làm (dia_ban.json)
def _khoa_dia_ban_json(dv, nc):
    return dv.khoa.giu(f'dia_ban_json:{dv.root}:{nc.dia_ban}', 'Đang lưu khai báo địa bàn ở tab khác — chờ xong rồi làm lại.', cho=5)


@router.get('/dia-ban/khai-bao')
def khai_bao(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Dòng phụ dưới ô Phường / xã: "Mã xã: {mã | chưa khai} · Đã làm: {tên file | chưa khai}" (mã dự phòng DIA_CHI_2_CAP — D.99)."""
    ma = config.doc_ma_xa(nc.dd['DIA_BAN_PATH'], nc.dia_ban)
    kb = da_lam.doc_khai_bao(nc.dd['DIA_BAN_PATH'])
    return {'ma_xa': ma, 'da_lam': kb.get('file') if kb else '',
            'dong': (f'Mã xã: {ma}' if ma else 'Mã xã: chưa khai') + ' · ' + (f'Đã làm: {kb["file"]}' if kb else 'Đã làm: chưa khai')}


class MaXa(BaseModel):
    ma_xa: str


@router.put('/dia-ban/ma-xa')
def luu_ma_xa(than: MaXa, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    dv.viec.can_ranh()
    ma = (than.ma_xa or '').strip()
    loi = config.loi_ma_xa(ma)
    if loi:
        raise LoiApi(422, DU_LIEU_SAI, loi, truong='ma_xa')
    f = nc.dd['DIA_BAN_PATH']
    with _khoa_dia_ban_json(dv, nc):
        dv.cau_hinh.doc_json(f, {})                               # hỏng → 422, không ghi đè mất "da_lam"
        config.luu_ma_xa(ma, f)
    return {'ma_xa': ma}


def _ds_excel(nc):
    d = nc.dd['INPUT_EXCEL']
    return sorted(p.name for p in d.glob('*.xls*') if p.is_file()) if d and d.exists() else []


@router.get('/dia-ban/da-lam')
def da_lam_doc(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Hộp Đã làm: file *.xls* trong dau_vao/excel/ TRÊN MÁY (kể cả chế độ kho), khai báo đang có, sheet mặc định. File đang khai mà
    không còn trong thư mục → cảnh báo rõ (A2 — Streamlit âm thầm về "— không —", bấm Lưu là bỏ khai báo)."""
    kb = da_lam.doc_khai_bao(nc.dd['DIA_BAN_PATH']) or None
    tep = _ds_excel(nc)
    file_chon = kb.get('file') if kb and kb.get('file') in tep else ''
    canh_bao = ''
    if kb and kb.get('file') and not file_chon:
        canh_bao = (f'File đang khai "{kb["file"]}" không còn trong dau_vao/excel/ — chọn lại file; Lưu với "{KHONG}" là bỏ khai báo.')
    return {'khai_bao': kb, 'tep': tep, 'file_chon': file_chon, 'sheet': (kb or {}).get('sheet') or da_lam.SHEET_MAC_DINH,
            'sheet_mac_dinh': da_lam.SHEET_MAC_DINH, 'canh_bao': canh_bao}


class DaLam(BaseModel):
    file: str | None = None
    sheet: str = ''


def _doc_thu(nc, file, sheet):
    f = dinh_danh.trong_danh_sach(dinh_danh.ten_an_toan(file, 'file'), _ds_excel(nc), 'file')
    try:
        dl = da_lam.doc_file(nc.dd['INPUT_EXCEL'] / f, sheet)
    except (da_lam.DaLamLoi, ValueError, KeyError, OSError, zipfile.BadZipFile) as e:
        raise LoiApi(422, DU_LIEU_SAI, thong_bao.cau_loi(e) if not isinstance(e, zipfile.BadZipFile) else
                     'file Excel hỏng hoặc không phải file Excel (.xlsx) — mở thử bằng Excel; hỏng thì xóa / thay file', truong='file') from None
    return f, dl


@router.post('/dia-ban/da-lam/doc-thu')
def da_lam_doc_thu(than: DaLam, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Đọc thử file đã chọn (lần đầu ~10 giây qua LibreOffice; ghi file đệm data/_he_thong/da_lam/ — B9a, nên là POST)."""
    sheet = (than.sheet or '').strip() or da_lam.SHEET_MAC_DINH
    _, dl = _doc_thu(nc, than.file or '', sheet)
    return {'so_ma': len(dl), 'so_thua': len(dl.to_thua), 'so_dong': dl.so_dong,
            'cau': f'Đọc được {len(dl)} mã GCN và {len(dl.to_thua)} thửa (tờ/thửa bản đồ địa chính) trong {dl.so_dong} dòng.'}


@router.put('/dia-ban/da-lam')
def da_lam_luu(than: DaLam, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Lưu khai báo: file None / '' = bỏ khóa "da_lam" (giữ "ma_xa"); file đã chọn phải đọc được (D.18)."""
    dv.viec.can_ranh()
    sheet = (than.sheet or '').strip() or da_lam.SHEET_MAC_DINH
    file = None
    if than.file:
        file, _ = _doc_thu(nc, than.file, sheet)
    f = nc.dd['DIA_BAN_PATH']
    with _khoa_dia_ban_json(dv, nc):
        dv.cau_hinh.doc_json(f, {})
        da_lam.luu_khai_bao(file, sheet, f)
    return {'khai_bao': da_lam.doc_khai_bao(f) or None}


# ---------------------------------------------------------------- Danh sách thôn / TDP (thon.json)
class DongThon(BaseModel):
    ten: str = ''
    to_ban_do: list[str] = []


class BangThon(BaseModel):
    dong: list[DongThon] = []
    them: list[str] = []


@router.get('/thon/bang')
def thon_bang(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Bảng của hộp Danh sách thôn / TDP: dòng (tên, tờ, số hồ sơ), lựa chọn cột Tờ (mọi tờ đã đọc + tờ đã khai), gợi ý."""
    dv.cau_hinh.doc_json(nc.dd['THON_PATH'], {})                  # hỏng → 422 (không mở ra bảng rỗng để Lưu đè — B7)
    goc = paths.list_thon()
    to_thon = config.doc_to_thon(nc.dd['THON_PATH']) if nc.dd['THON_PATH'].exists() else {}
    to_chon = paths.sap_xep_to(set(paths.list_to_dia_ban()) | {t for ds in to_thon.values() for t in ds})
    return {'dong': [{'ten': t, 'to_ban_do': list(to_thon.get(t, [])), 'so_ho_so': paths.so_ho_so_thon(t)} for t in goc],
            'to_chon': to_chon, 'goi_y': paths.goi_y_thon()}


def kiem_thon(than, goi_y):
    """→ (tên, {tên: [tờ]}, lỗi [câu], trùng [tên], cảnh báo [câu]) theo đúng câu của ui/app.py _hop_sua_thon (01 mục 4.2)."""
    ten, to_moi, loi_to = [], {}, []
    for d in than.dong:
        if not (d.ten or '').strip():
            continue
        t = config.ten_don_vi(d.ten)
        ten.append(t)
        try:
            to_moi[t] = config.doc_day_to(list(d.to_ban_do))
        except ValueError as e:
            loi_to.append(f'"{t}" — Tờ bản đồ: {e}')
    for x in than.them:
        ten.append(dinh_danh.trong_danh_sach(x, goi_y, 'them'))
    loi = [f'"{t}": {e}' for t in ten if (e := config.loi_don_vi(t))] + loi_to
    con = {config.chuan_tdp(t) for t in ten}
    trung = list(dict.fromkeys([t for i, t in enumerate(ten) if config.chuan_tdp(t) in {config.chuan_tdp(x) for x in ten[:i]}]))
    canh_bao = (['Trùng tên (chỉ giữ một): ' + ', '.join(trung)] if trung else [])
    for t in paths.list_thon():
        n = paths.so_ho_so_thon(t)
        if config.chuan_tdp(t) not in con and n:
            canh_bao.append(f'Bỏ / đổi tên "{t}": {n} hồ sơ trong `dau_vao/ho_so_quet/{t}/` và phiên OCR của thôn vẫn giữ nguyên, chỉ không '
                            'còn trong ô Thôn / TDP.')
    return ten, to_moi, loi, trung, canh_bao


@router.post('/thon/kiem')
def thon_kiem(than: BangThon, nc: NC = Depends(nc_doc())):
    _, _, loi, trung, canh_bao = kiem_thon(than, paths.goi_y_thon())
    return {'loi': loi, 'trung': trung, 'canh_bao': canh_bao}


@router.put('/thon/bang')
def thon_luu(than: BangThon, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Lưu thon.json (bỏ trùng, tạo sẵn dau_vao/ho_so_quet/<thôn>/; bỏ thôn KHÔNG xóa thư mục / phiên — D.12–D.16); lỗi → 422, không
    ghi gì. → danh sách thôn mới + ngữ cảnh (ô Thôn / TDP nạp lại)."""
    dv.viec.can_ranh()
    ten, to_moi, loi, _, _ = kiem_thon(than, paths.goi_y_thon())
    if loi:
        raise LoiApi(422, DU_LIEU_SAI, '; '.join(loi), truong='dong', loi_dong=loi)
    f = nc.dd['THON_PATH']
    with dv.khoa.giu(f'thon_json:{dv.root}:{nc.dia_ban}', 'Đang lưu danh sách thôn ở tab khác — chờ xong rồi làm lại.', cho=5):
        dv.cau_hinh.doc_json(f, {})
        try:
            ds = config.luu_thon(ten, thon_path=f, input_ho_so=nc.dd['INPUT_HO_SO'], to_ban_do=to_moi)
        except OSError as e:
            raise LoiApi(500, 'loi_chuong_trinh', f'Không ghi được danh sách thôn: {thong_bao.cau_loi(e)}') from None
    return {'thon': ds, 'ngu_canh': dv.ngu_canh.hien_tai()}


# ---------------------------------------------------------------- nhắc "Đọc bản đồ xong" ở trang khác (01 mục 3.5)
@router.get('/vo/doc-ban-do')
def doc_ban_do(dv: DichVu = Depends(dich_vu)):
    """Việc gần nhất là Đọc bản đồ, đã xong trong 30 phút → {'co', 'so_viec_xong', 'cau', 'muc'} (câu của ban_do.tom_tat_ket_qua).
    Trình duyệt tự nhớ "đã toast / đã xem" theo so_viec_xong (trạng thái theo tab)."""
    r = dv.viec.runner
    if (r.label != 'Đọc bản đồ' or dv.viec.dang_chay() or not r.ended_at
            or datetime.now() - r.ended_at > timedelta(minutes=30)):
        return {'co': False}
    from core import ban_do as BD
    cau, muc = BD.tom_tat_ket_qua(BD.ket_qua_doc(r.tail(5000)), r.returncode, kho=dv.kho.tren_kho())
    return {'co': True, 'so_viec_xong': r.finished_count(), 'cau': cau, 'muc': 'success' if muc == 'success' else 'warning'}
