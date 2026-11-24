//! Đọc mã GCN từ dòng chữ RapidOCR: phần quyết định của `scripts/may_chu/goi_y_ma.py` (bỏ phiếu đa biến thể, mã chắc / cần kiểm, vị trí
//! dòng mã, khoanh vùng) và nhận loại trang của Đổi tên theo mã GCN (`scripts/doi_ten_gcn.py` `_loai_trang`). Không đọc ảnh: dòng chữ
//! (`toa_do.khung_dong`) là tham số — phần cắt biến thể ảnh và gọi RapidOCR ở `crates/ocr` (`ma_bia`).
//!
//! Dict của Python giữ thứ tự chèn, và `sorted(…, reverse=True)` ổn định nên mã cùng phiếu / điểm xếp theo lần gặp đầu — ở đây mọi
//! "dict" là `Vec` cặp theo thứ tự chèn.

use crate::chu::khong_dau;
use crate::loi::Kq;
use crate::mau::{Van, mau};
use crate::py::{self, la_d, lam_tron};

/// (chữ, x0, y0, x1, y1, điểm) — một dòng của `toa_do.khung_dong`, tọa độ 0–1.
pub type Dong = (String, f64, f64, f64, f64, f64);

mau!(MA_GCN, r"(?<![A-Z0-9])([A-Z]{1,2})\s?(\d{6}|\d{8})(?![0-9])");
mau!(NHAN_SO, r"(?<![A-Z0-9])S[OÔỐỔỒỖỘ0]\s*:?\s*(?=[A-Z]{1,2}\s?\d{6})");
mau!(DOAN_MA, r"(?<![A-Z0-9])([A-Z0-9]{1,2})\s?([A-Z0-9]{6}|[A-Z0-9]{8})(?![A-Z0-9])");

/// `DIEM_CHAC`, `PHIEU_CHAC`, `SO_TU_KHOA_NOI_DUNG`, `TU_KHOA_NOI_DUNG` của goi_y_ma.
pub const DIEM_CHAC: f64 = 0.9;
pub const PHIEU_CHAC: usize = 2;
const SO_TU_KHOA_NOI_DUNG: usize = 3;
const TU_KHOA_NOI_DUNG: [&str; 7] = [
    "thua dat so",
    "to ban do so",
    "dien tich",
    "hinh thuc su dung",
    "muc dich su dung",
    "thoi han su dung",
    "nguon goc su dung",
];

/// `_VUNG`: vùng (x0, y0, x1, y1 — 0–1 theo ảnh gốc) của từng biến thể đứng, theo thứ tự đọc.
pub const VUNG: [(&str, [f64; 4]); 5] = [
    ("toan", [0.0, 0.0, 1.0, 1.0]),
    ("duoi", [0.0, 0.55, 1.0, 1.0]),
    ("goc_phai", [0.5, 0.55, 1.0, 1.0]),
    ("do", [0.0, 0.0, 1.0, 1.0]),
    ("chan_trai", [0.0, 0.6, 0.55, 1.0]),
];

/// `VUNG_TOI_THIEU`
pub const VUNG_TOI_THIEU: (f64, f64) = (0.45, 0.26);

/// `_SUA_CHU`: số nhận nhầm chữ trong tiền tố.
fn sua_chu(c: char) -> char {
    match c {
        '0' => 'O',
        '1' => 'I',
        '8' => 'B',
        '5' => 'S',
        '2' => 'Z',
        '6' => 'G',
        _ => c,
    }
}

/// `_SUA_SO`: chữ nhận nhầm số trong phần số.
fn sua_so(c: char) -> char {
    match c {
        'O' | 'Ô' | 'Q' | 'D' => '0',
        'I' | 'L' => '1',
        'B' => '8',
        'S' => '5',
        'Z' => '2',
        _ => c,
    }
}

fn toan_khong(s: &str) -> bool {
    s.chars().all(|c| c == '0')
}

/// `_ung_vien_trong_dong`: các mã trong một dòng chữ OCR → [(mã, sửa)].
pub fn ung_vien_trong_dong(text: &str) -> Kq<Vec<(String, bool)>> {
    let t = NHAN_SO.thay(&text.to_uppercase(), "")?;
    let v = Van::moi(t.as_str());
    let mut out: Vec<(String, bool)> = Vec::new();
    for m in MA_GCN.moi_cho(&v)? {
        if !toan_khong(m.chu(2)) {
            let ma = format!("{} {}", m.chu(1), m.chu(2));
            match out.iter_mut().find(|x| x.0 == ma) {
                Some(x) => x.1 = false,
                None => out.push((ma, false)),
            }
        }
    }
    for m in DOAN_MA.moi_cho(&v)? {
        let (dau, so) = (m.chu(1), m.chu(2));
        let so_chu_so = dau.chars().filter(|c| c.is_ascii_digit()).count();
        if so_chu_so > 1 || (dau.chars().count() == 1 && py::isdigit(dau)) {
            continue;
        }
        let chu: String = dau.chars().map(sua_chu).collect();
        let so: String = so.chars().map(sua_so).collect();
        let ma = format!("{chu} {so}");
        let la_chu = !chu.is_empty() && chu.chars().all(char::is_alphabetic);
        if la_chu && py::isdigit(&so) && !toan_khong(&so) && !out.iter().any(|x| x.0 == ma) {
            out.push((ma, true));
        }
    }
    Ok(out)
}

/// `re.fullmatch(r'\D*\d{12}\D*', s.strip())`: đúng một dãy 12 chữ số liền nhau.
fn la_so_cccd(s: &str) -> bool {
    let mut day = 0;
    let mut so = 0;
    let mut truoc = false;
    for c in py::cat(s).chars() {
        let d = la_d(c);
        if d && !truoc {
            day += 1;
        }
        so += usize::from(d);
        truoc = d;
    }
    day == 1 && so == 12
}

/// `_phieu_cua_bien_the`: dòng của một biến thể → [(mã, (điểm tốt nhất, sửa))].
pub fn phieu_cua_bien_the(dong: &[Dong]) -> Kq<Vec<(String, (f64, bool))>> {
    let mut ra: Vec<(String, (f64, bool))> = Vec::new();
    for (text, _, _, _, _, d) in dong {
        if la_so_cccd(text) || khong_dau(text).contains("vao so") {
            continue;
        }
        for (ma, sua) in ung_vien_trong_dong(text)? {
            match ra.iter_mut().find(|x| x.0 == ma) {
                None => ra.push((ma, (*d, sua))),
                Some(x) => {
                    let (cu_d, cu_sua) = x.1;
                    if *d > cu_d || (*d == cu_d && !sua) {
                        x.1 = (*d, cu_sua && sua);
                    }
                }
            }
        }
    }
    Ok(ra)
}

/// `_la_trang_noi_dung`
pub fn la_trang_noi_dung(cac_dong: &[&[Dong]]) -> bool {
    let chu: Vec<&str> = cac_dong.iter().flat_map(|d| d.iter().map(|t| t.0.as_str())).collect();
    let chu = py::noi_tu(&khong_dau(&chu.join(" ")));
    TU_KHOA_NOI_DUNG.iter().filter(|k| chu.contains(*k)).count() >= SO_TU_KHOA_NOI_DUNG
}

/// Kết quả của `doc_ma` (dict của bản Python; `khung` chỉ có khi đọc ảnh thật).
#[derive(Debug, Clone, PartialEq)]
pub struct KqMa {
    pub ma: Option<String>,
    pub can_kiem: bool,
    pub ung_vien: Vec<String>,
    pub ly_do: &'static str,
    /// (mã, số phiếu, điểm tốt nhất làm tròn 3, có lần đọc sạch) của tối đa 3 ứng viên đầu.
    pub phieu: Vec<(String, usize, f64, bool)>,
    pub khung: Option<[f64; 4]>,
}

fn khong_ma(ly_do: &'static str) -> KqMa {
    KqMa {
        ma: None,
        can_kiem: true,
        ung_vien: Vec::new(),
        ly_do,
        phieu: Vec::new(),
        khung: None,
    }
}

/// Phiếu của các biến thể: [(tên biến thể, phiếu của biến thể đó)].
pub type CacPhieu = Vec<(String, Vec<(String, (f64, bool))>)>;

/// `_quyet_dinh`: phiếu theo biến thể (thứ tự đọc), có biến thể lỗi không, dòng của các biến thể đọc được.
pub fn quyet_dinh(phieu: &CacPhieu, loi: bool, cac_dong: &[&[Dong]]) -> KqMa {
    if !cac_dong.is_empty() && la_trang_noi_dung(cac_dong) {
        return khong_ma("trang_noi_dung");
    }
    // mã → (số phiếu, điểm cao nhất, có lần đọc sạch), theo thứ tự gặp đầu
    let mut dem: Vec<(&str, usize, f64, bool)> = Vec::new();
    for (_, cac) in phieu {
        for (ma, (d, sua)) in cac {
            match dem.iter_mut().find(|x| x.0 == ma) {
                Some(x) => {
                    x.1 += 1;
                    x.2 = x.2.max(*d);
                    x.3 = x.3 || !sua;
                }
                None => dem.push((ma, 1, 0.0f64.max(*d), !sua)),
            }
        }
    }
    if dem.is_empty() {
        return khong_ma(if loi { "bien_the_loi" } else { "khong_doc_duoc" });
    }
    // sorted(key=(phiếu, điểm), reverse=True): ổn định, bằng nhau giữ thứ tự gặp
    dem.sort_by(|a, b| b.1.cmp(&a.1).then(b.2.total_cmp(&a.2)));
    let (ma, so_phieu, diem, sach) = dem[0];
    let ly_do = if dem.len() > 1 {
        "nhieu_ung_vien"
    } else if so_phieu < PHIEU_CHAC {
        "mot_phieu"
    } else if diem < DIEM_CHAC {
        "diem_thap"
    } else if !sach {
        "sua_chu_so"
    } else if ma.split(' ').next().map_or(0, |t| t.chars().count()) < 2 {
        "tien_to_1_chu"
    } else if loi {
        "bien_the_loi"
    } else {
        ""
    };
    let dau: Vec<_> = dem.iter().take(3).collect();
    KqMa {
        ma: Some(ma.to_string()),
        can_kiem: !ly_do.is_empty(),
        ung_vien: dau.iter().map(|x| x.0.to_string()).collect(),
        ly_do,
        phieu: dau.iter().map(|x| (x.0.to_string(), x.1, lam_tron(x.2, 3), x.3)).collect(),
        khung: None,
    }
}

/// `_khung_cua_ma`: khung [x0, y0, x1, y1] (0–1 theo ảnh gốc) của dòng điểm cao nhất đọc ra `ma` trong các biến thể đứng.
pub fn khung_cua_ma(ma: &str, dong_cua: &[(String, Vec<Dong>)]) -> Kq<Option<[f64; 4]>> {
    let mut tot: Option<(f64, [f64; 4])> = None;
    for (ten, [vx0, vy0, vx1, vy1]) in VUNG {
        let Some((_, dong)) = dong_cua.iter().find(|x| x.0 == ten) else {
            continue;
        };
        for (text, x0, y0, x1, y1, conf) in dong {
            if tot.is_none_or(|t| *conf > t.0) && ung_vien_trong_dong(text)?.iter().any(|(m, _)| m == ma) {
                let (rx, ry) = (vx1 - vx0, vy1 - vy0);
                tot = Some((
                    *conf,
                    [
                        lam_tron(vx0 + x0 * rx, 4),
                        lam_tron(vy0 + y0 * ry, 4),
                        lam_tron(vx0 + x1 * rx, 4),
                        lam_tron(vy0 + y1 * ry, 4),
                    ],
                ));
            }
        }
    }
    Ok(tot.map(|t| t.1))
}

/// Phần sau RapidOCR của `doc_ma` trên ảnh thật: dòng của các biến thể đã đọc theo thứ tự đọc, có biến thể lỗi không.
pub fn doc_ma_tu_dong(dong_cua: &[(String, Vec<Dong>)], loi: bool) -> Kq<KqMa> {
    let mut phieu: CacPhieu = Vec::new();
    for (ten, d) in dong_cua {
        phieu.push((ten.clone(), phieu_cua_bien_the(d)?));
    }
    let cac: Vec<&[Dong]> = dong_cua.iter().map(|x| x.1.as_slice()).collect();
    let mut kq = quyet_dinh(&phieu, loi, &cac);
    if let Some(ma) = &kq.ma {
        kq.khung = khung_cua_ma(ma, dong_cua)?;
    }
    Ok(kq)
}

fn kep01(v: f64) -> f64 {
    v.clamp(0.0, 1.0)
}

/// `cua_so_vung`: vùng khoanh [x0, y0, x1, y1] → (cửa sổ đọc 0–1 theo ảnh, vùng khoanh 0–1 theo cửa sổ). Python `sorted(min(max(…)))`.
pub fn cua_so_vung(vung: [f64; 4]) -> ([f64; 4], [f64; 4]) {
    let sap = |a: f64, b: f64| {
        let (a, b) = (kep01(a), kep01(b));
        if b < a { (b, a) } else { (a, b) }
    };
    let (x0, x1) = sap(vung[0], vung[2]);
    let (y0, y1) = sap(vung[1], vung[3]);
    let (rong, cao) = ((x1 - x0).max(VUNG_TOI_THIEU.0), (y1 - y0).max(VUNG_TOI_THIEU.1));
    let cx0 = ((x0 + x1 - rong) / 2.0).max(0.0).min(1.0 - rong);
    let cy0 = ((y0 + y1 - cao) / 2.0).max(0.0).min(1.0 - cao);
    (
        [cx0, cy0, cx0 + rong, cy0 + cao],
        [(x0 - cx0) / rong, (y0 - cy0) / cao, (x1 - cx0) / rong, (y1 - cy0) / cao],
    )
}

/// Phần sau RapidOCR của `doc_ma_vung`: dòng của từng biến thể cửa sổ đọc được, vùng khoanh theo cửa sổ → (mã, ≤ 3 ứng viên).
pub fn chon_ma_vung(cac: &[Vec<Dong>], khoanh: [f64; 4]) -> Kq<(Option<String>, Vec<String>)> {
    let [x0, y0, x1, y1] = khoanh;
    let mut dem: Vec<(String, usize, f64)> = Vec::new();
    for d in cac {
        let trong: Vec<Dong> = d
            .iter()
            .filter(|t| {
                let (cx, cy) = ((t.1 + t.3) / 2.0, (t.2 + t.4) / 2.0);
                x0 <= cx && cx <= x1 && y0 <= cy && cy <= y1
            })
            .cloned()
            .collect();
        for (ma, (dd, _)) in phieu_cua_bien_the(&trong)? {
            match dem.iter_mut().find(|x| x.0 == ma) {
                Some(x) => {
                    x.1 += 1;
                    x.2 = x.2.max(dd);
                }
                None => dem.push((ma, 1, 0.0f64.max(dd))),
            }
        }
    }
    dem.sort_by(|a, b| b.1.cmp(&a.1).then(b.2.total_cmp(&a.2)));
    let ung: Vec<String> = dem.iter().take(3).map(|x| x.0.clone()).collect();
    Ok((ung.first().cloned(), ung))
}

// ---------------------------------------------------------------- loại trang của Đổi tên theo mã GCN

/// `_TIEU_DE_RE.fullmatch`: dòng tiêu đề "GIẤY CHỨNG NHẬN" đứng riêng (đã bỏ dấu).
static TIEU_DE: std::sync::LazyLock<Option<regex::Regex>> =
    std::sync::LazyLock::new(|| regex::Regex::new(r"\A(?:gi.{0,2}y ch.{0,5}ng nh.{0,2}n)\z").ok());

mau!(TT_CAP, r"c\w*p gcn\b");
mau!(TT_CAY, r"cay lau nam");
mau!(TT_CONG_TRINH, r"cong trinh xay");
mau!(TT_RUNG, r"r\w*ng s\w*n xu\w*t la r");
mau!(TT_SO_DO, r"so d\w* th\w*a d");
mau!(TT_NGUON, r"ngu\w*n g\w*c s");
mau!(TT_GHI, r"ghi ch");
mau!(TT_THUA, r"th\w*a d\w*t s\w*:");
mau!(TT_THAY, r"thay d\w*i sau khi c\w*p");
mau!(CCCD_MRZ, r"[<>]{2}");

/// `SO_TU_KHOA_TRONG`
pub const SO_TU_KHOA_TRONG: usize = 2;

/// `doi_ten_gcn._loai_trang`: dòng của một trang → ("bia" | "trong" | "khac", số từ khóa mặt trong).
pub fn loai_trang(dong: &[Dong]) -> Kq<(&'static str, usize)> {
    let chu: Vec<&str> = dong.iter().map(|d| d.0.as_str()).collect();
    let chu = py::noi_tu(&khong_dau(&chu.join(" ")));
    let mut trong = 0;
    for m in [
        &TT_CAP,
        &TT_CAY,
        &TT_CONG_TRINH,
        &TT_RUNG,
        &TT_SO_DO,
        &TT_NGUON,
        &TT_GHI,
        &TT_THUA,
        &TT_THAY,
    ] {
        trong += usize::from(m.co(&chu)?);
    }
    let Some(tieu_de_re) = TIEU_DE.as_ref() else {
        return crate::loi::khong_chac("mẫu tiêu đề");
    };
    let tieu_de = dong.iter().any(|d| tieu_de_re.is_match(py::cat(&khong_dau(&d.0))));
    let mut co_ma = false;
    for (text, ..) in dong {
        if la_so_cccd(text) || khong_dau(text).contains("vao so") || CCCD_MRZ.co(text)? {
            continue;
        }
        let hoa = text.to_uppercase();
        let v = Van::moi(hoa.as_str());
        if MA_GCN.moi_cho(&v)?.iter().any(|m| !toan_khong(m.chu(2))) {
            co_ma = true;
            break;
        }
    }
    let loai = if tieu_de || (co_ma && trong < SO_TU_KHOA_TRONG) {
        "bia"
    } else if trong >= SO_TU_KHOA_TRONG {
        "trong"
    } else {
        "khac"
    };
    Ok((loai, trong))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn d(t: &str, y: f64, c: f64) -> Dong {
        (t.to_string(), 0.1, y, 0.9, y + 0.03, c)
    }

    #[test]
    fn ung_vien() {
        assert_eq!(
            ung_vien_trong_dong("Số: AA 0O305474").unwrap(),
            vec![("AA 00305474".to_string(), true)]
        );
        assert_eq!(ung_vien_trong_dong("SOU 947134").unwrap(), vec![("U 947134".to_string(), false)]);
        assert_eq!(ung_vien_trong_dong("B0 540157").unwrap(), vec![("BO 540157".to_string(), true)]);
        assert!(ung_vien_trong_dong("AA 00000000").unwrap().is_empty());
        assert!(ung_vien_trong_dong("ABC 123456").unwrap().is_empty());
        assert!(ung_vien_trong_dong("CCCD 012345678901").unwrap().is_empty());
        assert_eq!(ung_vien_trong_dong("cv300012").unwrap(), vec![("CV 300012".to_string(), false)]);
    }

    #[test]
    fn quyet_dinh_nhu_python() {
        let bia = vec![d("GIẤY CHỨNG NHẬN", 0.1, 0.99), d("AA 00305474", 0.9, 0.95)];
        let hai = vec![
            ("toan".to_string(), bia.clone()),
            ("duoi".to_string(), vec![d("AA 00305474", 0.8, 0.93)]),
        ];
        let kq = doc_ma_tu_dong(&hai, false).unwrap();
        assert_eq!((kq.ma.as_deref(), kq.can_kiem, kq.ly_do), (Some("AA 00305474"), false, ""));
        assert_eq!(kq.phieu, vec![("AA 00305474".to_string(), 2, 0.95, true)]);
        assert_eq!(kq.khung, Some([0.1, 0.9, 0.9, 0.93]));
        let mot = doc_ma_tu_dong(&[("toan".to_string(), bia)], false).unwrap();
        assert_eq!(mot.ly_do, "mot_phieu");
        let noi_dung = vec![
            d("1. Thửa đất số: 25; Tờ bản đồ số: 12", 0.2, 0.99),
            d("Diện tích: 250 m2", 0.3, 0.99),
            d("Mục đích sử dụng: Đất ở", 0.4, 0.99),
        ];
        assert_eq!(
            doc_ma_tu_dong(&[("toan".to_string(), noi_dung)], false).unwrap().ly_do,
            "trang_noi_dung"
        );
        assert_eq!(doc_ma_tu_dong(&[], true).unwrap().ly_do, "bien_the_loi");
        assert_eq!(doc_ma_tu_dong(&[], false).unwrap().ly_do, "khong_doc_duoc");
    }

    #[test]
    fn loai_trang_nhu_python() {
        assert_eq!(loai_trang(&[d("GIAY CHU'NG NHAN", 0.1, 0.9)]).unwrap().0, "bia");
        assert_eq!(loai_trang(&[d("7>>>>>>>>>>>A01020106", 0.3, 0.73)]).unwrap().0, "khac");
        assert_eq!(loai_trang(&[]).unwrap(), ("khac", 0));
        assert_eq!(loai_trang(&[d("AA 00305474", 0.9, 0.95)]).unwrap().0, "bia");
    }

    #[test]
    fn vung() {
        let (cs, kh) = cua_so_vung([0.6, 0.8, 0.7, 0.85]);
        assert!(cs.iter().zip([0.425, 0.695, 0.875, 0.955]).all(|(a, b)| (a - b).abs() < 1e-12));
        assert!(kh[0] > 0.0 && kh[2] < 1.0);
    }
}
