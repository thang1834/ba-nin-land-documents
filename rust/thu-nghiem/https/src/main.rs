//! Thử nghiệm HTTPS tới Google bằng rustls + nhà cung cấp mật mã thuần Rust (README.md cùng thư mục).
//!
//! ```text
//! thu-nghiem-https [--nha rustcrypto|graviola] [--khong-badssl] [--do-toc]
//! ```
//!
//! 1. Bắt tay TLS thô (rustls trên `std::net::TcpStream`) tới `oauth2`, `www`, `sheets.googleapis.com`: in bản TLS, bộ mã, nhóm
//!    trao khóa, ALPN, số chứng thư.
//! 2. Qua `reqwest` (cùng cấu hình rustls): GET tài liệu discovery của Drive, GET khóa ký ID token (`oauth2/v3/certs`), POST làm mới
//!    token bằng client giả (mong 400/401 `invalid_client` — không dùng khóa / token thật nào).
//! 3. Chứng thư hỏng phải bị từ chối: hết hạn, sai tên, tự ký, gốc lạ, TLS 1.0 / 1.1 (`badssl.com`) — bắt tay thô, và sai tên /
//!    tự ký thêm một lần qua `reqwest`.
//!
//! 4. `--do-toc`: tốc độ mã hóa bản ghi TLS 1.3 (16 KiB, 256 MiB) của từng bộ mã khóa 256 bit — chỉ CPU, không mạng.
//!
//! Mã thoát 0 khi mọi điều mong đợi đúng, 1 khi có điều sai, 2 khi dòng lệnh sai.

use std::io::{Read, Write};
use std::net::{TcpStream, ToSocketAddrs};
use std::process::ExitCode;
use std::sync::Arc;
use std::time::{Duration, Instant};

use rustls::crypto::CryptoProvider;
use rustls::pki_types::ServerName;
use rustls::{ClientConfig, ClientConnection, RootCertStore, StreamOwned};

type Loi = Box<dyn std::error::Error + Send + Sync>;

const HET_GIO: Duration = Duration::from_secs(15);

fn nha_cung_cap(ten: &str) -> Result<CryptoProvider, Loi> {
    match ten {
        #[cfg(feature = "rustcrypto")]
        "rustcrypto" => Ok(rustls_rustcrypto::provider()),
        // graviola thiếu tính năng CPU thì assert! (panic) ở lần mã hóa đầu: hỏi trước để báo lỗi thường
        #[cfg(feature = "graviola")]
        "graviola" if !graviola::util::is_cpu_supported() => {
            Err("CPU thiếu tính năng graviola cần (aarch64: neon aes pmull sha2; x86_64: aes ssse3 avx avx2 adx bmi2 pclmulqdq)".into())
        }
        #[cfg(feature = "graviola")]
        "graviola" => Ok(rustls_graviola::default_provider()),
        _ => Err(format!("nhà cung cấp «{ten}» không có trong bản dựng này (bật feature tương ứng)").into()),
    }
}

/// Cấu hình TLS dùng chung: TLS 1.2 + 1.3 (mặc định an toàn của rustls), gốc Mozilla nhúng sẵn, ALPN h2 rồi http/1.1.
fn cau_hinh(nha: CryptoProvider) -> Result<ClientConfig, Loi> {
    let goc = RootCertStore {
        roots: webpki_roots::TLS_SERVER_ROOTS.to_vec(),
    };
    let mut cfg = ClientConfig::builder_with_provider(Arc::new(nha))
        .with_safe_default_protocol_versions()?
        .with_root_certificates(goc)
        .with_no_client_auth();
    cfg.alpn_protocols = vec![b"h2".to_vec(), b"http/1.1".to_vec()];
    Ok(cfg)
}

struct BatTay {
    ban: String,
    bo_ma: String,
    nhom: String,
    alpn: String,
    so_chung_thu: usize,
    ms: u128,
}

/// Bắt tay TLS tới `may:cong` rồi đóng (không gửi yêu cầu HTTP nào).
fn bat_tay(cfg: &Arc<ClientConfig>, may: &str, cong: u16) -> Result<BatTay, Loi> {
    let bd = Instant::now();
    let dc = (may, cong).to_socket_addrs()?.next().ok_or("không phân giải được tên máy")?;
    let sock = TcpStream::connect_timeout(&dc, HET_GIO)?;
    sock.set_read_timeout(Some(HET_GIO))?;
    sock.set_write_timeout(Some(HET_GIO))?;
    let ten = ServerName::try_from(may.to_string())?;
    let conn = ClientConnection::new(Arc::clone(cfg), ten)?;
    let mut s = StreamOwned::new(conn, sock);
    while s.conn.is_handshaking() {
        s.conn.complete_io(&mut s.sock)?;
    }
    let ms = bd.elapsed().as_millis();
    let ban = s.conn.protocol_version().map(|v| format!("{v:?}")).unwrap_or_default();
    let bo_ma = s
        .conn
        .negotiated_cipher_suite()
        .map(|c| format!("{:?}", c.suite()))
        .unwrap_or_default();
    let nhom = s
        .conn
        .negotiated_key_exchange_group()
        .map(|g| format!("{:?}", g.name()))
        .unwrap_or_default();
    let alpn = s
        .conn
        .alpn_protocol()
        .map(|a| String::from_utf8_lossy(a).into_owned())
        .unwrap_or_else(|| "-".into());
    let so_chung_thu = s.conn.peer_certificates().map(<[_]>::len).unwrap_or(0);
    s.conn.send_close_notify();
    // đóng lịch sự; lỗi lúc đóng không quan trọng với thử nghiệm
    let _ = s.flush();
    let mut bo = [0u8; 1];
    let _ = s.read(&mut bo);
    Ok(BatTay {
        ban,
        bo_ma,
        nhom,
        alpn,
        so_chung_thu,
        ms,
    })
}

struct Dem {
    dat: usize,
    hong: usize,
}

impl Dem {
    fn ghi(&mut self, dung: bool, cau: String) {
        if dung {
            self.dat += 1;
            println!("  ✓ {cau}");
        } else {
            self.hong += 1;
            println!("  ✗ {cau}");
        }
    }
}

/// Câu lỗi kèm mọi nguyên nhân (reqwest gói lỗi rustls nhiều lớp).
fn chuoi_loi(e: &(dyn std::error::Error + 'static)) -> String {
    let mut cau = e.to_string();
    let mut nguon = e.source();
    while let Some(n) = nguon {
        cau.push_str(" ← ");
        cau.push_str(&n.to_string());
        nguon = n.source();
    }
    cau
}

async fn thu_http(cfg: &ClientConfig, dem: &mut Dem) -> Result<(), Loi> {
    let kh = reqwest::Client::builder()
        .use_preconfigured_tls(cfg.clone())
        .connect_timeout(HET_GIO)
        .timeout(Duration::from_secs(30))
        .user_agent("thu-nghiem-https/0.1")
        .build()?;

    let bd = Instant::now();
    let r = kh.get("https://www.googleapis.com/discovery/v1/apis/drive/v3/rest").send().await?;
    let (ma, ban) = (r.status(), r.version());
    let than = r.bytes().await?;
    let co_drive = than.windows(9).any(|w| w == b"drive/v3/");
    dem.ghi(
        ma.is_success() && co_drive,
        format!(
            "GET discovery Drive v3: {ma}, {ban:?}, {} byte, {} ms",
            than.len(),
            bd.elapsed().as_millis()
        ),
    );

    let bd = Instant::now();
    let r = kh.get("https://www.googleapis.com/oauth2/v3/certs").send().await?;
    let (ma, ban) = (r.status(), r.version());
    let than = r.bytes().await?;
    let co_khoa = than.windows(6).any(|w| w == b"\"keys\"");
    dem.ghi(
        ma.is_success() && co_khoa,
        format!(
            "GET khóa ký ID token (oauth2/v3/certs): {ma}, {ban:?}, {} byte, {} ms",
            than.len(),
            bd.elapsed().as_millis()
        ),
    );

    // client giả, token giả: Google trả 400/401 invalid_client — chứng minh POST form qua TLS chạy, không cần bí mật
    let bd = Instant::now();
    let r = kh
        .post("https://oauth2.googleapis.com/token")
        .header("Content-Type", "application/x-www-form-urlencoded")
        .body("grant_type=refresh_token&client_id=thu-nghiem-khong-co-that.apps.googleusercontent.com&client_secret=khong&refresh_token=khong")
        .send()
        .await?;
    let (ma, ban) = (r.status(), r.version());
    let than = r.text().await?;
    let dung = matches!(ma.as_u16(), 400 | 401) && than.contains("invalid_client");
    let loai = than.split('"').nth(3).unwrap_or("?").to_string();
    dem.ghi(
        dung,
        format!(
            "POST oauth2/token (client giả): {ma}, {ban:?}, error={loai}, {} ms",
            bd.elapsed().as_millis()
        ),
    );
    Ok(())
}

fn main() -> ExitCode {
    let mut nha_ten = if cfg!(feature = "graviola") { "graviola" } else { "rustcrypto" }.to_string();
    let mut badssl = true;
    let mut do_toc = false;
    let mut ts = std::env::args().skip(1);
    while let Some(t) = ts.next() {
        match t.as_str() {
            "--nha" => match ts.next() {
                Some(v) => nha_ten = v,
                None => {
                    eprintln!("thiếu giá trị sau --nha");
                    return ExitCode::from(2);
                }
            },
            "--khong-badssl" => badssl = false,
            "--do-toc" => do_toc = true,
            _ => {
                eprintln!("dùng: thu-nghiem-https [--nha rustcrypto|graviola] [--khong-badssl] [--do-toc]");
                return ExitCode::from(2);
            }
        }
    }
    if do_toc {
        return match nha_cung_cap(&nha_ten).and_then(|n| do_toc_ma(&n)) {
            Ok(()) => ExitCode::SUCCESS,
            Err(e) => {
                eprintln!("lỗi: {}", chuoi_loi(e.as_ref()));
                ExitCode::from(1)
            }
        };
    }
    match chay(&nha_ten, badssl) {
        Ok(dem) => {
            println!("\nKết quả ({nha_ten}): {} đạt, {} hỏng", dem.dat, dem.hong);
            if dem.hong == 0 { ExitCode::SUCCESS } else { ExitCode::from(1) }
        }
        Err(e) => {
            eprintln!("lỗi: {}", chuoi_loi(e.as_ref()));
            ExitCode::from(1)
        }
    }
}

fn chay(nha_ten: &str, badssl: bool) -> Result<Dem, Loi> {
    let cfg = cau_hinh(nha_cung_cap(nha_ten)?)?;
    let cfg_arc = Arc::new(cfg.clone());
    let mut dem = Dem { dat: 0, hong: 0 };

    println!("Nhà cung cấp mật mã: {nha_ten}\n\n1. Bắt tay TLS thô");
    for may in ["oauth2.googleapis.com", "www.googleapis.com", "sheets.googleapis.com"] {
        match bat_tay(&cfg_arc, may, 443) {
            Ok(b) => dem.ghi(
                b.ban == "TLSv1_3" && b.alpn == "h2",
                format!(
                    "{may}: {}, {}, {}, ALPN {}, {} chứng thư, {} ms",
                    b.ban, b.bo_ma, b.nhom, b.alpn, b.so_chung_thu, b.ms
                ),
            ),
            Err(e) => dem.ghi(false, format!("{may}: {}", chuoi_loi(e.as_ref()))),
        }
    }

    println!("\n2. HTTP qua reqwest (cùng cấu hình rustls)");
    let rt = tokio::runtime::Builder::new_current_thread().enable_all().build()?;
    if let Err(e) = rt.block_on(thu_http(&cfg, &mut dem)) {
        dem.ghi(false, format!("lỗi HTTP: {}", chuoi_loi(e.as_ref())));
    }

    if badssl {
        println!("\n3. Chứng thư / giao thức hỏng phải bị từ chối (badssl.com)");
        for (may, cong) in [
            ("expired.badssl.com", 443),
            ("wrong.host.badssl.com", 443),
            ("self-signed.badssl.com", 443),
            ("untrusted-root.badssl.com", 443),
            ("tls-v1-0.badssl.com", 1010),
            ("tls-v1-1.badssl.com", 1011),
        ] {
            // chỉ tính khi bị từ chối vì chứng thư / cảnh báo TLS; hết giờ / mất mạng (badssl.com hay chập chờn) thì thử lại
            let mut ket = None;
            for _ in 0..3 {
                match bat_tay(&cfg_arc, may, cong) {
                    Ok(b) => {
                        ket = Some((false, format!("{may}: KHÔNG bị từ chối ({})", b.ban)));
                        break;
                    }
                    Err(e) => {
                        let cau = chuoi_loi(e.as_ref());
                        let do_tls = cau.contains("invalid peer certificate") || cau.contains("alert");
                        ket = Some((do_tls, format!("{may}: từ chối — {cau}")));
                        if do_tls {
                            break;
                        }
                    }
                }
            }
            if let Some((dung, cau)) = ket {
                dem.ghi(dung, cau);
            }
        }
        // đường reqwest (crate `google` sẽ dùng) cũng phải từ chối — không chỉ bắt tay thô
        for url in ["https://wrong.host.badssl.com/", "https://self-signed.badssl.com/"] {
            // như trên: lỗi mạng (badssl.com hay cắt kết nối) thì thử lại, chỉ tính khi lỗi là chứng thư
            let mut ket = (false, String::new());
            for _ in 0..3 {
                let kq = rt.block_on(async {
                    let kh = reqwest::Client::builder()
                        .use_preconfigured_tls(cfg.clone())
                        .connect_timeout(HET_GIO)
                        .timeout(Duration::from_secs(30))
                        .build()?;
                    Ok::<_, reqwest::Error>(kh.get(url).send().await?.status())
                });
                match kq {
                    Ok(ma) => {
                        ket = (false, format!("reqwest {url}: KHÔNG bị từ chối ({ma})"));
                        break;
                    }
                    Err(e) => {
                        let cau = chuoi_loi(&e);
                        let do_tls = cau.contains("invalid peer certificate");
                        ket = (do_tls, format!("reqwest {url}: từ chối — {cau}"));
                        if do_tls {
                            break;
                        }
                    }
                }
            }
            dem.ghi(ket.0, ket.1);
        }
        // đối chứng: chứng thư đúng của cùng nhà thì phải qua (loại trường hợp "từ chối vì mạng")
        let mut ket = (false, String::new());
        for _ in 0..3 {
            match bat_tay(&cfg_arc, "badssl.com", 443) {
                Ok(b) => {
                    ket = (true, format!("badssl.com (đối chứng): qua, {}", b.ban));
                    break;
                }
                Err(e) => ket = (false, format!("badssl.com (đối chứng): {}", chuoi_loi(e.as_ref()))),
            }
        }
        dem.ghi(ket.0, ket.1);
    }
    Ok(dem)
}

/// Mã hóa 256 MiB bản ghi ứng dụng 16 KiB bằng từng bộ mã TLS 1.3 khóa 256 bit (AES-256-GCM, ChaCha20-Poly1305) → MiB/giây.
fn do_toc_ma(nha: &CryptoProvider) -> Result<(), Loi> {
    use rustls::crypto::cipher::{AeadKey, Iv, OutboundChunks, OutboundPlainMessage};
    const BAN_GHI: usize = 16 * 1024;
    const TONG: usize = 256 * 1024 * 1024;
    let du_lieu = vec![0x5au8; BAN_GHI];
    for bo in &nha.cipher_suites {
        let rustls::SupportedCipherSuite::Tls13(s13) = bo else { continue };
        if s13.aead_alg.key_len() != 32 {
            continue;
        }
        let mut ma_hoa = s13.aead_alg.encrypter(AeadKey::from([7u8; 32]), Iv::new([3u8; 12]));
        let bd = Instant::now();
        let mut ra = 0usize;
        for seq in 0..(TONG / BAN_GHI) as u64 {
            let tin = OutboundPlainMessage {
                typ: rustls::ContentType::ApplicationData,
                version: rustls::ProtocolVersion::TLSv1_2,
                payload: OutboundChunks::Single(&du_lieu),
            };
            ra += ma_hoa.encrypt(tin, seq)?.encode().len();
        }
        let giay = bd.elapsed().as_secs_f64();
        println!(
            "{:?}: {:.0} MiB/giây ({} byte ra)",
            bo.suite(),
            (TONG as f64 / 1048576.0) / giay,
            ra
        );
    }
    Ok(())
}
