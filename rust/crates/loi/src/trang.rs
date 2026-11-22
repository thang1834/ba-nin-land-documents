//! Trang đã đọc (extract.PageRead) và trường có nguồn: {'raw', 'value', 'src', 'status'}.

use crate::chu::fold;
use crate::gia::{V, tu};
use crate::hinh_hoc::cong_bu;
use crate::loi::{Kq, khong_chac};
use crate::mau::{Mau, Van};
use crate::py::{self, cat};

/// Một từ Tesseract đọc được.
#[derive(Debug, Clone)]
pub struct Tu {
    pub conf: f64,
    pub x: i64,
    pub y: i64,
    pub w: i64,
    pub h: i64,
}

/// `extract.PageRead`
#[derive(Debug, Clone, Default)]
pub struct Trang {
    pub file: String,
    pub page: i64,
    pub image: String,
    pub engine: String,
    pub status: String,
    pub error: String,
    pub text: String,
    pub mean_conf: V,
    pub words: Vec<Tu>,
    /// (đầu, cuối, số thứ tự từ) trong text
    pub offsets: Vec<(i64, i64, usize)>,
    pub alt: Option<Box<Trang>>,
    pub text_focus: String,
}

/// Trang kèm chữ đã fold; vị trí ký tự của hai bản trùng nhau.
pub struct Doc<'a> {
    pub pr: &'a Trang,
    pub t: Van<'a>,
    pub f: Van<'a>,
}

fn i64_tu(n: usize) -> i64 {
    i64::try_from(n).unwrap_or(i64::MAX)
}

impl<'a> Doc<'a> {
    pub fn moi(pr: &'a Trang) -> Kq<Doc<'a>> {
        let (t, f) = (Van::moi(pr.text.as_str()), Van::moi(fold(&pr.text)));
        if t.dai() != f.dai() {
            return khong_chac("chữ đổi độ dài khi bỏ dấu");
        }
        Ok(Doc { pr, t, f })
    }

    /// `field_span(pr, a, b, value)`; `value` None → nguyên văn
    pub fn o(&self, a: usize, b: usize, value: Option<V>) -> Kq<V> {
        let raw = cat(self.t.cat(a, b));
        let src = self.pr.nguon(a, b)?;
        let status = if raw.is_empty() {
            "trong"
        } else if src.lay("conf").is_some_and(|c| matches!(c, V::Thuc(x) if *x < 70.0)) {
            "mo"
        } else {
            "doc_duoc"
        };
        Ok(tu! {
            "raw" => raw,
            "value" => value.unwrap_or_else(|| V::from(raw)),
            "src" => src,
            "status" => status,
        })
    }

    /// `_all_f(pr, ft, regex, 1, conv, bo)`
    pub fn moi_o(&self, mau: &Mau, doi: Option<fn(&str) -> Option<f64>>, bo: &[(usize, usize)]) -> Kq<Vec<V>> {
        let mut ra = Vec::new();
        for m in mau.moi_cho(&self.f)? {
            let dau = m.dau(0);
            if bo.iter().any(|&(s, e)| s <= dau && dau < e) {
                continue;
            }
            let (a, b) = (m.dau(1), m.het(1));
            let gt = doi.and_then(|d| d(self.t.cat(a, b))).map(V::Thuc);
            ra.push(self.o(a, b, gt)?);
        }
        Ok(ra)
    }
}

impl Trang {
    /// `span_source(pr, a, b)`
    pub fn nguon(&self, a: usize, b: usize) -> Kq<V> {
        let (a, b) = (i64_tu(a), i64_tu(b));
        let mut tu_doan = Vec::new();
        for &(s, e, i) in &self.offsets {
            if s < b && e > a {
                match self.words.get(i) {
                    Some(w) => tu_doan.push(w),
                    None => return khong_chac("thiếu từ của trang"),
                }
            }
        }
        let min = |f: fn(&Tu) -> i64| tu_doan.iter().map(|w| f(w)).min();
        let max = |f: fn(&Tu) -> i64| tu_doan.iter().map(|w| f(w)).max();
        let bbox = match (min(|w| w.x), min(|w| w.y), max(|w| w.x + w.w), max(|w| w.y + w.h)) {
            (Some(x0), Some(y0), Some(x1), Some(y1)) => V::Ds([x0, y0, x1, y1].map(V::So).to_vec()),
            _ => V::Rong,
        };
        let conf: Vec<f64> = tu_doan.iter().map(|w| w.conf).filter(|&c| c >= 0.0).collect();
        #[allow(clippy::cast_precision_loss)]
        let tb = (!conf.is_empty()).then(|| py::lam_tron(cong_bu(conf.iter().copied()) / conf.len() as f64, 1));
        Ok(tu! { "file" => self.file.as_str(), "page" => self.page, "bbox" => bbox, "conf" => tb })
    }

    /// `empty_field(pr)`
    pub fn o_trong(&self) -> V {
        let src = tu! { "file" => self.file.as_str(), "page" => self.page, "bbox" => V::Rong, "conf" => V::Rong };
        tu! { "raw" => "", "value" => "", "src" => src, "status" => "trong", "note" => "" }
    }
}

/// `empty_field(note=note)`
pub fn o_trong_ghi_chu(note: &str) -> V {
    tu! { "raw" => "", "value" => "", "src" => V::Rong, "status" => "trong", "note" => note }
}
