//! Một sheet: tìm cột, viết lại những dòng có quy chủ / hồ sơ, chép nguyên phần còn lại.

use std::collections::{BTreeMap, HashMap, HashSet};
use std::ops::Range;

use quick_xml::events::{BytesStart, Event};

use crate::kieu::{Kieu, Phong};
use crate::loi::{Kq, Loi, loi};
use crate::quy_chu::{COT_HO_SO, COT_MA, COT_SUA, OMoi, QuyChu, cat, chu, chu_json, giong_ngay, repr};
use crate::xml;

const NS: &str = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";

/// Chữ một ô / một chuỗi của bảng sharedStrings (như openpyxl đọc); `giau`: có các đoạn định dạng riêng trong ô.
pub struct ChuO {
    pub chu: String,
    pub giau: bool,
}

/// Số ô ghi quy chủ, mã quy chủ thấy, mã có hồ sơ thấy (gộp mọi sheet).
#[derive(Default)]
pub struct Dem {
    pub o: usize,
    pub co: HashSet<String>,
    pub co_hs: HashSet<String>,
}

struct O {
    cot: u32,
    doan: Range<usize>,
}

/// Giá trị ô như openpyxl đọc (không data_only).
enum GiaTri {
    Rong,
    Chu(ChuO),
    So(String),
    Bool(bool),
    NgayIso,
    CongThuc(String),
    CongThucChung, // shared: openpyxl dịch từ công thức gốc
    DoiTuong,      // công thức mảng, bảng dữ liệu: không bao giờ bằng một chuỗi
}

struct NoiDung {
    gia_tri: GiaTri,
    kieu: usize,
    goc_chung: bool, // ô gốc của công thức dùng chung: ghi đè thì các ô theo nó hỏng
}

/// Việc phải làm với một ô.
#[derive(Default)]
struct Sua {
    vang: bool,
    do_dam: bool,
    gia_tri: Option<Option<OMoi>>, // Some(None) = xóa giá trị
}

struct Vung {
    hang: (u32, u32),
    cot: (u32, u32),
}

impl Vung {
    /// Ô bị gộp vào ô góc trên trái: openpyxl coi là trống.
    fn che(&self, h: u32, c: u32) -> bool {
        (self.hang.0..=self.hang.1).contains(&h) && (self.cot.0..=self.cot.1).contains(&c) && (h, c) != (self.hang.0, self.cot.0)
    }
}

struct May<'a> {
    x: &'a str,
    ten: &'a str,
    qc: &'a QuyChu,
    chung: &'a [ChuO],
    gop: Vec<Vung>,
    cot: Option<HashMap<String, u32>>, // tên cột → số cột của dòng tiêu đề; None: chưa thấy
    so_cot: u32,
}

/// XML sheet đã sửa; None = sheet không có gì phải sửa.
pub fn phu(x: &str, ten: &str, qc: &QuyChu, chung: &[ChuO], kieu: &mut Kieu, dem: &mut Dem) -> Kq<Option<String>> {
    let mut d = xml::doc(x, 0);
    loop {
        match d.tiep()?.1 {
            // openpyxl tìm phần tử theo không gian tên: sai không gian tên thì nó thấy sheet rỗng
            Event::Start(e) if e.name().as_ref() == "worksheet" && xml::thuoc_tinh(&e, "xmlns")?.as_deref() == Some(NS) => break,
            Event::Text(_) | Event::Comment(_) | Event::PI(_) | Event::Decl(_) => {}
            _ => return loi(format!("{ten}: phần tử gốc lạ")),
        }
    }
    let mut may = May {
        x,
        ten,
        qc,
        chung,
        gop: vung_gop(x, ten)?,
        cot: None,
        so_cot: 0,
    };
    let (mut ra, mut chep_tu) = (String::new(), 0);
    let mut trong = false; // trong sheetData
    let (mut hang, mut the_hang) = (0u32, 0..0);
    let (mut cot, mut dau_o) = (0u32, 0usize);
    let mut o: Vec<O> = Vec::new();
    loop {
        let (dau, e, den) = d.tiep()?;
        match e {
            Event::Start(e) => match e.name().as_ref() {
                "sheetData" => trong = true,
                "row" if trong => {
                    hang = so_hang(&e, hang, ten)?;
                    if may.cot.is_none() && hang > 3 {
                        return Ok(None); // tiêu đề phải ở ba dòng đầu
                    }
                    (the_hang, cot) = (dau..den, 0);
                    o.clear();
                }
                "c" if trong => (cot, dau_o) = (so_cot(&e, hang, cot, ten)?, dau),
                _ => {}
            },
            Event::Empty(e) => match e.name().as_ref() {
                "sheetData" => return Ok(None),
                "row" if trong => hang = so_hang(&e, hang, ten)?,
                "c" if trong => {
                    cot = so_cot(&e, hang, cot, ten)?;
                    o.push(O { cot, doan: dau..den });
                }
                _ => {}
            },
            Event::End(e) => match e.name().as_ref() {
                "c" if trong => o.push(O { cot, doan: dau_o..den }),
                "row" if trong => {
                    if may.cot.is_none() {
                        may.tim_tieu_de(hang, &o)?;
                    } else if let Some(s) = may.hang(hang, &o, the_hang.clone(), kieu, dem)? {
                        if ra.is_empty() {
                            ra.reserve(x.len() + x.len() / 8);
                        }
                        ra.push_str(&x[chep_tu..the_hang.start]);
                        ra.push_str(&s);
                        chep_tu = den;
                    }
                }
                "sheetData" => break,
                _ => {}
            },
            Event::Eof => return loi(format!("{ten}: XML cụt")),
            _ => {}
        }
    }
    if ra.is_empty() {
        return Ok(None);
    }
    ra.push_str(&x[chep_tu..]);
    Ok(Some(ra))
}

impl May<'_> {
    fn sai<T>(&self, hang: u32, cau: &str) -> Kq<T> {
        loi(format!("{} dòng {hang}: {cau}", self.ten))
    }

    /// Dòng tiêu đề là dòng đầu tiên có ô COT_MA.
    fn tim_tieu_de(&mut self, hang: u32, o: &[O]) -> Kq<()> {
        let mut cot = HashMap::new();
        for o in o {
            if self.gop.iter().any(|v| v.che(hang, o.cot)) {
                continue;
            }
            let ten = match self.doc(&o.doan)?.gia_tri {
                GiaTri::Rong => continue,
                GiaTri::Chu(c) => chu(&c.chu),
                GiaTri::CongThuc(s) => chu(&format!("={s}")),
                // chỉ cần biết ô có chữ (tính độ rộng tô vàng): không bao giờ trùng tên cột phải tìm
                _ => format!("\u{0}{}", o.cot),
            };
            if !ten.is_empty() {
                cot.insert(ten, o.cot); // tên lặp: cột sau thắng
            }
        }
        if cot.contains_key(COT_MA) {
            self.so_cot = cot.values().copied().max().unwrap_or(0);
            self.cot = Some(cot);
        }
        Ok(())
    }

    /// Dòng dữ liệu → XML dòng đã sửa (None: không có quy chủ / hồ sơ).
    fn hang(&self, hang: u32, o: &[O], the: Range<usize>, kieu: &mut Kieu, dem: &mut Dem) -> Kq<Option<String>> {
        let Some(cot) = &self.cot else { return Ok(None) };
        let Some(&cot_ma) = cot.get(COT_MA) else { return Ok(None) };
        let Some(o_ma) = o.iter().find(|o| o.cot == cot_ma) else {
            return Ok(None);
        };
        if self.gop.iter().any(|v| v.che(hang, cot_ma)) {
            return Ok(None);
        }
        let Some(ma) = self.khoa(hang, &self.doc(&o_ma.doan)?, kieu)? else {
            return Ok(None);
        };
        if !self.qc.co(&ma) {
            return Ok(None);
        }
        if self
            .gop
            .iter()
            .any(|v| (v.hang.0..=v.hang.1).contains(&hang) && v.cot.0 <= self.so_cot)
        {
            return self.sai(hang, "dòng phải sửa có ô gộp");
        }
        let mut sua: BTreeMap<u32, Sua> = BTreeMap::new();
        if let Some(hs) = self.qc.ho_so.get(&ma) {
            dem.co_hs.insert(ma.clone());
            for c in 1..=self.so_cot {
                sua.entry(c).or_default().vang = true;
            }
            if !hs.is_empty()
                && let Some(&c) = cot.get(COT_HO_SO)
            {
                if let Some(o) = o.iter().find(|o| o.cot == c)
                    && self.doc(&o.doan)?.goc_chung
                {
                    return self.sai(hang, "ô hồ sơ là gốc của công thức dùng chung");
                }
                sua.entry(c).or_default().gia_tri = Some(Some(OMoi::tu(hs)?));
            }
        }
        if let Some(d) = self.qc.can.get(&ma) {
            for ten in COT_SUA {
                let (Some(v), Some(&c)) = (d.get(ten), cot.get(ten)) else {
                    continue;
                };
                let moi = chu_json(Some(v))?;
                let s = sua.entry(c).or_default();
                s.do_dam = true;
                dem.o += 1;
                // ô đã mang đúng giá trị thì giữ nguyên
                let (khac, giau) = match o.iter().find(|o| o.cot == c) {
                    None => (!moi.is_empty(), None),
                    Some(o) => {
                        let n = self.doc(&o.doan)?;
                        let khac = self.khac(hang, &n, &moi, kieu)?;
                        (
                            khac,
                            if let GiaTri::Chu(ChuO { chu, giau: true }) = n.gia_tri {
                                Some(chu)
                            } else {
                                None
                            },
                        )
                    }
                };
                if khac {
                    s.gia_tri = Some(if moi.is_empty() { None } else { Some(OMoi::tu(&moi)?) });
                } else if let Some(chu) = giau {
                    // chữ nhiều đoạn định dạng: openpyxl gộp thành một đoạn — không gộp thì chữ đỏ đậm của ô không hiện
                    s.gia_tri = Some(Some(OMoi { chu, la_loi: false }));
                }
            }
            dem.co.insert(ma);
        }
        Ok(Some(self.viet(hang, o, the, sua, kieu)?))
    }

    /// Mã tờ-thửa của dòng để tra quy chủ; None = chắc chắn không phải mã nào.
    fn khoa(&self, hang: u32, n: &NoiDung, kieu: &Kieu) -> Kq<Option<String>> {
        Ok(match &n.gia_tri {
            GiaTri::Rong | GiaTri::DoiTuong => None,
            GiaTri::Chu(c) => Some(chu(&c.chu)),
            GiaTri::Bool(b) => Some(chu_bool(*b).to_string()),
            GiaTri::CongThuc(s) => Some(chu(&format!("={s}"))),
            GiaTri::CongThucChung if self.qc.khoa_giong_cong_thuc => return self.sai(hang, "mã là công thức dùng chung"),
            GiaTri::CongThucChung => None,
            GiaTri::NgayIso => return self.sai(hang, "mã là ngày ISO"),
            GiaTri::So(v) => {
                let s = self.so(hang, v)?;
                if !kieu.co_the_ngay(n.kieu) {
                    Some(s)
                } else if self.qc.khoa_giong_ngay || self.qc.co(&s) {
                    return self.sai(hang, "mã có thể là ngày");
                } else {
                    None
                }
            }
        })
    }

    /// Giá trị ô khác `moi`?
    fn khac(&self, hang: u32, n: &NoiDung, moi: &str, kieu: &Kieu) -> Kq<bool> {
        let khac = match &n.gia_tri {
            GiaTri::Rong => !moi.is_empty(),
            GiaTri::Chu(c) => chu(&c.chu) != moi,
            GiaTri::Bool(b) => chu_bool(*b) != moi,
            GiaTri::CongThuc(s) => chu(&format!("={s}")) != moi,
            GiaTri::CongThucChung if moi.starts_with('=') => return self.sai(hang, "ô quy chủ là công thức dùng chung"),
            GiaTri::CongThucChung | GiaTri::DoiTuong => true,
            GiaTri::NgayIso => return self.sai(hang, "ô quy chủ là ngày ISO"),
            GiaTri::So(v) => {
                let s = self.so(hang, v)?;
                if kieu.co_the_ngay(n.kieu) && (giong_ngay(moi) || s == moi) {
                    return self.sai(hang, "ô quy chủ có thể là ngày");
                }
                s != moi
            }
        };
        if khac && n.goc_chung {
            return self.sai(hang, "ô quy chủ là gốc của công thức dùng chung");
        }
        Ok(khac)
    }

    /// str() của số như openpyxl đọc (_cast_number: có '.', 'e' thì float, không thì int).
    fn so(&self, hang: u32, v: &str) -> Kq<String> {
        let v = v.trim();
        let s = if v.contains(['.', 'e', 'E']) {
            v.parse().ok().map(repr)
        } else {
            v.parse::<i128>().ok().map(|n| n.to_string())
        };
        match s {
            Some(s) => Ok(s),
            None => self.sai(hang, "ô số hỏng"),
        }
    }

    /// Nội dung ô ở đoạn XML `r`.
    fn doc(&self, r: &Range<usize>) -> Kq<NoiDung> {
        let hong = || Loi(format!("{}: ô hỏng", self.ten));
        let n = xml::cay(&self.x[r.clone()])?;
        let kieu = n.thuoc_tinh("s").map_or(Ok(0), str::parse).map_err(|_| hong())?;
        let t = n.thuoc_tinh("t").unwrap_or("n");
        if let Some(f) = n.con("f") {
            let t = f.thuoc_tinh("t");
            let gia_tri = match t {
                Some("array" | "dataTable") => GiaTri::DoiTuong,
                Some("shared") => GiaTri::CongThucChung,
                _ => GiaTri::CongThuc(f.chu.clone()),
            };
            return Ok(NoiDung {
                gia_tri,
                kieu,
                goc_chung: t == Some("shared") && f.thuoc_tinh("ref").is_some(),
            });
        }
        let gia_tri = match (t, n.con("is"), n.con("v").map(|v| v.chu.as_str()).filter(|v| !v.is_empty())) {
            ("inlineStr", Some(i), _) => GiaTri::Chu(chu_o(i)),
            ("inlineStr", None, _) | (_, _, None) => GiaTri::Rong,
            ("n", _, Some(v)) => GiaTri::So(v.to_string()),
            ("s", _, Some(v)) => {
                let c = v.trim().parse().ok().and_then(|i: usize| self.chung.get(i)).ok_or_else(hong)?;
                GiaTri::Chu(ChuO {
                    chu: c.chu.clone(),
                    giau: c.giau,
                })
            }
            ("b", _, Some(v)) => GiaTri::Bool(v.trim() != "0"),
            ("d", _, Some(_)) => GiaTri::NgayIso,
            (_, _, Some(v)) => GiaTri::Chu(ChuO {
                chu: v.to_string(),
                giau: false,
            }),
        };
        Ok(NoiDung {
            gia_tri,
            kieu,
            goc_chung: false,
        })
    }

    /// Dòng `hang` với các ô đã sửa; ô chưa có trong XML được tạo đúng chỗ theo cột.
    fn viet(&self, hang: u32, o: &[O], the: Range<usize>, mut sua: BTreeMap<u32, Sua>, kieu: &mut Kieu) -> Kq<String> {
        let (mut than, mut tao) = (String::new(), false);
        for o in o {
            let sau = sua.split_off(&o.cot);
            // cột trước ô này mà XML chưa có ô
            for (c, s) in std::mem::replace(&mut sua, sau) {
                tao_o(&mut than, hang, c, s, kieu)?;
                tao = true;
            }
            let cu = &self.x[o.doan.clone()];
            let Some(s) = sua.remove(&o.cot) else {
                than.push_str(cu);
                continue;
            };
            let mut d = xml::doc(cu, 0);
            let (e, den, dong) = match d.tiep()? {
                (_, Event::Start(e), den) => (e, den, false),
                (_, Event::Empty(e), den) => (e, den, true),
                _ => return self.sai(hang, "ô hỏng"),
            };
            let goc = match xml::thuoc_tinh(&e, "s")?.map(|s| s.parse()) {
                None => 0,
                Some(Ok(k)) => k,
                Some(Err(_)) => return self.sai(hang, "kiểu ô hỏng"),
            };
            let k = kieu.lay(Some(goc), s.vang, if s.do_dam { Phong::DoDam } else { Phong::Giu })?;
            match s.gia_tri {
                Some(v) => ghi_o(&mut than, &ten_o(o.cot, hang), Some(k), v.as_ref()),
                None => {
                    than.push_str(&xml::the_moi(&e, &[("s", Some(&k.to_string()))], dong)?);
                    than.push_str(&cu[den..]);
                }
            }
        }
        for (c, s) in sua {
            tao_o(&mut than, hang, c, s, kieu)?;
            tao = true;
        }
        let the_cu = &self.x[the];
        Ok(match xml::doc(the_cu, 0).tiep()?.1 {
            // ô mới có thể nằm ngoài spans (gợi ý tối ưu, không bắt buộc)
            Event::Start(e) if tao => xml::the_moi(&e, &[("spans", None)], false)?,
            _ => the_cu.to_string(),
        } + &than
            + "</row>")
    }
}

fn chu_bool(b: bool) -> &'static str {
    if b { "True" } else { "False" }
}

/// Ô chưa có trong XML: kiểu trắng + nền / phông mới (openpyxl cũng không lấy kiểu của cột / dòng).
fn tao_o(ra: &mut String, hang: u32, cot: u32, s: Sua, kieu: &mut Kieu) -> Kq<()> {
    let k = kieu.lay(None, s.vang, if s.do_dam { Phong::DoDam } else { Phong::Giu })?;
    ghi_o(ra, &ten_o(cot, hang), Some(k), s.gia_tri.flatten().as_ref());
    Ok(())
}

/// Chữ của <si> / <is>: như Text.content của openpyxl (chữ trơn rồi tới các đoạn, bỏ phiên âm).
pub fn chu_o(n: &xml::Nut) -> ChuO {
    let mut chu = n.con("t").map(|t| t.chu.clone()).unwrap_or_default();
    let mut giau = false;
    for r in n.con.iter().filter(|c| c.ten == "r") {
        giau = true;
        if let Some(t) = r.con("t") {
            chu.push_str(&t.chu);
        }
    }
    ChuO { chu, giau }
}

/// Ghi một ô như openpyxl ghi: chữ nằm trong ô (inlineStr), mã lỗi Excel là ô lỗi.
pub fn ghi_o(ra: &mut String, ten: &str, kieu: Option<usize>, v: Option<&OMoi>) {
    ra.push_str(&format!("<c r=\"{ten}\""));
    if let Some(k) = kieu {
        ra.push_str(&format!(" s=\"{k}\""));
    }
    match v {
        None => ra.push_str("/>"),
        Some(v) if v.la_loi => ra.push_str(&format!(" t=\"e\"><v>{}</v></c>", xml::thoat(&v.chu))),
        Some(v) => {
            let giu = if cat(&v.chu) == v.chu { "" } else { " xml:space=\"preserve\"" };
            ra.push_str(&format!(" t=\"inlineStr\"><is><t{giu}>{}</t></is></c>", xml::thoat(&v.chu)));
        }
    }
}

/// Mọi thuộc tính `s` / `style` (ô, dòng, cột) là chỉ số trong bảng cellXfs cũ (`so_xf` xf). openpyxl đọc "-1" là xf cuối, "1_0" là 10:
/// bảng có thêm xf mới thì những ô đó đổi kiểu. Quét chữ thô nên chữ trong ô trông như thuộc tính cũng làm lỗi (Python làm thay).
pub fn kiem_kieu(x: &str, ten: &str, so_xf: usize) -> Kq<()> {
    let b = x.as_bytes();
    for (i, _) in x.match_indices(['s', 'S']) {
        let truoc = i.checked_sub(1).and_then(|j| b.get(j));
        if !truoc.is_some_and(u8::is_ascii_whitespace) {
            continue;
        }
        let sau = &b[i..];
        let ten_tt = if sau.starts_with(b"style") { 5 } else { 1 };
        let mut j = ten_tt;
        while sau.get(j).is_some_and(u8::is_ascii_whitespace) {
            j += 1;
        }
        if sau.get(j) != Some(&b'=') || (ten_tt == 1 && sau.get(1).is_some_and(|c| c.is_ascii_alphanumeric() || *c == b'_')) {
            continue;
        }
        j += 1;
        while sau.get(j).is_some_and(u8::is_ascii_whitespace) {
            j += 1;
        }
        let Some(&nhay @ (b'"' | b'\'')) = sau.get(j) else { continue };
        let gia_tri = sau.get(j + 1..).and_then(|r| r.split(|&c| c == nhay).next()).unwrap_or_default();
        let so = std::str::from_utf8(gia_tri)
            .ok()
            .filter(|v| v.bytes().all(|c| c.is_ascii_digit()))
            .and_then(|v| v.parse::<usize>().ok());
        if !so.is_some_and(|s| s < so_xf) {
            return loi(format!("{ten}: kiểu ô ngoài bảng cellXfs"));
        }
    }
    Ok(())
}

/// (cột, hàng) 1-based → "B12".
pub fn ten_o(cot: u32, hang: u32) -> String {
    let mut chu = Vec::new();
    let mut c = cot;
    while c > 0 {
        c -= 1;
        chu.push(char::from_digit(c % 26 + 10, 36).unwrap_or('A').to_ascii_uppercase());
        c /= 26;
    }
    chu.iter().rev().collect::<String>() + &hang.to_string()
}

/// "B12" / "$B$12" → (cột, hàng).
fn toa_do(s: &str) -> Option<(u32, u32)> {
    let s = s.replace('$', "");
    let i = s.find(|c: char| c.is_ascii_digit())?;
    let mut cot = 0u32;
    for b in s[..i].bytes() {
        if !b.is_ascii_alphabetic() {
            return None;
        }
        cot = cot.checked_mul(26)?.checked_add(u32::from(b.to_ascii_uppercase() - b'A') + 1)?;
    }
    if cot == 0 { None } else { Some((cot, s[i..].parse().ok()?)) }
}

/// Số hàng của <row>; hàng phải tăng dần (openpyxl gộp theo tọa độ, ở đây đi theo thứ tự).
fn so_hang(e: &BytesStart<'_>, truoc: u32, ten: &str) -> Kq<u32> {
    let h = match xml::thuoc_tinh(e, "r")? {
        None => truoc.checked_add(1),
        Some(r) => r.parse().ok(),
    };
    match h {
        Some(h) if h > truoc => Ok(h),
        _ => loi(format!("{ten}: hàng sau hàng {truoc} không tăng dần")),
    }
}

fn so_cot(e: &BytesStart<'_>, hang: u32, truoc: u32, ten: &str) -> Kq<u32> {
    let cot = match xml::thuoc_tinh(e, "r")? {
        None => truoc.checked_add(1),
        Some(r) => toa_do(&r).filter(|(_, h)| *h == hang).map(|(c, _)| c),
    };
    match cot {
        Some(c) if c > truoc => Ok(c),
        _ => loi(format!("{ten} dòng {hang}: ô không đúng thứ tự")),
    }
}

/// Các vùng gộp (nằm sau sheetData).
fn vung_gop(x: &str, ten: &str) -> Kq<Vec<Vung>> {
    let mut ds = Vec::new();
    let Some(i) = x.find("</sheetData>") else { return Ok(ds) };
    let mut d = xml::doc(&x[i..], i);
    loop {
        match d.tiep()?.1 {
            Event::Eof => return Ok(ds),
            Event::Start(e) | Event::Empty(e) if e.name().as_ref() == "mergeCell" => {
                let r = xml::thuoc_tinh(&e, "ref")?.unwrap_or_default();
                let (a, b) = r.split_once(':').unwrap_or((&r, &r));
                let (Some(a), Some(b)) = (toa_do(a), toa_do(b)) else {
                    return loi(format!("{ten}: vùng gộp lạ"));
                };
                ds.push(Vung {
                    hang: (a.1, b.1),
                    cot: (a.0, b.0),
                });
            }
            _ => {}
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn toa_do_hai_chieu() {
        for (s, v) in [
            ("A1", (1, 1)),
            ("Z9", (26, 9)),
            ("AA10", (27, 10)),
            ("XFD1048576", (16384, 1_048_576)),
        ] {
            assert_eq!(toa_do(s), Some(v));
            assert_eq!(ten_o(v.0, v.1), s);
        }
        assert_eq!(toa_do("$B$2"), Some((2, 2)));
        assert_eq!(toa_do("12"), None);
        assert_eq!(toa_do("A"), None);
    }
}
