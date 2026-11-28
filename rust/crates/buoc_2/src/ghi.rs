//! `write_tracker` / `_ghi_tab`: sổ ghi ra dạng mô tả (giá trị ô như Python gán, định dạng, danh sách chọn, lọc, khóa khung) để nối vào
//! crate `xlsx`. Không ghi file: file tạm + đổi tên, dấu sổ (`SoDaDoi`) là việc của nơi gọi.

use std::collections::{BTreeMap, BTreeSet};

use loi::py;

use crate::cot::{
    ALL_COLUMNS, CHECK_COLUMN, CONFLICT_COLUMNS, CONFLICT_SHEET, DROPDOWNS, GUIDE, GUIDE_SHEET, KIEM_TRA_MAU, MANUAL_COLUMNS, OCR_SHEET,
    SHEET_OCR, SO_COLUMNS, TEXT_FORMAT_COLS, TRACKER_SHEET, chu_cot, cong_thuc_dong,
};
use crate::ghep::XungDot;
use crate::khung::Khung;
use crate::loi::{Kq, Loi, khong_chac};
use crate::o::O;

/// Kiểu của một ô khác kiểu mặc định của openpyxl.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct KieuO {
    /// `Font(bold=True)`
    pub dam: bool,
    /// `PatternFill('solid', fgColor=…)`, mã màu 6 chữ số như script viết
    pub nen: Option<&'static str>,
    /// `Alignment(horizontal='center', vertical='center', wrap_text=True)`
    pub giua: bool,
    /// viền mảnh bốn cạnh
    pub vien: bool,
    /// `number_format` khác 'General'
    pub dinh_dang: Option<&'static str>,
}

/// Vùng ô (`CellRange`): cột / dòng đầu, cột / dòng cuối, đánh số từ 1.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Vung {
    pub cot_dau: usize,
    pub dong_dau: usize,
    pub cot_cuoi: usize,
    pub dong_cuoi: usize,
}

impl Vung {
    pub fn o(cot: usize, dong: usize) -> Vung {
        Vung {
            cot_dau: cot,
            dong_dau: dong,
            cot_cuoi: cot,
            dong_cuoi: dong,
        }
    }

    fn chua(&self, v: &Vung) -> bool {
        self.cot_dau <= v.cot_dau && v.cot_cuoi <= self.cot_cuoi && self.dong_dau <= v.dong_dau && v.dong_cuoi <= self.dong_cuoi
    }

    /// `str(CellRange)`: "A2" hay "A2:A9".
    pub fn chu(&self) -> String {
        let a = format!("{}{}", chu_cot(self.cot_dau), self.dong_dau);
        if self.cot_dau == self.cot_cuoi && self.dong_dau == self.dong_cuoi {
            a
        } else {
            format!("{a}:{}{}", chu_cot(self.cot_cuoi), self.dong_cuoi)
        }
    }
}

/// Danh sách chọn (`DataValidation(type='list')`).
#[derive(Debug, Clone, PartialEq)]
pub struct Chon {
    /// `sqref`: các vùng, không trùng vùng đã chứa (MultiCellRange)
    pub vung: Vec<Vung>,
    /// `formula1`, ví dụ `"Chưa,Đã thu CCCD"` (cả dấu ngoặc kép)
    pub cong_thuc: String,
    pub cho_trong: bool,
    pub bao_loi: Option<String>,
    pub hien_loi: bool,
}

impl Chon {
    /// `dv.add(o)`: thêm vùng nếu chưa nằm trong vùng nào.
    pub fn them(&mut self, v: Vung) {
        if !self.vung.iter().any(|x| x.chua(&v)) {
            self.vung.push(v);
        }
    }

    /// `str(dv.sqref)`: các vùng xếp theo (cột đầu, dòng đầu, cột cuối, dòng cuối), cách nhau một khoảng trắng.
    pub fn sqref(&self) -> String {
        let mut v = self.vung.clone();
        v.sort_by_key(|x| (x.cot_dau, x.dong_dau, x.cot_cuoi, x.dong_cuoi));
        v.iter().map(Vung::chu).collect::<Vec<_>>().join(" ")
    }
}

/// Một sheet ghi ra.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct SheetRa {
    pub ten: String,
    /// Giá trị từ dòng 1; dòng có thể ngắn hơn số cột. Chữ bắt đầu "=" là Ô CHỮ (dữ liệu: ghi chú, tên chủ — `excel_io.dat_chu`), chỉ ô
    /// có trong `cong_thuc` mới là công thức.
    pub o: Vec<Vec<O>>,
    /// Ô (dòng, cột) chương trình cố ý đặt công thức (cột Kiểm tra): nơi ghi file gán như `cell.value` của openpyxl.
    pub cong_thuc: BTreeSet<(usize, usize)>,
    /// Kiểu ô khác mặc định theo (dòng, cột).
    pub kieu: BTreeMap<(usize, usize), KieuO>,
    /// Độ rộng cột: (chữ cột, độ rộng) theo thứ tự cột.
    pub rong_cot: Vec<(String, f64)>,
    /// Chiều cao dòng: (dòng, chiều cao).
    pub cao_dong: Vec<(usize, f64)>,
    pub co_dinh: Option<String>,
    pub loc: Option<String>,
    pub chon: Vec<Chon>,
}

impl SheetRa {
    /// `ws.max_row`
    pub fn so_dong(&self) -> usize {
        self.o.len()
    }

    pub fn kieu_mut(&mut self, dong: usize, cot: usize) -> &mut KieuO {
        self.kieu.entry((dong, cot)).or_default()
    }

    /// `ws.cell(dong, cot).value = <công thức>`: công thức cố ý của chương trình.
    pub fn dat_cong_thuc(&mut self, dong: usize, cot: usize, f: String) {
        self.dat(dong, cot, O::Chu(f));
        self.cong_thuc.insert((dong, cot));
    }

    /// `dat_chu(ws.cell(dong, cot), v)` (dòng / cột từ 1): ô dữ liệu.
    pub fn dat(&mut self, dong: usize, cot: usize, v: O) {
        if self.o.len() < dong {
            self.o.resize(dong, Vec::new());
        }
        if let Some(r) = self.o.get_mut(dong - 1) {
            if r.len() < cot {
                r.resize(cot, O::Trong);
            }
            if let Some(o) = r.get_mut(cot - 1) {
                *o = v;
            }
        }
    }

    pub fn doc(&self, dong: usize, cot: usize) -> &O {
        self.o
            .get(dong.wrapping_sub(1))
            .and_then(|r| r.get(cot.wrapping_sub(1)))
            .unwrap_or(&O::Trong)
    }
}

const NEN_NGUON: &str = "D6E4F0";
const NEN_TAY: &str = "FFF2CC";

/// `SO_RE.match(v.strip())` rồi `float(v) if '.' in v else int(v)`.
fn so_cua_chu(v: &str) -> Kq<Option<O>> {
    let t = py::cat(v);
    let than = t.strip_prefix('-').unwrap_or(t);
    let (nguyen, le) = match than.split_once('.') {
        Some((a, b)) => (a, Some(b)),
        None => (than, None),
    };
    let dung_nguyen = nguyen == "0"
        || nguyen.chars().next().is_some_and(|c| ('1'..='9').contains(&c)) && nguyen.chars().skip(1).all(py::la_d) && !nguyen.is_empty();
    let dung_le = le.is_none_or(|b| !b.is_empty() && b.chars().all(py::la_d));
    if !(dung_nguyen && dung_le) {
        return Ok(None);
    }
    if v.contains('.') {
        return py::float(v).map(O::Thuc).map(Some).ok_or(Loi::KhongChac("float()"));
    }
    match py::so_nguyen(nguyen) {
        Some(n) => Ok(Some(O::Nguyen(if t.starts_with('-') { -n } else { n }))),
        None => khong_chac("số nguyên quá 18 chữ số"),
    }
}

/// Giá trị một ô dữ liệu như `_ghi_tab` ghi: NaN → None, chữ số ở cột số → số.
fn gia_tri_ghi(cot: &str, v: &O) -> Kq<O> {
    Ok(match v {
        O::Thuc(x) if x.is_nan() => O::Trong,
        O::NaT => return khong_chac("NaT ghi vào ô"),
        O::Chu(s) if SO_COLUMNS.contains(&cot) => so_cua_chu(s)?.unwrap_or_else(|| v.clone()),
        _ => v.clone(),
    })
}

fn chu_cua(ten: &str) -> Option<String> {
    ALL_COLUMNS.iter().position(|c| *c == ten).map(|i| chu_cot(i + 1))
}

/// `_ghi_tab(ws, df)`: sheet thửa (tiêu đề ALL_COLUMNS, STT đánh lại từ 1, công thức Kiểm tra, danh sách chọn, màu tiêu đề, khóa khung, lọc).
pub fn ghi_tab(ten: &str, df: &Khung) -> Kq<SheetRa> {
    let mut ws = SheetRa {
        ten: ten.to_string(),
        ..SheetRa::default()
    };
    ws.o.push(ALL_COLUMNS.iter().map(|c| O::chu(*c)).collect());
    let cot: Vec<Option<&crate::khung::Cot>> = ALL_COLUMNS.iter().map(|c| df.cot(c)).collect();
    for i in 0..df.so_dong {
        let mut dong = Vec::with_capacity(ALL_COLUMNS.len());
        for (c, cc) in ALL_COLUMNS.iter().zip(&cot) {
            let v = if *c == "STT" {
                O::Nguyen(i64::try_from(i + 1).unwrap_or(i64::MAX))
            } else if *c == CHECK_COLUMN {
                O::Trong
            } else {
                gia_tri_ghi(c, cc.and_then(|x| x.gt.get(i)).unwrap_or(&O::Thuc(f64::NAN)))?
            };
            dong.push(v);
        }
        ws.o.push(dong);
    }
    let max_row = ws.so_dong();
    let cot_kt = ALL_COLUMNS.len();
    for r in 2..=max_row {
        let ct = cong_thuc_dong(KIEM_TRA_MAU, r, &chu_cua)?;
        ws.dat_cong_thuc(r, cot_kt, ct);
        for c in TEXT_FORMAT_COLS {
            if let Some(j) = ALL_COLUMNS.iter().position(|x| *x == c) {
                ws.kieu_mut(r, j + 1).dinh_dang = Some("@");
            }
        }
    }
    for (ten_cot, gt) in DROPDOWNS {
        let j = ALL_COLUMNS.iter().position(|x| *x == ten_cot).map_or(1, |j| j + 1);
        ws.chon.push(Chon {
            vung: vec![Vung {
                cot_dau: j,
                dong_dau: 2,
                cot_cuoi: j,
                dong_cuoi: max_row.max(2),
            }],
            cong_thuc: format!("\"{}\"", gt.join(",")),
            cho_trong: true,
            bao_loi: Some("Chọn giá trị trong danh sách".to_string()),
            hien_loi: true,
        });
    }
    for (j, c) in ALL_COLUMNS.iter().enumerate() {
        let k = ws.kieu_mut(1, j + 1);
        k.dam = true;
        k.giua = true;
        k.vien = true;
        k.nen = Some(if MANUAL_COLUMNS.contains(c) { NEN_TAY } else { NEN_NGUON });
    }
    let mut rong: Vec<(String, f64)> = (1..=ALL_COLUMNS.len()).map(|j| (chu_cot(j), 16.0)).collect();
    for (c, w) in [("Địa chỉ thửa đất chi tiết", 36.0), ("Thông tin chủ", 24.0), (CHECK_COLUMN, 44.0)] {
        if let Some(j) = ALL_COLUMNS.iter().position(|x| *x == c)
            && let Some(x) = rong.get_mut(j)
        {
            x.1 = w;
        }
    }
    ws.rong_cot = rong;
    ws.cao_dong = vec![(1, 42.0)];
    ws.co_dinh = Some("C2".to_string());
    ws.loc = Some(format!("A1:{}{}", chu_cot(ALL_COLUMNS.len()), max_row));
    Ok(ws)
}

/// `la_dong_ocr(df)`: dòng Sheet nguồn "Hồ sơ OCR".
pub fn la_dong_ocr(df: &Khung) -> Vec<bool> {
    match df.cot("Sheet nguồn") {
        Some(c) => c.gt.iter().map(|v| !v.la_na() && py::cat(&v.str_py()) == SHEET_OCR).collect(),
        None => vec![false; df.so_dong],
    }
}

/// `write_tracker(df, conflicts, path)` → các sheet của sổ theo thứ tự (THEO DÕI, [HỒ SƠ OCR], Xung đột nguồn, HƯỚNG DẪN).
pub fn write_tracker(df: &Khung, xung_dot: &[XungDot]) -> Kq<Vec<SheetRa>> {
    let ocr = la_dong_ocr(df);
    let khong: Vec<bool> = ocr.iter().map(|x| !x).collect();
    let mut ra = vec![ghi_tab(TRACKER_SHEET, &df.loc(&khong))?];
    if ocr.iter().any(|x| *x) {
        ra.push(ghi_tab(OCR_SHEET, &df.loc(&ocr))?);
    }
    let mut ws2 = SheetRa {
        ten: CONFLICT_SHEET.to_string(),
        ..SheetRa::default()
    };
    ws2.o.push(CONFLICT_COLUMNS.iter().map(|c| O::chu(*c)).collect());
    for x in xung_dot {
        ws2.o.push(x.o().to_vec());
    }
    for c in 1..=5 {
        ws2.kieu_mut(1, c).dam = true;
        ws2.rong_cot.push((chu_cot(c), 28.0));
    }
    ra.push(ws2);
    let mut ws3 = SheetRa {
        ten: GUIDE_SHEET.to_string(),
        ..SheetRa::default()
    };
    ws3.o = GUIDE.iter().map(|g| vec![O::chu(*g)]).collect();
    ws3.rong_cot.push(("A".to_string(), 120.0));
    ra.push(ws3);
    Ok(ra)
}
