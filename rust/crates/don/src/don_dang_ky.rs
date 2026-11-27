//! `tao_don` của ui/core/don_dang_ky.py: điền một trong ba mẫu đơn, chèn chữ ký, thêm trang CCCD.

use std::sync::LazyLock;

use docx::chu::{DoanPr, Kieu, chu_doan, chu_o, doan, run, run_voi, thay_doan};
use docx::xml::{Nut, The};
use docx::{TaiLieu, bang, mm, twip};
use loi::gia::{Tu, V};
use loi::{Kq, Loi, py};
use regex::Regex;

use crate::MacDinh;
use crate::chu::{
    CHO_CCCD, CHO_DAI, CHO_HEP, CHO_NGAN, cac_thua, cham, chung_rieng, dien_tich, dong_cham, giay_to, gon, hoac, ma, nam_sinh, ngay_hoac,
    o, o_hoac, so_ngay, so_thang, thoi_diem, thoi_han,
};
use crate::don_word::{self, Thua};
use crate::so_dt::mau as mau_re;

const CHU_KY_CAO_MM: f64 = 15.0;
const THE_RONG_MM: f64 = 85.6;

/// Điền mẫu `mau` ("dat_o" / "nn1" / "nnN"; nội dung `tep`, tên file `ten_tep` cho câu lỗi) bằng các ô `d`.
/// `chu_ky`: PNG (None / rỗng = không có); `cccd`: ảnh các mặt thẻ (bỏ mặt rỗng).
pub fn tao_don(tep: &[u8], ten_tep: &str, mau: &str, d: &Tu, md: &MacDinh, chu_ky: Option<&[u8]>, cccd: &[&[u8]]) -> Kq<TaiLieu> {
    if d.lay("chung_quyen").is_some_and(|v| !v.rong()) {
        // trang Mẫu số 15a (`_them_trang_chung_quyen` — chép mẫu khác vào phần khổ ngang mới): chưa làm
        return Err(Loi::KhongChac("đơn chung quyền"));
    }
    if mau == "nnN" {
        // trang Danh sách các thửa đất khổ ngang (`_bang_thua_ngang` — phần riêng, độ rộng cột theo nội dung; 27/11/2026): chưa làm
        return Err(Loi::KhongChac("đơn nhiều thửa"));
    }
    let mut tl = TaiLieu::doc(tep)?;
    let chu_ky = chu_ky.filter(|b| !b.is_empty());
    let ngay = ngay_hoac(d.lay("ngay"), md.hom_nay)?;
    let dia_danh = hoac(o_hoac(d, "dia_danh", &md.dia_danh)?, CHO_NGAN);
    let o_ = |k: &str, cho: usize| Ok::<_, Loi>(hoac(o(d, k)?, cho));
    let mut dl = Vec::new();
    let mut dat = |k: &str, v: String| dl.push((format!("{{{{{k}}}}}"), v));
    dat("HO_TEN", o_("ho_ten", 16)?.to_uppercase());
    dat("NAM_SINH", hoac(nam_sinh(d.lay("nam_sinh"))?, 6));
    dat("SO_CCCD", o_("cccd", CHO_CCCD)?);
    dat("DIA_CHI_CHU", o_("dia_chi", CHO_DAI)?);
    dat("DIEN_THOAI", o_("dien_thoai", 8)?);
    dat("EMAIL", o_("email", 9)?);
    dat("DIA_DANH", dia_danh.clone());
    dat("NGAY", so_ngay(ngay));
    dat("THANG", so_thang(ngay));
    dat("NAM", ngay.nam.to_string());
    let ds = if mau == "nnN" { cac_thua(d)? } else { Vec::new() };
    if mau == "nnN" {
        let so = if ds.is_empty() { cham(CHO_NGAN) } else { ds.len().to_string() };
        dat("SO_LUONG_THUA", so);
    } else {
        let (chung, rieng) = chung_rieng(d.lay("dien_tich"), d.lay("dt_chung"))?;
        dat("SO_THUA", o_("thua", CHO_NGAN)?);
        dat("SO_TO", o_("to", CHO_NGAN)?);
        dat("DIA_CHI_THUA", o_("dia_chi_thua", CHO_DAI)?);
        dat("DIEN_TICH", hoac(dien_tich(d.lay("dien_tich"))?, CHO_HEP));
        dat("DT_CHUNG", chung);
        dat("DT_RIENG", rieng);
        dat("DT_QUAN_LY", cham(CHO_HEP));
        dat("LOAI_DAT", hoac(ma(d.lay("loai_dat"))?, CHO_HEP));
        dat("THOI_DIEM", hoac(thoi_diem(d.lay("thoi_diem"))?, CHO_HEP));
        dat("THOI_HAN", hoac(thoi_han(d.lay("thoi_han"))?, CHO_NGAN));
        dat("NGUON_GOC", o_("nguon_goc", CHO_DAI)?);
    }
    let than = tl.than_mut()?;
    if chu_ky.is_some() {
        bot_dong_trong(than, 3);
    }
    don_word::dat_kinh_gui(than, &hoac(o_hoac(d, "kinh_gui", &md.kinh_gui)?, CHO_DAI))?;
    dat_giay_to(than, giay_to(d)?)?;
    don_word::thay_o(than, &dl)?;
    don_word::chuan_dong_ngay(than)?;
    if mau == "nnN" {
        let mot = |t: &&Tu| {
            Ok(Thua {
                so_thua: o(t, "thua")?,
                so_to: o(t, "to")?,
                dia_chi: o(t, "dia_chi")?,
                dien_tich: dien_tich(t.lay("dien_tich"))?,
                loai_dat: ma(t.lay("loai_dat"))?,
                thoi_han: thoi_han(t.lay("thoi_han"))?,
                nguon_goc: o(t, "nguon_goc")?,
            })
        };
        let thua = ds.iter().map(mot).collect::<Kq<Vec<_>>>()?;
        don_word::bang_thua(&mut tl, &thua, ngay, &dia_danh, None)?;
    }
    let sot = don_word::con_sot(tl.than_mut()?)?;
    if !sot.is_empty() {
        let sot: Vec<String> = sot.into_iter().collect();
        return Err(Loi::GiaTri(format!("Mẫu \"{ten_tep}\" còn ô chưa điền được: {}", sot.join(", "))));
    }
    if let Some(k) = chu_ky {
        dat_chu_ky(&mut tl, k, &o(d, "ho_ten")?.to_uppercase())?;
    }
    let cccd: Vec<&[u8]> = cccd.iter().copied().filter(|a| !a.is_empty()).collect();
    if !cccd.is_empty() {
        trang_cccd(&mut tl, &cccd)?;
    }
    Ok(tl)
}

/// `_dat_giay_to`: các dòng (1), (2), (3) dưới "3. Những giấy tờ nộp kèm theo".
fn dat_giay_to(than: &mut The, gt: &[V]) -> Kq<()> {
    static DONG: LazyLock<Regex> = LazyLock::new(|| mau_re(r"^[\s\x1c-\x1f]*\((\d)\)"));
    let mut trong = false;
    for p in than.cac_mut().filter(|t| t.ten == "w:p") {
        if !trong {
            trong = py::cat(&chu_doan(p)).starts_with("3. Những giấy tờ");
            continue;
        }
        let s = chu_doan(p);
        let Some(k) = DONG.captures(&s).and_then(|m| py::so_nguyen(m.get(1)?.as_str())) else {
            break;
        };
        let v = match usize::try_from(k).unwrap_or(0).checked_sub(1) {
            Some(i) => gt.get(i),
            // "(0)": Python lấy phần tử cuối
            None => Some(gt.last().ok_or(Loi::KhongChac("dòng giấy tờ số 0"))?),
        };
        let v = gon(v)?;
        let chu = if v.is_empty() {
            format!("({k}){}", dong_cham())
        } else {
            format!("({k}) {v}")
        };
        thay_doan(p, &chu)?;
    }
    Ok(())
}

/// `_bot_dong_trong`: bỏ tối đa `toi_da` đoạn trống phía trên mục 1 (giữ đoạn trống đầu tiên).
fn bot_dong_trong(than: &mut The, toi_da: usize) {
    let mut bo = vec![];
    for (i, n) in than.con.iter().enumerate() {
        let Nut::The(p) = n else { continue };
        if p.ten != "w:p" {
            continue;
        }
        let s = chu_doan(p);
        let s = py::cat(&s);
        if s.starts_with("1.") {
            break;
        }
        if s.is_empty() && p.tim("w:drawing").is_none() && p.tim("w:br").is_none() {
            bo.push(i);
        }
    }
    for i in bo.into_iter().skip(1).take(toi_da).rev() {
        than.con.remove(i);
    }
}

/// `_dat_chu_ky`: ảnh chữ ký + họ tên in hoa dưới khối ký (ô đầu tiên của mỗi bảng có "ghi rõ họ tên", chưa có ảnh).
fn dat_chu_ky(tl: &mut TaiLieu, png: &[u8], ten: &str) -> Kq<()> {
    for i in docx::vi_tri_con(tl.than()?, "w:tbl") {
        let Some(Nut::The(t)) = tl.than()?.con.get(i) else { continue };
        let can_ky = |o: &&bang::O| {
            let c = bang::o_tai(t, **o);
            c.is_some_and(|c| chu_o(c).contains("ghi rõ họ tên") && c.tim("w:drawing").is_none())
        };
        let Some(vi_tri) = bang::cac_o(t)?.iter().flatten().find(can_ky).copied() else {
            continue;
        };
        let r = tl.run_anh(png, None, Some(mm(CHU_KY_CAO_MM)))?;
        let Some(c) = tl.than_mut()?.o(i).and_then(|t| bang::o_tai_mut(t, vi_tri)) else {
            continue;
        };
        // thụt trái của đoạn đầu ô
        let ind = c.con_dau("w:p").and_then(|p| p.con_dau("w:pPr"));
        let trai = match ind {
            Some(p) => docx::do_dai(p, "w:ind", "w:left")?.map(twip),
            None => None,
        };
        let giua = DoanPr {
            canh: Some("center"),
            sau: Some(0),
            trai,
            ..DoanPr::default()
        };
        let pr_anh = DoanPr {
            truoc: Some(twip(mm(1.0))),
            ..giua.clone()
        };
        c.them(doan(&pr_anh, vec![r]));
        if !ten.is_empty() {
            let dam = Kieu {
                dam: true,
                ..Kieu::default()
            };
            c.them(doan(&giua, vec![run(ten, dam)?]));
        }
    }
    Ok(())
}

/// `_them_trang_cccd`: trang cuối, các mặt thẻ đúng cỡ thật.
fn trang_cccd(tl: &mut TaiLieu, anh: &[&[u8]]) -> Kq<()> {
    let ngat = The::voi("w:br", &[("w:type", "page")]);
    tl.them(doan(&DoanPr::default(), vec![run_voi(ngat)]))?;
    for (i, a) in anh.iter().enumerate() {
        let r = tl.run_anh(a, Some(mm(THE_RONG_MM)), None)?;
        let pr = DoanPr {
            canh: Some("center"),
            truoc: Some(twip(mm(if i > 0 { 12.0 } else { 6.0 }))),
            sau: Some(0),
            ..DoanPr::default()
        };
        tl.them(doan(&pr, vec![r]))?;
    }
    Ok(())
}
