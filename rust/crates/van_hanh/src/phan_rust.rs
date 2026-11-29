//! `rust trang-thai|bat|tat|kiem|lui|cai|chuan-bi` (docs/quan-tri-may-chu.md mục 7): bản Rust ở /opt/banin/rust/<bản>/, liên kết
//! hien_tai / truoc, công tắc trong /etc/banin/rust.env, cửa banin-cua sau Caddy.

use std::fs;
use std::path::{Path, PathBuf};

use regex::{NoExpand, Regex};

use crate::drive::sha256_tep;
use crate::kiem_tra::hoat_dong;
use crate::lenh::{self, TuyChon};
use crate::loi::{Kq, Loi, VaoRa, cau_os};
use crate::moi::{self, Moi};
use crate::py;
use crate::sao_luu;

const HIEN_TAI: &str = "hien_tai";
const TRUOC: &str = "truoc";
/// = dua_len.BO_RUST
const NHI_PHAN: [(&str, u32); 4] = [
    ("banin", 0o755),
    ("banin-may-chu", 0o755),
    ("banin-phu-phan-loai", 0o755),
    ("libbanin_loi.so", 0o644),
];

/// phần → (tệp trong bản Rust, biến công tắc, giá trị bật mặc định, dịch vụ phải khởi động lại)
pub struct Phan {
    pub ten: &'static str,
    tep: &'static str,
    bien: Option<&'static str>,
    mac_dinh: Option<&'static str>,
    dich_vu: &'static [&'static str],
}

pub const PHAN_RUST: [Phan; 8] = [
    Phan {
        ten: "phu",
        tep: "banin-phu-phan-loai",
        bien: Some("TRUNG_TAM_PHU_RUST"),
        mac_dinh: None,
        dich_vu: &["banin-api"],
    },
    Phan {
        ten: "lenh",
        tep: "banin",
        bien: Some("BANIN_LENH_RUST"),
        mac_dinh: Some("buoc-0"),
        dich_vu: &["banin-tho"],
    },
    Phan {
        ten: "loi",
        tep: "libbanin_loi.so",
        bien: Some("BANIN_LOI_RUST"),
        mac_dinh: Some("so"),
        dich_vu: &["banin-api", "banin-tho"],
    },
    Phan {
        ten: "don",
        tep: "libbanin_loi.so",
        bien: Some("BANIN_DON_RUST"),
        mac_dinh: Some("so"),
        dich_vu: &["banin-api", "banin-tho"],
    },
    Phan {
        ten: "cua",
        tep: "banin-may-chu",
        bien: None,
        mac_dinh: None,
        dich_vu: &["banin-cua", "caddy"],
    },
    // lệnh banin-quan-tri: vỏ đọc công tắc mỗi lần chạy, không dịch vụ nào phải khởi động lại
    Phan {
        ten: "quan-tri",
        tep: "banin-may-chu",
        bien: Some("BANIN_QUAN_TRI_RUST"),
        mac_dinh: Some("1"),
        dich_vu: &[],
    },
    // vòng nhận việc của banin-tho (vỏ banin-lam-viec)
    Phan {
        ten: "viec",
        tep: "banin-may-chu",
        bien: Some("BANIN_VIEC_RUST"),
        mac_dinh: Some("1"),
        dich_vu: &["banin-tho"],
    },
    // lượt 23:00 Báo cáo ngày (vỏ banin-lich-nen của timer banin-bao-cao-ngay, mỗi lượt đọc lại)
    Phan {
        ten: "lich",
        tep: "banin-may-chu",
        bien: Some("BANIN_LICH_RUST"),
        mac_dinh: Some("1"),
        dich_vu: &[],
    },
];

const KHOA_RUST_ENV: [&str; 9] = [
    "TRUNG_TAM_PHU_RUST",
    "BANIN_LENH_RUST_TEP",
    "BANIN_LENH_RUST",
    "BANIN_LOI_RUST_TEP",
    "BANIN_LOI_RUST",
    "BANIN_DON_RUST",
    "BANIN_QUAN_TRI_RUST",
    "BANIN_VIEC_RUST",
    "BANIN_LICH_RUST",
];
const DAU_RUST_ENV: &str =
    "# Phần Rust của banin-api / banin-tho (docs/quan-tri-may-chu.md mục 7) — systemd đọc SAU trung_tam.env, dòng ở đây thắng.
# Đổi bằng: sudo banin-van-hanh rust bat|tat <phu|lenh|loi|don|quan-tri|viec|lich> (tự khởi động lại đúng dịch vụ). Công tắc trống = bản Python;
# TRUNG_TAM_PHU_RUST=0 = phủ danh sách phân loại bằng Python. Đường dẫn luôn trỏ /opt/banin/rust/hien_tai (rust lui đổi bản).
";
const CUA_TUYEN_MAC_DINH: &str =
    "# Công tắc từng tuyến của cửa Rust (rust/README.md mục Cửa máy chủ) — cửa đọc lại trong một giây, không khởi động lại.
# Mỗi dòng: [python | so | rust] <tuyến>, * = mọi tuyến, dòng đích danh thắng *. so = Python trả lời, Rust chạy kèm rồi ghi chỗ lệch.
so *
";
const DONG_CADDY_PY: &str = "\treverse_proxy 127.0.0.1:8600";
const KHOI_CADDY_CUA: &str =
    "\t# banin-cua: bật bằng `banin-van-hanh rust bat cua`, tắt bằng `banin-van-hanh rust tat cua` (docs/quan-tri-may-chu.md mục 7).
\t# Cửa (8602) chết hay không qua kiểm sức khỏe thì Caddy tự gửi thẳng sang Python (8600).
\treverse_proxy 127.0.0.1:8602 127.0.0.1:8600 {
\t\tlb_policy first
\t\tlb_try_duration 5s
\t\tfail_duration 30s
\t\thealth_uri /api/v1/suc-khoe
\t\thealth_interval 5s
\t\thealth_timeout 3s
\t}
\t# hết banin-cua";
const MAU_DONG_PY: &str = r"(?m)^[ \t]*reverse_proxy 127\.0\.0\.1:8600[ \t]*$";
const MAU_KHOI_CUA: &str = r"(?ms)^[ \t]*# banin-cua:.*?# hết banin-cua[ \t]*$";
/// nạp module banin_loi như scripts/loi_rust.nap, in phiên bản Python + số hàm
const MA_NAP_MODULE: &str = "import importlib.machinery as M, importlib.util as U, sys
assert sys.version_info >= (3, 12), 'cần Python 3.12+ (abi3-py312)'
t = sys.argv[1]
s = U.spec_from_file_location('banin_loi', t, loader=M.ExtensionFileLoader('banin_loi', t))
m = U.module_from_spec(s)
s.loader.exec_module(m)
print('Python %d.%d.%d' % sys.version_info[:3], len([k for k in dir(m) if not k.startswith('_')]), 'hàm')
";

fn mau(s: &str) -> Kq<Regex> {
    Regex::new(s).map_err(|e| Loi::nem("re.error", e.to_string()))
}

fn ten(p: &Path) -> String {
    p.file_name().map(|t| t.to_string_lossy().into_owned()).unwrap_or_default()
}

fn s(p: &Path) -> String {
    moi::hien(p)
}

pub struct Rust<'a> {
    pub moi: &'a Moi,
    goc: PathBuf,
}

impl<'a> Rust<'a> {
    pub fn new(moi: &'a Moi) -> Rust<'a> {
        Rust {
            moi,
            goc: moi.p(moi::RUST_GOC),
        }
    }

    fn tep_rust_env(&self) -> PathBuf {
        self.moi.p(moi::TEP_RUST_ENV)
    }

    /// `ban_rust(ten)`: thư mục thật mà liên kết hien_tai / truoc trỏ tới
    pub fn ban_rust(&self, lk: &str) -> Option<PathBuf> {
        let dich = self.moi.doc_lien_ket(&self.goc.join(lk))?;
        let d = self.goc.join(&dich);
        d.is_dir().then_some(d)
    }

    /// `ghi_tep(p, nội dung, mode)`: `.tên.tmp` → quyền (root:banin khi là root) → đổi tên
    fn ghi_tep(&self, p: &Path, noi_dung: &str, mode: u32) -> Kq<()> {
        let tam = p.with_file_name(format!(".{}.tmp", ten(p)));
        fs::write(&tam, noi_dung).os(&tam)?;
        moi::chmod(&tam, mode)?;
        if self.moi.la_root() {
            moi::chown_root_banin(&tam)?;
        }
        fs::rename(&tam, p).os(p)
    }

    fn env_rust(&self, cu: &[(String, String)]) -> Vec<(String, String)> {
        let ht = |tep: &str| moi::posix(&self.goc.join(HIEN_TAI).join(tep));
        let lay = |k: &str| moi::lay(cu, k).unwrap_or("").to_string();
        let phu = if moi::lay(cu, "TRUNG_TAM_PHU_RUST") == Some("0") {
            "0".into()
        } else {
            ht("banin-phu-phan-loai")
        };
        vec![
            ("TRUNG_TAM_PHU_RUST".into(), phu),
            ("BANIN_LENH_RUST_TEP".into(), ht("banin")),
            ("BANIN_LENH_RUST".into(), lay("BANIN_LENH_RUST")),
            ("BANIN_LOI_RUST_TEP".into(), ht("libbanin_loi.so")),
            ("BANIN_LOI_RUST".into(), lay("BANIN_LOI_RUST")),
            ("BANIN_DON_RUST".into(), lay("BANIN_DON_RUST")),
            ("BANIN_QUAN_TRI_RUST".into(), lay("BANIN_QUAN_TRI_RUST")),
            ("BANIN_VIEC_RUST".into(), lay("BANIN_VIEC_RUST")),
            ("BANIN_LICH_RUST".into(), lay("BANIN_LICH_RUST")),
        ]
    }

    fn cong_tac_cu(&self) -> Vec<(String, String)> {
        if self.tep_rust_env().is_file() {
            return moi::doc_env(&self.tep_rust_env());
        }
        moi::doc_env(&self.moi.p(moi::TEP_ENV_TT))
            .into_iter()
            .filter(|(k, _)| KHOA_RUST_ENV.contains(&k.as_str()))
            .collect()
    }

    fn ghi_env_rust(&self, gt: &[(String, String)]) -> Kq<()> {
        let them: Vec<(String, String)> = moi::doc_env(&self.tep_rust_env())
            .into_iter()
            .filter(|(k, _)| !KHOA_RUST_ENV.contains(&k.as_str()))
            .collect();
        let mut nd = DAU_RUST_ENV.to_string();
        for k in KHOA_RUST_ENV {
            let v = moi::lay(gt, k).ok_or_else(|| Loi::nem("KeyError", py::repr_str(k)))?;
            nd.push_str(&format!("{k}={v}\n"));
        }
        for (k, v) in them {
            nd.push_str(&format!("{k}={v}\n"));
        }
        self.ghi_tep(&self.tep_rust_env(), &nd, 0o640)
    }

    /// Bố cục trước 23/11/2026 (một file banin-phu-phan-loai) → thư mục bản phu-<sha256>
    fn nhap_mot_tep(&self, p: &Path) -> Kq<String> {
        let sha = sha256_tep(p).os(p)?;
        let d = self.goc.join(format!("phu-{}", &sha[..12]));
        if !d.is_dir() {
            fs::create_dir(&d).os(&d)?;
        }
        let dich = d.join("banin-phu-phan-loai");
        fs::rename(p, &dich).os(&dich)?;
        fs::write(d.join("NGUON"), format!("phu={sha}\nghi_chu=dua_len --rust, trước 23/11/2026\n")).os(&d)?;
        ghi_sha(&d)?;
        dat_quyen_ban(&d)?;
        Ok(ten(&d))
    }

    pub fn chuan_bi(&self) -> Kq<()> {
        fs::create_dir_all(&self.goc).os(&self.goc)?;
        let cu_tep = self.goc.join("banin-phu-phan-loai");
        if cu_tep.is_file() && !self.moi.la_lien_ket(&cu_tep) && self.ban_rust(HIEN_TAI).is_none() {
            let t = self.nhap_mot_tep(&cu_tep)?;
            let cu2 = self.goc.join("banin-phu-phan-loai.cu");
            if cu2.is_file() {
                let t2 = self.nhap_mot_tep(&cu2)?;
                self.moi.dat_lien_ket(&self.goc.join(TRUOC), &t2)?;
            }
            self.moi.dat_lien_ket(&self.goc.join(HIEN_TAI), &t)?;
            println!("rust: chuyển nhị phân phủ phân loại sang bố cục mới — bản {t}");
        }
        if self.moi.la_lien_ket(&cu_tep) || !self.moi.co_ten(&cu_tep) {
            self.moi.dat_lien_ket(&cu_tep, &format!("{HIEN_TAI}/banin-phu-phan-loai"))?;
        }
        self.ghi_env_rust(&self.env_rust(&self.cong_tac_cu()))
    }

    /// hien_tai → ten, truoc → bản vừa thôi dùng; bỏ các bản khác
    fn doi_ban(&self, ten_ban: &str) -> Kq<()> {
        let cu = self.moi.doc_lien_ket(&self.goc.join(HIEN_TAI));
        if let Some(c) = cu.as_deref().filter(|c| *c != ten_ban && self.goc.join(c).is_dir()) {
            self.moi.dat_lien_ket(&self.goc.join(TRUOC), c)?;
        }
        self.moi.dat_lien_ket(&self.goc.join(HIEN_TAI), ten_ban)?;
        let truoc = self.moi.doc_lien_ket(&self.goc.join(TRUOC));
        for e in fs::read_dir(&self.goc).os(&self.goc)?.flatten() {
            let d = e.path();
            let n = ten(&d);
            if d.is_dir() && !self.moi.la_lien_ket(&d) && !n.starts_with('.') && n != ten_ban && Some(&n) != truoc.as_ref() {
                fs::remove_dir_all(&d).os(&d)?;
            }
        }
        Ok(())
    }

    /// `_chay_banin`: như dịch vụ — bằng người dùng banin khi là root (biến qua `env`, runuser không giữ hết)
    fn chay_banin(&self, lenh_goc: Vec<String>, env_them: &[(String, String)], cwd: Option<&Path>, han: f64) -> Kq<lenh::Xong> {
        if self.moi.la_root() {
            let mut l = lenh::ds(&["runuser", "-u", "banin", "--", "env"]);
            l.extend(env_them.iter().map(|(k, v)| format!("{k}={v}")));
            l.extend(lenh_goc);
            lenh::bat(
                &l,
                TuyChon {
                    han: Some(han),
                    cwd,
                    ..Default::default()
                },
            )
        } else {
            lenh::bat(
                &lenh_goc,
                TuyChon {
                    han: Some(han),
                    cwd,
                    env_them: env_them.to_vec(),
                    ..Default::default()
                },
            )
        }
    }

    /// `_ket_qua`: (đạt, chi tiết) — mã thoát 0 là đạt
    fn ket_qua(&self, l: Vec<String>, env_them: &[(String, String)], cwd: Option<&Path>, han: f64) -> (bool, String) {
        let r = match self.chay_banin(l, env_them, cwd, han) {
            Ok(r) => r,
            Err(e) => {
                return (
                    false,
                    py::dau(&format!("không chạy được: {} {}", e.kieu(), e.cau()), 300).to_string(),
                );
            }
        };
        let ra = String::from_utf8_lossy(&r.ra).into_owned();
        let loi = String::from_utf8_lossy(&r.loi).into_owned();
        let ra_dong = py::splitlines(py::strip(&ra)).last().map(|x| x.to_string()).unwrap_or_default();
        if r.ma != 0 {
            let l = py::strip(&loi);
            let chi = if l.is_empty() { ra_dong.as_str() } else { l };
            return (false, format!("thoát mã {}: {}", r.ma, py::cuoi(chi, 300)));
        }
        (true, py::dau(&ra_dong, 200).to_string())
    }

    /// `thu_cua`: bật thử banin-may-chu ở một cổng trống trước API đang chạy
    fn thu_cua(&self, f: &Path, ma: &Path) -> Kq<(bool, String)> {
        let api = self.moi.cong_api;
        if lay(&format!("http://127.0.0.1:{api}/api/v1/suc-khoe"), 2.0).0.is_none() {
            return Ok((true, format!("bỏ qua — API {api} không chạy")));
        }
        let cong = std::net::TcpListener::bind("127.0.0.1:0")
            .and_then(|s| s.local_addr())
            .map(|a| a.port())
            .map_err(|e| Loi::os(&e, None))?;
        let tm = moi::ThuMucTam::tao(&std::env::temp_dir(), "banin_cua_")?;
        moi::chmod(&tm.0, 0o755)?;
        let tuyen = tm.0.join("cua_tuyen.txt");
        fs::write(&tuyen, "python *\nrust GET /api/v1/web/ban\n").os(&tuyen)?;
        moi::chmod(&tuyen, 0o644)?;
        let mut env = moi::doc_env(&self.moi.p(moi::TEP_ENV_TT));
        for (k, v) in [
            ("BANIN_CUA_TUYEN", s(&tuyen)),
            ("TZ", "Asia/Ho_Chi_Minh".into()),
            ("HOME", "/var/lib/banin".into()),
        ] {
            match env.iter_mut().find(|(x, _)| x == k) {
                Some((_, cu)) => *cu = v,
                None => env.push((k.to_string(), v)),
            }
        }
        let mut l = vec![
            s(f),
            "--dia-chi".into(),
            "127.0.0.1".into(),
            "--cong".into(),
            cong.to_string(),
            "--python".into(),
            format!("http://127.0.0.1:{api}"),
        ];
        if self.moi.la_root() {
            // biến (trung_tam.env có khóa) qua môi trường, không qua dòng lệnh: /proc/<pid>/cmdline ai cũng đọc
            let mut x = lenh::ds(&["runuser", "-u", "banin", "--"]);
            x.extend(l);
            l = x;
        }
        let nhat_ky = tm.0.join("nhat_ky.txt");
        let nk = fs::File::create(&nhat_ky).os(&nhat_ky)?;
        let nk2 = nk.try_clone().os(&nhat_ky)?;
        let mut c = std::process::Command::new(&l[0]);
        c.args(&l[1..])
            .current_dir(ma)
            .stdout(nk)
            .stderr(nk2)
            .stdin(std::process::Stdio::null());
        for (k, v) in &env {
            c.env(k, v);
        }
        #[cfg(unix)]
        {
            use std::os::unix::process::CommandExt;
            c.process_group(0);
        }
        let mut con = c.spawn().map_err(|e| {
            if !ma.is_dir() {
                Loi::os(&e, Some(&s(ma)))
            } else {
                Loi::os(&e, Some(&l[0]))
            }
        })?;
        let kq = if !cho_suc_khoe(cong, 15.0) {
            (false, format!("không trả lời /api/v1/suc-khoe ở cổng {cong} sau 15 giây"))
        } else {
            let (ma_web, header) = lay(&format!("http://127.0.0.1:{cong}/api/v1/web/ban"), 2.0);
            let ai = header
                .iter()
                .rev()
                .find(|(k, _)| k.eq_ignore_ascii_case("x-banin-cua"))
                .map(|(_, v)| v.clone())
                .filter(|v| !v.is_empty())
                .unwrap_or_else(|| "python".into());
            let ma_web = ma_web.map_or("None".to_string(), |m| m.to_string());
            (true, format!("suc-khoe 200 qua cửa; /api/v1/web/ban {ma_web} ({ai} trả lời)"))
        };
        // dừng cả nhóm tiến trình (runuser + banin-may-chu); không dừng được thì giết
        let ma_thoat: Option<i32> = if dung_nhom(con.id()) {
            match lenh::cho_han(&mut con, 10.0) {
                Some(st) => Some(lenh::ma_py(st)),
                None => {
                    let _ = con.kill();
                    let _ = con.wait();
                    None
                }
            }
        } else {
            match con.try_wait() {
                Ok(Some(st)) => Some(lenh::ma_py(st)),
                _ => {
                    let _ = con.kill();
                    let _ = con.wait();
                    None
                }
            }
        };
        if !matches!(ma_thoat, Some(0) | Some(-15)) {
            let nk = String::from_utf8_lossy(&fs::read(&nhat_ky).unwrap_or_default()).into_owned();
            let ma_in = ma_thoat.map_or("None".to_string(), |m| m.to_string());
            println!("  banin-may-chu thoát mã {ma_in}: {}", py::cuoi(py::strip(&nk), 300));
        }
        Ok(kq)
    }

    /// `kiem_rust`: chạy thử các nhị phân của thư mục bản d → [câu lỗi]
    pub fn kiem(&self, d: &Path, ma: &Path, chi: Option<&[&str]>) -> Kq<Vec<String>> {
        let mut loi = Vec::new();
        let mut ket = |ten_muc: &str, (dat, chi_tiet): (bool, String)| {
            let them = if chi_tiet.is_empty() {
                String::new()
            } else {
                format!(" — {chi_tiet}")
            };
            println!("  {} {}{them}", py::trai(ten_muc, 30), if dat { "đạt" } else { "HỎNG" });
            if !dat {
                loi.push(format!("{ten_muc}: {chi_tiet}"));
            }
        };
        let co = |tep: &str| chi.is_none_or(|c| c.contains(&tep)) && d.join(tep).is_file();
        let nguon = moi::doc_env(&d.join("NGUON"));
        let mo_ta = nguon
            .iter()
            .map(|(k, v)| format!("{k} {}", py::dau(v, 12)))
            .collect::<Vec<_>>()
            .join(", ");
        println!("Bản Rust {}: {}", ten(d), if mo_ta.is_empty() { "không có NGUON" } else { &mo_ta });
        if d.join("SHA256SUMS").is_file() {
            let sai = kiem_sha(d);
            ket(
                "sha256",
                (sai.is_empty(), sai.iter().take(3).cloned().collect::<Vec<_>>().join("; ")),
            );
        }
        if co("banin") {
            for ts in [vec!["--help"], vec!["buoc-0", "--help"]] {
                let mut l = vec![s(&d.join("banin"))];
                l.extend(ts.iter().map(|x| x.to_string()));
                let kq = self.ket_qua(l, &[("BANIN_GOC".into(), s(ma))], Some(ma), 120.0);
                ket(&format!("banin {}", ts.join(" ")), kq);
            }
        }
        let py_may = s(&self.moi.p(moi::PY_MAY));
        if co("banin-phu-phan-loai") {
            let thu = s(&ma.join("trung_tam").join("trien_khai").join("thu_rust.py"));
            let l = vec![py_may.clone(), "-X".into(), "utf8".into(), thu, s(&d.join("banin-phu-phan-loai"))];
            ket("banin-phu-phan-loai (thu_rust)", self.ket_qua(l, &[], Some(ma), 120.0));
        }
        if co("libbanin_loi.so") {
            let so = s(&d.join("libbanin_loi.so"));
            let l = vec![py_may.clone(), "-I".into(), "-c".into(), MA_NAP_MODULE.into(), so.clone()];
            ket("libbanin_loi.so: nạp", self.ket_qua(l, &[], None, 120.0));
            if d.join("ca").join("ca.py").is_file() {
                let l = vec![
                    py_may.clone(),
                    "-X".into(),
                    "utf8".into(),
                    s(&d.join("ca").join("ca.py")),
                    "so".into(),
                    so,
                ];
                ket("libbanin_loi.so: ca.py so", self.ket_qua(l, &[], None, 900.0));
            }
        }
        if co("banin-may-chu") {
            let kq = self.thu_cua(&d.join("banin-may-chu"), ma)?;
            ket("banin-may-chu (cổng thử)", kq);
        }
        Ok(loi)
    }

    /// `cai_rust`: kiểm sha256 → dựng bản ở .moi → chạy thử → hien_tai trỏ bản mới, truoc trỏ bản cũ
    pub fn cai(&self, nguon: &Path, sha256: Option<&str>, ma: &Path) -> Kq<String> {
        let sha256 = sha256.filter(|x| !x.is_empty());
        let ten_ban = if nguon.join("SHA256SUMS").is_file() {
            let sai = kiem_sha(nguon);
            if !sai.is_empty() {
                let ds: Vec<String> = sai.into_iter().take(5).collect();
                return Err(Loi::Thoat(format!("rust cai: bộ Rust gửi kèm hỏng — {}", ds.join("; "))));
            }
            let commit = moi::lay(&moi::doc_env(&nguon.join("NGUON")), "commit").unwrap_or("").to_string();
            let hop = (12..=40).contains(&commit.len()) && commit.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c));
            if !hop {
                return Err(Loi::Thoat("rust cai: NGUON thiếu commit nguồn".into()));
            }
            let thieu: Vec<&str> = NHI_PHAN.iter().map(|(t, _)| *t).filter(|t| !nguon.join(t).is_file()).collect();
            if !thieu.is_empty() {
                return Err(Loi::Thoat(format!("rust cai: bộ thiếu {}", thieu.join(", "))));
            }
            commit[..12].to_string()
        } else if let Some(sha) = sha256 {
            let f = nguon.join("banin-phu-phan-loai");
            if !f.is_file() || sha256_tep(&f).os(&f)? != sha {
                return Err(Loi::Thoat("rust cai: banin-phu-phan-loai không đúng sha256 đã gửi".into()));
            }
            format!("phu-{}", py::dau(sha, 12))
        } else {
            return Err(Loi::Thoat(
                "rust cai: thư mục gửi kèm không có SHA256SUMS mà cũng không đưa --sha256".into(),
            ));
        };
        self.chuan_bi()?;
        let ht = self.ban_rust(HIEN_TAI);
        if ht.as_deref().is_some_and(|h| ten(h) == ten_ban) {
            println!("rust cai: bản {ten_ban} đang dùng sẵn — giữ nguyên");
            return Ok(ten_ban);
        }
        let tam = self.goc.join(".moi");
        let _ = fs::remove_dir_all(&tam);
        if let (Some(_), Some(h)) = (sha256, &ht) {
            chep_cay(h, &tam)?;
        }
        fs::create_dir_all(&tam).os(&tam)?;
        for p in cac_tep(nguon) {
            let rel = p.strip_prefix(nguon).unwrap_or(&p);
            let dich = tam.join(rel);
            if let Some(c) = dich.parent() {
                fs::create_dir_all(c).os(c)?;
            }
            fs::copy(&p, &dich).os(&dich)?;
        }
        if let Some(sha) = sha256 {
            let tep = tam.join("NGUON");
            let cu = if tep.is_file() {
                fs::read_to_string(&tep).os(&tep)?
            } else {
                String::new()
            };
            fs::write(&tep, format!("{cu}phu={sha}\n")).os(&tep)?;
        }
        ghi_sha(&tam)?;
        dat_quyen_ban(&tam)?;
        let ht_ten = ht.as_deref().map(ten);
        println!(
            "rust cai: chạy thử bản {ten_ban} (bản đang dùng: {})",
            ht_ten.as_deref().unwrap_or("chưa có")
        );
        let loi = self.kiem(&tam, ma, None)?;
        if !loi.is_empty() {
            let _ = fs::remove_dir_all(&tam);
            return Err(Loi::Thoat(format!(
                "rust cai: chạy thử hỏng, giữ bản đang dùng — {}",
                loi.join("; ")
            )));
        }
        let dich = self.goc.join(&ten_ban);
        if dich.exists() {
            fs::remove_dir_all(&dich).os(&dich)?;
        }
        fs::rename(&tam, &dich).os(&dich)?;
        self.doi_ban(&ten_ban)?;
        let sau = ht_ten
            .map(|h| format!(", bản trước {h} (sudo banin-van-hanh rust lui)"))
            .unwrap_or_default();
        println!("rust cai: đang dùng bản {ten_ban}{sau}");
        Ok(ten_ban)
    }

    fn con_viec(&self) -> Kq<bool> {
        match sao_luu::psql("select 1 from viec where trang_thai = 'dang_lam' limit 1", sao_luu::CSDL) {
            Ok(v) => Ok(!v.is_empty()),
            Err(e) if is_os_hay_lenh(&e) => Ok(false),
            Err(e) => Err(e),
        }
    }

    fn kiem_viec(&self, dich_vu: &[&str], bat_chap_viec: bool) -> Kq<()> {
        if dich_vu.contains(&"banin-tho") && !bat_chap_viec && self.con_viec()? {
            return Err(Loi::Thoat(
                "Dừng: còn việc đang làm, khởi động lại banin-tho sẽ cắt ngang (sudo banin-van-hanh dang-chay) — chờ xong, hoặc \
                 thêm --bat-chap-viec. Chưa đổi gì."
                    .into(),
            ));
        }
        Ok(())
    }

    fn khoi_dong_lai(&self, dich_vu: &[&str]) -> Kq<()> {
        if !dich_vu.is_empty() {
            let mut l = lenh::ds(&["systemctl", "restart"]);
            l.extend(dich_vu.iter().map(|x| x.to_string()));
            lenh::chay(&l)?;
            println!("Đã khởi động lại {}", dich_vu.join(", "));
        }
        Ok(())
    }

    fn gia_tri_bat(&self, p: &Phan, gia_tri: Option<&str>) -> Kq<String> {
        let gia_tri = gia_tri.filter(|g| !g.is_empty());
        if p.ten == "phu" {
            if gia_tri.is_some() {
                return Err(Loi::Thoat("rust bat phu không nhận giá trị".into()));
            }
            return Ok(moi::posix(&self.goc.join(HIEN_TAI).join(p.tep)));
        }
        let gt = gia_tri.or(p.mac_dinh).unwrap_or("").replace(' ', "");
        if p.ten == "lenh" {
            let hop = !gt.is_empty()
                && gt
                    .split(',')
                    .all(|x| !x.is_empty() && x.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'-'));
            if !hop {
                return Err(Loi::Thoat(format!(
                    "rust bat lenh: giá trị sai dạng \"{gt}\" — các lệnh cách nhau dấu phẩy, ví dụ buoc-0,tinh-trang"
                )));
            }
        }
        if (p.ten == "loi" || p.ten == "don") && gt != "1" && gt != "so" {
            return Err(Loi::Thoat(format!(
                "rust bat {}: giá trị là 1 (bản Rust) hay so (Python trả lời, Rust chạy kèm ghi chỗ lệch), không phải \"{gt}\"",
                p.ten
            )));
        }
        if (p.ten == "quan-tri" || p.ten == "viec" || p.ten == "lich") && gt != "1" {
            return Err(Loi::Thoat(format!(
                "rust bat {}: giá trị chỉ có 1 (bản Rust, dạng nó không làm thì bản Python), không phải \"{gt}\"",
                p.ten
            )));
        }
        Ok(gt)
    }

    fn ghi_caddy(&self, txt: &str) -> Kq<()> {
        let caddy = self.moi.p(moi::CADDYFILE);
        let tam = caddy.with_file_name(format!("{}.banin-moi", ten(&caddy)));
        fs::write(&tam, txt).os(&tam)?;
        chep_mode(&caddy, &tam)?;
        let r = lenh::bat(
            &lenh::ds(&["caddy", "validate", "--config", &s(&tam), "--adapter", "caddyfile"]),
            TuyChon::default(),
        )?;
        if r.ma != 0 {
            fs::remove_file(&tam).os(&tam)?;
            let loi = String::from_utf8_lossy(&r.loi).into_owned();
            let ra = String::from_utf8_lossy(&r.ra).into_owned();
            let chu = if loi.is_empty() { ra } else { loi };
            return Err(Loi::Thoat(format!(
                "Caddyfile mới không hợp lệ, giữ bản cũ: {}",
                py::cuoi(py::strip(&chu), 400)
            )));
        }
        let sao = caddy.with_file_name(format!("{}.truoc-rust", ten(&caddy)));
        fs::copy(&caddy, &sao).os(&sao)?;
        fs::rename(&tam, &caddy).os(&caddy)?;
        if lenh::ma(&lenh::ds(&["systemctl", "reload", "caddy"]))? != 0 {
            fs::copy(&sao, &caddy).os(&caddy)?;
            lenh::ma(&lenh::ds(&["systemctl", "reload", "caddy"]))?;
            return Err(Loi::Thoat(
                "Nạp lại Caddy hỏng — đã trả Caddyfile cũ (journalctl -u caddy -n 30)".into(),
            ));
        }
        Ok(())
    }

    fn tat_cua_dv() -> Kq<()> {
        lenh::ma(&lenh::ds(&["systemctl", "disable", "-q", "--now", "banin-cua"]))?;
        Ok(())
    }

    fn bat_cua(&self) -> Kq<()> {
        let ht = self.ban_rust(HIEN_TAI);
        if !ht.is_some_and(|h| h.join("banin-may-chu").is_file()) {
            return Err(Loi::Thoat(
                "rust bat cua: bản Rust hiện tại không có banin-may-chu — đưa lên bằng dua_len.py --rust-ci".into(),
            ));
        }
        let tuyen = self.moi.p(moi::TEP_CUA_TUYEN);
        if !tuyen.exists() {
            self.ghi_tep(&tuyen, CUA_TUYEN_MAC_DINH, 0o640)?;
        }
        lenh::chay(&lenh::ds(&["systemctl", "enable", "-q", "banin-cua"]))?;
        lenh::chay(&lenh::ds(&["systemctl", "restart", "banin-cua"]))?;
        let cua = self.moi.cong_cua;
        if !cho_suc_khoe(cua, 20.0) {
            Self::tat_cua_dv()?;
            return Err(Loi::Thoat(format!(
                "Cửa không trả lời /api/v1/suc-khoe ở cổng {cua} sau 20 giây — đã tắt lại, Caddy chưa đổi (journalctl -u banin-cua -n 50)"
            )));
        }
        let doi = (|| -> Kq<()> {
            let caddy = self.moi.p(moi::CADDYFILE);
            let txt = doc_chu(&caddy)?;
            let moi_txt = caddy_bat_cua(&txt, self.moi.cong_api)?;
            if moi_txt != txt {
                self.ghi_caddy(&moi_txt)?;
            }
            Ok(())
        })();
        if let Err(e) = doi {
            // Caddy chưa trỏ vào cửa: tắt lại, không để banin-cua bật mà không ai dùng
            Self::tat_cua_dv()?;
            return Err(e);
        }
        println!(
            "Cửa Rust đang chạy ({cua}), Caddy gửi vào cửa (cửa chết thì tự về Python {}); công tắc tuyến: {}",
            self.moi.cong_api,
            s(&tuyen)
        );
        Ok(())
    }

    fn tat_cua(&self) -> Kq<()> {
        let caddy = self.moi.p(moi::CADDYFILE);
        // chỉ lỗi đọc file (OSError) coi như trống; Caddyfile không phải UTF-8 thì dừng như Python (UnicodeDecodeError) — không
        // dừng banin-cua khi chưa trả được Caddy về Python
        let txt = match fs::read(&caddy) {
            Ok(b) => String::from_utf8(b).map_err(|_| Loi::nem("UnicodeDecodeError", "'utf-8' codec can't decode bytes"))?,
            Err(_) => String::new(),
        };
        let moi_txt = caddy_tat_cua(&txt)?;
        if moi_txt != txt {
            self.ghi_caddy(&moi_txt)?;
        }
        Self::tat_cua_dv()?;
        println!("Caddy gửi thẳng sang Python ({}); banin-cua đã dừng", self.moi.cong_api);
        Ok(())
    }

    /// `rust bat / tat <phần>`
    pub fn doi_phan(&self, ten_phan: &str, bat: bool, gia_tri: Option<&str>, bat_chap_viec: bool, ma: &Path) -> Kq<()> {
        let Some(p) = PHAN_RUST.iter().find(|p| p.ten == ten_phan) else {
            return Err(Loi::nem("KeyError", py::repr_str(ten_phan)));
        };
        if p.ten == "cua" {
            if gia_tri.is_some_and(|g| !g.is_empty()) {
                return Err(Loi::Thoat(format!(
                    "rust bat cua không nhận giá trị — công tắc từng tuyến ở {}",
                    s(&self.moi.p(moi::TEP_CUA_TUYEN))
                )));
            }
            return if bat { self.bat_cua() } else { self.tat_cua() };
        }
        let gt = if bat {
            let gt = self.gia_tri_bat(p, gia_tri)?;
            let ht = self.ban_rust(HIEN_TAI).filter(|h| h.join(p.tep).is_file());
            let Some(ht) = ht else {
                return Err(Loi::Thoat(format!(
                    "rust bat {}: bản Rust hiện tại không có {} — đưa lên bằng dua_len.py --rust-ci",
                    p.ten, p.tep
                )));
            };
            let loi = self.kiem(&ht, ma, Some(&[p.tep]))?;
            if !loi.is_empty() {
                return Err(Loi::Thoat(format!(
                    "rust bat {}: chạy thử hỏng, chưa bật — {}",
                    p.ten,
                    loi.join("; ")
                )));
            }
            gt
        } else if p.ten == "phu" {
            "0".into()
        } else {
            String::new()
        };
        self.kiem_viec(p.dich_vu, bat_chap_viec)?;
        let mut env = self.env_rust(&self.cong_tac_cu());
        let bien = p.bien.unwrap_or("");
        if let Some((_, v)) = env.iter_mut().find(|(k, _)| k == bien) {
            *v = gt.clone();
        }
        self.ghi_env_rust(&env)?;
        println!("{bien}={gt}  ({})", s(&self.tep_rust_env()));
        self.khoi_dong_lai(p.dich_vu)
    }

    /// `rust lui`: hien_tai ↔ truoc
    pub fn lui(&self, bat_chap_viec: bool) -> Kq<()> {
        let ht = self.moi.doc_lien_ket(&self.goc.join(HIEN_TAI));
        let truoc = self.moi.doc_lien_ket(&self.goc.join(TRUOC));
        let Some(truoc) = truoc.filter(|t| !t.is_empty() && self.goc.join(t).is_dir()) else {
            return Err(Loi::Thoat("rust lui: không có bản trước".into()));
        };
        let env = self.cong_tac_cu();
        let mut dich_vu: Vec<&str> = if moi::lay(&env, "BANIN_LOI_RUST").is_some_and(|v| !v.is_empty())
            || moi::lay(&env, "BANIN_DON_RUST").is_some_and(|v| !v.is_empty())
        {
            vec!["banin-api", "banin-tho"]
        } else {
            Vec::new()
        };
        // vòng nhận việc bản Rust chạy suốt trong banin-tho
        if moi::lay(&env, "BANIN_VIEC_RUST").is_some_and(|v| !v.is_empty()) && !dich_vu.contains(&"banin-tho") {
            dich_vu.push("banin-tho");
        }
        if hoat_dong("banin-cua")? {
            dich_vu.push("banin-cua");
        }
        self.kiem_viec(&dich_vu, bat_chap_viec)?;
        self.moi.dat_lien_ket(&self.goc.join(HIEN_TAI), &truoc)?;
        if let Some(h) = ht.as_deref().filter(|h| !h.is_empty()) {
            self.moi.dat_lien_ket(&self.goc.join(TRUOC), h)?;
        }
        self.chuan_bi()?;
        let sau = ht.filter(|h| !h.is_empty()).map(|h| format!(", bản trước {h}")).unwrap_or_default();
        println!("rust lui: đang dùng bản {truoc}{sau}");
        self.khoi_dong_lai(&dich_vu)
    }

    pub fn trang_thai(&self) -> Kq<()> {
        let ht = self.ban_rust(HIEN_TAI);
        let truoc = self.ban_rust(TRUOC);
        for (nhan, d) in [("Bản đang dùng", &ht), ("Bản trước", &truoc)] {
            let nguon = d.as_ref().map(|d| moi::doc_env(&d.join("NGUON"))).unwrap_or_default();
            let commit = moi::lay(&nguon, "commit").filter(|c| !c.is_empty());
            let ten_ban = d.as_deref().map_or("chưa có".to_string(), ten);
            let sau = commit.map(|c| format!("  (commit {})", py::dau(c, 12))).unwrap_or_default();
            println!("{} {ten_ban}{sau}", py::trai(nhan, 14));
        }
        let rust_env = self.tep_rust_env();
        if !rust_env.is_file() {
            println!(
                "Chưa có {} — cap_nhat.sh tạo ở lần đưa bản sau (sudo banin-van-hanh rust chuan-bi để tạo ngay)",
                s(&rust_env)
            );
        }
        let env = moi::doc_env(&rust_env);
        for p in &PHAN_RUST {
            let (bat, cong_tac) = match p.bien {
                None => {
                    let bat = cua_dang_bat(self.moi, None);
                    let dich = if bat {
                        format!("cửa {}", self.moi.cong_cua)
                    } else {
                        format!("Python {}", self.moi.cong_api)
                    };
                    let chay = if hoat_dong("banin-cua")? { "đang chạy" } else { "không chạy" };
                    (bat, format!("Caddy → {dich}, banin-cua {chay}"))
                }
                Some(bien) => {
                    let gt = moi::lay(&env, bien).unwrap_or("");
                    let bat = if p.ten == "phu" { gt != "0" } else { !gt.is_empty() };
                    (bat, format!("{bien}={gt}"))
                }
            };
            let co = ht.as_ref().is_some_and(|h| h.join(p.tep).is_file());
            let nhan = if bat {
                if co { "BẬT" } else { "bật, thiếu tệp → Python" }
            } else {
                "tắt"
            };
            let tep = format!("{}{}", p.tep, if co { " có" } else { " CHƯA CÓ" });
            println!(
                "  {} {} {} ({})  {cong_tac}",
                py::trai(p.ten, 5),
                py::trai(nhan, 24),
                py::trai(&tep, 28),
                p.dich_vu.join(", ")
            );
        }
        Ok(())
    }
}

pub(crate) fn is_os_hay_lenh(e: &Loi) -> bool {
    matches!(
        e.kieu(),
        "CalledProcessError"
            | "OSError"
            | "FileNotFoundError"
            | "PermissionError"
            | "FileExistsError"
            | "NotADirectoryError"
            | "IsADirectoryError"
    )
}

fn doc_chu(p: &Path) -> Kq<String> {
    let b = fs::read(p).os(p)?;
    String::from_utf8(b).map_err(|_| Loi::nem("UnicodeDecodeError", "'utf-8' codec can't decode bytes"))
}

/// `cua_dang_bat(txt)`: Caddyfile có khối banin-cua
pub fn cua_dang_bat(moi: &Moi, txt: Option<&str>) -> bool {
    let txt = match txt {
        Some(t) => t.to_string(),
        None => match fs::read(moi.p(moi::CADDYFILE)) {
            Ok(b) => String::from_utf8_lossy(&b).into_owned(),
            Err(_) => return false,
        },
    };
    Regex::new(MAU_KHOI_CUA).is_ok_and(|m| m.is_match(&txt))
}

pub fn caddy_bat_cua(txt: &str, cong_api: u16) -> Kq<String> {
    if mau(MAU_KHOI_CUA)?.is_match(txt) {
        return Ok(txt.to_string());
    }
    let m = mau(MAU_DONG_PY)?;
    if m.find_iter(txt).count() != 1 {
        return Err(Loi::Thoat(format!(
            "Caddyfile không có đúng một dòng \"reverse_proxy 127.0.0.1:{cong_api}\" (đã sửa tay?) — không đổi Caddy"
        )));
    }
    Ok(m.replace_all(txt, NoExpand(KHOI_CADDY_CUA)).into_owned())
}

pub fn caddy_tat_cua(txt: &str) -> Kq<String> {
    Ok(mau(MAU_KHOI_CUA)?.replace_all(txt, NoExpand(DONG_CADDY_PY)).into_owned())
}

/// `_lay(url, gioi_han)`: (mã HTTP | None, header)
fn lay(url: &str, gioi_han: f64) -> (Option<u16>, Vec<(String, String)>) {
    match crate::http::gui(&crate::http::YeuCau::new("GET", url, (gioi_han, gioi_han)), None) {
        Ok(r) => (Some(r.ma), r.header),
        Err(e) => match e.phan_hoi {
            Some(r) => (Some(r.ma), r.header),
            None => (None, Vec::new()),
        },
    }
}

/// `cho_suc_khoe(cong, giay)`: mỗi 0,5 giây hỏi /api/v1/suc-khoe tới khi 200
fn cho_suc_khoe(cong: u16, giay: f64) -> bool {
    let n = ((giay / 0.5) as usize).max(1);
    for _ in 0..n {
        if lay(&format!("http://127.0.0.1:{cong}/api/v1/suc-khoe"), 2.0).0 == Some(200) {
            return true;
        }
        std::thread::sleep(std::time::Duration::from_millis(500));
    }
    false
}

/// `os.killpg(pid, SIGTERM)` qua lệnh `kill` (không unsafe); hỏng → false
#[cfg(unix)]
fn dung_nhom(pid: u32) -> bool {
    lenh::ma(&lenh::ds(&["kill", "-s", "TERM", "--", &format!("-{pid}")])).is_ok_and(|m| m == 0)
}

#[cfg(not(unix))]
fn dung_nhom(_: u32) -> bool {
    false
}

/// Mọi file trong cây (xếp như `sorted(d.rglob('*'))`)
fn cac_tep(d: &Path) -> Vec<PathBuf> {
    let mut ra = Vec::new();
    let mut cho = vec![d.to_path_buf()];
    while let Some(x) = cho.pop() {
        for e in fs::read_dir(&x).map(|r| r.flatten().collect::<Vec<_>>()).unwrap_or_default() {
            let p = e.path();
            if p.is_dir() {
                cho.push(p.clone());
            }
            if p.is_file() {
                ra.push(p);
            }
        }
    }
    ra.sort();
    ra
}

/// `ghi_sha(d)`: SHA256SUMS (dạng sha256sum) của mọi file trong thư mục bản
pub fn ghi_sha(d: &Path) -> Kq<()> {
    let mut nd = String::new();
    for p in cac_tep(d) {
        if ten(&p) == "SHA256SUMS" {
            continue;
        }
        let rel = moi::posix(p.strip_prefix(d).unwrap_or(&p));
        nd.push_str(&format!("{}  {rel}\n", sha256_tep(&p).os(&p)?));
    }
    let tep = d.join("SHA256SUMS");
    fs::write(&tep, nd).os(&tep)
}

/// `kiem_sha(d)`: các câu lỗi khi so file với SHA256SUMS (trống = khớp)
pub fn kiem_sha(d: &Path) -> Vec<String> {
    let Ok(b) = fs::read(d.join("SHA256SUMS")) else {
        return vec!["thiếu SHA256SUMS".into()];
    };
    let s = String::from_utf8_lossy(&b).into_owned();
    let dong = py::splitlines(&s);
    if !dong.iter().any(|x| !py::strip(x).is_empty()) {
        return vec!["SHA256SUMS trống".into()];
    }
    let Ok(m) = Regex::new(r"^([0-9a-f]{64}) [ *](.+)$") else {
        return vec!["dòng SHA256SUMS lạ".into()];
    };
    let mut loi = Vec::new();
    for x in dong {
        if py::strip(x).is_empty() {
            continue;
        }
        let bat = m.captures(py::strip(x));
        let (sha, ten_tep) = match bat.as_ref().and_then(|c| Some((c.get(1)?.as_str(), c.get(2)?.as_str()))) {
            Some((a, b)) if !b.starts_with('/') && !b.split('/').any(|p| p == "..") && !b.contains('\n') => (a, b),
            _ => {
                loi.push(format!("dòng SHA256SUMS lạ: {}", py::dau(x, 80)));
                continue;
            }
        };
        let p = d.join(ten_tep);
        if !p.is_file() {
            loi.push(format!("thiếu {ten_tep}"));
        } else if sha256_tep(&p).ok().as_deref() != Some(sha) {
            loi.push(format!("{ten_tep} lệch sha256"));
        }
    }
    loi
}

fn dat_quyen_ban(d: &Path) -> Kq<()> {
    moi::chmod(d, 0o755)?;
    let mut cho = vec![d.to_path_buf()];
    while let Some(x) = cho.pop() {
        for e in fs::read_dir(&x).os(&x)?.flatten() {
            let p = e.path();
            if p.is_dir() {
                moi::chmod(&p, 0o755)?;
                cho.push(p);
            } else {
                let mode = if p.parent() == Some(d) {
                    NHI_PHAN.iter().find(|(t, _)| *t == ten(&p)).map_or(0o644, |(_, m)| *m)
                } else {
                    0o644
                };
                moi::chmod(&p, mode)?;
            }
        }
    }
    Ok(())
}

/// `shutil.copytree(a, b)` (theo liên kết)
fn chep_cay(a: &Path, b: &Path) -> Kq<()> {
    fs::create_dir_all(b).os(b)?;
    for e in fs::read_dir(a).os(a)?.flatten() {
        let p = e.path();
        let dich = b.join(e.file_name());
        if p.is_dir() {
            chep_cay(&p, &dich)?;
        } else {
            fs::copy(&p, &dich).os(&dich)?;
        }
    }
    Ok(())
}

/// `shutil.copymode(a, b)`
fn chep_mode(a: &Path, b: &Path) -> Kq<()> {
    let m = fs::metadata(a).map_err(|e| Loi::nem("FileNotFoundError", cau_os(&e, Some(&s(a)))))?;
    fs::set_permissions(b, m.permissions()).os(b)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn caddy_bat_tat() {
        let goc = "a.vn {\n\tencode\n\treverse_proxy 127.0.0.1:8600\n}\n";
        let bat = caddy_bat_cua(goc, 8600).unwrap();
        assert!(bat.contains("reverse_proxy 127.0.0.1:8602 127.0.0.1:8600 {") && bat.contains("# hết banin-cua"));
        assert_eq!(caddy_bat_cua(&bat, 8600).unwrap(), bat);
        assert_eq!(caddy_tat_cua(&bat).unwrap(), goc);
        assert!(caddy_bat_cua(&format!("{goc}b {{\n\treverse_proxy 127.0.0.1:8600\n}}\n"), 8600).is_err());
    }
}
