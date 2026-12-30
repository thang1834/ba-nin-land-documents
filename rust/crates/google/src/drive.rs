//! Google Drive API v3 như `scripts/kho/drive_rest.DriveRest` (bản Python là chuẩn), trên [`Https`] + một nguồn token:
//!
//! - thử lại tối đa 8 lần khi 429 / 5xx / 403 quá hạn mức hay lỗi mạng (cả lỗi mạng lúc làm mới token), chờ `Retry-After` hoặc
//!   2ⁿ + ngẫu nhiên, không quá 64 giây; làm mới token bị từ chối → [`LoiDrive::ChuaDangNhap`] ngay, không thử lại;
//! - lỗi trả về mang đúng lớp và câu của `kho.loi` (`StoreDisconnected`, `StoreHttpError`…) vì bản Python in thẳng `type(e).__name__: e`;
//!   riêng phần chi tiết của lỗi mạng trong ngoặc là câu của reqwest, không phải của `requests`;
//! - tải lên: ≤ 5 MB gửi một lần (multipart), lớn hơn thì nối tiếp từng khối 8 MB, đứt thì hỏi Drive đã nhận tới đâu, phiên hết hạn
//!   (404 / 410) thì làm lại từ đầu một lần;
//! - không có lệnh xóa vĩnh viễn: bỏ file chỉ bằng [`Drive::vao_thung_rac`].

use std::path::Path;
use std::sync::Arc;

use serde_json::Value;

use crate::https::{Https, Method, PhanHoi, YeuCau};
use crate::loi::Loi;
use crate::thu_lai::{ThuLai, ly_do, nen_thu_lai};
use crate::token::NguonToken;

pub const MIME_THU_MUC: &str = "application/vnd.google-apps.folder";
pub const TRUONG_FILE: &str = "id,name,mimeType,parents,size,md5Checksum,sha256Checksum,version,createdTime,modifiedTime,trashed,\
                               ownedByMe,owners(emailAddress),properties,capabilities(canEdit,canTrash)";
pub const TRUONG_QUYEN: &str = "id,type,emailAddress,role,pendingOwner";
pub const SO_LAN_THU: u32 = 8;
pub const NGUONG_NOI_TIEP: u64 = 5 * 1024 * 1024;
pub const KHOI: u64 = 8 * 1024 * 1024;
const LY_DO_HET_CHO: [&str; 2] = ["storageQuotaExceeded", "quotaExceeded"];
const LY_DO_403_KHAC: [&str; 6] = [
    "generatedIdNotSupported",
    "fileNotDownloadable",
    "fileNotExportable",
    "exportSizeLimitExceeded",
    "fileNotCopyable",
    "cannotCopyFile",
];
const DANG_NHAP_LAI: &str = "python -X utf8 scripts/kho_dang_nhap.py --kho";

/// Lỗi của `kho.loi` (và vài lỗi Python khác) — `ten()` = `type(e).__name__`, `Display` = `str(e)`.
#[derive(Debug)]
pub enum LoiDrive {
    ChuaDangNhap(String),
    KhongCoQuyen(String),
    HetDungLuong(String),
    MatKetNoi(String),
    Http {
        status: u16,
        ly_do: String,
        chi_tiet: String,
    },
    /// Đọc tệp cần tải lên hỏng (OSError của Python).
    Tep(std::io::Error, String),
    /// Lớp lỗi khác (`ValueError`, `JSONDecodeError`…) + câu.
    Khac(&'static str, String),
}

impl LoiDrive {
    pub fn ten(&self) -> &'static str {
        match self {
            LoiDrive::ChuaDangNhap(_) => "StoreNotSignedIn",
            LoiDrive::KhongCoQuyen(_) => "StoreNoPermission",
            LoiDrive::HetDungLuong(_) => "StoreOutOfSpace",
            LoiDrive::MatKetNoi(_) => "StoreDisconnected",
            LoiDrive::Http { .. } => "StoreHttpError",
            LoiDrive::Tep(e, _) => match e.kind() {
                std::io::ErrorKind::NotFound => "FileNotFoundError",
                std::io::ErrorKind::PermissionDenied => "PermissionError",
                _ => "OSError",
            },
            LoiDrive::Khac(t, _) => t,
        }
    }

    /// Tệp nguồn không còn (Python: `FileNotFoundError` lúc mở / stat).
    pub fn la_khong_co_tep(&self) -> bool {
        matches!(self, LoiDrive::Tep(e, _) if e.kind() == std::io::ErrorKind::NotFound)
    }
}

impl std::fmt::Display for LoiDrive {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            LoiDrive::ChuaDangNhap(s)
            | LoiDrive::KhongCoQuyen(s)
            | LoiDrive::HetDungLuong(s)
            | LoiDrive::MatKetNoi(s)
            | LoiDrive::Khac(_, s) => f.write_str(s),
            LoiDrive::Http { status, ly_do, chi_tiet } => {
                write!(f, "Drive HTTP {status}")?;
                if !ly_do.is_empty() {
                    write!(f, " {ly_do}")?;
                }
                if !chi_tiet.is_empty() {
                    write!(f, ": {chi_tiet}")?;
                }
                Ok(())
            }
            LoiDrive::Tep(e, duong) => {
                let (so, cau) = match e.kind() {
                    std::io::ErrorKind::NotFound => (2, "No such file or directory"),
                    std::io::ErrorKind::PermissionDenied => (13, "Permission denied"),
                    _ => return write!(f, "{e}: {}", repr_chu(duong)),
                };
                write!(f, "[Errno {so}] {cau}: {}", repr_chu(duong))
            }
        }
    }
}

impl std::error::Error for LoiDrive {}

/// `repr(str)` của Python cho đường dẫn (nháy đơn, hay nháy kép khi có nháy đơn mà không có nháy kép).
fn repr_chu(s: &str) -> String {
    let nhay = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
    let mut out = String::with_capacity(s.len() + 2);
    out.push(nhay);
    for c in s.chars() {
        match c {
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c == nhay => {
                out.push('\\');
                out.push(c);
            }
            c if (c as u32) < 0x20 || c as u32 == 0x7f => out.push_str(&format!("\\x{:02x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push(nhay);
    out
}

/// `drive_rest._error_from_response`.
pub fn loi_tu_phan_hoi(p: &PhanHoi) -> LoiDrive {
    let ld = ly_do(&p.than).unwrap_or_default();
    let chi_tiet: String = p.chu().chars().take(200).collect();
    if p.ma == 401 {
        return LoiDrive::ChuaDangNhap(format!("Google từ chối token (401) — đăng nhập lại: {DANG_NHAP_LAI}"));
    }
    if p.ma == 403 && LY_DO_HET_CHO.contains(&ld.as_str()) {
        return LoiDrive::HetDungLuong("Drive báo hết dung lượng của tài khoản tạo file (storageQuotaExceeded)".into());
    }
    if p.ma == 403 && !LY_DO_403_KHAC.contains(&ld.as_str()) {
        let ly = if ld.is_empty() { "403".to_string() } else { ld };
        return LoiDrive::KhongCoQuyen(format!("Tài khoản đang đăng nhập không có quyền ({ly})"));
    }
    LoiDrive::Http {
        status: p.ma,
        ly_do: ld,
        chi_tiet,
    }
}

fn token_het_hieu_luc() -> LoiDrive {
    LoiDrive::ChuaDangNhap(format!(
        "Token Google hết hiệu lực (đã đổi mật khẩu hoặc thu hồi quyền app) — đăng nhập lại: {DANG_NHAP_LAI}"
    ))
}

/// `'bytes=0-1048575'` → 1048576; không có Range → 0.
fn vi_tri_da_nhan(range: Option<&str>) -> u64 {
    match range.filter(|r| r.contains('-')).and_then(|r| r.rsplit('-').next()) {
        Some(so) => so.trim().parse::<u64>().map_or(0, |n| n + 1),
        None => 0,
    }
}

fn json_cua(p: &PhanHoi) -> Result<Value, LoiDrive> {
    serde_json::from_slice(&p.than).map_err(|e| LoiDrive::Khac("JSONDecodeError", e.to_string()))
}

/// Kết quả một lượt gửi trong vòng thử lại: phản hồi, hay lỗi mạng (câu đã định dạng như `requests`).
enum Luot {
    Co(PhanHoi),
    Mang(String),
}

/// Phiên tải lên nối tiếp không còn dùng được (404 / 410).
struct HetHan;

enum LoiNoiTiep {
    HetHan(HetHan),
    Loi(LoiDrive),
}

impl From<LoiDrive> for LoiNoiTiep {
    fn from(e: LoiDrive) -> Self {
        LoiNoiTiep::Loi(e)
    }
}

/// Drive v3 trên một nguồn token; `Clone` rẻ (chung trình gọi HTTPS và token).
pub struct Drive<T: NguonToken> {
    http: Https,
    token: Arc<T>,
    thu_lai: ThuLai,
}

impl<T: NguonToken> Clone for Drive<T> {
    fn clone(&self) -> Self {
        Drive {
            http: self.http.clone(),
            token: Arc::clone(&self.token),
            thu_lai: self.thu_lai.clone(),
        }
    }
}

impl<T: NguonToken> Drive<T> {
    pub fn moi(http: Https, token: Arc<T>) -> Self {
        Drive {
            http,
            token,
            thu_lai: ThuLai::default(),
        }
    }

    /// Thay cách thử lại (test: hàm ngủ không chờ thật).
    pub fn voi_thu_lai(mut self, thu_lai: ThuLai) -> Self {
        self.thu_lai = thu_lai;
        self
    }

    fn goc(&self) -> String {
        format!("{}/drive/v3", self.http.goc().www)
    }

    fn goc_tai_len(&self) -> String {
        format!("{}/upload/drive/v3", self.http.goc().upload)
    }

    /// Một lượt `AuthorizedSession.request`: làm mới token bị từ chối → lỗi ngay; lỗi mạng (cả lúc làm mới) → `Luot::Mang`.
    async fn mot_luot(&self, y: YeuCau) -> Result<Luot, LoiDrive> {
        match self.http.gui_token(&*self.token, y).await {
            Ok(p) => Ok(Luot::Co(p)),
            // đứt giữa lúc nhận thân (đã có header): requests báo ChunkedEncodingError, `_goi` không thử lại — gửi lại một lần tải lên /
            // tạo file đã tới Drive sẽ tạo bản trùng
            Err(Loi::Mang {
                da_nhan_header: true,
                chi_tiet,
                ..
            }) => Err(LoiDrive::Khac("ChunkedEncodingError", chi_tiet)),
            Err(e @ Loi::Mang { .. }) => Ok(Luot::Mang(e.to_string())),
            Err(Loi::Token(_)) => Err(token_het_hieu_luc()),
            Err(Loi::Io(e)) => Err(LoiDrive::Khac("OSError", e.to_string())),
            Err(e) => Err(LoiDrive::Khac("RuntimeError", e.to_string())),
        }
    }

    async fn ngu(&self, lan: u32, p: Option<&PhanHoi>) {
        let cho = self.thu_lai.thoi_gian_cho(lan, p.and_then(|p| p.header_chu("retry-after")));
        (self.thu_lai.ngu)(cho).await;
    }

    /// `DriveRest._goi`.
    async fn goi(&self, y: YeuCau, ok: &[u16]) -> Result<PhanHoi, LoiDrive> {
        if y.phuong_thuc == Method::DELETE && !y.url.contains("/permissions/") {
            return Err(LoiDrive::Khac(
                "ValueError",
                "Kho không có lệnh xóa vĩnh viễn — dùng vao_thung_rac()".into(),
            ));
        }
        let mut loi_cuoi = String::new();
        let mut han_muc = false;
        for lan in 0..SO_LAN_THU {
            match self.mot_luot(y.clone()).await? {
                Luot::Mang(cau) => {
                    loi_cuoi = cau;
                    han_muc = false;
                    self.ngu(lan, None).await;
                }
                Luot::Co(p) if ok.contains(&p.ma) => return Ok(p),
                Luot::Co(p) => {
                    if !nen_thu_lai(&p) {
                        return Err(loi_tu_phan_hoi(&p));
                    }
                    loi_cuoi = loi_tu_phan_hoi(&p).to_string();
                    han_muc = p.ma == 429;
                    self.ngu(lan, Some(&p)).await;
                }
            }
        }
        if han_muc {
            return Err(LoiDrive::MatKetNoi(format!(
                "Google Drive quá hạn mức (429 — vượt số yêu cầu Drive mỗi phút) sau {SO_LAN_THU} lần thử — chờ khoảng một phút rồi \
                 chạy lại; nhiều máy cùng đẩy / tải lên thì giãn ra ({loi_cuoi})"
            )));
        }
        Err(LoiDrive::MatKetNoi(format!(
            "Drive không phản hồi sau {SO_LAN_THU} lần thử ({loi_cuoi})"
        )))
    }

    pub async fn files_get(&self, id: &str, fields: &str) -> Result<Value, LoiDrive> {
        let y = YeuCau::get(format!("{}/files/{id}", self.goc())).query([("fields", fields)]);
        json_cua(&self.goi(y, &[200]).await?)
    }

    /// Mọi file khớp `q` (tự lật trang).
    pub async fn files_list(&self, q: &str, fields: &str, order_by: Option<&str>) -> Result<Vec<Value>, LoiDrive> {
        let mut out = Vec::new();
        let mut token: Option<String> = None;
        let fields = format!("nextPageToken,files({fields})");
        loop {
            let mut p: Vec<(&str, &str)> = vec![("q", q), ("fields", &fields), ("pageSize", "1000"), ("spaces", "drive")];
            if let Some(o) = order_by {
                p.push(("orderBy", o));
            }
            if let Some(t) = &token {
                p.push(("pageToken", t));
            }
            let d = json_cua(&self.goi(YeuCau::get(format!("{}/files", self.goc())).query(p), &[200]).await?)?;
            if let Some(Value::Array(f)) = d.get("files") {
                out.extend(f.iter().cloned());
            }
            token = match d.get("nextPageToken") {
                Some(Value::String(t)) if !t.is_empty() => Some(t.clone()),
                _ => None,
            };
            if token.is_none() {
                return Ok(out);
            }
        }
    }

    /// Tạo file không nội dung (thư mục, lối tắt). `id` dựng sẵn mà Drive đã có (409) → trả file đó.
    pub async fn tao(&self, meta: &Value, fields: &str) -> Result<Value, LoiDrive> {
        let y = YeuCau::post(format!("{}/files", self.goc())).query([("fields", fields)]).json(meta);
        match self.goi(y, &[200]).await {
            Ok(p) => json_cua(&p),
            Err(LoiDrive::Http { status: 409, .. }) if meta.get("id").and_then(Value::as_str).is_some() => {
                let id = meta.get("id").and_then(Value::as_str).unwrap_or_default();
                self.files_get(id, fields).await
            }
            Err(e) => Err(e),
        }
    }

    /// Đổi tên / thuộc tính / thư mục cha (dời giữ nguyên ID).
    pub async fn sua(
        &self,
        id: &str,
        meta: &Value,
        add_parents: Option<&str>,
        remove_parents: Option<&str>,
        fields: &str,
    ) -> Result<Value, LoiDrive> {
        let mut p: Vec<(&str, &str)> = vec![("fields", fields)];
        if let Some(a) = add_parents.filter(|a| !a.is_empty()) {
            p.push(("addParents", a));
        }
        if let Some(r) = remove_parents.filter(|r| !r.is_empty()) {
            p.push(("removeParents", r));
        }
        let y = YeuCau::moi(Method::PATCH, format!("{}/files/{id}", self.goc())).query(p).json(meta);
        json_cua(&self.goi(y, &[200]).await?)
    }

    /// `quyen_liet_ke`: các quyền chia sẻ của file (một trang — như bản Python, không lật trang).
    pub async fn quyen_liet_ke(&self, id: &str) -> Result<Vec<Value>, LoiDrive> {
        let fields = format!("permissions({TRUONG_QUYEN})");
        let y = YeuCau::get(format!("{}/files/{id}/permissions", self.goc())).query([("fields", fields.as_str())]);
        Ok(match json_cua(&self.goi(y, &[200]).await?)?.get("permissions") {
            Some(Value::Array(ds)) => ds.clone(),
            _ => Vec::new(),
        })
    }

    /// `quyen_tao(file_id, body, gui_thu)`: cấp một quyền; `gui_thu` = Google gửi thư báo kèm link.
    pub async fn quyen_tao(&self, id: &str, body: &Value, gui_thu: bool) -> Result<Value, LoiDrive> {
        let y = YeuCau::post(format!("{}/files/{id}/permissions", self.goc()))
            .query([
                ("fields", TRUONG_QUYEN),
                ("sendNotificationEmail", if gui_thu { "true" } else { "false" }),
            ])
            .json(body);
        json_cua(&self.goi(y, &[200]).await?)
    }

    /// `quyen_bo(file_id, quyen_id)`: bỏ một quyền chia sẻ (không đụng tới file).
    pub async fn quyen_bo(&self, id: &str, quyen_id: &str) -> Result<(), LoiDrive> {
        let y = YeuCau::moi(Method::DELETE, format!("{}/files/{id}/permissions/{quyen_id}", self.goc()));
        self.goi(y, &[200, 204]).await.map(|_| ())
    }

    /// Cách bỏ file DUY NHẤT (khôi phục được trong 30 ngày).
    pub async fn vao_thung_rac(&self, id: &str) -> Result<Value, LoiDrive> {
        self.sua(id, &serde_json::json!({"trashed": true}), None, None, TRUONG_FILE).await
    }

    /// Tải lên tệp `nguon` thành file mới theo `meta` (`tai_len(nguon, metadata, mime=…, fields=…)` với `file_id=None`).
    pub async fn tai_len(&self, nguon: &Path, meta: &Value, mime: &str, fields: &str) -> Result<Value, LoiDrive> {
        let ten = nguon.to_string_lossy().into_owned();
        let tong = tokio::fs::metadata(nguon).await.map_err(|e| LoiDrive::Tep(e, ten.clone()))?.len();
        let kq = if tong <= NGUONG_NOI_TIEP {
            let noi = tokio::fs::read(nguon).await.map_err(|e| LoiDrive::Tep(e, ten.clone()))?;
            self.tai_len_mot_lan(&noi, meta, None, mime, fields).await
        } else {
            self.tai_len_noi_tiep(Nguon::Tep(nguon), tong, meta, None, mime, fields).await
        };
        self.sau_409(kq, meta, None, fields).await
    }

    /// Tải lên nội dung `noi` (bytes): `file_id` None → file mới theo `meta`; có → thay nội dung file đó (`meta` chỉ chứa trường cần đổi).
    /// Đặt `meta["mimeType"]` = Google Sheet thì Drive đổi xlsx thành Sheet.
    pub async fn tai_len_byte(&self, noi: &[u8], meta: &Value, file_id: Option<&str>, mime: &str, fields: &str) -> Result<Value, LoiDrive> {
        let tong = noi.len() as u64;
        let kq = if tong <= NGUONG_NOI_TIEP {
            self.tai_len_mot_lan(noi, meta, file_id, mime, fields).await
        } else {
            self.tai_len_noi_tiep(Nguon::Byte(noi), tong, meta, file_id, mime, fields).await
        };
        self.sau_409(kq, meta, file_id, fields).await
    }

    /// File mới mang `id` dựng sẵn mà lần thử trước đã tới nơi (409) → trả file đó.
    async fn sau_409(&self, kq: Result<Value, LoiDrive>, meta: &Value, file_id: Option<&str>, fields: &str) -> Result<Value, LoiDrive> {
        match kq {
            Err(LoiDrive::Http { status: 409, .. }) if file_id.is_none() && meta.get("id").and_then(Value::as_str).is_some() => {
                let id = meta.get("id").and_then(Value::as_str).unwrap_or_default();
                self.files_get(id, fields).await
            }
            kq => kq,
        }
    }

    /// `_url_tai_len`
    fn url_tai_len(&self, file_id: Option<&str>) -> (String, Method) {
        match file_id {
            Some(id) => (format!("{}/files/{id}", self.goc_tai_len()), Method::PATCH),
            None => (format!("{}/files", self.goc_tai_len()), Method::POST),
        }
    }

    async fn tai_len_mot_lan(&self, noi: &[u8], meta: &Value, file_id: Option<&str>, mime: &str, fields: &str) -> Result<Value, LoiDrive> {
        let mut so = [0u8; 16];
        getrandom::fill(&mut so).map_err(|e| LoiDrive::Khac("OSError", e.to_string()))?;
        let ranh = format!("gtdd_{}", so.iter().map(|b| format!("{b:02x}")).collect::<String>());
        let mut than = format!("--{ranh}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n").into_bytes();
        than.extend(meta.to_string().into_bytes());
        than.extend(format!("\r\n--{ranh}\r\nContent-Type: {mime}\r\n\r\n").into_bytes());
        than.extend_from_slice(noi);
        than.extend(format!("\r\n--{ranh}--").into_bytes());
        let (url, pt) = self.url_tai_len(file_id);
        let y = YeuCau::moi(pt, url)
            .query([("uploadType", "multipart"), ("fields", fields)])
            .than(&format!("multipart/related; boundary={ranh}"), than);
        json_cua(&self.goi(y, &[200]).await?)
    }

    async fn mo_phien_tai_len(&self, tong: u64, meta: &Value, file_id: Option<&str>, mime: &str, fields: &str) -> Result<String, LoiDrive> {
        let (url, pt) = self.url_tai_len(file_id);
        let y = YeuCau::moi(pt, url)
            .query([("uploadType", "resumable"), ("fields", fields)])
            .json(meta)
            .header("X-Upload-Content-Type", mime)
            .header("X-Upload-Content-Length", tong.to_string());
        let p = self.goi(y, &[200]).await?;
        p.header_chu("location")
            .map(str::to_string)
            .ok_or_else(|| LoiDrive::Khac("KeyError", "'location'".into()))
    }

    /// Hỏi Drive đã nhận tới đâu → (byte kế tiếp, None) hay (tổng, file) khi đã đủ.
    async fn hoi_vi_tri(&self, uri: &str, tong: u64) -> Result<(u64, Option<Value>), LoiNoiTiep> {
        for lan in 0..SO_LAN_THU {
            let y = YeuCau::moi(Method::PUT, uri).header("Content-Range", format!("bytes */{tong}"));
            match self.mot_luot(y).await? {
                Luot::Mang(_) => self.ngu(lan, None).await,
                Luot::Co(p) if p.ma == 200 || p.ma == 201 => return Ok((tong, Some(json_cua(&p)?))),
                Luot::Co(p) if p.ma == 308 => return Ok((vi_tri_da_nhan(p.header_chu("range")), None)),
                Luot::Co(p) if p.ma == 404 || p.ma == 410 => return Err(LoiNoiTiep::HetHan(HetHan)),
                Luot::Co(p) if !nen_thu_lai(&p) => return Err(loi_tu_phan_hoi(&p).into()),
                Luot::Co(p) => self.ngu(lan, Some(&p)).await,
            }
        }
        Err(LoiDrive::MatKetNoi("Không hỏi được Drive đã nhận tới đâu".into()).into())
    }

    async fn tai_len_noi_tiep(
        &self,
        nguon: Nguon<'_>,
        tong: u64,
        meta: &Value,
        file_id: Option<&str>,
        mime: &str,
        fields: &str,
    ) -> Result<Value, LoiDrive> {
        for _ in 0..2 {
            let uri = self.mo_phien_tai_len(tong, meta, file_id, mime, fields).await?;
            match self.gui_cac_khoi(&uri, nguon, tong, 0).await {
                Ok(v) => return Ok(v),
                Err(LoiNoiTiep::Loi(e)) => return Err(e),
                Err(LoiNoiTiep::HetHan(_)) => {}
            }
        }
        Err(LoiDrive::MatKetNoi("Drive liên tục hủy phiên tải lên".into()))
    }

    async fn gui_cac_khoi(&self, uri: &str, nguon: Nguon<'_>, tong: u64, mut vi_tri: u64) -> Result<Value, LoiNoiTiep> {
        let mut doc = nguon.mo().await?;
        let mut lan = 0u32;
        loop {
            let khoi = doc.khoi(vi_tri).await?;
            let dai = khoi.len() as u64;
            let khoang = if dai > 0 {
                format!("bytes {vi_tri}-{}/{tong}", vi_tri + dai - 1)
            } else {
                format!("bytes */{tong}")
            };
            let mut y = YeuCau::moi(Method::PUT, uri).header("Content-Range", khoang);
            y.than = khoi;
            let p = match self.mot_luot(y).await? {
                Luot::Co(p) => Some(p),
                Luot::Mang(_) => None,
            };
            if let Some(p) = &p {
                if p.ma == 200 || p.ma == 201 {
                    return Ok(json_cua(p)?);
                }
                if p.ma == 308 {
                    vi_tri = vi_tri_da_nhan(p.header_chu("range"));
                    lan = 0;
                    continue;
                }
                if p.ma == 404 || p.ma == 410 {
                    return Err(LoiNoiTiep::HetHan(HetHan));
                }
                if !nen_thu_lai(p) {
                    return Err(loi_tu_phan_hoi(p).into());
                }
            }
            lan += 1;
            if lan >= SO_LAN_THU {
                return Err(LoiDrive::MatKetNoi(format!("Tải lên {} đứt sau {SO_LAN_THU} lần thử", nguon.ten())).into());
            }
            self.ngu(lan, p.as_ref()).await;
            let (moi, xong) = self.hoi_vi_tri(uri, tong).await?;
            if let Some(v) = xong {
                return Ok(v);
            }
            vi_tri = moi;
        }
    }

    /// `about(fields)`
    pub async fn about(&self, fields: &str) -> Result<Value, LoiDrive> {
        let y = YeuCau::get(format!("{}/about", self.goc())).query([("fields", fields)]);
        json_cua(&self.goi(y, &[200]).await?)
    }

    /// `_goi` cho tải về: thân ghi vào `dang` → (phản hồi, đứt giữa lúc nhận thân?). Mã lỗi: thân đọc từ `dang` để báo như requests.
    async fn goi_tep(&self, y: YeuCau, ok: &[u16], dang: &Path) -> Result<(PhanHoi, bool), LoiDrive> {
        let mut loi_cuoi = String::new();
        let mut han_muc = false;
        for lan in 0..SO_LAN_THU {
            match self.http.gui_token_tep(&*self.token, y.clone(), dang).await {
                Ok((p, dut)) if ok.contains(&p.ma) => return Ok((p, dut)),
                Ok((mut p, _)) => {
                    p.than = tokio::fs::read(dang).await.unwrap_or_default();
                    let _ = tokio::fs::remove_file(dang).await;
                    if !nen_thu_lai(&p) {
                        return Err(loi_tu_phan_hoi(&p));
                    }
                    loi_cuoi = loi_tu_phan_hoi(&p).to_string();
                    han_muc = p.ma == 429;
                    self.ngu(lan, Some(&p)).await;
                }
                Err(e @ Loi::Mang { .. }) => {
                    let _ = tokio::fs::remove_file(dang).await;
                    loi_cuoi = e.to_string();
                    han_muc = false;
                    self.ngu(lan, None).await;
                }
                Err(Loi::Token(_)) => return Err(token_het_hieu_luc()),
                Err(Loi::Io(e)) => return Err(LoiDrive::Tep(e, dang.to_string_lossy().into_owned())),
                Err(e) => return Err(LoiDrive::Khac("RuntimeError", e.to_string())),
            }
        }
        if han_muc {
            return Err(LoiDrive::MatKetNoi(format!(
                "Google Drive quá hạn mức (429 — vượt số yêu cầu Drive mỗi phút) sau {SO_LAN_THU} lần thử — chờ khoảng một phút rồi \
                 chạy lại; nhiều máy cùng đẩy / tải lên thì giãn ra ({loi_cuoi})"
            )));
        }
        Err(LoiDrive::MatKetNoi(format!(
            "Drive không phản hồi sau {SO_LAN_THU} lần thử ({loi_cuoi})"
        )))
    }

    /// `DriveRest.tai_ve(file_id, dich, sha256_mong_doi)` (không xuất Sheet): tải qua `<đích>.part`, đứt thì xin tiếp bằng `Range`; `.part`
    /// sót chỉ nối tiếp khi Drive vẫn là bản đó (`version` + `md5Checksum` ghi ở `<đích>.part.json`); xong kiểm sha256 rồi đổi tên → sha256.
    pub async fn tai_ve(&self, file_id: &str, dich: &Path, sha256_mong_doi: Option<&str>) -> Result<String, LoiDrive> {
        let tep = |e: std::io::Error, p: &Path| LoiDrive::Tep(e, p.to_string_lossy().into_owned());
        if let Some(cha) = dich.parent().filter(|c| !c.as_os_str().is_empty()) {
            tokio::fs::create_dir_all(cha).await.map_err(|e| tep(e, cha))?;
        }
        let ten = dich.file_name().map(|t| t.to_string_lossy().into_owned()).unwrap_or_default();
        let tam = dich.with_file_name(format!("{ten}.part"));
        let dau = dich.with_file_name(format!("{ten}.part.json"));
        let dang = dich.with_file_name(format!("{ten}.part.dang"));
        let tt = self.files_get(file_id, "version,md5Checksum").await?;
        let ban = serde_json::json!({"version": tt.get("version").cloned().unwrap_or(Value::Null),
                                     "md5": tt.get("md5Checksum").cloned().unwrap_or(Value::Null)});
        let co_tam = tokio::fs::try_exists(&tam).await.unwrap_or(false);
        if co_tam {
            let cu: Option<Value> = tokio::fs::read(&dau).await.ok().and_then(|b| serde_json::from_slice(&b).ok());
            if cu.as_ref() != Some(&ban) {
                tokio::fs::remove_file(&tam).await.map_err(|e| tep(e, &tam))?;
            }
        }
        if !tokio::fs::try_exists(&tam).await.unwrap_or(false) {
            // json.dumps(ban): ", " / ": ", ASCII
            let gt = |v: &Value| match v {
                Value::Null => "null".to_string(),
                x => x.to_string(),
            };
            let chu = format!("{{\"version\": {}, \"md5\": {}}}", gt(&ban["version"]), gt(&ban["md5"]));
            tokio::fs::write(&dau, chu).await.map_err(|e| tep(e, &dau))?;
        }
        let url = format!("{}/files/{file_id}", self.goc());
        let mut xong = false;
        for lan in 0..SO_LAN_THU {
            let da_co = tokio::fs::metadata(&tam).await.map(|m| m.len()).unwrap_or(0);
            let mut y = YeuCau::get(url.clone())
                .query([("alt", "media")])
                .header("Accept-Encoding", "identity");
            if da_co > 0 {
                y = y.header("Range", format!("bytes={da_co}-"));
            }
            let (p, dut) = match self.goi_tep(y, &[200, 206, 416], &dang).await {
                Ok(x) => x,
                Err(e) => {
                    let _ = tokio::fs::remove_file(&dang).await;
                    return Err(e);
                }
            };
            if p.ma == 416 {
                let _ = tokio::fs::remove_file(&dang).await;
                xong = true;
                break;
            }
            noi_phan(&dang, &tam, p.ma == 206).await.map_err(|e| tep(e, &tam))?;
            if !dut {
                xong = true;
                break;
            }
            self.ngu(lan, None).await;
        }
        let ten_tam = tam.file_name().map(|t| t.to_string_lossy().into_owned()).unwrap_or_default();
        if !xong {
            return Err(LoiDrive::MatKetNoi(format!(
                "Tải về {ten} đứt sau {SO_LAN_THU} lần thử (phần đã tải giữ ở {ten_tam})"
            )));
        }
        let sha = sha256_tep(&tam).await.map_err(|e| tep(e, &tam))?;
        if let Some(m) = sha256_mong_doi.filter(|m| !m.is_empty())
            && sha != m.to_lowercase()
        {
            let _ = tokio::fs::remove_file(&tam).await;
            let _ = tokio::fs::remove_file(&dau).await;
            return Err(LoiDrive::Khac(
                "StoreShaMismatch",
                format!("Tải về {ten} lệch sha256 so với Drive — đã bỏ bản tải, thử lại"),
            ));
        }
        tokio::fs::rename(&tam, dich).await.map_err(|e| tep(e, dich))?;
        let _ = tokio::fs::remove_file(&dau).await;
        Ok(sha)
    }
}

/// Ghi phần vừa nhận (`dang`) vào `.part`: 206 nối thêm, 200 thay.
async fn noi_phan(dang: &Path, tam: &Path, noi: bool) -> std::io::Result<()> {
    use tokio::io::AsyncWriteExt;
    if noi {
        let mut f = tokio::fs::OpenOptions::new().append(true).create(true).open(tam).await?;
        let mut v = tokio::fs::File::open(dang).await?;
        tokio::io::copy(&mut v, &mut f).await?;
        f.flush().await?;
        tokio::fs::remove_file(dang).await
    } else {
        tokio::fs::rename(dang, tam).await
    }
}

/// sha256 hex của tệp, đọc theo khúc 1 MB.
pub async fn sha256_tep(p: &Path) -> std::io::Result<String> {
    use sha2::Digest;
    use tokio::io::AsyncReadExt;
    let mut f = tokio::fs::File::open(p).await?;
    let mut h = sha2::Sha256::new();
    let mut buf = vec![0u8; 1 << 20];
    loop {
        let n = f.read(&mut buf).await?;
        if n == 0 {
            break;
        }
        h.update(&buf[..n]);
    }
    Ok(h.finalize().iter().map(|b| format!("{b:02x}")).collect())
}

/// Nội dung tải lên nối tiếp: tệp trên đĩa hay bytes trong bộ nhớ.
#[derive(Clone, Copy)]
enum Nguon<'a> {
    Tep(&'a Path),
    Byte(&'a [u8]),
}

enum DocKhoi<'a> {
    Tep(tokio::fs::File, String),
    Byte(&'a [u8]),
}

impl<'a> Nguon<'a> {
    /// Tên trong câu lỗi: `Path.name`, bytes → "dữ liệu" (như bản Python).
    fn ten(self) -> String {
        match self {
            Nguon::Tep(p) => p
                .file_name()
                .map_or_else(|| p.to_string_lossy().into_owned(), |t| t.to_string_lossy().into_owned()),
            Nguon::Byte(_) => "dữ liệu".into(),
        }
    }

    async fn mo(self) -> Result<DocKhoi<'a>, LoiDrive> {
        match self {
            Nguon::Tep(p) => {
                let ten = p.to_string_lossy().into_owned();
                let f = tokio::fs::File::open(p).await.map_err(|e| LoiDrive::Tep(e, ten.clone()))?;
                Ok(DocKhoi::Tep(f, ten))
            }
            Nguon::Byte(b) => Ok(DocKhoi::Byte(b)),
        }
    }
}

impl DocKhoi<'_> {
    /// Khối KHOI byte bắt đầu ở `vi_tri`.
    async fn khoi(&mut self, vi_tri: u64) -> Result<Vec<u8>, LoiDrive> {
        use tokio::io::{AsyncReadExt, AsyncSeekExt};
        match self {
            DocKhoi::Tep(f, ten) => {
                f.seek(std::io::SeekFrom::Start(vi_tri))
                    .await
                    .map_err(|e| LoiDrive::Tep(e, ten.clone()))?;
                let mut khoi = Vec::new();
                (&mut *f)
                    .take(KHOI)
                    .read_to_end(&mut khoi)
                    .await
                    .map_err(|e| LoiDrive::Tep(e, ten.clone()))?;
                Ok(khoi)
            }
            DocKhoi::Byte(b) => {
                let dau = usize::try_from(vi_tri).unwrap_or(usize::MAX).min(b.len());
                let cuoi = dau.saturating_add(KHOI as usize).min(b.len());
                Ok(b[dau..cuoi].to_vec())
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use reqwest::header::HeaderMap;

    fn ph(ma: u16, than: &str) -> PhanHoi {
        PhanHoi {
            ma,
            header: HeaderMap::new(),
            than: than.as_bytes().to_vec(),
        }
    }

    #[test]
    fn loi_nhu_kho_loi() {
        let e = loi_tu_phan_hoi(&ph(404, r#"{"error":{"errors":[{"reason":"notFound"}]}}"#));
        assert_eq!(e.ten(), "StoreHttpError");
        assert_eq!(
            e.to_string(),
            r#"Drive HTTP 404 notFound: {"error":{"errors":[{"reason":"notFound"}]}}"#
        );
        assert_eq!(loi_tu_phan_hoi(&ph(500, "")).to_string(), "Drive HTTP 500");
        let e = loi_tu_phan_hoi(&ph(403, r#"{"error":{"errors":[{"reason":"insufficientFilePermissions"}]}}"#));
        assert_eq!(e.ten(), "StoreNoPermission");
        assert_eq!(
            e.to_string(),
            "Tài khoản đang đăng nhập không có quyền (insufficientFilePermissions)"
        );
        assert_eq!(
            loi_tu_phan_hoi(&ph(403, "x")).to_string(),
            "Tài khoản đang đăng nhập không có quyền (403)"
        );
        let e = loi_tu_phan_hoi(&ph(403, r#"{"error":{"errors":[{"reason":"storageQuotaExceeded"}]}}"#));
        assert_eq!(e.ten(), "StoreOutOfSpace");
        let e = loi_tu_phan_hoi(&ph(403, r#"{"error":{"errors":[{"reason":"fileNotDownloadable"}]}}"#));
        assert_eq!(e.ten(), "StoreHttpError");
        assert_eq!(loi_tu_phan_hoi(&ph(401, "")).ten(), "StoreNotSignedIn");
    }

    #[test]
    fn vi_tri_tu_range() {
        assert_eq!(vi_tri_da_nhan(Some("bytes=0-1048575")), 1_048_576);
        assert_eq!(vi_tri_da_nhan(None), 0);
        assert_eq!(vi_tri_da_nhan(Some("x")), 0);
    }

    #[test]
    fn loi_tep_nhu_oserror() {
        let e = LoiDrive::Tep(std::io::Error::from(std::io::ErrorKind::NotFound), "/a/b'c".into());
        assert_eq!(e.ten(), "FileNotFoundError");
        assert_eq!(e.to_string(), "[Errno 2] No such file or directory: \"/a/b'c\"");
        assert!(e.la_khong_co_tep());
    }
}
