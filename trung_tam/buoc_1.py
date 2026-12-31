"""Bước 1 trên máy chủ trung tâm (18/11/2026 — người dùng: "chạy bước 1 này giữ nguyên như đang có local đi chứ không có máy thợ gì hết"):
việc `buoc_1` mà trang Chạy bước Excel của bản web xếp (POST /api/v1/dia-ban/{id}/buoc-1) do máy làm việc của máy chủ
(`python -m trung_tam.lam_viec`) nhận và chạy ngay — không qua máy thợ. Bước 1 chỉ đọc / ghi Excel (openpyxl, LibreOffice tính lại công
thức), không OCR, nên chạy được trên máy chủ.

Cùng kế hoạch với lúc còn chạy ở máy thợ (may_tho.ke_hoach / dung_goi_buoc): vùng tạm <gốc>/data/<tỉnh>/<xã>/ có dia_ban.json, thon.json,
Biểu 1 dựng lại từ bảng da_lam (bo_chay.dung_dia_ban) + các file của kế hoạch chép từ kho tệp (file TDP mới / cũ / đã xử lý, kết quả cũ
của phiên, nhật ký quy chủ của bản đồ); chạy scripts/1_process_land_data.py KHÔNG ĐỔI (GTDD_DATA_ROOT trỏ vào vùng tạm); file mới / đổi
trong dot/<phiên>/phan_loai/ vào kho tệp + cây tệp của địa bàn bằng may_tho.ap_ket_qua_tep (file trên máy chủ bị thay trong lúc chạy thì
kết quả sang tên xung đột) — Bước 1 phân loại thì ghi bảng phan_loai_thua (trang Tiến độ, Bản đồ) và xếp Bước 2, như trước.

Nhật ký của script gửi dần vào viec.nhat_ky_truc_tiep mỗi LOG_FLUSH_INTERVAL_SECONDS giây (may_tho.ghi_nhat_ky_truc_tiep, kiêm gia hạn) — trang xem
bằng LogView như khối Log của trang trên máy. Việc bị hủy (gia hạn nhận 409 mat_viec) → dừng script cả nhóm tiến trình (LibreOffice con),
không ghi gì. Vùng tạm xóa khi việc kết thúc."""

import fnmatch
import logging
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from trung_tam import bo_chay as STEP_RUNNER
from trung_tam import lich_su as HISTORY
from trung_tam import may_tho as WORKER
from trung_tam import mo_hinh as MODELS
from trung_tam import so_sach as BOOKS
from trung_tam import viec as JOBS
from trung_tam.bo_chay import CannotRun as CannotRun
from trung_tam.kho_tep import NoFile as MissingFile
from trung_tam.kho_tep import hash_file as hash_file
from trung_tam.loi import ApiError as ApiError

JOB_KIND = WORKER.KIND_STEP1
SCRIPT_TIMEOUT_SECONDS = 1800                       # giây — Bước 1 một TDP thường dưới vài phút (tính lại công thức bằng LibreOffice)
LOG_FLUSH_INTERVAL_SECONDS = 3                        # giây giữa hai lần gửi nhật ký / gia hạn
LEASE_SECONDS = 600
MAX_LOG_CHARS_KEPT = 6000                      # ký tự nhật ký cuối giữ trong ket_qua (= trung_tam/tho.GIU_NHAT_KY của máy thợ)
RUNNING_MESSAGE = 'Máy chủ đang chạy Bước 1'
logger = logging.getLogger('trung_tam.buoc_1')


def build_temp_area(session, store, root, job):
    """Vùng tạm của việc `job` dưới `root`: gói như máy thợ nhận (may_tho.dung_goi_buoc) rồi chép các file của kế hoạch từ kho tệp vào
    đúng chỗ → nội dung _tho.json (script, doi_so, day, bo_qua, thu_muc_dia_ban, truoc…)."""
    plan = WORKER.build_step_package(session, job, root)
    for file_entry in plan['tep']:
        destination = root / file_entry['duong']
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            source = store.open_file(file_entry['sha256'])
        except MissingFile:
            raise CannotRun(f'Máy chủ thiếu tệp {destination.name} của địa bàn — đưa file đó lên lại rồi chạy lại Bước 1.') from None
        shutil.copyfile(source, destination)          # chép, không liên kết: script ghi đè kết quả cũ của phiên, kho tệp không được đổi
    return plan


def _stop_process_tree(process):
    """Dừng script và mọi tiến trình con (LibreOffice) của nó."""
    if process.poll() is not None:
        return
    if sys.platform == 'win32':
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(process.pid)], capture_output=True)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            process.kill()


def run_step1(root, plan, send_log):
    """Chạy scripts/<plan.script> + đối số của kế hoạch (DAT → thư mục địa bàn trong vùng tạm) → (mã thoát, toàn bộ chữ script in ra).
    send_log(dòng mới, số thứ tự dòng đầu) mỗi LOG_FLUSH_INTERVAL_SECONDS giây (không có dòng mới thì send_log([], …) — chỉ gia hạn); send_log ném (việc bị hủy) →
    dừng script rồi ném tiếp."""
    config, _, _ = BOOKS.error()
    locality_dir = str(root / plan['thu_muc_dia_ban'])
    import lenh_rust as RUST_COMMAND                       # BANIN_LENH_RUST có buoc-1: lệnh Rust `banin buoc-1` (mặc định Python)
    command = RUST_COMMAND.command(STEP_RUNNER.PROJECT_ROOT / 'scripts' / plan['script'], [argument.replace(WORKER.LOCALITY_PLACEHOLDER, locality_dir) for argument in plan['doi_so']])
    env = {**os.environ, config.DATA_ROOT_ENV: str(root), 'GTDD_DIA_BAN': plan['ma_dia_ban'], 'PYTHONIOENCODING': 'utf-8',
           config.STORE_BACKEND_ENV: 'local', 'PYTHONUNBUFFERED': '1'}
    spawn_options = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == 'win32' else {'start_new_session': True}
    process = subprocess.Popen(command, env=env, cwd=str(STEP_RUNNER.PROJECT_ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding='utf-8', errors='replace', **spawn_options)
    lines = []

    def read_output():
        for line in process.stdout:
            lines.append(line)
    reader_thread = threading.Thread(target=read_output, daemon=True)
    reader_thread.start()
    started_at, sent_count = time.monotonic(), 0
    try:
        while True:
            try:
                process.wait(timeout=LOG_FLUSH_INTERVAL_SECONDS)
                reader_thread.join(timeout=30)
                finished = True
            except subprocess.TimeoutExpired:
                finished = False
                if time.monotonic() - started_at > SCRIPT_TIMEOUT_SECONDS:
                    _stop_process_tree(process)
                    process.wait()
                    reader_thread.join(timeout=30)
                    lines.append(f'\n✗ Bước 1 chạy quá {SCRIPT_TIMEOUT_SECONDS // 60} phút — đã dừng.\n')
                    return 124, ''.join(lines)
            line_count = len(lines)
            send_log(lines[sent_count:line_count], sent_count + 1)
            sent_count = line_count
            if finished:
                return process.returncode, ''.join(lines)
    except BaseException:
        _stop_process_tree(process)
        raise


def collect_result_files(root, plan):
    """File mới / đổi (so với sha256 lúc kéo) trong phạm vi đẩy của kế hoạch → [(đường dẫn trong địa bàn, file trong vùng tạm)] — cùng
    cách chọn với máy thợ (trung_tam/tho.lam_buoc): bỏ file tạm, file ẩn, ~$ của Excel và mẫu bo_qua."""
    locality_dir = root / plan['thu_muc_dia_ban']
    results = []
    for prefix in plan['day']:
        push_root = locality_dir / prefix
        for path in sorted(push_root.rglob('*')) if push_root.is_dir() else ():
            if not path.is_file() or path.suffix.lower() in ('.tmp', '.tam') or path.name.startswith(('~$', '.')):
                continue
            relative_path = path.relative_to(locality_dir).as_posix()
            if any(fnmatch.fnmatch(relative_path, pattern) for pattern in plan.get('bo_qua') or ()):
                continue
            if plan['truoc'].get(relative_path) != hash_file(path)[0]:
                results.append((relative_path, path))
    return results


def run(session_factory, store, job_id, claim, run_step=None):
    """Thực hiện việc `buoc_1` đã nhận (đúng lần nhận `claim`): dựng vùng tạm → chạy Bước 1 (nhật ký gửi dần) → file kết quả vào kho
    tệp + cây tệp, bảng phan_loai_thua, xếp Bước 2 → báo xong; script lỗi mà không ra file nào thì báo lỗi kèm câu cho người dùng (script
    lỗi mà vẫn ra file: xong kèm `canh_bao`, như máy thợ). → 'xong' | 'loi'."""
    run_step = run_step or run_step1
    with tempfile.TemporaryDirectory(prefix='banin_buoc1_') as temp_dir:
        root = Path(temp_dir)
        strip_prefixes = []                                                  # đường dẫn trong vùng tạm → tính từ thư mục địa bàn ("dau_vao/excel/…")

        def strip_paths(text):
            for prefix in strip_prefixes:
                text = text.replace(prefix, '')
            return text

        def send_log(new_lines, first_line):
            with session_factory.begin() as session:
                WORKER.write_log_direct(session, None, job_id, claim, first_line, [strip_paths(line.rstrip('\r\n')) for line in new_lines], LEASE_SECONDS,
                                         notice=RUNNING_MESSAGE)
        try:
            started_at = time.monotonic()
            with session_factory() as session:
                job = session.get(MODELS.Job, job_id)
                creator_id = job.nguoi_tao_id
                plan = build_temp_area(session, store, root, job)
                session.rollback()                                     # nhả kết nối CSDL trong lúc script chạy
            for relative_path in (root / plan['thu_muc_dia_ban'], root):
                for variant in dict.fromkeys((str(relative_path), relative_path.as_posix())):
                    strip_prefixes.extend((variant + '\\', variant + '/', variant))
            send_log([], 1)
            exit_code, log = run_step(root, plan, send_log)
            trimmed_log = strip_paths(log or '')[-MAX_LOG_CHARS_KEPT:]
            result_files = collect_result_files(root, plan)
            if exit_code != 0 and not result_files:
                with session_factory.begin() as session:
                    JOBS.report_error(session, None, job_id, claim, STEP_RUNNER.error_message(log, root, 'Bước 1'),
                              result={'nhat_ky': trimmed_log, 'ma_thoat': exit_code, 'dong_loi': WORKER.log_summary(trimmed_log)['dong_loi']})
                return 'loi'
            files = []
            for relative_path, path in result_files:
                sha256, size, _ = store.import_file(path)
                files.append((relative_path, sha256, size, plan['truoc'].get(relative_path)))
            with session_factory.begin() as session:
                HISTORY.set_job(session, creator_id)
                WORKER.apply_file_result(session, None, job_id, claim, files, {
                    'ma_thoat': exit_code, 'canh_bao': STEP_RUNNER.error_message(log, root, 'Bước 1') if exit_code else '', 'nhat_ky': trimmed_log,
                    'giay': round(time.monotonic() - started_at)}, store)
            return 'xong'
        except CannotRun as error:
            message, error_log = str(error), error.log
        except ApiError:
            raise                                                 # mất việc (đã hủy / hết hạn thuê): không ghi gì thêm
        except Exception:                                         # noqa: BLE001 — lỗi không lường: việc không được treo ở "đang làm"
            logger.exception('lỗi khi làm việc buoc_1 %s', job_id)
            message, error_log = 'Máy chủ gặp lỗi khi chạy Bước 1 — báo quản trị viên.', ''
        with session_factory.begin() as session:
            JOBS.report_error(session, None, job_id, claim, message, result={'nhat_ky': error_log} if error_log else None)
        return 'loi'
