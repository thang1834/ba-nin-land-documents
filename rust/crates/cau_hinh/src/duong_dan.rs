//! Cây dữ liệu: mọi thư mục / file của dự án, của một địa bàn, của một phiên, của một bộ bản đồ (config.duong_dan, thu_muc_dot…).

use std::path::{Path, PathBuf};

use loi::chu::{chuan_hoa_ten, loi_ma_phien, nfc};

use crate::json::repr_chu;
use crate::loi::{Kq, Loi};
use crate::phien;

pub const THEO_DOI_FILE: &str = "THEO_DOI_GCN.xlsx";
pub const PHAN_LOAI_FILE: &str = "PHAN_LOAI_DAT.xlsx";
/// phan_loai/theo_thon/<thôn> phân loại đất.xlsx — Bước 1 --tach-theo-thon
pub const PHAN_LOAI_THEO_THON: &str = "theo_thon";
pub const PHAN_LOAI_THEO_THON_CU: &str = "theo_thon_cu";
pub const BAN_DO_NHAT_KY_FILE: &str = "nhat_ky_quy_chu.xlsx";
pub const BAO_CAO_NGAY_FILE: &str = "BAO_CAO_CONG_VIEC.xlsx";
pub const THON_FILE: &str = "thon.json";
pub const DIA_BAN_FILE: &str = "dia_ban.json";
pub const BAN_DO_BO_FILE: &str = "bo_ban_do.json";
pub const CAU_HINH_FILE_NAME: &str = "cau_hinh.json";
pub const THU_MUC_DAU_VAO: [&str; 4] = ["excel", "ho_so_quet", "ban_do", "bieu_mau_da_ky"];

/// struct các đường dẫn + tên khóa của bản Python.
macro_rules! bang_duong {
    ($(#[$m:meta])* $ten:ident { $($f:ident = $khoa:literal),* $(,)? }) => {
        $(#[$m])*
        #[derive(Debug, Clone)]
        pub struct $ten { $(pub $f: PathBuf),* }
        impl $ten {
            /// (khóa của bản Python, đường dẫn)
            pub fn cac(&self) -> Vec<(&'static str, &Path)> {
                vec![$(($khoa, self.$f.as_path())),*]
            }
        }
    };
}

bang_duong!(
    /// Đường dẫn không theo địa bàn.
    Chung {
        data = "DATA_DIR",
        cau_hinh_file = "CAU_HINH_FILE",
        templates = "TEMPLATES_DIR",
        templates_word = "TEMPLATES_WORD",
        templates_excel = "TEMPLATES_EXCEL",
        templates_reference = "TEMPLATES_REFERENCE",
        chuan = "CHUAN_DIR",
        he_thong = "HE_THONG_DIR",
        he_thong_log_ui = "HE_THONG_LOG_UI",
        he_thong_tinh_trang = "HE_THONG_TINH_TRANG",
        he_thong_ban_do = "HE_THONG_BAN_DO",
        he_thong_tiep_nhan = "HE_THONG_TIEP_NHAN",
        land_codes = "LAND_CODES_JSON",
        tdp_sap_nhap = "TDP_SAP_NHAP_XLSX",
        dia_chi_2_cap = "DIA_CHI_2_CAP_XLSX",
        word_dat_o = "WORD_DAT_O",
        word_nn_1_thua = "WORD_NN_1_THUA",
        word_nn_nhieu_thua = "WORD_NN_NHIEU_THUA",
        excel_ocr_template = "EXCEL_OCR_TEMPLATE",
        bo_chuan = "BO_CHUAN_JSON",
    }
);

bang_duong!(
    /// Đường dẫn của một địa bàn (data/<tỉnh>/<phường>/…).
    CuaDiaBan {
        dir = "DIA_BAN_DIR",
        input = "INPUT_DIR",
        input_excel = "INPUT_EXCEL",
        input_ho_so = "INPUT_HO_SO",
        input_ban_do = "INPUT_BAN_DO",
        input_bieu_mau_da_ky = "INPUT_BIEU_MAU_DA_KY",
        ban_do = "BAN_DO_DIR",
        ban_do_bo = "BAN_DO_BO",
        ban_do_backup = "BAN_DO_BACKUP",
        ban_do_nhat_ky = "BAN_DO_NHAT_KY",
        theo_doi_dir = "THEO_DOI_DIR",
        theo_doi = "THEO_DOI_PATH",
        theo_doi_backup = "THEO_DOI_BACKUP",
        dot = "DOT_DIR",
        bao_cao_ngay_dir = "BAO_CAO_NGAY_DIR",
        bao_cao_ngay = "BAO_CAO_NGAY_PATH",
        thon = "THON_PATH",
        dia_ban = "DIA_BAN_PATH",
        bao_cao_ocr = "BAO_CAO_OCR_DIR",
        tiep_nhan = "TIEP_NHAN_DIR",
        nhap_don = "NHAP_DON_DIR",
    }
);

bang_duong!(
    /// Đường dẫn của một phiên (dot/<mã phiên>/…).
    Phien {
        dot = "DOT",
        phan_loai = "PHAN_LOAI",
        bieu_mau = "BIEU_MAU",
        ho_so = "HO_SO",
        manifest = "MANIFEST",
        tong_ket = "TONG_KET",
        ra_soat = "RA_SOAT",
        bao_cao = "BAO_CAO",
        danh_gia = "DANH_GIA",
        log = "LOG",
        ra_soat_backup = "RA_SOAT_BACKUP",
    }
);

bang_duong!(
    /// Thư mục của một bộ bản đồ.
    BoBanDo {
        dgn = "DGN",
        json = "JSON",
        raw = "RAW",
    }
);

/// `_tach_dia_ban`: 'bac_ninh/cam_ly' → (tỉnh, phường)
pub fn tach_dia_ban(dia_ban: &str) -> Kq<(String, String)> {
    let chuan = dia_ban.replace('\\', "/");
    let cac: Vec<&str> = chuan.split('/').filter(|p| !p.is_empty()).collect();
    match cac[..] {
        [t, p] if chuan_hoa_ten(t) == t && chuan_hoa_ten(p) == p => Ok((t.to_string(), p.to_string())),
        _ => Err(Loi::GiaTri(format!(
            "Địa bàn phải dạng \"<tinh>/<phuong>\" không dấu, chữ thường (ví dụ bac_ninh/viet_yen), nhận: {}",
            repr_chu(dia_ban)
        ))),
    }
}

/// Phần không theo địa bàn của `duong_dan(root, root_mau)`.
pub fn chung(root: &Path, root_mau: &Path) -> Chung {
    let data = root.join("data");
    let tpl = root_mau.join("data").join("templates");
    let (word, excel, reference) = (tpl.join("word"), tpl.join("excel"), tpl.join("reference"));
    let chuan = data.join("chuan");
    let he = data.join("_he_thong");
    Chung {
        cau_hinh_file: data.join(CAU_HINH_FILE_NAME),
        he_thong_log_ui: he.join("log_giao_dien"),
        he_thong_tinh_trang: he.join("tinh_trang"),
        he_thong_ban_do: he.join("ban_do"),
        he_thong_tiep_nhan: he.join("tiep_nhan"),
        land_codes: reference.join("land-classification-codes.json"),
        tdp_sap_nhap: reference.join("TDP trước sáp nhập 2026.xlsx"),
        dia_chi_2_cap: reference.join("Địa chỉ 2 cấp TX. Việt Yên.xlsx"),
        word_dat_o: word.join("Mẫu đất ở.docx"),
        word_nn_1_thua: word.join("Mẫu đất nông nghiệp 1 chủ 1 thửa.docx"),
        word_nn_nhieu_thua: word.join("Mẫu đất nông nghiệp 1 chủ nhiều thửa.docx"),
        excel_ocr_template: excel.join("BaoCao_ThuThap_OCR_mau_trang.xlsx"),
        bo_chuan: chuan.join("bo_chuan.json"),
        data,
        templates: tpl,
        templates_word: word,
        templates_excel: excel,
        templates_reference: reference,
        chuan,
        he_thong: he,
    }
}

/// Phần theo địa bàn của `duong_dan(root, dia_ban)`.
pub fn cua_dia_ban(root: &Path, dia_ban: &str) -> Kq<CuaDiaBan> {
    let (tinh, phuong) = tach_dia_ban(dia_ban)?;
    let db = root.join("data").join(tinh).join(phuong);
    let inp = db.join("dau_vao");
    let (ban_do, theo_doi) = (db.join("ban_do"), db.join("theo_doi"));
    let bao_cao_ngay = db.join("bao_cao_ngay");
    Ok(CuaDiaBan {
        input_excel: inp.join("excel"),
        input_ho_so: inp.join("ho_so_quet"),
        input_ban_do: inp.join("ban_do"),
        input_bieu_mau_da_ky: inp.join("bieu_mau_da_ky"),
        input: inp,
        ban_do_bo: ban_do.join(BAN_DO_BO_FILE),
        ban_do_backup: ban_do.join("sao_luu"),
        ban_do_nhat_ky: ban_do.join(BAN_DO_NHAT_KY_FILE),
        ban_do,
        theo_doi: theo_doi.join(THEO_DOI_FILE),
        theo_doi_backup: theo_doi.join("sao_luu"),
        theo_doi_dir: theo_doi,
        dot: db.join("dot"),
        bao_cao_ngay: bao_cao_ngay.join(BAO_CAO_NGAY_FILE),
        bao_cao_ngay_dir: bao_cao_ngay,
        thon: db.join(THON_FILE),
        dia_ban: db.join(DIA_BAN_FILE),
        bao_cao_ocr: db.join("bao_cao_ocr"),
        tiep_nhan: db.join("tiep_nhan"),
        nhap_don: db.join("nhap_don"),
        dir: db,
    })
}

/// `thu_muc_dot(ma_dot, dot_dir)`
pub fn thu_muc_dot(ma_dot: &str, dot_dir: &Path) -> Kq<Phien> {
    let loi = loi_ma_phien(ma_dot);
    if !loi.is_empty() {
        return Err(Loi::GiaTri(loi));
    }
    let d = dot_dir.join(nfc(ma_dot));
    let log = d.join("log");
    Ok(Phien {
        phan_loai: d.join("phan_loai"),
        bieu_mau: d.join("bieu_mau"),
        ho_so: d.join("ho_so"),
        manifest: d.join("manifest.json"),
        tong_ket: d.join("tong_ket.json"),
        ra_soat: phien::bang_ra_soat(&d),
        bao_cao: d.join("bao_cao"),
        danh_gia: d.join("danh_gia"),
        ra_soat_backup: log.join("sao_luu_ra_soat"),
        log,
        dot: d,
    })
}

impl Phien {
    /// `ket_qua_ocr_cu`: kết quả Bước 4 / 5 đã có trong thư mục phiên.
    pub fn ket_qua_ocr_cu(&self) -> Vec<PathBuf> {
        let khoa = [
            &self.ho_so,
            &self.manifest,
            &self.tong_ket,
            &self.ra_soat,
            &self.bao_cao,
            &self.danh_gia,
            &self.log,
        ];
        let mut ra: Vec<PathBuf> = khoa.into_iter().filter(|p| p.exists()).cloned().collect();
        ra.extend(phien::cac_bang_ra_soat(&self.dot).into_iter().filter(|p| *p != self.ra_soat));
        ra
    }
}

/// `thu_muc_bo_ban_do`
pub fn thu_muc_bo_ban_do(ma_bo: &str, input_ban_do: &Path, ban_do_dir: &Path) -> BoBanDo {
    let json = ban_do_dir.join(ma_bo);
    BoBanDo {
        dgn: input_ban_do.join(ma_bo),
        raw: json.join("raw"),
        json,
    }
}
