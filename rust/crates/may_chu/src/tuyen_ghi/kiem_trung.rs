//! routers/kiem_trung.py POST /dia-ban/{id}/kiem-trung {ma, to_thua, cccd, bo_qua_don, bo_qua_tn} — quyền xem. Phần tra như GET
//! (`tuyen::kiem_trung::tra_cuu`); hỏi theo số CCCD thì ghi một dòng nhật ký `tim_cccd` (chỉ số đã che) cùng giao dịch. Thân pydantic dạng lạ
//! (số tự đổi kiểu, bo_qua dưới 1) → nhường Python.

use hyper::StatusCode;
use serde::Serialize;

use super::than::Chu;
use super::{Ghi, NhatKy, Rong, TraLoi, tra};
use crate::loi_api::Kq;
use crate::tuyen::kiem_trung::{CCCD_TOI_DA, MA_TOI_DA, TO_THUA_TOI_DA, chuan_khoa, tra_cuu};
use crate::xac_thuc::dia_ban_duoc_xem;

const fn chu(nhieu: usize) -> Chu {
    Chu { it: 0, nhieu, mau: None }
}

#[derive(Serialize)]
struct Sau<'a> {
    so_cccd: &'a str,
    so_ket_qua: usize,
}

pub async fn kiem(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut t = g.than()?;
    let ma = t.chu("ma", &chu(MA_TOI_DA));
    let ma = t.mac_dinh("ma", ma, String::new());
    let to_thua = t.chu("to_thua", &chu(TO_THUA_TOI_DA));
    let to_thua = t.mac_dinh("to_thua", to_thua, String::new());
    let cccd = t.chu("cccd", &chu(CCCD_TOI_DA));
    let cccd = t.mac_dinh("cccd", cccd, String::new());
    let bo_qua_don = super::than::Than::hay_rong(t.so("bo_qua_don", 1, i64::MAX)).flatten();
    let bo_qua_tn = super::than::Than::hay_rong(t.so("bo_qua_tn", 1, i64::MAX)).flatten();
    t.xong()?;
    dia_ban_duoc_xem(&mut *g.kn, &g.ai, id).await?;
    let khoa = chuan_khoa(&ma, &to_thua, &cccd)?;
    let (ra, so_ket_qua) = tra_cuu(&mut *g.kn, id, khoa, bo_qua_don, bo_qua_tn).await?;
    if let Some(che) = ra.cccd_che() {
        let che = che.to_string();
        g.nhat_ky(NhatKy {
            hanh_dong: "tim_cccd",
            doi_tuong: "kiem_trung",
            doi_tuong_id: Some(che.clone()),
            truoc: None::<Rong>,
            sau: Some(Sau { so_cccd: &che, so_ket_qua }),
            dia_ban_id: Some(id),
        })
        .await?;
    }
    tra(StatusCode::OK, &ra)
}
