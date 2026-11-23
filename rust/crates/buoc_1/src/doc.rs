//! Đọc sheet TDP tiêu đề hai dòng thành bảng (tim_dong_ten_cot, read_two_row_header_sheet, phần tính của read_raw_file).

use std::collections::{HashMap, HashSet};

use loi::chu::{chuan_hoa_ten_cot, nfc};
use loi::{Kq, Loi};

use crate::bang::{Bang, Cot, suy};
use crate::gia::{O, P, repr_ds};
use crate::j::J;
use crate::{COL_CHU, COL_DIA_CHI, COL_DIEN_TICH, COL_MA, COL_NGUON, COL_TEN_CHU, COL_THU_HOI, COL_THUA, COL_TO, Ra, Thoat};

pub const REQUIRED_COLUMNS: [&str; 8] = [
    "Xã 2 cấp",
    "Xã 3 cấp",
    COL_TO,
    COL_THUA,
    COL_CHU,
    COL_DIA_CHI,
    COL_DIEN_TICH,
    COL_MA,
];
const SO_DONG_TIM_TEN_COT: usize = 30;

/// Sheet như openpyxl đọc (`data_only`): dòng 1 trước, ô thiếu / None là `Trong`.
#[derive(Debug, Clone)]
pub struct SheetVao {
    pub ten: String,
    /// sheet_state khác 'visible'
    pub an: bool,
    pub dong: Vec<Vec<O>>,
}

impl SheetVao {
    /// `ws.cell(r, c).value` (đánh số từ 1)
    pub fn o(&self, r: usize, c: usize) -> &O {
        static TRONG: O = O::Trong;
        r.checked_sub(1)
            .and_then(|r| self.dong.get(r))
            .and_then(|d| c.checked_sub(1).and_then(|c| d.get(c)))
            .unwrap_or(&TRONG)
    }

    /// `excel_io.pham_vi_du_lieu`: (dòng cuối, cột cuối) có giá trị khác None / ''
    pub fn pham_vi(&self) -> (usize, usize) {
        let (mut r_max, mut c_max) = (0, 0);
        for (r, d) in self.dong.iter().enumerate() {
            for (c, o) in d.iter().enumerate() {
                if !matches!(o, O::Trong) && !o.la("") {
                    r_max = r_max.max(r + 1);
                    c_max = c_max.max(c + 1);
                }
            }
        }
        (r_max, c_max)
    }
}

/// `excel_io.chuan_hoa_ten_cot` của một ô (None → '')
pub fn ten_cot(o: &O) -> String {
    match o {
        O::Trong => String::new(),
        x => chuan_hoa_ten_cot(&x.str()),
    }
}

/// `get_column_letter`
pub fn chu_cot(mut c: usize) -> String {
    let mut ra = Vec::new();
    while c > 0 {
        let so = u8::try_from((c - 1) % 26).unwrap_or(0);
        ra.push(char::from(b'A' + so));
        c = (c - 1) / 26;
    }
    ra.iter().rev().collect()
}

/// `tim_dong_ten_cot`
pub fn tim_dong_ten_cot(ws: &SheetVao, max_r: usize, max_c: usize) -> usize {
    let can: Vec<String> = REQUIRED_COLUMNS.iter().map(|c| chuan_hoa_ten_cot(c)).collect();
    let (mut tot, mut diem_tot) = (2, 0);
    for r in 1..=max_r.min(SO_DONG_TIM_TEN_COT) {
        let diem = (1..=max_c).filter(|&c| can.contains(&ten_cot(ws.o(r, c)))).count();
        if diem > diem_tot {
            (tot, diem_tot) = (r, diem);
        }
    }
    if diem_tot >= 3 { tot } else { 2 }
}

/// `config.nfc_o`: chuỗi → NFC, bỏ khoảng trắng hai đầu
fn nfc_o(o: &O) -> P {
    match o {
        O::Chu(s) => P::Chu(nfc(s)),
        x => P::tu_o(x),
    }
}

/// `read_two_row_header_sheet`
pub fn doc_hai_dong(ws: &SheetVao) -> Kq<Bang> {
    let (max_r, max_c) = ws.pham_vi();
    let r2 = tim_dong_ten_cot(ws, max_r, max_c);
    let r1 = r2 - 1;
    let mut ten: Vec<String> = Vec::new();
    let mut da: Vec<(String, usize)> = Vec::new();
    for c in 1..=max_c {
        let h2 = ten_cot(ws.o(r2, c));
        let h1 = if r1 >= 1 { ten_cot(ws.o(r1, c)) } else { String::new() };
        let mut t = if h2.is_empty() { h1 } else { h2 };
        if t.is_empty() {
            t = format!("Cột {}", chu_cot(c));
        }
        if let Some(x) = da.iter_mut().find(|x| x.0 == t) {
            x.1 += 1;
            t = if t == COL_TO || t == COL_THUA {
                format!("{t} (3 cấp)")
            } else {
                format!("{t} ({})", x.1)
            };
        } else {
            da.push((t.clone(), 1));
        }
        ten.push(t);
    }
    if (1..ten.len()).any(|i| ten[..i].contains(&ten[i])) {
        return Err(Loi::KhongChac("tên cột trùng sau khi đánh số"));
    }
    let mut cot: Vec<Vec<P>> = vec![Vec::new(); ten.len()];
    let mut n = 0;
    for r in r2 + 1..=max_r {
        let gt: Vec<P> = (1..=max_c).map(|c| nfc_o(ws.o(r, c))).collect();
        if gt.iter().all(|v| *v == P::None || loi::py::cat(&v.str()).is_empty()) {
            continue;
        }
        for (c, v) in cot.iter_mut().zip(gt) {
            c.push(v);
        }
        n += 1;
    }
    let cot = cot.into_iter().map(suy).collect();
    Ok(Bang { ten, cot, n })
}

/// Một file TDP đã đọc (excel_io.load_values ở bên gọi).
#[derive(Debug, Clone)]
pub struct TepVao {
    /// `Path(tham số).name`
    pub ten: String,
    /// `str(Path(tham số))`
    pub duong_dan: String,
    /// Dòng load_values đã in (trước mọi dòng của bước đọc)
    pub in_doc: Vec<String>,
    pub doc: Doc,
}

#[derive(Debug, Clone)]
pub enum Doc {
    /// Đọc được: khóa load_values ghi vào nhật ký (doc_bang, ly_do) và các sheet
    Duoc { nhat_ky: Vec<(String, J)>, sheets: Vec<SheetVao> },
    /// RuntimeError (LibreOffice…): `✗ {câu}`
    LoiChay(String),
    /// SystemExit của load_values (mất file): câu nguyên văn
    Thoat(String),
}

/// `norm_number_text`
pub fn norm_number_text(p: &P) -> String {
    if p.rong_hay_nan() {
        return String::new();
    }
    loi::to::norm_number_text(&p.str()).to_string()
}

/// `make_key`
pub fn make_key(to: &P, thua: &P) -> String {
    let (a, b) = (norm_number_text(to), norm_number_text(thua));
    if a.is_empty() || b.is_empty() {
        String::new()
    } else {
        format!("{a}_{b}")
    }
}

/// `is_thu_hoi`
pub fn is_thu_hoi(p: &P) -> bool {
    norm_number_text(p) == "1"
}

/// `has_owner_info`
pub fn has_owner_info(p: &P) -> bool {
    !p.rong_hay_nan() && !loi::py::cat(&p.str()).is_empty()
}

fn lay<'a>(dong: &'a [(String, P)], ten: &str) -> Option<&'a P> {
    dong.iter().find(|(k, _)| k == ten).map(|(_, v)| v)
}

/// `row[c]` của Series dòng (thiếu cột → KeyError của Python)
pub fn o_dong<'a>(dong: &'a [(String, P)], ten: &str) -> Result<&'a P, Thoat> {
    lay(dong, ten).ok_or(Thoat::Hong("KeyError"))
}

/// `row.get(c)`
pub fn get(dong: &[(String, P)], ten: &str) -> P {
    lay(dong, ten).cloned().unwrap_or(P::None)
}

/// `read_raw_file`: bảng của sheet đầu (bỏ cột phụ, thêm Tên chủ, Nguồn, _key, cờ thu hồi) và mục nhật ký đọc file.
pub fn doc_tep(t: &TepVao, ra: &mut Ra, doc_file: &mut Vec<J>) -> Kq<Result<Bang, Thoat>> {
    for d in &t.in_doc {
        ra.in_(d);
    }
    let (nhat_ky, sheets) = match &t.doc {
        Doc::Duoc { nhat_ky, sheets } => (nhat_ky, sheets),
        Doc::LoiChay(e) => return Ok(Err(Thoat::Loi(format!("✗ {e}")))),
        Doc::Thoat(e) => return Ok(Err(Thoat::Loi(e.clone()))),
    };
    let mut entry = J::dict();
    entry.dat("file", t.duong_dan.as_str());
    for (k, v) in nhat_ky {
        entry.dat(k, v.clone());
    }
    let Some(main_ws) = sheets.first() else {
        return Ok(Err(Thoat::Hong("IndexError")));
    };
    let mut df = doc_hai_dong(main_ws)?;
    entry.dat("sheet_chinh", main_ws.ten.as_str());
    entry.dat("so_dong", df.n);
    entry.dat("cot", df.ten.clone());

    let missing: Vec<String> = REQUIRED_COLUMNS.iter().filter(|c| !df.co(c)).map(|c| (*c).to_string()).collect();
    if !missing.is_empty() {
        return Ok(Err(Thoat::Loi(format!(
            "✗ {} (sheet {}) thiếu cột bắt buộc: {}. Dừng, không xử lý tiếp.",
            t.ten,
            main_ws.ten,
            repr_ds(&missing)
        ))));
    }
    let junk: Vec<String> = df
        .ten
        .iter()
        .filter(|c| {
            let thuong = c.to_lowercase();
            c.starts_with("Cột ") || loi::py::isdigit(&c.replace('.', "")) || thuong.starts_with("tổng") || thuong.contains("pkhai")
        })
        .cloned()
        .collect();
    let bo: Vec<&str> = junk.iter().map(String::as_str).collect();
    df.bo_cot(&bo);
    entry.dat("cot_bo", junk.clone());
    if !df.co(COL_TEN_CHU) {
        df.dat(COL_TEN_CHU, Cot::hang(&P::None, df.n));
        entry.dat("ten_chu", format!("không có cột \"{COL_TEN_CHU}\" — xét chủ theo \"{COL_CHU}\""));
        ra.in_(&format!(
            "   - {}: không có cột \"{COL_TEN_CHU}\", xét chủ theo \"{COL_CHU}\"",
            t.ten
        ));
    }
    df.dat(COL_NGUON, Cot::hang(&P::chu(&t.ten), df.n));
    let khoa: Vec<String> = (0..df.n).map(|i| make_key(&df.gia(i, COL_TO), &df.gia(i, COL_THUA))).collect();
    df.dat("_key", Cot::ds_chu(khoa.clone()));

    if df.co(COL_THU_HOI) {
        let mut th = J::dict();
        th.dat("nguon", format!("cột \"{COL_THU_HOI}\" sheet {}", main_ws.ten));
        entry.dat("thu_hoi", th);
    } else {
        // cờ ở sheet con, ghép theo khóa: {khóa: tên sheet} giữ thứ tự gặp đầu, sheet sau ghi đè tên
        let mut flags: Vec<(String, String)> = Vec::new();
        let mut vi_tri_co: HashMap<String, usize> = HashMap::new();
        for ws in sheets.iter().skip(1) {
            let sub = doc_hai_dong(ws)?;
            if !sub.co(COL_THU_HOI) || !sub.co(COL_TO) {
                continue;
            }
            for i in 0..sub.n {
                let r = sub.dong(i);
                let co = is_thu_hoi(o_dong(&r, COL_THU_HOI).map_err(|_| Loi::KhongChac("thiếu cột"))?);
                if co {
                    let to = o_dong(&r, COL_TO).map_err(|_| Loi::KhongChac("thiếu cột"))?;
                    let thua = match o_dong(&r, COL_THUA) {
                        Ok(x) => x,
                        Err(e) => return Ok(Err(e)),
                    };
                    let k = make_key(to, thua);
                    match vi_tri_co.get(&k) {
                        Some(&j) => {
                            if let Some(f) = flags.get_mut(j) {
                                f.1 = ws.ten.clone();
                            }
                        }
                        None => {
                            vi_tri_co.insert(k.clone(), flags.len());
                            flags.push((k, ws.ten.clone()));
                        }
                    }
                }
            }
        }
        if flags.is_empty() {
            df.dat(COL_THU_HOI, Cot::hang(&P::None, df.n));
            let mut th = J::dict();
            th.dat("nguon", J::Null);
            th.dat("canh_bao", "KHÔNG có cột thu hồi ở sheet nào — chưa lọc thu hồi cho file này");
            entry.dat("thu_hoi", th);
            ra.in_(&format!(
                "   ⚠ {}: KHÔNG tìm thấy cột \"{COL_THU_HOI}\" — chưa lọc thu hồi cho file này",
                t.ten
            ));
        } else {
            let co_co: HashSet<&str> = flags.iter().map(|(k, _)| k.as_str()).collect();
            let co: Vec<P> = khoa
                .iter()
                .map(|k| if co_co.contains(k.as_str()) { P::Nguyen(1) } else { P::None })
                .collect();
            let goc = df.cot_ten("_key").map_or(crate::bang::Kieu::Obj, |c| c.kieu);
            df.dat(COL_THU_HOI, Cot::tu_ham(goc, co));
            let mut ten_sheet: Vec<String> = Vec::new();
            for (_, s) in &flags {
                if !ten_sheet.contains(s) {
                    ten_sheet.push(s.clone());
                }
            }
            ten_sheet.sort();
            let tap_khoa: HashSet<&str> = khoa.iter().map(String::as_str).collect();
            let mut ngoai: Vec<String> = flags
                .iter()
                .filter(|(k, _)| !tap_khoa.contains(k.as_str()))
                .map(|(k, _)| k.clone())
                .collect();
            ngoai.sort();
            let mut th = J::dict();
            th.dat("nguon", format!("ghép từ sheet con {} theo khóa tờ_thửa", repr_ds(&ten_sheet)));
            th.dat("so_co_ghep", flags.len());
            th.dat("khoa_khong_co_trong_sheet_chinh", ngoai);
            entry.dat("thu_hoi", th);
            ra.in_(&format!(
                "   ⚠ {}: sheet chính không có cột \"{COL_THU_HOI}\", ghép {} cờ từ sheet con",
                t.ten,
                flags.len()
            ));
        }
    }
    doc_file.push(entry);
    Ok(Ok(df))
}
