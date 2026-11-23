//! Đường thẳng và tứ giác dùng chung cho dò thẻ và dò giấy: `_doan_thang`, `_gom_duong`, `_ty_le_that` của `scripts/may_chu/cccd.py`.

use std::f64::consts::PI;

use crate::anh::M8;
use crate::da_giac::{D2, Tu, dai, nhan, tru};
use crate::lsd;

/// Đoạn thẳng (x1, y1, x2, y2).
pub type Doan = [f64; 4];

pub fn dai_doan(d: &Doan) -> f64 {
    (d[2] - d[0]).hypot(d[3] - d[1])
}

/// Đoạn thẳng LSD dài ít nhất `it_nhat` điểm.
pub fn doan_thang(xam: &M8, it_nhat: f64) -> Vec<Doan> {
    lsd::do_doan(xam)
        .iter()
        .map(|d| d.map(f64::from))
        .filter(|d| dai_doan(d) >= it_nhat)
        .collect()
}

/// Đường gom từ nhiều đoạn: điểm giữa, hướng, pháp tuyến, tổng dài.
#[derive(Clone, Copy)]
pub struct Duong {
    pub o: D2,
    pub u: D2,
    pub n: D2,
    pub dai: f64,
}

/// Véc-tơ riêng của trị riêng lớn của [[a, b], [b, c]], dấu như LAPACK `dsyevd` (`dlaev2`): dấu quyết định các điểm đo dọc đường.
fn vec_rieng_lon(a: f64, b: f64, c: f64) -> D2 {
    if b.abs() <= a.abs().sqrt() * c.abs().sqrt() * (f64::EPSILON / 2.0) {
        return if a > c { [1.0, 0.0] } else { [0.0, 1.0] };
    }
    let (sm, df, tb) = (a + c, a - c, b + b);
    let (adf, ab) = (df.abs(), tb.abs());
    let rt = if adf > ab {
        adf * (1.0 + (ab / adf).powi(2)).sqrt()
    } else if adf < ab {
        ab * (1.0 + (adf / ab).powi(2)).sqrt()
    } else {
        ab * 2f64.sqrt()
    };
    let dau1 = sm >= 0.0;
    let (cs, dau2) = if df >= 0.0 { (df + rt, true) } else { (df - rt, false) };
    let (c1, s1) = if cs.abs() > ab {
        let ct = -tb / cs;
        let s = 1.0 / (1.0 + ct * ct).sqrt();
        (ct * s, s)
    } else {
        let tn = -cs / tb;
        let c = 1.0 / (1.0 + tn * tn).sqrt();
        (c, tn * c)
    };
    if dau1 == dau2 { [-s1, c1] } else { [c1, s1] }
}

/// `_gom_duong`.
pub fn gom_duong(d: &[Doan], kc_tol: f64, toi_da: usize) -> Vec<Duong> {
    let ls: Vec<f64> = d.iter().map(dai_doan).collect();
    let sin_tol = 2.5f64.to_radians().sin();
    let mut thu_tu: Vec<usize> = (0..d.len()).collect();
    thu_tu.sort_by(|&i, &j| ls[j].total_cmp(&ls[i]));
    let mut cum: Vec<Vec<usize>> = vec![];
    let mut dai_dien: Vec<(D2, D2)> = vec![];
    for i in thu_tu {
        let (a, b) = ([d[i][0], d[i][1]], [d[i][2], d[i][3]]);
        let u = tru(b, a).map(|v| v / ls[i]);
        let vao = dai_dien.iter().position(|(o, n)| {
            nhan(u, *n).abs() <= sin_tol && nhan(tru(a, *o), *n).abs() <= kc_tol && nhan(tru(b, *o), *n).abs() <= kc_tol
        });
        match vao {
            Some(c) => cum[c].push(i),
            None => {
                cum.push(vec![i]);
                dai_dien.push((a, [-u[1], u[0]]));
            }
        }
    }
    let mut ra: Vec<Duong> = cum
        .iter()
        .map(|c| {
            let diem = || {
                c.iter()
                    .map(|&i| ([d[i][0], d[i][1]], ls[i]))
                    .chain(c.iter().map(|&i| ([d[i][2], d[i][3]], ls[i])))
            };
            let (mut m, mut w) = ([0f64; 2], 0f64);
            for (p, l) in diem() {
                m = [m[0] + p[0] * l, m[1] + p[1] * l];
                w += l;
            }
            let m = m.map(|v| v / w);
            let (mut a, mut b, mut cc) = (0f64, 0f64, 0f64);
            for (p, l) in diem() {
                let q = tru(p, m);
                a += q[0] * l * q[0];
                b += q[0] * l * q[1];
                cc += q[1] * l * q[1];
            }
            let u = vec_rieng_lon(a, b, cc);
            Duong {
                o: m,
                u,
                n: [-u[1], u[0]],
                dai: c.iter().map(|&i| ls[i]).sum(),
            }
        })
        .collect();
    ra.sort_by(|a, b| b.dai.total_cmp(&a.dai));
    ra.truncate(toi_da);
    ra
}

/// Phần dư dương như `%` của Python.
pub fn du(a: f64, m: f64) -> f64 {
    a.rem_euclid(m)
}

/// Góc hướng 0–π.
pub fn huong(u: D2) -> f64 {
    du(u[1].atan2(u[0]), PI)
}

/// Góc lệch giữa hai hướng không dấu.
pub fn lech_huong(a: f64, b: f64) -> f64 {
    let d = (a - b).abs();
    d.min(PI - d)
}

/// Hướng trung bình của cặp đường gần song song.
pub fn huong_cap(a: &Duong, b: &Duong) -> f64 {
    let t = nhan(a.u, b.u);
    let dau = if t > 0.0 {
        1.0
    } else if t < 0.0 {
        -1.0
    } else {
        0.0
    };
    huong([a.u[0] + b.u[0] * dau, a.u[1] + b.u[1] * dau])
}

/// Tỉ lệ cạnh trên ảnh (trên + dưới) / (trái + phải).
pub fn ty_le_anh(c: &Tu) -> f64 {
    (dai(tru(c[1], c[0])) + dai(tru(c[2], c[3]))) / (dai(tru(c[3], c[0])) + dai(tru(c[2], c[1]))).max(1e-9)
}

/// `_ty_le_that`: tỉ lệ rộng / cao thật sau khi khử phối cảnh (Zhang & He 2007); bool = ước được tiêu cự hợp lý.
pub fn ty_le_that(c: &Tu, w: f64, h: f64) -> (f64, bool) {
    let bieu_kien = ty_le_anh(c);
    let [[x0, y0], [x1, y1], [x2, y2], [x3, y3]] = *c;
    let cheo = |a: D2, b: D2| [a[1] - b[1], b[0] - a[0], a[0] * b[1] - a[1] * b[0]];
    let nh = |a: [f64; 3], b: D2| a[0] * b[0] + a[1] * b[1] + a[2];
    let tb = cheo(c[0], c[2]);
    let k2 = nh(tb, c[3]) / nh(cheo(c[1], c[2]), c[3]);
    let k3 = nh(tb, c[1]) / nh(cheo(c[3], c[2]), c[1]);
    let n2 = [k2 * x1 - x0, k2 * y1 - y0, k2 - 1.0];
    let n3 = [k3 * x3 - x0, k3 * y3 - y0, k3 - 1.0];
    let _ = (x2, y2);
    let (u0, v0) = (w / 2.0, h / 2.0);
    if !n2.iter().chain(&n3).all(|v| v.is_finite()) || (n2[2] * n3[2]).abs() < 1e-9 {
        return (bieu_kien, false);
    }
    let f2 = -((n2[0] * n3[0] - (n2[0] * n3[2] + n2[2] * n3[0]) * u0 + n2[2] * n3[2] * u0 * u0)
        + (n2[1] * n3[1] - (n2[1] * n3[2] + n2[2] * n3[1]) * v0 + n2[2] * n3[2] * v0 * v0))
        / (n2[2] * n3[2]);
    let lon = w.max(h);
    if !f2.is_finite() || f2 <= 0.0 || !(0.5 * lon..=3.0 * lon).contains(&f2.sqrt()) {
        return (bieu_kien, false);
    }
    let f = f2.sqrt();
    let dd = |n: [f64; 3]| ((n[0] - u0 * n[2]) / f).powi(2) + ((n[1] - v0 * n[2]) / f).powi(2) + n[2].powi(2);
    let r2 = dd(n2) / dd(n3);
    if r2.is_finite() && r2 > 0.0 {
        (r2.sqrt(), true)
    } else {
        (bieu_kien, false)
    }
}
