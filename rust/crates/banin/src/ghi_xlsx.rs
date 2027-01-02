//! Ghi sổ mới từ mô tả sheet của các crate tính (Bước 1: `trang::Trang`, Bước 2: `ghi::SheetRa`) bằng crate `xlsx`, cùng kết quả như
//! openpyxl ghi (ô, kiểu, gộp, độ rộng, chiều cao, danh sách chọn, ghi chú, định dạng có điều kiện, khóa khung, lọc). Dạng chưa làm trùng
//! → nhường bản Python.

use buoc_1::gia::O as O1;
use buoc_1::trang::{KieuO as K1, Trang};
use buoc_2::ghi::{KieuO as K2, SheetRa};
use buoc_2::o::O as O2;
use loi::ngay::Ngay;
use xlsx::ngay::{Gio, NgayGio};
use xlsx::toa_do::so_cot;
use xlsx::{CacVung, Cua, Doi, GiaTri, Luc, Nen, Phong, So, Vien, Vung};

use crate::doc_xlsx::xl;
use crate::nhuong::{Kq, nhuong};

/// Sổ mới với các sheet `ten` theo thứ tự → vị trí từng sheet.
fn so_moi(ten: &[&str]) -> Kq<So<'static>> {
    let Some(dau) = ten.first() else {
        return nhuong("sổ không có sheet");
    };
    let mut so = xl(So::moi(dau))?;
    for t in ten.iter().skip(1) {
        xl(so.them_sheet(t, None))?;
    }
    if so.cac_sheet().map(|m| m.ten()).ne(ten.iter().copied()) {
        return nhuong("tên sheet bị đổi khi thêm");
    }
    Ok(so)
}

fn xong(mut so: So<'_>) -> Kq<Vec<u8>> {
    so.tinh_lai_mac_dinh();
    xl(so.xong())
}

/// `str` gán vào ô dữ liệu (`excel_io.dat_chu`): chữ "=…" giữ là ô chữ, mã lỗi thành ô lỗi; '' không ghi (openpyxl ghi ô trống).
/// `cong_thuc`: ô công thức cố ý của chương trình, gán như `cell.value` của openpyxl.
fn chu(s: &str, cong_thuc: bool) -> Kq<Option<GiaTri>> {
    if s.is_empty() {
        return Ok(None);
    }
    xl(if cong_thuc { GiaTri::tu_chu(s) } else { GiaTri::chu_thuan(s) }).map(Some)
}

fn ngay(nam: i32, thang: u32, ngay: u32) -> Kq<Ngay> {
    match (u8::try_from(thang), u8::try_from(ngay)) {
        (Ok(thang), Ok(ngay)) => Ok(Ngay { nam, thang, ngay }),
        _ => nhuong("ngày lạ"),
    }
}

/// "HH:MM:SS[.ffffff]" (`time.isoformat()`)
fn doc_gio(s: &str) -> Option<Gio> {
    let (chinh, le) = s.split_once('.').unwrap_or((s, ""));
    let so = |x: &str, n: usize| {
        (x.len() == n && x.bytes().all(|b| b.is_ascii_digit()))
            .then(|| x.parse::<u32>().ok())
            .flatten()
    };
    let p: Vec<&str> = chinh.split(':').collect();
    let [g, m, giay] = p.as_slice() else { return None };
    let micro = if le.is_empty() { 0 } else { so(le, 6)? };
    let g = Gio {
        gio: so(g, 2)?,
        phut: so(m, 2)?,
        giay: so(giay, 2)?,
        micro,
    };
    (g.gio < 24 && g.phut < 60 && g.giay < 60).then_some(g)
}

/// "YYYY-MM-DDTHH:MM:SS[.ffffff]" (`datetime.isoformat()`)
fn doc_ngay_gio(s: &str) -> Option<NgayGio> {
    let (n, g) = s.split_once('T')?;
    let p: Vec<&str> = n.split('-').collect();
    let [y, m, d] = p.as_slice() else { return None };
    let so = |x: &str, n: usize| {
        (x.len() == n && x.bytes().all(|b| b.is_ascii_digit()))
            .then(|| x.parse::<u32>().ok())
            .flatten()
    };
    let ngay = Ngay::moi(i64::from(so(y, 4)?), i64::from(so(m, 2)?), i64::from(so(d, 2)?))?;
    Some(NgayGio { ngay, gio: doc_gio(g)? })
}

// ---------------------------------------------------------------- Bước 1
fn gia_tri_1(o: &O1) -> Kq<Option<GiaTri>> {
    Ok(Some(match o {
        O1::Trong => return Ok(None),
        O1::Chu(s) => return chu(s, false), // Bước 1 không ghi công thức nào
        O1::Nguyen(n) => GiaTri::Nguyen(i128::from(*n)),
        O1::Thuc(x) if x.is_finite() => GiaTri::Thuc(*x),
        // openpyxl ghi nan / inf thành <v></v>: đọc lại là ô trống
        O1::Thuc(_) => return Ok(None),
        O1::Dung(b) => GiaTri::Dung(*b),
        O1::Ngay(n) => GiaTri::Luc(Luc::NgayGio(NgayGio {
            ngay: ngay(n.nam, n.thang, n.ngay)?,
            gio: Gio {
                gio: n.gio,
                phut: n.phut,
                giay: n.giay,
                micro: n.micro,
            },
        })),
        O1::Gio(g) => GiaTri::Luc(Luc::Gio(Gio {
            gio: g.gio,
            phut: g.phut,
            giay: g.giay,
            micro: g.micro,
        })),
    }))
}

fn tieu_de(co: &'static str, nen: &'static str) -> Doi {
    let mut d = Doi::default()
        .phong(Phong {
            co: Some(co),
            dam: true,
            ..Phong::default()
        })
        .vien("thin")
        .canh(Some("center"), Some("center"), true);
    d.nen = Some(Cua::Moi(Nen {
        mau: nen,
        mau_sau: Some(nen),
    }));
    d
}

/// Kiểu ô Bước 1 (xem đầu `buoc_1::trang`).
fn doi_1(k: K1, dang: Option<&'static str>) -> Doi {
    let d = match k {
        K1::Khong => Doi::default(),
        K1::T1 => tieu_de("11", "FFF2CC"),
        K1::T2 => tieu_de("10", "D6E4F0"),
        K1::Trai => Doi::default().canh(Some("left"), Some("center"), true),
        K1::DiaChi => Doi::default().canh(Some("left"), Some("center"), false),
        K1::Giua => Doi::default().canh(Some("center"), Some("center"), true),
    };
    match dang {
        Some(m) => d.dang_so(m),
        None => d,
    }
}

/// Màu ARGB của định dạng có điều kiện Bước 1 (`add_sheet_dropdowns`).
fn mau(argb: &str) -> Kq<&'static str> {
    Ok(match argb {
        "00C6EFCE" => "00C6EFCE",
        "00006100" => "00006100",
        "00FFC7CE" => "00FFC7CE",
        "009C0006" => "009C0006",
        _ => return nhuong("màu định dạng có điều kiện lạ"),
    })
}

fn so_u32(n: usize) -> Kq<u32> {
    u32::try_from(n).or_else(|_| nhuong("số dòng / cột quá lớn"))
}

/// Sổ Bước 1 (PHAN_LOAI_DAT.xlsx, file theo thôn) → byte xlsx.
pub fn so_buoc_1(trang: &[Trang]) -> Kq<Vec<u8>> {
    let ten: Vec<&str> = trang.iter().map(|t| t.ten.as_str()).collect();
    let mut so = so_moi(&ten)?;
    for (i, t) in trang.iter().enumerate() {
        let (ws, k) = xl(so.sua(i))?;
        for &(r1, c1, r2, c2) in &t.gop {
            let v = Vung {
                hang: (so_u32(r1)?, so_u32(r2)?),
                cot: (so_u32(c1)?, so_u32(c2)?),
            };
            xl(ws.gop(k, v))?;
        }
        for (&(r, c), o) in &t.o {
            let (h, c) = (so_u32(r)?, so_u32(c)?);
            let d = doi_1(o.kieu, o.dang);
            if d != Doi::default() {
                let x = xl(k.doi(None, &d))?;
                ws.dat_kieu(h, c, Some(x));
            }
            if ws.che(h, c) {
                if o.gt != O1::Trong {
                    return nhuong("giá trị ở ô bị gộp");
                }
                continue;
            }
            if let Some(g) = gia_tri_1(&o.gt)? {
                xl(ws.dat(k, h, c, g))?;
            }
        }
        for (&r, &cao) in &t.cao {
            ws.cao_dong(so_u32(r)?, cao);
        }
        for (&c, &rong) in &t.rong {
            ws.rong_cot(so_u32(c)?, rong);
        }
        for ch in &t.chon {
            let tt = [
                ("allowBlank", "1"),
                ("showErrorMessage", "1"),
                ("showInputMessage", "1"),
                ("errorStyle", "stop"),
                ("errorTitle", "Giá trị không hợp lệ"),
                ("error", "Vui lòng chọn giá trị trong danh sách."),
                ("promptTitle", ch.tieu_de.as_str()),
                ("prompt", "Chọn giá trị bằng mũi tên dropdown."),
            ];
            ws.them_kiem(&xl(CacVung::doc(&ch.o))?, "list", &ch.cong_thuc, &tt);
        }
        for (&(r, c), (chu_gc, tac_gia)) in &t.ghi_chu {
            xl(ws.them_ghi_chu(so_u32(r)?, so_u32(c)?, chu_gc, tac_gia))?;
        }
        for (o, cong_thuc, mau_nen, mau_chu) in t.dinh_dang_dieu_kien() {
            let phong = Phong {
                mau: Some(mau(mau_chu)?),
                ..Phong::default()
            };
            let nen = Nen {
                mau: mau(mau_nen)?,
                mau_sau: None,
            };
            xl(ws.them_dieu_kien(k, o, "equal", cong_thuc, (Some(&phong), Some(&nen))))?;
        }
        if let Some(trang_thai) = t.trang_thai() {
            xl(so.dat_trang_thai(i, trang_thai))?;
        }
    }
    xong(so)
}

// ---------------------------------------------------------------- Bước 2
fn gia_tri_2(o: &O2, cong_thuc: bool) -> Kq<Option<GiaTri>> {
    Ok(Some(match o {
        O2::Trong => return Ok(None),
        O2::Chu(s) => return chu(s, cong_thuc),
        O2::Nguyen(n) => GiaTri::Nguyen(i128::from(*n)),
        O2::Thuc(x) if x.is_finite() => GiaTri::Thuc(*x),
        O2::Thuc(_) => return Ok(None),
        O2::Bool(b) => GiaTri::Dung(*b),
        O2::Ngay(s) => match doc_ngay_gio(s) {
            Some(n) => GiaTri::Luc(Luc::NgayGio(n)),
            None => return nhuong("ngày giờ dạng lạ"),
        },
        O2::Gio(s) => match doc_gio(s) {
            Some(g) => GiaTri::Luc(Luc::Gio(g)),
            None => return nhuong("giờ dạng lạ"),
        },
        O2::Loi(_) | O2::NaT => return nhuong("ô ghi ra dạng lạ"),
    }))
}

/// Kiểu ô Bước 2 (`buoc_2::ghi::KieuO`).
fn doi_2(k: &K2) -> Doi {
    let mut d = Doi::default();
    if k.dam {
        d = d.phong(Phong {
            dam: true,
            ..Phong::default()
        });
    }
    if let Some(m) = k.nen {
        d.nen = Some(Cua::Moi(Nen { mau: m, mau_sau: None }));
    }
    if k.giua {
        d = d.canh(Some("center"), Some("center"), true);
    }
    if k.vien {
        d.vien = Some(Cua::Moi(Vien { net: "thin", mau: None }));
    }
    if let Some(m) = k.dinh_dang {
        d = d.dang_so(m);
    }
    d
}

/// Sổ theo dõi (Bước 2) → byte xlsx.
pub fn so_buoc_2(sheets: &[SheetRa]) -> Kq<Vec<u8>> {
    let ten: Vec<&str> = sheets.iter().map(|s| s.ten.as_str()).collect();
    let mut so = so_moi(&ten)?;
    for (i, s) in sheets.iter().enumerate() {
        let (ws, k) = xl(so.sua(i))?;
        for (r, dong) in s.o.iter().enumerate() {
            for (c, o) in dong.iter().enumerate() {
                if let Some(g) = gia_tri_2(o, s.cong_thuc.contains(&(r + 1, c + 1)))? {
                    xl(ws.dat(k, so_u32(r + 1)?, so_u32(c + 1)?, g))?;
                }
            }
        }
        for (&(r, c), kieu) in &s.kieu {
            xl(ws.doi_kieu(k, so_u32(r)?, so_u32(c)?, &doi_2(kieu)))?;
        }
        for (chu_c, rong) in &s.rong_cot {
            let Some(c) = so_cot(chu_c) else {
                return nhuong("chữ cột lạ");
            };
            ws.rong_cot(c, *rong);
        }
        for &(r, cao) in &s.cao_dong {
            ws.cao_dong(so_u32(r)?, cao);
        }
        for ch in &s.chon {
            let mut tt: Vec<(&str, &str)> = Vec::new();
            if ch.cho_trong {
                tt.push(("allowBlank", "1"));
            }
            if ch.hien_loi {
                tt.push(("showErrorMessage", "1"));
            }
            if let Some(e) = &ch.bao_loi {
                tt.push(("error", e.as_str()));
            }
            ws.them_kiem(&xl(CacVung::doc(&ch.sqref()))?, "list", &ch.cong_thuc, &tt);
        }
        if let Some(o) = &s.co_dinh {
            xl(ws.khoa_khung(o))?;
        }
        if let Some(v) = &s.loc {
            ws.loc(v);
        }
    }
    xong(so)
}
