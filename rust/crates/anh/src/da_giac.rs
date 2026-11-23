//! Véc-tơ phẳng và đa giác theo OpenCV / `cccd.py`: diện tích, chu vi, tính lồi, xấp xỉ đa giác, giao lồi, xếp vòng góc.

use crate::mat_na::DiemN;

pub type D2 = [f64; 2];
/// Bốn góc.
pub type Tu = [D2; 4];

pub fn tru(a: D2, b: D2) -> D2 {
    [a[0] - b[0], a[1] - b[1]]
}

/// a + b·k.
pub fn cong(a: D2, b: D2, k: f64) -> D2 {
    [a[0] + b[0] * k, a[1] + b[1] * k]
}

pub fn nhan(a: D2, b: D2) -> f64 {
    a[0] * b[0] + a[1] * b[1]
}

/// `np.linalg.norm`.
pub fn dai(a: D2) -> f64 {
    nhan(a, a).sqrt()
}

pub fn tam(q: &Tu) -> D2 {
    [0, 1].map(|k| (q[0][k] + q[1][k] + q[2][k] + q[3][k]) / 4.0)
}

/// `.astype('float32')`.
pub fn tron_f32(q: &Tu) -> Tu {
    q.map(|p| p.map(|v| f64::from(v as f32)))
}

pub fn nhan_so(q: &Tu, k: f64) -> Tu {
    q.map(|p| p.map(|v| v * k))
}

/// `contourArea` (công thức dây giày, f64).
pub fn dien_tich(p: &[D2]) -> f64 {
    let mut truoc = p.last().copied().unwrap_or_default();
    let mut s = 0.0;
    for &q in p {
        s += truoc[0] * q[1] - truoc[1] * q[0];
        truoc = q;
    }
    (s * 0.5).abs()
}

pub fn ra_f64(p: &[DiemN]) -> Vec<D2> {
    p.iter().map(|v| [f64::from(v.0), f64::from(v.1)]).collect()
}

pub fn dien_tich_n(p: &[DiemN]) -> f64 {
    dien_tich(&ra_f64(p))
}

/// `contourArea(q.astype('float32'))`.
pub fn dien_tich_f32(q: &Tu) -> f64 {
    dien_tich(&tron_f32(q))
}

/// `arcLength(closed=True)`.
pub fn chu_vi(p: &[DiemN]) -> f64 {
    let n = p.len();
    (0..n)
        .map(|i| {
            let (a, b) = (p[(i + n - 1) % n], p[i]);
            let (dx, dy) = ((b.0 - a.0) as f32, (b.1 - a.1) as f32);
            f64::from((dx * dx + dy * dy).sqrt())
        })
        .sum()
}

/// `isContourConvex` của `q.astype('float32')` hay điểm nguyên (tích f32 đúng tuyệt đối với tọa độ nhỏ).
pub fn loi(p: &[D2]) -> bool {
    let n = p.len();
    let f = |i: usize| p[i % n].map(|v| v as f32);
    let mut dau = 0;
    for i in 0..n {
        let (a, b, c) = (f(i), f(i + 1), f(i + 2));
        let x = (b[0] - a[0]) * (c[1] - b[1]);
        let y = (b[1] - a[1]) * (c[0] - b[0]);
        dau |= if y > x {
            1
        } else if y < x {
            2
        } else {
            3
        };
    }
    dau != 3
}

/// `approxPolyDP(closed=True)` trên điểm nguyên.
pub fn xap_xi(src: &[DiemN], eps: f64) -> Vec<DiemN> {
    let n = src.len();
    if n == 0 {
        return vec![];
    }
    let eps = eps * eps;
    let f = |p: DiemN| (f64::from(p.0), f64::from(p.1));
    let mut dst: Vec<DiemN> = vec![];
    let mut ngan: Vec<(usize, usize)> = vec![];
    let (mut pos, mut phai_dau) = (0usize, 0usize);
    let mut bat_dau = src[0];
    let mut gan = false;
    for _ in 0..3 {
        let mut lon = 0f64;
        pos = (pos + phai_dau) % n;
        bat_dau = src[pos];
        pos = (pos + 1) % n;
        for j in 1..n {
            let p = src[pos];
            pos = (pos + 1) % n;
            let (dx, dy) = (f64::from(p.0 - bat_dau.0), f64::from(p.1 - bat_dau.1));
            let d = dx * dx + dy * dy;
            if d > lon {
                lon = d;
                phai_dau = j;
            }
        }
        gan = lon <= eps;
    }
    if gan {
        dst.push(bat_dau);
    } else {
        let a = pos % n;
        let b = (phai_dau + a) % n;
        ngan.push((b, a));
        ngan.push((a, b));
    }
    while let Some((s0, s1)) = ngan.pop() {
        let (ket, dau) = (f(src[s1]), f(src[s0]));
        let mut pos = (s0 + 1) % n;
        let mut cat = None;
        if pos != s1 {
            let (dx, dy) = (ket.0 - dau.0, ket.1 - dau.1);
            let dai2 = dx * dx + dy * dy;
            let (mut lon, mut tai) = (0f64, 0);
            while pos != s1 {
                let p = f(src[pos]);
                // OpenCV 5: khoảng cách tới đoạn thẳng (chân đường vuông góc ngoài đoạn thì tới đầu mút)
                let (px, py) = (p.0 - dau.0, p.1 - dau.1);
                let chieu = (px * dx + py * dy) / dai2;
                let d = if chieu < 0.0 {
                    px * px + py * py
                } else if chieu > 1.0 {
                    (p.0 - ket.0).powi(2) + (p.1 - ket.1).powi(2)
                } else {
                    (py * dx - px * dy).powi(2) / dai2
                };
                if d > lon {
                    lon = d;
                    tai = pos;
                }
                pos = (pos + 1) % n;
            }
            if lon > eps {
                cat = Some(tai);
            }
        }
        match cat {
            None => dst.push(src[s0]),
            Some(t) => {
                ngan.push((t, s1));
                ngan.push((s0, t));
            }
        }
    }
    bo_diem_thua(dst, eps)
}

/// Bước cuối của `approxPolyDP`: bỏ điểm trên đoạn gần thẳng.
fn bo_diem_thua(mut dst: Vec<DiemN>, eps: f64) -> Vec<DiemN> {
    let dem = dst.len();
    let mut con = dem;
    let mut pos = dem - 1;
    let doc = |pos: &mut usize, d: &[DiemN]| {
        let p = d[*pos];
        *pos = (*pos + 1) % dem;
        p
    };
    let mut dau = doc(&mut pos, &dst);
    let mut wpos = pos;
    let mut pt = doc(&mut pos, &dst);
    let mut i = 0;
    while i < dem && con > 2 {
        let ket = doc(&mut pos, &dst);
        let (dx, dy) = (f64::from(ket.0 - dau.0), f64::from(ket.1 - dau.1));
        let (px, py) = (f64::from(pt.0 - dau.0), f64::from(pt.1 - dau.1));
        let d = (px * dy - py * dx).abs();
        let trong = px * f64::from(ket.0 - pt.0) + py * f64::from(ket.1 - pt.1);
        if d * d <= 0.5 * eps * (dx * dx + dy * dy) && dx != 0.0 && dy != 0.0 && trong >= 0.0 {
            con -= 1;
            dst[wpos] = ket;
            dau = ket;
            wpos = (wpos + 1) % dem;
            pt = doc(&mut pos, &dst);
            i += 2;
            continue;
        }
        dst[wpos] = pt;
        dau = pt;
        wpos = (wpos + 1) % dem;
        pt = ket;
        i += 1;
    }
    dst.truncate(con);
    dst
}

/// Diện tích giao của hai tứ giác lồi (`intersectConvexConvex`).
pub fn giao_loi(a: &Tu, b: &Tu) -> f64 {
    let cheo = |o: D2, p: D2, q: D2| (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0]);
    let chieu: f64 = (0..4).map(|i| b[i][0] * b[(i + 1) % 4][1] - b[i][1] * b[(i + 1) % 4][0]).sum();
    let k = if chieu < 0.0 { -1.0 } else { 1.0 };
    let mut p: Vec<D2> = a.to_vec();
    for i in 0..4 {
        let (c0, c1) = (b[i], b[(i + 1) % 4]);
        let mut ra = vec![];
        for j in 0..p.len() {
            let (s, e) = (p[j], p[(j + 1) % p.len()]);
            let (vs, ve) = (k * cheo(c0, c1, s), k * cheo(c0, c1, e));
            if vs >= 0.0 {
                ra.push(s);
            }
            if (vs > 0.0 && ve < 0.0) || (vs < 0.0 && ve > 0.0) {
                ra.push(cong(s, tru(e, s), vs / (vs - ve)));
            }
        }
        p = ra;
        if p.is_empty() {
            return 0.0;
        }
    }
    dien_tich(&p)
}

/// Giao điểm hai đường (điểm, hướng), None khi song song (`cccd._giao`).
pub fn giao_duong(o1: D2, d1: D2, o2: D2, d2: D2) -> Option<D2> {
    let c = d1[0] * d2[1] - d1[1] * d2[0];
    if c.abs() < 1e-6 {
        return None;
    }
    let t = ((o2[0] - o1[0]) * d2[1] - (o2[1] - o1[1]) * d2[0]) / c;
    Some(cong(o1, d1, t))
}

/// `cccd._xep_vong`: trên-trái, trên-phải, dưới-phải, dưới-trái.
pub fn xep_vong(g: &Tu) -> Tu {
    let c = tam(g);
    let mut v = g.map(|p| ((p[1] - c[1]).atan2(p[0] - c[0]), p));
    v.sort_by(|a, b| a.0.total_cmp(&b.0));
    let mut i0 = 0;
    for i in 1..4 {
        if v[i].1[0] + v[i].1[1] < v[i0].1[0] + v[i0].1[1] {
            i0 = i;
        }
    }
    [0, 1, 2, 3].map(|i| v[(i + i0) % 4].1)
}
