//! `banin thong-bao`: Thông báo kết quả đăng ký đất đai của Bước 5 --thong-bao — `scripts/thong_bao_kq.py` `xuat(rows, bao_cao, ngay,
//! so_dau)`: cùng dòng in, cùng file Word (từng phần XML), cùng sổ số `thong_bao/so_thong_bao.json`, cùng tóm tắt cho `_kiem.json`.
//!
//! Script Python không có điểm vào dòng lệnh (Bước 5 gọi hàm), nên dòng BIEU 01 vào qua file JSON (`--dong`, ngày dạng
//! `{"$ngay": "YYYY-MM-DD"}`) và tóm tắt ra file JSON (`--tom-tat`: `{"co_tep": bool, "tom_tat": {…}}`); `thong_bao_kq.xuat` gọi lệnh
//! này khi `BANIN_LENH_RUST` bật `thong-bao`.
//!
//! Mã thoát 0; tham số sai 2; lỗi 1; [`MA_NHUONG`] khi gặp chỗ bản Rust chưa chắc làm trùng (`Loi::KhongChac` của crate `don`, sổ / đơn /
//! danh sách Bước 1 đọc không được, file Word không ghi được…) — lúc đó chưa in, chưa ghi gì, bản Python làm lại từ đầu. Mọi dòng in ra
//! sau khi đã ghi xong file.

use std::cell::RefCell;
use std::collections::HashMap;
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};

use cau_hinh::duong_dan::CuaDiaBan;
use cau_hinh::json::{self as cj, J};
use cau_hinh::{CauHinh, Kq, Loi, tep};
use chrono::{Datelike, Local};
use don::don_word::kinh_gui_trong_mau;
use don::so_tb::{self, Tra};
use don::{DauVao, MacDinh, TaiLieu};
use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use loi::{quy_tac, to};

use crate::tham_so::{DIA_BAN, GiaTri, Kieu, Lenh, ThamSo, mot};
use crate::tra_buoc_1;

/// Mã thoát "nhường bản Python" (EX_TEMPFAIL; script Python không thoát mã này).
pub const MA_NHUONG: u8 = 75;
/// File (tùy chọn) nhận thêm một dòng `thong-bao\t<lý do>` mỗi lần nhường; lý do không mang giá trị ô.
pub const BIEN_GHI: &str = "BANIN_LENH_NHUONG";
/// thong_bao_kq.FILE_SO
const FILE_SO: &str = "so_thong_bao.json";
/// config.DIA_DANH_KY: địa danh khi chưa chọn địa bàn
const DIA_DANH_KY: &str = "Việt Yên";
const DAU: &str = "\n[7] Thông báo kết quả đăng ký đất đai (hồ sơ đơn ĐKĐĐ chưa có GCN)...";

const fn buoc(t: ThamSo) -> ThamSo {
    ThamSo { bat_buoc: true, ..t }
}

pub fn lenh() -> Lenh {
    Lenh {
        ten: "thong-bao",
        mo_ta: "Thông báo kết quả đăng ký đất đai cho hồ sơ đơn ĐKĐĐ của báo cáo Bước 5 (thong_bao_kq.xuat)",
        tham_so: vec![
            buoc(mot(
                &["--dong"],
                Kieu::Mot,
                "DONG",
                "File JSON các dòng BIEU 01 theo thứ tự STT (ngày: {\"$ngay\": \"YYYY-MM-DD\"})",
            )),
            buoc(mot(
                &["--bao-cao"],
                Kieu::Mot,
                "BAO_CAO",
                "File báo cáo vừa xuất; file Word ThongBao_KetQua_<…>.docx ghi cạnh nó",
            )),
            mot(
                &["--tb-ngay"],
                Kieu::Mot,
                "YYYY-MM-DD",
                "Ngày ký thông báo cấp số mới (mặc định hôm nay)",
            ),
            mot(
                &["--tb-so-dau"],
                Kieu::SoNguyen,
                "N",
                "Số thông báo bắt đầu (mặc định số lớn nhất đã cấp trong năm + 1)",
            ),
            mot(&["--tom-tat"], Kieu::Mot, "TOM_TAT", "File JSON nhận tóm tắt cho _kiem.json"),
            DIA_BAN,
        ],
    }
}

/// Câu `parser.error`; '' là được.
pub fn kiem_tham_so(ts: &GiaTri) -> String {
    match ts.lay("--tb-ngay") {
        Some(s) if ngay_iso(s).is_none() => "argument --tb-ngay: ngày phải dạng YYYY-MM-DD".to_string(),
        _ => String::new(),
    }
}

fn ngay_iso(s: &str) -> Option<Ngay> {
    so_tb::ngay_iso(s).ok().flatten()
}

/// Dừng giữa chừng: lỗi như bản Python, hay nhường bản Python.
#[derive(Debug)]
pub enum Ngung {
    Loi(Loi),
    Nhuong(&'static str),
}

impl From<Loi> for Ngung {
    fn from(e: Loi) -> Ngung {
        Ngung::Loi(e)
    }
}

impl From<loi::Loi> for Ngung {
    fn from(e: loi::Loi) -> Ngung {
        match e {
            loi::Loi::KhongChac(l) => Ngung::Nhuong(l),
            loi::Loi::GiaTri(_) => Ngung::Nhuong("ValueError ngoài chỗ bản Python bắt"),
        }
    }
}

type KqN<T> = Result<T, Ngung>;

/// Kết quả của `xuat`: dòng in (đã ghi xong file), đường dẫn file Word (None: không có), tóm tắt cho _kiem.json.
pub struct KetQua {
    pub dong: Vec<String>,
    pub tep: Option<PathBuf>,
    pub tom_tat: Tu,
}

fn hom_nay() -> KqN<Ngay> {
    let d = Local::now().date_naive();
    Ngay::moi(i64::from(d.year()), i64::from(d.month()), i64::from(d.day())).ok_or(Ngung::Nhuong("ngày hôm nay lạ"))
}

/// `don_word.kinh_gui_tu(xa_moi)`
fn kinh_gui_tu(xa_moi: &str) -> String {
    let (cap, ten) = xa_moi.split_once(' ').unwrap_or((xa_moi, ""));
    if ten.is_empty() {
        String::new()
    } else {
        format!("Ủy ban nhân dân {} {ten}", cap.to_lowercase())
    }
}

/// `don_dang_ky.kinh_gui_mac_dinh()`: theo xã mới của địa chỉ 2 cấp, không có thì chữ sau "Kính gửi:" của mẫu đất ở.
fn kinh_gui(c: &CauHinh) -> KqN<String> {
    let xa = c.dia_chi_2_cap(None, None).and_then(|j| j.lay("xa_moi").cloned());
    let s = match xa {
        None | Some(J::Rong | J::Dung(false) | J::Nguyen(0)) => String::new(),
        Some(J::Chu(s)) => kinh_gui_tu(&s),
        Some(_) => return Err(Ngung::Nhuong("xa_moi không phải chuỗi")),
    };
    if !s.is_empty() {
        return Ok(s);
    }
    let b = match fs::read(c.duong_chung().word_dat_o) {
        Ok(b) => b,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(String::new()),
        Err(_) => return Err(Ngung::Nhuong("không đọc được mẫu đơn đất ở")),
    };
    Ok(kinh_gui_trong_mau(&TaiLieu::doc(&b)?)?)
}

/// `config.ten_co_dau(DIA_BAN)[1]` / `DIA_DANH_KY`
fn dia_danh(c: &CauHinh) -> String {
    match &c.dia_ban {
        Some(db) => c.ten_co_dau(db, None).1,
        None => DIA_DANH_KY.to_string(),
    }
}

/// Nội dung các `<NHAP_DON_DIR>/*/*/don.json` theo thứ tự `sorted(glob)`; file đọc không được thì bỏ như bản Python.
fn cac_don(goc: &Path) -> KqN<Vec<String>> {
    let thu_muc = |p: &Path| -> Vec<PathBuf> {
        let ds = fs::read_dir(p).map(|r| r.filter_map(|x| x.ok().map(|x| x.path())).collect::<Vec<_>>());
        ds.unwrap_or_default().into_iter().filter(|x| x.is_dir()).collect()
    };
    let mut tep_don: Vec<PathBuf> = Vec::new();
    for a in thu_muc(goc) {
        tep_don.extend(thu_muc(&a).into_iter().map(|b| b.join("don.json")).filter(|f| f.exists()));
    }
    tep_don.sort_by_cached_key(|x| tep::khoa_sap(x));
    Ok(tep_don.iter().filter_map(|f| fs::read_to_string(f).ok()).collect())
}

/// V → giá trị JSON để ghi như json.dumps.
fn sang_j(v: &V) -> KqN<J> {
    Ok(match v.that() {
        V::Rong => J::Rong,
        V::Dung(b) => J::Dung(*b),
        V::So(n) => J::Nguyen(*n),
        V::Thuc(x) => J::Thuc(*x),
        V::Chu(s) => J::Chu(s.clone()),
        V::Ds(d) | V::Bo(d) => J::Ds(d.iter().map(sang_j).collect::<KqN<_>>()?),
        V::Tu(t) => J::Tu(cj::Tu(
            t.0.iter().map(|(k, x)| Ok((k.to_string(), sang_j(x)?))).collect::<KqN<_>>()?,
        )),
        V::Ngay(_) | V::Chung(_) => return Err(Ngung::Nhuong("giá trị ngày trong sổ / tóm tắt")),
    })
}

/// `{"$ngay": "YYYY-MM-DD"}` → ngày, ở mọi tầng.
fn giai_ngay(v: V) -> KqN<V> {
    Ok(match v {
        V::Tu(t) if t.0.len() == 1 && t.0.first().is_some_and(|x| x.0 == "$ngay") => match t.0.into_iter().next() {
            Some((_, V::Chu(s))) => V::Ngay(ngay_iso(&s).ok_or(Ngung::Nhuong("ngày trong dòng lạ"))?),
            _ => return Err(Ngung::Nhuong("ngày trong dòng lạ")),
        },
        V::Tu(t) => V::Tu(Tu(t.0.into_iter().map(|(k, x)| Ok((k, giai_ngay(x)?))).collect::<KqN<_>>()?)),
        V::Ds(d) => V::Ds(d.into_iter().map(giai_ngay).collect::<KqN<_>>()?),
        v => v,
    })
}

/// Nội dung file `--dong` → các dòng.
pub fn doc_dong(s: &str) -> KqN<Vec<Tu>> {
    let Some(V::Ds(ds)) = don::json::doc(s)? else {
        return Err(Ngung::Nhuong("file dòng không phải danh sách JSON"));
    };
    ds.into_iter()
        .map(|x| match giai_ngay(x)? {
            V::Tu(t) => Ok(t),
            _ => Err(Ngung::Nhuong("dòng không phải dict")),
        })
        .collect()
}

/// `type(e).__name__` gần đúng của lỗi ghi file (chỉ dùng ở câu cảnh báo không ghi được sổ).
fn ten_loi(e: &Loi) -> &'static str {
    match e {
        Loi::Tep(_, e) if e.kind() == std::io::ErrorKind::PermissionDenied => "PermissionError",
        Loi::Tep(_, e) if e.kind() == std::io::ErrorKind::NotFound => "FileNotFoundError",
        _ => "OSError",
    }
}

fn khong_co_don(dong: Vec<String>) -> KetQua {
    let mut dong = dong;
    dong.push("   - báo cáo không có hồ sơ đơn ĐKĐĐ — không có thông báo (hồ sơ đã có GCN không cần thông báo kết quả đăng ký)".into());
    let mut tom_tat = Tu::default();
    tom_tat.dat("ho_so", 0);
    KetQua { dong, tep: None, tom_tat }
}

/// `thong_bao_kq.xuat(rows, bao_cao, ngay, so_dau)` với địa bàn đang chọn của `c`: ghi file Word + sổ số, trả dòng in và tóm tắt.
pub fn xuat(c: &CauHinh, rows: &[Tu], bao_cao: &Path, ngay: Option<Ngay>, so_dau: Option<i64>) -> KqN<KetQua> {
    let mut dong = vec![DAU.to_string()];
    let ngay = match ngay {
        Some(n) => n,
        None => hom_nay()?,
    };
    let mut co_don = false;
    for r in rows {
        co_don |= quy_tac::la_dong_ddk(r)?;
    }
    if !co_don {
        return Ok(khong_co_don(dong));
    }
    let dd: CuaDiaBan = c.can_dia_ban()?;
    let so_path = dd.dir.join("thong_bao").join(FILE_SO);
    let van_ban = if so_path.exists() {
        Some(fs::read_to_string(&so_path).map_err(|_| Ngung::Nhuong("không đọc được sổ số"))?)
    } else {
        None
    };
    let so_ds = match so_tb::doc_so(FILE_SO, van_ban.as_deref()) {
        Ok(s) => s,
        Err(loi::Loi::GiaTri(e)) => {
            dong.push(format!("   ⚠ {e}; báo cáo vẫn đã ghi"));
            let mut tom_tat = Tu::default();
            tom_tat.dat("loi", e);
            return Ok(KetQua { dong, tep: None, tom_tat });
        }
        Err(e) => return Err(e.into()),
    };
    let don = cac_don(&dd.nhap_don)?;
    let da_luu = so_tb::don_da_luu(don.iter().map(String::as_str))?;
    let md = MacDinh {
        kinh_gui: kinh_gui(c)?,
        dia_danh: dia_danh(c),
        hom_nay: hom_nay()?,
    };
    let bang: RefCell<Option<HashMap<String, String>>> = RefCell::new(None);
    let tra = |to_: &str, thua: &str| -> loi::Kq<String> {
        let mut b = bang.borrow_mut();
        if b.is_none() {
            *b = Some(tra_buoc_1::doc(&dd).map_err(loi::Loi::KhongChac)?);
        }
        Ok(b.as_ref()
            .and_then(|m| m.get(&to::make_key(to_, thua)))
            .cloned()
            .unwrap_or_default())
    };
    let ten_bc = bao_cao.to_string_lossy();
    let luc = Local::now().format("%Y-%m-%dT%H:%M:%S").to_string();
    let x = don::xuat(&DauVao {
        rows,
        bao_cao: &ten_bc,
        so_ds: &so_ds,
        da_luu: &da_luu,
        ngay,
        so_dau,
        tra: &tra as Tra,
        luc: &luc,
        md: &md,
    })?;
    let mut tep_ra = None;
    if let Some((ten, tl)) = &x.tep {
        let out = bao_cao.parent().unwrap_or(Path::new("")).join(ten);
        tep::ghi_byte(&out, &tl.ghi()?).map_err(|_| Ngung::Nhuong("không ghi được file Word"))?;
        if !x.cap.is_empty() {
            let cap = so_ds
                .iter()
                .chain(&x.cap)
                .map(|c| sang_j(&V::Tu(c.clone())))
                .collect::<KqN<Vec<_>>>()?;
            let noi_dung = J::Tu(cj::Tu(vec![("cap".to_string(), J::Ds(cap))]));
            if let Err(e) = tep::ghi_json(&so_path, &noi_dung, 1) {
                dong.push(format!(
                    "   ⚠ Không ghi được sổ số {FILE_SO} ({}: {e}) — lần xuất sau có thể cấp lại các số này",
                    ten_loi(&e)
                ));
            }
        }
        tep_ra = Some(out);
    }
    dong.extend(x.dong);
    Ok(KetQua {
        dong,
        tep: tep_ra,
        tom_tat: x.tom_tat,
    })
}

/// Ghi lý do nhường vào file của [`BIEN_GHI`] (nếu đặt); lỗi ghi thì bỏ qua.
fn ghi_ly_do(ly_do: &str) {
    let Some(f) = std::env::var_os(BIEN_GHI).filter(|t| !t.is_empty()) else {
        return;
    };
    if let Ok(mut f) = fs::OpenOptions::new().create(true).append(true).open(f) {
        let _ = writeln!(f, "thong-bao\t{}", ly_do.replace(['\n', '\t'], " "));
    }
}

fn chay_that(c: &mut CauHinh, ts: &GiaTri) -> KqN<u8> {
    if let Some(db) = ts.lay("--dia-ban").filter(|d| !d.is_empty()) {
        c.dat_dia_ban(Some(db))?;
    }
    let f_dong = Path::new(ts.lay("--dong").unwrap_or_default());
    let s = fs::read_to_string(f_dong).map_err(|_| Ngung::Nhuong("không đọc được file dòng"))?;
    let rows = doc_dong(&s)?;
    let so_dau = match ts.lay("--tb-so-dau") {
        Some(n) => Some(loi::py::cat(n).parse::<i64>().map_err(|_| Ngung::Nhuong("--tb-so-dau ngoài i64"))?),
        None => None,
    };
    let kq = xuat(
        c,
        &rows,
        Path::new(ts.lay("--bao-cao").unwrap_or_default()),
        ts.lay("--tb-ngay").and_then(ngay_iso),
        so_dau,
    )?;
    if let Some(f) = ts.lay("--tom-tat").filter(|f| !f.is_empty()) {
        let mut j = cj::Tu::default();
        j.0.push(("co_tep".into(), J::Dung(kq.tep.is_some())));
        j.0.push(("tom_tat".into(), sang_j(&V::Tu(kq.tom_tat))?));
        tep::ghi_byte(Path::new(f), cj::ghi(&J::Tu(j), None, false).as_bytes())?;
    }
    let mut ra = std::io::stdout().lock();
    for d in &kq.dong {
        writeln!(ra, "{d}").map_err(|e| Loi::Tep(PathBuf::from("<stdout>"), e))?;
    }
    Ok(0)
}

pub fn chay(c: &mut CauHinh, ts: &GiaTri) -> Kq<u8> {
    match chay_that(c, ts) {
        Ok(m) => Ok(m),
        Err(Ngung::Loi(e)) => Err(e),
        Err(Ngung::Nhuong(l)) => {
            ghi_ly_do(l);
            Ok(MA_NHUONG)
        }
    }
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn kinh_gui_theo_xa_moi() {
        assert_eq!(kinh_gui_tu("Xã Cẩm Lý"), "Ủy ban nhân dân xã Cẩm Lý");
        assert_eq!(kinh_gui_tu("Phường"), "");
        assert_eq!(kinh_gui_tu(""), "");
    }

    #[test]
    fn dong_ngay_sai_thi_nhuong() {
        assert!(doc_dong(r#"[{"J": {"$ngay": "2001-02-03"}, "K": [{"$ngay": "2001-02-30"}]}]"#).is_err());
        assert!(doc_dong(r#"[{"J": {"$ngay": 5}}]"#).is_err());
    }

    #[test]
    fn dong_hop_le() {
        let ds = doc_dong(r#"[{"J": {"$ngay": "2001-02-03"}, "A": 1, "B": [1.5, null]}]"#)
            .ok()
            .unwrap_or_default();
        assert_eq!(ds.len(), 1);
        assert!(matches!(
            ds.first().and_then(|t| t.lay("J")),
            Some(V::Ngay(Ngay {
                nam: 2001,
                thang: 2,
                ngay: 3
            }))
        ));
        assert!(doc_dong("{}").is_err() && doc_dong("[1]").is_err() && doc_dong("[{\"a\": NaN}]").is_err());
    }

    #[test]
    fn sang_json_giu_thu_tu() {
        let mut t = Tu::default();
        t.dat("b", 1);
        t.dat("a", V::Ds(vec![V::Thuc(1.0), V::Rong, V::from("x")]));
        let j = sang_j(&V::Tu(t)).ok().unwrap_or_default();
        assert_eq!(
            cj::ghi(&j, Some(1), false),
            "{\n \"b\": 1,\n \"a\": [\n  1.0,\n  null,\n  \"x\"\n ]\n}"
        );
    }
}
