//! Chữ ký bộ nhị phân máy thợ (VH-8, 29/11/2026). Máy quản trị ký lúc phát (trung_tam/trien_khai/phat_hanh_tho.py): thêm vào bộ hai tệp
//! [`TEN_KE_KHAI`] (kê khai: kiểu máy, số phát hành, commit, sha256 từng tệp của bộ CI) và [`TEN_CHU_KY`] (chữ ký Ed25519 của nguyên văn
//! byte kê khai, 128 ký tự hex), rồi ghi lại SHA256SUMS có cả hai tệp đó — máy chủ phát nguyên văn như tệp thường của bộ, không đổi tuyến.
//! Máy thợ kiểm bằng khóa công khai nhúng sẵn ([`khoa_nhung`] — rust/crates/tho/khoa_ky.txt, nhiều khóa để xoay vòng) qua graviola (đã có
//! trong kho cho TLS, không thêm crate; không tự viết thuật toán). Khóa bí mật chỉ ở máy quản trị, ngoài git.
//!
//! Dạng kê khai (ASCII, xuống dòng LF, mọi dòng sau dòng đầu là `khóa=giá trị`, khóa lạ / lặp → dạng lạ):
//! ```text
//! banin-tho-ke-khai 1
//! kieu_may=windows-x86_64
//! phat=1764400000
//! commit=<sha commit CI dựng>
//! tep=<sha256>  banin-tho.exe
//! tep=<sha256>  …                (mỗi tệp của bộ CI một dòng, trừ SHA256SUMS / KE_KHAI / KE_KHAI.sig)
//! ```
//! `phat` = số phát hành (giây Unix lúc ký): máy thợ chỉ nhận bộ có `phat` không nhỏ hơn bộ đang cài (bằng nhau: cài lại cùng bộ) — chặn máy chủ bị chiếm phát lại một bộ
//! cũ đã ký. Muốn lùi bản thật thì quản trị viên phát lại bộ cũ: lần ký mới có `phat` mới.

use graviola::signing::eddsa::Ed25519VerifyingKey;
use sha2::{Digest, Sha256};

use super::{TEN_KE, la_hex, ten_dung};
use crate::may_chu::MayChu;
use crate::py;

pub const TEN_KE_KHAI: &str = "KE_KHAI";
pub const TEN_CHU_KY: &str = "KE_KHAI.sig";
pub const DONG_DAU: &str = "banin-tho-ke-khai 1";
/// Cỡ tối đa (byte) của SHA256SUMS / KE_KHAI / KE_KHAI.sig máy thợ chịu tải — bộ thật vài trăm byte.
pub const TOI_DA: u64 = 64 * 1024;
/// Khóa công khai thêm (hex, cách nhau bằng dấu phẩy / khoảng trắng) — CHỈ có hiệu lực khi máy chủ là http tới chính máy này (máy chủ thử
/// của test); máy chủ thật (https) chỉ tin khóa nhúng.
pub const BIEN_KHOA_THU: &str = "BANIN_THO_KHOA_KY_THU";
const KHOA_NHUNG: &str = include_str!("../../khoa_ky.txt");

pub type Khoa = [u8; 32];

#[derive(Debug, PartialEq, Eq)]
pub struct KeKhai {
    pub kieu_may: String,
    pub phat: u64,
    pub commit: String,
    /// (tên, sha256) theo thứ tự dòng
    pub tep: Vec<(String, String)>,
}

fn byte_hex(s: &str) -> Option<Vec<u8>> {
    if !la_hex(s, s.len()) || !s.len().is_multiple_of(2) {
        return None;
    }
    (0..s.len())
        .step_by(2)
        .map(|i| s.get(i..i + 2).and_then(|x| u8::from_str_radix(x, 16).ok()))
        .collect()
}

/// Dòng `<64 hex>  <ghi chú>` → khóa; dòng trống, bắt đầu bằng `#` hay dạng lạ bỏ qua.
pub fn doc_khoa(chu: &str) -> Vec<Khoa> {
    chu.lines()
        .map(str::trim)
        .filter(|d| !d.is_empty() && !d.starts_with('#'))
        .filter_map(|d| byte_hex(d.split_whitespace().next()?)?.try_into().ok())
        .collect()
}

/// Khóa công khai nhúng trong nhị phân (rust/crates/tho/khoa_ky.txt lúc dựng).
pub fn khoa_nhung() -> Vec<Khoa> {
    doc_khoa(KHOA_NHUNG)
}

/// Khóa thử đọc từ [`BIEN_KHOA_THU`].
pub fn khoa_thu_tu_bien() -> Vec<Khoa> {
    std::env::var(BIEN_KHOA_THU)
        .map(|v| doc_khoa(&v.replace([',', ' '], "\n")))
        .unwrap_or_default()
}

/// Khóa máy thợ tin khi nói với `mc`: khóa nhúng, thêm `thu` chỉ khi `mc` là http tới chính máy này.
pub fn khoa_tin(mc: &MayChu, thu: &[Khoa]) -> Vec<Khoa> {
    let mut k = khoa_nhung();
    if mc.http_may_nay() {
        k.extend_from_slice(thu);
    }
    k
}

/// Dấu vân tay = 16 ký tự hex đầu của sha256(khóa công khai) (= phat_hanh_tho.van_tay).
pub fn van_tay(k: &Khoa) -> String {
    py::dau(&py::hex(&Sha256::digest(k)), 16).to_string()
}

/// `windows-x86_64`, `windows-aarch64`… của nhị phân đang chạy (= phat_hanh_tho.kieu_may: theo đầu PE của banin-tho.exe).
pub fn kieu_may_nay() -> String {
    format!("{}-{}", std::env::consts::OS, std::env::consts::ARCH)
}

/// Byte kê khai → KeKhai; không phải ASCII, dòng đầu khác [`DONG_DAU`], khóa lạ / lặp, giá trị sai dạng, thiếu kieu_may / phat / tệp →
/// None.
pub fn doc_ke_khai(b: &[u8]) -> Option<KeKhai> {
    if !b.is_ascii() {
        return None;
    }
    let chu = std::str::from_utf8(b).ok()?;
    let mut dong = chu.split('\n');
    if dong.next()? != DONG_DAU {
        return None;
    }
    let (mut kieu_may, mut phat, mut commit) = (None, None, None);
    let mut tep: Vec<(String, String)> = Vec::new();
    for d in dong {
        if d.is_empty() {
            continue;
        }
        let (k, v) = d.split_once('=')?;
        match k {
            "kieu_may" if kieu_may.is_none() => {
                let dung = !v.is_empty()
                    && v.bytes()
                        .all(|x| x.is_ascii_lowercase() || x.is_ascii_digit() || matches!(x, b'_' | b'-'));
                kieu_may = Some(dung.then(|| v.to_string())?);
            }
            "phat" if phat.is_none() => {
                let dung = !v.is_empty() && v.len() <= 19 && v.bytes().all(|x| x.is_ascii_digit());
                phat = Some(dung.then(|| v.parse::<u64>().ok()).flatten()?);
            }
            "commit" if commit.is_none() => commit = Some(byte_hex(v).map(|_| v.to_string())?),
            "tep" => {
                let (sha, ten) = v.split_once("  ")?;
                let la = [TEN_KE, TEN_KE_KHAI, TEN_CHU_KY].contains(&ten) || tep.iter().any(|(t, _)| t == ten);
                if !la_hex(sha, 64) || !ten_dung(ten) || la {
                    return None;
                }
                tep.push((ten.to_string(), sha.to_string()));
            }
            _ => return None,
        }
    }
    (!tep.is_empty()).then_some(())?;
    Some(KeKhai {
        kieu_may: kieu_may?,
        phat: phat?,
        commit: commit.unwrap_or_default(),
        tep,
    })
}

/// Kiểm chữ ký `chu_ky` (128 hex, có thể kèm một LF cuối) của nguyên văn `ke_khai` bằng một trong các khóa `khoa` → Ok(vân tay khóa đã
/// khớp) / Err(câu).
pub fn kiem(ke_khai: &[u8], chu_ky: &[u8], khoa: &[Khoa]) -> Result<String, String> {
    if khoa.is_empty() {
        return Err(
            "bản máy thợ này chưa nhúng khóa công khai nào (rust/crates/tho/khoa_ky.txt trống lúc dựng) — không nhận bộ nào".into(),
        );
    }
    let ky = std::str::from_utf8(chu_ky.strip_suffix(b"\n").unwrap_or(chu_ky))
        .ok()
        .filter(|s| s.len() == 128)
        .and_then(byte_hex)
        .ok_or_else(|| format!("{TEN_CHU_KY} dạng lạ (cần 128 ký tự hex)"))?;
    // graviola cần CPU có AVX2 / ADX (x86_64 từ khoảng 2014) — thiếu thì nó dừng cả tiến trình: hỏi trước
    if !graviola::util::is_cpu_supported() {
        return Err(
            "CPU máy này thiếu lệnh (AVX2 / ADX) mà thư viện kiểm chữ ký cần — không kiểm được chữ ký nên không tự cập nhật; cài lại tay"
                .into(),
        );
    }
    for k in khoa {
        if Ed25519VerifyingKey::from_bytes(k).is_ok_and(|v| v.verify(&ky, ke_khai).is_ok()) {
            return Ok(van_tay(k));
        }
    }
    Err(format!("{TEN_CHU_KY} không khớp khóa công khai nào nhúng trong máy thợ"))
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use graviola::signing::eddsa::Ed25519SigningKey;

    /// Khóa ký thử từ hạt `h` → (khóa bí mật, khóa công khai).
    pub(crate) fn cap(h: u8) -> (Ed25519SigningKey, Khoa) {
        let k = Ed25519SigningKey::from_bytes(&[h; 32]).unwrap();
        let p = k.public_key().as_bytes();
        (k, p)
    }

    pub(crate) fn ky(k: &Ed25519SigningKey, b: &[u8]) -> Vec<u8> {
        py::hex(&k.sign(b)).into_bytes()
    }

    fn ke_khai(tep: &str) -> String {
        format!(
            "{DONG_DAU}\nkieu_may=windows-x86_64\nphat=1764400000\ncommit={}\n{tep}",
            "c".repeat(40)
        )
    }

    #[test]
    fn khoa_nhung_doc_duoc_va_dong_la_bo_qua() {
        // tệp thật: mọi dòng không phải chú thích phải là khóa đúng dạng (dòng hỏng = khóa mất lặng lẽ)
        let dong = KHOA_NHUNG
            .lines()
            .map(str::trim)
            .filter(|d| !d.is_empty() && !d.starts_with('#'))
            .count();
        assert_eq!(khoa_nhung().len(), dong);
        let a = "ab".repeat(32);
        let k = doc_khoa(&format!(
            "# x\n\n{a}  máy quản trị 29/11\n  {}\n{}\nxyz\n",
            "0".repeat(64),
            "AB".repeat(32)
        ));
        assert_eq!(k, vec![[0xab; 32], [0; 32]], "hex hoa / dòng lạ bỏ qua");
    }

    #[test]
    fn chu_ky_dung_sai_thieu_khoa_la() {
        let (k1, p1) = cap(1);
        let (k2, p2) = cap(2);
        let (k3, _) = cap(3);
        let b = ke_khai(&format!("tep={}  banin-tho.exe\n", "a".repeat(64)));
        let s = ky(&k1, b.as_bytes());
        assert_eq!(kiem(b.as_bytes(), &s, &[p1]), Ok(van_tay(&p1)));
        // nhiều khóa (xoay vòng): khóa nào khớp cũng nhận
        assert_eq!(kiem(b.as_bytes(), &ky(&k2, b.as_bytes()), &[p1, p2]), Ok(van_tay(&p2)));
        let mut s_lf = s.clone();
        s_lf.push(b'\n');
        assert!(kiem(b.as_bytes(), &s_lf, &[p1]).is_ok());
        // khóa lạ
        assert!(
            kiem(b.as_bytes(), &ky(&k3, b.as_bytes()), &[p1, p2])
                .unwrap_err()
                .contains("không khớp")
        );
        // kê khai bị sửa một byte
        let sua = b.replace("phat=1764400000", "phat=1764400001");
        assert!(kiem(sua.as_bytes(), &s, &[p1]).unwrap_err().contains("không khớp"));
        // chữ ký hỏng dạng / thiếu / không có khóa nhúng
        for la in [
            &b""[..],
            b"zz",
            &s[..127],
            &[s.as_slice(), b"\n\n"].concat(),
            &s.to_ascii_uppercase(),
        ] {
            assert!(kiem(b.as_bytes(), la, &[p1]).unwrap_err().contains("dạng lạ"), "{la:?}");
        }
        let mut lat = s.clone();
        lat[0] = if lat[0] == b'0' { b'1' } else { b'0' };
        assert!(kiem(b.as_bytes(), &lat, &[p1]).is_err());
        assert!(kiem(b.as_bytes(), &s, &[]).unwrap_err().contains("chưa nhúng khóa"));
    }

    #[test]
    fn doc_ke_khai_chat() {
        let a = "a".repeat(64);
        let kk = doc_ke_khai(ke_khai(&format!("tep={a}  banin-tho.exe\ntep={a}  NGUON\n")).as_bytes()).unwrap();
        assert_eq!(
            kk,
            KeKhai {
                kieu_may: "windows-x86_64".into(),
                phat: 1_764_400_000,
                commit: "c".repeat(40),
                tep: vec![("banin-tho.exe".into(), a.clone()), ("NGUON".into(), a.clone())],
            }
        );
        let dung = ke_khai(&format!("tep={a}  x.exe\n"));
        assert!(doc_ke_khai(dung.as_bytes()).is_some());
        for la in [
            dung.replace(DONG_DAU, "banin-tho-ke-khai 2"),
            dung.replace("kieu_may=windows-x86_64\n", ""),
            dung.replace("phat=1764400000", "phat="),
            dung.replace("phat=1764400000", "phat=-1"),
            dung.replace("phat=1764400000", "phat=99999999999999999999"),
            dung.replace("kieu_may=windows-x86_64", "kieu_may=Windows x86"),
            dung.replace("commit=c", "commit=g"),
            format!("{dung}phat=1\n"),
            format!("{dung}la=1\n"),
            format!("{dung}tep={a}  x.exe\n"),
            format!("{dung}tep={a}  SHA256SUMS\n"),
            format!("{dung}tep={a}  KE_KHAI\n"),
            format!("{dung}tep={a}  ../x\n"),
            format!("{dung}tep={a} x\n"),
            ke_khai(""),
            dung.replace('\n', "\r\n"),
            dung.replace("x.exe", "xé.exe"),
            String::new(),
        ] {
            assert_eq!(doc_ke_khai(la.as_bytes()), None, "{la:?}");
        }
    }

    #[test]
    fn kieu_may_va_van_tay() {
        assert_eq!(kieu_may_nay(), format!("{}-{}", std::env::consts::OS, std::env::consts::ARCH));
        let (_, p) = cap(1);
        assert_eq!(van_tay(&p).len(), 16);
        assert_eq!(van_tay(&p), py::hex(&Sha256::digest(p))[..16]);
    }
}
