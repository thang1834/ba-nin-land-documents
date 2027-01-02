//! Ghi quy chủ trên máy chủ (bảng quy_chu_sua): PUT /api/v1/dia-ban/{id}/ban-do/quy-chu (routers/ban_do.quy_chu → ban_do.luu_quy_chu)
//! và chỗ ghi chung `ban_do.ghi_quy_chu_sua` mà trang Nhập đơn dùng (Thông tin chủ: lưu / hủy đơn, Đối chiếu chủ).

use hyper::StatusCode;
use loi::gia::{Tu, V};

use super::than::Chu;
use super::tra_v;
use super::{Ghi, TraLoi};
use crate::loi_api::{Kq, Loi};
use crate::tuyen::ban_do::du_lieu::NGOAI_DS;
use crate::tuyen::ban_do::ghi::{self as bdg, O_QUY_CHU};
use crate::tuyen::ban_do::json::J;

const O_QUY_CHU_DAI: usize = 2000;
/// Ba cột trạng thái đơn trong quy_chu_sua.gia_tri (ban_do.O_TRANG_THAI_DON): tiến độ đơn không phụ thuộc quy chủ / danh sách.
pub(crate) const COT_TRANG_THAI_DON: [&str; 3] = ["Trạng thái đơn", "In lại", "Ghi chú đơn"];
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

/// ban_do.other_hamlet_message: câu 422 thửa thuộc thôn / TDP khác ô đang chọn — chữ thôn theo cấp địa bàn (#1677).
pub(super) async fn cau_tdp_khac(g: &mut Ghi<'_>, db: i64, ten: &str) -> Kq<String> {
    let cap = crate::tuyen::bao_cao_ngay::cap_xa(&mut *g.kn, db).await?.2;
    let (t, dau) = (loi::thon::chu_thon(cap), loi::thon::chu_thon_dau(cap));
    Ok(format!(
        "Thửa thuộc {t} {ten} — ngoài {dau} đang chọn. Đổi {t} ở ô Địa bàn làm việc đầu trang để cập nhật."
    ))
}

/// ban_do.khoa_thua: khóa tư vấn theo thửa, giữ tới hết giao dịch.
pub(super) async fn khoa_thua(g: &mut Ghi<'_>, db: i64, ma: &str) -> Kq<()> {
    khoa_thua_kn(&mut *g.kn, db, ma).await
}

/// Như [`khoa_thua`] trên kết nối trần (tuyến đồng bộ sheet TDP chạy sau commit, không có `Ghi`).
pub(super) async fn khoa_thua_kn(kn: &mut sqlx::PgConnection, db: i64, ma: &str) -> Kq<()> {
    sqlx::query("SELECT pg_advisory_xact_lock(hashtext($1))")
        .bind(format!("quy_chu:{db}:{ma}"))
        .execute(&mut *kn)
        .await?;
    Ok(())
}

/// ban_do.ghi_quy_chu_sua: `noi` = (TDP, Phiên, Sheet) của thửa lúc sửa; `sau` = [(cột, giá trị mới)]; `truoc` vào nhật ký.
pub(super) async fn ghi_quy_chu_sua(
    g: &mut Ghi<'_>,
    db: i64,
    ma: &str,
    noi: [(&'static str, J); 3],
    truoc: &[(String, J)],
    sau: &[(String, J)],
) -> Kq<()> {
    ghi_quy_chu_sua_kn(&mut *g.kn, g.ai.nguoi_id, g.ai.thiet_bi_id, db, ma, noi, truoc, sau).await
}

/// Như [`ghi_quy_chu_sua`] trên kết nối trần (tuyến đồng bộ sheet TDP chạy sau commit, không có `Ghi`):
/// nhật ký + sự kiện ghi thẳng, cùng câu SQL với `Ghi::nhat_ky_v` / `Ghi::phat_v`.
#[allow(clippy::too_many_arguments)]
pub(super) async fn ghi_quy_chu_sua_kn(
    kn: &mut sqlx::PgConnection,
    nguoi_id: i64,
    thiet_bi_id: i64,
    db: i64,
    ma: &str,
    noi: [(&'static str, J); 3],
    truoc: &[(String, J)],
    sau: &[(String, J)],
) -> Kq<()> {
    let luc: String =
        sqlx::query_scalar("SELECT to_char((clock_timestamp() AT TIME ZONE 'UTC') + interval '7 hours', 'YYYY-MM-DD HH24:MI:SS')")
            .fetch_one(&mut *kn)
            .await?;
    let dong = sqlx::query("SELECT id, gia_tri::text AS gt FROM quy_chu_sua WHERE dia_ban_id = $1 AND ma_to_thua = $2")
        .bind(db)
        .bind(ma)
        .fetch_optional(&mut *kn)
        .await?;
    let (id, cu) = match &dong {
        Some(r) => (
            Some(sqlx::Row::try_get::<i64, _>(r, "id")?),
            tra_v::cot_j(r, "gt")?.unwrap_or(J::Rong),
        ),
        None => (None, J::Tu(Vec::new())),
    };
    let mut gt: Vec<(Box<str>, J)> = match cu {
        J::Tu(c) => c,
        _ => return Err(Loi::Nhuong("quy_chu_sua không phải dict")),
    };
    let la_ngoai = |v: Option<&J>| v.and_then(J::chu) == Some(NGOAI_DS);
    let sheet_cu = gt.iter().find(|(k, _)| &**k == "Sheet").map(|x| &x.1);
    let sheet_moi = noi.iter().find(|(k, _)| *k == "Sheet").map(|x| &x.1);
    if la_ngoai(sheet_cu) != la_ngoai(sheet_moi) {
        // Trạng thái đơn không phụ thuộc quy chủ / danh sách: giữ lại ba cột đó (cả 'luc' của chúng) khi thửa đổi phía.
        let giu: Vec<(Box<str>, J)> = gt
            .iter()
            .filter(|(k, _)| COT_TRANG_THAI_DON.contains(&&**k))
            .map(|(k, v)| (k.clone(), v.clone()))
            .collect();
        let luc_giu: Vec<(Box<str>, J)> = match gt.iter().find(|(k, _)| &**k == "luc").map(|x| &x.1) {
            Some(J::Tu(c)) => c
                .iter()
                .filter(|(k, _)| COT_TRANG_THAI_DON.contains(&&**k))
                .map(|(k, v)| (k.clone(), v.clone()))
                .collect(),
            _ => Vec::new(),
        };
        gt.clear();
        gt.extend(giu);
        if !luc_giu.is_empty() {
            gt.push(("luc".into(), J::Tu(luc_giu)));
        }
    }
    let mut luc_cot: Vec<(Box<str>, J)> = match gt.iter().find(|(k, _)| &**k == "luc").map(|x| &x.1) {
        None | Some(J::Rong) => Vec::new(),
        Some(J::Tu(c)) => c.clone(),
        Some(x) if !bdg_dung(x) => Vec::new(),
        Some(_) => return Err(Loi::Nhuong("luc không phải dict")),
    };
    for (c, _) in sau {
        dat_j(&mut luc_cot, c, J::Chu(luc.as_str().into()));
    }
    for (k, v) in noi {
        dat_j(&mut gt, k, v);
    }
    for (c, v) in sau {
        dat_j(&mut gt, c, v.clone());
    }
    dat_j(&mut gt, "luc", J::Tu(luc_cot));
    let gt = in_j(&J::Tu(gt))?;
    match id {
        None => {
            sqlx::query("INSERT INTO quy_chu_sua (dia_ban_id, ma_to_thua, gia_tri, nguoi_dung_id) VALUES ($1, $2, $3::jsonb, $4)")
                .bind(db)
                .bind(ma)
                .bind(gt)
                .bind(nguoi_id)
                .execute(&mut *kn)
                .await?;
        }
        Some(id) => {
            sqlx::query(
                "UPDATE quy_chu_sua SET gia_tri = $2::jsonb, nguoi_dung_id = $3, phien_ban = phien_ban + 1, sua_luc = now() WHERE id = $1",
            )
            .bind(id)
            .bind(gt)
            .bind(nguoi_id)
            .execute(&mut *kn)
            .await?;
        }
    }
    let cap = |ds: &[(String, J)]| J::Tu(ds.iter().map(|(k, v)| (k.as_str().into(), v.clone())).collect());
    let (truoc, sau_j) = (in_j(&cap(truoc))?, in_j(&cap(sau))?);
    let sk = in_j(&J::Tu(vec![
        ("ma".into(), J::Chu(ma.into())),
        ("cot".into(), J::Ds(sau.iter().map(|(c, _)| J::Chu(c.as_str().into())).collect())),
    ]))?;
    sqlx::query(
        "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
         VALUES ($1, $2, $3, 'sua', 'quy_chu', $4, $5::jsonb, $6::jsonb)",
    )
    .bind(nguoi_id)
    .bind(thiet_bi_id)
    .bind(db)
    .bind(ma)
    .bind(truoc)
    .bind(sau_j)
    .execute(&mut *kn)
    .await?;
    sqlx::query("SELECT pg_advisory_xact_lock($1)")
        .bind(super::KHOA_SU_KIEN)
        .execute(&mut *kn)
        .await?;
    sqlx::query("INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu) VALUES ($1, 'sua', 'quy_chu', $2, $3::jsonb)")
        .bind(db)
        .bind(ma)
        .bind(sk)
        .execute(&mut *kn)
        .await?;
    Ok(())
}

/// `bool(v)` của giá trị JSON đơn (dict / danh sách tính riêng ở nơi gọi).
fn bdg_dung(v: &J) -> bool {
    match v {
        J::Rong => false,
        J::Dung(b) => *b,
        J::So(n) => *n != 0,
        J::Thuc(x) => *x != 0.0,
        J::Chu(s) => !s.is_empty(),
        J::Ds(d) => !d.is_empty(),
        J::Tu(t) => !t.is_empty(),
    }
}

fn dat_j(t: &mut Vec<(Box<str>, J)>, k: &str, v: J) {
    match t.iter_mut().find(|(x, _)| &**x == k) {
        Some(x) => x.1 = v,
        None => t.push((k.into(), v)),
    }
}

pub(super) fn in_j(v: &J) -> Kq<String> {
    tra_v::in_ra(&v.v())
}

/// `str(v)` của giá trị JSON dạng chữ / số nguyên (câu báo); dạng khác → nhường.
fn str_j(v: Option<&J>) -> Kq<String> {
    match v {
        Some(J::Chu(s)) => Ok(s.to_string()),
        Some(J::So(n)) => Ok(n.to_string()),
        _ => Err(Loi::Nhuong("giá trị dạng lạ trong câu báo")),
    }
}

/// PUT /api/v1/dia-ban/{id}/ban-do/quy-chu — {so_to, ma, gia_tri, goc, cach?, tdp?}.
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
    let o = |k: &str| O_QUY_CHU.iter().find(|(x, _)| *x == k).map(|x| x.1);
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
    khoa_thua(g, db, &ma).await?;
    let dl = bdg::du_lieu_ghi(&mut *g.kn, db, &tdp).await?;
    let the = bdg::the_cua(&mut *g.kn, db, &thua, &dl).await?;
    let the_o = |k: &str| -> Kq<String> { str_j(the.lay("o").and_then(|x| x.lay(k))) };
    if the.lay("ly_do").and_then(J::chu) == Some("tdp_khac") {
        let cau = cau_tdp_khac(g, db, &str_j(the.lay("tdp"))?).await?;
        return tra_v::loi(StatusCode::UNPROCESSABLE_ENTITY, "khong_sua_duoc", &cau, Vec::new());
    }
    let moi: Vec<(String, String)> = gia_tri
        .iter()
        .map(|(k, v)| Ok((k.clone(), bdg::chuan_so_chu(v)?)))
        .collect::<Kq<_>>()?;
    let goc: Vec<(&str, String)> = O_QUY_CHU
        .iter()
        .map(|(k, _)| Ok((*k, bdg::chuan_so_chu(goc.iter().find(|x| x.0 == *k).map_or("", |x| x.1.as_str()))?)))
        .collect::<Kq<_>>()?;
    let goc_cua = |k: &str| goc.iter().find(|x| x.0 == k).map_or("", |x| x.1.as_str());
    let doi: Vec<(&str, &str, String)> = O_QUY_CHU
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
    ghi_quy_chu_sua(g, db, &ma, noi, &truoc, &sau).await?;
    let dl2 = bdg::du_lieu_ghi(&mut *g.kn, db, &tdp).await?;
    let the2 = bdg::the_cua(&mut *g.kn, db, &thua, &dl2).await?;
    let props = bdg::props(&thua, &dl2)?;
    let than = tra_v::in_ra(&{
        let mut t = Tu::default();
        t.dat("da_luu", V::Ds(doi.iter().map(|(_, c, _)| V::from(*c)).collect()));
        t.dat("cau", format!("Đã lưu thửa {ma}"));
        t.dat("the", the2.v());
        t.dat("thua", props.v());
        t.dat("xung_dot", V::Ds(Vec::new()));
        V::Tu(t)
    })?;
    g.tra_lap_v(&lap, StatusCode::OK, than).await
}
