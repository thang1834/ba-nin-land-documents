//! Ca thử (JSON của so/chuan.py) và quy tắc ghi từng ô của scripts/ocr/excel_report.py — dùng chung cho cả hai cách.

use serde_json::{Map, Value};

pub type Dong = Map<String, Value>;

pub const DONG_DAU: u32 = 5;
pub const CAO_DONG: &str = "20.25";
pub const COT_CCCD: [&str; 2] = ["BC", "BD"];
pub const COT_NGAY: [&str; 2] = ["D", "J"];
pub const COT_SO: [&str; 3] = ["AA", "AF", "AK"];
pub const SHEET_DU_LIEU: &str = "BIEU 01";
pub const SHEET_CHUA_DAT: &str = "Chưa đạt chuẩn";
pub const TIEU_DE_CHUA_DAT: &str = "Lý do chưa đạt chuẩn / vấn đề cần đối chiếu";
pub const SHEET_DOI_CHIEU: &str = "DoiChieu";
pub const TIEU_DE_DC: [&str; 14] = [
    "STT BIEU 01",
    "Mã hồ sơ",
    "Họ và tên",
    "CCCD / số định danh",
    "Ngày sinh",
    "Ngày cấp GCN",
    "Tờ / thửa",
    "Diện tích (m²)",
    "File GCN",
    "File GT",
    "Số trang GCN / GT",
    "Phân loại theo C,D,I,J",
    "Thông tin cần đối chiếu",
    "Thời hạn trên GCN",
];
pub const RONG_DC: [u32; 14] = [8, 16, 24, 16, 12, 12, 12, 12, 26, 26, 10, 26, 90, 30];
pub const DONG_DAU_DC: u32 = 6;

pub struct Ca {
    pub phien: String,
    pub hom_nay: String,
    pub dong: Vec<Dong>,
    pub chua_dat: Vec<Dong>,
    pub thong_ke: Map<String, Value>,
}

#[derive(Debug, Clone, PartialEq)]
pub enum GiaTri {
    Trong,
    Chu(String),
    So(f64),
}

/// Giá trị ô kèm định dạng số phải đặt (None: giữ của dòng mẫu).
pub struct O {
    pub gt: GiaTri,
    pub dd: Option<&'static str>,
}

fn doi_tuong(v: Option<&Value>) -> Vec<Dong> {
    match v {
        Some(Value::Array(a)) => a.iter().filter_map(|x| x.as_object().cloned()).collect(),
        _ => vec![],
    }
}

impl Ca {
    pub fn doc(s: &str) -> Result<Ca, serde_json::Error> {
        let v: Value = serde_json::from_str(s)?;
        let chu = |k: &str| v.get(k).and_then(Value::as_str).unwrap_or("").to_string();
        Ok(Ca {
            phien: chu("phien"),
            hom_nay: chu("hom_nay"),
            dong: doi_tuong(v.get("dong")),
            chua_dat: doi_tuong(v.get("chua_dat")),
            thong_ke: v
                .get("thong_ke")
                .and_then(Value::as_object)
                .cloned()
                .unwrap_or_default(),
        })
    }
}

/// openpyxl ILLEGAL_CHARACTERS_RE.
pub fn sach(s: &str) -> String {
    s.chars()
        .filter(|&c| !matches!(c, '\u{0}'..='\u{8}' | '\u{b}' | '\u{c}' | '\u{e}'..='\u{1f}'))
        .collect()
}

pub fn chu(v: Option<&Value>) -> String {
    match v {
        None | Some(Value::Null) => String::new(),
        Some(Value::String(s)) => s.clone(),
        Some(Value::Object(_)) => chu_ngay(v),
        Some(x) => x.to_string(),
    }
}

fn trong(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => true,
        Some(Value::String(s)) => s.is_empty(),
        _ => false,
    }
}

fn so_ngay_thang(thang: u32, nam: u32) -> u32 {
    match thang {
        4 | 6 | 9 | 11 => 30,
        2 if nam.is_multiple_of(4) && (!nam.is_multiple_of(100) || nam.is_multiple_of(400)) => 29,
        2 => 28,
        _ => 31,
    }
}

fn ngay_hop_le(d: u32, m: u32, y: u32) -> bool {
    (1..=12).contains(&m) && y >= 1 && d >= 1 && d <= so_ngay_thang(m, y)
}

fn chu_so(s: &str, it: usize, nhieu: usize) -> Option<u32> {
    if (it..=nhieu).contains(&s.len()) && s.bytes().all(|b| b.is_ascii_digit()) {
        s.parse().ok()
    } else {
        None
    }
}

/// validate.to_date: 'dd/mm/yyyy' hay 'yyyy-mm-dd' → (ngày, tháng, năm).
fn ngay(s: &str) -> Option<(u32, u32, u32)> {
    let s = s.trim();
    let p: Vec<&str> = s.split('/').map(str::trim).collect();
    let (d, m, y) = if let [d, m, y] = p[..] {
        (chu_so(d, 1, 2)?, chu_so(m, 1, 2)?, chu_so(y, 4, 4)?)
    } else {
        let p: Vec<&str> = s.split('-').collect();
        let [y, m, d] = p[..] else { return None };
        (chu_so(d, 2, 2)?, chu_so(m, 2, 2)?, chu_so(y, 4, 4)?)
    };
    ngay_hop_le(d, m, y).then_some((d, m, y))
}

/// review.birth_year.
fn nam_sinh(v: &Value) -> String {
    match v {
        Value::Number(n) => match n.as_f64() {
            Some(x) if x.fract() == 0.0 && (1800.0..=2100.0).contains(&x) => format!("{x:.0}"),
            _ => String::new(),
        },
        Value::String(s) => {
            let s = s.trim();
            let dau = ["18", "19", "20"].iter().any(|p| s.starts_with(p));
            if dau && chu_so(s, 4, 4).is_some() {
                s.to_string()
            } else {
                String::new()
            }
        }
        _ => String::new(),
    }
}

/// excel_report.date_text.
pub fn chu_ngay(v: Option<&Value>) -> String {
    let Some(v) = v else { return String::new() };
    let s = match v {
        Value::Object(o) => o.get("ngay").and_then(Value::as_str).unwrap_or(""),
        Value::String(s) => s.as_str(),
        _ => "",
    };
    match ngay(s) {
        Some((d, m, y)) => format!("{d:02}/{m:02}/{y}"),
        None => nam_sinh(v),
    }
}

pub fn la_cccd(v: Option<&Value>) -> bool {
    chu_so(chu(v).trim(), 12, 12).is_some() || {
        let s = chu(v);
        let s = s.trim();
        s.len() == 12 && s.bytes().all(|b| b.is_ascii_digit())
    }
}

/// excel_report._set_value.
pub fn o_nhap(cot: &str, v: Option<&Value>) -> O {
    if trong(v) {
        return O {
            gt: GiaTri::Trong,
            dd: None,
        };
    }
    if COT_NGAY.contains(&cot) {
        let s = chu_ngay(v);
        if !s.is_empty() {
            return O {
                gt: GiaTri::Chu(s),
                dd: Some("@"),
            };
        }
        if cot != "J" {
            return O {
                gt: GiaTri::Trong,
                dd: Some("@"),
            };
        }
    }
    if COT_SO.contains(&cot) {
        let gt = match v {
            Some(Value::Number(n)) => n.as_f64().map_or(GiaTri::Trong, GiaTri::So),
            _ => {
                let s = chu(v);
                match s.trim().parse::<f64>() {
                    Ok(x) => GiaTri::So(x),
                    Err(_) => GiaTri::Chu(sach(&s)),
                }
            }
        };
        return O {
            gt,
            dd: Some("0.0"),
        };
    }
    let mut s = sach(&chu(v));
    if s.starts_with('=') {
        s.insert(0, '\'');
    }
    O {
        gt: GiaTri::Chu(s),
        dd: Some("@"),
    }
}

/// Giá trị ghi của một cột nhập (gồm BB / BE tính từ AZ / I — validate.document_column, và B).
pub fn o_cua_dong(cot: &str, d: &Dong) -> O {
    match cot {
        "BB" => o_nhap(
            cot,
            Some(&Value::from(if chu(d.get("AZ")).trim().is_empty() {
                ""
            } else {
                "1"
            })),
        ),
        "BE" => o_nhap(
            cot,
            Some(&Value::from(if la_cccd(d.get("I")) { "2" } else { "" })),
        ),
        "B" => O {
            gt: if trong(d.get("B")) {
                GiaTri::Trong
            } else {
                GiaTri::Chu(chu(d.get("B")))
            },
            dd: Some("@"),
        },
        _ => o_nhap(cot, d.get(cot)),
    }
}

pub fn danh_sach(d: &Dong, k: &str) -> Vec<String> {
    let mut ra: Vec<String> = Vec::new();
    if let Some(Value::Array(a)) = d.get(k) {
        for x in a {
            let s = chu(Some(x));
            if !ra.contains(&s) {
                ra.push(s);
            }
        }
    }
    ra
}

pub fn can_xem_lai(d: &Dong) -> bool {
    !danh_sach(d, "_xem_lai").is_empty()
}

pub fn ly_do_chua_dat(d: &Dong) -> String {
    let mut ra = vec![chu(d.get("_ly_do_chua_dat"))];
    for x in danh_sach(d, "_issues") {
        if !ra.contains(&x) {
            ra.push(x);
        }
    }
    sach(&ra.join(" | "))
}

/// 14 ô của một dòng DoiChieu.
pub fn dong_doi_chieu(stt: usize, d: &Dong) -> Vec<O> {
    let t = |k: &str| chu(d.get(k));
    let hoac = |s: String, m: &str| if s.is_empty() { m.to_string() } else { s };
    let xem_lai = danh_sach(d, "_xem_lai").join("; ");
    let cot: [String; 14] = [
        String::new(),
        t("_ma_ho_so"),
        t("H"),
        t("I"),
        chu_ngay(d.get("J")),
        chu_ngay(d.get("D")),
        format!("{} / {}", t("T"), t("U"))
            .trim_matches([' ', '/'])
            .to_string(),
        String::new(),
        t("_file_gcn"),
        t("_file_gt"),
        t("_so_trang"),
        hoac(xem_lai, &t("_phan_loai")),
        hoac(
            danh_sach(d, "_issues").join(" | "),
            "Không có vấn đề tự phát hiện; vẫn cần đối chiếu ảnh.",
        ),
        hoac(t("_thoi_han"), "Không đọc được"),
    ];
    cot.into_iter()
        .enumerate()
        .map(|(i, s)| match i {
            0 => O {
                gt: GiaTri::So(stt as f64),
                dd: None,
            },
            7 => o_nhap("AA", d.get("AA")),
            _ => O {
                gt: if s.is_empty() {
                    GiaTri::Trong
                } else {
                    GiaTri::Chu(sach(&s))
                },
                dd: if matches!(i, 1 | 3 | 4 | 5) {
                    Some("@")
                } else {
                    None
                },
            },
        })
        .collect()
}

pub fn dong_bo_qua(sk: &Dong) -> Vec<O> {
    let gcn = chu(sk.get("loai")) == "GCN";
    let tep = chu(sk.get("ten_file"));
    (0..14)
        .map(|i| {
            let s = match i {
                1 => chu(sk.get("ma_ho_so")),
                8 if gcn => tep.clone(),
                9 if !gcn => tep.clone(),
                11 => "Bỏ qua / lỗi".to_string(),
                12 => chu(sk.get("ly_do")),
                _ => String::new(),
            };
            O {
                gt: if s.is_empty() {
                    GiaTri::Trong
                } else {
                    GiaTri::Chu(sach(&s))
                },
                dd: None,
            }
        })
        .collect()
}

/// Ba dòng đầu DoiChieu.
pub fn dau_doi_chieu(ca: &Ca) -> [String; 3] {
    let so = |k: &str| {
        ca.thong_ke
            .get(k)
            .map_or("0".to_string(), |v| v.to_string())
    };
    let n = ca.dong.len();
    let xem = ca.dong.iter().filter(|d| can_xem_lai(d)).count();
    let mut xa: Vec<String> = ca
        .dong
        .iter()
        .map(|d| chu(d.get("B")))
        .filter(|s| !s.is_empty())
        .collect();
    xa.sort();
    xa.dedup();
    let xa = if xa.is_empty() {
        "chưa tra được".to_string()
    } else {
        xa.join(", ")
    };
    let cd = if ca.chua_dat.is_empty() {
        String::new()
    } else {
        format!(
            " • {} dòng chưa đạt chuẩn ở sheet \"{SHEET_CHUA_DAT}\", không có trong {SHEET_DU_LIEU}",
            ca.chua_dat.len()
        )
    };
    [
        format!(
            "ĐỐI CHIẾU KẾT QUẢ QUÉT OCR ({}, phiên {})",
            ca.hom_nay, ca.phien
        ),
        format!(
            "{} PDF hợp lệ • {} bỏ qua • {} lỗi • {} hồ sơ • {n} dòng người–thửa đạt chuẩn ở {SHEET_DU_LIEU} ({} hoàn chỉnh; {xem} cần bổ \
             sung, tô vàng){cd}. Mã xã (cột B): {xa}. Hoàn chỉnh = đủ C, D, I, J, có địa chỉ thửa, bộ loại đất–diện tích đủ đôi; không xác \
             nhận nội dung đúng pháp lý.",
            so("pdf_hop_le"),
            so("pdf_bo_qua"),
            so("pdf_loi"),
            so("ho_so"),
            n - xem
        ),
        "Mỗi người có tên trên GCN một dòng × mỗi thửa. Diện tích thửa lặp theo người, không cộng tổng diện tích theo số dòng. Giữ công \
         thức của mẫu (Y, AC, AD, AH, AI, AM, AN, AX, BA, BC, BD, BG, BI, BJ); BC/BD chỉ có khi I là CCCD 12 số. Dữ liệu OCR chỉ nhập sau \
         khi người kiểm đối chiếu ảnh."
            .to_string(),
    ]
}

pub fn bo_qua(ca: &Ca) -> Vec<Dong> {
    doi_tuong(ca.thong_ke.get("bo_qua"))
}
