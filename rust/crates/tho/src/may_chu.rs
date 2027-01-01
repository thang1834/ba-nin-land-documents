//! Gọi API máy chủ trung tâm (`tho.MayChu`): base_url + `Authorization: Bearer <khóa>`, lỗi mạng / 502–504 thử lại 3 lần (ngủ 2, 4
//! giây), lệnh ghi gửi lại đúng Idempotency-Key; 409 `mat_viec` → [`Loi::Mat`]. Hết giờ như httpx.Timeout(60, read=900).

use std::fmt;
use std::io::Write;
use std::path::Path;
use std::time::Duration;

use cau_hinh::json::{self, J, Tu};
use reqwest::Method;

use crate::py;

pub const GIAY_THUE: i64 = 300;

/// Trần thân trả lời JSON đọc vào RAM (#1029, như google::TRAN_THAN): API máy chủ chỉ trả JSON việc / trạng thái,
/// tệp lớn đi `tai_ve` ghi thẳng ra đĩa. Đếm byte thực theo khúc, không xét Content-Length.
const TRAN_THAN: usize = 16 * 1024 * 1024;

/// Lỗi của một việc (MatViec / LoiMayChu / lỗi khác của bản Python).
#[derive(Debug, Clone)]
pub enum Loi {
    /// Máy chủ báo máy này không còn giữ việc (409 mat_viec).
    Mat(String),
    /// Gọi máy chủ không được — câu cho người đọc nhật ký; `ma`: mã HTTP (None: không tới được).
    MayChu { cau: String, ma: Option<u16> },
    /// Lỗi không lường trước (file, tiến trình con…) — việc báo lỗi thử lại được.
    Khac(String),
    /// Gói vùng tạm máy chủ gửi có thứ máy thợ không nhận (`tho.GoiLa`) — việc báo lỗi kèm lý do, không chạy gì, không thử lại.
    GoiLa(String),
}

impl fmt::Display for Loi {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Loi::Mat(c) | Loi::MayChu { cau: c, .. } | Loi::Khac(c) | Loi::GoiLa(c) => f.write_str(c),
        }
    }
}

impl Loi {
    pub fn may_chu(cau: impl Into<String>) -> Loi {
        Loi::MayChu { cau: cau.into(), ma: None }
    }
}

impl From<std::io::Error> for Loi {
    fn from(e: std::io::Error) -> Loi {
        Loi::Khac(format!("{} ({e})", ten_loi_io(&e)))
    }
}

fn ten_loi_io(e: &std::io::Error) -> &'static str {
    match e.kind() {
        std::io::ErrorKind::NotFound => "FileNotFoundError",
        std::io::ErrorKind::PermissionDenied => "PermissionError",
        _ => "OSError",
    }
}

pub type Kq<T> = Result<T, Loi>;

/// Tên lớp lỗi httpx gần nhất (câu "không tới được máy chủ (…)").
fn ten_loi_mang(e: &reqwest::Error) -> &'static str {
    if e.is_timeout() {
        if e.is_connect() { "ConnectTimeout" } else { "ReadTimeout" }
    } else if e.is_connect() {
        "ConnectError"
    } else if e.is_body() || e.is_decode() {
        "ReadError"
    } else if e.is_builder() {
        "UnsupportedProtocol"
    } else {
        "RemoteProtocolError"
    }
}

/// Địa chỉ máy chủ đủ an toàn để gửi mã ghép / nhận khóa thợ và nhị phân: `https://…`, hay `http://` tới chính máy này (localhost,
/// 127.0.0.0/8, [::1] — máy chủ thử). `http://` tới máy khác thì kẻ đứng giữa đọc được khóa và thay được nhị phân. Địa chỉ có tên người
/// dùng / mật khẩu, tham số hay `#` → không (tránh dạng `http://127.0.0.1@máy-khác`).
pub fn kenh_an_toan(dia_chi: &str) -> bool {
    let Ok(u) = reqwest::Url::parse(dia_chi.trim()) else {
        return false;
    };
    if !u.username().is_empty() || u.password().is_some() || u.query().is_some() || u.fragment().is_some() {
        return false;
    }
    // host_str: tên miền chữ thường, IPv4 đã chuẩn hóa (cả dạng số `2130706433`), IPv6 trong ngoặc vuông
    match (u.scheme(), u.host_str()) {
        ("https", Some(h)) => !h.is_empty(),
        ("http", Some(h)) => {
            h == "localhost"
                || h.trim_start_matches('[')
                    .trim_end_matches(']')
                    .parse::<std::net::IpAddr>()
                    .is_ok_and(|ip| ip.is_loopback())
        }
        _ => false,
    }
}

pub struct MayChu {
    goc: String,
    chuoi: String,
    kh: reqwest::Client,
    rt: tokio::runtime::Runtime,
    /// giây ngủ trước lần thử lại thứ k (k = 1, 2): 2·k như bản Python; test đặt 0
    nghi_thu: f64,
}

/// Thân trả về: JSON đọc được, không thì {} như `r.json()` hỏng của bản Python.
fn doc_than(b: &[u8]) -> J {
    json::doc_byte(b).unwrap_or(J::Tu(Tu::default()))
}

fn loi_tu_than(ma: u16, than: &J, co_ma: bool) -> Loi {
    if ma == 409 && than.lay("ma").and_then(J::chu) == Some("mat_viec") {
        return Loi::Mat(than.lay("loi").filter(|l| l.co()).map_or_else(|| "mất việc".to_string(), J::str));
    }
    let cau = than
        .lay("loi")
        .filter(|l| l.co())
        .map_or_else(|| format!("máy chủ trả mã {ma}"), J::str);
    Loi::MayChu {
        cau,
        ma: co_ma.then_some(ma),
    }
}

impl MayChu {
    pub fn moi(may_chu: &str, chuoi: &str) -> Kq<MayChu> {
        let rt = tokio::runtime::Builder::new_multi_thread()
            .worker_threads(2)
            .enable_all()
            .build()
            .map_err(|e| Loi::Khac(format!("không dựng được runtime ({e})")))?;
        // không theo chuyển hướng (như httpx của bản Python): khóa thợ, việc và bộ nhị phân tự cập nhật chỉ đi / đến đúng máy chủ đang nối
        let kh = reqwest::Client::builder()
            .connect_timeout(Duration::from_secs(60))
            .read_timeout(Duration::from_secs(900))
            .redirect(reqwest::redirect::Policy::none())
            .build()
            .map_err(|e| Loi::Khac(format!("không dựng được máy khách HTTP ({e})")))?;
        Ok(MayChu {
            goc: may_chu.trim_end_matches('/').to_string(),
            chuoi: chuoi.to_string(),
            kh,
            rt,
            nghi_thu: 2.0,
        })
    }

    #[cfg(test)]
    pub fn khong_nghi(mut self) -> MayChu {
        self.nghi_thu = 0.0;
        self
    }

    /// Ctrl+C → thoát mã 0 (KeyboardInterrupt của bản Python).
    pub fn khi_ngat(&self) {
        self.rt.spawn(async {
            if tokio::signal::ctrl_c().await.is_ok() {
                std::process::exit(0);
            }
        });
    }

    /// Kênh tới máy chủ này có đủ an toàn để nhận nhị phân / gửi mã ghép không ([`kenh_an_toan`]).
    pub fn kenh_an_toan(&self) -> bool {
        kenh_an_toan(&self.goc)
    }

    /// Máy chủ là http tới chính máy này (máy chủ thử) — chỉ khi đó máy thợ tin thêm khóa ký thử (cap_nhat::ky::BIEN_KHOA_THU).
    pub fn http_may_nay(&self) -> bool {
        self.goc.trim().get(..7).is_some_and(|s| s.eq_ignore_ascii_case("http://")) && kenh_an_toan(&self.goc)
    }

    fn url(&self, duong: &str) -> String {
        format!("{}/{}", self.goc, duong.trim_start_matches('/'))
    }

    /// Một lời gọi → thân JSON. `json` / `content`: thân gửi; `khoa_lap`: gửi Idempotency-Key (một khóa cho cả các lần thử lại).
    pub fn goi(&self, pt: Method, duong: &str, json: Option<&J>, content: Option<Vec<u8>>, khoa_lap: bool) -> Kq<J> {
        self.goi_dau(pt, duong, json, content, khoa_lap).map_err(|(e, _)| e)
    }

    /// Gọi tuyến CHỈ có ở cửa Rust (vd `POST /tho/viec/{id}/anh-xong`, Idempotency-Key): 404 mà trả lời có header `x-banin-cua` (cửa
    /// Rust trả lời — việc / trang không còn) → [`Loi::Mat`] (thôi làm, không thử lại); 404 không có header (cửa chết hay chưa bật, Python
    /// không có tuyến) → lỗi máy chủ như thường (việc báo lỗi kèm thử lại — số lần làm lại có trần `viec.SO_LAN_TOI_DA` của máy chủ).
    pub fn goi_chi_rust(&self, pt: Method, duong: &str, json: &J) -> Kq<J> {
        match self.goi_dau(pt, duong, Some(json), None, true) {
            Ok(j) => Ok(j),
            Err((Loi::MayChu { cau, ma: Some(404) }, true)) => Err(Loi::Mat(cau)),
            Err((e, _)) => Err(e),
        }
    }

    /// [`MayChu::goi`] kèm cờ: trả lời lỗi có header `x-banin-cua` (cửa Rust trả lời) không.
    fn goi_dau(&self, pt: Method, duong: &str, json: Option<&J>, content: Option<Vec<u8>>, khoa_lap: bool) -> Result<J, (Loi, bool)> {
        let khoa = if khoa_lap {
            Some(py::uuid4().map_err(|e| (Loi::from(e), false))?)
        } else {
            None
        };
        let than_gui = json.map(|j| json::ghi(j, None, false).into_bytes());
        let thu = 3;
        let mut kq = None;
        for lan in 0..thu {
            let mut rb = self.kh.request(pt.clone(), self.url(duong)).bearer_auth(&self.chuoi);
            if let Some(k) = &khoa {
                rb = rb.header("Idempotency-Key", k);
            }
            if let Some(b) = &than_gui {
                rb = rb.header("Content-Type", "application/json").body(b.clone());
            } else if let Some(b) = &content {
                rb = rb.body(b.clone());
            }
            // Err(None): thân vượt TRAN_THAN (#1029) — không thử lại, máy chủ trả lại cũng phình như cũ.
            let r = self.rt.block_on(async {
                let mut r = rb.send().await.map_err(|e| (Some(e), false))?;
                let ma = r.status().as_u16();
                let cua = r.headers().contains_key("x-banin-cua");
                let mut b = Vec::new();
                while let Some(khuc) = r.chunk().await.map_err(|e| (Some(e), cua))? {
                    if b.len() + khuc.len() > TRAN_THAN {
                        return Err((None, cua));
                    }
                    b.extend_from_slice(&khuc);
                }
                Ok::<_, (Option<reqwest::Error>, bool)>((ma, b, cua))
            });
            match r {
                Err((None, cua)) => {
                    return Err((
                        Loi::may_chu(format!("máy chủ trả thân vượt trần {} MiB (#1029)", TRAN_THAN / 1024 / 1024)),
                        cua,
                    ));
                }
                Err((Some(e), _)) => {
                    if lan == thu - 1 {
                        return Err((Loi::may_chu(format!("không tới được máy chủ ({})", ten_loi_mang(&e))), false));
                    }
                    self.ngu(lan);
                }
                Ok((ma, _, _)) if (502..=504).contains(&ma) && lan < thu - 1 => self.ngu(lan),
                Ok(x) => {
                    kq = Some(x);
                    break;
                }
            }
        }
        let Some((ma, b, cua)) = kq else {
            return Err((Loi::may_chu("không tới được máy chủ (ConnectError)"), false));
        };
        let than = doc_than(&b);
        if ma >= 400 {
            return Err((loi_tu_than(ma, &than, true), cua));
        }
        Ok(than)
    }

    fn ngu(&self, lan: usize) {
        std::thread::sleep(Duration::from_secs_f64(self.nghi_thu * (lan as f64 + 1.0)));
    }

    /// GET tải thân về file `dich` theo khúc (không thử lại).
    pub fn tai_ve(&self, duong: &str, dich: &Path) -> Kq<()> {
        self.tai_ve_toi_da(duong, dich, None)
    }

    /// Như [`MayChu::tai_ve`], thân dài quá `toi_da` byte (Content-Length khai, hay byte nhận thực) thì dừng tải → lỗi.
    pub fn tai_ve_toi_da(&self, duong: &str, dich: &Path, toi_da: Option<u64>) -> Kq<()> {
        let rb = self.kh.get(self.url(duong)).bearer_auth(&self.chuoi);
        let qua = |n: u64| Loi::Khac(format!("tệp dài quá {n} byte"));
        self.rt.block_on(async {
            let mang = |e: reqwest::Error| Loi::may_chu(format!("không tới được máy chủ ({})", ten_loi_mang(&e)));
            let mut r = rb.send().await.map_err(mang)?;
            let ma = r.status().as_u16();
            if ma >= 400 {
                // #1029: thân lỗi chỉ để lấy câu lỗi — đọc tối đa TRAN_THAN byte thực, phình hơn thì bỏ phần còn lại.
                let mut b = Vec::new();
                while b.len() <= TRAN_THAN {
                    match r.chunk().await.map_err(mang)? {
                        Some(khuc) => b.extend_from_slice(&khuc[..khuc.len().min(TRAN_THAN + 1 - b.len())]),
                        None => break,
                    }
                }
                let than = doc_than(&b);
                let than = if than.tu().is_some() { than } else { J::Tu(Tu::default()) };
                return Err(loi_tu_than(ma, &than, false));
            }
            if let Some(n) = toi_da.filter(|n| r.content_length().is_some_and(|d| d > *n)) {
                return Err(qua(n));
            }
            let mut f = std::fs::File::create(dich)?;
            let mut da: u64 = 0;
            while let Some(khuc) = r.chunk().await.map_err(mang)? {
                da = da.saturating_add(khuc.len() as u64);
                if let Some(n) = toi_da.filter(|n| da > *n) {
                    return Err(qua(n));
                }
                f.write_all(&khuc)?;
            }
            Ok(())
        })
    }

    /// Hỏi một việc → `viec` (None khi hàng đợi trống). `may`: tên máy + 9router của máy này.
    pub fn nhan(&self, cac_loai: &[String], may: Option<J>) -> Kq<J> {
        let mut t = Tu::default();
        t.dat("loai", J::Ds(cac_loai.iter().map(|x| J::Chu(x.clone())).collect()));
        t.dat("giay_thue", J::Nguyen(GIAY_THUE));
        if let Some(m) = may.filter(J::co) {
            t.dat("may", m);
        }
        let than = self.goi(Method::POST, "/api/v1/viec/nhan", Some(&J::Tu(t)), None, true)?;
        // `['viec']` của bản Python: thiếu khóa là lỗi không lường trước
        than.lay("viec").cloned().ok_or_else(|| Loi::Khac("KeyError: 'viec'".to_string()))
    }

    pub fn gia_han(&self, v: &Viec, tien_do: i64, thong_bao: &str) -> Kq<J> {
        let mut t = Tu::default();
        t.dat("lan_nhan", v.lan_nhan.clone());
        t.dat("giay_thue", J::Nguyen(GIAY_THUE));
        t.dat("tien_do", J::Nguyen(tien_do));
        t.dat("thong_bao", thong_bao);
        self.goi(
            Method::POST,
            &format!("/api/v1/viec/{}/gia-han", v.id),
            Some(&J::Tu(t)),
            None,
            false,
        )
    }

    /// Một lô nhật ký kèm gia hạn (POST …/tho/viec/{id}/nhat-ky).
    pub fn nhat_ky(&self, v: &Viec, dau: u64, dong: Vec<String>, tien_do: i64, thong_bao: &str) -> Kq<J> {
        let mut t = Tu::default();
        t.dat("lan_nhan", v.lan_nhan.clone());
        t.dat("giay_thue", J::Nguyen(GIAY_THUE));
        t.dat("dau", J::from(dau as usize));
        t.dat("dong", J::Ds(dong.into_iter().map(J::Chu).collect()));
        t.dat("tien_do", J::Nguyen(tien_do));
        t.dat("thong_bao", thong_bao);
        self.goi(
            Method::POST,
            &format!("/api/v1/tho/viec/{}/nhat-ky", v.id),
            Some(&J::Tu(t)),
            None,
            false,
        )
    }

    pub fn xong(&self, v: &Viec, ket_qua: J) -> Kq<J> {
        let mut t = Tu::default();
        t.dat("lan_nhan", v.lan_nhan.clone());
        t.dat("ket_qua", ket_qua);
        self.goi(Method::POST, &format!("/api/v1/viec/{}/xong", v.id), Some(&J::Tu(t)), None, true)
    }

    pub fn bao_loi(&self, v: &Viec, cau: &str, ket_qua: J, thu_lai: bool) -> Kq<J> {
        let mut t = Tu::default();
        t.dat("lan_nhan", v.lan_nhan.clone());
        t.dat("loi", py::dau(cau, 1000));
        t.dat("thu_lai", thu_lai);
        t.dat("ket_qua", ket_qua);
        self.goi(Method::POST, &format!("/api/v1/viec/{}/loi", v.id), Some(&J::Tu(t)), None, true)
    }
}

/// Một việc vừa nhận (dict `viec` của máy chủ).
#[derive(Debug, Clone)]
pub struct Viec {
    pub j: J,
    /// `str(v['id'])`
    pub id: String,
    pub lan_nhan: J,
    pub loai: String,
}

impl Viec {
    pub fn tu(j: J) -> Kq<Viec> {
        let lay = |k: &str| j.lay(k).cloned().ok_or_else(|| Loi::Khac(format!("KeyError: '{k}'")));
        let id = lay("id")?.str();
        let lan_nhan = lay("lan_nhan")?;
        let loai = lay("loai")?.str();
        Ok(Viec { id, lan_nhan, loai, j })
    }

    pub fn tham_so(&self) -> J {
        self.j.lay("tham_so").cloned().unwrap_or_default()
    }
}

/// Dựng dict từ các cặp (thứ tự giữ như viết).
pub fn tu<const N: usize>(cap: [(&str, J); N]) -> J {
    let mut t = Tu::default();
    for (k, v) in cap {
        t.dat(k, v);
    }
    J::Tu(t)
}

/// Máy chủ HTTP giả cho test: trả lần lượt các (mã, thân) đã định, ghi dòng yêu cầu + thân nhận được.
#[cfg(test)]
pub mod gia {
    use std::io::{BufRead, BufReader, Read, Write};
    use std::net::TcpListener;
    use std::sync::{Arc, Mutex};

    pub type Da = Arc<Mutex<Vec<(String, String)>>>;

    /// → (địa chỉ http://…, các yêu cầu đã nhận: (dòng đầu, thân)).
    pub fn bat(tra: Vec<(u16, &'static str)>) -> (String, Da) {
        let (dia_chi, da, _) = bat_khoa(tra);
        (dia_chi, da)
    }

    /// Như [`bat`], thêm Idempotency-Key của từng yêu cầu ("" khi không có).
    pub fn bat_khoa(tra: Vec<(u16, &'static str)>) -> (String, Da, Arc<Mutex<Vec<String>>>) {
        let khoa: Arc<Mutex<Vec<String>>> = Arc::default();
        let Ok(l) = TcpListener::bind("127.0.0.1:0") else {
            return (String::new(), Da::default(), khoa);
        };
        let dia_chi = l.local_addr().map(|a| format!("http://{a}")).unwrap_or_default();
        let da: Da = Da::default();
        let da2 = Arc::clone(&da);
        let khoa2 = Arc::clone(&khoa);
        std::thread::spawn(move || {
            for (ma, than) in tra {
                let Ok((s, _)) = l.accept() else { return };
                let mut r = BufReader::new(match s.try_clone() {
                    Ok(x) => x,
                    Err(_) => return,
                });
                let mut dau = String::new();
                let _ = r.read_line(&mut dau);
                let mut dai = 0usize;
                let mut khoa_lap = String::new();
                loop {
                    let mut h = String::new();
                    if r.read_line(&mut h).is_err() || h.trim().is_empty() {
                        break;
                    }
                    if let Some(v) = h.to_ascii_lowercase().strip_prefix("content-length:") {
                        dai = v.trim().parse().unwrap_or(0);
                    }
                    if h.to_ascii_lowercase().starts_with("idempotency-key:") {
                        khoa_lap = h.split_once(':').map(|x| x.1.trim().to_string()).unwrap_or_default();
                    }
                }
                if let Ok(mut g) = khoa2.lock() {
                    g.push(khoa_lap);
                }
                let mut b = vec![0u8; dai];
                let _ = r.read_exact(&mut b);
                if let Ok(mut g) = da2.lock() {
                    g.push((dau.trim().to_string(), String::from_utf8_lossy(&b).into_owned()));
                }
                let mut s = s;
                let _ = write!(
                    s,
                    "HTTP/1.1 {ma} X\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{than}",
                    than.len()
                );
            }
        });
        (dia_chi, da, khoa)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn kenh_an_toan_chi_https_hay_http_toi_chinh_may_nay() {
        for d in [
            "https://banin.id.vn",
            "https://banin.id.vn/",
            "HTTPS://Banin.Id.Vn:8443",
            "https://192.168.1.5",
            "http://127.0.0.1:8600",
            "http://127.9.9.9",
            "http://localhost:8600/",
            "http://LOCALHOST",
            "http://[::1]:8600",
            "http://2130706434",
            " http://127.0.0.1:1 ",
        ] {
            assert!(kenh_an_toan(d), "{d}");
        }
        for d in [
            "http://banin.id.vn",
            "http://192.168.1.5:8600",
            "http://10.0.0.1",
            "http://0.0.0.0:8600",
            "http://[::]:8600",
            "http://[::ffff:192.168.1.5]",
            "http://localhost.evil.test",
            "http://127.0.0.1.evil.test",
            "http://127.0.0.1@evil.test",
            "http://localhost:80@evil.test/",
            "http://evil.test#@127.0.0.1",
            "https://nguoi:mat@banin.id.vn",
            "https://banin.id.vn/?x=1",
            "http://3232235781",
            "ftp://127.0.0.1",
            "file:///C:/x",
            "127.0.0.1:8600",
            "//127.0.0.1",
            "https://",
            "",
        ] {
            assert!(!kenh_an_toan(d), "{d}");
        }
    }

    #[test]
    fn than_chunked_vuot_tran_16mib_bi_chan_1029() {
        // #1029: thân JSON chunked không Content-Length phình quá trần thì lỗi ngay, không thử lại 3 lần.
        use std::io::{BufRead, BufReader, Write};
        let Ok(l) = std::net::TcpListener::bind("127.0.0.1:0") else {
            return;
        };
        let url = l.local_addr().map(|a| format!("http://{a}")).unwrap_or_default();
        let dem = std::sync::Arc::new(std::sync::atomic::AtomicUsize::new(0));
        let dem2 = std::sync::Arc::clone(&dem);
        std::thread::spawn(move || {
            for s in l.incoming().flatten() {
                dem2.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
                let Ok(s2) = s.try_clone() else { return };
                let mut r = BufReader::new(s2);
                loop {
                    let mut h = String::new();
                    if r.read_line(&mut h).is_err() || h.trim().is_empty() {
                        break;
                    }
                }
                let mut s = s;
                let _ = s.write_all(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n");
                let mot = vec![b'x'; 1024 * 1024];
                for _ in 0..17 {
                    if write!(s, "{:x}\r\n", mot.len()).is_err() || s.write_all(&mot).is_err() || s.write_all(b"\r\n").is_err() {
                        break;
                    }
                }
                let _ = s.write_all(b"0\r\n\r\n");
            }
        });
        let Ok(mc) = MayChu::moi(&url, "khoa").map(MayChu::khong_nghi) else {
            return;
        };
        match mc.goi(Method::GET, "/api/v1/viec/nhan", None, None, false) {
            Err(Loi::MayChu { cau, .. }) => assert!(cau.contains("16 MiB"), "{cau}"),
            khac => panic!("{khac:?}"),
        }
        assert_eq!(dem.load(std::sync::atomic::Ordering::SeqCst), 1, "vượt trần không thử lại");
    }

    /// Máy chủ trả 302 sang máy khác: máy khách không theo (khóa thợ không đi theo, thân không lấy ở máy kia) — như httpx của bản Python.
    #[test]
    fn khong_theo_chuyen_huong() {
        let (kia, da_kia) = gia::bat(vec![(200, r#"{"viec": null, "dau": "x"}"#)]);
        let l = std::net::TcpListener::bind("127.0.0.1:0");
        assert!(l.is_ok());
        let Ok(l) = l else { return };
        let url = l.local_addr().map(|a| format!("http://{a}")).unwrap_or_default();
        std::thread::spawn(move || {
            use std::io::{BufRead, BufReader, Write};
            for s in l.incoming().flatten() {
                let Ok(s2) = s.try_clone() else { return };
                let mut r = BufReader::new(s2);
                loop {
                    let mut h = String::new();
                    if r.read_line(&mut h).is_err() || h.trim().is_empty() {
                        break;
                    }
                }
                let mut s = s;
                let _ = write!(
                    s,
                    "HTTP/1.1 302 Found\r\nLocation: {kia}/api/v1/tho/ban-rust\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
                );
            }
        });
        let Ok(mc) = MayChu::moi(&url, "khoa-bi-mat").map(MayChu::khong_nghi) else {
            return;
        };
        let kq = mc.goi(Method::GET, "/api/v1/tho/ban-rust", None, None, false);
        assert!(matches!(&kq, Ok(j) if j.lay("dau").is_none()), "{kq:?}");
        let tam = std::env::temp_dir().join(format!("banin_tho_chuyen_huong_{}", std::process::id()));
        assert!(mc.tai_ve("/api/v1/tho/ban-rust/x/tep/y", &tam).is_ok());
        assert_eq!(
            std::fs::read(&tam).ok().map(|b| b.len()),
            Some(0),
            "thân của máy kia không được tải về"
        );
        let _ = std::fs::remove_file(&tam);
        assert!(yc(&da_kia).is_empty(), "không được gọi máy chủ khác: {:?}", yc(&da_kia));
    }

    fn yc(da: &gia::Da) -> Vec<(String, String)> {
        da.lock().map(|g| g.clone()).unwrap_or_default()
    }

    /// 504 cũng thử lại; mọi lần thử của một lệnh ghi cùng một Idempotency-Key (máy chủ trả lại phản hồi cũ), lệnh sau khóa mới.
    #[test]
    fn thu_lai_504_giu_dung_khoa_lap() {
        let (url, da, khoa) = gia::bat_khoa(vec![(504, ""), (504, ""), (200, "{}"), (200, "{}")]);
        let Ok(mc) = MayChu::moi(&url, "k").map(MayChu::khong_nghi) else {
            return;
        };
        let v = Viec {
            j: J::Rong,
            id: "9".into(),
            lan_nhan: J::Nguyen(1),
            loai: "ocr".into(),
        };
        assert!(mc.xong(&v, J::Rong).is_ok());
        assert!(mc.gia_han(&v, 1, "x").is_ok());
        assert_eq!(yc(&da).len(), 4);
        let k = khoa.lock().map(|g| g.clone()).unwrap_or_default();
        assert_eq!(k.len(), 4);
        assert!(k.first().is_some_and(|x| x.len() == 36) && k.get(..3).is_some_and(|x| x.iter().all(|y| Some(y) == k.first())));
        assert_eq!(k.get(3).map(String::as_str), Some(""), "gia hạn không gửi Idempotency-Key");
    }

    #[test]
    fn thu_lai_502_504_cung_khoa_lap_roi_doc_than() {
        let (url, da) = gia::bat(vec![(503, ""), (502, "x"), (200, r#"{"viec": null}"#)]);
        let mc = MayChu::moi(&url, "k").map(MayChu::khong_nghi);
        assert!(mc.is_ok());
        let Ok(mc) = mc else { return };
        let kq = mc.nhan(&["ocr".to_string()], None);
        assert!(matches!(kq, Ok(J::Rong)), "{kq:?}");
        let ds = yc(&da);
        assert_eq!(ds.len(), 3);
        assert!(
            ds.iter()
                .all(|x| x.0 == "POST /api/v1/viec/nhan HTTP/1.1" && x.1 == r#"{"loai": ["ocr"], "giay_thue": 300}"#)
        );
    }

    #[test]
    fn loi_may_chu_va_mat_viec() {
        let (url, _) = gia::bat(vec![
            (409, r#"{"ma": "mat_viec", "loi": "Việc đã bị hủy"}"#),
            (409, r#"{"ma": "mat_viec"}"#),
            (422, r#"{"ma": "du_lieu_sai", "loi": "Sai"}"#),
            (500, "không phải JSON"),
            (503, r#"{"loi": "bận"}"#),
            (503, r#"{"loi": "bận"}"#),
            (503, r#"{"loi": "bận"}"#),
        ]);
        let Ok(mc) = MayChu::moi(&url, "k").map(MayChu::khong_nghi) else {
            return;
        };
        let v = Viec {
            j: J::Rong,
            id: "7".into(),
            lan_nhan: J::Nguyen(1),
            loai: "ocr".into(),
        };
        assert!(matches!(mc.gia_han(&v, 5, "x"), Err(Loi::Mat(c)) if c == "Việc đã bị hủy"));
        assert!(matches!(mc.gia_han(&v, 5, "x"), Err(Loi::Mat(c)) if c == "mất việc"));
        assert!(matches!(mc.gia_han(&v, 5, "x"), Err(Loi::MayChu { cau, ma: Some(422) }) if cau == "Sai"));
        assert!(matches!(mc.gia_han(&v, 5, "x"), Err(Loi::MayChu { cau, ma: Some(500) }) if cau == "máy chủ trả mã 500"));
        assert!(matches!(mc.gia_han(&v, 5, "x"), Err(Loi::MayChu { cau, ma: Some(503) }) if cau == "bận"));
        let Ok(mc) = MayChu::moi("http://127.0.0.1:9", "k").map(MayChu::khong_nghi) else {
            return;
        };
        let kq = mc.gia_han(&v, 5, "x");
        assert!(
            matches!(&kq, Err(Loi::MayChu { cau, ma: None }) if cau == "không tới được máy chủ (ConnectError)"),
            "{kq:?}"
        );
    }
}
