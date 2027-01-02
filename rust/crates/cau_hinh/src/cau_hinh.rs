//! Gốc dữ liệu, địa bàn đang chọn và cấu hình của một địa bàn (scripts/config.py). Mọi thứ nằm trong `CauHinh`, không có biến toàn cục.

use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::LazyLock;

use chrono::Local;
use loi::chu::{chuan_hoa_ten, loi_ma_phien, nfc};
use loi::ma::loi_ma_xa;
use loi::py;
use sha2::{Digest, Sha256};

use crate::duong_dan::{self, Chung, CuaDiaBan, DIA_BAN_FILE, THON_FILE, THU_MUC_DAU_VAO, tach_dia_ban};
use crate::json::{self, J, Tu};
use crate::khai_bao as kb;
use crate::loi::{Kq, Loi, tep as loi_tep};
use crate::tep;

pub const DATA_ROOT_ENV: &str = "GTDD_DATA_ROOT";
const DIA_BAN_ENV: &str = "GTDD_DIA_BAN";
const TDP_ENV: &str = "GTDD_TDP";
const KHO_BACKEND_ENV: &str = "KHO_BACKEND";
/// Gốc dự án (thư mục chứa data/templates) khi không chạy từ trong đó.
pub const GOC_ENV: &str = "BANIN_GOC";

/// config.OCR_ENGINE = 'llm', TESSERACT_ENABLED = False (22/10/2026)
pub const TU_KHOA_UBND: &str = "UBND";
pub const DIA_DANH_KY: &str = "Việt Yên";

/// Nhà cung cấp OCR (config.LLM_PROVIDERS — một mục)
pub struct NhaCungCap {
    pub ten: &'static str,
    pub may: &'static str,
    pub cong: u16,
    pub goc: &'static str,
    pub bien_khoa: &'static str,
    pub model: &'static str,
}
pub const LLM: NhaCungCap = NhaCungCap {
    ten: "combo-9router",
    may: "127.0.0.1",
    cong: 20128,
    goc: "http://127.0.0.1:20128/v1",
    bien_khoa: "NINE_ROUTER_API_KEY",
    model: "bat-lin",
};

/// Bảng trong mã, dùng khi dia_ban.json chưa khai (config.SHEET_CONVERSION, DIA_CHI_2_CAP).
const QUY_DOI_TO: [(&str, &str); 2] = [
    (
        "bac_ninh/viet_yen",
        r#"{"mac_dinh": [{"to_tu": 1, "to_den": 54, "cong": 100}, {"to_tu": 55, "to_den": 9999, "cong": 0}]}"#,
    ),
    (
        "bac_ninh/cam_ly",
        r#"{"xa_moi": "Cẩm Lý", "thon_xa_cu": {"An Đức": "Đan Hội"}, "xa_cu": [
            {"ten": "Cẩm Lý", "to_tu": 1, "to_den": 250, "cong": 0},
            {"ten": "Vũ Xá", "to_tu": 1, "to_den": 47, "cong": 129, "to_doi_thua": [130, 131, 132, 133, 134, 135, 136, 137, 138, 147]},
            {"ten": "Đan Hội", "to_tu": 1, "to_den": 74, "cong": 176, "to_doi_thua": [226, 227, 228, 230, 231, 232, 234]}]}"#,
    ),
];
/// `config.MA_XA_MAC_DINH`: Việt Yên 07777 (Walter chốt 16/12/2026).
const MA_XA_MAC_DINH: [(&str, &str); 1] = [("bac_ninh/viet_yen", "07777")];
const DIA_CHI_2_CAP: [(&str, &str); 1] = [(
    "bac_ninh/cam_ly",
    r#"{"ma_xa": "07519", "xa_moi": "Xã Cẩm Lý", "tinh_moi": "Thành phố Bắc Ninh", "xa_cu": ["Cẩm Lý", "Vũ Xá", "Đan Hội"],
        "thon_doi": {"Triệu": "An Đức", "Bưởi": "An Đức"}}"#,
)];

const TEN_TINH: [&str; 64] = [
    "Hà Nội",
    "Huế",
    "Lai Châu",
    "Điện Biên",
    "Sơn La",
    "Lạng Sơn",
    "Quảng Ninh",
    "Thanh Hóa",
    "Nghệ An",
    "Hà Tĩnh",
    "Cao Bằng",
    "Tuyên Quang",
    "Lào Cai",
    "Thái Nguyên",
    "Phú Thọ",
    "Bắc Ninh",
    "Hưng Yên",
    "Hải Phòng",
    "Ninh Bình",
    "Quảng Trị",
    "Đà Nẵng",
    "Quảng Ngãi",
    "Gia Lai",
    "Khánh Hòa",
    "Lâm Đồng",
    "Đắk Lắk",
    "Hồ Chí Minh",
    "Đồng Nai",
    "Tây Ninh",
    "Cần Thơ",
    "Vĩnh Long",
    "Đồng Tháp",
    "Cà Mau",
    "An Giang",
    "Hà Giang",
    "Yên Bái",
    "Bắc Kạn",
    "Hòa Bình",
    "Vĩnh Phúc",
    "Bắc Giang",
    "Thái Bình",
    "Hải Dương",
    "Hà Nam",
    "Nam Định",
    "Quảng Bình",
    "Thừa Thiên Huế",
    "Quảng Nam",
    "Kon Tum",
    "Bình Định",
    "Phú Yên",
    "Ninh Thuận",
    "Đắk Nông",
    "Bình Thuận",
    "Bình Phước",
    "Bình Dương",
    "Bà Rịa - Vũng Tàu",
    "Long An",
    "Tiền Giang",
    "Bến Tre",
    "Trà Vinh",
    "Hậu Giang",
    "Sóc Trăng",
    "Bạc Liêu",
    "Kiên Giang",
];
const TEN_XA: [(&str, &str); 5] = [
    ("bac_ninh/cam_ly", "Cẩm Lý"),
    ("bac_ninh/viet_yen", "Việt Yên"),
    ("bac_ninh/tu_lan", "Tự Lạn"),
    ("bac_ninh/nenh", "Nếnh"),
    ("bac_ninh/van_ha", "Vân Hà"),
];

fn bang_trong_ma(bang: &[(&str, &str)], dia_ban: &str) -> Option<J> {
    let (_, s) = bang.iter().find(|(k, _)| *k == dia_ban)?;
    json::doc(s).ok()
}

fn ten_tinh_chuan(ma: &str) -> Option<&'static str> {
    static KHOA: LazyLock<HashMap<String, &str>> = LazyLock::new(|| TEN_TINH.iter().map(|t| (chuan_hoa_ten(t), *t)).collect());
    KHOA.get(ma).copied()
}

/// Loại bản đóng gói theo PHIEN_BAN.txt ở gốc dự án.
#[derive(Debug, Clone, Copy, Default)]
pub struct Ban {
    pub phat_hanh: bool,
    pub chi_ra_soat: bool,
    pub chi_doi_ten: bool,
    pub khong_kem_ocr: bool,
    pub khong_ocr: bool,
}

impl Ban {
    fn doc(goc: &Path) -> Ban {
        let f = goc.join("PHIEN_BAN.txt");
        let Some(chu) = f.is_file().then(|| fs::read_to_string(&f).unwrap_or_default()) else {
            return Ban::default();
        };
        let khong_kem_ocr = chu.contains("OCR: không kèm trên máy");
        Ban {
            phat_hanh: true,
            chi_ra_soat: chu.contains("Bản: chỉ Rà soát OCR"),
            chi_doi_ten: chu.contains("Bản: chỉ Đổi tên theo mã GCN"),
            khong_kem_ocr,
            khong_ocr: khong_kem_ocr || chu.contains("Bản: không chạy OCR"),
        }
    }
}

/// Cấu hình của một lượt chạy.
#[derive(Debug, Clone)]
pub struct CauHinh {
    /// PROJECT_ROOT
    pub goc_du_an: PathBuf,
    /// DATA_ROOT: gốc cây data/ đang dùng
    pub goc_du_lieu: PathBuf,
    /// MAU_ROOT: gốc chứa data/templates
    pub goc_mau: PathBuf,
    /// Địa bàn đang chọn
    pub dia_ban: Option<String>,
    pub ban: Ban,
    /// .secrets/khoa_api.env: bổ sung biến môi trường còn thiếu
    khoa_api: HashMap<String, String>,
}

/// Gốc dự án: biến BANIN_GOC; không có thì thư mục gần nhất chứa data/templates, tính từ thư mục đang chạy rồi từ file chạy.
pub fn tim_goc() -> Kq<PathBuf> {
    if let Some(g) = std::env::var_os(GOC_ENV).filter(|g| !g.is_empty()) {
        return Ok(tep::that(Path::new(&g)));
    }
    for bat_dau in [std::env::current_dir(), std::env::current_exe()].into_iter().flatten() {
        if let Some(g) = bat_dau.ancestors().find(|g| g.join("data").join("templates").is_dir()) {
            return Ok(tep::that(g));
        }
    }
    Err(Loi::Dung(format!(
        "✗ Không thấy thư mục dự án (thư mục chứa data/templates) — chạy trong thư mục đó hoặc đặt biến {GOC_ENV}."
    )))
}

/// `load_local_secrets`: TEN=giá_trị mỗi dòng
fn doc_khoa_api(f: &Path) -> HashMap<String, String> {
    let chu = fs::read_to_string(f).unwrap_or_default();
    let mut ra = HashMap::new();
    for dong in py::cac_dong(&chu).map(py::cat).filter(|d| !d.starts_with('#')) {
        if let Some((ten, v)) = dong.split_once('=') {
            let (ten, v) = (py::cat(ten), py::cat(v).trim_matches('"').trim_matches('\''));
            if !ten.is_empty() && !v.is_empty() && !ra.contains_key(ten) {
                ra.insert(ten.to_string(), v.to_string());
            }
        }
    }
    ra
}

impl CauHinh {
    /// Như lúc nạp config.py: gốc dự án, khóa API, GTDD_DATA_ROOT, địa bàn trong data/cau_hinh.json.
    pub fn nap() -> Kq<CauHinh> {
        let goc = tim_goc()?;
        let mut c = CauHinh {
            khoa_api: doc_khoa_api(&goc.join(".secrets").join("khoa_api.env")),
            ban: Ban::doc(&goc),
            goc_du_lieu: goc.clone(),
            goc_mau: goc.clone(),
            goc_du_an: goc,
            dia_ban: None,
        };
        if let Some(g) = c.bien(DATA_ROOT_ENV) {
            c.goc_du_lieu = tep::path(&g);
        }
        let db = c.chon_dia_ban(&c.goc_du_lieu)?;
        c.dat_dia_ban(db.as_deref())?;
        Ok(c)
    }

    /// Biến môi trường (không rỗng), thiếu thì .secrets/khoa_api.env.
    pub fn bien(&self, ten: &str) -> Option<String> {
        let v = std::env::var_os(ten).map(|v| v.to_string_lossy().into_owned());
        v.filter(|v| !v.is_empty()).or_else(|| self.khoa_api.get(ten).cloned())
    }

    /// `dat_dia_ban` (gốc dữ liệu giữ nguyên)
    pub fn dat_dia_ban(&mut self, dia_ban: Option<&str>) -> Kq<()> {
        self.dia_ban = match dia_ban.filter(|d| !d.is_empty()) {
            Some(d) => {
                let (t, p) = tach_dia_ban(d)?;
                Some(format!("{t}/{p}"))
            }
            None => None,
        };
        Ok(())
    }

    pub fn duong_chung(&self) -> Chung {
        duong_dan::chung(&self.goc_du_lieu, &self.goc_mau)
    }

    /// `can_dia_ban`: đường dẫn của địa bàn đang chọn; chưa chọn → SystemExit cùng câu
    pub fn can_dia_ban(&self) -> Kq<CuaDiaBan> {
        if let Some(db) = &self.dia_ban {
            return duong_dan::cua_dia_ban(&self.goc_du_lieu, db);
        }
        let co = self.liet_ke_dia_ban(&self.goc_du_an);
        let co = if co.is_empty() { "chưa có".to_string() } else { py::repr_ds(&co) };
        Err(Loi::Dung(format!(
            "✗ Chưa chọn địa bàn: thêm --dia-ban <tinh>/<phuong> (ví dụ bac_ninh/viet_yen), đặt biến GTDD_DIA_BAN, hoặc chọn ở ô Địa bàn làm \
             việc đầu trang của giao diện (ghi vào data/{}). Địa bàn đã có: {co}",
            duong_dan::CAU_HINH_FILE_NAME
        )))
    }

    fn cau_hinh_file(root: &Path) -> PathBuf {
        root.join("data").join(duong_dan::CAU_HINH_FILE_NAME)
    }

    /// `liet_ke_dia_ban`
    pub fn liet_ke_dia_ban(&self, root: &Path) -> Vec<String> {
        let la_dia_ban = |p: &Path| p.is_dir() && (p.join("dau_vao").is_dir() || self.ban.chi_ra_soat && p.join("dot").is_dir());
        let mut ra = Vec::new();
        for tinh in tep::con_xep(&root.join("data")).unwrap_or_default() {
            let ten = tep::ten(&tinh);
            if !tinh.is_dir() || ten.starts_with('_') || ten == "templates" || ten == "chuan" {
                continue;
            }
            for phuong in tep::con_xep(&tinh).unwrap_or_default() {
                if la_dia_ban(&phuong) {
                    ra.push(format!("{ten}/{}", tep::ten(&phuong)));
                }
            }
        }
        ra
    }

    /// `chon_dia_ban`: GTDD_DIA_BAN > data/cau_hinh.json > None
    pub fn chon_dia_ban(&self, root: &Path) -> Kq<Option<String>> {
        if let Some(d) = self.bien(DIA_BAN_ENV) {
            return Ok(Some(py::cat(&d).to_string()));
        }
        let Some(j) = tep::json(&Self::cau_hinh_file(root)) else {
            return Ok(None);
        };
        match (&j, j.lay("dia_ban").filter(|v| v.co())) {
            (J::Tu(_), None) => Ok(None),
            (J::Tu(_), Some(J::Chu(s))) => Ok(Some(py::cat(s).to_string()).filter(|s| !s.is_empty())),
            _ => Err(Loi::GiaTri(format!("data/{} không đúng dạng", duong_dan::CAU_HINH_FILE_NAME))),
        }
    }

    /// `chon_tdp`: GTDD_TDP > data/cau_hinh.json["tdp"][địa bàn] > ''
    pub fn chon_tdp(&self, dia_ban: &str, root: &Path) -> String {
        if let Some(t) = self.bien(TDP_ENV) {
            return nfc(&t);
        }
        let j = tep::json(&Self::cau_hinh_file(root));
        let v = j.as_ref().and_then(|j| j.lay("tdp")).and_then(|t| t.lay(dia_ban));
        v.filter(|v| **v != J::Rong).map_or_else(String::new, |v| nfc(&v.str()))
    }

    /// Đọc-sửa-ghi data/cau_hinh.json; file thiếu / hỏng coi như {}.
    fn sua_cau_hinh(root: &Path, ham: impl FnOnce(&mut Tu)) -> Kq<()> {
        let f = Self::cau_hinh_file(root);
        let mut d = match tep::json(&f) {
            Some(J::Tu(t)) => t,
            None => Tu::default(),
            Some(_) => return Err(Loi::GiaTri(format!("data/{} không đúng dạng", duong_dan::CAU_HINH_FILE_NAME))),
        };
        ham(&mut d);
        tep::ghi_json(&f, &J::Tu(d), 1)
    }

    /// `d[khoa][dia_ban] = v`, d[khoa] không phải dict thì dựng lại
    fn dat_theo_dia_ban(d: &mut Tu, khoa: &str, dia_ban: &str, v: J) {
        let mut m = d.lay(khoa).and_then(J::tu).cloned().unwrap_or_default();
        m.dat(dia_ban, v);
        d.dat(khoa, m);
    }

    pub fn luu_tdp(dia_ban: &str, tdp: &str, root: &Path) -> Kq<()> {
        Self::sua_cau_hinh(root, |d| Self::dat_theo_dia_ban(d, "tdp", dia_ban, J::Chu(nfc(tdp))))
    }

    pub fn luu_dia_ban(dia_ban: &str, root: &Path) -> Kq<()> {
        Self::sua_cau_hinh(root, |d| d.dat("dia_ban", dia_ban))
    }

    pub fn luu_ten_dia_ban(dia_ban: &str, tinh: &str, phuong: &str, root: &Path) -> Kq<()> {
        let v = J::from(vec![tinh, phuong]);
        Self::sua_cau_hinh(root, |d| Self::dat_theo_dia_ban(d, "ten_dia_ban", dia_ban, v))
    }

    // ------------------------------------------------------------ cấu hình của một địa bàn
    /// `_tep_dia_ban`: None = địa bàn đang chọn; không xác định được → None
    fn tep_dia_ban(&self, dia_ban: Option<&str>) -> Option<PathBuf> {
        let db = dia_ban.filter(|d| !d.is_empty()).or(self.dia_ban.as_deref())?;
        duong_dan::cua_dia_ban(&self.goc_du_lieu, db).ok().map(|d| d.dia_ban)
    }

    fn khoa_dia_ban(&self, khoa: &str, dia_ban: Option<&str>, dia_ban_path: Option<&Path>) -> Option<J> {
        let f = dia_ban_path.map(Path::to_path_buf).or_else(|| self.tep_dia_ban(dia_ban))?;
        kb::doc_dia_ban(&f).lay(khoa).cloned()
    }

    fn bang(&self, khoa: &str, trong_ma: &[(&str, &str)], dia_ban: Option<&str>, dia_ban_path: Option<&Path>) -> Option<J> {
        let v = self.khoa_dia_ban(khoa, dia_ban, dia_ban_path);
        v.filter(|v| v.tu().is_some()).or_else(|| {
            let db = dia_ban.filter(|d| !d.is_empty()).or(self.dia_ban.as_deref())?;
            bang_trong_ma(trong_ma, db)
        })
    }

    /// `quy_doi_to`: dia_ban.json "quy_doi_to" (kể cả {}) → bảng trong mã → None
    pub fn quy_doi_to(&self, dia_ban: Option<&str>, dia_ban_path: Option<&Path>) -> Option<J> {
        self.bang("quy_doi_to", &QUY_DOI_TO, dia_ban, dia_ban_path)
    }

    /// `dia_chi_2_cap`
    pub fn dia_chi_2_cap(&self, dia_ban: Option<&str>, dia_ban_path: Option<&Path>) -> Option<J> {
        self.bang("dia_chi_2_cap", &DIA_CHI_2_CAP, dia_ban, dia_ban_path)
    }

    /// `doc_ma_xa`
    pub fn doc_ma_xa(&self, dia_ban_path: Option<&Path>, dia_ban: Option<&str>) -> String {
        let f = dia_ban_path.map(Path::to_path_buf).or_else(|| self.tep_dia_ban(None));
        let s = f.map(|f| J::str_hoac(kb::doc_dia_ban(&f).lay("ma_xa"))).unwrap_or_default();
        let s = py::cat(&s);
        if !s.is_empty() && loi_ma_xa(s).is_empty() {
            return s.to_string();
        }
        let db = dia_ban.filter(|d| !d.is_empty()).or(self.dia_ban.as_deref()).unwrap_or_default();
        let ma = J::str_hoac(bang_trong_ma(&DIA_CHI_2_CAP, db).as_ref().and_then(|d| d.lay("ma_xa")));
        if ma.is_empty() {
            MA_XA_MAC_DINH.iter().find(|(k, _)| *k == db).map_or(ma, |(_, v)| v.to_string())
        } else {
            ma
        }
    }

    /// `ten_dia_ban`: tên có dấu nhớ trong data/cau_hinh.json
    pub fn ten_dia_ban(root: &Path) -> Vec<(String, (String, String))> {
        let j = tep::json(&Self::cau_hinh_file(root));
        let m = j.as_ref().and_then(|j| j.lay("ten_dia_ban")).and_then(J::tu);
        let mot = |(k, v): &(String, J)| match v.ds() {
            Some([a, b]) => Some((k.clone(), (a.str(), b.str()))),
            _ => None,
        };
        m.map(|m| m.0.iter().filter_map(mot).collect()).unwrap_or_default()
    }

    /// `ten_co_dau`: (tỉnh, phường) để hiện
    pub fn ten_co_dau(&self, dia_ban: &str, root: Option<&Path>) -> (String, String) {
        let f = root.and_then(|r| duong_dan::cua_dia_ban(r, dia_ban).ok()).map(|d| d.dia_ban);
        if let Some(J::Ds(ds)) = self.khoa_dia_ban("ten", Some(dia_ban), f.as_deref())
            && let [J::Chu(a), J::Chu(b)] = &ds[..]
            && !py::cat(a).is_empty()
            && !py::cat(b).is_empty()
        {
            return (a.clone(), b.clone());
        }
        let nho = Self::ten_dia_ban(root.unwrap_or(&self.goc_du_lieu));
        if let Some((_, t)) = nho.into_iter().find(|(k, _)| k == dia_ban) {
            return t;
        }
        let (tinh, xa) = dia_ban.split_once('/').unwrap_or((dia_ban, ""));
        let xa = TEN_XA.iter().find(|(k, _)| *k == dia_ban).map_or(xa, |(_, t)| t);
        (ten_tinh_chuan(tinh).unwrap_or(tinh).to_string(), xa.to_string())
    }

    /// `bo_ban_do_mac_dinh`: (mã, tên hiển thị)
    pub fn bo_ban_do_mac_dinh(&self, dia_ban: Option<&str>, root: Option<&Path>) -> Kq<(String, String)> {
        let db = match dia_ban.filter(|d| !d.is_empty()) {
            Some(d) => d.to_string(),
            None => {
                self.can_dia_ban()?;
                self.dia_ban.clone().unwrap_or_default()
            }
        };
        Ok((tach_dia_ban(&db)?.1, self.ten_co_dau(&db, root).1))
    }

    fn cap_trong(&self, dia_ban: &str, khoa: &str, cac_cap: &[&'static str]) -> &'static str {
        self.cap_trong_tep(dia_ban, khoa, cac_cap, None)
    }

    fn cap_trong_tep(&self, dia_ban: &str, khoa: &str, cac_cap: &[&'static str], tep: Option<&Path>) -> &'static str {
        let d = self.dia_chi_2_cap(Some(dia_ban), tep);
        kb::cap_dau(&J::str_hoac(d.as_ref().and_then(|d| d.lay(khoa))), cac_cap)
    }

    /// `cap_xa`: 'Xã' / 'Phường' / 'Đặc khu' / ''
    pub fn cap_xa(&self, dia_ban: &str) -> &'static str {
        if dia_ban.is_empty() {
            return "";
        }
        self.cap_trong(dia_ban, "xa_moi", &kb::CAP_XA)
    }

    /// `cap_xa` đọc dia_ban.json ở đường dẫn cho sẵn (cây dữ liệu không phải gốc đang chọn, vd day-len --goc) —
    /// `config.commune_level_name(dia_ban, locality_path)`.
    pub fn cap_xa_tu_tep(&self, dia_ban: &str, tep: &Path) -> &'static str {
        if dia_ban.is_empty() {
            return "";
        }
        self.cap_trong_tep(dia_ban, "xa_moi", &kb::CAP_XA, Some(tep))
    }

    /// `cap_tinh`: 'Thành phố' / 'Tỉnh' / ''
    pub fn cap_tinh(&self, dia_ban: &str) -> &'static str {
        let tinh = dia_ban.split('/').next().unwrap_or_default();
        if tinh.is_empty() {
            return "";
        }
        let mut ung = vec![dia_ban.to_string()];
        let mut cung: Vec<String> = DIA_CHI_2_CAP.iter().map(|(k, _)| k.to_string()).collect();
        cung.extend(self.liet_ke_dia_ban(&self.goc_du_lieu));
        ung.extend(cung.into_iter().filter(|k| k.split('/').next() == Some(tinh)));
        ung.iter()
            .map(|k| self.cap_trong(k, "tinh_moi", &kb::CAP_TINH))
            .find(|c| !c.is_empty())
            .unwrap_or_default()
    }

    /// `cau_hinh_app`: cấu hình một địa bàn cho app điện thoại
    pub fn cau_hinh_app(&self, dia_ban: &str, root: Option<&Path>) -> Kq<J> {
        let (t, p) = tach_dia_ban(dia_ban)?;
        let goc = root.unwrap_or(&self.goc_du_lieu).join("data").join(t).join(p);
        let (f_db, f_thon) = (goc.join(DIA_BAN_FILE), goc.join(THON_FILE));
        let dc = self.dia_chi_2_cap(Some(dia_ban), Some(&f_db)).unwrap_or_default();
        let (tinh, xa) = self.ten_co_dau(dia_ban, root);
        let chu = |k: &str| dc.lay(k).filter(|v| **v != J::Rong).map_or_else(String::new, |v| nfc(&v.str()));
        let xa_cu = dc.lay("xa_cu").and_then(J::ds).unwrap_or_default();
        let xa_cu: Vec<String> = xa_cu
            .iter()
            .filter_map(J::chu)
            .filter(|x| !py::cat(x).is_empty())
            .map(nfc)
            .collect();
        let mut doi = Tu::default();
        for (k, v) in dc.lay("thon_doi").and_then(J::tu).map(|t| &t.0[..]).unwrap_or_default() {
            doi.dat(&nfc(k), v.clone());
        }
        let mut ra = Tu::default();
        ra.dat("ma", dia_ban);
        ra.dat("tinh", tinh);
        ra.dat("xa", xa);
        ra.dat("cap_xa", kb::cap_dau(&chu("xa_moi"), &kb::CAP_XA));
        ra.dat("ma_xa", self.doc_ma_xa(Some(&f_db), Some(dia_ban)));
        ra.dat("xa_moi", chu("xa_moi"));
        ra.dat("tinh_moi", chu("tinh_moi"));
        ra.dat("xa_cu", xa_cu);
        ra.dat("thon", kb::doc_thon(&f_thon));
        ra.dat("to_ban_do", kb::nhom_json(&kb::doc_to_thon(&f_thon)));
        ra.dat("thon_cu", kb::thon_cu_json(&kb::doc_thon_cu(&f_thon)));
        ra.dat("thon_doi", doi);
        ra.dat("quy_doi_to", self.quy_doi_to(Some(dia_ban), Some(&f_db)));
        Ok(J::Tu(ra))
    }

    /// `cau_hinh_app_tat_ca`
    pub fn cau_hinh_app_tat_ca(&self, root: Option<&Path>, dia_ban: Option<&str>) -> Kq<J> {
        let root = root.unwrap_or(&self.goc_du_lieu);
        let dia_ban = dia_ban.filter(|d| !d.is_empty());
        let ds = dia_ban.map_or_else(|| self.liet_ke_dia_ban(root), |d| vec![d.to_string()]);
        let dang = dia_ban.map_or_else(|| self.chon_dia_ban(root), |d| Ok(Some(d.to_string())))?;
        let mut ra = Tu::default();
        ra.dat("phien_ban", 1_i64);
        ra.dat("tao_luc", Local::now().format("%Y-%m-%dT%H:%M:%S").to_string());
        ra.dat("dang_lam", dang);
        ra.dat(
            "dia_ban",
            ds.iter().map(|d| self.cau_hinh_app(d, Some(root))).collect::<Kq<Vec<_>>>()?,
        );
        Ok(J::Tu(ra))
    }

    /// `tao_dia_ban`: tạo cây data/<tỉnh>/<phường>/dau_vao/… → 'tinh/phuong'
    pub fn tao_dia_ban(tinh: &str, phuong: &str, root: &Path, ma_xa: &str, ma_tinh: Option<&str>) -> Kq<String> {
        let co_dau = (py::noi_tu(&py::nfc(tinh)), py::noi_tu(&py::nfc(phuong)));
        let tinh = ma_tinh
            .filter(|m| !m.is_empty())
            .map_or_else(|| chuan_hoa_ten(tinh), str::to_string);
        let phuong = chuan_hoa_ten(phuong);
        if tinh.is_empty() || phuong.is_empty() {
            return Err(Loi::GiaTri("Tên tỉnh/phường không được rỗng".to_string()));
        }
        let ma_xa = py::cat(ma_xa);
        if !ma_xa.is_empty() && !loi_ma_xa(ma_xa).is_empty() {
            return Err(Loi::GiaTri(loi_ma_xa(ma_xa)));
        }
        let dia_ban = format!("{tinh}/{phuong}");
        let dd = duong_dan::cua_dia_ban(root, &dia_ban)?;
        tao_dau_vao(&dd)?;
        if !ma_xa.is_empty() {
            kb::luu_ma_xa(ma_xa, &dd.dia_ban)?;
        }
        let rd = dd.dir.join("README.md");
        if !rd.exists() {
            let chu = format!(
                "# Địa bàn {tinh}/{phuong}\n\n- `dau_vao/`: Excel TDP, PDF quét (`ho_so_quet/<đơn vị>/<Mã>/`), bản đồ DGN, đơn đã ký — thứ duy \
                 nhất tự đặt vào.\n- `ban_do/`, `theo_doi/`, `dot/<mã phiên>/`: chương trình sinh ra.\n"
            );
            fs::write(&rd, tep::chu_tep(&chu)).map_err(loi_tep(&rd))?;
        }
        if co_dau != (tinh, phuong) {
            Self::luu_ten_dia_ban(&dia_ban, &co_dau.0, &co_dau.1, root)?;
        }
        Ok(dia_ban)
    }

    /// `nap_cau_hinh_goi`: chép cấu hình địa bàn kèm gói vào data/ → [(địa bàn, [file đã ghi])]
    pub fn nap_cau_hinh_goi(goi_root: &Path, data_root: &Path) -> Kq<Vec<(String, Vec<String>)>> {
        let goc = goi_root.join("cau_hinh_dia_ban");
        let mut ra = Vec::new();
        for tinh in tep::con_xep(&goc).unwrap_or_default().into_iter().filter(|p| p.is_dir()) {
            for xa in tep::con_xep(&tinh).unwrap_or_default().into_iter().filter(|p| p.is_dir()) {
                let dia_ban = format!("{}/{}", tep::ten(&tinh), tep::ten(&xa));
                if let Ok(dd) = duong_dan::cua_dia_ban(data_root, &dia_ban) {
                    ra.push((dia_ban, chep_cau_hinh(&xa, &dd)?));
                }
            }
        }
        Ok(ra)
    }

    /// `cau_khai_dia_ban`: mệnh đề chỉ cách khai một mục cấu hình địa bàn
    pub fn cau_khai_dia_ban(&self, muc: &str) -> String {
        self.cau_khai_dia_ban_cap(muc, "")
    }

    /// Như `cau_khai_dia_ban`, chữ thôn theo cấp địa bàn (#1677 — `config.declared_locality_sentence(muc, cap)`)
    pub fn cau_khai_dia_ban_cap(&self, muc: &str, cap_xa: &str) -> String {
        let t = loi::thon::chu_thon(cap_xa);
        let viec = match muc {
            "thon" => format!("khai danh sách {t}"),
            "to" => format!("gán tờ bản đồ cho từng {t}"),
            "thon_cu" => format!("khai thôn cũ cho từng {t}"),
            "ma_xa" => "khai mã xã".to_string(),
            _ => "tạo địa bàn".to_string(),
        };
        match (self.ban.phat_hanh, muc) {
            (false, _) => format!("{viec} ở trang Quản trị"),
            (true, "dia_ban") => "nhờ quản trị viên gửi bản cài có kèm địa bàn".to_string(),
            _ => format!("nhờ quản trị viên {viec} rồi gửi lại bản cài"),
        }
    }

    // ------------------------------------------------------------ đầu mỗi lệnh
    /// `loi_kho_drive_da_go`
    pub fn loi_kho_drive_da_go(&self) -> String {
        let cau = |cho: &str, cach: &str| {
            format!(
                "Chế độ kho Drive (GTDD) đã gỡ khỏi phần mềm ngày 22/11/2026 mà máy này còn đặt {cho} — chưa chạy gì. Dữ liệu vẫn nguyên trên \
                 Google Drive của tài khoản kho (thư mục GTDD). Về chế độ máy: {cach} (phần mềm không tự sửa), chép dữ liệu địa bàn từ Drive về \
                 data/<tỉnh>/<xã>/ rồi chạy lại — docs/kho-drive.md."
            )
        };
        if self.ban.chi_ra_soat || self.ban.chi_doi_ten {
            return String::new();
        }
        let gon = |s: &str| py::cat(s).to_lowercase();
        let bien = gon(&self.bien(KHO_BACKEND_ENV).unwrap_or_default());
        if bien == "drive" {
            return cau(
                &format!("biến môi trường {KHO_BACKEND_ENV}=drive"),
                &format!("xóa biến {KHO_BACKEND_ENV}"),
            );
        }
        let j = tep::json(&Self::cau_hinh_file(&self.goc_du_lieu));
        if bien.is_empty() && gon(&J::str_hoac(j.as_ref().and_then(|j| j.lay("kho")))) == "drive" {
            return cau(
                "\"kho\": \"drive\" trong data/cau_hinh.json",
                "xóa dòng \"kho\" trong data/cau_hinh.json",
            );
        }
        String::new()
    }

    /// `chan_kho_drive_da_go`
    pub fn chan_kho_drive_da_go(&self) -> Kq<()> {
        let loi = self.loi_kho_drive_da_go();
        if self.bien(DATA_ROOT_ENV).is_none() && !loi.is_empty() {
            return Err(Loi::Dung(format!("✗ {loi}")));
        }
        Ok(())
    }

    /// `ap_dung_dia_ban`: gọi đầu mỗi lệnh — kiểm mã phiên, chọn địa bàn theo --dia-ban / mặc định.
    pub fn ap_dung_dia_ban(&mut self, dia_ban: Option<&str>, ma_phien: Option<&str>) -> Kq<CuaDiaBan> {
        self.chan_kho_drive_da_go()?;
        if let Some(loi) = ma_phien.map(loi_ma_phien).filter(|l| !l.is_empty()) {
            return Err(Loi::Dung(format!("✗ --dot: {loi}")));
        }
        let db = match dia_ban.filter(|d| !d.is_empty()) {
            Some(d) => Some(d.to_string()),
            None => self.chon_dia_ban(&self.goc_du_lieu)?,
        };
        if db.as_deref().is_some_and(|d| !d.is_empty()) {
            self.dat_dia_ban(db.as_deref())?;
        }
        self.can_dia_ban()
    }

    // ------------------------------------------------------------ công cụ ngoài
    pub fn tessdata(&self) -> PathBuf {
        self.goc_du_an.join("tools").join("tessdata")
    }
}

/// Biến thử: `1` = coi như máy chưa cài LibreOffice (bộ so tests/so_buoc chạy bản Python với `config.find_libreoffice → None`).
pub const KHONG_LIBREOFFICE_ENV: &str = "BANIN_KHONG_LIBREOFFICE";

/// `find_libreoffice`
pub fn find_libreoffice() -> Option<PathBuf> {
    // bộ so tests/so_buoc: như máy không cài LibreOffice (bản Python: chay_py.py thay config.find_libreoffice)
    if std::env::var_os("BANIN_KHONG_LIBREOFFICE").is_some_and(|v| v == "1") {
        return None;
    }
    let cac = [
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        "/usr/bin/soffice",
    ];
    cac.iter().map(|p| tep::path(p)).find(|p| p.exists())
}

fn tao_dau_vao(dd: &CuaDiaBan) -> Kq<()> {
    for ten in THU_MUC_DAU_VAO {
        let p = dd.input.join(ten);
        fs::create_dir_all(&p).map_err(loi_tep(&p))?;
    }
    Ok(())
}

/// Chép dia_ban.json / thon.json của gói: cùng bản gói mà máy đã sửa thì giữ bản trên máy.
fn chep_cau_hinh(xa: &Path, dd: &CuaDiaBan) -> Kq<Vec<String>> {
    tao_dau_vao(dd)?;
    let tep_nho = dd.dir.join(".cau_hinh_goi.json");
    let cu_nho = match tep::json(&tep_nho) {
        Some(J::Tu(t)) => t,
        _ => Tu::default(),
    };
    let mut nho = cu_nho.clone();
    let mut ghi = Vec::new();
    for (ten, dich) in [(DIA_BAN_FILE, &dd.dia_ban), (THON_FILE, &dd.thon)] {
        let nguon = xa.join(ten);
        if !nguon.is_file() {
            continue;
        }
        let moi = fs::read(&nguon).map_err(loi_tep(&nguon))?;
        let bam: String = Sha256::digest(&moi).iter().map(|b| format!("{b:02x}")).collect();
        let cu = fs::read(dich).ok();
        let may_da_sua = cu.is_some() && nho.lay(ten).and_then(J::chu) == Some(&bam);
        if cu.as_ref() != Some(&moi) && !may_da_sua {
            tep::ghi_byte(dich, &moi)?;
            ghi.push(ten.to_string());
        }
        nho.dat(ten, bam);
    }
    if nho != cu_nho {
        let chu = json::ghi(&J::Tu(nho), Some(1), false);
        fs::write(&tep_nho, tep::chu_tep(&chu)).map_err(loi_tep(&tep_nho))?;
    }
    for t in kb::doc_thon(&dd.thon) {
        let p = dd.input_ho_so.join(t);
        fs::create_dir_all(&p).map_err(loi_tep(&p))?;
    }
    Ok(ghi)
}

// ---------------------------------------------------------------- dọn file
/// `don_sao_luu`: giữ `giu` bản mới nhất + mỗi ngày một bản của `ngay` ngày gần nhất → số file đã xóa
pub fn don_sao_luu(thu_muc: &Path, giu: usize, duoi: &str, ngay: usize) -> usize {
    let mut ds = Vec::new();
    for f in tep::con(thu_muc).unwrap_or_default() {
        if tep::co_duoi(&tep::ten(&f), duoi) {
            let Ok(m) = fs::metadata(&f) else {
                return 0;
            };
            ds.push((tep::gio_sua_ns(&m), m.modified().unwrap_or(std::time::UNIX_EPOCH), f));
        }
    }
    if giu == 0 {
        return 0;
    }
    ds.sort_by_key(|x| x.0);
    let mut cuoi_ngay: Vec<(chrono::NaiveDate, usize)> = Vec::new();
    for (i, (_, t, _)) in ds.iter().enumerate() {
        let d = tep::gio_may(*t).date_naive();
        match cuoi_ngay.iter_mut().find(|(x, _)| *x == d) {
            Some(x) => x.1 = i,
            None => cuoi_ngay.push((d, i)),
        }
    }
    let giu_ngay: Vec<usize> = cuoi_ngay.iter().rev().take(ngay).map(|x| x.1).collect();
    let moi = ds.len().saturating_sub(giu);
    let bo = ds.iter().enumerate().filter(|(i, _)| *i < moi && !giu_ngay.contains(i));
    bo.filter(|(_, (_, _, f))| fs::remove_file(f).is_ok()).count()
}

/// `don_thu_muc_tam_sot`: thư mục tạm gtdd_anh_* / gtdd_don_* cũ hơn `giay` giây → số đã xóa
pub fn don_thu_muc_tam_sot(thu_muc: &Path, giay: u64) -> usize {
    let mut da_xoa = 0;
    for p in tep::con(thu_muc).unwrap_or_default() {
        let ten = tep::ten(&p);
        if !ten.starts_with("gtdd_anh_") && !ten.starts_with("gtdd_don_") {
            continue;
        }
        let Ok(m) = fs::symlink_metadata(&p) else {
            continue;
        };
        let cu = m.modified().is_ok_and(|t| t.elapsed().is_ok_and(|d| d.as_secs() >= giay));
        if m.is_dir() && cu {
            let _ = fs::remove_dir_all(&p);
            da_xoa += usize::from(!p.exists());
        }
    }
    da_xoa
}
