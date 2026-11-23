//! Phần kiểm của `excel_report.recalc_check`: đọc bản LibreOffice đã tính lại và báo cáo gốc.

use loi::ma::la_cccd;
use loi::ngay::ngay;
use loi::py;
use xlsx::{GiaTri, Sheet, So, so_cot, ten_o};

use crate::mau::{chu_hoac, repr_o};
use crate::{COT_CCCD, COT_CONG_THUC, DONG_DAU, Kq, SHEET_CACH_NHAP, SHEET_DATA, SHEET_TRANG_THAI, khong_chac};

fn o(ws: &Sheet, cot: &str, h: u32) -> Kq<GiaTri> {
    Ok(ws.gia_tri_nho(h, so_cot(cot).unwrap_or(0))?)
}

/// `float(v)`; None: TypeError / ValueError.
fn float(v: &GiaTri) -> Option<f64> {
    match v {
        GiaTri::Chu(s) | GiaTri::Loi(s) => py::float(s),
        v => v.so(),
    }
}

/// `bool(v)`
fn co(v: &GiaTri) -> bool {
    !chu_hoac(v).is_empty()
}

/// Y = AA + AF + AK của một dòng → câu lỗi.
fn kiem_dien_tich(ws: &Sheet, h: u32) -> Kq<Option<String>> {
    let hoac_0 = |c: &str| -> Kq<GiaTri> {
        let v = o(ws, c, h)?;
        Ok(if co(&v) { v } else { GiaTri::Nguyen(0) })
    };
    let (aa, af, ak) = (hoac_0("AA")?, hoac_0("AF")?, hoac_0("AK")?);
    let y = o(ws, "Y", h)?;
    if y == GiaTri::Rong {
        return Ok(None);
    }
    Ok(match (float(&y), float(&aa), float(&af), float(&ak)) {
        (Some(v), Some(a), Some(b), Some(c)) => ((v - (a + b + c)).abs() > 0.01)
            .then(|| format!("{SHEET_DATA}!Y{h}={} ≠ AA+AF+AK={}+{}+{}", y.str(), aa.str(), af.str(), ak.str())),
        _ => Some(format!("{SHEET_DATA}!Y{h}={}: diện tích AA/AF/AK không phải số", repr_o(&y)?)),
    })
}

/// (lỗi, dòng kiểm) của báo cáo; `tinh_lai`: bản LibreOffice đã tính lại.
pub fn kiem_tinh_lai(tinh_lai: &[u8], bao_cao: &[u8], mong_doi: usize) -> Kq<(Vec<String>, Vec<String>)> {
    let (mut loi, mut kiem) = (Vec::new(), Vec::new());
    let (mut wb, mut wb_f) = (So::mo(tinh_lai)?, So::mo(bao_cao)?);
    if wb_f.vi_tri(SHEET_DATA).is_none() {
        return khong_chac("báo cáo thiếu sheet dữ liệu");
    }
    let ws = wb.sheet_ten(SHEET_DATA)?;
    for h in ws.cac_dong().filter(|h| *h >= DONG_DAU).collect::<Vec<_>>() {
        for (c, v) in ws.o_cua_dong(h, true)? {
            if let GiaTri::Chu(s) | GiaTri::Loi(s) = v
                && s.starts_with('#')
            {
                loi.push(format!("{SHEET_DATA}!{} = {s}", ten_o(h, c)));
            }
        }
    }
    let dang_b: Vec<String> = {
        let cuoi = ws.dong_cuoi();
        let b = so_cot("B").unwrap_or(2);
        let mut ds = Vec::new();
        for h in DONG_DAU..=cuoi {
            let kieu = wb_f.sheet_ten(SHEET_DATA)?.kieu(h, b);
            ds.push(match kieu {
                Some(i) => wb_f.kieu().dang_so(i)?,
                None => "General".to_string(),
            });
        }
        ds
    };
    let wf = wb_f.sheet_ten(SHEET_DATA)?;
    let mut n = 0;
    for (h, dang) in (DONG_DAU..).zip(dang_b) {
        if o(ws, "A", h)?.trong() {
            continue;
        }
        n += 1;
        loi.extend(kiem_dien_tich(ws, h)?);
        let (c, ax) = (o(ws, "C", h)?, o(ws, "AX", h)?);
        if co(&c) {
            let s = c.str();
            let mong = GiaTri::Chu(format!("{s}-GCN.pdf, {s}-GT.pdf"));
            if ax != mong {
                loi.push(format!("{SHEET_DATA}!AX{h}={} không theo C={}", repr_o(&ax)?, repr_o(&c)?));
            }
        }
        let i_val = chu_hoac(&o(ws, "I", h)?);
        let bc = chu_hoac(&o(ws, "BC", h)?);
        if if la_cccd(&i_val) { bc != i_val } else { !bc.is_empty() } {
            loi.push(format!(
                "{SHEET_DATA}!BC{h}={} sai: BC = I khi I là CCCD 12 số, trống khi không (I={})",
                repr_o(&GiaTri::Chu(bc))?,
                repr_o(&GiaTri::Chu(i_val))?
            ));
        }
        let mut mat = Vec::new();
        for c in COT_CONG_THUC.into_iter().filter(|c| !COT_CCCD.contains(c)) {
            if !chu_hoac(&wf.gia_tri(h, so_cot(c).unwrap_or(0))?).starts_with('=') {
                mat.push(c);
            }
        }
        if !mat.is_empty() {
            loi.push(format!("{SHEET_DATA}!dòng {h}: mất công thức của mẫu ở {}", mat.join(", ")));
        }
        let d = o(ws, "D", h)?;
        let co_ngay = match &d {
            GiaTri::Luc(l) => matches!(l, xlsx::Luc::Ngay(_) | xlsx::Luc::NgayGio(_)),
            d => ngay(&chu_hoac(d)).is_some(),
        };
        if co_ngay && !co(&o(ws, "BG", h)?) {
            loi.push(format!("{SHEET_DATA}!BG{h} trống dù có ngày cấp"));
        }
        let b = o(ws, "B", h)?;
        let so_xa = |s: &str| !s.is_empty() && s.chars().all(py::la_d);
        if dang != "@" || !(b.trong() || so_xa(&b.str())) {
            loi.push(format!("{SHEET_DATA}!B{h} = {} không phải mã xã dạng text", repr_o(&b)?));
        }
    }
    kiem.push(format!("{SHEET_DATA} {n} dòng (mong đợi {mong_doi})"));
    if n != mong_doi {
        loi.push(format!("Số dòng không khớp: {SHEET_DATA} {n}, mong đợi {mong_doi}"));
    }
    let so_vung = wf.kiem_du_lieu()?.len();
    for s in [SHEET_CACH_NHAP, SHEET_TRANG_THAI] {
        if wb_f.vi_tri(s).is_none() {
            loi.push(format!("Mất sheet {s}"));
        }
    }
    if so_vung == 0 {
        loi.push(format!("Mất danh sách chọn (data validation) ở {SHEET_DATA}"));
    }
    kiem.push(format!(
        "Danh sách chọn {SHEET_DATA}: {so_vung} vùng; external links: {}",
        wb_f.so_lien_ket_ngoai()
    ));
    Ok((loi, kiem))
}
