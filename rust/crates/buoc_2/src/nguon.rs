//! Đọc kết quả Bước 1 (`read_source`, `read_dien`) và sổ cũ (`read_existing`, `chuyen_cau_truc_cu`) từ bảng ô trong bộ nhớ.

use loi::py;

use crate::cot::{
    ALL_COLUMNS, COT_DA_BO, COT_DIEN, DON_DKDD, HO_SO_GCN, KHOA, OCR_SHEET, SHEET_DIEN, SOURCE_COLUMNS, SOURCE_SHEETS, TRACKER_SHEET,
};
use crate::khung::{self, Cot, Khung, Kieu};
use crate::loi::{Kq, Loi};
use crate::o::{O, text};

/// Một file xlsx đã đọc thành bảng ô: (tên sheet, các dòng) theo thứ tự sheet. Dòng như `iter_rows(values_only=True)` (ô trống `None`,
/// ô lỗi [`O::Loi`]); đọc theo kiểu pandas (`data_only`: giá trị công thức đã tính) cho `read_source` / `read_existing`.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct BangSo {
    pub sheet: Vec<(String, Vec<Vec<O>>)>,
}

impl BangSo {
    pub fn dong(&self, ten: &str) -> Option<&[Vec<O>]> {
        self.sheet.iter().find(|s| s.0 == ten).map(|s| s.1.as_slice())
    }
}

/// `_doc_sheet`: sheet kết quả Bước 1 (tiêu đề dòng 2) kèm cột "Sheet nguồn"; không có sheet (hay thiếu dòng tiêu đề) → None.
fn doc_sheet(so: &BangSo, sheet: &str) -> Kq<Option<Khung>> {
    let Some(dong) = so.dong(sheet) else { return Ok(None) };
    let Some(df) = khung::doc_excel(dong, 1, false)? else {
        return Ok(None);
    };
    let mut df = df.bo_dong_rong();
    df.dat_chu("Sheet nguồn", sheet);
    Ok(Some(df))
}

/// `_cot_khoa`: Mã tờ-thửa về chuỗi đã bỏ khoảng trắng.
fn cot_khoa(df: &mut Khung) -> Kq<()> {
    if df.khoa_ngay_trong(KHOA) {
        return Err(Loi::KhongChac("Mã tờ-thửa là cột ngày có ô trống"));
    }
    if let Some(c) = df.cot_mut(KHOA) {
        c.gt = if c.kieu == Kieu::Ngay {
            // cột datetime64: astype(str) định dạng chung cả cột (toàn nửa đêm → chỉ ngày), không phải str() từng ô
            khung::chu_cot_ngay(&c.gt)?.into_iter().map(O::Chu).collect()
        } else {
            c.gt.iter().map(|v| O::Chu(khung::chu_khoa(v))).collect()
        };
        c.kieu = Kieu::Doi;
    }
    Ok(())
}

fn khoa(df: &Khung, i: usize) -> &str {
    match df.o(i, KHOA) {
        Some(O::Chu(s)) => s,
        _ => "",
    }
}

/// `drop_duplicates(KHOA, keep='first')` → (khung, số khóa lặp như `src[src.duplicated(keep=False)].nunique()`)
fn bo_trung(df: &Khung) -> (Khung, usize) {
    let mut thay: std::collections::HashMap<&str, usize> = std::collections::HashMap::new();
    let mut giu = Vec::with_capacity(df.so_dong);
    for i in 0..df.so_dong {
        let n = thay.entry(khoa(df, i)).or_insert(0);
        giu.push(*n == 0);
        *n += 1;
    }
    let lap = thay.values().filter(|n| **n > 1).count();
    (df.loc(&giu), lap)
}

/// `read_source(path)` → nguồn (13 cột SOURCE_COLUMNS). In ra `in_ra` như script; SystemExit → [`Loi::Thoat`].
pub fn read_source(so: &BangSo, in_ra: &mut Vec<String>) -> Kq<Khung> {
    let mut cac = Vec::new();
    for (sheet, loai) in SOURCE_SHEETS {
        let Some(mut df) = doc_sheet(so, sheet)? else {
            in_ra.push(format!("   ⚠ Không có sheet \"{sheet}\" trong nguồn"));
            continue;
        };
        df.dat_chu("Loại đất", loai);
        cac.push(df);
    }
    if cac.is_empty() {
        return Err(Loi::Thoat(
            "✗ Nguồn không có sheet dữ liệu nào trong bốn sheet đất ở / NN".to_string(),
        ));
    }
    let mut src = khung::noi(&cac)?;
    for c in COT_DIEN {
        if !src.co(c) {
            src.dat_chu(c, "");
        }
    }
    let thieu: Vec<&str> = SOURCE_COLUMNS.iter().copied().filter(|c| !src.co(c)).collect();
    if !thieu.is_empty() {
        return Err(Loi::Thoat(format!("✗ Nguồn thiếu cột {}", py::repr_ds(&thieu))));
    }
    let mut src = src.chon(&SOURCE_COLUMNS);
    src.nfc();
    cot_khoa(&mut src)?;
    let co: Vec<bool> = (0..src.so_dong).map(|i| !khoa(&src, i).is_empty()).collect();
    let thieu = co.iter().filter(|x| !**x).count();
    if thieu > 0 {
        in_ra.push(format!(
            "   ⚠ Bỏ {thieu} dòng thiếu Mã tờ-thửa (thiếu số tờ hoặc số thửa — Bước 1 giữ ở sheet \"Cần rà soát\"), không đưa vào sổ"
        ));
    }
    let src = src.loc(&co);
    let (gon, lap) = bo_trung(&src);
    if lap > 0 {
        in_ra.push(format!("   ⚠ Nguồn có {lap} khóa lặp giữa các sheet, giữ dòng đầu"));
        return Ok(gon);
    }
    Ok(src)
}

/// `read_dien(path)`: thửa của sheet Đất UBND / Đất khác → khung Mã tờ-thửa + COT_DIEN, hoặc None.
pub fn read_dien(so: &BangSo) -> Kq<Option<Khung>> {
    let mut cac = Vec::new();
    for s in SHEET_DIEN {
        if let Some(df) = doc_sheet(so, s)?
            && df.co(KHOA)
        {
            cac.push(df);
        }
    }
    if cac.is_empty() {
        return Ok(None);
    }
    let mut d = khung::noi(&cac)?;
    for c in COT_DIEN {
        if !d.co(c) {
            d.dat_chu(c, "");
        }
    }
    let mut ten = vec![KHOA];
    ten.extend(COT_DIEN);
    let mut d = d.chon(&ten);
    d.nfc();
    cot_khoa(&mut d)?;
    let co: Vec<bool> = (0..d.so_dong).map(|i| !khoa(&d, i).is_empty()).collect();
    Ok(Some(bo_trung(&d.loc(&co)).0))
}

/// `read_existing(path)`: sổ → khung chữ của mọi dòng thửa (THEO DÕI + HỒ SƠ OCR). `so` None = chưa có file sổ. `ten_file` / `duong`
/// là `path.name` / `path` cho câu lỗi.
pub fn read_existing(so: Option<&BangSo>, ten_file: &str, duong: &str, in_ra: &mut Vec<String>) -> Kq<Option<Khung>> {
    let Some(so) = so else { return Ok(None) };
    if so.dong(TRACKER_SHEET).is_none() {
        return Err(Loi::Thoat(format!(
            "✗ Sổ {ten_file} không có sheet \"{TRACKER_SHEET}\" — đặt lại tên sheet trong Excel, hoặc lấy bản trong theo_doi/sao_luu/"
        )));
    }
    let mut cac = Vec::new();
    for tab in [TRACKER_SHEET, OCR_SHEET] {
        if let Some(dong) = so.dong(tab) {
            cac.push(khung::doc_excel(dong, 0, true)?.unwrap_or_default());
        }
    }
    let mut df = khung::noi(&cac)?.bo_dong_rong();
    df.nfc();
    if !df.co(KHOA) {
        return Err(Loi::Thoat(format!(
            "✗ {duong} không có cột \"Mã tờ-thửa\"; không thể ghép dữ liệu nhập tay"
        )));
    }
    for c in ALL_COLUMNS {
        if !df.co(c) {
            df.dat_none(c);
        }
    }
    chuyen_cau_truc_cu(&mut df, in_ra);
    Ok(Some(df))
}

/// `chuyen_cau_truc_cu(df)`: "Mã hồ sơ" chuyển sang "Đơn ĐKĐĐ" (mã CHUACOGIAY_…) / "Hồ sơ GCN/GT" khi ô đích trống; báo cột COT_DA_BO.
pub fn chuyen_cau_truc_cu(df: &mut Khung, in_ra: &mut Vec<String>) {
    let co: Vec<&str> = COT_DA_BO.iter().copied().filter(|c| df.co(c)).collect();
    if co.is_empty() {
        return;
    }
    if let Some(ma_cot) = df.cot("Mã hồ sơ").map(|c| c.gt.clone()) {
        for (i, v) in ma_cot.iter().enumerate() {
            let ma = text(v);
            let dich = if ma.to_uppercase().starts_with("CHUACOGIAY_") {
                DON_DKDD
            } else {
                HO_SO_GCN
            };
            if !ma.is_empty()
                && let Some(c) = df.cot_mut(dich)
                && let Some(o) = c.gt.get_mut(i)
                && text(o).is_empty()
            {
                *o = O::Chu(ma);
            }
        }
    }
    let o: Vec<(&str, usize)> = co
        .iter()
        .map(|c| {
            (
                *c,
                df.cot(c).map_or(0, |x: &Cot| x.gt.iter().filter(|v| !text(v).is_empty()).count()),
            )
        })
        .collect();
    let mut cau = format!("   ⚠ Sổ cấu trúc cũ: bỏ {} cột ({})", co.len(), co.join(", "));
    if o.iter().any(|x| x.1 > 0) {
        let ds: Vec<String> = o.iter().filter(|x| x.1 > 0).map(|(c, n)| format!("{c} {n}")).collect();
        cau += &format!("; ô có dữ liệu: {} — còn trong bản sao lưu", ds.join(", "));
    }
    if o.iter().any(|x| x.0 == "Mã hồ sơ" && x.1 > 0) {
        cau += "; \"Mã hồ sơ\" chuyển sang \"Hồ sơ GCN/GT\" / \"Đơn ĐKĐĐ\"";
    }
    in_ra.push(cau);
}
