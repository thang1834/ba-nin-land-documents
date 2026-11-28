//! Nhật ký quy chủ `ban_do/nhat_ky_quy_chu.xlsx` và áp giá trị mới nhất vào PHAN_LOAI_DAT.xlsx (scripts/quy_chu.py). Luồng ghi nền, khóa,
//! nhớ giờ sửa (`_MOC`) ở bản Python.

use std::collections::HashMap;
use std::path::Path;

use chrono::{NaiveDate, NaiveDateTime, NaiveTime};
use loi::chu::chuan_tdp;
use loi::gia::{Tu, V};
use xlsx::{Doi, GiaTri, Phong, So};

use crate::gia::{chu_o, chu_v};
use crate::{Kq, Loi, gia_tri_loi, khong_chac, loi_tep, ten, tep};

pub const SHEET: &str = "NHAT KY";
pub const COT: [&str; 9] = ["Thời điểm", "Máy", "TDP", "Phiên", "Sheet", "Mã tờ-thửa", "Cột", "Cũ", "Mới"];
/// Cột của file phân loại ghi qua nhật ký.
pub const COT_SUA: [&str; 3] = ["Tên chủ", "Ghi chú", "Thông tin chủ"];
pub const COT_MA: &str = "Mã tờ-thửa";
/// Cột Sheet của dòng quy chủ thửa ngoài danh sách phân loại.
pub const NGOAI_DS: &str = "Ngoài danh sách phân loại";
const RONG: [f64; 9] = [20.0, 12.0, 14.0, 18.0, 22.0, 12.0, 10.0, 30.0, 30.0];

/// Một dòng nhật ký: chữ theo [`COT`].
pub type Dong = Tu;

fn o<'a>(d: &'a Dong, k: &str) -> &'a str {
    d.lay(k).and_then(V::chu).unwrap_or_default()
}

/// `_mo_nhat_ky`: file hỏng / thiếu sheet → ValueError nêu tên file và cách sửa.
fn mo(path: &Path) -> Kq<(So<'static>, usize)> {
    tep::kiem_duoi(path)?;
    let so = tep::mo(tep::doc(path)?).map_err(|e| match tep::loi_mo(&e) {
        Some((loai, _)) => Loi::Py(cau_hinh::Loi::GiaTri(format!(
            "{} hỏng hoặc không phải file Excel ({loai}) — mở bản sao lưu, hoặc đổi tên file này để app tạo nhật ký mới",
            ten(path)
        ))),
        None => e,
    })?;
    match so.vi_tri(SHEET) {
        Some(i) => Ok((so, i)),
        None => {
            let co: Vec<&str> = so.cac_sheet().iter().map(|s| s.ten.as_str()).collect();
            gia_tri_loi(format!(
                "{} không có sheet \"{SHEET}\" (có: {}) — mở file trong Excel, đổi tên sheet về đúng \"{SHEET}\", lưu, đóng Excel rồi tải lại trang",
                ten(path),
                co.join(", ")
            ))
        }
    }
}

/// `doc_nhat_ky`: các dòng theo thứ tự ghi; chưa có file → [].
pub fn doc_nhat_ky(path: &Path) -> Kq<Vec<Dong>> {
    if !path.exists() {
        return Ok(Vec::new());
    }
    let (mut so, i) = mo(path)?;
    let hang = so.dong_ro(i, 1, true)?;
    let mut it = hang.iter();
    let dau: Vec<String> = it
        .next()
        .map(|h| h.iter().map(chu_o).collect::<Kq<_>>())
        .transpose()?
        .unwrap_or_default();
    let mut ra = Vec::new();
    for r in it {
        if r.is_empty() || r.iter().all(GiaTri::trong) {
            continue;
        }
        let mut d = Tu::default();
        for c in COT {
            let v = match dau.iter().position(|t| t == c).and_then(|j| r.get(j)) {
                Some(g) => chu_o(g)?,
                None => String::new(),
            };
            d.dat(c, v);
        }
        ra.push(d);
    }
    Ok(ra)
}

/// `ghi_nhat_ky`: thêm các dòng vào cuối nhật ký (thiếu Thời điểm / Máy thì điền `luc` / `may`); chưa có file thì tạo. Sao lưu đầu ngày,
/// ghi file tạm rồi thay. Khóa (`_KHOA_NK`) ở nơi gọi. `ra`: ghi ra file khác, không sao lưu.
pub fn ghi_nhat_ky(path: &Path, ra: Option<&Path>, dong: &[Tu], luc: &str, may: &str) -> Kq<()> {
    let (mut so, i) = if path.exists() {
        let x = mo(path)?;
        if ra.is_none() {
            tep::sao_luu_dau_ngay(path)?;
        }
        x
    } else {
        let mut so = So::moi(SHEET)?;
        let (ws, k) = so.sua(0)?;
        ws.them_dong(k, COT.iter().map(|c| GiaTri::Chu((*c).to_string())))?;
        let d = Doi::default()
            .phong(Phong {
                dam: true,
                ..Phong::default()
            })
            .nen("DDEBF7");
        for j in 1..=9 {
            ws.doi_kieu(k, 1, j, &d)?;
        }
        for (j, r) in (1..).zip(RONG) {
            ws.rong_cot(j, r);
        }
        ws.khoa_khung("A2")?;
        (so, 0)
    };
    {
        let (ws, k) = so.sua(i)?;
        for d in dong {
            let mut v = Vec::new();
            for c in COT {
                let s = d.lay(c).map(chu_v).transpose()?.unwrap_or_default();
                let s = match s.as_str() {
                    "" if c == "Thời điểm" => luc.to_string(),
                    "" if c == "Máy" => may.to_string(),
                    _ => s,
                };
                // ghi chú "=> ..." là chữ, không phải công thức
                v.push(if s.is_empty() { GiaTri::Rong } else { GiaTri::chu_thuan(&s)? });
            }
            ws.them_dong(k, v)?;
        }
    }
    if let Some(d) = path.parent() {
        std::fs::create_dir_all(d).map_err(loi_tep(d))?;
    }
    let b = if so.la_so_moi() { so.xong()? } else { xong(so)? };
    match ra {
        Some(ra) => std::fs::write(ra, &b).map_err(loi_tep(ra)),
        None => tep::ghi_qua_tam(path, &b, || Ok(())),
    }
}

fn xong(mut so: So<'_>) -> Kq<Vec<u8>> {
    so.tinh_lai_mac_dinh();
    let giay = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| i64::try_from(d.as_secs()).unwrap_or(0));
    so.dat_ngay_sua(giay)?;
    Ok(so.xong()?)
}

// ---------------------------------------------------------------- giá trị mới nhất
/// `datetime.fromisoformat(s).replace(tzinfo=None)`; None = ValueError. Dạng Python nhận mà ở đây chưa làm (tuần ISO, giờ viết liền…)
/// → KhongChac.
pub fn doc_luc(s: &str) -> Kq<Option<NaiveDateTime>> {
    let b = s.as_bytes();
    let so = |a: usize, n: usize| -> Option<u32> {
        let x = b.get(a..a + n)?;
        if x.iter().all(u8::is_ascii_digit) {
            std::str::from_utf8(x).ok()?.parse().ok()
        } else {
            None
        }
    };
    if b.len() < 7 || so(0, 4).is_none() {
        return Ok(None);
    }
    let (ngay, sau) = match (b.get(4), so(4, 4)) {
        (Some(b'-'), _) => match (so(5, 2), b.get(7), so(8, 2)) {
            (Some(m), Some(b'-'), Some(d)) => ((m, d), 10),
            _ if b.get(5) == Some(&b'W') => return khong_chac("tuần ISO"),
            _ => return Ok(None),
        },
        (Some(b'W'), _) => return khong_chac("tuần ISO"),
        (_, Some(_)) => match (so(4, 2), so(6, 2)) {
            (Some(m), Some(d)) => ((m, d), 8),
            _ => return Ok(None),
        },
        _ => return Ok(None),
    };
    let nam = i32::try_from(so(0, 4).unwrap_or(0)).unwrap_or(0);
    let Some(ngay) = NaiveDate::from_ymd_opt(nam, ngay.0, ngay.1).filter(|_| nam >= 1) else {
        return Ok(None);
    };
    if b.len() == sau {
        return Ok(Some(ngay.and_time(NaiveTime::MIN)));
    }
    // dấu ngăn một ký tự bất kỳ rồi HH:MM[:SS[.ffffff]] — dạng khác (múi giờ, viết liền, phần lẻ lạ) để bản Python đọc
    let gio = s.get(sau + s[sau..].chars().next().map_or(0, char::len_utf8)..).unwrap_or_default();
    let t = gio.as_bytes();
    let hai = |a: usize| -> Option<u32> {
        let x = t.get(a..a + 2)?;
        if x.iter().all(u8::is_ascii_digit) {
            std::str::from_utf8(x).ok()?.parse().ok()
        } else {
            None
        }
    };
    let (h, m, giay, le) = match t.len() {
        5 if t.get(2) == Some(&b':') => (hai(0), hai(3), Some(0), 0),
        8 if t.get(2) == Some(&b':') && t.get(5) == Some(&b':') => (hai(0), hai(3), hai(6), 0),
        15 if t.get(2) == Some(&b':') && t.get(5) == Some(&b':') && t.get(8) == Some(&b'.') => {
            let le = gio
                .get(9..)
                .filter(|x| x.bytes().all(|c| c.is_ascii_digit()))
                .and_then(|x| x.parse().ok());
            match le {
                Some(le) => (hai(0), hai(3), hai(6), le),
                None => return khong_chac("giờ lạ"),
            }
        }
        _ => return khong_chac("giờ lạ"),
    };
    match (h, m, giay) {
        (Some(h), Some(m), Some(gs)) => match ngay.and_hms_micro_opt(h, m, gs, le) {
            Some(x) => Ok(Some(x)),
            None => khong_chac("giờ ngoài khoảng"),
        },
        _ => khong_chac("giờ lạ"),
    }
}

/// `_theo_thoi_diem`: dòng xếp theo Thời điểm (ổn định); dòng không đọc được giờ đi theo dòng đọc được ngay trước.
pub fn theo_thoi_diem(nk: &[Dong]) -> Kq<Vec<&Dong>> {
    let mut khoa = Vec::with_capacity(nk.len());
    let mut truoc = NaiveDateTime::MIN;
    for d in nk {
        if let Some(t) = doc_luc(o(d, "Thời điểm"))? {
            truoc = t;
        }
        khoa.push(truoc);
    }
    let mut i: Vec<usize> = (0..nk.len()).collect();
    i.sort_by_key(|&x| khoa[x]);
    Ok(i.into_iter().map(|x| &nk[x]).collect())
}

/// `moi_nhat(nhat_ky, tdp)`: [(mã tờ-thửa, {cột: giá trị mới nhất, 'Thời điểm', 'TDP', 'Phiên'})] theo thứ tự gặp mã.
pub fn moi_nhat(nk: &[Dong], tdp: Option<&str>) -> Kq<Vec<(String, Tu)>> {
    let mut ra: Vec<(String, Tu)> = Vec::new();
    let mut cho: HashMap<String, usize> = HashMap::new();
    let tdp = tdp.filter(|t| !t.is_empty()).map(chuan_tdp);
    for d in theo_thoi_diem(nk)? {
        let (ma, cot) = (o(d, COT_MA), o(d, "Cột"));
        if ma.is_empty() || !COT_SUA.contains(&cot) || o(d, "Sheet") == NGOAI_DS {
            continue;
        }
        if let Some(t) = &tdp
            && !o(d, "TDP").is_empty()
            && chuan_tdp(o(d, "TDP")) != *t
        {
            continue;
        }
        let i = *cho.entry(ma.to_string()).or_insert_with(|| {
            ra.push((ma.to_string(), Tu::default()));
            ra.len() - 1
        });
        let r = &mut ra[i].1;
        dat(r, cot, o(d, "Mới"));
        for k in ["Thời điểm", "TDP", "Phiên"] {
            dat(r, k, o(d, k));
        }
    }
    Ok(ra)
}

fn dat(r: &mut Tu, k: &str, v: &str) {
    match r.0.iter_mut().find(|(x, _)| x == k) {
        Some((_, cu)) => *cu = V::from(v),
        None => r.0.push((k.to_string().into(), V::from(v))),
    }
}

/// `ngoai_danh_sach`: chỉ dòng của thửa ngoài danh sách phân loại.
pub fn ngoai_danh_sach(nk: &[Dong]) -> Kq<Vec<(String, Tu)>> {
    let mut ra: Vec<(String, Tu)> = Vec::new();
    let mut cho: HashMap<String, usize> = HashMap::new();
    for d in theo_thoi_diem(nk)? {
        let (ma, cot) = (o(d, COT_MA), o(d, "Cột"));
        if ma.is_empty() || !COT_SUA.contains(&cot) || o(d, "Sheet") != NGOAI_DS {
            continue;
        }
        let i = *cho.entry(ma.to_string()).or_insert_with(|| {
            ra.push((ma.to_string(), Tu::default()));
            ra.len() - 1
        });
        dat(&mut ra[i].1, cot, o(d, "Mới"));
        dat(&mut ra[i].1, "Thời điểm", o(d, "Thời điểm"));
    }
    Ok(ra)
}

// ---------------------------------------------------------------- áp vào file phân loại
/// Kết quả áp nhật ký.
#[derive(Debug, Default, PartialEq, Eq)]
pub struct KetQua {
    /// Số ô đã đổi.
    pub o: usize,
    /// Số thửa có ô đổi.
    pub thua: usize,
    /// Mã trong nhật ký không có trong file (xếp tăng).
    pub thieu: Vec<String>,
}

/// {tên cột: cột}
type CotTen = Vec<(String, u32)>;

/// `_dau_cot`: (dòng tiêu đề, {tên cột: cột}) — dòng có ô 'Mã tờ-thửa' trong 3 dòng đầu.
fn dau_cot(ws: &xlsx::Sheet) -> Kq<Option<(u32, CotTen)>> {
    let cc = ws.cot_cuoi();
    for r in 1..=3 {
        let ten: Vec<String> = ws.dong(r, cc, false)?.iter().map(chu_o).collect::<Kq<_>>()?;
        if ten.iter().any(|t| t == COT_MA) {
            let mut m: Vec<(String, u32)> = Vec::new();
            for (j, t) in (1..).zip(ten) {
                if t.is_empty() {
                    continue;
                }
                match m.iter_mut().find(|x| x.0 == t) {
                    Some(x) => x.1 = j,
                    None => m.push((t, j)),
                }
            }
            return Ok(Some((r, m)));
        }
    }
    Ok(None)
}

/// Thân `ap_dung` trong khóa file của nơi gọi: ghi giá trị `can` (kết quả [`moi_nhat`]) vào mọi sheet có cột 'Mã tờ-thửa'. `dau`
/// ((st_mtime_ns, st_size) lúc bắt đầu): file đổi trước khi thay → RuntimeError, không đè. `ra`: ghi ra file khác, không kiểm dấu,
/// không sao lưu.
pub fn ap_file(path: &Path, ra: Option<&Path>, can: &[(String, Tu)], dau: (i128, u64)) -> Kq<KetQua> {
    tep::kiem_duoi(path)?;
    let mut so = tep::mo(tep::doc(path)?)?;
    let tra: HashMap<&str, &Tu> = can.iter().map(|(m, t)| (m.as_str(), t)).collect();
    let (mut co, mut doi, mut so_o) = (std::collections::BTreeSet::new(), std::collections::BTreeSet::new(), 0);
    let trang: Vec<usize> = (0..so.cac_sheet().len()).filter(|&i| so.cac_sheet()[i].la_sheet).collect();
    for i in trang {
        let ws = so.sheet(i)?;
        let Some((hang_dau, cot)) = dau_cot(ws)? else { continue };
        let Some(c_ma) = cot.iter().find(|x| x.0 == COT_MA).map(|x| x.1) else {
            continue;
        };
        let mut sua = Vec::new();
        for r in hang_dau + 1..=ws.dong_cuoi() {
            let ma = chu_o(&ws.gia_tri(r, c_ma)?)?;
            let Some(gt) = tra.get(ma.as_str()) else { continue };
            co.insert(ma.clone());
            for c in COT_SUA {
                let (Some(moi), Some(j)) = (gt.lay(c).and_then(V::chu), cot.iter().find(|x| x.0 == c).map(|x| x.1)) else {
                    continue;
                };
                if chu_o(&ws.gia_tri(r, j)?)? != moi {
                    sua.push((r, j, moi));
                    so_o += 1;
                    doi.insert(ma.clone());
                }
            }
        }
        if !sua.is_empty() {
            let (ws, k) = so.sua(i)?;
            for (r, j, moi) in sua {
                let g = if moi.is_empty() { GiaTri::Rong } else { GiaTri::chu_thuan(moi)? };
                ws.dat(k, r, j, g)?;
            }
        }
    }
    let kq = KetQua {
        o: so_o,
        thua: doi.len(),
        thieu: can
            .iter()
            .map(|x| x.0.clone())
            .filter(|m| !co.contains(m))
            .collect::<std::collections::BTreeSet<_>>()
            .into_iter()
            .collect(),
    };
    if so_o == 0 {
        return Ok(kq);
    }
    let b = xong(so)?;
    if let Some(ra) = ra {
        std::fs::write(ra, &b).map_err(loi_tep(ra))?;
        return Ok(kq);
    }
    let con_nguyen = || -> Kq<()> {
        if tep::dau(path)? == dau {
            Ok(())
        } else {
            Err(Loi::Py(cau_hinh::Loi::Chay(format!(
                "{} vừa được ghi lại trong lúc áp nhật ký — thử lại",
                ten(path)
            ))))
        }
    };
    con_nguyen()?;
    tep::sao_luu_dau_ngay(path)?;
    tep::ghi_qua_tam(path, &b, con_nguyen)?;
    Ok(kq)
}
