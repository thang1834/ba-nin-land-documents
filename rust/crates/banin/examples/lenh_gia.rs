//! Chương trình giả cho test so `dua_len.py` / `phat_hanh_*.py` với `banin dua-len` / `phat-hanh-*`
//! (tests/may_chu_trung_tam/test_trien_khai_lenh_rust.py): chép thành ssh.exe, scp.exe, gh.exe, npm.exe, gradlew.exe đặt trước trên PATH.
//! Không chạm mạng hay máy chủ nào. Mỗi lần chạy ghi một dòng JSON vào file LENH_GIA_SO: tên (theo tên file chạy), đối số, thư mục,
//! hai biến khóa ký của tauri. Cách cư xử theo biến môi trường:
//!   LENH_GIA_LOI       "<tên>:<chuỗi con>:<mã>[;…]" — đối số nối dấu cách có chuỗi con đó thì thoát mã đó (trước mọi việc khác)
//!   LENH_GIA_DANG_CHAY mã thoát của `ssh … dang-chay`
//!   LENH_GIA_CURL      file: `ssh … curl …` in nội dung file này ra stdout
//!   LENH_GIA_DICH      thư mục giả làm đĩa máy chủ: scp chép `<máy>:/đường/dẫn` vào <thư mục>/đường/dẫn
//!   LENH_GIA_GH_DS / LENH_GIA_GH_CHAY  file: gh api …/artifacts / …/runs/<id> in ra
//!   LENH_GIA_GH_BO     thư mục: gh run download … -D <đích> chép cả thư mục này sang đích
//!   LENH_GIA_APK       gradlew: ghi chữ này vào app/build/outputs/apk/release/app-release.apk (thư mục hiện tại)
//!   LENH_GIA_VAO       file: `ssh … sudo sh -c …` (không phải dang-chay / curl) ghi đầu vào chuẩn nhận được vào file này

use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::ExitCode;

fn bien(k: &str) -> Option<String> {
    std::env::var(k).ok().filter(|v| !v.is_empty())
}

fn chep_cay(nguon: &Path, dich: &Path) -> std::io::Result<()> {
    fs::create_dir_all(dich)?;
    for e in fs::read_dir(nguon)? {
        let p = e?.path();
        let d = dich.join(p.file_name().unwrap_or_default());
        if p.is_dir() {
            chep_cay(&p, &d)?;
        } else {
            fs::copy(&p, &d)?;
        }
    }
    Ok(())
}

fn in_tep(k: &str) {
    if let Some(t) = bien(k)
        && let Ok(b) = fs::read(t)
    {
        let _ = std::io::stdout().write_all(&b);
    }
}

fn scp(doi_so: &[String]) -> std::io::Result<()> {
    let mut cac = Vec::new();
    let mut i = 0;
    while let Some(a) = doi_so.get(i) {
        i += 1;
        match a.as_str() {
            "-i" | "-o" => i += 1,
            "-q" => {}
            _ => cac.push(a.clone()),
        }
    }
    let (Some(dich), Some(goc)) = (cac.pop(), bien("LENH_GIA_DICH")) else {
        return Ok(());
    };
    let duong = dich.split_once(':').map_or(dich.as_str(), |(_, d)| d);
    let dich = PathBuf::from(goc).join(duong.trim_start_matches('/'));
    for nguon in cac {
        let nguon = PathBuf::from(nguon);
        let d = if duong.ends_with('/') {
            dich.join(nguon.file_name().unwrap_or_default())
        } else {
            dich.clone()
        };
        if let Some(cha) = d.parent() {
            fs::create_dir_all(cha)?;
        }
        fs::copy(&nguon, &d)?;
    }
    Ok(())
}

fn main() -> ExitCode {
    let ten = std::env::current_exe()
        .ok()
        .and_then(|p| p.file_stem().map(|s| s.to_string_lossy().into_owned()))
        .unwrap_or_default();
    let doi_so: Vec<String> = std::env::args().skip(1).collect();
    let thu_muc = std::env::current_dir()
        .map(|d| d.to_string_lossy().into_owned())
        .unwrap_or_default();
    if let Some(so) = bien("LENH_GIA_SO") {
        let dong = serde_json::json!({
            "ten": ten, "doi_so": doi_so, "thu_muc": thu_muc,
            "khoa_ky": std::env::var("TAURI_SIGNING_PRIVATE_KEY").ok(),
            "mat_khau": std::env::var("TAURI_SIGNING_PRIVATE_KEY_PASSWORD").ok(),
        });
        if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(so) {
            let _ = writeln!(f, "{dong}");
        }
    }
    let noi = doi_so.join(" ");
    for luat in bien("LENH_GIA_LOI").unwrap_or_default().split(';') {
        let mut p = luat.splitn(3, ':');
        if let (Some(t), Some(con), Some(ma)) = (p.next(), p.next(), p.next())
            && t == ten
            && noi.contains(con)
        {
            return ExitCode::from(ma.parse::<u8>().unwrap_or(1));
        }
    }
    let ok = match ten.as_str() {
        "ssh" if noi.contains("dang-chay") => {
            return ExitCode::from(bien("LENH_GIA_DANG_CHAY").and_then(|m| m.parse::<u8>().ok()).unwrap_or(0));
        }
        "ssh" => {
            if noi.contains("curl") {
                in_tep("LENH_GIA_CURL");
            } else if noi.contains("sudo sh -c")
                && let Some(f) = bien("LENH_GIA_VAO")
            {
                let mut vao = Vec::new();
                let _ = std::io::Read::read_to_end(&mut std::io::stdin(), &mut vao);
                let _ = fs::write(f, vao);
            }
            Ok(())
        }
        "scp" => scp(&doi_so),
        "gh" if noi.contains("actions/artifacts") => {
            in_tep("LENH_GIA_GH_DS");
            Ok(())
        }
        "gh" if noi.contains("actions/runs/") => {
            in_tep("LENH_GIA_GH_CHAY");
            Ok(())
        }
        "gh" => match (
            bien("LENH_GIA_GH_BO"),
            doi_so.iter().position(|a| a == "-D").and_then(|i| doi_so.get(i + 1)),
        ) {
            (Some(bo), Some(d)) => chep_cay(Path::new(&bo), Path::new(d)),
            _ => Ok(()),
        },
        "gradlew" => match bien("LENH_GIA_APK") {
            Some(chu) => {
                let d = PathBuf::from("app").join("build").join("outputs").join("apk").join("release");
                fs::create_dir_all(&d).and_then(|()| fs::write(d.join("app-release.apk"), chu))
            }
            None => Ok(()),
        },
        _ => Ok(()),
    };
    match ok {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("lenh_gia {ten}: {e}");
            ExitCode::from(9)
        }
    }
}
