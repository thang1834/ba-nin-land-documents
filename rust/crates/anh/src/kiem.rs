//! Test số chuẩn lấy từ OpenCV / Pillow (giá trị chép từ Python, không cần cài gì để chạy).

use crate::anh::{self, M8, Mat};
use crate::da_giac::{self, xap_xi};
use crate::mat_na::{self, Bit};
use crate::{giay, grabcut, lsd, pil, the};

fn xam(w: usize, h: usize, f: impl Fn(usize, usize) -> u8) -> M8 {
    let d = (0..h).flat_map(|y| (0..w).map(move |x| (x, y))).map(|(x, y)| f(x, y)).collect();
    Mat { w, h, c: 1, d }
}

fn bgr(w: usize, h: usize, f: impl Fn(usize, usize) -> [u8; 3]) -> M8 {
    let d = (0..h)
        .flat_map(|y| (0..w).map(move |x| (x, y)))
        .flat_map(|(x, y)| f(x, y))
        .collect();
    Mat { w, h, c: 3, d }
}

#[test]
fn doi_mau_nhu_opencv() {
    // cv2.cvtColor(np.uint8([[[b, g, r]]]), …)
    let a = bgr(3, 1, |x, _| [[255, 255, 255], [0, 0, 255], [40, 120, 200]][x]);
    assert_eq!(anh::xam(&a).d, vec![255, 76, 135]);
    assert_eq!(anh::lab(&a).d, vec![255.0, 128.0, 128.0, 136.0, 208.0, 195.0, 148.0, 153.0, 182.0]);
    assert_eq!(anh::sv(&[40, 120, 200]), (204, 200));
}

#[test]
fn nhan_elip_nhu_opencv() {
    // cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)).sum(1) = bề rộng từng dòng
    let rong: Vec<usize> = mat_na::nhan_elip(9).iter().map(|(t, p)| t + p + 1).collect();
    assert_eq!(rong, vec![1, 7, 7, 9, 9, 9, 7, 7, 1]);
}

#[test]
fn otsu_hai_dinh() {
    let d: Vec<u8> = (0..1000).map(|i| if i % 3 == 0 { 40 } else { 200 }).collect();
    assert_eq!(mat_na::otsu(&d), 40.0);
}

#[test]
fn hinh_thai_va_vien() {
    // hình vuông 20 × 20 có chấm nhiễu 1 điểm: mở 3 × 3 bỏ chấm, đường viền ngoài là 4 góc
    let m = xam(40, 30, |x, y| {
        if (5..25).contains(&x) && (5..25).contains(&y) || (x, y) == (33, 3) {
            255
        } else {
            0
        }
    });
    let mo = Bit::tu_u8(&m).mo(&mat_na::nhan_chu_nhat(3, 3)).ra_u8();
    let v = mat_na::vien_ngoai(&mo);
    assert_eq!(v, vec![vec![(5, 5), (5, 24), (24, 24), (24, 5)]]);
    assert_eq!(da_giac::dien_tich_n(&v[0]), 361.0);
    assert_eq!(xap_xi(&v[0], 1.0).len(), 4);
}

#[test]
fn gauss_giu_mang_phang() {
    let a = bgr(30, 20, |_, _| [17, 128, 250]);
    assert_eq!(anh::gauss(&a, 7, 0.0), a);
    assert_eq!(anh::gauss_sigma(&a, 4.0), a);
}

#[test]
fn lsd_thay_canh_hinh_vuong() {
    let a = xam(200, 160, |x, y| {
        if (50..150).contains(&x) && (40..120).contains(&y) {
            220
        } else {
            30
        }
    });
    let d = lsd::do_doan(&a);
    assert!(d.len() >= 4, "{d:?}");
    // cạnh trên của hình vuông nằm ở y ≈ 40
    assert!(
        d.iter()
            .any(|s| (s[1] - 40.0).abs() < 1.5 && (s[3] - 40.0).abs() < 1.5 && (s[0] - s[2]).abs() > 80.0)
    );
}

#[test]
fn grabcut_tach_hai_mau() {
    let a = bgr(60, 40, |x, y| {
        if (20..40).contains(&x) && (10..30).contains(&y) {
            [30, 40, 200]
        } else {
            [200, 190, 180]
        }
    });
    let mut m: Vec<u8> = (0..60 * 40)
        .map(|i| {
            let (x, y) = (i % 60, i / 60);
            if x < 4 || y < 4 || x >= 56 || y >= 36 {
                grabcut::BGD
            } else if (25..35).contains(&x) && (15..25).contains(&y) {
                grabcut::FGD
            } else {
                grabcut::PR_BGD
            }
        })
        .collect();
    assert!(grabcut::grab_cut(&a, &mut m, 2, 1));
    let truoc = m.iter().filter(|v| **v == grabcut::FGD || **v == grabcut::PR_FGD).count();
    assert_eq!(truoc, 400);
}

#[test]
fn pillow_thumbnail_co() {
    // Image.new('RGB', (w, h)).thumbnail((320, 320)) → cỡ
    assert_eq!(pil::co_thumbnail(4000, 3000, 320), (320, 240));
    assert_eq!(pil::co_thumbnail(1011, 3000, 320), (108, 320));
    assert_eq!(pil::co_thumbnail(300, 200, 320), (300, 200));
}

#[test]
fn do_giay_tren_nen_toi() {
    // tờ giấy trắng nghiêng nhẹ trên nền gỗ tối: tim_gcn ra 4 góc gần đúng
    let g = [[300.0, 200.0], [1500.0, 260.0], [1460.0, 1110.0], [260.0, 1050.0]];
    let trong = |x: f64, y: f64| {
        (0..4).all(|i| {
            let (a, b) = (g[i], g[(i + 1) % 4]);
            (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) >= 0.0
        })
    };
    let a = bgr(1800, 1350, |x, y| {
        if trong(x as f64, y as f64) {
            if (x / 3 + y) % 37 < 2 { [60, 60, 60] } else { [235, 238, 242] }
        } else {
            [40 + (y % 7) as u8, 60, 90]
        }
    });
    let q = giay::tim_gcn(&a).expect("phải thấy tờ giấy");
    for (p, t) in q.iter().zip(&g) {
        assert!((p[0] - t[0]).abs() < 8.0 && (p[1] - t[1]).abs() < 8.0, "{q:?}");
    }
    assert!(the::tim_the(&a).is_some_and(|t| t.goc.len() == 4));
}

#[test]
fn tu_byte_kiem_co() {
    assert!(crate::tu_byte(vec![0; 12], 2, 2, 3).is_ok());
    assert_eq!(crate::tu_byte(vec![0; 11], 2, 2, 3), Err(crate::CoSai));
    assert_eq!(crate::tu_byte(vec![], 0, 0, 3), Err(crate::CoSai));
}

#[test]
fn xoay_the_khong_mrz_khong_qr_la_khong_chac() {
    // thẻ trơn: không có ba dòng MRZ, không có mã QR giải được → nhường bản Python
    let t = bgr(1012, 638, |_, _| [200, 200, 200]);
    assert_eq!(crate::xoay_the(&t), None);
    // ba dòng MRZ ở dưới: đúng chiều; xoay 180° thì phải xoay lại 180
    let mrz = bgr(1012, 638, |x, y| {
        if (40..970).contains(&x) && [470, 520, 570].iter().any(|y0| (*y0..y0 + 26).contains(&y)) {
            [30, 30, 30]
        } else {
            [215, 222, 226]
        }
    });
    assert_eq!(crate::xoay_the(&mrz), Some(0));
    let nguoc = Mat {
        d: mrz.d.as_chunks::<3>().0.iter().rev().flatten().copied().collect(),
        ..mrz
    };
    assert_eq!(crate::xoay_the(&nguoc), Some(180));
}

#[test]
fn goc_tu_do_dai_hep_nhuong() {
    // kiểm chéo 23/11/2026: ảnh dải hẹp thu về còn cạnh 0 — bản Python ném (cv2.resize), bản Rust trước đó đọc ngoài mảng (2000 × 1)
    // hay lặp không dừng (1 × 2000, 2 × 2000 trang GT): nay nhường, goc_tu_do trả None ngay
    for (w, h, gt, nhuong) in [
        (2000, 1, true, true),
        (1, 2000, true, true),
        (2, 2000, true, true),
        (3, 2000, true, false),
        (2000, 1, false, true),
        (1, 2000, false, true),
        (1, 1000, false, false),
        (1, 3000, false, true),
        (2, 2000, false, false),
    ] {
        let a = bgr(w, h, |x, y| [(x * 7 + y * 13) as u8, 90, 200]);
        assert_eq!(crate::goc_tu_do_nhuong(&a, gt), nhuong, "{w} × {h} gt={gt}");
        if nhuong {
            assert_eq!(crate::goc_tu_do(&a, gt), None);
        }
    }
}

#[test]
fn mo_toi_da_tu_choi_truoc_khi_giai_nen() {
    let mut b = std::io::Cursor::new(Vec::new());
    image::RgbImage::from_pixel(4, 3, image::Rgb([10, 20, 30]))
        .write_to(&mut b, image::ImageFormat::Png)
        .expect("ghi png");
    let b = b.into_inner();
    assert!(matches!(pil::mo_toi_da(&b, 11), Err(image::ImageError::Limits(_))));
    let m = pil::mo_toi_da(&b, 12).expect("đủ trần");
    assert_eq!((m.w, m.h, &m.d[..3]), (4, 3, &[10u8, 20, 30][..]));
}
