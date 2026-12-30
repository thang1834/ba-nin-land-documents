"""Nhật ký kiểm toán: một dòng `nhat_ky` cho mỗi lần ghi, thêm vào CÙNG phiên (giao dịch) với thay đổi — thay đổi rollback thì dòng
nhật ký cũng mất, không có nhật ký cho thứ chưa xảy ra. `actor`: CurrentUser của yêu cầu (None khi lệnh quản trị chạy trên máy chủ).

Lượt xem ảnh / PDF giấy tờ (CCCD, GCN, đơn — BM-7, 28/11/2026): `ghi_xem`, gộp một dòng `xem_giay_to` cho mỗi (người, đối tượng, loại
giấy, giờ đồng hồ) — bảng chỉ thêm (trigger chặn sửa) nên không cộng số lượt, lượt đầu trong giờ ghi, các lượt sau trong giờ đó bỏ qua.
Câu ghi lỗi thì lượt xem trả 500 (chủ ý: không trả giấy tờ mà không để lại dấu). Bản Rust (rust/crates/may_chu/src/tep/kho.rs ghi_xem)
chạy đúng hai câu KHOA_XEM, CAU_XEM (bang_py.rs sinh từ đây)."""

import json
import re

from sqlalchemy import text

from trung_tam import mo_hinh as M

# Hai câu, cùng giao dịch của yêu cầu. KHOA_XEM ($1 người, $2 loại đối tượng, $3 id đối tượng, $4 loại giấy): khóa tư vấn của đúng bộ đó,
# giữ tới hết giao dịch — lượt cùng lúc (trang Tiếp nhận tải mọi trang của hồ sơ một lần) chờ lượt trước commit. CAU_XEM ($1 người, $2
# thiết bị, $3 địa bàn, $4 loại đối tượng, $5 id đối tượng, $6 `sau` (JSON chữ), $7 loại giấy) là câu SAU nên chụp ảnh dữ liệu sau khi có
# khóa (READ COMMITTED): thấy dòng lượt trước vừa commit → đã có dòng của đúng người + đối tượng + loại giấy từ đầu giờ này thì không thêm.
KEY_VIEW = ("SELECT pg_advisory_xact_lock(hashtextextended(concat_ws(':', 'xem_giay_to', CAST($1 AS bigint), CAST($2 AS text), "
            "CAST($3 AS text), CAST($4 AS text)), 0))")
MESSAGE_VIEW = (
    "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau) "
    "SELECT CAST($1 AS bigint), CAST($2 AS bigint), CAST($3 AS bigint), 'xem_giay_to', CAST($4 AS text), CAST($5 AS text), 'null'::jsonb, "
    "CAST($6 AS jsonb) "
    "WHERE NOT EXISTS (SELECT 1 FROM nhat_ky WHERE nguoi_dung_id = CAST($1 AS bigint) AND luc >= date_trunc('hour', now()) "
    "AND hanh_dong = 'xem_giay_to' AND doi_tuong = CAST($4 AS text) AND doi_tuong_id = CAST($5 AS text) AND sau ->> 'giay' = CAST($7 AS text))")
_VIEW_LOCK, _VIEW_INSERT = (text(re.sub(r'\$(\d)', r':p\1', sql)) for sql in (KEY_VIEW, MESSAGE_VIEW))


def snapshot(record, columns):
    """{cột: giá trị} của bản ghi — phần trước / sau ghi vào nhật ký (chỉ cột nghiệp vụ, không cột băm / bí mật)."""
    return {c: getattr(record, c) for c in columns}


def write(session, actor, action, target, target_id=None, before=None, after=None, locality_id=None):
    session.add(M.AuditLog(nguoi_dung_id=actor.user.id if actor else None, thiet_bi_id=actor.device.id if actor else None,
                       dia_ban_id=locality_id, hanh_dong=action, doi_tuong=target,
                       doi_tuong_id=None if target_id is None else str(target_id), truoc=before, sau=after))


def write_view(session, actor, target, target_id, paper, locality_id, ma=None):
    """Một lượt xem giấy tờ `paper` (chữ người đọc: "PDF đơn", "Mặt trước CCCD", "Ảnh trang GCN"…) của đối tượng — chỉ id, mã hồ sơ / đơn
    (`ma`), không họ tên / số giấy; gọi ngay trước khi trả tệp (lượt lỗi không ghi)."""
    after = {'giay': paper, **({'ma': ma} if ma else {})}
    session.execute(_VIEW_LOCK, {'p1': actor.user.id, 'p2': target, 'p3': str(target_id), 'p4': paper})
    session.execute(_VIEW_INSERT, {'p1': actor.user.id, 'p2': actor.device.id, 'p3': locality_id, 'p4': target, 'p5': str(target_id),
                             'p6': json.dumps(after, ensure_ascii=False), 'p7': paper})
