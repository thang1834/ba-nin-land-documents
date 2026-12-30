//! GET /api/v1/dia-ban/{id}/nhap-don/doi-chieu-chu (routers/doi_chieu_chu.owner_comparison_table): quyền sửa, trả lời no-store. Hai tuyến ghi của bảng ở
//! `tuyen_ghi/chu_don.rs` (cùng hàm `bang`).

use super::YeuCau;
use crate::csdl::KetNoi;
use crate::loi_api::Kq;
use crate::tuyen_ghi::chu_don;
use crate::xac_thuc::dia_ban_duoc_sua;

pub async fn bang(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_sua(&mut kn, &ai, id).await?;
    let (dong, an, _) = chu_don::bang(&mut kn, id).await?;
    let than = chu_don::ra_bang(&dong, an)?;
    if let KetNoi::GiaoDich(gd) = kn {
        gd.commit().await?;
    }
    Ok(than)
}
