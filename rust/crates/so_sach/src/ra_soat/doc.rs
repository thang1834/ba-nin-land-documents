//! Đọc bảng rà soát: `read_review`, `cac_id_review`.

use std::borrow::Cow;
use std::collections::{BTreeSet, HashMap};
use std::path::Path;

use loi::gia::{Tu, V};
use xlsx::{GiaTri, Sheet, So};

use super::{CHUA, COT, META_DOC, SHEET, gia_tri_doc, tieu_de};
use crate::gia::chu_o;
use crate::tep;
use crate::{Kq, Loi};

/// `_header_map`: {tiêu đề: cột} của dòng 1 (tiêu đề trùng: cột sau thắng, giữ chỗ của lần đầu).
pub(crate) fn tieu_de_cot(ws: &Sheet, nho: bool) -> Kq<Vec<(String, u32)>> {
    let mut ra: Vec<(String, u32)> = Vec::new();
    for c in 1..=ws.cot_cuoi() {
        let v = if nho { ws.gia_tri_nho(1, c)? } else { ws.gia_tri(1, c)? };
        if v.trong() {
            continue;
        }
        let t = chu_o(&v)?;
        match ra.iter_mut().find(|x| x.0 == t) {
            Some(x) => x.1 = c,
            None => ra.push((t, c)),
        }
    }
    Ok(ra)
}

pub(crate) fn cot_cua(hm: &[(String, u32)], ten: &str) -> Option<u32> {
    hm.iter().find(|x| x.0 == ten).map(|x| x.1)
}

fn dung(cau: String) -> Loi {
    Loi::Py(cau_hinh::Loi::Dung(cau))
}

/// `read_review(path, full)`: các dòng theo thứ tự bảng. Bảng hỏng → SystemExit cùng câu với bản Python.
pub fn doc(path: &Path, day_du: bool) -> Kq<Vec<Tu>> {
    tep::kiem_duoi(path)?;
    doc_byte(tep::doc(path)?, &cau_hinh::tep::chu(path), day_du)
}

/// Như [`doc`] với byte của file; `ten`: `str(path)` cho câu lỗi.
pub fn doc_byte(b: Vec<u8>, ten: &str, day_du: bool) -> Kq<Vec<Tu>> {
    let mut so = tep::mo(b).map_err(|e| match tep::loi_mo(&e) {
        Some((loai, cau)) => dung(format!(
            "✗ Không đọc được bảng rà soát {ten} ({loai}: {cau}) — file hỏng hoặc ghi dở (Bước 4 bị Dừng giữa lúc lưu?): lấy bản sao lưu \
             trong log/sao_luu_ra_soat/ của phiên (nếu có), hoặc đổi tên file hỏng rồi chạy Bước 4 chế độ \"Chỉ tạo lại bảng rà soát\" \
             (--chi-tao-ra-soat) để dựng lại"
        )),
        None => e,
    })?;
    let Some(i) = so.vi_tri(SHEET) else {
        return Err(dung(format!("✗ {ten} không có sheet \"{SHEET}\"")));
    };
    let mau = mau_vang(&so)?;
    let ws = so.sheet(i)?;
    let hm = tieu_de_cot(ws, true)?;
    for can in ["ID dòng", "Mã hồ sơ", "Trạng thái rà soát"] {
        if cot_cua(&hm, can).is_none() {
            return Err(dung(format!("✗ Bảng rà soát thiếu cột \"{can}\"")));
        }
    }
    let cot = |t: &str| cot_cua(&hm, t);
    let du_lieu: Vec<(&'static str, u32)> = COT.iter().filter_map(|(c, n)| Some((*c, cot(&tieu_de(c, n))?))).collect();
    let mut ra = Vec::new();
    for r in ws.cac_dong().filter(|r| *r >= 2) {
        let o: HashMap<u32, GiaTri> = ws.o_cua_dong(r, true)?.into_iter().collect();
        if o.values().all(GiaTri::trong) {
            continue;
        }
        let rong = GiaTri::Rong;
        let g = |c: Option<u32>| c.and_then(|c| o.get(&c)).unwrap_or(&rong);
        let chu = |t: &str| chu_o(g(cot(t)));
        let mut d = Tu::default();
        d.dat("_id", chu("ID dòng")?);
        d.dat("_ma_ho_so", chu("Mã hồ sơ")?);
        let tt = chu("Trạng thái rà soát")?;
        d.dat("_trang_thai", if tt.is_empty() { CHUA.to_string() } else { tt });
        d.dat("_ghi_chu_kiem", chu("Ghi chú người kiểm")?);
        for (c, j) in &du_lieu {
            d.0.push((Cow::Borrowed(*c), gia_tri_doc(c, g(Some(*j)))?));
        }
        if day_du {
            d.dat("_row", i64::from(r));
            for (k, t) in META_DOC {
                d.dat(k, chu(t)?);
            }
            let mut vang = Vec::new();
            for (c, j) in &du_lieu {
                if ws.kieu(r, *j).is_some_and(|k| mau.get(k).copied().unwrap_or(false)) && !ws.che(r, *j) {
                    vang.push(V::from(*c));
                }
            }
            d.dat("_yellow", V::Ds(vang));
        }
        ra.push(d);
    }
    Ok(ra)
}

/// Kiểu ô nào có nền `fgColor.rgb` tận cùng FFFF00 (ô vàng), theo số thứ tự kiểu.
fn mau_vang(so: &So<'_>) -> Kq<Vec<bool>> {
    let k = so.kieu();
    (0..k.so_xf())
        .map(|i| Ok(k.mau_nen(i)?.is_some_and(|m| m.ends_with("FFFF00"))))
        .collect()
}

/// `cac_id_review`: ID dòng của bảng (sổ mở read_only, không data_only).
pub fn cac_id(path: &Path) -> Kq<BTreeSet<String>> {
    tep::kiem_duoi(path)?;
    let mut so = tep::mo(tep::doc(path)?)?;
    let Some(i) = so.vi_tri(SHEET) else {
        return crate::khoa_loi(format!("Worksheet {SHEET} does not exist."));
    };
    let hang = so.dong_ro(i, 1, false)?;
    let mut it = hang.iter();
    let tieu_de: Vec<String> = it
        .next()
        .map(|h| h.iter().map(chu_o).collect::<Kq<_>>())
        .transpose()?
        .unwrap_or_default();
    let Some(j) = tieu_de.iter().position(|t| t == "ID dòng") else {
        return Ok(BTreeSet::new());
    };
    let mut ra = BTreeSet::new();
    for h in it {
        if let Some(v) = h.get(j).filter(|v| !v.trong()) {
            ra.insert(chu_o(v)?);
        }
    }
    Ok(ra)
}
