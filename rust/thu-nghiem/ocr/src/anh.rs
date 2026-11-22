//! Phép tính ảnh viết lại theo đúng số học của Pillow và OpenCV (u8, số nguyên dấu phẩy tĩnh), để mô hình nhận cùng điểm ảnh với bản
//! Python: thu nhỏ bicubic của Pillow, `cv2.resize` song tuyến, `cv2.warpPerspective` song bậc ba viền lặp.

use anyhow::{Result, ensure};

/// Ảnh 3 kênh u8 xen kẽ (RGB như `np.array(PIL)` — bản Python cũng đưa thẳng RGB vào RapidOCR).
#[derive(Clone)]
pub struct Anh {
    pub w: usize,
    pub h: usize,
    pub d: Vec<u8>,
}

impl Anh {
    pub fn moi(w: usize, h: usize, d: Vec<u8>) -> Result<Self> {
        ensure!(
            w > 0 && h > 0 && d.len() == w * h * 3,
            "cỡ ảnh {w}x{h} không khớp {} byte",
            d.len()
        );
        Ok(Self { w, h, d })
    }

    pub fn rgb(&self) -> Option<image::RgbImage> {
        image::RgbImage::from_raw(self.w as u32, self.h as u32, self.d.clone())
    }

    /// `np.rot90` (ngược chiều kim đồng hồ).
    pub fn xoay_90(&self) -> Self {
        let (w, h) = (self.h, self.w);
        let mut d = Vec::with_capacity(self.d.len());
        for y in 0..h {
            for x in 0..w {
                let i = (x * self.w + (self.w - 1 - y)) * 3;
                d.extend_from_slice(&self.d[i..i + 3]);
            }
        }
        Self { w, h, d }
    }

    pub fn xoay_180(&self) -> Self {
        let mut d = Vec::with_capacity(self.d.len());
        for p in self.d.as_chunks::<3>().0.iter().rev() {
            d.extend_from_slice(p);
        }
        Self {
            w: self.w,
            h: self.h,
            d,
        }
    }

    /// `cv2.copyMakeBorder` viền đen trên / dưới.
    pub fn dem_doc(&self, tren_duoi: usize) -> Self {
        let dem = vec![0u8; tren_duoi * self.w * 3];
        let mut d = dem.clone();
        d.extend_from_slice(&self.d);
        d.extend_from_slice(&dem);
        Self {
            w: self.w,
            h: self.h + 2 * tren_duoi,
            d,
        }
    }
}

/// Làm tròn nửa về số chẵn (`cvRound`, `round` của Python, `np.round`).
pub fn tron(v: f64) -> f64 {
    v.round_ties_even()
}

fn kep(v: i32) -> u8 {
    v.clamp(0, 255) as u8
}

// ---------------------------------------------------------------- Pillow

/// Cỡ `Image.thumbnail((canh, canh))` sẽ thu về.
pub fn co_thumbnail(w: usize, h: usize, canh: usize) -> (usize, usize) {
    if w <= canh && h <= canh {
        return (w, h);
    }
    let aspect = w as f64 / h as f64;
    let c = canh as f64;
    let chon = |so: f64, khoa: &dyn Fn(f64) -> f64| -> f64 {
        let (a, b) = (so.floor(), so.ceil());
        (if khoa(b) < khoa(a) { b } else { a }).max(1.0)
    };
    if 1.0 >= aspect {
        (chon(c * aspect, &|n| (aspect - n / c).abs()) as usize, canh)
    } else {
        let khoa = |n: f64| {
            if n == 0.0 {
                0.0
            } else {
                (aspect - c / n).abs()
            }
        };
        (canh, chon(c / aspect, &khoa) as usize)
    }
}

fn bicubic_pil(x: f64) -> f64 {
    const A: f64 = -0.5;
    let x = x.abs();
    if x < 1.0 {
        ((A + 2.0) * x - (A + 3.0)) * x * x + 1.0
    } else if x < 2.0 {
        (((x - 5.0) * x + 8.0) * x - 4.0) * A
    } else {
        0.0
    }
}

/// Hệ số một chiều của Pillow: mỗi điểm đích một (điểm nguồn đầu, hệ số dấu phẩy tĩnh 22 bit).
fn he_so_pil(vao: usize, ra: usize) -> Vec<(usize, Vec<i32>)> {
    let scale = vao as f64 / ra as f64;
    let fs = scale.max(1.0);
    let (support, ss) = (2.0 * fs, 1.0 / fs);
    (0..ra)
        .map(|xx| {
            let giua = (xx as f64 + 0.5) * scale;
            let dau = ((giua - support + 0.5) as i64).max(0);
            let cuoi = ((giua + support + 0.5) as i64).min(vao as i64);
            let mut k: Vec<f64> = (dau..cuoi)
                .map(|x| bicubic_pil((x as f64 - giua + 0.5) * ss))
                .collect();
            let tong: f64 = k.iter().sum();
            if tong != 0.0 {
                k.iter_mut().for_each(|v| *v /= tong);
            }
            let he = k
                .iter()
                .map(|v| (v * f64::from(1 << 22) + if *v < 0.0 { -0.5 } else { 0.5 }) as i32)
                .collect();
            (dau as usize, he)
        })
        .collect()
}

fn pil_ngang(a: &Anh, w: usize) -> Anh {
    if w == a.w {
        return a.clone();
    }
    let he = he_so_pil(a.w, w);
    let mut d = Vec::with_capacity(w * a.h * 3);
    for hang in a.d.chunks_exact(a.w * 3) {
        for (dau, k) in &he {
            let mut s = [1i32 << 21; 3];
            for (p, v) in hang[dau * 3..].as_chunks::<3>().0.iter().zip(k) {
                for c in 0..3 {
                    s[c] += v * i32::from(p[c]);
                }
            }
            d.extend(s.map(|s| kep(s >> 22)));
        }
    }
    Anh { w, h: a.h, d }
}

fn pil_doc(a: &Anh, h: usize) -> Anh {
    if h == a.h {
        return a.clone();
    }
    let dong = a.w * 3;
    let mut d = Vec::with_capacity(h * dong);
    let mut tong = vec![0i32; dong];
    for (dau, k) in &he_so_pil(a.h, h) {
        tong.fill(1 << 21);
        for (i, v) in k.iter().enumerate() {
            let hang = &a.d[(dau + i) * dong..(dau + i + 1) * dong];
            for (t, p) in tong.iter_mut().zip(hang) {
                *t += v * i32::from(*p);
            }
        }
        d.extend(tong.iter().map(|t| kep(t >> 22)));
    }
    Anh { w: a.w, h, d }
}

/// `Image.resize` BICUBIC của Pillow cho ảnh 8 bit: ngang rồi dọc; ảnh cao hơn 2 lần rộng thì dọc trước (đo trên Pillow 13).
pub fn resize_pil(a: &Anh, w: usize, h: usize) -> Anh {
    if a.h > 2 * a.w {
        pil_ngang(&pil_doc(a, h), w)
    } else {
        pil_doc(&pil_ngang(a, w), h)
    }
}

// ---------------------------------------------------------------- OpenCV

/// Mỗi điểm đích: hai điểm nguồn và hai hệ số 11 bit. Mép: chiều ngang OpenCV bỏ phần lẻ, chiều dọc giữ (kẹp hai hàng về cùng một hàng).
fn he_so_cv(vao: usize, ra: usize, ngang: bool) -> Vec<(usize, usize, i32, i32)> {
    let scale = 1.0 / (ra as f64 / vao as f64);
    let cuoi = vao as i64 - 1;
    (0..ra)
        .map(|d| {
            let f = ((d as f64 + 0.5) * scale - 0.5) as f32;
            let s = f.floor() as i64;
            let mut f = f - s as f32;
            if ngang && (s < 0 || s >= cuoi) {
                f = 0.0;
            }
            let he = |v: f32| tron(f64::from(v * 2048.0)) as i32;
            (
                s.clamp(0, cuoi) as usize,
                (s + 1).clamp(0, cuoi) as usize,
                he(1.0 - f),
                he(f),
            )
        })
        .collect()
}

/// `cv2.resize` INTER_LINEAR ảnh u8 (bảng 11 bit; thu đúng một nửa hai chiều thì OpenCV đổi sang INTER_AREA).
pub fn resize_cv(a: &Anh, w: usize, h: usize) -> Anh {
    if (w, h) == (a.w, a.h) {
        return a.clone();
    }
    let dong = a.w * 3;
    if w * 2 == a.w && h * 2 == a.h {
        let mut d = Vec::with_capacity(w * h * 3);
        for y in 0..h {
            let (t, u) = (
                &a.d[2 * y * dong..(2 * y + 1) * dong],
                &a.d[(2 * y + 1) * dong..(2 * y + 2) * dong],
            );
            for x in 0..w {
                for c in 0..3 {
                    let i = x * 6 + c;
                    let s = u32::from(t[i])
                        + u32::from(t[i + 3])
                        + u32::from(u[i])
                        + u32::from(u[i + 3]);
                    d.push(((s + 2) >> 2) as u8);
                }
            }
        }
        return Anh { w, h, d };
    }
    let (hx, hy) = (he_so_cv(a.w, w, true), he_so_cv(a.h, h, false));
    let ngang = |y: usize| -> Vec<i32> {
        let s = &a.d[y * dong..(y + 1) * dong];
        let mut ra = Vec::with_capacity(w * 3);
        for &(x0, x1, a0, a1) in &hx {
            for c in 0..3 {
                ra.push(i32::from(s[x0 * 3 + c]) * a0 + i32::from(s[x1 * 3 + c]) * a1);
            }
        }
        ra
    };
    let mut d = Vec::with_capacity(w * h * 3);
    let mut nho: [(usize, Vec<i32>); 2] = [(usize::MAX, vec![]), (usize::MAX, vec![])];
    for &(y0, y1, b0, b1) in &hy {
        if nho[0].0 != y0 {
            nho.swap(0, 1);
            if nho[0].0 != y0 {
                nho[0] = (y0, ngang(y0));
            }
        }
        if nho[1].0 != y1 {
            nho[1] = (y1, ngang(y1));
        }
        d.extend(
            nho[0].1.iter().zip(&nho[1].1).map(|(s0, s1)| {
                kep((((b0 * (s0 >> 4)) >> 16) + ((b1 * (s1 >> 4)) >> 16) + 2) >> 2)
            }),
        );
    }
    Anh { w, h, d }
}

fn cubic_cv(t: f32) -> [f32; 4] {
    const A: f32 = -0.75;
    let u = 1.0 - t;
    let c0 = ((A * (t + 1.0) - 5.0 * A) * (t + 1.0) + 8.0 * A) * (t + 1.0) - 4.0 * A;
    let c1 = ((A + 2.0) * t - (A + 3.0)) * t * t + 1.0;
    let c2 = ((A + 2.0) * u - (A + 3.0)) * u * u + 1.0;
    [c0, c1, c2, 1.0 - c0 - c1 - c2]
}

/// `cv2.warpPerspective(..., borderMode=BORDER_REPLICATE, flags=INTER_CUBIC)`; `m` là ma trận nguồn → đích. OpenCV 5 tính tọa độ lẻ
/// đúng (OpenCV 4 làm tròn tới 1/32 điểm ảnh, bảng hệ số 15 bit).
pub fn warp_cubic(a: &Anh, m: &[f64; 9], w: usize, h: usize) -> Option<Anh> {
    let n = crate::hinh::nghich_dao(m)?.map(|v| v as f32);
    let mut d = Vec::with_capacity(w * h * 3);
    let (mx, my) = (a.w as i64 - 1, a.h as i64 - 1);
    for y in 0..h {
        let yf = y as f32;
        let (bx, by, bw) = (n[1] * yf + n[2], n[4] * yf + n[5], n[7] * yf + n[8]);
        for x in 0..w {
            let xf = x as f32;
            let ww = n[6] * xf + bw;
            let (fx, fy) = ((n[0] * xf + bx) / ww, (n[3] * xf + by) / ww);
            let (ix, iy) = (fx.floor(), fy.floor());
            let (cx, cy) = (cubic_cv(fx - ix), cubic_cv(fy - iy));
            let (sx, sy) = (ix as i64 - 1, iy as i64 - 1);
            let mut tong = [0f32; 3];
            if sx >= 0 && sy >= 0 && sx + 3 <= mx && sy + 3 <= my {
                for (k, vy) in cy.iter().enumerate() {
                    let i = ((sy as usize + k) * a.w + sx as usize) * 3;
                    let mut t = [0f32; 3];
                    for (p, vx) in a.d[i..i + 12].as_chunks::<3>().0.iter().zip(&cx) {
                        for c in 0..3 {
                            t[c] += vx * f32::from(p[c]);
                        }
                    }
                    for c in 0..3 {
                        tong[c] += vy * t[c];
                    }
                }
            } else {
                for (k, vy) in (0i64..).zip(&cy) {
                    let hang = (sy + k).clamp(0, my) as usize * a.w;
                    for (k, vx) in (0i64..).zip(&cx) {
                        let i = (hang + (sx + k).clamp(0, mx) as usize) * 3;
                        for c in 0..3 {
                            tong[c] += vy * vx * f32::from(a.d[i + c]);
                        }
                    }
                }
            }
            d.extend(tong.map(|s| kep(s.round_ties_even() as i32)));
        }
    }
    Some(Anh { w, h, d })
}
