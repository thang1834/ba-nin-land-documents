//! Dữ liệu thô của một tờ (`doc_dgn.read`): đúng dạng `raw/<tờ>.raw.json` mà scripts/xuat_ban_do.py ghi và đọc lại.
//!
//! Đọc từ JSON chỉ nhận đúng kiểu bản đọc DXF ghi ra (level / kind chuỗi, tọa độ số thực hai thành phần, dòng chữ chuỗi). Kiểu khác (số
//! nguyên, `null`, điểm ba thành phần) bản Python vẫn chạy được nhưng có thể ra khác (`round` của int giữ int) → nhường.

use cau_hinh::json::{J, Tu};

use crate::loi::{Kq, khong_chac};

pub type Diem = [f64; 2];

#[derive(Clone, Debug, PartialEq, Default)]
pub struct Tho {
    pub doan: Vec<Doan>,
    pub texts: Vec<Chu>,
}

/// Một đoạn / đường / hình: `{'level', 'kind', 'pts'}`
#[derive(Clone, Debug, PartialEq)]
pub struct Doan {
    pub level: String,
    /// "line" hay "shape"
    pub kind: String,
    pub pts: Vec<Diem>,
}

/// Một chữ / text node: `{'level', 'lines', 'x', 'y'}`
#[derive(Clone, Debug, PartialEq)]
pub struct Chu {
    pub level: String,
    pub lines: Vec<String>,
    pub x: f64,
    pub y: f64,
}

fn chu(j: Option<&J>) -> Kq<String> {
    match j {
        Some(J::Chu(s)) => Ok(s.clone()),
        _ => khong_chac("dữ liệu thô: trường chữ không phải chuỗi"),
    }
}

fn so(j: Option<&J>) -> Kq<f64> {
    match j {
        Some(J::Thuc(x)) if x.is_finite() => Ok(*x),
        _ => khong_chac("dữ liệu thô: tọa độ không phải số thực"),
    }
}

fn ds(j: Option<&J>) -> Kq<&[J]> {
    match j {
        Some(J::Ds(d)) => Ok(d),
        _ => khong_chac("dữ liệu thô: thiếu danh sách"),
    }
}

fn tu(j: &J) -> Kq<&Tu> {
    match j {
        J::Tu(t) => Ok(t),
        _ => khong_chac("dữ liệu thô: phần tử không phải dict"),
    }
}

impl Tho {
    /// raw.json đã đọc → dữ liệu thô
    pub fn tu_json(j: &J) -> Kq<Tho> {
        let goc = tu(j)?;
        let doan = ds(goc.lay("doan"))?
            .iter()
            .map(|d| {
                let d = tu(d)?;
                let pts = ds(d.lay("pts"))?
                    .iter()
                    .map(|p| match ds(Some(p))? {
                        [x, y] => Ok([so(Some(x))?, so(Some(y))?]),
                        _ => khong_chac("dữ liệu thô: điểm không đủ hai tọa độ"),
                    })
                    .collect::<Kq<_>>()?;
                Ok(Doan {
                    level: chu(d.lay("level"))?,
                    kind: chu(d.lay("kind"))?,
                    pts,
                })
            })
            .collect::<Kq<_>>()?;
        let texts = ds(goc.lay("texts"))?
            .iter()
            .map(|t| {
                let t = tu(t)?;
                Ok(Chu {
                    level: chu(t.lay("level"))?,
                    lines: ds(t.lay("lines"))?.iter().map(|l| chu(Some(l))).collect::<Kq<_>>()?,
                    x: so(t.lay("x"))?,
                    y: so(t.lay("y"))?,
                })
            })
            .collect::<Kq<_>>()?;
        Ok(Tho { doan, texts })
    }

    /// → JSON như `json.dumps(raw)` của bản Python (tuple điểm thành danh sách)
    pub fn json(&self) -> J {
        let diem = |p: &Diem| J::Ds(vec![J::Thuc(p[0]), J::Thuc(p[1])]);
        let doan = self
            .doan
            .iter()
            .map(|d| {
                let mut t = Tu::default();
                t.dat("level", d.level.as_str());
                t.dat("kind", d.kind.as_str());
                t.dat("pts", J::Ds(d.pts.iter().map(diem).collect()));
                J::Tu(t)
            })
            .collect();
        let texts = self
            .texts
            .iter()
            .map(|c| {
                let mut t = Tu::default();
                t.dat("level", c.level.as_str());
                t.dat("lines", J::Ds(c.lines.iter().map(|l| J::Chu(l.clone())).collect()));
                t.dat("x", J::Thuc(c.x));
                t.dat("y", J::Thuc(c.y));
                J::Tu(t)
            })
            .collect();
        let mut t = Tu::default();
        t.dat("doan", J::Ds(doan));
        t.dat("texts", J::Ds(texts));
        J::Tu(t)
    }
}
