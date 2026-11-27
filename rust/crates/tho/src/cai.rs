//! `banin-cai` — gói cài một tệp cho máy thợ Windows (GĐ6 docs/ke-hoach-rust.md, 28/11/2026 — người dùng chốt "làm gói cài một file bằng
//! Rust"). Thay ba bước cài tay (`dang-ky` bằng phiên app đã đăng nhập, chép nhị phân, `cai-tu-chay`):
//!
//! ```text
//! banin-cai cai --may-chu <địa chỉ> [--ma-ghep <mã | liên kết …?ghep=…>] [--thu-muc <thư mục cài>] [--goc <thư mục dự án>] [--ten <tên>]
//!               [--khong-tu-chay]
//! banin-cai go  [--thu-muc <thư mục cài>] [--may-chu <địa chỉ>] [--giu-khoa]
//! ```
//!
//! `cai`: ghép bằng mã ghép do quản trị viên tạo trên bản web (`POST /api/v1/dang-nhap/ma-ghep` — phiên tạm của bộ cài) → cấp khóa thợ
//! (`POST /api/v1/quan-tri/may-tho`) → đăng xuất phiên tạm → khóa vào Credential Manager mục `khoa tho <máy chủ>.BaNin` (như `dang-ky`;
//! không có `--ma-ghep` thì dùng khóa đã có) → tải bộ nhị phân máy chủ đang phát bằng chính khóa thợ (`cap_nhat::cai_bo`: sha256 từng tệp,
//! chạy thử) vào thư mục cài (mặc định `%LOCALAPPDATA%\BaNin\tho\bin` — không cần quyền quản trị) → ghi `cai_dat.json` (máy chủ, thư mục
//! dự án, tên) → `banin-tho cai-tu-chay` của bản vừa cài (tác vụ Task Scheduler **BaNin\May tho** như hiện tại — thay tác vụ của bản
//! Python), thư mục làm việc = thư mục dự án (script của việc vẫn là script Python của dự án). Từ đó máy thợ tự cập nhật (`cap_nhat`).
//! `go`: gỡ tác vụ (`banin-tho go-tu-chay`), xóa khóa ở Credential Manager (trừ `--giu-khoa`), xóa các tệp của bộ (theo SHA256SUMS),
//! `cai_dat.json`, `_cap_nhat/`; tệp khác trong thư mục để nguyên. Thiết bị máy thợ trên máy chủ thu hồi ở trang Quản trị.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::Duration;

use cau_hinh::json::{self, J};
use cau_hinh::tep;
use reqwest::Method;

use crate::cap_nhat::{self, TAM, TEN_KE};
use crate::may_chu::{Loi, MayChu, tu};
use crate::{chay, khoa, vong};

pub const PROG: &str = "banin-cai";
pub const TEN_CAI_DAT: &str = "cai_dat.json";

#[derive(Debug, Default, PartialEq, Eq)]
pub struct ThamSo {
    pub lenh: String,
    pub may_chu: Option<String>,
    pub ma_ghep: Option<String>,
    pub thu_muc: Option<String>,
    pub goc: Option<String>,
    pub ten: Option<String>,
    pub khong_tu_chay: bool,
    pub giu_khoa: bool,
}

pub fn tro_giup() -> String {
    format!(
        "Cách dùng:\n  {PROG} cai --may-chu <địa chỉ> [--ma-ghep <mã | liên kết ghép>] [--thu-muc <thư mục cài>] [--goc <thư mục dự án>]\n                [--ten <tên máy thợ>] [--khong-tu-chay]\n  {PROG} go  [--thu-muc <thư mục cài>] [--may-chu <địa chỉ>] [--giu-khoa]\n\n\
cai: ghép máy này với máy chủ trung tâm bằng mã ghép quản trị viên tạo trên bản web, cấp khóa thợ, tải bộ nhị phân máy thợ\n     máy chủ đang phát (kiểm sha256), đăng ký tác vụ Task Scheduler \"BaNin\\May tho\" chạy khi đăng nhập Windows.\n     Không có --ma-ghep thì dùng khóa thợ đã lưu ở Credential Manager (cài lại / sửa).\n\
go:  gỡ tác vụ, xóa khóa thợ khỏi Credential Manager (trừ --giu-khoa), xóa các tệp đã cài.\n\n\
  --thu-muc   mặc định {}\n  --goc       thư mục dự án Bá Nin (có scripts\\ và data\\templates\\); mặc định tìm từ thư mục đang đứng\n",
        tep::chu(&thu_muc_mac_dinh())
    )
}

pub fn thu_muc_mac_dinh() -> PathBuf {
    khoa::thu_muc_may().join("bin")
}

/// Dòng lệnh → tham số; sai → Err(câu) (mã 2). `-h` / `--help` → Ok với lenh "help".
pub fn doc(argv: &[String]) -> Result<ThamSo, String> {
    let mut a = ThamSo::default();
    let mut i = 0;
    while let Some(x) = argv.get(i) {
        i += 1;
        if x == "-h" || x == "--help" {
            a.lenh = "help".into();
            return Ok(a);
        }
        if !x.starts_with("--") {
            if !a.lenh.is_empty() {
                return Err(format!("thừa tham số: {x}"));
            }
            if x != "cai" && x != "go" {
                return Err(format!("lệnh lạ: {x} (cai | go)"));
            }
            a.lenh = x.clone();
            continue;
        }
        let (ten, gan) = match x.split_once('=') {
            Some((t, v)) => (t, Some(v.to_string())),
            None => (x.as_str(), None),
        };
        match ten {
            "--khong-tu-chay" | "--giu-khoa" if gan.is_none() => {
                if ten == "--giu-khoa" {
                    a.giu_khoa = true;
                } else {
                    a.khong_tu_chay = true;
                }
            }
            "--may-chu" | "--ma-ghep" | "--thu-muc" | "--goc" | "--ten" => {
                let v = match gan {
                    Some(v) => v,
                    None => {
                        let v = argv.get(i).cloned().ok_or_else(|| format!("{ten} thiếu giá trị"))?;
                        i += 1;
                        v
                    }
                };
                let o = match ten {
                    "--may-chu" => &mut a.may_chu,
                    "--ma-ghep" => &mut a.ma_ghep,
                    "--thu-muc" => &mut a.thu_muc,
                    "--goc" => &mut a.goc,
                    _ => &mut a.ten,
                };
                *o = Some(v);
            }
            _ => return Err(format!("tham số lạ: {x}")),
        }
    }
    if a.lenh.is_empty() {
        return Err("thiếu lệnh (cai | go)".into());
    }
    if a.lenh == "cai" && a.may_chu.as_deref().is_none_or(str::is_empty) {
        return Err("cai cần --may-chu <địa chỉ máy chủ trung tâm>".into());
    }
    let lech = if a.lenh == "cai" {
        a.giu_khoa.then_some("--giu-khoa")
    } else {
        [
            (a.ma_ghep.is_some(), "--ma-ghep"),
            (a.goc.is_some(), "--goc"),
            (a.ten.is_some(), "--ten"),
            (a.khong_tu_chay, "--khong-tu-chay"),
        ]
        .into_iter()
        .find_map(|(co, t)| co.then_some(t))
    };
    if let Some(t) = lech {
        return Err(format!("{t} không dùng với lệnh {}", a.lenh));
    }
    Ok(a)
}

/// Mã ghép từ chữ người dán: mã trần, hay liên kết của bản web (`…?ghep=<mã>`, `…&ghep=<mã>`).
pub fn ma_tu(chu: &str) -> String {
    let chu = chu.trim();
    let ma = chu.rsplit_once("ghep=").map_or(chu, |(_, sau)| sau);
    ma.split(['&', '#']).next().unwrap_or_default().trim().to_string()
}

/// Chạy một lệnh với `argv` (không gồm tên chương trình) → mã thoát.
pub fn chinh(argv: &[String]) -> i32 {
    let a = match doc(argv) {
        Ok(a) => a,
        Err(c) => {
            eprint!("{}\n{PROG}: lỗi: {c}\n", tro_giup());
            return 2;
        }
    };
    let kq = match a.lenh.as_str() {
        "help" => {
            print!("{}", tro_giup());
            return 0;
        }
        "cai" => cai(&a),
        _ => go(&a),
    };
    match kq {
        Ok(()) => 0,
        Err(c) => {
            eprintln!("✗ {c}");
            1
        }
    }
}

fn thu_muc_cai(a: &ThamSo) -> PathBuf {
    a.thu_muc
        .as_deref()
        .filter(|x| !x.is_empty())
        .map_or_else(thu_muc_mac_dinh, |x| tep::that(Path::new(x)))
}

/// Ghép bằng mã → khóa thợ mới (phiên tạm của bộ cài đăng xuất ngay).
fn ghep(may_chu: &str, ma: &str, ten: &str) -> Result<String, String> {
    let thiet_bi = tu([
        ("ten", J::Chu(format!("Bộ cài máy thợ {}", vong::hostname()))),
        ("loai", J::Chu("windows".into())),
    ]);
    let vao = MayChu::moi(may_chu, "").map_err(|e| e.to_string())?;
    let tl = vao
        .goi(
            Method::POST,
            "/api/v1/dang-nhap/ma-ghep",
            Some(&tu([("ma", J::Chu(ma.to_string())), ("thiet_bi", thiet_bi)])),
            None,
            false,
        )
        .map_err(|e| format!("Ghép với máy chủ không được: {e}"))?;
    let phien = tl.lay("phien").and_then(J::chu).unwrap_or_default().to_string();
    if phien.is_empty() {
        return Err("Máy chủ không trả phiên đăng nhập khi ghép".into());
    }
    let mc = MayChu::moi(may_chu, &phien).map_err(|e| e.to_string())?;
    let kq = mc.goi(
        Method::POST,
        "/api/v1/quan-tri/may-tho",
        Some(&tu([("ten", J::Chu(ten.to_string()))])),
        None,
        false,
    );
    // phiên tạm của bộ cài không giữ lại (thiết bị "Bộ cài máy thợ …" còn trong danh sách nhưng đã đăng xuất)
    let _ = mc.goi(Method::POST, "/api/v1/dang-xuat", None, None, false);
    let kq = kq.map_err(|e| match e {
        Loi::MayChu { ma: Some(403), .. } => "Mã ghép phải do quản trị viên tạo — chỉ quản trị viên cấp được khóa thợ.".to_string(),
        e => format!("Không cấp được khóa thợ: {e}"),
    })?;
    let khoa_tho = kq.lay("khoa").and_then(J::chu).unwrap_or_default().to_string();
    if khoa_tho.is_empty() {
        return Err("Máy chủ không trả khóa thợ".into());
    }
    Ok(khoa_tho)
}

fn cai(a: &ThamSo) -> Result<(), String> {
    let may_chu = a.may_chu.as_deref().unwrap_or_default().trim().trim_end_matches('/').to_string();
    if !(may_chu.starts_with("https://") || may_chu.starts_with("http://")) {
        return Err(format!("--may-chu phải là địa chỉ http(s)://…, nhận được {may_chu:?}"));
    }
    let goc = a
        .goc
        .as_deref()
        .filter(|x| !x.is_empty())
        .map_or_else(chay::goc_du_an, |x| tep::that(Path::new(x)));
    if !goc.join("data").join("templates").is_dir() || !goc.join("scripts").is_dir() {
        return Err(format!(
            "{} không phải thư mục dự án Bá Nin (cần scripts\\ và data\\templates\\ — script của việc chạy từ đó) — đưa --goc <thư mục dự án>",
            tep::chu(&goc)
        ));
    }
    let thu_muc = thu_muc_cai(a);
    let ten = a
        .ten
        .clone()
        .filter(|x| !x.trim().is_empty())
        .unwrap_or_else(|| format!("Máy thợ {}", vong::hostname()));
    let dich = khoa::dich_khoa(&may_chu);
    let khoa_tho = match a.ma_ghep.as_deref().map(ma_tu).filter(|m| !m.is_empty()) {
        Some(ma) => {
            let k = ghep(&may_chu, &ma, &ten)?;
            if !khoa::ghi_cred(&dich, &k, "tho") {
                return Err(format!(
                    "Đã cấp khóa thợ nhưng không lưu được vào Windows Credential Manager — đặt biến {} bằng khóa sau rồi chạy lại cai \
                     (không cần --ma-ghep): {k}",
                    khoa::BIEN_KHOA
                ));
            }
            println!("✓ Đã cấp khóa thợ \"{ten}\", lưu ở Credential Manager mục \"{dich}\".");
            k
        }
        None => std::env::var(khoa::BIEN_KHOA)
            .ok()
            .filter(|x| !x.is_empty())
            .or_else(|| khoa::doc_cred(&dich))
            .filter(|x| !x.is_empty())
            .ok_or_else(|| {
                format!(
                    "Máy này chưa có khóa thợ cho {may_chu} — quản trị viên tạo mã ghép trên bản web (trang Tiếp nhận / Nhập đơn) rồi chạy: \
                     {PROG} cai --may-chu {may_chu} --ma-ghep <mã>"
                )
            })?,
    };
    fs::create_dir_all(&thu_muc).map_err(|e| format!("Không tạo được thư mục cài {} ({e})", tep::chu(&thu_muc)))?;
    let mc = MayChu::moi(&may_chu, &khoa_tho).map_err(|e| e.to_string())?;
    let ban = cap_nhat::cai_bo(&mc, &thu_muc, &cap_nhat::chay_thu)?;
    println!("✓ Đã cài bộ nhị phân {ban} vào {}", tep::chu(&thu_muc));
    let cd = tu([
        ("may_chu", J::Chu(may_chu.clone())),
        ("goc", J::Chu(tep::chu(&goc))),
        ("ten", J::Chu(ten.clone())),
        ("ban", J::Chu(ban)),
    ]);
    fs::write(thu_muc.join(TEN_CAI_DAT), json::ghi(&cd, Some(1), false)).map_err(|e| format!("Không ghi được {TEN_CAI_DAT} ({e})"))?;
    if a.khong_tu_chay {
        println!(
            "  Chưa đăng ký tự chạy (--khong-tu-chay). Chạy tay: \"{}\" chay --may-chu {may_chu}",
            tep::chu(&thu_muc.join(cap_nhat::CAN[0]))
        );
        return Ok(());
    }
    let mut c = Command::new(thu_muc.join(cap_nhat::CAN[0]));
    c.args(["cai-tu-chay", "--may-chu", &may_chu])
        .current_dir(&goc)
        .env("BANIN_GOC", &goc);
    let s = c.status().map_err(|e| format!("Không chạy được banin-tho vừa cài ({e})"))?;
    if !s.success() {
        return Err("Đã cài nhưng chưa đăng ký được tự chạy — chạy lại sau khi sửa lỗi ở trên".into());
    }
    Ok(())
}

/// Xóa một tệp, thử lại vài lần (máy thợ vừa dừng còn giữ tệp một lúc).
fn xoa(p: &Path) -> bool {
    for _ in 0..20 {
        match fs::remove_file(p) {
            Ok(()) => return true,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return true,
            Err(_) => std::thread::sleep(Duration::from_millis(500)),
        }
    }
    false
}

fn go(a: &ThamSo) -> Result<(), String> {
    let thu_muc = thu_muc_cai(a);
    let cd = tep::json(&thu_muc.join(TEN_CAI_DAT));
    let may_chu = a
        .may_chu
        .clone()
        .or_else(|| cd.as_ref().and_then(|c| c.lay("may_chu")).and_then(J::chu).map(str::to_string))
        .map(|x| x.trim().trim_end_matches('/').to_string())
        .filter(|x| !x.is_empty())
        .ok_or_else(|| format!("Không thấy {TEN_CAI_DAT} trong {} — đưa --thu-muc / --may-chu", tep::chu(&thu_muc)))?;
    let tho = thu_muc.join(cap_nhat::CAN[0]);
    if tho.is_file() {
        let mut c = Command::new(&tho);
        c.args(["go-tu-chay", "--may-chu", &may_chu]);
        let _ = c.status(); // chưa đăng ký tác vụ thì lệnh báo lỗi — vẫn gỡ tiếp
    }
    let dich = khoa::dich_khoa(&may_chu);
    if !a.giu_khoa {
        if khoa::xoa_cred(&dich) {
            println!("✓ Đã xóa khóa thợ khỏi Credential Manager (mục \"{dich}\").");
        } else {
            println!("· Credential Manager không có khóa thợ cho {may_chu}.");
        }
    }
    let mut ten: Vec<String> = fs::read(thu_muc.join(TEN_KE))
        .ok()
        .and_then(|b| cap_nhat::doc_ke(&b))
        .unwrap_or_default()
        .into_iter()
        .map(|(t, _)| t)
        .collect();
    ten.extend([TEN_KE.to_string(), TEN_CAI_DAT.to_string()]);
    // chính bộ cài nằm trong thư mục cài (bộ có banin-cai.exe): đang chạy thì không xóa được nhưng đổi tên được — dời ra thư mục tạm
    let ban_than = std::env::current_exe().ok();
    let mut con_lai = Vec::new();
    for t in &ten {
        let p = thu_muc.join(t);
        if ban_than.as_deref().is_some_and(|b| tep::that(b) == tep::that(&p)) && p.is_file() {
            let dich = std::env::temp_dir().join(format!("{PROG}-go-{}.exe", std::process::id()));
            if fs::rename(&p, &dich).is_ok() {
                continue;
            }
        }
        if !xoa(&p) {
            con_lai.push(t.clone());
        }
    }
    cap_nhat::don(&thu_muc);
    let _ = fs::remove_dir_all(thu_muc.join(TAM));
    let _ = fs::remove_dir(&thu_muc);
    if !con_lai.is_empty() {
        return Err(format!(
            "Gỡ chưa hết — còn {} trong {} (đang chạy?) — đóng chương trình đó rồi chạy lại {PROG} go",
            con_lai.join(", "),
            tep::chu(&thu_muc)
        ));
    }
    println!("✓ Đã gỡ máy thợ khỏi {}.", tep::chu(&thu_muc));
    println!("  Thiết bị máy thợ trên máy chủ vẫn còn: thu hồi ở trang Quản trị → Thiết bị nếu không dùng máy này nữa.");
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn d(x: &[&str]) -> Result<ThamSo, String> {
        doc(&x.iter().map(|s| s.to_string()).collect::<Vec<_>>())
    }

    #[test]
    fn doc_tham_so() {
        let a = d(&["cai", "--may-chu", "https://x", "--ma-ghep=abc", "--khong-tu-chay"]).unwrap();
        assert_eq!(
            (a.lenh.as_str(), a.may_chu.as_deref(), a.ma_ghep.as_deref(), a.khong_tu_chay),
            ("cai", Some("https://x"), Some("abc"), true)
        );
        assert_eq!(d(&["go"]).unwrap().lenh, "go");
        assert_eq!(d(&["-h"]).unwrap().lenh, "help");
        for la in [
            &["cai"][..],
            &["cai", "--may-chu"],
            &["go", "--ma-ghep", "x"],
            &["cai", "--may-chu", "x", "--giu-khoa"],
            &["xoa"],
            &[],
            &["cai", "go"],
            &["cai", "--la", "1"],
        ] {
            assert!(d(la).is_err(), "{la:?}");
        }
    }

    #[test]
    fn ma_tu_lien_ket() {
        assert_eq!(ma_tu(" abc_-1 "), "abc_-1");
        assert_eq!(ma_tu("https://banin.id.vn/?ghep=ab-c"), "ab-c");
        assert_eq!(ma_tu("https://x/lam-viec/chup?muc=ho_so&ghep=Q1w#x"), "Q1w");
    }
}
