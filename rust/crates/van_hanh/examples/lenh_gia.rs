//! Lệnh giả cho test so hai bản (tests/may_chu_trung_tam/test_van_hanh_rust.py): chép thành `runuser`, `pg_dump`, `psql`,
//! `systemctl`, `caddy`… trên PATH. Ghi mỗi lần gọi một dòng JSON vào `$LENH_GIA_NHAT_KY` ({"lenh", "doi", "vao"}), trả lời theo
//! luật đầu tiên khớp trong `$LENH_GIA_KICH_BAN` ({tên lệnh: [{"khop": chuỗi con của tham số, "ra", "loi", "ma", "ra_byte",
//! "doc_vao"}]}); `khop` bắt đầu bằng `=` thì khớp đúng toàn bộ tham số đã nối (cho cờ ngắn như `-l`: khớp chuỗi con từng
//! dính ngẫu nhiên vào tên tệp tạm `banin-khoi-phuc-l….list` của lệnh pg_restore thứ hai — flake #1678).
//! `runuser -u <người> -- [env K=V …] <lệnh …>` chạy tiếp lệnh sau `--` (cũng là lệnh giả trên PATH).
//! Không thuộc nhị phân phát hành.

use std::io::{Read, Write};
use std::process::{Command, ExitCode};

use sha2::{Digest, Sha256};

fn main() -> ExitCode {
    let ten = std::env::current_exe()
        .ok()
        .and_then(|p| p.file_stem().map(|s| s.to_string_lossy().into_owned()))
        .unwrap_or_default();
    let doi: Vec<String> = std::env::args().skip(1).collect();
    let kich_ban: serde_json::Value = std::env::var_os("LENH_GIA_KICH_BAN")
        .and_then(|p| std::fs::read_to_string(p).ok())
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or(serde_json::Value::Null);
    let noi = doi.join(" ");
    let luat = kich_ban
        .get(&ten)
        .and_then(|v| v.as_array())
        .and_then(|ds| {
            ds.iter().find(|l| {
                l.get("khop").and_then(|k| k.as_str()).is_none_or(|k| match k.strip_prefix('=') {
                    Some(dung) => noi == dung,
                    None => noi.contains(k),
                })
            })
        })
        .cloned()
        .unwrap_or(serde_json::Value::Null);
    let mut vao = serde_json::Value::Null;
    if luat.get("doc_vao").and_then(|v| v.as_bool()) == Some(true) {
        let mut b = Vec::new();
        let _ = std::io::stdin().read_to_end(&mut b);
        let h = Sha256::digest(&b);
        vao = serde_json::Value::String(h.iter().map(|x| format!("{x:02x}")).collect());
    }
    if let Some(p) = std::env::var_os("LENH_GIA_NHAT_KY")
        && let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(p)
    {
        let dong = serde_json::json!({"lenh": ten, "doi": doi, "vao": vao});
        let _ = writeln!(f, "{dong}");
    }
    if ten == "runuser" {
        let Some(i) = doi.iter().position(|x| x == "--") else {
            return ExitCode::from(2);
        };
        let mut sau: Vec<String> = doi[i + 1..].to_vec();
        let mut env = Vec::new();
        if sau.first().map(String::as_str) == Some("env") {
            sau.remove(0);
            while let Some((k, v)) = sau
                .first()
                .and_then(|x| x.split_once('='))
                .map(|(k, v)| (k.to_string(), v.to_string()))
            {
                env.push((k, v));
                sau.remove(0);
            }
        }
        let Some((dau, con)) = sau.split_first() else {
            return ExitCode::from(2);
        };
        let mut c = Command::new(dau);
        c.args(con).envs(env);
        return match c.status() {
            Ok(s) => ExitCode::from(s.code().unwrap_or(1) as u8),
            Err(e) => {
                eprintln!("runuser giả: {e}");
                ExitCode::from(127)
            }
        };
    }
    if let Some(n) = luat.get("ra_byte").and_then(|v| v.as_u64()) {
        let mau: Vec<u8> = (0..n).map(|i| (i % 251) as u8).collect();
        let _ = std::io::stdout().write_all(&mau);
    }
    if let Some(s) = luat.get("ra").and_then(|v| v.as_str()) {
        print!("{s}");
    }
    if let Some(s) = luat.get("loi").and_then(|v| v.as_str()) {
        eprint!("{s}");
    }
    let _ = std::io::stdout().flush();
    ExitCode::from(luat.get("ma").and_then(|v| v.as_u64()).unwrap_or(0) as u8)
}
