"""Nhật ký kiểm toán: một dòng `nhat_ky` cho mỗi lần ghi, thêm vào CÙNG phiên (giao dịch) với thay đổi — thay đổi rollback thì dòng
nhật ký cũng mất, không có nhật ký cho thứ chưa xảy ra. `ai`: NguoiHienTai của yêu cầu (None khi lệnh quản trị chạy trên máy chủ).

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
KHOA_XEM = ("SELECT pg_advisory_xact_lock(hashtextextended(concat_ws(':', 'xem_giay_to', CAST($1 AS bigint), CAST($2 AS text), "
            "CAST($3 AS text), CAST($4 AS text)), 0))")
CAU_XEM = (
    "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau) "
    "SELECT CAST($1 AS bigint), CAST($2 AS bigint), CAST($3 AS bigint), 'xem_giay_to', CAST($4 AS text), CAST($5 AS text), 'null'::jsonb, "
    "CAST($6 AS jsonb) "
    "WHERE NOT EXISTS (SELECT 1 FROM nhat_ky WHERE nguoi_dung_id = CAST($1 AS bigint) AND luc >= date_trunc('hour', now()) "
    "AND hanh_dong = 'xem_giay_to' AND doi_tuong = CAST($4 AS text) AND doi_tuong_id = CAST($5 AS text) AND sau ->> 'giay' = CAST($7 AS text))")
_KHOA_XEM, _CAU_XEM = (text(re.sub(r'\$(\d)', r':p\1', c)) for c in (KHOA_XEM, CAU_XEM))


def anh(ban_ghi, cac_cot):
    """{cột: giá trị} của bản ghi — phần trước / sau ghi vào nhật ký (chỉ cột nghiệp vụ, không cột băm / bí mật)."""
    return {c: getattr(ban_ghi, c) for c in cac_cot}


def ghi(phien, ai, hanh_dong, doi_tuong, doi_tuong_id=None, truoc=None, sau=None, dia_ban_id=None):
    phien.add(M.NhatKy(nguoi_dung_id=ai.nguoi.id if ai else None, thiet_bi_id=ai.thiet_bi.id if ai else None,
                       dia_ban_id=dia_ban_id, hanh_dong=hanh_dong, doi_tuong=doi_tuong,
                       doi_tuong_id=None if doi_tuong_id is None else str(doi_tuong_id), truoc=truoc, sau=sau))


def ghi_xem(phien, ai, doi_tuong, doi_tuong_id, giay, dia_ban_id, ma=None):
    """Một lượt xem giấy tờ `giay` (chữ người đọc: "PDF đơn", "Mặt trước CCCD", "Ảnh trang GCN"…) của đối tượng — chỉ id, mã hồ sơ / đơn
    (`ma`), không họ tên / số giấy; gọi ngay trước khi trả tệp (lượt lỗi không ghi)."""
    sau = {'giay': giay, **({'ma': ma} if ma else {})}
    phien.execute(_KHOA_XEM, {'p1': ai.nguoi.id, 'p2': doi_tuong, 'p3': str(doi_tuong_id), 'p4': giay})
    phien.execute(_CAU_XEM, {'p1': ai.nguoi.id, 'p2': ai.thiet_bi.id, 'p3': dia_ban_id, 'p4': doi_tuong, 'p5': str(doi_tuong_id),
                             'p6': json.dumps(sau, ensure_ascii=False), 'p7': giay})
