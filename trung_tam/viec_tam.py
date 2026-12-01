"""Thư mục tạm của việc máy thợ trong kho tệp: <kho>/.viec_tam/<2>/<2>/<sha256> (02/12/2026 — người dùng chốt, docs/bao-mat-luu-tru.md mục
6). Ảnh Phiếu kê thửa mà bản Rust của POST /dia-ban/{id}/nhap-don/phieu-ke-thua/doc nhận để xếp việc `doc_phieu` cho máy thợ nằm ở đây
tới khi máy thợ đọc xong — không vào kho tệp thường: thư mục chấm thì `kho_drive dong-bo` (Drive), sao lưu kho tệp và bản sao thứ hai
của máy quản trị đều bỏ qua. GET /tho/tep/{sha256} tìm thêm ở đây cho tệp của một việc `doc_phieu` đang làm (routers/tho.tai_tep).

Dọn (bản Rust: rust/crates/may_chu/src/viec_tam.rs — cùng quy tắc, đổi thì đổi cả hai): tuyến báo xong của máy thợ xóa tệp của việc
ngay; lượt quét của máy làm việc máy chủ (lam_viec.quet, mỗi phút) đặt `loi` cho việc `doc_phieu` chờ quá GIU_GIAY (không máy thợ nào
nhận) rồi xóa mọi tệp không thuộc việc `doc_phieu` đang chờ / đang làm mà đã nằm quá MOI_GIAY giây."""

import os
import re
import stat
import time
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select, text

from trung_tam import mo_hinh as M
from trung_tam import viec as V

THU_MUC = '.viec_tam'
LOAI = 'doc_phieu'
GIU_GIAY = 3600
MOI_GIAY = 120
CAU_QUA_GIO = 'Quá 1 giờ chưa có máy thợ nhận đọc phiếu — chọn ảnh đọc lại, hoặc gõ tay Tờ / Thửa.'
_SHA = re.compile(r'[0-9a-f]{64}')
SQL_DANG_DUNG = text("SELECT DISTINCT jsonb_array_elements_text(tham_so->'tep') FROM viec "
                     "WHERE loai = 'doc_phieu' AND trang_thai IN ('cho', 'dang_lam') AND jsonb_typeof(tham_so->'tep') = 'array'")
SQL_CUA_VIEC = text("SELECT EXISTS (SELECT 1 FROM viec_tep vt JOIN viec v ON v.id = vt.viec_id "
                    "WHERE vt.sha256 = :s AND v.loai = 'doc_phieu' AND v.trang_thai = 'dang_lam')")


def duong(goc, sha):
    """<goc>/.viec_tam/<2>/<2>/<sha>; sha sai dạng → None."""
    return Path(goc) / THU_MUC / sha[:2] / sha[2:4] / sha if _SHA.fullmatch(sha or '') else None


def tep_cua_viec(phien, goc, sha):
    """Đường dẫn tệp `sha` trong thư mục tạm nếu nó thuộc một việc `doc_phieu` đang làm và có trên đĩa, không thì None."""
    p = duong(goc, sha)
    if p is None or not p.is_file() or p.is_symlink() or not phien.execute(SQL_CUA_VIEC, {'s': sha}).scalar():
        return None
    return p


def het_gio(phien):
    """Việc `doc_phieu` chờ quá GIU_GIAY → `loi` (CAU_QUA_GIO) kèm sự kiện `viec`; dòng đang bị khóa bỏ qua → số việc."""
    cac = phien.execute(select(M.Viec).where(M.Viec.loai == LOAI, M.Viec.trang_thai == 'cho',
                                             M.Viec.tao_luc < func.now() - timedelta(seconds=GIU_GIAY))
                        .order_by(M.Viec.id).with_for_update(skip_locked=True)).scalars().all()
    for v in cac:
        v.trang_thai, v.xong_luc, v.han_thue, v.loi = 'loi', func.now(), None, CAU_QUA_GIO
        V._phat(phien, v)
    return len(cac)


def don_tep(goc, giu, bay_gio=None):
    """Xóa mọi tệp <2>/<2>/<sha> của thư mục tạm không có trong `giu` mà giờ sửa cũ hơn MOI_GIAY giây → số tệp đã xóa. Tên lạ, liên kết,
    thư mục bỏ qua; xóa không được thì lượt sau."""
    bay_gio = time.time() if bay_gio is None else bay_gio
    so = 0
    for p in (Path(goc) / THU_MUC).glob('*/*/*'):
        try:
            st = os.lstat(p)
        except OSError:
            continue
        if not _SHA.fullmatch(p.name) or not stat.S_ISREG(st.st_mode) or p.name in giu or bay_gio - st.st_mtime < MOI_GIAY:
            continue
        try:
            p.unlink()
            so += 1
        except OSError:
            pass
    return so


def don(nha_may, goc):
    """Lượt dọn của máy làm việc: het_gio trong một giao dịch, rồi don_tep (goc None — chưa đặt kho tệp — thì chỉ het_gio) → số việc
    đã đặt lỗi."""
    with nha_may.begin() as p:
        n = het_gio(p)
        giu = {r[0] for r in p.execute(SQL_DANG_DUNG)}
    if goc is not None:
        don_tep(goc, giu)
    return n
