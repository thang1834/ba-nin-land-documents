//! Dò đoạn thẳng LSD theo đúng trình tự của `cv2.createLineSegmentDetector()` (LSD_REFINE_STD, mọi tham số mặc định): thu 0,8, hướng
//! mức sáng, lớn vùng, khớp hình chữ nhật, siết dung sai, thu bán kính. Không có bước NFA (chỉ chạy ở mức ADV).

use std::f64::consts::PI;

use crate::anh::{M8, gauss, resize_chinh_xac};

const SCALE: f64 = 0.8;
const ANG_TH: f64 = 22.5;
const DENSITY_TH: f64 = 0.7;
const N_BINS: f64 = 1024.0;
const NOTDEF: f64 = -1024.0;
const RAD: f64 = PI / 180.0;

/// `cv::fastAtan2` (độ, 0–360).
pub fn atan2_nhanh(y: f32, x: f32) -> f32 {
    const D: f32 = (180.0 / PI) as f32;
    const P1: f32 = 0.999_787_84 * D;
    const P3: f32 = -0.325_808_4 * D;
    const P5: f32 = 0.155_578_65 * D;
    const P7: f32 = -0.044_326_555 * D;
    let (ax, ay) = (x.abs(), y.abs());
    let eps = f64::EPSILON as f32;
    let mut a = if ax >= ay {
        let c = ay / (ax + eps);
        let c2 = c * c;
        (((P7 * c2 + P5) * c2 + P3) * c2 + P1) * c
    } else {
        let c = ax / (ay + eps);
        let c2 = c * c;
        90.0 - (((P7 * c2 + P5) * c2 + P3) * c2 + P1) * c
    };
    if x < 0.0 {
        a = 180.0 - a;
    }
    if y < 0.0 {
        a = 360.0 - a;
    }
    a
}

#[derive(Clone, Copy)]
struct DiemVung {
    x: i32,
    y: i32,
    goc: f64,
    doc: f64,
}

#[derive(Clone, Copy, Default)]
struct Hcn {
    x1: f64,
    y1: f64,
    x2: f64,
    y2: f64,
    rong: f64,
}

fn kc2(x1: f64, y1: f64, x2: f64, y2: f64) -> f64 {
    (x2 - x1) * (x2 - x1) + (y2 - y1) * (y2 - y1)
}

fn kc(x1: f64, y1: f64, x2: f64, y2: f64) -> f64 {
    kc2(x1, y1, x2, y2).sqrt()
}

fn lech_dau(a: f64, b: f64) -> f64 {
    let mut d = a - b;
    while d <= -PI {
        d += 2.0 * PI;
    }
    while d > PI {
        d -= 2.0 * PI;
    }
    d
}

struct Lsd {
    w: i32,
    h: i32,
    goc: Vec<f64>,
    doc: Vec<f64>,
    dung: Vec<bool>,
}

impl Lsd {
    fn i(&self, x: i32, y: i32) -> usize {
        (y * self.w + x) as usize
    }

    fn cung_huong(a: f64, theta: f64, prec: f64) -> bool {
        if a == NOTDEF {
            return false;
        }
        let mut n = (theta - a).abs();
        if n > 1.5 * PI {
            n = (n - 2.0 * PI).abs();
        }
        n <= prec
    }

    fn diem(&self, x: i32, y: i32) -> DiemVung {
        let i = self.i(x, y);
        DiemVung {
            x,
            y,
            goc: self.goc[i],
            doc: self.doc[i],
        }
    }

    fn lon_vung(&mut self, x: i32, y: i32, vung: &mut Vec<DiemVung>, prec: f64) -> f64 {
        vung.clear();
        let hat = self.diem(x, y);
        vung.push(hat);
        let mut goc = hat.goc;
        let (mut sx, mut sy) = (goc.cos() as f32, goc.sin() as f32);
        let i = self.i(x, y);
        self.dung[i] = true;
        let mut k = 0;
        while k < vung.len() {
            let p = vung[k];
            for yy in (p.y - 1).max(0)..=(p.y + 1).min(self.h - 1) {
                for xx in (p.x - 1).max(0)..=(p.x + 1).min(self.w - 1) {
                    let i = self.i(xx, yy);
                    if !self.dung[i] && Self::cung_huong(self.goc[i], goc, prec) {
                        self.dung[i] = true;
                        let d = self.diem(xx, yy);
                        vung.push(d);
                        let g = d.goc as f32;
                        sx += g.cos();
                        sy += g.sin();
                        goc = f64::from(atan2_nhanh(sy, sx)) * RAD;
                    }
                }
            }
            k += 1;
        }
        goc
    }

    fn hinh_chu_nhat(vung: &[DiemVung], goc: f64, prec: f64) -> Hcn {
        let (mut x, mut y, mut tong) = (0.0, 0.0, 0.0);
        for p in vung {
            x += f64::from(p.x) * p.doc;
            y += f64::from(p.y) * p.doc;
            tong += p.doc;
        }
        x /= tong;
        y /= tong;
        let (mut ixx, mut iyy, mut ixy) = (0.0, 0.0, 0.0);
        for p in vung {
            let (dx, dy) = (f64::from(p.x) - x, f64::from(p.y) - y);
            ixx += dy * dy * p.doc;
            iyy += dx * dx * p.doc;
            ixy -= dx * dy * p.doc;
        }
        let lambda = 0.5 * (ixx + iyy - ((ixx - iyy) * (ixx - iyy) + 4.0 * ixy * ixy).sqrt());
        let theta = if ixx.abs() > iyy.abs() {
            atan2_nhanh((lambda - ixx) as f32, ixy as f32)
        } else {
            atan2_nhanh(ixy as f32, (lambda - iyy) as f32)
        };
        let mut theta = f64::from(theta) * RAD;
        if lech_dau(theta, goc).abs() > prec {
            theta += PI;
        }
        let (dx, dy) = (theta.cos(), theta.sin());
        let (mut l0, mut l1, mut w0, mut w1) = (0.0, 0.0, 0.0, 0.0);
        for p in vung {
            let (rx, ry) = (f64::from(p.x) - x, f64::from(p.y) - y);
            let l = rx * dx + ry * dy;
            let w = -rx * dy + ry * dx;
            if l > l1 {
                l1 = l;
            } else if l < l0 {
                l0 = l;
            }
            if w > w1 {
                w1 = w;
            } else if w < w0 {
                w0 = w;
            }
        }
        let rong: f64 = w1 - w0;
        Hcn {
            x1: x + l0 * dx,
            y1: y + l0 * dy,
            x2: x + l1 * dx,
            y2: y + l1 * dy,
            rong: rong.max(1.0),
        }
    }

    fn mat_do(vung: &[DiemVung], r: &Hcn) -> f64 {
        vung.len() as f64 / (kc(r.x1, r.y1, r.x2, r.y2) * r.rong)
    }

    fn siet(&mut self, vung: &mut Vec<DiemVung>, prec: f64, r: &mut Hcn) -> bool {
        if Self::mat_do(vung, r) >= DENSITY_TH {
            return true;
        }
        let (xc, yc) = (f64::from(vung[0].x), f64::from(vung[0].y));
        let goc_c = vung[0].goc;
        let (mut tong, mut tong2, mut n) = (0.0, 0.0, 0u32);
        for p in vung.iter() {
            let i = self.i(p.x, p.y);
            self.dung[i] = false;
            if kc(xc, yc, f64::from(p.x), f64::from(p.y)) < r.rong {
                let d = lech_dau(p.goc, goc_c);
                tong += d;
                tong2 += d * d;
                n += 1;
            }
        }
        let n = f64::from(n);
        let tb = tong / n;
        let tau = 2.0 * ((tong2 - 2.0 * tb * tong) / n + tb * tb).sqrt();
        let goc = self.lon_vung(vung[0].x, vung[0].y, vung, tau);
        if vung.len() < 2 {
            return false;
        }
        *r = Self::hinh_chu_nhat(vung, goc, prec);
        if Self::mat_do(vung, r) >= DENSITY_TH {
            return true;
        }
        // thu bán kính
        let (xc, yc) = (f64::from(vung[0].x), f64::from(vung[0].y));
        let mut bk = kc2(xc, yc, r.x1, r.y1).max(kc2(xc, yc, r.x2, r.y2));
        while Self::mat_do(vung, r) < DENSITY_TH {
            bk *= 0.75 * 0.75;
            let mut k = 0;
            while k < vung.len() {
                let p = vung[k];
                if kc2(xc, yc, f64::from(p.x), f64::from(p.y)) > bk {
                    let i = self.i(p.x, p.y);
                    self.dung[i] = false;
                    vung.swap_remove(k);
                } else {
                    k += 1;
                }
            }
            if vung.len() < 2 {
                return false;
            }
            *r = Self::hinh_chu_nhat(vung, goc, prec);
        }
        true
    }
}

/// Ảnh xám → đoạn thẳng (x1, y1, x2, y2).
pub fn do_doan(xam: &M8) -> Vec<[f32; 4]> {
    let prec = PI * ANG_TH / 180.0;
    let p = ANG_TH / 180.0;
    let rho = 2.0 / prec.sin();
    let sigma: f64 = 0.6 / SCALE;
    let r = (sigma * (2.0 * 3.0 * 10f64.ln()).sqrt()).ceil() as usize;
    let a = resize_chinh_xac(&gauss(xam, 1 + 2 * r, sigma), SCALE);
    let (w, h) = (a.w, a.h);
    if w < 2 || h < 2 {
        return vec![];
    }
    let mut l = Lsd {
        w: w as i32,
        h: h as i32,
        goc: vec![NOTDEF; w * h],
        doc: vec![0.0; w * h],
        dung: vec![false; w * h],
    };
    let mut lon = -1f64;
    for y in 0..h - 1 {
        let (s, d) = (a.hang(y), a.hang(y + 1));
        for x in 0..w - 1 {
            let da = i32::from(d[x + 1]) - i32::from(s[x]);
            let bc = i32::from(s[x + 1]) - i32::from(d[x]);
            let (gx, gy) = (da + bc, da - bc);
            let n = (f64::from(gx * gx + gy * gy) / 4.0).sqrt();
            let i = y * w + x;
            l.doc[i] = n;
            if n > rho {
                l.goc[i] = f64::from(atan2_nhanh(gx as f32, -gy as f32)) * RAD;
                lon = lon.max(n);
            }
        }
    }
    let he = if lon > 0.0 { (N_BINS - 1.0) / lon } else { 0.0 };
    let mut thu_tu: Vec<(u32, i32)> = Vec::with_capacity(w * h);
    for y in 0..h - 1 {
        for x in 0..w - 1 {
            let i = y * w + x;
            thu_tu.push((i as u32, (l.doc[i] * he) as i32));
        }
    }
    // điểm cùng mức dốc giữ thứ tự quét ảnh: kết quả trùng OpenCV 5 (bản cũ gọi std::sort, thứ tự tùy thư viện chuẩn C++)
    thu_tu.sort_by_key(|v| std::cmp::Reverse(v.1));
    let log_nt = 5.0 * ((w as f64).log10() + (h as f64).log10()) / 2.0 + 11f64.log10();
    let it_nhat = (-log_nt / p.log10()) as usize;
    let mut ra = vec![];
    let mut vung = vec![];
    for &(i, _) in &thu_tu {
        let i = i as usize;
        if l.dung[i] || l.goc[i] == NOTDEF {
            continue;
        }
        let goc = l.lon_vung((i % w) as i32, (i / w) as i32, &mut vung, prec);
        if vung.len() < it_nhat {
            continue;
        }
        let mut hcn = Lsd::hinh_chu_nhat(&vung, goc, prec);
        if !l.siet(&mut vung, prec, &mut hcn) {
            continue;
        }
        ra.push([hcn.x1, hcn.y1, hcn.x2, hcn.y2].map(|v| ((v + 0.5) / SCALE) as f32));
    }
    ra
}
