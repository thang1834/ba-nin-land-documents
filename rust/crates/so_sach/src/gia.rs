//! Giá trị ô ↔ giá trị Python (`loi::gia::V`): gán vào ô như openpyxl, `str()`, `==`.

use loi::gia::V;
use loi::ngay::Ngay;
use xlsx::{GiaTri, Luc};

use crate::{Kq, khong_chac};

/// `cell.value = v` của openpyxl (chữ "=…" thành công thức, mã lỗi thành ô lỗi; ký tự điều khiển, kiểu lạ → bản Python làm).
pub fn gia_tri_o(v: &V) -> Kq<GiaTri> {
    Ok(match v.that() {
        V::Rong => GiaTri::Rong,
        V::Dung(b) => GiaTri::Dung(*b),
        V::So(n) => GiaTri::Nguyen(i128::from(*n)),
        V::Thuc(x) if x.is_finite() => GiaTri::Thuc(*x),
        V::Chu(s) => GiaTri::tu_chu(s)?,
        V::Ngay(n) => GiaTri::Luc(Luc::Ngay(*n)),
        _ => return khong_chac("giá trị không ghi được vào ô"),
    })
}

/// Chữ thành ô chữ (không thành công thức): openpyxl `o.value = s; o.data_type = 's'`.
pub fn chu_tron(s: &str) -> Kq<GiaTri> {
    Ok(match GiaTri::tu_chu(s)? {
        GiaTri::CongThuc(s) => GiaTri::Chu(s),
        g => g,
    })
}

/// `str(v)` của giá trị ô (None → "None").
pub fn str_o(g: &GiaTri) -> Kq<String> {
    match g {
        GiaTri::DoiTuong => khong_chac("ô công thức mảng"),
        g => Ok(g.str()),
    }
}

/// `_chu(v)` của review / quy_chu: None → '', còn lại NFC(str(v)) bỏ khoảng trắng hai đầu.
pub fn chu_o(g: &GiaTri) -> Kq<String> {
    Ok(match g {
        GiaTri::Rong => String::new(),
        g => loi::chu::nfc(&str_o(g)?),
    })
}

/// `_chu(v)` với giá trị Python.
pub fn chu_v(v: &V) -> Kq<String> {
    Ok(if v.rong() { String::new() } else { loi::chu::nfc(&v.str()?) })
}

/// Số của giá trị Python (bool là 0 / 1).
#[allow(clippy::cast_precision_loss)]
fn so_v(v: &V) -> Option<Kq<f64>> {
    Some(match v {
        V::Dung(b) => Ok(f64::from(u8::from(*b))),
        V::So(n) if n.unsigned_abs() < 1 << 53 => Ok(*n as f64),
        V::So(_) => khong_chac("số quá lớn"),
        V::Thuc(x) => Ok(*x),
        _ => return None,
    })
}

#[allow(clippy::cast_precision_loss)]
fn so_o(g: &GiaTri) -> Option<Kq<f64>> {
    Some(match g {
        GiaTri::Dung(b) => Ok(f64::from(u8::from(*b))),
        GiaTri::Nguyen(n) if n.unsigned_abs() < 1 << 53 => Ok(*n as f64),
        GiaTri::Nguyen(_) => khong_chac("số quá lớn"),
        GiaTri::Thuc(x) => Ok(*x),
        _ => return None,
    })
}

/// `o.value == v` của Python.
pub fn bang(g: &GiaTri, v: &V) -> Kq<bool> {
    let v = v.that();
    if let (Some(a), Some(b)) = (so_o(g), so_v(v)) {
        return Ok(a? == b?);
    }
    Ok(match (g, v) {
        (GiaTri::Rong, V::Rong) => true,
        (GiaTri::Chu(a) | GiaTri::Loi(a) | GiaTri::CongThuc(a), V::Chu(b)) => a == b,
        (GiaTri::Luc(Luc::Ngay(a)), V::Ngay(b)) => a == b,
        (GiaTri::DoiTuong, _) | (_, V::Ds(_) | V::Bo(_) | V::Tu(_)) => return khong_chac("so giá trị lạ"),
        _ => false,
    })
}

/// datetime(y, m, d) — ngày ghi vào ô ngày của bảng rà soát.
pub fn luc_ngay(n: Ngay) -> GiaTri {
    GiaTri::Luc(Luc::NgayGio(xlsx::ngay::NgayGio {
        ngay: n,
        gio: xlsx::ngay::Gio {
            gio: 0,
            phut: 0,
            giay: 0,
            micro: 0,
        },
    }))
}
