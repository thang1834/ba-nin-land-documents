//! Thân multipart/form-data (tuyến nhận ảnh), chỉ dạng thường mà app / trình duyệt gửi: mở đầu đúng bằng ranh giới, mỗi phần chỉ có
//! Content-Disposition `form-data; name="…"` (+ `filename="…"`) và Content-Type, tên trường ASCII không ký tự thoát, không phần mở đầu /
//! kết thúc thừa. Dạng khác (Starlette + python-multipart đọc theo cách riêng, có thể báo 400 / 422) → nhường Python.

use hyper::header::{self, HeaderMap};

use crate::loi_api::{Kq, Loi};

const LA: Loi = Loi::Nhuong("multipart dạng lạ");
/// Starlette: phần không phải tệp tối đa 1 MB (max_part_size) — lớn hơn thì 400.
const TRUONG_TOI_DA: usize = 1024 * 1024;
/// Starlette (Request.form): tối đa 1.000 tệp và 1.000 trường chữ — hơn thì 400.
const SO_PHAN_TOI_DA: usize = 1000;

pub struct Phan<'a> {
    pub ten: &'a str,
    /// Có `filename` (UploadFile) hay không (chữ).
    pub la_tep: bool,
    pub du_lieu: &'a [u8],
}

/// Ranh giới từ Content-Type `multipart/form-data; boundary=…`.
fn ranh_gioi(dau: &HeaderMap) -> Kq<String> {
    let loai = dau
        .get(header::CONTENT_TYPE)
        .ok_or(Loi::Nhuong("thiếu Content-Type"))?
        .to_str()
        .map_err(|_| LA)?;
    let mut cac = loai.split(';');
    if !cac.next().unwrap_or_default().trim().eq_ignore_ascii_case("multipart/form-data") {
        return Err(Loi::Nhuong("Content-Type không phải multipart/form-data"));
    }
    let mut ra = None;
    for p in cac {
        let (k, v) = p.split_once('=').ok_or(LA)?;
        if k.trim().eq_ignore_ascii_case("boundary") {
            let v = v.trim();
            let v = v.strip_prefix('"').and_then(|x| x.strip_suffix('"')).unwrap_or(v);
            if ra.is_some() || v.is_empty() || v.len() > 70 || !v.bytes().all(|b| b.is_ascii_alphanumeric() || b"'()+_,-./:=?".contains(&b))
            {
                return Err(LA);
            }
            ra = Some(v.to_string());
        }
    }
    ra.ok_or(LA)
}

/// Các phần của thân, theo thứ tự gửi.
pub fn doc<'a>(dau: &HeaderMap, than: &'a [u8]) -> Kq<Vec<Phan<'a>>> {
    let rg = ranh_gioi(dau)?;
    let mo = format!("--{rg}\r\n");
    let mut con = than.strip_prefix(mo.as_bytes()).ok_or(LA)?;
    let ngan = regex::bytes::Regex::new(&regex::escape(&format!("\r\n--{rg}"))).map_err(|_| LA)?;
    let mut ra = Vec::new();
    loop {
        let het_dau = con.windows(4).position(|w| w == b"\r\n\r\n").ok_or(LA)?;
        let (ten, la_tep) = dau_phan(con.get(..het_dau).ok_or(LA)?)?;
        let sau_dau = con.get(het_dau + 4..).ok_or(LA)?;
        let m = ngan.find(sau_dau).ok_or(LA)?;
        let du_lieu = sau_dau.get(..m.start()).ok_or(LA)?;
        if !la_tep && du_lieu.len() > TRUONG_TOI_DA {
            return Err(LA);
        }
        ra.push(Phan { ten, la_tep, du_lieu });
        if ra.iter().filter(|p| p.la_tep == la_tep).count() > SO_PHAN_TOI_DA {
            return Err(LA);
        }
        let tiep = sau_dau.get(m.end()..).ok_or(LA)?;
        if let Some(x) = tiep.strip_prefix(b"\r\n") {
            con = x;
        } else if let Some(x) = tiep.strip_prefix(b"--") {
            return if x.is_empty() || x == b"\r\n" { Ok(ra) } else { Err(LA) };
        } else {
            return Err(LA);
        }
    }
}

/// Tuyến nhận tệp: multipart mà python-multipart báo lỗi (thiếu ranh giới, thân hỏng, quá nhiều phần…) hay form urlencoded là việc
/// của bản Python — từ 28/11/2026 (BM-11, trung_tam/tai_len.py) bản Python xác thực + kiểm quyền rồi mới đọc form (401 / 403 / 404 trước
/// 400); trước đó FastAPI đọc form trước mọi dependency. Bản Rust không viết lại lỗi đó: thân form mà bản Rust không đọc chắc được →
/// nhường ngay (Python trả đúng thứ tự của nó). Content-Type khác (hay không có): như thường.
pub fn hong_truoc_xac_thuc(dau: &HeaderMap, than: &[u8]) -> Kq<()> {
    let Some(loai) = dau.get(header::CONTENT_TYPE) else {
        return Ok(());
    };
    let loai = loai.to_str().map_err(|_| LA)?;
    match loai.split(';').next().unwrap_or_default().trim().to_ascii_lowercase().as_str() {
        "multipart/form-data" => doc(dau, than).map(|_| ()),
        "application/x-www-form-urlencoded" => Err(Loi::Nhuong("form urlencoded: Starlette đọc trước khi xác thực")),
        _ => Ok(()),
    }
}

/// Phần đầu của một phần → (tên trường, có filename).
fn dau_phan(dau: &[u8]) -> Kq<(&str, bool)> {
    let dau = std::str::from_utf8(dau).map_err(|_| LA)?;
    let mut ket: Option<(&str, bool)> = None;
    for dong in dau.split("\r\n") {
        let (k, v) = dong.split_once(':').ok_or(LA)?;
        if k.eq_ignore_ascii_case("content-type") {
            continue;
        }
        if !k.eq_ignore_ascii_case("content-disposition") || ket.is_some() {
            return Err(LA);
        }
        let mut cac = v.split(';').map(str::trim);
        if cac.next() != Some("form-data") {
            return Err(LA);
        }
        let (mut ten, mut tep) = (None, None);
        for p in cac {
            let (k, v) = p.split_once('=').ok_or(LA)?;
            let v = v.strip_prefix('"').and_then(|x| x.strip_suffix('"')).ok_or(LA)?;
            if v.contains(['"', '\\', '%']) || !v.is_ascii() || v.bytes().any(|b| b.is_ascii_control()) {
                return Err(LA);
            }
            match k {
                "name" if ten.is_none() => ten = Some(v),
                "filename" if tep.is_none() => tep = Some(v),
                _ => return Err(LA),
            }
        }
        let ten = ten.filter(|t| !t.is_empty()).ok_or(LA)?;
        if tep.is_some_and(str::is_empty) {
            return Err(LA);
        }
        ket = Some((ten, tep.is_some()));
    }
    ket.ok_or(LA)
}

/// Trường đúng một lần (lặp hay thiếu → None / lỗi để nhường).
pub fn mot<'a, 'b>(cac: &'b [Phan<'a>], ten: &str) -> Kq<Option<&'b Phan<'a>>> {
    let mut co = cac.iter().filter(|p| p.ten == ten);
    let p = co.next();
    if co.next().is_some() {
        return Err(Loi::Nhuong("trường multipart lặp"));
    }
    Ok(p)
}

#[cfg(test)]
mod test {
    use super::*;

    fn dau(ct: &str) -> HeaderMap {
        let mut h = HeaderMap::new();
        h.insert(header::CONTENT_TYPE, ct.parse().unwrap());
        h
    }

    #[test]
    fn doc_dang_thuong() {
        let than = b"--abc\r\nContent-Disposition: form-data; name=\"loai\"\r\n\r\ntruoc\r\n--abc\r\nContent-Disposition: form-data; name=\"anh\"; filename=\"a.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n\xff\xd8\xff\r\n--ab\r\n--abc--\r\n";
        let cac = doc(&dau("multipart/form-data; boundary=abc"), than).unwrap();
        assert_eq!(cac.len(), 2);
        assert_eq!((cac[0].ten, cac[0].la_tep, cac[0].du_lieu), ("loai", false, &b"truoc"[..]));
        assert_eq!(
            (cac[1].ten, cac[1].la_tep, cac[1].du_lieu),
            ("anh", true, &b"\xff\xd8\xff\r\n--ab"[..])
        );
        assert!(mot(&cac, "anh").unwrap().is_some() && mot(&cac, "khong").unwrap().is_none());
        let q = doc(&dau("Multipart/Form-Data; boundary=\"abc\""), than).unwrap();
        assert_eq!(q.len(), 2);
    }

    #[test]
    fn dang_la_thi_nhuong() {
        let ok = "--b\r\nContent-Disposition: form-data; name=\"x\"\r\n\r\n1\r\n--b--";
        assert!(doc(&dau("multipart/form-data; boundary=b"), ok.as_bytes()).is_ok());
        for (ct, than) in [
            ("multipart/mixed; boundary=b", ok),
            ("multipart/form-data", ok),
            ("multipart/form-data; boundary=b", &format!("x\r\n{ok}")),
            ("multipart/form-data; boundary=b", &format!("{ok}xx")),
            (
                "multipart/form-data; boundary=b",
                "--b\r\nContent-Disposition: form-data; name=\"x\"\r\n\r\n1",
            ),
            (
                "multipart/form-data; boundary=b",
                "--b\r\nContent-Disposition: form-data; name=x\r\n\r\n1\r\n--b--",
            ),
            (
                "multipart/form-data; boundary=b",
                "--b\r\nContent-Disposition: form-data; name=\"x\"; filename*=utf-8''a\r\n\r\n1\r\n--b--",
            ),
            (
                "multipart/form-data; boundary=b",
                "--b\r\nContent-Transfer-Encoding: base64\r\nContent-Disposition: form-data; name=\"x\"\r\n\r\nMQ==\r\n--b--",
            ),
            (
                "multipart/form-data; boundary=b",
                "--b\r\nContent-Disposition: form-data; name=\"x\"; filename=\"\"\r\n\r\n1\r\n--b--",
            ),
        ] {
            assert!(doc(&dau(ct), than.as_bytes()).is_err(), "{ct} {than:?}");
        }
        let lap = "--b\r\nContent-Disposition: form-data; name=\"x\"\r\n\r\n1\r\n--b\r\nContent-Disposition: form-data; name=\"x\"\r\n\r\n2\r\n--b--";
        let cac = doc(&dau("multipart/form-data; boundary=b"), lap.as_bytes()).unwrap();
        assert!(mot(&cac, "x").is_err());
    }

    #[test]
    fn form_hong_thi_nhuong_truoc_xac_thuc() {
        let ok = "--b\r\nContent-Disposition: form-data; name=\"x\"\r\n\r\n1\r\n--b--";
        assert!(hong_truoc_xac_thuc(&dau("multipart/form-data; boundary=b"), ok.as_bytes()).is_ok());
        assert!(hong_truoc_xac_thuc(&HeaderMap::new(), b"rac").is_ok());
        assert!(hong_truoc_xac_thuc(&dau("application/json"), b"rac").is_ok());
        for (ct, than) in [
            ("multipart/form-data; boundary=b", "rac"),
            ("Multipart/Form-Data", ok),
            ("multipart/form-data; boundary=b", ""),
            ("application/x-www-form-urlencoded", "a=1"),
        ] {
            assert!(hong_truoc_xac_thuc(&dau(ct), than.as_bytes()).is_err(), "{ct} {than:?}");
        }
        let nhieu: String = (0..=SO_PHAN_TOI_DA)
            .map(|i| format!("--b\r\nContent-Disposition: form-data; name=\"x{i}\"\r\n\r\n1\r\n"))
            .collect();
        assert!(doc(&dau("multipart/form-data; boundary=b"), format!("{nhieu}--b--").as_bytes()).is_err());
    }
}
