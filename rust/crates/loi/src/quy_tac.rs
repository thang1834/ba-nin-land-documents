//! Quy tắc trên một dòng rà soát / báo cáo theo chữ cột BIEU 01 (scripts/ocr/validate.py, don_dkdd.is_ddk_row).

use crate::dia_chi;
use crate::gia::{Tu, V};
use crate::loi::Kq;
use crate::ma::{self, c_dong, la_cccd, la_ma_ddk, so_to_thua};
use crate::ngay::{self, Ngay, nam_sinh};
use crate::py::{self, cat};
use crate::quy_doi::{Bang, to_thua_bddc};

/// Bộ cột loại đất / diện tích.
pub const CAP_LOAI_DAT: [(&str, &str); 3] = [("Z", "AA"), ("AE", "AF"), ("AJ", "AK")];
/// Cột loại đất → cột nguồn gốc.
pub const CAP_NGUON_GOC: [(&str, &str); 3] = [("Z", "AB"), ("AE", "AG"), ("AJ", "AL")];
pub const MA_LOAI_DAT_MAU: [&str; 8] = ["ONT", "ODT", "CLN", "NTS", "BHK", "LUC", "LUK", "RSX"];
pub const LOAI_HO_SO: &str = "DDK";

const NGAY_SO_HONG: Ngay = Ngay {
    nam: 2009,
    thang: 12,
    ngay: 10,
};

const NGUON_GOC_DANH_SACH: [&str; 13] = [
    "Công nhận QSDĐ như giao đất không thu tiền sử dụng đất",
    "Công nhận QSDĐ như giao đất có thu tiền sử dụng đất",
    "Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất",
    "Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất",
    "Nhà nước giao đất không thu tiền sử dụng đất",
    "Nhà nước giao đất có thu tiền sử dụng đất",
    "Nhà nước giao đất để quản lý",
    "Nhận chuyển nhượng đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất",
    "Nhận chuyển nhượng đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất",
    "Được tặng cho đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất",
    "Được tặng cho đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất",
    "Nhận thừa kế đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất",
    "Nhận thừa kế đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất",
];

/// `row.get(k) in ('', None)`
fn trong(row: &Tu, k: &str) -> bool {
    row.lay(k).is_none_or(V::trong)
}

/// `str(row.get(k) or '')`
fn chu(row: &Tu, k: &str) -> Kq<String> {
    row.lay(k).map_or(Ok(String::new()), V::str_hoac)
}

/// `validate.to_date(v)`
fn ngay_cua(v: &V) -> Kq<Option<Ngay>> {
    Ok(match v.ngay() {
        Some(n) => Some(n),
        None => ngay::ngay(&v.str_hoac()?),
    })
}

/// `don_dkdd.is_ddk_row`: dòng thuộc hồ sơ đơn ĐKĐĐ
pub fn la_dong_ddk(row: &Tu) -> Kq<bool> {
    if row.lay("_loai_ho_so").and_then(V::chu) == Some(LOAI_HO_SO) {
        return Ok(true);
    }
    let (c, m) = (chu(row, "C")?, chu(row, "_ma_ho_so")?);
    let (c, m) = (cat(&c), cat(&m));
    Ok(c.strip_prefix(ma::TIEN_TO).is_some_and(|s| s.starts_with('_')) || la_ma_ddk(m) || m.starts_with(ma::MA_TAM_TIEN_TO))
}

/// `validate.origin`: nguồn gốc của một loại đất theo ngày cấp (sổ đỏ / sổ hồng); đơn chưa có giấy luôn theo sổ hồng
pub fn nguon_goc(ma: &V, ngay_cap: &V, la_don: bool) -> Kq<&'static str> {
    let ma = ma.str_hoac()?;
    let ma = cat(&ma).to_uppercase();
    let d = ngay_cua(ngay_cap)?;
    if ma.is_empty() || (d.is_none() && !la_don) {
        return Ok("");
    }
    let hong = la_don || d >= Some(NGAY_SO_HONG);
    let [khong_thu, co_thu] = if hong {
        [
            "Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất",
            "Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất",
        ]
    } else {
        [
            "Công nhận QSDĐ như giao đất không thu tiền sử dụng đất",
            "Công nhận QSDĐ như giao đất có thu tiền sử dụng đất",
        ]
    };
    Ok(if ma == "ONT" || ma == "ODT" { co_thu } else { khong_thu })
}

/// `validate.apply_origin` → [(cột, cũ, mới)] phải đổi (chưa ghi vào dòng)
pub fn ap_dung_nguon_goc(row: &Tu, giu_trong_danh_sach: bool) -> Kq<Vec<(&'static str, String, &'static str)>> {
    let la_don = la_dong_ddk(row)?;
    let mut doi = Vec::new();
    for (z, ng) in CAP_NGUON_GOC {
        let cu = chu(row, ng)?;
        let cu = cat(&cu);
        if giu_trong_danh_sach && (NGUON_GOC_DANH_SACH.contains(&py::nfc(cu).as_ref()) || cat(&chu(row, z)?).is_empty()) {
            continue;
        }
        let lay = |k| row.lay(k).unwrap_or(&V::Rong);
        let moi = nguon_goc(lay(z), lay("D"), la_don)?;
        if moi != cu && (!moi.is_empty() || !giu_trong_danh_sach) {
            doi.push((ng, cu.to_string(), moi));
        }
    }
    Ok(doi)
}

/// `validate.document_column` → (BB, BE)
pub fn cot_giay_to(row: &Tu) -> Kq<(&'static str, &'static str)> {
    let bb = if cat(&chu(row, "AZ")?).is_empty() { "" } else { "1" };
    Ok((bb, if la_cccd(&chu(row, "I")?) { "2" } else { "" }))
}

/// `validate.apply_bddc_address`: B, X, V / W, C (dòng đơn). `ma_xa`: mã xã theo địa chỉ (`dia_chi.commune_code`).
pub fn ap_dung_dia_chi_bddc(row: &mut Tu, ma_xa: &dyn Fn(&str) -> Kq<String>, bang: Option<&Bang>, don_vi: Option<&str>) -> Kq<()> {
    if row.lay("_dia_chi_goc").is_none() {
        let x = row.lay("X").filter(|x| x.co()).cloned();
        row.dat("_dia_chi_goc", x.unwrap_or_else(|| V::from("")));
    }
    let goc = chu(row, "_dia_chi_goc")?;
    let x = dia_chi::goc(&chu(row, "X")?);
    row.dat("X", x.as_str());
    row.dat("B", ma_xa(if x.is_empty() { &goc } else { &x })?);
    row.dat("_ly_do_vw", "");
    let chua = trong(row, "V") && trong(row, "W");
    if la_dong_ddk(row)? {
        if chua {
            let (t, u) = (chu(row, "T")?, chu(row, "U")?);
            row.dat("V", so_to_thua(&t));
            row.dat("W", so_to_thua(&u));
        }
        let c = c_dong(&chu(row, "B")?, &chu(row, "V")?, &chu(row, "W")?, &chu(row, "T")?, &chu(row, "U")?);
        row.dat("C", c);
    } else if chua {
        let (v, w, ly_do) = to_thua_bddc(&chu(row, "T")?, &chu(row, "U")?, &goc, bang, don_vi)?;
        row.dat("V", v);
        row.dat("W", w);
        row.dat("_ly_do_vw", ly_do);
    }
    Ok(())
}

/// `validate.required_columns`
pub fn cot_bat_buoc(row: &Tu) -> Kq<&'static [&'static str]> {
    Ok(if la_dong_ddk(row)? {
        &["C", "I", "J", "T", "U"]
    } else {
        &["C", "D", "I", "J"]
    })
}

/// `validate._j_only_year`
fn j_chi_nam(row: &Tu) -> bool {
    row.lay("J").is_some_and(|j| !j.trong() && j.ngay().is_none())
}

/// `validate.review_reason`: lý do dòng cần bổ sung (rỗng = hoàn chỉnh)
pub fn ly_do_xem_lai(row: &Tu) -> Kq<Vec<String>> {
    let mut ra: Vec<String> = cot_bat_buoc(row)?
        .iter()
        .filter(|k| trong(row, k))
        .map(|k| format!("Thiếu {k}"))
        .collect();
    if row.lay("_loai_ca_ho_so").is_some_and(V::co) {
        ra.push("Đồng chủ thiếu giấy tờ: loại cả hồ sơ (THIEU_GIAY_TO_DONG_CHU)".to_string());
    }
    if j_chi_nam(row) {
        let j = row.lay("J").unwrap_or(&V::Rong).str()?;
        ra.push(if nam_sinh(&j).is_empty() {
            format!("J chưa phải ngày đủ dd/mm/yyyy: \"{j}\"")
        } else {
            format!("J chỉ có năm sinh {j} (GCN không ghi ngày tháng)")
        });
    }
    if trong(row, "X") {
        ra.push("Thiếu địa chỉ thửa đất (X)".to_string());
    }
    for (a, b) in CAP_LOAI_DAT {
        if trong(row, a) != trong(row, b) {
            ra.push(format!("Chỉ có một trong hai cột {a}/{b} (loại đất / diện tích)"));
        }
    }
    Ok(ra)
}

/// `validate.classify`
pub fn classify(row: &Tu) -> Kq<String> {
    if row.lay("_loai_ca_ho_so").is_some_and(V::co) {
        return Ok("Thiếu GT đồng chủ (loại cả hồ sơ)".to_string());
    }
    let cot = cot_bat_buoc(row)?;
    let thieu: Vec<&str> = cot
        .iter()
        .copied()
        .filter(|&k| trong(row, k) || (k == "J" && j_chi_nam(row)))
        .collect();
    Ok(if thieu.is_empty() {
        format!("Đủ {}", cot.join(", "))
    } else {
        format!("Thiếu {}", thieu.join(", "))
    })
}
