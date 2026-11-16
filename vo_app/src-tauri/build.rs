// 1. Khai tường minh các lệnh của app: lệnh nào cũng phải được cấp trong capabilities/ (allow-<tên-lệnh>) mới gọi được — cửa sổ giao diện
//    (nội dung từ http://127.0.0.1:8501) chỉ được cấp đúng một lệnh phien_trung_tam (capabilities/giao-dien.json).
// 2. Client OAuth của app (loại Desktop) lấy lúc dựng từ .secrets/google_client.json của dự án (không vào git), hoặc file chỉ bằng biến
//    BANIN_GOOGLE_CLIENT_JSON → hằng BANIN_GOOGLE_CLIENT_ID / _SECRET trong mã. Không có file: app vẫn dựng được, nút Đăng nhập báo
//    "bản app này chưa cấu hình đăng nhập Google". Google coi secret của client Desktop không phải bí mật (đi kèm app cài trên máy người
//    dùng); luồng đăng nhập dựa vào PKCE + địa chỉ 127.0.0.1.
use std::path::PathBuf;

fn tep_client() -> Option<PathBuf> {
    if let Ok(duong) = std::env::var("BANIN_GOOGLE_CLIENT_JSON") {
        return Some(PathBuf::from(duong));
    }
    let goc = PathBuf::from(std::env::var("CARGO_MANIFEST_DIR").ok()?).join("..").join("..");
    let goc = goc.canonicalize().ok()?;
    let tep = goc.join(".secrets").join("google_client.json");
    if tep.is_file() {
        return Some(tep);
    }
    // dựng từ worktree (.claude/worktrees/<tên>): bí mật nằm ở thư mục dự án chính
    let cha = goc.parent()?;
    if cha.file_name()?.to_str()? == "worktrees" && cha.parent()?.file_name()?.to_str()? == ".claude" {
        let tep = cha.parent()?.parent()?.join(".secrets").join("google_client.json");
        if tep.is_file() {
            return Some(tep);
        }
    }
    None
}

fn main() {
    println!("cargo:rerun-if-env-changed=BANIN_GOOGLE_CLIENT_JSON");
    let (mut ma, mut bi_mat) = (String::new(), String::new());
    if let Some(tep) = tep_client() {
        println!("cargo:rerun-if-changed={}", tep.display());
        if let Ok(chu) = std::fs::read_to_string(&tep) {
            if let Ok(du_lieu) = serde_json::from_str::<serde_json::Value>(&chu) {
                let c = &du_lieu["installed"];
                ma = c["client_id"].as_str().unwrap_or_default().to_string();
                bi_mat = c["client_secret"].as_str().unwrap_or_default().to_string();
            }
        }
    }
    if ma.is_empty() {
        println!("cargo:warning=không có client OAuth Desktop (.secrets/google_client.json) — app dựng ra không đăng nhập Google được");
    }
    println!("cargo:rustc-env=BANIN_GOOGLE_CLIENT_ID={ma}");
    println!("cargo:rustc-env=BANIN_GOOGLE_CLIENT_SECRET={bi_mat}");

    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(tauri_build::AppManifest::new().commands(&[
        "trang_thai_may",
        "khoi_dong_giao_dien",
        "kiem_dia_chi_may_chu",
        "kiem_thu_muc",
        "thu_muc_dang_chay",
        "vao_giao_dien",
        "tat_giao_dien",
        "ve_vo",
        "thong_tin_app",
        "kiem_ban_moi",
        "dang_nhap",
        "huy_dang_nhap",
        "toi",
        "phien_trung_tam",
        "dang_xuat",
        "kiem_cap_nhat",
        "cai_cap_nhat",
        "kiem_goi_ma",
        "cai_goi_ma",
    ])))
    .expect("không dựng được phần Tauri");
}
