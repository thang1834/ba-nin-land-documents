//! Đọc một sheet theo luồng, không dựng bảng ô: các dòng như openpyxl `read_only` + `iter_rows(values_only=True)`, và `excel_io.dong_nhanh`.

use quick_xml::events::Event;

use crate::loi::{Kq, loi};
use crate::o::{GiaTri, MoiTruong, doc};
use crate::sheet::DONG_TOI_DA;
use crate::toa_do::{Vung, toa_do};
use crate::xml;

/// Số ô tối đa `cac_dong` dựng (kể cả ô đệm theo <dimension>).
const O_TOI_DA: u64 = 50_000_000;

struct Dong<'a> {
    so: u32,
    o: Vec<(u32, &'a str)>,
}

struct Quet<'a> {
    x: &'a str,
    d: xml::Doc<'a>,
    hang: u32,
    /// (cột, hàng) cuối theo <dimension>; None: không khai.
    cuoi: Option<(u32, u32)>,
    het: bool,
}

impl<'a> Quet<'a> {
    fn moi(x: &'a str) -> Kq<Self> {
        let mut q = Quet {
            x,
            d: xml::doc(x, 0),
            hang: 0,
            cuoi: None,
            het: false,
        };
        loop {
            match q.d.tiep()?.1 {
                Event::Start(e) | Event::Empty(e) if e.name().as_ref() == "dimension" => {
                    let r = xml::thuoc_tinh(&e, "ref")?.unwrap_or_default();
                    let v = Vung::doc(&r)?;
                    q.cuoi = Some((v.cot.1, v.hang.1));
                }
                Event::Start(e) if e.name().as_ref() == "sheetData" => return Ok(q),
                Event::Empty(e) if e.name().as_ref() == "sheetData" => {
                    q.het = true;
                    return Ok(q);
                }
                Event::Eof => return loi("sheet: thiếu sheetData"),
                _ => {}
            }
        }
    }

    fn tiep(&mut self) -> Kq<Option<Dong<'a>>> {
        if self.het {
            return Ok(None);
        }
        let (mut dong, mut c, mut dau_o) = (None::<Dong<'a>>, 0u32, 0usize);
        loop {
            let (dau, e, den) = self.d.tiep()?;
            let rong = matches!(e, Event::Empty(_));
            match e {
                Event::Eof => return loi("sheet: XML cụt"),
                Event::Start(e) | Event::Empty(e) => match e.name().as_ref() {
                    "row" => {
                        self.hang = match xml::thuoc_tinh(&e, "r")? {
                            None => self.hang + 1,
                            Some(r) => match r.parse() {
                                Ok(n) => n,
                                Err(_) => return loi("số dòng hỏng"),
                            },
                        };
                        if !(1..=DONG_TOI_DA).contains(&self.hang) {
                            return loi("số dòng ngoài trang tính");
                        }
                        let d = Dong {
                            so: self.hang,
                            o: Vec::new(),
                        };
                        if rong {
                            return Ok(Some(d));
                        }
                        (dong, c) = (Some(d), 0);
                    }
                    "c" => {
                        c = match xml::thuoc_tinh(&e, "r")? {
                            None => c + 1,
                            Some(r) => match toa_do(&r) {
                                Some((_, cot)) => cot,
                                None => return loi("tọa độ ô hỏng"),
                            },
                        };
                        if c > 16_384 {
                            return loi("cột ngoài trang tính");
                        }
                        dau_o = dau;
                        if rong && let Some(d) = &mut dong {
                            d.o.push((c, &self.x[dau..den]));
                        }
                    }
                    _ => {}
                },
                Event::End(e) => match e.name().as_ref() {
                    "c" => {
                        if let Some(d) = &mut dong {
                            d.o.push((c, &self.x[dau_o..den]));
                        }
                    }
                    "row" => return Ok(dong),
                    "sheetData" => {
                        self.het = true;
                        return Ok(None);
                    }
                    _ => {}
                },
                _ => {}
            }
        }
    }
}

/// Giá trị ô của chế độ read_only: `nho` = data_only. Công thức dùng chung (không `nho`) chưa dịch được ở đây → lỗi.
fn gia_tri(mt: &MoiTruong, x: &str, nho: bool) -> Kq<GiaTri> {
    if nho {
        return mt.doc_nho(x);
    }
    mt.doc(x)?
        .map_or_else(|| loi("công thức dùng chung: đọc bằng giá trị tính sẵn"), Ok)
}

/// `list(ws.iter_rows(min_row=tu, values_only=True))` của sổ mở read_only.
pub fn cac_dong(x: &str, mt: &MoiTruong, tu: u32, nho: bool) -> Kq<Vec<Vec<GiaTri>>> {
    cac_dong_theo(x, mt, tu, nho, true)
}

/// Như [`cac_dong`] sau `ws.reset_dimensions()` (cách pandas đọc): bỏ `<dimension>`, mỗi dòng dài tới ô cuối của chính nó, dòng thiếu là
/// dòng rỗng.
pub fn cac_dong_het(x: &str, mt: &MoiTruong, nho: bool) -> Kq<Vec<Vec<GiaTri>>> {
    cac_dong_theo(x, mt, 1, nho, false)
}

fn cac_dong_theo(x: &str, mt: &MoiTruong, tu: u32, nho: bool, kich_thuoc: bool) -> Kq<Vec<Vec<GiaTri>>> {
    let mut q = Quet::moi(x)?;
    if !kich_thuoc {
        q.cuoi = None;
    }
    let (cot_cuoi, hang_cuoi) = (q.cuoi.map(|c| c.0), q.cuoi.map(|c| c.1));
    let trong = vec![GiaTri::Rong; cot_cuoi.unwrap_or(0) as usize];
    let mut ra = Vec::new();
    let (mut dem, mut cuoi, mut dung) = (tu.max(1), 1, 0u64);
    while let Some(d) = q.tiep()? {
        cuoi = d.so;
        if hang_cuoi.is_some_and(|h| d.so > h) {
            break;
        }
        // <dimension> khai rộng (A1:XFD1048576) mà có ô ở xa: openpyxl trả bảng khổng lồ, ở đây nhường thay vì ngốn bộ nhớ
        let o_cuoi = d.o.last().map_or(0, |o| o.0);
        let du = (u64::from(d.so.saturating_sub(dem)) + 1).saturating_mul(u64::from(cot_cuoi.unwrap_or(o_cuoi).max(1)));
        dung = dung.saturating_add(du);
        if dung > O_TOI_DA {
            return loi("sheet quá nhiều ô để đọc");
        }
        while dem < d.so {
            dem += 1;
            ra.push(trong.clone());
        }
        if dem > d.so {
            continue;
        }
        dem += 1;
        let rong = cot_cuoi.or(d.o.last().map(|o| o.0)).unwrap_or(0);
        let mut hang = vec![GiaTri::Rong; rong as usize];
        for (c, x) in d.o {
            // openpyxl đọc cả ô ngoài bề rộng (để bỏ): ô hỏng ở đó cũng là lỗi
            let v = gia_tri(mt, x, nho)?;
            if let Some(o) = hang.get_mut(c as usize - 1) {
                *o = v;
            }
        }
        ra.push(hang);
    }
    if hang_cuoi.is_some_and(|h| h < cuoi)
        && u64::from(hang_cuoi.unwrap_or(0).saturating_sub(dem)).saturating_mul(u64::from(cot_cuoi.unwrap_or(0))) + dung > O_TOI_DA
    {
        return loi("sheet quá nhiều ô để đọc");
    }
    if hang_cuoi.is_some_and(|h| h < cuoi) {
        for _ in dem..=hang_cuoi.unwrap_or(0) {
            ra.push(trong.clone());
        }
    }
    Ok(ra)
}

/// excel_io.dong_nhanh: các dòng có trong file từ dòng 1, dòng trống giữa chừng bỏ qua, dòng ngắn không đệm. None: sheet không bắt đầu từ
/// dòng 1 hay dòng lộn thứ tự (nơi gọi đọc bằng `cac_dong`).
pub fn dong_nhanh(x: &str, mt: &MoiTruong) -> Kq<Option<Vec<Vec<GiaTri>>>> {
    let mut q = Quet::moi(x)?;
    let cuoi = q.cuoi;
    let (mut ra, mut truoc) = (Vec::new(), 0);
    while let Some(d) = q.tiep()? {
        if d.so <= truoc || (truoc == 0 && d.so != 1) {
            return Ok(None);
        }
        truoc = d.so;
        if cuoi.is_some_and(|c| d.so > c.1) {
            continue;
        }
        let o_cuoi = d.o.last().map(|o| o.0);
        let mut hang: Vec<GiaTri> = Vec::new();
        for (c, x) in d.o {
            let v = mt.doc_nho(x)?;
            if v == GiaTri::Rong || cuoi.is_some_and(|k| c > k.0) {
                continue;
            }
            let i = c as usize;
            if hang.len() < i {
                hang.resize(i, GiaTri::Rong);
            }
            hang[i - 1] = v;
        }
        if let (None, Some(c)) = (cuoi, o_cuoi) {
            hang.truncate(c as usize);
        }
        ra.push(hang);
    }
    Ok(Some(ra))
}

/// Số ô có công thức mà file không lưu giá trị tính sẵn.
pub fn cong_thuc_chua_tinh(x: &str, mt: &MoiTruong) -> Kq<usize> {
    let mut q = Quet::moi(x)?;
    let mut n = 0;
    while let Some(d) = q.tiep()? {
        for (_, x) in d.o {
            if x.contains("<f") && doc(x, &mt.chung)?.cong_thuc.is_some() && mt.doc_nho(x)? == GiaTri::Rong {
                n += 1;
            }
        }
    }
    Ok(n)
}

#[cfg(test)]
mod tests {
    use super::*;

    const X: &str = concat!(
        r#"<worksheet><dimension ref="A1:C4"/><sheetData><row r="1"><c r="A1"><v>1</v></c></row>"#,
        r#"<row r="3"><c r="B3" t="b"><v>1</v></c><c r="D3"><v>9</v></c></row><row r="4"><c r="A4"><f>B1</f><v/></c></row></sheetData></worksheet>"#
    );

    #[test]
    fn nhu_iter_rows() {
        let mt = MoiTruong::moi();
        let d = cac_dong(X, &mt, 1, true).unwrap();
        assert_eq!(d.len(), 4);
        assert!(d.iter().all(|h| h.len() == 3));
        assert_eq!(d[2][1], GiaTri::Dung(true));
        assert_eq!(cac_dong(X, &mt, 3, true).unwrap().len(), 2);
        let n = dong_nhanh(X, &mt).unwrap().unwrap();
        assert_eq!(n.iter().map(Vec::len).collect::<Vec<_>>(), [1, 2, 0]);
        assert_eq!(cong_thuc_chua_tinh(X, &mt).unwrap(), 1);
        let y = X.replace(r#"<dimension ref="A1:C4"/>"#, "");
        assert_eq!(
            cac_dong(&y, &mt, 1, true).unwrap().iter().map(Vec::len).collect::<Vec<_>>(),
            [1, 0, 4, 1]
        );
        assert!(dong_nhanh(&X.replace("r=\"1\"", "r=\"2\""), &mt).unwrap().is_none());
    }
}
