//! Điền file báo cáo (dien_sheet_thon, cap_nhat_khung, dien_ky_tu_dong, dien_bao_cao, ghi_nhap_tay, ghi_ky) và các hàm tìm dòng
//! của sheet TỔNG HỢP (_sheet_tong, dong_tong_hop, _dong_tong_cong, _o_ghi_chu).

use loi::chu::chuan_tdp;
use loi::ngay::Ngay;
use loi::{Kq, Loi, py};

use crate::bang::{GiaTri, Sheet, So, Sua, Vung, chu_cot};
use crate::doc::{la_tu_dem, so as so_nguyen, so_tay};
use crate::mau::{Dang, cong_thuc_tong_thon, dau_bang, dong_loai, o, tham_chieu};
use crate::so_lieu::{SoLieuO, SoLieuThon, ThongKe};
use crate::{
    COT_MAY, COT_NGAY, COT_PHAN_KHAI, COT_TAY, DD_NGAY, DD_SO, DONG_LOAI, DONG_NGOAI, DONG_THON, DONG_TONG, LOAI_DAT, MA_NGOAI, MAU_NHAP,
    MAU_TU, O_NGOAI_TRONG_TONG, O_THON_TRONG_TONG, SHEET_TONG, SO_COT_GOC, TIEN_TO_GHI_CHU, TIEN_TO_KY, TIEU_DE_NGOAI, TIEU_DE_TRONG,
    cau_phan_khai, khoa_tdp, khop_sheet_tdp,
};

/// {mã loại: [số H, số I tự đếm]} của một sheet thôn
pub type TuDemThon = Vec<(String, [Option<i64>; 2])>;
/// {tên sheet: TuDemThon}
pub type TuDem = Vec<(String, TuDemThon)>;

pub(crate) fn lay<'a, K: PartialEq<str> + 'a, V>(ds: &'a [(K, V)], khoa: &str) -> Option<&'a V> {
    ds.iter().find(|(k, _)| *k == *khoa).map(|(_, v)| v)
}

/// `_sheet_tong(wb)` → tên sheet TỔNG HỢP (khớp không phân biệt hoa thường / dạng dấu)
pub fn sheet_tong(so: &So) -> Kq<String> {
    let k = chuan_tdp(SHEET_TONG);
    so.sheet
        .iter()
        .find(|s| chuan_tdp(&s.ten) == k)
        .map(|s| s.ten.clone())
        .ok_or_else(|| {
            Loi::GiaTri(format!(
                "file báo cáo không có sheet {SHEET_TONG} — không phải file theo mẫu hiện hành: đổi tên / xóa file để chương trình tạo lại \
             theo mẫu"
            ))
        })
}

/// `dong_tong_hop(ws)`: {khóa thôn: số dòng} của sheet TỔNG HỢP (cột B từ dòng 6 tới trước dòng TỔNG CỘNG)
pub fn dong_tong_hop(sh: &Sheet) -> Kq<Vec<(String, u32)>> {
    let tong = chuan_tdp("TỔNG CỘNG");
    let mut ra: Vec<(String, u32)> = Vec::new();
    for r in DONG_THON..=sh.dong_cuoi() {
        let v = sh.gt(r, 2);
        if v.trong() {
            continue;
        }
        let ten = v.chu();
        if chuan_tdp(&ten) == tong {
            break;
        }
        let k = khoa_tdp(&ten)?;
        if lay(&ra, &k).is_none() {
            ra.push((k, r));
        }
    }
    Ok(ra)
}

/// `_dong_tong_cong(ws)`: số dòng TỔNG CỘNG của sheet TỔNG HỢP
pub fn dong_tong_cong(sh: &Sheet) -> Option<u32> {
    let tong = chuan_tdp("TỔNG CỘNG");
    (DONG_THON..=sh.dong_cuoi()).find(|&r| chuan_tdp(&sh.gt(r, 2).chu_hoac_rong()) == tong)
}

/// `_o_ghi_chu(ws)` → dòng của ô ghi chú (cột A, cách dòng TỔNG CỘNG một dòng) khi ô trống hoặc đang là ghi chú của chương trình
pub fn o_ghi_chu(sh: &Sheet) -> Option<u32> {
    let r = dong_tong_cong(sh)? + 2;
    let v = sh.gt(r, 1);
    (v.trong() || v.chu().starts_with(TIEN_TO_GHI_CHU)).then_some(r)
}

fn dat_ngay(so: &mut So, ws: &str, r: u32, ngay: Ngay) -> Kq<()> {
    so.dat(ws, r, COT_NGAY, GiaTri::ngay(ngay))?;
    so.dinh_dang(ws, r, COT_NGAY, DD_NGAY)
}

fn la_tu(so: &So, ws: &str, r: u32, c: u32) -> Kq<bool> {
    Ok(la_tu_dem(so.sh(ws)?.o(r, c), &so.mac_dinh))
}

fn hai_tay(so: &So, ws: &str, r: u32) -> Kq<[i64; 2]> {
    let sh = so.sh(ws)?;
    Ok([so_nguyen(sh.gt(r, 8))?, so_nguyen(sh.gt(r, 9))?])
}

/// `dien_sheet_thon(ws, ngay, so_lieu, tu_dem_cu, tu_dem)` → (số dòng đổi, tu_dem {mã loại: [H, I] tự đếm})
pub fn dien_sheet_thon(so: &mut So, ws: &str, ngay: Ngay, so_lieu: &[SoLieuO; 7], tu_dem_cu: Option<&TuDemThon>) -> Kq<(usize, TuDemThon)> {
    let mut doi = 0;
    let mut tu_dem = TuDemThon::new();
    for (i, ((ma, _), s)) in LOAI_DAT.iter().zip(so_lieu).enumerate() {
        let r = DONG_LOAI + u32::try_from(i).unwrap_or(0);
        let cu: Vec<i64> = {
            let sh = so.sh(ws)?;
            let mut v = Vec::with_capacity(6);
            for c in 4..=9 {
                v.push(so_nguyen(sh.gt(r, c))?);
            }
            v
        };
        for (k, c) in COT_MAY {
            if (*ma, k) != (MA_NGOAI, "tong") {
                so.dat(ws, r, c, s.may(k))?;
            }
        }
        let mut td = [None, None];
        for (j, (_, c)) in COT_TAY.iter().enumerate() {
            let v = so_tay(so.sh(ws)?.gt(r, *c))?;
            let tu = la_tu(so, ws, r, *c)?;
            let truoc = tu_dem_cu.and_then(|t| lay(t, ma)).and_then(|x| x.get(j).copied().flatten());
            let Some(sk) = s.giao(j) else {
                if let Some(o) = td.get_mut(j) {
                    *o = truoc;
                }
                continue;
            };
            if v.is_none() || (tu && (truoc.is_none() || v == truoc)) {
                so.dat(ws, r, *c, sk)?;
                so.to_nen(ws, r, *c, MAU_TU)?;
                if let Some(o) = td.get_mut(j) {
                    *o = Some(sk);
                }
            } else if tu {
                so.to_nen(ws, r, *c, MAU_NHAP)?;
            }
        }
        tu_dem.push(((*ma).to_string(), td));
        let h = hai_tay(so, ws, r)?;
        let moi = [s.thu_gcn, s.hoan_gcn, s.thu_don, s.hoan_don, h[0], h[1]];
        if cu != moi {
            dat_ngay(so, ws, r, ngay)?;
            doi += 1;
        }
    }
    Ok((doi, tu_dem))
}

/// `cap_nhat_khung(wb, thong_ke)`: đưa workbook về khung hiện hành (khối O–T, dòng Chưa khớp danh sách, công thức TỔNG HỢP ↔ sheet
/// thôn); có thong_ke thì ghi Tổng phân khai không trùng của dòng TỔNG CỘNG và dòng "Ghi chú: …"
pub fn cap_nhat_khung(so: &mut So, thong_ke: Option<&ThongKe>, cap_xa: &str) -> Kq<()> {
    let wt = sheet_tong(so)?;
    let (dong, dong_tong) = {
        let sh = so.sh(&wt)?;
        (dong_tong_hop(sh)?, dong_tong_cong(sh))
    };
    if so.sh(&wt)?.gt(3, 15).trong() {
        let dau = [
            ("O3:T3", TIEU_DE_NGOAI),
            ("O4:P4", "Đã cấp GCN"),
            ("Q4:R4", "Đơn đăng ký"),
            ("S4:T4", "Đã bàn giao \nVPĐK"),
            ("O5", "Thu thập (GCN, CCCD)"),
            ("P5", "Hoàn thiện (Biểu 01)"),
            ("Q5", "Thu thập Đơn đăng ký"),
            ("R5", "Hoàn thiện Đơn đăng ký"),
            ("S5", "Đã cấp GCN"),
            ("T5", "Đơn đăng ký"),
        ];
        for (vung, chu) in dau {
            dau_bang(so, &wt, vung, Some(chu), None)?;
        }
        for (c, w) in (15u32..).zip([9.4, 10.4, 10.1, 10.4, 12.1, 12.6]) {
            so.rong_cot(&wt, c, w)?;
        }
    }
    so.dat(&wt, 3, 6, TIEU_DE_TRONG)?;
    so.dat(&wt, 3, 15, TIEU_DE_NGOAI)?;
    for c in [8, 9] {
        so.ap(Sua::AnCot { sheet: wt.clone(), cot: c })?;
    }
    for (k, ten) in khop_sheet_tdp(&so.ten_sheet())?.0 {
        if so.sh(&ten)?.gt(DONG_NGOAI, 2).trong() {
            dong_loai(so, &ten, LOAI_DAT.len() - 1)?;
        }
        so.dat(&ten, DONG_NGOAI, 2, LOAI_DAT[LOAI_DAT.len() - 1].1)?;
        cong_thuc_tong_thon(so, &ten)?;
        let Some(&r) = lay(&dong, &k) else { continue };
        let tc = tham_chieu(&ten, "");
        let o_thon = tc.get(1..).unwrap_or("");
        so.dat(&wt, r, 5, format!("={o_thon}C{DONG_TONG}"))?;
        so.dat(&wt, r, SO_COT_GOC, format!("={o_thon}J{DONG_TONG}"))?;
        for (c, cot) in O_THON_TRONG_TONG {
            so.dat(&wt, r, c, format!("={o_thon}{cot}{DONG_TONG}-{o_thon}{cot}{DONG_NGOAI}"))?;
        }
        for (c, cot) in O_NGOAI_TRONG_TONG {
            o(
                so,
                &wt,
                r,
                c,
                Some(format!("={o_thon}{cot}{DONG_NGOAI}").into()),
                Dang {
                    dinh_dang: Some(DD_SO),
                    ..Dang::default()
                },
            )?;
        }
    }
    if let Some(dt) = dong_tong {
        for (c, _) in O_NGOAI_TRONG_TONG {
            let cot = chu_cot(c);
            let v = format!("=SUM({cot}{DONG_THON}:{cot}{})", dt - 1);
            o(
                so,
                &wt,
                dt,
                c,
                Some(v.into()),
                Dang {
                    dam: true,
                    dinh_dang: Some(DD_SO),
                    ..Dang::default()
                },
            )?;
        }
        if let Some(tk) = thong_ke {
            so.dat(&wt, dt, 5, tk.thua.checked_sub(tk.chua_gan).ok_or(Loi::KhongChac("số quá lớn"))?)?;
        }
        so.dat(&wt, dt, SO_COT_GOC, format!("=E{dt}-L{dt}-M{dt}"))?;
    }
    let Some(tk) = thong_ke else { return Ok(()) };
    let Some(r) = o_ghi_chu(so.sh(&wt)?) else { return Ok(()) };
    let vung = Vung::moi(r, 1, r, SO_COT_GOC);
    if !so.sh(&wt)?.gop.contains(&vung) {
        so.gop(&wt, vung)?;
    }
    let chu = format!("{TIEN_TO_GHI_CHU} {}", cau_phan_khai(tk, cap_xa));
    o(
        so,
        &wt,
        r,
        1,
        Some(chu.into()),
        Dang {
            canh: Some("left"),
            doc: "top",
            xuong_dong: true,
            vien: false,
            ..Dang::default()
        },
    )?;
    so.cao_dong(&wt, r, 90.0)
}

/// `MAU_KY_TU_DONG.fullmatch(ky)`: "đến dd/mm/yyyy" (chữ số mọi bộ, như `\d`)
fn la_ky_tu_dong(ky: &str) -> bool {
    let Some(con) = ky.strip_prefix("đến ") else { return false };
    let c: Vec<char> = con.chars().collect();
    c.len() == 10
        && c.iter()
            .enumerate()
            .all(|(i, &x)| if i == 2 || i == 5 { x == '/' } else { py::la_d(x) })
}

/// `dien_ky_tu_dong(wb, ngay)`: kỳ theo dõi chưa ai nhập tay → "đến dd/mm/yyyy"
pub fn dien_ky_tu_dong(so: &mut So, ngay: Ngay) -> Kq<()> {
    let wt = sheet_tong(so)?;
    let a2 = so.sh(&wt)?.gt(2, 1).chu_hoac_rong();
    let ky = py::cat(a2.strip_prefix(TIEN_TO_KY).unwrap_or(&a2));
    if ky.is_empty() || la_ky_tu_dong(ky) {
        ghi_ky(so, Some(&format!("đến {ngay}")))?;
    }
    Ok(())
}

/// Kết quả của `dien_bao_cao`
#[derive(Debug, Clone, PartialEq)]
pub struct KqDien {
    pub ngay: Ngay,
    /// {tên sheet: (số liệu, số dòng đổi)}
    pub tdp: Vec<(String, SoLieuThon, usize)>,
    pub tu_dem: TuDem,
    pub canh_bao: Vec<String>,
}

/// `dien_bao_cao(wb, ngay, so_lieu, tu_dem_cu, thong_ke, cap_xa)`
pub fn dien_bao_cao(
    so: &mut So,
    ngay: Ngay,
    so_lieu: &[(String, SoLieuThon)],
    tu_dem_cu: Option<&TuDem>,
    thong_ke: Option<&ThongKe>,
    cap_xa: &str,
) -> Kq<KqDien> {
    let mut kq = KqDien {
        ngay,
        tdp: Vec::new(),
        tu_dem: Vec::new(),
        canh_bao: Vec::new(),
    };
    for (ten, s) in so_lieu {
        let cu = tu_dem_cu.and_then(|t| lay(t, ten));
        let (doi, td) = dien_sheet_thon(so, ten, ngay, &s.loai, cu)?;
        kq.tu_dem.push((ten.clone(), td));
        kq.tdp.push((ten.clone(), s.clone(), doi));
    }
    cap_nhat_khung(so, thong_ke, cap_xa)?;
    dien_ky_tu_dong(so, ngay)?;
    so.ap(Sua::TinhLaiKhiMo)?;
    Ok(kq)
}

/// `ghi_nhap_tay(wb, thon, phan_khai, ban_giao, ngay)`: phân khai (2026, 2027) → TỔNG HỢP C, D; bàn giao {mã loại: (GCN, đơn)} →
/// sheet thôn H, I (số → số tay nền nhập; None → ô tự đếm giữ, ô số tay xóa). Thôn không có trong file → ValueError cùng câu.
pub fn ghi_nhap_tay(so: &mut So, thon: &str, phan_khai: &[Option<i64>], ban_giao: &[(String, Vec<Option<i64>>)], ngay: Ngay) -> Kq<()> {
    let (khop, _) = khop_sheet_tdp(&so.ten_sheet())?;
    let wt = sheet_tong(so)?;
    let k = khoa_tdp(thon)?;
    let r = lay(&dong_tong_hop(so.sh(&wt)?)?, &k).copied();
    let (Some(r), Some(ws)) = (r, lay(&khop, &k).cloned()) else {
        return Err(Loi::GiaTri(format!("thôn \"{thon}\" không có trong file báo cáo")));
    };
    for (c, v) in COT_PHAN_KHAI.iter().zip(phan_khai) {
        so.dat(&wt, r, *c, v.map_or(GiaTri::Rong, GiaTri::Nguyen))?;
    }
    for (i, (ma, _)) in LOAI_DAT.iter().enumerate() {
        let Some(bg) = lay(ban_giao, ma) else { continue };
        let dong = DONG_LOAI + u32::try_from(i).unwrap_or(0);
        let doc = |so: &So| -> Kq<[Option<i64>; 2]> {
            let sh = so.sh(&ws)?;
            Ok([so_tay(sh.gt(dong, 8))?, so_tay(sh.gt(dong, 9))?])
        };
        let cu = doc(so)?;
        for ((_, c), v) in COT_TAY.iter().zip(bg) {
            if let Some(v) = v {
                so.dat(&ws, dong, *c, *v)?;
                so.to_nen(&ws, dong, *c, MAU_NHAP)?;
            } else if !la_tu(so, &ws, dong, *c)? {
                so.xoa_gia_tri(&ws, dong, *c)?;
            }
        }
        if cu != doc(so)? {
            dat_ngay(so, &ws, dong, ngay)?;
        }
    }
    so.ap(Sua::TinhLaiKhiMo)
}

/// `ghi_ky(wb, ky)`: ô A2 của TỔNG HỢP "Kỳ theo dõi: <ky>"
pub fn ghi_ky(so: &mut So, ky: Option<&str>) -> Kq<()> {
    let wt = sheet_tong(so)?;
    let gon = py::cac_tu(ky.unwrap_or("")).collect::<Vec<_>>().join(" ");
    let chu = format!("{TIEN_TO_KY} {gon}");
    so.dat(&wt, 2, 1, chu.trim_end_matches(py::la_trang))?;
    so.ap(Sua::TinhLaiKhiMo)
}
