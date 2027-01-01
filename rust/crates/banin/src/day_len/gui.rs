//! Gửi yêu cầu tới máy chủ trung tâm như `day_len.tao_gui` (httpx): thân JSON gọn như `httpx` (`ensure_ascii=False`, dấu ngăn `,` `:`),
//! đường dẫn mã hóa như `httpx.URL`, header `Authorization: Bearer <phiên>`, chờ 600 giây (cộng thời gian gửi thân — [`May::han`]),
//! không theo chuyển hướng. Phản hồi:
//! `tra_loi` — mã ≥ 400 → [`KhongDayDuoc`] mang khóa `loi` của thân (hay "máy chủ trả mã N"); thân không phải JSON → `{}`.

use std::time::Duration;

use cau_hinh::json::{self, J, Tu};
use loi::py;

/// Một mục không đẩy được: câu máy chủ trả hay câu lỗi mạng (`day_len.KhongDayDuoc`).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct KhongDayDuoc(pub String);

/// Thân yêu cầu.
pub enum Than {
    Rong,
    /// `json=`: đã ghi gọn
    Json(String),
    /// `content=`
    Byte(Vec<u8>),
}

/// `gui(method, đường, json=None, content=None)`.
pub trait Gui {
    fn gui(&mut self, method: &str, duong: &str, than: Than) -> Result<J, KhongDayDuoc>;
}

/// `tra_loi(ma, r)`
pub fn tra_loi(ma: u16, than: &[u8]) -> Result<J, KhongDayDuoc> {
    let v = json::doc_byte(than).unwrap_or_else(|_| J::Tu(Tu::default()));
    if ma >= 400 {
        let loi = v.lay("loi").filter(|x| x.co()).map(J::str);
        return Err(KhongDayDuoc(loi.unwrap_or_else(|| format!("máy chủ trả mã {ma}"))));
    }
    Ok(v)
}

// ---------------------------------------------------------------- JSON gọn
/// Số thực không ghi được (`allow_nan=False`).
#[derive(Debug)]
pub struct SoLa;

/// `json.dumps(v, ensure_ascii=False, separators=(',', ':'), allow_nan=False)`
pub fn gon(v: &J) -> Result<String, SoLa> {
    let mut ra = String::new();
    ghi(v, &mut ra)?;
    Ok(ra)
}

fn ghi(v: &J, ra: &mut String) -> Result<(), SoLa> {
    match v {
        J::Rong => ra.push_str("null"),
        J::Dung(b) => ra.push_str(if *b { "true" } else { "false" }),
        J::Nguyen(n) => *ra += &n.to_string(),
        J::Lon(s) => *ra += s,
        J::Thuc(x) if !x.is_finite() => return Err(SoLa),
        J::Thuc(x) => *ra += &py::repr(*x),
        J::Chu(s) => chuoi(s, ra),
        J::Ds(d) => {
            ra.push('[');
            for (i, x) in d.iter().enumerate() {
                if i > 0 {
                    ra.push(',');
                }
                ghi(x, ra)?;
            }
            ra.push(']');
        }
        J::Tu(t) => {
            ra.push('{');
            for (i, (k, x)) in t.0.iter().enumerate() {
                if i > 0 {
                    ra.push(',');
                }
                chuoi(k, ra);
                ra.push(':');
                ghi(x, ra)?;
            }
            ra.push('}');
        }
    }
    Ok(())
}

/// Chuỗi JSON như `json.dumps(ensure_ascii=False)`.
fn chuoi(s: &str, ra: &mut String) {
    ra.push('"');
    for c in s.chars() {
        match c {
            '"' => ra.push_str("\\\""),
            '\\' => ra.push_str("\\\\"),
            '\n' => ra.push_str("\\n"),
            '\r' => ra.push_str("\\r"),
            '\t' => ra.push_str("\\t"),
            '\u{8}' => ra.push_str("\\b"),
            '\u{c}' => ra.push_str("\\f"),
            c if (c as u32) < 0x20 => *ra += &format!("\\u{:04x}", c as u32),
            c => ra.push(c),
        }
    }
    ra.push('"');
}

/// Có số thực NaN / vô cực ở đâu đó (httpx từ chối gửi).
pub fn co_so_la(v: &J) -> bool {
    match v {
        J::Thuc(x) => !x.is_finite(),
        J::Ds(d) => d.iter().any(co_so_la),
        J::Tu(t) => t.0.iter().any(|(_, x)| co_so_la(x)),
        _ => false,
    }
}

// ---------------------------------------------------------------- đường dẫn
/// Một đoạn tên đi vào đường dẫn (mã phiên, tên bảng) mà bản Rust mã hóa chắc như httpx: không có `%`, `#`, `?`, `\`, `^` (httpx để
/// nguyên, crate url của reqwest đổi thành %5E), ký tự điều khiển, không phải "." / "..".
pub fn doan_chac(s: &str) -> bool {
    !s.is_empty() && s != "." && s != ".." && !s.chars().any(|c| matches!(c, '%' | '#' | '?' | '\\' | '/' | '^') || c.is_control())
}

/// Đường dẫn như httpx (0.28) gửi — bộ ký tự đường dẫn WHATWG: byte điều khiển / khoảng trắng / ngoài ASCII và `"#<>?`{}` thành
/// `%XX`, còn lại (cả `[ ] ^ |`) giữ nguyên.
pub fn ma_hoa(duong: &str) -> String {
    let mut ra = String::with_capacity(duong.len());
    for b in duong.bytes() {
        if b > b' ' && b < 0x7f && !b"\"#<>?`{}".contains(&b) {
            ra.push(char::from(b));
        } else {
            ra += &format!("%{b:02X}");
        }
    }
    ra
}

// ---------------------------------------------------------------- HTTP thật
/// Máy khách HTTP (reqwest chặn): như `httpx.Client(base_url, headers={'Authorization': …}, timeout=600)`.
pub struct May {
    goc: String,
    phien: String,
    kh: reqwest::blocking::Client,
    cho: Duration,
}

/// `timeout=600` của httpx.
const CHO: Duration = Duration::from_secs(600);
/// Trần thân trả lời đọc vào RAM (#1029, như google::TRAN_THAN): máy chủ chỉ trả JSON trạng thái đẩy lên, vài KB.
const TRAN_THAN: usize = 16 * 1024 * 1024;
/// Tốc độ gửi thấp nhất tính vào hạn chờ của một yêu cầu (byte / giây) — xem [`May::han`].
const TOC_SAN: f64 = 16.0 * 1024.0;

impl May {
    /// `may_chu` đã bỏ "/" cuối; None khi không dựng được máy khách (bản Python làm).
    pub fn moi(may_chu: &str, phien: &str) -> Option<May> {
        May::moi_cho(may_chu, phien, CHO)
    }

    /// Như [`May::moi`] với hạn chờ `cho` thay 600 giây (test).
    pub fn moi_cho(may_chu: &str, phien: &str, cho: Duration) -> Option<May> {
        let kh = reqwest::blocking::Client::builder()
            .timeout(None)
            .connect_timeout(cho)
            .redirect(reqwest::redirect::Policy::none())
            .build()
            .ok()?;
        Some(May {
            goc: may_chu.to_string(),
            phien: phien.to_string(),
            kh,
            cho,
        })
    }

    /// Hạn chờ cả yêu cầu (gửi thân + chờ trả lời + đọc thân trả lời). httpx đặt 600 giây cho TỪNG lần kết nối / ghi / đọc — tải một
    /// tệp lớn qua mạng chậm mất hơn 600 giây vẫn được; reqwest chỉ có hạn cả yêu cầu, nên cộng thêm thời gian gửi thân ở tốc độ
    /// [`TOC_SAN`] (tệp 1 GB → ~18 giờ): máy chủ treo vẫn dừng được, tải chậm không bị cắt.
    fn han(&self, byte: usize) -> Duration {
        #[allow(clippy::cast_precision_loss)]
        let gui = Duration::from_secs_f64(byte as f64 / TOC_SAN);
        self.cho + gui
    }
}

/// `type(e).__name__` của lỗi httpx gần nhất.
fn ten_loi(e: &reqwest::Error) -> &'static str {
    if e.is_timeout() {
        if e.is_connect() { "ConnectTimeout" } else { "ReadTimeout" }
    } else if e.is_connect() {
        "ConnectError"
    } else if e.is_builder() {
        "UnsupportedProtocol"
    } else if e.is_body() || e.is_decode() {
        // thân trả lời dở: máy chủ đóng khi chưa đủ thân (hyper: io UnexpectedEof) → RemoteProtocolError như httpx; socket lỗi → ReadError
        let mut x: Option<&(dyn std::error::Error + 'static)> = std::error::Error::source(e);
        while let Some(y) = x {
            if let Some(io) = y.downcast_ref::<std::io::Error>() {
                return if io.kind() == std::io::ErrorKind::UnexpectedEof {
                    "RemoteProtocolError"
                } else {
                    "ReadError"
                };
            }
            x = y.source();
        }
        "RemoteProtocolError"
    } else {
        "RemoteProtocolError"
    }
}

impl Gui for May {
    fn gui(&mut self, method: &str, duong: &str, than: Than) -> Result<J, KhongDayDuoc> {
        let mang = |e: &reqwest::Error| KhongDayDuoc(format!("không tới được máy chủ ({})", ten_loi(e)));
        let url = format!("{}{}", self.goc, ma_hoa(duong));
        let m = reqwest::Method::from_bytes(method.as_bytes()).map_err(|_| KhongDayDuoc(format!("phương thức lạ {method}")))?;
        let mut yc = self.kh.request(m, url).header("Authorization", format!("Bearer {}", self.phien));
        yc = match than {
            Than::Rong => yc.timeout(self.han(0)),
            Than::Json(s) => yc
                .timeout(self.han(s.len()))
                .header("Content-Type", "application/json")
                .body(s.into_bytes()),
            Than::Byte(b) => yc.timeout(self.han(b.len())).body(b),
        };
        let mut r = yc.send().map_err(|e| mang(&e))?;
        let ma = r.status().as_u16();
        // #1029: thân trả lời chỉ là JSON trạng thái (vài KB); đọc tối đa trần + 1 byte thực qua Read::take, không xét
        // Content-Length (khai nhỏ / chunked không khai vẫn bị chặn), không nạp trọn thân phình vào RAM.
        let mut b = Vec::new();
        use std::io::Read as _;
        r.by_ref().take(TRAN_THAN as u64 + 1).read_to_end(&mut b).map_err(|e| {
            KhongDayDuoc(format!(
                "không tới được máy chủ ({})",
                if e.kind() == std::io::ErrorKind::UnexpectedEof {
                    "RemoteProtocolError"
                } else {
                    "ReadError"
                }
            ))
        })?;
        if b.len() > TRAN_THAN {
            return Err(KhongDayDuoc(format!(
                "máy chủ trả thân vượt trần {} MiB (#1029)",
                TRAN_THAN / 1024 / 1024
            )));
        }
        tra_loi(ma, &b)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn json_gon_nhu_httpx() {
        let mut t = Tu::default();
        t.dat("a", "rà \"x\"\n\u{1}");
        t.dat("b", J::Ds(vec![J::Thuc(1.0), J::Thuc(0.1), J::Nguyen(-3), J::Rong, J::Dung(true)]));
        assert_eq!(
            gon(&J::Tu(t)).ok().as_deref(),
            Some(r#"{"a":"rà \"x\"\n\u0001","b":[1.0,0.1,-3,null,true]}"#)
        );
        assert!(gon(&J::Thuc(f64::NAN)).is_err());
    }

    #[test]
    fn duong_nhu_httpx() {
        assert_eq!(
            ma_hoa("/api/v1/nhap/phien-ocr/3/bang/rà soát an đức.xlsx"),
            "/api/v1/nhap/phien-ocr/3/bang/r%C3%A0%20so%C3%A1t%20an%20%C4%91%E1%BB%A9c.xlsx"
        );
        assert!(!doan_chac("a%b") && !doan_chac("..") && !doan_chac("p^x") && doan_chac("ocr_thon_a") && doan_chac("p[1]"));
        // httpx 0.28: [ ] ^ | giữ nguyên, " < > ` { } khoảng trắng thành %XX
        assert_eq!(ma_hoa("/p/a[1]^|\"<>`{} ~"), "/p/a[1]^|%22%3C%3E%60%7B%7D%20~");
    }

    /// Máy chủ đọc thân chậm (mỗi lần đọc nhanh, cả thân lâu hơn hạn chờ): httpx (hạn từng lần ghi / đọc) gửi được — bản Rust cũng vậy.
    #[test]
    fn tai_cham_lau_hon_han_cho_van_duoc() {
        use std::io::{Read, Write};
        const CO: usize = 8 * 1024 * 1024;
        let Ok(nghe) = std::net::TcpListener::bind("127.0.0.1:0") else {
            return;
        };
        let cong = nghe.local_addr().map(|a| a.port()).unwrap_or_default();
        let chu = std::thread::spawn(move || -> std::io::Result<usize> {
            let (mut s, _) = nghe.accept()?;
            let (mut dau, mut b) = (Vec::new(), [0u8; 1]);
            while !dau.ends_with(b"\r\n\r\n") {
                s.read_exact(&mut b)?;
                dau.extend_from_slice(&b);
            }
            let (mut da, mut buf) = (0, vec![0u8; 128 * 1024]);
            while da < CO {
                let n = s.read(&mut buf)?;
                if n == 0 {
                    break;
                }
                da += n;
                std::thread::sleep(Duration::from_millis(50));
            }
            s.write_all(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 9\r\n\r\n{\"co\":1}\n")?;
            Ok(da)
        });
        let may = May::moi_cho(&format!("http://127.0.0.1:{cong}"), "p", Duration::from_secs(1));
        let kq = may.map(|mut m| m.gui("PUT", "/api/v1/nhap/tep/x", Than::Byte(vec![7u8; CO])));
        assert_eq!(kq.and_then(Result::ok).and_then(|v| v.lay("co").cloned()), Some(J::Nguyen(1)));
        assert_eq!(chu.join().ok().and_then(Result::ok), Some(CO));
    }

    #[test]
    fn than_chunked_vuot_tran_16mib_bi_chan_1029() {
        // #1029: không Content-Length (chunked) vẫn chặn theo byte thực; đúng trần thì đọc như cũ (thân không JSON → {}).
        use std::io::{Read, Write};
        let chay = |khuc: usize| {
            let nghe = std::net::TcpListener::bind("127.0.0.1:0").ok()?;
            let cong = nghe.local_addr().ok()?.port();
            let chu = std::thread::spawn(move || {
                let (mut s, _) = nghe.accept().ok()?;
                let (mut dau, mut b) = (Vec::new(), [0u8; 1]);
                while !dau.ends_with(b"\r\n\r\n") {
                    s.read_exact(&mut b).ok()?;
                    dau.extend_from_slice(&b);
                }
                s.write_all(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n")
                    .ok()?;
                let mot = vec![b'x'; 1024 * 1024];
                for _ in 0..khuc {
                    s.write_all(format!("{:x}\r\n", mot.len()).as_bytes()).ok()?;
                    s.write_all(&mot).ok()?;
                    s.write_all(b"\r\n").ok()?;
                }
                s.write_all(b"0\r\n\r\n").ok()?;
                Some(())
            });
            let mut may = May::moi(&format!("http://127.0.0.1:{cong}"), "p")?;
            let kq = may.gui("GET", "/api/v1/dia-ban", Than::Rong);
            let _ = chu.join();
            Some(kq)
        };
        assert_eq!(chay(16).and_then(Result::ok), Some(J::Tu(Tu::default())));
        match chay(17) {
            Some(Err(KhongDayDuoc(c))) => assert!(c.contains("16 MiB"), "{c}"),
            khac => panic!("{khac:?}"),
        }
    }

    #[test]
    fn tra_loi_nhu_python() {
        assert_eq!(
            tra_loi(200, b"{\"id\":3}").ok().and_then(|v| v.lay("id").cloned()),
            Some(J::Nguyen(3))
        );
        assert_eq!(tra_loi(409, b"{\"loi\":\"kh\xc3\xb4ng\"}"), Err(KhongDayDuoc("không".into())));
        assert_eq!(tra_loi(502, b"<html>"), Err(KhongDayDuoc("máy chủ trả mã 502".into())));
        assert_eq!(tra_loi(200, b""), Ok(J::Tu(Tu::default())));
    }
}
