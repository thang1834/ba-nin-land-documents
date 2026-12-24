//! Mã yêu cầu như `trung_tam/quan_sat.py`: header X-Request-Id hợp lệ thì giữ, không thì sinh 16 chữ số hex. Cửa đặt mã vào yêu cầu trước
//! khi chuyển sang Python (Python dùng lại đúng mã đó — một yêu cầu một mã trong nhật ký của cả hai bản) và vào mọi trả lời. Mọi dòng `ghi!`
//! trong lúc xử lý yêu cầu có đuôi ` · mã <mã>`.

use hyper::header::{HeaderMap, HeaderName};

pub const HEADER: HeaderName = HeaderName::from_static("x-request-id");

tokio::task_local! {
    static MA: String;
}

/// = quan_sat.VALID_REQUEST_ID: 1–64 ký tự chữ ASCII, số, `.`, `_`, `-`.
pub fn hop_le(ma: &[u8]) -> bool {
    (1..=64).contains(&ma.len()) && ma.iter().all(|b| b.is_ascii_alphanumeric() || matches!(b, b'.' | b'_' | b'-'))
}

/// Mã của yêu cầu theo header người gọi gửi (header đầu tiên, như Starlette).
pub fn nhan(h: &HeaderMap) -> String {
    match h.get(&HEADER).map(|v| v.as_bytes()) {
        Some(b) if hop_le(b) => String::from_utf8_lossy(b).into_owned(),
        _ => sinh(),
    }
}

fn sinh() -> String {
    let mut b = [0u8; 8];
    if getrandom::fill(&mut b).is_err() {
        let n = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_or(0, |d| d.as_nanos());
        b = (n as u64).to_be_bytes();
    }
    b.iter().map(|x| format!("{x:02x}")).collect()
}

/// Chạy `f` với mã này cho các dòng `ghi!`.
pub async fn trong<F: Future>(ma: String, f: F) -> F::Output {
    MA.scope(ma, f).await
}

/// Mã của yêu cầu đang xử lý (trống ngoài yêu cầu: lệnh nền, tác vụ tách riêng).
pub fn hien_tai() -> String {
    MA.try_with(String::clone).unwrap_or_default()
}

/// Đuôi của dòng nhật ký: ` · mã <mã>` trong lúc xử lý yêu cầu, trống ngoài yêu cầu.
pub fn duoi() -> String {
    MA.try_with(|m| format!(" · mã {m}")).unwrap_or_default()
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn nhan_hay_sinh_nhu_python() {
        let h = |v: &[u8]| {
            let mut h = HeaderMap::new();
            h.insert(HEADER, hyper::header::HeaderValue::from_bytes(v).unwrap());
            nhan(&h)
        };
        assert_eq!(h(b"abc-1.2_X"), "abc-1.2_X");
        assert_eq!(h(&[b'a'; 64]), "a".repeat(64));
        for la in [&b"a b"[..], &[b'a'; 65], b"a/b", b"\xc3\xa1", b""] {
            let m = h(la);
            assert!(
                m.len() == 16 && m.bytes().all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase()),
                "{m}"
            );
        }
        assert_ne!(nhan(&HeaderMap::new()), nhan(&HeaderMap::new()));
    }

    #[tokio::test]
    async fn duoi_chi_trong_yeu_cau() {
        assert_eq!(duoi(), "");
        assert_eq!(trong("m1".into(), async { duoi() }).await, " · mã m1");
    }
}
