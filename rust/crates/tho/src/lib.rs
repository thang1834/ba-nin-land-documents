//! Máy thợ `banin-tho` — bản Rust của `python -m trung_tam.tho` (docs/ke-hoach-rust.md GĐ6): máy Windows quản trị nhận việc nặng
//! (`ocr`, `doc_ban_do`, `doi_ten_doc` / `doi_ten_doi`) từ hàng đợi của máy chủ trung tâm, chạy NGUYÊN script trên một vùng tạm rồi trả
//! kết quả lên. Cùng lệnh, tham số, giao thức HTTP, thư mục máy (%LOCALAPPDATA%\BaNin\tho), mục Credential Manager và khóa một bản với
//! bản Python — hai bản thay nhau được. Bản Python vẫn là mặc định (tác vụ Task Scheduler thật gọi `python -m trung_tam.tho`).
//!
//! Lệnh: `dang-ky` (cấp khóa thợ, lưu Credential Manager mục "khoa tho <máy chủ>.BaNin"), `chay` (vòng nhận việc), `cai-tu-chay` /
//! `go-tu-chay` (tác vụ "BaNin\May tho" chạy vỏ `banin-tho-nen giu-chay`), `giu-chay` (vỏ chạy nền).
//!
//! Chạy nền từ thư mục cài (có SHA256SUMS) thì tự cập nhật nhị phân từ máy chủ lúc rảnh (`cap_nhat`, 28/11/2026).

pub mod anh;
pub mod anh_don;
pub mod cai;
pub mod cap_nhat;
pub mod chay;
pub mod giu_viec;
pub mod kho_dem;
pub mod khoa;
pub mod may_chu;
pub mod nen;
pub mod nhat_ky;
pub mod pdf;
pub mod phieu;
pub mod phu;
pub mod py;
pub mod tham_so;
pub mod thay_bin;
pub mod viec;
pub mod vong;

use std::path::Path;
use std::sync::Arc;
use std::sync::atomic::AtomicBool;

use cau_hinh::json::J;
use cau_hinh::tep;
use reqwest::Method;

use crate::may_chu::{MayChu, tu};
use crate::viec::{LAM, MoiTruong};

/// `raise SystemExit(cau)`: câu ra stderr, mã 1.
fn thoi(cau: &str) -> i32 {
    eprintln!("{cau}");
    1
}

/// Chạy một lệnh với `argv` (không gồm tên chương trình) → mã thoát.
pub fn chinh(argv: &[String]) -> i32 {
    // lệnh con ẩn: đếm trang PDF bằng pdfium trong tiến trình riêng (pdf.rs) — không qua tham_so (không có trong -h)
    if argv.first().map(String::as_str) == Some(pdf::LENH_AN) {
        return pdf::lenh_an(argv.get(1..).unwrap_or_default());
    }
    // lệnh con ẩn: dựng trang PDF phiếu kê thửa của việc doc_phieu trong tiến trình riêng (phieu.rs)
    if argv.first().map(String::as_str) == Some(phieu::LENH_AN) {
        return phieu::lenh_an(argv.get(1..).unwrap_or_default());
    }
    let a = match tham_so::doc(argv) {
        Ok(a) => a,
        Err(t) => {
            if t.ma == 0 {
                print!("{}", t.chu);
            } else {
                eprint!("{}", t.chu);
            }
            return t.ma;
        }
    };
    let loai: Vec<String> = a
        .loai
        .iter()
        .filter(|x| {
            LAM.contains(&x.as_str())
                || phieu::LAM_PHIEU.contains(&x.as_str())
                || anh_don::LAM_ANH_DON.contains(&x.as_str())
                || anh::LAM_ANH.contains(&x.as_str())
        })
        .cloned()
        .collect();
    if loai.is_empty() {
        return thoi("--loai không còn loại nào máy thợ làm — Bước 1 nay chạy trên máy chủ; bỏ --loai để nhận mọi loại máy thợ làm được.");
    }
    let may_chu = a.may_chu.trim_end_matches('/').to_string();
    let goc_du_an = chay::goc_du_an();
    let ten_may = vong::hostname();
    if a.lenh == "dang-ky" {
        return dang_ky(&may_chu, a.ten.as_deref(), &ten_may, a.in_khoa);
    }
    let mut argv_chay: Vec<String> = vec![
        "--may-chu".into(),
        may_chu.clone(),
        "--workers".into(),
        a.workers.to_string(),
        "--nghi".into(),
        loi::py::repr(a.nghi),
        "--loai".into(),
    ];
    argv_chay.extend(loai.iter().cloned());
    let cac_goc = viec::cac_goc_doi_ten(&a.thu_muc_doi_ten);
    if !a.thu_muc_doi_ten.is_empty() {
        argv_chay.push("--thu-muc-doi-ten".into());
        argv_chay.extend(a.thu_muc_doi_ten.iter().map(|x| tep::chu(&tep::that(Path::new(x)))));
    }
    match a.lenh.as_str() {
        "go-tu-chay" => return nen::go_tu_chay().unwrap_or_else(|c| thoi(&c)),
        "giu-chay" => return nen::giu_chay(&argv_chay, &goc_du_an),
        _ => {}
    }
    let chuoi = std::env::var(khoa::BIEN_KHOA)
        .ok()
        .filter(|x| !x.is_empty())
        .or_else(|| khoa::doc_cred(&khoa::dich_khoa(&may_chu)));
    let Some(chuoi) = chuoi.filter(|x| !x.is_empty()) else {
        return thoi(&format!(
            "Máy này chưa có khóa thợ cho {may_chu} — chạy một lần: banin-tho dang-ky --may-chu {may_chu}"
        ));
    };
    if a.lenh == "cai-tu-chay" {
        return nen::cai_tu_chay(&argv_chay, &goc_du_an).unwrap_or_else(|c| thoi(&c));
    }
    let Some(_khoa) = khoa::giu_mot_ban(&may_chu) else {
        return thoi("Máy này đang chạy một máy thợ khác cho máy chủ này — không chạy bản thứ hai.");
    };
    nen::theo_doi_vo();
    let mc = match MayChu::moi(&may_chu, &chuoi) {
        Ok(m) => Arc::new(m),
        Err(e) => return thoi(&format!("✗ {e}")),
    };
    let toi = match mc.goi(Method::GET, "/api/v1/toi", None, None, false) {
        Ok(t) => t,
        Err(e) => {
            return thoi(&format!(
                "✗ Máy chủ không nhận khóa thợ: {e} (khóa bị thu hồi thì chạy lại dang-ky)"
            ));
        }
    };
    // toi['thiet_bi']['id'], toi['nguoi']['id'], toi['thiet_bi']['ten'] của bản Python: thiếu là KeyError, máy thợ dừng — không chạy
    // với chủ rỗng (việc thư mục bất kỳ so nguoi_tao_id / may_tho với chủ: rỗng == rỗng sẽ nhận nhầm)
    let tb = toi.lay("thiet_bi").cloned().unwrap_or_default();
    let (Some(tb_id), Some(nguoi_id), Some(ten_tb)) = (
        tb.lay("id").cloned(),
        toi.lay("nguoi").and_then(|n| n.lay("id")).cloned(),
        tb.lay("ten").cloned(),
    ) else {
        nhat_ky::loi("máy thợ dừng vì lỗi: KeyError (GET /api/v1/toi thiếu thiet_bi.id / thiet_bi.ten / nguoi.id)");
        return 1;
    };
    let chu = (tb_id, nguoi_id);
    nhat_ky::info(&format!(
        "máy thợ \"{}\" nối {may_chu}, nhận việc: {}",
        ten_tb.str(),
        loai.join(", ")
    ));
    let mt = MoiTruong {
        goc_du_an,
        workers: a.workers,
        thu_muc_tam: None,
        ten_may,
        thu_muc_doi_ten: cac_goc,
        chu: Some(chu),
    };
    let kho = match kho_dem::KhoDem::moi(&khoa::thu_muc_may().join("tep"), 14) {
        Ok(k) => k,
        Err(e) => return thoi(&format!("✗ {e}")),
    };
    mc.khi_ngat();
    let dung = AtomicBool::new(false);
    match vong::vong(&mt, &mc, &loai, &kho, a.mot_lan, a.nghi, &dung) {
        Ok(m) => m,
        Err(e) => {
            nhat_ky::loi(&format!("máy thợ dừng vì lỗi: {e}"));
            1
        }
    }
}

fn dang_ky(may_chu: &str, ten: Option<&str>, ten_may: &str, in_khoa: bool) -> i32 {
    let chuoi = std::env::var(khoa::BIEN_PHIEN)
        .ok()
        .filter(|x| !x.is_empty())
        .or_else(|| khoa::doc_cred(&khoa::dich_phien(may_chu)))
        .filter(|x| !x.is_empty());
    let Some(chuoi) = chuoi else {
        return thoi(&format!(
            "Chưa có phiên đăng nhập cho {may_chu} — mở app Bá Nin, nhập đúng địa chỉ máy chủ này và đăng nhập bằng Gmail quản trị; hoặc \
             đặt biến môi trường {}.",
            khoa::BIEN_PHIEN
        ));
    };
    let ten = ten
        .filter(|x| !x.is_empty())
        .map_or_else(|| format!("Máy thợ {ten_may}"), str::to_string);
    // thử ghi Credential Manager TRƯỚC khi xin cấp khóa: không tạo thiết bị máy thợ rồi mất khóa
    if !in_khoa && !khoa::thu_ghi_cred(may_chu) {
        return thoi(&format!(
            "✗ Tài khoản Windows này không ghi được Windows Credential Manager — chưa cấp khóa nào. Sửa Credential Manager rồi chạy lại \
             dang-ky; hoặc chạy lại dang-ky kèm --in-khoa để in khóa ra màn hình một lần rồi tự đặt vào biến môi trường {}.",
            khoa::BIEN_KHOA
        ));
    }
    let kq = MayChu::moi(may_chu, &chuoi).and_then(|mc| {
        mc.goi(
            Method::POST,
            "/api/v1/quan-tri/may-tho",
            Some(&tu([("ten", J::Chu(ten.clone()))])),
            None,
            false,
        )
    });
    let kq = match kq {
        Ok(k) => k,
        Err(e) => return thoi(&format!("✗ Không cấp được khóa thợ: {e}")),
    };
    let khoa_tho = kq.lay("khoa").map(J::str).unwrap_or_default();
    let so = kq
        .lay("thiet_bi")
        .and_then(|t| t.lay("id"))
        .map_or_else(|| "None".to_string(), J::str);
    if in_khoa {
        println!("✓ Đã cấp khóa cho \"{ten}\" (thiết bị số {so}) — không lưu vào Credential Manager. Khóa chỉ hiện lần này:");
        println!("  {khoa_tho}");
        println!(
            "  Đặt khóa vào biến môi trường {} của tài khoản chạy máy thợ, rồi xóa lịch sử màn hình này.",
            khoa::BIEN_KHOA
        );
        return 0;
    }
    let dich = khoa::dich_khoa(may_chu);
    if !khoa::ghi_cred(&dich, &khoa_tho, "tho") {
        return thoi(&format!(
            "✗ Không lưu được khóa vào Windows Credential Manager — khóa vừa cấp cho \"{ten}\" không in ra màn hình và không dùng \
             được: thu hồi thiết bị đó ở trang quản trị, rồi chạy lại dang-ky (kèm --in-khoa nếu Credential Manager vẫn không ghi được)."
        ));
    }
    println!("✓ Đã cấp khóa cho \"{ten}\" (thiết bị số {so}), lưu ở Credential Manager mục \"{dich}\".");
    println!("  Chạy máy thợ: banin-tho chay --may-chu {may_chu}");
    0
}
