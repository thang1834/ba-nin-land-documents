//! GET /api/v1/dia-ban/{id}/nhap-don/mac-dinh?thon= (routers/nhap_don.mac_dinh): danh sách chọn của form Nhập đơn theo địa bàn — mẫu,
//! loại đất (data/templates/reference/land-classification-codes.json như `don_dang_ky.loai_dat`), thời hạn, nguồn gốc, địa chỉ thôn,
//! gợi ý quy đổi tờ (`don_dang_ky.goi_y_quy_doi_to`). Header `Cache-Control: private, no-store` (dòng của BANG).

use loi::gia::{Tu, V};
use loi::ui_core::ra_soat::{dia_chi_cac_thon, dia_chi_cua_thon};

use super::YeuCau;
use super::cau_hinh_app::cau_hinh_cua;
use super::ra_soat_dong::xa_tinh;
use crate::bang_py::{DAT_O, NGUON_GOC_DANH_SACH};
use crate::json_py::J;
use crate::loi_api::{Kq, Loi};
use crate::sql_gio_vn;
use crate::xac_thuc::dia_ban_duoc_xem;

/// don_dang_ky.MAU (mã, nhãn)
const MAU: [(&str, &str); 3] = [("dat_o", "Đất ở"), ("nn1", "Nông nghiệp 1 thửa"), ("nnN", "Nông nghiệp nhiều thửa")];
/// don_dang_ky.THOI_HAN
const THOI_HAN: [&str; 3] = ["Lâu dài", "50 năm", "-/-"];
/// gợi ý Nguồn gốc thêm sau danh sách BIEU 01 (don_dang_ky.NGUON_GOC)
const NGUON_GOC_THEM: [&str; 1] = ["-/-"];
/// [(mã, tên)]
type DsMa = Vec<(String, String)>;
const TEP_LOAI_DAT: &str = "data/templates/reference/land-classification-codes.json";

/// `loai_dat(mau)` cho cả ba mẫu: (mã đất ở, mã nông nghiệp) — tệp thiếu / hỏng → rỗng.
fn loai_dat() -> Kq<(DsMa, DsMa)> {
    let Ok(b) = std::fs::read_to_string(TEP_LOAI_DAT) else {
        return Ok((Vec::new(), Vec::new()));
    };
    let b = b.strip_prefix('\u{feff}').map_or(b.as_str(), |x| x).to_string();
    let Ok(goc) = J::doc(&b) else { return Ok((Vec::new(), Vec::new())) };
    let cay = goc.lay("landClassificationCodes").lay("A").lay("categories");
    if !matches!(goc.lay("landClassificationCodes").lay("A"), J::Dict(_)) || matches!(cay, J::Trong) {
        // KeyError / TypeError của bản Python → []
        return Ok((Vec::new(), Vec::new()));
    }
    fn di(n: &J, out: &mut Vec<(String, String)>) {
        if let J::Dict(_) = n {
            if let (Some(c), Some(t)) = (n.lay("code").chu(), n.lay("name").chu()) {
                out.push((c.to_string(), t.to_string()));
            }
            if let J::Dict(con) = n.lay("subitems") {
                for (_, v) in con {
                    di(v, out);
                }
            }
        }
    }
    let nhom = |ma: &str| -> Kq<Vec<(String, String)>> {
        let mut out = Vec::new();
        if let J::Dict(ds) = cay {
            for (_, c) in ds {
                if let J::Dict(_) = c
                    && c.lay("code").chu() == Some(ma)
                {
                    match c.lay("items") {
                        J::Dict(it) => it.iter().for_each(|(_, v)| di(v, &mut out)),
                        J::Trong => {}
                        x if !x.dung() => {}
                        _ => return Err(Loi::Nhuong("items không phải dict")),
                    }
                }
            }
        }
        Ok(out)
    };
    if !matches!(goc.lay("landClassificationCodes"), J::Dict(_)) {
        return Ok((Vec::new(), Vec::new()));
    }
    let nn = nhom("NNP")?;
    let mut o: Vec<(String, String)> = nhom("PNN")?.into_iter().filter(|(m, _)| DAT_O.contains(&m.as_str())).collect();
    o.extend(nn.iter().cloned());
    Ok((o, nn))
}

/// Số nguyên của bảng quy đổi (khác số nguyên → nhường: Python in / so sánh theo kiểu khác).
fn so(v: &V) -> Kq<i64> {
    match v {
        V::So(n) => Ok(*n),
        _ => Err(Loi::Nhuong("bảng quy đổi tờ có giá trị không phải số nguyên")),
    }
}

/// `_day_so`: [130, 131, 132, 138, 147] → '130–132, 138, 147'.
fn day_so(ds: &V) -> Kq<String> {
    let V::Ds(ds) = ds else {
        return Err(Loi::Nhuong("to_doi_thua không phải danh sách"));
    };
    let mut s: Vec<i64> = ds.iter().map(so).collect::<Kq<_>>()?;
    s.sort_unstable();
    s.dedup();
    let mut ra = Vec::new();
    let mut i = 0;
    while i < s.len() {
        let mut j = i;
        while j + 1 < s.len() && s[j + 1] == s[j] + 1 {
            j += 1;
        }
        ra.push(if j > i + 1 {
            format!("{}–{}", s[i], s[j])
        } else if j == i + 1 {
            format!("{}, {}", s[i], s[j])
        } else {
            s[i].to_string()
        });
        i = j + 1;
    }
    Ok(ra.join(", "))
}

fn khoang(m: &Tu) -> Kq<String> {
    let lay = |k: &str| m.lay(k).ok_or(Loi::Nhuong("bảng quy đổi thiếu khóa (KeyError)"));
    let (a, b) = (so(lay("to_tu")?)?, so(lay("to_den")?)?);
    let c = match m.lay("cong") {
        None => 0,
        Some(v) => so(v)?,
    };
    let (tu, den) = if b < 9999 {
        (a.to_string(), b.to_string())
    } else {
        (a.to_string(), "trở lên".to_string())
    };
    if c == 0 {
        return Ok(if b < 9999 {
            format!("tờ {tu}–{den} giữ số")
        } else {
            format!("tờ {tu} {den} giữ số")
        });
    }
    let (x, y) = (a.checked_add(c), b.checked_add(c));
    let (Some(x), Some(y)) = (x, y) else {
        return Err(Loi::Nhuong("số tờ quá lớn"));
    };
    Ok(format!("tờ {tu}–{den} cộng {c} (thành {x}–{y})"))
}

fn ds_tu(v: Option<&V>) -> Kq<Vec<&Tu>> {
    match v {
        None => Ok(Vec::new()),
        Some(V::Ds(ds)) => ds
            .iter()
            .map(|x| {
                if let V::Tu(t) = x {
                    Ok(t)
                } else {
                    Err(Loi::Nhuong("phần tử không phải dict"))
                }
            })
            .collect(),
        Some(_) => Err(Loi::Nhuong("không phải danh sách")),
    }
}

/// `goi_y_quy_doi_to(bang)`
fn goi_y_quy_doi_to(bang: &V) -> Kq<String> {
    let mut dong =
        vec!["Ghi số tờ bản đồ địa chính hiện hành (sau sáp nhập, xã 2 cấp) — đúng tờ trong danh sách phân loại Bước 1.".to_string()];
    if !bang.co() {
        dong.push("Địa bàn chưa có bảng quy đổi tờ: tờ cũ giữ nguyên số.".to_string());
        return Ok(dong.join("\n"));
    }
    let V::Tu(b) = bang else {
        return Err(Loi::Nhuong("bảng quy đổi tờ không phải dict"));
    };
    dong.push("Quy đổi từ tờ cũ:".to_string());
    for m in ds_tu(b.lay("mac_dinh"))? {
        dong.push(format!("• {}", khoang(m)?));
    }
    for m in ds_tu(b.lay("xa_cu"))? {
        let ten = match m.lay("ten") {
            Some(V::Chu(s)) => s.clone(),
            _ => return Err(Loi::Nhuong("tên xã cũ không phải chữ")),
        };
        dong.push(format!("• {ten} cũ: {}", khoang(m)?));
        if let Some(t) = m.lay("to_doi_thua").filter(|t| t.co()) {
            dong.push(format!("   (tờ {} đã đánh lại số thửa — kiểm số thửa trên bản đồ)", day_so(t)?));
        }
    }
    match b.lay("thon_xa_cu") {
        None => {}
        Some(v) if !v.co() => {}
        Some(V::Tu(t)) => {
            for (thon, xa) in &t.0 {
                let V::Chu(xa) = xa else {
                    return Err(Loi::Nhuong("xã cũ không phải chữ"));
                };
                dong.push(format!("• Thôn {thon} thuộc {xa} cũ."));
            }
        }
        Some(_) => return Err(Loi::Nhuong("thon_xa_cu không phải dict")),
    }
    Ok(dong.join("\n"))
}

/// GET /api/v1/dia-ban/{id}/nhap-don/mac-dinh?thon=
pub async fn mac_dinh(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let thon = yc.truy_van().chu("thon")?.unwrap_or_default().to_string();
    if thon.chars().count() > 120 {
        return Err(Loi::Nhuong("thon quá 120 ký tự (FastAPI 422)"));
    }
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let ch = cau_hinh_cua(&mut kn, id).await?;
    let db = sqlx::query("SELECT ma, ten_xa, ten_tinh, cau_hinh::text AS ch FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *kn)
        .await?;
    use sqlx::Row;
    let ma: String = db.try_get("ma")?;
    let ch_db: Option<String> = db.try_get("ch")?;
    let (xa, tinh) = xa_tinh(&ma, db.try_get("ten_xa")?, db.try_get("ten_tinh")?, ch_db.as_deref())?;
    let ten_thon: Vec<String> = sqlx::query_scalar("SELECT ten FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
        .bind(id)
        .fetch_all(&mut *kn)
        .await?;
    let hom_nay: String = sqlx::query_scalar(concat!("SELECT ", sql_gio_vn!("clock_timestamp()", "YYYY-MM-DD")))
        .fetch_one(&mut *kn)
        .await?;
    let xa_moi = match ch.lay("xa_moi").map(|v| (v.chu(), v.co())) {
        None | Some((_, false)) => String::new(),
        Some((Some(s), _)) => s.to_string(),
        Some((None, true)) => return Err(Loi::Nhuong("xa_moi không phải chữ")),
    };
    let quy_doi = ch
        .lay("quy_doi_to")
        .map_or("null".to_string(), |v| cau_hinh::json::ghi(v, None, false));
    let (dat_o, nn) = loai_dat()?;
    let than = tokio::task::block_in_place(|| -> Kq<Vec<u8>> {
        let ten: Vec<&str> = ten_thon.iter().map(String::as_str).collect();
        let dia_chi = dia_chi_cac_thon(&ten, &xa, &tinh);
        let dc: Vec<&str> = dia_chi.iter().map(String::as_str).collect();
        let mac = dia_chi_cua_thon(&thon, &ten, &dc);
        let cap = |ds: &[(String, String)]| {
            V::Ds(
                ds.iter()
                    .map(|(m, t)| V::Ds(vec![V::from(m.as_str()), V::from(t.as_str())]))
                    .collect(),
            )
        };
        let mut mau = Vec::new();
        let (mut ld, mut ldm) = (Tu::default(), Tu::default());
        for (m, nhan) in MAU {
            let mut x = Tu::default();
            x.dat("ma", m);
            x.dat("nhan", nhan);
            mau.push(V::Tu(x));
            ld.dat(m, cap(if m == "dat_o" { &dat_o } else { &nn }));
            let mac_dinh = if m == "dat_o" {
                match xa_moi.split(' ').next().unwrap_or_default().to_lowercase().as_str() {
                    "xã" => "ONT",
                    "phường" => "ODT",
                    _ => "",
                }
            } else {
                ""
            };
            ldm.dat(m, mac_dinh);
        }
        let mut ra = Tu::default();
        ra.dat("dia_ban", ma.as_str());
        ra.dat("mau", V::Ds(mau));
        ra.dat("hom_nay", hom_nay.as_str());
        ra.dat("dia_chi_thon", V::Ds(dia_chi.iter().map(|x| V::from(x.as_str())).collect()));
        ra.dat("dia_chi_mac_dinh", mac);
        ra.dat("loai_dat", V::Tu(ld));
        ra.dat("loai_dat_mac_dinh", V::Tu(ldm));
        ra.dat("thoi_han", V::Ds(THOI_HAN.iter().map(|x| V::from(*x)).collect()));
        ra.dat(
            "nguon_goc",
            V::Ds(NGUON_GOC_DANH_SACH.iter().chain(&NGUON_GOC_THEM).map(|x| V::from(*x)).collect()),
        );
        ra.dat("giay_to_mac_dinh", V::Ds(vec![V::from("CCCD"), V::from(""), V::from("")]));
        ra.dat("dien_thoai", false);
        let quy_doi = crate::tuyen::ban_do::json::doc(quy_doi.as_bytes())?.v();
        ra.dat("goi_y_to", goi_y_quy_doi_to(&quy_doi)?);
        crate::tuyen::ban_do::json::in_ra(&V::Tu(ra))
    })?;
    let raw = serde_json::value::RawValue::from_string(String::from_utf8(than).map_err(|_| Loi::Nhuong("JSON không phải UTF-8"))?)
        .map_err(|_| Loi::Nhuong("không viết được JSON"))?;
    kn.tra(&raw).await
}
