//! Trạng thái file .dgn của một bộ bản đồ (scripts/kho/to_ban_do.py `xep_dgn` — dùng chung trang Quản trị → Bộ bản đồ trên máy và máy chủ
//! trung tâm): Đã đọc / Chưa đọc / Cần đọc lại / Lỗi, và tờ không rõ nguồn.

use crate::loi::{Kq, khong_chac};
use crate::py;

/// kho.to_ban_do.READABLE_EXTENSIONS: trạng thái file phải đọc (nút "Đọc N file cần đọc").
pub const CAN_DOC: [&str; 3] = ["Chưa đọc", "Cần đọc lại", "Lỗi"];

/// Một tờ đã đọc, theo nguồn .dgn ghi lúc đọc.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ToNguon {
    pub to: String,
    pub xuat_luc: String,
    pub loi: String,
    pub so_thua: i64,
    pub sha: String,
}

/// Một file .dgn đang có: tên, số byte, giờ sửa (giờ Việt Nam, không múi — dạng chuan_gio), sha256.
#[derive(Debug, Clone)]
pub struct TepDgn {
    pub ten: String,
    pub kich_thuoc: i64,
    pub sua_luc: String,
    pub sha: Option<String>,
}

#[derive(Debug, Clone)]
pub struct FileDgn {
    pub ten: String,
    pub kich_thuoc: i64,
    pub sua_luc: String,
    pub to: Vec<String>,
    pub so_thua: i64,
    pub trang_thai: &'static str,
    pub doc_luc: String,
    pub loi: Vec<String>,
}

/// Khóa xếp tờ: (không phải số, số, chữ).
fn khoa(t: &str) -> Kq<(bool, i64, String)> {
    if py::isdigit(t) {
        match py::so_nguyen(t) {
            Some(n) => Ok((false, n, String::new())),
            None => khong_chac("số tờ quá dài"),
        }
    } else {
        Ok((true, 0, t.to_string()))
    }
}

fn xep(ds: Vec<(ToNguon, String)>) -> Kq<Vec<(ToNguon, String)>> {
    let mut k = ds.into_iter().map(|x| Ok((khoa(&x.0.to)?, x))).collect::<Kq<Vec<_>>>()?;
    k.sort_by(|a, b| a.0.cmp(&b.0)); // ổn định như sorted()
    Ok(k.into_iter().map(|x| x.1).collect())
}

/// `datetime.fromisoformat` của dạng ngày giờ không múi → "YYYY-MM-DDTHH:MM:SS.ffffff" (so được như chữ). Dạng khác → nhường.
pub fn chuan_gio(s: &str) -> Kq<String> {
    let b = s.as_bytes();
    let so = |a: usize, n: usize| -> Option<u32> {
        let p = b.get(a..a + n)?;
        p.iter()
            .all(u8::is_ascii_digit)
            .then(|| p.iter().fold(0, |x, c| x * 10 + u32::from(c - b'0')))
    };
    // ngày có thật như datetime (năm từ 1, ngày theo tháng, 29/2 năm nhuận): '2026-02-30' bản Python lỗi → nhường
    let toi_da = |y: u32, m: u32| match m {
        4 | 6 | 9 | 11 => 30,
        2 if (y.is_multiple_of(4) && !y.is_multiple_of(100)) || y.is_multiple_of(400) => 29,
        2 => 28,
        _ => 31,
    };
    let ngay = (|| {
        let (y, m, d) = (so(0, 4)?, so(5, 2)?, so(8, 2)?);
        (b.get(4) == Some(&b'-') && b.get(7) == Some(&b'-') && y >= 1 && (1..=12).contains(&m) && (1..=toi_da(y, m)).contains(&d))
            .then_some((y, m, d))
    })();
    let Some((y, m, d)) = ngay else {
        return khong_chac("giờ đọc dạng lạ");
    };
    let (mut h, mut p, mut g, mut f) = (0, 0, 0, String::from("000000"));
    if b.len() > 10 {
        let ok = (|| {
            if !matches!(b.get(10), Some(b'T' | b' ')) {
                return None;
            }
            h = so(11, 2)?;
            if b.len() == 13 {
                return Some(());
            }
            (b.get(13) == Some(&b':')).then_some(())?;
            p = so(14, 2)?;
            if b.len() == 16 {
                return Some(());
            }
            (b.get(16) == Some(&b':')).then_some(())?;
            g = so(17, 2)?;
            if b.len() == 19 {
                return Some(());
            }
            (b.get(19) == Some(&b'.')).then_some(())?;
            let phan = s.get(20..)?;
            (!phan.is_empty() && phan.len() <= 6 && phan.bytes().all(|c| c.is_ascii_digit())).then_some(())?;
            f = format!("{phan:0<6}");
            Some(())
        })();
        if ok.is_none() || h > 23 || p > 59 || g > 59 {
            return khong_chac("giờ đọc dạng lạ");
        }
    }
    Ok(format!("{y:04}-{m:02}-{d:02}T{h:02}:{p:02}:{g:02}.{f}"))
}

/// (danh sách file, tờ không rõ nguồn kèm tên nguồn)
pub type XepDgn = (Vec<FileDgn>, Vec<(ToNguon, String)>);

/// `xep_dgn(files, theo_nguon)` → (danh sách file, tờ không rõ nguồn kèm tên nguồn). theo_nguon: {tên .dgn nguồn: [tờ]} theo thứ tự gặp.
pub fn xep_dgn(files: &[TepDgn], mut theo_nguon: Vec<(String, Vec<ToNguon>)>) -> Kq<XepDgn> {
    let mut ra = Vec::with_capacity(files.len());
    for f in files {
        let cac = match theo_nguon.iter().position(|(n, _)| *n == f.ten) {
            Some(i) => theo_nguon.remove(i).1,
            None => Vec::new(),
        };
        let cac: Vec<ToNguon> = xep(cac.into_iter().map(|t| (t, String::new())).collect())?
            .into_iter()
            .map(|x| x.0)
            .collect();
        let doc_luc = cac.iter().map(|t| t.xuat_luc.clone()).max().unwrap_or_default();
        let loi: Vec<String> = cac
            .iter()
            .filter(|t| !t.loi.is_empty())
            .map(|t| format!("tờ {}: {}", t.to, t.loi))
            .collect();
        let mut sha_doc: Vec<String> = cac.iter().filter(|t| !t.sha.is_empty()).map(|t| t.sha.to_lowercase()).collect();
        sha_doc.sort();
        sha_doc.dedup();
        let sha = f.sha.as_deref().filter(|s| !s.is_empty());
        let tt = if cac.is_empty() {
            "Chưa đọc"
        } else if !loi.is_empty() && loi.len() == cac.len() {
            "Lỗi"
        } else if let (false, Some(sha)) = (sha_doc.is_empty(), sha) {
            if sha_doc != [sha.to_lowercase()] {
                "Cần đọc lại"
            } else {
                "Đã đọc"
            }
        } else if !doc_luc.is_empty() && f.sua_luc > chuan_gio(&doc_luc)? {
            "Cần đọc lại"
        } else {
            "Đã đọc"
        };
        ra.push(FileDgn {
            ten: f.ten.clone(),
            kich_thuoc: f.kich_thuoc,
            sua_luc: f.sua_luc.clone(),
            to: cac.iter().map(|t| t.to.clone()).collect(),
            so_thua: cac.iter().map(|t| t.so_thua).sum(),
            trang_thai: tt,
            doc_luc,
            loi,
        });
    }
    let khong_ro = theo_nguon
        .into_iter()
        .flat_map(|(n, ds)| ds.into_iter().map(move |t| (t, n.clone())))
        .collect();
    Ok((ra, xep(khong_ro)?))
}

#[cfg(test)]
mod test {
    use super::*;

    fn to(so: &str, xuat: &str, loi: &str, sha: &str) -> ToNguon {
        ToNguon {
            to: so.into(),
            xuat_luc: xuat.into(),
            loi: loi.into(),
            so_thua: 2,
            sha: sha.into(),
        }
    }

    fn tep(ten: &str, sua: &str, sha: Option<&str>) -> TepDgn {
        TepDgn {
            ten: ten.into(),
            kich_thuoc: 10,
            sua_luc: chuan_gio(sua).unwrap(),
            sha: sha.map(Into::into),
        }
    }

    #[test]
    fn gio_nhu_fromisoformat() {
        assert_eq!(chuan_gio("2026-11-20").unwrap(), "2026-11-20T00:00:00.000000");
        assert_eq!(chuan_gio("2026-11-20 10:05:03.25").unwrap(), "2026-11-20T10:05:03.250000");
        assert_eq!(chuan_gio("2026-11-20T10:05").unwrap(), "2026-11-20T10:05:00.000000");
        assert!(chuan_gio("2026-11-20T10:05:00+07:00").is_err());
        assert!(chuan_gio("20/11/2026").is_err());
        assert_eq!(chuan_gio("2024-02-29").unwrap(), "2024-02-29T00:00:00.000000");
        for la in [
            "2026-02-29",
            "2026-02-30",
            "2026-04-31",
            "1900-02-29",
            "0000-01-01",
            "2026-11-20T24:00",
        ] {
            assert!(chuan_gio(la).is_err(), "{la}");
        }
    }

    #[test]
    fn trang_thai_tung_file() {
        let files = [
            tep("a.dgn", "2026-11-20T10:00:00", Some("AB")),
            tep("b.dgn", "2026-11-20T10:00:00", Some("cd")),
            tep("c.dgn", "2026-11-20T10:00:00", None),
            tep("d.dgn", "2026-11-20T10:00:00", None),
            tep("e.dgn", "2026-11-20T10:00:00", None),
        ];
        let nguon = vec![
            ("x.dgn".to_string(), vec![to("9", "", "", ""), to("10", "", "", "")]),
            (
                "a.dgn".to_string(),
                vec![to("12", "2026-11-19T09:00:00", "", "ab"), to("3", "2026-11-19T10:00:00", "", "")],
            ),
            ("b.dgn".to_string(), vec![to("4", "2026-11-21T09:00:00", "", "ab")]),
            ("c.dgn".to_string(), vec![to("5", "2026-11-19T09:00:00", "", "")]),
            ("d.dgn".to_string(), vec![to("6", "2026-11-19T09:00:00", "hỏng", "")]),
        ];
        let (ds, khong_ro) = xep_dgn(&files, nguon).unwrap();
        let tt: Vec<_> = ds.iter().map(|f| f.trang_thai).collect();
        assert_eq!(tt, ["Đã đọc", "Cần đọc lại", "Cần đọc lại", "Lỗi", "Chưa đọc"]);
        assert_eq!(ds[0].to, ["3", "12"]);
        assert_eq!((ds[0].doc_luc.as_str(), ds[0].so_thua), ("2026-11-19T10:00:00", 4));
        assert_eq!(ds[3].loi, ["tờ 6: hỏng"]);
        assert_eq!(
            khong_ro.iter().map(|(t, n)| (t.to.as_str(), n.as_str())).collect::<Vec<_>>(),
            [("9", "x.dgn"), ("10", "x.dgn")]
        );
    }
}
