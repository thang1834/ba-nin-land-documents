//! Phép tính điểm ảnh viết lại theo đúng số học của OpenCV 5 (u8 dấu phẩy tĩnh, f32 theo đúng thứ tự phép tính): đổi màu, làm mờ,
//! đổi cỡ, nắn phối cảnh. Mỗi hàm ghi tên hàm OpenCV tương ứng; `kiem_phep.py` so từng hàm với OpenCV.

/// Ảnh xen kẽ kênh. u8: BGR như `cv2.imdecode`, hay 1 kênh.
#[derive(Clone, Debug, PartialEq)]
pub struct Mat<T> {
    pub w: usize,
    pub h: usize,
    pub c: usize,
    pub d: Vec<T>,
}

pub type M8 = Mat<u8>;
pub type MF = Mat<f32>;

/// Cách lấy điểm ngoài ảnh (`cv2.BORDER_REPLICATE`, `BORDER_REFLECT_101`).
#[derive(Clone, Copy, PartialEq)]
pub enum Vien {
    Lap,
    Guong,
}

/// Chỉ số trong ảnh của vị trí `i` (có thể âm hay quá `n`).
pub fn chi_so(i: i64, n: usize, v: Vien) -> usize {
    let n = n as i64;
    let k = match v {
        Vien::Lap => i.clamp(0, n - 1),
        Vien::Guong if n == 1 => 0,
        Vien::Guong => {
            let mut i = i;
            while i < 0 || i >= n {
                i = if i < 0 { -i } else { 2 * n - 2 - i };
            }
            i
        }
    };
    k as usize
}

/// Làm tròn nửa về số chẵn (`cvRound`, `np.rint`, `round` của Python).
pub fn tron(v: f64) -> i64 {
    v.round_ties_even() as i64
}

pub fn u8_tu(v: f32) -> u8 {
    v.round_ties_even().clamp(0.0, 255.0) as u8
}

impl<T: Copy + Default> Mat<T> {
    pub fn moi(w: usize, h: usize, c: usize) -> Self {
        Self {
            w,
            h,
            c,
            d: vec![T::default(); w * h * c],
        }
    }

    pub fn hang(&self, y: usize) -> &[T] {
        &self.d[y * self.w * self.c..(y + 1) * self.w * self.c]
    }

    pub fn hang_mut(&mut self, y: usize) -> &mut [T] {
        let n = self.w * self.c;
        &mut self.d[y * n..(y + 1) * n]
    }

    pub fn lay3(&self, x: usize, y: usize) -> [T; 3] {
        let i = (y * self.w + x) * 3;
        [self.d[i], self.d[i + 1], self.d[i + 2]]
    }

    pub fn cat(&self, x0: usize, y0: usize, x1: usize, y1: usize) -> Self {
        let mut d = Vec::with_capacity((x1 - x0) * (y1 - y0) * self.c);
        for y in y0..y1 {
            d.extend_from_slice(&self.hang(y)[x0 * self.c..x1 * self.c]);
        }
        Self {
            w: x1 - x0,
            h: y1 - y0,
            c: self.c,
            d,
        }
    }

    /// Xoay 90° ngược chiều kim đồng hồ (`cv2.ROTATE_90_COUNTERCLOCKWISE`).
    pub fn xoay_90_nguoc(&self) -> Self {
        let mut ra = Self::moi(self.h, self.w, self.c);
        let c = self.c;
        for y in 0..ra.h {
            for x in 0..ra.w {
                let (i, j) = ((x * self.w + self.w - 1 - y) * c, (y * ra.w + x) * c);
                ra.d[j..j + c].copy_from_slice(&self.d[i..i + c]);
            }
        }
        ra
    }
}

// ---------------------------------------------------------------- đổi màu

/// `cvtColor(BGR2GRAY)`.
pub fn xam(a: &M8) -> M8 {
    let d =
        a.d.as_chunks::<3>()
            .0
            .iter()
            .map(|p| ((u32::from(p[0]) * 3735 + u32::from(p[1]) * 19235 + u32::from(p[2]) * 9798 + (1 << 14)) >> 15) as u8)
            .collect();
    Mat { w: a.w, h: a.h, c: 1, d }
}

struct BangLab {
    gamma: [i32; 256],
    can: Vec<i32>,
    he: [i32; 9],
}

fn bang_lab() -> &'static BangLab {
    static B: std::sync::OnceLock<BangLab> = std::sync::OnceLock::new();
    B.get_or_init(|| {
        let mut gamma = [0; 256];
        for (i, g) in gamma.iter_mut().enumerate() {
            let x = i as f64 / 255.0;
            let y = if x <= 0.04045 { x / 12.92 } else { ((x + 0.055) / 1.055).powf(2.4) };
            *g = (255.0 * 8.0 * y).round_ties_even() as i32;
        }
        let can = (0..3072)
            .map(|i| {
                let x = f64::from(i) / 2040.0;
                let y = if x < 216.0 / 24389.0 {
                    x * (841.0 / 108.0) + 16.0 / 116.0
                } else {
                    x.cbrt()
                };
                (32768.0 * (y as f32)).round_ties_even() as i32
            })
            .collect();
        // sRGB → XYZ D65, chia điểm trắng; cột theo R, G, B
        const XYZ: [f64; 9] = [
            0.412453, 0.357580, 0.180423, //
            0.212671, 0.715160, 0.072169, //
            0.019334, 0.119193, 0.950227,
        ];
        const TRANG: [f64; 3] = [0.950456, 1.0, 1.088754];
        let mut he = [0; 9];
        for (i, v) in he.iter_mut().enumerate() {
            *v = tron(4096.0 * XYZ[i] / TRANG[i / 3]) as i32;
        }
        BangLab { gamma, can, he }
    })
}

/// `cvtColor(BGR2LAB)` u8 (L, a, b thang 0–255), trả f32 như `.astype('float32')`.
pub fn lab(a: &M8) -> MF {
    let b = bang_lab();
    let h = &b.he;
    let mut d = Vec::with_capacity(a.d.len());
    for p in a.d.as_chunks::<3>().0 {
        let (bl, g, r) = (b.gamma[p[0] as usize], b.gamma[p[1] as usize], b.gamma[p[2] as usize]);
        let f = |k: usize| b.can[((r * h[k] + g * h[k + 1] + bl * h[k + 2] + 2048) >> 12) as usize];
        let (x, y, z) = (f(0), f(3), f(6));
        const L: i32 = (116 * 255 + 50) / 100;
        const LD: i32 = -((16 * 255 * (1 << 15) + 50) / 100);
        let kep = |v: i32| v.clamp(0, 255) as f32;
        d.push(kep((L * y + LD + (1 << 14)) >> 15));
        d.push(kep((500 * (x - y) + 128 * (1 << 15) + (1 << 14)) >> 15));
        d.push(kep((200 * (y - z) + 128 * (1 << 15) + (1 << 14)) >> 15));
    }
    Mat { w: a.w, h: a.h, c: 3, d }
}

/// Kênh S và V của `cvtColor(BGR2HSV)`.
pub fn sv(p: &[u8]) -> (u8, u8) {
    let (lon, nho) = (p[0].max(p[1]).max(p[2]), p[0].min(p[1]).min(p[2]));
    if lon == 0 {
        return (0, 0);
    }
    let he = tron(f64::from(255 << 12) / f64::from(lon)) as i32;
    (((i32::from(lon - nho) * he + (1 << 11)) >> 12) as u8, lon)
}

// ---------------------------------------------------------------- làm mờ

/// Nhân Gauss như `getGaussianKernel` (cỡ lẻ; σ ≤ 0: theo cỡ, cỡ ≤ 9 có bảng sẵn).
pub fn nhan_gauss(n: usize, sigma: f64) -> Vec<f64> {
    if sigma <= 0.0 {
        match n {
            1 => return vec![1.0],
            3 => return vec![0.25, 0.5, 0.25],
            5 => return vec![0.0625, 0.25, 0.375, 0.25, 0.0625],
            7 => return vec![0.03125, 0.109375, 0.21875, 0.28125, 0.21875, 0.109375, 0.03125],
            9 => {
                return [4.0, 13.0, 30.0, 51.0, 60.0, 51.0, 30.0, 13.0, 4.0]
                    .iter()
                    .map(|v| v / 256.0)
                    .collect();
            }
            _ => {}
        }
    }
    let s = if sigma > 0.0 {
        sigma
    } else {
        ((n - 1) as f64 * 0.5 - 1.0) * 0.3 + 0.8
    };
    let k = -0.5 / (s * s);
    let v: Vec<f64> = (0..n)
        .map(|i| {
            let x = i as f64 - (n - 1) as f64 * 0.5;
            (k * x * x).exp()
        })
        .collect();
    let tong: f64 = v.iter().sum();
    v.iter().map(|x| x / tong).collect()
}

/// Nhân dấu phẩy tĩnh 8 bit, dồn sai số (`getGaussianKernelFixedPoint_ED`).
fn nhan_gauss_8bit(n: usize, sigma: f64) -> Vec<u32> {
    let k = nhan_gauss(n, sigma);
    let mut ra = vec![0u32; n];
    let (mut loi, mut tong) = (0f64, 0i64);
    for i in 0..n / 2 {
        let v = k[i] * 256.0 + loi;
        let t = tron(v);
        loi = v - t as f64;
        ra[i] = t as u32;
        ra[n - 1 - i] = t as u32;
        tong += t;
    }
    ra[n / 2] = (256 - 2 * tong) as u32;
    ra
}

/// `GaussianBlur` u8 (đường tính chính xác từng bit), viền gương 101.
pub fn gauss(a: &M8, n: usize, sigma: f64) -> M8 {
    let k = nhan_gauss_8bit(n, sigma);
    let (r, c, dong) = (n / 2, a.c, a.w * a.c);
    let mut tam = vec![0u16; a.h * dong];
    let mut dem = vec![0u8; (a.w + 2 * r) * c];
    for y in 0..a.h {
        let s = a.hang(y);
        dem[r * c..r * c + dong].copy_from_slice(s);
        for i in (0..r).chain(a.w + r..a.w + 2 * r) {
            let j = chi_so(i as i64 - r as i64, a.w, Vien::Guong) * c;
            dem[i * c..i * c + c].copy_from_slice(&s[j..j + c]);
        }
        let ra = &mut tam[y * dong..(y + 1) * dong];
        for (i, kv) in k.iter().enumerate() {
            let kv = *kv as u16;
            for (t, v) in ra.iter_mut().zip(&dem[i * c..i * c + dong]) {
                *t += kv * u16::from(*v);
            }
        }
    }
    let mut ra = Mat::moi(a.w, a.h, c);
    let mut tong = vec![0u32; dong];
    for y in 0..a.h {
        tong.fill(1 << 15);
        for (i, kv) in k.iter().enumerate() {
            let yy = chi_so(y as i64 + i as i64 - r as i64, a.h, Vien::Guong);
            for (t, v) in tong.iter_mut().zip(&tam[yy * dong..(yy + 1) * dong]) {
                *t += kv * u32::from(*v);
            }
        }
        for (o, t) in ra.hang_mut(y).iter_mut().zip(&tong) {
            *o = (t >> 16) as u8;
        }
    }
    ra
}

/// `GaussianBlur(ksize=(0, 0), sigma)` u8: cỡ nhân tự tính.
pub fn gauss_sigma(a: &M8, sigma: f64) -> M8 {
    gauss(a, (tron(sigma * 6.0 + 1.0) | 1) as usize, sigma)
}

/// Lọc tách hai chiều f32 một kênh.
pub fn loc_tach(a: &MF, k: &[f32], v: Vien) -> MF {
    let r = (k.len() / 2) as i64;
    let mut tam = MF::moi(a.w, a.h, 1);
    let cot: Vec<usize> = (-r..a.w as i64 + r).map(|i| chi_so(i, a.w, v)).collect();
    let mut dem = vec![0f32; cot.len()];
    for y in 0..a.h {
        let s = a.hang(y);
        for (o, &i) in dem.iter_mut().zip(&cot) {
            *o = s[i];
        }
        let ra = tam.hang_mut(y);
        for (i, kv) in k.iter().enumerate() {
            for (o, s) in ra.iter_mut().zip(&dem[i..]) {
                *o += kv * s;
            }
        }
    }
    let mut ra = MF::moi(a.w, a.h, 1);
    for y in 0..a.h {
        for (i, kv) in k.iter().enumerate() {
            let yy = chi_so(y as i64 + i as i64 - r, a.h, v);
            for (o, s) in ra.d[y * a.w..(y + 1) * a.w].iter_mut().zip(tam.hang(yy)) {
                *o += kv * s;
            }
        }
    }
    ra
}

/// `blur` f32 một kênh cỡ n × n: tổng dồn f64 như `RowSum` / `ColumnSum`.
pub fn blur_f32(a: &MF, n: usize, v: Vien) -> MF {
    let r = (n / 2) as i64;
    let cot: Vec<usize> = (-r..a.w as i64 + r).map(|i| chi_so(i, a.w, v)).collect();
    let mut ngang = vec![0f64; a.w * a.h];
    for y in 0..a.h {
        let s = a.hang(y);
        let mut t: f64 = cot[..n].iter().map(|&i| f64::from(s[i])).sum();
        for x in 0..a.w {
            if x > 0 {
                t += f64::from(s[cot[x + n - 1]]) - f64::from(s[cot[x - 1]]);
            }
            ngang[y * a.w + x] = t;
        }
    }
    let he = 1.0 / (n * n) as f64;
    let mut tong = vec![0f64; a.w];
    for i in -r..r {
        let yy = chi_so(i, a.h, v);
        for (t, s) in tong.iter_mut().zip(&ngang[yy * a.w..]) {
            *t += s;
        }
    }
    let mut ra = MF::moi(a.w, a.h, 1);
    for y in 0..a.h {
        let (them, bo) = (chi_so(y as i64 + r, a.h, v) * a.w, chi_so(y as i64 - r, a.h, v) * a.w);
        for x in 0..a.w {
            let s = tong[x] + ngang[them + x];
            ra.d[y * a.w + x] = (s * he) as f32;
            tong[x] = s - ngang[bo + x];
        }
    }
    ra
}

/// `Laplacian(CV_32F, ksize=1)` ảnh một kênh, viền gương 101.
pub fn laplacian(a: &M8) -> MF {
    let mut ra = MF::moi(a.w, a.h, 1);
    for y in 0..a.h {
        let (t, s, d) = (
            a.hang(chi_so(y as i64 - 1, a.h, Vien::Guong)),
            a.hang(y),
            a.hang(chi_so(y as i64 + 1, a.h, Vien::Guong)),
        );
        for x in 0..a.w {
            let (l, r) = (chi_so(x as i64 - 1, a.w, Vien::Guong), chi_so(x as i64 + 1, a.w, Vien::Guong));
            let v = i32::from(t[x]) + i32::from(d[x]) + i32::from(s[l]) + i32::from(s[r]) - 4 * i32::from(s[x]);
            ra.d[y * a.w + x] = v as f32;
        }
    }
    ra
}

// ---------------------------------------------------------------- đổi cỡ

/// `computeResizeAreaTab`: mỗi dòng (điểm đích, điểm nguồn, hệ số).
fn bang_area(vao: usize, ra: usize, scale: f64) -> Vec<(usize, usize, f32)> {
    let mut b = vec![];
    for dx in 0..ra {
        let f1 = dx as f64 * scale;
        let f2 = f1 + scale;
        let rong = scale.min(vao as f64 - f1);
        let s2 = (f2.floor() as usize).min(vao - 1);
        let s1 = (f1.ceil() as usize).min(s2);
        if s1 as f64 - f1 > 1e-3 {
            b.push((dx, s1 - 1, ((s1 as f64 - f1) / rong) as f32));
        }
        for s in s1..s2 {
            b.push((dx, s, (1.0 / rong) as f32));
        }
        if f2 - s2 as f64 > 1e-3 {
            b.push((dx, s2, ((f2 - s2 as f64).min(1.0).min(rong) / rong) as f32));
        }
    }
    b
}

/// `resize(INTER_AREA)` u8. `fx`: hệ số người gọi truyền (cv2 dùng chính nó thay vì tỉ số cỡ).
pub fn resize_area(a: &M8, w: usize, h: usize, fx: Option<f64>) -> M8 {
    let c = a.c;
    let (sx, sy) = match fx {
        Some(k) => (1.0 / k, 1.0 / k),
        None => (1.0 / (w as f64 / a.w as f64), 1.0 / (h as f64 / a.h as f64)),
    };
    if sx < 1.0 || sy < 1.0 {
        return resize_tuyen_tinh_area(a, w, h);
    }
    let (ix, iy) = (tron(sx) as usize, tron(sy) as usize);
    if (sx - ix as f64).abs() < f64::EPSILON && (sy - iy as f64).abs() < f64::EPSILON {
        return area_nguyen(a, w, h, ix, iy);
    }
    let (bx, by) = (bang_area(a.w, w, sx), bang_area(a.h, h, sy));
    let mut ra = Mat::moi(w, h, c);
    let (mut dem, mut tong) = (vec![0f32; w * c], vec![0f32; w * c]);
    let mut truoc = by[0].0;
    let xuat = |ra: &mut M8, y: usize, tong: &[f32]| {
        for (o, t) in ra.hang_mut(y).iter_mut().zip(tong) {
            *o = u8_tu(*t);
        }
    };
    for &(dy, sy, be) in &by {
        dem.fill(0.0);
        let s = a.hang(sy);
        if c == 3 {
            for &(dx, sx, al) in &bx {
                let (o, p) = (&mut dem[dx * 3..dx * 3 + 3], &s[sx * 3..sx * 3 + 3]);
                o[0] += f32::from(p[0]) * al;
                o[1] += f32::from(p[1]) * al;
                o[2] += f32::from(p[2]) * al;
            }
        } else {
            for &(dx, sx, al) in &bx {
                dem[dx] += f32::from(s[sx]) * al;
            }
        }
        if dy != truoc {
            xuat(&mut ra, truoc, &tong);
            truoc = dy;
            for (t, v) in tong.iter_mut().zip(&dem) {
                *t = be * v;
            }
        } else {
            for (t, v) in tong.iter_mut().zip(&dem) {
                *t += be * v;
            }
        }
    }
    xuat(&mut ra, truoc, &tong);
    ra
}

fn area_nguyen(a: &M8, w: usize, h: usize, ix: usize, iy: usize) -> M8 {
    let c = a.c;
    let mut ra = Mat::moi(w, h, c);
    let he = 1.0 / (ix * iy) as f32;
    let nua = ix == 2 && iy == 2;
    let mut tong = vec![0u32; w * c];
    for y in 0..h {
        tong.fill(0);
        let mut so_hang = 0;
        for yy in (y * iy..(y + 1) * iy).take_while(|&v| v < a.h) {
            so_hang += 1;
            let s = a.hang(yy);
            for x in 0..w {
                for xx in (x * ix..(x + 1) * ix).take_while(|&v| v < a.w) {
                    for k in 0..c {
                        tong[x * c + k] += u32::from(s[xx * c + k]);
                    }
                }
            }
        }
        for (i, o) in ra.hang_mut(y).iter_mut().enumerate() {
            let so_cot = ((i / c + 1) * ix).min(a.w) - (i / c) * ix;
            *o = if nua && so_cot == 2 && so_hang == 2 {
                ((tong[i] + 2) >> 2) as u8
            } else if so_cot == ix && so_hang == iy {
                u8_tu(tong[i] as f32 * he)
            } else {
                u8_tu(tong[i] as f32 / (so_cot * so_hang) as f32)
            };
        }
    }
    ra
}

/// Mỗi điểm đích: (điểm nguồn, điểm nguồn kế, hệ số 1 − f, hệ số f).
type BangTT = Vec<(usize, usize, f32, f32)>;

fn bang_tuyen_tinh(vao: usize, ra: usize, area: bool) -> BangTT {
    let nguoc = ra as f64 / vao as f64;
    let scale = 1.0 / nguoc;
    let cuoi = vao as i64 - 1;
    (0..ra)
        .map(|d| {
            let (mut s, mut f);
            if area {
                s = (d as f64 * scale).floor() as i64;
                f = ((d + 1) as f64 - (s + 1) as f64 * nguoc) as f32;
                f = if f <= 0.0 { 0.0 } else { f - f.floor() };
            } else {
                f = ((d as f64 + 0.5) * scale - 0.5) as f32;
                s = f.floor() as i64;
                f -= s as f32;
            }
            if s < 0 {
                (s, f) = (0, 0.0);
            }
            if s >= cuoi {
                (s, f) = (cuoi, 0.0);
            }
            (s as usize, (s + 1).min(cuoi) as usize, 1.0 - f, f)
        })
        .collect()
}

/// `resize(INTER_AREA)` phóng to: song tuyến với hệ số kiểu area (bảng 11 bit).
fn resize_tuyen_tinh_area(a: &M8, w: usize, h: usize) -> M8 {
    let (bx, by) = (bang_tuyen_tinh(a.w, w, true), bang_tuyen_tinh(a.h, h, true));
    let he = |v: f32| tron(f64::from(v * 2048.0)) as i32;
    let c = a.c;
    let mut ra = Mat::moi(w, h, c);
    for (y, &(y0, y1, b0, b1)) in by.iter().enumerate() {
        let (s0, s1, b0, b1) = (a.hang(y0), a.hang(y1), he(b0), he(b1));
        for (x, &(x0, x1, a0, a1)) in bx.iter().enumerate() {
            let (a0, a1) = (he(a0), he(a1));
            for k in 0..c {
                let t = i32::from(s0[x0 * c + k]) * a0 + i32::from(s0[x1 * c + k]) * a1;
                let u = i32::from(s1[x0 * c + k]) * a0 + i32::from(s1[x1 * c + k]) * a1;
                let v = (((b0 * (t >> 4)) >> 16) + ((b1 * (u >> 4)) >> 16) + 2) >> 2;
                ra.d[(y * w + x) * c + k] = v.clamp(0, 255) as u8;
            }
        }
    }
    ra
}

/// `resize(INTER_LINEAR)` f32 một kênh.
pub fn resize_f32(a: &MF, w: usize, h: usize) -> MF {
    let (bx, by) = (bang_tuyen_tinh(a.w, w, false), bang_tuyen_tinh(a.h, h, false));
    let ngang: Vec<Vec<f32>> = (0..a.h)
        .map(|y| {
            let s = a.hang(y);
            bx.iter().map(|&(x0, x1, a0, a1)| s[x0] * a0 + s[x1] * a1).collect()
        })
        .collect();
    let mut d = Vec::with_capacity(w * h);
    for (y0, y1, b0, b1) in by {
        d.extend(ngang[y0].iter().zip(&ngang[y1]).map(|(p, q)| p * b0 + q * b1));
    }
    Mat { w, h, c: 1, d }
}

/// `resize(INTER_NEAREST)` một kênh.
pub fn resize_gan(a: &M8, w: usize, h: usize) -> M8 {
    let bang = |vao: usize, ra: usize| -> Vec<usize> {
        let k = 1.0 / (ra as f64 / vao as f64);
        (0..ra).map(|d| ((d as f64 * k).floor() as usize).min(vao - 1)).collect()
    };
    let (bx, by) = (bang(a.w, w), bang(a.h, h));
    let mut d = Vec::with_capacity(w * h);
    for y in by {
        let s = a.hang(y);
        d.extend(bx.iter().map(|&x| s[x]));
    }
    Mat { w, h, c: 1, d }
}

/// `resize(INTER_LINEAR_EXACT)` u8 một kênh với hệ số `k` (bước thu nhỏ của LSD): dấu phẩy tĩnh 8 bit.
pub fn resize_chinh_xac(a: &M8, k: f64) -> M8 {
    let (w, h) = (tron(a.w as f64 * k) as usize, tron(a.h as f64 * k) as usize);
    let bang = |vao: usize, ra: usize| -> Vec<(usize, usize, u32, u32)> {
        let scale = 1.0 / k;
        (0..ra)
            .map(|d| {
                let f = scale * (d as f64 + 0.5) - 0.5;
                let s = f.floor() as i64;
                if s < 0 {
                    return (0, 0, 256, 0);
                }
                if s >= vao as i64 - 1 {
                    return (vao - 1, vao - 1, 256, 0);
                }
                let v = tron((f - s as f64) * 256.0) as u32;
                (s as usize, s as usize + 1, 256 - v, v)
            })
            .collect()
    };
    let (bx, by) = (bang(a.w, w), bang(a.h, h));
    let ngang = |y: usize| -> Vec<u32> {
        let s = a.hang(y);
        bx.iter()
            .map(|&(x0, x1, a0, a1)| u32::from(s[x0]) * a0 + u32::from(s[x1]) * a1)
            .collect()
    };
    let mut d = Vec::with_capacity(w * h);
    let mut nho: [(usize, Vec<u32>); 2] = [(usize::MAX, vec![]), (usize::MAX, vec![])];
    for (y0, y1, b0, b1) in by {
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
            nho[0]
                .1
                .iter()
                .zip(&nho[1].1)
                .map(|(p, q)| ((p * b0 + q * b1 + (1 << 15)) >> 16) as u8),
        );
    }
    Mat { w, h, c: 1, d }
}

/// Hệ số bậc ba của OpenCV (A = −0,75).
pub fn he_bac_ba(t: f32) -> [f32; 4] {
    const A: f32 = -0.75;
    let u = 1.0 - t;
    let c0 = ((A * (t + 1.0) - 5.0 * A) * (t + 1.0) + 8.0 * A) * (t + 1.0) - 4.0 * A;
    let c1 = ((A + 2.0) * t - (A + 3.0)) * t * t + 1.0;
    let c2 = ((A + 2.0) * u - (A + 3.0)) * u * u + 1.0;
    [c0, c1, c2, 1.0 - c0 - c1 - c2]
}

/// `resize(INTER_CUBIC, fx = fy = k)` u8 một kênh (biến thể ảnh để đọc QR).
pub fn resize_bac_ba(a: &M8, k: f64) -> M8 {
    let (w, h) = (tron(a.w as f64 * k) as usize, tron(a.h as f64 * k) as usize);
    let bang = |vao: usize, ra: usize| -> Vec<([usize; 4], [i32; 4])> {
        let scale = 1.0 / k;
        (0..ra)
            .map(|d| {
                let f = ((d as f64 + 0.5) * scale - 0.5) as f32;
                let s = f.floor();
                let he = he_bac_ba(f - s).map(|v| tron(f64::from(v * 2048.0)) as i32);
                ([-1, 0, 1, 2].map(|i| chi_so(s as i64 + i, vao, Vien::Lap)), he)
            })
            .collect()
    };
    let (bx, by) = (bang(a.w, w), bang(a.h, h));
    let mut ngang = vec![0i32; a.h * w];
    for y in 0..a.h {
        let s = a.hang(y);
        for (o, (i, he)) in ngang[y * w..(y + 1) * w].iter_mut().zip(&bx) {
            *o = (0..4).map(|j| i32::from(s[i[j]]) * he[j]).sum();
        }
    }
    let mut d = Vec::with_capacity(w * h);
    for (i, he) in by {
        for x in 0..w {
            let t: i32 = (0..4).map(|j| ngang[i[j] * w + x].wrapping_mul(he[j])).fold(0, i32::wrapping_add);
            d.push(((t.wrapping_add(1 << 21)) >> 22).clamp(0, 255) as u8);
        }
    }
    Mat { w, h, c: 1, d }
}

// ---------------------------------------------------------------- nắn, lấy mẫu

/// Cách nội suy của `warp`.
#[derive(Clone, Copy, PartialEq)]
pub enum Noi {
    /// Song tuyến, ngoài ảnh là 0 (mặc định của `warpPerspective`).
    TuyenTinhDen,
    /// Bậc ba, ngoài ảnh lặp mép.
    BacBaLap,
}

/// `warpPerspective` BGR; `m` là ma trận nguồn → đích. OpenCV 5 tính tọa độ lẻ bằng f32.
pub fn warp(a: &M8, m: &[f64; 9], w: usize, h: usize, noi: Noi) -> Option<M8> {
    let n = crate::hinh::nghich_dao(m)?.map(|v| v as f32);
    let mut ra = Mat::moi(w, h, 3);
    let (mx, my) = (a.w as i64 - 1, a.h as i64 - 1);
    let lay = |x: i64, y: i64, k: usize| -> f32 {
        if x < 0 || y < 0 || x > mx || y > my {
            0.0
        } else {
            f32::from(a.d[(y as usize * a.w + x as usize) * 3 + k])
        }
    };
    for y in 0..h {
        let yf = y as f32;
        let (bx, by, bw) = (n[1] * yf + n[2], n[4] * yf + n[5], n[7] * yf + n[8]);
        for (x, o) in ra.hang_mut(y).as_chunks_mut::<3>().0.iter_mut().enumerate() {
            let xf = x as f32;
            let ww = n[6] * xf + bw;
            let (fx, fy) = ((n[0] * xf + bx) / ww, (n[3] * xf + by) / ww);
            let (ix, iy) = (fx.floor(), fy.floor());
            let (tx, ty) = (fx - ix, fy - iy);
            let (sx, sy) = (ix as i64, iy as i64);
            if noi == Noi::TuyenTinhDen {
                for (k, o) in o.iter_mut().enumerate() {
                    let (p00, p01) = (lay(sx, sy, k), lay(sx + 1, sy, k));
                    let (p10, p11) = (lay(sx, sy + 1, k), lay(sx + 1, sy + 1, k));
                    let v0 = p00 + tx * (p01 - p00);
                    let v1 = p10 + tx * (p11 - p10);
                    *o = u8_tu(v0 + ty * (v1 - v0));
                }
                continue;
            }
            let (cx, cy) = (he_bac_ba(tx), he_bac_ba(ty));
            let (sx, sy) = (sx - 1, sy - 1);
            let mut tong = [0f32; 3];
            if sx >= 0 && sy >= 0 && sx + 3 <= mx && sy + 3 <= my {
                for (k, vy) in cy.iter().enumerate() {
                    let i = ((sy as usize + k) * a.w + sx as usize) * 3;
                    let mut t = [0f32; 3];
                    for (p, vx) in a.d[i..i + 12].as_chunks::<3>().0.iter().zip(&cx) {
                        for j in 0..3 {
                            t[j] += vx * f32::from(p[j]);
                        }
                    }
                    for j in 0..3 {
                        tong[j] += vy * t[j];
                    }
                }
            } else {
                for (k, vy) in (0i64..).zip(&cy) {
                    let hang = (sy + k).clamp(0, my) as usize * a.w;
                    let mut t = [0f32; 3];
                    for (k, vx) in (0i64..).zip(&cx) {
                        let i = (hang + (sx + k).clamp(0, mx) as usize) * 3;
                        for j in 0..3 {
                            t[j] += vx * f32::from(a.d[i + j]);
                        }
                    }
                    for j in 0..3 {
                        tong[j] += vy * t[j];
                    }
                }
            }
            *o = tong.map(u8_tu);
        }
    }
    Some(ra)
}

/// `remap(INTER_LINEAR, BORDER_REPLICATE)` f32 3 kênh, một điểm.
pub fn lay_tuyen_tinh(a: &MF, x: f32, y: f32) -> [f32; 3] {
    let (ix, iy) = (x.floor(), y.floor());
    let (tx, ty) = (x - ix, y - iy);
    let kx = |v: i64| v.clamp(0, a.w as i64 - 1) as usize;
    let ky = |v: i64| v.clamp(0, a.h as i64 - 1) as usize;
    let (x0, x1, y0, y1) = (kx(ix as i64), kx(ix as i64 + 1), ky(iy as i64), ky(iy as i64 + 1));
    let (p00, p01, p10, p11) = (a.lay3(x0, y0), a.lay3(x1, y0), a.lay3(x0, y1), a.lay3(x1, y1));
    [0, 1, 2].map(|k| {
        let v0 = p00[k] + tx * (p01[k] - p00[k]);
        let v1 = p10[k] + tx * (p11[k] - p10[k]);
        v0 + ty * (v1 - v0)
    })
}

// ---------------------------------------------------------------- thống kê kiểu numpy

/// `np.percentile` (nội suy tuyến tính).
pub fn phan_vi(v: &[f32], p: f64) -> f64 {
    phan_vi_tai_cho(&mut v.to_vec(), p)
}

pub fn phan_vi_tai_cho(v: &mut [f32], p: f64) -> f64 {
    let n = v.len();
    if n == 0 {
        return f64::NAN;
    }
    let t = p / 100.0 * (n - 1) as f64;
    let i = t.floor() as usize;
    let (_, a, sau) = v.select_nth_unstable_by(i, f32::total_cmp);
    let a = f64::from(*a);
    let b = sau.iter().copied().min_by(f32::total_cmp).map_or(a, f64::from);
    a + (b - a) * (t - i as f64)
}
