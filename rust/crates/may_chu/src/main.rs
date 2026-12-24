//! `banin-may-chu` — cửa Rust trước máy chủ trung tâm (rust/README.md mục "Cửa máy chủ"). Chưa bật ở máy nào.
//! `banin-may-chu quan-tri …`, `banin-may-chu lam-viec …`, `banin-may-chu lich-bao-cao-ngay`, `banin-may-chu lich-nen …`, `banin-may-chu han-luu [--thu]`: việc nền của máy chủ (may_chu::viec_nen) — cùng nhị phân để bộ Rust trên máy chủ không thêm tệp.

use std::process::{ExitCode, Stdio};

use may_chu::{UngDung, cau_hinh, ghi, may, tuyen, viec_nen};
use tokio::io::AsyncReadExt;
use tokio::net::TcpListener;
use tokio::process::{Child, Command};

#[tokio::main]
async fn main() -> ExitCode {
    // `banin-may-chu kho-drive dong-bo|muc-luc …` = python -m trung_tam.kho_drive (crate kho_drive; mã 75 = nhường bản Python)
    // args_os: `std::env::args()` panic khi tham số không phải UTF-8; kho-drive nhận chữ lạ thành U+FFFD → không nhận ra → nhường
    let args: Vec<String> = match std::env::args_os().skip(1).map(|a| a.into_string()).collect() {
        Ok(a) => a,
        Err(_)
            if std::env::args_os()
                .nth(1)
                .is_some_and(|a| a == "quan-tri" || a == "lam-viec" || a == "lich-bao-cao-ngay" || a == "lich-nen" || a == "han-luu") =>
        {
            return ExitCode::from(viec_nen::NHUONG);
        }
        Err(_) if std::env::args_os().nth(1).is_some_and(|a| a == "kho-drive") => {
            let argv: Vec<String> = std::env::args_os().skip(2).map(|a| a.to_string_lossy().into_owned()).collect();
            return ExitCode::from(kho_drive::chay(&argv).await);
        }
        Err(_) => Vec::new(),
    };
    match args.split_first().map(|(l, s)| (l.as_str(), s)) {
        Some(("quan-tri", sau)) => return viec_nen::quan_tri::chay(sau).await,
        Some(("lam-viec", sau)) => return viec_nen::lam_viec::chay(sau).await,
        Some(("lich-bao-cao-ngay", sau)) => return viec_nen::lich::chay(sau).await,
        Some(("lich-nen", sau)) => return viec_nen::lich_nen::chay(sau).await,
        Some(("han-luu", sau)) => return viec_nen::han_luu::chay(sau).await,
        Some(("kho-drive", sau)) => return ExitCode::from(kho_drive::chay(sau).await),
        _ => {}
    }
    match chay().await {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            ghi!("{e}");
            ExitCode::FAILURE
        }
    }
}

async fn chay() -> Result<(), String> {
    let mut ts = cau_hinh::doc(std::env::args().skip(1))?;
    let con = match &ts.bat_python {
        Some(lenh) => Some(bat_python(lenh, &mut ts.cau_hinh.python)?),
        None => None,
    };
    let nghe = TcpListener::bind(ts.cau_hinh.nghe)
        .await
        .map_err(|e| format!("không nghe được {}: {}", ts.cau_hinh.nghe, e.kind()))?;
    ghi!(
        "nghe {} · Python ở {} · {} tuyến Rust",
        ts.cau_hinh.nghe,
        ts.cau_hinh.python,
        tuyen::BANG.len()
    );
    if let Ok(g) = std::env::var(kho_drive::BIEN_GOOGLE_THU) {
        ghi!(
            "CẢNH BÁO: {} = {g} — mọi lời gọi Google (kiểm ID token đăng nhập, Drive, Sheet) đi tới máy chủ giả này; chỉ để thử",
            kho_drive::BIEN_GOOGLE_THU
        );
    }
    let app = UngDung::moi(ts.cau_hinh)?;
    may::chay(app, nghe, dung(con)).await;
    Ok(())
}

/// Chỉ để thử (tests/may_chu_trung_tam, BANIN_THU_LENH): bật máy chủ Python phía sau ở một cổng trống. Nó tự dừng khi stdin của nó đóng, tức
/// là khi cửa thoát bằng bất cứ cách nào.
fn bat_python(lenh: &str, python: &mut hyper::http::uri::Authority) -> Result<Child, String> {
    let cong = std::net::TcpListener::bind("127.0.0.1:0")
        .and_then(|s| s.local_addr())
        .map_err(|e| e.to_string())?
        .port();
    *python = format!("127.0.0.1:{cong}").parse().map_err(|_| "cổng sai".to_string())?;
    let lenh = lenh.replace("{cong_sau}", &cong.to_string());
    let mut tu = lenh.split_whitespace();
    let chuong_trinh = tu.next().ok_or("--bat-python trống")?;
    Command::new(chuong_trinh)
        .args(tu)
        .stdin(Stdio::piped())
        .spawn()
        .map_err(|e| format!("không bật được Python: {}", e.kind()))
}

/// Chờ tín hiệu tắt; có Python con thì còn tắt theo stdin (lượt test bị tắt ngang) và theo nó.
async fn dung(con: Option<Child>) {
    let tin_hieu = async {
        #[cfg(unix)]
        {
            use tokio::signal::unix::{SignalKind, signal};
            if let Ok(mut term) = signal(SignalKind::terminate()) {
                tokio::select! {
                    _ = term.recv() => {}
                    _ = tokio::signal::ctrl_c() => {}
                }
                return;
            }
        }
        let _ = tokio::signal::ctrl_c().await;
    };
    match con {
        None => tin_hieu.await,
        Some(mut con) => {
            let stdin_con = con.stdin.take(); // giữ mở tới lúc cửa thoát
            let mut bo = [0; 1];
            let mut stdin = tokio::io::stdin();
            tokio::select! {
                () = tin_hieu => {}
                _ = stdin.read(&mut bo) => std::process::exit(0),
                _ = con.wait() => {
                    ghi!("máy chủ Python phía sau đã dừng");
                    std::process::exit(1);
                }
            }
            drop(stdin_con);
        }
    }
}
