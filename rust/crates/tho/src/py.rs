//! Những phép chuỗi / đường dẫn của Python mà máy thợ dùng: cắt theo ký tự, `bo_chay.cau_loi`, `fnmatch` của Windows,
//! `subprocess.list2cmdline`, `round()`, uuid4, sha256 của file.

use std::fs;
use std::io::{self, Read};
use std::path::Path;

use loi::py;
use sha2::{Digest, Sha256};

/// `s[:n]` (theo ký tự)
pub fn dau(s: &str, n: usize) -> &str {
    match s.char_indices().nth(n) {
        Some((i, _)) => s.get(..i).unwrap_or(s),
        None => s,
    }
}

/// `s[-n:]` (theo ký tự); n = 0 → cả chuỗi như Python (`s[-0:]`)
pub fn duoi(s: &str, n: usize) -> &str {
    if n == 0 {
        return s;
    }
    match s.char_indices().rev().nth(n - 1) {
        Some((i, _)) => s.get(i..).unwrap_or(s),
        None => s,
    }
}

/// Câu đầu của `bo_chay.CAU_THEO_APP`: câu Bước 5 viết cho người chạy lệnh → thứ người dùng app bấm được.
const CAU_THEO_APP: &[(&str, &str)] = &[("chạy với --tach-chua-dat", "chọn chế độ Tách")];

/// `tho.cau_loi(log, goc)` = `bo_chay.cau_loi(log, goc).replace('Bước 5', 'Bước 4')`: dòng ✗ cuối của nhật ký, bỏ đường dẫn vùng tạm.
pub fn cau_loi(log: &str, goc: &str) -> String {
    let dong: Vec<&str> = py::cac_dong(log).map(py::cat).filter(|d| d.starts_with('✗')).collect();
    let Some(cuoi) = dong.last() else {
        return "Bước 5 dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.".replace("Bước 5", "Bước 4");
    };
    let mut cau = py::cat(cuoi.trim_start_matches(['✗', ' '])).to_string();
    for duong in [goc.to_string(), goc.replace('\\', "/")] {
        cau = cau.replace(&duong, "").replace(&duong.to_lowercase(), "");
    }
    for (cua_lenh, cua_app) in CAU_THEO_APP {
        cau = cau.replace(cua_lenh, cua_app);
    }
    dau(&cau, 1000).replace("Bước 5", "Bước 4")
}

/// `os.path.normcase` của Windows: chữ thường, "/" → "\"; nơi khác giữ nguyên.
fn normcase(s: &str) -> String {
    if cfg!(windows) {
        s.to_lowercase().replace('/', "\\")
    } else {
        s.to_string()
    }
}

/// `fnmatch.translate` → mẫu regex khớp cả chuỗi.
fn dich_fnmatch(mau: &str) -> String {
    let c: Vec<char> = mau.chars().collect();
    let mut ra = String::from("(?s)^");
    let mut i = 0;
    while let Some(&ch) = c.get(i) {
        i += 1;
        match ch {
            '*' => {
                while c.get(i) == Some(&'*') {
                    i += 1;
                }
                ra.push_str(".*");
            }
            '?' => ra.push('.'),
            '[' => {
                let mut j = i;
                if c.get(j) == Some(&'!') {
                    j += 1;
                }
                if c.get(j) == Some(&']') {
                    j += 1;
                }
                while c.get(j).is_some_and(|x| *x != ']') {
                    j += 1;
                }
                if j >= c.len() {
                    ra.push_str(r"\[");
                    continue;
                }
                let mut nhom: Vec<char> = c.get(i..j).unwrap_or_default().to_vec();
                i = j + 1;
                let phu = nhom.first() == Some(&'!');
                if phu {
                    nhom.remove(0);
                }
                if nhom.is_empty() {
                    // "[]" không khớp gì, "[!]" khớp mọi ký tự
                    ra.push_str(if phu { "." } else { "[^\\s\\S]" });
                    continue;
                }
                ra.push('[');
                if phu {
                    ra.push('^');
                }
                for x in nhom {
                    if matches!(x, '\\' | '[' | ']' | '&' | '~' | '^') {
                        ra.push('\\');
                    }
                    ra.push(x);
                }
                ra.push(']');
            }
            x => ra.push_str(&regex::escape(&x.to_string())),
        }
    }
    ra.push('$');
    ra
}

/// `fnmatch.fnmatch(ten, mau)` (Windows: không phân biệt hoa thường, "/" và "\" như nhau). Mẫu không dịch được → không khớp.
pub fn fnmatch(ten: &str, mau: &str) -> bool {
    regex::Regex::new(&dich_fnmatch(&normcase(mau))).is_ok_and(|r| r.is_match(&normcase(ten)))
}

/// `subprocess.list2cmdline`: dòng lệnh Windows theo quy tắc của trình C (MS C runtime).
pub fn list2cmdline<S: AsRef<str>>(ds: &[S]) -> String {
    let mut ra = String::new();
    for (k, a) in ds.iter().enumerate() {
        let a = a.as_ref();
        if k > 0 {
            ra.push(' ');
        }
        let ngoac = a.is_empty() || a.contains([' ', '\t']);
        if ngoac {
            ra.push('"');
        }
        let mut gach = 0usize;
        for ch in a.chars() {
            match ch {
                '\\' => gach += 1,
                '"' => {
                    ra.extend(std::iter::repeat_n('\\', gach * 2 + 1));
                    ra.push('"');
                    gach = 0;
                }
                x => {
                    ra.extend(std::iter::repeat_n('\\', gach));
                    gach = 0;
                    ra.push(x);
                }
            }
        }
        ra.extend(std::iter::repeat_n('\\', if ngoac { gach * 2 } else { gach }));
        if ngoac {
            ra.push('"');
        }
    }
    ra
}

/// `round(x)` → số nguyên (nửa về số chẵn).
pub fn tron(x: f64) -> i64 {
    x.round_ties_even() as i64
}

/// `str(uuid.uuid4())`; không lấy được số ngẫu nhiên của hệ điều hành → lỗi.
pub fn uuid4() -> io::Result<String> {
    let mut b = [0u8; 16];
    getrandom::fill(&mut b).map_err(|_| io::Error::other("không lấy được số ngẫu nhiên"))?;
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    let h: String = b.iter().map(|x| format!("{x:02x}")).collect();
    Ok(format!(
        "{}-{}-{}-{}-{}",
        h.get(..8).unwrap_or_default(),
        h.get(8..12).unwrap_or_default(),
        h.get(12..16).unwrap_or_default(),
        h.get(16..20).unwrap_or_default(),
        h.get(20..).unwrap_or_default()
    ))
}

/// Chuỗi hex ngẫu nhiên `n` byte (tên thư mục tạm).
pub fn ngau_nhien(n: usize) -> io::Result<String> {
    let mut b = vec![0u8; n];
    getrandom::fill(&mut b).map_err(|_| io::Error::other("không lấy được số ngẫu nhiên"))?;
    Ok(b.iter().map(|x| format!("{x:02x}")).collect())
}

pub fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

/// `tho.bam`: sha256 hex của file, đọc theo khúc 1 MB.
pub fn bam(duong: &Path) -> io::Result<String> {
    let mut f = fs::File::open(duong)?;
    let mut h = Sha256::new();
    let mut buf = vec![0u8; 1024 * 1024];
    loop {
        let n = f.read(&mut buf)?;
        if n == 0 {
            break;
        }
        h.update(buf.get(..n).unwrap_or_default());
    }
    Ok(hex(&h.finalize()))
}

/// Đuôi file như `Path.suffix.lower()`: tên bắt đầu bằng "." mà không còn dấu chấm nào khác thì không có đuôi.
pub fn duoi_tep(ten: &str) -> String {
    let t = ten.trim_end_matches('.');
    if t.len() != ten.len() {
        return String::new();
    }
    match ten.rfind('.') {
        Some(0) | None => String::new(),
        Some(i) => ten.get(i..).unwrap_or_default().to_lowercase(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cat_theo_ky_tu() {
        assert_eq!(dau("Thôn Ấ", 4), "Thôn");
        assert_eq!(dau("ab", 5), "ab");
        assert_eq!(duoi("Thôn Ấ", 2), " Ấ");
        assert_eq!(duoi("ab", 5), "ab");
        assert_eq!(duoi("ab", 0), "ab");
    }

    #[test]
    fn cau_loi_nhu_bo_chay() {
        assert_eq!(
            cau_loi("   • a\n", r"C:\T\goc"),
            "Bước 4 dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc."
        );
        let log = "✗ cũ\r\n  ✗  Không thấy C:\\T\\goc\\data hay c:/t/goc/x, chạy với --tach-chua-dat (Bước 5)  \n✅ xong";
        assert_eq!(cau_loi(log, r"C:\T\goc"), "Không thấy \\data hay /x, chọn chế độ Tách (Bước 4)");
        let dai = format!("✗ {}", "ă".repeat(1200));
        assert_eq!(cau_loi(&dai, "x").chars().count(), 1000);
    }

    #[test]
    fn fnmatch_windows() {
        assert!(fnmatch("ban_do/bo_a/raw/81.raw.json", "*/raw/*"));
        assert!(fnmatch("ban_do/bo_a/microstation_1.PID", "*.pid") == cfg!(windows));
        assert!(!fnmatch("ban_do/bo_a/81.json", "*/raw/*"));
        assert!(fnmatch("a1.txt", "a[0-9].txt") && !fnmatch("ab.txt", "a[!a-z].txt") && fnmatch("a[.txt", "a[.txt"));
        assert!(fnmatch("a.b", "a?b") && !fnmatch("a.b", "a[]b"));
    }

    #[test]
    fn list2cmdline_nhu_subprocess() {
        assert_eq!(
            list2cmdline(&["giu-chay", "--may-chu", "https://x"]),
            "giu-chay --may-chu https://x"
        );
        assert_eq!(
            list2cmdline(&["a b", "", r"C:\a b\", r#"x"y"#, r"a\\b"]),
            r#""a b" "" "C:\a b\\" x\"y a\\b"#
        );
    }

    #[test]
    fn so_va_duoi() {
        assert_eq!((tron(2.5), tron(3.5), tron(0.49)), (2, 4, 0));
        assert_eq!(duoi_tep("a.PDF"), ".pdf");
        assert_eq!(duoi_tep(".pdf"), "");
        assert_eq!(duoi_tep("a.b.tam"), ".tam");
        assert_eq!(duoi_tep("a."), "");
        let u = uuid4().unwrap_or_default();
        assert_eq!((u.len(), u.get(14..15)), (36, Some("4")));
    }
}
