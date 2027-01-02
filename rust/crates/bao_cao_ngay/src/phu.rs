//! Câu ghi chú của TỔNG HỢP (cau_phan_khai, _so_viet) và ba sheet cuối file dựng lại mỗi lượt (nhom_thon_cu, nhom_quy_doi,
//! nhom_luu_y, _sheet_phu, dung_sheet_dia_ban, dung_sheet_luu_y).

use loi::chu::chuan_tdp;
use loi::gia::V;
use loi::ngay::Ngay;
use loi::thon::{Nhom, ThonCu, chu_thon, chu_thon_dau, xa_cu_cua_thon_cu};
use loi::to::chuoi_day_to;
use loi::ui_core::tien_do::muc_xa_cu;
use loi::{Kq, Loi, py};

use crate::bang::{GiaTri, So, Sua, Vung};
use crate::mau::{Dang, o, trang_in};
use crate::so_lieu::{ThongKe, ds_cua};
use crate::{
    CAU_LY_DO_CHUA_KHOP, CHUA_KHAI, CauKhai, DONG_COT_PHU, LY_DO_CHUA_KHOP, MAU_DAU_BANG, SHEET_LUU_Y, SHEET_QUY_DOI, SHEET_THON_CU,
    TIEU_DE_NGOAI,
};

/// Nhóm dòng của một sheet phụ: mỗi nhóm một STT, mỗi dòng các ô (bỏ STT)
pub type NhomDong = Vec<Vec<Vec<GiaTri>>>;

/// `_so_viet(n)`: "12.345"
pub fn so_viet(n: impl Into<i128>) -> String {
    let n: i128 = n.into();
    let s = n.unsigned_abs().to_string();
    let mut ra = String::new();
    for (i, c) in s.chars().enumerate() {
        if i > 0 && (s.len() - i).is_multiple_of(3) {
            ra.push('.');
        }
        ra.push(c);
    }
    if n < 0 { format!("-{ra}") } else { ra }
}

/// `cau_phan_khai(tk, cap_xa)`: câu ghi chú cách tính của bảng TỔNG HỢP; chữ thôn theo cấp địa bàn (#1677):
/// phường → TDP, đặc khu → thôn / TDP, xã / chưa biết cấp → thôn như cũ
pub fn cau_phan_khai(tk: &ThongKe, cap_xa: &str) -> String {
    let t = chu_thon(cap_xa);
    let mut cau = vec![format!(
        "Tổng phân khai 2026-2027 là số thửa của danh sách phân loại (Bước 1) chia theo {t} dựa trên tờ bản đồ của {t} (Phân khai \
         2026 / 2027 nhập tay nếu chia theo năm, không cộng vào tổng). Danh sách có {} thửa",
        so_viet(tk.thua)
    )];
    if tk.chung != 0 {
        cau.push(format!(
            "{} thửa ở tờ chung của nhiều {t} tính cho mọi {t} có tờ đó nên cộng các {t} ra {} — dòng TỔNG CỘNG ghi số thửa không \
             trùng: {}",
            so_viet(tk.chung),
            so_viet(tk.tinh),
            so_viet(i128::from(tk.thua) - i128::from(tk.chua_gan))
        ));
    }
    if tk.chua_gan != 0 {
        cau.push(format!("{} thửa ở tờ chưa gán {t} chưa tính cho {t} nào", so_viet(tk.chua_gan)));
    }
    let mut cau = format!("{}.", cau.join("; "));
    if tk.ngoai != 0 {
        let chi_tiet: Vec<String> = CAU_LY_DO_CHUA_KHOP
            .iter()
            .zip(tk.ly_do_chua_khop)
            .filter(|(_, n)| *n != 0)
            .map(|((ma, chu), n)| {
                if *ma == "thon_khac" {
                    format!(
                        "{} thửa trùng thửa của danh sách nhưng ở tờ của {t} khác (có thể là số tờ xã cũ)",
                        so_viet(n)
                    )
                } else {
                    format!("{} thửa {chu}", so_viet(n))
                }
            })
            .collect();
        let chi_tiet = chi_tiet.join(", ");
        let them = if chi_tiet.is_empty() {
            String::new()
        } else {
            format!(": {chi_tiet}")
        };
        cau += &format!(
            " {} thửa trên hồ sơ đã thu chưa khớp được với danh sách phân khai — không có nghĩa là nằm ngoài phân khai{them}. Các thửa \
             này tính riêng ở khối {TIEU_DE_NGOAI}, không tính vào Còn phải làm (chi tiết ở sheet {SHEET_LUU_Y}).",
            so_viet(tk.ngoai)
        );
    }
    cau
}

fn nguyen(v: Option<&V>) -> Kq<i64> {
    match v {
        Some(V::So(n)) => Ok(*n),
        _ => Err(Loi::KhongChac("mục của bảng quy đổi thiếu số nguyên")),
    }
}

/// {k: v} theo `chuan_tdp(k)`: khóa trùng thì giá trị sau thắng (dict comprehension)
fn tra<'a, T>(ds: &'a [(String, T)], khoa: &str) -> Option<&'a T> {
    ds.iter().rev().find(|(k, _)| chuan_tdp(k) == khoa).map(|(_, v)| v)
}

/// `nhom_thon_cu(thon, to_thon, thon_cu, quy_doi)`: dòng của sheet TỜ BẢN ĐỒ THÔN CŨ
pub fn nhom_thon_cu<S: AsRef<str>>(thon: &[S], to_thon: &Nhom, thon_cu: &ThonCu, quy_doi: Option<&V>) -> Kq<Vec<Vec<Vec<String>>>> {
    let xa_cu = muc_xa_cu(quy_doi.unwrap_or(&V::Rong))?;
    let mac_dinh: Nhom = vec![(CHUA_KHAI.to_string(), Vec::new())];
    let mut ra = Vec::new();
    for t in thon.iter().map(AsRef::as_ref) {
        let k = chuan_tdp(t);
        let to2: &[String] = tra(to_thon, &k).map_or(&[], Vec::as_slice);
        let cu = tra(thon_cu, &k).filter(|x| !x.is_empty()).unwrap_or(&mac_dinh);
        let mut nhom = Vec::new();
        for (ten, ds) in cu {
            let xa = xa_cu_cua_thon_cu(ds, to2, &xa_cu)?.and_then(|i| xa_cu.get(i));
            let mut moi = Vec::new();
            if let Some(x) = xa {
                for d in ds.iter().filter(|d| py::isdigit(d)) {
                    let n = py::so_nguyen(d).ok_or(Loi::KhongChac("số tờ không đổi được thành số"))?;
                    if x.to_tu <= n && n <= x.to_den {
                        moi.push(n.checked_add(x.cong).ok_or(Loi::KhongChac("số tờ quá lớn"))?.to_string());
                    }
                }
            }
            let hien = chuoi_day_to(to2)?;
            nhom.push(vec![
                t.to_string(),
                if hien.is_empty() { CHUA_KHAI.to_string() } else { hien },
                ten.clone(),
                xa.map_or(String::new(), |x| x.ten.clone()),
                chuoi_day_to(ds)?,
                chuoi_day_to(&moi)?,
            ]);
        }
        ra.push(nhom);
    }
    Ok(ra)
}

/// `str(v)` của một giá trị trong bảng quy đổi
fn chu_v(v: &V) -> Kq<String> {
    v.str()
}

/// Giá trị một ô từ giá trị của bảng quy đổi
fn o_v(v: &V) -> Kq<GiaTri> {
    Ok(match v {
        V::Rong => GiaTri::Rong,
        V::Chu(s) => GiaTri::Chu(s.clone()),
        V::So(n) => GiaTri::Nguyen(*n),
        V::Thuc(f) => GiaTri::Thuc(*f),
        V::Dung(b) => GiaTri::Dung(*b),
        _ => return Err(Loi::KhongChac("giá trị bảng quy đổi không ghi được vào ô")),
    })
}

fn cong_tran(a: i64, b: i64) -> Kq<i64> {
    a.checked_add(b).ok_or(Loi::KhongChac("số tờ quá lớn"))
}

/// `nhom_quy_doi(quy_doi)`: dòng của sheet QUY ĐỔI TỜ BẢN ĐỒ
pub fn nhom_quy_doi(quy_doi: Option<&V>) -> Kq<NhomDong> {
    let khoang = |a: i64, b: i64| if a == b { a.to_string() } else { format!("{a}-{b}") };
    let xa_cu = ds_cua(quy_doi, "xa_cu")?;
    let mut muc: Vec<(GiaTri, &V)> = Vec::new();
    if xa_cu.is_empty() {
        for x in ds_cua(quy_doi, "mac_dinh")? {
            muc.push((GiaTri::from("(cả địa bàn)"), x));
        }
    } else {
        for x in xa_cu {
            let ten = x.lay("ten").filter(|t| t.co()).map_or(Ok(GiaTri::from("")), o_v)?;
            muc.push((ten, x));
        }
    }
    let mut ra = NhomDong::new();
    for (ten, x) in muc {
        let (tu, den) = (nguyen(x.lay("to_tu"))?, nguyen(x.lay("to_den"))?);
        let cong_v = x.lay("cong").ok_or(Loi::KhongChac("mục của bảng quy đổi thiếu cộng"))?;
        let cong = nguyen(Some(cong_v))?;
        let doi: Vec<String> = match x.lay("to_doi_thua").filter(|v| v.co()) {
            None => Vec::new(),
            Some(V::Ds(d)) => d.iter().map(chu_v).collect::<Kq<_>>()?,
            Some(_) => return Err(Loi::KhongChac("to_doi_thua không phải danh sách")),
        };
        ra.push(vec![vec![
            ten,
            khoang(tu, den).into(),
            o_v(cong_v)?,
            khoang(cong_tran(tu, cong)?, cong_tran(den, cong)?).into(),
            chuoi_day_to(&doi)?.into(),
        ]]);
    }
    if ra.is_empty() {
        ra.push(vec![vec![CHUA_KHAI.into(), "".into(), "".into(), "".into(), "".into()]]);
    }
    Ok(ra)
}

/// `nhom_luu_y(tk, bo_qua, cap_xa)`: dòng của sheet LƯU Ý; chữ thôn theo cấp địa bàn (#1677):
/// phường → TDP, đặc khu → thôn / TDP, xã / chưa biết cấp → thôn như cũ (tên chế độ "Tách theo thôn" giữ nguyên)
pub fn nhom_luu_y<S: AsRef<str>>(tk: &ThongKe, bo_qua: &[S], cau: &dyn CauKhai, cap_xa: &str) -> Kq<NhomDong> {
    let t = chu_thon(cap_xa);
    let mut ra = NhomDong::new();
    if tk.chua_gan != 0 {
        let to: Vec<&str> = tk.to_chua_gan.iter().map(|(t, _)| t.as_str()).collect();
        let mut nhom = vec![vec![
            format!("Thửa ở tờ chưa gán {t}").into(),
            GiaTri::Nguyen(tk.chua_gan),
            format!(
                "Tờ {} chưa gán cho {t} nào nên thửa ở các tờ này không tính vào Tổng phân khai của {t} nào và không nằm trong dòng \
                 TỔNG CỘNG. Cách xử lý: {} rồi cập nhật lại báo cáo.",
                chuoi_day_to(&to)?,
                cau.cau_khai_dia_ban_cap("to", cap_xa)
            )
            .into(),
        ]];
        for (t, n) in &tk.to_chua_gan {
            nhom.push(vec![format!("Tờ {t}").into(), GiaTri::Nguyen(*n), "".into()]);
        }
        ra.push(nhom);
    }
    if tk.chung != 0 {
        ra.push(vec![vec![
            format!("Thửa ở tờ chung của nhiều {t}").into(),
            GiaTri::Nguyen(tk.chung),
            format!(
                "Tính cho mọi {t} có tờ đó (như Bước 1 chế độ Tách theo thôn): cộng Tổng phân khai các {t} ra {}, dòng TỔNG CỘNG ghi \
                 số thửa không trùng {}.",
                so_viet(tk.tinh),
                so_viet(i128::from(tk.thua) - i128::from(tk.chua_gan))
            )
            .into(),
        ]]);
    }
    if tk.ngoai != 0 {
        let mut nhom = vec![vec![
            "Thửa trên hồ sơ chưa khớp danh sách phân khai".into(),
            GiaTri::Nguyen(tk.ngoai),
            format!(
                "Hồ sơ đã thu nhưng thửa chưa khớp được với danh sách phân loại Bước 1 — chưa chắc nằm ngoài phân khai, xem ba lý do \
                 bên dưới. Tính riêng ở dòng / khối {TIEU_DE_NGOAI}, không tính vào Còn phải làm."
            )
            .into(),
        ]];
        for ((_, nhan, giai_thich), n) in LY_DO_CHUA_KHOP.iter().zip(tk.ly_do_chua_khop) {
            if n != 0 {
                nhom.push(vec![
                    nhan.replace("{thon}", t).into(),
                    GiaTri::Nguyen(n),
                    giai_thich.replace("{thon}", t).into(),
                ]);
            }
        }
        ra.push(nhom);
    }
    if tk.don_quy_doi != 0 {
        ra.push(vec![vec![
            "Thửa trên đơn ghi số tờ theo xã cũ — đã quy đổi".into(),
            GiaTri::Nguyen(tk.don_quy_doi),
            format!(
                "Ô tờ của đơn (cột T) ghi số tờ theo bản đồ xã cũ; quy đổi theo bảng quy đổi tờ của địa bàn ra đúng một thửa của danh sách \
                 phân loại thuộc {t} đã thu đơn nên đã tính là khớp. Nên sửa ô T, U ở trang Rà soát OCR về số tờ / thửa hiện hành."
            )
            .into(),
        ]]);
    }
    if tk.khong_thon != 0 {
        ra.push(vec![vec![
            format!("Thửa trên hồ sơ không xác định được {t}").into(),
            GiaTri::Nguyen(tk.khong_thon),
            format!("Tờ chưa gán {t} và phiên OCR không mang tên {t}: không tính vào báo cáo.").into(),
        ]]);
    }
    if !bo_qua.is_empty() {
        let ds: Vec<&str> = bo_qua.iter().map(AsRef::as_ref).collect();
        ra.push(vec![vec![
            format!("{} chưa có số liệu", chu_thon_dau(cap_xa)).into(),
            "".into(),
            format!(
                "{} — chưa có thửa của danh sách phân loại lẫn hồ sơ đã thu: sheet của {t} giữ nguyên.",
                ds.join(", ")
            )
            .into(),
        ]]);
    }
    if ra.is_empty() {
        ra.push(vec![vec!["Không có lưu ý".into(), "".into(), "".into()]]);
    }
    Ok(ra)
}

/// `_sheet_phu(wb, ten, tieu_de, chu_thich, cot, nhom, so_cot_gop)`: dựng lại sheet `ten` ở cuối file
fn sheet_phu(so: &mut So, ten: &str, tieu_de: &str, chu_thich: &str, cot: &[(&str, f64)], nhom: &NhomDong, so_cot_gop: u32) -> Kq<()> {
    if so.co(ten) {
        so.xoa_sheet(ten)?;
    }
    let ws = so.them_sheet(ten)?;
    let cot: Vec<(&str, f64)> = std::iter::once(("STT", 5.0)).chain(cot.iter().copied()).collect();
    let n = u32::try_from(cot.len()).map_err(|_| Loi::KhongChac("quá nhiều cột"))?;
    for (r, chu, dam) in [(1, tieu_de, true), (2, chu_thich, false)] {
        so.gop(&ws, Vung::moi(r, 1, r, n))?;
        o(
            so,
            &ws,
            r,
            1,
            Some(chu.into()),
            Dang {
                dam,
                canh: Some("left"),
                xuong_dong: true,
                vien: false,
                ..Dang::default()
            },
        )?;
    }
    so.cao_dong(&ws, 2, 33.0)?;
    for (c, (chu, rong)) in (1u32..).zip(&cot) {
        let d = Dang {
            dam: true,
            nen: Some(MAU_DAU_BANG),
            canh: Some("center"),
            xuong_dong: true,
            ..Dang::default()
        };
        o(so, &ws, DONG_COT_PHU, c, Some((*chu).into()), d)?;
        so.rong_cot(&ws, c, *rong)?;
    }
    let mut r = DONG_COT_PHU + 1;
    for (i, dong) in (1i64..).zip(nhom) {
        for (j, d) in (0u32..).zip(dong) {
            let cac = std::iter::once(GiaTri::Nguyen(i)).chain(d.iter().cloned());
            for (c, v) in (1u32..).zip(cac) {
                let v = (j == 0 || c > so_cot_gop + 1).then_some(v);
                o(
                    so,
                    &ws,
                    r + j,
                    c,
                    v,
                    Dang {
                        canh: Some(if c == 1 { "center" } else { "left" }),
                        xuong_dong: true,
                        chu: true,
                        ..Dang::default()
                    },
                )?;
            }
        }
        let dai = u32::try_from(dong.len()).map_err(|_| Loi::KhongChac("quá nhiều dòng"))?;
        if dai > 1 {
            for c in 1..=so_cot_gop + 1 {
                so.gop(&ws, Vung::moi(r, c, r + dai - 1, c))?;
            }
        }
        r += dai;
    }
    so.ap(Sua::KhoaKhung {
        sheet: ws.clone(),
        o: format!("A{}", DONG_COT_PHU + 1),
    })?;
    trang_in(so, &ws)
}

/// `dung_sheet_dia_ban(wb, thon, to_thon, thon_cu, quy_doi)`: dựng lại SHEET_THON_CU và SHEET_QUY_DOI ở cuối file
pub fn dung_sheet_dia_ban<S: AsRef<str>>(so: &mut So, thon: &[S], to_thon: &Nhom, thon_cu: &ThonCu, quy_doi: Option<&V>) -> Kq<()> {
    let co_cu = thon_cu.iter().any(|(_, x)| !x.is_empty());
    let nhom: NhomDong = nhom_thon_cu(thon, to_thon, thon_cu, quy_doi)?
        .into_iter()
        .map(|n| n.into_iter().map(|d| d.into_iter().map(GiaTri::Chu).collect()).collect())
        .collect();
    let chu_thich = format!(
        "Tờ hiện hành: số tờ bản đồ địa chính đang dùng (2 cấp) — Tổng phân khai của thôn đếm thửa theo các tờ này. Tờ của thôn cũ: số tờ \
         theo xã cũ, trước quy đổi (3 cấp); bảng quy đổi ở sheet {SHEET_QUY_DOI}.{}",
        if co_cu {
            ""
        } else {
            " Địa bàn chưa khai thôn cũ gộp vào thôn."
        }
    );
    sheet_phu(
        so,
        SHEET_THON_CU,
        "TỜ BẢN ĐỒ CỦA THÔN VÀ THÔN CŨ GỘP VÀO",
        &chu_thich,
        &[
            ("Thôn / TDP", 16.0),
            ("Tờ hiện hành của thôn (2 cấp)", 42.0),
            ("Thôn cũ gộp vào", 22.0),
            ("Xã cũ", 12.0),
            ("Tờ của thôn cũ (số tờ xã cũ, 3 cấp)", 36.0),
            ("Tờ hiện hành tương ứng (sau quy đổi)", 36.0),
        ],
        &nhom,
        2,
    )?;
    let quy_doi_dung = quy_doi.filter(|q| q.co());
    let thon_xa = match quy_doi_dung.and_then(|q| q.lay("thon_xa_cu")).filter(|x| x.co()) {
        None => Vec::new(),
        Some(V::Tu(t)) => {
            t.0.iter()
                .map(|(k, x)| Ok(format!("{k} → {}", chu_v(x)?)))
                .collect::<Kq<Vec<_>>>()?
        }
        Some(_) => return Err(Loi::KhongChac("thon_xa_cu không phải dict")),
    };
    let them = if thon_xa.is_empty() {
        String::new()
    } else {
        format!(" Xã cũ mặc định của thôn: {}.", thon_xa.join(", "))
    };
    sheet_phu(
        so,
        SHEET_QUY_DOI,
        "BẢNG QUY ĐỔI TỜ BẢN ĐỒ: TỜ THEO XÃ CŨ (3 CẤP) → TỜ HIỆN HÀNH (2 CẤP)",
        &format!("Tờ hiện hành = tờ theo xã cũ + số cộng thêm; tờ ngoài khoảng của xã cũ giữ nguyên số.{them}"),
        &[
            ("Xã cũ", 18.0),
            ("Tờ theo xã cũ (3 cấp)", 20.0),
            ("Cộng thêm", 12.0),
            ("Tờ hiện hành (2 cấp)", 20.0),
            ("Tờ đã đánh lại số thửa (số hiện hành)", 40.0),
        ],
        &nhom_quy_doi(quy_doi)?,
        0,
    )?;
    so.ap(Sua::SheetMo { vi_tri: 0 })
}

/// `dung_sheet_luu_y(wb, ngay, thong_ke, bo_qua, cap_xa)`: dựng lại sheet LƯU Ý (cuối file)
pub fn dung_sheet_luu_y<S: AsRef<str>>(so: &mut So, ngay: Ngay, tk: &ThongKe, bo_qua: &[S], cau: &dyn CauKhai, cap_xa: &str) -> Kq<()> {
    sheet_phu(
        so,
        SHEET_LUU_Y,
        "LƯU Ý KHI ĐỌC BÁO CÁO",
        &format!("Ghi lại mỗi lượt cập nhật — lượt gần nhất: {ngay}. Dòng \"Tờ …\" dưới một lưu ý là số thửa của từng tờ."),
        &[("Lưu ý", 40.0), ("Số thửa", 12.0), ("Giải thích", 110.0)],
        &nhom_luu_y(tk, bo_qua, cau, cap_xa)?,
        0,
    )?;
    so.ap(Sua::SheetMo { vi_tri: 0 })
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Ô dữ liệu của sheet phụ đi `dat_chu` như `_o(…, chu=True)`: tên thôn "=…" ở TỜ BẢN ĐỒ THÔN CŨ ghi là ô chữ, không thành công thức
    #[test]
    fn ten_thon_sheet_phu_la_o_chu() {
        let mut so = So::openpyxl();
        dung_sheet_dia_ban(&mut so, &["=Thôn A"], &Nhom::new(), &ThonCu::new(), None).unwrap();
        let a = GiaTri::Chu("=Thôn A".to_string());
        let dong = DONG_COT_PHU + 1;
        assert!(so.cac_sua().iter().any(
            |s| matches!(s, Sua::DatChu { sheet, dong: d, cot: 2, gia_tri } if sheet == SHEET_THON_CU && *d == dong && *gia_tri == a)
        ));
        assert!(
            !so.cac_sua()
                .iter()
                .any(|s| matches!(s, Sua::Dat { sheet, gia_tri: GiaTri::Chu(f), .. } if sheet == SHEET_THON_CU && f.starts_with('=')))
        );
    }
}
