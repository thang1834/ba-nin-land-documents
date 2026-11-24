//! Báo: ntfy (tin JSON), Healthchecks, nhịp báo (mới / nhắc lại / đã ổn) — `gui_ntfy`, `goi_healthchecks`, `xet_bao` của bản Python.

use crate::gio::Luc;
use crate::http::{self, Than, YeuCau};
use crate::json::{self, Gt};
use crate::moi;

pub const NHAC_LAI_GIO: f64 = 6.0;

/// `gui_ntfy`: in `[báo] tiêu đề: nội dung`, rồi đăng lên chủ đề NTFY_URL. Không có NTFY_URL / gửi lỗi → False, không làm hỏng lệnh.
pub fn gui_ntfy(env: &[(String, String)], tieu_de: &str, noi_dung: &str, muc: i64, the: &[&str]) -> bool {
    println!("[báo] {tieu_de}: {noi_dung}");
    let Some(url) = moi::lay(env, "NTFY_URL").filter(|u| !u.is_empty()) else {
        return false;
    };
    let url = url.trim_end_matches('/');
    let (goc, chu_de) = match url.rfind('/') {
        Some(i) => (&url[..i], &url[i + 1..]),
        None => ("", url),
    };
    let mut than = Gt::doi();
    than.dat("topic", Gt::chuoi(chu_de));
    than.dat("title", Gt::chuoi(tieu_de));
    than.dat("message", Gt::chuoi(noi_dung));
    than.dat("priority", Gt::nguyen(muc));
    than.dat("tags", Gt::Mang(the.iter().map(|t| Gt::chuoi(*t)).collect()));
    let b = json::dumps(&than, true, None);
    let yc = YeuCau::new("POST", format!("{goc}/"), (15.0, 15.0))
        .header("Content-Type", "application/json")
        .than(Than::Byte(b.as_bytes()));
    match http::gui(&yc, None) {
        Ok(r) => r.ok(),
        Err(e) => {
            println!("[báo] không gửi được ntfy: {e}");
            false
        }
    }
}

/// `goi_healthchecks`: GET HC_URL khi ổn, POST HC_URL/fail (thân = câu lỗi) khi có chuyện.
pub fn goi_healthchecks(env: &[(String, String)], loi: Option<&str>) {
    let Some(url) = moi::lay(env, "HC_URL").filter(|u| !u.is_empty()) else {
        return;
    };
    let kq = match loi.filter(|l| !l.is_empty()) {
        Some(l) => {
            let yc = YeuCau::new("POST", format!("{}/fail", url.trim_end_matches('/')), (10.0, 10.0)).than(Than::Byte(l.as_bytes()));
            http::gui(&yc, None)
        }
        None => http::gui(&YeuCau::new("GET", url, (10.0, 10.0)), None),
    };
    if let Err(e) = kq {
        println!("[báo] không gọi được Healthchecks: {e}");
    }
}

/// Tin cần gửi: ('moi' | 'con' | 'het', khóa, câu)
pub type Tin = (&'static str, String, String);

/// `xet_bao(cu, van_de, luc)` → (trạng thái mới, tin)
pub fn xet_bao(cu: &Gt, van_de: &[(String, String)], luc: Luc, nhac_lai_giay: f64) -> (Gt, Vec<Tin>) {
    let mut moi = Gt::doi();
    let mut tin = Vec::new();
    let t = luc.timestamp();
    for (k, cau) in van_de {
        match cu.lay(k) {
            None => {
                let mut x = Gt::doi();
                x.dat("tu", Gt::thuc(t));
                x.dat("gui", Gt::thuc(t));
                x.dat("cau", Gt::chuoi(cau));
                moi.dat(k, x);
                tin.push(("moi", k.clone(), cau.clone()));
            }
            Some(truoc) => {
                let mut x = truoc.clone();
                if !x.la_doi() {
                    x = Gt::doi();
                }
                let gui = truoc.lay("gui").and_then(Gt::so).unwrap_or(0.0);
                if t - gui >= nhac_lai_giay {
                    x.dat("gui", Gt::thuc(t));
                    x.dat("cau", Gt::chuoi(cau));
                    tin.push(("con", k.clone(), cau.clone()));
                } else {
                    x.dat("cau", Gt::chuoi(cau));
                }
                moi.dat(k, x);
            }
        }
    }
    if let Gt::Doi(ds) = cu {
        for (k, truoc) in ds {
            if !van_de.iter().any(|(x, _)| x == k) {
                tin.push(("het", k.clone(), truoc.lay("cau").map(Gt::str_py).unwrap_or_default()));
            }
        }
    }
    (moi, tin)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn luc(phut: i64) -> Luc {
        Luc(1_763_172_000_000_000 + phut * 60_000_000)
    }

    #[test]
    fn moi_nhac_lai_da_on() {
        let vd = |c: &str| vec![("dia".to_string(), c.to_string())];
        let (tt, tin) = xet_bao(&Gt::doi(), &vd("đĩa 90%"), luc(0), 6.0 * 3600.0);
        assert_eq!(tin, vec![("moi", "dia".into(), "đĩa 90%".into())]);
        let (tt, tin) = xet_bao(&tt, &vd("đĩa 91%"), luc(5), 6.0 * 3600.0);
        assert!(tin.is_empty());
        let (tt, tin) = xet_bao(&tt, &vd("đĩa 92%"), luc(360), 6.0 * 3600.0);
        assert_eq!(tin, vec![("con", "dia".into(), "đĩa 92%".into())]);
        assert_eq!(tt.lay("dia").map(|x| x.khoa()), Some(vec!["tu", "gui", "cau"]));
        let (tt, tin) = xet_bao(&tt, &[], luc(420), 6.0 * 3600.0);
        assert_eq!(tin, vec![("het", "dia".into(), "đĩa 92%".into())]);
        assert_eq!(tt, Gt::doi());
    }
}
