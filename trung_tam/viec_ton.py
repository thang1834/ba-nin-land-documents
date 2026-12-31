"""Việc tồn của một địa bàn + trạng thái máy thợ, cho thanh bên của giao diện (28/11/2026 — docs/ke-hoach-cai-thien.md CN-1, CN-3):
GET /api/v1/dia-ban/{id}/viec-ton (routers/viec.py). Một lượt đọc NHẸ — chỉ đếm bằng SQL trên chỉ mục sẵn có, không bảng mới, không ghi
gì; trang hỏi lúc mở, khi đổi địa bàn, khi có sự kiện liên quan và mỗi phút.

- may_tho: có máy thợ nào còn hỏi việc trong PHUT_HOAT_DONG phút không (cùng quy tắc may_tho._hoat_dong; so bằng now() của CSDL) + lần
  nghe thấy gần nhất. KHÔNG trả tên máy / id / chủ máy: người thường chỉ cần biết việc OCR có được nhận không (danh sách máy thợ là
  tuyến của quản trị viên — GET /quan-tri/may-tho). Máy thợ ghi lần dùng cuối tối đa 5 phút một lần (xac_thuc.CHAM_DUNG_CUOI) nên máy vừa
  tắt còn được coi là sống thêm 5–10 phút.
- viec: số việc đang chờ / đang làm của địa bàn (bỏ việc nền BACKGROUND_JOB_TYPES máy chủ tự xếp) + việc đang mở do CHÍNH người gọi xếp
  (`so_cua_toi` đếm đủ, `cua_toi` chỉ MAX_MY_JOBS việc mới nhất — giao diện đếm theo so_cua_toi); `anh_cho` = việc ảnh / PDF / OCR
  cho máy thợ (viec.LOAI_ANH_MAY_THO — trừ doc_bia còn là việc nền máy chủ; GĐ A đẩy ảnh sang máy thợ 01/12/2026) đang chờ — không nằm trong `cho` (việc nền), máy thợ tắt thì tăng.
- ton: hồ sơ Tiếp nhận chưa chuyển (đang chụp, chờ chuyển, trùng mã, lỗi chuyển — tiep_nhan.chua_chuyen) nhận từ INTAKE_BACKLOG_DAYS
  ngày trước trở về trước, kèm tổng chưa chuyển; dòng Chưa kiểm của bảng ra_soat.xlsx ở mọi phiên OCR của địa bàn (như trang Tiến độ —
  bảng ra_soat_moi_… dựng lại không tính); báo cáo Bước 5 CHỜ BÀN GIAO = chưa đánh dấu đã bàn giao VÀ còn ít nhất một hồ sơ chưa có
  trong sổ bàn giao (báo cáo xuất lại rồi bàn giao bản sau thì bản trước không còn tính — không thì huy hiệu không bao giờ về 0)."""

from datetime import timedelta

from sqlalchemy import func, select, text

from trung_tam import bo_chay as RUNNER
from trung_tam import may_tho as WORKER
from trung_tam import mo_hinh as MODELS
from trung_tam import ra_soat as REVIEW
from trung_tam import so_nen as BASE_FIELDS
from trung_tam import tiep_nhan as INTAKE
from trung_tam import viec as JOBS
from trung_tam.routers.tien_do_bao_cao_ngay import SHEET_JOB_KIND as SHEET_JOB_TYPE

INTAKE_BACKLOG_DAYS = 3                  # hồ sơ Tiếp nhận nhận từ chừng này ngày trước mà chưa chuyển vào OCR: tính là tồn
BACKGROUND_JOB_TYPES = (BASE_FIELDS.JOB_KIND, INTAKE.JOB_KIND_COVER, INTAKE.JOB_KIND_GT, SHEET_JOB_TYPE, INTAKE.JOB_KIND_DELETE_IMAGE, *JOBS.IMAGE_KIND)     # việc nền máy chủ tự xếp — giao diện không hiện (api/hang-viec.ts BO_QUA)
MAX_MY_JOBS = 5
UNCONVERTED_STATUSES = ('dang_chup', *INTAKE.WAIT)
# Mã hồ sơ của các báo cáo chưa đánh dấu bàn giao (kiem.ho_so {mã: …}); chỉ lấy khóa, không kéo cả `kiem`
_PENDING_REPORT_CODES = text("""
    SELECT bc.id, k.ma
    FROM bao_cao bc
    CROSS JOIN LATERAL jsonb_object_keys(CASE WHEN jsonb_typeof(bc.kiem -> 'ho_so') = 'object' THEN bc.kiem -> 'ho_so' ELSE '{}'::jsonb END) AS k(ma)
    WHERE bc.dia_ban_id = :id
      AND NOT EXISTS (SELECT 1 FROM ban_giao bg WHERE bg.dia_ban_id = bc.dia_ban_id AND bg.bao_cao = bc.duong_dan)""")


def _worker_status(session):
    last_seen, alive = session.execute(
        select(func.max(MODELS.Device.dung_cuoi_luc), func.max(MODELS.Device.dung_cuoi_luc) >= func.now() - timedelta(minutes=WORKER.MINUTE_ACTIVITY))
        .where(MODELS.Device.loai == 'tho', MODELS.Device.thu_hoi_luc.is_(None))).one()
    return {'song': bool(alive), 'nghe_luc': last_seen.isoformat() if last_seen else None}


def _jobs(session, locality_id, user_id):
    open_jobs = session.execute(select(MODELS.Job.id, MODELS.Job.loai, MODELS.Job.trang_thai, MODELS.Job.tien_do, MODELS.Job.nguoi_tao_id)
                       .where(MODELS.Job.dia_ban_id == locality_id, MODELS.Job.trang_thai.in_(JOBS.OPEN), MODELS.Job.loai.notin_(BACKGROUND_JOB_TYPES))
                       .order_by(MODELS.Job.id.desc())).all()
    mine = [{'id': job.id, 'loai': job.loai, 'trang_thai': job.trang_thai, 'tien_do': job.tien_do} for job in open_jobs if job.nguoi_tao_id == user_id]
    waiting_images = session.execute(select(func.count()).select_from(MODELS.Job).where(
        MODELS.Job.dia_ban_id == locality_id, MODELS.Job.trang_thai == 'cho', MODELS.Job.loai.in_(JOBS.WORKER_IMAGE_KIND))).scalar()
    return {'cho': sum(1 for job in open_jobs if job.trang_thai == 'cho'), 'dang_lam': sum(1 for job in open_jobs if job.trang_thai == 'dang_lam'),
            'so_cua_toi': len(mine), 'cua_toi': mine[:MAX_MY_JOBS], 'anh_cho': waiting_images}       # số đếm đủ; danh sách chỉ MAX_MY_JOBS việc mới nhất


def _intake_backlog(session, locality_id):
    cutoff = INTAKE.today() - timedelta(days=INTAKE_BACKLOG_DAYS)
    total, backlog = session.execute(select(func.count(), func.count().filter(MODELS.IntakeDossier.ngay <= cutoff))
                              .where(MODELS.IntakeDossier.dia_ban_id == locality_id, MODELS.IntakeDossier.trang_thai.in_(UNCONVERTED_STATUSES))).one()
    return backlog, total


def _unchecked_rows(session, locality_id):
    return session.execute(select(func.count()).select_from(MODELS.ReviewRow)
                         .where(MODELS.ReviewRow.phien_ocr_id.in_(select(MODELS.OcrSession.id).where(MODELS.OcrSession.dia_ban_id == locality_id)),
                                MODELS.ReviewRow.bang == RUNNER.TABLE_DEFAULT, MODELS.ReviewRow.trang_thai == MODELS.REVIEW_STATUS[0])).scalar()


def _pending_reports(session, locality_id):
    codes_by_report = {}
    for report_id, code in session.execute(_PENDING_REPORT_CODES, {'id': locality_id}):
        codes_by_report.setdefault(report_id, []).append(code)
    if not codes_by_report:
        return 0
    REVIEW.error()                                # nạp scripts/ vào sys.path
    import config
    handed_over = set(session.execute(select(MODELS.Handover.khoa_ma).where(MODELS.Handover.dia_ban_id == locality_id)).scalars())
    return sum(1 for codes in codes_by_report.values() if any(config.dossier_code_key(item_code) not in handed_over for item_code in codes))


def compute(session, locality_id, user_id):
    backlog, total = _intake_backlog(session, locality_id)
    return {'may_tho': _worker_status(session), 'viec': _jobs(session, locality_id, user_id),
            'ton': {'tiep_nhan': backlog, 'tiep_nhan_tong': total, 'so_ngay': INTAKE_BACKLOG_DAYS,
                    'chua_kiem': _unchecked_rows(session, locality_id), 'bao_cao': _pending_reports(session, locality_id)}}
