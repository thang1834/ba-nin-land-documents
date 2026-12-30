"""Ghi sổ theo dõi NỀN khi lưu ở trang Rà soát — trên máy chủ trung tâm (16/11/2026; bản trên máy: ui/core/so_nen.py, người dùng chốt
09/11/2026: sổ cập nhật ngay trong lúc rà soát, không chờ Bước 5).

Mỗi lần lưu một dòng rà soát có trạng thái Đã kiểm / Loại bỏ (địa bàn đã có sổ theo dõi trong CSDL, phiên đã có tổng kết Bước 4),
router gọi hen(): một VIỆC HẸN GIỜ `update_number` của (phiên, bảng) trong hàng đợi (trung_tam/viec.py, cột `khong_truoc`):
  - chưa có việc mở  → tạo việc, GOM_GIAY giây nữa mới được giao;
  - việc đang chờ    → dời giờ giao tới GOM_GIAY giây sau lần lưu này (gom các lần lưu liên tiếp thành một lượt ghi), nhưng không quá
                       GOM_TOI_DA giây kể từ lúc tạo — nhiều người lưu liên tục thì sổ vẫn được ghi;
  - việc đang chạy   → đánh dấu `lai`: lượt đang chạy đã đọc bảng trước lần lưu này, xong thì máy làm việc hẹn thêm một lượt.
Máy làm việc của máy chủ (trung_tam/lam_viec.py) làm việc đó bằng lam(). Từ 22/11/2026 đi THẲNG TRÊN CSDL (_luot_thang): đọc bảng rà soát,
dòng máy đọc, danh sách đã làm và sổ từ CSDL, gọi 5_export_ocr_report.update_number_month ngay trong tiến trình — cùng các hàm mà
`--chi-cap-nhat-so` dùng, nên quy tắc "chỉ hồ sơ đã rà soát hết dòng", đánh dấu Đã thu GCN / CCCD, mã + phiên hồ sơ, thêm thửa vào HỒ SƠ
OCR vẫn là mã của Bước 5 / Bước 2 — rồi đưa đúng ô đã đổi vào CSDL (theo_doi.ap_so: ô người khác vừa sửa thì giữ của họ). Không file xlsx
nào: sổ một xã ~30.000 dòng dựng thành file rồi nạp, ghi lại mất gần một phút mỗi lượt.
Đường cũ (_luot_qua_file: vùng tạm của Bước 5 rồi chạy script trong tiến trình con) giữ làm đường lùi: đặt biến môi trường
TRUNG_TAM_SO_NEN_CU=1 cho máy làm việc rồi khởi động lại nó.
Tóm tắt (như script ghi update_number.json) nằm ở ket_qua.summary của việc; trang Rà soát hiện một câu từ đó (cau()), cùng chữ với bản trên
máy."""

import importlib
import io
import json
import logging
import os
import subprocess
import tempfile
import traceback
from contextlib import contextmanager, redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select

from trung_tam import bo_chay as STEP_RUNNER
from trung_tam import dong_bo as SYNC
from trung_tam import lich_su as HISTORY
from trung_tam import nhat_ky as AUDIT_LOG
from trung_tam import mo_hinh as MODELS
from trung_tam import ra_soat as REVIEW
from trung_tam import so_sach as BOOKS
from trung_tam import theo_doi as TRACKING
from trung_tam import viec as JOBS
from trung_tam.bo_chay import CannotRun
from trung_tam.loi import ALREADY_EXISTS, ApiError

JOB_KIND = 'cap_nhat_so'
BATCH_SECONDS = 60                       # giây chờ kể từ lần lưu cuối rồi mới ghi sổ (như ui/core/so_nen.DEBOUNCE_SECONDS)
BATCH_MAX_SECONDS = 300                    # việc đang chờ không bị dời quá ngần này giây kể từ lúc tạo
SCRIPT_TIMEOUT = 600
SUMMARY = 'cap_nhat_so.json'        # khớp 5_export_ocr_report.SUMMARY_NUMBER
PATH_OLD = 'TRUNG_TAM_SO_NEN_CU'    # biến môi trường: 1 = chạy Bước 5 trên vùng tạm như trước 22/11/2026
ERROR_MESSAGE = 'Sổ theo dõi: lần ghi nền không chạy được — báo quản trị viên'
logger = logging.getLogger('trung_tam.so_nen')


def lock_key(ocr_session_id, table):
    """`khoa_trung` của việc: mỗi (phiên, bảng) một việc ghi sổ mở."""
    return f'so_nen:{ocr_session_id}:{table}'[:200]


def enable(session, ocr_session):
    """Phiên này có ghi sổ nền không: địa bàn đã có sổ theo dõi trong CSDL và phiên đã có tổng kết Bước 4 (Bước 5 cần)."""
    if ocr_session.manifest is None or ocr_session.tong_ket is None:
        return False
    return session.execute(select(MODELS.ParcelTracking.id).where(MODELS.ParcelTracking.dia_ban_id == ocr_session.dia_ban_id).limit(1)).scalar() is not None


def _after(seconds):
    return func.now() + timedelta(seconds=seconds)


def schedule_update(session, actor, ocr_session, table):
    """Hẹn ghi sổ cho (phiên, bảng) sau lần lưu vừa rồi → True khi có việc sẽ ghi (False: phiên không ghi sổ nền — bat())."""
    if not enable(session, ocr_session):
        return False
    key = lock_key(ocr_session.id, table)
    job = session.execute(select(MODELS.Job).where(MODELS.Job.dia_ban_id == ocr_session.dia_ban_id, MODELS.Job.khoa_trung == key, MODELS.Job.trang_thai.in_(JOBS.OPEN))
                      .with_for_update()).scalar()
    if job is None:
        try:
            JOBS.create(session, actor.user.id if actor else None, ocr_session.dia_ban_id, JOB_KIND, {'bang': table}, ocr_session.id, key, no_before=_after(BATCH_SECONDS))
        except ApiError as e:
            if e.code != ALREADY_EXISTS:               # người khác vừa hẹn đúng lúc này: việc của họ chạy sau GOM_GIAY giây, đọc cả lần lưu này
                raise
    elif job.trang_thai == 'cho':
        job.khong_truoc = func.least(_after(BATCH_SECONDS), MODELS.Job.tao_luc + timedelta(seconds=BATCH_MAX_SECONDS))
    else:
        job.tham_so = {**(job.tham_so or {}), 'lai': True}
    session.flush()
    return True


# ------------------------------------------------------------------------------------------------------------ câu cho trang Rà soát
def _latest_job(session, ocr_session, table):
    return session.execute(select(MODELS.Job).where(MODELS.Job.dia_ban_id == ocr_session.dia_ban_id, MODELS.Job.loai == JOB_KIND, MODELS.Job.phien_ocr_id == ocr_session.id,
                                              MODELS.Job.khoa_trung == lock_key(ocr_session.id, table)).order_by(MODELS.Job.id.desc()).limit(1)).scalar()


def message_of(session, ocr_session, table):
    """Một câu cho thanh trạng thái trang Rà soát (như bản trên máy: đang chờ / đang ghi / kết quả lần ghi gần nhất / lỗi); None khi
    phiên không ghi sổ nền hoặc chưa có lần ghi nào."""
    if not enable(session, ocr_session):
        return None
    job = _latest_job(session, ocr_session, table)
    if job is None:
        return None
    if job.trang_thai == 'loi':
        return ERROR_MESSAGE
    REVIEW.error()
    from core import so_nen as local_book
    summary = {'dang_chay': job.trang_thai == 'dang_lam', 'cho': job.trang_thai == 'cho', 'loi': '', 'ma_thoat': 0}
    message = local_book.status_message(summary, (job.ket_qua or {}).get('tom_tat'), BATCH_SECONDS)
    return ERROR_MESSAGE if message and local_book.LOG_FILE in message else message          # câu của bản trên máy chỉ tới file log của phiên — máy chủ không có file đó


# ------------------------------------------------------------------------------------------------------------ làm một việc
def run_ledger_update(root, locality_code, session_code, table):
    """Chạy Bước 5 --chi-cap-nhat-so trên vùng tạm → (mã thoát, toàn bộ chữ script in ra). BANIN_LENH_RUST có buoc-5: lệnh Rust
    `banin buoc-5` qua lớp bọc của scripts/lenh_rust.py (nhường mã 75 → script Python), như STEP_RUNNER.chay_buoc_5; mặc định Python."""
    config, _, _ = BOOKS.error()
    import lenh_rust
    command = lenh_rust.command(STEP_RUNNER.PROJECT_ROOT / 'scripts' / '5_export_ocr_report.py', ['--dot', session_code, '--chi-cap-nhat-so'])
    if table != STEP_RUNNER.TABLE_DEFAULT:
        command += ['--ra-soat', str(config.batch_folder(session_code, batch_dir=config.paths(root, locality_code)['BATCH_DIR'])['BATCH'] / table)]
    env = {**os.environ, config.DATA_ROOT_ENV: str(root), 'GTDD_DIA_BAN': locality_code, 'PYTHONIOENCODING': 'utf-8', config.STORE_BACKEND_ENV: 'local'}
    try:
        process = subprocess.run(command, env=env, cwd=str(STEP_RUNNER.PROJECT_ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace',
                           timeout=SCRIPT_TIMEOUT)
    except subprocess.TimeoutExpired as e:
        return 124, (e.stdout or '') + f'\n✗ Ghi sổ theo dõi chạy quá {SCRIPT_TIMEOUT // 60} phút — đã dừng.'
    return process.returncode, (process.stdout or '') + (process.stderr or '')


def _read_summary(session_dir):
    """Tóm tắt script vừa ghi ở <thư mục phiên>/log/ → dict (không đọc được → {}). `thoi_gian` đổi sang giờ Việt Nam: script lấy giờ
    của máy chạy (máy chủ ở múi giờ khác), câu trên trang hiện giờ của người làm."""
    try:
        summary = json.loads((Path(session_dir) / 'log' / SUMMARY).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    summary['thoi_gian'] = _vn_time()
    return summary


def _vn_time():
    """Giờ Việt Nam lúc ghi xong (`thoi_gian` của tóm tắt): Bước 5 lấy giờ của máy chạy, máy chủ ở múi giờ khác."""
    return datetime.now(BOOKS.VN_TIME).replace(tzinfo=None).isoformat(timespec='seconds')


def _file_round(session, root, ocr_session, locality, table, run_step):
    """Đường cũ: dựng vùng tạm → chạy Bước 5 --chi-cap-nhat-so (chay) → so file sổ. → hàm tinh() như _luot_thang."""
    locality_code, session_code, locality_id = locality.ma, ocr_session.ma, locality.id
    summary = STEP_RUNNER.build_temp_area(session, root, ocr_session, locality, table)

    def compute():
        if summary['so_truoc'] is None:                               # sổ vừa bị gỡ khỏi CSDL sau lúc hẹn
            return {'cap_nhat_so': {'bo_qua': 'chua_co_so'}}, '', None
        exit_code, log = run_step(root, locality_code, session_code, table)
        clean_log = (log or '').replace(str(root), '')[-6000:]
        if exit_code != 0:
            raise CannotRun(STEP_RUNNER.error_message(log, root, 'Ghi sổ theo dõi'), clean_log)
        apply = (lambda session: TRACKING.apply_from_file(session, locality_id, summary['so_theo_doi'], summary['so_truoc'])) if summary['so_theo_doi'].is_file() else None
        return _read_summary(summary['dot']), clean_log, apply
    return compute


@contextmanager
def _locality_config(root, locality_code):
    """scripts/config trỏ vào địa bàn của việc trong vùng tạm `goc` (bảng quy đổi tờ, mã xã… đọc từ dia_ban.json, thon.json ở đó), xong
    thì trả lại như cũ. Hằng của module là chung cho cả tiến trình: chỉ dùng trong máy làm việc (một việc một lúc), không dùng trong tiến
    trình phục vụ yêu cầu."""
    config, _, _ = BOOKS.error()
    previous = {key: getattr(config, key) for key in (*config.paths(root, locality_code), 'DATA_ROOT', 'TEMPLATE_ROOT')}
    config.set_locality(locality_code, root=root, root_template=config.PROJECT_ROOT)
    try:
        yield
    finally:
        vars(config).update(previous)


def _direct_round(session, root, ocr_session, locality, table):
    """Đọc mọi thứ một lượt ghi sổ cần từ CSDL → hàm tinh() (không đụng CSDL) → (tóm tắt, nhật ký, ap): ap(phiên) ghi phần đã đổi vào
    CSDL, None khi không có sổ."""
    _, review = REVIEW.error()
    _, T = TRACKING.error()
    locality_code, session_code, locality_id, manifest = locality.ma, ocr_session.ma, locality.id, ocr_session.manifest
    records = STEP_RUNNER.sessions_table(session, [ocr_session], table)[ocr_session.id]
    previous_book = TRACKING.read_ledger(session, locality_id)
    if not previous_book:                                             # sổ vừa bị gỡ khỏi CSDL sau lúc hẹn
        return lambda: ({'cap_nhat_so': {'bo_qua': 'chua_co_so'}}, '', None)
    STEP_RUNNER.build_locality(session, root, locality, form_1=False)
    done_list, _ = BOOKS.read_done(session, locality_id)
    reviewed = STEP_RUNNER.row_like_step5(session, ocr_session, table, records)
    for row in reviewed:                                           # bốn cột nhận dạng cũng như đọc lại từ file bảng
        for key in ('_id', '_ma_ho_so', '_trang_thai', '_ghi_chu_kiem'):
            row[key] = review._text(review.clean(row[key]))
    # chỉ ba khóa Bước 5 đọc trong JSON hồ sơ, theo thứ tự mã như thư mục ho_so/ — phần còn lại (chữ OCR từng trang) rất lớn
    profiles = [{key: job for key, job in (('ma_ho_so', exit_code), ('id_dau', first_id), ('rows', rows)) if job is not None}
              for exit_code, first_id, rows in session.execute(select(MODELS.Dossier.ket_qua['ma_ho_so'], MODELS.Dossier.ket_qua['id_dau'], MODELS.Dossier.ket_qua['rows'])
                                                    .where(MODELS.Dossier.phien_ocr_id == ocr_session.id).order_by(MODELS.Dossier.ma))]

    def compute():
        step5 = importlib.import_module('5_export_ocr_report')  # tên file bắt đầu bằng số: không import thường được
        book, output = T.RowRegister(previous_book), io.StringIO()
        try:
            with _locality_config(root, locality_code), redirect_stdout(output):
                summary = step5.update_number_month(session_code, manifest, profiles, Path(table), reviewed, done_list,
                                                   lambda update, **kw: T.danh_dau(book, update, **kw)[0])
        except (Exception, SystemExit) as e:                     # noqa: BLE001 — như script dừng giữa chừng: việc báo lỗi kèm nhật ký
            log = output.getvalue() + (f'{e}' if isinstance(e, SystemExit) else traceback.format_exc())
            raise CannotRun(STEP_RUNNER.error_message(log, root, 'Ghi sổ theo dõi'), log.replace(str(root), '')[-6000:]) from e
        summary['thoi_gian'] = _vn_time()
        return summary, output.getvalue().replace(str(root), '')[-6000:], lambda session: TRACKING.apply_ledger(session, locality_id, book)
    return compute


def run(session_factory, store, job_id, claim, run_step=None):
    """Thực hiện việc `update_number` đã nhận (đúng lần nhận `lan_nhan`): đọc CSDL → áp quy tắc của Bước 5 → đưa ô đã đổi của sổ vào CSDL
    → báo xong; có lần lưu trong lúc chạy (`lai`) thì hẹn thêm một lượt. Hỏng thì báo lỗi. chay: hàm chạy script thay cho bản thật — đi
    đường cũ qua file (test; DUONG_CU=1 cũng đi đường đó). → 'xong' | 'loi'."""
    if run_step is None and os.environ.get(PATH_OLD) == '1':
        run_step = run_ledger_update
    with tempfile.TemporaryDirectory(prefix='banin_so_nen_') as temp_dir:
        root = Path(temp_dir)
        try:
            with session_factory() as session:
                job = session.get(MODELS.Job, job_id)
                ocr_session = session.get(MODELS.OcrSession, job.phien_ocr_id) if job.phien_ocr_id else None
                if ocr_session is None:
                    raise CannotRun('Việc ghi sổ theo dõi này không gắn với phiên OCR nào.')
                locality = session.get(MODELS.Locality, job.dia_ban_id)
                table = (job.tham_so or {}).get('bang') or STEP_RUNNER.TABLE_DEFAULT
                session_code, locality_id, ocr_session_id, queued_by = ocr_session.ma, locality.id, ocr_session.id, job.nguoi_tao_id
                compute = _file_round(session, root, ocr_session, locality, table, run_step) if run_step else _direct_round(session, root, ocr_session, locality, table)
                session.rollback()
            summary, clean_log, apply = compute()
            with session_factory.begin() as session:
                TRACKING.ledger_write_lock(session, locality_id)                       # Bước 5 ở làn kia có thể đang ghi cùng sổ
                HISTORY.set_job(session, queued_by)
                book = apply(session) if apply else None
                if book is not None:
                    if book['sua'] or book['them']:
                        AUDIT_LOG.write(session, None, 'cap_nhat', 'theo_doi', locality_id, after={**book, 'ra_soat': session_code}, locality_id=locality_id)
                        SYNC.emit(session, 'sua', 'theo_doi', locality_id, locality_id, {**book, 'ra_soat': session_code})
                job = JOBS.done(session, None, job_id, claim, {'tom_tat': summary, 'so_theo_doi': book, 'nhat_ky': clean_log})
                if (job.tham_so or {}).get('lai'):                 # có lần lưu sau khi lượt này đọc bảng: ghi thêm một lượt
                    JOBS.create(session, job.nguoi_tao_id, locality_id, JOB_KIND, {'bang': table}, ocr_session_id, job.khoa_trung, no_before=_after(BATCH_SECONDS))
            return 'xong'
        except CannotRun as e:
            message, error_log = str(e), e.log
        except ApiError:
            raise                                                 # mất việc (đã hủy / máy khác nhận): không ghi gì thêm
        except Exception:                                         # noqa: BLE001 — lỗi không lường: việc không được treo ở "đang làm"
            logger.exception('lỗi khi làm việc cap_nhat_so %s', job_id)
            message, error_log = 'Máy chủ gặp lỗi khi ghi sổ theo dõi — báo quản trị viên.', ''
        with session_factory.begin() as session:
            JOBS.report_error(session, None, job_id, claim, message, result={'nhat_ky': error_log} if error_log else None)
        return 'loi'
