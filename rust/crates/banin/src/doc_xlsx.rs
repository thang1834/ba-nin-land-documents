//! Đọc xlsx thành bảng ô của các crate tính, ô đúng kiểu openpyxl (data_only): Bước 1 (`SheetVao`: `load_workbook`, sổ read_only khi
//! tách), Bước 2 (`BangSo`: như pandas đọc). Ô / sổ dạng chưa chắc làm trùng → nhường bản Python.

use std::path::Path;

use buoc_1::doc::SheetVao;
use buoc_1::gia::{Gio as Gio1, NgayGio as NgayGio1, O as O1};
use buoc_2::nguon::BangSo;
use buoc_2::o::O as O2;
use cau_hinh::Loi;
use xlsx::ngay::{Gio, NgayGio};
use xlsx::{GiaTri, Luc, So};

use crate::nhuong::{Kq, Ngung, nhuong};

/// Lỗi của crate `xlsx` khi đọc / ghi: dạng sổ chưa làm trùng openpyxl.
pub fn xl<T>(r: xlsx::Kq<T>) -> Kq<T> {
    r.map_err(|e| Ngung::Nhuong(format!("xlsx: {e}")))
}

/// Lỗi mở sổ: cùng loại với openpyxl (không phải zip, thiếu phần, lỗi đọc file) thì là lỗi như bản Python; hỏng kiểu khác → nhường.
pub fn loi_mo(e: Loi) -> Ngung {
    match e {
        Loi::Khac("BadZipFile", ref c) if c == "File is not a zip file" => Ngung::Loi(e),
        Loi::Khac("KeyError", _) | Loi::Tep(..) | Loi::Dung(_) | Loi::Chay(_) => Ngung::Loi(e),
        Loi::Khac(..) => Ngung::Nhuong("sổ xlsx không mở được như openpyxl".into()),
        e => Ngung::Loi(e),
    }
}

/// Mở sổ .xlsx (đọc thẳng, không LibreOffice).
pub fn mo(p: &Path) -> Kq<So<'static>> {
    cau_hinh::bang_tinh::mo_xlsx(p).map_err(loi_mo)
}

fn ngay_gio_1(n: NgayGio) -> NgayGio1 {
    NgayGio1 {
        nam: n.ngay.nam,
        thang: n.ngay.thang.into(),
        ngay: n.ngay.ngay.into(),
        gio: n.gio.gio,
        phut: n.gio.phut,
        giay: n.gio.giay,
        micro: n.gio.micro,
    }
}

fn gio_1(g: Gio) -> Gio1 {
    Gio1 {
        gio: g.gio,
        phut: g.phut,
        giay: g.giay,
        micro: g.micro,
    }
}

/// Ô cho Bước 1 (`cell.value` của openpyxl): ô lỗi là chuỗi mã lỗi ('#N/A') — script chỉ dùng `.value`. Ngày không giờ, khoảng thời gian,
/// công thức, số quá 64 bit → nhường.
pub fn o_b1(v: GiaTri) -> Kq<O1> {
    Ok(match v {
        GiaTri::Rong => O1::Trong,
        GiaTri::Chu(s) | GiaTri::Loi(s) => O1::Chu(s),
        GiaTri::Nguyen(n) => match i64::try_from(n) {
            Ok(n) => O1::Nguyen(n),
            Err(_) => return nhuong("ô số nguyên quá 64 bit"),
        },
        GiaTri::Thuc(x) if x.is_finite() => O1::Thuc(x),
        GiaTri::Dung(b) => O1::Dung(b),
        GiaTri::Luc(Luc::NgayGio(n)) => O1::Ngay(ngay_gio_1(n)),
        GiaTri::Luc(Luc::Gio(g)) => O1::Gio(gio_1(g)),
        GiaTri::Luc(Luc::Ngay(_)) => return nhuong("ô ngày không giờ"),
        GiaTri::Luc(Luc::Khoang(_)) => return nhuong("ô khoảng thời gian"),
        GiaTri::Thuc(_) | GiaTri::CongThuc(_) | GiaTri::DoiTuong => return nhuong("ô dạng lạ"),
    })
}

/// `datetime.isoformat()` / `time.isoformat()`
fn iso_gio(g: Gio) -> String {
    let mut s = format!("{:02}:{:02}:{:02}", g.gio, g.phut, g.giay);
    if g.micro != 0 {
        s += &format!(".{:06}", g.micro);
    }
    s
}

pub fn iso_ngay_gio(n: NgayGio) -> String {
    format!("{}T{}", n.ngay.iso(), iso_gio(n.gio))
}

/// Ô cho Bước 2 (như pandas nhận từ openpyxl read_only; ô lỗi giữ mã lỗi — crate buoc_2 coi là NaN).
pub fn o_b2(v: GiaTri) -> Kq<O2> {
    Ok(match v {
        GiaTri::Rong => O2::Trong,
        GiaTri::Chu(s) => O2::Chu(s),
        GiaTri::Nguyen(n) => match i64::try_from(n) {
            Ok(n) => O2::Nguyen(n),
            Err(_) => return nhuong("ô số nguyên quá 64 bit"),
        },
        GiaTri::Thuc(x) if x.is_finite() => O2::Thuc(x),
        GiaTri::Dung(b) => O2::Bool(b),
        GiaTri::Luc(Luc::NgayGio(n)) => O2::Ngay(iso_ngay_gio(n)),
        GiaTri::Luc(Luc::Gio(g)) => O2::Gio(iso_gio(g)),
        GiaTri::Luc(Luc::Ngay(_)) => return nhuong("ô ngày không giờ"),
        GiaTri::Luc(Luc::Khoang(_)) => return nhuong("ô khoảng thời gian"),
        GiaTri::Loi(s) => O2::Loi(s),
        GiaTri::Thuc(_) | GiaTri::CongThuc(_) | GiaTri::DoiTuong => return nhuong("ô dạng lạ"),
    })
}

/// Các worksheet (bỏ chartsheet) của sổ như `load_workbook(data_only=True)`: `ws.cell(r, c).value` từ dòng 1; ô bị gộp là None.
pub fn sheet_b1(so: &mut So<'_>) -> Kq<Vec<SheetVao>> {
    let muc: Vec<(usize, String, bool)> = so.cac_sheet()
        .enumerate()
        .filter(|(_, m)| m.la_sheet())
        .map(|(i, m)| (i, m.ten().to_string(), m.trang_thai() != "visible"))
        .collect();
    let mut ra = Vec::with_capacity(muc.len());
    for (i, ten, an) in muc {
        let ws = xl(so.sheet(i))?;
        let mut dong: Vec<Vec<O1>> = Vec::new();
        for r in ws.cac_dong().collect::<Vec<u32>>() {
            let o = xl(ws.o_cua_dong(r, true))?;
            let ri = r as usize;
            if dong.len() < ri {
                dong.resize(ri, Vec::new());
            }
            for (c, v) in o {
                if ws.che(r, c) || v == GiaTri::Rong {
                    continue;
                }
                let ci = c as usize;
                let gt = o_b1(v)?;
                if let Some(h) = dong.get_mut(ri - 1) {
                    if h.len() < ci {
                        h.resize(ci, O1::Trong);
                    }
                    if let Some(o) = h.get_mut(ci - 1) {
                        *o = gt;
                    }
                }
            }
        }
        ra.push(SheetVao { ten, an, dong });
    }
    Ok(ra)
}

/// Các worksheet như `load_workbook(read_only=True, data_only=True)` + `iter_rows(values_only=True)` (tách theo thôn).
pub fn sheet_b1_ro(so: &mut So<'_>) -> Kq<Vec<SheetVao>> {
    let muc: Vec<(usize, String, bool)> = so.cac_sheet()
        .enumerate()
        .filter(|(_, m)| m.la_sheet())
        .map(|(i, m)| (i, m.ten().to_string(), m.trang_thai() != "visible"))
        .collect();
    let mut ra = Vec::with_capacity(muc.len());
    for (i, ten, an) in muc {
        let dong = xl(so.dong_ro(i, 1, true))?
            .into_iter()
            .map(|h| h.into_iter().map(o_b1).collect::<Kq<Vec<O1>>>())
            .collect::<Kq<Vec<_>>>()?;
        ra.push(SheetVao { ten, an, dong });
    }
    Ok(ra)
}

/// Mọi sheet như pandas đọc (read_only, data_only, `reset_dimensions`). Chartsheet → nhường.
pub fn bang_b2(so: &mut So<'_>) -> Kq<BangSo> {
    if so.cac_sheet().any(|m| !m.la_sheet()) {
        return nhuong("sổ có chartsheet");
    }
    let ten: Vec<String> = so.cac_sheet().map(|m| m.ten().to_string()).collect();
    let mut sheet = Vec::new();
    for (i, ten) in ten.into_iter().enumerate() {
        let dong = xl(so.dong_ro_het(i, true))?
            .into_iter()
            .map(|h| h.into_iter().map(o_b2).collect::<Kq<Vec<O2>>>())
            .collect::<Kq<Vec<_>>>()?;
        sheet.push((ten, dong));
    }
    Ok(BangSo { sheet })
}
