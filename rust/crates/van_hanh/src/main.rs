//! `banin-van-hanh` — bản Rust của `trung_tam/trien_khai/van_hanh.py` (vận hành máy chủ trung tâm, chạy bằng root): cùng lệnh, tham
//! số, câu in, mã thoát, file ghi. Dòng lệnh chỉ nhận đúng các dạng bản Python nhận chắc chắn (`--x giá-trị`, `--x=giá-trị`);
//! dạng khác (viết tắt tùy chọn, `-h`, thiếu / thừa tham số, giá trị bắt đầu bằng `-`…) thì thoát mã 75 để vỏ
//! `/usr/local/bin/banin-van-hanh` chạy bản Python (argparse in lỗi / trợ giúp của nó).

mod bao;
mod drive;
mod gio;
mod http;
mod json;
mod kiem_tra;
mod lenh;
mod loi;
mod ma_hoa;
mod moi;
mod phan_rust;
mod py;
mod sao_luu;
mod so_do;
mod tar;

use std::path::PathBuf;
use std::process::ExitCode;

use loi::{Kq, Loi};
use moi::Moi;

/// Mã thoát "nhường bản Python" (EX_TEMPFAIL, như `banin` — bản Python không bao giờ thoát mã này)
const MA_NHUONG: u8 = 75;
/// File (tùy chọn) nhận thêm một dòng `<lý do>` mỗi lần nhường
const BIEN_NHUONG: &str = "BANIN_VAN_HANH_NHUONG";

#[derive(Debug, PartialEq)]
enum Lenh {
    SaoLuu {
        giu: Option<i64>,
    },
    KhoiPhuc {
        liet_ke: bool,
        csdl: Option<String>,
        ban: Option<String>,
        kho_tep: Option<String>,
        thu: bool,
        mau: i64,
    },
    KiemTra,
    DangChay,
    BaoThu,
    RustTrangThai,
    RustDoi {
        bat: bool,
        phan: String,
        gia_tri: Option<String>,
        bat_chap_viec: bool,
    },
    RustKiem {
        thu_muc: Option<String>,
        ma: Option<String>,
    },
    RustLui {
        bat_chap_viec: bool,
    },
    RustCai {
        nguon: String,
        sha256: Option<String>,
        ma: Option<String>,
    },
    RustChuanBi,
}

/// `int(x)` của Python cho tham số (khoảng trắng hai đầu, dấu, `_` giữa các chữ số)
fn int_py(x: &str) -> Option<i64> {
    let t = py::strip(x);
    let (dau, so) = match t.strip_prefix('-') {
        Some(s) => (-1, s),
        None => (1, t.strip_prefix('+').unwrap_or(t)),
    };
    if so.is_empty() || so.starts_with('_') || so.ends_with('_') || so.contains("__") {
        return None;
    }
    let chu: String = so.chars().filter(|c| *c != '_').collect();
    if !chu.bytes().all(|c| c.is_ascii_digit()) {
        return None;
    }
    chu.parse::<i64>().ok().map(|n| n * dau)
}

/// Tách tham số theo bảng tùy chọn: (tùy chọn có giá trị, cờ, tham số vị trí). Dạng lạ → None (nhường).
/// (tùy chọn có giá trị, cờ, tham số vị trí)
type Tach<'a> = (Vec<(&'a str, &'a str)>, Vec<&'a str>, Vec<&'a str>);

fn tach<'a>(args: &'a [String], co_gia_tri: &[&str], co: &[&str]) -> Option<Tach<'a>> {
    let (mut gt, mut cac_co, mut vi_tri) = (Vec::new(), Vec::new(), Vec::new());
    let mut i = 0;
    while i < args.len() {
        let a = args[i].as_str();
        if a.starts_with('-') {
            if let Some((k, v)) = a.split_once('=')
                && co_gia_tri.contains(&k)
            {
                gt.push((k, v));
            } else if co_gia_tri.contains(&a) {
                let v = args.get(i + 1)?;
                if v.starts_with('-') {
                    return None;
                }
                gt.push((a, v.as_str()));
                i += 1;
            } else if co.contains(&a) {
                cac_co.push(a);
            } else {
                return None;
            }
        } else {
            vi_tri.push(a);
        }
        i += 1;
    }
    Some((gt, cac_co, vi_tri))
}

fn cuoi<'a>(gt: &[(&str, &'a str)], k: &str) -> Option<&'a str> {
    gt.iter().rev().find(|(x, _)| *x == k).map(|(_, v)| *v)
}

fn doc_lenh(args: &[String]) -> Option<Lenh> {
    let (dau, sau) = args.split_first()?;
    match dau.as_str() {
        "sao-luu" => {
            let (gt, _, vt) = tach(sau, &["--giu"], &[])?;
            if !vt.is_empty() {
                return None;
            }
            let giu = match cuoi(&gt, "--giu") {
                Some(v) => Some(int_py(v)?),
                None => None,
            };
            Some(Lenh::SaoLuu { giu })
        }
        "khoi-phuc" => {
            let (gt, co, vt) = tach(sau, &["--csdl", "--ban", "--kho-tep", "--mau"], &["--liet-ke", "--thu"])?;
            if !vt.is_empty() {
                return None;
            }
            let mau = match cuoi(&gt, "--mau") {
                Some(v) => int_py(v)?,
                None => 20,
            };
            let lenh = Lenh::KhoiPhuc {
                liet_ke: co.contains(&"--liet-ke"),
                csdl: cuoi(&gt, "--csdl").map(String::from),
                ban: cuoi(&gt, "--ban").map(String::from),
                kho_tep: cuoi(&gt, "--kho-tep").map(String::from),
                thu: co.contains(&"--thu"),
                mau,
            };
            // không chế độ nào: p.error của argparse → để bản Python in
            if let Lenh::KhoiPhuc {
                liet_ke: false,
                thu: false,
                csdl,
                kho_tep,
                ..
            } = &lenh
                && csdl.as_deref().unwrap_or("").is_empty()
                && kho_tep.as_deref().unwrap_or("").is_empty()
            {
                return None;
            }
            Some(lenh)
        }
        "kiem-tra" | "dang-chay" | "bao-thu" => {
            if !sau.is_empty() {
                return None;
            }
            Some(match dau.as_str() {
                "kiem-tra" => Lenh::KiemTra,
                "dang-chay" => Lenh::DangChay,
                _ => Lenh::BaoThu,
            })
        }
        "rust" => doc_rust(sau),
        _ => None,
    }
}

fn doc_rust(args: &[String]) -> Option<Lenh> {
    let (viec, sau) = args.split_first()?;
    let la_phan = |p: &str| phan_rust::PHAN_RUST.iter().any(|x| x.ten == p);
    match viec.as_str() {
        "trang-thai" | "chuan-bi" => {
            if !sau.is_empty() {
                return None;
            }
            Some(if viec == "trang-thai" {
                Lenh::RustTrangThai
            } else {
                Lenh::RustChuanBi
            })
        }
        "bat" | "tat" => {
            let (_, co, vt) = tach(sau, &[], &["--bat-chap-viec"])?;
            let bat = viec == "bat";
            let toi_da = if bat { 2 } else { 1 };
            if vt.is_empty() || vt.len() > toi_da || !la_phan(vt[0]) {
                return None;
            }
            Some(Lenh::RustDoi {
                bat,
                phan: vt[0].to_string(),
                gia_tri: vt.get(1).map(|s| s.to_string()),
                bat_chap_viec: !co.is_empty(),
            })
        }
        "kiem" => {
            let (gt, _, vt) = tach(sau, &["--thu-muc", "--ma"], &[])?;
            if !vt.is_empty() {
                return None;
            }
            Some(Lenh::RustKiem {
                thu_muc: cuoi(&gt, "--thu-muc").map(String::from),
                ma: cuoi(&gt, "--ma").map(String::from),
            })
        }
        "lui" => {
            let (_, co, vt) = tach(sau, &[], &["--bat-chap-viec"])?;
            if !vt.is_empty() {
                return None;
            }
            Some(Lenh::RustLui {
                bat_chap_viec: !co.is_empty(),
            })
        }
        "cai" => {
            let (gt, _, vt) = tach(sau, &["--sha256", "--ma"], &[])?;
            if vt.len() != 1 {
                return None;
            }
            Some(Lenh::RustCai {
                nguon: vt[0].to_string(),
                sha256: cuoi(&gt, "--sha256").map(String::from),
                ma: cuoi(&gt, "--ma").map(String::from),
            })
        }
        _ => None,
    }
}

fn chay(moi: &Moi, lenh: Lenh) -> Kq<u8> {
    if !moi.duoc_chay() {
        return Err(Loi::Thoat("Chạy bằng root: sudo banin-van-hanh …".into()));
    }
    let env = moi::doc_env(&moi.p(moi::TEP_ENV));
    moi::tao_thu_muc(&moi.p(moi::THU_MUC_TT), 0o700)?;
    let ma_mac_dinh = || moi::hien(&moi.p(moi::APP));
    match lenh {
        Lenh::SaoLuu { giu } => {
            let giu_kq = match giu.filter(|g| *g != 0) {
                Some(g) => Ok(g),
                None => {
                    let v = moi::lay(&env, "SAO_LUU_GIU").filter(|v| !v.is_empty()).unwrap_or("30");
                    int_py(v).ok_or_else(|| Loi::nem("ValueError", format!("invalid literal for int() with base 10: {}", py::repr_str(v))))
                }
            };
            match giu_kq {
                Ok(g) => sao_luu::chay_sao_luu(moi, &env, g)?,
                Err(e) => {
                    // lỗi đọc SAO_LUU_GIU nằm trong khối try của bản Python: cũng ghi trạng thái + báo
                    let tep = moi.p(moi::THU_MUC_TT).join("sao_luu.json");
                    let mut tt = moi::doc_json(&tep).unwrap_or_else(json::Gt::doi);
                    let mut lc = json::Gt::doi();
                    lc.dat("luc", json::Gt::chuoi(gio::Luc::bay_gio().isoformat()));
                    lc.dat("loi", json::Gt::chuoi(e.ten_cau()));
                    tt.dat("loi_cuoi", lc);
                    moi::ghi_json(&tep, &tt)?;
                    bao::gui_ntfy(&env, "Bá Nin: sao lưu HỎNG", &e.ten_cau(), 4, &["warning"]);
                    return Err(e);
                }
            }
        }
        Lenh::KhoiPhuc {
            liet_ke,
            csdl,
            ban,
            kho_tep,
            thu,
            mau,
        } => {
            if thu {
                sao_luu::chay_thu_khoi_phuc(moi, &env, mau)?;
            } else if liet_ke {
                sao_luu::liet_ke(moi)?;
            } else {
                sao_luu::khoi_phuc(moi, &env, csdl.as_deref(), ban.as_deref(), kho_tep.as_deref())?;
            }
        }
        Lenh::KiemTra => kiem_tra::kiem_tra(moi, &env)?,
        Lenh::DangChay => return kiem_tra::dang_chay(),
        Lenh::BaoThu => {
            let ten = moi::lay(&env, "TEN_MIEN").map(String::from).unwrap_or_else(moi::ten_may);
            let nd = format!("Máy chủ {ten} gửi tin thử lúc {}.", gio::Luc::bay_gio().nhan_gio());
            if !bao::gui_ntfy(&env, "Bá Nin: tin thử", &nd, 3, &[]) {
                return Err(Loi::Thoat("Không gửi được (thiếu NTFY_URL trong /etc/banin/van_hanh.env?)".into()));
            }
        }
        Lenh::RustTrangThai => phan_rust::Rust::new(moi).trang_thai()?,
        Lenh::RustChuanBi => phan_rust::Rust::new(moi).chuan_bi()?,
        Lenh::RustDoi {
            bat,
            phan,
            gia_tri,
            bat_chap_viec,
        } => {
            let ma = PathBuf::from(ma_mac_dinh());
            phan_rust::Rust::new(moi).doi_phan(&phan, bat, gia_tri.as_deref(), bat_chap_viec, &ma)?;
        }
        Lenh::RustKiem { thu_muc, ma } => {
            let r = phan_rust::Rust::new(moi);
            let d = match thu_muc.filter(|t| !t.is_empty()) {
                Some(t) => PathBuf::from(t),
                None => r.ban_rust("hien_tai").ok_or_else(|| {
                    Loi::Thoat("Chưa có bản Rust nào (/opt/banin/rust/hien_tai) — đưa lên bằng dua_len.py --rust-ci".into())
                })?,
            };
            let ma = PathBuf::from(ma.unwrap_or_else(ma_mac_dinh));
            let loi = r.kiem(&d, &ma, None)?;
            println!(
                "{}",
                if loi.is_empty() {
                    "Đạt".to_string()
                } else {
                    format!("HỎNG {} mục", loi.len())
                }
            );
            return Ok(u8::from(!loi.is_empty()));
        }
        Lenh::RustLui { bat_chap_viec } => phan_rust::Rust::new(moi).lui(bat_chap_viec)?,
        Lenh::RustCai { nguon, sha256, ma } => {
            let ma = PathBuf::from(ma.unwrap_or_else(ma_mac_dinh));
            phan_rust::Rust::new(moi).cai(&PathBuf::from(nguon), sha256.as_deref(), &ma)?;
        }
    }
    Ok(0)
}

fn nhuong(ly_do: &str) -> ExitCode {
    if let Some(tep) = std::env::var_os(BIEN_NHUONG).filter(|t| !t.is_empty())
        && let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(tep)
    {
        use std::io::Write;
        let _ = writeln!(f, "{}", ly_do.replace(['\n', '\t'], " "));
    }
    ExitCode::from(MA_NHUONG)
}

fn main() -> ExitCode {
    let args: Option<Vec<String>> = std::env::args_os().skip(1).map(|a| a.into_string().ok()).collect();
    let Some(args) = args else {
        return nhuong("tham số không phải UTF-8");
    };
    let Some(lenh) = doc_lenh(&args) else {
        return nhuong("dòng lệnh dạng lạ (argparse in lỗi / trợ giúp)");
    };
    let moi = Moi::doc();
    let kq = chay(&moi, lenh);
    http::don_dep();
    match kq {
        Ok(m) => ExitCode::from(m),
        Err(Loi::Thoat(c)) => {
            eprintln!("{c}");
            ExitCode::from(1)
        }
        Err(Loi::ThoatMa(m)) => ExitCode::from(m),
        Err(Loi::Nem { kieu, cau }) => {
            // dòng cuối traceback của Python: lớp ngoài builtins mang tên module
            let kieu = match kieu.as_str() {
                "CalledProcessError" | "TimeoutExpired" => format!("subprocess.{kieu}"),
                k if k.starts_with("Kho") => format!("kho.loi.{kieu}"),
                "JSONDecodeError" => "json.decoder.JSONDecodeError".into(),
                "RefreshError" => "google.auth.exceptions.RefreshError".into(),
                // crate google: đứt giữa lúc nhận thân của lượt gọi Drive (không thử lại, như requests)
                "ChunkedEncodingError" => "requests.exceptions.ChunkedEncodingError".into(),
                _ => kieu,
            };
            if cau.is_empty() {
                eprintln!("{kieu}");
            } else {
                eprintln!("{kieu}: {cau}");
            }
            ExitCode::from(1)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn d(s: &str) -> Vec<String> {
        s.split(' ').filter(|x| !x.is_empty()).map(String::from).collect()
    }

    #[test]
    fn dong_lenh_nhu_argparse_hay_nhuong() {
        assert_eq!(doc_lenh(&d("sao-luu")), Some(Lenh::SaoLuu { giu: None }));
        assert_eq!(doc_lenh(&d("sao-luu --giu=7")), Some(Lenh::SaoLuu { giu: Some(7) }));
        assert_eq!(doc_lenh(&d("sao-luu --giu 1_0")), Some(Lenh::SaoLuu { giu: Some(10) }));
        assert_eq!(doc_lenh(&d("sao-luu --giu x")), None);
        assert_eq!(doc_lenh(&d("sao-luu --gi 3")), None);
        assert_eq!(doc_lenh(&d("sao-luu -h")), None);
        assert_eq!(doc_lenh(&d("khoi-phuc")), None);
        assert!(matches!(
            doc_lenh(&d("khoi-phuc --thu --mau 3")),
            Some(Lenh::KhoiPhuc { thu: true, mau: 3, .. })
        ));
        assert!(matches!(doc_lenh(&d("khoi-phuc --kho-tep /tmp/k")), Some(Lenh::KhoiPhuc { .. })));
        assert_eq!(
            doc_lenh(&d("rust bat loi 1 --bat-chap-viec")),
            Some(Lenh::RustDoi {
                bat: true,
                phan: "loi".into(),
                gia_tri: Some("1".into()),
                bat_chap_viec: true
            })
        );
        assert_eq!(doc_lenh(&d("rust tat cua x")), None);
        assert_eq!(doc_lenh(&d("rust bat khong-co")), None);
        assert!(matches!(
            doc_lenh(&d("rust cai /opt/banin/moi/rust --ma /opt/banin/moi --sha256 ab")),
            Some(Lenh::RustCai { .. })
        ));
        assert_eq!(doc_lenh(&d("rust cai")), None);
        assert_eq!(doc_lenh(&d("kiem-tra x")), None);
        // KT-7 (28/11/2026): bản sao máy quản trị chỉ có ở bản Python — lệnh `ban-sao`, `khoi-phuc --nguon` nhường
        assert_eq!(doc_lenh(&d("ban-sao liet-ke")), None);
        assert_eq!(doc_lenh(&d("ban-sao tai")), None);
        assert_eq!(doc_lenh(&d("khoi-phuc --csdl moi --nguon /var/lib/banin-khoi-phuc")), None);
        assert_eq!(doc_lenh(&d("khoi-phuc --liet-ke --nguon=/tmp/x")), None);
        assert_eq!(doc_lenh(&d("")), None);
        assert_eq!(int_py(" +3 "), Some(3));
        assert_eq!(int_py("3__0"), None);
    }
}
