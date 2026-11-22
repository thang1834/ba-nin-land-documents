//! Hình học sau mô hình phát hiện chữ: giãn mặt nạ, hình chữ nhật nhỏ nhất, điểm hộp, nới hộp (Clipper), ma trận phối cảnh.

use std::f64::consts::PI;

pub type Diem = (f32, f32);

/// `cv2.dilate` với nhân 2×2 (neo ở góc dưới phải): điểm đích = lớn nhất của 4 điểm trên-trái.
pub fn gian_2x2(m: &[u8], w: usize, h: usize) -> Vec<u8> {
    let mut d = m.to_vec();
    for y in 0..h {
        for x in 0..w {
            let mut v = m[y * w + x];
            if x > 0 {
                v |= m[y * w + x - 1];
            }
            if y > 0 {
                v |= m[(y - 1) * w + x];
                if x > 0 {
                    v |= m[(y - 1) * w + x - 1];
                }
            }
            d[y * w + x] = v;
        }
    }
    d
}

/// Bao lồi chặt (bỏ điểm thẳng hàng) như `cv2.convexHull(clockwise=False)`, kể cả điểm bắt đầu: xoay vòng để chỉ số điểm vào tăng dần
/// hoặc giảm dần. Điểm bắt đầu quyết định cạnh nào được chọn khi nhiều hình chữ nhật cùng diện tích, và sai số f32 của cạnh đó làm lệch
/// cả hộp 1 điểm ảnh (pyclipper cắt phần lẻ).
pub fn bao_loi(diem: &[(i32, i32)]) -> Vec<(i32, i32)> {
    let mut p: Vec<(i32, i32, usize)> = diem
        .iter()
        .enumerate()
        .map(|(i, v)| (v.0, v.1, i))
        .collect();
    p.sort_unstable();
    p.dedup_by_key(|v| (v.0, v.1));
    if p.len() < 3 {
        return p.iter().map(|v| (v.0, v.1)).collect();
    }
    type P = (i32, i32, usize);
    let cheo = |o: P, a: P, b: P| -> i64 {
        i64::from(a.0 - o.0) * i64::from(b.1 - o.1) - i64::from(a.1 - o.1) * i64::from(b.0 - o.0)
    };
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
    let cuc = |lon: bool| {
        (0..n)
            .reduce(|a, b| if (h[b].2 > h[a].2) == lon { b } else { a })
            .unwrap_or(0)
    };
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
    let h: Vec<Diem> = bao_loi(diem)
        .into_iter()
        .map(|(x, y)| (x as f32, y as f32))
        .collect();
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
        let nghich = (1.0
            / (f64::from(p.0) * f64::from(p.0) + f64::from(p.1) * f64::from(p.1)).sqrt())
            as f32;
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

/// `DBPostProcess.get_mini_boxes`: bốn góc theo thứ tự trên-trái, trên-phải, dưới-phải, dưới-trái + cạnh ngắn.
pub fn sap_goc(g: [Diem; 4], canh_ngan: f32) -> ([Diem; 4], f32) {
    let mut p = g;
    p.sort_by(|a, b| a.0.total_cmp(&b.0));
    let (i1, i4) = if p[1].1 > p[0].1 { (0, 1) } else { (1, 0) };
    let (i2, i3) = if p[3].1 > p[2].1 { (2, 3) } else { (3, 2) };
    ([p[i1], p[i2], p[i3], p[i4]], canh_ngan)
}

pub fn hop_nho(diem: &[(i32, i32)]) -> Option<([Diem; 4], f32)> {
    let r = min_area_rect(diem)?;
    Some(sap_goc(bon_goc(&r), r.w.min(r.h)))
}

/// Điểm ảnh của đoạn thẳng 8 hướng (`cv2::LineIterator`, trái sang phải).
fn doan(mut a: (i32, i32), mut b: (i32, i32), mut ve: impl FnMut(i32, i32)) {
    if b.0 < a.0 {
        std::mem::swap(&mut a, &mut b);
    }
    let (dx, dy) = (b.0 - a.0, (b.1 - a.1).abs());
    let sy = if b.1 < a.1 { -1 } else { 1 };
    let doc = dy > dx;
    let (dai, ngan) = if doc { (dy, dx) } else { (dx, dy) };
    let mut loi = dai - 2 * ngan;
    let (mut x, mut y) = a;
    for _ in 0..=dai {
        ve(x, y);
        let cheo = loi < 0;
        loi += -2 * ngan + if cheo { 2 * dai } else { 0 };
        if doc {
            y += sy;
            x += i32::from(cheo);
        } else {
            x += 1;
            y += if cheo { sy } else { 0 };
        }
    }
}

/// Mặt nạ `cv2.fillPoly` của tứ giác tọa độ nguyên trên khung w×h.
pub fn to_da_giac(g: &[(i32, i32)], w: usize, h: usize) -> Vec<bool> {
    let mut m = vec![false; w * h];
    let mut cham = |x: i32, y: i32| {
        if x >= 0 && y >= 0 && (x as usize) < w && (y as usize) < h {
            m[y as usize * w + x as usize] = true;
        }
    };
    let mut canh: Vec<(i32, i32, i64, i64)> = vec![];
    for i in 0..g.len() {
        let (p, q) = (g[(i + g.len() - 1) % g.len()], g[i]);
        doan(p, q, &mut cham);
        if p.1 == q.1 {
            continue;
        }
        let (p16, q16) = (i64::from(p.0) << 16, i64::from(q.0) << 16);
        let dx = (q16 - p16) / i64::from(q.1 - p.1);
        canh.push(if p.1 < q.1 {
            (p.1, q.1, p16, dx)
        } else {
            (q.1, p.1, q16, dx)
        });
    }
    let (y0, y1) = canh
        .iter()
        .fold((i32::MAX, i32::MIN), |t, c| (t.0.min(c.0), t.1.max(c.1)));
    for y in y0..y1.max(y0) {
        let mut xs: Vec<i64> = canh
            .iter()
            .filter(|c| c.0 <= y && y < c.1)
            .map(|c| c.2 + c.3 * i64::from(y - c.0))
            .collect();
        xs.sort_unstable();
        for cap in xs.as_chunks::<2>().0.iter() {
            for x in ((cap[0] + 65535) >> 16)..=(cap[1] >> 16) {
                cham(x as i32, y);
            }
        }
    }
    m
}

/// `DBPostProcess.box_score_fast`: trung bình xác suất trong hộp.
pub fn diem_hop(xs: &[f32], w: usize, h: usize, hop: &[Diem; 4]) -> f64 {
    let kep = |v: f32, n: usize| (v as i32).clamp(0, n as i32 - 1);
    let lo = |f: fn(&Diem) -> f32| hop.iter().map(f).fold(f32::INFINITY, f32::min);
    let hi = |f: fn(&Diem) -> f32| hop.iter().map(f).fold(f32::NEG_INFINITY, f32::max);
    let (x0, x1) = (kep(lo(|p| p.0).floor(), w), kep(hi(|p| p.0).ceil(), w));
    let (y0, y1) = (kep(lo(|p| p.1).floor(), h), kep(hi(|p| p.1).ceil(), h));
    let (mw, mh) = ((x1 - x0 + 1) as usize, (y1 - y0 + 1) as usize);
    let g: Vec<(i32, i32)> = hop
        .iter()
        .map(|p| ((p.0 - x0 as f32) as i32, (p.1 - y0 as f32) as i32))
        .collect();
    let m = to_da_giac(&g, mw, mh);
    let (mut tong, mut dem) = (0f64, 0u32);
    for (y, hang) in m.chunks_exact(mw).enumerate() {
        let goc = (y0 as usize + y) * w + x0 as usize;
        for (v, _) in xs[goc..goc + mw].iter().zip(hang).filter(|(_, c)| **c) {
            tong += f64::from(*v);
            dem += 1;
        }
    }
    if dem == 0 { 0.0 } else { tong / f64::from(dem) }
}

/// `DBPostProcess.unclip`: nới hộp ra bằng `pyclipper` JT_ROUND (Clipper 6.4.2, arc_tolerance 0,25). Hộp lồi nên không cần bước hợp đa
/// giác của Clipper; kết quả chỉ dùng để lấy hình chữ nhật nhỏ nhất.
pub fn noi_hop(hop: &[Diem; 4], ty_le: f64) -> Vec<(i32, i32)> {
    let f: Vec<(f64, f64)> = hop
        .iter()
        .map(|p| (f64::from(p.0), f64::from(p.1)))
        .collect();
    let (mut dt, mut cv) = (0.0, 0.0);
    for i in 0..4 {
        let (a, b) = (f[i], f[(i + 1) % 4]);
        dt += a.0 * b.1 - b.0 * a.1;
        cv += (b.0 - a.0).hypot(b.1 - a.1);
    }
    let delta = (dt / 2.0).abs() * ty_le / cv;

    let mut p: Vec<(i64, i64)> = vec![];
    for &(x, y) in &f {
        let q = (x as i64, y as i64);
        if p.last() != Some(&q) {
            p.push(q);
        }
    }
    while p.len() > 1 && p.first() == p.last() {
        p.pop();
    }
    let n = p.len();
    if n < 3 {
        return vec![];
    }
    let dt2: i64 = (0..n)
        .map(|i| {
            let (a, b) = (p[i], p[(i + 1) % n]);
            a.0 * b.1 - b.0 * a.1
        })
        .sum();
    if dt2 < 0 {
        p.reverse();
    }
    let phap: Vec<(f64, f64)> = (0..n)
        .map(|i| {
            let (a, b) = (p[i], p[(i + 1) % n]);
            let (dx, dy) = ((b.0 - a.0) as f64, (b.1 - a.1) as f64);
            let s = 1.0 / (dx * dx + dy * dy).sqrt();
            (dy * s, -dx * s)
        })
        .collect();
    let y = 0.25f64.min(delta.abs() * 0.25);
    let mut buoc = PI / (1.0 - y / delta.abs()).acos();
    if buoc > delta.abs() * PI {
        buoc = delta.abs() * PI;
    }
    let (sin, cos) = (2.0 * PI / buoc).sin_cos();
    let buoc_rad = buoc / (2.0 * PI);
    let tr = |v: f64| {
        if v < 0.0 {
            (v - 0.5) as i64
        } else {
            (v + 0.5) as i64
        }
    };
    let mut ra = vec![];
    let mut them = |c: (i64, i64), x: f64, y: f64| {
        ra.push((
            tr(c.0 as f64 + x * delta) as i32,
            tr(c.1 as f64 + y * delta) as i32,
        ))
    };
    let mut k = n - 1;
    for j in 0..n {
        let (nk, nj) = (phap[k], phap[j]);
        let sin_a = nk.0 * nj.1 - nj.0 * nk.1;
        if (sin_a * delta).abs() < 1.0 && nk.0 * nj.0 + nk.1 * nj.1 > 0.0 {
            them(p[j], nk.0, nk.1);
            k = j;
            continue;
        }
        let sin_a = sin_a.clamp(-1.0, 1.0);
        if sin_a * delta < 0.0 {
            them(p[j], nk.0, nk.1);
            them(p[j], 0.0, 0.0);
            them(p[j], nj.0, nj.1);
        } else {
            let a = sin_a.atan2(nk.0 * nj.0 + nk.1 * nj.1);
            let so = (tr(buoc_rad * a.abs())).max(1);
            let (mut x, mut y) = nk;
            for _ in 0..so {
                them(p[j], x, y);
                let x2 = x;
                x = x * cos - sin * y;
                y = x2 * sin + y * cos;
            }
            them(p[j], nj.0, nj.1);
        }
        k = j;
    }
    ra
}

/// `cv2.getPerspectiveTransform` (khử Gauss có chọn trụ, f64).
pub fn ma_tran_phoi_canh(nguon: &[Diem; 4], dich: &[Diem; 4]) -> Option<[f64; 9]> {
    let mut a = [[0f64; 9]; 8];
    for i in 0..4 {
        let ((sx, sy), (dx, dy)) = (nguon[i], dich[i]);
        let f = f64::from;
        a[i] = [
            f(sx),
            f(sy),
            1.0,
            0.0,
            0.0,
            0.0,
            f(-sx * dx),
            f(-sy * dx),
            f(dx),
        ];
        a[i + 4] = [
            0.0,
            0.0,
            0.0,
            f(sx),
            f(sy),
            1.0,
            f(-sx * dy),
            f(-sy * dy),
            f(dy),
        ];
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
    let d = m[0] * (m[4] * m[8] - m[5] * m[7]) - m[1] * (m[3] * m[8] - m[5] * m[6])
        + m[2] * (m[3] * m[7] - m[4] * m[6]);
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
