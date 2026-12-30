//! Nút "Mở trên Google Sheets" và hộp Chia sẻ của cửa máy chủ (`trung_tam/bao_cao_drive.py` phần cuối + `dong_bo` của Báo cáo ngày):
//! đồng bộ ngay Sheet Báo cáo ngày của một địa bàn, liệt kê / thêm / bỏ người xem một Sheet. Sổ theo dõi theo thôn và Danh sách phân loại
//! đồng bộ bằng `so_theo_doi::dong_bo` / `phan_loai::dong_bo` (cùng hàm của lượt nền).

use google::NguonToken;
use google::drive::{Drive, LoiDrive};
use serde_json::{Value, json};
use sqlx::PgConnection;

use super::{Ban, LoiSheet, dong_bo_chung, giu_khoa_phan, loi_csdl};
use crate::kho::{Kho, la_sha};

/// `bao_cao_drive.KHOA_DIA_BAN`
pub const KHOA_BAO_CAO_NGAY: &str = "banin_bao_cao_ngay";

/// `bao_cao_drive.url`
pub fn url(id_sheet: &str) -> String {
    format!("https://docs.google.com/spreadsheets/d/{id_sheet}/edit")
}

/// `bao_cao_drive.EMAIL` (`^[^@\s]+@[^@\s]+\.[^@\s]+$`): `\s` của `re` là chữ `str.isspace()` — khoảng trắng Unicode cộng \x1c–\x1f.
pub fn la_email(s: &str) -> bool {
    let tot = |c: char| c != '@' && !la_khoang_trang(c);
    let Some((ten, mien)) = s.split_once('@') else { return false };
    if ten.is_empty() || !ten.chars().all(tot) {
        return false;
    }
    // [^@\s]+\.[^@\s]+ : có một dấu chấm, hai bên đều có chữ (tham lam — dấu chấm nào cũng được)
    mien.chars().all(tot) && mien.char_indices().any(|(i, c)| c == '.' && i > 0 && i + 1 < mien.len())
}

/// `str.isspace()` của Python cho một chữ: `char::is_whitespace` cộng \x1c–\x1f (Python nhận, Rust không).
fn la_khoang_trang(c: char) -> bool {
    c.is_whitespace() || ('\x1c'..='\x1f').contains(&c)
}

/// `str.strip()` của Python.
pub fn strip_py(s: &str) -> &str {
    s.trim_matches(la_khoang_trang)
}

/// `str.lower()` của Python: cùng bảng chữ thường đầy đủ của Unicode (`İ` → `i̇`, sigma cuối từ → `ς`) như `str::to_lowercase`; chữ có
/// sigma hoa (quy tắc ngữ cảnh — chưa so từng ca với Python) → None (người gọi nhường).
pub fn lower_py(s: &str) -> Option<String> {
    if s.is_ascii() {
        return Some(s.to_ascii_lowercase());
    }
    (!s.contains('Σ')).then(|| s.to_lowercase())
}

/// Lỗi Drive của một lần gọi → lỗi của lượt (giữ lớp để người gọi nhận ra `StoreNotSignedIn`).
fn loi(e: LoiDrive) -> LoiSheet {
    e.into()
}

// ------------------------------------------------------------------------------------------------------------ Báo cáo ngày
struct BanBcn<'a> {
    kn: &'a mut PgConnection,
    kho: &'a Kho,
    db: i64,
    duong: &'a str,
    sha_cu: String,
    sha: Option<String>,
}

impl Ban for BanBcn<'_> {
    /// sha256 của file đọc lại khi tới lượt (hai lần sửa gần nhau thì lượt sau không đưa bản cũ); dòng đã mất thì giữ bản đã đọc trước.
    async fn dau(&mut self) -> Result<String, LoiSheet> {
        let s: Option<String> = sqlx::query_scalar(
            "SELECT t.sha256 FROM tep_dia_ban f JOIN tep t ON t.id = f.tep_id WHERE f.dia_ban_id = $1 AND f.duong = $2 LIMIT 1",
        )
        .bind(self.db)
        .bind(self.duong)
        .fetch_optional(&mut *self.kn)
        .await
        .map_err(loi_csdl)?;
        let s = s.unwrap_or_else(|| self.sha_cu.clone());
        self.sha = Some(s.clone());
        Ok(s)
    }

    async fn dung(&mut self) -> Result<Vec<u8>, LoiSheet> {
        let sha = self.sha.clone().unwrap_or_default();
        if !la_sha(&sha) {
            return Err(LoiSheet::Nhuong("sha256 lạ".into()));
        }
        // kho tệp đã dọn bản trên đĩa: bản Python tải lại từ Drive (kho_tep.mo)
        std::fs::read(self.kho.duong(&sha)).map_err(|_| LoiSheet::Nhuong("file báo cáo không có trên đĩa (đã rời bộ đệm)".into()))
    }
}

/// `bao_cao_drive.dong_bo`: Sheet Báo cáo ngày của địa bàn mang đúng file báo cáo hiện có (`duong` trong cây tệp; `sha_cu`: sha256 đã đọc
/// trước khi tới lượt) → id Sheet.
#[allow(clippy::too_many_arguments)]
pub async fn bao_cao_ngay<T: NguonToken>(
    db_url: &str,
    kn: &mut PgConnection,
    dr: &Drive<T>,
    kho: &Kho,
    db: i64,
    ten_xa: &str,
    duong: &str,
    sha_cu: String,
) -> Result<String, LoiSheet> {
    let ten = format!("Báo cáo công việc — {ten_xa}");
    let mut ban = BanBcn {
        kn,
        kho,
        db,
        duong,
        sha_cu,
        sha: None,
    };
    dong_bo_chung(db_url, dr, KHOA_BAO_CAO_NGAY, db, ten_xa, &ten, &mut ban).await
}

// ------------------------------------------------------------------------------------------------------------ chia sẻ
/// Một người có quyền trên Sheet.
#[derive(Debug, Clone, PartialEq)]
pub struct NguoiXem {
    pub email: String,
    pub vai: String,
}

fn chu<'a>(p: &'a Value, k: &str) -> Option<&'a str> {
    p.get(k).and_then(Value::as_str)
}

/// `str.lower()` của email ([`lower_py`]; không chắc → nhường).
fn thuong(s: &str) -> Result<String, LoiSheet> {
    lower_py(s).ok_or_else(|| LoiSheet::Nhuong("email có sigma hoa".into()))
}

/// Python truthy của `p.get('emailAddress')` trên một chuỗi; dạng khác chuỗi / null → nhường.
fn email_cua(p: &Value) -> Result<Option<&str>, LoiSheet> {
    match p.get("emailAddress") {
        None | Some(Value::Null) => Ok(None),
        Some(Value::String(s)) => Ok(Some(s.as_str()).filter(|s| !s.is_empty())),
        Some(_) => Err(LoiSheet::Nhuong("emailAddress dạng lạ".into())),
    }
}

/// `nguoi_xem`: [{email, vai}] những người có quyền (chủ — tài khoản kho — trước), bỏ quyền không theo Gmail.
pub fn nguoi_xem_tu(ds: &[Value]) -> Result<Vec<NguoiXem>, LoiSheet> {
    let mut out = Vec::new();
    for p in ds {
        let Some(e) = email_cua(p)? else { continue };
        if chu(p, "type") != Some("user") {
            continue;
        }
        let vai = match p.get("role") {
            None => String::new(),
            Some(Value::String(s)) => s.clone(),
            Some(_) => return Err(LoiSheet::Nhuong("role dạng lạ".into())),
        };
        out.push(NguoiXem { email: thuong(e)?, vai });
    }
    out.sort_by(|a, b| (a.vai != "owner", &a.email).cmp(&(b.vai != "owner", &b.email)));
    Ok(out)
}

pub async fn nguoi_xem<T: NguonToken>(dr: &Drive<T>, id_sheet: &str) -> Result<Vec<NguoiXem>, LoiSheet> {
    nguoi_xem_tu(&dr.quyen_liet_ke(id_sheet).await.map_err(loi)?)
}

/// `them_nguoi_xem`: cho `email` (đã strip / lower) quyền xem → true; đã có quyền (vai nào cũng được) → false, không đổi gì. Hai người bấm
/// cùng lúc đi lần lượt (khóa chung `chia_se:<id Sheet>`). Nhường chỉ trước lần cấp quyền.
pub async fn them_nguoi_xem<T: NguonToken>(
    db_url: &str,
    dr: &Drive<T>,
    id_sheet: &str,
    email: &str,
    gui_thu: bool,
) -> Result<bool, LoiSheet> {
    let kn = giu_khoa_phan(db_url, &["chia_se", id_sheet]).await?;
    let kq = async {
        if nguoi_xem(dr, id_sheet).await?.iter().any(|p| p.email == email) {
            return Ok(false);
        }
        dr.quyen_tao(id_sheet, &json!({"type": "user", "role": "reader", "emailAddress": email}), gui_thu)
            .await
            .map_err(loi)?;
        Ok(true)
    }
    .await;
    super::dong(kn).await;
    kq
}

/// `bo_nguoi_xem`: bỏ quyền của `email` (đã strip / lower) → true; không có / là chủ → false.
pub async fn bo_nguoi_xem<T: NguonToken>(db_url: &str, dr: &Drive<T>, id_sheet: &str, email: &str) -> Result<bool, LoiSheet> {
    let kn = giu_khoa_phan(db_url, &["chia_se", id_sheet]).await?;
    let kq = async {
        let ds = dr.quyen_liet_ke(id_sheet).await.map_err(loi)?;
        for p in &ds {
            let e = match email_cua(p)? {
                Some(e) => thuong(e)?,
                None => String::new(),
            };
            // quyền không mang email (`anyone` — ai có link, `domain`) không bao giờ khớp: email rỗng từng bỏ nhầm "bất kỳ ai có link"
            if !e.is_empty() && e == email && chu(p, "role") != Some("owner") {
                let Some(id) = chu(p, "id") else {
                    return Err(LoiSheet::Nhuong("quyền không có id".into()));
                };
                dr.quyen_bo(id_sheet, id).await.map_err(loi)?;
                return Ok(true);
            }
        }
        Ok(false)
    }
    .await;
    super::dong(kn).await;
    kq
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn email_nhu_python() {
        for s in ["a@b.c", "a.b@c.d.e", "x@y..z", "a@.b.c"] {
            assert!(la_email(s), "{s}");
        }
        assert!(la_email("đ@gmail.com"));
        for s in [
            "",
            "a",
            "a@b",
            "@b.c",
            "a@b.",
            "a@.b",
            "a b@c.d",
            "a@b@c.d",
            "a@b.c\x1c",
            "a\t@b.c",
            "a\u{a0}b@c.d",
            "a@b\u{3000}.c",
        ] {
            assert!(!la_email(s), "{s:?}");
        }
    }

    #[test]
    fn nguoi_xem_chu_truoc() {
        let ds = vec![
            json!({"id": "1", "type": "user", "emailAddress": "Zed@x.com", "role": "reader"}),
            json!({"id": "2", "type": "anyone", "role": "reader"}),
            json!({"id": "3", "type": "user", "emailAddress": "kho@x.com", "role": "owner"}),
            json!({"id": "4", "type": "group", "emailAddress": "g@x.com", "role": "reader"}),
            json!({"id": "5", "type": "user", "emailAddress": "an@x.com"}),
        ];
        let ra = nguoi_xem_tu(&ds).ok().unwrap_or_default();
        let ten: Vec<(&str, &str)> = ra.iter().map(|p| (p.email.as_str(), p.vai.as_str())).collect();
        assert_eq!(ten, vec![("kho@x.com", "owner"), ("an@x.com", ""), ("zed@x.com", "reader")]);
        let ra = nguoi_xem_tu(&[json!({"type": "user", "emailAddress": "Đ@X.com"})])
            .ok()
            .unwrap_or_default();
        assert_eq!(ra.first().map(|p| p.email.as_str()), Some("đ@x.com"));
        assert!(nguoi_xem_tu(&[json!({"type": "user", "emailAddress": "Σ@x.com"})]).is_err());
        assert_eq!(strip_py("\x1c a \u{3000}"), "a");
    }
}
