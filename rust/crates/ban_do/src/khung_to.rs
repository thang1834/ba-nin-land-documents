//! Tách file bản đồ tổng (nhiều tờ trong một DGN) theo khung tờ (scripts/ban_do/khung_to.py).

use std::cmp::Ordering;
use std::collections::HashSet;
use std::sync::LazyLock;

use loi::nhan::{Nhan, giai_ma_texts};
use regex::Regex;

use crate::loi::{Kq, khong_chac};
use crate::tho::{Diem, Tho};
use crate::toan::{binh_phuong, tron};

/// m: cạnh khung tờ hợp lệ (1/1000: 500–600, 1/2000: 700–1200, 1/5000: 2000–3000)
const CANH_MIN: f64 = 300.0;
const CANH_MAX: f64 = 3000.0;
/// m: vùng đệm quanh khung khi lấy đoạn ranh
pub const DEM: f64 = 100.0;

static TO_SO: LazyLock<Option<Regex>> = LazyLock::new(|| Regex::new(r"(?i)^\s*(?:tờ|to)\s*(?:số|so)\s*:?\s*(\d{1,4})\s*$").ok());

/// (xmin, ymin, xmax, ymax)
pub type Khung = [f64; 4];

/// Một khung tờ của file tổng: `{'to', 'khung', 'level'}`
#[derive(Clone, Debug, PartialEq)]
pub struct KhungTo {
    pub to: i64,
    pub khung: Khung,
    pub level: String,
}

/// `min(xs)`, `max(xs)` của Python (phần tử đầu khi bằng)
fn min_max(ds: impl Iterator<Item = f64>) -> (f64, f64) {
    let (mut nho, mut lon) = (f64::NAN, f64::NAN);
    for (i, x) in ds.enumerate() {
        if i == 0 {
            (nho, lon) = (x, x);
        } else {
            if x < nho {
                nho = x;
            }
            if x > lon {
                lon = x;
            }
        }
    }
    (nho, lon)
}

pub(crate) fn khung_bao(pts: &[Diem]) -> Khung {
    let (x0, x1) = min_max(pts.iter().map(|p| p[0]));
    let (y0, y1) = min_max(pts.iter().map(|p| p[1]));
    [x0, y0, x1, y1]
}

/// Python `_rectangle_bounds`: đa giác 4–5 đỉnh gần chữ nhật, cạnh trong khoảng khung → khung bao
pub fn chu_nhat(pts: &[Diem]) -> Option<Khung> {
    if !matches!(pts.len(), 4 | 5) {
        return None;
    }
    let khoa = |p: Diem| (tron(p[0] / 0.01), tron(p[1] / 0.01));
    if pts.len() == 5 && khoa(pts[0]) != khoa(pts[4]) {
        return None;
    }
    let [x0, y0, x1, y1] = khung_bao(pts);
    let (w, h) = (x1 - x0, y1 - y0);
    if !((CANH_MIN..=CANH_MAX).contains(&w) && (CANH_MIN..=CANH_MAX).contains(&h)) {
        return None;
    }
    for &[x, y] in pts {
        let mx = (x - x0).abs().min((x - x1).abs());
        let my = (y - y0).abs().min((y - y1).abs());
        if mx > 0.5 && my > 0.5 {
            return None;
        }
    }
    Some([x0, y0, x1, y1])
}

fn so_sanh(a: f64, b: f64) -> Ordering {
    a.partial_cmp(&b).unwrap_or(Ordering::Equal)
}

/// Python `find_sheet_frames`: khung tờ có tiêu đề "TỜ SỐ N" của file tổng (rỗng nếu không phải file tổng)
pub fn tim_khung_to(raw: &Tho) -> Kq<Vec<KhungTo>> {
    let mut theo_level: Vec<(&str, Vec<Khung>)> = Vec::new();
    for s in &raw.doan {
        if let Some(r) = chu_nhat(&s.pts) {
            match theo_level.iter_mut().find(|(lv, _)| *lv == s.level) {
                Some((_, ds)) => ds.push(r),
                None => theo_level.push((&s.level, vec![r])),
            }
        }
    }
    // max(..., key=len): phần tử đầu khi bằng
    let mut chon: Option<&(&str, Vec<Khung>)> = None;
    for x in &theo_level {
        if chon.is_none_or(|c| x.1.len() > c.1.len()) {
            chon = Some(x);
        }
    }
    let Some((level, hcn)) = chon else { return Ok(Vec::new()) };
    if hcn.len() < 2 {
        return Ok(Vec::new());
    }
    // cỡ khung phổ biến nhất (±5 %)
    let mut dem: Vec<(f64, usize)> = Vec::new();
    for r in hcn {
        let c = tron((r[2] - r[0]) / 10.0) * 10.0;
        match dem.iter_mut().find(|(k, _)| *k == c) {
            Some((_, n)) => *n += 1,
            None => dem.push((c, 1)),
        }
    }
    let mut canh = (0.0, 0);
    for (i, &(k, n)) in dem.iter().enumerate() {
        if i == 0 || n > canh.1 {
            canh = (k, n);
        }
    }
    let canh = canh.0;
    let mut hcn: Vec<Khung> = hcn
        .iter()
        .copied()
        .filter(|r| ((r[2] - r[0]) - canh).abs() <= 0.05 * canh && ((r[3] - r[1]) - canh).abs() <= 0.05 * canh)
        .collect();
    hcn.sort_by(|a, b| so_sanh((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])));
    let mut khung: Vec<Khung> = Vec::new();
    for r in hcn {
        let (cx, cy) = ((r[0] + r[2]) / 2.0, (r[1] + r[3]) / 2.0);
        if khung
            .iter()
            .any(|k| (cx - (k[0] + k[2]) / 2.0).abs() < 15.0 && (cy - (k[1] + k[3]) / 2.0).abs() < 15.0)
        {
            continue;
        }
        khung.push(r);
    }
    let Some(re) = TO_SO.as_ref() else {
        return khong_chac("mẫu TỜ SỐ không dựng được");
    };
    let nhan: Vec<Nhan> = raw
        .texts
        .iter()
        .map(|t| Nhan {
            level: Some(t.level.clone()),
            lines: t.lines.clone(),
        })
        .collect();
    let mut so_tai: Vec<(i64, f64, f64)> = Vec::new();
    for (t, dong) in raw.texts.iter().zip(giai_ma_texts(&nhan)) {
        for ln in &dong {
            if let Some(m) = re.captures(ln) {
                let Some(so) = m.get(1).and_then(|g| loi::py::so_nguyen(g.as_str())) else {
                    return khong_chac("số tờ không đọc được");
                };
                so_tai.push((so, t.x, t.y));
            }
        }
    }
    let mut cap: Vec<(f64, usize, usize, i64)> = Vec::new();
    for (i, k) in khung.iter().enumerate() {
        for (j, &(so, x, y)) in so_tai.iter().enumerate() {
            let d = k[1] - y;
            if k[0] - 5.0 <= x && x <= k[2] + 5.0 && (2.0..=60.0).contains(&d) {
                cap.push((d, i, j, so));
            }
        }
    }
    cap.sort_by(|a, b| so_sanh(a.0, b.0).then(a.1.cmp(&b.1)).then(a.2.cmp(&b.2)).then(a.3.cmp(&b.3)));
    let (mut da_khung, mut da_tieu_de, mut da_so) = (HashSet::new(), HashSet::new(), HashSet::new());
    let mut ra = Vec::new();
    for (_, i, j, so) in cap {
        if da_khung.contains(&i) || da_tieu_de.contains(&j) || da_so.contains(&so) {
            continue;
        }
        da_khung.insert(i);
        da_tieu_de.insert(j);
        da_so.insert(so);
        ra.push(KhungTo {
            to: so,
            khung: khung[i],
            level: level.to_string(),
        });
    }
    ra.sort_by_key(|k| k.to);
    Ok(ra)
}

/// Python `split_by_frame` cho một khung: đoạn có khung bao giao khung nới `PADDING_M` (Rust `DEM`), nhãn nằm trong khung
pub fn tach_theo_khung(raw: &Tho, khung: Khung) -> Tho {
    let [x0, y0, x1, y1] = khung;
    let (nx0, ny0, nx1, ny1) = (x0 - DEM, y0 - DEM, x1 + DEM, y1 + DEM);
    let doan = raw
        .doan
        .iter()
        .filter(|s| {
            if s.pts.len() < 2 {
                return false;
            }
            let [bx0, by0, bx1, by1] = khung_bao(&s.pts);
            bx1 >= nx0 && bx0 <= nx1 && by1 >= ny0 && by0 <= ny1
        })
        .cloned()
        .collect();
    let texts = raw
        .texts
        .iter()
        .filter(|t| x0 <= t.x && t.x <= x1 && y0 <= t.y && t.y <= y1)
        .cloned()
        .collect();
    Tho { doan, texts }
}

pub fn trong_khung(p: Diem, k: Khung) -> bool {
    k[0] <= p[0] && p[0] <= k[2] && k[1] <= p[1] && p[1] <= k[3]
}

/// Python `belongs_to_frame`: thửa ở vùng chồng hai khung chỉ thuộc tờ có tâm khung gần nhất
pub fn thuoc_khung(p: Diem, khung: Khung, cac_khung: &[Khung]) -> bool {
    if !trong_khung(p, khung) {
        return false;
    }
    let (cx, cy) = ((khung[0] + khung[2]) / 2.0, (khung[1] + khung[3]) / 2.0);
    let d0 = binh_phuong(p[0] - cx) + binh_phuong(p[1] - cy);
    for k in cac_khung {
        if *k == khung {
            continue;
        }
        let (kx, ky) = ((k[0] + k[2]) / 2.0, (k[1] + k[3]) / 2.0);
        if binh_phuong(p[0] - kx) + binh_phuong(p[1] - ky) < d0 - 1e-6 {
            return false;
        }
    }
    true
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::tho::{Chu, Doan};

    fn hinh(x: f64, y: f64, c: f64) -> Doan {
        Doan {
            level: "Level 63".into(),
            kind: "shape".into(),
            pts: vec![[x, y], [x + c, y], [x + c, y + c], [x, y + c], [x, y]],
        }
    }

    #[test]
    fn tim_khung_va_tieu_de() -> Kq<()> {
        let chu = |s: &str, x: f64, y: f64| Chu {
            level: "Level 63".into(),
            lines: vec![s.into()],
            x,
            y,
        };
        let raw = Tho {
            doan: vec![hinh(0.0, 0.0, 700.0), hinh(-10.0, -10.0, 720.0), hinh(500.0, 0.0, 700.0)],
            texts: vec![
                chu("TỜ SỐ 81", 350.0, -20.0),
                chu("to so 82", 850.0, -20.0),
                chu("TỜ SỐ 99", 350.0, 720.0),
            ],
        };
        let k = tim_khung_to(&raw)?;
        assert_eq!(k.iter().map(|k| k.to).collect::<Vec<_>>(), [81, 82]);
        assert_eq!(k[0].khung, [0.0, 0.0, 700.0, 700.0]);
        let tach = tach_theo_khung(&raw, k[0].khung);
        assert_eq!(tach.texts.len(), 0);
        assert!(thuoc_khung([100.0, 100.0], k[0].khung, &[k[0].khung, k[1].khung]));
        assert!(!thuoc_khung([650.0, 100.0], k[0].khung, &[k[0].khung, k[1].khung]));
        Ok(())
    }
}
