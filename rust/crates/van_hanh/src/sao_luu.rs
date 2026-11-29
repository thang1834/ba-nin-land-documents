//! `sao-luu` và `khoi-phuc` (--liet-ke / --csdl / --kho-tep / --thu): pg_dump + gói cấu hình lên Drive, kho tệp chỉ tải phần Drive
//! chưa có, bỏ bản cũ vào thùng rác; khôi phục vào CSDL mới, thử khôi phục hằng tuần.

use std::collections::{BTreeSet, HashMap};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex, mpsc};
use std::time::Instant;

use regex::Regex;

use crate::bao;
use crate::drive::{self, DriveRest, LoiKho};
use crate::gio::Luc;
use crate::json::{self, Gt};
use crate::lenh::{self, TuyChon};
use crate::loi::{Kq, Loi, VaoRa};
use crate::ma_hoa;
use crate::moi::{self, Moi};
use crate::py;

pub const CSDL: &str = "banin";
const CSDL_THU: &str = "banin_khoi_phuc_thu";
/// = trung_tam.kho_drive.TEN_GOC
const TEN_GOC: &str = "Bá Nin — hệ thống (không sửa)";
const CON_HE_THONG: [&str; 2] = ["csdl", "kho_tep"];
const GOI_HE_THONG: [&str; 6] = [
    "/etc/banin/trung_tam.env",
    "/etc/banin/rust.env",
    "/etc/banin/cua_tuyen.txt",
    "/etc/caddy/Caddyfile",
    "/opt/banin/app/BAN",
    "/var/lib/banin/ban_app",
];
pub const GIU_GIO: usize = 48;
const SO_LUONG_TAI_LEN: usize = 6;
const MIME_THU_MUC: &str = "application/vnd.google-apps.folder";

pub fn la_sha(ten: &str) -> bool {
    ten.len() == 64 && ten.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
}

fn ten(f: &Gt) -> String {
    f.lay("name").map(Gt::str_py).unwrap_or_default()
}

fn id(f: &Gt) -> String {
    f.lay("id").map(Gt::str_py).unwrap_or_default()
}

fn cha(f: &Gt) -> Vec<String> {
    f.lay("parents")
        .map(|p| p.mang().iter().map(Gt::str_py).collect())
        .unwrap_or_default()
}

fn loai(f: &Gt) -> Option<String> {
    f.lay("properties").filter(|p| p.dung()).and_then(|p| p.lay("loai")).map(Gt::str_py)
}

// ---------- Drive ----------

/// (thư mục hệ thống | None, các thư mục con của nó) — `goc_he_thong`
fn goc_he_thong(dr: &mut DriveRest) -> Result<(Option<Gt>, Vec<Gt>), LoiKho> {
    let ds = dr.files_list(
        "mimeType = 'application/vnd.google-apps.folder' and trashed = false and properties has { key='banin_sao_luu' and value='1' }",
        "id,name,parents",
        Some("createdTime"),
    )?;
    let cac_id: BTreeSet<String> = ds.iter().map(id).collect();
    let goc: Vec<&Gt> = ds.iter().filter(|f| !cha(f).iter().any(|c| cac_id.contains(c))).collect();
    if goc.len() > 1 {
        let ds_ten = goc
            .iter()
            .map(|f| format!("\"{}\" ({})", ten(f), id(f)))
            .collect::<Vec<_>>()
            .join("; ");
        return Err(LoiKho {
            kieu: "RuntimeError".into(),
            cau: format!(
                "Drive có {} thư mục hệ thống (banin_sao_luu): {ds_ten} — dừng, không chọn bừa; giữ lại thư mục đang có kho_tep, \
                 bỏ thư mục kia rồi chạy lại",
                goc.len()
            ),
        });
    }
    let Some(g) = goc.first().map(|g| (*g).clone()) else {
        return Ok((None, Vec::new()));
    };
    let gid = id(&g);
    let con = ds.iter().filter(|f| cha(f).contains(&gid)).cloned().collect();
    Ok((Some(g), con))
}

/// (id hệ thống, csdl, kho_tep) — `cac_thu_muc(dr, tao)`
/// (id hệ thống, csdl, kho_tep)
type BaThuMuc = (Option<String>, Option<String>, Option<String>);

fn cac_thu_muc(dr: &mut DriveRest, tao: bool) -> Result<BaThuMuc, LoiKho> {
    let (goc, con) = goc_he_thong(dr)?;
    if goc.is_none() && !tao {
        return Ok((None, None, None));
    }
    let la: Vec<String> = con.iter().map(ten).filter(|t| !CON_HE_THONG.contains(&t.as_str())).collect();
    let thieu: Vec<&str> = CON_HE_THONG.into_iter().filter(|t| !con.iter().any(|f| ten(f) == *t)).collect();
    if !la.is_empty() && !thieu.is_empty() {
        let goc_ten = goc.as_ref().map(ten).unwrap_or_default();
        return Err(LoiKho {
            kieu: "RuntimeError".into(),
            cau: format!(
                "Không thấy thư mục {} trong \"{goc_ten}\" mà có thư mục lạ {} — đổi lại tên cũ trên Drive; không tạo thư mục thứ hai",
                py::repr_ds(&thieu.iter().map(|s| s.to_string()).collect::<Vec<_>>()),
                py::repr_ds(&la)
            ),
        });
    }
    let moi_tm = |dr: &mut DriveRest, ten_tm: &str, cha_tm: Option<&str>| -> Result<String, LoiKho> {
        let mut meta = Gt::doi();
        meta.dat("name", Gt::chuoi(ten_tm));
        meta.dat("mimeType", Gt::chuoi(MIME_THU_MUC));
        let mut pr = Gt::doi();
        pr.dat("banin_sao_luu", Gt::chuoi("1"));
        meta.dat("properties", pr);
        if let Some(c) = cha_tm {
            meta.dat("parents", Gt::Mang(vec![Gt::chuoi(c)]));
        }
        Ok(id(&dr.tao(&meta, "id")?))
    };
    let id_goc = match &goc {
        Some(g) => id(g),
        None => moi_tm(dr, TEN_GOC, None)?,
    };
    let mut ra = Vec::new();
    for t in CON_HE_THONG {
        let co = con.iter().find(|f| ten(f) == t).map(id);
        ra.push(match co {
            Some(i) => Some(i),
            None if tao => Some(moi_tm(dr, t, Some(&id_goc))?),
            None => None,
        });
    }
    let kho = ra.pop().flatten();
    let csdl = ra.pop().flatten();
    Ok((Some(id_goc), csdl, kho))
}

fn ban_trong(dr: &mut DriveRest, thu_muc: &str) -> Result<Vec<Gt>, LoiKho> {
    dr.files_list(
        &format!("'{thu_muc}' in parents and trashed = false"),
        "id,name,size,sha256Checksum,createdTime,properties",
        Some("name"),
    )
}

/// `chon_bo`: mỗi loại giữ `giu_gio` bản mới nhất + bản mới nhất của mỗi ngày trong `giu` ngày gần nhất.
pub fn chon_bo(cac_ban: &[Gt], giu: i64, giu_gio: usize) -> Vec<Gt> {
    let mau = Regex::new(r"(\d{4}-\d{2}-\d{2})_\d{4}").ok();
    let mut theo_loai: Vec<(String, Vec<Gt>)> = Vec::new();
    for b in cac_ban {
        let l = loai(b).unwrap_or_else(|| "?".into());
        match theo_loai.iter_mut().find(|(x, _)| *x == l) {
            Some((_, v)) => v.push(b.clone()),
            None => theo_loai.push((l, vec![b.clone()])),
        }
    }
    let mut bo = Vec::new();
    for (_, mut ds) in theo_loai {
        // sorted(…, reverse=True) ổn định: bản trùng tên giữ thứ tự cũ (không đảo trước — Python không đảo nhóm bằng nhau)
        ds.sort_by_key(|b| std::cmp::Reverse(ten(b)));
        let mut ngay: Vec<String> = Vec::new();
        for (i, b) in ds.iter().enumerate() {
            let t = ten(b);
            let n = mau
                .as_ref()
                .and_then(|m| m.captures(&t))
                .and_then(|c| c.get(1))
                .map_or(t.clone(), |m| m.as_str().into());
            if !ngay.contains(&n) {
                ngay.push(n);
                if (ngay.len() as i64) <= giu {
                    continue;
                }
            }
            if i >= giu_gio {
                bo.push(b.clone());
            }
        }
    }
    bo
}

/// `tep_kho`: {sha256: đường dẫn} các file `<2>/<2>/<sha256>` (tên tạm không tính).
pub fn tep_kho(goc: &Path) -> Vec<(String, PathBuf)> {
    let mut ra = Vec::new();
    let doc = |d: &Path| -> Vec<PathBuf> { fs::read_dir(d).map(|r| r.flatten().map(|e| e.path()).collect()).unwrap_or_default() };
    for a in doc(goc) {
        for b in doc(&a) {
            for c in doc(&b) {
                let t = c.file_name().map(|t| t.to_string_lossy().into_owned()).unwrap_or_default();
                if c.is_file() && la_sha(&t) && !ra.iter().any(|(x, _): &(String, PathBuf)| *x == t) {
                    ra.push((t, c));
                }
            }
        }
    }
    ra
}

/// `chua_len_drive`: số tệp kho trên đĩa quá `cham_gio` giờ mà chưa có dấu đã lên Drive.
pub fn chua_len_drive(goc: &Path, cham_gio: f64, luc: f64) -> usize {
    tep_kho(goc)
        .iter()
        .filter(|(sha, p)| {
            let cu = crate::gio::mtime(p).is_ok_and(|m| luc - m > cham_gio * 3600.0);
            cu && !goc.join(".drive").join(&sha[..2]).join(&sha[2..4]).join(sha).is_file()
        })
        .count()
}

/// `tep_thieu`: sha256 có trên đĩa mà Drive chưa có bản đúng nội dung.
pub fn tep_thieu(tren_dia: &[(String, PathBuf)], tren_drive: &[Gt]) -> Vec<String> {
    let da_co: BTreeSet<String> = tren_drive
        .iter()
        .filter(|f| match f.lay("sha256Checksum") {
            None | Some(Gt::Null) => true,
            Some(s) => s.str_py() == ten(f),
        })
        .map(ten)
        .collect();
    let tat_ca: BTreeSet<String> = tren_dia.iter().map(|(s, _)| s.clone()).collect();
    tat_ca.difference(&da_co).cloned().collect()
}

fn tai_len_kiem(dr: &mut DriveRest, nguon: &Path, meta: &Gt) -> Kq<Gt> {
    let f = dr.tai_len(nguon, meta, None, "id,name,size,sha256Checksum")?;
    let sha = drive::sha256_tep(nguon).os(nguon)?;
    if let Some(s) = f.lay("sha256Checksum").filter(|s| s.dung())
        && s.str_py() != sha
    {
        return Err(Loi::nem(
            "RuntimeError",
            format!(
                "{}: Drive nhận lệch nội dung (sha256 khác)",
                meta.lay("name").map(Gt::str_py).unwrap_or_default()
            ),
        ));
    }
    Ok(f)
}

type Lam<T, R> = Arc<dyn Fn(&mut DriveRest, &T) -> Kq<R> + Send + Sync>;

/// Chạy `viec` trên `so_luong` luồng, mỗi luồng một phiên Drive; kết quả xét theo thứ tự (như `ThreadPoolExecutor.map`): việc
/// nào hỏng thì các việc khác vẫn chạy hết rồi mới báo lỗi đầu tiên theo thứ tự.
fn song_song<T: Send + Sync + 'static, R: Send + 'static>(
    viec: Vec<T>,
    so_luong: usize,
    mo_drive: Arc<dyn Fn() -> Kq<DriveRest> + Send + Sync>,
    lam: Lam<T, R>,
    mut moi_kq: impl FnMut(usize, &R),
) -> Kq<()> {
    let n = viec.len();
    let viec = Arc::new(viec);
    let ke = Arc::new(AtomicUsize::new(0));
    let (tx, rx) = mpsc::channel::<(usize, Kq<R>)>();
    let mut luong = Vec::new();
    for _ in 0..so_luong.min(n) {
        let (viec, ke, tx, mo_drive, lam) = (viec.clone(), ke.clone(), tx.clone(), mo_drive.clone(), lam.clone());
        luong.push(std::thread::spawn(move || {
            let mut dr: Option<DriveRest> = None;
            loop {
                let i = ke.fetch_add(1, Ordering::SeqCst);
                let Some(v) = viec.get(i) else { break };
                if dr.is_none() {
                    match mo_drive() {
                        Ok(d) => dr = Some(d),
                        Err(e) => {
                            let _ = tx.send((i, Err(e)));
                            continue;
                        }
                    }
                }
                let kq = match dr.as_mut() {
                    Some(d) => lam(d, v),
                    None => continue,
                };
                let _ = tx.send((i, kq));
            }
        }));
    }
    drop(tx);
    let mut cho: HashMap<usize, Kq<R>> = HashMap::new();
    let mut loi: Option<Loi> = None;
    let mut ke_tiep = 0;
    for (i, kq) in rx {
        cho.insert(i, kq);
        while let Some(kq) = cho.remove(&ke_tiep) {
            ke_tiep += 1;
            match kq {
                Ok(r) if loi.is_none() => moi_kq(ke_tiep, &r),
                Ok(_) => {}
                Err(e) => {
                    if loi.is_none() {
                        loi = Some(e);
                    }
                }
            }
        }
    }
    for l in luong {
        let _ = l.join();
    }
    match loi {
        Some(e) => Err(e),
        None => Ok(()),
    }
}

/// `tai_len_song_song` → tổng số byte đã tải
fn tai_len_song_song(moi: &Moi, tm_kho: &str, viec: Vec<(String, PathBuf)>) -> Kq<u64> {
    let n = viec.len();
    let tm = tm_kho.to_string();
    let (tep_token, google) = (moi.p(moi::TEP_TOKEN), moi.google.clone());
    let lam = Arc::new(move |dr: &mut DriveRest, (sha, p): &(String, PathBuf)| -> Kq<u64> {
        let mut meta = Gt::doi();
        meta.dat("name", Gt::chuoi(sha.as_str()));
        meta.dat("parents", Gt::Mang(vec![Gt::chuoi(tm.as_str())]));
        let mut pr = Gt::doi();
        pr.dat("loai", Gt::chuoi("kho_tep"));
        meta.dat("properties", pr);
        let f = dr.tai_len(p, &meta, Some("application/octet-stream"), "id,sha256Checksum")?;
        if let Some(s) = f.lay("sha256Checksum").filter(|s| s.dung())
            && s.str_py() != *sha
        {
            return Err(Loi::nem(
                "RuntimeError",
                format!("Tệp kho {}…: Drive nhận lệch nội dung", py::dau(sha, 12)),
            ));
        }
        fs::metadata(p).map(|m| m.len()).os(p)
    });
    let mo = Arc::new(move || drive::mo(&tep_token, &google));
    let tong = Arc::new(Mutex::new(0u64));
    let bat_dau = Instant::now();
    let t2 = tong.clone();
    song_song(viec, SO_LUONG_TAI_LEN, mo, lam, move |i, so: &u64| {
        let mut t = t2.lock().unwrap_or_else(|e| e.into_inner());
        *t += *so;
        if i % 200 == 0 || i == n {
            let mb = *t as f64 / 1e6;
            let giay = bat_dau.elapsed().as_secs_f64().max(1.0);
            println!("kho tệp: {i}/{n} tệp, {mb:.0} MB, {:.1} MB/giây", mb / giay);
        }
    })?;
    let t = *tong.lock().unwrap_or_else(|e| e.into_inner());
    Ok(t)
}

// ---------- sao lưu ----------

fn dump_csdl(dich: &Path) -> Kq<()> {
    lenh::chay_ra_tep(&lenh::ds(&["runuser", "-u", "postgres", "--", "pg_dump", "-Fc", "-d", CSDL]), dich)
}

fn goi_he_thong(moi: &Moi, dich: &Path) -> Kq<()> {
    let cac: Vec<(PathBuf, String)> = GOI_HE_THONG
        .iter()
        .map(|d| (moi.p(d), d.trim_start_matches('/').to_string()))
        .filter(|(p, _)| p.exists())
        .collect();
    crate::tar::goi(dich, &cac).os(dich)
}

pub fn sao_luu(moi: &Moi, env: &[(String, String)], giu: i64) -> Kq<()> {
    let bat_dau = Instant::now();
    let mut tt = Gt::doi();
    tt.dat("luc", Gt::chuoi(Luc::bay_gio().isoformat()));
    // thiếu / sai khóa: dừng trước khi dump hay gọi Drive — không bao giờ tải bản thô lên
    let khoa = ma_hoa::doc_khoa(&ma_hoa::tep_khoa(moi, env))?;
    let mut dr = drive::mo(&moi.p(moi::TEP_TOKEN), &moi.google)?;
    let (_, tm_csdl, tm_kho) = cac_thu_muc(&mut dr, true)?;
    let (tm_csdl, tm_kho) = (tm_csdl.unwrap_or_default(), tm_kho.unwrap_or_default());
    let nhan = Luc::bay_gio().nhan_gio();
    {
        let tam = moi::ThuMucTam::tao(&moi.p(moi::THU_MUC_TT), "tmp")?;
        let tho = tam.0.join(format!("banin-{nhan}.dump"));
        dump_csdl(&tho)?;
        let dump = tam.0.join(format!("banin-{nhan}.dump{}", ma_hoa::DUOI_MA_HOA));
        ma_hoa::ma_hoa_tep(&tho, &dump, &khoa)?;
        fs::remove_file(&tho).os(&tho)?;
        let f = tai_len_kiem(&mut dr, &dump, &meta_ban(&dump, &tm_csdl, "csdl"))?;
        let byte = f
            .lay("size")
            .filter(|s| s.dung())
            .and_then(|s| s.str_py().parse::<i64>().ok())
            .unwrap_or_else(|| fs::metadata(&dump).map(|m| m.len() as i64).unwrap_or(0));
        let mut csdl = Gt::doi();
        csdl.dat("ten", Gt::chuoi(ten_tep(&dump)));
        csdl.dat("byte", Gt::nguyen(byte));
        tt.dat("csdl", csdl);
        // có chuỗi kết nối CSDL (trung_tam.env): cũng mã hóa, cùng khóa / cùng dạng tệp
        let goi_tho = tam.0.join(format!("he_thong-{nhan}.tar.gz"));
        goi_he_thong(moi, &goi_tho)?;
        let goi = tam.0.join(format!("he_thong-{nhan}.tar.gz{}", ma_hoa::DUOI_MA_HOA));
        ma_hoa::ma_hoa_tep(&goi_tho, &goi, &khoa)?;
        fs::remove_file(&goi_tho).os(&goi_tho)?;
        tai_len_kiem(&mut dr, &goi, &meta_ban(&goi, &tm_csdl, "he_thong"))?;
    }
    let tren_dia = tep_kho(&moi.p(moi::KHO_TEP));
    let tren_drive = ban_trong(&mut dr, &tm_kho)?;
    let thieu = tep_thieu(&tren_dia, &tren_drive);
    let viec: Vec<(String, PathBuf)> = thieu
        .iter()
        .filter_map(|sha| tren_dia.iter().find(|(s, _)| s == sha).cloned())
        .collect();
    let so_byte = tai_len_song_song(moi, &tm_kho, viec)?;
    let mut kho = Gt::doi();
    kho.dat("tren_dia", Gt::nguyen(tren_dia.len() as i64));
    kho.dat("tai_len", Gt::nguyen(thieu.len() as i64));
    kho.dat("byte_tai_len", Gt::nguyen(so_byte as i64));
    tt.dat("kho_tep", kho);
    let bo = chon_bo(&ban_trong(&mut dr, &tm_csdl)?, giu, GIU_GIO);
    for b in &bo {
        dr.vao_thung_rac(&id(b))?;
    }
    tt.dat("bo_vao_thung_rac", Gt::Mang(bo.iter().map(|b| Gt::chuoi(ten(b))).collect()));
    tt.dat("giay", Gt::So(py::tron_1(bat_dau.elapsed().as_secs_f64())));
    tt.dat("xong", Gt::Bool(true));
    moi::ghi_json(&moi.p(moi::THU_MUC_TT).join("sao_luu.json"), &tt)?;
    println!("{}", json::dumps(&tt, false, None));
    Ok(())
}

fn ten_tep(p: &Path) -> String {
    p.file_name().map(|t| t.to_string_lossy().into_owned()).unwrap_or_default()
}

fn meta_ban(p: &Path, thu_muc: &str, loai_ban: &str) -> Gt {
    let mut meta = Gt::doi();
    meta.dat("name", Gt::chuoi(ten_tep(p)));
    meta.dat("parents", Gt::Mang(vec![Gt::chuoi(thu_muc)]));
    let mut pr = Gt::doi();
    pr.dat("loai", Gt::chuoi(loai_ban));
    meta.dat("properties", pr);
    meta
}

/// `main` của sao-luu: hỏng thì ghi `loi_cuoi` vào trạng thái, báo ntfy, rồi để lỗi đi tiếp.
pub fn chay_sao_luu(moi: &Moi, env: &[(String, String)], giu: i64) -> Kq<()> {
    let kq = sao_luu(moi, env, giu);
    if let Err(e) = &kq {
        let tep = moi.p(moi::THU_MUC_TT).join("sao_luu.json");
        let mut tt = moi::doc_json(&tep).unwrap_or_else(Gt::doi);
        let mut lc = Gt::doi();
        lc.dat("luc", Gt::chuoi(Luc::bay_gio().isoformat()));
        lc.dat("loi", Gt::chuoi(e.ten_cau()));
        tt.dat("loi_cuoi", lc);
        moi::ghi_json(&tep, &tt)?;
        bao::gui_ntfy(env, "Bá Nin: sao lưu HỎNG", &e.ten_cau(), 4, &["warning"]);
    }
    kq
}

// ---------- khôi phục ----------

/// `_psql(sql, csdl)` → các dòng tách theo `|`
pub fn psql(sql: &str, csdl: &str) -> Kq<Vec<Vec<String>>> {
    let x = lenh::bat(
        &lenh::ds(&["runuser", "-u", "postgres", "--", "psql", "-XAtq", "-d", csdl, "-c", sql]),
        TuyChon {
            kiem: true,
            ..Default::default()
        },
    )?;
    Ok(py::splitlines(&x.ra_chu()?)
        .into_iter()
        .filter(|d| !d.is_empty())
        .map(|d| d.split('|').map(String::from).collect())
        .collect())
}

/// `_ten_sql`: tên ghép vào câu SQL (bảng, CSDL) chỉ nhận chữ ASCII, số, `_` (không bắt đầu bằng số) như `TEN_SQL.fullmatch`; tên lạ thì
/// dừng — không trích dẫn bằng cách nhân đôi dấu nháy (`\` trước `'` lọt qua khi máy chủ đặt standard_conforming_strings=off).
fn ten_sql<'a>(ten: &'a str, loai: &str) -> Kq<&'a str> {
    let mut b = ten.bytes();
    let dau = b.next().is_some_and(|c| c.is_ascii_alphabetic() || c == b'_');
    if dau && b.all(|c| c.is_ascii_alphanumeric() || c == b'_') {
        return Ok(ten);
    }
    // `{ten!a}`: ascii() chứ không repr() — tên có ký tự ngoài ASCII in trùng bản Python từng ký tự
    Err(Loi::Thoat(format!(
        "{loai} tên lạ {} — không ghép vào câu SQL (chỉ nhận chữ ASCII, số, _)",
        py::ascii_str(ten)
    )))
}

fn co_csdl(ten_csdl: &str) -> Kq<bool> {
    let ten = ten_sql(ten_csdl, "CSDL")?;
    Ok(!psql(&format!("select 1 from pg_database where datname = '{ten}'"), "postgres")?.is_empty())
}

/// Câu đếm của `dem_dong`; tên lạ → dừng trước khi gọi psql.
fn sql_dem_dong(bang: &[String]) -> Kq<String> {
    let mut cau = Vec::new();
    for b in bang {
        let b = ten_sql(b, "Bảng")?;
        cau.push(format!("select '{b}', count(*) from public.\"{b}\""));
    }
    Ok(cau.join(" union all "))
}

/// `dem_dong`: {bảng: số dòng} mọi bảng của schema public
fn dem_dong(csdl: &str) -> Kq<Vec<(String, i64)>> {
    // một cột: `|` trong tên là của tên (để tên đó bị từ chối nguyên vẹn)
    let bang: Vec<String> = psql("select tablename from pg_tables where schemaname = 'public' order by 1", csdl)?
        .into_iter()
        .map(|d| d.join("|"))
        .collect();
    if bang.is_empty() {
        return Ok(Vec::new());
    }
    let mut ra: Vec<(String, i64)> = Vec::new();
    for d in psql(&sql_dem_dong(&bang)?, csdl)? {
        let [b, n] = &d[..] else {
            return Err(Loi::nem(
                "ValueError",
                format!("too many values to unpack (expected 2, got {})", d.len()),
            ));
        };
        let n: i64 = py::strip(n)
            .parse()
            .map_err(|_| Loi::nem("ValueError", format!("invalid literal for int() with base 10: {}", py::repr_str(n))))?;
        match ra.iter_mut().find(|(x, _)| x == b) {
            Some((_, cu)) => *cu = n,
            None => ra.push((b.clone(), n)),
        }
    }
    Ok(ra)
}

/// `int(b.get('size') or 0)` của một bản trên Drive
fn co_ban(b: &Gt) -> i64 {
    b.lay("size")
        .filter(|s| s.dung())
        .map_or(Ok(0), |s| s.str_py().parse::<i64>())
        .unwrap_or(0)
}

/// `chon_ban_csdl(…, kiem_co=True)` khi không `--ban`: bản mới nhất nhỏ chưa tới một nửa bản lớn nhất → dừng, bắt chọn rõ (máy mới
/// dựng lại đã chạy sao-luu thì bản mới nhất là của CSDL trống — KT-7, 28/11/2026).
fn kiem_co_ban(ds: &[Gt], b: &Gt) -> Kq<()> {
    // max(…, key=cỡ): bằng nhau thì lấy bản đầu
    let mut lon: Option<&Gt> = None;
    for x in ds {
        if lon.is_none_or(|l| co_ban(x) > co_ban(l)) {
            lon = Some(x);
        }
    }
    let Some(lon) = lon else { return Ok(()) };
    let (co_b, co_lon) = (co_ban(b), co_ban(lon));
    if co_b * 2 < co_lon {
        return Err(Loi::Thoat(format!(
            "Bản CSDL mới nhất {} ({:.1} MB) chưa bằng một nửa bản lớn nhất {} ({:.1} MB) — có thể là bản của CSDL trống (máy mới đã \
             chạy sao-luu); chọn rõ bằng --ban <tên> (xem khoi-phuc --liet-ke)",
            ten(b),
            co_b as f64 / 1e6,
            ten(lon),
            co_lon as f64 / 1e6
        )));
    }
    Ok(())
}

/// `tai_ban_csdl`: tải một bản (mặc định mới nhất; `kiem_co`: xem kiem_co_ban) về `dich` → tên bản
fn tai_ban_csdl(dr: &mut DriveRest, ban: Option<&str>, dich: &Path, kiem_co: bool) -> Kq<String> {
    let (_, tm_csdl, _) = cac_thu_muc(dr, false)?;
    let Some(tm_csdl) = tm_csdl.filter(|t| !t.is_empty()) else {
        return Err(Loi::Thoat("Drive chưa có bản sao lưu nào (chưa chạy sao-luu lần nào?)".into()));
    };
    let mut ds: Vec<Gt> = ban_trong(dr, &tm_csdl)?
        .into_iter()
        .filter(|b| loai(b).as_deref() == Some("csdl"))
        .collect();
    if let Some(t) = ban.filter(|t| !t.is_empty()) {
        ds.retain(|b| ten(b) == t);
    }
    // max(…, key=tên): bằng nhau thì lấy bản đầu
    let mut chon: Option<&Gt> = None;
    for b in &ds {
        if chon.is_none_or(|c| ten(b) > ten(c)) {
            chon = Some(b);
        }
    }
    let Some(b) = chon else {
        return Err(Loi::Thoat(format!("Không có bản CSDL {} trên Drive", ban.unwrap_or(""))));
    };
    if kiem_co && ban.is_none_or(str::is_empty) {
        kiem_co_ban(&ds, b)?;
    }
    let sha = b.lay("sha256Checksum").filter(|s| s.dung()).map(Gt::str_py);
    dr.tai_ve(&id(b), dich, sha.as_deref())?;
    Ok(ten(b))
}

fn khoi_phuc_csdl(dump: &Path, ten_csdl: &str) -> Kq<()> {
    if co_csdl(ten_csdl)? {
        return Err(Loi::Thoat(format!(
            "CSDL {ten_csdl} đã có — khôi phục chỉ vào CSDL mới (xóa trước nếu chắc chắn: sudo -u postgres dropdb {ten_csdl})"
        )));
    }
    lenh::chay(&lenh::ds(&["runuser", "-u", "postgres", "--", "createdb", "-O", CSDL, ten_csdl]))?;
    lenh::chay_vao_tep(
        &lenh::ds(&[
            "runuser",
            "-u",
            "postgres",
            "--",
            "pg_restore",
            "--exit-on-error",
            "--no-owner",
            "--role",
            CSDL,
            "-d",
            ten_csdl,
        ]),
        dump,
    )
}

/// `tai_kho_tep(dr, dich, mau)` → (số tệp tải, số tệp trên Drive)
fn tai_kho_tep(moi: &Moi, dr: &mut DriveRest, dich: &Path, mau: Option<i64>) -> Kq<(usize, usize)> {
    let (_, _, tm_kho) = cac_thu_muc(dr, false)?;
    let mut ds = match tm_kho.filter(|t| !t.is_empty()) {
        Some(t) => ban_trong(dr, &t)?,
        None => Vec::new(),
    };
    let tong = ds.len();
    if let Some(m) = mau {
        if m < 0 {
            return Err(Loi::nem("ValueError", "Sample larger than population or is negative"));
        }
        // random.sample: k phần tử ngẫu nhiên, thứ tự ngẫu nhiên
        let k = (m as usize).min(ds.len());
        for i in 0..k {
            let j = i + moi::ngau_nhien((ds.len() - i) as u64) as usize;
            ds.swap(i, j);
        }
        ds.truncate(k);
    }
    let can: Vec<(String, String, PathBuf)> = ds
        .iter()
        .filter_map(|f| {
            let t = ten(f);
            let (a, b) = (t.get(..2).unwrap_or(&t), t.get(2..4).unwrap_or(""));
            let p = dich.join(a).join(b).join(&t);
            (la_sha(&t) && !p.is_file()).then(|| (id(f), t.clone(), p))
        })
        .collect();
    let so = can.len();
    let (tep_token, google) = (moi.p(moi::TEP_TOKEN), moi.google.clone());
    let mo = Arc::new(move || drive::mo(&tep_token, &google));
    let lam = Arc::new(|dr: &mut DriveRest, v: &(String, String, PathBuf)| -> Kq<()> {
        dr.tai_ve(&v.0, &v.2, Some(&v.1))?;
        Ok(())
    });
    song_song(can, SO_LUONG_TAI_LEN, mo, lam, |_, _| {})?;
    Ok((so, tong))
}

/// `thu_khoi_phuc`: bản mới nhất → CSDL tạm, so số dòng với CSDL đang chạy, tải thử vài tệp kho, dọn.
/// → đạt (không đạt: đã ghi thu_khoi_phuc.json, đã báo)
fn thu_khoi_phuc(moi: &Moi, env: &[(String, String)], mau: i64) -> Kq<bool> {
    let mut dr = drive::mo(&moi.p(moi::TEP_TOKEN), &moi.google)?;
    let mut kq = Gt::doi();
    kq.dat("luc", Gt::chuoi(Luc::bay_gio().isoformat()));
    fn xoa_thu() -> Kq<()> {
        if co_csdl(CSDL_THU)? {
            lenh::chay(&lenh::ds(&["runuser", "-u", "postgres", "--", "dropdb", CSDL_THU]))?;
        }
        Ok(())
    }
    xoa_thu()?;
    let (ban_thu, ban_that, dem_thu, dem_that, so, tong);
    {
        let tam = moi::ThuMucTam::tao(&moi.p(moi::THU_MUC_TT), "tmp")?;
        let dump = tam.0.join("thu.dump");
        let ten_ban = tai_ban_csdl(&mut dr, None, &dump, false)?;
        kq.dat("ban", Gt::chuoi(ten_ban.as_str()));
        let dump = ma_hoa::ban_de_khoi_phuc(moi, env, &dump, &ten_ban, None)?;
        let ben_trong = (|| -> Kq<_> {
            khoi_phuc_csdl(&dump, CSDL_THU)?;
            let a = psql("select version_num from alembic_version", CSDL_THU)?;
            let b = psql("select version_num from alembic_version", CSDL)?;
            Ok((a, b, dem_dong(CSDL_THU)?, dem_dong(CSDL)?))
        })();
        // try / finally: lỗi khi dọn thay lỗi bên trong (như Python)
        xoa_thu()?;
        let (a, b, c, d) = ben_trong?;
        (ban_thu, ban_that, dem_thu, dem_that) = (a, b, c, d);
        (so, tong) = tai_kho_tep(moi, &mut dr, &tam.0.join("kho"), Some(mau))?;
    }
    let mang = |v: &Vec<Vec<String>>| {
        Gt::Mang(
            v.iter()
                .map(|d| Gt::Mang(d.iter().map(|x| Gt::chuoi(x.as_str())).collect()))
                .collect(),
        )
    };
    kq.dat("ban_csdl", mang(&ban_thu));
    kq.dat("ban_csdl_dang_chay", mang(&ban_that));
    kq.dat("so_bang", Gt::nguyen(dem_thu.len() as i64));
    kq.dat("dong", Gt::nguyen(dem_thu.iter().map(|(_, n)| n).sum()));
    let lay = |v: &[(String, i64)], b: &str| v.iter().find(|(x, _)| x == b).map(|(_, n)| *n);
    let tat_ca: BTreeSet<&String> = dem_thu.iter().chain(dem_that.iter()).map(|(b, _)| b).collect();
    let mut lech = Gt::doi();
    for b in tat_ca {
        let (x, y) = (lay(&dem_thu, b), lay(&dem_that, b));
        if x != y {
            let g = |n: Option<i64>| n.map_or(Gt::Null, Gt::nguyen);
            lech.dat(b, Gt::Mang(vec![g(x), g(y)]));
        }
    }
    kq.dat("lech", lech);
    kq.dat("tep_mau", Gt::nguyen(so as i64));
    kq.dat("tep_tren_drive", Gt::nguyen(tong as i64));
    let mut loi = Vec::new();
    if dem_thu.is_empty() || ban_thu.is_empty() {
        loi.push("CSDL khôi phục không có bảng / không có bản migration".to_string());
    }
    let thieu: BTreeSet<&String> = dem_that
        .iter()
        .map(|(b, _)| b)
        .filter(|b| !dem_thu.iter().any(|(x, _)| x == *b))
        .collect();
    if !thieu.is_empty() {
        let ds: Vec<String> = thieu.into_iter().cloned().collect();
        loi.push(format!("thiếu bảng: {}", py::repr_ds(&ds)));
    }
    kq.dat("dat", Gt::Bool(loi.is_empty()));
    kq.dat("loi", Gt::Mang(loi.iter().map(|l| Gt::chuoi(l.as_str())).collect()));
    moi::ghi_json(&moi.p(moi::THU_MUC_TT).join("thu_khoi_phuc.json"), &kq)?;
    println!("{}", json::dumps(&kq, false, Some(1)));
    if !loi.is_empty() {
        bao::gui_ntfy(env, "Bá Nin: thử khôi phục KHÔNG đạt", &loi.join("; "), 4, &["warning"]);
    }
    Ok(loi.is_empty())
}

/// `chay_thu_khoi_phuc`: không đạt → mã thoát 1 (đã ghi kết quả, đã báo); hỏng giữa chừng (sai / thiếu khóa, Drive, pg_restore, bảng
/// tên lạ…) → ghi thu_khoi_phuc.json `dat: false` + câu lỗi, báo ntfy, để lỗi đi tiếp — như sao-luu.
pub fn chay_thu_khoi_phuc(moi: &Moi, env: &[(String, String)], mau: i64) -> Kq<()> {
    match thu_khoi_phuc(moi, env, mau) {
        Ok(true) => Ok(()),
        Ok(false) => Err(Loi::ThoatMa(1)),
        Err(e) => {
            let mut kq = Gt::doi();
            kq.dat("luc", Gt::chuoi(Luc::bay_gio().isoformat()));
            kq.dat("dat", Gt::Bool(false));
            kq.dat("loi", Gt::Mang(vec![Gt::chuoi(e.ten_cau())]));
            moi::ghi_json(&moi.p(moi::THU_MUC_TT).join("thu_khoi_phuc.json"), &kq)?;
            bao::gui_ntfy(env, "Bá Nin: thử khôi phục HỎNG", &e.ten_cau(), 4, &["warning"]);
            Err(e)
        }
    }
}

pub fn liet_ke(moi: &Moi) -> Kq<()> {
    let mut dr = drive::mo(&moi.p(moi::TEP_TOKEN), &moi.google)?;
    let (_, tm_csdl, tm_kho) = cac_thu_muc(&mut dr, false)?;
    if let Some(t) = tm_csdl.filter(|t| !t.is_empty()) {
        for b in ban_trong(&mut dr, &t)? {
            let co = b
                .lay("size")
                .filter(|s| s.dung())
                .map_or(Ok(0), |s| s.str_py().parse::<i64>())
                .unwrap_or(0);
            println!("{}\t{:.1} MB", ten(&b), co as f64 / 1e6);
        }
    }
    let n = match tm_kho.filter(|t| !t.is_empty()) {
        Some(t) => ban_trong(&mut dr, &t)?.len(),
        None => 0,
    };
    println!("kho tệp trên Drive: {n} tệp");
    Ok(())
}

pub fn khoi_phuc(moi: &Moi, env: &[(String, String)], csdl: Option<&str>, ban: Option<&str>, kho_tep: Option<&str>) -> Kq<()> {
    // tên lạ: dừng trước khi tải bản sao lưu về (co_csdl xét lại)
    if let Some(c) = csdl.filter(|c| !c.is_empty()) {
        ten_sql(c, "CSDL")?;
    }
    let mut dr = drive::mo(&moi.p(moi::TEP_TOKEN), &moi.google)?;
    if let Some(c) = csdl.filter(|c| !c.is_empty()) {
        let ten_ban = {
            let tam = moi::ThuMucTam::tao(&moi.p(moi::THU_MUC_TT), "tmp")?;
            let dump = tam.0.join("khoi_phuc.dump");
            let t = tai_ban_csdl(&mut dr, ban, &dump, true)?;
            khoi_phuc_csdl(&ma_hoa::ban_de_khoi_phuc(moi, env, &dump, &t, None)?, c)?;
            t
        };
        let dong: i64 = dem_dong(c)?.iter().map(|(_, n)| n).sum();
        println!("Đã khôi phục {ten_ban} vào CSDL {c}: {dong} dòng");
    }
    if let Some(k) = kho_tep.filter(|k| !k.is_empty()) {
        let (so, tong) = tai_kho_tep(moi, &mut dr, Path::new(k), None)?;
        println!("Kho tệp: tải {so} tệp mới / {tong} tệp trên Drive vào {k}");
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ban(id: &str, ten: &str, loai: &str) -> Gt {
        let mut b = Gt::doi();
        b.dat("id", Gt::chuoi(id));
        b.dat("name", Gt::chuoi(ten));
        let mut p = Gt::doi();
        p.dat("loai", Gt::chuoi(loai));
        b.dat("properties", p);
        b
    }

    #[test]
    fn chon_bo_nhu_python() {
        let mut ds: Vec<Gt> = (1..6)
            .map(|i| ban(&format!("c{i}"), &format!("banin-2026-11-{i:02}_0200.dump"), "csdl"))
            .collect();
        ds.extend((1..4).map(|i| ban(&format!("h{i}"), &format!("he_thong-2026-11-{i:02}_0200.tar.gz"), "he_thong")));
        let mut bo: Vec<String> = chon_bo(&ds, 2, 0).iter().map(id).collect();
        bo.sort();
        assert_eq!(bo, vec!["c1", "c2", "c3", "h1"]);
        assert!(chon_bo(&ds, 30, 48).is_empty());
        let ds: Vec<Gt> = (1..6)
            .flat_map(|d| (0..24).map(move |h| (d, h)))
            .map(|(d, h)| ban(&format!("{d}_{h:02}"), &format!("banin-2026-11-{d:02}_{h:02}05.dump"), "csdl"))
            .collect();
        let bo: BTreeSet<String> = chon_bo(&ds, 3, 30).iter().map(id).collect();
        let giu: BTreeSet<String> = ds.iter().map(id).filter(|i| !bo.contains(i)).collect();
        let mut mong: BTreeSet<String> = (0..24).map(|h| format!("5_{h:02}")).collect();
        mong.extend((18..24).map(|h| format!("4_{h:02}")));
        mong.insert("3_23".into());
        assert_eq!(giu, mong);
    }

    /// Tên bảng / CSDL lạ (rà soát bảo mật 28/11/2026): chỉ chữ ASCII, số, `_` mới ghép vào câu SQL; `'`, `"`, `\'`, `|`, dấu cách,
    /// chữ có dấu, số đầu → dừng như SystemExit của bản Python.
    #[test]
    fn ten_sql_tu_choi_ten_la() {
        let bang: Vec<String> = ["alembic_version", "HoSo", "_x1"].iter().map(|s| s.to_string()).collect();
        assert_eq!(
            sql_dem_dong(&bang).ok().as_deref(),
            Some(
                "select 'alembic_version', count(*) from public.\"alembic_version\" union all select 'HoSo', count(*) from \
                 public.\"HoSo\" union all select '_x1', count(*) from public.\"_x1\""
            )
        );
        for la in [
            "a'b",
            "x\"y",
            r"a\'; drop table ho_so; --",
            "c|d",
            "có dấu",
            "1a",
            "",
            "a b",
            "a\nb",
        ] {
            let Err(Loi::Thoat(c)) = ten_sql(la, "Bảng") else {
                panic!("{la:?} phải bị từ chối")
            };
            assert!(
                c.starts_with("Bảng tên lạ ") && c.ends_with(" — không ghép vào câu SQL (chỉ nhận chữ ASCII, số, _)"),
                "{c}"
            );
            assert!(sql_dem_dong(&["ho_so".to_string(), la.to_string()]).is_err());
        }
        assert!(matches!(ten_sql("x' or '1'='1", "CSDL"), Err(Loi::Thoat(_))));
    }

    /// Kiểm chéo #777: câu báo in tên bằng `ascii()` của Python — ký tự ngoài ASCII (kể cả thứ `repr` để nguyên: dấu cách không ngắt,
    /// ký tự không bề rộng, chữ số rộng) thành dãy thoát; xuống dòng cuối tên, chữ số Unicode không lọt.
    #[test]
    fn ten_sql_cau_bao_ascii_nhu_python() {
        // `~` = dấu `\` của dãy thoát
        for (ten, mong) in [
            ("a\u{a0}b", "'a~xa0b'"),
            ("a\u{200b}b", "'a~u200bb'"),
            ("a\u{ff11}", "'a~uff11'"),
            ("có", "'c~xf3'"),
            ("ho_so\n", "'ho_so~n'"),
            ("x' or '1'='1", r#""x' or '1'='1""#),
        ] {
            let mong = mong.replace('~', "\\");
            match ten_sql(ten, "CSDL") {
                Err(Loi::Thoat(c)) => assert_eq!(
                    c,
                    format!("CSDL tên lạ {mong} — không ghép vào câu SQL (chỉ nhận chữ ASCII, số, _)")
                ),
                _ => unreachable!("{ten:?} phải bị từ chối"),
            }
        }
    }

    /// KT-7: máy mới đã chạy sao-luu → bản mới nhất là của CSDL trống; nhỏ chưa tới một nửa bản lớn nhất thì dừng, bắt --ban.
    #[test]
    fn ban_moi_nhat_qua_nho_bat_chon_ro() {
        let co = |ten: &str, n: i64| {
            let mut b = ban(ten, ten, "csdl");
            b.dat("size", Gt::chuoi(n.to_string()));
            b
        };
        let ds = vec![
            co("banin-2026-11-01_0205.dump", 25_000_000),
            co("banin-2026-11-02_0205.dump", 40_000),
        ];
        let Err(Loi::Thoat(c)) = kiem_co_ban(&ds, &ds[1]) else {
            panic!("phải dừng")
        };
        assert_eq!(
            c,
            "Bản CSDL mới nhất banin-2026-11-02_0205.dump (0.0 MB) chưa bằng một nửa bản lớn nhất banin-2026-11-01_0205.dump (25.0 MB) \
             — có thể là bản của CSDL trống (máy mới đã chạy sao-luu); chọn rõ bằng --ban <tên> (xem khoi-phuc --liet-ke)"
        );
        let ds = vec![
            co("banin-2026-11-01_0205.dump", 25_000_000),
            co("banin-2026-11-02_0205.dump", 12_500_000),
        ];
        assert!(kiem_co_ban(&ds, &ds[1]).is_ok());
    }

    /// Hai bản trùng tên (chạy hai lần trong một phút): `sorted(…, reverse=True)` của Python giữ thứ tự Drive trả về giữa bản
    /// trùng tên — bản đứng trước là "bản mới nhất của ngày" được giữ, bản sau vào thùng rác (kiểm chéo 24/11/2026: bản Rust đảo).
    #[test]
    fn chon_bo_ban_trung_ten_giu_thu_tu_drive() {
        let mut ds = vec![
            ban("a", "banin-2026-11-01_0200.dump", "csdl"),
            ban("b", "banin-2026-11-01_0200.dump", "csdl"),
        ];
        ds.push(ban("c", "banin-2026-11-02_0200.dump", "csdl"));
        let bo: Vec<String> = chon_bo(&ds, 2, 0).iter().map(id).collect();
        assert_eq!(bo, vec!["b"]);
        let bo: Vec<String> = chon_bo(&ds, 1, 1).iter().map(id).collect();
        assert_eq!(bo, vec!["a", "b"]);
    }
}
