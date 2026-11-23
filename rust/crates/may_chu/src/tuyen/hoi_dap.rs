//! Trang Hỏi đáp của bản web (routers/hoi_dap.py): nội dung là mã chung ui/core/huong_dan.py, chép sẵn vào `bang_py.rs` (câu hỏi đáp
//! không phải của quản trị, chữ để tìm đã bỏ dấu, thân Hướng dẫn chi tiết viết sẵn). Không đọc CSDL ngoài phần đăng nhập.

use loi::chu::khong_dau_gon;
use loi::py::{cac_tu, cat};
use serde::Serialize;

use super::YeuCau;
use super::chung::vua_dai;
use crate::bang_py::{HD_CAU, HD_HUONG_DAN, HD_MO_DAU, HD_NHOM};
use crate::loi_api::Kq;

/// Query('', max_length=200)
const TIM_TOI_DA: usize = 200;

#[derive(Serialize)]
struct Cau {
    cau_hoi: &'static str,
    tra_loi: &'static str,
}

#[derive(Serialize)]
struct Nhom {
    ten: &'static str,
    cau: Vec<Cau>,
}

#[derive(Serialize)]
struct Ra<'a> {
    tim: &'a str,
    mo_dau: &'static str,
    so_cau: usize,
    nhom: Vec<Nhom>,
}

/// GET /api/v1/hoi-dap/cau-hoi?tim= — huong_dan.tim_hoi_dap_web (mọi từ của `tim`, không dấu, có trong câu hỏi hoặc trả lời) rồi
/// hoi_dap_theo_nhom (theo thứ tự NHOM_HOI_DAP, bỏ nhóm không còn câu).
pub async fn cau_hoi(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let tv = yc.truy_van();
    let tim = vua_dai(tv.chu("tim")?.unwrap_or_default(), 0, TIM_TOI_DA)?;
    let (kn, _ai) = yc.vao().await?;
    let tim = cat(tim);
    // _khong_dau rồi split(): gộp khoảng trắng của khong_dau_gon không đổi các từ
    let bo_dau = khong_dau_gon(tim);
    let tu: Vec<&str> = cac_tu(&bo_dau).collect();
    let muc: Vec<_> = HD_CAU.iter().filter(|c| tu.iter().all(|t| c.3.contains(t))).collect();
    let nhom = HD_NHOM
        .iter()
        .filter_map(|&ten| {
            let cau: Vec<Cau> = muc
                .iter()
                .filter(|c| c.0 == ten)
                .map(|c| Cau {
                    cau_hoi: c.1,
                    tra_loi: c.2,
                })
                .collect();
            (!cau.is_empty()).then_some(Nhom { ten, cau })
        })
        .collect();
    kn.tra(&Ra {
        tim,
        mo_dau: HD_MO_DAU,
        so_cau: muc.len(),
        nhom,
    })
    .await
}

/// GET /api/v1/hoi-dap/huong-dan — huong_dan.muc_ban_web(): không phụ thuộc người gọi.
pub async fn huong_dan(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let (kn, _ai) = yc.vao().await?;
    kn.tra(
        &serde_json::value::RawValue::from_string(HD_HUONG_DAN.to_string())
            .map_err(|_| crate::loi_api::Loi::Nhuong("thân viết sẵn hỏng"))?,
    )
    .await
}
