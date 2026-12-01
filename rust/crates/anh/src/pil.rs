//! Phép ảnh của Pillow dùng ở Tiếp nhận / Rà soát: mở ảnh + xoay EXIF, thu nhỏ (thumbnail BICUBIC, resize LANCZOS), nắn phối cảnh
//! (`may_chu/nan.py`), đo nét / sáng (`may_chu/anh.do_anh`), ghi JPEG. Ảnh giữ thứ tự RGB.

use std::f64::consts::PI;
use std::io::Cursor;

use image::{DynamicImage, ImageDecoder, ImageReader};

use crate::anh::{M8, Mat, phan_vi, tron};
use crate::da_giac::{Tu, dai, tru};

/// Giải nén JPEG / PNG, xoay theo EXIF, về RGB (`ImageOps.exif_transpose(...).convert('RGB')`). Bộ giải nén JPEG là của crate `image`
/// (`zune-jpeg`): khác libjpeg-turbo ở vài phần trăm điểm ảnh, lệch tới ±21 (rust/README.md mục *Ảnh*) — cầu Python nhận điểm ảnh do
/// libjpeg-turbo giải nén, không dùng hàm này.
pub fn mo(b: &[u8]) -> Result<M8, image::ImageError> {
    mo_toi_da(b, u64::MAX)
}

/// Như [`mo`] nhưng ảnh khai (rộng × cao trong phần đầu tệp) quá `toi_da_diem` điểm thì từ chối TRƯỚC khi giải nén — như
/// `may_chu.anh.kiem_diem_anh`: ảnh "bom giải nén" không làm tiến trình cấp phát hàng GB (cấp phát hỏng thì dừng cả tiến trình).
pub fn mo_toi_da(b: &[u8], toi_da_diem: u64) -> Result<M8, image::ImageError> {
    let mut d = ImageReader::new(Cursor::new(b)).with_guessed_format()?.into_decoder()?;
    let (w, h) = d.dimensions();
    if u64::from(w) * u64::from(h) > toi_da_diem {
        return Err(image::ImageError::Limits(image::error::LimitError::from_kind(
            image::error::LimitErrorKind::DimensionError,
        )));
    }
    let huong = d.orientation()?;
    let mut im = DynamicImage::from_decoder(d)?;
    im.apply_orientation(huong);
    let im = im.into_rgb8();
    Ok(Mat {
        w: im.width() as usize,
        h: im.height() as usize,
        c: 3,
        d: im.into_raw(),
    })
}

/// RGB ↔ BGR.
pub fn dao_kenh(mut a: M8) -> M8 {
    a.d.as_chunks_mut::<3>().0.iter_mut().for_each(|p| p.swap(0, 2));
    a
}

#[derive(Clone, Copy)]
pub enum Loc {
    Bicubic,
    Lanczos,
}

impl Loc {
    fn ban_kinh(self) -> f64 {
        match self {
            Self::Bicubic => 2.0,
            Self::Lanczos => 3.0,
        }
    }

    fn tinh(self, x: f64) -> f64 {
        match self {
            Self::Bicubic => {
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
            Self::Lanczos => {
                let sinc = |v: f64| if v == 0.0 { 1.0 } else { (v * PI).sin() / (v * PI) };
                if (-3.0..3.0).contains(&x) { sinc(x) * sinc(x / 3.0) } else { 0.0 }
            }
        }
    }
}

/// Hệ số một chiều: mỗi điểm đích (điểm nguồn đầu, hệ số dấu phẩy tĩnh 22 bit). `khung`: bề dài nguồn thật (lẻ khi đã `reduce`).
fn he_so(vao: usize, khung: f64, ra: usize, loc: Loc) -> Vec<(usize, Vec<i32>)> {
    let scale = khung / ra as f64;
    let fs = scale.max(1.0);
    let (bk, ss) = (loc.ban_kinh() * fs, 1.0 / fs);
    (0..ra)
        .map(|xx| {
            let giua = (xx as f64 + 0.5) * scale;
            let dau = ((giua - bk + 0.5) as i64).max(0);
            let cuoi = ((giua + bk + 0.5) as i64).min(vao as i64);
            let k: Vec<f64> = (dau..cuoi).map(|x| loc.tinh((x as f64 - giua + 0.5) * ss)).collect();
            let tong: f64 = k.iter().sum();
            let he = k
                .iter()
                .map(|v| {
                    let v = if tong != 0.0 { v / tong } else { *v };
                    (v * f64::from(1 << 22) + if v < 0.0 { -0.5 } else { 0.5 }) as i32
                })
                .collect();
            (dau as usize, he)
        })
        .collect()
}

fn ngang(a: &M8, khung: f64, w: usize, loc: Loc) -> M8 {
    if w == a.w && khung == a.w as f64 {
        return a.clone();
    }
    let c = a.c;
    let he = he_so(a.w, khung, w, loc);
    let mut d = Vec::with_capacity(w * a.h * c);
    for hang in a.d.chunks_exact(a.w * c) {
        for (dau, k) in &he {
            let mut s = [1i32 << 21; 3];
            for (p, v) in hang[dau * c..].chunks_exact(c).zip(k) {
                for (s, p) in s.iter_mut().zip(p) {
                    *s += v * i32::from(*p);
                }
            }
            d.extend(s[..c].iter().map(|s| (s >> 22).clamp(0, 255) as u8));
        }
    }
    Mat { w, h: a.h, c, d }
}

fn doc(a: &M8, khung: f64, h: usize, loc: Loc) -> M8 {
    if h == a.h && khung == a.h as f64 {
        return a.clone();
    }
    let dong = a.w * a.c;
    let mut d = Vec::with_capacity(h * dong);
    let mut tong = vec![0i32; dong];
    for (dau, k) in &he_so(a.h, khung, h, loc) {
        tong.fill(1 << 21);
        for (i, v) in k.iter().enumerate() {
            for (t, p) in tong.iter_mut().zip(&a.d[(dau + i) * dong..]) {
                *t += v * i32::from(*p);
            }
        }
        d.extend(tong.iter().map(|t| (t >> 22).clamp(0, 255) as u8));
    }
    Mat { h, d, ..*a }
}

fn resize_khung(a: &M8, (kw, kh): (f64, f64), w: usize, h: usize, loc: Loc) -> M8 {
    if a.h > 2 * a.w {
        ngang(&doc(a, kh, h, loc), kw, w, loc)
    } else {
        doc(&ngang(a, kw, w, loc), kh, h, loc)
    }
}

/// `Image.resize` của Pillow 13 (ảnh cao hơn 2 lần rộng thì lọc chiều dọc trước).
pub fn resize(a: &M8, w: usize, h: usize, loc: Loc) -> M8 {
    resize_khung(a, (a.w as f64, a.h as f64), w, h, loc)
}

/// `Image.reduce((fx, fy))`: trung bình ô, ô cuối có thể thiếu.
fn thu_o(a: &M8, fx: usize, fy: usize) -> M8 {
    let (w, h, c) = (a.w.div_ceil(fx), a.h.div_ceil(fy), a.c);
    let mut d = Vec::with_capacity(w * h * c);
    let mut tong = vec![0u32; w * c];
    for y in 0..h {
        tong.fill(0);
        let y1 = ((y + 1) * fy).min(a.h);
        for yy in y * fy..y1 {
            for (t, o) in tong.chunks_exact_mut(c).zip(a.hang(yy).chunks(fx * c)) {
                for p in o.chunks_exact(c) {
                    t.iter_mut().zip(p).for_each(|(t, v)| *t += u32::from(*v));
                }
            }
        }
        for (x, t) in tong.chunks_exact(c).enumerate() {
            let n = ((((x + 1) * fx).min(a.w) - x * fx) * (y1 - y * fy)) as u32;
            let he = ((1u64 << 32) / (256 * u64::from(n))) as u32;
            d.extend(t.iter().map(|v| ((v + n / 2).wrapping_mul(he) >> 24) as u8));
        }
    }
    Mat { w, h, c, d }
}

/// Cỡ `Image.thumbnail((canh, canh))`.
pub fn co_thumbnail(w: usize, h: usize, canh: usize) -> (usize, usize) {
    if w <= canh && h <= canh {
        return (w, h);
    }
    let ti = w as f64 / h as f64;
    let c = canh as f64;
    let chon = |so: f64, khoa: &dyn Fn(f64) -> f64| -> usize {
        let (a, b) = (so.floor(), so.ceil());
        (if khoa(b) < khoa(a) { b } else { a }).max(1.0) as usize
    };
    if 1.0 >= ti {
        (chon(c * ti, &|n| (ti - n / c).abs()), canh)
    } else {
        (canh, chon(c / ti, &|n| if n == 0.0 { 0.0 } else { (ti - c / n).abs() }))
    }
}

pub fn thumbnail(a: &M8, canh: usize) -> M8 {
    let (w, h) = co_thumbnail(a.w, a.h, canh);
    if (w, h) == (a.w, a.h) {
        return a.clone();
    }
    // reducing_gap = 2: thu quá 4 lần thì lấy trung bình ô trước
    let he = |v: usize, r: usize| ((v as f64 / r as f64 / 2.0) as usize).max(1);
    let (fx, fy) = (he(a.w, w), he(a.h, h));
    if fx > 1 || fy > 1 {
        let khung = (a.w as f64 / fx as f64, a.h as f64 / fy as f64);
        return resize_khung(&thu_o(a, fx, fy), khung, w, h, Loc::Bicubic);
    }
    resize(a, w, h, Loc::Bicubic)
}

/// Nghiệm hệ 8 ẩn (khử Gauss chọn trụ như LAPACK `gesv`).
fn giai_8(a: &mut [[f64; 9]; 8]) -> Option<[f64; 8]> {
    for c in 0..8 {
        let mut tru = c;
        for i in c + 1..8 {
            if a[i][c].abs() > a[tru][c].abs() {
                tru = i;
            }
        }
        if a[tru][c] == 0.0 {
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
    let mut x = [0f64; 8];
    for c in (0..8).rev() {
        let s: f64 = (c + 1..8).map(|j| a[c][j] * x[j]).sum();
        x[c] = (a[c][8] - s) / a[c][c];
    }
    Some(x)
}

/// `may_chu.nan.nan`: nắn theo 4 góc 0–1 (PERSPECTIVE, BICUBIC của Pillow: ngoài ảnh là đen, hết dòng thì lặp dòng trước).
pub fn nan(im: &M8, goc: &Tu) -> Option<M8> {
    let (w, h) = (im.w as f64, im.h as f64);
    let p = goc.map(|v| [v[0] * (w - 1.0), v[1] * (h - 1.0)]);
    let kc = |a: usize, b: usize| dai(tru(p[a], p[b]));
    let rong = tron(kc(0, 1).max(kc(3, 2))) as usize + 1;
    let cao = tron(kc(0, 3).max(kc(1, 2))) as usize + 1;
    if rong.min(cao) < 32 {
        return None;
    }
    let (rf, cf) = ((rong - 1) as f64, (cao - 1) as f64);
    let mut m = [[0f64; 9]; 8];
    for (i, (d, n)) in [[0.0, 0.0], [rf, 0.0], [rf, cf], [0.0, cf]].iter().zip(&p).enumerate() {
        let ([x, y], [u, v]) = (*d, *n);
        m[2 * i] = [x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y, u];
        m[2 * i + 1] = [0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y, v];
    }
    let a = giai_8(&mut m)?;
    let bac_ba = |v: [f64; 4], d: f64| {
        let p2 = -v[0] + v[2];
        let p3 = 2.0 * (v[0] - v[1]) + v[2] - v[3];
        let p4 = -v[0] + v[1] - v[2] + v[3];
        v[1] + d * (p2 + d * (p3 + d * p4))
    };
    let mut ra = M8::moi(rong, cao, 3);
    let cuoi = im.h as i64 - 1;
    // Kiểm chéo 23/11/2026: một luồng, từng kênh riêng thì chậm hơn Pillow ~35 % (trang quét 2.500 px ~300 ms) — nay ba kênh một lượt
    // và chia hàng cho tối đa 4 luồng; phép tính mỗi điểm ảnh giữ nguyên thứ tự nên kết quả không đổi.
    let dong_ra = |y: usize, dong: &mut [u8]| {
        for (x, o) in dong.as_chunks_mut::<3>().0.iter_mut().enumerate() {
            let (xo, yo) = (x as f64 + 0.5, y as f64 + 0.5);
            let mau = a[6] * xo + a[7] * yo + 1.0;
            let (xi, yi) = ((a[0] * xo + a[1] * yo + a[2]) / mau, (a[3] * xo + a[4] * yo + a[5]) / mau);
            if xi < 0.0 || xi >= w || yi < 0.0 || yi >= h {
                continue;
            }
            let (xi, yi) = (xi - 0.5, yi - 0.5);
            let (x0, y0) = (xi.floor(), yi.floor());
            let (dx, dy) = (xi - x0, yi - y0);
            let cot = [-1.0, 0.0, 1.0, 2.0].map(|k| (x0 + k).clamp(0.0, w - 1.0) as usize * 3);
            let y0 = y0 as i64;
            let hang = |yy: i64| {
                let s = im.hang(yy as usize);
                [0, 1, 2].map(|k| bac_ba(cot.map(|c| f64::from(s[c + k])), dx))
            };
            let mut v = [[0f64; 3]; 4];
            v[0] = hang((y0 - 1).clamp(0, cuoi));
            for j in 1..4 {
                let yy = y0 - 1 + j as i64;
                v[j] = if (0..=cuoi).contains(&yy) { hang(yy) } else { v[j - 1] };
            }
            for (k, o) in o.iter_mut().enumerate() {
                *o = bac_ba([v[0][k], v[1][k], v[2][k], v[3][k]], dy).clamp(0.0, 255.0) as u8;
            }
        }
    };
    let luong = std::thread::available_parallelism().map_or(1, |n| n.get()).clamp(1, 4);
    let moi_phan = cao.div_ceil(luong);
    std::thread::scope(|s| {
        for (i, phan) in ra.d.chunks_mut(moi_phan * rong * 3).enumerate() {
            s.spawn(move || {
                for (j, dong) in phan.chunks_exact_mut(rong * 3).enumerate() {
                    dong_ra(i * moi_phan + j, dong);
                }
            });
        }
    });
    Some(ra)
}

/// `convert('L')`.
pub fn xam_l(a: &M8) -> M8 {
    let d =
        a.d.as_chunks::<3>()
            .0
            .iter()
            .map(|p| ((u32::from(p[0]) * 19595 + u32::from(p[1]) * 38470 + u32::from(p[2]) * 7471 + 0x8000) >> 16) as u8)
            .collect();
    Mat { c: 1, d, ..*a }
}

/// `may_chu.anh.do_anh` → (nét, sáng).
pub fn do_anh(a: &M8) -> (f64, f64) {
    let x = thumbnail(&xam_l(a), 1200);
    let f: Vec<f32> = x.d.iter().map(|v| f32::from(*v)).collect();
    if x.h < 30 || x.w < 30 {
        return (0.0, f.iter().map(|v| f64::from(*v)).sum::<f64>() / f.len().max(1) as f64);
    }
    let (w, h) = (x.w - 2, x.h - 2);
    let mut lap = vec![0f32; w * h];
    for yy in 0..h {
        for xx in 0..w {
            let i = (yy + 1) * x.w + xx + 1;
            lap[yy * w + xx] = f[i - x.w] + f[i + x.w] + f[i - 1] + f[i + 1] - 4.0 * f[i];
        }
    }
    let mut o = vec![];
    for r in 0..6 {
        for c in 0..8 {
            let (mut s, mut s2, mut n) = (0f64, 0f64, 0f64);
            for yy in r * h / 6..(r + 1) * h / 6 {
                for v in &lap[yy * w + c * w / 8..yy * w + (c + 1) * w / 8] {
                    s += f64::from(*v);
                    s2 += f64::from(*v) * f64::from(*v);
                    n += 1.0;
                }
            }
            o.push((s2 / n - (s / n) * (s / n)) as f32);
        }
    }
    (phan_vi(&o, 90.0), phan_vi(&f, 90.0))
}
