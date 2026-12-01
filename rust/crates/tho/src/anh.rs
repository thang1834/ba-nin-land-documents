//! Việc ảnh cho máy thợ (docs/ke-hoach-rust.md GĐ5 *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*) — KHUNG GĐ A (01/12/2026): việc
//! `anh_trang` (một trang Tiếp nhận): tải ảnh gốc `tham_so.tep[0]` (GET /tho/tep/{sha256} — máy chủ đã ghi viec_tep lúc giao; trần
//! [`TRAN_TAI`]), kiểm sha256, đọc cỡ ảnh từ đầu tệp (JPEG / PNG, cạnh ≤ [`CANH_TOI_DA`] như máy chủ), rồi báo xong bằng
//! `POST /tho/viec/{id}/anh-xong` (tuyến chỉ có bản Rust, Idempotency-Key — [`MayChu::goi_chi_rust`]). GĐ A CHƯA xử lý ảnh (chuẩn hóa /
//! góc / thẻ GT / ảnh hiện là GĐ B / C — [`xu_ly`] trả "không đổi"), nên `anh_trang` KHÔNG nằm trong các loại máy thợ nhận mặc định: chỉ
//! nhận khi khai `--loai anh_trang`.
//!
//! Ảnh hồ sơ (có thể là CCCD) chỉ nằm trong thư mục tạm `gtdd_anh_tho_*` của lượt làm, xóa ngay khi đọc xong (docs/bao-mat-luu-tru.md
//! mục 6); thư mục sót (máy thợ bị dừng giữa chừng, mất điện, phần mềm diệt virus giữ tệp) dọn lúc máy thợ khởi động ([`don_tam_sot`] —
//! chỉ thư mục cũ hơn một giờ, như `config.don_thu_muc_tam_sot`). Tiền tố RIÊNG của máy thợ: `gtdd_anh_` trơn là thư mục ảnh trang của
//! Bước 4 bản Python (scripts/4_ocr_processor.py) có thể đang chạy cùng máy — không được đụng. Không gọi LLM.

use std::fs;
use std::path::Path;
use std::sync::Arc;

use cau_hinh::json::{J, Tu};
use reqwest::Method;
use sha2::{Digest, Sha256};

use crate::giu_viec::GiuViec;
use crate::kho_dem::TamThoi;
use crate::may_chu::{Kq, Loi, MayChu, Viec};
use crate::viec::MoiTruong;

/// Loại việc ảnh máy thợ làm được — chỉ nhận khi khai `--loai` (`anh_trang` GĐ A: chưa xử lý ảnh thật; `anh_don`: [`crate::anh_don`]).
pub const LAM_ANH: &[&str] = &["anh_trang", "anh_don"];
/// Tiền tố thư mục tạm của việc ảnh (riêng máy thợ — khác `gtdd_anh_` của Bước 4 bản Python).
pub const TIEN_TO_TAM: &str = "gtdd_anh_tho_";
/// = config.TAM_SOT_GIAY: thư mục tạm sót cũ hơn chừng này giây mới dọn (lượt đang chạy luôn trẻ hơn).
pub const TAM_SOT_GIAY: u64 = 3600;
/// Trần byte một ảnh gốc tải về (ảnh trang của máy chủ ≤ 60 MB).
pub const TRAN_TAI: u64 = 64 * 1024 * 1024;
/// Cạnh ảnh lớn nhất (px) — như tuyen_ghi/tho_anh.rs CANH_TOI_DA của máy chủ.
pub const CANH_TOI_DA: u32 = 20_000;

/// Kết quả xử lý một ảnh trang: ảnh mới (sha256 đã tải lên kho), góc 4 điểm, số độ xoay — None = không đổi.
#[derive(Debug, Default, PartialEq)]
pub struct KetQua {
    pub sha_moi: Option<String>,
    pub goc: Option<[[f64; 2]; 4]>,
    pub xoay: Option<i64>,
}

/// Bước xử lý ảnh của việc `anh_trang` — GĐ A: không đổi gì (GĐ B / C: chuẩn hóa, dò góc GCN, thẻ GT, ảnh hiện).
pub fn xu_ly(_anh: &[u8]) -> KetQua {
    KetQua::default()
}

/// Cỡ ảnh (rộng, cao) đọc từ đầu tệp: PNG (IHDR) hay JPEG (khung SOF đầu tiên); dạng khác, cạnh 0 hay quá [`CANH_TOI_DA`] → None.
pub fn co_anh(b: &[u8]) -> Option<(u32, u32)> {
    let hop = |w: u32, h: u32| (w > 0 && h > 0 && w <= CANH_TOI_DA && h <= CANH_TOI_DA).then_some((w, h));
    if b.len() >= 24 && b.starts_with(b"\x89PNG\r\n\x1a\n") && &b[12..16] == b"IHDR" {
        let w = u32::from_be_bytes(b[16..20].try_into().ok()?);
        let h = u32::from_be_bytes(b[20..24].try_into().ok()?);
        return hop(w, h);
    }
    if !b.starts_with(&[0xFF, 0xD8]) {
        return None;
    }
    let mut i = 2;
    while i + 4 <= b.len() {
        if b[i] != 0xFF {
            return None;
        }
        let m = b[i + 1];
        if m == 0xFF {
            i += 1; // byte đệm
            continue;
        }
        if m == 0xD8 || m == 0x01 || (0xD0..=0xD7).contains(&m) {
            i += 2;
            continue;
        }
        let dai = usize::from(u16::from_be_bytes([b[i + 2], b[i + 3]]));
        // SOF0–SOF15 trừ DHT (C4), JPG (C8), DAC (CC)
        if (0xC0..=0xCF).contains(&m) && !matches!(m, 0xC4 | 0xC8 | 0xCC) {
            if i + 9 > b.len() {
                return None;
            }
            let h = u32::from(u16::from_be_bytes([b[i + 5], b[i + 6]]));
            let w = u32::from(u16::from_be_bytes([b[i + 7], b[i + 8]]));
            return hop(w, h);
        }
        if m == 0xDA || dai < 2 {
            return None; // tới dữ liệu ảnh mà chưa gặp SOF
        }
        i += 2 + dai;
    }
    None
}

fn sha256_hex(b: &[u8]) -> String {
    Sha256::digest(b).iter().map(|x| format!("{x:02x}")).collect()
}

/// Dọn các thư mục `gtdd_anh_tho_*` sót trong thư mục tạm (gốc `thu_muc_tam` hay thư mục tạm của hệ thống) có giờ sửa cũ hơn
/// [`TAM_SOT_GIAY`] → số thư mục đã xóa. Như `config.don_thu_muc_tam_sot`: chỉ THƯ MỤC thật (liên kết, tệp bỏ qua), đúng tiền tố;
/// xóa không được thì bỏ qua. Gọi lúc máy thợ khởi động.
pub fn don_tam_sot(thu_muc_tam: Option<&Path>) -> usize {
    let han = std::time::SystemTime::now()
        .checked_sub(std::time::Duration::from_secs(TAM_SOT_GIAY))
        .unwrap_or(std::time::UNIX_EPOCH);
    don_tam_sot_truoc(thu_muc_tam, han)
}

/// [`don_tam_sot`] với mốc `han`: chỉ xóa thư mục có giờ sửa trước mốc.
pub fn don_tam_sot_truoc(thu_muc_tam: Option<&Path>, han: std::time::SystemTime) -> usize {
    let goc = thu_muc_tam.map_or_else(std::env::temp_dir, Path::to_path_buf);
    let Ok(ds) = fs::read_dir(&goc) else { return 0 };
    ds.flatten()
        .filter(|d| d.file_name().to_str().is_some_and(|t| t.starts_with(TIEN_TO_TAM)))
        .filter(|d| {
            // symlink_metadata: liên kết là liên kết (không theo tới thư mục đích)
            fs::symlink_metadata(d.path()).is_ok_and(|m| m.file_type().is_dir() && m.modified().is_ok_and(|t| t < han))
        })
        .filter(|d| fs::remove_dir_all(d.path()).is_ok())
        .count()
}

/// Việc `anh_trang` đang giữ → "xong". Mất việc trước khi tải → Loi::Mat.
pub fn lam_anh_trang(mt: &MoiTruong, giu: &GiuViec) -> Kq<&'static str> {
    if giu.da_mat() {
        return Err(Loi::Mat("mất việc trước khi tải ảnh".into()));
    }
    let mc = Arc::clone(giu.mc());
    lam(&mc, giu.viec(), mt.thu_muc_tam.as_deref(), &mt.goc_du_an)
}

/// Phần làm của việc `anh_trang` (không cần luồng gia hạn — test gọi thẳng). Gói lạ (thiếu trang_id / tệp, ảnh quá trần / không đúng
/// sha256 / không đọc được cỡ) → Loi::GoiLa (máy thợ từ chối, báo lỗi không thử lại); máy chủ lỗi → Loi::MayChu (báo lỗi, thử lại); việc
/// không còn (404 của cửa) → Loi::Mat.
pub fn lam(mc: &MayChu, v: &Viec, thu_muc_tam: Option<&Path>, goc_du_an: &Path) -> Kq<&'static str> {
    let ts = v.tham_so();
    let trang_id = match ts.lay("trang_id") {
        Some(J::Nguyen(n)) if *n > 0 => *n,
        _ => return Err(Loi::GoiLa("việc ảnh thiếu trang_id".into())),
    };
    let sha_goc = match ts.lay("tep").and_then(J::ds).and_then(|d| d.first()) {
        Some(J::Chu(s)) if s.len() == 64 && s.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f')) => s.clone(),
        _ => return Err(Loi::GoiLa("việc ảnh thiếu tệp ảnh gốc".into())),
    };
    let so = ts.lay("so") == Some(&J::Dung(true));
    if so && ts.lay("muc").and_then(J::chu) == Some("bia") {
        // thiếu rapidocr / onnxruntime: từ chối trước khi tải ảnh — báo lỗi một lần, không thử lại tới trần
        kiem_doc_bia(goc_du_an).map_err(|c| Loi::GoiLa(format!("không đọc được mã bìa: {c}")))?;
    }
    let anh = {
        let tam = TamThoi::moi_tien_to(thu_muc_tam, TIEN_TO_TAM)?;
        let f = tam.duong().join("goc");
        match mc.tai_ve_toi_da(&format!("/api/v1/tho/tep/{sha_goc}"), &f, Some(TRAN_TAI)) {
            Err(Loi::Khac(c)) if c.starts_with("tệp dài quá") => return Err(Loi::GoiLa(format!("ảnh gốc lớn quá trần ({c})"))),
            r => r?,
        }
        fs::read(&f)?
        // tam rơi khỏi tầm ở đây: thư mục ảnh hồ sơ xóa ngay, không nằm lại đĩa máy thợ
    };
    if sha256_hex(&anh) != sha_goc {
        return Err(Loi::GoiLa("ảnh tải về không khớp sha256".into()));
    }
    let Some((rong, cao)) = co_anh(&anh) else {
        return Err(Loi::GoiLa("không đọc được cỡ ảnh (không phải JPEG / PNG, hay cạnh quá lớn)".into()));
    };
    if so {
        return lam_so(mc, v, &ts, &anh, goc_du_an);
    }
    let kq = xu_ly(&anh);
    let mut t = Tu::default();
    t.dat("lan_nhan", v.lan_nhan.clone());
    t.dat("trang_id", J::Nguyen(trang_id));
    t.dat("sha_goc", J::Chu(sha_goc));
    if let Some(s) = kq.sha_moi {
        t.dat("sha_moi", J::Chu(s));
    }
    t.dat("rong", J::Nguyen(i64::from(rong)));
    t.dat("cao", J::Nguyen(i64::from(cao)));
    if let Some(g) = kq.goc {
        t.dat("goc", J::Ds(g.iter().map(|p| J::Ds(vec![J::Thuc(p[0]), J::Thuc(p[1])])).collect()));
    }
    if let Some(x) = kq.xoay {
        t.dat("xoay", J::Nguyen(x));
    }
    // tuyến chỉ có ở cửa Rust: 404 có header x-banin-cua → việc không còn (Loi::Mat); 404 không header (cửa chết / chưa bật, Python không
    // có tuyến) → lỗi máy chủ, việc báo lỗi kèm thử lại; 503 chua_xu_ly_duoc của cửa thì tự gửi lại cùng Idempotency-Key
    mc.goi_chi_rust(Method::POST, &format!("/api/v1/tho/viec/{}/anh-xong", v.id), &J::Tu(t))?;
    Ok("xong")
}

/// tiep_nhan.LECH_THE: ảnh (đã nắn) lệch tỉ lệ thẻ 85,6 : 54 dưới chừng này là tấm thẻ đã cắt (`_la_the`).
const LECH_THE: f64 = 0.08;
/// tiep_nhan.LECH_THE_GOC: thẻ có góc mà ảnh nắn lệch tỉ lệ dưới chừng này — bị kéo giãn, co về đúng tỉ lệ thẻ.
const LECH_THE_GOC: f64 = 0.25;
const TY_LE_THE: f64 = 85.6 / 54.0;

fn lech_ty_le(w: usize, h: usize) -> f64 {
    let (w, h) = (w as f64, h as f64);
    (w.max(h) / w.min(h) / TY_LE_THE - 1.0).abs()
}

/// `tiep_nhan._the_bgr`: ảnh trang RGB (nắn theo `goc` nếu có; thẻ bị kéo giãn thì co về tỉ lệ thẻ bằng LANCZOS) → ảnh BGR khi ra tỉ lệ
/// tấm thẻ, không thì None.
fn the_bgr(rgb: &::anh::M8, goc: Option<&::anh::Tu>) -> Option<::anh::M8> {
    let im = match goc {
        None => rgb.clone(),
        Some(g) => {
            let n = ::anh::nan(rgb, g)?;
            let (w, h) = (n.w, n.h);
            if w > 0 && h > 0 && lech_ty_le(w, h) >= LECH_THE && lech_ty_le(w, h) < LECH_THE_GOC {
                let (rw, rh) = if w >= h {
                    (w, (w as f64 * 54.0 / 85.6).round_ties_even() as usize)
                } else {
                    ((h as f64 * 54.0 / 85.6).round_ties_even() as usize, h)
                };
                ::anh::pil::resize(&n, rw, rh, ::anh::pil::Loc::Lanczos)
            } else {
                n
            }
        }
    };
    (im.w > 0 && im.h > 0 && lech_ty_le(im.w, im.h) < LECH_THE).then(|| ::anh::pil::dao_kenh(im))
}

/// anh::the::THE_DAI (cạnh dài thẻ khi xét chiều — `cccd.THE_PX`).
const THE_DAI: f64 = 1012.0;

/// `cccd.xoay_the` trên máy thợ: `anh::xoay_the`; nó không chắc (không có ba dòng MRZ rõ một phía, mã QR không giải được — bản máy chủ
/// khi đó dùng `_vi_tri_qr` của Python: zxing-cpp thấy cả mã hỏng) thì xét lộn ngược theo vị trí mã QR dò được mà không cần giải
/// (`anh::qr::vi_tri`); vẫn không thấy mã, hay mã ở vùng giữa thẻ ([`lon_nguoc_theo_qr`]) → None (không chắc — máy chủ giữ phần việc đó).
pub fn xoay_the(the: &::anh::M8) -> Option<u32> {
    if let Some(x) = ::anh::xoay_the(the) {
        return Some(x);
    }
    let k = THE_DAI / the.w.max(the.h) as f64;
    let nho;
    let mut the = the;
    if k < 0.75 {
        let co = |v: usize| ::anh::anh::tron(v as f64 * k) as usize;
        nho = ::anh::anh::resize_area(the, co(the.w), co(the.h), Some(k));
        the = &nho;
    }
    let doc = the.h > the.w;
    let ngang;
    let the = if doc {
        ngang = the.xoay_90_nguoc();
        &ngang
    } else {
        the
    };
    let nguoc = lon_nguoc_theo_qr(::anh::qr::vi_tri(&::anh::anh::xam(the))?)?;
    Some(match (doc, nguoc) {
        (true, true) => 90,
        (true, false) => 270,
        (false, true) => 180,
        (false, false) => 0,
    })
}

/// Thẻ nằm ngang lộn ngược theo tâm mã QR (0–1): góc dưới trái → lộn ngược, góc trên phải → đúng chiều; mã ở vùng giữa (x hay y trong
/// 0,45–0,55, hay hai góc còn lại) → None (không chắc). KHÁC bản Python có chủ ý (`cccd.py` coi mọi chỗ ngoài góc dưới trái là đúng
/// chiều): chế độ so đếm nhóm này vào 'khong_chac' thay vì đoán.
fn lon_nguoc_theo_qr(q: [f64; 2]) -> Option<bool> {
    if q[0] < 0.45 && q[1] > 0.55 {
        Some(true)
    } else if q[0] > 0.55 && q[1] < 0.45 {
        Some(false)
    } else {
        None
    }
}

/// Dò thẻ trang GT như máy chủ (`_goc_tu_do(jpeg, 'GT')` + `_nhan_gt`): góc 0–1 (None khi không chắc), số độ xoay đúng chiều (0 khi không
/// ra thẻ; None khi chiều thẻ dựa vào mã QR không giải được — bản máy chủ khi đó dùng bản Python).
pub fn do_the_gt(anh: &[u8]) -> Kq<(Option<::anh::Tu>, Option<u32>)> {
    let rgb = ::anh::pil::mo(anh).map_err(|e| Loi::GoiLa(format!("không giải được ảnh ({e})")))?;
    let bgr = ::anh::pil::dao_kenh(rgb.clone());
    let goc = ::anh::goc_tu_do(&bgr, true);
    let xoay = match the_bgr(&rgb, goc.as_ref()) {
        None => Some(0),
        Some(the) => xoay_the(&the),
    };
    Ok((goc, xoay))
}

/// Cấu hình RapidOCR từ các thư mục site-packages: thư mục đầu có cả `rapidocr` lẫn `onnxruntime`, kèm thư viện onnxruntime và ba mô hình
/// mặc định (`ocr::ocr::MO_HINH`), CPU 2 luồng. Thiếu thứ nào → Err nói thiếu gì (máy thợ không cài Python dự án / gói rapidocr).
fn cau_hinh_doc(cac_sp: &[std::path::PathBuf]) -> Result<ocr::CauHinh, String> {
    let sp = cac_sp
        .iter()
        .find(|d| d.join("rapidocr").is_dir() && d.join("onnxruntime").is_dir())
        .ok_or("máy thợ không có rapidocr + onnxruntime")?;
    let ort = sp
        .join("onnxruntime")
        .join("capi")
        .join(if cfg!(windows) { "onnxruntime.dll" } else { "libonnxruntime.so" });
    if !ort.is_file() {
        return Err("máy thợ thiếu thư viện onnxruntime".into());
    }
    let mo_hinh = sp.join("rapidocr").join("models");
    if let Some(t) = ocr::ocr::MO_HINH.iter().find(|t| !mo_hinh.join(t).is_file()) {
        return Err(format!("máy thợ thiếu mô hình rapidocr {t}"));
    }
    Ok(ocr::CauHinh {
        ort,
        mo_hinh,
        may: ocr::May::Cpu,
        luong: 2,
        cuda: None,
        cudnn: None,
    })
}

/// Máy thợ có đọc được mã bìa không (kiểm một lần cho cả tiến trình, chỉ xem tệp — chưa nạp onnxruntime): Err = lý do. Gọi lúc khởi
/// động (ghi cảnh báo) và trước khi tải ảnh của việc so bìa (từ chối ngay, không thử lại — `Loi::GoiLa`).
pub fn kiem_doc_bia(goc_du_an: &Path) -> Result<&'static ocr::CauHinh, &'static str> {
    static KQ: std::sync::OnceLock<Result<ocr::CauHinh, String>> = std::sync::OnceLock::new();
    KQ.get_or_init(|| cau_hinh_doc(&cau_hinh::python::site_packages(goc_du_an)))
        .as_ref()
        .map_err(String::as_str)
}

/// Máy đọc RapidOCR của máy thợ (một cho cả tiến trình — onnxruntime chỉ nạp một lần): onnxruntime + ba mô hình rapidocr của gói Python
/// đang cài (`cau_hinh::python::site_packages`, như `banin` Bước 4). Không có rapidocr / onnxruntime → Err.
pub(crate) fn may_doc_chung(goc_du_an: &Path) -> Result<&'static std::sync::Mutex<ocr::MayDoc>, String> {
    static MAY: std::sync::OnceLock<std::sync::Mutex<ocr::MayDoc>> = std::sync::OnceLock::new();
    if let Some(m) = MAY.get() {
        return Ok(m);
    }
    let ch = kiem_doc_bia(goc_du_an)?;
    let may = ocr::MayDoc::nap(ch).map_err(|e| format!("không nạp được RapidOCR bản Rust ({})", e.0))?;
    Ok(MAY.get_or_init(|| std::sync::Mutex::new(may)))
}

/// Đọc mã bìa như máy chủ (`doc_bia_nen`: `jpeg_trang` — nắn theo góc, xoay theo chiều kim đồng hồ — rồi `goi_y_ma.doc_ma`) bằng
/// `ocr::ma_bia::doc_ma`. Bản Rust không chắc trùng bản Python → {ma: None, khong_chac: true} (máy chủ giữ phần việc đó).
pub fn doc_bia(goc_du_an: &Path, anh: &[u8], goc: Option<&::anh::Tu>, xoay: i64) -> Kq<J> {
    let mut rgb = ::anh::pil::mo(anh).map_err(|e| Loi::GoiLa(format!("không giải được ảnh ({e})")))?;
    if let Some(g) = goc {
        rgb = ::anh::nan(&rgb, g).ok_or_else(|| Loi::GoiLa("vùng nắn quá hẹp".into()))?;
    }
    // PIL rotate(-xoay, expand=True): xoay theo chiều kim đồng hồ = (360 - xoay) / 90 lần quay 90° ngược chiều
    for _ in 0..((360 - xoay.rem_euclid(360)) % 360) / 90 {
        rgb = rgb.xoay_90_nguoc();
    }
    let a = ocr::Anh::moi(rgb.w, rgb.h, rgb.d).map_err(|e| Loi::GoiLa(e.0))?;
    let may = may_doc_chung(goc_du_an).map_err(Loi::GoiLa)?;
    // lượt trước panic giữa lúc giữ khóa (khong_sap bắt): phiên onnxruntime không giữ trạng thái giữa các lần chạy — dùng tiếp
    let mut may = may.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
    let mut t = Tu::default();
    match ocr::ma_bia::doc_ma(&a, |x| may.khung_dong(x)) {
        Ok(k) => {
            t.dat("ma", k.ma.map_or(J::Rong, J::Chu));
            t.dat("can_kiem", J::Dung(k.can_kiem));
            t.dat("ung_vien", J::Ds(k.ung_vien.into_iter().map(J::Chu).collect()));
            t.dat("ly_do", J::Chu(k.ly_do.to_string()));
        }
        Err(_) => {
            t.dat("ma", J::Rong);
            t.dat("khong_chac", J::Dung(true));
        }
    }
    Ok(J::Tu(t))
}

/// Việc chạy song song (`tham_so.so`, GĐ B): làm cùng phần việc với máy chủ trên ảnh đã tải rồi gửi kết quả bằng
/// `POST /tho/viec/{id}/anh-so` — máy chủ chỉ ghi vào việc, không đổi hồ sơ. Mục 'gt': {goc, xoay}; 'bia': {ma, can_kiem, ung_vien,
/// ly_do} (hay {ma: None, khong_chac}).
/// Chạy phần xử lý ảnh (crate `anh` / `ocr`), panic (ảnh lạ làm thư viện sập) → `Loi::GoiLa`: việc báo lỗi không thử lại, máy thợ chạy
/// tiếp. Chưa có trần thời gian: hàm treo thì việc treo theo (luồng gia hạn vẫn giữ việc) — xem PR #964.
fn khong_sap<T>(f: impl FnOnce() -> Kq<T>) -> Kq<T> {
    std::panic::catch_unwind(std::panic::AssertUnwindSafe(f))
        .unwrap_or_else(|_| Err(Loi::GoiLa("xử lý ảnh hỏng giữa chừng (panic)".into())))
}

fn lam_so(mc: &MayChu, v: &Viec, ts: &J, anh: &[u8], goc_du_an: &Path) -> Kq<&'static str> {
    let ket_qua = match ts.lay("muc").and_then(J::chu) {
        Some("gt") => {
            let (goc, xoay) = khong_sap(|| do_the_gt(anh))?;
            let mut k = Tu::default();
            k.dat(
                "goc",
                goc.map_or(J::Rong, |g| {
                    J::Ds(g.iter().map(|p| J::Ds(vec![J::Thuc(p[0]), J::Thuc(p[1])])).collect())
                }),
            );
            k.dat("xoay", xoay.map_or(J::Rong, |x| J::Nguyen(i64::from(x))));
            J::Tu(k)
        }
        Some("bia") => {
            let goc = match ts.lay("goc") {
                None | Some(J::Rong) => None,
                Some(J::Ds(d)) if d.len() == 4 => {
                    let mut g = [[0.0; 2]; 4];
                    for (i, p) in d.iter().enumerate() {
                        let xy: Vec<f64> = p
                            .ds()
                            .map(|v| {
                                v.iter()
                                    .filter_map(|x| match x {
                                        J::Thuc(f) => Some(*f),
                                        J::Nguyen(n) => Some(*n as f64),
                                        _ => None,
                                    })
                                    .collect()
                            })
                            .unwrap_or_default();
                        let [x, y] = xy[..] else {
                            return Err(Loi::GoiLa("góc bìa lạ".into()));
                        };
                        g[i] = [x, y];
                    }
                    Some(g)
                }
                Some(_) => return Err(Loi::GoiLa("góc bìa lạ".into())),
            };
            let xoay = match ts.lay("xoay") {
                Some(J::Nguyen(n)) => *n,
                _ => 0,
            };
            khong_sap(|| doc_bia(goc_du_an, anh, goc.as_ref(), xoay))?
        }
        m => return Err(Loi::GoiLa(format!("máy thợ chưa làm được mục so {}", m.unwrap_or("?")))),
    };
    let mut t = Tu::default();
    t.dat("lan_nhan", v.lan_nhan.clone());
    t.dat("ket_qua", ket_qua);
    mc.goi_chi_rust(Method::POST, &format!("/api/v1/tho/viec/{}/anh-so", v.id), &J::Tu(t))?;
    Ok("xong")
}

#[cfg(test)]
mod tests {
    use std::io::{BufRead, BufReader, Read, Write};
    use std::net::TcpListener;
    use std::sync::Mutex;

    use super::*;

    /// JPEG tối thiểu: SOI, APP0 (16 byte), SOF0 cao 600 rộng 800.
    fn jpeg() -> Vec<u8> {
        let mut b = vec![0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x10];
        b.extend([0u8; 14]);
        b.extend([0xFF, 0xC0, 0x00, 0x11, 0x08, 0x02, 0x58, 0x03, 0x20, 0x03]);
        b.extend([0u8; 9]);
        b
    }

    /// Các trả lời của máy chủ giả: (mã, header thêm, thân byte, Content-Length khai).
    type Tra = Vec<(u16, &'static str, Vec<u8>, Option<usize>)>;
    /// Các yêu cầu máy chủ giả đã nhận: (dòng đầu, thân).
    type Da = Arc<Mutex<Vec<(String, String)>>>;
    /// Một ca lỗi: trả lời của máy chủ giả + phép kiểm lỗi nhận được.
    type CaLoi = (Tra, fn(&Loi) -> bool);

    /// Máy chủ giả trả lần lượt (mã, header thêm, thân byte, Content-Length khai — None: đúng cỡ thân) → (địa chỉ, dòng đầu + thân nhận).
    fn may_gia(tra: Tra) -> (String, Da) {
        let l = TcpListener::bind("127.0.0.1:0").expect("cổng");
        let dia_chi = format!("http://{}", l.local_addr().expect("địa chỉ"));
        let da: Da = Arc::default();
        let da2 = Arc::clone(&da);
        std::thread::spawn(move || {
            for (ma, dau, than, khai) in tra {
                let Ok((s, _)) = l.accept() else { return };
                let mut r = BufReader::new(s.try_clone().expect("chép"));
                let mut dong = String::new();
                let _ = r.read_line(&mut dong);
                let mut dai = 0usize;
                loop {
                    let mut h = String::new();
                    if r.read_line(&mut h).is_err() || h.trim().is_empty() {
                        break;
                    }
                    if let Some(v) = h.to_ascii_lowercase().strip_prefix("content-length:") {
                        dai = v.trim().parse().unwrap_or(0);
                    }
                }
                let mut b = vec![0u8; dai];
                let _ = r.read_exact(&mut b);
                da2.lock()
                    .expect("khóa")
                    .push((dong.trim().to_string(), String::from_utf8_lossy(&b).into_owned()));
                let mut s = s;
                let _ = write!(
                    s,
                    "HTTP/1.1 {ma} X\r\n{dau}Content-Length: {}\r\nConnection: close\r\n\r\n",
                    khai.unwrap_or(than.len())
                );
                let _ = s.write_all(&than);
            }
        });
        (dia_chi, da)
    }

    fn viec(sha: &str) -> Viec {
        let j = cau_hinh::json::doc(&format!(
            r#"{{"id": 7, "lan_nhan": 1, "loai": "anh_trang", "tham_so": {{"ho_so_id": 2, "trang_id": 3, "tep": ["{sha}"]}}}}"#
        ))
        .expect("json");
        Viec::tu(j).expect("việc")
    }

    fn tam_rong(goc: &Path) -> bool {
        fs::read_dir(goc)
            .expect("đọc")
            .flatten()
            .all(|d| !d.file_name().to_string_lossy().starts_with(TIEN_TO_TAM))
    }

    const VIEC_XONG: &str = r#"{"id": 7, "trang_thai": "xong"}"#;

    #[test]
    fn co_anh_png_jpeg_va_dang_la() {
        let mut png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR".to_vec();
        png.extend(640u32.to_be_bytes());
        png.extend(480u32.to_be_bytes());
        assert_eq!(co_anh(&png), Some((640, 480)));
        let mut to = png[..16].to_vec();
        to.extend(4_000_000_000u32.to_be_bytes());
        to.extend(10u32.to_be_bytes());
        assert_eq!(co_anh(&to), None); // PNG khai cạnh quá trần
        assert_eq!(co_anh(&jpeg()), Some((800, 600)));
        assert_eq!(co_anh(b"GIF89a"), None);
        assert_eq!(co_anh(&[0xFF, 0xD8, 0xFF, 0xDA, 0x00, 0x02]), None);
        assert_eq!(xu_ly(&jpeg()), KetQua::default());
    }

    #[test]
    fn lam_thanh_cong_bao_anh_xong_va_xoa_thu_muc_tam() {
        let tmp = TamThoi::moi(None).expect("tạm");
        let anh = jpeg();
        let sha = sha256_hex(&anh);
        let (dc, da) = may_gia(vec![
            (200, "", anh, None),
            (200, "x-banin-cua: rust\r\n", VIEC_XONG.as_bytes().to_vec(), None),
        ]);
        let mc = MayChu::moi(&dc, "khoa").expect("mc").khong_nghi();
        assert_eq!(lam(&mc, &viec(&sha), Some(tmp.duong()), Path::new(".")).expect("lam"), "xong");
        let da = da.lock().expect("khóa").clone();
        assert_eq!(da[0].0, format!("GET /api/v1/tho/tep/{sha} HTTP/1.1"));
        assert_eq!(da[1].0, "POST /api/v1/tho/viec/7/anh-xong HTTP/1.1");
        let than = cau_hinh::json::doc(&da[1].1).expect("thân");
        assert_eq!(than.lay("rong"), Some(&J::Nguyen(800)));
        assert_eq!(than.lay("cao"), Some(&J::Nguyen(600)));
        assert_eq!(than.lay("trang_id"), Some(&J::Nguyen(3)));
        assert_eq!(than.lay("sha_goc"), Some(&J::Chu(sha)));
        assert!(than.lay("goc").is_none() && than.lay("xoay").is_none() && than.lay("sha_moi").is_none());
        assert!(tam_rong(tmp.duong()));
    }

    #[test]
    fn lam_loi_tai_sha_sai_qua_tran_khong_bao_xong_va_xoa_thu_muc_tam() {
        let tmp = TamThoi::moi(None).expect("tạm");
        let sha = sha256_hex(&jpeg());
        let cac: Vec<CaLoi> = vec![
            (vec![(404, "", r#"{"loi": "Không có tệp"}"#.as_bytes().to_vec(), None)], |e| {
                matches!(e, Loi::MayChu { .. })
            }),
            (
                vec![(200, "", b"khac".to_vec(), None)],
                |e| matches!(e, Loi::GoiLa(c) if c.contains("sha256")),
            ),
            (
                vec![(200, "", Vec::new(), Some(70 * 1024 * 1024))],
                |e| matches!(e, Loi::GoiLa(c) if c.contains("trần")),
            ),
        ];
        for (tra, kiem) in cac {
            let (dc, da) = may_gia(tra);
            let mc = MayChu::moi(&dc, "khoa").expect("mc").khong_nghi();
            let e = lam(&mc, &viec(&sha), Some(tmp.duong()), Path::new(".")).expect_err("phải lỗi");
            assert!(kiem(&e), "{e:?}");
            assert_eq!(da.lock().expect("khóa").len(), 1); // không gửi anh-xong
            assert!(tam_rong(tmp.duong()));
        }
    }

    #[test]
    fn bao_xong_404_co_header_cua_la_mat_viec_khong_header_la_loi_tam_thoi() {
        let tmp = TamThoi::moi(None).expect("tạm");
        let anh = jpeg();
        let sha = sha256_hex(&anh);
        let loi = r#"{"loi": "Không có việc này.", "ma": "khong_co"}"#.as_bytes().to_vec();
        for (dau, mat) in [("x-banin-cua: rust\r\n", true), ("", false)] {
            let (dc, _) = may_gia(vec![(200, "", anh.clone(), None), (404, dau, loi.clone(), None)]);
            let mc = MayChu::moi(&dc, "khoa").expect("mc").khong_nghi();
            let e = lam(&mc, &viec(&sha), Some(tmp.duong()), Path::new(".")).expect_err("phải lỗi");
            assert_eq!(matches!(e, Loi::Mat(_)), mat, "{e:?}");
            assert_eq!(matches!(e, Loi::MayChu { ma: Some(404), .. }), !mat, "{e:?}");
            assert!(tam_rong(tmp.duong()));
        }
    }

    #[test]
    fn viec_so_muc_chua_lam_duoc_tu_choi_khong_gui_anh_so() {
        let tmp = TamThoi::moi(None).expect("tạm");
        let anh = jpeg();
        let sha = sha256_hex(&anh);
        let j = cau_hinh::json::doc(&format!(
            r#"{{"id": 8, "lan_nhan": 1, "loai": "anh_trang", "tham_so": {{"so": true, "muc": "khac", "trang_id": 3, "tep": ["{sha}"]}}}}"#
        ))
        .expect("json");
        let (dc, da) = may_gia(vec![(200, "", anh, None)]);
        let mc = MayChu::moi(&dc, "khoa").expect("mc").khong_nghi();
        let e = lam(&mc, &Viec::tu(j).expect("việc"), Some(tmp.duong()), Path::new(".")).expect_err("phải lỗi");
        assert!(matches!(&e, Loi::GoiLa(c) if c.contains("khac")), "{e:?}");
        assert_eq!(da.lock().expect("khóa").len(), 1);
        assert!(tam_rong(tmp.duong()));
    }

    #[test]
    fn don_tam_sot_chi_xoa_thu_muc_cua_may_tho_cu_hon_mot_gio() {
        let tmp = TamThoi::moi(None).expect("tạm");
        for t in ["gtdd_anh_tho_a", "gtdd_anh_tho_b", "gtdd_anh_buoc4", "banin_tho_c"] {
            fs::create_dir_all(tmp.duong().join(t).join("con")).expect("tạo");
        }
        fs::write(tmp.duong().join("gtdd_anh_tho_tep"), b"x").expect("ghi");
        let ten = || -> Vec<String> {
            let mut v: Vec<String> = fs::read_dir(tmp.duong())
                .expect("đọc")
                .flatten()
                .map(|d| d.file_name().to_string_lossy().into_owned())
                .collect();
            v.sort();
            v
        };
        // vừa tạo (< 1 giờ): không xóa gì — có thể là lượt đang chạy
        assert_eq!(don_tam_sot(Some(tmp.duong())), 0);
        assert_eq!(ten().len(), 5);
        // mốc sau giờ sửa (như đã quá một giờ): chỉ thư mục gtdd_anh_tho_*; thư mục Bước 4 của Python (gtdd_anh_ trơn), tệp, tên khác giữ
        let sau = std::time::SystemTime::now() + std::time::Duration::from_secs(10);
        assert_eq!(don_tam_sot_truoc(Some(tmp.duong()), sau), 2);
        assert_eq!(ten(), vec!["banin_tho_c", "gtdd_anh_buoc4", "gtdd_anh_tho_tep"]);
    }

    #[cfg(windows)]
    #[test]
    fn don_tam_sot_bo_qua_lien_ket() {
        let tmp = TamThoi::moi(None).expect("tạm");
        let dich = tmp.duong().join("that");
        fs::create_dir_all(dich.join("con")).expect("tạo");
        if std::os::windows::fs::symlink_dir(&dich, tmp.duong().join("gtdd_anh_tho_lk")).is_err() {
            return; // máy không cho tạo liên kết (thiếu quyền / Developer Mode)
        }
        let sau = std::time::SystemTime::now() + std::time::Duration::from_secs(10);
        assert_eq!(don_tam_sot_truoc(Some(tmp.duong()), sau), 0);
        assert!(dich.join("con").is_dir());
    }

    #[test]
    #[allow(clippy::panic)]
    fn khong_sap_doi_panic_thanh_tu_choi() {
        assert!(matches!(khong_sap(|| Ok(1)), Ok(1)));
        let e = khong_sap::<()>(|| panic!("thử")).expect_err("phải lỗi");
        assert!(matches!(&e, Loi::GoiLa(c) if c.contains("panic")), "{e:?}");
    }

    #[test]
    fn lon_nguoc_theo_qr_vung_giua_la_khong_chac() {
        assert_eq!(lon_nguoc_theo_qr([0.2, 0.8]), Some(true));
        assert_eq!(lon_nguoc_theo_qr([0.8, 0.2]), Some(false));
        for q in [[0.5, 0.5], [0.3, 0.5], [0.5, 0.8], [0.2, 0.2], [0.8, 0.8], [0.45, 0.6], [0.6, 0.45]] {
            assert_eq!(lon_nguoc_theo_qr(q), None, "{q:?}");
        }
    }

    #[test]
    fn cau_hinh_doc_thieu_rapidocr_onnxruntime_la_loi() {
        let tmp = TamThoi::moi(None).expect("tạm");
        let sp = tmp.duong().join("site-packages");
        let ds = vec![sp.clone()];
        let loi = |ds: &[std::path::PathBuf]| cau_hinh_doc(ds).err().unwrap_or_default();
        assert!(loi(&[]).contains("không có rapidocr"));
        assert!(loi(&ds).contains("không có rapidocr"));
        fs::create_dir_all(sp.join("rapidocr").join("models")).expect("tạo");
        assert!(loi(&ds).contains("không có rapidocr"), "thiếu onnxruntime");
        let capi = sp.join("onnxruntime").join("capi");
        fs::create_dir_all(&capi).expect("tạo");
        assert!(loi(&ds).contains("thư viện onnxruntime"));
        fs::write(capi.join(if cfg!(windows) { "onnxruntime.dll" } else { "libonnxruntime.so" }), b"x").expect("ghi");
        assert!(loi(&ds).contains("mô hình rapidocr"));
        for t in ocr::ocr::MO_HINH {
            fs::write(sp.join("rapidocr").join("models").join(t), b"x").expect("ghi");
        }
        let ch = cau_hinh_doc(&ds).expect("đủ tệp");
        assert_eq!(ch.mo_hinh, sp.join("rapidocr").join("models"));
        assert_eq!(ch.luong, 2);
    }

    #[test]
    fn mac_dinh_khong_nhan_anh_trang() {
        let doc = |argv: &[&str]| match crate::tham_so::doc(&argv.iter().map(|x| (*x).to_string()).collect::<Vec<_>>()) {
            Ok(a) => a.loai,
            Err(_) => panic!("tham số sai"),
        };
        assert!(
            !doc(&["chay", "--may-chu", "http://x"])
                .iter()
                .any(|x| LAM_ANH.contains(&x.as_str()))
        );
        assert_eq!(
            doc(&["chay", "--may-chu", "http://x", "--loai", "anh_trang"]),
            vec!["anh_trang".to_string()]
        );
    }
}
