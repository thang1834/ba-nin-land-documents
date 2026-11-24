//! Phép toán số thực đúng từng bit như CPython 3.12+: `math.hypot` / `math.dist` (thuật toán `vector_norm`), `sum` của số thực
//! (cộng bù Neumaier), `x ** 2`.

use crate::toa_do::Diem;

/// (tổng, phần dư) không mất bit: `dl_fast_sum` (cần |a| ≥ |b|)
fn cong_sach(a: f64, b: f64) -> (f64, f64) {
    let x = a + b;
    let z = x - a;
    (x, b - z)
}

/// (tích, phần dư) không mất bit: `dl_mul`
fn nhan_sach(x: f64, y: f64) -> (f64, f64) {
    let z = x * y;
    (z, x.mul_add(y, -z))
}

/// `frexp(x)` → số mũ e với x = m·2^e, 0.5 ≤ m < 1 (x dương, hữu hạn, chuẩn)
fn so_mu(x: f64) -> i32 {
    let bit = x.to_bits();
    #[allow(clippy::cast_possible_truncation, clippy::cast_possible_wrap)] // 11 bit số mũ
    let e = ((bit >> 52) & 0x7ff) as i32;
    e - 1022
}

/// `vector_norm` của Modules/mathmodule.c (vec: |thành phần|, max: lớn nhất)
fn chuan(vec: &[f64], max: f64) -> f64 {
    if max.is_infinite() {
        return max;
    }
    if vec.iter().any(|x| x.is_nan()) {
        return f64::NAN;
    }
    if max == 0.0 || vec.len() <= 1 {
        return max;
    }
    if max < f64::MIN_POSITIVE {
        // số dưới chuẩn: đổi về chuẩn rồi nhân lại
        let v: Vec<f64> = vec.iter().map(|x| x / f64::MIN_POSITIVE).collect();
        return f64::MIN_POSITIVE * chuan(&v, max / f64::MIN_POSITIVE);
    }
    let e = so_mu(max);
    let scale = 2f64.powi(-e);
    let (mut csum, mut frac1, mut frac2) = (1.0_f64, 0.0_f64, 0.0_f64);
    for &x in vec {
        let x = x * scale;
        let (hi, lo) = nhan_sach(x, x);
        let (s, r) = cong_sach(csum, hi);
        csum = s;
        frac1 += lo;
        frac2 += r;
    }
    let mut h = (csum - 1.0 + (frac1 + frac2)).sqrt();
    let (hi, lo) = nhan_sach(-h, h);
    let (s, r) = cong_sach(csum, hi);
    csum = s;
    frac1 += lo;
    frac2 += r;
    let x = csum - 1.0 + (frac1 + frac2);
    h += x / (2.0 * h);
    h / scale
}

/// `math.hypot(x, y)`
pub fn hypot(x: f64, y: f64) -> f64 {
    let (x, y) = (x.abs(), y.abs());
    let max = if y > x { y } else { x };
    chuan(&[x, y], max)
}

/// `math.dist(a, b)`
pub fn dist(a: Diem, b: Diem) -> f64 {
    hypot(a[0] - b[0], a[1] - b[1])
}

/// `sum(số thực)` của Python 3.12+ (bắt đầu từ int 0)
pub fn tong(ds: impl IntoIterator<Item = f64>) -> f64 {
    let (mut t, mut bu) = (0.0_f64, 0.0_f64);
    for x in ds {
        let s = t + x;
        bu += if t.abs() >= x.abs() { (t - s) + x } else { (x - s) + t };
        t = s;
    }
    if bu != 0.0 && bu.is_finite() { t + bu } else { t }
}

/// `x ** 2` (Python gọi `pow` của thư viện C)
pub fn binh_phuong(x: f64) -> f64 {
    x.powf(2.0)
}

/// `round(x)` của Python cho số thực → số nguyên (nửa về số chẵn), giữ ở dạng f64
pub fn tron(x: f64) -> f64 {
    x.round_ties_even()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hypot_nhu_cpython() {
        // giá trị in từ CPython 3.13 (math.hypot / math.dist)
        assert_eq!(hypot(3.0, 4.0), 5.0);
        assert_eq!(hypot(0.0, -2.5), 2.5);
        assert_eq!(hypot(1.0, 1.0), std::f64::consts::SQRT_2);
        assert_eq!(dist([0.1, 0.2], [0.3, 0.7]).to_bits(), 0.538_516_480_713_450_4_f64.to_bits());
        assert_eq!(tong([0.1, 0.2, 0.3]), 0.6);
        assert_eq!(tong([1e100, 1.0, -1e100]), 1.0);
        assert_eq!(tron(2.5), 2.0);
        assert_eq!(tron(-3.5), -4.0);
    }
}
