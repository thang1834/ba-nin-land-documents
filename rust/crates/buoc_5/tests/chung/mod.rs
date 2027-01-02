//! Phần chung của `tests/ca.rs` và `examples/so.rs`: mã hóa giá trị như `ca/sinh_ca.py` (cùng dấu với `crates/loi/ca/ca.py`), gọi hàm
//! theo tên ca, `Nguon` giả cho `main()`.

#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic, dead_code)]

use std::cell::RefCell;
use std::collections::HashSet;
use std::path::{Path, PathBuf};
use std::rc::Rc;

use buoc_5::chay::{self, Extra, KiemMau, MaXa, Nguon, PhienDoc, ThuMuc};
use buoc_5::ghep::{self, DiaBan, Ghep, Lech};
use buoc_5::ho_so::{self, KeHoachChep, TepHoSo};
use buoc_5::loc::{self, PhamVi};
use buoc_5::nhat_ky::NhatKy;
use buoc_5::so::{self, DanhDauVao, KqSo, LoiSo};
use buoc_5::tham_so::{self, Kieu, ThamSo};
use buoc_5::{Loi, gia_tri};
use cau_hinh::da_lam::{DaLam, Dong, khoa_ma};
use cau_hinh::json::{J, Tu as JTu};
use cau_hinh::tep::TuDien;
use chrono::NaiveDateTime;
use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use loi::quy_doi::{Bang, Muc};
use serde_json::{Value, json};

// ---------------------------------------------------------------- mã hóa
pub fn gia(v: &Value) -> V {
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
                "$ngay" => V::Ngay(gia_tri::tu_iso(x.as_str().unwrap()).unwrap()),
                "$d" => V::Tu(tu(v)),
                "$f" => V::Thuc(x.as_str().unwrap().parse().unwrap()),
                _ => panic!("chưa đọc {loai}"),
            }
        }
    }
}

pub fn tu(v: &Value) -> Tu {
    Tu(cap(v).into_iter().map(|(k, x)| (k.into(), gia(x))).collect())
}

fn cap(v: &Value) -> Vec<(String, &Value)> {
    v["$d"]
        .as_array()
        .unwrap()
        .iter()
        .map(|x| (x[0].as_str().unwrap().to_string(), &x[1]))
        .collect()
}

fn lay<'a>(v: &'a Value, k: &str) -> &'a Value {
    cap(v).into_iter().find(|(x, _)| x == k).map_or(&Value::Null, |(_, x)| x)
}

fn cac_tu(v: &Value) -> Vec<Tu> {
    v.as_array().unwrap().iter().map(tu).collect()
}

fn cac_gia(v: &Value) -> Vec<V> {
    v.as_array().unwrap().iter().map(gia).collect()
}

fn chuoi(v: &Value) -> String {
    v.as_str().unwrap().to_string()
}

fn cac_chuoi(v: &Value) -> Vec<String> {
    v.as_array().unwrap().iter().map(chuoi).collect()
}

fn thuc(x: f64) -> Value {
    if x.is_finite() { json!(x) } else { json!({"$f": loi::py::repr(x)}) }
}

pub fn ra(v: &V) -> Value {
    match v {
        V::Rong => Value::Null,
        V::Dung(b) => json!(b),
        V::So(n) => json!(n),
        V::Thuc(x) => thuc(*x),
        V::Chu(s) => json!(s),
        V::Ngay(n) => json!({"$ngay": n.iso()}),
        V::Ds(d) => Value::Array(d.iter().map(ra).collect()),
        V::Bo(d) => json!({"$t": d.iter().map(ra).collect::<Vec<_>>()}),
        V::Tu(t) => ra_tu(t),
        V::Chung(x) => ra(x),
    }
}

pub fn ra_tu(t: &Tu) -> Value {
    json!({"$d": t.0.iter().map(|(k, v)| json!([k.as_ref(), ra(v)])).collect::<Vec<_>>()})
}

/// Như `json.loads(json.dumps(v, default=str))`: ngày thành chuỗi, bộ thành danh sách
pub fn ra_json(v: &V) -> Value {
    match v {
        V::Ngay(n) => json!(n.iso()),
        V::Ds(d) | V::Bo(d) => Value::Array(d.iter().map(ra_json).collect()),
        V::Tu(t) => ra_tu_json(t),
        V::Chung(x) => ra_json(x),
        v => ra(v),
    }
}

pub fn ra_tu_json(t: &Tu) -> Value {
    json!({"$d": t.0.iter().map(|(k, v)| json!([k.as_ref(), ra_json(v)])).collect::<Vec<_>>()})
}

fn ra_ds(ds: &[Tu]) -> Value {
    Value::Array(ds.iter().map(ra_tu).collect())
}

fn ra_j(v: &J) -> Value {
    match v {
        J::Rong => Value::Null,
        J::Dung(b) => json!(b),
        J::Nguyen(n) => json!(n),
        J::Lon(s) => json!(s),
        J::Thuc(x) => thuc(*x),
        J::Chu(s) => json!(s),
        J::Ds(d) => Value::Array(d.iter().map(ra_j).collect()),
        J::Tu(t) => ra_jtu(t),
    }
}

fn ra_jtu(t: &JTu) -> Value {
    json!({"$d": t.0.iter().map(|(k, v)| json!([k, ra_j(v)])).collect::<Vec<_>>()})
}

fn j(v: &Value) -> J {
    match v {
        Value::Null => J::Rong,
        Value::Bool(b) => J::Dung(*b),
        Value::Number(n) => n.as_i64().map_or_else(|| J::Thuc(n.as_f64().unwrap()), J::Nguyen),
        Value::String(s) => J::Chu(s.clone()),
        Value::Array(ds) => J::Ds(ds.iter().map(j).collect()),
        Value::Object(_) => J::Tu(jtu(v)),
    }
}

fn jtu(v: &Value) -> JTu {
    JTu(cap(v).into_iter().map(|(k, x)| (k, j(x))).collect())
}

fn duong(p: &Path) -> Value {
    json!(gia_tri::duong(p))
}

fn loi_ra(e: Loi) -> Value {
    match e {
        Loi::KhongChac(v) => json!({"$khong_chac": v}),
        e => json!({"$loi": [e.ten(), e.to_string()]}),
    }
}

// ---------------------------------------------------------------- cấu hình giả
pub struct Cfg {
    ma_xa: Value,
    bang: Option<Bang>,
}

fn cfg(v: &Value) -> Cfg {
    Cfg {
        ma_xa: lay(v, "ma_xa").clone(),
        bang: bang(lay(v, "bang")),
    }
}

fn muc(v: &Value, k: &str) -> Vec<Muc> {
    let ds = lay(v, k);
    if ds.is_null() {
        return Vec::new();
    }
    ds.as_array()
        .unwrap()
        .iter()
        .map(|m| Muc {
            ten: lay(m, "ten").as_str().unwrap_or_default().to_string(),
            to_tu: lay(m, "to_tu").as_i64().unwrap(),
            to_den: lay(m, "to_den").as_i64().unwrap(),
            cong: lay(m, "cong").as_i64().unwrap_or(0),
        })
        .collect()
}

fn bang(v: &Value) -> Option<Bang> {
    if v.is_null() || cap(v).is_empty() {
        return None;
    }
    let thon = lay(v, "thon_xa_cu");
    Some(Bang {
        mac_dinh: muc(v, "mac_dinh"),
        xa_cu: muc(v, "xa_cu"),
        xa_moi: lay(v, "xa_moi").as_str().unwrap_or_default().to_string(),
        thon_xa_cu: if thon.is_null() {
            Vec::new()
        } else {
            cap(thon).into_iter().map(|(a, b)| (a, chuoi(b))).collect()
        },
    })
}

fn ma_xa_fn(v: &Value) -> MaXa {
    let v = v.clone();
    Box::new(move |s: &str| {
        Ok(match &v {
            Value::String(m) => m.clone(),
            Value::Object(_) => lay(&v, s).as_str().unwrap_or_default().to_string(),
            _ => String::new(),
        })
    })
}

fn da_lam(v: &Value) -> Option<DaLam> {
    if v.is_null() {
        return None;
    }
    let mut ma: TuDien<Vec<Dong>> = TuDien::default();
    let mut to_thua: TuDien<Vec<Dong>> = TuDien::default();
    for d in lay(v, "dong").as_array().unwrap() {
        let dong = Dong {
            dong: u32::try_from(lay(d, "dong").as_i64().unwrap()).unwrap(),
            ma: chuoi(lay(d, "ma")),
            to_thua: chuoi(lay(d, "to_thua")),
            chu: J::Rong,
            dia_chi: J::Rong,
        };
        let k = khoa_ma(&dong.ma);
        if !k.is_empty() {
            ma.them(&k, dong.clone());
        }
        if !dong.to_thua.is_empty() {
            to_thua.them(&dong.to_thua.clone(), dong);
        }
    }
    Some(DaLam {
        path: PathBuf::from(chuoi(lay(v, "path"))),
        sheet: "BIEU 01".to_string(),
        ma,
        to_thua,
        so_dong: 0,
        so_dong_co_khoa: 0,
    })
}

// ---------------------------------------------------------------- sổ giả
/// Hàm đánh dấu giả: việc của từng mã tờ-thửa lấy từ `so_gia` (mặc định khong_co); ghi lại tham số mỗi lần gọi.
pub struct SoGia {
    viec: Value,
    goi: Vec<Value>,
}

fn ra_cap_nhat(c: &TuDien<(String, String)>) -> Value {
    Value::Array(c.cac().iter().map(|(k, (a, b))| json!([k, [a, b]])).collect())
}

impl SoGia {
    fn moi(v: &Value) -> SoGia {
        SoGia {
            viec: v.clone(),
            goi: Vec::new(),
        }
    }

    /// Lần gọi vừa ghi gần nhất (`danh_dau` luôn ghi một lần gọi trước khi trả).
    fn goi_cuoi(&mut self) -> Value {
        self.goi.pop().unwrap()
    }

    /// Toàn bộ lần gọi đã ghi, theo thứ tự gọi; sổ giả rỗng sau khi lấy.
    fn lay_het_goi(&mut self) -> Vec<Value> {
        std::mem::take(&mut self.goi)
    }

    fn danh_dau(&mut self, vao: &DanhDauVao) -> Result<KqSo, LoiSo> {
        self.goi.push(json!({"$d": [
            ["cap_nhat", ra_cap_nhat(vao.cap_nhat)],
            ["loai", vao.loai],
            ["thua", vao.thua.map(|t| Value::Array(t.cac().iter().map(|(k, x)| json!([k, ra_tu(&x.tu())])).collect()))],
            ["tep", Value::Array(vao.tep.cac().iter().map(|(k, x)| json!([k, x])).collect())],
        ]}));
        let loi = lay(&self.viec, "__loi__");
        if !loi.is_null() {
            let (loai, cau) = (chuoi(&loi[0]), chuoi(&loi[1]));
            return Err(match loai.as_str() {
                "PermissionError" => LoiSo::Quyen,
                "RegisterChanged" => LoiSo::DaDoi,
                "OldRegisterStructure" => LoiSo::CauTrucCu(cau),
                _ => LoiSo::Khac(loai, cau),
            });
        }
        let mut kq = KqSo::default();
        for (k, (ma, _)) in vao.cap_nhat.cac() {
            match lay(&self.viec, k).as_str().unwrap_or("khong_co") {
                "danh_dau" => kq.danh_dau.push(k.clone()),
                "da_co" => kq.da_co.push(k.clone()),
                "xung_dot" => kq.xung_dot.push((k.clone(), format!("SO_{k}"), ma.clone())),
                "khong_ap_dung" => kq.khong_ap_dung.push(k.clone()),
                "them" => kq.them.push(k.clone()),
                "ghi_chu" => kq.ghi_chu.push(k.clone()),
                _ => kq.khong_co.push(k.clone()),
            }
        }
        Ok(kq)
    }
}

fn ra_kq_so(kq: &KqSo) -> Value {
    json!({"$d": [
        ["danh_dau", kq.danh_dau], ["da_co", kq.da_co], ["khong_co", kq.khong_co],
        ["xung_dot", kq.xung_dot.iter().map(|(a, b, c)| json!({"$t": [a, b, c]})).collect::<Vec<_>>()],
        ["khong_ap_dung", kq.khong_ap_dung], ["them", kq.them], ["ghi_chu", kq.ghi_chu],
    ]})
}

fn ra_tom_tat(t: &[(&str, V)]) -> Value {
    json!({"$d": t.iter().map(|(k, v)| json!([k, ra(v)])).collect::<Vec<_>>()})
}

fn ra_ghep(g: &Ghep) -> Value {
    json!({"$d": [
        ["rows", ra_ds(&g.rows)], ["removed", ra_ds(&g.removed)], ["unreviewed", g.unreviewed],
        ["ra_soat", duong(&g.ra_soat)], ["json_rows", ra_ds(&g.json_rows)], ["la", g.la],
    ]})
}

fn ghep_tu(rows: &Value, unreviewed: &Value) -> Ghep {
    Ghep {
        rows: cac_tu(rows),
        unreviewed: unreviewed.as_i64().unwrap(),
        ..Ghep::default()
    }
}

fn ra_tep(t: &TepHoSo) -> Value {
    json!({"$d": t.cac().iter().map(|(k, ds)| json!([k, ds.iter().map(|p| duong(p)).collect::<Vec<_>>()])).collect::<Vec<_>>()})
}

fn tham_so_tu(v: &Value) -> ThamSo {
    let s = |k: &str| lay(v, k).as_str().map(str::to_string);
    let b = |k: &str| lay(v, k).as_bool().unwrap_or(false);
    ThamSo {
        cac_dot: lay(v, "cac_dot").as_array().map(|d| d.iter().map(chuoi).collect()),
        ca_xa: b("ca_xa"),
        kem_ddk: b("kem_ddk"),
        dia_ban: s("dia_ban"),
        template: s("template").unwrap_or_default(),
        out_dir: s("out_dir"),
        ra_soat: s("ra_soat"),
        tach_chua_dat: b("tach_chua_dat"),
        khong_cap_nhat_so: b("khong_cap_nhat_so"),
        chi_cap_nhat_so: b("chi_cap_nhat_so"),
        xuat_ho_so: s("xuat_ho_so"),
        thong_bao: b("thong_bao"),
        tb_so_dau: lay(v, "tb_so_dau").as_i64(),
        tb_ngay: s("tb_ngay"),
        ke_ca_da_ban_giao: b("ke_ca_da_ban_giao"),
        chi_sua_sau_ban_giao: b("chi_sua_sau_ban_giao"),
        excel_dia_chinh: s("excel_dia_chinh"),
        ban_giao_hai_bo: b("ban_giao_hai_bo"),
    }
}

// ---------------------------------------------------------------- Nguon giả cho main()
/// Khóa file có sẵn: ca sinh trên Linux ghi đường dẫn '/…'; trên Windows bản Rust nối bằng '\' — so sau khi đổi về '/'.
fn khoa_tep(s: &str) -> String {
    if cfg!(windows) { s.replace('\\', "/") } else { s.to_string() }
}

struct Gia {
    c: Value,
    so: SoGia,
    co_san: HashSet<String>,
    su_kien: Rc<RefCell<Vec<Value>>>,
}

impl Gia {
    fn ghi(&self, v: Value) {
        self.su_kien.borrow_mut().push(v);
    }

    fn phien(&self, ma: &str) -> &Value {
        lay(lay(&self.c, "phien"), ma)
    }

    fn phien_cua_dot(&self, dot: &Path) -> &Value {
        let ma = dot.file_name().unwrap().to_string_lossy().into_owned();
        self.phien(&ma)
    }
}

impl Nguon for Gia {
    fn ap_dung_dia_ban(&mut self, _: Option<&str>) -> buoc_5::Kq<()> {
        Ok(())
    }
    fn thon(&mut self) -> buoc_5::Kq<Vec<String>> {
        Ok(cac_chuoi(lay(&self.c, "thon")))
    }
    fn cau_khai_dia_ban(&mut self, _: &str) -> String {
        chuoi(lay(&self.c, "cau_khai"))
    }
    fn co_tong_ket(&mut self, ma: &str) -> buoc_5::Kq<bool> {
        Ok(cac_chuoi(lay(&self.c, "co_tong_ket")).iter().any(|x| x == ma))
    }
    fn doc_phien(&mut self, ma: &str) -> buoc_5::Kq<PhienDoc> {
        let p = self.phien(ma);
        let d = lay(p, "doc");
        let tm = lay(d, "thu_muc");
        let thu_muc = ThuMuc {
            dot: PathBuf::from(chuoi(lay(tm, "dot"))),
            ho_so: PathBuf::from(chuoi(lay(tm, "ho_so"))),
            log: PathBuf::from(chuoi(lay(tm, "log"))),
            bao_cao: PathBuf::from(chuoi(lay(tm, "bao_cao"))),
        };
        let loi = lay(d, "loi");
        if !loi.is_null() {
            let (kieu, a, b) = (chuoi(&loi[0]), chuoi(&loi[1]), chuoi(&loi[2]));
            return Err(Loi::Dung(match kieu.as_str() {
                "chua_co" => chay::cau_chua_co_ket_qua(ma, &thu_muc.dot),
                "tong_ket" => chay::cau_tong_ket_hong(ma, &a, &b),
                _ => chay::cau_manifest_hong(ma, &a, &b),
            }));
        }
        Ok(PhienDoc {
            thu_muc,
            stats: tu(lay(d, "stats")),
            manifest: gia(lay(d, "manifest")),
        })
    }
    fn co_tep(&mut self, p: &Path) -> bool {
        self.co_san.contains(&khoa_tep(&gia_tri::duong(p)))
    }
    fn kiem_mau(&mut self, _: &Path) -> buoc_5::Kq<KiemMau> {
        let m = lay(&self.c, "mau");
        Ok(KiemMau {
            cong_thuc: cac_chuoi(lay(m, "cong_thuc")),
            dong_cu: gia(lay(m, "dong_cu")),
            van_de: cac_chuoi(lay(m, "van_de")),
        })
    }
    fn da_lam(&mut self) -> buoc_5::Kq<(Option<DaLam>, String)> {
        Ok((da_lam(lay(&self.c, "da_lam")), chuoi(lay(&self.c, "canh_dl"))))
    }
    fn so_ban_giao(&mut self) -> buoc_5::Kq<Result<Vec<JTu>, String>> {
        let v = lay(&self.c, "so_ban_giao");
        Ok(match v.as_str() {
            Some(cau) => Err(cau.to_string()),
            None => Ok(v.as_array().unwrap().iter().map(jtu).collect()),
        })
    }
    fn dia_ban_ghep(&mut self) -> buoc_5::Kq<(MaXa, Option<Bang>)> {
        let c = lay(&self.c, "cfg");
        Ok((ma_xa_fn(lay(c, "ma_xa")), bang(lay(c, "bang"))))
    }
    fn bang_ra_soat(&mut self, dot: &Path) -> PathBuf {
        PathBuf::from(chuoi(lay(self.phien_cua_dot(dot), "bang")))
    }
    fn doc_bang(&mut self, b: &Path) -> buoc_5::Kq<Vec<Tu>> {
        Ok(cac_tu(lay(lay(&self.c, "bang_dong"), &gia_tri::duong(b))))
    }
    fn json_ho_so(&mut self, dot: &Path) -> buoc_5::Kq<Vec<V>> {
        Ok(cac_gia(lay(self.phien_cua_dot(dot), "json")))
    }
    fn bang_moi(&mut self, dot: &Path) -> Vec<String> {
        cac_chuoi(lay(self.phien_cua_dot(dot), "bang_moi"))
    }
    fn dia_ban(&mut self) -> String {
        chuoi(lay(&self.c, "dia_ban"))
    }
    fn thu_muc_bao_cao_ocr(&mut self) -> PathBuf {
        PathBuf::from(chuoi(lay(&self.c, "bao_cao_ocr")))
    }
    fn bay_gio(&mut self) -> NaiveDateTime {
        NaiveDateTime::parse_from_str(&chuoi(lay(&self.c, "gio")), "%Y-%m-%dT%H:%M:%S").unwrap()
    }
    fn ghi_bao_cao(
        &mut self,
        mau: &Path,
        rows: &[Tu],
        out: &Path,
        nhan: &str,
        stats: &Tu,
        chua_dat: &[Tu],
    ) -> buoc_5::Kq<(PathBuf, Extra)> {
        self.ghi(json!([
            "ghi_bao_cao",
            duong(mau),
            ra_ds(rows),
            duong(out),
            nhan,
            ra_tu(stats),
            ra_ds(chua_dat)
        ]));
        let e = lay(&self.c, "extra");
        let n = |k: &str| lay(e, k).as_i64().unwrap();
        Ok((
            out.to_path_buf(),
            Extra {
                dong: n("dong"),
                du_cdij: n("du_CDIJ"),
                can_bo_sung: n("can_bo_sung"),
                chua_dat: n("chua_dat"),
            },
        ))
    }
    fn kiem_tinh_lai(&mut self, bao_cao: &Path, so_dong: usize, log_dir: &Path) -> buoc_5::Kq<Tu> {
        self.ghi(json!(["kiem_tinh_lai", duong(bao_cao), so_dong, duong(log_dir)]));
        Ok(tu(lay(&self.c, "check")))
    }
    fn so_theo_doi(&mut self) -> Option<String> {
        lay(&self.c, "so_theo_doi").as_str().map(str::to_string)
    }
    fn danh_dau(&mut self, vao: &DanhDauVao) -> Result<KqSo, LoiSo> {
        let kq = self.so.danh_dau(vao);
        let goi = self.so.goi_cuoi();
        self.ghi(json!(["danh_dau", goi]));
        kq
    }
    fn la_tep(&self, p: &Path) -> bool {
        self.co_san.contains(&khoa_tep(&gia_tri::duong(p)))
    }
    fn da_co(&self, p: &Path) -> bool {
        self.co_san.contains(&khoa_tep(&gia_tri::duong(p)))
    }
    fn chep(&mut self, kh: &KeHoachChep) -> Result<(), (String, String)> {
        let l = lay(&self.c, "chep_loi");
        if !l.is_null() && !kh.chep.is_empty() {
            return Err((chuoi(&l[0]), chuoi(&l[1])));
        }
        for (a, b) in &kh.chep {
            self.ghi(json!(["copy", duong(a), duong(b)]));
        }
        Ok(())
    }
    fn thong_bao(
        &mut self,
        rows: &[Tu],
        bao_cao: &Path,
        ngay: Option<Ngay>,
        so_dau: Option<i64>,
        nk: &mut NhatKy,
    ) -> buoc_5::Kq<(Option<PathBuf>, V)> {
        nk.in_ra("\n[7] Thông báo kết quả đăng ký đất đai (hồ sơ đơn ĐKĐĐ chưa có GCN)...");
        self.ghi(json!([
            "thong_bao",
            ra_ds(rows),
            duong(bao_cao),
            ngay.map(|n| json!({"$ngay": n.iso()})),
            so_dau
        ]));
        let t = lay(&self.c, "thong_bao");
        Ok((lay(t, "tep").as_str().map(PathBuf::from), gia(lay(t, "tom_tat"))))
    }
    fn ghi_kiem(&mut self, p: &Path, kq: &Tu) -> buoc_5::Kq<()> {
        self.ghi(json!(["ghi_kiem", duong(p), ra_tu_json(kq)]));
        Ok(())
    }
    fn ghi_tom_tat(&mut self, p: &Path, t: &Tu) -> buoc_5::Kq<()> {
        self.ghi(json!(["ghi_tom_tat", duong(p), ra_tu_json(t)]));
        Ok(())
    }
}

fn chay_main(c: &Value) -> Value {
    let ts = tham_so_tu(lay(c, "ts"));
    let ngay = match tham_so::kiem_tham_so(&ts) {
        Ok(n) => n,
        Err(cau) => return json!({"$d": [["thoat", 2], ["cau", cau]]}),
    };
    let su_kien = Rc::new(RefCell::new(Vec::new()));
    let mut g = Gia {
        c: c.clone(),
        so: SoGia::moi(lay(c, "so_gia")),
        co_san: cac_chuoi(lay(c, "tep_co_san")).iter().map(|x| khoa_tep(x)).collect(),
        su_kien: Rc::clone(&su_kien),
    };
    let mut nk = NhatKy::moi();
    let kq = chay::chay(&ts, ngay, &mut g, &mut nk);
    let (thoat, cau) = match kq {
        Ok(()) => (json!(0), Value::Null),
        Err(Loi::Dung(cau)) => (json!(1), json!(cau)),
        Err(e) => return loi_ra(e),
    };
    let su_kien = su_kien.borrow().clone();
    json!({"$d": [["thoat", thoat], ["cau", cau], ["in", nk.chu()], ["su_kien", su_kien]]})
}

// ---------------------------------------------------------------- gọi theo tên ca
fn khai_bao() -> Value {
    Value::Array(
        tham_so::KHAI_BAO
            .iter()
            .map(|k| {
                let (nargs, kieu, chon) = match k.kieu {
                    Kieu::Nhieu => (json!("+"), Value::Null, Value::Null),
                    Kieu::Co => (json!(0), Value::Null, Value::Null),
                    Kieu::SoNguyen => (Value::Null, json!("int"), Value::Null),
                    Kieu::Chon(c) => (Value::Null, Value::Null, json!(c)),
                    Kieu::Mot => (Value::Null, Value::Null, Value::Null),
                };
                json!({"$d": [["ten", k.ten], ["nargs", nargs], ["type", kieu], ["choices", chon],
                    ["metavar", k.gia_tri], ["help", if k.giup.is_empty() { Value::Null } else { json!(k.giup) }],
                    ["nhom", k.nhom]]})
            })
            .collect(),
    )
}

fn pham_vi(s: &str) -> PhamVi {
    match s {
        "tat-ca" => PhamVi::TatCa,
        "sua-sau-ban-giao" => PhamVi::SuaSauBanGiao,
        _ => PhamVi::ChuaBanGiao,
    }
}

fn ra_jtudien(t: &TuDien<JTu>) -> Value {
    json!({"$d": t.cac().iter().map(|(k, v)| json!([k, ra_jtu(v)])).collect::<Vec<_>>()})
}

/// Một ca: tên hàm + tham số (đã mã hóa) → kết quả mã hóa như bản Python
pub fn goi(ham: &str, v: &[Value]) -> Value {
    match goi_kq(ham, v) {
        Ok(x) => x,
        Err(e) => loi_ra(e),
    }
}

#[allow(clippy::too_many_lines)]
fn goi_kq(ham: &str, v: &[Value]) -> buoc_5::Kq<Value> {
    Ok(match ham {
        "same" => json!(gia_tri::same(&gia(&v[0]), &gia(&v[1]))?),
        "fmt" => json!(gia_tri::fmt(Some(&gia(&v[0])))?),
        "fromiso" => gia_tri::tu_iso(&chuoi(&v[0])).map_or(Value::Null, |n| json!({"$ngay": n.iso()})),
        "restore_dates" => {
            let mut r = tu(&v[0]);
            gia_tri::restore_dates(&mut r);
            ra_tu(&r)
        }
        "ngay_vn" => json!(loc::ngay_vn_cua(Some(&j(&v[0])))),
        "bang_tao_sau" => json!(ghep::bang_tao_sau(&chuoi(&v[0]), &cac_chuoi(&v[1]))),
        "khoa_to_thua" => json!(so::khoa_to_thua(Some(&gia(&v[0])), Some(&gia(&v[1])))?),
        "khoa_dong" => json!(so::khoa_dong(&tu(&v[0]))?),
        "sap_to_thua" => {
            let mut ds = cac_chuoi(&v[0])
                .into_iter()
                .map(|k| Ok((so::thu_tu_to_thua(&k)?, k)))
                .collect::<buoc_5::Kq<Vec<_>>>()?;
            ds.sort_by(|a, b| a.0.cmp(&b.0));
            json!(ds.into_iter().map(|(_, k)| k).collect::<Vec<_>>())
        }
        "ten_an_toan" => json!(ho_so::ten_an_toan(&chuoi(&v[0]))),
        "tep_ho_so" => {
            let mut out = TepHoSo::default();
            ho_so::tep_ho_so(&gia(&v[0]), Path::new(&chuoi(&v[1])), &cac_chuoi(&v[2]), &mut out)?;
            ra_tep(&out)
        }
        "tep_theo_c" => {
            let mut tep = TepHoSo::default();
            for (k, ds) in cap(&v[0]) {
                tep.dat(&k, cac_chuoi(ds).into_iter().map(PathBuf::from).collect());
            }
            let mut c_don = TuDien::default();
            for (k, ds) in cap(&v[1]) {
                c_don.dat(&k, cac_chuoi(ds));
            }
            let (tep_c, khong_c) = ho_so::tep_theo_c(&mut tep, &c_don);
            let tc = json!({"$d": tep_c.cac().iter().map(|(c, ds)| {
                json!([c, {"$d": ds.iter().map(|(l, p)| json!([l, duong(p)])).collect::<Vec<_>>()}])
            }).collect::<Vec<_>>()});
            json!([tc, khong_c, ra_tep(&tep)])
        }
        "merge_review" => {
            let c = cfg(&v[2]);
            let mx = ma_xa_fn(&c.ma_xa);
            let db = DiaBan {
                ma_xa: mx.as_ref(),
                bang: c.bang.as_ref(),
            };
            let mut lech = Lech::default();
            let don_vi = v[3].as_str();
            let (rows, removed, unreviewed) = ghep::merge_review(&cac_tu(&v[0]), &cac_tu(&v[1]), &db, don_vi, &mut lech)?;
            let la: Vec<Value> = lech.trang_thai_la.iter().map(|(a, b)| json!({"$t": [a, b]})).collect();
            json!([ra_ds(&rows), ra_ds(&removed), unreviewed,
                {"$d": [["trung_id", lech.trung_id], ["mat_json", lech.mat_json], ["trang_thai_la", la]]}])
        }
        "ghep_bang" => {
            let c = cfg(&v[6]);
            let mx = ma_xa_fn(&c.ma_xa);
            let db = DiaBan {
                ma_xa: mx.as_ref(),
                bang: c.bang.as_ref(),
            };
            let mut nk = NhatKy::moi();
            let thu_muc = v[4].as_str().map(PathBuf::from);
            let g = ghep::ghep_bang(
                &cac_gia(&v[0]),
                Path::new(&chuoi(&v[1])),
                cac_tu(&v[2]),
                &cac_chuoi(&v[3]),
                thu_muc.as_deref(),
                &chuoi(&v[5]),
                &db,
                v[7].as_str(),
                &mut nk,
            )?;
            json!([ra_ghep(&g), nk.chu()])
        }
        "ghep_don_vi" => {
            let c = cfg(&v[3]);
            let mx = ma_xa_fn(&c.ma_xa);
            let db = DiaBan {
                ma_xa: mx.as_ref(),
                bang: c.bang.as_ref(),
            };
            let rows = cac_tu(&v[2]);
            let g = ghep::ghep_don_vi(&chuoi(&v[0]), &gia(&v[1]), &db, |dv| {
                Ok(Ghep {
                    rows,
                    la: dv.unwrap_or("<None>").to_string(),
                    ..Ghep::default()
                })
            })?;
            json!([ra_ds(&g.rows), g.la])
        }
        "loc_da_lam" => {
            let mut g = ghep_tu(&v[0], &v[1]);
            let dl = da_lam(&v[2]).unwrap();
            let (mut bo, mut tt) = (TuDien::default(), Vec::new());
            let giu = loc::loc_da_lam(&mut g, &dl, &mut bo, &mut tt)?;
            let mut nk = NhatKy::moi();
            loc::bao_da_lam(Some(&dl), &bo, &tt, &mut nk)?;
            let bo_ra =
                json!({"$d": bo.cac().iter().map(|(m, ds)| json!([m, ds.iter().map(|d| d.dong).collect::<Vec<_>>()])).collect::<Vec<_>>()});
            let tt_ra: Vec<Value> = tt.iter().map(|(i, k, m, d)| json!({"$t": [ra(i), k, m, d]})).collect();
            json!([ra_ds(&giu), ra_ds(&g.da_lam), g.unreviewed, bo_ra, tt_ra, nk.chu()])
        }
        "loc_ban_giao" => {
            let mut g = ghep_tu(&v[0], &v[1]);
            let dong: Vec<JTu> = v[2].as_array().unwrap().iter().map(jtu).collect();
            let so_bg = cau_hinh::ban_giao::theo_ma(&dong);
            let mut dau = TuDien::default();
            for (k, x) in cap(&v[3]) {
                dau.dat(&k, chuoi(x));
            }
            let (mut bo, mut sua) = (TuDien::default(), TuDien::default());
            let giu = loc::loc_ban_giao(&mut g, &so_bg, &dau, pham_vi(&chuoi(&v[4])), &mut bo, &mut sua)?;
            json!([ra_ds(&giu), ra_ds(&g.ban_giao), g.unreviewed, ra_jtudien(&bo), ra_jtudien(&sua)])
        }
        "dau_ho_so" => {
            let d = loc::dau_ho_so(&cac_tu(&v[0]))?;
            json!({"$d": d.cac().iter().map(|(k, x)| json!([k, x])).collect::<Vec<_>>()})
        }
        "tach_va_dem" => {
            let mut nk = NhatKy::moi();
            let rows = cac_tu(&v[0]);
            let n = |i: usize| usize::try_from(v[i].as_i64().unwrap()).unwrap();
            let (dat, chua) = ghep::tach_va_dem(&rows, n(1), n(2), n(3), v[4].as_i64().unwrap(), &mut nk)?;
            let mut cho = ghep::ho_so_chua_kiem_het(&rows)?;
            cho.sort();
            ghep::bao_trang_thai_la(&chuoi(&v[5]), &mut nk);
            json!([ra_ds(&dat), ra_ds(&chua), ghep::thieu_cot(&chua)?, cho, nk.chu()])
        }
        "cap_nhat_so" => {
            let rows = cac_tu(&v[0]);
            let mut sg = SoGia::moi(&v[1]);
            let (kq, thieu) = so::cap_nhat_so::<Loi>(&rows, &mut |x| Ok(sg.danh_dau(x).unwrap()))?;
            let mut nk = NhatKy::moi();
            let tt = so::bao_cap_nhat_so(&rows, &kq, &thieu, &mut nk)?;
            json!([ra_kq_so(&kq), thieu, sg.lay_het_goi(), nk.chu(), ra_tom_tat(&tt)])
        }
        "cap_nhat_so_thang" => {
            let c = cfg(&v[7]);
            let mx = ma_xa_fn(&c.ma_xa);
            let db = DiaBan {
                ma_xa: mx.as_ref(),
                bang: c.bang.as_ref(),
            };
            let dl = da_lam(&v[5]);
            let mut sg = SoGia::moi(&v[6]);
            let mut nk = NhatKy::moi();
            let gio = chuoi(&v[8]);
            let kq = so::cap_nhat_so_thang(
                &chuoi(&v[0]),
                &gia(&v[1]),
                &cac_gia(&v[2]),
                Path::new(&chuoi(&v[3])),
                cac_tu(&v[4]),
                dl.as_ref(),
                &db,
                &|| gio.clone(),
                &mut |x| sg.danh_dau(x),
                &mut nk,
            );
            match kq {
                Ok(t) => json!([ra_tu(&t.tu()), nk.chu(), sg.lay_het_goi()]),
                Err(LoiSo::Loi(e)) => return Err(e),
                Err(_) => json!([{"$d": [["$loi", lay(&v[6], "__loi__")]]}, nk.chu(), sg.lay_het_goi()]),
            }
        }
        "kiem_tham_so" => match tham_so::kiem_tham_so(&tham_so_tu(&v[0])) {
            Ok(n) => json!({"$d": [["ngay", n.map(|n| json!({"$ngay": n.iso()}))]]}),
            Err(cau) => json!({"$d": [["loi", cau]]}),
        },
        "cong_stats" => ra_tu(&chay::cong_stats(&cac_tu(&v[0]))?),
        "khai_bao" => khai_bao(),
        "chay" => chay_main(&v[0]),
        _ => panic!("ca lạ: {ham}"),
    })
}
