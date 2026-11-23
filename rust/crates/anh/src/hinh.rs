//! Hình học theo OpenCV: bao lồi, hình chữ nhật nhỏ nhất, ma trận phối cảnh. Chép từ `thu-nghiem/ocr/src/hinh.rs` (đã kiểm ở đó).

use std::f64::consts::PI;

pub type Diem = (f32, f32);

/// Bao lồi chặt (bỏ điểm thẳng hàng) như `cv2.convexHull(clockwise=False)`, kể cả điểm bắt đầu: xoay vòng để chỉ số điểm vào tăng dần
/// hoặc giảm dần. Điểm bắt đầu quyết định cạnh nào được chọn khi nhiều hình chữ nhật cùng diện tích, và sai số f32 của cạnh đó làm lệch
/// cả hộp 1 điểm ảnh (pyclipper cắt phần lẻ).
pub fn bao_loi(diem: &[(i32, i32)]) -> Vec<(i32, i32)> {
    let mut p: Vec<(i32, i32, usize)> = diem.iter().enumerate().map(|(i, v)| (v.0, v.1, i)).collect();
    p.sort_unstable();
    p.dedup_by_key(|v| (v.0, v.1));
    if p.len() < 3 {
        return p.iter().map(|v| (v.0, v.1)).collect();
    }
    type P = (i32, i32, usize);
    let cheo = |o: P, a: P, b: P| -> i64 { i64::from(a.0 - o.0) * i64::from(b.1 - o.1) - i64::from(a.1 - o.1) * i64::from(b.0 - o.0) };
    let nua = |it: &mut dyn Iterator<Item = &P>| {
        let mut v: Vec<P> = vec![];
        for &q in it {
            while v.len() >= 2 && cheo(v[v.len() - 2], v[v.len() - 1], q) <= 0 {
                v.pop();
            }
            v.push(q);
        }
        v.pop();
        v
    };
    let mut h = nua(&mut p.iter());
    h.extend(nua(&mut p.iter().rev()));
    let n = h.len();
    let cuc = |lon: bool| (0..n).reduce(|a, b| if (h[b].2 > h[a].2) == lon { b } else { a }).unwrap_or(0);
    let (be, lon) = (cuc(false), cuc(true));
    let tang = (lon + 1) % n == be;
    let dau = if tang { be } else { lon };
    let don_dieu = (0..n - 1).all(|k| {
        let (a, b) = (h[(dau + k) % n].2, h[(dau + k + 1) % n].2);
        (a < b) == tang
    });
    if n >= 3 && don_dieu {
        h.rotate_left(dau);
    }
    h.iter().map(|v| (v.0, v.1)).collect()
}

/// Hình chữ nhật nhỏ nhất (`cv2.minAreaRect`): tâm, cỡ, góc (độ).
#[derive(Debug, Clone, Copy)]
pub struct ChuNhat {
    pub cx: f32,
    pub cy: f32,
    pub w: f32,
    pub h: f32,
    pub goc: f32,
}

/// Thước kẹp xoay của OpenCV, tính bằng f32 như bản gốc.
pub fn min_area_rect(diem: &[(i32, i32)]) -> Option<ChuNhat> {
    let h: Vec<Diem> = bao_loi(diem).into_iter().map(|(x, y)| (x as f32, y as f32)).collect();
    let n = h.len();
    match n {
        0 => return None,
        1 => {
            return Some(ChuNhat {
                cx: h[0].0,
                cy: h[0].1,
                w: 0.0,
                h: 0.0,
                goc: 0.0,
            });
        }
        2 => {
            let (dx, dy) = (f64::from(h[1].0 - h[0].0), f64::from(h[1].1 - h[0].1));
            return Some(ChuNhat {
                cx: (h[0].0 + h[1].0) * 0.5,
                cy: (h[0].1 + h[1].1) * 0.5,
                w: dx.hypot(dy) as f32,
                h: 0.0,
                goc: (dy.atan2(dx) * 180.0 / PI) as f32,
            });
        }
        _ => {}
    }
    let vec: Vec<Diem> = (0..n)
        .map(|i| {
            let (a, b) = (h[i], h[(i + 1) % n]);
            (b.0 - a.0, b.1 - a.1)
        })
        .collect();
    let (mut trai, mut phai, mut tren, mut duoi) = (0, 0, 0, 0);
    for i in 1..n {
        if h[i].0 < h[trai].0 {
            trai = i;
        }
        if h[i].0 > h[phai].0 {
            phai = i;
        }
        if h[i].1 > h[tren].1 {
            tren = i;
        }
        if h[i].1 < h[duoi].1 {
            duoi = i;
        }
    }
    let mut seq = [duoi, phai, tren, trai];
    let mut nho = f32::MAX;
    let mut tot = (0usize, 0f32, 0f32, 0f32, 0f32, 0usize);
    for _ in 0..n {
        let v = [
            vec[seq[0]],
            (vec[seq[1]].1, -vec[seq[1]].0),
            (-vec[seq[2]].0, -vec[seq[2]].1),
            (-vec[seq[3]].1, vec[seq[3]].0),
        ];
        let mut c = 0;
        for i in 1..4 {
            // vectơ i nằm bên phải vectơ đang chọn (xoay ít hơn)
            if v[i].0 * v[c].1 - v[i].1 * v[c].0 > 0.0 {
                c = i;
            }
        }
        let p = vec[seq[c]];
        let nghich = (1.0 / (f64::from(p.0) * f64::from(p.0) + f64::from(p.1) * f64::from(p.1)).sqrt()) as f32;
        let (lx, ly) = (p.0 * nghich, p.1 * nghich);
        let (a, b) = [(lx, ly), (ly, -lx), (-lx, -ly), (-ly, lx)][c];
        seq[c] = (seq[c] + 1) % n;
        let (dx, dy) = (h[seq[1]].0 - h[seq[3]].0, h[seq[1]].1 - h[seq[3]].1);
        let rong = dx * a + dy * b;
        let (dx, dy) = (h[seq[2]].0 - h[seq[0]].0, h[seq[2]].1 - h[seq[0]].1);
        let cao = -dx * b + dy * a;
        let dien = rong * cao;
        if dien <= nho {
            nho = dien;
            tot = (seq[3], a, rong, b, cao, seq[0]);
        }
    }
    let (l, a1, rong, b1, cao, d) = tot;
    let (a2, b2) = (-b1, a1);
    let c1 = a1 * h[l].0 + h[l].1 * b1;
    let c2 = a2 * h[d].0 + h[d].1 * b2;
    let idet = 1.0 / (a1 * b2 - a2 * b1);
    let (px, py) = ((c1 * b2 - c2 * b1) * idet, (a1 * c2 - a2 * c1) * idet);
    let (ux, uy, vx, vy) = (a1 * rong, b1 * rong, a2 * cao, b2 * cao);
    Some(ChuNhat {
        cx: px + (ux + vx) * 0.5,
        cy: py + (uy + vy) * 0.5,
        w: f64::from(ux).hypot(f64::from(uy)) as f32,
        h: f64::from(vx).hypot(f64::from(vy)) as f32,
        goc: (f64::from(uy).atan2(f64::from(ux)) * 180.0 / PI) as f32,
    })
}

/// `cv2.boxPoints`.
pub fn bon_goc(r: &ChuNhat) -> [Diem; 4] {
    let g = f64::from(r.goc) * PI / 180.0;
    let (b, a) = (g.cos() as f32 * 0.5, g.sin() as f32 * 0.5);
    let p0 = (r.cx - a * r.h - b * r.w, r.cy + b * r.h - a * r.w);
    let p1 = (r.cx + a * r.h - b * r.w, r.cy - b * r.h - a * r.w);
    [
        p0,
        p1,
        (2.0 * r.cx - p0.0, 2.0 * r.cy - p0.1),
        (2.0 * r.cx - p1.0, 2.0 * r.cy - p1.1),
    ]
}

/// `cv2.getPerspectiveTransform` (khử Gauss có chọn trụ, f64).
pub fn ma_tran_phoi_canh(nguon: &[Diem; 4], dich: &[Diem; 4]) -> Option<[f64; 9]> {
    let mut a = [[0f64; 9]; 8];
    for i in 0..4 {
        let ((sx, sy), (dx, dy)) = (nguon[i], dich[i]);
        let f = f64::from;
        a[i] = [f(sx), f(sy), 1.0, 0.0, 0.0, 0.0, f(-sx * dx), f(-sy * dx), f(dx)];
        a[i + 4] = [0.0, 0.0, 0.0, f(sx), f(sy), 1.0, f(-sx * dy), f(-sy * dy), f(dy)];
    }
    for c in 0..8 {
        let tru = (c..8).max_by(|&i, &j| a[i][c].abs().total_cmp(&a[j][c].abs()))?;
        if a[tru][c].abs() < f64::EPSILON {
            return None;
        }
        a.swap(c, tru);
        let hang = a[c];
        for dong in a.iter_mut().skip(c + 1) {
            let k = dong[c] / hang[c];
            for (d, h) in dong.iter_mut().zip(&hang).skip(c) {
                *d -= k * h;
            }
        }
    }
    let mut m = [0f64; 9];
    m[8] = 1.0;
    for c in (0..8).rev() {
        let s: f64 = (c + 1..8).map(|j| a[c][j] * m[j]).sum();
        m[c] = (a[c][8] - s) / a[c][c];
    }
    Some(m)
}

/// Nghịch đảo 3×3 theo phần phụ đại số như `cv::invert`.
pub fn nghich_dao(m: &[f64; 9]) -> Option<[f64; 9]> {
    let d = m[0] * (m[4] * m[8] - m[5] * m[7]) - m[1] * (m[3] * m[8] - m[5] * m[6]) + m[2] * (m[3] * m[7] - m[4] * m[6]);
    if d == 0.0 {
        return None;
    }
    let d = 1.0 / d;
    Some([
        (m[4] * m[8] - m[5] * m[7]) * d,
        (m[2] * m[7] - m[1] * m[8]) * d,
        (m[1] * m[5] - m[2] * m[4]) * d,
        (m[5] * m[6] - m[3] * m[8]) * d,
        (m[0] * m[8] - m[2] * m[6]) * d,
        (m[2] * m[3] - m[0] * m[5]) * d,
        (m[3] * m[7] - m[4] * m[6]) * d,
        (m[1] * m[6] - m[0] * m[7]) * d,
        (m[0] * m[4] - m[1] * m[3]) * d,
    ])
}

/// Ma trận 3×3 nguồn → đích từ hai bộ bốn góc f64 (tính qua f32 như `cv2.getPerspectiveTransform(np.float32(…))`).
pub fn ma_tran(nguon: &crate::da_giac::Tu, dich: &crate::da_giac::Tu) -> Option<[f64; 9]> {
    let f = |q: &crate::da_giac::Tu| q.map(|p| (p[0] as f32, p[1] as f32));
    ma_tran_phoi_canh(&f(nguon), &f(dich))
}
