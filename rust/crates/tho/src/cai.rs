//! `banin-cai` — gói cài một tệp cho máy thợ Windows (GĐ6 docs/ke-hoach-rust.md, 28/11/2026 — người dùng chốt "làm gói cài một file bằng
//! Rust"). Thay ba bước cài tay (`dang-ky` bằng phiên app đã đăng nhập, chép nhị phân, `cai-tu-chay`):
//!
//! ```text
//! banin-cai cai --may-chu <địa chỉ> [--ma-ghep <mã | liên kết …?ghep=…>] [--thu-muc <thư mục cài>] [--goc <thư mục dự án>] [--ten <tên>]
//!               [--khong-tu-chay] [--in-khoa]
//! banin-cai go  [--thu-muc <thư mục cài>] [--may-chu <địa chỉ>] [--giu-khoa]
//! ```
//!
//! `cai`: ghép bằng mã cài máy thợ do quản trị viên tạo trên bản web (trang Quản trị → Thiết bị; `POST /api/v1/dang-nhap/ma-ghep` — phiên
//! tạm của bộ cài, máy chủ chỉ cho gọi đúng các tuyến dưới) → cấp khóa thợ
//! (`POST /api/v1/quan-tri/may-tho`) → khóa vào Credential Manager mục `khoa tho <máy chủ>.BaNin` → đăng xuất phiên tạm. Mặc định khóa
//! KHÔNG bao giờ in ra màn hình (cùng chính sách với `banin-tho dang-ky`): thử ghi Credential Manager trước khi ghép (không ghi được
//! thì dừng, chưa cấp khóa nào), khóa vừa cấp mà không lưu được thì thu hồi thiết bị đó bằng phiên tạm; `--in-khoa`: không lưu mà in
//! khóa một lần để người dùng tự đặt vào `TRUNG_TAM_KHOA_THO`. Không có `--ma-ghep` thì dùng khóa đã có. Tiếp: tải bộ nhị phân máy chủ đang phát bằng chính khóa thợ (xong hết mới dừng máy thợ bản Rust đang chạy từ chính thư mục cài — PID ở tệp `.chay` cạnh khóa một bản, `khoa::dang_chay` — rồi tráo) (`cap_nhat::cai_bo`: chữ ký Ed25519 của bộ, sha256 từng tệp,
//! chạy thử) vào thư mục cài (mặc định `%LOCALAPPDATA%\BaNin\tho\bin` — không cần quyền quản trị) → ghi `cai_dat.json` (máy chủ, thư mục
//! dự án, tên) → `banin-tho cai-tu-chay` của bản vừa cài (tác vụ Task Scheduler **BaNin\May tho** như hiện tại — thay tác vụ của bản
//! Python), thư mục làm việc = thư mục dự án (script của việc vẫn là script Python của dự án). Từ đó máy thợ tự cập nhật (`cap_nhat`).
//! `--may-chu` phải là `https://…`; `http://` chỉ nhận tới chính máy này (localhost, 127.0.0.0/8, [::1] — máy chủ thử): từ chối trước
//! khi gửi mã ghép (`may_chu::kenh_an_toan`).
//! `go`: gỡ tác vụ (`banin-tho go-tu-chay`; tác vụ còn mà không gỡ được thì dừng, chưa xóa gì), dời `banin-cai.exe` đang chạy ra thư mục
//! tạm (khác ổ đĩa: ra cạnh thư mục cài), rồi mới xóa khóa ở Credential Manager (trừ `--giu-khoa`), các tệp của bộ (theo SHA256SUMS),
//! `cai_dat.json`, `_cap_nhat/`; tệp khác trong thư mục để nguyên. Thiết bị máy thợ trên máy chủ thu hồi ở trang Quản trị.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::Duration;

use cau_hinh::json::{self, J};
use cau_hinh::tep;
use reqwest::Method;

use crate::cap_nhat::{self, TAM, TEN_KE};
use crate::may_chu::{self, Loi, MayChu, tu};
use crate::{chay, khoa, nen, vong};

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
    /// cai: không lưu khóa vừa cấp vào Credential Manager mà in ra màn hình một lần (như `banin-tho dang-ky --in-khoa`)
    pub in_khoa: bool,
}

pub fn tro_giup() -> String {
    format!(
        "Cách dùng:\n  {PROG} cai --may-chu <địa chỉ> [--ma-ghep <mã | liên kết ghép>] [--thu-muc <thư mục cài>] [--goc <thư mục dự án>]\n                [--ten <tên máy thợ>] [--khong-tu-chay] [--in-khoa]\n  {PROG} go [--thu-muc <thư mục cài>] [--may-chu <địa chỉ>] [--giu-khoa]\n\n\
cai: ghép máy này với máy chủ trung tâm bằng mã cài máy thợ quản trị viên tạo trên bản web, cấp khóa thợ, tải bộ nhị phân máy thợ\n     máy chủ đang phát (kiểm sha256), đăng ký tác vụ Task Scheduler \"BaNin\\May tho\" chạy khi đăng nhập Windows.\n     Không có --ma-ghep thì dùng khóa thợ đã lưu ở Credential Manager (cài lại / sửa).\n\
go:  gỡ tác vụ, xóa khóa thợ khỏi Credential Manager (trừ --giu-khoa), xóa các tệp đã cài.\n\n  --may-chu   https://… (http:// chỉ nhận tới chính máy này — localhost, 127.0.0.1: mã ghép, khóa thợ, nhị phân không đi kênh không mã hóa)\n  --thu-muc   mặc định {}\n  --goc       thư mục dự án Bá Nin (có scripts\\ và data\\templates\\); mặc định tìm từ thư mục đang đứng\n  --in-khoa   cai: không lưu khóa vừa cấp vào Credential Manager mà in ra màn hình một lần, để tự đặt vào biến môi trường\n              TRUNG_TAM_KHOA_THO (khi tài khoản Windows không ghi được Credential Manager); mặc định khóa không bao giờ in ra\n",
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
            "--khong-tu-chay" | "--giu-khoa" | "--in-khoa" if gan.is_none() => match ten {
                "--giu-khoa" => a.giu_khoa = true,
                "--in-khoa" => a.in_khoa = true,
                _ => a.khong_tu_chay = true,
            },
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
            (a.in_khoa, "--in-khoa"),
        ]
        .into_iter()
        .find_map(|(co, t)| co.then_some(t))
    };
    if let Some(t) = lech {
        return Err(format!("{t} không dùng với lệnh {}", a.lenh));
    }
    if a.in_khoa && a.ma_ghep.is_none() {
        return Err("--in-khoa chỉ dùng khi cấp khóa mới (kèm --ma-ghep)".into());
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

/// Ghép bằng mã → (khóa thợ mới, số thiết bị). `luu` = mục Credential Manager để lưu khóa ngay (không lưu được thì thu hồi thiết bị
/// vừa cấp, không in khóa); None (`--in-khoa`) thì không lưu. Phiên tạm của bộ cài đăng xuất ngay ở mọi nhánh.
fn ghep(may_chu: &str, ma: &str, ten: &str, luu: Option<&str>) -> Result<(String, String), String> {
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
    // Lưu khóa ngay lúc phiên tạm (quản trị viên) còn mở: không lưu được thì KHÔNG in khóa ra màn hình (lọt vào lịch sử cửa sổ lệnh,
    // nhật ký) mà thu hồi luôn thiết bị vừa cấp — không để lại khóa mồ côi còn hiệu lực trên máy chủ.
    let kq = (|| {
        let tl = kq.map_err(|e| match e {
            Loi::MayChu { ma: Some(403), .. } => {
                "Mã ghép phải là mã cài máy thợ do quản trị viên tạo (bản web: Quản trị → Thiết bị → Mã cài \
                                                  máy thợ) — mã ghép điện thoại không cấp được khóa thợ."
                    .to_string()
            }
            e => format!("Không cấp được khóa thợ: {e}"),
        })?;
        let khoa_tho = tl.lay("khoa").and_then(J::chu).unwrap_or_default().to_string();
        if khoa_tho.is_empty() {
            return Err("Máy chủ không trả khóa thợ".to_string());
        }
        let id = tl
            .lay("thiet_bi")
            .and_then(|t| t.lay("id"))
            .map(J::str)
            .filter(|i| !i.is_empty() && i.bytes().all(|b| b.is_ascii_digit()));
        if luu.is_none_or(|dich| luu_khoa(dich, &khoa_tho)) {
            return Ok((khoa_tho, id.unwrap_or_else(|| "?".to_string())));
        }
        let da_thu_hoi = id.is_some_and(|i| {
            mc.goi(Method::POST, &format!("/api/v1/quan-tri/thiet-bi/{i}/thu-hoi"), None, None, false)
                .is_ok()
        });
        Err(format!(
            "Không lưu được khóa thợ vào Windows Credential Manager — khóa vừa cấp cho \"{ten}\" không in ra màn hình{}; kiểm Credential \
             Manager của tài khoản Windows này, tạo mã ghép mới rồi chạy lại {PROG} cai (kèm --in-khoa nếu Credential Manager vẫn không ghi được)",
            if da_thu_hoi {
                " và đã thu hồi trên máy chủ"
            } else {
                ", CHƯA thu hồi được trên máy chủ — thu hồi thiết bị đó ở trang Quản trị → Thiết bị"
            }
        ))
    })();
    // phiên tạm của bộ cài không giữ lại (thiết bị "Bộ cài máy thợ …" còn trong danh sách nhưng đã đăng xuất)
    let _ = mc.goi(Method::POST, "/api/v1/dang-xuat", None, None, false);
    kq
}

/// chỉ để thử: `thu` = coi như Credential Manager không ghi được ở lần thử trước khi ghép, `luu` = lần lưu khóa vừa cấp hỏng
pub const BIEN_THU_CRED: &str = "BANIN_CAI_THU_CRED";

fn cred_hong(buoc: &str) -> bool {
    std::env::var(BIEN_THU_CRED).is_ok_and(|x| x == buoc)
}

/// Credential Manager của tài khoản Windows này ghi được không: ghi rồi xóa một mục thử riêng `thu ghi <địa chỉ>.BaNin` (không đụng mục
/// khóa thật; cùng cách với `dang-ky`) — hỏng thì dừng TRƯỚC khi gửi mã ghép, chưa cấp khóa nào.
fn thu_cred(may_chu: &str) -> bool {
    if cred_hong("thu") {
        return false;
    }
    let dich = format!("thu ghi {may_chu}.BaNin");
    let duoc = khoa::ghi_cred(&dich, "thu", "tho");
    let _ = khoa::xoa_cred(&dich);
    duoc
}

fn luu_khoa(dich: &str, khoa_tho: &str) -> bool {
    !cred_hong("luu") && khoa::ghi_cred(dich, khoa_tho, "tho")
}

fn cai(a: &ThamSo) -> Result<(), String> {
    let may_chu = a.may_chu.as_deref().unwrap_or_default().trim().trim_end_matches('/').to_string();
    // trước khi gửi gì: mã ghép (đổi được phiên quản trị), khóa thợ và nhị phân không đi qua kênh không mã hóa tới máy khác
    if !may_chu::kenh_an_toan(&may_chu) {
        return Err(format!(
            "--may-chu phải là địa chỉ https://… (http:// chỉ nhận tới chính máy này: localhost, 127.0.0.1, [::1]; không kèm tên đăng nhập, \
             tham số hay #), nhận được {may_chu:?} — mã ghép, khóa thợ và nhị phân không gửi / nhận qua kênh không mã hóa"
        ));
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
            // thử ghi Credential Manager TRƯỚC khi gửi mã ghép: không tạo thiết bị máy thợ rồi mất khóa
            if !a.in_khoa && !thu_cred(&may_chu) {
                return Err(format!(
                    "Tài khoản Windows này không ghi được Windows Credential Manager — chưa gửi mã ghép, chưa cấp khóa nào. Sửa Credential \
                     Manager rồi chạy lại {PROG} cai; hoặc chạy lại kèm --in-khoa để in khóa ra màn hình một lần rồi tự đặt vào biến môi \
                     trường {}.",
                    khoa::BIEN_KHOA
                ));
            }
            let (k, so) = ghep(&may_chu, &ma, &ten, (!a.in_khoa).then_some(dich.as_str()))?;
            if a.in_khoa {
                println!("✓ Đã cấp khóa cho \"{ten}\" (thiết bị số {so}) — không lưu vào Credential Manager. Khóa chỉ hiện lần này:");
                println!("  {k}");
                println!(
                    "  Đặt khóa vào biến môi trường {} của tài khoản chạy máy thợ, rồi xóa lịch sử màn hình này.",
                    khoa::BIEN_KHOA
                );
            } else {
                println!("✓ Đã cấp khóa thợ \"{ten}\", lưu ở Credential Manager mục \"{dich}\".");
            }
            k
        }
        None => std::env::var(khoa::BIEN_KHOA)
            .ok()
            .filter(|x| !x.is_empty())
            .or_else(|| khoa::doc_cred(&dich))
            .filter(|x| !x.is_empty())
            .ok_or_else(|| {
                format!(
                    "Máy này chưa có khóa thợ cho {may_chu} — quản trị viên tạo mã cài máy thợ trên bản web (Quản trị → Thiết bị) rồi chạy: \
                     {PROG} cai --may-chu {may_chu} --ma-ghep <mã>"
                )
            })?,
    };
    fs::create_dir_all(&thu_muc).map_err(|e| format!("Không tạo được thư mục cài {} ({e})", tep::chu(&thu_muc)))?;
    let mc = MayChu::moi(&may_chu, &khoa_tho).map_err(|e| e.to_string())?;
    let khoa_ky = cap_nhat::ky::khoa_tin(&mc, &cap_nhat::ky::khoa_thu_tu_bien());
    // dừng máy thợ cũ chỉ khi bộ mới đã tải + kiểm xong (bộ hỏng / khóa lạ / mất mạng thì máy thợ cũ chạy tiếp)
    let ban = cap_nhat::cai_bo(&mc, &thu_muc, &khoa_ky, &cap_nhat::chay_thu, &|| dung_ban_cu(&may_chu, &thu_muc))?;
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

/// Tiến trình `pid` còn chạy và đúng nhị phân `exe` (so cả đường dẫn ảnh — PowerShell `Get-Process`, có sẵn trên Windows): PID của tệp
/// `.chay` có thể đã bị tiến trình khác dùng lại; tiến trình chạy chính tệp đó trong thư mục cài thì là máy thợ của thư mục cài.
fn la_tien_trinh(pid: u32, exe: &Path) -> bool {
    if !cfg!(windows) {
        return false;
    }
    let mut c = Command::new("powershell");
    c.args([
        "-NoProfile",
        "-NonInteractive",
        "-Command",
        &format!("[Console]::OutputEncoding=[Text.Encoding]::UTF8; (Get-Process -Id {pid} -ErrorAction SilentlyContinue).Path"),
    ])
    .stdin(std::process::Stdio::null());
    chay::khong_cua_so(&mut c);
    let Ok(o) = c.output() else { return false };
    let anh = String::from_utf8_lossy(&o.stdout).trim().to_string();
    !anh.is_empty() && fs::canonicalize(&anh).is_ok_and(|a| fs::canonicalize(exe).is_ok_and(|b| a == b))
}

/// VH-8: máy thợ bản Rust đang giữ khóa một bản cho máy chủ này mà chạy từ chính thư mục cài (tệp `.chay` — khoa::dang_chay) → dừng cả
/// cây của nó ngay trước khi tráo nhị phân (bộ mới đã tải + kiểm xong), chờ khóa nhả (tối đa 15 giây). Vỏ giu-chay của nó không bị dừng:
/// máy thợ con thoát mã khác 3 thì vỏ chờ 60 giây mới chạy lại `banin-tho.exe` — lúc đó đã là bản mới. Bản chạy từ chỗ khác / bản Python để nguyên (tác vụ Task Scheduler
/// được đăng ký lại ở bước cai-tu-chay).
fn dung_ban_cu(may_chu: &str, thu_muc: &Path) {
    let Some(dc) = khoa::dang_chay(may_chu) else { return };
    let cung = |a: &Path| {
        fs::canonicalize(a)
            .ok()
            .is_some_and(|a| fs::canonicalize(thu_muc).is_ok_and(|b| a == b))
    };
    if !dc.exe.parent().is_some_and(cung) || !la_tien_trinh(dc.pid, &dc.exe) {
        return;
    }
    println!(
        "  Dừng máy thợ đang chạy từ thư mục cài (PID {}, bộ {}) trước khi thay nhị phân",
        dc.pid, dc.ban
    );
    chay::dung_cay(dc.pid);
    for _ in 0..30 {
        if khoa::dang_chay(may_chu).is_none() {
            return;
        }
        std::thread::sleep(Duration::from_millis(500));
    }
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
    // Tác vụ còn mà không gỡ được (không đủ quyền, Task Scheduler lỗi) thì DỪNG trước khi xóa gì: xóa tiếp là để lại tác vụ trỏ vào
    // banin-tho-nen.exe đã mất. Không có tác vụ (chưa đăng ký / đã gỡ) thì gỡ tiếp.
    let tho = thu_muc.join(cap_nhat::CAN[0]);
    if nen::co_tac_vu() {
        if tho.is_file() {
            let mut c = Command::new(&tho);
            c.args(["go-tu-chay", "--may-chu", &may_chu]);
            let _ = c.status(); // kết quả xét ở dưới: tác vụ còn hay không
        } else if let Err(c) = nen::go_tu_chay() {
            eprintln!("{c}");
        }
        if nen::co_tac_vu() {
            return Err(format!(
                "Không gỡ được tác vụ Task Scheduler \"{}\" (xem lỗi ở trên) — chưa xóa gì trong {}; gỡ tác vụ đó (Task Scheduler, hay chạy \
                 lại bằng tài khoản đã đăng ký nó) rồi chạy lại {PROG} go",
                nen::ten_tac_vu().trim_matches('\\'),
                tep::chu(&thu_muc)
            ));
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
    // Chính bộ cài nằm trong thư mục cài (bộ có banin-cai.exe): đang chạy thì không xóa được nhưng đổi tên được. Dời nó đi TRƯỚC khi xóa
    // khóa và tệp khác (không dời được thì chưa mất gì): ra thư mục tạm; khác ổ đĩa (đổi tên không qua ổ được) thì ra cạnh thư mục cài.
    let ban_than = std::env::current_exe().ok().map(|b| tep::that(&b));
    let cua_minh = ten
        .iter()
        .map(|t| thu_muc.join(t))
        .find(|p| p.is_file() && ban_than.as_deref() == Some(tep::that(p).as_path()));
    if let Some(p) = &cua_minh {
        let ten_tam = format!("{PROG}-go-{}.exe", std::process::id());
        let canh = thu_muc.parent().map(|cha| cha.join(&ten_tam));
        let noi = [Some(std::env::temp_dir().join(&ten_tam)), canh];
        let Some(dich) = noi.into_iter().flatten().find(|d| fs::rename(p, d).is_ok()) else {
            return Err(format!(
                "Không dời được {} đang chạy ra khỏi thư mục cài — chưa xóa khóa hay tệp nào (tác vụ tự chạy đã gỡ); chép {PROG}.exe ra nơi \
                 khác rồi chạy từ đó: {PROG} go --thu-muc \"{}\"",
                tep::chu(p),
                tep::chu(&thu_muc)
            ));
        };
        println!(
            "· {PROG}.exe đang chạy đã dời sang {} — xóa tệp đó sau khi lệnh này xong.",
            tep::chu(&dich)
        );
    }
    let dich = khoa::dich_khoa(&may_chu);
    if !a.giu_khoa {
        if khoa::xoa_cred(&dich) {
            println!("✓ Đã xóa khóa thợ khỏi Credential Manager (mục \"{dich}\").");
        } else {
            println!("· Credential Manager không có khóa thợ cho {may_chu}.");
        }
    }
    let mut con_lai = Vec::new();
    for t in &ten {
        if !xoa(&thu_muc.join(t)) {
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
        assert!(
            d(&["cai", "--may-chu", "https://x", "--ma-ghep", "m", "--in-khoa"])
                .unwrap()
                .in_khoa
        );
        assert!(!d(&["cai", "--may-chu", "https://x", "--ma-ghep", "m"]).unwrap().in_khoa);
        for la in [
            &["cai", "--may-chu", "https://x", "--in-khoa"][..], // không cấp khóa mới thì không có gì để in
            &["cai", "--may-chu", "https://x", "--ma-ghep", "m", "--in-khoa=1"],
            &["go", "--in-khoa"],
        ] {
            assert!(d(la).is_err(), "{la:?}");
        }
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

    /// Kiểm chéo (góp ý rà soát #787): http tới máy khác, địa chỉ kèm tên đăng nhập / không phải http(s) → từ chối trước khi gửi mã ghép
    /// (không mở kết nối nào: trả về ngay).
    #[test]
    fn cai_tu_choi_kenh_khong_ma_hoa_truoc_khi_gui_gi() {
        for dc in [
            "http://192.0.2.1:8600",
            "http://banin.id.vn/",
            "http://127.0.0.1@banin.id.vn",
            "http://localhost.banin.id.vn",
            "ftp://127.0.0.1",
            "banin.id.vn",
        ] {
            let a = ThamSo {
                lenh: "cai".into(),
                may_chu: Some(dc.into()),
                ma_ghep: Some("m".repeat(32)),
                ..ThamSo::default()
            };
            let dau = std::time::Instant::now();
            let kq = cai(&a);
            assert!(
                matches!(&kq, Err(c) if c.contains("https://") && !c.contains(&"m".repeat(32))),
                "{dc}: {kq:?}"
            );
            assert!(dau.elapsed() < Duration::from_secs(2), "{dc}: không được thử nối");
        }
    }

    #[test]
    fn ma_tu_lien_ket() {
        assert_eq!(ma_tu(" abc_-1 "), "abc_-1");
        assert_eq!(ma_tu("https://banin.id.vn/?ghep=ab-c"), "ab-c");
        assert_eq!(ma_tu("https://x/lam-viec/chup?muc=ho_so&ghep=Q1w#x"), "Q1w");
    }

    /// Kiểm chéo #912: chỉ dừng PID của tệp `.chay` khi tiến trình đó đúng nhị phân (cả đường dẫn) — PID dùng lại không bị dừng nhầm.
    #[cfg(windows)]
    #[test]
    fn la_tien_trinh_so_ca_duong_dan() {
        let d = std::env::temp_dir().join(format!("banin_la_tien_trinh_{}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(d.join("khac")).unwrap();
        let he = std::env::var_os("SystemRoot")
            .map(PathBuf::from)
            .unwrap_or_else(|| PathBuf::from(r"C:\Windows"));
        let exe = d.join("banin-tho.exe");
        fs::copy(he.join("System32").join("PING.EXE"), &exe).unwrap();
        fs::copy(&exe, d.join("khac").join("banin-tho.exe")).unwrap();
        let mut con = Command::new(&exe)
            .args(["-n", "30", "127.0.0.1"])
            .stdout(std::process::Stdio::null())
            .spawn()
            .unwrap();
        assert!(la_tien_trinh(con.id(), &exe));
        assert!(
            !la_tien_trinh(con.id(), &d.join("khac").join("banin-tho.exe")),
            "cùng tên, khác thư mục"
        );
        assert!(!la_tien_trinh(std::process::id(), &exe), "PID của tiến trình khác");
        let _ = con.kill();
        let pid = con.id();
        let _ = con.wait();
        assert!(!la_tien_trinh(pid, &exe), "đã thoát");
        let _ = fs::remove_dir_all(&d);
    }
}
