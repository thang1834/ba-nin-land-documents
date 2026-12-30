"""Bảng nền của máy chủ trung tâm (GĐ1). Bảng nghiệp vụ (rà soát, bản đồ, đơn, tiếp nhận…) thêm ở giai đoạn dùng tới, mỗi lần một
bản migration Alembic (trung_tam/migrations/versions/).

Quy ước:
- Khóa chính `id` BIGINT tự tăng; thời điểm luôn `timestamptz` (giờ máy chủ CSDL, `now()`).
- Bảng người dùng sửa được mang `phien_ban` (mixin CoPhienBan): mỗi lần sửa tăng 1, lệnh sửa phải gửi phiên bản đã đọc — lệch thì 409
  `du_lieu_doi` (trung_tam/dong_bo.py, PR 3). Hai người không đè mất sửa của nhau.
- Tên ràng buộc theo NAMING (Alembic sinh migration ổn định, downgrade xóa đúng tên).
- Không xóa cứng dữ liệu nghiệp vụ: khóa / thu hồi bằng cột thời điểm (thu_hoi_luc…), nhật ký giữ trước / sau."""

from datetime import date, datetime

from sqlalchemy import (BigInteger, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, LargeBinary, MetaData, String, Text,
                        UniqueConstraint, func, text)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

NAMING = {
    'ix': 'ix_%(table_name)s_%(column_0_N_name)s',
    'uq': 'uq_%(table_name)s_%(column_0_N_name)s',
    'ck': 'ck_%(table_name)s_%(constraint_name)s',
    'fk': 'fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s',
    'pk': 'pk_%(table_name)s',
}

USER_ROLE = ('admin', 'nhan_vien')          # admin: quản người, địa bàn, thiết bị; nhân viên: làm việc theo quyền địa bàn
LOCALITY_ROLE = ('sua', 'xem')                # quyền của một người trên một địa bàn
DEVICE_KIND = ('windows', 'mac', 'android', 'ios', 'khac', 'tho', 'web')     # tho: máy thợ nhận việc nặng (khóa thợ — trung_tam/may_tho.py);
# web: trình duyệt của bản web (/lam-viec/ — hạn phiên Config.web_session_hours, tính từ lần dùng cuối, trần xac_thuc.WEB_SESSION_CAP)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


def _timestamp_column():
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def _in_constraint(column, values):
    listed = ', '.join(f"'{value}'" for value in values)
    return CheckConstraint(f'{column} IN ({listed})', name=f'{column}_hop_le')


def same_old_hamlet_order(a, b):
    """Hai dict giống nhau KỂ CẢ thứ tự khóa (dict == dict bỏ qua thứ tự) — thứ tự thôn cũ của một thôn là dữ liệu."""
    a, b = a or {}, b or {}
    return a == b and list(a) == list(b)


class OldHamletOrderType(TypeDecorator):
    """Cột `thon.old_village`: trong Python vẫn là dict {thôn cũ: [tờ]} theo đúng thứ tự khai ở thon.json; dưới CSDL là JSONB dạng DANH SÁCH
    [{"ten": thôn cũ, "to": [tờ]}] — JSONB dạng object tự xếp lại khóa (theo độ dài rồi theo byte) nên không giữ được thứ tự (17/11/2026).
    Gán dict khác thứ tự cũng là đổi (compare_values) để ORM ghi lại."""
    impl = JSONB
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else [{'ten': name, 'to': list(sheets or [])} for name, sheets in value.items()]

    def process_result_value(self, value, dialect):
        if isinstance(value, dict):          # CSDL chưa `alembic upgrade head` (còn dạng object): vẫn đọc được, thứ tự theo JSONB
            return value
        return {entry['ten']: entry['to'] for entry in value or []}

    def compare_values(self, x, y):
        return same_old_hamlet_order(x, y)


class Versioned:
    phien_ban: Mapped[int] = mapped_column(Integer, nullable=False, server_default='1')
    tao_luc: Mapped[datetime] = _timestamp_column()
    sua_luc: Mapped[datetime] = _timestamp_column()


class User(Versioned, Base):
    """Người được dùng hệ thống — chỉ admin thêm (không tự đăng ký); đăng nhập bằng Gmail đúng `email` (PR 2)."""
    __tablename__ = 'nguoi_dung'
    __table_args__ = (_in_constraint('vai', USER_ROLE), CheckConstraint('email = lower(email)', name='email_chu_thuong'))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    ho_ten: Mapped[str] = mapped_column(String(200), nullable=False, server_default='')
    vai: Mapped[str] = mapped_column(String(20), nullable=False, server_default='nhan_vien')
    khoa: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default='false')     # khóa thì mọi phiên bị từ chối


class Locality(Versioned, Base):
    """Một xã / phường — `ma` như đường dẫn data/ (`bac_ninh/cam_ly`). `cat_luc` (18/11/2026): lúc quản trị viên bấm Cất ở mục Xã / phường
    của trang Quản trị trên bản web — như dời thư mục sang data/_cu_/ trên máy: địa bàn không còn trong các danh sách / ô Địa bàn, dữ
    liệu giữ nguyên; tạo lại xã cùng mã thì đưa lại (routers/quan_tri_dia_ban.py)."""
    __tablename__ = 'dia_ban'
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ma: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    ten_tinh: Mapped[str] = mapped_column(String(200), nullable=False)
    ten_xa: Mapped[str] = mapped_column(String(200), nullable=False)
    ma_xa: Mapped[str | None] = mapped_column(String(10))                  # mã ĐVHC cấp xã (dia_ban.json "ma_xa")
    cau_hinh: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')    # nguyên nội dung dia_ban.json (quy đổi tờ, địa chỉ 2 cấp…)
    cau_hinh_vbdlis: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')    # cấu hình VBDLIS theo địa bàn (GĐ C, 07/12/2026 — trung_tam/vbdlis_cau_hinh.py; không nằm trong dia_ban.json)
    cat_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Province(Base):
    """Bản ghi riêng của một tỉnh / thành phố (như data/<mã>/tinh.json trên máy — ui/core/quan_tri_dia_ban.py): tên có dấu + chữ cấp
    (Tỉnh / Thành phố). Cần cho tỉnh thêm trước khi có xã nào và cho cấp của tỉnh khi chưa xã nào khai Địa chỉ 2 cấp; tên tỉnh của từng
    xã vẫn ở Locality.ten_tinh. `ma` = phần trước dấu / của Locality.ma. Mục Tỉnh / thành phố của trang Quản trị trên bản web."""
    __tablename__ = 'tinh'
    ma: Mapped[str] = mapped_column(String(60), primary_key=True)
    ten: Mapped[str] = mapped_column(String(200), nullable=False)
    cap: Mapped[str] = mapped_column(String(20), nullable=False, server_default='')
    sua_luc: Mapped[datetime] = _timestamp_column()


class Hamlet(Versioned, Base):
    """Thôn / TDP của một địa bàn (thon.json): tờ bản đồ của thôn, thôn cũ gộp vào và tờ của nó."""
    __tablename__ = 'thon'
    __table_args__ = (UniqueConstraint('dia_ban_id', 'ten'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    ten: Mapped[str] = mapped_column(String(200), nullable=False)
    thu_tu: Mapped[int] = mapped_column(Integer, nullable=False, server_default='0')
    to_ban_do: Mapped[list] = mapped_column(JSONB, nullable=False, server_default='[]')    # ["12", "13", …]
    thon_cu: Mapped[dict] = mapped_column(OldHamletOrderType, nullable=False, server_default='[]')    # {thôn cũ: [tờ]}, giữ thứ tự khai


class LocalityPermission(Base):
    """Người A làm được gì ở địa bàn B. Admin không cần dòng ở đây (được mọi địa bàn)."""
    __tablename__ = 'quyen_dia_ban'
    __table_args__ = (UniqueConstraint('nguoi_dung_id', 'dia_ban_id'), _in_constraint('vai', LOCALITY_ROLE))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    nguoi_dung_id: Mapped[int] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='CASCADE'), nullable=False)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False, index=True)
    vai: Mapped[str] = mapped_column(String(10), nullable=False)
    tao_luc: Mapped[datetime] = _timestamp_column()


class Device(Base):
    """Một máy tính / điện thoại đã đăng nhập. Thu hồi (thu_hoi_luc) → mọi phiên của nó hết hiệu lực ngay."""
    __tablename__ = 'thiet_bi'
    __table_args__ = (_in_constraint('loai', DEVICE_KIND),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    nguoi_dung_id: Mapped[int] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='CASCADE'), nullable=False, index=True)
    ten: Mapped[str] = mapped_column(String(200), nullable=False)
    loai: Mapped[str] = mapped_column(String(20), nullable=False)
    ban_app: Mapped[int | None] = mapped_column(Integer)                   # mã số bản app lần dùng cuối (X-BaNin-Ban)
    tao_luc: Mapped[datetime] = _timestamp_column()
    dung_cuoi_luc: Mapped[datetime] = _timestamp_column()
    thu_hoi_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    thong_tin: Mapped[dict | None] = mapped_column(JSONB)                   # máy thợ tự báo: loại việc nhận, thư mục đổi tên… (may_tho.py)


class LoginSession(Base):
    """Phiên của app: chỉ lưu sha256 của chuỗi phiên (app giữ chuỗi gốc) — lộ CSDL không lộ phiên dùng được."""
    __tablename__ = 'phien_dang_nhap'
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    thiet_bi_id: Mapped[int] = mapped_column(ForeignKey('thiet_bi.id', ondelete='CASCADE'), nullable=False, index=True)
    bam: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    tao_luc: Mapped[datetime] = _timestamp_column()
    het_han_luc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ket_thuc_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))     # đăng xuất
    # phiên web đổi chuỗi định kỳ (xac_thuc.CHU_KY_XOAY): băm chuỗi trước lần đổi cuối — còn dùng được GIU_CHUOI_CU sau xoay_luc
    bam_cu: Mapped[str | None] = mapped_column(String(64), index=True)
    xoay_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # phiên tạo từ mã ghép cho điện thoại (BM-5): chỉ gọi được xac_thuc.TUYEN_CUA_DIEN_THOAI, hạn xac_thuc.HAN_PHIEN_DIEN_THOAI tính từ lần dùng cuối
    chi_dien_thoai: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default='false')
    # phiên tạo từ mã cài máy thợ (ma_ghep.muc_dich 'cai_may_tho'): chỉ gọi được xac_thuc.TUYEN_CUA_CAI_MAY_THO, hạn HAN_PHIEN_CAI_MAY_THO
    chi_cai_may_tho: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default='false')


class AuditLog(Base):
    """Nhật ký kiểm toán: mỗi lần ghi một dòng, cùng giao dịch với thay đổi — ai, thiết bị nào, lúc nào, trước / sau. Chỉ thêm: trigger
    chặn sửa / xóa; không khóa ngoại để xóa người / thiết bị / địa bàn không mất tên. `email`, `nguon`, `luot`, `ma` trigger tự điền."""
    __tablename__ = 'nhat_ky'
    __table_args__ = (Index(None, 'dia_ban_id', 'luc'), Index(None, 'nguoi_dung_id', 'luc'), Index(None, 'luot'), Index(None, 'dia_ban_id', 'ma'),
                      Index(None, 'doi_tuong', 'doi_tuong_id'))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    luc: Mapped[datetime] = _timestamp_column()
    nguoi_dung_id: Mapped[int | None] = mapped_column(BigInteger)
    thiet_bi_id: Mapped[int | None] = mapped_column(BigInteger)
    dia_ban_id: Mapped[int | None] = mapped_column(BigInteger)
    hanh_dong: Mapped[str] = mapped_column(String(40), nullable=False)               # them / sua / xoa / dang_nhap / revoke…
    doi_tuong: Mapped[str] = mapped_column(String(60), nullable=False)               # tên bảng / loại bản ghi
    doi_tuong_id: Mapped[str | None] = mapped_column(String(120))
    truoc: Mapped[dict | None] = mapped_column(JSONB)
    sau: Mapped[dict | None] = mapped_column(JSONB)
    email: Mapped[str | None] = mapped_column(String(320))                           # Gmail lúc ghi
    nguon: Mapped[str | None] = mapped_column(String(20))                            # trung_tam/lich_su.NGUON
    luot: Mapped[str | None] = mapped_column(String(60))                             # chung cho mọi dòng một lần ghi (nối với lich_su)
    ma: Mapped[str | None] = mapped_column(String(300))                              # mã hồ sơ / đơn / dòng / tờ-thửa để tra


class History(Base):
    """Lịch sử từng ô: mỗi lần một dòng của ra_soat_dong / theo_doi_thua / quy_chu_sua / don_dkdd được thêm, sửa, xóa — TRIGGER của CSDL
    ghi (migration c4f8a1e6d2b7, d7b3e9f2a5c8), mã không thêm tay. Chỉ thêm như nhat_ky. `truoc` / `sau`: {ô: giá trị} phẳng (ô của gia_tri, may, form và
    các cột đơn); sửa: chỉ ô đổi, ô trống thì vắng khóa; thêm: chỉ `sau`; xóa: chỉ `truoc`.
    - `nhom`: bảng rà soát / tab của sổ; `ma`: ID dòng rà soát, mã tờ-thửa, mã đơn; `dossier_code`: mã hồ sơ / mã đơn."""
    __tablename__ = 'lich_su'
    __table_args__ = (Index(None, 'bang', 'ban_ghi_id'), Index(None, 'phien_ocr_id', 'ma_ho_so'), Index(None, 'dia_ban_id', 'bang', 'ma'),
                      Index(None, 'luot'))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    luc: Mapped[datetime] = _timestamp_column()
    bang: Mapped[str] = mapped_column(String(40), nullable=False)
    viec: Mapped[str] = mapped_column(String(10), nullable=False)                    # them / sua / xoa
    ban_ghi_id: Mapped[int | None] = mapped_column(BigInteger)
    dia_ban_id: Mapped[int | None] = mapped_column(BigInteger)
    phien_ocr_id: Mapped[int | None] = mapped_column(BigInteger)
    nhom: Mapped[str | None] = mapped_column(String(200))
    ma: Mapped[str | None] = mapped_column(String(300))
    ma_ho_so: Mapped[str | None] = mapped_column(String(250))
    truoc: Mapped[dict | None] = mapped_column(JSONB)
    sau: Mapped[dict | None] = mapped_column(JSONB)
    nguoi_dung_id: Mapped[int | None] = mapped_column(BigInteger)
    email: Mapped[str | None] = mapped_column(String(320))
    thiet_bi_id: Mapped[int | None] = mapped_column(BigInteger)
    nguon: Mapped[str] = mapped_column(String(20), nullable=False)
    luot: Mapped[str] = mapped_column(String(60), nullable=False)


class ReplayLock(Base):
    """Khóa chống gửi trùng (header Idempotency-Key): gửi lại cùng khóa → trả lại đúng phản hồi lần đầu, không làm lại. Giữ 48 giờ."""
    __tablename__ = 'khoa_lap'
    __table_args__ = (UniqueConstraint('nguoi_dung_id', 'khoa'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    nguoi_dung_id: Mapped[int] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='CASCADE'), nullable=False)
    khoa: Mapped[str] = mapped_column(String(100), nullable=False)
    bam_than: Mapped[str] = mapped_column(String(64), nullable=False)              # sha256 phương thức + đường + thân yêu cầu
    ma_http: Mapped[int] = mapped_column(Integer, nullable=False)
    than_phan_hoi: Mapped[dict | list | None] = mapped_column(JSONB)
    tao_luc: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)


class Event(Base):
    """Sự kiện thay đổi cho app (SSE /api/v1/su-kien, PR 3): `id` tăng dần làm con trỏ — app kết nối lại gửi id cuối đã nhận."""
    __tablename__ = 'su_kien'
    __table_args__ = (Index(None, 'dia_ban_id', 'id'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    luc: Mapped[datetime] = _timestamp_column()
    dia_ban_id: Mapped[int | None] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'))  # None: sự kiện chung
    loai: Mapped[str] = mapped_column(String(40), nullable=False)                    # them / sua / xoa
    doi_tuong: Mapped[str] = mapped_column(String(60), nullable=False)
    doi_tuong_id: Mapped[str | None] = mapped_column(String(120))
    du_lieu: Mapped[dict | None] = mapped_column(JSONB)


# ------------------------------------------------------------------------------------------------------------ GĐ3: rà soát OCR
REVIEW_STATUS = ('Chưa kiểm', 'Đã kiểm', 'Loại bỏ')        # đúng chữ scripts/ocr/review.STATUSES (test giữ hai nơi khớp nhau)


class OcrSession(Base):
    """Một phiên Bước 4 của một địa bàn — `ma` là tên thư mục dot/<mã phiên>/ trên máy chạy OCR."""
    __tablename__ = 'phien_ocr'
    __table_args__ = (UniqueConstraint('dia_ban_id', 'ma'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    ma: Mapped[str] = mapped_column(String(120), nullable=False)
    manifest: Mapped[dict | None] = mapped_column(JSONB)                   # manifest.json của phiên (Bước 4 ghi) — Bước 5 cần
    tong_ket: Mapped[dict | None] = mapped_column(JSONB)                   # total_result.json của phiên
    # KHÔNG CÒN DÙNG (18/11/2026): lúc hồ sơ phiên đơn ĐKĐĐ vào phiên trên máy quản trị — cột Theo ngày của trang Nhập đơn từng xếp hồ
    # sơ OCR theo đó; đã bỏ (hồ sơ OCR chỉ hiện ở Rà soát OCR), day_len thôi gửi. Giữ cột (migration a3d8f6c2b9e4), không migration xóa.
    vao_phien: Mapped[dict | None] = mapped_column(JSONB)
    tao_luc: Mapped[datetime] = _timestamp_column()


class ReviewRow(Versioned, Base):
    """Một dòng người–thửa của bảng rà soát (thay một hàng của ra_soat.xlsx / Google Sheet). Khóa lạc quan THEO DÒNG: hai người sửa
    hai dòng khác nhau không chạm nhau; cùng một dòng thì người sau nhận 409.
    - `bang`: tên bảng trong phiên (ra_soat.xlsx, ra_soat_moi_….xlsx); `ma_dong`: ID dòng (<mã hồ sơ>#<n> máy đọc, #tay<n> thêm tay).
    - `gia_tri`: {chữ cột báo cáo (C, D, H…): giá trị} — chỉ ô có giá trị; ngày là {"ngay": "yyyy-mm-dd"}, diện tích là số, còn lại chữ.
    - `may`: phần máy đọc ghi, người kiểm không sửa — _phan_loai, _rel, _issues, _file_gcn, _file_gt, _so_trang, _yellow (ô tô vàng)."""
    __tablename__ = 'ra_soat_dong'
    __table_args__ = (UniqueConstraint('phien_ocr_id', 'bang', 'ma_dong'), Index(None, 'phien_ocr_id', 'bang', 'ma_ho_so'),
                      _in_constraint('trang_thai', REVIEW_STATUS))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    phien_ocr_id: Mapped[int] = mapped_column(ForeignKey('phien_ocr.id', ondelete='CASCADE'), nullable=False)
    bang: Mapped[str] = mapped_column(String(200), nullable=False)
    ma_dong: Mapped[str] = mapped_column(String(300), nullable=False)
    ma_ho_so: Mapped[str] = mapped_column(String(250), nullable=False)
    trang_thai: Mapped[str] = mapped_column(String(20), nullable=False, server_default=REVIEW_STATUS[0])
    ghi_chu: Mapped[str] = mapped_column(Text, nullable=False, server_default='')
    gia_tri: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')
    may: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')


# ------------------------------------------------------------------------------------------------------------ GĐ3: hồ sơ và tệp
class FileRecord(Base):
    """Một tệp gốc (PDF quét, ảnh) trong kho tệp của máy chủ — nhận diện bằng sha256 nội dung (trung_tam/kho_tep.py): hai hồ sơ cùng
    một file thì chỉ giữ một bản; bảng nghiệp vụ trỏ tới đây thay vì giữ đường dẫn."""
    __tablename__ = 'tep'
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    co: Mapped[int] = mapped_column(BigInteger, nullable=False)                       # số byte
    tao_luc: Mapped[datetime] = _timestamp_column()


class Dossier(Versioned, Base):
    """Một hồ sơ của phiên OCR (thay thư mục dot/<phiên>/ho_so/<Mã>/): `ket_qua` là nguyên nội dung <Mã>.json Bước 4 ghi — văn bản
    và góc xoay từng trang, dòng máy đọc, trang / hộp đã đọc ra từng ô. Máy chạy OCR ghi, người rà soát chỉ đọc."""
    __tablename__ = 'ho_so'
    __table_args__ = (UniqueConstraint('phien_ocr_id', 'ma'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    phien_ocr_id: Mapped[int] = mapped_column(ForeignKey('phien_ocr.id', ondelete='CASCADE'), nullable=False)
    ma: Mapped[str] = mapped_column(String(250), nullable=False)
    ket_qua: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')


class DossierFile(Base):
    """File của một hồ sơ: tên như trong thư mục hồ sơ (ô File GCN / File GT của dòng rà soát ghi tên này) → tệp trong kho."""
    __tablename__ = 'ho_so_tep'
    __table_args__ = (UniqueConstraint('ho_so_id', 'ten'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ho_so_id: Mapped[int] = mapped_column(ForeignKey('ho_so.id', ondelete='CASCADE'), nullable=False)
    ten: Mapped[str] = mapped_column(String(300), nullable=False)
    tep_id: Mapped[int] = mapped_column(ForeignKey('tep.id', ondelete='RESTRICT'), nullable=False, index=True)
    so_trang: Mapped[int] = mapped_column(Integer, nullable=False, server_default='0')     # số trang PDF (0: không mở được)


class MergeImportTable(Base):
    """Một bảng rà soát TRẢ VỀ đã nạp để gộp vào bảng chung (màn hình Gộp — trung_tam/routers/ra_soat_chia_gop.py). Các bảng của một
    lần nạp cùng `token`; `dong`: dòng đã đọc từ file .xlsx (RS.dong_ra_json); `thong_tin`: {nguoi (tên phần), chia (mã lần chia |
    null), ma ([mã hồ sơ được giao] | null), da_gop}. Giữ trong CSDL để lần nạp sống qua lần khởi động lại máy chủ; xóa khi ghi xong,
    lần nạp bỏ dở quá hạn thì dọn ở lần nạp sau."""
    __tablename__ = 'gop_nap_bang'
    __table_args__ = (Index(None, 'token', 'thu_tu'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    token: Mapped[str] = mapped_column(String(40), nullable=False)
    nguoi_dung_id: Mapped[int] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='CASCADE'), nullable=False)
    phien_ocr_id: Mapped[int] = mapped_column(ForeignKey('phien_ocr.id', ondelete='CASCADE'), nullable=False)
    bang: Mapped[str] = mapped_column(String(200), nullable=False)
    thu_tu: Mapped[int] = mapped_column(Integer, nullable=False)
    ten_tep: Mapped[str] = mapped_column(String(300), nullable=False)
    thong_tin: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')
    dong: Mapped[list] = mapped_column(JSONB, nullable=False, server_default='[]')
    tao_luc: Mapped[datetime] = _timestamp_column()


# ------------------------------------------------------------------------------------------------------------ hàng đợi việc
JOB_STATUS = ('cho', 'dang_lam', 'xong', 'loi', 'huy')
OPEN_JOB = "trang_thai IN ('cho', 'dang_lam')"


class Job(Base):
    """Một việc chạy lâu (OCR một phiên, đọc DGN, xuất báo cáo…) trong hàng đợi — trung_tam/viec.py. Máy làm việc NHẬN việc với hạn
    thuê (`han_thue`) và gia hạn định kỳ; máy chết giữa chừng thì hết hạn, máy khác nhận lại. `so_lan_nhan` là số thứ tự lần nhận:
    máy đang giữ phải gửi kèm số này khi gia hạn / báo xong, nên máy cũ đã mất việc không ghi đè được kết quả của máy nhận sau.
    `khoa_trung`: hai việc cùng khóa không cùng mở (chờ / đang làm) trong một địa bàn — ví dụ không xếp hai lần OCR cùng một phiên.
    `khong_truoc`: việc hẹn giờ — đang chờ mà chưa tới giờ này thì chưa giao (ghi sổ nền gom các lần lưu: trung_tam/so_nen.py)."""
    __tablename__ = 'viec'
    __table_args__ = (_in_constraint('trang_thai', JOB_STATUS),
                      Index('uq_viec_khoa_trung_dang_mo', 'dia_ban_id', 'khoa_trung', unique=True, postgresql_where=text(OPEN_JOB)),
                      Index(None, 'trang_thai', 'id'), Index(None, 'dia_ban_id', 'id'))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    phien_ocr_id: Mapped[int | None] = mapped_column(ForeignKey('phien_ocr.id', ondelete='CASCADE'))
    loai: Mapped[str] = mapped_column(String(40), nullable=False)
    khoa_trung: Mapped[str | None] = mapped_column(String(200))
    tham_so: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')
    trang_thai: Mapped[str] = mapped_column(String(20), nullable=False, server_default='cho')
    nguoi_tao_id: Mapped[int | None] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='SET NULL'))
    thiet_bi_nhan_id: Mapped[int | None] = mapped_column(ForeignKey('thiet_bi.id', ondelete='SET NULL'))
    han_thue: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    khong_truoc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    so_lan_nhan: Mapped[int] = mapped_column(Integer, nullable=False, server_default='0')
    tien_do: Mapped[int] = mapped_column(Integer, nullable=False, server_default='0')          # 0–100
    thong_bao: Mapped[str] = mapped_column(Text, nullable=False, server_default='')            # câu tiến độ máy làm việc gửi
    ket_qua: Mapped[dict | None] = mapped_column(JSONB)
    loi: Mapped[str | None] = mapped_column(Text)                                              # câu cho người dùng khi việc lỗi
    tao_luc: Mapped[datetime] = _timestamp_column()
    bat_dau_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    xong_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Nhật ký máy thợ gửi dần trong lúc chạy (17/11/2026 — trung_tam/may_tho.ghi_nhat_ky_truc_tiep): {'tong': số dòng đã nhận, 'dong':
    # [≤ TRAN_DONG_NHAT_KY dòng cuối]}. Không có trong ra_viec (danh sách việc / sự kiện không mang theo); đọc ở GET …/nhat-ky-truc-tiep.
    # Nhận lại việc thì xóa; việc xong thì xóa (nhật ký cuối đã nằm trong ket_qua) — bảng không phình.
    nhat_ky_truc_tiep: Mapped[dict | None] = mapped_column(JSONB)


class JobFile(Base):
    """Tệp (sha256) của gói vùng tạm máy chủ phát cho một việc máy thợ (BM-6, 29/11/2026 — may_tho.ghi_tep_goi): khóa máy thợ chỉ tải
    được tệp của việc nó đang giữ (GET /tho/tep/{sha256}). Ghi lại mỗi lần phát gói; dòng của việc đã thôi `dang_lam` dọn ở lần phát kế."""
    __tablename__ = 'viec_tep'
    viec_id: Mapped[int] = mapped_column(ForeignKey('viec.id', ondelete='CASCADE'), primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)


# ------------------------------------------------------------------------------------------------------------ hai sổ của địa bàn
class DoneSource(Base):
    """Danh sách hồ sơ ĐÃ LÀM của địa bàn (Biểu 1 — scripts/da_lam.py): file nguồn đã nhập. Mỗi địa bàn một danh sách; nhập lại thì
    thay cả danh sách. `tep_id`: bản gốc của file trong kho tệp (để Bước 5 trên máy chủ đọc lại đúng file) — trống khi chưa đặt kho tệp."""
    __tablename__ = 'da_lam_nguon'
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False, unique=True)
    ten: Mapped[str] = mapped_column(String(300), nullable=False)
    sheet: Mapped[str] = mapped_column(String(100), nullable=False)
    tep_id: Mapped[int | None] = mapped_column(ForeignKey('tep.id', ondelete='RESTRICT'))
    so_dong: Mapped[int] = mapped_column(Integer, nullable=False, server_default='0')
    tao_luc: Mapped[datetime] = _timestamp_column()


class DoneRow(Base):
    """Một dòng của danh sách đã làm: `khoa_ma` (mã GCN đã chuẩn hóa như config.dossier_code_key; trống với dòng chỉ có tờ / thửa),
    `sheet_parcel` ('<tờ>_<thửa>' bản đồ địa chính), `dong` = số dòng trong sheet để dò lại file."""
    __tablename__ = 'da_lam_dong'
    __table_args__ = (Index(None, 'dia_ban_id', 'khoa_ma'), Index(None, 'dia_ban_id', 'to_thua'))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    dong: Mapped[int] = mapped_column(Integer, nullable=False)
    ma: Mapped[str] = mapped_column(String(250), nullable=False, server_default='')
    khoa_ma: Mapped[str | None] = mapped_column(String(250))
    to_thua: Mapped[str | None] = mapped_column(String(60))
    chu: Mapped[str | None] = mapped_column(Text)
    dia_chi: Mapped[str | None] = mapped_column(Text)


class Handover(Base):
    """Sổ bàn giao báo cáo Bước 5 (scripts/ban_giao.py): mỗi dòng một HỒ SƠ đã bàn giao trong một báo cáo. Đánh dấu một báo cáo đã bàn
    giao = thêm dòng cho mọi hồ sơ của nó; bỏ đánh dấu = xóa các dòng đó (bản cũ còn trong nhật ký). Lần bàn giao hiện hành của một
    hồ sơ là dòng mới nhất theo `tao_luc`. `dau`: dấu nội dung của hồ sơ lúc xuất báo cáo — khác dấu hiện tại là "sửa sau bàn giao"."""
    __tablename__ = 'ban_giao'
    __table_args__ = (UniqueConstraint('dia_ban_id', 'bao_cao', 'khoa_ma'), Index(None, 'dia_ban_id', 'khoa_ma'))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    bao_cao: Mapped[str] = mapped_column(String(500), nullable=False)
    ma_ho_so: Mapped[str] = mapped_column(String(250), nullable=False)
    khoa_ma: Mapped[str] = mapped_column(String(250), nullable=False)
    phien: Mapped[str] = mapped_column(String(120), nullable=False, server_default='')
    thon: Mapped[str] = mapped_column(String(200), nullable=False, server_default='')
    ngay: Mapped[date] = mapped_column(Date, nullable=False)
    ghi_chu: Mapped[str] = mapped_column(Text, nullable=False, server_default='')
    so_dong: Mapped[int | None] = mapped_column(Integer)
    dau: Mapped[str] = mapped_column(String(40), nullable=False, server_default='')
    may: Mapped[str] = mapped_column(String(200), nullable=False, server_default='')          # tên máy (dòng nhập từ sổ xlsx cũ)
    nguoi_dung_id: Mapped[int | None] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='SET NULL'))
    tao_luc: Mapped[datetime] = _timestamp_column()


# ------------------------------------------------------------------------------------------------------------ báo cáo Bước 5
class Report(Base):
    """Một báo cáo Bước 5 đã xuất trên máy chủ (trung_tam/bo_chay.py): file xlsx nằm trong kho tệp; `kiem` là nội dung
    <tên báo cáo>_kiem.json của Bước 5 (số dòng, kết quả kiểm, "ho_so" {mã: phiên, thôn, số dòng, dấu nội dung} — nguồn của lần đánh
    dấu bàn giao); `paths` là tên báo cáo trong sổ bàn giao (dot/<phiên>/bao_cao/<tên file>, như giao diện trên máy).
    Báo cáo GOM nhiều phiên của địa bàn (17/11/2026 — "(cả xã)" như Bước 5 trên máy): `phien_ocr_id` trống, `cac_phien` là mã các phiên
    đã gom theo thứ tự đưa cho Bước 5, `paths` là bao_cao_ocr/<tên file>. Báo cáo một phiên: `cac_phien` rỗng."""
    __tablename__ = 'bao_cao'
    __table_args__ = (UniqueConstraint('dia_ban_id', 'duong_dan'), Index(None, 'phien_ocr_id', 'id'))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    phien_ocr_id: Mapped[int | None] = mapped_column(ForeignKey('phien_ocr.id', ondelete='CASCADE'))
    cac_phien: Mapped[list] = mapped_column(JSONB, nullable=False, server_default='[]')
    viec_id: Mapped[int | None] = mapped_column(ForeignKey('viec.id', ondelete='SET NULL'))
    ten: Mapped[str] = mapped_column(String(300), nullable=False)
    duong_dan: Mapped[str] = mapped_column(String(500), nullable=False)
    tep_id: Mapped[int] = mapped_column(ForeignKey('tep.id', ondelete='RESTRICT'), nullable=False)
    tham_so: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')
    kiem: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')
    nguoi_tao_id: Mapped[int | None] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='SET NULL'))
    tao_luc: Mapped[datetime] = _timestamp_column()


class ProgressMilestone(Base):
    """Mốc chụp hàng ngày của trang Tiến độ (tab Theo thời gian — như data/<địa bàn>/tien_do/moc_<ngày>.json trên máy): trạng thái rà
    soát và các cột của sổ theo dõi không có mốc giờ nên trang chụp số của địa bàn mỗi ngày một lần khi có người mở. `ngay` theo giờ Việt
    Nam; `du_lieu` = core/tien_do.snapshot_content ({'luc', 'tong' {…}, 'thon' {tên: {…}}}); cùng ngày ghi đè (giữ bản mới nhất trong ngày)."""
    __tablename__ = 'tien_do_moc'
    __table_args__ = (UniqueConstraint('dia_ban_id', 'ngay'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    ngay: Mapped[date] = mapped_column(Date, nullable=False)
    du_lieu: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')
    sua_luc: Mapped[datetime] = _timestamp_column()


# ------------------------------------------------------------------------------------------------------------ sổ theo dõi
class ParcelTracking(Versioned, Base):
    """Một dòng thửa của sổ theo dõi (thay một hàng của THEO_DOI_GCN.xlsx — scripts/2_gcn_tracker.py). `tab`: sheet của sổ
    ("THEO DÕI" — thửa của bảng phân loại; "HỒ SƠ OCR" — thửa Bước 5 thêm từ hồ sơ GCN/GT). `gia_tri`: {tên cột: chữ} của mọi cột trừ
    STT và Kiểm tra (STT = thu_tu + 1, Kiểm tra tính lại khi đọc), chỉ ô có giá trị. `khoa_tim`, `da_nop_gcn`, `da_nop_don`: tính lại
    mỗi lần ghi để ô Tìm và hai ô lọc của trang Sổ theo dõi lọc ngay trong CSDL (sổ một xã ~30.000 dòng)."""
    __tablename__ = 'theo_doi_thua'
    __table_args__ = (UniqueConstraint('dia_ban_id', 'tab', 'ma_to_thua'), Index(None, 'dia_ban_id', 'tab', 'thu_tu'))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    tab: Mapped[str] = mapped_column(String(30), nullable=False)
    ma_to_thua: Mapped[str] = mapped_column(String(80), nullable=False)
    thu_tu: Mapped[int] = mapped_column(Integer, nullable=False)
    gia_tri: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')
    khoa_tim: Mapped[str] = mapped_column(Text, nullable=False, server_default='')
    da_nop_gcn: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default='false')
    da_nop_don: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default='false')


# ------------------------------------------------------------------------------------------------------------ GĐ5: hồ sơ quét chờ OCR
SCANNED_DOSSIER_KIND = ('gcn', 'ddk')            # gcn: dau_vao/ho_so_quet/<đơn vị>/; ddk: dau_vao/bieu_mau_da_ky/<thôn>/ (Bước 4 --loai ddk)


class ScannedDossier(Base):
    """Một file quét chờ OCR của một đơn vị (thay thư mục dau_vao/ho_so_quet/<đơn vị>/ hay dau_vao/bieu_mau_da_ky/<thôn>/ trên máy):
    `duong` là đường dẫn trong thư mục đơn vị, như trên máy (`<Mã>/<Mã> - GCN.pdf`; đơn ĐKĐĐ: `<thư mục tùy ý>/<file>`); nội dung trong kho
    tệp. Máy thợ dựng lại đúng thư mục này cho Bước 4, chạy xong thì đưa thay đổi của Bước 4 (sắp xếp, ghép ảnh, đặt mã đơn) về đây."""
    __tablename__ = 'ho_so_quet'
    __table_args__ = (UniqueConstraint('dia_ban_id', 'loai', 'don_vi', 'duong'), _in_constraint('loai', SCANNED_DOSSIER_KIND))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    loai: Mapped[str] = mapped_column(String(10), nullable=False, server_default='gcn')
    don_vi: Mapped[str] = mapped_column(String(200), nullable=False)
    duong: Mapped[str] = mapped_column(String(600), nullable=False)
    tep_id: Mapped[int] = mapped_column(ForeignKey('tep.id', ondelete='RESTRICT'), nullable=False, index=True)
    nguoi_tao_id: Mapped[int | None] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='SET NULL'))
    tao_luc: Mapped[datetime] = _timestamp_column()


class LocalityFile(Base):
    """Một file trong "cây tệp" của địa bàn trên máy chủ (GĐ5) — thay file nằm dưới data/<tỉnh>/<xã>/ trên máy quản trị cho các bước
    chạy ở máy thợ: đầu vào (dau_vao/excel/<file TDP>.xlsx…) và kết quả (dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx…). `duong` là đường dẫn
    trong thư mục địa bàn như trên máy; nội dung trong kho tệp. `phien_ban` tăng mỗi lần thay nội dung (máy thợ ghi kết quả kiểm bản lúc
    kéo: người khác vừa thay file thì kết quả ghi sang tên xung đột, không đè)."""
    __tablename__ = 'tep_dia_ban'
    __table_args__ = (UniqueConstraint('dia_ban_id', 'duong'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    duong: Mapped[str] = mapped_column(String(600), nullable=False)
    tep_id: Mapped[int] = mapped_column(ForeignKey('tep.id', ondelete='RESTRICT'), nullable=False, index=True)
    phien_ban: Mapped[int] = mapped_column(Integer, nullable=False, server_default='1')
    nguoi_sua_id: Mapped[int | None] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='SET NULL'))
    viec_id: Mapped[int | None] = mapped_column(ForeignKey('viec.id', ondelete='SET NULL'))
    sua_luc: Mapped[datetime] = _timestamp_column()


# ------------------------------------------------------------------------------------------------------------ bản đồ (GĐ4)
class MapSet(Base):
    """Một bộ bản đồ của địa bàn (thay một mục của ban_do/bo_ban_do.json — mỗi xã cũ một bộ). `xa_cu`: tên xã cũ bộ thuộc về như
    bo_ban_do.json — None = chưa ghi (nhận theo tên bộ), '' = không thuộc xã cũ nào. `chinh`: bộ gắn Bước 1 (một bộ mỗi địa bàn).
    Máy quản trị đọc .dgn rồi đẩy lên (trung_tam/day_len.py) — thay cả danh sách bộ đang dùng mỗi lần đẩy. `bo_luc` (18/11/2026): lúc
    quản trị viên bấm Bỏ ở trang Quản trị → Bộ bản đồ của bản web — bộ cất mềm: không còn hiện ở đâu, tờ giữ nguyên, .dgn dời sang
    dau_vao/ban_do/_cu_<giờ>/<bộ>/; mã chỉ duy nhất trong các bộ đang dùng nên tạo lại bộ cùng tên được (trung_tam/quan_tri_ban_do.py). `sua_web_luc`: lần gần nhất bộ
    được thêm / sửa / đặt chính / bỏ trên bản web — lượt day_len không xóa / không đè bộ đó (ban_do.ap_bo) trừ khi --ghi-de-bo-ban-do."""
    __tablename__ = 'bo_ban_do'
    __table_args__ = (Index('uq_bo_ban_do_dang_dung_ma', 'dia_ban_id', 'ma', unique=True, postgresql_where=text('bo_luc IS NULL')),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    ma: Mapped[str] = mapped_column(String(60), nullable=False)
    ten: Mapped[str] = mapped_column(String(200), nullable=False)
    mau: Mapped[str] = mapped_column(String(20), nullable=False)
    xa_cu: Mapped[str | None] = mapped_column(String(200))
    thu_tu: Mapped[int] = mapped_column(Integer, nullable=False, server_default='0')
    chinh: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default='false')
    sua_luc: Mapped[datetime] = _timestamp_column()
    bo_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sua_web_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MapSheet(Base):
    """Một tờ đã đọc từ .dgn của một bộ (thay ban_do/<bộ>/<tờ>.json): `noi_dung` = JSON tờ dạng gọn (trung_tam/ban_do.to_gon — chỉ
    các khóa trang Bản đồ dùng) nén gzip; `sha256` của JSON gọn trước khi nén — máy quản trị chỉ tải tờ có sha256 khác. `goc`
    (18/11/2026): {'nguon' (.dgn đọc ra tờ), 'xuat_luc', 'sha_nguon', 'loi'} của JSON đủ (ban_do.goc_to) — bảng file .dgn của trang Quản trị
    → Bộ bản đồ tính trạng thái file như máy; None = tờ đẩy lên trước khi có cột (chưa biết nguồn)."""
    __tablename__ = 'to_ban_do'
    __table_args__ = (UniqueConstraint('bo_id', 'so_to'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    bo_id: Mapped[int] = mapped_column(ForeignKey('bo_ban_do.id', ondelete='CASCADE'), nullable=False)
    so_to: Mapped[str] = mapped_column(String(30), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    noi_dung: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    so_thua: Mapped[int] = mapped_column(Integer, nullable=False, server_default='0')
    sua_luc: Mapped[datetime] = _timestamp_column()
    goc: Mapped[dict | None] = mapped_column(JSONB)


class ParcelClassification(Base):
    """Một thửa của kết quả Bước 1 (PHAN_LOAI_DAT.xlsx phiên Bước 1 mới nhất của một TDP — trang Bản đồ ghép với tờ theo Mã tờ-thửa):
    `gia_tri` = dòng như core/ban_do.nap_gd1 đọc (cột GD1_COT + Sheet nguồn + Lý do rà soát, chữ). `tdp` '' = phiên chưa gắn TDP;
    `thu_tu_tdp` giữ thứ tự TDP như máy quản trị (thửa có ở hai TDP: bản của TDP gặp trước). Nguồn là file: mỗi lần đẩy thay cả bảng;
    Bước 1 Phân loại của máy thợ báo xong thì thay phần của TDP vừa chạy (may_tho.ghi_phan_loai_sau_buoc_1)."""
    __tablename__ = 'phan_loai_thua'
    __table_args__ = (UniqueConstraint('dia_ban_id', 'tdp', 'ma_to_thua'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    tdp: Mapped[str] = mapped_column(String(200), nullable=False, server_default='')
    thu_tu_tdp: Mapped[int] = mapped_column(Integer, nullable=False, server_default='0')
    phien: Mapped[str] = mapped_column(String(120), nullable=False, server_default='')
    ma_to_thua: Mapped[str] = mapped_column(String(80), nullable=False)
    gia_tri: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')


class ParcelOwnerAssignment(Base):
    """Quy chủ trên bản đồ của một thửa: giá trị mới nhất trong nhật ký quy chủ của máy quản trị (scripts/quy_chu.moi_nhat — Tên chủ /
    Ghi chú sửa trên bản đồ, Thông tin chủ do trang Nhập đơn tự điền, TDP, Thời điểm). Trang Bản đồ phủ lên Bước 1 như chế độ máy."""
    __tablename__ = 'quy_chu_thua'
    __table_args__ = (UniqueConstraint('dia_ban_id', 'ma_to_thua'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    ma_to_thua: Mapped[str] = mapped_column(String(80), nullable=False)
    gia_tri: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')


class OwnerAssignmentEdit(Versioned, Base):
    """Quy chủ sửa NGAY TRÊN MÁY CHỦ TRUNG TÂM (thẻ thửa trang Bản đồ, Nơi làm = Máy chủ trung tâm) — một dòng mỗi thửa (khóa theo thửa),
    tách khỏi quy_chu_thua để lệnh day_len (thay cả quy_chu_thua bằng nhật ký của máy quản trị) không xóa mất. `gia_tri` = {cột: giá
    trị mới nhất} (cột 'Tên chủ' / 'Ghi chú' của thẻ thửa, 'Thông tin chủ' của trang Nhập đơn — lưu đơn tự điền, Đối chiếu chủ, 17/11/2026
    — như quy_chu.COT_SUA), 'luc' = {cột: lúc sửa, giờ Việt Nam 'YYYY-MM-DD HH:MM:SS' như cột Thời
    điểm của nhật ký}, 'TDP' / 'Phiên' / 'Sheet' của thửa lúc sửa. Trang ghép từng cột theo lúc sửa mới hơn giữa bảng này và quy_chu_thua.
    Lịch sử từng lần sửa (ai, trước / sau) ở nhat_ky (doi_tuong 'quy_chu')."""
    __tablename__ = 'quy_chu_sua'
    __table_args__ = (UniqueConstraint('dia_ban_id', 'ma_to_thua'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    ma_to_thua: Mapped[str] = mapped_column(String(80), nullable=False)
    gia_tri: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')
    nguoi_dung_id: Mapped[int | None] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='SET NULL'))     # người sửa lần cuối


# ------------------------------------------------------------------------------------------------------------ GĐ6: tiếp nhận hồ sơ quét
INTAKE_STATUS = ('dang_chup', 'cho_chuyen', 'trung', 'loi_chuyen', 'da_chuyen', 'huy')   # cùng chữ scripts/may_chu/kho_tam.py
PAGE_KIND = ('GCN', 'GT')


class IntakeDossier(Versioned, Base):
    """Một hồ sơ chụp từ điện thoại / app (thay tiep_nhan/<ngày>/<id>/ho_so.json của máy chủ tiếp nhận 8510 — trung_tam/tiep_nhan.py).
    `ngay`: ngày nhận theo giờ Việt Nam (cột Theo ngày); `ma`: mã hồ sơ (số phát hành GCN) điện thoại đọc / người gõ — trống khi chưa có;
    `khoa_ma`: config.dossier_code_key(ma) để so trùng. `chuyen`: lần chuyển gần nhất {luc, ly_do, tep: [{ten, sha256}], viec_id}.
    `phien_ban` là `rev` của giao thức điện thoại."""
    __tablename__ = 'tn_ho_so'
    __table_args__ = (_in_constraint('trang_thai', INTAKE_STATUS), Index(None, 'dia_ban_id', 'ngay'), Index(None, 'dia_ban_id', 'khoa_ma'))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    ngay: Mapped[date] = mapped_column(Date, nullable=False)
    thon: Mapped[str] = mapped_column(String(200), nullable=False)
    ma: Mapped[str | None] = mapped_column(String(60))
    khoa_ma: Mapped[str | None] = mapped_column(String(60))
    ma_nguon: Mapped[str] = mapped_column(String(20), nullable=False, server_default='')        # dien_thoai / tay
    can_kiem: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default='false')
    ly_do_kiem: Mapped[str] = mapped_column(String(40), nullable=False, server_default='')
    trang_thai: Mapped[str] = mapped_column(String(20), nullable=False, server_default='dang_chup')
    mo_lai: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default='false')         # máy tính mở lại để chụp bổ sung
    nguoi_dung_id: Mapped[int | None] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='SET NULL'))
    thiet_bi_id: Mapped[int | None] = mapped_column(ForeignKey('thiet_bi.id', ondelete='SET NULL'))
    ten_thiet_bi: Mapped[str] = mapped_column(String(200), nullable=False, server_default='')
    hoan_tat_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    chuyen: Mapped[dict | None] = mapped_column(JSONB)
    gt_chep_tu: Mapped[int | None] = mapped_column(ForeignKey('tn_ho_so.id', ondelete='SET NULL'))   # Dùng GT của hồ sơ khác (cùng ngày)
    ma_goi_y: Mapped[str | None] = mapped_column(String(60))              # mã máy chủ đọc từ bìa (RapidOCR) — ma_nguon 'rapidocr' khi dùng làm mã
    ma_ung_vien: Mapped[list] = mapped_column(JSONB, nullable=False, server_default='[]')
    bia_rev: Mapped[int] = mapped_column(Integer, nullable=False, server_default='0')   # tăng khi trang GCN 1 đổi hình — kết quả đọc bìa cũ bị bỏ


class IntakePage(Base):
    """Một trang ảnh của hồ sơ tiếp nhận: JPEG đã chuẩn hóa trong kho tệp (anh.normalize_image), `xoay` người kiểm đặt (0/90/180/270 — ảnh
    gốc không đổi), `canh_bao` = anh.score_image lúc nhận. `op`: khóa chống trùng của điện thoại — gửi lại cùng op không thêm trang thứ hai."""
    __tablename__ = 'tn_trang'
    __table_args__ = (_in_constraint('loai', PAGE_KIND), UniqueConstraint('ho_so_id', 'op'), Index(None, 'ho_so_id', 'loai', 'stt'))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ho_so_id: Mapped[int] = mapped_column(ForeignKey('tn_ho_so.id', ondelete='CASCADE'), nullable=False)
    loai: Mapped[str] = mapped_column(String(4), nullable=False)
    stt: Mapped[int] = mapped_column(Integer, nullable=False)
    tep_id: Mapped[int] = mapped_column(ForeignKey('tep.id', ondelete='RESTRICT'), nullable=False, index=True)
    rong: Mapped[int] = mapped_column(Integer, nullable=False)
    cao: Mapped[int] = mapped_column(Integer, nullable=False)
    xoay: Mapped[int] = mapped_column(Integer, nullable=False, server_default='0')
    goc: Mapped[list | None] = mapped_column(JSONB)                       # Chỉnh 4 góc: [[x, y] × 4] 0–1 theo ảnh gốc (may_chu/nan.py)
    canh_bao: Mapped[list] = mapped_column(JSONB, nullable=False, server_default='[]')
    op: Mapped[str | None] = mapped_column(String(80))
    tao_luc: Mapped[datetime] = _timestamp_column()


class IntakeHistory(Base):
    """Hàng trước / sau của mỗi lần một trang tiếp nhận được thêm / sửa / xóa, hồ sơ tiếp nhận được sửa — TRIGGER của CSDL ghi (migration
    c5e1a9d3f7b2; d2f6b8a4c1e9 bỏ phien_ban / sua_luc / bia_rev / ma_goi_y khỏi hàng chép), mã không thêm tay; `luot` như nhat_ky.luot của thao tác. Hoàn tác ở trang Tiếp nhận đọc bảng này
    (trung_tam/tiep_nhan_hoan_tac.py). Không khóa ngoại: dòng còn khi trang đã xóa."""
    __tablename__ = 'tn_lich_su'
    __table_args__ = (Index(None, 'ho_so_id', 'luot'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    luc: Mapped[datetime] = _timestamp_column()
    luot: Mapped[str] = mapped_column(String(60), nullable=False)
    ho_so_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    bang: Mapped[str] = mapped_column(String(20), nullable=False)                   # tn_ho_so / tn_trang
    viec: Mapped[str] = mapped_column(String(10), nullable=False)                   # them / sua / xoa
    ban_ghi_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    truoc: Mapped[dict | None] = mapped_column(JSONB)
    sau: Mapped[dict | None] = mapped_column(JSONB)


# ------------------------------------------------------------------------------------------------------------ GĐ7: đơn ĐKĐĐ đã ký
FORM_STATUS = ('da_luu', 'da_chuyen', 'huy')
FORM_SOURCE = ('may_tinh', 'dien_thoai')


class RegistrationForm(Versioned, Base):
    """Một đơn đăng ký đất đai đã lưu (thay sổ đơn core/so_don + dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ của trang Nhập đơn). PDF do app dựng
    (giao diện trên máy dựng bằng Edge, điện thoại dựng từ mẫu Word) rồi tải vào kho tệp: `tep_don` = "<Mã> - GCN.pdf" (đơn đã ký),
    `tep_cccd` = "<Mã> - GT.pdf" (hai mặt thẻ); ảnh gốc chữ ký / hai mặt thẻ giữ để ký bù / dựng lại. `ma_khach`: id đơn ở app gửi lên
    (gửi lại sau mất mạng không tạo đơn thứ hai). `ngay_luu` giữ nguyên khi ký bù (ngày Theo ngày của đơn)."""
    __tablename__ = 'don_dkdd'
    __table_args__ = (_in_constraint('trang_thai', FORM_STATUS), _in_constraint('nguon', FORM_SOURCE), UniqueConstraint('dia_ban_id', 'ma_khach'),
                      Index(None, 'dia_ban_id', 'ngay_luu'), Index(None, 'dia_ban_id', 'khoa_ma'))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    ma_khach: Mapped[str] = mapped_column(String(80), nullable=False)
    ma: Mapped[str] = mapped_column(String(60), nullable=False)
    khoa_ma: Mapped[str] = mapped_column(String(60), nullable=False)
    thon: Mapped[str] = mapped_column(String(200), nullable=False)
    ho_ten: Mapped[str] = mapped_column(String(200), nullable=False, server_default='')
    mau: Mapped[str] = mapped_column(String(10), nullable=False, server_default='')
    form: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')
    so_thua: Mapped[int] = mapped_column(Integer, nullable=False, server_default='0')
    ngay_luu: Mapped[date] = mapped_column(Date, nullable=False)
    ky_bu_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    trang_thai: Mapped[str] = mapped_column(String(20), nullable=False, server_default='da_luu')
    nguon: Mapped[str] = mapped_column(String(20), nullable=False)
    tep_don_id: Mapped[int | None] = mapped_column(ForeignKey('tep.id', ondelete='RESTRICT'))
    tep_cccd_id: Mapped[int | None] = mapped_column(ForeignKey('tep.id', ondelete='RESTRICT'))
    tep_chu_ky_id: Mapped[int | None] = mapped_column(ForeignKey('tep.id', ondelete='RESTRICT'))
    tep_truoc_id: Mapped[int | None] = mapped_column(ForeignKey('tep.id', ondelete='RESTRICT'))
    tep_sau_id: Mapped[int | None] = mapped_column(ForeignKey('tep.id', ondelete='RESTRICT'))
    nguoi_dung_id: Mapped[int | None] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='SET NULL'))
    thiet_bi_id: Mapped[int | None] = mapped_column(ForeignKey('thiet_bi.id', ondelete='SET NULL'))
    chuyen: Mapped[dict | None] = mapped_column(JSONB)
    # chữ ký điện thoại gửi cho đơn đã lưu chưa ký (Ký bù trên điện thoại): ảnh gốc chờ app máy tính dựng lại đơn rồi gọi /ky-bu
    chu_ky_cho_tep_id: Mapped[int | None] = mapped_column(ForeignKey('tep.id', ondelete='RESTRICT'))
    chu_ky_cho_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    chu_ky_cho_boi: Mapped[str] = mapped_column(String(200), nullable=False, server_default='')
    # ô Thông tin chủ đơn này đã tự điền vào danh sách phân loại lúc lưu (trung_tam/chu_don.py — như 'dien_chu' của sổ đơn trên máy,
    # core/don_chu): {'ten': họ tên đã điền, 'thua': {Mã tờ-thửa: giá trị ô trước khi điền}} — sửa / hủy đơn thì đổi tên / trả ô về
    dien_chu: Mapped[dict | None] = mapped_column(JSONB)


class ReconcileHold(Base):
    """Dòng bảng Đối chiếu chủ (trang Nhập đơn) đã bấm Giữ nguyên — thay nhap_don/doi_chieu_chu.json của máy (core/doi_chieu_chu): `bam` =
    sha256 của khóa "<mã tờ-thửa>|<tên trên đơn đã chuẩn hóa>|<Thông tin chủ đã chuẩn hóa>" (doi_chieu_chu.keep_key); dòng không hiện lại
    tới khi một trong hai tên đổi (khóa khác)."""
    __tablename__ = 'doi_chieu_giu'
    __table_args__ = (UniqueConstraint('dia_ban_id', 'bam'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    bam: Mapped[str] = mapped_column(String(64), nullable=False)
    ma_to_thua: Mapped[str] = mapped_column(String(80), nullable=False)
    nguoi_dung_id: Mapped[int | None] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='SET NULL'))
    luc: Mapped[datetime] = _timestamp_column()


class OpenForm(Versioned, Base):
    """Đơn đang mở trên trang Nhập đơn của app máy tính (Nơi làm = Máy chủ trung tâm) — thay phiên đơn của máy chủ 8510 (may_chu/don.py):
    điện thoại (phiên của CÙNG người dùng, ghép bằng mã) gửi ảnh mặt trước / mặt sau CCCD và chữ ký vào đây, app máy tính tải ảnh gốc về
    xử lý (cắt thẻ, đọc QR — may_chu/don.py trên máy) rồi ghi lại kết quả để điện thoại hiện. `anh`: {loại: {tep_id, sha256, luc}} (ảnh
    gốc mới nhất); `ket_qua`: {anh: {loại: {cat, canh_bao, sha256}}, cccd: {so, ho_ten, nguon — bản web thêm ngay_sinh, gioi_tinh, dia_chi}} do app máy tính ghi. Đơn đang mở của một
    người ở một địa bàn = bản chưa đóng có `mo_luc` mới nhất."""
    __tablename__ = 'don_mo'
    __table_args__ = (Index(None, 'dia_ban_id', 'nguoi_dung_id', 'mo_luc'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    nguoi_dung_id: Mapped[int] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='CASCADE'), nullable=False)
    thiet_bi_id: Mapped[int | None] = mapped_column(ForeignKey('thiet_bi.id', ondelete='SET NULL'))
    mo_luc: Mapped[datetime] = _timestamp_column()
    dong_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    anh: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')
    ket_qua: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default='{}')


# ------------------------------------------------------------------------------------------------------------ ghép điện thoại bằng mã
class PairingCode(Base):
    """Mã ghép một lần (mã QR trên trang Tiếp nhận / Nhập đơn của app đã đăng nhập): điện thoại đổi mã lấy phiên CỦA CHÍNH người tạo mã,
    không cần đăng nhập Google trên điện thoại. Chỉ giữ sha256 của mã; hạn ngắn, dùng một lần."""
    __tablename__ = 'ma_ghep'
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    bam: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    nguoi_dung_id: Mapped[int] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='CASCADE'), nullable=False)
    tao_boi_thiet_bi_id: Mapped[int | None] = mapped_column(ForeignKey('thiet_bi.id', ondelete='SET NULL'))
    dia_ban_id: Mapped[int | None] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'))
    tao_luc: Mapped[datetime] = _timestamp_column()
    het_han_luc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    dung_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    thiet_bi_id: Mapped[int | None] = mapped_column(ForeignKey('thiet_bi.id', ondelete='SET NULL'))    # thiết bị vừa ghép
    # người tạo chọn lúc tạo (BM-5): 'dien_thoai' → phiên điện thoại; 'cai_may_tho' (chỉ quản trị viên) → phiên của bộ cài banin-cai
    muc_dich: Mapped[str] = mapped_column(String(20), nullable=False, server_default='dien_thoai')


class UploadedFile(Base):
    """Tệp mà người của địa bàn đã TẢI LÊN qua PUT /api/v1/dia-ban/{id}/tep/{sha256} (gửi đủ nội dung — chứng minh có tệp). Lưu đơn / ký bù
    chỉ nhận sha256 đã tải lên ở đúng địa bàn đó: biết sha256 của một tệp địa bàn khác (ảnh CCCD…) cũng không gắn được vào đơn của mình rồi
    tải về; `tep/thieu` báo thiếu mọi tệp chưa tải lên ở địa bàn này, kể cả khi kho đã có (không lộ kho có tệp gì). Khác bảng tep_dia_ban
    của máy thợ (cây đường dẫn tệp của địa bàn)."""
    __tablename__ = 'tep_tai_len'
    __table_args__ = (UniqueConstraint('dia_ban_id', 'tep_id'),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), nullable=False)
    tep_id: Mapped[int] = mapped_column(ForeignKey('tep.id', ondelete='RESTRICT'), nullable=False, index=True)
    nguoi_dung_id: Mapped[int | None] = mapped_column(ForeignKey('nguoi_dung.id', ondelete='SET NULL'))
    tao_luc: Mapped[datetime] = _timestamp_column()


# ------------------------------------------------------------------------------------------------------------ trạng thái chung của các tiến trình
# Thứ trước 23/11/2026 giữ trong bộ nhớ tiến trình API (docs/may-chu-trung-tam.md mục 11). Bảng UNLOGGED: PostgreSQL chết đột ngột thì
# trống, như máy chủ khởi động lại trước kia. Không khóa ngoại: dòng tự hết hạn, không giữ khóa dòng của bảng nghiệp vụ. Giờ ghi bằng
# clock_timestamp() (now() đứng yên suốt một giao dịch).
class Presence(Base):
    """Ai đang mở hồ sơ nào ở trang Rà soát OCR (trung_tam/dang_lam.py): mỗi tab trình duyệt một dòng."""
    __tablename__ = 'dang_lam'
    __table_args__ = {'prefixes': ['UNLOGGED']}
    dia_ban_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    nguoi_dung_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    tab: Mapped[str] = mapped_column(String(64), primary_key=True)
    ten: Mapped[str] = mapped_column(Text, nullable=False)
    phien_ocr_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    phien: Mapped[str] = mapped_column(Text, nullable=False)
    bang: Mapped[str] = mapped_column(Text, nullable=False)
    ma_ho_so: Mapped[str] = mapped_column(Text, nullable=False)
    ma_dong: Mapped[str] = mapped_column(Text, nullable=False)
    luc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Tripod(Base):
    """Điện thoại tripod của một (địa bàn, tài khoản) và lệnh chụp đang mở của nó (trung_tam/tripod.py); thiet_bi_id trống = đã Tắt,
    lenh_id trống = không có lệnh."""
    __tablename__ = 'tripod'
    __table_args__ = {'prefixes': ['UNLOGGED']}
    dia_ban_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    nguoi_dung_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    thiet_bi_id: Mapped[int | None] = mapped_column(BigInteger)
    ten: Mapped[str] = mapped_column(Text, nullable=False)
    thong_so: Mapped[dict] = mapped_column(JSONB, nullable=False)
    lan_cuoi: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    lenh_id: Mapped[str | None] = mapped_column(String(32))
    lenh_thiet_bi_id: Mapped[int | None] = mapped_column(BigInteger)
    lenh: Mapped[dict | None] = mapped_column(JSONB)                       # {kieu, dich, nhan}
    lenh_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lenh_giao: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default='false')
    lenh_xong: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default='false')
    lenh_ket_qua: Mapped[dict | None] = mapped_column(JSONB)
    lenh_loi: Mapped[str] = mapped_column(Text, nullable=False, server_default='')


class DownloadTicket(Base):
    """Vé tải (trung_tam/ve_tai.py) — dùng được nhiều lần tới hết hạn; chỉ giữ sha256 của vé."""
    __tablename__ = 've_tai'
    __table_args__ = {'prefixes': ['UNLOGGED']}
    bam: Mapped[str] = mapped_column(String(64), primary_key=True)
    loai: Mapped[str] = mapped_column(String(20), nullable=False)
    du_lieu: Mapped[dict] = mapped_column(JSONB, nullable=False)
    het_han_luc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MergeLedgerResult(Base):
    """Kết quả so sánh của một lần nạp gộp (gop_nap_bang.token) chờ người dùng bấm Ghi — routers/ra_soat_chia_gop.py."""
    __tablename__ = 'gop_ket_qua_so'
    __table_args__ = {'prefixes': ['UNLOGGED']}
    token: Mapped[str] = mapped_column(String(40), primary_key=True)
    kq: Mapped[dict] = mapped_column(JSONB, nullable=False)
    tao_luc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SheetCache(Base):
    """Google Sheet cố định đã biết (trung_tam/bao_cao_drive.py): khoa = thuộc tính nhận ra loại Sheet, dau = dấu bản đã đưa lên."""
    __tablename__ = 'sheet_nho'
    __table_args__ = {'prefixes': ['UNLOGGED']}
    khoa: Mapped[str] = mapped_column(String(40), primary_key=True)
    dia_ban_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    id_sheet: Mapped[str] = mapped_column(Text, nullable=False)
    dau: Mapped[str | None] = mapped_column(Text)
    luc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class OpenedClassification(Base):
    """Phiên Bước 1 đã có người bấm Mở danh sách phân loại — luồng nền giữ Google Sheet của nó theo kịp quy chủ (phan_loai_sheet.py)."""
    __tablename__ = 'phan_loai_da_mo'
    __table_args__ = {'prefixes': ['UNLOGGED']}
    dia_ban_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    phien: Mapped[str] = mapped_column(Text, primary_key=True)
    luc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LoginRateLimit(Base):
    """Các lần gọi một tuyến đăng nhập từ một IP còn trong cửa sổ giới hạn tần suất (trung_tam/bao_mat.thu; trước 28/11/2026 ở bộ nhớ
    tiến trình); luc = lần ghi gần nhất (dọn dòng đã ra khỏi cửa sổ — chỉ mục: lượt dọn không quét cả bảng)."""
    __tablename__ = 'gioi_han_dang_nhap'
    __table_args__ = {'prefixes': ['UNLOGGED']}
    tuyen: Mapped[str] = mapped_column(Text, primary_key=True)
    ip: Mapped[str] = mapped_column(Text, primary_key=True)
    lan: Mapped[list[datetime]] = mapped_column(ARRAY(DateTime(timezone=True)), nullable=False, server_default='{}')
    luc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)


class RouteMetrics(Base):
    """Số đo tuyệt đối của tiến trình cửa đang chạy, mỗi `<phương thức> <mẫu tuyến>` một dòng (PC-1, revision 25a9fd3e1aa9, 07/12/2026 — số đo của cửa xuống PostgreSQL, thay tệp TRUNG_TAM_SO_DO_TEP). Cửa xóa hết hàng cũ khi khởi động rồi ghi lại mỗi 60 giây."""
    __tablename__ = 'so_do_tuyen'
    tuyen: Mapped[str] = mapped_column(Text, primary_key=True)
    tu_luc: Mapped[float] = mapped_column(Float, nullable=False)
    so_yeu_cau: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default='0')
    loi_5xx: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default='0')
    cham: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default='0')
    tong_ms: Mapped[float] = mapped_column(Float, nullable=False, server_default='0')
    lon_nhat_ms: Mapped[float] = mapped_column(Float, nullable=False, server_default='0')
    cap_nhat: Mapped[datetime] = _timestamp_column()


class RouteMetricsMeta(Base):
    """Hàng duy nhất (khóa `chinh`) nhận ra tiến trình cửa đang chạy: pid + giờ khởi động + số lần hết chỗ (PC-1, revision 25a9fd3e1aa9, 07/12/2026)."""
    __tablename__ = 'so_do_meta'
    khoa: Mapped[str] = mapped_column(Text, primary_key=True)
    pid: Mapped[int | None] = mapped_column(Integer)
    tu_luc: Mapped[float | None] = mapped_column(Float)
    tu_choi: Mapped[int | None] = mapped_column(BigInteger)
    cap_nhat: Mapped[datetime] = _timestamp_column()


class Kt1DailyCount(Base):
    """Bộ đếm lượt so của cửa Rust theo ngày (KT-1, #1073, migration sqlx 0010): mỗi (tuyến, ngày giờ Việt Nam, nguồn) một hàng,
    cửa cộng dồn sau mỗi lần so có kết luận; không xóa khi cửa khởi động lại (khác so_do_tuyen). nguon 'kiem_soat' = lượt tạo có
    kiểm soát mang header X-Banin-KT1, còn lại 'that' (riêng suc-khoe gồm cả health-check của Caddy)."""
    __tablename__ = 'kt1_so_ngay'
    __table_args__ = (_in_constraint('nguon', ('that', 'kiem_soat')),)
    tuyen: Mapped[str] = mapped_column(Text, primary_key=True)
    ngay: Mapped[date] = mapped_column(Date, primary_key=True)
    nguon: Mapped[str] = mapped_column(Text, primary_key=True)
    so_khop: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default='0')
    so_lech: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default='0')
    so_5xx: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default='0')
    cap_nhat: Mapped[datetime] = _timestamp_column()


STATUS_VBDLIS_PROGRESS = ('chua', 'tn', 'xong', 'hoan')     # ○ / ◐ / ✓ / ⏸ của extension (panel.js STAGE_TEXT)


class VbdlisProgress(Base):
    """Tiến độ VBDLIS theo TB đồng bộ lên máy chủ (Giai đoạn 4 phần server, 20/12/2026 — docs/ke-hoach-tich-hop-vbdlis.md):
    mỗi (địa bàn, đợt, số TB) một hàng, chỉ số TB / số biên nhận / trạng thái / giờ từng bước — KHÔNG cột tên, CCCD,
    địa chỉ hay chữ tự do (lý do tạm hoãn / cần xem của extension không lên máy chủ ở lát cắt này). Ghi đè chỉ khi
    `cap_nhat_luc` của bản gửi mới hơn bản đang giữ (routers/dia_ban.py), đẩy lại file cũ không kéo lùi tiến độ."""
    __tablename__ = 'vbdlis_tien_do'
    __table_args__ = (_in_constraint('trang_thai', STATUS_VBDLIS_PROGRESS), _in_constraint('nguon', ('extension',)),
                      Index(None, 'dia_ban_id', 'dot', 'trang_thai'))
    dia_ban_id: Mapped[int] = mapped_column(ForeignKey('dia_ban.id', ondelete='CASCADE'), primary_key=True)
    dot: Mapped[str] = mapped_column(String(64), primary_key=True)
    tb: Mapped[str] = mapped_column(String(12), primary_key=True)
    so_bien_nhan: Mapped[str | None] = mapped_column(String(64))
    trang_thai: Mapped[str] = mapped_column(String(10), nullable=False, server_default='chua')
    gio_tiep_nhan: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    gio_nhap_don: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    gio_chuyen_ld: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    gio_tra: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cap_nhat_luc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    nguon: Mapped[str] = mapped_column(String(20), nullable=False, server_default='extension')
