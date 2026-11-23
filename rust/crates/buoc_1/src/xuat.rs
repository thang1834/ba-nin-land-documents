//! Dựng sheet ra: export_land_sheet (to_excel của pandas), format_sheet_header, add_sheet_dropdowns.

use crate::bang::{Bang, Cot, Kieu, suy};
use crate::doc::{chu_cot, make_key};
use crate::gia::{O, P};
use crate::trang::{Chon, DANG_PANDAS, KieuO, ToMau, Trang, vung};
use crate::{COL_CHU, COL_DIA_CHI, COL_DIEN_TICH, COL_MA, COL_NGUON, COL_TDP, COL_THU_HOI, COL_THUA, COL_TO, DanhMuc, Thoat};

/// `get_land_name`
pub fn get_land_name(p: &P, dm: &DanhMuc) -> String {
    if p.la_na() {
        return String::new();
    }
    let s = p.str();
    if loi::py::cat(&s).is_empty() {
        return String::new();
    }
    let ma = loi::ma::primary_land_code(&s);
    dm.ten(&ma).map_or_else(|| "Chưa có trong danh mục".to_string(), str::to_string)
}

/// Giá trị pandas ghi vào ô (`_format_value` + `_value_with_fmt`): thiếu → '', ngày giờ → kèm dạng số, time → chuỗi.
fn o_pandas(p: &P) -> Result<(O, Option<&'static str>), Thoat> {
    if p.la_na() {
        return Ok((O::Chu(String::new()), None));
    }
    Ok(match p.py() {
        P::Nguyen(n) => (O::Nguyen(n), None),
        P::Thuc(x) if x.is_infinite() => (O::Chu(if x > 0.0 { "inf" } else { "-inf" }.into()), None),
        P::Thuc(x) => (O::Thuc(x), None),
        P::Dung(b) => (O::Dung(b), None),
        P::Ts(d) | P::Dt(d) => (O::Ngay(d), Some(DANG_PANDAS)),
        P::Chu(s) => (O::Chu(s), None),
        x => (O::Chu(x.str()), None),
    })
}

/// `DataFrame.to_excel(writer, sheet_name, index=False)` vào sheet mới: dòng 1 tên cột, dữ liệu từ dòng 2.
pub fn to_excel(df: &Bang, ten: &str) -> Result<Trang, Thoat> {
    let mut ws = Trang::moi(ten);
    for (c, t) in df.ten.iter().enumerate() {
        ws.gan(1, c + 1, O::Chu(t.clone()))?;
    }
    for (c, cot) in df.cot.iter().enumerate() {
        for (i, p) in cot.gt.iter().enumerate() {
            let (gt, dang) = o_pandas(p)?;
            ws.gan_pandas(i + 2, c + 1, gt, dang)?;
        }
    }
    Ok(ws)
}

pub const SHEET_CO_CHU: [&str; 4] = ["Đất ở - Có chủ", "Đất ở - Chưa có chủ", "NN - Có chủ", "NN - Chưa có chủ"];

/// `export_land_sheet`: bỏ cột nội bộ, thêm STT / Mã tờ-thửa / Tên loại đất, đưa TDP lên cột 3, rồi to_excel.
pub fn export_land_sheet(df: &Bang, ten: &str, dm: &DanhMuc) -> Result<Trang, Thoat> {
    let mut bo = vec!["STT", "Mã tờ-thửa", "Tên loại đất", "_key", "_chu", COL_THU_HOI];
    if SHEET_CO_CHU.contains(&ten) {
        bo.extend(["Loại đất", "Có chủ"]);
    } else if ten == "Đất khác" {
        bo.push("Loại đất");
    }
    let mut out = df.clone();
    out.bo_cot(&bo);
    let n = out.n;
    let stt: Vec<P> = (1..=n).map(|i| P::Nguyen(i64::try_from(i).unwrap_or(i64::MAX))).collect();
    out.chen(0, "STT", Cot::moi(Kieu::I64, stt));
    let ma: Vec<String> = (0..n).map(|i| make_key(&out.gia(i, COL_TO), &out.gia(i, COL_THUA))).collect();
    out.chen(1, "Mã tờ-thửa", Cot::ds_chu(ma));
    if let Some(c) = out.lay_ra(COL_TDP) {
        out.chen(2, COL_TDP, c);
    }
    if let Some(i) = out.vi_tri("Có chủ") {
        // Cột số (int64 / float64 — cột "Có chủ" có sẵn trong file nguồn, đi theo dòng UBND): map tra chỉ mục bool nên mọi ô ra nan
        let cot_so = out.cot.get(i).is_some_and(|c| matches!(c.kieu, Kieu::I64 | Kieu::F64));
        let gt: Vec<P> = (0..n)
            .map(|r| {
                // map({True: …, False: …}) trên cột object: khóa so bằng == của Python (1 và 1.0 cũng là True); khác → nan
                if cot_so {
                    return P::Nan;
                }
                let so = match out.gia(r, "Có chủ").py() {
                    P::Dung(b) => Some(f64::from(u8::from(b))),
                    P::Nguyen(n) => Some(n as f64),
                    P::Thuc(x) => Some(x),
                    _ => None,
                };
                match so {
                    Some(1.0) => P::chu("Đã có"),
                    Some(0.0) => P::chu("Chưa có"),
                    _ => P::Nan,
                }
            })
            .collect();
        if let Some(c) = out.cot.get_mut(i) {
            *c = suy(gt);
        }
    }
    if let Some(i) = out.vi_tri(COL_MA) {
        let gt: Vec<P> = (0..n).map(|r| P::Chu(get_land_name(&out.gia(r, COL_MA), dm))).collect();
        out.chen(i + 1, "Tên loại đất", Cot::tu_ham(Kieu::Obj, gt));
    }
    to_excel(&out, ten)
}

const LEFT: [&str; 6] = [COL_CHU, COL_DIA_CHI, "Tên loại đất", "Loại đất", "Lý do", "Khác biệt"];
const RONG: [(&str, f64); 17] = [
    ("STT", 7.0),
    ("Mã tờ-thửa", 16.0),
    ("Tên loại đất", 36.0),
    ("Xã 2 cấp", 12.0),
    ("Xã 3 cấp", 12.0),
    (COL_TO, 12.0),
    (COL_THUA, 14.0),
    (COL_CHU, 25.0),
    (COL_DIA_CHI, 30.0),
    (COL_DIEN_TICH, 12.0),
    (COL_MA, 12.0),
    ("Loại đất", 15.0),
    ("Có chủ", 10.0),
    ("Lý do", 40.0),
    ("Khác biệt", 60.0),
    (COL_NGUON, 22.0),
    (COL_TDP, 16.0),
];

/// `format_sheet_header`: chèn dòng tiêu đề cấp 1 (gộp ô), kiểu hai dòng tiêu đề, canh dữ liệu, chiều cao, độ rộng cột.
pub fn format_sheet_header(ws: &mut Trang) -> Result<(), Thoat> {
    let max_col = ws.max_col();
    let col_names: Vec<O> = (1..=max_col).map(|c| ws.gia(1, c)).collect();
    for c in 1..=max_col {
        ws.o_mut(1, c); // ws[1] tạo ô thiếu
    }
    ws.chen_dong_1();
    // {str(tên): cột} — tên trùng: cột sau thắng, vị trí của lần đầu
    let mut col_map: Vec<(String, usize)> = Vec::new();
    for (i, t) in col_names.iter().enumerate() {
        if matches!(t, O::Trong) {
            continue;
        }
        let k = t.str();
        match col_map.iter_mut().find(|(x, _)| *x == k) {
            Some(o) => o.1 = i + 1,
            None => col_map.push((k, i + 1)),
        }
    }
    let lay = |t: &str| col_map.iter().find(|(x, _)| x == t).map(|(_, i)| *i);
    let (xa2, xa3) = (lay("Xã 2 cấp"), lay("Xã 3 cấp"));
    let mut so_to: Vec<usize> = col_map.iter().filter(|(t, _)| t.contains(COL_TO)).map(|(_, i)| *i).collect();
    let mut so_thua: Vec<usize> = col_map.iter().filter(|(t, _)| t.contains(COL_THUA)).map(|(_, i)| *i).collect();
    so_to.sort_unstable();
    so_thua.sort_unstable();
    let (chu, dia_chi) = (lay(COL_CHU), lay(COL_DIA_CHI));

    if let (Some(a), Some(b)) = (xa2, xa3) {
        ws.gop_o(1, a, 1, b)?;
        ws.gan(1, a, O::Chu("Tên đơn vị hành chính cấp xã".into()))?;
    }
    if so_to.len() >= 2 && so_thua.len() >= 2 {
        ws.gop_o(1, so_to[0], 1, so_thua[0])?;
        ws.gan(1, so_to[0], O::Chu("Thửa đất 2 cấp".into()))?;
        ws.gop_o(1, so_to[1], 1, so_thua[1])?;
        ws.gan(1, so_to[1], O::Chu("Thửa đất 3 cấp".into()))?;
    }
    if let Some(c) = chu {
        ws.gop_o(1, c, 1, max_col)?;
        ws.gan(1, c, O::Chu("Thông tin bổ sung tham khảo".into()))?;
    }
    for c in 1..=max_col {
        ws.o_mut(1, c).kieu = KieuO::T1;
        ws.o_mut(2, c).kieu = KieuO::T2;
    }
    let max_row = ws.max_row();
    for r in 3..=max_row {
        for c in 1..=max_col {
            let ten = col_names.get(c - 1).cloned().unwrap_or(O::Trong);
            let k = if ten.la(COL_DIA_CHI) {
                KieuO::DiaChi
            } else if LEFT.iter().any(|l| ten.la(l)) {
                KieuO::Trai
            } else {
                KieuO::Giua
            };
            ws.o_mut(r, c).kieu = k;
        }
    }
    ws.cao.insert(1, 40.0);
    ws.cao.insert(2, 30.0);
    for (t, i) in &col_map {
        let w = RONG.iter().find(|(k, _)| t.contains(k)).map_or(12.0, |(_, w)| *w);
        *ws.rong_cot(*i) = w;
    }
    if let Some(c) = dia_chi {
        let mut w = 30usize;
        for r in 3..=ws.max_row() {
            let v = ws.gia(r, c);
            let s = crate::gia::P::tu_o(&v).str_hoac_rong();
            w = w.max(loi::py::dai(&s) + 4);
        }
        *ws.rong_cot(c) = w.min(255) as f64;
    }
    for c in [3, 4] {
        *ws.rong_cot(c) *= 1.5;
    }
    Ok(())
}

pub const TEN_DANH_MUC: &str = "_DANH_MUC";
const CHON_TEN: [&str; 4] = ["Mã loại đất", "Tên loại đất", "Loại đất", "Có chủ"];

/// `add_sheet_dropdowns`: sheet ẩn _DANH_MUC (thêm cuối `so`) và danh sách chọn ở các sheet `du_lieu` (chỉ số trong `so`).
pub fn add_sheet_dropdowns(so: &mut Vec<Trang>, du_lieu: &[usize], dm: &DanhMuc) -> Result<(), Thoat> {
    let mut ma: Vec<String> = dm.0.iter().map(|(k, _)| k.clone()).collect();
    ma.sort();
    ma.dedup();
    let mut ten: Vec<String> = dm.0.iter().map(|(_, v)| v.clone()).collect();
    ten.sort();
    ten.dedup();
    let chu = |v: Vec<String>| v.into_iter().map(O::Chu).collect::<Vec<O>>();
    let mut choices: Vec<Vec<O>> = vec![
        chu(ma),
        chu(ten),
        chu(["Đất ở", "Đất nông nghiệp", "Đất UBND", "Đất khác", "Chưa phân loại"]
            .map(String::from)
            .to_vec()),
        chu(vec!["Đã có".into(), "Chưa có".into()]),
    ];
    let vi_tri = |o: &O| CHON_TEN.iter().position(|t| o.la(t));
    for &i in du_lieu {
        let Some(ws) = so.get(i) else { continue };
        for c in 1..=ws.max_col() {
            let Some(k) = vi_tri(&ws.gia(2, c)) else { continue };
            for r in 3..=ws.max_row() {
                let v = ws.gia(r, c);
                let co = !matches!(v, O::Trong) && !loi::py::cat(&v.str()).is_empty();
                if let Some(ds) = choices.get_mut(k)
                    && co
                    && !ds.iter().any(|x| x.bang(&v))
                {
                    ds.push(v);
                }
            }
        }
    }
    let mut lookup = Trang::moi(TEN_DANH_MUC);
    for (c, (t, ds)) in CHON_TEN.iter().zip(&choices).enumerate() {
        lookup.gan(1, c + 1, O::Chu((*t).into()))?;
        for (r, v) in ds.iter().enumerate() {
            lookup.gan(r + 2, c + 1, v.clone())?;
        }
    }
    lookup.an = true;
    so.push(lookup);

    for &i in du_lieu {
        let Some(ws) = so.get_mut(i) else { continue };
        for c in 1..=ws.max_col() {
            let ten = ws.gia(2, c);
            let Some(k) = vi_tri(&ten) else { continue };
            let src = chu_cot(k + 1);
            let end = choices.get(k).map_or(0, Vec::len) + 1;
            let target = vung(c, 3, ws.max_row().max(3));
            ws.chon.push(Chon {
                o: target.clone(),
                cong_thuc: format!("INDIRECT(\"'_DANH_MUC'!${src}$2:${src}${end}\")"),
                tieu_de: CHON_TEN.get(k).copied().unwrap_or_default().to_string(),
            });
            let huong_dan = "Hướng dẫn".to_string();
            if k <= 1 {
                ws.ghi_chu.insert(
                    (2, c),
                    (
                        "Chọn mã và tên tương ứng trong danh mục. Hai dropdown độc lập, không tự đồng bộ khi sửa. Các sheet phân loại chỉ được tạo lại khi chạy script.".into(),
                        huong_dan,
                    ),
                );
            } else if k == 3 {
                ws.ghi_chu.insert(
                    (2, c),
                    ("Đã có: xanh; Chưa có: đỏ. Chọn trạng thái trong dropdown.".into(), huong_dan),
                );
                for (gt, nen, mau) in [("Đã có", "00C6EFCE", "00006100"), ("Chưa có", "00FFC7CE", "009C0006")] {
                    let uu_tien = ws.to_mau.iter().map(|t| t.uu_tien).max().unwrap_or(0) + 1;
                    ws.to_mau.push(ToMau {
                        o: target.clone(),
                        cong_thuc: format!("\"{gt}\""),
                        uu_tien,
                        nen: nen.into(),
                        chu: mau.into(),
                    });
                }
            }
        }
    }
    Ok(())
}
