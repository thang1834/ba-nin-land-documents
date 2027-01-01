//! Tầng gửi HTTP: trait `Gui` (test thay bằng trả lời ghi sẵn) và `GuiHttp` (reqwest, HTTP thường — không TLS).
//!
//! Hết giờ như `requests(timeout=t)`: chờ kết nối t giây và mỗi lần đọc t giây (không phải tổng). Không qua proxy (9router ở
//! 127.0.0.1). Mỗi lời gọi một runtime tokio một luồng và một client mới như `requests.post` không dùng Session — hàm chặn: gọi từ luồng
//! thường (trong tokio thì qua `spawn_blocking`).

use std::time::Duration;

use reqwest::header::{AUTHORIZATION, CONTENT_ENCODING, CONTENT_TYPE};

use crate::KhongChac;
use crate::tra_loi::PhanHoi;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PhuongThuc {
    Get,
    Post,
}

/// Một yêu cầu. `url` có thể mang khóa (Gemini `?key=`) và `bearer` là khóa: không ghi ra log (không có Debug).
pub struct YeuCau {
    pub phuong_thuc: PhuongThuc,
    pub url: String,
    /// Giá trị header Authorization (đã có "Bearer ")
    pub bearer: Option<String>,
    /// Thân JSON (Content-Type: application/json)
    pub than: Option<serde_json::Value>,
    /// Giây chờ (requests `timeout=`)
    pub cho: f64,
}

/// Gửi không xong.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum LoiGui {
    /// Lỗi mạng — tên lớp lỗi requests tương ứng (ReadTimeout, ConnectTimeout, ConnectionError, ChunkedEncodingError)
    Mang(&'static str),
    /// Yêu cầu bản Rust không dựng được như requests (header lạ…) — chưa gửi gì
    KhongChac(KhongChac),
}

/// Trần thân trả lời đọc vào RAM (#1029, như google::TRAN_THAN): nhà cung cấp chỉ trả JSON kết quả OCR, vài chục KB.
const TRAN_THAN: usize = 16 * 1024 * 1024;

pub trait Gui {
    fn gui(&self, yc: &YeuCau) -> Result<PhanHoi, LoiGui>;
}

/// URL bản Rust gửi được (http://, đọc được) — kiểm mọi nhà cung cấp TRƯỚC lời gọi đầu: https:// hay URL lạ thì bản Python làm cả
/// lượt, không để nửa chừng mới nhường. Lạ: tên / mật khẩu trong URL (requests thay Bearer bằng Basic, reqwest gửi cả hai), ký tự
/// requests mã hóa khác crate `url` (`%41` requests bỏ mã hóa, `|` `^` requests mã hóa…), ký tự ngoài ASCII in được.
pub fn url_gui_duoc(url: &str) -> bool {
    url.bytes().all(|b| b.is_ascii_graphic() && !b"\"%<>\\^`{|}".contains(&b))
        && reqwest::Url::parse(url)
            .is_ok_and(|u| u.scheme() == "http" && u.host_str().is_some() && u.username().is_empty() && u.password().is_none())
}

/// reqwest, không TLS.
#[derive(Clone, Copy, Debug, Default)]
pub struct GuiHttp;

fn loi_gui(e: &reqwest::Error) -> LoiGui {
    if e.is_builder() {
        LoiGui::KhongChac(KhongChac("reqwest không dựng được yêu cầu"))
    } else if e.is_redirect() {
        // reqwest dừng sau 10 lần chuyển hướng, requests sau 30 rồi báo TooManyRedirects
        LoiGui::KhongChac(KhongChac("chuyển hướng quá nhiều"))
    } else if e.is_timeout() {
        LoiGui::Mang(if e.is_connect() { "ConnectTimeout" } else { "ReadTimeout" })
    } else {
        LoiGui::Mang("ConnectionError")
    }
}

impl Gui for GuiHttp {
    fn gui(&self, yc: &YeuCau) -> Result<PhanHoi, LoiGui> {
        // requests (urllib3) báo ValueError khi timeout ≤ 0; reqwest thì hết giờ ngay
        if yc.cho.is_nan() || yc.cho <= 0.0 {
            return Err(LoiGui::KhongChac(KhongChac("thời gian chờ lạ")));
        }
        let cho = Duration::try_from_secs_f64(yc.cho).map_err(|_| LoiGui::KhongChac(KhongChac("thời gian chờ lạ")))?;
        let than = match &yc.than {
            Some(v) => Some(serde_json::to_vec(v).map_err(|_| LoiGui::KhongChac(KhongChac("thân JSON")))?),
            None => None,
        };
        let rt = tokio::runtime::Builder::new_current_thread()
            .enable_all()
            .build()
            .map_err(|_| LoiGui::KhongChac(KhongChac("không dựng được runtime")))?;
        rt.block_on(async {
            let kh = reqwest::Client::builder()
                .no_proxy()
                .connect_timeout(cho)
                .read_timeout(cho)
                .build()
                .map_err(|_| LoiGui::KhongChac(KhongChac("không dựng được client")))?;
            let mut rb = match yc.phuong_thuc {
                PhuongThuc::Get => kh.get(&yc.url),
                PhuongThuc::Post => kh.post(&yc.url),
            };
            if let Some(b) = &yc.bearer {
                rb = rb.header(AUTHORIZATION, b);
            }
            if let Some(t) = than {
                rb = rb.header(CONTENT_TYPE, "application/json").body(t);
            }
            let mut r = rb.send().await.map_err(|e| loi_gui(&e))?;
            let ma = r.status().as_u16();
            // thân nén (gzip, deflate…) requests tự giải, reqwest (không bật tính năng nén) thì không — máy chủ tự nén dù không xin
            if r.headers()
                .get_all(CONTENT_ENCODING)
                .iter()
                .any(|v| !v.as_bytes().trim_ascii().eq_ignore_ascii_case(b"identity"))
            {
                return Err(LoiGui::KhongChac(KhongChac("thân nén (Content-Encoding)")));
            }
            // http.client đọc header theo latin-1
            let loai: Vec<String> = r
                .headers()
                .get_all(CONTENT_TYPE)
                .iter()
                .map(|v| v.as_bytes().iter().map(|b| char::from(*b)).collect())
                .collect();
            // đọc thân hỏng: requests báo ConnectionError (hết giờ giữa chừng) hay ChunkedEncodingError (đứt).
            // #1029: đếm byte thực theo khúc, không xét Content-Length; vượt TRAN_THAN dừng đọc, báo như thân đứt
            // (ChunkedEncodingError) để chuyển nhà cung cấp khác thay vì nạp trọn thân phình vào RAM.
            let mut than = Vec::new();
            loop {
                match r.chunk().await {
                    Ok(Some(khuc)) => {
                        if than.len() + khuc.len() > TRAN_THAN {
                            return Err(LoiGui::Mang("ChunkedEncodingError"));
                        }
                        than.extend_from_slice(&khuc);
                    }
                    Ok(None) => break,
                    Err(e) => {
                        return Err(LoiGui::Mang(if e.is_timeout() {
                            "ConnectionError"
                        } else {
                            "ChunkedEncodingError"
                        }));
                    }
                }
            }
            Ok(PhanHoi {
                ma,
                loai_noi_dung: if loai.is_empty() { None } else { Some(loai.join(", ")) },
                than,
            })
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn than_chunked_vuot_tran_16mib_bi_chan_1029() {
        // #1029: thân chunked không Content-Length phình quá trần → lỗi mạng như thân đứt, không nạp trọn vào RAM.
        use std::io::{Read, Write};
        let Ok(nghe) = std::net::TcpListener::bind("127.0.0.1:0") else {
            return;
        };
        let cong = nghe.local_addr().map(|a| a.port()).unwrap_or_default();
        let chu = std::thread::spawn(move || {
            let Ok((mut s, _)) = nghe.accept() else { return };
            let (mut dau, mut b) = (Vec::new(), [0u8; 1]);
            while !dau.ends_with(b"\r\n\r\n") {
                if s.read_exact(&mut b).is_err() {
                    return;
                }
                dau.extend_from_slice(&b);
            }
            let _ = s
                .write_all(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n");
            let mot = vec![b'x'; 1024 * 1024];
            for _ in 0..17 {
                if s.write_all(format!("{:x}\r\n", mot.len()).as_bytes()).is_err()
                    || s.write_all(&mot).is_err()
                    || s.write_all(b"\r\n").is_err()
                {
                    return;
                }
            }
            let _ = s.write_all(b"0\r\n\r\n");
        });
        let yc = YeuCau {
            phuong_thuc: PhuongThuc::Get,
            url: format!("http://127.0.0.1:{cong}/v1/models"),
            bearer: None,
            than: None,
            cho: 30.0,
        };
        assert_eq!(GuiHttp.gui(&yc).err(), Some(LoiGui::Mang("ChunkedEncodingError")));
        let _ = chu.join();
    }
}
