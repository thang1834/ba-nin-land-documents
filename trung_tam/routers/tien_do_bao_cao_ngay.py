"""Tab Báo cáo ngày của trang Tiến độ trên bản web / app Bá Nin 0.7.0 (17/11/2026, docs/may-chu-trung-tam.md mục 5t) — CÙNG KHUÔN với
/api/bao-cao-ngay/* của 8501 (ui/api/routers/tien_do_bao_cao_ngay.py) để dùng lại nguyên màn hình (components/tien_do/BaoCaoNgay.vue).

GET  /api/v1/dia-ban/{id}/bao-cao-ngay/trang-thai    quyền xem — thôn, có file chưa, file sửa lúc nào, lần cập nhật gần nhất, `duoc_sua`
POST /api/v1/dia-ban/{id}/bao-cao-ngay/tao-file      quyền sửa — có thôn mà chưa có file → dựng file theo mẫu (đã có → 409 da_co)
GET  /api/v1/dia-ban/{id}/bao-cao-ngay/bao-cao       quyền xem — bảng TỔNG HỢP + bảng từng thôn (ô công thức tính lại như trong file)
GET  /api/v1/dia-ban/{id}/bao-cao-ngay/tai-file      quyền xem — tải BAO_CAO_CONG_VIEC.xlsx
PUT  /api/v1/dia-ban/{id}/bao-cao-ngay/nhap-tay      quyền sửa — Phân khai 2026 / 2027 (không bắt buộc) + Đã bàn giao VPĐK của một thôn
PUT  /api/v1/dia-ban/{id}/bao-cao-ngay/ky-theo-doi   quyền sửa — dòng "Kỳ theo dõi: …"
POST /api/v1/dia-ban/{id}/bao-cao-ngay/cap-nhat      quyền sửa — ▶ Cập nhật hôm nay: ghi số lũy kế của từng thôn vào file
POST /api/v1/dia-ban/{id}/bao-cao-ngay/google-sheet  quyền xem — bản Google Sheet cố định của file (trung_tam/bao_cao_drive.py): đưa bản
                                                     mới lên nếu cần, cho Gmail người bấm quyền xem → {url}
GET  /api/v1/dia-ban/{id}/bao-cao-ngay/chia-se       quyền sửa — {url, nguoi: [{email, vai}]} những người xem được Google Sheet
POST /api/v1/dia-ban/{id}/bao-cao-ngay/chia-se       quyền sửa — {email}: cho một Gmail quyền xem (Google gửi thư kèm link)
DELETE /api/v1/dia-ban/{id}/bao-cao-ngay/chia-se?email=  quyền sửa — bỏ quyền xem của một Gmail

Nghiệp vụ nằm trọn trong scripts/bao_cao_ngay.py (mẫu file, phép đếm, điền, số nhập tay) — ở đây chỉ có DatabaseSource: NGUỒN của script đó
đọc từ CSDL thay cho NguonMay đọc file dưới data/. Các bảng thay cho file:

  thon.json                                 bảng thon (tên theo thứ tự, to_ban_do, thon_cu); bảng quy đổi tờ: dia_ban.cau_hinh
  dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx  bảng phan_loai_thua (mỗi TDP một phiên Bước 1) — như trang Tiến độ (routers/tien_do.py)
  ban_do/nhat_ky_quy_chu.xlsx               quy_chu_thua phủ quy_chu_sua (trung_tam/ban_do.ghep_quy_chu)
  dot/<phiên>/ra_soat.xlsx                  bảng ra_soat_dong, chỉ bảng tên ra_soat.xlsx; thôn của phiên theo phien_ocr.tong_ket / manifest
  ban_giao/so_ban_giao.xlsx                 bảng ban_giao (chưa có dòng nào = chưa có sổ: H, I không tự đếm)

FILE BÁO CÁO nằm trong CÂY TỆP của địa bàn (bảng tep_dia_ban — trung_tam/tep_dia_ban.py), đúng đường dẫn như trên máy:
bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx và bao_cao_ngay/bao_cao_ngay.json. File chính là chỗ lưu số nhập tay (phân khai, bàn giao VPĐK, kỳ
theo dõi), ngày thực hiện và nền ô tự đếm — mọi hàm của script đọc / ghi workbook, nên không cần bảng mới, không migration; quản trị
viên đưa file đang dùng ở máy quản trị lên bằng `day_len --tep bao_cao_ngay` thì số nhập tay cũ có ngay trên bản web.

Khác bản trên máy:
- ▶ Cập nhật hôm nay chạy NGAY trong yêu cầu (đọc CSDL vài giây), không qua hàng đợi việc; không tính thử công thức bằng LibreOffice
  (file dựng từ mẫu trong mã, Excel tự tính khi mở) — không có khung việc / log.
- Mọi lệnh ghi của một địa bàn đi lần lượt (khóa tư vấn của giao dịch) thay cho khóa theo tên + 423 của máy.
- Số Bước 1 theo bảng phan_loai_thua nên cùng độ trễ với trang Tiến độ / Bản đồ; thửa có ở hai TDP tính cho TDP đứng trước theo thứ tự
  đẩy lên (máy: theo tên thư mục phiên).
- Tổng phân khai theo thôn (17/11/2026) dùng cùng quy tắc của máy; bảng phan_loai_thua không giữ cột tờ 3 cấp của danh sách phân
  loại nên tờ 3 cấp (cần cho phần "thôn cũ tách") lấy theo sổ theo dõi (thua_buoc1, 18/11/2026) — địa bàn chưa có sổ theo dõi trên
  máy chủ thì phần thôn cũ tách không áp dụng, thôn mới khai thôn cũ tách không kèm tờ có Tổng phân khai nhỏ hơn bản trên máy.
- Giờ / ngày theo giờ Việt Nam; máy ghi trong tóm tắt là "chủ trung tâm" (trang hiện "máy chủ trung tâm").
- Bản Google Sheet cố định (18/11/2026): mỗi lần file đổi (bốn lệnh ghi ở đây, lượt `day_len` mang file) máy chủ hẹn việc nền đưa bản
  mới lên Sheet của địa bàn sau khi trả lời (dong_bo_nen) — Drive chậm / lỗi không làm hỏng lệnh ghi; nút Mở trên Google Sheets đồng bộ
  ngay trong lời gọi nên luôn mở đúng bản mới nhất."""

import hashlib
import io
import json
import logging
import zipfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from trung_tam import ban_do as BDT
from trung_tam import bao_cao_drive as BCD
from trung_tam import mo_hinh as M
from trung_tam import nhat_ky, viec
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam import tep_dia_ban as TDB
from trung_tam.csdl import SESSION
from trung_tam.dau_tep import file_name_prefix
from trung_tam.kho_tep import NoFile
from trung_tam.loi import ALREADY_EXISTS, INVALID_DATA, NOT_FOUND, INSUFFICIENT_PERMISSION, ApiError
from trung_tam.routers import tien_do as TDR
from trung_tam.xac_thuc import SIGN_IN, CurrentUser, check_permission

LOG = logging.getLogger(__name__)
router = APIRouter(prefix='/api/v1/dia-ban/{id_}/bao-cao-ngay')
REPORT_DIR = 'bao_cao_ngay'                # trong cây tệp của địa bàn — như data/<địa bàn>/bao_cao_ngay/ trên máy
SHEET_JOB_KIND = 'sheet_bcn'           # đưa file lên Google Sheet (viec.nen_qua_hang — hen_dong_bo / lam_dong_bo); mỗi địa bàn một việc mở
REPORT_LOCK_KEY = 731_420_021         # khóa tư vấn (kèm id địa bàn): đọc – sửa – ghi file báo cáo của một địa bàn đi lần lượt
MIME_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
READ_ERRORS = (ValueError, OSError, zipfile.BadZipFile, KeyError)
CORRUPT_FILE_CODE = 'file_hong'
MAX_COUNT = 9_999_999
SERVER_MACHINE_NAME = 'chủ trung tâm'                   # 'may' của tóm tắt — trang ghép "máy " + tên
NO_FILE_MESSAGE = 'Chưa có file báo cáo.'
NOT_CREATED_MESSAGE = 'Chưa có file báo cáo của địa bàn — người có quyền sửa địa bàn mở tab này thì file được tạo theo mẫu.'


class BanGiao(BaseModel):
    giao_gcn: int | None = Field(None, ge=0, le=MAX_COUNT)
    giao_don: int | None = Field(None, ge=0, le=MAX_COUNT)


class NhapTay(BaseModel):
    """Số nhập tay của một thôn: phân khai 2026 / 2027 và số đã bàn giao VPĐK theo loại đất (None = để trống)."""
    thon: str = Field(min_length=1, max_length=120)
    phan_khai_2026: int | None = Field(None, ge=0, le=MAX_COUNT)
    phan_khai_2027: int | None = Field(None, ge=0, le=MAX_COUNT)
    ban_giao: dict[str, BanGiao] = Field(default_factory=dict, max_length=7)       # sáu loại đất + dòng Chưa khớp danh sách phân khai


class Ky(BaseModel):
    ky: str = Field('', max_length=80)


class ChiaSe(BaseModel):
    email: str = Field(min_length=3, max_length=320)


def _core_modules():
    """→ (config, bao_cao_ngay, core.tien_do, core.tien_do_hien, ban_giao) — mã dùng chung với giao diện trên máy."""
    RS.error()
    import ban_giao
    import bao_cao_ngay
    import config
    from core import tien_do, tien_do_hien
    return config, bao_cao_ngay, tien_do, tien_do_hien, ban_giao


# ------------------------------------------------------------------------------------------------------------ nguồn đọc CSDL
class DatabaseSource:
    """Nguồn của scripts/bao_cao_ngay.py trên máy chủ trung tâm — cùng các hàm với NguonMay, dữ liệu từ CSDL, file báo cáo trong cây
    tệp của địa bàn. `kho` = kho tệp của máy chủ (None: chỉ đọc được số liệu, không đọc / ghi được file)."""

    def __init__(self, gd, db, kho=None, nguoi_id=None):
        self.gd, self.db, self.kho, self.nguoi_id = gd, db, kho, nguoi_id
        self.cfg, self.BCN, self.TD, _, self.ban_giao = _core_modules()
        self.duong = f'{REPORT_DIR}/{self.cfg.DAILY_REPORT_FILE}'
        self.duong_tom_tat = f'{REPORT_DIR}/{self.BCN.SUMMARY_NAME}'
        self._cache = {}                                   # đường dẫn → bytes đã đọc trong yêu cầu này

    # ---- tên, thôn
    def describe(self):
        return f'file báo cáo của {self.db.ten_xa} trên máy chủ'

    def name(self):
        return self.db.ten_xa

    def commune_level_name(self):
        """'Xã' / 'Phường' / … của địa bàn như config.commune_level_name: Địa chỉ 2 cấp ở cột cau_hinh → bảng có sẵn trong chương trình → ''."""
        dc = (self.db.cau_hinh or {}).get('dia_chi_2_cap')
        dc = dc if isinstance(dc, dict) else (self.cfg.ADDRESS_2_LEVEL.get(self.db.ma) or {})
        return self.cfg._first_level(dc.get('xa_moi'), self.cfg.COMMUNE_LEVEL)

    def _village_rows(self):
        return self.gd.execute(select(M.Hamlet.ten, M.Hamlet.to_ban_do, M.Hamlet.thon_cu).where(M.Hamlet.dia_ban_id == self.db.id)
                               .order_by(M.Hamlet.thu_tu, M.Hamlet.id)).all()

    def list_village(self):
        """Thôn / TDP của địa bàn; chưa khai thì tên các sheet của file báo cáo đã có."""
        thon = [t for t, _, _ in self._village_rows()]
        if not thon and self.has_report():
            wb = self.BCN._open_report(self.file, read_only=True)
            try:
                thon = list(self.BCN.match_tdp_sheet(wb.sheetnames)[0].values())
            finally:
                wb.close()
        return thon

    def sheet_village(self):
        return {t: list(ds) for t, ds, _ in self._village_rows() if ds}

    def old_village(self):
        """{thôn: {thôn cũ: [tờ theo số của xã cũ]}} — cột thon_cu của bảng thon (như thon.json trên máy)."""
        return {t: cu for t, _, cu in self._village_rows() if cu}

    def convert_sheet(self):
        """Bảng quy đổi tờ của địa bàn như config.convert_sheet (trung_tam/ban_do.quy_doi); không có → None."""
        return BDT.convert(self.db)

    # ---- số liệu
    def read_journal(self):
        """Quy chủ: nhật ký máy quản trị đã đẩy phủ phần sửa ngay trên máy chủ — như trang Bản đồ và trang Tiến độ của bản web."""
        def bang(mo_hinh):
            return dict(self.gd.execute(select(mo_hinh.ma_to_thua, mo_hinh.gia_tri).where(mo_hinh.dia_ban_id == self.db.id)).all())
        return BDT.join_owner_assignment(bang(M.ParcelOwnerAssignment), bang(M.OwnerAssignmentEdit))

    def parcel_step1(self, nhat_ky):
        """[(TDP của phiên Bước 1, {Mã tờ-thửa: …} như tien_do.classification_counts parcels=)] từ bảng phan_loai_thua, theo thứ tự TDP. Bảng
        không giữ cột Xã 3 cấp / Số tờ bản đồ (3 cấp) của danh sách phân loại: lấy theo dòng cùng Mã tờ-thửa của sổ theo dõi (sổ dựng từ
        chính file Bước 1) như trang Tiến độ của bản web (routers/tien_do._classification) — Tổng phân khai theo thôn cần tờ 3 cấp cho phần
        "thôn cũ tách" (18/11/2026: thiếu tờ 3 cấp nên Vũ Xá của Cẩm Lý trên web ra 2.451, máy 2.965)."""
        thua_so = {}
        TDR._tracking_ledger(self.gd, self.db.id, self.TD, thua_so)
        theo = {}
        for tdp, ma_phien, ma, sheet, ten_chu, tt_chu, xa3, to3 in self.gd.execute(
                select(M.ParcelClassification.tdp, M.ParcelClassification.phien, M.ParcelClassification.ma_to_thua,
                       *(M.ParcelClassification.gia_tri[c].astext for c in TDR.STEP1_COLUMNS))
                .where(M.ParcelClassification.dia_ban_id == self.db.id).order_by(M.ParcelClassification.thu_tu_tdp, M.ParcelClassification.id)):
            d = self.TD.classification_row(ma, ten_chu, tt_chu, xa3, to3, nhat_ky)
            if not d[3] and (s := thua_so.get(d[0])):
                d = (d[0], d[1], s['xa3'], s['to3'])
            theo.setdefault((tdp, ma_phien), {}).setdefault(sheet or '', []).append(d)
        out = []
        for (tdp, _), theo_sheet in theo.items():
            thua = {}
            self.TD.classification_row_counts(theo_sheet, thua)
            out.append((tdp, thua))
        return out

    def dossier_review(self):
        """Thửa trên hồ sơ đã thu như NguonMay.dossier_review: dòng bảng ra_soat.xlsx của mọi phiên OCR (theo tên phiên rồi thứ tự dòng)
        gộp bằng bao_cao_ngay.gop_ho_so."""
        cot = self.BCN.COLUMN_DOSSIER[2:]
        ds = sorted(self.gd.execute(select(M.OcrSession).where(M.OcrSession.dia_ban_id == self.db.id)).scalars().all(),
                    key=lambda po: po.ma.casefold())
        dong = {}
        if ds:
            for pid, ma, tt, *gt in self.gd.execute(
                    select(M.ReviewRow.phien_ocr_id, M.ReviewRow.ma_ho_so, M.ReviewRow.trang_thai,
                           *(M.ReviewRow.gia_tri[c].astext for c in cot))
                    .where(M.ReviewRow.phien_ocr_id.in_([po.id for po in ds]), M.ReviewRow.bang == TDR.REVIEW_TABLE_NAME)
                    .order_by(M.ReviewRow.id)):
                dong.setdefault(pid, []).append({'ma': ma, 'tt': tt, **dict(zip(cot, gt))})
        return self.BCN.merge_dossiers((po.ma, self.TD._session_unit(po.ma, po.tong_ket or {}, po.manifest or {}), d)
                                  for po in ds for d in dong.get(po.id, ()))

    def handover_count(self):
        """Khóa mã hồ sơ có trong sổ bàn giao của địa bàn; sổ chưa có dòng nào → None (H, I không tự đếm)."""
        ds = SS.read_ledger(self.gd, self.db.id)
        return set(self.ban_giao.latest_by_record([SS.ledger_row(b) for b in ds])) if ds else None

    # ---- file báo cáo trong cây tệp của địa bàn
    def _read_file(self, duong):
        """Nội dung một file của cây tệp; không có → None. Tệp có trong CSDL mà không còn trong kho → ValueError."""
        if duong not in self._cache:
            dong = TDB.one_file(self.gd, self.db.id, duong)
            if dong is None:
                return None
            try:
                self._cache[duong] = Path(self.kho.open_file(dong[1])).read_bytes()
            except (NoFile, AttributeError) as e:    # AttributeError: máy chủ chưa đặt kho tệp (kho None)
                raise ValueError('tệp không còn trong kho tệp của máy chủ') from e
        return self._cache[duong]

    def _write_file(self, duong, nd):
        sha256 = hashlib.sha256(nd).hexdigest()
        self.kho.receive_file(sha256, [nd])
        TDB.write(self.gd, self.db.id, [(duong, sha256, len(nd))], self.nguoi_id)
        self._cache[duong] = nd

    def has_report(self):
        return TDB.one_file(self.gd, self.db.id, self.duong) is not None

    def modified_at(self):
        """Lúc file báo cáo đổi lần cuối (giờ Việt Nam, không múi); chưa có file → None."""
        return TDR._as_vietnam_time(self.gd.execute(select(M.LocalityFile.sua_luc).where(M.LocalityFile.dia_ban_id == self.db.id,
                                                                         M.LocalityFile.duong == self.duong)).scalar())

    def read_report(self):
        return self._read_file(self.duong)

    @property
    def file(self):
        """File báo cáo dạng mở được bằng openpyxl (bao_cao_ngay.chay đọc tên sheet qua `ng.tep`)."""
        return io.BytesIO(self.read_report())

    def create_report(self, thon):
        wb = self.BCN.create_template(self.name(), thon, self.commune_level_name())
        self.BCN.use_locality_sheet(wb, thon, self.sheet_village(), self.old_village(), self.convert_sheet())
        self.save(wb)
        return thon

    def edit(self, ham):
        wb = self.BCN._open_report(io.BytesIO(self.read_report()))
        ham(wb)
        self.save(wb)

    def save(self, wb):
        buf = io.BytesIO()
        wb.save(buf)
        self._write_file(self.duong, buf.getvalue())
        return buf.getvalue()

    def write_summary(self, tom_tat):
        tom_tat = {**tom_tat, 'luc': TDR._now_vietnam().isoformat(timespec='seconds'), 'may': SERVER_MACHINE_NAME}
        self._write_file(self.duong_tom_tat, json.dumps(tom_tat, ensure_ascii=False, indent=1).encode('utf-8'))

    def read_summary(self):
        """Tóm tắt lần cập nhật gần nhất; None khi chưa có hoặc là của mẫu cũ; có mà không đọc được → ValueError (như NguonMay)."""
        nd = self._read_file(self.duong_tom_tat)
        if nd is None:
            return None
        try:
            tt = json.loads(nd.decode('utf-8'))
        except ValueError as e:
            raise ValueError(f'không đọc được {self.BCN.SUMMARY_NAME}') from e
        return tt if isinstance(tt, dict) and tt.get('phien_ban') == self.BCN.VERSION else None


# ------------------------------------------------------------------------------------------------------------ dùng chung của tuyến
def _require_source(request, session, user, id_, permission):
    locality = session.get(M.Locality, id_)
    if locality is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, permission)
    return DatabaseSource(session, locality, request.app.state.file_store, user.user.id)


def _can_edit(session, user, id_):
    try:
        check_permission(session, user, id_, 'sua')
        return True
    except ApiError:
        return False


def _require_store(source):
    if source.kho is None:
        raise ApiError(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp nên chưa lưu được file báo cáo — báo quản trị viên.')


def _lock_report(session, id_):
    """Mọi lệnh ghi file báo cáo của một địa bàn đi lần lượt tới hết giao dịch (đọc – sửa – ghi cả file: hai người lưu hai thôn cùng
    lúc không đè mất số của nhau)."""
    session.execute(text('SELECT pg_advisory_xact_lock(:a, :b)'), {'a': REPORT_LOCK_KEY % 2_000_000_000, 'b': int(id_) % 2_000_000_000})


def _read_error_text(error):
    """Câu của script cho một lỗi đọc / sửa file, bỏ phần chỉ cách xử lý trên máy (sau dấu " — ": đóng Excel, xóa file…).

    Chỉ hiện cho người đã đăng nhập có quyền xem địa bàn, không kèm stack/đường dẫn máy chủ
    (CodeQL information-exposure-through-exception: false positive, câu đã cắt ở trên)."""
    if isinstance(error, zipfile.BadZipFile):
        return 'file không phải Excel (.xlsx) hoặc bị hỏng'
    return str(error).split(' — ')[0] if isinstance(error, ValueError) else 'không đọc được file'


def _corrupt_file_message(error):
    return f'Không đọc được file báo cáo trên máy chủ ({_read_error_text(error)}) — báo quản trị viên.'


# ------------------------------------------------------------------------------------------------------------ bản Google Sheet
def _has_drive(app):
    """Máy chủ có nối Drive (token tài khoản kho) và kho tệp không — có thì có bản Google Sheet."""
    return getattr(app.state, 'drive_store', None) is not None and app.state.file_store is not None


def _schedule_sheet_sync(background, request, id_, session=None):
    """File báo cáo vừa đổi: đưa bản mới lên Google Sheet sau khi trả lời (dong_bo_nen, BackgroundTasks). TRUNG_TAM_NEN_HANG_VIEC=1
    (viec.nen_qua_hang): một việc trong hàng việc, xếp trong giao dịch `phien` của yêu cầu (hen_dong_bo)."""
    if not _has_drive(request.app):
        return
    if session is not None and viec.background_via_queue():
        _lock_report(session, id_)                       # (đã giữ thì giữ thêm một tầng) — máy làm việc xong lượt cũ chờ giao dịch này (lam_dong_bo)
        hen_dong_bo(session, id_)
    else:
        background.add_task(dong_bo_nen, request.app, id_)


def hen_dong_bo(session, id_):
    """Xếp việc SHEET_JOB_KIND của địa bàn (khoa_trung sheet_bcn:<id>): đã có việc mở thì thôi — việc đang chờ đưa bản mới nhất lúc
    được nhận; việc đang làm thấy file đổi lúc xong thì tự xếp thêm một lượt (lam_dong_bo)."""
    try:
        viec.create(session, None, id_, SHEET_JOB_KIND, key_central=f'{SHEET_JOB_KIND}:{id_}')
    except ApiError as e:
        if e.code != ALREADY_EXISTS:
            raise


def _report_sha(session, id_):
    dong = TDB.one_file(session, id_, f'{REPORT_DIR}/{_core_modules()[0].DAILY_REPORT_FILE}')
    return dong[1] if dong is not None else None


def _worker_drive():
    """drive_store của máy làm việc (như app.state.drive_store của API): token Drive của cấu hình máy chủ; chưa đặt → None."""
    from trung_tam import kho_drive
    from trung_tam.cau_hinh import Config
    token = Config.from_env().drive_token
    return kho_drive.create_drive(token) if token else None


def lam_dong_bo(nha_may, kho, viec_id, lan_nhan):
    """Làm việc SHEET_JOB_KIND đã nhận (máy làm việc của máy chủ, làn ngắn): dong_bo_nen như BackgroundTasks cũ (lỗi Drive chỉ ghi log —
    lượt sau hay nút Mở trên Google Sheets đưa lại), rồi XÓA việc khỏi bảng; file đổi trong lúc đưa → xếp lượt mới. Giao dịch cuối lấy
    khóa file của địa bàn (_lock_report) TRƯỚC khi xóa việc và đọc lại sha256: yêu cầu đang ghi file (giữ _lock_report, đã thấy việc này còn mở nên
    không xếp) commit xong thì mới đọc — không bỏ sót bản của nó. Hỏng bất ngờ → báo lỗi, còn lượt thì về hàng. → 'xong' | 'loi'."""
    from types import SimpleNamespace
    try:
        with nha_may() as p:
            v = p.get(M.Job, viec_id)
            id_ = v.dia_ban_id if v is not None else None
            sha = _report_sha(p, id_) if id_ is not None else None
        app = SimpleNamespace(state=SimpleNamespace(engine=nha_may.kw['bind'], session_factory=nha_may, file_store=kho,
                                                    drive_store=_worker_drive()))
        if id_ is not None and _has_drive(app):
            dong_bo_nen(app, id_)
    except Exception:                           # noqa: BLE001 — lỗi không lường (CSDL, cấu hình…): việc không được treo ở "đang làm"
        LOG.exception('lỗi khi đưa Báo cáo ngày lên Google Sheet, việc %s', viec_id)
        with nha_may.begin() as p:
            viec.report_error(p, None, viec_id, lan_nhan, 'Máy chủ gặp lỗi khi đưa Báo cáo ngày lên Google Sheet — báo quản trị viên.',
                         retry=True)
        return 'loi'
    with nha_may.begin() as p:
        if id_ is not None:
            _lock_report(p, id_)
        p.delete(viec.done(p, None, viec_id, lan_nhan))
        p.flush()
        if id_ is not None and _has_drive(app) and _report_sha(p, id_) != sha:
            hen_dong_bo(p, id_)
    return 'xong'


def dong_bo_nen(app, id_):
    """Việc nền sau một lần file báo cáo đổi: đưa bản mới lên Google Sheet của địa bàn. Phiên CSDL riêng (phiên của yêu cầu đã đóng);
    lỗi chỉ ghi log — lượt sau (hay nút Mở trên Google Sheets) đưa lại."""
    try:
        with app.state.session_factory() as session:
            db = session.get(M.Locality, id_)
            dong = TDB.one_file(session, id_, f'{REPORT_DIR}/{_core_modules()[0].DAILY_REPORT_FILE}')
            ten = db.ten_xa if db else ''

        def sha256():                           # đọc lại khi tới lượt: hai lần sửa gần nhau thì lượt sau không đưa bản cũ
            with app.state.session_factory() as session:
                return (TDB.one_file(session, id_, f'{REPORT_DIR}/{_core_modules()[0].DAILY_REPORT_FILE}') or dong)[1]
        if dong is not None:
            BCD.sync(app.state.engine, app.state.drive_store(), app.state.file_store, id_, ten, sha256)
    except Exception:                           # Drive chậm / hết hạn mức / token hết hiệu lực: không làm hỏng gì, chỉ ghi log
        LOG.warning('Không đưa được file Báo cáo ngày của địa bàn %s lên Google Sheet', id_, exc_info=True)


def _drive_call(func):
    """Gọi Drive; lỗi → câu cho người dùng (token tài khoản kho hết hiệu lực: 503; Drive không trả lời / lỗi khác: 502)."""
    from kho.loi import StoreNotSignedIn
    try:
        return func()
    except ApiError:
        raise
    except StoreNotSignedIn:
        raise ApiError(503, 'drive_het_dang_nhap', 'Máy chủ hết quyền vào Google Drive (token tài khoản kho hết hiệu lực) — báo quản '
                                                 'trị viên.') from None
    except Exception:
        LOG.warning('Lỗi Drive ở bản Google Sheet của Báo cáo ngày', exc_info=True)
        raise ApiError(502, 'loi_drive', 'Google Drive chưa trả lời — thử lại sau ít phút.') from None


def _synced_sheet(request, source):
    """(DriveRest, id Sheet) của địa bàn, Sheet đã mang đúng bản file đang có. Chưa nối Drive → 503; chưa có file → 404."""
    if not _has_drive(request.app):
        raise ApiError(503, 'chua_co_drive', 'Máy chủ chưa nối Google Drive nên chưa có bản Google Sheet — báo quản trị viên.')
    dong = TDB.one_file(source.gd, source.db.id, source.duong)
    if dong is None:
        raise ApiError(404, 'chua_co_file', NO_FILE_MESSAGE)
    dr = request.app.state.drive_store()
    return dr, BCD.sync(request.app.state.engine, dr, source.kho, source.db.id, source.db.ten_xa,
                           lambda: (TDB.one_file(source.gd, source.db.id, source.duong) or dong)[1])


# ------------------------------------------------------------------------------------------------------------ đọc
@router.get('/trang-thai')
def trang_thai(id_: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Mở tab: như GET /api/bao-cao-ngay/trang-thai của 8501, thêm `duoc_sua` (tài khoản có quyền sửa địa bàn — trang khóa các nút ghi
    khi không). Không ghi gì: file chưa có thì trang gọi POST tao-file."""
    source = _require_source(request, session, user, id_, 'xem')
    out = {'dia_ban': source.db.ma, 'thon': [], 'loi_thon': '', 'co_file': source.has_report(), 'tep': source.cfg.DAILY_REPORT_FILE,
           'ten_file': source.cfg.DAILY_REPORT_FILE, 'sua_luc': '', 'tom_tat': None, 'loi_tom_tat': '',
           'chu_thon': source.BCN.village_owner(source.commune_level_name()) or 'Thôn / TDP', 'duoc_sua': _can_edit(session, user, id_),
           'google_sheet': _has_drive(request.app)}
    try:
        out['thon'] = source.list_village()
    except READ_ERRORS as e:
        out['loi_thon'] = _corrupt_file_message(e)
    if out['co_file']:
        out['sua_luc'] = source.modified_at().strftime('%d/%m/%Y %H:%M')
    try:
        tt = source.read_summary()
    except READ_ERRORS:
        out['loi_tom_tat'] = ('Không đọc được thông tin lần cập nhật gần nhất — bấm **▶ Cập nhật hôm nay** để ghi lại.')
        tt = None
    if tt:
        out['tom_tat'] = _core_modules()[3].daily_report_summary(tt)
    return out


@router.get('/bao-cao')
def bao_cao(id_: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Nội dung file báo cáo cho trang — khuôn của core/tien_do_hien.daily_report như GET /api/bao-cao-ngay/bao-cao của 8501."""
    source = _require_source(request, session, user, id_, 'xem')
    if not source.has_report():
        raise ApiError(404, 'chua_co_file', NO_FILE_MESSAGE)
    try:
        nd = source.BCN.read_content(source.read_report())
    except READ_ERRORS as e:
        raise ApiError(422, CORRUPT_FILE_CODE, _corrupt_file_message(e)) from None
    return _core_modules()[3].daily_report(nd)


@router.get('/tai-file')
def tai_file(id_: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """⬇ Tải file báo cáo: tên cố định BAO_CAO_CONG_VIEC.xlsx."""
    source = _require_source(request, session, user, id_, 'xem')
    if not source.has_report():
        raise ApiError(404, 'chua_co_file', NO_FILE_MESSAGE)
    try:
        nd = source.read_report()
    except ValueError:
        raise ApiError(404, 'chua_co_tep', 'File báo cáo không còn trong kho tệp của máy chủ — báo quản trị viên.') from None
    nhat_ky.write(session, user, 'tai_ve', 'bao_cao_ngay', id_, after={'tep': source.cfg.DAILY_REPORT_FILE}, locality_id=id_)
    return Response(nd, media_type=MIME_XLSX, headers={'Content-Disposition': file_name_prefix(source.cfg.DAILY_REPORT_FILE),
                                                        'Cache-Control': 'private, no-store',  # #1034: dữ liệu báo cáo không đệm
                                                        'X-Content-Type-Options': 'nosniff'})  # #1033


# ------------------------------------------------------------------------------------------------------------ ghi
@router.post('/tao-file')
def tao_file(id_: int, request: Request, background: BackgroundTasks, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Có thôn mà chưa có file → dựng file theo mẫu (trang tự gọi khi mở tab). Hai người cùng mở: bên sau thấy file đã có → 409 da_co
    (trang coi như xong). Chưa có thôn → 422. Người chỉ có quyền xem → 403 kèm câu nói ai tạo được."""
    source = _require_source(request, session, user, id_, 'xem')
    if not _can_edit(session, user, id_):
        raise ApiError(403, INSUFFICIENT_PERMISSION, NOT_CREATED_MESSAGE)
    _require_store(source)
    _lock_report(session, id_)
    if source.has_report():
        raise ApiError(409, ALREADY_EXISTS, 'File báo cáo đã có.')
    thon = source.list_village()
    if not thon:
        raise ApiError(422, 'chua_co_thon', f'Chưa có {_village_word(source)} nào — {source.cfg.declared_locality_sentence("thon", source.commune_level_name())} rồi mở lại trang.')
    source.create_report(thon)
    nhat_ky.write(session, user, 'them', 'bao_cao_ngay', id_, after={'thon': thon}, locality_id=id_)
    _schedule_sheet_sync(background, request, id_, session)
    return {'thon': thon, 'cau': f'Đã tạo file báo cáo theo mẫu BÁO CÁO CÔNG VIỆC: {len(thon)} {_village_word(source)} ({", ".join(thon)}). Bấm '
                                  '**▶ Cập nhật hôm nay** để ghi số liệu.'}


def _village_word(source):
    """Chữ thôn của câu Báo cáo ngày theo cấp như cột "Tên thôn" của file (bao_cao_ngay.chu_thon): xã → thôn, phường → TDP, chưa biết →
    thôn / TDP (28/11/2026)."""
    return {'Xã': 'thôn', 'Phường': 'TDP'}.get(source.commune_level_name(), 'thôn / TDP')


def _edit_report_file(request, session, user, id_, edit):
    """Đọc – sửa – ghi file báo cáo dưới khóa của địa bàn. Chưa có file → 404; file hỏng / thôn không có trong file → 422."""
    source = _require_source(request, session, user, id_, 'sua')
    _require_store(source)
    _lock_report(session, id_)
    if not source.has_report():
        raise ApiError(404, 'chua_co_file', NO_FILE_MESSAGE)
    try:
        source.edit(lambda wb: edit(source, wb))
    except READ_ERRORS as e:
        raise ApiError(422, CORRUPT_FILE_CODE if isinstance(e, zipfile.BadZipFile) else INVALID_DATA, f'Không lưu được: {_read_error_text(e)}') from None


@router.put('/nhap-tay')
def nhap_tay(id_: int, payload: NhapTay, request: Request, background: BackgroundTasks, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Lưu số nhập tay của một thôn — như PUT /api/bao-cao-ngay/nhap-tay của 8501; dòng có số bàn giao đổi ghi Ngày thực hiện = hôm
    nay (giờ Việt Nam). Mã loại đất lạ → 422."""
    BCN = _core_modules()[1]
    la = sorted(set(payload.ban_giao) - {ma for ma, _ in BCN.LAND_KIND})
    if la:
        raise ApiError(422, INVALID_DATA, f'Loại đất không có trong mẫu: {", ".join(la)}', truong='ban_giao')
    ban_giao = {ma: (b.giao_gcn, b.giao_don) for ma, b in payload.ban_giao.items()}
    _edit_report_file(request, session, user, id_, lambda source, wb: source.BCN.write_manual_entry(wb, payload.thon, (payload.phan_khai_2026, payload.phan_khai_2027),
                                                                         ban_giao, TDR._now_vietnam().date()))
    nhat_ky.write(session, user, 'sua', 'bao_cao_ngay', id_, after=payload.model_dump(), locality_id=id_)
    _schedule_sheet_sync(background, request, id_, session)
    return {'cau': f'Đã lưu số nhập tay của {payload.thon}.'}


@router.put('/ky-theo-doi')
def ky_theo_doi(id_: int, payload: Ky, request: Request, background: BackgroundTasks, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Lưu dòng "Kỳ theo dõi: …" (ô A2 của sheet TỔNG HỢP)."""
    _edit_report_file(request, session, user, id_, lambda ng, wb: ng.BCN.write_sign(wb, payload.ky))
    nhat_ky.write(session, user, 'sua', 'bao_cao_ngay', id_, after={'ky': payload.ky}, locality_id=id_)
    _schedule_sheet_sync(background, request, id_, session)
    return {'cau': 'Đã lưu kỳ theo dõi.'}


@router.post('/cap-nhat')
def cap_nhat(id_: int, request: Request, background: BackgroundTasks, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """▶ Cập nhật hôm nay: bao_cao_ngay.chay với nguồn CSDL — tạo file nếu chưa có, đếm số lũy kế của từng thôn, điền, ghi file + tóm
    tắt. Chạy ngay trong yêu cầu (không tính thử công thức bằng LibreOffice). Không cập nhật được (chưa có thôn, chưa thôn nào có thửa
    Bước 1 hay hồ sơ) → 422 kèm câu của script."""
    source = _require_source(request, session, user, id_, 'sua')
    _require_store(source)
    _lock_report(session, id_)
    dong = []
    try:
        ma, kq = source.BCN.run(source, date=TDR._now_vietnam().date(), recalculate=False, email=user.user.email, print_out=dong.append)
    except READ_ERRORS as e:
        raise ApiError(422, CORRUPT_FILE_CODE, _corrupt_file_message(e)) from None
    if kq is None:
        cau = next((d for d in dong if d.startswith(source.BCN.ERR)), '').removeprefix(source.BCN.ERR).strip()
        cau = (cau or 'Không cập nhật được báo cáo').removesuffix(' rồi chạy lại').replace(' trong thon.json', '')   # câu viết cho dòng lệnh
        raise ApiError(422, 'khong_cap_nhat_duoc', cau + '.')
    nhat_ky.write(session, user, 'sua', 'bao_cao_ngay', id_, after={'cap_nhat': kq['ngay'], 'thon': sorted(kq['tdp'])}, locality_id=id_)
    _schedule_sheet_sync(background, request, id_, session)
    return {'cau': f'Đã cập nhật báo cáo: {len(kq["tdp"])} {_village_word(source)} có số liệu.', 'ma': ma, 'so_thon': len(kq['tdp']),
            'bo_qua': kq['bo_qua'], 'canh_bao': kq['canh_bao']}


# ------------------------------------------------------------------------------------------------------------ Google Sheet, chia sẻ
@router.post('/google-sheet')
def google_sheet(id_: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Mở trên Google Sheets: Sheet cố định của địa bàn mang bản file mới nhất (đưa lên ngay nếu cần), Gmail người bấm được quyền xem
    (người có quyền xem địa bàn đã đọc / tải được file này trên trang) → {url}."""
    source = _require_source(request, session, user, id_, 'xem')

    def lam():
        dr, id_sheet = _synced_sheet(request, source)
        return id_sheet, BCD.add_viewer(request.app.state.engine, dr, id_sheet, user.user.email, send_mail=False)
    id_sheet, moi = _drive_call(lam)
    if moi:
        nhat_ky.write(session, user, 'them', 'bao_cao_ngay_chia_se', id_, after={'email': user.user.email, 'tu_mo': True}, locality_id=id_)
    return {'url': BCD.url(id_sheet)}


@router.get('/chia-se')
def chia_se(id_: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Những Gmail xem được Google Sheet của địa bàn (chủ — tài khoản kho — đứng đầu) + link."""
    source = _require_source(request, session, user, id_, 'sua')

    def lam():
        dr, id_sheet = _synced_sheet(request, source)
        return id_sheet, BCD.viewer(dr, id_sheet)
    id_sheet, nguoi = _drive_call(lam)
    return {'url': BCD.url(id_sheet), 'nguoi': nguoi}


@router.post('/chia-se')
def them_chia_se(id_: int, payload: ChiaSe, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Cho một Gmail quyền XEM Google Sheet (Google gửi thư báo kèm link). Đã có quyền → không đổi gì."""
    source = _require_source(request, session, user, id_, 'sua')
    email = payload.email.strip().lower()
    if not BCD.EMAIL.match(email):
        raise ApiError(422, INVALID_DATA, 'Địa chỉ Gmail không hợp lệ.', truong='email')

    def lam():
        dr, id_sheet = _synced_sheet(request, source)
        return BCD.add_viewer(request.app.state.engine, dr, id_sheet, email, send_mail=True)
    if not _drive_call(lam):
        return {'cau': f'{email} đã xem được Google Sheet này.'}
    nhat_ky.write(session, user, 'them', 'bao_cao_ngay_chia_se', id_, after={'email': email}, locality_id=id_)
    return {'cau': f'Đã chia sẻ Google Sheet cho {email} (quyền xem) — Google gửi thư kèm link tới địa chỉ này.'}


@router.delete('/chia-se')
def bo_chia_se(id_: int, email: str, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Bỏ quyền xem Google Sheet của một Gmail. Không có trong danh sách (hay là chủ Sheet) → 404."""
    source = _require_source(request, session, user, id_, 'sua')
    email = email.strip().lower()

    def lam():
        dr, id_sheet = _synced_sheet(request, source)
        return BCD.remove_viewer(request.app.state.engine, dr, id_sheet, email)
    if not _drive_call(lam):
        raise ApiError(404, NOT_FOUND, f'{email} không có trong danh sách chia sẻ.')
    nhat_ky.write(session, user, 'xoa', 'bao_cao_ngay_chia_se', id_, before={'email': email}, locality_id=id_)
    return {'cau': f'Đã bỏ quyền xem của {email}.'}
