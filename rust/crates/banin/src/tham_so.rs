//! Đọc tham số dòng lệnh như argparse của script Python: tên đầy đủ hay viết tắt, `--a=b`, lặp thì lấy lần cuối, cùng câu lỗi, mã thoát 2.
//! Không có tham số vị trí (các bước không dùng).

use std::collections::HashMap;

use cau_hinh::json::repr_chu;
use loi::py;

pub enum Kieu {
    /// một giá trị
    Mot,
    /// store_true
    Co,
    Chon(&'static [&'static str]),
    /// type=int
    SoNguyen,
    /// nargs='+', action='extend'
    Nhieu,
    /// nargs='*': không giá trị nào cũng được; lặp thì lấy lần cuối
    CoTheRong,
}

pub struct ThamSo {
    /// Các tên; tên đầu là khóa để lấy giá trị.
    pub ten: &'static [&'static str],
    pub kieu: Kieu,
    /// Chữ đại diện giá trị trong trợ giúp
    pub gia_tri: &'static str,
    pub giup: &'static str,
    pub bat_buoc: bool,
    /// Tên nhóm loại trừ nhau
    pub nhom: &'static str,
}

/// Một tham số kiểu thường gặp.
pub const fn mot(ten: &'static [&'static str], kieu: Kieu, gia_tri: &'static str, giup: &'static str) -> ThamSo {
    ThamSo {
        ten,
        kieu,
        gia_tri,
        giup,
        bat_buoc: false,
        nhom: "",
    }
}

/// `config.them_tham_so_dia_ban`
pub const DIA_BAN: ThamSo = mot(
    &["--dia-ban"],
    Kieu::Mot,
    "TINH/PHUONG",
    "Địa bàn đang làm, ví dụ bac_ninh/viet_yen (mặc định: biến GTDD_DIA_BAN hoặc data/cau_hinh.json)",
);

pub struct Lenh {
    /// Tên lệnh con: "buoc-0"
    pub ten: &'static str,
    pub mo_ta: &'static str,
    pub tham_so: Vec<ThamSo>,
}

/// Dừng trước khi chạy: -h (mã 0) hoặc tham số sai (mã 2).
#[derive(Debug, PartialEq, Eq)]
pub enum Thoat {
    GiupDo(String),
    Sai(String),
}

/// Giá trị đã đọc, theo tên đầu của tham số.
#[derive(Debug, Default)]
pub struct GiaTri(HashMap<&'static str, Vec<String>>);

impl GiaTri {
    /// Giá trị cuối; không truyền → None
    pub fn lay(&self, ten: &str) -> Option<&str> {
        self.0.get(ten).and_then(|v| v.last()).map(String::as_str)
    }

    /// Cờ đã bật
    pub fn co(&self, ten: &str) -> bool {
        self.0.contains_key(ten)
    }

    /// Mọi giá trị của tham số nhiều giá trị
    pub fn cac(&self, ten: &str) -> &[String] {
        self.0.get(ten).map_or(&[], Vec::as_slice)
    }
}

/// Số âm: là giá trị, không phải tên tham số (không tham số nào tên như số)
fn la_so_am(s: &str) -> bool {
    let Some(t) = s.strip_prefix('-') else {
        return false;
    };
    let so = |x: &str| !x.is_empty() && x.bytes().all(|b| b.is_ascii_digit());
    match t.split_once('.') {
        Some((a, b)) => (a.is_empty() || so(a)) && so(b),
        None => so(t),
    }
}

/// Một đối số sau khi phân loại.
enum Loai {
    GiaTri,
    /// Tham số thứ i, kèm giá trị sau dấu "="
    Ten(usize, Option<String>),
    /// Giống tên tham số mà không có tham số nào như vậy
    La,
}

/// Vị trí của "-h" / "--help"
const GIUP: usize = usize::MAX;

impl Lenh {
    fn tim(&self, ten: &str) -> Option<usize> {
        if ten == "-h" || ten == "--help" {
            return Some(GIUP);
        }
        self.tham_so.iter().position(|t| t.ten.contains(&ten))
    }

    fn phan_loai(&self, s: &str) -> Result<Loai, Thoat> {
        if !s.starts_with('-') || s == "-" {
            return Ok(Loai::GiaTri);
        }
        if let Some(i) = self.tim(s) {
            return Ok(Loai::Ten(i, None));
        }
        let (dau, sau) = match s.split_once('=') {
            Some((a, b)) => (a, Some(b.to_string())),
            None => (s, None),
        };
        if let Some(i) = self.tim(dau).filter(|_| sau.is_some()) {
            return Ok(Loai::Ten(i, sau));
        }
        if s.starts_with("--") {
            let cac = self
                .tham_so
                .iter()
                .enumerate()
                .flat_map(|(i, t)| t.ten.iter().map(move |n| (i, *n)));
            let cac: Vec<(usize, &str)> = [(GIUP, "--help")]
                .into_iter()
                .chain(cac)
                .filter(|(_, n)| n.starts_with(dau))
                .collect();
            match cac[..] {
                [] => {}
                [(i, _)] => return Ok(Loai::Ten(i, sau)),
                _ => {
                    let ten: Vec<&str> = cac.iter().map(|x| x.1).collect();
                    return Err(self.sai(&format!("ambiguous option: {s} could match {}", ten.join(", "))));
                }
            }
        }
        Ok(if la_so_am(s) || s.contains(' ') { Loai::GiaTri } else { Loai::La })
    }

    pub fn doc(&self, argv: &[String]) -> Result<GiaTri, Thoat> {
        let het = argv.iter().position(|a| a == "--").unwrap_or(argv.len());
        let mut cac = Vec::new();
        for a in argv.get(..het).unwrap_or_default() {
            cac.push((a, self.phan_loai(a)?));
        }
        cac.extend(argv.iter().skip(het + 1).map(|a| (a, Loai::GiaTri)));
        let mut ra = GiaTri::default();
        let mut thua: Vec<&str> = Vec::new();
        let mut ds = cac.into_iter().peekable();
        while let Some((a, loai)) = ds.next() {
            let (i, kem) = match loai {
                Loai::Ten(i, kem) => (i, kem),
                Loai::GiaTri | Loai::La => {
                    thua.push(a);
                    continue;
                }
            };
            let Some(t) = self.tham_so.get(i) else {
                return Err(Thoat::GiupDo(self.giup_do()));
            };
            let loi = |cau: String| self.sai(&format!("argument {}: {cau}", t.ten.join("/")));
            let mut gt = Vec::new();
            match (&t.kieu, kem) {
                (Kieu::Co, None) => {}
                (Kieu::Co, Some(k)) => return Err(loi(format!("ignored explicit argument {}", repr_chu(&k)))),
                (_, Some(k)) => gt.push(k),
                (kieu, None) => {
                    while let Some((v, _)) = ds.next_if(|(_, l)| matches!(l, Loai::GiaTri)) {
                        gt.push(v.clone());
                        if !matches!(kieu, Kieu::Nhieu | Kieu::CoTheRong) {
                            break;
                        }
                    }
                    if gt.is_empty() && !matches!(kieu, Kieu::CoTheRong) {
                        let nhieu = if matches!(kieu, Kieu::Nhieu) { "at least one" } else { "one" };
                        return Err(loi(format!("expected {nhieu} argument")));
                    }
                }
            }
            for v in &gt {
                match &t.kieu {
                    Kieu::Chon(c) if !c.contains(&v.as_str()) => {
                        // argparse của Python 3.12 / 3.13 (máy chủ, máy quản trị): repr từng lựa chọn (3.14 đổi sang str)
                        let cac: Vec<String> = c.iter().map(|x| repr_chu(x)).collect();
                        return Err(loi(format!("invalid choice: {} (choose from {})", repr_chu(v), cac.join(", "))));
                    }
                    Kieu::SoNguyen if py::cat(v).parse::<i64>().is_err() => {
                        return Err(loi(format!("invalid int value: {}", repr_chu(v))));
                    }
                    _ => {}
                }
            }
            if let Some(k) = self.cung_nhom(t).find(|k| ra.co(k.ten[0])) {
                return Err(loi(format!("not allowed with argument {}", k.ten.join("/"))));
            }
            let cu = ra.0.entry(t.ten[0]).or_default();
            if matches!(t.kieu, Kieu::CoTheRong) {
                cu.clear();
            }
            cu.extend(gt);
        }
        let thieu: Vec<String> = self
            .tham_so
            .iter()
            .filter(|t| t.bat_buoc && !ra.co(t.ten[0]))
            .map(|t| t.ten.join("/"))
            .collect();
        if !thieu.is_empty() {
            return Err(self.sai(&format!("the following arguments are required: {}", thieu.join(", "))));
        }
        if !thua.is_empty() {
            return Err(self.sai(&format!("unrecognized arguments: {}", thua.join(" "))));
        }
        Ok(ra)
    }

    fn cung_nhom<'a>(&'a self, t: &'a ThamSo) -> impl Iterator<Item = &'a ThamSo> {
        self.tham_so
            .iter()
            .filter(move |k| !t.nhom.is_empty() && k.nhom == t.nhom && k.ten != t.ten)
    }

    /// `parser.error`
    pub fn sai(&self, cau: &str) -> Thoat {
        Thoat::Sai(format!("{}\nbanin {}: error: {cau}", self.cach_dung(), self.ten))
    }

    fn mot_dang(t: &ThamSo, ten: &str) -> String {
        match &t.kieu {
            Kieu::Co => ten.to_string(),
            Kieu::Chon(c) => format!("{ten} {{{}}}", c.join(",")),
            Kieu::Nhieu => format!("{ten} {0} [{0} ...]", t.gia_tri),
            Kieu::CoTheRong => format!("{ten} [{} ...]", t.gia_tri),
            Kieu::Mot | Kieu::SoNguyen => format!("{ten} {}", t.gia_tri),
        }
    }

    fn cach_dung(&self) -> String {
        let mot = |t: &ThamSo| {
            let d = Self::mot_dang(t, t.ten[0]);
            if t.bat_buoc { d } else { format!("[{d}]") }
        };
        let cac: Vec<String> = self.tham_so.iter().map(mot).collect();
        format!("usage: banin {} [-h] {}", self.ten, cac.join(" "))
    }

    fn giup_do(&self) -> String {
        let mut ra = format!(
            "{}\n\n{}\n\noptions:\n  -h, --help\n        show this help message and exit",
            self.cach_dung(),
            self.mo_ta
        );
        for t in &self.tham_so {
            let ten: Vec<String> = t.ten.iter().map(|n| Self::mot_dang(t, n)).collect();
            ra += &format!("\n  {}", ten.join(", "));
            if !t.giup.is_empty() {
                ra += &format!("\n        {}", t.giup);
            }
        }
        ra
    }
}

#[cfg(test)]
mod test {
    use super::*;

    fn lenh() -> Lenh {
        let mut bb = mot(&["--input"], Kieu::Mot, "INPUT", "");
        bb.bat_buoc = true;
        let nhom = |ten: &'static [&'static str]| ThamSo {
            nhom: "g",
            ..mot(ten, Kieu::Co, "", "")
        };
        Lenh {
            ten: "thu",
            mo_ta: "Thử",
            tham_so: vec![
                mot(&["--luong"], Kieu::Chon(&["excel", "ocr"]), "", "một luồng"),
                mot(&["--da-xu-ly"], Kieu::Mot, "DA_XU_LY", ""),
                mot(&["--da-xu-ly-sheet"], Kieu::Mot, "S", ""),
                mot(&["--dot", "--phien"], Kieu::Nhieu, "DOT", ""),
                mot(&["--so"], Kieu::SoNguyen, "SO", ""),
                nhom(&["--a"]),
                nhom(&["--b"]),
                bb,
            ],
        }
    }

    fn doc(s: &str) -> Result<GiaTri, Thoat> {
        lenh().doc(&s.split('|').filter(|x| !x.is_empty()).map(str::to_string).collect::<Vec<_>>())
    }

    fn cau(s: &str) -> String {
        match doc(s) {
            Err(Thoat::Sai(c)) => c.split("error: ").nth(1).unwrap().to_string(),
            x => format!("{x:?}"),
        }
    }

    #[test]
    fn doc_duoc() {
        let g = doc("--input|x|--luong=ocr|--phien|p1|p2|--dot|p3|--so|-5|--da-xu-ly|a b|--da-xu-ly|-c d|--a").unwrap();
        assert_eq!(
            (g.lay("--input"), g.lay("--luong"), g.lay("--so")),
            (Some("x"), Some("ocr"), Some("-5"))
        );
        assert_eq!(g.cac("--dot"), ["p1", "p2", "p3"]);
        assert_eq!(g.lay("--da-xu-ly"), Some("-c d"));
        assert!(g.co("--a") && !g.co("--b"));
        assert_eq!(doc("--inp|x|--lu|excel").unwrap().lay("--luong"), Some("excel"));
    }

    #[test]
    fn cau_loi() {
        let ca = [
            ("", "the following arguments are required: --input"),
            ("--input", "argument --input: expected one argument"),
            ("--input|--a", "argument --input: expected one argument"),
            ("--dot", "argument --dot/--phien: expected at least one argument"),
            ("--luong|x", "argument --luong: invalid choice: 'x' (choose from 'excel', 'ocr')"),
            ("--so|1.5", "argument --so: invalid int value: '1.5'"),
            ("--a|--b", "argument --b: not allowed with argument --a"),
            ("--a=1", "argument --a: ignored explicit argument '1'"),
            ("--da|x", "ambiguous option: --da could match --da-xu-ly, --da-xu-ly-sheet"),
            ("--input|x|y|--la|z", "unrecognized arguments: y --la z"),
            ("--input|x|--|y", "unrecognized arguments: y"),
        ];
        for (vao, ra) in ca {
            assert_eq!(cau(vao), ra, "{vao}");
        }
        assert!(matches!(doc("-h"), Err(Thoat::GiupDo(s)) if s.contains("--dot DOT [DOT ...], --phien")));
    }
}
