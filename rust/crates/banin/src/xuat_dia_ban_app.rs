//! `banin xuat-dia-ban-app` (scripts/xuat_dia_ban_app.py): xuất cấu hình mọi địa bàn (`config.cau_hinh_app_tat_ca` =
//! `CauHinh::cau_hinh_app_tat_ca`) thành một file JSON để đóng vào app điện thoại Bá Nin Quét lúc dựng APK. Cùng tham số, dòng in, mã
//! thoát, cùng byte file ra (`json.dumps(ensure_ascii=False, indent=1)` + `write_text` — CRLF trên Windows), trừ giờ `tao_luc`.

use std::path::Path;

use cau_hinh::json::J;
use cau_hinh::{CauHinh, Kq, tep};

use crate::tham_so::{GiaTri, Kieu, Lenh, ThamSo, mot};

pub fn lenh() -> Lenh {
    Lenh {
        ten: "xuat-dia-ban-app",
        mo_ta: "Xuất cấu hình địa bàn cho app điện thoại Bá Nin Quét (đóng vào APK lúc dựng).",
        tham_so: vec![
            ThamSo {
                ten: &["--ra"],
                kieu: Kieu::Mot,
                gia_tri: "RA",
                giup: "file JSON ghi ra",
                bat_buoc: true,
                nhom: "",
            },
            mot(
                &["--goc"],
                Kieu::Mot,
                "GOC",
                "thư mục chứa data/ (mặc định: thư mục dự án, hoặc GTDD_DATA_ROOT)",
            ),
        ],
    }
}

pub fn chay(c: &mut CauHinh, ts: &GiaTri) -> Kq<u8> {
    // `Path(a.goc) if a.goc else None`
    let goc = ts.lay("--goc").filter(|g| !g.is_empty()).map(tep::path);
    let d = c.cau_hinh_app_tat_ca(goc.as_deref(), None)?;
    let ma: Vec<String> = d
        .lay("dia_ban")
        .and_then(J::ds)
        .unwrap_or_default()
        .iter()
        .map(|x| J::str_hoac(x.lay("ma")))
        .collect();
    if ma.is_empty() {
        eprintln!("Chưa có địa bàn nào trong data/ — tạo địa bàn ở trang Quản trị trước");
        return Ok(1);
    }
    let ra = tep::path(ts.lay("--ra").unwrap_or_default());
    tep::ghi_json(Path::new(&ra), &d, 1)?;
    println!("Đã ghi {} địa bàn: {}", ma.len(), ma.join(", "));
    Ok(0)
}
