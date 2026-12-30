"""
Ký bù đơn đã lưu (12/11/2026, người dùng: "tạo chức năng ký bù" — đơn Lưu vào hồ sơ lúc chưa có chữ ký, người dân ký sau).

Chỉ THÊM chữ ký vào đơn đã lưu, không lưu lại cả hồ sơ: dựng lại "<Mã> - GCN.pdf" từ đúng dữ liệu đã lưu trong sổ đơn (core/so_don —
không lấy ô đang sửa dở trên form) kèm chữ ký, GIỮ NGÀY TRÊN ĐƠN là ngày lưu đơn (người dùng chốt: đơn lưu 11/11 ký bù hôm sau vẫn ghi
ngày 11 tháng 11; đơn đã sửa thì theo ngày Lưu thay đổi gần nhất — ngày in trên đơn hiện có), thay file trong
dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ (bản chưa ký dời vào _cu_<giờ>/ của bản ghi sổ đơn — không xóa byte nào), thay bản sao trong
dot/ddk_<thôn>/ho_so/<Mã>/ + sha trong manifest và JSON hồ sơ (don_phien.replace_form_pdf). Dòng báo cáo, bảng rà soát, sổ theo dõi, Thông tin
chủ KHÔNG đổi (nội dung đơn không đổi) — khác Lưu thay đổi (gỡ dòng cũ, ghi dòng mới, đơn mang ngày hôm nay). "<Mã> - GT.pdf" không đụng.

Hai nơi gọi: máy chủ giao diện (POST /api/nhap-don/da-luu/ky-bu — chữ ký của phiên đơn: ký trên điện thoại hoặc chọn file ảnh) và máy
chủ tiếp nhận (POST /api/ky-bu/<id> — mục "Ký bù đơn đã lưu" trên điện thoại: chọn đơn trong danh sách chưa ký rồi ký, không cần bấm gì
trên máy tính). Hai tiến trình khác nhau nên khóa bằng FILE trong thư mục bản ghi (một đơn không bị ký bù hai lần cùng lúc).
Bên gọi phải để config đúng địa bàn của `locality` (create_form lấy Kính gửi / địa danh theo config.LOCALITY): máy chủ giao diện luôn vậy, máy chủ
tiếp nhận gọi config.set_locality trước. Chỉ chế độ máy. Lỗi: LateSignatureError (mã, câu tiếng Việt, mã HTTP gợi ý); OSError ném nguyên.
"""

import os
import time
from contextlib import contextmanager
from datetime import date, datetime

import config
from core import don_dang_ky as registration_form
from core import so_don as form_ledger
from ocr import ingest

EVENT = 'ky_bu'
LOCK_FILE = '.ky_bu.khoa'
STALE_LOCK_SECONDS = 300                  # file khóa cũ hơn mức này là của tiến trình đã chết giữa chừng (dựng PDF tối đa ~90 giây)


class LateSignatureError(Exception):
    def __init__(self, code, message, http_status=422):
        super().__init__(message)
        self.code, self.message, self.http_status = code, message, http_status


def unsigned_saved_forms(tracker):
    """Đơn đã lưu còn hiệu lực chưa có chữ ký, ngày mới trước (trong ngày: lưu sau trước) → [(ngày ISO, bản ghi)]."""
    return [(day, record) for day in tracker.days() for record in tracker.list_day(day)
            if 'chu_ky' not in (record.get('anh') or [])]


def form_date(record):
    """Ngày in trên đơn đã lưu: ngày của lần Lưu / Lưu thay đổi gần nhất (create_form lấy hôm đó làm ngày đơn); không đọc được → hôm nay."""
    event_times = [event.get('luc') for event in record.get('su_kien') or [] if event.get('loai') in ('luu', 'sua')]
    for event_time in (*reversed(event_times), record.get('tao_luc')):
        try:
            return date.fromisoformat(str(event_time)[:10])
        except ValueError:
            continue
    return registration_form.today()


def _form_data(form_kind, stored_data):
    """'du_lieu' của bản ghi (thân trang gửi lúc lưu) → dict create_form nhận — như routers/nhap_don.chuan_bi."""
    data = dict(stored_data or {})
    form_date = data.pop('thoi_diem_ngay', '')
    if form_date:
        data['thoi_diem'] = date.fromisoformat(form_date)
    for key in (('thua', 'to', 'dia_chi_thua', 'dien_tich', 'loai_dat', 'thoi_diem', 'thoi_han', 'nguon_goc')
                if form_kind == 'nnN' else ('cac_thua',)):
        data.pop(key, None)
    return data


@contextmanager
def _lock(folder):
    lock_path = folder / LOCK_FILE
    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try:
            age = time.time() - lock_path.stat().st_mtime
        except OSError:
            age = 0
        if age < STALE_LOCK_SECONDS:
            raise LateSignatureError('dang_khoa', 'Đơn này đang được ký bù ở nơi khác — chờ một lát rồi xem lại.', 423) from None
        lock_path.unlink(missing_ok=True)
        fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(fd)
    try:
        yield
    finally:
        lock_path.unlink(missing_ok=True)


def add_late_signature(tracker, record_id, signature, locality, source=''):
    """Thêm chữ ký `signature` (bytes PNG nét đen nền trong suốt — may_chu/cccd.normalize_signature) vào đơn đã lưu `record_id` của sổ
    `tracker` (SavedFormStore của địa bàn locality). source: ghi vào sự kiện của bản ghi ('máy tính' / tên điện thoại). → {'ma', 'thon',
    'ho_ten', 'ngay_don' (ISO), 'paths', 'phien' (mã phiên có bản sao đã thay | ''), 'loi_phien' (câu khi chưa thay được bản
    sao trong phiên — đơn đã ký vẫn nằm đúng thư mục hồ sơ)}."""
    from core import don_phien
    try:
        record_dir = tracker.folder(record_id)
        record = tracker.read(record_id)
    except form_ledger.SavedFormNotFound:
        record = None
    if not record or record.get('trang_thai') != form_ledger.SAVED:
        raise LateSignatureError('khong_co', 'Không còn đơn đã lưu này — tải lại danh sách.', 404)
    code, village, form_kind = record.get('ma') or '', record.get('thon') or '', record.get('mau') or ''
    with _lock(record_dir):
        record = tracker.read(record_id)                        # đọc lại trong khóa: nơi khác vừa ký bù xong
        if 'chu_ky' in (record.get('anh') or []):
            raise LateSignatureError('da_ky', f'Đơn {code} đã có chữ ký — muốn ký lại thì mở đơn ở trang Nhập đơn đăng ký, ký lại rồi bấm Lưu vào hồ sơ.', 409)
        folder_name = ingest.dossier_folder_name(config.nfc(code))
        try:
            folder = config.dkdd_source_folder(village, locality['INPUT_SIGNED_FORMS']) / folder_name
        except ValueError as error:
            raise LateSignatureError('khong_co_ho_so', str(error)) from None
        cert_pdf = folder / f'{folder_name} - GCN.pdf'
        if not cert_pdf.is_file():
            raise LateSignatureError('khong_co_ho_so', f'Hồ sơ {folder_name} không còn file đơn trong thư mục đơn đã ký của thôn {village} — mở đơn ở trang Nhập đơn '
                          'đăng ký rồi bấm Lưu vào hồ sơ.', 409)
        printed_date = form_date(record)
        try:
            data = {**_form_data(form_kind, record.get('du_lieu')), 'ngay': printed_date, 'chu_ky': signature}
            doc = registration_form.create_form(form_kind, data)
        except Exception as error:  # noqa: BLE001 — mẫu Word do người dùng thay: mọi lỗi đọc / điền là "mẫu hỏng" (như routers/nhap_don.dien)
            raise LateSignatureError('mau_loi', f'Không điền được mẫu đơn: {error}') from None
        try:
            pdf = registration_form.pdf_from_html(registration_form.form_html(doc, code))
        except registration_form.PdfError as error:
            raise LateSignatureError('loi_pdf', str(error)) from None
        temp = cert_pdf.with_name(f'.{cert_pdf.name}.part')
        temp.write_bytes(pdf)
        archive_dir = tracker.archive_folder(record_id)
        try:
            (archive_dir / folder_name).mkdir(parents=True)
            os.replace(cert_pdf, archive_dir / folder_name / cert_pdf.name)      # bản chưa ký (đang mở trong trình xem PDF → lỗi, chưa đổi gì)
        except OSError:
            temp.unlink(missing_ok=True)
            for path in (archive_dir / folder_name, archive_dir):
                try:
                    path.rmdir()
                except OSError:
                    pass
            raise
        os.replace(temp, cert_pdf)
        try:
            session_code, session_error = don_phien.replace_form_pdf(code, village, locality), ''
        except don_phien.SessionWriteError as error:
            session_code, session_error = '', f'Đã ký bù nhưng chưa thay được bản sao đơn trong phiên đơn ĐKĐĐ: {error}'
        images = {image_kind: tracker.image(record_id, image_kind) for image_kind in record.get('anh') or []}
        tracker.update(record_id, {}, EVENT,
                         {'ma': code, 'thon': village, 'cu': archive_dir.name, 'ngay_don': printed_date.isoformat(), 'nguon': source},
                         anh={**images, 'chu_ky': signature})
    locality_root = locality.get('LOCALITY_DIR')
    return {'ma': code, 'thon': village, 'ho_ten': record.get('ho_ten') or '', 'ngay_don': printed_date.isoformat(),
            'phien': session_code, 'loi_phien': session_error,
            'duong_dan': str(folder.relative_to(locality_root)).replace('\\', '/') if locality_root else str(folder),
            'luc': datetime.now().isoformat(timespec='seconds')}
