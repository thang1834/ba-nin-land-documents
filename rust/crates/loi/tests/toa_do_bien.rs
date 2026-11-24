//! Ca biên của `toa_do` (kiểm chéo 24/11/2026): ngưỡng cùng dòng (≥ 50 %), nhãn kề trái (+0,02), số ký tự sai cho phép (chữ ≥ 6, mã
//! ≥ 10), mã ngắn < 4 là từ riêng, trang thẻ có số CCCD được tìm trước cho J — các chỗ bộ ca sinh ngẫu nhiên `ca/toa_do.json` không chạm
//! (đổi ngưỡng ở đó thì 4.600 ca vẫn qua). Giá trị mong đợi lấy từ bản Python `scripts/ocr/toa_do.py`, dữ liệu giả.

#![allow(clippy::unwrap_used, clippy::panic)]

use std::borrow::Cow;

use loi::gia::{Tu, V};
use loi::toa_do::{TrangKhung, gan_o, tim_khung};

const SO: &str = "012345678901";

fn dong(t: &str, x0: f64, y0: f64, x1: f64, y1: f64) -> V {
    V::Ds(vec![V::from(t), V::Thuc(x0), V::Thuc(y0), V::Thuc(x1), V::Thuc(y1), V::Thuc(0.9)])
}

fn so(v: &V) -> f64 {
    match v.that() {
        V::Thuc(x) => *x,
        _ => panic!("không phải số thực"),
    }
}

fn hop(v: Option<V>) -> Option<Vec<f64>> {
    match v {
        Some(V::Ds(d)) => Some(d.iter().map(so).collect()),
        None => None,
        _ => panic!("hộp lạ"),
    }
}

fn tim(cot: &str, gia: &str, khung: Vec<V>) -> Option<Vec<f64>> {
    hop(tim_khung(cot, &V::from(gia), &V::Ds(khung)).unwrap())
}

/// Dòng số A (trên cùng, không nhãn kề) và dòng số D có nhãn "Số / No." kề trái: D thắng chỉ khi nhãn tính là cùng dòng, kề trái.
fn ca_nhan(nhan: V) -> Option<Vec<f64>> {
    tim("I", SO, vec![dong(SO, 0.6, 0.9, 0.9, 1.0), nhan, dong(SO, 0.5, 0.25, 0.8, 0.75)])
}

#[test]
fn nhan_cung_dong_dung_nua_chieu_cao() {
    assert_eq!(ca_nhan(dong("Số / No.", 0.1, 0.0, 0.5, 0.5)), Some(vec![0.5, 0.25, 0.8, 0.75]));
    assert_eq!(ca_nhan(dong("Số / No.", 0.1, 0.0, 0.5, 0.49)), Some(vec![0.6, 0.9, 0.9, 1.0]));
}

#[test]
fn nhan_ke_trai_toi_0_02() {
    assert_eq!(ca_nhan(dong("Số / No.", 0.1, 0.25, 0.52, 0.75)), Some(vec![0.5, 0.25, 0.8, 0.75]));
    assert_eq!(ca_nhan(dong("Số / No.", 0.1, 0.25, 0.525, 0.75)), Some(vec![0.6, 0.9, 0.9, 1.0]));
}

#[test]
fn so_ky_tu_sai_cho_phep() {
    let k = || vec![dong("thon dan hx", 0.1, 0.1, 0.5, 0.2)];
    assert_eq!(tim("X", "Dan Ho", k()), Some(vec![0.2636, 0.1, 0.5, 0.2]));
    assert_eq!(tim("X", "Dan Hoi", k()), None);
    assert_eq!(
        tim("P", "AB12345678", vec![dong("AB12345679", 0.1, 0.1, 0.5, 0.2)]),
        Some(vec![0.1, 0.1, 0.5, 0.2])
    );
}

#[test]
fn ma_ngan_la_tu_rieng() {
    assert_eq!(tim("P", "A12", vec![dong("xA12y", 0.1, 0.1, 0.5, 0.2)]), None);
    assert_eq!(
        tim("P", "A123", vec![dong("xA123y", 0.1, 0.1, 0.5, 0.2)]),
        Some(vec![0.1333, 0.1, 0.4667, 0.2])
    );
}

#[test]
fn ngay_sinh_tim_truoc_o_trang_the_co_so() {
    let dong_ra = V::Tu(Tu(vec![
        (Cow::Borrowed("I"), V::from(SO)),
        (Cow::Borrowed("J"), V::from("01/02/1960")),
        (Cow::Borrowed("_fields_src"), V::Tu(Tu(Vec::new()))),
    ]));
    let (f, p1, p2, gt) = (V::from("t.pdf"), V::So(1), V::So(2), V::from("GT"));
    let k1 = V::Ds(vec![dong("Ngày sinh: 01/02/1960", 0.1, 0.1, 0.5, 0.2)]);
    let k2 = V::Ds(vec![
        dong(&format!("Số / No.: {SO}"), 0.1, 0.3, 0.6, 0.4),
        dong("Ngày sinh: 01/02/1960", 0.1, 0.5, 0.5, 0.6),
    ]);
    let trang = [
        TrangKhung {
            file: &f,
            page: &p1,
            loai: &gt,
            khung: &k1,
        },
        TrangKhung {
            file: &f,
            page: &p2,
            loai: &gt,
            khung: &k2,
        },
    ];
    let ra = gan_o(&[dong_ra], &trang, &[]).unwrap();
    let j = ra.first().and_then(|s| s.lay("J")).unwrap();
    assert!(matches!(j.lay("page").map(V::that), Some(V::So(2))));
    assert_eq!(hop(j.lay("bbox").cloned()), Some(vec![0.3, 0.5, 0.5, 0.6]));
}
