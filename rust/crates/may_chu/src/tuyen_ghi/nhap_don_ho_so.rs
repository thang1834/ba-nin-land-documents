//! POST /api/v1/dia-ban/{id}/nhap-don/luu-ho-so (routers/nhap_don.luu_ho_so → trung_tam/don_phien.ghi_phien): hộp "Lưu vào hồ sơ đơn
//! ĐKĐĐ" của trang Nhập đơn trên bản web — đơn đã lưu (don_dkdd, có "<Mã> - GCN.pdf" + "<Mã> - GT.pdf" trong kho tệp và ô nhập ở
//! form.than) ghi THẲNG vào phiên ddk_<thôn>: hồ sơ (JSON + hai PDF), dòng Biểu 01 "Đã kiểm" ở mọi bảng rà soát đang dùng của phiên,
//! hai PDF vào hồ sơ quét đơn ĐKĐĐ của thôn, manifest + tổng kết của phiên, hẹn ghi sổ theo dõi nền — rồi đơn thành Đã chuyển.
//!
//! Làm đúng các bước của bản Python, cùng thứ tự lệnh ghi:
//! - tiếp nhận hai PDF trong thư mục tạm bằng `buoc_4_chung::ingest_bo_sung` (như `ingest.ingest_supplement`); phần kiểm "dựng được ảnh
//!   trang" của bản Python (pdfium) ở đây là lopdf: đọc được, không mã hóa, số trang theo cây trang = /Count của gốc cây — khác đi thì
//!   nhường (bản Python ghi câu lỗi của pdfium); số trang của tệp hồ sơ (`images.so_trang`, pdfium) cũng đếm bằng lopdf;
//! - JSON hồ sơ + dòng như `core/don_phien.dung_ho_so` (`don_tu_form`, `nguoi_tu_cccd`, `loi::don::build_rows_don`, đối chiếu sổ theo dõi
//!   `don_dkdd.compare_register`): bản Python dựng file sổ tạm (`theo_doi.dung_file`, chỉ các thửa của đơn) rồi đọc lại; ở đây đọc thẳng
//!   theo_doi_thua với đúng phép đổi kiểu của lượt ghi / đọc xlsx đó (chuỗi số ở cột tờ / thửa thành số, ô lỗi `#N/A`… thành trống, dòng
//!   "Hồ sơ OCR" sang sheet khác) — giá trị lượt đó có thể đổi khác (số thực, số không phải chữ, ký tự điều khiển, ô dict / list) thì nhường;
//! - manifest / tổng kết gộp bằng `buoc_4_chung::gop_manifest` / `gop_tong_ket`; dòng bảng: `so_sach::ra_soat::tao` rồi `doc` (như
//!   `review.write_review` rồi `read_review(full=True)`), đặt "Đã kiểm" + ghi chú, áp vào bảng bằng `tho_ocr_xong::ap_bang`.
//!
//! `tong_ket.dia_ban` = `config.LOCALITY` của tiến trình Python. Máy chủ không chọn địa bàn (None) → bản Rust ghi null; nguồn của
//! `config.choose_locality` (biến `GTDD_DIA_BAN`, `<GTDD_DATA_ROOT hay gốc dự án>/data/cau_hinh.json`) cho ra một địa bàn hay đọc không
//! chắc → nhường Python trước lệnh ghi đầu tiên ([`co_dia_ban_chon`] — cửa chạy cùng thư mục với banin-api; `GTDD_DIA_BAN` /
//! `GTDD_DATA_ROOT` nằm ở trung_tam.env mà cả hai đơn vị cùng đọc — banin-api còn đọc thêm /etc/banin/rust.env, cửa thì không).
//!
//! Nhường Python (mọi chỗ đều TRƯỚC lệnh ghi đầu tiên có số id — trừ khóa gửi lại khoa_lap): đơn đang mở `don_id` còn ảnh phải xử lý
//! hay chưa có phien.json (KhoDon cắt thẻ / đọc QR bằng OpenCV), kết quả đọc thẻ giữ kèm đơn không đúng số CCCD mà đơn có ảnh thẻ (bản
//! Python đọc lại hai mặt thẻ bằng OCR), tệp không còn trên đĩa (bản Python tải từ Drive), PDF lopdf không đọc / đếm trang khác, tiếp nhận
//! có mục lỗi / không ra hồ sơ của mã (bản Python 422 loi_pdf kèm câu của pdfium), đơn chung quyền (DonWeb), giá trị dạng lạ ở form /
//! kết quả đọc thẻ / manifest / tổng kết / sổ theo dõi / bảng rà soát của phiên.

use std::cell::Cell;
use std::collections::{HashMap, HashSet};
use std::path::{Path, PathBuf};
use std::sync::LazyLock;

use cau_hinh::json as cj;
use hyper::StatusCode;
use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use regex::Regex;
use serde_json::json;
use sqlx::Row;

use super::don as dk;
use super::nhap::{bang as bang_py, chuan_duong, jsonb, sach_sau};
use super::nhap_don_giay::{DonWeb, doc_don_web, sai_o, tu_json};
use super::nhap_don_phien as ph;
use super::tho_ocr_xong::{BangVao, Dem, ap_bang, doc_dong};
use super::{Ghi, Than, TraLoi, tra_v};
use crate::bang_py::{DON_CAU_DA_CHUYEN_HS, DON_GHI_CHU_NHAP_DON, DON_NGUON_NHAP_DON};
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::sql_gio_vn;
use crate::tuyen::ban_do::json::J;
use crate::tuyen::cau_hinh_app::cau_hinh_cua;
use crate::tuyen::ra_soat_dong as rd;

/// don_phien.BANG_CHINH — tên bảng chính của phiên trên máy chủ (config.khoa_bang)
const BANG_CHINH: &str = "ra_soat.xlsx";
/// review.STATUS_DONE
const DA_KIEM: &str = "Đã kiểm";
/// don_dkdd.DOSSIER_TYPE
const LOAI: &str = loi::quy_tac::LOAI_HO_SO;
/// Các cột sổ mà doi_chieu_so đọc (don_dkdd._NUMBER_COLUMNS — "Số CCCD" đã bỏ khỏi sổ nên luôn trống) và cột chọn sheet (la_dong_ocr).
const COT_TO: &str = "Số tờ bản đồ";
const COT_THUA: &str = "Số thứ tự thửa đất";
const COT_CHU: &str = "Chủ sử dụng xác minh";
const COT_SHEET: &str = "Sheet nguồn";
/// 2_gcn_tracker.SHEET_OCR: dòng này sang sheet HỒ SƠ OCR (doi_chieu_so chỉ đọc THEO DÕI)
const SHEET_OCR: &str = "Hồ sơ OCR";
/// openpyxl ERROR_CODES: chuỗi này ghi thành ô lỗi, _chu_o đọc lại thành ''
const MA_LOI_O: [&str; 7] = ["#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A"];

/// 2_gcn_tracker.SO_RE
static SO_RE: LazyLock<Option<Regex>> = LazyLock::new(|| Regex::new(r"^-?(0|[1-9]\d*)(\.\d+)?$").ok());
/// `datetime.strptime(s, '%d/%m/%Y')` (biểu thức của _strptime)
static NGAY_QR: LazyLock<Option<Regex>> =
    LazyLock::new(|| Regex::new(r"^(3[01]|[12][0-9]|0[1-9]|[1-9]| [1-9])/(1[0-2]|0[1-9]|[1-9])/([0-9]{4})$").ok());

fn nhuong(vi: &'static str) -> Loi {
    Loi::Nhuong(vi)
}

/// Lỗi của crate thuần (loi / so_sach / buoc_4_chung): dạng bản Rust chưa chắc làm trùng → nhường.
fn kc<T, E>(r: Result<T, E>) -> Kq<T> {
    r.map_err(|_| nhuong("phần dựng hồ sơ nhường (dạng chưa chắc làm trùng bản Python)"))
}

type Dict = Vec<(Box<str>, J)>;

/// `str(v or '')` của giá trị đọc từ JSON; list / dict (str() ra repr) → nhường.
fn str_py(v: Option<&J>) -> Kq<String> {
    match v {
        None => Ok(String::new()),
        Some(x) if !ph::dung(x) => Ok(String::new()),
        Some(J::Chu(s)) => Ok(s.to_string()),
        Some(J::So(n)) => Ok(n.to_string()),
        Some(J::Dung(_)) => Ok("True".to_string()),
        Some(J::Thuc(x)) => Ok(loi::py::repr(*x)),
        Some(_) => Err(nhuong("giá trị là list / dict (str() của Python ra repr)")),
    }
}

/// `v or ''`
fn hoac_rong(v: Option<&J>) -> V {
    match v {
        Some(x) if ph::dung(x) => x.v(),
        _ => V::from(""),
    }
}

/// `{**a, k: v}` cho dict dạng cặp.
fn dat(t: &mut Dict, k: &str, v: J) {
    match t.iter_mut().find(|(x, _)| &**x == k) {
        Some(x) => x.1 = v,
        None => t.push((k.into(), v)),
    }
}

// ------------------------------------------------------------------------------------------------------------ dựng hồ sơ (core/don_phien)
/// `don_dkdd._field(raw, value, None)`
fn truong(raw: &str, value: Option<V>) -> V {
    let raw = loi::py::noi_tu(raw);
    let status = if raw.is_empty() { "trong" } else { "doc_duoc" };
    let mut t = Tu::default();
    t.dat("raw", raw.as_str());
    t.dat("value", value.unwrap_or_else(|| V::from(raw)));
    t.dat("src", V::Rong);
    t.dat("status", status);
    V::Tu(t)
}

/// `don_tu_form(mau, d)`: ô nhập (nhap_don_form.chuan_bi) → dict cùng dạng don_dkdd.parse_application_pages. `hom_nay`: ngày ký dd/mm/yyyy.
fn don_tu_form(mau: &str, d: &Tu, hom_nay: &str) -> loi::Kq<V> {
    use don::chu::gon;
    const KHOA: [&str; 7] = ["thua", "to", "dia_chi", "dien_tich", "loai_dat", "thoi_han", "nguon_goc"];
    let (ds, thoi_diem): (Vec<[String; 7]>, String) = if mau == "nnN" {
        let mut ds = Vec::new();
        for t in don::chu::cac_thua(d)? {
            let mut x: [String; 7] = Default::default();
            for (o, k) in x.iter_mut().zip(KHOA) {
                *o = gon(t.lay(k))?;
            }
            ds.push(x);
        }
        (ds, String::new())
    } else {
        let mut x: [String; 7] = Default::default();
        for (o, k) in x
            .iter_mut()
            .zip(["thua", "to", "dia_chi_thua", "dien_tich", "loai_dat", "thoi_han", "nguon_goc"])
        {
            *o = gon(d.lay(k))?;
        }
        (vec![x], don::chu::thoi_diem(d.lay("thoi_diem"))?)
    };
    let ho_ten = gon(d.lay("ho_ten"))?;
    let so = i64::try_from(ds.len()).unwrap_or(0);
    let mut thua = Vec::with_capacity(ds.len());
    for [th, to, dc, dt, ld, han, ng] in &ds {
        let mut t = Tu::default();
        t.dat("so_thua", truong(th, Some(V::from(loi::ma::so_to_thua(th)))));
        t.dat("so_to", truong(to, Some(V::from(loi::ma::so_to_thua(to)))));
        t.dat("dia_chi", truong(dc, None));
        t.dat("dien_tich", truong(dt, loi::so::parse_area(dt).map(V::Thuc)));
        t.dat("loai_dat", truong(ld, Some(V::from(ld.to_uppercase()))));
        t.dat("thoi_han", truong(han, None));
        t.dat("nguon_goc", truong(ng, None));
        thua.push(V::Tu(t));
    }
    let mut don = Tu::default();
    don.dat("trang", V::So(1));
    don.dat("issues", V::Ds(Vec::new()));
    don.dat("thua", V::Ds(thua));
    don.dat("ho_ten", truong(&ho_ten, Some(V::from(ho_ten.to_uppercase()))));
    don.dat("so_cccd", truong(&gon(d.lay("cccd"))?, None));
    don.dat("dia_chi_chu", truong(&gon(d.lay("dia_chi"))?, None));
    don.dat("dien_thoai", truong(&gon(d.lay("dien_thoai"))?, None));
    don.dat("so_luong_thua", truong(&so.to_string(), Some(V::So(so))));
    don.dat("ngay_ky", truong(hom_nay, None));
    don.dat("thoi_diem", truong(&thoi_diem, None));
    Ok(V::Tu(don))
}

/// `_ngay(s)`: 'dd/mm/yyyy' (mã QR) → ngày; khác → ''. Chữ số ngoài ASCII (\d của Python) → nhường.
fn ngay_qr(s: &str) -> Kq<V> {
    let s = loi::py::cat(s);
    if s.chars().any(|c| !c.is_ascii() && c.is_numeric()) {
        return Err(nhuong("ngày sinh có chữ số ngoài ASCII"));
    }
    let m = NGAY_QR.as_ref().ok_or(nhuong("mẫu regex"))?.captures(s);
    let n = m.and_then(|m| {
        let so = |i: usize| m.get(i).and_then(|x| x.as_str().trim().parse::<i64>().ok());
        Ngay::moi(so(3)?, so(2)?, so(1)?)
    });
    Ok(n.map_or_else(|| V::from(""), V::Ngay))
}

/// `nguoi_tu_cccd(cccd)` → persons (không có số → []).
fn nguoi_tu_cccd(c: &[(Box<str>, J)]) -> Kq<Vec<V>> {
    let so = loi::py::cat(&str_py(ph::lay(c, "so"))?).to_string();
    if so.is_empty() {
        return Ok(Vec::new());
    }
    let nguon = hoac_rong(ph::lay(c, "nguon"));
    let mut src = Tu::default();
    src.dat("file", "");
    src.dat("page", V::So(0));
    src.dat("bbox", V::Rong);
    src.dat("conf", V::Rong);
    src.dat("nguon", nguon.clone());
    let o = |raw: V, value: V| {
        let mut t = Tu::default();
        t.dat("raw", raw);
        t.dat("value", value);
        t.dat("src", V::Tu(src.clone()));
        V::Tu(t)
    };
    let gop = |k: &str| -> Kq<V> { Ok(V::from(loi::py::noi_tu(&str_py(ph::lay(c, k))?))) };
    let mut p = Tu::default();
    p.dat("so_dinh_danh", so.as_str());
    p.dat("so_dinh_danh_mat_truoc", so.as_str());
    p.dat("loai_giay", "CCCD");
    p.dat("ho_ten", o(hoac_rong(ph::lay(c, "ho_ten")), gop("ho_ten")?));
    p.dat(
        "ngay_sinh",
        o(hoac_rong(ph::lay(c, "ngay_sinh")), ngay_qr(&str_py(ph::lay(c, "ngay_sinh"))?)?),
    );
    p.dat("gioi_tinh", o(hoac_rong(ph::lay(c, "gioi_tinh")), gop("gioi_tinh")?));
    p.dat("thuong_tru", o(hoac_rong(ph::lay(c, "dia_chi")), gop("dia_chi")?));
    p.dat("nguon", nguon);
    p.dat("issues", V::Ds(Vec::new()));
    Ok(vec![V::Tu(p)])
}

/// `_khoa_so(t, u)` của một ô: `str(v or '').strip().lstrip('0')`
fn khoa_so(s: &str) -> String {
    loi::py::cat(s).trim_start_matches('0').to_string()
}

/// openpyxl ILLEGAL_CHARACTERS_RE: chuỗi có ký tự này thì lượt ghi sổ tạm của bản Python lỗi (500).
fn ky_tu_cam(s: &str) -> bool {
    s.chars()
        .any(|c| matches!(c, '\u{0}'..='\u{8}' | '\u{b}' | '\u{c}' | '\u{e}'..='\u{1f}'))
}

/// Giá trị ô sổ sau lượt ghi (write_tracker) rồi đọc lại (_doc_dong_so + _chu_o): ô trống → ''; chuỗi mã lỗi → ''; chuỗi số ở cột tờ /
/// thửa ghi thành số (đọc lại `str(int)` — trùng chuỗi đã bỏ khoảng trắng). Số thực, số âm (`-0` đọc lại thành `0`), số dài hơn 15 chữ
/// số (có thể đi qua float), kiểu khác chữ, CR (XML đổi thành LF) → nhường.
fn o_so(v: Option<&J>, cot_so: bool) -> Kq<String> {
    match v {
        None | Some(J::Rong) => Ok(String::new()),
        Some(J::Chu(s)) => {
            if MA_LOI_O.contains(&&**s) {
                return Ok(String::new());
            }
            if s.contains('\r') {
                return Err(nhuong("ô sổ có ký tự CR"));
            }
            let khop = SO_RE.as_ref().ok_or(nhuong("mẫu regex"))?.is_match(loi::py::cat(s));
            if cot_so && khop {
                if s.contains('.') || s.chars().any(|c| !c.is_ascii() && c.is_whitespace()) {
                    return Err(nhuong("ô tờ / thửa là số thực (ghi lại thành float)"));
                }
                if s.contains('-') || loi::py::cat(s).len() > 15 {
                    return Err(nhuong("ô tờ / thửa là số âm / quá dài (int() rồi đọc lại khác chữ)"));
                }
                return Ok(loi::py::cat(s).to_string());
            }
            Ok(s.to_string())
        }
        Some(_) => Err(nhuong("ô sổ tờ / thửa / chủ không phải chữ")),
    }
}

/// `TD.dung_file(loc=…)` rồi `don_dkdd._register_index`: {(tờ, thửa): chủ sử dụng xác minh} của dòng sheet THEO DÕI (dòng đầu thắng).
/// `ds` = gia_tri các dòng sổ (THEO DÕI trước HỒ SƠ OCR, thu_tu, id); `kt` = khóa các thửa của đơn.
fn chi_muc_so(ds: &[J], kt: &HashSet<(String, String)>) -> Kq<HashMap<(String, String), String>> {
    let mut so = HashMap::new();
    for g in ds {
        let t: &[(Box<str>, J)] = match g {
            J::Tu(t) => t,
            x if !ph::dung(x) => &[],
            _ => return Err(nhuong("gia_tri của dòng sổ không phải dict")),
        };
        if !kt.contains(&(khoa_so(&str_py(ph::lay(t, COT_TO))?), khoa_so(&str_py(ph::lay(t, COT_THUA))?))) {
            continue;
        }
        for (_, v) in t {
            match v {
                J::Ds(_) | J::Tu(_) => return Err(nhuong("ô sổ là list / dict (openpyxl không ghi được)")),
                J::Chu(s) if ky_tu_cam(s) => return Err(nhuong("ô sổ có ký tự điều khiển (openpyxl từ chối)")),
                _ => {}
            }
        }
        // la_dong_ocr: fillna('').astype(str).str.strip() == 'Hồ sơ OCR'
        match ph::lay(t, COT_SHEET) {
            Some(J::Chu(s)) if loi::py::cat(s) == SHEET_OCR => continue,
            None | Some(J::Rong | J::Chu(_)) => {}
            Some(_) => return Err(nhuong("Sheet nguồn không phải chữ")),
        }
        let khoa = (
            khoa_so(&o_so(ph::lay(t, COT_TO), true)?),
            khoa_so(&o_so(ph::lay(t, COT_THUA), true)?),
        );
        let chu = o_so(ph::lay(t, COT_CHU), false)?;
        so.entry(khoa).or_insert(chu);
    }
    Ok(so)
}

/// `r['_issues'].append(cau)`
fn them_van_de(t: &mut Tu, cau: String) -> Kq<()> {
    match t.0.iter_mut().find(|(k, _)| k == "_issues").map(|(_, v)| v) {
        Some(V::Ds(d)) => {
            d.push(V::from(cau));
            Ok(())
        }
        _ => Err(nhuong("_issues không phải list")),
    }
}

/// `don_dkdd.compare_register(rows, so_path)` với chỉ mục sổ đã dựng → số dòng khớp sổ.
fn doi_chieu_so(rows: &mut [V], so: &HashMap<(String, String), String>) -> Kq<i64> {
    let mut n = 0;
    for r in rows {
        let V::Tu(t) = r else {
            return Err(nhuong("dòng không phải dict"));
        };
        let (tv, uv) = (t.lay("T").cloned().unwrap_or_default(), t.lay("U").cloned().unwrap_or_default());
        if !tv.co() || !uv.co() {
            continue;
        }
        let (ts, us) = (kc(tv.str())?, kc(uv.str())?);
        let Some(chu) = so.get(&(khoa_so(&ts), khoa_so(&us))) else {
            them_van_de(
                t,
                format!("Tờ {ts} thửa {us} không có trong sổ theo dõi: kiểm tra tờ/thửa trên đơn"),
            )?;
            continue;
        };
        let chu = loi::py::noi_tu(chu);
        let h = t.lay("H").cloned().unwrap_or_default();
        let mut lech = Vec::new();
        if !chu.is_empty() && h.co() {
            let hs = kc(h.str())?;
            if loi::chu::norm_name(&chu) != loi::chu::norm_name(&hs) {
                lech.push(format!("sổ ghi chủ \"{chu}\", hồ sơ đọc \"{hs}\""));
            }
        }
        if lech.is_empty() {
            let rel = kc(t.lay("_rel").cloned().unwrap_or_default().str_hoac())?;
            t.dat("_rel", loi::py::cat_chu(&format!("{rel} · khớp sổ theo dõi"), " ·").to_string());
            n += 1;
        } else {
            them_van_de(t, format!("Tờ {ts} thửa {us} lệch sổ theo dõi: {}", lech.join("; ")))?;
        }
    }
    Ok(n)
}

/// `extract.to_jsonable` rồi về JSON: ngày → 'YYYY-MM-DD'.
fn json_hoa(v: &V) -> Kq<J> {
    Ok(match v.that() {
        V::Rong => J::Rong,
        V::Dung(b) => J::Dung(*b),
        V::So(n) => J::So(*n),
        V::Thuc(x) => J::Thuc(*x),
        V::Chu(s) => J::Chu(s.as_str().into()),
        V::Ngay(n) => J::Chu(n.iso().into()),
        V::Ds(d) => J::Ds(d.iter().map(json_hoa).collect::<Kq<_>>()?),
        V::Bo(_) => return Err(nhuong("tập (set) trong hồ sơ: json.dumps của Python lỗi")),
        V::Tu(t) => J::Tu(t.0.iter().map(|(k, x)| Ok((k.as_ref().into(), json_hoa(x)?))).collect::<Kq<_>>()?),
        V::Chung(_) => return Err(nhuong("giá trị dùng chung")),
    })
}

/// `RS.dong_ra_json(dong)`: bỏ `_row`, ô vàng thành danh sách đã xếp, ngày thành {"ngay": …}.
fn dong_ra_json(r: &Tu) -> Kq<J> {
    let mut ra: Dict = Vec::with_capacity(r.0.len());
    for (k, v) in &r.0 {
        if k == "_row" {
            continue;
        }
        let x = match (k.as_ref(), v.that()) {
            ("_yellow", V::Ds(d) | V::Bo(d)) => {
                let mut s: Vec<String> = d
                    .iter()
                    .map(|x| x.chu().map(str::to_string).ok_or(nhuong("ô vàng không phải chữ")))
                    .collect::<Kq<_>>()?;
                s.sort();
                s.dedup();
                J::Ds(s.into_iter().map(|x| J::Chu(x.into())).collect())
            }
            (_, V::Ngay(n)) => J::Tu(vec![("ngay".into(), J::Chu(n.iso().into()))]),
            (_, v) => J::tu_v(v)?,
        };
        ra.push((k.as_ref().into(), x));
    }
    Ok(J::Tu(ra))
}

/// JSON của cau_hinh (crate buoc_4_chung) → JSON của tuyến.
fn tu_cj(v: &cj::J) -> Kq<J> {
    Ok(match v {
        cj::J::Rong => J::Rong,
        cj::J::Dung(b) => J::Dung(*b),
        cj::J::Nguyen(n) => J::So(*n),
        cj::J::Lon(_) => return Err(nhuong("số nguyên quá lớn")),
        cj::J::Thuc(x) => J::Thuc(*x),
        cj::J::Chu(s) => J::Chu(s.as_str().into()),
        cj::J::Ds(d) => J::Ds(d.iter().map(tu_cj).collect::<Kq<_>>()?),
        cj::J::Tu(t) => J::Tu(t.0.iter().map(|(k, x)| Ok((k.as_str().into(), tu_cj(x)?))).collect::<Kq<_>>()?),
    })
}

/// Số trang bằng lopdf khi chắc trùng cách đếm của pypdf / pdfium: đọc được, không mã hóa, số trang của cây = /Count của gốc cây (> 0).
/// lopdf panic với PDF dị dạng → None (nhường).
fn dem_trang(p: &Path) -> Option<u32> {
    let b = std::fs::read(p).ok()?;
    std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| dem_trang_byte(&b)))
        .ok()
        .flatten()
}

fn dem_trang_byte(b: &[u8]) -> Option<u32> {
    let doc = lopdf::Document::load_mem(b).ok()?;
    if doc.is_encrypted() {
        return None;
    }
    let n = u32::try_from(doc.get_pages().len()).ok()?;
    let goc = doc.catalog().ok()?.get(b"Pages").ok()?;
    let (_, goc) = doc.dereference(goc).ok()?;
    let dem = goc.as_dict().ok()?.get(b"Count").ok()?.as_i64().ok()?;
    (n > 0 && i64::from(n) == dem).then_some(n)
}

/// `config.choose_locality(DATA_ROOT)` của tiến trình máy chủ Python (đọc lúc nạp config) có ra một địa bàn không — khi có, `config.LOCALITY`
/// (ghi vào `tong_ket.dia_ban`) khác None mà bản Rust không tự tính chắc được. `bien`: giá trị biến `GTDD_DIA_BAN`; `goc`: gốc dữ liệu
/// (`GTDD_DATA_ROOT` hay gốc dự án). Biến có chữ → dùng nó (`.strip()`); không thì `<goc>/data/cau_hinh.json` khóa `dia_ban`. Không đọc chắc
/// (tệp hỏng, khóa không phải chữ, không phải dict) → true (nhường: bản Python làm, đúng giá trị của nó).
fn co_dia_ban_chon(bien: Option<&str>, goc: &Path) -> bool {
    if let Some(v) = bien.filter(|v| !v.is_empty()) {
        return !loi::py::cat(v).is_empty();
    }
    let Ok(b) = std::fs::read(goc.join("data").join("cau_hinh.json")) else {
        return false; // OSError → None
    };
    match crate::tuyen::ban_do::json::doc(&b) {
        Ok(J::Tu(t)) => match ph::lay(&t, "dia_ban") {
            None => false,
            Some(v) if !ph::dung(v) => false,
            Some(J::Chu(s)) => !loi::py::cat(s).is_empty(),
            Some(_) => true,
        },
        _ => true,
    }
}

/// [`co_dia_ban_chon`] với môi trường của cửa: `GTDD_DIA_BAN` / `GTDD_DATA_ROOT` đọc từ môi trường của cửa (trung_tam.env — tệp chung với
/// banin-api; /etc/banin/rust.env chỉ banin-api đọc, không đặt hai biến này ở đó); gốc dữ liệu = `GTDD_DATA_ROOT` hay thư mục chạy (cùng
/// WorkingDirectory với banin-api — gốc dự án, `PROJECT_ROOT` của config); thư mục chạy không phải gốc dự án (không có scripts/config.py)
/// → coi như có (nhường).
fn may_chu_chon_dia_ban() -> bool {
    let bien = std::env::var("GTDD_DIA_BAN").ok();
    let goc = match std::env::var_os("GTDD_DATA_ROOT").filter(|v| !v.is_empty()) {
        Some(v) => PathBuf::from(v),
        None => {
            if !Path::new("scripts").join("config.py").is_file() {
                return true;
            }
            PathBuf::from(".")
        }
    };
    co_dia_ban_chon(bien.as_deref(), &goc)
}

/// Thư mục tạm (tempfile.TemporaryDirectory): xóa khi xong.
struct Tam(PathBuf);

impl Tam {
    fn moi() -> Kq<Self> {
        let p = std::env::temp_dir().join(format!("banin_luu_ho_so_{}", super::uuid4_hex()?));
        std::fs::create_dir_all(&p).map_err(|_| nhuong("không tạo được thư mục tạm"))?;
        Ok(Self(p))
    }
}

impl Drop for Tam {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// Phần đã đọc từ CSDL / kho tệp cho phần tính (không đụng CSDL).
struct Vao<'a> {
    ma: &'a str,
    don_vi: &'a str,
    ma_phien: &'a str,
    db_ma: &'a str,
    ma_xa: &'a str,
    dw: &'a DonWeb,
    hom_nay: Ngay,
    cccd: &'a [(Box<str>, J)],
    /// (tên file, nội dung) — "<Mã> - GCN.pdf" rồi "<Mã> - GT.pdf"
    tep: Vec<(String, Vec<u8>)>,
    /// gia_tri các dòng sổ theo dõi của địa bàn; None = địa bàn chưa có sổ
    so: Option<Vec<J>>,
    id_dau: i64,
    mf_cu: Option<cj::J>,
    tk_cu: Option<cj::J>,
    cac_bang: Vec<String>,
}

/// Kết quả phần tính: mọi thứ phần ghi cần, đã kiểm ghi được.
struct Ra {
    ket_qua: J,
    /// (tên file, sha256, số byte, số trang)
    cac_tep: Vec<(String, String, i64, i64)>,
    mf: String,
    tk: String,
    mf_j: J,
    tk_j: J,
    bang: Vec<BangVao>,
    so_dong: i64,
}

/// `cu.get(k) or ''` của manifest cũ là chữ; kiểu khác (bản Python `str()` / lỗi) → nhường.
fn chu_cu(cu: Option<&cj::J>, k: &str) -> Kq<Option<String>> {
    match cu.and_then(|c| c.lay(k)) {
        Some(v) if v.co() => v
            .chu()
            .map(|s| Some(s.to_string()))
            .ok_or(nhuong("manifest cũ có ô không phải chữ")),
        _ => Ok(None),
    }
}

/// manifest / tong_ket cũ có dạng bản Rust gộp trùng bản Python (bản Python `.get` / `dict()` / `list()` trên kiểu khác → lỗi hay khác).
fn kiem_cu(mf: Option<&cj::J>, tk: Option<&cj::J>) -> Kq<()> {
    let la = |v: Option<&cj::J>, tu: bool| match v {
        None => true,
        Some(x) if !x.co() => true,
        Some(cj::J::Tu(_)) => tu,
        Some(cj::J::Ds(_)) => !tu,
        Some(_) => false,
    };
    if !la(mf, true) || !la(tk, true) {
        return Err(nhuong("manifest / tong_ket cũ không phải dict"));
    }
    if let Some(m) = mf {
        if !la(m.lay("files"), false) || !la(m.lay("lan_chay"), false) {
            return Err(nhuong("manifest cũ: files / lan_chay không phải list"));
        }
        for e in m.lay("files").and_then(cj::J::ds).unwrap_or_default() {
            let Some(t) = e.tu() else {
                return Err(nhuong("mục manifest cũ không phải dict"));
            };
            for k in ["duong_dan", "ten_file"] {
                if t.lay(k).is_some_and(|v| v.co() && v.chu().is_none()) {
                    return Err(nhuong("mục manifest cũ: đường dẫn / tên không phải chữ"));
                }
            }
        }
    }
    if let Some(t) = tk {
        for k in ["ho_so_loi", "ho_so_chua_xong", "ocr_lai", "llm"] {
            if !la(t.lay(k), true) {
                return Err(nhuong("tong_ket cũ: mục dict dạng lạ"));
            }
        }
        if !la(t.lay("lan_chay"), false) {
            return Err(nhuong("tong_ket cũ: lan_chay không phải list"));
        }
    }
    Ok(())
}

/// Phần tính của `ghi_phien` (không đụng CSDL): tiếp nhận, dựng hồ sơ + dòng, gộp manifest / tổng kết, bảng rà soát ghi rồi đọc lại.
fn tinh(v: &Vao<'_>) -> Kq<Ra> {
    let tam = Tam::moi()?;
    let ten = loi::ma::ten_thu_muc_ho_so(&loi::py::nfc(loi::py::cat(v.ma)));
    let nguon = tam.0.join("nguon");
    let ho_so_dir = tam.0.join("ho_so");
    let hong = |_| nhuong("không ghi được thư mục tạm");
    std::fs::create_dir_all(nguon.join(&ten)).map_err(hong)?;
    for (t, b) in &v.tep {
        std::fs::write(nguon.join(&ten).join(t), b).map_err(hong)?;
    }
    // ingest.ingest_supplement: phần pdfium là lopdf — không chắc thì nhường
    let lech = Cell::new(false);
    let kiem = |p: &Path| -> Result<(), String> {
        if dem_trang(p).is_none() {
            lech.set(true);
            return Err(String::from("lopdf"));
        }
        Ok(())
    };
    let chi: Vec<String> = v.tep.iter().map(|(t, _)| format!("{ten}/{t}")).collect();
    let entries = kc(buoc_4_chung::ingest_bo_sung(&nguon, &ho_so_dir, &chi, &kiem))?;
    if lech.get() || entries.iter().any(|e| e.trang_thai != "ok") {
        return Err(nhuong(
            "PDF của đơn: lopdf không đếm trùng / tiếp nhận có mục lỗi (bản Python ghi câu lỗi của pdfium)",
        ));
    }
    let nhom = buoc_4_chung::nhom_ho_so(&entries);
    let docs = match nhom.iter().find(|x| x.0 == v.ma) {
        Some((_, d)) if !d.gcn.is_empty() => d.clone(),
        _ => return Err(nhuong("không tiếp nhận được PDF của đơn (bản Python 422 loi_pdf)")),
    };
    let ten_ds = |ds: &[buoc_4_chung::Tep]| V::Ds(ds.iter().map(|e| V::from(e.ten_file.as_str())).collect());
    let mut files = Tu::default();
    files.dat("GCN", ten_ds(&docs.gcn));
    files.dat("GT", ten_ds(&docs.gt));
    files.dat("_gt_pages", V::So(0));
    let files = V::Tu(files);
    // ô nhập (nhap_don_form.chuan_bi — bên gọi đã kiểm lỗi 422)
    let (mau, d) = kc(kc(loi::ui_core::nhap_don::chuan_bi(
        &v.dw.mau,
        &tu_json(&v.dw.du_lieu)?,
        v.hom_nay,
    ))?)?;
    // khoa_thua(mau, d): các thửa của đơn
    let ds_thua: Vec<(Option<&V>, Option<&V>)> = if mau == "nnN" {
        kc(don::chu::cac_thua(&d))?
            .into_iter()
            .map(|t| (t.lay("to"), t.lay("thua")))
            .collect()
    } else {
        vec![(d.lay("to"), d.lay("thua"))]
    };
    let mut kt = HashSet::new();
    for (to, thua) in ds_thua {
        let s = |x: Option<&V>| kc(x.map_or(Ok(String::new()), V::str_hoac));
        kt.insert((khoa_so(&s(to)?), khoa_so(&s(thua)?)));
    }
    let so = v.so.as_deref().map(|ds| chi_muc_so(ds, &kt)).transpose()?;
    // dung_ho_so
    // ngày ký theo giờ Việt Nam (v.hom_nay lấy từ CSDL qua sql_gio_vn),
    // không Local::now() — runner hosted UTC lệch 1 ngày khung 00-07h VN
    // (Kiểm tổng #765, #1497).
    let hom_nay = v.hom_nay.to_string();
    let don = kc(don_tu_form(&mau, &d, &hom_nay))?;
    let persons = nguoi_tu_cccd(v.cccd)?;
    let (mut rows, issues) = kc(loi::don::build_rows_don(v.ma, &don, &persons, &[], &files, v.ma_xa, "nhập đơn"))?;
    let khop_so = match &so {
        Some(so) => doi_chieu_so(&mut rows, so)?,
        None => 0,
    };
    let mut hang: Vec<Tu> = Vec::with_capacity(rows.len());
    for (n, r) in rows.into_iter().enumerate() {
        let V::Tu(mut t) = r else {
            return Err(nhuong("dòng không phải dict"));
        };
        let so_thu_tu = v.id_dau + i64::try_from(n).unwrap_or(0);
        t.dat("_id", format!("{}#{so_thu_tu}", v.ma));
        let pl = kc(loi::quy_tac::classify(&t))?;
        t.dat("_phan_loai", pl);
        hang.push(t);
    }
    let tai_lieu: Vec<V> = docs
        .gcn
        .iter()
        .map(|e| (e, "GCN"))
        .chain(docs.gt.iter().map(|e| (e, "GT")))
        .map(|(e, loai)| {
            let mut t = Tu::default();
            t.dat("file", e.ten_file.as_str());
            t.dat("loai", loai);
            t.dat("sha256", e.sha256.as_str());
            t.dat("ghi_chu_ten", e.ghi_chu_ten.as_str());
            t.dat("pages", V::Ds(Vec::new()));
            V::Tu(t)
        })
        .collect();
    let mut hs = Tu::default();
    hs.dat("ma_ho_so", v.ma);
    hs.dat("loai_ho_so", LOAI);
    hs.dat("ma_xa", v.ma_xa);
    hs.dat("thu_muc_nguon", loi::ma::ten_thu_muc_ho_so(v.ma));
    hs.dat("nguon", DON_NGUON_NHAP_DON);
    hs.dat("documents", V::Ds(tai_lieu));
    hs.dat("people", V::Ds(persons));
    hs.dat("certificate", V::Rong);
    hs.dat("don", don);
    hs.dat("rows", V::Ds(hang.iter().cloned().map(V::Tu).collect()));
    hs.dat("issues", V::from(issues));
    hs.dat("gt_orphans", V::Ds(Vec::new()));
    hs.dat("khop_so", V::So(khop_so));
    if v.id_dau != 1 {
        hs.dat("id_dau", V::So(v.id_dau));
    }
    let ket_qua = sach_sau(&json_hoa(&V::Tu(hs))?);
    jsonb(&ket_qua)?;
    // tệp hồ sơ: (tên, sha256, số byte, số trang) — kho.nhap của bản sao trùng nội dung tệp đã có trong kho
    let mut cac_tep = Vec::new();
    for e in docs.gcn.iter().chain(&docs.gt) {
        let f = ho_so_dir.join(&e.duong_dan);
        let co = std::fs::metadata(&f).map_err(|_| nhuong("bản sao tiếp nhận"))?.len();
        let n = dem_trang(&f).ok_or(nhuong("số trang lopdf"))?;
        if i64::from(n) != e.so_trang {
            return Err(nhuong("số trang lopdf khác số trang tiếp nhận"));
        }
        cac_tep.push((
            e.ten_file.clone(),
            e.sha256.clone(),
            i64::try_from(co).unwrap_or(i64::MAX),
            i64::from(n),
        ));
    }
    // manifest + tổng kết gộp như Bước 4 [3]
    let (mf_cu, tk_cu) = (v.mf_cu.as_ref(), v.tk_cu.as_ref());
    kiem_cu(mf_cu, tk_cu)?;
    let luc = chrono::Local::now();
    let mut lan = cj::Tu::default();
    lan.dat("thoi_gian", buoc_4_chung::gio(&luc));
    lan.dat("loai", LOAI);
    lan.dat("ho_so_moi", cj::J::Nguyen(1));
    lan.dat("ho_so_loi", cj::J::Nguyen(0));
    lan.dat("da_ocr_bo_qua", cj::J::Nguyen(0));
    lan.dat("ghi_de", false);
    lan.dat("nguon", DON_NGUON_NHAP_DON);
    let lan = cj::J::Tu(lan);
    let env = match mf_cu.and_then(|c| c.lay("moi_truong")) {
        Some(x) if x.co() => x.clone(),
        _ => {
            let mut t = cj::Tu::default();
            t.dat("nguon", DON_NGUON_NHAP_DON);
            cj::J::Tu(t)
        }
    };
    let nguon_ten = chu_cu(mf_cu, "nguon")?.unwrap_or_else(|| format!("dau_vao/bieu_mau_da_ky/{}", v.don_vi));
    let thu_muc = chu_cu(mf_cu, "thu_muc")?.unwrap_or_default();
    let mut mf = buoc_4_chung::gop_manifest(
        mf_cu,
        &entries,
        &[],
        v.ma_phien,
        "",
        v.don_vi,
        &nguon_ten,
        &thu_muc,
        env.clone(),
        Some(&lan),
    );
    mf.dat("loai", LOAI);
    let dia_ban = match mf_cu.and_then(|c| c.lay("dia_ban")) {
        Some(x) if x.co() => x.clone(),
        _ => cj::J::Chu(v.db_ma.to_string()),
    };
    mf.dat("dia_ban", dia_ban);
    let files_tat = mf.lay("files").and_then(cj::J::ds).unwrap_or_default();
    let entries_tat: Vec<buoc_4_chung::Muc> = files_tat
        .iter()
        .map(buoc_4_chung::muc_tu_j)
        .collect::<Option<_>>()
        .ok_or(nhuong("mục manifest dạng lạ"))?;
    let groups_tat = buoc_4_chung::nhom_ho_so(&entries_tat);
    let mut them = cj::Tu::default();
    them.dat("don_vi", v.don_vi);
    them.dat("loai", LOAI);
    them.dat("ma_xa", v.ma_xa);
    let lan_moi = buoc_4_chung::LanMoi {
        da_thu: &[v.ma],
        rows: &hang,
        dem: &[0; 9],
        llm: &cj::Tu::default(),
        t0: luc,
        t1: luc,
        ho_so_loi: &[],
        chua_xong: &[],
    };
    let (mut tk, _) = kc(buoc_4_chung::gop_tong_ket(
        tk_cu,
        v.ma_phien,
        "",
        &entries_tat,
        &groups_tat,
        env,
        &lan_moi,
        &them,
        Some(&lan),
    ))?;
    // config.LOCALITY của tiến trình máy chủ (không chọn địa bàn — chọn thì luu_ho_so đã nhường) → None
    tk.dat("dia_ban", cj::J::Rong);
    // ocr_lai cũ giữ (gop_tong_ket của crate chưa làm phần OCR lại)
    if let Some(cj::J::Tu(ol)) = tk_cu.and_then(|c| c.lay("ocr_lai")) {
        let giu: Vec<(String, cj::J)> = ol.0.iter().filter(|(_, x)| matches!(x, cj::J::Tu(_))).cloned().collect();
        if !giu.is_empty() {
            tk.dat("ocr_lai", cj::J::Tu(cj::Tu(giu)));
        }
    }
    let mf_j = sach_sau(&tu_cj(&cj::J::Tu(mf))?);
    let tk_j = sach_sau(&tu_cj(&cj::J::Tu(tk))?);
    let (mf_s, tk_s) = (jsonb(&mf_j)?, jsonb(&tk_j)?);
    // dòng bảng đúng dạng máy thợ đọc từ bảng Bước 4 ghi (write_review → read_review full) → Đã kiểm ngay
    let mut bo_qua = Vec::new();
    for e in entries.iter().filter(|e| e.trang_thai != "ok" || !e.canh_bao.is_empty()) {
        let mut t = Tu::default();
        t.dat("ma_ho_so", e.ma_ho_so.as_str());
        t.dat("ten_file", e.ten_file.as_str());
        t.dat("trang_thai", e.trang_thai.as_str());
        t.dat("ly_do", e.ly_do.as_str());
        t.dat("canh_bao", e.canh_bao.join(" | "));
        bo_qua.push(t);
    }
    let so_hs = |n: usize| V::So(i64::try_from(n).unwrap_or(0));
    let dem_hs = [(V::from(v.ma), so_hs(docs.gcn.len()), so_hs(docs.gt.len()))];
    let tam_bang = tam.0.join(BANG_CHINH);
    kc(so_sach::ra_soat::tao(&tam_bang, None, &hang, &bo_qua, &dem_hs))?;
    let dong = kc(so_sach::ra_soat::doc(&tam_bang, true))?;
    let mut dong_j = Vec::with_capacity(dong.len());
    for mut x in dong {
        x.dat("_trang_thai", DA_KIEM);
        x.dat("_ghi_chu_kiem", DON_GHI_CHU_NHAP_DON);
        dong_j.push(dong_ra_json(&x)?);
    }
    let mut bang = Vec::with_capacity(v.cac_bang.len());
    for ten in &v.cac_bang {
        let them = dong_j.iter().map(doc_dong).collect::<Kq<Vec<_>>>()?;
        for d in &them {
            d.kiem_them()?;
        }
        bang.push(BangVao {
            ten: ten.clone(),
            them,
            sua: Vec::new(),
        });
    }
    Ok(Ra {
        ket_qua,
        cac_tep,
        mf: mf_s,
        tk: tk_s,
        mf_j,
        tk_j,
        bang,
        so_dong: i64::try_from(dong_j.len()).unwrap_or(0),
    })
}

// ------------------------------------------------------------------------------------------------------------ tuyến
/// `_id_card_result`: kết quả đọc thẻ của đơn đang mở `don_id` (phien.json của KhoDon). Không có ở địa bàn / đã đóng → {}. Còn ảnh phải xử lý
/// / chưa có phien.json → nhường.
async fn the_phien(g: &mut Ghi<'_>, db: i64, don_id: &str) -> Kq<Dict> {
    if don_id.is_empty() {
        return Ok(Vec::new());
    }
    let id = ph::id_don(don_id, "don_id")?;
    let co: Option<i64> = sqlx::query_scalar("SELECT id FROM don_mo WHERE id = $1 AND dia_ban_id = $2 AND dong_luc IS NULL")
        .bind(id)
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
    if co.is_none() {
        return Ok(Vec::new());
    }
    let tm = ph::thu_muc(g, id)?;
    let r = sqlx::query("SELECT anh::text AS anh, ket_qua::text AS ket_qua FROM don_mo WHERE id = $1 FOR UPDATE")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    let p = ph::doc_phien(&tm)?.ok_or(nhuong("phiên chưa có phien.json (KhoDon.dam_bao tạo)"))?;
    ph::khong_xu_ly(&ph::cot(&r, "anh")?, &ph::cot(&r, "ket_qua")?, ph::anh_phien(&p)?, None)?;
    match ph::lay(&p, "cccd") {
        Some(J::Tu(t)) => Ok(t.clone()),
        Some(x) if ph::dung(x) => Err(nhuong("cccd của phiên không phải dict")),
        _ => Ok(Vec::new()),
    }
}

/// `_complete_id_card`: đơn sửa lại có kết quả đọc thẻ giữ kèm (form.cccd) đúng số CCCD → bù ngày sinh, giới tính, thường trú. Không giữ / khác số
/// mà đơn có ảnh thẻ (bản Python đọc lại thẻ bằng OCR) → nhường.
fn du_the(cccd: Dict, form: &[(Box<str>, J)], so_o: &str, co_anh_the: bool) -> Kq<Dict> {
    match ph::lay(&cccd, "nguon") {
        None | Some(J::Rong) => {}
        Some(J::Chu(s)) if s.is_empty() || &**s == "da_luu" => {}
        Some(_) => return Ok(cccd),
    }
    let so = match ph::lay(&cccd, "so") {
        Some(x) if ph::dung(x) => x.clone(),
        _ => J::Chu(loi::py::cat(so_o).into()),
    };
    let giu: &[(Box<str>, J)] = match ph::lay(form, "cccd") {
        Some(J::Tu(t)) => t,
        Some(x) if ph::dung(x) => return Err(nhuong("form.cccd không phải dict")),
        _ => &[],
    };
    let cung_so = match ph::lay(giu, "so") {
        Some(x) => bang_py(x, &so)?,
        None => false,
    };
    if !cung_so {
        if co_anh_the {
            return Err(nhuong("đọc lại hai mặt thẻ đã lưu bằng OCR (doc_cccd)"));
        }
        return Ok(cccd);
    }
    if !ph::dung(&so) {
        return Ok(cccd);
    }
    let mut ra = giu.to_vec();
    if let Some(h) = ph::lay(&cccd, "ho_ten").filter(|x| ph::dung(x)) {
        dat(&mut ra, "ho_ten", h.clone());
    }
    Ok(ra)
}

/// LoiApi(422, 'khong_co_form', cau)
fn khong_form(cau: &str) -> Loi {
    api(StatusCode::UNPROCESSABLE_ENTITY, "khong_co_form", cau, None)
}

/// POST /api/v1/dia-ban/{id}/nhap-don/luu-ho-so {id, phien_ban, don_id} (`luu_ho_so`) → đơn (ra_don kèm sha) + phien {phien, so_dong}.
pub async fn luu_ho_so(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let db = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let co = t.chu("id", &super::nhap::chu(1, 40));
    let id_chu = t.bat_buoc("id", co);
    let co = t.so("phien_ban", i64::MIN, i64::MAX);
    let phien_ban = t.bat_buoc("phien_ban", co);
    let co = t.chu("don_id", &super::nhap::chu(0, 40));
    let don_id = t.mac_dinh("don_id", co, String::new());
    t.xong()?;
    g.dia_ban(db, true).await?;
    ph::thu_muc(g, 0)?; // kho tệp chưa đặt → 503 chua_cau_hinh
    let kho = g.app.cau_hinh.kho_tep.clone().ok_or(nhuong("chưa đặt kho tệp"))?;
    if let Some(tl) = g.lap_lai(&mut lap).await? {
        return Ok(tl);
    }
    sqlx::query("SELECT set_config('banin.nguon', 'nhap_don', true)")
        .execute(&mut *g.kn)
        .await?;
    let id = ph::id_don(&id_chu, "id")?;
    let khoa_hang: Option<i64> = sqlx::query_scalar("SELECT id FROM don_dkdd WHERE id = $1 AND dia_ban_id = $2 FOR UPDATE")
        .bind(id)
        .bind(db)
        .fetch_optional(&mut *g.kn)
        .await?;
    if khoa_hang.is_none() {
        return Err(khong_co("Không có đơn này (có thể đã bị xóa)."));
    }
    let d = dk::doc(g, dk::MOT, id).await?.ok_or(nhuong("đơn vừa khóa"))?;
    if d.trang_thai == "huy" {
        return Err(api(StatusCode::CONFLICT, "da_huy", "Đơn này đã hủy.", None));
    }
    let hien = || d.ra_don(false, false, Vec::new()).v();
    if d.trang_thai == "da_chuyen" {
        return tra_v::loi(StatusCode::CONFLICT, "da_chuyen", DON_CAU_DA_CHUYEN_HS, vec![("hien_tai", hien())]);
    }
    if phien_ban != i64::from(d.phien_ban) {
        let cau = "Đơn này vừa được người khác sửa — chưa ghi vào hồ sơ; bấm lại đơn ở cột Theo ngày để lấy bản mới.";
        return tra_v::loi(StatusCode::CONFLICT, "du_lieu_doi", cau, vec![("hien_tai", hien())]);
    }
    let Some(tep_don) = d.tep[0] else {
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "chua_co_tep",
            "Đơn này chưa có file PDF đơn — lưu lại đơn rồi thử lại.",
            None,
        ));
    };
    // form.than → DonWeb(mau, du_lieu): không có / không đọc được → 422 khong_co_form
    let form: &[(Box<str>, J)] = match &d.form {
        J::Tu(t) => t,
        x if !ph::dung(x) => &[],
        _ => return Err(nhuong("form của đơn không phải dict")),
    };
    let luu = match ph::lay(form, "than") {
        Some(J::Tu(t)) if ph::lay(t, "mau").is_some_and(ph::dung) => t,
        _ => {
            return Err(khong_form(
                "Đơn này lưu không kèm nội dung form (đơn điện thoại gửi) — sửa đơn rồi lưu lại, hoặc bấm Chuyển vào OCR.",
            ));
        }
    };
    let du = ph::lay(luu, "du_lieu").filter(|v| ph::dung(v)).cloned();
    let than = J::Tu(vec![
        ("mau".into(), ph::lay(luu, "mau").cloned().unwrap_or(J::Rong)),
        ("du_lieu".into(), du.unwrap_or(J::Tu(Vec::new()))),
    ]);
    let mut tt = Than::tu_chu(&tra_v::in_ra(&than.v())?).ok_or(nhuong("form.than đọc không được"))?;
    let dw = doc_don_web(&mut tt)?;
    match tt.xong() {
        Ok(()) => {}
        Err(Loi::Api { .. }) => {
            return Err(khong_form("Nội dung form đã lưu của đơn này không đọc được — bấm Chuyển vào OCR."));
        }
        Err(e) => return Err(e),
    }
    // _noi: cấu hình app của địa bàn (Kính gửi chỉ cần xa_moi là chữ), mã xã
    let ch = cau_hinh_cua(&mut *g.kn, db).await?;
    if ch.lay("xa_moi").is_some_and(|v| v.chu().is_none() && v.co()) {
        return Err(nhuong("xa_moi không phải chữ (kinh_gui_mac_dinh của bản Python lỗi)"));
    }
    let r = sqlx::query("SELECT ma, ma_xa FROM dia_ban WHERE id = $1")
        .bind(db)
        .fetch_one(&mut *g.kn)
        .await?;
    let db_ma: String = r.try_get("ma")?;
    let ma_xa = match r.try_get::<Option<String>, _>("ma_xa")?.filter(|s| !s.is_empty()) {
        Some(m) => m,
        None => match ch.lay("ma_xa").map(|v| (v.chu(), v.co())) {
            None | Some((_, false)) => String::new(),
            Some((Some(s), _)) => s.to_string(),
            Some((None, true)) => return Err(nhuong("ma_xa của cấu hình không phải chữ")),
        },
    };
    let s: String = sqlx::query_scalar(concat!("SELECT ", sql_gio_vn!("clock_timestamp()", "YYYY-MM-DD")))
        .fetch_one(&mut *g.kn)
        .await?;
    let hom_nay = loi::ui_core::gio::doc_ngay_iso(&s).ok().flatten().ok_or(nhuong("ngày CSDL lạ"))?;
    // _prepare_form: ô sai → 422 (trước khi đọc thẻ)
    let so_o = {
        let (_, d) = loi::ui_core::nhap_don::chuan_bi(&dw.mau, &tu_json(&dw.du_lieu)?, hom_nay)
            .map_err(|_| nhuong("chuan_bi nhường"))?
            .map_err(|e| sai_o(&e))?;
        kc(d.lay("cccd").map_or(Ok(String::new()), V::str_hoac))?
    };
    let cccd = the_phien(g, db, &don_id).await?;
    let cccd = du_the(cccd, form, &so_o, d.tep[3].is_some() || d.tep[4].is_some())?;
    // ---- ghi_phien → kiem_truoc
    let (ma, thon) = (d.ma.clone(), d.thon.clone());
    let cap = crate::tuyen::bao_cao_ngay::cap_xa(&mut *g.kn, db).await?.2;
    let chu_thon = loi::thon::chu_thon(cap);
    let Ok(ma_phien) = cau_hinh::phien::phien_ddk_cua(&thon) else {
        let cau = format!("Tên {chu_thon} \"{thon}\" không dùng được làm phiên OCR đơn ĐKĐĐ — nhờ quản trị viên sửa tên {chu_thon}.");
        return Err(api(
            StatusCode::UNPROCESSABLE_ENTITY,
            "du_lieu_sai",
            &cau,
            Some(("truong", "thon".into())),
        ));
    };
    let don_vi = loi::chu::ten_don_vi(&thon);
    sqlx::query("SELECT pg_advisory_xact_lock(hashtext($1))")
        .bind(format!("ocr:{db}:{ma_phien}"))
        .execute(&mut *g.kn)
        .await?;
    if let Some((_, tt_viec, _)) = super::don_chuyen::viec_mo(g, db, &format!("ocr:{ma_phien}"), true).await?
        && tt_viec == "dang_lam"
    {
        let cau = format!("Máy thợ đang chạy OCR đơn ĐKĐĐ của {chu_thon} {thon} — chờ xong rồi lưu lại.");
        return Err(api(StatusCode::CONFLICT, "dang_ocr", &cau, Some(("thon", json!([thon])))));
    }
    let khoa = loi::ma::khoa_ma_ho_so(&ma);
    let da_ocr = dk::ma_da_ocr(g, db, &khoa).await?;
    if !da_ocr.is_empty() {
        let cau = format!(
            "Mã {ma} đã OCR ở phiên {} — không lưu thành đơn mới được (hồ sơ chụp trùng hoặc đọc sai mã).",
            da_ocr.join(", ")
        );
        return Err(api(StatusCode::CONFLICT, "trung_ma", &cau, Some(("phien", json!(da_ocr)))));
    }
    let quet: Vec<(String, String)> = sqlx::query_as("SELECT don_vi, duong FROM ho_so_quet WHERE dia_ban_id = $1 AND loai = 'ddk'")
        .bind(db)
        .fetch_all(&mut *g.kn)
        .await?;
    for (dv, duong) in &quet {
        if let Some((dau, _)) = duong.split_once('/')
            && loi::ma::khoa_ma_ho_so(dau) == khoa
        {
            let cau = format!("Mã {ma} đã có trong hồ sơ đơn ĐKĐĐ chờ OCR của {chu_thon} {dv} — không lưu trùng.");
            return Err(api(StatusCode::CONFLICT, "trung_ma", &cau, None));
        }
    }
    let po_cu =
        sqlx::query("SELECT id, manifest::text AS manifest, tong_ket::text AS tong_ket FROM phien_ocr WHERE dia_ban_id = $1 AND ma = $2")
            .bind(db)
            .bind(&ma_phien)
            .fetch_optional(&mut *g.kn)
            .await?;
    let po_cu = match po_cu {
        Some(r) => {
            let id: i64 = r.try_get("id")?;
            let po = rd::phien_ocr(&mut *g.kn, id).await?.ok_or(nhuong("phiên vừa đọc"))?;
            if let Some(tl) = super::ra_soat::chan_ep_chay_lai(g, &po, "").await? {
                return Ok(tl);
            }
            let doc_cj = |c: &str| -> Kq<Option<cj::J>> {
                match r.try_get::<Option<String>, _>(c)? {
                    None => Ok(None),
                    Some(s) => kc(cj::doc(&s)).map(Some),
                }
            };
            Some((id, doc_cj("manifest")?, doc_cj("tong_ket")?))
        }
        None => None,
    };
    // tong_ket.dia_ban = config.LOCALITY của tiến trình Python: chỉ ghi được null — máy chủ chọn địa bàn thì để bản Python làm (trước phần
    // đọc nặng: tệp của đơn, cả sổ theo dõi)
    if may_chu_chon_dia_ban() {
        return Err(nhuong("máy chủ Python chọn địa bàn (config.LOCALITY → tong_ket.dia_ban)"));
    }
    // ---- đọc trước mọi lệnh ghi: tệp của đơn, sổ theo dõi, số ID dòng, bảng của phiên
    let mut tep_don: Vec<(String, i64, String)> = vec![(
        format!("{ma} - GCN.pdf"),
        tep_don,
        d.sha[0].clone().ok_or(nhuong("tệp đơn không có bản ghi"))?,
    )];
    if let Some(gt) = d.tep[1] {
        tep_don.push((
            format!("{ma} - GT.pdf"),
            gt,
            d.sha[1].clone().ok_or(nhuong("tệp GT không có bản ghi"))?,
        ));
    }
    let mut tep = Vec::with_capacity(tep_don.len());
    let mut co_tep = Vec::with_capacity(tep_don.len());
    for (ten, tid, sha) in &tep_don {
        let mut f = crate::tep::kho::mo(&kho, sha)?;
        let mut b = Vec::new();
        std::io::Read::read_to_end(&mut f, &mut b).map_err(|_| nhuong("tệp của đơn đọc không được"))?;
        tep.push((ten.clone(), b));
        let co: i64 = sqlx::query_scalar("SELECT co FROM tep WHERE id = $1")
            .bind(tid)
            .fetch_one(&mut *g.kn)
            .await?;
        co_tep.push(co);
    }
    let so_rows: Vec<Option<String>> =
        sqlx::query_scalar("SELECT gia_tri::text FROM theo_doi_thua WHERE dia_ban_id = $1 ORDER BY tab DESC, thu_tu, id")
            .bind(db)
            .fetch_all(&mut *g.kn)
            .await?;
    let so = if so_rows.is_empty() {
        None
    } else {
        Some(
            so_rows
                .iter()
                .map(|s| s.as_deref().map_or(Ok(J::Rong), |s| crate::tuyen::ban_do::json::doc(s.as_bytes())))
                .collect::<Kq<Vec<J>>>()?,
        )
    };
    let (mut lon, mut cac_bang) = (0i64, Vec::new());
    if let Some((po_id, _, _)) = &po_cu {
        let ds: Vec<(String, String)> = sqlx::query_as("SELECT ma_dong, ma_ho_so FROM ra_soat_dong WHERE phien_ocr_id = $1")
            .bind(po_id)
            .fetch_all(&mut *g.kn)
            .await?;
        for (ma_dong, ma_hs) in &ds {
            let Some((_, n)) = ma_dong.rsplit_once('#') else { continue };
            if n.chars().any(|c| !c.is_ascii() && c.is_numeric()) {
                return Err(nhuong("ID dòng có chữ số ngoài ASCII"));
            }
            if !n.is_empty() && n.bytes().all(|b| b.is_ascii_digit()) && loi::ma::khoa_ma_ho_so(ma_hs) == khoa {
                lon = lon.max(n.parse::<i64>().map_err(|_| nhuong("số ID dòng quá lớn"))?);
            }
        }
        // RS.cac_bang → bảng đang dùng (bảng chính trước, còn lại theo tên; bảng đã cất `…_cu_…` thì không)
        let mut ten: Vec<String> = sqlx::query_scalar("SELECT DISTINCT bang FROM ra_soat_dong WHERE phien_ocr_id = $1")
            .bind(po_id)
            .fetch_all(&mut *g.kn)
            .await?;
        ten.sort_by(|a, b| (a.as_str() != BANG_CHINH, a).cmp(&(b.as_str() != BANG_CHINH, b)));
        cac_bang = ten
            .into_iter()
            .filter(|b| !b.contains("_cu_") && cau_hinh::phien::la_bang_ra_soat(b))
            .collect();
    }
    if cac_bang.is_empty() {
        cac_bang.push(BANG_CHINH.to_string());
    }
    let (mf_cu, tk_cu) = match &po_cu {
        Some((_, m, t)) => (m.clone(), t.clone()),
        None => (None, None),
    };
    let vao = Vao {
        ma: &ma,
        don_vi: &don_vi,
        ma_phien: &ma_phien,
        db_ma: &db_ma,
        ma_xa: &ma_xa,
        dw: &dw,
        hom_nay,
        cccd: &cccd,
        tep,
        so,
        id_dau: lon + 1,
        mf_cu,
        tk_cu,
        cac_bang,
    };
    let ra = tokio::task::block_in_place(|| tinh(&vao))?;
    drop(vao);
    let quet_tep: Vec<(String, &str, i64)> = tep_don
        .iter()
        .zip(&co_tep)
        .map(|((ten, _, sha), co)| -> Kq<(String, &str, i64)> { Ok((chuan_duong(&format!("{ma}/{ten}"))?, sha.as_str(), *co)) })
        .collect::<Kq<_>>()?;
    let form_cccd = if ph::lay(&cccd, "so").is_some_and(ph::dung) && ph::lay(&cccd, "ngay_sinh").is_some_and(ph::dung) {
        let t: Dict = dk::O_THE
            .iter()
            .map(|k| {
                (
                    (*k).into(),
                    ph::lay(&cccd, k).filter(|v| ph::dung(v)).cloned().unwrap_or(J::Chu("".into())),
                )
            })
            .collect();
        Some(jsonb(&J::Tu(t))?)
    } else {
        None
    };
    let gio_vn = (chrono::Utc::now().naive_utc() + chrono::TimeDelta::hours(7))
        .format("%Y-%m-%dT%H:%M:%S+07:00")
        .to_string();
    let chuyen = jsonb(&J::Tu(vec![
        ("luc".into(), J::Chu(gio_vn.into())),
        (
            "tep".into(),
            J::Ds(
                tep_don
                    .iter()
                    .map(|(ten, _, sha)| {
                        J::Tu(vec![
                            ("ten".into(), J::Chu(ten.as_str().into())),
                            ("sha256".into(), J::Chu(sha.as_str().into())),
                        ])
                    })
                    .collect(),
            ),
        ),
        ("nguon".into(), J::Chu(DON_NGUON_NHAP_DON.into())),
        ("phien".into(), J::Chu(ma_phien.as_str().into())),
    ]))?;
    // ==== lệnh ghi (thứ tự như các lần flush của bản Python)
    // HS.lay_phien_ocr: tạo phiên nếu chưa có
    let (po_id, hien_po) = match &po_cu {
        Some((id, m, t)) => (*id, [m.as_ref().map(tu_cj).transpose()?, t.as_ref().map(tu_cj).transpose()?]),
        None => {
            let id: i64 = sqlx::query_scalar("INSERT INTO phien_ocr (dia_ban_id, ma) VALUES ($1, $2) RETURNING id")
                .bind(db)
                .bind(&ma_phien)
                .fetch_one(&mut *g.kn)
                .await?;
            (id, [None, None])
        }
    };
    let cac_tep: Vec<(&str, &str, i64, i64)> = ra.cac_tep.iter().map(|(a, b, c, n)| (a.as_str(), b.as_str(), *c, *n)).collect();
    let kq_hs = super::nhap::ap_ho_so(g, po_id, None, &ma, &ra.ket_qua, &cac_tep).await?;
    let mut doi: [Option<&str>; 2] = [None, None];
    for (i, (moi, s)) in [(&ra.mf_j, &ra.mf), (&ra.tk_j, &ra.tk)].into_iter().enumerate() {
        let giong = match &hien_po[i] {
            Some(c) => bang_py(c, moi)?,
            None => false,
        };
        if !giong {
            doi[i] = Some(s.as_str());
        }
    }
    if doi.iter().any(Option::is_some) {
        sqlx::query(
            "UPDATE phien_ocr SET manifest = CASE WHEN $2 THEN $3::jsonb ELSE manifest END,
                    tong_ket = CASE WHEN $4 THEN $5::jsonb ELSE tong_ket END WHERE id = $1",
        )
        .bind(po_id)
        .bind(doi[0].is_some())
        .bind(doi[0])
        .bind(doi[1].is_some())
        .bind(doi[1])
        .execute(&mut *g.kn)
        .await?;
    }
    let mut ap = serde_json::Map::new();
    for b in &ra.bang {
        let dem: Dem = ap_bang(g, po_id, b).await?;
        ap.insert(
            b.ten.clone(),
            serde_json::to_value(&dem).map_err(|_| nhuong("không viết được JSON"))?,
        );
    }
    // hai PDF vào hồ sơ quét đơn ĐKĐĐ của thôn (HQ.ghi)
    let q = super::nhap::ghi_ho_so_quet(g, db, "ddk", &don_vi, &quet_tep, false).await?;
    // HS.ghi_tom_tat: hồ sơ thêm → nhật ký không người + sự kiện
    let tom_tat = json!({
        "phien_ocr_id": po_id, "phien": ma_phien, "them": i64::from(kq_hs == "them"), "sua": i64::from(kq_hs == "sua"),
        "khong_doi": i64::from(kq_hs == "khong_doi"), "tep_moi": 0, "byte_moi": 0, "so_loi": 0,
    })
    .to_string();
    if kq_hs != "khong_doi" {
        sqlx::query(
            "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
             VALUES (NULL, NULL, $1, 'nhap', 'ho_so_phien', $2, 'null'::jsonb, $3::jsonb)",
        )
        .bind(db)
        .bind(po_id.to_string())
        .bind(&tom_tat)
        .execute(&mut *g.kn)
        .await?;
        g.phat_v("nhap", "ho_so_phien", &po_id.to_string(), db, tom_tat).await?;
    }
    let su_quet = json!({"loai": "ddk", "don_vi": don_vi, "them": q.them, "thay": q.thay, "giu": q.giu, "bo": q.bo}).to_string();
    g.phat_v("sua", "ho_so_quet", &db.to_string(), db, su_quet).await?;
    let su_bang = json!({"phien_ocr_id": po_id, "phien": ma_phien, "bang": ap, "nhap_don": ma}).to_string();
    g.phat_v("nhap", "ra_soat_bang", &po_id.to_string(), db, su_bang).await?;
    let po = rd::phien_ocr(&mut *g.kn, po_id).await?.ok_or(nhuong("phiên vừa ghi"))?;
    let bang0 = ra.bang.first().map(|b| b.ten.clone()).unwrap_or_else(|| BANG_CHINH.to_string());
    super::ra_soat::hen_so_nen(g, &po, &bang0).await?;
    // ---- đơn thành Đã chuyển (kết quả đọc thẻ giữ kèm đơn khi đủ số + ngày sinh)
    sqlx::query(
        "UPDATE don_dkdd SET form = CASE WHEN $2 THEN form || jsonb_build_object('cccd', $3::jsonb) ELSE form END,
                trang_thai = 'da_chuyen', chuyen = $4::jsonb, phien_ban = phien_ban + 1, sua_luc = now() WHERE id = $1",
    )
    .bind(id)
    .bind(form_cccd.is_some())
    .bind(form_cccd.as_deref())
    .bind(&chuyen)
    .execute(&mut *g.kn)
    .await?;
    let sau = json!({"ma": ma, "phien": ma_phien, "so_dong": ra.so_dong}).to_string();
    g.nhat_ky_v("luu_ho_so", "don_dkdd", Some(id.to_string()), None, Some(sau), Some(db))
        .await?;
    let moi = dk::doc(g, dk::MOT, id).await?.ok_or(nhuong("đơn vừa ghi"))?;
    dk::phat_don(g, "sua", &moi).await?;
    let j = moi.ra_don(
        true,
        false,
        vec![(
            "phien",
            J::Tu(vec![
                ("phien".into(), J::Chu(ma_phien.as_str().into())),
                ("so_dong".into(), J::So(ra.so_dong)),
            ]),
        )],
    );
    let than = dk::in_j(&j)?;
    g.tra_lap_v(&lap, StatusCode::OK, than).await
}

#[cfg(test)]
mod thu {
    use super::*;

    #[test]
    fn dia_ban_chon_nhu_config() {
        let goc = std::env::temp_dir().join(format!("banin_luu_ho_so_db_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&goc);
        // không biến, không tệp → None
        assert!(!co_dia_ban_chon(None, &goc));
        // biến có chữ → địa bàn; biến chỉ khoảng trắng → '' (None); biến rỗng → đọc tệp
        assert!(co_dia_ban_chon(Some(" bac_ninh/cam_ly "), &goc));
        assert!(!co_dia_ban_chon(Some("  "), &goc));
        let tep = goc.join("data").join("cau_hinh.json");
        std::fs::create_dir_all(tep.parent().unwrap()).unwrap();
        for (noi_dung, co) in [
            (r#"{"dia_ban": "bac_ninh/cam_ly"}"#, true),
            (r#"{"dia_ban": "  "}"#, false),
            (r#"{"dia_ban": null, "khac": 1}"#, false),
            (r#"{"khac": 1}"#, false),
            (r#"{"dia_ban": 5}"#, true),
            ("[1]", true),
            ("{hỏng", true),
        ] {
            std::fs::write(&tep, noi_dung).unwrap();
            assert_eq!(co_dia_ban_chon(None, &goc), co, "{noi_dung}");
            assert_eq!(co_dia_ban_chon(Some(""), &goc), co, "{noi_dung}");
        }
        // biến khác rỗng thì không đọc tệp: chỉ khoảng trắng → '' (None) dù tệp có địa bàn
        std::fs::write(&tep, r#"{"dia_ban": "x/y"}"#).unwrap();
        assert!(!co_dia_ban_chon(Some(" "), &goc));
        assert!(co_dia_ban_chon(Some("a/b"), &goc));
        let _ = std::fs::remove_dir_all(&goc);
    }

    #[test]
    fn ngay_sinh_nhu_strptime() {
        let n = |s: &str| match ngay_qr(s).unwrap() {
            V::Ngay(n) => n.iso(),
            _ => String::new(),
        };
        assert_eq!(n("15/10/1993"), "1993-10-15");
        assert_eq!(n(" 1/2/1990 "), "1990-02-01");
        assert_eq!(n("31/02/1990"), "");
        assert_eq!(n("1990-02-01"), "");
        assert_eq!(n("01/02/90"), "");
    }

    #[test]
    fn o_so_nhu_ghi_roi_doc_xlsx() {
        let c = |s: &str| J::Chu(s.into());
        assert_eq!(o_so(Some(&c(" 23 ")), true).unwrap(), "23");
        assert_eq!(o_so(Some(&c("023")), true).unwrap(), "023");
        assert_eq!(o_so(Some(&c("#N/A")), false).unwrap(), "");
        assert_eq!(o_so(None, true).unwrap(), "");
        assert!(o_so(Some(&c("2.5")), true).is_err());
        assert_eq!(o_so(Some(&c("2.5")), false).unwrap(), "2.5");
        assert!(o_so(Some(&J::So(3)), true).is_err());
        assert!(o_so(Some(&c("-0")), true).is_err());
        assert!(o_so(Some(&c("-5")), true).is_err());
        assert!(o_so(Some(&c("1234567890123456")), true).is_err());
        assert_eq!(o_so(Some(&c("123456789012345")), true).unwrap(), "123456789012345");
        assert_eq!(o_so(Some(&c("-0")), false).unwrap(), "-0");
        assert_eq!(khoa_so(" 007 "), "7");
    }

    #[test]
    fn chi_muc_so_loc_thua_bo_dong_ocr_dong_dau_thang() {
        let dong = |to: &str, thua: &str, chu: &str, sheet: &str| {
            J::Tu(vec![
                (COT_TO.into(), J::Chu(to.into())),
                (COT_THUA.into(), J::Chu(thua.into())),
                (COT_CHU.into(), J::Chu(chu.into())),
                (COT_SHEET.into(), J::Chu(sheet.into())),
            ])
        };
        let kt: HashSet<(String, String)> = [("23".to_string(), "67".to_string())].into();
        let ds = [
            dong("23", "67", "Ocr", " Hồ sơ OCR "),
            dong("023", "67", "Một", ""),
            dong("23", "067", "Hai", ""),
            dong("23", "99", "Khác", ""),
        ];
        let so = chi_muc_so(&ds, &kt).unwrap();
        assert_eq!(so.len(), 1);
        assert_eq!(so.get(&("23".into(), "67".into())).map(String::as_str), Some("Một"));
        let hong = [J::Tu(vec![
            (COT_TO.into(), J::Chu("23".into())),
            (COT_THUA.into(), J::Chu("67".into())),
            ("x".into(), J::Ds(vec![])),
        ])];
        assert!(chi_muc_so(&hong, &kt).is_err());
    }
}
