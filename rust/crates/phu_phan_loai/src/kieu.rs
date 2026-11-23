//! Kiểu ô của bản phủ: nền vàng, chữ đỏ đậm, chữ đậm trên kiểu có sẵn của ô.

use xlsx::{Doi, Kieu, Kq, Phong as PhongChu};

#[derive(Clone, Copy, PartialEq, Eq, Hash)]
pub enum Phong {
    Giu,
    DoDam,
    Dam,
}

/// Chỉ số xf = kiểu `goc` (None: ô mới tạo, kiểu trắng — không phải xf 0) + nền vàng / phông mới.
pub fn lay(kieu: &mut Kieu, goc: Option<usize>, vang: bool, phong: Phong) -> Kq<usize> {
    let mut d = Doi::default();
    if vang {
        d = d.nen("FFF2CC");
    }
    let mau = match phong {
        Phong::Giu => return kieu.doi(goc, &d),
        Phong::DoDam => Some("C00000"),
        Phong::Dam => None,
    };
    d = d.phong(PhongChu {
        dam: true,
        mau,
        ..PhongChu::default()
    });
    kieu.doi(goc, &d)
}

/// Theo kiểu ô: số của ô có thể được openpyxl đọc thành ngày / giờ (rộng hơn is_date_format của openpyxl — chỗ nghi ngờ xử riêng).
pub fn co_the_ngay(kieu: &Kieu) -> Kq<Vec<bool>> {
    (0..kieu.so_xf())
        .map(|i| {
            let (id, ma) = kieu.ma_dang(i)?;
            Ok(matches!(id, 14..=22 | 27..=36 | 45..=47 | 50..=58)
                || ma.is_some_and(|m| m.contains(['d', 'm', 'h', 'y', 's', 'D', 'M', 'H', 'Y', 'S'])))
        })
        .collect()
}
