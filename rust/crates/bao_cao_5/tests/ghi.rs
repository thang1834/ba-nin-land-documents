//! Điền mẫu trắng theo git. Trùng bản Python từng ô thì kiểm ở tests/test_bao_cao_5_rust.py.

#![allow(clippy::unwrap_used, clippy::panic)]

use bao_cao_5::{Loi, ThongKe, ghi, kiem_mau, kiem_tinh_lai};
use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use xlsx::{GiaTri, So};

const MAU: &[u8] = include_bytes!("../../../../data/templates/excel/BaoCao_ThuThap_OCR_mau_trang.xlsx");

fn dong(ds: &[(&'static str, V)]) -> Tu {
    let mut t = Tu::default();
    for (k, v) in ds {
        t.dat(k, v.clone());
    }
    t
}

fn mau_dong() -> Vec<(&'static str, V)> {
    vec![
        ("C", V::from("AB 000001")),
        ("D", V::Ngay(Ngay::moi(2015, 2, 3).unwrap())),
        ("H", V::from("Nguyễn Văn Giả")),
        ("I", V::from("0".repeat(12).as_str())),
        ("J", V::from("1960")),
        ("X", V::from("Thôn C")),
        ("AA", V::from("12.5")),
        ("_ma_ho_so", V::from("AB 000001")),
    ]
}

#[test]
fn cong_kiem_mau() {
    let (m, vd) = kiem_mau(MAU).unwrap();
    assert!(vd.is_empty());
    assert_eq!(
        (
            m.unwrap().cong_thuc.len(),
            kiem_mau(&So::moi("x").unwrap().xong().unwrap()).unwrap().1.len()
        ),
        (14, 3)
    );
    let la = So::moi("x").unwrap().xong().unwrap();
    assert!(matches!(
        ghi(&la, &[], &[], &ThongKe::default(), "p", "01-01-2026", 0),
        Err(Loi::Mau(_))
    ));
}

#[test]
fn dien_mot_dong() {
    let mut cd = mau_dong();
    cd.push(("_ly_do_chua_dat", V::from("Chưa kiểm")));
    let (b, kq) = ghi(MAU, &[dong(&mau_dong())], &[dong(&cd)], &ThongKe::default(), "p", "01-01-2026", 0).unwrap();
    assert_eq!((kq.dong, kq.can_bo_sung, kq.chua_dat), (1, 1, 1));
    let mut so = So::mo(&b).unwrap();
    let ws = so.sheet_ten("BIEU 01").unwrap();
    for (cot, v) in [
        (1, GiaTri::Nguyen(1)),
        (4, GiaTri::Chu("03/02/2015".to_string())),
        (25, GiaTri::CongThuc("=AA5+AF5+AK5".to_string())),
        (27, GiaTri::Thuc(12.5)),
        (55, GiaTri::CongThuc("=I5".to_string())),
    ] {
        assert_eq!(ws.gia_tri(5, cot).unwrap(), v);
    }
    let vang = ws.kieu(5, 1).unwrap();
    assert_eq!(so.kieu().mau_nen(vang).unwrap().as_deref(), Some("FFFFFF00"));
    let ws = so.sheet_ten("Chưa đạt chuẩn").unwrap();
    assert_eq!(ws.gia_tri(5, 63).unwrap(), GiaTri::Chu("Chưa kiểm".to_string()));
    assert_eq!(so.sheet_ten("DoiChieu").unwrap().dong_cuoi(), 6);
    // chưa tính lại: thiếu giá trị công thức
    let (loi, kiem) = kiem_tinh_lai(&b, &b, 2).unwrap();
    assert!(loi.iter().any(|l| l.starts_with("Số dòng không khớp")) && loi.len() == 4, "{loi:?}");
    assert!(kiem[1].contains("8 vùng"));
}

#[test]
fn dau_vao_la_thi_khong_chac() {
    for la in [("la", V::from("x")), ("H", V::Ds(vec![])), ("B", V::from("\u{1}"))] {
        let mut d = mau_dong();
        d.push(la);
        let kq = ghi(MAU, &[dong(&d)], &[], &ThongKe::default(), "p", "01-01-2026", 0);
        assert!(matches!(kq, Err(Loi::KhongChac(_))));
    }
}
