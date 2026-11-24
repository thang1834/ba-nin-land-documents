//! `banin phat-hanh-app` = `python trung_tam/trien_khai/phat_hanh_app.py` (docs/app-windows.md mục 5d: dựng vỏ app Windows bằng
//! `npm run tauri build`, ký bằng khóa riêng qua biến môi trường của lệnh dựng, chép bộ cài + ban.json lên máy chủ, hỏi lại tuyến
//! /api/v1/ban-app) và `banin phat-hanh-android` = `phat_hanh_android.py` (docs/may-chu-trung-tam.md mục 5k: `gradlew assembleRelease`,
//! chép BaNinQuet_<bản>.apk + ban.json, hỏi lại bản / băm / cỡ). Cùng tham số, dòng in, mã thoát, lệnh gửi đi; ban.json cùng byte trừ
//! giờ `luc`.

use std::path::{Path, PathBuf};

use cau_hinh::json::{self, J, Tu};
use cau_hinh::tep;
use regex::Regex;
use sha2::{Digest, Sha256};

use super::tham_so::{self, Kieu};
use super::{Dung, Kq, Ngoai, ThuMucTam, bang, co_tren_path, doc_chu, luc_bay_gio, nhuong, ten_kieu};

const TAM: &str = "/tmp/banin-ban-app";
const CONG: u16 = 8600;
const NEN_APP: &str = "windows-x86_64";
const NEN_ANDROID: &str = "android-apk";

const KHAI_APP: [(&str, Kieu); 4] = [
    ("--khoa", Kieu::Mot),
    ("--ghi-chu", Kieu::Mot),
    ("--khoa-ky", Kieu::Mot),
    ("--khong-dung", Kieu::Co),
];
const KHAI_ANDROID: [(&str, Kieu); 4] = [
    ("--khoa", Kieu::Mot),
    ("--ghi-chu", Kieu::Mot),
    ("--khong-dung", Kieu::Co),
    ("--apk", Kieu::Mot),
];

fn s(v: &[&str]) -> Vec<String> {
    v.iter().map(|x| (*x).to_string()).collect()
}

/// `Path(str(p)).name` của một tên chương trình
fn ten_cuoi(p: &str) -> &str {
    let p = p.trim_end_matches(['/', '\\']);
    p.rsplit(['/', '\\']).next().unwrap_or(p)
}

/// `chay(lenh, check=True)`: lỗi → "Dừng: lệnh <Path(cmd[0]).name> thoát mã N" (except ở cuối script).
fn chay(nx: &mut Ngoai, lenh: &[String], cwd: Option<&Path>, env: &[(&str, String)], bat: bool) -> Kq<String> {
    nx.chay(lenh, cwd, env, bat)?.map_err(|ma| {
        Dung::Thoat(format!(
            "Dừng: lệnh {} thoát mã {ma}",
            ten_cuoi(lenh.first().map_or("", String::as_str))
        ))
    })
}

/// Phần chung đầu lượt: tham số, gốc dự án, ssh / scp có trên PATH.
fn bat_dau(argv: &[String], khai: &[(&'static str, Kieu)], loai_tru: &[[&str; 2]]) -> Kq<(tham_so::ThamSo, PathBuf)> {
    let Some(ts) = tham_so::doc(argv, khai, &["--khoa"], loai_tru) else {
        return nhuong("tham số khác dạng đủ");
    };
    let Ok(goc) = cau_hinh::tim_goc() else {
        return nhuong("không thấy thư mục dự án");
    };
    if let Some(t) = ["ssh", "scp"].iter().find(|t| !co_tren_path(t)) {
        return nhuong(format!("không thấy {t} trên PATH"));
    }
    Ok((ts, goc))
}

/// Số bản đọc bằng regex trong file (`re.search(…).group(1)`); không đọc được / không khớp (Python ném lỗi) → nhường.
fn so_ban(tep_ban: &Path, mau: &str) -> Kq<String> {
    let Ok(Some(chu)) = doc_chu(tep_ban) else {
        return nhuong(format!("không đọc được {}", tep::ten(tep_ban)));
    };
    let Ok(re) = Regex::new(mau) else {
        return nhuong("regex");
    };
    match re.captures(&chu).and_then(|m| m.get(1)) {
        Some(m) => Ok(m.as_str().to_string()),
        None => nhuong(format!("không thấy số bản trong {}", tep::ten(tep_ban))),
    }
}

fn sha256_tep(p: &Path) -> Kq<String> {
    match std::fs::read(p) {
        Ok(b) => Ok(Sha256::digest(b).iter().map(|x| format!("{x:02x}")).collect()),
        Err(e) => nhuong(format!("không đọc được tệp ({:?})", e.kind())),
    }
}

fn tu(cac: Vec<(&str, J)>) -> J {
    J::Tu(Tu(cac.into_iter().map(|(k, v)| (k.to_string(), v)).collect()))
}

/// `chep_len(may, khoa, nen, bo_cai, ban_json, lenh_hoi)` → chữ lenh_hoi in ra.
fn chep_len(nx: &mut Ngoai, may: &str, khoa: &str, nen: &str, bo_cai: &Path, ban_json: &J, lenh_hoi: &str) -> Kq<String> {
    let thu_muc = format!("/var/lib/banin/ban_app/{nen}");
    let ssh = s(&["-i", khoa, "-o", "BatchMode=yes"]);
    let co = std::fs::metadata(bo_cai)
        .map(|m| m.len())
        .or_else(|_| nhuong("không đọc được bộ cài"))?;
    println!(
        "Bản {}: {}, {} → {may}",
        J::str_hoac(ban_json.lay("ban")),
        tep::ten(bo_cai),
        tep::mb(co)
    );
    {
        let tam = ThuMucTam::moi()?;
        let tep_json = tam.0.join("ban.json");
        if std::fs::write(&tep_json, tep::chu_tep(&json::ghi(ban_json, Some(1), false))).is_err() {
            return nhuong("không ghi được ban.json tạm");
        }
        chay(
            nx,
            &[s(&["ssh"]), ssh.clone(), s(&[may, &format!("rm -rf {TAM} && mkdir -p {TAM}")])].concat(),
            None,
            &[],
            false,
        )?;
        let scp = [
            s(&["scp"]),
            ssh.clone(),
            s(&["-q", &tep::chu(bo_cai), &tep::chu(&tep_json), &format!("{may}:{TAM}/")]),
        ]
        .concat();
        chay(nx, &scp, None, &[], false)?;
    }
    let ten = tep::ten(bo_cai);
    let cai = format!("sudo install -o banin -g banin -m 644 {TAM}");
    let lenh = [
        format!("sudo install -d -o banin -g banin -m 755 {thu_muc}"),
        format!("{cai}/'{ten}' {thu_muc}/"),
        format!("{cai}/ban.json {thu_muc}/"),
        format!("sudo find {thu_muc} -type f ! -name '{ten}' ! -name ban.json -delete"),
        format!("rm -rf {TAM}"),
        lenh_hoi.to_string(),
    ];
    chay(nx, &[s(&["ssh"]), ssh, s(&[may, &lenh.join(" && ")])].concat(), None, &[], true)
}

fn lenh_hoi(nen: &str) -> String {
    format!("curl -s 'http://127.0.0.1:{CONG}/api/v1/ban-app/{nen}?ban=0.0.0'")
}

fn chua_phat(cai: &str) -> Dung {
    Dung::Thoat(format!(
        "Dừng: đã chép {cai} lên nhưng máy chủ chưa phát nó — máy chủ chưa đặt TRUNG_TAM_BAN_APP (chạy dua_len.py kèm --cai-dat <tên miền> \
         một lần) hoặc đang chạy bản mã cũ"
    ))
}

/// `shutil.which(cmd)` của Python 3.13 (Windows: thư mục hiện tại trước, đuôi PATHEXT viết như trong biến).
fn which(cmd: &str) -> Option<String> {
    let path = std::env::var("PATH").ok()?;
    if cfg!(windows) {
        let mut dirs: Vec<String> = Vec::new();
        if std::env::var_os("NoDefaultCurrentDirectoryInExePath").is_none() {
            dirs.push(".".to_string());
        }
        dirs.extend(path.split(';').map(str::to_string));
        let pathext = std::env::var("PATHEXT")
            .ok()
            .filter(|x| !x.is_empty())
            .unwrap_or_else(|| ".COM;.EXE;.BAT;.CMD;.VBS;.VBE;.JS;.JSE;.WSF;.WSH;.MSC".to_string());
        let mut files: Vec<String> = pathext
            .split(';')
            .filter(|e| !e.is_empty())
            .map(|e| format!("{cmd}{}", e.trim_end_matches('.')))
            .collect();
        if pathext
            .split(';')
            .filter(|e| !e.is_empty())
            .any(|e| cmd.to_uppercase().ends_with(&e.trim_end_matches('.').to_uppercase()))
        {
            files.insert(0, cmd.to_string());
        }
        let mut thay = std::collections::HashSet::new();
        for d in dirs {
            if !thay.insert(d.to_lowercase().replace('/', "\\")) {
                continue;
            }
            for f in &files {
                let ten = if d.is_empty() || d.ends_with(['\\', '/', ':']) {
                    format!("{d}{f}")
                } else {
                    format!("{d}\\{f}")
                };
                let p = Path::new(&ten);
                if p.exists() && !p.is_dir() {
                    return Some(ten);
                }
            }
        }
        None
    } else {
        path.split(':')
            .map(|d| {
                if d.is_empty() {
                    cmd.to_string()
                } else {
                    format!("{}/{cmd}", d.trim_end_matches('/'))
                }
            })
            .find(|t| {
                let p = Path::new(t);
                p.is_file() && chay_duoc(p)
            })
    }
}

#[cfg(unix)]
fn chay_duoc(p: &Path) -> bool {
    use std::os::unix::fs::PermissionsExt;
    std::fs::metadata(p).is_ok_and(|m| m.permissions().mode() & 0o111 != 0)
}

#[cfg(not(unix))]
fn chay_duoc(_: &Path) -> bool {
    true
}

/// `.secrets/cap_nhat_app.key` của dự án; chạy từ worktree thì của thư mục dự án chính.
fn khoa_ky_mac_dinh(goc: &Path) -> PathBuf {
    let tep_k = goc.join(".secrets").join("cap_nhat_app.key");
    let ten = |p: Option<&Path>| p.and_then(Path::file_name).map(|x| x.to_string_lossy().into_owned());
    if !tep_k.is_file()
        && ten(goc.parent()).as_deref() == Some("worktrees")
        && ten(goc.parent().and_then(Path::parent)).as_deref() == Some(".claude")
        && let Some(chinh) = goc.ancestors().nth(3)
    {
        return chinh.join(".secrets").join("cap_nhat_app.key");
    }
    tep_k
}

pub fn chay_app(argv: &[String], nx: &mut Ngoai) -> Kq<()> {
    let (ts, goc) = bat_dau(argv, &KHAI_APP, &[])?;
    let (may, khoa) = (ts.vi_tri.clone(), ts.mot("--khoa").unwrap_or_default().to_string());
    let ghi_chu = loi::py::cat(ts.mot("--ghi-chu").unwrap_or_default()).to_string();
    let khong_dung = ts.co("--khong-dung");
    let vo_app = goc.join("vo_app");
    let khoa_ky = ts
        .mot("--khoa-ky")
        .filter(|k| !k.is_empty())
        .map_or_else(|| khoa_ky_mac_dinh(&goc), tep::path);
    if !khong_dung && !khoa_ky.is_file() {
        return Err(Dung::Thoat(format!(
            "Dừng: không có khóa ký bản cập nhật ({}) — docs/app-windows.md mục 5d",
            tep::chu(&khoa_ky)
        )));
    }
    let ban = so_ban(
        &vo_app.join("src-tauri").join("Cargo.toml"),
        r#"(?ms)^\[package\].*?^version\s*=\s*"([^"]+)""#,
    )?;
    let bo_cai = vo_app
        .join("src-tauri")
        .join("target")
        .join("release")
        .join("bundle")
        .join("nsis")
        .join(format!("BaNin_{ban}_x64-setup.exe"));
    if !khong_dung {
        // dung(khoa_ky): khóa riêng vào biến môi trường của riêng lệnh dựng (khóa không đặt mật khẩu)
        let Some(npm) = which("npm") else {
            return Err(Dung::Thoat(
                "Dừng: không tìm thấy npm (cài Node.js — docs/app-windows.md mục 2)".into(),
            ));
        };
        let Ok(Some(k)) = doc_chu(&khoa_ky) else {
            return nhuong("không đọc được khóa ký");
        };
        let env = [
            ("TAURI_SIGNING_PRIVATE_KEY", loi::py::cat(&k).to_string()),
            ("TAURI_SIGNING_PRIVATE_KEY_PASSWORD", String::new()),
        ];
        let lenh = s(&[
            &npm,
            "run",
            "tauri",
            "--",
            "build",
            "--config",
            "src-tauri/tauri.phat-hanh.conf.json",
        ]);
        chay(nx, &lenh, Some(&vo_app), &env, false)?;
    }
    // tao_ban_json: chữ ký là NỘI DUNG file .sig cạnh bộ cài
    let chu_ky = PathBuf::from(format!("{}.sig", tep::chu(&bo_cai)));
    if !bo_cai.is_file() || !chu_ky.is_file() {
        return Err(Dung::Thoat(format!(
            "Dừng: chưa có bộ cài đã ký của bản {ban} ({} và file .sig) — chạy lại không kèm --khong-dung",
            tep::ten(&bo_cai)
        )));
    }
    let Ok(Some(sig)) = doc_chu(&chu_ky) else {
        return nhuong("không đọc được file .sig");
    };
    let ban_json = tu(vec![
        ("ban", J::from(ban.as_str())),
        ("tep", J::from(tep::ten(&bo_cai))),
        ("chu_ky", J::from(loi::py::cat(&sig))),
        ("ghi_chu", J::from(ghi_chu)),
        ("luc", J::from(luc_bay_gio())),
    ]);
    let tra = chep_len(nx, &may, &khoa, NEN_APP, &bo_cai, &ban_json, &lenh_hoi(NEN_APP))?;
    let dang_phat = match json::doc(&tra) {
        Err(_) => None,
        Ok(J::Tu(t)) => t.lay("version").cloned(),
        Ok(v) => {
            return Err(Dung::Vo(format!(
                "AttributeError: '{}' object has no attribute 'get'",
                ten_kieu(&v)
            )));
        }
    };
    if dang_phat != Some(J::Chu(ban.clone())) {
        return Err(chua_phat(&format!("bản {ban}")));
    }
    println!("Máy chủ đang phát bản {ban} — app đang mở sẽ thấy khi mở lại hoặc bấm Kiểm tra bản mới");
    Ok(())
}

/// `phat_hanh_android.dang_phat_dung(tra, ban_json)`
fn dang_phat_dung(tra: &str, ban_json: &J) -> bool {
    let Ok(J::Tu(tt)) = json::doc(tra) else {
        return false;
    };
    let url = tt.lay("url").map_or_else(String::new, J::str);
    bang(tt.lay("version"), ban_json.lay("ban"))
        && bang(tt.lay("sha256"), ban_json.lay("sha256"))
        && bang(tt.lay("size"), ban_json.lay("co"))
        && url.ends_with(&format!("/{}", J::str_hoac(ban_json.lay("tep"))))
}

pub fn chay_android(argv: &[String], nx: &mut Ngoai) -> Kq<()> {
    let (ts, goc) = bat_dau(argv, &KHAI_ANDROID, &[["--khong-dung", "--apk"]])?;
    let (may, khoa) = (ts.vi_tri.clone(), ts.mot("--khoa").unwrap_or_default().to_string());
    let ghi_chu = loi::py::cat(ts.mot("--ghi-chu").unwrap_or_default()).to_string();
    let android = goc.join("ba-nin-quet").join("App").join("Android");
    let apk_dung = android
        .join("app")
        .join("build")
        .join("outputs")
        .join("apk")
        .join("release")
        .join("app-release.apk");
    let ban = so_ban(&android.join("app").join("build.gradle.kts"), r#"versionName\s*=\s*"([^"]+)""#)?;
    let apk = if let Some(a) = ts.mot("--apk").filter(|a| !a.is_empty()) {
        tep::path(a)
    } else {
        if !ts.co("--khong-dung") {
            // dung(): AGP chỉ ra app-release.apk khi có khóa ký (không có thì ra app-release-unsigned.apk)
            let gradlew = android.join(if cfg!(windows) { "gradlew.bat" } else { "gradlew" });
            let bat = std::time::SystemTime::now();
            chay(nx, &[tep::chu(&gradlew), "assembleRelease".to_string()], Some(&android), &[], false)?;
            let moi = std::fs::metadata(&apk_dung).and_then(|m| m.modified()).is_ok_and(|t| t >= bat);
            if !apk_dung.is_file() || !moi {
                return Err(Dung::Thoat(
                    "Dừng: dựng xong nhưng không ra APK đã ký — local.properties của app chưa khai banin.signing \
                     (ba-nin-quet/App/Android/README.md)"
                        .into(),
                ));
            }
        }
        apk_dung
    };
    if !apk.is_file() {
        return Err(Dung::Thoat(format!(
            "Dừng: không có APK {} — chạy lại không kèm --khong-dung",
            tep::chu(&apk)
        )));
    }
    let ten = format!("BaNinQuet_{ban}.apk");
    let (tra, ban_json) = {
        let tam = ThuMucTam::moi()?;
        let ban_sao = tam.0.join(&ten);
        if std::fs::copy(&apk, &ban_sao).is_err() {
            return nhuong("không chép được APK");
        }
        let co = std::fs::metadata(&ban_sao).map(|m| m.len()).unwrap_or(0);
        let ban_json = tu(vec![
            ("ban", J::from(ban.as_str())),
            ("tep", J::from(ten.as_str())),
            ("sha256", J::from(sha256_tep(&ban_sao)?)),
            ("co", J::from(usize::try_from(co).unwrap_or(usize::MAX))),
            ("ghi_chu", J::from(ghi_chu)),
            ("luc", J::from(luc_bay_gio())),
        ]);
        (
            chep_len(nx, &may, &khoa, NEN_ANDROID, &ban_sao, &ban_json, &lenh_hoi(NEN_ANDROID))?,
            ban_json,
        )
    };
    if !dang_phat_dung(&tra, &ban_json) {
        return Err(chua_phat(&ten));
    }
    println!("Máy chủ đang phát {ten} — nút \"Tải Bá Nin Quét (Android)\" ở trang đầu tải bản này");
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hoi_lai_may_chu_nhu_python() {
        let bj = tu(vec![
            ("ban", J::from("0.1.0")),
            ("tep", J::from("BaNinQuet_0.1.0.apk")),
            ("sha256", J::from("ab")),
            ("co", J::Nguyen(12)),
        ]);
        let dung = r#"{"version": "0.1.0", "sha256": "ab", "size": 12.0, "url": "https://x/ban-app/android-apk/BaNinQuet_0.1.0.apk"}"#;
        assert!(dang_phat_dung(dung, &bj));
        assert!(!dang_phat_dung("", &bj) && !dang_phat_dung("[]", &bj));
        assert!(!dang_phat_dung(&dung.replace("\"ab\"", "\"cd\""), &bj));
    }

    #[test]
    fn ban_json_thut_1_nhu_json_dumps() {
        let bj = tu(vec![("ban", J::from("0.2.0")), ("ghi_chu", J::from("Sửa \"lỗi\"\n"))]);
        assert_eq!(
            json::ghi(&bj, Some(1), false),
            "{\n \"ban\": \"0.2.0\",\n \"ghi_chu\": \"Sửa \\\"lỗi\\\"\\n\"\n}"
        );
        assert_eq!(ten_cuoi(r"C:\Program Files\nodejs\npm.CMD"), "npm.CMD");
    }
}
