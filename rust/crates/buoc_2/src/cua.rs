//! Gọi theo tên với tham số / kết quả JSON — dùng chung cho `cargo test` (bộ ca `ca/*.json`), ví dụ `so_json` (bộ so ngẫu nhiên) và
//! nơi nối sau này. Dạng JSON giống `ca/sinh_ca.py`:
//!
//! - ô: `null`, chữ, số nguyên, số thực, bool; `{"$f": "nan" | "inf" | "-inf"}`, `{"$gio": iso}` (datetime), `{"$t": iso}` (time),
//!   `{"$loi": "#N/A"}` (ô lỗi), `{"$nat": 1}`, `{"$i": "…"}` (số nguyên quá 64 bit → không chắc).
//! - khung: `{"cot": [[tên, kiểu i|f|b|d|o, [ô…]]…], "n": số dòng}`; bảng ô của file: `[[tên sheet, [[ô…]…]]…]`.
//! - sheet ra: `{"ten", "o": [[ô…]…] (bỏ ô None cuối dòng), "kieu": {"A1": {"dam", "nen", "giua", "vien", "so"}}, "rong": [[cột, rộng]],
//!   "cao": [[dòng, cao]], "co_dinh", "loc", "chon": [{"sqref", "f1", "trong", "loi", "hien"}]}`.
//! - sổ đã nạp (SoBang): `[{"ten", "o": [[ô…]…] đủ max_row dòng, "at": ["A2"…] ô định dạng "@", "chon": ["P2:P9"…]}]`.

use serde_json::{Map, Value, json};

use crate::danh_dau::{GtThua, KqDanhDau, SoDong, ThamSo, Thua, danh_dau};
use crate::ghep::{XungDot, merge};
use crate::ghi::{Chon, SheetRa, Vung, write_tracker};
use crate::khung::{self, Cot, Khung, Kieu};
use crate::lenh::{VaoLenh, chay};
use crate::loi::{Kq, Loi};
use crate::nguon::{BangSo, read_dien, read_existing, read_source};
use crate::o::{self, O};
use crate::so_bang::danh_dau_da_thu;
use crate::tu::Tu;
use crate::{cot, danh_dau as dd};

fn sai<T>() -> Kq<T> {
    Err(Loi::KhongChac("tham số JSON sai dạng"))
}

pub fn o_tu(v: &Value) -> Kq<O> {
    Ok(match v {
        Value::Null => O::Trong,
        Value::String(s) => O::Chu(s.clone()),
        Value::Bool(b) => O::Bool(*b),
        Value::Number(n) => match n.as_i64() {
            Some(i) if !n.is_f64() => O::Nguyen(i),
            _ if n.is_u64() => return Err(Loi::KhongChac("số nguyên quá 64 bit")),
            _ => O::Thuc(n.as_f64().unwrap_or(f64::NAN)),
        },
        Value::Object(m) => {
            let (k, x) = m.iter().next().ok_or(Loi::KhongChac("ô JSON rỗng"))?;
            let chu = x.as_str().unwrap_or_default().to_string();
            match k.as_str() {
                "$f" => O::Thuc(match chu.as_str() {
                    "inf" => f64::INFINITY,
                    "-inf" => f64::NEG_INFINITY,
                    _ => f64::NAN,
                }),
                "$gio" => O::Ngay(chu),
                "$t" => O::Gio(chu),
                "$loi" => O::Loi(chu),
                "$nat" => O::NaT,
                "$i" => return Err(Loi::KhongChac("số nguyên quá 64 bit")),
                _ => return sai(),
            }
        }
        Value::Array(_) => return sai(),
    })
}

pub fn o_ra(v: &O) -> Value {
    match v {
        O::Trong => Value::Null,
        O::Chu(s) => json!(s),
        O::Nguyen(n) => json!(n),
        O::Thuc(x) if x.is_nan() => json!({"$f": "nan"}),
        O::Thuc(x) if x.is_infinite() => json!({"$f": if *x > 0.0 { "inf" } else { "-inf" }}),
        O::Thuc(x) => json!(x),
        O::Bool(b) => json!(b),
        O::Ngay(s) => json!({"$gio": s}),
        O::Gio(s) => json!({"$t": s}),
        O::Loi(s) => json!({"$loi": s}),
        O::NaT => json!({"$nat": 1}),
    }
}

fn ds(v: &Value) -> Kq<&Vec<Value>> {
    v.as_array().ok_or(Loi::KhongChac("tham số JSON không phải danh sách"))
}

fn chu(v: &Value) -> Kq<String> {
    v.as_str().map(str::to_string).ok_or(Loi::KhongChac("tham số JSON không phải chữ"))
}

fn dong_tu(v: &Value) -> Kq<Vec<Vec<O>>> {
    ds(v)?.iter().map(|r| ds(r)?.iter().map(o_tu).collect()).collect()
}

pub fn bang_tu(v: &Value) -> Kq<BangSo> {
    let sheet = ds(v)?
        .iter()
        .map(|x| {
            let x = ds(x)?;
            Ok((chu(x.first().unwrap_or(&Value::Null))?, dong_tu(x.get(1).unwrap_or(&Value::Null))?))
        })
        .collect::<Kq<_>>()?;
    Ok(BangSo { sheet })
}

fn kieu_chu(k: Kieu) -> &'static str {
    match k {
        Kieu::Nguyen => "i",
        Kieu::Thuc => "f",
        Kieu::Bool => "b",
        Kieu::Ngay => "d",
        Kieu::Doi => "o",
    }
}

pub fn khung_ra(k: &Khung) -> Value {
    let cot: Vec<Value> = k
        .cot
        .iter()
        .map(|c| json!([o_ra(&c.ten), kieu_chu(c.kieu), c.gt.iter().map(o_ra).collect::<Vec<_>>()]))
        .collect();
    json!({"cot": cot, "n": k.so_dong})
}

pub fn khung_tu(v: &Value) -> Kq<Khung> {
    let cot = ds(v.get("cot").unwrap_or(&Value::Null))?
        .iter()
        .map(|c| {
            let c = ds(c)?;
            let kieu = match c.get(1).and_then(Value::as_str) {
                Some("i") => Kieu::Nguyen,
                Some("f") => Kieu::Thuc,
                Some("b") => Kieu::Bool,
                Some("d") => Kieu::Ngay,
                Some("o") => Kieu::Doi,
                _ => return sai(),
            };
            let gt = ds(c.get(2).unwrap_or(&Value::Null))?.iter().map(o_tu).collect::<Kq<_>>()?;
            Ok(Cot {
                ten: o_tu(c.first().unwrap_or(&Value::Null))?,
                kieu,
                gt,
            })
        })
        .collect::<Kq<_>>()?;
    let so_dong = v
        .get("n")
        .and_then(Value::as_u64)
        .and_then(|n| usize::try_from(n).ok())
        .unwrap_or(0);
    Ok(Khung { cot, so_dong })
}

fn khung_co(v: &Value) -> Kq<Option<Khung>> {
    if v.is_null() { Ok(None) } else { khung_tu(v).map(Some) }
}

fn xd_ra(x: &XungDot) -> Value {
    Value::Array(x.o().iter().map(o_ra).collect())
}

fn xd_tu(v: &Value) -> Kq<XungDot> {
    let x = ds(v)?;
    let lay = |i: usize| x.get(i).and_then(Value::as_str).unwrap_or_default().to_string();
    Ok(XungDot {
        khoa: o_tu(x.first().unwrap_or(&Value::Null))?,
        cot: lay(1),
        dang: lay(2),
        moi: lay(3),
        ghi_chu: lay(4),
    })
}

fn ten_o(dong: usize, cot: usize) -> String {
    format!("{}{dong}", cot::chu_cot(cot))
}

/// Giá trị một sheet: bỏ ô None cuối mỗi dòng.
fn luoi_ra(o: &[Vec<O>]) -> Value {
    Value::Array(
        o.iter()
            .map(|r| {
                let n = r.iter().rposition(|v| !matches!(v, O::Trong)).map_or(0, |i| i + 1);
                Value::Array(r.iter().take(n).map(o_ra).collect())
            })
            .collect(),
    )
}

fn chon_ra(c: &Chon) -> Value {
    json!({"sqref": c.sqref(), "f1": c.cong_thuc, "trong": c.cho_trong, "loi": c.bao_loi, "hien": c.hien_loi})
}

pub fn sheet_ra(w: &SheetRa) -> Value {
    let mut kieu = Map::new();
    for ((r, c), k) in &w.kieu {
        let mut m = Map::new();
        if k.dam {
            m.insert("dam".into(), json!(true));
        }
        if let Some(n) = k.nen {
            m.insert("nen".into(), json!(n));
        }
        if k.giua {
            m.insert("giua".into(), json!(true));
        }
        if k.vien {
            m.insert("vien".into(), json!(true));
        }
        if let Some(d) = k.dinh_dang {
            m.insert("so".into(), json!(d));
        }
        if !m.is_empty() {
            kieu.insert(ten_o(*r, *c), Value::Object(m));
        }
    }
    json!({
        "ten": w.ten,
        "o": luoi_ra(&w.o),
        "kieu": kieu,
        "rong": w.rong_cot.iter().map(|(c, x)| json!([c, x])).collect::<Vec<_>>(),
        "cao": w.cao_dong.iter().map(|(r, x)| json!([r, x])).collect::<Vec<_>>(),
        "co_dinh": w.co_dinh,
        "loc": w.loc,
        "chon": w.chon.iter().map(chon_ra).collect::<Vec<_>>(),
    })
}

/// "A12" → (dòng, cột)
fn toa_do(s: &str) -> Kq<(usize, usize)> {
    let i = s.find(|c: char| c.is_ascii_digit()).ok_or(Loi::KhongChac("tọa độ ô"))?;
    let (chu, so) = s.split_at(i);
    let mut cot = 0usize;
    for c in chu.bytes() {
        if !c.is_ascii_uppercase() {
            return Err(Loi::KhongChac("tọa độ ô"));
        }
        cot = cot * 26 + usize::from(c - b'A' + 1);
    }
    Ok((so.parse().map_err(|_| Loi::KhongChac("tọa độ ô"))?, cot))
}

fn vung_tu(s: &str) -> Kq<Vung> {
    let (a, b) = s.split_once(':').unwrap_or((s, s));
    let (r1, c1) = toa_do(a)?;
    let (r2, c2) = toa_do(b)?;
    Ok(Vung {
        cot_dau: c1,
        dong_dau: r1,
        cot_cuoi: c2,
        dong_cuoi: r2,
    })
}

/// Sổ đã nạp (SoBang) từ JSON.
pub fn so_nap_tu(v: &Value) -> Kq<Vec<SheetRa>> {
    ds(v)?
        .iter()
        .map(|w| {
            let mut s = SheetRa {
                ten: chu(w.get("ten").unwrap_or(&Value::Null))?,
                o: dong_tu(w.get("o").unwrap_or(&Value::Null))?,
                ..SheetRa::default()
            };
            for a in ds(w.get("at").unwrap_or(&json!([])))? {
                let (r, c) = toa_do(&chu(a)?)?;
                s.kieu_mut(r, c).dinh_dang = Some("@");
            }
            for c in ds(w.get("chon").unwrap_or(&json!([])))? {
                let vung = chu(c)?.split_whitespace().map(vung_tu).collect::<Kq<Vec<_>>>()?;
                s.chon.push(Chon {
                    vung,
                    cong_thuc: String::new(),
                    cho_trong: true,
                    bao_loi: None,
                    hien_loi: false,
                });
            }
            Ok(s)
        })
        .collect()
}

pub fn so_nap_ra(sheet: &[SheetRa]) -> Value {
    Value::Array(
        sheet
            .iter()
            .map(|w| {
                let at: Vec<String> = w
                    .kieu
                    .iter()
                    .filter(|x| x.1.dinh_dang == Some("@"))
                    .map(|((r, c), _)| ten_o(*r, *c))
                    .collect();
                json!({"ten": w.ten, "o": luoi_ra(&w.o), "at": at, "chon": w.chon.iter().map(Chon::sqref).collect::<Vec<_>>()})
            })
            .collect(),
    )
}

fn cap_tu(v: &Value) -> Kq<Vec<(String, O)>> {
    ds(v)?
        .iter()
        .map(|x| {
            let x = ds(x)?;
            Ok((chu(x.first().unwrap_or(&Value::Null))?, o_tu(x.get(1).unwrap_or(&Value::Null))?))
        })
        .collect()
}

pub fn tham_so_tu(v: &Value) -> Kq<ThamSo> {
    let cap_nhat = ds(v.get("cap_nhat").unwrap_or(&json!([])))?
        .iter()
        .map(|x| {
            let x = ds(x)?;
            let g = |i: usize| o_tu(x.get(i).unwrap_or(&Value::Null));
            Ok((g(0)?, g(1)?, g(2)?))
        })
        .collect::<Kq<_>>()?;
    let thua = match v.get("thua") {
        Some(Value::Array(a)) => a
            .iter()
            .map(|x| {
                let x = ds(x)?;
                let t: Thua = ds(x.get(1).unwrap_or(&Value::Null))?
                    .iter()
                    .map(|c| {
                        let c = ds(c)?;
                        let gt = c.get(1).unwrap_or(&Value::Null);
                        let gt = match gt.get("$ds") {
                            Some(d) => GtThua::Ds(ds(d)?.iter().map(o_tu).collect::<Kq<_>>()?),
                            None => GtThua::O(o_tu(gt)?),
                        };
                        Ok((chu(c.first().unwrap_or(&Value::Null))?, gt))
                    })
                    .collect::<Kq<Tu<GtThua>>>()?;
                Ok((o_tu(x.first().unwrap_or(&Value::Null))?, t))
            })
            .collect::<Kq<_>>()?,
        _ => Vec::new(),
    };
    let tep = match v.get("tep") {
        Some(Value::Array(a)) => a
            .iter()
            .map(|x| {
                let x = ds(x)?;
                let ab = ds(x.get(1).unwrap_or(&Value::Null))?;
                if ab.len() != 2 {
                    return Err(Loi::KhongChac("tep không phải cặp"));
                }
                let g = |i: usize| o_tu(ab.get(i).unwrap_or(&Value::Null));
                Ok((o_tu(x.first().unwrap_or(&Value::Null))?, (g(0)?, g(1)?)))
            })
            .collect::<Kq<_>>()?,
        _ => Vec::new(),
    };
    let loai_ddk = match v.get("loai").and_then(Value::as_str) {
        None | Some("gcn") => false,
        Some("ddk") => true,
        Some(_) => return Err(Loi::KeyError("loai".to_string())),
    };
    Ok(ThamSo {
        cap_nhat,
        loai_ddk,
        thua,
        tep,
    })
}

pub fn kq_ra(kq: &KqDanhDau) -> Value {
    json!({
        "danh_dau": kq.danh_dau, "da_co": kq.da_co, "khong_co": kq.khong_co,
        "xung_dot": kq.xung_dot.iter().map(|(a, b, c)| json!([a, b, c])).collect::<Vec<_>>(),
        "khong_ap_dung": kq.khong_ap_dung, "them": kq.them, "ghi_chu": kq.ghi_chu,
    })
}

/// Một sheet của sổ máy chủ: (tên, [(Mã tờ-thửa, [(cột, ô)])]).
pub type TheoTabMot = (String, crate::danh_dau::DongSheet);

fn tu_ra(t: &Tu<O>) -> Value {
    Value::Array(t.iter().map(|(c, v)| json!([c, v.str_py()])).collect())
}

/// Sổ của máy chủ từ JSON `[[sheet, [[khóa, [[cột, ô]…]]…]]…]`.
pub fn theo_tab_tu(v: &Value) -> Kq<Vec<TheoTabMot>> {
    ds(v)?
        .iter()
        .map(|t| {
            let t = ds(t)?;
            let dong = ds(t.get(1).unwrap_or(&Value::Null))?
                .iter()
                .map(|d| {
                    let d = ds(d)?;
                    Ok((chu(d.first().unwrap_or(&Value::Null))?, cap_tu(d.get(1).unwrap_or(&Value::Null))?))
                })
                .collect::<Kq<_>>()?;
            Ok((chu(t.first().unwrap_or(&Value::Null))?, dong))
        })
        .collect()
}

fn dong_doi_ra(so: &SoDong) -> Value {
    let doi: Vec<Value> = cot::CAC_SHEET_THUA
        .iter()
        .zip(&so.doi)
        .map(|(t, d)| json!([t, d.iter().map(|(k, o)| json!([k, tu_ra(o)])).collect::<Vec<_>>()]))
        .collect();
    let moi: Vec<Value> = so.moi.iter().map(|(k, o)| json!([k, tu_ra(o)])).collect();
    let (o_doi, them) = so.o_doi();
    let o_doi: Vec<Value> = o_doi
        .iter()
        .map(|(t, ds)| {
            json!([
                t,
                ds.iter()
                    .map(|(k, c)| json!([k, c.iter().map(|(a, b)| json!([a, b])).collect::<Vec<_>>()]))
                    .collect::<Vec<_>>()
            ])
        })
        .collect();
    json!({"doi": doi, "moi": moi, "o_doi": o_doi, "them": them.iter().map(|t| tu_ra(t)).collect::<Vec<_>>()})
}

fn tham(t: &[Value], i: usize) -> &Value {
    t.get(i).unwrap_or(&Value::Null)
}

fn bang_co(v: &Value) -> Kq<Option<BangSo>> {
    if v.is_null() { Ok(None) } else { bang_tu(v).map(Some) }
}

/// Gọi hàm theo tên ca. Lỗi như Python (SystemExit, KeyError…) trả về trong JSON; `Err` chỉ khi không chắc làm trùng.
pub fn goi(ten: &str, t: &[Value]) -> Kq<Value> {
    let mut in_ra = Vec::new();
    let ket = |r: Kq<Value>, in_ra: Vec<String>| -> Kq<Value> {
        match r {
            Ok(v) => Ok(v),
            Err(Loi::Thoat(c)) => Ok(json!({"thoat": c, "in": in_ra})),
            Err(e @ (Loi::KeyError(_) | Loi::CauTrucCu(_))) => Ok(json!({"loi": e.cau_py()})),
            Err(e) => Err(e),
        }
    };
    match ten {
        "doc_excel" => {
            let h = usize::try_from(tham(t, 1).as_u64().unwrap_or(0)).unwrap_or(0);
            let k = khung::doc_excel(&dong_tu(tham(t, 0))?, h, tham(t, 2).as_bool().unwrap_or(false))?;
            Ok(k.as_ref().map_or(Value::Null, khung_ra))
        }
        "read_source" => {
            let r = read_source(&bang_tu(tham(t, 0))?, &mut in_ra).map(|k| json!({"src": khung_ra(&k), "in": in_ra.clone()}));
            ket(r, in_ra)
        }
        "read_dien" => Ok(read_dien(&bang_tu(tham(t, 0))?)?.as_ref().map_or(Value::Null, khung_ra)),
        "read_existing" => {
            let b = bang_co(tham(t, 0))?;
            let r = read_existing(b.as_ref(), &chu(tham(t, 1))?, &chu(tham(t, 2))?, &mut in_ra)
                .map(|k| json!({"df": k.as_ref().map_or(Value::Null, khung_ra), "in": in_ra.clone()}));
            ket(r, in_ra)
        }
        "merge" => {
            let src = khung_tu(tham(t, 0))?;
            let ex = khung_co(tham(t, 1))?;
            let di = khung_co(tham(t, 2))?;
            let r = merge(&src, ex.as_ref(), di.as_ref(), &mut in_ra)?;
            Ok(
                json!({"out": khung_ra(&r.out), "xd": r.xung_dot.iter().map(xd_ra).collect::<Vec<_>>(), "moi": r.so_moi, "cu": r.so_cu, "in": in_ra}),
            )
        }
        "write_tracker" => {
            let df = khung_tu(tham(t, 0))?;
            let xd = ds(tham(t, 1))?.iter().map(xd_tu).collect::<Kq<Vec<_>>>()?;
            Ok(Value::Array(write_tracker(&df, &xd)?.iter().map(sheet_ra).collect()))
        }
        "ghi_dong" => {
            let cot: Vec<String> = ds(tham(t, 0))?.iter().map(chu).collect::<Kq<_>>()?;
            let cot: Vec<&str> = cot.iter().map(String::as_str).collect();
            let dong = ds(tham(t, 1))?.iter().map(cap_tu).collect::<Kq<Vec<_>>>()?;
            Ok(Value::Array(
                write_tracker(&Khung::tu_dong(&cot, &dong), &[])?.iter().map(sheet_ra).collect(),
            ))
        }
        "danh_dau_dong" => {
            let mut so = SoDong::new(&theo_tab_tu(tham(t, 0))?);
            let ts = tham_so_tu(tham(t, 1))?;
            let r = danh_dau(&mut so, &ts).map(|(kq, sua)| {
                let mut v = dong_doi_ra(&so);
                if let Some(m) = v.as_object_mut() {
                    m.insert("kq".into(), kq_ra(&kq));
                    m.insert("sua".into(), json!(sua));
                }
                v
            });
            ket(r, in_ra)
        }
        "danh_dau_dong_chuoi" => {
            // như máy chủ (trung_tam/so_nen.py): nhiều lượt danh_dau (GCN/GT rồi đơn ĐKĐĐ) trên cùng một SoDong
            let mut so = SoDong::new(&theo_tab_tu(tham(t, 0))?);
            let mut cac = Vec::new();
            for x in ds(tham(t, 1))? {
                let ts = tham_so_tu(x)?;
                match danh_dau(&mut so, &ts) {
                    Ok((kq, sua)) => cac.push(json!({"kq": kq_ra(&kq), "sua": sua})),
                    Err(e @ (Loi::KeyError(_) | Loi::CauTrucCu(_))) => return Ok(json!({"loi": e.cau_py(), "luot": cac})),
                    Err(e) => return Err(e),
                }
            }
            let mut v = dong_doi_ra(&so);
            if let Some(m) = v.as_object_mut() {
                m.insert("luot".into(), Value::Array(cac));
            }
            Ok(v)
        }
        "danh_dau_bang" => {
            let sheet = so_nap_tu(tham(t, 0))?;
            let ts = tham_so_tu(tham(t, 2))?;
            let r = danh_dau_da_thu(sheet, &chu(tham(t, 1))?, &ts)
                .map(|(kq, sua, so)| json!({"kq": kq_ra(&kq), "sua": sua, "so": so_nap_ra(&so.ra())}));
            ket(r, in_ra)
        }
        "main" => {
            let nguon = bang_co(tham(t, 0))?;
            let so_cu = bang_co(tham(t, 2))?;
            let (dn, ds_, ts_, sl) = (chu(tham(t, 1))?, chu(tham(t, 3))?, chu(tham(t, 4))?, chu(tham(t, 5))?);
            let r = chay(VaoLenh {
                nguon: nguon.as_ref(),
                duong_nguon: &dn,
                so_cu: so_cu.as_ref(),
                duong_so: &ds_,
                ten_so: &ts_,
                sao_luu: &sl,
            })?;
            Ok(json!({"in": r.in_ra, "loi": r.loi, "ma": r.ma_thoat, "so": r.so.map(|s| s.iter().map(sheet_ra).collect::<Vec<_>>())}))
        }
        "hang" => Ok(hang()),
        "so_m2" => Ok(dd::so_m2(&o_tu(tham(t, 0))?).map_or(Value::Null, |x| o_ra(&O::Thuc(x)))),
        "m2" => Ok(json!(dd::m2(&o_tu(tham(t, 0))?))),
        "so" => Ok(o_ra(&dd::so(&o_tu(tham(t, 0))?)?)),
        "text" => Ok(json!(o::text(&o_tu(tham(t, 0))?))),
        "chuan_so" => Ok(json!(o::chuan_so(&o_tu(tham(t, 0))?))),
        "s" => Ok(json!(o::s(&o_tu(tham(t, 0))?))),
        _ => Err(Loi::KhongChac("không có hàm này")),
    }
}

/// Hằng của script (so với bản Python trong bộ ca: đổi tên cột / danh sách chọn bên Python thì test báo).
fn hang() -> Value {
    json!({
        "SOURCE_SHEETS": cot::SOURCE_SHEETS.iter().map(|(a, b)| json!([a, b])).collect::<Vec<_>>(),
        "SHEET_DIEN": cot::SHEET_DIEN, "SHEET_OCR": cot::SHEET_OCR, "TRACKER_SHEET": cot::TRACKER_SHEET, "OCR_SHEET": cot::OCR_SHEET,
        "CONFLICT_SHEET": cot::CONFLICT_SHEET, "SOURCE_COLUMNS": cot::SOURCE_COLUMNS, "COT_DIEN": cot::COT_DIEN,
        "MANUAL_COLUMNS": cot::MANUAL_COLUMNS, "COT_DA_BO": cot::COT_DA_BO, "CHECK_COLUMN": cot::CHECK_COLUMN, "KIEM_TRA_MAU": cot::KIEM_TRA_MAU,
        "ALL_COLUMNS": cot::ALL_COLUMNS, "COMPARE_SOURCE": cot::COMPARE_SOURCE,
        "DROPDOWNS": cot::DROPDOWNS.iter().map(|(a, b)| json!([a, b])).collect::<Vec<_>>(),
        "DEFAULTS": cot::DEFAULTS.iter().map(|(a, b)| json!([a, b])).collect::<Vec<_>>(),
        "CONFLICT_COLUMNS": cot::CONFLICT_COLUMNS, "GUIDE_SHEET": cot::GUIDE_SHEET, "GUIDE": cot::GUIDE,
        "TEXT_FORMAT_COLS": cot::TEXT_FORMAT_COLS, "SO_COLUMNS": cot::SO_COLUMNS,
        "COT_HO_SO": {"gcn": dd::cot_ho_so(false), "ddk": dd::cot_ho_so(true)},
    })
}

/// `goi` cho một ca dạng `[tên, [tham số…]]` → kết quả, hoặc `{"khong_chac": lý do}`.
pub fn goi_ca(ca: &Value) -> Value {
    let ten = ca.get(0).and_then(Value::as_str).unwrap_or_default();
    let tham = ca.get(1).and_then(Value::as_array).map(Vec::as_slice).unwrap_or_default();
    match goi(ten, tham) {
        Ok(v) => v,
        Err(e) => json!({"khong_chac": e.to_string()}),
    }
}
