//! Phần pandas mà Bước 2 dùng: `pd.read_excel` (engine openpyxl, trình đọc Python) trên bảng ô đã đọc, `concat`, `dropna(how='all')`.
//!
//! Làm theo pandas 3.0 (bản ghim trong constraints.txt), đo bằng bộ sinh ca:
//!
//! - Ô: trống → "" rồi NaN; ô lỗi → NaN; số thực tròn → số nguyên (`_convert_cell`). Cắt ô "" cuối mỗi dòng, dòng rỗng cuối sheet, rồi
//!   kéo mọi dòng ra cùng độ rộng. Không bỏ dòng trống giữa sheet. Sheet ít dòng hơn dòng tiêu đề + 1 (nhưng không rỗng) → ValueError.
//! - Tiêu đề: ô "" → `Unnamed: i`; tên trùng (so bằng `==` của Python: `1 == True`) → `tên.1`, `tên.2`, bỏ qua tên đã có, cột không tên
//!   xét sau cùng.
//! - Kiểu cột khi không ép kiểu: chữ trong danh sách NA mặc định (`""`, "NA", "None", "nan"…) là NaN; cả cột là số (kể cả chữ dạng số
//!   theo `xstrtod`: khoảng trắng ASCII hai đầu, "1.", ".5", "1e3", "inf") → int64, có NaN hay số thực thì float64; toàn bool → bool, bool
//!   lẫn số nguyên → int64; gặp chữ không phải số / ngày giờ thì giữ nguyên (object), chữ "True" / "false" đổi sang bool nếu cả cột như
//!   vậy; cột chỉ có ngày giờ (và NaN) → datetime64, ô trống là NaT. Cột không có dòng nào là object. Cột giữ object thì qua
//!   `sanitize_objects`: giá trị bằng (`==`) một giá trị gặp trước bị thay bằng giá trị đó (0 sau False thành False).
//! - `dtype=str`: như trên rồi mọi giá trị khác NA → `str(v)`.
//! - `concat`: cột theo thứ tự gặp; cùng kiểu giữ kiểu; số nguyên + số thực (hay khung thiếu cột) → float64; có cột object → object, giữ
//!   nguyên giá trị; khung thiếu cột điền NaN (NaT ở cột ngày). Bool ghép với cột số (pandas đổi bool thành 1 / 0 hay giữ, tùy thứ tự):
//!   chưa làm (`KhongChac`).
//! - `nfc_khung`: `map` đoán lại kiểu kết quả ([`Khung::nfc`]).

use loi::py;

use crate::loi::{Kq, khong_chac};
use crate::o::O;

/// Chuỗi pandas đọc là NaN (`STR_NA_VALUES`).
const CHU_NA: [&str; 19] = [
    "", "#N/A", "#N/A N/A", "#NA", "-1.#IND", "-1.#QNAN", "-NaN", "-nan", "1.#IND", "1.#QNAN", "<NA>", "N/A", "NA", "NULL", "NaN", "None",
    "n/a", "nan", "null",
];

pub(crate) fn la_chu_na(s: &str) -> bool {
    CHU_NA.contains(&s)
}

/// Kiểu cột. `Doi` (object) gồm cả kiểu `str` của pandas 3: hai kiểu này xử lý như nhau ở mọi chỗ Bước 2 dùng.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kieu {
    Nguyen,
    Thuc,
    Bool,
    Ngay,
    Doi,
}

impl Kieu {
    /// `is_numeric_dtype` (bool cũng là số)
    pub fn la_so(self) -> bool {
        matches!(self, Kieu::Nguyen | Kieu::Thuc | Kieu::Bool)
    }
}

#[derive(Debug, Clone, PartialEq)]
pub struct Cot {
    pub ten: O,
    pub kieu: Kieu,
    pub gt: Vec<O>,
}

/// DataFrame tối giản: cột có tên, mọi cột cùng số dòng; nhãn dòng không giữ (Bước 2 không lộ nhãn ra ngoài).
#[derive(Debug, Clone, PartialEq, Default)]
pub struct Khung {
    pub cot: Vec<Cot>,
    pub so_dong: usize,
}

impl Khung {
    /// `pd.DataFrame([{cột: giá trị}…], columns=cot)` với giá trị chữ / None (dòng sổ của máy chủ — `theo_doi.dung_file`): cột có chữ
    /// thì None thành NaN (kiểu `str` của pandas 3), cột toàn None giữ None.
    pub fn tu_dong(cot: &[&str], dong: &[Vec<(String, O)>]) -> Khung {
        let cot = cot
            .iter()
            .map(|c| {
                let gt: Vec<O> = dong
                    .iter()
                    .map(|d| d.iter().rev().find(|x| x.0 == *c).map_or(O::Trong, |x| x.1.clone()))
                    .collect();
                let co_chu = gt.iter().any(|v| matches!(v, O::Chu(_)));
                let gt = gt
                    .into_iter()
                    .map(|v| if co_chu && matches!(v, O::Trong) { O::Thuc(f64::NAN) } else { v })
                    .collect();
                Cot {
                    ten: O::chu(*c),
                    kieu: Kieu::Doi,
                    gt,
                }
            })
            .collect();
        Khung { cot, so_dong: dong.len() }
    }

    pub fn vi_tri(&self, ten: &str) -> Option<usize> {
        self.cot.iter().position(|c| matches!(&c.ten, O::Chu(t) if t == ten))
    }

    pub fn co(&self, ten: &str) -> bool {
        self.vi_tri(ten).is_some()
    }

    pub fn cot(&self, ten: &str) -> Option<&Cot> {
        self.vi_tri(ten).and_then(|i| self.cot.get(i))
    }

    pub fn cot_mut(&mut self, ten: &str) -> Option<&mut Cot> {
        self.vi_tri(ten).and_then(|i| self.cot.get_mut(i))
    }

    /// Ô (dòng i, cột tên); không có cột → None.
    pub fn o(&self, i: usize, ten: &str) -> Option<&O> {
        self.cot(ten).and_then(|c| c.gt.get(i))
    }

    /// `df[ten] = <chuỗi>`: thay cột cũ tại chỗ hoặc thêm cuối.
    pub fn dat_chu(&mut self, ten: &str, gt: &str) {
        let cot = Cot {
            ten: O::chu(ten),
            kieu: Kieu::Doi,
            gt: vec![O::chu(gt); self.so_dong],
        };
        self.dat_cot(cot);
    }

    /// `df[ten] = None`
    pub fn dat_none(&mut self, ten: &str) {
        let cot = Cot {
            ten: O::chu(ten),
            kieu: Kieu::Doi,
            gt: vec![O::Trong; self.so_dong],
        };
        self.dat_cot(cot);
    }

    pub fn dat_cot(&mut self, cot: Cot) {
        let ten = match &cot.ten {
            O::Chu(t) => Some(t.clone()),
            _ => None,
        };
        match ten.and_then(|t| self.vi_tri(&t)) {
            Some(i) => {
                if let Some(c) = self.cot.get_mut(i) {
                    *c = cot;
                }
            }
            None => self.cot.push(cot),
        }
    }

    /// `df[[tên…]]` — mọi tên phải có (nơi gọi đã kiểm).
    pub fn chon(&self, ten: &[&str]) -> Khung {
        let cot = ten.iter().filter_map(|t| self.cot(t).cloned()).collect();
        Khung {
            cot,
            so_dong: self.so_dong,
        }
    }

    /// Giữ các dòng có `giu[i]`, theo thứ tự.
    pub fn loc(&self, giu: &[bool]) -> Khung {
        let cot = self
            .cot
            .iter()
            .map(|c| Cot {
                ten: c.ten.clone(),
                kieu: c.kieu,
                gt: c.gt.iter().zip(giu).filter(|x| *x.1).map(|x| x.0.clone()).collect(),
            })
            .collect();
        Khung {
            cot,
            so_dong: giu.iter().filter(|x| **x).count(),
        }
    }

    /// `df.dropna(how='all')`
    pub fn bo_dong_rong(&self) -> Khung {
        let giu: Vec<bool> = (0..self.so_dong)
            .map(|i| self.cot.iter().any(|c| c.gt.get(i).is_some_and(|v| !v.la_na())))
            .collect();
        self.loc(&giu)
    }

    /// `nfc_khung`: cột không phải số / ngày → `df[c].map(config.nfc_o).astype(df[c].dtype)`. `map` đoán lại kiểu kết quả rồi `astype`
    /// đổi về object nên giá trị có thể đổi kiểu: toàn số mà có số thực / NaN → mọi số thành số thực; toàn chữ (và NaN / None) → None thành
    /// NaN; toàn ngày giờ (và NaN / None / NaT) → ô trống thành NaT.
    pub fn nfc(&mut self) {
        for c in &mut self.cot {
            if !c.kieu.la_so() && c.kieu != Kieu::Ngay {
                let gt: Vec<O> = c.gt.iter().map(crate::o::nfc_o).collect();
                c.gt = doan_map(gt);
            }
        }
    }
}

/// Kết quả `Series.map(f).astype(object)` (pandas đoán kiểu kết quả của `map`).
fn doan_map(gt: Vec<O>) -> Vec<O> {
    let (mut chu, mut so, mut thuc, mut bool_, mut ngay, mut nat, mut none, mut nan, mut khac) = (0, 0, 0, 0, 0, 0, 0, 0, 0);
    for v in &gt {
        match v {
            O::Chu(_) => chu += 1,
            O::Nguyen(_) => so += 1,
            O::Thuc(x) if x.is_nan() => nan += 1,
            O::Thuc(_) => thuc += 1,
            O::Bool(_) => bool_ += 1,
            O::Ngay(_) => ngay += 1,
            O::NaT => nat += 1,
            O::Trong => none += 1,
            _ => khac += 1,
        }
    }
    let loai = [chu > 0, so + thuc > 0, bool_ > 0, ngay > 0].iter().filter(|x| **x).count();
    if khac > 0 || loai > 1 {
        return gt;
    }
    let rong = |v: O, thay: &O| if v.la_na() { thay.clone() } else { v };
    if nat > 0 || ngay > 0 {
        if chu + so + thuc + bool_ > 0 {
            return gt;
        }
        return gt.into_iter().map(|v| rong(v, &O::NaT)).collect();
    }
    if chu > 0 {
        return gt.into_iter().map(|v| rong(v, &O::Thuc(f64::NAN))).collect();
    }
    if so + thuc > 0 || (nan > 0 && bool_ == 0) {
        if thuc == 0 && nan == 0 && none == 0 {
            return gt;
        }
        #[allow(clippy::cast_precision_loss)]
        return gt
            .into_iter()
            .map(|v| match v {
                O::Nguyen(n) => O::Thuc(n as f64),
                O::Trong => O::Thuc(f64::NAN),
                v => v,
            })
            .collect();
    }
    gt
}

impl Khung {
    /// Khóa của khung không chắc làm trùng: cột ngày giờ có ô trống (`fillna('')` không thay NaT, khóa NaN còn lại trong sổ).
    pub(crate) fn khoa_ngay_trong(&self, ten: &str) -> bool {
        self.cot(ten)
            .is_some_and(|c| c.kieu == Kieu::Ngay && c.gt.iter().any(|v| matches!(v, O::NaT)))
    }
}

/// `pd.concat(khung, ignore_index=True)`
pub fn noi(cac: &[Khung]) -> Kq<Khung> {
    let mut ten: Vec<O> = Vec::new();
    for k in cac {
        for c in &k.cot {
            if !ten.iter().any(|t| bang_py(t, &c.ten)) {
                ten.push(c.ten.clone());
            }
        }
    }
    let so_dong = cac.iter().map(|k| k.so_dong).sum();
    let mut ra = Vec::with_capacity(ten.len());
    for t in ten {
        let phan: Vec<Option<&Cot>> = cac.iter().map(|k| k.cot.iter().find(|c| bang_py(&c.ten, &t))).collect();
        let thieu = phan.iter().any(Option::is_none);
        let kieu_co: Vec<Kieu> = phan.iter().flatten().map(|c| c.kieu).collect();
        let kieu = kieu_chung(&kieu_co, thieu)?;
        let mut gt = Vec::with_capacity(so_dong);
        for (k, p) in cac.iter().zip(&phan) {
            match p {
                Some(c) => gt.extend(c.gt.iter().map(|v| doi_kieu(v, kieu))),
                None => gt.extend(std::iter::repeat_n(
                    if kieu == Kieu::Ngay { O::NaT } else { O::Thuc(f64::NAN) },
                    k.so_dong,
                )),
            }
        }
        ra.push(Cot { ten: t, kieu, gt });
    }
    Ok(Khung { cot: ra, so_dong })
}

fn kieu_chung(kieu: &[Kieu], thieu: bool) -> Kq<Kieu> {
    let dau = kieu.first().copied().unwrap_or(Kieu::Thuc);
    let cung = kieu.iter().all(|k| *k == dau);
    if kieu.contains(&Kieu::Doi) {
        return Ok(Kieu::Doi);
    }
    if kieu.contains(&Kieu::Bool) && (!cung || thieu) {
        if !cung && !kieu.iter().any(|k| matches!(k, Kieu::Nguyen | Kieu::Thuc)) {
            return Ok(Kieu::Doi);
        }
        if cung && thieu {
            return Ok(Kieu::Doi);
        }
        return khong_chac("cột bool ghép với cột số");
    }
    if cung {
        return Ok(if thieu && dau == Kieu::Nguyen { Kieu::Thuc } else { dau });
    }
    if kieu.iter().all(|k| matches!(k, Kieu::Nguyen | Kieu::Thuc)) {
        return Ok(Kieu::Thuc);
    }
    Ok(Kieu::Doi)
}

fn doi_kieu(v: &O, kieu: Kieu) -> O {
    match (kieu, v) {
        #[allow(clippy::cast_precision_loss)] // như numpy đổi int64 → float64
        (Kieu::Thuc, O::Nguyen(n)) => O::Thuc(*n as f64),
        _ => v.clone(),
    }
}

/// `a == b` của Python cho tên cột.
fn bang_py(a: &O, b: &O) -> bool {
    match (so_py(a), so_py(b)) {
        (Some(x), Some(y)) => x == y,
        (None, None) => match (a, b) {
            (O::Chu(x), O::Chu(y)) | (O::Ngay(x), O::Ngay(y)) | (O::Gio(x), O::Gio(y)) => x == y,
            _ => false,
        },
        _ => false,
    }
}

#[allow(clippy::cast_precision_loss)]
fn so_py(v: &O) -> Option<f64> {
    match v {
        O::Nguyen(n) => Some(*n as f64),
        O::Thuc(x) => Some(*x),
        O::Bool(b) => Some(if *b { 1.0 } else { 0.0 }),
        _ => None,
    }
}

/// `_convert_cell` của pandas (engine openpyxl).
fn o_pandas(v: &O) -> Kq<O> {
    Ok(match v {
        O::Trong => O::chu(""),
        O::Loi(_) => O::Thuc(f64::NAN),
        O::Thuc(x) => {
            if !x.is_finite() {
                return khong_chac("ô số NaN / vô cực");
            }
            if x.fract() == 0.0 {
                if x.abs() >= 9.2e18 {
                    return khong_chac("số nguyên quá 64 bit");
                }
                #[allow(clippy::cast_possible_truncation)] // đã kiểm tròn và trong khoảng
                O::Nguyen(*x as i64)
            } else {
                O::Thuc(*x)
            }
        }
        O::NaT => return khong_chac("NaT trong bảng ô"),
        _ => v.clone(),
    })
}

/// `pd.read_excel(…, header=dong_tieu_de[, dtype=str])` trên các dòng ô của một sheet (như `iter_rows(values_only=True)` của sổ
/// read_only, ô lỗi là [`O::Loi`]). `None` khi pandas ném ValueError vì thiếu dòng tiêu đề.
pub fn doc_excel(dong: &[Vec<O>], dong_tieu_de: usize, ep_chu: bool) -> Kq<Option<Khung>> {
    let mut du_lieu: Vec<Vec<O>> = Vec::with_capacity(dong.len());
    let mut cuoi = 0;
    for d in dong {
        let mut r = d.iter().map(o_pandas).collect::<Kq<Vec<_>>>()?;
        while matches!(r.last(), Some(O::Chu(s)) if s.is_empty()) {
            r.pop();
        }
        if !r.is_empty() {
            cuoi = du_lieu.len() + 1;
        }
        du_lieu.push(r);
    }
    du_lieu.truncate(cuoi);
    if du_lieu.is_empty() {
        return Ok(Some(Khung::default()));
    }
    if du_lieu.len() <= dong_tieu_de {
        return Ok(None);
    }
    let rong = du_lieu.iter().map(Vec::len).max().unwrap_or(0);
    for r in &mut du_lieu {
        r.resize(rong, O::chu(""));
    }
    let tieu_de = du_lieu.get(dong_tieu_de).cloned().unwrap_or_default();
    let ten = ten_cot(tieu_de)?;
    let than = du_lieu.get(dong_tieu_de + 1..).unwrap_or_default();
    let mut cot = Vec::with_capacity(rong);
    for (j, t) in ten.into_iter().enumerate() {
        let gt: Vec<O> = than.iter().map(|r| r.get(j).cloned().unwrap_or_else(|| O::chu(""))).collect();
        let (kieu, gt) = if ep_chu { ep_str(gt) } else { suy_kieu(gt)? };
        cot.push(Cot { ten: t, kieu, gt });
    }
    Ok(Some(Khung { cot, so_dong: than.len() }))
}

/// Tên cột từ dòng tiêu đề (trình đọc Python của pandas: `Unnamed: i`, khử trùng).
fn ten_cot(tieu_de: Vec<O>) -> Kq<Vec<O>> {
    let mut ten = Vec::with_capacity(tieu_de.len());
    let mut khong_ten = Vec::new();
    for (i, v) in tieu_de.into_iter().enumerate() {
        match v {
            O::Chu(s) if s.is_empty() => {
                khong_ten.push(i);
                ten.push(O::Chu(format!("Unnamed: {i}")));
            }
            O::Thuc(x) if x.is_nan() => return khong_chac("tiêu đề là ô lỗi"),
            v => ten.push(v),
        }
    }
    let thu_tu: Vec<usize> = (0..ten.len())
        .filter(|i| !khong_ten.contains(i))
        .chain(khong_ten.iter().copied())
        .collect();
    let mut dem: Vec<(O, usize)> = Vec::new();
    let lay = |dem: &Vec<(O, usize)>, k: &O| dem.iter().find(|x| bang_py(&x.0, k)).map_or(0, |x| x.1);
    let dat = |dem: &mut Vec<(O, usize)>, k: &O, n: usize| match dem.iter_mut().find(|x| bang_py(&x.0, k)) {
        Some(x) => x.1 = n,
        None => dem.push((k.clone(), n)),
    };
    for i in thu_tu {
        let Some(cu) = ten.get(i).cloned() else { continue };
        let mut col = cu.clone();
        let mut n = lay(&dem, &col);
        while n > 0 {
            dat(&mut dem, &cu, n + 1);
            col = O::Chu(format!("{}.{n}", cu.str_py()));
            if ten.iter().any(|t| bang_py(t, &col)) {
                n += 1;
            } else {
                n = lay(&dem, &col);
            }
        }
        dat(&mut dem, &col, n + 1);
        if let Some(t) = ten.get_mut(i) {
            *t = col;
        }
    }
    Ok(ten)
}

/// `parsers.sanitize_objects`: chữ NA → NaN; giá trị bằng (`==`, cùng băm) một giá trị gặp trước được thay bằng giá trị đó (0 sau False
/// thành False, 1.0 sau 1 thành 1).
///
/// Chữ / ngày / giờ chỉ bằng chính nó (`bang_py`) nên thay bằng giá trị gặp trước cũng là chính nó: không cần tìm. Số / bool tìm theo
/// giá trị số (băm bit của số thực, -0.0 như 0.0) — trước đây tìm tuần tự, cột 30.000 ô khác nhau tốn bình phương.
fn lam_sach(gt: Vec<O>) -> Vec<O> {
    let mut da: std::collections::HashMap<u64, O> = std::collections::HashMap::new();
    gt.into_iter()
        .map(|v| {
            if matches!(&v, O::Chu(s) if la_chu_na(s)) {
                return O::Thuc(f64::NAN);
            }
            if v.la_rong() {
                return v;
            }
            let Some(x) = so_py(&v) else { return v };
            let khoa = if x == 0.0 { 0 } else { x.to_bits() };
            da.entry(khoa).or_insert(v).clone()
        })
        .collect()
}

fn ep_str(gt: Vec<O>) -> (Kieu, Vec<O>) {
    let gt = lam_sach(gt)
        .into_iter()
        .map(|v| match &v {
            O::Thuc(x) if x.is_nan() => v,
            O::Chu(_) => v,
            _ => O::Chu(v.str_py()),
        })
        .collect();
    (Kieu::Doi, gt)
}

/// Một giá trị qua `maybe_convert_numeric`.
enum So {
    Na,
    Nguyen(i64),
    Thuc(f64),
    Bool(bool),
}

/// Chữ qua `floatify` (precise_xstrtod) của pandas: `Ok(None)` = không phải số; `Err` = số mà bản Rust không chắc đọc trùng từng bit.
fn chu_so(s: &str) -> Kq<Option<So>> {
    let t = s.trim_matches(|c: char| matches!(c, ' ' | '\t' | '\n' | '\u{b}' | '\u{c}' | '\r'));
    let than = t.strip_prefix(['+', '-']).unwrap_or(t);
    let am = t.starts_with('-');
    if than.eq_ignore_ascii_case("inf") || than.eq_ignore_ascii_case("infinity") {
        return Ok(Some(So::Thuc(if am { f64::NEG_INFINITY } else { f64::INFINITY })));
    }
    let b = than.as_bytes();
    let mut i = 0;
    let so_nguyen = b.iter().take_while(|c| c.is_ascii_digit()).count();
    i += so_nguyen;
    let mut so_le = 0;
    let co_cham = b.get(i) == Some(&b'.');
    if co_cham {
        i += 1;
        so_le = b.get(i..).unwrap_or_default().iter().take_while(|c| c.is_ascii_digit()).count();
        i += so_le;
    }
    if so_nguyen + so_le == 0 {
        return Ok(None);
    }
    let mut mu: i64 = 0;
    let mut co_mu = false;
    if matches!(b.get(i), Some(b'e' | b'E')) {
        let mut j = i + 1;
        let am_mu = b.get(j) == Some(&b'-');
        if matches!(b.get(j), Some(b'+' | b'-')) {
            j += 1;
        }
        let n = b.get(j..).unwrap_or_default().iter().take_while(|c| c.is_ascii_digit()).count();
        if n > 0 {
            if n > 3 {
                return khong_chac("số mũ quá dài");
            }
            let chu = than.get(j..j + n).unwrap_or("0");
            mu = chu.parse().unwrap_or(0);
            if am_mu {
                mu = -mu;
            }
            co_mu = true;
            i = j + n;
        }
    }
    if i != b.len() {
        return Ok(None);
    }
    if !co_cham && !co_mu {
        // số nguyên: int(val) của Python
        let chu = than.trim_start_matches('0');
        if chu.len() > 18 {
            return khong_chac("số nguyên quá 64 bit");
        }
        let n: i64 = if chu.is_empty() {
            0
        } else {
            chu.parse().map_err(|_| crate::loi::Loi::KhongChac("số nguyên"))?
        };
        return Ok(Some(So::Nguyen(if am { -n } else { n })));
    }
    if so_nguyen + so_le > 15 || mu.abs() > 300 {
        return khong_chac("số thực nhiều chữ số");
    }
    // số thực: chắc trùng khi ≤ 15 chữ số có nghĩa và lũy thừa 10 tổng trong ±22 (một phép nhân / chia đúng)
    let chu_so: String = than
        .bytes()
        .take(so_nguyen + usize::from(co_cham) + so_le)
        .filter(u8::is_ascii_digit)
        .map(char::from)
        .collect();
    let co_nghia = chu_so.trim_start_matches('0');
    let co_nghia_gon = co_nghia.trim_end_matches('0');
    let le = i64::try_from(so_le).unwrap_or(i64::MAX);
    let mu_cuoi = mu - le + i64::try_from(co_nghia.len() - co_nghia_gon.len()).unwrap_or(0);
    if co_nghia_gon.is_empty() {
        return Ok(Some(So::Thuc(if am { -0.0 } else { 0.0 })));
    }
    if co_nghia_gon.len() > 15 || !(-22..=22).contains(&mu_cuoi) {
        return khong_chac("số thực nhiều chữ số");
    }
    let x: f64 = format!("{co_nghia_gon}e{mu_cuoi}")
        .parse()
        .map_err(|_| crate::loi::Loi::KhongChac("số thực"))?;
    Ok(Some(So::Thuc(if am { -x } else { x })))
}

/// `_infer_types` của trình đọc Python (pandas 3, không ép kiểu).
fn suy_kieu(gt: Vec<O>) -> Kq<(Kieu, Vec<O>)> {
    if gt.is_empty() {
        return Ok((Kieu::Doi, gt));
    }
    let mut so = Vec::with_capacity(gt.len());
    let (mut thay_na, mut thay_thuc, mut thay_nguyen, mut thay_bool) = (false, false, false, false);
    let mut doi = false;
    let mut chua_chac = None;
    for v in &gt {
        let x = match v {
            O::Chu(s) if la_chu_na(s) => So::Na,
            O::Thuc(x) if x.is_nan() => So::Na,
            O::Thuc(x) => So::Thuc(*x),
            O::Nguyen(n) => So::Nguyen(*n),
            O::Bool(b) => So::Bool(*b),
            O::Chu(s) => match chu_so(s) {
                Ok(Some(x)) => x,
                Ok(None) => {
                    doi = true;
                    break;
                }
                Err(e) => {
                    chua_chac = Some(e);
                    So::Na
                }
            },
            _ => {
                doi = true;
                break;
            }
        };
        match x {
            So::Na => thay_na = true,
            So::Thuc(_) => thay_thuc = true,
            So::Nguyen(_) => thay_nguyen = true,
            So::Bool(_) => thay_bool = true,
        }
        so.push(x);
    }
    if !doi {
        if let Some(e) = chua_chac {
            return Err(e);
        }
        #[allow(clippy::cast_precision_loss)]
        let ra = if thay_na || thay_thuc {
            let v = so.iter().map(|x| match x {
                So::Na => f64::NAN,
                So::Thuc(f) => *f,
                So::Nguyen(n) => *n as f64,
                So::Bool(b) => f64::from(u8::from(*b)),
            });
            (Kieu::Thuc, v.map(O::Thuc).collect())
        } else if thay_nguyen {
            let v = so.iter().map(|x| match x {
                So::Nguyen(n) => O::Nguyen(*n),
                So::Bool(b) => O::Nguyen(i64::from(*b)),
                _ => O::Nguyen(0),
            });
            (Kieu::Nguyen, v.collect())
        } else {
            debug_assert!(thay_bool);
            (Kieu::Bool, so.iter().map(|x| O::Bool(matches!(x, So::Bool(true)))).collect())
        };
        return Ok(ra);
    }
    // object: làm sạch (chữ NA → NaN, giá trị bằng nhau), rồi thử đổi bool, rồi cột toàn ngày giờ → datetime64
    let gt = lam_sach(gt);
    if !matches!(gt.first(), Some(O::Nguyen(_) | O::Bool(_))) {
        let mut bool_ = Vec::with_capacity(gt.len());
        let mut co_na = false;
        let mut duoc = true;
        for v in &gt {
            match v {
                O::Bool(b) => bool_.push(Some(*b)),
                O::Chu(s) if matches!(s.as_str(), "True" | "TRUE" | "true") => bool_.push(Some(true)),
                O::Chu(s) if matches!(s.as_str(), "False" | "FALSE" | "false") => bool_.push(Some(false)),
                v if v.la_rong() => {
                    co_na = true;
                    bool_.push(None);
                }
                _ => {
                    duoc = false;
                    break;
                }
            }
        }
        if duoc {
            let v = bool_.into_iter().map(|b| b.map_or(O::Thuc(f64::NAN), O::Bool)).collect();
            return Ok((if co_na { Kieu::Doi } else { Kieu::Bool }, v));
        }
    }
    if gt.iter().any(|v| matches!(v, O::Ngay(_))) && gt.iter().all(|v| matches!(v, O::Ngay(_)) || v.la_rong()) {
        let v = gt.into_iter().map(|v| if v.la_rong() { O::NaT } else { v }).collect();
        return Ok((Kieu::Ngay, v));
    }
    Ok((Kieu::Doi, gt))
}

/// `Series.astype(str)` của cột datetime64 không có NaT: định dạng chung cả cột — mọi ô nửa đêm → "YYYY-MM-DD"; còn lại
/// "YYYY-MM-DD HH:MM:SS" kèm phần lẻ giây theo độ phân giải cần cho cả cột (3 chữ số nếu chỉ có mili giây, 6 nếu có micro giây).
pub fn chu_cot_ngay(gt: &[O]) -> Kq<Vec<String>> {
    let mut phan = Vec::with_capacity(gt.len());
    for v in gt {
        let O::Ngay(s) = v else {
            return khong_chac("cột ngày có ô khác ngày");
        };
        let (ngay, gio) = s.split_once('T').unwrap_or((s.as_str(), "00:00:00"));
        let (gio, le) = gio.split_once('.').unwrap_or((gio, ""));
        if ngay.len() != 10 || gio.len() != 8 || !(le.is_empty() || le.len() == 6) || ngay.starts_with('0') {
            return khong_chac("ngày giờ ngoài dạng YYYY-MM-DDTHH:MM:SS[.ffffff], năm trước 1000");
        }
        phan.push((ngay, gio, le));
    }
    if phan.iter().all(|(_, g, l)| *g == "00:00:00" && l.trim_matches('0').is_empty()) {
        return Ok(phan.iter().map(|(n, _, _)| (*n).to_string()).collect());
    }
    let so_le = if phan.iter().any(|(_, _, l)| l.get(3..).is_some_and(|x| x != "000")) {
        6
    } else if phan.iter().any(|(_, _, l)| l.get(..3).is_some_and(|x| x != "000")) {
        3
    } else {
        0
    };
    Ok(phan
        .iter()
        .map(|(n, g, l)| {
            if so_le == 0 {
                format!("{n} {g}")
            } else {
                let l = format!("{l:0<6}");
                format!("{n} {g}.{}", l.get(..so_le).unwrap_or_default())
            }
        })
        .collect())
}

/// `Series.fillna('').astype(str).str.strip()` (cột khóa).
pub fn chu_khoa(v: &O) -> String {
    if v.la_na() {
        String::new()
    } else {
        py::cat(&v.str_py()).to_string()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn c(s: &str) -> O {
        O::chu(s)
    }

    #[test]
    fn so_chu() {
        let thu = |s: &str| match chu_so(s) {
            Ok(Some(So::Nguyen(n))) => format!("i{n}"),
            Ok(Some(So::Thuc(x))) => format!("f{x}"),
            Ok(Some(_)) => "?".into(),
            Ok(None) => "-".into(),
            Err(_) => "k".into(),
        };
        assert_eq!(thu(" 12 "), "i12");
        assert_eq!(thu("047"), "i47");
        assert_eq!(thu("1."), "f1");
        assert_eq!(thu(".5"), "f0.5");
        assert_eq!(thu("1e3"), "f1000");
        assert_eq!(thu("1e"), "-");
        assert_eq!(thu("."), "-");
        assert_eq!(thu("-inf"), "f-inf");
        assert_eq!(thu("nan"), "-");
        assert_eq!(thu("1_000"), "-");
        assert_eq!(thu("0.30000000000000004"), "k");
    }

    #[test]
    fn tieu_de_trung() {
        let t = ten_cot(vec![c("a"), c("a"), c(""), O::Nguyen(5), c("a.1"), O::Bool(true), O::Nguyen(1)]).unwrap();
        let s: Vec<String> = t.iter().map(O::str_py).collect();
        assert_eq!(s, ["a", "a.2", "Unnamed: 2", "5", "a.1", "True", "1.1"]);
    }
}
