//! Đọc sheet TDP có tiêu đề hai dòng (scripts/1_process_land_data.py: tim_dong_ten_cot, read_two_row_header_sheet).

use cau_hinh::bang_tinh::{Sheet, ten_cot};
use loi::py;

pub const COT_TO: &str = "Số tờ bản đồ";
pub const COT_THUA: &str = "Số thứ tự thửa đất";
pub const COT_TEN_CHU: &str = "Tên chủ";
pub const COT_THU_HOI: &str = "Đã thu hồi";
pub const COT_BAT_BUOC: [&str; 8] = [
    "Xã 2 cấp",
    "Xã 3 cấp",
    COT_TO,
    COT_THUA,
    "Thông tin chủ",
    "Địa chỉ thửa đất chi tiết",
    "Diện tích",
    "Mã loại đất",
];
const SO_DONG_TIM_TEN_COT: u32 = 30;

/// Sheet TDP đã tìm tên cột.
pub struct Tdp {
    /// Dòng tên cột
    pub dong_ten_cot: u32,
    /// Tên cột theo thứ tự (cột 1 trở đi)
    pub cot: Vec<String>,
    /// Số của các dòng có dữ liệu
    pub hang: Vec<u32>,
}

/// `get_column_letter`
fn chu_cot(mut c: u32) -> String {
    let mut ra = Vec::new();
    while c > 0 {
        ra.push(char::from(b'A' + u8::try_from((c - 1) % 26).unwrap_or(0)));
        c = (c - 1) / 26;
    }
    ra.iter().rev().collect()
}

/// Dòng (trong 30 dòng đầu) có nhiều tên cột bắt buộc nhất, ít nhất 3; không thấy → 2
fn tim_dong_ten_cot(ws: &Sheet, max_r: u32, max_c: u32) -> u32 {
    let mut tot = (2, 0);
    for r in 1..=max_r.min(SO_DONG_TIM_TEN_COT) {
        let diem = (1..=max_c)
            .filter(|c| COT_BAT_BUOC.contains(&ten_cot(ws.o(r, *c)).as_str()))
            .count();
        if diem > tot.1 {
            tot = (r, diem);
        }
    }
    if tot.1 >= 3 { tot.0 } else { 2 }
}

pub fn doc(ws: &Sheet) -> Tdp {
    let (max_r, max_c) = ws.pham_vi();
    let r2 = tim_dong_ten_cot(ws, max_r, max_c);
    let mut cot = Vec::new();
    let mut da: Vec<(String, u32)> = Vec::new();
    for c in 1..=max_c {
        let mut ten = ten_cot(ws.o(r2, c));
        if ten.is_empty() {
            ten = ten_cot(ws.o(r2 - 1, c)); // ô gộp dọc ("Đã thu hồi", "STT"); dòng 0 không có ô
        }
        if ten.is_empty() {
            ten = format!("Cột {}", chu_cot(c));
        }
        if let Some(x) = da.iter_mut().find(|x| x.0 == ten) {
            x.1 += 1;
            let so = if ten == COT_TO || ten == COT_THUA {
                "3 cấp".to_string()
            } else {
                x.1.to_string()
            };
            ten = format!("{ten} ({so})");
        } else {
            da.push((ten.clone(), 1));
        }
        cot.push(ten);
    }
    let co_chu = |h: &(u32, Vec<(u32, cau_hinh::bang_tinh::O)>)| h.0 > r2 && h.1.iter().any(|x| !py::cat(&x.1.str()).is_empty());
    Tdp {
        dong_ten_cot: r2,
        cot,
        hang: ws.cac_hang().iter().filter(|h| co_chu(h)).map(|h| h.0).collect(),
    }
}

#[cfg(test)]
mod test {
    #[test]
    fn chu_cot() {
        assert_eq!([1, 26, 27, 702, 703].map(super::chu_cot), ["A", "Z", "AA", "ZZ", "AAA"]);
    }
}
