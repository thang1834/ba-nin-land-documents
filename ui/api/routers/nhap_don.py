"""Trang Nhập đơn đăng ký (04-tiep-nhan-nhap-don-doi-ten.md phần Nhập đơn + "Bổ sung sau soát"; trang Streamlit ui/views/12_nhap_don.py).
Phần thuần ui/core/don_dang_ky.py dùng lại nguyên (Bước 3 nạp theo tên module qua paths.load_script — chạy được ở bản đóng gói, ND-13).

- Xem trước / Word / PDF KHÔNG ghi gì (ND-01): chỉ đọc mẫu / danh mục / thon.json (+ ảnh của phiên đơn điện thoại) và trả HTML / file
  dựng trong bộ nhớ. Dùng được ở chế độ kho (thôn đọc thon.json trên máy như thanh bên) và khi đang có việc chạy (ND-14); cổng của vỏ
  vẫn chặn chế độ kho chưa đăng nhập / chưa chia sẻ, chưa chọn địa bàn (C-05, C-06) — nên config.can_dia_ban() không ném SystemExit (A7).
- Kính gửi, địa danh dòng ký theo địa bàn của NGỮ CẢNH, ngày làm đơn là hôm nay (PR #158: trang không có ô cho ba thứ này — lõi tự điền);
  nc_doc so header của tab, tab cũ → 409 ngu_canh_doi (SPA đặt lại địa chỉ thôn / loại đất và báo — Q9, ND-04).
- Xem trước / Word / PDF nhận cả form trong thân POST (không lên URL, không ghi nhật ký — C-04, B25); phản hồi /api/* đã no-store.
- Mẫu thiếu / hỏng (kể cả không phải zip — A8) / còn ô {{…}} → 422 mau_loi với câu "Không điền được mẫu đơn: …" (ND-12).
- PR #138: Mục đích sử dụng nhiều mã ghép '+' ("ODT+CLN", trình duyệt ghép, lõi chuẩn hóa), Sử dụng từ thời điểm theo năm (chữ) hoặc
  ngày tháng năm (thoi_diem_ngay ISO → date).
- 11/11/2026: POST /thua — tờ / thửa có trong danh sách phân loại Bước 1 (PHAN_LOAI_DAT.xlsx mọi TDP, như trang Bản đồ) → SPA hiện ✓
  xanh / ✗ đỏ cạnh ô (người dùng: "để tôi biết còn xử lý"). Chỉ đọc.

Ảnh CCCD + chữ ký của đơn (PR #158; /luu-ho-so 409 chi_che_do_may ở chế độ kho; phiên đơn + nạp ảnh /dien-thoai/phien,
/dien-thoai/anh dùng được cả chế độ kho — trang Nhập đơn với Nơi làm = Máy chủ trung tâm nạp ảnh điện thoại Bá Nin Quét gửi lên máy chủ
trung tâm vào đây, 16/11/2026; mã QR / tripod qua máy chủ tiếp nhận 8510 đã bỏ): mỗi lần mở trang SPA
giữ MỘT phiên đơn (scripts/may_chu/don.py — data/_he_thong/tiep_nhan/_don/<id>/, theo máy, không theo địa bàn) và đặt nó là đơn đang mở
của máy; ảnh vào phiên bằng chọn file (/dien-thoai/anh) hoặc cầu nối máy chủ trung tâm của SPA. SPA hỏi phiên mỗi 2 giây; thân xem trước / Word / PDF / Lưu mang don_id (+ don_rev) → máy chủ đọc ảnh của ĐÚNG phiên đó và chèn chữ ký + trang CCCD
(tao_don(chu_ky=, anh_cccd=)). Ảnh CCCD là dữ liệu cá nhân: không ghi log, chỉ nằm trong phiên đơn (phiên cũ hơn 24 giờ bị xóa khi có phiên mới — mở trang, Đơn mới — và khi máy chủ giao diện khởi
động: khoi_tao) và trong phản
hồi no-store. Lưu vào hồ sơ: "<Mã> - GCN.pdf" + "<Mã> - GT.pdf" vào dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ (thư mục Bước 4 chế độ OCR đơn
ĐKĐĐ đọc; không vào ho_so_quet/ — 11/11/2026) qua DD.luu_ho_so (thư mục tạm +
đổi tên một lần; trùng mã → 409 trung_ma, không đè) — chỗ duy nhất trang ghi vào dữ liệu địa bàn: nc_ghi, đang chạy việc → 423,
bấm lặp / hai tab → 423 dang_khoa.

Đơn đã lưu theo ngày (11/11/2026 — người dùng: "hiển thị theo ngày, thu thập được bao nhiêu" như trang Tiếp nhận; sửa, xóa, chụp lại CCCD):
mỗi lần Lưu vào hồ sơ ghi một bản ghi vào sổ data/<địa bàn>/nhap_don/<ngày>/<id>/ (core/so_don — form + ảnh chữ ký / thẻ của phiên đơn).
GET /da-luu (ngày + số đơn, đơn của ngày, tổng), /da-luu/tim; POST /da-luu/mo (nạp đơn vào form: phiên đơn mới chép sẵn ảnh đã lưu — chụp
lại CCCD / ký lại bằng điện thoại hay chọn file như đơn mới); POST /luu-ho-so kèm sua_id = lưu THAY đơn đó (kết quả cũ gỡ khỏi phiên
ddk_<thôn>: dòng rà soát Loại bỏ, JSON vào _cu_ — core/go_phien; thư mục hồ sơ cũ dời vào _cu_<giờ>/ của bản ghi; rồi lưu như đơn mới,
đổi được cả tờ / thửa / thôn, không đổi được mẫu đơn — 12/11/2026); POST /da-luu/xoa (gỡ khỏi phiên + dời thư mục hồ sơ, bản ghi thành da_xoa). Không xóa byte nào. Chỉ chế độ máy.
- 12/11/2026 — ký bù: POST /da-luu/ky-bu {id, don_id} chỉ THÊM chữ ký của phiên đơn (ký trên điện thoại, hoặc file ảnh chữ ký nạp qua
  /dien-thoai/anh loai chu_ky) vào đơn đã lưu chưa ký: dựng lại "<Mã> - GCN.pdf" từ dữ liệu đã lưu, giữ ngày lưu đơn, bản chưa ký vào
  _cu_ của bản ghi; dòng báo cáo không đổi (core/ky_bu).
- 12/11/2026: mỗi dòng /da-luu, /da-luu/tim kèm 'khop' / 'khong_khop' — số thửa của đơn có / không có trong danh sách phân loại Bước 1
  (cùng nguồn POST /thua; địa bàn chưa có Bước 1 → None). SPA: đơn nhiều thửa chỉ ghi "N thửa" + dòng "a khớp · b không khớp".
- 14/11/2026: GET /da-luu/in?ngay= — nút In cả ngày: mọi đơn của ngày, mỗi đơn GCN.pdf + GT.pdf đã lưu, ghép một PDF in hai mặt. Chỉ đọc.
- 18/11/2026: GET /da-luu/tep?id=&loai=don|cccd|word — menu chuột phải của từng đơn (Xem PDF đơn / CCCD, Xuất Word (.docx), Xuất PDF);
  nút Xuất file trên hàng nút đã bỏ. Chỉ đọc.
- 18/11/2026: cột Theo ngày có cả hồ sơ đơn của các phiên ddk_<thôn> (quét / OCR — core/don_phien_ddk: ngày tới rõ từ 17.11 → đúng
  ngày, còn lại mục "Trước 17.11"); chỉ xem: GET /ho-so-ddk/tep?phien=&ma=&loai=don|cccd|ca trả PDF (ca = đơn nối tiếp CCCD — khung bên phải khi bấm hồ
  sơ). In cả ngày chỉ in đơn đã lưu.
"""

from datetime import date
from urllib.parse import quote

import config
from core import don_dang_ky as DD
from core import don_phien_ddk as DP
from core import go_phien as GP
from core import ky_bu as KB
from core import nhap_don_form as F
from core import paths, ra_soat, so_don as SD, thong_bao
from core.nhap_don_form import Chu
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from api import dinh_danh
from api.dich_vu import DichVu, dich_vu
from api.loi import LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

router = APIRouter(prefix='/api/nhap-don', tags=['nhap-don'])
CAU_KHO = ('Lưu vào hồ sơ và đơn đã lưu chỉ dùng ở chế độ máy; chế độ kho Drive vẫn nhập, in và xuất đơn được.')
CAU_DON_DONG = 'Đơn điện thoại này đã đóng trên máy — tải lại trang (F5).'


class Don(F.DonForm):
    """Ô form (core/nhap_don_form.DonForm — mẫu, ô nhập, giấy đơn / thông báo) + phiên đơn điện thoại của tab."""
    don_id: str = Field('', max_length=40)      # phiên đơn điện thoại của tab ('' = không ảnh; chế độ kho bỏ qua)
    don_rev: int = 0                            # rev phiên lúc gửi — chỉ để thân đổi khi điện thoại gửi ảnh (SPA lấy lại bản xem trước)


class Kiem(Don):
    sua_id: str = Field('', max_length=40)       # đang sửa đơn đã lưu này (sổ core/so_don) — Lưu sẽ thay hồ sơ của nó ('' = đơn mới)


class Luu(Kiem):
    thon: str = Field('', max_length=120)
    bo_sung: bool = False                        # bổ sung CCCD vào hồ sơ đã lưu thiếu GT (11/11/2026) — không ghi lại đơn
    form: dict | None = None                     # trạng thái ô nhập của trình duyệt — giữ trong sổ để nạp lại khi sửa (tối đa FORM_TOI_DA)


class MotDon(BaseModel):
    id: str = Field(max_length=40)


class PhienDon(BaseModel):
    id: str = Field('', max_length=40)


TraThua = F.TraThua


def _sai(truong, cau):
    return LoiApi(422, 'du_lieu_sai', cau, truong=truong)


_sach = F.sach


def chuan_bi(than: Don):
    """core/nhap_don_form.chuan_bi → (mã mẫu, dict du_lieu đúng khóa tao_don nhận); ô sai → 422 du_lieu_sai."""
    try:
        return F.chuan_bi(than)
    except F.LoiForm as e:
        raise _sai(e.truong, str(e)) from None


def dien(mau, d):
    """tao_don → Document; mọi lỗi của mẫu (thiếu mẫu, không phải .docx, còn ô {{…}}, BadZipFile — A8, lỗi python-docx khác) → 422 mau_loi đúng câu của trang."""
    try:
        return DD.tao_don(mau, d)
    except Exception as e:  # noqa: BLE001 — mẫu do người dùng thay: mọi lỗi đọc / điền là "mẫu hỏng", không phải lỗi chương trình
        raise LoiApi(422, 'mau_loi', f'Không điền được mẫu đơn: {thong_bao.cau_loi(e)} — kiểm ba mẫu Word trong data/templates/word/ '
                     '(đúng tên như Bước 3, còn đủ ô {{…}}).') from None


@router.post('/thua')
def tra_thua(than: TraThua, nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Tờ / thửa đang gõ có trong danh sách phân loại Bước 1 của địa bàn không (11/11/2026, người dùng: ✓ xanh / ✗ đỏ cạnh ô để biết
    thửa còn phải xử lý)? Danh sách = PHAN_LOAI_DAT.xlsx của phiên Bước 1 mới nhất mỗi TDP, gộp như trang Bản đồ (routers/ban_do.nap_gd1:
    nhớ theo file + mốc, chế độ kho đọc bảng trên kho; khóa Mã tờ-thửa chuẩn hóa như Bước 1 — "01"/"1", " 4 " là một). → {'co_buoc1':
    địa bàn có kết quả Bước 1 đọc được?, 'loi': câu khi không đọc được, 'thua': [{'to', 'thua' (như gửi), 'co': True / False / None
    (thiếu tờ hay thửa, hoặc không có Bước 1), 'tdp', 'sheet' (sheet phân loại), 'chu' (Tên chủ, không có thì Thông tin chủ — file
    Cẩm Lý chỉ có cột sau), 'dien_tich' (như gõ trên đơn: "1436,3", "300"), 'loai_dat' (mã Bước 1, "ONT+CLN")}]} — SPA tự điền
    diện tích / mã loại đất khi có trong danh sách (người dùng 11/11/2026: "sửa tay sau"). Tên chủ kể cả ô vừa quy chủ trên bản đồ / vừa
    tự điền khi lưu đơn còn trong nhật ký quy chủ (_gd1_phu; nhật ký không đọc được → theo file). Không ghi gì. Phần tra: core/nhap_don_form.ket_qua_thua (máy chủ trung tâm dùng chung)."""
    try:
        gd1, dot, loi = _gd1_phu(dv, nc)
    except LoiApi:
        from api.routers import ban_do as RB
        gd1, dot, loi = RB.nap_gd1(dv, nc, '')
    co_buoc1 = bool(dot) and not loi
    return {'co_buoc1': co_buoc1, 'loi': loi, 'thua': F.ket_qua_thua(gd1, co_buoc1, than.thua)}


_dien_tich_don = F.dien_tich_don


# ------------------------------------------------------------------------------------------------ phiên đơn điện thoại (PR #158)
def _chi_che_do_may(dv: DichVu = Depends(dich_vu)):
    if dv.kho.tren_kho():
        raise LoiApi(409, 'chi_che_do_may', CAU_KHO)


def khoi_tao(dv):
    """Khi dựng app: xóa phiên đơn điện thoại cũ hơn 24 giờ (KhoDon.don_dep — trừ đơn đang mở) để ảnh CCCD / chữ ký không nằm lại máy
    khi không ai mở trang Nhập đơn nữa (lõi chỉ dọn lúc tạo phiên mới). Lỗi đọc / xóa thư mục: bỏ qua, lần sau dọn tiếp."""
    try:
        kho_don(dv).don_dep()
    except OSError:
        pass


def kho_don(dv):
    """KhoDon của gốc dữ liệu của máy chủ này (data/_he_thong/tiep_nhan/_don/)."""
    from may_chu import don as DON
    return DON.KhoDon(config.duong_dan(dv.root)['HE_THONG_TIEP_NHAN'])


def _id_don(id_, truong='don_id'):
    from may_chu import don as DON
    if not DON._hop_le(id_):                    # 16 chữ số hex — không '/', '\\', '..' trước khi ghép đường dẫn
        raise _sai(truong, 'Mã đơn điện thoại không hợp lệ — tải lại trang (F5).')
    return id_


def anh_don(dv, than: Don):
    """Ảnh của phiên đơn trong thân → {loại: bytes} (chỉ loại đã gửi). Không có don_id → {}; id sai → 422; phiên đã đóng (lõi dọn) → {}
    — bản xem trước như đơn chưa có ảnh, SPA tự mở phiên mới khi hỏi phiên. Cả chế độ kho (16/11/2026: ảnh đến từ máy chủ trung tâm
    hoặc chọn file — phiên đơn là thư mục theo máy, không phải dữ liệu địa bàn)."""
    from may_chu import don as DON
    if not than.don_id:
        return {}
    kd = kho_don(dv)
    try:
        ph = kd.doc(_id_don(than.don_id))
    except DON.KhongCoPhien:
        return {}
    return {loai: b for loai in (ph.get('anh') or {}) if (b := kd.anh(than.don_id, loai))}


gan_anh = F.gan_anh


def trang_thai_don(kd, ph):
    """Phần trạng thái gửi SPA: DON.gon (không đường dẫn) + đang là đơn đang mở của máy? + đủ để Lưu vào hồ sơ? + có ảnh mặt trước
    mà chưa đọc được họ tên / số CCCD (SPA nhắc gõ tay / chụp lại)."""
    from may_chu import don as DON
    g = DON.gon(ph)
    return F.trang_thai_phien(g, kd.hien_tai() == g['id'])


@router.post('/dien-thoai/phien')
def mo_phien(than: PhienDon, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Phiên đơn của tab: id còn → đặt lại là đơn đang mở của máy (tab khác vừa mở đơn khác); không id / đã đóng → phiên mới (ảnh của
    người trước không còn; điện thoại tự sang đơn này). Ghi data/_he_thong/tiep_nhan/_don/ (theo máy), không ghi dữ liệu địa bàn."""
    from may_chu import don as DON
    kd = kho_don(dv)
    ph = None
    if than.id:
        try:
            ph = kd.doc(_id_don(than.id, 'id'))
        except DON.KhongCoPhien:
            ph = None
    if ph is None:
        ph = kd.doc(kd.tao_phien())
    elif kd.hien_tai() != ph['id']:
        kd.dat_hien_tai(ph['id'])
    return trang_thai_don(kd, ph)


@router.get('/dien-thoai/phien')
def doc_phien(id: str = Query(..., max_length=40), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Trạng thái phiên đơn (SPA hỏi mỗi 2 giây; rev đổi → lấy lại bản xem trước, đọc được họ tên / số mới → điền). Không ghi gì.
    Phiên đã đóng → 404 khong_co (SPA mở phiên mới)."""
    from may_chu import don as DON
    kd = kho_don(dv)
    try:
        ph = kd.doc(_id_don(id, 'id'))
    except DON.KhongCoPhien:
        raise LoiApi(404, 'khong_co', CAU_DON_DONG) from None
    return trang_thai_don(kd, ph)


LOAI_THE = ('truoc', 'sau')
LOAI_ANH_TEP = (*LOAI_THE, 'chu_ky')


@router.post('/dien-thoai/anh')
def nap_anh_tep(don_id: str = Form(..., max_length=40), loai: str = Form(..., max_length=10), tep: UploadFile = File(...),
                nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Ảnh CCCD chọn từ máy (11/11/2026, người dùng: không dùng điện thoại vẫn cần GT) → vào phiên đơn y như điện thoại gửi
    (may_chu/don.KhoDon.luu_anh: xoay EXIF, cắt thẻ + nắn phẳng, đọc mã QR / chữ in → họ tên, số, ngày sinh…). Nhận JPEG / PNG, hoặc PDF
    (lấy trang đầu — file quét một mặt mỗi file). loai: truoc | sau | chu_ky (12/11/2026, ký bù: ảnh JPEG / PNG chỉ có chữ ký trên nền
    sáng hoặc trong suốt — nét tối thành nét ký như chữ ký điện thoại gửi; không nhận PDF, không có nét → 422). Ảnh không hợp lệ → 415,
    không thấy thẻ vẫn giữ ảnh gốc (như điện thoại), phiên đã đóng → 404 khong_co, quá 30 MB → 413. → trạng thái phiên (SPA cập nhật rev,
    ảnh, họ tên / số đọc được)."""
    from may_chu import anh as ANH
    from may_chu import cccd
    from may_chu import don as DON
    if loai not in LOAI_ANH_TEP:
        raise _sai('loai', 'Chỉ nạp mặt trước, mặt sau thẻ CCCD hoặc chữ ký từ file.')
    du_lieu = tep.file.read()
    if len(du_lieu) > config.MAY_CHU_ANH_TOI_DA:
        raise LoiApi(413, 'anh_qua_lon', f'File quá lớn (tối đa {config.MAY_CHU_ANH_TOI_DA // 1024 ** 2} MB).')
    if du_lieu[:5] == b'%PDF-':
        if loai == 'chu_ky':
            raise LoiApi(415, 'anh_khong_hop_le', 'Chữ ký phải là file ảnh JPG / PNG chỉ có chữ ký (không nhận PDF).')
        try:
            du_lieu = F.trang_dau_pdf(du_lieu)             # mã chung với máy chủ trung tâm (bản web)
        except Exception as e:  # noqa: BLE001 — PDF hỏng / không render được: báo câu, không 500
            raise LoiApi(415, 'anh_khong_hop_le', f'Không đọc được trang đầu của PDF: {thong_bao.cau_loi(e)}') from None
    kd = kho_don(dv)
    try:
        p = kd.luu_anh(_id_don(don_id), loai, du_lieu)
    except DON.KhongCoPhien:
        raise LoiApi(404, 'khong_co', CAU_DON_DONG) from None
    except ANH.AnhKhongHopLe as e:
        raise LoiApi(415, 'anh_khong_hop_le', thong_bao.cau_loi(e)) from None
    except (ANH.AnhHong, cccd.ChuaKy, ValueError) as e:
        raise LoiApi(422, 'anh_hong', thong_bao.cau_loi(e)) from None
    except OSError as e:
        raise loi_os(e, 'Không ghi được ảnh vào phiên đơn') from None
    return trang_thai_don(kd, p)


# ------------------------------------------------------------------------------------------------ đọc
@router.get('/mac-dinh')
def mac_dinh(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Danh sách chọn theo địa bàn của ngữ cảnh (ND-18, ND-20); dien_thoai: chế độ máy (nút mã QR / Lưu vào hồ sơ có).
    dia_chi_mac_dinh (11/11/2026): địa chỉ 2 cấp của thôn đang chọn ở thanh bên — đúng một phần tử của dia_chi_thon, '' khi cả xã /
    thôn không có trong thon.json; SPA tự điền hai ô địa chỉ còn trống (người dùng: "địa bàn có chọn thôn rồi thì tự fill")."""
    thon = ra_soat.dia_chi_thon()
    return {'dia_ban': nc.dia_ban, 'mau': [{'ma': m, 'nhan': DD.nhan_mau(m)} for m in DD.MAU],
            'hom_nay': date.today().isoformat(), 'dia_chi_thon': thon, 'dia_chi_mac_dinh': ra_soat.dia_chi_cua_thon(nc.tdp, thon),
            'loai_dat': {m: [[ma, ten] for ma, ten in DD.loai_dat(m)] for m in DD.MAU},
            'loai_dat_mac_dinh': {m: DD.loai_dat_mac_dinh(m) or '' for m in DD.MAU},
            'thoi_han': list(DD.THOI_HAN), 'nguon_goc': list(DD.NGUON_GOC), 'giay_to_mac_dinh': ['CCCD', '', ''],
            'dien_thoai': not dv.kho.tren_kho(),
            'goi_y_to': DD.goi_y_quy_doi_to(config.quy_doi_to(nc.dia_ban, nc.dd['DIA_BAN_PATH']), nc.dia_ban)}   # dấu ? cạnh ô Tờ bản đồ số (11/11/2026)


def _tb(than):
    """core/nhap_don_form.thong_bao: ô Thông báo → dict của DD.tao_thong_bao. Ngày sai → 422."""
    try:
        return F.thong_bao(than)
    except F.LoiForm as e:
        raise _sai(e.truong, str(e)) from None


def _don_va_ten(than, dv):
    """(mẫu, dữ liệu, Document, tên file .docx) của giấy đang xem: đơn (kèm chữ ký + trang CCCD của phiên) hoặc — giay 'tb' — Thông
    báo kết quả đăng ký đất đai dựng từ cùng các ô (không ảnh)."""
    mau, d = chuan_bi(than)
    if than.giay == 'tb':
        tb = _tb(than)
        try:
            doc = DD.tao_thong_bao(mau, d, tb)
        except Exception as e:  # noqa: BLE001 — như dien(): mọi lỗi dựng → 422 câu tiếng Việt, không 500
            raise LoiApi(422, 'mau_loi', f'Không dựng được thông báo: {thong_bao.cau_loi(e)}') from None
        return mau, d, doc, DD.ten_file_tb(mau, d)
    d = gan_anh(d, anh_don(dv, than))
    doc = dien(mau, d)
    return mau, d, doc, DD.ten_file(mau, d)


def _html(than, doc, tieu_de):
    """HTML xem trước / in: thông báo dùng phông Times New Roman như file Word (thể thức văn bản hành chính)."""
    return DD.html_don(doc, tieu_de, phong='Times New Roman' if than.giay == 'tb' else None)


def _tai(noi_dung, kieu, ten, du_phong):
    ascii_ten = ten.encode('ascii', 'ignore').decode() or du_phong
    return Response(noi_dung, media_type=kieu,
                    headers={'Content-Disposition': f'attachment; filename="{ascii_ten}"; filename*=utf-8\'\'{quote(ten)}'})


def loi_os(e, dau):
    """OSError của lõi (Windows từ chối đổi tên / xóa thư mục tạm vì Edge còn giữ file, ổ đầy…) → LoiApi câu tiếng Việt thay cho 500
    câu chung (như _hop_luu của trang Streamlit bắt OSError): file đang mở / máy không cho ghi → 423 file_dang_mo, còn lại 422 loi_ghi."""
    if isinstance(e, PermissionError) or getattr(e, 'winerror', None) in (32, 33):
        return LoiApi(423, 'file_dang_mo', f'{dau}: {thong_bao.cau_loi(e)}')
    return LoiApi(422, 'loi_ghi', f'{dau}: {thong_bao.cau_loi(e)}')


def _pdf(h):
    try:
        return DD.pdf_tu_html(h)
    except DD.LoiPdf as e:
        raise LoiApi(422, 'loi_pdf', thong_bao.cau_loi(e)) from None
    except OSError as e:
        raise loi_os(e, 'Không tạo được PDF') from None


def tach(pdf):
    """DD.tach_pdf: PDF trình duyệt tạo ra mà pypdf không đọc được (hỏng / cụt) → 422 loi_pdf, không 500."""
    from pypdf.errors import PyPdfError
    try:
        return DD.tach_pdf(pdf)
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise LoiApi(422, 'loi_pdf', f'PDF tạo ra không tách được trang CCCD — thử lại ({thong_bao.cau_loi(e)}).') from None


@router.post('/xem-truoc')
def xem_truoc(than: Don, nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Bản xem trước = bản in: HTML của html_don dựng từ chính file Word đã điền (ND-03; có chữ ký + trang CCCD khi phiên đơn có ảnh),
    mọi chữ đã html.escape (ND-05); tiêu đề tài liệu = tên file bỏ .docx (ND-24)."""
    _, _, doc, ten = _don_va_ten(than, dv)
    return {'html': _html(than, doc, ten.removesuffix('.docx')), 'ten_file': ten}


@router.post('/word')
def word(than: Don, nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Xuất file → Word (.docx): tính lúc bấm, tên như Bước 3 (ND-10); kèm chữ ký và trang CCCD khi có."""
    _, _, doc, ten = _don_va_ten(than, dv)
    return _tai(DD.docx_bytes(doc), DD.MIME_DOCX, ten, 'Thong_bao.docx' if than.giay == 'tb' else 'Don_dang_ky.docx')


@router.post('/pdf')
def pdf(than: Don, nc: NC = Depends(nc_doc(giu_khoa=False)), dv: DichVu = Depends(dich_vu)):
    """Xuất file → PDF: một file A4 giống hệt bản in (đơn + trang CCCD khi có) — Edge / Chrome không giao diện (DD.pdf_tu_html).
    Không có trình duyệt / quá giờ → 422 loi_pdf với câu của lõi. Chờ Edge tới 90 s nên không giữ khóa đọc ngữ cảnh suốt yêu cầu
    (giu_khoa=False: so header + chụp xong là nhả — tab khác đổi địa bàn không phải chờ; thân chỉ dùng thân yêu cầu + phiên đơn)."""
    _, _, doc, ten = _don_va_ten(than, dv)
    ten_pdf = ten.removesuffix('.docx') + '.pdf'
    return _tai(_pdf(_html(than, doc, ten_pdf.removesuffix('.pdf'))), 'application/pdf', ten_pdf,
                'Thong_bao.pdf' if than.giay == 'tb' else 'Don_dang_ky.pdf')


# ------------------------------------------------------------------------------------------------ dựng đơn cho máy chủ trung tâm
class DungDon(Don):
    thon: str = Field('', max_length=120)
    ngay: str = Field('', max_length=10)          # ngày trên đơn (ký bù giữ ngày lưu đơn) — '' = hôm nay
    chu_ky: str = Field('', max_length=8_000_000)  # ảnh chữ ký (base64) thay chữ ký của phiên — ký bù bằng chữ ký điện thoại gửi máy chủ trung tâm
    chi_kiem: bool = False                        # chỉ mã + thôn (hộp Lưu lên máy chủ), không dựng PDF


@router.post('/dung-don')
def dung_don(than: DungDon, nc: NC = Depends(nc_doc(giu_khoa=False)), dv: DichVu = Depends(dich_vu)):
    """Dựng đơn để lưu lên MÁY CHỦ TRUNG TÂM (16/11/2026 — trang Nhập đơn, Nơi làm = Máy chủ trung tâm): không ghi gì trên máy. Mã hồ sơ,
    thôn như Lưu vào hồ sơ (_kiem_luu: thiếu mã xã / tờ / thửa / thôn → 422); PDF như bản in (Edge) tách "<Mã> - GCN.pdf" (đơn) và
    "<Mã> - GT.pdf" (trang CCCD, khi có thẻ); ảnh chữ ký / hai mặt thẻ của phiên đơn (đã cắt, chuẩn hóa) để app tải lên máy chủ theo
    sha256. chu_ky (base64): chữ ký điện thoại gửi máy chủ trung tâm chờ ghép — chuẩn hóa như chữ ký từ file rồi chèn thay chữ ký của
    phiên; ngay: ngày trên đơn (ký bù giữ ngày lưu). chi_kiem → chỉ {ma, thon, thon_ds, canh_bao}. Tệp trả về base64 trong JSON."""
    import base64
    mau, d = chuan_bi(than)
    ma, thon_ds, thon0, thieu = _kiem_luu(nc, mau, d)
    if thieu:
        raise _sai('ma', 'Chưa lưu được: ' + '; '.join(thieu) + '.')
    thon = dinh_danh.thon(than.thon or thon0, thon_ds, truong='thon')
    anh = anh_don(dv, than)
    if than.chu_ky:
        from may_chu import anh as ANH
        from may_chu import cccd
        try:
            anh['chu_ky'] = cccd.chuan_chu_ky(base64.b64decode(than.chu_ky, validate=True))
        except ANH.AnhQuaLon as e:
            raise LoiApi(413, 'anh_qua_lon', thong_bao.cau_loi(e)) from None
        except (cccd.ChuaKy, ValueError, ANH.AnhHong, ANH.AnhKhongHopLe) as e:
            raise LoiApi(422, 'anh_hong', thong_bao.cau_loi(e)) from None
    co = {k: bool(anh.get(k)) for k in ('chu_ky', 'truoc', 'sau')}
    if than.chi_kiem:
        return {'ma': ma, 'thon': thon, 'thon_ds': thon_ds, 'canh_bao': _canh_bao_anh(co)}
    if not thon:
        raise _sai('thon', 'Chọn thôn của hồ sơ.')
    if than.ngay:
        try:
            d['ngay'] = date.fromisoformat(than.ngay)
        except ValueError:
            raise _sai('ngay', 'Ngày trên đơn không hợp lệ.') from None
    doc = dien(mau, gan_anh(d, anh))
    pdf = _pdf(DD.html_don(doc, ma))
    if co['truoc'] or co['sau']:
        don_pdf, gt_pdf = tach(pdf)
        if not gt_pdf:
            raise LoiApi(422, 'loi_pdf', 'PDF tạo ra thiếu trang CCCD — thử lại.')
    else:
        don_pdf, gt_pdf = pdf, None

    def b64(b):
        return base64.b64encode(b).decode() if b else None
    return {'ma': ma, 'thon': thon, 'thon_ds': thon_ds, 'mau': mau, 'ho_ten': ' '.join(str(d.get('ho_ten') or '').split()),
            'so_thua': len(DD.cac_thua(d)) if mau == 'nnN' else 1, 'canh_bao': _canh_bao_anh(co),
            'tep': {'don': b64(don_pdf), 'cccd': b64(gt_pdf), **{k: b64(anh.get(k)) for k in ('chu_ky', 'truoc', 'sau')}}}


# ------------------------------------------------------------------------------------------------ Lưu vào hồ sơ (PR #158)
def _kiem_luu(nc, mau, d):
    """→ (mã hồ sơ, danh sách thôn, thôn mặc định theo địa chỉ thửa, [điều còn thiếu]) — như hộp thoại của trang Streamlit."""
    from ocr import don_dkdd
    thon_ds = [t for t in config.doc_thon(nc.dd['THON_PATH']) if t]
    dia_chi_ds = ra_soat.dia_chi_thon()
    theo_dc = dict(zip(dia_chi_ds, thon_ds))
    ds = DD.cac_thua(d) if mau == 'nnN' else []
    dc0 = ds[0].get('dia_chi') if ds else d.get('dia_chi_thua')
    ma_xa = config.doc_ma_xa(nc.dd['DIA_BAN_PATH'], nc.dia_ban)
    ma = DD.ma_ho_so(mau, d, ma_xa)
    thieu = [] if ma_xa else [f'Địa bàn chưa khai mã xã — {config.cau_khai_dia_ban("ma_xa")}']
    thieu += [] if ma or not ma_xa else ['Chưa có tờ bản đồ / số thửa' + (' ở dòng đầu bảng thửa' if mau == 'nnN' else '')]
    if ma and not don_dkdd.la_ma_ddk(ma):          # "5." / "23/1" / ô có chữ: Bước 4 không nhận mã → tên thư mục / file lệch
        thieu.append(f'Mã {ma} không hợp lệ — tờ bản đồ và số thửa chỉ gồm chữ số (tối đa 5, có thể thêm một chữ cái), ví dụ tờ 23 thửa 67')
    thieu += [] if thon_ds else [f'Địa bàn chưa có danh sách thôn — {config.cau_khai_dia_ban("thon")}']
    return ma, thon_ds, theo_dc.get(dc0 or '', ''), thieu


CANH_BAO_CHU_KY, CANH_BAO_THE, CANH_BAO_MOT_MAT = F.CANH_BAO_CHU_KY, F.CANH_BAO_THE, F.CANH_BAO_MOT_MAT


def _thu_muc_da_luu(ma, thon_ds, dd):
    """Thư mục hồ sơ cùng mã đã lưu trong bieu_mau_da_ky của thôn nào → (thôn, thư mục) hoặc None."""
    khoa = config.khoa_ma_ho_so(ma)
    for thon in thon_ds:
        try:
            goc = config.thu_muc_nguon_ddk(thon, dd['INPUT_BIEU_MAU_DA_KY'])
        except ValueError:
            continue
        if not goc.is_dir():
            continue
        for p in goc.iterdir():
            if p.is_dir() and config.khoa_ma_ho_so(p.name) == khoa:
                return thon, p
    return None


def _da_co(ma, thon_ds, dd):
    """Hồ sơ cùng mã đã lưu ở thôn nào của bieu_mau_da_ky (11/11/2026 — bổ sung CCCD sau) → {'thon', 'co_gt'} hoặc None."""
    from ocr import ingest
    tm = _thu_muc_da_luu(ma, thon_ds, dd)
    if not tm:
        return None
    return {'thon': tm[0], 'co_gt': (tm[1] / f'{ingest.ten_thu_muc_ho_so(config.nfc(ma))} - GT.pdf').exists()}


_canh_bao_anh = F.canh_bao_anh


# ------------------------------------------------------------------------------------------------ sổ đơn đã lưu (11/11/2026)
FORM_TOI_DA = 200_000
GHI_CHU_SUA = 'Đơn đã sửa ở trang Nhập đơn đăng ký {luc} — dòng mới ở dưới'
GHI_CHU_XOA = 'Đơn đã xóa ở trang Nhập đơn đăng ký {luc}'


def so_don_cua(nc):
    return SD.SoDon(nc.dd['NHAP_DON_DIR'])


def _ban_ghi(so, id_):
    """Bản ghi còn hiệu lực của sổ → dict; id sai dạng → 422, không có / đã xóa → 404 khong_co."""
    try:
        so.thu_muc(id_)
    except SD.KhongCo:
        raise _sai('id', 'Mã đơn đã lưu không hợp lệ — tải lại trang (F5).') from None
    try:
        r = so.doc(id_)
    except SD.KhongCo:
        r = None
    if not r or r.get('trang_thai') != SD.DA_LUU:
        raise LoiApi(404, 'khong_co', 'Không còn đơn đã lưu này — tải lại danh sách.')
    return r


def _thua_cua(mau, d):
    """[{'to', 'thua'}] của đơn (mẫu nhiều thửa: mỗi dòng bảng có chữ) — đếm "bao nhiêu thửa" ở cột Theo ngày."""
    if mau == 'nnN':
        return [{'to': DD._gon(t.get('to')), 'thua': DD._gon(t.get('thua'))} for t in DD.cac_thua(d)]
    return [{'to': DD._gon(d.get('to')), 'thua': DD._gon(d.get('thua'))}]


def _form(than):
    import json
    if than.form is None:
        return None
    if len(json.dumps(than.form, ensure_ascii=False)) > FORM_TOI_DA:
        raise _sai('form', 'Dữ liệu form quá lớn — tải lại trang (F5) rồi nhập lại.')
    return than.form


def _ban_ghi_moi(than, mau, d, ma, thon, rel, phien, dv):
    return {'ma': ma, 'thon': thon, 'mau': mau, 'ho_ten': DD._gon(d.get('ho_ten')), 'thua': _thua_cua(mau, d),
            'du_lieu': than.du_lieu.model_dump(), 'form': _form(than), 'cccd': cccd_cua(dv, than), 'duong_dan': rel,
            'phien': (phien or {}).get('phien', '')}


def _thu_muc_ho_so(ma, thon, dd):
    """Thư mục hồ sơ của đơn trong dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ (Path, có thể không còn); thôn không hợp lệ → None."""
    from ocr import ingest
    try:
        return config.thu_muc_nguon_ddk(thon, dd['INPUT_BIEU_MAU_DA_KY']) / ingest.ten_thu_muc_ho_so(config.nfc(ma))
    except ValueError:
        return None


def _go_phien(ma, thon, dd, ghi_chu):
    """Gỡ kết quả của hồ sơ khỏi phiên ddk_<thôn> (+ phiên nào khác đang có JSON của mã): bảng rà soát đang mở trong Excel → 423
    file_dang_mo (chưa đổi gì), lỗi khác → 422 loi_ghi."""
    from ocr import review
    try:
        them = [config.phien_ddk_cua(thon)]
    except ValueError:
        them = []
    try:
        return GP.go_ho_so(ma, dd, ghi_chu, phien_them=them)
    except PermissionError as e:
        raise LoiApi(423, 'file_dang_mo', f'Chưa ghi được: {thong_bao.cau_loi(e)} — đóng bảng rà soát của phiên đơn ĐKĐĐ đang mở trong Excel '
                     'rồi bấm lại.') from None
    except (OSError, ValueError, KeyError, SystemExit, review.BangDaDoi) as e:
        raise LoiApi(422, 'loi_ghi', f'Chưa gỡ được kết quả cũ của hồ sơ {ma} khỏi phiên đơn ĐKĐĐ: {thong_bao.cau_loi(e)}') from None


def _doi_vao_cu(so, id_, tm):
    """Dời thư mục hồ sơ `tm` (nếu còn) vào _cu_<giờ>/ của bản ghi → Path mới | None. File trong thư mục đang mở → LoiApi, chưa đổi gì."""
    import os
    if tm is None or not tm.is_dir():
        return None
    dich = so.thu_muc_cu(id_)
    try:
        dich.mkdir(parents=True)
        os.replace(tm, dich / tm.name)
    except OSError as e:
        try:
            dich.rmdir()
        except OSError:
            pass
        raise loi_os(e, 'Không dời được thư mục hồ sơ cũ') from None
    return dich / tm.name


def _tra_ve(da_doi, tm):
    """Bước sau hỏng: trả thư mục hồ sơ vừa dời (da_doi) về chỗ cũ (tm), bỏ thư mục _cu_ rỗng."""
    import os
    if da_doi is None:
        return
    try:
        os.replace(da_doi, tm)
        da_doi.parent.rmdir()
    except OSError:
        pass


def _phan_loai_cua(dv, nc):
    """Danh sách phân loại Bước 1 của địa bàn (như POST /thua: routers/ban_do.nap_gd1, nhớ theo file + mốc) → dict theo Mã tờ-thửa;
    địa bàn chưa có Bước 1 hay không đọc được → None (cột Theo ngày không hiện số thửa khớp)."""
    from api.routers import ban_do as RB
    gd1, dot, loi = RB.nap_gd1(dv, nc, '')
    return gd1 if dot and not loi else None


def _gd1_phu(dv, nc):
    """(danh sách phân loại Bước 1 đã phủ nhật ký quy chủ, {TDP: phiên Bước 1 mới nhất}, câu lỗi) như trang Bản đồ (routers/ban_do.du_lieu):
    ô vừa quy chủ trên bản đồ / vừa tự điền khi lưu đơn có ngay, không chờ luồng nền ghi file. Nhật ký không đọc được → LoiApi 422."""
    from core import ban_do as BD
    from api.routers import ban_do as RB
    gd1, dot, loi = RB.nap_gd1(dv, nc, '')
    if dot and not loi and not nc.tren_kho:
        gd1 = BD.phu_nhat_ky(gd1, RB.nap_nhat_ky(dv, nc))
    return gd1, dot, loi


def _dien_chu(dv, nc, cu, mau=None, d=None):
    """12/11/2026 (người dùng): lưu đơn → thửa của đơn ở sheet Đất khác / Đất UBND / NN - Chưa có chủ / Đất ở - Chưa có chủ chưa điền
    Thông tin chủ nhận họ tên trên đơn (core/don_chu: nhật ký quy chủ + ghi nền file phân loại Bước 1). cu: 'dien_chu' của bản ghi đơn
    (Lưu thay đổi / Xóa đơn — đổi theo tên mới, trả ô của thửa không còn trên đơn về giá trị trước); mau None = xóa đơn. → (kết quả
    don_chu.cap_nhat | None khi địa bàn chưa có Bước 1 hay chưa ghi được, câu báo). Hồ sơ đã lưu / đã gỡ rồi nên không ném lỗi."""
    from core import ban_do as BD
    from core import don_chu
    dau = 'Chưa cập nhật được Thông tin chủ trong danh sách phân loại'
    try:
        gd1, dot, loi = _gd1_phu(dv, nc)
        if not dot or loi:
            return None, ''
        thua = [BD.ma_to_thua(_sach(t['to']), _sach(t['thua'])) for t in _thua_cua(mau, d) if t['to'] and t['thua']] if mau else []
        return don_chu.cap_nhat(nc.dd, gd1, dot, cu, thua, d.get('ho_ten') if mau else ''), ''
    except PermissionError:
        return None, f'{dau}: {nc.dd["BAN_DO_NHAT_KY"].name} đang mở trong Excel — đóng Excel, mở đơn ở cột Theo ngày rồi bấm Lưu thay đổi.'
    except (OSError, ValueError) as e:
        return None, f'{dau}: {thong_bao.cau_loi(e)}'
    except LoiApi as e:
        return None, f'{dau}: {e.loi}'


def _lech_chu(dv, nc, mau, d):
    """14/11/2026: số thửa của đơn vừa lưu có Thông tin chủ (đã có tên) khác họ tên trên đơn — trang báo "N thửa khác tên với danh sách
    phân loại — xem bảng Đối chiếu chủ" (core/doi_chieu_chu). Chưa có Bước 1 / lỗi đọc → 0 (chỉ là câu báo)."""
    from core import ban_do as BD
    from core import doi_chieu_chu as DC
    try:
        gd1, dot, loi = _gd1_phu(dv, nc)
        if not dot or loi:
            return 0
        thua = [BD.ma_to_thua(_sach(t['to']), _sach(t['thua'])) for t in _thua_cua(mau, d) if t['to'] and t['thua']]
        return DC.dem_lech(thua, d.get('ho_ten'), gd1)
    except (OSError, ValueError, LoiApi):
        return 0


def _dong_da_luu(r, ngay_kem='', gd1=None):
    """Một dòng cột Theo ngày. 'khop' / 'khong_khop' (12/11/2026, người dùng): số thửa của đơn có / không có trong danh sách phân loại
    Bước 1 `gd1` (khóa chuẩn hóa như POST /thua; dòng thiếu tờ hay thửa tính không khớp); gd1 None → cả hai None."""
    from core import ban_do as BD
    anh = r.get('anh') or []
    sua = [s for s in r.get('su_kien') or [] if s.get('loai') == 'sua']
    thua = r.get('thua') or []
    dau = (thua or [{}])[0]
    khop = None if gd1 is None else sum(1 for t in thua if (BD.ma_to_thua(_sach(t.get('to') or ''), _sach(t.get('thua') or '')) or None) in gd1)
    return {'to': dau.get('to') or '', 'thua': dau.get('thua') or '', 'id': r['id'], 'ma': r.get('ma') or '', 'ho_ten': r.get('ho_ten') or '', 'thon': r.get('thon') or '', 'mau': r.get('mau') or '',
            'gio': str(r.get('tao_luc') or '')[11:16], 'so_thua': len(thua), 'khop': khop, 'khong_khop': None if khop is None else len(thua) - khop,
            'co_chu_ky': 'chu_ky' in anh,
            'co_gt': 'truoc' in anh or 'sau' in anh, 'da_sua': bool(sua), 'ngay': ngay_kem, 'nhan_ngay': SD.nhan_ngay(ngay_kem) if ngay_kem else ''}


def _ho_so_ddk(nc, so):
    """Hồ sơ của các phiên đơn ĐKĐĐ trên máy (dot/ddk_*/ — quét / OCR, core/don_phien_ddk) của mọi thôn (như đơn đã lưu ở cột — 18/11/2026), bỏ
    mã đã có đơn trong sổ đơn (đơn đó nằm ở ngày lưu của nó) → [dict] mới nhất trước, mỗi mục có 'khoa' (ngày | 'truoc')."""
    da_luu = {config.khoa_ma_ho_so(r['ma']) for n in so.cac_ngay() for r in so.liet_ke_ngay(n) if r.get('ma')}
    out = []
    for dot in DP.cac_phien(nc.dd['DOT_DIR']):
        don_vi, ds = DP.quet_phien(dot)
        for h in ds:
            if config.khoa_ma_ho_so(h['ma']) in da_luu:
                continue
            out.append({'id': f'{dot.name}/{h["ma"]}', 'ma': h['ma'], 'ho_ten': h['ho_ten'], 'thon': don_vi, 'phien': dot.name,
                        'so_thua': h['so_thua'], 'luc': h['luc'], 'khoa': DP.khoa_ngay(h['luc'], h['ro']), 'gio': DP.gio(h['luc'], h['ro']),
                        'co_don': h['gcn'] is not None, 'co_gt': h['gt'] is not None})
    out.sort(key=lambda x: (x['luc'], x['id']), reverse=True)
    return out


@router.get('/da-luu', dependencies=[Depends(_chi_che_do_may)])
def da_luu(ngay: str = Query('', max_length=10), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Cột Theo ngày của trang (như trang Tiếp nhận): các ngày có đơn đã lưu + số đơn (hôm nay luôn có mặt), đơn của ngày đang xem (mới
    nhất trước), tổng của ngày {'don', 'thua', 'thieu_cccd', 'thieu_chu_ky', 'ho_so'}. Ngày sai dạng → 422; ngày không có đơn → hôm nay.
    18/11/2026: 'ho_so' — hồ sơ đơn của các phiên ddk_<thôn> (mọi thôn, như đơn đã lưu) trong ngày — bấm nạp vào form (/ho-so-ddk/form); đếm chung vào các ngày, mục
    ngay=truoc ("Trước 17.11") gom hồ sơ không rõ ngày tới hoặc tới trước 17.11 (core/don_phien_ddk). Chỉ đọc."""
    so = so_don_cua(nc)
    hom_nay = date.today().isoformat()
    if ngay and ngay != DP.TRUOC:
        try:
            ngay = date.fromisoformat(ngay).isoformat()
        except ValueError:
            raise _sai('ngay', 'Ngày phải dạng yyyy-mm-dd.') from None
    try:
        dem = dict(so.dem_theo_ngay())
        hs = _ho_so_ddk(nc, so)
        for x in hs:
            dem[x['khoa']] = dem.get(x['khoa'], 0) + 1
        if ngay not in dem:
            ngay = hom_nay
        gd1 = _phan_loai_cua(dv, nc)
        ds = [] if ngay == DP.TRUOC else [_dong_da_luu(r, gd1=gd1) for r in so.liet_ke_ngay(ngay)]
    except OSError as e:
        raise loi_os(e, 'Không đọc được sổ đơn đã lưu') from None
    ho_so = [x for x in hs if x['khoa'] == ngay]
    return {'hom_nay': hom_nay, 'ngay': ngay, 'nhan_ngay': DP.nhan(ngay),
            'cac_ngay': [{'ngay': n, 'nhan': DP.nhan(n), 'so': dem[n]} for n in DP.sap_khoa(dem)], 'ds': ds, 'ho_so': ho_so,
            'tong': {'don': len(ds), 'thua': sum(x['so_thua'] for x in ds), 'thieu_cccd': sum(1 for x in ds if not x['co_gt']),
                     'thieu_chu_ky': sum(1 for x in ds if not x['co_chu_ky']), 'ho_so': len(ho_so)}}


@router.get('/ho-so-ddk/tep', dependencies=[Depends(_chi_che_do_may)])
def tep_ho_so_ddk(phien: str = Query(..., max_length=120), ma: str = Query(..., max_length=250),
                  loai: str = Query(..., pattern='^(don|cccd|ca)$'), nc: NC = Depends(nc_doc())):
    """PDF đơn ("<…> - GCN.pdf") / CCCD ("<…> - GT.pdf") của một hồ sơ phiên đơn ĐKĐĐ ở cột Theo ngày (18/11/2026) — tra theo mã
    trong JSON của phiên, không nhận đường dẫn. `ca` (bấm hồ sơ — khung bên phải hiện bản quét gốc): đơn nối tiếp CCCD trong một PDF
    (thiếu GT thì chỉ đơn — DD.noi_pdf). Phiên không phải ddk_ / không có hồ sơ / tệp → 404. Chỉ đọc."""
    if not phien.startswith(DP.TIEN_TO) or config.loi_ma_phien(phien):
        raise LoiApi(404, 'khong_co', 'Không có phiên đơn này.')
    dot = config.thu_muc_dot(phien, dot_dir=nc.dd['DOT_DIR'])['DOT']
    try:
        h = (next((x for x in DP.quet_phien(dot)[1] if x['ma'] == ma), None) if dot.is_dir() else None) or {}
        cac = [h.get('gcn'), h.get('gt')] if loai == 'ca' else [h.get('gcn' if loai == 'don' else 'gt')]
        if cac[0] is None:
            raise LoiApi(404, 'khong_co', 'Hồ sơ này không có file đó — tải lại danh sách.')
        du_lieu = [f.read_bytes() for f in cac if f is not None]
    except OSError as e:
        raise loi_os(e, 'Không đọc được file của hồ sơ') from None
    ten = f'{ma} - don va CCCD.pdf' if loai == 'ca' else cac[0].name
    return Response(DD.noi_pdf(du_lieu), media_type='application/pdf', headers={'Content-Disposition': f"inline; filename*=UTF-8''{quote(ten)}"})


@router.get('/ho-so-ddk/form', dependencies=[Depends(_chi_che_do_may)])
def form_ho_so_ddk(phien: str = Query(..., max_length=120), ma: str = Query(..., max_length=250), nc: NC = Depends(nc_doc())):
    """Kết quả đọc của một hồ sơ phiên đơn ĐKĐĐ đổi sang ô nhập của trang (core/nhap_don_form.form_ocr) — bấm hồ sơ ở cột Theo ngày
    (18/11/2026) nạp vào form như một đơn mới. → {'ma', 'phien', 'form', 'ngay_don' (dd/mm/yyyy | '')}. Không có hồ sơ → 404. Chỉ đọc."""
    if not phien.startswith(DP.TIEN_TO) or config.loi_ma_phien(phien):
        raise LoiApi(404, 'khong_co', 'Không có phiên đơn này.')
    dot = config.thu_muc_dot(phien, dot_dir=nc.dd['DOT_DIR'])['DOT']
    try:
        kq = DP.ket_qua(dot, ma) if dot.is_dir() else None
    except OSError as e:
        raise loi_os(e, 'Không đọc được kết quả OCR của hồ sơ') from None
    if kq is None:
        raise LoiApi(404, 'khong_co', 'Không có hồ sơ này trong phiên — tải lại danh sách.')
    r = F.form_ocr(kq)
    return {'ma': ma, 'phien': phien, 'form': r['o_nhap'], 'ngay_don': r['ngay_don'].strftime('%d/%m/%Y') if r['ngay_don'] else ''}


@router.get('/da-luu/in', dependencies=[Depends(_chi_che_do_may)])
def in_ca_ngay(ngay: str = Query(..., max_length=10), nc: NC = Depends(nc_doc())):
    """14/11/2026 — nút In cả ngày ở cột Theo ngày (người dùng: "in tất cả đơn", "in 2 mặt", "in đơn kèm cccd"): mọi đơn đã lưu trong
    ngày, theo thứ tự cột Theo ngày (mới nhất trước), mỗi đơn "<Mã> - GCN.pdf" rồi "<Mã> - GT.pdf" (khi có) — đúng file đã lưu, không
    dựng lại — ghép một PDF in hai mặt (DD.ghep_in_hai_mat: mỗi file bắt đầu ở tờ giấy mới). Header X-GTDD-Thieu = số đơn không còn
    file đơn trên đĩa (bỏ qua). Ngày sai dạng → 422; ngày không có đơn / không đơn nào còn file → 404. Chỉ đọc."""
    try:
        ngay = date.fromisoformat(ngay).isoformat()
    except ValueError:
        raise _sai('ngay', 'Ngày phải dạng yyyy-mm-dd.') from None
    from ocr import ingest
    try:
        ds = so_don_cua(nc).liet_ke_ngay(ngay)
    except OSError as e:
        raise loi_os(e, 'Không đọc được sổ đơn đã lưu') from None
    cac_file, thieu = [], 0
    for r in ds:
        tm = _thu_muc_ho_so(r.get('ma') or '', r.get('thon') or '', nc.dd)
        ten = ingest.ten_thu_muc_ho_so(config.nfc(r.get('ma') or ''))
        gcn = tm / f'{ten} - GCN.pdf' if tm else None
        if gcn is None or not gcn.is_file():
            thieu += 1
            continue
        cac_file.append(gcn)
        if (gt := tm / f'{ten} - GT.pdf').is_file():
            cac_file.append(gt)
    if not cac_file:
        raise LoiApi(404, 'khong_co', f'Ngày {SD.nhan_ngay(ngay)} không có đơn đã lưu nào còn file đơn để in.')
    from pypdf.errors import PyPdfError
    try:
        pdf = DD.ghep_in_hai_mat(cac_file)
    except OSError as e:
        raise loi_os(e, 'Không đọc được file đơn đã lưu') from None
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise LoiApi(422, 'loi_pdf', f'Có file đơn đã lưu hỏng, chưa ghép được: {thong_bao.cau_loi(e)}') from None
    ten = f'Don_{SD.nhan_ngay(ngay)}_{len(ds) - thieu}_don.pdf'
    return Response(pdf, media_type='application/pdf', headers={'Content-Disposition': f'inline; filename="{ten}"', 'X-GTDD-Thieu': str(thieu)})


@router.get('/da-luu/tep', dependencies=[Depends(_chi_che_do_may)])
def tep_da_luu(id: str = Query(..., max_length=40), loai: str = Query(..., pattern='^(don|cccd|word)$'), nc: NC = Depends(nc_doc())):
    """Menu chuột phải của một đơn ở cột Theo ngày (18/11/2026 — người dùng: "chuột phải vào từng đơn để xuất file thủ công, bỏ nút xuất
    file ở trên này đi"; "chuột phải vào đơn để preview đơn"): don / cccd = đúng "<Mã> - GCN.pdf" / "<Mã> - GT.pdf" đã lưu (Xem PDF đơn,
    Xuất PDF); word = .docx dựng lại từ dữ liệu đã lưu kèm chữ ký + thẻ đã lưu, ngày in trên đơn như lúc lưu (core/ky_bu.ngay_don). Đơn
    không còn / file không còn → 404. Chỉ đọc."""
    from ocr import ingest
    so = so_don_cua(nc)
    r = _ban_ghi(so, id)
    ma, mau = r.get('ma') or '', r.get('mau') or ''
    if loai == 'word':
        try:
            d = {**KB._du_lieu(mau, r.get('du_lieu')), 'ngay': KB.ngay_don(r)}
        except (TypeError, ValueError):
            raise LoiApi(422, 'khong_co_form', 'Dữ liệu đã lưu của đơn này không đọc được — xem PDF đơn.') from None
        d = gan_anh(d, {loai_anh: b for loai_anh in SD.TEP_ANH if (b := so.anh(id, loai_anh))})
        doc = dien(mau, d)
        return _tai(DD.docx_bytes(doc), DD.MIME_DOCX, DD.ten_file(mau, d), 'Don_dang_ky.docx')
    tm = _thu_muc_ho_so(ma, r.get('thon') or '', nc.dd)
    ten = ingest.ten_thu_muc_ho_so(config.nfc(ma))
    f = tm / f'{ten} - {"GCN" if loai == "don" else "GT"}.pdf' if tm else None
    if f is None or not f.is_file():
        raise LoiApi(404, 'khong_co', f'Đơn {ma} không còn file {"đơn" if loai == "don" else "CCCD"} trong thư mục hồ sơ.')
    try:
        du_lieu = f.read_bytes()
    except OSError as e:
        raise loi_os(e, 'Không đọc được file của đơn') from None
    return Response(du_lieu, media_type='application/pdf', headers={'Content-Disposition': f"inline; filename*=UTF-8''{quote(f.name)}"})


@router.get('/da-luu/tim', dependencies=[Depends(_chi_che_do_may)])
def tim_da_luu(tu: str = Query('', max_length=60), nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Tìm đơn đã lưu theo mã hoặc họ tên trên mọi ngày (bỏ khoảng trắng, không phân biệt hoa thường); 'ho_so': hồ sơ phiên đơn
    ĐKĐĐ khớp (như GET /da-luu)."""
    try:
        gd1 = _phan_loai_cua(dv, nc)
        so = so_don_cua(nc)
        khoa = ''.join(tu.split()).casefold()
        ho_so = [x for x in _ho_so_ddk(nc, so) if khoa and (khoa in ''.join(x['ma'].split()).casefold()
                                                           or khoa in ''.join(x['ho_ten'].split()).casefold())][:100]
        return {'tu': tu.strip(), 'ds': [_dong_da_luu(r, ngay_kem=n, gd1=gd1) for n, r in so.tim(tu)], 'ho_so': ho_so}
    except OSError as e:
        raise loi_os(e, 'Không đọc được sổ đơn đã lưu') from None


@router.post('/da-luu/mo', dependencies=[Depends(_chi_che_do_may)])
def mo_da_luu(than: MotDon, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Nạp một đơn đã lưu vào form để sửa: phiên đơn điện thoại MỚI (thành đơn đang mở của máy) chép sẵn chữ ký + hai mặt thẻ đã lưu và
    kết quả đọc thẻ — bản xem trước hiện đủ như lúc lưu; chụp lại CCCD / ký lại trên điện thoại hay chọn file thẻ là thay ảnh của phiên
    này, Lưu (kèm sua_id) mới thay hồ sơ. → {'id', 'ma', 'thon', 'mau', 'form', 'du_lieu', 'luu_luc', 'phien' (trạng thái phiên đơn),
    'co_chu_ky' (đơn đã lưu có chữ ký chưa — chưa thì SPA hiện nút Ký bù), 'ngay_don' (ngày in trên đơn đã lưu, dd/mm/yyyy)}.
    Ghi data/_he_thong/tiep_nhan/_don/ (theo máy), không đổi gì ở dữ liệu địa bàn."""
    so = so_don_cua(nc)
    r = _ban_ghi(so, than.id)
    kd = kho_don(dv)
    try:
        id_ = kd.tao_phien()
        p = kd.nap_san(id_, {loai: so.anh(than.id, loai) for loai in r.get('anh') or []}, r.get('cccd') or {})
    except OSError as e:
        raise loi_os(e, 'Không mở được đơn đã lưu') from None
    return {'id': r['id'], 'ma': r.get('ma') or '', 'thon': r.get('thon') or '', 'mau': r.get('mau') or '', 'form': r.get('form'),
            'du_lieu': r.get('du_lieu') or {}, 'luu_luc': str(r.get('tao_luc') or '')[:16].replace('T', ' '), 'phien': trang_thai_don(kd, p),
            'co_chu_ky': 'chu_ky' in (r.get('anh') or []), 'ngay_don': KB.ngay_don(r).strftime('%d/%m/%Y')}


class KyBu(BaseModel):
    id: str = Field(max_length=40)               # đơn đã lưu (sổ core/so_don)
    don_id: str = Field(max_length=40)           # phiên đơn điện thoại đang giữ chữ ký vừa ký / vừa nạp từ file


@router.post('/da-luu/ky-bu', dependencies=[Depends(_chi_che_do_may)])
def ky_bu_da_luu(than: KyBu, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Ký bù một đơn đã lưu chưa ký (12/11/2026): chữ ký của phiên đơn `don_id` (điện thoại ký, hoặc file ảnh nạp qua /dien-thoai/anh)
    ghép vào đơn — core/ky_bu: dựng lại "<Mã> - GCN.pdf" từ dữ liệu ĐÃ LƯU (ô đang sửa dở trên form không tính), giữ ngày lưu đơn, bản
    chưa ký dời vào _cu_<giờ>/ của bản ghi, bản sao trong phiên ddk_<thôn> thay theo; dòng báo cáo không đổi. Đang chạy việc → 423; phiên
    chưa có chữ ký → 422; đơn đã có chữ ký → 409 da_ky; đơn đã xóa 404; file đơn đang mở → 423 file_dang_mo, chưa đổi gì.
    → {'ma', 'thon', 'ho_ten', 'ngay_don', 'duong_dan', 'phien', 'loi_phien'}."""
    dv.viec.can_ranh()
    so = so_don_cua(nc)
    _ban_ghi(so, than.id)
    chu_ky = kho_don(dv).anh(_id_don(than.don_id), 'chu_ky')
    if not chu_ky:
        raise _sai('don_id', 'Chưa có chữ ký — cho người dân ký trên điện thoại (nút mã QR) hoặc chọn file ảnh chữ ký rồi bấm Ký bù.')
    with dv.khoa.giu(f'nhap_don:luu:{dv.root}', cau='Đang lưu / xóa hồ sơ ở tab khác — chờ xong.'):
        try:
            return KB.ky_bu(so, than.id, chu_ky, nc.dd, nguon='máy tính')
        except KB.LoiKyBu as e:
            raise LoiApi(e.http, e.ma, thong_bao.cau_chuoi(e.cau)) from None
        except OSError as e:
            raise loi_os(e, 'Chưa ký bù được') from None


@router.post('/da-luu/xoa', dependencies=[Depends(_chi_che_do_may)])
def xoa_da_luu(than: MotDon, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Xóa một đơn đã lưu (không xóa byte nào): đang chạy việc → 423; thư mục hồ sơ trong dau_vao/bieu_mau_da_ky/<thôn>/ dời vào
    _cu_<giờ>/ của bản ghi, kết quả của hồ sơ gỡ khỏi phiên ddk_<thôn> (dòng rà soát Loại bỏ + ghi chú, JSON / bản sao PDF vào
    dot/<phiên>/_cu_<giờ>/, sổ theo dõi cập nhật nền), bản ghi thành da_xoa (không còn trong danh sách). File hồ sơ / bảng rà soát đang
    mở → 423, chưa đổi gì (thư mục đã dời được trả về chỗ). Ô Thông tin chủ đơn này đã tự điền vào danh sách phân loại (_dien_chu) trả về
    giá trị trước: 'tra_chu' số thửa, 'loi_chu' câu khi chưa trả được."""
    dv.viec.can_ranh()
    so = so_don_cua(nc)
    with dv.khoa.giu(f'nhap_don:luu:{dv.root}', cau='Đang lưu / xóa hồ sơ ở tab khác — chờ xong.'):
        r = _ban_ghi(so, than.id)
        ma, thon = r.get('ma') or '', r.get('thon') or ''
        tm = _thu_muc_ho_so(ma, thon, nc.dd) if ma else None
        da_doi = _doi_vao_cu(so, than.id, tm)                  # file hồ sơ đang mở → lỗi, chưa đổi gì
        try:
            phien = _go_phien(ma, thon, nc.dd, GHI_CHU_XOA.format(luc=date.today().strftime('%d/%m/%Y'))) if ma else []
        except LoiApi:
            _tra_ve(da_doi, tm)                                # bảng rà soát đang mở…: hồ sơ về chỗ cũ, chưa đổi gì
            raise
        cu = da_doi.parent.name if da_doi is not None else ''
        chu, loi_chu = _dien_chu(dv, nc, r['dien_chu']) if r.get('dien_chu') else (None, '')
        try:
            so.cap_nhat(than.id, {'trang_thai': SD.DA_XOA, **({'dien_chu': None} if chu else {})}, 'xoa',
                        {'ma': ma, 'thon': thon, 'cu': cu, 'phien': [p['phien'] for p in phien]})
        except OSError as e:
            raise loi_os(e, 'Đã gỡ hồ sơ nhưng chưa ghi được sổ đơn đã lưu') from None
    return {'ok': True, 'ma': ma, 'thon': thon, 'so_dong': sum(p['so_dong'] for p in phien), 'tra_chu': len(chu['tra']) if chu else 0,
            'loi_chu': loi_chu}


@router.post('/luu-ho-so/kiem', dependencies=[Depends(_chi_che_do_may)])
def kiem_luu(than: Kiem, nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Nội dung hộp thoại Lưu vào hồ sơ: mã CHUACOGIAY_<mã xã>_<tờ>_<thửa>, thôn chọn (mặc định theo địa chỉ thửa), điều còn thiếu
    (có thì hộp thoại chỉ liệt kê, không có nút Lưu), 'anh' {chu_ky, truoc, sau} có hay chưa + 'canh_bao' (11/11/2026: thiếu chữ ký / thẻ
    không chặn — lưu được, bổ sung sau), 'da_co' {thon, co_gt} khi mã đã lưu (co_gt False + có ảnh thẻ → nút Bổ sung CCCD). Đang sửa đơn
    đã lưu (sua_id): 'sua' {id, ma, thon} của đơn đó — hồ sơ cùng mã ở đúng thôn đó là CHÍNH NÓ, không tính là đã có. Không ghi gì."""
    mau, d = chuan_bi(than)
    ma, thon_ds, thon0, thieu = _kiem_luu(nc, mau, d)
    anh = anh_don(dv, than)
    co = {k: bool(anh.get(k)) for k in ('chu_ky', 'truoc', 'sau')}
    sua = None
    if than.sua_id:
        r = _ban_ghi(so_don_cua(nc), than.sua_id)
        sua = {'id': r['id'], 'ma': r.get('ma') or '', 'thon': r.get('thon') or ''}
    try:
        da_co = _da_co(ma, thon_ds, nc.dd) if ma and not thieu else None
    except OSError as e:
        raise loi_os(e, 'Không kiểm được hồ sơ đã lưu') from None
    if sua and da_co and da_co['thon'] == sua['thon'] and config.khoa_ma_ho_so(ma) == config.khoa_ma_ho_so(sua['ma']):
        da_co = None
    return {'ma': ma, 'thon': thon_ds, 'thon_mac_dinh': thon0, 'thieu': thieu, 'anh': co, 'canh_bao': _canh_bao_anh(co), 'da_co': da_co,
            'sua': sua}


@router.post('/luu-ho-so', dependencies=[Depends(_chi_che_do_may)])
def luu_ho_so(than: Luu, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Lưu vào hồ sơ: đơn đã ký → "<Mã> - GCN.pdf", trang CCCD → "<Mã> - GT.pdf" trong dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ cho Bước 4
    chế độ OCR đơn ĐKĐĐ (phiên ddk_<thôn>). Đang chạy việc → 423; thiếu mã xã / tờ / thửa / thôn / ảnh, thôn ngoài danh sách → 422; bấm lặp / hai tab → 423
    dang_khoa; trùng mã (sổ đơn đã lưu còn đơn cùng mã — _trung_so_don; thư mục đã có, mã đã OCR) → 409 trung_ma — không đè; PDF lỗi / không tách được → 422 loi_pdf; lỗi ghi file
    (đổi tên bị Windows từ chối, ổ đầy) → 423 file_dang_mo / 422 loi_ghi. Không ghi gì khi bị từ chối. Lưu / Lưu thay đổi xong tự điền
    Thông tin chủ còn trống của thửa cần quy chủ trong danh sách phân loại (_dien_chu): 'dien_chu' số thửa vừa điền, 'loi_chu' câu khi
    chưa ghi được (hồ sơ vẫn đã lưu); 'lech_chu' số thửa có Thông tin chủ khác họ tên trên đơn (bảng Đối chiếu chủ — 14/11/2026)."""
    dv.viec.can_ranh()
    mau, d = chuan_bi(than)
    _form(than)                                                # form quá lớn → 422 trước khi ghi gì
    ma, thon_ds, _, thieu = _kiem_luu(nc, mau, d)
    if thieu:
        raise _sai('ma', 'Chưa lưu được: ' + '; '.join(thieu) + '.')
    thon = dinh_danh.thon(than.thon, thon_ds, truong='thon')
    if not thon:
        raise _sai('thon', 'Chọn thôn của hồ sơ.')
    anh = anh_don(dv, than)
    co = {k: bool(anh.get(k)) for k in ('chu_ky', 'truoc', 'sau')}
    co_the = co['truoc'] or co['sau']
    if than.bo_sung and not co_the:
        raise _sai('don_id', 'Chưa có ảnh CCCD để bổ sung — chụp bằng điện thoại hoặc chọn file thẻ trước.')
    doc = dien(mau, gan_anh(d, anh))
    from core import don_phien
    so = so_don_cua(nc)
    if than.sua_id and than.bo_sung:
        raise _sai('bo_sung', 'Đang sửa đơn đã lưu — bấm Lưu thay đổi (không phải Bổ sung CCCD).')
    with dv.khoa.giu(f'nhap_don:luu:{dv.root}', cau='Đang lưu hồ sơ ở tab khác — chờ xong.'):
        from may_chu import chuyen
        if than.sua_id:
            return _luu_thay(than, nc, dv, so, mau, d, ma, thon, anh, co, co_the, doc)
        if than.bo_sung:                                       # 11/11/2026: hồ sơ đã lưu thiếu GT → chỉ thêm "<Mã> - GT.pdf" + cập nhật phiên
            try:
                da_co = _da_co(ma, [thon], nc.dd)
            except OSError as e:
                raise loi_os(e, 'Không kiểm được hồ sơ đã lưu') from None
            if not da_co:
                raise LoiApi(409, 'chua_luu', f'Hồ sơ {ma} chưa có trong thư mục đơn đã ký của thôn {thon} — bấm Lưu (không phải Bổ sung).')
            if da_co['co_gt']:
                raise LoiApi(409, 'da_co_gt', f'Hồ sơ {ma} đã có "{ma} - GT.pdf" — không đè; muốn thay CCCD thì mở đơn đó ở cột Theo ngày, '
                             'chụp lại rồi bấm Lưu thay đổi.')
            _, gt_pdf = tach(_pdf(DD.html_don(doc, ma)))
            if not gt_pdf:
                raise LoiApi(422, 'loi_pdf', 'PDF tạo ra thiếu trang CCCD — thử lại.')
            try:
                rel = DD.luu_gt(gt_pdf, ma, thon, nc.dd)
            except OSError as e:
                raise loi_os(e, 'Không ghi được file CCCD') from None
            try:
                phien = don_phien.bo_sung_gt(ma, thon, nc.dd, cccd_cua(dv, than))
                loi_phien = ''
            except don_phien.LoiGhiPhien as e:
                phien, loi_phien = None, f'Đã ghi "{ma} - GT.pdf" nhưng chưa cập nhật được phiên đơn ĐKĐĐ: {thong_bao.cau_loi(e)}'
            cu = so.tim_dau(lambda r: r.get('thon') == thon and config.khoa_ma_ho_so(r.get('ma') or '') == config.khoa_ma_ho_so(ma))
            if cu:                                             # sổ đơn đã lưu: giữ ảnh thẻ + kết quả đọc thẻ vừa bổ sung
                _ghi_so(lambda: so.cap_nhat(cu['id'], {'cccd': cccd_cua(dv, than)}, 'bo_sung_gt', anh={
                    **{loai: so.anh(cu['id'], loai) for loai in cu.get('anh') or []}, **{k: anh.get(k) for k in ('truoc', 'sau') if anh.get(k)}}))
            return {'ma': ma, 'thon': thon, 'duong_dan': rel, 'phien': phien, 'loi_phien': loi_phien, 'bo_sung': True, 'canh_bao': []}
        _trung_so_don(so, ma)                                  # sổ đơn còn đơn cùng mã → 409 chỉ cách sửa / xóa đúng
        try:                                                   # trùng → báo ngay, không chờ Edge dựng PDF 5–90 giây (luu_ho_so kiểm lại)
            ly_do = chuyen.kiem_trung(ma, thon, nc.dd, ddk=True)
        except OSError as e:                                   # không đọc được thư mục đơn đã ký của thôn / phiên OCR → câu, không 500
            raise loi_os(e, 'Không kiểm được hồ sơ trùng') from None
        if ly_do:
            raise LoiApi(409, 'trung_ma', thong_bao.cau_chuoi(ly_do))
        pdf = _pdf(DD.html_don(doc, ma))
        if co_the:                                             # có ảnh thẻ: trang cuối là trang CCCD → "<Mã> - GT.pdf"
            don_pdf, gt_pdf = tach(pdf)
            if not gt_pdf:
                raise LoiApi(422, 'loi_pdf', 'PDF tạo ra thiếu trang CCCD — thử lại.')
        else:                                                  # 11/11/2026: không thẻ vẫn lưu — chỉ GCN.pdf, GT bổ sung sau
            don_pdf, gt_pdf = pdf, None
        try:
            rel = DD.luu_ho_so(don_pdf, gt_pdf, ma, thon, nc.dd)
        except ValueError as e:
            raise LoiApi(409, 'trung_ma', thong_bao.cau_loi(e)) from None
        except OSError as e:
            raise loi_os(e, 'Không lưu được hồ sơ') from None
        # 11/11/2026: ghi thẳng kết quả vào phiên ddk_<thôn> (JSON + dòng Biểu 01 "Đã kiểm" + sổ theo dõi), không OCR lại, không rà soát
        # (core/don_phien). Lỗi ở đây không hủy hồ sơ vừa lưu: trả câu để trang báo, Bước 4 chế độ OCR đơn ĐKĐĐ sẽ OCR hồ sơ đó.
        try:
            phien = don_phien.ghi_phien(ma, thon, nc.dd, mau, d, cccd_cua(dv, than))
            loi_phien = ''
        except don_phien.LoiGhiPhien as e:
            phien, loi_phien = None, f'Đã lưu PDF nhưng chưa ghi được vào phiên đơn ĐKĐĐ: {thong_bao.cau_loi(e)} — chạy Bước 4 chế độ OCR đơn ĐKĐĐ cho thôn {thon}.'
        chu, loi_chu = _dien_chu(dv, nc, None, mau, d)
        ban_ghi = _ghi_so(lambda: so.tao({**_ban_ghi_moi(than, mau, d, ma, thon, rel, phien, dv), 'dien_chu': chu['dien_chu'] if chu else None},
                                         anh))
    return {'ma': ma, 'thon': thon, 'duong_dan': rel, 'phien': phien, 'loi_phien': loi_phien, 'bo_sung': False, 'canh_bao': _canh_bao_anh(co),
            'da_luu_id': ban_ghi, 'dien_chu': len(chu['dien']) if chu else 0, 'loi_chu': loi_chu, 'lech_chu': _lech_chu(dv, nc, mau, d)}


def _trung_so_don(so, ma, bo_qua_id=''):
    """12/11/2026: sổ đơn đã lưu còn đơn (chưa xóa) cùng mã → 409 trung_ma kèm cách làm đúng. chuyen.kiem_trung chỉ xét thư mục hồ sơ +
    JSON của phiên: xóa tay hai thư mục đó rồi lưu lại thì qua được, để lại hai đơn cùng mã và dòng báo cáo cũ còn "Đã kiểm" (mã
    CHUACOGIAY_07519_74_308 của Cẩm Lý, 12/11/2026). So mã bằng config.khoa_ma_ho_so, không kể thôn (một thửa một đơn); bo_qua_id: đơn
    đang sửa."""
    khoa = config.khoa_ma_ho_so(ma)
    try:
        cu = so.tim_dau(lambda r: r.get('id') != bo_qua_id and config.khoa_ma_ho_so(r.get('ma') or '') == khoa)
    except OSError as e:
        raise loi_os(e, 'Không kiểm được sổ đơn đã lưu') from None
    if cu:
        luc = str(cu.get('tao_luc') or '')
        luc = f'{luc[11:16]} ngày {SD.nhan_ngay(luc[:10])}' if len(luc) >= 16 else luc
        raise LoiApi(409, 'trung_ma', f'Thửa này đã có đơn {cu.get("ma") or ma} lưu lúc {luc} ở thôn {cu.get("thon") or "?"} — bấm đơn đó ở cột Theo '
                     'ngày để sửa rồi Lưu thay đổi, hoặc bấm chuột phải vào đơn đó → Xóa đơn rồi lưu lại. Đừng xóa thư mục hồ sơ bằng tay: dòng báo '
                     'cáo cũ sẽ còn lại và bị trùng.')


def _ghi_so(ham):
    """Ghi sổ đơn đã lưu sau khi hồ sơ đã nằm trong dữ liệu địa bàn: lỗi ghi sổ (ổ đầy, bị khóa) không làm hỏng lần lưu — trả '' (đơn
    không hiện ở cột Theo ngày; hồ sơ và dòng báo cáo vẫn đủ)."""
    try:
        return ham()['id']
    except OSError:
        return ''


def _luu_thay(than, nc, dv, so, mau, d, ma, thon, anh, co, co_the, doc):
    """Lưu THAY một đơn đã lưu (sua_id; bên gọi đã giữ khóa, đã kiểm việc đang chạy / thiếu / thôn): mã + thôn mới khác đơn cũ → kiểm
    trùng như đơn mới (409 trung_ma, chưa đổi gì); dựng PDF; dời thư mục hồ sơ cũ vào _cu_<giờ>/ của bản ghi (file đang mở → lỗi, chưa
    đổi gì); gỡ kết quả cũ khỏi phiên (Excel mở → 423, thư mục cũ trả về chỗ, chưa đổi gì); ghi hồ sơ mới + phiên như đơn mới (ghi hỏng
    → trả thư mục cũ về chỗ); cập nhật bản ghi (giữ id, ngày lưu đầu) kèm bộ ảnh hiện có của phiên đơn. Thông tin chủ đơn cũ đã tự điền
    đổi theo họ tên / thửa mới (_dien_chu). Mẫu đơn khác mẫu của đơn đã lưu → 422, chưa đổi gì (không chuyển loại đơn; bản ghi không
    ghi mẫu thì không kiểm)."""
    from core import don_phien
    from may_chu import chuyen
    cu = _ban_ghi(so, than.sua_id)
    if cu.get('mau') in DD.MAU and mau != cu['mau']:           # 12/11/2026: đơn đã lưu sửa được nội dung, không chuyển loại đơn
        raise _sai('mau', f'Đơn đã lưu là mẫu {DD.nhan_mau(cu["mau"])} — sửa được nội dung, không đổi được loại đơn. '
                          'Muốn đổi loại: xóa đơn này ở cột Theo ngày rồi nhập đơn mới.')
    ma_cu, thon_cu = cu.get('ma') or '', cu.get('thon') or ''
    cung = thon == thon_cu and config.khoa_ma_ho_so(ma) == config.khoa_ma_ho_so(ma_cu)
    if not cung:
        _trung_so_don(so, ma, bo_qua_id=than.sua_id)
        try:
            ly_do = chuyen.kiem_trung(ma, thon, nc.dd, ddk=True)
        except OSError as e:
            raise loi_os(e, 'Không kiểm được hồ sơ trùng') from None
        if ly_do:
            raise LoiApi(409, 'trung_ma', thong_bao.cau_chuoi(ly_do))
    pdf = _pdf(DD.html_don(doc, ma))
    if co_the:
        don_pdf, gt_pdf = tach(pdf)
        if not gt_pdf:
            raise LoiApi(422, 'loi_pdf', 'PDF tạo ra thiếu trang CCCD — thử lại.')
    else:
        don_pdf, gt_pdf = pdf, None
    tm_cu = _thu_muc_ho_so(ma_cu, thon_cu, nc.dd) if ma_cu else None
    da_doi = _doi_vao_cu(so, than.sua_id, tm_cu)               # file hồ sơ cũ đang mở → lỗi, chưa đổi gì
    try:
        go = _go_phien(ma_cu, thon_cu, nc.dd, GHI_CHU_SUA.format(luc=date.today().strftime('%d/%m/%Y'))) if ma_cu else []
    except LoiApi:
        _tra_ve(da_doi, tm_cu)                                 # bảng rà soát đang mở…: hồ sơ cũ về chỗ, chưa đổi gì
        raise
    try:
        rel = DD.luu_ho_so(don_pdf, gt_pdf, ma, thon, nc.dd)
    except (ValueError, OSError) as e:
        _tra_ve(da_doi, tm_cu)                                 # đơn cũ vẫn là hồ sơ hiện hành (kết quả phiên đã gỡ — bấm Lưu thay đổi lần nữa)
        if isinstance(e, ValueError):
            raise LoiApi(409, 'trung_ma', thong_bao.cau_loi(e)) from None
        raise loi_os(e, 'Không lưu được hồ sơ') from None
    try:
        phien = don_phien.ghi_phien(ma, thon, nc.dd, mau, d, cccd_cua(dv, than))
        loi_phien = ''
    except don_phien.LoiGhiPhien as e:
        phien, loi_phien = None, f'Đã lưu PDF nhưng chưa ghi được vào phiên đơn ĐKĐĐ: {thong_bao.cau_loi(e)} — chạy Bước 4 chế độ OCR đơn ĐKĐĐ cho thôn {thon}.'
    chu, loi_chu = _dien_chu(dv, nc, cu.get('dien_chu'), mau, d)
    moi = _ban_ghi_moi(than, mau, d, ma, thon, rel, phien, dv)
    if moi['form'] is None:
        moi.pop('form')                                        # trình duyệt không gửi form: giữ form đã lưu
    if chu:
        moi['dien_chu'] = chu['dien_chu']                      # chưa ghi được: giữ 'dien_chu' cũ để lần lưu sau còn đổi / trả lại
    _ghi_so(lambda: so.cap_nhat(than.sua_id, moi, 'sua', {'ma_cu': ma_cu, 'thon_cu': thon_cu, 'ma': ma, 'thon': thon,
                                                           'cu': da_doi.parent.name if da_doi is not None else '',
                                                           'phien_cu': [p['phien'] for p in go]}, anh=anh))
    return {'ma': ma, 'thon': thon, 'duong_dan': rel, 'phien': phien, 'loi_phien': loi_phien, 'bo_sung': False, 'canh_bao': _canh_bao_anh(co),
            'da_luu_id': than.sua_id, 'sua': True, 'dien_chu': len(chu['dien']) if chu else 0, 'loi_chu': loi_chu,
            'lech_chu': _lech_chu(dv, nc, mau, d)}


# ------------------------------------------------------------------------------------------------ mở thư mục (máy)
class MoThuMuc(BaseModel):
    don: Don | None = None                       # có: thư mục hồ sơ của đơn đang nhập; không: thư mục chứa mọi đơn đã lưu


@router.post('/mo-thu-muc', dependencies=[Depends(_chi_che_do_may)])
def mo_thu_muc(than: MoThuMuc, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """📂 Mở thư mục trong trình quản lý file của máy chạy máy chủ (chế độ máy). Thân có `don` (cả form như Lưu vào hồ sơ) → thư mục
    hồ sơ của đơn đang nhập, dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ (mã tính từ tờ / thửa như lúc lưu, tìm ở mọi thôn của địa bàn); chưa
    đủ mã → 422, chưa lưu → 404. Không có `don` → dau_vao/bieu_mau_da_ky/ — mỗi thôn một thư mục, trong đó mỗi hồ sơ một thư mục có
    "<Mã> - GCN.pdf" là đơn (để gửi đi in); chưa lưu đơn nào → 404. Không nhận đường dẫn từ trình duyệt."""
    if than.don is None:
        goc = nc.dd['INPUT_BIEU_MAU_DA_KY']
        if not goc.is_dir():
            raise LoiApi(404, 'khong_co', 'Chưa có đơn nào lưu vào hồ sơ — nhập đơn rồi bấm Lưu vào hồ sơ trước.')
        paths.mo_thu_muc(goc)
        return {'cau': 'Đã mở thư mục các đơn đã lưu: mỗi thôn một thư mục, đơn là file «<Mã> - GCN.pdf» trong thư mục từng hồ sơ.'}
    mau, d = chuan_bi(than.don)
    ma, thon_ds, _, thieu = _kiem_luu(nc, mau, d)
    if thieu or not ma:
        raise _sai('ma', 'Chưa biết mã hồ sơ của đơn đang nhập: ' + '; '.join(thieu or ['chưa có tờ bản đồ / số thửa']) + '.')
    try:
        tm = _thu_muc_da_luu(ma, thon_ds, nc.dd)
    except OSError as e:
        raise loi_os(e, 'Không kiểm được hồ sơ đã lưu') from None
    if not tm:
        raise LoiApi(404, 'khong_co', f'Hồ sơ {ma} chưa lưu — bấm Lưu vào hồ sơ trước.')
    paths.mo_thu_muc(tm[1])
    return {'cau': f'Đã mở thư mục hồ sơ {ma} (thôn {tm[0]}).'}


def cccd_cua(dv, than: Don):
    """Kết quả đọc thẻ CCCD của phiên đơn trong thân (mã QR trên thẻ: so, ho_ten, ngay_sinh, gioi_tinh, dia_chi, nguon — may_chu/don.KhoDon
    giữ nguyên dict của cccd.doc_the); không có phiên / ảnh → {}."""
    from may_chu import don as DON
    if not than.don_id or dv.kho.tren_kho():
        return {}
    try:
        return dict(kho_don(dv).doc(_id_don(than.don_id)).get('cccd') or {})
    except DON.KhongCoPhien:
        return {}
