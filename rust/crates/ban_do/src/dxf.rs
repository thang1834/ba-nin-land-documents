//! Đọc DXF do MicroStation xuất (AC1024, UTF-8) → dữ liệu thô, như `doc_dgn.doc_dxf` với ezdxf: LINE, LWPOLYLINE, POLYLINE, TEXT,
//! MTEXT, INSERT (trải block về tọa độ thật, tối đa 3 lớp). Phần tử lật gương (extrusion 0,0,−1) ra tọa độ thật (WCS) như bản Python
//! từ 23/11/2026. Không dùng crate `dxf`: nó không trải block, không bóc mã định dạng MTEXT. Chuyển từ rust/thu-nghiem/dgn.

use std::collections::HashMap;

use crate::tho::{Chu, Diem, Doan, Tho};

/// File DXF hỏng: câu có số dòng, không mang nội dung file.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum LoiDxf {
    MaNhom(usize),
    So(usize),
    KhongUtf8,
    Cut,
    /// Phần tử có trục đùn nghiêng (không song song trục z): chưa chắc trải đúng như ezdxf
    TrucNghieng(usize),
}

impl std::fmt::Display for LoiDxf {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            LoiDxf::MaNhom(d) => write!(f, "dòng {d}: mã nhóm không phải số"),
            LoiDxf::So(d) => write!(f, "dòng {d}: số không hợp lệ"),
            LoiDxf::KhongUtf8 => f.write_str("không phải UTF-8 (bản DXF cũ hơn AC1021)"),
            LoiDxf::Cut => f.write_str("thiếu dòng EOF: file cụt"),
            LoiDxf::TrucNghieng(d) => write!(f, "dòng {d}: trục đùn nghiêng chưa hỗ trợ"),
        }
    }
}

impl std::error::Error for LoiDxf {}

struct The<'a> {
    dong: usize,
    ma: i32,
    gt: &'a str,
}

impl The<'_> {
    fn so(&self) -> Result<f64, LoiDxf> {
        self.gt.trim().parse().map_err(|_| LoiDxf::So(self.dong))
    }
}

/// Một phần tử: tên + các thẻ của nó.
struct PhanTu<'a> {
    ten: &'a str,
    the: &'a [The<'a>],
    dinh: Vec<&'a [The<'a>]>, // VERTEX của POLYLINE
}

impl<'a> PhanTu<'a> {
    fn chu(&self, ma: i32) -> &'a str {
        self.the.iter().find(|t| t.ma == ma).map_or("", |t| t.gt)
    }

    fn co(&self, ma: i32) -> bool {
        self.the.iter().any(|t| t.ma == ma)
    }

    fn so(&self, ma: i32, mac_dinh: f64) -> Result<f64, LoiDxf> {
        so_trong(self.the, ma, mac_dinh)
    }
}

fn so_trong(the: &[The], ma: i32, mac_dinh: f64) -> Result<f64, LoiDxf> {
    the.iter().find(|t| t.ma == ma).map_or(Ok(mac_dinh), The::so)
}

/// Phép biến đổi phẳng: x' = a·x + b·y + e ; y' = c·x + d·y + f.
#[derive(Clone, Copy)]
struct Phep {
    a: f64,
    b: f64,
    c: f64,
    d: f64,
    e: f64,
    f: f64,
}

impl Phep {
    const DONG_NHAT: Self = Self {
        a: 1.0,
        b: 0.0,
        c: 0.0,
        d: 1.0,
        e: 0.0,
        f: 0.0,
    };

    fn diem(&self, [x, y]: Diem) -> Diem {
        [self.a * x + self.b * y + self.e, self.c * x + self.d * y + self.f]
    }

    /// self ∘ g
    fn sau(&self, g: &Self) -> Self {
        let [e, f] = self.diem([g.e, g.f]);
        Self {
            a: self.a * g.a + self.b * g.c,
            b: self.a * g.b + self.b * g.d,
            c: self.c * g.a + self.d * g.c,
            d: self.c * g.b + self.d * g.d,
            e,
            f,
        }
    }
}

struct Khoi<'a> {
    goc: Diem,
    pt: Vec<PhanTu<'a>>,
}

struct Doc<'a> {
    khoi: HashMap<String, Khoi<'a>>,
    ra: Tho,
}

/// Byte của file DXF → dữ liệu thô
pub fn doc(byte: &[u8]) -> Result<Tho, LoiDxf> {
    let chu = std::str::from_utf8(byte).map_err(|_| LoiDxf::KhongUtf8)?;
    let mut the = Vec::new();
    let mut dong = chu.lines().enumerate();
    while let (Some((i, ma)), Some((_, gt))) = (dong.next(), dong.next()) {
        let ma = ma.trim().parse().map_err(|_| LoiDxf::MaNhom(i + 1))?;
        the.push(The { dong: i + 1, ma, gt });
    }
    if !the.last().is_some_and(|t| t.ma == 0 && t.gt == "EOF") {
        return Err(LoiDxf::Cut);
    }
    // cắt theo mã 0
    let dau: Vec<usize> = (0..the.len()).filter(|&i| the[i].ma == 0).collect();
    let mut d = Doc {
        khoi: HashMap::new(),
        ra: Tho::default(),
    };
    let mut phan = "";
    let mut khoi: Option<(String, Khoi)> = None;
    let mut chinh: Vec<PhanTu> = Vec::new();
    for (k, &i) in dau.iter().enumerate() {
        let het = dau.get(k + 1).copied().unwrap_or(the.len());
        let pt = PhanTu {
            ten: the[i].gt,
            the: &the[i + 1..het],
            dinh: Vec::new(),
        };
        match (pt.ten, phan) {
            ("SECTION", _) => phan = pt.chu(2),
            ("ENDSEC" | "EOF", _) => phan = "",
            ("BLOCK", "BLOCKS") => {
                khoi = Some((
                    pt.chu(2).to_lowercase(),
                    Khoi {
                        goc: [pt.so(10, 0.0)?, pt.so(20, 0.0)?],
                        pt: Vec::new(),
                    },
                ));
            }
            ("ENDBLK", "BLOCKS") => {
                if let Some((ten, kh)) = khoi.take() {
                    d.khoi.insert(ten, kh);
                }
            }
            ("VERTEX", "BLOCKS" | "ENTITIES") => {
                let noi = match &mut khoi {
                    Some((_, kh)) => &mut kh.pt,
                    None => &mut chinh,
                };
                if let Some(p) = noi.last_mut().filter(|p| p.ten == "POLYLINE") {
                    p.dinh.push(pt.the);
                }
            }
            (_, "BLOCKS") => {
                if let Some((_, kh)) = &mut khoi {
                    kh.pt.push(pt);
                }
            }
            (_, "ENTITIES") if pt.so(67, 0.0)? == 0.0 => chinh.push(pt),
            _ => {}
        }
    }
    for pt in &chinh {
        d.xet(pt, &Phep::DONG_NHAT, 0)?;
    }
    Ok(d.ra)
}

impl Doc<'_> {
    /// Điểm trong hệ của phần tử (OCS) → tọa độ thật.
    fn ra_diem(&self, pt: &PhanTu, m: &Phep, p: Diem) -> Result<Diem, LoiDxf> {
        Ok(m.diem(if nguoc(pt)? { [-p[0], p[1]] } else { p }))
    }

    fn duong(&mut self, pt: &PhanTu, pts: Vec<Diem>) -> Result<(), LoiDxf> {
        if pts.len() >= 2 {
            let kin = pt.so(70, 0.0)? as i64 & 1 == 1;
            self.ra.doan.push(Doan {
                level: pt.chu(8).into(),
                kind: if kin { "shape" } else { "line" }.into(),
                pts,
            });
        }
        Ok(())
    }

    fn xet(&mut self, pt: &PhanTu, m: &Phep, sau: u32) -> Result<(), LoiDxf> {
        match pt.ten {
            "LINE" => self.ra.doan.push(Doan {
                level: pt.chu(8).into(),
                kind: "line".into(),
                pts: vec![
                    m.diem([pt.so(10, 0.0)?, pt.so(20, 0.0)?]),
                    m.diem([pt.so(11, 0.0)?, pt.so(21, 0.0)?]),
                ],
            }),
            "LWPOLYLINE" => {
                let mut pts = Vec::new();
                let mut x = 0.0;
                for t in pt.the {
                    match t.ma {
                        10 => x = t.so()?,
                        20 => pts.push(self.ra_diem(pt, m, [x, t.so()?])?),
                        _ => {}
                    }
                }
                self.duong(pt, pts)?;
            }
            "POLYLINE" => {
                // chỉ polyline 2D ghi trong OCS (ezdxf is_2d_polyline: cờ 70 không có 8 / 16 / 64); 3D, lưới, mặt đã là WCS
                let hai_chieu = pt.so(70, 0.0)? as i64 & (8 | 16 | 64) == 0;
                let pts = pt
                    .dinh
                    .iter()
                    .map(|v| {
                        let p = [so_trong(v, 10, 0.0)?, so_trong(v, 20, 0.0)?];
                        if hai_chieu { self.ra_diem(pt, m, p) } else { Ok(m.diem(p)) }
                    })
                    .collect::<Result<_, _>>()?;
                self.duong(pt, pts)?;
            }
            "TEXT" => {
                let can = (pt.so(72, 0.0)? != 0.0 || pt.so(73, 0.0)? != 0.0) && pt.co(11);
                let (cx, cy) = if can { (11, 21) } else { (10, 20) };
                let [x, y] = self.ra_diem(pt, m, [pt.so(cx, 0.0)?, pt.so(cy, 0.0)?])?;
                let lines = vec![chu_text(pt.chu(1))];
                self.ra.texts.push(Chu {
                    level: pt.chu(8).into(),
                    lines,
                    x,
                    y,
                });
            }
            "MTEXT" => {
                // điểm chèn MTEXT luôn ở WCS
                let [x, y] = m.diem([pt.so(10, 0.0)?, pt.so(20, 0.0)?]);
                let s: String = pt.the.iter().filter(|t| t.ma == 1 || t.ma == 3).map(|t| t.gt).collect();
                self.ra.texts.push(Chu {
                    level: pt.chu(8).into(),
                    lines: chu_mtext(&s),
                    x,
                    y,
                });
            }
            "INSERT" if sau < 3 => {
                let Some(kh) = self.khoi.remove(&pt.chu(2).to_lowercase()) else {
                    return Ok(());
                };
                let g = phep_chen(pt, kh.goc)?;
                let m2 = m.sau(&g);
                let kq = kh.pt.iter().try_for_each(|con| self.xet(con, &m2, sau + 1));
                self.khoi.insert(pt.chu(2).to_lowercase(), kh);
                kq?;
            }
            _ => {}
        }
        Ok(())
    }
}

/// Trục đùn (0, 0, −1): hệ của phần tử lật trục x. Trục nghiêng → lỗi.
fn nguoc(pt: &PhanTu) -> Result<bool, LoiDxf> {
    if pt.so(210, 0.0)? != 0.0 || pt.so(220, 0.0)? != 0.0 {
        return Err(LoiDxf::TrucNghieng(pt.the.first().map_or(0, |t| t.dong)));
    }
    Ok(pt.so(230, 1.0)? < 0.0)
}

/// Ma trận của INSERT (ezdxf Insert.matrix44, phần phẳng): tỷ lệ → xoay → chèn, trừ gốc block; extrusion (0,0,-1) lật trục x.
fn phep_chen(pt: &PhanTu, goc: Diem) -> Result<Phep, LoiDxf> {
    let (sx, sy) = (pt.so(41, 1.0)?, pt.so(42, 1.0)?);
    let (sin, cos) = pt.so(50, 0.0)?.to_radians().sin_cos();
    let lat = if nguoc(pt)? { -1.0 } else { 1.0 };
    let g = Phep {
        a: lat * cos * sx,
        b: lat * -sin * sy,
        c: sin * sx,
        d: cos * sy,
        e: lat * pt.so(10, 0.0)?,
        f: pt.so(20, 0.0)?,
    };
    let [e, f] = g.diem([-goc[0], -goc[1]]);
    Ok(Phep { e, f, ..g })
}

/// "^I" → tab, "^ " → "^" (ezdxf caret_decode).
fn bo_mu(s: &str) -> String {
    let mut ra = String::with_capacity(s.len());
    let mut it = s.chars();
    while let Some(c) = it.next() {
        match (c, c == '^') {
            (_, true) => match it.next() {
                Some(' ') => ra.push('^'),
                Some(d) => ra.extend(char::from_u32(u32::from(d) ^ 64)),
                None => ra.push('^'),
            },
            _ => ra.push(c),
        }
    }
    ra
}

fn ky_tu_dac_biet(c: char) -> Option<char> {
    match c.to_ascii_lowercase() {
        'c' => Some('Ø'),
        'd' => Some('°'),
        'p' => Some('±'),
        '%' => Some('%'),
        _ => None,
    }
}

/// ezdxf Text.plain_text: %%c %%d %%p thành ký hiệu, bỏ %%k %%o %%u.
fn chu_text(s: &str) -> String {
    let cs: Vec<char> = bo_mu(s).chars().filter(|c| !matches!(c, '\n' | '\r')).collect();
    let mut ra = String::new();
    let mut i = 0;
    while i < cs.len() {
        // "%%" cuối chuỗi: ezdxf bỏ (mã sau rỗng, `'' in "kou"`)
        if cs[i..] == ['%', '%'] {
            break;
        }
        if let ['%', '%', c, ..] = cs[i..] {
            if let Some(d) = ky_tu_dac_biet(c) {
                ra.push(d);
                i += 3;
                continue;
            }
            if matches!(c.to_ascii_lowercase(), 'k' | 'o' | 'u') {
                i += 3;
                continue;
            }
        }
        ra.push(cs[i]);
        i += 1;
    }
    ra
}

/// ezdxf fast_plain_mtext: bỏ mã định dạng, \P xuống dòng.
fn chu_mtext(s: &str) -> Vec<String> {
    let cs: Vec<char> = bo_mu(s).chars().collect();
    let mut ra = String::new();
    let mut i = 0;
    while i < cs.len() {
        let c = cs[i];
        i += 1;
        match c {
            '\\' => {
                let Some(&l) = cs.get(i) else { break };
                i += 1;
                match l {
                    '\\' | '{' | '}' => ra.push(l),
                    'P' => ra.push('\n'),
                    'N' => ra.push(' '),
                    'L' | 'l' | 'O' | 'o' | 'K' | 'k' | 'X' => {}
                    _ => match cs[i..].iter().position(|&d| d == ';') {
                        Some(n) => {
                            if l == 'S' {
                                ra.extend(&cs[i..i + n]);
                            }
                            i += n + 1;
                        }
                        None => {
                            if l == 'S' {
                                ra.extend(&cs[i..]);
                            }
                            ra.push('\\');
                            ra.push(l);
                        }
                    },
                }
            }
            '{' | '}' => {}
            '%' if cs.get(i) == Some(&'%') => {
                i += 1;
                if let Some(&k) = cs.get(i) {
                    i += 1;
                    match ky_tu_dac_biet(k) {
                        Some(d) => ra.push(d),
                        None => ra.extend(['%', '%', k]),
                    }
                }
            }
            _ => ra.push(c),
        }
    }
    ra.split('\n').map(str::to_string).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn dxf(khoi: &str, pt: &str) -> String {
        format!("0\nSECTION\n2\nBLOCKS\n{khoi}0\nENDSEC\n0\nSECTION\n2\nENTITIES\n{pt}0\nENDSEC\n0\nEOF\n")
    }

    #[test]
    fn doc_duong_chu_va_block() -> Result<(), LoiDxf> {
        let khoi = "0\nBLOCK\n2\nKH\n10\n1\n20\n1\n0\nLINE\n8\nLevel 4\n10\n1\n20\n1\n11\n3\n21\n1\n0\nENDBLK\n";
        let pt = "0\nLWPOLYLINE\n8\nLevel 10\n70\n1\n10\n0\n20\n0\n10\n4\n20\n0\n10\n4\n20\n3\n\
                  0\nTEXT\n8\nLevel 13\n10\n5\n20\n6\n1\nNguyÔn %%d\n\
                  0\nMTEXT\n8\nLevel 13\n10\n7\n20\n8\n3\nThöa {\\fArial;1}\\P\n1\n99.5\n\
                  0\nINSERT\n8\n0\n2\nkh\n10\n100\n20\n200\n41\n2\n42\n2\n50\n90\n";
        let t = doc(dxf(khoi, pt).as_bytes())?;
        assert_eq!(t.doan[0].kind, "shape");
        assert_eq!(t.doan[0].pts, vec![[0.0, 0.0], [4.0, 0.0], [4.0, 3.0]]);
        assert_eq!(t.texts[0].lines, ["NguyÔn °"]);
        assert_eq!(t.texts[1].lines, ["Thöa 1", "99.5"]);
        let p = &t.doan[1].pts;
        assert!((p[0][0] - 100.0).abs() < 1e-9 && (p[0][1] - 200.0).abs() < 1e-9);
        assert!((p[1][0] - 100.0).abs() < 1e-9 && (p[1][1] - 204.0).abs() < 1e-9);
        Ok(())
    }

    #[test]
    fn phan_tu_lat_ra_toa_do_that() -> Result<(), LoiDxf> {
        let pt = "0\nTEXT\n8\nL\n10\n-5\n20\n6\n1\na\n230\n-1\n";
        let d = dxf("", pt);
        assert_eq!(doc(d.as_bytes())?.texts[0].x, 5.0);
        Ok(())
    }

    /// Kiểm chéo 24/11/2026 (so với ezdxf 1.4.5): "%%" cuối TEXT bị bỏ; POLYLINE 3D trục đùn −1 vẫn là WCS (không lật x), 2D thì lật.
    #[test]
    fn phan_tram_cuoi_va_polyline_3d() -> Result<(), LoiDxf> {
        assert_eq!(chu_text("x%%"), "x");
        assert_eq!(chu_text("%%E"), "%%E");
        let dinh = "0\nVERTEX\n8\n0\n10\n5\n20\n6\n0\nVERTEX\n8\n0\n10\n7\n20\n8\n0\nSEQEND\n";
        let pt = format!("0\nPOLYLINE\n8\nL\n70\n8\n230\n-1\n{dinh}0\nPOLYLINE\n8\nL\n70\n0\n230\n-1\n{dinh}");
        let t = doc(dxf("", &pt).as_bytes())?;
        assert_eq!(t.doan[0].pts, vec![[5.0, 6.0], [7.0, 8.0]]);
        assert_eq!(t.doan[1].pts, vec![[-5.0, 6.0], [-7.0, 8.0]]);
        Ok(())
    }

    #[test]
    fn file_hong_bao_loi_khong_sap() {
        assert!(matches!(doc(b"0\nSECTION\n"), Err(LoiDxf::Cut)));
        assert!(matches!(doc(b"x\ny\n"), Err(LoiDxf::MaNhom(1))));
        assert!(matches!(doc(b"0\nEOF\xff\n"), Err(LoiDxf::KhongUtf8)));
        let hong = dxf("", "0\nLINE\n10\nabc\n20\n1\n");
        assert!(matches!(doc(hong.as_bytes()), Err(LoiDxf::So(_))));
    }
}
