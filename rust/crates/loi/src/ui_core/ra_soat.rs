//! Trang Rà soát OCR (ui/core/ra_soat.py): giá trị ô của form, thay đổi phải ghi, mức cảnh báo, danh sách chọn, hồ sơ đã làm.

use std::collections::HashMap;

use crate::chu::{self, chuan_hoa_ten, chuan_tdp, ten_don_vi};
use crate::gia::{Tu, V};
use crate::loi::{Kq, Loi, khong_chac};
use crate::ma::{c_dong, chuan_loai_dat, khoa_ma_ho_so};
use crate::mau::{Van, mau};
use crate::ngay::{self, Ngay, OoNgay};
use crate::py::{self, cat, noi_tu};
use crate::quy_tac::la_dong_ddk;
use crate::ui_core::LoiO;
use crate::ui_core::gio::{doc_ngay_iso, hien_ngay};
use crate::ui_core::o::{self, Dict, chi_chu, dat, get, get_chu, la_ngay, nfc_hoac, nfc_none, o_chu, tu};

/// review.DATA_COLUMNS
pub const DATA_COLUMNS: [(&str, &str); 31] = [
    ("C", "Số phát hành GCN"),
    ("D", "Ngày cấp GCN"),
    ("E", "Số vào sổ GCN"),
    ("H", "Họ và tên"),
    ("I", "Số định danh / CCCD"),
    ("J", "Ngày sinh"),
    ("K", "Giới tính"),
    ("L", "Địa chỉ thường trú"),
    ("M", "Pháp nhân trên GCN"),
    ("N", "Vai trò pháp nhân"),
    ("O", "Tên người SD hiện tại"),
    ("P", "CCCD người SD hiện tại"),
    ("Q", "Địa chỉ người SD hiện tại (2 cấp)"),
    ("R", "Lý do thay đổi"),
    ("T", "Số tờ ghi trên GCN"),
    ("U", "Số thửa ghi trên GCN"),
    ("V", "Số tờ BĐĐC"),
    ("W", "Số thửa BĐĐC"),
    ("X", "Địa chỉ thửa đất"),
    ("Z", "Loại đất 1"),
    ("AA", "Diện tích 1"),
    ("AB", "Nguồn gốc 1"),
    ("AE", "Loại đất 2"),
    ("AF", "Diện tích 2"),
    ("AG", "Nguồn gốc 2"),
    ("AJ", "Loại đất 3"),
    ("AK", "Diện tích 3"),
    ("AL", "Nguồn gốc 3"),
    ("AY", "Phân loại thửa đất"),
    ("AZ", "Số CMND trên GCN"),
    ("_thoi_han", "Thời hạn trên GCN (ghi chú, không vào báo cáo)"),
];
pub const DATE_COLS: [&str; 2] = ["D", "J"];
pub const NUM_COLS: [&str; 3] = ["AA", "AF", "AK"];
pub const TEXT_COLS: [&str; 9] = ["C", "E", "I", "P", "T", "U", "V", "W", "AZ"];
pub const COT_LOAI_DAT: [&str; 3] = ["Z", "AE", "AJ"];
pub const STATUS_CHUA: &str = "Chưa kiểm";
pub const STATUS_LOAI: &str = "Loại bỏ";
const KEY_COLS: [&str; 8] = ["C", "D", "H", "I", "J", "T", "U", "AA"];
const COT_NGAY_SINH: &str = "J";
const COT_GIOI_TINH: &str = "K";
const GIOI_TINH: [&str; 2] = ["Nam", "Nữ"];
const LOAI_DAT_PHO_BIEN: [&str; 9] = ["ODT", "ONT", "LUK", "LUC", "RSX", "CLN", "NTS", "BHK", "DGT"];
const NGAY_MIN: Ngay = Ngay {
    nam: 1800,
    thang: 1,
    ngay: 1,
};
const NGAY_MAX: Ngay = Ngay {
    nam: 2100,
    thang: 12,
    ngay: 31,
};

/// review.data_header
pub fn tieu_de_cot(c: &str, ten: &str) -> String {
    if c.starts_with('_') {
        ten.to_string()
    } else {
        format!("{c} · {ten}")
    }
}

/// `ra_soat.COT_FORM`
pub fn cot_form() -> impl Iterator<Item = &'static str> {
    DATA_COLUMNS.iter().map(|x| x.0).filter(|c| !c.starts_with('_'))
}

fn trong_khoang(n: Ngay) -> bool {
    (NGAY_MIN..=NGAY_MAX).contains(&n)
}

/// `review.birth_year` với ô kiểu bất kỳ
pub fn nam_sinh(v: &V) -> String {
    match v.that() {
        V::So(n) if (1800..=2100).contains(n) => n.to_string(),
        V::Thuc(x) if x.fract() == 0.0 && (1800.0..=2100.0).contains(x) => format!("{x:.0}"),
        V::Chu(s) => ngay::nam_sinh(s).to_string(),
        _ => String::new(),
    }
}

// ---------------------------------------------------------------- ô ngày, diện tích
/// `ra_soat.ngay_sinh_tu_o`
pub fn ngay_sinh_tu_o(s: &V, goc: &V) -> Kq<V> {
    let s = nfc_hoac(s)?;
    if s == gia_tri_widget(COT_NGAY_SINH, goc)? {
        return Ok(goc.clone());
    }
    Ok(match ngay::doc_ngay(&s, true) {
        Ok(OoNgay::Trong) => V::Rong,
        Ok(OoNgay::Ngay(n)) => V::Ngay(n),
        Ok(OoNgay::Nam(x)) => V::Chu(x),
        Err(Loi::GiaTri(_)) => V::Chu(s),
        Err(e) => return Err(e),
    })
}

/// Ô D cho lịch (`ra_soat.ngay_cho_lich`): (ngày, năm sinh trơn, chữ cũ không đọc được)
pub type ChoLich = (Option<Ngay>, String, String);

pub fn ngay_cho_lich(v: &V) -> Kq<ChoLich> {
    let trong = String::new;
    if let Some(n) = la_ngay(v)? {
        return Ok(if trong_khoang(n) {
            (Some(n), trong(), trong())
        } else {
            (None, trong(), n.iso())
        });
    }
    let nam = nam_sinh(v);
    if !nam.is_empty() {
        return Ok((None, nam, trong()));
    }
    let s = nfc_hoac(v)?;
    match ngay::doc_ngay(&s, false) {
        Ok(OoNgay::Ngay(n)) => Ok((Some(n), trong(), trong())),
        Ok(_) => Ok((None, trong(), trong())),
        Err(Loi::GiaTri(_)) => Ok((None, trong(), s)),
        Err(e) => Err(e),
    }
}

/// `ra_soat.ngay_tu_lich`
pub fn ngay_tu_lich(ngay: Option<Ngay>, dau: &ChoLich) -> V {
    match (ngay, &dau.1, &dau.2) {
        (Some(n), _, _) => V::Ngay(n),
        (None, nam, _) if !nam.is_empty() => V::Chu(nam.clone()),
        (None, _, chu) if !chu.is_empty() => V::Chu(chu.clone()),
        _ => V::Rong,
    }
}

/// `ra_soat.chuoi_dien_tich`
pub fn chuoi_dien_tich(v: &V) -> Kq<String> {
    if v.trong() {
        return Ok(String::new());
    }
    match o::so(v) {
        Some(x) => Ok(o::g10(x)),
        None => Ok(cat(&py::nfc(&v.str()?)).to_string()),
    }
}

/// `ra_soat.dien_tich_tu_o`; Loi::GiaTri = câu báo ô sai
pub fn dien_tich_tu_o(s: &V, goc: &V) -> Kq<V> {
    let s = nfc_hoac(s)?;
    if s == chuoi_dien_tich(goc)? {
        return Ok(goc.clone());
    }
    if s.is_empty() {
        return Ok(V::Rong);
    }
    let mut so = s.replace(' ', "");
    let (phay, cham) = (so.rfind(','), so.rfind('.'));
    if phay.is_some() && cham.is_some() {
        let tp = phay.max(cham).unwrap_or(0); // dấu đứng sau cùng là phần thập phân
        let nguyen = so.get(..tp).unwrap_or("").replace([',', '.'], "");
        so = format!("{nguyen}.{}", so.get(tp + 1..).unwrap_or(""));
    } else if so.matches(',').count() == 1 {
        so = so.replace(',', ".");
    }
    let Some(x) = py::float(&so) else {
        return Err(Loi::GiaTri(format!("\"{s}\" không phải số (ví dụ 12.5)")));
    };
    if !x.is_finite() || x < 0.0 {
        return Err(Loi::GiaTri(format!("\"{s}\" không phải diện tích (số từ 0 trở lên)")));
    }
    Ok(V::Thuc(x))
}

/// `ra_soat.gia_tri_widget`
pub fn gia_tri_widget(col: &str, v: &V) -> Kq<String> {
    if DATE_COLS.contains(&col) {
        if let Some(n) = la_ngay(v)? {
            return hien_ngay(n);
        }
        let nam = nam_sinh(v);
        return Ok(if !nam.is_empty() || col != COT_NGAY_SINH {
            nam
        } else {
            cat(&v.str_hoac()?).to_string()
        });
    }
    if NUM_COLS.contains(&col) {
        return chuoi_dien_tich(v);
    }
    v.str_hoac()
}

/// `ra_soat.o_ngay_D` → (giá trị ô lịch, tooltip)
pub fn o_ngay_d(v: &V) -> Kq<(String, Option<String>)> {
    let (ngay, nam, chu) = ngay_cho_lich(v)?;
    if let Some(n) = ngay {
        return Ok((n.iso(), None));
    }
    let cu = if nam.is_empty() { chu } else { nam };
    let goi_y = (!cu.is_empty()).then(|| format!("Giá trị cũ không đọc được thành ngày: \"{cu}\" — chọn ngày đúng"));
    Ok((String::new(), goi_y))
}

/// `ra_soat.gia_tri_D`
pub fn gia_tri_d(s: &V, goc: &V) -> Kq<Result<V, LoiO>> {
    let s = nfc_none(s)?;
    if s.is_empty() {
        if goc.ngay().is_none() && la_ngay(goc)?.is_some() {
            return khong_chac("so date với datetime");
        }
        if goc.ngay().is_some_and(|n| !trong_khoang(n)) {
            return Ok(Ok(goc.clone()));
        }
        return Ok(Ok(ngay_tu_lich(None, &ngay_cho_lich(goc)?)));
    }
    Ok(match doc_ngay_iso(&s)? {
        None => Err(LoiO::moi("form.D", format!("\"{s}\" không phải ngày (yyyy-mm-dd)"))),
        Some(n) if !trong_khoang(n) => Err(LoiO::moi("form.D", "Ngày phải trong khoảng năm 1800–2100.")),
        Some(n) => Ok(V::Ngay(n)),
    })
}

// ---------------------------------------------------------------- thay đổi, cảnh báo, xóa, chép
fn chuan_o(v: &V) -> V {
    match v.that() {
        V::Rong => V::from(""),
        V::Chu(s) => V::Chu(py::nfc(s).into_owned()),
        x => x.clone(),
    }
}

/// `ra_soat.tinh_thay_doi`
pub fn tinh_thay_doi(row: &Tu, vals: &Tu, status: &V, note: &V) -> Kq<Tu> {
    let mut doi = Tu::default();
    for (c, v) in &vals.0 {
        let v = chuan_o(v);
        if !v.bang(&chuan_o(get(row, c)))? {
            doi.0.push((c.clone(), v));
        }
    }
    if !status.bang(o::o(row, "_trang_thai")?)? {
        dat(&mut doi, "_trang_thai", status.clone());
    }
    let note = chuan_o(note);
    if !note.bang(&chuan_o(o::o(row, "_ghi_chu_kiem")?))? {
        dat(&mut doi, "_ghi_chu", note);
    }
    Ok(doi)
}

/// Các vấn đề của dòng: chuỗi ' | ' của bảng hay danh sách của Bước 4.
fn cac_van_de(row: &Tu) -> Kq<Vec<&str>> {
    match get(row, "_issues") {
        v if !v.co() => Ok(Vec::new()),
        V::Chu(s) => Ok(s.split(" | ").filter(|x| !x.is_empty()).collect()),
        v => o::cac_chu(v),
    }
}

/// `ra_soat.hang_cho_canh_bao`
pub fn hang_cho_canh_bao(row: &Tu) -> Kq<Tu> {
    let mut r = row.clone();
    let iss = match get(row, "_issues") {
        v if !v.co() => V::Ds(Vec::new()),
        V::Chu(_) => o::ds_chu(cac_van_de(row)?),
        v => v.clone(),
    };
    dat(&mut r, "_issues", iss);
    if r.lay("_fields_src").is_none() {
        dat(&mut r, "_fields_src", V::Tu(Tu::default()));
    }
    Ok(r)
}

mau!(SO_KHAC, r"Số giấy tờ trên GCN \((\d+)\) khác GT \((\d+)\)");
mau!(
    CHUYEN_QUYEN,
    r"tang\s*cho|thua\s*ke|chuyen\s*nhuong|chuyen\s*quyen|nhan\s*chuyen|tai\s*san\s*rieng|phan\s*chia"
);
const REL_DO: [&str; 3] = ["Trên GCN, thiếu GT", "Không đọc được người nào", "Thẻ không đọc được số định danh"];
const REL_XANH: [&str; 4] = [
    "Chủ trên GCN (",
    "Chỉ có GT, chưa thấy tên trên GCN",
    "Đơn ĐKĐĐ và thẻ CCCD lệch",
    "Trên GCN; thẻ GT là người sử dụng hiện tại (O/P/Q)",
];
const ISSUE_VANG: [&str; 7] = [
    "mờ",
    "viết tay",
    "không đọc được",
    "hai lượt đọc",
    "không chuẩn hóa",
    "không đủ ngày",
    "suy ra từ dòng thôn",
];

fn khong_khop_hay_chuyen_quyen(row: &Tu, rel: &str, van_de: &[&str]) -> Kq<bool> {
    if REL_XANH.iter().any(|x| rel.starts_with(x)) || rel.contains("số gần giống") {
        return Ok(true);
    }
    for i in van_de {
        let v = Van::moi(*i);
        let cung_loai = SO_KHAC.tim(&v)?.is_some_and(|m| m.het(1) - m.dau(1) == m.het(2) - m.dau(2));
        if cung_loai || i.contains("số giấy tờ ở phần biến động") || CHUYEN_QUYEN.co(&chu::fold(i))? {
            return Ok(true);
        }
    }
    CHUYEN_QUYEN.co(&chu::fold(&o::chu(row, "AB")?))
}

fn doc_mo(row: &Tu, c: &str) -> Kq<bool> {
    let src = get(row, "_fields_src");
    if !src.co() {
        return Ok(false);
    }
    let o = get(tu(src)?, c);
    if !o.co() {
        return Ok(false);
    }
    match get(tu(o)?, "conf") {
        V::Rong => Ok(false),
        v => o::so(v).map_or_else(|| khong_chac("conf không phải số"), |x| Ok(x < 70.0)),
    }
}

/// `ra_soat.muc_canh_bao`: 'do' / 'xanh' / 'vang' / ''
pub fn muc_canh_bao(row: &Tu) -> Kq<&'static str> {
    let la_don = la_dong_ddk(row)?;
    let trong = |c: &str| get(row, c).trong() && KEY_COLS.contains(&c) && !(c == "D" && la_don);
    let rel = match get(row, "_rel") {
        v if v.co() => chi_chu(v)?,
        _ => "",
    };
    if get(row, "_phan_loai").chu() == Some("Chưa OCR xong")
        || !get(row, "_file_gcn").co()
        || !get(row, "_file_gt").co()
        || REL_DO.iter().any(|x| rel.starts_with(x))
        || ["C", "T", "U"].into_iter().all(trong)
        || ["H", "I", "J"].into_iter().all(trong)
    {
        return Ok("do");
    }
    let van_de = cac_van_de(row)?;
    if khong_khop_hay_chuyen_quyen(row, rel, &van_de)? {
        return Ok("xanh");
    }
    let mut vang = KEY_COLS.into_iter().any(trong);
    for (c, _) in DATA_COLUMNS {
        vang = vang || doc_mo(row, c)?;
    }
    vang = vang || van_de.iter().any(|i| ISSUE_VANG.iter().any(|k| i.contains(k)));
    Ok(if vang { "vang" } else { "" })
}

/// `re.fullmatch(r'.+#<duoi>', id)`: phần sau dấu # cuối; `.` không khớp xuống dòng.
pub(crate) fn duoi_id(id: &str) -> Option<&str> {
    let (dau, duoi) = id.rsplit_once('#')?;
    (!dau.is_empty() && !dau.contains('\n')).then_some(duoi)
}

/// Dòng máy đọc: `.+#[1-9]\d*`
fn dong_may(id: &str) -> bool {
    duoi_id(id).is_some_and(|d| {
        let mut c = d.chars();
        c.next().is_some_and(|x| matches!(x, '1'..='9')) && c.all(py::la_d)
    })
}

/// `ra_soat.ly_do_khong_xoa`
pub fn ly_do_khong_xoa(rows: &[V], row: &Tu) -> Kq<Option<String>> {
    let (id, ma) = (o::o(row, "_id")?, o::o(row, "_ma_ho_so")?);
    if !id.co() {
        return Ok(Some("Dòng không có ID dòng — xóa bằng Excel.".to_string()));
    }
    let id = chi_chu(id)?;
    if duoi_id(id) == Some("0") {
        return Ok(Some(format!(
            "{id} là dòng chờ của hồ sơ lỗi khi OCR — Bước 4 tự đặt Loại bỏ khi OCR lại; không cần thì đặt Loại bỏ."
        )));
    }
    if !dong_may(id) {
        return Ok(None);
    }
    for r in rows {
        let r = tu(r)?;
        if o::o(r, "_ma_ho_so")?.bang(ma)? {
            let k = o::o(r, "_id")?;
            let k = if k.co() { chi_chu(k)? } else { "" };
            if k != id && dong_may(k) {
                return Ok(None);
            }
        }
    }
    Ok(Some(format!(
        "{id} là dòng máy đọc cuối cùng của hồ sơ {}: xóa thì lần OCR mới sau Bước 4 thêm lại cả hồ sơ — đặt Loại bỏ thay vì xóa.",
        ma.str()?
    )))
}

/// `ra_soat.file_anh`
pub fn file_anh(row: &Tu, rows: &[V]) -> Kq<(V, V)> {
    let co = |r: &Tu| get(r, "_file_gcn").co() || get(r, "_file_gt").co();
    let hai = |r: &Tu| (get_chu(r, "_file_gcn"), get_chu(r, "_file_gt"));
    if co(row) {
        return Ok(hai(row));
    }
    for r in rows {
        let r = tu(r)?;
        if get(r, "_ma_ho_so").bang(get(row, "_ma_ho_so"))? && co(r) {
            return Ok(hai(r));
        }
    }
    Ok((V::from(""), V::from("")))
}

/// `ra_soat.dong_chep`
pub fn dong_chep(row: &Tu, rows: &[V]) -> Kq<Tu> {
    let mut moi = Tu::default();
    for (c, _) in DATA_COLUMNS {
        dat(&mut moi, c, get_chu(row, c));
    }
    let (gcn, gt) = file_anh(row, rows)?;
    dat(&mut moi, "_ma_ho_so", o::o(row, "_ma_ho_so")?.clone());
    dat(&mut moi, "_file_gcn", gcn);
    dat(&mut moi, "_file_gt", gt);
    dat(&mut moi, "_trang_thai", STATUS_CHUA);
    dat(&mut moi, "_ghi_chu", format!("Chép từ dòng {}", o::o(row, "_id")?.str()?));
    Ok(moi)
}

// ---------------------------------------------------------------- form
/// Độ rộng ô trên form.
#[derive(Clone, Copy)]
pub enum Rong {
    Phan(i64),
    Gian,
}

type Hang = (&'static [&'static str], &'static [Rong]);

const R1: Rong = Rong::Phan(1);
const R2: Rong = Rong::Phan(2);
const RONG_DAT: &[Rong] = &[Rong::Phan(100), Rong::Phan(116), Rong::Gian];
const HANG_DAT: [Hang; 4] = [
    (&["X", "AY"], &[R2, R1]),
    (&["Z", "AA", "AB"], RONG_DAT),
    (&["AE", "AF", "AG"], RONG_DAT),
    (&["AJ", "AK", "AL"], RONG_DAT),
];
const HANG_NGUOI: [Hang; 8] = [
    (&["C", "D", "E"], &[R1, R1, R1]),
    (&["H", "K"], &[R2, R1]),
    (&["I", "J", "AZ"], &[R1, R1, R1]),
    (&["L", "M", "N"], &[R2, R1, R1]),
    (&["O", "P"], &[R2, R1]),
    (&["Q", "R"], &[R2, R1]),
    (&["T", "U"], &[R1, R1]),
    (&["V", "W"], &[R1, R1]),
];
const HANG_NGUOI_DON: [Hang; 5] = [
    (&["C", "H"], &[R1, R2]),
    (&["I", "J", "K"], &[R1, R1, R1]),
    (&["L"], &[R1]),
    (&["T", "U"], &[R1, R1]),
    (&["V", "W"], &[R1, R1]),
];

/// `ra_soat.hang_form`
pub fn hang_form(ddk: bool) -> impl Iterator<Item = Hang> {
    let nguoi: &[Hang] = if ddk { &HANG_NGUOI_DON } else { &HANG_NGUOI };
    nguoi.iter().copied().chain(HANG_DAT)
}

/// `ra_soat.c_dong_don`; `ma_xa` của địa bàn (trống được)
pub fn c_dong_don(vals: &Tu, goc: &Tu, ma_xa: &str) -> Kq<String> {
    let lay = |c: &str| vals.lay(c).unwrap_or_else(|| get(goc, c)).str_hoac();
    Ok(c_dong(ma_xa, &lay("V")?, &lay("W")?, &lay("T")?, &lay("U")?))
}

/// `ra_soat.gia_tri_form` → (giá trị ghi bảng, lỗi diện tích); LoiO = FormSai
pub fn gia_tri_form(form: &Tu, goc: &Tu, la_don: bool, ma_xa: &str) -> Kq<Result<(Tu, Vec<String>), LoiO>> {
    let cot: Vec<&str> = hang_form(la_don).flat_map(|h| h.0.iter().copied()).collect();
    let mut la: Vec<&str> = form.0.iter().map(|x| x.0.as_ref()).filter(|c| !cot.contains(c)).collect();
    if !la.is_empty() {
        la.sort_unstable();
        let la = la.join(", ");
        return Ok(Err(LoiO::moi(
            "form",
            format!("Cột không có trên form của dòng này: {}", o::dau(&la, 80)),
        )));
    }
    let (mut vals, mut loi_so) = (Tu::default(), Vec::new());
    for (c, s) in &form.0 {
        let (c, g) = (c.as_ref(), get(goc, c));
        let v = match c {
            "C" if la_don => continue,
            "D" => match gia_tri_d(s, g)? {
                Ok(v) => v,
                Err(e) => return Ok(Err(e)),
            },
            COT_NGAY_SINH => ngay_sinh_tu_o(s, g)?,
            _ if NUM_COLS.contains(&c) => match dien_tich_tu_o(s, g) {
                Ok(v) => v,
                Err(Loi::GiaTri(cau)) => {
                    loi_so.push(format!("{c}: {cau}"));
                    continue;
                }
                Err(e) => return Err(e),
            },
            COT_GIOI_TINH => {
                let v = nfc_none(s)?;
                if v.is_empty() || v == nfc_none(g)? {
                    g.clone() // chưa chọn, hay giá trị đang có gửi lại nguyên
                } else if GIOI_TINH.contains(&v.as_str()) {
                    V::Chu(v)
                } else {
                    return Ok(Err(LoiO::moi("form.K", "Giới tính phải là Nam hoặc Nữ (để trống = giữ nguyên).")));
                }
            }
            _ if COT_LOAI_DAT.contains(&c) => V::Chu(chuan_loai_dat(&s.str_hoac()?)),
            _ => V::Chu(nfc_none(s)?),
        };
        dat(&mut vals, c, v);
    }
    if la_don && loi_so.is_empty() {
        let c = c_dong_don(&vals, goc, ma_xa)?;
        dat(&mut vals, "C", c);
    }
    loi_so.sort_unstable();
    Ok(Ok((vals, loi_so)))
}

/// `ra_soat.dong_json`
pub fn dong_json(r: &Tu, cung_ho_so: &[V]) -> Kq<Tu> {
    let van_de = o::chu(r, "_issues")?;
    let van_de: Vec<&str> = van_de.split(" | ").filter(|x| !x.is_empty()).collect();
    let mut vang = match get(r, "_yellow") {
        v if v.co() => o::cac_chu(v)?,
        _ => Vec::new(),
    };
    vang.sort_unstable();
    let mut ra = Tu::default();
    for k in ["_id", "_ma_ho_so", "_trang_thai"] {
        dat(&mut ra, k, o::o(r, k)?.clone());
    }
    for k in ["_ghi_chu_kiem", "_phan_loai"] {
        dat(&mut ra, k, o::hoac_chu(get(r, k)));
    }
    dat(&mut ra, "_issues", o::ds_chu(van_de));
    dat(&mut ra, "_yellow", o::ds_chu(vang));
    dat(&mut ra, "muc", muc_canh_bao(r)?);
    dat(&mut ra, "la_dong_don", la_dong_ddk(r)?);
    dat(&mut ra, "ly_do_khong_xoa", ly_do_khong_xoa(cung_ho_so, r)?.unwrap_or_default());
    for c in cot_form() {
        let v = r.lay(c).unwrap_or(&V::Rong);
        if c == "D" {
            let (x, goi_y) = o_ngay_d(v)?;
            dat(&mut ra, c, x);
            if let Some(g) = goi_y {
                dat(&mut ra, "_goi_y_D", g);
            }
        } else {
            dat(&mut ra, c, gia_tri_widget(c, v)?);
        }
    }
    Ok(ra)
}

// ---------------------------------------------------------------- danh sách chọn
/// `ra_soat.dem_loai_dat` → {mã: số lần} theo thứ tự gặp
pub fn dem_loai_dat(rows: &[V]) -> Kq<Vec<(String, i64)>> {
    let mut dem = Dict::default();
    for r in rows {
        let r = tu(r)?;
        for c in COT_LOAI_DAT {
            let v = chuan_loai_dat(&o::chu(r, c)?);
            if !v.is_empty() {
                *dem.mac_dinh(&v, || 0) += 1;
            }
        }
    }
    Ok(dem.ds)
}

/// Chèn giá trị đang có ngoài danh sách ngay sau ô trống.
fn chen_hien(mut ds: Vec<String>, hien: &str) -> Vec<String> {
    if !ds.iter().any(|x| x == hien) {
        ds.insert(1, hien.to_string());
    }
    ds
}

/// `ra_soat.lua_chon_loai_dat`
pub fn lua_chon_loai_dat(hien: &str, ma_khac: &[&str], dem: &[(String, i64)]) -> Vec<String> {
    let mut khac: Vec<&str> = o::bo_trung(ma_khac.iter().copied())
        .into_iter()
        .filter(|m| !LOAI_DAT_PHO_BIEN.contains(m))
        .collect();
    khac.sort_unstable();
    let goc: Vec<&str> = LOAI_DAT_PHO_BIEN.into_iter().chain(khac).collect();
    let vt: HashMap<&str, usize> = goc.iter().enumerate().map(|(i, m)| (*m, i)).collect();
    let mut hay: Vec<(i64, usize, &str)> = dem
        .iter()
        .filter(|(m, n)| !m.is_empty() && *n > 0)
        .map(|(m, n)| (-n, vt.get(m.as_str()).copied().unwrap_or(goc.len()), m.as_str()))
        .collect();
    hay.sort_unstable();
    let ds = o::bo_trung(hay.into_iter().map(|x| x.2).chain(goc));
    let ds = std::iter::once("").chain(ds).map(str::to_string).collect();
    chen_hien(ds, hien)
}

/// Danh mục cố định của ô chọn (`ra_soat.LUA_CHON_CO_DINH`)
fn lua_chon_co_dinh(cot: &str) -> Option<&'static [&'static str]> {
    Some(match cot {
        "I" => &["Chết"],
        "R" => &["Cho/ Tặng", "Chuyển Nhượng", "Thừa Kế"],
        "M" => &["Hộ gia đình", "Vợ chồng", "Đồng sử dụng", "Cộng đồng dân cư", "Tổ chức", "Cá nhân"],
        "N" => &["Cá nhân", "Chủ hộ", "Chồng", "Vợ", "Người đại diện", "Thành viên"],
        "AB" | "AG" | "AL" => &[
            "Công nhận QSDĐ như giao đất có thu tiền sử dụng đất",
            "Công nhận QSDĐ như giao đất không thu tiền sử dụng đất",
            "Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất",
            "Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất",
        ],
        _ => return None,
    })
}

/// `ra_soat.lua_chon`
pub fn lua_chon(cot: &str, hien: &str, goi_y_x: &[&str]) -> Kq<Vec<String>> {
    let ds: &[&str] = if cot == "X" {
        goi_y_x
    } else {
        match lua_chon_co_dinh(cot) {
            Some(ds) => ds,
            None => return khong_chac("cột không có danh mục"),
        }
    };
    let ds = std::iter::once("").chain(o::bo_trung(ds.iter().copied())).map(str::to_string);
    Ok(chen_hien(ds.collect(), hien))
}

/// `ra_soat.dia_chi_cac_thon`
/// — xã mới là phường ("Phường …") thì "TDP <tên>, …" (tổ dân phố, 28/11/2026)
pub fn dia_chi_cac_thon(thon: &[&str], xa: &str, tinh: &str) -> Vec<String> {
    let chu = if xa.starts_with("Phường") { "TDP" } else { "Thôn" };
    let co = thon.iter().filter(|t| !t.is_empty());
    co.map(|t| format!("{chu} {t}, {xa}, {tinh}")).collect()
}

/// `ra_soat.dia_chi_cua_thon` với `ten` = thôn trong thon.json, `ds` = địa chỉ cùng thứ tự
pub fn dia_chi_cua_thon(thon: &str, ten: &[&str], ds: &[&str]) -> String {
    let khoa = chuan_tdp(thon);
    let ten: Vec<&&str> = ten.iter().filter(|t| !t.is_empty()).collect();
    if khoa.is_empty() || ten.len() != ds.len() {
        return String::new();
    }
    let khop = ten.iter().zip(ds).find(|(t, _)| chuan_tdp(t) == khoa);
    khop.map_or(String::new(), |(_, dc)| (*dc).to_string())
}

/// `ra_soat.lua_chon_dia_chi` với danh sách địa chỉ theo thôn của địa bàn
pub fn lua_chon_dia_chi(rows: &[V], theo_thon: &[&str]) -> Kq<Vec<String>> {
    if !theo_thon.is_empty() {
        return Ok(o::bo_trung(theo_thon.iter().copied()).into_iter().map(str::to_string).collect());
    }
    let mut dem: HashMap<String, i64> = HashMap::new();
    for r in rows {
        *dem.entry(cat(&o::chu(tu(r)?, "X")?).to_string()).or_default() += 1;
    }
    let mut ds: Vec<(i64, String)> = dem.into_iter().filter(|x| !x.0.is_empty()).map(|(x, n)| (-n, x)).collect();
    ds.sort_unstable();
    Ok(ds.into_iter().map(|x| x.1).collect())
}

/// `ra_soat.dia_chi_cua_phien`
pub fn dia_chi_cua_phien(ma_phien: &str, thon: &[&str], ds: &[&str]) -> String {
    let ten: Vec<&&str> = thon.iter().filter(|t| !t.is_empty()).collect();
    if ten.len() != ds.len() {
        return String::new();
    }
    let ma = ma_phien.strip_prefix("ocr_").or_else(|| ma_phien.strip_prefix("ddk_"));
    let khop = ten
        .iter()
        .zip(ds)
        .find(|(t, _)| chu::loi_don_vi(t).is_empty() && ma == Some(chuan_hoa_ten(&ten_don_vi(t)).as_str()));
    khop.map_or(String::new(), |(_, dc)| (*dc).to_string())
}

/// `ra_soat.vi_tri_gioi_tinh`
pub fn vi_tri_gioi_tinh(v: &V) -> Kq<Option<i64>> {
    Ok(match nfc_hoac(v)?.to_lowercase().as_str() {
        "nam" => Some(0),
        "nữ" | "nu" => Some(1),
        _ => None,
    })
}

// ---------------------------------------------------------------- hồ sơ đã làm (Biểu 1)
/// Danh sách đã làm của địa bàn (da_lam.DaLam): khóa → dòng.
pub struct DaLam<'a> {
    pub ten: &'a str,
    pub ma: &'a Tu,
    pub to_thua: &'a Tu,
}

/// `da_lam.khoa_ma`
pub fn khoa_ma(ma: &str) -> String {
    let s = noi_tu(&py::nfc(ma));
    if s.chars().any(|c| py::isdigit(c.encode_utf8(&mut [0; 4]))) {
        khoa_ma_ho_so(&s)
    } else {
        String::new()
    }
}

/// `da_lam.khoa_to_thua`
pub fn khoa_to_thua(to: &V, thua: &V) -> Kq<String> {
    Ok(crate::to::khoa_to_thua(&o::chu_none(to)?, &o::chu_none(thua)?))
}

fn cac_dong<'a>(d: &'a Tu, khoa: &str) -> Kq<&'a [V]> {
    d.lay(khoa).map_or(Ok(&[]), V::ds)
}

/// `ra_soat.da_lam_cua_phien`
pub fn da_lam_cua_phien(rows: &[V], dl: Option<&DaLam>, canh_bao: &V) -> Kq<Tu> {
    let (mut theo_ma, mut to_thua) = (Dict::default(), Vec::new());
    for r in rows.iter().filter(|_| dl.is_some()) {
        let (r, Some(dl)) = (tu(r)?, dl) else { break };
        if get(r, "_trang_thai").chu() == Some(STATUS_LOAI) {
            continue;
        }
        let mut ds = cac_dong(dl.ma, &khoa_ma(&o::chu(r, "C")?))?;
        if ds.is_empty() {
            ds = cac_dong(dl.ma, &khoa_ma(&o::chu(r, "_ma_ho_so")?))?;
        }
        if !ds.is_empty() {
            let dong = ds.iter().map(|d| d.o("dong").cloned()).collect::<Kq<Vec<V>>>()?;
            theo_ma.mac_dinh(o_chu(r, "_ma_ho_so")?, || V::Ds(dong));
            continue;
        }
        if let Some(d) = cac_dong(dl.to_thua, &khoa_to_thua(get(r, "V"), get(r, "W"))?)?.first() {
            let d = tu(d)?;
            if o::o(d, "ma")?.co() {
                let o = |k| Ok(o::o(d, k)?.clone());
                to_thua.push(V::Bo(vec![get(r, "_id").clone(), o("to_thua")?, o("ma")?, o("dong")?]));
            }
        }
    }
    let mut ra = Tu::default();
    dat(&mut ra, "ten", dl.map_or("", |d| d.ten));
    dat(&mut ra, "canh_bao", canh_bao.clone());
    dat(&mut ra, "ma", theo_ma.v());
    dat(&mut ra, "to_thua", to_thua);
    Ok(ra)
}
