//! Ghi trạng thái đơn trên bản đồ (bảng quy_chu_sua): PUT /api/v1/dia-ban/{id}/ban-do/trang-thai-don
//! (routers/ban_do.trang_thai_don → ban_do.luu_trang_thai_don) và PUT …/trang-thai-don/hang-loat
//! (→ ban_do.chuyen_trang_thai_don_hang_loat). Như tuyến quy-chu từng bước: khóa theo thửa, 409 từng cột,
//! nhật ký, sự kiện 'quy_chu'.

use hyper::StatusCode;
use loi::gia::{Tu, V};
use loi::py;

use super::quy_chu::{self as qc};
use super::than::{Chu, Than};
use super::tra_v;
use super::{Ghi, TraLoi};
use crate::loi_api::{Kq, Loi};
use crate::tuyen::ban_do::du_lieu::NGOAI_DS;
use crate::tuyen::ban_do::ghi::{self as bdg};
use crate::tuyen::ban_do::json::J;
use crate::tuyen::ban_do::{IN_LAI, O_TRANG_THAI_DON, TRANG_THAI_DON};

const O_QUY_CHU_DAI: usize = 2000;
/// Số thửa tối đa một lần chuyển hàng loạt (ban_do.HANG_LOAT_TOI_DA).
const HANG_LOAT_TOI_DA: usize = 5000;
const CHU_TO: Chu = Chu {
    it: 0,
    nhieu: 30,
    mau: None,
};
const CHU_MA: Chu = Chu {
    it: 0,
    nhieu: 80,
    mau: None,
};
const CHU_CACH: Chu = Chu {
    it: 0,
    nhieu: 20,
    mau: None,
};
const CHU_TDP: Chu = Chu {
    it: 0,
    nhieu: 200,
    mau: None,
};
const CHU_TRANG_THAI: Chu = Chu {
    it: 0,
    nhieu: 30,
    mau: None,
};

/// `str(v)` của giá trị JSON dạng chữ / số nguyên (câu báo); dạng khác → nhường.
fn str_j(v: Option<&J>) -> Kq<String> {
    match v {
        Some(J::Chu(s)) => Ok(s.to_string()),
        Some(J::So(n)) => Ok(n.to_string()),
        _ => Err(Loi::Nhuong("giá trị dạng lạ trong câu báo")),
    }
}

/// Câu 422 khi 'trang_thai' / 'in_lai' không nằm trong danh sách cho phép — cùng chữ với bản Python
/// (`repr()` của chuỗi Python = nháy đơn quanh giá trị).
fn cau_gia_tri(k: &str, cac: &[&str]) -> String {
    format!(
        "{} phải là một trong: {}.",
        if k == "trang_thai" { "Trạng thái đơn" } else { "In lại" },
        cac.iter().map(|v| format!("'{v}'")).collect::<Vec<_>>().join(", ")
    )
}

/// PUT /api/v1/dia-ban/{id}/ban-do/trang-thai-don — {so_to, ma, gia_tri, goc, cach?, tdp?}.
pub async fn luu(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let db = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let so_to = t.chu("so_to", &CHU_TO);
    let so_to = t.bat_buoc("so_to", so_to);
    let ma = t.chu("ma", &CHU_MA);
    let ma = t.bat_buoc("ma", ma);
    let gia_tri = t.tu_dien_chu("gia_tri", 0);
    let gia_tri = t.bat_buoc("gia_tri", gia_tri);
    let goc = t.tu_dien_chu("goc", 0);
    let goc = t.bat_buoc("goc", goc);
    let cach = t.chu("cach", &CHU_CACH);
    let cach = t.mac_dinh("cach", cach, String::new());
    let tdp = t.chu("tdp", &CHU_TDP);
    let tdp = t.mac_dinh("tdp", tdp, String::new());
    t.xong()?;
    g.dia_ban(db, false).await?;
    g.kiem_quyen(db, true).await?;
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    let o = |k: &str| O_TRANG_THAI_DON.iter().find(|(x, _)| *x == k).map(|x| x.1);
    for k in gia_tri.iter().chain(goc.iter()).map(|x| &x.0) {
        if o(k).is_none() {
            let dau: String = k.chars().take(30).collect();
            return tra_v::loi(
                StatusCode::UNPROCESSABLE_ENTITY,
                "du_lieu_sai",
                &format!("Ô \"{dau}\" không sửa được từ bản đồ."),
                vec![("truong", V::from("gia_tri"))],
            );
        }
    }
    if gia_tri.iter().any(|(_, v)| v.chars().count() > O_QUY_CHU_DAI) {
        let cau = format!("Mỗi ô tối đa {O_QUY_CHU_DAI} ký tự.");
        return tra_v::loi(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            &cau,
            vec![("truong", V::from("gia_tri"))],
        );
    }
    let tdp = bdg::tdp(&mut *g.kn, db, &tdp).await?;
    let qd = bdg::quy_doi_cua(&mut *g.kn, db).await?;
    let thua = bdg::tim_thua(&mut *g.kn, db, &qd, &so_to, &ma, &cach).await?;
    let ma = thua.ma.clone();
    qc::khoa_thua(g, db, &ma).await?;
    let dl = bdg::du_lieu_ghi(&mut *g.kn, db, &tdp).await?;
    let the = bdg::the_cua(&mut *g.kn, db, &thua, &dl).await?;
    let the_o = |k: &str| -> Kq<String> { str_j(the.lay("don").and_then(|x| x.lay(k))) };
    if the.lay("ly_do").and_then(J::chu) == Some("tdp_khac") {
        let cau = format!(
            "Thửa thuộc TDP {} — ngoài Thôn / TDP đang chọn. Đổi thôn ở ô Địa bàn làm việc đầu trang để cập nhật.",
            str_j(the.lay("tdp"))?
        );
        return tra_v::loi(StatusCode::UNPROCESSABLE_ENTITY, "khong_sua_duoc", &cau, Vec::new());
    }
    let moi: Vec<(String, String)> = gia_tri
        .iter()
        .map(|(k, v)| Ok((k.clone(), bdg::chuan_so_chu(v)?)))
        .collect::<Kq<_>>()?;
    let goc: Vec<(&str, String)> = O_TRANG_THAI_DON
        .iter()
        .map(|(k, _)| Ok((*k, bdg::chuan_so_chu(goc.iter().find(|x| x.0 == *k).map_or("", |x| x.1.as_str()))?)))
        .collect::<Kq<_>>()?;
    let goc_cua = |k: &str| goc.iter().find(|x| x.0 == k).map_or("", |x| x.1.as_str());
    for (k, v) in &moi {
        let cac: &[&str] = match k.as_str() {
            "trang_thai" => &TRANG_THAI_DON[..],
            "in_lai" => &IN_LAI[..],
            _ => continue,
        };
        if !cac.contains(&v.as_str()) {
            return tra_v::loi(
                StatusCode::UNPROCESSABLE_ENTITY,
                "du_lieu_sai",
                &cau_gia_tri(k, &cac[1..]),
                vec![("truong", V::from("gia_tri"))],
            );
        }
    }
    let doi: Vec<(&str, &str, String)> = O_TRANG_THAI_DON
        .iter()
        .filter_map(|(k, c)| {
            moi.iter()
                .find(|x| x.0 == *k)
                .filter(|x| x.1 != goc_cua(k))
                .map(|x| (*k, *c, x.1.clone()))
        })
        .collect();
    if doi.is_empty() {
        let than = tra_v::in_ra(&{
            let mut t = Tu::default();
            t.dat("da_luu", V::Ds(Vec::new()));
            t.dat("cau", "");
            t.dat("the", the.v());
            t.dat("thua", V::Rong);
            t.dat("xung_dot", V::Ds(Vec::new()));
            V::Tu(t)
        })?;
        return g.tra_lap_v(&lap, StatusCode::OK, than).await;
    }
    let mut xd = Vec::new();
    for (k, c, _) in &doi {
        let hien = the_o(k)?;
        if hien != goc_cua(k) {
            xd.push((*k, *c, hien));
        }
    }
    if !xd.is_empty() {
        let cau = format!(
            "{}. Ô đã nạp lại giá trị mới, sửa lại nếu cần.",
            xd.iter()
                .map(|(_, c, h)| format!("Không lưu \"{c}\": người khác vừa sửa — giờ là \"{h}\""))
                .collect::<Vec<_>>()
                .join("; ")
        );
        let ds = xd
            .iter()
            .map(|(k, c, h)| {
                let mut t = Tu::default();
                t.dat("o", *k);
                t.dat("cot", *c);
                t.dat("hien_tai", h.as_str());
                V::Tu(t)
            })
            .collect();
        return tra_v::loi(
            StatusCode::CONFLICT,
            "du_lieu_doi",
            &cau,
            vec![("xung_dot", V::Ds(ds)), ("the", the.v())],
        );
    }
    let r = dl.gd1.lay(&ma).filter(|v| !matches!(v, J::Rong));
    let noi = match r {
        None => [
            ("TDP", J::Chu("".into())),
            ("Phiên", J::Chu("".into())),
            ("Sheet", J::Chu(NGOAI_DS.into())),
        ],
        Some(r) => [
            ("TDP", r.lay("TDP").cloned().unwrap_or(J::Chu("".into()))),
            ("Phiên", the.lay("phien").cloned().unwrap_or(J::Rong)),
            ("Sheet", r.lay("Sheet nguồn").cloned().unwrap_or(J::Chu("".into()))),
        ],
    };
    let truoc: Vec<(String, J)> = doi.iter().map(|(k, c, _)| (c.to_string(), J::Chu(goc_cua(k).into()))).collect();
    let sau: Vec<(String, J)> = doi.iter().map(|(_, c, v)| (c.to_string(), J::Chu(v.as_str().into()))).collect();
    qc::ghi_quy_chu_sua(g, db, &ma, noi, &truoc, &sau).await?;
    let dl2 = bdg::du_lieu_ghi(&mut *g.kn, db, &tdp).await?;
    let the2 = bdg::the_cua(&mut *g.kn, db, &thua, &dl2).await?;
    let props = bdg::props(&thua, &dl2)?;
    let than = tra_v::in_ra(&{
        let mut t = Tu::default();
        t.dat("da_luu", V::Ds(doi.iter().map(|(_, c, _)| V::from(*c)).collect()));
        t.dat("cau", format!("Đã lưu trạng thái đơn thửa {ma}"));
        t.dat("the", the2.v());
        t.dat("thua", props.v());
        t.dat("xung_dot", V::Ds(Vec::new()));
        V::Tu(t)
    })?;
    g.tra_lap_v(&lap, StatusCode::OK, than).await
}

/// PUT /api/v1/dia-ban/{id}/ban-do/trang-thai-don/hang-loat — {ma: [...], trang_thai?, in_lai?}:
/// đổi đúng các thửa đã chọn (17/12/2026, bỏ luật chỉ 'đã kiểm, chưa ký' → 'đã thu đơn').
pub async fn hang_loat(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let db = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let ma = t.ds_chu("ma");
    let ma = t.bat_buoc("ma", ma);
    let trang_thai = t.chu("trang_thai", &CHU_TRANG_THAI);
    let trang_thai = Than::hay_rong(trang_thai).flatten();
    let in_lai = t.chu("in_lai", &CHU_TRANG_THAI);
    let in_lai = Than::hay_rong(in_lai).flatten();
    t.xong()?;
    g.dia_ban(db, false).await?;
    g.kiem_quyen(db, true).await?;
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    let mut doi: Vec<(&str, String)> = Vec::new();
    if let Some(v) = trang_thai {
        if !TRANG_THAI_DON.contains(&v.as_str()) {
            return tra_v::loi(
                StatusCode::UNPROCESSABLE_ENTITY,
                "du_lieu_sai",
                &cau_gia_tri("trang_thai", &TRANG_THAI_DON[1..]),
                vec![("truong", V::from("trang_thai"))],
            );
        }
        doi.push(("Trạng thái đơn", v));
    }
    if let Some(v) = in_lai {
        if !IN_LAI.contains(&v.as_str()) {
            return tra_v::loi(
                StatusCode::UNPROCESSABLE_ENTITY,
                "du_lieu_sai",
                &cau_gia_tri("in_lai", &IN_LAI[1..]),
                vec![("truong", V::from("in_lai"))],
            );
        }
        doi.push(("In lại", v));
    }
    if doi.is_empty() {
        return tra_v::loi(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "Chưa chọn trạng thái đơn hay In lại để đổi.",
            vec![("truong", V::from("trang_thai"))],
        );
    }
    if ma.is_empty() {
        return tra_v::loi(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "Chưa chọn thửa nào.",
            vec![("truong", V::from("ma"))],
        );
    }
    if ma.len() > HANG_LOAT_TOI_DA {
        return tra_v::loi(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            &format!("Tối đa {HANG_LOAT_TOI_DA} thửa một lần."),
            vec![("truong", V::from("ma"))],
        );
    }
    let mut ma: Vec<String> = ma
        .iter()
        .map(|m| py::cat(&py::nfc(m)).to_string())
        .filter(|m| !m.is_empty())
        .collect();
    ma.sort();
    ma.dedup();
    if ma.iter().any(|m| m.chars().count() > 80) {
        return tra_v::loi(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            "Mã tờ-thửa tối đa 80 ký tự.",
            vec![("truong", V::from("ma"))],
        );
    }
    let dl = bdg::du_lieu_ghi(&mut *g.kn, db, "").await?;
    let mut da_chuyen: Vec<V> = Vec::new();
    let mut bo_qua: Vec<V> = Vec::new();
    for ma in &ma {
        qc::khoa_thua(g, db, ma).await?;
        let rec = dl
            .gd1
            .lay(ma)
            .filter(|v| !matches!(v, J::Rong))
            .or_else(|| dl.moi_nk.lay(ma).filter(|v| !matches!(v, J::Rong)))
            .or_else(|| dl.ngoai.lay(ma).filter(|v| !matches!(v, J::Rong)));
        let Some(rec) = rec else {
            let mut x = Tu::default();
            x.dat("ma", ma.as_str());
            x.dat("ly_do", "Không có thửa này trong địa bàn.");
            bo_qua.push(V::Tu(x));
            continue;
        };
        let mut truoc: Vec<(String, J)> = Vec::new();
        let mut sau: Vec<(String, J)> = Vec::new();
        for (cot, v) in &doi {
            let hien = rec
                .lay(cot)
                .and_then(J::chu)
                .map_or(Ok(String::new()), bdg::chuan_so_chu)?;
            if hien != *v {
                truoc.push((cot.to_string(), J::Chu(hien.into())));
                sau.push((cot.to_string(), J::Chu(v.as_str().into())));
            }
        }
        if sau.is_empty() {
            let mut x = Tu::default();
            x.dat("ma", ma.as_str());
            x.dat("ly_do", "Đã đúng giá trị đã chọn — không cần đổi.");
            bo_qua.push(V::Tu(x));
            continue;
        }
        let tdp = rec.lay("TDP").and_then(J::chu).unwrap_or("").to_string();
        let sheet = rec
            .lay("Sheet nguồn")
            .or_else(|| rec.lay("Sheet"))
            .and_then(J::chu)
            .unwrap_or("")
            .to_string();
        let sheet = if sheet.is_empty() { NGOAI_DS.to_string() } else { sheet };
        let noi = [
            ("TDP", J::Chu(tdp.clone().into())),
            ("Phiên", J::Chu(dl.phien_cua(&tdp).to_string().into())),
            ("Sheet", J::Chu(sheet.into())),
        ];
        qc::ghi_quy_chu_sua(g, db, ma, noi, &truoc, &sau).await?;
        da_chuyen.push(V::from(ma.as_str()));
    }
    let mo_ta = doi
        .iter()
        .map(|(cot, v)| format!("{cot} = \"{}\"", if v.is_empty() { "chưa đánh dấu" } else { v.as_str() }))
        .collect::<Vec<_>>()
        .join(", ");
    let cau = format!(
        "Đã đổi {} thửa ({mo_ta}){}",
        da_chuyen.len(),
        if bo_qua.is_empty() {
            String::new()
        } else {
            format!(", bỏ qua {} thửa", bo_qua.len())
        }
    );
    let than = tra_v::in_ra(&{
        let mut t = Tu::default();
        t.dat("da_chuyen", V::Ds(da_chuyen));
        t.dat("bo_qua", V::Ds(bo_qua));
        t.dat("cau", cau);
        V::Tu(t)
    })?;
    g.tra_lap_v(&lap, StatusCode::OK, than).await
}
