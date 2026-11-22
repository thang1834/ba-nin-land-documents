//! Số chuẩn lấy từ OpenCV 5.0.0.93, Pillow 13.0.0, pyclipper 1.4.0 (không cần Python lúc chạy test). So rộng hơn: `kiem_phep.py`.

use crate::anh::{self, Anh};
use crate::{hinh, ocr};

fn anh_thu(w: usize, h: usize) -> Anh {
    let mut d = vec![];
    for y in 0..9usize {
        for x in 0..11usize {
            for c in 0..3usize {
                if x < w && y < h {
                    d.push(((x * 37 + y * 91 + c * 53 + (x * y) % 29 * 7) % 256) as u8);
                }
            }
        }
    }
    Anh { w, h, d }
}

fn ma(a: &Anh) -> u32 {
    a.d.iter()
        .fold(0u32, |s, v| s.wrapping_mul(131).wrapping_add(u32::from(*v)))
}

#[test]
fn resize_nhu_opencv() {
    let a = anh_thu(11, 9);
    assert_eq!(ma(&anh::resize_cv(&a, 7, 5)), 643_987_477);
    assert_eq!(ma(&anh::resize_cv(&a, 20, 13)), 4_127_110_400);
    assert_eq!(ma(&anh::resize_cv(&anh_thu(10, 8), 5, 4)), 853_479_806);
}

#[test]
fn thu_nho_nhu_pillow() {
    assert_eq!(ma(&anh::resize_pil(&anh_thu(11, 9), 6, 5)), 1_186_917_371);
    assert_eq!(ma(&anh::resize_pil(&anh_thu(4, 9), 3, 5)), 161_580_232);
    assert_eq!(anh::co_thumbnail(2800, 1980, 1400), (1400, 990));
    assert_eq!(anh::co_thumbnail(1000, 1400, 1400), (1000, 1400));
}

#[test]
fn cat_phoi_canh_nhu_opencv() {
    let m = hinh::ma_tran_phoi_canh(
        &[(2.0, 1.0), (8.0, 1.0), (8.0, 6.0), (2.0, 6.0)],
        &[(0.0, 0.0), (6.0, 0.0), (6.0, 5.0), (0.0, 5.0)],
    );
    let r = m.and_then(|m| anh::warp_cubic(&anh_thu(11, 9), &m, 6, 5));
    assert_eq!(r.map(|r| ma(&r)), Some(3_812_828_834));
}

#[test]
fn xoay() {
    let a = anh_thu(3, 2);
    let x = a.xoay_90();
    assert_eq!((x.w, x.h), (2, 3));
    assert_eq!(x.d[..3], a.d[6..9]);
    assert_eq!(x.xoay_90().d, a.xoay_180().d);
}

#[test]
fn hinh_chu_nhat_nho_nhat_nhu_opencv() {
    let p = [(10, 10), (60, 12), (59, 30), (9, 28), (30, 11)];
    let r = hinh::min_area_rect(&p).map(|r| (r.cx, r.cy, r.w.max(r.h), r.w.min(r.h)));
    assert_eq!(r, Some((34.5, 20.0, 50.319_763, 18.025_585)));
    assert!(hinh::min_area_rect(&[]).is_none());
}

#[test]
fn noi_hop_nhu_pyclipper() {
    let p = hinh::noi_hop(
        &[(10.5, 20.2), (110.9, 20.2), (110.9, 38.7), (10.5, 38.7)],
        1.6,
    );
    let x = || p.iter().map(|v| v.0);
    let y = || p.iter().map(|v| v.1);
    assert_eq!((x().min(), x().max()), (Some(-2), Some(122)));
    assert_eq!((y().min(), y().max()), (Some(8), Some(50)));
    for c in [(-2, 15), (-2, 43), (1, 11), (1, 47), (5, 8), (5, 50)] {
        assert!(p.contains(&c), "thiếu điểm {c:?}");
    }
}

#[test]
fn to_da_giac_nhu_opencv() {
    let m = hinh::to_da_giac(&[(1, 2), (17, 0), (18, 4), (2, 6)], 20, 8);
    let chuan = [
        "00000000000000111100",
        "00000011111111111100",
        "01111111111111111100",
        "01111111111111111110",
        "01111111111111111110",
        "00111111111111100000",
        "00111110000000000000",
        "00000000000000000000",
    ]
    .concat();
    let co: String = m.iter().map(|v| if *v { '1' } else { '0' }).collect();
    assert_eq!(co, chuan);
}

#[test]
fn tach_dong_nhu_python() {
    assert_eq!(
        ocr::tach_dong("a\r\nb\u{2028}c\n\nd\n"),
        ["a", "b", "c", "", "d"]
    );
}
