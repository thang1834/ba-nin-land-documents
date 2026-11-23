//! `banin bao-cao-ngay`: báo cáo công việc hằng ngày (scripts/bao_cao_ngay.py) — phần tính ở crate `bao_cao_ngay`; ở đây là nguồn số
//! liệu trên máy (`NguonMay`), cầu file xlsx ↔ mô hình (`bang_xlsx`), `chay` (tường thuật, mã thoát), `bao_cao_ngay.json`, tính thử bằng
//! LibreOffice (chương trình ngoài, như bản Python).
//!
//! Nhường bản Python (mã [`nhuong::MA_NHUONG`], đã hoàn tác file vừa ghi): `--lich` / `--cai-lich` / `--go-lich` (Task Scheduler, log lịch), mọi
//! `KhongChac` (đầu vào lạ, lệnh sửa không dịch được sang xlsx), lỗi mà bản Python báo bằng câu của thư viện (OSError khác
//! PermissionError…). Chữ in ra gom tới cuối lượt rồi in một lần.

use std::borrow::Cow;
use std::cell::RefCell;
use std::collections::HashSet;
use std::fs;
use std::io::{self, Write};
use std::path::{Path, PathBuf};

use bao_cao_ngay::bang::{GiaTri as G, So as Mh};
use bao_cao_ngay::so_lieu::{HoSo, Nguon, PhienB1, ThuaB1, gop_ho_so, so_lieu_hien_tai};
use bao_cao_ngay::{
    COT_MAY, CauKhai, ERR, LOAI_DAT, MA_NGOAI, OK, PHIEN_BAN, SHEET_TONG, TEN_COT, TEN_TOM_TAT, WARN, cua, dien_bao_cao,
    dung_sheet_dia_ban, dung_sheet_luu_y, khoa_tdp, khop_sheet_tdp, sheet_tong, tao_mau,
};
use cau_hinh::duong_dan::{BAO_CAO_NGAY_FILE, CuaDiaBan, PHAN_LOAI_FILE, cua_dia_ban, thu_muc_dot};
use cau_hinh::json::{self as cj, J, Tu as JTu};
use cau_hinh::{CauHinh, bang_tinh, find_libreoffice, khai_bao, tep};
use chrono::Local;
use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use loi::thon::{Nhom, ThonCu};
use loi::{Kq, Loi};
use serde_json::Value;
use xlsx::{GiaTri, So};

use crate::bang_xlsx;
use crate::nhuong::{self, SoGhi};
use crate::so_theo_doi::la_quyen;
use crate::tham_so::{DIA_BAN, GiaTri as Ts, Kieu, Lenh, mot};

pub fn lenh() -> Lenh {
    let nhom = |ten: &'static [&'static str], giup: &'static str| crate::tham_so::ThamSo {
        nhom: "lich",
        ..mot(ten, Kieu::Co, "", giup)
    };
    Lenh {
        ten: "bao-cao-ngay",
        mo_ta: "Báo cáo công việc hằng ngày cho xã / phường: tạo file theo mẫu (sheet TỔNG HỢP + mỗi thôn một sheet sáu dòng loại đất) và \
                ghi số liệu lũy kế hôm nay của từng thôn; Tổng phân khai tự tính từ danh sách phân loại Bước 1 chia theo thôn dựa trên tờ \
                bản đồ (như Bước 1 Tách theo thôn); cuối file có sheet tờ bản đồ thôn cũ, sheet quy đổi tờ bản đồ và sheet lưu ý (thửa ở \
                tờ chưa gán thôn…)",
        tham_so: vec![
            DIA_BAN,
            mot(
                &["--khong-tinh-lai"],
                Kieu::Co,
                "",
                "không tính thử công thức bằng LibreOffice sau khi ghi",
            ),
            nhom(
                &["--lich"],
                "một lượt mọi địa bàn đã có file, ghi log data/_he_thong/bao_cao_ngay/<ngày>.log (lịch gọi)",
            ),
            nhom(&["--cai-lich"], "đăng ký Task Scheduler chạy --lich định kỳ (máy quản trị)"),
            nhom(&["--go-lich"], "gỡ lịch đã đăng ký"),
            mot(&["--gio"], Kieu::SoNguyen, "GIO", "với --cai-lich: mấy giờ một lượt (mặc định 2)"),
        ],
    }
}

// ---------------------------------------------------------------- tiện ích
fn kc<T>(s: &'static str) -> Kq<T> {
    Err(Loi::KhongChac(s))
}

/// Lỗi thường của cau_hinh → loi (ValueError giữ câu; khác: nhường)
fn tu_ch(e: cau_hinh::Loi) -> Loi {
    match e {
        cau_hinh::Loi::GiaTri(c) => Loi::GiaTri(c),
        _ => Loi::KhongChac("lỗi cấu hình / đọc file"),
    }
}

/// JSON (cau_hinh) → giá trị (loi::gia)
fn v_tu_j(j: &J) -> Kq<V> {
    Ok(match j {
        J::Rong => V::Rong,
        J::Dung(b) => V::Dung(*b),
        J::Nguyen(n) => V::So(*n),
        J::Lon(_) => return kc("số quá 64 bit"),
        J::Thuc(x) => V::Thuc(*x),
        J::Chu(s) => V::Chu(s.clone()),
        J::Ds(d) => V::Ds(d.iter().map(v_tu_j).collect::<Kq<_>>()?),
        J::Tu(t) => V::Tu(Tu(t
            .0
            .iter()
            .map(|(k, v)| Ok((Cow::Owned(k.clone()), v_tu_j(v)?)))
            .collect::<Kq<_>>()?)),
    })
}

/// Giá trị mã hóa của ca (cua.rs: {"$d": [[k, v]…]}, {"$t": […]}) → JSON thường (giữ thứ tự khóa)
fn j_tu_ca(v: &Value) -> Kq<J> {
    Ok(match v {
        Value::Null => J::Rong,
        Value::Bool(b) => J::Dung(*b),
        Value::Number(n) => match n.as_i64() {
            Some(i) => J::Nguyen(i),
            None => J::Thuc(n.as_f64().map_or_else(|| kc("số lạ"), Ok)?),
        },
        Value::String(s) => J::Chu(s.clone()),
        Value::Array(d) => J::Ds(d.iter().map(j_tu_ca).collect::<Kq<_>>()?),
        Value::Object(o) => {
            let (k, x) = o.iter().next().map_or_else(|| kc("đối tượng rỗng"), Ok)?;
            match (o.len(), k.as_str()) {
                (1, "$d") => {
                    let mut t = JTu::default();
                    for c in x.as_array().map_or_else(|| kc("$d sai"), Ok)? {
                        let (Some(Value::String(a)), Some(b)) = (c.get(0), c.get(1)) else {
                            return kc("khóa không phải chuỗi");
                        };
                        t.0.push((a.clone(), j_tu_ca(b)?));
                    }
                    J::Tu(t)
                }
                (1, "$t") => J::Ds(
                    x.as_array()
                        .map_or_else(|| kc("$t sai"), Ok)?
                        .iter()
                        .map(j_tu_ca)
                        .collect::<Kq<_>>()?,
                ),
                _ => return kc("giá trị không ghi được JSON"),
            }
        }
    })
}

/// JSON thường → dạng mã hóa của ca (để dùng bộ đọc của cua.rs)
fn ca_tu_j(j: &J) -> Kq<Value> {
    Ok(match j {
        J::Rong => Value::Null,
        J::Dung(b) => Value::Bool(*b),
        J::Nguyen(n) => Value::from(*n),
        J::Lon(_) => return kc("số quá 64 bit"),
        J::Thuc(x) => serde_json::Number::from_f64(*x).map_or_else(|| kc("số không hữu hạn"), |n| Ok(Value::Number(n)))?,
        J::Chu(s) => Value::String(s.clone()),
        J::Ds(d) => Value::Array(d.iter().map(ca_tu_j).collect::<Kq<_>>()?),
        J::Tu(t) => {
            let cap =
                t.0.iter()
                    .map(|(k, v)| Ok(Value::Array(vec![Value::String(k.clone()), ca_tu_j(v)?])))
                    .collect::<Kq<_>>()?;
            serde_json::json!({ "$d": Value::Array(cap) })
        }
    })
}

/// GiaTri xlsx (data_only) → loi::gia::V cho hàm của ui_core
fn v_tu_o(v: GiaTri) -> Kq<V> {
    Ok(match v {
        GiaTri::Rong => V::Rong,
        GiaTri::Chu(s) | GiaTri::Loi(s) | GiaTri::CongThuc(s) => V::Chu(s),
        GiaTri::Nguyen(n) => V::So(i64::try_from(n).or_else(|_| kc("số quá 64 bit"))?),
        GiaTri::Thuc(f) => V::Thuc(f),
        GiaTri::Dung(b) => V::Dung(b),
        GiaTri::Luc(_) | GiaTri::DoiTuong => return kc("ô ngày giờ"),
    })
}

/// `_json(p)`: dict của file; không đọc được / không phải dict → {}
fn json_tu(p: &Path) -> Kq<Tu> {
    match tep::json(p) {
        Some(j @ J::Tu(_)) => match v_tu_j(&j)? {
            V::Tu(t) => Ok(t),
            _ => Ok(Tu::default()),
        },
        _ => Ok(Tu::default()),
    }
}

/// Mở sổ read_only / đầy đủ; file không phải zip → None (bản Python: LOI_XLSX / BadZipFile); hỏng kiểu khác → nhường
fn mo_so(b: Vec<u8>) -> Kq<Option<So<'static>>> {
    match so_sach::tep::mo(b) {
        Ok(s) => Ok(Some(s)),
        Err(so_sach::Loi::KhongChac(_)) => kc("sổ hỏng kiểu lạ"),
        Err(_) => Ok(None),
    }
}

// ---------------------------------------------------------------- nguồn trên máy
struct CauMay<'a>(&'a CauHinh);

impl CauKhai for CauMay<'_> {
    fn cau_khai_dia_ban(&self, muc: &str) -> String {
        self.0.cau_khai_dia_ban(muc)
    }
}

struct NguonMay<'a> {
    c: &'a CauHinh,
    dia_ban: String,
    d: CuaDiaBan,
}

const NHOM_B1: [(&str, Option<&str>, &str); 4] = [
    ("Đất ở", Some("Đất ở - Có chủ"), "Đất ở - Chưa có chủ"),
    ("Đất nông nghiệp", Some("NN - Có chủ"), "NN - Chưa có chủ"),
    ("Đất UBND", None, "Đất UBND"),
    ("Đất khác", None, "Đất khác"),
];

/// Thông báo ValueError của `_mo_bao_cao` (file 0 byte / hỏng)
fn cau_hong() -> Loi {
    Loi::GiaTri(format!(
        "file báo cáo {BAO_CAO_NGAY_FILE} hỏng hoặc rỗng (không phải file Excel đọc được) — đóng Excel nếu đang mở, hoặc đổi tên / xóa \
         file để chương trình tạo lại theo mẫu"
    ))
}

impl NguonMay<'_> {
    fn tep(&self) -> &Path {
        &self.d.bao_cao_ngay
    }

    fn mo_ta(&self) -> String {
        format!("data/{}/bao_cao_ngay/{BAO_CAO_NGAY_FILE}", self.dia_ban)
    }

    fn co_bao_cao(&self) -> bool {
        self.tep().exists()
    }

    fn doc_bao_cao(&self) -> Kq<Vec<u8>> {
        fs::read(self.tep()).or_else(|_| kc("không đọc được file báo cáo"))
    }

    /// `_mo_bao_cao(nguon)` → sổ; hỏng → ValueError câu tiếng Việt
    fn mo_bao_cao(&self) -> Kq<So<'static>> {
        mo_so(self.doc_bao_cao()?)?.ok_or_else(cau_hong)
    }

    /// Các thư mục phiên, xếp như `sorted(d.iterdir())`
    fn cac_phien(&self) -> Vec<PathBuf> {
        let mut ds = tep::con(&self.d.dot).unwrap_or_default();
        ds.sort_by_cached_key(|p| tep::khoa_sap(p));
        ds
    }

    /// `phien_buoc1`: [(TDP, mã phiên, mốc, file PHAN_LOAI_DAT)]
    fn phien_buoc1(&self) -> Kq<Vec<(String, String, String, PathBuf)>> {
        let mut out: Vec<(String, (String, String, String, PathBuf))> = Vec::new();
        if !self.d.dot.exists() {
            return Ok(Vec::new());
        }
        for p in self.cac_phien() {
            if !p.is_dir() {
                continue;
            }
            let ten = tep::ten(&p);
            let td = thu_muc_dot(&ten, &self.d.dot).map_err(tu_ch)?;
            let f = td.phan_loai.join(PHAN_LOAI_FILE);
            if !f.exists() {
                continue;
            }
            let log = json_tu(&td.phan_loai.join("phan_loai.json"))?;
            let lay = |k: &str| log.0.iter().find(|(x, _)| x == k).map(|(_, v)| v);
            let that = |v: Option<&V>| v.is_some_and(V::co);
            let mut tdp = if that(lay("tdp")) {
                lay("tdp").map_or(Ok(String::new()), V::str)?
            } else {
                String::new()
            };
            if tdp.is_empty() {
                let files = match lay("doc_file") {
                    Some(V::Ds(d)) if !d.is_empty() => d.clone(),
                    Some(v) if v.co() => return kc("doc_file lạ"),
                    _ => Vec::new(),
                };
                if let Some(dau) = files.first() {
                    let V::Tu(t) = dau else { return kc("doc_file lạ") };
                    let file = match t.0.iter().find(|(x, _)| x == "file").map(|(_, v)| v) {
                        None => String::new(),
                        Some(V::Chu(s)) => s.clone(),
                        Some(_) => return kc("tên file lạ"),
                    };
                    tdp = loi::chu::tdp_tu_ten_file(&file)?;
                }
            }
            let moc = match lay("thoi_gian").filter(|v| that(Some(v))) {
                Some(v) => v.str()?,
                None => {
                    let m = fs::metadata(&f).and_then(|m| m.modified()).or_else(|_| kc("giờ sửa file"))?;
                    let g = chrono::DateTime::<Local>::from(m).naive_local();
                    if g.and_utc().timestamp_subsec_micros() == 0 {
                        g.format("%Y-%m-%dT%H:%M:%S").to_string()
                    } else {
                        g.format("%Y-%m-%dT%H:%M:%S%.6f").to_string()
                    }
                }
            };
            let k = Some(khoa_tdp(&tdp)?).filter(|k| !k.is_empty()).unwrap_or_else(|| ten.clone());
            match out.iter_mut().find(|(x, _)| *x == k) {
                Some(x) => {
                    if moc > x.1.2 {
                        x.1 = (tdp, ten, moc, f);
                    }
                }
                None => out.push((k, (tdp, ten, moc, f))),
            }
        }
        Ok(out.into_iter().map(|x| x.1).collect())
    }

    /// `dem_phan_loai(f, nhat_ky, thua)` (phần lấy thửa): None khi file không đọc được
    fn thua_phan_loai(f: &Path, nhat_ky: &Tu) -> Kq<Option<Vec<(String, ThuaB1)>>> {
        if !f.is_file() {
            return Ok(None);
        }
        let Ok(b) = fs::read(f) else { return Ok(None) };
        let Some(mut so) = mo_so(b)? else { return Ok(None) };
        let mut theo: Vec<(&str, Vec<V>)> = Vec::new();
        for (_, co, chua) in NHOM_B1 {
            for sh in co.into_iter().chain([chua]) {
                let mut ds = Vec::new();
                if let Some(i) = so.vi_tri(sh) {
                    let rows = so.dong_ro(i, 1, true).or_else(|_| kc("đọc sheet phân loại"))?;
                    let mut it = rows.into_iter().skip(1);
                    let hdr: Vec<String> = it
                        .next()
                        .unwrap_or_default()
                        .iter()
                        .map(|h| {
                            if h.trong() && matches!(h, GiaTri::Rong) {
                                String::new()
                            } else {
                                loi::chu::nfc(&h.str())
                            }
                        })
                        .collect();
                    let vt = |c: &str| hdr.iter().position(|h| h == c);
                    if let Some(i_ma) = vt("Mã tờ-thửa") {
                        let cot = [vt("Tên chủ"), vt("Thông tin chủ"), vt("Xã 3 cấp"), vt("Số tờ bản đồ (3 cấp)")];
                        for r in it {
                            let o = |j: Option<usize>| j.and_then(|j| r.get(j)).cloned().unwrap_or(GiaTri::Rong);
                            let ma = o(Some(i_ma));
                            if ma.trong() {
                                continue;
                            }
                            let [a, bb, cc, dd] = cot.map(|j| v_tu_o(o(j)));
                            ds.push(loi::ui_core::tien_do::dong_phan_loai(&v_tu_o(ma)?, &a?, &bb?, &cc?, &dd?, nhat_ky)?);
                        }
                    }
                }
                theo.push((sh, ds));
            }
        }
        let mut thua: Vec<(String, ThuaB1)> = Vec::new();
        let mut da: HashSet<String> = HashSet::new();
        for (nhom, co, chua) in NHOM_B1 {
            let lay = |sh: &str| theo.iter().find(|(x, _)| *x == sh).map(|(_, d)| d.clone()).unwrap_or_default();
            let cac = co.map(lay).unwrap_or_default().into_iter().map(|d| (false, d));
            for (can, d) in cac.chain(lay(chua).into_iter().map(|d| (true, d))) {
                let V::Bo(p) = d else { return kc("dòng phân loại") };
                let [V::Chu(ma), quy, _xa3, V::Chu(to3)] = &p[..] else {
                    return kc("dòng phân loại");
                };
                if da.insert(ma.clone()) {
                    thua.push((
                        ma.clone(),
                        ThuaB1 {
                            nhom: Some(nhom.to_string()),
                            can,
                            quy: if can { quy.co() } else { true },
                            to3: to3.clone(),
                        },
                    ));
                }
            }
        }
        Ok(Some(thua))
    }

    /// `_dong_ra_soat`: (mã phiên, thôn của phiên, {cột: giá trị})
    fn dong_ra_soat(&self) -> Kq<Vec<bao_cao_ngay::so_lieu::DongRaSoat>> {
        const COT: [(&str, &str); 8] = [
            ("ma", "Mã hồ sơ"),
            ("tt", "Trạng thái rà soát"),
            ("C", "C"),
            ("T", "T"),
            ("U", "U"),
            ("V", "V"),
            ("W", "W"),
            ("Z", "Z"),
        ];
        let mut ra = Vec::new();
        if !self.d.dot.exists() {
            return Ok(ra);
        }
        for p in self.cac_phien() {
            let ten = tep::ten(&p);
            let Ok(td) = thu_muc_dot(&ten, &self.d.dot) else { continue };
            if !p.is_dir() || !td.ra_soat.is_file() {
                continue;
            }
            let Ok(b) = fs::read(&td.ra_soat) else { continue };
            let Some(mut so) = mo_so(b)? else { continue };
            let thon = loi::ui_core::tien_do::don_vi_cua_phien(&ten, &json_tu(&td.tong_ket)?, &json_tu(&td.manifest)?)?;
            let Some(i) = so.vi_tri("Rà soát") else { continue };
            let rows = so.dong_ro(i, 1, true).or_else(|_| kc("đọc bảng rà soát"))?;
            let mut it = rows.into_iter();
            let hdr: Vec<String> = it
                .next()
                .unwrap_or_default()
                .iter()
                .map(|h| {
                    if matches!(h, GiaTri::Rong) {
                        String::new()
                    } else {
                        loi::chu::nfc(&h.str())
                    }
                })
                .collect();
            let vt: Vec<(&str, Option<usize>)> = COT
                .iter()
                .map(|(k, t)| (*k, hdr.iter().position(|h| h == t || h.starts_with(&format!("{t} · ")))))
                .collect();
            if vt.iter().find(|(k, _)| *k == "tt").and_then(|x| x.1).is_none() {
                continue;
            }
            for r in it {
                if r.iter().all(GiaTri::trong) {
                    continue;
                }
                let mut o = Vec::new();
                for (k, j) in &vt {
                    if let Some(v) = j.and_then(|j| r.get(j)) {
                        o.push(((*k).to_string(), bang_xlsx::gia_tri(v.clone())?));
                    }
                }
                ra.push((ten.clone(), thon.clone(), o));
            }
        }
        Ok(ra)
    }

    /// `doc_tom_tat`: tóm tắt lượt trước (phien_ban khác → None); file có mà không đọc được → ValueError
    fn tu_dem_cu(&self) -> Kq<Option<bao_cao_ngay::TuDem>> {
        let f = self.d.bao_cao_ngay_dir.join(TEN_TOM_TAT);
        if !f.exists() {
            return Ok(None);
        }
        let Some(J::Tu(t)) = fs::read(&f).ok().and_then(|b| cj::doc_byte(&b).ok()) else {
            // không đọc được (ValueError: bỏ qua) hoặc không phải dict (None)
            return Ok(None);
        };
        if t.lay("phien_ban") != Some(&J::Nguyen(PHIEN_BAN)) {
            return Ok(None);
        }
        match t.lay("tu_dem") {
            None | Some(J::Rong) => Ok(None),
            Some(td) => cua::tu_dem(&ca_tu_j(td)?),
        }
    }

    fn luu(&self, mut so: So<'_>, ghi: &mut SoGhi) -> Result<Vec<u8>, LoiGhi> {
        bang_xlsx::bo_gia_tri_nho(&mut so).map_err(|_| LoiGhi::Loi(Loi::KhongChac("bỏ giá trị tính sẵn")))?;
        let nd = so.xong().map_err(|_| LoiGhi::Loi(Loi::KhongChac("ghi xlsx")))?;
        ghi_tep(self.tep(), &nd, ghi)?;
        Ok(nd)
    }
}

/// Lỗi khi ghi file của `NguonMay._ghi`
enum LoiGhi {
    Quyen,
    Loi(Loi),
}

impl From<Loi> for LoiGhi {
    fn from(e: Loi) -> LoiGhi {
        LoiGhi::Loi(e)
    }
}

/// `NguonMay._ghi`: file tạm `<tên>.<pid>.tmp` rồi `os.replace`; PermissionError → xóa file tạm
fn ghi_tep(f: &Path, nd: &[u8], ghi: &mut SoGhi) -> Result<(), LoiGhi> {
    let tam = f.with_file_name(format!("{}.{}.tmp", tep::than(&tep::ten(f)), std::process::id()));
    ghi.truoc_khi_ghi(&tam);
    fs::write(&tam, nd).map_err(|_| LoiGhi::Loi(Loi::KhongChac("ghi file tạm")))?;
    ghi.truoc_khi_ghi(f);
    if let Err(e) = fs::rename(&tam, f) {
        let _ = fs::remove_file(&tam);
        return Err(if la_quyen(&e) {
            LoiGhi::Quyen
        } else {
            LoiGhi::Loi(Loi::KhongChac("thay file"))
        });
    }
    Ok(())
}

impl Nguon for NguonMay<'_> {
    type NhatKy = Tu;

    fn to_thon(&self) -> Kq<Nhom> {
        Ok(khai_bao::doc_to_thon(&self.d.thon))
    }

    fn thon_cu(&self) -> Kq<ThonCu> {
        Ok(khai_bao::doc_thon_cu(&self.d.thon))
    }

    fn quy_doi_to(&self) -> Kq<Option<V>> {
        self.c
            .quy_doi_to(Some(&self.dia_ban), Some(self.d.dia_ban.as_path()))
            .as_ref()
            .map(v_tu_j)
            .transpose()
    }

    fn so_ban_giao(&self) -> Kq<Option<HashSet<String>>> {
        let p = cau_hinh::ban_giao::duong_dan(&self.d.dir);
        if !p.exists() {
            return Ok(None);
        }
        let d = cau_hinh::ban_giao::doc(&p).map_err(tu_ch)?;
        Ok(Some(cau_hinh::ban_giao::theo_ma(&d).khoa().into_iter().collect()))
    }

    fn doc_nhat_ky(&self) -> Kq<Tu> {
        let nk = so_sach::quy_chu::doc_nhat_ky(&self.d.ban_do_nhat_ky).map_err(|e| match e {
            so_sach::Loi::Py(cau_hinh::Loi::GiaTri(c)) => Loi::GiaTri(c),
            _ => Loi::KhongChac("nhật ký quy chủ"),
        })?;
        let mn = so_sach::quy_chu::moi_nhat(&nk, None).map_err(|_| Loi::KhongChac("nhật ký quy chủ"))?;
        Ok(Tu(mn.into_iter().map(|(k, t)| (Cow::Owned(k), V::Tu(t))).collect()))
    }

    fn thua_buoc1(&self, nhat_ky: &Tu) -> Kq<Vec<PhienB1>> {
        let mut ra = Vec::new();
        for (tdp, _, _, f) in self.phien_buoc1()? {
            if let Some(t) = NguonMay::thua_phan_loai(&f, nhat_ky)? {
                ra.push((tdp, t));
            }
        }
        Ok(ra)
    }

    fn ho_so_ra_soat(&self) -> Kq<Vec<HoSo>> {
        gop_ho_so(&self.dong_ra_soat()?)
    }

    fn danh_sach_thon(&self) -> Kq<Vec<String>> {
        let thon = khai_bao::doc_thon(&self.d.thon);
        if !thon.is_empty() || !self.co_bao_cao() {
            return Ok(thon);
        }
        let so = self.mo_bao_cao()?;
        let ten: Vec<String> = so.cac_sheet().iter().map(|m| m.ten.clone()).collect();
        Ok(khop_sheet_tdp(&ten)?.0.into_iter().map(|(_, t)| t).collect())
    }
}

// ---------------------------------------------------------------- một lượt
/// `kiem_tinh_lai(nd, kq)`: (engine, lỗi, tổng) — None: LibreOffice không có
type KiemTL = (Option<String>, Vec<String>, Vec<(String, [G; 6])>);

fn tinh_lai(c: &CauHinh, nd: &[u8], tdp: &[String], in_ra: &mut dyn FnMut(&str)) -> Kq<KiemTL> {
    if find_libreoffice().is_none() {
        return Ok((None, Vec::new(), Vec::new()));
    }
    let tam = std::env::temp_dir().join(format!(
        "gtdd_bao_cao_ngay_{}_{}",
        std::process::id(),
        Local::now().timestamp_nanos_opt().unwrap_or(0)
    ));
    fs::create_dir_all(&tam).or_else(|_| kc("thư mục tạm"))?;
    let kq = (|| {
        let src = tam.join("kiem.xlsx");
        fs::write(&src, nd).or_else(|_| kc("ghi bản tính thử"))?;
        let ra = match bang_tinh::chuyen_libreoffice(c, &src, &tam.join("ra"), in_ra) {
            Ok(p) => p,
            Err(cau_hinh::Loi::Chay(cau)) => return Ok((None, vec![cau], Vec::new())),
            Err(_) => return kc("LibreOffice lỗi lạ"),
        };
        let b = fs::read(&ra).or_else(|_| kc("đọc bản tính thử"))?;
        let mut so = So::mo(&b[..]).or_else(|_| kc("mở bản tính thử"))?;
        let m = bang_xlsx::mo_hinh(&mut so, true)?;
        let k = bao_cao_ngay::kiem_tinh_lai(&m, tdp)?;
        Ok((Some("libreoffice".to_string()), k.loi, k.tong))
    })();
    let _ = fs::remove_dir_all(&tam);
    kq
}

/// Giá trị ô cho JSON (json.dumps không default)
fn j_gia_tri(v: &G) -> Kq<J> {
    Ok(match v {
        G::Rong => J::Rong,
        G::Chu(s) => J::Chu(s.clone()),
        G::Nguyen(n) => J::Nguyen(*n),
        G::Thuc(f) => J::Thuc(*f),
        G::Dung(b) => J::Dung(*b),
        G::Gio(_) | G::Khac { .. } => return kc("ô ngày giờ trong kết quả tính thử"),
    })
}

/// `ten_may()` của quy_chu: GTDD_MAY, COMPUTERNAME, tên máy hệ điều hành (`platform.node()`), "may"
fn ten_may() -> String {
    Some(cau_hinh::ban_giao::ten_may())
        .filter(|t| !t.is_empty())
        .unwrap_or_else(|| "may".to_string())
}

/// `chay(ng, …)` → mã thoát; ValueError / PermissionError để `_chay_may` báo
fn chay_mot(c: &CauHinh, ng: &NguonMay, tinh: bool, in_ra: &mut dyn FnMut(&str), ghi: &mut SoGhi) -> Result<u8, LoiGhi> {
    let cau = CauMay(c);
    let ngay = {
        let h = Local::now().date_naive();
        Ngay::moi(
            i64::from(chrono::Datelike::year(&h)),
            i64::from(chrono::Datelike::month(&h)),
            i64::from(chrono::Datelike::day(&h)),
        )
        .ok_or(Loi::KhongChac("ngày hôm nay"))?
    };
    if !ng.co_bao_cao() {
        let thon = ng.danh_sach_thon()?;
        if thon.is_empty() {
            in_ra(&format!(
                "{ERR} Chưa có thôn / TDP nào trong thon.json của địa bàn — {} rồi chạy lại",
                c.cau_khai_dia_ban("thon")
            ));
            return Ok(1);
        }
        let mut m = tao_mau(&c.ten_co_dau(&ng.dia_ban, None).1, &thon, c.cap_xa(&ng.dia_ban), "", &cau)?;
        dung_sheet_dia_ban(&mut m, &thon, &ng.to_thon()?, &ng.thon_cu()?, ng.quy_doi_to()?.as_ref())?;
        let mut so = So::moi("Sheet").map_err(|_| Loi::KhongChac("sổ mới"))?;
        bang_xlsx::ap(&mut so, &m.lay_sua())?;
        if let Some(d) = ng.tep().parent() {
            ghi.tao_thu_muc(d).map_err(|_| Loi::KhongChac("thư mục báo cáo"))?;
        }
        ng.luu(so, ghi)?;
        in_ra(&format!(
            "{OK} Đã tạo {} theo mẫu: {} thôn / TDP ({})",
            ng.mo_ta(),
            thon.len(),
            thon.join(", ")
        ));
    }
    let cac_sheet: Vec<String> = ng.mo_bao_cao()?.cac_sheet().iter().map(|m| m.ten.clone()).collect();
    let sl = so_lieu_hien_tai(ng, &cac_sheet, &cau)?;
    if sl.tdp.is_empty() {
        let dau: Vec<&str> = sl.bo_qua.iter().take(5).map(String::as_str).collect();
        in_ra(&format!(
            "{ERR} Chưa thôn nào có thửa Bước 1 hay hồ sơ đã thu (sheet: {}{})",
            dau.join(", "),
            if sl.bo_qua.len() > 5 { "…" } else { "" }
        ));
        for cb in &sl.canh_bao {
            in_ra(&format!("{WARN} {cb}"));
        }
        return Ok(1);
    }
    let tu_dem_cu = ng.tu_dem_cu()?;
    let mut m: Mh = bang_xlsx::mo_hinh(&mut ng.mo_bao_cao()?, false)?;
    sheet_tong(&m)?;
    let kq = dien_bao_cao(&mut m, ngay, &sl.tdp, tu_dem_cu.as_ref(), Some(&sl.phan_khai))?;
    let mut canh_bao = sl.canh_bao.clone();
    canh_bao.extend(kq.canh_bao.iter().cloned());
    dung_sheet_dia_ban(
        &mut m,
        &ng.danh_sach_thon()?,
        &ng.to_thon()?,
        &ng.thon_cu()?,
        ng.quy_doi_to()?.as_ref(),
    )?;
    dung_sheet_luu_y(&mut m, ngay, &sl.phan_khai, &sl.bo_qua, &cau)?;
    let mut so = ng.mo_bao_cao()?;
    bang_xlsx::ap(&mut so, &m.lay_sua())?;
    let nd = ng.luu(so, ghi)?;
    let tdp: Vec<String> = kq.tdp.iter().map(|(t, _, _)| t.clone()).collect();
    let kiem = if tinh { Some(tinh_lai(c, &nd, &tdp, in_ra)?) } else { None };
    // bao_cao_ngay.json: {'phien_ban', 'luc', 'may', 'email', **kq}
    let J::Tu(mut tom) = j_tu_ca(&cua::kq_dien_json(&kq))? else {
        return Err(Loi::KhongChac("kết quả điền").into());
    };
    let mut tt = JTu::default();
    tt.dat("phien_ban", J::Nguyen(PHIEN_BAN));
    tt.dat("luc", J::Chu(Local::now().format("%Y-%m-%dT%H:%M:%S").to_string()));
    tt.dat("may", J::Chu(ten_may()));
    tt.dat("email", J::Chu(std::env::var("GTDD_NGUOI").unwrap_or_default()));
    tom.dat("canh_bao", J::Ds(canh_bao.iter().map(|s| J::Chu(s.clone())).collect()));
    tom.dat("bo_qua", J::Ds(sl.bo_qua.iter().map(|s| J::Chu(s.clone())).collect()));
    tom.dat("phan_khai", j_tu_ca(&cua::thong_ke_json(&sl.phan_khai))?);
    tom.dat(
        "tinh_lai",
        match &kiem {
            None => J::Rong,
            Some((engine, loi, tong)) => {
                let mut t = JTu::default();
                t.dat("engine", engine.clone().map_or(J::Rong, J::Chu));
                t.dat("loi", J::Ds(loi.iter().map(|s| J::Chu(s.clone())).collect()));
                let mut tg = JTu::default();
                for (ten, g) in tong {
                    let mut x = JTu::default();
                    for (k, v) in ["tong", "thu_gcn", "hoan_gcn", "thu_don", "hoan_don", "con"].iter().zip(g) {
                        x.dat(k, j_gia_tri(v)?);
                    }
                    tg.dat(ten, J::Tu(x));
                }
                t.dat("tong", J::Tu(tg));
                J::Tu(t)
            }
        },
    );
    tt.0.extend(tom.0);
    let chu = cj::ghi(&J::Tu(tt), Some(1), false);
    ghi_tep(&ng.d.bao_cao_ngay_dir.join(TEN_TOM_TAT), chu.as_bytes(), ghi)?;
    for (ten, r, doi) in &kq.tdp {
        let tong = |k: &str| r.loai.iter().map(|o| o.may(k)).sum::<i64>();
        let mut bg = String::new();
        if r.loai.iter().all(|o| o.giao_gcn.is_some()) {
            let gcn: i64 = r.loai.iter().filter_map(|o| o.giao_gcn).sum();
            let don: i64 = r.loai.iter().filter_map(|o| o.giao_don).sum();
            bg = format!(", đã bàn giao VPĐK (sổ bàn giao) GCN {gcn}, đơn {don}");
        }
        let i_ngoai = LOAI_DAT.iter().position(|(m, _)| *m == MA_NGOAI).unwrap_or(LOAI_DAT.len() - 1);
        if let Some(o) = r.loai.get(i_ngoai)
            && (o.thu_gcn != 0 || o.thu_don != 0)
        {
            bg += &format!(", trong đó chưa khớp danh sách phân khai GCN {}, đơn {}", o.thu_gcn, o.thu_don);
        }
        let cot: Vec<String> = COT_MAY
            .iter()
            .filter(|(k, _)| *k != "tong")
            .map(|(k, _)| format!("{} {}", TEN_COT.iter().find(|(x, _)| x == k).map_or("", |x| x.1), tong(k)))
            .collect();
        in_ra(&format!(
            "{OK} {ten}: {} thửa — {}{bg}{}",
            tong("tong"),
            cot.join(", "),
            if *doi > 0 {
                format!(" ({doi} dòng đổi)")
            } else {
                " (không đổi)".to_string()
            }
        ));
    }
    if !sl.bo_qua.is_empty() {
        in_ra(&format!("   Chưa có thửa Bước 1 lẫn hồ sơ, giữ nguyên: {}", sl.bo_qua.join(", ")));
    }
    for cb in &canh_bao {
        in_ra(&format!("{WARN} {cb}"));
    }
    let iso = ngay.iso();
    let dmy = format!(
        "{}/{}/{}",
        iso.get(8..10).unwrap_or(""),
        iso.get(5..7).unwrap_or(""),
        iso.get(..4).unwrap_or("")
    );
    in_ra(&format!("{OK} Đã ghi {} (ngày {dmy})", ng.mo_ta()));
    let mut ma = 0;
    if let Some((engine, loi, tong)) = &kiem {
        if engine.is_none() {
            in_ra(&format!(
                "{WARN} Không tính thử công thức: {}",
                loi.first()
                    .map_or("máy không có LibreOffice (Excel tự tính khi mở)", String::as_str)
            ));
        } else if !loi.is_empty() {
            ma = 1;
            let dau: Vec<&str> = loi.iter().take(5).map(String::as_str).collect();
            in_ra(&format!("{ERR} Công thức lỗi sau khi điền: {}", dau.join("; ")));
        } else {
            in_ra(&format!("{OK} Công thức tính được (LibreOffice). {SHEET_TONG}:"));
            for (t, s) in tong {
                if tdp.contains(t) {
                    in_ra(&format!(
                        "   {t}: tổng phân khai {}, thu thập GCN {}, hoàn thiện Biểu 01 {}, thu thập đơn {}, hoàn thiện đơn {}, còn phải làm {}",
                        s[0].chu(),
                        s[1].chu(),
                        s[2].chu(),
                        s[3].chu(),
                        s[4].chu(),
                        s[5].chu()
                    ));
                }
            }
        }
    }
    Ok(ma)
}

/// Lệnh con: `main()` của script (trừ lịch)
pub fn chay(c: &mut CauHinh, g: &Ts) -> cau_hinh::Kq<u8> {
    if g.co("--lich") || g.co("--cai-lich") || g.co("--go-lich") {
        return nhuong::ket("bao-cao-ngay", nhuong::nhuong("lịch (Task Scheduler)"));
    }
    let dd = c.ap_dung_dia_ban(g.lay("--dia-ban"), None)?;
    let dia_ban = c.dia_ban.clone().unwrap_or_default();
    let ng = NguonMay {
        c,
        d: cua_dia_ban(&c.goc_du_lieu, &dia_ban).unwrap_or(dd),
        dia_ban: dia_ban.clone(),
    };
    let ra = RefCell::new(String::new());
    let mut in_ra = |s: &str| {
        let mut r = ra.borrow_mut();
        r.push_str(s);
        r.push('\n');
    };
    let mut ghi = SoGhi::default();
    let kq = chay_mot(c, &ng, !g.co("--khong-tinh-lai"), &mut in_ra, &mut ghi);
    let ma = match kq {
        Ok(ma) => ma,
        Err(LoiGhi::Quyen) => {
            in_ra(&format!(
                "{ERR} {dia_ban}: không ghi được file báo cáo — đang mở trong Excel? Đóng rồi chạy lại"
            ));
            1
        }
        Err(LoiGhi::Loi(Loi::GiaTri(cau))) => {
            in_ra(&format!("{ERR} {dia_ban}: {cau}"));
            1
        }
        Err(LoiGhi::Loi(Loi::KhongChac(l))) => {
            ghi.hoan_tac();
            return nhuong::ket("bao-cao-ngay", nhuong::nhuong(l.to_string()));
        }
    };
    let mut o = io::stdout().lock();
    let _ = o.write_all(ra.borrow().as_bytes());
    let _ = o.flush();
    Ok(ma)
}
