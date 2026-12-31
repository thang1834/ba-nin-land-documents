//! Thư mục hệ thống trên Drive (bản gốc kho tệp + bản sao lưu) — `kho_drive.goc_he_thong` / `thu_muc_kho`.

use google::NguonToken;
use google::drive::{Drive, LoiDrive, MIME_THU_MUC};
use serde_json::{Value, json};

use cau_hinh::json::repr_chu;

pub const TEN_GOC: &str = "Bá Nin — hệ thống (không sửa)";
pub const TEN_KHO: &str = "kho_tep";
const CON_HE_THONG: [&str; 2] = ["csdl", TEN_KHO];

/// Lỗi một bước gọi Drive: lớp lỗi Python + câu (`f'{type(e).__name__}: {e}'`).
#[derive(Debug)]
pub struct LoiBuoc {
    pub ten: &'static str,
    pub cau: String,
}

impl LoiBuoc {
    pub fn dong(&self) -> String {
        format!("{}: {}", self.ten, self.cau)
    }
}

impl From<LoiDrive> for LoiBuoc {
    fn from(e: LoiDrive) -> Self {
        LoiBuoc {
            ten: e.ten(),
            cau: e.to_string(),
        }
    }
}

impl From<cau_hinh::Loi> for LoiBuoc {
    fn from(e: cau_hinh::Loi) -> Self {
        LoiBuoc {
            ten: e.ten(),
            cau: e.to_string(),
        }
    }
}

fn he_thong(cau: String) -> LoiBuoc {
    LoiBuoc {
        ten: "SystemFolderError",
        cau,
    }
}

pub fn chu<'a>(f: &'a Value, k: &str) -> &'a str {
    f.get(k).and_then(Value::as_str).unwrap_or_default()
}

/// `f.get('parents') or ()`
pub fn cac_cha(f: &Value) -> Vec<String> {
    match f.get("parents") {
        Some(Value::Array(a)) => a.iter().filter_map(Value::as_str).map(str::to_string).collect(),
        _ => Vec::new(),
    }
}

/// (thư mục hệ thống | None, các thư mục con của nó).
pub async fn goc_he_thong<T: NguonToken>(dr: &Drive<T>) -> Result<(Option<Value>, Vec<Value>), LoiBuoc> {
    let ds = dr
        .files_list(
            "mimeType = 'application/vnd.google-apps.folder' and trashed = false and properties has { key='banin_sao_luu' and \
             value='1' }",
            "id,name,parents",
            Some("createdTime"),
        )
        .await?;
    let cac_id: std::collections::HashSet<&str> = ds.iter().map(|f| chu(f, "id")).collect();
    let goc: Vec<&Value> = ds
        .iter()
        .filter(|f| !cac_cha(f).iter().any(|p| cac_id.contains(p.as_str())))
        .collect();
    if goc.len() > 1 {
        let ds_ten: Vec<String> = goc.iter().map(|f| format!("\"{}\" ({})", chu(f, "name"), chu(f, "id"))).collect();
        return Err(he_thong(format!(
            "Drive có {} thư mục hệ thống (banin_sao_luu): {} — dừng, không chọn bừa; giữ lại thư mục đang có kho_tep, bỏ thư mục kia \
             rồi chạy lại",
            goc.len(),
            ds_ten.join("; ")
        )));
    }
    let Some(g) = goc.first().map(|g| (*g).clone()) else {
        return Ok((None, Vec::new()));
    };
    let id = chu(&g, "id").to_string();
    let con = ds.into_iter().filter(|f| cac_cha(f).contains(&id)).collect();
    Ok((Some(g), con))
}

async fn tao_thu_muc<T: NguonToken>(dr: &Drive<T>, ten: &str, cha: Option<&str>) -> Result<String, LoiBuoc> {
    let mut meta = json!({"name": ten, "mimeType": MIME_THU_MUC, "properties": {"banin_sao_luu": "1"}});
    if let Some(c) = cha {
        meta["parents"] = json!([c]);
    }
    let f = dr.tao(&meta, "id").await?;
    Ok(chu(&f, "id").to_string())
}

/// id thư mục kho_tep trên Drive; chưa có thì tạo. Thư mục con lạ mà không thấy kho_tep → dừng.
pub async fn thu_muc_kho<T: NguonToken>(dr: &Drive<T>) -> Result<String, LoiBuoc> {
    let (goc, con) = goc_he_thong(dr).await?;
    if let Some(k) = con.iter().find(|f| chu(f, "name") == TEN_KHO) {
        return Ok(chu(k, "id").to_string());
    }
    let la: Vec<String> = con
        .iter()
        .map(|f| chu(f, "name"))
        .filter(|t| !CON_HE_THONG.contains(t))
        .map(repr_chu)
        .collect();
    if !la.is_empty() {
        let ten_goc = goc.as_ref().map(|g| chu(g, "name")).unwrap_or_default();
        return Err(he_thong(format!(
            "Không thấy thư mục {TEN_KHO} trong \"{ten_goc}\" mà có thư mục lạ [{}] — đổi lại tên cũ trên Drive; không tạo thư mục thứ hai",
            la.join(", ")
        )));
    }
    let cha = match &goc {
        Some(g) => chu(g, "id").to_string(),
        None => tao_thu_muc(dr, TEN_GOC, None).await?,
    };
    tao_thu_muc(dr, TEN_KHO, Some(&cha)).await
}
