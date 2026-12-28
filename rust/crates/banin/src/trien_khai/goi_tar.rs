//! `dua_len.goi_bo`: tar.gz các file của bộ Rust, tên tương đối, chủ root, quyền 644 — như `tarfile.open(dich, 'w:gz')` của Python
//! 3.13 (định dạng PAX: mỗi file một header mở rộng `mtime=<số thực>`, tên dài / không ASCII vào bản ghi `path`; khối 512, đệm tới bội
//! 10240). Phần tar trùng từng byte với bản Python; gzip mức 9 của zlib-rs có thể khác byte zlib (giải nén ra cùng tar), header gzip cùng
//! dạng (tên file bỏ .gz, giờ, hệ 255).

use std::fs;
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::time::UNIX_EPOCH;

use cau_hinh::tep;
use flate2::{Compression, GzBuilder};

const KHOI: usize = 512;
const BAN_GHI: usize = 20 * KHOI;

/// Lỗi gói: io, hay dạng bản Rust chưa làm (liên kết, tên không phải Unicode) — nơi gọi nhường.
#[derive(Debug)]
pub enum LoiGoi {
    Io(io::Error),
    La(&'static str),
}

impl From<io::Error> for LoiGoi {
    fn from(e: io::Error) -> LoiGoi {
        LoiGoi::Io(e)
    }
}

/// `sorted(d.rglob('*'))` lọc `is_file()`; gặp liên kết (tarfile ghi thành liên kết) → La.
pub fn cac_tep(d: &Path) -> Result<Vec<PathBuf>, LoiGoi> {
    let mut ra = Vec::new();
    let mut cho = vec![d.to_path_buf()];
    while let Some(x) = cho.pop() {
        for e in fs::read_dir(&x)? {
            let p = e?.path();
            let m = fs::symlink_metadata(&p)?;
            if m.file_type().is_symlink() {
                return Err(LoiGoi::La("bộ Rust có liên kết"));
            }
            if p.to_str().is_none() {
                return Err(LoiGoi::La("tên file không phải Unicode"));
            }
            if m.is_dir() {
                cho.push(p);
            } else if m.is_file() {
                ra.push(p);
            }
        }
    }
    ra.sort_by_key(|p| tep::khoa_sap(p));
    Ok(ra)
}

/// `"%0*o" % (n - 1, x)` + NUL
fn itn(x: u64, n: usize) -> Vec<u8> {
    let mut b = format!("{x:0w$o}", w = n - 1).into_bytes();
    b.push(0);
    b
}

/// `stn(s, n, 'ascii', 'replace')`
fn stn(s: &str, n: usize) -> Vec<u8> {
    let mut b: Vec<u8> = s.chars().map(|c| if c.is_ascii() { c as u8 } else { b'?' }).take(n).collect();
    b.resize(n, 0);
    b
}

/// `TarInfo._create_header(info, USTAR_FORMAT, 'ascii', 'replace')` (loại không phải thiết bị: devmajor / devminor rỗng)
fn header(ten: &str, mode: u64, size: u64, mtime: u64, loai: u8, chu: &str) -> Vec<u8> {
    let mut b = Vec::with_capacity(KHOI);
    b.extend(stn(ten, 100));
    b.extend(itn(mode, 8));
    b.extend(itn(0, 8));
    b.extend(itn(0, 8));
    b.extend(itn(size, 12));
    b.extend(itn(mtime, 12));
    b.extend(b"        ");
    b.push(loai);
    b.extend(stn("", 100));
    b.extend(b"ustar\x0000");
    b.extend(stn(chu, 32));
    b.extend(stn(chu, 32));
    b.extend(stn("", 8));
    b.extend(stn("", 8));
    b.extend(stn("", 155));
    b.resize(KHOI, 0);
    let tong: u32 = b
        .iter()
        .enumerate()
        .map(|(i, x)| if (148..156).contains(&i) { 32 } else { u32::from(*x) })
        .sum();
    let chk = format!("{tong:06o}\0").into_bytes();
    if let Some(o) = b.get_mut(148..155) {
        o.copy_from_slice(chk.get(..7).unwrap_or_default());
    }
    b
}

fn dem(b: &mut Vec<u8>) {
    let du = b.len() % KHOI;
    if du > 0 {
        b.resize(b.len() + KHOI - du, 0);
    }
}

/// `str(float)` của Python cho mốc giờ (không bao giờ dạng mũ ở cỡ này): số nguyên thêm ".0".
fn chu_thuc(x: f64) -> String {
    let s = format!("{x}");
    if s.contains(['.', 'e', 'E', 'n', 'i']) {
        s
    } else {
        format!("{s}.0")
    }
}

/// Bản ghi PAX: "<dài> <khóa>=<giá trị>\n", dài tính cả chính nó.
fn ban_ghi(khoa: &str, gia_tri: &str) -> Vec<u8> {
    let l = khoa.len() + gia_tri.len() + 3;
    let mut p = 0usize;
    let n = loop {
        let n = l + p.to_string().len();
        if n == p {
            break n;
        }
        p = n;
    };
    format!("{n} {khoa}={gia_tri}\n").into_bytes()
}

/// Các byte tar của một file: header PAX + header ustar + nội dung đệm.
fn mot_tep(ten: &str, noi_dung: &[u8], mtime: f64) -> Vec<u8> {
    let mut pax = Vec::new();
    if !ten.is_ascii() || ten.chars().count() > 100 {
        pax.extend(ban_ghi("path", ten));
    }
    let size = noi_dung.len() as u64;
    let size_ustar = if size < 8u64.pow(11) {
        size
    } else {
        pax.extend(ban_ghi("size", &size.to_string()));
        0
    };
    let tron = mtime.round_ties_even();
    #[allow(clippy::cast_possible_truncation, clippy::cast_sign_loss)]
    let mtime_ustar = if (0.0..8f64.powi(11)).contains(&tron) { tron as u64 } else { 0 };
    pax.extend(ban_ghi("mtime", &chu_thuc(mtime)));
    let mut b = header("././@PaxHeader", 0, pax.len() as u64, 0, b'x', "");
    b.extend(&pax);
    dem(&mut b);
    b.extend(header(ten, 0o644, size_ustar, mtime_ustar, b'0', "root"));
    b.extend(noi_dung);
    dem(&mut b);
    b
}

/// tar (chưa nén) các file của thư mục `d`, tên trong gói có tiền tố `tien_to` (bản web: "ui/web/dist/").
pub fn tar_tien_to(d: &Path, tien_to: &str) -> Result<Vec<u8>, LoiGoi> {
    let mut b = Vec::new();
    for p in cac_tep(d)? {
        let ten = p.strip_prefix(d).map_err(|_| LoiGoi::La("đường dẫn lạ"))?;
        let ten: Vec<String> = ten.components().map(|c| c.as_os_str().to_string_lossy().into_owned()).collect();
        let ten = format!("{tien_to}{}", ten.join("/"));
        let m = fs::symlink_metadata(&p)?.modified()?;
        let t = m.duration_since(UNIX_EPOCH).map_err(|_| LoiGoi::La("giờ sửa trước 1970"))?;
        // os.lstat().st_mtime của CPython: giây + nano * 1e-9
        #[allow(clippy::cast_precision_loss)]
        let mtime = t.as_secs() as f64 + f64::from(t.subsec_nanos()) * 1e-9;
        b.extend(mot_tep(&ten, &fs::read(&p)?, mtime));
    }
    b.resize(b.len() + 2 * KHOI, 0);
    let du = b.len() % BAN_GHI;
    if du > 0 {
        b.resize(b.len() + BAN_GHI - du, 0);
    }
    Ok(b)
}

/// `goi_bo(thu_muc, dich, tien_to)` của dua_len.py.
pub fn goi_bo_tien_to(thu_muc: &Path, dich: &Path, tien_to: &str) -> Result<(), LoiGoi> {
    let b = tar_tien_to(thu_muc, tien_to)?;
    let ten = tep::ten(dich);
    let ten = ten.strip_suffix(".gz").unwrap_or(&ten).to_string();
    let gio = std::time::SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs());
    let mut gz = GzBuilder::new()
        .filename(ten.into_bytes())
        .mtime(u32::try_from(gio).unwrap_or(0))
        .operating_system(255)
        .write(fs::File::create(dich)?, Compression::best());
    gz.write_all(&b)?;
    gz.finish()?.flush()?;
    Ok(())
}

/// `goi_bo(thu_muc, dich)`.
pub fn goi_bo(thu_muc: &Path, dich: &Path) -> Result<(), LoiGoi> {
    goi_bo_tien_to(thu_muc, dich, "")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ban_ghi_pax_dem_ca_chinh_no() {
        assert_eq!(ban_ghi("mtime", "1795508846.3959787"), b"28 mtime=1795508846.3959787\n");
        assert_eq!(chu_thuc(1_795_508_846.0), "1795508846.0");
        // 98 byte + số dài: 99 (2 chữ số) → 100 (3 chữ số) → 101: như vòng lặp của tarfile
        assert_eq!(ban_ghi("path", &"a".repeat(91)).len(), 101);
        assert!(ban_ghi("path", &"a".repeat(91)).starts_with(b"101 path="));
    }

    #[test]
    fn header_nhu_tarfile() {
        // tarfile của Python 3.13: chksum 010570 cho a.txt cỡ 3, mtime 15301245156
        let h = header("a.txt", 0o644, 3, 0o15301245156, b'0', "root");
        assert_eq!(h.len(), KHOI);
        assert_eq!(h.get(148..156), Some(&b"010570\0 "[..]));
        let p = header("././@PaxHeader", 0, 28, 0, b'x', "");
        assert_eq!(p.get(148..156), Some(&b"010212\0 "[..]));
        let t = mot_tep("a.txt", b"hi\n", 1_795_508_846.395_978_7);
        assert_eq!(t.len(), 4 * KHOI);
        assert_eq!(t.get(KHOI..KHOI + 28), Some(&b"28 mtime=1795508846.3959787\n"[..]));
    }
}
