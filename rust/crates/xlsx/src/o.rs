//! Ô: đọc nội dung <c> như openpyxl, giá trị có kiểu, ghi ra XML như openpyxl ghi.

use std::fmt::Write;

use loi::py::{cat, repr};
use quick_xml::events::Event;

use crate::loi::{Kq, loi};
use crate::ngay::{Luc, MOC_1900, tu_iso, tu_so};
use crate::xml::{self, The, thoat_vao};

/// Chữ một ô / một chuỗi của bảng sharedStrings (như openpyxl đọc); `giau`: có các đoạn định dạng riêng trong ô.
#[derive(Debug, Clone, Default)]
pub struct ChuO {
    pub chu: String,
    pub giau: bool,
}

/// Chữ của <si> / <is>: như Text.content của openpyxl (chữ trơn rồi tới các đoạn, bỏ phiên âm).
pub fn chu_o(n: &The) -> ChuO {
    let mut chu = n.con("t").map(The::chu).unwrap_or_default();
    let mut giau = false;
    for r in n.cac().filter(|c| c.ten == "r") {
        giau = true;
        if let Some(t) = r.con("t") {
            chu.push_str(&t.chu());
        }
    }
    ChuO { chu, giau }
}

/// Bảng sharedStrings (openpyxl bỏ 'x005F_' trong chuỗi).
pub fn chuoi_chung(x: &str) -> Kq<Vec<ChuO>> {
    let mut d = xml::doc(x, 0);
    let mut ds = Vec::new();
    let mut dau_si = 0;
    loop {
        let (dau, e, den) = d.tiep()?;
        let het = match e {
            Event::Eof => return Ok(ds),
            Event::Start(e) if e.name().as_ref() == "si" => {
                dau_si = dau;
                false
            }
            Event::Empty(e) if e.name().as_ref() == "si" => {
                dau_si = dau;
                true
            }
            Event::End(e) => e.name().as_ref() == "si",
            _ => false,
        };
        if het {
            let mut c = chu_o(&xml::cay(&x[dau_si..den])?);
            c.chu = c.chu.replace("x005F_", "");
            ds.push(c);
        }
    }
}

/// Nội dung ô chưa xét kiểu (ngày hay số phải biết kiểu ô).
#[derive(Debug, Clone)]
pub enum Tho {
    Rong,
    Chu(ChuO),
    So(String),
    Bool(bool),
    Loi(String),
    NgayIso(String),
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum KieuCt {
    Thuong,
    /// t="shared": openpyxl dịch từ công thức gốc. `ma`: si; `goc`: ô gốc (có ref).
    Chung {
        ma: String,
        goc: bool,
    },
    /// Công thức mảng, bảng dữ liệu
    DoiTuong,
}

#[derive(Debug, Clone)]
pub struct CongThuc {
    /// Không có dấu "=" đầu.
    pub chu: String,
    pub kieu: KieuCt,
}

#[derive(Debug, Clone)]
pub struct NoiDung {
    pub kieu: usize,
    pub cong_thuc: Option<CongThuc>,
    /// Giá trị (của ô công thức: giá trị đã tính sẵn).
    pub gia_tri: Tho,
}

/// Đọc một phần tử <c>.
pub fn doc(x: &str, chung: &[ChuO]) -> Kq<NoiDung> {
    let n = xml::cay(x)?;
    let Ok(kieu) = n.lay("s").map_or(Ok(0), str::parse) else {
        return loi("kiểu ô hỏng");
    };
    let cong_thuc = n.con("f").map(|f| CongThuc {
        chu: f.chu(),
        kieu: match f.lay("t") {
            Some("array" | "dataTable") => KieuCt::DoiTuong,
            Some("shared") => KieuCt::Chung {
                ma: f.lay("si").unwrap_or("").to_string(),
                goc: f.lay("ref").is_some(),
            },
            _ => KieuCt::Thuong,
        },
    });
    let v = n.con("v").map(The::chu).filter(|v| !v.is_empty());
    let gia_tri = match (n.lay("t").unwrap_or("n"), n.con("is"), v) {
        ("inlineStr", Some(i), _) => Tho::Chu(chu_o(i)),
        ("inlineStr", None, _) | (_, _, None) => Tho::Rong,
        ("n", _, Some(v)) => Tho::So(v),
        ("s", _, Some(v)) => match v.trim().parse().ok().and_then(|i: usize| chung.get(i)) {
            Some(c) => Tho::Chu(c.clone()),
            None => return loi("ô trỏ ngoài bảng chuỗi chung"),
        },
        ("b", _, Some(v)) => Tho::Bool(v.trim() != "0"),
        ("d", _, Some(v)) => Tho::NgayIso(v),
        ("e", _, Some(v)) => Tho::Loi(v),
        (_, _, Some(v)) => Tho::Chu(ChuO { chu: v, giau: false }),
    };
    Ok(NoiDung { kieu, cong_thuc, gia_tri })
}

/// Giá trị ô như `cell.value` của openpyxl.
#[derive(Debug, Clone, PartialEq, Default)]
pub enum GiaTri {
    #[default]
    Rong,
    Chu(String),
    Nguyen(i128),
    Thuc(f64),
    Dung(bool),
    Luc(Luc),
    /// Ô lỗi "#N/A"…
    Loi(String),
    /// Công thức, kể cả dấu "=" đầu.
    CongThuc(String),
    /// Công thức mảng, bảng dữ liệu: chỉ chép nguyên.
    DoiTuong,
}

const MA_LOI: [&str; 7] = ["#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A"];
const DAI_NHAT: usize = 32_767;

/// Ký tự openpyxl không cho vào ô (ILLEGAL_CHARACTERS_RE).
pub fn ky_tu_cam(c: char) -> bool {
    matches!(c, '\u{0}'..='\u{8}' | '\u{b}' | '\u{c}' | '\u{e}'..='\u{1f}')
}

/// Bỏ ký tự điều khiển (review.clean).
pub fn sach(s: &str) -> String {
    s.chars().filter(|c| !ky_tu_cam(*c)).collect()
}

impl GiaTri {
    /// Như gán một chuỗi cho `cell.value`: cắt 32.767 ký tự, "=…" thành công thức, mã lỗi thành ô lỗi; ký tự điều khiển → lỗi.
    pub fn tu_chu(s: &str) -> Kq<GiaTri> {
        let s: String = s.chars().take(DAI_NHAT).collect();
        if s.contains(ky_tu_cam) {
            return loi("chữ có ký tự không ghi được vào Excel");
        }
        Ok(if s.starts_with('=') && s.len() > 1 {
            GiaTri::CongThuc(s)
        } else if MA_LOI.contains(&s.as_str()) {
            GiaTri::Loi(s)
        } else {
            GiaTri::Chu(s)
        })
    }

    /// Chữ tự do (OCR, người nhập, file nguồn) thành Ô CHỮ: như `tu_chu` nhưng "=…" không thành công thức — `excel_io.chu_thuan` của bản
    /// Python (`o.value = s` rồi `o.data_type = 's'`). Nội dung không đổi nên đọc lại đúng từng ký tự; công thức cố ý thì dùng `tu_chu`.
    pub fn chu_thuan(s: &str) -> Kq<GiaTri> {
        Ok(match GiaTri::tu_chu(s)? {
            GiaTri::CongThuc(s) => GiaTri::Chu(s),
            g => g,
        })
    }

    /// `v in (None, '')`
    pub fn trong(&self) -> bool {
        match self {
            GiaTri::Rong => true,
            GiaTri::Chu(s) => s.is_empty(),
            _ => false,
        }
    }

    /// `str(v)` của Python (Rong → "None"); ô công thức mảng → "".
    pub fn str(&self) -> String {
        match self {
            GiaTri::Rong => "None".to_string(),
            GiaTri::Chu(s) | GiaTri::Loi(s) | GiaTri::CongThuc(s) => s.clone(),
            GiaTri::Nguyen(n) => n.to_string(),
            GiaTri::Thuc(x) => repr(*x),
            GiaTri::Dung(b) => if *b { "True" } else { "False" }.to_string(),
            GiaTri::Luc(l) => l.to_string(),
            GiaTri::DoiTuong => String::new(),
        }
    }

    /// Số của ô số / đúng-sai.
    #[allow(clippy::cast_precision_loss)]
    pub fn so(&self) -> Option<f64> {
        match self {
            GiaTri::Nguyen(n) => Some(*n as f64),
            GiaTri::Thuc(x) => Some(*x),
            GiaTri::Dung(b) => Some(f64::from(u8::from(*b))),
            _ => None,
        }
    }
}

/// Thứ ngoài ô cần để hiểu ô: chuỗi chung, kiểu nào là ngày, mốc ngày.
#[derive(Debug, Default)]
pub struct MoiTruong {
    pub chung: Vec<ChuO>,
    /// Theo số thứ tự cellXfs lúc mở file.
    pub ngay: Vec<LoaiSo>,
    pub moc: i64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LoaiSo {
    So,
    Ngay,
    /// [h]:mm…
    Khoang,
}

/// _cast_number: có '.', 'e' thì số thực, không thì số nguyên.
pub fn doc_so(v: &str) -> Kq<GiaTri> {
    let v = v.trim();
    let g = if v.contains(['.', 'e', 'E']) {
        v.parse().ok().map(GiaTri::Thuc)
    } else {
        v.parse().ok().map(GiaTri::Nguyen)
    };
    g.map_or_else(|| loi("ô số hỏng"), Ok)
}

impl MoiTruong {
    pub fn moi() -> Self {
        MoiTruong {
            moc: MOC_1900,
            ..MoiTruong::default()
        }
    }

    /// Giá trị (bỏ công thức) của nội dung ô kiểu `kieu`.
    pub fn gia_tri(&self, t: Tho, kieu: usize) -> Kq<GiaTri> {
        Ok(match t {
            Tho::Rong => GiaTri::Rong,
            Tho::Chu(c) => GiaTri::Chu(c.chu),
            Tho::Bool(b) => GiaTri::Dung(b),
            Tho::Loi(s) => GiaTri::Loi(s),
            Tho::NgayIso(s) => match tu_iso(&s) {
                Some(l) => GiaTri::Luc(l),
                None => return loi("ô ngày ISO lạ"),
            },
            Tho::So(v) => {
                let g = doc_so(&v)?;
                match self.ngay.get(kieu) {
                    None | Some(LoaiSo::So) => g,
                    Some(l) => match g.so().and_then(|v| tu_so(v, self.moc, *l == LoaiSo::Khoang)) {
                        Some(l) => GiaTri::Luc(l),
                        None => GiaTri::Loi("#VALUE!".to_string()),
                    },
                }
            }
        })
    }

    /// Giá trị tính sẵn của ô (data_only).
    pub fn doc_nho(&self, x: &str) -> Kq<GiaTri> {
        let n = doc(x, &self.chung)?;
        self.gia_tri(n.gia_tri, n.kieu)
    }

    /// Giá trị ô, công thức là công thức; công thức dùng chung → None (phải biết ô gốc).
    pub fn doc(&self, x: &str) -> Kq<Option<GiaTri>> {
        let n = doc(x, &self.chung)?;
        Ok(match n.cong_thuc {
            None => Some(self.gia_tri(n.gia_tri, n.kieu)?),
            Some(f) => match f.kieu {
                KieuCt::Thuong => Some(GiaTri::CongThuc(format!("={}", f.chu))),
                KieuCt::DoiTuong => Some(GiaTri::DoiTuong),
                KieuCt::Chung { .. } => None,
            },
        })
    }
}

/// Số ghi ra ô: "%.16g" của Python.
pub fn so_g16(x: f64) -> String {
    if x == 0.0 {
        return if x.is_sign_negative() { "-0" } else { "0" }.to_string();
    }
    let s = format!("{x:.15e}");
    let (so, mu) = s.split_once('e').unwrap_or((&s, "0"));
    let mu: i32 = mu.parse().unwrap_or(0);
    let gon = |t: &str| {
        if t.contains('.') {
            t.trim_end_matches('0').trim_end_matches('.').to_string()
        } else {
            t.to_string()
        }
    };
    if (-4..16).contains(&mu) {
        return gon(&format!("{x:.*}", usize::try_from(15 - mu).unwrap_or(0)));
    }
    format!("{}e{}{:02}", gon(so), if mu < 0 { '-' } else { '+' }, mu.abs())
}

/// Ghi một ô như openpyxl ghi: chữ nằm trong ô (inlineStr), mã lỗi Excel là ô lỗi, ngày là số. `kieu` 0: không có thuộc tính s.
/// `nho`: giá trị tính sẵn kèm công thức.
pub fn ghi(ra: &mut String, ten: &str, kieu: usize, v: &GiaTri, nho: Option<&GiaTri>, moc: i64) {
    ra.push_str("<c r=\"");
    ra.push_str(ten);
    ra.push('"');
    if kieu > 0 {
        let _ = write!(ra, " s=\"{kieu}\"");
    }
    let mut than = |t: &str, v: &str| {
        if !t.is_empty() {
            let _ = write!(ra, " t=\"{t}\"");
        }
        ra.push_str("><v>");
        thoat_vao(v, false, ra);
        ra.push_str("</v></c>");
    };
    match v {
        GiaTri::Nguyen(n) if n.unsigned_abs() < 10_u128.pow(16) => than("", &n.to_string()),
        GiaTri::Nguyen(_) | GiaTri::Thuc(_) => {
            let x = v.so().unwrap_or(0.0);
            if x.is_finite() {
                than("", &so_g16(x));
            } else {
                ra.push_str("/>");
            }
        }
        GiaTri::Luc(l) => than("", &so_g16(l.so(moc))),
        GiaTri::Dung(b) => than("b", if *b { "1" } else { "0" }),
        GiaTri::Loi(s) => than("e", s),
        GiaTri::Chu(s) if !s.is_empty() => {
            ra.push_str(" t=\"inlineStr\"><is><t");
            if cat(s) != s {
                ra.push_str(" xml:space=\"preserve\"");
            }
            ra.push('>');
            thoat_vao(s, false, ra);
            ra.push_str("</t></is></c>");
        }
        GiaTri::CongThuc(s) => {
            let (t, v) = match nho {
                Some(GiaTri::Chu(s)) => ("str", s.clone()),
                Some(GiaTri::Loi(s)) => ("e", s.clone()),
                Some(GiaTri::Dung(b)) => ("b", u8::from(*b).to_string()),
                Some(GiaTri::Luc(l)) => ("", so_g16(l.so(moc))),
                Some(g) => ("", g.so().map(so_g16).unwrap_or_default()),
                None => ("", String::new()),
            };
            if !t.is_empty() {
                let _ = write!(ra, " t=\"{t}\"");
            }
            ra.push_str("><f>");
            thoat_vao(s.strip_prefix('=').unwrap_or(s), false, ra);
            ra.push_str("</f>");
            if v.is_empty() {
                ra.push_str("<v/>");
            } else {
                ra.push_str("<v>");
                thoat_vao(&v, false, ra);
                ra.push_str("</v>");
            }
            ra.push_str("</c>");
        }
        GiaTri::Rong | GiaTri::Chu(_) | GiaTri::DoiTuong => ra.push_str("/>"),
    }
}

/// Ô nguyên văn `x` với tọa độ / kiểu mới.
pub fn doi_the(ra: &mut String, x: &str, ten: &str, kieu: usize) -> Kq<()> {
    let mut d = xml::doc(x, 0);
    let k = kieu.to_string();
    let thay = [("r", Some(ten)), ("s", (kieu > 0).then_some(k.as_str()))];
    match d.tiep()? {
        (_, Event::Start(e), den) => {
            ra.push_str(&xml::the_moi(&e, &thay, false)?);
            ra.push_str(&x[den..]);
        }
        (_, Event::Empty(e), _) => ra.push_str(&xml::the_moi(&e, &thay, true)?),
        _ => return loi("ô hỏng"),
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn mt() -> MoiTruong {
        MoiTruong {
            chung: chuoi_chung("<sst><si><t>a</t></si><si/><si><r><t>b</t></r><r><t> cx005F_</t></r><rPh><t>z</t></rPh></si></sst>")
                .unwrap(),
            ngay: vec![LoaiSo::So, LoaiSo::Ngay, LoaiSo::Khoang],
            moc: MOC_1900,
        }
    }

    #[test]
    fn doc_nhu_openpyxl() {
        let m = mt();
        let c = |s: &str| GiaTri::Chu(s.to_string());
        for (x, v) in [
            ("<c r='A1'/>", GiaTri::Rong),
            (
                "<c r='A1' s='1'><v>46024</v></c>",
                GiaTri::Luc(tu_so(46024.0, MOC_1900, false).unwrap()),
            ),
            ("<c><v>12</v></c>", GiaTri::Nguyen(12)),
            ("<c><v>12.0</v></c>", GiaTri::Thuc(12.0)),
            ("<c><v></v></c>", GiaTri::Rong),
            ("<c t='s'><v>0</v></c>", c("a")),
            ("<c t='s'><v>1</v></c>", c("")),
            ("<c t='s'><v>2</v></c>", c("b c")),
            ("<c t='inlineStr'><is><t>x &amp; y</t></is></c>", c("x & y")),
            ("<c t='inlineStr'/>", GiaTri::Rong),
            ("<c t='b'><v>0</v></c>", GiaTri::Dung(false)),
            ("<c t='e'><v>#N/A</v></c>", GiaTri::Loi("#N/A".to_string())),
            ("<c t='str'><f>A1</f><v>q</v></c>", GiaTri::CongThuc("=A1".to_string())),
            ("<c s='1'><v>9999999</v></c>", GiaTri::Loi("#VALUE!".to_string())),
        ] {
            assert_eq!(m.doc(x).unwrap(), Some(v), "{x}");
        }
        assert_eq!(m.doc_nho("<c t='str'><f>A1</f><v>q</v></c>").unwrap(), c("q"));
        assert_eq!(m.doc("<c><f t='shared' si='0'/></c>").unwrap(), None);
        assert!(m.doc("<c t='s'><v>9</v></c>").is_err() && m.doc("<c><v>x</v></c>").is_err());
    }

    #[test]
    fn ghi_nhu_openpyxl() {
        for (v, x) in [
            (GiaTri::Rong, "<c r=\"A1\" s=\"2\"/>"),
            (
                GiaTri::tu_chu(" a<b ").unwrap(),
                "<c r=\"A1\" s=\"2\" t=\"inlineStr\"><is><t xml:space=\"preserve\"> a&lt;b </t></is></c>",
            ),
            (GiaTri::tu_chu("=A&B").unwrap(), "<c r=\"A1\" s=\"2\"><f>A&amp;B</f><v/></c>"),
            (
                GiaTri::tu_chu("=").unwrap(),
                "<c r=\"A1\" s=\"2\" t=\"inlineStr\"><is><t>=</t></is></c>",
            ),
            (GiaTri::tu_chu("#N/A").unwrap(), "<c r=\"A1\" s=\"2\" t=\"e\"><v>#N/A</v></c>"),
            (GiaTri::Thuc(0.1 + 0.2), "<c r=\"A1\" s=\"2\"><v>0.3</v></c>"),
            (GiaTri::Nguyen(-5), "<c r=\"A1\" s=\"2\"><v>-5</v></c>"),
            (GiaTri::Dung(true), "<c r=\"A1\" s=\"2\" t=\"b\"><v>1</v></c>"),
        ] {
            let mut s = String::new();
            ghi(&mut s, "A1", 2, &v, None, MOC_1900);
            assert_eq!(s, x);
        }
        assert!(GiaTri::tu_chu("a\u{b}").is_err());
        assert_eq!(GiaTri::tu_chu(&"ạ".repeat(40_000)).unwrap().str().chars().count(), DAI_NHAT);
    }

    /// Chữ tự do bắt đầu bằng = + - @: ô chữ nguyên văn (`excel_io.chu_thuan`), đọc lại vẫn là chữ; phần còn lại như `tu_chu`.
    #[test]
    fn chu_thuan_la_o_chu() {
        let m = mt();
        for s in ["=1+1", "+84 912", "-x", "@SUM(A1)", "=HYPERLINK(\"http://x\",\"y\")", "=A&B", "="] {
            let v = GiaTri::chu_thuan(s).unwrap();
            assert_eq!(v, GiaTri::Chu(s.to_string()), "{s}");
            let mut x = String::new();
            ghi(&mut x, "A1", 0, &v, None, MOC_1900);
            assert!(x.contains("t=\"inlineStr\"") && !x.contains("<f>"), "{x}");
            assert_eq!(m.doc(&x).unwrap(), Some(v.clone()), "{x}");
            assert_eq!(m.doc_nho(&x).unwrap(), v, "{x}");
        }
        assert_eq!(GiaTri::chu_thuan("#N/A").unwrap(), GiaTri::Loi("#N/A".to_string()));
        assert_eq!(GiaTri::chu_thuan("a").unwrap(), GiaTri::tu_chu("a").unwrap());
        assert!(GiaTri::chu_thuan("=a\u{b}").is_err());
        assert_eq!(GiaTri::chu_thuan(&"=".repeat(40_000)).unwrap().str().chars().count(), DAI_NHAT);
    }

    #[test]
    fn g16() {
        for (x, s) in [
            (1e16, "1e+16"),
            (123_456_789.125, "123456789.125"),
            (1e-5, "1e-05"),
            (0.0001, "0.0001"),
            (46_024.127_777_777_78, "46024.12777777778"),
            (300.0, "300"),
            (9_999_999_999_999_998.0, "9999999999999998"),
        ] {
            assert_eq!(so_g16(x), s);
        }
    }

    #[test]
    fn doi() {
        let mut s = String::new();
        doi_the(&mut s, "<c r=\"A1\" s=\"3\" t=\"b\"><v>1</v></c>", "B2", 0).unwrap();
        assert_eq!(s, "<c r=\"B2\" t=\"b\"><v>1</v></c>");
    }
}
