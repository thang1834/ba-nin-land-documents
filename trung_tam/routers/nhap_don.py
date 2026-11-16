"""Trang Nhập đơn đăng ký trên bản web (GĐ9-3, docs/ban-web.md): máy chủ trung tâm dựng giấy thay máy chủ giao diện 8501 — bản web không
có 8501. Cùng khuôn với /api/nhap-don/* của 8501 (ui/api/routers/nhap_don.py) để trang dùng một cách gọi; quy tắc là mã chung:
ô form → core/nhap_don_form (chuan_bi, thong_bao), điền mẫu / thông báo / HTML / PDF → core/don_dang_ky (tao_don, tao_thong_bao,
html_don, pdf_tu_html, tach_pdf, ma_ho_so). Mẫu Word là data/templates/word/ của gói mã máy chủ (dua_len.py gói kèm data/templates —
cùng mẫu với app). Kính gửi, địa danh dòng ký, mã xã, thôn theo địa bàn trong CSDL (don_dkdd.cau_hinh_cua), ngày làm đơn là hôm nay.

GET  /api/v1/dia-ban/{id}/nhap-don/mac-dinh?thon=   quyền xem — danh sách chọn của form (mẫu, loại đất, thời hạn, nguồn gốc, địa chỉ
                                                    thôn, gợi ý quy đổi tờ) như GET /api/nhap-don/mac-dinh
POST /api/v1/dia-ban/{id}/nhap-don/xem-truoc        quyền xem — {html, ten_file}: bản xem trước = bản in (đơn hoặc Thông báo — giay)
POST /api/v1/dia-ban/{id}/nhap-don/word             quyền xem — tệp .docx
POST /api/v1/dia-ban/{id}/nhap-don/pdf              quyền xem — tệp PDF A4 (Chromium không giao diện, như Edge trên máy)
POST /api/v1/dia-ban/{id}/nhap-don/dung-don         quyền sửa — dựng đơn để lưu (POST /dia-ban/{id}/don sau khi tải tệp lên theo
                                                    sha256): {ma, thon, thon_ds, mau, ho_ten, so_thua, canh_bao, tep {don, cccd,
                                                    chu_ky, truoc, sau} base64}; chi_kiem → chỉ mã + thôn; chu_ky (base64) + ngay: ký bù

Không ghi gì vào CSDL hay kho tệp; form nằm trong thân POST (không lên URL), trả lời no-store, không ghi nhật ký nội dung. Ảnh CCCD từ
điện thoại (đơn đang mở, routers/don_mo.py) chưa vào bản dựng trên máy chủ — việc sau của GĐ9-3. PDF: mỗi lúc tối đa PDF_CUNG_LUC
trình duyệt chạy (máy 2 OCPU); máy chủ chưa cài trình duyệt → 503 thieu_trinh_duyet (trien_khai/cai_dat.sh cài Chromium + phông)."""

import base64
import threading
from datetime import date
from urllib.parse import quote

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse, Response
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import tiep_nhan as TN
from trung_tam.csdl import PHIEN
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.routers.don_dkdd import cau_hinh_cua
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
KHONG_LUU = {'Cache-Control': 'private, no-store'}
PDF_CUNG_LUC = 2                        # trình duyệt in PDF chạy cùng lúc (mỗi lần ~1–3 s, vài trăm MB bộ nhớ)
PDF_CHO_GIAY = 60                       # chờ chỗ trống quá lâu → 503 ban
_PDF = threading.BoundedSemaphore(PDF_CUNG_LUC)
CAU_THIEU_TRINH_DUYET = ('Máy chủ chưa cài trình duyệt để tạo PDF — nhờ quản trị viên chạy lại bước cài đặt máy chủ. Tạm thời bấm In '
                         'rồi chọn máy in "Lưu dưới dạng PDF".')


def loi():
    """→ (core.don_dang_ky, core.nhap_don_form, core.thong_bao) — mã dùng chung với giao diện trên máy (RS.loi nạp sys.path ui/ + scripts/)."""
    RS.loi()
    from core import don_dang_ky, nhap_don_form, thong_bao
    return don_dang_ky, nhap_don_form, thong_bao


_, _F, _ = loi()


class DonWeb(_F.DonForm):
    """Thân xem trước / Word / PDF: mẫu, ô nhập, giấy (don / tb), ô Thông báo — như Don của 8501, không có phiên đơn điện thoại."""


class DungDonWeb(DonWeb):
    thon: str = Field('', max_length=120)
    ngay: str = Field('', max_length=10)            # ngày trên đơn (ký bù giữ ngày lưu đơn) — '' = hôm nay
    chu_ky: str = Field('', max_length=8_000_000)   # ảnh chữ ký (base64): ký bù bằng chữ ký điện thoại gửi máy chủ
    chi_kiem: bool = False                          # chỉ mã + thôn (hộp Lưu lên máy chủ), không dựng PDF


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
    """(Kính gửi, địa danh dòng ký, cấu hình app) theo địa bàn trong CSDL — thay địa bàn đang chọn của máy (kinh_gui_mac_dinh,
    dia_danh_mac_dinh); xã chưa có địa chỉ 2 cấp → Kính gửi giữ chữ sẵn trong mẫu (như app)."""
    DD = loi()[0]
    ch = cau_hinh_cua(phien, db)
    return DD.kinh_gui_mac_dinh(xa_moi=ch.get('xa_moi') or ''), ch.get('xa') or db.ten_xa, ch


def _chuan_bi(than, kinh_gui, dia_danh):
    _, F, _ = loi()
    try:
        mau, d = F.chuan_bi(than)
    except F.LoiForm as e:
        raise _sai(e.truong, str(e)) from None
    d.update(kinh_gui=kinh_gui, dia_danh=dia_danh)
    return mau, d


def _dien(mau, d):
    """tao_don; mọi lỗi của mẫu → 422 mau_loi (như dien() của 8501), không 500."""
    DD, _, TB = loi()
    try:
        return DD.tao_don(mau, d)
    except Exception as e:  # noqa: BLE001 — mẫu hỏng / thiếu ô: câu tiếng Việt, không lộ lỗi thư viện
        raise LoiApi(422, 'mau_loi', f'Không điền được mẫu đơn: {TB.cau_loi(e)} — nhờ quản trị viên kiểm ba mẫu Word của máy chủ.') from None


def _giay(phien, db, than):
    """(Document, tên file .docx, có phải thông báo) của giấy đang xem — đơn, hoặc Thông báo kết quả đăng ký dựng từ cùng các ô."""
    DD, F, TB = loi()
    kinh_gui, dia_danh, _ = _noi(phien, db)
    mau, d = _chuan_bi(than, kinh_gui, dia_danh)
    if than.giay == 'tb':
        try:
            tb = F.thong_bao(than)
        except F.LoiForm as e:
            raise _sai(e.truong, str(e)) from None
        try:
            doc = DD.tao_thong_bao(mau, d, tb)
        except Exception as e:  # noqa: BLE001 — như _dien
            raise LoiApi(422, 'mau_loi', f'Không dựng được thông báo: {TB.cau_loi(e)}') from None
        return doc, DD.ten_file_tb(mau, d), True
    return _dien(mau, d), DD.ten_file(mau, d), False


def _html(doc, tieu_de, la_tb):
    return loi()[0].html_don(doc, tieu_de, phong='Times New Roman' if la_tb else None)


def _pdf(h):
    """HTML → PDF bằng Chromium không giao diện (DD.pdf_tu_html), tối đa PDF_CUNG_LUC lần cùng lúc."""
    DD, _, TB = loi()
    if not DD.tim_trinh_duyet():
        raise LoiApi(503, 'thieu_trinh_duyet', CAU_THIEU_TRINH_DUYET)
    if not _PDF.acquire(timeout=PDF_CHO_GIAY):
        raise LoiApi(503, 'ban', 'Máy chủ đang tạo nhiều PDF cùng lúc — thử lại sau ít phút.')
    try:
        return DD.pdf_tu_html(h)
    except DD.LoiPdf as e:
        raise LoiApi(422, 'loi_pdf', TB.cau_loi(e)) from None
    except OSError as e:
        raise LoiApi(422, 'loi_pdf', f'Không tạo được PDF: {TB.cau_loi(e)}') from None
    finally:
        _PDF.release()


def _tai(noi_dung, kieu, ten, du_phong):
    ascii_ten = ten.encode('ascii', 'ignore').decode() or du_phong
    return Response(noi_dung, media_type=kieu, headers={
        **KHONG_LUU, 'Content-Disposition': f'attachment; filename="{ascii_ten}"; filename*=utf-8\'\'{quote(ten)}'})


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
    khoa = cfg.chuan_tdp(thon or '')
    mac = next((dc for t, dc in zip(ds_thon, dia_chi) if khoa and cfg.chuan_tdp(t) == khoa), '') if len(ds_thon) == len(dia_chi) else ''
    xa_moi = ch.get('xa_moi') or ''
    return JSONResponse({
        'dia_ban': db.ma, 'mau': [{'ma': m, 'nhan': DD.nhan_mau(m)} for m in DD.MAU], 'hom_nay': date.today().isoformat(),
        'dia_chi_thon': dia_chi, 'dia_chi_mac_dinh': mac,
        'loai_dat': {m: [[ma, ten] for ma, ten in DD.loai_dat(m)] for m in DD.MAU},
        'loai_dat_mac_dinh': {m: DD.loai_dat_mac_dinh(m, xa_moi=xa_moi) or '' for m in DD.MAU},
        'thoi_han': list(DD.THOI_HAN), 'nguon_goc': list(DD.NGUON_GOC), 'giay_to_mac_dinh': ['CCCD', '', ''], 'dien_thoai': False,
        'goi_y_to': DD.goi_y_quy_doi_to(ch.get('quy_doi_to'), db.ma)}, headers=KHONG_LUU)


@router.post('/dia-ban/{id_}/nhap-don/xem-truoc')
def xem_truoc(id_: int, than: DonWeb, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Bản xem trước = bản in: HTML của html_don dựng từ chính file Word đã điền; tiêu đề = tên file bỏ .docx."""
    db = _dia_ban(phien, ai, id_, 'xem')
    doc, ten, la_tb = _giay(phien, db, than)
    return JSONResponse({'html': _html(doc, ten.removesuffix('.docx'), la_tb), 'ten_file': ten}, headers=KHONG_LUU)


@router.post('/dia-ban/{id_}/nhap-don/word')
def word(id_: int, than: DonWeb, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    db = _dia_ban(phien, ai, id_, 'xem')
    doc, ten, la_tb = _giay(phien, db, than)
    return _tai(loi()[0].docx_bytes(doc), loi()[0].MIME_DOCX, ten, 'Thong_bao.docx' if la_tb else 'Don_dang_ky.docx')


@router.post('/dia-ban/{id_}/nhap-don/pdf')
def pdf(id_: int, than: DonWeb, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Một file A4 giống hệt bản in."""
    db = _dia_ban(phien, ai, id_, 'xem')
    doc, ten, la_tb = _giay(phien, db, than)
    ten_pdf = ten.removesuffix('.docx') + '.pdf'
    return _tai(_pdf(_html(doc, ten_pdf.removesuffix('.pdf'), la_tb)), 'application/pdf', ten_pdf, 'Thong_bao.pdf' if la_tb else 'Don_dang_ky.pdf')


@router.post('/dia-ban/{id_}/nhap-don/dung-don')
def dung_don(id_: int, than: DungDonWeb, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Dựng đơn để lưu lên máy chủ — như POST /api/nhap-don/dung-don của 8501: mã hồ sơ (mã xã + tờ + thửa), thôn (theo địa chỉ thửa
    khi không chọn), PDF đơn tách "<Mã> - GCN.pdf" / "<Mã> - GT.pdf". Thiếu mã xã / tờ / thửa / thôn → 422. Không ghi gì."""
    db = _dia_ban(phien, ai, id_, 'sua')
    DD, _, TB = loi()
    from ocr import don_dkdd
    kinh_gui, dia_danh, ch = _noi(phien, db)
    mau, d = _chuan_bi(than, kinh_gui, dia_danh)
    cfg = TN.loi()[0]
    thon_ds, dia_chi_ds = _thon(phien, db), RS.dia_chi_thon(phien, db)
    ds = DD.cac_thua(d) if mau == 'nnN' else []
    dc0 = ds[0].get('dia_chi') if ds else d.get('dia_chi_thua')
    thon0 = dict(zip(dia_chi_ds, thon_ds)).get(dc0 or '', '')
    ma_xa = db.ma_xa or ch.get('ma_xa') or ''
    ma = DD.ma_ho_so(mau, d, ma_xa)
    thieu = [] if ma_xa else ['Địa bàn chưa khai mã xã — nhờ quản trị viên khai mã xã của địa bàn trên máy chủ']
    thieu += [] if ma or not ma_xa else ['Chưa có tờ bản đồ / số thửa' + (' ở dòng đầu bảng thửa' if mau == 'nnN' else '')]
    if ma and not don_dkdd.la_ma_ddk(ma):
        thieu.append(f'Mã {ma} không hợp lệ — tờ bản đồ và số thửa chỉ gồm chữ số (tối đa 5, có thể thêm một chữ cái), ví dụ tờ 23 thửa 67')
    thieu += [] if thon_ds else ['Địa bàn chưa có danh sách thôn — nhờ quản trị viên khai danh sách thôn trên máy chủ']
    if thieu:
        raise _sai('ma', 'Chưa lưu được: ' + '; '.join(thieu) + '.')
    chon = cfg.nfc(than.thon or thon0)
    thon = next((t for t in thon_ds if cfg.chuan_tdp(t) == cfg.chuan_tdp(chon)), None) if chon else ''
    if thon is None:
        raise _sai('thon', f'Thôn "{chon}" không có trong danh sách thôn của địa bàn.')
    anh = {}
    if than.chu_ky:
        ANH, cccd = TN.mod('anh'), TN.mod('cccd')
        try:
            anh['chu_ky'] = cccd.chuan_chu_ky(base64.b64decode(than.chu_ky, validate=True))
        except ANH.AnhQuaLon as e:
            raise LoiApi(413, 'anh_qua_lon', TB.cau_loi(e)) from None
        except (cccd.ChuaKy, ValueError, ANH.AnhHong, ANH.AnhKhongHopLe) as e:
            raise LoiApi(422, 'anh_hong', TB.cau_loi(e)) from None
    canh_bao = loi()[1].canh_bao_anh({'chu_ky': bool(anh.get('chu_ky'))})
    if than.chi_kiem:
        return JSONResponse({'ma': ma, 'thon': thon, 'thon_ds': thon_ds, 'canh_bao': canh_bao}, headers=KHONG_LUU)
    if not thon:
        raise _sai('thon', 'Chọn thôn của hồ sơ.')
    if than.ngay:
        try:
            d['ngay'] = date.fromisoformat(than.ngay)
        except ValueError:
            raise _sai('ngay', 'Ngày trên đơn không hợp lệ.') from None
    if anh:
        d['chu_ky'] = anh['chu_ky']
    don_pdf = _pdf(DD.html_don(_dien(mau, d), ma))

    def b64(b):
        return base64.b64encode(b).decode() if b else None
    return JSONResponse({'ma': ma, 'thon': thon, 'thon_ds': thon_ds, 'mau': mau, 'ho_ten': ' '.join(str(d.get('ho_ten') or '').split()),
                         'so_thua': len(ds) if mau == 'nnN' else 1, 'canh_bao': canh_bao,
                         'tep': {'don': b64(don_pdf), 'cccd': None, 'chu_ky': b64(anh.get('chu_ky')), 'truoc': None, 'sau': None}},
                        headers=KHONG_LUU)
