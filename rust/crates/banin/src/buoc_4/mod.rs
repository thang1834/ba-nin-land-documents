//! `banin buoc-4`: Bước 4 (scripts/4_ocr_processor.py) — cùng tham số, câu `parser.error`, câu in và mã thoát.
//!
//! Bản Rust làm `--chi-tao-ra-soat` (`rebuild_ra_soat`: dựng lại bảng rà soát từ JSON hồ sơ, dựng `tong_ket.json` khi thiếu mà đủ JSON,
//! tính lại `ho_so_chua_xong` của phiên theo đơn vị). Mọi chế độ khác — OCR theo đơn vị (`--don-vi`, cả `--ocr-lai`, `--ghi-de`,
//! `--ke-ca-da-lam`), `--loai ddk`, `--dot --source`, `--phan-tich-lai`, `--toa-do` / `--toa-do-llm`, `--skip-ocr` — nhường bản Python
//! (mã [`nhuong::MA_NHUONG`]) trước khi in / ghi gì. Trong `--chi-tao-ra-soat`, mọi chỗ bản Python chết bằng traceback (JSON / manifest
//! hỏng hay thiếu khóa, kiểu lạ) cũng nhường; mọi thứ được đọc và kiểm hết trước khi ghi file đầu tiên.

#[cfg(windows)]
mod canh_bao;
#[cfg(windows)]
mod dia_ban;
#[cfg(windows)]
mod don_vi;
#[cfg(windows)]
mod ho_so;
#[cfg(windows)]
pub mod khung;
#[cfg(windows)]
pub mod pdf;
pub mod python;
#[cfg(windows)]
mod so_llm;
#[cfg(windows)]
mod tiep_nhan;
#[cfg(windows)]
mod trang;

use std::borrow::Cow;
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};

use cau_hinh::duong_dan::thu_muc_dot;
use cau_hinh::json::{self, J, Tu as JTu};
use cau_hinh::nguon::tim_json_ho_so;
use cau_hinh::phien::{bang_ra_soat, phien_ddk_cua, phien_ocr_cua};
use cau_hinh::{CauHinh, Loi, don_thu_muc_tam_sot, tep};
use chrono::Local;
use loi::chu::{loi_don_vi, ten_don_vi};
use loi::dong::{DiaBan, build_rows};
use loi::gia::{Tu, V};
use loi::quy_doi::Bang;

use crate::nhuong::{self, Kq, Ngung, nhuong};
use crate::tham_so::{self as ts, GiaTri, Kieu, Lenh, ThamSo};

const TEN: &str = "buoc-4";

/// `POOL_VO`
const POOL_VO: &str = "BrokenProcessPool: tiến trình con bị ngắt (thiếu RAM / lỗi bản địa) — thường không phải lỗi file của hồ sơ này";
/// `DUNG_SOM`
const DUNG_SOM: &str = "chưa OCR: Bước 4 ngừng nhận hồ sơ mới vì tài khoản trong 9router mất đăng nhập";
/// `CACH_DUNG_SOM`
const CACH_DUNG_SOM: &str = "đăng nhập lại tài khoản đó trong dashboard 9router (http://localhost:20128/dashboard)";
/// `TRANG_KEYS`
pub(crate) const TRANG_KEYS: [&str; 9] = [
    "trang_ok",
    "trang_loi",
    "trang_thieu_engine",
    "trang_text_layer",
    "trang_llm",
    "trang_tesseract",
    "trang_het_han_muc",
    "trang_chua_ocr",
    "trang_chan",
];
/// `config.TAM_SOT_GIAY`
const TAM_SOT_GIAY: u64 = 3600;
/// Khóa nội bộ của dòng Bước 4 mà bảng rà soát đọc (như cầu `tao_ra_soat` của `crates/py`); khóa khác không ghi vào bảng.
const KHOA_B4: [&str; 10] = [
    "_id",
    "_ma_ho_so",
    "_phan_loai",
    "_rel",
    "_issues",
    "_file_gcn",
    "_file_gt",
    "_so_trang",
    "_fields_src",
    "_loai_ho_so",
];

// ---------------------------------------------------------------- tham số
const fn ts1(ten: &'static [&'static str], kieu: Kieu, gia_tri: &'static str, giup: &'static str) -> ThamSo {
    ts::mot(ten, kieu, gia_tri, giup)
}

pub fn lenh() -> Lenh {
    Lenh {
        ten: TEN,
        mo_ta: "Bước 4: tiếp nhận ZIP/thư mục, OCR, đối chiếu",
        tham_so: vec![
            ts1(
                &["--source"],
                Kieu::Mot,
                "SOURCE",
                "File .zip hoặc thư mục chứa PDF (bắt buộc trừ khi --chi-tao-ra-soat / --don-vi; với --don-vi mặc định là dau_vao/ho_so_quet/<tên đơn vị>/)",
            ),
            ts1(
                &["--dot", "--phien", "--batch-id", "--run-id"],
                Kieu::Mot,
                "DOT",
                "Mã phiên, ví dụ phien01_2026-10-21 (dùng chung Bước 1–5); bắt buộc trừ khi có --don-vi (mặc định ocr_<tên đơn vị>)",
            ),
            ts1(
                &["--don-vi"],
                Kieu::Mot,
                "TÊN",
                "OCR theo đơn vị (tổ dân phố / xóm, hoặc tên phường/xã khi làm cả xã): phiên dot/ocr_<tên dạng mã>, nguồn dau_vao/ho_so_quet/<tên>/; CHỈ OCR hồ sơ chưa có kết quả ở phiên này hay phiên cũ nào của địa bàn, và OCR lại hồ sơ chưa OCR xong (còn trang lỗi — hết hạn mức…) ở phiên này; nối dòng vào bảng rà soát đang có (giữ chỉnh sửa); --ghi-de = OCR lại mọi hồ sơ của đơn vị. Phiên đã là của đơn vị khác cùng mã (tên chỉ khác dấu / ký tự) thì dừng, không OCR",
            ),
            ts1(
                &["--loai"],
                Kieu::Chon(&["gcn", "ddk"]),
                "",
                "gcn = hồ sơ GCN + GT (mặc định). ddk = đơn đăng ký đất đai chưa có GCN + CCCD (cần --don-vi; nguồn dau_vao/bieu_mau_da_ky/<đơn vị>/, mỗi hồ sơ một thư mục con; phiên ddk_<đơn vị>; mã hồ sơ CHUACOGIAY_<mã xã>_<tờ>_<thửa> đặt theo tờ / thửa đọc trên đơn)",
            ),
            ts1(
                &["--ghi-de"],
                Kieu::Co,
                "",
                "Chuyển kết quả OCR cũ của phiên (ho_so/, manifest, tong_ket, ra_soat*.xlsx, bao_cao/, danh_gia/, log/) vào dot/<mã>/_cu_<thời gian>/ rồi chạy lại; không xóa gì, không đụng phan_loai/ (Bước 1) và bieu_mau/ (Bước 3). Với --don-vi: \"Ép chạy lại\" — OCR lại mọi hồ sơ của đơn vị",
            ),
            ts1(
                &["--khong-sap-xep"],
                Kieu::Co,
                "",
                "Không di chuyển PDF rời trong thư mục nguồn vào <Mã>/ trước khi sao chép (mặc định có sắp xếp; ảnh chụp trong <Mã>/ vẫn được ghép thành PDF khi chạy --don-vi)",
            ),
            ts1(
                &["--ke-ca-da-lam"],
                Kieu::Co,
                "",
                "Với --don-vi: OCR cả hồ sơ có mã trong danh sách đã làm của địa bàn (Biểu 1 khai ở dia_ban.json \"da_lam\" — mặc định những hồ sơ này không OCR, log \"• N hồ sơ đã có trong <file> (đã làm) — không OCR\")",
            ),
            // nargs='+' không extend: lặp thì lấy lần cuối — chỉ dùng để kiểm có / không ở đây (chế độ OCR nhường bản Python)
            ts1(
                &["--ocr-lai"],
                Kieu::Nhieu,
                "MÃ",
                "Với --don-vi (hồ sơ GCN): OCR lại các hồ sơ này (đã OCR ở chính phiên ocr_<đơn vị>) như hồ sơ chưa OCR xong — kết quả cũ của chúng dời vào _cu_<giờ>/, dòng cũ chưa ai rà soát đặt Loại bỏ, dòng đã rà soát giữ nguyên; các hồ sơ khác không đụng (thay cho Ép chạy lại cả đơn vị khi chỉ vài hồ sơ đọc sai / có PDF mới)",
            ),
            ts::DIA_BAN,
            ts1(&["--skip-ocr"], Kieu::Co, "", "Chỉ lập manifest và render trang"),
            ts1(
                &["--engine"],
                Kieu::Chon(&["llm", "tesseract"]),
                "",
                "llm = qua 9router (config.LLM_PROVIDERS; Tesseract đang tắt, không có đường lùi); tesseract = chỉ cục bộ, chỉ khi bật config.TESSERACT_ENABLED",
            ),
            ts1(
                &["--workers"],
                Kieu::SoNguyen,
                "WORKERS",
                "Số hồ sơ OCR song song (mỗi hồ sơ một việc; mặc định 1 khi chạy tay, giao diện mặc định = số nhân CPU); 9router báo 429 thì giảm",
            ),
            ts1(
                &["--chi-tao-ra-soat"],
                Kieu::Co,
                "",
                "Không OCR lại; tạo lại ra_soat.xlsx từ JSON của batch đã có (không ghi đè bảng cũ)",
            ),
            ts1(
                &["--phan-tich-lai"],
                Kieu::Co,
                "",
                "Không OCR lại; phân tích lại từ văn bản đã OCR trong JSON (sau khi sửa quy tắc), ghi lại ho_so/*.json và bảng rà soát mới",
            ),
            ts1(
                &["--toa-do"],
                Kieu::Co,
                "",
                "Không OCR lại; tính tọa độ ô trên ảnh (khung dòng RapidOCR, ocr/toa_do.py) cho mọi hồ sơ đã OCR của phiên còn thiếu, ghi vào ho_so/<Mã>/<Mã>.json — song song tối đa --workers tiến trình (GPU: config.RAPIDOCR_GPU_TIEN_TRINH; CPU: chung nửa số luồng CPU), không gọi LLM; cần pip install rapidocr onnxruntime (GPU: onnxruntime-directml)",
            ),
            ts1(
                &["--toa-do-llm"],
                Kieu::Co,
                "",
                "Như --toa-do nhưng hỏi model OCR (combo 9router) hộp của từng ô theo giá trị đã có — một yêu cầu mỗi trang, --workers hồ sơ cùng lúc, tốn hạn mức, ảnh rời máy như OCR; nhanh hơn RapidOCR trên máy yếu, đúng trên GCN mẫu mới + thẻ",
            ),
        ],
    }
}

/// `args.dot` khác rỗng
fn dot_vao(g: &GiaTri) -> Option<&str> {
    g.lay("--dot").filter(|d| !d.is_empty())
}

/// Các câu `parser.error` của `main()`. `--don-vi` sai thì bản Python dừng SystemExit trước các câu này — để `chay` báo.
pub fn kiem_tham_so(g: &GiaTri) -> String {
    let ddk = g.lay("--loai") == Some("ddk");
    match g.lay("--don-vi") {
        Some(dv) if !loi_don_vi(dv).is_empty() => return String::new(),
        Some(_) => {}
        None if ddk => return "--loai ddk cần --don-vi <tên thôn> (nguồn dau_vao/bieu_mau_da_ky/<thôn>/)".into(),
        None if dot_vao(g).is_none() => return "cần --dot <mã phiên> hoặc --don-vi <tên đơn vị>".into(),
        None => {}
    }
    if g.co("--ocr-lai") && (!g.co("--don-vi") || ddk || g.co("--ghi-de")) {
        return "--ocr-lai chỉ đi với --don-vi (hồ sơ GCN), không cùng --ghi-de (Ép chạy lại đã OCR lại mọi hồ sơ)".into();
    }
    String::new()
}

pub fn chay(c: &mut CauHinh, g: &GiaTri) -> cau_hinh::Kq<u8> {
    let mut ra = String::new();
    let kq = chay_kq(c, g, &mut ra);
    if !matches!(kq, Err(Ngung::Nhuong(_))) {
        let mut o = std::io::stdout().lock();
        let _ = o.write_all(ra.as_bytes());
        let _ = o.flush();
    }
    nhuong::ket(TEN, kq)
}

fn chay_kq(c: &mut CauHinh, g: &GiaTri, ra: &mut String) -> Kq<u8> {
    let ddk = g.lay("--loai") == Some("ddk");
    let mut dot = dot_vao(g).map(str::to_string);
    let mut don_vi = None;
    if let Some(dv) = g.lay("--don-vi") {
        let l = loi_don_vi(dv);
        if !l.is_empty() {
            return Err(Ngung::Loi(Loi::Dung(format!("✗ --don-vi: {l}"))));
        }
        let t = ten_don_vi(dv);
        if dot.is_none() {
            dot = Some(if ddk { phien_ddk_cua(&t)? } else { phien_ocr_cua(&t)? });
        }
        don_vi = Some(t);
    }
    let Some(dot) = dot else {
        return nhuong("thiếu mã phiên");
    };
    if g.co("--toa-do") || g.co("--toa-do-llm") {
        return nhuong("--toa-do chưa có bản Rust");
    }
    if !g.co("--chi-tao-ra-soat") {
        return chay_ocr(c, g, &dot, don_vi.as_deref(), ddk);
    }
    let dd = c.ap_dung_dia_ban(g.lay("--dia-ban"), Some(&dot))?;
    let td = thu_muc_dot(&dot, &dd.dot)?;
    let lam = doc_phien(&td.dot)?;
    // validate.dat_don_vi(args.don_vi or manifest "don_vi") + phần địa bàn build_rows hỏi (chỉ khi có dòng chờ phải dựng)
    let dv_phien = don_vi.clone().or_else(|| lam.don_vi.clone()).filter(|d| !d.trim().is_empty());
    let dia = if lam.ho_so_loi.is_empty() {
        None
    } else {
        let bang = cau_hinh::khai_bao::bang_quy_doi(c.quy_doi_to(None, None).as_ref()).or_else(|_| kc("bảng quy đổi tờ"))?;
        Some(DiaBanCho {
            ma_xa: c.doc_ma_xa(None, None),
            bang,
            don_vi: dv_phien.map(|d| d.trim().to_string()),
        })
    };

    let tieu = if ddk {
        "BƯỚC 4: OCR ĐƠN ĐĂNG KÝ ĐẤT ĐAI CHƯA CÓ GCN + CCCD"
    } else {
        "BƯỚC 4: TIẾP NHẬN VÀ OCR HỒ SƠ QUÉT"
    };
    let don_vi = don_vi.map_or_else(String::new, |d| format!(" — ĐƠN VỊ {}", d.to_uppercase()));
    let gach = "=".repeat(80);
    let dia_ban = c.dia_ban.clone().unwrap_or_else(|| "None".into());
    ra.push_str(&format!("{gach}\n{tieu}{don_vi}\n{gach}\n"));
    ra.push_str(&format!("   Địa bàn: {dia_ban} — phiên: {dot} → {}\n", tep::chu(&td.dot)));
    don_thu_muc_tam_sot(&thu_muc_tam(), TAM_SOT_GIAY);
    let (target, n) = ghi_phien(&td.dot, &lam, dia.as_ref(), &dia_ban, ra)?;
    ra.push_str(&format!("✅ Đã tạo lại bảng rà soát {n} dòng: {}\n", tep::chu(&target)));
    Ok(0)
}

/// Chế độ OCR: chỉ OCR theo đơn vị hồ sơ GCN (`ocr_theo_don_vi`) có bản Rust (máy thợ Windows); khác → nhường.
fn chay_ocr(c: &mut CauHinh, g: &GiaTri, dot: &str, don_vi: Option<&str>, ddk: bool) -> Kq<u8> {
    let Some(don_vi) = don_vi else {
        return nhuong("--dot --source (không theo đơn vị) chưa có bản Rust");
    };
    if ddk || g.co("--phan-tich-lai") || g.co("--ghi-de") || g.co("--ocr-lai") || g.co("--skip-ocr") {
        return nhuong("--loai ddk / --phan-tich-lai / --ghi-de / --ocr-lai / --skip-ocr chưa có bản Rust");
    }
    if g.lay("--engine").is_some_and(|e| e != "llm") {
        return nhuong("--engine tesseract");
    }
    #[cfg(not(windows))]
    {
        let _ = (c, g, dot, don_vi);
        nhuong("OCR bản Rust chỉ có trên Windows")
    }
    #[cfg(windows)]
    {
        let dd = c.ap_dung_dia_ban(g.lay("--dia-ban"), Some(dot))?;
        let td = thu_muc_dot(dot, &dd.dot)?;
        if c.doc_ma_xa(None, None).is_empty() {
            return nhuong("địa bàn chưa khai mã xã (bản Python tra bảng địa chỉ 2 cấp)");
        }
        let gach = "=".repeat(80);
        let dia_ban = c.dia_ban.clone().unwrap_or_else(|| "None".into());
        let dau = format!(
            "{gach}
BƯỚC 4: TIẾP NHẬN VÀ OCR HỒ SƠ QUÉT — ĐƠN VỊ {}
{gach}
   Địa bàn: {dia_ban} — phiên: {dot} → {}
",
            don_vi.to_uppercase(),
            tep::chu(&td.dot)
        );
        don_thu_muc_tam_sot(&thu_muc_tam(), TAM_SOT_GIAY);
        let workers = g.lay("--workers").and_then(|w| loi::py::cat(w).parse::<i64>().ok()).unwrap_or(1);
        let ts = don_vi::ThamSo {
            don_vi: don_vi.to_string(),
            dot: dot.to_string(),
            source: g.lay("--source").map(str::to_string),
            khong_sap_xep: g.co("--khong-sap-xep"),
            ke_ca_da_lam: g.co("--ke-ca-da-lam"),
            workers,
        };
        don_vi::chay(c, &ts, &dia_ban, &td, dau)
    }
}

/// `tempfile.gettempdir()`: TMPDIR, TEMP, TMP rồi thư mục tạm của hệ thống
pub(crate) fn thu_muc_tam() -> PathBuf {
    ["TMPDIR", "TEMP", "TMP"]
        .iter()
        .filter_map(std::env::var_os)
        .map(PathBuf::from)
        .find(|p| p.is_dir())
        .unwrap_or_else(std::env::temp_dir)
}

// ---------------------------------------------------------------- dựng lại bảng rà soát (rebuild_ra_soat)
/// Một mục manifest (`ingest.ManifestEntry`): phần bảng rà soát dùng.
struct Muc {
    ten_file: String,
    ma_ho_so: String,
    loai: String,
    trang_thai: String,
    ly_do: String,
    canh_bao: Vec<String>,
}

/// Hồ sơ của `group_by_ho_so`: tên file GCN, GT
pub(crate) struct Nhom {
    pub ma: String,
    pub gcn: Vec<String>,
    pub gt: Vec<String>,
}

/// Mọi thứ đọc được của phiên, đã kiểm kiểu (chỗ bản Python chết → nhường).
struct Phien {
    /// JSON hồ sơ đã đọc
    hs: Vec<J>,
    /// mã của từng JSON hồ sơ
    ma_hs: Vec<String>,
    rows: Vec<Tu>,
    muc: Vec<Muc>,
    nhom: Vec<Nhom>,
    theo_don_vi: bool,
    /// manifest "don_vi" (chữ)
    don_vi: Option<String>,
    /// `tong_ket.json` có (Path.exists)
    co_tk: bool,
    /// {mã: lỗi} của tong_ket.json
    ho_so_loi: Vec<(String, String)>,
}

fn kc<T>(ly_do: &str) -> Kq<T> {
    nhuong(ly_do.to_string())
}

/// `json.load(open(p, encoding='utf-8'))`; không đọc được / hỏng → nhường (bản Python chết)
fn doc_json_chet(p: &Path) -> Kq<J> {
    let Ok(b) = fs::read(p) else {
        return kc("không đọc được JSON");
    };
    json::doc_byte(&b).or_else(|_| kc("JSON hỏng"))
}

/// `_doc_json`: lỗi đọc / JSON hỏng → None
fn doc_json_im(p: &Path) -> Option<J> {
    json::doc_byte(&fs::read(p).ok()?).ok()
}

/// `json.load` → giá trị; số quá 64 bit → nhường
fn v_tu_j(j: &J) -> Kq<V> {
    Ok(match j {
        J::Rong => V::Rong,
        J::Dung(b) => V::Dung(*b),
        J::Nguyen(n) => V::So(*n),
        J::Lon(_) => return kc("số quá lớn trong dòng"),
        J::Thuc(x) => V::Thuc(*x),
        J::Chu(s) => V::Chu(s.clone()),
        J::Ds(d) => V::Ds(d.iter().map(v_tu_j).collect::<Kq<_>>()?),
        J::Tu(t) => V::Tu(Tu(t
            .0
            .iter()
            .map(|(k, v)| Ok((Cow::Owned(k.clone()), v_tu_j(v)?)))
            .collect::<Kq<_>>()?)),
    })
}

/// `review.khoi_phuc_ngay` cho một ô D / J: chuỗi 10 ký tự mà `datetime.fromisoformat` đọc được → ngày. Dạng tuần ISO → nhường.
fn khoi_phuc_ngay(v: &mut V) -> Kq<()> {
    let V::Chu(s) = v else { return Ok(()) };
    if s.chars().count() != 10 {
        return Ok(());
    }
    if s.contains(['W', 'w']) {
        return kc("ngày dạng tuần ISO");
    }
    let b = s.as_bytes();
    let so = |r: std::ops::Range<usize>| -> Option<i64> {
        let x = b.get(r)?;
        x.iter()
            .all(u8::is_ascii_digit)
            .then(|| std::str::from_utf8(x).ok()?.parse().ok())?
    };
    if b.get(4) != Some(&b'-') || b.get(7) != Some(&b'-') {
        return Ok(());
    }
    if let (Some(y), Some(m), Some(d)) = (so(0..4), so(5..7), so(8..10))
        && let Some(n) = so_sach::ra_soat::ngay(y, m, d)
        && y >= 1
    {
        *v = n;
    }
    Ok(())
}

/// Chuỗi của một khóa mục manifest (thiếu → mặc định); kiểu khác chuỗi → nhường
fn chu_muc(e: &JTu, k: &str) -> Kq<String> {
    match e.lay(k) {
        None => Ok(String::new()),
        Some(J::Chu(s)) => Ok(s.clone()),
        Some(_) => kc("mục manifest có giá trị không phải chữ"),
    }
}

/// `_dong_tu_json(hs)`: dòng của một JSON hồ sơ (`_id` thiếu → `<Mã>#n`, ô D / J dạng ISO → ngày); khóa không vào bảng bỏ đi.
pub(crate) fn dong_tu_json(j: &J) -> Kq<Vec<Tu>> {
    let (Some(J::Chu(ma)), Some(J::Ds(ds))) = (j.lay("ma_ho_so"), j.lay("rows")) else {
        return kc("JSON hồ sơ thiếu ma_ho_so / rows hay kiểu lạ");
    };
    let mut rows = Vec::new();
    for (n, r) in ds.iter().enumerate() {
        let V::Tu(mut t) = v_tu_j(r)? else {
            return kc("dòng không phải dict");
        };
        t.0.retain(|(k, _)| so_sach::ra_soat::COT.iter().any(|(c, _)| *c == k) || KHOA_B4.contains(&k.as_ref()));
        if t.lay("_id").is_none() {
            t.0.push((Cow::Borrowed("_id"), V::Chu(format!("{ma}#{}", n + 1))));
        }
        for (k, v) in &mut t.0 {
            if k == "D" || k == "J" {
                khoi_phuc_ngay(v)?;
            }
        }
        rows.push(t);
    }
    Ok(rows)
}

fn doc_phien(dot: &Path) -> Kq<Phien> {
    let mut hs = Vec::new();
    let mut ma_hs = Vec::new();
    let mut rows = Vec::new();
    for p in tim_json_ho_so(dot) {
        let j = doc_json_chet(&p)?;
        let Some(J::Chu(ma)) = j.lay("ma_ho_so") else {
            return kc("JSON hồ sơ thiếu ma_ho_so / rows hay kiểu lạ");
        };
        rows.extend(dong_tu_json(&j)?);
        ma_hs.push(ma.clone());
        hs.push(j);
    }
    let mf = doc_json_chet(&dot.join("manifest.json"))?;
    let Some(J::Ds(files)) = mf.lay("files") else {
        return kc("manifest thiếu files");
    };
    let mut muc = Vec::new();
    for e in files {
        let Some(e) = e.tu() else {
            return kc("mục manifest không phải dict");
        };
        if e.lay("ten_file").is_none() || e.lay("duong_dan").is_none() {
            return kc("mục manifest thiếu ten_file / duong_dan");
        }
        chu_muc(e, "duong_dan")?;
        let canh_bao = match e.lay("canh_bao") {
            None => Vec::new(),
            Some(J::Ds(d)) => d
                .iter()
                .map(|x| x.chu().map(str::to_string))
                .collect::<Option<_>>()
                .map_or_else(|| kc("canh_bao không phải chữ"), Ok)?,
            Some(_) => return kc("canh_bao không phải danh sách"),
        };
        muc.push(Muc {
            ten_file: chu_muc(e, "ten_file")?,
            ma_ho_so: chu_muc(e, "ma_ho_so")?,
            loai: chu_muc(e, "loai")?,
            trang_thai: chu_muc(e, "trang_thai")?,
            ly_do: chu_muc(e, "ly_do")?,
            canh_bao,
        });
    }
    let mut nhom: Vec<Nhom> = Vec::new();
    for e in muc.iter().filter(|e| e.trang_thai == "ok" && (e.loai == "GCN" || e.loai == "GT")) {
        let i = match nhom.iter().position(|g| g.ma == e.ma_ho_so) {
            Some(i) => i,
            None => {
                nhom.push(Nhom {
                    ma: e.ma_ho_so.clone(),
                    gcn: Vec::new(),
                    gt: Vec::new(),
                });
                nhom.len() - 1
            }
        };
        if let Some(g) = nhom.get_mut(i) {
            if e.loai == "GCN" { &mut g.gcn } else { &mut g.gt }.push(e.ten_file.clone());
        }
    }
    let tk = dot.join("tong_ket.json");
    let co_tk = tk.exists();
    // json.loads(read_text): lỗi đọc / JSON hỏng → {} (except OSError, ValueError). Surrogate lẻ: Python đọc được (rồi chết khi ghi
    // lại); lồng quá sâu: RecursionError không bị bắt → nhường
    let goc = match fs::read(&tk) {
        Ok(b) if co_tk => match json::doc_byte(&b) {
            Ok(j) => Some(j),
            Err(json::Hong(l @ ("surrogate lẻ" | "lồng quá sâu"))) => return kc(&format!("tong_ket.json: {l}")),
            Err(_) => None,
        },
        _ => None,
    };
    let ho_so_loi = match goc.as_ref().map(|j| (j, j.lay("ho_so_loi"))) {
        None => Vec::new(),
        Some((J::Tu(_), x)) if !x.is_some_and(J::co) => Vec::new(),
        Some((J::Tu(_), Some(J::Tu(t)))) => {
            t.0.iter()
                .map(|(k, v)| v.chu().map(|s| (k.clone(), s.to_string())))
                .collect::<Option<_>>()
                .map_or_else(|| kc("ho_so_loi có lỗi không phải chữ"), Ok)?
        }
        Some(_) => return kc("tong_ket.json / ho_so_loi kiểu lạ"),
    };
    Ok(Phien {
        hs,
        ma_hs,
        rows,
        muc,
        nhom,
        theo_don_vi: mf.lay("don_vi").is_some_and(J::co),
        don_vi: mf.lay("don_vi").and_then(J::chu).map(str::to_string),
        co_tk,
        ho_so_loi,
    })
}

/// Phần địa bàn `build_rows` hỏi khi dựng dòng chờ: mã xã (`config.doc_ma_xa`), bảng quy đổi tờ, thôn / tổ của phiên.
pub(crate) struct DiaBanCho {
    pub ma_xa: String,
    pub bang: Option<Bang>,
    pub don_vi: Option<String>,
}

/// `_dong_ho_so_loi`: một dòng "Chưa OCR xong" cho hồ sơ ném lỗi khi OCR (không có JSON).
pub(crate) fn dong_ho_so_loi(g: &Nhom, loi_hs: &str, theo_don_vi: bool, dia: &DiaBanCho) -> Kq<Vec<Tu>> {
    let ds = |x: &[String]| V::Ds(x.iter().map(|s| V::Chu(s.clone())).collect());
    let files = V::Tu(Tu(vec![
        (Cow::Borrowed("GCN"), ds(&g.gcn)),
        (Cow::Borrowed("GT"), ds(&g.gt)),
        (Cow::Borrowed("_gt_pages"), V::So(0)),
    ]));
    let khong = |_: &str| Err(loi::Loi::KhongChac("địa chỉ"));
    // địa bàn chưa khai mã xã: bản Python tra bảng địa chỉ 2 cấp theo địa chỉ → nhường
    let ma_xa = |_: &str| {
        if dia.ma_xa.is_empty() {
            Err(loi::Loi::KhongChac("tra mã xã theo bảng địa chỉ 2 cấp"))
        } else {
            Ok(dia.ma_xa.clone())
        }
    };
    let db = DiaBan {
        ma_xa: &ma_xa,
        hai_cap: &khong,
        bang: dia.bang.as_ref(),
        don_vi: dia.don_vi.as_deref(),
    };
    let (rows, _) = match build_rows(&g.ma, &[], &[], None, &files, &db) {
        Ok(x) => x,
        Err(loi::Loi::KhongChac(l)) => return kc(l),
        Err(loi::Loi::GiaTri(_)) => return kc("dựng dòng chờ"),
    };
    let cach = if theo_don_vi {
        let c = if loi_hs == POOL_VO {
            "giảm \"Hồ sơ xử lý song song\" (--workers) rồi bấm OCR mới lần nữa".to_string()
        } else if loi_hs == DUNG_SOM {
            format!("{CACH_DUNG_SOM} rồi bấm OCR mới lần nữa")
        } else {
            "sửa / xin lại file PDF (thay trong thư mục hồ sơ của đơn vị) rồi bấm OCR mới lần nữa".to_string()
        };
        c + " — hồ sơ chưa có kết quả được OCR lại, dòng này tự đặt Loại bỏ"
    } else if loi_hs == POOL_VO {
        "giảm \"Hồ sơ xử lý song song\" (--workers) rồi chạy lại hồ sơ này với mã phiên mới".to_string()
    } else if loi_hs == DUNG_SOM {
        format!("{CACH_DUNG_SOM} rồi chạy lại hồ sơ này với mã phiên mới")
    } else {
        "sửa / xin lại file PDF rồi chạy lại hồ sơ này với mã phiên mới".to_string()
    };
    let ngan: String = loi_hs.chars().take(160).collect();
    let mut ra = Vec::new();
    for r in rows.into_iter().take(1) {
        let V::Tu(mut t) = r else {
            return kc("dòng chờ không phải dict");
        };
        let id = if theo_don_vi {
            so_sach::ra_soat::id_cho_loi(&g.ma)
        } else {
            format!("{}#1", g.ma)
        };
        t.dat("_id", id);
        t.dat("_phan_loai", "Chưa OCR xong");
        t.dat("_so_trang", "0 / 0");
        t.dat(
            "_issues",
            V::Ds(vec![V::Chu(format!("CHƯA OCR XONG: lỗi khi xử lý hồ sơ ({ngan}); {cach}"))]),
        );
        t.0.retain(|(k, _)| so_sach::ra_soat::COT.iter().any(|(c, _)| *c == k) || KHOA_B4.contains(&k.as_ref()));
        ra.push(t);
    }
    Ok(ra)
}

/// `trang_chua_xong`: số trang status không phải 'ok' / 'chan'
fn trang_chua_xong(hs: &J) -> Kq<i64> {
    let mut n = 0;
    for d in ds_hoac_rong(hs.lay("documents"))? {
        let Some(d) = d.tu() else {
            return kc("documents có mục không phải dict");
        };
        for p in ds_hoac_rong(d.lay("pages"))? {
            let Some(p) = p.tu() else {
                return kc("pages có mục không phải dict");
            };
            n += i64::from(!matches!(p.lay("status").and_then(J::chu), Some("ok" | "chan")));
        }
    }
    Ok(n)
}

/// `x or []` với x phải là danh sách khi có giá trị
fn ds_hoac_rong(x: Option<&J>) -> Kq<&[J]> {
    match x {
        Some(J::Ds(d)) => Ok(d),
        Some(x) if x.co() => kc("cần danh sách"),
        _ => Ok(&[]),
    }
}

/// Chuỗi của một khóa trang (`pg.get(k) or ''`); kiểu khác chuỗi → nhường
fn chu_trang<'a>(p: &'a JTu, k: &str) -> Kq<&'a str> {
    match p.lay(k) {
        Some(J::Chu(s)) => Ok(s),
        Some(x) if x.co() => kc("trang có giá trị không phải chữ"),
        _ => Ok(""),
    }
}

/// `dem_trang_json`
fn dem_trang_json(hs_list: &[J]) -> Kq<Vec<(&'static str, i64)>> {
    let mut st: Vec<(&'static str, i64)> = TRANG_KEYS.iter().map(|k| (*k, 0)).collect();
    let mut cong = |k: &str| {
        if let Some(x) = st.iter_mut().find(|x| x.0 == k) {
            x.1 += 1;
        }
    };
    for hs in hs_list {
        // hs.get('documents', []): None hay kiểu khác danh sách → bản Python chết
        let docs = match hs.lay("documents") {
            None => &[][..],
            Some(J::Ds(d)) => d,
            Some(_) => return kc("documents không phải danh sách"),
        };
        for doc in docs {
            let Some(doc) = doc.tu() else {
                return kc("documents có mục không phải dict");
            };
            let pages = match doc.lay("pages") {
                None => &[][..],
                Some(J::Ds(d)) => d,
                Some(_) => return kc("pages không phải danh sách"),
            };
            for pg in pages {
                let Some(pg) = pg.tu() else {
                    return kc("pages có mục không phải dict");
                };
                let status = pg.lay("status");
                let la = |s: &str| status.and_then(J::chu) == Some(s);
                let (engine, err) = (chu_trang(pg, "engine")?, chu_trang(pg, "error")?);
                cong(if la("ok") {
                    "trang_ok"
                } else if la("thieu_engine") {
                    "trang_thieu_engine"
                } else if la("chan") {
                    "trang_chan"
                } else {
                    "trang_loi"
                });
                if la("ok") && engine != "text-layer" && engine != "qr" {
                    cong(if engine.starts_with("tesseract") {
                        "trang_tesseract"
                    } else {
                        "trang_llm"
                    });
                }
                if engine == "text-layer" {
                    cong("trang_text_layer");
                }
                if llm_ocr::is_quota_error(err) {
                    cong("trang_het_han_muc");
                }
                if la("loi") {
                    cong("trang_chua_ocr");
                }
            }
        }
    }
    Ok(st)
}

/// `str(r.get('_phan_loai') or '').startswith('Đủ')`; kiểu khác chuỗi → nhường
pub(crate) fn du(r: &Tu) -> Kq<bool> {
    match r.lay("_phan_loai") {
        Some(V::Chu(s)) => Ok(s.starts_with("Đủ")),
        Some(x) if x.co() => kc("_phan_loai không phải chữ"),
        _ => Ok(false),
    }
}

/// `tong_ket(dot, entries, groups, rows, stats, ghi_chu=…)` của bản dựng lại (không môi trường, không giờ OCR, không hồ sơ lỗi)
fn tong_ket(ten_dot: &str, dia_ban: &str, lam: &Phien, rows: &[Tu], stats: &[(&'static str, i64)]) -> Kq<JTu> {
    let tt = |x: &str| i64::try_from(lam.muc.iter().filter(|e| e.trang_thai == x).count()).unwrap_or(0);
    let dem = |f: &dyn Fn(&Nhom) -> bool| J::Nguyen(i64::try_from(lam.nhom.iter().filter(|g| f(g)).count()).unwrap_or(0));
    let so = |n: usize| J::Nguyen(i64::try_from(n).unwrap_or(0));
    let mut du_cdij = 0;
    for r in rows {
        du_cdij += usize::from(du(r)?);
    }
    let co_van_de = rows.iter().filter(|r| r.lay("_issues").is_some_and(V::co)).count();
    let mut d = JTu::default();
    d.dat("batch_id", ten_dot);
    d.dat("dot", ten_dot);
    d.dat("dia_ban", dia_ban);
    d.dat("thoi_gian", Local::now().format("%Y-%m-%dT%H:%M:%S").to_string());
    d.dat("moi_truong", JTu::default());
    d.dat("pdf_hop_le", J::Nguyen(tt("ok")));
    d.dat("pdf_bo_qua", J::Nguyen(tt("bo_qua")));
    d.dat("pdf_loi", J::Nguyen(tt("loi")));
    d.dat("ho_so", so(lam.nhom.len()));
    for (k, v) in stats {
        d.dat(k, J::Nguyen(*v));
    }
    d.dat("ho_so_du_gcn_gt", dem(&|g| !g.gcn.is_empty() && !g.gt.is_empty()));
    d.dat("ho_so_chi_gcn", dem(&|g| !g.gcn.is_empty() && g.gt.is_empty()));
    d.dat("ho_so_chi_gt", dem(&|g| !g.gt.is_empty() && g.gcn.is_empty()));
    d.dat("ocr_bat_dau", "");
    d.dat("ocr_ket_thuc", "");
    d.dat("ocr_tong_giay", J::Nguyen(0));
    d.dat("dong_sau_tach", so(rows.len()));
    d.dat("du_CDIJ", so(du_cdij));
    d.dat("can_bo_sung", so(rows.len() - du_cdij));
    d.dat("dong_co_van_de", so(co_van_de));
    d.dat("ghi_chu", "Dựng lại từ JSON hồ sơ (--chi-tao-ra-soat): không có thời gian OCR");
    Ok(d)
}

/// `{mã: số trang}` → JSON
fn j_cx(cx: &[(String, i64)]) -> J {
    J::Tu(JTu(cx.iter().map(|(k, v)| (k.clone(), J::Nguyen(*v))).collect()))
}

/// `(d.get('ho_so_chua_xong') or {}) != cx` theo phép so dict của Python (1 == 1.0 == True)
fn khac_cx(cu: Option<&J>, cx: &[(String, i64)]) -> bool {
    let cu = match cu {
        Some(J::Tu(t)) => t,
        Some(x) if x.co() => return true,
        _ => return !cx.is_empty(),
    };
    let bang = |a: &J, b: i64| match a {
        J::Nguyen(n) => *n == b,
        J::Thuc(x) => *x == b as f64,
        J::Dung(x) => i64::from(*x) == b,
        _ => false,
    };
    cu.0.len() != cx.len() || !cx.iter().all(|(k, v)| cu.lay(k).is_some_and(|a| bang(a, *v)))
}

/// `", ".join(ds[:n]) + ("…" if len(ds) > n else "")`
fn vai(ds: &[&str], n: usize) -> String {
    let mut s = ds.iter().take(n).copied().collect::<Vec<_>>().join(", ");
    if ds.len() > n {
        s.push('…');
    }
    s
}

/// Phần ghi của `rebuild_ra_soat`: bảng rà soát mới, tong_ket.json → (bảng đã ghi, số dòng).
fn ghi_phien(dot: &Path, lam: &Phien, dia: Option<&DiaBanCho>, dia_ban: &str, ra: &mut String) -> Kq<(PathBuf, usize)> {
    let mut rows = lam.rows.clone();
    for (ma, loi_hs) in &lam.ho_so_loi {
        if let Some(g) = lam.nhom.iter().find(|g| &g.ma == ma)
            && !lam.ma_hs.contains(ma)
        {
            let Some(dia) = dia else {
                return kc("thiếu địa bàn của dòng chờ");
            };
            rows.extend(dong_ho_so_loi(g, loi_hs, lam.theo_don_vi, dia)?);
        }
    }
    // tính trước mọi thứ có thể nhường, rồi mới ghi
    let cx = if lam.theo_don_vi {
        let mut cx: Vec<(String, i64)> = Vec::new();
        for (hs, ma) in lam.hs.iter().zip(&lam.ma_hs) {
            let n = trang_chua_xong(hs)?;
            match cx.iter_mut().find(|x| &x.0 == ma) {
                Some(x) if n != 0 => x.1 = n,
                Some(_) => {}
                None if n != 0 => cx.push((ma.clone(), n)),
                None => {}
            }
        }
        Some(cx)
    } else {
        None
    };
    let tk = dot.join("tong_ket.json");
    let thieu: Vec<&str> = lam
        .nhom
        .iter()
        .filter(|g| !lam.ma_hs.contains(&g.ma))
        .map(|g| g.ma.as_str())
        .collect();
    let tk_moi = if !lam.co_tk && thieu.is_empty() {
        let mut d = tong_ket(&tep::ten(dot), dia_ban, lam, &rows, &dem_trang_json(&lam.hs)?)?;
        if let Some(cx) = cx.as_ref().filter(|c| !c.is_empty()) {
            d.dat("ho_so_chua_xong", j_cx(cx));
        }
        Some(d)
    } else {
        None
    };
    let bo_qua: Vec<Tu> = lam
        .muc
        .iter()
        .filter(|e| e.trang_thai != "ok" || !e.canh_bao.is_empty())
        .map(|e| {
            Tu(vec![
                (Cow::Borrowed("ma_ho_so"), V::Chu(e.ma_ho_so.clone())),
                (Cow::Borrowed("ten_file"), V::Chu(e.ten_file.clone())),
                (Cow::Borrowed("trang_thai"), V::Chu(e.trang_thai.clone())),
                (Cow::Borrowed("ly_do"), V::Chu(e.ly_do.clone())),
                (Cow::Borrowed("canh_bao"), V::Chu(e.canh_bao.join(" | "))),
            ])
        })
        .collect();
    let dem = |n: usize| V::So(i64::try_from(n).unwrap_or(0));
    let ho_so: Vec<(V, V, V)> = lam
        .nhom
        .iter()
        .map(|g| (V::Chu(g.ma.clone()), dem(g.gcn.len()), dem(g.gt.len())))
        .collect();
    let mut target = bang_ra_soat(dot);
    if target.exists() {
        target = dot.join(format!("ra_soat_moi_{}.xlsx", Local::now().format("%Y%m%d_%H%M%S")));
    }
    so_sach::ra_soat::tao(&target, None, &rows, &bo_qua, &ho_so).map_err(|e| match e {
        so_sach::Loi::Py(e) => Ngung::Loi(e),
        so_sach::Loi::KhongChac(l) => Ngung::Nhuong(l),
    })?;
    if !lam.co_tk {
        if !thieu.is_empty() {
            ra.push_str(&format!(
                "   ⚠ Chưa có tong_ket.json và còn {} hồ sơ chưa OCR ({}) → không dựng tổng kết: phiên vẫn \"dở dang\", chạy lại Bước 4 (Ép chạy lại) để OCR nốt\n",
                thieu.len(),
                vai(&thieu, 5)
            ));
        } else if let Some(d) = tk_moi {
            tep::ghi_json(&tk, &J::Tu(d), 1)?;
            ra.push_str(&format!(
                "   ⚠ Chưa có tong_ket.json (OCR ngắt trước khi ghi) → đã dựng lại từ JSON của {} hồ sơ: {}\n",
                lam.nhom.len(),
                tep::chu(&tk)
            ));
        }
    } else if let Some(cx) = cx
        && let Some(J::Tu(mut d)) = doc_json_im(&tk)
        && khac_cx(d.lay("ho_so_chua_xong"), &cx)
    {
        d.bo("ho_so_chua_xong");
        if !cx.is_empty() {
            d.dat("ho_so_chua_xong", j_cx(&cx));
        }
        tep::ghi_json(&tk, &J::Tu(d), 1)?;
        let ma: Vec<&str> = cx.iter().map(|x| x.0.as_str()).collect();
        let them = if cx.is_empty() {
            String::new()
        } else {
            format!(" ({}) — OCR mới lần sau OCR lại chúng", vai(&ma, 10))
        };
        ra.push_str(&format!(
            "   Hồ sơ chưa OCR xong (còn trang chưa OCR được) tính lại từ JSON: {}{them}\n",
            cx.len()
        ));
    }
    Ok((target, rows.len()))
}

#[cfg(test)]
mod test {
    use super::*;

    fn doc(s: &str) -> GiaTri {
        lenh()
            .doc(&s.split('|').filter(|x| !x.is_empty()).map(str::to_string).collect::<Vec<_>>())
            .unwrap()
    }

    #[test]
    fn cau_parser_error() {
        assert_eq!(kiem_tham_so(&doc("")), "cần --dot <mã phiên> hoặc --don-vi <tên đơn vị>");
        let rong = lenh().doc(&["--dot".to_string(), String::new()]).unwrap();
        assert_eq!(kiem_tham_so(&rong), "cần --dot <mã phiên> hoặc --don-vi <tên đơn vị>");
        assert!(kiem_tham_so(&doc("--loai|ddk|--dot|x")).starts_with("--loai ddk cần --don-vi"));
        assert!(kiem_tham_so(&doc("--don-vi|An|--ocr-lai|a|--ghi-de")).starts_with("--ocr-lai chỉ đi với"));
        assert!(kiem_tham_so(&doc("--dot|x|--ocr-lai|a")).starts_with("--ocr-lai chỉ đi với"));
        // --don-vi sai: SystemExit của chay đi trước parser.error
        assert_eq!(kiem_tham_so(&doc("--don-vi|a/b|--ocr-lai|a|--ghi-de")), "");
        assert_eq!(kiem_tham_so(&doc("--dot|x|--chi-tao-ra-soat")), "");
        assert_eq!(kiem_tham_so(&doc("--phien|x")), "");
    }

    #[test]
    fn ngay_nhu_fromisoformat() {
        let mut v = V::from("2020-02-29");
        khoi_phuc_ngay(&mut v).unwrap();
        assert!(matches!(v, V::Ngay(_)));
        for s in ["2020-02-30", "31/12/2010", "2020-1-011", "0000-01-01", "", "1980", "２０２０-01-01"] {
            let mut v = V::from(s);
            khoi_phuc_ngay(&mut v).unwrap();
            assert!(matches!(v, V::Chu(_)), "{s}");
        }
        assert!(khoi_phuc_ngay(&mut V::from("2020-W01-1")).is_err());
    }

    #[test]
    fn so_dict_kieu_python() {
        let cx = vec![("A".to_string(), 2)];
        let j = |s: &str| json::doc(s).unwrap();
        assert!(!khac_cx(Some(&j(r#"{"A": 2}"#)), &cx));
        assert!(!khac_cx(Some(&j(r#"{"A": 2.0}"#)), &cx));
        assert!(khac_cx(Some(&j(r#"{"A": "2"}"#)), &cx));
        assert!(khac_cx(Some(&j(r#"{"A": 2, "B": 1}"#)), &cx));
        assert!(khac_cx(None, &cx));
        assert!(!khac_cx(None, &[]));
        assert!(!khac_cx(Some(&j("[]")), &[]));
        assert!(khac_cx(Some(&j("[1]")), &[]));
        assert!(!khac_cx(Some(&j(r#"{"A": true}"#)), &[("A".to_string(), 1)]));
    }

    #[test]
    fn vai_vi_du() {
        assert_eq!(vai(&["a", "b", "c"], 2), "a, b…");
        assert_eq!(vai(&["a", "b"], 2), "a, b");
    }
}
