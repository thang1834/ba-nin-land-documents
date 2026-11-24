//! Tham số argparse của ba script triển khai: một tham số vị trí (`may`) + các tham số tên. Bản Rust chỉ nhận dạng viết đủ (tên đúng như
//! khai hay `--ten=giá trị`, lặp lấy lần cuối), giá trị không bắt đầu bằng "-". Dạng khác (viết tắt, `--`, -h, thiếu / thừa tham số, thiếu
//! tham số bắt buộc, hai tham số loại trừ nhau, cờ kèm `=`…) → None: nhường bản Python (in đúng câu lỗi / trợ giúp của argparse).

use std::collections::HashMap;

/// Số giá trị của một tham số.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Kieu {
    /// store_true
    Co,
    /// một giá trị
    Mot,
    /// nargs='?', const='': có giá trị theo sau thì lấy, không thì ''
    TuyChon,
}

/// Tham số đã đọc: vị trí + {tên: giá trị} (cờ: "").
#[derive(Debug, Default, Clone, PartialEq, Eq)]
pub struct ThamSo {
    pub vi_tri: String,
    gia_tri: HashMap<&'static str, String>,
}

impl ThamSo {
    /// Cờ / tham số có mặt
    pub fn co(&self, ten: &str) -> bool {
        self.gia_tri.contains_key(ten)
    }

    /// Giá trị (None: không có mặt)
    pub fn mot(&self, ten: &str) -> Option<&str> {
        self.gia_tri.get(ten).map(String::as_str)
    }
}

fn la_ten(s: &str) -> bool {
    s.starts_with('-')
}

/// argv (sau tên lệnh) → tham số; dạng chưa chắc → None.
pub fn doc(argv: &[String], khai: &[(&'static str, Kieu)], bat_buoc: &[&str], loai_tru: &[[&str; 2]]) -> Option<ThamSo> {
    let mut ts = ThamSo::default();
    let mut vi_tri = None;
    let mut i = 0;
    while let Some(a) = argv.get(i) {
        i += 1;
        if !la_ten(a) {
            if vi_tri.is_some() {
                return None;
            }
            vi_tri = Some(a.clone());
            continue;
        }
        let (ten, sau_bang) = match a.split_once('=') {
            Some((t, v)) => (t, Some(v.to_string())),
            None => (a.as_str(), None),
        };
        let (ten, kieu) = khai.iter().find(|(t, _)| *t == ten).copied()?;
        let v = match (kieu, sau_bang) {
            (Kieu::Co, Some(_)) => return None,
            (Kieu::Co, None) => String::new(),
            (_, Some(v)) => v,
            (Kieu::Mot, None) => {
                let v = argv.get(i).filter(|v| !la_ten(v))?.clone();
                i += 1;
                v
            }
            (Kieu::TuyChon, None) => match argv.get(i).filter(|v| !la_ten(v)) {
                Some(v) => {
                    i += 1;
                    v.clone()
                }
                None => String::new(),
            },
        };
        ts.gia_tri.insert(ten, v);
    }
    if bat_buoc.iter().any(|t| !ts.co(t)) || loai_tru.iter().any(|[a, b]| ts.co(a) && ts.co(b)) {
        return None;
    }
    ts.vi_tri = vi_tri?;
    Some(ts)
}

#[cfg(test)]
mod tests {
    use super::*;

    const KHAI: [(&str, Kieu); 4] = [
        ("--khoa", Kieu::Mot),
        ("--rust-ci", Kieu::TuyChon),
        ("--rust", Kieu::Mot),
        ("--chi-in", Kieu::Co),
    ];

    fn v(s: &str) -> Vec<String> {
        s.split(' ').map(str::to_string).collect()
    }

    fn doc_thu(s: &str) -> Option<ThamSo> {
        doc(&v(s), &KHAI, &["--khoa"], &[["--rust-ci", "--rust"]])
    }

    #[test]
    fn nhu_argparse() {
        let ts = doc_thu("u@m --khoa k --khoa=k2 --rust-ci --chi-in").unwrap_or_default();
        assert_eq!(
            (ts.vi_tri.as_str(), ts.mot("--khoa"), ts.mot("--rust-ci")),
            ("u@m", Some("k2"), Some(""))
        );
        assert!(ts.co("--chi-in") && !ts.co("--rust"));
        // nargs='?' nuốt giá trị theo sau như argparse
        assert_eq!(
            doc_thu("--rust-ci D u@m --khoa k").and_then(|t| t.mot("--rust-ci").map(str::to_string)),
            Some("D".to_string())
        );
        assert_eq!(
            doc_thu("u@m --khoa k --rust-ci=").and_then(|t| t.mot("--rust-ci").map(str::to_string)),
            Some(String::new())
        );
    }

    #[test]
    fn dang_la_thi_nhuong() {
        for s in [
            "--rust-ci u@m --khoa k", // --rust-ci nuốt u@m: thiếu tham số vị trí
            "u@m --kho k",
            "u@m --khoa k -h",
            "u@m v@n --khoa k",
            "u@m",
            "u@m --khoa -k",
            "u@m --khoa k --rust-ci --rust x",
            "u@m --khoa k --chi-in=1",
            "u@m --khoa k --",
        ] {
            assert_eq!(doc_thu(s), None, "{s}");
        }
    }
}
