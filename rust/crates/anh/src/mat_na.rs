//! Mặt nạ: ngưỡng, cạnh Canny, hình thái (trên mặt nạ gói bit), đường viền, vùng liền.

use crate::anh::{M8, MF, Mat, Vien, chi_so, loc_tach, nhan_gauss, tron, u8_tu};

/// Ngưỡng Otsu của `threshold(THRESH_OTSU)`.
pub fn otsu(d: &[u8]) -> f64 {
    let mut h = [0u64; 256];
    d.iter().for_each(|v| h[*v as usize] += 1);
    let he = 1.0 / d.len() as f64;
    let mu: f64 = h.iter().enumerate().map(|(i, v)| i as f64 * *v as f64).sum::<f64>() * he;
    let (mut mu1, mut q1, mut lon, mut kq) = (0f64, 0f64, 0f64, 0f64);
    let eps = f64::from(f32::EPSILON);
    for (i, v) in h.iter().enumerate() {
        let p = *v as f64 * he;
        mu1 *= q1;
        q1 += p;
        let q2 = 1.0 - q1;
        if q1.min(q2) < eps || q1.max(q2) > 1.0 - eps {
            continue;
        }
        mu1 = (mu1 + i as f64 * p) / q1;
        let mu2 = (mu - q1 * mu1) / q2;
        let s = q1 * q2 * (mu1 - mu2) * (mu1 - mu2);
        if s > lon {
            lon = s;
            kq = i as f64;
        }
    }
    kq
}

/// `Canny` L1, Sobel 3 × 3, trả mặt nạ 0 / 255.
pub fn canny(a: &M8, thap: i32, cao: i32) -> M8 {
    let (w, h) = (a.w, a.h);
    let (mut dx, mut dy) = (vec![0i16; w * h], vec![0i16; w * h]);
    for y in 0..h {
        let (t, s, d) = (
            a.hang(chi_so(y as i64 - 1, h, Vien::Lap)),
            a.hang(y),
            a.hang(chi_so(y as i64 + 1, h, Vien::Lap)),
        );
        for x in 0..w {
            let (l, r) = (x.saturating_sub(1), (x + 1).min(w - 1));
            let g = |v: &[u8], i: usize| i16::from(v[i]);
            dx[y * w + x] = g(t, r) - g(t, l) + 2 * (g(s, r) - g(s, l)) + g(d, r) - g(d, l);
            dy[y * w + x] = g(d, l) + 2 * g(d, x) + g(d, r) - g(t, l) - 2 * g(t, x) - g(t, r);
        }
    }
    let rong = w + 2;
    let mut mag = vec![0i32; rong * (h + 2)];
    for y in 0..h {
        for x in 0..w {
            let i = y * w + x;
            mag[(y + 1) * rong + x + 1] = i32::from(dx[i].abs()) + i32::from(dy[i].abs());
        }
    }
    let mut ra = M8::moi(w, h, 1);
    let mut ngan: Vec<usize> = vec![];
    let mut ung = vec![false; w * h];
    for y in 0..h {
        for x in 0..w {
            let i = y * w + x;
            let j = (y + 1) * rong + x + 1;
            let m = mag[j];
            if m <= thap {
                continue;
            }
            let (xs, ys) = (i64::from(dx[i]), i64::from(dy[i]));
            let (ax, ay) = (xs.abs(), ys.abs() << 15);
            let tg22 = ax * 13573;
            let giu = if ay < tg22 {
                m > mag[j - 1] && m >= mag[j + 1]
            } else if ay > tg22 + (ax << 16) {
                m > mag[j - rong] && m >= mag[j + rong]
            } else if (xs ^ ys) < 0 {
                m > mag[j - rong + 1] && m > mag[j + rong - 1]
            } else {
                m > mag[j - rong - 1] && m > mag[j + rong + 1]
            };
            if giu {
                if m > cao {
                    ra.d[i] = 255;
                    ngan.push(i);
                } else {
                    ung[i] = true;
                }
            }
        }
    }
    while let Some(i) = ngan.pop() {
        let (x, y) = (i % w, i / w);
        for yy in y.saturating_sub(1)..=(y + 1).min(h - 1) {
            for xx in x.saturating_sub(1)..=(x + 1).min(w - 1) {
                let k = yy * w + xx;
                if ung[k] {
                    ung[k] = false;
                    ra.d[k] = 255;
                    ngan.push(k);
                }
            }
        }
    }
    ra
}

// ---------------------------------------------------------------- hình thái

/// Nhân hình thái: mỗi dòng (số điểm bên trái, bên phải điểm neo).
pub type Nhan = Vec<(usize, usize)>;

/// Mặt nạ nhị phân gói 64 điểm / từ: mọi phép hình thái của dự án đều trên mặt nạ 0 / 255.
#[derive(Clone)]
pub struct Bit {
    pub w: usize,
    pub h: usize,
    tu: usize,
    d: Vec<u64>,
}

impl Bit {
    pub fn tu_ham(w: usize, h: usize, f: impl Fn(usize) -> bool) -> Self {
        let tu = w.div_ceil(64);
        let mut d = vec![0u64; tu * h];
        for y in 0..h {
            for x in 0..w {
                d[y * tu + x / 64] |= u64::from(f(y * w + x)) << (x % 64);
            }
        }
        Self { w, h, tu, d }
    }

    pub fn tu_u8(m: &M8) -> Self {
        Self::tu_ham(m.w, m.h, |i| m.d[i] > 0)
    }

    pub fn ra_u8(&self) -> M8 {
        let mut m = M8::moi(self.w, self.h, 1);
        for y in 0..self.h {
            for (x, o) in m.hang_mut(y).iter_mut().enumerate() {
                *o = if self.d[y * self.tu + x / 64] >> (x % 64) & 1 == 1 {
                    255
                } else {
                    0
                };
            }
        }
        m
    }

    fn mat_na_cuoi(&self) -> u64 {
        match self.w % 64 {
            0 => u64::MAX,
            du => (1 << du) - 1,
        }
    }

    fn dao(&self) -> Self {
        let cuoi = self.mat_na_cuoi();
        let mut r = self.clone();
        for hang in r.d.chunks_exact_mut(self.tu) {
            hang.iter_mut().for_each(|v| *v = !*v);
            hang[self.tu - 1] &= cuoi;
        }
        r
    }

    /// Hàng dịch sang phải (x tăng) `k` điểm, phần hở là 0.
    fn dich_phai(s: &[u64], k: usize, ra: &mut [u64]) {
        let (tu, bit) = (k / 64, k % 64);
        for i in 0..s.len() {
            let mut v = 0;
            if i >= tu {
                v = s[i - tu] << bit;
                if bit > 0 && i > tu {
                    v |= s[i - tu - 1] >> (64 - bit);
                }
            }
            ra[i] = v;
        }
    }

    fn dich_trai(s: &[u64], k: usize, ra: &mut [u64]) {
        let (tu, bit) = (k / 64, k % 64);
        for i in 0..s.len() {
            let mut v = 0;
            if i + tu < s.len() {
                v = s[i + tu] >> bit;
                if bit > 0 && i + tu + 1 < s.len() {
                    v |= s[i + tu + 1] << (64 - bit);
                }
            }
            ra[i] = v;
        }
    }

    /// Mỗi điểm = có điểm nào trong [x − trái, x + phải].
    fn gian_ngang(&self, trai: usize, phai: usize) -> Self {
        let cuoi = self.mat_na_cuoi();
        let mut r = self.clone();
        let mut t = vec![0u64; self.tu];
        for hang in r.d.chunks_exact_mut(self.tu) {
            for (n, dich) in [(trai, Self::dich_phai as fn(&[u64], usize, &mut [u64])), (phai, Self::dich_trai)] {
                let mut da = 0;
                while da < n {
                    let k = (da + 1).min(n - da);
                    dich(hang, k, &mut t);
                    hang.iter_mut().zip(&t).for_each(|(a, b)| *a |= b);
                    da += k;
                }
            }
            hang[self.tu - 1] &= cuoi;
        }
        r
    }

    /// `dilate`; ngoài ảnh coi như 0.
    pub fn gian(&self, nhan: &Nhan) -> Self {
        let r = nhan.len() as i64 / 2;
        let mut ra = Self {
            d: vec![0; self.d.len()],
            ..*self
        };
        let mut cac = nhan.clone();
        cac.sort_unstable();
        cac.dedup();
        for rong in cac {
            let g = self.gian_ngang(rong.0, rong.1);
            for (k, _) in nhan.iter().enumerate().filter(|(_, v)| **v == rong) {
                let lech = k as i64 - r;
                for y in 0.max(-lech)..(self.h as i64).min(self.h as i64 - lech) {
                    let (o, s) = (y as usize * self.tu, (y + lech) as usize * self.tu);
                    for i in 0..self.tu {
                        ra.d[o + i] |= g.d[s + i];
                    }
                }
            }
        }
        ra
    }

    /// `erode`; ngoài ảnh coi như có (giá trị viền mặc định của OpenCV).
    pub fn co(&self, nhan: &Nhan) -> Self {
        self.dao().gian(nhan).dao()
    }

    pub fn dong(&self, nhan: &Nhan) -> Self {
        self.gian(nhan).co(nhan)
    }

    pub fn mo(&self, nhan: &Nhan) -> Self {
        self.co(nhan).gian(nhan)
    }
}

/// Nhân chữ nhật rộng × cao (neo ở giữa, bề rộng chẵn thì lệch trái như OpenCV).
pub fn nhan_chu_nhat(rong: usize, cao: usize) -> Nhan {
    vec![(rong / 2, rong - 1 - rong / 2); cao]
}

/// `getStructuringElement(MORPH_ELLIPSE, (n, n))`, n lẻ ≥ 3.
pub fn nhan_elip(n: usize) -> Nhan {
    let r = (n / 2) as i64;
    let nguoc = 1.0 / (r * r) as f64;
    (-r..=r)
        .map(|dy| {
            let n = tron(r as f64 * (((r * r - dy * dy) as f64) * nguoc).sqrt()) as usize;
            (n, n)
        })
        .collect()
}

/// `adaptiveThreshold(MEAN_C, n, c)`; nghich = `THRESH_BINARY_INV`.
pub fn nguong_tb(a: &M8, n: usize, c: i32, nghich: bool) -> Bit {
    let r = (n / 2) as i64;
    let mut cot = vec![0u32; a.w];
    for i in -r..=r {
        for (t, v) in cot.iter_mut().zip(a.hang(chi_so(i, a.h, Vien::Lap))) {
            *t += u32::from(*v);
        }
    }
    let he = 1.0 / (n * n) as f64;
    let mut tb = vec![0u8; a.w * a.h];
    for y in 0..a.h {
        let mut t: u32 = (-r..=r).map(|i| cot[chi_so(i, a.w, Vien::Lap)]).sum();
        for x in 0..a.w {
            tb[y * a.w + x] = tron(f64::from(t) * he) as u8;
            t = t + cot[chi_so(x as i64 + r + 1, a.w, Vien::Lap)] - cot[chi_so(x as i64 - r, a.w, Vien::Lap)];
        }
        let (bo, them) = (
            a.hang(chi_so(y as i64 - r, a.h, Vien::Lap)),
            a.hang(chi_so(y as i64 + r + 1, a.h, Vien::Lap)),
        );
        for x in 0..a.w {
            cot[x] = cot[x] + u32::from(them[x]) - u32::from(bo[x]);
        }
    }
    Bit::tu_ham(a.w, a.h, |i| (i32::from(a.d[i]) - i32::from(tb[i]) > -c) != nghich)
}

/// `adaptiveThreshold(GAUSSIAN_C, BINARY, n, c)`.
pub fn nguong_gauss(a: &M8, n: usize, c: i32) -> M8 {
    let f = MF {
        w: a.w,
        h: a.h,
        c: 1,
        d: a.d.iter().map(|v| f32::from(*v)).collect(),
    };
    let k: Vec<f32> = nhan_gauss(n, 0.0).iter().map(|v| *v as f32).collect();
    let tb = loc_tach(&f, &k, Vien::Lap);
    let d =
        a.d.iter()
            .zip(&tb.d)
            .map(|(v, t)| if i32::from(*v) - i32::from(u8_tu(*t)) > -c { 255 } else { 0 })
            .collect();
    Mat { w: a.w, h: a.h, c: 1, d }
}

// ---------------------------------------------------------------- đường viền, vùng liền

pub type DiemN = (i32, i32);

/// `findContours(RETR_EXTERNAL, CHAIN_APPROX_SIMPLE)`: đường viền ngoài của từng vùng 8-liền không nằm trong lỗ của vùng khác, thứ tự
/// như OpenCV (vùng gặp sau cùng đứng trước).
pub fn vien_ngoai(m: &M8) -> Vec<Vec<DiemN>> {
    // đệm một vòng 0 như OpenCV. nhãn: 0 nền, 1 chưa đi qua, 2 đã đi qua, −2 đã đi qua và bên phải là nền
    let w = m.w + 2;
    let mut a = vec![0i8; w * (m.h + 2)];
    for y in 0..m.h {
        for (o, v) in a[(y + 1) * w + 1..].iter_mut().zip(m.hang(y)) {
            *o = i8::from(*v > 0);
        }
    }
    let iw = w as isize;
    // mã Freeman: 0 phải, 1 phải-trên, 2 trên, 3 trái-trên, 4 trái, 5 trái-dưới, 6 dưới, 7 phải-dưới
    let buoc: [isize; 8] = [1, 1 - iw, -iw, -1 - iw, -1, iw - 1, iw, iw + 1];
    const DX: [i32; 8] = [1, 1, 0, -1, -1, -1, 0, 1];
    const DY: [i32; 8] = [0, -1, -1, -1, 0, 1, 1, 1];
    let mut ra = vec![];
    for y in 1..=m.h {
        // viền gần nhất đã gặp trên dòng: đang ở trong một vùng (viền ngoài) hay không
        let mut trong = false;
        let mut x = 1;
        let mut truoc = 0i8;
        while x <= m.w {
            let i = y * w + x;
            let p = a[i];
            if p == truoc {
                x += 1;
                continue;
            }
            if truoc == 0 && p == 1 && !trong {
                // viền ngoài mới
                let dau = i as isize;
                let mut s = 4usize;
                let mut i1;
                loop {
                    s = (s + 7) & 7;
                    i1 = dau + buoc[s];
                    if a[i1 as usize] != 0 || s == 4 {
                        break;
                    }
                }
                let mut c: Vec<DiemN> = vec![];
                let (mut px, mut py) = (x as i32 - 1, y as i32 - 1);
                if s == 4 {
                    a[i] = -2;
                    c.push((px, py));
                } else {
                    let mut i3 = dau;
                    let mut s_truoc = s ^ 4;
                    loop {
                        let s_cuoi = s;
                        let mut i4;
                        loop {
                            s = (s + 1) & 15;
                            i4 = i3 + buoc[s & 7];
                            if a[i4 as usize] != 0 {
                                break;
                            }
                        }
                        s &= 7;
                        // phía phải (hướng 0) đã xét và là nền
                        if s != 0 && s - 1 < s_cuoi {
                            a[i3 as usize] = -2;
                        } else if a[i3 as usize] == 1 {
                            a[i3 as usize] = 2;
                        }
                        if s != s_truoc {
                            c.push((px, py));
                            s_truoc = s;
                        }
                        px += DX[s];
                        py += DY[s];
                        if i4 == dau && i3 == i1 {
                            break;
                        }
                        i3 = i4;
                        s = (s + 4) & 7;
                    }
                }
                ra.push(c);
            }
            let q = a[i];
            if q != 0 && q != 1 {
                trong = q > 0;
            }
            truoc = q;
            x += 1;
        }
    }
    ra.reverse();
    ra
}

/// `connectedComponentsWithStats` (8-liền): mỗi vùng (x, y, rộng, cao) của hình bao.
pub fn vung_lien(m: &M8) -> Vec<(usize, usize, usize, usize)> {
    let mut da = vec![false; m.d.len()];
    let mut ra = vec![];
    let mut ngan = vec![];
    for i in 0..m.d.len() {
        if m.d[i] == 0 || da[i] {
            continue;
        }
        da[i] = true;
        ngan.push(i);
        let (mut x0, mut x1, mut y0, mut y1) = (m.w, 0, m.h, 0);
        while let Some(k) = ngan.pop() {
            let (x, y) = (k % m.w, k / m.w);
            (x0, x1, y0, y1) = (x0.min(x), x1.max(x), y0.min(y), y1.max(y));
            for yy in y.saturating_sub(1)..=(y + 1).min(m.h - 1) {
                for xx in x.saturating_sub(1)..=(x + 1).min(m.w - 1) {
                    let j = yy * m.w + xx;
                    if m.d[j] != 0 && !da[j] {
                        da[j] = true;
                        ngan.push(j);
                    }
                }
            }
        }
        ra.push((x0, y0, x1 - x0 + 1, y1 - y0 + 1));
    }
    ra
}
