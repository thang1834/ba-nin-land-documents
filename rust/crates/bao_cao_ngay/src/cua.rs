//! Cửa JSON: gọi hàm theo tên ca với tham số dạng JSON (cách mã hóa của `ca/chung.py`), trả kết quả cùng dạng bản Python. Dùng cho
//! `cargo test` (bộ ca cố định), ví dụ `goi` (so ngẫu nhiên qua stdin) và cho nơi nối vào khi cần gọi bằng JSON.
//!
//! Mã hóa: dict → {"$d": [[khóa, giá trị]…]}, tuple → {"$t": […]}, datetime → {"$gio": iso}, date → {"$ngay": iso}, float không hữu
//! hạn → {"$thuc": repr}, time / timedelta → {"$khac": [str, bool]}; lỗi ValueError → {"$loi": ["ValueError", câu]}. Workbook là
//! ảnh chụp (`chup`): sheet, ô [dòng, cột, giá trị, số kiểu, (1: ô gộp)], vùng gộp, cao dòng, cột, khóa khung, trang in, kiểu.

use std::borrow::Cow;
use std::collections::{BTreeMap, HashMap, HashSet};

use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use loi::thon::{Nhom, ThonCu};
use loi::{Kq, Loi};
use serde_json::{Map, Value, json};

use crate::bang::{Canh, Cot, DoiKieu, GiaTri, Kieu, Nen, O, Phong, Sheet, So, Sua, TrangIn, Vung, chu_cot, so_cot};
use crate::dien::{TuDem, TuDemThon};
use crate::so_lieu::{self, DongRaSoat, HoSo, Nguon, PhienB1, SoLieuHienTai, SoLieuO, SoLieuThon, ThongKe, ThuaB1};
use crate::{CauKhai, LOAI_DAT, LY_DO_CHUA_KHOP};

fn sai<T>(vi_sao: &'static str) -> Kq<T> {
    Err(Loi::KhongChac(vi_sao))
}

// ---------------------------------------------------------------- giải mã
fn con<'a>(v: &'a Value, loai: &str) -> Option<&'a Value> {
    v.as_object().filter(|o| o.len() == 1).and_then(|o| o.get(loai))
}

/// {"$d": [[k, v]…]} → các cặp
fn cap(v: &Value) -> Kq<Vec<(&Value, &Value)>> {
    let Some(ds) = con(v, "$d").and_then(Value::as_array) else {
        return sai("không phải dict");
    };
    ds.iter()
        .map(|x| match x.as_array().map(Vec::as_slice) {
            Some([k, v]) => Ok((k, v)),
            _ => sai("cặp dict sai"),
        })
        .collect()
}

/// Danh sách hoặc tuple
fn ds(v: &Value) -> Kq<&[Value]> {
    let v = con(v, "$t").or_else(|| con(v, "$s")).unwrap_or(v);
    v.as_array().map(Vec::as_slice).map_or_else(|| sai("không phải danh sách"), Ok)
}

fn chu(v: &Value) -> Kq<String> {
    v.as_str().map(str::to_string).map_or_else(|| sai("không phải chuỗi"), Ok)
}

fn nguyen(v: &Value) -> Kq<i64> {
    v.as_i64().map_or_else(|| sai("không phải số nguyên"), Ok)
}

fn nguyen_rong(v: &Value) -> Kq<Option<i64>> {
    if v.is_null() { Ok(None) } else { nguyen(v).map(Some) }
}

/// `bool(v)` của giá trị JSON đơn
fn dung(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Number(n) => n.as_f64() != Some(0.0),
        Value::String(s) => !s.is_empty(),
        Value::Array(a) => !a.is_empty(),
        Value::Object(_) => cap(v).map_or(true, |c| !c.is_empty()),
    }
}

fn lay<'a>(v: &'a Value, k: &str) -> Kq<&'a Value> {
    v.get(k).map_or_else(|| sai("thiếu tham số"), Ok)
}

/// Khóa `cap_xa` tùy chọn của ca so hai bản (thiếu → '' → chữ thôn như cũ, #1677)
fn cap_xa_ca(v: &Value) -> Kq<String> {
    match v.get("cap_xa") {
        Some(x) => chu(x),
        None => Ok(String::new()),
    }
}

fn lay_d<'a>(v: &'a Value, k: &str) -> Kq<Option<&'a Value>> {
    Ok(cap(v)?.into_iter().find(|(x, _)| x.as_str() == Some(k)).map(|(_, y)| y))
}

fn ngay(v: &Value) -> Kq<Ngay> {
    let s = con(v, "$ngay").and_then(Value::as_str).map_or_else(|| sai("không phải date"), Ok)?;
    let so = |a: usize, b: usize| s.get(a..b).and_then(|x| x.parse::<i64>().ok());
    match (so(0, 4), so(5, 7), so(8, 10)) {
        (Some(y), Some(m), Some(d)) => Ngay::moi(y, m, d).map_or_else(|| sai("ngày sai"), Ok),
        _ => sai("ngày sai"),
    }
}

/// Giá trị ô / giá trị đơn
pub fn gia_tri(v: &Value) -> Kq<GiaTri> {
    Ok(match v {
        Value::Null => GiaTri::Rong,
        Value::Bool(b) => GiaTri::Dung(*b),
        Value::Number(n) => match n.as_i64() {
            Some(i) => GiaTri::Nguyen(i),
            None if n.is_f64() => GiaTri::Thuc(n.as_f64().unwrap_or(0.0)),
            None => return sai("số nguyên quá lớn"),
        },
        Value::String(s) => GiaTri::Chu(s.clone()),
        _ => {
            if let Some(s) = con(v, "$gio").and_then(Value::as_str) {
                GiaTri::Gio(s.to_string())
            } else if let Some(s) = con(v, "$ngay").and_then(Value::as_str) {
                GiaTri::Gio(format!("{s}T00:00:00")) // date: chỉ dùng ở ca _so / _ngay
            } else if let Some(s) = con(v, "$thuc").and_then(Value::as_str) {
                GiaTri::Thuc(s.parse().map_err(|_| Loi::KhongChac("số thực sai"))?)
            } else if let Some([s, b]) = con(v, "$khac").and_then(Value::as_array).map(Vec::as_slice) {
                GiaTri::Khac {
                    chu: chu(s)?,
                    dung: b.as_bool().unwrap_or(false),
                }
            } else {
                return sai("giá trị lạ");
            }
        }
    })
}

/// Giá trị JSON → `loi::gia::V` (bảng quy đổi tờ)
pub fn v_cua(v: &Value) -> Kq<V> {
    Ok(match v {
        Value::Null => V::Rong,
        Value::Bool(b) => V::Dung(*b),
        Value::Number(n) => match n.as_i64() {
            Some(i) => V::So(i),
            None => V::Thuc(n.as_f64().unwrap_or(0.0)),
        },
        Value::String(s) => V::Chu(s.clone()),
        Value::Array(a) => V::Ds(a.iter().map(v_cua).collect::<Kq<_>>()?),
        Value::Object(_) => {
            if let Some(t) = con(v, "$t") {
                V::Bo(ds(t)?.iter().map(v_cua).collect::<Kq<_>>()?)
            } else {
                let mut tu = Vec::new();
                for (k, x) in cap(v)? {
                    tu.push((Cow::Owned(chu(k)?), v_cua(x)?));
                }
                V::Tu(Tu(tu))
            }
        }
    })
}

fn ds_chu(v: &Value) -> Kq<Vec<String>> {
    ds(v)?.iter().map(chu).collect()
}

fn nhom(v: &Value) -> Kq<Nhom> {
    cap(v)?.into_iter().map(|(k, x)| Ok((chu(k)?, ds_chu(x)?))).collect()
}

fn thon_cu(v: &Value) -> Kq<ThonCu> {
    cap(v)?.into_iter().map(|(k, x)| Ok((chu(k)?, nhom(x)?))).collect()
}

fn quy_doi(v: &Value) -> Kq<Option<V>> {
    if v.is_null() { Ok(None) } else { v_cua(v).map(Some) }
}

fn so_d(v: &Value, k: &str) -> Kq<i64> {
    lay_d(v, k)?.map_or(Ok(0), nguyen)
}

/// dict thong_ke (None / {} → None)
fn thong_ke(v: &Value) -> Kq<Option<ThongKe>> {
    if !dung(v) {
        return Ok(None);
    }
    let mut ly = [0; 4];
    if let Some(l) = lay_d(v, "ly_do_chua_khop")? {
        for (x, (ma, _, _)) in ly.iter_mut().zip(LY_DO_CHUA_KHOP) {
            *x = so_d(l, ma)?;
        }
    }
    let to = match lay_d(v, "to_chua_gan")? {
        Some(t) => cap(t)?.into_iter().map(|(a, b)| Ok((chu(a)?, nguyen(b)?))).collect::<Kq<_>>()?,
        None => Vec::new(),
    };
    Ok(Some(ThongKe {
        thua: so_d(v, "thua")?,
        tinh: so_d(v, "tinh")?,
        chung: so_d(v, "chung")?,
        chua_gan: so_d(v, "chua_gan")?,
        ngoai: so_d(v, "ngoai")?,
        to_chua_gan: to,
        khong_thon: so_d(v, "khong_thon")?,
        ly_do_chua_khop: ly,
        don_quy_doi: so_d(v, "don_quy_doi")?,
    }))
}

fn so_lieu_o(v: &Value) -> Kq<SoLieuO> {
    let can = |k: &str| -> Kq<i64> { lay_d(v, k)?.map_or_else(|| sai("thiếu số"), nguyen) };
    let co = |k: &str| -> Kq<Option<i64>> { lay_d(v, k)?.map(nguyen).transpose() };
    Ok(SoLieuO {
        tong: can("tong")?,
        thu_gcn: can("thu_gcn")?,
        hoan_gcn: can("hoan_gcn")?,
        thu_don: can("thu_don")?,
        hoan_don: can("hoan_don")?,
        giao_gcn: co("giao_gcn")?,
        giao_don: co("giao_don")?,
    })
}

fn loai(v: &Value) -> Kq<[SoLieuO; 7]> {
    let mut ra = [SoLieuO::default(); 7];
    for (x, (ma, _)) in ra.iter_mut().zip(LOAI_DAT) {
        *x = so_lieu_o(lay_d(v, ma)?.map_or_else(|| sai("thiếu loại đất"), Ok)?)?;
    }
    Ok(ra)
}

fn so_lieu_thon(v: &Value) -> Kq<SoLieuThon> {
    let x = |k: &str| lay_d(v, k)?.map_or_else(|| sai("thiếu khóa"), Ok);
    Ok(SoLieuThon {
        tdp: chu(x("tdp")?)?,
        thua: nguyen(x("thua")?)?,
        ho_so: nguyen(x("ho_so")?)?,
        loai: loai(x("loai")?)?,
    })
}

fn hai(v: &Value) -> Kq<[Option<i64>; 2]> {
    match ds(v)? {
        [a, b] => Ok([nguyen_rong(a)?, nguyen_rong(b)?]),
        _ => sai("không phải cặp"),
    }
}

fn tu_dem_thon(v: &Value) -> Kq<Option<TuDemThon>> {
    if v.is_null() {
        return Ok(None);
    }
    cap(v)?
        .into_iter()
        .map(|(k, x)| Ok((chu(k)?, hai(x)?)))
        .collect::<Kq<_>>()
        .map(Some)
}

pub fn tu_dem(v: &Value) -> Kq<Option<TuDem>> {
    if v.is_null() {
        return Ok(None);
    }
    let mut ra = Vec::new();
    for (k, x) in cap(v)? {
        ra.push((chu(k)?, tu_dem_thon(x)?.unwrap_or_default()));
    }
    Ok(Some(ra))
}

fn thua_b1(v: &Value) -> Kq<ThuaB1> {
    let x = |k: &str| lay_d(v, k);
    Ok(ThuaB1 {
        nhom: x("nhom")?.map(chu).transpose()?,
        can: x("can")?.is_some_and(dung),
        quy: x("quy")?.is_some_and(dung),
        to3: match x("to3")? {
            Some(t) if dung(t) => chu(t)?,
            _ => String::new(),
        },
    })
}

fn ho_so(v: &Value) -> Kq<HoSo> {
    let x = |k: &str| lay_d(v, k)?.map_or_else(|| sai("thiếu khóa"), Ok);
    let s = |k: &str| -> Kq<String> {
        match lay_d(v, k)? {
            Some(t) if !t.is_null() => chu(t),
            _ => Ok(String::new()),
        }
    };
    Ok(HoSo {
        don: dung(x("don")?),
        ma: s("ma")?,
        to: s("to")?,
        thon: s("thon")?,
        loai: s("loai")?,
        kiem: dung(x("kiem")?),
        ho_so: s("ho_so")?,
    })
}

/// `config.cau_khai_dia_ban` (cùng câu; bản đủ là `cau_hinh::CauHinh`) theo cờ BAN_PHAT_HANH của ca
pub struct CauKhaiCa {
    pub ban_phat_hanh: bool,
}

impl CauKhai for CauKhaiCa {
    fn cau_khai_dia_ban(&self, muc: &str) -> String {
        self.cau_khai_dia_ban_cap(muc, "")
    }
    fn cau_khai_dia_ban_cap(&self, muc: &str, cap_xa: &str) -> String {
        let t = loi::thon::chu_thon(cap_xa);
        let viec = match muc {
            "thon" => format!("khai danh sách {t}"),
            "to" => format!("gán tờ bản đồ cho từng {t}"),
            "thon_cu" => format!("khai thôn cũ cho từng {t}"),
            "ma_xa" => "khai mã xã".to_string(),
            _ => "tạo địa bàn".to_string(),
        };
        if !self.ban_phat_hanh {
            format!("{viec} ở trang Quản trị")
        } else if muc == "dia_ban" {
            "nhờ quản trị viên gửi bản cài có kèm địa bàn".to_string()
        } else {
            format!("nhờ quản trị viên {viec} rồi gửi lại bản cài")
        }
    }
}

/// Nguồn số liệu từ JSON (nguồn giả của ca: to_thon, thon_cu, thua_buoc1, ho_so, thon, nhat_ky_loi, [so_ban_giao], [quy_doi_to])
pub struct NguonJson {
    to_thon: Nhom,
    thon_cu: ThonCu,
    thua: Vec<PhienB1>,
    ho_so: Vec<HoSo>,
    thon: Vec<String>,
    nhat_ky_loi: Option<String>,
    /// None: không có hàm; Some(Err): sổ hỏng
    so_ban_giao: Option<Result<Option<HashSet<String>>, String>>,
    quy_doi_to: Option<V>,
}

impl NguonJson {
    pub fn doc(v: &Value) -> Kq<NguonJson> {
        let mut thua = Vec::new();
        for p in ds(lay(v, "thua_buoc1")?)? {
            let [tdp, t] = ds(p)? else { return sai("phiên Bước 1 sai") };
            thua.push((
                chu(tdp)?,
                cap(t)?.into_iter().map(|(m, b)| Ok((chu(m)?, thua_b1(b)?))).collect::<Kq<_>>()?,
            ));
        }
        let so_ban_giao = match v.get("so_ban_giao") {
            None => None,
            Some(Value::Null) => Some(Ok(None)),
            Some(x) => match x.get("$loi") {
                Some(c) => Some(Err(chu(c)?)),
                None => Some(Ok(Some(ds_chu(x)?.into_iter().collect()))),
            },
        };
        Ok(NguonJson {
            to_thon: nhom(lay(v, "to_thon")?)?,
            thon_cu: thon_cu(lay(v, "thon_cu")?)?,
            thua,
            ho_so: ds(lay(v, "ho_so")?)?.iter().map(ho_so).collect::<Kq<_>>()?,
            thon: ds_chu(lay(v, "thon")?)?,
            nhat_ky_loi: v
                .get("nhat_ky_loi")
                .and_then(Value::as_str)
                .filter(|s| !s.is_empty())
                .map(str::to_string),
            so_ban_giao,
            quy_doi_to: v.get("quy_doi_to").map(quy_doi).transpose()?.flatten(),
        })
    }
}

impl Nguon for NguonJson {
    type NhatKy = ();
    fn to_thon(&self) -> Kq<Nhom> {
        Ok(self.to_thon.clone())
    }
    fn thon_cu(&self) -> Kq<ThonCu> {
        Ok(self.thon_cu.clone())
    }
    fn quy_doi_to(&self) -> Kq<Option<V>> {
        Ok(self.quy_doi_to.clone())
    }
    fn so_ban_giao(&self) -> Kq<Option<HashSet<String>>> {
        match &self.so_ban_giao {
            None => Ok(None),
            Some(Ok(x)) => Ok(x.clone()),
            Some(Err(e)) => Err(Loi::GiaTri(e.clone())),
        }
    }
    fn doc_nhat_ky(&self) -> Kq<()> {
        self.nhat_ky_loi.as_ref().map_or(Ok(()), |e| Err(Loi::GiaTri(e.clone())))
    }
    fn thua_buoc1(&self, _: &()) -> Kq<Vec<PhienB1>> {
        Ok(self.thua.clone())
    }
    fn ho_so_ra_soat(&self) -> Kq<Vec<HoSo>> {
        Ok(self.ho_so.clone())
    }
    fn danh_sach_thon(&self) -> Kq<Vec<String>> {
        Ok(self.thon.clone())
    }
}

// ---------------------------------------------------------------- ảnh chụp workbook
fn c_tuy(v: &Value) -> Kq<Option<String>> {
    if v.is_null() { Ok(None) } else { chu(v).map(Some) }
}

fn b_tuy(v: &Value) -> Option<bool> {
    v.as_bool()
}

fn kieu_cua(v: &Value) -> Kq<Kieu> {
    let a = |x: &Value| -> Kq<Vec<Value>> { x.as_array().cloned().map_or_else(|| sai("kiểu sai"), Ok) };
    let k = a(v)?;
    let [p, n, so, c, vi, bv] = k.as_slice() else {
        return sai("kiểu sai");
    };
    let (p, n, c, vi, bv) = (a(p)?, a(n)?, a(c)?, a(vi)?, a(bv)?);
    let ([pt, pc, pd, pm], [nl, nm], [cn, cd, cx], [v1, v2, v3, v4], [b1, b2]) =
        (p.as_slice(), n.as_slice(), c.as_slice(), vi.as_slice(), bv.as_slice())
    else {
        return sai("kiểu sai");
    };
    Ok(Kieu {
        phong: Phong {
            ten: c_tuy(pt)?,
            co: pc.as_f64(),
            dam: b_tuy(pd),
            mau: c_tuy(pm)?,
        },
        nen: Nen {
            loai: c_tuy(nl)?,
            mau: c_tuy(nm)?,
        },
        dinh_dang: chu(so)?,
        canh: Canh {
            ngang: c_tuy(cn)?,
            doc: c_tuy(cd)?,
            xuong_dong: b_tuy(cx),
        },
        vien: [c_tuy(v1)?, c_tuy(v2)?, c_tuy(v3)?, c_tuy(v4)?],
        bao_ve: [b_tuy(b1), b_tuy(b2)],
    })
}

fn so_u32(v: &Value) -> Kq<u32> {
    v.as_u64()
        .and_then(|x| u32::try_from(x).ok())
        .map_or_else(|| sai("số dòng / cột sai"), Ok)
}

/// Ảnh chụp → `So`
pub fn doc_so(v: &Value) -> Kq<So> {
    let kieu: Vec<Kieu> = lay(v, "kieu")?
        .as_array()
        .map_or(Ok(Vec::new()), |a| a.iter().map(kieu_cua).collect())?;
    let mut sheet = Vec::new();
    for s in ds(lay(v, "sheet")?)? {
        let mut sh = Sheet::moi(&chu(lay(s, "ten")?)?);
        for o in ds(lay(s, "o")?)? {
            let x = ds(o)?;
            let (Some(r), Some(c), Some(g), Some(k)) = (x.first(), x.get(1), x.get(2), x.get(3)) else {
                return sai("ô sai");
            };
            let kieu = match k.as_u64() {
                Some(i) => Some(
                    usize::try_from(i)
                        .ok()
                        .and_then(|i| kieu.get(i))
                        .cloned()
                        .map_or_else(|| sai("số kiểu sai"), Ok)?,
                ),
                None => None,
            };
            sh.o.insert(
                (so_u32(r)?, so_u32(c)?),
                O {
                    gia_tri: gia_tri(g)?,
                    kieu,
                    gop: x.len() > 4,
                },
            );
        }
        for g in ds(lay(s, "gop")?)? {
            sh.gop.push(Vung::doc(&chu(g)?).map_or_else(|| sai("vùng gộp sai"), Ok)?);
        }
        for x in ds(lay(s, "cao")?)? {
            if let [r, h] = ds(x)? {
                sh.cao.insert(so_u32(r)?, h.as_f64().unwrap_or(0.0));
            }
        }
        for x in ds(lay(s, "cot")?)? {
            if let [c, w, an] = ds(x)? {
                let c = so_cot(&chu(c)?).map_or_else(|| sai("cột sai"), Ok)?;
                sh.cot.insert(
                    c,
                    Cot {
                        rong: w.as_f64(),
                        an: an.as_bool(),
                    },
                );
            }
        }
        sh.khung = c_tuy(lay(s, "khung")?)?;
        if let [h, vua, rong, cao] = ds(lay(s, "in")?)? {
            sh.trang_in = TrangIn {
                huong: c_tuy(h)?,
                vua_trang: vua.as_bool(),
                rong: rong.as_i64(),
                cao: cao.as_i64(),
            };
        }
        sheet.push(sh);
    }
    let mac_dinh = kieu_cua(lay(v, "mac_dinh")?)?;
    Ok(So::moi(sheet, nguyen(lay(v, "mo")?)?, lay(v, "tinh_lai")?.as_bool(), mac_dinh))
}

fn so_json(f: f64) -> Value {
    serde_json::Number::from_f64(f).map_or_else(|| json!({"$thuc": loi::py::repr(f)}), Value::Number)
}

fn tuy_f(f: Option<f64>) -> Value {
    f.map_or(Value::Null, so_json)
}

fn kieu_json(k: &Kieu) -> Value {
    json!([
        [k.phong.ten, k.phong.co.map(so_json), k.phong.dam, k.phong.mau],
        [k.nen.loai, k.nen.mau],
        k.dinh_dang,
        [k.canh.ngang, k.canh.doc, k.canh.xuong_dong],
        k.vien,
        k.bao_ve
    ])
}

/// `GiaTri` → JSON như `ma_hoa` của chung.py
pub fn gt_json(v: &GiaTri) -> Value {
    match v {
        GiaTri::Rong => Value::Null,
        GiaTri::Chu(s) => json!(s),
        GiaTri::Nguyen(n) => json!(n),
        GiaTri::Thuc(f) => so_json(*f),
        GiaTri::Dung(b) => json!(b),
        GiaTri::Gio(s) => json!({"$gio": s}),
        GiaTri::Khac { chu, dung } => json!({"$khac": [chu, dung]}),
    }
}

/// `So` → ảnh chụp (như `chup` của chung.py)
pub fn chup(so: &So) -> Value {
    let md = &so.mac_dinh;
    let mut kieu: Vec<Value> = Vec::new();
    let mut so_kieu: HashMap<String, usize> = HashMap::new();
    let mut sheet = Vec::new();
    for sh in &so.sheet {
        let mut o = Vec::new();
        for ((r, c), x) in &sh.o {
            let v = if x.gop { &GiaTri::Rong } else { &x.gia_tri };
            let k = x.kieu.as_ref().filter(|k| *k != md);
            if v.la_rong() && k.is_none() && !x.gop {
                continue;
            }
            let i = k.map(|k| {
                let kj = kieu_json(k);
                let khoa = kj.to_string();
                *so_kieu.entry(khoa).or_insert_with(|| {
                    kieu.push(kj);
                    kieu.len() - 1
                })
            });
            let mut dong = vec![json!(r), json!(c), gt_json(v), json!(i)];
            if x.gop {
                dong.push(json!(1));
            }
            o.push(Value::Array(dong));
        }
        let mut gop = sh.gop.clone();
        gop.sort();
        let cot: Vec<Value> = sh.cot.iter().map(|(c, x)| json!([chu_cot(*c), tuy_f(x.rong), x.an])).collect();
        sheet.push(json!({
            "ten": sh.ten,
            "o": o,
            "gop": gop.iter().map(ToString::to_string).collect::<Vec<_>>(),
            "cao": sh.cao.iter().map(|(r, h)| json!([r, so_json(*h)])).collect::<Vec<_>>(),
            "cot": cot,
            "khung": sh.khung,
            "in": [sh.trang_in.huong, sh.trang_in.vua_trang, sh.trang_in.rong, sh.trang_in.cao],
        }));
    }
    json!({"sheet": sheet, "kieu": kieu, "mac_dinh": kieu_json(md), "mo": so.mo, "tinh_lai": so.tinh_lai})
}

/// Một lệnh sửa → JSON (cho nơi nối vào crate xlsx đọc bằng JSON)
pub fn sua_json(s: &Sua) -> Value {
    let o = |sheet: &str, dong: u32, cot: u32| json!({"sheet": sheet, "o": crate::bang::toa_do(dong, cot)});
    let mut ra = match s {
        Sua::ThemSheet { ten } => json!({"lenh": "them_sheet", "ten": ten}),
        Sua::XoaSheet { ten } => json!({"lenh": "xoa_sheet", "ten": ten}),
        Sua::DoiTenSheet { cu, moi } => json!({"lenh": "doi_ten_sheet", "cu": cu, "moi": moi}),
        Sua::Dat { sheet, dong, cot, gia_tri } => {
            let mut x = o(sheet, *dong, *cot);
            x["lenh"] = json!("dat");
            x["gia_tri"] = gt_json(gia_tri);
            x
        }
        Sua::DatChu { sheet, dong, cot, gia_tri } => {
            let mut x = o(sheet, *dong, *cot);
            x["lenh"] = json!("dat_chu");
            x["gia_tri"] = gt_json(gia_tri);
            x
        }
        Sua::Kieu { sheet, dong, cot, doi } => {
            let DoiKieu {
                phong,
                nen,
                dinh_dang,
                canh,
                vien,
            } = doi.as_ref();
            let mut x = o(sheet, *dong, *cot);
            x["lenh"] = json!("kieu");
            if let Some(p) = phong {
                x["phong"] = json!([p.ten, p.co, p.dam, p.mau]);
            }
            if let Some(n) = nen {
                x["nen"] = json!([n.loai, n.mau]);
            }
            if let Some(d) = dinh_dang {
                x["dinh_dang"] = json!(d);
            }
            if let Some(c) = canh {
                x["canh"] = json!([c.ngang, c.doc, c.xuong_dong]);
            }
            if let Some(v) = vien {
                x["vien"] = json!(v);
            }
            x
        }
        Sua::Gop { sheet, vung } => json!({"lenh": "gop", "sheet": sheet, "vung": vung.to_string()}),
        Sua::CaoDong { sheet, dong, cao } => json!({"lenh": "cao_dong", "sheet": sheet, "dong": dong, "cao": cao}),
        Sua::RongCot { sheet, cot, rong } => json!({"lenh": "rong_cot", "sheet": sheet, "cot": chu_cot(*cot), "rong": rong}),
        Sua::AnCot { sheet, cot } => json!({"lenh": "an_cot", "sheet": sheet, "cot": chu_cot(*cot)}),
        Sua::KhoaKhung { sheet, o } => json!({"lenh": "khoa_khung", "sheet": sheet, "o": o}),
        Sua::TrangIn { sheet } => json!({"lenh": "trang_in", "sheet": sheet}),
        Sua::SheetMo { vi_tri } => json!({"lenh": "sheet_mo", "vi_tri": vi_tri}),
        Sua::TinhLaiKhiMo => json!({"lenh": "tinh_lai_khi_mo"}),
    };
    if let Value::Object(m) = &mut ra {
        let sap: BTreeMap<String, Value> = std::mem::take(m).into_iter().collect();
        *m = sap.into_iter().collect::<Map<_, _>>();
    }
    ra
}

// ---------------------------------------------------------------- mã hóa kết quả
fn d(cap: Vec<(Value, Value)>) -> Value {
    json!({"$d": cap.into_iter().map(|(k, v)| json!([k, v])).collect::<Vec<_>>()})
}

fn t(ds: Vec<Value>) -> Value {
    json!({"$t": ds})
}

fn ngay_json(n: Ngay) -> Value {
    json!({"$ngay": n.iso()})
}

fn so_lieu_o_json(o: &SoLieuO) -> Value {
    let mut c: Vec<(Value, Value)> = crate::COT_MAY.iter().map(|(k, _)| (json!(k), json!(o.may(k)))).collect();
    if let Some(g) = o.giao_gcn {
        c.push((json!("giao_gcn"), json!(g)));
    }
    if let Some(g) = o.giao_don {
        c.push((json!("giao_don"), json!(g)));
    }
    d(c)
}

fn so_lieu_thon_json(s: &SoLieuThon, doi: Option<usize>) -> Value {
    let loai = LOAI_DAT
        .iter()
        .zip(&s.loai)
        .map(|((ma, _), o)| (json!(ma), so_lieu_o_json(o)))
        .collect();
    let mut c = vec![
        (json!("tdp"), json!(s.tdp)),
        (json!("thua"), json!(s.thua)),
        (json!("ho_so"), json!(s.ho_so)),
        (json!("loai"), d(loai)),
    ];
    if let Some(x) = doi {
        c.push((json!("doi"), json!(x)));
    }
    d(c)
}

pub fn thong_ke_json(tk: &ThongKe) -> Value {
    let to = tk.to_chua_gan.iter().map(|(a, b)| (json!(a), json!(b))).collect();
    let ly = LY_DO_CHUA_KHOP
        .iter()
        .zip(tk.ly_do_chua_khop)
        .map(|((ma, _, _), n)| (json!(ma), json!(n)))
        .collect();
    d(vec![
        (json!("thua"), json!(tk.thua)),
        (json!("tinh"), json!(tk.tinh)),
        (json!("chung"), json!(tk.chung)),
        (json!("chua_gan"), json!(tk.chua_gan)),
        (json!("ngoai"), json!(tk.ngoai)),
        (json!("to_chua_gan"), d(to)),
        (json!("khong_thon"), json!(tk.khong_thon)),
        (json!("ly_do_chua_khop"), d(ly)),
        (json!("don_quy_doi"), json!(tk.don_quy_doi)),
    ])
}

fn tu_dem_thon_json(td: &TuDemThon) -> Value {
    d(td.iter().map(|(ma, x)| (json!(ma), json!(x))).collect())
}

fn ds_so_lieu(ds: &[(String, SoLieuThon)]) -> Value {
    d(ds.iter().map(|(k, s)| (json!(k), so_lieu_thon_json(s, None))).collect())
}

fn nhom_json(n: &[Vec<Vec<GiaTri>>]) -> Value {
    json!(
        n.iter()
            .map(|g| g.iter().map(|r| r.iter().map(gt_json).collect::<Vec<_>>()).collect::<Vec<_>>())
            .collect::<Vec<_>>()
    )
}

fn ho_so_json(h: &HoSo) -> Value {
    d(vec![
        (json!("don"), json!(h.don)),
        (json!("ma"), json!(h.ma)),
        (json!("to"), json!(h.to)),
        (json!("thon"), json!(h.thon)),
        (json!("loai"), json!(h.loai)),
        (json!("kiem"), json!(h.kiem)),
        (json!("ho_so"), json!(h.ho_so)),
    ])
}

fn loi_json(e: Loi) -> Kq<Value> {
    match e {
        Loi::GiaTri(c) => Ok(json!({"$loi": ["ValueError", c]})),
        Loi::KhongChac(_) => Err(e),
    }
}

/// Kết quả một lời gọi: JSON kết quả (như bản Python), sổ trước / sau (hàm trên workbook)
pub struct KetQua {
    pub ra: Value,
    pub so_vao: Option<So>,
    pub so_ra: Option<So>,
}

fn dong_ra_soat(v: &Value) -> Kq<DongRaSoat> {
    let [p, th, r] = ds(v)? else { return sai("dòng rà soát sai") };
    let o = cap(r)?.into_iter().map(|(k, x)| Ok((chu(k)?, gia_tri(x)?))).collect::<Kq<_>>()?;
    Ok((chu(p)?, chu(th)?, o))
}

/// Gọi hàm `ham` với tham số `vao` (dạng JSON của ca). `Err(Loi::KhongChac)`: bản Rust nhường bản Python.
pub fn goi(ham: &str, vao: &Value) -> Kq<Value> {
    chay(ham, vao).map(|k| k.ra)
}

/// Như `goi`, kèm sổ trước / sau (kiểm danh sách sửa)
pub fn chay(ham: &str, vao: &Value) -> Kq<KetQua> {
    let cau = CauKhaiCa {
        ban_phat_hanh: vao.get("ban_phat_hanh").is_some_and(dung),
    };
    let a = |k: &str| lay(vao, k);
    let thuan = |ra: Kq<Value>| -> Kq<KetQua> {
        Ok(KetQua {
            ra: ra.or_else(loi_json)?,
            so_vao: None,
            so_ra: None,
        })
    };
    match ham {
        "khoa_tdp" => thuan(crate::khoa_tdp(&chu(a("ten")?)?).map(|x| json!(x))),
        "ten_sheet" => thuan(Ok(json!(crate::ten_sheet(&chu(a("ten")?)?)))),
        "khop_sheet_tdp" => thuan(
            crate::khop_sheet_tdp(&ds_chu(a("ten_sheet")?)?)
                .map(|(k, cb)| t(vec![d(k.into_iter().map(|(x, y)| (json!(x), json!(y))).collect()), json!(cb)])),
        ),
        "chu_thon" => thuan(Ok(json!(crate::chu_thon(&chu(a("cap_xa")?)?)))),
        "so_viet" => thuan(Ok(json!(crate::so_viet(nguyen(a("n")?)?)))),
        "cau_phan_khai" => thuan(Ok(json!(crate::cau_phan_khai(
            &thong_ke(a("tk")?)?.unwrap_or_default(),
            &cap_xa_ca(vao)?
        )))),
        "to_cua" => thuan(Ok(json!(so_lieu::to_cua(&chu(a("ma")?)?)))),
        "loai_cua" => thuan(Ok(json!(so_lieu::loai_cua(&thua_b1(a("b")?)?)))),
        "khoang_quy_doi" => thuan(so_lieu::khoang_quy_doi(quy_doi(a("bang")?)?.as_ref()).map(|k| {
            json!(
                k.into_iter()
                    .map(|(x, y, z)| t(vec![json!(x), json!(y), json!(z)]))
                    .collect::<Vec<_>>()
            )
        })),
        "to_don_quy_doi" => {
            let mut b1 = HashMap::new();
            for (m, x) in cap(a("b1")?)? {
                let [cac, l] = ds(x)? else { return sai("b1 sai") };
                b1.insert(chu(m)?, (ds_chu(cac)?, crate::vi_tri_loai(&chu(l)?).unwrap_or(0)));
            }
            let mut khoang = Vec::new();
            for x in ds(a("khoang")?)? {
                let [p, q, r] = ds(x)? else { return sai("khoảng sai") };
                khoang.push((nguyen(p)?, nguyen(q)?, nguyen(r)?));
            }
            thuan(
                so_lieu::to_don_quy_doi(
                    &chu(a("ma")?)?,
                    &khoang,
                    |m: &str| b1.get(m).map(|x: &(Vec<String>, usize)| x.0.as_slice()),
                    &chu(a("k")?)?,
                )
                .map(|x| json!(x)),
            )
        }
        "gop_ho_so" => {
            let dong = ds(a("cac_dong")?)?.iter().map(dong_ra_soat).collect::<Kq<Vec<_>>>()?;
            thuan(so_lieu::gop_ho_so(&dong).map(|h| json!(h.iter().map(ho_so_json).collect::<Vec<_>>())))
        }
        "nhom_thon_cu" => thuan(
            crate::nhom_thon_cu(
                &ds_chu(a("thon")?)?,
                &nhom(a("to_thon")?)?,
                &thon_cu(a("thon_cu")?)?,
                quy_doi(a("quy_doi")?)?.as_ref(),
            )
            .map(|x| json!(x)),
        ),
        "nhom_quy_doi" => thuan(crate::nhom_quy_doi(quy_doi(a("quy_doi")?)?.as_ref()).map(|x| nhom_json(&x))),
        "nhom_luu_y" => {
            let tk = thong_ke(a("tk")?)?.unwrap_or_default();
            thuan(crate::nhom_luu_y(&tk, &ds_chu(a("bo_qua")?)?, &cau, &cap_xa_ca(vao)?).map(|x| nhom_json(&x)))
        }
        "so" => thuan(crate::so(&gia_tri(a("v")?)?).map(|x| json!(x))),
        "so_tay" => thuan(crate::so_tay(&gia_tri(a("v")?)?).map(|x| json!(x))),
        "ngay" => thuan(Ok(crate::ngay(&gia_tri(a("v")?)?).map_or(Value::Null, ngay_json))),
        "so_lieu_thon" => {
            let ng = NguonJson::doc(a("nguon")?)?;
            thuan(
                so_lieu::so_lieu_thon(&ng, &ds_chu(a("thon")?)?, &cau)
                    .map(|(out, cb, tk)| t(vec![ds_so_lieu(&out), json!(cb), thong_ke_json(&tk)])),
            )
        }
        "so_lieu_hien_tai" => {
            let ng = NguonJson::doc(a("nguon")?)?;
            thuan(
                so_lieu::so_lieu_hien_tai(&ng, &ds_chu(a("cac_sheet")?)?, &cau).map(|x: SoLieuHienTai| {
                    d(vec![
                        (json!("tdp"), ds_so_lieu(&x.tdp)),
                        (json!("bo_qua"), json!(x.bo_qua)),
                        (json!("canh_bao"), json!(x.canh_bao)),
                        (json!("phan_khai"), thong_ke_json(&x.phan_khai)),
                    ])
                }),
            )
        }
        "tao_mau" => match crate::tao_mau(
            &chu(a("ten_dia_ban")?)?,
            &ds_chu(a("thon")?)?,
            &chu(a("cap_xa")?)?,
            &chu(a("ky")?)?,
            &cau,
        ) {
            Ok(so) => Ok(KetQua {
                ra: ket_qua_so(&so, Value::Null),
                so_vao: Some(So::openpyxl()),
                so_ra: Some(so),
            }),
            Err(e) => thuan(Err(e)),
        },
        "doc_noi_dung" => thuan(crate::doc_noi_dung(&doc_so(a("so")?)?).map(|x| json!({"kq": noi_dung_json(&x)}))),
        "kiem_tinh_lai" => thuan(crate::kiem_tinh_lai(&doc_so(a("so")?)?, &ds_chu(a("tdp")?)?).map(|x| {
            let tong = x
                .tong
                .iter()
                .map(|(k, g)| {
                    let ten = ["tong", "thu_gcn", "hoan_gcn", "thu_don", "hoan_don", "con"];
                    (json!(k), d(ten.iter().zip(g).map(|(a, b)| (json!(a), gt_json(b))).collect()))
                })
                .collect();
            json!({"kq": d(vec![(json!("engine"), json!("libreoffice")), (json!("loi"), json!(x.loi)), (json!("tong"), d(tong))])})
        })),
        _ => chay_so(ham, vao, &cau),
    }
}

fn ket_qua_so(so: &So, kq: Value) -> Value {
    json!({"so": chup(so), "kq": kq, "sua": so.cac_sua().iter().map(sua_json).collect::<Vec<_>>()})
}

pub fn kq_dien_json(kq: &crate::KqDien) -> Value {
    d(vec![
        (json!("ngay"), json!(kq.ngay.iso())),
        (
            json!("tdp"),
            d(kq.tdp
                .iter()
                .map(|(k, s, doi)| (json!(k), so_lieu_thon_json(s, Some(*doi))))
                .collect()),
        ),
        (
            json!("tu_dem"),
            d(kq.tu_dem.iter().map(|(k, x)| (json!(k), tu_dem_thon_json(x))).collect()),
        ),
        (json!("canh_bao"), json!(kq.canh_bao)),
    ])
}

fn noi_dung_json(x: &crate::NoiDung) -> Value {
    let thon = x
        .thon
        .iter()
        .map(|th| {
            let dong = th
                .dong
                .iter()
                .map(|r| {
                    let mut c = vec![(json!("ma"), json!(r.ma)), (json!("nhan"), json!(r.nhan))];
                    c.extend(crate::COT_MAY.iter().zip(r.may).map(|((k, _), v)| (json!(k), json!(v))));
                    c.extend(crate::COT_TAY.iter().zip(r.tay).map(|((k, _), v)| (json!(k), json!(v))));
                    c.push((json!("ngay"), r.ngay.map_or(Value::Null, ngay_json)));
                    c.push((json!("giao_tu"), json!(r.giao_tu)));
                    d(c)
                })
                .collect::<Vec<_>>();
            d(vec![
                (json!("thon"), json!(th.thon)),
                (json!("phan_khai"), t(th.phan_khai.iter().map(|v| json!(v)).collect())),
                (json!("dong"), json!(dong)),
            ])
        })
        .collect::<Vec<_>>();
    let phu = x
        .bang_phu
        .iter()
        .map(|p| {
            d(vec![
                (json!("ten"), json!(p.ten)),
                (json!("tieu_de"), json!(p.tieu_de)),
                (json!("chu_thich"), json!(p.chu_thich)),
                (json!("cot"), json!(p.cot)),
                (json!("dong"), json!(p.dong)),
            ])
        })
        .collect::<Vec<_>>();
    d(vec![
        (json!("ky"), json!(x.ky)),
        (json!("ghi_chu"), json!(x.ghi_chu)),
        (json!("thon"), json!(thon)),
        (json!("tong_phan_khai"), json!(x.tong_phan_khai)),
        (json!("bang_phu"), json!(phu)),
    ])
}

fn so_lieu_ds(v: &Value) -> Kq<Vec<(String, SoLieuThon)>> {
    cap(v)?.into_iter().map(|(k, x)| Ok((chu(k)?, so_lieu_thon(x)?))).collect()
}

fn thon_ds(v: &Value) -> Kq<Vec<String>> {
    ds_chu(v)
}

/// Hàm trên workbook: sổ ở vao["so"]
fn chay_so(ham: &str, vao: &Value, cau: &CauKhaiCa) -> Kq<KetQua> {
    let a = |k: &str| lay(vao, k);
    let so_vao = doc_so(a("so")?)?;
    let mut so = so_vao.clone();
    let kq: Kq<Value> = (|| -> Kq<Value> {
        Ok(match ham {
            "dien_sheet_thon" => {
                let (doi, td) = crate::dien_sheet_thon(
                    &mut so,
                    &chu(a("sheet")?)?,
                    ngay(a("ngay")?)?,
                    &loai(a("so_lieu")?)?,
                    tu_dem_thon(a("tu_dem_cu")?)?.as_ref(),
                )?;
                t(vec![json!(doi), tu_dem_thon_json(&td)])
            }
            "cap_nhat_khung" => {
                crate::cap_nhat_khung(&mut so, thong_ke(a("thong_ke")?)?.as_ref(), &cap_xa_ca(vao)?)?;
                Value::Null
            }
            "dien_ky_tu_dong" => {
                crate::dien_ky_tu_dong(&mut so, ngay(a("ngay")?)?)?;
                Value::Null
            }
            "dien_bao_cao" => {
                let kq = crate::dien_bao_cao(
                    &mut so,
                    ngay(a("ngay")?)?,
                    &so_lieu_ds(a("so_lieu")?)?,
                    tu_dem(a("tu_dem_cu")?)?.as_ref(),
                    thong_ke(a("thong_ke")?)?.as_ref(),
                    &cap_xa_ca(vao)?,
                )?;
                kq_dien_json(&kq)
            }
            "dung_sheet_dia_ban" => {
                crate::dung_sheet_dia_ban(
                    &mut so,
                    &thon_ds(a("thon")?)?,
                    &nhom(a("to_thon")?)?,
                    &thon_cu(a("thon_cu")?)?,
                    quy_doi(a("quy_doi")?)?.as_ref(),
                )?;
                Value::Null
            }
            "dung_sheet_luu_y" => {
                let tk = thong_ke(a("thong_ke")?)?.unwrap_or_default();
                crate::dung_sheet_luu_y(&mut so, ngay(a("ngay")?)?, &tk, &ds_chu(a("bo_qua")?)?, cau, &cap_xa_ca(vao)?)?;
                Value::Null
            }
            "ghi_nhap_tay" => {
                let pk = ds(a("phan_khai")?)?.iter().map(nguyen_rong).collect::<Kq<Vec<_>>>()?;
                let mut bg = Vec::new();
                for (k, x) in cap(a("ban_giao")?)? {
                    bg.push((chu(k)?, ds(x)?.iter().map(nguyen_rong).collect::<Kq<Vec<_>>>()?));
                }
                crate::ghi_nhap_tay(&mut so, &chu(a("thon")?)?, &pk, &bg, ngay(a("ngay")?)?)?;
                Value::Null
            }
            "ghi_ky" => {
                let ky = a("ky")?;
                crate::ghi_ky(
                    &mut so,
                    if ky.is_null() {
                        None
                    } else {
                        Some(ky.as_str().map_or_else(|| sai("kỳ không phải chuỗi"), Ok)?)
                    },
                )?;
                Value::Null
            }
            "dong_tong_hop" => {
                let st = so.sh(&crate::sheet_tong(&so)?)?;
                d(crate::dong_tong_hop(st)?.into_iter().map(|(k, r)| (json!(k), json!(r))).collect())
            }
            "luot" => {
                let tk = thong_ke(a("thong_ke")?)?;
                let kq = crate::dien_bao_cao(
                    &mut so,
                    ngay(a("ngay")?)?,
                    &so_lieu_ds(a("so_lieu")?)?,
                    tu_dem(a("tu_dem_cu")?)?.as_ref(),
                    tk.as_ref(),
                    &cap_xa_ca(vao)?,
                )?;
                crate::dung_sheet_dia_ban(
                    &mut so,
                    &thon_ds(a("thon")?)?,
                    &nhom(a("to_thon")?)?,
                    &thon_cu(a("thon_cu")?)?,
                    quy_doi(a("quy_doi")?)?.as_ref(),
                )?;
                crate::dung_sheet_luu_y(
                    &mut so,
                    ngay(a("ngay")?)?,
                    &tk.unwrap_or_default(),
                    &ds_chu(a("bo_qua")?)?,
                    cau,
                    &cap_xa_ca(vao)?,
                )?;
                kq_dien_json(&kq)
            }
            _ => return sai("không có hàm này"),
        })
    })();
    match kq {
        Ok(kq) => Ok(KetQua {
            ra: ket_qua_so(&so, kq),
            so_vao: Some(so_vao),
            so_ra: Some(so),
        }),
        Err(e) => Ok(KetQua {
            ra: loi_json(e)?,
            so_vao: None,
            so_ra: None,
        }),
    }
}
