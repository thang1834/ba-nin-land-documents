//! Bảng kiểu pandas 3.0 (chỉ phần Bước 1 dùng): kiểu cột suy từ giá trị, gộp hai bảng, cách lấy giá trị theo từng đường của pandas.
//!
//! Giá trị trong cột lưu ở dạng `.values` (vô hướng Python): int64 → `Nguyen`, float64 → `Thuc` / `Nan`, bool → `Dung`,
//! str → `Chu` / `Nan`, datetime64 → `Ts` / `NaT`, object → nguyên giá trị. Luật đo trên pandas 3.0.6 + numpy 2.5.1 (constraints.txt).

use crate::gia::P;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kieu {
    I64,
    F64,
    Bool,
    /// StringDtype(na_value=nan) — mặc định cho cột chuỗi từ pandas 3
    Str,
    Obj,
    Dt,
}

#[derive(Debug, Clone)]
pub struct Cot {
    pub kieu: Kieu,
    pub gt: Vec<P>,
}

#[derive(Debug, Clone, Default)]
pub struct Bang {
    pub ten: Vec<String>,
    pub cot: Vec<Cot>,
    pub n: usize,
}

fn la_ngay(p: &P) -> bool {
    matches!(p, P::Ts(_) | P::Dt(_))
}

/// Kiểu và giá trị cột khi dựng DataFrame từ danh sách dict / Series.map / apply (lib.maybe_convert_objects):
/// - toàn None → object; None / nan / số → float64 (int thành float), chỉ int → int64
/// - chỉ bool → bool; bool lẫn gì khác (kể cả None) → object
/// - chuỗi lẫn None / nan → str (None thành nan); chuỗi lẫn số / bool / ngày → object
/// - ngày (datetime / Timestamp) lẫn None / nan / NaT → datetime64 (thiếu thành NaT); NaT lẫn thứ khác → object
/// - time → object. Cột rỗng → object.
pub fn suy(gt: Vec<P>) -> Cot {
    let gt: Vec<P> = gt.iter().map(P::py).collect();
    let co = |f: fn(&P) -> bool| gt.iter().any(f);
    let (none, nan, nat) = (co(|p| *p == P::None), co(|p| *p == P::Nan), co(|p| *p == P::NaT));
    let (chu, nguyen, thuc) = (
        co(|p| matches!(p, P::Chu(_))),
        co(|p| matches!(p, P::Nguyen(_))),
        co(|p| matches!(p, P::Thuc(_))),
    );
    let (dung, ngay, gio) = (co(|p| matches!(p, P::Dung(_))), co(la_ngay), co(|p| matches!(p, P::Gio(_))));
    if gt.is_empty() {
        return Cot { kieu: Kieu::Obj, gt };
    }
    let kieu = if (nat || ngay) && !(chu || nguyen || thuc || dung || gio) {
        Kieu::Dt
    } else if nat || ngay || gio {
        Kieu::Obj
    } else if chu {
        if nguyen || thuc || dung { Kieu::Obj } else { Kieu::Str }
    } else if dung {
        if none || nan || nguyen || thuc { Kieu::Obj } else { Kieu::Bool }
    } else if nguyen || thuc || nan {
        if thuc || nan || none { Kieu::F64 } else { Kieu::I64 }
    } else {
        Kieu::Obj
    };
    let gt = gt.into_iter().map(|p| ep(p, kieu)).collect();
    Cot { kieu, gt }
}

/// Giá trị Python đổi sang kiểu cột (giá trị đã hợp kiểu, chỉ đổi dạng).
fn ep(p: P, kieu: Kieu) -> P {
    match (kieu, p) {
        (Kieu::F64, P::Nguyen(n)) => P::Thuc(n as f64),
        (Kieu::F64, P::Dung(b)) => P::Thuc(f64::from(u8::from(b))),
        (Kieu::F64 | Kieu::Str, P::None) => P::Nan,
        (Kieu::I64, P::Dung(b)) => P::Nguyen(i64::from(b)),
        (Kieu::Dt, P::None | P::Nan) => P::NaT,
        (Kieu::Dt, P::Dt(d)) => P::Ts(d),
        (_, p) => p,
    }
}

/// Kiểu cột sau `pd.concat` (None = cột không có ở bảng đó). Bảng rỗng vẫn tính kiểu như bảng có dòng (pandas 3.0).
fn kieu_noi(a: Option<Kieu>, b: Option<Kieu>) -> Kieu {
    use Kieu::*;
    match (a, b) {
        (Some(x), Some(y)) if x == y => x,
        (Some(I64), Some(Bool)) | (Some(Bool), Some(I64)) => I64,
        (Some(F64), Some(Bool)) => F64,
        (Some(I64), Some(F64)) | (Some(F64), Some(I64)) => F64,
        (Some(x), None) | (None, Some(x)) => match x {
            I64 | F64 => F64,
            Bool => Obj,
            k => k,
        },
        _ => Obj,
    }
}

impl Cot {
    pub fn moi(kieu: Kieu, gt: Vec<P>) -> Cot {
        Cot { kieu, gt }
    }

    /// Cột gán bằng một giá trị (`df[c] = None` → object, `df[c] = 'chuỗi'` → str)
    pub fn hang(p: &P, n: usize) -> Cot {
        let kieu = match p {
            P::Chu(_) => Kieu::Str,
            _ => Kieu::Obj,
        };
        Cot {
            kieu,
            gt: vec![p.clone(); n],
        }
    }

    /// Cột gán bằng danh sách chuỗi (`df[c] = [...]`); rỗng → float64
    pub fn ds_chu(gt: Vec<String>) -> Cot {
        if gt.is_empty() {
            return Cot {
                kieu: Kieu::F64,
                gt: Vec::new(),
            };
        }
        Cot {
            kieu: Kieu::Str,
            gt: gt.into_iter().map(P::Chu).collect(),
        }
    }

    /// `Series.map(hàm)` / `apply`: cột rỗng giữ kiểu cột gốc `goc` (pandas không gọi hàm), có dòng thì như `suy`
    pub fn tu_ham(goc: Kieu, gt: Vec<P>) -> Cot {
        if gt.is_empty() {
            return Cot { kieu: goc, gt };
        }
        suy(gt)
    }

    /// Giá trị theo `df.loc[nhãn]` (vô hướng numpy ở cột số)
    fn loc(&self, i: usize) -> P {
        let p = self.gt.get(i).cloned().unwrap_or(P::None);
        match (self.kieu, p) {
            (Kieu::I64, P::Nguyen(n)) => P::NpNguyen(n),
            (Kieu::F64, P::Thuc(x)) => P::NpThuc(x),
            (Kieu::F64, P::Nan) => P::NpThuc(f64::NAN),
            (Kieu::Bool, P::Dung(b)) => P::NpDung(b),
            (_, p) => p,
        }
    }
}

impl Bang {
    pub fn vi_tri(&self, ten: &str) -> Option<usize> {
        self.ten.iter().position(|t| t == ten)
    }

    pub fn co(&self, ten: &str) -> bool {
        self.vi_tri(ten).is_some()
    }

    /// `df[c] = cột`: có rồi thì thay tại chỗ, chưa có thì thêm cuối
    pub fn dat(&mut self, ten: &str, c: Cot) {
        match self.vi_tri(ten) {
            Some(i) => {
                if let Some(x) = self.cot.get_mut(i) {
                    *x = c;
                }
            }
            None => {
                self.ten.push(ten.to_string());
                self.cot.push(c);
            }
        }
    }

    /// `df.insert(vị trí, tên, cột)`
    pub fn chen(&mut self, i: usize, ten: &str, c: Cot) {
        let i = i.min(self.ten.len());
        self.ten.insert(i, ten.to_string());
        self.cot.insert(i, c);
    }

    /// `df.pop(tên)`
    pub fn lay_ra(&mut self, ten: &str) -> Option<Cot> {
        let i = self.vi_tri(ten)?;
        self.ten.remove(i);
        Some(self.cot.remove(i))
    }

    /// `df.drop(columns=[...], errors='ignore')`
    pub fn bo_cot(&mut self, cac: &[&str]) {
        let giu: Vec<bool> = self.ten.iter().map(|t| !cac.contains(&t.as_str())).collect();
        let mut i = 0;
        self.ten.retain(|_| {
            i += 1;
            giu[i - 1]
        });
        let mut i = 0;
        self.cot.retain(|_| {
            i += 1;
            giu[i - 1]
        });
    }

    /// Giá trị ở `.values` / `Series.apply` (vô hướng Python)
    pub fn gia(&self, i: usize, ten: &str) -> P {
        self.vi_tri(ten)
            .and_then(|c| self.cot.get(c))
            .and_then(|c| c.gt.get(i))
            .cloned()
            .unwrap_or(P::None)
    }

    pub fn cot_ten(&self, ten: &str) -> Option<&Cot> {
        self.vi_tri(ten).and_then(|c| self.cot.get(c))
    }

    /// `df.loc[nhãn].get(c)` (cột không có → None)
    pub fn loc(&self, i: usize, ten: &str) -> P {
        self.cot_ten(ten).map_or(P::None, |c| c.loc(i))
    }

    /// Một dòng như `iterrows()`: Series dựng lại từ `.values` của dòng — dòng chỉ có chuỗi và None / nan thì thành dtype str,
    /// None thành nan (NaT không tính là thiếu ở đây).
    pub fn dong(&self, i: usize) -> Vec<(String, P)> {
        let mut gt: Vec<P> = self.cot.iter().map(|c| c.gt.get(i).cloned().unwrap_or(P::None)).collect();
        let chi_chu = gt.iter().any(|p| matches!(p, P::Chu(_))) && gt.iter().all(|p| matches!(p, P::Chu(_) | P::None | P::Nan));
        if chi_chu {
            for p in &mut gt {
                if *p == P::None {
                    *p = P::Nan;
                }
            }
        }
        self.ten.iter().cloned().zip(gt).collect()
    }

    /// Dòng theo `df.apply(f, axis=1)`: `.values`, không suy lại kiểu
    pub fn dong_apply(&self, i: usize) -> Vec<(String, P)> {
        self.ten
            .iter()
            .cloned()
            .zip(self.cot.iter().map(|c| c.gt.get(i).cloned().unwrap_or(P::None)))
            .collect()
    }

    /// `df.loc[chỉ số]` / `df[mặt nạ]` / `df.drop(index=...)`: giữ kiểu cột
    pub fn chon(&self, cac: &[usize]) -> Bang {
        Bang {
            ten: self.ten.clone(),
            cot: self
                .cot
                .iter()
                .map(|c| Cot {
                    kieu: c.kieu,
                    gt: cac.iter().map(|&i| c.gt.get(i).cloned().unwrap_or(P::None)).collect(),
                })
                .collect(),
            n: cac.len(),
        }
    }

    pub fn loc_mat_na(&self, mat_na: &[bool]) -> Bang {
        let cac: Vec<usize> = (0..self.n).filter(|&i| mat_na.get(i).copied().unwrap_or(false)).collect();
        self.chon(&cac)
    }

    /// `pd.DataFrame(danh sách dict)`: cột theo thứ tự gặp khóa, khóa thiếu → nan; `cot_dinh` = `columns=` (chỉ lấy các cột đó)
    pub fn tu_ban_ghi(ban_ghi: &[Vec<(String, P)>], cot_dinh: Option<&[String]>) -> Bang {
        let ten: Vec<String> = match cot_dinh {
            Some(c) => c.to_vec(),
            None => {
                let mut t: Vec<String> = Vec::new();
                for bg in ban_ghi {
                    for (k, _) in bg {
                        if !t.contains(k) {
                            t.push(k.clone());
                        }
                    }
                }
                t
            }
        };
        let cot = ten
            .iter()
            .map(|t| {
                let gt = ban_ghi
                    .iter()
                    .map(|bg| bg.iter().rev().find(|(k, _)| k == t).map_or(P::Nan, |(_, v)| v.clone()))
                    .collect();
                suy(gt)
            })
            .collect();
        Bang {
            ten,
            cot,
            n: ban_ghi.len(),
        }
    }

    /// `pd.DataFrame(columns=[...])` (không dòng: mọi cột object)
    pub fn rong(ten: Vec<String>) -> Bang {
        let cot = ten
            .iter()
            .map(|_| Cot {
                kieu: Kieu::Obj,
                gt: Vec::new(),
            })
            .collect();
        Bang { ten, cot, n: 0 }
    }

    /// `pd.concat([a, b], ignore_index=True)`: cột của a rồi cột mới của b; kiểu theo `kieu_noi`
    pub fn noi(a: &Bang, b: &Bang) -> Bang {
        let mut ten = a.ten.clone();
        for t in &b.ten {
            if !ten.contains(t) {
                ten.push(t.clone());
            }
        }
        let cot = ten
            .iter()
            .map(|t| {
                let (ca, cb) = (a.cot_ten(t), b.cot_ten(t));
                let kieu = kieu_noi(ca.map(|c| c.kieu), cb.map(|c| c.kieu));
                let mut gt = Vec::with_capacity(a.n + b.n);
                for (c, n) in [(ca, a.n), (cb, b.n)] {
                    match c {
                        Some(c) => gt.extend(c.gt.iter().cloned()),
                        None => gt.extend(std::iter::repeat_n(P::Nan, n)),
                    }
                }
                Cot {
                    kieu,
                    gt: gt.into_iter().map(|p| ep(p, kieu)).collect(),
                }
            })
            .collect();
        Bang { ten, cot, n: a.n + b.n }
    }
}
