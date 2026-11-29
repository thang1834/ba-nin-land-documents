//! Mã hóa bản dump CSDL (PC-2, người dùng chốt 29/11/2026 — khóa ở máy chủ) — = phần "mã hóa bản dump" của
//! `trung_tam/trien_khai/van_hanh.py`, cùng dạng tệp, cùng câu báo. Khóa 32 byte trong `TEP_KHOA` (root, 600; `SAO_LUU_KHOA` của
//! van_hanh.env đổi đường dẫn), sinh bằng `banin-van-hanh khoa tao` (chỉ bản Python có lệnh `khoa` — bản Rust nhường).
//!
//! Dạng tệp: đầu 40 byte = `DAU_MA_HOA` (16) + dấu vân tay khóa (8) + muối ngẫu nhiên (16); khóa của tệp = HKDF-SHA256(khóa, muối,
//! `THONG_TIN`); rồi từng khúc `KHUC` byte bản rõ → ChaCha20-Poly1305 (graviola; nonce = số thứ tự khúc 11 byte big-endian + 1 byte
//! "khúc cuối", AAD = 40 byte đầu) — kiểu STREAM của age: đổi / bớt / thêm / đảo khúc nào cũng lộ.

use std::fs::{self, File};
use std::io::{BufWriter, Read, Write};
use std::path::{Path, PathBuf};

use graviola::aead::ChaCha20Poly1305;
use sha2::{Digest, Sha256};

use crate::loi::{Kq, Loi, VaoRa};
use crate::moi::{self, Moi};

/// 16 byte đầu bản mã hóa; bản thô cũ (pg_dump -Fc) bắt đầu bằng PGDMP
pub const DAU_MA_HOA: &[u8; 16] = b"banin-sao-luu/1\n";
pub const DUOI_MA_HOA: &str = ".enc";
const KHUC: usize = 1 << 16;
const THONG_TIN: &[u8] = b"banin-sao-luu/1 khoa tep";
pub const TEP_KHOA: &str = "/etc/banin/sao_luu_khoa";
/// tệp khóa: một dòng `DAU_KHOA` + 64 chữ hex
const DAU_KHOA: &str = "banin-sao-luu-1:";
pub const CACH_CO_KHOA: &str = "docs/quan-tri-may-chu.md mục 3, đoạn Khóa mã hóa bản sao lưu";

pub type Khoa = [u8; 32];

/// `tep_khoa(env)`
pub fn tep_khoa(moi: &Moi, env: &[(String, String)]) -> PathBuf {
    match moi::lay(env, "SAO_LUU_KHOA").filter(|v| !v.is_empty()) {
        Some(v) => PathBuf::from(v),
        None => moi.p(TEP_KHOA),
    }
}

/// 8 byte nhận ra khóa (ghi trong đầu bản mã hóa) — không lộ khóa
pub fn van_tay(khoa: &Khoa) -> [u8; 8] {
    let mut h = Sha256::new();
    h.update(b"banin-sao-luu/van-tay\n");
    h.update(khoa);
    let d = h.finalize();
    let mut ra = [0u8; 8];
    ra.copy_from_slice(&d[..8]);
    ra
}

pub fn hien_van_tay(vt: &[u8]) -> String {
    let h = crate::drive::hex(vt);
    (0..h.len())
        .step_by(4)
        .map(|i| &h[i..(i + 4).min(h.len())])
        .collect::<Vec<_>>()
        .join("-")
}

/// `doc_khoa`: thiếu, quyền rộng hơn 600 / không thuộc người chạy (chỉ máy Unix), dạng lạ → dừng; câu báo không chứa nội dung tệp.
pub fn doc_khoa(tep: &Path) -> Kq<Khoa> {
    let t = moi::hien(tep);
    if !tep.is_file() {
        return Err(Loi::Thoat(format!(
            "Chưa có khóa mã hóa bản sao lưu {t} — sinh: sudo banin-van-hanh khoa tao; dựng lại máy thì chép bản sao khóa cất ở máy \
             quản trị vào đó ({CACH_CO_KHOA})"
        )));
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        let m = fs::metadata(tep).os(tep)?;
        if m.mode() & 0o077 != 0 || moi::euid() != Some(m.uid()) {
            return Err(Loi::Thoat(format!(
                "Tệp khóa {t} phải thuộc người chạy lệnh (root), quyền 600 — đang {:o}: sudo chown root:root {t} && sudo chmod 600 {t}",
                m.mode() & 0o777
            )));
        }
    }
    let b = fs::read(tep).os(tep)?;
    let s = String::from_utf8_lossy(&b);
    let dong = crate::py::strip(&s);
    let hex = dong.strip_prefix(DAU_KHOA).unwrap_or("");
    if hex.len() != 64 || !hex.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c)) {
        return Err(Loi::Thoat(format!(
            "Tệp khóa {t} dạng lạ (cần một dòng {DAU_KHOA}<64 chữ hex>) — chép lại bản sao khóa ({CACH_CO_KHOA})"
        )));
    }
    let mut khoa = [0u8; 32];
    for (i, k) in khoa.iter_mut().enumerate() {
        *k = u8::from_str_radix(&hex[2 * i..2 * i + 2], 16).map_err(|_| Loi::Thoat(format!("Tệp khóa {t} dạng lạ")))?;
    }
    Ok(khoa)
}

fn aead_tep(khoa: &Khoa, muoi: &[u8]) -> Kq<ChaCha20Poly1305> {
    let mut k = [0u8; 32];
    hkdf::Hkdf::<Sha256>::new(Some(muoi), khoa)
        .expand(THONG_TIN, &mut k)
        .map_err(|_| Loi::nem("RuntimeError", "HKDF: độ dài khóa sai"))?;
    Ok(ChaCha20Poly1305::new(k))
}

fn nonce(i: u64, cuoi: bool) -> [u8; 12] {
    let mut n = [0u8; 12];
    n[3..11].copy_from_slice(&i.to_be_bytes());
    n[11] = u8::from(cuoi);
    n
}

/// Đọc tới `n` byte (ít hơn chỉ khi hết tệp) — như `f.read(n)` của Python trên tệp thường
fn doc_du(f: &mut File, n: usize, p: &Path) -> Kq<Vec<u8>> {
    let mut b = Vec::with_capacity(n);
    Read::by_ref(f).take(n as u64).read_to_end(&mut b).os(p)?;
    Ok(b)
}

/// `ma_hoa_tep`: mã hóa `nguon` → `dich` theo từng khúc (không giữ cả bản dump trong bộ nhớ)
pub fn ma_hoa_tep(nguon: &Path, dich: &Path, khoa: &Khoa) -> Kq<()> {
    let mut muoi = [0u8; 16];
    getrandom::fill(&mut muoi).map_err(|e| Loi::nem("OSError", format!("không lấy được số ngẫu nhiên của hệ điều hành: {e}")))?;
    ma_hoa_tep_muoi(nguon, dich, khoa, &muoi)
}

/// `ma_hoa_tep(…, muoi)` với muối cho sẵn — chỉ test đặt muối (bộ vector chung với bản Python)
fn ma_hoa_tep_muoi(nguon: &Path, dich: &Path, khoa: &Khoa, muoi: &[u8; 16]) -> Kq<()> {
    let mut dau = Vec::with_capacity(40);
    dau.extend_from_slice(DAU_MA_HOA);
    dau.extend_from_slice(&van_tay(khoa));
    dau.extend_from_slice(muoi);
    let aead = aead_tep(khoa, muoi)?;
    let mut v = File::open(nguon).os(nguon)?;
    let mut r = BufWriter::new(File::create(dich).os(dich)?);
    r.write_all(&dau).os(dich)?;
    let (mut i, mut khuc) = (0u64, doc_du(&mut v, KHUC, nguon)?);
    loop {
        let sau = if khuc.len() == KHUC {
            doc_du(&mut v, KHUC, nguon)?
        } else {
            Vec::new()
        };
        let mut the = [0u8; 16];
        aead.encrypt(&nonce(i, sau.is_empty()), &dau, &mut khuc, &mut the);
        r.write_all(&khuc).os(dich)?;
        r.write_all(&the).os(dich)?;
        if sau.is_empty() {
            break;
        }
        (i, khuc) = (i + 1, sau);
    }
    r.flush().os(dich)
}

/// `la_ban_ma_hoa`: 16 byte đầu là `DAU_MA_HOA`
pub fn la_ban_ma_hoa(p: &Path) -> Kq<bool> {
    let mut f = File::open(p).os(p)?;
    Ok(doc_du(&mut f, DAU_MA_HOA.len(), p)? == DAU_MA_HOA)
}

fn khong_phai_ban_ma_hoa(ten: &str) -> Loi {
    Loi::Thoat(format!(
        "{ten}: không phải bản mã hóa của banin-van-hanh / đầu tệp hỏng — chọn bản khác bằng --ban"
    ))
}

fn giai_ma_vao(nguon: &Path, dich: &Path, khoa: &Khoa, ten: &str) -> Kq<()> {
    let mut v = File::open(nguon).os(nguon)?;
    let mut r = BufWriter::new(File::create(dich).os(dich)?);
    let dau = doc_du(&mut v, 40, nguon)?;
    if dau.len() < 40 || !dau.starts_with(DAU_MA_HOA) {
        return Err(khong_phai_ban_ma_hoa(ten));
    }
    if dau[16..24] != van_tay(khoa) {
        return Err(Loi::Thoat(format!(
            "{ten}: mã hóa bằng khóa dấu vân tay {}, khóa của máy này là {} — chép đúng bản sao khóa vào tệp khóa ({CACH_CO_KHOA})",
            hien_van_tay(&dau[16..24]),
            hien_van_tay(&van_tay(khoa))
        )));
    }
    let aead = aead_tep(khoa, &dau[24..40])?;
    let (mut i, mut khuc) = (0u64, doc_du(&mut v, KHUC + 16, nguon)?);
    loop {
        let sau = if khuc.len() == KHUC + 16 {
            doc_du(&mut v, KHUC + 16, nguon)?
        } else {
            Vec::new()
        };
        let hong = || {
            Loi::Thoat(format!(
                "{ten}: bản mã hóa hỏng hoặc bị sửa (khúc {i}) — không giải mã; chọn bản khác bằng --ban"
            ))
        };
        let Some(n) = khuc.len().checked_sub(16) else { return Err(hong()) };
        let (ma, the) = khuc.split_at_mut(n);
        aead.decrypt(&nonce(i, sau.is_empty()), &dau, ma, the).map_err(|_| hong())?;
        r.write_all(ma).os(dich)?;
        if sau.is_empty() {
            break;
        }
        (i, khuc) = (i + 1, sau);
    }
    r.flush().os(dich)
}

/// `giai_ma_tep`: khóa khác, tệp bị sửa / cắt cụt → dừng, xóa `dich` (không để lại bản giải mã nửa vời)
pub fn giai_ma_tep(nguon: &Path, dich: &Path, khoa: &Khoa, ten: &str) -> Kq<()> {
    let kq = giai_ma_vao(nguon, dich, khoa, ten);
    if kq.is_err() {
        let _ = fs::remove_file(dich);
    }
    kq
}

/// `ban_de_khoi_phuc`: bản mã hóa (nhận theo đầu tệp) → giải mã ra `<thu_muc | thư mục của dump>/<tên dump>.ro`; bản thô cũ (trước
/// 29/11/2026) → chính nó, không cần khóa; tên đuôi .enc mà đầu tệp không phải bản mã hóa → dừng.
pub fn ban_de_khoi_phuc(moi: &Moi, env: &[(String, String)], dump: &Path, ten: &str, thu_muc: Option<&Path>) -> Kq<PathBuf> {
    if !la_ban_ma_hoa(dump)? {
        if ten.ends_with(DUOI_MA_HOA) {
            return Err(khong_phai_ban_ma_hoa(ten));
        }
        return Ok(dump.to_path_buf());
    }
    let ten_ro = format!(
        "{}.ro",
        dump.file_name().map(|t| t.to_string_lossy().into_owned()).unwrap_or_default()
    );
    let ro = thu_muc.or(dump.parent()).unwrap_or(Path::new(".")).join(ten_ro);
    giai_ma_tep(dump, &ro, &doc_khoa(&tep_khoa(moi, env))?, ten)?;
    Ok(ro)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tam(ten: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("van_hanh_ma_hoa_{ten}_{}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        let _ = fs::create_dir_all(&d);
        d
    }

    #[test]
    fn ma_hoa_giai_ma_dung_byte_va_sai_khoa_tep_sua_thi_dung() {
        let d = tam("vong");
        let khoa = [7u8; 32];
        for co in [0usize, 1, KHUC - 1, KHUC, KHUC + 1, 3 * KHUC + 5] {
            let noi: Vec<u8> = (0..co).map(|i| (i * 31 % 251) as u8).collect();
            fs::write(d.join("a"), &noi).ok();
            assert!(ma_hoa_tep(&d.join("a"), &d.join("a.enc"), &khoa).is_ok());
            let ma = fs::read(d.join("a.enc")).unwrap_or_default();
            assert_eq!(ma.len(), 40 + co + 16 * co.div_ceil(KHUC).max(1));
            assert!(giai_ma_tep(&d.join("a.enc"), &d.join("b"), &khoa, "a.enc").is_ok());
            assert_eq!(fs::read(d.join("b")).unwrap_or_default(), noi);
            let sai = giai_ma_tep(&d.join("a.enc"), &d.join("c"), &[8u8; 32], "a.enc");
            assert!(matches!(sai, Err(Loi::Thoat(c)) if c.starts_with("a.enc: mã hóa bằng khóa dấu vân tay")));
            assert!(!d.join("c").exists());
            let mut hong = ma.clone();
            let i = hong.len() - 1;
            hong[i] ^= 1;
            fs::write(d.join("h.enc"), &hong).ok();
            let kq = giai_ma_tep(&d.join("h.enc"), &d.join("c"), &khoa, "h.enc");
            assert!(matches!(kq, Err(Loi::Thoat(c)) if c.contains("bản mã hóa hỏng hoặc bị sửa")));
            assert!(!d.join("c").exists());
        }
        let _ = fs::remove_dir_all(&d);
    }

    /// Bộ vector chung với bản Python (tests/ma_hoa_vector.json — sinh bằng van_hanh.ma_hoa_tep, test Python cũng đọc): cùng khóa +
    /// muối thì ra đúng từng byte, giải mã lại đúng bản rõ.
    #[test]
    fn bo_vector_chung_voi_python() {
        let v: serde_json::Value = serde_json::from_str(include_str!("../tests/ma_hoa_vector.json")).unwrap_or_default();
        let hex = |k: &str| -> Vec<u8> {
            let s = v[k].as_str().unwrap_or("");
            (0..s.len() / 2)
                .filter_map(|i| u8::from_str_radix(&s[2 * i..2 * i + 2], 16).ok())
                .collect()
        };
        let khoa: Khoa = hex("khoa_hex").try_into().unwrap_or([0u8; 32]);
        let muoi: [u8; 16] = hex("muoi_hex").try_into().unwrap_or([0u8; 16]);
        assert_eq!(Some(hien_van_tay(&van_tay(&khoa)).as_str()), v["van_tay"].as_str());
        let ca = v["ca"].as_array().cloned().unwrap_or_default();
        assert_eq!(ca.len(), 6);
        let d = tam("vector");
        for c in ca {
            let co = c["co"].as_u64().unwrap_or(0) as usize;
            let ro: Vec<u8> = (0..co).map(|i| ((i * 31 + 7) % 251) as u8).collect();
            fs::write(d.join("a"), &ro).ok();
            assert!(ma_hoa_tep_muoi(&d.join("a"), &d.join("a.enc"), &khoa, &muoi).is_ok());
            let ma = fs::read(d.join("a.enc")).unwrap_or_default();
            assert_eq!(Some(ma.len() as u64), c["co_ma"].as_u64(), "cỡ {co}");
            assert_eq!(
                Some(crate::drive::hex(&Sha256::digest(&ma)).as_str()),
                c["ma_sha256"].as_str(),
                "cỡ {co}"
            );
            if let Some(h) = c["ma_hex"].as_str() {
                assert_eq!(crate::drive::hex(&ma), h);
            }
            assert!(giai_ma_tep(&d.join("a.enc"), &d.join("b"), &khoa, "a.enc").is_ok());
            assert_eq!(fs::read(d.join("b")).unwrap_or_default(), ro);
        }
        let _ = fs::remove_dir_all(&d);
    }

    /// Đảo hai khúc, bỏ một khúc giữa, cắt đúng ranh giới khúc (mất khúc cuối — phần còn lại vẫn là các khúc trọn vẹn) → đều dừng,
    /// không để lại tệp ra.
    #[test]
    fn dao_bo_cat_dung_ranh_gioi_khuc_thi_dung() {
        let d = tam("dao");
        let khoa = [3u8; 32];
        let ro: Vec<u8> = (0..3 * KHUC + 100).map(|i| (i % 253) as u8).collect();
        fs::write(d.join("a"), &ro).ok();
        assert!(ma_hoa_tep(&d.join("a"), &d.join("a.enc"), &khoa).is_ok());
        let ma = fs::read(d.join("a.enc")).unwrap_or_default();
        let k = KHUC + 16;
        let (dau, khuc) = (&ma[..40], |i: usize| &ma[40 + i * k..(40 + (i + 1) * k).min(ma.len())]);
        let hong: Vec<(&str, Vec<u8>)> = vec![
            ("đảo khúc 0 và 1", [dau, khuc(1), khuc(0), khuc(2), khuc(3)].concat()),
            ("bỏ khúc 1", [dau, khuc(0), khuc(2), khuc(3)].concat()),
            ("cắt ở ranh giới khúc 3", [dau, khuc(0), khuc(1), khuc(2)].concat()),
            ("cắt ở ranh giới khúc 1", [dau, khuc(0)].concat()),
            ("đảo khúc cuối lên trước", [dau, khuc(3), khuc(0), khuc(1), khuc(2)].concat()),
        ];
        for (ly_do, b) in hong {
            fs::write(d.join("h.enc"), &b).ok();
            let kq = giai_ma_tep(&d.join("h.enc"), &d.join("ra"), &khoa, "h.enc");
            assert!(
                matches!(&kq, Err(Loi::Thoat(c)) if c.contains("bản mã hóa hỏng hoặc bị sửa")),
                "{ly_do}"
            );
            assert!(!d.join("ra").exists(), "{ly_do}");
        }
        assert!(giai_ma_tep(&d.join("a.enc"), &d.join("ra"), &khoa, "a.enc").is_ok());
        assert_eq!(fs::read(d.join("ra")).unwrap_or_default(), ro);
        let _ = fs::remove_dir_all(&d);
    }

    #[test]
    fn van_tay_19_ky_tu() {
        let v = hien_van_tay(&van_tay(&[0u8; 32]));
        assert_eq!((v.len(), v.matches('-').count()), (19, 3));
    }
}
