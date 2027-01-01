//! `banin day-len <tỉnh>/<xã> --may-chu <địa chỉ> …` = `python -m trung_tam.day_len` (máy quản trị đẩy dữ liệu của một địa bàn lên
//! máy chủ trung tâm qua `/api/v1/nhap/…`): cùng tham số, cùng thứ tự đẩy, cùng yêu cầu HTTP (đường, thân JSON, tệp — chỉ tải tệp máy
//! chủ chưa có theo sha256), cùng dòng in và mã thoát (1 khi có mục không đẩy được).
//!
//! Nhường bản Python (mã 75, chưa in / gửi gì): đọc HẾT dữ liệu trên máy trước khi gửi yêu cầu đầu tiên — tham số viết khác dạng đủ,
//! `--keo-ra-soat` / `--keo-khai-bao` (ghi file của máy này) / `--kiem-nham-so-thua` (dry-run chỉ đọc máy này, #1115: để bản Python),
//! máy chủ https ngoài Windows, ô / file / JSON bản Rust chưa chắc
//! đọc trùng (Excel đổi kiểu, PDF lạ, ngày dạng tuần…) thì nhường. Chỉ phần kéo quy chủ về (ghi nhật ký, file phân loại) xảy ra giữa
//! lượt: gặp dạng chưa chắc ở đó thì in một dòng ra stderr rồi thoát 75 — lớp bọc chạy lại cả lượt bằng Python (đẩy lại không tạo trùng).

mod ban_do;
mod doc;
pub mod gui;
mod tham_so;

use std::path::{Path, PathBuf};

use cau_hinh::duong_dan::{CuaDiaBan, cua_dia_ban};
use cau_hinh::json::{J, Tu};
use cau_hinh::{CauHinh, tep};

use crate::nhuong::{MA_NHUONG, ghi_ly_do};
use doc::ThuTu;
use gui::{Gui, KhongDayDuoc, Than};
use tham_so::ThamSo;

const LO_HO_SO: usize = 50;
const LO_DON: usize = 100;
const LO_BAM: usize = 1000;
const LO_CAY: usize = 2000;
const LUU_TRU: &str = "_luu_tru_may/";
const BO_GOC: [&str; 2] = ["sao_luu", "raw"];
const LO_TO_BYTE: usize = 16 * 1024 * 1024;
const NHIEU_TO_TOI_DA: usize = 40;
const BIEN_PHIEN: &str = "TRUNG_TAM_PHIEN";

/// Dừng lượt.
#[derive(Debug)]
pub enum Dung {
    /// nhường bản Python
    Nhuong(String),
    /// ngoại lệ Python không bắt: dòng cuối traceback, mã 1
    Vo(String),
    /// SystemExit(câu): câu ra stderr, mã 1
    Thoat(String),
}

pub type Kq<T> = Result<T, Dung>;

fn nhuong<T>(ly_do: impl Into<String>) -> Kq<T> {
    Err(Dung::Nhuong(ly_do.into()))
}

/// KeyError của `kq[k]`
fn thieu_khoa(k: &str) -> Dung {
    Dung::Vo(format!("KeyError: {}", cau_hinh::json::repr_chu(k)))
}

/// `kq[k]`: dict thiếu khóa → KeyError; phản hồi không phải dict → TypeError như Python.
fn lay<'a>(v: &'a J, k: &str) -> Kq<&'a J> {
    let kieu = match v {
        J::Tu(_) => return v.lay(k).ok_or_else(|| thieu_khoa(k)),
        J::Ds(_) => return Err(Dung::Vo("TypeError: list indices must be integers or slices, not str".to_string())),
        J::Chu(_) => return Err(Dung::Vo("TypeError: string indices must be integers, not 'str'".to_string())),
        J::Rong => "NoneType",
        J::Dung(_) => "bool",
        J::Nguyen(_) | J::Lon(_) => "int",
        J::Thuc(_) => "float",
    };
    Err(Dung::Vo(format!("TypeError: '{kieu}' object is not subscriptable")))
}

/// `kq[k]` cộng dồn được (số nguyên)
fn so(v: &J, k: &str) -> Kq<i64> {
    match lay(v, k)? {
        J::Nguyen(n) => Ok(*n),
        J::Dung(b) => Ok(i64::from(*b)),
        _ => Err(Dung::Vo("TypeError: unsupported operand type(s) for +=".to_string())),
    }
}

/// `len(x)` của danh sách trong phản hồi
fn dai(v: &J) -> Kq<usize> {
    match v {
        J::Ds(d) => Ok(d.len()),
        J::Tu(t) => Ok(t.0.len()),
        J::Chu(s) => Ok(s.chars().count()),
        _ => Err(Dung::Vo("TypeError: object has no len()".to_string())),
    }
}

/// `for x in kq.get(k) or []`
fn cac<'a>(v: &'a J, k: &str) -> Kq<&'a [J]> {
    match v.lay(k).filter(|x| x.co()) {
        None => Ok(&[]),
        Some(J::Ds(d)) => Ok(d),
        Some(_) => Err(Dung::Vo("TypeError: phản hồi không phải danh sách".to_string())),
    }
}

/// Chữ in của một giá trị (`str(v)`)
fn s(v: &J) -> String {
    v.str()
}

fn json(v: J) -> Than {
    // dữ liệu đã kiểm số NaN lúc đọc; phản hồi máy chủ không có NaN
    Than::Json(gui::gon(&v).unwrap_or_default())
}

fn tu(cac: Vec<(&str, J)>) -> J {
    J::Tu(Tu(cac.into_iter().map(|(k, v)| (k.to_string(), v)).collect()))
}

/// Một lượt đẩy: máy khách, các mục không đẩy được.
struct Luot<'a> {
    gui: &'a mut dyn Gui,
    hong: Vec<(String, String)>,
}

impl Luot<'_> {
    fn in_ra(&self, s: &str) {
        println!("{s}");
    }

    fn hong(&mut self, muc: &str, cau: &str) {
        self.hong.push((muc.to_string(), cau.to_string()));
    }

    /// `thu(muc, lambda: gui(…))`
    fn thu(&mut self, muc: &str, method: &str, duong: &str, than: Than) -> Option<J> {
        match self.gui.gui(method, duong, than) {
            Ok(v) => Some(v),
            Err(KhongDayDuoc(c)) => {
                self.hong(muc, &c);
                self.in_ra(&format!("✗ {muc}: {c}"));
                None
            }
        }
    }

    /// `tai_tep_thieu(gui, bam_cua, nhan, thu)` → (số tệp đã tải, số byte, có lỗi)
    fn tai_tep_thieu(&mut self, bam_cua: &ThuTu<PathBuf>, nhan: &str) -> Kq<(u64, u64, bool)> {
        let (mut da_tai, mut byte_tai) = (0, 0);
        let cac: Vec<_> = bam_cua.iter().collect();
        for lo in cac.chunks(LO_BAM) {
            let ds: Vec<J> = lo.iter().map(|(sha, _)| J::from(sha.as_str())).collect();
            let Some(thieu) = self.thu(
                &format!("{nhan} — tệp"),
                "POST",
                "/api/v1/nhap/tep/thieu",
                json(tu(vec![("sha256", J::Ds(ds))])),
            ) else {
                return Ok((da_tai, byte_tai, true));
            };
            let thieu = lay(&thieu, "thieu")?
                .ds()
                .ok_or_else(|| Dung::Vo("TypeError: 'thieu'".to_string()))?;
            for sha in thieu {
                let sha = s(sha);
                let f = bam_cua.lay(&sha).ok_or_else(|| thieu_khoa(&sha))?;
                let b = std::fs::read(f).map_err(|e| doc::vo(&cau_hinh::Loi::Tep(f.clone(), e)))?;
                let muc = format!("{nhan} — tệp {}", tep::ten(f));
                if self.thu(&muc, "PUT", &format!("/api/v1/nhap/tep/{sha}"), Than::Byte(b)).is_none() {
                    return Ok((da_tai, byte_tai, true));
                }
                da_tai += 1;
                byte_tai += std::fs::metadata(f).map_err(|e| doc::vo(&cau_hinh::Loi::Tep(f.clone(), e)))?.len();
            }
        }
        Ok((da_tai, byte_tai, false))
    }

    /// `ghi_cay(gui, db_id, bam, thu, nhan, ghi_de_bao_cao_ngay)` → cộng dồn {them, thay, giu, giu_may_chu?}
    fn ghi_cay(&mut self, db_id: &str, bam: &[(String, String)], nhan: &str, ghi_de_bcn: bool) -> Kq<Option<Cay>> {
        let (mut them, mut thay, mut giu, mut giu_mc) = (0, 0, 0, None);
        for lo in bam.chunks(LO_CAY) {
            let tep: Vec<J> = lo
                .iter()
                .map(|(d, sha)| tu(vec![("duong", J::from(d.as_str())), ("sha256", J::from(sha.as_str()))]))
                .collect();
            let than = tu(vec![("tep", J::Ds(tep)), ("ghi_de_bao_cao_ngay", J::Dung(ghi_de_bcn))]);
            let Some(kq) = self.thu(nhan, "PUT", &format!("/api/v1/nhap/dia-ban/{db_id}/tep"), json(than)) else {
                return Ok(None);
            };
            let mot = |k: &str| match kq.lay(k) {
                None => Ok(0),
                Some(_) => so(&kq, k),
            };
            them += mot("them")?;
            thay += mot("thay")?;
            giu += mot("giu")?;
            if let Some(g) = kq.lay("giu_may_chu").filter(|g| g.co()) {
                giu_mc = Some(g.clone());
            }
        }
        Ok(Some((them, thay, giu, giu_mc)))
    }

    /// `day_tep(...)`
    fn day_tep(&mut self, db_id: &str, thu_muc: &Path, cac_duong: &[String], dat: DatTep<'_>) -> Kq<()> {
        let mut tep_ds: ThuTu<PathBuf> = ThuTu::default();
        for d in cac_duong {
            let p = thu_muc.join(tep::path(d));
            let posix = la_posix(d);
            if p.is_dir() {
                for (r, f) in doc::liet_ke_nguon(&p) {
                    let cha: Vec<&str> = r.split('/').collect();
                    let cha = cha.get(..cha.len().saturating_sub(1)).unwrap_or_default();
                    if !cha.iter().any(|x| dat.bo.contains(x)) {
                        tep_ds.dat(&format!("{}/{r}", posix.trim_end_matches('/')), f);
                    }
                }
            } else if p.is_file() {
                tep_ds.dat(&posix, p);
            } else if !dat.thieu_im {
                self.hong(d, "không có trên máy này");
                self.in_ra(&format!("✗ {d}: không có trên máy này"));
            }
        }
        if tep_ds.dai() == 0 {
            return Ok(());
        }
        let mut bam: Vec<(String, String)> = Vec::new();
        let mut bam_cua: ThuTu<PathBuf> = ThuTu::default();
        for (d, f) in tep_ds.iter() {
            bam.push((d.clone(), doc::bam(f)?.0));
        }
        for ((_, sha), (_, f)) in bam.iter().zip(tep_ds.iter()) {
            bam_cua.dat(sha, f.clone());
        }
        let (da_tai, byte_tai, loi_tep) = self.tai_tep_thieu(&bam_cua, dat.nhan)?;
        if loi_tep {
            return Ok(());
        }
        let Some((them, thay, giu, giu_mc)) = self.ghi_cay(db_id, &bam, dat.nhan, dat.ghi_de_bao_cao_ngay)? else {
            return Ok(());
        };
        let so_file = tep_ds.dai()
            - if giu_mc.is_some() {
                tep_ds.iter().filter(|(d, _)| d.starts_with("bao_cao_ngay/")).count()
            } else {
                0
            };
        self.in_ra(&format!(
            "✓ {}: {so_file} file — thêm {them}, thay {thay}, giữ {giu}; tải {da_tai} tệp ({})",
            dat.nhan,
            tep::mb(byte_tai)
        ));
        if let Some(g) = giu_mc {
            let nguoi = nguoi(&g)?;
            let ten: Vec<String> = lay(&g, "tep")?.ds().unwrap_or_default().iter().map(s).collect();
            let cau = format!(
                "file Báo cáo ngày trên máy chủ vừa được {} sửa ở bản web và khác bản của máy này ({}) — máy chủ GIỮ bản đang có. Cần bản đó trên \
                 máy này thì tải ở tab Báo cáo ngày của bản web (nút Tải file báo cáo); chạy lại với --ghi-de-bao-cao-ngay để thay bằng bản \
                 của máy này",
                nguoi,
                ten.join(", ")
            );
            self.hong("Báo cáo ngày", &cau);
            self.in_ra(&format!("✗ Báo cáo ngày: {cau}"));
        }
        Ok(())
    }

    /// `day_bao_cao(gui, db_id, muc, nhan, thu)`
    fn day_bao_cao(&mut self, db_id: &str, muc: &[(PathBuf, Tu)], nhan: &str) -> Kq<()> {
        if muc.is_empty() {
            return Ok(());
        }
        let mut bam_cua: ThuTu<PathBuf> = ThuTu::default();
        for (f, m) in muc {
            bam_cua.dat(&m.lay("sha256").map(s).unwrap_or_default(), f.clone());
        }
        if self.tai_tep_thieu(&bam_cua, nhan)?.2 {
            return Ok(());
        }
        let ds = J::Ds(muc.iter().map(|(_, m)| J::Tu(m.clone())).collect());
        let kq = self.thu(
            nhan,
            "PUT",
            &format!("/api/v1/nhap/dia-ban/{db_id}/bao-cao"),
            json(tu(vec![("bao_cao", ds)])),
        );
        if let Some(kq) = kq.filter(J::co) {
            self.in_ra(&format!(
                "✓ {nhan}: {} báo cáo đã xuất trên máy này — thêm {}, cập nhật {}, không đổi {}",
                muc.len(),
                s(lay(&kq, "them")?),
                s(lay(&kq, "sua")?),
                s(lay(&kq, "khong_doi")?)
            ));
            for d in cac(&kq, "giu_may_chu")? {
                self.in_ra(&format!(
                    "• {nhan}: {} trùng tên một báo cáo xuất trên máy chủ — giữ bản của máy chủ",
                    s(d)
                ));
            }
        }
        Ok(())
    }
}

/// Kết quả cộng dồn của `ghi_cay`: (them, thay, giu, giu_may_chu)
type Cay = (i64, i64, i64, Option<J>);

/// Dựng máy khách: (máy chủ, chuỗi phiên) → máy khách (None: không dựng được).
pub type MoMay<'a> = dyn FnMut(&str, &str) -> Option<Box<dyn Gui>> + 'a;

/// Tham số của `day_tep` ngoài danh sách đường dẫn.
struct DatTep<'a> {
    nhan: &'a str,
    bo: &'a [&'a str],
    thieu_im: bool,
    ghi_de_bao_cao_ngay: bool,
}

/// `Path(d).as_posix()`
fn la_posix(d: &str) -> String {
    let p = tep::chu(&tep::path(d));
    if cfg!(windows) { p.replace('\\', "/") } else { p }
}

// ---------------------------------------------------------------- dữ liệu đọc trước
struct PhienDoc {
    ma: String,
    /// None: không có thư mục phiên trên máy này
    co: Option<PhienCo>,
}

struct PhienCo {
    manifest: J,
    tong_ket: J,
    ho_so: doc::HoSo,
    bang: Vec<doc::Bang>,
    bao_cao: Vec<(PathBuf, Tu)>,
}

struct DocTruoc {
    dia_ban: Tu,
    da_lam: doc::DaLam,
    /// dòng in lúc đọc danh sách đã làm
    da_lam_in: Vec<String>,
    ban_giao: Option<J>,
    theo_doi: Option<doc::TheoDoi>,
    so_don: Vec<doc::Don>,
    ban_do: Option<ban_do::BanDo>,
    phien: Vec<PhienDoc>,
    bao_cao_gom: Vec<(PathBuf, Tu)>,
    /// nhãn mục báo cáo gom theo cấp địa bàn (#1677): "báo cáo gom cả xã / cả phường / cả đặc khu"
    nhan_bao_cao_gom: String,
    moc: Vec<(String, J)>,
    /// file đệm danh sách đã làm chưa ghi: bản Python đọc (ghi đệm) danh sách đã làm sau khi đẩy được địa bàn
    dem: Option<cau_hinh::da_lam::DemCho>,
}

fn doc_truoc(c: &CauHinh, goc: &Path, ts: &ThamSo, dd: &CuaDiaBan, cac_phien: &[String]) -> Kq<DocTruoc> {
    let dia_ban = doc::dia_ban(c, goc, &ts.ma, dd)?;
    let (da_lam, da_lam_in, dem) = doc::da_lam(c, dd)?;
    let mut phien = Vec::new();
    for ma in cac_phien {
        let td = doc::thu_muc_phien(ma, dd)?;
        let co = if td.dot.is_dir() {
            Some(PhienCo {
                manifest: doc::json_phien(&td.dot, "manifest.json")?,
                tong_ket: doc::json_phien(&td.dot, "tong_ket.json")?,
                ho_so: doc::ho_so(&td.dot, ts.bo_qua_tep)?,
                bang: doc::bang(&td.dot)?,
                bao_cao: doc::bao_cao(&td.bao_cao, &td.log, ma)?,
            })
        } else {
            None
        };
        phien.push(PhienDoc { ma: ma.clone(), co });
    }
    Ok(DocTruoc {
        dia_ban,
        da_lam,
        da_lam_in,
        ban_giao: doc::ban_giao(dd)?,
        theo_doi: doc::theo_doi(dd)?,
        so_don: doc::so_don(dd)?,
        ban_do: if ts.bo_qua_ban_do { None } else { Some(ban_do::doc_may(dd)?) },
        phien,
        bao_cao_gom: doc::bao_cao(&dd.bao_cao_ocr, &dd.bao_cao_ocr.join("log"), "")?,
        // cấp từ dia_ban.json của đúng cây đang đẩy (--goc) rồi bảng có sẵn — như day_len.combined_report_label
        nhan_bao_cao_gom: format!("báo cáo gom {}", loi::thon::chu_ca_xa(c.cap_xa_tu_tep(&ts.ma, &dd.dia_ban))),
        moc: doc::moc(dd)?,
        dem,
    })
}

// ---------------------------------------------------------------- các bước đẩy
/// `day(gui, goc, ma, cac_phien, …)`
fn day(l: &mut Luot<'_>, ts: &ThamSo, dd: &CuaDiaBan, mut dt: DocTruoc) -> Kq<()> {
    let ma = &ts.ma;
    let mut than = dt.dia_ban.clone();
    than.dat("ghi_de_khai_bao", ts.ghi_de_khai_bao);
    let Some(kq) = l.thu("địa bàn", "PUT", "/api/v1/nhap/dia-ban", json(J::Tu(than))) else {
        return Ok(());
    };
    let db_id = s(lay(&kq, "id")?);
    if let Some(d) = dt.dem.take() {
        d.ghi();
    }
    if let Some(giu) = kq.lay("giu_may_chu").filter(|g| g.co()) {
        let khac: Vec<String> = lay(giu, "khac")?.ds().unwrap_or_default().iter().map(s).collect();
        let cau = format!(
            "khai báo trên máy chủ vừa được {} sửa ở đó và khác bản của máy này ({}) — máy chủ GIỮ bản đang có. Chạy lại với --keo-khai-bao để \
             lấy bản của máy chủ về máy này, hoặc --ghi-de-khai-bao để thay bằng bản của máy này",
            nguoi(giu)?,
            khac.join(", ")
        );
        l.hong("khai báo địa bàn", &cau);
        l.in_ra(&format!("✗ khai báo địa bàn {ma}: {cau}"));
    } else {
        let viec = match lay(&kq, "dia_ban")?.chu() {
            Some("them") => "đã thêm",
            Some("sua") => "đã cập nhật",
            _ => "không đổi",
        };
        let xoa = match kq.lay("xoa").filter(|x| x.co()) {
            Some(x) => format!(", xóa {}", dai(x)?),
            None => String::new(),
        };
        l.in_ra(&format!(
            "✓ địa bàn {ma}: {viec}; thôn thêm {}, sửa {}{xoa}",
            dai(lay(&kq, "them")?)?,
            dai(lay(&kq, "sua")?)?
        ));
    }

    for d in &dt.da_lam_in {
        l.in_ra(d);
    }
    match &dt.da_lam {
        doc::DaLam::Khong => {}
        doc::DaLam::Loi(e) => {
            l.hong("danh sách đã làm", e);
            l.in_ra(&format!("✗ danh sách đã làm: {e}"));
        }
        doc::DaLam::Co(ten, t) => {
            let mut than = t.clone();
            than.dat("ghi_de", ts.ghi_de_da_lam);
            let kq = l.thu(
                "danh sách đã làm",
                "PUT",
                &format!("/api/v1/nhap/dia-ban/{db_id}/da-lam"),
                json(J::Tu(than)),
            );
            let giu = kq.as_ref().and_then(|k| k.lay("giu_may_chu")).filter(|g| g.co());
            if let Some(giu) = giu {
                let cau = format!(
                    "danh sách trên máy chủ ({}) vừa được {} lưu ở bản web và khác bản của máy này ({ten}) — máy chủ GIỮ bản đang có. Muốn máy này \
                     dùng bản đó: tải file ở trang Chạy bước Excel của bản web về dau_vao/excel/ rồi chọn ở ô Tổng hợp thửa đã xử lý; chạy lại \
                     với --ghi-de-da-lam để thay bằng bản của máy này",
                    s(lay(giu, "ten")?),
                    nguoi(giu)?
                );
                l.hong("danh sách đã làm", &cau);
                l.in_ra(&format!("✗ danh sách đã làm: {cau}"));
            } else if let Some(kq) = kq.filter(J::co) {
                l.in_ra(&format!("✓ danh sách đã làm ({ten}): {} dòng", s(lay(&kq, "so_dong")?)));
            }
        }
    }

    if let Some(dong) = dt.ban_giao.take() {
        let than = tu(vec![("dong", dong), ("ghi_de", J::Dung(ts.ghi_de))]);
        if let Some(kq) = l
            .thu("sổ bàn giao", "PUT", &format!("/api/v1/nhap/dia-ban/{db_id}/ban-giao"), json(than))
            .filter(J::co)
        {
            l.in_ra(&format!("✓ sổ bàn giao: {} dòng", s(lay(&kq, "so_dong")?)));
        }
    }

    if let Some(td) = dt.theo_doi.take() {
        if td.thieu {
            let cau = "sổ còn cấu trúc cũ — chạy Bước 2 một lần để chuyển rồi đẩy lại";
            l.hong("sổ theo dõi", cau);
            l.in_ra(&format!("✗ sổ theo dõi: {cau}"));
        } else if !td.theo_tab.is_empty() {
            let theo_tab = J::Tu(Tu(td.theo_tab));
            let than = tu(vec![("theo_tab", theo_tab), ("ghi_de", J::Dung(ts.ghi_de))]);
            if let Some(kq) = l
                .thu(
                    "sổ theo dõi",
                    "PUT",
                    &format!("/api/v1/nhap/dia-ban/{db_id}/so-theo-doi"),
                    json(than),
                )
                .filter(J::co)
            {
                let ds: Vec<String> = match lay(&kq, "so_dong")? {
                    J::Tu(t) => t.0.iter().map(|(t, n)| format!("{} dòng sheet {t}", s(n))).collect(),
                    _ => return Err(Dung::Vo("AttributeError: 'so_dong'".to_string())),
                };
                l.in_ra(&format!("✓ sổ theo dõi: {}", ds.join(", ")));
            }
        }
    }

    day_so_don(l, &db_id, &dt.so_don, ts.ghi_de_so_don)?;

    let phien_b1 = match dt.ban_do.take() {
        Some(bd) => day_ban_do(l, dd, &db_id, bd, ts.ghi_de_bo_ban_do)?,
        None => Vec::new(),
    };
    let mut goc_tep = vec![tep::tuong_doi(&dd.input_excel, &dd.dir)];
    if !ts.bo_qua_ban_do {
        goc_tep.push(tep::tuong_doi(&dd.input_ban_do, &dd.dir));
        goc_tep.push(tep::tuong_doi(&dd.ban_do, &dd.dir));
        let mut da = Vec::new();
        for p in phien_b1 {
            if !da.contains(&p) {
                let td = cau_hinh::duong_dan::thu_muc_dot(&p, &dd.dot).map_err(|e| doc::vo(&e))?;
                goc_tep.push(tep::tuong_doi(&td.phan_loai, &dd.dir));
                da.push(p);
            }
        }
    }
    let dat = DatTep {
        nhan: "tệp gốc",
        bo: &BO_GOC,
        thieu_im: true,
        ghi_de_bao_cao_ngay: false,
    };
    l.day_tep(&db_id, &dd.dir, &goc_tep, dat)?;

    for p in &dt.phien {
        let nhan = format!("phiên {}", p.ma);
        let Some(pc) = &p.co else {
            let cau = "không có thư mục phiên trên máy này";
            l.hong(&nhan, cau);
            l.in_ra(&format!("✗ {nhan}: {cau}"));
            continue;
        };
        let than = tu(vec![("manifest", pc.manifest.clone()), ("tong_ket", pc.tong_ket.clone())]);
        let Some(po) = l.thu(
            &nhan,
            "PUT",
            &format!("/api/v1/nhap/dia-ban/{db_id}/phien-ocr/{}", p.ma),
            json(than),
        ) else {
            continue;
        };
        let po_id = s(lay(&po, "id")?);
        day_ho_so(l, &po_id, &pc.ho_so, &nhan, ts.bo_qua_tep)?;
        for b in &pc.bang {
            let muc = format!("{nhan} — bảng {}", b.ten);
            match &b.dong {
                Err(e) => {
                    l.hong(&muc, e);
                    l.in_ra(&format!("✗ {muc}: {e}"));
                }
                Ok(dong) => {
                    let than = tu(vec![("dong", dong.clone()), ("ghi_de", J::Dung(ts.ghi_de))]);
                    let duong = format!("/api/v1/nhap/phien-ocr/{po_id}/bang/{}", b.khoa);
                    if let Some(kq) = l.thu(&muc, "PUT", &duong, json(than)).filter(J::co) {
                        l.in_ra(&format!("✓ {muc}: {} dòng", s(lay(&kq, "so_dong")?)));
                    }
                }
            }
        }
        l.day_bao_cao(&db_id, &pc.bao_cao, &format!("{nhan} — báo cáo Bước 5"))?;
    }

    l.day_bao_cao(&db_id, &dt.bao_cao_gom, &dt.nhan_bao_cao_gom)?;
    if !dt.moc.is_empty() {
        let n = dt.moc.len();
        let mut moc: ThuTu<J> = ThuTu::default();
        for (ngay, d) in dt.moc {
            moc.dat(&ngay, d);
        }
        let than = tu(vec![("moc", J::Tu(Tu(moc.vao_cac())))]);
        let kq = l.thu(
            "mốc chụp trang Tiến độ",
            "PUT",
            &format!("/api/v1/nhap/dia-ban/{db_id}/tien-do-moc"),
            json(than),
        );
        if let Some(kq) = kq.filter(J::co) {
            l.in_ra(&format!(
                "✓ mốc chụp trang Tiến độ: {n} ngày trên máy này — thêm {}, máy chủ đã có {}",
                s(lay(&kq, "them")?),
                s(lay(&kq, "giu")?)
            ));
        }
    }
    Ok(())
}

/// `giu["nguoi"] or "một người"`
fn nguoi(giu: &J) -> Kq<String> {
    let v = lay(giu, "nguoi")?;
    Ok(if v.co() { s(v) } else { "một người".to_string() })
}

/// `day_ho_so(gui, po['id'], dot, nhan, thu, bo_qua_tep)`
fn day_ho_so(l: &mut Luot<'_>, po_id: &str, hs: &doc::HoSo, nhan: &str, bo_qua_tep: bool) -> Kq<()> {
    for cau in &hs.bo_qua {
        l.in_ra(&format!("  bỏ qua — {cau}"));
    }
    let (da_tai, byte_tai, loi_tep) = l.tai_tep_thieu(&hs.bam_cua, nhan)?;
    if loi_tep {
        return Ok(());
    }
    let (mut them, mut sua, mut kd) = (0, 0, 0);
    for lo in hs.lo.chunks(LO_HO_SO) {
        let than = tu(vec![("ho_so", J::Ds(lo.to_vec()))]);
        let Some(kq) = l.thu(
            &format!("{nhan} — hồ sơ"),
            "PUT",
            &format!("/api/v1/nhap/phien-ocr/{po_id}/ho-so"),
            json(than),
        ) else {
            return Ok(());
        };
        them += so(&kq, "them")?;
        sua += so(&kq, "sua")?;
        kd += so(&kq, "khong_doi")?;
    }
    l.in_ra(&format!(
        "✓ {nhan}: hồ sơ thêm {them}, cập nhật {sua}, không đổi {kd}; tải {da_tai} tệp ({}){}",
        tep::mb(byte_tai),
        if bo_qua_tep { " — không tải PDF (--bo-qua-tep)" } else { "" }
    ));
    Ok(())
}

/// `day_so_don(gui, db_id, dd, thu, hong, ghi_de)`
fn day_so_don(l: &mut Luot<'_>, db_id: &str, ds: &[doc::Don], ghi_de: bool) -> Kq<()> {
    if ds.is_empty() {
        return Ok(());
    }
    let nhan = "sổ đơn (trang Nhập đơn)";
    let mut bam_cua: ThuTu<PathBuf> = ThuTu::default();
    for (_, b) in ds {
        for (sha, f) in b {
            bam_cua.dat(sha, f.clone());
        }
    }
    let (da_tai, byte_tai, loi_tep) = l.tai_tep_thieu(&bam_cua, nhan)?;
    if loi_tep {
        return Ok(());
    }
    let khoa = ["them", "sua", "huy", "khong_doi", "bo_qua"];
    let mut tong = [0i64; 5];
    let mut cau = Vec::new();
    for lo in ds.chunks(LO_DON) {
        let don = J::Ds(lo.iter().map(|(m, _)| J::Tu(m.clone())).collect());
        let than = tu(vec![("don", don), ("ghi_de", J::Dung(ghi_de))]);
        let Some(kq) = l.thu(nhan, "PUT", &format!("/api/v1/nhap/dia-ban/{db_id}/don"), json(than)) else {
            return Ok(());
        };
        for (t, k) in tong.iter_mut().zip(khoa) {
            *t += so(&kq, k)?;
        }
        for g in lay(&kq, "giu_may_chu")?.ds().unwrap_or_default() {
            if s(lay(g, "ly_do")?) == "da_chuyen_web" {
                cau.push(format!(
                    "đơn {} đã sửa trên máy này nhưng trên máy chủ đã chuyển vào OCR ở bản web — không thay được",
                    s(lay(g, "ma")?)
                ));
            } else {
                let luc: String = s(lay(g, "luc")?).chars().take(16).collect();
                cau.push(format!(
                    "đơn {} sửa cả trên máy này lẫn trên bản web ({}, {}) từ lần đẩy trước — máy chủ GIỮ bản của nó; chạy lại với \
                     --ghi-de-so-don để thay bằng bản của máy này",
                    s(lay(g, "ma")?),
                    nguoi(g)?,
                    luc.replace('T', " ")
                ));
            }
        }
        for t in lay(&kq, "trung_ma")?.ds().unwrap_or_default() {
            let noi = if lay(t, "tu_may")?.co() {
                "một đơn khác của sổ đơn máy này"
            } else if s(lay(t, "nguon")?) == "dien_thoai" {
                "đơn điện thoại gửi"
            } else {
                "đơn lưu trên bản web"
            };
            cau.push(format!(
                "mã {} đã có {noi} trên máy chủ (ngày lưu {}) — không đẩy, không gộp; xem lại hai đơn rồi hủy một đơn trước khi đẩy lại",
                s(lay(t, "ma")?),
                s(lay(t, "ngay")?)
            ));
        }
        for x in lay(&kq, "loi")?.ds().unwrap_or_default() {
            cau.push(format!("đơn {}: {}", s(lay(x, "ma")?), s(lay(x, "cau")?)));
        }
    }
    let [them, sua, huy, kd, bo_qua] = tong;
    let bo = if bo_qua != 0 {
        format!(", bỏ qua {bo_qua} đơn đã xóa chưa từng đẩy")
    } else {
        String::new()
    };
    l.in_ra(&format!(
        "✓ {nhan}: {} đơn trên máy này — thêm {them}, cập nhật {sua}, hủy {huy}, không đổi {kd}{bo}; tải {da_tai} tệp ({})",
        ds.len(),
        tep::mb(byte_tai)
    ));
    for c in cau {
        l.hong(nhan, &c);
        l.in_ra(&format!("✗ {nhan}: {c}"));
    }
    Ok(())
}

/// Lỗi của các hàm ghi nhật ký / file phân loại khi kéo quy chủ: (là PermissionError, câu `str(e)`); loại Python không bắt → Vo;
/// bản Rust không chắc → nhường giữa lượt.
fn loi_ghi(e: so_sach::Loi, bat_runtime: bool) -> Kq<(bool, String)> {
    let dang_mo = e.dang_mo();
    match e {
        so_sach::Loi::KhongChac(c) => nhuong(c),
        so_sach::Loi::Py(e) => {
            let ten = e.ten();
            let bat = matches!(
                ten,
                "ValueError" | "BrokenJson" | "OSError" | "FileNotFoundError" | "PermissionError" | "IsADirectoryError" | "FileExistsError"
            ) || (bat_runtime && ten == "RuntimeError");
            if bat { Ok((dang_mo, e.to_string())) } else { Err(doc::vo(&e)) }
        }
    }
}

/// `keo_quy_chu(gui, goc, ma, db_id, thu, hong)` → có dòng mới kéo về (file nhật ký / phân loại có thể đã đổi)
fn keo_quy_chu(l: &mut Luot<'_>, dd: &CuaDiaBan, db_id: &str, hoan: &mut HoanTac) -> Kq<bool> {
    let muc = "quy chủ trên máy chủ";
    let ds = l.thu(muc, "GET", &format!("/api/v1/nhap/dia-ban/{db_id}/ban-do/quy-chu-sua"), Than::Rong);
    let Some(ds) = ds.filter(J::co) else { return Ok(false) };
    let Some(ds) = ds.ds() else {
        return nhuong("quy chủ trên máy chủ không phải danh sách");
    };
    let p_nk = &dd.ban_do_nhat_ky;
    let ten_nk = tep::ten(p_nk);
    let ghi = qc_doc(p_nk).and_then(|nk| {
        let moi = ban_do::dong_tu_may_chu(ds, &nk)?;
        if !moi.is_empty() {
            hoan.giu(p_nk);
            let luc = chrono::Local::now().format("%Y-%m-%d %H:%M:%S").to_string();
            so_sach::quy_chu::ghi_nhat_ky(p_nk, None, &moi, &luc, &cau_hinh::ban_giao::ten_may()).map_err(Loi2::So)?;
        }
        Ok(moi)
    });
    let moi = match ghi {
        Ok(m) => m,
        Err(Loi2::Dung(d)) => return Err(d),
        Err(Loi2::So(e)) => {
            let (dang_mo, cau) = loi_ghi(e, false)?;
            if dang_mo {
                l.hong(muc, &format!("{ten_nk} đang mở trong Excel"));
                l.in_ra(&format!("✗ {muc}: {ten_nk} đang mở trong Excel — đóng Excel rồi chạy lại"));
            } else {
                l.hong(muc, &cau);
                l.in_ra(&format!("✗ {muc}: không ghi được nhật ký quy chủ: {cau}"));
            }
            return Ok(false);
        }
    };
    if moi.is_empty() {
        l.in_ra(&format!("✓ {muc}: {} thửa, máy này đã có đủ", ds.len()));
        return Ok(false);
    }
    let mut phien_tdp: Vec<(String, (String, String))> = Vec::new();
    for (t, cac) in ban_do::list_tdp(&dd.dot)? {
        let k = loi::chu::chuan_tdp(&t);
        let p = cac.first().cloned().unwrap_or_default();
        match phien_tdp.iter_mut().find(|x| x.0 == k) {
            Some(x) => x.1 = (t, p),
            None => phien_tdp.push((k, (t, p))),
        }
    }
    let o = |d: &loi::gia::Tu, k: &str| d.lay(k).and_then(loi::gia::V::chu).unwrap_or_default().to_string();
    let mut cac_k: Vec<String> = moi
        .iter()
        .filter(|d| o(d, "Sheet") != so_sach::quy_chu::NGOAI_DS)
        .map(|d| loi::chu::chuan_tdp(&o(d, "TDP")))
        .collect();
    cac_k.sort();
    cac_k.dedup();
    let (mut so_o, mut ghi, mut loi) = (0usize, 0usize, Vec::new());
    for k in cac_k {
        let Some((_, (tdp, phien))) = phien_tdp.iter().find(|x| x.0 == k) else {
            loi.push(format!(
                "TDP {} không có phiên Bước 1 trên máy này",
                if k.is_empty() { "(chưa gắn)" } else { &k }
            ));
            continue;
        };
        let f = cau_hinh::duong_dan::thu_muc_dot(phien, &dd.dot)
            .map_err(|e| doc::vo(&e))?
            .phan_loai
            .join(cau_hinh::duong_dan::PHAN_LOAI_FILE);
        let ten_f = tep::ten(&f);
        hoan.giu(&f);
        match ap_dung(&f, p_nk, tdp) {
            Ok(n) => {
                so_o += n;
                ghi += usize::from(n > 0);
            }
            Err(Loi2::Dung(d)) => return Err(d),
            Err(Loi2::So(e)) => {
                let (dang_mo, cau) = loi_ghi(e, true)?;
                loi.push(if dang_mo {
                    format!("{ten_f} của phiên {phien} đang mở trong Excel")
                } else {
                    format!("{ten_f} của phiên {phien}: {cau}")
                });
            }
        }
    }
    let so_thua = {
        let mut m: Vec<String> = moi.iter().map(|d| o(d, so_sach::quy_chu::COT_MA)).collect();
        m.sort();
        m.dedup();
        m.len()
    };
    l.in_ra(&format!(
        "✓ {muc}: kéo về {} ô của {so_thua} thửa vào nhật ký quy chủ, ghi {so_o} ô vào {ghi} file phân loại",
        moi.len()
    ));
    for cau in loi {
        l.hong(muc, &cau);
        l.in_ra(&format!(
            "✗ {muc}: {cau} — nhật ký đã có, chạy lại day_len (hoặc chạy lại Bước 1) để ghi vào file phân loại"
        ));
    }
    Ok(true)
}

/// File trên máy mà phần kéo quy chủ về sắp ghi: byte trước khi ghi (None: chưa có file). Lượt nhường bản Python giữa chừng thì trả
/// mọi file về như cũ — bản Python chạy lại cả lượt, kéo lại đúng các dòng đó và áp vào file phân loại (nhật ký đã có dòng thì nó coi là
/// "máy này đã có đủ", không áp nữa). Bản sao lưu đầu ngày đã tạo giữ nguyên (cùng nội dung bản Python sẽ chép).
#[derive(Default)]
struct HoanTac(Vec<(PathBuf, Option<Vec<u8>>)>);

impl HoanTac {
    fn giu(&mut self, p: &Path) {
        if !self.0.iter().any(|x| x.0 == p) {
            self.0.push((p.to_path_buf(), std::fs::read(p).ok()));
        }
    }

    fn tra(self) {
        for (p, b) in self.0.into_iter().rev() {
            let _ = match b {
                Some(b) => std::fs::write(&p, b),
                None => std::fs::remove_file(&p),
            };
        }
    }
}

/// Lỗi của phần ghi khi kéo quy chủ.
enum Loi2 {
    Dung(Dung),
    So(so_sach::Loi),
}

impl From<Dung> for Loi2 {
    fn from(d: Dung) -> Loi2 {
        Loi2::Dung(d)
    }
}

fn qc_doc(p: &Path) -> Result<Vec<so_sach::quy_chu::Dong>, Loi2> {
    so_sach::quy_chu::doc_nhat_ky(p).map_err(Loi2::So)
}

/// `QC.ap_dung(path, nhat_ky_path, tdp)` → số ô đã đổi
fn ap_dung(f: &Path, p_nk: &Path, tdp: &str) -> Result<usize, Loi2> {
    let nk = qc_doc(p_nk)?;
    let can = so_sach::quy_chu::moi_nhat(&nk, Some(tdp)).map_err(Loi2::So)?;
    if can.is_empty() || !f.exists() {
        return Ok(0);
    }
    let dau = so_sach::tep::dau(f).map_err(Loi2::So)?;
    Ok(so_sach::quy_chu::ap_file(f, None, &can, dau).map_err(Loi2::So)?.o)
}

/// `day_ban_do(gui, goc, ma, db_id, thu, hong, ghi_de_bo_ban_do)` → các phiên Bước 1 máy chủ đã nhận
/// `day_len._in_canh_bao_nham`: in hậu kiểm nhầm số thửa (#1115) máy chủ trả kèm lượt import, tối đa 20 dòng đầu.
fn in_canh_bao_nham(l: &Luot<'_>, so: i64, ds: &[J]) -> Kq<()> {
    if so == 0 {
        return Ok(());
    }
    l.in_ra(&format!(
        "⚠ bản đồ — hậu kiểm nhầm số thửa: {so} đa giác so_thua không có trong phân loại nhưng so_khac khớp diện tích \
         — đọc lại .dgn các tờ dưới đây rồi đẩy lại, không sửa tay CSDL"
    ));
    for d in ds.iter().take(20) {
        l.in_ra(&format!(
            "• tờ {} (bộ {} tờ {}): đang gán thửa {}, số khớp phân loại + diện tích {} ({} m²)",
            s(lay(d, "to")?),
            s(lay(d, "bo")?),
            s(lay(d, "to_bo")?),
            s(lay(d, "so_thua")?),
            s(lay(d, "so_khac")?),
            s(lay(d, "dien_tich")?)
        ));
    }
    let da_in = ds.len().min(20) as i64;
    if so > da_in {
        l.in_ra(&format!(
            "• … còn {} đa giác nữa (danh sách đầy đủ ở nhật ký day_len trên máy chủ)",
            so - da_in
        ));
    }
    Ok(())
}

fn day_ban_do(l: &mut Luot<'_>, dd: &CuaDiaBan, db_id: &str, mut bd: ban_do::BanDo, ghi_de_bo: bool) -> Kq<Vec<String>> {
    let mut hoan = HoanTac::default();
    let keo = keo_quy_chu(l, dd, db_id, &mut hoan).and_then(|moi| if moi { ban_do::buoc_1(dd).map(Some) } else { Ok(None) });
    match keo {
        Ok(Some(b1)) => bd.b1 = b1,
        Ok(None) => {}
        Err(e) => {
            if matches!(e, Dung::Nhuong(_)) {
                hoan.tra();
            }
            return Err(e);
        }
    }
    // gộp hậu kiểm từng lô tờ; chỉ in khi không đẩy phân loại (bước đó hậu kiểm toàn bộ) — như bản Python
    let (mut canh_bao_so, mut canh_bao_ds) = (0i64, Vec::new());
    if !bd.bo.is_empty() {
        let ds_bo: Vec<J> = bd
            .bo
            .iter()
            .map(|b| {
                let mut t = b.tu.clone();
                t.dat("to", J::from(b.to.iter().map(|x| x.0.clone()).collect::<Vec<_>>()));
                J::Tu(t)
            })
            .collect();
        let than = tu(vec![
            ("chinh", bd.chinh.clone()),
            ("bo", J::Ds(ds_bo)),
            ("ghi_de", J::Dung(ghi_de_bo)),
        ]);
        let Some(kq) = l.thu("bản đồ — bộ", "PUT", &format!("/api/v1/nhap/dia-ban/{db_id}/ban-do/bo"), json(than)) else {
            return Ok(Vec::new());
        };
        for g in cac(&kq, "giu_may_chu")? {
            let ly_do = s(lay(g, "ly_do")?);
            let ly_do = ban_do::GIU_BO
                .iter()
                .find(|x| x.0 == ly_do)
                .map_or(ly_do.clone(), |x| x.1.to_string());
            l.in_ra(&format!(
                "• bản đồ — bộ \"{}\" ({}) {ly_do} — máy chủ giữ bản đang có; --ghi-de-bo-ban-do để thay bằng bản của máy này",
                s(lay(g, "ten")?),
                s(lay(g, "ma")?)
            ));
        }
        let mut theo_bo: ThuTu<ThuTu<J>> = ThuTu::default();
        for t in &bd.to {
            let mut cu = theo_bo.lay(&t.bo).cloned().unwrap_or_default();
            cu.dat(&t.so_to, J::from(t.sha.as_str()));
            theo_bo.dat(&t.bo, cu);
        }
        let theo_bo = J::Tu(Tu(theo_bo.vao_cac().into_iter().map(|(k, v)| (k, J::Tu(Tu(v.vao_cac())))).collect()));
        let khac = l.thu(
            "bản đồ — tờ",
            "POST",
            &format!("/api/v1/nhap/dia-ban/{db_id}/ban-do/to-khac"),
            json(tu(vec![("theo_bo", theo_bo)])),
        );
        if let Some(khac) = khac {
            let mut can = Vec::new();
            match lay(&khac, "khac")? {
                J::Tu(t) => {
                    for (m, ds) in &t.0 {
                        for x in ds.ds().unwrap_or_default() {
                            can.push((m.clone(), s(x)));
                        }
                    }
                }
                _ => return Err(Dung::Vo("AttributeError: 'khac'".to_string())),
            }
            let (mut them, mut sua, mut byte_tai) = (0i64, 0i64, 0usize);
            let mut lo: Vec<J> = Vec::new();
            let mut co_lo = 0usize;
            let n = can.len();
            for (i, (m, t)) in can.iter().enumerate() {
                let Some(to) = bd.to.iter().find(|x| x.bo == *m && x.so_to == *t) else {
                    return Err(Dung::Vo(format!(
                        "KeyError: ({}, {})",
                        cau_hinh::json::repr_chu(m),
                        cau_hinh::json::repr_chu(t)
                    )));
                };
                use base64::Engine as _;
                lo.push(tu(vec![
                    ("bo", J::from(m.as_str())),
                    ("so_to", J::from(t.as_str())),
                    ("sha256", J::from(to.sha.as_str())),
                    ("noi_dung", J::from(base64::engine::general_purpose::STANDARD.encode(&to.nen))),
                    ("goc", to.goc.clone()),
                ]));
                co_lo += to.nen.len();
                if co_lo >= LO_TO_BYTE || lo.len() >= NHIEU_TO_TOI_DA || i == n - 1 {
                    let than = tu(vec![("to", J::Ds(std::mem::take(&mut lo)))]);
                    let Some(kq) = l.thu("bản đồ — tờ", "PUT", &format!("/api/v1/nhap/dia-ban/{db_id}/ban-do/to"), json(than))
                    else {
                        break;
                    };
                    them += so(&kq, "them")?;
                    sua += so(&kq, "sua")?;
                    so(&kq, "khong_doi")?;
                    if let Some(cb) = kq.lay("canh_bao_nham_so_thua") {
                        canh_bao_so += so(cb, "so")?;
                        for d in cac(cb, "ds")? {
                            if canh_bao_ds.len() < 20 {
                                canh_bao_ds.push(d.clone());
                            }
                        }
                    }
                    byte_tai += co_lo;
                    co_lo = 0;
                }
            }
            l.in_ra(&format!(
                "✓ bản đồ: {} bộ, {} tờ — tải {} tờ ({} nén), {} tờ không đổi",
                bd.bo.len(),
                bd.to.len(),
                them + sua,
                tep::mb(byte_tai as u64),
                bd.to.len() as i64 - n as i64
            ));
        }
    }
    if !bd.b1.phan_loai.is_empty() || bd.b1.quy_chu.co() {
        let than = tu(vec![("tdp", J::Ds(bd.b1.phan_loai.clone())), ("quy_chu", bd.b1.quy_chu.clone())]);
        let kq = l.thu(
            "bản đồ — Bước 1",
            "PUT",
            &format!("/api/v1/nhap/dia-ban/{db_id}/ban-do/phan-loai"),
            json(than),
        );
        if let Some(kq) = kq.filter(J::co) {
            l.in_ra(&format!(
                "✓ bản đồ — Bước 1: {} thửa của {} phiên Bước 1, {} thửa quy chủ trên bản đồ",
                s(lay(&kq, "so_thua")?),
                s(lay(&kq, "so_tdp")?),
                s(lay(&kq, "so_quy_chu")?)
            ));
            let mut giu = Vec::new();
            for g in cac(&kq, "giu_may_chu")? {
                let tdp = lay(g, "tdp")?;
                l.in_ra(&format!(
                    "• bản đồ — Bước 1: TDP {} giữ bản chạy trên máy chủ (bản web — phiên {}, {}) — mới hơn bản của máy này",
                    if tdp.co() { s(tdp) } else { "(chưa gắn)".to_string() },
                    s(lay(g, "phien")?),
                    s(lay(g, "luc")?).replace('T', " ")
                ));
                giu.push(tdp.clone());
            }
            if let Some(cb) = kq.lay("canh_bao_nham_so_thua") {
                in_canh_bao_nham(l, so(cb, "so")?, cac(cb, "ds")?)?;
            }
            return Ok(bd
                .b1
                .phan_loai
                .iter()
                .filter(|t| !t.lay("tdp").is_some_and(|x| giu.contains(x)))
                .map(|t| t.lay("phien").map(s).unwrap_or_default())
                .collect());
        }
    }
    in_canh_bao_nham(l, canh_bao_so, &canh_bao_ds)?;
    Ok(Vec::new())
}

/// `day_ho_so_quet(gui, db_id, goc, ma, cac_don_vi, loai, bo_khac)`
fn day_ho_so_quet(l: &mut Luot<'_>, db_id: &str, goc_nguon: &Path, cac_don_vi: &[String], ddk: bool, bo_khac: bool) -> Kq<()> {
    for dv in cac_don_vi {
        let nhan = format!("hồ sơ quét {dv}{}", if ddk { " (đơn ĐKĐĐ)" } else { "" });
        let tep_ds = doc::liet_ke_nguon(&goc_nguon.join(dv));
        if tep_ds.is_empty() {
            l.hong(&nhan, "không có file nào trên máy này");
            l.in_ra(&format!("✗ {nhan}: không có file nào trên máy này"));
            continue;
        }
        let mut bam: Vec<(String, String)> = Vec::new();
        let mut bam_cua: ThuTu<PathBuf> = ThuTu::default();
        for (d, f) in &tep_ds {
            let sha = doc::bam(f)?.0;
            bam.push((d.clone(), sha.clone()));
            bam_cua.dat(&sha, f.clone());
        }
        let (da_tai, byte_tai, loi_tep) = l.tai_tep_thieu(&bam_cua, &nhan)?;
        if loi_tep {
            continue;
        }
        let tep_j: Vec<J> = bam
            .iter()
            .map(|(d, sha)| tu(vec![("duong", J::from(d.as_str())), ("sha256", J::from(sha.as_str()))]))
            .collect();
        let than = tu(vec![
            ("loai", J::from(if ddk { "ddk" } else { "gcn" })),
            ("don_vi", J::from(dv.as_str())),
            ("tep", J::Ds(tep_j)),
            ("bo_khac", J::Dung(bo_khac)),
        ]);
        if let Some(kq) = l
            .thu(&nhan, "PUT", &format!("/api/v1/nhap/dia-ban/{db_id}/ho-so-quet"), json(than))
            .filter(J::co)
        {
            l.in_ra(&format!(
                "✓ {nhan}: {} file — thêm {}, thay {}, giữ {}, gỡ {}; tải {da_tai} tệp ({})",
                tep_ds.len(),
                s(lay(&kq, "them")?),
                s(lay(&kq, "thay")?),
                s(lay(&kq, "giu")?),
                s(lay(&kq, "bo")?),
                tep::mb(byte_tai)
            ));
        }
    }
    Ok(())
}

/// `day_luu_tru(gui, db_id, goc, ma)`
fn day_luu_tru(l: &mut Luot<'_>, db_id: &str, thu_muc: &Path) -> Kq<()> {
    let nhan = "lưu trữ";
    let tep_ds = doc::liet_ke_nguon(thu_muc);
    l.in_ra(&format!("  lưu trữ: băm {} file của {} …", tep_ds.len(), tep::chu(thu_muc)));
    let bam = bam_song_song(&tep_ds)?;
    let mut ds_bam: Vec<&String> = bam.iter().collect();
    ds_bam.sort();
    ds_bam.dedup();
    let mut thieu = std::collections::HashSet::new();
    for lo in ds_bam.chunks(LO_BAM) {
        let ds = J::Ds(lo.iter().map(|x| J::from(x.as_str())).collect());
        let Some(kq) = l.thu(nhan, "POST", "/api/v1/nhap/tep/thieu", json(tu(vec![("sha256", ds)]))) else {
            return Ok(());
        };
        for x in lay(&kq, "thieu")?.ds().unwrap_or_default() {
            thieu.insert(s(x));
        }
    }
    let can: Vec<(&String, &String, &PathBuf)> = tep_ds
        .iter()
        .zip(&bam)
        .filter(|(_, sha)| thieu.contains(*sha))
        .map(|((d, f), sha)| (d, sha, f))
        .collect();
    if can.is_empty() {
        l.in_ra(&format!("✓ lưu trữ: {} file — máy chủ đã có đủ", tep_ds.len()));
        return Ok(());
    }
    let mut bam_cua: ThuTu<PathBuf> = ThuTu::default();
    for (_, sha, f) in &can {
        bam_cua.dat(sha, (*f).clone());
    }
    let (da_tai, byte_tai, loi_tep) = l.tai_tep_thieu(&bam_cua, nhan)?;
    if loi_tep {
        return Ok(());
    }
    let cay: Vec<(String, String)> = can.iter().map(|(d, sha, _)| (format!("{LUU_TRU}{d}"), (*sha).clone())).collect();
    if l.ghi_cay(db_id, &cay, nhan, false)?.is_some() {
        l.in_ra(&format!(
            "✓ lưu trữ: {} / {} file máy chủ chưa có → {LUU_TRU} — tải {da_tai} tệp ({})",
            can.len(),
            tep_ds.len(),
            tep::mb(byte_tai)
        ));
    }
    Ok(())
}

/// Băm nhiều file bằng 8 luồng (`ThreadPoolExecutor(8)`), giữ thứ tự.
fn bam_song_song(tep_ds: &[(String, PathBuf)]) -> Kq<Vec<String>> {
    let n = tep_ds.len();
    let mut ra: Vec<Option<Kq<String>>> = (0..n).map(|_| None).collect();
    let khuc = n.div_ceil(8).max(1);
    std::thread::scope(|sc| {
        let mut viec = Vec::new();
        for (phan, cua) in tep_ds.chunks(khuc).zip(ra.chunks_mut(khuc)) {
            viec.push(sc.spawn(move || {
                for ((_, f), o) in phan.iter().zip(cua.iter_mut()) {
                    *o = Some(doc::bam(f).map(|x| x.0));
                }
            }));
        }
        for v in viec {
            let _ = v.join();
        }
    });
    ra.into_iter()
        .map(|x| x.unwrap_or_else(|| Err(Dung::Vo("RuntimeError: luồng băm dừng".to_string()))))
        .collect()
}

// ---------------------------------------------------------------- phiên đăng nhập
/// Chuỗi phiên app Bá Nin lưu trong Windows Credential Manager (`phien <máy chủ>.BaNin`, thân UTF-16LE); Err → nhường.
#[cfg(windows)]
fn phien_cua_app(may_chu: &str) -> Kq<Option<String>> {
    let dich = format!("phien {may_chu}.BaNin");
    let e = keyring::Entry::new_with_target(&dich, "BaNin", "BaNin").or_else(|_| nhuong("không mở được Credential Manager"))?;
    match e.get_password() {
        Ok(p) => Ok(Some(p)),
        Err(keyring::Error::NoEntry) => Ok(None),
        Err(_) => nhuong("không đọc được phiên trong Credential Manager"),
    }
}

#[cfg(not(windows))]
fn phien_cua_app(_may_chu: &str) -> Kq<Option<String>> {
    Ok(None)
}

// ---------------------------------------------------------------- lệnh
/// `[a-z0-9_]+/[a-z0-9_]+`
fn ma_dung(ma: &str) -> bool {
    let tot = |x: &str| !x.is_empty() && x.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'_');
    ma.split_once('/').is_some_and(|(a, b)| tot(a) && tot(b))
}

fn chay(ts: &ThamSo, mo: &mut MoMay<'_>) -> Kq<u8> {
    if ts.keo_ra_soat || ts.keo_khai_bao || ts.kiem_nham_so_thua {
        return nhuong("--keo-ra-soat / --keo-khai-bao / --kiem-nham-so-thua: bản Python đọc/ghi file của máy này");
    }
    let may_chu = ts.may_chu.trim_end_matches('/');
    let https = may_chu.starts_with("https://");
    if !(may_chu.starts_with("http://") || https && cfg!(windows)) || may_chu.contains(['?', '#']) {
        return nhuong("địa chỉ máy chủ bản Rust chưa gửi được");
    }
    if !ma_dung(&ts.ma) {
        return nhuong("mã địa bàn sai dạng");
    }
    let chuoi = match std::env::var(BIEN_PHIEN).ok().filter(|v| !v.is_empty()) {
        Some(v) => Some(v),
        None => phien_cua_app(may_chu)?,
    };
    let Some(chuoi) = chuoi else {
        return Err(Dung::Thoat(format!(
            "Chưa có phiên đăng nhập cho {may_chu} — mở app Bá Nin, nhập đúng địa chỉ máy chủ này và đăng nhập bằng Gmail quản trị; hoặc đặt \
             biến môi trường {BIEN_PHIEN}."
        )));
    };
    let c = CauHinh::nap().or_else(|e| nhuong(format!("cấu hình: {}", e.ten())))?;
    let goc = match &ts.goc {
        Some(g) => {
            let p = tep::path(g);
            if p.as_os_str() == "." { PathBuf::new() } else { p }
        }
        None => c.goc_du_an.clone(),
    };
    let dd = cua_dia_ban(&goc, &ts.ma).or_else(|_| nhuong("mã địa bàn lạ"))?;
    let mut cac_phien: Vec<String> = Vec::new();
    let them_phien = ts
        .phien
        .iter()
        .cloned()
        .chain(if ts.moi_phien { doc::cac_phien_co_bang(&dd) } else { Vec::new() });
    for p in them_phien {
        if !cac_phien.contains(&p) {
            cac_phien.push(p);
        }
    }
    for d in ts.tep.iter().chain(&ts.ho_so_quet).chain(&ts.don_ddk) {
        if d.contains('\0') {
            return nhuong("đường dẫn lạ");
        }
    }
    let dt = doc_truoc(&c, &goc, ts, &dd, &cac_phien)?;
    let Some(mut may) = mo(may_chu, &chuoi) else {
        return nhuong("không dựng được máy khách HTTP");
    };
    gui_di(ts, &dd, dt, may.as_mut()).map_err(|e| match e {
        Dung::Nhuong(l) => Dung::Nhuong(format!("{GIUA_LUOT}{l}")),
        e => e,
    })
}

/// Tiền tố lý do nhường sau khi đã gửi: in ra stderr để người chạy biết lượt chạy lại bằng bản Python.
const GIUA_LUOT: &str = "giữa lượt: ";

/// Phần gửi của lượt (sau khi đọc trước xong).
fn gui_di(ts: &ThamSo, dd: &CuaDiaBan, dt: DocTruoc, may: &mut dyn Gui) -> Kq<u8> {
    let mut l = Luot {
        gui: may,
        hong: Vec::new(),
    };
    day(&mut l, ts, dd, dt)?;
    let mut don_vi: Vec<String> = Vec::new();
    let co_nguon = if ts.moi_ho_so_quet {
        doc::cac_don_vi_co_nguon(&dd.input_ho_so)
    } else {
        Vec::new()
    };
    for d in ts.ho_so_quet.iter().cloned().chain(co_nguon) {
        if !don_vi.contains(&d) {
            don_vi.push(d);
        }
    }
    if (!don_vi.is_empty() || !ts.don_ddk.is_empty() || !ts.tep.is_empty() || ts.luu_tru) && !l.hong.iter().any(|(m, _)| m == "địa bàn")
    {
        let ds = l
            .gui
            .gui("GET", "/api/v1/dia-ban", Than::Rong)
            .map_err(|KhongDayDuoc(c)| Dung::Vo(format!("trung_tam.day_len.KhongDayDuoc: {c}")))?;
        let db_id = ds
            .ds()
            .unwrap_or_default()
            .iter()
            .find(|d| d.lay("ma").and_then(J::chu) == Some(ts.ma.as_str()))
            .map_or_else(|| "None".to_string(), |d| d.lay("id").map(s).unwrap_or_default());
        if !don_vi.is_empty() {
            day_ho_so_quet(&mut l, &db_id, &dd.input_ho_so, &don_vi, false, ts.go_file_khac)?;
        }
        if !ts.don_ddk.is_empty() {
            day_ho_so_quet(&mut l, &db_id, &dd.input_bieu_mau_da_ky, &ts.don_ddk, true, ts.go_file_khac)?;
        }
        if !ts.tep.is_empty() {
            let dat = DatTep {
                nhan: "tệp địa bàn",
                bo: &[],
                thieu_im: false,
                ghi_de_bao_cao_ngay: ts.ghi_de_bao_cao_ngay,
            };
            l.day_tep(&db_id, &dd.dir, &ts.tep, dat)?;
        }
        if ts.luu_tru {
            day_luu_tru(&mut l, &db_id, &dd.dir)?;
        }
    }
    let n = l.hong.len();
    println!(
        "{}",
        if n > 0 {
            format!("\nXong: {n} mục không đẩy được.")
        } else {
            "\nXong: đã đẩy hết.".to_string()
        }
    );
    Ok(u8::from(n > 0))
}

/// Chạy lệnh với máy khách `mo(may_chu, phien)` → mã thoát.
pub fn chay_voi(argv: &[String], mo: &mut MoMay<'_>) -> u8 {
    let Some(ts) = tham_so::doc(argv) else {
        ghi_ly_do("day-len", "tham số dạng chưa chắc");
        return MA_NHUONG;
    };
    match chay(&ts, mo) {
        Ok(m) => m,
        Err(Dung::Nhuong(ly_do)) => {
            if let Some(l) = ly_do.strip_prefix(GIUA_LUOT) {
                eprintln!("banin day-len: dừng giữa lượt ({l}) — chạy lại cả lượt bằng bản Python (đẩy lại không tạo trùng)");
            }
            ghi_ly_do("day-len", &ly_do);
            MA_NHUONG
        }
        Err(Dung::Vo(cau)) => {
            eprintln!("Traceback (most recent call last):\n{cau}");
            1
        }
        Err(Dung::Thoat(cau)) => {
            eprintln!("{cau}");
            1
        }
    }
}

/// `banin day-len …`
pub fn main(argv: &[String]) -> u8 {
    chay_voi(argv, &mut |may_chu, phien| {
        gui::May::moi(may_chu, phien).map(|m| Box::new(m) as Box<dyn Gui>)
    })
}
