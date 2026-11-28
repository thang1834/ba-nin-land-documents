//! Mô hình file báo cáo khi đang sửa: các sheet, ô (giá trị + kiểu), vùng gộp, cao dòng, rộng / ẩn cột, khóa khung, trang in — đúng
//! phần openpyxl mà `scripts/bao_cao_ngay.py` đọc và ghi.
//!
//! Mọi thay đổi đi qua [`So::ap`]: áp vào mô hình (để lượt đọc sau thấy, như Python đọc lại workbook vừa sửa) **và** ghi vào danh
//! sách [`Sua`] theo thứ tự — danh sách này là đầu ra cho crate `xlsx` ghi file. Mỗi `Sua` mang đúng nghĩa của lệnh openpyxl tương
//! ứng (ghi đè thành phần kiểu nào thì thay nguyên thành phần ấy; gộp ô làm như `ws.merge_cells`: ô trong vùng trừ ô đầu thành ô gộp
//! trống, viền mép lấy từ ô đầu; thêm sheet tự đổi tên trùng như `avoid_duplicate_name`).

use std::collections::BTreeMap;
use std::fmt;

use loi::ngay::Ngay;
use loi::{Kq, Loi, py};

/// Giá trị một ô như `cell.value` của openpyxl. Chuỗi bắt đầu "=" là công thức (openpyxl giữ nguyên chuỗi).
#[derive(Debug, Clone, PartialEq)]
pub enum GiaTri {
    Rong,
    Chu(String),
    Nguyen(i64),
    Thuc(f64),
    Dung(bool),
    /// datetime, giữ chuỗi `isoformat()` ("2026-11-20T00:00:00", có thể kèm ".ffffff")
    Gio(String),
    /// time / timedelta (ô định dạng giờ): `str()` và `bool()` của giá trị Python
    Khac {
        chu: String,
        dung: bool,
    },
}

impl GiaTri {
    /// datetime(y, m, d) — `_dat_ngay`
    pub fn ngay(n: Ngay) -> GiaTri {
        GiaTri::Gio(format!("{}T00:00:00", n.iso()))
    }

    pub fn la_rong(&self) -> bool {
        matches!(self, GiaTri::Rong)
    }

    /// `v in (None, '')`
    pub fn trong(&self) -> bool {
        match self {
            GiaTri::Rong => true,
            GiaTri::Chu(s) => s.is_empty(),
            _ => false,
        }
    }

    /// `bool(v)`
    pub fn dung(&self) -> bool {
        match self {
            GiaTri::Rong => false,
            GiaTri::Chu(s) => !s.is_empty(),
            GiaTri::Nguyen(n) => *n != 0,
            GiaTri::Thuc(f) => *f != 0.0,
            GiaTri::Dung(b) => *b,
            GiaTri::Gio(_) => true,
            GiaTri::Khac { dung, .. } => *dung,
        }
    }

    /// `str(v)`
    pub fn chu(&self) -> String {
        match self {
            GiaTri::Rong => "None".to_string(),
            GiaTri::Chu(s) => s.clone(),
            GiaTri::Nguyen(n) => n.to_string(),
            GiaTri::Thuc(f) => py::repr(*f),
            GiaTri::Dung(b) => if *b { "True" } else { "False" }.to_string(),
            GiaTri::Gio(s) => s.replacen('T', " ", 1),
            GiaTri::Khac { chu, .. } => chu.clone(),
        }
    }

    /// `str(v or '')`
    pub fn chu_hoac_rong(&self) -> String {
        if self.dung() { self.chu() } else { String::new() }
    }

    /// Ngày của một datetime
    pub fn ngay_cua_gio(&self) -> Option<Ngay> {
        let GiaTri::Gio(s) = self else { return None };
        let so = |a: usize, b: usize| s.get(a..b).and_then(|x| x.parse::<i64>().ok());
        Ngay::moi(so(0, 4)?, so(5, 7)?, so(8, 10)?)
    }
}

impl From<&str> for GiaTri {
    fn from(s: &str) -> GiaTri {
        GiaTri::Chu(s.to_string())
    }
}
impl From<String> for GiaTri {
    fn from(s: String) -> GiaTri {
        GiaTri::Chu(s)
    }
}
impl From<i64> for GiaTri {
    fn from(n: i64) -> GiaTri {
        GiaTri::Nguyen(n)
    }
}

/// Phông: tên, cỡ, đậm, màu RGB (None: không màu hoặc màu theme)
#[derive(Debug, Clone, PartialEq)]
pub struct Phong {
    pub ten: Option<String>,
    pub co: Option<f64>,
    pub dam: Option<bool>,
    pub mau: Option<String>,
}

/// Nền: loại mẫu ("solid"…), màu RGB chính
#[derive(Debug, Clone, PartialEq)]
pub struct Nen {
    pub loai: Option<String>,
    pub mau: Option<String>,
}

/// Canh lề: ngang, dọc, xuống dòng
#[derive(Debug, Clone, PartialEq)]
pub struct Canh {
    pub ngang: Option<String>,
    pub doc: Option<String>,
    pub xuong_dong: Option<bool>,
}

/// Kiểu viền bốn cạnh: trái, phải, trên, dưới
pub type Vien = [Option<String>; 4];
const TRAI: usize = 0;
const PHAI: usize = 1;
const TREN: usize = 2;
const DUOI: usize = 3;

/// Kiểu một ô (phần openpyxl mà báo cáo ngày đọc / ghi)
#[derive(Debug, Clone, PartialEq)]
pub struct Kieu {
    pub phong: Phong,
    pub nen: Nen,
    pub dinh_dang: String,
    pub canh: Canh,
    pub vien: Vien,
    /// khóa, ẩn
    pub bao_ve: [Option<bool>; 2],
}

impl Kieu {
    /// Kiểu mặc định của sổ mới openpyxl
    pub fn openpyxl() -> Kieu {
        Kieu {
            phong: Phong {
                ten: Some("Calibri".to_string()),
                co: Some(11.0),
                dam: Some(false),
                mau: None,
            },
            nen: Nen {
                loai: None,
                mau: Some("00000000".to_string()),
            },
            dinh_dang: "General".to_string(),
            canh: Canh {
                ngang: None,
                doc: None,
                xuong_dong: None,
            },
            vien: [None, None, None, None],
            bao_ve: [Some(true), Some(false)],
        }
    }
}

/// Màu như `Color(rgb)` của openpyxl: sáu chữ số thì thêm "00" đầu.
pub fn mau(rgb: &str) -> String {
    if rgb.chars().count() == 6 {
        format!("00{rgb}")
    } else {
        rgb.to_string()
    }
}

#[derive(Debug, Clone, PartialEq)]
pub struct O {
    pub gia_tri: GiaTri,
    pub kieu: Option<Kieu>,
    /// MergedCell của openpyxl: ô trong vùng gộp (trừ ô đầu) — giá trị luôn trống, không ghi được
    pub gop: bool,
}

/// Vùng ô (dòng, cột đầu — dòng, cột cuối), tính từ 1
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct Vung {
    pub dong1: u32,
    pub cot1: u32,
    pub dong2: u32,
    pub cot2: u32,
}

impl Vung {
    pub fn moi(dong1: u32, cot1: u32, dong2: u32, cot2: u32) -> Vung {
        Vung { dong1, cot1, dong2, cot2 }
    }

    /// "A3:A5" / "H4"
    pub fn doc(s: &str) -> Option<Vung> {
        let (a, b) = s.split_once(':').unwrap_or((s, s));
        let (d1, c1) = doc_o(a)?;
        let (d2, c2) = doc_o(b)?;
        Some(Vung::moi(d1.min(d2), c1.min(c2), d1.max(d2), c1.max(c2)))
    }

    /// `self <= khac` của CellRange: mọi ô của vùng này nằm trong `khac`
    fn nam_trong(&self, khac: &Vung) -> bool {
        khac.dong1 <= self.dong1 && self.dong2 <= khac.dong2 && khac.cot1 <= self.cot1 && self.cot2 <= khac.cot2
    }

    fn cac_o(&self) -> impl Iterator<Item = (u32, u32)> + '_ {
        (self.dong1..=self.dong2).flat_map(move |r| (self.cot1..=self.cot2).map(move |c| (r, c)))
    }

    /// Ô trên mép theo cạnh (trái, phải, trên, dưới)
    fn mep(&self, canh: usize) -> Vec<(u32, u32)> {
        match canh {
            TREN => (self.cot1..=self.cot2).map(|c| (self.dong1, c)).collect(),
            DUOI => (self.cot1..=self.cot2).map(|c| (self.dong2, c)).collect(),
            TRAI => (self.dong1..=self.dong2).map(|r| (r, self.cot1)).collect(),
            _ => (self.dong1..=self.dong2).map(|r| (r, self.cot2)).collect(),
        }
    }
}

/// `CellRange.coord`
impl fmt::Display for Vung {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        if (self.dong1, self.cot1) == (self.dong2, self.cot2) {
            write!(f, "{}", toa_do(self.dong1, self.cot1))
        } else {
            write!(f, "{}:{}", toa_do(self.dong1, self.cot1), toa_do(self.dong2, self.cot2))
        }
    }
}

/// `get_column_letter`
pub fn chu_cot(cot: u32) -> String {
    let mut c = cot;
    let mut ra = Vec::new();
    while c > 0 {
        let du = u8::try_from((c - 1) % 26).unwrap_or(0);
        ra.push(char::from(b'A' + du));
        c = (c - 1) / 26;
    }
    ra.iter().rev().collect()
}

/// `column_index_from_string`
pub fn so_cot(chu: &str) -> Option<u32> {
    if chu.is_empty() || chu.len() > 3 {
        return None;
    }
    chu.bytes()
        .try_fold(0u32, |n, b| b.is_ascii_uppercase().then(|| n * 26 + u32::from(b - b'A' + 1)))
}

pub fn toa_do(dong: u32, cot: u32) -> String {
    format!("{}{dong}", chu_cot(cot))
}

/// "C6" → (6, 3)
pub fn doc_o(s: &str) -> Option<(u32, u32)> {
    let s = s.replace('$', "");
    let i = s.find(|c: char| c.is_ascii_digit())?;
    let (chu, so) = s.split_at(i);
    Some((so.parse().ok().filter(|&d| d > 0)?, so_cot(chu)?))
}

/// Độ rộng / ẩn của một cột (`ws.column_dimensions[chữ]`)
#[derive(Debug, Clone, PartialEq)]
pub struct Cot {
    pub rong: Option<f64>,
    pub an: Option<bool>,
}

/// Trang in: hướng, vừa trang, số trang ngang, số trang dọc
#[derive(Debug, Clone, PartialEq, Default)]
pub struct TrangIn {
    pub huong: Option<String>,
    pub vua_trang: Option<bool>,
    pub rong: Option<i64>,
    pub cao: Option<i64>,
}

#[derive(Debug, Clone, PartialEq)]
pub struct Sheet {
    pub ten: String,
    pub o: BTreeMap<(u32, u32), O>,
    /// `ws.merged_cells` theo thứ tự thêm
    pub gop: Vec<Vung>,
    pub cao: BTreeMap<u32, f64>,
    /// theo số cột
    pub cot: BTreeMap<u32, Cot>,
    pub khung: Option<String>,
    pub trang_in: TrangIn,
}

static RONG: GiaTri = GiaTri::Rong;

impl Sheet {
    pub fn moi(ten: &str) -> Sheet {
        Sheet {
            ten: ten.to_string(),
            o: BTreeMap::new(),
            gop: Vec::new(),
            cao: BTreeMap::new(),
            cot: BTreeMap::new(),
            khung: None,
            trang_in: TrangIn::default(),
        }
    }

    /// `ws.cell(r, c).value`
    pub fn gt(&self, dong: u32, cot: u32) -> &GiaTri {
        self.o.get(&(dong, cot)).map_or(&RONG, |o| &o.gia_tri)
    }

    pub fn o(&self, dong: u32, cot: u32) -> Option<&O> {
        self.o.get(&(dong, cot))
    }

    /// `ws.max_row` (ô có giá trị / kiểu / ô gộp; sheet trống → 1)
    pub fn dong_cuoi(&self) -> u32 {
        self.o.keys().map(|k| k.0).max().unwrap_or(1)
    }

    /// `ws.max_column`
    pub fn cot_cuoi(&self) -> u32 {
        self.o.keys().map(|k| k.1).max().unwrap_or(1)
    }
}

/// Phần kiểu thay của một `Sua::Kieu`: thành phần có giá trị thay nguyên (`cell.font = …`, `cell.fill = …`, `cell.number_format =
/// …`, `cell.alignment = …`, `cell.border = …`), None giữ nguyên
#[derive(Debug, Clone, PartialEq, Default)]
pub struct DoiKieu {
    pub phong: Option<Phong>,
    pub nen: Option<Nen>,
    pub dinh_dang: Option<String>,
    pub canh: Option<Canh>,
    pub vien: Option<Vien>,
}

/// Một lệnh sửa file, theo thứ tự áp. Sheet gọi bằng tên hiện tại của nó.
#[derive(Debug, Clone, PartialEq)]
pub enum Sua {
    /// `wb.create_sheet(ten)` — thêm cuối; `ten` là tên sau khi đã tránh trùng
    ThemSheet { ten: String },
    /// `del wb[ten]`
    XoaSheet { ten: String },
    /// `ws.title = moi`
    DoiTenSheet { cu: String, moi: String },
    /// `cell.value = gia_tri`
    Dat {
        sheet: String,
        dong: u32,
        cot: u32,
        gia_tri: GiaTri,
    },
    /// `cell.value = gia_tri` rồi `excel_io.chu_thuan(cell)`: ô nhận chữ tự do (tên thôn, ô sheet phụ) — chữ "=…" ghi là ô chữ, không
    /// thành công thức (mô hình như `Dat`, chỉ khác khi ghi file)
    DatChu {
        sheet: String,
        dong: u32,
        cot: u32,
        gia_tri: GiaTri,
    },
    /// Thay nguyên các thành phần kiểu có giá trị (`cell.font = …`, `cell.fill = …`, `cell.number_format = …`, `cell.alignment = …`,
    /// `cell.border = …`); thành phần None giữ nguyên
    Kieu {
        sheet: String,
        dong: u32,
        cot: u32,
        doi: Box<DoiKieu>,
    },
    /// `ws.merge_cells(vung)`
    Gop { sheet: String, vung: Vung },
    /// `ws.row_dimensions[dong].height = cao`
    CaoDong { sheet: String, dong: u32, cao: f64 },
    /// `ws.column_dimensions[chữ cột].width = rong`
    RongCot { sheet: String, cot: u32, rong: f64 },
    /// `ws.column_dimensions[chữ cột].hidden = True`
    AnCot { sheet: String, cot: u32 },
    /// `ws.freeze_panes = o`
    KhoaKhung { sheet: String, o: String },
    /// In ngang, vừa một trang ngang (`_trang_in`: orientation landscape, fitToPage, fitToWidth 1, fitToHeight 0)
    TrangIn { sheet: String },
    /// `wb.active = vi_tri`
    SheetMo { vi_tri: usize },
    /// `wb.calculation.fullCalcOnLoad = True`
    TinhLaiKhiMo,
}

/// Workbook đang sửa
#[derive(Debug, Clone, PartialEq)]
pub struct So {
    pub sheet: Vec<Sheet>,
    /// `wb._active_sheet_index`
    pub mo: i64,
    /// `wb.calculation.fullCalcOnLoad`
    pub tinh_lai: Option<bool>,
    /// Kiểu của ô chưa có kiểu (font / nền / viền… số 0 của sổ): nền cho ô lần đầu được đặt kiểu
    pub mac_dinh: Kieu,
    sua: Vec<Sua>,
}

fn khong_co_sheet<T>() -> Kq<T> {
    Err(Loi::KhongChac("không có sheet (KeyError)"))
}

impl So {
    pub fn moi(sheet: Vec<Sheet>, mo: i64, tinh_lai: Option<bool>, mac_dinh: Kieu) -> So {
        So {
            sheet,
            mo,
            tinh_lai,
            mac_dinh,
            sua: Vec::new(),
        }
    }

    /// `openpyxl.Workbook()`: một sheet "Sheet"
    pub fn openpyxl() -> So {
        So::moi(vec![Sheet::moi("Sheet")], 0, Some(true), Kieu::openpyxl())
    }

    /// Các lệnh sửa đã áp, theo thứ tự
    pub fn cac_sua(&self) -> &[Sua] {
        &self.sua
    }

    /// Lấy danh sách sửa ra (mô hình giữ nguyên trạng thái đã sửa)
    pub fn lay_sua(&mut self) -> Vec<Sua> {
        std::mem::take(&mut self.sua)
    }

    /// `wb.sheetnames`
    pub fn ten_sheet(&self) -> Vec<String> {
        self.sheet.iter().map(|s| s.ten.clone()).collect()
    }

    pub fn co(&self, ten: &str) -> bool {
        self.sheet.iter().any(|s| s.ten == ten)
    }

    /// `wb[ten]`
    pub fn sh(&self, ten: &str) -> Kq<&Sheet> {
        self.sheet.iter().find(|s| s.ten == ten).map_or_else(khong_co_sheet, Ok)
    }

    fn sh_mut(&mut self, ten: &str) -> Kq<&mut Sheet> {
        self.sheet.iter_mut().find(|s| s.ten == ten).map_or_else(khong_co_sheet, Ok)
    }

    /// Áp một lệnh sửa vào mô hình rồi ghi vào danh sách; lệnh openpyxl sẽ ném lỗi thì không áp, trả lỗi.
    pub fn ap(&mut self, s: Sua) -> Kq<()> {
        self.ap_mo_hinh(&s)?;
        self.sua.push(s);
        Ok(())
    }

    fn ap_mo_hinh(&mut self, s: &Sua) -> Kq<()> {
        let md = self.mac_dinh.clone();
        match s {
            Sua::ThemSheet { ten } => self.sheet.push(Sheet::moi(ten)),
            Sua::XoaSheet { ten } => {
                let i = self.sheet.iter().position(|x| &x.ten == ten).map_or_else(khong_co_sheet, Ok)?;
                self.sheet.remove(i);
            }
            Sua::DoiTenSheet { cu, moi } => self.sh_mut(cu)?.ten = moi.clone(),
            Sua::Dat { sheet, dong, cot, gia_tri } | Sua::DatChu { sheet, dong, cot, gia_tri } => {
                let gia_tri = kiem_chu(gia_tri)?;
                let sh = self.sh_mut(sheet)?;
                let o = sh.o.entry((*dong, *cot)).or_insert(O {
                    gia_tri: GiaTri::Rong,
                    kieu: None,
                    gop: false,
                });
                if o.gop {
                    return Err(Loi::KhongChac("ghi giá trị vào ô bị gộp (AttributeError)"));
                }
                o.gia_tri = gia_tri;
            }
            Sua::Kieu { sheet, dong, cot, doi } => {
                let sh = self.sh_mut(sheet)?;
                let o = sh.o.entry((*dong, *cot)).or_insert(O {
                    gia_tri: GiaTri::Rong,
                    kieu: None,
                    gop: false,
                });
                let k = o.kieu.get_or_insert(md);
                if let Some(x) = &doi.phong {
                    k.phong = x.clone();
                }
                if let Some(x) = &doi.nen {
                    k.nen = x.clone();
                }
                if let Some(x) = &doi.dinh_dang {
                    k.dinh_dang = x.clone();
                }
                if let Some(x) = &doi.canh {
                    k.canh = x.clone();
                }
                if let Some(x) = &doi.vien {
                    k.vien = x.clone();
                }
            }
            Sua::Gop { sheet, vung } => gop(self.sh_mut(sheet)?, *vung, &md),
            Sua::CaoDong { sheet, dong, cao } => {
                self.sh_mut(sheet)?.cao.insert(*dong, *cao);
            }
            Sua::RongCot { sheet, cot, rong } => self.cot(sheet, *cot)?.rong = Some(*rong),
            Sua::AnCot { sheet, cot } => self.cot(sheet, *cot)?.an = Some(true),
            Sua::KhoaKhung { sheet, o } => self.sh_mut(sheet)?.khung = (o != "A1").then(|| o.clone()),
            Sua::TrangIn { sheet } => {
                self.sh_mut(sheet)?.trang_in = TrangIn {
                    huong: Some("landscape".to_string()),
                    vua_trang: Some(true),
                    rong: Some(1),
                    cao: Some(0),
                };
            }
            Sua::SheetMo { vi_tri } => self.mo = i64::try_from(*vi_tri).unwrap_or(0),
            Sua::TinhLaiKhiMo => self.tinh_lai = Some(true),
        }
        Ok(())
    }

    fn cot(&mut self, sheet: &str, cot: u32) -> Kq<&mut Cot> {
        Ok(self.sh_mut(sheet)?.cot.entry(cot).or_insert(Cot {
            rong: Some(13.0),
            an: Some(false),
        }))
    }

    // ---------------------------------------------------------------- lệnh tắt
    pub fn dat(&mut self, sheet: &str, dong: u32, cot: u32, gia_tri: impl Into<GiaTri>) -> Kq<()> {
        self.ap(Sua::Dat {
            sheet: sheet.to_string(),
            dong,
            cot,
            gia_tri: gia_tri.into(),
        })
    }

    /// `_o(…, chu=True)`: như `dat`, chữ "=…" ghi là ô chữ
    pub fn dat_chu(&mut self, sheet: &str, dong: u32, cot: u32, gia_tri: impl Into<GiaTri>) -> Kq<()> {
        self.ap(Sua::DatChu {
            sheet: sheet.to_string(),
            dong,
            cot,
            gia_tri: gia_tri.into(),
        })
    }

    pub fn xoa_gia_tri(&mut self, sheet: &str, dong: u32, cot: u32) -> Kq<()> {
        self.ap(Sua::Dat {
            sheet: sheet.to_string(),
            dong,
            cot,
            gia_tri: GiaTri::Rong,
        })
    }

    /// `_nen(cell, mau)`
    pub fn to_nen(&mut self, sheet: &str, dong: u32, cot: u32, rgb: &str) -> Kq<()> {
        let nen = Nen {
            loai: Some("solid".to_string()),
            mau: Some(mau(rgb)),
        };
        self.ap(Sua::Kieu {
            sheet: sheet.to_string(),
            dong,
            cot,
            doi: Box::new(DoiKieu {
                nen: Some(nen),
                ..DoiKieu::default()
            }),
        })
    }

    pub fn dinh_dang(&mut self, sheet: &str, dong: u32, cot: u32, dd: &str) -> Kq<()> {
        self.ap(Sua::Kieu {
            sheet: sheet.to_string(),
            dong,
            cot,
            doi: Box::new(DoiKieu {
                dinh_dang: Some(dd.to_string()),
                ..DoiKieu::default()
            }),
        })
    }

    pub fn gop(&mut self, sheet: &str, vung: Vung) -> Kq<()> {
        self.ap(Sua::Gop {
            sheet: sheet.to_string(),
            vung,
        })
    }

    pub fn cao_dong(&mut self, sheet: &str, dong: u32, cao: f64) -> Kq<()> {
        self.ap(Sua::CaoDong {
            sheet: sheet.to_string(),
            dong,
            cao,
        })
    }

    pub fn rong_cot(&mut self, sheet: &str, cot: u32, rong: f64) -> Kq<()> {
        self.ap(Sua::RongCot {
            sheet: sheet.to_string(),
            cot,
            rong,
        })
    }

    /// `wb.create_sheet(ten)` → tên thật của sheet mới (tên trống → "Sheet", tên trùng không phân biệt hoa thường → thêm số)
    pub fn them_sheet(&mut self, ten: &str) -> Kq<String> {
        let ten = self.ten_hop_le(if ten.is_empty() { "Sheet" } else { ten })?;
        self.ap(Sua::ThemSheet { ten: ten.clone() })?;
        Ok(ten)
    }

    pub fn xoa_sheet(&mut self, ten: &str) -> Kq<()> {
        self.ap(Sua::XoaSheet { ten: ten.to_string() })
    }

    /// `ws.title = moi`
    pub fn doi_ten(&mut self, cu: &str, moi: &str) -> Kq<String> {
        if moi.is_empty() {
            return Err(Loi::GiaTri("Title must have at least one character".to_string()));
        }
        let moi = if cu == moi { moi.to_string() } else { self.ten_hop_le(moi)? };
        self.ap(Sua::DoiTenSheet {
            cu: cu.to_string(),
            moi: moi.clone(),
        })?;
        Ok(moi)
    }

    /// Kiểm ký tự cấm (`INVALID_TITLE_REGEX`) rồi `avoid_duplicate_name(wb.sheetnames, ten)`
    fn ten_hop_le(&self, ten: &str) -> Kq<String> {
        if let Some(c) = ten.chars().find(|c| "\\*?:/[]".contains(*c)) {
            return Err(Loi::GiaTri(format!("Invalid character {c} found in sheet title")));
        }
        let thap = ten.to_lowercase();
        if !self.sheet.iter().any(|s| s.ten.to_lowercase() == thap) {
            return Ok(ten.to_string());
        }
        let ten_noi = self.ten_sheet().join(",");
        let mau = regex::Regex::new(&format!("(?i){}(\\d*),?", regex::escape(ten)))
            .map_err(|_| Loi::KhongChac("tên sheet không dựng được mẫu"))?;
        let mut cao = 0i64;
        for m in mau.captures_iter(&ten_noi) {
            let so = m.get(1).map_or("", |x| x.as_str());
            if py::isdigit(so) {
                cao = cao.max(py::so_nguyen(so).ok_or(Loi::KhongChac("số sau tên sheet quá dài"))?);
            }
        }
        Ok(format!("{ten}{}", cao + 1))
    }
}

/// `cell.check_string`: cắt 32.767 ký tự; ký tự điều khiển → IllegalCharacterError
fn kiem_chu(v: &GiaTri) -> Kq<GiaTri> {
    let GiaTri::Chu(s) = v else { return Ok(v.clone()) };
    let s: String = s.chars().take(32767).collect();
    if s.chars()
        .any(|c| matches!(c, '\0'..='\u{8}' | '\u{b}'..='\u{c}' | '\u{e}'..='\u{1f}'))
    {
        return Err(Loi::KhongChac("chữ có ký tự điều khiển (IllegalCharacterError)"));
    }
    Ok(GiaTri::Chu(s))
}

/// `ws.merge_cells(vung)` của openpyxl 3.1: ô đầu nhận viền phải / dưới của ô cuối (nếu ô cuối có), vùng con của vùng đã gộp thì
/// không thêm vào danh sách; mọi ô trừ ô đầu thành ô gộp trống mới; ô mép nhận viền cạnh đó của ô đầu; mọi ô nhận khóa / ẩn của ô đầu.
fn gop(sh: &mut Sheet, v: Vung, md: &Kieu) {
    let dau = (v.dong1, v.cot1);
    let cuoi_vien =
        sh.o.get(&(v.dong2, v.cot2))
            .map(|o| o.kieu.as_ref().map_or_else(|| md.vien.clone(), |k| k.vien.clone()));
    let o_dau = sh.o.entry(dau).or_insert(O {
        gia_tri: GiaTri::Rong,
        kieu: None,
        gop: false,
    });
    if let Some(vc) = cuoi_vien {
        for canh in [PHAI, DUOI] {
            let cu = o_dau.kieu.as_ref().map_or(&md.vien[canh], |k| &k.vien[canh]);
            if cu.is_none() && vc[canh].is_some() {
                o_dau.kieu.get_or_insert_with(|| md.clone()).vien[canh].clone_from(&vc[canh]);
            }
        }
    }
    if !sh.gop.iter().any(|g| v.nam_trong(g)) {
        sh.gop.push(v);
    }
    for k in v.cac_o().filter(|&k| k != dau) {
        sh.o.insert(
            k,
            O {
                gia_tri: GiaTri::Rong,
                kieu: None,
                gop: true,
            },
        );
    }
    let (vien_dau, bao_ve_dau) =
        sh.o.get(&dau)
            .and_then(|o| o.kieu.as_ref())
            .map_or_else(|| (md.vien.clone(), md.bao_ve), |k| (k.vien.clone(), k.bao_ve));
    for canh in [TREN, TRAI, PHAI, DUOI] {
        let Some(kieu_canh) = &vien_dau[canh] else { continue };
        for k in v.mep(canh).into_iter().filter(|&k| k != dau) {
            let o = sh.o.entry(k).or_insert(O {
                gia_tri: GiaTri::Rong,
                kieu: None,
                gop: true,
            });
            let cu = o.kieu.as_ref().map_or(&md.vien[canh], |x| &x.vien[canh]);
            if cu.is_none() {
                o.kieu.get_or_insert_with(|| md.clone()).vien[canh] = Some(kieu_canh.clone());
            }
        }
    }
    for k in v.cac_o().filter(|&k| k != dau) {
        let o = sh.o.entry(k).or_insert(O {
            gia_tri: GiaTri::Rong,
            kieu: None,
            gop: true,
        });
        let cu = o.kieu.as_ref().map_or(md.bao_ve, |x| x.bao_ve);
        if cu != bao_ve_dau {
            o.kieu.get_or_insert_with(|| md.clone()).bao_ve = bao_ve_dau;
        }
    }
}
