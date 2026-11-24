//! Google Drive như bản Python dùng: token người dùng (`google.oauth2.credentials.Credentials` + `AuthorizedSession` — làm mới khi
//! hết hạn, gặp 401 thì làm mới rồi gửi lại tối đa 2 lần) và `scripts/kho/drive_rest.py` (`DriveRest`: thử lại 8 lần khi 429 / 5xx /
//! 403 rateLimitExceeded / mất mạng, tải lên một lần ≤ 5 MB hay nối tiếp từng khối 8 MB, tải về qua `.part` + kiểm sha256, không có
//! lệnh xóa vĩnh viễn). Gọi HTTP qua `curl` (crate `http`).

use std::fs;
use std::io::{Read, Write};
use std::path::Path;
use std::time::Duration;

use sha2::{Digest, Sha256};

use crate::gio::Luc;
use crate::http::{self, LoiMang, PhanHoi, Than, YeuCau};
use crate::json::{self, Gt};
use crate::loi::Loi;
use crate::moi;

pub const PHAM_VI: &str = "https://www.googleapis.com/auth/drive.file";
const TOKEN_URI: &str = "https://oauth2.googleapis.com/token";
const SO_LAN_THU: u32 = 8;
const CHO_TOI_DA: f64 = 64.0;
const NGUONG_NOI_TIEP: u64 = 5 * 1024 * 1024;
const KHOI: u64 = 8 * 1024 * 1024;
const THOI_GIAN_CHO: (f64, f64) = (10.0, 120.0);
/// google-auth: coi token hết hạn sớm chừng này (REFRESH_THRESHOLD)
const NGUONG_LAM_MOI_US: i64 = 225 * 1_000_000;
const LY_DO_THU_LAI: [&str; 4] = ["rateLimitExceeded", "userRateLimitExceeded", "backendError", "internalError"];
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

// ---------- token ----------

/// Thông tin trong file token (`Credentials.from_authorized_user_info`).
#[derive(Clone)]
pub struct The {
    refresh_token: String,
    client_id: String,
    client_secret: String,
    token_uri: String,
    token: Option<String>,
    het: Option<Luc>,
}

/// Đọc file token hỏng: `Os` = không đọc được file (OSError), `Hong` = ValueError (JSON hỏng / thiếu trường).
pub enum LoiThe {
    Os(std::io::Error),
    Hong(String),
    /// JSON không phải đối tượng: google-auth gặp AttributeError
    KhongPhaiDoi,
}

pub fn doc_the(tep: &Path) -> Result<The, LoiThe> {
    let b = fs::read(tep).map_err(LoiThe::Os)?;
    let s = String::from_utf8(b).map_err(|_| LoiThe::Hong("'utf-8' codec can't decode bytes".into()))?;
    let v = json::loads(&s).ok_or_else(|| LoiThe::Hong("Expecting value".into()))?;
    if !v.la_doi() {
        return Err(LoiThe::KhongPhaiDoi);
    }
    let thieu: Vec<&str> = ["client_id", "client_secret", "refresh_token"]
        .into_iter()
        .filter(|k| v.lay(k).is_none())
        .collect();
    if !thieu.is_empty() {
        return Err(LoiThe::Hong(format!(
            "Authorized user info was not in the expected format, missing fields {}.",
            thieu.join(", ")
        )));
    }
    let chu = |k: &str| v.lay(k).map(Gt::str_py).unwrap_or_default();
    // expiry: '2026-11-24T03:04:05.123Z' → giờ UTC, bỏ phần lẻ (strptime của google-auth)
    let het = v.lay("expiry").and_then(Gt::chu).and_then(|e| {
        let e = e.trim_end_matches('Z').split('.').next().unwrap_or("");
        match crate::gio::tu_iso(&format!("{e}+00:00")) {
            Some(crate::gio::IsoDoc::CoMui(l)) => Some(l),
            _ => None,
        }
    });
    Ok(The {
        refresh_token: chu("refresh_token"),
        client_id: chu("client_id"),
        client_secret: chu("client_secret"),
        token_uri: v.lay("token_uri").and_then(Gt::chu).unwrap_or(TOKEN_URI).to_string(),
        token: v.lay("token").and_then(Gt::chu).map(String::from),
        het,
    })
}

/// Lỗi làm mới token: Google từ chối (`RefreshError`, có thể thử lại hay không) hoặc mạng (`TransportError`).
#[derive(Debug)]
pub enum LoiLamMoi {
    Refresh { cau: String, retryable: bool },
    Mang(LoiMang),
}

#[derive(Debug)]
pub enum LoiPhien {
    LamMoi(LoiLamMoi),
    Mang(LoiMang),
}

/// `AuthorizedSession` trên một bộ token.
pub struct Phien {
    the: The,
    google: String,
}

impl Phien {
    pub fn new(the: The, google: &str) -> Phien {
        Phien {
            the,
            google: google.to_string(),
        }
    }

    /// Chế độ thử: địa chỉ Google thật → máy chủ giả
    fn doi_goc(&self, url: &str) -> String {
        if self.google == moi::GOOGLE {
            return url.to_string();
        }
        for g in [moi::GOOGLE, "https://oauth2.googleapis.com"] {
            if let Some(sau) = url.strip_prefix(g) {
                return format!("{}{sau}", self.google);
            }
        }
        url.to_string()
    }

    fn hop_le(&self) -> bool {
        self.the.token.is_some() && self.the.het.is_none_or(|h| Luc::bay_gio().0 < h.0 - NGUONG_LAM_MOI_US)
    }

    /// `Credentials.refresh`: POST token_uri; lỗi thử lại được (500, 503, 504, 408, 429, internal_failure…) thử tối đa 3 lần.
    fn lam_moi(&mut self, han: (f64, f64)) -> Result<(), LoiLamMoi> {
        let than = http::ma_hoa(&[
            ("grant_type", "refresh_token"),
            ("client_id", &self.the.client_id),
            ("client_secret", &self.the.client_secret),
            ("refresh_token", &self.the.refresh_token),
            ("scope", PHAM_VI),
        ]);
        let mut cho = 1.0f64;
        let mut lan = 0;
        let (ma, du_lieu) = loop {
            lan += 1;
            if lan > 1 {
                std::thread::sleep(Duration::from_secs_f64(cho * (0.9 + 0.2 * moi::ngau_nhien_01())));
                cho *= 2.0;
            }
            let yc = YeuCau::new("POST", self.doi_goc(&self.the.token_uri), han)
                .header("Content-Type", "application/x-www-form-urlencoded")
                .than(Than::Byte(than.as_bytes()));
            let r = http::gui(&yc, None).map_err(LoiLamMoi::Mang)?;
            let chu = String::from_utf8_lossy(&r.than).into_owned();
            let du_lieu = json::loads(&chu).unwrap_or(Gt::Chuoi(chu));
            if r.ma == 200 {
                break (200, du_lieu);
            }
            if !thu_lai_token(r.ma, &du_lieu) || lan >= 3 {
                break (r.ma, du_lieu);
            }
        };
        if ma != 200 {
            let retryable = thu_lai_token(ma, &du_lieu);
            let cau = match &du_lieu {
                Gt::Chuoi(s) => s.clone(),
                d => match d.lay("error") {
                    Some(e) => format!("{}: {}", e.str_py(), d.lay("error_description").map_or("None".into(), Gt::str_py)),
                    None => json::dumps(d, true, None),
                },
            };
            return Err(LoiLamMoi::Refresh { cau, retryable });
        }
        let Some(token) = du_lieu.lay("access_token").map(Gt::str_py) else {
            return Err(LoiLamMoi::Refresh {
                cau: "No access token in response.".into(),
                retryable: false,
            });
        };
        if let Some(r) = du_lieu.lay("refresh_token").and_then(Gt::chu) {
            self.the.refresh_token = r.to_string();
        }
        self.the.token = Some(token);
        self.the.het = du_lieu
            .lay("expires_in")
            .and_then(|e| e.so().or_else(|| e.chu().and_then(|s| s.parse().ok())))
            .map(|giay| Luc(Luc::bay_gio().0 + (giay * 1e6) as i64));
        Ok(())
    }

    /// `AuthorizedSession.request`
    pub fn goi(&mut self, mut yc: YeuCau, ra_tep: Option<&Path>) -> Result<PhanHoi, LoiPhien> {
        let han = (yc.ket_noi, yc.doc);
        yc.url = self.doi_goc(&yc.url);
        if !self.hop_le() {
            self.lam_moi(han).map_err(LoiPhien::LamMoi)?;
        }
        let mut lan_lam_moi = 0;
        loop {
            let mut x = YeuCau::new(yc.method, yc.url.clone(), han);
            x.header = yc.header.clone();
            x.header.push((
                "Authorization".into(),
                format!("Bearer {}", self.the.token.clone().unwrap_or_default()),
            ));
            x.than = match &yc.than {
                Than::Khong => Than::Khong,
                Than::Byte(b) => Than::Byte(b),
                Than::Tep(p) => Than::Tep(p),
            };
            x.theo = yc.theo;
            let r = http::gui(&x, ra_tep).map_err(LoiPhien::Mang)?;
            if r.ma == 401 && lan_lam_moi < 2 {
                lan_lam_moi += 1;
                self.lam_moi(han).map_err(LoiPhien::LamMoi)?;
                continue;
            }
            return Ok(r);
        }
    }
}

/// `google.oauth2._client._can_retry`
fn thu_lai_token(ma: u16, du_lieu: &Gt) -> bool {
    if matches!(ma, 500 | 503 | 504 | 408 | 429) {
        return true;
    }
    let lay = |k: &str| du_lieu.lay(k).filter(|v| v.dung());
    let (mo_ta, ma_loi) = (lay("error_description"), lay("error"));
    if mo_ta.is_some_and(|v| v.chu().is_none()) || ma_loi.is_some_and(|v| v.chu().is_none()) {
        return false;
    }
    [ma_loi, mo_ta]
        .into_iter()
        .flatten()
        .filter_map(Gt::chu)
        .any(|s| matches!(s, "internal_failure" | "server_error" | "temporarily_unavailable"))
}

// ---------- DriveRest ----------

/// Lỗi kho (`kho.loi`) hay lỗi khác trong lúc gọi Drive; `status` giữ mã HTTP của `KhoLoiHttp`.
#[derive(Debug)]
pub struct LoiKho {
    pub kieu: String,
    pub cau: String,
    pub status: Option<u16>,
}

impl LoiKho {
    fn new(kieu: &str, cau: impl Into<String>) -> LoiKho {
        LoiKho {
            kieu: kieu.into(),
            cau: cau.into(),
            status: None,
        }
    }
}

impl From<LoiKho> for Loi {
    fn from(e: LoiKho) -> Loi {
        Loi::nem(&e.kieu, e.cau)
    }
}

impl From<Loi> for LoiKho {
    fn from(e: Loi) -> LoiKho {
        LoiKho::new(e.kieu(), e.cau())
    }
}

fn io(e: std::io::Error, tep: &Path) -> LoiKho {
    LoiKho::from(Loi::os(&e, Some(&tep.to_string_lossy())))
}

type KqKho<T> = Result<T, LoiKho>;

/// Lý do Drive ghi trong thân lỗi (error.errors[0].reason, rồi error.status)
fn ly_do(r: &PhanHoi) -> String {
    let Some(v) = std::str::from_utf8(&r.than).ok().and_then(json::loads) else {
        return String::new();
    };
    let err = v.lay("error").filter(|e| e.dung()).cloned().unwrap_or_else(Gt::doi);
    let dau = err
        .lay("errors")
        .filter(|e| e.dung())
        .and_then(|e| e.mang().first().cloned())
        .unwrap_or_else(Gt::doi);
    dau.lay("reason")
        .filter(|x| x.dung())
        .or_else(|| err.lay("status").filter(|x| x.dung()))
        .map(Gt::str_py)
        .unwrap_or_default()
}

fn nen_thu_lai(r: &PhanHoi) -> bool {
    r.ma == 429 || r.ma >= 500 || (r.ma == 403 && LY_DO_THU_LAI.contains(&ly_do(r).as_str()))
}

fn loi_tu_phan_hoi(r: &PhanHoi) -> LoiKho {
    let ld = ly_do(r);
    let chi_tiet = crate::py::dau(&r.chu(), 200).to_string();
    if r.ma == 401 {
        return LoiKho::new(
            "KhoChuaDangNhap",
            format!("Google từ chối token (401) — đăng nhập lại: {DANG_NHAP_LAI}"),
        );
    }
    if r.ma == 403 && LY_DO_HET_CHO.contains(&ld.as_str()) {
        return LoiKho::new(
            "KhoHetDungLuong",
            "Drive báo hết dung lượng của tài khoản tạo file (storageQuotaExceeded)",
        );
    }
    if r.ma == 403 && !LY_DO_403_KHAC.contains(&ld.as_str()) {
        let ly = if ld.is_empty() { "403".to_string() } else { ld };
        return LoiKho::new("KhoKhongCoQuyen", format!("Tài khoản đang đăng nhập không có quyền ({ly})"));
    }
    let mut cau = format!("Drive HTTP {}", r.ma);
    if !ld.is_empty() {
        cau.push_str(&format!(" {ld}"));
    }
    if !chi_tiet.is_empty() {
        cau.push_str(&format!(": {chi_tiet}"));
    }
    LoiKho {
        kieu: "KhoLoiHttp".into(),
        cau,
        status: Some(r.ma),
    }
}

fn cho(lan: u32, r: Option<&PhanHoi>) {
    let sau = r
        .and_then(|r| r.lay_header("Retry-After"))
        .filter(|s| !s.is_empty() && s.bytes().all(|c| c.is_ascii_digit()));
    let giay = match sau.and_then(|s| s.parse::<f64>().ok()) {
        Some(g) => g,
        None => (2f64.powi(lan as i32) + moi::ngau_nhien_01()).min(CHO_TOI_DA),
    };
    std::thread::sleep(Duration::from_secs_f64(giay.min(CHO_TOI_DA)));
}

pub fn sha256_tep(p: &Path) -> std::io::Result<String> {
    let mut f = fs::File::open(p)?;
    let mut h = Sha256::new();
    let mut buf = vec![0u8; 1 << 20];
    loop {
        let n = f.read(&mut buf)?;
        if n == 0 {
            break;
        }
        h.update(&buf[..n]);
    }
    Ok(hex(&h.finalize()))
}

pub fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

pub struct DriveRest {
    phien: Phien,
    goc: String,
    goc_tai_len: String,
}

/// Thân / tham số một lần gọi `_goi`
struct Goi<'a> {
    method: &'a str,
    url: String,
    ok: &'a [u16],
    json_than: Option<String>,
    than: Than<'a>,
    header: Vec<(String, String)>,
}

impl DriveRest {
    pub fn new(phien: Phien) -> DriveRest {
        DriveRest {
            phien,
            goc: format!("{}/drive/v3", moi::GOOGLE),
            goc_tai_len: format!("{}/upload/drive/v3", moi::GOOGLE),
        }
    }

    fn yeu_cau<'a>(g: &'a Goi<'a>) -> YeuCau<'a> {
        let mut yc = YeuCau::new(g.method, g.url.clone(), THOI_GIAN_CHO);
        yc.header = g.header.clone();
        yc.theo = true;
        match &g.json_than {
            Some(j) => {
                yc.header.push(("Content-Type".into(), "application/json".into()));
                yc.than = Than::Byte(j.as_bytes());
            }
            None => {
                yc.than = match &g.than {
                    Than::Khong => Than::Khong,
                    Than::Byte(b) => Than::Byte(b),
                    Than::Tep(p) => Than::Tep(p),
                }
            }
        }
        yc
    }

    /// `_goi`: thử lại theo hạn mức / mất mạng, lỗi khác thành lỗi kho.
    fn goi(&mut self, g: Goi, ra_tep: Option<&Path>) -> KqKho<PhanHoi> {
        if g.method == "DELETE" && !g.url.contains("/permissions/") {
            return Err(LoiKho::new("ValueError", "Kho không có lệnh xóa vĩnh viễn — dùng vao_thung_rac()"));
        }
        let mut loi_cuoi = String::new();
        let mut han_muc = false;
        for lan in 0..SO_LAN_THU {
            match self.phien.goi(Self::yeu_cau(&g), ra_tep) {
                Err(LoiPhien::LamMoi(LoiLamMoi::Refresh { .. })) => {
                    return Err(LoiKho::new(
                        "KhoChuaDangNhap",
                        format!("Token Google hết hiệu lực (đã đổi mật khẩu hoặc thu hồi quyền app) — đăng nhập lại: {DANG_NHAP_LAI}"),
                    ));
                }
                Err(LoiPhien::LamMoi(LoiLamMoi::Mang(e)) | LoiPhien::Mang(e)) => {
                    loi_cuoi = e.to_string();
                    han_muc = false;
                    cho(lan, None);
                }
                Ok(r) if g.ok.contains(&r.ma) => return Ok(r),
                Ok(r) => {
                    if !nen_thu_lai(&r) {
                        return Err(loi_tu_phan_hoi(&r));
                    }
                    loi_cuoi = loi_tu_phan_hoi(&r).cau;
                    han_muc = r.ma == 429;
                    cho(lan, Some(&r));
                }
            }
        }
        if han_muc {
            return Err(LoiKho::new(
                "KhoMatKetNoi",
                format!(
                    "Google Drive quá hạn mức (429 — vượt số yêu cầu Drive mỗi phút) sau {SO_LAN_THU} lần thử — chờ khoảng một \
                     phút rồi chạy lại; nhiều máy cùng đẩy / tải lên thì giãn ra ({loi_cuoi})"
                ),
            ));
        }
        Err(LoiKho::new(
            "KhoMatKetNoi",
            format!("Drive không phản hồi sau {SO_LAN_THU} lần thử ({loi_cuoi})"),
        ))
    }

    fn get_json(&mut self, url: String) -> KqKho<Gt> {
        let r = self.goi(
            Goi {
                method: "GET",
                url,
                ok: &[200],
                json_than: None,
                than: Than::Khong,
                header: Vec::new(),
            },
            None,
        )?;
        doc_json_phan_hoi(&r)
    }

    pub fn files_get(&mut self, id: &str, fields: &str) -> KqKho<Gt> {
        let url = http::url(&format!("{}/files/{id}", self.goc), &[("fields", fields)]);
        self.get_json(url)
    }

    /// Mọi file khớp q (tự lật trang)
    pub fn files_list(&mut self, q: &str, fields: &str, order_by: Option<&str>) -> KqKho<Vec<Gt>> {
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
            let url = http::url(&format!("{}/files", self.goc), &p);
            let d = self.get_json(url)?;
            out.extend(d.lay("files").map(|f| f.mang().to_vec()).unwrap_or_default());
            token = d.lay("nextPageToken").filter(|t| t.dung()).map(Gt::str_py);
            if token.is_none() {
                return Ok(out);
            }
        }
    }

    fn post_json(&mut self, method: &str, url: String, than: &Gt) -> KqKho<Gt> {
        let r = self.goi(
            Goi {
                method,
                url,
                ok: &[200],
                json_than: Some(json::dumps(than, true, None)),
                than: Than::Khong,
                header: Vec::new(),
            },
            None,
        )?;
        doc_json_phan_hoi(&r)
    }

    /// Tạo file không nội dung (thư mục). `id` dựng sẵn mà Drive đã có → trả file đó.
    pub fn tao(&mut self, meta: &Gt, fields: &str) -> KqKho<Gt> {
        let url = http::url(&format!("{}/files", self.goc), &[("fields", fields)]);
        match self.post_json("POST", url, meta) {
            Err(e) if e.status == Some(409) && meta.lay("id").is_some_and(Gt::dung) => {
                let id = meta.lay("id").map(Gt::str_py).unwrap_or_default();
                self.files_get(&id, fields)
            }
            r => r,
        }
    }

    pub fn vao_thung_rac(&mut self, id: &str) -> KqKho<Gt> {
        let url = http::url(&format!("{}/files/{id}", self.goc), &[("fields", TRUONG_FILE)]);
        let mut meta = Gt::doi();
        meta.dat("trashed", Gt::Bool(true));
        self.post_json("PATCH", url, &meta)
    }

    /// Tải lên file cục bộ, tạo mới theo `meta`. Trả tài nguyên file sau khi Drive nhận đủ.
    pub fn tai_len(&mut self, nguon: &Path, meta: &Gt, mime: Option<&str>, fields: &str) -> KqKho<Gt> {
        let tong = fs::metadata(nguon).map_err(|e| io(e, nguon))?.len();
        let mime = mime.map(String::from).unwrap_or_else(|| doan_mime(nguon));
        let kq = if tong <= NGUONG_NOI_TIEP {
            self.tai_len_mot_lan(nguon, meta, &mime, fields)
        } else {
            self.tai_len_noi_tiep(nguon, tong, meta, &mime, fields)
        };
        match kq {
            Err(e) if e.status == Some(409) && meta.lay("id").is_some_and(Gt::dung) => {
                let id = meta.lay("id").map(Gt::str_py).unwrap_or_default();
                self.files_get(&id, fields)
            }
            r => r,
        }
    }

    fn tai_len_mot_lan(&mut self, nguon: &Path, meta: &Gt, mime: &str, fields: &str) -> KqKho<Gt> {
        let ranh = format!("gtdd_{}", uuid_hex());
        let ghep = http::tep_tam("multipart").map_err(|e| io(e, nguon))?;
        let mut b = format!("--{ranh}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n").into_bytes();
        b.extend_from_slice(json::dumps(meta, false, None).as_bytes());
        b.extend_from_slice(format!("\r\n--{ranh}\r\nContent-Type: {mime}\r\n\r\n").as_bytes());
        b.extend_from_slice(&fs::read(nguon).map_err(|e| io(e, nguon))?);
        b.extend_from_slice(format!("\r\n--{ranh}--").as_bytes());
        http::ghi_tep_rieng(&ghep, &b).map_err(|e| io(e, &ghep))?;
        drop(b);
        let url = http::url(
            &format!("{}/files", self.goc_tai_len),
            &[("uploadType", "multipart"), ("fields", fields)],
        );
        let r = self.goi(
            Goi {
                method: "POST",
                url,
                ok: &[200],
                json_than: None,
                than: Than::Tep(&ghep),
                header: vec![("Content-Type".into(), format!("multipart/related; boundary={ranh}"))],
            },
            None,
        );
        let _ = fs::remove_file(&ghep);
        doc_json_phan_hoi(&r?)
    }

    fn mo_phien_tai_len(&mut self, tong: u64, meta: &Gt, mime: &str, fields: &str) -> KqKho<String> {
        let url = http::url(
            &format!("{}/files", self.goc_tai_len),
            &[("uploadType", "resumable"), ("fields", fields)],
        );
        let r = self.goi(
            Goi {
                method: "POST",
                url,
                ok: &[200],
                json_than: Some(json::dumps(meta, true, None)),
                than: Than::Khong,
                header: vec![
                    ("X-Upload-Content-Type".into(), mime.to_string()),
                    ("X-Upload-Content-Length".into(), tong.to_string()),
                ],
            },
            None,
        )?;
        r.lay_header("Location")
            .map(String::from)
            .ok_or_else(|| LoiKho::new("KeyError", "'location'"))
    }

    /// PUT thẳng qua phiên (không qua `_goi`), như `self.phien.request('PUT', …)`
    fn put(&mut self, uri: &str, than: Than, content_range: String) -> Result<PhanHoi, LoiPhien> {
        let mut yc = YeuCau::new("PUT", uri, THOI_GIAN_CHO).header("Content-Range", content_range);
        yc.than = than;
        self.phien.goi(yc, None)
    }

    /// Hỏi Drive đã nhận tới đâu → (byte kế tiếp, None) hay (tong, file) khi đủ. `Err(None)` = phiên hết hạn (404/410).
    fn hoi_vi_tri(&mut self, uri: &str, tong: u64) -> Result<(u64, Option<Gt>), Option<LoiKho>> {
        for lan in 0..SO_LAN_THU {
            let r = match self.put(uri, Than::Byte(b""), format!("bytes */{tong}")) {
                Ok(r) => r,
                Err(LoiPhien::LamMoi(LoiLamMoi::Refresh { cau, .. })) => return Err(Some(LoiKho::new("RefreshError", cau))),
                Err(_) => {
                    cho(lan, None);
                    continue;
                }
            };
            if matches!(r.ma, 200 | 201) {
                return doc_json_phan_hoi(&r).map(|f| (tong, Some(f))).map_err(Some);
            }
            if r.ma == 308 {
                return Ok((vi_tri_da_nhan(r.lay_header("Range")), None));
            }
            if matches!(r.ma, 404 | 410) {
                return Err(None);
            }
            if !nen_thu_lai(&r) {
                return Err(Some(loi_tu_phan_hoi(&r)));
            }
            cho(lan, Some(&r));
        }
        Err(Some(LoiKho::new("KhoMatKetNoi", "Không hỏi được Drive đã nhận tới đâu")))
    }

    fn tai_len_noi_tiep(&mut self, nguon: &Path, tong: u64, meta: &Gt, mime: &str, fields: &str) -> KqKho<Gt> {
        for _ in 0..2 {
            let uri = self.mo_phien_tai_len(tong, meta, mime, fields)?;
            match self.gui_cac_khoi(&uri, nguon, tong, 0) {
                Ok(f) => return Ok(f),
                Err(None) => continue,
                Err(Some(e)) => return Err(e),
            }
        }
        Err(LoiKho::new("KhoMatKetNoi", "Drive liên tục hủy phiên tải lên"))
    }

    fn gui_cac_khoi(&mut self, uri: &str, nguon: &Path, tong: u64, mut vi_tri: u64) -> Result<Gt, Option<LoiKho>> {
        let mut lan = 0;
        let mut f = fs::File::open(nguon).map_err(|e| Some(io(e, nguon)))?;
        let khoi_tep = http::tep_tam("khoi").map_err(|e| Some(io(e, nguon)))?;
        let kq = (|| loop {
            use std::io::Seek;
            f.seek(std::io::SeekFrom::Start(vi_tri)).map_err(|e| Some(io(e, nguon)))?;
            let mut khoi = Vec::new();
            (&mut f).take(KHOI).read_to_end(&mut khoi).map_err(|e| Some(io(e, nguon)))?;
            let n = khoi.len() as u64;
            http::ghi_tep_rieng(&khoi_tep, &khoi).map_err(|e| Some(io(e, &khoi_tep)))?;
            drop(khoi);
            let range = if n > 0 {
                format!("bytes {vi_tri}-{}/{tong}", vi_tri + n - 1)
            } else {
                format!("bytes */{tong}")
            };
            let r = match self.put(uri, Than::Tep(&khoi_tep), range) {
                Ok(r) => Some(r),
                Err(LoiPhien::LamMoi(LoiLamMoi::Refresh { cau, .. })) => return Err(Some(LoiKho::new("RefreshError", cau))),
                Err(_) => None,
            };
            if let Some(r) = &r {
                if matches!(r.ma, 200 | 201) {
                    return doc_json_phan_hoi(r).map_err(Some);
                }
                if r.ma == 308 {
                    vi_tri = vi_tri_da_nhan(r.lay_header("Range"));
                    lan = 0;
                    continue;
                }
                if matches!(r.ma, 404 | 410) {
                    return Err(None);
                }
                if !nen_thu_lai(r) {
                    return Err(Some(loi_tu_phan_hoi(r)));
                }
            }
            lan += 1;
            if lan >= SO_LAN_THU {
                let ten = nguon.file_name().map(|t| t.to_string_lossy().into_owned()).unwrap_or_default();
                return Err(Some(LoiKho::new(
                    "KhoMatKetNoi",
                    format!("Tải lên {ten} đứt sau {SO_LAN_THU} lần thử"),
                )));
            }
            cho(lan, r.as_ref());
            let (v, xong) = self.hoi_vi_tri(uri, tong)?;
            if let Some(x) = xong {
                return Ok(x);
            }
            vi_tri = v;
        })();
        let _ = fs::remove_file(&khoi_tep);
        kq
    }

    /// Tải nội dung file về `dich` qua `<dich>.part` (đứt thì xin tiếp bằng Range khi Drive vẫn là bản đó), kiểm sha256 rồi mới đổi tên.
    pub fn tai_ve(&mut self, id: &str, dich: &Path, sha256_mong_doi: Option<&str>) -> KqKho<String> {
        if let Some(cha) = dich.parent() {
            fs::create_dir_all(cha).map_err(|e| io(e, cha))?;
        }
        let ten = dich.file_name().map(|t| t.to_string_lossy().into_owned()).unwrap_or_default();
        let tam = dich.with_file_name(format!("{ten}.part"));
        let dau = dich.with_file_name(format!("{ten}.part.json"));
        let dang = dich.with_file_name(format!("{ten}.part.dang"));
        let url = http::url(&format!("{}/files/{id}", self.goc), &[("alt", "media")]);
        let tt = self.files_get(id, "version,md5Checksum")?;
        let mut ban = Gt::doi();
        ban.dat("version", tt.lay("version").cloned().unwrap_or(Gt::Null));
        ban.dat("md5", tt.lay("md5Checksum").cloned().unwrap_or(Gt::Null));
        if tam.exists() && moi::doc_json(&dau).filter(Gt::la_doi).as_ref() != Some(&ban) {
            fs::remove_file(&tam).map_err(|e| io(e, &tam))?;
        }
        if !tam.exists() {
            fs::write(&dau, json::dumps(&ban, true, None)).map_err(|e| io(e, &dau))?;
        }
        let mut xong = false;
        for lan in 0..SO_LAN_THU {
            let da_co = fs::metadata(&tam).map(|m| m.len()).unwrap_or(0);
            let mut header = vec![("Accept-Encoding".to_string(), "identity".to_string())];
            if da_co > 0 {
                header.push(("Range".into(), format!("bytes={da_co}-")));
            }
            let g = Goi {
                method: "GET",
                url: url.clone(),
                ok: &[200, 206, 416],
                json_than: None,
                than: Than::Khong,
                header,
            };
            let _ = fs::remove_file(&dang);
            // lỗi mạng trước khi có phản hồi: `_goi` tự thử lại; đứt giữa lúc nhận thân: giữ phần đã nhận, thử lại ở vòng này
            let (r, dut) = match self.goi_tai_ve(g, &dang) {
                Ok(x) => x,
                Err(e) => {
                    let _ = fs::remove_file(&dang);
                    return Err(e);
                }
            };
            if r.ma == 416 {
                let _ = fs::remove_file(&dang);
                xong = true;
                break;
            }
            noi_phan(&dang, &tam, r.ma == 206).map_err(|e| io(e, &tam))?;
            if !dut {
                xong = true;
                break;
            }
            cho(lan, None);
        }
        if !xong {
            let tam_ten = tam.file_name().map(|t| t.to_string_lossy().into_owned()).unwrap_or_default();
            return Err(LoiKho::new(
                "KhoMatKetNoi",
                format!("Tải về {ten} đứt sau {SO_LAN_THU} lần thử (phần đã tải giữ ở {tam_ten})"),
            ));
        }
        let sha = sha256_tep(&tam).map_err(|e| io(e, &tam))?;
        if let Some(m) = sha256_mong_doi.filter(|m| !m.is_empty())
            && sha != m.to_lowercase()
        {
            let _ = fs::remove_file(&tam);
            let _ = fs::remove_file(&dau);
            return Err(LoiKho::new(
                "KhoLechSha",
                format!("Tải về {ten} lệch sha256 so với Drive — đã bỏ bản tải, thử lại"),
            ));
        }
        fs::rename(&tam, dich).map_err(|e| io(e, dich))?;
        let _ = fs::remove_file(&dau);
        Ok(sha)
    }

    /// `_goi` cho tải về: trả (phản hồi, đứt giữa chừng?)
    fn goi_tai_ve(&mut self, g: Goi, dang: &Path) -> KqKho<(PhanHoi, bool)> {
        let mut loi_cuoi = String::new();
        for lan in 0..SO_LAN_THU {
            match self.phien.goi(Self::yeu_cau(&g), Some(dang)) {
                Err(LoiPhien::LamMoi(LoiLamMoi::Refresh { .. })) => {
                    return Err(LoiKho::new(
                        "KhoChuaDangNhap",
                        format!("Token Google hết hiệu lực (đã đổi mật khẩu hoặc thu hồi quyền app) — đăng nhập lại: {DANG_NHAP_LAI}"),
                    ));
                }
                Err(LoiPhien::Mang(LoiMang { phan_hoi: Some(r), .. })) if g.ok.contains(&r.ma) => return Ok((r, true)),
                Err(LoiPhien::LamMoi(LoiLamMoi::Mang(e)) | LoiPhien::Mang(e)) => {
                    loi_cuoi = e.to_string();
                    let _ = fs::remove_file(dang);
                    cho(lan, None);
                }
                Ok(r) if g.ok.contains(&r.ma) => return Ok((r, false)),
                Ok(r) => {
                    if !nen_thu_lai(&r) {
                        // thân lỗi đang nằm trong file tạm: đọc ra để báo như requests
                        let mut r = r;
                        r.than = fs::read(dang).unwrap_or_default();
                        return Err(loi_tu_phan_hoi(&r));
                    }
                    loi_cuoi = loi_tu_phan_hoi(&r).cau;
                    cho(lan, Some(&r));
                }
            }
        }
        Err(LoiKho::new(
            "KhoMatKetNoi",
            format!("Drive không phản hồi sau {SO_LAN_THU} lần thử ({loi_cuoi})"),
        ))
    }
}

/// Ghi phần vừa nhận vào `.part`: 206 nối thêm, 200 thay.
fn noi_phan(dang: &Path, tam: &Path, noi: bool) -> std::io::Result<()> {
    if !dang.exists() {
        // curl không tạo file khi thân rỗng; requests vẫn mở `.part` để ghi ('wb')
        if !noi {
            fs::write(tam, b"")?;
        }
        return Ok(());
    }
    if noi {
        let mut f = fs::OpenOptions::new().append(true).create(true).open(tam)?;
        let mut v = fs::File::open(dang)?;
        std::io::copy(&mut v, &mut f)?;
        f.flush()?;
        fs::remove_file(dang)
    } else {
        fs::rename(dang, tam)
    }
}

fn doc_json_phan_hoi(r: &PhanHoi) -> KqKho<Gt> {
    std::str::from_utf8(&r.than)
        .ok()
        .and_then(json::loads)
        .ok_or_else(|| LoiKho::new("JSONDecodeError", "Expecting value: line 1 column 1 (char 0)"))
}

/// `'bytes=0-1048575'` → 1048576
fn vi_tri_da_nhan(range: Option<&str>) -> u64 {
    range
        .filter(|r| r.contains('-'))
        .and_then(|r| r.rsplit('-').next())
        .and_then(|x| x.trim().parse::<u64>().ok())
        .map_or(0, |n| n + 1)
}

/// `mimetypes.guess_type(tên)[0] or 'application/octet-stream'` cho các tên bản Python tải lên (`.dump`, `.tar.gz`).
fn doan_mime(p: &Path) -> String {
    let ten = p.file_name().map(|t| t.to_string_lossy().to_lowercase()).unwrap_or_default();
    if ten.ends_with(".tar.gz") || ten.ends_with(".tgz") || ten.ends_with(".tar") {
        "application/x-tar".into()
    } else if ten.ends_with(".json") {
        "application/json".into()
    } else if ten.ends_with(".pdf") {
        "application/pdf".into()
    } else {
        "application/octet-stream".into()
    }
}

/// `uuid.uuid4().hex`
fn uuid_hex() -> String {
    let mut b = [0u8; 16];
    for x in b.iter_mut() {
        *x = moi::ngau_nhien(256) as u8;
    }
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    hex(&b)
}

pub const TRUONG_FILE: &str = "id,name,mimeType,parents,size,md5Checksum,sha256Checksum,version,createdTime,modifiedTime,trashed,\
ownedByMe,owners(emailAddress),properties,capabilities(canEdit,canTrash)";

/// `thu_drive`: gọi thử about bằng token sao lưu → ('on' | 'token' | 'tam', chi tiết).
pub fn thu_drive(tep_token: &Path, google: &str) -> (&'static str, String) {
    let the = match doc_the(tep_token) {
        Ok(t) => t,
        Err(LoiThe::Hong(_)) => return ("token", "file token hỏng".into()),
        Err(LoiThe::KhongPhaiDoi) => return ("tam", "AttributeError".into()),
        Err(LoiThe::Os(e)) => {
            let l = Loi::os(&e, None);
            return ("tam", l.kieu().to_string());
        }
    };
    let mut phien = Phien::new(the, google);
    let url = http::url(&format!("{}/drive/v3/about", moi::GOOGLE), &[("fields", "user(emailAddress)")]);
    let r = match phien.goi(YeuCau::new("GET", url, (10.0, 10.0)), None) {
        Ok(r) => r,
        Err(LoiPhien::LamMoi(LoiLamMoi::Refresh { cau, retryable })) => {
            return (if retryable { "tam" } else { "token" }, crate::py::dau(&cau, 100).to_string());
        }
        Err(LoiPhien::LamMoi(LoiLamMoi::Mang(_))) => return ("tam", "TransportError".into()),
        Err(LoiPhien::Mang(e)) => return ("tam", e.kieu),
    };
    if r.ma == 200 {
        return ("on", String::new());
    }
    let tu_choi = r.ma == 401 || (r.ma == 403 && !r.chu().contains("ateLimitExceeded"));
    (if tu_choi { "token" } else { "tam" }, format!("HTTP {}", r.ma))
}

/// `drive()`: DriveRest trên token sao lưu. Chưa có token → SystemExit như bản Python.
pub fn mo(tep_token: &Path, google: &str) -> Result<DriveRest, Loi> {
    if !tep_token.is_file() {
        return Err(Loi::Thoat(format!(
            "Chưa có token Drive ({}) — ở máy quản trị chạy: python trung_tam/trien_khai/dang_nhap_drive.py …",
            moi::hien(tep_token)
        )));
    }
    let the = match doc_the(tep_token) {
        Ok(t) => t,
        Err(LoiThe::Os(e)) => return Err(Loi::os(&e, Some(&tep_token.to_string_lossy()))),
        Err(LoiThe::Hong(c)) if c.starts_with("Authorized") => return Err(Loi::nem("ValueError", c)),
        Err(LoiThe::Hong(c)) => return Err(Loi::nem("JSONDecodeError", c)),
        Err(LoiThe::KhongPhaiDoi) => {
            return Err(Loi::nem("AttributeError", "'list' object has no attribute 'keys'"));
        }
    };
    Ok(DriveRest::new(Phien::new(the, google)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn nho_nhat() {
        assert_eq!(vi_tri_da_nhan(Some("bytes=0-1048575")), 1048576);
        assert_eq!(vi_tri_da_nhan(None), 0);
        assert_eq!(doan_mime(Path::new("he_thong-2026-11-15_0200.tar.gz")), "application/x-tar");
        assert_eq!(doan_mime(Path::new("banin-2026-11-15_0200.dump")), "application/octet-stream");
        let mut d = Gt::doi();
        d.dat("error", Gt::chuoi("invalid_grant"));
        assert!(!thu_lai_token(400, &d));
        d.dat("error", Gt::chuoi("server_error"));
        assert!(thu_lai_token(400, &d));
        assert!(thu_lai_token(503, &Gt::chuoi("x")));
        assert_eq!(uuid_hex().len(), 32);
    }
}
