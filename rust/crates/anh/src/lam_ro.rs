//! Làm rõ màu ảnh thẻ / trang: `_can_trang`, `_nen_giay`, `lam_ro_the` của `scripts/may_chu/cccd.py`.

use crate::anh::{M8, MF, Mat, Vien, blur_f32, phan_vi, phan_vi_tai_cho, resize_f32};

/// `_can_trang`: cân trắng nhẹ (ảnh vào, ra BGR).
fn can_trang(a: &M8) -> M8 {
    let px = a.d.as_chunks::<3>().0;
    let sac: Vec<f32> = px
        .iter()
        .map(|p| f32::from(p[0].max(p[1]).max(p[2]) - p[0].min(p[1]).min(p[2])))
        .collect();
    let p40 = phan_vi(&sac, 40.0) as f32;
    let y: Vec<f32> = px
        .iter()
        .map(|p| (f32::from(p[0]) + f32::from(p[1]) + f32::from(p[2])) / 3.0)
        .collect();
    let mut y_trung: Vec<f32> = y.iter().zip(&sac).filter(|(_, s)| **s < p40).map(|(v, _)| *v).collect();
    if y_trung.len() < 500 {
        return a.clone();
    }
    let p90 = phan_vi_tai_cho(&mut y_trung, 90.0) as f32;
    let (mut t, mut n) = ([0f32; 3], 0u32);
    for (i, p) in px.iter().enumerate() {
        if sac[i] < p40 && y[i] >= p90 {
            for k in 0..3 {
                t[k] += f32::from(p[k]);
            }
            n += 1;
        }
    }
    let tb = t.map(|v| v / n as f32);
    let chung = (tb[0] + tb[1] + tb[2]) / 3.0;
    let he = tb.map(|v| 1.0 + ((chung / v.max(1.0)).clamp(0.85, 1.2) - 1.0) * 0.6);
    let d = px
        .iter()
        .flat_map(|p| [0, 1, 2].map(|k| (f32::from(p[k]) * he[k]).clamp(0.0, 255.0) as u8))
        .collect();
    Mat { d, ..*a }
}

fn luma(p: &[i32; 3]) -> i32 {
    ((54 * p[0] + 183 * p[1] + 19 * p[2] + 128) / 256).min(255)
}

/// `_phan_vi`: `searchsorted(cumsum, tổng × f, side='right')`.
fn phan_vi_hist(h: &[u32; 256], f: f64) -> i32 {
    let tong: u64 = h.iter().map(|v| u64::from(*v)).sum();
    let nguong = tong as f64 * f;
    let mut t = 0u64;
    h.iter()
        .position(|v| {
            t += u64::from(*v);
            t as f64 > nguong
        })
        .unwrap_or(256) as i32
}

/// `_nen_giay`: mức nền theo ô thô.
fn nen_giay(l: &[i32], w: usize, h: usize) -> MF {
    let o = (w.max(h) / 32).max(4);
    let (r, c) = ((h / o).max(1), (w / o).max(1));
    let mut g = vec![0i32; r * c];
    let mut dem: Vec<f32> = vec![];
    for y in 0..r {
        for x in 0..c {
            let (y1, x1) = (if y + 1 == r { h } else { (y + 1) * o }, if x + 1 == c { w } else { (x + 1) * o });
            dem.clear();
            for yy in y * o..y1 {
                dem.extend(l[yy * w + x * o..yy * w + x1].iter().map(|v| *v as f32));
            }
            g[y * c + x] = phan_vi_tai_cho(&mut dem, 90.0) as i32;
        }
    }
    for y in 0..r {
        for x in 0..c {
            let i = y * c + x;
            if x > 0 {
                g[i] = g[i].max(g[i - 1] - 3);
            }
            if y > 0 {
                g[i] = g[i].max(g[i - c] - 3);
            }
        }
    }
    for y in (0..r).rev() {
        for x in (0..c).rev() {
            let i = y * c + x;
            if x + 1 < c {
                g[i] = g[i].max(g[i + 1] - 3);
            }
            if y + 1 < r {
                g[i] = g[i].max(g[i + c] - 3);
            }
        }
    }
    let m = MF {
        w: c,
        h: r,
        c: 1,
        d: g.iter().map(|v| *v as f32).collect(),
    };
    blur_f32(&blur_f32(&m, 3, Vien::Lap), 3, Vien::Lap)
}

/// Bảng tông và trần sáng.
fn bang_tong(hist: &[u32; 256]) -> ([f64; 256], f64) {
    let (toi, sang) = (phan_vi_hist(hist, 0.005), phan_vi_hist(hist, 0.995));
    if sang - toi < 40 {
        return (std::array::from_fn(|i| i as f64), 255.0);
    }
    let (low, high) = (toi.min(96), sang.max(176));
    let giay = phan_vi_hist(hist, 0.6).max(low + 30).min(high);
    let out_high = (high + 6).min(246);
    let rng = f64::from(giay - low.min(10)).min(f64::from(giay - low) * 1.7);
    let tran = f64::from(out_high.max(giay));
    let (g, low) = (f64::from(giay), f64::from(low));
    let bang = std::array::from_fn(|i| {
        let v = i as f64;
        if v >= g {
            let phan = if high > giay {
                ((v - g) / f64::from(high - giay)).min(1.0)
            } else {
                1.0
            };
            (g + phan * (tran - g)).round_ties_even()
        } else {
            (g - rng + ((v - low) / (g - low).max(1.0)).max(0.0).powf(1.35) * rng).round_ties_even()
        }
    });
    (bang, tran)
}

/// `lam_ro_the` (BGR → BGR).
pub fn lam_ro(bgr: &M8) -> M8 {
    let (w, h) = (bgr.w, bgr.h);
    let a = can_trang(bgr);
    let mut rgb: Vec<[i32; 3]> = a.d.as_chunks::<3>().0.iter().map(|p| [p[2], p[1], p[0]].map(i32::from)).collect();
    let mut l: Vec<i32> = rgb.iter().map(luma).collect();
    let mut hist = [0u32; 256];
    l.iter().for_each(|v| hist[*v as usize] += 1);
    // mức sáng của 2 % điểm sáng nhất
    let can = (l.len() / 50) as u64;
    let mut t = 0u64;
    let xep = hist.iter().rev().position(|v| {
        t += u64::from(*v);
        t >= can
    });
    let sang = 255 - xep.unwrap_or(256) as i32;
    if (110..242).contains(&sang) {
        let k = (250.0 / f64::from(sang)).min(371.0 / 256.0);
        for (p, o) in rgb.iter_mut().zip(&mut l) {
            let dinh = p[0].max(p[1]).max(p[2]).max(1);
            let he = k.min(255.0 / f64::from(dinh));
            *p = p.map(|v| (f64::from(v) * he).floor() as i32);
            *o = luma(p);
        }
    }
    let g = nen_giay(&l, w, h);
    let mut xep = g.d.clone();
    xep.sort_by(f32::total_cmp);
    let moc = xep[xep.len() * 3 / 4];
    let tho = MF {
        d: g.d
            .iter()
            .map(|v| ((moc - v) / v.max(1.0)).clamp(0.0, (77.0f64 / 256.0) as f32))
            .collect(),
        ..g
    };
    let loi = resize_f32(&tho, w, h);
    let muc: Vec<i32> = l
        .iter()
        .zip(&loi.d)
        .map(|(v, o)| (f64::from(*v) * f64::from(1.0 + o)).floor().min(255.0) as i32)
        .collect();
    let mut hist = [0u32; 256];
    muc.iter().for_each(|v| hist[*v as usize] += 1);
    let (bang, tran) = bang_tong(&hist);
    let gia_tri: Vec<f64> = (0..l.len())
        .map(|i| {
            let v = bang[muc[i] as usize];
            let sac = rgb[i].iter().map(|c| (c - l[i]).abs()).max().unwrap_or(0);
            let giu = f64::from(muc[i] * 7 / 8);
            if sac > 20 && giu > v {
                v + (giu - v) * f64::from((sac - 20).min(50)) / 50.0
            } else {
                v
            }
        })
        .collect();
    let mo = blur_f32(
        &MF {
            w,
            h,
            c: 1,
            d: gia_tri.iter().map(|v| *v as f32).collect(),
        },
        3,
        Vien::Lap,
    );
    let mut d = Vec::with_capacity(bgr.d.len());
    for i in 0..l.len() {
        let v = gia_tri[i];
        let lech = v - f64::from(mo.d[i]);
        let dich = if lech.abs() >= 3.0 {
            (v + (lech * 115.0 / 256.0).floor()).max(0.0).min(v.max(tran))
        } else {
            v
        };
        let he = f64::from((1.0 + loi.d[i]) * 1.10);
        let c = rgb[i].map(|x| f64::from(x - l[i]) * he);
        let (dinh, day) = (c[0].max(c[1]).max(c[2]), c[0].min(c[1]).min(c[2]));
        let mut s = 1f64;
        if dich + dinh > 255.0 && dinh > 0.0 {
            s = s.min((255.0 - dich) / dinh.max(1e-6));
        }
        if dich + day < 0.0 && day < 0.0 {
            s = s.min(dich / (-day).max(1e-6));
        }
        d.extend([2, 1, 0].map(|k| (dich + c[k] * s).clamp(0.0, 255.0) as u8));
    }
    Mat { w, h, c: 3, d }
}
