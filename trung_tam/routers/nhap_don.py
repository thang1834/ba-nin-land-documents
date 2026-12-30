"""Trang Nhập đơn đăng ký trên bản web (GĐ9-3, docs/ban-web.md): máy chủ trung tâm dựng giấy thay máy chủ giao diện 8501 — bản web không
có 8501. Cùng khuôn với /api/nhap-don/* của 8501 (ui/api/routers/nhap_don.py) để trang dùng một cách gọi; quy tắc là mã chung:
ô form → core/nhap_don_form (chuan_bi, thong_bao), điền mẫu / thông báo / HTML / PDF → core/don_dang_ky (create_form, create_notice,
form_html, pdf_from_html, split_pdf, dossier_code). Mẫu Word là data/templates/word/ của gói mã máy chủ (dua_len.py gói kèm data/templates —
cùng mẫu với app). Kính gửi, địa danh dòng ký, mã xã, thôn theo địa bàn trong CSDL (don_dkdd.cau_hinh_cua), ngày làm đơn là hôm nay.

GET  /api/v1/dia-ban/{id}/nhap-don/mac-dinh?thon=   quyền xem — danh sách chọn của form (mẫu, loại đất, thời hạn, nguồn gốc, địa chỉ
                                                    thôn, gợi ý quy đổi tờ) như GET /api/nhap-don/mac-dinh
POST /api/v1/dia-ban/{id}/nhap-don/xem-truoc        quyền xem — {html, ten_file}: bản xem trước = bản in (đơn hoặc Thông báo — giay)
POST /api/v1/dia-ban/{id}/nhap-don/word             quyền xem — tệp .docx
GET  /api/v1/dia-ban/{id}/nhap-don/da-luu/{don}/word  quyền xem — .docx của một đơn đã lưu (form.than + chữ ký / thẻ đã lưu, ngày in
                                                    trên đơn) — mục Xuất Word (.docx) ở menu chuột phải cột Theo ngày (18/11/2026)
POST /api/v1/dia-ban/{id}/nhap-don/pdf              quyền xem — tệp PDF A4 (Chromium không giao diện, như Edge trên máy)
POST /api/v1/dia-ban/{id}/nhap-don/thua             quyền xem — tờ / thửa có trong danh sách phân loại Bước 1 không (dấu ✓ / ✗ cạnh ô)
POST /api/v1/dia-ban/{id}/nhap-don/phien            quyền sửa — {id?}: mở / nhận lại phiên đơn = đơn đang mở (don_mo) của người dùng
GET  /api/v1/dia-ban/{id}/nhap-don/phien?id=        quyền sửa — trạng thái phiên (xử lý ảnh mới điện thoại / trang gửi); đã đóng → 404;
                                                    có mặt thẻ chờ việc anh_don → thêm may_tho (máy thợ đang chạy nhận việc đó)
POST /api/v1/dia-ban/{id}/nhap-don/anh              quyền sửa — multipart don_id, loai (truoc | sau | chu_ky), qr (≤ 2 JPEG vùng mã QR cắt
                                                    từ ảnh gốc, đọc QR trước thẻ), tep (JPEG / PNG ≤ 25 MB;
                                                    thẻ CCCD nhận cả PDF quét — lấy trang đầu): ảnh chọn từ file hoặc Ký trên màn hình
                                                    → đơn đang mở → trạng thái phiên
POST /api/v1/dia-ban/{id}/nhap-don/dung-don         quyền sửa — dựng đơn để lưu (POST /dia-ban/{id}/don sau khi tải tệp lên theo
                                                    sha256): {ma, thon, thon_ds, mau, ho_ten, so_thua, canh_bao, ngay (ngày in trên
                                                    đơn), tep {don, cccd, chu_ky, truoc, sau} base64}; chi_kiem → chỉ mã + thôn + da_co
                                                    (đơn đã lưu cùng mã — sua_id: đơn đang sửa không tính; thiếu CCCD → nút Bổ sung
                                                    CCCD; mã đã OCR ở phiên nào → phien_ocr, Lưu bị từ chối); chu_ky (base64) + ngay: ký bù
POST /api/v1/dia-ban/{id}/nhap-don/mo-da-luu        quyền sửa — {id}: nạp một đơn đã lưu (don_dkdd, còn `da_luu`, có ô nhập đã giữ lúc lưu)
                                                    vào form để sửa, khuôn POST /api/nhap-don/da-luu/mo của 8501: {id, ma, thon, mau,
                                                    form, luu_luc, phien, co_chu_ky, ngay_don} + ma_khach, phien_ban (trang gửi lại ở
                                                    POST /dia-ban/{id}/don → cập nhật đúng đơn đó). Phiên = đơn đang mở MỚI chép sẵn chữ
                                                    ký + hai mặt thẻ đã lưu. Đơn điện thoại gửi (app Bá Nin Quét, chưa sửa trên máy
                                                    tính): bản ghi của app đổi sang ô nhập bằng core/nhap_don_form.form_dien_thoai, kèm
                                                    tu_dien_thoai + canh_bao (câu cho dải Đơn đã lưu: dựng lại đơn từ mẫu, giữ GT.pdf,
                                                    phần không đưa được vào form). Đơn đã chuyển vào OCR: mở được, kèm câu nhắc (Lưu
                                                    thay đổi gỡ kết quả OCR cũ, đơn về Đã lưu); đã hủy → 409
                                                    da_huy, không có ô nhập lẫn bản ghi app → 422 khong_co_form
GET  /api/v1/dia-ban/{id}/nhap-don/anh-the/{loai}?don_id=  quyền sửa — ảnh mặt thẻ (truoc | sau) ĐÃ cắt/nắn của một đơn đang mở
                                                    (tab Chỉ in CCCD 29/12/2026: xem trước/in trên trình duyệt; nhật ký xem giấy tờ)
POST /api/v1/dia-ban/{id}/nhap-don/chi-in-cccd/pdf  quyền sửa — {trang: [{don_id, truoc, sau}]}: PDF A4 Chỉ in CCCD, mỗi người
                                                    một trang hai mặt đúng cỡ thật, xoay/cắt theo chỉnh của trang
POST /api/v1/dia-ban/{id}/nhap-don/chi-in-cccd/gan  quyền sửa — {tu_don_id, den_don_id}: Lưu kèm người — chép hai mặt thẻ của
                                                    phiên Chỉ in CCCD sang đơn đang nhập ở form
POST /api/v1/dia-ban/{id}/nhap-don/luu-ho-so        quyền sửa — {id, phien_ban, don_id}: hộp Lưu vào hồ sơ đơn ĐKĐĐ (18/11/2026, như
                                                    POST /api/nhap-don/luu-ho-so của 8501): đơn VỪA lưu lên máy chủ (POST /dia-ban/{id}/don)
                                                    ghi thẳng vào phiên ddk_<thôn> — hồ sơ, dòng Biểu 01 "Đã kiểm", hồ sơ quét đơn ĐKĐĐ,
                                                    hẹn ghi sổ nền (trung_tam/don_phien.py) — rồi đơn thành Đã chuyển (không việc máy
                                                    thợ). Mã đã OCR / đã có trong hồ sơ quét → 409 trung_ma; máy thợ đang OCR phiên đó →
                                                    409 dang_ocr; đơn đã chuyển → 409 da_chuyen

Bản Rust (rust/crates/may_chu): mac-dinh (src/tuyen/nhap_don_mac_dinh.rs), xem-truoc, word, thua, da-luu/{don}/word (src/tuyen_ghi/
nhap_don_giay.rs — kèm pdf, in bằng Chromium ở src/tuyen_ghi/pdf_in.rs), phien GET / POST khi không còn ảnh phải xử lý (src/tuyen_ghi/nhap_don_phien.rs), mo-da-luu và dung-don
(src/tuyen_ghi/nhap_don_luu.rs), luu-ho-so (src/tuyen_ghi/nhap_don_ho_so.rs — cùng trung_tam/don_phien.py), anh khi mặt thẻ trình duyệt đã cắt sẵn (JPEG 1012 × 638) hay chữ ký (src/tuyen_ghi/nhap_don_anh.rs —
QR Rust, việc anh_don của máy thợ; GĐ5 F 02/12/2026), Chỉ in CCCD anh-the / chi-in-cccd/pdf / chi-in-cccd/gan (src/tuyen_ghi/nhap_don_chi_in.rs — chỉ bật bằng dòng đích danh
CHI_DICH_DANH, production vẫn Python; lượt gan chép thật nhường Python xử lý/đọc lại thẻ) — đổi ở đây thì đổi ở đó.

Dựng giấy không ghi gì vào CSDL hay kho tệp; form nằm trong thân POST (không lên URL), trả lời no-store, không ghi nhật ký nội dung.

Ảnh CCCD + chữ ký trên bản web (16/11/2026): phiên đơn của trang = đơn đang mở trong CSDL (routers/don_mo.py — điện thoại ghép bằng mã gửi
ảnh gốc vào đó, như trong app). Trong app, máy tính tải ảnh gốc về xử lý; trên web MÁY CHỦ xử lý bằng đúng mã đó: may_chu/don.KhoDon
(cắt thẻ, nắn phẳng, đọc QR / chữ in, chuẩn hóa chữ ký) trong thư mục <kho tệp>/../don_web/_don/<id đơn 16 hex>/ — ảnh đã xử lý chỉ nằm
đó (không vào kho tệp, không sao lưu), dọn sau 24 giờ như phiên đơn trên máy. Mỗi lần hỏi phiên / nạp ảnh / dựng giấy: ảnh gốc chưa xử lý
(sha256 khác ket_qua) thì xử lý rồi ghi ket_qua (điện thoại hiện "cắt được thẻ", họ tên đọc được). Ảnh chép từ đơn đã lưu (mo-da-luu) là
ảnh ĐÃ xử lý: ket_qua đánh dấu `san` → chép thẳng vào thư mục xử lý (KhoDon.load_ready), không cắt / chuẩn hóa lại. Thân xem trước / Word / PDF / dựng đơn
mang don_id (id đơn đang mở) → chèn chữ ký + trang CCCD như 8501. PDF: mỗi lúc tối đa PDF_CUNG_LUC
trình duyệt chạy (máy 2 OCPU); máy chủ chưa cài trình duyệt → 503 thieu_trinh_duyet (trien_khai/cai_dat.sh cài Chromium + phông)."""

import base64
import threading
from datetime import date, datetime

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.requests import Request

from trung_tam import cap_dia_ban
from trung_tam import don_phien as DPT
from trung_tam import dong_bo, lich_su, nhat_ky
from trung_tam import giai_ma as GM
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import tai_len as TL
from trung_tam import tiep_nhan as TN
from trung_tam.csdl import PHIEN, nha
from trung_tam.dau_tep import dau_ten_file
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.kho_tep import KhongCoTep
from trung_tam.loi import DU_LIEU_DOI, DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.routers import don_dkdd as DK
from trung_tam.routers import don_mo as DM
from trung_tam.routers.don_dkdd import cau_hinh_cua, co_gt, ma_da_ocr
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
KHONG_LUU = {'Cache-Control': 'private, no-store'}
PDF_CUNG_LUC = 2                        # trình duyệt in PDF chạy cùng lúc (mỗi lần ~1–3 s, vài trăm MB bộ nhớ)
PDF_CHO_GIAY = 60                       # chờ chỗ trống quá lâu → 503 ban
_PDF = threading.BoundedSemaphore(PDF_CUNG_LUC)
THU_MUC_DON_WEB = 'don_web'            # cạnh thư mục kho tệp: ảnh đã xử lý của đơn đang mở trên bản web
CAU_THIEU_TRINH_DUYET = ('Máy chủ chưa cài trình duyệt để tạo PDF — nhờ quản trị viên chạy lại bước cài đặt máy chủ. Tạm thời bấm In '
                         'rồi chọn máy in "Lưu dưới dạng PDF".')


def loi():
    """→ (core.don_dang_ky, core.nhap_don_form, core.thong_bao) — mã dùng chung với giao diện trên máy (RS.loi nạp sys.path ui/ + scripts/)."""
    RS.loi()
    from core import don_dang_ky, nhap_don_form, thong_bao
    return don_dang_ky, nhap_don_form, thong_bao


_, _F, _ = loi()


class DonWeb(_F.DonForm):
    """Thân xem trước / Word / PDF: mẫu, ô nhập, giấy (don / tb), ô Thông báo, phiên đơn — như Don của 8501; don_id = id đơn đang mở."""
    don_id: str = Field('', max_length=40)
    don_rev: int = 0                                # chỉ để thân đổi khi có ảnh mới (trang lấy lại bản xem trước)


class PhienVao(BaseModel):
    id: str = Field('', max_length=40)


class MoDaLuuVao(BaseModel):
    id: str = Field(min_length=1, max_length=40)    # id đơn đã lưu (don_dkdd)


class DungDonWeb(DonWeb):
    thon: str = Field('', max_length=120)
    ngay: str = Field('', max_length=10)            # ngày trên đơn (ký bù giữ ngày lưu đơn) — '' = hôm nay
    chu_ky: str = Field('', max_length=8_000_000)   # ảnh chữ ký (base64): ký bù bằng chữ ký điện thoại gửi máy chủ
    chi_kiem: bool = False                          # chỉ mã + thôn (hộp Lưu lên máy chủ), không dựng PDF
    sua_id: str = Field('', max_length=40)          # đơn đã lưu đang sửa: không tính là đơn trùng mã (da_co của chi_kiem)


# ------------------------------------------------------------------------------------------------------------ dùng chung
def _sai(truong, cau):
    return LoiApi(422, DU_LIEU_SAI, cau, truong=truong)


def _dia_ban(phien, ai, id_, can):
    db = phien.get(M.DiaBan, id_)
    if db is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, can)
    return db


def _thon(phien, db):
    return [t for t in phien.execute(select(M.Thon.ten).where(M.Thon.dia_ban_id == db.id).order_by(M.Thon.thu_tu, M.Thon.id)).scalars() if t]


def _noi(phien, db):
    """(Kính gửi, địa danh dòng ký, cấu hình app) theo địa bàn trong CSDL — thay địa bàn đang chọn của máy (default_addressee,
    default_place); xã chưa có địa chỉ 2 cấp → Kính gửi giữ chữ sẵn trong mẫu (như app)."""
    DD = loi()[0]
    ch = cau_hinh_cua(phien, db)
    return DD.default_addressee(new_locality=ch.get('xa_moi') or ''), ch.get('xa') or db.ten_xa, ch


def _chuan_bi(than, kinh_gui, dia_danh):
    _, F, _ = loi()
    try:
        mau, d = F.chuan_bi(than)
    except F.LoiForm as e:
        raise _sai(e.truong, str(e)) from None
    d.update(kinh_gui=kinh_gui, dia_danh=dia_danh)
    return mau, d


def _dien(mau, d):
    """create_form; mọi lỗi của mẫu → 422 mau_loi (như dien() của 8501), không 500."""
    DD, _, TB = loi()
    try:
        return DD.create_form(mau, d)
    except Exception as e:  # noqa: BLE001 — mẫu hỏng / thiếu ô: câu tiếng Việt, không lộ lỗi thư viện
        raise LoiApi(422, 'mau_loi', f'Không điền được mẫu đơn: {TB.message_from_error(e)} — nhờ quản trị viên kiểm ba mẫu Word của máy chủ.') from None


def _giay(phien, db, than, anh=None):
    """(Document, tên file .docx, có phải thông báo) của giấy đang xem — đơn (kèm chữ ký + trang CCCD của phiên `anh`), hoặc Thông báo
    kết quả đăng ký dựng từ cùng các ô (không ảnh)."""
    DD, F, TB = loi()
    kinh_gui, dia_danh, _ = _noi(phien, db)
    mau, d = _chuan_bi(than, kinh_gui, dia_danh)
    if than.documents == 'tb':
        try:
            tb = F.thong_bao(than)
        except F.LoiForm as e:
            raise _sai(e.truong, str(e)) from None
        try:
            doc = DD.create_notice(mau, d, tb)
        except Exception as e:  # noqa: BLE001 — như _dien
            raise LoiApi(422, 'mau_loi', f'Không dựng được thông báo: {TB.message_from_error(e)}') from None
        return doc, DD.notice_filename(mau, d), True
    return _dien(mau, F.gan_anh(d, anh)), DD.form_filename(mau, d), False


# ------------------------------------------------------------------------------------------------------------ phiên đơn (ảnh)
def _kho_don(request):
    """KhoDon của máy chủ cho đơn đang mở trên bản web; máy chủ chưa có kho tệp → 503."""
    kho = request.app.state.kho_tep
    if kho is None:
        raise LoiApi(503, 'chua_cau_hinh', 'Máy chủ chưa cấu hình kho tệp — báo quản trị viên.')
    return kho, TN.mod('don').KhoDon(Path(kho.goc).parent / THU_MUC_DON_WEB)


def _kid(d):
    return f'{d.id:016x}'


def _id_don(chuoi, truong='don_id'):
    if not chuoi.isdigit() or len(chuoi) > 18:
        raise _sai(truong, 'Mã đơn điện thoại không hợp lệ — tải lại trang (F5).')
    return int(chuoi)


def _don_dang_mo(phien, db_id, id_, khoa=False):
    """Đơn đang mở `id_` ở địa bàn db_id (người gọi đã kiểm quyền sửa — của ai cũng được từ 27/11/2026), chưa đóng; không có → None."""
    cau = select(M.DonMo).where(M.DonMo.id == id_, M.DonMo.dia_ban_id == db_id, M.DonMo.dong_luc.is_(None))
    return phien.execute(cau.with_for_update() if khoa else cau).scalar()


def _xu_ly(phien, kho, kd, d, qr=None):
    """Ảnh gốc của đơn đang mở `d` chưa xử lý (sha256 khác ket_qua, hay thư mục xử lý đã dọn) → KhoDon.save_image như app máy tính; ảnh đã
    gỡ khỏi đơn → gỡ khỏi phiên. Có đổi thì ghi ket_qua (cùng khuôn PUT /don-mo/{id}/ket-qua — điện thoại hiện) → phiên KhoDon.
    Hai lượt cùng đơn đi lần lượt nhờ khóa HÀNG đơn trong CSDL (giữ tới commit), không khóa Python: lối ghi đơn (nap_anh, mo_phien,
    điện thoại gửi ảnh) khóa hàng trước rồi mới tới đây — khóa Python lấy sau khóa hàng ở lối này mà trước khóa hàng ở lối kia thì
    kẹt chéo PostgreSQL không thấy, giữ luôn khóa sự kiện chung → cả máy chủ treo (20/11/2026)."""
    DON, ANH, cccd = TN.mod('don'), TN.mod('anh'), TN.mod('cccd')
    TB = loi()[2]
    kid = _kid(d)
    phien.execute(select(M.DonMo).where(M.DonMo.id == d.id).with_for_update().execution_options(populate_existing=True))
    kd.ensure(kid)
    p = kd.doc(kid)
    kq = {k: v for k, v in ((d.ket_qua or {}).get('anh') or {}).items() if k in (d.anh or {})}
    doi = False
    for loai in DON.LOAI:
        goc = (d.anh or {}).get(loai)
        if not goc:
            if loai in p['anh']:
                p, doi = kd.delete_image(kid, loai), True
            continue
        x = kq.get(loai) or {}
        if x.get('sha256') == goc['sha256'] and (loai in p['anh'] or x.get('loi')):
            continue
        try:
            raw = kho.mo(goc['sha256']).read_bytes()
        except KhongCoTep:
            continue
        if x.get('san') and x.get('sha256') == goc['sha256']:
            # ảnh đã xử lý chép từ đơn đã lưu (mo-da-luu; hoặc thư mục xử lý vừa bị dọn): chép thẳng, không cắt / chuẩn hóa lại
            p = kd.load_ready(kid, {loai: raw}, (d.ket_qua or {}).get('cccd'))
            if loai not in p['anh']:                # tệp không mở được như ảnh: ghi lỗi, không thử lại mỗi lần hỏi
                kq[loai], doi = {'sha256': goc['sha256'], 'cat': False, 'canh_bao': ['Ảnh đã lưu của đơn không mở được — chọn lại ảnh.'],
                                 'loi': True}, True
            continue
        try:
            p = kd.save_image(kid, loai, raw, image_qr=(qr or {}).get(loai) or ())
            a = p['anh'][loai]
            kq[loai] = {'sha256': goc['sha256'], 'cat': bool(a.get('cat')), 'canh_bao': list(a.get('canh_bao') or [])}
        except (ANH.AnhHong, ANH.AnhKhongHopLe, ANH.AnhQuaLon, cccd.ChuaKy, ValueError, OSError) as e:
            if loai in p['anh']:
                p = kd.delete_image(kid, loai)
            kq[loai] = {'sha256': goc['sha256'], 'cat': False, 'canh_bao': [TB.message_from_error(e)], 'loi': True}
        doi = True
    if doi:
        dk = phien.execute(select(M.DonMo).where(M.DonMo.id == d.id).with_for_update()).scalar()
        moi = {k: v for k, v in kq.items() if ((dk.anh or {}).get(k) or {}).get('sha256') == v['sha256']}
        c = p.get('cccd') or {}
        # giữ cả ngày sinh, giới tính, thường trú: POST /don giữ kết quả đọc kèm đơn (form.cccd — điện thoại vẫn chỉ nhận so / ho_ten / nguon: DM.gon)
        dk.ket_qua = {**(dk.ket_qua or {}), 'anh': moi, 'cccd': {k: str(c.get(k) or '') for k in DK.O_THE}}
        DM._sua(phien, dk)
    return p


def _tt(phien, ai, d, p):
    """Trạng thái phiên cho trang (khuôn /api/nhap-don/dien-thoai/phien của 8501): id = id đơn đang mở, rev = phiên bản của nó. Đơn mới
    nhất của NGƯỜI MỞ đơn (điện thoại của người đó gửi ảnh vào — routers/don_mo.dang_mo), không phải của người đang xem."""
    g = {**TN.mod('don').gon(p), 'id': str(d.id), 'rev': d.phien_ban}
    moi_nhat = phien.execute(select(M.DonMo.id).where(M.DonMo.dia_ban_id == d.dia_ban_id, M.DonMo.nguoi_dung_id == d.nguoi_dung_id,
                                                      M.DonMo.dong_luc.is_(None))
                             .order_by(M.DonMo.mo_luc.desc(), M.DonMo.id.desc()).limit(1)).scalar()
    tt = loi()[1].trang_thai_phien(g, moi_nhat == d.id)
    if any(v.get('cho') for v in g['anh'].values()):
        # mặt thẻ chờ việc anh_don: có máy thợ nào sẽ đọc chữ in không (câu nhắc của trang khác nhau) — như cửa Rust
        from trung_tam import may_tho as MT
        tt['may_tho'] = MT.co_may_tho_nhan(phien, 'anh_don')
    return tt


def _trang_thai(phien, ai, d, p):
    return JSONResponse(_tt(phien, ai, d, p), headers=KHONG_LUU)


def _anh_cua(phien, request, ai, db, don_id):
    """{loại: bytes ảnh đã xử lý} của đơn đang mở trong thân (chưa có / đã đóng / không có quyền sửa → {}: bản dựng như đơn chưa có ảnh)."""
    if not don_id:
        return {}
    id_ = _id_don(don_id)
    if not kiem_quyen_sua(phien, ai, db.id):
        return {}
    d = _don_dang_mo(phien, db.id, id_)
    if d is None:
        return {}
    kho, kd = _kho_don(request)
    p = _xu_ly(phien, kho, kd, d)
    return {loai: b for loai in p['anh'] if (b := kd.anh(_kid(d), loai))}


def kiem_quyen_sua(phien, ai, db_id):
    """Người dùng có quyền sửa địa bàn không (đơn đang mở chỉ người có quyền sửa tạo được) — không ném lỗi."""
    try:
        kiem_quyen(phien, ai, db_id, 'sua')
    except LoiApi:
        return False
    return True


def _html(doc, tieu_de, la_tb):
    return loi()[0].form_html(doc, tieu_de, font='Times New Roman' if la_tb else None)


def _pdf(h):
    """HTML → PDF bằng Chromium không giao diện (DD.pdf_from_html), tối đa PDF_CUNG_LUC lần cùng lúc."""
    DD, _, TB = loi()
    if not DD.find_browser():
        raise LoiApi(503, 'thieu_trinh_duyet', CAU_THIEU_TRINH_DUYET)
    if not _PDF.acquire(timeout=PDF_CHO_GIAY):
        raise LoiApi(503, 'ban', 'Máy chủ đang tạo nhiều PDF cùng lúc — thử lại sau ít phút.')
    try:
        return DD.pdf_from_html(h)
    except DD.PdfError as e:
        raise LoiApi(422, 'loi_pdf', TB.message_from_error(e)) from None
    except OSError as e:
        raise LoiApi(422, 'loi_pdf', f'Không tạo được PDF: {TB.message_from_error(e)}') from None
    finally:
        _PDF.release()


def _tai(noi_dung, kieu, ten, du_phong):
    # tên có chữ người dùng gõ (họ tên chủ đơn): header qua dau_ten_file như mọi tuyến tệp (#1033) —
    # filename= ASCII bỏ dấu giữ chữ + bỏ nháy/gạch chéo ngược/ký tự điều khiển (trước đây lọc
    # encode('ascii','ignore') xóa hẳn chữ có dấu), filename*=UTF-8'' quote giữ nguyên tên hiển thị;
    # tên toàn ký tự bị lọc thì filename= là du_phong (Don_dang_ky.*/Thong_bao.*).
    return Response(noi_dung, media_type=kieu, headers={
        **KHONG_LUU, 'Content-Disposition': dau_ten_file(ten, 'attachment', du_phong)})


# ------------------------------------------------------------------------------------------------------------ tuyến
@router.get('/dia-ban/{id_}/nhap-don/mac-dinh')
def mac_dinh(id_: int, thon: str = Query('', max_length=120), ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Danh sách chọn của form theo địa bàn — khuôn GET /api/nhap-don/mac-dinh của 8501. dien_thoai False: bản web chưa nhận ảnh điện
    thoại vào bản dựng; dia_chi_mac_dinh: địa chỉ 2 cấp của `thon` (thôn đang chọn ở thanh bên), '' khi cả xã / thôn lạ."""
    db = _dia_ban(phien, ai, id_, 'xem')
    DD, _, _ = loi()
    cfg = TN.loi()[0]
    _, _, ch = _noi(phien, db)
    ds_thon, dia_chi = _thon(phien, db), RS.dia_chi_thon(phien, db)
    khoa = cfg.normalize_tdp(thon or '')
    mac = next((dc for t, dc in zip(ds_thon, dia_chi) if khoa and cfg.normalize_tdp(t) == khoa), '') if len(ds_thon) == len(dia_chi) else ''
    xa_moi = ch.get('xa_moi') or ''
    return JSONResponse({
        'dia_ban': db.ma, 'mau': [{'ma': m, 'nhan': DD.form_label(m)} for m in DD.FORM_TYPES], 'hom_nay': TN.hom_nay().isoformat(),  # ngày Việt Nam, không theo múi giờ máy chủ (hosted UTC lệch 00–07h — Kiểm tổng #761)
        'dia_chi_thon': dia_chi, 'dia_chi_mac_dinh': mac,
        'loai_dat': {m: [[ma, ten] for ma, ten in DD.land_types(m)] for m in DD.FORM_TYPES},
        'loai_dat_mac_dinh': {m: DD.default_land_type(m, new_locality=xa_moi) or '' for m in DD.FORM_TYPES},
        'thoi_han': list(DD.TERM_OPTIONS), 'nguon_goc': list(DD.ORIGIN_OPTIONS), 'giay_to_mac_dinh': ['CCCD', '', ''], 'dien_thoai': False,
        'goi_y_to': DD.sheet_conversion_hint(ch.get('quy_doi_to'), db.ma)}, headers=KHONG_LUU)


@router.post('/dia-ban/{id_}/nhap-don/xem-truoc')
def xem_truoc(id_: int, than: DonWeb, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Bản xem trước = bản in: HTML của form_html dựng từ chính file Word đã điền (kèm chữ ký + trang CCCD của phiên); tiêu đề = tên file
    bỏ .docx."""
    db = _dia_ban(phien, ai, id_, 'xem')
    doc, ten, la_tb = _giay(phien, db, than, _anh_cua(phien, request, ai, db, than.don_id))
    return JSONResponse({'html': _html(doc, ten.removesuffix('.docx'), la_tb), 'ten_file': ten}, headers=KHONG_LUU)


@router.post('/dia-ban/{id_}/nhap-don/word')
def word(id_: int, than: DonWeb, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    db = _dia_ban(phien, ai, id_, 'xem')
    doc, ten, la_tb = _giay(phien, db, than, _anh_cua(phien, request, ai, db, than.don_id))
    return _tai(loi()[0].docx_bytes(doc), loi()[0].MIME_DOCX, ten, 'Thong_bao.docx' if la_tb else 'Don_dang_ky.docx')


@router.get('/dia-ban/{id_}/nhap-don/da-luu/{don_id}/word')
def word_da_luu(id_: int, don_id: int, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Xuất Word (.docx) của một đơn đã lưu (18/11/2026 — người dùng: "chuột phải vào từng đơn để xuất file thủ công, bỏ nút xuất file ở
    trên này đi"): dựng lại từ thân đã giữ lúc lưu (form.than) kèm chữ ký + hai mặt thẻ đã lưu, ngày in trên đơn = form.ngay_don (không
    có → ngày lưu). Đơn của người khác cùng địa bàn xuất được (24/11/2026 — có nhật ký tai_ve từ 27/11/2026); đơn điện thoại gửi chưa sửa
    trên máy tính (không có form.than) → 422 khong_co_form."""
    db = _dia_ban(phien, ai, id_, 'xem')
    don = phien.execute(select(M.DonDkdd).where(M.DonDkdd.id == don_id, M.DonDkdd.dia_ban_id == id_)).scalar()
    if don is None or don.trang_thai == 'huy':
        raise LoiApi(404, KHONG_CO, 'Không có đơn này (có thể đã bị xóa).')
    luu = (don.form or {}).get('than')
    if not isinstance(luu, dict) or not luu.get('mau'):
        raise LoiApi(422, 'khong_co_form', 'Đơn này lưu không kèm nội dung form (đơn điện thoại gửi) — không dựng được Word; xem PDF đơn, '
                                          'hoặc sửa đơn rồi lưu lại để có nội dung form.')
    DD, F, _ = loi()
    try:
        than = DonWeb(mau=luu['mau'], du_lieu=luu.get('du_lieu') or {})
    except ValueError:
        raise LoiApi(422, 'khong_co_form', 'Nội dung form đã lưu của đơn này không đọc được — xem PDF đơn.') from None
    kinh_gui, dia_danh, _ = _noi(phien, db)
    mau, d = _chuan_bi(than, kinh_gui, dia_danh)
    try:
        d['ngay'] = date.fromisoformat(str((don.form or {}).get('ngay_don') or ''))
    except ValueError:
        d['ngay'] = don.ngay_luu
    kho = request.app.state.kho_tep
    anh = {}
    for loai, cot in ANH_DA_LUU.items():
        tid = getattr(don, cot)
        if tid and kho is not None:
            try:
                anh[loai] = kho.mo(phien.get(M.Tep, tid).sha256).read_bytes()
            except KhongCoTep:
                pass
    doc = _dien(mau, F.gan_anh(d, anh))
    if don.nguoi_dung_id != ai.nguoi.id:                      # đơn của người khác: ai tải, lúc nào (27/11/2026)
        nhat_ky.ghi(phien, ai, 'tai_ve', DK.DOI_TUONG, don.id, sau={'ma': don.ma, 'tep': 'Word'}, dia_ban_id=id_)
    return _tai(DD.docx_bytes(doc), DD.MIME_DOCX, DD.form_filename(mau, d), 'Don_dang_ky.docx')


@router.post('/dia-ban/{id_}/nhap-don/pdf')
def pdf(id_: int, than: DonWeb, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Một file A4 giống hệt bản in (đơn + trang CCCD khi có)."""
    db = _dia_ban(phien, ai, id_, 'xem')
    doc, ten, la_tb = _giay(phien, db, than, _anh_cua(phien, request, ai, db, than.don_id))
    ten_pdf = ten.removesuffix('.docx') + '.pdf'
    return _tai(_pdf(_html(doc, ten_pdf.removesuffix('.pdf'), la_tb)), 'application/pdf', ten_pdf, 'Thong_bao.pdf' if la_tb else 'Don_dang_ky.pdf')


@router.post('/dia-ban/{id_}/nhap-don/dung-don')
def dung_don(id_: int, than: DungDonWeb, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Dựng đơn để lưu lên máy chủ — như POST /api/nhap-don/dung-don của 8501: mã hồ sơ (mã xã + tờ + thửa), thôn (theo địa chỉ thửa
    khi không chọn), PDF đơn tách "<Mã> - GCN.pdf" / "<Mã> - GT.pdf" (trang CCCD, khi phiên có thẻ); ảnh chữ ký / hai mặt thẻ đã xử lý của
    phiên để trang tải lên theo sha256. Thiếu mã xã / tờ / thửa / thôn → 422. Không ghi gì."""
    db = _dia_ban(phien, ai, id_, 'sua')
    DD, _, TB = loi()
    from ocr import don_dkdd
    kinh_gui, dia_danh, ch = _noi(phien, db)
    mau, d = _chuan_bi(than, kinh_gui, dia_danh)
    cfg = TN.loi()[0]
    thon_ds, dia_chi_ds = _thon(phien, db), RS.dia_chi_thon(phien, db)
    ds = DD.entered_parcels(d) if mau == 'nnN' else []
    dc0 = ds[0].get('dia_chi') if ds else d.get('dia_chi_thua')
    thon0 = dict(zip(dia_chi_ds, thon_ds)).get(dc0 or '', '')
    ma_xa = db.ma_xa or ch.get('ma_xa') or ''
    ma = DD.dossier_code(mau, d, ma_xa)
    thieu = [] if ma_xa else ['Địa bàn chưa khai mã xã — nhờ quản trị viên khai mã xã của địa bàn trên máy chủ']
    thieu += [] if ma or not ma_xa else ['Chưa có tờ bản đồ / số thửa' + (' ở dòng đầu bảng thửa' if mau == 'nnN' else '')]
    if ma and not don_dkdd.la_ma_ddk(ma):
        thieu.append(f'Mã {ma} không hợp lệ — tờ bản đồ và số thửa chỉ gồm chữ số (tối đa 5, có thể thêm một chữ cái), ví dụ tờ 23 thửa 67')
    thieu += [] if thon_ds else [f'Địa bàn chưa có danh sách {cap_dia_ban.thon(db)} — nhờ quản trị viên khai danh sách {cap_dia_ban.thon(db)} trên máy chủ']
    if thieu:
        raise _sai('ma', 'Chưa lưu được: ' + '; '.join(thieu) + '.')
    chon = cfg.nfc(than.thon or thon0)
    thon = next((t for t in thon_ds if cfg.normalize_tdp(t) == cfg.normalize_tdp(chon)), None) if chon else ''
    if thon is None:
        raise _sai('thon', f'{cap_dia_ban.thon_dau(db)} "{chon}" không có trong danh sách {cap_dia_ban.thon(db)} của địa bàn.')
    anh = _anh_cua(phien, request, ai, db, than.don_id)
    if than.chu_ky:
        ANH, cccd = TN.mod('anh'), TN.mod('cccd')
        try:
            anh['chu_ky'] = cccd.normalize_signature(base64.b64decode(than.chu_ky, validate=True))
        except ANH.AnhQuaLon as e:
            raise LoiApi(413, 'anh_qua_lon', TB.message_from_error(e)) from None
        except (cccd.ChuaKy, ValueError, ANH.AnhHong, ANH.AnhKhongHopLe) as e:
            raise LoiApi(422, 'anh_hong', TB.message_from_error(e)) from None
    co = {k: bool(anh.get(k)) for k in ('chu_ky', 'truoc', 'sau')}
    canh_bao = loi()[1].canh_bao_anh(co)
    if than.sua_id and not (co['truoc'] or co['sau']):
        # sửa đơn đã lưu đã có "GT.pdf" (đơn điện thoại gửi: không có ảnh thẻ để nạp lại): lưu không gửi GT mới nên GT cũ giữ nguyên
        sd = phien.execute(select(M.DonDkdd).where(M.DonDkdd.id == _id_don(than.sua_id, 'sua_id'), M.DonDkdd.dia_ban_id == db.id)).scalar()
        if sd is not None and co_gt(sd):
            canh_bao = [c for c in canh_bao if c != loi()[1].CANH_BAO_THE]
    if than.chi_kiem:
        return JSONResponse({'ma': ma, 'thon': thon, 'thon_ds': thon_ds, 'canh_bao': canh_bao,
                             'da_co': _da_co(phien, ai, db.id, ma, than.sua_id)}, headers=KHONG_LUU)
    if not thon:
        raise _sai('thon', f'Chọn {cap_dia_ban.thon(db)} của hồ sơ.')
    if than.ngay:
        try:
            d['ngay'] = date.fromisoformat(than.ngay)
        except ValueError:
            raise _sai('ngay', 'Ngày trên đơn không hợp lệ.') from None
    pdf_ = _pdf(DD.form_html(_dien(mau, loi()[1].gan_anh(d, anh)), ma))
    if co['truoc'] or co['sau']:
        don_pdf, gt_pdf = _tach(pdf_)
        if not gt_pdf:
            raise LoiApi(422, 'loi_pdf', 'PDF tạo ra thiếu trang CCCD — thử lại.')
    else:
        don_pdf, gt_pdf = pdf_, None

    def b64(b):
        return base64.b64encode(b).decode() if b else None
    return JSONResponse({'ma': ma, 'thon': thon, 'thon_ds': thon_ds, 'mau': mau, 'ho_ten': ' '.join(str(d.get('ho_ten') or '').split()),
                         'so_thua': len(ds) if mau == 'nnN' else 1, 'canh_bao': canh_bao,
                         'ngay': (d.get('ngay') or TN.hom_nay()).isoformat(),      # ngày in trên đơn vừa dựng (trang giữ kèm đơn: form.ngay_don)
                         'tep': {'don': b64(don_pdf), 'cccd': b64(gt_pdf), **{k: b64(anh.get(k)) for k in ('chu_ky', 'truoc', 'sau')}}},
                        headers=KHONG_LUU)


def _da_co(phien, ai, db_id, ma, sua_id):
    """Đơn đã lưu (chưa hủy) cùng mã ở địa bàn — hộp Lưu lên máy chủ báo trước (lưu đơn mới trùng mã thì POST /dia-ban/{id}/don từ chối
    409 trung_ma), như `da_co` của POST /api/nhap-don/luu-ho-so/kiem trên máy: {id, thon, ho_ten, ngay (dd/mm/yyyy), co_gt, trang_thai,
    phien_ban}; đơn đó còn `da_luu` mà thiếu CCCD → trang hiện nút Bổ sung CCCD (POST /don/{id}/bo-sung-cccd). sua_id: đơn đã lưu đang
    sửa — chính nó không tính. Không có → None. Đơn đó của người khác cùng địa bàn: trả đủ như đơn của mình (24/11/2026 — cùng địa
    bàn xem và sửa đơn của nhau; trước đó chỉ ngày + trạng thái kèm `cua_nguoi_khac`). Không có đơn mà mã
    đã OCR ở phiên nào của địa bàn (18/11/2026 — như chuyen.kiem_trung ddk=True trên máy)
    → {'id': 0, …, 'trang_thai': 'da_ocr', 'phien_ocr': [mã phiên]} — Lưu sẽ bị từ chối; đơn đang sửa giữ mã cũ thì không tính."""
    config, ingest = TN.loi()[:2]
    khoa = config.dossier_code_key(ingest.ma_tu_thu_muc(ma) or ma)
    cau = select(M.DonDkdd).where(M.DonDkdd.dia_ban_id == db_id, M.DonDkdd.khoa_ma == khoa, M.DonDkdd.trang_thai != 'huy')
    sua = _id_don(sua_id, 'sua_id') if sua_id else None
    if sua:
        cau = cau.where(M.DonDkdd.id != sua)
    d = phien.execute(cau.order_by(M.DonDkdd.id.desc()).limit(1)).scalar()
    if d is None:
        if sua and phien.execute(select(M.DonDkdd.khoa_ma).where(M.DonDkdd.id == sua, M.DonDkdd.dia_ban_id == db_id)).scalar() == khoa:
            return None
        da_ocr = ma_da_ocr(phien, db_id, khoa)
        return {'id': 0, 'thon': '', 'ho_ten': '', 'ngay': '', 'co_gt': True, 'trang_thai': 'da_ocr', 'phien_ban': 0,
                'phien_ocr': da_ocr} if da_ocr else None
    return {'id': d.id, 'thon': d.thon, 'ho_ten': d.ho_ten, 'ngay': d.ngay_luu.strftime('%d/%m/%Y'), 'co_gt': co_gt(d),
            'trang_thai': d.trang_thai, 'phien_ban': d.phien_ban}


def _tach(pdf_):
    """DD.split_pdf: trang đơn / trang CCCD; PDF trình duyệt tạo ra mà không đọc được → 422 loi_pdf (như tach của 8501)."""
    from pypdf.errors import PyPdfError
    DD, _, TB = loi()
    try:
        return DD.split_pdf(pdf_)
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise LoiApi(422, 'loi_pdf', f'PDF tạo ra không tách được trang CCCD — thử lại ({TB.message_from_error(e)}).') from None


# ------------------------------------------------------------------------------------------------------------ dấu phân loại Bước 1
@router.post('/dia-ban/{id_}/nhap-don/thua')
def tra_thua(id_: int, than: _F.TraThua, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Tờ / thửa đang gõ có trong danh sách phân loại Bước 1 của địa bàn không — như POST /api/nhap-don/thua của 8501, dữ liệu là Bước 1
    + quy chủ trên máy chủ (ban_do.du_lieu cả xã — cùng nguồn trang Bản đồ); tra bằng nhap_don_form.ket_qua_thua. Không ghi gì."""
    from trung_tam import ban_do as BDT
    db = _dia_ban(phien, ai, id_, 'xem')
    dl = BDT.du_lieu(phien, db.id, '')
    co = bool(dl['dot'])
    return JSONResponse({'co_buoc1': co, 'loi': '', 'thua': loi()[1].ket_qua_thua(dl['gd1'], co, than.thua)}, headers=KHONG_LUU)


# ------------------------------------------------------------------------------------------------------------ phiên đơn (tuyến)
@router.post('/dia-ban/{id_}/nhap-don/phien')
def mo_phien(id_: int, vao: PhienVao, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Mở phiên đơn: id còn mở (của mình, địa bàn này) → lại là đơn đang mở mới nhất; không thì đơn đang mở mới (routers/don_mo.mo)."""
    _dia_ban(phien, ai, id_, 'sua')
    cu = _id_don(vao.id, 'id') if vao.id else None
    r = DM.mo(id_, DM.MoVao(id=cu), ai, phien)
    d = phien.get(M.DonMo, r['id'])
    kho, kd = _kho_don(request)
    if cu is None or cu != d.id:
        kd.clean_up()                                    # ảnh đã xử lý của đơn cũ hơn 24 giờ
    return _trang_thai(phien, ai, d, _xu_ly(phien, kho, kd, d))


@router.get('/dia-ban/{id_}/nhap-don/phien')
def hoi_phien(id_: int, request: Request, id: str = Query(..., max_length=40), ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _dia_ban(phien, ai, id_, 'sua')
    d = _don_dang_mo(phien, id_, _id_don(id, 'id'))
    if d is None:
        raise LoiApi(404, KHONG_CO, 'Đơn điện thoại này đã đóng — tải lại trang (F5).')
    kho, kd = _kho_don(request)
    return _trang_thai(phien, ai, d, _xu_ly(phien, kho, kd, d))


class _NapAnhVao(TL.Form):
    don_id: str = Field(..., max_length=40)
    loai: Literal['truoc', 'sau', 'chu_ky']
    tep: UploadFile
    qr: list[UploadFile] = Field(default_factory=list)


# vùng mã QR cắt từ ảnh chụp gốc trình duyệt gửi kèm mặt thẻ đã cắt (02/12/2026 — cat_anh/cut_page.ts vungQr): đọc QR trên đó trước thẻ
# 1012 px; tệp lạ / quá cỡ bỏ qua. Cửa Rust: nhap_don_anh.rs QR_SO_TOI_DA / QR_TOI_DA.
QR_SO_TOI_DA = 2
QR_TOI_DA = 8 * 1024 * 1024


@router.post('/dia-ban/{id_}/nhap-don/anh')
async def nap_anh(id_: int, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Ảnh chọn từ file / Ký trên màn hình → ảnh gốc của đơn đang mở (như điện thoại gửi — routers/don_mo.receive_image) rồi xử lý ngay.
    Thẻ CCCD (truoc / sau) nhận cả file PDF quét như 8501: lấy trang đầu thành ảnh PNG (core/nhap_don_form.first_page_png) rồi đi tiếp
    như ảnh — ảnh gốc giữ trong đơn đang mở là trang PNG đó; chữ ký không nhận PDF. Quyền sửa địa bàn kiểm TRƯỚC khi nhận tệp; PDF
    giải mã trong tiến trình con có hạn giờ / trần bộ nhớ (BM-11 — trung_tam/tai_len, trung_tam/giai_ma)."""
    await run_in_threadpool(_dia_ban, phien, ai, id_, 'sua')
    await run_in_threadpool(nha, phien)
    async with TL.nhan(request, _NapAnhVao) as vao:
        return await run_in_threadpool(_nap_anh, phien, ai, request, id_, vao.don_id, vao.loai, vao.tep, vao.qr)


def _vung_qr(cac):
    """Các vùng mã QR gửi kèm (JPEG ≤ QR_TOI_DA, tối đa QR_SO_TOI_DA) → [bytes]."""
    ra = []
    for t in (cac or [])[:QR_SO_TOI_DA]:
        b = t.file.read(QR_TOI_DA + 1)
        if len(b) <= QR_TOI_DA and b[:3] == b'\xff\xd8\xff':
            ra.append(b)
    return ra


def _nap_anh(phien, ai, request, id_, don_id, loai, tep, qr=()):
    du_lieu = tep.file.read(DM.ANH_TOI_DA + 1)
    if len(du_lieu) > DM.ANH_TOI_DA:
        raise LoiApi(413, 'qua_lon', 'Ảnh quá lớn (tối đa 25 MB).')
    if du_lieu[:5] == b'%PDF-':
        if loai == 'chu_ky':
            raise LoiApi(415, 'anh_sai', 'Chữ ký phải là file ảnh JPG / PNG chỉ có chữ ký (không nhận PDF).', truong='tep')
        try:
            du_lieu = GM.first_page_png(du_lieu)
        except GM.QuaHan as e:
            raise LoiApi(422, GM.TIMEOUT_CODE, str(e), truong='tep') from None
        except GM.QuaNang as e:
            raise LoiApi(413, GM.MEMORY_CODE, str(e), truong='tep') from None
        except LoiApi:                                  # 503 qua_tai: đủ tiến trình con giải mã đang chạy
            raise
        except Exception as e:  # noqa: BLE001 — PDF hỏng / không render được: báo câu, không 500
            raise LoiApi(415, 'anh_sai', f'Không đọc được trang đầu của PDF: {loi()[2].message_from_error(e)}', truong='tep') from None
    elif not (du_lieu[:3] == b'\xff\xd8\xff' or du_lieu[:8] == b'\x89PNG\r\n\x1a\n'):
        raise LoiApi(415, 'anh_sai', 'Chỉ nhận ảnh JPEG / PNG, hoặc file PDF quét thẻ CCCD.', truong='tep')
    d = _don_dang_mo(phien, id_, _id_don(don_id), khoa=True)
    if d is None:
        raise LoiApi(404, KHONG_CO, 'Đơn điện thoại này đã đóng — tải lại trang (F5).')
    kho, kd = _kho_don(request)
    DM.receive_image(phien, kho, ai, d, loai, du_lieu)
    return _trang_thai(phien, ai, d, _xu_ly(phien, kho, kd, d, {loai: _vung_qr(qr)} if loai != 'chu_ky' else None))


# ------------------------------------------------------------------------------------------------------------ sửa đơn đã lưu
ANH_DA_LUU = {'chu_ky': 'tep_chu_ky_id', 'truoc': 'tep_truoc_id', 'sau': 'tep_sau_id'}
# dải Đơn đã lưu khi nạp đơn điện thoại gửi (17/11/2026) — cùng câu ở docs/giao-dien.md mục 3c
CAU_DT_DUNG_LAI = ('Đơn điện thoại gửi: Lưu thay đổi dựng lại "{ma} - GCN.pdf" từ mẫu (thay bản điện thoại gửi); sau đó điện thoại sửa '
                   'rồi gửi lại đơn này sẽ bị từ chối, không đè bản sửa ở đây.')
CAU_DA_CHUYEN = ('Đơn đã chuyển vào OCR: Lưu thay đổi gỡ kết quả OCR cũ của đơn khỏi phiên (dòng rà soát Loại bỏ) và đưa đơn về Đã lưu '
                 '— bấm Chuyển vào OCR để OCR lại.')
CAU_DT_GT = 'CCCD: giữ "{ma} - GT.pdf" điện thoại gửi (không có ảnh hai mặt thẻ để nạp vào form); chọn ảnh thẻ mới thì thay.'
CAU_GT_TACH = ('CCCD: hai mặt thẻ lấy từ "{ma} - GT.pdf" điện thoại gửi; Lưu thay đổi dựng lại trang CCCD theo mẫu đơn (chọn ảnh thẻ '
               'mới thì thay).')


def _the_tu_gt(phien, kho, ai, don):
    """Đơn chỉ có "<Mã> - GT.pdf" (app Bá Nin Quét gửi PDF CCCD, không ảnh hai mặt thẻ — 19/11/2026): tách trang 1, 2 thành ảnh mặt trước /
    sau (core/nhap_don_form.card_images_from_gt_pdf), ghi vào kho tệp như ảnh gốc điện thoại gửi → {loại: (tep_id, sha256, ảnh đã là thẻ)}.
    GT.pdf không còn trong kho / không đọc được → {} (giữ GT.pdf như cũ, form không có ảnh thẻ)."""
    import hashlib
    try:
        # GT.pdf do điện thoại gửi: giải mã trong tiến trình con có hạn giờ / trần bộ nhớ (BM-11, trung_tam/giai_ma)
        trang = GM.card_images_from_gt_pdf(kho.mo(phien.get(M.Tep, don.tep_cccd_id).sha256).read_bytes())
    except KhongCoTep:
        return {}
    except LoiApi:                                      # 503 qua_tai: máy chủ đang giải mã đủ tệp — mở lại sau vài giây
        raise
    except Exception:  # noqa: BLE001 — PDF hỏng / lạ / quá hạn: không chặn việc mở đơn để sửa
        return {}
    ra = {}
    for loai, (b, la_the) in zip(('truoc', 'sau'), trang):
        sha = hashlib.sha256(b).hexdigest()
        kho.nhan(sha, [b])
        DK._ghi_tai_len(phien, ai, don.dia_ban_id, sha, len(b))
        ra[loai] = (TN.tep_id(phien, sha, len(b)), sha, la_the)
    return ra


@router.post('/dia-ban/{id_}/nhap-don/mo-da-luu')
def mo_da_luu(id_: int, vao: MoDaLuuVao, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Nạp một đơn đã lưu vào form để sửa — như POST /api/nhap-don/da-luu/mo của 8501: đơn đang mở MỚI của người dùng (thành phiên đơn
    của trang; điện thoại đã ghép chụp lại CCCD / ký lại vào đó) chép sẵn chữ ký + hai mặt thẻ ĐÃ xử lý của đơn (không xử lý lại), họ tên
    / số CCCD của phiên lấy từ ô đã lưu (trang không điền đè ô đã sửa tay). Trả ô nhập đã giữ lúc lưu (form.o_nhap) + ma_khach, phien_ban
    để trang lưu lại ĐÚNG đơn này (POST /dia-ban/{id}/don — đơn đã đổi từ lúc đọc → 409 du_lieu_doi). Không đổi gì ở đơn đã lưu. Đã hủy → 409;
    đơn đã chuyển vào OCR mở được kèm CAU_DA_CHUYEN. Đơn điện thoại gửi (17/11/2026): ô nhập dựng từ bản ghi app (form_dien_thoai), ngày
    in trên đơn = ngày của đơn trên điện thoại. App chỉ gửi chữ ký + "GT.pdf" (không ảnh hai mặt thẻ): từ 19/11/2026 đơn có GT.pdf mà
    không ảnh thẻ thì trang 1, 2 của GT.pdf thành ảnh mặt trước / sau của phiên (_the_tu_gt) — form và bản xem trước có trang CCCD;
    ảnh đã là tấm thẻ app cắt thì dùng thẳng, không thì cắt như ảnh chụp. Không tách được → phiên chỉ có chữ ký, GT.pdf giữ như cũ."""
    _dia_ban(phien, ai, id_, 'sua')
    don = phien.execute(select(M.DonDkdd).where(M.DonDkdd.id == _id_don(vao.id, 'id'), M.DonDkdd.dia_ban_id == id_)).scalar()
    if don is None:                                         # đơn của người khác cùng địa bàn mở được (24/11/2026)
        raise LoiApi(404, KHONG_CO, 'Không có đơn này (có thể đã bị xóa).')
    if don.trang_thai == 'huy':
        raise LoiApi(409, 'da_huy', 'Đơn này đã hủy.')
    o_nhap, canh_bao, ngay_dt = (don.form or {}).get('o_nhap'), [], None
    tu_dt = _F.la_don_dien_thoai(don.form)
    if tu_dt:
        # đơn điện thoại gửi, chưa sửa trên máy tính: đổi bản ghi của app sang ô nhập của trang (17/11/2026)
        dt = _F.form_dien_thoai(don.form)
        o_nhap, ngay_dt = dt['o_nhap'], dt['ngay_don']
        canh_bao = [CAU_DT_DUNG_LAI.format(ma=don.ma)]
    if not isinstance(o_nhap, dict) or not o_nhap:
        raise LoiApi(422, 'khong_co_form', 'Đơn này lưu không kèm nội dung ô nhập — không nạp lại để sửa ở đây được; hủy đơn rồi nhập lại.')
    kho, kd = _kho_don(request)
    tep = {loai: getattr(don, cot) for loai, cot in ANH_DA_LUU.items() if getattr(don, cot)}
    sha = dict(phien.execute(select(M.Tep.id, M.Tep.sha256).where(M.Tep.id.in_(tep.values()))).all()) if tep else {}
    tach = _the_tu_gt(phien, kho, ai, don) if don.tep_cccd_id and not (don.tep_truoc_id or don.tep_sau_id) else {}
    if tach:
        canh_bao.append(CAU_GT_TACH.format(ma=don.ma))
    elif tu_dt and don.tep_cccd_id and not don.tep_truoc_id:
        canh_bao.append(CAU_DT_GT.format(ma=don.ma))
    if tu_dt:
        canh_bao += dt['chua_chuyen']
    if don.trang_thai == 'da_chuyen':
        canh_bao.append(CAU_DA_CHUYEN)
    luc = datetime.now(TN.GIO_VN).isoformat(timespec='seconds')
    anh = {loai: {'tep_id': tid, 'sha256': sha[tid], 'luc': luc} for loai, tid in tep.items()}
    kq = {loai: {'sha256': sha[tid], 'cat': loai != 'chu_ky', 'canh_bao': [], 'san': True} for loai, tid in tep.items()}
    for loai, (tid, s, la_the) in tach.items():
        anh[loai] = {'tep_id': tid, 'sha256': s, 'luc': luc}
        if la_the:                                      # tấm thẻ app đã cắt: chép thẳng; trang khác → _xu_ly cắt như ảnh chụp
            kq[loai] = {'sha256': s, 'cat': True, 'canh_bao': [], 'san': True}
    d = M.DonMo(dia_ban_id=id_, nguoi_dung_id=ai.nguoi.id, thiet_bi_id=ai.thiet_bi.id, anh=anh,
                ket_qua={'anh': kq,
                         'cccd': {'so': str(o_nhap.get('cccd') or '').strip()[:40], 'ho_ten': ' '.join(str(o_nhap.get('ho_ten') or '').split())[:200],
                                  'nguon': 'da_luu'}})
    phien.add(d)
    phien.flush()
    phien.refresh(d)
    dong_bo.phat(phien, 'them', DM.DOI_TUONG, d.id, id_, {'phien_ban': d.phien_ban})
    nhat_ky.ghi(phien, ai, 'them', DM.DOI_TUONG, d.id, sau={'tu_don': don.ma}, dia_ban_id=id_)
    kd.clean_up()                                        # ảnh đã xử lý của đơn cũ hơn 24 giờ
    p = _xu_ly(phien, kho, kd, d)
    try:                                                # ngày in trên đơn: trang giữ kèm lúc lưu (form.ngay_don — lần sửa gần nhất), không có → ngày lưu
        ngay_don = ngay_dt or date.fromisoformat(str(don.form.get('ngay_don') or ''))
    except ValueError:
        ngay_don = don.ngay_luu
    return JSONResponse({'id': str(don.id), 'ma': don.ma, 'thon': don.thon, 'mau': don.mau, 'form': o_nhap,
                         'luu_luc': don.tao_luc.astimezone(TN.GIO_VN).strftime('%Y-%m-%d %H:%M') if don.tao_luc else '',
                         'phien': _tt(phien, ai, d, p), 'co_chu_ky': don.tep_chu_ky_id is not None,
                         'ngay_don': ngay_don.strftime('%d/%m/%Y'), 'ma_khach': don.ma_khach, 'phien_ban': don.phien_ban,
                         'tu_dien_thoai': tu_dt, 'canh_bao': canh_bao}, headers=KHONG_LUU)


# ------------------------------------------------------------------------------------------------------------ Lưu vào hồ sơ đơn ĐKĐĐ
class LuuHoSoVao(BaseModel):
    id: str = Field(min_length=1, max_length=40)    # đơn đã lưu (don_dkdd) — trang vừa lưu bằng POST /dia-ban/{id}/don
    phien_ban: int                                  # bản vừa đọc (phản hồi của POST /don) — đơn đổi giữa chừng → 409 du_lieu_doi
    don_id: str = Field('', max_length=40)          # đơn đang mở của trang: kết quả đọc thẻ CCCD (mã QR) cho dòng báo cáo


CAU_DA_CHUYEN_HS = 'Đơn này đã ở trong phiên OCR đơn ĐKĐĐ (đã chuyển vào OCR) — không ghi lại.'


def _cccd_cua(phien, request, ai, db, don_id):
    """Kết quả đọc thẻ CCCD của đơn đang mở `don_id` (so, ho_ten, ngay_sinh, gioi_tinh, dia_chi, nguon — như cccd_cua của 8501); không có
    ở địa bàn / đã đóng / chưa có thẻ → {} (dòng báo cáo ghi thiếu CCCD như Bước 4)."""
    if not don_id:
        return {}
    d = _don_dang_mo(phien, db.id, _id_don(don_id))
    if d is None:
        return {}
    kho, kd = _kho_don(request)
    return dict(_xu_ly(phien, kho, kd, d).get('cccd') or {})


def _du_the(phien, kho, don, cccd, so):
    """Kết quả đọc thẻ để ghi dòng báo cáo. Đơn đã lưu mở lại để sửa thì phiên đơn chỉ có số + họ tên của ô đã lưu (mo_da_luu, nguon
    'da_luu') → bù ngày sinh, giới tính, thường trú từ kết quả đọc giữ kèm đơn (form.cccd); không có (đơn lưu trước 22/11/2026, đơn điện
    thoại gửi) thì đọc lại hai mặt thẻ đã lưu. Chỉ bù khi đúng số CCCD của đơn. Thẻ vừa đọc ở phiên này (qr / ocr) giữ nguyên."""
    if cccd.get('nguon') not in (None, '', 'da_luu'):
        return cccd
    so = cccd.get('so') or str(so or '').strip()
    giu = (don.form or {}).get('cccd') or {}
    if giu.get('so') != so:
        ids = [don.tep_truoc_id, don.tep_sau_id]
        sha = dict(phien.execute(select(M.Tep.id, M.Tep.sha256).where(M.Tep.id.in_([i for i in ids if i]))).all())
        try:
            anh = [kho.mo(sha[i]).read_bytes() if i else None for i in ids]
        except KhongCoTep:
            return cccd
        giu = (TN.mod('cccd').read_cccd(*anh) if any(anh) else None) or {}
    if not so or giu.get('so') != so:
        return cccd
    return {**giu, **({'ho_ten': cccd['ho_ten']} if cccd.get('ho_ten') else {})}


@router.post('/dia-ban/{id_}/nhap-don/luu-ho-so')
def save_dossier(id_: int, vao: LuuHoSoVao, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN, lap: YeuCauLap = KHOA_LAP):
    """Lưu vào hồ sơ đơn ĐKĐĐ (18/11/2026 — hộp cùng tên của trang trên máy, POST /api/nhap-don/luu-ho-so của 8501): đơn đã lưu `id` (vừa
    Lưu lên máy chủ — có PDF đơn + ô nhập đã giữ ở form.than) ghi THẲNG vào phiên ddk_<thôn>: hồ sơ (JSON + PDF), dòng Biểu 01 "Đã
    kiểm" (không OCR, không rà soát), hồ sơ quét đơn ĐKĐĐ của thôn, hẹn ghi sổ theo dõi nền (trung_tam/don_phien.ghi_phien) — rồi đơn
    thành Đã chuyển như lúc Chuyển vào OCR xong (chuyen.nguon 'nhap_don', không việc máy thợ). Đơn không có ở địa bàn này → 404; đã
    hủy → 409 da_huy; đã chuyển → 409 da_chuyen; phien_ban lệch → 409 du_lieu_doi; mã đã OCR / đã có trong hồ sơ quét → 409 trung_ma;
    máy thợ đang OCR phiên đó → 409 dang_ocr; chưa ghi gì khi bị từ chối. → đơn (ra_don) + 'phien' {phien, row_count}.
    Bản Rust: rust/crates/may_chu/src/tuyen_ghi/nhap_don_ho_so.rs (đổi _cccd_cua / _du_the ở đây thì đổi ở đó)."""
    db = _dia_ban(phien, ai, id_, 'sua')
    kho = request.app.state.kho_tep
    if kho is None:
        raise LoiApi(503, 'chua_cau_hinh', 'Máy chủ chưa cấu hình kho tệp — báo quản trị viên.')
    cu = dong_bo.lap_lai(phien, ai, lap)
    if cu is not None:
        return cu
    lich_su.dat(phien, nguon='nhap_don')
    don = phien.execute(select(M.DonDkdd).where(M.DonDkdd.id == _id_don(vao.id, 'id'), M.DonDkdd.dia_ban_id == id_)
                        .with_for_update()).scalar()
    if don is None:
        raise LoiApi(404, KHONG_CO, 'Không có đơn này (có thể đã bị xóa).')
    if don.trang_thai == 'huy':
        raise LoiApi(409, 'da_huy', 'Đơn này đã hủy.')
    if don.trang_thai == 'da_chuyen':
        raise LoiApi(409, 'da_chuyen', CAU_DA_CHUYEN_HS, hien_tai=DK.ra_don(don))
    if vao.phien_ban != don.phien_ban:
        raise LoiApi(409, DU_LIEU_DOI, 'Đơn này vừa được người khác sửa — chưa ghi vào hồ sơ; bấm lại đơn ở cột Theo ngày để lấy bản mới.',
                     hien_tai=DK.ra_don(don))
    if not don.tep_don_id:
        raise LoiApi(422, 'chua_co_tep', 'Đơn này chưa có file PDF đơn — lưu lại đơn rồi thử lại.')
    luu = (don.form or {}).get('than')
    if not isinstance(luu, dict) or not luu.get('mau'):
        raise LoiApi(422, 'khong_co_form', 'Đơn này lưu không kèm nội dung form (đơn điện thoại gửi) — sửa đơn rồi lưu lại, hoặc bấm Chuyển '
                                          'vào OCR.')
    try:
        than = DonWeb(mau=luu['mau'], du_lieu=luu.get('du_lieu') or {})
    except ValueError:
        raise LoiApi(422, 'khong_co_form', 'Nội dung form đã lưu của đơn này không đọc được — bấm Chuyển vào OCR.') from None
    kinh_gui, dia_danh, ch = _noi(phien, db)
    mau, d = _chuan_bi(than, kinh_gui, dia_danh)
    cccd = _du_the(phien, kho, don, _cccd_cua(phien, request, ai, db, vao.don_id), d.get('cccd'))
    ket = DPT.ghi_phien(phien, kho, ai, db, don, mau, d, cccd, db.ma_xa or ch.get('ma_xa') or '')
    if cccd.get('so') and cccd.get('ngay_sinh'):
        don.form = {**don.form, 'cccd': {k: cccd.get(k) or '' for k in DK.O_THE}}      # lần sửa sau dùng lại, không đọc lại thẻ
    luc = datetime.now(TN.GIO_VN).isoformat(timespec='seconds')
    don.trang_thai, don.chuyen = 'da_chuyen', {'luc': luc, 'tep': ket['tep'], 'nguon': 'nhap_don', 'phien': ket['phien']}
    don.phien_ban, don.sua_luc = don.phien_ban + 1, func.now()
    phien.flush()
    nhat_ky.ghi(phien, ai, 'luu_ho_so', DK.DOI_TUONG, don.id, sau={'ma': don.ma, 'phien': ket['phien'], 'so_dong': ket['so_dong']},
                dia_ban_id=id_)
    DK._phat(phien, 'sua', don)
    phien.refresh(don)
    return dong_bo.tra_loi(phien, lap, 200, {**DK.ra_don(don, DK._sha_cua(phien, [don])),
                                             'phien': {'phien': ket['phien'], 'so_dong': ket['so_dong']}})


# ------------------------------------------------------------------------------------------------------------ Chỉ in CCCD
# 29/12/2026 (Walter chốt): tab Chỉ in CCCD cạnh Đơn đăng ký / Thông báo kết quả — chụp hai mặt thẻ rồi in một tờ A4, không điền
# thửa, không tạo đơn, mặc định không lưu hồ sơ. Mỗi người một phiên đơn đang mở riêng (phien ở trên); ảnh mặt thẻ đã cắt/nắn của
# pipeline sẵn có (_xu_ly) lấy qua anh-the để xem trước/in trên trình duyệt, PDF dựng ở máy chủ như tuyến pdf, nút Lưu kèm người
# chép hai mặt thẻ sang đơn đang nhập ở form (gan). Bản Rust parity 30/12/2026 (nhap_don_chi_in.rs) chỉ bật bằng dòng đích danh
# CHI_DICH_DANH — production vẫn chạy Python tới khi Walter chốt bật từng tuyến sau khi đo parity.
THE_RONG_MM = 85.6                      # CCCD in đúng cỡ thật như trang CCCD của đơn (don_dang_ky.ID_CARD_WIDTH_MM)
THE_CAO_MM = 54.0
TRANG_IN_TOI_DA = 50                    # một lượt in Chỉ in CCCD tối đa chừng này người


class ChinhMatVao(BaseModel):
    xoay: int = 0                       # độ, bước 90 (trang gửi; máy chủ chuẩn hóa về 0/90/180/270)
    phong: float = 1.0                  # phóng/cắt vào giữa, 1..3
    dx: float = 0.0                     # kéo lệch tâm hộp cắt, -0,5..0,5 theo bề rộng hộp
    dy: float = 0.0


class TrangInVao(BaseModel):
    don_id: str = Field('', max_length=40)
    truoc: ChinhMatVao = ChinhMatVao()
    sau: ChinhMatVao = ChinhMatVao()


class ChiInPdfVao(BaseModel):
    trang: list[TrangInVao] = Field(default=[], max_length=TRANG_IN_TOI_DA)


class GanVao(BaseModel):
    tu_don_id: str = Field('', max_length=40)       # phiên Chỉ in CCCD của người đang chọn
    den_don_id: str = Field('', max_length=40)      # đơn đang nhập ở form


def _chuan_chinh(c: ChinhMatVao):
    """(xoay, phong, dx, dy) đã kẹp — cùng quy tắc chi-in-cccd.ts chuanChinh của trang."""
    xoay = (round(c.xoay / 90) * 90) % 360
    kep = lambda v, thap, cao: min(cao, max(thap, v if v == v and abs(v) != float('inf') else thap))  # noqa: E731
    return xoay, kep(c.phong, 1.0, 3.0), kep(c.dx, -0.5, 0.5), kep(c.dy, -0.5, 0.5)


def _hop_cat(rong, cao, phong, dx, dy):
    """Hộp cắt (x0, y0, x1, y1) khi phóng/kéo — cùng công thức chi-in-cccd.ts hopCat của trang."""
    w, h = rong / phong, cao / phong
    x0 = min(rong - w, max(0.0, rong / 2 + dx * w - w / 2))
    y0 = min(cao - h, max(0.0, cao / 2 + dy * h - h / 2))
    return x0, y0, x0 + w, y0 + h


def _anh_da_chinh(du_lieu: bytes, c: ChinhMatVao) -> bytes:
    """Ảnh mặt thẻ đã xử lý → bytes JPEG sau khi cắt theo phóng/kéo rồi xoay bước 90 (Pillow; ảnh hỏng → giữ nguyên bytes)."""
    import io

    from PIL import Image, UnidentifiedImageError
    xoay, phong, dx, dy = _chuan_chinh(c)
    if not xoay and phong == 1 and not dx and not dy:
        return du_lieu
    try:
        im = Image.open(io.BytesIO(du_lieu))
        im.load()
    except (UnidentifiedImageError, OSError, ValueError):
        return du_lieu
    im = im.convert('RGB')
    if phong != 1 or dx or dy:
        im = im.crop(tuple(round(v) for v in _hop_cat(im.width, im.height, phong, dx, dy)))
    if xoay:
        im = im.rotate(-xoay, expand=True)          # xoay theo chiều kim đồng hồ như CSS rotate của trang
    ra = io.BytesIO()
    im.save(ra, 'JPEG', quality=92)
    return ra.getvalue()


def _mat_the(phien, request, db, don_id, loai):
    """bytes ảnh mặt thẻ ĐÃ cắt/nắn của đơn đang mở `don_id` (xử lý nếu chưa — _xu_ly), chưa có mặt đó → None."""
    d = _don_dang_mo(phien, db.id, _id_don(don_id))
    if d is None:
        raise LoiApi(404, KHONG_CO, 'Phiên chụp này đã đóng — tải lại trang (F5).')
    kho, kd = _kho_don(request)
    _xu_ly(phien, kho, kd, d)
    return kd.anh(_kid(d), loai)


@router.get('/dia-ban/{id_}/nhap-don/anh-the/{loai}')
def anh_the(id_: int, loai: Literal['truoc', 'sau'], request: Request, don_id: str = Query(..., max_length=40),
            ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Ảnh một mặt thẻ đã cắt/nắn của phiên Chỉ in CCCD (xem trước/in trên trình duyệt); mỗi lượt xem ghi nhật ký xem giấy tờ
    (BM-7, gộp theo giờ như xem ảnh gốc). Chưa có mặt đó → 404 chua_co_anh."""
    db = _dia_ban(phien, ai, id_, 'sua')
    du_lieu = _mat_the(phien, request, db, don_id, loai)
    if not du_lieu:
        raise LoiApi(404, 'chua_co_anh', 'Chưa có ảnh mặt thẻ này — chụp trước rồi xem.')
    nhat_ky.ghi_xem(phien, ai, DM.DOI_TUONG, _id_don(don_id), DM.TEN_ANH[loai], id_)
    return Response(du_lieu, media_type='image/jpeg', headers=KHONG_LUU)


@router.post('/dia-ban/{id_}/nhap-don/chi-in-cccd/pdf')
def chi_in_cccd_pdf(id_: int, vao: ChiInPdfVao, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """PDF Chỉ in CCCD: mỗi mục `trang` một tờ A4, hai mặt thẻ đúng cỡ thật xếp dọc giữa tờ (mặt thiếu để trống chỗ của nó),
    xoay/cắt theo chỉnh của trang; in bằng Chromium như tuyến pdf. Không trang nào có ảnh → 422."""
    db = _dia_ban(phien, ai, id_, 'sua')
    trang_html = []
    for t in vao.trang:
        mat = []
        for loai in ('truoc', 'sau'):
            du_lieu = _mat_the(phien, request, db, t.don_id, loai)
            if du_lieu:
                b64 = base64.b64encode(_anh_da_chinh(du_lieu, getattr(t, loai))).decode()
                mat.append(f'<img src="data:image/jpeg;base64,{b64}" alt="">')
            else:
                mat.append('<div class="trong"></div>')
        if any('img' in m for m in mat):
            trang_html.append(f'<section class="trang">{mat[0]}{mat[1]}</section>')
    if not trang_html:
        raise _sai('trang', 'Chưa có ảnh CCCD nào để in — chụp mặt trước, mặt sau trước.')
    html = ('<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>CCCD</title><style>'
            '@page { size: A4; margin: 0 } * { margin: 0; padding: 0; box-sizing: border-box }'
            '.trang { width: 210mm; height: 297mm; display: flex; flex-direction: column; align-items: center;'
            ' justify-content: center; gap: 12mm; page-break-after: always } .trang:last-child { page-break-after: auto }'
            f'.trang img, .trang .trong {{ width: {THE_RONG_MM}mm; height: {THE_CAO_MM}mm; object-fit: contain }}'
            '</style></head><body>' + ''.join(trang_html) + '</body></html>')
    return _tai(_pdf(html), 'application/pdf', 'CCCD.pdf', 'CCCD.pdf')


@router.post('/dia-ban/{id_}/nhap-don/chi-in-cccd/gan')
def chi_in_cccd_gan(id_: int, vao: GanVao, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Lưu kèm người: chép ảnh gốc hai mặt thẻ của phiên Chỉ in CCCD sang đơn đang nhập ở form (thay mặt cùng loại đang có),
    kết quả đọc thẻ của đơn đích bỏ đi để lần hỏi phiên kế xử lý/đọc lại; chữ ký của đơn đích giữ nguyên. → trạng thái phiên đích."""
    db = _dia_ban(phien, ai, id_, 'sua')
    tu = _don_dang_mo(phien, db.id, _id_don(vao.tu_don_id, 'tu_don_id'))
    den = _don_dang_mo(phien, db.id, _id_don(vao.den_don_id, 'den_don_id'), khoa=True)
    if tu is None or den is None:
        raise LoiApi(404, KHONG_CO, 'Phiên chụp hoặc đơn đang nhập đã đóng — tải lại trang (F5).')
    mat = {loai: (tu.anh or {})[loai] for loai in ('truoc', 'sau') if (tu.anh or {}).get(loai)}
    if not mat:
        raise _sai('tu_don_id', 'Người này chưa có ảnh CCCD để lưu kèm — chụp trước.')
    den.anh = {**(den.anh or {}), **mat}
    kq = dict(den.ket_qua or {})
    kq['anh'] = {k: v for k, v in (kq.get('anh') or {}).items() if k not in mat}
    kq.pop('cccd', None)
    den.ket_qua = kq
    DM._sua(phien, den)
    nhat_ky.ghi(phien, ai, 'gan_cccd', DM.DOI_TUONG, den.id, sau={'anh': [DM.TEN_ANH[loai] for loai in mat]}, dia_ban_id=id_)
    kho, kd = _kho_don(request)
    return _trang_thai(phien, ai, den, _xu_ly(phien, kho, kd, den))
