//! `banin tinh-trang`: tổng hợp tình trạng toàn trình (scripts/tinh_trang.py).

use std::path::Path;

use cau_hinh::tinh_trang::dung;
use cau_hinh::{CauHinh, Kq, duong_dan, tep};
use chrono::Local;

use crate::tham_so::{DIA_BAN, GiaTri, Kieu, Lenh, mot};

pub fn lenh() -> Lenh {
    Lenh {
        ten: "tinh-trang",
        mo_ta: "Tổng hợp tình trạng toàn trình",
        tham_so: vec![
            mot(&["--khong-ghi"], Kieu::Co, "", "Chỉ in, không ghi file"),
            mot(
                &["--root"],
                Kieu::Mot,
                "ROOT",
                "Thư mục dự án khác (mặc định thư mục chứa scripts/)",
            ),
            DIA_BAN,
        ],
    }
}

pub fn chay(c: &mut CauHinh, ts: &GiaTri) -> Kq<u8> {
    let root = match ts.lay("--root").filter(|r| !r.is_empty()) {
        Some(r) => tep::that(Path::new(r)),
        None => c.goc_du_an.clone(),
    };
    c.chan_kho_drive_da_go()?;
    let chu = dung(c, &root, ts.lay("--dia-ban"))?;
    println!("{chu}");
    if !ts.co("--khong-ghi") {
        let ten = format!("TINH_TRANG_{}.md", Local::now().format("%Y-%m-%d_%H%M"));
        let ra = duong_dan::chung(&root, &root).he_thong_tinh_trang.join(ten);
        tep::ghi_chu(&ra, &chu)?;
        println!("\n📄 Đã ghi: {}", tep::chu(&ra));
    }
    Ok(0)
}
