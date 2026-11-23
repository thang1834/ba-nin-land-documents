//! `main()` của script một lượt (không có vòng thử lại khi sổ bị ghi ở nơi khác — đó là phần đọc / ghi file của nơi gọi): cùng dòng in
//! ra, câu lỗi, mã thoát; sổ ghi ra dạng mô tả.

use crate::cot::{CONFLICT_SHEET, SOURCE_SHEETS};
use crate::ghep::{KetQuaGhep, merge};
use crate::ghi::{SheetRa, write_tracker};
use crate::loi::{Kq, Loi};
use crate::nguon::{BangSo, read_dien, read_existing, read_source};

/// Đầu vào một lượt Bước 2. Đường dẫn chỉ để in như script.
#[derive(Debug, Clone, Copy)]
pub struct VaoLenh<'a> {
    /// Nguồn Bước 1 đã đọc (`data_only`); None = không thấy file.
    pub nguon: Option<&'a BangSo>,
    /// `str(src_path)`
    pub duong_nguon: &'a str,
    /// Sổ hiện có đã đọc (`data_only`); None = chưa có sổ.
    pub so_cu: Option<&'a BangSo>,
    /// `str(tracker_path)`, `tracker_path.name`
    pub duong_so: &'a str,
    pub ten_so: &'a str,
    /// Đường dẫn bản sao lưu mà nơi gọi đã chép (in ra khi có sổ cũ).
    pub sao_luu: &'a str,
}

/// Kết quả: dòng stdout, câu stderr, mã thoát; sổ ghi ra khi chạy xong.
#[derive(Debug, Clone, PartialEq)]
pub struct RaLenh {
    pub in_ra: Vec<String>,
    pub loi: Option<String>,
    pub ma_thoat: i32,
    pub so: Option<Vec<SheetRa>>,
    pub ghep: Option<KetQuaGhep>,
}

const VACH: &str = "================================================================================";

/// Một lượt `main()`. `Err` chỉ khi bản Rust không chắc làm trùng ([`Loi::KhongChac`]) hay lỗi Python không phải SystemExit.
pub fn chay(v: VaoLenh<'_>) -> Kq<RaLenh> {
    let mut in_ra = vec![
        VACH.to_string(),
        "BƯỚC 2: THEO DÕI XÁC MINH CHỦ VÀ GCN".to_string(),
        VACH.to_string(),
    ];
    match than(&v, &mut in_ra) {
        Ok((so, ghep)) => Ok(RaLenh {
            in_ra,
            loi: None,
            ma_thoat: 0,
            so: Some(so),
            ghep: Some(ghep),
        }),
        Err(Loi::Thoat(cau)) => Ok(RaLenh {
            in_ra,
            loi: Some(cau),
            ma_thoat: 1,
            so: None,
            ghep: None,
        }),
        Err(e) => Err(e),
    }
}

fn than(v: &VaoLenh<'_>, in_ra: &mut Vec<String>) -> Kq<(Vec<SheetRa>, KetQuaGhep)> {
    let Some(nguon) = v.nguon else {
        return Err(Loi::Thoat(format!("✗ Không thấy nguồn {}", v.duong_nguon)));
    };
    in_ra.push(format!("\n📂 Nguồn Bước 1: {}", v.duong_nguon));
    let src = read_source(nguon, in_ra)?;
    in_ra.push(format!("   ✓ {} thửa từ {} sheet", src.so_dong, SOURCE_SHEETS.len()));
    let dien = read_dien(nguon)?;
    if let Some(d) = &dien {
        in_ra.push(format!(
            "   ✓ {} thửa Đất UBND / Đất khác — chỉ điền ô trống của dòng đã có trong sổ, không thêm thửa mới",
            d.so_dong
        ));
    }
    let existing = read_existing(v.so_cu, v.ten_so, v.duong_so, in_ra)?;
    if let Some(e) = &existing {
        in_ra.push(format!("   ✓ Bảng theo dõi hiện có {} dòng; đã sao lưu: {}", e.so_dong, v.sao_luu));
    }
    let ghep = merge(&src, existing.as_ref(), dien.as_ref(), in_ra)?;
    let so = write_tracker(&ghep.out, &ghep.xung_dot)?;
    in_ra.push(format!("\n{VACH}"));
    in_ra.push("✅ HOÀN THÀNH".to_string());
    in_ra.push(format!("📁 {}", v.duong_so));
    in_ra.push(format!(
        "   Giữ {} dòng cũ, thêm {} thửa mới, tổng {}; xung đột nguồn: {}",
        ghep.so_cu,
        ghep.so_moi,
        ghep.out.so_dong,
        ghep.xung_dot.len()
    ));
    if !ghep.xung_dot.is_empty() {
        in_ra.push(format!(
            "   ⚠ Xem sheet \"{CONFLICT_SHEET}\" và tự quyết định, script không ghi đè."
        ));
    }
    in_ra.push(VACH.to_string());
    Ok((so, ghep))
}
