//! Mẫu file báo cáo (tao_mau, _sheet_thon, _dong_loai, _cong_thuc_tong_thon, _o, _dau_bang, _trang_in): dựng thành lệnh sửa trên
//! sổ mới của openpyxl.

use loi::{Kq, Loi, py};

use crate::bang::{Canh, DoiKieu, GiaTri, Nen, Phong, So, Sua, Vung, chu_cot, mau};
use crate::{
    COT_CON, COT_MAY, COT_NGAY, COT_TAY, CauKhai, DD_NGAY, DD_SO, DONG_LOAI, DONG_NGOAI, DONG_THON, DONG_TONG, FONT, LOAI_DAT, MA_NGOAI,
    MAU_DAU_BANG, MAU_DO, MAU_NHAP, MAU_TONG, SHEET_TONG, SO_COT_GOC, SO_COT_THON, TIEN_TO_KY, ten_sheet,
};

/// Tham số định dạng của `_o`
#[derive(Clone, Copy)]
pub(crate) struct Dang {
    pub dam: bool,
    pub mau_chu: Option<&'static str>,
    pub nen: Option<&'static str>,
    pub dinh_dang: Option<&'static str>,
    pub canh: Option<&'static str>,
    pub doc: &'static str,
    pub xuong_dong: bool,
    pub vien: bool,
    /// `chu=True`: ô nhận chữ tự do — chữ "=…" ghi là ô chữ (`So::dat_chu`)
    pub chu: bool,
}

impl Default for Dang {
    fn default() -> Dang {
        Dang {
            dam: false,
            mau_chu: None,
            nen: None,
            dinh_dang: None,
            canh: None,
            doc: "center",
            xuong_dong: false,
            vien: true,
            chu: false,
        }
    }
}

/// `_o(ws, (dong, cot), gia_tri, …)`: ghi giá trị (khi có) rồi đặt phông, nền, dạng số, canh lề, viền
pub(crate) fn o(so: &mut So, sheet: &str, dong: u32, cot: u32, gia_tri: Option<GiaTri>, d: Dang) -> Kq<()> {
    match gia_tri {
        Some(v) if d.chu => so.dat_chu(sheet, dong, cot, v)?,
        Some(v) => so.dat(sheet, dong, cot, v)?,
        None => {}
    }
    let mong = || Some("thin".to_string());
    so.ap(Sua::Kieu {
        sheet: sheet.to_string(),
        dong,
        cot,
        doi: Box::new(DoiKieu {
            phong: Some(Phong {
                ten: Some(FONT.to_string()),
                co: Some(11.0),
                dam: Some(d.dam),
                mau: d.mau_chu.map(mau),
            }),
            nen: d.nen.map(|x| Nen {
                loai: Some("solid".to_string()),
                mau: Some(mau(x)),
            }),
            dinh_dang: d.dinh_dang.map(str::to_string),
            canh: Some(Canh {
                ngang: d.canh.map(str::to_string),
                doc: Some(d.doc.to_string()),
                xuong_dong: Some(d.xuong_dong),
            }),
            vien: d.vien.then(|| [mong(), mong(), mong(), mong()]),
        }),
    })
}

/// `_dau_bang(ws, vung, chu)`: ô tiêu đề bảng (gộp nếu là vùng)
pub(crate) fn dau_bang(so: &mut So, sheet: &str, vung: &str, chu: Option<&str>, mau_chu: Option<&'static str>) -> Kq<()> {
    let v = Vung::doc(vung).ok_or(Loi::KhongChac("vùng sai"))?;
    let d = Dang {
        dam: true,
        nen: Some(MAU_DAU_BANG),
        canh: Some("center"),
        xuong_dong: true,
        mau_chu,
        ..Dang::default()
    };
    for r in v.dong1..=v.dong2 {
        for c in v.cot1..=v.cot2 {
            o(so, sheet, r, c, None, d)?;
        }
    }
    if vung.contains(':') {
        so.gop(sheet, v)?;
    }
    so.dat(sheet, v.dong1, v.cot1, chu.map_or(GiaTri::Rong, GiaTri::from))
}

/// `_tham_chieu(ten, o)`: "='tên sheet'!o"
pub fn tham_chieu(ten: &str, o: &str) -> String {
    format!("='{}'!{o}", ten.replace('\'', "''"))
}

/// `_trang_in`
pub(crate) fn trang_in(so: &mut So, sheet: &str) -> Kq<()> {
    so.ap(Sua::TrangIn { sheet: sheet.to_string() })
}

/// `chu_thon(cap_xa)`: xã có "Thôn", phường có "TDP"; chưa biết → ""
pub fn chu_thon(cap_xa: &str) -> &'static str {
    match cap_xa {
        "Xã" => "Thôn",
        "Phường" => "TDP",
        _ => "",
    }
}

fn rong_cot(so: &mut So, sheet: &str, cot: &[f64]) -> Kq<()> {
    for (c, w) in (1u32..).zip(cot) {
        so.rong_cot(sheet, c, *w)?;
    }
    Ok(())
}

/// `tao_mau(ten_dia_ban, thon, cap_xa, ky)`: sổ báo cáo trắng (sheet TỔNG HỢP + mỗi thôn một sheet), dựng bằng lệnh sửa trên
/// `So::openpyxl()`. Không thôn nào (sau khi bỏ tên trống) → ValueError cùng câu.
pub fn tao_mau<S: AsRef<str>>(ten_dia_ban: &str, thon: &[S], cap_xa: &str, ky: &str, cau: &dyn CauKhai) -> Kq<So> {
    let thon: Vec<&str> = thon.iter().map(AsRef::as_ref).filter(|t| !py::cat(t).is_empty()).collect();
    if thon.is_empty() {
        return Err(Loi::GiaTri(format!(
            "không có thôn / TDP nào để tạo sheet — {}",
            cau.cau_khai_dia_ban("thon")
        )));
    }
    let (ten_dia_ban, goi) = (py::cat(ten_dia_ban), chu_thon(cap_xa));
    let mut so = So::openpyxl();
    let ws = so.doi_ten("Sheet", SHEET_TONG)?;
    let n = u32::try_from(thon.len()).map_err(|_| Loi::KhongChac("quá nhiều thôn"))?;
    let (cuoi, dong_tong) = (DONG_THON + n - 1, DONG_THON + n);
    so.gop(&ws, Vung::moi(1, 1, 1, SO_COT_GOC))?;
    so.gop(&ws, Vung::moi(2, 1, 2, SO_COT_GOC))?;
    let tieu_de = py::cat(&format!("{cap_xa} {ten_dia_ban}")).to_uppercase();
    let dam_giua = Dang {
        dam: true,
        canh: Some("center"),
        vien: false,
        ..Dang::default()
    };
    o(
        &mut so,
        &ws,
        1,
        1,
        Some(format!("BÁO CÁO TỔNG HỢP TIẾN ĐỘ CSDL ĐẤT ĐAI — {tieu_de}").into()),
        dam_giua,
    )?;
    let ky_o = format!("{TIEN_TO_KY} {ky}");
    o(&mut so, &ws, 2, 1, Some(ky_o.trim_end_matches(py::la_trang).into()), dam_giua)?;
    let ten_cot_b = match goi {
        "Thôn" => "Tên thôn",
        "TDP" => "Tên TDP",
        _ => "Tên thôn / TDP",
    };
    let dau: [(&str, Option<&str>); 20] = [
        ("A3:A5", Some("STT")),
        ("B3:B5", Some(ten_cot_b)),
        ("C3:C5", Some("Phân khai\n 2026")),
        ("D3:D5", Some("Phân khai \n2027")),
        ("E3:E5", Some("Tổng Phân khai 2026-2027")),
        ("F3:M3", Some(crate::TIEU_DE_TRONG)),
        ("F4:G4", Some("Đã cấp GCN")),
        ("H4", None),
        ("I4", None),
        ("J4:K4", Some("Đơn đăng ký")),
        ("L4:M4", Some("Đã bàn giao \nVPĐK")),
        ("F5", Some("Thu thập (GCN, CCCD)")),
        ("G5", Some("Hoàn thiện (Biểu 01)")),
        ("H5", None),
        ("I5", None),
        ("J5", Some("Thu thập Đơn đăng ký")),
        ("K5", Some("Hoàn thiện Đơn đăng ký")),
        ("L5", Some("Đã cấp GCN")),
        ("M5", Some("Đơn đăng ký")),
        ("N3:N5", Some("Còn phải làm")),
    ];
    for (vung, chu) in dau {
        dau_bang(&mut so, &ws, vung, chu, None)?;
    }
    for (r, cao) in [(3, 39.0), (4, 39.0), (5, 51.0)] {
        so.cao_dong(&ws, r, cao)?;
    }
    for (i, t) in (0u32..).zip(&thon) {
        let r = DONG_THON + i;
        so.cao_dong(&ws, r, 24.75)?;
        o(
            &mut so,
            &ws,
            r,
            1,
            Some(GiaTri::Nguyen(i64::from(i) + 1)),
            Dang {
                canh: Some("center"),
                ..Dang::default()
            },
        )?;
        o(
            &mut so,
            &ws,
            r,
            2,
            Some((*t).into()),
            Dang {
                chu: true,
                ..Dang::default()
            },
        )?;
        for c in 3..=SO_COT_GOC {
            o(
                &mut so,
                &ws,
                r,
                c,
                None,
                Dang {
                    dinh_dang: Some(DD_SO),
                    ..Dang::default()
                },
            )?;
        }
    }
    o(
        &mut so,
        &ws,
        dong_tong,
        1,
        None,
        Dang {
            dam: true,
            ..Dang::default()
        },
    )?;
    o(
        &mut so,
        &ws,
        dong_tong,
        2,
        Some("TỔNG CỘNG".into()),
        Dang {
            dam: true,
            ..Dang::default()
        },
    )?;
    for c in 3..=SO_COT_GOC {
        let cot = chu_cot(c);
        let v = (!matches!(c, 8 | 9)).then(|| GiaTri::Chu(format!("=SUM({cot}{DONG_THON}:{cot}{cuoi})")));
        o(
            &mut so,
            &ws,
            dong_tong,
            c,
            v,
            Dang {
                dam: true,
                dinh_dang: Some(DD_SO),
                ..Dang::default()
            },
        )?;
    }
    rong_cot(
        &mut so,
        &ws,
        &[4.2, 16.0, 9.4, 9.4, 11.0, 9.4, 10.4, 4.0, 4.0, 10.1, 10.4, 12.1, 12.6, 10.4],
    )?;
    so.ap(Sua::KhoaKhung {
        sheet: ws.clone(),
        o: format!("C{DONG_THON}"),
    })?;
    trang_in(&mut so, &ws)?;
    for t in &thon {
        let ten = so.them_sheet(&ten_sheet(t))?;
        sheet_thon(&mut so, &ten, t, goi)?;
    }
    crate::cap_nhat_khung(&mut so, None, cap_xa)?;
    Ok(so)
}

/// `_sheet_thon(ws, thon, goi)`
fn sheet_thon(so: &mut So, ws: &str, thon: &str, goi: &str) -> Kq<()> {
    so.gop(ws, Vung::moi(1, 1, 1, 11))?;
    so.gop(ws, Vung::moi(2, 1, 2, 11))?;
    let trai = Dang {
        dam: true,
        canh: Some("left"),
        vien: false,
        ..Dang::default()
    };
    let tieu_de = py::cat(&format!("{goi} {thon}")).to_uppercase();
    o(so, ws, 1, 1, Some(format!("THEO DÕI TIẾN ĐỘ — {tieu_de}").into()), trai)?;
    o(so, ws, 2, 1, Some(tham_chieu(SHEET_TONG, "A2").into()), trai)?;
    let dau: [(&str, &str); 14] = [
        ("A4:A6", "STT"),
        ("B4:B6", "Loại đất"),
        ("C4:C6", "Tổng phải làm"),
        ("D4:I4", "Triển khai thực hiện"),
        ("D5:E5", "Đã cấp GCN"),
        ("F5:G5", "Đơn đăng ký"),
        ("H5:I5", "Đã bàn giao \nVPĐK"),
        ("D6", "Thu thập (GCN, CCCD)"),
        ("E6", "Hoàn thiện (Biểu 01)"),
        ("F6", "Thu thập Đơn đăng ký"),
        ("G6", "Hoàn thiện Đơn đăng ký"),
        ("H6", "Đã cấp GCN"),
        ("I6", "Đơn đăng ký"),
        ("K4:K6", "Ngày thực hiện"),
    ];
    for (vung, chu) in dau {
        dau_bang(so, ws, vung, Some(chu), None)?;
    }
    dau_bang(so, ws, "J4:J6", Some("Còn lại phải làm"), Some(MAU_DO))?;
    for (r, cao) in [(4, 39.0), (5, 30.0), (6, 45.0), (DONG_TONG, 28.5)] {
        so.cao_dong(ws, r, cao)?;
    }
    for i in 0..LOAI_DAT.len() {
        dong_loai(so, ws, i)?;
    }
    for c in 1..=SO_COT_THON {
        o(
            so,
            ws,
            DONG_TONG,
            c,
            None,
            Dang {
                dam: true,
                nen: Some(MAU_TONG),
                dinh_dang: Some(DD_SO),
                ..Dang::default()
            },
        )?;
    }
    so.dat(ws, DONG_TONG, 2, "TỔNG CỘNG")?;
    cong_thuc_tong_thon(so, ws)?;
    rong_cot(so, ws, &[4.5, 22.0, 11.9, 9.4, 10.4, 10.1, 10.4, 12.1, 12.6, 11.0, 14.6])?;
    trang_in(so, ws)
}

/// `_dong_loai(ws, i)`: dòng thứ i của LOAI_DAT ở sheet thôn
pub(crate) fn dong_loai(so: &mut So, ws: &str, i: usize) -> Kq<()> {
    let Some(&(ma, nhan)) = LOAI_DAT.get(i) else {
        return Err(Loi::KhongChac("dòng loại đất ngoài bảng"));
    };
    let i32_ = u32::try_from(i).map_err(|_| Loi::KhongChac("dòng loại đất ngoài bảng"))?;
    let r = DONG_LOAI + i32_;
    so.cao_dong(ws, r, 21.75)?;
    o(
        so,
        ws,
        r,
        1,
        Some(GiaTri::Nguyen(i64::from(i32_) + 1)),
        Dang {
            canh: Some("center"),
            ..Dang::default()
        },
    )?;
    o(
        so,
        ws,
        r,
        2,
        Some(nhan.into()),
        Dang {
            xuong_dong: true,
            ..Dang::default()
        },
    )?;
    for (k, c) in COT_MAY.iter().chain(COT_TAY.iter()) {
        let nen = if (ma, *k) == (MA_NGOAI, "tong") { None } else { Some(MAU_NHAP) };
        o(
            so,
            ws,
            r,
            *c,
            None,
            Dang {
                nen,
                dinh_dang: Some(DD_SO),
                ..Dang::default()
            },
        )?;
    }
    let con = (ma != MA_NGOAI).then(|| GiaTri::Chu(format!("=C{r}-H{r}-I{r}")));
    o(
        so,
        ws,
        r,
        COT_CON,
        con,
        Dang {
            dinh_dang: Some(DD_SO),
            ..Dang::default()
        },
    )?;
    o(
        so,
        ws,
        r,
        COT_NGAY,
        None,
        Dang {
            nen: Some(MAU_NHAP),
            dinh_dang: Some(DD_NGAY),
            ..Dang::default()
        },
    )
}

/// `_cong_thuc_tong_thon(ws)`: dòng TỔNG CỘNG của sheet thôn
pub(crate) fn cong_thuc_tong_thon(so: &mut So, ws: &str) -> Kq<()> {
    for c in 3..10 {
        let cot = chu_cot(c);
        so.dat(ws, DONG_TONG, c, format!("=SUM({cot}{DONG_LOAI}:{cot}{DONG_NGOAI})"))?;
    }
    so.dat(ws, DONG_TONG, COT_CON, format!("=SUM(J{DONG_LOAI}:J{})", DONG_NGOAI - 1))
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Cau;

    impl CauKhai for Cau {
        fn cau_khai_dia_ban(&self, _: &str) -> String {
            String::new()
        }
    }

    /// Tên thôn (quản trị viên đặt) ở cột B của TỔNG HỢP đi `dat_chu` như `_o(…, chu=True)`: "=…" ghi là ô chữ; dòng tổng vẫn là công thức
    #[test]
    fn ten_thon_la_o_chu() {
        let so = tao_mau("X", &["=Thôn A", "Thôn B"], "Xã", "", &Cau).unwrap();
        let chu: Vec<(u32, u32, &GiaTri)> = so
            .cac_sua()
            .iter()
            .filter_map(|s| match s {
                Sua::DatChu { sheet, dong, cot, gia_tri } if sheet == SHEET_TONG => Some((*dong, *cot, gia_tri)),
                _ => None,
            })
            .collect();
        let a = GiaTri::Chu("=Thôn A".to_string());
        let b = GiaTri::Chu("Thôn B".to_string());
        assert_eq!(chu, vec![(DONG_THON, 2, &a), (DONG_THON + 1, 2, &b)]);
        assert!(
            so.cac_sua()
                .iter()
                .any(|s| matches!(s, Sua::Dat { gia_tri: GiaTri::Chu(f), .. } if f.starts_with("=SUM(")))
        );
    }
}
