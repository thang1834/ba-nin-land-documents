"""Đơn đăng ký đất đai đã ký trên máy chủ trung tâm (GĐ7) — thay sổ đơn (ui/core/so_don.py) + dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ của
trang Nhập đơn. App dựng PDF (giao diện trên máy bằng Edge, điện thoại từ mẫu Word) rồi tải tệp lên kho theo sha256 trước, sau đó gửi
bản ghi đơn trỏ tới các tệp đó — máy chủ không dựng lại đơn.

POST   /api/v1/dia-ban/{id}/tep/thieu          quyền sửa — {sha256: [...]} → {thieu: [...]}: tệp CHƯA tải lên ở địa bàn này (chỉ tải
                                               những tệp đó) — kho đã có tệp từ địa bàn khác vẫn báo thiếu, không lộ kho có gì
PUT    /api/v1/dia-ban/{id}/tep/{sha256}       quyền sửa — thân = nội dung tệp (≤ 60 MB; máy chủ băm lại, lệch → 422); ghi tệp đã tải
                                               lên ở địa bàn này (bảng tep_tai_len)
POST   /api/v1/dia-ban/{id}/don                quyền sửa — lưu đơn {ma_khach, ma, thon, ho_ten, mau, form, so_thua, nguon, tep{…}} → 201
                                               (ma_khach đã có → cập nhật đơn đó, giữ ngày lưu); mã trùng đơn khác → 409 trung_ma;
                                               kèm phien_ban (bản đã đọc — sửa đơn đã lưu trên bản web) mà đơn đã đổi → 409 du_lieu_doi.
                                               Mã đã OCR ở một phiên của địa bàn (bảng ho_so) → 409 trung_ma "đã OCR ở phiên …" (đơn mới
                                               hoặc đổi mã) — trừ đơn mới kèm tu_ho_so_ocr = id hồ sơ phiên ddk_ cùng mã (quản trị viên): lưu
                                               được, hồ sơ gỡ khỏi phiên (dòng rà soát Loại bỏ), trả go_ocr. Sửa đơn máy tính đổi mẫu → 422.
                                               Đơn đã chuyển vào OCR mà đổi mã / thôn / file
                                               đơn / CCCD → gỡ phần của đơn ở OCR (dòng rà soát Loại bỏ) rồi về da_luu, trả go_ocr
                                               Đơn điện thoại đã sửa trên máy tính (form có o_nhap; bản ghi app giữ ở form.dien_thoai):
                                               điện thoại gửi lại đúng bản cũ → 200 không ghi gì, bản đã đổi → 409 da_sua_tren_may_tinh
                                               Lưu xong tự điền ô Thông tin chủ còn trống của thửa cần quy chủ (chu_don.dien_chu):
                                               trả thêm dien_chu (số thửa vừa điền), lech_chu (số thửa khác tên — bảng Đối chiếu chủ)
GET    /api/v1/dia-ban/{id}/don?ngay=&nguoi=  quyền xem — cột Theo ngày: các ngày + số đơn, đơn của ngày (mới trước), tổng;
                                               xem_tat_ca (quản trị viên) + nguoi_lam [{id, ten, so}] (id 0 = "Máy quản trị": đơn sổ
                                               đơn trên máy quản trị đẩy lên bằng day_len — PUT /api/v1/nhap/dia-ban/{id}/don);
                                               ho_so: hồ sơ phiên đơn ĐKĐĐ ddk_<thôn> (mọi thôn) của ngày (quản trị viên không lọc
                                               người) — đếm chung vào các ngày, ngay=truoc là mục "Trước 17.11"
GET    /api/v1/dia-ban/{id}/don/tim?tu=&nguoi=  quyền xem — tìm theo mã / họ tên trên mọi ngày (kèm ho_so như trên)
GET    /api/v1/ho-so-ddk/{id}/tep/{loai}       quản trị viên — PDF đơn (don) / CCCD (cccd) / đơn nối tiếp CCCD (ca) của một hồ sơ
                                               phiên đơn ĐKĐĐ
GET    /api/v1/ho-so-ddk/{id}/form             quản trị viên — kết quả đọc của hồ sơ đó đổi sang ô nhập của trang Nhập đơn
GET    /api/v1/dia-ban/{id}/don/in?ngay=&nguoi=  quyền xem — In cả ngày: một PDF in hai mặt (đơn rồi CCCD từng đơn)
POST   /api/v1/dia-ban/{id}/don/chuyen         quyền sửa — {ngay?, ids?, nguoi?} → đơn đã lưu vào OCR đơn ĐKĐĐ (việc OCR mỗi thôn cho máy thợ)
GET    /api/v1/don/{id}                        quyền xem — một đơn kèm form
GET    /api/v1/don/{id}/tep/{loai}             quyền xem — don | cccd (PDF), chu_ky (PNG), truoc | sau (JPEG)
POST   /api/v1/don/{id}/ky-bu                  quyền sửa — {phien_ban, chu_ky, don}: chữ ký + đơn dựng lại, giữ ngày lưu (xóa chữ ký chờ);
                                               đơn đã chuyển: GCN.pdf mới thay ở việc OCR / hồ sơ quét / phiên, dòng rà soát giữ nguyên
POST   /api/v1/don/{id}/bo-sung-cccd           quyền sửa — {phien_ban, cccd, truoc?, sau?}: thêm "<Mã> - GT.pdf" + ảnh thẻ vào đơn đã lưu
                                               THIẾU CCCD (đơn, ngày lưu giữ nguyên); đã có CCCD 409 da_co_gt; đã chuyển → bổ sung rồi gỡ
                                               phần ở OCR, về da_luu (Chuyển vào OCR lại)
GET    /api/v1/dia-ban/{id}/don/chua-ky        quyền xem — Ký bù trên điện thoại: đơn làm trên máy tính chưa ký, chưa có chữ ký chờ
                                               (khuôn GET /api/ky-bu của 8510: {ds: [{id, ho_ten, ma, thon, so_thua, ngay}]})
POST   /api/v1/don/{id}/chu-ky-cho             quyền sửa — multipart anh (PNG / JPEG chữ ký): điện thoại ký bù → chữ ký chờ app máy tính
                                               dựng lại đơn (nút Ghép chữ ký ở trang Nhập đơn) rồi gọi /ky-bu; đơn đã ký 409 da_ky
DELETE /api/v1/don/{id}?phien_ban=             quyền sửa — hủy đơn (đơn đã chuyển: gỡ phần của đơn ở OCR trước — go_ocr); ô Thông tin chủ
                                               đơn đã tự điền trả về giá trị trước (tra_chu = số thửa). Máy thợ đang OCR thôn → 409 dang_ocr
GET    /api/v1/dia-ban/{id}/cau-hinh-app       quyền xem — cấu hình địa bàn cho app điện thoại làm đơn (tỉnh, xã, mã xã, xã cũ, thôn,
                                               thôn cũ, tờ bản đồ), đúng khuôn GET /api/dia-ban của máy chủ 8510 (config.cau_hinh_app)

Đơn của ai người đó thấy (17/11/2026, người dùng: "các user làm đơn thì chỉ xem được của họ, admin có thể xem tổng hợp của tất cả user,
để có thể in ra"): người không phải quản trị viên chỉ thấy / mở / in / sửa / ký bù / hủy / chuyển đơn do CHÍNH MÌNH lưu (cột
nguoi_dung_id — kể cả đơn điện thoại ghép bằng mã của người đó gửi); đơn của người khác coi như không có (404). Quản trị viên thấy mọi
đơn, mỗi đơn kèm `nguoi_lam`; danh sách trả thêm `nguoi_lam` (những người có đơn + số đơn của ngày) và các tuyến danh sách / tìm / in /
chuyển nhận `nguoi=<id>` để lọc theo một người. Mã hồ sơ vẫn không được trùng trong cả địa bàn (409 trung_ma, không lộ đơn của người
khác). Đơn sổ đơn trên máy quản trị đẩy lên (day_len, 18/11/2026) không có người lưu: chỉ quản trị viên thấy, người làm "Máy quản
trị", lọc bằng `nguoi=0`.

Tuyến JSON ghi nhận Idempotency-Key; mọi thay đổi có nhật ký + sự kiện `don_dkdd`."""

import hashlib
import json
import re
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, File, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import case, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request

from trung_tam import chu_don, dong_bo, nhat_ky
from trung_tam import ho_so_quet as HQ
from trung_tam import mo_hinh as M
from trung_tam import viec as V
from trung_tam import ra_soat as RS
from trung_tam import tiep_nhan as TN
from trung_tam.csdl import PHIEN
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.kho_tep import KhongCoTep
from trung_tam.loi import DU_LIEU_DOI, DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
CO_TEP_TOI_DA = 60 * 1024 * 1024
TN_ANH_TOI_DA = 25 * 1024 * 1024
SHA = r'^[0-9a-f]{64}$'
DOI_TUONG = 'don_dkdd'
KHOA_DON = 731_420_003                  # khóa tư vấn (kèm id địa bàn) khi lưu đơn
LOAI_TEP = {'don': ('tep_don_id', 'application/pdf', 'GCN.pdf'), 'cccd': ('tep_cccd_id', 'application/pdf', 'GT.pdf'),
            'chu_ky': ('tep_chu_ky_id', 'image/png', 'chu_ky.png'), 'truoc': ('tep_truoc_id', 'image/jpeg', 'cccd_truoc.jpg'),
            'sau': ('tep_sau_id', 'image/jpeg', 'cccd_sau.jpg')}
# Đơn của sổ đơn trên máy quản trị đẩy lên bằng day_len (PUT /api/v1/nhap/dia-ban/{id}/don, 18/11/2026): ma_khach = tiền tố + id đơn
# trên máy, không có người lưu (nguoi_dung_id NULL — sổ trên máy không ghi Gmail). Quản trị viên thấy người làm là "Máy quản trị" và lọc
# được bằng nguoi=0; người khác không thấy (như đơn của người khác).
MA_KHACH_MAY = 'may_quan_tri:'
TEN_MAY_QUAN_TRI = 'Máy quản trị'
ID_MAY_QUAN_TRI = 0


class DanhSachBam(BaseModel):
    sha256: list[str] = Field(max_length=500)


class TepDon(BaseModel):
    don: str | None = Field(default=None, pattern=SHA)
    cccd: str | None = Field(default=None, pattern=SHA)
    chu_ky: str | None = Field(default=None, pattern=SHA)
    truoc: str | None = Field(default=None, pattern=SHA)
    sau: str | None = Field(default=None, pattern=SHA)


class DonVao(BaseModel):
    ma_khach: str = Field(min_length=4, max_length=80)
    ma: str = Field(min_length=1, max_length=60)
    thon: str = Field(min_length=1, max_length=200)
    ho_ten: str = Field(default='', max_length=200)
    mau: str = Field(default='', max_length=10)
    form: dict = {}
    so_thua: int = Field(default=0, ge=0, le=1000)
    nguon: Literal['may_tinh', 'dien_thoai'] = 'may_tinh'
    tep: TepDon = TepDon()
    phien_ban: int | None = None            # sửa đơn đã lưu (bản web): bản đã đọc — đơn đã đổi từ đó → 409 du_lieu_doi, không đè
    tu_ho_so_ocr: int | None = Field(default=None, ge=1)    # đơn mới nạp từ hồ sơ OCR ở cột Theo ngày (id bảng ho_so) — ho_so_thanh_don


class KyBuVao(BaseModel):
    phien_ban: int
    chu_ky: str = Field(pattern=SHA)
    don: str = Field(pattern=SHA)


class BoSungCccdVao(BaseModel):
    phien_ban: int
    cccd: str = Field(pattern=SHA)                  # "<Mã> - GT.pdf": trang CCCD dựng từ ảnh thẻ
    truoc: str | None = Field(default=None, pattern=SHA)
    sau: str | None = Field(default=None, pattern=SHA)


class ChuyenVao(BaseModel):
    ngay: date | None = None
    ids: list[int] | None = Field(default=None, max_length=2000)
    nguoi: int | None = None                # quản trị viên: chỉ đơn của người này


def _kho(request):
    kho = request.app.state.kho_tep
    if kho is None:
        raise LoiApi(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp nên chưa nhận được tệp — báo quản trị viên.')
    return kho


def _dia_ban(phien, ai, id_, can):
    if phien.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, can)


def cua_toi(ai, d):
    """Người này được thấy / đụng vào đơn `d`: quản trị viên — mọi đơn; người khác — chỉ đơn do chính mình lưu."""
    return ai.la_admin or d.nguoi_dung_id == ai.nguoi.id


def loc_nguoi(cau, ai, nguoi=None):
    """Thu câu truy vấn đơn về những đơn người này được thấy: không phải quản trị viên → đơn của chính mình (bỏ qua `nguoi`); quản trị
    viên → mọi đơn, hoặc đơn của người `nguoi` (id) khi lọc; nguoi = ID_MAY_QUAN_TRI (0) → đơn sổ đơn trên máy quản trị đẩy lên."""
    if not ai.la_admin:
        return cau.where(M.DonDkdd.nguoi_dung_id == ai.nguoi.id)
    if nguoi == ID_MAY_QUAN_TRI:
        return cau.where(M.DonDkdd.nguoi_dung_id.is_(None), M.DonDkdd.ma_khach.startswith(MA_KHACH_MAY))
    return cau.where(M.DonDkdd.nguoi_dung_id == nguoi) if nguoi is not None else cau


def la_don_may(d):
    """Đơn này là đơn sổ đơn trên máy quản trị đẩy lên (day_len) và chưa có người lưu trên máy chủ."""
    return d.nguoi_dung_id is None and d.ma_khach.startswith(MA_KHACH_MAY)


def _don(phien, ai, id_, can, khoa=False):
    cau = select(M.DonDkdd).where(M.DonDkdd.id == id_)
    d = phien.execute(cau.with_for_update() if khoa else cau).scalar()
    if d is None:
        raise LoiApi(404, KHONG_CO, 'Không có đơn này (có thể đã bị xóa).')
    kiem_quyen(phien, ai, d.dia_ban_id, can)
    if not cua_toi(ai, d):
        raise LoiApi(404, KHONG_CO, 'Không có đơn này (có thể đã bị xóa).')      # đơn của người khác: như không có
    return d


def ten_nguoi(nd):
    """Tên hiện của người làm đơn: họ tên, chưa khai thì phần trước @ của Gmail."""
    return nd.ho_ten.strip() or nd.email.split('@')[0]


def _nguoi_lam(phien, cac_don):
    """{id người: tên hiện} của những người đã lưu các đơn này — quản trị viên xem cột Theo ngày."""
    ids = {d.nguoi_dung_id for d in cac_don} - {None}
    return {nd.id: ten_nguoi(nd) for nd in phien.execute(select(M.NguoiDung).where(M.NguoiDung.id.in_(ids))).scalars()} if ids else {}


def co_gt(d):
    """Đơn đã có CCCD chưa ("<Mã> - GT.pdf" hoặc ảnh mặt trước) — nhãn *thiếu CCCD* của cột Theo ngày, điều kiện Bổ sung CCCD."""
    return d.tep_cccd_id is not None or d.tep_truoc_id is not None


def gio_ro(d):
    """Giờ lưu của đơn là giờ thật: đơn sổ đơn trên máy quản trị NHẬP TỪ MÁY KHÁC (12/11/2026 — ngày xếp tay, giờ đặt sẵn 12:00…) thì
    không (day_len gửi gio_ro = False, giữ ở form.may_quan_tri) — cột Theo ngày không ghi giờ."""
    return ((d.form or {}).get('may_quan_tri') or {}).get('gio_ro', True) is not False


def ra_don(d, sha=None, form=False, nguoi=None):
    """sha: {tep_id: sha256} để app biết tệp nào đã có (khỏi tải lại). nguoi: {id người: tên} (_nguoi_lam) — quản trị viên xem danh
    sách thì mỗi đơn kèm `nguoi_lam` (đơn máy quản trị đẩy lên: "Máy quản trị"; đơn không còn người lưu: '')."""
    sha = sha or {}
    kq = {'id': d.id, 'dia_ban_id': d.dia_ban_id, 'ma_khach': d.ma_khach, 'ma': d.ma, 'thon': d.thon, 'ho_ten': d.ho_ten, 'mau': d.mau,
          'so_thua': d.so_thua, 'ngay_luu': d.ngay_luu.isoformat(), 'ky_bu_luc': d.ky_bu_luc.isoformat() if d.ky_bu_luc else None,
          'trang_thai': d.trang_thai, 'nguon': d.nguon, 'phien_ban': d.phien_ban, 'gio': TN._gio(d.tao_luc) if gio_ro(d) else '',
          'tao_luc': d.tao_luc.isoformat() if d.tao_luc else None, 'chuyen': d.chuyen,
          'co_chu_ky': d.tep_chu_ky_id is not None, 'co_gt': co_gt(d),
          'tep': {k: sha.get(getattr(d, c)) if getattr(d, c) else None for k, (c, _, _) in LOAI_TEP.items()},
          'chu_ky_cho': d.chu_ky_cho_tep_id is not None, 'chu_ky_cho_boi': d.chu_ky_cho_boi,
          'chu_ky_cho_luc': d.chu_ky_cho_luc.isoformat() if d.chu_ky_cho_luc else None}
    if form:
        kq['form'] = d.form
    if nguoi is not None:
        kq['nguoi_dung_id'] = d.nguoi_dung_id
        kq['nguoi_lam'] = TEN_MAY_QUAN_TRI if la_don_may(d) else nguoi.get(d.nguoi_dung_id, '')
    return kq


def _sha_cua(phien, cac_don):
    ids = {getattr(d, c) for d in cac_don for c, _, _ in LOAI_TEP.values()} - {None}
    return dict(phien.execute(select(M.Tep.id, M.Tep.sha256).where(M.Tep.id.in_(ids))).all()) if ids else {}


# ------------------------------------------------------------------------------------------------------------ hồ sơ phiên ddk
# 18/11/2026 — cột Theo ngày có cả hồ sơ đơn ĐKĐĐ trong các phiên OCR đơn của thôn (ddk_<thôn>: quét / OCR, không làm ở trang Nhập đơn),
# chỉ xem / mở PDF. Ngày: lúc hồ sơ vào phiên trên máy quản trị (phien_ocr.vao_phien, day_len gửi — ui/core/don_phien_ddk.py), phiên
# chưa gửi thì lúc máy chủ nhận hồ sơ; rõ ngày và từ 17.11 → đúng ngày, còn lại một mục "Trước 17.11" (khóa 'truoc'). Hồ sơ cùng mã một
# đơn đã lưu (chưa hủy) không hiện lại. Chỉ quản trị viên, khi không lọc theo một người (người làm đơn chỉ thấy đơn của mình).
def _dp():
    RS.loi()                                            # nạp scripts/ + ui/ vào sys.path
    from core import don_phien_ddk as DP
    return DP


def hien_ho_so(ai, nguoi):
    return ai.la_admin and nguoi is None


def thon_phien_ddk(phien, dia_ban_id):
    """{mã phiên ddk_<thôn>: tên thôn} của các thôn của địa bàn (tên không làm được mã phiên thì bỏ)."""
    cfg = TN.loi()[0]
    theo_ma = {}
    for t in phien.execute(select(M.Thon.ten).where(M.Thon.dia_ban_id == dia_ban_id)).scalars():
        try:
            theo_ma[cfg.phien_ddk_cua(t)] = t
        except ValueError:
            pass
    return theo_ma


def ho_so_ddk(phien, dia_ban_id):
    """Hồ sơ của các phiên đơn ĐKĐĐ của địa bàn (mọi thôn — như đơn đã lưu ở cột, 18/11/2026), bỏ hồ sơ trùng mã một đơn đã lưu chưa hủy →
    [dict], mới nhất trước; mỗi mục có 'khoa' (ngày 'yyyy-mm-dd' | 'truoc')."""
    DP = _dp()
    cfg = TN.loi()[0]
    theo_ma = thon_phien_ddk(phien, dia_ban_id)
    cac_po = {}
    for po_id, ma, vao, don_vi in phien.execute(select(M.PhienOcr.id, M.PhienOcr.ma, M.PhienOcr.vao_phien, M.PhienOcr.manifest['don_vi'].astext)
                                                .where(M.PhienOcr.dia_ban_id == dia_ban_id, M.PhienOcr.ma.startswith(DP.TIEN_TO))):
        cac_po[po_id] = (ma, theo_ma.get(ma) or don_vi or '', vao if isinstance(vao, dict) else {})
    if not cac_po:
        return []
    da_luu = set(phien.execute(select(M.DonDkdd.khoa_ma).where(M.DonDkdd.dia_ban_id == dia_ban_id, M.DonDkdd.trang_thai != 'huy')).scalars())
    kq = M.HoSo.ket_qua
    thua, dong = kq['don']['thua'], kq['rows']
    so_thua = case((func.jsonb_typeof(thua) == 'array', func.jsonb_array_length(thua)), else_=0)
    so_dong = case((func.jsonb_typeof(dong) == 'array', func.jsonb_array_length(dong)), else_=0)
    cac = phien.execute(select(M.HoSo.id, M.HoSo.phien_ocr_id, M.HoSo.ma, M.HoSo.tao_luc, kq['don']['ho_ten']['value'].astext,
                               kq['rows'][0]['H'].astext, so_thua, so_dong).where(M.HoSo.phien_ocr_id.in_(list(cac_po)))).all()
    tep = {}
    for hs_id, ten in phien.execute(select(M.HoSoTep.ho_so_id, M.HoSoTep.ten).where(
            M.HoSoTep.ho_so_id.in_([c[0] for c in cac]), or_(M.HoSoTep.ten.ilike('% - GCN.pdf'), M.HoSoTep.ten.ilike('% - GT.pdf')))):
        tep.setdefault(hs_id, set()).add('gt' if ten.lower().endswith(' - gt.pdf') else 'don')
    out = []
    for hs_id, po_id, ma, tao_luc, ten, ten_dong, n_thua, n_dong in cac:
        if cfg.khoa_ma_ho_so(ma) in da_luu:
            continue
        ma_phien, ten_thon, vao = cac_po[po_id]
        v = vao.get(ma) if isinstance(vao.get(ma), dict) else None
        luc = str(v.get('luc') or '') if v else tao_luc.astimezone(TN.GIO_VN).replace(tzinfo=None).isoformat(timespec='seconds')
        ro = bool(v.get('ro')) if v else True
        out.append({'id': hs_id, 'ma': ma, 'ho_ten': (ten or ten_dong or '').strip(), 'thon': ten_thon, 'phien': ma_phien,
                    'so_thua': n_thua or n_dong or 0, 'luc': luc, 'khoa': DP.khoa_ngay(luc, ro), 'gio': DP.gio(luc, ro),
                    'co_don': 'don' in tep.get(hs_id, ()), 'co_gt': 'gt' in tep.get(hs_id, ())})
    out.sort(key=lambda x: (x['luc'], x['id']), reverse=True)
    return out


def _phat(phien, loai, d):
    dong_bo.phat(phien, loai, DOI_TUONG, d.id, d.dia_ban_id, {'ngay_luu': d.ngay_luu.isoformat(), 'trang_thai': d.trang_thai,
                                                               'phien_ban': d.phien_ban})


def _da_tai_len(phien, kho, dia_ban_id, shas):
    """{sha256: tep_id} của các tệp đã tải lên ở địa bàn này (và còn trong kho)."""
    if not shas:
        return {}
    co = dict(phien.execute(select(M.Tep.sha256, M.Tep.id).join(M.TepTaiLen, M.TepTaiLen.tep_id == M.Tep.id)
                            .where(M.TepTaiLen.dia_ban_id == dia_ban_id, M.Tep.sha256.in_(list(shas)))).all())
    return {s: i for s, i in co.items() if kho.co(s)}


def _tep_ids(phien, kho, dia_ban_id, tep):
    """{cột: tep_id} của các tệp gửi kèm. Chỉ nhận tệp đã tải lên ở ĐÚNG địa bàn này — sha256 của tệp địa bàn khác (dù kho có) coi như
    chưa có → 409 thieu_tep (app tải nội dung lên rồi gửi lại)."""
    gui = {k: v for k, v in tep.model_dump().items() if v}
    co = _da_tai_len(phien, kho, dia_ban_id, set(gui.values()))
    thieu = sorted({v for v in gui.values() if v not in co})
    if thieu:
        raise LoiApi(409, 'thieu_tep', f'{len(thieu)} tệp của đơn chưa có trên máy chủ — tải tệp lên trước.', thieu=thieu)
    return {LOAI_TEP[k][0]: co[v] for k, v in gui.items()}


def _ghi_tai_len(phien, ai, dia_ban_id, sha256, co):
    tid = TN.tep_id(phien, sha256, co)
    phien.execute(pg_insert(M.TepTaiLen).values(dia_ban_id=dia_ban_id, tep_id=tid, nguoi_dung_id=ai.nguoi.id)
                  .on_conflict_do_nothing(index_elements=['dia_ban_id', 'tep_id']))


# ------------------------------------------------------------------------------------------------------------ đơn và phiên OCR
# 18/11/2026 — như sổ đơn trên máy (ui/api/routers/nhap_don.py: kiem_trung ddk=True, _luu_thay, xoa_da_luu, core/go_phien):
# - mã đã OCR ở một phiên của địa bàn (hồ sơ quét / đơn ĐKĐĐ trong bảng ho_so) không lưu thành đơn mới được (409 trung_ma) — bấm hồ sơ
#   OCR ở cột Theo ngày nạp vào form rồi Lưu cũng bị từ chối như trên máy;
# - đơn đã chuyển vào OCR mà Lưu thay đổi (đổi mã / thôn / file đơn / CCCD), Bổ sung CCCD hay Hủy: phần của đơn ở OCR được gỡ
#   (_go_ocr — việc OCR còn chờ thì bỏ đơn khỏi việc; đã OCR thì file bỏ khỏi hồ sơ quét đơn ĐKĐĐ của thôn, kết quả gỡ khỏi phiên:
#   dòng rà soát Loại bỏ + ghi chú, như Thu hồi của trang Tiếp nhận) rồi đơn về Đã lưu để Chuyển vào OCR lại (Hủy: thành đã hủy). Máy
#   chủ không tự ghi kết quả đơn vào phiên như máy quản trị (core/don_phien) — Bước 4 trên máy thợ OCR lại đơn đã sửa;
# - ký bù đơn đã chuyển: thay "<Mã> - GCN.pdf" ở việc còn chờ / hồ sơ quét / bản sao trong phiên, dòng rà soát giữ nguyên (_thay_don_ocr
#   — như core/don_phien.thay_don trên máy).
GHI_CHU_SUA = 'Đơn đã sửa ở trang Nhập đơn đăng ký {luc} — chuyển vào OCR lại'
GHI_CHU_BO_SUNG = 'Đơn bổ sung CCCD ở trang Nhập đơn đăng ký {luc} — chuyển vào OCR lại'
GHI_CHU_HUY = 'Đơn đã hủy ở trang Nhập đơn đăng ký {luc}'


def ma_da_ocr(phien, dia_ban_id, khoa):
    """Phiên OCR của địa bàn đã có hồ sơ cùng khóa mã (config.khoa_ma_ho_so) → [mã phiên] (rỗng: chưa OCR) — như ho_so_da_ocr mà
    chuyen.kiem_trung trên máy xét."""
    config = TN.loi()[0]
    return sorted({p for ma, p in phien.execute(select(M.HoSo.ma, M.PhienOcr.ma).join(M.PhienOcr, M.PhienOcr.id == M.HoSo.phien_ocr_id)
                                                 .where(M.PhienOcr.dia_ban_id == dia_ban_id)) if config.khoa_ma_ho_so(ma) == khoa})


def cau_da_ocr(ma, cac_phien):
    return f'Mã {ma} đã OCR ở phiên {", ".join(cac_phien)} — không lưu thành đơn mới được (hồ sơ chụp trùng hoặc đọc sai mã).'


def _viec_cho_cua(phien, d):
    """Việc OCR đơn ĐKĐĐ lần chuyển gần nhất xếp cho đơn mà máy thợ chưa nhận (còn chờ, tệp vẫn nằm trong việc) → Viec | None. Máy thợ
    đang OCR thôn của đơn → 409 dang_ocr (chưa đổi gì)."""
    khoa_v = TN.khoa_ocr(d.thon, 'ddk')
    dang = khoa_v and TN._viec_mo(phien, d.dia_ban_id, khoa_v, khoa_hang=True)
    if dang and dang.trang_thai == 'dang_lam':
        raise LoiApi(409, 'dang_ocr', f'Thôn {d.thon} đang chạy OCR đơn ĐKĐĐ — chờ xong rồi làm lại.', thon=[d.thon])
    vid = (d.chuyen or {}).get('viec_id')
    v = phien.execute(select(M.Viec).where(M.Viec.id == vid).with_for_update()).scalar() if vid else None
    return v if v is not None and v.trang_thai == 'cho' and not (v.tham_so or {}).get('don_vi') else None


def _phien_ddk_co(phien, d):
    """Mã các phiên đơn ĐKĐĐ có thể đang giữ kết quả của đơn: phiên ddk_<thôn> của đơn + phiên ddk_ nào có hồ sơ cùng mã."""
    config = TN.loi()[0]
    try:
        cac = {config.phien_ddk_cua(d.thon)}
    except ValueError:
        cac = set()
    return sorted(cac | {p for p in ma_da_ocr(phien, d.dia_ban_id, d.khoa_ma) if p.startswith(config.PHIEN_DDK_TIEN_TO)})


def _go_ocr(phien, ai, d, ghi_chu):
    """Gỡ phần của đơn đã chuyển (da_chuyen) ở OCR — như core/go_phien khi sửa / xóa đơn trên máy và Thu hồi của trang Tiếp nhận
    (TN.thu_hoi): việc còn chờ thì bỏ đơn khỏi việc (hết đơn thì hủy việc); không thì "<Mã>/…" bỏ khỏi hồ sơ quét đơn ĐKĐĐ của thôn và
    kết quả gỡ khỏi các phiên ddk_ đang giữ (TN.go_ket_qua_ocr: dòng rà soát Loại bỏ, ghi chú `ghi_chu`). Máy thợ đang OCR thôn → 409
    dang_ocr, chưa đổi gì. Bên gọi đặt lại trạng thái đơn. → {'luc', 'viec_id', 'bo_khoi_viec'?, 'ho_so_quet'?, 'phien': [...]}."""
    config = TN.loi()[0]
    v = _viec_cho_cua(phien, d)
    luc = datetime.now(TN.GIO_VN)
    ket = {'luc': luc.isoformat(timespec='seconds'), 'viec_id': (d.chuyen or {}).get('viec_id'), 'phien': []}
    if v is not None:
        ts = dict(v.tham_so)
        ts['ho_so'] = [x for x in ts.get('ho_so') or () if x.get('id') != d.id]
        if ts['ho_so']:
            v.tham_so = ts
            V._phat(phien, v, 'sua')
        else:
            V.huy(phien, v.id)
        ket['bo_khoi_viec'] = True
        return ket
    try:
        don_vi = config.ten_don_vi(d.thon)
    except ValueError:
        don_vi = None
    if don_vi:
        bo = [(duong, sha) for duong, (sha, _) in HQ.doc(phien, d.dia_ban_id, 'ddk', don_vi).items()
              if '/' in duong and config.khoa_ma_ho_so(duong.split('/', 1)[0]) == d.khoa_ma]
        if bo:
            ket['ho_so_quet'] = HQ.ap_doi(phien, d.dia_ban_id, 'ddk', don_vi, bo, [], ai.nguoi.id)
            dong_bo.phat(phien, 'sua', 'ho_so_quet', d.dia_ban_id, d.dia_ban_id, {'loai': 'ddk', 'don_vi': don_vi, **ket['ho_so_quet']})
    lan = {'thoi_gian': ket['luc'], 'go_ho_so': d.ma, 'ly_do': ghi_chu}
    for p in _phien_ddk_co(phien, d):
        g = TN.go_ket_qua_ocr(phien, d.dia_ban_id, d.ma, p, ghi_chu, lan)
        if g:
            ket['phien'].append(g)
    return ket


def _ve_da_luu(phien, ai, d, ghi_chu):
    """Đơn đã chuyển → gỡ phần ở OCR (_go_ocr) rồi về Đã lưu (cột Theo ngày tính là chưa chuyển — bấm Chuyển vào OCR lại); `chuyen`
    giữ lần gỡ + lần chuyển trước."""
    ket = _go_ocr(phien, ai, d, ghi_chu.format(luc=datetime.now(TN.GIO_VN).strftime('%d/%m/%Y %H:%M')))
    cu = d.chuyen or {}
    d.trang_thai, d.chuyen = 'da_luu', {'go': ket, 'truoc': {k: cu.get(k) for k in ('luc', 'viec_id', 'nguon') if k in cu}}
    nhat_ky.ghi(phien, ai, 'go_ocr', DOI_TUONG, d.id, truoc={'trang_thai': 'da_chuyen', 'chuyen': cu}, sau={'go': ket},
                dia_ban_id=d.dia_ban_id)
    return ket


def _thay_don_ocr(phien, d, tep_don_id):
    """Ký bù đơn đã chuyển (như core/don_phien.thay_don trên máy): "<Mã> - GCN.pdf" mới thay ở việc còn chờ, ở hồ sơ quét đơn ĐKĐĐ
    của thôn và bản sao trong phiên (tệp hồ sơ, sha trong JSON hồ sơ + manifest); dòng rà soát không đổi. Máy thợ đang OCR thôn → 409."""
    config = TN.loi()[0]
    t = phien.get(M.Tep, tep_don_id)
    v = _viec_cho_cua(phien, d)
    if d.chuyen:
        tep = [({**x, 'sha256': t.sha256} if str(x.get('ten', '')).lower().endswith(' - gcn.pdf') else x) for x in d.chuyen.get('tep') or ()]
        d.chuyen = {**d.chuyen, 'tep': tep}
    if v is not None:
        ts = dict(v.tham_so)
        ts['ho_so'] = [({**x, 'tep': d.chuyen['tep']} if x.get('id') == d.id else x) for x in ts.get('ho_so') or ()]
        v.tham_so = ts
        V._phat(phien, v, 'sua')
        return
    try:
        don_vi = config.ten_don_vi(d.thon)
    except ValueError:
        don_vi = None
    if don_vi:
        thay = [(duong, t.sha256, t.co) for duong in HQ.doc(phien, d.dia_ban_id, 'ddk', don_vi)
                if '/' in duong and config.khoa_ma_ho_so(duong.split('/', 1)[0]) == d.khoa_ma and duong.lower().endswith(' - gcn.pdf')]
        if thay:
            HQ.ghi(phien, d.dia_ban_id, 'ddk', don_vi, thay)
    for p in _phien_ddk_co(phien, d):
        po = phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == d.dia_ban_id, M.PhienOcr.ma == p).with_for_update()).scalar()
        if po is None:
            continue
        doi = set()
        for hs in phien.execute(select(M.HoSo).where(M.HoSo.phien_ocr_id == po.id)).scalars():
            if config.khoa_ma_ho_so(hs.ma) != d.khoa_ma:
                continue
            for ht in phien.execute(select(M.HoSoTep).where(M.HoSoTep.ho_so_id == hs.id)).scalars():
                if ht.ten.lower().endswith(' - gcn.pdf'):
                    ht.tep_id = t.id
                    doi.add(ht.ten)
            kq = dict(hs.ket_qua or {})
            kq['documents'] = [({**x, 'sha256': t.sha256} if x.get('file') in doi else x) for x in kq.get('documents') or ()]
            hs.ket_qua, hs.phien_ban, hs.sua_luc = {**kq, 'ky_bu': datetime.now(TN.GIO_VN).isoformat(timespec='seconds')}, hs.phien_ban + 1, func.now()
        if doi and isinstance(po.manifest, dict):
            po.manifest = {**po.manifest, 'files': [({**e, 'sha256': t.sha256, 'kich_thuoc': t.co} if e.get('ten_file') in doi else e)
                                                    for e in po.manifest.get('files') or ()]}


# 18/11/2026 (người dùng: "cho phép lưu thiếu cccd, để tôi ký bù") — hồ sơ OCR bấm ở cột Theo ngày nạp vào form rồi Lưu lên máy chủ: thay
# vì 409 "đã OCR ở phiên …", hồ sơ đó THÀNH đơn — đơn mới lưu (thiếu CCCD / chưa ký vẫn chỉ cảnh báo), hồ sơ gỡ khỏi phiên như _go_ocr
# (file khỏi hồ sơ quét đơn ĐKĐĐ của thôn, dòng rà soát Loại bỏ + ghi chú, hồ sơ rời phiên) — ký bù / bổ sung CCCD rồi Chuyển vào OCR lại.
GHI_CHU_THANH_DON = 'Đã chuyển thành đơn ở trang Nhập đơn đăng ký {luc} — ký bù / bổ sung CCCD rồi chuyển vào OCR lại'


def ho_so_thanh_don(phien, ai, dia_ban_id, ho_so_id, khoa, da_ocr):
    """Đơn MỚI mã `khoa` lưu được dù mã đã OCR ở các phiên `da_ocr` (ma_da_ocr) không: `ho_so_id` (tu_ho_so_ocr — hồ sơ trang vừa nạp vào
    form) là hồ sơ của một phiên đơn ĐKĐĐ ddk_ của địa bàn, cùng khóa mã; mọi phiên đang giữ mã đều là phiên ddk_ (mã đã OCR ở phiên GCN
    vẫn từ chối); người lưu là quản trị viên (chỉ quản trị viên thấy và nạp được hồ sơ ở cột). → bool."""
    if not ho_so_id or not da_ocr or not ai.la_admin:
        return False
    config = TN.loi()[0]
    if not all(p.startswith(config.PHIEN_DDK_TIEN_TO) for p in da_ocr):
        return False
    hs = phien.get(M.HoSo, ho_so_id)
    po = phien.get(M.PhienOcr, hs.phien_ocr_id) if hs is not None else None
    return po is not None and po.dia_ban_id == dia_ban_id and po.ma in da_ocr and config.khoa_ma_ho_so(hs.ma) == khoa


def _kiem_dang_ocr_phien(phien, dia_ban_id, cac_phien):
    """Gọi TRƯỚC khi ghi đơn: máy thợ đang OCR một trong các phiên ddk_ → 409 dang_ocr (như _viec_cho_cua)."""
    theo_ma = thon_phien_ddk(phien, dia_ban_id)
    for p in cac_phien:
        dang = TN._viec_mo(phien, dia_ban_id, 'ocr:' + p, khoa_hang=True)
        if dang and dang.trang_thai == 'dang_lam':
            thon = theo_ma.get(p, p)
            raise LoiApi(409, 'dang_ocr', f'Thôn {thon} đang chạy OCR đơn ĐKĐĐ — chờ xong rồi lưu lại.', thon=[thon])


def _go_ho_so_thanh_don(phien, ai, d, ho_so_id, cac_phien):
    """Đơn `d` vừa lưu từ hồ sơ OCR (ho_so_thanh_don): gỡ hồ sơ cùng mã khỏi các phiên ddk_ đang giữ — như _go_ocr / Thu hồi của trang
    Tiếp nhận: "<Mã>/…" bỏ khỏi hồ sơ quét đơn ĐKĐĐ của thôn của từng phiên, kết quả gỡ khỏi phiên (TN.go_ket_qua_ocr: dòng rà soát Loại
    bỏ + ghi chú GHI_CHU_THANH_DON, hồ sơ rời phiên, manifest / tổng kết bỏ phần của hồ sơ). → {'luc', 'tu_ho_so_ocr', 'phien': [...],
    'ho_so_quet': [...]}."""
    config = TN.loi()[0]
    luc = datetime.now(TN.GIO_VN)
    ghi_chu = GHI_CHU_THANH_DON.format(luc=luc.strftime('%d/%m/%Y %H:%M'))
    ket = {'luc': luc.isoformat(timespec='seconds'), 'tu_ho_so_ocr': ho_so_id, 'phien': [], 'ho_so_quet': []}
    theo_ma = thon_phien_ddk(phien, d.dia_ban_id)
    lan = {'thoi_gian': ket['luc'], 'go_ho_so': d.ma, 'ly_do': ghi_chu}
    for p in cac_phien:
        mf = phien.execute(select(M.PhienOcr.manifest).where(M.PhienOcr.dia_ban_id == d.dia_ban_id, M.PhienOcr.ma == p)).scalar()
        thon = theo_ma.get(p) or (mf.get('don_vi') if isinstance(mf, dict) else '') or ''
        don_vi = config.ten_don_vi(thon) if thon else ''
        if don_vi:
            bo = [(duong, sha) for duong, (sha, _) in HQ.doc(phien, d.dia_ban_id, 'ddk', don_vi).items()
                  if '/' in duong and config.khoa_ma_ho_so(duong.split('/', 1)[0]) == d.khoa_ma]
            if bo:
                hq = HQ.ap_doi(phien, d.dia_ban_id, 'ddk', don_vi, bo, [], ai.nguoi.id)
                ket['ho_so_quet'].append({'don_vi': don_vi, **hq})
                dong_bo.phat(phien, 'sua', 'ho_so_quet', d.dia_ban_id, d.dia_ban_id, {'loai': 'ddk', 'don_vi': don_vi, **hq})
        g = TN.go_ket_qua_ocr(phien, d.dia_ban_id, d.ma, p, ghi_chu, lan)
        if g:
            ket['phien'].append(g)
    nhat_ky.ghi(phien, ai, 'go_ocr', DOI_TUONG, d.id, sau={'tu_ho_so_ocr': ho_so_id, 'go': ket}, dia_ban_id=d.dia_ban_id)
    return ket


# ------------------------------------------------------------------------------------------------------------ tệp
@router.post('/dia-ban/{id_}/tep/thieu')
def tep_thieu(id_: int, vao: DanhSachBam, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _dia_ban(phien, ai, id_, 'sua')
    kho = _kho(request)
    ds = list(dict.fromkeys(vao.sha256))
    if any(not re.fullmatch(SHA, s) for s in ds):
        raise LoiApi(422, DU_LIEU_SAI, 'Có sha256 sai dạng trong danh sách.', truong='sha256')
    co = _da_tai_len(phien, kho, id_, set(ds))
    return {'thieu': [s for s in ds if s not in co]}


@router.put('/dia-ban/{id_}/tep/{sha256}')
async def tai_tep(id_: int, sha256: str, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    await run_in_threadpool(_dia_ban, phien, ai, id_, 'sua')
    kho = _kho(request)
    if not re.fullmatch(SHA, sha256):
        raise LoiApi(422, DU_LIEU_SAI, 'sha256 sai dạng.', truong='sha256')
    if int(request.headers.get('content-length') or 0) > CO_TEP_TOI_DA:
        raise LoiApi(413, 'tep_qua_lon', f'Tệp lớn hơn {CO_TEP_TOI_DA // (1024 * 1024)} MB.')
    than = await request.body()
    if len(than) > CO_TEP_TOI_DA:
        raise LoiApi(413, 'tep_qua_lon', f'Tệp lớn hơn {CO_TEP_TOI_DA // (1024 * 1024)} MB.')
    try:
        co, moi = await run_in_threadpool(kho.nhan, sha256, [than])
    except ValueError:
        raise LoiApi(422, 'sai_sha256', 'Nội dung tệp không khớp sha256 — tải lại tệp này.') from None
    await run_in_threadpool(_ghi_tai_len, phien, ai, id_, sha256, co)
    return {'sha256': sha256, 'co': co, 'moi': moi}


# ------------------------------------------------------------------------------------------------------------ đơn
@router.post('/dia-ban/{id_}/don', status_code=201)
def luu(id_: int, vao: DonVao, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN, lap: YeuCauLap = KHOA_LAP):
    _dia_ban(phien, ai, id_, 'sua')
    kho = _kho(request)
    cu = dong_bo.lap_lai(phien, ai, lap)
    if cu is not None:
        return cu
    config, ingest, _, KT, _ = TN.loi()
    ma = ingest.ma_tu_thu_muc(vao.ma)
    if not ma:
        raise LoiApi(422, DU_LIEU_SAI, KT.LOI_MA, truong='ma')
    thon = ' '.join(vao.thon.split())
    if phien.execute(select(M.Thon.id).where(M.Thon.dia_ban_id == id_, M.Thon.ten == thon)).scalar() is None:
        raise LoiApi(422, DU_LIEU_SAI, f'Thôn "{thon}" không có trong danh sách thôn của địa bàn.', truong='thon')
    khoa = config.khoa_ma_ho_so(ma)
    tep = _tep_ids(phien, kho, id_, vao.tep)
    phien.execute(text('SELECT pg_advisory_xact_lock(:a, :b)'), {'a': KHOA_DON, 'b': id_ % 2_000_000_000})   # lưu đơn một địa bàn đi lần lượt: so trùng mã đúng
    d = phien.execute(select(M.DonDkdd).where(M.DonDkdd.dia_ban_id == id_, M.DonDkdd.ma_khach == vao.ma_khach)
                      .with_for_update()).scalar()
    trung = phien.execute(select(M.DonDkdd).where(M.DonDkdd.dia_ban_id == id_, M.DonDkdd.khoa_ma == khoa, M.DonDkdd.trang_thai != 'huy',
                                                  M.DonDkdd.ma_khach != vao.ma_khach)).scalar()
    if trung is not None and not cua_toi(ai, trung):
        # đơn của người khác: vẫn không cho trùng mã, nhưng không đưa ra họ tên / nội dung đơn đó
        raise LoiApi(409, 'trung_ma', f'Mã {ma} đã có đơn do người khác lưu ngày {trung.ngay_luu.strftime("%d/%m/%Y")} — không lưu trùng '
                                      'được; báo quản trị viên.')
    if trung is not None:
        raise LoiApi(409, 'trung_ma', f'Mã {ma} đã có đơn khác lưu ngày {trung.ngay_luu.strftime("%d/%m/%Y")} ({trung.ho_ten or "chưa có tên"}) '
                                      '— sửa đơn đó thay vì lưu đơn mới.', hien_tai=ra_don(trung))
    tu_ocr = []
    if d is None or khoa != d.khoa_ma:
        # mã đã OCR ở phiên nào của địa bàn (như chuyen.kiem_trung ddk=True trên máy); đơn mới nạp từ CHÍNH hồ sơ OCR đó (tu_ho_so_ocr,
        # 18/11/2026) thì lưu được — hồ sơ thành đơn, gỡ khỏi phiên sau khi lưu (_go_ho_so_thanh_don)
        da_ocr = ma_da_ocr(phien, id_, khoa)
        if da_ocr and d is None and ho_so_thanh_don(phien, ai, id_, vao.tu_ho_so_ocr, khoa, da_ocr):
            _kiem_dang_ocr_phien(phien, id_, da_ocr)
            tu_ocr = da_ocr
        elif da_ocr:
            raise LoiApi(409, 'trung_ma', cau_da_ocr(ma, da_ocr), phien=da_ocr)
    gia_tri = {'ma': ma, 'khoa_ma': khoa, 'thon': thon, 'ho_ten': ' '.join(vao.ho_ten.split()), 'mau': vao.mau, 'form': vao.form,
               'so_thua': vao.so_thua, **tep}
    go_ocr = None
    if d is None:
        d = M.DonDkdd(dia_ban_id=id_, ma_khach=vao.ma_khach, ngay_luu=TN.hom_nay(), nguon=vao.nguon, nguoi_dung_id=ai.nguoi.id,
                      thiet_bi_id=ai.thiet_bi.id, **gia_tri)
        phien.add(d)
        phien.flush()
        phien.refresh(d)
        nhat_ky.ghi(phien, ai, 'them', DOI_TUONG, d.id, sau={'ma': ma, 'thon': thon, 'nguon': vao.nguon}, dia_ban_id=id_)
        if tu_ocr:
            go_ocr = _go_ho_so_thanh_don(phien, ai, d, vao.tu_ho_so_ocr, tu_ocr)
        _phat(phien, 'them', d)
        ma_http = 201
    else:
        if not cua_toi(ai, d):
            raise LoiApi(404, KHONG_CO, 'Không có đơn này (có thể đã bị xóa).')
        if d.trang_thai == 'huy':                  # đã chuyển vào OCR vẫn sửa được (18/11/2026 — như sổ đơn trên máy)
            raise LoiApi(409, 'da_huy', 'Đơn này đã hủy — không lưu đè được.', hien_tai=ra_don(d))
        if vao.phien_ban is not None and vao.phien_ban != d.phien_ban:
            raise LoiApi(409, DU_LIEU_DOI, 'Đơn này vừa được người khác sửa (hoặc vừa ký bù) — chưa lưu; bấm lại đơn ở cột Theo ngày để '
                                           'lấy bản mới rồi sửa lại.', hien_tai=ra_don(d))
        RS.loi()
        from core import don_dang_ky as DD
        if vao.nguon == 'may_tinh' and d.mau in DD.MAU and vao.mau != d.mau:
            # như _luu_thay trên máy (12/11/2026): đơn đã lưu sửa được nội dung, không chuyển loại đơn — trang khóa ô Mẫu đơn khi sửa
            raise LoiApi(422, DU_LIEU_SAI, f'Đơn đã lưu là mẫu {DD.nhan_mau(d.mau)} — sửa được nội dung, không đổi được loại đơn. Muốn '
                                           'đổi loại: hủy đơn này ở cột Theo ngày rồi nhập đơn mới.', truong='mau')
        sua_may_tinh = d.nguon == 'dien_thoai' and isinstance((d.form or {}).get('o_nhap'), dict)
        if vao.nguon == 'dien_thoai' and vao.phien_ban is None and sua_may_tinh:
            # đơn điện thoại đã sửa trên máy tính (bản web, 17/11/2026): điện thoại gửi lại đúng bản đã gửi trước lần sửa đó (gửi lại cả
            # lô) → giữ bản sửa, không ghi gì; bản điện thoại đã đổi → 409, không đè âm thầm (app hiện câu này)
            if vao.form == d.form.get('dien_thoai'):
                return dong_bo.tra_loi(phien, lap, 200, {**ra_don(d, _sha_cua(phien, [d]), form=True), 'dien_chu': 0, 'lech_chu': 0})
            raise LoiApi(409, 'da_sua_tren_may_tinh', f'Đơn {d.ma} đã được sửa trên máy tính sau lần gửi trước — máy chủ giữ bản sửa đó, không '
                                                    'nhận bản điện thoại gửi lại. Sửa tiếp đơn này ở trang Nhập đơn trên máy tính; muốn gửi '
                                                    'các đơn khác của lô thì bỏ đơn này khỏi lô.', hien_tai=ra_don(d))
        if d.nguon == 'dien_thoai' and isinstance(vao.form.get('o_nhap'), dict):
            # sửa trên máy tính đơn điện thoại gửi: giữ bản ghi app đã gửi (form.dien_thoai) để nhận ra lần điện thoại gửi lại không đổi gì
            gia_tri['form'] = {**vao.form, 'dien_thoai': d.form.get('dien_thoai') if sua_may_tinh else d.form}
        if isinstance((d.form or {}).get('may_quan_tri'), dict):
            # đơn sổ đơn máy quản trị đẩy lên: giữ dấu lần đẩy để lượt đẩy sau (máy không đổi) không đè bản sửa ở đây (routers/nhap.py)
            gia_tri['form'] = {**gia_tri['form'], 'may_quan_tri': d.form['may_quan_tri']}
        truoc = {'ma': d.ma, 'thon': d.thon, 'ho_ten': d.ho_ten}
        if d.trang_thai == 'da_chuyen' and (khoa != d.khoa_ma or thon != d.thon
                                            or any(c in gia_tri and gia_tri[c] != getattr(d, c) for c in ('tep_don_id', 'tep_cccd_id'))):
            # đơn đã chuyển vào OCR mà đổi mã / thôn / file đơn / CCCD (như Lưu thay đổi trên máy gỡ kết quả cũ khỏi phiên): gỡ phần ở
            # OCR theo mã + thôn CŨ rồi về Đã lưu — Chuyển vào OCR lại. Điện thoại gửi lại đúng tệp cũ: không đổi gì ở OCR.
            go_ocr = _ve_da_luu(phien, ai, d, GHI_CHU_SUA)
        for k, v in gia_tri.items():
            setattr(d, k, v)
        d.phien_ban, d.sua_luc = d.phien_ban + 1, func.now()
        phien.flush()
        nhat_ky.ghi(phien, ai, 'sua', DOI_TUONG, d.id, truoc=truoc, sau={'ma': ma, 'thon': thon, 'ho_ten': d.ho_ten}, dia_ban_id=id_)
        _phat(phien, 'sua', d)
        ma_http = 200
    chu = chu_don.dien_chu(phien, ai, d)                # tự điền Thông tin chủ còn trống của thửa cần quy chủ (17/11/2026)
    phien.flush()
    phien.refresh(d)
    return dong_bo.tra_loi(phien, lap, ma_http, {**ra_don(d, _sha_cua(phien, [d]), form=True), 'dien_chu': chu['dien'],
                                                 'lech_chu': chu['lech'], **({'go_ocr': go_ocr} if go_ocr else {})})


@router.get('/dia-ban/{id_}/don')
def danh_sach(id_: int, ngay: str = Query('', max_length=10), nguoi: int | None = None, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _dia_ban(phien, ai, id_, 'xem')
    DP = _dp()
    hom_nay = TN.hom_nay()
    if ngay == DP.TRUOC:
        ngay_d = None
    else:
        try:
            ngay_d = date.fromisoformat(ngay) if ngay else hom_nay
        except ValueError:
            raise LoiApi(422, DU_LIEU_SAI, 'Ngày phải dạng yyyy-mm-dd.', truong='ngay') from None
    khoa = ngay_d.isoformat() if ngay_d else DP.TRUOC
    su_kien_id = dong_bo.id_su_kien_moi_nhat(phien)
    ngay_so = phien.execute(loc_nguoi(select(M.DonDkdd.ngay_luu, func.count()).where(M.DonDkdd.dia_ban_id == id_, M.DonDkdd.trang_thai != 'huy'),
                                      ai, nguoi).group_by(M.DonDkdd.ngay_luu)).all()
    dem = {n.isoformat(): s for n, s in ngay_so}
    # hồ sơ phiên ddk (quản trị viên, mọi người): đếm vào cùng ngày; mục "Trước 17.11" chỉ có hồ sơ
    hs = ho_so_ddk(phien, id_) if hien_ho_so(ai, nguoi) else []
    for x in hs:
        dem[x['khoa']] = dem.get(x['khoa'], 0) + 1
    dem.setdefault(hom_nay.isoformat(), 0)
    cac_ngay = [{'ngay': k, 'so': dem[k], **({'nhan': DP.NHAN_TRUOC} if k == DP.TRUOC else {})} for k in DP.sap_khoa(dem)]
    cac = []
    if ngay_d is not None:
        cua_ngay = select(M.DonDkdd).where(M.DonDkdd.dia_ban_id == id_, M.DonDkdd.ngay_luu == ngay_d, M.DonDkdd.trang_thai != 'huy')
        cac = phien.execute(loc_nguoi(cua_ngay, ai, nguoi).order_by(M.DonDkdd.id.desc())).scalars().all()
    sha = _sha_cua(phien, cac)
    nguoi_lam = []
    if ai.la_admin:
        # ô Người làm của quản trị viên: mọi người có đơn (chưa hủy) ở địa bàn, kèm số đơn của ngày đang xem
        so_ngay = dict(phien.execute(select(M.DonDkdd.nguoi_dung_id, func.count()).where(
            M.DonDkdd.dia_ban_id == id_, M.DonDkdd.ngay_luu == ngay_d, M.DonDkdd.trang_thai != 'huy').group_by(M.DonDkdd.nguoi_dung_id)).all()) \
            if ngay_d is not None else {}
        cac_nguoi = phien.execute(select(M.NguoiDung).where(M.NguoiDung.id.in_(
            select(M.DonDkdd.nguoi_dung_id).where(M.DonDkdd.dia_ban_id == id_, M.DonDkdd.trang_thai != 'huy')))).scalars().all()
        nguoi_lam = sorted(({'id': nd.id, 'ten': ten_nguoi(nd), 'so': so_ngay.get(nd.id, 0)} for nd in cac_nguoi),
                           key=lambda x: (x['ten'].lower(), x['id']))
        # đơn sổ đơn trên máy quản trị đẩy lên (day_len, không có người lưu): một dòng "Máy quản trị" cuối danh sách, lọc bằng nguoi=0
        may = loc_nguoi(select(M.DonDkdd.ngay_luu).where(M.DonDkdd.dia_ban_id == id_, M.DonDkdd.trang_thai != 'huy'), ai, ID_MAY_QUAN_TRI)
        if phien.execute(may.limit(1)).first() is not None:
            nguoi_lam.append({'id': ID_MAY_QUAN_TRI, 'ten': TEN_MAY_QUAN_TRI,
                              'so': phien.execute(select(func.count()).select_from(may.where(M.DonDkdd.ngay_luu == ngay_d).subquery())).scalar()
                              if ngay_d is not None else 0})
    ten = _nguoi_lam(phien, cac) if ai.la_admin else None
    ds = [ra_don(d, sha, nguoi=ten) for d in cac]
    ho_so = [x for x in hs if x['khoa'] == khoa]
    return {'hom_nay': hom_nay.isoformat(), 'ngay': khoa, 'cac_ngay': cac_ngay, 'ds': ds, 'ho_so': ho_so,
            'xem_tat_ca': ai.la_admin, 'nguoi_lam': nguoi_lam,
            'tong': {'don': len(ds), 'thua': sum(x['so_thua'] for x in ds), 'thieu_cccd': sum(1 for x in ds if not x['co_gt']),
                     'thieu_chu_ky': sum(1 for x in ds if not x['co_chu_ky']),
                     'chua_chuyen': sum(1 for x in ds if x['trang_thai'] == 'da_luu' and x['tep']['don']), 'ho_so': len(ho_so)},
            'thon': list(phien.execute(select(M.Thon.ten).where(M.Thon.dia_ban_id == id_).order_by(M.Thon.thu_tu, M.Thon.ten)).scalars()),
            'su_kien_id': su_kien_id}


def cau_hinh_cua(phien, db):
    """config.cau_hinh_app của địa bàn `db` trong CSDL: dựng dia_ban.json + thon.json vào thư mục tạm rồi đọc bằng chính mã đó; tên
    tỉnh / xã lấy từ CSDL. Dùng chung với trang Nhập đơn trên bản web (routers/nhap_don.py: Kính gửi, địa danh, mã xã)."""
    thon = phien.execute(select(M.Thon).where(M.Thon.dia_ban_id == db.id).order_by(M.Thon.thu_tu, M.Thon.id)).scalars().all()
    cfg = TN.loi()[0]
    with tempfile.TemporaryDirectory(prefix='banin_cau_hinh_') as tam:
        dd = cfg.duong_dan(Path(tam), db.ma)
        for duong, noi_dung in ((dd['DIA_BAN_PATH'], {k: v for k, v in (db.cau_hinh or {}).items() if k != 'da_lam'}),
                                (dd['THON_PATH'], {'thon': [t.ten for t in thon], 'to_ban_do': {t.ten: t.to_ban_do for t in thon if t.to_ban_do},
                                                   'thon_cu': {t.ten: t.thon_cu for t in thon if t.thon_cu}})):
            Path(duong).parent.mkdir(parents=True, exist_ok=True)
            Path(duong).write_text(json.dumps(noi_dung, ensure_ascii=False), encoding='utf-8')
        ch = cfg.cau_hinh_app(db.ma, tam)
    ch.update(tinh=db.ten_tinh, xa=db.ten_xa)
    return ch


@router.get('/dia-ban/{id_}/cau-hinh-app')
def cau_hinh_app(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Cấu hình địa bàn cho app điện thoại làm đơn, đúng khuôn GET /api/dia-ban của máy chủ 8510 (một địa bàn): dựng dia_ban.json +
    thon.json từ CSDL vào thư mục tạm rồi đọc bằng chính config.cau_hinh_app — app chỉ giữ một cách đọc. Tên tỉnh / xã lấy từ CSDL."""
    _dia_ban(phien, ai, id_, 'xem')
    ch = cau_hinh_cua(phien, phien.get(M.DiaBan, id_))
    return {'phien_ban': TN.loi()[0].CAU_HINH_APP_PHIEN_BAN, 'tao_luc': datetime.now(TN.GIO_VN).replace(tzinfo=None).isoformat(timespec='seconds'),
            'dang_lam': ch['ma'], 'dia_ban': [ch]}


@router.get('/dia-ban/{id_}/don/tim')
def tim(id_: int, tu: str = Query(min_length=1, max_length=60), nguoi: int | None = None, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _dia_ban(phien, ai, id_, 'xem')
    chu = ' '.join(tu.split())
    cau = select(M.DonDkdd).where(M.DonDkdd.dia_ban_id == id_, M.DonDkdd.trang_thai != 'huy',
                                  or_(M.DonDkdd.ma.ilike(f'%{chu}%'), M.DonDkdd.ho_ten.ilike(f'%{chu}%')))
    cac = phien.execute(loc_nguoi(cau, ai, nguoi).order_by(M.DonDkdd.ngay_luu.desc(), M.DonDkdd.id.desc()).limit(100)).scalars().all()
    sha = _sha_cua(phien, cac)
    ten = _nguoi_lam(phien, cac) if ai.la_admin else None
    khoa = ''.join(chu.split()).casefold()
    ho_so = [x for x in (ho_so_ddk(phien, id_) if hien_ho_so(ai, nguoi) else [])
             if khoa in ''.join(x['ma'].split()).casefold() or khoa in ''.join(x['ho_ten'].split()).casefold()][:100]
    return {'ds': [ra_don(d, sha, nguoi=ten) for d in cac], 'ho_so': ho_so}


@router.get('/dia-ban/{id_}/don/in')
def in_ca_ngay(id_: int, request: Request, ngay: date, nguoi: int | None = None, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Mọi đơn đã lưu trong ngày mà người này được thấy (mới trước, như cột Theo ngày — quản trị viên: của mọi người, hoặc của người
    `nguoi`): "<Mã> - GCN.pdf" rồi "<Mã> - GT.pdf" khi có, ghép in hai mặt (core/don_dang_ky.ghep_in_hai_mat — mỗi file bắt đầu ở tờ
    mới). Header X-BaNin-Thieu = số đơn chưa có PDF đơn."""
    _dia_ban(phien, ai, id_, 'xem')
    kho = _kho(request)
    cua_ngay = select(M.DonDkdd).where(M.DonDkdd.dia_ban_id == id_, M.DonDkdd.ngay_luu == ngay, M.DonDkdd.trang_thai != 'huy')
    cac = phien.execute(loc_nguoi(cua_ngay, ai, nguoi).order_by(M.DonDkdd.id.desc())).scalars().all()
    sha = _sha_cua(phien, cac)
    tep, thieu = [], 0
    for d in cac:
        if not d.tep_don_id:
            thieu += 1
            continue
        for c in ('tep_don_id', 'tep_cccd_id'):
            if getattr(d, c):
                try:
                    tep.append(kho.mo(sha[getattr(d, c)]))
                except KhongCoTep:
                    thieu += c == 'tep_don_id'
    if not tep:
        raise LoiApi(404, KHONG_CO, 'Ngày này chưa có đơn nào có file PDF để in.')
    RS.loi()
    from core import don_dang_ky as DD
    return Response(DD.ghep_in_hai_mat(tep), media_type='application/pdf',
                    headers={'X-BaNin-Thieu': str(thieu), 'Content-Disposition': f'inline; filename="don_{ngay.isoformat()}.pdf"'})


@router.get('/don/{id_}')
def mot(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    d = _don(phien, ai, id_, 'xem')
    return ra_don(d, _sha_cua(phien, [d]), form=True)


@router.get('/don/{id_}/tep/{loai}')
def tep_don(id_: int, loai: Literal['don', 'cccd', 'chu_ky', 'truoc', 'sau', 'chu_ky_cho'], request: Request, ai: NguoiHienTai = DANG_NHAP,
            phien: Session = PHIEN):
    d = _don(phien, ai, id_, 'xem')
    kho = _kho(request)
    cot, kieu, duoi = LOAI_TEP[loai] if loai in LOAI_TEP else ('chu_ky_cho_tep_id', 'image/png', 'chu_ky_cho.png')
    tid = getattr(d, cot)
    if not tid:
        raise LoiApi(404, KHONG_CO, 'Đơn này chưa có tệp đó.')
    try:
        du_lieu = kho.mo(phien.get(M.Tep, tid).sha256).read_bytes()
    except KhongCoTep:
        raise LoiApi(404, 'chua_co_tep', 'Tệp của đơn không còn trong kho tệp của máy chủ.') from None
    if loai == 'chu_ky_cho' and du_lieu[:3] == b'\xff\xd8\xff':
        kieu, duoi = 'image/jpeg', 'chu_ky_cho.jpg'
    ten = f'{d.ma} - {duoi}' if loai in ('don', 'cccd') else duoi
    return Response(du_lieu, media_type=kieu, headers={'Cache-Control': 'private, max-age=600',
                                                      'Content-Disposition': f"inline; filename*=UTF-8''{_ten_url(ten)}"})


@router.get('/ho-so-ddk/{id_}/form')
def form_ho_so_ddk(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Kết quả đọc của một hồ sơ phiên đơn ĐKĐĐ đổi sang ô nhập của trang Nhập đơn (core/nhap_don_form.form_ocr — như 8501) — bấm hồ
    sơ ở cột Theo ngày (18/11/2026) nạp vào form như một đơn mới. Quyền như tệp của hồ sơ. → {'ma', 'phien', 'form', 'ngay_don'}."""
    hs = phien.get(M.HoSo, id_)
    po = phien.get(M.PhienOcr, hs.phien_ocr_id) if hs is not None else None
    if po is None or not po.ma.startswith(_dp().TIEN_TO) or not ai.la_admin:
        raise LoiApi(404, KHONG_CO, 'Không có hồ sơ này (có thể đã bị gỡ khỏi phiên).')
    kiem_quyen(phien, ai, po.dia_ban_id, 'xem')
    RS.loi()
    from core import nhap_don_form as F
    r = F.form_ocr(hs.ket_qua)
    return {'ma': hs.ma, 'phien': po.ma, 'form': r['o_nhap'], 'ngay_don': r['ngay_don'].strftime('%d/%m/%Y') if r['ngay_don'] else ''}


@router.get('/ho-so-ddk/{id_}/tep/{loai}')
def tep_ho_so_ddk(id_: int, loai: Literal['don', 'cccd', 'ca'], request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """PDF đơn ("<Mã> - GCN.pdf") / CCCD ("<Mã> - GT.pdf") của một hồ sơ phiên đơn ĐKĐĐ — cột Theo ngày của trang Nhập đơn. `ca`
    (18/11/2026 — bấm hồ sơ: khung bên phải hiện bản quét gốc): đơn nối tiếp CCCD trong một PDF (thiếu GT thì chỉ đơn —
    core/don_dang_ky.noi_pdf). Như danh sách: chỉ quản trị viên; hồ sơ không thuộc phiên ddk_ → 404."""
    hs = phien.get(M.HoSo, id_)
    po = phien.get(M.PhienOcr, hs.phien_ocr_id) if hs is not None else None
    if po is None or not po.ma.startswith(_dp().TIEN_TO) or not ai.la_admin:
        raise LoiApi(404, KHONG_CO, 'Không có hồ sơ này (có thể đã bị gỡ khỏi phiên).')
    kiem_quyen(phien, ai, po.dia_ban_id, 'xem')
    t = phien.execute(select(M.HoSoTep.ten, M.Tep.sha256).join(M.Tep, M.Tep.id == M.HoSoTep.tep_id)
                      .where(M.HoSoTep.ho_so_id == id_).order_by(M.HoSoTep.ten)).all()
    chon = {k: next(((ten, sha) for ten, sha in t if ten.lower().endswith(duoi)), None)
            for k, duoi in (('don', ' - gcn.pdf'), ('cccd', ' - gt.pdf'))}
    cac = [chon['don'], chon['cccd']] if loai == 'ca' else [chon[loai]]
    if cac[0] is None:
        raise LoiApi(404, KHONG_CO, 'Hồ sơ này chưa có tệp đó.' if loai != 'ca' else 'Hồ sơ này chưa có PDF đơn.')
    kho = _kho(request)
    try:
        du_lieu = [kho.mo(c[1]).read_bytes() for c in cac if c is not None]
    except KhongCoTep:
        raise LoiApi(404, 'chua_co_tep', 'Tệp của hồ sơ không còn trong kho tệp của máy chủ.') from None
    ten = cac[0][0]
    if loai == 'ca':
        RS.loi()
        from core import don_dang_ky as DD
        du_lieu, ten = [DD.noi_pdf(du_lieu)], f'{hs.ma} - don va CCCD.pdf'
    return Response(du_lieu[0], media_type='application/pdf', headers={'Cache-Control': 'private, max-age=600',
                                                                      'Content-Disposition': f"inline; filename*=UTF-8''{_ten_url(ten)}"})


def _ten_url(ten):
    from urllib.parse import quote
    return quote(ten)


@router.post('/don/{id_}/ky-bu')
def ky_bu(id_: int, vao: KyBuVao, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN, lap: YeuCauLap = KHOA_LAP):
    d = _don(phien, ai, id_, 'sua')
    kho = _kho(request)
    cu = dong_bo.lap_lai(phien, ai, lap)
    if cu is not None:
        return cu
    tep = _tep_ids(phien, kho, d.dia_ban_id, TepDon(don=vao.don, chu_ky=vao.chu_ky))
    if d.trang_thai == 'huy':
        raise LoiApi(409, 'da_huy', 'Đơn này đã hủy.')
    d = dong_bo.cap_nhat(phien, M.DonDkdd, id_, vao.phien_ban, {**tep, 'ky_bu_luc': func.now(), 'chu_ky_cho_tep_id': None,
                                                                'chu_ky_cho_luc': None, 'chu_ky_cho_boi': ''}, ra_don)
    if d.trang_thai == 'da_chuyen':
        _thay_don_ocr(phien, d, tep['tep_don_id'])        # đơn đã ký thay bản chưa ký ở OCR, dòng rà soát giữ nguyên (như trên máy)
    nhat_ky.ghi(phien, ai, 'ky_bu', DOI_TUONG, d.id, sau={'ma': d.ma}, dia_ban_id=d.dia_ban_id)
    _phat(phien, 'sua', d)
    return dong_bo.tra_loi(phien, lap, 200, ra_don(d, _sha_cua(phien, [d])))


@router.post('/don/{id_}/bo-sung-cccd')
def bo_sung_cccd(id_: int, vao: BoSungCccdVao, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN,
                 lap: YeuCauLap = KHOA_LAP):
    """Bổ sung CCCD cho đơn đã lưu thiếu thẻ (17/11/2026 — nút Bổ sung CCCD ở hộp Lưu lên máy chủ của bản web, như bo_sung của
    POST /api/nhap-don/luu-ho-so trên máy): chỉ thêm "<Mã> - GT.pdf" + ảnh hai mặt thẻ đã tải lên kho của địa bàn, đơn và ngày lưu giữ
    nguyên. Đơn đã có CCCD → 409 da_co_gt (không đè — thay thẻ thì sửa đơn rồi Lưu thay đổi); đã hủy → 409 da_huy; đơn đã đổi từ lúc
    đọc → 409 du_lieu_doi. Đơn đã chuyển vào OCR (18/11/2026 — trên máy bổ sung được và dòng báo cáo dựng lại theo thẻ): bổ sung rồi gỡ
    phần của đơn ở OCR (_ve_da_luu) — đơn về Đã lưu, Chuyển vào OCR lại để đọc cả CCCD; máy thợ đang OCR thôn đó → 409 dang_ocr."""
    d = _don(phien, ai, id_, 'sua')
    kho = _kho(request)
    cu = dong_bo.lap_lai(phien, ai, lap)
    if cu is not None:
        return cu
    tep = _tep_ids(phien, kho, d.dia_ban_id, TepDon(cccd=vao.cccd, truoc=vao.truoc, sau=vao.sau))
    if d.trang_thai == 'huy':
        raise LoiApi(409, 'da_huy', 'Đơn này đã hủy.')
    if co_gt(d):
        raise LoiApi(409, 'da_co_gt', f'Đơn {d.ma} đã có CCCD — không đè; muốn thay CCCD thì bấm đơn đó ở cột Theo ngày, chọn lại ảnh thẻ '
                                      'rồi bấm Lưu thay đổi.', hien_tai=ra_don(d))
    d = dong_bo.cap_nhat(phien, M.DonDkdd, id_, vao.phien_ban, tep, ra_don)
    go_ocr = _ve_da_luu(phien, ai, d, GHI_CHU_BO_SUNG) if d.trang_thai == 'da_chuyen' else None
    nhat_ky.ghi(phien, ai, 'bo_sung_cccd', DOI_TUONG, d.id, sau={'ma': d.ma}, dia_ban_id=d.dia_ban_id)
    phien.flush()
    _phat(phien, 'sua', d)
    return dong_bo.tra_loi(phien, lap, 200, {**ra_don(d, _sha_cua(phien, [d])), **({'go_ocr': go_ocr} if go_ocr else {})})


@router.get('/dia-ban/{id_}/don/chua-ky')
def chua_ky(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _dia_ban(phien, ai, id_, 'xem')
    cau = select(M.DonDkdd).where(M.DonDkdd.dia_ban_id == id_, M.DonDkdd.trang_thai != 'huy', M.DonDkdd.nguon == 'may_tinh',
                                  M.DonDkdd.tep_chu_ky_id.is_(None), M.DonDkdd.chu_ky_cho_tep_id.is_(None))
    # điện thoại ghép bằng mã dùng chính tài khoản của người tạo mã → thấy đơn chưa ký của người đó (quản trị viên: của mọi người)
    cac = phien.execute(loc_nguoi(cau, ai).order_by(M.DonDkdd.ngay_luu.desc(), M.DonDkdd.id.desc()).limit(500)).scalars().all()
    return {'ds': [{'id': d.id, 'ho_ten': d.ho_ten, 'ma': d.ma, 'thon': d.thon, 'so_thua': d.so_thua,
                    'ngay': d.ngay_luu.strftime('%d/%m/%Y')} for d in cac]}


@router.post('/don/{id_}/chu-ky-cho')
def chu_ky_cho(id_: int, request: Request, anh: UploadFile = File(...), ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Ký bù trên điện thoại (như POST /api/ky-bu/{id} của 8510): máy chủ không dựng lại đơn (đơn làm bằng mẫu Word + Edge trên máy
    tính) — giữ chữ ký chờ, app máy tính mở trang Nhập đơn thì dựng lại đơn kèm chữ ký (giữ ngày lưu) rồi gọi /ky-bu. Gửi lại chữ ký
    khác trước khi ghép → thay chữ ký chờ."""
    kho = _kho(request)
    du_lieu = anh.file.read(TN_ANH_TOI_DA + 1)
    if len(du_lieu) > TN_ANH_TOI_DA:
        raise LoiApi(413, 'qua_lon', 'Ảnh chữ ký quá lớn.')
    if not (du_lieu[:8] == b'\x89PNG\r\n\x1a\n' or du_lieu[:3] == b'\xff\xd8\xff'):
        raise LoiApi(415, 'anh_sai', 'Chữ ký phải là ảnh PNG hoặc JPEG.', truong='anh')
    d = _don(phien, ai, id_, 'sua', khoa=True)
    if d.trang_thai == 'huy':
        raise LoiApi(409, 'da_huy', 'Đơn này đã hủy.')
    if d.tep_chu_ky_id is not None:
        raise LoiApi(409, 'da_ky', 'Đơn này đã có chữ ký.')
    if d.nguon != 'may_tinh':
        raise LoiApi(409, 'don_dien_thoai', 'Đơn làm trên điện thoại — ký trong đơn trên điện thoại đó rồi gửi lại lô đơn.')
    sha = hashlib.sha256(du_lieu).hexdigest()
    kho.nhan(sha, [du_lieu])
    _ghi_tai_len(phien, ai, d.dia_ban_id, sha, len(du_lieu))
    tid = TN.tep_id(phien, sha, len(du_lieu))
    d = dong_bo.cap_nhat(phien, M.DonDkdd, id_, d.phien_ban, {'chu_ky_cho_tep_id': tid, 'chu_ky_cho_luc': func.now(),
                                                              'chu_ky_cho_boi': ai.thiet_bi.ten[:200]}, ra_don)
    nhat_ky.ghi(phien, ai, 'chu_ky_cho', DOI_TUONG, d.id, sau={'ma': d.ma}, dia_ban_id=d.dia_ban_id)
    _phat(phien, 'sua', d)
    return {'ma': d.ma, 'thon': d.thon, 'ho_ten': d.ho_ten, 'ngay_don': d.ngay_luu.strftime('%d/%m/%Y'), 'loi_phien': '', 'cho_ghep': True}


@router.delete('/don/{id_}')
def huy(id_: int, phien_ban: int = Query(...), ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN, lap: YeuCauLap = KHOA_LAP):
    d = _don(phien, ai, id_, 'sua')
    cu = dong_bo.lap_lai(phien, ai, lap)
    if cu is not None:
        return cu
    truoc = d.trang_thai
    # đơn đã chuyển vào OCR (18/11/2026 — như Xóa đơn trên máy): gỡ phần của đơn ở OCR (dòng rà soát Loại bỏ) rồi mới hủy; phiên bản
    # lệch → cap_nhat 409, cả lần gỡ cũng không ghi (một giao dịch)
    go_ocr = _go_ocr(phien, ai, d, GHI_CHU_HUY.format(luc=datetime.now(TN.GIO_VN).strftime('%d/%m/%Y %H:%M'))) if truoc == 'da_chuyen' else None
    d = dong_bo.cap_nhat(phien, M.DonDkdd, id_, phien_ban, {'trang_thai': 'huy', **({'chuyen': {**(d.chuyen or {}), 'go': go_ocr}}
                                                                                   if go_ocr else {})}, ra_don)
    nhat_ky.ghi(phien, ai, 'huy', DOI_TUONG, d.id, truoc={'trang_thai': truoc}, sau={'trang_thai': 'huy', **({'go': go_ocr} if go_ocr else {})},
                dia_ban_id=d.dia_ban_id)
    _phat(phien, 'sua', d)
    chu = chu_don.dien_chu(phien, ai, d, xoa=True)      # ô Thông tin chủ đơn này đã tự điền trả về giá trị trước
    return dong_bo.tra_loi(phien, lap, 200, {**ra_don(d), 'tra_chu': chu['tra'], **({'go_ocr': go_ocr} if go_ocr else {})})


@router.post('/dia-ban/{id_}/don/chuyen')
def chuyen(id_: int, vao: ChuyenVao, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN, lap: YeuCauLap = KHOA_LAP):
    """Đơn đã lưu (có PDF đơn) → da_chuyen + một việc OCR đơn ĐKĐĐ mỗi thôn: máy thợ tải "<Mã> - GCN.pdf" / "<Mã> - GT.pdf" về
    dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ rồi chạy Bước 4 --loai ddk."""
    _dia_ban(phien, ai, id_, 'sua')
    cu = dong_bo.lap_lai(phien, ai, lap)
    if cu is not None:
        return cu
    cau = select(M.DonDkdd).where(M.DonDkdd.dia_ban_id == id_, M.DonDkdd.trang_thai == 'da_luu', M.DonDkdd.tep_don_id.is_not(None))
    if vao.ngay:
        cau = cau.where(M.DonDkdd.ngay_luu == vao.ngay)
    if vao.ids is not None:
        cau = cau.where(M.DonDkdd.id.in_(vao.ids))
    cac = phien.execute(loc_nguoi(cau, ai, vao.nguoi).order_by(M.DonDkdd.id).with_for_update()).scalars().all()
    if not cac:
        raise LoiApi(409, 'khong_co_ho_so', 'Không có đơn đã lưu nào (có file đơn) để chuyển.')
    TN.kiem_dang_ocr(phien, id_, [d.thon for d in cac], 'ddk')
    sha = _sha_cua(phien, cac)
    luc = datetime.now(TN.GIO_VN).isoformat(timespec='seconds')
    theo_thon = {}
    for d in cac:
        tep = [{'ten': f'{d.ma} - GCN.pdf', 'sha256': sha[d.tep_don_id]}]
        if d.tep_cccd_id:
            tep.append({'ten': f'{d.ma} - GT.pdf', 'sha256': sha[d.tep_cccd_id]})
        d.trang_thai, d.chuyen, d.phien_ban, d.sua_luc = 'da_chuyen', {'luc': luc, 'tep': tep}, d.phien_ban + 1, func.now()
        theo_thon.setdefault(d.thon, []).append(d)
        nhat_ky.ghi(phien, ai, 'chuyen', DOI_TUONG, d.id, sau={'ma': d.ma}, dia_ban_id=id_)
        _phat(phien, 'sua', d)
    cac_viec = []
    for thon, ds in theo_thon.items():
        v = TN.xep_viec_ocr(phien, ai, id_, thon, 'ddk', 'don_dkdd', [{'id': d.id, 'ma': d.ma, 'tep': d.chuyen['tep']} for d in ds])
        for d in ds:
            d.chuyen = {**d.chuyen, 'viec_id': v.id}
        cac_viec.append({'id': v.id, 'thon': thon, 'so_ho_so': len(ds)})
    return dong_bo.tra_loi(phien, lap, 200, {'so_don': len(cac), 'viec': cac_viec})
