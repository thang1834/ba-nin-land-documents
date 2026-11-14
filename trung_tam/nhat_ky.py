"""Nhật ký kiểm toán: một dòng `nhat_ky` cho mỗi lần ghi, thêm vào CÙNG phiên (giao dịch) với thay đổi — thay đổi rollback thì dòng
nhật ký cũng mất, không có nhật ký cho thứ chưa xảy ra. `ai`: NguoiHienTai của yêu cầu (None khi lệnh quản trị chạy trên máy chủ)."""

from trung_tam import mo_hinh as M


def anh(ban_ghi, cac_cot):
    """{cột: giá trị} của bản ghi — phần trước / sau ghi vào nhật ký (chỉ cột nghiệp vụ, không cột băm / bí mật)."""
    return {c: getattr(ban_ghi, c) for c in cac_cot}


def ghi(phien, ai, hanh_dong, doi_tuong, doi_tuong_id=None, truoc=None, sau=None, dia_ban_id=None):
    phien.add(M.NhatKy(nguoi_dung_id=ai.nguoi.id if ai else None, thiet_bi_id=ai.thiet_bi.id if ai else None,
                       dia_ban_id=dia_ban_id, hanh_dong=hanh_dong, doi_tuong=doi_tuong,
                       doi_tuong_id=None if doi_tuong_id is None else str(doi_tuong_id), truoc=truoc, sau=sau))
