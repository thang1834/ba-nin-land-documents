//! Gói `.tar.gz` như `tarfile.open(dich, 'w:gz')` + `tar.add(d, arcname=d.lstrip('/'))`: file thường, thư mục (con xếp theo tên),
//! liên kết mềm giữ là liên kết; tên dài / có dấu qua bản ghi PAX `path`. Không gọi lệnh `tar` (GNU tar thoát mã 1 khi file đổi
//! giữa lúc đọc — sao lưu sẽ hỏng oan).

use std::fs;
use std::io::Write;
use std::path::Path;

use flate2::Compression;
use flate2::write::GzEncoder;

pub fn goi(dich: &Path, cac: &[(std::path::PathBuf, String)]) -> std::io::Result<()> {
    let f = fs::File::create(dich)?;
    let mut gz = GzEncoder::new(f, Compression::new(9));
    for (p, ten) in cac {
        them(&mut gz, p, ten)?;
    }
    gz.write_all(&[0u8; 1024])?;
    gz.finish()?.flush()
}

fn them(ra: &mut impl Write, p: &Path, ten: &str) -> std::io::Result<()> {
    let m = fs::symlink_metadata(p)?;
    let (mode, mtime, uid, gid) = thong_tin(&m);
    if m.file_type().is_symlink() {
        let dich = fs::read_link(p)?.to_string_lossy().into_owned();
        dau_muc(ra, ten, b'2', 0, mode, mtime, uid, gid, &dich)?;
    } else if m.is_dir() {
        dau_muc(ra, &format!("{ten}/"), b'5', 0, mode, mtime, uid, gid, "")?;
        let mut con: Vec<_> = fs::read_dir(p)?.flatten().map(|e| e.file_name()).collect();
        con.sort();
        for c in con {
            let c = c.to_string_lossy().into_owned();
            them(ra, &p.join(&c), &format!("{ten}/{c}"))?;
        }
    } else if m.is_file() {
        let b = fs::read(p)?;
        dau_muc(ra, ten, b'0', b.len() as u64, mode, mtime, uid, gid, "")?;
        ra.write_all(&b)?;
        let du = (512 - b.len() % 512) % 512;
        ra.write_all(&vec![0u8; du])?;
    }
    Ok(())
}

#[cfg(unix)]
fn thong_tin(m: &fs::Metadata) -> (u32, u64, u32, u32) {
    use std::os::unix::fs::MetadataExt;
    (m.mode() & 0o7777, m.mtime().max(0) as u64, m.uid(), m.gid())
}

#[cfg(not(unix))]
fn thong_tin(m: &fs::Metadata) -> (u32, u64, u32, u32) {
    let mtime = m
        .modified()
        .ok()
        .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
        .map_or(0, |d| d.as_secs());
    (if m.is_dir() { 0o755 } else { 0o644 }, mtime, 0, 0)
}

fn bat_phan(s: &mut [u8], gia_tri: u64, rong: usize) {
    let chu = format!("{:0w$o}\0", gia_tri, w = rong - 1);
    let b = chu.as_bytes();
    let n = b.len().min(s.len());
    s[..n].copy_from_slice(&b[b.len() - n..]);
}

#[allow(clippy::too_many_arguments)]
fn dau_muc(
    ra: &mut impl Write,
    ten: &str,
    loai: u8,
    co: u64,
    mode: u32,
    mtime: u64,
    uid: u32,
    gid: u32,
    lien_ket: &str,
) -> std::io::Result<()> {
    let can_pax = ten.len() > 100 || !ten.is_ascii() || lien_ket.len() > 100 || !lien_ket.is_ascii();
    if can_pax {
        let mut bg = String::new();
        for (k, v) in [("path", ten), ("linkpath", lien_ket)] {
            if v.is_empty() {
                continue;
            }
            let than = format!(" {k}={v}\n");
            // độ dài bản ghi gồm cả chữ số của chính nó
            let mut n = than.len() + 1;
            while format!("{n}{than}").len() != n {
                n = format!("{n}{than}").len();
            }
            bg.push_str(&format!("{n}{than}"));
        }
        khoi(ra, "././@PaxHeader", b'x', bg.len() as u64, 0o644, mtime, 0, 0, "")?;
        ra.write_all(bg.as_bytes())?;
        ra.write_all(&vec![0u8; (512 - bg.len() % 512) % 512])?;
    }
    let ten_ngan = cat_ascii(ten, 100);
    let lk_ngan = cat_ascii(lien_ket, 100);
    khoi(ra, &ten_ngan, loai, co, mode, mtime, uid, gid, &lk_ngan)
}

fn cat_ascii(s: &str, n: usize) -> String {
    s.chars().filter(char::is_ascii).take(n).collect()
}

#[allow(clippy::too_many_arguments)]
fn khoi(
    ra: &mut impl Write,
    ten: &str,
    loai: u8,
    co: u64,
    mode: u32,
    mtime: u64,
    uid: u32,
    gid: u32,
    lien_ket: &str,
) -> std::io::Result<()> {
    let mut h = [0u8; 512];
    let tb = ten.as_bytes();
    h[..tb.len().min(100)].copy_from_slice(&tb[..tb.len().min(100)]);
    bat_phan(&mut h[100..108], u64::from(mode), 8);
    bat_phan(&mut h[108..116], u64::from(uid), 8);
    bat_phan(&mut h[116..124], u64::from(gid), 8);
    bat_phan(&mut h[124..136], co, 12);
    bat_phan(&mut h[136..148], mtime, 12);
    h[148..156].copy_from_slice(b"        ");
    h[156] = loai;
    let lb = lien_ket.as_bytes();
    h[157..157 + lb.len().min(100)].copy_from_slice(&lb[..lb.len().min(100)]);
    h[257..263].copy_from_slice(b"ustar\0");
    h[263..265].copy_from_slice(b"00");
    let tong: u32 = h.iter().map(|&b| u32::from(b)).sum();
    let chu = format!("{tong:06o}\0 ");
    h[148..156].copy_from_slice(chu.as_bytes());
    ra.write_all(&h)
}
