//! Chạy mọi ca chuẩn trong `ca/*.json` (kết quả bản Python) qua bản Rust; cách mã hóa ca ở `ca/ca.py`.

#![allow(clippy::unwrap_used, clippy::panic)] // hàm phụ của test nằm ngoài #[test]

use std::collections::{BTreeMap, HashSet};

use loi::dia_chi::{BangTra, CauHinh, DiaChi2Cap};
use loi::dong::{DiaBan, HaiCap};
use loi::gia::{Tu, V};
use loi::hinh_hoc::Diem;
use loi::ngay::{Ngay, OoNgay};
use loi::nhan::{LoaiNhan, Ma, Nhan};
use loi::quy_doi::{Bang, Muc};
use loi::thon::{Nhom, ThonCu};
use loi::to::{Doan, KhoaSap};
use loi::trang::{Trang, Tu as TuOcr};
use loi::ui_core::cua;
use loi::{Loi, chu, dia_chi, don, dong, gcn, hinh_hoc, ma, ngay, nhan, py, quy_doi, quy_tac, so, the, thon, to};
use serde_json::{Value, json};

fn doc(tep: &str) -> Value {
    let f = format!("{}/ca/{tep}", env!("CARGO_MANIFEST_DIR"));
    serde_json::from_str(&std::fs::read_to_string(&f).unwrap()).unwrap()
}

// ---------------------------------------------------------------- giải mã tham số
/// `str(v)` của Python
fn chuoi(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Number(n) if n.is_f64() => py::repr(n.as_f64().unwrap()),
        Value::Number(n) => n.to_string(),
        Value::Null => "None".to_string(),
        Value::Bool(b) => if *b { "True" } else { "False" }.to_string(),
        _ => panic!("không phải chuỗi: {v}"),
    }
}

/// `'' if v is None else str(v)`
fn c(v: &Value) -> String {
    if v.is_null() { String::new() } else { chuoi(v) }
}

/// `str(v or '')`
fn h(v: &Value) -> String {
    if v.is_null() || v.as_f64() == Some(0.0) || v == &Value::Bool(false) {
        String::new()
    } else {
        chuoi(v)
    }
}

fn con<'a>(v: &'a Value, loai: &str) -> &'a Vec<Value> {
    v.get(loai).unwrap_or(v).as_array().unwrap()
}

fn cac(v: &Value) -> Vec<String> {
    (if v.get("$t").is_some() { con(v, "$t") } else { con(v, "$s") })
        .iter()
        .map(c)
        .collect()
}

fn cap(v: &Value) -> Vec<(String, &Value)> {
    con(v, "$d").iter().map(|x| (chuoi(&x[0]), &x[1])).collect()
}

fn lay<'a>(v: &'a Value, khoa: &str) -> Option<&'a Value> {
    cap(v).into_iter().find(|(k, x)| k == khoa && !x.is_null()).map(|(_, x)| x)
}

fn nhom(v: &Value) -> Nhom {
    cap(v).into_iter().map(|(k, x)| (k, cac(x))).collect()
}

fn thon_cu(v: &Value) -> ThonCu {
    cap(v).into_iter().map(|(k, x)| (k, nhom(x))).collect()
}

fn muc(v: &Value, khoa: &str) -> Vec<Muc> {
    let Some(ds) = lay(v, khoa) else { return Vec::new() };
    let so = |m: &Value, k: &str| lay(m, k).and_then(Value::as_i64).unwrap_or(0);
    ds.as_array()
        .unwrap()
        .iter()
        .map(|m| Muc {
            ten: lay(m, "ten").map_or(String::new(), chuoi),
            to_tu: so(m, "to_tu"),
            to_den: so(m, "to_den"),
            cong: so(m, "cong"),
        })
        .collect()
}

fn bang(v: &Value) -> Option<Bang> {
    if v.is_null() || cap(v).is_empty() {
        return None;
    }
    Some(Bang {
        mac_dinh: muc(v, "mac_dinh"),
        xa_cu: muc(v, "xa_cu"),
        xa_moi: lay(v, "xa_moi").map_or(String::new(), chuoi),
        thon_xa_cu: lay(v, "thon_xa_cu").map_or(Vec::new(), |t| cap(t).into_iter().map(|(a, b)| (a, chuoi(b))).collect()),
    })
}

fn cau_hinh(v: &Value) -> Option<CauHinh> {
    if v.is_null() || cap(v).is_empty() {
        return None;
    }
    let doi = |x: &Value| if x.is_array() { cac(x) } else { vec![chuoi(x)] };
    Some(CauHinh {
        xa_moi: chuoi(lay(v, "xa_moi").unwrap()),
        tinh_moi: chuoi(lay(v, "tinh_moi").unwrap()),
        xa_cu: lay(v, "xa_cu").map_or(Vec::new(), cac),
        thon_doi: lay(v, "thon_doi").map_or(Vec::new(), |t| cap(t).into_iter().map(|(k, x)| (k, doi(x))).collect()),
    })
}

fn bang_tra() -> BangTra {
    let v = doc("bang_dia_chi.json");
    let mut b = BangTra::default();
    for x in v["tdp"].as_array().unwrap() {
        let ds = x[1]
            .as_array()
            .unwrap()
            .iter()
            .map(|d| (d[0].as_str().map(str::to_string), chuoi(&d[1])))
            .collect();
        b.tdp.insert(chuoi(&x[0]), ds);
    }
    for x in v["phuong"].as_array().unwrap() {
        let ds = x[1].as_array().unwrap().iter().map(|d| (chuoi(&d[0]), chuoi(&d[1]))).collect();
        b.phuong.insert(chuoi(&x[0]), ds);
    }
    b
}

fn diem(v: &Value) -> Diem {
    let so = |x: &Value| x.as_f64().unwrap_or(f64::NAN); // {"$f": "inf"}: cùng đường "không chắc"
    let t = con(v, "$t");
    [so(&t[0]), so(&t[1])]
}

fn duong(v: &Value) -> Vec<Diem> {
    v.as_array().unwrap().iter().map(diem).collect()
}

fn cac_duong(v: &Value) -> Vec<Vec<Diem>> {
    v.as_array().unwrap().iter().map(duong).collect()
}

/// Giá trị bất kỳ.
fn gia(v: &Value) -> V {
    match v {
        Value::Null => V::Rong,
        Value::Bool(b) => V::Dung(*b),
        Value::Number(n) => n.as_i64().map_or_else(|| V::Thuc(n.as_f64().unwrap()), V::So),
        Value::String(s) => V::Chu(s.clone()),
        Value::Array(ds) => V::Ds(ds.iter().map(gia).collect()),
        Value::Object(o) => {
            let (loai, x) = o.iter().next().unwrap();
            match loai.as_str() {
                "$t" => V::Bo(x.as_array().unwrap().iter().map(gia).collect()),
                "$ngay" => V::Ngay(ngay::ngay(x.as_str().unwrap()).unwrap()),
                "$d" => V::Tu(tu(v)),
                "$f" => V::Thuc(x.as_str().unwrap().parse().unwrap()),
                // datetime và set: dict một khóa cùng dấu (loi::ui_core::gio)
                "$gio" => V::Tu(Tu(vec![("$gio".into(), V::Chu(chuoi(x)))])),
                "$s" => V::Tu(Tu(vec![("$s".into(), V::Ds(x.as_array().unwrap().iter().map(gia).collect()))])),
                _ => panic!("chưa đọc {loai}"),
            }
        }
    }
}

fn tu(v: &Value) -> Tu {
    Tu(cap(v).into_iter().map(|(k, x)| (k.into(), gia(x))).collect())
}

fn cac_gia(v: &Value) -> Vec<V> {
    v.as_array().unwrap().iter().map(gia).collect()
}

fn trang(v: &Value) -> Trang {
    let chu = |k: &str| lay(v, k).map_or(String::new(), chuoi);
    let so = |x: &Value| x.as_i64().unwrap();
    let ds = |k: &str| lay(v, k).map_or(Vec::new(), |x| x.as_array().unwrap().iter().map(|t| con(t, "$t").clone()).collect());
    Trang {
        file: chu("file"),
        page: lay(v, "page").and_then(Value::as_i64).unwrap(),
        image: chu("image"),
        engine: chu("engine"),
        status: chu("status"),
        error: chu("error"),
        text: chu("text"),
        mean_conf: lay(v, "mean_conf").map_or(V::Thuc(0.0), gia),
        words: ds("words")
            .iter()
            .map(|w| TuOcr {
                conf: w[0].as_f64().unwrap(),
                x: so(&w[1]),
                y: so(&w[2]),
                w: so(&w[3]),
                h: so(&w[4]),
            })
            .collect(),
        offsets: ds("offsets")
            .iter()
            .map(|o| (so(&o[0]), so(&o[1]), usize::try_from(so(&o[2])).unwrap()))
            .collect(),
        alt: lay(v, "alt").map(|a| Box::new(trang(a))),
        text_focus: chu("text_focus"),
    }
}

fn cac_trang(v: &Value) -> Vec<Trang> {
    v.as_array().unwrap().iter().map(trang).collect()
}

// ---------------------------------------------------------------- mã hóa kết quả
fn ra_gia(v: &V) -> Value {
    match v.that() {
        V::Rong => Value::Null,
        V::Dung(b) => json!(b),
        V::So(n) => json!(n),
        V::Thuc(x) => so_thuc(*x),
        V::Chu(s) => json!(s),
        V::Ngay(n) => ra_ngay(Some(*n)),
        V::Ds(ds) => ds.iter().map(ra_gia).collect(),
        V::Bo(ds) => t(ds.iter().map(ra_gia).collect()),
        V::Tu(d) => ra_tu(d),
        V::Chung(_) => unreachable!(),
    }
}

fn ra_tu(d: &Tu) -> Value {
    match d.0.as_slice() {
        [(k, V::Chu(s))] if k == "$gio" => return json!({ "$gio": s }),
        [(k, V::Ds(ds))] if k == "$s" => return json!({ "$s": ra_cac(ds) }),
        _ => {}
    }
    ra_dict(d.0.iter().map(|(k, x)| (k.to_string(), ra_gia(x))).collect())
}

fn ra_cac(ds: &[V]) -> Value {
    ds.iter().map(ra_gia).collect()
}

fn t(ds: Vec<Value>) -> Value {
    json!({ "$t": ds })
}

fn so_thuc(x: f64) -> Value {
    if x.is_finite() { json!(x) } else { json!({"$f": py::repr(x)}) }
}

fn ra_ngay(n: Option<Ngay>) -> Value {
    n.map_or(
        Value::Null,
        |n| json!({"$ngay": format!("{:04}-{:02}-{:02}", n.nam, n.thang, n.ngay)}),
    )
}

fn ra_duong(ds: Vec<Vec<Diem>>) -> Value {
    ds.into_iter()
        .map(|d| d.into_iter().map(|[x, y]| t(vec![json!(x), json!(y)])).collect::<Value>())
        .collect()
}

fn ra_dict<V: Into<Value>>(ds: Vec<(String, V)>) -> Value {
    json!({"$d": ds.into_iter().map(|(k, v)| json!([k, v.into()])).collect::<Vec<_>>()})
}

fn ra_dia_chi(d: DiaChi2Cap, co_ma: bool) -> Value {
    let mut ds = vec![("X".to_string(), json!(d.x))];
    if co_ma {
        ds.push(("ma_xa".to_string(), json!(d.ma_xa)));
    }
    ds.push(("ok".to_string(), json!(d.ok)));
    ds.push(("ly_do".to_string(), json!(d.ly_do)));
    ra_dict(ds)
}

/// None giữ None
fn giu(v: &Value, ham: impl Fn(&str) -> String) -> Value {
    if v.is_null() { Value::Null } else { json!(ham(&chuoi(v))) }
}

fn ma_chu(v: &Value) -> Option<Ma> {
    match v.as_str() {
        Some("tcvn3") => Some(Ma::Tcvn3),
        Some(_) => Some(Ma::Unicode),
        None => None,
    }
}

/// Ô bảng Bước 1: None / NaN → ''
fn o(v: &Value) -> String {
    if v.get("$f").is_some() { String::new() } else { c(v) }
}

#[allow(clippy::too_many_lines)]
fn chay(ten: &str, v: &[Value], bt: &BangTra) -> Result<Value, Loi> {
    Ok(match ten {
        "nfc" => json!(chu::nfc(&c(&v[0]))),
        "khong_dau" => json!(chu::khong_dau(&h(&v[0]))),
        "chuan_tdp" => json!(chu::chuan_tdp(&c(&v[0]))),
        "chuan_hoa_ten" => json!(chu::chuan_hoa_ten(&chuoi(&v[0]))),
        "tdp_tu_ten_file" => json!(chu::tdp_tu_ten_file(&h(&v[0]))?),
        "ten_don_vi" => json!(chu::ten_don_vi(&c(&v[0]))),
        "loi_ma_phien" => json!(chu::loi_ma_phien(&c(&v[0]))),
        "loi_don_vi" => json!(chu::loi_don_vi(&c(&v[0]))),
        "loi_ma_xa" => json!(ma::loi_ma_xa(&h(&v[0]))),
        "chuan_to" => json!(to::chuan_to(&c(&v[0]))),
        "doc_day_to" => match &v[0] {
            Value::String(s) => json!(to::doc_day_to(s)?),
            x if x.is_array() || x.get("$t").is_some() => json!(to::doc_day_to(&cac(x).join(", "))?),
            _ => json!([]),
        },
        "chuoi_day_to" => json!(to::chuoi_day_to(&cac(&v[0]))?),
        "thon_theo_to" => ra_dict(thon::thon_theo_to(&nhom(&v[0]))),
        "thon_cu_theo_thon_moi" => {
            let cac_thon: Vec<String> = cap(&v[0]).into_iter().map(|(k, _)| k).collect();
            ra_dict(thon::thon_cu_theo_thon_moi(&cac_thon, &thon_cu(&v[1])))
        }
        "thon_cua_thua" => {
            let theo_cu = v[4].as_bool().unwrap();
            ra_dict(thon::thon_cua_thua(&cac(&v[0]), &c(&v[1]), &thon_cu(&v[2]), &nhom(&v[3]), theo_cu)?)
        }
        "khoa_ma_ho_so" => json!(ma::khoa_ma_ho_so(&c(&v[0]))),
        "chuan_hoa_ten_cot" => json!(chu::chuan_hoa_ten_cot(&c(&v[0]))),
        "strip_accents" => json!(chu::strip_accents(&c(&v[0]))),
        "fold" => json!(chu::fold(&c(&v[0]))),
        "norm_name" => json!(chu::norm_name(&c(&v[0]))),
        "parse_date" => ra_ngay(ngay::parse_date(&c(&v[0]))),
        "parse_area" => so::parse_area(&c(&v[0])).map_or(Value::Null, so_thuc),
        "clean_upper_name" => json!(chu::clean_upper_name(&c(&v[0]))),
        "khoa_ky_hieu_cu" => json!(ma::khoa_ky_hieu_cu(&c(&v[0]))),
        "chuan_serial" => json!(ma::chuan_serial(&c(&v[0]))),
        "digits_close" => json!(ma::digits_close(&c(&v[0]), &c(&v[1]))),
        "khoa_dia_chi" => json!(dia_chi::khoa(&h(&v[0]))),
        "bo_nhan" => json!(dia_chi::bo_nhan(&h(&v[0]))),
        "dia_chi_goc" => json!(dia_chi::goc(&h(&v[0]))),
        "dia_chi_chuan_hoa" => ra_dia_chi(dia_chi::chuan_hoa(&h(&v[0]), bt), true),
        "hai_cap" => {
            let cfg = cau_hinh(&v[1]);
            ra_dia_chi(dia_chi::hai_cap(&h(&v[0]), cfg.as_ref(), &cac(&v[2]), &nhom(&v[3]), bt), false)
        }
        "la_cccd" => json!(ma::la_cccd(&h(&v[0]))),
        "la_cmnd" => json!(ma::la_cmnd(&h(&v[0]))),
        "ngay" if v[0].get("$ngay").is_some() => v[0].clone(),
        "ngay" => ra_ngay(ngay::ngay(&h(&v[0]))),
        "so_to_thua" => json!(ma::so_to_thua(&h(&v[0]))),
        "chuan_so_vao_so" => json!(ma::chuan_so_vao_so(&h(&v[0]))),
        "names_close" => json!(chu::names_close(&c(&v[0]), &c(&v[1]))),
        "ten_cut" => json!(chu::ten_cut(&c(&v[0]), &c(&v[1]))),
        "khoa_dia_danh" => json!(chu::khoa_dia_danh(&h(&v[0]))),
        "xa_ngoai" => json!(quy_doi::xa_ngoai(&h(&v[0]), &bang(&v[1]).unwrap_or_default())?),
        "chon_xa_cu" => {
            let b = bang(&v[1]).unwrap_or_default();
            let (m, ly_do) = quy_doi::chon_xa_cu(&h(&v[0]), &b, v[2].as_str())?;
            let i = m.and_then(|m| b.xa_cu.iter().position(|x| std::ptr::eq(x, m)));
            let m = i.map_or(Value::Null, |i| lay(&v[1], "xa_cu").unwrap()[i].clone());
            t(vec![m, json!(ly_do)])
        }
        "to_thua_bddc" => {
            let (a, b, l) = quy_doi::to_thua_bddc(&h(&v[0]), &h(&v[1]), &h(&v[2]), bang(&v[3]).as_ref(), v[4].as_str())?;
            t(vec![json!(a), json!(b), json!(l)])
        }
        "la_ma_ddk" => json!(ma::la_ma_ddk(&h(&v[0]))),
        "tach_ma" => ma::tach_ma(&h(&v[0])).map_or(Value::Null, |m| t(m.into_iter().map(Value::from).collect())),
        "ma_tam" => json!(ma::ma_tam(&h(&v[0]))),
        "c_tu_to_thua" => json!(ma::c_tu_to_thua(&c(&v[0]), &h(&v[1]), &h(&v[2]))),
        "c_dong" => json!(ma::c_dong(&c(&v[0]), &h(&v[1]), &h(&v[2]), &h(&v[3]), &h(&v[4]))),
        "ma_loai_dat_don" => json!(ma::ma_loai_dat_don(&h(&v[0]))),
        "ten_thu_muc_ho_so" => json!(ma::ten_thu_muc_ho_so(&c(&v[0]))),
        "ma_tu_thu_muc" => json!(ma::ma_tu_thu_muc(&c(&v[0]))),
        "nam_sinh" if v[0].is_number() => return Err(Loi::KhongChac("ô số")), // kiểu ô Excel: việc của bản Python
        "nam_sinh" => json!(ngay::nam_sinh(&c(&v[0]))),
        "norm_number_text" => json!(to::norm_number_text(&o(&v[0]))),
        "make_key" => json!(to::make_key(&o(&v[0]), &o(&v[1]))),
        "primary_land_code" => json!(ma::primary_land_code(&o(&v[0]))),
        "get_land_category" => json!(ma::get_land_category(&o(&v[0]))),
        "khoa_to_thua" => json!(to::khoa_to_thua(&c(&v[0]), &c(&v[1]))),
        "khoa_sap" => match to::khoa_sap(&c(&v[0]))? {
            None => Value::Null,
            Some(KhoaSap::So(x)) => t(vec![json!(0), so_thuc(x), t(vec![])]),
            Some(KhoaSap::Chu(ds)) => {
                let mot = |d| match d {
                    Doan::So(n) => t(vec![json!(0), json!(n), json!("")]),
                    Doan::Chu(s) => t(vec![json!(1), json!(0), json!(s)]),
                };
                t(vec![json!(1), json!(0.0), t(ds.into_iter().map(mot).collect())])
            }
        },
        "chu_chuan" => json!(chu::chu_chuan(&c(&v[0]))),
        "chu_khong_dau" => json!(chu::chu_khong_dau(&c(&v[0]))),
        "kieu_lech" => json!(chu::kieu_lech(&c(&v[0]), &c(&v[1]))),
        "khong_dau_gon" => json!(chu::khong_dau_gon(&h(&v[0]))),
        "khoa_sap_to_thua" => {
            let (a, b, x, d) = to::khoa_sap_to_thua(&chuoi(&v[0]))?;
            t(vec![json!(a), json!(b), json!(x), json!(d)])
        }
        "doc_ngay" => match ngay::doc_ngay(&h(&v[0]), v[1].as_bool().unwrap())? {
            OoNgay::Trong => Value::Null,
            OoNgay::Ngay(n) => ra_ngay(Some(n)),
            OoNgay::Nam(s) => json!(s),
        },
        "chuan_loai_dat" => json!(ma::chuan_loai_dat(&h(&v[0]))),
        "xa_cu_cua_thon_cu" => {
            let b = bang(&v[2]).unwrap_or_default();
            let i = thon::xa_cu_cua_thon_cu(&cac(&v[0]), &cac(&v[1]), &b.xa_cu)?;
            i.map_or(Value::Null, |i| lay(&v[2], "xa_cu").unwrap()[i].clone())
        }
        "bang_ma" => match nhan::bang_ma(&c(&v[0])) {
            Some(Ma::Unicode) => json!("unicode"),
            Some(Ma::Tcvn3) => json!("tcvn3"),
            None => Value::Null,
        },
        "go_ma_kep" => giu(&v[0], nhan::go_ma_kep),
        "sua_ky_tu_thay" => giu(&v[0], nhan::sua_ky_tu_thay),
        "tcvn3_sang_unicode" => giu(&v[0], |s| nhan::tcvn3_sang_unicode(s, ma_chu(&v[1]))),
        "giai_ma_texts" => {
            let ds = v[0].as_array().unwrap();
            let vao: Vec<Nhan> = ds
                .iter()
                .map(|x| Nhan {
                    level: lay(x, "level").map(chuoi),
                    lines: cac(lay(x, "lines").unwrap()),
                })
                .collect();
            let mot = |(x, moi): (&Value, Vec<String>)| {
                let thay = |(k, g): (String, &Value)| {
                    let g = if k == "lines" { json!(moi) } else { g.clone() };
                    (k, g)
                };
                ra_dict(cap(x).into_iter().map(thay).collect())
            };
            ds.iter().zip(nhan::giai_ma_texts(&vao)).map(mot).collect()
        }
        "phan_loai_nhan" => {
            let ma: HashSet<String> = cac(&v[1]).into_iter().collect();
            let (loai, gt) = match nhan::phan_loai(&c(&v[0]), &ma) {
                LoaiNhan::So(n) => (json!("so"), json!(n)),
                LoaiNhan::DienTich(x) => (json!("dien_tich"), json!(x)),
                LoaiNhan::LoaiDat(s) => (json!("loai_dat"), json!(s)),
                LoaiNhan::Ten(s) => (json!("ten"), json!(s)),
                LoaiNhan::Khong => (Value::Null, Value::Null),
            };
            t(vec![loai, gt])
        }
        "tach_dong" => json!(nhan::tach_dong(&cac(&v[0]))),
        "dien_tich" => so_thuc(hinh_hoc::dien_tich(&duong(&v[0]))),
        "tam" => t(hinh_hoc::tam(&duong(&v[0]))?.into_iter().map(so_thuc).collect()),
        "khung_bao" => t(hinh_hoc::khung_bao(&duong(&v[0]))?.into_iter().map(so_thuc).collect()),
        "diem_trong_da_giac" => json!(hinh_hoc::diem_trong_da_giac(diem(&v[0]), &duong(&v[1]))),
        "noi_dau_mut" => ra_duong(hinh_hoc::noi_dau_mut(&cac_duong(&v[0]))?),
        "tach_giao_cat" => ra_duong(hinh_hoc::tach_giao_cat(cac_duong(&v[0]))?),
        "dung_da_giac" => {
            let k = hinh_hoc::dung_da_giac(&cac_duong(&v[0]), v[1].as_bool().unwrap())?;
            let tk = [("dinh", k.dinh), ("canh", k.canh), ("canh_cut", k.canh_cut)];
            t(vec![ra_duong(k.da_giac), ra_dict(tk.map(|(a, b)| (a.to_string(), b)).to_vec())])
        }
        "la_dong_ddk" if v[0].get("$d").is_none() => json!(false),
        "la_dong_ddk" => json!(quy_tac::la_dong_ddk(&tu(&v[0]))?),
        "nguon_goc" => json!(quy_tac::nguon_goc(&gia(&v[0]), &gia(&v[1]), v[2].as_bool().unwrap())?),
        "ap_dung_nguon_goc" => {
            let mut d = tu(&v[0]);
            let doi = quy_tac::ap_dung_nguon_goc(&d, v[1].as_bool().unwrap())?;
            for (cot, _, moi) in &doi {
                d.dat(cot, *moi);
            }
            let doi = doi.into_iter().map(|(a, b, c)| t(vec![json!(a), json!(b), json!(c)])).collect();
            t(vec![doi, ra_tu(&d)])
        }
        "cot_giay_to" => {
            let (bb, be) = quy_tac::cot_giay_to(&tu(&v[0]))?;
            ra_dict(vec![("BB".to_string(), bb), ("BE".to_string(), be)])
        }
        "cot_bat_buoc" => t(quy_tac::cot_bat_buoc(&tu(&v[0]))?.iter().map(|x| json!(x)).collect()),
        "ly_do_xem_lai" => json!(quy_tac::ly_do_xem_lai(&tu(&v[0]))?),
        "classify" => json!(quy_tac::classify(&tu(&v[0]))?),
        "ap_dung_dia_chi_bddc" => {
            let mut d = tu(&v[0]);
            let ma_xa = chuoi(&v[1]);
            quy_tac::ap_dung_dia_chi_bddc(&mut d, &|_| Ok(ma_xa.clone()), bang(&v[2]).as_ref(), v[3].as_str())?;
            ra_tu(&d)
        }
        "parse_gt_page" => ra_cac(&the::parse_gt_page(&trang(&v[0]), 26)?),
        "merge_cards" => {
            let cards = cac_gia(&v[0]);
            let (nguoi, le, _) = the::merge_cards(&cards)?;
            t(vec![ra_cac(&nguoi), le.into_iter().map(|i| ra_gia(&cards[i])).collect()])
        }
        "parse_gcn_pages" => ra_gia(&gcn::parse_gcn_pages(&cac_trang(&v[0]), &v.get(1).map_or(String::new(), chuoi))?),
        "loai_trang" => json!(don::loai_trang(&c(&v[0]))?),
        "parse_don_pages" => ra_gia(&don::parse_don_pages(&cac_trang(&v[0]))?),
        "ma_tu_don" => json!(don::ma_tu_don(&c(&v[0]), &gia(&v[1]))?),
        "build_rows_don" => {
            let (p, o) = (cac_gia(&v[2]), cac_gia(&v[3]));
            let (rows, ghi) = don::build_rows_don(&chuoi(&v[0]), &gia(&v[1]), &p, &o, &gia(&v[4]), &c(&v[5]), &chuoi(&v[6]))?;
            t(vec![ra_cac(&rows), json!(ghi)])
        }
        "build_rows" => {
            let cert = Some(gia(&v[3])).filter(V::co);
            let hai_cap = |s: &str| {
                let d = lay(&v[6], s).unwrap();
                Ok(HaiCap {
                    x: chuoi(lay(d, "X").unwrap()),
                    ok: lay(d, "ok").unwrap() == true,
                    ly_do: chuoi(lay(d, "ly_do").unwrap()),
                })
            };
            let bang = bang(&v[7]);
            let db = DiaBan {
                ma_xa: &|s| Ok(lay(&v[5], s).map_or(String::new(), chuoi)),
                hai_cap: &hai_cap,
                bang: bang.as_ref(),
                don_vi: v[8].as_str(),
            };
            let (rows, ghi) = dong::build_rows(&chuoi(&v[0]), &cac_gia(&v[1]), &cac_gia(&v[2]), cert.as_ref(), &gia(&v[4]), &db)?;
            t(vec![ra_cac(&rows), json!(ghi)])
        }
        _ => match cua::goi(ten, &v.iter().map(gia).collect::<Vec<V>>()) {
            Some(kq) => match kq? {
                Ok(x) => ra_gia(&x),
                Err(e) => json!({"$loi": "LoiO", "cau": e.cau, "truong": e.truong}),
            },
            None => panic!("chưa nối hàm {ten}"),
        },
    })
}

/// Bằng nhau; số so theo giá trị đúng từng bit, không phân biệt 1 và 1.0 (tọa độ nguyên).
fn bang_nhau(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::Number(x), Value::Number(y)) => x == y || x.as_f64() == y.as_f64(),
        (Value::Array(x), Value::Array(y)) => x.len() == y.len() && x.iter().zip(y).all(|(p, q)| bang_nhau(p, q)),
        (Value::Object(x), Value::Object(y)) if x.contains_key("$s") && y.contains_key("$s") => {
            let sap = |v: &Value| {
                let mut ds: Vec<String> = v["$s"].as_array().unwrap().iter().map(Value::to_string).collect();
                ds.sort();
                ds
            };
            sap(a) == sap(b)
        }
        (Value::Object(x), Value::Object(y)) => x.len() == y.len() && x.iter().all(|(k, p)| y.get(k).is_some_and(|q| bang_nhau(p, q))),
        _ => a == b,
    }
}

#[test]
fn moi_ca_trung_ban_python() {
    let bt = bang_tra();
    let mut dem: BTreeMap<String, [usize; 3]> = BTreeMap::new(); // ca, không chắc, lệch
    let mut mau = Vec::new();
    for tep in ["sinh.json", "thu.json", "sinh_ui.json", "thu_ui.json"] {
        for (ten, ds) in doc(tep).as_object().unwrap() {
            for ca in ds.as_array().unwrap() {
                let (vao, ra) = (ca[0].as_array().unwrap(), &ca[1]);
                let d = dem.entry(ten.clone()).or_default();
                d[0] += 1;
                let kq = match chay(ten, vao, &bt) {
                    Ok(x) => x,
                    Err(Loi::GiaTri(cau)) => json!({"$loi": "ValueError", "cau": cau}),
                    Err(Loi::KhongChac(_)) => {
                        d[1] += 1;
                        continue;
                    }
                };
                if !bang_nhau(&kq, ra) {
                    d[2] += 1;
                    if d[2] <= 3 {
                        mau.push(format!("{ten} {}\n  Python {ra}\n  Rust   {kq}", ca[0]));
                    }
                }
            }
        }
    }
    let lech: usize = dem.values().map(|d| d[2]).sum();
    let bang: Vec<String> = dem
        .iter()
        .map(|(t, d)| format!("{t:24} {:6} ca {:4} không chắc {:4} lệch", d[0], d[1], d[2]))
        .collect();
    println!("{}", bang.join("\n"));
    assert!(lech == 0, "{lech} ca lệch\n{}\n{}", bang.join("\n"), mau.join("\n"));
    let khong_chac: usize = dem.values().map(|d| d[1]).sum();
    let tong: usize = dem.values().map(|d| d[0]).sum();
    assert!(khong_chac * 50 < tong, "{khong_chac} / {tong} ca bản Rust không nhận");
}
