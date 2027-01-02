//! Tách PHAN_LOAI_DAT.xlsx đã có theo thôn / thôn cũ (tach_theo_thon, chay_tach_theo_thon, ten_file_thon, co_ten_chu).

use loi::Kq;
use loi::thon::{Nhom, ThonCu, chu_ca_xa, thon_cu_theo_thon_moi, thon_cua_thua, thon_theo_to};

use crate::doc::SheetVao;
use crate::gia::O;
use crate::trang::Trang;
use crate::xuat::{add_sheet_dropdowns, format_sheet_header};
use crate::{COL_CHU, COL_TEN_CHU, COL_TO, COL_TO_3, DanhMuc, Ra, Thoat};

pub const COL_THON_CU: &str = "Thôn cũ";
pub const COL_TO_CHUNG: &str = "Tờ chung với";
pub const CHUA_GAN_THON: &str = "Chưa gán thôn";
pub const COL_THON_MOI: &str = "Thôn mới";
pub const CHUA_GAN_THON_CU: &str = "Chưa gán thôn cũ";
const KHONG_CHU: [&str; 5] = ["", "#n/a", "vắng chủ", "nan", "none"];

/// --loc-chu (None = tat_ca)
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LocChu {
    CoChu,
    CanQuyChu,
}

impl LocChu {
    pub fn doc(s: &str) -> Option<LocChu> {
        match s {
            "co_chu" => Some(LocChu::CoChu),
            "can_quy_chu" => Some(LocChu::CanQuyChu),
            _ => None,
        }
    }

    pub fn nhan(self) -> &'static str {
        match self {
            LocChu::CoChu => "đã có chủ",
            LocChu::CanQuyChu => "cần quy chủ",
        }
    }
}

/// `ten_file_thon`
pub fn ten_file_thon(thon: &str, loc: Option<LocChu>) -> String {
    let hau_to = loc.map_or(String::new(), |l| format!(" - {}", l.nhan()));
    format!("{thon} phân loại đất{hau_to}.xlsx")
        .chars()
        .map(|c| if "\\/:*?\"<>|".contains(c) { '_' } else { c })
        .collect()
}

/// `co_ten_chu`
pub fn co_ten_chu(o: &O) -> bool {
    let s = match o {
        O::Trong => String::new(),
        x => x.str(),
    };
    let s = loi::py::casefold(loi::py::cat(&loi::chu::nfc(&s)));
    !KHONG_CHU.contains(&s.as_str())
}

/// Một file theo thôn.
#[derive(Debug, Clone)]
pub struct TepThon {
    pub thon: String,
    pub ten_file: String,
    /// {sheet: số dòng} theo thứ tự sheet
    pub dem: Vec<(String, usize)>,
    /// {sheet: số dòng ở tờ chung} theo thứ tự gặp
    pub chung: Vec<(String, usize)>,
    pub so: Vec<Trang>,
}

/// {sheet: [dòng]} giữ thứ tự gặp
type TheoSheet = Vec<(String, Vec<Vec<O>>)>;

/// `d.setdefault(k, [])`
fn o_mut<'a>(ds: &'a mut TheoSheet, k: &str) -> &'a mut Vec<Vec<O>> {
    if let Some(i) = ds.iter().position(|(x, _)| x == k) {
        return &mut ds[i].1;
    }
    ds.push((k.to_string(), Vec::new()));
    let n = ds.len() - 1;
    &mut ds[n].1
}

/// `tach_theo_thon`: sheet hiện có cột "Số tờ bản đồ" ở dòng 2 → mỗi thôn một sổ (thứ tự to_thon / thon_cu, file chưa gán cuối).
/// Bản Python ghi từng file ngay khi dựng xong: lỗi giữa chừng (`Some(Thoat)`) thì các file trước đó vẫn được ghi.
/// `sheets`: các sheet của sổ nguồn, dòng như `iter_rows(values_only=True)` của sổ read_only, từ dòng 1.
pub fn tach_theo_thon(
    sheets: &[SheetVao],
    to_thon: &Nhom,
    thon_cu: &ThonCu,
    theo_cu: bool,
    loc: Option<LocChu>,
    dm: &DanhMuc,
) -> Kq<(Vec<TepThon>, Option<Thoat>)> {
    let chua = if theo_cu { CHUA_GAN_THON_CU } else { CHUA_GAN_THON };
    let thon_cua = thon_theo_to(to_thon);
    let cac_thon: Vec<String> = to_thon.iter().map(|(t, _)| t.clone()).collect();
    let noi_khai = thon_cu_theo_thon_moi(&cac_thon, thon_cu);
    let mut cac_sheet: Vec<(String, Vec<O>)> = Vec::new();
    // thôn → [(sheet, dòng)], thôn → [(sheet, số dòng ở tờ chung)]
    let mut phan: Vec<(String, TheoSheet)> = Vec::new();
    let mut chung: Vec<(String, Vec<(String, usize)>)> = Vec::new();
    for ws in sheets {
        if ws.an {
            continue;
        }
        let mut cot: Vec<O> = ws.dong.get(1).cloned().unwrap_or_default();
        while matches!(cot.last(), Some(O::Trong)) {
            cot.pop();
        }
        let vi = |t: &str| cot.iter().position(|o| o.la(t));
        let Some(i_to) = vi(COL_TO) else { continue };
        cac_sheet.push((ws.ten.clone(), cot.clone()));
        let (i_stt, i_to3) = (vi("STT"), vi(COL_TO_3));
        let i_chu: Vec<usize> = [COL_CHU, COL_TEN_CHU].iter().filter_map(|c| vi(c)).collect();
        for r in ws.dong.iter().skip(2) {
            let mut r: Vec<O> = r.iter().take(cot.len()).cloned().collect();
            r.resize(cot.len(), O::Trong);
            if r.iter().all(|v| matches!(v, O::Trong)) {
                continue;
            }
            if let Some(l) = loc {
                let co = i_chu.iter().any(|&i| r.get(i).is_some_and(co_ten_chu));
                if co != (l == LocChu::CoChu) {
                    continue;
                }
            }
            let to = |i: usize| match r.get(i) {
                Some(O::Trong) | None => String::new(),
                Some(x) => loi::to::chuan_to(&x.str()),
            };
            let cac: Vec<String> = thon_cua
                .iter()
                .find(|(t, _)| *t == to(i_to))
                .map(|(_, v)| v.clone())
                .unwrap_or_default();
            let to3 = i_to3.map_or(String::new(), to);
            let mut nhom = thon_cua_thua(&cac, &to3, thon_cu, &noi_khai, theo_cu)?;
            if nhom.is_empty() {
                nhom = vec![(chua.to_string(), cac)];
            }
            for (th, kem) in &nhom {
                let vi_th = phan.iter().position(|(t, _)| t == th).unwrap_or_else(|| {
                    phan.push((th.clone(), Vec::new()));
                    phan.len() - 1
                });
                let Some((_, theo_sheet)) = phan.get_mut(vi_th) else { continue };
                let ds = o_mut(theo_sheet, &ws.ten);
                let khac: Vec<&str> = nhom.iter().map(|(x, _)| x.as_str()).filter(|x| x != th).collect();
                let rong_none = |s: String| if s.is_empty() { O::Trong } else { O::Chu(s) };
                let mut d = r.clone();
                d.push(rong_none(kem.join(", ")));
                d.push(rong_none(khac.join(", ")));
                if let Some(i) = i_stt
                    && let Some(o) = d.get_mut(i)
                {
                    *o = O::Nguyen(i64::try_from(ds.len() + 1).unwrap_or(i64::MAX));
                }
                ds.push(d);
                if nhom.len() > 1 {
                    let vi_c = chung.iter().position(|(t, _)| t == th).unwrap_or_else(|| {
                        chung.push((th.clone(), Vec::new()));
                        chung.len() - 1
                    });
                    if let Some((_, c)) = chung.get_mut(vi_c) {
                        match c.iter_mut().find(|(s, _)| *s == ws.ten) {
                            Some(x) => x.1 += 1,
                            None => c.push((ws.ten.clone(), 1)),
                        }
                    }
                }
            }
        }
    }
    let thu_tu: Vec<String> = if theo_cu { ds_thon_cu(to_thon, thon_cu) } else { cac_thon };
    let mut kq = Vec::new();
    for th in thu_tu.iter().map(String::as_str).chain([chua]) {
        let Some((_, p)) = phan.iter().find(|(t, _)| t == th) else {
            continue;
        };
        let mut so: Vec<Trang> = Vec::new();
        for (ten, cot) in &cac_sheet {
            let mut ws = Trang::moi(ten);
            let mut dau = cot.clone();
            dau.push(O::Chu(if theo_cu { COL_THON_MOI } else { COL_THON_CU }.into()));
            dau.push(O::Chu(COL_TO_CHUNG.into()));
            if let Err(t) = ws.them_dong(&dau) {
                return Ok((kq, Some(t)));
            }
            for d in p.iter().find(|(s, _)| s == ten).map(|(_, v)| v.as_slice()).unwrap_or_default() {
                if let Err(t) = ws.them_dong(d) {
                    return Ok((kq, Some(t)));
                }
            }
            if let Err(t) = format_sheet_header(&mut ws) {
                return Ok((kq, Some(t)));
            }
            for c in [cot.len() + 1, cot.len() + 2] {
                *ws.rong_cot(c) = 24.0;
            }
            so.push(ws);
        }
        let du_lieu: Vec<usize> = (0..so.len()).collect();
        if let Err(t) = add_sheet_dropdowns(&mut so, &du_lieu, dm) {
            return Ok((kq, Some(t)));
        }
        let dem = cac_sheet
            .iter()
            .map(|(ten, _)| (ten.clone(), p.iter().find(|(s, _)| s == ten).map_or(0, |(_, v)| v.len())))
            .collect();
        let ch = chung.iter().find(|(t, _)| t == th).map(|(_, v)| v.clone()).unwrap_or_default();
        kq.push(TepThon {
            thon: th.to_string(),
            ten_file: ten_file_thon(th, loc),
            dem,
            chung: ch,
            so,
        });
    }
    Ok((kq, None))
}

/// Thôn cũ theo thứ tự to_thon, bỏ trùng (`dict.fromkeys`)
fn ds_thon_cu(to_thon: &Nhom, thon_cu: &ThonCu) -> Vec<String> {
    let mut ra: Vec<String> = Vec::new();
    for (th, _) in to_thon {
        for (c, _) in thon_cu.iter().find(|(t, _)| t == th).map(|(_, v)| v.as_slice()).unwrap_or_default() {
            if !ra.contains(c) {
                ra.push(c.clone());
            }
        }
    }
    ra
}

/// Đầu vào của `--tach-theo-thon` / `--tach-theo-thon-cu`.
#[derive(Debug, Clone)]
pub struct VaoTach {
    /// Sổ PHAN_LOAI_DAT.xlsx của phiên (None: chưa có file)
    pub nguon: Option<Vec<SheetVao>>,
    /// config.doc_to_thon / doc_thon_cu / doc_thon
    pub to_thon: Nhom,
    pub thon_cu: ThonCu,
    pub thon: Vec<String>,
    pub theo_cu: bool,
    pub loc: Option<LocChu>,
    /// config.RELEASE (câu cau_khai_dia_ban)
    pub ban_phat_hanh: bool,
    /// Cấp địa bàn ('Xã' / 'Phường' / 'Đặc khu' / '') — dòng Lưu ý cuối ghi tổng cả xã / cả phường / cả đặc khu (#1677)
    pub cap_xa: String,
    /// str(thư mục ra): phan_loai/theo_thon hoặc phan_loai/theo_thon_cu
    pub thu_muc_ra: String,
}

/// `config.cau_khai_dia_ban`
pub fn cau_khai_dia_ban(muc: &str, ban_phat_hanh: bool) -> String {
    let viec = match muc {
        "thon" => "khai danh sách thôn",
        "to" => "gán tờ bản đồ cho từng thôn",
        "thon_cu" => "khai thôn cũ cho từng thôn",
        "ma_xa" => "khai mã xã",
        _ => "tạo địa bàn",
    };
    if !ban_phat_hanh {
        format!("{viec} ở trang Quản trị")
    } else if muc == "dia_ban" {
        "nhờ quản trị viên gửi bản cài có kèm địa bàn".into()
    } else {
        format!("nhờ quản trị viên {viec} rồi gửi lại bản cài")
    }
}

/// `chay_tach_theo_thon`: kiểm đầu vào, tách, in kết quả. Trả các file để bên gọi ghi (file tạm rồi đổi tên) vào `thu_muc_ra`.
pub fn chay_tach(v: &VaoTach, dm: &DanhMuc, ra: &mut Ra) -> Kq<(Vec<TepThon>, Option<Thoat>)> {
    let ten = if v.theo_cu { "THÔN CŨ" } else { "THÔN" };
    ra.in_(&"=".repeat(80));
    ra.in_(&format!("BƯỚC 1: TÁCH DANH SÁCH PHÂN LOẠI THEO {ten}"));
    ra.in_(&"=".repeat(80));
    let Some(nguon) = &v.nguon else {
        let c = "✗ Phiên chưa có kết quả Bước 1 (PHAN_LOAI_DAT.xlsx) — chạy Bước 1 trước, hoặc chọn phiên đã có";
        return Ok((Vec::new(), Some(Thoat::Loi(c.into()))));
    };
    if v.to_thon.is_empty() {
        let c = format!("✗ Chưa thôn nào khai tờ bản đồ — {}", cau_khai_dia_ban("to", v.ban_phat_hanh));
        return Ok((Vec::new(), Some(Thoat::Loi(c))));
    }
    if v.theo_cu && v.thon_cu.is_empty() {
        let c = format!("✗ Chưa thôn nào khai thôn cũ — {}", cau_khai_dia_ban("thon_cu", v.ban_phat_hanh));
        return Ok((Vec::new(), Some(Thoat::Loi(c))));
    }
    let thieu: Vec<&str> = v
        .thon
        .iter()
        .filter(|t| !v.to_thon.iter().any(|(x, _)| x == *t))
        .map(String::as_str)
        .collect();
    if !thieu.is_empty() {
        ra.in_(&format!("   ⚠ Thôn chưa khai tờ bản đồ (không có file): {}", thieu.join(", ")));
    }
    let ds_thon: Vec<String> = if v.theo_cu {
        let d = ds_thon_cu(&v.to_thon, &v.thon_cu);
        ra.in_(&format!(
            "\nĐọc PHAN_LOAI_DAT.xlsx và tách theo số tờ của {} thôn cũ (tờ 2 cấp của thôn mới + tờ 3 cấp của thôn cũ)...",
            d.len()
        ));
        d
    } else {
        ra.in_(&format!(
            "\nĐọc PHAN_LOAI_DAT.xlsx và tách theo số tờ 2 cấp của {} thôn...",
            v.to_thon.len()
        ));
        v.to_thon.iter().map(|(t, _)| t.clone()).collect()
    };
    let cac_thon: Vec<String> = v.to_thon.iter().map(|(t, _)| t.clone()).collect();
    for (c, noi) in thon_cu_theo_thon_moi(&cac_thon, &v.thon_cu) {
        if noi.len() > 1 {
            ra.in_(&format!(
                "   Thôn cũ {c} tách về {}: thửa ở tờ của thôn cũ này {}",
                noi.join(", "),
                if v.theo_cu {
                    "ghi đủ các thôn mới ấy ở cột Thôn mới"
                } else {
                    "vào file của cả các thôn ấy"
                }
            ));
        }
    }
    if let Some(l) = v.loc {
        ra.in_(&format!(
            "   Lọc: chỉ thửa {} — cột {COL_CHU} / {COL_TEN_CHU} {}; file thêm hậu tố \" - {}\"",
            l.nhan(),
            if l == LocChu::CoChu { "có tên" } else { "còn trống" },
            l.nhan()
        ));
    }
    let (kq, hong) = tach_theo_thon(nguon, &v.to_thon, &v.thon_cu, v.theo_cu, v.loc, dm)?;
    if hong.is_some() {
        return Ok((kq, hong));
    }
    for t in &kq {
        let mut chinh: Vec<String> = Vec::new();
        for s in ["TỔNG HỢP", "Đất UBND"] {
            if let Some((_, n)) = t.dem.iter().find(|(x, _)| x == s) {
                let ch = t.chung.iter().find(|(x, _)| x == s).map_or(0, |(_, c)| *c);
                chinh.push(format!(
                    "{s} {n}{}",
                    if ch > 0 { format!(" ({ch} ở tờ chung)") } else { String::new() }
                ));
            }
        }
        if chinh.is_empty() {
            chinh.push(format!("{} dòng", t.dem.iter().map(|(_, n)| n).sum::<usize>()));
        }
        ra.in_(&format!("   ✓ {}: {} → {}", t.thon, chinh.join(", "), t.ten_file));
    }
    let vang: Vec<&str> = ds_thon
        .iter()
        .filter(|t| !kq.iter().any(|k| k.thon == **t))
        .map(String::as_str)
        .collect();
    if !vang.is_empty() {
        let loc = v.loc.map_or(String::new(), |l| format!(" {}", l.nhan()));
        ra.in_(&format!("   - Không có thửa nào{loc} ở tờ của: {}", vang.join(", ")));
    }
    let thuong = ten.to_lowercase();
    ra.in_(&format!("\n{}", "=".repeat(80)));
    ra.in_(&format!("✅ HOÀN THÀNH TÁCH THEO {ten}: {} file", kq.len()));
    ra.in_(&format!("📁 Kết quả: {}", v.thu_muc_ra));
    ra.in_(&format!(
        "   Lưu ý: thửa ở tờ chung nằm trong file của mọi {thuong} có tờ đó — không cộng các {thuong} để ra tổng {}.",
        chu_ca_xa(&v.cap_xa)
    ));
    ra.in_(&"=".repeat(80));
    Ok((kq, None))
}
