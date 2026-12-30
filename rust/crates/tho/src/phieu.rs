//! Việc `doc_phieu` (docs/ke-hoach-rust.md GĐ5 *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*, GĐ F — 02/12/2026): đọc Tờ / Thửa trên ảnh /
//! PDF Phiếu kê thửa đã ghi tay, bản Rust của `core/phieu_ke_thua.doc_phieu` (bản Python của tuyến `…/nhap-don/phieu-ke-thua/doc` vẫn
//! đọc ngay trên máy chủ; bản Rust của tuyến xếp việc này cho máy thợ).
//!
//! Mỗi trang: RapidOCR (`ocr::MayDoc::khung_dong`, như `toa_do.row_frames`) đọc cả trang, tìm cột theo tiêu đề "Tờ" / "Thửa", dòng theo
//! số STT in sẵn ([`doc_khung`]); dòng có ô không chắc mới hỏi model OCR (crate `llm_ocr`, cấu hình 9router của chính máy thợ, loại ảnh
//! `phieu_ke_thua` của BM-10) bằng ảnh cắt hai ô Tờ + Thửa ([`PROMPT_DONG`]); trang nhiều dòng không chắc / không thấy bảng thì gửi cả
//! trang một lần ([`PROMPT`]). Không có khóa / model không trả lời → giữ kết quả RapidOCR, ô không chắc vẫn đánh dấu (`nghi`).
//!
//! Tệp tải về (`GET /tho/tep/{sha256}` — máy chủ giữ ở `<kho>/.viec_tam/`) chỉ nằm trong thư mục tạm `gtdd_anh_tho_*` của lượt làm và
//! bộ nhớ, xóa trước khi báo kết quả; PDF dựng trang trong tiến trình con ([`LENH_AN`] — pdfium sập / treo chỉ mất tiến trình con). Kết
//! quả báo bằng tuyến chỉ-Rust `POST /tho/viec/{id}/doc-phieu-xong` {lan_nhan, ket_qua: {dong, nguon, canh_bao, so_trang}} hay {lan_nhan,
//! loi: {ma, cau, trang_thai}} (lỗi của tệp — cùng câu / mã như bản Python; trang hiện câu cho người nhập).
//!
//! Khác bản Python: JPEG giải mã cả ảnh (Pillow giải mã thu nhỏ — `draft`) nên có trần điểm ảnh riêng; WebP không đọc (cửa máy chủ để
//! bản Python đọc tệp WebP); điểm ảnh giải mã / thu nhỏ lệch vài mức so với Pillow — RapidOCR / model đọc như nhau trên phiếu thật.

use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::Path;
use std::sync::{Arc, LazyLock};

use ::anh::M8;
use ::anh::pil::{self, Loc};
use cau_hinh::json::{J, Tu};
use regex::Regex;
use reqwest::Method;
use sha2::{Digest, Sha256};
use unicode_normalization::UnicodeNormalization;
use unicode_normalization::char::canonical_combining_class;

use crate::giu_viec::GiuViec;
use crate::kho_dem::TamThoi;
use crate::may_chu::{Kq, Loi, MayChu, Viec};
use crate::viec::MoiTruong;

/// Loại việc của module này — máy thợ Rust nhận mặc định (khác `anh_trang` chỉ nhận khi khai `--loai`).
pub const LAM_PHIEU: &[&str] = &["doc_phieu"];

/// = phieu_ke_thua.RONG_MM (bề rộng cột đã in: STT, Tờ, Thửa, Diện tích, Xứ đồng)
const RONG_MM: [f64; 5] = [14.0, 30.0, 30.0, 34.0, 72.0];
/// = phieu_ke_thua.TEP_TOI_DA
pub const TEP_TOI_DA: usize = 25 * 1024 * 1024;
/// = phieu_ke_thua.SO_ANH_TOI_DA
pub const SO_ANH_TOI_DA: usize = 10;
/// = phieu_ke_thua.CANH_PDF
const CANH_PDF: f64 = 2.0;
/// = phieu_ke_thua.CANH_TOI_DA
const CANH_TOI_DA: usize = 2500;
/// = phieu_ke_thua.DIEM_ANH_TOI_DA (PNG); JPEG bản Python giải mã thu nhỏ — bản Rust giải mã cả ảnh nên có trần riêng
const DIEM_ANH_TOI_DA: u64 = 60_000_000;
const DIEM_JPEG_TOI_DA: u64 = 200_000_000;
/// = phieu_ke_thua.DIEM_CHAC
const DIEM_CHAC: f64 = 0.9;
/// = phieu_ke_thua.SO_DONG_CAT_TOI_DA
const SO_DONG_CAT_TOI_DA: usize = 4;
/// = phieu_ke_thua.LAN_LLM_TOI_DA
const LAN_LLM_TOI_DA: usize = 12;

/// = phieu_ke_thua.CAU_NHIEU_TRANG
pub const CAU_NHIEU_TRANG: &str = "Mỗi lần đọc tối đa 10 trang phiếu — chia thành nhiều lần.";
const CAU_KHONG_ANH: &str = "File không phải ảnh (JPG / PNG) hay PDF — chọn ảnh chụp phiếu.";
const CAU_PDF_HONG: &str = "Không mở được file PDF (hỏng hoặc có mật khẩu) — chụp lại phiếu thành ảnh.";

/// = phieu_ke_thua.PROMPT
pub const PROMPT: &str = concat!(
    "Ảnh là PHIẾU KÊ THỬA ĐẤT: một bảng có các cột STT | Tờ | Thửa | Diện tích (m²) | Xứ đồng. Số STT in sẵn; các ô còn lại do người dân ",
    "viết tay. CHỈ đọc hai cột Tờ (số tờ bản đồ) và Thửa (số thửa) của từng dòng có viết. Trả lời đúng MỘT mảng JSON, không markdown, ",
    "không giải thích; mỗi dòng có viết là một phần tử {\"stt\": số STT in sẵn của dòng, \"to\": \"chữ trong ô Tờ\", \"thua\": \"chữ trong ô ",
    "Thửa\", \"khong_chac\": danh sách ô viết mờ / khó đọc / không chắc, gồm \"to\" và / hoặc \"thua\"}. Chép đúng từng chữ số, TUYỆT ĐỐI không ",
    "đoán, không bịa; ô trống ghi \"\". Bỏ dòng mà cả ô Tờ lẫn ô Thửa đều trống. Không đọc cột Diện tích và Xứ đồng. Không có dòng nào ",
    "thì trả []."
);
/// = phieu_ke_thua.PROMPT_DONG
pub const PROMPT_DONG: &str = concat!(
    "Ảnh là MỘT dòng cắt từ bảng PHIẾU KÊ THỬA ĐẤT, gồm hai ô viết tay: ô bên trái là Tờ (số tờ bản đồ), ô bên phải là Thửa (số ",
    "thửa). Trả lời đúng MỘT đối tượng JSON, không markdown, không giải thích: {\"to\": \"chữ trong ô Tờ\", \"thua\": \"chữ trong ô Thửa\", ",
    "\"khong_chac\": danh sách ô viết mờ / khó đọc / không chắc, gồm \"to\" và / hoặc \"thua\"}. Chép đúng từng chữ số, TUYỆT ĐỐI không đoán, ",
    "không bịa; ô trống ghi \"\"."
);

static SO_HOP_LE: LazyLock<Option<Regex>> = LazyLock::new(|| Regex::new(r"^\d{1,4}[A-Za-z]?$").ok());
static RAO: LazyLock<Option<Regex>> = LazyLock::new(|| Regex::new(r"(?m)^```(?:json)?|```$").ok());
/// = phieu_ke_thua.LA_TO / LA_THUA (fullmatch)
static LA_TO: LazyLock<Option<Regex>> = LazyLock::new(|| Regex::new(r"^(?:so )?t[o0]$").ok());
static LA_THUA: LazyLock<Option<Regex>> = LazyLock::new(|| Regex::new(r"^(?:so )?th\w{0,3}$").ok());

fn khop(re: &LazyLock<Option<Regex>>, s: &str) -> bool {
    re.as_ref().is_some_and(|r| r.is_match(s))
}

/// Một dòng đọc được: {trang, stt, to, thua, nghi} (`nghi` xếp tăng: "thua" trước "to").
#[derive(Clone, Debug, PartialEq)]
pub struct Dong {
    pub trang: usize,
    pub stt: Option<i64>,
    pub to: String,
    pub thua: String,
    pub nghi: Vec<&'static str>,
}

/// = phieu_ke_thua.LoiPhieu: câu tiếng Việt, mã, mã HTTP bản Python trả.
#[derive(Clone, Debug, PartialEq)]
pub struct LoiPhieu {
    pub cau: String,
    pub ma: &'static str,
    pub trang_thai: u16,
}

impl LoiPhieu {
    fn moi(cau: &str, ma: &'static str, trang_thai: u16) -> Self {
        Self {
            cau: cau.to_string(),
            ma,
            trang_thai,
        }
    }

    fn doc(cau: &str) -> Self {
        Self::moi(cau, "khong_doc_duoc", 422)
    }
}

/// Hình bảng RapidOCR tìm được (tọa độ 0–1): mép trái cột Tờ, mép phải cột Thửa, tâm từng dòng theo STT, chiều cao dòng.
#[derive(Clone, Debug, PartialEq)]
pub struct Hinh {
    pub trai: f64,
    pub phai: f64,
    pub y: BTreeMap<i64, f64>,
    pub cao: f64,
}

/// Kết quả đọc: {dong, nguon: 'llm' | 'rapidocr' | 'ca_hai', canh_bao, so_trang}.
#[derive(Clone, Debug, PartialEq)]
pub struct KetQua {
    pub dong: Vec<Dong>,
    pub nguon: &'static str,
    pub canh_bao: Vec<String>,
    pub so_trang: usize,
}

fn so_j(n: usize) -> J {
    J::Nguyen(i64::try_from(n).unwrap_or(i64::MAX))
}

/// Trần của `ket_qua` mà tuyến báo xong của máy chủ nhận (tuyen_ghi/nhap_don_doc_phieu.rs, cùng tên hằng — test_doc_phieu_rust.py so
/// hai bên): vượt thì máy chủ trả 422 và việc bị đọc lại. [`KetQua::kep`] kẹp trước khi gửi.
pub const TRAN_O: usize = 40;
pub const TRAN_STT: i64 = 9999;
pub const TRAN_DONG: usize = 300;
pub const TRAN_CANH_BAO: usize = 5;
pub const TRAN_CAU: usize = 300;
const CAU_CAT_DONG: &str = "Phiếu đọc ra quá nhiều dòng — chỉ giữ 300 dòng đầu; soát lại với phiếu.";

fn cat_chu(s: &str, n: usize) -> String {
    s.chars().take(n).collect()
}

impl KetQua {
    /// Kẹp vào trần máy chủ nhận: ô Tờ / Thửa quá TRAN_O ký tự → cắt và đánh dấu không chắc; STT ngoài 0–TRAN_STT → không có; quá
    /// TRAN_DONG dòng → giữ dòng đầu kèm cảnh báo; cảnh báo ≤ TRAN_CANH_BAO câu, mỗi câu ≤ TRAN_CAU ký tự.
    #[must_use]
    pub fn kep(mut self) -> Self {
        if self.dong.len() > TRAN_DONG {
            self.dong.truncate(TRAN_DONG);
            self.canh_bao.insert(0, CAU_CAT_DONG.to_string());
        }
        for d in &mut self.dong {
            d.stt = d.stt.filter(|s| (0..=TRAN_STT).contains(s));
            d.trang = d.trang.clamp(1, SO_ANH_TOI_DA);
            for (k, o) in [("to", &mut d.to), ("thua", &mut d.thua)] {
                if o.chars().count() > TRAN_O {
                    *o = cat_chu(o, TRAN_O);
                    if !d.nghi.contains(&k) {
                        d.nghi.push(k);
                    }
                }
            }
            d.nghi.sort_unstable();
            d.nghi.dedup();
        }
        self.canh_bao.truncate(TRAN_CANH_BAO);
        for c in &mut self.canh_bao {
            *c = cat_chu(c, TRAN_CAU);
        }
        self.so_trang = self.so_trang.clamp(1, SO_ANH_TOI_DA);
        self
    }

    pub fn json(&self) -> J {
        let dong = self
            .dong
            .iter()
            .map(|d| {
                let mut t = Tu::default();
                t.dat("trang", so_j(d.trang));
                t.dat("stt", d.stt.map_or(J::Rong, J::Nguyen));
                t.dat("to", J::Chu(d.to.clone()));
                t.dat("thua", J::Chu(d.thua.clone()));
                t.dat("nghi", J::Ds(d.nghi.iter().map(|x| J::Chu((*x).to_string())).collect()));
                J::Tu(t)
            })
            .collect();
        let mut t = Tu::default();
        t.dat("dong", J::Ds(dong));
        t.dat("nguon", J::Chu(self.nguon.to_string()));
        t.dat("canh_bao", J::Ds(self.canh_bao.iter().map(|c| J::Chu(c.clone())).collect()));
        t.dat("so_trang", so_j(self.so_trang));
        J::Tu(t)
    }
}

// ------------------------------------------------------------------------------------------------------------ chữ một ô
fn tho(s: &str) -> String {
    s.chars().filter(|c| !c.is_whitespace()).collect()
}

/// `_tho`: giá trị model trả → chữ bỏ khoảng trắng; số thực tròn → số nguyên. None = kiểu không nhận (danh sách, dict).
fn tho_j(v: Option<&J>) -> Option<String> {
    let s = match v {
        None | Some(J::Rong) => String::new(),
        Some(J::Chu(s) | J::Lon(s)) => s.clone(),
        Some(J::Nguyen(n)) => n.to_string(),
        Some(J::Dung(b)) => (if *b { "True" } else { "False" }).to_string(), // bool là int của Python: str(True)
        Some(J::Thuc(f)) if f.is_finite() && f.fract() == 0.0 => {
            if *f == 0.0 {
                "0".to_string()
            } else {
                format!("{f:.0}")
            }
        }
        Some(J::Thuc(f)) => f.to_string(),
        Some(J::Ds(_) | J::Tu(_)) => return None,
    };
    Some(tho(&s))
}

/// `_gon_so`: bỏ dấu chấm / phẩy thừa ở hai đầu.
fn gon_so(tho: &str) -> String {
    tho.trim_matches(|c| ".,;:-_|".contains(c)).to_string()
}

/// `_dong(trang, stt, to, thua, nghi)` trên chữ đã `_tho`.
fn dong(trang: usize, stt: Option<i64>, to_tho: &str, thua_tho: &str, nghi: &[&str]) -> Dong {
    let (to, thua) = (gon_so(to_tho), gon_so(thua_tho));
    let mut ng: BTreeSet<&'static str> = BTreeSet::new();
    for k in nghi {
        match *k {
            "to" => ng.insert("to"),
            "thua" => ng.insert("thua"),
            _ => false,
        };
    }
    for (k, tho, v) in [("to", to_tho, &to), ("thua", thua_tho, &thua)] {
        // không phải số hợp lệ; hay dấu bị bỏ ngoài chấm / phẩy cuối ("-5", "|12", "12;") — chữ còn lại có thể không đúng ý người viết
        if !khop(&SO_HOP_LE, v) || tho.trim_end_matches(['.', ',']) != v {
            ng.insert(k);
        }
    }
    Dong {
        trang,
        stt,
        to,
        thua,
        nghi: ng.into_iter().collect(),
    }
}

/// `x.get('khong_chac') or []`, chỉ khi là danh sách: các chữ 'to' / 'thua' trong đó.
fn khong_chac(x: &J) -> Vec<&'static str> {
    match x.lay("khong_chac") {
        Some(J::Ds(d)) => d
            .iter()
            .filter_map(|v| match v.chu() {
                Some("to") => Some("to"),
                Some("thua") => Some("thua"),
                _ => None,
            })
            .collect(),
        _ => Vec::new(),
    }
}

/// Bỏ rào ```json … ``` rồi cắt từ ký tự mở `mo` đầu tới ký tự đóng `dong` cuối.
fn cat_json(chu: &str, mo: char, dong: char) -> Option<J> {
    let s = RAO
        .as_ref()
        .map_or_else(|| chu.trim().to_string(), |r| r.replace_all(chu.trim(), "").into_owned());
    let s = s.trim();
    let (a, b) = (s.find(mo)?, s.rfind(dong)?);
    if b < a {
        return None;
    }
    cau_hinh::json::doc(s.get(a..=b)?).ok()
}

/// `doc_json`: trả lời của model (PROMPT) → các dòng; không phải mảng JSON đúng dạng → None.
pub fn doc_json(chu: &str, trang: usize) -> Option<Vec<Dong>> {
    let J::Ds(ds) = cat_json(chu, '[', ']')? else { return None };
    if !ds.iter().all(|x| matches!(x, J::Tu(_))) {
        return None;
    }
    let mut out = Vec::new();
    for x in &ds {
        let (to, thua) = (tho_j(x.lay("to"))?, tho_j(x.lay("thua"))?);
        if gon_so(&to).is_empty() && gon_so(&thua).is_empty() {
            continue;
        }
        let stt = match x.lay("stt") {
            Some(J::Nguyen(n)) => Some(*n),
            Some(J::Dung(b)) => Some(i64::from(*b)),
            Some(J::Chu(s)) if !s.trim().is_empty() && s.trim().bytes().all(|c| c.is_ascii_digit()) => s.trim().parse().ok(),
            _ => None,
        };
        out.push(dong(trang, stt, &to, &thua, &khong_chac(x)));
    }
    Some(out)
}

/// `doc_json_dong`: trả lời của model cho một dòng cắt (PROMPT_DONG) → dòng, hoặc None (sai dạng / cả hai ô trống).
pub fn doc_json_dong(chu: &str, trang: usize, stt: i64) -> Option<Dong> {
    let x = cat_json(chu, '{', '}')?;
    if !matches!(x, J::Tu(_)) {
        return None;
    }
    let (to, thua) = (tho_j(x.lay("to"))?, tho_j(x.lay("thua"))?);
    if gon_so(&to).is_empty() && gon_so(&thua).is_empty() {
        return None;
    }
    Some(dong(trang, Some(stt), &to, &thua, &khong_chac(&x)))
}

// ------------------------------------------------------------------------------------------------------------ RapidOCR: khung → dòng
/// `_gon_chu`: bỏ dấu (đ → d), chữ thường, gộp khoảng trắng.
fn gon_chu(s: &str) -> String {
    let s: String = s
        .replace('đ', "d")
        .replace('Đ', "D")
        .nfd()
        .filter(|c| canonical_combining_class(*c) == 0)
        .collect();
    s.to_lowercase().split_whitespace().collect::<Vec<_>>().join(" ")
}

/// Một khung chữ của RapidOCR: (chữ, x0, y0, x1, y1, điểm), tọa độ 0–1.
pub type Khung = ocr::DongKhung;

fn giua(k: &Khung) -> (f64, f64) {
    (f64::midpoint(k.1, k.3), f64::midpoint(k.2, k.4))
}

/// Một ô của bảng: (x tâm, chữ, điểm).
type O<'a> = (f64, &'a str, f64);

/// `doc_khung(khung, trang)` → (các dòng, hình bảng); không thấy bảng → (rỗng, None). Xem `core/phieu_ke_thua.doc_khung`.
pub fn doc_khung(khung: &[Khung], trang: usize) -> (Vec<Dong>, Option<Hinh>) {
    let stt = khung.iter().find(|k| gon_chu(&k.0) == "stt");
    let cung_hang = |k: &Khung| stt.is_none_or(|s| (giua(k).1 - giua(s).1).abs() < (s.4 - s.2).max(0.005));
    let (mut tieu_to, mut tieu_thua): (Option<&Khung>, Option<&Khung>) = (None, None);
    for k in khung {
        let g = gon_chu(&k.0);
        if !cung_hang(k) {
            continue;
        }
        if khop(&LA_TO, &g) && tieu_to.is_none() {
            tieu_to = Some(k);
        } else if khop(&LA_THUA, &g) && tieu_thua.is_none() {
            tieu_thua = Some(k);
        }
    }
    let (mut x_to, mut x_thua) = (tieu_to.map(|k| giua(k).0), tieu_thua.map(|k| giua(k).0));
    if let Some(s) = stt {
        // thiếu một tiêu đề: tâm cột theo mm từ mép trái bảng — STT 7, Tờ 14 + 15, Thửa 14 + 30 + 15
        let (t_stt, t_to, t_thua) = (
            RONG_MM[0] / 2.0,
            RONG_MM[0] + RONG_MM[1] / 2.0,
            RONG_MM[0] + RONG_MM[1] + RONG_MM[2] / 2.0,
        );
        let x_stt = giua(s).0;
        match (x_to, x_thua) {
            (Some(xc), None) => x_thua = Some(x_stt + (xc - x_stt) / (t_to - t_stt) * (t_thua - t_stt)),
            (None, Some(xc)) => x_to = Some(x_stt + (xc - x_stt) / (t_thua - t_stt) * (t_to - t_stt)),
            _ => {}
        }
    }
    let (Some(x_to), Some(x_thua)) = (x_to, x_thua) else {
        return (Vec::new(), None);
    };
    let nua = (x_thua - x_to).abs() / 2.0;
    if nua < 0.01 {
        return (Vec::new(), None);
    }
    let tren = [tieu_to, tieu_thua, stt]
        .into_iter()
        .flatten()
        .map(|k| k.4)
        .fold(f64::NEG_INFINITY, f64::max);
    let (trai_to, giua_cot, phai_thua) = (x_to - nua, f64::midpoint(x_to, x_thua), x_thua + nua);
    let mut moc: Vec<(f64, i64)> = khung
        .iter()
        .filter_map(|k| {
            let t = k.0.trim();
            let (x, y) = giua(k);
            let la_so = !t.is_empty() && t.len() <= 3 && t.bytes().all(|b| b.is_ascii_digit());
            if la_so && y > tren && x < trai_to {
                t.parse().ok().map(|n| (y, n))
            } else {
                None
            }
        })
        .collect();
    moc.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
    if moc.is_empty() {
        return (Vec::new(), None);
    }
    let mut buoc: Vec<f64> = moc.windows(2).map(|w| w[1].0 - w[0].0).collect();
    buoc.sort_by(f64::total_cmp);
    let cao = buoc.get(buoc.len() / 2).copied().unwrap_or(0.04);
    let mut o: BTreeMap<(i64, &str), Vec<O<'_>>> = BTreeMap::new();
    let mut lech: BTreeSet<(i64, &str)> = BTreeSet::new();
    for k in khung {
        let (x, y) = giua(k);
        if y <= tren || !(trai_to <= x && x <= phai_thua) {
            continue;
        }
        // min(moc, key=…): mốc gần nhất, bằng nhau thì mốc trước
        let Some(gan) = moc.iter().fold(None::<&(f64, i64)>, |m, c| match m {
            Some(m) if (m.0 - y).abs() <= (c.0 - y).abs() => Some(m),
            _ => Some(c),
        }) else {
            continue;
        };
        if (gan.0 - y).abs() > cao {
            continue;
        }
        let cot = if x < giua_cot { "to" } else { "thua" };
        if (gan.0 - y).abs() > cao * 0.6 {
            lech.insert((gan.1, cot));
        }
        o.entry((gan.1, cot)).or_default().push((x, k.0.as_str(), k.5));
    }
    let lay = |s: i64, c: &str| {
        let mut v = o.get(&(s, c)).cloned().unwrap_or_default();
        v.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(b.1)).then(a.2.total_cmp(&b.2)));
        v
    };
    let noi = |v: &[O<'_>]| tho(&v.iter().map(|d| d.1).collect::<String>());
    let mut out = Vec::new();
    for &(_, s) in &moc {
        let (a, b) = (lay(s, "to"), lay(s, "thua"));
        if a.is_empty() && b.is_empty() {
            continue;
        }
        let thap: Vec<&str> = [("to", &a), ("thua", &b)]
            .into_iter()
            .filter(|(c, ds)| ds.is_empty() || ds.iter().map(|d| d.2).fold(f64::INFINITY, f64::min) < DIEM_CHAC || lech.contains(&(s, *c)))
            .map(|(c, _)| c)
            .collect();
        out.push(dong(trang, Some(s), &noi(&a), &noi(&b), &thap));
    }
    let y = moc.iter().map(|&(y, s)| (s, y)).collect();
    (
        out,
        Some(Hinh {
            trai: trai_to,
            phai: phai_thua,
            y,
            cao,
        }),
    )
}

/// `_ghep`: dòng RapidOCR chắc giữ; dòng không chắc lấy của model (cùng STT); dòng chỉ model thấy thêm vào; xếp theo STT.
fn ghep(rap: &[Dong], llm: &[Dong]) -> Vec<Dong> {
    let mut theo: BTreeMap<i64, &Dong> = BTreeMap::new();
    for d in llm {
        if let Some(s) = d.stt {
            theo.insert(s, d);
        }
    }
    let co: BTreeSet<Option<i64>> = rap.iter().map(|d| d.stt).collect();
    let mut out: Vec<Dong> = rap
        .iter()
        .map(|d| match (d.nghi.is_empty(), d.stt.and_then(|s| theo.get(&s))) {
            (false, Some(m)) => (*m).clone(),
            _ => d.clone(),
        })
        .collect();
    out.extend(llm.iter().filter(|d| d.stt.is_none() || !co.contains(&d.stt)).cloned());
    out.sort_by_key(|d| (d.stt.is_none(), d.stt.unwrap_or(0)));
    out
}

/// `int(x)` của Python cho tọa độ điểm ảnh (bỏ phần lẻ về phía 0), kẹp vào [0, tran].
#[allow(clippy::cast_possible_truncation, clippy::cast_sign_loss, clippy::cast_precision_loss)]
fn diem(x: f64, them: i64, tran: usize) -> usize {
    ((x.trunc() as i64) + them).clamp(0, tran as i64) as usize
}

/// `_cat_dong`: ảnh cắt một dòng (hai ô Tờ + Thửa, chừa mép); dòng thấp thì phóng 2 ×.
#[allow(clippy::cast_precision_loss)]
fn cat_dong(img: &M8, hinh: &Hinh, stt: i64) -> M8 {
    let (w, h) = (img.w as f64, img.h as f64);
    let y = hinh.y.get(&stt).copied().unwrap_or(0.0);
    let cao = hinh.cao;
    let x0 = diem((hinh.trai - 0.01) * w, 0, img.w);
    let y0 = diem((y - cao * 0.7) * h, 0, img.h);
    let x1 = diem((hinh.phai + 0.01) * w, 1, img.w).max((x0 + 1).min(img.w));
    let y1 = diem((y + cao * 0.7) * h, 1, img.h).max((y0 + 1).min(img.h));
    let (x0, y0) = (x0.min(x1.saturating_sub(1)), y0.min(y1.saturating_sub(1)));
    let (cw, ch) = (x1 - x0, y1 - y0);
    let mut d = Vec::with_capacity(cw * ch * img.c);
    for r in y0..y1 {
        let a = (r * img.w + x0) * img.c;
        d.extend_from_slice(&img.d[a..a + cw * img.c]);
    }
    let anh = M8 { w: cw, h: ch, c: img.c, d };
    if anh.h < 80 {
        pil::resize(&anh, anh.w * 2, anh.h * 2, Loc::Bicubic)
    } else {
        anh
    }
}

// ------------------------------------------------------------------------------------------------------------ đọc cả phiếu
/// Máy đọc của một lượt: RapidOCR và model OCR (test thay bằng bản giả).
pub trait May {
    /// `toa_do.has_rapidocr()`
    fn co_rap(&self) -> bool;
    /// `co_llm()`: có nhà cung cấp model OCR có khóa
    fn co_llm(&self) -> bool;
    /// `toa_do.row_frames(img)`; lỗi → Err
    fn rap(&mut self, img: &M8) -> Result<Vec<Khung>, String>;
    /// `_goi_llm(img, prompt)` → (chữ trả lời, model có trả lời không)
    fn llm(&mut self, img: &M8, prompt: &str) -> (Option<String>, bool);
}

/// Trần của một lượt (test hạ xuống như monkeypatch của bản Python).
#[derive(Clone, Copy, Debug)]
pub struct Tran {
    pub dong_cat: usize,
    pub lan_llm: usize,
}

impl Default for Tran {
    fn default() -> Self {
        Self {
            dong_cat: SO_DONG_CAT_TOI_DA,
            lan_llm: LAN_LLM_TOI_DA,
        }
    }
}

/// Lần gọi model của một lượt: còn dùng được (một lần không trả lời → thôi cả lượt), số lần đã gọi.
struct Hoi {
    con: bool,
    lan: usize,
    tran: usize,
}

impl Hoi {
    fn hoi(&mut self, may: &mut dyn May, img: &M8, prompt: &str) -> Option<String> {
        if !self.con || self.lan >= self.tran {
            return None;
        }
        self.lan += 1;
        let (chu, tra_loi) = may.llm(img, prompt);
        self.con = self.con && tra_loi;
        chu
    }
}

/// Phần sau giải mã của `doc_phieu`: các ảnh trang (RGB, đã thu nhỏ) → kết quả, hoặc LoiPhieu (không cách nào đọc được).
pub fn doc_anh(anh: &[M8], may: &mut dyn May, tran: Tran) -> Result<KetQua, LoiPhieu> {
    let co_rap = may.co_rap();
    let co_llm = may.co_llm();
    if !co_rap && !co_llm {
        return Err(LoiPhieu::doc(
            "Không đọc được phiếu: máy này chưa cài RapidOCR và model OCR chưa cấu hình — gõ tay Tờ / Thửa.",
        ));
    }
    let mut dong_ra: Vec<Dong> = Vec::new();
    let mut nguon: BTreeSet<&'static str> = BTreeSet::new();
    let mut h = Hoi {
        con: co_llm,
        lan: 0,
        tran: tran.lan_llm,
    };
    let mut con_nghi = false; // còn ô / trang cần model mà không nhờ được
    for (i, img) in anh.iter().enumerate() {
        let i = i + 1;
        let (mut kq, mut hinh, mut rap_loi) = (Vec::new(), None, false);
        if co_rap {
            match may.rap(img) {
                Ok(k) => (kq, hinh) = doc_khung(&k, i),
                Err(_) => {
                    if !h.con {
                        return Err(LoiPhieu::doc(
                            "Không đọc được phiếu bằng RapidOCR — thử lại, hoặc gõ tay Tờ / Thửa.",
                        ));
                    }
                    rap_loi = true;
                }
            }
            if !kq.is_empty() {
                nguon.insert("rapidocr");
            }
        }
        let so_nghi = kq.iter().filter(|d| !d.nghi.is_empty()).count();
        if !kq.is_empty() && so_nghi == 0 {
            dong_ra.extend(kq);
            continue;
        }
        if let Some(hn) = hinh.as_ref().filter(|_| !kq.is_empty() && so_nghi <= tran.dong_cat) {
            // từng dòng không chắc: ảnh cắt hai ô Tờ + Thửa
            let mut moi: BTreeMap<i64, Dong> = BTreeMap::new();
            for d in kq.iter().filter(|d| !d.nghi.is_empty()) {
                let s = d.stt.unwrap_or(0);
                match h.hoi(may, &cat_dong(img, hn, s), PROMPT_DONG).and_then(|c| doc_json_dong(&c, i, s)) {
                    None => con_nghi = true,
                    Some(x) => {
                        moi.insert(s, x);
                    }
                }
            }
            if !moi.is_empty() {
                nguon.insert("llm");
            }
            dong_ra.extend(
                kq.iter()
                    .map(|d| d.stt.and_then(|s| moi.get(&s)).cloned().unwrap_or_else(|| d.clone())),
            );
            continue;
        }
        // cả trang một lần: nhiều dòng không chắc, hay RapidOCR không thấy bảng / dòng nào
        let Some(llm) = h.hoi(may, img, PROMPT).and_then(|c| doc_json(&c, i)) else {
            if !co_rap || rap_loi {
                return Err(LoiPhieu::doc(&format!(
                    "Không đọc được phiếu: model OCR không đọc được (không trả lời, chưa cấu hình hoặc trả lời sai dạng) và {} — gõ tay \
                     Tờ / Thửa.",
                    if rap_loi {
                        "RapidOCR lỗi"
                    } else {
                        "máy này chưa cài RapidOCR"
                    }
                )));
            }
            con_nghi = con_nghi || so_nghi > 0;
            dong_ra.extend(kq);
            continue;
        };
        nguon.insert("llm");
        dong_ra.extend(ghep(&kq, &llm));
    }
    let mut canh_bao = Vec::new();
    if con_nghi {
        canh_bao.push(
            "Đọc bằng RapidOCR; các ô không chắc chưa nhờ được model OCR (chưa cấu hình hoặc không trả lời) — soát kỹ các ô tô vàng với \
             phiếu."
                .to_string(),
        );
    }
    if dong_ra.is_empty() {
        canh_bao.push("Không thấy dòng nào có Tờ / Thửa — chụp lại thẳng, rõ, đủ cả bảng (cả dòng tiêu đề cột).".to_string());
    }
    let nguon = match (nguon.contains("llm"), nguon.contains("rapidocr")) {
        (true, true) => "ca_hai",
        (true, false) => "llm",
        _ => "rapidocr",
    };
    Ok(KetQua {
        dong: dong_ra,
        nguon,
        canh_bao,
        so_trang: anh.len(),
    })
}

// ------------------------------------------------------------------------------------------------------------ giải mã tệp
/// `anh_trang` cho ảnh (không phải PDF): JPEG / PNG → ảnh RGB xoay theo EXIF, cạnh dài ≤ CANH_TOI_DA. Dạng khác → 415; PNG quá
/// DIEM_ANH_TOI_DA điểm (JPEG quá DIEM_JPEG_TOI_DA) → 413.
pub fn anh_trang_anh(b: &[u8]) -> Result<M8, LoiPhieu> {
    let la_jpeg = b.starts_with(&[0xFF, 0xD8, 0xFF]);
    if !la_jpeg && !b.starts_with(b"\x89PNG\r\n\x1a\n") {
        return Err(LoiPhieu::moi(CAU_KHONG_ANH, "anh_khong_hop_le", 415));
    }
    match pil::mo_toi_da(b, if la_jpeg { DIEM_JPEG_TOI_DA } else { DIEM_ANH_TOI_DA }) {
        Ok(a) => Ok(pil::thumbnail(&a, CANH_TOI_DA)),
        Err(image::ImageError::Limits(_)) => Err(LoiPhieu::moi(
            "Ảnh quá lớn (quá nhiều điểm ảnh) — chụp lại ảnh JPG, hoặc thu nhỏ ảnh rồi chọn lại.",
            "anh_qua_lon",
            413,
        )),
        Err(_) => Err(LoiPhieu::moi(CAU_KHONG_ANH, "anh_khong_hop_le", 415)),
    }
}

/// Phần trước khi đọc của `doc_phieu`: các tệp (byte, một lần tải lên) → ảnh trang; `mo_pdf` dựng các trang của một PDF.
/// Hàm dựng các trang của một PDF.
pub type MoPdf<'a> = dyn FnMut(&[u8]) -> Result<Vec<M8>, LoiPhieu> + 'a;

pub fn mo_tep(cac_tep: &[Vec<u8>], mo_pdf: &mut MoPdf<'_>) -> Result<Vec<M8>, LoiPhieu> {
    if cac_tep.is_empty() {
        return Err(LoiPhieu::moi("Chưa chọn ảnh phiếu.", "du_lieu_sai", 422));
    }
    if cac_tep.iter().map(Vec::len).sum::<usize>() > TEP_TOI_DA {
        return Err(LoiPhieu::moi("Ảnh quá lớn (tối đa 25 MB mỗi lần đọc).", "anh_qua_lon", 413));
    }
    let mut anh = Vec::new();
    for b in cac_tep {
        if b.starts_with(b"%PDF-") {
            anh.extend(mo_pdf(b)?);
        } else {
            anh.push(anh_trang_anh(b)?);
        }
        if anh.len() > SO_ANH_TOI_DA {
            return Err(LoiPhieu::moi(CAU_NHIEU_TRANG, "qua_nhieu_trang", 422));
        }
    }
    Ok(anh)
}

// ------------------------------------------------------------------------------------------------------------ PDF trong tiến trình con
/// Lệnh ẩn của `banin-tho` / `banin-tho-nen`: `__dung-phieu-pdf <gốc dự án> <PDF> <thư mục ra>` → dựng từng trang thành `<i>.ppm`.
pub const LENH_AN: &str = "__dung-phieu-pdf";
const GIAY_PDF: u64 = 120;
const MA_QUA_TRANG: i32 = 3;
const MA_HONG: i32 = 4;
const MA_KHONG_PDFIUM: i32 = 5;

/// Lệnh ẩn [`LENH_AN`] (tiến trình con) → mã thoát: 0 dựng xong (in số trang), 3 quá SO_ANH_TOI_DA trang, 4 PDF hỏng, 5 không có pdfium.
pub fn lenh_an(argv: &[String]) -> i32 {
    match argv {
        [goc, f, ra] => match pdfium::dung(Path::new(goc), Path::new(f), Path::new(ra)) {
            Ok(n) => {
                println!("{n}");
                0
            }
            Err(m) => m,
        },
        _ => 2,
    }
}

fn ghi_ppm(p: &Path, w: usize, h: usize, rgb: &[u8]) -> std::io::Result<()> {
    let mut b = format!("P6\n{w} {h}\n255\n").into_bytes();
    b.extend_from_slice(rgb);
    fs::write(p, b)
}

fn doc_ppm(b: &[u8]) -> Option<M8> {
    let mut phan = Vec::new();
    let mut i = 0;
    while phan.len() < 4 {
        while b.get(i)?.is_ascii_whitespace() {
            i += 1;
        }
        let a = i;
        while !b.get(i)?.is_ascii_whitespace() {
            i += 1;
        }
        phan.push(std::str::from_utf8(b.get(a..i)?).ok()?);
    }
    let (w, h): (usize, usize) = (phan[1].parse().ok()?, phan[2].parse().ok()?);
    if phan[0] != "P6" || phan[3] != "255" {
        return None;
    }
    let d = b.get(i + 1..)?;
    (d.len() == w.checked_mul(h)?.checked_mul(3)?).then(|| M8 { w, h, c: 3, d: d.to_vec() })
}

/// Dựng các trang PDF `b` bằng tiến trình con (ghi PDF + ảnh vào thư mục tạm `tam`, đọc lại rồi xóa).
fn mo_pdf_con(goc_du_an: &Path, tam: &Path, b: &[u8], so: usize) -> Result<Vec<M8>, LoiPhieu> {
    let pdf = tam.join(format!("phieu_{so}.pdf"));
    let ra = tam.join(format!("trang_{so}"));
    let hong = || LoiPhieu::moi(CAU_PDF_HONG, "anh_khong_hop_le", 415);
    fs::write(&pdf, b).map_err(|_| hong())?;
    fs::create_dir_all(&ra).map_err(|_| hong())?;
    let exe = std::env::current_exe().map_err(|_| hong())?;
    let mut c = std::process::Command::new(exe);
    c.arg(LENH_AN)
        .arg(goc_du_an)
        .arg(&pdf)
        .arg(&ra)
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null());
    crate::chay::khong_cua_so(&mut c);
    let ma = match c.spawn() {
        Err(_) => None,
        Ok(mut con) => {
            let het = std::time::Instant::now() + std::time::Duration::from_secs(GIAY_PDF);
            loop {
                match con.try_wait() {
                    Ok(Some(s)) => break s.code(),
                    Ok(None) if std::time::Instant::now() < het => std::thread::sleep(std::time::Duration::from_millis(50)),
                    _ => {
                        let _ = con.kill();
                        let _ = con.wait();
                        break None;
                    }
                }
            }
        }
    };
    let _ = fs::remove_file(&pdf);
    let kq = match ma {
        Some(0) => {
            let mut anh = Vec::new();
            for i in 1..=SO_ANH_TOI_DA {
                let Ok(b) = fs::read(ra.join(format!("{i}.ppm"))) else { break };
                anh.push(doc_ppm(&b).ok_or_else(hong)?);
            }
            if anh.is_empty() { Err(hong()) } else { Ok(anh) }
        }
        Some(MA_QUA_TRANG) => Err(LoiPhieu::moi(CAU_NHIEU_TRANG, "qua_nhieu_trang", 422)),
        Some(MA_KHONG_PDFIUM) => Err(LoiPhieu::doc(
            "Máy thợ chưa có pdfium (gói pypdfium2) nên chưa đọc được PDF — chụp phiếu thành ảnh JPG rồi đọc lại.",
        )),
        _ => Err(hong()),
    };
    let _ = fs::remove_dir_all(&ra);
    kq
}

#[cfg(windows)]
mod pdfium {
    use std::path::Path;

    use pdfium_render::prelude::{PdfBitmapFormat, PdfRenderConfig, Pdfium};

    use super::{CANH_PDF, CANH_TOI_DA, MA_HONG, MA_KHONG_PDFIUM, MA_QUA_TRANG, SO_ANH_TOI_DA, ghi_ppm};

    /// `_trang_pdf` mọi trang: scale = min(CANH_PDF, CANH_TOI_DA / max(rộng, cao, 1)), cỡ ceil(kích thước × scale), nền trắng.
    #[allow(clippy::cast_precision_loss, clippy::cast_possible_truncation)]
    pub fn dung(goc_du_an: &Path, f: &Path, ra: &Path) -> Result<usize, i32> {
        let tep = cau_hinh::python::pdfium_tep(goc_du_an).ok_or(MA_KHONG_PDFIUM)?;
        let p = Pdfium::new(Pdfium::bind_to_library(&tep).map_err(|_| MA_KHONG_PDFIUM)?);
        let doc = p.load_pdf_from_file(f, None).map_err(|_| MA_HONG)?;
        let pages = doc.pages();
        let n = usize::try_from(pages.len()).map_err(|_| MA_HONG)?;
        if n > SO_ANH_TOI_DA {
            return Err(MA_QUA_TRANG);
        }
        for (i, page) in pages.iter().enumerate() {
            let (w, h) = (f64::from(page.width().value), f64::from(page.height().value));
            let sc = CANH_PDF.min(CANH_TOI_DA as f64 / w.max(h).max(1.0));
            let co = |x: f64| -> Result<i32, i32> {
                let c = (x * sc).ceil();
                if (1.0..=f64::from(u16::MAX)).contains(&c) {
                    Ok(c as i32)
                } else {
                    Err(MA_HONG)
                }
            };
            let (bw, bh) = (co(w)?, co(h)?);
            let cfg = PdfRenderConfig::new()
                .set_fixed_size(bw, bh)
                .set_format(PdfBitmapFormat::BGRA)
                .render_form_data(true)
                .render_annotations(true)
                .set_reverse_byte_order(true);
            let bm = page.render_with_config(&cfg).map_err(|_| MA_HONG)?;
            let raw = bm.as_raw_bytes();
            let (w, h) = (usize::try_from(bw).map_err(|_| MA_HONG)?, usize::try_from(bh).map_err(|_| MA_HONG)?);
            let buoc = raw.len().checked_div(h).unwrap_or(0);
            if buoc < w * 4 {
                return Err(MA_HONG);
            }
            let mut rgb = Vec::with_capacity(w * h * 3);
            for y in 0..h {
                let dong = raw.get(y * buoc..y * buoc + w * 4).ok_or(MA_HONG)?;
                for px in dong.as_chunks::<4>().0 {
                    rgb.extend_from_slice(&px[..3]);
                }
            }
            ghi_ppm(&ra.join(format!("{}.ppm", i + 1)), w, h, &rgb).map_err(|_| MA_HONG)?;
        }
        Ok(n)
    }
}

#[cfg(not(windows))]
mod pdfium {
    use std::path::Path;

    /// Máy thợ chỉ chạy trên Windows; nơi khác không nạp pdfium.
    pub fn dung(_goc_du_an: &Path, _f: &Path, _ra: &Path) -> Result<usize, i32> {
        Err(super::MA_KHONG_PDFIUM)
    }
}

// ------------------------------------------------------------------------------------------------------------ việc của máy thợ
/// Máy đọc thật: RapidOCR bản Rust (onnxruntime + mô hình của gói Python đang cài — như đọc mã bìa) và model OCR theo cấu hình của
/// chính máy thợ (`llm_ocr::nha_mac_dinh` + khóa — 9router của máy quản trị; người dùng chốt 02/12/2026: riêng việc này nhân viên
/// quyền sửa xếp được).
struct MayThat<'a> {
    goc_du_an: &'a Path,
    nha: Vec<llm_ocr::NhaCoKhoa>,
}

struct NguonM8<'a>(&'a M8);

impl llm_ocr::NguonAnh for NguonM8<'_> {
    type Loi = llm_ocr::anh::LoiAnh;

    fn anh(&mut self, max_side: Option<u32>) -> Result<String, Self::Loi> {
        let a = self.0;
        let lon = || llm_ocr::anh::LoiAnh("ảnh quá lớn");
        let (w, h) = (u32::try_from(a.w).map_err(|_| lon())?, u32::try_from(a.h).map_err(|_| lon())?);
        let img = image::RgbImage::from_raw(w, h, a.d.clone()).ok_or(llm_ocr::anh::LoiAnh("ảnh hỏng"))?;
        llm_ocr::anh::anh_gui_rgb(img, 0, max_side)
    }
}

impl May for MayThat<'_> {
    fn co_rap(&self) -> bool {
        crate::anh::kiem_doc_bia(self.goc_du_an).is_ok()
    }

    fn co_llm(&self) -> bool {
        !self.nha.is_empty()
    }

    fn rap(&mut self, img: &M8) -> Result<Vec<Khung>, String> {
        let a = ocr::Anh::moi(img.w, img.h, img.d.clone()).map_err(|e| e.0)?;
        let may = crate::anh::may_doc(self.goc_du_an)?;
        // lượt trước panic giữa lúc giữ khóa: phiên onnxruntime không giữ trạng thái giữa các lần chạy — dùng tiếp
        let mut may = may.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        may.khung_dong(&a).map_err(|e| e.0)
    }

    fn llm(&mut self, img: &M8, prompt: &str) -> (Option<String>, bool) {
        if llm_ocr::ly_do_chan(Some("phieu_ke_thua")).is_some() {
            return (None, false);
        }
        let tc = llm_ocr::TuyChon {
            prompt: Some(prompt.to_string()),
            ..llm_ocr::TuyChon::default()
        };
        let mut ngu = |g: f64| -> Result<(), llm_ocr::anh::LoiAnh> {
            std::thread::sleep(std::time::Duration::try_from_secs_f64(g).unwrap_or_default());
            Ok(())
        };
        match llm_ocr::doc_trang(&self.nha, &mut NguonM8(img), &tc, &llm_ocr::GuiHttp, &mut ngu) {
            Ok(llm_ocr::KetQua::Doc { chu, .. }) if !chu.is_empty() => (Some(chu), true),
            _ => (None, false),
        }
    }
}

fn sha256_hex(b: &[u8]) -> String {
    Sha256::digest(b).iter().map(|x| format!("{x:02x}")).collect()
}

/// Việc `doc_phieu` đang giữ → "xong". Mất việc trước khi tải → Loi::Mat.
pub fn lam_doc_phieu(mt: &MoiTruong, giu: &GiuViec) -> Kq<&'static str> {
    if giu.da_mat() {
        return Err(Loi::Mat("mất việc trước khi tải ảnh phiếu".into()));
    }
    let mc = Arc::clone(giu.mc());
    lam(&mc, giu.viec(), mt.thu_muc_tam.as_deref(), &mt.goc_du_an)
}

/// Thân báo xong: {lan_nhan, ket_qua} hay {lan_nhan, loi: {ma, cau, trang_thai}}.
pub fn than_xong(lan_nhan: &J, kq: Result<KetQua, LoiPhieu>) -> J {
    let mut t = Tu::default();
    t.dat("lan_nhan", lan_nhan.clone());
    match kq {
        Ok(k) => t.dat("ket_qua", k.kep().json()),
        Err(e) => {
            let mut l = Tu::default();
            l.dat("ma", J::Chu(e.ma.to_string()));
            l.dat("cau", J::Chu(cat_chu(&e.cau, TRAN_CAU)));
            l.dat("trang_thai", J::Nguyen(i64::from(e.trang_thai)));
            t.dat("loi", J::Tu(l));
        }
    }
    J::Tu(t)
}

/// Phần làm của việc `doc_phieu`: tải các tệp `tham_so.tep` (kiểm sha256), đọc, báo `doc-phieu-xong`. Gói lạ → Loi::GoiLa; máy chủ
/// lỗi → Loi::MayChu; việc không còn (404 có header của cửa) → Loi::Mat.
pub fn lam(mc: &MayChu, v: &Viec, thu_muc_tam: Option<&Path>, goc_du_an: &Path) -> Kq<&'static str> {
    let ts = v.tham_so();
    let Some(ds) = ts
        .lay("tep")
        .and_then(J::ds)
        .filter(|d| !d.is_empty() && d.len() <= SO_ANH_TOI_DA + 1)
    else {
        return Err(Loi::GoiLa("việc đọc phiếu thiếu danh sách tệp".into()));
    };
    let mut cac_sha = Vec::with_capacity(ds.len());
    for x in ds {
        match x.chu() {
            Some(s) if s.len() == 64 && s.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f')) => cac_sha.push(s.to_string()),
            _ => return Err(Loi::GoiLa("việc đọc phiếu có sha256 sai dạng".into())),
        }
    }
    let tam = TamThoi::moi_tien_to(thu_muc_tam, crate::anh::TIEN_TO_TAM)?;
    let mut tai: BTreeMap<String, Vec<u8>> = BTreeMap::new();
    for s in &cac_sha {
        if tai.contains_key(s) {
            continue;
        }
        let f = tam.duong().join(s);
        match mc.tai_ve_toi_da(&format!("/api/v1/tho/tep/{s}"), &f, Some((TEP_TOI_DA + 1) as u64)) {
            Err(Loi::Khac(c)) if c.starts_with("tệp dài quá") => return Err(Loi::GoiLa(format!("ảnh phiếu lớn quá trần ({c})"))),
            r => r?,
        }
        let b = fs::read(&f)?;
        let _ = fs::remove_file(&f);
        if sha256_hex(&b) != *s {
            return Err(Loi::GoiLa("ảnh phiếu tải về không khớp sha256".into()));
        }
        tai.insert(s.clone(), b);
    }
    // theo thứ tự đã chọn (cùng một tệp chọn hai lần thì đọc hai lần như bản Python)
    let cac_tep: Vec<Vec<u8>> = cac_sha.iter().filter_map(|s| tai.get(s).cloned()).collect();
    drop(tai);
    let nha = match cau_hinh::CauHinh::nap() {
        Ok(ch) => llm_ocr::co_khoa(&llm_ocr::nha_mac_dinh(), |b| ch.bien(b)),
        Err(_) => Vec::new(),
    };
    let goc = goc_du_an.to_path_buf();
    let kq = crate::anh::khong_sap(|| {
        let mut so = 0usize;
        let anh = mo_tep(&cac_tep, &mut |b| {
            so += 1;
            mo_pdf_con(&goc, tam.duong(), b, so)
        });
        Ok(anh.and_then(|anh| doc_anh(&anh, &mut MayThat { goc_du_an: &goc, nha }, Tran::default())))
    })?;
    drop(cac_tep);
    drop(tam); // thư mục tạm (ảnh phiếu, trang PDF) xóa trước khi báo kết quả
    mc.goi_chi_rust(
        Method::POST,
        &format!("/api/v1/tho/viec/{}/doc-phieu-xong", v.id),
        &than_xong(&v.lan_nhan, kq),
    )?;
    Ok("xong")
}

#[cfg(test)]
mod tests;
