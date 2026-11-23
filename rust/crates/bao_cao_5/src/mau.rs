//! `excel_report.check_template`: cổng kiểm mẫu.

use loi::py::{cat, repr_ds};
use xlsx::{GiaTri, So, chu_cot, so_cot};

use crate::{COT_CONG_THUC, DONG_DAU, Kq, SHEET_CACH_NHAP, SHEET_DATA, SHEET_TRANG_THAI, khong_chac};

/// Tiêu đề cột mà cổng kiểm đòi đúng vị trí; so sau khi bỏ khoảng trắng hai đầu.
const TIEU_DE: [(&str, u32, &str); 23] = [
    ("A", 1, "Số TT"),
    ("B", 1, "Mã ĐVHC cấp xã"),
    ("C", 2, "Số phát hành GCN"),
    ("D", 2, "Ngày cấp GCN"),
    ("E", 2, "Số vào sổ GCN"),
    ("H", 2, "Họ và tên chủ sử dụng/"),
    ("I", 2, "Số định danh cá nhân/CCCD"),
    ("J", 2, "Ngày, tháng, năm sinh"),
    ("T", 2, "Số tờ bản đồ ghi trên GCN"),
    ("U", 2, "Số thứ tự thửa đất ghi trên GCN"),
    ("V", 2, "Số hiệu tờ trên bản đồ địa chính"),
    ("W", 2, "Số thứ tự thửa trên bản đồ địa chính"),
    ("X", 2, "Địa chỉ thửa đất"),
    ("Z", 3, "Loại đất"),
    ("AB", 3, "Nguồn gốc sử dụng"),
    ("AJ", 3, "Loại đất"),
    ("AX", 2, "Tên file quét GCN/CCCD"),
    ("AY", 2, "Phân loại thửa đất"),
    ("AZ", 3, "Số giấy tờ 1"),
    ("BB", 3, "Trạng thái xác thực số giấy tờ 1"),
    ("BC", 3, "Số giấy tờ 2"),
    ("BE", 3, "Trạng thái xác thực số giấy tờ 2"),
    ("BG", 3, "Loại giấy chứng nhận"),
];

/// Điều cổng kiểm đọc được ở mẫu.
#[derive(Debug, Clone, Default)]
pub struct Mau {
    /// (chữ cột, số cột, công thức kể cả "=") của dòng 5, theo thứ tự cột.
    pub cong_thuc: Vec<(String, u32, String)>,
    /// (vùng, kiểu, công thức) của các vùng kiểm dữ liệu.
    pub kiem: Vec<(String, Option<String>, Option<String>)>,
    pub cot_cuoi: u32,
    pub dong_cu: u32,
    pub lien_ket_ngoai: usize,
    pub ten_dinh_nghia: Vec<String>,
}

/// `repr(v)`; ngày giờ, công thức mảng → KhongChac.
pub(crate) fn repr_o(v: &GiaTri) -> Kq<String> {
    Ok(match v {
        GiaTri::Chu(s) | GiaTri::Loi(s) | GiaTri::CongThuc(s) => {
            let s = repr_ds(std::slice::from_ref(s));
            s.trim_start_matches('[').trim_end_matches(']').to_string()
        }
        GiaTri::Luc(_) | GiaTri::DoiTuong => return khong_chac("repr của ngày giờ"),
        v => v.str(),
    })
}

/// `str(v or '')`
pub(crate) fn chu_hoac(v: &GiaTri) -> String {
    match v {
        GiaTri::Rong | GiaTri::Dung(false) | GiaTri::Nguyen(0) => String::new(),
        GiaTri::Thuc(x) if *x == 0.0 => String::new(),
        v => v.str(),
    }
}

/// → (mô tả mẫu, vấn đề). Mô tả None: thiếu sheet.
pub fn kiem_mau(b: &[u8]) -> Kq<(Option<Mau>, Vec<String>)> {
    doc_mau(&mut So::mo(b)?)
}

pub(crate) fn doc_mau(so: &mut So<'_>) -> Kq<(Option<Mau>, Vec<String>)> {
    let mut vd: Vec<String> = [SHEET_DATA, SHEET_CACH_NHAP, SHEET_TRANG_THAI]
        .into_iter()
        .filter(|s| so.vi_tri(s).is_none())
        .map(|s| format!("Thiếu sheet \"{s}\""))
        .collect();
    if !vd.is_empty() {
        return Ok((None, vd));
    }
    let mut m = Mau {
        lien_ket_ngoai: so.so_lien_ket_ngoai(),
        ten_dinh_nghia: so.ten_dinh_nghia(),
        ..Mau::default()
    };
    let ws = so.sheet_ten(SHEET_DATA)?;
    for (cot, h, ten) in TIEU_DE {
        let Some(c) = so_cot(cot) else { continue };
        let v = ws.gia_tri(h, c)?;
        if cat(&chu_hoac(&v)) != ten {
            vd.push(format!("{SHEET_DATA}!{cot}{h} = {}, mong đợi '{ten}'", repr_o(&v)?));
        }
    }
    m.cot_cuoi = ws.cot_cuoi();
    for c in 1..=m.cot_cuoi {
        if let GiaTri::CongThuc(s) | GiaTri::Chu(s) = ws.gia_tri(DONG_DAU, c)?
            && s.starts_with('=')
        {
            m.cong_thuc.push((chu_cot(c), c, s));
        }
    }
    let thieu: Vec<&str> = COT_CONG_THUC
        .into_iter()
        .filter(|c| !m.cong_thuc.iter().any(|f| f.0 == *c))
        .collect();
    if !thieu.is_empty() {
        vd.push(format!(
            "Dòng {DONG_DAU} của {SHEET_DATA} thiếu công thức mẫu ở cột {}",
            thieu.join(", ")
        ));
    }
    m.kiem = ws
        .kiem_du_lieu()?
        .into_iter()
        .map(|k| (k.vung.to_string(), k.kieu, k.cong_thuc))
        .collect();
    m.dong_cu = ws.dong_cuoi().saturating_sub(DONG_DAU);
    Ok((Some(m), vd))
}
