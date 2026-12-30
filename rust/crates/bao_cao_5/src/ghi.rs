//! `excel_report.write_report`: điền BIEU 01 và sheet "Chưa đạt chuẩn".

use std::collections::BTreeMap;

use loi::gia::{Tu, V};
use loi::ma::la_cccd;
use loi::ngay::{nam_sinh, ngay};
use loi::py;
use loi::quy_tac::{cot_giay_to, ly_do_xem_lai};
use xlsx::cong_thuc::dich;
use xlsx::xml::The;
use xlsx::{CacVung, Cua, Doi, GiaTri, Kieu, Luc, Nen, Phan, Phong, Sheet, So, Vung, sach, so_cot};

use crate::mau::{Mau, doc_mau};
use crate::{COT_CCCD, DONG_DAU, Kq, Loi, SHEET_CHUA_DAT, SHEET_DATA, doi_chieu, khong_chac, noi_khac};

const CAO_DONG: f64 = 20.25;
const VANG: &str = "FFFFFF00";
const TIEU_DE_CHUA_DAT: &str = "Lý do chưa đạt chuẩn / vấn đề cần đối chiếu";
const COT_NGAY: [&str; 2] = ["D", "J"];
const COT_NGAY_TU_DO: &str = "J";
const COT_SO: [&str; 3] = ["AA", "AF", "AK"];

/// Số liệu phiên cho sheet DoiChieu.
#[derive(Debug, Clone, Default)]
pub struct ThongKe {
    pub pdf_hop_le: V,
    pub pdf_bo_qua: V,
    pub pdf_loi: V,
    pub ho_so: V,
    /// File bỏ qua / dòng loại bỏ: ma_ho_so, ten_file, loai, ly_do.
    pub bo_qua: Vec<Tu>,
}

#[derive(Debug, Clone, Default)]
pub struct ThongTin {
    pub dong: usize,
    pub can_bo_sung: usize,
    pub chua_dat: usize,
    pub mau: Mau,
}

pub(crate) fn phong_tnr(co: &'static str, dam: bool) -> Phong {
    Phong {
        ten: Some("Times New Roman"),
        co: Some(co),
        dam,
        mau: None,
    }
}

const RONG: V = V::Rong;

pub(crate) fn lay<'a>(d: &'a Tu, k: &str) -> &'a V {
    d.lay(k).unwrap_or(&RONG)
}

/// `d.get(k, '')`
pub(crate) fn lay_hoac_trong(d: &Tu, k: &str) -> V {
    d.lay(k).cloned().unwrap_or_else(|| V::from(""))
}

/// `dat_chu(cell, v)`: giá trị của dòng dữ liệu — chữ "=…" giữ là ô chữ, không thành công thức.
pub(crate) fn gia_tri(v: &V) -> Kq<GiaTri> {
    Ok(match v.that() {
        V::Rong => GiaTri::Rong,
        V::Dung(b) => GiaTri::Dung(*b),
        V::So(n) => GiaTri::Nguyen((*n).into()),
        V::Thuc(x) => GiaTri::Thuc(*x),
        V::Chu(s) => GiaTri::chu_thuan(s)?,
        V::Ngay(n) => GiaTri::Luc(Luc::Ngay(*n)),
        _ => return khong_chac("giá trị không phải chữ / số / ngày"),
    })
}

/// `sach(v)`: chỉ chữ mới bị bỏ ký tự điều khiển.
pub(crate) fn sach_v(v: &V) -> V {
    match v.chu() {
        Some(s) => V::from(sach(s)),
        None => v.clone(),
    }
}

/// `excel_report.date_text`
pub(crate) fn chu_ngay(v: &V) -> Kq<String> {
    if let Some(n) = v.ngay() {
        return Ok(n.to_string());
    }
    if let Some(n) = ngay(&v.str_hoac()?) {
        return Ok(n.to_string());
    }
    Ok(match v.that() {
        V::Chu(s) => nam_sinh(s).to_string(),
        V::So(n) if (1800..=2100).contains(n) => n.to_string(),
        V::Thuc(x) if x.fract() == 0.0 && (1800.0..=2100.0).contains(x) => format!("{x:.0}"),
        _ => String::new(),
    })
}

/// `excel_report._set_value` → (giá trị, định dạng số đặt cho ô; None: giữ).
pub(crate) fn dat_gia_tri(cot: &str, v: &V) -> Kq<(GiaTri, Option<&'static str>)> {
    if v.trong() {
        return Ok((GiaTri::Rong, None));
    }
    if COT_NGAY.contains(&cot) {
        let s = chu_ngay(v)?;
        if !s.is_empty() || cot != COT_NGAY_TU_DO {
            let g = if s.is_empty() { GiaTri::Rong } else { GiaTri::tu_chu(&s)? };
            return Ok((g, Some("@")));
        }
    }
    if COT_SO.contains(&cot) {
        let g = match v.that() {
            V::So(_) | V::Thuc(_) | V::Dung(_) => gia_tri(v)?,
            V::Chu(s) => match py::float(s) {
                Some(x) => GiaTri::Thuc(x),
                None => GiaTri::chu_thuan(&sach(s))?,
            },
            _ => GiaTri::chu_thuan(&sach(&v.str()?))?,
        };
        return Ok((g, Some("0.0")));
    }
    // chuỗi nguồn bắt đầu bằng "=" giữ nguyên văn trong một ô chữ (trước 28/11/2026 thêm dấu nháy vào đầu)
    Ok((GiaTri::chu_thuan(&sach(&v.str()?))?, Some("@")))
}

/// Danh sách chữ của `row.get(k, [])`.
pub(crate) fn cac_chu(d: &Tu, k: &str) -> Kq<Vec<String>> {
    let Some(v) = d.lay(k) else { return Ok(Vec::new()) };
    v.ds()?
        .iter()
        .map(|x| x.chu().map_or_else(|| khong_chac("ghi chú không phải chữ"), |s| Ok(s.to_string())))
        .collect()
}

/// Các ô ghi của một dòng: số cột → (giá trị, định dạng số đặt).
type CacO = BTreeMap<u32, (GiaTri, Option<&'static str>)>;

fn dat_o(o: &mut CacO, c: u32, (v, dd): (GiaTri, Option<&'static str>)) {
    let cu = o.entry(c).or_default();
    cu.0 = v;
    cu.1 = dd.or(cu.1);
}

fn cac_o(row: &Tu, stt: usize, mau: &Mau, dong: u32) -> Kq<CacO> {
    let mut o = CacO::new();
    let (bb, be) = cot_giay_to(row)?;
    let nhap = row.0.iter().filter(|(k, _)| !k.starts_with('_') && k != "BB" && k != "BE");
    let giay_to = [("BB", V::from(bb)), ("BE", V::from(be))];
    let nhap = nhap.map(|(k, v)| (k.as_ref(), v)).chain(giay_to.iter().map(|(k, v)| (*k, v)));
    for (k, v) in nhap {
        let Some(c) = so_cot(k).filter(|_| k.bytes().all(|b| b.is_ascii_uppercase())) else {
            return khong_chac("khóa dòng không phải cột");
        };
        if !mau.cong_thuc.iter().any(|f| f.1 == c) {
            dat_o(&mut o, c, dat_gia_tri(k, v)?);
        }
    }
    dat_o(&mut o, 1, (GiaTri::Nguyen(i128::try_from(stt).unwrap_or(0)), None));
    let b = lay(row, "B");
    dat_o(&mut o, 2, (if b.co() { gia_tri(b)? } else { GiaTri::Rong }, Some("@")));
    let cccd = la_cccd(&lay(row, "I").str_hoac()?);
    for (cot, c, f) in &mau.cong_thuc {
        let v = if COT_CCCD.contains(&cot.as_str()) && !cccd {
            GiaTri::Rong
        } else {
            match dich(f, i64::from(dong) - i64::from(DONG_DAU), 0) {
                Some(f) => GiaTri::tu_chu(&f)?,
                None => return khong_chac("công thức mẫu không dời được"),
            }
        };
        dat_o(&mut o, *c, (v, None));
    }
    Ok(o)
}

/// Các dòng dữ liệu của BIEU 01 hay bản sao của nó.
fn dien(ws: &mut Sheet, k: &mut Kieu, ds: &[Tu], mau: &Mau, kieu_mau: &[Option<usize>]) -> Kq<usize> {
    let mut can_xem = 0;
    for (i, row) in ds.iter().enumerate() {
        let h = DONG_DAU + u32::try_from(i).unwrap_or(u32::MAX - DONG_DAU);
        ws.cao_dong(h, CAO_DONG);
        let thieu = !ly_do_xem_lai(row)?.is_empty();
        can_xem += usize::from(thieu);
        let nen = thieu.then_some(Cua::Moi(Nen { mau: VANG, mau_sau: None }));
        let mut o = cac_o(row, i + 1, mau, h)?;
        for c in 1..=mau.cot_cuoi {
            o.entry(c).or_default();
        }
        for (c, (v, dd)) in o {
            let goc = kieu_mau.get(c as usize - 1).copied().flatten();
            let d = Doi {
                nen: if c <= mau.cot_cuoi { nen.clone() } else { None },
                dang_so: dd.map(str::to_string),
                ..Doi::default()
            };
            ws.dat(k, h, c, v)?;
            ws.dat_kieu(h, c, k.doi_neu(goc, &d)?);
        }
    }
    Ok(can_xem)
}

/// `excel_report._extend_validations`: danh sách chọn của mẫu kéo tới dòng cuối.
fn mo_rong_kiem(ws: &mut Sheet, cuoi: u32) -> Kq<()> {
    const GIU: [&str; 11] = [
        "type",
        "operator",
        "allowBlank",
        "showDropDown",
        "showErrorMessage",
        "error",
        "errorTitle",
        "showInputMessage",
        "prompt",
        "promptTitle",
        "sqref",
    ];
    for t in ws.kiem_du_lieu_mut() {
        // sắp như str(sqref) của openpyxl trước khi ghép lại
        let cu = CacVung::doc(&CacVung::doc(t.lay("sqref").unwrap_or(""))?.to_string())?;
        let mut moi = CacVung::default();
        for v in cu.cac() {
            let mot = v.hang.0 == v.hang.1 && v.cot.0 == v.cot.1;
            let den = if mot { v.hang.1 } else { v.hang.1.max(cuoi) };
            moi.them(Vung {
                hang: (v.hang.0, den),
                cot: v.cot,
            });
        }
        t.dat("sqref", &moi.to_string());
        t.tt.retain(|(k, _)| GIU.contains(&k.as_str()));
        if let Some(f) = t.con_mut("formula1") {
            let s = f.chu();
            // AY: mẫu chỉ liệt kê Loại 1–2, danh mục có tới Loại 5
            if s.contains("$A$56:$A$57") {
                *f = The::chu_trong("formula1", &s.replace("$A$56:$A$57", "$A$56:$A$60"));
            }
        }
    }
    Ok(())
}

/// Liên kết ở ô trống / ô bị gộp: openpyxl tự điền chữ liên kết hay dời sang ô đầu → để bản Python làm.
fn kiem_lien_ket(ws: &Sheet) -> Kq<()> {
    for t in ws.khoi("hyperlinks").into_iter().flat_map(The::cac) {
        let v = Vung::doc(t.lay("ref").unwrap_or(""))?;
        if v.hang.0 != v.hang.1 || v.cot.0 != v.cot.1 || ws.gia_tri(v.hang.0, v.cot.0)? == GiaTri::Rong {
            return khong_chac("mẫu có liên kết ở ô trống / nhiều ô");
        }
    }
    Ok(())
}

/// Byte mẫu + các dòng → (byte báo cáo, số liệu). `hom_nay`: "23-11-2026"; `luc`: giây UTC, ghi ngày sửa file.
pub fn ghi(mau: &[u8], rows: &[Tu], chua_dat: &[Tu], stats: &ThongKe, phien: &str, hom_nay: &str, luc: i64) -> Kq<(Vec<u8>, ThongTin)> {
    let mut so = So::mo(mau)?;
    let m = match doc_mau(&mut so)? {
        (Some(m), vd) if vd.is_empty() => m,
        (_, vd) => return Err(Loi::Mau(vd)),
    };
    let Some(i_data) = so.vi_tri(SHEET_DATA) else {
        return khong_chac("thiếu sheet dữ liệu");
    };
    let mut kieu_mau: Vec<Option<usize>> = Vec::new();
    {
        let (ws, k) = so.sua(i_data)?;
        kiem_lien_ket(ws)?;
        for c in 1..=m.cot_cuoi {
            kieu_mau.push(match ws.kieu_thay(k, DONG_DAU, c)? {
                Some(i) => Some(k.chi_dinh_dang(i)?),
                None => None,
            });
        }
        ws.bo_dong_tu(DONG_DAU)?;
    }
    // sao BIEU 01 (đã xóa dữ liệu, danh sách chọn chưa kéo) để giữ tiêu đề 4 dòng và định dạng; thêm cột lý do ở cuối
    let i_cd = if chua_dat.is_empty() {
        None
    } else {
        let i = so.sao_sheet(i_data, SHEET_CHUA_DAT)?;
        let (ws, k) = so.sua(i)?;
        let c = m.cot_cuoi + 1;
        let mau_td = ws.kieu_thay(k, 2, m.cot_cuoi)?;
        ws.dat(k, 2, c, GiaTri::tu_chu(TIEU_DE_CHUA_DAT)?)?;
        ws.chep_kieu(k, 2, c, mau_td, &[Phan::Phong, Phan::Vien])?;
        ws.doi_kieu(k, 2, c, &Doi::default().canh(Some("center"), Some("center"), true))?;
        ws.dat(k, 4, c, GiaTri::tu_chu("-")?)?;
        ws.rong_cot(c, 70.0);
        Some(i)
    };

    let can_xem = {
        let (ws, k) = so.sua(i_data)?;
        let n = dien(ws, k, rows, &m, &kieu_mau)?;
        if !rows.is_empty() {
            mo_rong_kiem(ws, DONG_DAU + u32::try_from(rows.len()).unwrap_or(u32::MAX) - 1)?;
        }
        n
    };
    if let Some(i) = i_cd {
        let (ws, k) = so.sua(i)?;
        dien(ws, k, chua_dat, &m, &kieu_mau)?;
        let d = Doi::default().phong(phong_tnr("12", false)).canh(None, Some("top"), true);
        for (h, row) in (DONG_DAU..).zip(chua_dat) {
            let V::Chu(dau) = lay_hoac_trong(row, "_ly_do_chua_dat") else {
                return khong_chac("lý do không phải chữ");
            };
            let s = noi_khac([dau].into_iter().chain(cac_chu(row, "_issues")?)).join(" | ");
            ws.dat(k, h, m.cot_cuoi + 1, GiaTri::chu_thuan(&sach(&s))?)?;
            ws.doi_kieu(k, h, m.cot_cuoi + 1, &d)?;
        }
    }
    doi_chieu::ghi(&mut so, rows, stats, phien, hom_nay, can_xem, chua_dat.len())?;
    so.tinh_lai_mac_dinh();
    so.dat_ngay_sua(luc)?;
    let kq = ThongTin {
        dong: rows.len(),
        can_bo_sung: can_xem,
        chua_dat: chua_dat.len(),
        mau: m,
    };
    Ok((so.xong()?, kq))
}
