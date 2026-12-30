//! Đọc DXF do MicroStation xuất (AC1024, UTF-8) → dữ liệu thô, như `doc_dgn.read_dxf` với ezdxf: LINE, LWPOLYLINE, POLYLINE, TEXT,
//! MTEXT, INSERT (trải block về tọa độ thật, tối đa 3 lớp). Phần tử lật gương (extrusion 0,0,−1) ra tọa độ thật (WCS) như bản Python
//! từ 23/11/2026. INSERT lồng trải như ezdxf (mô-đun `ez`: biến đổi INSERT con theo ma trận của INSERT cha, rồi dựng ma trận riêng),
//! kể cả block tự gọi lại (tới 3 lớp); INSERT gọi block không có, hệ đích không trực giao, đa tuyến có cung trong block co giãn không đều
//! → [`LoiDxf::ChuaTrung`] (người gọi nhường bản Python). Không dùng crate `dxf`: nó không trải block, không bóc mã định dạng MTEXT.
//! Chuyển từ rust/thu-nghiem/dgn.

use std::collections::HashMap;

use crate::tho::{Chu, Diem, Doan, Tho};

mod ez;

use ez::{M44, V3};

/// File DXF hỏng: câu có số dòng, không mang nội dung file.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum LoiDxf {
    MaNhom(usize),
    So(usize),
    KhongUtf8,
    Cut,
    /// Phần tử có trục đùn nghiêng (không song song trục z): chưa chắc trải đúng như ezdxf
    TrucNghieng(usize),
    /// Dạng INSERT bản này chưa trải trùng ezdxf (dòng, dạng): người gọi nhường bản Python
    ChuaTrung(usize, &'static str),
}

impl std::fmt::Display for LoiDxf {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            LoiDxf::MaNhom(d) => write!(f, "dòng {d}: mã nhóm không phải số"),
            LoiDxf::So(d) => write!(f, "dòng {d}: số không hợp lệ"),
            LoiDxf::KhongUtf8 => f.write_str("không phải UTF-8 (bản DXF cũ hơn AC1021)"),
            LoiDxf::Cut => f.write_str("thiếu dòng EOF: file cụt"),
            LoiDxf::TrucNghieng(d) => write!(f, "dòng {d}: trục đùn nghiêng chưa hỗ trợ"),
            LoiDxf::ChuaTrung(d, dang) => write!(f, "dòng {d}: {dang} — chưa chắc trải như ezdxf"),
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
    /// Phần phẳng của ma trận ezdxf
    fn tu(m: &M44) -> Self {
        let m = &m.0;
        Self {
            a: m[0],
            b: m[4],
            c: m[1],
            d: m[5],
            e: m[12],
            f: m[13],
        }
    }

    fn diem(&self, [x, y]: Diem) -> Diem {
        [self.a * x + self.b * y + self.e, self.c * x + self.d * y + self.f]
    }
}

struct Khoi<'a> {
    goc: V3,
    pt: Vec<PhanTu<'a>>,
}

struct Doc<'a> {
    khoi: HashMap<String, Khoi<'a>>,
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
    let mut khoi_ds: HashMap<String, Khoi> = HashMap::new();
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
                        goc: V3::new(pt.so(10, 0.0)?, pt.so(20, 0.0)?, pt.so(30, 0.0)?),
                        pt: Vec::new(),
                    },
                ));
            }
            ("ENDBLK", "BLOCKS") => {
                if let Some((ten, kh)) = khoi.take() {
                    khoi_ds.insert(ten, kh);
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
    let d = Doc { khoi: khoi_ds };
    let mut ra = Tho::default();
    for pt in &chinh {
        d.xet(&mut ra, pt, &M44::DON_VI, 0)?;
    }
    Ok(ra)
}

/// Điểm trong hệ của phần tử (OCS) → tọa độ thật.
fn ra_diem(pt: &PhanTu, m: &Phep, p: Diem) -> Result<Diem, LoiDxf> {
    Ok(m.diem(if nguoc(pt)? { [-p[0], p[1]] } else { p }))
}

fn duong(ra: &mut Tho, pt: &PhanTu, pts: Vec<Diem>) -> Result<(), LoiDxf> {
    if pts.len() >= 2 {
        let kin = pt.so(70, 0.0)? as i64 & 1 == 1;
        ra.doan.push(Doan {
            level: pt.chu(8).into(),
            kind: if kin { "shape" } else { "line" }.into(),
            pts,
        });
    }
    Ok(())
}

impl Doc<'_> {
    /// Một phần tử; `mt`: ma trận của INSERT đang trải (đơn vị ở modelspace)
    fn xet(&self, ra: &mut Tho, pt: &PhanTu, mt: &M44, sau: u32) -> Result<(), LoiDxf> {
        let m = &Phep::tu(mt);
        match pt.ten {
            "LINE" => ra.doan.push(Doan {
                level: pt.chu(8).into(),
                kind: "line".into(),
                pts: vec![
                    m.diem([pt.so(10, 0.0)?, pt.so(20, 0.0)?]),
                    m.diem([pt.so(11, 0.0)?, pt.so(21, 0.0)?]),
                ],
            }),
            "LWPOLYLINE" => {
                cung_khong_deu(pt, pt.the.iter().filter(|t| t.ma == 42), mt)?;
                let mut pts = Vec::new();
                let mut x = 0.0;
                for t in pt.the {
                    match t.ma {
                        10 => x = t.so()?,
                        20 => pts.push(ra_diem(pt, m, [x, t.so()?])?),
                        _ => {}
                    }
                }
                duong(ra, pt, pts)?;
            }
            "POLYLINE" => {
                // chỉ polyline 2D ghi trong OCS (ezdxf is_2d_polyline: cờ 70 không có 8 / 16 / 64); 3D, lưới, mặt đã là WCS
                let hai_chieu = pt.so(70, 0.0)? as i64 & (8 | 16 | 64) == 0;
                if hai_chieu {
                    cung_khong_deu(pt, pt.dinh.iter().flat_map(|v| v.iter().filter(|t| t.ma == 42)), mt)?;
                }
                let pts = pt
                    .dinh
                    .iter()
                    .map(|v| {
                        let p = [so_trong(v, 10, 0.0)?, so_trong(v, 20, 0.0)?];
                        if hai_chieu { ra_diem(pt, m, p) } else { Ok(m.diem(p)) }
                    })
                    .collect::<Result<_, _>>()?;
                duong(ra, pt, pts)?;
            }
            "TEXT" => {
                let can = (pt.so(72, 0.0)? != 0.0 || pt.so(73, 0.0)? != 0.0) && pt.co(11);
                let (cx, cy) = if can { (11, 21) } else { (10, 20) };
                let [x, y] = ra_diem(pt, m, [pt.so(cx, 0.0)?, pt.so(cy, 0.0)?])?;
                let lines = vec![chu_text(pt.chu(1))];
                ra.texts.push(Chu {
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
                ra.texts.push(Chu {
                    level: pt.chu(8).into(),
                    lines: chu_mtext(&s),
                    x,
                    y,
                });
            }
            "INSERT" if sau < 3 => {
                let dong = pt.the.first().map_or(0, |t| t.dong);
                // ezdxf: block không có → DXFStructureError, bản Python đếm "bỏ qua phần tử lỗi" (nhật ký khác) → nhường
                let Some(kh) = self.khoi.get(&pt.chu(2).to_lowercase()) else {
                    return Err(LoiDxf::ChuaTrung(dong, "INSERT gọi block không có"));
                };
                nguoc(pt)?;
                let mut i = ez::Insert {
                    chen: V3::new(pt.so(10, 0.0)?, pt.so(20, 0.0)?, pt.so(30, 0.0)?),
                    ty_le: [pt.so(41, 1.0)?, pt.so(42, 1.0)?, pt.so(43, 1.0)?],
                    xoay: pt.so(50, 0.0)?,
                    dun: V3::new(pt.so(210, 0.0)?, pt.so(220, 0.0)?, pt.so(230, 1.0)?),
                };
                // INSERT trong block: ezdxf biến đổi nó theo ma trận của INSERT cha trước (Insert.transform), rồi mới dựng ma trận riêng
                if sau > 0 {
                    i = ez::bien_doi_insert(&i, mt).ok_or(LoiDxf::ChuaTrung(dong, "INSERT lồng trong block co giãn không đều có xoay"))?;
                }
                let con = ez::ma_tran_insert(&i, kh.goc);
                for p in &kh.pt {
                    self.xet(ra, p, &con, sau + 1)?;
                }
            }
            _ => {}
        }
        Ok(())
    }
}

/// Đa tuyến có cung (bulge khác 0) trong block co giãn không đều: ezdxf tách ra LINE / ELLIPSE (bản Python ra từng nét thẳng, bỏ cung)
/// → nhường. `bulge`: các thẻ 42 của nó.
fn cung_khong_deu<'b>(pt: &PhanTu, bulge: impl Iterator<Item = &'b The<'b>>, mt: &M44) -> Result<(), LoiDxf> {
    let mut co_cung = false;
    for t in bulge {
        if t.so()? != 0.0 {
            co_cung = true;
            break;
        }
    }
    let dun = V3::new(pt.so(210, 0.0)?, pt.so(220, 0.0)?, pt.so(230, 1.0)?);
    if co_cung && !ez::deu(dun, mt) {
        return Err(LoiDxf::ChuaTrung(
            pt.the.first().map_or(0, |t| t.dong),
            "đa tuyến có cung trong block co giãn không đều",
        ));
    }
    Ok(())
}

/// Trục đùn (0, 0, −1): hệ của phần tử lật trục x. Trục nghiêng → lỗi.
fn nguoc(pt: &PhanTu) -> Result<bool, LoiDxf> {
    if pt.so(210, 0.0)? != 0.0 || pt.so(220, 0.0)? != 0.0 {
        return Err(LoiDxf::TrucNghieng(pt.the.first().map_or(0, |t| t.dong)));
    }
    Ok(pt.so(230, 1.0)? < 0.0)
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

    /// INSERT lồng trải như ezdxf (biến đổi INSERT con theo ma trận INSERT cha rồi dựng ma trận riêng): giá trị lấy từ `doc_dgn.read_dxf`
    /// (ezdxf 1.4.5) — block cha co giãn đều; block cha xoay + co giãn không đều, INSERT con xoay, gốc block con khác 0; cả hai lật trục
    /// đùn; block tự gọi lại (ezdxf trải tới 3 lớp: 2 nét). INSERT gọi block không có → nhường.
    #[test]
    fn insert_long_trung_ezdxf() -> Result<(), LoiDxf> {
        let doc_voi = |goc_con: &str, con: &str, cha: &str, tu_goi: &str| {
            let khoi = format!(
                "0\nBLOCK\n2\nCON\n{goc_con}0\nLINE\n8\nL1\n10\n1.25\n20\n2.5\n11\n7.3\n21\n4.1\n0\nENDBLK\n\
                 0\nBLOCK\n2\nCHA\n10\n3.5\n20\n1.25\n0\nINSERT\n8\n0\n2\nCON\n10\n10.37\n20\n20.11\n41\n1.7\n42\n-2.5\n{con}\
                 {tu_goi}0\nENDBLK\n"
            );
            let pt = format!("0\nINSERT\n8\n0\n2\nCHA\n10\n406503.123\n20\n2351807.456\n{cha}");
            doc(dxf(&khoi, &pt).as_bytes()).map(|t| t.doan.into_iter().map(|d| d.pts).collect::<Vec<_>>())
        };
        let goc0 = "10\n0\n20\n0\n";
        assert_eq!(
            doc_voi(goc0, "", "41\n0.200002\n42\n0.200002\n", "")?,
            [[[406504.92201799003, 2351809.9780252194], [406506.97903856, 2351809.1780172195]]]
        );
        assert_eq!(
            doc_voi("10\n1.5\n20\n-0.75\n", "50\n17.3\n", "50\n30\n41\n2\n42\n3\n", "")?,
            [[[406506.2222047275, 2351848.662756737], [406527.84320436674, 2351858.645605759]]]
        );
        assert_eq!(
            doc_voi(
                goc0,
                "50\n-200.5\n210\n0\n220\n0\n230\n-1\n",
                "50\n123.4\n210\n0\n220\n0\n230\n-1\n",
                ""
            )?,
            [[[-406489.61348142714, 2351781.6966988635], [-406478.94652004185, 2351784.5246238634]]]
        );
        assert_eq!(doc_voi(goc0, "", "", "0\nINSERT\n8\n0\n2\ncha\n10\n11\n20\n3\n50\n45\n")?.len(), 2);
        let khong = doc(dxf("", "0\nINSERT\n8\n0\n2\nKHONG\n10\n1\n20\n1\n").as_bytes());
        assert!(matches!(khong, Err(LoiDxf::ChuaTrung(..))));
        Ok(())
    }

    /// Kiểm chéo GĐ6: đa tuyến có cung (bulge) trong block co giãn không đều — ezdxf 1.4.5 (NonUniformScalingError) tách ra LINE / ELLIPSE,
    /// bản Python ra 1 nét 2 điểm thay 1 đa tuyến 3 điểm → nhường. Đều / lật đều / tỷ lệ z khác / không cung / polyline 3D / modelspace
    /// thì ezdxf giữ nguyên đa tuyến → không nhường. Lồng: block cha không đều làm INSERT con đều thành không đều.
    #[test]
    fn da_tuyen_co_cung_trong_block_khong_deu_thi_nhuong() -> Result<(), LoiDxf> {
        let lw = |b: &str| format!("0\nLWPOLYLINE\n8\nP\n70\n0\n10\n0\n20\n0\n42\n{b}\n10\n4\n20\n0\n10\n4\n20\n3\n");
        let pl = |co: &str| {
            format!(
                "0\nPOLYLINE\n8\nP\n66\n1\n70\n{co}\n0\nVERTEX\n8\nP\n10\n0\n20\n0\n42\n0.5\n0\nVERTEX\n8\nP\n10\n4\n20\n0\n\
                 0\nVERTEX\n8\nP\n10\n4\n20\n3\n0\nSEQEND\n"
            )
        };
        let khoi = |than: &str| format!("0\nBLOCK\n2\nK\n10\n0\n20\n0\n{than}0\nENDBLK\n");
        let chen = |ty_le: &str| format!("0\nINSERT\n8\n0\n2\nK\n10\n5\n20\n5\n{ty_le}");
        let nhuong = |k: &str, p: &str| matches!(doc(dxf(k, p).as_bytes()), Err(LoiDxf::ChuaTrung(..)));
        assert!(nhuong(&khoi(&lw("0.5")), &chen("41\n2\n42\n3\n")));
        assert!(nhuong(&khoi(&pl("0")), &chen("41\n2\n42\n3\n")));
        for (k, p) in [
            (khoi(&lw("0.5")), chen("41\n2\n42\n2\n")),
            (khoi(&lw("0.5")), chen("41\n2\n42\n-2\n")),
            (khoi(&lw("0.5")), chen("41\n2\n42\n2\n43\n7\n")),
            (khoi(&lw("0")), chen("41\n2\n42\n3\n")),
            (khoi(&pl("8")), chen("41\n2\n42\n3\n")),
            (String::new(), lw("0.5")),
        ] {
            assert_eq!(doc(dxf(&k, &p).as_bytes())?.doan[0].pts.len(), 3);
        }
        let cha = "0\nBLOCK\n2\nA\n10\n0\n20\n0\n0\nINSERT\n8\n0\n2\nK\n10\n1\n20\n1\n0\nENDBLK\n";
        assert!(nhuong(
            &format!("{}{cha}", khoi(&lw("0.5"))),
            "0\nINSERT\n8\n0\n2\nA\n10\n0\n20\n0\n41\n1\n42\n4\n"
        ));
        Ok(())
    }

    /// Như trên, cấu trúc khác (gốc block khác 0, cung ở VERTEX của POLYLINE 2D, MINSERT 70 / 71 — ezdxf chỉ trải bản đầu): nhường khi
    /// không đều; đều / POLYLINE 3D / không cung thì giá trị nét Q trùng `doc_dgn.read_dxf` (ezdxf 1.4.5).
    #[test]
    fn da_tuyen_co_cung_minsert_gia_tri_nhu_ezdxf() -> Result<(), LoiDxf> {
        let khoi = |cung_lw: &str, cung_pl: &str, co_pl: i32| {
            format!(
                "0\nBLOCK\n2\nCUNG\n10\n0.5\n20\n0.25\n\
                 0\nLWPOLYLINE\n8\nP\n90\n3\n70\n1\n10\n0\n20\n0\n42\n{cung_lw}\n10\n4\n20\n0\n10\n4\n20\n3\n\
                 0\nPOLYLINE\n8\nQ\n66\n1\n70\n{co_pl}\n0\nVERTEX\n8\nQ\n10\n1\n20\n1\n42\n{cung_pl}\n0\nVERTEX\n8\nQ\n10\n5\n20\n2\n\
                 0\nSEQEND\n8\nQ\n0\nENDBLK\n"
            )
        };
        let chen = |ts: &str| format!("0\nINSERT\n8\n0\n2\nCUNG\n10\n100\n20\n200\n{ts}70\n3\n71\n2\n44\n10\n45\n5\n");
        let doc_voi = |k: String, c: String| doc(dxf(&k, &c).as_bytes());
        assert!(matches!(
            doc_voi(khoi("0.5", "0", 0), chen("41\n2\n42\n3\n")),
            Err(LoiDxf::ChuaTrung(..))
        ));
        assert!(matches!(
            doc_voi(khoi("0", "0.7", 0), chen("41\n2\n42\n-3\n")),
            Err(LoiDxf::ChuaTrung(..))
        ));
        let deu = doc_voi(khoi("0.5", "0.7", 0), chen("41\n2\n42\n2\n50\n30\n"))?;
        assert_eq!(
            deu.doan[1].pts,
            [[100.11602540378445, 201.79903810567666], [106.04422863405995, 207.53108891324555]]
        );
        let ba_chieu = doc_voi(khoi("0", "0.7", 8), chen("41\n2\n42\n3\n"))?;
        assert_eq!(ba_chieu.doan[1].pts, [[101.0, 202.25], [109.0, 205.25]]);
        let khong_cung = doc_voi(khoi("0", "0", 0), chen("41\n2\n42\n-3\n50\n15\n"))?;
        assert_eq!(
            khong_cung.doan[1].pts,
            [[101.54826867776974, 198.0854859359521], [110.05213242338985, 197.25826081790507]]
        );
        Ok(())
    }

    /// Kiểm chéo GĐ6: block cha lật gương (tỷ lệ x âm, y dương, xoay) chứa INSERT con xoay — ezdxf đổi dấu tỷ lệ y của INSERT con
    /// (`expected_uy` ngược `uy`); giá trị từ `doc_dgn.read_dxf` (ezdxf 1.4.5).
    #[test]
    fn insert_long_trong_block_lat_guong() -> Result<(), LoiDxf> {
        let khoi = "0
BLOCK
2
CON
10
0
20
0
0
LINE
8
L1
10
1.25
20
2.5
11
7.3
21
4.1
0
ENDBLK
                    0
BLOCK
2
CHA
10
3.5
20
1.25
0
INSERT
8
0
2
CON
10
10.37
20
20.11
41
1.5
42
1.5
50
17.3
0
ENDBLK
";
        let pt = "0
INSERT
8
0
2
CHA
10
406503.123
20
2351807.456
41
-2
42
2
50
30
";
        assert_eq!(
            doc(dxf(khoi, pt).as_bytes())?.doan[0].pts,
            [[406467.05670987954, 2351839.744564044], [406448.29549612605, 2351840.436921246]]
        );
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
