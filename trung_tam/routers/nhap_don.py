"""Trang Nhập đơn đăng ký trên bản web (GĐ9-3, docs/ban-web.md): máy chủ trung tâm dựng giấy thay máy chủ giao diện 8501 — bản web không
có 8501. Cùng khuôn với /api/nhap-don/* của 8501 (ui/api/routers/nhap_don.py) để trang dùng một cách gọi; quy tắc là mã chung:
ô form → core/nhap_don_form (prepare, notice_data), điền mẫu / thông báo / HTML / PDF → core/don_dang_ky (create_form, create_notice,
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
                                                    tính): bản ghi của app đổi sang ô nhập bằng core/nhap_don_form.phone_form_input, kèm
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
ảnh gốc vào đó, như trong app). Trong app, máy tính tải ảnh gốc về xử lý; trên web MÁY CHỦ xử lý bằng đúng mã đó: may_chu/don.FormStore
(cắt thẻ, nắn phẳng, đọc QR / chữ in, chuẩn hóa chữ ký) trong thư mục <kho tệp>/../don_web/_don/<id đơn 16 hex>/ — ảnh đã xử lý chỉ nằm
đó (không vào kho tệp, không sao lưu), dọn sau 24 giờ như phiên đơn trên máy. Mỗi lần hỏi phiên / nạp ảnh / dựng giấy: ảnh gốc chưa xử lý
(sha256 khác ket_qua) thì xử lý rồi ghi ket_qua (điện thoại hiện "cắt được thẻ", họ tên đọc được). Ảnh chép từ đơn đã lưu (mo-da-luu) là
ảnh ĐÃ xử lý: ket_qua đánh dấu `san` → chép thẳng vào thư mục xử lý (FormStore.load_ready), không cắt / chuẩn hóa lại. Thân xem trước / Word / PDF / dựng đơn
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
from trung_tam.csdl import SESSION, release
from trung_tam.dau_tep import file_name_prefix
from trung_tam.dong_bo import REPLAY_LOCK, ReplayRequest
from trung_tam.kho_tep import NoFile
from trung_tam.loi import DATA_CHANGED, INVALID_DATA, NOT_FOUND, ApiError
from trung_tam.routers import don_dkdd as DK
from trung_tam.routers import don_mo as DM
from trung_tam.routers.don_dkdd import cau_hinh_cua, co_gt, ma_da_ocr
from trung_tam.xac_thuc import SIGN_IN, CurrentUser, check_permission

router = APIRouter(prefix='/api/v1')
NO_STORE_HEADERS = {'Cache-Control': 'private, no-store'}
MAX_CONCURRENT_PDF = 2                        # trình duyệt in PDF chạy cùng lúc (mỗi lần ~1–3 s, vài trăm MB bộ nhớ)
PDF_WAIT_SECONDS = 60                       # chờ chỗ trống quá lâu → 503 ban
_PDF = threading.BoundedSemaphore(MAX_CONCURRENT_PDF)
WEB_FORM_DIR = 'don_web'            # cạnh thư mục kho tệp: ảnh đã xử lý của đơn đang mở trên bản web
NO_BROWSER_MESSAGE = ('Máy chủ chưa cài trình duyệt để tạo PDF — nhờ quản trị viên chạy lại bước cài đặt máy chủ. Tạm thời bấm In '
                         'rồi chọn máy in "Lưu dưới dạng PDF".')


def error():
    """→ (core.don_dang_ky, core.nhap_don_form, core.thong_bao) — mã dùng chung với giao diện trên máy (RS.error nạp sys.path ui/ + scripts/)."""
    RS.error()
    from core import don_dang_ky, nhap_don_form, thong_bao
    return don_dang_ky, nhap_don_form, thong_bao


_, _F, _ = error()


class DonWeb(_F.FormBody):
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
def _field_error(field, message):
    return ApiError(422, INVALID_DATA, message, truong=field)


def _require_locality(session, user, id_, permission):
    locality = session.get(M.Locality, id_)
    if locality is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, permission)
    return locality


def _village_names(session, locality):
    return [t for t in session.execute(select(M.Hamlet.ten).where(M.Hamlet.dia_ban_id == locality.id).order_by(M.Hamlet.thu_tu, M.Hamlet.id)).scalars() if t]


def _addressee_and_place(session, locality):
    """(Kính gửi, địa danh dòng ký, cấu hình app) theo địa bàn trong CSDL — thay địa bàn đang chọn của máy (default_addressee,
    default_place); xã chưa có địa chỉ 2 cấp → Kính gửi giữ chữ sẵn trong mẫu (như app)."""
    DD = error()[0]
    ch = cau_hinh_cua(session, locality)
    return DD.default_addressee(new_locality=ch.get('xa_moi') or ''), ch.get('xa') or locality.ten_xa, ch


def _prepare_form(payload, addressee, place):
    _, F, _ = error()
    try:
        mau, d = F.prepare(payload)
    except F.FormError as e:
        raise _field_error(e.field, str(e)) from None
    d.update(kinh_gui=addressee, dia_danh=place)
    return mau, d


def _fill_form(template, values):
    """create_form; mọi lỗi của mẫu → 422 mau_loi (như dien() của 8501), không 500."""
    DD, _, TB = error()
    try:
        return DD.create_form(template, values)
    except Exception as e:  # noqa: BLE001 — mẫu hỏng / thiếu ô: câu tiếng Việt, không lộ lỗi thư viện
        raise ApiError(422, 'mau_loi', f'Không điền được mẫu đơn: {TB.message_from_error(e)} — nhờ quản trị viên kiểm ba mẫu Word của máy chủ.') from None


def _paper_document(session, locality, payload, images=None):
    """(Document, tên file .docx, có phải thông báo) của giấy đang xem — đơn (kèm chữ ký + trang CCCD của phiên `anh`), hoặc Thông báo
    kết quả đăng ký dựng từ cùng các ô (không ảnh)."""
    DD, F, TB = error()
    kinh_gui, dia_danh, _ = _addressee_and_place(session, locality)
    mau, d = _prepare_form(payload, kinh_gui, dia_danh)
    if payload.documents == 'tb':
        try:
            tb = F.notice_data(payload)
        except F.FormError as e:
            raise _field_error(e.field, str(e)) from None
        try:
            doc = DD.create_notice(mau, d, tb)
        except Exception as e:  # noqa: BLE001 — như _dien
            raise ApiError(422, 'mau_loi', f'Không dựng được thông báo: {TB.message_from_error(e)}') from None
        return doc, DD.notice_filename(mau, d), True
    return _fill_form(mau, F.attach_images(d, images)), DD.form_filename(mau, d), False


# ------------------------------------------------------------------------------------------------------------ phiên đơn (ảnh)
def _form_store(request):
    """FormStore của máy chủ cho đơn đang mở trên bản web; máy chủ chưa có kho tệp → 503."""
    store = request.app.state.file_store
    if store is None:
        raise ApiError(503, 'chua_cau_hinh', 'Máy chủ chưa cấu hình kho tệp — báo quản trị viên.')
    return store, TN.mod('don').FormStore(Path(store.root).parent / WEB_FORM_DIR)


def _open_form_key(form):
    return f'{form.id:016x}'


def _parse_form_id(text, field='don_id'):
    if not text.isdigit() or len(text) > 18:
        raise _field_error(field, 'Mã đơn điện thoại không hợp lệ — tải lại trang (F5).')
    return int(text)


def _open_form(session, locality_id, id_, lock=False):
    """Đơn đang mở `id_` ở địa bàn db_id (người gọi đã kiểm quyền sửa — của ai cũng được từ 27/11/2026), chưa đóng; không có → None."""
    query = select(M.OpenForm).where(M.OpenForm.id == id_, M.OpenForm.dia_ban_id == locality_id, M.OpenForm.dong_luc.is_(None))
    return session.execute(query.with_for_update() if lock else query).scalar()


def _process_images(session, store, form_store, form, qr_regions=None):
    """Ảnh gốc của đơn đang mở `d` chưa xử lý (sha256 khác ket_qua, hay thư mục xử lý đã dọn) → FormStore.save_image như app máy tính; ảnh đã
    gỡ khỏi đơn → gỡ khỏi phiên. Có đổi thì ghi ket_qua (cùng khuôn PUT /don-mo/{id}/ket-qua — điện thoại hiện) → phiên FormStore.
    Hai lượt cùng đơn đi lần lượt nhờ khóa HÀNG đơn trong CSDL (giữ tới commit), không khóa Python: lối ghi đơn (nap_anh, mo_phien,
    điện thoại gửi ảnh) khóa hàng trước rồi mới tới đây — khóa Python lấy sau khóa hàng ở lối này mà trước khóa hàng ở lối kia thì
    kẹt chéo PostgreSQL không thấy, giữ luôn khóa sự kiện chung → cả máy chủ treo (20/11/2026)."""
    DON, ANH, cccd = TN.mod('don'), TN.mod('anh'), TN.mod('cccd')
    TB = error()[2]
    kid = _open_form_key(form)
    session.execute(select(M.OpenForm).where(M.OpenForm.id == form.id).with_for_update().execution_options(populate_existing=True))
    form_store.ensure(kid)
    p = form_store.read(kid)
    kq = {k: v for k, v in ((form.ket_qua or {}).get('anh') or {}).items() if k in (form.anh or {})}
    doi = False
    for loai in DON.KIND:
        goc = (form.anh or {}).get(loai)
        if not goc:
            if loai in p['anh']:
                p, doi = form_store.delete_image(kid, loai), True
            continue
        x = kq.get(loai) or {}
        if x.get('sha256') == goc['sha256'] and (loai in p['anh'] or x.get('loi')):
            continue
        try:
            raw = store.open_file(goc['sha256']).read_bytes()
        except NoFile:
            continue
        if x.get('san') and x.get('sha256') == goc['sha256']:
            # ảnh đã xử lý chép từ đơn đã lưu (mo-da-luu; hoặc thư mục xử lý vừa bị dọn): chép thẳng, không cắt / chuẩn hóa lại
            p = form_store.load_ready(kid, {loai: raw}, (form.ket_qua or {}).get('cccd'))
            if loai not in p['anh']:                # tệp không mở được như ảnh: ghi lỗi, không thử lại mỗi lần hỏi
                kq[loai], doi = {'sha256': goc['sha256'], 'cat': False, 'canh_bao': ['Ảnh đã lưu của đơn không mở được — chọn lại ảnh.'],
                                 'loi': True}, True
            continue
        try:
            p = form_store.save_image(kid, loai, raw, image_qr=(qr_regions or {}).get(loai) or ())
            a = p['anh'][loai]
            kq[loai] = {'sha256': goc['sha256'], 'cat': bool(a.get('cat')), 'canh_bao': list(a.get('canh_bao') or [])}
        except (ANH.BrokenImage, ANH.InvalidImage, ANH.ImageTooLarge, cccd.Unsigned, ValueError, OSError) as e:
            if loai in p['anh']:
                p = form_store.delete_image(kid, loai)
            kq[loai] = {'sha256': goc['sha256'], 'cat': False, 'canh_bao': [TB.message_from_error(e)], 'loi': True}
        doi = True
    if doi:
        dk = session.execute(select(M.OpenForm).where(M.OpenForm.id == form.id).with_for_update()).scalar()
        moi = {k: v for k, v in kq.items() if ((dk.anh or {}).get(k) or {}).get('sha256') == v['sha256']}
        c = p.get('cccd') or {}
        # giữ cả ngày sinh, giới tính, thường trú: POST /don giữ kết quả đọc kèm đơn (form.cccd — điện thoại vẫn chỉ nhận so / ho_ten / nguon: DM.gon)
        dk.ket_qua = {**(dk.ket_qua or {}), 'anh': moi, 'cccd': {k: str(c.get(k) or '') for k in DK.ID_CARD_FIELDS}}
        DM._touch_open_form(session, dk)
    return p


def _session_status(session, user, form, processed):
    """Trạng thái phiên cho trang (khuôn /api/nhap-don/dien-thoai/phien của 8501): id = id đơn đang mở, rev = phiên bản của nó. Đơn mới
    nhất của NGƯỜI MỞ đơn (điện thoại của người đó gửi ảnh vào — routers/don_mo.dang_mo), không phải của người đang xem."""
    g = {**TN.mod('don').gon(processed), 'id': str(form.id), 'rev': form.phien_ban}
    moi_nhat = session.execute(select(M.OpenForm.id).where(M.OpenForm.dia_ban_id == form.dia_ban_id, M.OpenForm.nguoi_dung_id == form.nguoi_dung_id,
                                                      M.OpenForm.dong_luc.is_(None))
                             .order_by(M.OpenForm.mo_luc.desc(), M.OpenForm.id.desc()).limit(1)).scalar()
    tt = error()[1].session_status(g, moi_nhat == form.id)
    if any(v.get('cho') for v in g['anh'].values()):
        # mặt thẻ chờ việc anh_don: có máy thợ nào sẽ đọc chữ in không (câu nhắc của trang khác nhau) — như cửa Rust
        from trung_tam import may_tho as MT
        tt['may_tho'] = MT.has_worker_machine_receive(session, 'anh_don')
    return tt


def _session_status_response(session, user, form, processed):
    return JSONResponse(_session_status(session, user, form, processed), headers=NO_STORE_HEADERS)


def _processed_images(session, request, user, locality, form_id):
    """{loại: bytes ảnh đã xử lý} của đơn đang mở trong thân (chưa có / đã đóng / không có quyền sửa → {}: bản dựng như đơn chưa có ảnh)."""
    if not form_id:
        return {}
    id_ = _parse_form_id(form_id)
    if not kiem_quyen_sua(session, user, locality.id):
        return {}
    d = _open_form(session, locality.id, id_)
    if d is None:
        return {}
    store, kd = _form_store(request)
    p = _process_images(session, store, kd, d)
    return {loai: b for loai in p['anh'] if (b := kd.image(_open_form_key(d), loai))}


def kiem_quyen_sua(session, user, locality_id):
    """Người dùng có quyền sửa địa bàn không (đơn đang mở chỉ người có quyền sửa tạo được) — không ném lỗi."""
    try:
        check_permission(session, user, locality_id, 'sua')
    except ApiError:
        return False
    return True


def _form_html(doc, title, is_notice):
    return error()[0].form_html(doc, title, font='Times New Roman' if is_notice else None)


def _html_to_pdf(html):
    """HTML → PDF bằng Chromium không giao diện (DD.pdf_from_html), tối đa PDF_CUNG_LUC lần cùng lúc."""
    DD, _, TB = error()
    if not DD.find_browser():
        raise ApiError(503, 'thieu_trinh_duyet', NO_BROWSER_MESSAGE)
    if not _PDF.acquire(timeout=PDF_WAIT_SECONDS):
        raise ApiError(503, 'ban', 'Máy chủ đang tạo nhiều PDF cùng lúc — thử lại sau ít phút.')
    try:
        return DD.pdf_from_html(html)
    except DD.PdfError as e:
        raise ApiError(422, 'loi_pdf', TB.message_from_error(e)) from None
    except OSError as e:
        raise ApiError(422, 'loi_pdf', f'Không tạo được PDF: {TB.message_from_error(e)}') from None
    finally:
        _PDF.release()


def _download_response(content, media_type, filename, fallback):
    # tên có chữ người dùng gõ (họ tên chủ đơn): header qua dau_ten_file như mọi tuyến tệp (#1033) —
    # filename= ASCII bỏ dấu giữ chữ + bỏ nháy/gạch chéo ngược/ký tự điều khiển (trước đây lọc
    # encode('ascii','ignore') xóa hẳn chữ có dấu), filename*=UTF-8'' quote giữ nguyên tên hiển thị;
    # tên toàn ký tự bị lọc thì filename= là du_phong (Don_dang_ky.*/Thong_bao.*).
    return Response(content, media_type=media_type, headers={
        **NO_STORE_HEADERS, 'Content-Disposition': file_name_prefix(filename, 'attachment', fallback)})


# ------------------------------------------------------------------------------------------------------------ tuyến
@router.get('/dia-ban/{id_}/nhap-don/mac-dinh')
def mac_dinh(id_: int, thon: str = Query('', max_length=120), user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Danh sách chọn của form theo địa bàn — khuôn GET /api/nhap-don/mac-dinh của 8501. dien_thoai False: bản web chưa nhận ảnh điện
    thoại vào bản dựng; dia_chi_mac_dinh: địa chỉ 2 cấp của `thon` (thôn đang chọn ở thanh bên), '' khi cả xã / thôn lạ."""
    locality = _require_locality(session, user, id_, 'xem')
    DD, _, _ = error()
    cfg = TN.error()[0]
    _, _, ch = _addressee_and_place(session, locality)
    ds_thon, dia_chi = _village_names(session, locality), RS.hamlet_address(session, locality)
    khoa = cfg.normalize_tdp(thon or '')
    mac = next((dc for t, dc in zip(ds_thon, dia_chi) if khoa and cfg.normalize_tdp(t) == khoa), '') if len(ds_thon) == len(dia_chi) else ''
    xa_moi = ch.get('xa_moi') or ''
    return JSONResponse({
        'dia_ban': locality.ma, 'mau': [{'ma': m, 'nhan': DD.form_label(m)} for m in DD.FORM_TYPES], 'hom_nay': TN.today().isoformat(),  # ngày Việt Nam, không theo múi giờ máy chủ (hosted UTC lệch 00–07h — Kiểm tổng #761)
        'dia_chi_thon': dia_chi, 'dia_chi_mac_dinh': mac,
        'loai_dat': {m: [[ma, ten] for ma, ten in DD.land_types(m)] for m in DD.FORM_TYPES},
        'loai_dat_mac_dinh': {m: DD.default_land_type(m, new_locality=xa_moi) or '' for m in DD.FORM_TYPES},
        'thoi_han': list(DD.TERM_OPTIONS), 'nguon_goc': list(DD.ORIGIN_OPTIONS), 'giay_to_mac_dinh': ['CCCD', '', ''], 'dien_thoai': False,
        'goi_y_to': DD.sheet_conversion_hint(ch.get('quy_doi_to'), locality.ma)}, headers=NO_STORE_HEADERS)


@router.post('/dia-ban/{id_}/nhap-don/xem-truoc')
def xem_truoc(id_: int, payload: DonWeb, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Bản xem trước = bản in: HTML của form_html dựng từ chính file Word đã điền (kèm chữ ký + trang CCCD của phiên); tiêu đề = tên file
    bỏ .docx."""
    locality = _require_locality(session, user, id_, 'xem')
    doc, ten, la_tb = _paper_document(session, locality, payload, _processed_images(session, request, user, locality, payload.don_id))
    return JSONResponse({'html': _form_html(doc, ten.removesuffix('.docx'), la_tb), 'ten_file': ten}, headers=NO_STORE_HEADERS)


@router.post('/dia-ban/{id_}/nhap-don/word')
def word(id_: int, payload: DonWeb, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    locality = _require_locality(session, user, id_, 'xem')
    doc, ten, la_tb = _paper_document(session, locality, payload, _processed_images(session, request, user, locality, payload.don_id))
    return _download_response(error()[0].docx_bytes(doc), error()[0].MIME_DOCX, ten, 'Thong_bao.docx' if la_tb else 'Don_dang_ky.docx')


@router.get('/dia-ban/{id_}/nhap-don/da-luu/{don_id}/word')
def word_da_luu(id_: int, don_id: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Xuất Word (.docx) của một đơn đã lưu (18/11/2026 — người dùng: "chuột phải vào từng đơn để xuất file thủ công, bỏ nút xuất file ở
    trên này đi"): dựng lại từ thân đã giữ lúc lưu (form.than) kèm chữ ký + hai mặt thẻ đã lưu, ngày in trên đơn = form.ngay_don (không
    có → ngày lưu). Đơn của người khác cùng địa bàn xuất được (24/11/2026 — có nhật ký tai_ve từ 27/11/2026); đơn điện thoại gửi chưa sửa
    trên máy tính (không có form.than) → 422 khong_co_form."""
    locality = _require_locality(session, user, id_, 'xem')
    don = session.execute(select(M.RegistrationForm).where(M.RegistrationForm.id == don_id, M.RegistrationForm.dia_ban_id == id_)).scalar()
    if don is None or don.trang_thai == 'huy':
        raise ApiError(404, NOT_FOUND, 'Không có đơn này (có thể đã bị xóa).')
    luu = (don.form or {}).get('than')
    if not isinstance(luu, dict) or not luu.get('mau'):
        raise ApiError(422, 'khong_co_form', 'Đơn này lưu không kèm nội dung form (đơn điện thoại gửi) — không dựng được Word; xem PDF đơn, '
                                          'hoặc sửa đơn rồi lưu lại để có nội dung form.')
    DD, F, _ = error()
    try:
        payload = DonWeb(mau=luu['mau'], du_lieu=luu.get('du_lieu') or {})
    except ValueError:
        raise ApiError(422, 'khong_co_form', 'Nội dung form đã lưu của đơn này không đọc được — xem PDF đơn.') from None
    kinh_gui, dia_danh, _ = _addressee_and_place(session, locality)
    mau, d = _prepare_form(payload, kinh_gui, dia_danh)
    try:
        d['ngay'] = date.fromisoformat(str((don.form or {}).get('ngay_don') or ''))
    except ValueError:
        d['ngay'] = don.ngay_luu
    store = request.app.state.file_store
    anh = {}
    for loai, cot in SAVED_IMAGE_COLUMNS.items():
        tid = getattr(don, cot)
        if tid and store is not None:
            try:
                anh[loai] = store.open_file(session.get(M.FileRecord, tid).sha256).read_bytes()
            except NoFile:
                pass
    doc = _fill_form(mau, F.attach_images(d, anh))
    if don.nguoi_dung_id != user.user.id:                      # đơn của người khác: ai tải, lúc nào (27/11/2026)
        nhat_ky.write(session, user, 'tai_ve', DK.EVENT_OBJECT, don.id, after={'ma': don.ma, 'tep': 'Word'}, locality_id=id_)
    return _download_response(DD.docx_bytes(doc), DD.MIME_DOCX, DD.form_filename(mau, d), 'Don_dang_ky.docx')


@router.post('/dia-ban/{id_}/nhap-don/pdf')
def pdf(id_: int, payload: DonWeb, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Một file A4 giống hệt bản in (đơn + trang CCCD khi có)."""
    locality = _require_locality(session, user, id_, 'xem')
    doc, ten, la_tb = _paper_document(session, locality, payload, _processed_images(session, request, user, locality, payload.don_id))
    ten_pdf = ten.removesuffix('.docx') + '.pdf'
    return _download_response(_html_to_pdf(_form_html(doc, ten_pdf.removesuffix('.pdf'), la_tb)), 'application/pdf', ten_pdf, 'Thong_bao.pdf' if la_tb else 'Don_dang_ky.pdf')


@router.post('/dia-ban/{id_}/nhap-don/dung-don')
def dung_don(id_: int, payload: DungDonWeb, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Dựng đơn để lưu lên máy chủ — như POST /api/nhap-don/dung-don của 8501: mã hồ sơ (mã xã + tờ + thửa), thôn (theo địa chỉ thửa
    khi không chọn), PDF đơn tách "<Mã> - GCN.pdf" / "<Mã> - GT.pdf" (trang CCCD, khi phiên có thẻ); ảnh chữ ký / hai mặt thẻ đã xử lý của
    phiên để trang tải lên theo sha256. Thiếu mã xã / tờ / thửa / thôn → 422. Không ghi gì."""
    locality = _require_locality(session, user, id_, 'sua')
    DD, _, TB = error()
    from ocr import don_dkdd
    kinh_gui, dia_danh, ch = _addressee_and_place(session, locality)
    mau, d = _prepare_form(payload, kinh_gui, dia_danh)
    cfg = TN.error()[0]
    thon_ds, dia_chi_ds = _village_names(session, locality), RS.hamlet_address(session, locality)
    ds = DD.entered_parcels(d) if mau == 'nnN' else []
    dc0 = ds[0].get('dia_chi') if ds else d.get('dia_chi_thua')
    thon0 = dict(zip(dia_chi_ds, thon_ds)).get(dc0 or '', '')
    ma_xa = locality.ma_xa or ch.get('ma_xa') or ''
    ma = DD.dossier_code(mau, d, ma_xa)
    thieu = [] if ma_xa else ['Địa bàn chưa khai mã xã — nhờ quản trị viên khai mã xã của địa bàn trên máy chủ']
    thieu += [] if ma or not ma_xa else ['Chưa có tờ bản đồ / số thửa' + (' ở dòng đầu bảng thửa' if mau == 'nnN' else '')]
    if ma and not don_dkdd.is_ddk_code(ma):
        thieu.append(f'Mã {ma} không hợp lệ — tờ bản đồ và số thửa chỉ gồm chữ số (tối đa 5, có thể thêm một chữ cái), ví dụ tờ 23 thửa 67')
    thieu += [] if thon_ds else [f'Địa bàn chưa có danh sách {cap_dia_ban.hamlet(locality)} — nhờ quản trị viên khai danh sách {cap_dia_ban.hamlet(locality)} trên máy chủ']
    if thieu:
        raise _field_error('ma', 'Chưa lưu được: ' + '; '.join(thieu) + '.')
    chon = cfg.nfc(payload.thon or thon0)
    thon = next((t for t in thon_ds if cfg.normalize_tdp(t) == cfg.normalize_tdp(chon)), None) if chon else ''
    if thon is None:
        raise _field_error('thon', f'{cap_dia_ban.first_hamlet(locality)} "{chon}" không có trong danh sách {cap_dia_ban.hamlet(locality)} của địa bàn.')
    anh = _processed_images(session, request, user, locality, payload.don_id)
    if payload.chu_ky:
        ANH, cccd = TN.mod('anh'), TN.mod('cccd')
        try:
            anh['chu_ky'] = cccd.normalize_signature(base64.b64decode(payload.chu_ky, validate=True))
        except ANH.ImageTooLarge as e:
            raise ApiError(413, 'anh_qua_lon', TB.message_from_error(e)) from None
        except (cccd.Unsigned, ValueError, ANH.BrokenImage, ANH.InvalidImage) as e:
            raise ApiError(422, 'anh_hong', TB.message_from_error(e)) from None
    co = {k: bool(anh.get(k)) for k in ('chu_ky', 'truoc', 'sau')}
    canh_bao = error()[1].image_warnings(co)
    if payload.sua_id and not (co['truoc'] or co['sau']):
        # sửa đơn đã lưu đã có "GT.pdf" (đơn điện thoại gửi: không có ảnh thẻ để nạp lại): lưu không gửi GT mới nên GT cũ giữ nguyên
        sd = session.execute(select(M.RegistrationForm).where(M.RegistrationForm.id == _parse_form_id(payload.sua_id, 'sua_id'), M.RegistrationForm.dia_ban_id == locality.id)).scalar()
        if sd is not None and co_gt(sd):
            canh_bao = [c for c in canh_bao if c != error()[1].NO_ID_CARD_WARNING]
    if payload.chi_kiem:
        return JSONResponse({'ma': ma, 'thon': thon, 'thon_ds': thon_ds, 'canh_bao': canh_bao,
                             'da_co': _existing_form(session, user, locality.id, ma, payload.sua_id)}, headers=NO_STORE_HEADERS)
    if not thon:
        raise _field_error('thon', f'Chọn {cap_dia_ban.hamlet(locality)} của hồ sơ.')
    if payload.ngay:
        try:
            d['ngay'] = date.fromisoformat(payload.ngay)
        except ValueError:
            raise _field_error('ngay', 'Ngày trên đơn không hợp lệ.') from None
    pdf_ = _html_to_pdf(DD.form_html(_fill_form(mau, error()[1].attach_images(d, anh)), ma))
    if co['truoc'] or co['sau']:
        don_pdf, gt_pdf = _split_pdf(pdf_)
        if not gt_pdf:
            raise ApiError(422, 'loi_pdf', 'PDF tạo ra thiếu trang CCCD — thử lại.')
    else:
        don_pdf, gt_pdf = pdf_, None

    def b64(b):
        return base64.b64encode(b).decode() if b else None
    return JSONResponse({'ma': ma, 'thon': thon, 'thon_ds': thon_ds, 'mau': mau, 'ho_ten': ' '.join(str(d.get('ho_ten') or '').split()),
                         'so_thua': len(ds) if mau == 'nnN' else 1, 'canh_bao': canh_bao,
                         'ngay': (d.get('ngay') or TN.today()).isoformat(),      # ngày in trên đơn vừa dựng (trang giữ kèm đơn: form.ngay_don)
                         'tep': {'don': b64(don_pdf), 'cccd': b64(gt_pdf), **{k: b64(anh.get(k)) for k in ('chu_ky', 'truoc', 'sau')}}},
                        headers=NO_STORE_HEADERS)


def _existing_form(session, user, locality_id, code, edit_id):
    """Đơn đã lưu (chưa hủy) cùng mã ở địa bàn — hộp Lưu lên máy chủ báo trước (lưu đơn mới trùng mã thì POST /dia-ban/{id}/don từ chối
    409 trung_ma), như `da_co` của POST /api/nhap-don/luu-ho-so/kiem trên máy: {id, thon, ho_ten, ngay (dd/mm/yyyy), co_gt, trang_thai,
    phien_ban}; đơn đó còn `da_luu` mà thiếu CCCD → trang hiện nút Bổ sung CCCD (POST /don/{id}/bo-sung-cccd). sua_id: đơn đã lưu đang
    sửa — chính nó không tính. Không có → None. Đơn đó của người khác cùng địa bàn: trả đủ như đơn của mình (24/11/2026 — cùng địa
    bàn xem và sửa đơn của nhau; trước đó chỉ ngày + trạng thái kèm `cua_nguoi_khac`). Không có đơn mà mã
    đã OCR ở phiên nào của địa bàn (18/11/2026 — như chuyen.kiem_trung ddk=True trên máy)
    → {'id': 0, …, 'trang_thai': 'da_ocr', 'phien_ocr': [mã phiên]} — Lưu sẽ bị từ chối; đơn đang sửa giữ mã cũ thì không tính."""
    config, ingest = TN.error()[:2]
    khoa = config.dossier_code_key(ingest.code_from_folder(code) or code)
    cau = select(M.RegistrationForm).where(M.RegistrationForm.dia_ban_id == locality_id, M.RegistrationForm.khoa_ma == khoa, M.RegistrationForm.trang_thai != 'huy')
    sua = _parse_form_id(edit_id, 'sua_id') if edit_id else None
    if sua:
        cau = cau.where(M.RegistrationForm.id != sua)
    d = session.execute(cau.order_by(M.RegistrationForm.id.desc()).limit(1)).scalar()
    if d is None:
        if sua and session.execute(select(M.RegistrationForm.khoa_ma).where(M.RegistrationForm.id == sua, M.RegistrationForm.dia_ban_id == locality_id)).scalar() == khoa:
            return None
        da_ocr = ma_da_ocr(session, locality_id, khoa)
        return {'id': 0, 'thon': '', 'ho_ten': '', 'ngay': '', 'co_gt': True, 'trang_thai': 'da_ocr', 'phien_ban': 0,
                'phien_ocr': da_ocr} if da_ocr else None
    return {'id': d.id, 'thon': d.thon, 'ho_ten': d.ho_ten, 'ngay': d.ngay_luu.strftime('%d/%m/%Y'), 'co_gt': co_gt(d),
            'trang_thai': d.trang_thai, 'phien_ban': d.phien_ban}


def _split_pdf(pdf_bytes):
    """DD.split_pdf: trang đơn / trang CCCD; PDF trình duyệt tạo ra mà không đọc được → 422 loi_pdf (như tach của 8501)."""
    from pypdf.errors import PyPdfError
    DD, _, TB = error()
    try:
        return DD.split_pdf(pdf_bytes)
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise ApiError(422, 'loi_pdf', f'PDF tạo ra không tách được trang CCCD — thử lại ({TB.message_from_error(e)}).') from None


# ------------------------------------------------------------------------------------------------------------ dấu phân loại Bước 1
@router.post('/dia-ban/{id_}/nhap-don/thua')
def tra_thua(id_: int, payload: _F.ParcelLookup, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Tờ / thửa đang gõ có trong danh sách phân loại Bước 1 của địa bàn không — như POST /api/nhap-don/thua của 8501, dữ liệu là Bước 1
    + quy chủ trên máy chủ (ban_do.du_lieu cả xã — cùng nguồn trang Bản đồ); tra bằng nhap_don_form.parcel_lookup. Không ghi gì."""
    from trung_tam import ban_do as BDT
    locality = _require_locality(session, user, id_, 'xem')
    dl = BDT.data(session, locality.id, '')
    co = bool(dl['dot'])
    return JSONResponse({'co_buoc1': co, 'loi': '', 'thua': error()[1].parcel_lookup(dl['gd1'], co, payload.thua)}, headers=NO_STORE_HEADERS)


# ------------------------------------------------------------------------------------------------------------ phiên đơn (tuyến)
@router.post('/dia-ban/{id_}/nhap-don/phien')
def mo_phien(id_: int, payload: PhienVao, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Mở phiên đơn: id còn mở (của mình, địa bàn này) → lại là đơn đang mở mới nhất; không thì đơn đang mở mới (routers/don_mo.mo)."""
    _require_locality(session, user, id_, 'sua')
    cu = _parse_form_id(payload.id, 'id') if payload.id else None
    r = DM.mo(id_, DM.MoVao(id=cu), user, session)
    d = session.get(M.OpenForm, r['id'])
    store, kd = _form_store(request)
    if cu is None or cu != d.id:
        kd.clean_up()                                    # ảnh đã xử lý của đơn cũ hơn 24 giờ
    return _session_status_response(session, user, d, _process_images(session, store, kd, d))


@router.get('/dia-ban/{id_}/nhap-don/phien')
def hoi_phien(id_: int, request: Request, id: str = Query(..., max_length=40), user: CurrentUser = SIGN_IN, session: Session = SESSION):
    _require_locality(session, user, id_, 'sua')
    d = _open_form(session, id_, _parse_form_id(id, 'id'))
    if d is None:
        raise ApiError(404, NOT_FOUND, 'Đơn điện thoại này đã đóng — tải lại trang (F5).')
    store, kd = _form_store(request)
    return _session_status_response(session, user, d, _process_images(session, store, kd, d))


class _ImageUploadForm(TL.Form):
    don_id: str = Field(..., max_length=40)
    loai: Literal['truoc', 'sau', 'chu_ky']
    tep: UploadFile
    qr: list[UploadFile] = Field(default_factory=list)


# vùng mã QR cắt từ ảnh chụp gốc trình duyệt gửi kèm mặt thẻ đã cắt (02/12/2026 — cat_anh/cat_trang.ts vungQr): đọc QR trên đó trước thẻ
# 1012 px; tệp lạ / quá cỡ bỏ qua. Cửa Rust: nhap_don_anh.rs QR_SO_TOI_DA / QR_TOI_DA.
MAX_QR_REGIONS = 2
MAX_QR_BYTES = 8 * 1024 * 1024


@router.post('/dia-ban/{id_}/nhap-don/anh')
async def nap_anh(id_: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Ảnh chọn từ file / Ký trên màn hình → ảnh gốc của đơn đang mở (như điện thoại gửi — routers/don_mo.nhan_anh) rồi xử lý ngay.
    Thẻ CCCD (truoc / sau) nhận cả file PDF quét như 8501: lấy trang đầu thành ảnh PNG (core/nhap_don_form.first_page_png) rồi đi tiếp
    như ảnh — ảnh gốc giữ trong đơn đang mở là trang PNG đó; chữ ký không nhận PDF. Quyền sửa địa bàn kiểm TRƯỚC khi nhận tệp; PDF
    giải mã trong tiến trình con có hạn giờ / trần bộ nhớ (BM-11 — trung_tam/tai_len, trung_tam/giai_ma)."""
    await run_in_threadpool(_require_locality, session, user, id_, 'sua')
    await run_in_threadpool(release, session)
    async with TL.receive(request, _ImageUploadForm) as payload:
        return await run_in_threadpool(_save_uploaded_image, session, user, request, id_, payload.don_id, payload.loai, payload.tep, payload.qr)


def _qr_regions(regions):
    """Các vùng mã QR gửi kèm (JPEG ≤ QR_TOI_DA, tối đa QR_SO_TOI_DA) → [bytes]."""
    ra = []
    for t in (regions or [])[:MAX_QR_REGIONS]:
        b = t.file.read(MAX_QR_BYTES + 1)
        if len(b) <= MAX_QR_BYTES and b[:3] == b'\xff\xd8\xff':
            ra.append(b)
    return ra


def _save_uploaded_image(session, user, request, id_, form_id, kind, file, qr_regions=()):
    du_lieu = file.file.read(DM.MAX_IMAGE_BYTES + 1)
    if len(du_lieu) > DM.MAX_IMAGE_BYTES:
        raise ApiError(413, 'qua_lon', 'Ảnh quá lớn (tối đa 25 MB).')
    if du_lieu[:5] == b'%PDF-':
        if kind == 'chu_ky':
            raise ApiError(415, 'anh_sai', 'Chữ ký phải là file ảnh JPG / PNG chỉ có chữ ký (không nhận PDF).', truong='tep')
        try:
            du_lieu = GM.first_page_png(du_lieu)
        except GM.Overdue as e:
            raise ApiError(422, GM.TIMEOUT_CODE, str(e), truong='tep') from None
        except GM.TooHeavy as e:
            raise ApiError(413, GM.MEMORY_CODE, str(e), truong='tep') from None
        except ApiError:                                  # 503 qua_tai: đủ tiến trình con giải mã đang chạy
            raise
        except Exception as e:  # noqa: BLE001 — PDF hỏng / không render được: báo câu, không 500
            raise ApiError(415, 'anh_sai', f'Không đọc được trang đầu của PDF: {error()[2].message_from_error(e)}', truong='tep') from None
    elif not (du_lieu[:3] == b'\xff\xd8\xff' or du_lieu[:8] == b'\x89PNG\r\n\x1a\n'):
        raise ApiError(415, 'anh_sai', 'Chỉ nhận ảnh JPEG / PNG, hoặc file PDF quét thẻ CCCD.', truong='tep')
    d = _open_form(session, id_, _parse_form_id(form_id), lock=True)
    if d is None:
        raise ApiError(404, NOT_FOUND, 'Đơn điện thoại này đã đóng — tải lại trang (F5).')
    store, kd = _form_store(request)
    DM.nhan_anh(session, store, user, d, kind, du_lieu)
    return _session_status_response(session, user, d, _process_images(session, store, kd, d, {kind: _qr_regions(qr_regions)} if kind != 'chu_ky' else None))


# ------------------------------------------------------------------------------------------------------------ sửa đơn đã lưu
SAVED_IMAGE_COLUMNS = {'chu_ky': 'tep_chu_ky_id', 'truoc': 'tep_truoc_id', 'sau': 'tep_sau_id'}
# dải Đơn đã lưu khi nạp đơn điện thoại gửi (17/11/2026) — cùng câu ở docs/giao-dien.md mục 3c
PHONE_REBUILT_NOTE = ('Đơn điện thoại gửi: Lưu thay đổi dựng lại "{ma} - GCN.pdf" từ mẫu (thay bản điện thoại gửi); sau đó điện thoại sửa '
                   'rồi gửi lại đơn này sẽ bị từ chối, không đè bản sửa ở đây.')
TRANSFERRED_NOTE = ('Đơn đã chuyển vào OCR: Lưu thay đổi gỡ kết quả OCR cũ của đơn khỏi phiên (dòng rà soát Loại bỏ) và đưa đơn về Đã lưu '
                 '— bấm Chuyển vào OCR để OCR lại.')
PHONE_ID_PDF_NOTE = 'CCCD: giữ "{ma} - GT.pdf" điện thoại gửi (không có ảnh hai mặt thẻ để nạp vào form); chọn ảnh thẻ mới thì thay.'
PHONE_ID_SPLIT_NOTE = ('CCCD: hai mặt thẻ lấy từ "{ma} - GT.pdf" điện thoại gửi; Lưu thay đổi dựng lại trang CCCD theo mẫu đơn (chọn ảnh thẻ '
               'mới thì thay).')


def _id_card_from_pdf(session, store, user, form):
    """Đơn chỉ có "<Mã> - GT.pdf" (app Bá Nin Quét gửi PDF CCCD, không ảnh hai mặt thẻ — 19/11/2026): tách trang 1, 2 thành ảnh mặt trước /
    sau (core/nhap_don_form.card_images_from_gt_pdf), ghi vào kho tệp như ảnh gốc điện thoại gửi → {loại: (tep_id, sha256, ảnh đã là thẻ)}.
    GT.pdf không còn trong kho / không đọc được → {} (giữ GT.pdf như cũ, form không có ảnh thẻ)."""
    import hashlib
    try:
        # GT.pdf do điện thoại gửi: giải mã trong tiến trình con có hạn giờ / trần bộ nhớ (BM-11, trung_tam/giai_ma)
        trang = GM.card_images_from_gt_pdf(store.open_file(session.get(M.FileRecord, form.tep_cccd_id).sha256).read_bytes())
    except NoFile:
        return {}
    except ApiError:                                      # 503 qua_tai: máy chủ đang giải mã đủ tệp — mở lại sau vài giây
        raise
    except Exception:  # noqa: BLE001 — PDF hỏng / lạ / quá hạn: không chặn việc mở đơn để sửa
        return {}
    ra = {}
    for loai, (b, la_the) in zip(('truoc', 'sau'), trang):
        sha = hashlib.sha256(b).hexdigest()
        store.receive_file(sha, [b])
        DK._record_upload(session, user, form.dia_ban_id, sha, len(b))
        ra[loai] = (TN.file_id(session, sha, len(b)), sha, la_the)
    return ra


@router.post('/dia-ban/{id_}/nhap-don/mo-da-luu')
def mo_da_luu(id_: int, payload: MoDaLuuVao, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Nạp một đơn đã lưu vào form để sửa — như POST /api/nhap-don/da-luu/mo của 8501: đơn đang mở MỚI của người dùng (thành phiên đơn
    của trang; điện thoại đã ghép chụp lại CCCD / ký lại vào đó) chép sẵn chữ ký + hai mặt thẻ ĐÃ xử lý của đơn (không xử lý lại), họ tên
    / số CCCD của phiên lấy từ ô đã lưu (trang không điền đè ô đã sửa tay). Trả ô nhập đã giữ lúc lưu (form.o_nhap) + ma_khach, phien_ban
    để trang lưu lại ĐÚNG đơn này (POST /dia-ban/{id}/don — đơn đã đổi từ lúc đọc → 409 du_lieu_doi). Không đổi gì ở đơn đã lưu. Đã hủy → 409;
    đơn đã chuyển vào OCR mở được kèm CAU_DA_CHUYEN. Đơn điện thoại gửi (17/11/2026): ô nhập dựng từ bản ghi app (form_dien_thoai), ngày
    in trên đơn = ngày của đơn trên điện thoại. App chỉ gửi chữ ký + "GT.pdf" (không ảnh hai mặt thẻ): từ 19/11/2026 đơn có GT.pdf mà
    không ảnh thẻ thì trang 1, 2 của GT.pdf thành ảnh mặt trước / sau của phiên (_the_tu_gt) — form và bản xem trước có trang CCCD;
    ảnh đã là tấm thẻ app cắt thì dùng thẳng, không thì cắt như ảnh chụp. Không tách được → phiên chỉ có chữ ký, GT.pdf giữ như cũ."""
    _require_locality(session, user, id_, 'sua')
    don = session.execute(select(M.RegistrationForm).where(M.RegistrationForm.id == _parse_form_id(payload.id, 'id'), M.RegistrationForm.dia_ban_id == id_)).scalar()
    if don is None:                                         # đơn của người khác cùng địa bàn mở được (24/11/2026)
        raise ApiError(404, NOT_FOUND, 'Không có đơn này (có thể đã bị xóa).')
    if don.trang_thai == 'huy':
        raise ApiError(409, 'da_huy', 'Đơn này đã hủy.')
    o_nhap, canh_bao, ngay_dt = (don.form or {}).get('o_nhap'), [], None
    tu_dt = _F.is_phone_form(don.form)
    if tu_dt:
        # đơn điện thoại gửi, chưa sửa trên máy tính: đổi bản ghi của app sang ô nhập của trang (17/11/2026)
        dt = _F.phone_form_input(don.form)
        o_nhap, ngay_dt = dt['o_nhap'], dt['ngay_don']
        canh_bao = [PHONE_REBUILT_NOTE.format(ma=don.ma)]
    if not isinstance(o_nhap, dict) or not o_nhap:
        raise ApiError(422, 'khong_co_form', 'Đơn này lưu không kèm nội dung ô nhập — không nạp lại để sửa ở đây được; hủy đơn rồi nhập lại.')
    store, kd = _form_store(request)
    tep = {loai: getattr(don, cot) for loai, cot in SAVED_IMAGE_COLUMNS.items() if getattr(don, cot)}
    sha = dict(session.execute(select(M.FileRecord.id, M.FileRecord.sha256).where(M.FileRecord.id.in_(tep.values()))).all()) if tep else {}
    tach = _id_card_from_pdf(session, store, user, don) if don.tep_cccd_id and not (don.tep_truoc_id or don.tep_sau_id) else {}
    if tach:
        canh_bao.append(PHONE_ID_SPLIT_NOTE.format(ma=don.ma))
    elif tu_dt and don.tep_cccd_id and not don.tep_truoc_id:
        canh_bao.append(PHONE_ID_PDF_NOTE.format(ma=don.ma))
    if tu_dt:
        canh_bao += dt['chua_chuyen']
    if don.trang_thai == 'da_chuyen':
        canh_bao.append(TRANSFERRED_NOTE)
    luc = datetime.now(TN.VN_TIME).isoformat(timespec='seconds')
    anh = {loai: {'tep_id': tid, 'sha256': sha[tid], 'luc': luc} for loai, tid in tep.items()}
    kq = {loai: {'sha256': sha[tid], 'cat': loai != 'chu_ky', 'canh_bao': [], 'san': True} for loai, tid in tep.items()}
    for loai, (tid, s, la_the) in tach.items():
        anh[loai] = {'tep_id': tid, 'sha256': s, 'luc': luc}
        if la_the:                                      # tấm thẻ app đã cắt: chép thẳng; trang khác → _xu_ly cắt như ảnh chụp
            kq[loai] = {'sha256': s, 'cat': True, 'canh_bao': [], 'san': True}
    d = M.OpenForm(dia_ban_id=id_, nguoi_dung_id=user.user.id, thiet_bi_id=user.device.id, anh=anh,
                ket_qua={'anh': kq,
                         'cccd': {'so': str(o_nhap.get('cccd') or '').strip()[:40], 'ho_ten': ' '.join(str(o_nhap.get('ho_ten') or '').split())[:200],
                                  'nguon': 'da_luu'}})
    session.add(d)
    session.flush()
    session.refresh(d)
    dong_bo.emit(session, 'them', DM.EVENT_OBJECT, d.id, id_, {'phien_ban': d.phien_ban})
    nhat_ky.write(session, user, 'them', DM.EVENT_OBJECT, d.id, after={'tu_don': don.ma}, locality_id=id_)
    kd.clean_up()                                        # ảnh đã xử lý của đơn cũ hơn 24 giờ
    p = _process_images(session, store, kd, d)
    try:                                                # ngày in trên đơn: trang giữ kèm lúc lưu (form.ngay_don — lần sửa gần nhất), không có → ngày lưu
        ngay_don = ngay_dt or date.fromisoformat(str(don.form.get('ngay_don') or ''))
    except ValueError:
        ngay_don = don.ngay_luu
    return JSONResponse({'id': str(don.id), 'ma': don.ma, 'thon': don.thon, 'mau': don.mau, 'form': o_nhap,
                         'luu_luc': don.tao_luc.astimezone(TN.VN_TIME).strftime('%Y-%m-%d %H:%M') if don.tao_luc else '',
                         'phien': _session_status(session, user, d, p), 'co_chu_ky': don.tep_chu_ky_id is not None,
                         'ngay_don': ngay_don.strftime('%d/%m/%Y'), 'ma_khach': don.ma_khach, 'phien_ban': don.phien_ban,
                         'tu_dien_thoai': tu_dt, 'canh_bao': canh_bao}, headers=NO_STORE_HEADERS)


# ------------------------------------------------------------------------------------------------------------ Lưu vào hồ sơ đơn ĐKĐĐ
class LuuHoSoVao(BaseModel):
    id: str = Field(min_length=1, max_length=40)    # đơn đã lưu (don_dkdd) — trang vừa lưu bằng POST /dia-ban/{id}/don
    phien_ban: int                                  # bản vừa đọc (phản hồi của POST /don) — đơn đổi giữa chừng → 409 du_lieu_doi
    don_id: str = Field('', max_length=40)          # đơn đang mở của trang: kết quả đọc thẻ CCCD (mã QR) cho dòng báo cáo


ALREADY_IN_OCR_MESSAGE = 'Đơn này đã ở trong phiên OCR đơn ĐKĐĐ (đã chuyển vào OCR) — không ghi lại.'


def _id_card_result(session, request, user, locality, form_id):
    """Kết quả đọc thẻ CCCD của đơn đang mở `don_id` (so, ho_ten, ngay_sinh, gioi_tinh, dia_chi, nguon — như cccd_cua của 8501); không có
    ở địa bàn / đã đóng / chưa có thẻ → {} (dòng báo cáo ghi thiếu CCCD như Bước 4)."""
    if not form_id:
        return {}
    d = _open_form(session, locality.id, _parse_form_id(form_id))
    if d is None:
        return {}
    store, kd = _form_store(request)
    return dict(_process_images(session, store, kd, d).get('cccd') or {})


def _complete_id_card(session, store, form, id_card, number):
    """Kết quả đọc thẻ để ghi dòng báo cáo. Đơn đã lưu mở lại để sửa thì phiên đơn chỉ có số + họ tên của ô đã lưu (mo_da_luu, nguon
    'da_luu') → bù ngày sinh, giới tính, thường trú từ kết quả đọc giữ kèm đơn (form.cccd); không có (đơn lưu trước 22/11/2026, đơn điện
    thoại gửi) thì đọc lại hai mặt thẻ đã lưu. Chỉ bù khi đúng số CCCD của đơn. Thẻ vừa đọc ở phiên này (qr / ocr) giữ nguyên."""
    if id_card.get('nguon') not in (None, '', 'da_luu'):
        return id_card
    number = id_card.get('so') or str(number or '').strip()
    giu = (form.form or {}).get('cccd') or {}
    if giu.get('so') != number:
        ids = [form.tep_truoc_id, form.tep_sau_id]
        sha = dict(session.execute(select(M.FileRecord.id, M.FileRecord.sha256).where(M.FileRecord.id.in_([i for i in ids if i]))).all())
        try:
            anh = [store.open_file(sha[i]).read_bytes() if i else None for i in ids]
        except NoFile:
            return id_card
        giu = (TN.mod('cccd').read_cccd(*anh) if any(anh) else None) or {}
    if not number or giu.get('so') != number:
        return id_card
    return {**giu, **({'ho_ten': id_card['ho_ten']} if id_card.get('ho_ten') else {})}


@router.post('/dia-ban/{id_}/nhap-don/luu-ho-so')
def save_dossier(id_: int, payload: LuuHoSoVao, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    """Lưu vào hồ sơ đơn ĐKĐĐ (18/11/2026 — hộp cùng tên của trang trên máy, POST /api/nhap-don/luu-ho-so của 8501): đơn đã lưu `id` (vừa
    Lưu lên máy chủ — có PDF đơn + ô nhập đã giữ ở form.than) ghi THẲNG vào phiên ddk_<thôn>: hồ sơ (JSON + PDF), dòng Biểu 01 "Đã
    kiểm" (không OCR, không rà soát), hồ sơ quét đơn ĐKĐĐ của thôn, hẹn ghi sổ theo dõi nền (trung_tam/don_phien.ghi_phien) — rồi đơn
    thành Đã chuyển như lúc Chuyển vào OCR xong (chuyen.nguon 'nhap_don', không việc máy thợ). Đơn không có ở địa bàn này → 404; đã
    hủy → 409 da_huy; đã chuyển → 409 da_chuyen; phien_ban lệch → 409 du_lieu_doi; mã đã OCR / đã có trong hồ sơ quét → 409 trung_ma;
    máy thợ đang OCR phiên đó → 409 dang_ocr; chưa ghi gì khi bị từ chối. → đơn (ra_don) + 'phien' {phien, so_dong}.
    Bản Rust: rust/crates/may_chu/src/tuyen_ghi/nhap_don_ho_so.rs (đổi _cccd_cua / _du_the ở đây thì đổi ở đó)."""
    locality = _require_locality(session, user, id_, 'sua')
    store = request.app.state.file_store
    if store is None:
        raise ApiError(503, 'chua_cau_hinh', 'Máy chủ chưa cấu hình kho tệp — báo quản trị viên.')
    cu = dong_bo.replay(session, user, replay)
    if cu is not None:
        return cu
    lich_su.set(session, source='nhap_don')
    don = session.execute(select(M.RegistrationForm).where(M.RegistrationForm.id == _parse_form_id(payload.id, 'id'), M.RegistrationForm.dia_ban_id == id_)
                        .with_for_update()).scalar()
    if don is None:
        raise ApiError(404, NOT_FOUND, 'Không có đơn này (có thể đã bị xóa).')
    if don.trang_thai == 'huy':
        raise ApiError(409, 'da_huy', 'Đơn này đã hủy.')
    if don.trang_thai == 'da_chuyen':
        raise ApiError(409, 'da_chuyen', ALREADY_IN_OCR_MESSAGE, hien_tai=DK.ra_don(don))
    if payload.phien_ban != don.phien_ban:
        raise ApiError(409, DATA_CHANGED, 'Đơn này vừa được người khác sửa — chưa ghi vào hồ sơ; bấm lại đơn ở cột Theo ngày để lấy bản mới.',
                     hien_tai=DK.ra_don(don))
    if not don.tep_don_id:
        raise ApiError(422, 'chua_co_tep', 'Đơn này chưa có file PDF đơn — lưu lại đơn rồi thử lại.')
    luu = (don.form or {}).get('than')
    if not isinstance(luu, dict) or not luu.get('mau'):
        raise ApiError(422, 'khong_co_form', 'Đơn này lưu không kèm nội dung form (đơn điện thoại gửi) — sửa đơn rồi lưu lại, hoặc bấm Chuyển '
                                          'vào OCR.')
    try:
        payload = DonWeb(mau=luu['mau'], du_lieu=luu.get('du_lieu') or {}, don_id=payload.don_id)
    except ValueError:
        raise ApiError(422, 'khong_co_form', 'Nội dung form đã lưu của đơn này không đọc được — bấm Chuyển vào OCR.') from None
    kinh_gui, dia_danh, ch = _addressee_and_place(session, locality)
    mau, d = _prepare_form(payload, kinh_gui, dia_danh)
    cccd = _complete_id_card(session, store, don, _id_card_result(session, request, user, locality, payload.don_id), d.get('cccd'))
    ket = DPT.write_session(session, store, user, locality, don, mau, d, cccd, locality.ma_xa or ch.get('ma_xa') or '')
    if cccd.get('so') and cccd.get('ngay_sinh'):
        don.form = {**don.form, 'cccd': {k: cccd.get(k) or '' for k in DK.ID_CARD_FIELDS}}      # lần sửa sau dùng lại, không đọc lại thẻ
    luc = datetime.now(TN.VN_TIME).isoformat(timespec='seconds')
    don.trang_thai, don.chuyen = 'da_chuyen', {'luc': luc, 'tep': ket['tep'], 'nguon': 'nhap_don', 'phien': ket['phien']}
    don.phien_ban, don.sua_luc = don.phien_ban + 1, func.now()
    session.flush()
    nhat_ky.write(session, user, 'luu_ho_so', DK.EVENT_OBJECT, don.id, after={'ma': don.ma, 'phien': ket['phien'], 'so_dong': ket['so_dong']},
                locality_id=id_)
    DK._publish_form_event(session, 'sua', don)
    session.refresh(don)
    return dong_bo.reply(session, replay, 200, {**DK.ra_don(don, DK._file_hashes(session, [don])),
                                             'phien': {'phien': ket['phien'], 'so_dong': ket['so_dong']}})


# ------------------------------------------------------------------------------------------------------------ Chỉ in CCCD
# 29/12/2026 (Walter chốt): tab Chỉ in CCCD cạnh Đơn đăng ký / Thông báo kết quả — chụp hai mặt thẻ rồi in một tờ A4, không điền
# thửa, không tạo đơn, mặc định không lưu hồ sơ. Mỗi người một phiên đơn đang mở riêng (phien ở trên); ảnh mặt thẻ đã cắt/nắn của
# pipeline sẵn có (_xu_ly) lấy qua anh-the để xem trước/in trên trình duyệt, PDF dựng ở máy chủ như tuyến pdf, nút Lưu kèm người
# chép hai mặt thẻ sang đơn đang nhập ở form (gan). Bản Rust parity 30/12/2026 (nhap_don_chi_in.rs) chỉ bật bằng dòng đích danh
# CHI_DICH_DANH — production vẫn chạy Python tới khi Walter chốt bật từng tuyến sau khi đo parity.
CARD_WIDTH_MM = 85.6                      # CCCD in đúng cỡ thật như trang CCCD của đơn (don_dang_ky.ID_CARD_WIDTH_MM)
CARD_HEIGHT_MM = 54.0
MAX_PRINT_PAGES = 50                    # một lượt in Chỉ in CCCD tối đa chừng này người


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
    trang: list[TrangInVao] = Field(default=[], max_length=MAX_PRINT_PAGES)


class GanVao(BaseModel):
    tu_don_id: str = Field('', max_length=40)       # phiên Chỉ in CCCD của người đang chọn
    den_don_id: str = Field('', max_length=40)      # đơn đang nhập ở form


def _clamp_adjustment(adjustment: ChinhMatVao):
    """(xoay, phong, dx, dy) đã kẹp — cùng quy tắc chi-in-cccd.ts chuanChinh của trang."""
    xoay = (round(adjustment.xoay / 90) * 90) % 360
    kep = lambda v, thap, cao: min(cao, max(thap, v if v == v and abs(v) != float('inf') else thap))  # noqa: E731
    return xoay, kep(adjustment.phong, 1.0, 3.0), kep(adjustment.dx, -0.5, 0.5), kep(adjustment.dy, -0.5, 0.5)


def _crop_box(width, height, zoom, offset_x, offset_y):
    """Hộp cắt (x0, y0, x1, y1) khi phóng/kéo — cùng công thức chi-in-cccd.ts hopCat của trang."""
    w, h = width / zoom, height / zoom
    x0 = min(width - w, max(0.0, width / 2 + offset_x * w - w / 2))
    y0 = min(height - h, max(0.0, height / 2 + offset_y * h - h / 2))
    return x0, y0, x0 + w, y0 + h


def _adjusted_card_image(data: bytes, adjustment: ChinhMatVao) -> bytes:
    """Ảnh mặt thẻ đã xử lý → bytes JPEG sau khi cắt theo phóng/kéo rồi xoay bước 90 (Pillow; ảnh hỏng → giữ nguyên bytes)."""
    import io

    from PIL import Image, UnidentifiedImageError
    xoay, phong, dx, dy = _clamp_adjustment(adjustment)
    if not xoay and phong == 1 and not dx and not dy:
        return data
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except (UnidentifiedImageError, OSError, ValueError):
        return data
    im = im.convert('RGB')
    if phong != 1 or dx or dy:
        im = im.crop(tuple(round(v) for v in _crop_box(im.width, im.height, phong, dx, dy)))
    if xoay:
        im = im.rotate(-xoay, expand=True)          # xoay theo chiều kim đồng hồ như CSS rotate của trang
    ra = io.BytesIO()
    im.save(ra, 'JPEG', quality=92)
    return ra.getvalue()


def _card_side_image(session, request, locality, form_id, kind):
    """bytes ảnh mặt thẻ ĐÃ cắt/nắn của đơn đang mở `don_id` (xử lý nếu chưa — _xu_ly), chưa có mặt đó → None."""
    d = _open_form(session, locality.id, _parse_form_id(form_id))
    if d is None:
        raise ApiError(404, NOT_FOUND, 'Phiên chụp này đã đóng — tải lại trang (F5).')
    store, kd = _form_store(request)
    _process_images(session, store, kd, d)
    return kd.image(_open_form_key(d), kind)


@router.get('/dia-ban/{id_}/nhap-don/anh-the/{loai}')
def anh_the(id_: int, loai: Literal['truoc', 'sau'], request: Request, don_id: str = Query(..., max_length=40),
            user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Ảnh một mặt thẻ đã cắt/nắn của phiên Chỉ in CCCD (xem trước/in trên trình duyệt); mỗi lượt xem ghi nhật ký xem giấy tờ
    (BM-7, gộp theo giờ như xem ảnh gốc). Chưa có mặt đó → 404 chua_co_anh."""
    locality = _require_locality(session, user, id_, 'sua')
    du_lieu = _card_side_image(session, request, locality, don_id, loai)
    if not du_lieu:
        raise ApiError(404, 'chua_co_anh', 'Chưa có ảnh mặt thẻ này — chụp trước rồi xem.')
    nhat_ky.write_view(session, user, DM.EVENT_OBJECT, _parse_form_id(don_id), DM.IMAGE_LABELS[loai], id_)
    return Response(du_lieu, media_type='image/jpeg', headers=NO_STORE_HEADERS)


@router.post('/dia-ban/{id_}/nhap-don/chi-in-cccd/pdf')
def chi_in_cccd_pdf(id_: int, payload: ChiInPdfVao, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """PDF Chỉ in CCCD: mỗi mục `trang` một tờ A4, hai mặt thẻ đúng cỡ thật xếp dọc giữa tờ (mặt thiếu để trống chỗ của nó),
    xoay/cắt theo chỉnh của trang; in bằng Chromium như tuyến pdf. Không trang nào có ảnh → 422."""
    locality = _require_locality(session, user, id_, 'sua')
    trang_html = []
    for t in payload.trang:
        mat = []
        for loai in ('truoc', 'sau'):
            du_lieu = _card_side_image(session, request, locality, t.don_id, loai)
            if du_lieu:
                b64 = base64.b64encode(_adjusted_card_image(du_lieu, getattr(t, loai))).decode()
                mat.append(f'<img src="data:image/jpeg;base64,{b64}" alt="">')
            else:
                mat.append('<div class="trong"></div>')
        if any('img' in m for m in mat):
            trang_html.append(f'<section class="trang">{mat[0]}{mat[1]}</section>')
    if not trang_html:
        raise _field_error('trang', 'Chưa có ảnh CCCD nào để in — chụp mặt trước, mặt sau trước.')
    html = ('<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>CCCD</title><style>'
            '@page { size: A4; margin: 0 } * { margin: 0; padding: 0; box-sizing: border-box }'
            '.trang { width: 210mm; height: 297mm; display: flex; flex-direction: column; align-items: center;'
            ' justify-content: center; gap: 12mm; page-break-after: always } .trang:last-child { page-break-after: auto }'
            f'.trang img, .trang .trong {{ width: {CARD_WIDTH_MM}mm; height: {CARD_HEIGHT_MM}mm; object-fit: contain }}'
            '</style></head><body>' + ''.join(trang_html) + '</body></html>')
    return _download_response(_html_to_pdf(html), 'application/pdf', 'CCCD.pdf', 'CCCD.pdf')


@router.post('/dia-ban/{id_}/nhap-don/chi-in-cccd/gan')
def chi_in_cccd_gan(id_: int, payload: GanVao, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Lưu kèm người: chép ảnh gốc hai mặt thẻ của phiên Chỉ in CCCD sang đơn đang nhập ở form (thay mặt cùng loại đang có),
    kết quả đọc thẻ của đơn đích bỏ đi để lần hỏi phiên kế xử lý/đọc lại; chữ ký của đơn đích giữ nguyên. → trạng thái phiên đích."""
    locality = _require_locality(session, user, id_, 'sua')
    tu = _open_form(session, locality.id, _parse_form_id(payload.tu_don_id, 'tu_don_id'))
    den = _open_form(session, locality.id, _parse_form_id(payload.den_don_id, 'den_don_id'), lock=True)
    if tu is None or den is None:
        raise ApiError(404, NOT_FOUND, 'Phiên chụp hoặc đơn đang nhập đã đóng — tải lại trang (F5).')
    mat = {loai: (tu.anh or {})[loai] for loai in ('truoc', 'sau') if (tu.anh or {}).get(loai)}
    if not mat:
        raise _field_error('tu_don_id', 'Người này chưa có ảnh CCCD để lưu kèm — chụp trước.')
    den.anh = {**(den.anh or {}), **mat}
    kq = dict(den.ket_qua or {})
    kq['anh'] = {k: v for k, v in (kq.get('anh') or {}).items() if k not in mat}
    kq.pop('cccd', None)
    den.ket_qua = kq
    DM._touch_open_form(session, den)
    nhat_ky.write(session, user, 'gan_cccd', DM.EVENT_OBJECT, den.id, after={'anh': [DM.IMAGE_LABELS[loai] for loai in mat]}, locality_id=id_)
    store, kd = _form_store(request)
    return _session_status_response(session, user, den, _process_images(session, store, kd, den))
