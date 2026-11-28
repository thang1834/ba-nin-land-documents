//! Kho tệp trên đĩa như `trung_tam/kho_tep.KhoTep` (phần `kho_drive` dùng): `<gốc>/<2>/<2>/<sha256>`, dấu "đã lên Drive"
//! `<gốc>/.drive/<2>/<2>/<sha256>` (nội dung = id file Drive, quyền 600 như `tempfile.mkstemp`).

use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::UNIX_EPOCH;

use cau_hinh::Loi;

/// `.map_err(tep(path))`: OSError của Python cho tệp `p`.
fn tep(p: &Path) -> impl FnOnce(std::io::Error) -> Loi + use<> {
    let p = p.to_path_buf();
    |e| Loi::Tep(p, e)
}

pub const THU_MUC_DAU: &str = ".drive";
/// `kho_tep.THU_MUC_BAN_SAO`: dấu rỗng "máy quản trị đã kéo tệp này về bản sao thứ hai" (KT-7, `banin-van-hanh ban-sao xac-nhan`)
pub const THU_MUC_BAN_SAO: &str = ".ban_sao";

/// Một tệp kho trên đĩa (`os.stat_result` phần dùng tới).
#[derive(Debug, Clone)]
pub struct TepDia {
    pub sha: String,
    pub co: u64,
    /// giờ sửa, giây từ 1970 (`st_mtime`)
    pub gio: f64,
}

pub struct Kho {
    pub goc: PathBuf,
}

/// `re.fullmatch(r'[0-9a-f]{64}', sha)`
pub fn la_sha(s: &str) -> bool {
    s.len() == 64 && s.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

impl Kho {
    pub fn moi(goc: impl Into<PathBuf>) -> Self {
        Kho { goc: goc.into() }
    }

    pub fn duong(&self, sha: &str) -> PathBuf {
        self.goc.join(&sha[..2]).join(&sha[2..4]).join(sha)
    }

    pub fn dau(&self, sha: &str) -> PathBuf {
        self.goc.join(THU_MUC_DAU).join(&sha[..2]).join(&sha[2..4]).join(sha)
    }

    pub fn co_dau(&self, sha: &str) -> bool {
        self.dau(sha).is_file()
    }

    /// `KhoTep.giu_cho_ban_sao`: có thư mục `.ban_sao` → dọn việc đã xong chờ máy quản trị kéo tệp.
    pub fn giu_cho_ban_sao(&self) -> bool {
        self.goc.join(THU_MUC_BAN_SAO).is_dir()
    }

    /// `KhoTep.da_keo`: máy quản trị đã nhận tệp này.
    pub fn da_keo(&self, sha: &str) -> bool {
        self.goc.join(THU_MUC_BAN_SAO).join(&sha[..2]).join(&sha[2..4]).join(sha).is_file()
    }

    /// `KhoTep.id_drive`: nội dung dấu bỏ khoảng trắng hai đầu, trống → None. `Err` khi dấu không phải ASCII (Python: UnicodeDecodeError)
    /// hay đọc hỏng kiểu khác FileNotFoundError.
    pub fn id_drive(&self, sha: &str) -> Result<Option<String>, Loi> {
        let p = self.dau(sha);
        match fs::read(&p) {
            Ok(b) if b.is_ascii() => {
                let s = String::from_utf8_lossy(&b);
                let s = s.trim_matches(|c: char| c.is_ascii_whitespace() || c == '\x0b' || ('\x1c'..='\x1f').contains(&c));
                Ok((!s.is_empty()).then(|| s.to_string()))
            }
            Ok(_) => Err(Loi::Khac("UnicodeDecodeError", "dấu Drive không phải ASCII".into())),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
            Err(e) => Err(Loi::Tep(p, e)),
        }
    }

    /// `KhoTep.ghi_dau`: tệp tạm cùng thư mục (600) rồi đổi tên.
    pub fn ghi_dau(&self, sha: &str, id: &str) -> Result<(), Loi> {
        let d = self.dau(sha);
        let cha = d.parent().map(Path::to_path_buf).unwrap_or_default();
        fs::create_dir_all(&cha).map_err(tep(&cha))?;
        let mut so = [0u8; 8];
        getrandom::fill(&mut so).map_err(|e| Loi::Khac("OSError", e.to_string()))?;
        let tam = cha.join(format!("tmp{}.tam", so.iter().map(|b| format!("{b:02x}")).collect::<String>()));
        let mut mo = fs::OpenOptions::new();
        mo.write(true).create_new(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            mo.mode(0o600);
        }
        let ghi = mo.open(&tam).and_then(|mut f| f.write_all(id.as_bytes()));
        if let Err(e) = ghi {
            let _ = fs::remove_file(&tam);
            return Err(Loi::Tep(tam, e));
        }
        fs::rename(&tam, &d).map_err(|e| {
            let _ = fs::remove_file(&tam);
            Loi::Tep(d.clone(), e)
        })
    }
}

fn so_ky_tu(s: &str) -> usize {
    s.chars().count()
}

/// `kho_drive.tep_tren_dia`: mọi tệp `<2>/<2>/<tên 64 ký tự bắt đầu bằng 4 ký tự thư mục>` (bỏ thư mục dấu, tên tạm, thư mục tải dở),
/// theo thứ tự đọc thư mục như `os.scandir`. Tên không phải sha256 thường vẫn có mặt (bản Python gặp nó thì báo ValueError).
pub fn tep_tren_dia(kho: &Kho) -> Result<Vec<TepDia>, Loi> {
    let mut out = Vec::new();
    if !kho.goc.is_dir() {
        return Ok(out);
    }
    for c1 in fs::read_dir(&kho.goc).map_err(tep(&kho.goc))? {
        let c1 = c1.map_err(tep(&kho.goc))?;
        let ten1 = c1.file_name().to_string_lossy().into_owned();
        if !c1.path().is_dir() || ten1.starts_with('.') || so_ky_tu(&ten1) != 2 {
            continue;
        }
        let p1 = c1.path();
        for c2 in fs::read_dir(&p1).map_err(tep(&p1))? {
            let c2 = c2.map_err(tep(&p1))?;
            let ten2 = c2.file_name().to_string_lossy().into_owned();
            if !c2.path().is_dir() || so_ky_tu(&ten2) != 2 {
                continue;
            }
            let p2 = c2.path();
            let dau = format!("{ten1}{ten2}");
            for f in fs::read_dir(&p2).map_err(tep(&p2))? {
                let f = f.map_err(tep(&p2))?;
                let ten = f.file_name().to_string_lossy().into_owned();
                let p = f.path();
                if so_ky_tu(&ten) != 64 || !ten.starts_with(&dau) {
                    continue;
                }
                let Ok(st) = fs::metadata(&p) else { continue };
                if !st.is_file() {
                    continue;
                }
                let gio = st
                    .modified()
                    .ok()
                    .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
                    .map_or(0.0, |d| d.as_secs_f64());
                out.push(TepDia {
                    sha: ten,
                    co: st.len(),
                    gio,
                });
            }
        }
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ghi_va_doc_dau() {
        let tm = std::env::temp_dir().join(format!("kho_drive_thu_{}", std::process::id()));
        let kho = Kho::moi(&tm);
        let sha = "ab".repeat(32);
        assert_eq!(kho.id_drive(&sha).ok().flatten(), None);
        assert!(kho.ghi_dau(&sha, "id_1").is_ok());
        assert_eq!(kho.id_drive(&sha).ok().flatten().as_deref(), Some("id_1"));
        assert!(kho.co_dau(&sha));
        let _ = fs::remove_dir_all(&tm);
    }

    #[test]
    fn dau_ban_sao_may_quan_tri() {
        let tm = std::env::temp_dir().join(format!("kho_drive_ban_sao_{}", std::process::id()));
        let kho = Kho::moi(&tm);
        let sha = "cd".repeat(32);
        assert!(!kho.giu_cho_ban_sao() && !kho.da_keo(&sha));
        let d = tm.join(THU_MUC_BAN_SAO).join("cd").join("cd");
        assert!(fs::create_dir_all(&d).is_ok());
        assert!(kho.giu_cho_ban_sao() && !kho.da_keo(&sha));
        assert!(fs::write(d.join(&sha), b"").is_ok());
        assert!(kho.da_keo(&sha));
        let _ = fs::remove_dir_all(&tm);
    }

    #[test]
    fn nhan_ra_sha() {
        assert!(la_sha(&"0f".repeat(32)));
        assert!(!la_sha(&"0F".repeat(32)));
        assert!(!la_sha("ab"));
    }
}
