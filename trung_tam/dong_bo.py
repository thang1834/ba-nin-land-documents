"""Cơ chế đồng bộ dùng chung cho mọi bảng sửa được (mixin CoPhienBan).

cap_nhat: khóa lạc quan — UPDATE … WHERE id = … AND phien_ban = <bản app đã đọc>, tăng phien_ban, sua_luc = now(). Không dòng nào
khớp (người khác vừa sửa) → 409 du_lieu_doi kèm `hien_tai` (bản mới nhất) để app cho người dùng so và chọn; không bao giờ đè mất sửa
của người khác. Bản ghi không có → 404."""

from sqlalchemy import func, select, update

from trung_tam.loi import DU_LIEU_DOI, KHONG_CO, LoiApi


def cap_nhat(phien, mo_hinh, id_, phien_ban_doc, thay_doi, ra_json):
    """→ bản ghi sau khi sửa. ra_json(bản ghi) → dict gửi app (dùng cho `hien_tai` của 409)."""
    kq = phien.execute(update(mo_hinh).where(mo_hinh.id == id_, mo_hinh.phien_ban == phien_ban_doc)
                       .values(**thay_doi, phien_ban=mo_hinh.phien_ban + 1, sua_luc=func.now())
                       .returning(mo_hinh.id))
    if kq.scalar() is None:
        hien = phien.execute(select(mo_hinh).where(mo_hinh.id == id_).execution_options(populate_existing=True)).scalar()
        if hien is None:
            raise LoiApi(404, KHONG_CO, 'Không có bản ghi này (có thể đã bị xóa).')
        raise LoiApi(409, DU_LIEU_DOI, 'Dữ liệu vừa được người khác sửa — chưa ghi; xem bản mới rồi sửa lại.', hien_tai=ra_json(hien))
    return phien.execute(select(mo_hinh).where(mo_hinh.id == id_).execution_options(populate_existing=True)).scalar_one()
