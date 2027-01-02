//! Mô tả sổ ra: thay cho Workbook của openpyxl ở các thao tác Bước 1 dùng (to_excel của pandas, append, insert_rows(1), merge_cells,
//! độ rộng, kiểm dữ liệu, ghi chú, định dạng có điều kiện). Bên gọi (crate xlsx) dựng file từ mô tả này.
//!
//! Kiểu ô (`KieuO`) ứng với đối tượng openpyxl như sau (phông mặc định của sổ khi không nói):
//! - `T1`: Font(bold=True, size=11), PatternFill('solid', 'FFF2CC'), viền thin bốn cạnh, Alignment(center, center, wrap_text=True)
//! - `T2`: Font(bold=True, size=10), PatternFill('solid', 'D6E4F0'), viền thin bốn cạnh, Alignment(center, center, wrap_text=True)
//! - `Trai`: Alignment(left, center, wrap_text=True); `DiaChi`: Alignment(left, center, wrap_text=False); `Giua`: Alignment(center, center, wrap_text=True)
//! - `Khong`: không kiểu. Dạng số (`dang`) đi kèm bất kỳ kiểu nào: 'YYYY-MM-DD HH:MM:SS' (pandas ghi ngày giờ), 'yyyy-mm-dd h:mm:ss' /
//!   'h:mm:ss' (openpyxl tự đặt khi gán datetime / time).
//!
//! Chuỗi bắt đầu bằng "=" là công thức như khi gán cho ô openpyxl (`GiaTri::tu_chu` của crate xlsx); chuỗi '' là ô có giá trị '' (pandas
//! ghi ô thiếu như vậy; openpyxl ghi `t="s"` không có `<v>`). Ô gộp (MergedCell) là ô `Trong` có kiểu.
//!
//! Kiểm dữ liệu (`Chon`): DataValidation(type='list', allow_blank=True, showDropDown=False), showErrorMessage=True, errorStyle='stop',
//! errorTitle='Giá trị không hợp lệ', error='Vui lòng chọn giá trị trong danh sách.', showInputMessage=True,
//! prompt='Chọn giá trị bằng mũi tên dropdown.', promptTitle = `tieu_de`. Định dạng có điều kiện (`ToMau`): CellIsRule(operator='equal',
//! formula=[`cong_thuc`], fill=PatternFill('solid', fgColor=`nen`), font=Font(color=`chu`)), ưu tiên `uu_tien`.

use std::collections::{BTreeMap, BTreeSet};

use crate::Thoat;
use crate::doc::chu_cot;
use crate::gia::O;
use crate::j::J;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum KieuO {
    Khong,
    T1,
    T2,
    Trai,
    DiaChi,
    Giua,
}

impl KieuO {
    fn ten(self) -> &'static str {
        match self {
            KieuO::Khong => "",
            KieuO::T1 => "t1",
            KieuO::T2 => "t2",
            KieuO::Trai => "trai",
            KieuO::DiaChi => "dc",
            KieuO::Giua => "giua",
        }
    }
}

pub const DANG_PANDAS: &str = "YYYY-MM-DD HH:MM:SS";

#[derive(Debug, Clone, PartialEq)]
pub struct OTrang {
    pub gt: O,
    pub kieu: KieuO,
    pub dang: Option<&'static str>,
}

#[derive(Debug, Clone, PartialEq)]
pub struct Chon {
    /// Vùng áp (`str(sqref)`, "E3" khi chỉ một ô)
    pub o: String,
    pub cong_thuc: String,
    pub tieu_de: String,
}

#[derive(Debug, Clone, PartialEq)]
struct ToMau {
    o: String,
    cong_thuc: String,
    uu_tien: i64,
    /// ARGB như openpyxl lưu ('00C6EFCE')
    nen: String,
    chu: String,
}

/// Một sheet ra.
#[derive(Debug, Clone, Default)]
pub struct Trang {
    pub ten: String,
    /// sheet_state = 'hidden' (chỉ đặt lúc tạo qua [`Trang::moi_an`])
    an: bool,
    /// (dòng, cột) từ 1 → ô có tồn tại (như `ws._cells`)
    pub o: BTreeMap<(usize, usize), OTrang>,
    /// (dòng đầu, cột đầu, dòng cuối, cột cuối), thứ tự gộp
    pub gop: Vec<(usize, usize, usize, usize)>,
    gop_o: BTreeSet<(usize, usize)>,
    pub cao: BTreeMap<usize, f64>,
    /// cột (từ 1) → độ rộng
    pub rong: BTreeMap<usize, f64>,
    pub chon: Vec<Chon>,
    /// (dòng, cột) → (chữ, tác giả)
    pub ghi_chu: BTreeMap<(usize, usize), (String, String)>,
    /// Định dạng có điều kiện, thứ tự thêm; ưu tiên do [`Trang::them_to_mau`] cấp
    to_mau: Vec<ToMau>,
    dong_append: usize,
}

/// Ký tự openpyxl không cho vào ô (ILLEGAL_CHARACTERS_RE) → IllegalCharacterError
fn kiem_chu(o: &O) -> Result<(), Thoat> {
    if let O::Chu(s) = o
        && s.chars()
            .any(|c| matches!(c, '\0'..='\u{8}' | '\u{b}' | '\u{c}' | '\u{e}'..='\u{1f}'))
    {
        return Err(Thoat::Hong("IllegalCharacterError"));
    }
    Ok(())
}

/// Dạng số openpyxl tự đặt khi gán giá trị (ô đang General)
fn dang_tu_dong(o: &O) -> Option<&'static str> {
    match o {
        O::Ngay(_) => Some("yyyy-mm-dd h:mm:ss"),
        O::Gio(_) => Some("h:mm:ss"),
        _ => None,
    }
}

/// "E3:E10", "E3" khi một ô (str của CellRange)
pub fn vung(c: usize, r1: usize, r2: usize) -> String {
    let l = chu_cot(c);
    if r1 == r2 { format!("{l}{r1}") } else { format!("{l}{r1}:{l}{r2}") }
}

impl Trang {
    pub fn moi(ten: &str) -> Trang {
        Trang {
            ten: ten.to_string(),
            ..Trang::default()
        }
    }

    /// Sheet ẩn ngay từ lúc tạo (`sheet_state = 'hidden'`, vd sheet danh mục `_DANH_MUC`).
    pub fn moi_an(ten: &str) -> Trang {
        Trang {
            an: true,
            ..Trang::moi(ten)
        }
    }

    /// Trạng thái sheet khi ghi sổ: `Some("hidden")` nếu sheet ẩn, sheet thường thì `None`.
    pub fn trang_thai(&self) -> Option<&'static str> {
        self.an.then_some("hidden")
    }

    /// `ws.max_row` (sheet không ô nào → 1)
    pub fn max_row(&self) -> usize {
        self.o.keys().map(|k| k.0).max().unwrap_or(1)
    }

    pub fn max_col(&self) -> usize {
        self.o.keys().map(|k| k.1).max().unwrap_or(1)
    }

    /// `ws.cell(r, c)` (tạo ô trống nếu chưa có)
    pub fn o_mut(&mut self, r: usize, c: usize) -> &mut OTrang {
        self.o.entry((r, c)).or_insert(OTrang {
            gt: O::Trong,
            kieu: KieuO::Khong,
            dang: None,
        })
    }

    pub fn gia(&self, r: usize, c: usize) -> O {
        self.o.get(&(r, c)).map_or(O::Trong, |x| x.gt.clone())
    }

    /// `cell.value = v` của openpyxl (ô gộp → AttributeError)
    pub fn gan(&mut self, r: usize, c: usize, gt: O) -> Result<(), Thoat> {
        if self.gop_o.contains(&(r, c)) {
            return Err(Thoat::Hong("AttributeError"));
        }
        kiem_chu(&gt)?;
        let o = self.o_mut(r, c);
        if o.dang.is_none() {
            o.dang = dang_tu_dong(&gt);
        }
        o.gt = gt;
        Ok(())
    }

    /// Ô do pandas ghi (`to_excel`): giá trị + dạng số pandas đặt
    pub fn gan_pandas(&mut self, r: usize, c: usize, gt: O, dang: Option<&'static str>) -> Result<(), Thoat> {
        self.gan(r, c, gt)?;
        if dang.is_some() {
            self.o_mut(r, c).dang = dang;
        }
        Ok(())
    }

    /// `ws.append(dòng)`: tạo ô cả khi None
    pub fn them_dong(&mut self, dong: &[O]) -> Result<(), Thoat> {
        let r = self.dong_append + 1;
        for (c, v) in dong.iter().enumerate() {
            self.o_mut(r, c + 1);
            if !matches!(v, O::Trong) {
                self.gan(r, c + 1, v.clone())?;
            }
        }
        self.dong_append = r;
        Ok(())
    }

    pub fn dat_dong_append(&mut self, r: usize) {
        self.dong_append = r;
    }

    /// `ws.insert_rows(1)`: mọi ô dời xuống một dòng (chỉ dùng khi chưa có ô gộp, kiểm dữ liệu, ghi chú)
    pub fn chen_dong_1(&mut self) {
        let cu = std::mem::take(&mut self.o);
        self.o = cu.into_iter().map(|((r, c), v)| ((r + 1, c), v)).collect();
    }

    /// `ws.merge_cells(...)`: ô trừ ô đầu thành ô gộp (mất giá trị, kiểu); vùng nằm gọn trong vùng đã gộp thì không thêm vào danh sách
    pub fn gop_o(&mut self, r1: usize, c1: usize, r2: usize, c2: usize) -> Result<(), Thoat> {
        if c2 < c1 || r2 < r1 {
            return Err(Thoat::Hong("ValueError"));
        }
        let trong = self.gop.iter().any(|&(a, b, c, d)| r1 >= a && c1 >= b && r2 <= c && c2 <= d);
        if !trong {
            self.gop.push((r1, c1, r2, c2));
        }
        for r in r1..=r2 {
            for c in c1..=c2 {
                if (r, c) != (r1, c1) {
                    self.o.insert(
                        (r, c),
                        OTrang {
                            gt: O::Trong,
                            kieu: KieuO::Khong,
                            dang: None,
                        },
                    );
                    self.gop_o.insert((r, c));
                }
            }
        }
        Ok(())
    }

    /// `ws.column_dimensions[chữ]` (chưa có → độ rộng mặc định 13)
    pub fn rong_cot(&mut self, c: usize) -> &mut f64 {
        self.rong.entry(c).or_insert(13.0)
    }

    /// Thêm định dạng có điều kiện (`CellIsRule` equal): ưu tiên là lớn nhất hiện có + 1 (chưa có → 1),
    /// như openpyxl cấp khi `ws.conditional_formatting.add` nối tiếp.
    pub fn them_to_mau(&mut self, o: String, cong_thuc: String, nen: &str, chu: &str) {
        let uu_tien = self.to_mau.iter().map(|t| t.uu_tien).max().unwrap_or(0) + 1;
        self.to_mau.push(ToMau {
            o,
            cong_thuc,
            uu_tien,
            nen: nen.into(),
            chu: chu.into(),
        });
    }

    /// Các định dạng có điều kiện theo thứ tự thêm, dạng (vùng, công thức, màu nền, màu chữ)
    /// để bên ghi sổ dựng file; ưu tiên không lộ ra vì thứ tự thêm đã là thứ tự ưu tiên.
    pub fn dinh_dang_dieu_kien(&self) -> impl Iterator<Item = (&str, &str, &str, &str)> {
        self.to_mau
            .iter()
            .map(|t| (t.o.as_str(), t.cong_thuc.as_str(), t.nen.as_str(), t.chu.as_str()))
    }

    /// Mô tả JSON như `py_b1.mo_ta_sheet`.
    pub fn j(&self) -> J {
        let (mr, mc) = (self.max_row(), self.max_col());
        let mut o = Vec::with_capacity(mr);
        for r in 1..=mr {
            let mut d = Vec::with_capacity(mc);
            for c in 1..=mc {
                d.push(match self.o.get(&(r, c)) {
                    None => J::Null,
                    Some(x) => {
                        let mut k = x.kieu.ten().to_string();
                        if let Some(dang) = x.dang {
                            k = format!("{k}|{dang}");
                        }
                        J::List(vec![x.gt.j(), J::Str(k)])
                    }
                });
            }
            o.push(J::List(d));
        }
        let mut gop: Vec<_> = self.gop.clone();
        gop.sort_unstable();
        let gop = gop
            .iter()
            .map(|&(r1, c1, r2, c2)| {
                if (r1, c1) == (r2, c2) {
                    J::Str(format!("{}{r1}", chu_cot(c1)))
                } else {
                    J::Str(format!("{}{r1}:{}{r2}", chu_cot(c1), chu_cot(c2)))
                }
            })
            .collect();
        let cao = J::Dict(self.cao.iter().map(|(r, h)| (r.to_string(), J::Float(*h))).collect());
        let rong = J::Dict(self.rong.iter().map(|(c, w)| (chu_cot(*c), J::Float(*w))).collect());
        let chon = self
            .chon
            .iter()
            .map(|c| {
                J::Dict(vec![
                    ("o".into(), c.o.as_str().into()),
                    ("cong_thuc".into(), c.cong_thuc.as_str().into()),
                    ("tieu_de".into(), c.tieu_de.as_str().into()),
                ])
            })
            .collect();
        let ghi_chu = self
            .ghi_chu
            .iter()
            .map(|(&(r, c), (chu, tg))| {
                J::Dict(vec![
                    ("o".into(), format!("{}{r}", chu_cot(c)).into()),
                    ("chu".into(), chu.as_str().into()),
                    ("tac_gia".into(), tg.as_str().into()),
                ])
            })
            .collect();
        let to_mau = self
            .to_mau
            .iter()
            .map(|t| {
                J::Dict(vec![
                    ("o".into(), t.o.as_str().into()),
                    ("kieu".into(), "cellIs".into()),
                    ("toan_tu".into(), "equal".into()),
                    ("cong_thuc".into(), J::List(vec![t.cong_thuc.as_str().into()])),
                    ("uu_tien".into(), J::Int(t.uu_tien)),
                    ("nen".into(), t.nen.as_str().into()),
                    ("nen_kieu".into(), "solid".into()),
                    ("chu".into(), t.chu.as_str().into()),
                ])
            })
            .collect();
        J::Dict(vec![
            ("ten".into(), self.ten.as_str().into()),
            ("an".into(), J::Bool(self.an)),
            ("o".into(), J::List(o)),
            ("gop".into(), J::List(gop)),
            ("cao".into(), cao),
            ("rong".into(), rong),
            ("chon".into(), J::List(chon)),
            ("ghi_chu".into(), J::List(ghi_chu)),
            ("to_mau".into(), J::List(to_mau)),
        ])
    }
}
