"""Thư mục tạm của việc máy thợ trong kho tệp: <kho>/.viec_tam/<2>/<2>/<sha256> (02/12/2026 — người dùng chốt, docs/bao-mat-luu-tru.md mục
6). Ảnh Phiếu kê thửa mà bản Rust của POST /dia-ban/{id}/nhap-don/phieu-ke-thua/doc nhận để xếp việc `doc_phieu` cho máy thợ nằm ở đây
tới khi máy thợ đọc xong — không vào kho tệp thường: thư mục chấm thì `kho_drive dong-bo` (Drive) bỏ qua; sao lưu kho tệp và bản sao thứ
hai của máy quản trị chỉ lấy <2>/<2>/<sha> ở gốc kho nên cũng không lấy (tệp ở đây sâu bốn tầng). GET /tho/tep/{sha256} tìm thêm ở đây cho tệp của một việc `doc_phieu` đang làm (routers/tho.tai_tep).

Dọn (bản Rust: rust/crates/may_chu/src/viec_tam.rs — cùng quy tắc, đổi thì đổi cả hai): tuyến báo xong của máy thợ xóa tệp của việc
ngay; lượt quét của máy làm việc máy chủ (lam_viec.quet, mỗi phút) đặt `loi` cho việc `doc_phieu` chờ / đang làm quá GIU_GIAY (không
máy thợ nào nhận, hay máy thợ treo) rồi xóa mọi tệp không thuộc việc `doc_phieu` đang chờ / đang làm mà đã nằm quá MOI_GIAY giây."""

import os
import re
import stat
import time
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select, text

from trung_tam import mo_hinh as M
from trung_tam import viec as V

FOLDER = '.viec_tam'
KIND = 'doc_phieu'
KEEP_SECONDS = 3600
EACH_SECOND = 120
OVERTIME_MESSAGE = 'Quá 1 giờ chưa đọc xong phiếu (chưa có máy thợ nhận, hoặc máy thợ đọc quá lâu) — chọn ảnh đọc lại, hoặc gõ tay Tờ / Thửa.'
_SHA = re.compile(r'[0-9a-f]{64}')
SQL_IN_USE = text("SELECT DISTINCT jsonb_array_elements_text(tham_so->'tep') FROM viec "
                     "WHERE loai = 'doc_phieu' AND trang_thai IN ('cho', 'dang_lam') AND jsonb_typeof(tham_so->'tep') = 'array'")
# Máy thợ `:t` giữ tệp `:s` CHỈ qua việc doc_phieu (không qua việc loại khác) → tệp chỉ phát từ thư mục tạm, không bao giờ từ kho tệp
# thường (kiểm chéo #975: sha của việc đọc phiếu không mở được ảnh trong kho)
SQL_TICKET_ONLY = text("SELECT bool_or(v.loai = 'doc_phieu') AND NOT bool_or(v.loai <> 'doc_phieu') FROM viec_tep vt JOIN viec v ON v.id = vt.viec_id "
                     "WHERE vt.sha256 = :s AND v.thiet_bi_nhan_id = :t AND v.trang_thai = 'dang_lam' AND v.han_thue > now()")
SQL_OF_JOB = text("SELECT EXISTS (SELECT 1 FROM viec_tep vt JOIN viec v ON v.id = vt.viec_id "
                    "WHERE vt.sha256 = :s AND v.loai = 'doc_phieu' AND v.trang_thai = 'dang_lam')")


def path(root, sha):
    """<goc>/.viec_tam/<2>/<2>/<sha>; sha sai dạng → None."""
    return Path(root) / FOLDER / sha[:2] / sha[2:4] / sha if _SHA.fullmatch(sha or '') else None


def job_file(session, root, sha):
    """Đường dẫn tệp `sha` trong thư mục tạm nếu nó thuộc một việc `doc_phieu` đang làm và có trên đĩa, không thì None."""
    p = path(root, sha)
    if p is None or not p.is_file() or p.is_symlink() or not session.execute(SQL_OF_JOB, {'s': sha}).scalar():
        return None
    return p


def only_via_form(session, device_id, sha):
    """Máy thợ `device_id` giữ tệp `sha` chỉ qua việc doc_phieu đang làm → True (GET /tho/tep chỉ phát từ thư mục tạm)."""
    return bool(session.execute(SQL_TICKET_ONLY, {'s': sha, 't': device_id}).scalar())


def out_of_time(session):
    """Việc `doc_phieu` chờ / đang làm quá GIU_GIAY tính từ lúc tạo (không máy thợ nào nhận, hay máy thợ treo giữa lúc đọc — RapidOCR
    chưa có trần thời gian) → `loi` (CAU_QUA_GIO) kèm sự kiện `viec`; máy đang giữ báo về sau nhận 409 mat_viec. Dòng đang bị khóa bỏ
    qua → số việc."""
    jobs = session.execute(select(M.Job).where(M.Job.loai == KIND, M.Job.trang_thai.in_(V.OPEN),
                                             M.Job.tao_luc < func.now() - timedelta(seconds=KEEP_SECONDS))
                        .order_by(M.Job.id).with_for_update(skip_locked=True)).scalars().all()
    for job in jobs:
        job.trang_thai, job.xong_luc, job.han_thue, job.loi = 'loi', func.now(), None, OVERTIME_MESSAGE
        V._emit(session, job)
    return len(jobs)


def clean_file(root, keep, now=None):
    """Xóa mọi tệp <2>/<2>/<sha> của thư mục tạm không có trong `keep` mà giờ sửa cũ hơn MOI_GIAY giây → số tệp đã xóa. Tên lạ, liên kết,
    thư mục bỏ qua; xóa không được thì lượt sau."""
    now = time.time() if now is None else now
    removed = 0
    for p in (Path(root) / FOLDER).glob('*/*/*'):
        try:
            info = os.lstat(p)
        except OSError:
            continue
        if not _SHA.fullmatch(p.name) or not stat.S_ISREG(info.st_mode) or p.name in keep or now - info.st_mtime < EACH_SECOND:
            continue
        try:
            p.unlink()
            removed += 1
        except OSError:
            pass
    return removed


def clean(session_factory, root):
    """Lượt dọn của máy làm việc: het_gio trong một giao dịch, rồi don_tep (root None — chưa đặt kho tệp — thì chỉ het_gio) → số việc
    đã đặt lỗi."""
    with session_factory.begin() as p:
        count = out_of_time(p)
        keep = {row[0] for row in p.execute(SQL_IN_USE)}
    if root is not None:
        clean_file(root, keep)
    return count
