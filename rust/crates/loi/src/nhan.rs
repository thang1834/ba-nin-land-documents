//! Nhãn chữ bản đồ: TCVN3, chữ chuyển mã hai lần, phân loại dòng (scripts/ban_do/nhan.py).

use std::collections::{HashMap, HashSet};

use crate::py::{self, cat, re};

/// Bảng TCVN3: ký tự cp1252 của byte → chữ Việt, xen kẽ từng cặp.
const TCVN3: &str = concat!(
    "¡Ă¢Â£Ê¤Ô¥Ơ¦Ư§Đ¨ă©âªê«ô¬ơ\u{ad}ư®đµà¶ả·ã¸á¹ạ»ằ¼ẳ½ẵ¾ắÆặÇầÈẩÉẫÊấËậÌèÎẻÏẽÐéÑẹÒềÓểÔễÕếÖệ×ìØỉÜĩÝíÞị",
    "ßòáỏâõãóäọåồæổçỗèốéộêờëởìỡíớîợïùñủòũóúôụõừöử÷ữøứùựúỳûỷüỹýýþỵ"
);
/// Vừa là chữ Việt Unicode hợp lệ vừa là mã TCVN3: không đủ để kết luận.
const MAP_MO: &str = "àáâãèéêìíòóôõùúýÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝ";
/// Byte 0x80–0x9F của cp1252 / cp1258; U+FFFD = không có (byte giữ nguyên mã).
const C1_1252: &str = "€\u{fffd}‚ƒ„…†‡ˆ‰Š‹Œ\u{fffd}Ž\u{fffd}\u{fffd}‘’“”•–—˜™š›œ\u{fffd}žŸ";
const C1_1258: &str = "€\u{fffd}‚ƒ„…†‡ˆ‰\u{fffd}‹Œ\u{fffd}\u{fffd}\u{fffd}\u{fffd}‘’“”•–—˜™\u{fffd}›œ\u{fffd}\u{fffd}Ÿ";
/// Chỗ cp1258 khác Latin-1 ở 0xA0–0xFF.
const KHAC_1258: [(u8, char); 12] = [
    (0xc3, 'Ă'),
    (0xcc, '\u{300}'),
    (0xd0, 'Đ'),
    (0xd2, '\u{309}'),
    (0xd5, 'Ơ'),
    (0xdd, 'Ư'),
    (0xde, '\u{303}'),
    (0xe3, 'ă'),
    (0xec, '\u{301}'),
    (0xf0, 'đ'),
    (0xf2, '\u{323}'),
    (0xf5, 'ơ'),
];
const KHAC_1258_CUOI: [(u8, char); 2] = [(0xfd, 'ư'), (0xfe, '₫')];

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Ma {
    Unicode,
    Tcvn3,
}

/// Bảng tra theo mã ký tự U+00A0–U+00FF.
fn tra(c: char) -> Option<char> {
    static BANG: std::sync::LazyLock<[Option<char>; 96]> = std::sync::LazyLock::new(|| {
        let mut b = [None; 96];
        let mut ds = TCVN3.chars();
        while let (Some(k), Some(v)) = (ds.next(), ds.next()) {
            if let Some(o) = b.get_mut((u32::from(k) - 0xa0) as usize) {
                *o = Some(v);
            }
        }
        b
    });
    *BANG.get((u32::from(c) as usize).checked_sub(0xa0)?)?
}

/// `bang_ma`: 'unicode' / 'tcvn3' / None (ASCII hoặc chữ Latin-1 mập mờ)
pub fn bang_ma(s: &str) -> Option<Ma> {
    if s.is_ascii() {
        return None;
    }
    if s.chars().any(|c| c > '\u{ff}') {
        return Some(Ma::Unicode);
    }
    s.chars().any(|c| tra(c).is_some() && !MAP_MO.contains(c)).then_some(Ma::Tcvn3)
}

/// Byte của ký tự theo bảng mã; chữ ngoài bảng mà ≤ U+00FF là chính byte đó; còn lại → None.
fn byte(c: char, c1: &str, khac: impl Fn(char) -> Option<u8>) -> Option<u8> {
    if c.is_ascii() {
        return u8::try_from(u32::from(c)).ok();
    }
    if let Some(i) = c1.chars().position(|x| x == c && x != '\u{fffd}') {
        return u8::try_from(0x80 + i).ok();
    }
    khac(c).or_else(|| u8::try_from(u32::from(c)).ok())
}

fn byte_1258(c: char) -> Option<u8> {
    KHAC_1258.iter().chain(&KHAC_1258_CUOI).find(|(_, x)| *x == c).map(|(b, _)| *b)
}

/// Byte → ký tự như MicroStation trả (cp1252; byte không có trong cp1252 giữ nguyên mã).
fn chu_1252(b: u8) -> char {
    if (0x80..0xa0).contains(&b)
        && let Some(c) = C1_1252.chars().nth(usize::from(b - 0x80)).filter(|&c| c != '\u{fffd}')
    {
        return c;
    }
    char::from(b)
}

/// `go_ma_kep`: gỡ chữ bị chuyển mã hai lần
pub fn go_ma_kep(s: &str) -> String {
    if s.is_ascii() {
        return s.to_string();
    }
    let thay = s.replace("Â\u{e001}", "Ãˆ").replace("Ã\u{e001}", "Ã±");
    let Some(b) = thay.chars().map(|c| byte(c, C1_1252, |_| None)).collect::<Option<Vec<u8>>>() else {
        return s.to_string();
    };
    let Ok(u) = std::str::from_utf8(&b) else {
        return s.to_string();
    };
    let u = u.trim_start_matches('\u{feff}');
    match u.chars().map(|c| byte(c, C1_1258, byte_1258)).collect::<Option<Vec<u8>>>() {
        Some(t3) => t3.into_iter().map(chu_1252).collect(),
        None => u.to_string(),
    }
}

/// `sua_ky_tu_thay`: "∅" → "Ø" (ỉ), "~" → "Þ" (ị) sau chữ ở chuỗi 8 bit
pub fn sua_ky_tu_thay(s: &str) -> String {
    if s.is_ascii() && !s.contains('~') {
        return s.to_string();
    }
    if s.chars().any(|c| c > '\u{ff}' && c != '∅') {
        return s.replace('Ð', "Đ").replace('ð', "đ");
    }
    let mut truoc = ' ';
    s.chars()
        .map(|c| {
            let sau_chu = truoc.is_ascii_alphabetic() || ('\u{a1}'..='\u{fe}').contains(&truoc);
            truoc = c;
            match c {
                '∅' if sau_chu => 'Ø',
                '~' if sau_chu => 'Þ',
                _ => c,
            }
        })
        .collect()
}

/// `tcvn3_sang_unicode`
pub fn tcvn3_sang_unicode(s: &str, mac_dinh: Option<Ma>) -> String {
    if bang_ma(s).or(mac_dinh) == Some(Ma::Tcvn3) {
        s.chars().map(|c| tra(c).unwrap_or(c)).collect()
    } else {
        s.to_string()
    }
}

/// Đếm hai bảng mã; hòa thì lấy bảng gặp trước (Counter.most_common).
#[derive(Default, Clone, Copy)]
struct Dem {
    dau: Option<Ma>,
    unicode: usize,
    tcvn3: usize,
}

impl Dem {
    fn them(&mut self, m: Ma) {
        self.dau.get_or_insert(m);
        match m {
            Ma::Unicode => self.unicode += 1,
            Ma::Tcvn3 => self.tcvn3 += 1,
        }
    }

    fn nhieu_nhat(self) -> Option<Ma> {
        match self.unicode.cmp(&self.tcvn3) {
            std::cmp::Ordering::Less => Some(Ma::Tcvn3),
            std::cmp::Ordering::Equal => self.dau,
            std::cmp::Ordering::Greater => Some(Ma::Unicode),
        }
    }
}

/// Một nhãn: level và các dòng chữ.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Nhan {
    pub level: Option<String>,
    pub lines: Vec<String>,
}

/// `giai_ma_texts` → các dòng của từng nhãn
pub fn giai_ma_texts(texts: &[Nhan]) -> Vec<Vec<String>> {
    let dong: Vec<Vec<String>> = texts
        .iter()
        .map(|t| t.lines.iter().map(|l| sua_ky_tu_thay(&go_ma_kep(l))).collect())
        .collect();
    let khoa = |t: &Nhan| (t.level.clone(), t.lines.len() > 1);
    let mut nhom: HashMap<_, Dem> = HashMap::new();
    let mut tong = Dem::default();
    for (t, ds) in texts.iter().zip(&dong) {
        for m in ds.iter().filter_map(|l| bang_ma(l)) {
            nhom.entry(khoa(t)).or_default().them(m);
            tong.them(m);
        }
    }
    let ca_to = tong.nhieu_nhat();
    texts
        .iter()
        .zip(&dong)
        .map(|(t, ds)| {
            let md = nhom.get(&khoa(t)).map_or(ca_to, |d| d.nhieu_nhat());
            ds.iter().map(|l| tcvn3_sang_unicode(l, md)).collect()
        })
        .collect()
}

re!(SO_NGUYEN, r"^\d{1,5}$");
re!(SO_THAP_PHAN, r"^\d{1,7}[.,]\d{1,2}$");
re!(MA_DAT, r"^[A-Z]{2,4}(\+[A-Z]{2,4})*$");

#[derive(Debug, Clone, PartialEq)]
pub enum LoaiNhan {
    So(i64),
    DienTich(f64),
    LoaiDat(String),
    Ten(String),
    Khong,
}

/// `phan_loai`
pub fn phan_loai(dong: &str, ma_loai_dat: &HashSet<String>) -> LoaiNhan {
    let s = cat(dong);
    if SO_NGUYEN.is_match(s)
        && let Some(n) = py::so_nguyen(s)
    {
        return LoaiNhan::So(n);
    }
    if SO_THAP_PHAN.is_match(s)
        && let Some(x) = py::float(&s.replace(',', "."))
    {
        return LoaiNhan::DienTich(x);
    }
    if MA_DAT.is_match(s) && s.split('+').all(|p| ma_loai_dat.contains(p)) {
        return LoaiNhan::LoaiDat(s.to_string());
    }
    if s.chars().any(py::la_chu_cai) && py::dai(s) > 1 {
        return LoaiNhan::Ten(s.to_string());
    }
    LoaiNhan::Khong
}

/// `tach_dong`
pub fn tach_dong<S: AsRef<str>>(lines: &[S]) -> Vec<String> {
    let phan = lines.iter().flat_map(|l| l.as_ref().split('/'));
    phan.map(cat).filter(|p| !p.is_empty()).map(str::to_string).collect()
}
