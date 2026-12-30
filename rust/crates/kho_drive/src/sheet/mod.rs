//! Lượt đồng bộ nền các Google Sheet cố định (mỗi 5 phút): Sổ theo dõi theo thôn (`trung_tam/so_theo_doi_sheet.chay_mot_luot`) và
//! Danh sách phân loại (`trung_tam/phan_loai_sheet.chay_mot_luot`) — chạy bằng `banin-may-chu kho-drive sheet so-theo-doi|phan-loai`
//! từ luồng nền của bản Python khi `BANIN_LENH_RUST` có `drive-sheet`.
//!
//! Chung (`bao_cao_drive.dong_bo_chung`): khóa chung `sheet:<thuộc tính>:<id địa bàn>` (pg_advisory_lock trên một kết nối riêng, tự nhả
//! khi đóng — cùng số khóa với `trung_tam/khoa_chung.so`), bảng `sheet_nho` (id Sheet + dấu bản đã đưa, nhớ 3600 giây), tìm theo thuộc
//! tính khi chưa nhớ, dấu đúng thì không dựng / không tải lên, Sheet đã bị xóa (404) thì tạo lại trong thư mục "0. Bảng theo dõi".
//!
//! Lượt chạy lại được bất cứ lúc nào (dấu đúng thì không làm gì), nên gặp dạng chưa chắc làm trùng thì nhường cả lượt (mã 75) — bản Python
//! chạy lại lượt đó từ đầu.

pub mod mo;
pub mod phan_loai;
pub mod so_theo_doi;

use google::NguonToken;
use google::drive::{Drive, LoiDrive, MIME_THU_MUC};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use sqlx::{PgConnection, Row};

use crate::he_thong::chu;
use crate::muc_luc::{KHOA_BANG, THUOC_TINH, khuc, khuc_cua_pub, meta_thu_muc_pub, ten, tim_goc};

pub const KHOA_SHA: &str = "banin_sha256";
pub const KHOA_THU_MUC_BANG: &str = "thu_muc_bang";
pub const MIME_SHEET: &str = "application/vnd.google-apps.spreadsheet";
pub const MIME_XLSX: &str = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const NHO_GIAY: i64 = 3600;
const BANG: &str = "0. Bảng theo dõi";

/// Dừng: nhường cả lượt cho bản Python, hay lỗi của một mục (ghi nhật ký, mục sau vẫn làm).
#[derive(Debug)]
pub enum LoiSheet {
    Nhuong(String),
    Loi(String),
}

impl LoiSheet {
    /// Lỗi là `StoreNotSignedIn` của Drive (token tài khoản kho hết hiệu lực / Google từ chối token).
    pub fn la_chua_dang_nhap(&self) -> bool {
        matches!(self, LoiSheet::Loi(s) if s.starts_with("StoreNotSignedIn: "))
    }
}

impl From<LoiDrive> for LoiSheet {
    fn from(e: LoiDrive) -> Self {
        LoiSheet::Loi(format!("{}: {e}", e.ten()))
    }
}

/// Lỗi CSDL: câu của sqlx có thể chép chuỗi kết nối — không đưa ra.
pub fn loi_csdl(_: sqlx::Error) -> LoiSheet {
    LoiSheet::Loi("CSDL lỗi".into())
}

/// `khoa_chung.so`: 8 byte đầu (big-endian, có dấu) của sha256("banin:" + các phần nối ":").
pub fn so_khoa(phan: &[&str]) -> i64 {
    let h = Sha256::digest(format!("banin:{}", phan.join(":")).as_bytes());
    let mut b = [0u8; 8];
    b.copy_from_slice(&h[..8]);
    i64::from_be_bytes(b)
}

pub async fn khoa_tren(kn: &mut PgConnection, phan: &[&str]) -> Result<(), LoiSheet> {
    sqlx::query("SELECT pg_advisory_lock($1)")
        .bind(so_khoa(phan))
        .execute(&mut *kn)
        .await
        .map(|_| ())
        .map_err(loi_csdl)
}

async fn doc_nho(kn: &mut PgConnection, khoa: &str, db: i64) -> Result<Option<(String, Option<String>)>, LoiSheet> {
    let r = sqlx::query(
        "SELECT id_sheet, dau FROM sheet_nho WHERE khoa = $1 AND dia_ban_id = $2 AND luc > clock_timestamp() - make_interval(secs => $3)",
    )
    .bind(khoa)
    .bind(db)
    .bind(NHO_GIAY as f64)
    .fetch_optional(&mut *kn)
    .await
    .map_err(loi_csdl)?;
    match r {
        None => Ok(None),
        Some(r) => Ok(Some((
            r.try_get::<String, _>(0).map_err(loi_csdl)?,
            r.try_get::<Option<String>, _>(1).map_err(loi_csdl)?,
        ))),
    }
}

async fn ghi_nho(kn: &mut PgConnection, khoa: &str, db: i64, id_sheet: &str, dau: Option<&str>) -> Result<(), LoiSheet> {
    sqlx::query(
        "INSERT INTO sheet_nho (khoa, dia_ban_id, id_sheet, dau, luc) VALUES ($1, $2, $3, $4, clock_timestamp())
         ON CONFLICT (khoa, dia_ban_id) DO UPDATE SET id_sheet = excluded.id_sheet, dau = excluded.dau, luc = excluded.luc",
    )
    .bind(khoa)
    .bind(db)
    .bind(id_sheet)
    .bind(dau)
    .execute(&mut *kn)
    .await
    .map(|_| ())
    .map_err(loi_csdl)
}

/// `bao_cao_drive._find_sheet`: (id Sheet, sha256 đã đưa) trên Drive.
async fn tim<T: NguonToken>(dr: &Drive<T>, db: i64, khoa: &str) -> Result<Option<(String, Option<String>)>, LoiSheet> {
    let q = format!("properties has {{ key='{khoa}' and value='{db}' }} and trashed = false");
    let co = dr.files_list(&q, "id,properties", Some("createdTime")).await?;
    Ok(co.first().map(|f| {
        let dau = f
            .get("properties")
            .and_then(|p| p.get(KHOA_SHA))
            .and_then(Value::as_str)
            .map(str::to_string);
        (chu(f, "id").to_string(), dau)
    }))
}

async fn da_biet<T: NguonToken>(
    kn: &mut PgConnection,
    dr: &Drive<T>,
    khoa: &str,
    db: i64,
) -> Result<Option<(String, Option<String>)>, LoiSheet> {
    if let Some(co) = doc_nho(kn, khoa, db).await? {
        return Ok(Some(co));
    }
    let co = tim(dr, db, khoa).await?;
    if let Some((id, dau)) = &co {
        ghi_nho(kn, khoa, db, id, dau.as_deref()).await?;
    }
    Ok(co)
}

/// Kết nối riêng giữ khóa `sheet:<khoa>:<db>`.
pub async fn giu_khoa(db_url: &str, khoa: &str, db: i64) -> Result<PgConnection, LoiSheet> {
    giu_khoa_phan(db_url, &["sheet", khoa, &db.to_string()]).await
}

/// `khoa_chung.giu(engine, *parts)`: kết nối riêng (ngoài bể) giữ khóa chung tới khi đóng.
pub async fn giu_khoa_phan(db_url: &str, phan: &[&str]) -> Result<PgConnection, LoiSheet> {
    let mut kn = crate::csdl::ket_noi(db_url).await.map_err(LoiSheet::Loi)?;
    khoa_tren(&mut kn, phan).await?;
    Ok(kn)
}

async fn dong(kn: PgConnection) {
    use sqlx::Connection;
    let _ = kn.close().await;
}

/// `bao_cao_drive.co_sheet`
pub async fn co_sheet<T: NguonToken>(db_url: &str, dr: &Drive<T>, khoa: &str, db: i64) -> Result<bool, LoiSheet> {
    let mut kn = giu_khoa(db_url, khoa, db).await?;
    let kq = da_biet(&mut kn, dr, khoa, db).await;
    dong(kn).await;
    Ok(kq?.is_some())
}

/// `muc_luc_drive.thu_muc_bang`: id thư mục "0. Bảng theo dõi" của địa bàn; chưa có thì tạo (cả gốc / xã còn thiếu).
pub async fn thu_muc_bang<T: NguonToken>(dr: &Drive<T>, db: i64, ten_xa: &str) -> Result<String, LoiSheet> {
    let co = dr
        .files_list(
            &format!("mimeType = '{MIME_THU_MUC}' and trashed = false and properties has {{ key='{KHOA_BANG}' and value='{db}' }}"),
            "id",
            Some("createdTime"),
        )
        .await?;
    if let Some(f) = co.first() {
        return Ok(chu(f, "id").to_string());
    }
    let goc = match tim_goc(dr).await? {
        Some(g) => chu(&g, "id").to_string(),
        None => {
            let f = dr
                .tao(
                    &json!({"name": crate::muc_luc::TEN_GOC, "mimeType": MIME_THU_MUC, "properties": {THUOC_TINH: "goc"}}),
                    "id",
                )
                .await?;
            chu(&f, "id").to_string()
        }
    };
    let mut cha = goc.clone();
    for (ten_tm, them) in [
        (ten(ten_xa), Vec::new()),
        (BANG.to_string(), vec![(KHOA_BANG.to_string(), db.to_string())]),
    ] {
        let con = dr
            .files_list(
                &format!(
                    "'{cha}' in parents and mimeType = '{MIME_THU_MUC}' and trashed = false and properties has {{ key='{THUOC_TINH}' and \
                     value='1' }}"
                ),
                "id,name,parents,properties",
                Some("createdTime"),
            )
            .await?;
        let k = khuc(&ten_tm);
        cha = match con.iter().find(|f| khuc_cua_pub(f, Some(&goc)) == k) {
            Some(f) => chu(f, "id").to_string(),
            None => chu(&dr.tao(&meta_thu_muc_pub(&ten_tm, &cha, &them), "id").await?, "id").to_string(),
        };
    }
    Ok(cha)
}

/// Bản cần đưa lên: `dau` nhận ra bản (gọi sau khi tới lượt), `dung` ra bytes xlsx (chỉ khi dấu khác bản đã đưa).
pub(crate) trait Ban {
    async fn dau(&mut self) -> Result<String, LoiSheet>;
    async fn dung(&mut self) -> Result<Vec<u8>, LoiSheet>;
}

/// `bao_cao_drive.dong_bo_chung` → id Sheet. Dấu tính SAU khi tới lượt (khóa chung) — lượt chờ lâu không đưa bản cũ đè bản mới.
pub(crate) async fn dong_bo_chung<T: NguonToken, B: Ban>(
    db_url: &str,
    dr: &Drive<T>,
    khoa: &str,
    db: i64,
    ten_xa: &str,
    ten_sheet: &str,
    ban: &mut B,
) -> Result<String, LoiSheet> {
    let mut kn = giu_khoa(db_url, khoa, db).await?;
    let kq = dong_bo_trong_khoa(&mut kn, dr, khoa, db, ten_xa, ten_sheet, ban).await;
    dong(kn).await;
    kq
}

async fn dong_bo_trong_khoa<T: NguonToken, B: Ban>(
    kn: &mut PgConnection,
    dr: &Drive<T>,
    khoa: &str,
    db: i64,
    ten_xa: &str,
    ten_sheet: &str,
    ban: &mut B,
) -> Result<String, LoiSheet> {
    let co = da_biet(kn, dr, khoa, db).await?;
    let dau = ban.dau().await?;
    if let Some((id, d)) = &co
        && d.as_deref() == Some(dau.as_str())
    {
        return Ok(id.clone());
    }
    let nd = ban.dung().await?;
    let mut f: Option<Value> = None;
    if let Some((id, _)) = &co {
        match dr
            .tai_len_byte(&nd, &json!({"properties": {KHOA_SHA: dau}}), Some(id), MIME_XLSX, "id")
            .await
        {
            Ok(v) => f = Some(v),
            Err(LoiDrive::Http { status: 404, .. }) => {}
            Err(e) => return Err(e.into()),
        }
    }
    let f = match f {
        Some(f) => f,
        None => {
            khoa_tren(kn, &[KHOA_THU_MUC_BANG]).await?;
            let tm = match doc_nho(kn, KHOA_THU_MUC_BANG, db).await? {
                Some((id, _)) => id,
                None => {
                    let id = thu_muc_bang(dr, db, ten_xa).await?;
                    ghi_nho(kn, KHOA_THU_MUC_BANG, db, &id, None).await?;
                    id
                }
            };
            let meta = json!({"name": ten_sheet, "mimeType": MIME_SHEET, "parents": [tm],
                              "properties": {khoa: db.to_string(), KHOA_SHA: dau}});
            dr.tai_len_byte(&nd, &meta, None, MIME_XLSX, "id").await?
        }
    };
    let id = chu(&f, "id").to_string();
    ghi_nho(kn, khoa, db, &id, Some(&dau)).await?;
    Ok(id)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn so_khoa_nhu_python() {
        // int.from_bytes(hashlib.sha256(b'banin:nen').digest()[:8], 'big', signed=True)
        let h = Sha256::digest(b"banin:nen");
        let mong = i64::from_be_bytes([h[0], h[1], h[2], h[3], h[4], h[5], h[6], h[7]]);
        assert_eq!(so_khoa(&["nen"]), mong);
        assert_eq!(so_khoa(&["sheet", "k", "3"]), so_khoa(&["sheet:k:3"]));
    }
}
