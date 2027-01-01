//! `trung_tam/goi_ma.py` `tach_goi`: gói của dong_goi.py (BaNin_….zip, một thư mục gốc) → `ma_<…>.zip` (mọi thứ trừ python/, bin/),
//! `python_<…>.zip` (+ python/DAU_GOI.txt), `rust_<…>.zip` (bin/ khi gói có nhị phân Rust, kiểm từng tệp với bin/SHA256.txt). Cùng tên
//! tệp, cùng mục và nội dung, cùng giờ từng mục, cùng dấu với bản Python; byte nén khác (zlib-rs) nên sha256 / cỡ tệp ZIP khác.
//!
//! Lỗi mà bản Python báo bằng `LoiGoi` → [`Dung::Thoat`] cùng câu. Dạng bản Python sẽ ném ngoại lệ khác (không phải ZIP, CRC sai, cách nén
//! lạ, PHIEN_BAN.txt không phải UTF-8…), tên mục mà `PurePosixPath` chuẩn hóa (`//`, `.`, `\`, `/` đầu) hay tên
//! không phải ASCII mà tắt cờ UTF-8 (zipfile đọc theo cp437) → nhường.

use std::collections::{BTreeSet, HashMap, HashSet};
use std::fs::File;
use std::io::{Read, Write};
use std::path::Path;
use std::sync::LazyLock;

use regex::Regex;
use sha2::{Digest, Sha256};
use zip::write::SimpleFileOptions;
use zip::{CompressionMethod, DateTime, ZipArchive, ZipWriter};

use super::{Dung, Kq, nhuong};

pub const TEN_PHIEN_BAN: &str = "PHIEN_BAN.txt";
pub const TEN_DAU_PYTHON: &str = "python/DAU_GOI.txt";
pub const THU_MUC_RUST: &str = "bin";
pub const TEN_KE_RUST: &str = "bin/SHA256.txt";
// #1029: trần gói phát hành như goi_ma.TRAN_GOI_* / tho.giai_nen
const TRAN_GOI_MUC: usize = 50000;
const TRAN_GOI_GIAI_NEN: u64 = 2 * 1024 * 1024 * 1024;
const TRAN_GOI_TY_LE: u64 = 20; // #1029 hạ 30/12/2026 như goi_ma.TRAN_GOI_TY_LE
const TRAN_MUC_KE: u64 = 1024 * 1024; // #1029: như goi_ma.PACKAGE_META_CAP — PHIEN_BAN.txt / bin/SHA256.txt đọc có trần
const DAU_CHI_RA_SOAT: &str = "Bản: chỉ Rà soát OCR";
const DAU_CHI_DOI_TEN: &str = "Bản: chỉ Đổi tên theo mã GCN";
const DAU_KHONG_OCR: &str = "Bản: không chạy OCR";
const DAU_CHE_DO_MAY: &str = "Chế độ: máy";

#[allow(clippy::unwrap_used)] // mẫu viết sẵn trong mã
static DONG_KE: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"^([0-9a-f]{64})  ([A-Za-z0-9][A-Za-z0-9._-]*\.exe)$").unwrap());

/// Một phần đã tách: tên tệp, sha256, cỡ, dấu (python, rust).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Phan {
    pub tep: String,
    pub sha256: String,
    pub co: u64,
    pub dau: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct MoTa {
    pub loai: String,
    pub ma_nguon: String,
    pub phien_ban_sha: String,
    pub ma: Phan,
    pub python: Phan,
    pub rust: Option<Phan>,
}

pub fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

fn sha_hex(b: &[u8]) -> String {
    hex(&Sha256::digest(b))
}

pub fn loai_goi(phien_ban: &str) -> String {
    if phien_ban.contains(DAU_CHI_RA_SOAT) {
        return "BaNin_RaSoat".into();
    }
    if phien_ban.contains(DAU_CHI_DOI_TEN) {
        return "BaNin_DoiTen".into();
    }
    let goc = if phien_ban.contains(DAU_KHONG_OCR) {
        "BaNin_KhongOCR"
    } else {
        "BaNin"
    };
    if phien_ban.contains(DAU_CHE_DO_MAY) {
        goc.into()
    } else {
        format!("{goc}_Drive")
    }
}

pub fn ma_nguon(phien_ban: &str) -> String {
    loi::py::cac_dong(phien_ban)
        .find(|d| d.starts_with("Mã nguồn:"))
        .map(|d| loi::py::cat(d.split_once(':').map_or("", |x| x.1)).to_string())
        .unwrap_or_default()
}

/// `goi_ma.dau_python`: (đường dẫn trong thư mục Bá Nin, cỡ).
pub fn dau_python<'a>(ten_tep: impl Iterator<Item = (&'a str, u64)>) -> String {
    let mut dong = BTreeSet::new();
    for (ten, co) in ten_tep {
        if ten == TEN_DAU_PYTHON {
            continue;
        }
        let p: Vec<&str> = ten.split('/').collect();
        if p.len() == 2 && p[0] == "python" {
            dong.insert(format!("{}\t{co}", p[1]));
        } else if p.len() > 4 && p[..3] == ["python", "Lib", "site-packages"] && p[3].ends_with(".dist-info") {
            dong.insert(p[3].to_string());
        }
    }
    sha_hex(dong.into_iter().collect::<Vec<_>>().join("\n").as_bytes())
}

fn loi_goi<T>(cau: impl Into<String>) -> Kq<T> {
    Err(Dung::Thoat(format!("Dừng: {}", cau.into())))
}

/// `goi_ma.doc_ke_rust`
pub fn doc_ke_rust(chu: &str) -> Kq<HashMap<String, String>> {
    let mut ke: HashMap<String, String> = HashMap::new();
    for dong in loi::py::cac_dong(chu) {
        match DONG_KE.captures(dong) {
            // tên trùng không phân biệt hoa/thường ghi đè nhau trên Windows (#1029, như goi_ma.doc_ke_rust)
            Some(m) if !ke.keys().any(|t| t.eq_ignore_ascii_case(&m[2])) => {
                ke.insert(m[2].to_string(), m[1].to_string());
            }
            _ => {
                let dau: String = dong.chars().take(80).collect();
                return loi_goi(format!("{TEN_KE_RUST} có dòng lạ: {}", cau_hinh::json::repr_chu(&dau)));
            }
        }
    }
    if ke.is_empty() {
        return loi_goi(format!("{TEN_KE_RUST} trống"));
    }
    Ok(ke)
}

/// Một mục (không phải thư mục) của ZIP gốc.
struct Muc {
    chi_so: usize,
    /// tên trong ZIP gốc
    goc: String,
    /// đường dẫn trong thư mục Bá Nin (bỏ thư mục gốc)
    ten: String,
    co: u64,
    gio: DateTime,
}

/// Tên mục mà `PurePosixPath(...).parts` không đổi (tách '/' đúng như pathlib) — không thì None.
fn phan_ten(ten: &str) -> Option<Vec<&str>> {
    if ten.contains('\\') || ten.contains('\0') {
        return None;
    }
    let p: Vec<&str> = ten.split('/').collect();
    p.iter().all(|x| !x.is_empty() && *x != ".").then_some(p)
}

fn doc_muc(z: &mut ZipArchive<File>, i: usize, ten: &str) -> Kq<Vec<u8>> {
    // #1029: như goi_ma._read_meta — chỉ PHIEN_BAN.txt / bin/SHA256.txt đọc trọn vào RAM,
    // nên đọc có trần TRAN_MUC_KE: header khai nhỏ mà byte thật lớn không phình RAM.
    let mut f = z.by_index(i).or_else(|_| nhuong("mục ZIP không mở được"))?;
    let mut b = Vec::new();
    Read::take(&mut f, TRAN_MUC_KE + 1)
        .read_to_end(&mut b)
        .or_else(|_| nhuong("mục ZIP đọc lỗi"))?;
    if b.len() as u64 > TRAN_MUC_KE {
        return loi_goi(format!(
            "{ten} quá lớn (>{TRAN_MUC_KE} byte) — dựng lại gói bằng dong_goi.py"
        ));
    }
    Ok(b)
}

fn mo_ghi(t: &Path) -> Kq<ZipWriter<File>> {
    Ok(ZipWriter::new(File::create(t).or_else(|_| nhuong("không tạo được tệp ZIP tạm"))?))
}

fn tuy_chon(gio: DateTime) -> SimpleFileOptions {
    SimpleFileOptions::default()
        .compression_method(CompressionMethod::Deflated)
        .compression_level(Some(6))
        .last_modified_time(gio)
}

fn phan(t: &Path, dau: Option<String>) -> Kq<Phan> {
    // #1029: như goi_ma.sha256_tep — băm theo khúc 1 MiB, không đọc trọn ZIP tách
    // (python_*.zip vài trăm MB, trần gói giải nén 2 GiB) vào RAM chỉ để lấy sha256 + cỡ.
    let mut f = File::open(t).or_else(|_| nhuong("không đọc lại được tệp ZIP tạm"))?;
    let mut h = Sha256::new();
    let mut co = 0u64;
    let mut khoi = vec![0u8; 1 << 20];
    loop {
        let n = f.read(&mut khoi).or_else(|_| nhuong("không đọc lại được tệp ZIP tạm"))?;
        if n == 0 {
            break;
        }
        co += n as u64;
        h.update(khoi.get(..n).unwrap_or_default());
    }
    Ok(Phan {
        tep: t.file_name().map(|x| x.to_string_lossy().into_owned()).unwrap_or_default(),
        sha256: hex(&h.finalize()),
        co,
        dau,
    })
}

/// `goi_ma.tach_goi(zip_goc, ra)`
pub fn tach_goi(zip_goc: &str, ra: &Path) -> Kq<MoTa> {
    let mut z = File::open(zip_goc)
        .ok()
        .and_then(|f| ZipArchive::new(f).ok())
        .map_or_else(|| nhuong("không mở được gói ZIP"), Ok)?;
    let mut muc = Vec::new();
    let mut da_thay = HashSet::new();
    let (mut tong, mut nen) = (0u64, 0u64);
    for i in 0..z.len() {
        let f = z.by_index_raw(i).or_else(|_| nhuong("mục ZIP lạ"))?;
        // zipfile đọc tên theo cp437 khi cờ UTF-8 (bit 11) tắt, crate zip đọc UTF-8 nếu được: tên không phải ASCII thì chỉ nhận khi cờ bật
        // và tên là UTF-8 hợp lệ (cờ bật mà không hợp lệ: zipfile ném lỗi) — không thì nhường
        let raw = f.name_raw();
        if !raw.is_ascii() && (f.flags().as_u16() & 0x0800 == 0 || std::str::from_utf8(raw).is_err()) {
            return nhuong("tên mục ZIP không phải UTF-8 có cờ");
        }
        tong = tong.saturating_add(f.size()); // header zip64 cỡ gần u64::MAX không tràn vòng qua trần
        nen = nen.saturating_add(f.compressed_size());
        let goc = f.name().or_else(|_| nhuong("tên mục ZIP lạ"))?.to_string();
        // #1029: như goi_ma.tach_goi — symlink (mode ở 16 bit cao external_attr, kể cả ZIP nén
        // trên Windows) và tên trùng không phân biệt hoa/thường bị từ chối trước khi ghi tệp tách nào.
        if (f.external_attributes() >> 16) & 0o170000 == 0o120000 {
            return loi_goi(format!("Gói có symlink: {goc} — dựng lại gói bằng dong_goi.py"));
        }
        if goc.ends_with('/') {
            continue;
        }
        let khoa = goc.replace('\\', "/").trim_matches('/').to_lowercase();
        if !da_thay.insert(khoa) {
            return loi_goi(format!(
                "Gói có tên trùng (không phân biệt hoa thường): {goc} — dựng lại gói bằng dong_goi.py"
            ));
        }
        let Some(p) = phan_ten(&goc) else {
            return nhuong("tên mục ZIP pathlib chuẩn hóa");
        };
        let Some(gio) = f.last_modified() else {
            return nhuong("giờ mục ZIP lạ");
        };
        let ten = if p.len() > 1 { p[1..].join("/") } else { ".".to_string() };
        muc.push(Muc {
            chi_so: i,
            goc,
            ten,
            co: f.size(),
            gio,
        });
    }
    if z.len() > TRAN_GOI_MUC || tong > TRAN_GOI_GIAI_NEN || (tong > 50 * 1024 * 1024 && tong / nen.max(1) > TRAN_GOI_TY_LE) {
        return loi_goi("Gói quá lớn hoặc nghi zip bomb — dựng lại gói bằng dong_goi.py");
    }
    let goc: BTreeSet<&str> = muc.iter().filter_map(|m| m.goc.split('/').next()).collect();
    let [goc] = <[&str; 1]>::try_from(goc.into_iter().collect::<Vec<_>>())
        .or_else(|_| loi_goi("ZIP phải có đúng một thư mục gốc (BaNin/…) như gói dong_goi.py dựng ra"))?;
    let goc = goc.to_string();
    let theo_goc: HashMap<&str, &Muc> = muc.iter().map(|m| (m.goc.as_str(), m)).collect();
    let Some(m_pb) = theo_goc.get(format!("{goc}/{TEN_PHIEN_BAN}").as_str()).map(|m| m.chi_so) else {
        return loi_goi(format!("ZIP không có {TEN_PHIEN_BAN} — không phải gói phát hành của dong_goi.py"));
    };
    if !theo_goc.contains_key(format!("{goc}/python/python.exe").as_str()) {
        return loi_goi("ZIP không có python/python.exe — chỉ phát gói Windows (gói Mac không tự cập nhật)");
    }
    let phien_ban_byte = doc_muc(&mut z, m_pb, TEN_PHIEN_BAN)?;
    let Ok(phien_ban) = String::from_utf8(phien_ban_byte.clone()) else {
        return nhuong("PHIEN_BAN.txt không phải UTF-8");
    };
    let nguon = ma_nguon(&phien_ban);
    if nguon.is_empty() {
        return loi_goi(format!("{TEN_PHIEN_BAN} không có dòng \"Mã nguồn:\""));
    }
    let loai = loai_goi(&phien_ban);
    let dau = dau_python(muc.iter().filter(|m| m.ten.starts_with("python/")).map(|m| (m.ten.as_str(), m.co)));
    let phien_ban_sha = sha_hex(&phien_ban_byte);
    let nhan = phien_ban_sha.get(..12).unwrap_or_default().to_string();

    // bin/: bản kê phải khớp đúng các tệp
    let ten_bin: Vec<&str> = muc.iter().map(|m| m.ten.as_str()).filter(|t| t.starts_with("bin/")).collect();
    let mut ke = HashMap::new();
    let mut dau_rust = String::new();
    if !ten_bin.is_empty() {
        let Some(m_ke) = muc.iter().find(|m| m.ten == TEN_KE_RUST).map(|m| m.chi_so) else {
            return loi_goi(format!(
                "Gói có {THU_MUC_RUST}/ mà không có {TEN_KE_RUST} — dựng lại gói bằng dong_goi.py"
            ));
        };
        let ke_byte = doc_muc(&mut z, m_ke, TEN_KE_RUST)?;
        let Ok(chu) = std::str::from_utf8(&ke_byte) else {
            return loi_goi(format!("{TEN_KE_RUST} không phải UTF-8"));
        };
        ke = doc_ke_rust(chu)?;
        let can: BTreeSet<String> = std::iter::once(TEN_KE_RUST.to_string())
            .chain(ke.keys().map(|t| format!("{THU_MUC_RUST}/{t}")))
            .collect();
        let co: BTreeSet<String> = ten_bin.iter().map(|t| t.to_string()).collect();
        let lech: Vec<String> = can.symmetric_difference(&co).cloned().collect();
        if !lech.is_empty() {
            return loi_goi(format!("{THU_MUC_RUST}/ không khớp {TEN_KE_RUST}: {}", lech.join(", ")));
        }
        dau_rust = sha_hex(&ke_byte);
    }

    let tep_ma = ra.join(format!("ma_{nhan}.zip"));
    let tep_py = ra.join(format!("python_{}.zip", dau.get(..12).unwrap_or_default()));
    let tep_rust = ra.join(format!("rust_{}.zip", dau_rust.get(..12).unwrap_or_default()));
    let mut zm = mo_ghi(&tep_ma)?;
    let mut zp = mo_ghi(&tep_py)?;
    let mut zr = if ke.is_empty() { None } else { Some(mo_ghi(&tep_rust)?) };
    let mut da_ghi = 0u64;
    for m in &muc {
        if m.ten == TEN_DAU_PYTHON {
            continue;
        }
        let la_rust = m.ten.starts_with("bin/") && zr.is_some();
        let dich = if m.ten.starts_with("python/") {
            &mut zp
        } else if let (true, Some(r)) = (la_rust, zr.as_mut()) {
            r
        } else {
            &mut zm
        };
        let mut nguon = z.by_index(m.chi_so).or_else(|_| nhuong("mục ZIP không mở được"))?;
        dich.start_file(m.ten.as_str(), tuy_chon(m.gio))
            .or_else(|_| nhuong("không ghi được ZIP tạm"))?;
        let mut h = Sha256::new();
        let mut khoi = vec![0u8; 1 << 20];
        loop {
            let n = nguon.read(&mut khoi).or_else(|_| nhuong("mục ZIP đọc lỗi"))?;
            if n == 0 {
                break;
            }
            da_ghi += n as u64; // header size nói dối cũng bị chặn ở trần thực
            if da_ghi > TRAN_GOI_GIAI_NEN {
                return loi_goi("Gói giải nén vượt trần — dựng lại gói bằng dong_goi.py");
            }
            let k = khoi.get(..n).unwrap_or_default();
            h.update(k);
            dich.write_all(k).or_else(|_| nhuong("không ghi được ZIP tạm"))?;
        }
        if la_rust && m.ten != TEN_KE_RUST {
            let ten = m.ten.rsplit('/').next().unwrap_or_default();
            if ke.get(ten).map(String::as_str) != Some(hex(&h.finalize()).as_str()) {
                return loi_goi(format!(
                    "{} sai mã kiểm so với {TEN_KE_RUST} — gói hỏng hoặc bị sửa, dựng lại bằng dong_goi.py",
                    m.ten
                ));
            }
        }
    }
    let bay_gio = chrono::Local::now().naive_local();
    let gio = {
        use chrono::{Datelike, Timelike};
        DateTime::from_date_and_time(
            u16::try_from(bay_gio.year()).unwrap_or(1980),
            u8::try_from(bay_gio.month()).unwrap_or(1),
            u8::try_from(bay_gio.day()).unwrap_or(1),
            u8::try_from(bay_gio.hour()).unwrap_or(0),
            u8::try_from(bay_gio.minute()).unwrap_or(0),
            u8::try_from(bay_gio.second()).unwrap_or(0),
        )
        .or_else(|_| nhuong("giờ máy ngoài khoảng ZIP"))?
    };
    zp.start_file(TEN_DAU_PYTHON, tuy_chon(gio))
        .or_else(|_| nhuong("không ghi được ZIP tạm"))?;
    zp.write_all(format!("{dau}\n").as_bytes())
        .or_else(|_| nhuong("không ghi được ZIP tạm"))?;
    for w in [Some(zm), Some(zp), zr].into_iter().flatten() {
        w.finish().or_else(|_| nhuong("không ghi được ZIP tạm"))?;
    }
    Ok(MoTa {
        loai,
        ma_nguon: nguon,
        phien_ban_sha,
        ma: phan(&tep_ma, None)?,
        python: phan(&tep_py, Some(dau))?,
        rust: if ke.is_empty() {
            None
        } else {
            Some(phan(&tep_rust, Some(dau_rust))?)
        },
    })
}

#[cfg(test)]
mod kiem {
    use super::*;

    #[test]
    fn phan_bam_theo_khuc_khong_doc_tron_tep() {
        // #1029: tệp lớn hơn khúc 1 MiB — sha256/cỡ/tên/dấu như băm trọn tệp,
        // tệp thiếu vẫn nhường đúng câu cũ.
        let thu = std::env::temp_dir().join(format!("banin-1029-tiep-{}", std::process::id()));
        std::fs::create_dir_all(&thu).unwrap();
        let tep = thu.join("python_abc.zip");
        let nd: Vec<u8> = (0..(2 * (1 << 20) + 123)).map(|i| (i % 251) as u8).collect();
        std::fs::write(&tep, &nd).unwrap();
        let p = phan(&tep, Some("dau".into())).unwrap();
        assert_eq!(p.tep, "python_abc.zip");
        assert_eq!(p.sha256, sha_hex(&nd));
        assert_eq!(p.co, nd.len() as u64);
        assert_eq!(p.dau.as_deref(), Some("dau"));
        let loi = phan(&thu.join("khong-co.zip"), None).unwrap_err();
        assert!(matches!(loi, Dung::Nhuong(c) if c == "không đọc lại được tệp ZIP tạm"));
        let _ = std::fs::remove_dir_all(&thu);
    }
}
