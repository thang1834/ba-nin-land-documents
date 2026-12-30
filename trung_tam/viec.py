"""Hàng đợi việc có hạn thuê (bảng viec) — cho việc chạy lâu mà máy chủ không tự làm trong một yêu cầu: OCR, đọc DGN ở máy quản trị
("thợ"), xuất báo cáo. Bảo đảm: một việc chỉ một máy làm tại một thời điểm, máy chết giữa chừng thì việc tự về hàng đợi.

Vòng đời:  cho ──nhận──▶ dang_lam ──xong──▶ xong
                 ▲            │ ├──lỗi──▶ loi          (hoặc về `cho` nếu máy xin thử lại và còn lượt)
                 └─hết hạn thuê┘ └──hủy──▶ huy          (hủy được cả lúc đang chờ)

- NHẬN: lấy việc cũ nhất đang chờ, hoặc đang làm mà quá hạn thuê, bằng SELECT … FOR UPDATE SKIP LOCKED — hai máy hỏi cùng lúc nhận
  hai việc khác nhau, không máy nào chờ máy nào. Nhận xong: han_thue = bây giờ + số giây thuê, so_lan_nhan tăng 1.
- GIA HẠN định kỳ trong lúc làm (kèm tiến độ). Máy chết → không gia hạn → quá hạn → lượt nhận sau của máy khác lấy lại.
- SỐ LẦN NHẬN là "số rào": gia hạn / báo xong / báo lỗi phải gửi đúng so_lan_nhan của lần mình nhận và đúng thiết bị — máy cũ tỉnh lại
  sau khi việc đã sang máy khác (hoặc đã bị hủy) nhận 409 `mat_viec`, không ghi đè được gì.
- Việc có tham_so.may_tho (id thiết bị) chỉ máy đó nhận (đổi tên trên thư mục nằm ở máy thợ đó); tham_so.may_tho_cua (id người) chỉ máy
  thợ của người đó nhận (OCR gọi 9router của quản trị viên — may_tho.nham_may_tho, 18/11/2026).
- Loại trong CHI_MAY_CHU chỉ máy làm việc của máy chủ nhận (device_id None — trung_tam/lam_viec.py): máy thợ bản cũ còn xin cũng
  không được giao.
- Việc HẸN GIỜ (`khong_truoc`): đang chờ mà chưa tới giờ đó thì chưa giao; người xếp dời giờ được (ghi sổ nền gom các lần lưu).
- Việc quá hạn mà đã nhận đủ SO_LAN_TOI_DA lần: không giao nữa, đặt `loi` kèm câu cho người dùng (việc làm sập máy lần nào cũng sập).
- QUÉT (tra_qua_han — máy làm việc của máy chủ gọi mỗi phút, KT-4 28/11/2026): việc quá hạn thuê hơn TRA_SAU_GIAY giây tự về `cho` (đủ
  SO_LAN_TOI_DA lần thì `loi`) dù không máy nào hỏi việc — máy thợ ngủ / mất mạng ngắn vẫn kịp gia hạn tiếp như trước.
- TRẢ LẠI (tra_lai): máy đang giữ dừng giữa chừng (nhận SIGTERM khi khởi động lại dịch vụ) trả việc về `cho` ngay, không chờ hết thuê.
Mọi chuyển trạng thái phát sự kiện `viec` (SSE) trong cùng giao dịch; thời điểm lấy now() của CSDL.
Đây là bản chuẩn; bản Rust của quy tắc thuê (nhận / gia hạn / trả về hàng / quét) chỉ ở rust/crates/may_chu/src/viec_chung.rs (KT-3) — đổi
quy tắc thì sửa cả hai."""

import os
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from trung_tam import dong_bo
from trung_tam import mo_hinh as MODELS
from trung_tam.loi import ALREADY_EXISTS, NOT_FOUND, ApiError

MAX_ATTEMPTS = 3
DEFAULT_LEASE_SECONDS = 300
OPEN = ('cho', 'dang_lam')
LOST_JOB = 'mat_viec'                       # 409 — máy này không còn giữ việc
ENDED = 'viec_da_ket_thuc'            # 409 — hủy một việc đã xong / lỗi / hủy
SERVER_ONLY = ('buoc_1',)                   # 18/11/2026: Bước 1 chạy trên máy chủ (trung_tam/buoc_1.py), không giao máy thợ nữa
RETURN_AFTER_SECONDS = 1800                         # quét: quá hạn thuê chừng này giây mới trả về hàng (máy còn sống mà chậm báo vẫn giữ được việc)
RETURN_TO_QUEUE_MESSAGE = 'Máy đang làm việc này mất liên lạc quá lâu — việc đã về hàng đợi, sẽ làm lại từ đầu.'
STOP_MESSAGE = 'Máy làm việc dừng giữa chừng (khởi động lại dịch vụ) — việc đã về hàng đợi, sẽ làm lại từ đầu.'
JOB_QUEUE_BACKGROUND = 'TRUNG_TAM_NEN_HANG_VIEC'   # công tắc KT-5 phần 2 (nen_qua_hang)
# Việc ảnh / PDF / OCR cho máy thợ (docs/ke-hoach-rust.md GĐ5 — Đẩy xử lý ảnh / PDF / OCR sang máy thợ; khung GĐ A 01/12/2026): `anh_trang`
# (thay do_gt — chuẩn hóa / góc / thẻ GT / ảnh hiện của một trang Tiếp nhận, báo xong bằng tuyến chỉ-Rust POST /tho/viec/{id}/anh-xong),
# `doc_bia` (cùng tên việc nền đọc bìa của máy chủ — GĐ B mới chuyển), `anh_ra_soat`, `doc_phieu`, `anh_don`. tham_so.tep = [sha256 …] các
# tệp máy thợ cần tải: ghi vào viec_tep lúc giao việc (nhan) để GET /tho/tep/{sha256} cho tải (BM-6) — cửa Rust làm như vậy
# (viec_chung.rs LOAI_ANH). Rust viết lại cùng danh sách: đổi thì đổi cả hai.
IMAGE_KIND = ('anh_trang', 'doc_bia', 'anh_ra_soat', 'doc_phieu', 'anh_don')
# Việc ảnh tính là "chờ máy thợ" (thanh bên viec_ton.anh_cho, kiem-tra van_hanh.SQL_VIEC_ANH_CHO): doc_bia còn là việc nền của máy làm
# việc máy chủ tới GĐ B — không đếm.
WORKER_IMAGE_KIND = tuple(kind for kind in IMAGE_KIND if kind != 'doc_bia')
_SHA = re.compile(r'[0-9a-f]{64}')


def background_via_queue():
    """KT-5 phần 2 (29/11/2026): TRUNG_TAM_NEN_HANG_VIEC=1 → dò thẻ GT (tiep_nhan.LOAI_VIEC_GT), đồng bộ Google Sheet Báo cáo ngày
    (tien_do_bao_cao_ngay.SHEET_JOB_KIND) và xóa khỏi đĩa ảnh Dọn ảnh cũ vừa bỏ (tiep_nhan.LOAI_VIEC_XOA_ANH) là việc trong hàng việc —
    máy làm việc của máy chủ làm, tiến trình API chết giữa chừng không mất; báo máy tính tripod ghi ngay trong giao dịch của yêu cầu
    nhận ảnh. Cửa Rust: tuyến Dọn ảnh cũ nhường Python khi cờ bật (tuyen_ghi/tiep_nhan_anh.rs). Không đặt (mặc định) = BackgroundTasks của tiến trình API
    như trước. Đọc lúc gọi: đổi trong trung_tam.env thì khởi động lại banin-api."""
    return os.environ.get(JOB_QUEUE_BACKGROUND, '').strip() == '1'


def _iso_time(value):
    return None if value is None else value.isoformat()


def job_out(job):
    return {'id': job.id, 'dia_ban_id': job.dia_ban_id, 'phien_ocr_id': job.phien_ocr_id, 'loai': job.loai, 'khoa_trung': job.khoa_trung,
            'tham_so': job.tham_so, 'trang_thai': job.trang_thai, 'tien_do': job.tien_do, 'thong_bao': job.thong_bao, 'ket_qua': job.ket_qua,
            'loi': job.loi, 'nguoi_tao_id': job.nguoi_tao_id, 'thiet_bi_nhan_id': job.thiet_bi_nhan_id, 'lan_nhan': job.so_lan_nhan,
            'han_thue': _iso_time(job.han_thue), 'khong_truoc': _iso_time(job.khong_truoc), 'qua_han': bool(job.trang_thai == 'dang_lam' and job.han_thue and job.han_thue < datetime.now(timezone.utc)),
            'tao_luc': _iso_time(job.tao_luc), 'bat_dau_luc': _iso_time(job.bat_dau_luc), 'xong_luc': _iso_time(job.xong_luc)}


def _emit(session, job, kind='sua'):
    session.flush()
    session.refresh(job)
    dong_bo.emit(session, kind, 'viec', job.id, job.dia_ban_id, job_out(job))
    return job


def create(session, creator_id, locality_id, kind, participate_number=None, ocr_session_id=None, key_central=None, no_before=None):
    """Xếp một việc vào hàng đợi. Đã có việc cùng `khoa_trung` đang mở ở địa bàn → 409 da_co kèm việc đó (`hien_tai`). khong_truoc:
    thời điểm (biểu thức SQL hoặc datetime) sớm nhất được giao việc."""
    job = MODELS.Job(dia_ban_id=locality_id, loai=kind, tham_so=participate_number or {}, phien_ocr_id=ocr_session_id, khoa_trung=key_central or None,
               nguoi_tao_id=creator_id, khong_truoc=no_before)
    savepoint = session.begin_nested()
    session.add(job)
    try:
        savepoint.commit()
    except IntegrityError:
        savepoint.rollback()
        if not key_central:                      # không phải trùng khóa (khóa ngoại sai…): để lỗi gốc nổi lên
            raise
        existing = session.execute(select(MODELS.Job).where(MODELS.Job.dia_ban_id == locality_id, MODELS.Job.khoa_trung == key_central,
                                                MODELS.Job.trang_thai.in_(OPEN))).scalar()
        if existing is None:
            raise
        raise ApiError(409, ALREADY_EXISTS, 'Việc này đang chờ hoặc đang chạy rồi — chờ nó xong (hoặc hủy nó) rồi tạo lại.', hien_tai=job_out(existing)) from None
    return _emit(session, job, 'them')


def _stop(session, job):
    """Việc quá hạn thuê đã nhận đủ SO_LAN_TOI_DA lần (dòng đã khóa) → `loi`, không giao lại."""
    job.trang_thai, job.xong_luc, job.han_thue = 'loi', func.now(), None
    job.loi = (f'Máy làm việc này đã ngừng giữa chừng {job.so_lan_nhan} lần nên không giao lại nữa — xem máy chạy việc, rồi tạo lại '
             'việc nếu vẫn cần.')
    _emit(session, job)


def return_overdue(session, after_seconds=RETURN_AFTER_SECONDS):
    """Lượt quét: mọi việc đang làm đã quá hạn thuê hơn `sau_giay` giây (máy giữ nó đã chết / mất liên lạc lâu) → về `cho` (bỏ máy
    nhận, hạn thuê; câu CAU_VE_HANG), đã nhận đủ SO_LAN_TOI_DA lần thì `loi` như nhan(). Theo thứ tự id, dòng đang bị khóa thì bỏ qua
    (lượt sau). → số việc đã đổi. Máy cũ tỉnh lại sau đó gia hạn / báo xong nhận 409 mat_viec như khi máy khác đã nhận."""
    jobs = session.execute(select(MODELS.Job).where(MODELS.Job.trang_thai == 'dang_lam', MODELS.Job.han_thue < func.now() - timedelta(seconds=after_seconds))
                        .order_by(MODELS.Job.id).with_for_update(skip_locked=True)).scalars().all()
    for job in jobs:
        if job.so_lan_nhan >= MAX_ATTEMPTS:
            _stop(session, job)
        else:
            job.trang_thai, job.thiet_bi_nhan_id, job.han_thue, job.thong_bao = 'cho', None, None, RETURN_TO_QUEUE_MESSAGE
            _emit(session, job)
    return len(jobs)


def receive(session, device_id, all_kind, locality_id=None, lease_seconds=DEFAULT_LEASE_SECONDS, user_id=None):
    """Máy làm việc xin một việc thuộc `cac_loai` → Viec đã giao cho thiết bị này, hoặc None khi không có gì để làm. nguoi_dung_id: chủ
    của thiết bị (máy thợ) — nhận cả việc nhắm máy thợ của người đó (tham_so.may_tho_cua)."""
    # việc nhắm một máy thợ (tham_so.may_tho = id thiết bị — đổi tên trên thư mục nằm ở đúng máy đó, OCR của quản trị viên trên máy đang
    # mở app) chỉ máy đó nhận; nhắm máy thợ của một người (tham_so.may_tho_cua = id người — OCR của quản trị viên đó) chỉ máy của người đó
    target_device = MODELS.Job.tham_so['may_tho'].astext
    target_owner = MODELS.Job.tham_so['may_tho_cua'].astext
    if device_id is not None:
        all_kind = [kind for kind in all_kind if kind not in SERVER_ONLY]
    filters = [MODELS.Job.loai.in_(list(all_kind)), target_device.is_(None) | (target_device == str(device_id) if device_id is not None else target_device.is_(None)),
           target_owner.is_(None) | (target_owner == str(user_id) if user_id is not None else target_owner.is_(None))]
    filters += [MODELS.Job.dia_ban_id == locality_id] if locality_id is not None else []
    expired = (MODELS.Job.trang_thai == 'dang_lam') & (MODELS.Job.han_thue < func.now())
    for job in session.execute(select(MODELS.Job).where(*filters, expired, MODELS.Job.so_lan_nhan >= MAX_ATTEMPTS)
                           .with_for_update(skip_locked=True)).scalars().all():
        _stop(session, job)
    due = MODELS.Job.khong_truoc.is_(None) | (MODELS.Job.khong_truoc <= func.now())            # việc hẹn giờ chưa tới giờ: chưa giao
    job = session.execute(select(MODELS.Job).where(*filters, ((MODELS.Job.trang_thai == 'cho') & due) | expired).order_by(MODELS.Job.id).limit(1)
                      .with_for_update(skip_locked=True)).scalar()
    if job is None:
        return None
    job.trang_thai, job.thiet_bi_nhan_id, job.so_lan_nhan = 'dang_lam', device_id, job.so_lan_nhan + 1
    job.han_thue, job.bat_dau_luc, job.tien_do, job.thong_bao = func.now() + timedelta(seconds=lease_seconds), func.now(), 0, ''
    job.nhat_ky_truc_tiep = None                    # nhật ký đang chạy của lần nhận trước (máy cũ ngừng giữa chừng)
    if job.loai in IMAGE_KIND and (files := image_job_file(job.tham_so)):
        from trung_tam import may_tho
        may_tho.write_package_file(session, job.id, files)     # máy nhận được tải đúng các tệp của việc (GET /tho/tep/{sha256})
    return _emit(session, job)


def image_job_file(participate_number):
    """tham_so.tep của việc ảnh → [sha256]; không phải danh sách sha256 thường (64 hex chữ thường) → [] (không ghi viec_tep)."""
    files = participate_number.get('tep') if isinstance(participate_number, dict) else None
    if not isinstance(files, list) or not files or not all(isinstance(value, str) and _SHA.fullmatch(value) for value in files):
        return []
    return files


def _key(session, job_id):
    job = session.execute(select(MODELS.Job).where(MODELS.Job.id == job_id).with_for_update().execution_options(populate_existing=True)).scalar()
    if job is None:
        raise ApiError(404, NOT_FOUND, 'Không có việc này.')
    return job


def _held(session, device_id, job_id, claim):
    """Việc mà thiết bị này đang giữ đúng lần nhận `claim` (đã khóa dòng) — không thì 409 mat_viec."""
    job = _key(session, job_id)
    if not (job.trang_thai == 'dang_lam' and job.thiet_bi_nhan_id == device_id and job.so_lan_nhan == claim):
        raise ApiError(409, LOST_JOB, 'Máy này không còn giữ việc đó (việc đã bị hủy, đã xong, hoặc hết hạn thuê và máy khác đã nhận) — '
                     'dừng làm, không gửi kết quả.', hien_tai=job_out(job))
    return job


def extend_lease(session, device_id, job_id, claim, lease_seconds=DEFAULT_LEASE_SECONDS, progress=None, notice=None):
    """Máy đang giữ báo còn sống: lùi hạn thuê, cập nhật tiến độ. Sự kiện chỉ phát khi tiến độ / câu tiến độ đổi."""
    job = _held(session, device_id, job_id, claim)
    changed = (progress is not None and progress != job.tien_do) or (notice is not None and notice != job.thong_bao)
    job.han_thue = func.now() + timedelta(seconds=lease_seconds)
    if progress is not None:
        job.tien_do = progress
    if notice is not None:
        job.thong_bao = notice
    if changed:
        return _emit(session, job)
    session.flush()
    session.refresh(job)
    return job


def done(session, device_id, job_id, claim, result=None):
    job = _held(session, device_id, job_id, claim)
    job.trang_thai, job.ket_qua, job.tien_do, job.xong_luc, job.han_thue = 'xong', result, 100, func.now(), None
    job.nhat_ky_truc_tiep = None                    # nhật ký cuối nằm trong ket_qua — không giữ hai bản (việc lỗi / hủy thì giữ để xem lý do)
    return _emit(session, job)


def report_error(session, device_id, job_id, claim, message, retry=False, result=None):
    """Máy đang giữ báo việc hỏng. thu_lai=True và còn lượt → việc về hàng đợi (máy khác / lượt sau làm lại); không thì `loi`.
    ket_qua: thứ để lại cho người xem lý do (ví dụ {'nhat_ky': …}) — chỉ ghi khi việc kết thúc ở `loi`."""
    job = _held(session, device_id, job_id, claim)
    if retry and job.so_lan_nhan < MAX_ATTEMPTS:
        job.trang_thai, job.thiet_bi_nhan_id, job.han_thue, job.thong_bao = 'cho', None, None, message
    else:
        job.trang_thai, job.loi, job.xong_luc, job.han_thue = 'loi', message, func.now(), None
        if result is not None:
            job.ket_qua = result
    return _emit(session, job)


def return_back(session, device_id, job_id, claim, message=STOP_MESSAGE):
    """Máy đang giữ việc dừng giữa chừng (SIGTERM — trung_tam/lam_viec.py): trả việc về `cho` ngay để lượt nhận sau làm lại, không chờ
    hết hạn thuê. so_lan_nhan giữ nguyên ở đây nhưng lượt nhận sau vẫn cộng 1 như mọi lần nhận — so_lan_nhan cũng là mã lần nhận chống
    máy cũ ghi đè, nên không lùi lại được; vì vậy lần dừng êm VẪN tính vào trần SO_LAN_TOI_DA (xét lúc việc quá hạn thuê / báo lỗi thử
    lại): dừng êm 2 lần rồi máy chết 1 lần thì việc thành `loi`. → True; máy không còn giữ đúng lần nhận đó (đã xong / lỗi / hủy / máy
    khác nhận) hay không có việc → False, không ghi gì."""
    try:
        job = _held(session, device_id, job_id, claim)
    except ApiError:
        return False
    job.trang_thai, job.thiet_bi_nhan_id, job.han_thue, job.thong_bao = 'cho', None, None, message
    _emit(session, job)
    return True


def cancel(session, job_id):
    """Hủy việc đang chờ / đang làm (máy đang làm biết ở lần gia hạn kế: 409 mat_viec). Việc đã kết thúc → 409."""
    job = _key(session, job_id)
    if job.trang_thai not in OPEN:
        raise ApiError(409, ENDED, 'Việc này đã kết thúc, không hủy được nữa.', hien_tai=job_out(job))
    job.trang_thai, job.xong_luc, job.han_thue = 'huy', func.now(), None
    return _emit(session, job)
