"""Bước 2 trên máy chủ trung tâm: thêm thửa của một phiên Bước 1 vào sổ theo dõi trong CSDL (bảng theo_doi_thua) — thay cho việc chạy
Bước 2 ở máy quản trị rồi nhập đè cả sổ (`nhap-so-theo-doi --ghi-de` xóa mọi ô người khác đã sửa trên máy chủ).

Cùng cách với Bước 5 (trung_tam/bo_chay.py): dựng một VÙNG TẠM có đúng thứ scripts/2_gcn_tracker.py đọc rồi chạy script đó KHÔNG ĐỔI
(GTDD_DATA_ROOT trỏ vào vùng tạm) — đọc bốn sheet nguồn, bỏ dòng thiếu / lặp khóa, ghép với sổ đang có, ghi "Xung đột nguồn" vẫn là mã
của Bước 2.

Vùng tạm <gốc>/data/<tỉnh>/<xã>/:
  dia_ban.json, thon.json                  như Bước 5 (bo_chay.dung_dia_ban)
  dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx  bản đang có trong cây tệp của địa bàn (trung_tam/tep_dia_ban.py — việc Bước 1 của máy thợ
                                           ghi vào, hoặc `day_len --tep dot/<phiên>/phan_loai`)
  theo_doi/THEO_DOI_GCN.xlsx                sổ dựng lại từ CSDL (theo_doi.dung_file); địa bàn chưa có sổ thì Bước 2 tạo sổ mới

Xong thì theo_doi.ap_tu_file đưa về CSDL ĐÚNG hai thứ Bước 2 được làm với sổ: thửa mới (nối cuối sheet THEO DÕI) và ô COLUMN_FILL còn
trống của dòng cũ (xã / tờ-thửa 3 cấp). Cột vàng và mọi ô khác của dòng cũ không
đụng tới, nên người đang sửa sổ trong lúc Bước 2 chạy không mất gì. Sheet "Xung đột nguồn" không lưu thành bảng: số dòng + 200 dòng
đầu nằm ở `ket_qua.xung_dot` của việc.

Việc `buoc_2` KHÔNG do người bấm: máy chủ tự xếp (xep) ngay khi việc Bước 1 phân loại của máy thợ báo xong (may_tho.ap_ket_qua_tep —
người dùng chốt 16/11/2026 "bước 1 có kết quả thì cứ chạy luôn bước 2"), rồi máy làm việc của máy chủ (`python -m trung_tam.lam_viec`)
thực hiện bằng lam() — không cần máy quản trị."""

import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import openpyxl
from sqlalchemy import select

from trung_tam import bo_chay, dong_bo, lich_su, nhat_ky
from trung_tam import mo_hinh as MODELS
from trung_tam import so_sach as BOOKS
from trung_tam import tep_dia_ban as LOCALITY_FILES
from trung_tam import theo_doi as TRACKING
from trung_tam import viec as JOBS
from trung_tam.bo_chay import CannotRun
from trung_tam.kho_tep import NoFile
from trung_tam.loi import ApiError

JOB_KIND = 'buoc_2'
SCRIPT_TIMEOUT_SECONDS = 1500
MAX_CONFLICT_ROWS_KEPT = 200
logger = logging.getLogger('trung_tam.buoc_2')


def source_path(batch):
    """Đường dẫn của danh sách phân loại phiên `batch` trong cây tệp của địa bàn."""
    config, _, _ = BOOKS.error()
    return f'dot/{batch}/phan_loai/{config.CLASSIFICATION_FILE}'


def arrange(session, creator_id, locality_id, batch):
    """Xếp việc Bước 2 cho phiên Bước 1 `batch` (đã có danh sách phân loại trong cây tệp) → (Viec, True khi vừa xếp). Phiên đã có việc
    Bước 2 đang CHỜ → (việc đó, False): nó chưa đọc gì, lúc chạy sẽ đọc bản danh sách mới nhất. Việc của phiên đang CHẠY (có thể đã đọc
    bản cũ) hay việc của phiên khác thì vẫn xếp thêm — không khóa trùng: máy làm việc của máy chủ làm lần lượt, ap_tu_file không thêm
    một thửa hai lần."""
    waiting = session.execute(select(MODELS.Job).where(MODELS.Job.dia_ban_id == locality_id, MODELS.Job.loai == JOB_KIND, MODELS.Job.trang_thai == 'cho',
                                             MODELS.Job.tham_so['dot'].astext == batch).order_by(MODELS.Job.id).limit(1)).scalar()
    if waiting is not None:
        return waiting, False
    return JOBS.create(session, creator_id, locality_id, JOB_KIND, {'dot': batch}), True


# ------------------------------------------------------------------------------------------------------------ vùng tạm + chạy script
def _build_workspace(session, store, root, locality, batch):
    """Dựng cây data/ của Bước 2 dưới `root` → (file nguồn, file sổ, bản sổ lúc dựng {(tab, Mã tờ-thửa): dòng} | None khi chưa có sổ)."""
    config, _, _ = BOOKS.error()
    file_entry = LOCALITY_FILES.one_file(session, locality.id, source_path(batch))
    if file_entry is None:
        raise CannotRun('Máy chủ không còn danh sách phân loại — chạy Bước 1 chế độ Phân loại rồi chạy lại.')
    try:
        stored_path = store.open_file(file_entry[1])
    except NoFile:
        raise CannotRun('Máy chủ thiếu tệp danh sách phân loại — quản trị viên đưa file lên lại.') from None
    dirs = bo_chay.build_locality(session, root, locality)
    source = config.batch_folder(batch, batch_dir=dirs['BATCH_DIR'])['CLASSIFICATION'] / config.CLASSIFICATION_FILE
    source.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(stored_path, source)
    tracker_path = Path(dirs['TRACKING_PATH'])
    return source, tracker_path, TRACKING.build_file(session, locality.id, tracker_path)


def run_step2(root, locality_code, source):
    """Chạy scripts/2_gcn_tracker.py trên vùng tạm → (mã thoát, toàn bộ chữ script in ra)."""
    config, _, _ = BOOKS.error()
    import lenh_rust                       # BANIN_LENH_RUST có buoc-2: lệnh Rust `banin buoc-2` (mặc định Python)
    command = lenh_rust.command(bo_chay.PROJECT_ROOT / 'scripts' / '2_gcn_tracker.py', ['--input', str(source)])
    env = {**os.environ, config.DATA_ROOT_ENV: str(root), 'GTDD_DIA_BAN': locality_code, 'PYTHONIOENCODING': 'utf-8', config.STORE_BACKEND_ENV: 'local'}
    try:
        process = subprocess.run(command, env=env, cwd=str(bo_chay.PROJECT_ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace',
                           timeout=SCRIPT_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired as error:
        return 124, (error.stdout or '') + f'\n✗ Bước 2 chạy quá {SCRIPT_TIMEOUT_SECONDS // 60} phút — đã dừng.'
    return process.returncode, (process.stdout or '') + (process.stderr or '')


def read_conflict(tracker_path):
    """Sheet "Xung đột nguồn" của file sổ Bước 2 vừa ghi → {'tong', 'khong_con_trong_nguon', 'cot', 'dong'}: `dong` là MAX_CONFLICT_ROWS_KEPT
    dòng đầu, mỗi dòng theo thứ tự `cot` (CONFLICT_COLUMNS của Bước 2). Thửa không còn trong nguồn (thửa của phiên Bước 1 khác, thửa đã
    thu hồi…) đếm riêng — địa bàn chạy Bước 1 nhiều phiên thì phần lớn dòng là loại này."""
    _, tracker = TRACKING.error()
    result = {'tong': 0, 'khong_con_trong_nguon': 0, 'cot': list(tracker.CONFLICT_COLUMNS), 'dong': []}
    workbook = openpyxl.load_workbook(tracker_path, read_only=True)
    try:
        if tracker.CONFLICT_SHEET not in workbook.sheetnames:
            return result
        for row in workbook[tracker.CONFLICT_SHEET].iter_rows(min_row=2, max_col=len(tracker.CONFLICT_COLUMNS), values_only=True):
            if not any(value not in (None, '') for value in row):
                continue
            result['tong'] += 1
            result['khong_con_trong_nguon'] += row[1] == '(dòng)'
            if len(result['dong']) < MAX_CONFLICT_ROWS_KEPT:
                result['dong'].append(['' if value is None else str(value) for value in row])
    finally:
        workbook.close()
    return result


# ------------------------------------------------------------------------------------------------------------ làm một việc
def run(session_factory, store, job_id, claim, run_step=None):
    """Thực hiện việc `buoc_2` đã nhận (đúng lần nhận `claim`): dựng vùng tạm → chạy Bước 2 → đưa thửa mới + ô vừa điền vào CSDL →
    báo xong; hỏng thì báo lỗi kèm câu cho người dùng. Vùng tạm xóa khi xong. → 'xong' | 'loi'."""
    run_step = run_step or run_step2
    _, tracker = TRACKING.error()
    with tempfile.TemporaryDirectory(prefix='banin_buoc2_') as temp_dir:
        root = Path(temp_dir)
        try:
            with session_factory() as session:
                job = session.get(MODELS.Job, job_id)
                locality = session.get(MODELS.Locality, job.dia_ban_id)
                batch, locality_code, locality_id, creator_id = (job.tham_so or {}).get('dot') or '', locality.ma, locality.id, job.nguoi_tao_id
                source, tracker_path, tracker_before = _build_workspace(session, store, root, locality, batch)
                session.rollback()
            exit_code, log = run_step(root, locality_code, source)
            clean_log = (log or '').replace(str(root), '')[-6000:]
            if exit_code != 0:
                raise CannotRun(bo_chay.error_message(log, root, 'Bước 2'), clean_log)
            if not tracker_path.is_file():
                raise CannotRun('Bước 2 chạy xong nhưng không thấy sổ theo dõi — báo quản trị viên xem nhật ký của việc.', clean_log)
            conflicts = read_conflict(tracker_path)
            with session_factory.begin() as session:
                TRACKING.ledger_write_lock(session, locality_id)                       # Bước 5 / ghi sổ nền ở làn kia có thể đang ghi cùng sổ
                lich_su.set_job(session, creator_id, remove_add=True)         # thửa thêm hàng loạt: không ghi từng dòng thêm vào lịch sử
                result = TRACKING.apply_from_file(session, locality_id, tracker_path, tracker_before or {}, only_column=tracker.COLUMN_FILL)
                lich_su.set(session, remove_add=False)
                summary = {**result, 'buoc_2': batch, 'so_moi': tracker_before is None, 'xung_dot': conflicts['tong']}
                if result['sua'] or result['them']:
                    nhat_ky.write(session, None, 'cap_nhat', 'theo_doi', locality_id, after=summary, locality_id=locality_id)
                    dong_bo.emit(session, 'sua', 'theo_doi', locality_id, locality_id, summary)
                JOBS.done(session, None, job_id, claim, {'so_theo_doi': {**result, 'so_moi': tracker_before is None}, 'xung_dot': conflicts, 'nhat_ky': clean_log})
            return 'xong'
        except CannotRun as error:
            message, error_log = str(error), error.log
        except ApiError:
            raise                                                 # mất việc (đã hủy / máy khác nhận): không ghi gì thêm
        except Exception:                                         # noqa: BLE001 — lỗi không lường: việc không được treo ở "đang làm"
            logger.exception('lỗi khi làm việc buoc_2 %s', job_id)
            message, error_log = 'Máy chủ gặp lỗi khi chạy Bước 2 — báo quản trị viên.', ''
        with session_factory.begin() as session:
            JOBS.report_error(session, None, job_id, claim, message, result={'nhat_ky': error_log} if error_log else None)
        return 'loi'
